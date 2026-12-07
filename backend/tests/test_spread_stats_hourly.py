from __future__ import annotations
from app.db import get_conn, migrate
from app.services.journal_service import _spread_stats_table


def test_spread_stats_hourly_table(monkeypatch, tmp_path):
    dbp = tmp_path / 's.db'
    monkeypatch.setenv('ST_DB_PATH', str(dbp))
    import app.db as _db
    monkeypatch.setattr(_db, '_default_db_path', lambda: dbp)
    conn=_db.get_conn(); _db.migrate(conn)
    # insert signals with risk.signal.spread
    conn.execute("""INSERT INTO signals(ts_utc,symbol,strategy,direction,entry,sl,tp1,rr_net,spread_tier,reason_json,status,mode)
        VALUES('2026-01-01T10:00:00Z','XAUUSDm','v1','BUY',1,1,1,1,'OK','{"risk":{"signal":{"spread":0.20}}}','shadow_assessed','shadow')""")
    conn.execute("""INSERT INTO signals(ts_utc,symbol,strategy,direction,entry,sl,tp1,rr_net,spread_tier,reason_json,status,mode)
        VALUES('2026-01-01T10:05:00Z','XAUUSDm','v1','BUY',1,1,1,1,'OK','{"risk":{"signal":{"spread":0.40}}}','shadow_assessed','shadow')""")
    conn.commit()
    out = _spread_stats_table(conn)
    assert out['hours'] >= 1
    row = conn.execute("SELECT hour_utc, avg_spread, n FROM spread_stats_hourly WHERE hour_utc='10'").fetchone()
    conn.close()
    assert row is not None
    assert abs(float(row['avg_spread']) - 0.3) < 1e-6
    assert int(row['n']) == 2
