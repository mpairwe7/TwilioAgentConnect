import html
from typing import Any


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    call_sid = str((event.get("queryStringParameters") or {}).get("CallSid") or "failover")
    room = html.escape(f"aegis-failover-{call_sid[:40]}", quote=True)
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
