from __future__ import annotations
from app.services.journal_service import reconcile_from_mt5_history
import app.services.journal_service as js


def test_reconcile_partial_merge_and_idempotent(monkeypatch, tmp_path):
    dbp = tmp_path / 'r.db'
    monkeypatch.setenv('ST_DB_PATH', str(dbp))
    monkeypatch.delenv('SIGNAL_TRADER_DB_PATH', raising=False)
    import app.db as _db
    if not hasattr(_db, '_orig_get_conn'):
        _db._orig_get_conn = _db.get_conn
    real = _db._orig_get_conn
    monkeypatch.setattr(_db, '_default_db_path', lambda: dbp)
    monkeypatch.setattr(_db, 'get_conn', lambda db_path=None: real(dbp))
    monkeypatch.setattr(js, 'get_conn', lambda db_path=None: real(dbp))
    conn=_db.get_conn(); _db.migrate(conn); conn.close()

    class FakeConnector:
        def history_deals_safe(self, symbol=None, start=None, end=None, days=14):
            return [
                {"ticket": 9001, "position_id": 7001, "symbol": symbol, "type": "DEAL_TYPE_SELL", "entry": "out", "volume": 0.05, "price": 3300.0, "profit": 5.0, "commission": -0.5, "swap": -0.1, "time": 1710000000, "comment": "tp partial", "reason": "expert"},
                {"ticket": 9002, "position_id": 7001, "symbol": symbol, "type": "DEAL_TYPE_SELL", "entry": "out", "volume": 0.05, "price": 3310.0, "profit": 10.0, "commission": -0.5, "swap": -0.1, "time": 1710000100, "comment": "tp final", "reason": "expert"},
            ]
        def history_orders_safe(self, symbol=None, start=None, end=None, days=14):
            return [{"order": 5001, "position_id": 7001, "symbol": symbol, "type": "ORDER_TYPE_BUY", "price_open": 3290.0, "sl": 3280.0, "tp": 3310.0, "magic": 260406, "time_setup_utc": "2026-01-01T00:00:00Z"}]

    r1 = reconcile_from_mt5_history(FakeConnector(), 'XAUUSDm', days=14)
    assert r1['ok'] is True
    assert r1['imported'] == 1
    import sqlite3
    conn = sqlite3.connect(str(dbp))
    rows = [dict(zip([c[1] for c in conn.execute('PRAGMA table_info(journal_trades)').fetchall()], r)) for r in conn.execute("SELECT * FROM journal_trades WHERE ticket='7001'").fetchall()]
    conn.close()
    assert len(rows) == 1
    t = rows[0]
    assert t['ticket'] == '7001'
    assert t['strategy'] == 'v1_plan_a'
    assert float(t['sl']) == 3280.0
    assert float(t['tp']) == 3310.0
    assert abs(float(t['lot']) - 0.1) < 1e-9
    assert abs(float(t['pnl']) - 15.0) < 1e-9
    assert abs(float(t['cost_usd']) - (-1.2)) < 1e-9
    assert t['r_multiple'] is not None

    # idempotent rerun
    r2 = reconcile_from_mt5_history(FakeConnector(), 'XAUUSDm', days=14)
    assert r2['imported'] == 0
    conn = sqlite3.connect(str(dbp))
    rows2 = conn.execute("SELECT ticket FROM journal_trades WHERE ticket='7001'").fetchall()
    conn.close()
    assert len(rows2) == 1
