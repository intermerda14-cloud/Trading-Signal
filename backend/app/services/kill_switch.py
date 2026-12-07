from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone

from app.db import get_conn


@dataclass
class KillSwitchState:
    active: bool = False
    reason: str = ""
    triggered_at_utc: str | None = None
    triggered_by: str = ""  # dashboard|telegram|system

    def to_dict(self):
        return asdict(self)


_state = KillSwitchState()


def _persist() -> None:
    try:
        conn = get_conn()
        conn.execute(
            """INSERT INTO app_state(key,value,updated_at_utc) VALUES('kill_switch', ?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at_utc=excluded.updated_at_utc""",
            (str(int(_state.active)), datetime.now(timezone.utc).isoformat()),
        )
        conn.execute(
            """INSERT INTO app_state(key,value,updated_at_utc) VALUES('kill_switch_reason', ?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at_utc=excluded.updated_at_utc""",
            (str(_state.reason or ""), datetime.now(timezone.utc).isoformat()),
        )
        conn.execute(
            """INSERT INTO app_state(key,value,updated_at_utc) VALUES('kill_switch_by', ?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at_utc=excluded.updated_at_utc""",
            (str(_state.triggered_by or ""), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def restore_from_db() -> KillSwitchState:
    try:
        conn = get_conn()
        row = conn.execute("SELECT value FROM app_state WHERE key='kill_switch'").fetchone()
        reason = conn.execute("SELECT value FROM app_state WHERE key='kill_switch_reason'").fetchone()
        by = conn.execute("SELECT value FROM app_state WHERE key='kill_switch_by'").fetchone()
        conn.close()
        if row is not None:
            _state.active = str(row["value"]).strip() in ("1", "true", "True", "yes", "on")
            _state.reason = str((reason["value"] if reason else "") or "")
            _state.triggered_by = str((by["value"] if by else "") or "")
            _state.triggered_at_utc = datetime.now(timezone.utc).isoformat() if _state.active else _state.triggered_at_utc
    except Exception:
        pass
    return _state


def get_state() -> KillSwitchState:
    return _state


def activate(reason: str, by: str = "dashboard") -> KillSwitchState:
    _state.active = True
    _state.reason = reason
    _state.triggered_by = by
    _state.triggered_at_utc = datetime.now(timezone.utc).isoformat()
    _persist()
    # best-effort: cancel pending app-magic orders
    try:
        from app.config import load_settings
        from app.services.mt5_connector import MT5Connector
        s = load_settings()
        c = MT5Connector(s.mt5)
        c.cancel_pending_orders(symbol=s.mt5.symbol, magic=260406)
    except Exception:
        pass
    return _state


def deactivate(by: str = "dashboard") -> KillSwitchState:
    _state.active = False
    _state.reason = f"deactivated by {by}"
    _state.triggered_by = by
    _state.triggered_at_utc = datetime.now(timezone.utc).isoformat()
    _persist()
    return _state
