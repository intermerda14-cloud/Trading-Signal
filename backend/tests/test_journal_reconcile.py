from __future__ import annotations
from app.services.journal_service import reconcile_from_mt5_history
import app.services.journal_service as js


class FakeConn:
    def execute(self, sql, params=()):
        if "SELECT ticket FROM journal_trades" in sql:
            return self
        if "SELECT substr(ts_utc" in sql:
            class R:
                def fetchall(self_inner): return [("10", 0.20, 5)]
            return R()
        return self
    def fetchall(self):
        return []
    def commit(self): pass
    def close(self): pass


class FakeConnector:
    def history_deals_safe(self, symbol=None, start=None, end=None, days=14):
        return [{"ticket": 9001, "position_id": 7001, "symbol": symbol, "type": "DEAL_TYPE_SELL", "entry": "out", "volume": 0.1, "price": 3300.0, "profit": 10.0, "commission": -1.0, "swap": -0.2, "time": 1710000000, "comment": "tp", "reason": "expert"}]
    def history_orders_safe(self, symbol=None, start=None, end=None, days=14):
        return [{"order": 5001, "position_id": 7001, "symbol": symbol, "type": "ORDER_TYPE_BUY", "price_open": 3290.0, "sl": 3280.0, "tp": 3310.0, "magic": 260406, "time_setup_utc": "2026-01-01T00:00:00Z"}]


def test_reconcile_records_mapped_fields(monkeypatch):
    saved = {}
    def fake_record_trade(**kw):
        saved.update(kw)
        return 1
    monkeypatch.setattr(js, "record_trade", fake_record_trade)
    monkeypatch.setattr(js, "get_conn", lambda: FakeConn())

    r = reconcile_from_mt5_history(FakeConnector(), "XAUUSDm", days=7)

    assert r["ok"] is True
    assert saved["sl"] == 3280.0
    assert saved["tp"] == 3310.0
    assert saved["entry"] == 3290.0
    assert saved["exit"] == 3300.0
    assert saved["strategy"] == "v1_plan_a"
    assert saved["r_multiple"] == 1.0
    assert saved["cost_usd"] == -1.2
    assert r["spread_stats_hours"] == 1
