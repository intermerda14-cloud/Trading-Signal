from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from app.config import Settings
from app.db import get_conn
from app.services.telegram_bot import process_incoming_commands
from app.services.strategy_service import v1_snapshot
from app.services.risk_manager import assess_signal
from app.services.risk_state import daily_loss_pct, weekly_loss_pct, open_positions_count
from app.services.session_filter import in_low_liquidity_window, spread_tier_blocked
from app.services.kill_switch import get_state as ks_get
from app.services.mt5_connector import MT5Connector
from app.services.journal_service import record_signal
from app.services.telegram_bot import send_signal_alert

log = logging.getLogger(__name__)

_last_signal_key: str | None = None


def _signal_key(snap: dict[str, Any]) -> str | None:
    sc = snap.get("scenario") or {}
    sig = snap.get("signal")
    a = sc.get("plan_a") or {}
    if not sig:
        return None
    return "|".join([
        str(sc.get("trigger_waktu") or ""),
        str(sig.get("arah") or ""),
        str(a.get("entry") or ""),
        str(a.get("sl") or ""),
        str(a.get("tp1") or ""),
    ])


def shadow_tick(settings: Settings) -> dict[str, Any]:
    """One shadow evaluation. No execution."""
    global _last_signal_key
    if ks_get().active:
        return {"ok": True, "skipped": "kill_switch"}
    snap = v1_snapshot(settings)
    sc = snap.get("scenario") or {}
    sig = snap.get("signal")
    a = sc.get("plan_a") or {}
    if not sig:
        return {"ok": True, "signal": None, "status": sc.get("signal_status")}

    key = _signal_key(snap)
    if key and key == _last_signal_key:
        return {"ok": True, "signal": True, "deduped": True, "key": key}

    blocked, block_reason = in_low_liquidity_window()
    spread_ok = not spread_tier_blocked(a.get("spread_tier"))
    signal = {"entry": a.get("entry"), "sl": a.get("sl"), "tp1": a.get("tp1"), "direction": sig.get("arah")}
    # balance best-effort from MT5; fallback 0
    balance = 0.0
    contract_size, lot_step, min_lot, tick_value = 100.0, 0.01, 0.01, None
    try:
        c = MT5Connector(settings.mt5)
        acc = c.account_info()
        balance = float(acc.get("balance") or 0)
        si = c.symbol_info_safe(settings.mt5.symbol)
        if si:
            contract_size = float(si.get("trade_contract_size") or contract_size)
            lot_step = float(si.get("volume_step") or lot_step)
            min_lot = float(si.get("volume_min") or min_lot)
            tick_value = si.get("trade_tick_value")
    except Exception:
        pass
    if balance <= 0:
        balance = 3000.0  # fallback for risk math only; recorded

    daily = daily_loss_pct(balance)
    weekly = weekly_loss_pct(balance)
    open_pos = open_positions_count()
    d = assess_signal(signal, settings, balance=balance, open_positions=open_pos, daily_loss_pct=daily, weekly_loss_pct=weekly, spread_ok=spread_ok, kill_switch_active=False, session_blocked_reason=block_reason if blocked else "", contract_size=contract_size, lot_step=lot_step, min_lot=min_lot, tick_value=tick_value)

    out = {"allowed": d.allowed, "reason": d.reason, "lot": d.lot, "effective_risk_pct": d.effective_risk_pct, "signal": signal, "daily_loss_pct": daily, "weekly_loss_pct": weekly, "open_positions": open_pos}
    record_signal(
        ts_utc=str(sc.get("trigger_waktu")),
        symbol=settings.mt5.symbol, strategy="v1_plan_a",
        direction="BUY_LIMIT" if sig.get("arah") == "LONG" else "SELL_LIMIT",
        entry=float(a.get("entry") or 0), sl=float(a.get("sl") or 0), tp1=float(a.get("tp1") or 0),
        rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"),
        reason={"signal_status": sc.get("signal_status"), "risk": out, "source": "scheduler_shadow"},
        status="shadow_auto",
        mode=settings.app.mode,
    )
    if d.allowed:
        send_signal_alert(sig, sc)
    _last_signal_key = key
    return {"ok": True, "signal": True, "recorded": True, "allowed": d.allowed, "key": key}


async def shadow_loop(settings: Settings, stop: asyncio.Event) -> None:
    """Poll Telegram commands; run shadow eval on M15-ish cadence."""
    cmd_interval = 8
    shadow_interval = 60
    last_shadow = 0.0
    while not stop.is_set():
        now = asyncio.get_running_loop().time()
        try:
            process_incoming_commands(settings)
        except Exception as e:
            log.warning("scheduler telegram poll error: %s: %s", type(e).__name__, e)
        if now - last_shadow >= shadow_interval:
            last_shadow = now
            try:
                r = await asyncio.to_thread(shadow_tick, settings)
                if r.get("recorded"):
                    log.info("shadow tick recorded allowed=%s key=%s", r.get("allowed"), r.get("key"))
            except Exception as e:
                log.warning("shadow tick error: %s: %s", type(e).__name__, e)
        try:
            await asyncio.wait_for(stop.wait(), timeout=cmd_interval)
        except asyncio.TimeoutError:
            pass


async def start_scheduler(settings: Settings, stop: asyncio.Event) -> asyncio.Task:
    return asyncio.create_task(shadow_loop(settings, stop), name="shadow_loop")