from __future__ import annotations
from app.services import scheduler
from app.db import get_conn


class _S:
    profile = 'exness_demo'
    class mt5:
        symbol = 'XAUUSDm'
    class app:
        mode = 'demo-exec'
    raw = {}


class _FakeConn:
    def __init__(self, bars): self._bars = bars
    def fetch_bars(self, symbol, tf, n, include_forming=False):
        return list(self._bars.get(tf, []))


def test_new_closed_bar_dedup_and_persist(monkeypatch, tmp_path):
    # point DB to temp
    dbp = tmp_path / 't.db'
    monkeypatch.setenv('ST_DB_PATH', str(dbp))
    import app.db as _db
    monkeypatch.setattr(_db, '_default_db_path', lambda: dbp)
    conn=_db.get_conn(); _db.migrate(conn); conn.close()
    # reset in-memory cache
    scheduler._last_bar_seen.clear()

    bars = {'M5': [{'time': 100}], 'M15': [{'time': 200}]}
    monkeypatch.setattr(scheduler, 'MT5Connector', lambda cfg: _FakeConn(bars))

    # first call initializes, no backfill
    keys = scheduler._new_closed_bar_keys(_S())
    assert keys == []

    # same closed bar again => no reprocess
    keys = scheduler._new_closed_bar_keys(_S())
    assert keys == []

    # new closed bar appears
    bars['M5'] = [{'time': 160}]
    keys = scheduler._new_closed_bar_keys(_S())
    assert keys == ['M5:160']

    # simulate restart (memory cleared) but DB persisted
    scheduler._last_bar_seen.clear()
    keys = scheduler._new_closed_bar_keys(_S())
    assert keys == []  # should load persisted last bar, not reprocess

    bars['M5'] = [{'time': 220}]
    keys = scheduler._new_closed_bar_keys(_S())
    assert keys == ['M5:220']
