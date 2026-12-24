from __future__ import annotations

import json

from fastapi.testclient import TestClient

from voice_agent.config import Settings
from voice_agent.main import create_app


def _drain(ws: object) -> list[dict[str, object]]:
    frames: list[dict[str, object]] = []
    for _ in range(80):
        frame = ws.receive_json()  # type: ignore[attr-defined]
        frames.append(frame)
        if frame.get("type") == "end" or (
            frame.get("type") == "text" and frame.get("last") is True
        ):
            break
    return frames


def test_high_value_dispute_emits_redacted_handoff_and_conference_twiml() -> None:
    app = create_app(Settings(database_url="sqlite:///:memory:", llm_provider="mock"))
    call_sid = "CA_HANDOFF_TEST"
    with TestClient(app) as client:
        with client.websocket_connect("/ws/conversation-relay") as ws:
            ws.send_json(
                {
                    "type": "setup",
                    "sessionId": "SES_HO",
                    "callSid": call_sid,
                    "from": "+15550100100",
                    "to": "+18005550199",
                }
            )
            _drain(ws)
            for digit in "4821":
                ws.send_json({"type": "dtmf", "digit": digit})
            _drain(ws)

            ws.send_json(
                {
                    "type": "prompt",
                    "voicePrompt": "Dispute $4,200 unauthorized charge on 4111 1111 1111 1111",
                    "last": True,
                }
            )
            frames = _drain(ws)
            end_frame = next((f for f in frames if f["type"] == "end"), None)
            if end_frame is None:
                end_frame = ws.receive_json()
            assert end_frame["type"] == "end"

            handoff_data = str(end_frame["handoffData"])
            assert "4111" not in handoff_data
            parsed = json.loads(handoff_data)
            assert parsed["reason_code"] == "high_value_dispute"
            assert parsed["verification_status"] == "VERIFIED"

        webhook = client.post(
            "/webhooks/handoff",
            data={"CallSid": call_sid, "HandoffData": handoff_data},
        )
        assert webhook.status_code == 200
        assert "<Dial>" in webhook.text
        assert "<Conference" in webhook.text
        assert f"aegis-handoff-{parsed['handoff_id']}" in webhook.text

        handoffs = client.get("/api/handoffs").json()["handoffs"]
        assert len(handoffs) == 1
        ho_id = handoffs[0]["handoff_id"]
        claimed = client.post(
            f"/api/handoffs/{ho_id}/claim",
            json={"supervisor_name": "Alex Rivera"},
        )
        assert claimed.status_code == 200
        assert claimed.json()["status"] == "CLAIMED"
        assert claimed.json()["claimed_by"] == "Alex Rivera"

        resolved = client.post(f"/api/handoffs/{ho_id}/resolve")
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "RESOLVED"
