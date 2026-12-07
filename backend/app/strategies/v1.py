from __future__ import annotations

"""Plugin v1 (Plan A / S0).

ATURAN RESMI: docs/DOKUMENTASI_STRATEGI_V1_ECN.md
Jika dokumen dan kode berbeda: dokumen menang dan selisih dilaporkan.

Engine: v1_engine.py (pure, causal, bar-closed only).
"""

from typing import Any

from .base import Signal
from . import v1_engine

STRATEGY_DOC = "docs/DOKUMENTASI_STRATEGI_V1_ECN.md"


class V1Strategy:
    name = "v1_plan_a"
    version = "1.0.0"

    def generate(self, bars_by_tf: dict[str, list[dict]], config: dict | None = None) -> list[Signal]:
        cfg = config or {}
        symbol = cfg.get("symbol") or "XAUUSD"
        spread = float(cfg.get("spread", 0.0775))  # ECN default per doc
        timeframe = cfg.get("signal_timeframe", "M15")
        history = int(cfg.get("history", 250))

        needed = {timeframe, "M5", "H1", "H4"}
        for tf in needed:
            bars = bars_by_tf.get(tf) or []
            if len(bars) < 60:
                # fail-safe: insufficient data
                return []

        scenario = v1_engine.build_scenario(
            symbol,
            {k: (bars_by_tf.get(k) or [])[-history:] for k in needed},
            timeframe=timeframe,
            news_warning=None,
            spread=spread,
        )
        info = v1_engine.signal_alert(scenario)
        if info is None:
            return []

        a = scenario["plan_a"]
        return [
            Signal(
                symbol=symbol,
                direction="BUY_LIMIT" if info["arah"] == "LONG" else "SELL_LIMIT",
                entry=float(a["entry"]),
                sl=float(a["sl"]),
                tp1=float(a["tp1"]),
                rr_net=float(a.get("rr_net") or 0),
                spread_tier=a.get("spread_tier"),
                reason={
                    "trend": scenario.get("trend"),
                    "trigger": scenario.get("trigger"),
                    "trigger_time": scenario.get("trigger_waktu"),
                    "rr_gross": a.get("rr"),
                    "rr_net": a.get("rr_net"),
                    "spread": a.get("spread"),
                    "spread_risk_pct": a.get("spread_risk_pct"),
                    "signal_id": scenario.get("signal_id"),
                    "signal_status": scenario.get("signal_status"),
                    "warning": scenario.get("warning"),
                    "zones": {"support": scenario.get("support"), "resistance": scenario.get("resistance")},
                    "plan": "A",
                    "plan_b": {"validated": False, "executable": False, "rencana": True},
                },
                strategy=self.name,
            )
        ]

    def snapshot(self, bars_by_tf: dict[str, list[dict]], config: dict | None = None) -> dict:
        cfg = config or {}
        symbol = cfg.get("symbol") or "XAUUSD"
        spread = float(cfg.get("spread", 0.0775))
        timeframe = cfg.get("signal_timeframe", "M15")
        history = int(cfg.get("history", 250))
        return v1_engine.snapshot(bars_by_tf, symbol=symbol, timeframe=timeframe, history=history, spread=spread)


def get_plugin() -> V1Strategy:
    return V1Strategy()
