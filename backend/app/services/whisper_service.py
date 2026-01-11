"""OpenAI Whisper service for speech-to-text and language detection."""
import logging
from typing import Optional, Tuple
from openai import AsyncOpenAI
from app.config.settings import settings
from app.models.schemas import TranscriptionRequest, TranscriptionResponse, LanguageCode

logger = logging.getLogger(__name__)


class WhisperService:
    """Service for OpenAI Whisper speech-to-text and language detection."""

    def __init__(self):
        """Initialize OpenAI client for Whisper."""
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = "whisper-1"

    async def transcribe(
        self,
        audio_data: bytes,
        language: Optional[LanguageCode] = None
    ) -> TranscriptionResponse:
        """
        Transcribe audio to text and detect language.

        Args:
            audio_data: Raw audio bytes
            language: Optional language hint. If None, Whisper auto-detects language.

        Returns:
            TranscriptionResponse with text, detected language, and confidence
        """
        try:
            import tempfile
            import os

            # Write audio data to temporary file
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
                temp_file.write(audio_data)
                temp_file_path = temp_file.name

            try:
                # Transcribe with auto language detection if not specified
                language_param = language.value if language else None

                transcription = await self.client.audio.transcriptions.create(
                    model=self.model,
                    file=open(temp_file_path, "rb"),
                    language=language_param,
                    response_format="verbose_json"
                )

                # Extract detected language and confidence
                detected_lang = self._normalize_language(transcription.language)
                confidence = self._calculate_confidence(transcription)

                logger.info(
                    f"Transcribed {len(audio_data)} bytes of audio, "
                    f"detected language: {detected_lang}"
                )

                return TranscriptionResponse(
                    text=transcription.text,
                    language=detected_lang,
                    confidence=confidence
                )

            finally:
                # Clean up temporary file
                os.unlink(temp_file_path)

        except Exception as e:
            logger.error(f"Whisper transcription failed: {e}")
            raise

    async def detect_language(self, audio_data: bytes) -> LanguageCode:
        """
        Detect language from audio without full transcription.

        Args:
            audio_data: Raw audio bytes

        Returns:
            Detected language code
        """
        try:
            import tempfile
            import os

            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
                temp_file.write(audio_data)
                temp_file_path = temp_file.name

            try:
                # Transcribe to get language detection
                transcription = await self.client.audio.transcriptions.create(
                    model=self.model,
                    file=open(temp_file_path, "rb"),
                    response_format="verbose_json"
                )

                detected_lang = self._normalize_language(transcription.language)
                logger.info(f"Detected language: {detected_lang}")
                return detected_lang

            finally:
                os.unlink(temp_file_path)

        except Exception as e:
            logger.error(f"Language detection failed: {e}")
            return LanguageCode.EN  # Default to English

    def _normalize_language(self, whisper_lang: str) -> LanguageCode:
        """
        Normalize Whisper language code to our supported languages.

        Whisper returns language codes like 'english', 'spanish', etc.
        We need to map them to our LanguageCode enum.
        """
        lang_map = {
            "english": LanguageCode.EN,
            "spanish": LanguageCode.ES,
            "french": LanguageCode.FR,
            "german": LanguageCode.DE,
            "italian": LanguageCode.IT,
            "portuguese": LanguageCode.PT,
            "chinese": LanguageCode.ZH,
            "japanese": LanguageCode.JA,
            "en": LanguageCode.EN,
            "es": LanguageCode.ES,
            "fr": LanguageCode.FR,
            "de": LanguageCode.DE,
            "it": LanguageCode.IT,
            "pt": LanguageCode.PT,
            "zh": LanguageCode.ZH,
            "ja": LanguageCode.JA,
        }
        return lang_map.get(whisper_lang.lower(), LanguageCode.EN)

    def _calculate_confidence(self, transcription) -> float:
        """
        Calculate confidence score from transcription.

        Whisper doesn't provide explicit confidence in verbose_json,
        so we estimate based on segment durations and word counts.
        """
        try:
            # Use average segment probability if available
            if hasattr(transcription, "segments") and transcription.segments:
                # Each segment has a 'no_speech_prob' - lower is better
                avg_no_speech_prob = sum(
                    getattr(seg, "no_speech_prob", 0.1)
                    for seg in transcription.segments
                ) / len(transcription.segments)
                confidence = max(0.0, 1.0 - avg_no_speech_prob)
            else:
                confidence = 0.85  # Default reasonable confidence

            return round(confidence, 2)

        except Exception as e:
            logger.warning(f"Could not calculate confidence: {e}")
            return 0.85  # Default fallback

    async def transcribe_with_timestamps(self, audio_data: bytes) -> dict:
        """
        Transcribe with detailed timestamps for analysis.

        Useful for:
        - Analyzing conversation flow
        - Detecting interruptions
        - Measuring silence periods
        """
        try:
            import tempfile
            import os

            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
                temp_file.write(audio_data)
                temp_file_path = temp_file.name

            try:
                transcription = await self.client.audio.transcriptions.create(
                    model=self.model,
                    file=open(temp_file_path, "rb"),
                    response_format="verbose_json",
                    timestamp_granularities=["segment"]
                )

                segments = []
                if hasattr(transcription, "segments"):
                    for seg in transcription.segments:
                        segments.append({
                            "start": getattr(seg, "start", 0),
                            "end": getattr(seg, "end", 0),
                            "text": getattr(seg, "text", ""),
                            "id": getattr(seg, "id", 0),
                            "seek": getattr(seg, "seek", 0),
                            "tokens": getattr(seg, "tokens", []),
                            "temperature": getattr(seg, "temperature", 0),
                            "avg_logprob": getattr(seg, "avg_logprob", 0),
                            "compression_ratio": getattr(seg, "compression_ratio", 0),
                            "no_speech_prob": getattr(seg, "no_speech_prob", 0)
                        })

                return {
                    "text": transcription.text,
                    "language": self._normalize_language(transcription.language),
                    "duration": getattr(transcription, "duration", 0),
                    "segments": segments
                }

            finally:
                os.unlink(temp_file_path)

        except Exception as e:
            logger.error(f"Transcription with timestamps failed: {e}")
            raise


# Global service instance
whisper_service = WhisperService()
