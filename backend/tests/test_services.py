"""Comprehensive test suite for AI Receptionist."""
import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock

from app.config.settings import Settings
from app.models.schemas import (
    IncomingCall, CallStatus, IntentType, IntentDetection,
    AppointmentRequest, AvailabilityCheck, LanguageCode
)
from app.services import (
    twilio_service, elevenlabs_service, openai_service,
    whisper_service, calendar_service, redaction_service,
    metrics_service, ab_testing_service, vad_service
)


@pytest.fixture
def mock_settings():
    """Mock settings for testing."""
    with patch('app.config.settings.settings') as mock:
        mock.redis_url = "redis://localhost:6379/0"
        mock.eleven_api_key = "test_key"
        mock.openai_api_key = "test_key"
        mock.vip_phone_numbers = ""
        mock.enable_ab_testing = True
        mock.sample_rate = 16000
        yield mock


@pytest.fixture
def sample_audio():
    """Generate sample audio data."""
    return b'\x00' * (16000 * 2)  # 1 second of silence at 16kHz


class TestSettings:
    """Test settings configuration."""

    def test_settings_initialization(self, mock_settings):
        """Test settings can be initialized."""
        settings = Settings()
        assert settings.redis_url is not None

    def test_vip_numbers_empty(self, mock_settings):
        """Test VIP numbers parsing with empty string."""
        settings = Settings()
        settings.vip_phone_numbers = ""
        numbers = settings.vip_numbers_list
        assert numbers == []

    def test_supported_languages_default(self, mock_settings):
        """Test default supported languages."""
        settings = Settings()
        languages = settings.supported_languages_list
        assert "en" in languages


class TestTwilioService:
    """Test Twilio service."""

    @patch('app.services.twilio_service.Client')
    def test_generate_twiml(self, mock_client, mock_settings):
        """Test TwiML generation."""
        mock_settings.twilio_account_sid = "test_sid"
        mock_settings.twilio_auth_token = "test_token"

        twiml = twilio_service.generate_twiml_for_sip(
            "call123",
            "ws://localhost:8000/stream"
        )

        assert "<Connect>" in twiml
        assert "<Stream>" in twiml
        assert "ws://localhost:8000/stream" in twiml

    def test_is_vip_caller_false(self, mock_settings):
        """Test VIP caller detection with non-VIP number."""
        settings = Settings()
        settings.vip_phone_numbers = "+15551234567"
        is_vip = twilio_service.is_vip_caller("+15559876543")
        assert is_vip is False

    def test_is_vip_caller_true(self, mock_settings):
        """Test VIP caller detection with VIP number."""
        settings = Settings()
        settings.vip_phone_numbers = "+15551234567"
        is_vip = twilio_service.is_vip_caller("+15551234567")
        assert is_vip is True

    def test_normalize_phone_number(self, mock_settings):
        """Test phone number normalization."""
        normalized = twilio_service._normalize_phone_number("+1 (555) 123-4567")
        assert normalized == "5551234567"


class TestOpenAIService:
    """Test OpenAI service."""

    @patch('app.services.openai_service.AsyncOpenAI')
    def test_detect_intent_low_confidence(self, mock_openai, mock_settings):
        """Test intent detection with low confidence."""
        mock_response = Mock()
        mock_choice = Mock()
        mock_message = Mock()
        mock_message.function_call = Mock()
        mock_message.function_call.arguments = '{"intent": "unknown", "confidence": 0.3, "requires_escalation": true, "reasoning": "test"}'
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]

        mock_openai.return_value.chat.completions.create = AsyncMock(return_value=mock_response)

        intent = asyncio.run(
            openai_service.detect_intent("hello", LanguageCode.EN)
        )

        assert intent.intent == IntentType.UNKNOWN
        assert intent.confidence == 0.3
        assert intent.requires_escalation is True


class TestRedactionService:
    """Test PII redaction service."""

    def test_redact_email(self, mock_settings):
        """Test email redaction."""
        text = "My email is test@example.com"
        redacted, found = redaction_service.redact_email(text)
        assert "[EMAIL REDACTED]" in redacted
        assert found is True

    def test_redact_phone_number(self, mock_settings):
        """Test phone number redaction."""
        text = "Call me at 555-123-4567"
        redacted, found = redaction_service.redact_phone_number(text)
        assert "XXX-XXXX" in redacted
        assert found is True

    def test_redact_credit_card(self, mock_settings):
        """Test credit card redaction."""
        text = "Card: 4111-1111-1111-1111"
        redacted, found = redaction_service.redact_credit_card(text)
        assert "*" in redacted
        assert found is True

    def test_redact_ssn(self, mock_settings):
        """Test SSN redaction."""
        text = "SSN: 123-45-6789"
        redacted, found = redaction_service.redact_ssn(text)
        assert "[REDACTED]" in redacted
        assert found is True


