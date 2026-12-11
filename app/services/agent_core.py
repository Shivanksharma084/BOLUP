"""Agent core for Bol UP - state machine, intent router, and tool calling layer."""

from typing import Dict, Any, List, Optional, Callable, Awaitable
from dataclasses import dataclass, field
from enum import Enum
import asyncio
import logging
import uuid
from datetime import datetime
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class ConversationState(str, Enum):
    """Conversation states per PRD FR8."""

    GREET_CONSENT = "greet_consent"
    LISTEN = "listen"
    UNDERSTAND = "understand"
    CLARIFY = "clarify"
    ACT = "act"
    READ_BACK = "read_back"
    CONFIRM = "confirm"
    EXECUTE = "execute"
    CLOSE = "close"
    HANDOFF = "handoff"
    ERROR = "error"


class ToolName(str, Enum):
    """Available tools per PRD FR9."""

    CHECK_PENSION = "check_pension"
    FILE_GRIEVANCE = "file_grievance"
    LIST_SCHEMES = "list_schemes"
    HANDOFF_HUMAN = "handoff_human"


@dataclass
class ToolResult:
    """Result from tool execution."""

    tool: ToolName
    success: bool
    data: Dict[str, Any]
    error: Optional[str] = None
    execution_time_ms: int = 0


@dataclass
class AgentContext:
    """Conversation context carried through states."""

    session_id: str
    user_id: Optional[str] = None
    phone_number: Optional[str] = None
    dialect: str = "hindi"
    dialect_confidence: float = 0.0

    # Pension context
    aadhaar_last4: Optional[str] = None
    pension_id: Optional[str] = None
    scheme_id: Optional[str] = None

    # Grievance context
    grievance_draft: Optional[Dict[str, Any]] = None
    issue_code: Optional[str] = None
    month_count: Optional[int] = None

    # State tracking
    current_state: ConversationState = ConversationState.GREET_CONSENT
    previous_state: Optional[ConversationState] = None
    turn_count: int = 0
    unclear_count: int = 0
    consent_given: bool = False
    consent_recorded: bool = False

    # Transcript
    transcript: List[Dict[str, Any]] = field(default_factory=list)

    # Pending confirmation
    pending_confirmation: Optional[Dict[str, Any]] = None

    # Handoff
    handoff_reason: Optional[str] = None
    handoff_case_id: Optional[str] = None


class StateHandler(ABC):
    """Base class for state handlers."""

    @abstractmethod
    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        """Handle input in this state. Returns dict with next_state, response, tool_calls, etc."""
        pass

    @abstractmethod
    def can_handle(self, state: ConversationState) -> bool:
        """Check if this handler can handle the given state."""
        pass


class GreetConsentHandler(StateHandler):
    """Handle greeting and consent collection."""

    GREETINGS = {
        "hindi": "नमस्ते! मैं बोल यूपी हूँ। आपकी पेंशन संबंधी सहायता के लिए यहाँ हूँ। क्या मैं इस कॉल को AI प्रोसेसिंग के लिए रिकॉर्ड कर सकता हूँ?",
        "bhojpuri": "प्रणाम! हम बोल यूपी बानी। तोहार पेंशन के मदद खातिर यहाँ बानी। का हम ई कॉल के AI प्रोसेसिंग खातिर रिकॉर्ड कर सकत बानी?",
        "awadhi": "प्रणाम! हम बोल यूपी हई। तोहार पेंशन के सहायता खातिर यहाँ हई। का हम ई कॉल के AI प्रोसेसिंग खातिर रिकॉर्ड कर सकत हई?",
    }

    CONFIRM_RESPONSES = ["हाँ", "हां", "जी", "हाँजी", "ठीक", "बिल्कुल", "जरूर", "हौ", "हाँजी"]
    DENY_RESPONSES = ["नहीं", "ना", "नहीं चाहिए", "मत करो", "रहने दो", "नाहीं"]

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.GREET_CONSENT

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        if context.turn_count == 0:
            # First turn - send greeting
            greeting = self.GREETINGS.get(context.dialect, self.GREETINGS["hindi"])
            context.turn_count += 1
            return {
                "next_state": ConversationState.GREET_CONSENT,
                "response": greeting,
                "tool_calls": [],
                "wait_for_input": True,
            }

        # Check consent response
        intent = normalized.intent if normalized else None
        text_lower = input_text.lower().strip()

        if intent == normalized.intent.__class__.CONFIRM or any(
            r in text_lower for r in self.CONFIRM_RESPONSES
        ):
            context.consent_given = True
            context.consent_recorded = True
            logger.info(f"Consent given for session {context.session_id}")
            return {
                "next_state": ConversationState.LISTEN,
                "response": "धन्यवाद! कृपया बताएं मैं कैसे मदद कर सकता हूँ।",
                "tool_calls": [],
                "wait_for_input": True,
            }

        if intent == normalized.intent.__class__.DENY or any(
            r in text_lower for r in self.DENY_RESPONSES
        ):
            context.consent_given = False
            return {
                "next_state": ConversationState.CLOSE,
                "response": "कोई बात नहीं। आप जब चाहें वापस कॉल कर सकते हैं। नमस्ते!",
                "tool_calls": [],
                "wait_for_input": False,
                "end_call": True,
            }

        # Unclear response - ask again
        return {
            "next_state": ConversationState.GREET_CONSENT,
            "response": "कृपया 'हाँ' या 'नहीं' में जवाब दें। क्या मैं इस कॉल को रिकॉर्ड कर सकता हूँ?",
            "tool_calls": [],
            "wait_for_input": True,
        }


