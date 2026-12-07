from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path("data") / "signal_trader.db"

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    symbol TEXT NOT NULL,
    strategy TEXT NOT NULL,
    direction TEXT NOT NULL, -- BUY_LIMIT / SELL_LIMIT
    entry REAL,
    sl REAL,
    tp1 REAL,
    rr_net REAL,
    spread_tier TEXT,
    reason_json TEXT,
    status TEXT NOT NULL, -- new/expired/filled/cancelled/shadow
    mode TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal_trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket TEXT,
    symbol TEXT NOT NULL,
    direction TEXT,
    entry REAL,
    exit REAL,
    sl REAL,
    tp REAL,
    lot REAL,
    pnl REAL,
    r_multiple REAL,
    opened_at_utc TEXT,
    closed_at_utc TEXT,
    strategy TEXT,
    label TEXT NOT NULL DEFAULT 'live', -- live/shadow/manual
    notes TEXT,
    meta_json TEXT
);

CREATE TABLE IF NOT EXISTS health_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL DEFAULT (datetime('now')),
    component TEXT NOT NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL
);
"""


def _default_db_path() -> Path:
    env = os.getenv("ST_DB_PATH")
    if env:
        return Path(env)
    try:
        from app.config import profile_db_path
        return profile_db_path()
    except Exception:
        return DEFAULT_DB


def get_conn(db_path: str | Path | None = None) -> sqlite3.Connection:
    p = Path(db_path) if db_path else _default_db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _has_col(conn: sqlite3.Connection, table: str, col: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r[1] == col for r in rows)


def migrate(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)", ("001_init",))
    # 002: execution quality / reconciliation fields
    for col, ddl in [
        ("mae_r", "REAL"),
        ("mfe_r", "REAL"),
        ("fill_price", "REAL"),
        ("slippage_points", "REAL"),
        ("cost_usd", "REAL"),
        ("entry_reason_json", "TEXT"),
        ("exit_reason_json", "TEXT"),
        ("source_ticket", "TEXT"),
    ]:
        if not _has_col(conn, "journal_trades", col):
            conn.execute(f"ALTER TABLE journal_trades ADD COLUMN {col} {ddl}")
    conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)", ("002_trade_quality",))

    # 003: alert dedupe state
    conn.execute("""
    CREATE TABLE IF NOT EXISTS alert_state (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_at_utc TEXT NOT NULL
    )
    """)
    conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)", ("003_alert_state",))

    # 004: app runtime state (kill switch, etc.)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS app_state (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_at_utc TEXT NOT NULL
    )
    """)
    conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)", ("004_app_state",))
    conn.commit()
