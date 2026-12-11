"""PRD Section 16 acceptance tests for Bol UP."""

import sys
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.middleware import PrivacyMiddleware
from app.services.agent_core import (
    Agent,
    AgentContext,
    ConversationState,
    ToolExecutor,
    ToolName,
)
from app.services.dialect_detector import DialectDetector
from app.services.normalizer import DialectNormalizer, IntentType
from mock_gov.main import app as mock_gov_app


@pytest.mark.asyncio
async def test_fr4_fr5_dialect_detection():
    """FR4/FR5: Dialect ID >= 8/10 for Bhojpuri and Awadhi with confidence."""
    detector = DialectDetector()
    await detector.initialize()

    bhojpuri_samples = [
        "हमार पेंशन तीन महीना से नइखे मिलल",
        "तोहार नाम का बा",
        "केहु बा का इहाँ",
        "कइसे शिकायत दर्ज कइल जाई",
        "हमार पैसा अभी ले नइखे आईल",
        "का हमार पेंशन गइल बा",
        "कवन योजना बा हमरा खातिर",
        "कहाँ जाके देखल जाई",
        "हम त बहुत दिन से सोवत बानी नाहीं नइखे",
        "तोरा पेंशन के का भइल बा",
    ]
    awadhi_samples = [
        "मोर पेंशन नाहीं आईल है",
        "हमार काम कइसे होई नाहीं",
        "कोउ है का इहाँ",
        "का तोहार पैसा आयो है",
        "कहुँ जाके देख्यो जाई",
        "हमार कागज खो गयो है",
        "तोर पेंशन काहे नाहीं आयो",
        "कैसे शिकायत कियो जाई",
        "हमार नाम सूची में नाहीं है",
        "चलो देख्यो का भयो है",
    ]

    bho_results = [await detector.detect(s) for s in bhojpuri_samples]
    awa_results = [await detector.detect(s) for s in awadhi_samples]
    bho_hits = sum(1 for r in bho_results if r["dialect"] == "bhojpuri")
    awa_hits = sum(1 for r in awa_results if r["dialect"] == "awadhi")
    assert bho_hits >= 8, f"Bhojpuri hits {bho_hits}/10 < 8"
    assert awa_hits >= 8, f"Awadhi hits {awa_hits}/10 < 8"


def test_fr6_month_count_extraction():
    """FR6: Month count extracted correctly in >= 9/10 dialect sentences."""
    normalizer = DialectNormalizer()
    cases = [
        ("हमार पेंशन 3 महीना से नइखे मिलल", 3),
        ("तीन महीना से पैसा नाहीं आयो", 3),
        ("पेंशन 2 महीना से पेंडिंग बा", 2),
        ("दो महीना हो गइल पेंशन नइखे आईल", 2),
        ("चार महीना से पेंशन रुका है", 4),
        ("5 महीना से पैसा नहीं मिला", 5),
        ("पांच महीना से शिकायत है", 5),
        ("एक महीना से पेंशन नहीं आई", 1),
        ("6 महीना से वृद्धा पेंशन बंद बा", 6),
        ("दस महीना से पैसा नइखे मिलल", 10),
    ]
    correct = sum(
        1
        for text, expected in cases
        if normalizer.normalize(text, "bhojpuri", 0.9).entities.get("month_count") == expected
    )
    assert correct >= 9, f"Month extraction {correct}/10 < 9"


