from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.config import get_active_profile, list_profiles, load_settings, profile_db_path, set_active_profile
from app.db import get_conn
from app.feature_flags import registry
from app.schemas import FlagOut, FlagSetIn, HealthResponse
from app.services.mt5_connector import MT5Connector
from app.services.strategy_service import v1_snapshot, v1_backtest_recent
from app.services.risk_manager import assess_signal
from app.services.kill_switch import get_state as ks_get, activate as ks_on, deactivate as ks_off
from app.services.journal_service import record_signal, list_trades
from app.services.telegram_bot import send_signal_alert

log = logging.getLogger(__name__)
router = APIRouter()


def _settings(request: Request):
    return getattr(request.app.state, "settings", load_settings())


def _balance_from_mt5(s) -> float:
    """Balance only from MT5 account_info. No fallback."""
    acc = MT5Connector(s.mt5).account_safe() or {}
    bal = float(acc.get("balance") or 0)
    return bal if bal > 0 else 0.0


def _require_balance(s) -> float:
    bal = _balance_from_mt5(s)
    if bal <= 0:
        raise HTTPException(status_code=400, detail="saldo tidak tersedia (MT5 account_info)")
    return bal


@router.get("/health", response_model=HealthResponse)
def health(request: Request):
    s = _settings(request)
    mt5_connected = None
    if registry.get("mt5_connector").enabled:
        c = MT5Connector(s.mt5)
        try:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                mt5_connected = ex.submit(c.ping).result(timeout=8)
        except Exception:
            mt5_connected = False
    return HealthResponse(status="ok", version="0.1.0", mt5_connected=mt5_connected, mode=s.app.mode)


@router.get("/auth/token")
def auth_token(request: Request):
    # local-only helper so UI can send X-API-Key for non-GET; key file is gitignored
    return {"api_key": getattr(request.app.state, "api_key", "")}


@router.get("/config")
def get_config(request: Request) -> dict[str, Any]:
    # NEVER return password/login secrets in clear form
    s = _settings(request)
    out = s.redacted()
    out["active_profile"] = get_active_profile()
    out["profiles"] = list_profiles()
    out["db_path"] = str(profile_db_path())
    return out


@router.get("/profiles")
def get_profiles() -> dict[str, Any]:
    return {"active": get_active_profile(), "profiles": list_profiles(), "db_path": str(profile_db_path())}


@router.post("/profiles/activate")
def activate_profile(body: dict[str, Any], request: Request) -> dict[str, Any]:
    profile = str((body or {}).get("profile") or "")
    if profile not in {p["key"] for p in list_profiles()}:
        raise HTTPException(status_code=400, detail=f"profile tidak dikenal: {profile}")
    set_active_profile(profile)
    settings = load_settings(profile=profile)
    request.app.state.settings = settings
    conn = get_conn()
    from app.db import migrate
    migrate(conn)
    conn.close()
    return {"active": profile, "settings": settings.redacted(), "db_path": str(profile_db_path(profile)), "restart_required": False}


@router.get("/flags", response_model=list[FlagOut])
def list_flags():
    return registry.list()


@router.get("/flags/{key}", response_model=FlagOut)
def get_flag(key: str):
    try:
        return vars(registry.get(key))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"flag tidak ditemukan: {key}")


@router.patch("/flags/{key}", response_model=FlagOut)
def set_flag(key: str, body: FlagSetIn):
    try:
        return vars(registry.set(key, body.enabled))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"flag tidak ditemukan: {key}")
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/signals")
def list_signals(limit: int = 50):
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, ts_utc, symbol, strategy, direction, entry, sl, tp1, rr_net, spread_tier, reason_json, status, mode "
        "FROM signals ORDER BY id DESC LIMIT ?", (max(1, min(limit, 500)),)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/journal")
def list_journal(limit: int = 100):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM journal_trades ORDER BY id DESC LIMIT ?", (max(1, min(limit, 1000)),)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.post("/journal/trades")
def create_trade(body: dict[str, Any]):
    from app.services.journal_service import record_trade
    rid = record_trade(
        symbol=body.get("symbol","XAUUSD"),
        direction=body.get("direction"),
        entry=body.get("entry"), exit=body.get("exit"), sl=body.get("sl"), tp=body.get("tp"),
        lot=body.get("lot"), pnl=body.get("pnl"), r_multiple=body.get("r_multiple"),
        opened_at_utc=body.get("opened_at_utc"), closed_at_utc=body.get("closed_at_utc"),
        strategy=body.get("strategy","v1_plan_a"), label=body.get("label","shadow"),
        notes=body.get("notes",""), meta=body.get("meta") or {}, ticket=body.get("ticket"),
    )
    return {"id": rid}


