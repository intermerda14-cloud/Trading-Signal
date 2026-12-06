from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.routes import router as v1_router
from app.api.v1.telegram_routes import router as telegram_router
from app.config import load_settings
from app.db import get_conn, migrate
from app.logging_setup import setup_logging
from app.services.scheduler import shadow_loop

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    settings = load_settings()
    conn = get_conn()
    migrate(conn)
    conn.close()
    # store redacted-safe settings on app state (password never logged)
    app.state.settings = settings
    log.info("startup complete mode=%s symbol=%s server_set=%s",
             settings.app.mode, settings.mt5.symbol, bool(settings.mt5.server))
    stop = asyncio.Event()
    task = asyncio.create_task(shadow_loop(settings, stop), name="shadow_loop")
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

app.include_router(v1_router, prefix="/api/v1")
app.include_router(telegram_router, prefix="/api/v1")


@app.get("/")
def root():
    return {"name": "signal-trader-backend", "api": "/api/v1", "docs": "/docs"}
