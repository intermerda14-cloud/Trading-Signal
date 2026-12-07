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
        self.base_url = f"https://api.telegram.org/bot{token}" if token else ""

    def send_message(self, text: str, parse_mode: str | None = None, *, disable_notification: bool = False) -> dict[str, Any] | None:
        if not self.enabled or not self.token or not self.chat_id:
            logger.info("telegram disabled; message not sent")
            return None
        url = f"{self.base_url}/sendMessage"
        def _post(pm):
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "disable_notification": disable_notification,
            }
            if pm:
                payload["parse_mode"] = pm
            return httpx.post(url, json=payload, timeout=10.0)
        try:
            resp = _post(parse_mode)
            if resp.status_code == 400 and parse_mode:
                resp = _post(None)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"telegram send_message error: {type(e).__name__}")
            return None

    def send_photo(self, photo_path: str | Path, caption: str = "", parse_mode: str = "Markdown") -> dict[str, Any] | None:
        if not self.enabled or not self.token:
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
            logger.error(f"telegram send_photo error: {type(e).__name__}")
            return None

    def get_updates(self, offset: int = 0, timeout: int = 30) -> list[dict[str, Any]]:
        """Long poll updates. offset = last update_id + 1."""
        if not self.enabled or not self.token:
            return []
        url = f"{self.base_url}/getUpdates"
        payload = {"offset": offset, "timeout": timeout, "allowed_updates": ["message"]}
        try:
            resp = httpx.post(url, json=payload, timeout=timeout + 5)
            resp.raise_for_status()
            data = resp.json()
            return data.get("result", [])
        except Exception as e:
            logger.error(f"telegram get_updates error: {type(e).__name__}")
            return []


def _as_int_set(v) -> set[int]:
    out: set[int] = set()
    if v is None:
        return out
    if isinstance(v, (int, float)):
        return {int(v)}
    if isinstance(v, str):
        v = [x.strip() for x in v.split(',') if x.strip()]
    if isinstance(v, (list, tuple, set)):
        for x in v:
            try:
                out.add(int(x))
            except Exception:
                pass
    return out


def load_config() -> dict[str, Any]:
    root = Path(__file__).resolve().parents[4]
    # prefer config/telegram.yaml (local), then legacy config/telegram.json, then reference
    cfg: dict[str, Any] = {"enabled": False}
    y = root / "config" / "telegram.yaml"
    j = root / "config" / "telegram.json"
    ref = Path(r"D:\raipi\BTCXAU-AN\data\telegram.json")
    try:
        if y.exists():
            import yaml
            raw = yaml.safe_load(y.read_text(encoding="utf-8")) or {}
            if isinstance(raw, dict):
                cfg = dict(raw)
        elif j.exists():
            cfg = json.loads(j.read_text(encoding="utf-8"))
        elif ref.exists():
            cfg = json.loads(ref.read_text(encoding="utf-8"))
    except Exception:
        cfg = {"enabled": False}

    # normalize
    token = str(cfg.get("bot_token") or cfg.get("token") or "")
    # primary chat for outbound notifications
    chat_id = cfg.get("chat_id")
    group_ids = _as_int_set(cfg.get("group_chat_ids"))
    if not chat_id and group_ids:
        chat_id = next(iter(group_ids))
    if chat_id is None:
        chat_id = ""
    enabled = bool(cfg.get("enabled", False)) and bool(token) and bool(str(chat_id).strip())

    admin_ids = _as_int_set(cfg.get("admin_user_ids"))
    ask_ids = _as_int_set(cfg.get("ask_user_ids"))
    # backward compat: old config with only chat_id/token enabled has no explicit admin list.
    # SAFE DEFAULT: do NOT treat group chat id as admin. Control commands disabled until admin_user_ids set.
    # ask_ids empty => no /ask from arbitrary users; group ask still allowed via group_chat_ids match.
    # (prevents normal group members from gaining control on legacy config)
    _ = _as_int_set(cfg.get("whitelist_ids"))  # ignored for control

    return {
        "enabled": enabled,
        "token": token,
        "chat_id": str(chat_id),
        "group_chat_ids": sorted(group_ids) or ([int(chat_id)] if str(chat_id).lstrip('-').isdigit() else []),
        "admin_user_ids": sorted(admin_ids),
        "ask_user_ids": sorted(ask_ids),
        "raw": cfg,
    }


def get_bot() -> TelegramBot:
    cfg = load_config()
    return TelegramBot(
        token=cfg.get("token", ""),
        chat_id=str(cfg.get("chat_id", "")),
        enabled=bool(cfg.get("enabled", False)),
    )


def _fmt_num(v):
    try:
        return f"{float(v):.2f}".rstrip('0').rstrip('.')
    except Exception:
        return str(v)