@router.get("/journal/export/json")
def export_journal_json():
    from app.services.journal_service import export_json
    from pathlib import Path
    out = Path(__file__).resolve().parents[4] / "data" / "journal_export.json"
    return export_json(out)


@router.get("/journal/export/csv")
def export_journal_csv():
    from app.services.journal_service import export_trades_csv
    from pathlib import Path
    out = Path(__file__).resolve().parents[4] / "data" / "journal_trades.csv"
    return export_trades_csv(out)


@router.post("/journal/import/csv")
def import_journal_csv(path: str):
    from app.services.journal_service import import_trades_csv
    from pathlib import Path
    p = Path(path)
    # safety: only allow within repo data/ or explicit path that exists
    if not p.exists():
        raise HTTPException(status_code=404, detail="file tidak ditemukan")
    return import_trades_csv(p)


@router.get("/journal/stats")
def journal_stats():
    trades = list_trades(10000)
    closed = [t for t in trades if t.get("r_multiple") is not None or t.get("pnl") is not None]
    wins = [t for t in closed if (t.get("r_multiple") or 0) > 0 or (t.get("pnl") or 0) > 0]
    losses = [t for t in closed if (t.get("r_multiple") or 0) <= 0 and (t.get("pnl") or 0) <= 0]
    net_r = sum(float(t.get("r_multiple") or 0) for t in closed)
    gross_win = sum(float(t.get("r_multiple") or 0) for t in closed if (t.get("r_multiple") or 0) > 0)
    gross_loss = abs(sum(float(t.get("r_multiple") or 0) for t in closed if (t.get("r_multiple") or 0) < 0))
    pf = (gross_win / gross_loss) if gross_loss > 0 else None
    # simple equity curve / DD in R
    eq = 0.0; peak = 0.0; dd = 0.0
    for t in reversed(closed):  # oldest->newest
        eq += float(t.get("r_multiple") or 0)
        peak = max(peak, eq)
        dd = max(dd, peak - eq)

    # fill rate 30 hari: trade terisi / sinyal tercatat. Sinyal ts_utc bisa epoch atau ISO.
    cutoff30 = datetime.now(timezone.utc).timestamp() - 30 * 86400

    def _epoch(raw: Any) -> float | None:
        try:
            return float(raw)
        except (TypeError, ValueError):
            pass
        try:
            return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None

    conn = get_conn()
    sig_rows = conn.execute("SELECT ts_utc FROM signals").fetchall()
    conn.close()
    signals_30d = sum(1 for r in sig_rows if (_epoch(r["ts_utc"]) or 0) >= cutoff30)
    filled_30d = sum(1 for t in trades if (_epoch(t.get("opened_at_utc")) or 0) >= cutoff30 and t.get("entry") is not None)

    return {
        "trades_total": len(trades),
        "closed": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(100*len(wins)/len(closed),2) if closed else 0.0,
        "net_r": round(net_r,3),
        "profit_factor": round(pf,3) if pf is not None else None,
        "expectancy_r": round(net_r/len(closed),4) if closed else 0.0,
        "max_dd_r": round(dd,3),
        "signals_30d": signals_30d,
        "filled_30d": filled_30d,
        "fill_rate_30d": round(100 * filled_30d / signals_30d, 1) if signals_30d else None,
    }


@router.get("/mt5/account")
def mt5_account(request: Request):
    s = _settings(request)
    c = MT5Connector(s.mt5)
    info = c.account_safe()
    if info is None:
        raise HTTPException(status_code=503, detail="MT5 tidak terhubung / tidak tersedia")
    return info


@router.get("/mt5/symbols")
def mt5_symbols(request: Request, q: str = "XAU"):
    s = _settings(request)
    c = MT5Connector(s.mt5)
    try:
        return {"symbols": c.find_symbols(q)}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"MT5 error: {type(e).__name__}")