def test_fr8_intent_accuracy_30_utterances():
    """FR8: >= 85% intent accuracy on 30 scripted utterances."""
    normalizer = DialectNormalizer()
    utterances = [
        ("हमार पेंशन तीन महीना से नइखे मिलल", IntentType.PENSION_STATUS),
        ("मोर पेंशन स्टेटस बताओ", IntentType.PENSION_STATUS),
        ("पेंशन चेक करा के बा", IntentType.PENSION_STATUS),
        ("हमार पेंशन काहे पेंडिंग बा", IntentType.PENSION_STATUS),
        ("पेंशन आयो है कि नाहीं", IntentType.PENSION_STATUS),
        ("वृद्धा पेंशन का स्टेटस क्या है", IntentType.PENSION_STATUS),
        ("पेंशन मिली या नहीं", IntentType.PENSION_STATUS),
        ("विधवा पेंशन चेक करना है", IntentType.PENSION_STATUS),
        ("शिकायत दर्ज करा के बा", IntentType.FILE_GRIEVANCE),
        ("मेरा शिकायत लिख दो पेंशन नहीं मिली", IntentType.FILE_GRIEVANCE),
        ("पेंशन नइखे मिलल कम्प्लेन करे के बा", IntentType.FILE_GRIEVANCE),
        ("शिकायत फाइल करना है", IntentType.FILE_GRIEVANCE),
        ("प्रॉब्लम है शिकायत दर्ज करो", IntentType.FILE_GRIEVANCE),
        ("कम्प्लेन लिखवा दो भाई", IntentType.FILE_GRIEVANCE),
        ("योजना के बारे में जानकारी चाही", IntentType.SCHEME_INFO),
        ("किसान सम्मान निधि योजना क्या है", IntentType.SCHEME_INFO),
        ("सरकारी स्कीम बताओ", IntentType.SCHEME_INFO),
        ("वृद्धा पेंशन योजना की पात्रता क्या है", IntentType.SCHEME_INFO),
        ("विधवा पेंशन स्कीम की जानकारी दो", IntentType.SCHEME_INFO),
        ("कौन कौन सी योजना है", IntentType.SCHEME_INFO),
        ("इंसान से बात कराओ", IntentType.TALK_TO_HUMAN),
        ("ऑपरेटर से बात करनी है", IntentType.TALK_TO_HUMAN),
        ("कस्टमर केयर से जोड़ो", IntentType.TALK_TO_HUMAN),
        ("एजेंट से बात करा दीजिए", IntentType.TALK_TO_HUMAN),
        ("ह्यूमन सपोर्ट चाहिए", IntentType.TALK_TO_HUMAN),
        ("अरे भाई कवनो आदमी से बात कराओ", IntentType.TALK_TO_HUMAN),
        ("अब्बड़ डब्बड़ खिचड़ी", IntentType.UNKNOWN),
        ("आज मौसम बहुत अच्छा है", IntentType.UNKNOWN),
        ("क्रिकेट मैच कब है", IntentType.UNKNOWN),
        ("ब्लू टिक टॉक जिंगल", IntentType.UNKNOWN),
    ]
    correct = sum(
        1 for text, expected in utterances if normalizer.normalize(text).intent == expected
    )
    accuracy = correct / len(utterances)
    assert accuracy >= 0.85, f"Intent accuracy {accuracy:.2%} ({correct}/30) < 85%"


@pytest.mark.asyncio
async def test_fr9_fixed_tool_list_rejects_unknown():
    """FR9: Unknown tool calls fail at ToolExecutor level."""
    executor = ToolExecutor()
    ctx = AgentContext(session_id="test-fr9")
    res = await executor.execute("delete_database", {}, ctx)  # type: ignore[arg-type]
    assert res.success is False
    assert "Unknown tool" in (res.error or "")


@pytest.mark.asyncio
async def test_fr10_confirm_before_act_tool_and_agent():
    """FR10: submit_grievance rejects confirmed=false; deny or empty yes never submits."""
    executor = ToolExecutor()
    ctx = AgentContext(session_id="test-fr10-tool")
    res = await executor.execute(
        ToolName.FILE_GRIEVANCE,
        {"phone": "9000000001", "issue_code": "PENSION_DELAY", "months": 3, "confirmed": False},
        ctx,
    )
    assert res.success is False
    assert "confirmed=false" in (res.error or "")

    # Agent state machine: deny at CONFIRM never calls FILE_GRIEVANCE
    called = []

    class SpyExecutor(ToolExecutor):
        async def execute(self, tool, params, context):
            called.append(tool)
            return await super().execute(tool, params, context)

    agent = Agent(tool_executor=SpyExecutor())
    await agent.initialize()

    ctx_deny = AgentContext(
        session_id="test-deny",
        current_state=ConversationState.CONFIRM,
        consent_given=True,
        pending_confirmation={
            "action": "file_grievance",
            "data": {"phone": "9000000001", "issue_code": "PENSION_DELAY", "months": 3},
        },
    )
    out_deny = await agent.process_text(ctx_deny, "नहीं")
    assert out_deny["state"] == ConversationState.LISTEN.value
    assert ToolName.FILE_GRIEVANCE not in called

    # Say "yes" without pending draft -> nothing submitted
    ctx_empty = AgentContext(
        session_id="test-empty-yes",
        current_state=ConversationState.CONFIRM,
        consent_given=True,
        pending_confirmation=None,
    )
    out_empty = await agent.process_text(ctx_empty, "हाँ")
    assert out_empty["state"] == ConversationState.LISTEN.value
    assert ToolName.FILE_GRIEVANCE not in called


