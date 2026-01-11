"""Application settings and configuration."""
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # SIP Configuration
    sip_trunk: str = ""
    sip_username: str = ""
    sip_password: str = ""

    # API Keys
    eleven_api_key: str = ""
    eleven_voice_id: str = ""
    openai_api_key: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""

    # Calendar Integration
    cronofy_token: str = ""
    cronofy_client_id: str = ""
    cronofy_client_secret: str = ""

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # AWS Configuration
    aws_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    s3_bucket: str = ""
    qldb_ledger: str = "ai-receptionist-audit"

    # Encryption
    encryption_key: str = ""

    # CRM Integration
    crm_webhook: str = ""
    hubspot_api_key: str = ""
    salesforce_token: str = ""

    # Audio Configuration
    loudness_lufs: float = -18.0
    sample_rate: int = 16000
    channels: int = 2

    # Human Escalation
    max_human_escalation: int = 12
    human_phone_number: str = ""

    # VIP Routing
    vip_phone_numbers: str = ""
    vip_executive_mobile: str = ""

    # Language Detection
    default_language: str = "en"
    supported_languages: str = "en,es,fr,de,it,pt,zh,ja"

    # Application Settings
    environment: str = "development"
    log_level: str = "INFO"
    max_call_duration: int = 3600
    call_timeout: int = 30

    # Consent
    gdpr_consent_required: bool = True
    recording_disclaimer: str = "This call is being recorded for quality and training purposes."

    # A/B Testing
    enable_ab_testing: bool = True
    prompt_variant: str = "A"

    # Monitoring
    prometheus_port: int = 9090
    enable_metrics: bool = True

    @property
    def vip_numbers_list(self) -> List[str]:
        """Parse comma-separated VIP numbers into list."""
        return [num.strip() for num in self.vip_phone_numbers.split(",") if num.strip()]

    @property
    def supported_languages_list(self) -> List[str]:
        """Parse comma-supported languages into list."""
        return [lang.strip() for lang in self.supported_languages.split(",") if lang.strip()]


settings = Settings()
