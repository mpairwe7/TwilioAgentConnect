import base64
import binascii
import html
import re
from typing import Any
from urllib.parse import parse_qs

_SAFE_SID_RE = re.compile(r"[^A-Za-z0-9_-]")


def _extract_call_sid(event: dict[str, Any]) -> str:
    query = event.get("queryStringParameters") or {}
    if isinstance(query, dict) and query.get("CallSid"):
        return str(query["CallSid"])
    raw_body = event.get("body")
    if isinstance(raw_body, str) and raw_body:
        if event.get("isBase64Encoded"):
            try:
                raw_body = base64.b64decode(raw_body).decode("utf-8", errors="ignore")
            except (binascii.Error, ValueError):
                return "failover"
        form = parse_qs(raw_body)
        if form.get("CallSid"):
            return form["CallSid"][0]
    return "failover"


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    call_sid = _SAFE_SID_RE.sub("", _extract_call_sid(event))[:40] or "failover"
    room = html.escape(f"aegis-failover-{call_sid}", quote=True)
    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        "<Say>Connecting you directly to our fraud protection team.</Say>"
        f'<Dial><Conference beep="false">{room}</Conference></Dial>'
        "</Response>"
    )
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/xml"},
        "body": twiml,
    }
