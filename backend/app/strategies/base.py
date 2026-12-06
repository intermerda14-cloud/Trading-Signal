from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


@dataclass
class Signal:
    symbol: str
    direction: Literal["BUY_LIMIT", "SELL_LIMIT"]
    entry: float
    sl: float
    tp1: float
    rr_net: float | None = None
    spread_tier: str | None = None
    expires_at_utc: str | None = None
    reason: dict[str, Any] = field(default_factory=dict)
    strategy: str = "v1"


class StrategyPlugin(Protocol):
    name: str
    version: str

    def generate(self, bars_by_tf: dict[str, list[dict]], config: dict) -> list[Signal]:
        """Pure: bars (closed only) -> signals. No side effects, no I/O."""
        ...
