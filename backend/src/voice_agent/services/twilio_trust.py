"""Twilio Lookup v2 & Verify v2 caller trust adapter with deterministic local mode."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from voice_agent.config import Settings

HIGH_RISK_DEMO_NUMBERS = {"+15550199999"}


@dataclass(frozen=True)
class CallerRiskAssessment:
    phone: str
    line_type: str
    sim_swap_risk: str
    risk_score: int
    source: str = "local"


class CallerTrustService:
    """Evaluates caller carrier risk and validates keypad PIN / OTP codes."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def assess_caller(
        self, phone: str, customer: dict[str, Any] | None = None
    ) -> CallerRiskAssessment:
        if self._settings.twilio_configured and self._settings.app_env != "local":
            try:
                async with httpx.AsyncClient(timeout=0.6) as client:
                    resp = await client.get(
                        f"https://lookups.twilio.com/v2/PhoneNumbers/{phone}",
                        params={"Fields": "line_type_intelligence,sim_swap"},
                        auth=(self._settings.twilio_account_sid, self._settings.twilio_auth_token),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    line_type = str(data.get("line_type_intelligence", {}).get("type", "mobile"))
                    swapped = bool(data.get("sim_swap", {}).get("swapped_period"))
                    score = 90 if swapped else (45 if line_type == "voip" else 20)
                    return CallerRiskAssessment(
                        phone=phone,
                        line_type=line_type,
                        sim_swap_risk="HIGH" if swapped else "LOW",
                        risk_score=score,
                        source="twilio_lookup_v2",
                    )
            except Exception:
                pass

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
            except Exception:
                return False, "twilio_verify_otp"

        expected_pin = str(customer["pin"]) if customer else "4821"
        expected_otp = str(customer["otp"]) if customer else "123456"
        if cleaned == expected_pin:
            return True, "dtmf_pin"
        if cleaned == expected_otp:
            return True, "otp_code"
        return False, "dtmf_pin"
