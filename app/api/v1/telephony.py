"""Telephony webhook endpoints for Exotel and Twilio."""

from typing import Dict, Any, Optional
from fastapi import APIRouter, Request, Form, HTTPException, BackgroundTasks
from fastapi.responses import Response, PlainTextResponse
import logging
import uuid
from datetime import datetime

from app.services.agent_core import get_agent, AgentContext, ConversationState
from app.services.tts_service import get_tts_service
from app.services.asr_service import get_asr_service
from app.core.config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/telephony", tags=["telephony"])

# In-memory session storage (use Redis in production)
_active_sessions: Dict[str, AgentContext] = {}


async def _get_or_create_session(call_sid: str, phone_number: str, provider: str) -> AgentContext:
    """Get or create agent session for call."""
    if call_sid in _active_sessions:
        return _active_sessions[call_sid]

    session_id = f"{provider}-{call_sid}"
    context = AgentContext(
        session_id=session_id,
        phone_number=phone_number,
    )
    _active_sessions[call_sid] = context
    return context


def _cleanup_session(call_sid: str):
    """Clean up session after call ends."""
    if call_sid in _active_sessions:
        del _active_sessions[call_sid]


# ==================== Exotel Webhooks ====================


@router.post("/exotel/voice")
async def exotel_voice_webhook(
    request: Request,
    CallSid: str = Form(...),
    From: str = Form(...),
    To: str = Form(...),
    CallStatus: str = Form(...),
    Direction: str = Form(...),
    BackgroundTasks: BackgroundTasks = None,
):
    """
    Exotel voice webhook - entry point for incoming calls.
    Returns ExoML (XML) to control call flow.
    """
    logger.info(f"Exotel voice webhook: CallSid={CallSid}, From={From}, Status={CallStatus}")

    settings = get_settings()
    agent = await get_agent()
    tts = await get_tts_service()

    context = await _get_or_create_session(CallSid, From, "exotel")

    # Handle call status changes
    if CallStatus in ["completed", "failed", "busy", "no-answer"]:
        # Call ended - cleanup
        BackgroundTasks.add_task(_cleanup_session, CallSid)
        # Log final transcript
        logger.info(
            f"Call {CallSid} ended with status {CallStatus}. Transcript: {context.transcript}"
        )
        return PlainTextResponse("")

    # Initial greeting - send consent message via TTS
    if CallStatus == "ringing" or CallStatus == "in-progress":
        # First, send consent SMS if enabled
        if settings.EXOTEL_SEND_CONSENT_SMS:
            from app.services.tasks.notification_tasks import send_consent_confirmation

            send_consent_confirmation.delay(From, "phone")

        # Generate greeting audio
        greeting_text = "नमस्ते! मैं बोल यूपी हूँ। आपकी पेंशन संबंधी सहायता के लिए यहाँ हूँ। क्या मैं इस कॉल को AI प्रोसेसिंग के लिए रिकॉर्ड कर सकता हूँ?"
        tts_result = await tts.synthesize(greeting_text, dialect="hindi")

        # Save audio to accessible URL (in production, upload to cloud storage)
        audio_url = f"{settings.PUBLIC_BASE_URL}/telephony/audio/{CallSid}/greeting.wav"
        # TODO: Actually serve the audio file

        # Return ExoML response
        exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Record
        action="{settings.PUBLIC_BASE_URL}/telephony/exotel/record"
        method="POST"
        maxLength="30"
        finishOnKey="#"
        playBeep="true"
        trimSilence="true"
    />
</Response>"""

        return Response(content=exoml, media_type="application/xml")

    return PlainTextResponse("")


@router.post("/exotel/record")
async def exotel_record_webhook(
    request: Request,
    CallSid: str = Form(...),
    RecordingUrl: str = Form(...),
    RecordingDuration: str = Form(...),
    Digits: str = Form(None),
):
    """
    Exotel recording callback - process recorded audio.
    """
    logger.info(f"Exotel recording: CallSid={CallSid}, Duration={RecordingDuration}")

    settings = get_settings()
    agent = await get_agent()
    tts = await get_tts_service()
    asr = await get_asr_service()

    context = await _get_or_create_session(CallSid, "", "exotel")

    # Download recording from Exotel
    # TODO: Implement actual download from RecordingUrl
    # For now, use mock audio
    audio_data = b"mock_audio_data"

    # Process through agent
    result = await agent.process_audio(context, audio_data)

    # Generate response audio
    response_text = result.get("response", "")
    if response_text:
        tts_result = await tts.synthesize(response_text, dialect=context.dialect)
        audio_url = f"{settings.PUBLIC_BASE_URL}/telephony/audio/{CallSid}/response.wav"
        # TODO: Serve audio

        exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Record
        action="{settings.PUBLIC_BASE_URL}/telephony/exotel/record"
        method="POST"
        maxLength="30"
        finishOnKey="#"
        playBeep="true"
        trimSilence="true"
    />
</Response>"""
    else:
        # No response needed, continue listening
        exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Record
        action="{settings.PUBLIC_BASE_URL}/telephony/exotel/record"
        method="POST"
        maxLength="30"
        finishOnKey="#"
        playBeep="true"
        trimSilence="true"
    />
