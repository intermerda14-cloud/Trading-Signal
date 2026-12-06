from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.config import Settings


@dataclass
class RiskDecision:
    allowed: bool
    reason: str
    lot: float = 0.0
    effective_risk_pct: float = 0.0
    details: dict[str, Any] | None = None


def calc_lot(*, balance: float, risk_pct: float, entry: float, sl: float, contract_size: float = 100.0, lot_step: float = 0.01, min_lot: float = 0.01, tick_value: float | None = None) -> tuple[float, float]:
    """Return (lot, effective_risk_pct).
    XAUUSD: 1 lot = contract_size oz. Risk USD per 1 lot = abs(entry-sl) * contract_size.
    If tick_value provided (MT5 symbol info trade_tick_value), use it for precise calc.
    """
    risk_usd = balance * (risk_pct / 100.0)
    stop_dist = abs(entry - sl)
    if stop_dist <= 0:
        return 0.0, 0.0
    
    if tick_value is not None and tick_value > 0:
        # precise: tick_value is USD per 1 lot per tick (e.g. XAUUSD tick_value ~ 0.01 for 1 pip)
        # risk_per_lot_usd = stop_dist * tick_value (for 1 lot)
        # raw_lot = risk_usd / (stop_dist * tick_value)
        raw_lot = risk_usd / (stop_dist * tick_value) if stop_dist * tick_value > 0 else 0.0
    else:
        # fallback: contract_size model (XAUUSD 1 lot = 100 oz)
        if contract_size <= 0:
            return 0.0, 0.0
        raw_lot = risk_usd / (stop_dist * contract_size)
    
    steps = int(raw_lot / lot_step)
    lot = max(0.0, steps * lot_step)
    if lot < min_lot:
        lot = 0.0
    
    # effective risk recalc
    if tick_value and tick_value > 0:
        eff = (lot * stop_dist * tick_value / balance * 100.0) if balance > 0 else 0.0
    else:
        eff = (lot * stop_dist * contract_size / balance * 100.0) if balance > 0 else 0.0
    return round(lot, 4), round(eff, 4)


def assess_signal(signal: dict, settings: Settings, *, balance: float, open_positions: int = 0, daily_loss_pct: float = 0.0, weekly_loss_pct: float = 0.0, spread_ok: bool = True, kill_switch_active: bool = False, session_blocked_reason: str = "", contract_size: float = 100.0, lot_step: float = 0.01, min_lot: float = 0.01, tick_value: float | None = None) -> RiskDecision:
    r = settings.risk
    if kill_switch_active:
        return RiskDecision(False, "kill switch aktif")
    if session_blocked_reason:
        return RiskDecision(False, f"blocked: {session_blocked_reason}")
    if open_positions >= r.max_open_positions:
        return RiskDecision(False, f"max_open_positions tercapai ({open_positions}/{r.max_open_positions})")
    if daily_loss_pct <= -abs(r.max_daily_loss_pct):
        return RiskDecision(False, f"batas loss harian tercapai ({daily_loss_pct:.2f}%)")
    if weekly_loss_pct <= -abs(r.max_weekly_loss_pct):
        return RiskDecision(False, f"batas loss mingguan tercapai ({weekly_loss_pct:.2f}%)")
    if not spread_ok:
        return RiskDecision(False, "spread/likuiditas tidak layak")

    entry = float(signal.get("entry", 0))
    sl = float(signal.get("sl", 0))
    lot, eff = calc_lot(balance=balance, risk_pct=r.risk_per_trade_pct, entry=entry, sl=sl, contract_size=contract_size, lot_step=lot_step, min_lot=min_lot, tick_value=tick_value)
    if lot <= 0:
        return RiskDecision(False, "lot < min_lot pada risiko ini; jangan paksa (risiko efektif akan tak terkontrol)", lot=0.0, effective_risk_pct=eff)
    if eff > r.max_effective_risk_pct:
        return RiskDecision(False, f"risiko efektif {eff:.3f}% > batas {r.max_effective_risk_pct:.3f}% (min-lot effect)", lot=lot, effective_risk_pct=eff)
    return RiskDecision(True, "ok", lot=lot, effective_risk_pct=eff, details={"balance": balance, "risk_pct": r.risk_per_trade_pct, "contract_size": contract_size, "lot_step": lot_step, "min_lot": min_lot, "tick_value": tick_value})
