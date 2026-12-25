import re
from dataclasses import dataclass, field
from typing import Any

_DIGIT_RUN_RE = re.compile(r"(?<!\d)(?:\d[ \t.\-\u2013\u2014]{0,2}){12,}\d(?!\d)")
_NIR_LABELS = r"(?:nir|(?:num[ée]ro\s+de\s+)?s[ée]curit[ée]\s+sociale)"
_SSN_LABELS = (
    r"(?:ssn|nss|nir|social\s+security(?:\s+number)?|"
    r"(?:n[úu]mero\s+de\s+)?seguro\s+social|"
    r"(?:num[ée]ro\s+de\s+)?s[ée]curit[ée]\s+sociale)"
)
_CVV_LABELS = (
    r"(?:cvv2?|cvc2?|security\s+code|card\s+verification(?:\s+code)?|"
    r"c[óo]digo\s+de\s+seguridad|c[óo]digo\s+de\s+verificaci[óo]n(?:\s+de\s+(?:la\s+)?tarjeta)?|"
    r"code\s+de\s+s[ée]curit[ée]|code\s+de\s+v[ée]rification(?:\s+de\s+(?:la\s+)?carte)?|"
    r"cryptogramme(?:\s+visuel)?)"
)
_SSN_RE = re.compile(
    r"(?<!\d)\d{3}[ \t.\-\u2013\u2014]{1,2}\d{2}[ \t.\-\u2013\u2014]{1,2}\d{4}(?!\d)"
    rf"|\b{_NIR_LABELS}\s*(?:est\s*)?(?:[:=\-]\s*)?(\d(?:[ \t\-]*\d){{14}})\b"
    rf"|\b{_SSN_LABELS}\s*(?:(?:is|es|est)\s*)?(?:[:=\-]\s*)?(\d{{9}})\b",
    re.IGNORECASE,
)
_CVV_RE = re.compile(
    rf"\b{_CVV_LABELS}(?:\s+(?:number|n[úu]mero|num[ée]ro))?\s*(?:(?:is|es|est)\s*)?(?:[:=\-]\s*)?(\d{{3,4}})\b",
    re.IGNORECASE,
)
_SSN_KEY_RE = re.compile(rf"\b{_SSN_LABELS}\b", re.IGNORECASE)
_CVV_KEY_RE = re.compile(rf"\b{_CVV_LABELS}\b", re.IGNORECASE)
_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_KEY_SEP_RE = re.compile(r"[_-]+")
_CVV_VALUE_RE = re.compile(r"(?<!\d)\d{3,4}(?!\d)")
_SSN_VALUE_RE = re.compile(r"(?<!\d)(?:\d(?:[ \t\-]*\d){14}|\d{9})(?!\d)")


def _normalize_key(key: str) -> str:
    return _KEY_SEP_RE.sub(" ", _CAMEL_BOUNDARY_RE.sub(r"\1 \2", key)).strip()


def _sensitive_key_kind(key: str) -> str | None:
    norm = _normalize_key(key)
    if _SSN_KEY_RE.search(norm):
        return "SSN"
    if _CVV_KEY_RE.search(norm):
        return "CVV"
    return None