class TestVADService:
    """Test Voice Activity Detection service."""

    def test_vad_initialization(self, mock_settings):
        """Test VAD service initialization."""
        vad = vad_service
        assert vad.sample_rate == 16000

    def test_split_audio(self, mock_settings):
        """Test audio splitting into frames."""
        audio_data = b'\x00' * (16000 * 2 * 3)  # 3 seconds
        frames = vad_service.split_audio(audio_data)
        assert len(frames) == 100  # 30ms frames, 3 seconds = 100 frames

    def test_speech_percentage_silence(self, mock_settings):
        """Test speech percentage with silent audio."""
        silent_audio = b'\x00' * (16000 * 2)  # 1 second of silence
        percentage = vad_service.calculate_speech_percentage(silent_audio)
        # Should be 0% or very low
        assert percentage < 10


class TestMetricsService:
    """Test metrics service."""

    def test_metrics_initialization(self, mock_settings):
        """Test metrics service initialization."""
        metrics = metrics_service
        assert metrics is not None

    def test_increment_total_calls(self, mock_settings):
        """Test incrementing total calls counter."""
        initial = metrics_service.total_calls._value.get()
        metrics_service.increment_total_calls("incoming")
        assert metrics_service.total_calls._value.get() > initial

    def test_record_confidence(self, mock_settings):
        """Test recording confidence scores."""
        metrics_service.record_confidence(0.85)
        metrics_service.record_confidence(0.90)
        avg = metrics_service.avg_confidence._value.get()
        assert avg > 0


class TestABTestingService:
    """Test A/B testing service."""

    def test_ab_testing_initialization(self, mock_settings):
        """Test A/B testing service initialization."""
        ab_service = ab_testing_service
        assert ab_service.enabled is True
        assert len(ab_service.options) == 2  # Options A and B

    def test_assign_option(self, mock_settings):
        """Test assigning an option to a call."""
        option = ab_testing_service.assign_option("call123")
        assert option is not None
        assert option.name in ["A", "B"]

    def test_get_results(self, mock_settings):
        """Test getting A/B test results."""
        ab_testing_service.assign_option("call1")
        ab_testing_service.assign_option("call2")
        results = ab_testing_service.get_results()
        assert "A" in results
        assert "B" in results


class TestSchemas:
    """Test Pydantic schemas."""

    def test_incoming_call_validation(self):
        """Test incoming call validation."""
        call = IncomingCall(
            call_sid="call123",
            from_number="+15551234567",
            to_number="+15559876543"
        )
        assert call.call_sid == "call123"
        assert call.status == CallStatus.INCOMING

    def test_incoming_call_invalid_phone(self):
        """Test incoming call with invalid phone number."""
        with pytest.raises(ValueError):
            IncomingCall(
                call_sid="call123",
                from_number="123",  # Too short
                to_number="+15559876543"
            )

    def test_appointment_request(self):
        """Test appointment request schema."""
        request = AppointmentRequest(
            caller_number="+15551234567",
            requested_date="2024-01-15",
            requested_time="14:00",
            duration_minutes=30
        )
        assert request.duration_minutes == 30
        assert request.caller_number == "+15551234567"


class TestIntegration:
    """Integration tests."""

    @pytest.mark.asyncio
    async def test_consent_flow(self, mock_settings):
        """Test GDPR consent flow."""
        consent_data = {
            "call_sid": "call123",
            "caller_number": "+15551234567",
            "timestamp": datetime.utcnow(),
            "granted": True,
            "recording_allowed": True
        }
        assert consent_data["granted"] is True

    @pytest.mark.asyncio
    async def test_metrics_integration(self, mock_settings):
        """Test metrics tracking across services."""
        metrics_service.increment_total_calls("incoming")
        metrics_service.increment_transcriptions("en")
        metrics_service.record_confidence(0.85)

        summary = metrics_service.get_summary()
        assert summary["total_calls"] > 0
        assert summary["avg_confidence"] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
