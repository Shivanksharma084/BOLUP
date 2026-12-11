"""Dialect detection service for Bol UP."""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
import re
import logging

logger = logging.getLogger(__name__)


@dataclass
class DialectResult:
    """Result from dialect detection."""

    dialect: str
    confidence: float
    all_scores: Dict[str, float]


class DialectDetector:
    """Detect dialect from text using keyword/pattern matching."""

    # Dialect-specific keywords and patterns
    BHOJPURI_PATTERNS = [
        r"\bनइखे\b",  # नहीं है
        r"\bबा\b",  # है
        r"\bहउ\b",  # हूँ
        r"\bकेहु\b",  # कोई
        r"\bकहाँ\b",  # कहाँ
        r"\bका\b",  # क्या
        r"\bकवन\b",  # कौन
        r"\bकइसे\b",  # कैसे
        r"\bतोहार\b",  # तुम्हारा
        r"\bहमार\b",  # मेरा
        r"\bतोरा\b",  # तेरा
        r"\bआईल\b",  # आया
        r"\bगइल\b",  # गया
        r"\bकइल\b",  # किया
        r"\bदेखल\b",  # देखा
        r"\bसुनील\b",  # सुना
        r"\bचलल\b",  # चला
        r"\bखइल\b",  # खाया
        r"\bपइल\b",  # पिया
        r"\bसोवत\b",  # सो रहा
        r"\bजागल\b",  # जागा
    ]

    AWADHI_PATTERNS = [
        r"\bनाहीं\b",  # नहीं
        r"\bहै\b",  # है
        r"\bहौ\b",  # हूँ
        r"\bकोउ\b",  # कोई
        r"\bकहुँ\b",  # कहाँ
        r"\bका\b",  # क्या
        r"\bकौन\b",  # कौन
        r"\bकैसे\b",  # कैसे
        r"\bतोहार\b",  # तुम्हारा
        r"\bहमार\b",  # मेरा
        r"\bतोर\b",  # तेरा
        r"\bआयो\b",  # आया
        r"\bगयो\b",  # गया
        r"\bकियो\b",  # किया
        r"\bदेख्यो\b",  # देखा
        r"\bसुनीयो\b",  # सुना
        r"\bचलो\b",  # चला
        r"\bखायो\b",  # खाया
        r"\bपियो\b",  # पिया
        r"\bसोवत\b",  # सो रहा
        r"\bजाग्यो\b",  # जागा
    ]

    BRAJ_PATTERNS = [
        r"\bनाहीं\b",
        r"\bहो\b",
        r"\bहौं\b",
        r"\bकौन\b",
        r"\bकहाँ\b",
        r"\bक्यौं\b",
        r"\bतिहारो\b",
        r"\bमोरो\b",
        r"\bतोरो\b",
        r"\bआयो\b",
        r"\bगयो\b",
        r"\bकियो\b",
    ]

    BUNDELI_PATTERNS = [
        r"\bनई\b",
        r"\bहो\b",
        r"\bहौं\b",
        r"\bकोन\b",
        r"\bकहाँ\b",
        r"\bका\b",
        r"\bतेरो\b",
        r"\bमेरो\b",
        r"\bआयो\b",
        r"\bगयो\b",
    ]

    # Compile patterns for efficiency
    _compiled_patterns = {}

    def __init__(self):
        self._compile_patterns()

    def _compile_patterns(self):
        """Pre-compile regex patterns."""
        self._compiled_patterns = {
            "bhojpuri": [re.compile(p, re.IGNORECASE) for p in self.BHOJPURI_PATTERNS],
            "awadhi": [re.compile(p, re.IGNORECASE) for p in self.AWADHI_PATTERNS],
            "braj": [re.compile(p, re.IGNORECASE) for p in self.BRAJ_PATTERNS],
            "bundeli": [re.compile(p, re.IGNORECASE) for p in self.BUNDELI_PATTERNS],
        }

    async def initialize(self):
        """Initialize detector (async for future ML model loading)."""
        logger.info("Dialect detector initialized")

    async def detect(self, text: str) -> Dict[str, Any]:
        """
        Detect dialect from text.

        Args:
            text: Input text

        Returns:
            Dict with dialect, confidence, and all scores
        """
        if not text or not text.strip():
            return {
                "dialect": "unknown",
                "confidence": 0.0,
                "all_scores": {d: 0.0 for d in ["bhojpuri", "awadhi", "braj", "bundeli", "hindi"]},
            }

        scores = {}
        text_lower = text.lower()

        # Score each dialect - use simple substring matching for Devanagari
        for dialect, patterns in self._compiled_patterns.items():
            matches = sum(1 for p in patterns if p.search(text_lower))
            # Normalize by number of patterns
            scores[dialect] = min(matches / len(patterns) * 2, 1.0)

        # Also do simple keyword matching for better coverage
        # Bhojpuri-specific (not shared with Awadhi)
        bhojpuri_keywords = ["नइखे", "बा", "हउ", "केहु", "कवन", "कइसे", "आईल", "गइल", "कइल", "देखल", "सुनील", "चलल", "खइल", "पइल"]
        # Awadhi-specific (not shared with Bhojpuri)
        awadhi_keywords = ["नाहीं", "हौ", "कोउ", "कहुँ", "आयो", "गयो", "कियो", "देख्यो", "सुनीयो", "चलो", "खायो", "पियो"]
        # Braj-specific
        braj_keywords = ["हो", "हौं", "क्यौं", "तिहारो", "मोरो", "तोरो"]
        # Bundeli-specific
        bundeli_keywords = ["नई", "कोन", "कै", "तेरो", "मेरो"]
        # Shared keywords (lower weight)
        shared_keywords = ["तोहार", "हमार", "कौन", "कहाँ", "का"]

        for kw in bhojpuri_keywords:
            if kw in text_lower:
                scores["bhojpuri"] = max(scores.get("bhojpuri", 0), 0.7)
        for kw in awadhi_keywords:
            if kw in text_lower:
                scores["awadhi"] = max(scores.get("awadhi", 0), 0.7)
        for kw in braj_keywords:
            if kw in text_lower:
                scores["braj"] = max(scores.get("braj", 0), 0.7)
        for kw in bundeli_keywords:
            if kw in text_lower:
                scores["bundeli"] = max(scores.get("bundeli", 0), 0.7)
        # Shared keywords give slight boost to both
        for kw in shared_keywords:
            if kw in text_lower:
                scores["bhojpuri"] = max(scores.get("bhojpuri", 0), 0.3)
                scores["awadhi"] = max(scores.get("awadhi", 0), 0.3)

        # Hindi baseline (if no strong dialect signals)
        dialect_scores = [scores.get(d, 0) for d in ["bhojpuri", "awadhi", "braj", "bundeli"]]
        max_dialect_score = max(dialect_scores) if dialect_scores else 0

        if max_dialect_score < 0.15:
            scores["hindi"] = 0.8
        else:
            scores["hindi"] = max(0.2, 1.0 - max_dialect_score)

        # Determine primary dialect
        primary_dialect = max(scores, key=scores.get)
        confidence = scores[primary_dialect]

        # Boost confidence for clear matches
        if confidence > 0.5:
            confidence = min(confidence + 0.2, 0.95)

        return {"dialect": primary_dialect, "confidence": confidence, "all_scores": scores}

    def detect_sync(self, text: str) -> DialectResult:
        """Synchronous version for non-async contexts."""
        import asyncio

        return asyncio.run(self.detect(text))