@router.get("/mt5/symbol")
def mt5_symbol(request: Request, name: str = ""):
    s = _settings(request)
    c = MT5Connector(s.mt5)
    try:
        info = c.symbol_info_safe(name or s.mt5.symbol)
        if not info:
            raise HTTPException(status_code=404, detail="symbol tidak ditemukan")
        return info
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"MT5 error: {type(e).__name__}")


@router.get("/mt5/bars")
def mt5_bars(request: Request, timeframe: str = "M5", n: int = 200):
    s = _settings(request)
    c = MT5Connector(s.mt5)
    try:
        bars = c.fetch_bars(timeframe=timeframe, n=n)
        return {"symbol": s.mt5.symbol, "timeframe": timeframe, "count": len(bars), "bars": bars}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"MT5 error: {type(e).__name__}")

@router.get("/market/liquidity")
def market_liquidity(request: Request, timeframe: str = "M15", n: int = 300):
    """Zona likuiditas otomatis (equal highs/lows) dari bar MT5. Baca-saja, overlay chart."""
    s = _settings(request)
    c = MT5Connector(s.mt5)
    try:
        bars = c.fetch_bars(timeframe=timeframe, n=max(120, min(int(n), 1500)))
        from app.services.liquidity_service import liquidity_zones

        out = liquidity_zones(bars)
        return {"symbol": s.mt5.symbol, "timeframe": timeframe, "bars": len(bars), **out}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"MT5 error: {type(e).__name__}")

@router.get("/strategy/v1/snapshot")
def strategy_v1_snapshot(request: Request):
    """Snapshot sinyal v1 (Plan A) berdasarkan bar MT5 CLOSED. Baca-saja."""
    s = _settings(request)
    try:
        return v1_snapshot(s)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"strategy/mt5 error: {type(e).__name__}: {e}")


@router.get("/strategy/v1/backtest")
def strategy_v1_backtest(request: Request, bars: int = 1000):
    """Backtest cepat v1 pada N bar M15 terakhir (MT5). Baca-saja, bukan eksekusi."""
    s = _settings(request)
    bars = max(400, min(int(bars), 3000))
    try:
        return v1_backtest_recent(s, bars=bars)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"strategy/mt5 error: {type(e).__name__}: {e}")

@router.get("/risk/status")
def risk_status(request: Request):
    s = _settings(request)
    from app.services.session_filter import in_low_liquidity_window, session_name
    blocked, reason = in_low_liquidity_window()
    return {
        "kill_switch": ks_get().to_dict(),
        "risk": s.risk.model_dump(),
        "mode": s.app.mode,
        "session": {"name": session_name(), "blocked": blocked, "reason": reason},
    }




@router.post("/llm/ask")
def llm_ask(request: Request, question: str = "Ringkas kondisi market sekarang"):
    s = _settings(request)
    from app.services.llm_service import ask_llm, _safe_snapshot
    snap = v1_snapshot(s)
    from app.services.news_service import pre_news_decision
    news = pre_news_decision() if registry.get("news_calendar").enabled else {"enabled": False}
    ctx = {"snapshot": _safe_snapshot(snap), "news_decision": {"decision": news.get("decision"), "lane": (news.get("lane") or {}).get("lane") if isinstance(news.get("lane"), dict) else news.get("lane"), "daily_blocked": news.get("daily_blocked"), "gate_reasons": news.get("gate_reasons")}, "profile": s.profile, "mode": s.app.mode}
    return ask_llm(question, s, ctx)
@router.get("/news/upcoming")
def news_upcoming(limit: int = 10, impact: str | None = None, currency: str | None = None, xauusd_only: bool = False):
    from app.services.news_service import upcoming, status_snapshot
    snap = status_snapshot()
    events = upcoming(limit=limit, impact=impact, currency=currency, xauusd_only=xauusd_only)
    return {
        "enabled": registry.get("news_calendar").enabled,
        "events": events,
        "source": snap.get("source"),
        "last_refresh_utc": snap.get("last_refresh_utc"),
        "error": snap.get("error"),
        "active_warning": snap.get("active_warning"),
    }


@router.get("/news/status")
def news_status():
    from app.services.news_service import status_snapshot, news_lane_state
    snap = status_snapshot()
    snap["enabled"] = registry.get("news_calendar").enabled
    try:
        snap["lane"] = news_lane_state()
    except Exception:
        pass
    snap["preposition_enabled"] = registry.get("news_preposition").enabled
    snap["pre_news_trade_enabled"] = registry.get("pre_news_trade").enabled
    snap["safe_pre_news_enabled"] = registry.get("safe_pre_news").enabled
    snap["after_news_trade_enabled"] = registry.get("after_news_trade").enabled
    return snap


