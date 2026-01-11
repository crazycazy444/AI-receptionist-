"""Pydantic models for request/response schemas."""
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from enum import Enum


class LanguageCode(str, Enum):
    """Supported language codes."""
    EN = "en"
    ES = "es"
    FR = "fr"
    DE = "de"
    IT = "it"
    PT = "pt"
    ZH = "zh"
    JA = "ja"


class CallStatus(str, Enum):
    """Call status enum."""
    INCOMING = "incoming"
    ANSWERED = "answered"
    IN_PROGRESS = "in_progress"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    ESCALATED = "escalated"
    FAILED = "failed"
    TIMEOUT = "timeout"


class IntentType(str, Enum):
    """Intent types for OpenAI function calling."""
    APPOINTMENT_BOOKING = "appointment_booking"
    GENERAL_INQUIRY = "general_inquiry"
    TECHNICAL_SUPPORT = "technical_support"
    SALES_INQUIRY = "sales_inquiry"
    BILLING_QUESTION = "billing_question"
    HUMAN_REQUEST = "human_request"
    VIP_ESCALATION = "vip_escalation"
    UNKNOWN = "unknown"


class IncomingCall(BaseModel):
    """Incoming call data from SIP trunk."""
    call_sid: str = Field(..., description="Unique call identifier")
    from_number: str = Field(..., description="Caller's phone number")
    to_number: str = Field(..., description="Called phone number")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    status: CallStatus = CallStatus.INCOMING

    @field_validator("from_number", "to_number")
    @classmethod
    def validate_phone_number(cls, v: str) -> str:
        """Validate and normalize phone number format."""
        if not v or len(v) < 10:
            raise ValueError("Invalid phone number format")
        return v.strip()


class TranscriptionRequest(BaseModel):
    """Request for speech-to-text transcription."""
    audio_data: bytes = Field(..., description="Audio data in PCM format")
    language: Optional[LanguageCode] = LanguageCode.EN
    sample_rate: int = 16000


class TranscriptionResponse(BaseModel):
    """Response from speech-to-text transcription."""
    text: str = Field(..., description="Transcribed text")
    language: LanguageCode = Field(..., description="Detected language")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score")


class SynthesisRequest(BaseModel):
    """Request for text-to-speech synthesis."""
    text: str = Field(..., description="Text to synthesize")
    language: LanguageCode = LanguageCode.EN
    voice_id: Optional[str] = Field(None, description="ElevenLabs voice ID")

    @field_validator("text")
    @classmethod
    def validate_text_length(cls, v: str) -> str:
        """Ensure text is within reasonable length."""
        if len(v) > 5000:
            raise ValueError("Text too long for synthesis")
        return v.strip()


class SynthesisResponse(BaseModel):
    """Response from text-to-speech synthesis."""
    audio_data: bytes = Field(..., description="Synthesized audio data")
    sample_rate: int = 24000
    duration_ms: int = Field(..., description="Audio duration in milliseconds")


class IntentDetection(BaseModel):
    """Intent detection result from OpenAI."""
    intent: IntentType = Field(..., description="Detected intent type")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Extracted parameters")
    requires_escalation: bool = Field(default=False, description="Whether human escalation is needed")
    reasoning: Optional[str] = Field(None, description="AI reasoning for the intent")


class AppointmentRequest(BaseModel):
    """Appointment booking request."""
    caller_number: str = Field(..., description="Caller's phone number")
    caller_name: Optional[str] = Field(None, description="Caller's name")
    requested_date: str = Field(..., description="Requested date (ISO format)")
    requested_time: str = Field(..., description="Requested time")
    duration_minutes: int = Field(default=30, ge=15, le=120)
    notes: Optional[str] = Field(None, description="Additional notes")


class AppointmentResponse(BaseModel):
    """Appointment booking response."""
    appointment_id: str = Field(..., description="Unique appointment ID")
    confirmed: bool = Field(..., description="Whether appointment was booked")
    calendar_event_id: Optional[str] = Field(None, description="Calendar event ID if created")
    ics_file: Optional[str] = Field(None, description="ICS file content")
    sms_sent: bool = Field(default=False, description="Whether confirmation SMS was sent")
    message: str = Field(..., description="Response message")


class AvailabilityCheck(BaseModel):
    """Request to check calendar availability."""
    calendar_id: str = Field(..., description="Calendar identifier")
    start_date: str = Field(..., description="Start date (ISO format)")
    end_date: str = Field(..., description="End date (ISO format)")
    duration_minutes: int = Field(default=30, ge=15, le=120)


class AvailabilitySlot(BaseModel):
    """Available time slot."""
    start: datetime = Field(..., description="Slot start time")
    end: datetime = Field(..., description="Slot end time")
    available: bool = Field(..., description="Whether slot is available")


class AvailabilityResponse(BaseModel):
    """Availability check response."""
    slots: List[AvailabilitySlot] = Field(default_factory=list, description="Available slots")


class RecordingMetadata(BaseModel):
    """Recording metadata for S3 upload."""
    call_sid: str = Field(..., description="Call identifier")
    caller_number: str = Field(..., description="Caller phone number")
    start_time: datetime = Field(..., description="Recording start time")
    end_time: datetime = Field(..., description="Recording end time")
    duration_seconds: int = Field(..., description="Recording duration")
    language: LanguageCode = Field(default=LanguageCode.EN, description="Detected language")
    has_redacted_pii: bool = Field(default=True, description="Whether PII was redacted")
    file_path: str = Field(..., description="S3 file path")
    checksum: str = Field(..., description="File checksum")


class AuditLogEntry(BaseModel):
    """Audit log entry for QLDB."""
    call_sid: str = Field(..., description="Call identifier")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Event timestamp")
    event_type: str = Field(..., description="Event type")
    caller_number: str = Field(..., description="Caller phone number")
    data: Dict[str, Any] = Field(default_factory=dict, description="Event data")
    user_id: Optional[str] = Field(None, description="User/agent ID")
    ip_address: Optional[str] = Field(None, description="Caller IP if available")


class EscalationRequest(BaseModel):
    """Human escalation request."""
    call_sid: str = Field(..., description="Call identifier")
    caller_number: str = Field(..., description="Caller phone number")
    reason: str = Field(..., description="Escalation reason")
    confidence: float = Field(..., ge=0.0, le=1.0, description="AI confidence score")
    call_transcript: Optional[str] = Field(None, description="Full call transcript")
    detected_intent: IntentType = Field(..., description="Detected intent")


class ConsentResponse(BaseModel):
    """GDPR consent response."""
    granted: bool = Field(..., description="Whether consent was granted")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    recording_allowed: bool = Field(..., description="Whether recording is allowed")


class MetricsData(BaseModel):
    """Real-time metrics for Prometheus."""
    total_calls: int = Field(default=0, description="Total calls handled")
    active_calls: int = Field(default=0, description="Currently active calls")
    completed_calls: int = Field(default=0, description="Successfully completed calls")
    escalated_calls: int = Field(default=0, description="Calls escalated to humans")
    failed_calls: int = Field(default=0, description="Failed calls")
    avg_call_duration_seconds: float = Field(default=0.0, description="Average call duration")
    intent_distribution: Dict[str, int] = Field(default_factory=dict, description="Intent type counts")
    language_distribution: Dict[str, int] = Field(default_factory=dict, description="Language counts")
