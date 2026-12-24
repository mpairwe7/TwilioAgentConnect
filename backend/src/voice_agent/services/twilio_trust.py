import hmac
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx
import structlog

from voice_agent.config import Settings
from voice_agent.security.credentials import verify_secret

logger = structlog.get_logger(__name__)
HIGH_RISK_DEMO_NUMBERS = {"+15550199999"}


@dataclass(frozen=True)
class CallerRiskAssessment:
    phone: str
    line_type: str
    sim_swap_risk: str
    risk_score: int
    source: str = "local"


class CallerTrustService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def assess_caller(
        self, phone: str, customer: dict[str, Any] | None = None
    ) -> CallerRiskAssessment:
        if self._settings.twilio_configured and self._settings.app_env != "local":
            encoded_phone = quote(phone, safe="")
            try:
                async with httpx.AsyncClient(timeout=0.6) as client:
                    resp = await client.get(
                        f"https://lookups.twilio.com/v2/PhoneNumbers/{encoded_phone}",
                        params={"Fields": "line_type_intelligence,sim_swap"},
                        auth=(self._settings.twilio_account_sid, self._settings.twilio_auth_token),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    line_info = data.get("line_type_intelligence")
                    line_type = str(
                        (line_info if isinstance(line_info, dict) else {}).get("type") or "mobile"
                    )
                    sim_swap_pkg = data.get("sim_swap")
                    last_sim_swap = (
                        sim_swap_pkg.get("last_sim_swap")
                        if isinstance(sim_swap_pkg, dict)
                        else None
                    )
                    swapped = bool(
                        (last_sim_swap if isinstance(last_sim_swap, dict) else {}).get(
                            "swapped_in_period"
                        )
                    )
                    is_voip = line_type in {"fixedVoip", "nonFixedVoip"}
                    score = 90 if swapped else (45 if is_voip else 20)
                    return CallerRiskAssessment(
                        phone=phone,
                        line_type=line_type,
                        sim_swap_risk="HIGH" if swapped else "LOW",
                        risk_score=score,
                        source="twilio_lookup_v2",
                    )
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                logger.warning("twilio_lookup_failed", error=str(exc))
                return CallerRiskAssessment(
                    phone=phone,
                    line_type="unknown",
                    sim_swap_risk="UNKNOWN",
                    risk_score=85,
                    source="lookup_error_fallback",
                )

        if phone in HIGH_RISK_DEMO_NUMBERS or (
            customer and customer.get("risk_tier") == "ELEVATED"
        ):
            return CallerRiskAssessment(
                phone=phone,
                line_type="mobile",
                sim_swap_risk="HIGH",
                risk_score=90,
                source="local_lookup",
            )
        return CallerRiskAssessment(
            phone=phone,
            line_type="mobile",
            sim_swap_risk="LOW",
            risk_score=22,
            source="local_lookup",
        )

    async def verify_code(
        self,
        *,
        phone: str,
        code: str,
        customer: dict[str, Any] | None = None,
    ) -> tuple[bool, str]:
        cleaned = code.strip().rstrip("#")
        if not cleaned or cleaned == "0000":
            return False, "dtmf_pin"

        if (
            self._settings.twilio_configured
            and self._settings.twilio_verify_service_sid
            and len(cleaned) == 6
        ):
            try:
                async with httpx.AsyncClient(timeout=1.2) as client:
                    resp = await client.post(
                        f"https://verify.twilio.com/v2/Services/{self._settings.twilio_verify_service_sid}/VerificationCheck",
                        data={"To": phone, "Code": cleaned},
                        auth=(self._settings.twilio_account_sid, self._settings.twilio_auth_token),
                    )
                    resp.raise_for_status()
                    approved = resp.json().get("status") == "approved"
                    return approved, "twilio_verify_otp"
            except httpx.HTTPError as exc:
                logger.warning("twilio_verify_unavailable", error=str(exc))
                return False, "twilio_verify_unavailable"

        if customer is None:
            if self._settings.app_env != "local":
                return False, "missing_customer_profile"
            return (
                (
                    hmac.compare_digest(cleaned, "4821"),
                    "dtmf_pin",
                )
                if len(cleaned) == 4
                else (
                    hmac.compare_digest(cleaned, "123456"),
                    "otp_code",
                )
            )

        expected_pin = str(customer["pin"])
        expected_otp = str(customer["otp"])
        if verify_secret(cleaned, expected_pin):
            return True, "dtmf_pin"
        if verify_secret(cleaned, expected_otp):
            return True, "otp_code"
        return False, "dtmf_pin"
