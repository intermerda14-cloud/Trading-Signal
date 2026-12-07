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
from app.services.telegram_bot import send_signal_alert, send_news_plan_alert, send_risk_block_alert

log = logging.getLogger(__name__)

_last_signal_key: str | None = None
_last_news_alert_key: str | None = None
_last_risk_alert_key: str | None = None
_last_recap_day: str | None = None


def _alert_seen(key: str) -> bool:
    try:
        conn = get_conn()
        row = conn.execute('SELECT 1 FROM alert_state WHERE key=?', (key,)).fetchone()
        conn.close()
        return bool(row)
    except Exception:
        return False


def _alert_mark(key: str, value: str = '1') -> None:
    try:
        conn = get_conn()
        conn.execute('INSERT OR REPLACE INTO alert_state(key,value,updated_at_utc) VALUES (?,?,?)', (key, value, datetime.now(timezone.utc).isoformat().replace('+00:00','Z')))
        conn.commit(); conn.close()
    except Exception:
        pass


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

    # News lane mutex (rule): PRE_NEWS aktif <=180 menit sebelum event HIGH XAUUSD,
    # AFTER_NEWS aktif setelah rilis sampai selesai window; DAILY diblokir selama itu.
    lane = None
    try:
        from app.feature_flags import registry as _reg
        if _reg.get("news_calendar").enabled:
            from app.services.news_service import news_lane_state, pre_news_decision
            lane = news_lane_state()
            if lane.get("daily_blocked"):
                # lane aktif: daily diblokir. Jika flag news-lane trade ON, catat rencana (shadow only).
                dec = pre_news_decision()
                plan_status = None
                if _reg.get("pre_news_trade").enabled and dec.get("decision") == "PRE_NEWS_PLAN_READY":
                    plan_status = "news_preplan"
                elif _reg.get("after_news_trade").enabled and dec.get("decision") in {"AFTER_NEWS_BUY_READY","AFTER_NEWS_SELL_READY"}:
                    plan_status = "news_afterplan"
                news_key = f"news|{dec.get('decision')}|{(dec.get('event') or {}).get('time_utc')}|{dec.get('planned_direction')}"
                if plan_status and news_key != _last_signal_key:
                    try:
                        record_signal(
                            ts_utc=str((dec.get('event') or {}).get('time_utc') or datetime.now(timezone.utc).isoformat()),
                            symbol=settings.mt5.symbol, strategy=("news_pre" if plan_status=="news_preplan" else "news_after"),
                            direction=str(dec.get("planned_direction") or "NONE"),
                            entry=None, sl=None, tp1=None, rr_net=None, spread_tier=None,
                            reason={"decision": dec.get("decision"), "lane": lane, "event": dec.get("event"), "pre_release_lean": dec.get("pre_release_lean"), "fundamental_bias": dec.get("fundamental_bias"), "gate_reasons": dec.get("gate_reasons"), "source": "scheduler_news_lane"},
                            status=plan_status,
                            mode=settings.app.mode,
                        )
                        _last_signal_key = news_key
                    except Exception:
                        pass
                # alert plan (dedup) - info only
                if plan_status:
                    global _last_news_alert_key
                    if news_key != _last_news_alert_key and not _alert_seen(news_key):
                        try:
                            send_news_plan_alert(dec, settings=settings)
                            _last_news_alert_key = news_key
                            _alert_mark(news_key, dec.get('decision') or 'news')
                        except Exception:
                            pass
                return {"ok": True, "signal": None, "blocked_by_news_lane": True, "lane": lane, "news_decision": dec.get("decision"), "news_plan_recorded": bool(plan_status)}
    except Exception:
        lane = None

    snap = v1_snapshot(settings)
    sc = snap.get("scenario") or {}
    sig = snap.get("signal")
    a = sc.get("plan_a") or {}
    if not sig:
        return {"ok": True, "signal": None, "status": sc.get("signal_status"), "lane": lane}

    key = _signal_key(snap)
    if key and key == _last_signal_key:
        return {"ok": True, "signal": True, "deduped": True, "key": key}

    blocked, block_reason = in_low_liquidity_window()
    spread_ok = not spread_tier_blocked(a.get("spread_tier"))
    signal = {"entry": a.get("entry"), "sl": a.get("sl"), "tp1": a.get("tp1"), "direction": sig.get("arah")}
    # balance from MT5 account_info only (no fallback)
    balance = 0.0
    contract_size, lot_step, min_lot, tick_value = 100.0, 0.01, 0.01, None
    try:
        c = MT5Connector(settings.mt5)
        acc = c.account_safe() or {}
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
        try:
            record_signal(
                ts_utc=snap.get("generated_at_utc") or datetime.now(timezone.utc).isoformat(),
                symbol=settings.mt5.symbol, strategy="v1_plan_a",
                direction=str(sig.get("direction")), entry=float(sig.get("entry") or 0), sl=float(sig.get("sl") or 0), tp1=float(sig.get("tp1") or 0),
                rr_net=(float(rr_net) if rr_net is not None else None), spread_tier=a.get("spread_tier"),
                reason={"signal_status": sc.get("signal_status"), "decision": "reject", "reject_reason": "saldo tidak tersedia (MT5 account_info)", "source": "scheduler_shadow"},
                status="shadow_rejected", mode=settings.app.mode,
            )
        except Exception:
            pass
        return {"ok": True, "signal": sig, "status": "shadow_rejected", "reason": "saldo tidak tersedia"}

    news_warning = None
    news_event = None
    try:
        from app.feature_flags import registry as _reg
        if _reg.get("news_calendar").enabled:
            from app.services.news_service import active_xauusd_news_warning
            ev = active_xauusd_news_warning()
            if ev:
                news_warning = ev.get("warning") or "high impact USD news window"
                news_event = {k: ev.get(k) for k in ("title","currency","impact","time_utc","minutes_until","xauusd_tag","forecast","previous","actual","source")}
    except Exception:
        news_warning = None

    daily = daily_loss_pct(balance)
    weekly = weekly_loss_pct(balance)
    open_pos = open_positions_count()
    d = assess_signal(signal, settings, balance=balance, open_positions=open_pos, daily_loss_pct=daily, weekly_loss_pct=weekly, spread_ok=spread_ok, kill_switch_active=False, session_blocked_reason=block_reason if blocked else "", contract_size=contract_size, lot_step=lot_step, min_lot=min_lot, tick_value=tick_value)
    if news_warning and d.allowed:
        d.allowed = False
        d.reason = f"blocked: {news_warning}"

    out = {"allowed": d.allowed, "reason": d.reason, "lot": d.lot, "effective_risk_pct": d.effective_risk_pct, "signal": signal, "daily_loss_pct": daily, "weekly_loss_pct": weekly, "open_positions": open_pos, "news_warning": news_warning, "news_event": news_event}
    # alert risk/news block (dedup, info only)
    if not d.allowed:
        global _last_risk_alert_key
        rk = f"risk|{d.reason}|{signal.get('direction')}|{signal.get('entry')}"
        if rk != _last_risk_alert_key and not _alert_seen(rk):
            try:
                send_risk_block_alert(str(d.reason), settings=settings, context={"symbol": settings.mt5.symbol, "profile": settings.profile, "mode": settings.app.mode, "lane": (lane or {}).get('lane') if isinstance(lane, dict) else lane, "decision": "BLOCKED"})
                _last_risk_alert_key = rk
                _alert_mark(rk, str(d.reason))
            except Exception:
                pass
    llm_note = None
    try:
        from app.feature_flags import registry as _reg
        if _reg.get('llm_layer').enabled:
            from app.services.llm_service import explain_for_telegram
            llm_note = explain_for_telegram(settings, purpose='signal_note', question='Nilai kualitas sinyal ini. Fokus risiko dan konfirmasi yang ditunggu. Jangan ubah angka.', extra={'signal': sig, 'scenario': sc, 'risk': out})
    except Exception:
        llm_note = None
    reason = {"signal_status": sc.get("signal_status"), "risk": out, "source": "scheduler_shadow", "llm_note": llm_note}
    try:
        bars = (sc.get("m15") or [])[-120:]
        if bars:
            reason["_bars_snapshot"] = bars
    except Exception:
        pass
    record_signal(
        ts_utc=str(sc.get("trigger_waktu")),
        symbol=settings.mt5.symbol, strategy="v1_plan_a",
        direction="BUY_LIMIT" if sig.get("arah") == "LONG" else "SELL_LIMIT",
        entry=float(a.get("entry") or 0), sl=float(a.get("sl") or 0), tp1=float(a.get("tp1") or 0),
        rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"),
        reason=reason,
        status="shadow_auto",
        mode=settings.app.mode,
    )
    if d.allowed:
        send_signal_alert(sig, sc, settings=settings, risk=out)
    _last_signal_key = key
    return {"ok": True, "signal": True, "recorded": True, "allowed": d.allowed, "key": key}


