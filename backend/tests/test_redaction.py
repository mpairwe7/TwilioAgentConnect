from voice_agent.security.redaction import PIIRedactor


def test_redacts_pan_ssn_and_cvv() -> None:
    raw = "Card 4111 1111 1111 1111 CVV 739 SSN 123-45-6789"
    res = PIIRedactor.redact(raw)
    assert "4111" not in res.text
    assert "739" not in res.text
    assert "123-45-6789" not in res.text
    assert "[REDACTED_PAN]" in res.text
    assert "[REDACTED_CVV]" in res.text
    assert "[REDACTED_SSN]" in res.text
    assert res.count == 3
    assert res.categories == ("CVV", "PAN", "SSN")


def test_redacts_13_digit_pan_spaced_ssn_and_cvv_variants() -> None:
    raw = "Card 4222222222222 ssn 123 45 6789 cvv number is 842 cvv - 9104"
    res = PIIRedactor.redact(raw)
    assert "4222222222222" not in res.text
    assert "123 45 6789" not in res.text
    assert "842" not in res.text
    assert "9104" not in res.text
    assert res.text.count("[REDACTED_CVV]") == 2


def test_preserves_phone_numbers_amounts_and_case_ids() -> None:
    raw = "Call +15550100100 about DSP-AB12CD34 for $1,840.00"
    res = PIIRedactor.redact(raw)
    assert res.text == raw
    assert res.count == 0


def test_redact_phone() -> None:
    assert PIIRedactor.redact_phone("+15550100100") == "***-***-0100"
    assert PIIRedactor.redact_phone("12") == "***"
