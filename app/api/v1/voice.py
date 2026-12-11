"""Voice and text turn endpoint (FR3, FR4, FR7, FR15) without DB dependency."""

import base64
import time
import uuid
from typing import Dict, Optional
from fastapi import APIRouter, File, Form, UploadFile

router = APIRouter()

_voice_sessions: Dict[str, object] = {}


@router.post("/voice/turn")
async def voice_turn(
    session_id: Optional[str] = Form(None),
    text: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
):
    """Run one voice or text turn through ASR -> Agent -> TTS."""
    from app.services.agent_core import AgentContext, get_agent
    from app.services.tts_service import get_tts_service

    t0 = time.perf_counter()
    sid = session_id or f"web-{uuid.uuid4().hex[:8]}"
    if sid not in _voice_sessions:
        _voice_sessions[sid] = AgentContext(session_id=sid, phone_number=phone)
    context: AgentContext = _voice_sessions[sid]  # type: ignore[assignment]
    if phone and not context.phone_number:
        context.phone_number = phone

    agent = await get_agent()
    user_text = text or ""

    if audio is not None:
        audio_bytes = await audio.read()
        try:
            result = await agent.process_audio(context, audio_bytes)
        finally:
            del audio_bytes  # FR15: discard raw audio after processing
        user_entries = [t for t in context.transcript if t.get("role") == "user"]
        user_text = user_entries[-1]["text"] if user_entries else ""
    else:
        result = await agent.process_text(context, user_text)

    audio_base64 = None
    if result.get("response"):
        try:
            tts = await get_tts_service()
            tts_res = await tts.synthesize(result["response"], dialect=context.dialect)
            if tts_res and tts_res.audio_data:
                audio_base64 = base64.b64encode(tts_res.audio_data).decode("ascii")
        except Exception:
            audio_base64 = None

    latency_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "session_id": sid,
        "user_text": user_text,
        "response": result.get("response", ""),
        "state": result.get("state"),
        "dialect": context.dialect,
        "dialect_confidence": context.dialect_confidence,
        "end_call": result.get("end_call", False),
        "handoff_case_id": context.handoff_case_id,
        "audio_base64": audio_base64,
        "latency_ms": latency_ms,
    }
