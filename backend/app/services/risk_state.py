from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.db import get_conn


def daily_loss_pct(balance: float, tz_offset_hours: int = 0) -> float:
    """Return % loss today (00:00 user timezone). Negative = loss."""
    if balance <= 0:
        return 0.0
    now = datetime.now(timezone.utc) + timedelta(hours=tz_offset_hours)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=tz_offset_hours)
    conn = get_conn()
    rows = conn.execute(
        "SELECT SUM(pnl) FROM journal_trades WHERE closed_at_utc >= ? AND pnl IS NOT NULL",
        (today_start.isoformat(),),
    ).fetchone()
    conn.close()
    pnl = float(rows[0] or 0) if rows and rows[0] is not None else 0.0
    return round((pnl / balance) * 100, 3)


def weekly_loss_pct(balance: float, tz_offset_hours: int = 0) -> float:
    """Return % loss this week (Mon 00:00 user timezone). Negative = loss."""
    if balance <= 0:
        return 0.0
    now = datetime.now(timezone.utc) + timedelta(hours=tz_offset_hours)
    weekday = now.weekday()  # Mon=0
    week_start = (now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=weekday)) - timedelta(hours=tz_offset_hours)
    conn = get_conn()
    rows = conn.execute(
        "SELECT SUM(pnl) FROM journal_trades WHERE closed_at_utc >= ? AND pnl IS NOT NULL",
        (week_start.isoformat(),),
    ).fetchone()
    conn.close()
    pnl = float(rows[0] or 0) if rows and rows[0] is not None else 0.0
    return round((pnl / balance) * 100, 3)


def open_positions_count() -> int:
    """Count posisi terbuka (tidak ada closed_at_utc atau pnl NULL dan opened_at_utc ada)."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT COUNT(*) FROM journal_trades WHERE closed_at_utc IS NULL AND opened_at_utc IS NOT NULL"
    ).fetchone()
    conn.close()
    return int(rows[0] or 0) if rows else 0
