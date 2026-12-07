from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import json

from app.db import get_conn


def _data_dir() -> Path:
    return Path(__file__).resolve().parents[3] / 'data'


def cleanup_stale_data(*, snapshot_days: int = 14, alert_days: int = 30, log_days: int = 14) -> dict[str, Any]:
    """Delete only stale/temp data. Never delete journal trades/signals."""
    now = datetime.now(timezone.utc)
    out: dict[str, Any] = {"ok": True, "deleted": {}, "kept": ["journal_trades", "signals", "db", "config"]}

    # reason snapshots
    snap_dir = _data_dir() / 'reason_snapshots'
    deleted = 0
    if snap_dir.exists():
        cutoff = now - timedelta(days=max(1, snapshot_days))
        for f in snap_dir.glob('*'):
            if not f.is_file():
                continue
            try:
                m = datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)
                if m < cutoff:
                    f.unlink(missing_ok=True)
                    deleted += 1
            except Exception:
                pass
    out['deleted']['reason_snapshots'] = deleted

    # alert_state old rows
    deleted_alert = 0
    try:
        conn = get_conn()
        cutoff_iso = (now - timedelta(days=max(1, alert_days))).isoformat().replace('+00:00', 'Z')
        cur = conn.execute("DELETE FROM alert_state WHERE updated_at_utc < ?", (cutoff_iso,))
        deleted_alert = cur.rowcount if cur.rowcount is not None else 0
        conn.commit(); conn.close()
    except Exception:
        pass
    out['deleted']['alert_state_rows'] = deleted_alert

    # stale log files (only *.log.* or old rotated logs; keep current logs)
    logs = _data_dir().parent / 'logs'
    deleted_logs = 0
    if logs.exists():
        cutoff = now - timedelta(days=max(1, log_days))
        for f in logs.glob('*.log.*'):
            try:
                m = datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)
                if m < cutoff:
                    f.unlink(missing_ok=True)
                    deleted_logs += 1
            except Exception:
                pass
    out['deleted']['rotated_logs'] = deleted_logs

    # stale news disk cache is refreshed, not deleted; but remove corrupt zero file
    nc = _data_dir() / 'news_calendar_cache.json'
    if nc.exists() and nc.stat().st_size == 0:
        try: nc.unlink(); out['deleted']['empty_news_cache'] = 1
        except Exception: pass

    return out


def save_reason_card_svg(kind: str, payload: dict[str, Any]) -> str | None:
    """Alternative to chart screenshot: lightweight SVG reason card artifact."""
    try:
        base = _data_dir() / 'reason_snapshots'
        base.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        p = base / f"{ts}_{kind}.svg"
        lines = []
        def add(k, v):
            lines.append(f"{k}: {v}")
        add('kind', kind)
        add('time_utc', payload.get('ts_utc') or payload.get('time_utc') or ts)
        for k in ('symbol','strategy','direction','entry','sl','tp1','rr_net','spread_tier','status','mode'):
            if k in payload: add(k, payload.get(k))
        reason = payload.get('reason') or {}
        if isinstance(reason, dict):
            rs = reason.get('risk') or {}
            if isinstance(rs, dict):
                add('risk_allowed', rs.get('allowed'))
                add('risk_reason', rs.get('reason'))
            add('signal_status', reason.get('signal_status'))
            if reason.get('llm_note'):
                add('llm_note', str(reason.get('llm_note'))[:180])
        # render svg
        y = 28
        body = []
        for i, line in enumerate(lines[:28]):
            safe = (str(line).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;'))
            body.append(f"<text x='16' y='{y}' font-size='13' fill='#e6edf3' font-family='Consolas, monospace'>{safe}</text>")
            y += 20
        h = max(120, y + 20)
        svg = f"""<svg xmlns='http://www.w3.org/2000/svg' width='1200' height='{h}'>
  <rect width='100%' height='100%' fill='#0f1720'/>
  <text x='16' y='18' font-size='12' fill='#9fb0c0' font-family='Consolas, monospace'>Signal Trader reason card (artifact)</text>
  {''.join(body)}
</svg>"""
        p.write_text(svg, encoding='utf-8')
        return str(p)
    except Exception:
        return None