</Response>"""

    # Check if call should end
    if result.get("end_call"):
        exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Hangup/>
</Response>"""
        BackgroundTasks.add_task(_cleanup_session, CallSid)

    return Response(content=exoml, media_type="application/xml")


@router.post("/exotel/status")
async def exotel_status_webhook(
    CallSid: str = Form(...),
    CallStatus: str = Form(...),
    From: str = Form(...),
    To: str = Form(...),
    Duration: str = Form(None),
    RecordingUrl: str = Form(None),
):
    """Exotel call status callback."""
    logger.info(f"Exotel status: CallSid={CallSid}, Status={CallStatus}, Duration={Duration}")

    if CallStatus in ["completed", "failed", "busy", "no-answer"]:
        _cleanup_session(CallSid)

    return PlainTextResponse("OK")


# ==================== Twilio Webhooks ====================


@router.post("/twilio/voice")
async def twilio_voice_webhook(
    request: Request,
    CallSid: str = Form(...),
    From: str = Form(...),
    To: str = Form(...),
    CallStatus: str = Form(...),
    Direction: str = Form(...),
):
    """
    Twilio voice webhook - entry point for incoming calls.
    Returns TwiML to control call flow.
    """
    logger.info(f"Twilio voice webhook: CallSid={CallSid}, From={From}, Status={CallStatus}")

    settings = get_settings()
    agent = await get_agent()
    tts = await get_tts_service()

    context = await _get_or_create_session(CallSid, From, "twilio")

    if CallStatus in ["completed", "failed", "busy", "no-answer"]:
        _cleanup_session(CallSid)
        return PlainTextResponse("")

    # Generate greeting
    greeting_text = "नमस्ते! मैं बोल यूपी हूँ। आपकी पेंशन संबंधी सहायता के लिए यहाँ हूँ। क्या मैं इस कॉल को AI प्रोसेसिंग के लिए रिकॉर्ड कर सकता हूँ؟"
    tts_result = await tts.synthesize(greeting_text, dialect="hindi")
    audio_url = f"{settings.PUBLIC_BASE_URL}/telephony/audio/{CallSid}/greeting.wav"

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Record
        action="{settings.PUBLIC_BASE_URL}/telephony/twilio/record"
        method="POST"
        maxLength="30"
        finishOnKey="#"
        playBeep="true"
        trimSilence="true"
        recordingStatusCallback="{settings.PUBLIC_BASE_URL}/telephony/twilio/recording-status"
    />
</Response>"""

    return Response(content=twiml, media_type="application/xml")


@router.post("/twilio/record")
async def twilio_record_webhook(
    request: Request,
    CallSid: str = Form(...),
    RecordingUrl: str = Form(...),
    RecordingDuration: str = Form(...),
    Digits: str = Form(None),
):
    """Twilio recording callback."""
    logger.info(f"Twilio recording: CallSid={CallSid}, Duration={RecordingDuration}")

    settings = get_settings()
    agent = await get_agent()
    tts = await get_tts_service()
    asr = await get_asr_service()

    context = await _get_or_create_session(CallSid, "", "twilio")

    # Download recording
    # TODO: Implement actual download from RecordingUrl
    audio_data = b"mock_audio_data"

    # Process through agent
    result = await agent.process_audio(context, audio_data)

    response_text = result.get("response", "")
    if response_text:
        tts_result = await tts.synthesize(response_text, dialect=context.dialect)
        audio_url = f"{settings.PUBLIC_BASE_URL}/telephony/audio/{CallSid}/response.wav"

        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Record
        action="{settings.PUBLIC_BASE_URL}/telephony/twilio/record"
        method="POST"
        maxLength="30"
        finishOnKey="#"
        playBeep="true"
        trimSilence="true"
    />
</Response>"""
    else:
        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Record
        action="{settings.PUBLIC_BASE_URL}/telephony/twilio/record"
        method="POST"
        maxLength="30"
        finishOnKey="#"
        playBeep="true"
        trimSilence="true"
    />
</Response>"""

    if result.get("end_call"):
        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Hangup/>
</Response>"""
        _cleanup_session(CallSid)

    return Response(content=twiml, media_type="application/xml")