@router.get("/news/analysis")
def news_analysis(limit: int = 5):
    from app.services.news_service import pre_news_analysis, active_xauusd_news_warning
    return {
        "enabled": registry.get("news_calendar").enabled,
        "active_warning": active_xauusd_news_warning(),
        "items": pre_news_analysis(limit=limit),
    }


@router.get("/news/decision")
def news_decision(symbol: str = "XAUUSD"):
    """Rule-based pre-news decision (real schedule + headlines). Not a guarantee."""
    from app.services.news_service import pre_news_decision, news_lane_state
    out = pre_news_decision()
    out["enabled"] = registry.get("news_calendar").enabled
    out["preposition_enabled"] = registry.get("news_preposition").enabled
    out["pre_news_trade_enabled"] = registry.get("pre_news_trade").enabled
    out["safe_pre_news_enabled"] = registry.get("safe_pre_news").enabled
    out["after_news_trade_enabled"] = registry.get("after_news_trade").enabled
    try:
        out["lane"] = news_lane_state()
    except Exception:
        pass
    # technical context (real MT5 bars via strategy snapshot; no price guessing)
    try:
        settings = load_settings()
        snap = v1_snapshot(settings)
        out["technical"] = {
            "symbol": settings.mt5.symbol,
            "price": snap.get("price"),
            "bias": snap.get("bias"),
            "valid": snap.get("valid"),
            "reasons": snap.get("reasons"),
            "scores": snap.get("scores"),
            "zone": snap.get("zone"),
            "spread_tier": snap.get("spread_tier"),
            "regime": (snap.get("debug") or {}).get("regime"),
            "adx_h1": (snap.get("debug") or {}).get("adx_h1"),
            "ema_slope_h1": (snap.get("debug") or {}).get("ema_slope_h1"),
            "key_levels": snap.get("key_levels"),
        }
    except Exception as e:
        out["technical_error"] = str(e)
    return out


@router.get("/news/context")
def news_context(force: bool = False):
    from app.services.news_service import market_context, _sentiment_score
    ctx = market_context(force=force)
    return {
        "enabled": registry.get("news_calendar").enabled,
        "sentiment": _sentiment_score([it.get("title","") for it in (ctx.get("items") or [])]),
        **ctx,
    }


@router.post("/news/refresh")
def news_refresh():
    from app.services.news_service import refresh
    out = refresh(force=True)
    out["enabled"] = registry.get("news_calendar").enabled
    return out


@router.get("/risk/pnl")
def risk_pnl(request: Request):
    from app.services.risk_state import daily_loss_pct, weekly_loss_pct
    s = _settings(request)
    balance = _require_balance(s)
    daily = daily_loss_pct(balance)
    weekly = weekly_loss_pct(balance)
    return {"balance": balance, "daily_loss_pct": daily, "weekly_loss_pct": weekly, "balance_source": "mt5_account_info"}


@router.post("/risk/kill-switch/activate")
def risk_kill_activate(reason: str = "manual"):
    return {"kill_switch": ks_on(reason, by="dashboard").to_dict()}


@router.post("/risk/kill-switch/deactivate")
def risk_kill_deactivate():
    return {"kill_switch": ks_off(by="dashboard").to_dict()}


@router.get("/mt5/positions")
def mt5_positions(request: Request):
    s = _settings(request)
    c = MT5Connector(s.mt5)
    try:
        return {"positions": c.positions_safe(s.mt5.symbol), "symbol": s.mt5.symbol, "profile": s.profile}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"MT5 error: {type(e).__name__}")


@router.get("/mt5/orders")
def mt5_orders(request: Request):
    s = _settings(request)
    c = MT5Connector(s.mt5)
    try:
        return {"orders": c.orders_safe(s.mt5.symbol), "symbol": s.mt5.symbol, "profile": s.profile}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"MT5 error: {type(e).__name__}")


