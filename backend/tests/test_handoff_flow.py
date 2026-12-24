import json
from collections.abc import Callable

from fastapi.testclient import TestClient

from voice_agent.config import Settings
from voice_agent.evals.runner import receive_turn_frames
from voice_agent.main import create_app


def test_high_value_dispute_emits_redacted_handoff_and_conference_twiml(
    mock_settings: Callable[..., Settings],
) -> None:
    app = create_app(mock_settings())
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
            receive_turn_frames(ws)
            for digit in "4821":
                ws.send_json({"type": "dtmf", "digit": digit})
            receive_turn_frames(ws)

            ws.send_json(
                {
                    "type": "prompt",
                    "voicePrompt": "On Dec 24 I saw an unauthorized charge of $4,200 to dispute on 4111 1111 1111 1111",
                    "last": True,
                }
            )
            _, end_frame = receive_turn_frames(ws)
            assert end_frame is not None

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
