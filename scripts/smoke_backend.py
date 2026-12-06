"""Smoke test backend tanpa MT5. Jalankan: python scripts/smoke_backend.py"""
from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient
from app.main import app

def main():
    with TestClient(app) as c:
        r = c.get('/api/v1/health')
        print('health', r.status_code, r.json())
        r = c.get('/api/v1/flags')
        print('flags', r.status_code, len(r.json()))
        r = c.get('/api/v1/config')
        body = r.json()
        print('config password redacted:', body.get('mt5',{}).get('password'))
    print('SMOKE OK')

if __name__ == '__main__':
    main()
