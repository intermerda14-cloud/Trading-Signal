from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from app.db import get_conn
from app.services.mt5_connector import MT5Connector
from app.services.telegram_bot import get_bot

_last_state: dict[str, Any] = {"ok": None, "reason": None, "last_alert_ts": 0.0}


def _log_event(component: str, level: str, message: str) -> None:
    try:
        conn = get_conn()
        conn.execute(
            "INSERT INTO health_events(ts_utc,component,level,message) VALUES(?,?,?,?)",
            (datetime.now(timezone.utc).isoformat().replace('+00:00','Z'), component, level, message[:500]),
        )
        conn.commit(); conn.close()
    except Exception:
        pass


def check_health(settings, *, stale_seconds: int = 180) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": True, "reason": "ok", "mt5_connected": False, "data_age_sec": None}
    try:
        c = MT5Connector(settings.mt5)
        out["mt5_connected"] = bool(c.ping())
        if not out["mt5_connected"]:
            out["ok"] = False
            out["reason"] = "mt5_disconnected"
            return out
        bars = c.fetch_bars(settings.mt5.symbol, "M1", 2, include_forming=False)
        if bars:
            last = int(bars[-1].get("time") or 0)
            age = int(time.time()) - last if last else None
            out["data_age_sec"] = age
            if age is not None and age > stale_seconds:
                out["ok"] = False
                out["reason"] = f"data_stale_{age}s"
    except Exception as e:
        out["ok"] = False
        out["reason"] = f"health_error:{type(e).__name__}"
    return out


def maybe_alert_health(settings, *, stale_seconds: int = 180, min_interval_sec: int = 300) -> dict[str, Any]:
    h = check_health(settings, stale_seconds=stale_seconds)
    now = time.time()
    reason = h.get("reason")
    became_bad = (not h.get("ok")) and (_last_state.get("ok") is not False or _last_state.get("reason") != reason)
    interval_ok = (now - float(_last_state.get("last_alert_ts") or 0)) >= min_interval_sec
    alerted = False
    if became_bad and interval_ok:
        _log_event("health", "WARN", str(reason))
        try:
            bot = get_bot()
            if bot.enabled:
                bot.send_message(f"HEALTH WARN: {reason} profile={getattr(settings,'profile','-')} symbol={getattr(settings.mt5,'symbol','-')}")
                alerted = True
        except Exception:
            pass
        _last_state["last_alert_ts"] = now
    _last_state["ok"] = bool(h.get("ok"))
    _last_state["reason"] = reason
    h["alerted"] = alerted
    return h