class ListenHandler(StateHandler):
    """Listen for user input - mainly a pass-through to understand."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.LISTEN

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        context.turn_count += 1
        return {
            "next_state": ConversationState.UNDERSTAND,
            "response": "",
            "tool_calls": [],
            "wait_for_input": False,
            "auto_advance": True,
        }


class UnderstandHandler(StateHandler):
    """Understand intent and entities from normalized input."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.UNDERSTAND

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        intent = normalized.intent
        entities = normalized.entities
        confidence = normalized.intent_confidence

        logger.info(
            f"Session {context.session_id}: Intent={intent.value}, Confidence={confidence:.2f}, Entities={entities}"
        )

        # Store entities in context
        if "month_count" in entities:
            context.month_count = entities["month_count"]
        if "scheme_name" in entities:
            context.scheme_id = entities["scheme_name"]
        # Don't store issue_code from initial intent classification (often "OTHER")
        # Issue code will be collected explicitly in ClarifyHandler for accurate categorization
        # if "issue_code" in entities and entities["issue_code"] != "OTHER":
        #     context.issue_code = entities["issue_code"]

        # Low confidence - clarify or handoff after 2 unclear turns (FR11)
        if confidence < 0.5:
            context.unclear_count += 1
            if context.unclear_count >= 2:
                return await self._initiate_handoff(context, "two_unclear_turns")
            return {
                "next_state": ConversationState.CLARIFY,
                "response": "मुझे समझ नहीं आया। कृपया फिर से बताएं - आप पेंशन स्टेटस चेक करना चाहते हैं, शिकायत दर्ज करना चाहते हैं, या योजना की जानकारी चाहते हैं?",
                "tool_calls": [],
                "wait_for_input": True,
            }

        # Route based on intent
        if intent == intent.__class__.PENSION_STATUS:
            context.unclear_count = 0
            if not context.phone_number:
                context._expecting = "phone_number"
                context._pending_intent = "pension_status"
                return {
                    "next_state": ConversationState.CLARIFY,
                    "response": "पेंशन स्टेटस चेक करने के लिए, कृपया अपना 10 अंकों का फोन नंबर बताएं।",
                    "tool_calls": [],
                    "wait_for_input": True,
                }
            return await self._check_pension(context)

        elif intent == intent.__class__.FILE_GRIEVANCE:
            context.unclear_count = 0
            context._pending_intent = "file_grievance"
            return await self._prepare_grievance(context, normalized)

        elif intent == intent.__class__.SCHEME_INFO:
            context.unclear_count = 0
            return await self._list_schemes(context)

        elif intent == intent.__class__.TALK_TO_HUMAN:
            context.unclear_count = 0
            return await self._initiate_handoff(context, "user_requested_human")

        elif intent == intent.__class__.GREETING:
            context.unclear_count = 0
            return {
                "next_state": ConversationState.LISTEN,
                "response": "नमस्ते! कैसे मदद कर सकता हूँ?",
                "tool_calls": [],
                "wait_for_input": True,
            }

        else:
            context.unclear_count += 1
            if context.unclear_count >= 2:
                return await self._initiate_handoff(context, "two_unclear_turns")
            return {
                "next_state": ConversationState.CLARIFY,
                "response": "मैं समझ नहीं पाया। कृपया बताएं - पेंशन स्टेटस, शिकायत दर्ज, या योजना जानकारी?",
                "tool_calls": [],
                "wait_for_input": True,
            }

    async def _check_pension(self, context: AgentContext) -> Dict[str, Any]:
        return {
            "next_state": ConversationState.ACT,
            "response": "",
            "tool_calls": [
                {
                    "tool": ToolName.CHECK_PENSION,
                    "params": {
                        "phone": context.phone_number,
                    },
                }
            ],
            "wait_for_input": False,
            "auto_advance": True,
        }

    async def _prepare_grievance(self, context: AgentContext, normalized: Any) -> Dict[str, Any]:
        # Check if we have required info
        if not context.phone_number:
            context._expecting = "phone_number"
            context._pending_intent = "file_grievance"
            return {
                "next_state": ConversationState.CLARIFY,
                "response": "शिकायत दर्ज करने के लिए, कृपया अपना 10 अंकों का फोन नंबर बताएं।",
                "tool_calls": [],
                "wait_for_input": True,
            }

        if not context.issue_code:
            context._expecting = "issue_code"
            return {
                "next_state": ConversationState.CLARIFY,
                "response": "कृपया बताएं समस्या क्या है - पेंशन नहीं मिली (देरी), रिजेक्ट हुई, गलत रकम, या दस्तावेज खो गए?",
                "tool_calls": [],
                "wait_for_input": True,
            }

        # Build grievance draft
        context.grievance_draft = {
            "phone": context.phone_number,
            "scheme_id": context.scheme_id or "old_age_pension",
            "issue_code": context.issue_code,
            "months": context.month_count or 0,
            "description": normalized.canonical_text,
        }

        return {
            "next_state": ConversationState.READ_BACK,
            "response": "",
            "tool_calls": [],
            "wait_for_input": False,
            "auto_advance": True,
        }

    async def _list_schemes(self, context: AgentContext) -> Dict[str, Any]:
        return {
            "next_state": ConversationState.ACT,
            "response": "",
            "tool_calls": [{"tool": ToolName.LIST_SCHEMES, "params": {"query": "pension"}}],
            "wait_for_input": False,
            "auto_advance": True,
        }

    async def _initiate_handoff(self, context: AgentContext, reason: str) -> Dict[str, Any]:
        context.handoff_reason = reason
        return {
            "next_state": ConversationState.HANDOFF,
            "response": "",
            "tool_calls": [{"tool": ToolName.HANDOFF_HUMAN, "params": {"reason": reason}}],
            "wait_for_input": False,
            "auto_advance": True,
        }


