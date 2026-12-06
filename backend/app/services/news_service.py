from __future__ import annotations

"""Kalender berita manual (opsional, info saja).

Sumber: config/news_calendar.yaml. Tidak dipakai untuk keputusan trading.
Engine v1 hanya memakai news_warning bila caller menyuplai; UI menampilkan
jadwal ini sebagai info. Flag news_calendar OFF => endpoint tetap balas
daftar kosong dengan enabled=false.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


def _path() -> Path:
    here = Path(__file__).resolve()
    return here.parents[3] / "config" / "news_calendar.yaml"


def _parse_time(raw: Any) -> datetime | None:
    if not raw:
        return None
    try:
        t = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t


def upcoming(limit: int = 5, now: datetime | None = None) -> list[dict[str, Any]]:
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

    now = now or datetime.now(timezone.utc)
    out: list[dict[str, Any]] = []
    for e in events:
        if not isinstance(e, dict):
            continue
        t = _parse_time(e.get("time_utc"))
        if t is None or t < now:
            continue
        out.append(
            {
                "title": str(e.get("title") or "Event"),
                "currency": str(e.get("currency") or "USD"),
                "impact": str(e.get("impact") or "medium"),
                "time_utc": t.isoformat(),
            }
        )
    out.sort(key=lambda x: x["time_utc"])
    return out[: max(1, min(limit, 20))]
