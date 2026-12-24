"""Twilio ConversationRelay WebSocket JSON protocol models."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class SetupEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["setup"]
    session_id: str = Field(alias="sessionId")
    call_sid: str = Field(alias="callSid")
    account_sid: str = Field(default="AC_LOCAL_DEMO", alias="accountSid")
    from_number: str = Field(default="+15550100100", alias="from")
    to_number: str = Field(default="+18005550199", alias="to")
    parent_call_sid: str | None = Field(default=None, alias="parentCallSid")
    direction: str = "inbound"
    custom_parameters: dict[str, Any] = Field(default_factory=dict, alias="customParameters")


class PromptEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["prompt"]
    voice_prompt: str = Field(alias="voicePrompt")
    lang: str = "en-US"
    last: bool = True


class InterruptEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["interrupt"]
    utterance_until_interrupt: str = Field(default="", alias="utteranceUntilInterrupt")
    duration_until_interrupt_ms: int = Field(default=0, alias="durationUntilInterruptMs")


class DtmfEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["dtmf"]
    digit: str = Field(min_length=1, max_length=1)


class ErrorEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["error"]
    description: str = "unknown error"


InboundRelayEvent = Annotated[
    SetupEvent | PromptEvent | InterruptEvent | DtmfEvent | ErrorEvent,
    Field(discriminator="type"),
]

_INBOUND_ADAPTER: TypeAdapter[InboundRelayEvent] = TypeAdapter(InboundRelayEvent)


def parse_inbound_event(payload: dict[str, Any]) -> InboundRelayEvent:
    """Validate and deserialize a raw ConversationRelay inbound frame."""
    return _INBOUND_ADAPTER.validate_python(payload)


class TextTokenMessage(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    type: Literal["text"] = "text"
    token: str
    last: bool = False
    interruptible: bool = True
    preemptible: bool = True


class PlayMessage(BaseModel):
    type: Literal["play"] = "play"
    source: str
    loop: int = 1
    preemptible: bool = False
    interruptible: bool = True


class SendDigitsMessage(BaseModel):
    type: Literal["sendDigits"] = "sendDigits"
    digits: str


class LanguageMessage(BaseModel):
    type: Literal["language"] = "language"
    language: str


class EndSessionMessage(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    type: Literal["end"] = "end"
    handoff_data: str = Field(default="{}", alias="handoffData")


OutboundRelayMessage = (
    TextTokenMessage | PlayMessage | SendDigitsMessage | LanguageMessage | EndSessionMessage
)
