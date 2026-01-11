"""Test settings configuration."""
import pytest
from app.config.settings import Settings


def test_settings_load():
    """Test that settings can be loaded."""
    settings = Settings()
    assert settings is not None
    assert settings.redis_url is not None


def test_vip_numbers_parsing():
    """Test VIP numbers list parsing."""
    settings = Settings()
    settings.vip_phone_numbers = "+15551234567, +15557654321,  +15559999999  "
    numbers = settings.vip_numbers_list
    assert len(numbers) == 3
    assert "+15551234567" in numbers
    assert "+15557654321" in numbers
    assert "+15559999999" in numbers


def test_supported_languages_parsing():
    """Test supported languages list parsing."""
    settings = Settings()
    settings.supported_languages = "en,es,fr,de,it"
    languages = settings.supported_languages_list
    assert len(languages) == 5
    assert "en" in languages
    assert "es" in languages
