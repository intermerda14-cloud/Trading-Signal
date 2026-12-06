"""Telegram notify (MVP). Token/chat_id dari config/telegram.yaml (local, ignored)."""
from __future__ import annotations
from pathlib import Path
import json, urllib.request, urllib.error

def _cfg_path() -> Path:
    here = Path(__file__).resolve()
    for p in [here.parents[3] / "config" / "telegram.yaml", Path.cwd() / "config" / "telegram.yaml"]:
        if p.exists():
            return p
    return here.parents[3] / "config" / "telegram.yaml"

def load() -> dict:
    p = _cfg_path()
    if not p.exists():
        return {"enabled": False, "token": "", "chat_id": ""}
    # minimal yaml parse (flat key: value)
    out: dict = {"enabled": False, "token": "", "chat_id": ""}
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip().strip('"').strip("'")
        if k.strip() == "enabled":
            out["enabled"] = v.lower() == "true"
        elif k.strip() in ("token", "chat_id"):
            out[k.strip()] = v
    return out

def status() -> dict:
    c = load()
    tok = c.get("token", "")
    return {
        "enabled": bool(c.get("enabled")),
        "token_set": bool(tok),
        "chat_id_set": bool(c.get("chat_id")),
        "token_masked": (tok[:6] + "..." + tok[-4:]) if len(tok) > 12 else "",
        "chat_id": c.get("chat_id", ""),
        "config_path": str(_cfg_path()),
    }

def send(text: str, force: bool = False) -> tuple[bool, str]:
    c = load()
    if not force and not c.get("enabled"):
        return False, "Telegram nonaktif"
    tok = (c.get("token") or "").strip()
    chat = (c.get("chat_id") or "").strip()
    if not tok or not chat:
        return False, "token/chat_id kosong"
    if ":" not in tok:
        return False, "format token salah"
    url = f"https://api.telegram.org/bot{tok}/sendMessage"
    body = json.dumps({"chat_id": chat, "text": text, "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except Exception:
        return False, "gagal terhubung ke Telegram"
    if not payload.get("ok"):
        return False, "Telegram menolak request"
    return True, "terkirim"