def send_signal_alert(signal: dict[str, Any], scenario: dict[str, Any], *, settings=None, risk: dict[str, Any] | None = None) -> None:
    bot = get_bot()
    if not bot.enabled:
        return
    arah = signal.get("arah", "NONE")
    entry = signal.get("entry", 0)
    plan = scenario.get("plan_a", {}) or {}
    sl = plan.get("sl", 0)
    tp1 = plan.get("tp1", 0)
    rr_net = signal.get("rr_net", plan.get("rr_net", 0))
    spread_tier = plan.get("spread_tier", "")
    symbol = scenario.get("symbol", "XAUUSD")
    status = scenario.get("signal_status", "")
    profile = getattr(settings, "profile", "-") if settings else "-"
    mode = getattr(settings.app, "mode", "-") if settings and getattr(settings, "app", None) else "-"

    lines = [
        "SIGNAL XAUUSD (v1 Plan A)",
        f"Symbol: {symbol} | Profile: {profile} | Mode: {mode}",
        f"Arah: {arah} | Status: {status}",
        f"Entry: {_fmt_num(entry)} | SL: {_fmt_num(sl)} | TP1: {_fmt_num(tp1)}",
        f"RR net: {rr_net} | Spread: {spread_tier}",
        f"Trend: {scenario.get('trend','-')}",
        f"Trigger: {scenario.get('trigger','-')}",
    ]
    if risk:
        lines.append(f"Risk: allowed={risk.get('allowed')} lot={risk.get('lot')} eff_risk={risk.get('effective_risk_pct')}%")
        if risk.get("news_warning"):
            lines.append(f"News gate: {risk.get('news_warning')}")

    # optional LLM note (quality/risk/wait) - never changes numbers
    if settings is not None:
        try:
            from app.services.llm_service import explain_for_telegram
            note = explain_for_telegram(
                settings,
                purpose="signal_note",
                question="Beri catatan kualitas untuk sinyal ini. Jangan ubah angka. Fokus risiko dan konfirmasi yang ditunggu.",
                extra={"signal": signal, "scenario": {"symbol": symbol, "status": status, "trend": scenario.get("trend"), "trigger": scenario.get("trigger"), "plan_a": plan}, "risk": risk or {}},
            )
            if note:
                lines.append("")
                lines.append("Catatan LLM (info saja):")
                lines.append(note)
        except Exception:
            pass

    lines.append("")
    lines.append("Bukan ajakan eksekusi. Cek risk/mode sebelum aksi.")
    bot.send_message("\n".join(lines), parse_mode=None)


def process_incoming_commands(settings) -> None:
    """Poll Telegram updates dan process command."""
    from app.services.telegram_handler import handle_command
    bot = get_bot()
    if not bot.enabled:
        return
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
        msg = upd.get("message") or upd.get("edited_message")
        if not msg:
            if upd_id >= offset:
                offset = upd_id + 1
            continue
        text = (msg.get("text") or "").strip()
        if not text:
            if upd_id >= offset:
                offset = upd_id + 1
            continue
        parts = text.split()
        cmd = parts[0]
        args = parts[1:] if len(parts) > 1 else []
        if cmd.startswith('/') and '@' in cmd:
            cmd = cmd.split('@', 1)[0]
        user_id = msg.get("from", {}).get("id")
        chat_id = msg.get("chat", {}).get("id")
        reply = handle_command(cmd, args, settings, user_id, chat_id)
        if reply:
            bot.send_message(reply)
        if upd_id >= offset:
            offset = upd_id + 1

    offset_file.write_text(str(offset))


def send_news_plan_alert(decision: dict[str, Any], *, settings=None) -> None:
    bot = get_bot()
    if not bot.enabled:
        return
    ev = decision.get('event') or {}
    lane = (decision.get('lane') or {}).get('lane') if isinstance(decision.get('lane'), dict) else decision.get('lane')
    lines = [
        "NEWS PLAN (info)",
        f"Lane: {lane} | Decision: {decision.get('decision')}",
        f"Event: {ev.get('title','-')} | Impact: {ev.get('impact','-')}",
        f"Time UTC: {ev.get('time_utc','-')} | Minutes: {ev.get('minutes_until','-')}",
        f"F: {ev.get('forecast','-')} P: {ev.get('previous','-')} A: {ev.get('actual','-')}",
        f"Plan: {decision.get('planned_direction','NONE')} | blocked_daily={decision.get('daily_blocked')}",
    ]
    reasons = decision.get('gate_reasons') or []
    if reasons:
        lines.append("Gate:")
        for r in reasons[:5]:
            lines.append(f"- {r}")
    if settings is not None:
        try:
            from app.services.llm_service import explain_for_telegram
            note = explain_for_telegram(settings, purpose='telegram', question='Ringkas rencana news ini dan apa yang harus ditunggu. Jangan beri angka entry/SL/TP.', extra={'news_decision': decision})
            if note:
                lines += ["", "Catatan LLM (info saja):", note]
        except Exception:
            pass
    lines += ["", "Bukan ajakan eksekusi. Tunggu konfirmasi + risk gate."]
    bot.send_message("\n".join(lines), parse_mode=None)


def send_risk_block_alert(reason: str, *, settings=None, context: dict[str, Any] | None = None) -> None:
    bot = get_bot()
    if not bot.enabled:
        return
    lines = ["RISK BLOCK", f"Reason: {reason}"]
    if context:
        for k in ("symbol","profile","mode","lane","decision"):
            if context.get(k) is not None:
                lines.append(f"{k}: {context.get(k)}")
    if settings is not None:
        try:
            from app.services.llm_service import explain_for_telegram
            note = explain_for_telegram(settings, purpose='telegram', question='Jelaskan singkat kenapa diblok dan apa yang ditunggu.', extra={'block_reason': reason, 'context': context or {}})
            if note:
                lines += ["", "Catatan LLM (info saja):", note]
        except Exception:
            pass
    bot.send_message("\n".join(lines), parse_mode=None)