@pytest.mark.asyncio
async def test_fr11_two_unclear_turns_handoff():
    """FR11: Two unclear turns in a row offer human callback/handoff."""
    agent = Agent()
    await agent.initialize()
    ctx = AgentContext(
        session_id="test-fr11",
        current_state=ConversationState.LISTEN,
        consent_given=True,
    )
    r1 = await agent.process_text(ctx, "ब्लू डब्बू चिड़िया")
    assert r1["state"] == ConversationState.CLARIFY.value

    # Second unclear turn (LISTEN -> CLARIFY already happened, force LISTEN/UNDERSTAND or CLARIFY)
    ctx.current_state = ConversationState.LISTEN
    r2 = await agent.process_text(ctx, "अब्बड़ डब्बड़ कुछ भी")
    assert r2["state"] == ConversationState.CLOSE.value
    assert ctx.handoff_case_id is not None
    assert ctx.handoff_case_id.startswith("HANDOFF-")


@pytest.mark.asyncio
async def test_fr14_consent_line_at_call_start():
    """FR14: Consent line plays before any processing."""
    agent = Agent()
    await agent.initialize()
    ctx = AgentContext(session_id="test-fr14")
    r1 = await agent.process_text(ctx, "")
    assert r1["state"] == ConversationState.GREET_CONSENT.value
    assert "AI" in r1["response"]
    assert ctx.consent_given is False


@pytest.mark.asyncio
async def test_fr15_pii_redaction_in_transcript():
    """FR15: Transcripts redact phone numbers and Aadhaar numbers."""
    raw = "मेरा नंबर 9000000001 और आधार 123456789012 है"
    redacted = PrivacyMiddleware.redact_transcript(raw)
    assert "9000000001" not in redacted
    assert "123456789012" not in redacted
    assert "[PHONE]" in redacted

    agent = Agent()
    await agent.initialize()
    ctx = AgentContext(
        session_id="test-fr15",
        current_state=ConversationState.LISTEN,
        consent_given=True,
    )
    await agent.process_text(ctx, "मेरा फोन 9000000001 है")
    assert "9000000001" not in ctx.transcript[0]["text"]


def test_mock_gov_end_to_end_and_latency():
    """Verify mock_gov pension, confirm-before-act grievance, and scheme search."""
    client = TestClient(mock_gov_app)
    t0 = time.perf_counter()

    r_pension = client.get("/pension/status", params={"phone": "9000000001"})
    assert r_pension.status_code == 200
    assert r_pension.json()["status"] == "HELD"
    assert r_pension.json()["months_pending"] == 3

    r_draft = client.post(
        "/grievance/draft",
        json={"phone": "9000000001", "issue_code": "PENSION_DELAY", "months": 3},
    )
    assert r_draft.status_code == 200
    draft_id = r_draft.json()["draft_id"]

    r_reject = client.post("/grievance/submit", json={"draft_id": draft_id, "confirmed": False})
    assert r_reject.status_code == 400

    r_submit = client.post("/grievance/submit", json={"draft_id": draft_id, "confirmed": True})
    assert r_submit.status_code == 200
    assert r_submit.json()["case_id"].startswith("BUP-")

    r_schemes = client.post("/schemes/search", json={"query": "pension"})
    assert r_schemes.status_code == 200
    assert len(r_schemes.json()["results"]) >= 1

    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0
