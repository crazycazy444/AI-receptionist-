"""ElevenLabs text-to-speech service."""
import logging
from typing import Optional
from elevenlabs import Voice, VoiceSettings
from elevenlabs.client import ElevenLabs
from app.config.settings import settings
from app.models.schemas import LanguageCode, SynthesisRequest, SynthesisResponse

logger = logging.getLogger(__name__)


class ElevenLabsService:
    """Service for ElevenLabs text-to-speech synthesis."""

    def __init__(self):
        """Initialize ElevenLabs client."""
        self.client = ElevenLabs(api_key=settings.eleven_api_key)
        self.default_voice_id = settings.eleven_voice_id

    async def synthesize(self, request: SynthesisRequest) -> SynthesisResponse:
        """Synthesize text to speech using ElevenLabs."""
        try:
            voice_id = request.voice_id or self.default_voice_id
            
            # Configure voice settings
            voice_settings = VoiceSettings(
                stability=0.5,
                similarity_boost=0.75,
                use_speaker_boost=True
            )

            # Generate audio
            audio_generator = self.client.generate(
                text=request.text,
                voice=voice_id,
                model="eleven_multilingual_v2",
                voice_settings=voice_settings
            )

            # Convert generator to bytes
            audio_data = b"".join(audio_generator)
            
            # Calculate duration (rough estimate)
            duration_ms = self._estimate_duration(request.text)

            logger.info(f"Synthesized {len(request.text)} chars of text")
            return SynthesisResponse(
                audio_data=audio_data,
                sample_rate=24000,
                duration_ms=duration_ms
            )
        except Exception as e:
            logger.error(f"ElevenLabs synthesis failed: {e}")
            raise

    def _estimate_duration(self, text: str) -> int:
        """Estimate audio duration from text."""
        # Rough estimate: average reading speed is ~150 words per minute
        words = len(text.split())
        duration_minutes = words / 150
        return int(duration_minutes * 60 * 1000)  # Convert to milliseconds

    def get_available_voices(self) -> list:
        """Retrieve available voices from ElevenLabs."""
        try:
            voices = self.client.voices.get_all()
            return [
                {
                    "voice_id": voice.voice_id,
                    "name": voice.name,
                    "category": voice.category,
                    "languages": [lang.language_code for lang in voice.labels.values() if hasattr(lang, "language_code")]
                }
                for voice in voices.voices
            ]
        except Exception as e:
            logger.error(f"Failed to retrieve voices: {e}")
            return []

    def clone_voice(self, name: str, samples: list) -> Optional[str]:
        """Clone a voice from audio samples."""
        try:
            voice = self.client.voices.add(
                name=name,
                description="Cloned for AI Receptionist",
                files=samples
            )
            logger.info(f"Created voice clone {voice.voice_id}")
            return voice.voice_id
        except Exception as e:
            logger.error(f"Voice cloning failed: {e}")
            return None

    async def stream_synthesis(self, text: str, voice_id: Optional[str] = None):
        """Stream synthesis for real-time responses."""
        try:
            voice_id = voice_id or self.default_voice_id
            
            audio_stream = self.client.generate(
                text=text,
                voice=voice_id,
                model="eleven_multilingual_v2",
                stream=True
            )
            
            for chunk in audio_stream:
                yield chunk
                
        except Exception as e:
            logger.error(f"Stream synthesis failed: {e}")
            raise


# Global service instance
elevenlabs_service = ElevenLabsService()
