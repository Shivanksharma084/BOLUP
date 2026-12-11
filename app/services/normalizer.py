"""Dialect normalizer for Bol UP - maps dialect text to canonical Hindi intent + entities."""

from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import re
import logging

logger = logging.getLogger(__name__)


class IntentType(str, Enum):
    """Supported intents."""

    PENSION_STATUS = "pension_status"
    FILE_GRIEVANCE = "file_grievance"
    SCHEME_INFO = "scheme_info"
    TALK_TO_HUMAN = "talk_to_human"
    UNKNOWN = "unknown"
    CONFIRM = "confirm"
    DENY = "deny"
    GREETING = "greeting"


@dataclass
class NormalizedResult:
    """Result from dialect normalization."""

    original_text: str
    canonical_text: str
    intent: IntentType
    intent_confidence: float
    entities: Dict[str, Any]
    dialect: str
    dialect_confidence: float


class DialectNormalizer:
    """Normalize dialect text to canonical Hindi intent + entities."""

    # Dialect to Hindi word mappings
    BHOJPURI_TO_HINDI = {
        "नइखे": "नहीं है",
        "बा": "है",
        "हउ": "हूँ",
        "केहु": "कोई",
        "कहाँ": "कहाँ",
        "का": "क्या",
        "कवन": "कौन",
        "कइसे": "कैसे",
        "तोहार": "तुम्हारा",
        "हमार": "मेरा",
        "तोरा": "तेरा",
        "आईल": "आया",
        "गइल": "गया",
        "कइल": "किया",
        "देखल": "देखा",
        "सुनील": "सुना",
        "चलल": "चला",
        "खइल": "खाया",
        "पइल": "पिया",
        "सोवत": "सो रहा",
        "जागल": "जागा",
        "पेंशन": "पेंशन",
        "शिकायत": "शिकायत",
        "दर्ज": "दर्ज",
        "महीना": "महीना",
        "तीन": "तीन",
        "नहीं": "नहीं",
        "मिलल": "मिला",
        "कर": "कर",
        "दीजिए": "दीजिए",
        "हाँ": "हाँ",
        "हां": "हाँ",
        "नहीं": "नहीं",
        "ना": "नहीं",
    }

    AWADHI_TO_HINDI = {
        "नाहीं": "नहीं",
        "है": "है",
        "हौ": "हूँ",
        "कोउ": "कोई",
        "कहुँ": "कहाँ",
        "का": "क्या",
        "कौन": "कौन",
        "कैसे": "कैसे",
        "तोहार": "तुम्हारा",
        "हमार": "मेरा",
        "तोर": "तेरा",
        "आयो": "आया",
        "गयो": "गया",
        "कियो": "किया",
        "देख्यो": "देखा",
        "सुनीयो": "सुना",
        "चलो": "चला",
        "खायो": "खाया",
        "पियो": "पिया",
        "सोवत": "सो रहा",
        "जाग्यो": "जागा",
        "पेंशन": "पेंशन",
        "शिकायत": "शिकायत",
        "दर्ज": "दर्ज",
        "महीना": "महीना",
        "तीन": "तीन",
        "नहीं": "नहीं",
        "मिला": "मिला",
        "कर": "कर",
        "दीजिए": "दीजिए",
        "हाँ": "हाँ",
        "हौ": "हाँ",
        "नहीं": "नहीं",
        "ना": "नहीं",
    }

    # Intent patterns (Hindi canonical)
    INTENT_PATTERNS = {
        IntentType.PENSION_STATUS: [
            r"पेंशन.*स्टेटस|पेंशन.*स्थिति|पेंशन.*क्या|पेंशन.*चेक",
            r"पेंशन.*मिल|पेंशन.*नहीं.*मिल|पेंशन.*पेंडिंग|पेंशन.*होल्ड|पेंशन.*आयो|पेंशन.*आई",
            r"(मेरा|हमार|हमारा|मोर).*पेंशन",
        ],
        IntentType.FILE_GRIEVANCE: [
            r"शिकायत.*(दर्ज|कर|फाइल|लिख)|कम्प्लेन.*(कर|लिख|फाइल)",
            r"ग्रिवांस.*फाइल",
            r"पेंशन.*नहीं.*मिल.*शिकायत|देरी.*शिकायत",
        ],
        IntentType.SCHEME_INFO: [
            r"(योजना|स्कीम).*(बताओ|जानकारी|क्या|पात्रता|बारे)",
            r"कौन.*सी.*योजना|क्या.*योजना",
            r"पेंशन.*योजना|विधवा.*पेंशन|विकलांग.*पेंशन|किसान.*निधि",
        ],
        IntentType.TALK_TO_HUMAN: [
            r"(इंसान|मानव|आदमी|ऑपरेटर|एजेंट|किसी).*से.*बात",
            r"कस्टमर.*केयर|ह्यूमन.*सपोर्ट",
            r"(इंसान|मानव).*चाहिए",
        ],
        IntentType.CONFIRM: [
            r"^हाँ$|^हां$|^जी$|^हाँजी$|^ठीक$|^बिल्कुल$|^जरूर$",
            r"करो|दर्ज.*करो|फाइल.*करो|भेजो",
        ],
        IntentType.DENY: [
            r"^नहीं$|^ना$|^नहीं$|^नहीं चाहिए$|^मत.*करो$|^रहने.*दो$",
        ],
        IntentType.GREETING: [
            r"^नमस्ते|^नमस्कार|^प्रणाम|^हैलो|^हाय",
            r"कैसे.*हो|क्या.*हाल",
        ],
    }

    # Entity patterns
    ENTITY_PATTERNS = {
        "month_count": [
            r"(\d+)\s*महीना",
            r"(\d+)\s*माह",
            r"(एक|दो|तीन|चार|पांच|छह|सात|आठ|नौ|दस)\s*महीना",
            r"(एक|दो|तीन|चार|पांच)\s*माह",
        ],
        "scheme_name": [
            r"(वृद्धा|वृद्ध|बुढ़ापा)\s*पेंशन",
            r"(विधवा|बिधवा)\s*पेंशन",
            r"(विकलांग|दिव्यांग)\s*पेंशन",
            r"(किसान|किसान सम्मान)\s*निधि",
            r"(ओल्ड एज|ओल्ड ऐज)\s*पेंशन",
        ],
        "issue_code": [
            r"पेंशन.*नहीं.*मिला|देरी|पेंडिंग",
            r"रिजेक्ट|अस्वीकृत|नामंजूर",
            r"गलत.*रकम|कम.*पैसा|राशि.*गलत",
            r"दस्तावेज.*खो|कागज.*खो|डॉक्यूमेंट.*खो",
        ],
    }

    # Hindi number words
    HINDI_NUMBERS = {
        "एक": 1,
        "दो": 2,
        "तीन": 3,
        "चार": 4,
        "पांच": 5,
        "छह": 6,
        "सात": 7,
        "आठ": 8,
        "नौ": 9,
        "दस": 10,
        "ग्यारह": 11,
        "बारह": 12,
        "तेरह": 13,
        "चौदह": 14,
        "पंद्रह": 15,
    }

    def __init__(self):
        self._compile_patterns()

    def _compile_patterns(self):
        """Pre-compile regex patterns."""
        self._intent_patterns = {}
        for intent, patterns in self.INTENT_PATTERNS.items():
            self._intent_patterns[intent] = [re.compile(p, re.IGNORECASE) for p in patterns]

        self._entity_patterns = {}
        for entity, patterns in self.ENTITY_PATTERNS.items():
            self._entity_patterns[entity] = [re.compile(p, re.IGNORECASE) for p in patterns]

        # Dialect mappings
        self._dialect_maps = {
            "bhojpuri": self.BHOJPURI_TO_HINDI,
            "awadhi": self.AWADHI_TO_HINDI,
        }

    def normalize(
        self, text: str, dialect: str = "hindi", dialect_confidence: float = 0.8
    ) -> NormalizedResult:
        """
        Normalize dialect text to canonical Hindi.

        Args:
            text: Original dialect text
            dialect: Detected dialect
            dialect_confidence: Confidence in dialect detection

        Returns:
            NormalizedResult with canonical text, intent, entities
        """
        if not text or not text.strip():
            return NormalizedResult(
                original_text=text,
                canonical_text="",
                intent=IntentType.UNKNOWN,
                intent_confidence=0.0,
                entities={},
                dialect=dialect,
                dialect_confidence=dialect_confidence,
            )

        # Step 1: Convert dialect to canonical Hindi
        canonical_text = self._to_canonical_hindi(text, dialect)

        # Step 2: Detect intent
        intent, intent_confidence = self._detect_intent(canonical_text)

        # Step 3: Extract entities
        entities = self._extract_entities(canonical_text, intent)

        logger.info(
            f"Normalized: '{text}' -> '{canonical_text}' | Intent: {intent.value} ({intent_confidence:.2f}) | Entities: {entities}"
        )

        return NormalizedResult(
            original_text=text,
            canonical_text=canonical_text,
            intent=intent,
            intent_confidence=intent_confidence,
            entities=entities,
            dialect=dialect,
            dialect_confidence=dialect_confidence,
        )

    def _to_canonical_hindi(self, text: str, dialect: str) -> str:
        """Convert dialect text to canonical Hindi."""
        if dialect not in self._dialect_maps:
            return text

        mapping = self._dialect_maps[dialect]
        result = text

        # Sort by length (longest first) to avoid partial replacements
        for dialect_word, hindi_word in sorted(mapping.items(), key=lambda x: -len(x[0])):
            result = re.sub(
                rf"\b{re.escape(dialect_word)}\b", hindi_word, result, flags=re.IGNORECASE
            )

        return result

    def _detect_intent(self, text: str) -> Tuple[IntentType, float]:
        """Detect intent from canonical Hindi text."""
        scores = {}

        for intent, patterns in self._intent_patterns.items():
            matches = sum(1 for p in patterns if p.search(text))
            if matches > 0:
                # Score based on matches and pattern specificity
                scores[intent] = min(matches * 0.3 + 0.4, 0.95)

        if not scores:
            return IntentType.UNKNOWN, 0.0

        best_intent = max(scores, key=scores.get)
        confidence = scores[best_intent]

        return best_intent, confidence

    def _extract_entities(self, text: str, intent: IntentType) -> Dict[str, Any]:
        """Extract entities from canonical Hindi text."""
        entities = {}

        # Extract month count
        month_count = self._extract_month_count(text)
        if month_count:
            entities["month_count"] = month_count

        # Extract scheme name
        scheme = self._extract_scheme(text)
        if scheme:
            entities["scheme_name"] = scheme

        # Extract issue code based on intent
        if intent == IntentType.FILE_GRIEVANCE:
            issue = self._extract_issue_code(text)
            if issue:
                entities["issue_code"] = issue

        return entities

    def _extract_month_count(self, text: str) -> Optional[int]:
        """Extract month count from text."""
        # Try digit patterns first
        for pattern in self._entity_patterns["month_count"][:2]:
            match = pattern.search(text)
            if match:
                return int(match.group(1))

        # Try Hindi number words
        for pattern in self._entity_patterns["month_count"][2:]:
            match = pattern.search(text)
            if match:
                word = match.group(1)
                return self.HINDI_NUMBERS.get(word, 0)

        return None

    def _extract_scheme(self, text: str) -> Optional[str]:
        """Extract scheme name from text."""
        for pattern in self._entity_patterns["scheme_name"]:
            match = pattern.search(text)
            if match:
                scheme_text = match.group(0)
                # Map to canonical scheme ID
                if "वृद्ध" in scheme_text or "ओल्ड" in scheme_text:
                    return "old_age_pension"
                elif "विधवा" in scheme_text or "बिधवा" in scheme_text:
                    return "widow_pension"
                elif "विकलांग" in scheme_text or "दिव्यांग" in scheme_text:
                    return "disability_pension"
                elif "किसान" in scheme_text:
                    return "kisan_samman_nidhi"
        return None

    def _extract_issue_code(self, text: str) -> Optional[str]:
        """Extract issue code from text."""
        issue_mapping = {
            "पेंशन.*नहीं.*मिला": "PENSION_DELAY",
            "देरी": "PENSION_DELAY",
            "पेंडिंग": "PENSION_DELAY",
            "रिजेक्ट": "PENSION_REJECTED",
            "अस्वीकृत": "PENSION_REJECTED",
            "नामंजूर": "PENSION_REJECTED",
            "गलत.*रकम": "AMOUNT_INCORRECT",
            "कम.*पैसा": "AMOUNT_INCORRECT",
            "राशि.*गलत": "AMOUNT_INCORRECT",
            "दस्तावेज.*खो": "DOCUMENT_LOST",
            "कागज.*खो": "DOCUMENT_LOST",
            "डॉक्यूमेंट.*खो": "DOCUMENT_LOST",
        }

        for pattern, code in issue_mapping.items():
            if re.search(pattern, text, re.IGNORECASE):
                return code

        return "OTHER"


# Global instance
_normalizer: Optional[DialectNormalizer] = None


def get_normalizer() -> DialectNormalizer:
    """Get normalizer instance."""
    global _normalizer
    if _normalizer is None:
        _normalizer = DialectNormalizer()
    return _normalizer
