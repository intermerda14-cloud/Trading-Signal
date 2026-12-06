from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterator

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


def get_conn(db_path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)", ("001_init",))
    conn.commit()
