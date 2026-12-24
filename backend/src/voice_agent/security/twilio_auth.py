import hmac

from fastapi import HTTPException, Request, WebSocket, status
from twilio.request_validator import RequestValidator

from voice_agent.config import Settings


def _validate_hmac(url: str, params: dict[str, str], signature: str, auth_token: str) -> None:
    if not auth_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Twilio signature validation is enabled without TWILIO_AUTH_TOKEN.",
        )
    if not signature:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing X-Twilio-Signature header.",
        )
    if not RequestValidator(auth_token).validate(url, params, signature):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-Twilio-Signature header.",
        )


def _public_url(path: str, query: str, settings: Settings) -> str:
    base = f"{settings.twilio_public_domain.rstrip('/')}{path}"
    return f"{base}?{query}" if query else base


async def verify_twilio_request(request: Request, settings: Settings) -> None:
    if not settings.twilio_validate_signature:
        return
    form_data = await request.form()
    params = {k: str(v) for k, v in form_data.items()}
    _validate_hmac(
        _public_url(request.url.path, request.url.query, settings),
        params,
        request.headers.get("X-Twilio-Signature", ""),
        settings.twilio_auth_token,
    )


def verify_twilio_websocket(websocket: WebSocket, settings: Settings) -> bool:
    if not settings.twilio_validate_signature:
        return True
    try:
        _validate_hmac(
            _public_url(websocket.url.path, websocket.url.query, settings),
            {},
            websocket.headers.get("X-Twilio-Signature", ""),
            settings.twilio_auth_token,
        )
        return True
    except HTTPException:
        return False


def verify_operator_api_key(request: Request) -> None:
    settings: Settings = request.app.state.settings
    expected = settings.operator_api_key
    if not expected:
        if settings.app_env != "local":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPERATOR_API_KEY must be configured outside local environment.",
            )
        return
    provided = request.headers.get("X-API-Key", "")
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid operator API key.",
        )
