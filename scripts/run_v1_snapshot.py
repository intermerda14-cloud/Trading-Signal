"""Ambil snapshot sinyal v1 (Plan A) dari MT5 (READ-ONLY).
Jalankan dengan venv backend:
  D:/raipi/Trading-Signal/backend/.venv/Scripts/python scripts/run_v1_snapshot.py
"""
from __future__ import annotations
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import load_settings
from app.services.strategy_service import v1_snapshot

def main():
    s = load_settings()
    snap = v1_snapshot(s)
    # print compact
    meta = snap.get("meta", {})
    sc = snap.get("scenario", {})
    sig = snap.get("signal")
    print("== META ==")
    print(json.dumps(meta, ensure_ascii=False))
    print("== STATUS ==")
    print(sc.get("signal_status"), "| trend:", sc.get("trend"), "| trigger:", sc.get("trigger"))
    a = sc.get("plan_a", {})
    print("== PLAN A ==")
    print(json.dumps({k:a.get(k) for k in ["order","entry","sl","tp1","rr","rr_net","spread_tier","spread_risk_pct"]}, ensure_ascii=False))
    print("== SIGNAL ==")
    print(json.dumps(sig, ensure_ascii=False))
    print("== WARNING ==")
    print(sc.get("warning"))

if __name__ == "__main__":
    main()