class ClarifyHandler(StateHandler):
    """Handle clarification requests."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.CLARIFY

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        context.turn_count += 1
        expecting = getattr(context, "_expecting", None)

        if expecting == "phone_number":
            import re

            match = re.search(r"\b(\d{10})\b", input_text)
            if match:
                context.phone_number = match.group(1)
                context.unclear_count = 0
                pending_intent = getattr(context, "_pending_intent", None)
                if pending_intent == "pension_status":
                    return await self._check_pension(context)
                elif pending_intent == "file_grievance":
                    return await self._prepare_grievance(context)
                return {
                    "next_state": ConversationState.UNDERSTAND,
                    "response": "",
                    "tool_calls": [],
                    "wait_for_input": False,
                    "auto_advance": True,
                }
            context.unclear_count += 1
            if context.unclear_count >= 2:
                context.handoff_reason = "two_unclear_turns"
                return {
                    "next_state": ConversationState.HANDOFF,
                    "response": "",
                    "tool_calls": [],
                    "wait_for_input": False,
                    "auto_advance": True,
                }
            return {
                "next_state": ConversationState.CLARIFY,
                "response": "कृपया 10 अंकों का फोन नंबर बताएं (जैसे: 9000000001)।",
                "tool_calls": [],
                "wait_for_input": True,
            }

        elif expecting == "issue_code":
            # Map response to issue code
            text_lower = input_text.lower()
            if any(w in text_lower for w in ["नहीं मिल", "देरी", "पेंडिंग", "नइखे मिलल"]):
                context.issue_code = "PENSION_DELAY"
            elif any(w in text_lower for w in ["रिजेक्ट", "अस्वीकृत", "नामंजूर"]):
                context.issue_code = "PENSION_REJECTED"
            elif any(w in text_lower for w in ["गलत", "कम", "रकम"]):
                context.issue_code = "AMOUNT_INCORRECT"
            elif any(w in text_lower for w in ["दस्तावेज", "कागज", "डॉक्यूमेंट", "खो"]):
                context.issue_code = "DOCUMENT_LOST"
            else:
                context.issue_code = "OTHER"

            # After getting issue_code, go to READ_BACK for grievance confirmation
            return await self._prepare_grievance(context)

        # Generic clarification
        return {
            "next_state": ConversationState.UNDERSTAND,
            "response": "",
            "tool_calls": [],
            "wait_for_input": False,
            "auto_advance": True,
        }

    async def _check_pension(self, context: AgentContext) -> Dict[str, Any]:
        return {
            "next_state": ConversationState.ACT,
            "response": "",
            "tool_calls": [
                {
                    "tool": ToolName.CHECK_PENSION,
                    "params": {
                        "phone": context.phone_number,
                    },
                }
            ],
            "wait_for_input": False,
            "auto_advance": True,
        }

    async def _prepare_grievance(self, context: AgentContext) -> Dict[str, Any]:
        if not context.phone_number:
            context._expecting = "phone_number"
            context._pending_intent = "file_grievance"
            return {
                "next_state": ConversationState.CLARIFY,
                "response": "शिकायत दर्ज करने के लिए, कृपया अपना 10 अंकों का फोन नंबर बताएं।",
                "tool_calls": [],
                "wait_for_input": True,
            }

        if not context.issue_code:
            context._expecting = "issue_code"
            return {
                "next_state": ConversationState.CLARIFY,
                "response": "कृपया बताएं समस्या क्या है - पेंशन नहीं मिली (देरी), रिजेक्ट हुई, गलत रकम, या दस्तावेज खो गए?",
                "tool_calls": [],
                "wait_for_input": True,
            }

        # Build grievance draft
        context.grievance_draft = {
            "phone": context.phone_number,
            "scheme_id": context.scheme_id or "old_age_pension",
            "issue_code": context.issue_code,
            "months": context.month_count or 0,
            "description": "User requested grievance",
        }
        return {
            "next_state": ConversationState.READ_BACK,
            "response": "",
            "tool_calls": [],
            "wait_for_input": False,
            "auto_advance": True,
        }


class ActHandler(StateHandler):
    """Execute tools and get results."""

    def __init__(self, tool_executor: "ToolExecutor"):
        self.tool_executor = tool_executor

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.ACT

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        # Tool calls should have been queued by previous state
        tool_calls = getattr(context, "_pending_tool_calls", [])
        context._pending_tool_calls = []

        results = []
        for call in tool_calls:
            result = await self.tool_executor.execute(call["tool"], call["params"], context)
            results.append(result)

        # Store results for read_back
        context._last_tool_results = results

        # Check if any tool failed
        failed = [r for r in results if not r.success]
        if failed:
            return {
                "next_state": ConversationState.ERROR,
                "response": f"माफ करें, एक त्रुटि हुई: {failed[0].error}",
                "tool_calls": [],
                "wait_for_input": True,
            }

        return {
            "next_state": ConversationState.READ_BACK,
            "response": "",
            "tool_calls": [],
            "wait_for_input": False,
            "auto_advance": True,
        }


class ReadBackHandler(StateHandler):
    """Read back tool results to user for confirmation."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.READ_BACK

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        results = getattr(context, "_last_tool_results", [])

        if not results:
            # No tool results - might be grievance draft readback
            if context.grievance_draft:
                return await self._readback_grievance(context)
            return {
                "next_state": ConversationState.LISTEN,
                "response": "कुछ और मदद चाहिए?",
                "tool_calls": [],
                "wait_for_input": True,
            }

        # Build readback from tool results
        responses = []
        for result in results:
            if result.tool == ToolName.CHECK_PENSION:
                data = result.data
                status = data.get("status", "UNKNOWN")
                if status == "ACTIVE":
                    responses.append(
                        f"आपकी पेंशन ({data.get('scheme', '')}) सक्रिय है।"
                    )
                elif status in ("HELD", "PENDING"):
                    responses.append(
                        f"आपकी पेंशन रुकी हुई ({status}) है। कारण: {data.get('reason') or data.get('hold_reason', 'N/A')}, बकाया महीने: {data.get('months_pending', 0)}।"
                    )
                elif status == "REJECTED":
                    responses.append(
                        f"पेंशन अस्वीकृत हुई। कारण: {data.get('reason') or data.get('reject_reason', 'N/A')}।"
                    )
                else:
                    responses.append(f"पेंशन स्टेटस: {status}।")

            elif result.tool == ToolName.LIST_SCHEMES:
                schemes = result.data.get("results") or result.data.get("schemes", [])
                if schemes:
                    scheme_list = ", ".join([s.get("name", "") for s in schemes])
                    responses.append(f"उपलब्ध योजनाएं: {scheme_list}।")
                else:
                    responses.append("कोई योजना उपलब्ध नहीं है।")

            elif result.tool == ToolName.FILE_GRIEVANCE:
                case_id = result.data.get("case_id")
                context.handoff_case_id = case_id
                responses.append(f"शिकायत दर्ज हो गई। केस आईडी: {case_id}। इसे नोट कर लें।")

            elif result.tool == ToolName.HANDOFF_HUMAN:
                case_id = result.data.get("case_id")
                context.handoff_case_id = case_id
                responses.append(
                    f"मानव ऑपरेटर से कनेक्ट कर रहे हैं। केस आईडी: {case_id}। अनुमानित कॉलबैक: {result.data.get('estimated_callback', '24 घंटे')}।"
                )

        readback_text = " ".join(responses)

        # If this was a grievance filing AND we're waiting for confirmation (pre-execution),
        # ask for confirmation. If confirmation already happened and we just executed,
        # just show the result and continue.
        if any(r.tool == ToolName.FILE_GRIEVANCE for r in results):
            if context.pending_confirmation and context.pending_confirmation.get("action") == "file_grievance":
                # Pre-execution: ask for confirmation
                return {
                    "next_state": ConversationState.CONFIRM,
                    "response": readback_text + " क्या आप पुष्टि करते हैं कि यह शिकायत दर्ज की जाए?",
                    "tool_calls": [],
                    "wait_for_input": True,
                }
            else:
                # Post-execution: grievance was filed, show case_id and continue
                return {
                    "next_state": ConversationState.LISTEN,
                    "response": readback_text + " कुछ और मदद चाहिए?",
                    "tool_calls": [],
                    "wait_for_input": True,
                }

        context._last_tool_results = []
        # For other tools, just inform and continue
        return {
            "next_state": ConversationState.LISTEN,
            "response": readback_text + " कुछ और मदद चाहिए?",
            "tool_calls": [],
            "wait_for_input": True,
        }

    async def _readback_grievance(self, context: AgentContext) -> Dict[str, Any]:
        draft = context.grievance_draft
        readback = (
            f"मैं शिकायत दर्ज करूँगा: "
            f"योजना: {draft['scheme_id']}, "
            f"समस्या: {draft['issue_code']}, "
            f"महीने: {draft.get('months', 0)}। "
            f"क्या मैं इसे दर्ज करूँ? हाँ या नहीं कहें।"
        )
        context.pending_confirmation = {
            "action": "file_grievance",
            "data": draft,
        }
        return {
            "next_state": ConversationState.CONFIRM,
            "response": readback,
            "tool_calls": [],
            "wait_for_input": True,
        }


