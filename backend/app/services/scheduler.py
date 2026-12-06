from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from app.config import Settings
from app.services.telegram_bot import process_incoming_commands

log = logging.getLogger(__name__)


async def shadow_loop(settings: Settings, stop: asyncio.Event) -> None:
    """Loop ringan: poll Telegram commands setiap interval. Shadow run-once bisa ditambah nanti."""
    interval = 8  # detik
    while not stop.is_set():
        try:
            process_incoming_commands(settings)
        except Exception as e:
            log.warning("scheduler telegram poll error: %s: %s", type(e).__name__, e)
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


async def start_scheduler(settings: Settings, stop: asyncio.Event) -> asyncio.Task:
    return asyncio.create_task(shadow_loop(settings, stop), name="shadow_loop")