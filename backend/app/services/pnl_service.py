from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import get_conn


def _parse_ts(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        # allow epoch seconds
        if v.isdigit():
            return datetime.fromtimestamp(int(v), tz=timezone.utc)
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def realized_loss_pct(*, balance: float, now: datetime | None = None) -> dict[str, float]:
    """Compute realized P/L pct over day/week from journal_trades.pnl (USD). Shadow/manual included.
    Returns negative pct when loss. If balance<=0, returns 0.
    """
    if balance <= 0:
        return {"daily_loss_pct": 0.0, "weekly_loss_pct": 0.0, "daily_pnl": 0.0, "weekly_pnl": 0.0}
    now = now or datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = day_start - timedelta(days=day_start.weekday())  # Mon 00:00 UTC
    conn = get_conn()
    rows = conn.execute("SELECT pnl, closed_at_utc, opened_at_utc FROM journal_trades WHERE pnl IS NOT NULL").fetchall()
    conn.close()
    daily = 0.0
    weekly = 0.0
    for r in rows:
        ts = _parse_ts(r["closed_at_utc"]) or _parse_ts(r["opened_at_utc"])
        if ts is None:
            continue
        pnl = float(r["pnl"] or 0.0)
        if ts >= week_start:
            weekly += pnl
        if ts >= day_start:
            daily += pnl
    return {
        "daily_loss_pct": round(daily / balance * 100.0, 4),
        "weekly_loss_pct": round(weekly / balance * 100.0, 4),
        "daily_pnl": round(daily, 4),
        "weekly_pnl": round(weekly, 4),
    }
