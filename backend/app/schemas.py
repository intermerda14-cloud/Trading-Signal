from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    mt5_connected: Optional[bool] = None
    mode: str


class FlagOut(BaseModel):
    key: str
    enabled: bool
    description: str
    locked: bool = False


class FlagSetIn(BaseModel):
    enabled: bool


class SignalOut(BaseModel):
    id: Optional[int] = None
    ts_utc: str
    symbol: str
    strategy: str = "v1"
    direction: Literal["BUY_LIMIT", "SELL_LIMIT"]
    entry: float
    sl: float
    tp1: float
    rr_net: Optional[float] = None
    spread_tier: Optional[str] = None
    reason: dict[str, Any] = Field(default_factory=dict)
    status: str = "new"
    mode: str = "shadow"


class ErrorOut(BaseModel):
    detail: str
