from __future__ import annotations
import json
from pathlib import Path
from app.services import journal_service


def _set_db(monkeypatch, tmp_path):
    dbp = tmp_path / 'j.db'
    monkeypatch.setenv('ST_DB_PATH', str(dbp))
    monkeypatch.delenv('SIGNAL_TRADER_DB_PATH', raising=False)
    import app.db as _db
    if not hasattr(_db, '_orig_get_conn'):
        _db._orig_get_conn = _db.get_conn
    real = _db._orig_get_conn
    monkeypatch.setattr(_db, '_default_db_path', lambda: dbp)
    monkeypatch.setattr(_db, 'get_conn', lambda db_path=None: real(dbp))
    import app.services.journal_service as js
    monkeypatch.setattr(js, 'get_conn', lambda db_path=None: real(dbp))
    conn=_db.get_conn(); _db.migrate(conn); conn.close()


def test_csv_json_roundtrip_and_dedupe(monkeypatch, tmp_path):
    dbp = tmp_path / 'j.db'
    _set_db(monkeypatch, tmp_path)
    journal_service.record_trade(symbol='XAUUSDm', direction='BUY', entry=1.0, exit=2.0, sl=0.5, tp=2.5,
        lot=0.01, pnl=10.0, r_multiple=2.0, opened_at_utc='2026-01-01T00:00:00Z', closed_at_utc='2026-01-01T01:00:00Z',
        strategy='v1_plan_a', label='reconciled', notes='n', meta={'a':1}, ticket='T1', source_ticket='P1')
    csvp = tmp_path / 't.csv'
    jsonp = tmp_path / 't.json'
    journal_service.export_trades_csv(csvp)
    journal_service.export_json(jsonp)

    # import twice: no duplicates for same ticket
    r1 = journal_service.import_trades_csv(csvp)
    r2 = journal_service.import_trades_csv(csvp)
    assert r1['imported'] == 0
    assert r2['imported'] == 0
    import sqlite3
    conn = sqlite3.connect(str(dbp))
    rows = conn.execute("SELECT ticket FROM journal_trades WHERE ticket='T1'").fetchall()
    conn.close()
    assert len(rows) == 1

    # JSON roundtrip into fresh db
    db2 = tmp_path / 'j2.db'
    monkeypatch.setenv('ST_DB_PATH', str(db2))
    import app.db as _db
    if not hasattr(_db, '_orig_get_conn'):
        _db._orig_get_conn = _db.get_conn
    real = _db._orig_get_conn
    monkeypatch.setattr(_db, '_default_db_path', lambda: db2)
    monkeypatch.setattr(_db, 'get_conn', lambda db_path=None: real(db2))
    import app.services.journal_service as js
    monkeypatch.setattr(js, 'get_conn', lambda db_path=None: real(db2))
    conn=_db.get_conn(); _db.migrate(conn); conn.close()
    rj = journal_service.import_json(jsonp)
    assert rj['ok'] is True
    assert rj['journal_trades'] == 1
    conn = __import__('sqlite3').connect(str(db2))
    rows = conn.execute("SELECT ticket,pnl FROM journal_trades WHERE ticket='T1'").fetchall()
    conn.close()
    assert len(rows) == 1
    assert float(rows[0][1]) == 10.0


def test_import_json_rejects_bad_input(monkeypatch, tmp_path):
    _set_db(monkeypatch, tmp_path)
    bad = tmp_path / 'bad.json'
    bad.write_text('{"oops":1}', encoding='utf-8')
    try:
        journal_service.import_json(bad)
        assert False, 'should fail'
    except ValueError:
        pass
