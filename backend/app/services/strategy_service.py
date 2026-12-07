from __future__ import annotations

from typing import Any

from app.config import Settings
from app.services.mt5_connector import MT5Connector
from app.strategies.v1 import get_plugin


def _frames_from_mt5(cfg, *, need: dict[str, int]) -> dict[str, list[dict]]:
    c = MT5Connector(cfg)
    out: dict[str, list[dict]] = {}
    # fetch per timeframe sequentially (single MT5 connection per call inside connector)
    for tf, n in need.items():
        out[tf] = c.fetch_bars(timeframe=tf, n=n)
    return out


def _news_warning_for_settings(settings: Settings) -> str | None:
    try:
        from app.feature_flags import registry
        if not registry.get("news_calendar").enabled:
            return None
        from app.services.news_service import active_xauusd_news_warning
        w = active_xauusd_news_warning()
        return (w or {}).get("warning")
    except Exception:
        return None


def v1_snapshot(settings: Settings) -> dict[str, Any]:
    plugin = get_plugin()
    spread = 0.0775
    need = {"M15": 300, "M5": 400, "H1": 300, "H4": 300}
    frames = _frames_from_mt5(settings.mt5, need=need)
    news_warning = _news_warning_for_settings(settings)
    snap = plugin.snapshot(frames, config={
        "symbol": settings.mt5.symbol,
        "spread": spread,
        "signal_timeframe": "M15",
        "history": 250,
        "news_warning": news_warning,
    })
    # attach safe meta
    snap["meta"] = {
        "symbol": settings.mt5.symbol,
        "server": settings.mt5.server,
        "spread_equiv": spread,
        "mode": settings.app.mode,
        "strategy": plugin.name,
        "version": plugin.version,
        "doc": "docs/DOKUMENTASI_STRATEGI_V1_ECN.md",
        "news_warning": news_warning,
    }
    return snap


def v1_backtest_recent(settings: Settings, bars: int = 1000) -> dict[str, Any]:
    from app.strategies import v1_engine
    spread = 0.0775
    need = {"M15": bars, "M5": max(1200, bars*3), "H1": max(400, bars//4+60), "H4": max(400, bars//16+60)}
    frames = _frames_from_mt5(settings.mt5, need=need)
    trades, summary = v1_engine.jalankan_backtest(
        settings.mt5.symbol, frames, timeframe="M15", history=250, max_hold=50, spread=spread
    )
    return {
        "meta": {
            "symbol": settings.mt5.symbol,
            "server": settings.mt5.server,
            "spread_equiv": spread,
            "bars_m15": len(frames.get("M15") or []),
            "doc": "docs/DOKUMENTASI_STRATEGI_V1_ECN.md",
        },
        "summary": summary,
        "trades_tail": trades[-20:],
    }
