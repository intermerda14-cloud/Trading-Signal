from __future__ import annotations

from datetime import datetime, timezone


def in_low_liquidity_window(ts_utc: datetime | None = None) -> tuple[bool, str]:
    """Conservative: block around daily rollover (21:55-22:10 UTC) and weekend.
    This is a safety filter only; not a proven edge filter (PRD: news filter not proven).
    """
    t = ts_utc or datetime.now(timezone.utc)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    wd = t.weekday()  # Mon=0 .. Sun=6
    hm = t.hour * 60 + t.minute
    # weekend: Fri 21:00 UTC onward, all Sat, Sun until 22:00 UTC
    if wd == 5:
        return True, "weekend (Saturday)"
    if wd == 4 and hm >= 21*60:
        return True, "weekend approaching (Fri after 21:00 UTC)"
    if wd == 6 and hm < 22*60:
        return True, "weekend (Sunday before 22:00 UTC)"
    # daily rollover window
    if 21*60+55 <= hm <= 22*60+10:
        return True, "daily rollover window (21:55-22:10 UTC)"
    return False, "ok"


def session_name(ts_utc: datetime | None = None) -> str:
    """Label sesi kasar (UTC) untuk tampilan. Bukan filter risiko."""
    t = ts_utc or datetime.now(timezone.utc)
    hm = t.hour * 60 + t.minute
    if 7 * 60 <= hm < 12 * 60:
        return "London"
    if 12 * 60 <= hm < 16 * 60:
        return "London/NY overlap"
    if 16 * 60 <= hm < 21 * 60:
        return "New York"
    return "Asia"


def spread_tier_blocked(spread_tier: str | None) -> bool:
    # engine marks TOLAK when spread/risk > 20%
    return (spread_tier or "").upper() == "TOLAK"
