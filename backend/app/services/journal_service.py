from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.db import get_conn


def save_reason_snapshot(kind: str, payload: dict[str, Any]) -> str | None:
    try:
        base = Path(__file__).resolve().parents[3] / 'data' / 'reason_snapshots'
        base.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        p = base / f"{ts}_{kind}.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        return str(p)
    except Exception:
        return None


def save_reason_artifacts(kind: str, payload: dict[str, Any], bars: list[dict[str, Any]] | None = None) -> dict[str, str | None]:
    # JSON + SVG chart reason card (dependency-free capture fallback)
    try:
        from app.services.capture_service import capture_reason
        return capture_reason(kind, payload, bars)
    except Exception:
        from app.services.maintenance_service import save_reason_card_svg
        return {'json': save_reason_snapshot(kind, payload), 'svg': save_reason_card_svg(kind, payload)}


def record_signal(*, ts_utc: str, symbol: str, strategy: str, direction: str, entry: float, sl: float, tp1: float,
                  rr_net: float | None, spread_tier: str | None, reason: dict, status: str, mode: str) -> int:
    # store reason snapshot artifact (text/json) for audit; screenshot image can be added later
    try:
        reason = dict(reason or {})
        bars = None
        try:
            bars = (reason or {}).pop('_bars_snapshot', None)
        except Exception:
            bars = None
        arts = save_reason_artifacts('signal', {
            'ts_utc': ts_utc, 'symbol': symbol, 'strategy': strategy, 'direction': direction,
            'entry': entry, 'sl': sl, 'tp1': tp1, 'rr_net': rr_net, 'spread_tier': spread_tier,
            'status': status, 'mode': mode, 'reason': reason,
        }, bars=bars)
        reason.setdefault('reason_snapshot', arts.get('json'))
        reason.setdefault('reason_card_svg', arts.get('svg'))
        
        # auto-send capture alert if telegram enabled and status is actionable
        if arts.get('png') and status in ('shadow_auto', 'shadow_assessed', 'demo_order_sent', 'demo_dry_run'):
            try:
                from app.config import load_settings
                from app.services.signal_alert_service import send_signal_capture_alert
                settings = load_settings()
                send_signal_capture_alert({
                    'symbol': symbol, 'direction': direction, 'entry': entry, 'sl': sl, 'tp1': tp1,
                    'rr_net': rr_net, 'spread_tier': spread_tier, 'status': status, 'reason': reason,
                }, arts, settings)
            except Exception:
                pass
    except Exception:
        pass
    conn = get_conn()
    cur = conn.execute(
        """INSERT INTO signals(ts_utc,symbol,strategy,direction,entry,sl,tp1,rr_net,spread_tier,reason_json,status,mode)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ts_utc, symbol, strategy, direction, entry, sl, tp1, rr_net, spread_tier, json.dumps(reason, ensure_ascii=False), status, mode),
    )
    conn.commit()
    rowid = int(cur.lastrowid)
    conn.close()
    return rowid


def record_trade(*, symbol: str, direction: str | None, entry: float | None, exit: float | None, sl: float | None,
                 tp: float | None, lot: float | None, pnl: float | None, r_multiple: float | None,
                 opened_at_utc: str | None, closed_at_utc: str | None, strategy: str, label: str = "shadow",
                 notes: str = "", meta: dict | None = None, ticket: str | None = None,
                 mae_r: float | None = None, mfe_r: float | None = None, fill_price: float | None = None,
                 slippage_points: float | None = None, cost_usd: float | None = None,
                 entry_reason_json: dict | None = None, exit_reason_json: dict | None = None,
                 source_ticket: str | None = None) -> int:
    conn = get_conn()
    cur = conn.execute(
        """INSERT INTO journal_trades(ticket,symbol,direction,entry,exit,sl,tp,lot,pnl,r_multiple,opened_at_utc,closed_at_utc,strategy,label,notes,meta_json,mae_r,mfe_r,fill_price,slippage_points,cost_usd,entry_reason_json,exit_reason_json,source_ticket)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ticket, symbol, direction, entry, exit, sl, tp, lot, pnl, r_multiple, opened_at_utc, closed_at_utc, strategy, label, notes, json.dumps(meta or {}, ensure_ascii=False),
         mae_r, mfe_r, fill_price, slippage_points, cost_usd,
         json.dumps(entry_reason_json, ensure_ascii=False) if entry_reason_json is not None else None,
         json.dumps(exit_reason_json, ensure_ascii=False) if exit_reason_json is not None else None,
         source_ticket),
    )
    conn.commit()
    rowid = int(cur.lastrowid)
    conn.close()
    return rowid


