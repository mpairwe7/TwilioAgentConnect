from typing import Any

import pytest

from voice_agent.config import Settings, isolated_mock_settings

_ISOLATED_ENV_VARS = (
    "APP_ENV",
    "LLM_PROVIDER",
    "DATABASE_URL",
    "REDIS_URL",
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "TWILIO_API_KEY",
    "TWILIO_API_SECRET",
    "TWILIO_VALIDATE_SIGNATURE",
    "TWILIO_CONVERSATION_SERVICE_SID",
    "TWILIO_VERIFY_SERVICE_SID",
    "TWILIO_PHONE_NUMBER",
    "TWILIO_SPECIALIST_PHONE",
    "OPERATOR_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
)


@pytest.fixture
def mock_settings(monkeypatch: pytest.MonkeyPatch) -> Any:
    for var in _ISOLATED_ENV_VARS:
        monkeypatch.delenv(var, raising=False)

    def _build(**overrides: Any) -> Settings:
        return isolated_mock_settings(**overrides)

    return _build
