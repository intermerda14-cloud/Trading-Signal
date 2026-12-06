from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone


@dataclass
class KillSwitchState:
    active: bool = False
    reason: str = ""
    triggered_at_utc: str | None = None
    triggered_by: str = ""  # dashboard|telegram|system

    def to_dict(self):
        return asdict(self)


_state = KillSwitchState()


def get_state() -> KillSwitchState:
    return _state


def activate(reason: str, by: str = "dashboard") -> KillSwitchState:
    _state.active = True
    _state.reason = reason
    _state.triggered_by = by
    _state.triggered_at_utc = datetime.now(timezone.utc).isoformat()
    return _state


def deactivate(by: str = "dashboard") -> KillSwitchState:
    _state.active = False
    _state.reason = f"deactivated by {by}"
    _state.triggered_by = by
    _state.triggered_at_utc = datetime.now(timezone.utc).isoformat()
    return _state
