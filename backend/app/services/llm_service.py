from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Any

import httpx

from app.config import Settings

log = logging.getLogger(__name__)

# circuit breaker: 3 fails -> open 60s
_CB_FAILS = 0
_CB_OPEN_UNTIL = 0.0
_CB_LOCK = __import__('threading').Lock()


def _cb_allow() -> tuple[bool, str | None]:
    with _CB_LOCK:
        global _CB_OPEN_UNTIL
        if time.time() < _CB_OPEN_UNTIL:
            return False, f"circuit_open_until={int(_CB_OPEN_UNTIL)}"
    return True, None


def _cb_record(ok: bool) -> None:
    global _CB_FAILS, _CB_OPEN_UNTIL
    with _CB_LOCK:
        if ok:
            _CB_FAILS = 0
            return
        _CB_FAILS += 1
        if _CB_FAILS >= 3:
            _CB_OPEN_UNTIL = time.time() + 60
            _CB_FAILS = 0


def _cb_reset_for_test() -> None:
    global _CB_FAILS, _CB_OPEN_UNTIL
    with _CB_LOCK:
        _CB_FAILS = 0
        _CB_OPEN_UNTIL = 0.0


def _safe_snapshot(snap: dict[str, Any]) -> dict[str, Any]:
    sc = (snap or {}).get("scenario") or {}
    sig = (snap or {}).get("signal")
    plan = sc.get("plan_a") or {}
    return {
        "symbol": sc.get("symbol"),
        "timeframe": sc.get("timeframe"),
        "price": sc.get("price"),
        "trend": sc.get("trend"),
        "signal_status": sc.get("signal_status"),
        "warning": sc.get("warning"),
        "news_status": sc.get("news_status"),
        "news_warning": sc.get("news_warning"),
        "plan_a": {"order": plan.get("order"), "entry": plan.get("entry"), "sl": plan.get("sl"), "tp1": plan.get("tp1"), "rr_net": plan.get("rr_net"), "spread_tier": plan.get("spread_tier")},
        "signal": sig,
    }


def _build_prompt(question: str, context: dict[str, Any], *, purpose: str = "chat") -> str:
    purpose_rule = {
        "chat": "Jawab pertanyaan user secara langsung.",
        "signal_note": "Beri catatan kualitas sinyal/rencana. Fokus: kenapa valid/tertahan, risiko, apa yang ditunggu.",
        "telegram": "Tulis ringkas untuk notifikasi Telegram.",
    }.get(purpose, "Jawab pertanyaan user secara langsung.")
    return (
        "Kamu asisten trading XAUUSD. Jawab singkat, jelas, bahasa Indonesia.\n"
        "ATURAN KERAS:\n"
        "- Jangan memberi angka entry/SL/TP baru.\n"
        "- Jangan menyuruh eksekusi/buy/sell sekarang.\n"
        "- Jangan klaim pasti/profit.\n"
        "- Jangan mengarang data; pakai hanya KONTEKS JSON. Jika data kurang, tulis 'data kurang: ...'.\n"
        "- Untuk analisa news/fundamental: pakai field news/events/headlines/market_context. Sebut nama event, tanggal/waktu (jika ada), forecast/previous/actual (jika ada).\n"
        "- Untuk analisa teknikal: pakai snapshot (trend, signal_status, warning, plan_a/spread/news_warning). Jangan tambah angka baru.\n"
        "- Pengaruh ke XAUUSD: jelaskan arah risiko (bullish/bearish/volatile/tidak pasti) dan pemicunya; jangan prediksi pasti.\n"
        f"- Tugas: {purpose_rule}\n\n"
        "FORMAT:\n"
        "- Maks 8-10 baris, bullet '- '.\n"
        "- Jika user minta analisa news/fomc/fundamental+teknikal, pakai bullet: Fundamental/News, Teknikal, Pengaruh ke XAUUSD, Risiko utama, Yang ditunggu.\n"
        "- Jika bukan pertanyaan news, pakai: Kondisi, Risiko utama, Yang ditunggu (+ Catatan bila perlu).\n\n"
        f"PERTANYAAN USER:\n{question}\n\n"
        f"KONTEKS JSON:\n{json.dumps(context, ensure_ascii=False, default=str)}\n"
    )


