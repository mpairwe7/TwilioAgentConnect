from __future__ import annotations

import pytest
from pydantic import ValidationError

from voice_agent.protocol import (
    DtmfEvent,
    EndSessionMessage,
    ErrorEvent,
    InterruptEvent,
    LanguageMessage,
    PromptEvent,
    SetupEvent,
    TextTokenMessage,
    parse_inbound_event,
)


def test_parse_setup_event() -> None:
    event = parse_inbound_event(
        {
            "type": "setup",
            "sessionId": "VX123",
            "callSid": "CA123",
            "accountSid": "AC123",
            "from": "+15550100100",
            "to": "+18005550199",
            "customParameters": {"tier": "gold"},
        }
    )
    assert isinstance(event, SetupEvent)
    assert event.call_sid == "CA123"
    assert event.from_number == "+15550100100"
    assert event.custom_parameters == {"tier": "gold"}


def test_parse_prompt_interrupt_dtmf_error() -> None:
    prompt = parse_inbound_event({"type": "prompt", "voicePrompt": "Help", "last": True})
    assert isinstance(prompt, PromptEvent)
    assert prompt.voice_prompt == "Help"

    intr = parse_inbound_event(
        {
            "type": "interrupt",
            "utteranceUntilInterrupt": "Hello I am",
            "durationUntilInterruptMs": 420,
        }
    )
    assert isinstance(intr, InterruptEvent)
    assert intr.utterance_until_interrupt == "Hello I am"
    assert intr.duration_until_interrupt_ms == 420

    dtmf = parse_inbound_event({"type": "dtmf", "digit": "4"})
    assert isinstance(dtmf, DtmfEvent)
    assert dtmf.digit == "4"

    err = parse_inbound_event({"type": "error", "description": "stt timeout"})
    assert isinstance(err, ErrorEvent)
    assert err.description == "stt timeout"


def test_parse_unknown_type_fails() -> None:
    with pytest.raises(ValidationError):
        parse_inbound_event({"type": "unknown"})


def test_outbound_aliases() -> None:
    text_msg = TextTokenMessage(token="hi", last=True).model_dump(by_alias=True)
    assert text_msg == {
        "type": "text",
        "token": "hi",
        "last": True,
        "interruptible": True,
        "preemptible": True,
    }
    end_msg = EndSessionMessage(handoffData='{"handoff_id":"HO-1"}').model_dump(by_alias=True)
    assert end_msg == {"type": "end", "handoffData": '{"handoff_id":"HO-1"}'}
    lang_msg = LanguageMessage(ttsLanguage="es-US", transcriptionLanguage="es-US").model_dump(
        by_alias=True
    )
    assert lang_msg == {
        "type": "language",
        "ttsLanguage": "es-US",
        "transcriptionLanguage": "es-US",
    }
