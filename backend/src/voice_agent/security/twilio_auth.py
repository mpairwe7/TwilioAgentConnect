"""Twilio webhook HMAC signature validation."""

from __future__ import annotations

from fastapi import HTTPException, Request, status
from twilio.request_validator import RequestValidator

from voice_agent.config import Settings


async def verify_twilio_request(request: Request, settings: Settings) -> None:
    """Validate X-Twilio-Signature when enforcement is enabled."""
    if not settings.twilio_validate_signature:
        return
    if not settings.twilio_auth_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Twilio signature validation is enabled without TWILIO_AUTH_TOKEN.",
        )

    signature = request.headers.get("X-Twilio-Signature", "")
    if not signature:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing X-Twilio-Signature header.",
        )

    form_data = await request.form()
    params = {k: str(v) for k, v in form_data.items()}
    public_url = f"{settings.twilio_public_domain.rstrip('/')}{request.url.path}"
    if request.url.query:
        public_url = f"{public_url}?{request.url.query}"

    validator = RequestValidator(settings.twilio_auth_token)
    if not validator.validate(public_url, params, signature):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-Twilio-Signature header.",
        )
