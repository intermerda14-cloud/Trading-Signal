from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

log = logging.getLogger(__name__)


def _default_key_path() -> Path:
    # backend/app/services/.. -> repo root
    return Path(__file__).resolve().parents[3] / "config" / "api_key.txt"


def load_or_create_api_key(path: str | None = None) -> str:
    p = Path(path) if path else _default_key_path()
    if p.exists():
        key = p.read_text(encoding="utf-8").strip()
        if key:
            return key
    p.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_urlsafe(32)
    p.write_text(key, encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass
    log.info("api key created at %s", p.name)
    return key


class ApiKeyMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, key: str, exempt_paths: set[str] | None = None):
        super().__init__(app)
        self.key = key
        self.exempt_paths = exempt_paths or {"/api/v1/health"}

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return await call_next(request)
        path = request.url.path
        if path in self.exempt_paths:
            return await call_next(request)
        provided = request.headers.get("X-API-Key") or ""
        if not self.key or not secrets.compare_digest(provided, self.key):
            return JSONResponse(status_code=401, content={"detail": "missing/invalid X-API-Key"})
        return await call_next(request)
