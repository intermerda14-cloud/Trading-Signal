from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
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
    "news_calendar": Flag("news_calendar", True, "Kalender/news real + lane PRE/NO_TRADE/AFTER + blok daily (aktif otomatis oleh engine; flag ini master ON/OFF)"),
    "news_preposition": Flag("news_preposition", False, "[Rencana/eksperimen] Pre-news plan. MANUAL toggle; belum di-wire ke order. Pakai news_calendar untuk deteksi."),
    "pre_news_trade": Flag("pre_news_trade", False, "[Rencana] Pre-news trade lane. MANUAL toggle; belum di-wire ke order (butuh confirm+risk gate)."),
    "safe_pre_news": Flag("safe_pre_news", False, "[Rencana] Safe pre-news pending stop. MANUAL toggle; belum di-wire ke order (confirm+risk gate)."),
    "after_news_trade": Flag("after_news_trade", False, "[Rencana] After-news trade lane. MANUAL toggle; belum di-wire ke order (tunggu actual+spread normal+konfirmasi)."),
    "ota_update": Flag("ota_update", False, "[Rencana] OTA update. MANUAL toggle; modul update belum dipasang (tidak auto-update)."),
    "health_monitor": Flag("health_monitor", True, "Health monitor"),
    "auto_execution": Flag("auto_execution", True, "Auto-eksekusi (demo dulu; default ON untuk Fase 5)"),
}


class FeatureFlagRegistry:
    def __init__(self) -> None:
        self._flags: Dict[str, Flag] = {k: Flag(**vars(v)) for k, v in DEFAULT_FLAGS.items()}
        self._path = Path(__file__).resolve().parents[2] / 'data' / 'feature_flags.json'
        self._load()

    def _load(self) -> None:
        try:
            if self._path.exists():
                import json
                data = json.loads(self._path.read_text(encoding='utf-8')) or {}
                for k, v in (data.items() if isinstance(data, dict) else []):
                    if k in self._flags and isinstance(v, bool):
                        self._flags[k].enabled = v
            # re-apply invariants
            if self._flags['auto_execution'].enabled:
                self._flags['risk_manager'].enabled = True
                self._flags['risk_manager'].locked = True
            else:
                self._flags['risk_manager'].locked = False
                # risk_manager default stays enabled unless explicitly set false by saved state; respect saved state
        except Exception:
            pass

    def _save(self) -> None:
        try:
            import json
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps({k: f.enabled for k, f in self._flags.items()}, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass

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
        self._save()
        return f


registry = FeatureFlagRegistry()
