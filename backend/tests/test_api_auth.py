from fastapi.testclient import TestClient
from app.main import app
from app.services.api_auth import load_or_create_api_key


def test_non_get_requires_api_key(monkeypatch):
    key = load_or_create_api_key()
    client = TestClient(app)

    # GET allowed without key
    r = client.get('/api/v1/health')
    assert r.status_code == 200

    # POST without key rejected
    r = client.post('/api/v1/kill-switch/activate')
    assert r.status_code == 401

    # POST with wrong key rejected
    r = client.post('/api/v1/kill-switch/activate', headers={'X-API-Key': 'wrong'})
    assert r.status_code == 401

    # POST with correct key passes auth (may return 200 or app-level error, but not 401)
    r = client.post('/api/v1/kill-switch/activate', headers={'X-API-Key': key})
    assert r.status_code != 401


def test_cors_only_local_origin():
    key = load_or_create_api_key()
    client = TestClient(app)

    # allowed origin
    r = client.options('/api/v1/kill-switch/activate', headers={
        'Origin': 'http://localhost:3000',
        'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'X-API-Key',
    })
    assert r.headers.get('access-control-allow-origin') == 'http://localhost:3000'

    # random origin must NOT be echoed
    r = client.options('/api/v1/kill-switch/activate', headers={
        'Origin': 'https://evil.example',
        'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'X-API-Key',
    })
    assert r.headers.get('access-control-allow-origin') != 'https://evil.example'
