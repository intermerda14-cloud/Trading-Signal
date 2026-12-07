from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.services.kill_switch import get_state as ks_get, activate as ks_on, deactivate as ks_off
from app.services.mt5_connector import MT5Connector
from app.services.journal_service import list_trades

logger = logging.getLogger(__name__)

# Commands that mutate/control runtime. Admin-user only.
CONTROL_CMDS = {"/killswitch", "/pause", "/resume"}
# Read-only commands allowed in whitelisted group chats / ask users.
READ_CMDS = {"/status", "/signal", "/posisi", "/news", "/help", "/start", "/id"}
ASK_CMDS = {"/ask"}


def _cfg() -> dict[str, Any]:
    try:
        from app.services.telegram_bot import load_config
        return load_config() or {}
    except Exception:
        return {}


def is_authorized(user_id: int | None, chat_id: int | None, *, command: str = "") -> bool:
    """Authz by command class.
    - control commands: admin_user_ids only (must be a user id).
    - /ask: admin or ask_user_ids (user id) or allowed from configured group? spec: group read+/ask only.
    - read commands: admin users OR messages from whitelisted group_chat_ids.
    Reject normal group members for control.
    """
    cfg = _cfg()
    admins = {int(x) for x in (cfg.get("admin_user_ids") or [])}
    groups = {int(x) for x in (cfg.get("group_chat_ids") or [])}
    ask_users = {int(x) for x in (cfg.get("ask_user_ids") or [])}
    uid = int(user_id) if user_id is not None else None
    cid = int(chat_id) if chat_id is not None else None
    cmd = (command or "").lower().split("@", 1)[0]

    if cmd in CONTROL_CMDS:
        return uid is not None and uid in admins

    if cmd in ASK_CMDS:
        if uid is not None and (uid in admins or uid in ask_users):
            return True
        # allow /ask in whitelisted group (group chat id match) but still a chat-level allow, not control
        return cid is not None and cid in groups

    if cmd in READ_CMDS or cmd == "":
        if uid is not None and uid in admins:
            return True
        return cid is not None and cid in groups

    # unknown command: deny by default
    return False


def _ask_llm_safe(question: str, settings: Settings) -> str:
    try:
        from app.feature_flags import registry
        if not registry.get("llm_layer").enabled:
            return "LLM OFF (flag llm_layer mati). Nyalakan di Settings kalau mau tanya bebas."
        from app.services.llm_service import ask_llm, build_llm_context
        ctx = build_llm_context(settings, extra={"source": "telegram"})
        out = ask_llm(question, settings, ctx)
        if out.get("ok"):
            return str(out.get("text") or "").strip()[:3500]
        return f"LLM error: {out.get('reason', 'unknown')}. Cek config/Omniroute."
    except Exception as e:
        return f"LLM error: {type(e).__name__}"


def handle_command(command: str, args: list[str], settings: Settings, user_id: int | None = None, chat_id: int | None = None) -> str | None:
    cmd = (command or "").lower().split("@", 1)[0]
    if not is_authorized(user_id, chat_id, command=cmd):
        # do not leak command surface
        return None

    if cmd == "/status":
        ks = ks_get()
        return f"STATUS: mode={settings.app.mode} profile={settings.profile} kill_switch={'ON' if ks.active else 'OFF'}"

    if cmd == "/help":
        return "Commands: /status /signal /posisi /news /ask <pertanyaan> | admin: /killswitch on|off /pause /resume"

    if cmd == "/id":
        return f"user_id={user_id} chat_id={chat_id}"

    if cmd == "/killswitch":
        if not args:
            return "Usage: /killswitch on|off"
        action = args[0].lower()
        if action == "on":
            ks_on("manual telegram", by=f"tg:{user_id}")
            return "Kill switch: ON (demo execution blocked)"
        elif action == "off":
            ks_off(by=f"tg:{user_id}")
            return "Kill switch: OFF"
        return "Usage: /killswitch on|off"

    if cmd == "/pause":
        try:
            from app.feature_flags import registry
            registry.set("auto_execution", False)
            return "Auto-execution: PAUSED (OFF)"
        except Exception as e:
            return f"Pause error: {type(e).__name__}"

    if cmd == "/resume":
        try:
            from app.feature_flags import registry
            # do not auto-enable execution blindly in non-demo; only toggle flag
            if str(getattr(settings.app, "mode", "")) == "real":
                return "Ditolak: mode real."
            registry.set("auto_execution", True)
            return "Auto-execution: ON (tetap butuh risk gate + demo mode)"
        except Exception as e:
            return f"Resume error: {type(e).__name__}"

    if cmd == "/signal":
        from app.services.strategy_service import v1_snapshot
        snap = v1_snapshot(settings)
        sc = snap.get("scenario", {})
        st = sc.get("signal_status", "NO_SIGNAL")
        entry = sc.get("plan_a", {}).get("entry")
        sl = sc.get("plan_a", {}).get("sl")
        tp = sc.get("plan_a", {}).get("tp1")
        direction = "BUY" if "LONG" in st else "SELL" if "SHORT" in st else "-"
        return f"SIGNAL: {st} | {direction} entry={entry} sl={sl} tp1={tp} | trend={sc.get('trend')}"

    if cmd == "/posisi":
        try:
            c = MT5Connector(settings.mt5)
            positions = c.positions_safe(settings.mt5.symbol)
            if not positions:
                return "POSISI: kosong"
            lines = [f"POSISI ({len(positions)}):"]
            for p in positions[:10]:
                lines.append(f"- ticket={p.get('ticket')} {p.get('symbol')} vol={p.get('volume')} pnl={p.get('profit')}")
            return "\n".join(lines)
        except Exception as e:
            return f"POSISI error: {type(e).__name__}: {e}"

    if cmd == "/news":
        try:
            from app.feature_flags import registry
            from app.services.news_service import pre_news_decision
            if not registry.get('news_calendar').enabled:
                return "NEWS: flag news_calendar OFF"
            d = pre_news_decision()
            ev = d.get('event') or {}
            return f"NEWS: decision={d.get('decision')} lane={((d.get('lane') or {}).get('lane') if isinstance(d.get('lane'),dict) else d.get('lane'))} dir={d.get('planned_direction')} ev={ev.get('title','-')} t={ev.get('minutes_until','-')}m"
        except Exception as e:
            return f"NEWS error: {type(e).__name__}: {e}"

    if cmd == "/ask":
        if not args:
            return "Usage: /ask <pertanyaan>"
        question = " ".join(args).strip()
        if len(question) > 600:
            question = question[:600]
        return _ask_llm_safe(question, settings)

    # plain text (no command): treat as ask only for authorized ask users/groups
    if not cmd.startswith('/'):
        # only answer if it's from an allowed ask context and not empty noise
        if not is_authorized(user_id, chat_id, command='/ask'):
            return None
        question = (command or '').strip()
        if len(question) < 3:
            return None
        return _ask_llm_safe(question[:600], settings)

    return "Command tidak dikenal. Coba /help"
