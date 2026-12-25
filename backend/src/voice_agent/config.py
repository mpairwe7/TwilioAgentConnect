from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_FILES: tuple[Path, Path] = (REPO_ROOT / ".env", BACKEND_DIR / ".env")
DEFAULT_WELCOME_GREETING = (
    "Hello, you have reached Aegis Bank Fraud Protection. "
    "This call is recorded for your security. "
    "Please enter your four-digit PIN on your keypad, or tell me what suspicious activity you see."
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILES,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    app_env: Literal["local", "staging", "production"] = "local"
    region: str = "us1"
    log_level: str = "INFO"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_api_key: str = ""
    twilio_api_secret: str = ""
    twilio_specialist_phone: str = ""
    twilio_public_domain: str = "http://localhost:8000"
    twilio_validate_signature: bool = False
    twilio_conversation_service_sid: str = ""
    twilio_verify_service_sid: str = ""
    twilio_phone_number: str = ""
    operator_api_key: str = ""

    stt_provider: str = "deepgram"
    stt_fallback_provider: str = "google"
    tts_provider: str = "elevenlabs"
    tts_voice: str = "Jessica-flash_v2_5"
    tts_fallback_provider: str = "google"
    tts_fallback_voice: str = "en-US-Neural2-F"
    llm_turn_timeout_seconds: float = Field(default=6.0, ge=0.5)
    max_ws_frame_bytes: int = Field(default=16384, ge=1024)
    welcome_greeting: str = DEFAULT_WELCOME_GREETING

    llm_provider: Literal["mock", "gemini", "openai", "anthropic"] = "mock"
    llm_model: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    redis_url: str = ""
    session_ttl_seconds: int = 3600
    rate_limit_max_calls_per_minute: int = 20

    database_url: str = "sqlite:///./data/aegis_voice.db"

    ttft_budget_ms: int = Field(default=500, ge=50)
    ttft_warn_ms: int = Field(default=700, ge=100)
    tool_filler_delay_ms: int = Field(default=450, ge=50)
    tool_timeout_ms: int = Field(default=1800, ge=100)
    drain_timeout_seconds: int = Field(default=20, ge=1)

    @field_validator(
        "app_env",
        "region",
        "allowed_origins",
        "twilio_account_sid",
        "twilio_auth_token",
        "twilio_api_key",
        "twilio_api_secret",
        "twilio_specialist_phone",
        "twilio_public_domain",
        "twilio_conversation_service_sid",
        "twilio_verify_service_sid",
        "twilio_phone_number",
        "operator_api_key",
        "stt_provider",
        "stt_fallback_provider",
        "tts_provider",
        "tts_voice",
        "tts_fallback_provider",
        "tts_fallback_voice",
        "llm_provider",
        "llm_model",
        "gemini_api_key",
        "openai_api_key",
        "anthropic_api_key",
        "redis_url",
        "database_url",
        mode="before",
    )
    @classmethod
    def _strip_strings(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().upper() or "INFO"
        return value

    @field_validator("welcome_greeting", mode="before")
    @classmethod
    def _normalize_welcome_greeting(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or DEFAULT_WELCOME_GREETING
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or "sqlite:///./data/aegis_voice.db"
        return value

    @field_validator("twilio_public_domain", mode="before")
    @classmethod
    def _normalize_public_domain(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or "http://localhost:8000"
        return value

    @field_validator("region", mode="before")
    @classmethod
    def _normalize_region(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or "us1"
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def twilio_configured(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_auth_token)

    @property
    def websocket_public_url(self) -> str:
        base = self.twilio_public_domain.rstrip("/")
        if base.startswith("https://"):
            return "wss://" + base[len("https://") :] + "/ws/conversation-relay"
        if base.startswith("http://"):
            return "ws://" + base[len("http://") :] + "/ws/conversation-relay"
        return f"wss://{base}/ws/conversation-relay"

    @property
    def handoff_webhook_url(self) -> str:
        return f"{self.twilio_public_domain.rstrip('/')}/webhooks/handoff"


class _IsolatedSettings(Settings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def isolated_mock_settings(**overrides: Any) -> Settings:
    """Build deterministic local mock settings ignoring .env and process environment."""
    defaults: dict[str, Any] = {
        "app_env": "local",
        "llm_provider": "mock",
        "database_url": "sqlite:///:memory:",
        "redis_url": "",
        "twilio_validate_signature": False,
        "operator_api_key": "",
    }
    defaults.update(overrides)
    return _IsolatedSettings(**defaults)
