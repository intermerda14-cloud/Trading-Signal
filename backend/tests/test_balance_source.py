from fastapi.testclient import TestClient
from app.main import app
from app.services.api_auth import load_or_create_api_key
from app.api.v1 import routes

def _h():
    return {"X-API-Key": load_or_create_api_key()}

def test_demo_execute_rejects_when_balance_unavailable(monkeypatch):
    from app.services import execution_service
    monkeypatch.setattr(execution_service, "_balance_from_mt5", lambda s: 0.0)
    client = TestClient(app)
    r = client.post("/api/v1/demo/execute?confirm=true&dry_run=true", headers=_h())
    assert r.status_code == 400
    assert "saldo tidak tersedia" in r.text

def test_risk_pnl_no_client_balance_param(monkeypatch):
    monkeypatch.setattr(routes, "_balance_from_mt5", lambda s: 0.0)
    client = TestClient(app)
    r = client.get("/api/v1/risk/pnl?balance=999999")
    assert r.status_code == 400
    assert "saldo tidak tersedia" in r.text
