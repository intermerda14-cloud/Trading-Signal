from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.config import load_settings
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


@router.get("/health", response_model=HealthResponse)
def health(request: Request):
    s = _settings(request)
    mt5_connected = None
    if registry.get("mt5_connector").enabled:
        c = MT5Connector(s.mt5)
        try:
            mt5_connected = c.ping()
        except Exception:
            mt5_connected = False
    return HealthResponse(status="ok", version="0.1.0", mt5_connected=mt5_connected, mode=s.app.mode)


@router.get("/config")
def get_config(request: Request) -> dict[str, Any]:
    # NEVER return password/login secrets in clear form
    s = _settings(request)
    return s.redacted()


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


@router.get("/news/upcoming")
def news_upcoming(limit: int = 5):
    from app.services.news_service import upcoming
    return {"enabled": registry.get("news_calendar").enabled, "events": upcoming(limit=limit)}


@router.get("/risk/pnl")
def risk_pnl(balance: float = 3000.0):
    from app.services.risk_state import daily_loss_pct, weekly_loss_pct
    daily = daily_loss_pct(balance)
    weekly = weekly_loss_pct(balance)
    return {"balance": balance, "daily_loss_pct": daily, "weekly_loss_pct": weekly}


@router.post("/risk/kill-switch/activate")
def risk_kill_activate(reason: str = "manual"):
    return {"kill_switch": ks_on(reason, by="dashboard").to_dict()}


@router.post("/risk/kill-switch/deactivate")
def risk_kill_deactivate():
    return {"kill_switch": ks_off(by="dashboard").to_dict()}


@router.post("/risk/assess")
def risk_assess(request: Request, balance: float = 3000.0):
    """Assess latest v1 snapshot against risk rules (no execution). balance override for testing; production reads MT5."""
    s = _settings(request)
    # loss today/week (from jurnal)
    from app.services.risk_state import daily_loss_pct, weekly_loss_pct, open_positions_count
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
    d = assess_signal(signal, s, balance=balance, open_positions=open_pos, daily_loss_pct=daily, weekly_loss_pct=weekly, spread_ok=spread_ok, kill_switch_active=ks_get().active, session_blocked_reason=block_reason if blocked else "", contract_size=contract_size, lot_step=lot_step, min_lot=min_lot, tick_value=tick_value)
    out = {"allowed": d.allowed, "reason": d.reason, "lot": d.lot, "effective_risk_pct": d.effective_risk_pct, "details": d.details, "signal": signal, "spread_tier": a.get("spread_tier"), "session_blocked": blocked, "session_reason": block_reason, "daily_loss_pct": daily, "weekly_loss_pct": weekly, "open_positions": open_pos}
    try:
        record_signal(
            ts_utc=str(sc.get("trigger_waktu")),
            symbol=s.mt5.symbol, strategy="v1_plan_a",
            direction="BUY_LIMIT" if sig.get("arah")=="LONG" else "SELL_LIMIT",
            entry=float(a.get("entry") or 0), sl=float(a.get("sl") or 0), tp1=float(a.get("tp1") or 0),
            rr_net=a.get("rr_net"), spread_tier=a.get("spread_tier"),
            reason={"signal_status": sc.get("signal_status"), "risk": out},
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
def shadow_run_once(request: Request, balance: float = 3000.0, open_positions: int = 0, daily_loss_pct: float = 0.0, weekly_loss_pct: float = 0.0):
    """Read-only: snapshot + risk assess + journal record. NO execution."""
    s = _settings(request)
    if s.app.mode not in ("shadow", "demo", "paper", "investor", "backtest"):
        # still no execution; but be explicit
        pass
    if registry.get("auto_execution").enabled:
        # hard safety: this endpoint never executes
        pass
    result = risk_assess(request, balance=balance, open_positions=open_positions, daily_loss_pct=daily_loss_pct, weekly_loss_pct=weekly_loss_pct)
    result["mode"] = s.app.mode
    result["executed"] = False
    result["ts_utc"] = datetime.now(timezone.utc).isoformat()
    return result
