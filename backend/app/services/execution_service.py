from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.services.mt5_connector import MT5Connector
from app.services.risk_manager import assess_signal
from app.services.risk_state import daily_loss_pct, weekly_loss_pct, open_positions_count
from app.services.session_filter import in_low_liquidity_window, spread_tier_blocked
from app.services.kill_switch import get_state as ks_get
from app.services.journal_service import record_signal
from app.services.strategy_service import v1_snapshot
from app.services.capture_service import capture_reason
from app.services.telegram_bot import send_signal_alert, get_bot


def _balance_from_mt5(settings) -> float:
    acc = MT5Connector(settings.mt5).account_safe() or {}
    bal = float(acc.get("balance") or 0)
    return bal if bal > 0 else 0.0


def evaluate_and_maybe_execute(*, settings, source: str, dry_run: bool = False, confirm: bool = False, magic: int = 260406, auto: bool = False) -> dict[str, Any]:
    """Shared execution path used by API and scheduler. No HTTP. Records ALL decisions."""
    out: dict[str, Any] = {"ok": True, "source": source, "executed": False, "dry_run": bool(dry_run)}

    balance = _balance_from_mt5(settings)
    if balance <= 0:
        reason = {"decision": "reject", "reject_reason": "saldo tidak tersedia (MT5 account_info)", "source": source}
        try:
            record_signal(ts_utc=datetime.now(timezone.utc).isoformat(), symbol=settings.mt5.symbol, strategy="v1_plan_a",
                          direction="-", entry=0, sl=0, tp1=0, rr_net=None, spread_tier=None, reason=reason, status="rejected_no_balance", mode=settings.app.mode)
        except Exception:
            pass
        return {**out, "ok": False, "executed": False, "reason": "saldo tidak tersedia (MT5 account_info)", "signal": None}

    snap = v1_snapshot(settings)
    sc = snap.get("scenario") or {}
    sig = snap.get("signal")
    a = sc.get("plan_a") or {}

    daily = daily_loss_pct(balance)
    weekly = weekly_loss_pct(balance)
    open_pos = open_positions_count()
    blocked, block_reason = in_low_liquidity_window()
    spread_ok = not spread_tier_blocked(a.get("spread_tier"))

    # news warning
    news_warning = None
    try:
        from app.feature_flags import registry
        if registry.get("news_calendar").enabled:
            from app.services.news_service import active_xauusd_news_warning
            ev = active_xauusd_news_warning()
            if ev:
                news_warning = ev.get("warning") or "high impact USD news window"
    except Exception:
        news_warning = None

    signal = {"entry": a.get("entry"), "sl": a.get("sl"), "tp1": a.get("tp1"), "direction": (sig or {}).get("arah")} if sig else None

    if not sig:
        reason = {"signal_status": sc.get("signal_status"), "decision": "reject", "reject_reason": "no valid signal", "source": source, "trigger_waktu": sc.get("trigger_waktu")}
        try:
            record_signal(ts_utc=datetime.now(timezone.utc).isoformat(), symbol=settings.mt5.symbol, strategy="v1_plan_a",
                          direction="-", entry=float(a.get("entry") or 0), sl=float(a.get("sl") or 0), tp1=float(a.get("tp1") or 0),
                          rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"), reason=reason, status="rejected_no_signal", mode=settings.app.mode)
        except Exception:
            pass
        return {**out, "executed": False, "reason": "no valid signal", "signal": None}

    contract_size, lot_step, min_lot, tick_value = 100.0, 0.01, 0.01, None
    try:
        si = MT5Connector(settings.mt5).symbol_info_safe(settings.mt5.symbol)
        if si:
            contract_size = float(si.get("trade_contract_size") or contract_size)
            lot_step = float(si.get("volume_step") or lot_step)
            min_lot = float(si.get("volume_min") or min_lot)
            tick_value = si.get("trade_tick_value")
    except Exception:
        pass

    d = assess_signal(signal, settings, balance=balance, open_positions=open_pos, daily_loss_pct=daily, weekly_loss_pct=weekly,
                      spread_ok=spread_ok, kill_switch_active=ks_get().active, session_blocked_reason=block_reason if blocked else "",
                      contract_size=contract_size, lot_step=lot_step, min_lot=min_lot, tick_value=tick_value)
    if news_warning and d.allowed:
        d.allowed = False
        d.reason = f"blocked: {news_warning}"

    risk = {"allowed": d.allowed, "reason": d.reason, "lot": d.lot, "effective_risk_pct": d.effective_risk_pct, "details": d.details,
            "signal": signal, "spread_tier": a.get("spread_tier"), "balance": balance, "balance_source": "mt5_account_info"}

    if not d.allowed:
        reason = {"risk": risk, "decision": "reject", "reject_reason": d.reason, "source": source}
        try:
            record_signal(ts_utc=datetime.now(timezone.utc).isoformat(), symbol=settings.mt5.symbol, strategy="v1_plan_a",
                          direction=str(sig.get("arah")), entry=float(sig.get("entry") or 0), sl=float(sig.get("sl") or 0), tp1=float(sig.get("tp1") or 0),
                          rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"), reason=reason, status="rejected_risk", mode=settings.app.mode)
        except Exception:
            pass
        return {**out, "executed": False, "reason": d.reason, "risk": risk, "signal": sig}

    lot = float(d.lot or 0)
    if lot <= 0:
        reason = {"risk": risk, "decision": "reject", "reject_reason": "lot invalid", "source": source}
        try:
            record_signal(ts_utc=datetime.now(timezone.utc).isoformat(), symbol=settings.mt5.symbol, strategy="v1_plan_a",
                          direction=str(sig.get("arah")), entry=float(sig.get("entry") or 0), sl=float(sig.get("sl") or 0), tp1=float(sig.get("tp1") or 0),
                          rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"), reason=reason, status="rejected_lot", mode=settings.app.mode)
        except Exception:
            pass
        return {**out, "executed": False, "reason": "lot invalid", "risk": risk, "signal": sig}

    # duplicate guard
    c = MT5Connector(settings.mt5)
    try:
        existing = c.orders_safe(settings.mt5.symbol)
    except Exception:
        existing = []
    for o in existing:
        same = (
            abs(float(o.get("price_open") or 0) - float(sig.get("entry") or 0)) < 0.05
            and abs(float(o.get("sl") or 0) - float(sig.get("sl") or 0)) < 0.05
            and abs(float(o.get("tp") or 0) - float(sig.get("tp1") or 0)) < 0.05
        )
        if same:
            reason = {"risk": risk, "decision": "reject", "reject_reason": "duplicate pending order terdeteksi", "existing": o, "source": source}
            try:
                record_signal(ts_utc=datetime.now(timezone.utc).isoformat(), symbol=settings.mt5.symbol, strategy="v1_plan_a",
                              direction=str(sig.get("arah")), entry=float(sig.get("entry") or 0), sl=float(sig.get("sl") or 0), tp1=float(sig.get("tp1") or 0),
                              rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"), reason=reason, status="rejected_duplicate", mode=settings.app.mode)
            except Exception:
                pass
            return {**out, "executed": False, "reason": "duplicate pending order terdeteksi", "risk": risk, "signal": sig}

    if not confirm and not dry_run:
        return {**out, "ok": False, "executed": False, "reason": "confirm_required", "risk": risk, "signal": sig}

    comment = f"st:v1:{settings.profile}"[:31]
    res = c.place_limit_order(symbol=settings.mt5.symbol, direction=str(sig.get("direction")), lot=lot,
                              entry=float(sig.get("entry")), sl=float(sig.get("sl")), tp=float(sig.get("tp1")),
                              deviation=30, magic=magic, comment=comment, dry_run=bool(dry_run))

    status = "demo_dry_run" if (dry_run or res.get("dry_run")) else ("demo_order_sent" if res.get("ok") else "demo_order_failed")
    bars = None
    try:
        bars = c.fetch_bars(settings.mt5.symbol, "M15", 120)
    except Exception:
        bars = None
    reason = {"risk": risk, "execution": res, "source": source, "dry_run": bool(dry_run)}
    arts = None
    try:
        reason2 = dict(reason)
        arts = capture_reason("execution", {"ts_utc": datetime.now(timezone.utc).isoformat(), "symbol": settings.mt5.symbol, "strategy": "v1_plan_a",
                             "direction": sig.get("arah"), "entry": sig.get("entry"), "sl": sig.get("sl"), "tp1": sig.get("tp1"), "rr_net": a.get("rr_net"),
                             "spread_tier": a.get("spread_tier"), "status": status, "mode": settings.app.mode, "reason": reason2}, bars=bars)
        reason["reason_snapshot"] = (arts or {}).get("json")
        reason["reason_card_png"] = (arts or {}).get("png")
    except Exception:
        pass

    try:
        record_signal(ts_utc=datetime.now(timezone.utc).isoformat(), symbol=settings.mt5.symbol, strategy="v1_plan_a",
                      direction=str(sig.get("arah")), entry=float(sig.get("entry") or 0), sl=float(sig.get("sl") or 0), tp1=float(sig.get("tp1") or 0),
                      rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"), reason=reason, status=status, mode=settings.app.mode)
    except Exception:
        pass

    taken = bool(res.get("ok")) and not bool(dry_run) and not bool(res.get("dry_run"))
    if taken:
        try:
            send_signal_alert(sig, sc, settings=settings, risk=risk)
        except Exception:
            pass
        # screenshot to telegram
        try:
            png = (arts or {}).get("png")
            bot = get_bot()
            if png and bot.enabled:
                bot.send_photo(png, caption=f"DEMO EXEC {settings.mt5.symbol} {sig.get('arah')} entry={sig.get('entry')} sl={sig.get('sl')} tp1={sig.get('tp1')}")
        except Exception:
            pass

    return {**out, "executed": taken, "order": res, "risk": risk, "signal": sig, "status": status}
