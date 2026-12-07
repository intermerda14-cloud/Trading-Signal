from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.routes import router as v1_router
from app.api.v1.telegram_routes import router as telegram_router
from app.config import load_settings
from app.db import get_conn, migrate
from app.logging_setup import setup_logging
from app.services.api_auth import ApiKeyMiddleware, load_or_create_api_key
from app.services.scheduler import shadow_loop

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    settings = load_settings()
    conn = get_conn()
    migrate(conn)
    conn.close()
    # restore persisted kill-switch
    try:
        from app.services.kill_switch import restore_from_db
        restore_from_db()
    except Exception as e:
        log.warning("kill_switch restore skipped: %s: %s", type(e).__name__, e)
    # best-effort startup reconcile (MT5 history -> journal); never block startup hard
    try:
        from app.services.mt5_connector import MT5Connector
        from app.services.journal_service import reconcile_from_mt5_history
        c = MT5Connector(settings.mt5)
        rec = reconcile_from_mt5_history(c, settings.mt5.symbol, days=14)
        log.info("startup reconcile profile=%s %s", settings.profile, rec)
    except Exception as e:
        log.warning("startup reconcile skipped: %s: %s", type(e).__name__, e)

    # retention: only stale/temp data
    try:
        from app.services.maintenance_service import cleanup_stale_data
        ret = cleanup_stale_data(snapshot_days=14, alert_days=30, log_days=14)
        log.info("startup retention %s", ret.get('deleted'))
    except Exception as e:
        log.warning("startup retention skipped: %s: %s", type(e).__name__, e)
    # store redacted-safe settings on app state (password never logged)
    app.state.settings = settings
    log.info("startup complete profile=%s mode=%s symbol=%s server_set=%s",
             settings.profile, settings.app.mode, settings.mt5.symbol, bool(settings.mt5.server))
    stop = asyncio.Event()
    task = asyncio.create_task(shadow_loop(app.state, stop), name="shadow_loop")
    app.state.scheduler_stop = stop
    app.state.scheduler_task = task
    try:
        yield
    finally:
        stop.set()
        task.cancel()
        try:
            await task
        except BaseException:
            pass


app = FastAPI(
    title="Signal Trader Backend",
    version="0.1.0",
    description="MVP backend. Strategi v1 (Plan A) saja. LLM opsional. Frontend tanpa logika sinyal/risiko.",
    lifespan=lifespan,
)

# CORS: local app origin only
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
)

# API key for all non-GET (local token file, gitignored)
key = load_or_create_api_key()
app.state.api_key = key
app.add_middleware(ApiKeyMiddleware, key=key, exempt_paths={"/api/v1/health", "/api/v1/auth/token"})

app.include_router(v1_router, prefix="/api/v1")
app.include_router(telegram_router, prefix="/api/v1")


@app.get("/")
def root():
    return {"name": "signal-trader-backend", "api": "/api/v1", "docs": "/docs"}
