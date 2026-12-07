"""E2E demo check (Exness demo). Default DRY: no order.

Usage:
  python scripts/e2e_demo_check.py            # dry-run order_check only
  python scripts/e2e_demo_check.py --execute  # real demo order (magic 260406) + kill-switch cancel + persist checks

Safety:
- never touches orders/positions not magic 260406
- refuses non-demo server
- does not print secrets
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(str(ROOT))

from app.config import load_settings  # noqa: E402
from app.services.mt5_connector import MT5Connector  # noqa: E402
from app.services.kill_switch import get_state, activate, deactivate, restore_from_db  # noqa: E402
from app.db import get_conn  # noqa: E402
from app.services.api_auth import load_or_create_api_key  # noqa: E402

MAGIC = 260406
COMMENT = "st:e2e"


def w(lines, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def http_json(method: str, url: str, *, headers=None, body=None, timeout=10):
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers = {**(headers or {}), "Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", errors="replace")
        return r.status, (json.loads(raw) if raw else None)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true", help="Place real demo pending order (magic 260406) then cancel via kill-switch")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = Path(args.report) if args.report else (ROOT / "audit_out" / f"e2e_{ts}.txt")
    lines = [f"E2E DEMO CHECK {datetime.now(timezone.utc).isoformat()}", f"mode={'EXECUTE' if args.execute else 'DRY'}"]
    ok = True

    s = load_settings()
    c = MT5Connector(s.mt5)
    info = c.account_safe() or {}
    server = str(info.get("server") or s.mt5.server or "")
    login = info.get("login") if info.get("login") is not None else s.mt5.login
    tm = info.get("trade_mode")
    trade_mode = "" if tm is None else str(tm)
    lines.append(f"profile={s.profile} symbol={s.mt5.symbol} server={server} login={login} trade_mode={trade_mode} app_mode={s.app.mode}")

    server_l = server.lower()
    is_demo = ("demo" in server_l) or ("trial" in server_l)
    if not is_demo or "live" in server_l and "demo" not in server_l and "trial" not in server_l:
        lines.append("FAIL: bukan akun demo (guard stop)")
        w(lines, report)
        print(report)
        return 2

    # baseline pending count (all) and app-magic count
    orders_before = c.orders_safe(s.mt5.symbol)
    app_magic_before = [o for o in orders_before if int(o.get("magic") or 0) == MAGIC]
    lines.append(f"orders_before={len(orders_before)} app_magic_before={len(app_magic_before)}")

    # dry-run: order_check BUY LIMIT 0.01 lot 3% below ask
    si = c.symbol_info_safe(s.mt5.symbol) or {}
    ask = float(si.get("ask") or 0)
    if ask <= 0:
        lines.append("FAIL: ask unavailable")
        w(lines, report); print(report); return 2
    price = round(ask * 0.97, 2)
    check = c.place_pending_order(symbol=s.mt5.symbol, direction="BUY", lot=0.01, entry=price, sl=round(price - 5, 2), tp=round(price + 5, 2), comment=COMMENT, magic=MAGIC, dry_run=True)
    lines.append(f"dry_run_order_check price={price} ok={check.get('ok')} retcode={check.get('retcode')} comment={check.get('retcode_comment')} guard={check.get('guard')} error={check.get('error')}")
    if not check.get("ok"):
        lines.append("FAIL: order_check gagal")
        ok = False

    orders_after_check = c.orders_safe(s.mt5.symbol)
    if len(orders_after_check) != len(orders_before):
        lines.append(f"FAIL: order count changed after dry-run before={len(orders_before)} after={len(orders_after_check)}")
        ok = False
    else:
        lines.append("PASS: dry-run no order count change")

    if not args.execute:
        lines.append("SKIP: --execute not set (no real order placed)")
        lines.append("RESULT=" + ("PASS" if ok else "FAIL"))
        w(lines, report); print(report); return 0 if ok else 1

    # EXECUTE: place real demo pending limit (far from price)
    send = c.place_pending_order(symbol=s.mt5.symbol, direction="BUY", lot=0.01, entry=price, sl=round(price - 5, 2), tp=round(price + 5, 2), comment=COMMENT, magic=MAGIC, dry_run=False)
    lines.append(f"execute_send ok={send.get('ok')} retcode={send.get('retcode')} order={send.get('order')} deal={send.get('deal')} error={send.get('error')}")
    if not send.get("ok"):
        lines.append("FAIL: order_send gagal")
        ok = False
    else:
        time.sleep(2)
        orders_now = c.orders_safe(s.mt5.symbol)
        mine = [o for o in orders_now if int(o.get("magic") or 0) == MAGIC]
        lines.append(f"orders_after_send={len(orders_now)} app_magic_after_send={len(mine)}")
        match = None
        for o in mine:
            if str(o.get("comment") or "") == COMMENT:
                match = o
                break
        if not match and mine:
            match = mine[-1]
        if not match:
            lines.append("FAIL: pending order magic 260406 tidak ditemukan setelah send")
            ok = False
        else:
            sl_ok = abs(float(match.get('sl') or 0) - round(price - 5, 2)) < 0.02
            tp_ok = abs(float(match.get('tp') or 0) - round(price + 5, 2)) < 0.02
            lot_ok = abs(float(match.get('volume') or 0) - 0.01) < 0.001
            magic_ok = int(match.get('magic') or 0) == MAGIC
            comment_ok = str(match.get('comment') or '') == COMMENT
            lines.append(f"verify ticket={match.get('ticket')} lot={match.get('volume')} sl={match.get('sl')} tp={match.get('tp')} magic={match.get('magic')} comment={match.get('comment')}")
            lines.append(f"verify_checks lot={lot_ok} sl={sl_ok} tp={tp_ok} magic={magic_ok} comment={comment_ok}")
            if not all([lot_ok, sl_ok, tp_ok, magic_ok, comment_ok]):
                lines.append("FAIL: verifikasi field order gagal")
                ok = False
            else:
                lines.append("PASS: order demo terverifikasi")

        # kill switch activate => cancel pending app-magic 260406
        st = activate("e2e kill switch test", by="e2e")
        lines.append(f"kill_switch_active={st.active}")
        time.sleep(2)
        orders_after_ks = c.orders_safe(s.mt5.symbol)
        mine_after = [o for o in orders_after_ks if int(o.get("magic") or 0) == MAGIC]
        lines.append(f"app_magic_after_killswitch={len(mine_after)}")
        if mine_after:
            lines.append("FAIL: pending order app-magic masih ada setelah kill-switch")
            ok = False
        else:
            lines.append("PASS: kill-switch cancel app-magic pending")

        # journal/telegram recorded (best-effort evidence)
        try:
            conn = get_conn()
            n = conn.execute("SELECT COUNT(*) FROM journal_trades").fetchone()[0]
            lines.append(f"journal_rows={n}")
            conn.close()
        except Exception as e:
            lines.append(f"WARN: journal check error {type(e).__name__}")
        lines.append("INFO: Telegram record check = lihat log/telegram send; script tidak assert secret")

    # persistence / resume auth checks
    restore = restore_from_db()
    lines.append(f"kill_switch_restored_active={restore.active}")
    # /resume admin check via local API if backend running
    try:
        status, body = http_json("GET", "http://127.0.0.1:8000/api/v1/health")
        lines.append(f"backend_health_status={status}")
        # no admin id configured => non-admin should be rejected by handler logic check indirectly not possible via http; report note
        lines.append("INFO: /resume admin/non-admin Telegram command perlu admin_user_ids (nanti menyusul).")
    except Exception as e:
        lines.append(f"WARN: backend health check failed: {type(e).__name__}")

    lines.append("RESULT=" + ("PASS" if ok else "FAIL"))
    w(lines, report)
    print(str(report))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
