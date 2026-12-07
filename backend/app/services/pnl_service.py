from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import get_conn


def realized_loss_pct(balance: float, now: datetime | None = None, tz_offset_hours: int = 0) -> dict[str, Any]:
    if balance <= 0:
        return {"daily_pnl": 0.0, "weekly_pnl": 0.0, "daily_loss_pct": 0.0, "weekly_loss_pct": 0.0}
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc) + timedelta(hours=tz_offset_hours)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=tz_offset_hours)
    week_start = (now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now.weekday())) - timedelta(hours=tz_offset_hours)
    conn = get_conn()
    day = conn.execute(
        "SELECT SUM(pnl) FROM journal_trades WHERE closed_at_utc >= ? AND closed_at_utc <= ? AND pnl IS NOT NULL",
        (day_start.isoformat(), now.isoformat()),
    ).fetchone()[0] or 0.0
    week = conn.execute(
        "SELECT SUM(pnl) FROM journal_trades WHERE closed_at_utc >= ? AND closed_at_utc <= ? AND pnl IS NOT NULL",
        (week_start.isoformat(), now.isoformat()),
    ).fetchone()[0] or 0.0
    conn.close()
    daily_pnl = float(day)
    weekly_pnl = float(week)
    return {
        "daily_pnl": daily_pnl,
        "weekly_pnl": weekly_pnl,
        "daily_loss_pct": (daily_pnl / balance) * 100.0,
        "weekly_loss_pct": (weekly_pnl / balance) * 100.0,
    }
