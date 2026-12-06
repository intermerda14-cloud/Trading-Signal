from __future__ import annotations

import logging
from typing import Any

from app.config import MT5Config

log = logging.getLogger(__name__)

TF_MAP = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "M30": 30,
    "H1": 16385,   # MT5 timeframe constants (fallback ints; real values resolved if mt5 available)
    "H4": 16388,
    "D1": 16408,
}


class MT5Connector:
    """Thin wrapper around MetaTrader5 package.
    - Never logs secrets.
    - Read-only by default (investor mode). Execution guarded elsewhere.
    """

    def __init__(self, cfg: MT5Config):
        self.cfg = cfg

    def _import(self):
        import MetaTrader5 as mt5  # type: ignore
        return mt5

    def _tf(self, mt5, timeframe: str):
        name = timeframe.upper()
        # prefer library constants
        const = getattr(mt5, f"TIMEFRAME_{name}", None)
        if const is not None:
            return const
        if name in TF_MAP:
            return TF_MAP[name]
        raise ValueError(f"timeframe tidak dikenal: {timeframe}")

    def connect(self):
        mt5 = self._import()
        path = self.cfg.terminal_path or None
        ok = mt5.initialize(path=path)
        if not ok:
            err = mt5.last_error()
            raise RuntimeError(f"MT5 initialize gagal: {err}")
        return mt5

    def ping(self) -> bool:
        try:
            mt5 = self.connect()
            info = mt5.terminal_info()
            mt5.shutdown()
            return bool(info and info.connected)
        except Exception:
            return False

    def account_safe(self) -> dict[str, Any] | None:
        mt5 = self.connect()
        try:
            info = mt5.terminal_info()
            acct = mt5.account_info()
            if not acct:
                return None
            return {
                "connected": bool(info.connected) if info else None,
                "trade_allowed_terminal": bool(info.trade_allowed) if info else None,
                "server": acct.server,
                "currency": acct.currency,
                "balance": float(acct.balance),
                "equity": float(acct.equity),
                "leverage": int(acct.leverage),
                "mode_config": self.cfg.mode,
                # login intentionally omitted
            }
        finally:
            mt5.shutdown()

    def find_symbols(self, query: str = "XAU") -> list[str]:
        mt5 = self.connect()
        try:
            syms = mt5.symbols_get() or []
            q = query.upper()
            return [s.name for s in syms if q in s.name.upper()][:100]
        finally:
            mt5.shutdown()

    def symbol_info_safe(self, symbol: str | None = None) -> dict[str, Any] | None:
        mt5 = self.connect()
        try:
            sym = symbol or self.cfg.symbol
            if not mt5.symbol_select(sym, True):
                return None
            si = mt5.symbol_info(sym)
            if not si:
                return None
            # safe fields only (no secrets)
            return {
                "name": si.name,
                "digits": int(getattr(si, "digits", 0) or 0),
                "point": float(getattr(si, "point", 0.0) or 0.0),
                "trade_contract_size": float(getattr(si, "trade_contract_size", 0.0) or 0.0),
                "volume_min": float(getattr(si, "volume_min", 0.0) or 0.0),
                "volume_max": float(getattr(si, "volume_max", 0.0) or 0.0),
                "volume_step": float(getattr(si, "volume_step", 0.0) or 0.0),
                "spread": int(getattr(si, "spread", 0) or 0),
                "trade_mode": int(getattr(si, "trade_mode", 0) or 0),
                "currency_profit": getattr(si, "currency_profit", None),
                "trade_tick_value": float(getattr(si, "trade_tick_value", 0.0) or 0.0),
                "trade_tick_size": float(getattr(si, "trade_tick_size", 0.0) or 0.0),
            }
        finally:
            mt5.shutdown()

    def fetch_bars(self, timeframe: str = "M5", n: int = 200) -> list[dict[str, Any]]:
        n = max(1, min(int(n), 5000))
        mt5 = self.connect()
        try:
            symbol = self.cfg.symbol
            if not mt5.symbol_select(symbol, True):
                raise RuntimeError(f"symbol tidak bisa dipilih: {symbol}")
            tf = self._tf(mt5, timeframe)
            rates = mt5.copy_rates_from_pos(symbol, tf, 0, n)
            if rates is None:
                err = mt5.last_error()
                raise RuntimeError(f"copy_rates gagal: {err}")
            out = []
            for r in rates:
                out.append({
                    "time": int(r["time"]),  # epoch seconds UTC
                    "open": float(r["open"]),
                    "high": float(r["high"]),
                    "low": float(r["low"]),
                    "close": float(r["close"]),
                    "tick_volume": int(r["tick_volume"]),
                    "spread": int(r["spread"]),
                })
            return out
        finally:
            mt5.shutdown()
