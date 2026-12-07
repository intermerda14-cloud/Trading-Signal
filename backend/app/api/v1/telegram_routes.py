from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Request

from app.config import load_settings
from app.services.telegram_bot import process_incoming_commands

logger = logging.getLogger(__name__)
router = APIRouter()


def _settings(request: Request):
    return getattr(request.app.state, "settings", load_settings())


@router.post("/telegram/poll")
def telegram_poll(request: Request, background_tasks: BackgroundTasks):
    """Manual trigger untuk poll Telegram updates + process command. Nanti diganti scheduler loop otomatis."""
    s = _settings(request)
    background_tasks.add_task(process_incoming_commands, s)
    return {"status": "polling queued"}


@router.get("/telegram/offset")
def telegram_offset():
    """Read last processed update offset (debug)."""
    offset_file = Path(__file__).resolve().parents[3] / "data" / "telegram_offset.txt"
    if not offset_file.exists():
        return {"offset": 0, "file": "not found"}
    try:
        offset = int(offset_file.read_text().strip())
        return {"offset": offset, "file": str(offset_file)}
    except Exception as e:
        return {"offset": 0, "error": str(e)}
