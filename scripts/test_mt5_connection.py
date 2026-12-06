"""Test koneksi MT5 (READ-ONLY). Tidak menaruh order.
Jalankan: python scripts/test_mt5_connection.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import load_settings  # noqa: E402


def main() -> int:
    s = load_settings()
    print("== config (redacted) ==")
    safe = s.redacted()
    safe.get("mt5", {}).pop("password", None)
    print(json.dumps(safe, indent=2, ensure_ascii=False))

    try:
        import MetaTrader5 as mt5
    except Exception as e:
        print("ERROR: paket MetaTrader5 belum terpasang:", e)
        return 2

    path = s.mt5.terminal_path or None
    ok = mt5.initialize(path=path)
    print("\n== mt5.initialize ==", ok)
    if not ok:
        print("init_error:", mt5.last_error())
        return 1

    try:
        info = mt5.terminal_info()
        acct = mt5.account_info()
        if info:
            print("terminal:", info.name, "| connected:", info.connected, "| trade_allowed:", info.trade_allowed)
        if acct:
            print("server:", acct.server, "| currency:", acct.currency, "| balance:", acct.balance, "| leverage:", acct.leverage)

        symbol = s.mt5.symbol
        selected = mt5.symbol_select(symbol, True)
        print(f"\n== symbol {symbol} selected ==", selected)
        tick = mt5.symbol_info_tick(symbol)
        si = mt5.symbol_info(symbol)
        if tick and si:
            print("bid/ask:", tick.bid, tick.ask, "| spread_pts:", si.spread, "| digits:", si.digits)
        else:
            print("tick/symbol info tidak tersedia. Cek nama simbol di Market Watch.")

        rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M5, 0, 3)
        if rates is None or len(rates) == 0:
            print("bars: gagal ambil", mt5.last_error())
        else:
            print(f"m5 bars fetched: {len(rates)} (show last 1)")
            r = rates[-1]
            print({k: (int(r[k]) if k == 'time' else float(r[k])) for k in ('time','open','high','low','close','tick_volume')})
        return 0
    finally:
        mt5.shutdown()
        print("\nmt5.shutdown() done")


if __name__ == "__main__":
    raise SystemExit(main())