class ConfirmHandler(StateHandler):
    """Handle user confirmation before executing actions."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.CONFIRM

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        context.turn_count += 1
        text_lower = input_text.lower().strip()

        confirm_words = [
            "हाँ",
            "हां",
            "जी",
            "हाँजी",
            "ठीक",
            "बिल्कुल",
            "जरूर",
            "हौ",
            "करो",
            "दर्ज करो",
            "भेजो",
        ]
        deny_words = ["नहीं", "ना", "नहीं चाहिए", "मत करो", "रहने दो", "नाहीं", "नहीं करो"]

        confirmed = any(w in text_lower for w in confirm_words)
        denied = any(w in text_lower for w in deny_words)

        if normalized and normalized.intent == normalized.intent.__class__.CONFIRM:
            confirmed = True
        elif normalized and normalized.intent == normalized.intent.__class__.DENY:
            denied = True

        if confirmed:
            action = (
                context.pending_confirmation.get("action") if context.pending_confirmation else None
            )
            if action == "file_grievance":
                params = dict(context.pending_confirmation["data"])
                params["confirmed"] = True
                context._pending_tool_calls = [
                    {
                        "tool": ToolName.FILE_GRIEVANCE,
                        "params": params,
                    }
                ]
                context.pending_confirmation = None
                context.grievance_draft = None
                context.unclear_count = 0
                return {
                    "next_state": ConversationState.ACT,
                    "response": "",
                    "tool_calls": [],
                    "wait_for_input": False,
                    "auto_advance": True,
                }
            # FR10: Say "yes" without any pending draft -> nothing is submitted
            return {
                "next_state": ConversationState.LISTEN,
                "response": "अभी कोई शिकायत ड्राफ्ट लंबित नहीं है। बताएं मैं कैसे मदद कर सकता हूँ?",
                "tool_calls": [],
                "wait_for_input": True,
            }

        if denied:
            context.pending_confirmation = None
            context.grievance_draft = None
            context.unclear_count = 0
            return {
                "next_state": ConversationState.LISTEN,
                "response": "ठीक है, शिकायत दर्ज नहीं की गई। कुछ और मदद चाहिए?",
                "tool_calls": [],
                "wait_for_input": True,
            }

        # Unclear
        context.unclear_count += 1
        if context.unclear_count >= 2:
            context.pending_confirmation = None
            context.handoff_reason = "two_unclear_turns"
            return {
                "next_state": ConversationState.HANDOFF,
                "response": "",
                "tool_calls": [],
                "wait_for_input": False,
                "auto_advance": True,
            }
        return {
            "next_state": ConversationState.CONFIRM,
            "response": "कृपया 'हाँ' या 'नहीं' में जवाब दें।",
            "tool_calls": [],
            "wait_for_input": True,
        }


class ExecuteHandler(StateHandler):
    """Execute confirmed actions (same as Act but for confirmed actions)."""

    def __init__(self, tool_executor: "ToolExecutor"):
        self.tool_executor = tool_executor

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.EXECUTE

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        # Delegate to ActHandler logic
        tool_calls = getattr(context, "_pending_tool_calls", [])
        context._pending_tool_calls = []

        results = []
        for call in tool_calls:
            result = await self.tool_executor.execute(call["tool"], call["params"], context)
            results.append(result)

        context._last_tool_results = results

        failed = [r for r in results if not r.success]
        if failed:
            return {
                "next_state": ConversationState.ERROR,
                "response": f"माफ करें, एक त्रुटि हुई: {failed[0].error}",
                "tool_calls": [],
                "wait_for_input": True,
            }

        return {
            "next_state": ConversationState.READ_BACK,
            "response": "",
            "tool_calls": [],
            "wait_for_input": False,
            "auto_advance": True,
        }


class HandoffHandler(StateHandler):
    """Handle human handoff."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.HANDOFF

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        # Handoff already initiated, just inform user
        if not context.handoff_case_id:
            context.handoff_case_id = f"HANDOFF-{uuid.uuid4().hex[:8].upper()}"
        case_id = context.handoff_case_id
        return {
            "next_state": ConversationState.CLOSE,
            "response": f"आपकी रिक्वेस्ट मानव ऑपरेटर को ट्रांसफर कर दी गई है। केस आईडी: {case_id}। वे आपसे जल्द संपर्क करेंगे। धन्यवाद!",
            "tool_calls": [],
            "wait_for_input": False,
            "end_call": True,
        }