@router.post("/demo/execute")
def demo_execute(request: Request, confirm: bool = False, dry_run: bool = False, magic: int = 260406):
    """Fase 5 demo only. Places LIMIT order on demo account after risk gate + confirm. dry_run=true validates full path without sending order."""
    s = _settings(request)
    if not confirm and not dry_run:
        raise HTTPException(status_code=400, detail="confirm=true wajib (eksekusi demo butuh konfirmasi eksplisit)")
    if s.app.mode != "demo-exec":
        raise HTTPException(status_code=409, detail=f"mode bukan demo-exec (mode={s.app.mode})")
    if not registry.get("auto_execution").enabled and not dry_run:
        raise HTTPException(status_code=409, detail="flag auto_execution OFF")
    server = (s.mt5.server or "").lower()
    if "live" in server and "demo" not in server and "trial" not in server:
        if not dry_run:
            raise HTTPException(status_code=409, detail="server LIVE terdeteksi; demo execution diblokir")

    from app.services.execution_service import evaluate_and_maybe_execute
    out = evaluate_and_maybe_execute(settings=s, source="api_demo_execute", dry_run=bool(dry_run), confirm=(True if not dry_run else bool(confirm)), magic=magic, auto=False)
    if not out.get("ok") and out.get("reason") == "saldo tidak tersedia (MT5 account_info)":
        raise HTTPException(status_code=400, detail=out["reason"])
    if not out.get("ok") and out.get("reason") == "confirm_required":
        raise HTTPException(status_code=400, detail="confirm=true wajib (eksekusi demo butuh konfirmasi eksplisit)")
    return {"executed": bool(out.get("executed")), "dry_run": bool(dry_run), "order": out.get("order"), "risk": out.get("risk"), "profile": s.profile, "reason": out.get("reason"), "signal": out.get("signal")}


@router.post("/risk/assess")
def risk_assess(request: Request):
    """Assess latest v1 snapshot against risk rules (no execution). Balance from MT5 account_info only."""
    s = _settings(request)
    from app.services.risk_state import daily_loss_pct, weekly_loss_pct, open_positions_count
    balance = _require_balance(s)
    bal_source = "mt5_account_info"
    daily = daily_loss_pct(balance)
    weekly = weekly_loss_pct(balance)
    open_pos = open_positions_count()
    if ks_get().active:
        return {"allowed": False, "reason": "kill switch aktif", "kill_switch": ks_get().to_dict()}
    snap = v1_snapshot(s)
    sc = snap.get("scenario") or {}
    sig = snap.get("signal")
    a = sc.get("plan_a") or {}
    # session/spread gates (safety)
    from app.services.session_filter import in_low_liquidity_window, spread_tier_blocked
    blocked, block_reason = in_low_liquidity_window()
    spread_ok = not spread_tier_blocked(a.get("spread_tier"))
    if not sig:
        return {"allowed": False, "reason": "no valid signal", "signal": None, "scenario_status": sc.get("signal_status"), "session_blocked": blocked, "session_reason": block_reason}
    signal = {"entry": a.get("entry"), "sl": a.get("sl"), "tp1": a.get("tp1"), "direction": sig.get("arah")}
    # symbol specs (best-effort; fallback to XAUUSD defaults)
    contract_size, lot_step, min_lot, tick_value = 100.0, 0.01, 0.01, None
    try:
        si = MT5Connector(s.mt5).symbol_info_safe(s.mt5.symbol)
        if si:
            contract_size = float(si.get("trade_contract_size") or contract_size)
            lot_step = float(si.get("volume_step") or lot_step)
            min_lot = float(si.get("volume_min") or min_lot)
            tick_value = si.get("trade_tick_value")  # USD per 1 lot per tick
    except Exception:
        pass
    news_warning = None
    news_event = None
    if registry.get("news_calendar").enabled:
        try:
            from app.services.news_service import active_xauusd_news_warning
            ev = active_xauusd_news_warning()
            if ev:
                news_warning = ev.get("warning") or "high impact USD news window"
                news_event = {k: ev.get(k) for k in ("title","currency","impact","time_utc","minutes_until","xauusd_tag","forecast","previous","actual","source")}
        except Exception:
            news_warning = None

    d = assess_signal(signal, s, balance=balance, open_positions=open_pos, daily_loss_pct=daily, weekly_loss_pct=weekly, spread_ok=spread_ok, kill_switch_active=ks_get().active, session_blocked_reason=block_reason if blocked else "", contract_size=contract_size, lot_step=lot_step, min_lot=min_lot, tick_value=tick_value)
    if news_warning and d.allowed:
        d.allowed = False
        d.reason = f"blocked: {news_warning}"
    out = {"allowed": d.allowed, "reason": d.reason, "lot": d.lot, "effective_risk_pct": d.effective_risk_pct, "details": d.details, "signal": signal, "spread_tier": a.get("spread_tier"), "session_blocked": blocked, "session_reason": block_reason, "daily_loss_pct": daily, "weekly_loss_pct": weekly, "open_positions": open_pos, "balance": balance, "balance_source": bal_source, "news_warning": news_warning, "news_event": news_event}
    try:
        reason = {"signal_status": sc.get("signal_status"), "risk": out}
        try:
            bars = c.fetch_bars(s.mt5.symbol, "M15", 120)
            reason["_bars_snapshot"] = [b for b in bars][-120:]
        except Exception:
            pass
        record_signal(
            ts_utc=str(sc.get("trigger_waktu")),
            symbol=s.mt5.symbol, strategy="v1_plan_a",
            direction="BUY_LIMIT" if sig.get("arah")=="LONG" else "SELL_LIMIT",
            entry=float(a.get("entry") or 0), sl=float(a.get("sl") or 0), tp1=float(a.get("tp1") or 0),
            rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"),
            reason=reason,
            status="shadow_assessed",
            mode=s.app.mode,
        )
        # send telegram alert if allowed and signal confirmed
        if d.allowed and sig:
            send_signal_alert(sig, sc)
    except Exception:
        pass
    return out


