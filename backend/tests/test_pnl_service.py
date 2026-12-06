from datetime import datetime, timezone, timedelta
from app.db import get_conn, migrate
from app.services.pnl_service import realized_loss_pct


def test_realized_loss_pct_day_week(tmp_path, monkeypatch):
    # isolate db
    db = tmp_path / "t.db"
    import app.db as dbmod
    monkeypatch.setattr(dbmod, "DEFAULT_DB", db)

    # rebind default arg by wrapping
    real_get_conn = dbmod.get_conn
    def _get_conn(db_path=None):
        return real_get_conn(db_path or db)
    monkeypatch.setattr(dbmod, "get_conn", _get_conn)
    monkeypatch.setattr("app.services.pnl_service.get_conn", _get_conn)

    conn = _get_conn(db)
    migrate(conn)
    now = datetime(2026, 1, 6, 12, 0, tzinfo=timezone.utc)
    conn.execute("INSERT INTO journal_trades(symbol,pnl,opened_at_utc,closed_at_utc,strategy,label,notes) VALUES(?,?,?,?,?,?,?)",
                 ("XAUUSD",-30.0, now.isoformat(), now.isoformat(),"v1","shadow",""))
    # same week (Mon=2026-01-05), previous day
    conn.execute("INSERT INTO journal_trades(symbol,pnl,opened_at_utc,closed_at_utc,strategy,label,notes) VALUES(?,?,?,?,?,?,?)",
                 ("XAUUSD",10.0, (now-timedelta(days=1)).isoformat(), (now-timedelta(days=1)).isoformat(),"v1","shadow",""))
    conn.commit(); conn.close()
    res = realized_loss_pct(balance=3000.0, now=now)
    assert res["daily_pnl"] == -30.0
    assert res["weekly_pnl"] == -20.0
    assert round(res["daily_loss_pct"],4) == round(-1.0,4)
