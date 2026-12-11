"""ASR (Speech-to-Text) service for Bol UP."""

from typing import Dict, Any, Optional, AsyncGenerator
from dataclasses import dataclass
import asyncio
import logging
import io

logger = logging.getLogger(__name__)


@dataclass
class ASRResult:
    """Result from ASR processing."""

    transcript: str
    confidence: float
    detected_dialect: str
    dialect_confidence: float
    language: str
    processing_time_ms: int
    is_final: bool = True


@dataclass
class StreamingASRResult:
    """Result from streaming ASR."""

    transcript: str
    confidence: float
    is_final: bool
    detected_dialect: Optional[str] = None
    dialect_confidence: Optional[float] = None


class ASRService:
    """ASR service supporting multiple providers."""

    def __init__(self, provider: str = "faster-whisper", model_size: str = "base"):
        self.provider = provider
        self.model_size = model_size
        self._model = None
        self._dialect_detector = None

    async def initialize(self):
        """Initialize ASR model."""
        if self.provider == "faster-whisper":
            await self._init_faster_whisper()
        elif self.provider == "bhashini":
            await self._init_bhashini()
        elif self.provider == "ai4bharat":
            await self._init_ai4bharat()
        else:
            raise ValueError(f"Unknown ASR provider: {self.provider}")

        # Initialize dialect detector
        from app.services.dialect_detector import DialectDetector

        self._dialect_detector = DialectDetector()
        await self._dialect_detector.initialize()

    async def _init_faster_whisper(self):
        """Initialize faster-whisper model."""
        try:
            from faster_whisper import WhisperModel

            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            self._model = await loop.run_in_executor(
                None, lambda: WhisperModel(self.model_size, device="cpu", compute_type="int8")
            )
            logger.info(f"Loaded faster-whisper model: {self.model_size}")
        except ImportError:
            logger.warning("faster-whisper not installed, using mock")
            self._model = None

    async def _init_bhashini(self):
        """Initialize Bhashini ASR client."""
        # TODO: Implement Bhashini API client
        logger.info("Bhashini ASR client initialized")

    async def _init_ai4bharat(self):
        """Initialize AI4Bharat ASR client."""
        # TODO: Implement AI4Bharat API client
        logger.info("AI4Bharat ASR client initialized")

    async def transcribe(
        self,
        audio_data: bytes,
        language: str = "hi",
        dialect: str = "auto",
    ) -> ASRResult:
        """
        Transcribe audio to text.

        Args:
            audio_data: Audio bytes (WebM, WAV, etc.)
            language: Language code
            dialect: Expected dialect hint

        Returns:
            ASRResult with transcript and metadata
        """
        import time

        start_time = time.time()

        if self.provider == "faster-whisper" and self._model:
            result = await self._transcribe_faster_whisper(audio_data, language)
        elif self.provider == "bhashini":
            result = await self._transcribe_bhashini(audio_data, language)
        elif self.provider == "ai4bharat":
            result = await self._transcribe_ai4bharat(audio_data, language)
        else:
            # Mock for testing
            result = await self._transcribe_mock(audio_data, language)

        # Detect dialect from transcript
        if self._dialect_detector:
            dialect_result = await self._dialect_detector.detect(result["transcript"])
            result["detected_dialect"] = dialect_result["dialect"]
            result["dialect_confidence"] = dialect_result["confidence"]
        else:
            result["detected_dialect"] = dialect if dialect != "auto" else "hindi"
            result["dialect_confidence"] = 0.8

        processing_time = int((time.time() - start_time) * 1000)
        result["processing_time_ms"] = processing_time

        return ASRResult(**result)

    async def _transcribe_faster_whisper(self, audio_data: bytes, language: str) -> Dict[str, Any]:
        """Transcribe using faster-whisper."""
        import tempfile
        import os

        # Save audio to temp file
        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as tmp:
            tmp.write(audio_data)
            tmp_path = tmp.name

        try:
            # Run transcription in thread pool
            loop = asyncio.get_event_loop()
            segments, info = await loop.run_in_executor(
                None, lambda: self._model.transcribe(tmp_path, language=language, beam_size=5)
            )

            transcript = " ".join([seg.text for seg in segments])
            confidence = info.language_probability if info.language_probability else 0.9

            return {
                "transcript": transcript.strip(),
                "confidence": confidence,
                "language": info.language,
            }
        finally:
            os.unlink(tmp_path)

    async def _transcribe_bhashini(self, audio_data: bytes, language: str) -> Dict[str, Any]:
        """Transcribe using Bhashini API."""
        # TODO: Implement Bhashini API call
        return await self._transcribe_mock(audio_data, language)

    async def _transcribe_ai4bharat(self, audio_data: bytes, language: str) -> Dict[str, Any]:
        """Transcribe using AI4Bharat API."""
        # TODO: Implement AI4Bharat API call
        return await self._transcribe_mock(audio_data, language)

    async def _transcribe_mock(self, audio_data: bytes, language: str) -> Dict[str, Any]:
        """Mock transcription for testing."""
        # Simulate processing delay
        await asyncio.sleep(0.5)

        # Return mock based on audio size (simulate different inputs)
        if len(audio_data) < 1000:
            return {
                "transcript": "हाँ",
                "confidence": 0.95,
                "language": language,
            }
        elif len(audio_data) < 5000:
            return {
                "transcript": "हमार पेंशन नइखे मिलल",
                "confidence": 0.88,
                "language": language,
            }
        else:
            return {
                "transcript": "हमार पेंशन तीन महीना से नइखे मिलल, कृपया शिकायत दर्ज कर दीजिए",
                "confidence": 0.92,
                "language": language,
            }

    async def stream_transcribe(
        self,
        audio_stream: AsyncGenerator[bytes, None],
        language: str = "hi",
    ) -> AsyncGenerator[StreamingASRResult, None]:
        """
        Stream transcribe audio chunks.

        Args:
            audio_stream: Async generator of audio chunks
            language: Language code

        Yields:
            StreamingASRResult for each chunk
        """
        # TODO: Implement actual streaming transcription
        # For now, accumulate and process at the end
        audio_buffer = b""
        async for chunk in audio_stream:
            audio_buffer += chunk
            # Yield partial result
            yield StreamingASRResult(transcript="", confidence=0.0, is_final=False)

        # Final transcription
        result = await self.transcribe(audio_buffer, language)
        yield StreamingASRResult(
            transcript=result.transcript,
            confidence=result.confidence,
            is_final=True,
            detected_dialect=result.detected_dialect,
            dialect_confidence=result.dialect_confidence,
        )

    async def close(self):
        """Clean up resources."""
        if self._model:
            # faster-whisper doesn't need explicit cleanup
            pass
        logger.info("ASR service closed")


# Global instance
_asr_service: Optional[ASRService] = None


async def get_asr_service() -> ASRService:
    """Get or create ASR service instance."""
    global _asr_service
    if _asr_service is None:
        from app.core.config import get_settings

        settings = get_settings()
        _asr_service = ASRService(
            provider=settings.ASR_PROVIDER, model_size=settings.WHISPER_MODEL_SIZE
        )
        await _asr_service.initialize()
    return _asr_service
