from voice_agent.security.redaction import PIIRedactor, StreamingPIIRedactor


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


def test_redacts_multilingual_cvv_and_ssn_and_streams_across_chunks() -> None:
    es = PIIRedactor.redact(
        "Mi código de seguridad 739 y cvv es 842, número de seguro social 123456789"
    )
    assert "739" not in es.text
    assert "842" not in es.text
    assert "123456789" not in es.text
    assert es.text.count("[REDACTED_CVV]") == 2
    assert "[REDACTED_SSN]" in es.text

    fr = PIIRedactor.redact(
        "Mon code de sécurité 519, cryptogramme 9042, numéro de sécurité sociale est 987654321"
    )
    assert "519" not in fr.text
    assert "9042" not in fr.text
    assert "987654321" not in fr.text
    assert fr.text.count("[REDACTED_CVV]") == 2
    assert "[REDACTED_SSN]" in fr.text

    chunks = [
        "Mi código de ",
        "seguridad es ",
        "739 y mon ",
        "code de séc",
        "urité 519 y ",
        "numéro de sécurité ",
        "sociale 123456789.",
    ]
    streamer = StreamingPIIRedactor()
    out = "".join(streamer.feed(chunk).text for chunk in chunks) + streamer.flush().text
    assert "739" not in out
    assert "519" not in out
    assert "123456789" not in out
    assert out.count("[REDACTED_CVV]") == 2
    assert "[REDACTED_SSN]" in out


def test_redact_structure_masks_key_context_secrets() -> None:
    cleaned, count = PIIRedactor.redact_structure(
        {
            "type": "info",
            "name": "debug",
            "value": {
                "cvv": "739",
                "security_code": 842,
                "securityCode": "9104",
                "card_cvv": "551",
                "nested": [
                    {"ssn": "123456789"},
                    {"name": "ssn", "value": "987654321"},
                ],
                "amount": 739.0,
            },
        }
    )
    assert count == 6
    assert cleaned["value"]["cvv"] == "[REDACTED_CVV]"
    assert cleaned["value"]["security_code"] == "[REDACTED_CVV]"
    assert cleaned["value"]["securityCode"] == "[REDACTED_CVV]"
    assert cleaned["value"]["card_cvv"] == "[REDACTED_CVV]"
    assert cleaned["value"]["nested"][0]["ssn"] == "[REDACTED_SSN]"
    assert cleaned["value"]["nested"][1]["value"] == "[REDACTED_SSN]"
    assert cleaned["value"]["amount"] == 739.0


def test_redacts_delimiter_variants_nir_double_spaces_and_avoids_backtracking() -> None:
    import time

    samples = [
        ("CVV is: 739", "739"),
        ("CVV = 842", "842"),
        ("CVV2: 519", "519"),
        ("SSN = 123456789", "123456789"),
        ("code de sécurité est : 614", "614"),
        ("numéro de sécurité sociale 1 85 05 78 006 084 36", "084 36"),
        ("4111  1111  1111  1111", "4111"),
    ]
    for raw, secret in samples:
        res = PIIRedactor.redact(raw)
        assert secret not in res.text, f"Failed to redact {secret!r} from {raw!r}: {res.text!r}"

    started = time.perf_counter()
    StreamingPIIRedactor().feed("cvv" + " " * 10000 + "x")
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert elapsed_ms < 50.0, f"Unexpected backtracking time: {elapsed_ms:.1f} ms"
