"""TTS (Text-to-Speech) service for Bol UP."""

from typing import Dict, Any, Optional, AsyncGenerator
from dataclasses import dataclass
import asyncio
import logging
import hashlib
import os
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class TTSResult:
    """Result from TTS synthesis."""

    audio_data: bytes
    format: str
    sample_rate: int
    duration_ms: int
    voice: str
    cached: bool = False


class TTSService:
    """TTS service supporting multiple providers with dialect voices."""

    # Voice mappings per dialect
    VOICE_MAPPING = {
        "hindi": {
            "edge-tts": "hi-IN-SwaraNeural",
            "bhashini": "hi-IN-female-1",
            "ai4bharat": "hindi_female_1",
        },
        "bhojpuri": {
            "edge-tts": "hi-IN-SwaraNeural",  # Fallback to Hindi
            "bhashini": "bho-female-1",
            "ai4bharat": "bhojpuri_female_1",
        },
        "awadhi": {
            "edge-tts": "hi-IN-SwaraNeural",  # Fallback to Hindi
            "bhashini": "awa-female-1",
            "ai4bharat": "awadhi_female_1",
        },
    }

    def __init__(
        self,
        provider: str = "edge-tts",
        cache_dir: str = "./data/tts_cache",
        sample_rate: int = 16000,
    ):
        self.provider = provider
        self.cache_dir = Path(cache_dir)
        self.sample_rate = sample_rate
        self._client = None
        self._voice = None

        # Create cache directory (fall back to /tmp on read-only serverless FS)
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            import tempfile

            self.cache_dir = Path(tempfile.gettempdir()) / "tts_cache"
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    async def initialize(self):
        """Initialize TTS provider."""
        if self.provider == "edge-tts":
            await self._init_edge_tts()
        elif self.provider == "bhashini":
            await self._init_bhashini()
        elif self.provider == "ai4bharat":
            await self._init_ai4bharat()
        else:
            raise ValueError(f"Unknown TTS provider: {self.provider}")

        logger.info(f"TTS service initialized with provider: {self.provider}")

    async def _init_edge_tts(self):
        """Initialize edge-tts."""
        try:
            import edge_tts

            self._client = edge_tts
            logger.info("edge-tts initialized")
        except ImportError:
            logger.warning("edge-tts not installed, using mock")
            self._client = None

    async def _init_bhashini(self):
        """Initialize Bhashini TTS client."""
        # TODO: Implement Bhashini API client
        logger.info("Bhashini TTS client initialized (mock)")

    async def _init_ai4bharat(self):
        """Initialize AI4Bharat TTS client."""
        # TODO: Implement AI4Bharat API client
        logger.info("AI4Bharat TTS client initialized (mock)")

    def _get_voice(self, dialect: str) -> str:
        """Get voice for dialect and provider."""
        dialect_voices = self.VOICE_MAPPING.get(dialect, self.VOICE_MAPPING["hindi"])
        return dialect_voices.get(
            self.provider, dialect_voices.get("edge-tts", "hi-IN-SwaraNeural")
        )

    def _get_cache_path(self, text: str, dialect: str, voice: str) -> Path:
        """Get cache file path for text."""
        # Create hash of text + dialect + voice
        key = f"{text}|{dialect}|{voice}"
        hash_hex = hashlib.sha256(key.encode()).hexdigest()[:16]
        return self.cache_dir / f"{hash_hex}.wav"

    async def synthesize(
        self,
        text: str,
        dialect: str = "hindi",
        voice: Optional[str] = None,
        use_cache: bool = True,
    ) -> TTSResult:
        """
        Synthesize text to speech.

        Args:
            text: Text to synthesize
            dialect: Target dialect
            voice: Specific voice (optional)
            use_cache: Whether to use cached audio

        Returns:
            TTSResult with audio data
        """
        if not text or not text.strip():
            return TTSResult(
                audio_data=b"",
                format="wav",
                sample_rate=self.sample_rate,
                duration_ms=0,
                voice=voice or self._get_voice(dialect),
                cached=False,
            )

        voice = voice or self._get_voice(dialect)
        cache_path = self._get_cache_path(text, dialect, voice)

        # Check cache
        if use_cache and cache_path.exists():
            logger.debug(f"Cache hit for TTS: {text[:50]}...")
            audio_data = cache_path.read_bytes()
            return TTSResult(
                audio_data=audio_data,
                format="wav",
                sample_rate=self.sample_rate,
                duration_ms=len(audio_data) * 1000 // (self.sample_rate * 2),  # Rough estimate
                voice=voice,
                cached=True,
            )

        # Synthesize
        if self.provider == "edge-tts" and self._client:
            audio_data = await self._synthesize_edge_tts(text, voice)
        elif self.provider == "bhashini":
            audio_data = await self._synthesize_bhashini(text, voice, dialect)
        elif self.provider == "ai4bharat":
            audio_data = await self._synthesize_ai4bharat(text, voice, dialect)
        else:
            audio_data = await self._synthesize_mock(text, voice)

        # Save to cache
        if use_cache and audio_data:
            cache_path.write_bytes(audio_data)

        duration_ms = len(audio_data) * 1000 // (self.sample_rate * 2) if audio_data else 0

        return TTSResult(
            audio_data=audio_data,
            format="wav",
            sample_rate=self.sample_rate,
            duration_ms=duration_ms,
            voice=voice,
            cached=False,
        )

    async def _synthesize_edge_tts(self, text: str, voice: str) -> bytes:
        """Synthesize using edge-tts."""
        import io
        import tempfile

        communicate = self._client.Communicate(text, voice)

        # Use temp file for streaming
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            await communicate.save(tmp_path)
            with open(tmp_path, "rb") as f:
                audio_data = f.read()
            return audio_data
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    async def _synthesize_bhashini(self, text: str, voice: str, dialect: str) -> bytes:
        """Synthesize using Bhashini API."""
        # TODO: Implement Bhashini API call
        return await self._synthesize_mock(text, voice)

    async def _synthesize_ai4bharat(self, text: str, voice: str, dialect: str) -> bytes:
        """Synthesize using AI4Bharat API."""
        # TODO: Implement AI4Bharat API call
        return await self._synthesize_mock(text, voice)

    async def _synthesize_mock(self, text: str, voice: str) -> bytes:
        """Mock synthesis for testing - generates silent WAV."""
        # Generate a simple WAV header + silent audio
        import struct

        duration_sec = max(len(text) * 0.08, 1.0)  # ~80ms per char, min 1 sec
        num_samples = int(duration_sec * self.sample_rate)

        # WAV header
        wav_header = struct.pack(
            "<4sI4s4sIHHIIHH4sI",
            b"RIFF",  # ChunkID
            36 + num_samples * 2,  # ChunkSize
            b"WAVE",  # Format
            b"fmt ",  # Subchunk1ID
            16,  # Subchunk1Size
            1,  # AudioFormat (PCM)
            1,  # NumChannels
            self.sample_rate,  # SampleRate
            self.sample_rate * 2,  # ByteRate
            2,  # BlockAlign
            16,  # BitsPerSample
            b"data",  # Subchunk2ID
            num_samples * 2,  # Subchunk2Size
        )

        # Silent audio data (16-bit PCM)
        audio_data = struct.pack(f"<{num_samples}h", *[0] * num_samples)

        return wav_header + audio_data

    async def stream_synthesize(
        self,
        text: str,
        dialect: str = "hindi",
        voice: Optional[str] = None,
        chunk_size: int = 4096,
    ) -> AsyncGenerator[bytes, None]:
        """
        Stream synthesize text to speech in chunks.

        Args:
            text: Text to synthesize
            dialect: Target dialect
            voice: Specific voice
            chunk_size: Size of each chunk in bytes

        Yields:
            Audio chunks
        """
        result = await self.synthesize(text, dialect, voice, use_cache=False)
        audio_data = result.audio_data

        # Stream in chunks
        for i in range(0, len(audio_data), chunk_size):
            yield audio_data[i : i + chunk_size]
            # Small delay to simulate streaming
            await asyncio.sleep(0.01)

    async def precompute_common_phrases(self, dialect: str = "hindi") -> Dict[str, str]:
        """
        Pre-compute and cache common phrases for low latency.

        Args:
            dialect: Target dialect

        Returns:
            Dict mapping phrase to cache path
        """
        common_phrases = {
            "hindi": [
                "नमस्ते! मैं बोल यूपी हूँ।",
                "कृपया अपने आधार नंबर के अंतिम 4 अंक बताएं।",
                "आपकी पेंशन सक्रिय है।",
                "पेंशन पेंडिंग है।",
                "शिकायत दर्ज हो गई।",
                "क्या आप पुष्टि करते हैं?",
                "धन्यवाद! आपका दिन शुभ हो।",
                "माफ करें, मुझे समझ नहीं आया।",
                "मानव ऑपरेटर से कनेक्ट कर रहे हैं।",
            ],
            "bhojpuri": [
                "प्रणाम! हम बोल यूपी बानी।",
                "कृपया तोहार आधार के अंतिम 4 अंक बताईं।",
                "तोहार पेंशन सक्रिय बा।",
                "पेंशन पेंडिंग बा।",
                "शिकायत दर्ज हो गइल।",
                "का रउआ पुष्टि करत बानी?",
                "धन्यवाद! तोहार दिन शुभ हो।",
                "माफ करीं, हम नइखे समझ पइल।",
                "मानव ऑपरेटर से कनेक्ट करत बानी।",
            ],
            "awadhi": [
                "प्रणाम! हम बोल यूपी हई।",
                "कृपया तोहार आधार के अंतिम 4 अंक बताई।",
                "तोहार पेंशन सक्रिय हई।",
                "पेंशन पेंडिंग हई।",
                "शिकायत दर्ज हो गइल।",
                "का रउआ पुष्टि करत हउ?",
                "धन्यवाद! तोहार दिन शुभ हो।",
                "माफ करीं, हम नाहीं समझ पइल।",
                "मानव ऑपरेटर से कनेक्ट करत हई।",
            ],
        }

        phrases = common_phrases.get(dialect, common_phrases["hindi"])
        results = {}

        for phrase in phrases:
            result = await self.synthesize(phrase, dialect, use_cache=True)
            cache_path = self._get_cache_path(phrase, dialect, result.voice)
            results[phrase] = str(cache_path)

        logger.info(f"Pre-computed {len(results)} phrases for {dialect}")
        return results

    async def close(self):
        """Clean up resources."""
        logger.info("TTS service closed")


# Global instance
_tts_service: Optional[TTSService] = None


async def get_tts_service() -> TTSService:
    """Get or create TTS service instance."""
    global _tts_service
    if _tts_service is None:
        from app.core.config import get_settings

        settings = get_settings()
        _tts_service = TTSService(
            provider=settings.TTS_PROVIDER,
            cache_dir=settings.TTS_CACHE_DIR,
            sample_rate=settings.TTS_SAMPLE_RATE,
        )
        await _tts_service.initialize()
    return _tts_service
