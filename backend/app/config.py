from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
import os

import yaml
from pydantic import BaseModel, Field


class MT5Config(BaseModel):
    server: str = ""
    login: int = 0
    password: str = ""  # NEVER log. Move to Windows Credential Manager in M1 hardening.
    mode: Literal["investor", "trading"] = "investor"
    terminal_path: str = ""
    symbol: str = "XAUUSD"


class RiskConfig(BaseModel):
    risk_per_trade_pct: float = 0.20
    max_daily_loss_pct: float = 2.0
    max_weekly_loss_pct: float = 5.0
    max_open_positions: int = 1
    max_effective_risk_pct: float = 0.5


class AppConfig(BaseModel):
    timezone_display: str = "Asia/Jakarta"
    mode: Literal["shadow", "signal", "demo-exec"] = "shadow"


class Settings(BaseModel):
    mt5: MT5Config = Field(default_factory=MT5Config)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    app: AppConfig = Field(default_factory=AppConfig)

    def redacted(self) -> dict[str, Any]:
        d = self.model_dump()
        d["mt5"]["password"] = "***REDACTED***" if self.mt5.password else ""
        # account number is identity data -> never exposed by API
        d["mt5"]["login"] = "***" if self.mt5.login else 0
        return d


def _find_config_path() -> Path:
    env = os.getenv("ST_CONFIG")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    # backend/app/config.py -> parents[2] == repo root
    candidates = [
        here.parents[2] / "config" / "mt5_login.yaml",
        Path.cwd() / "config" / "mt5_login.yaml",
        here.parents[1] / "config" / "mt5_login.yaml",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def load_settings(path: str | Path | None = None) -> Settings:
    p = Path(path) if path else _find_config_path()
    if not p.exists():
        return Settings()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    # tolerate flat/partial files
    if not isinstance(data, dict):
        return Settings()
    return Settings.model_validate(data)