@router.post("/twilio/recording-status")
async def twilio_recording_status_webhook(
    CallSid: str = Form(...),
    RecordingStatus: str = Form(...),
    RecordingUrl: str = Form(...),
    RecordingDuration: str = Form(...),
):
    """Twilio recording status callback."""
    logger.info(f"Twilio recording status: CallSid={CallSid}, Status={RecordingStatus}")
    return PlainTextResponse("OK")


@router.post("/twilio/status")
async def twilio_status_webhook(
    CallSid: str = Form(...),
    CallStatus: str = Form(...),
    From: str = Form(...),
    To: str = Form(...),
    Duration: str = Form(None),
):
    """Twilio call status callback."""
    logger.info(f"Twilio status: CallSid={CallSid}, Status={CallStatus}, Duration={Duration}")

    if CallStatus in ["completed", "failed", "busy", "no-answer"]:
        _cleanup_session(CallSid)

    return PlainTextResponse("OK")


# ==================== WhatsApp Webhooks ====================


@router.post("/whatsapp")
async def whatsapp_webhook(
    request: Request,
    From: str = Form(...),
    To: str = Form(...),
    Body: str = Form(...),
    MessageSid: str = Form(...),
    MediaUrl0: str = Form(None),
    MediaContentType0: str = Form(None),
):
    """
    WhatsApp webhook (Meta Cloud API / Twilio).
    Handles both text and audio messages.
    """
    logger.info(f"WhatsApp message: From={From}, Body={Body[:50] if Body else 'None'}")

    settings = get_settings()
    agent = await get_agent()
    tts = await get_tts_service()
    asr = await get_asr_service()

    # Use MessageSid as session identifier
    session_id = f"whatsapp-{From}"
    context = _active_sessions.get(session_id)

    if not context:
        context = AgentContext(
            session_id=session_id,
            phone_number=From,
        )
        _active_sessions[session_id] = context

        # Send consent message on first contact
        if settings.WHATSAPP_SEND_CONSENT:
            consent_msg = "नमस्ते! मैं बोल यूपी हूँ। आपकी पेंशन संबंधी सहायता के लिए यहाँ हूँ। क्या मैं इस चैट को AI प्रोसेसिंग के लिए उपयोग कर सकता हूँ?"
            # TODO: Send via WhatsApp API
            logger.info(f"Would send consent to {From}: {consent_msg}")

    # Handle audio message
    if MediaUrl0 and MediaContentType0 and "audio" in MediaContentType0:
        # Download audio from MediaUrl0
        # TODO: Implement actual download
        audio_data = b"mock_audio_data"
        result = await agent.process_audio(context, audio_data)
    else:
        # Handle text message
        result = await agent.process_text(context, Body or "")

    response_text = result.get("response", "")

    # Send response back via WhatsApp
    if response_text:
        # TODO: Send via WhatsApp API (Meta Cloud API or Twilio)
        logger.info(f"Would send WhatsApp response to {From}: {response_text}")

    # Handle end of conversation
    if result.get("end_call"):
        _cleanup_session(session_id)

    return PlainTextResponse("OK")


@router.get("/whatsapp/verify")
async def whatsapp_verify_webhook(
    hub_mode: str = None,
    hub_challenge: str = None,
    hub_verify_token: str = None,
):
    """WhatsApp webhook verification (Meta Cloud API)."""
    settings = get_settings()

    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        logger.info("WhatsApp webhook verified")
        return PlainTextResponse(hub_challenge)

    logger.warning("WhatsApp webhook verification failed")
    raise HTTPException(status_code=403, detail="Verification failed")


# ==================== Audio Serving ====================


@router.get("/audio/{call_sid}/{filename}")
async def serve_audio(call_sid: str, filename: str):
    """Serve generated audio files."""
    # TODO: Implement actual audio file serving from cache/storage
    # For now, return empty response
    from fastapi.responses import Response

    return Response(content=b"", media_type="audio/wav")


# ==================== WebSocket for Real-time ====================


@router.websocket("/ws/{call_sid}")
async def telephony_websocket(websocket, call_sid: str):
    """WebSocket for real-time audio streaming."""
    await websocket.accept()

    settings = get_settings()
    agent = await get_agent()
    tts = await get_tts_service()
    asr = await get_asr_service()

    context = await _get_or_create_session(call_sid, "", "websocket")

    try:
        while True:
            # Receive audio chunk
            data = await websocket.receive_bytes()

            # Process through ASR (streaming)
            # TODO: Implement streaming ASR

            # For now, accumulate and process at end
            # This is a simplified version

    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        _cleanup_session(call_sid)
        await websocket.close()