def _ask_llm_once(question: str, settings: Settings, context: dict[str, Any], *, purpose: str = "chat") -> dict[str, Any]:
    """One LLM call. Timeout hard-capped at 8s."""
    llm_cfg = {}
    try:
        from pathlib import Path
        from app.config import _find_config_path, ROOT, yaml
        for pth in [ROOT / 'config' / 'llm.yaml', _find_config_path()]:
            if pth and Path(pth).exists():
                raw = yaml.safe_load(Path(pth).read_text(encoding='utf-8')) or {}
                if isinstance(raw, dict) and isinstance(raw.get('llm'), dict):
                    llm_cfg = raw['llm']
                    break
    except Exception:
        pass

    provider = str(llm_cfg.get('provider') or 'ollama').lower()
    model = str(llm_cfg.get('model') or 'qwen2.5:3b')
    timeout = min(float(llm_cfg.get('timeout_seconds') or 8), 8.0)
    base = str(llm_cfg.get('base_url') or 'http://127.0.0.1:11434')
    prompt = _build_prompt(question, context, purpose=purpose)

    if provider == 'ollama':
        url = base.rstrip('/') + '/api/generate'
        resp = httpx.post(url, json={"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0.2}}, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        text = str(data.get('response') or '').strip()
    elif provider == 'openai_compatible':
        url = base.rstrip('/') + '/v1/chat/completions'
        headers = {}
        api_key = str(llm_cfg.get('api_key') or '')
        if api_key:
            headers['Authorization'] = f'Bearer {api_key}'
        resp = httpx.post(url, headers=headers, json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2}, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        text = str((((data.get('choices') or [{}])[0]).get('message') or {}).get('content') or '').strip()
    else:
        return {"ok": False, "enabled": True, "reason": f"provider tidak didukung: {provider}"}
    if not text:
        return {"ok": False, "enabled": True, "reason": "LLM balasan kosong"}
    return {"ok": True, "enabled": True, "provider": provider, "model": model, "text": text, "disclaimer": "Info saja. Bukan sinyal/eksekusi."}


LLM_HARD_TIMEOUT_S = 8.5

def ask_llm(question: str, settings: Settings, context: dict[str, Any], *, purpose: str = "chat") -> dict[str, Any]:
    """Optional LLM explainer. Never a trade decision source. Runs in separate thread, 8s hard timeout, circuit breaker."""
    from app.feature_flags import registry
    if not registry.get("llm_layer").enabled:
        return {"ok": False, "enabled": False, "reason": "flag llm_layer OFF"}

    ok_cb, cb_reason = _cb_allow()
    if not ok_cb:
        return {"ok": False, "enabled": True, "reason": f"llm_circuit_open ({cb_reason})"}

    ex = ThreadPoolExecutor(max_workers=1)
    fut = ex.submit(_ask_llm_once, question, settings, context, purpose=purpose)
    try:
        res = fut.result(timeout=LLM_HARD_TIMEOUT_S)
        _cb_record(bool(res.get("ok")))
        return res
    except FuturesTimeout:
        _cb_record(False)
        return {"ok": False, "enabled": True, "reason": "timeout_8s"}
    except Exception as e:
        _cb_record(False)
        return {"ok": False, "enabled": True, "reason": f"{type(e).__name__}: {e}"}
    finally:
        ex.shutdown(wait=False, cancel_futures=True)

def _compact_event(ev: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(ev, dict):
        return None
    keep = ("time_utc","title","currency","impact","forecast","previous","actual","minutes_until","xauusd_tag","source")
    out = {k: ev.get(k) for k in keep if ev.get(k) is not None}
    return out or None


def build_llm_context(settings: Settings, *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    # Small, safe context for LLM. No secrets, no new trade numbers.
    from app.feature_flags import registry
    from app.services.strategy_service import v1_snapshot
    from app.services.news_service import pre_news_decision, news_lane_state, upcoming, market_context

    snap = v1_snapshot(settings)
    news = pre_news_decision() if registry.get("news_calendar").enabled else {"enabled": False}
    lane = news_lane_state() if registry.get("news_calendar").enabled else {"lane": "DAILY"}
    events = upcoming(limit=8, impact='HIGH') if registry.get("news_calendar").enabled else []
    ctx = {
        "profile": settings.profile,
        "mode": settings.app.mode,
        "symbol": settings.mt5.symbol,
        "snapshot": _safe_snapshot(snap),
        "news": {
            "decision": news.get("decision"),
            "planned_direction": news.get("planned_direction"),
            "daily_blocked": news.get("daily_blocked"),
            "lane": (news.get("lane") or {}).get("lane") if isinstance(news.get("lane"), dict) else news.get("lane") or lane.get("lane"),
            "gate_reasons": (news.get("gate_reasons") or [])[:5],
            "event": _compact_event(news.get("event") if isinstance(news.get("event"), dict) else None),
            "pre_release_lean": news.get("pre_release_lean"),
            "fundamental_bias": news.get("fundamental_bias"),
            "fundamental_reason": news.get("fundamental_reason"),
            "pre_release_reason": news.get("pre_release_reason"),
        },
        "events_upcoming_high": [_compact_event(e) for e in events[:8] if isinstance(e, dict)],
        "market_context": {},
        "flags": {
            "news_calendar": registry.get("news_calendar").enabled,
            "pre_news_trade": registry.get("pre_news_trade").enabled,
            "safe_pre_news": registry.get("safe_pre_news").enabled,
            "after_news_trade": registry.get("after_news_trade").enabled,
            "auto_execution": registry.get("auto_execution").enabled,
            "llm_layer": registry.get("llm_layer").enabled,
        },
    }
    try:
        mc = market_context() or {}
        items = mc.get("items") or mc.get("headlines") or []
        # keep only safe compact context
        ctx["market_context"] = {
            "error": mc.get("error"),
            "headlines": [
                {"title": (it.get("title") if isinstance(it, dict) else str(it)), "published": (it.get("published") if isinstance(it, dict) else None), "source": (it.get("source") if isinstance(it, dict) else None)}
                for it in items[:8]
            ],
            "xauusd_bias_hint": mc.get("xauusd_bias_hint"),
            "notes": mc.get("notes"),
        }
    except Exception:
        pass
    if extra:
        ctx["extra"] = extra
    return ctx


def explain_for_telegram(settings: Settings, *, question: str, purpose: str = "telegram", extra: dict[str, Any] | None = None) -> str | None:
    # Return short LLM note or None when unavailable/off.
    try:
        from app.feature_flags import registry
        if not registry.get("llm_layer").enabled:
            return None
        ctx = build_llm_context(settings, extra=extra)
        res = ask_llm(question, settings, ctx, purpose=purpose)
        if not res.get("ok"):
            return None
        text = str(res.get("text") or "").strip()
        # hard cap for Telegram readability
        lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
        return "\n".join(lines[:7])[:1200] or None
    except Exception:
        return None
