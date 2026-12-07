from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
import json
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
    allow_live: bool = False  # hard default: live execution forbidden


class RiskConfig(BaseModel):
    risk_per_trade_pct: float = 0.20
    max_daily_loss_pct: float = 2.0
    max_weekly_loss_pct: float = 5.0
    max_open_positions: int = 1
    max_effective_risk_pct: float = 0.5


class AppConfig(BaseModel):
    timezone_display: str = "Asia/Jakarta"
    mode: Literal["shadow", "signal", "demo-exec"] = "shadow"
    profile: str = ""


class Settings(BaseModel):
    mt5: MT5Config = Field(default_factory=MT5Config)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    app: AppConfig = Field(default_factory=AppConfig)
    profile: str = ""
    profile_label: str = ""
    config_path: str = ""

    def redacted(self) -> dict[str, Any]:
        d = self.model_dump()
        d["mt5"]["password"] = "***REDACTED***" if self.mt5.password else ""
        d["mt5"]["login"] = "***" if self.mt5.login else 0
        return d


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ACTIVE_PROFILE_FILE = DATA_DIR / "active_profile.json"

PROFILES: dict[str, dict[str, str]] = {
    "vantage_live": {
        "label": "Vantage Live (shadow)",
        "config": "config/mt5_login.yaml",
        "kind": "live",
    },
    "exness_demo": {
        "label": "Exness Demo",
        "config": "config/mt5_login.demo_exness.yaml",
        "kind": "demo",
    },
}


def list_profiles() -> list[dict[str, Any]]:
    active = get_active_profile()
    out = []
    for key, meta in PROFILES.items():
        p = ROOT / meta["config"]
        out.append({
            "key": key,
            "label": meta["label"],
            "kind": meta["kind"],
            "config_path": str(p),
            "config_exists": p.exists(),
            "active": key == active,
        })
    return out


def get_active_profile() -> str:
    env = os.getenv("ST_PROFILE")
    if env and env in PROFILES:
        return env
    if ACTIVE_PROFILE_FILE.exists():
        try:
            data = json.loads(ACTIVE_PROFILE_FILE.read_text(encoding="utf-8"))
            p = str((data or {}).get("profile") or "")
            if p in PROFILES:
                return p
        except Exception:
            pass
    return "vantage_live"


def set_active_profile(profile: str) -> str:
    if profile not in PROFILES:
        raise ValueError(f"profile tidak dikenal: {profile}")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ACTIVE_PROFILE_FILE.write_text(json.dumps({"profile": profile}, ensure_ascii=False), encoding="utf-8")
    return profile


def profile_db_path(profile: str | None = None) -> Path:
    p = profile or get_active_profile()
    safe = "".join(ch for ch in p if ch.isalnum() or ch in ("-", "_")) or "default"
    return DATA_DIR / f"signal_trader_{safe}.db"


def _find_config_path(profile: str | None = None) -> Path:
    env = os.getenv("ST_CONFIG")
    if env:
        return Path(env)
    prof = profile or get_active_profile()
    meta = PROFILES.get(prof)
    if meta:
        p = ROOT / meta["config"]
        if p.exists():
            return p
    candidates = [
        ROOT / "config" / "mt5_login.yaml",
        Path.cwd() / "config" / "mt5_login.yaml",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def load_settings(path: str | Path | None = None, profile: str | None = None) -> Settings:
    prof = profile or get_active_profile()
    p = Path(path) if path else _find_config_path(prof)
    if not p.exists():
        s = Settings()
        s.profile = prof
        s.profile_label = PROFILES.get(prof, {}).get("label", prof)
        s.config_path = str(p)
        s.app.profile = prof
        return s
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        data = {}
    s = Settings.model_validate(data)
    s.profile = prof
    s.profile_label = PROFILES.get(prof, {}).get("label", prof)
    s.config_path = str(p)
    s.app.profile = prof
    return s