def list_trades(limit: int = 100) -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM journal_trades ORDER BY id DESC LIMIT ?", (max(1,min(limit,1000)),)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_signals(limit: int = 100) -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (max(1,min(limit,1000)),)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def export_json(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {"signals": list_signals(10000), "journal_trades": list_trades(10000)}
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(p), "signals": len(payload["signals"]), "trades": len(payload["journal_trades"])}


def export_trades_csv(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = list_trades(10000)
    cols = ["id","ticket","symbol","direction","entry","exit","sl","tp","lot","pnl","r_multiple","opened_at_utc","closed_at_utc","strategy","label","notes","meta_json","mae_r","mfe_r","fill_price","slippage_points","cost_usd","entry_reason_json","exit_reason_json","source_ticket"]
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols})
    return {"path": str(p), "trades": len(rows)}


def import_trades_csv(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    n = 0
    skipped = 0
    with p.open("r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ticket = (row.get("ticket") or "").strip() or None
            if ticket and _trade_ticket_exists(ticket):
                skipped += 1
                continue
            record_trade(
                symbol=row.get("symbol") or "XAUUSD",
                direction=row.get("direction") or None,
                entry=_f(row.get("entry")), exit=_f(row.get("exit")), sl=_f(row.get("sl")), tp=_f(row.get("tp")),
                lot=_f(row.get("lot")), pnl=_f(row.get("pnl")), r_multiple=_f(row.get("r_multiple")),
                opened_at_utc=row.get("opened_at_utc") or None, closed_at_utc=row.get("closed_at_utc") or None,
                strategy=row.get("strategy") or "v1", label=row.get("label") or "manual",
                notes=row.get("notes") or "", meta=_json(row.get("meta_json")), ticket=ticket,
                mae_r=_f(row.get("mae_r")), mfe_r=_f(row.get("mfe_r")), fill_price=_f(row.get("fill_price")),
                slippage_points=_f(row.get("slippage_points")), cost_usd=_f(row.get("cost_usd")),
                entry_reason_json=_json(row.get("entry_reason_json")), exit_reason_json=_json(row.get("exit_reason_json")),
                source_ticket=row.get("source_ticket") or None,
            )
            n += 1
    return {"imported": n, "skipped_existing": skipped, "path": str(p)}


def _trade_ticket_exists(ticket: str) -> bool:
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM journal_trades WHERE ticket=? LIMIT 1", (str(ticket),)).fetchone()
    conn.close()
    return bool(row)


def import_json(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    payload = json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(payload, dict) or 'journal_trades' not in payload or 'signals' not in payload:
        raise ValueError('invalid journal export format')
    imported = {"signals": 0, "journal_trades": 0, "skipped_trades": 0}
    conn = get_conn()
    for s in payload.get('signals') or []:
        if not isinstance(s, dict):
            raise ValueError('invalid signal row')
        conn.execute(
            """INSERT INTO signals(ts_utc,symbol,strategy,direction,entry,sl,tp1,rr_net,spread_tier,reason_json,status,mode)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (s.get('ts_utc'), s.get('symbol','XAUUSD'), s.get('strategy','v1'), s.get('direction','-'),
             s.get('entry'), s.get('sl'), s.get('tp1'), s.get('rr_net'), s.get('spread_tier'),
             s.get('reason_json') if isinstance(s.get('reason_json'), str) else json.dumps(s.get('reason_json') or {}, ensure_ascii=False),
             s.get('status','imported'), s.get('mode','shadow'))
        )
        imported['signals'] += 1
    conn.commit(); conn.close()
    for t in payload.get('journal_trades') or []:
        if not isinstance(t, dict):
            raise ValueError('invalid trade row')
        ticket = (str(t.get('ticket')).strip() if t.get('ticket') not in (None,'') else None)
        if ticket and _trade_ticket_exists(ticket):
            imported['skipped_trades'] += 1
            continue
        record_trade(
            symbol=t.get('symbol') or 'XAUUSD', direction=t.get('direction'), entry=_f(t.get('entry')), exit=_f(t.get('exit')),
            sl=_f(t.get('sl')), tp=_f(t.get('tp')), lot=_f(t.get('lot')), pnl=_f(t.get('pnl')), r_multiple=_f(t.get('r_multiple')),
            opened_at_utc=t.get('opened_at_utc'), closed_at_utc=t.get('closed_at_utc'), strategy=t.get('strategy') or 'v1',
            label=t.get('label') or 'manual', notes=t.get('notes') or '', meta=_json(t.get('meta_json')), ticket=ticket,
            mae_r=_f(t.get('mae_r')), mfe_r=_f(t.get('mfe_r')), fill_price=_f(t.get('fill_price')),
            slippage_points=_f(t.get('slippage_points')), cost_usd=_f(t.get('cost_usd')),
            entry_reason_json=_json(t.get('entry_reason_json')), exit_reason_json=_json(t.get('exit_reason_json')),
            source_ticket=t.get('source_ticket') or None,
        )
        imported['journal_trades'] += 1
    return {"ok": True, **imported, "path": str(p)}


def _deal_time(v: Any) -> str | None:
    try:
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(int(v), tz=timezone.utc).isoformat().replace('+00:00','Z')
        return str(v)
    except Exception:
        return str(v) if v else None


def _position_orders_map(orders: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map position_id -> {entry_order, sl, tp, magic, open_time} from history orders."""
    by_pos: dict[str, list[dict[str, Any]]] = {}
    for o in orders or []:
        pid = str(o.get('position_id') or o.get('position_by_id') or o.get('order') or '')
        if not pid or pid == '0':
            continue
        by_pos.setdefault(pid, []).append(o)

    out: dict[str, dict[str, Any]] = {}
    for pid, rows in by_pos.items():
        entry = None
        sl = None; tp = None; magic = None; opened = None
        for o in rows:
            typ = str(o.get('type') or '').upper()
            if 'BUY' in typ and 'LIMIT' not in typ and 'STOP' not in typ:
                entry = entry or o
            if 'SELL' in typ and 'LIMIT' not in typ and 'STOP' not in typ:
                entry = entry or o
            s_val = _f(o.get('sl'))
            t_val = _f(o.get('tp'))
            if s_val and s_val > 0: sl = s_val
            if t_val and t_val > 0: tp = t_val
            m = o.get('magic')
            if m is not None and str(m) != '0':
                try: magic = int(m)
                except Exception: pass
            if o.get('time_setup_utc') and opened is None:
                opened = o.get('time_setup_utc')
        out[pid] = {'entry': entry, 'sl': sl, 'tp': tp, 'magic': magic, 'opened_at_utc': opened}
    return out


def _compute_r(entry: float | None, exit_p: float | None, sl: float | None, direction_hint: str = '') -> float | None:
    if entry is None or exit_p is None or sl is None:
        return None
    risk = abs(float(entry) - float(sl))
    if risk <= 0:
        return None
    hint = str(direction_hint).upper()
    if 'BUY' in hint or 'LONG' in hint:
        pnl_pts = float(exit_p) - float(entry)
    elif 'SELL' in hint or 'SHORT' in hint:
        pnl_pts = float(entry) - float(exit_p)
    else:
        pnl_pts = (float(exit_p) - float(entry)) if float(sl) < float(entry) else (float(entry) - float(exit_p))
    return round(pnl_pts / risk, 4)


def _spread_stats_table(conn) -> dict[str, Any]:
    rows = conn.execute("""
        SELECT substr(ts_utc,12,2) as hh,
               AVG(CAST(json_extract(reason_json,'$.risk.signal.spread') AS REAL)) as avg_spread,
               COUNT(*) as n
        FROM signals
        WHERE json_extract(reason_json,'$.risk.signal.spread') IS NOT NULL
        GROUP BY hh ORDER BY hh
    """).fetchall()
    table = [{"hour_utc": r[0], "avg_spread": (round(float(r[1]), 4) if r[1] is not None else None), "n": int(r[2] or 0)} for r in rows]
    conn.execute("""CREATE TABLE IF NOT EXISTS spread_stats_hourly (
        hour_utc TEXT PRIMARY KEY,
        avg_spread REAL,
        n INTEGER,
        updated_at_utc TEXT
    )""")
    now = datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
    for row in table:
        conn.execute("""INSERT INTO spread_stats_hourly(hour_utc,avg_spread,n,updated_at_utc) VALUES(?,?,?,?)
                        ON CONFLICT(hour_utc) DO UPDATE SET avg_spread=excluded.avg_spread,n=excluded.n,updated_at_utc=excluded.updated_at_utc""",
                     (row['hour_utc'], row['avg_spread'], row['n'], now))
    return {"hours": len(table), "table": table}


def reconcile_from_mt5_history(connector, symbol: str, days: int = 14) -> dict[str, Any]:
    """Best-effort: import closed MT5 deals into journal_trades (dedupe by ticket/position)."""
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=max(1, min(days, 90)))
    deals = []
    orders = []
    try:
        deals = connector.history_deals_safe(symbol=symbol, start=start, end=now)
    except Exception as e:
        return {"ok": False, "reason": f"{type(e).__name__}: {e}", "imported": 0}
    try:
        orders = connector.history_orders_safe(symbol=symbol, start=start, end=now)
    except Exception:
        orders = []
    order_map = _position_orders_map(orders)

    conn = get_conn()
    existing = {str(r[0]) for r in conn.execute("SELECT ticket FROM journal_trades WHERE ticket IS NOT NULL AND ticket != ''").fetchall()}
    imported = 0
    # group out-deals by position_id (merge partial close/trailing into one position row)
    groups: dict[str, list[dict[str, Any]]] = {}
    for d in deals:
        entry_flag = str(d.get('entry') or '').lower()
        if entry_flag not in ('out', '1', 'deal_entry_out', 'exit'):
            continue
        pos = str(d.get('position_id') or d.get('ticket') or d.get('order') or '')
        if not pos:
            pos = str(d.get('ticket') or d.get('order') or '')
        groups.setdefault(pos, []).append(d)

    for position_id, outs in groups.items():
        ticket = str(position_id)
        if ticket in existing:
            continue
        # aggregate
        pnl = 0.0
        cost = 0.0
        vol = 0.0
        weighted_exit = 0.0
        exit_time = None
        last = outs[-1]
        for d in outs:
            p = _f(d.get('profit')) or 0.0
            cst = 0.0
            for k in ('commission', 'swap', 'fee'):
                v = _f(d.get(k))
                if v is not None:
                    cst += v
            pnl += p
            cost += cst
            v = _f(d.get('volume')) or 0.0
            px = _f(d.get('price')) or 0.0
            vol += v
            weighted_exit += px * (v if v > 0 else 1.0)
            t = d.get('time') or d.get('time_utc')
            if t is not None:
                exit_time = t
            last = d
        exit_price = (weighted_exit / vol) if vol > 0 else _f(last.get('price'))
        om = order_map.get(position_id, {})
        sl = om.get('sl')
        tp = om.get('tp')
        magic = om.get('magic')
        entry_order = om.get('entry') or {}
        entry_price = _f(entry_order.get('price_open') or entry_order.get('price_current'))
        opened_at = om.get('opened_at_utc')

        deal_type = str(last.get('type') or '')
        direction = 'BUY' if 'BUY' in deal_type.upper() else ('SELL' if 'SELL' in deal_type.upper() else deal_type)
        eo_type = str((entry_order.get('type') or '')).upper()
        if 'BUY' in eo_type:
            direction = 'BUY'
        elif 'SELL' in eo_type:
            direction = 'SELL'

        strategy = 'mt5_manual'
        label = 'reconciled'
        if magic == 260406:
            strategy = 'v1_plan_a'
        elif magic is not None and int(magic) != 0:
            strategy = f'mt5_magic_{magic}'

        r_mult = _compute_r(entry_price, exit_price, sl, direction)

        record_trade(
            symbol=str(last.get('symbol') or symbol),
            direction=direction,
            entry=entry_price, exit=exit_price,
            sl=sl, tp=tp,
            lot=(vol if vol > 0 else _f(last.get('volume'))), pnl=round(pnl, 4), r_multiple=r_mult,
            opened_at_utc=opened_at, closed_at_utc=_deal_time(exit_time),
            strategy=strategy, label=label, notes='auto reconcile from MT5 history',
            meta={'position_id': position_id, 'magic': magic, 'entry_order': entry_order, 'deal_tickets': [str(x.get('ticket') or x.get('order') or '') for x in outs]},
            ticket=ticket, source_ticket=position_id,
            fill_price=exit_price,
            cost_usd=round(cost, 4),
            slippage_points=None,
            exit_reason_json={'source':'mt5_history','comment': last.get('comment'), 'reason': last.get('reason'), 'position_id': position_id, 'partial_count': len(outs)},
        )
        existing.add(ticket)
        imported += 1

    spread_stats = _spread_stats_table(conn)
    conn.commit()
    conn.close()
    return {"ok": True, "imported": imported, "seen": len(deals), "positions": len(groups), "symbol": symbol, "spread_stats_hours": spread_stats.get('hours', 0)}

def _f(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None


def _json(v):
    try:
        if not v:
            return {}
        return json.loads(v)
    except Exception:
        return {"raw": v}
