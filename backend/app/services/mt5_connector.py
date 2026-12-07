from __future__ import annotations

import logging
import threading
from typing import Any

from app.config import MT5Config

log = logging.getLogger(__name__)
_MT5_LOCK = threading.RLock()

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
        with _MT5_LOCK:
            ok = mt5.initialize(path=path)
        if not ok:
            err = mt5.last_error()
            raise RuntimeError(f"MT5 initialize gagal: {err}")
        return mt5

    def _shutdown(self, mt5):
        try:
            with _MT5_LOCK:
                mt5.shutdown()
        except Exception:
            pass

    def ping(self) -> bool:
        try:
            mt5 = self.connect()
            with _MT5_LOCK:
                info = mt5.terminal_info()
            self._shutdown(mt5)
            return bool(info and info.connected)
        except Exception:
            return False

    def account_safe(self) -> dict[str, Any] | None:
        mt5 = self.connect()
        try:
            with _MT5_LOCK:
                info = mt5.terminal_info()
                acct = mt5.account_info()
            if not acct:
                return None
            return {
                "connected": bool(info.connected) if info else None,
                "trade_allowed_terminal": bool(info.trade_allowed) if info else None,
                "server": acct.server,
                "login": int(acct.login),
                "trade_mode": int(acct.trade_mode),
                "currency": acct.currency,
                "balance": float(acct.balance),
                "equity": float(acct.equity),
                "leverage": int(acct.leverage),
                "mode_config": self.cfg.mode,
            }
        finally:
            self._shutdown(mt5)

    def find_symbols(self, query: str = "XAU") -> list[str]:
        mt5 = self.connect()
        try:
            with _MT5_LOCK:
                syms = mt5.symbols_get() or []
            q = query.upper()
            return [s.name for s in syms if q in s.name.upper()][:100]
        finally:
            self._shutdown(mt5)

    def symbol_info_safe(self, symbol: str | None = None) -> dict[str, Any] | None:
        mt5 = self.connect()
        try:
            sym = symbol or self.cfg.symbol
            with _MT5_LOCK:
                ok = mt5.symbol_select(sym, True)
                si = mt5.symbol_info(sym) if ok else None
            if not ok or not si:
                return None
            # safe fields only (no secrets)
            # live tick (bid/ask) for UI; safe fields only
            tick = None
            with _MT5_LOCK:
                tick = mt5.symbol_info_tick(sym)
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
                "bid": float(getattr(tick, "bid", 0.0) or 0.0) if tick else None,
                "ask": float(getattr(tick, "ask", 0.0) or 0.0) if tick else None,
                "last": float(getattr(tick, "last", 0.0) or 0.0) if tick else None,
                "tick_time": int(getattr(tick, "time", 0) or 0) if tick else None,
            }
        finally:
            self._shutdown(mt5)

    def _tf_seconds(self, timeframe: str) -> int:
        return {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}[timeframe.upper()]

    def _server_now(self, mt5, symbol: str) -> int | None:
        with _MT5_LOCK:
            tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return None
        t = int(getattr(tick, "time", 0) or 0)
        return t or None

    @staticmethod
    def _drop_forming_bars(bars: list[dict[str, Any]], tf_seconds: int, server_now: int | None) -> list[dict[str, Any]]:
        if not bars or not server_now or tf_seconds <= 0:
            return bars
        out = list(bars)
        # drop trailing bar(s) that are still forming relative to server time
        while out:
            end = int(out[-1]["time"]) + int(tf_seconds)
            if end > int(server_now):
                out.pop()
            else:
                break
        return out

    def fetch_bars(self, timeframe: str = "M5", n: int = 200, *, include_forming: bool = False) -> list[dict[str, Any]]:
        n = max(1, min(int(n), 5000))
        mt5 = self.connect()
        try:
            symbol = self.cfg.symbol
            with _MT5_LOCK:
                ok = mt5.symbol_select(symbol, True)
                tf = self._tf(mt5, timeframe)
                rates = mt5.copy_rates_from_pos(symbol, tf, 0, n) if ok else None
                err = mt5.last_error()
            if not ok:
                raise RuntimeError(f"symbol tidak bisa dipilih: {symbol}")
            if rates is None:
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
            if not include_forming:
                server_now = self._server_now(mt5, symbol)
                out = self._drop_forming_bars(out, self._tf_seconds(timeframe), server_now)
            return out
        finally:
            self._shutdown(mt5)

    def positions_safe(self, symbol: str | None = None) -> list[dict[str, Any]]:
        mt5 = self.connect()
        try:
            sym = symbol or self.cfg.symbol
            with _MT5_LOCK:
                rows = mt5.positions_get(symbol=sym) or []
            out = []
            for p in rows:
                out.append({
                    "ticket": int(getattr(p, "ticket", 0) or 0),
                    "symbol": getattr(p, "symbol", sym),
                    "type": int(getattr(p, "type", 0) or 0),
                    "volume": float(getattr(p, "volume", 0.0) or 0.0),
                    "price_open": float(getattr(p, "price_open", 0.0) or 0.0),
                    "sl": float(getattr(p, "sl", 0.0) or 0.0),
                    "tp": float(getattr(p, "tp", 0.0) or 0.0),
                    "profit": float(getattr(p, "profit", 0.0) or 0.0),
                    "time": int(getattr(p, "time", 0) or 0),
                    "magic": int(getattr(p, "magic", 0) or 0),
                    "comment": str(getattr(p, "comment", "") or ""),
                })
            return out
        finally:
            self._shutdown(mt5)

    def orders_safe(self, symbol: str | None = None) -> list[dict[str, Any]]:
        mt5 = self.connect()
        try:
            sym = symbol or self.cfg.symbol
            with _MT5_LOCK:
                rows = mt5.orders_get(symbol=sym) or []
            out = []
            for o in rows:
                out.append({
                    "ticket": int(getattr(o, "ticket", 0) or 0),
                    "symbol": getattr(o, "symbol", sym),
                    "type": int(getattr(o, "type", 0) or 0),
                    "volume": float(getattr(o, "volume_current", 0.0) or 0.0),
                    "price_open": float(getattr(o, "price_open", 0.0) or 0.0),
                    "sl": float(getattr(o, "sl", 0.0) or 0.0),
                    "tp": float(getattr(o, "tp", 0.0) or 0.0),
                    "time_setup": int(getattr(o, "time_setup", 0) or 0),
                    "magic": int(getattr(o, "magic", 0) or 0),
                    "comment": str(getattr(o, "comment", "") or ""),
                    "state": int(getattr(o, "state", 0) or 0),
                })
            return out
        finally:
            self._shutdown(mt5)

    def _assert_demo_guard(self, mt5) -> dict[str, Any]:
        """Hard guard before ANY order_send. Demo-only, account must match profile."""
        if bool(getattr(self.cfg, "allow_live", False)):
            return {"ok": False, "error": "allow_live=true ditolak; demo-only"}
        with _MT5_LOCK:
            info = mt5.account_info()
        if info is None:
            return {"ok": False, "error": "account_info unavailable"}
        trade_mode = int(getattr(info, "trade_mode", -1))
        demo_mode = int(getattr(mt5, "ACCOUNT_TRADE_MODE_DEMO", 0))
        real_mode = int(getattr(mt5, "ACCOUNT_TRADE_MODE_REAL", 2))
        login = int(getattr(info, "login", 0) or 0)
        server = str(getattr(info, "server", "") or "")
        if trade_mode == real_mode or trade_mode != demo_mode:
            return {"ok": False, "error": f"account bukan demo (trade_mode={trade_mode})", "trade_mode": trade_mode}
        if int(self.cfg.login or 0) and login != int(self.cfg.login):
            return {"ok": False, "error": "login akun tidak cocok profil aktif", "login": login}
        cfg_server = str(self.cfg.server or "").strip().lower()
        if cfg_server and server.strip().lower() != cfg_server:
            return {"ok": False, "error": "server akun tidak cocok profil aktif", "server": server}
        return {"ok": True, "login": login, "server": server, "trade_mode": trade_mode}

    def cancel_pending_orders(self, *, symbol: str | None = None, magic: int | None = None) -> dict[str, Any]:
        """Cancel pending orders. Demo-guarded. Used by kill switch."""
        mt5 = self.connect()
        try:
            guard = self._assert_demo_guard(mt5)
            if not guard.get("ok"):
                return {"ok": False, "error": guard.get("error"), "removed": [], "errors": [], "count": 0}
            sym = symbol or self.cfg.symbol
            with _MT5_LOCK:
                rows = mt5.orders_get(symbol=sym) or []
            removed: list[dict[str, Any]] = []
            errors: list[dict[str, Any]] = []
            for o in rows:
                if magic is not None and int(getattr(o, "magic", 0) or 0) != int(magic):
                    continue
                ticket = int(getattr(o, "ticket", 0) or 0)
                req = {"action": mt5.TRADE_ACTION_REMOVE, "order": ticket}
                with _MT5_LOCK:
                    res = mt5.order_send(req)
                    last = mt5.last_error()
                ok = res is not None and int(getattr(res, "retcode", 0)) in (int(getattr(mt5, "TRADE_RETCODE_DONE", 10009)),)
                item = {"ticket": ticket, "ok": bool(ok), "retcode": getattr(res, "retcode", None) if res else None, "last_error": last}
                (removed if ok else errors).append(item)
            return {"ok": len(errors) == 0, "removed": removed, "errors": errors, "count": len(removed)}
        finally:
            self._shutdown(mt5)
    def place_pending_order(self, *, symbol: str, direction: str, lot: float, entry: float, sl: float, tp: float,
                            deviation: int = 20, magic: int = 260406, comment: str = "st_v1_demo",
                            dry_run: bool = False) -> dict[str, Any]:
        """Demo execution only. Guarded at connector. dry_run=True => order_check only, NEVER order_send."""
        mt5 = self.connect()
        try:
            sym = symbol or self.cfg.symbol
            with _MT5_LOCK:
                mt5.symbol_select(sym, True)
                si = mt5.symbol_info(sym)
                tick = mt5.symbol_info_tick(sym)
            if not si or not tick:
                return {"ok": False, "dry_run": bool(dry_run), "error": "symbol_info/tick unavailable"}
            guard = self._assert_demo_guard(mt5)
            if not guard.get("ok"):
                guard["dry_run"] = bool(dry_run)
                return guard
            direction_u = (direction or "").upper()
            if direction_u in ("BUY", "BUY_LIMIT", "LONG"):
                order_type = mt5.ORDER_TYPE_BUY_LIMIT
            elif direction_u in ("SELL", "SELL_LIMIT", "SHORT"):
                order_type = mt5.ORDER_TYPE_SELL_LIMIT
            elif direction_u == "BUY_STOP":
                order_type = mt5.ORDER_TYPE_BUY_STOP
            elif direction_u == "SELL_STOP":
                order_type = mt5.ORDER_TYPE_SELL_STOP
            else:
                return {"ok": False, "dry_run": bool(dry_run), "error": f"direction tidak dikenal: {direction}"}
            price = float(entry)
            request = {
                "action": mt5.TRADE_ACTION_PENDING,
                "symbol": sym,
                "volume": float(lot),
                "type": order_type,
                "price": price,
                "sl": float(sl),
                "tp": float(tp),
                "deviation": int(deviation),
                "magic": int(magic),
                "comment": str(comment)[:31],
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_RETURN,
            }
            with _MT5_LOCK:
                if dry_run:
                    result = mt5.order_check(request)
                    last = mt5.last_error()
                else:
                    result = mt5.order_send(request)
                    last = mt5.last_error()
            if result is None:
                return {"ok": False, "dry_run": bool(dry_run), "error": "order_check returned None" if dry_run else "order_send returned None", "last_error": last, "request": {k: v for k, v in request.items() if k != 'comment'}}
            ret = getattr(result, "retcode", None)
            # order_check returns retcode 0 on success; order_send returns DONE/PLACED.
            ok = int(ret) in (0, getattr(mt5, "TRADE_RETCODE_DONE", 10009), getattr(mt5, "TRADE_RETCODE_PLACED", 10008)) if dry_run else int(ret) in (getattr(mt5, "TRADE_RETCODE_DONE", 10009), getattr(mt5, "TRADE_RETCODE_PLACED", 10008))
            return {
                "ok": bool(ok),
                "dry_run": bool(dry_run),
                "checked_only": bool(dry_run),
                "retcode": ret,
                "retcode_comment": getattr(result, "comment", None),
                "order": getattr(result, "order", None),
                "deal": getattr(result, "deal", None),
                "volume": getattr(result, "volume", None),
                "price": getattr(result, "price", None),
                "request_id": getattr(result, "request_id", None),
                "last_error": last,
                "guard": {k: guard[k] for k in ("login", "server", "trade_mode") if k in guard},
                "request": {"symbol": sym, "type": direction_u, "volume": float(lot), "price": price, "sl": float(sl), "tp": float(tp), "magic": int(magic)},
            }
        finally:
            self._shutdown(mt5)

    def place_limit_order(self, *, symbol: str, direction: str, lot: float, entry: float, sl: float, tp: float,
                          deviation: int = 20, magic: int = 260406, comment: str = "st_v1_demo",
                          dry_run: bool = False) -> dict[str, Any]:
        return self.place_pending_order(symbol=symbol, direction=direction, lot=lot, entry=entry, sl=sl, tp=tp,
                                        deviation=deviation, magic=magic, comment=comment, dry_run=dry_run)

    def history_deals_safe(self, symbol: str | None = None, start=None, end=None, days: int = 14) -> list[dict[str, Any]]:
        from datetime import datetime, timezone, timedelta
        mt5i = self.connect()
        try:
            if end is None:
                end = datetime.now(timezone.utc)
            if start is None:
                start = end - timedelta(days=max(1, min(days, 90)))
            with _MT5_LOCK:
                deals = mt5i.history_deals_get(start, end)
            out: list[dict[str, Any]] = []
            if not deals:
                return out
            for d in deals:
                row = d._asdict() if hasattr(d, '_asdict') else dict(getattr(d, '__dict__', {}))
                sym = str(row.get('symbol') or '')
                if symbol and sym != symbol:
                    continue
                row['time_utc'] = datetime.fromtimestamp(int(row.get('time', 0)), tz=timezone.utc).isoformat().replace('+00:00','Z') if row.get('time') else None
                out.append(row)
            return out
        finally:
            self._shutdown(mt5i)

    def history_orders_safe(self, symbol: str | None = None, start=None, end=None, days: int = 14) -> list[dict[str, Any]]:
        from datetime import datetime, timezone, timedelta
        mt5i = self.connect()
        try:
            if end is None:
                end = datetime.now(timezone.utc)
            if start is None:
                start = end - timedelta(days=max(1, min(days, 90)))
            with _MT5_LOCK:
                orders = mt5i.history_orders_get(start, end)
            out: list[dict[str, Any]] = []
            if not orders:
                return out
            for o in orders:
                row = o._asdict() if hasattr(o, '_asdict') else dict(getattr(o, '__dict__', {}))
                sym = str(row.get('symbol') or '')
                if symbol and sym != symbol:
                    continue
                if row.get('time_setup'):
                    row['time_setup_utc'] = datetime.fromtimestamp(int(row['time_setup']), tz=timezone.utc).isoformat().replace('+00:00','Z')
                if row.get('time_done'):
                    row['time_done_utc'] = datetime.fromtimestamp(int(row['time_done']), tz=timezone.utc).isoformat().replace('+00:00','Z')
                out.append(row)
            return out
        finally:
            self._shutdown(mt5i)


