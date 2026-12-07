from fastapi.testclient import TestClient
from app.main import app
from app.services.api_auth import load_or_create_api_key


def _h():
    return {"X-API-Key": load_or_create_api_key()}


def test_flags_list_and_toggle():
    with TestClient(app) as c:
        r = c.get("/api/v1/flags")
        assert r.status_code == 200
        flags = {f["key"]: f for f in r.json()}
        assert "risk_manager" in flags
        assert "auto_execution" in flags

        # toggle a non-locked flag
        r = c.patch("/api/v1/flags/telegram_bot", json={"enabled": True}, headers=_h())
        assert r.status_code == 200
        assert r.json()["enabled"] is True
        r = c.patch("/api/v1/flags/telegram_bot", json={"enabled": False}, headers=_h())
        assert r.status_code == 200


def test_risk_manager_locked_when_auto_execution_on():
    with TestClient(app) as c:
        # enable auto_execution -> risk_manager locked on
        r = c.patch("/api/v1/flags/auto_execution", json={"enabled": True}, headers=_h())
        assert r.status_code == 200
        # try to disable risk_manager -> 409
        r = c.patch("/api/v1/flags/risk_manager", json={"enabled": False}, headers=_h())
        assert r.status_code == 409
        # disable auto_execution
        r = c.patch("/api/v1/flags/auto_execution", json={"enabled": False}, headers=_h())
        assert r.status_code == 200
