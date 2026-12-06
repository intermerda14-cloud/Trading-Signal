from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class TelegramBot:
    def __init__(self, token: str, chat_id: str, enabled: bool = True):
        self.token = token
        self.chat_id = chat_id
        self.enabled = enabled
        self.base_url = f"https://api.telegram.org/bot{token}"

    def send_message(self, text: str, parse_mode: str = "Markdown", *, disable_notification: bool = False) -> dict[str, Any] | None:
        if not self.enabled:
            logger.info("telegram disabled; message not sent")
            return None
        url = f"{self.base_url}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_notification": disable_notification,
        }
        try:
            resp = httpx.post(url, json=payload, timeout=10.0)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"telegram send_message error: {type(e).__name__}: {e}")
            return None

    def send_photo(self, photo_path: str | Path, caption: str = "", parse_mode: str = "Markdown") -> dict[str, Any] | None:
        if not self.enabled:
            return None
        url = f"{self.base_url}/sendPhoto"
        try:
            with open(photo_path, "rb") as f:
                files = {"photo": f}
                data = {"chat_id": self.chat_id, "caption": caption, "parse_mode": parse_mode}
                resp = httpx.post(url, data=data, files=files, timeout=20.0)
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            logger.error(f"telegram send_photo error: {type(e).__name__}: {e}")
            return None

    def get_updates(self, offset: int = 0, timeout: int = 30) -> list[dict[str, Any]]:
        """Long poll updates. offset = last update_id + 1."""
        if not self.enabled:
            return []
        url = f"{self.base_url}/getUpdates"
        payload = {"offset": offset, "timeout": timeout, "allowed_updates": ["message"]}
        try:
            resp = httpx.post(url, json=payload, timeout=timeout + 5)
            resp.raise_for_status()
            data = resp.json()
            return data.get("result", [])
        except Exception as e:
            logger.error(f"telegram get_updates error: {type(e).__name__}: {e}")
            return []


def load_config() -> dict[str, Any]:
    # PRD: kredensial harus di Windows Credential Manager (M6, M1); untuk MVP sekarang baca dari file (nanti hardening)
    p = Path(__file__).resolve().parents[4] / "config" / "telegram.json"
    if not p.exists():
        # fallback: check BTCXAU-AN location (referensi)
        p_ref = Path(r"D:\raipi\BTCXAU-AN\data\telegram.json")
        if p_ref.exists():
            p = p_ref
        else:
            return {"enabled": False}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"enabled": False}


def get_bot() -> TelegramBot:
    cfg = load_config()
    return TelegramBot(
        token=cfg.get("token", ""),
        chat_id=str(cfg.get("chat_id", "")),
        enabled=bool(cfg.get("enabled", False)),
    )


def send_signal_alert(signal: dict[str, Any], scenario: dict[str, Any]) -> None:
    bot = get_bot()
    if not bot.enabled:
        return
    arah = signal.get("arah", "NONE")
    entry = float(signal.get("entry", 0))
    sl = scenario.get("plan_a", {}).get("sl", 0)
    tp1 = scenario.get("plan_a", {}).get("tp1", 0)
    rr_net = signal.get("rr_net", 0)
    spread_tier = scenario.get("plan_a", {}).get("spread_tier", "")
    trigger = scenario.get("trigger", "")
    trend = scenario.get("trend", "")
    symbol = scenario.get("symbol", "XAUUSD")

    text = f"""🔔 *Sinyal v1 (Plan A)*

Symbol: `{symbol}`
Arah: *{arah}*
Entry: `{entry}`
SL: `{sl}`
TP1: `{tp1}`
RR net: `{rr_net}`
Spread tier: {spread_tier}

Trend: {trend}
Trigger: {trigger}

Status: {scenario.get("signal_status", "")}
"""
    bot.send_message(text)


def process_incoming_commands(settings) -> None:
    """Poll Telegram updates dan process command. Dipanggil dari scheduler loop (nanti)."""
    from app.services.telegram_handler import handle_command
    bot = get_bot()
    if not bot.enabled:
        return
    # read last offset from state (simple file-based offset tracker MVP)
    offset_file = Path(__file__).resolve().parents[4] / "data" / "telegram_offset.txt"
    offset_file.parent.mkdir(exist_ok=True)
    offset = 0
    if offset_file.exists():
        try:
            offset = int(offset_file.read_text().strip())
        except Exception:
            pass

    updates = bot.get_updates(offset=offset, timeout=10)
    if not updates:
        return

    for upd in updates:
        upd_id = upd.get("update_id", 0)
        msg = upd.get("message")
        if not msg:
            continue
        text = msg.get("text", "").strip()
        if not text.startswith("/"):
            continue
        parts = text.split()
        cmd = parts[0]
        args = parts[1:]
        user_id = msg.get("from", {}).get("id")
        chat_id = msg.get("chat", {}).get("id")
        reply = handle_command(cmd, args, settings, user_id, chat_id)
        bot.send_message(reply)
        # update offset
        if upd_id >= offset:
            offset = upd_id + 1

    offset_file.write_text(str(offset))
