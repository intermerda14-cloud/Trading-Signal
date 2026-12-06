from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from app.db import get_conn


def record_signal(*, ts_utc: str, symbol: str, strategy: str, direction: str, entry: float, sl: float, tp1: float,
                  rr_net: float | None, spread_tier: str | None, reason: dict, status: str, mode: str) -> int:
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
                 notes: str = "", meta: dict | None = None, ticket: str | None = None) -> int:
    conn = get_conn()
    cur = conn.execute(
        """INSERT INTO journal_trades(ticket,symbol,direction,entry,exit,sl,tp,lot,pnl,r_multiple,opened_at_utc,closed_at_utc,strategy,label,notes,meta_json)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ticket, symbol, direction, entry, exit, sl, tp, lot, pnl, r_multiple, opened_at_utc, closed_at_utc, strategy, label, notes, json.dumps(meta or {}, ensure_ascii=False)),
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
    cols = ["id","ticket","symbol","direction","entry","exit","sl","tp","lot","pnl","r_multiple","opened_at_utc","closed_at_utc","strategy","label","notes","meta_json"]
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
    with p.open("r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            record_trade(
                symbol=row.get("symbol") or "XAUUSD",
                direction=row.get("direction") or None,
                entry=_f(row.get("entry")), exit=_f(row.get("exit")), sl=_f(row.get("sl")), tp=_f(row.get("tp")),
                lot=_f(row.get("lot")), pnl=_f(row.get("pnl")), r_multiple=_f(row.get("r_multiple")),
                opened_at_utc=row.get("opened_at_utc") or None, closed_at_utc=row.get("closed_at_utc") or None,
                strategy=row.get("strategy") or "v1", label=row.get("label") or "manual",
                notes=row.get("notes") or "", meta=_json(row.get("meta_json")), ticket=row.get("ticket") or None,
            )
            n += 1
    return {"imported": n, "path": str(p)}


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