def _mask_span(text: str, start: int, end: int, replacement: str) -> str:
    return f"{text[:start]}{replacement}{text[end:]}"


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
        r"\b(?:cvv2?|cvc2?|ssn|nss|nir|social(?:\s+security(?:\s+number)?)?|security(?:\s+code)?|"
        r"card(?:\s+verification(?:\s+code)?)?|"
        r"c[óo]digo(?:\s+de\s+(?:seguridad|verificaci[óo]n(?:\s+de\s+(?:la\s+)?tarjeta)?))?|"
        r"code(?:\s+de\s+(?:s[ée]curit[ée]|v[ée]rification(?:\s+de\s+(?:la\s+)?carte)?))?|"
        r"cryptogramme(?:\s+visuel)?|"
        r"(?:n[úu]mero\s+de\s+)?seguro(?:\s+social)?|"
        r"(?:num[ée]ro\s+de\s+)?s[ée]curit[ée](?:\s+sociale)?)"
        r"(?:\s+(?:number|code|n[úu]mero|num[ée]ro))?(?:\s+(?:is|es|est))?[\s:=-]*(?:\d[\d \t.\-\u2013\u2014]*)?$",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:social\s+s\w*|security\s+c\w*|card\s+v\w*|card\s+verification\s+c\w*|"
        r"c[óo]digo(?:\s+d\w*(?:\s+(?:s\w*|v\w*))?)?|"
        r"c[óo]digo\s+de\s+verificaci[óo]n(?:\s+d\w*(?:\s+(?:l\w*\s+)?t\w*)?)?|"
        r"n[úu]mero(?:\s+d\w*(?:\s+s\w*(?:\s+s\w*)?)?)?|"
        r"seguro\s+s\w*|"
        r"code(?:\s+d\w*(?:\s+(?:s\w*|v\w*))?)?|"
        r"code\s+de\s+v[ée]rification(?:\s+d\w*(?:\s+(?:l\w*\s+)?c\w*)?)?|"
        r"num[ée]ro(?:\s+d\w*(?:\s+s\w*(?:\s+s\w*)?)?)?|"
        r"s[ée]curit[ée]\s+s\w*|"
        r"cryptogramme(?:\s+v\w*)?|"
        rf"(?:{_SSN_LABELS}|{_CVV_LABELS})"
        r"(?:\s+(?:number|n[úu]mero|num[ée]ro|code))?\s+(?:n\w*|c\w*|i\w*|e\w*))\s*$",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:c|cv|s|ss|so|soc|soci|socia|se|sec|secu|secur|securi|securit|seg|segur|"
        r"s[ée]|s[ée]c|s[ée]cu|s[ée]cur|s[ée]curi|s[ée]curit|"
        r"ca|car|v|ve|ver|veri|verif|verifi|verific|verifica|verificat|verificati|verificatio|"
        r"co|cod|c[óo]|c[óo]d|c[óo]di|c[óo]dig|cr|cry|cryp|crypt|crypto|cryptog|cryptogr|"
        r"cryptogra|cryptogram|cryptogramm|n|ns|ni|nu|num|numb|numbe|n[úu]|n[úu]m|n[úu]me|n[úu]mer|"
        r"num[ée]|num[ée]r|i|is|e|es|est)$",
        re.IGNORECASE,
    ),
    re.compile(r"\d[\d -]*$"),
)
_MAX_HOLDBACK_CHARS = 128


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
            group_idx = 1 if match.group(1) else (2 if match.group(2) else None)
            if group_idx is not None:
                start = match.start(group_idx) - match.start(0)
                end = match.end(group_idx) - match.start(0)
                return _mask_span(match.group(0), start, end, "[REDACTED_SSN]")
            return "[REDACTED_SSN]"

        redacted = _SSN_RE.sub(replace_ssn, redacted)

        def replace_cvv(match: re.Match[str]) -> str:
            nonlocal total
            total += 1
            categories.add("CVV")
            start = match.start(1) - match.start(0)
            end = match.end(1) - match.start(0)
            return _mask_span(match.group(0), start, end, "[REDACTED_CVV]")

        redacted = _CVV_RE.sub(replace_cvv, redacted)

        return RedactionResult(
            text=redacted,
            count=total,
            categories=tuple(sorted(categories)),
        )

    @classmethod
    def _redact_keyed_scalar(cls, kind: str, val: Any) -> tuple[Any, int, set[str]]:
        if isinstance(val, bool) or not isinstance(val, (str, int, float)):
            return val, 0, set()
        raw = str(int(val)) if isinstance(val, float) and val.is_integer() else str(val)
        res = cls.redact(raw)
        if res.count > 0:
            return res.text, res.count, set(res.categories)
        pattern = _SSN_VALUE_RE if kind == "SSN" else _CVV_VALUE_RE
        marker = "[REDACTED_SSN]" if kind == "SSN" else "[REDACTED_CVV]"
        replaced, count = pattern.subn(marker, raw)
        if count > 0:
            return replaced, count, {kind}
        return val, 0, set()

    @classmethod
    def _redact_structure_with_categories(cls, obj: Any) -> tuple[Any, int, set[str]]:
        if isinstance(obj, str):
            res = cls.redact(obj)
            return res.text, res.count, set(res.categories)
        if isinstance(obj, dict):
            total = 0
            categories: set[str] = set()
            cleaned: dict[Any, Any] = {}
            sibling_name = obj.get("name") if isinstance(obj.get("name"), str) else obj.get("key")
            sibling_kind = (
                _sensitive_key_kind(sibling_name) if isinstance(sibling_name, str) else None
            )
            for key, val in obj.items():
                kind = _sensitive_key_kind(key) if isinstance(key, str) else None
                if kind is None and key == "value":
                    kind = sibling_kind
                if kind is not None:
                    masked_val, count, val_cats = cls._redact_keyed_scalar(kind, val)
                    if count > 0:
                        cleaned[key] = masked_val
                        total += count
                        categories.update(val_cats)
                        continue
                nested_val, nested_count, nested_cats = cls._redact_structure_with_categories(val)
                cleaned[key] = nested_val
                total += nested_count
                categories.update(nested_cats)
            return cleaned, total, categories
        if isinstance(obj, (list, tuple)):
            total = 0
            categories = set()
            cleaned_list: list[Any] = []
            for item in obj:
                nested_item, nested_count, nested_cats = cls._redact_structure_with_categories(item)
                cleaned_list.append(nested_item)
                total += nested_count
                categories.update(nested_cats)
            return cleaned_list, total, categories
        return obj, 0, set()

    @classmethod
    def redact_structure(cls, obj: Any) -> tuple[Any, int]:
        cleaned, total, _ = cls._redact_structure_with_categories(obj)
        return cleaned, total

    @classmethod
    def scan_structure_categories(cls, obj: Any) -> tuple[str, ...]:
        _, _, categories = cls._redact_structure_with_categories(obj)
        return tuple(sorted(categories))

    @classmethod
    def redact_phone(cls, phone: str) -> str:
        digits = re.sub(r"\D", "", phone)
        if len(digits) < 4:
            return "***"
        return f"***-***-{digits[-4:]}"
