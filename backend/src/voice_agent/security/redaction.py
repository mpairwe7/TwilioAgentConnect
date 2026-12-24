import re
from dataclasses import dataclass, field

_DIGIT_RUN_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,}\d(?!\d)")
_SSN_RE = re.compile(
    r"(?<!\d)\d{3}[ -]\d{2}[ -]\d{4}(?!\d)|\b(?:ssn|social security(?:\s+number)?)\s*(?:is|:|-)?\s*(\d{9})\b",
    re.IGNORECASE,
)
_CVV_RE = re.compile(
    r"\b(?:cvv|cvc|security code|card verification(?:\s+code)?)(?:\s+number)?\s*(?:is|:|-)?\s*(\d{3,4})\b",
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


def _mask_pan_prefixes(segment: str) -> tuple[str, int]:
    """Scan a digit/separator run and redact any valid Luhn (or formatted 16-digit) PAN prefix."""
    digit_positions = [idx for idx, ch in enumerate(segment) if ch.isdigit()]
    if len(digit_positions) < 13:
        return segment, 0

    out: list[str] = []
    cursor = 0
    count = 0
    i = 0
    while i < len(digit_positions):
        matched_end: int | None = None
        remaining = len(digit_positions) - i
        if remaining >= 13:
            for length in range(min(19, remaining), 12, -1):
                start_pos = digit_positions[i]
                end_pos = digit_positions[i + length - 1] + 1
                raw_slice = segment[start_pos:end_pos]
                digits = "".join(ch for ch in raw_slice if ch.isdigit())
                if _passes_luhn(digits) or (
                    length == 16 and (" " in raw_slice or "-" in raw_slice)
                ):
                    out.append(segment[cursor:start_pos])
                    out.append("[REDACTED_PAN]")
                    cursor = end_pos
                    count += 1
                    matched_end = i + length
                    break
        if matched_end is not None:
            i = matched_end
        else:
            i += 1
    out.append(segment[cursor:])
    return "".join(out), count


_HOLD_BACK_PATTERNS = (
    re.compile(
        r"\b(?:cvv|cvc|ssn|social(?:\s+security(?:\s+number)?)?|security(?:\s+code)?|"
        r"card(?:\s+verification(?:\s+code)?)?)(?:\s+(?:number|code))?(?:\s+is)?[\s:=-]*[\d -]*$",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:social\s+s\w*|security\s+c\w*|card\s+v\w*|card\s+verification\s+c\w*|"
        r"(?:cvv|cvc|ssn|social\s+security|security\s+code|card\s+verification(?:\s+code)?)"
        r"(?:\s+(?:number|code))?\s+(?:n\w*|c\w*|i\w*))$",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:c|cv|s|ss|so|soc|soci|socia|se|sec|secu|secur|securi|securit|"
        r"ca|car|v|ve|ver|veri|verif|verifi|verific|verifica|verificat|verificati|verificatio|"
        r"co|cod|n|nu|num|numb|numbe|i)$",
        re.IGNORECASE,
    ),
    re.compile(r"\d[\d -]*$"),
)
_MAX_HOLDBACK_CHARS = 96


def _safe_split_index(text: str) -> int:
    split = len(text)
    for pattern in _HOLD_BACK_PATTERNS:
        match = pattern.search(text)
        if match and match.start() < split:
            split = match.start()
    if len(text) - split > _MAX_HOLDBACK_CHARS:
        split = len(text) - _MAX_HOLDBACK_CHARS
    return split


@dataclass(frozen=True)
class RedactionResult:
    text: str
    count: int = 0
    categories: tuple[str, ...] = field(default_factory=tuple)


class StreamingPIIRedactor:
    """Buffers ambiguous trailing fragments so PAN, SSN, and CVV patterns are redacted across chunk boundaries."""

    def __init__(self) -> None:
        self._buffer = ""

    def feed(self, chunk: str) -> RedactionResult:
        if not chunk:
            return RedactionResult(text="")
        self._buffer += chunk
        split = _safe_split_index(self._buffer)
        if split <= 0:
            return RedactionResult(text="")
        emit_raw = self._buffer[:split]
        self._buffer = self._buffer[split:]
        return PIIRedactor.redact(emit_raw)

    def flush(self) -> RedactionResult:
        if not self._buffer:
            return RedactionResult(text="")
        remaining = self._buffer
        self._buffer = ""
        return PIIRedactor.redact(remaining)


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
            masked, replaced = _mask_pan_prefixes(match.group(0))
            if replaced > 0:
                total += replaced
                categories.add("PAN")
            return masked

        redacted = _DIGIT_RUN_RE.sub(replace_pan, text)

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
