from __future__ import annotations

"""Economic calendar (real fetch) + pre-news bias analysis.

Sources (real):
- ForexFactory weekly/month JSON feeds (nfs.faireconomy.media) - schedule/forecast/previous/actual.
- Google News RSS (news.google.com/rss) - recent XAUUSD/USD/geopolitics headlines (real, public).
- Manual fallback: config/news_calendar.yaml.

No hallucinated numbers. Bias is rule-based context, NOT guaranteed direction.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import json
import logging
import threading
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import re

import yaml

log = logging.getLogger(__name__)

FF_THIS_WEEK = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FF_NEXT_WEEK = "https://nfs.faireconomy.media/ff_calendar_nextweek.json"  # may 404 sometimes
FF_THIS_MONTH = "https://nfs.faireconomy.media/ff_calendar_thismonth.json"  # extra coverage
GNEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

_XAUUSD_HIGH_KEYWORDS = {
    "consumer price index": "CPI",
    "cpi": "CPI",
    "non-farm employment change": "NFP",
    "nonfarm payroll": "NFP",
    "unemployment rate": "NFP",
    "federal funds rate": "FOMC",
    "fomc statement": "FOMC",
    "fomc press conference": "FOMC",
    "fomc economic projections": "FOMC",
    "fomc meeting minutes": "FOMC",
    "core pce price index": "PCE",
    "pce price index": "PCE",
    "gdp": "GDP",
    "retail sales": "Retail Sales",
    "ism manufacturing pmi": "ISM",
    "ism services pmi": "ISM",
    "employment cost index": "ECI",
    "jolts job openings": "JOLTS",
    "unemployment claims": "Claims",
    "ppi": "PPI",
    "fed chair": "Fed",
    "powell speaks": "Fed",
}

_cache: dict[str, Any] = {"ts": None, "events": [], "source": None, "error": None}
_headline_cache: dict[str, Any] = {"ts": None, "items": [], "error": None}
_lock = threading.Lock()
_CACHE_TTL = timedelta(minutes=10)
_HEADLINE_TTL = timedelta(minutes=15)
_DISK_CACHE = Path(__file__).resolve().parents[3] / 'data' / 'news_calendar_cache.json'
_DISK_CACHE_MAX_AGE = timedelta(hours=24)


def _load_disk_cache() -> None:
    try:
        if not _DISK_CACHE.exists():
            return
        raw = json.loads(_DISK_CACHE.read_text(encoding='utf-8'))
        ts = _parse_time(raw.get('ts'))
        if not ts or (datetime.now(timezone.utc) - ts) > _DISK_CACHE_MAX_AGE:
            return
        with _lock:
            if not _cache.get('events'):
                _cache['ts'] = ts
                _cache['events'] = raw.get('events') or []
                _cache['source'] = raw.get('source')
                _cache['error'] = raw.get('error')
    except Exception:
        pass


def _save_disk_cache() -> None:
    try:
        _DISK_CACHE.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            payload = {'ts': (_cache.get('ts').isoformat().replace('+00:00','Z') if isinstance(_cache.get('ts'), datetime) else None), 'events': _cache.get('events') or [], 'source': _cache.get('source'), 'error': _cache.get('error')}
        _DISK_CACHE.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    except Exception:
        pass


def _path() -> Path:
    here = Path(__file__).resolve()
    return here.parents[3] / "config" / "news_calendar.yaml"


def _parse_time(raw: Any) -> datetime | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        t = raw
    else:
        try:
            t = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def _manual_events(now: datetime) -> list[dict[str, Any]]:
    p = _path()
    if not p.exists():
        return []
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return []
    events = data.get("events") if isinstance(data, dict) else None
    if not isinstance(events, list):
        return []
    out: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        t = _parse_time(ev.get("time_utc") or ev.get("time"))
        if not t or t < now - timedelta(hours=6):
            continue
        out.append({
            "title": str(ev.get("title") or "Event"),
            "currency": str(ev.get("currency") or "").upper(),
            "impact": str(ev.get("impact") or "low").lower(),
            "time_utc": t.isoformat().replace("+00:00", "Z"),
            "forecast": ev.get("forecast"),
            "previous": ev.get("previous"),
            "actual": ev.get("actual"),
            "source": "manual",
        })
    return out


def _fetch_json(url: str, timeout: int = 12) -> list[dict[str, Any]]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SignalTrader/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec - fixed public feed URL
            raw = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        # keep old cache usable by caller; surface error
        raise
    data = json.loads(raw)
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def _xauusd_tag(title: str, currency: str, impact: str) -> str | None:
    if currency.upper() != "USD":
        return None
    imp = impact.lower()
    tl = title.lower()
    for k, tag in _XAUUSD_HIGH_KEYWORDS.items():
        if k in tl:
            return tag
    if imp == "high":
        return "USD-High"
    return None


def _normalize_ff(items: list[dict[str, Any]], now: datetime, source_name: str = "forexfactory") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for ev in items:
        t = _parse_time(ev.get("date") or ev.get("time_utc"))
        if not t or t < now - timedelta(hours=12) or t > now + timedelta(days=21):
            continue
        title = str(ev.get("title") or "Event")
        currency = str(ev.get("country") or ev.get("currency") or "").upper()
        impact = str(ev.get("impact") or "Low").lower()
        tag = _xauusd_tag(title, currency, impact)
        out.append({
            "title": title,
            "currency": currency,
            "impact": impact,
            "time_utc": t.isoformat().replace("+00:00", "Z"),
            "forecast": ev.get("forecast"),
            "previous": ev.get("previous"),
            "actual": ev.get("actual"),
            "source": source_name,
            "xauusd_relevant": bool(tag),
            "xauusd_tag": tag,
        })
    return out


def _merge_events(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for group in groups:
        for ev in group:
            k = (str(ev.get("time_utc")), str(ev.get("currency")), str(ev.get("title")).lower())
            if k in seen:
                continue
            seen.add(k)
            out.append(ev)
    out.sort(key=lambda x: str(x.get("time_utc") or ""))
    return out


def refresh(force: bool = False) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    _load_disk_cache()
    with _lock:
        ts = _cache.get("ts")
        if not force and isinstance(ts, datetime) and now - ts < _CACHE_TTL:
            return {"ok": True, "cached": True, "count": len(_cache.get("events") or []), "source": _cache.get("source"), "error": _cache.get("error"), "stale": False}
    events: list[dict[str, Any]] = []
    errors: list[str] = []
    for name, url in (("ff_thisweek", FF_THIS_WEEK), ("ff_thismonth", FF_THIS_MONTH), ("ff_nextweek", FF_NEXT_WEEK)):
        try:
            events.extend(_normalize_ff(_fetch_json(url), now, source_name="forexfactory"))
        except Exception as e:
            errors.append(f"{name}:{type(e).__name__}")
    manual = _manual_events(now)
    merged = _merge_events(events, manual)
    source = "forexfactory" if events else ("manual" if manual else "none")
    if events and manual:
        source = "forexfactory+manual"
    with _lock:
        prev = list(_cache.get("events") or [])
    # keep stale cache on total fetch failure (rate limit/down)
    if not merged and prev:
        err = ";".join(errors) if errors else None
        with _lock:
            _cache["ts"] = now
            _cache["error"] = err
        log.warning("news refresh failed; keep stale cache count=%s err=%s", len(prev), err)
        return {"ok": False, "cached": True, "stale": True, "count": len(prev), "source": _cache.get("source"), "error": err}
    err = ";".join(errors) if (errors and not merged) else None
    if errors and merged:
        log.info("news calendar partial refresh errors ignored count=%s err=%s", len(merged), ";".join(errors))
    with _lock:
        _cache["ts"] = now
        _cache["events"] = merged
        _cache["source"] = source
        _cache["error"] = err
    _save_disk_cache()
    log.info("news calendar refresh count=%s source=%s err=%s", len(merged), source, err)
    return {"ok": True, "cached": False, "count": len(merged), "source": source, "error": err}


def _load_events(now: datetime) -> list[dict[str, Any]]:
    _load_disk_cache()
    refresh(force=False)
    with _lock:
        events = list(_cache.get("events") or [])
    out = []
    for ev in events:
        t = _parse_time(ev.get("time_utc"))
        if not t or t < now - timedelta(hours=12):
            continue
        out.append(ev)
    return out


def upcoming(limit: int = 10, now: datetime | None = None, *, impact: str | None = None, currency: str | None = None, xauusd_only: bool = False) -> list[dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    items = _load_events(now)
    out: list[dict[str, Any]] = []
    for ev in items:
        t = _parse_time(ev.get("time_utc"))
        if not t or t < now:
            continue
        if impact and str(ev.get("impact", "")).lower() != impact.lower():
            continue
        if currency and str(ev.get("currency", "")).upper() != currency.upper():
            continue
        if xauusd_only and not ev.get("xauusd_relevant"):
            continue
        mins = int((t - now).total_seconds() // 60)
        row = dict(ev)
        row["minutes_until"] = mins
        row["time_local_jakarta"] = t.astimezone(timezone(timedelta(hours=7))).isoformat()
        out.append(row)
        if len(out) >= max(1, min(limit, 100)):
            break
    return out


def active_xauusd_news_warning(now: datetime | None = None, *, window_before_min: int = 60, window_after_min: int = 15) -> dict[str, Any] | None:
    now = now or datetime.now(timezone.utc)
    items = _load_events(now)
    best: dict[str, Any] | None = None
    best_abs = 10**9
    for ev in items:
        if not ev.get("xauusd_relevant"):
            continue
        if str(ev.get("impact", "")).lower() != "high":
            tag = str(ev.get("xauusd_tag") or "")
            if tag not in {"NFP", "FOMC", "CPI", "PCE", "GDP"}:
                continue
        t = _parse_time(ev.get("time_utc"))
        if not t:
            continue
        delta_min = int((t - now).total_seconds() // 60)
        if delta_min >= -window_after_min and delta_min <= window_before_min:
            absd = abs(delta_min)
            if absd < best_abs:
                best_abs = absd
                best = dict(ev)
                best["minutes_until"] = delta_min
    if not best:
        return None
    mins = int(best.get("minutes_until") or 0)
    when = "sekarang" if abs(mins) <= 1 else (f"dalam {mins}m" if mins > 0 else f"{abs(mins)}m lalu")
    best["warning"] = f"HIGH IMPACT {best.get('currency')} {best.get('xauusd_tag') or 'High'}: {best.get('title')} ({when})"
    return best


def _fetch_headlines(query: str, limit: int = 6) -> list[dict[str, str]]:
    url = GNEWS_RSS.format(query=urllib.parse.quote(query))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SignalTrader/1.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:  # nosec - fixed public feed
        raw = resp.read()
    root = ET.fromstring(raw)
    out = []
    for item in root.findall('.//item'):
        title = (item.findtext('title') or '').strip()
        pub = (item.findtext('pubDate') or '').strip()
        link = (item.findtext('link') or '').strip()
        if title:
            out.append({"title": title, "published": pub, "link": link, "source": "gnews_rss"})
        if len(out) >= limit:
            break
    return out


def market_context(force: bool = False) -> dict[str, Any]:
    """Real headlines for XAUUSD/fundamental/geopolitical context (heuristic bias)."""
    now = datetime.now(timezone.utc)
    with _lock:
        ts = _headline_cache.get("ts")
        if not force and isinstance(ts, datetime) and now - ts < _HEADLINE_TTL:
            return {"ok": True, "cached": True, "items": list(_headline_cache.get("items") or []), "error": _headline_cache.get("error")}

    queries = [
        "FOMC Federal Reserve meeting this week gold XAUUSD USD",
        "gold XAUUSD USD Federal Reserve inflation",
        "geopolitics war sanctions oil gold market",
    ]
    items: list[dict[str, str]] = []
    errors = []
    for q in queries:
        try:
            for it in _fetch_headlines(q, limit=5):
                it["query"] = q
                items.append(it)
        except Exception as e:
            errors.append(f"gnews:{type(e).__name__}")
    # dedupe by title
    seen = set(); dedup=[]
    for it in items:
        k = it["title"].lower()
        if k in seen: continue
        seen.add(k); dedup.append(it)
    dedup = dedup[:10]
    err = ";".join(errors) if errors else None
    with _lock:
        _headline_cache["ts"] = now
        _headline_cache["items"] = dedup
        _headline_cache["error"] = err
    return {"ok": True, "cached": False, "items": dedup, "error": err}


def _sentiment_score(texts: list[str]) -> dict[str, Any]:
    t = " ".join(texts).lower()
    bull = ["safe haven", "risk-off", "geopolitical", "war", "conflict", "sanctions", "recession", "rate cut", "dovish", "inflation rises", "dollar falls", "usd falls", "gold rises", "gold jumps", "buy gold", "central bank buying"]
    bear = ["rate hike", "hawkish", "dollar rises", "usd rises", "strong dollar", "yields rise", "gold falls", "gold drops", "risk-on", "ceasefire", "peace deal"]
    b = sum(1 for k in bull if k in t)
    s = sum(1 for k in bear if k in t)
    score = b - s
    if score >= 2:
        bias = "XAUUSD_BULLISH_BIAS"
    elif score <= -2:
        bias = "XAUUSD_BEARISH_BIAS"
    else:
        bias = "NEUTRAL_MIXED"
    return {"score": score, "bull_hits": b, "bear_hits": s, "bias": bias}


def pre_news_analysis(now: datetime | None = None, *, limit: int = 3) -> list[dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    events = upcoming(limit=20, now=now, currency="USD", xauusd_only=True)
    out = []
    for ev in events:
        if str(ev.get("impact", "")).lower() != "high":
            continue
        forecast = ev.get("forecast")
        previous = ev.get("previous")
        actual = ev.get("actual")
        title = str(ev.get("title") or "")
        t = title.lower()
        bias = "two-way volatility; tunggu rilis+reaksi harga"
        note = "Gunakan actual vs forecast saat rilis. Jangan entry sebelum spread normal."
        if actual not in (None, ""):
            note = f"Actual sudah rilis ({actual}); cek deviasi vs forecast ({forecast}) dan previous ({previous})."
        elif "cpi" in t or "pce" in t or "ppi" in t:
            bias = "Inflasi > forecast biasanya USD kuat / XAUUSD tekan; inflasi < forecast biasanya XAUUSD bid (tidak pasti)."
        elif "non-farm" in t or "unemployment rate" in t or "claims" in t or "jolts" in t:
            bias = "Data tenaga kerja kuat > forecast biasanya USD kuat / XAUUSD tekan; lemah biasanya sebaliknya."
        elif "federal funds" in t or "fomc" in t or "powell" in t:
            bias = "Hawkish/lebih tinggi dari ekspektasi: USD kuat, XAUUSD tekan. Dovish: sebaliknya. Risiko spike dua arah."
        elif "gdp" in t or "retail sales" in t or "ism" in t:
            bias = "Data pertumbuhan kuat > forecast cenderung USD kuat / XAUUSD tekan; lemah sebaliknya."
        out.append({
            **ev,
            "analysis": {
                "bias_rule": bias,
                "note": note,
                "risk": "HIGH",
                "do_not_trade_window_min": 60,
            },
        })
        if len(out) >= limit:
            break
    return out


def _parse_number(v: Any) -> float | None:
    if v is None:
        return None
    s = str(v).strip()
    if not s or s.lower() in {"", "n/a", "-"}:
        return None
    s = s.replace(",", "")
    m = re.search(r"[-+]?\d*\.?\d+", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except Exception:
        return None


def news_lane_state(now: datetime | None = None) -> dict[str, Any]:
    """State machine lane news vs daily.
    - PRE_NEWS aktif saat event HIGH XAUUSD dalam <= 180 menit.
    - NO_TRADE window: -3..+2 menit sekitar rilis.
    - AFTER_NEWS aktif sampai +45 menit setelah rilis (tunggu actual+konfirmasi).
    - DAILY aktif saat tidak ada event aktif.
    """
    now = now or datetime.now(timezone.utc)
    refresh(force=False)
    future = upcoming(limit=30, now=now, currency="USD", xauusd_only=True)
    future = [e for e in future if str(e.get("impact","" )).lower()=="high" or str(e.get("xauusd_tag")) in {"NFP","FOMC","CPI","PCE","GDP"}]
    # recent released (last 60 min)
    recent=[]
    for ev in _load_events(now):
        if not ev.get("xauusd_relevant"):
            continue
        t=_parse_time(ev.get("time_utc"))
        if not t: continue
        mins=int((t-now).total_seconds()//60)
        if -60 <= mins <= 0:
            row=dict(ev); row["minutes_until"]=mins
            row["time_local_jakarta"]=t.astimezone(timezone(timedelta(hours=7))).isoformat()
            recent.append(row)
    recent.sort(key=lambda x: abs(int(x.get("minutes_until") or 0)))
    ev = recent[0] if recent else (future[0] if future else None)
    if not ev:
        return {"lane":"DAILY","active_event":None,"minutes_until":None,"reason":"no high-impact USD/XAUUSD event","daily_blocked":False}
    mins=int(ev.get("minutes_until") or 0)
    if mins > 180:
        return {"lane":"DAILY","active_event":ev,"minutes_until":mins,"reason":"event masih jauh (>180m)","daily_blocked":False}
    if mins >= 3:
        return {"lane":"PRE_NEWS","active_event":ev,"minutes_until":mins,"reason":"T-180..T-3: analisa pre-news aktif","daily_blocked":True}
    if mins >= -2:
        return {"lane":"NO_TRADE_NEWS_WINDOW","active_event":ev,"minutes_until":mins,"reason":"window T-3..T+2: dilarang entry baru","daily_blocked":True}
    # after news
    if mins >= -45:
        return {"lane":"AFTER_NEWS","active_event":ev,"minutes_until":mins,"reason":"post-news: tunggu actual+spread normal+konfirmasi","daily_blocked":True}
    return {"lane":"DAILY","active_event":ev,"minutes_until":mins,"reason":"news lewat >45m","daily_blocked":False}


def pre_news_decision(now: datetime | None = None) -> dict[str, Any]:
    """Pre-news plan (heuristik). BUKAN jaminan arah.

    Tujuan: manfaatkan volatilitas dengan rencana terukur.
    Safety: dekat rilis = no new entry; setelah rilis = tunggu actual+konfirmasi.
    """
    now = now or datetime.now(timezone.utc)
    refresh(force=False)
    # flag gating (manual toggle; engine tidak auto-ubah)
    try:
        from app.feature_flags import registry as _reg
        pre_news_trade_on = bool(_reg.get("pre_news_trade").enabled)
        safe_pre_news_on = bool(_reg.get("safe_pre_news").enabled)
        after_news_trade_on = bool(_reg.get("after_news_trade").enabled)
        preposition_on = bool(_reg.get("news_preposition").enabled)
    except Exception:
        pre_news_trade_on = safe_pre_news_on = after_news_trade_on = preposition_on = False
    ctx = market_context(force=False)
    headlines = [it.get("title", "") for it in (ctx.get("items") or [])]
    sent = _sentiment_score(headlines)

    events_future = upcoming(limit=20, now=now, currency="USD", xauusd_only=True)
    recent = []
    for ev in _load_events(now):
        if not ev.get("xauusd_relevant") or str(ev.get("impact", "")).lower() != "high":
            continue
        t = _parse_time(ev.get("time_utc"))
        if not t:
            continue
        delta = int((t - now).total_seconds() // 60)
        if -30 <= delta < 0:
            row = dict(ev); row["minutes_until"] = delta
            row["time_local_jakarta"] = t.astimezone(timezone(timedelta(hours=7))).isoformat()
            recent.append(row)
    recent.sort(key=lambda x: abs(int(x.get("minutes_until") or 0)))

    target = recent[0] if recent else (events_future[0] if events_future else None)
    if not target:
        return {
            "time_utc": now.isoformat().replace("+00:00", "Z"),
            "decision": "NO_UPCOMING_HIGH_IMPACT_NEWS",
            "direction_bias": "NEUTRAL",
            "planned_direction": "NONE",
            "confidence": "low",
            "safe_to_trade": True,
            "reason": "No upcoming high-impact USD/XAUUSD event found.",
            "market_context": sent,
            "headlines": (ctx.get("items") or [])[:5],
            "disclaimer": "Heuristic context only, not trading advice/certainty.",
        }

    mins = int(target.get("minutes_until") or 0)
    title = str(target.get("title") or "")
    forecast = target.get("forecast")
    previous = target.get("previous")
    actual = target.get("actual")
    f = _parse_number(forecast)
    p = _parse_number(previous)
    a = _parse_number(actual)
    tl = title.lower()

    fund_bias = "UNKNOWN_PRE_RELEASE"
    fund_reason = "Actual belum rilis; tunggu actual vs forecast."
    if a is not None and f is not None:
        diff = a - f
        stronger = diff > 0
        weaker = diff < 0
        macro = any(k in tl for k in ["cpi", "pce", "ppi", "gdp", "retail sales", "ism", "non-farm", "jolts", "claims", "employment"])
        if macro:
            if stronger:
                fund_bias = "USD_BULLISH_XAUUSD_BEARISH"
                fund_reason = f"Actual {actual} > Forecast {forecast} (surprise +{diff:.4g})."
            elif weaker:
                fund_bias = "USD_BEARISH_XAUUSD_BULLISH"
                fund_reason = f"Actual {actual} < Forecast {forecast} (surprise {diff:.4g})."
            else:
                fund_bias = "INLINE_NEUTRAL"
                fund_reason = f"Actual {actual} == Forecast {forecast} (inline)."
        elif "federal funds" in tl:
            if stronger:
                fund_bias = "USD_BULLISH_XAUUSD_BEARISH"
                fund_reason = f"Rate actual {actual} > forecast {forecast} (hawkish)."
            elif weaker:
                fund_bias = "USD_BEARISH_XAUUSD_BULLISH"
                fund_reason = f"Rate actual {actual} < forecast {forecast} (dovish)."
            else:
                fund_bias = "INLINE_NEUTRAL"
                fund_reason = f"Rate inline ({actual})."
    elif a is not None and f is None and p is not None:
        fund_reason = f"Actual {actual} rilis, forecast kosong; bandingkan previous {previous} manual."

    geo_bias = sent.get("bias", "NEUTRAL_MIXED")

    # pre-release leaning (heuristik, BUKAN pasti): pakai forecast-vs-previous saja.
    prelean = "NEUTRAL"
    prelean_reason = "Tidak ada angka forecast/previous cukup untuk pre-lean."
    if f is not None and p is not None:
        if f > p:
            prelean = "XAUUSD_SELL_BIAS"; prelean_reason = f"Forecast {forecast} > previous {previous} (US cenderung lebih kuat) -> XAUUSD bias turun."
        elif f < p:
            prelean = "XAUUSD_BUY_BIAS"; prelean_reason = f"Forecast {forecast} < previous {previous} (US cenderung lebih lemah) -> XAUUSD bias naik."
        else:
            prelean = "NEUTRAL"; prelean_reason = f"Forecast {forecast} == previous {previous} (inline)."
    elif f is not None:
        prelean_reason = f"Forecast {forecast} tersedia, previous kosong; pre-lean lemah."

    lane = news_lane_state(now)
    checklist = {
        "event_high_usd_xauusd": bool(target.get("xauusd_relevant")) and str(target.get("impact","")).lower()=="high",
        "has_forecast_previous": f is not None and p is not None,
        "within_180min": 0 <= mins <= 180,
        "no_trade_window": -2 <= mins <= 3,
        "headline_context_loaded": len(headlines) > 0,
    }
    checklist["pre_news_ready"] = checklist["event_high_usd_xauusd"] and checklist["has_forecast_previous"] and checklist["within_180min"] and not checklist["no_trade_window"]

    if mins > 180:
        decision = "DAILY_ONLY_TOO_FAR"
        direction = "NEUTRAL"; planned="NONE"; safe=True
        reason = f"Event masih {mins} menit lagi (>180m). Belum masuk mode pre-news."
    elif mins >= 3:
        # PRE_NEWS aktif hanya T-180..T-3
        if checklist["pre_news_ready"] and prelean in {"XAUUSD_BUY_BIAS","XAUUSD_SELL_BIAS"}:
            decision = "PRE_NEWS_PLAN_READY"
            direction = prelean
            planned = "SELL_PRENEWS_PLAN" if prelean=="XAUUSD_SELL_BIAS" else "BUY_PRENEWS_PLAN"
            reason = f"Pre-news aktif (T-{mins}m). Checklist lolos. Rencana arah: {planned}. Bukan jaminan; eksekusi tetap gated."
            safe = False
        else:
            decision = "PRE_NEWS_NO_TRADE"
            direction = "NO_TRADE"; planned="NO_TRADE"; safe=False
            reason = f"Pre-news aktif (T-{mins}m) tapi checklist belum lolos -> NO_TRADE."
    elif mins >= -2:
        decision = "NO_TRADE_NEWS_WINDOW"
        safe = False
        reason = "Window T-3..T+2: dilarang entry baru (spread/slippage/whipsaw). Tunggu actual."
        direction = "NO_TRADE"; planned="WAIT_FOR_ACTUAL"
    else:
        # AFTER_NEWS: analisa ulang actual vs forecast
        if mins < -45:
            decision = "POST_NEWS_DONE_DAILY_RESUME"
            direction = "NEUTRAL"; planned="NONE"; safe=True
            reason = "News lewat >45 menit; daily boleh aktif kembali (jika gate lain lolos)."
        elif fund_bias == "USD_BEARISH_XAUUSD_BULLISH":
            decision = "AFTER_NEWS_BUY_READY"
            direction = "XAUUSD_BUY_BIAS"; planned = "BUY_AFTER_CONFIRMATION"; safe=False
            reason = "After-news: actual lebih lemah dari forecast. BUY hanya setelah spread normal + konfirmasi candle bullish."
        elif fund_bias == "USD_BULLISH_XAUUSD_BEARISH":
            decision = "AFTER_NEWS_SELL_READY"
            direction = "XAUUSD_SELL_BIAS"; planned = "SELL_AFTER_CONFIRMATION"; safe=False
            reason = "After-news: actual lebih kuat dari forecast. SELL hanya setelah spread normal + konfirmasi candle bearish."
        elif fund_bias == "INLINE_NEUTRAL":
            decision = "AFTER_NEWS_NO_TRADE"
            direction = "NO_TRADE"; planned="NO_TRADE"; safe=False
            reason = "Actual inline forecast -> no-trade (edge lemah/whipsaw)."
        else:
            decision = "AFTER_NEWS_WAIT_ACTUAL"
            direction = "NO_TRADE"; planned="WAIT_FOR_ACTUAL_AND_CONFIRMATION"; safe=False
            reason = "After-news: actual belum terbaca jelas; tunggu actual/konfirmasi."

    # gate eksekusi/aksi oleh flag MANUAL (engine tetap hitung analisa)
    gate_reasons = []
    if decision in {"PRE_NEWS_PLAN_READY","PRE_NEWS_NO_TRADE"} and not pre_news_trade_on:
        gate_reasons.append("flag pre_news_trade OFF (manual toggle) -> pre-news hanya analisa, tidak ada order")
        if planned != "NONE":
            planned = "ANALYSIS_ONLY_" + planned
    if decision in {"PRE_NEWS_PLAN_READY"} and planned in {"BUY_PRENEWS_PLAN","SELL_PRENEWS_PLAN"} and not safe_pre_news_on:
        gate_reasons.append("flag safe_pre_news OFF -> pending stop pre-news tidak disiapkan")
    if decision in {"AFTER_NEWS_BUY_READY","AFTER_NEWS_SELL_READY","AFTER_NEWS_NO_TRADE","AFTER_NEWS_WAIT_ACTUAL"} and not after_news_trade_on:
        gate_reasons.append("flag after_news_trade OFF (manual toggle) -> after-news hanya analisa, tidak ada order")
        if planned not in {"NONE","WAIT_FOR_ACTUAL"}:
            planned = "ANALYSIS_ONLY_" + planned
    if not preposition_on and decision.startswith("PRE_NEWS"):
        gate_reasons.append("flag news_preposition OFF -> mode preposition eksperimen non-aktif (analisa tetap tampil)")

    return {
        "time_utc": now.isoformat().replace("+00:00", "Z"),
        "decision": decision,
        "direction_bias": direction,
        "planned_direction": planned,
        "pre_release_lean": prelean,
        "pre_release_reason": prelean_reason,
        "fundamental_bias": fund_bias,
        "fundamental_reason": fund_reason,
        "geopolitics_context_bias": geo_bias,
        "confidence": "low",
        "safe_to_trade": safe,
        "event": target,
        "market_context": sent,
        "headlines": (ctx.get("items") or [])[:5],
        "checklist": checklist,
        "lane_state": lane,
        "lane": (lane or {}).get("lane"),
        "daily_blocked": bool((lane or {}).get("daily_blocked")),
        "flag_gates": {
            "news_preposition": preposition_on,
            "pre_news_trade": pre_news_trade_on,
            "safe_pre_news": safe_pre_news_on,
            "after_news_trade": after_news_trade_on,
        },
        "gate_reasons": gate_reasons,
        "scenarios": [
            {"condition": "actual > forecast (US lebih kuat/hawkish)", "xauusd": "bias SELL XAUUSD (USD menguat) - tidak pasti", "action": "setelah rilis: tunggu spread normal + konfirmasi candle bearish"},
            {"condition": "actual < forecast (US lebih lemah/dovish)", "xauusd": "bias BUY XAUUSD (USD melemah) - tidak pasti", "action": "setelah rilis: tunggu spread normal + konfirmasi candle bullish"},
            {"condition": "inline / revisi / headline geopolitik dominan", "xauusd": "two-way / bisa balik arah", "action": "no trade sampai struktur jelas"},
        ],
        "execution_rule": {
            "no_entry_minutes_before": 3,
            "no_entry_minutes_after": 2,
            "require_spread_normal": True,
            "require_candle_confirmation": True,
            "never_guarantee_direction": True,
            "flags_manual_toggle": True,
            "engine_auto_toggle_flags": False,
        },
        "disclaimer": "Heuristic based on real scheduled data + public headlines. Not a guarantee. Never auto-trade on this alone.",
    }

def status_snapshot(now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    refresh(force=False)
    ctx = market_context(force=False)
    with _lock:
        source = _cache.get("source")
        err = _cache.get("error")
        ts = _cache.get("ts")
    warn = active_xauusd_news_warning(now)
    return {
        "source": source,
        "last_refresh_utc": ts.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if isinstance(ts, datetime) else None,
        "error": err,
        "active_warning": warn,
        "upcoming_high_usd": pre_news_analysis(now, limit=5),
        "market_context": _sentiment_score([it.get("title", "") for it in (ctx.get("items") or [])]),
        "headlines": (ctx.get("items") or [])[:5],
        "pre_news_decision": pre_news_decision(now),
    }
