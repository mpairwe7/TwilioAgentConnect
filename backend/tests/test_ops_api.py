from __future__ import annotations

from fastapi.testclient import TestClient

from voice_agent.config import Settings
from voice_agent.main import create_app


def test_twiml_health_status_and_drain_lifecycle() -> None:
    app = create_app(Settings(database_url="sqlite:///:memory:", llm_provider="mock"))
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"

        twiml = client.post("/twiml")
        assert twiml.status_code == 200
        assert "<ConversationRelay" in twiml.text
        assert 'transcriptionProvider="deepgram"' in twiml.text

        sys_status = client.get("/api/system/status")
        assert sys_status.status_code == 200
        data = sys_status.json()
        assert data["tac_sdk_version"]
        assert data["region"] == "us1"
        assert data["draining"] is False

        drain_on = client.post("/api/admin/drain", json={"draining": True})
        assert drain_on.status_code == 200
        assert drain_on.json()["draining"] is True
        assert client.get("/health/ready").status_code == 503

        twiml_draining = client.post("/twiml")
        assert twiml_draining.status_code == 200
        assert "<Conference" in twiml_draining.text

        drain_off = client.post("/api/admin/drain", json={"draining": False})
        assert drain_off.status_code == 200
        assert client.get("/health/ready").status_code == 200


def test_eval_scenarios_endpoint() -> None:
    app = create_app(Settings(database_url="sqlite:///:memory:", llm_provider="mock"))
    with TestClient(app) as client:
        res = client.get("/api/evals/scenarios")
        assert res.status_code == 200
        scenarios = res.json()["scenarios"]
        assert len(scenarios) == 6


def test_operator_api_key_enforced_when_configured() -> None:
    app = create_app(
        Settings(
            database_url="sqlite:///:memory:",
            llm_provider="mock",
            operator_api_key="secret-ops-key",
        )
    )
    with TestClient(app) as client:
        assert client.get("/api/system/status").status_code == 401
        assert client.get("/api/system/status", headers={"X-API-Key": "wrong"}).status_code == 401
        assert (
            client.get("/api/system/status", headers={"X-API-Key": "secret-ops-key"}).status_code
            == 200
        )
