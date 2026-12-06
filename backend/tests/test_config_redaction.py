from fastapi.testclient import TestClient
from app.main import app


def test_config_redacts_password():
    with TestClient(app) as c:
        r = c.get("/api/v1/config")
        assert r.status_code == 200
        body = r.json()
        # password must never be exposed
        assert body["mt5"]["password"] in ("", "***REDACTED***")
        # must not echo raw secrets
        assert "ISI_PASSWORD" not in str(body)