class CloseHandler(StateHandler):
    """Handle call closing."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.CLOSE

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        return {
            "next_state": ConversationState.CLOSE,
            "response": "धन्यवाद! आपका दिन शुभ हो। नमस्ते!",
            "tool_calls": [],
            "wait_for_input": False,
            "end_call": True,
        }


class ErrorHandler(StateHandler):
    """Handle errors gracefully."""

    def can_handle(self, state: ConversationState) -> bool:
        return state == ConversationState.ERROR

    async def handle(
        self, context: AgentContext, input_text: str, normalized: Any
    ) -> Dict[str, Any]:
        return {
            "next_state": ConversationState.LISTEN,
            "response": "माफ करें, कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें या मानव से बात करने के लिए कहें।",
            "tool_calls": [],
            "wait_for_input": True,
        }


class ToolExecutor:
    """Execute tools by calling external APIs."""

    def __init__(self, mock_gov_base_url: str = "http://localhost:8001"):
        self.mock_gov_base_url = mock_gov_base_url
        self._session = None

    async def _get_session(self):
        if self._session is None:
            import aiohttp

            self._session = aiohttp.ClientSession()
        return self._session

    async def execute(
        self, tool: ToolName, params: Dict[str, Any], context: AgentContext
    ) -> ToolResult:
        import time

        start = time.time()

        try:
            if tool == ToolName.CHECK_PENSION:
                result = await self._check_pension(params, context)
            elif tool == ToolName.FILE_GRIEVANCE:
                result = await self._file_grievance(params, context)
            elif tool == ToolName.LIST_SCHEMES:
                result = await self._list_schemes(params, context)
            elif tool == ToolName.HANDOFF_HUMAN:
                result = await self._handoff_human(params, context)
            else:
                raise ValueError(f"Unknown tool: {tool}")

            return ToolResult(
                tool=tool,
                success=True,
                data=result,
                execution_time_ms=int((time.time() - start) * 1000),
            )
        except Exception as e:
            logger.error(f"Tool {tool} failed: {e}")
            return ToolResult(
                tool=tool,
                success=False,
                data={},
                error=str(e),
                execution_time_ms=int((time.time() - start) * 1000),
            )

    async def _check_pension(self, params: Dict[str, Any], context: AgentContext) -> Dict[str, Any]:
        session = await self._get_session()
        url = f"{self.mock_gov_base_url}/pension/status"
        query_params = {"phone": params["phone"]}

        async with session.get(url, params=query_params) as resp:
            if resp.status == 200:
                return await resp.json()
            else:
                error = await resp.text()
                raise Exception(f"Pension check failed: {error}")

    async def _file_grievance(
        self, params: Dict[str, Any], context: AgentContext
    ) -> Dict[str, Any]:
        # PRD Section 17: submit_grievance must reject confirmed=false at the tool level
        if not params.get("confirmed", False):
            raise ValueError("submit_grievance rejected: confirmed=false")

        session = await self._get_session()
        draft_url = f"{self.mock_gov_base_url}/grievance/draft"
        draft_payload = {
            "phone": params["phone"],
            "issue_code": params["issue_code"],
            "months": params.get("months") or 0,
        }

        async with session.post(draft_url, json=draft_payload) as resp:
            if resp.status not in (200, 201):
                error = await resp.text()
                raise Exception(f"Grievance draft failed: {error}")
            draft_data = await resp.json()

        submit_url = f"{self.mock_gov_base_url}/grievance/submit"
        submit_payload = {
            "draft_id": draft_data["draft_id"],
            "confirmed": True,
        }
        async with session.post(submit_url, json=submit_payload) as resp:
            if resp.status in (200, 201):
                return await resp.json()
            error = await resp.text()
            raise Exception(f"Grievance submit failed: {error}")

    async def _list_schemes(self, params: Dict[str, Any], context: AgentContext) -> Dict[str, Any]:
        session = await self._get_session()
        url = f"{self.mock_gov_base_url}/schemes/search"
        payload = {"query": params.get("query", "pension")}

        async with session.post(url, json=payload) as resp:
            if resp.status == 200:
                return await resp.json()
            else:
                error = await resp.text()
                raise Exception(f"Schemes list failed: {error}")

    async def _handoff_human(self, params: Dict[str, Any], context: AgentContext) -> Dict[str, Any]:
        # Generate case ID for handoff
        import uuid

        case_id = f"HANDOFF-{uuid.uuid4().hex[:8].upper()}"
        return {
            "case_id": case_id,
            "estimated_callback": "24 hours",
            "reason": params.get("reason", "user_requested"),
        }

    async def close(self):
        if self._session:
            await self._session.close()


class Agent:
    """Main agent orchestrating the conversation state machine."""

    def __init__(self, tool_executor: Optional[ToolExecutor] = None):
        self.tool_executor = tool_executor or ToolExecutor()

        # Initialize state handlers
        self.handlers: Dict[ConversationState, StateHandler] = {
            ConversationState.GREET_CONSENT: GreetConsentHandler(),
            ConversationState.LISTEN: ListenHandler(),
            ConversationState.UNDERSTAND: UnderstandHandler(),
            ConversationState.CLARIFY: ClarifyHandler(),
            ConversationState.ACT: ActHandler(self.tool_executor),
            ConversationState.READ_BACK: ReadBackHandler(),
            ConversationState.CONFIRM: ConfirmHandler(),
            ConversationState.EXECUTE: ExecuteHandler(self.tool_executor),
            ConversationState.HANDOFF: HandoffHandler(),
            ConversationState.CLOSE: CloseHandler(),
            ConversationState.ERROR: ErrorHandler(),
        }

        # Initialize services
        self._asr_service = None
        self._normalizer = None
        self._dialect_detector = None

    async def initialize(self):
        """Initialize agent services."""
        from app.services.asr_service import get_asr_service
        from app.services.normalizer import get_normalizer
        from app.services.dialect_detector import DialectDetector

        self._asr_service = await get_asr_service()
        self._normalizer = get_normalizer()
        self._dialect_detector = DialectDetector()
        await self._dialect_detector.initialize()

        logger.info("Agent initialized")

    async def process_text(self, context: AgentContext, input_text: str) -> Dict[str, Any]:
        """Process text input through the state machine."""
        # Detect dialect if not set
        if context.dialect == "hindi" or context.dialect_confidence < 0.5:
            dialect_result = await self._dialect_detector.detect(input_text)
            context.dialect = dialect_result["dialect"]
            context.dialect_confidence = dialect_result["confidence"]

        # Normalize input
        normalized = self._normalizer.normalize(
            input_text, context.dialect, context.dialect_confidence
        )

        from app.core.middleware import PrivacyMiddleware

        # Add to transcript (FR15: redact PII before storage)
        context.transcript.append(
            {
                "turn": context.turn_count,
                "role": "user",
                "text": PrivacyMiddleware.redact_transcript(input_text),
                "dialect": context.dialect,
                "normalized": PrivacyMiddleware.redact_transcript(normalized.canonical_text),
                "intent": normalized.intent.value,
                "entities": normalized.entities,
                "timestamp": datetime.utcnow().isoformat(),
            }
        )

        # Process through state machine
        handler = self.handlers.get(context.current_state)
        if not handler:
            logger.error(f"No handler for state: {context.current_state}")
            context.current_state = ConversationState.ERROR
            handler = self.handlers[ConversationState.ERROR]

        result = await handler.handle(context, input_text, normalized)

        # Update state
        if "next_state" in result:
            context.previous_state = context.current_state
            context.current_state = result["next_state"]
        if result.get("tool_calls") and context.current_state == ConversationState.ACT:
            context._pending_tool_calls = result["tool_calls"]

        # Handle auto-advance
        while result.get("auto_advance") and context.current_state != ConversationState.LISTEN:
            handler = self.handlers.get(context.current_state)
            if not handler:
                break
            result = await handler.handle(context, input_text, normalized)
            if "next_state" in result:
                context.previous_state = context.current_state
                context.current_state = result["next_state"]
            if result.get("tool_calls") and context.current_state == ConversationState.ACT:
                context._pending_tool_calls = result["tool_calls"]
            if not result.get("auto_advance"):
                break

        # Add agent response to transcript
        if result.get("response"):
            context.transcript.append(
                {
                    "turn": context.turn_count,
                    "role": "assistant",
                    "text": result["response"],
                    "state": context.current_state.value,
                    "timestamp": datetime.utcnow().isoformat(),
                }
            )

        return {
            "response": result.get("response", ""),
            "state": context.current_state.value,
            "wait_for_input": result.get("wait_for_input", True),
            "end_call": result.get("end_call", False),
            "tool_calls": result.get("tool_calls", []),
            "context": {
                "session_id": context.session_id,
                "dialect": context.dialect,
                "dialect_confidence": context.dialect_confidence,
                "turn_count": context.turn_count,
            },
        }

    async def process_audio(self, context: AgentContext, audio_data: bytes) -> Dict[str, Any]:
        """Process audio input through ASR then state machine."""
        # Transcribe
        asr_result = await self._asr_service.transcribe(audio_data, dialect=context.dialect)

        # Update dialect from ASR
        context.dialect = asr_result.detected_dialect
        context.dialect_confidence = asr_result.dialect_confidence

        # Process transcript
        return await self.process_text(context, asr_result.transcript)

    async def close(self):
        """Clean up resources."""
        await self.tool_executor.close()
        if self._asr_service:
            await self._asr_service.close()


# Global agent instance
_agent: Optional[Agent] = None


async def get_agent() -> Agent:
    """Get or create agent instance."""
    global _agent
    if _agent is None:
        _agent = Agent()
        await _agent.initialize()
    return _agent