def _maybe_send_daily_recap(settings: Settings) -> None:
    global _last_recap_day
    now = datetime.now(timezone.utc)
    day = now.strftime('%Y-%m-%d')
    if now.hour < 22 or _last_recap_day == day:
        return
    try:
        from app.services.journal_service import list_trades
        from app.services.telegram_bot import get_bot
        trades = list_trades(10000)
        today = [t for t in trades if str(t.get('closed_at_utc') or t.get('opened_at_utc') or '').startswith(day)]
        wins = [t for t in today if (t.get('r_multiple') or 0) > 0 or (t.get('pnl') or 0) > 0]
        losses = [t for t in today if (t.get('r_multiple') or 0) < 0 or (t.get('pnl') or 0) < 0]
        net_r = sum(float(t.get('r_multiple') or 0) for t in today)
        pnl = sum(float(t.get('pnl') or 0) for t in today)
        msg = (f"RECAP HARIAN ({day} UTC)\nTrade: {len(today)} | W/L: {len(wins)}/{len(losses)}\nNet R: {net_r:.2f} | PnL: {pnl:.2f}\nMode: {settings.app.mode} | Profile: {settings.profile}\nInfo saja. Bukan ajakan eksekusi.")
        bot = get_bot()
        if bot.enabled:
            bot.send_message(msg, parse_mode=None)
        _last_recap_day = day
        # daily retention (stale/temp only)
        try:
            from app.services.maintenance_service import cleanup_stale_data
            cleanup_stale_data(snapshot_days=14, alert_days=30, log_days=14)
        except Exception:
            pass
    except Exception:
        pass


