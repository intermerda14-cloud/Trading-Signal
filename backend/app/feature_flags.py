from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class Flag:
    key: str
    enabled: bool
    description: str
    locked: bool = False  # locked True = cannot be turned off while dependency active


DEFAULT_FLAGS: Dict[str, Flag] = {
    "mt5_connector": Flag("mt5_connector", True, "Koneksi MT5 (data/eksekusi)"),
    "signal_engine_v1": Flag("signal_engine_v1", True, "Mesin sinyal v1 (Plan A)"),
    "replay_parity": Flag("replay_parity", True, "Harness replay parity & tes kausal"),
    "risk_manager": Flag("risk_manager", True, "Risk manager & kill switch", locked=True),
    "journal": Flag("journal", True, "Jurnal otomatis"),
    "telegram_bot": Flag("telegram_bot", False, "Bot Telegram"),
    "dashboard": Flag("dashboard", True, "Dashboard Windows"),
    "llm_layer": Flag("llm_layer", False, "Lapisan LLM (opsional, OFF default)"),
    "news_calendar": Flag("news_calendar", False, "Kalender/news (info saja)"),
    "ota_update": Flag("ota_update", False, "OTA update"),
    "health_monitor": Flag("health_monitor", True, "Health monitor"),
    "auto_execution": Flag("auto_execution", False, "Auto-eksekusi (demo dulu)"),
}


class FeatureFlagRegistry:
    def __init__(self) -> None:
        self._flags: Dict[str, Flag] = {k: Flag(**vars(v)) for k, v in DEFAULT_FLAGS.items()}

    def list(self) -> list[dict]:
        return [vars(f) for f in self._flags.values()]

    def get(self, key: str) -> Flag:
        if key not in self._flags:
            raise KeyError(key)
        return self._flags[key]

    def set(self, key: str, enabled: bool) -> Flag:
        f = self.get(key)
        # dependency rule: risk_manager locked ON while auto_execution active
        if key == "risk_manager" and (not enabled) and self._flags["auto_execution"].enabled:
            raise ValueError("risk_manager terkunci ON saat auto_execution aktif")
        if key == "auto_execution" and enabled:
            self._flags["risk_manager"].enabled = True
            self._flags["risk_manager"].locked = True
        if key == "auto_execution" and (not enabled):
            self._flags["risk_manager"].locked = True  # tetap ON by default, but unlockable by policy; keep safe
            # keep risk_manager enabled; locked flag remains but semantically tied to auto-exec
            self._flags["risk_manager"].locked = False
        f.enabled = enabled
        # enforce locked invariant
        if f.locked and not f.enabled:
            f.enabled = True
        return f


registry = FeatureFlagRegistry()