@router.post("/shadow/run-once")
def shadow_run_once(request: Request):
    """Read-only: snapshot + risk assess + journal record. NO execution."""
    s = _settings(request)
    result = risk_assess(request)
    result["mode"] = s.app.mode
    result["profile"] = s.profile
    result["executed"] = False
    result["ts_utc"] = datetime.now(timezone.utc).isoformat()
    return result


@router.post('/journal/reconcile')
def journal_reconcile(request: Request, days: int = 14):
    s = _settings(request)
    from app.services.journal_service import reconcile_from_mt5_history
    c = MT5Connector(s.mt5)
    return reconcile_from_mt5_history(c, s.mt5.symbol, days=days)

@router.get('/ota/status')
def ota_status():
    # OTA not wired yet; return explicit state (no fake update)
    enabled = bool(registry.get("ota_update").enabled)
    return {"enabled": enabled, "available": False, "reason": "OTA module belum diaktifkan; cek manual update dulu. (no auto-download)", "current": "local-workspace", "update": None}

@router.post('/ota/check')
def ota_check():
    enabled = bool(registry.get("ota_update").enabled)
    if not enabled:
        return {"enabled": False, "available": False, "reason": "flag ota_update OFF"}
    # safe stub: do not fetch/apply code automatically
    return {"enabled": True, "available": False, "reason": "OTA check stub: auto-update belum dipasang. Gunakan git pull manual setelah review.", "current": "local-workspace"}

@router.post('/news/execute_plan')
def news_execute_plan(request: Request, confirm: bool = False, dry_run: bool = False, magic: int = 260406):
    # Manual/gated only. Never auto-live. Uses demo execution guard + news flags.
    s = _settings(request)
    if not confirm and not dry_run:
        raise HTTPException(status_code=400, detail='confirm=true wajib (atau dry_run=true)')
    from app.services.news_service import pre_news_decision, news_lane_state
    dec = pre_news_decision()
    lane = news_lane_state()
    allowed_decisions = set()
    if registry.get('pre_news_trade').enabled or registry.get('safe_pre_news').enabled:
        allowed_decisions.add('PRE_NEWS_PLAN_READY')
    if registry.get('after_news_trade').enabled:
        allowed_decisions.update({'AFTER_NEWS_BUY_READY','AFTER_NEWS_SELL_READY'})
    if dec.get('decision') not in allowed_decisions:
        return {"executed": False, "dry_run": bool(dry_run), "reason": "news plan tidak siap/flag OFF", "decision": dec.get('decision'), "lane": lane}
    # route to demo execute path by forcing normal risk+execution; caller must be demo-exec mode.
    return demo_execute(request, confirm=(True if not dry_run else False), dry_run=dry_run, magic=magic)


@router.post('/maintenance/cleanup')
def maintenance_cleanup(snapshot_days: int = 14, alert_days: int = 30, log_days: int = 14):
    from app.services.maintenance_service import cleanup_stale_data
    return cleanup_stale_data(snapshot_days=snapshot_days, alert_days=alert_days, log_days=log_days)
