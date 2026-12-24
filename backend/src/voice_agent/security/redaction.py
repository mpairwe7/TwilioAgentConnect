"""Deterministic PCI and PII redaction applied across all voice boundaries."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_PAN_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,18}\d(?!\d)")
_SSN_RE = re.compile(
    r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)|\b(?:ssn|social security(?:\s+number)?)\s*(?:is|:)?\s*(\d{9})\b",
    re.IGNORECASE,
)
_CVV_RE = re.compile(
    r"\b(?:cvv|cvc|security code|card verification(?:\s+code)?)\s*(?:is|:)?\s*(\d{3,4})\b",
    re.IGNORECASE,
)


def _passes_luhn(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        val = int(ch)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


@dataclass(frozen=True)
class RedactionResult:
    text: str
    count: int = 0
    categories: tuple[str, ...] = field(default_factory=tuple)


class PIIRedactor:
    """Masks card numbers, SSNs, and CVVs while preserving phone numbers and case IDs."""

    @staticmethod
    def redact(text: str) -> RedactionResult:
        if not text:
            return RedactionResult(text=text)

        categories: set[str] = set()
        total = 0

        def replace_pan(match: re.Match[str]) -> str:
            nonlocal total
            raw = match.group(0)
            digits = re.sub(r"[ -]", "", raw)
            if len(digits) >= 13 and (_passes_luhn(digits) or len(digits) == 16):
                total += 1
                categories.add("PAN")
                return "[REDACTED_PAN]"
            return raw

        redacted = _PAN_CANDIDATE_RE.sub(replace_pan, text)

        def replace_ssn(match: re.Match[str]) -> str:
            nonlocal total
            total += 1
            categories.add("SSN")
            if match.group(1):
                return match.group(0).replace(match.group(1), "[REDACTED_SSN]")
            return "[REDACTED_SSN]"

        redacted = _SSN_RE.sub(replace_ssn, redacted)

        def replace_cvv(match: re.Match[str]) -> str:
            nonlocal total
            total += 1
            categories.add("CVV")
            return match.group(0).replace(match.group(1), "[REDACTED_CVV]")

        redacted = _CVV_RE.sub(replace_cvv, redacted)

        return RedactionResult(
            text=redacted,
            count=total,
            categories=tuple(sorted(categories)),
        )

    @classmethod
    def redact_phone(cls, phone: str) -> str:
        digits = re.sub(r"\D", "", phone)
        if len(digits) < 4:
            return "***"
        return f"***-***-{digits[-4:]}"