_last_bar_seen: dict[str, int] = {}
_LAST_BAR_PREFIX = "last_closed_bar"


def _last_bar_state_key(settings: Settings, tf: str) -> str:
    return f"{_LAST_BAR_PREFIX}|{getattr(settings,'profile','-')}|{getattr(settings.mt5,'symbol','-')}|{tf}"


def _load_last_bar(settings: Settings, tf: str) -> int | None:
    if tf in _last_bar_seen:
        return _last_bar_seen.get(tf)
    try:
        conn = get_conn()
        row = conn.execute('SELECT value FROM app_state WHERE key=?', (_last_bar_state_key(settings, tf),)).fetchone()
        conn.close()
        if row and row['value'] is not None and str(row['value']).strip() != '':
            _last_bar_seen[tf] = int(row['value'])
            return _last_bar_seen[tf]
    except Exception:
        pass
    return _last_bar_seen.get(tf)


def _store_last_bar(settings: Settings, tf: str, value: int) -> None:
    _last_bar_seen[tf] = int(value)
    try:
        conn = get_conn()
        conn.execute(
            """INSERT INTO app_state(key,value,updated_at_utc) VALUES(?,?,?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at_utc=excluded.updated_at_utc""",
            (_last_bar_state_key(settings, tf), str(int(value)), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit(); conn.close()
    except Exception:
        pass


def _new_closed_bar_keys(settings: Settings) -> list[str]:
    """Return keys for newly closed M5/M15 bars (closed only)."""
    c = MT5Connector(settings.mt5)
    keys: list[str] = []
    for tf in ("M5", "M15"):
        try:
            bars = c.fetch_bars(settings.mt5.symbol, tf, 3, include_forming=False)
            if not bars:
                continue
            last = int(bars[-1].get("time") or 0)
            prev = _load_last_bar(settings, tf)
            if prev is None:
                _store_last_bar(settings, tf, last)  # initialize, don't backfill
                continue
            if last > prev:
                _store_last_bar(settings, tf, last)
                keys.append(f"{tf}:{last}")
        except Exception:
            continue
    return keys


def auto_exec_tick(settings: Settings, bar_key: str) -> dict[str, Any]:
    """Auto demo-exec on newly closed bar. Internal call. Records all decisions."""
    from app.feature_flags import registry
    if not registry.get("auto_execution").enabled:
        return {"ok": True, "skipped": "auto_execution_off"}
    if settings.app.mode != "demo-exec":
        return {"ok": True, "skipped": "mode_not_demo_exec"}
    if ks_get().active:
        try:
            record_signal(ts_utc=datetime.now(timezone.utc).isoformat(), symbol=settings.mt5.symbol, strategy="v1_plan_a",
                          direction="-", entry=0, sl=0, tp1=0, rr_net=None, spread_tier=None,
                          reason={"decision": "reject", "reject_reason": "kill_switch", "source": "scheduler_auto", "bar_key": bar_key},
                          status="rejected_kill_switch", mode=settings.app.mode)
        except Exception:
            pass
        return {"ok": True, "skipped": "kill_switch"}

    # dedupe by bar_key
    dedupe_key = f"autoexec|{settings.profile}|{settings.mt5.symbol}|{bar_key}"
    if _alert_seen(dedupe_key):
        return {"ok": True, "skipped": "deduped", "key": dedupe_key}

    from app.services.execution_service import evaluate_and_maybe_execute
    r = evaluate_and_maybe_execute(settings=settings, source=f"scheduler_auto:{bar_key}", dry_run=False, confirm=True, magic=260406, auto=True)
    _alert_mark(dedupe_key, "1")
    return {**r, "bar_key": bar_key}


def _current_settings(settings_or_state) -> Settings:
    # accepts Settings (legacy) or app.state
    if isinstance(settings_or_state, Settings):
        return settings_or_state
    return getattr(settings_or_state, "settings")


async def shadow_loop(settings_or_state, stop: asyncio.Event) -> None:
    """Poll Telegram commands; shadow eval; auto-exec on closed M5/M15 bars."""
    cmd_interval = 8
    shadow_interval = 60
    auto_interval = 20
    last_shadow = 0.0
    last_auto = 0.0
    last_health = 0.0
    health_interval = 60
    while not stop.is_set():
        settings = _current_settings(settings_or_state)
        now = asyncio.get_running_loop().time()
        try:
            process_incoming_commands(settings)
        except Exception as e:
            log.warning("scheduler telegram poll error: %s: %s", type(e).__name__, e)

        if now - last_health >= health_interval:
            last_health = now
            try:
                from app.services.health_monitor import maybe_alert_health
                await asyncio.to_thread(maybe_alert_health, settings)
            except Exception as e:
                log.warning("health monitor error: %s: %s", type(e).__name__, e)

        # auto-exec on newly closed bars (demo-exec only, gated by flag+mode inside)
        if now - last_auto >= auto_interval:
            last_auto = now
            try:
                keys = await asyncio.to_thread(_new_closed_bar_keys, settings)
                for k in keys:
                    r = await asyncio.to_thread(auto_exec_tick, settings, k)
                    if r.get("executed"):
                        log.info("auto-exec executed profile=%s bar=%s", settings.profile, k)
                    elif r.get("skipped") not in (None, "auto_execution_off", "mode_not_demo_exec", "deduped"):
                        log.info("auto-exec decision profile=%s bar=%s reason=%s", settings.profile, k, r.get("reason") or r.get("skipped"))
            except Exception as e:
                log.warning("auto-exec tick error: %s: %s", type(e).__name__, e)

        # Phase 5 safety: auto shadow tick only in shadow mode.
        if settings.app.mode == "shadow" and now - last_shadow >= shadow_interval:
            last_shadow = now
            try:
                r = await asyncio.to_thread(shadow_tick, settings)
                if r.get("recorded"):
                    log.info("shadow tick recorded profile=%s allowed=%s key=%s", settings.profile, r.get("allowed"), r.get("key"))
            except Exception as e:
                log.warning("shadow tick error: %s: %s", type(e).__name__, e)
        try:
            await asyncio.to_thread(_maybe_send_daily_recap, settings)
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop.wait(), timeout=cmd_interval)
        except asyncio.TimeoutError:
            pass


async def start_scheduler(settings: Settings, stop: asyncio.Event) -> asyncio.Task:
    return asyncio.create_task(shadow_loop(settings, stop), name="shadow_loop")