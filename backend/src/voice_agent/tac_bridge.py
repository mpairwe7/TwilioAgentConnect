"""Official Twilio Agent Connect (TAC 2.8+) bridge and ConversationRelay TwiML generator."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import version as pkg_version
from typing import Any

from tac import TAC, TACConfig
from tac.channels.voice import VoiceChannel
from tac.channels.voice.conversation_relay.twiml import generate_twiml

from voice_agent.config import Settings


@dataclass(frozen=True)
class TACStatus:
    sdk_version: str
    mode: str
    twilio_configured: bool
    region: str
    stt_provider: str
    stt_fallback_provider: str
    tts_provider: str
    tts_voice: str


class TACIntegration:
    """Wraps official twilio-agent-connect SDK while supporting zero-key local execution."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.sdk_version = pkg_version("twilio-agent-connect")
        self.tac: TAC | None = None
        self.voice_channel: VoiceChannel | None = None
        self.mode = "simulator"

        if settings.twilio_configured:
            tac_config = TACConfig.model_validate(
                {
                    "account_sid": settings.twilio_account_sid,
                    "auth_token": settings.twilio_auth_token,
                    "region": settings.region,
                    "phone_number": settings.twilio_phone_number or None,
                    "voice_public_domain": settings.twilio_public_domain,
                    "voice_websocket_path": "/ws/conversation-relay",
                    "voice_action_path": "/webhooks/handoff",
                    "conversation_configuration_id": settings.twilio_conversation_service_sid
                    or None,
                }
            )
            self.tac = TAC(config=tac_config)
            self.voice_channel = VoiceChannel(self.tac)
            self.mode = "live_tac"

    def build_conversation_relay_twiml(
        self,
        *,
        custom_parameters: dict[str, Any] | None = None,
        use_fallback_stt: bool = False,
    ) -> str:
        stt = (
            self._settings.stt_fallback_provider
            if use_fallback_stt
            else self._settings.stt_provider
        )
        options: dict[str, Any] = {
            "action_url": self._settings.handoff_webhook_url,
            "welcome_greeting": self._settings.welcome_greeting,
            "welcome_greeting_interruptible": "any",
            "tts_provider": self._settings.tts_provider,
            "voice": self._settings.tts_voice,
            "transcription_provider": stt,
            "interruptible": "any",
            "dtmf_detection": True,
            "ignore_backchannel": True,
            "report_input_during_agent_speech": "any",
            "custom_parameters": {
                "sttFallbackProvider": self._settings.stt_fallback_provider,
                "region": self._settings.region,
                **(custom_parameters or {}),
            },
        }
        return generate_twiml(
            websocket_url=self._settings.websocket_public_url,
            options=options,
        )

    def status(self) -> TACStatus:
        return TACStatus(
            sdk_version=self.sdk_version,
            mode=self.mode,
            twilio_configured=self._settings.twilio_configured,
            region=self._settings.region,
            stt_provider=self._settings.stt_provider,
            stt_fallback_provider=self._settings.stt_fallback_provider,
            tts_provider=self._settings.tts_provider,
            tts_voice=self._settings.tts_voice,
        )
