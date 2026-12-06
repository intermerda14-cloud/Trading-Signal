"""Replay parity: engine v1 kita vs engine referensi (D:/raipi/BTCXAU-AN/core).

Mode: causal bar-per-bar M15 (waktu sinyal = index i, entry mulai i+1), spread 0.0775.
Data: D:/raipi/TF/pa_mtf/data/xauusd_m1_clean_mt5.parquet

Jalankan:
  D:/raipi/Trading-Signal/backend/.venv/Scripts/python scripts/replay_parity_v1.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, r"D:\raipi\BTCXAU-AN")  # referensi

import pandas as pd
from app.strategies import v1_engine as our
from core.backtest import jalankan_backtest as ref_backtest


def load_m1():
    p = Path(r"D:/raipi/TF/pa_mtf/data/xauusd_m1_clean_mt5.parquet")
    df = pd.read_parquet(p)
    # ensure datetime index UTC
    if "time_utc" in df.columns:
        df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
        df = df.set_index("time_utc")
    elif "time" in df.columns:
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        df = df.set_index("time")
    df = df.sort_index()
    return df[["open", "high", "low", "close"]]


def resample(df):
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    frames = {
        "M1": df,
        "M5": df.resample("5min").agg(agg).dropna(),
        "M15": df.resample("15min").agg(agg).dropna(),
        "H1": df.resample("1h").agg(agg).dropna(),
        "H4": df.resample("4h").agg(agg).dropna(),
    }
    return frames


def to_bars(df):
    out = []
    for ts, row in df.iterrows():
        out.append({
            "time": int(ts.timestamp()),
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
        })
    return out


def norm_ref(trades):
    out = []
    for t in trades:
        # ref uses pandas Timestamp
        ws = t["waktu_sinyal"]
        we = t["waktu_entry"]
        wx = t["waktu_keluar"]
        def ts(v):
            return int(v.timestamp()) if hasattr(v, "timestamp") else int(pd.Timestamp(v).timestamp())
        out.append({
            "waktu_sinyal": ts(ws), "waktu_entry": ts(we), "waktu_keluar": ts(wx),
            "arah": t["arah"], "entry": round(float(t["entry"]),5), "sl": round(float(t["sl"]),5),
            "tp1": round(float(t["tp1"]),5), "hasil_r": round(float(t["hasil_r"]),3), "alasan": t["alasan"],
        })
    return out


def norm_our(trades):
    out = []
    for t in trades:
        out.append({
            "waktu_sinyal": int(t["waktu_sinyal"]), "waktu_entry": int(t["waktu_entry"]), "waktu_keluar": int(t["waktu_keluar"]),
            "arah": t["arah"], "entry": round(float(t["entry"]),5), "sl": round(float(t["sl"]),5),
            "tp1": round(float(t["tp1"]),5), "hasil_r": round(float(t["hasil_r"]),3), "alasan": t["alasan"],
        })
    return out


def compare(a, b):
    n = min(len(a), len(b))
    mismatches = []
    for i in range(n):
        if a[i] != b[i]:
            mismatches.append((i, a[i], b[i]))
            if len(mismatches) >= 10:
                break
    return mismatches, len(a), len(b)


def main():
    spread = 0.0775
    print("load M1...")
    df = load_m1()
    # focus on a manageable window for speed but still meaningful: 2024-01-01 onward
    df = df.loc["2024-01-01":]
    print("rows M1:", len(df))
    frames = resample(df)
    print({k: len(v) for k, v in frames.items()})

    print("run reference engine...")
    ref_trades, ref_sum = ref_backtest("XAUUSD", frames, timeframe="M15", history=250, max_hold=50, plan="A", spread=spread)
    print("ref:", ref_sum)

    print("run our engine...")
    our_frames = {k: to_bars(v) for k, v in frames.items() if k in ("M15","M5","H1","H4")}
    our_trades, our_sum = our.jalankan_backtest("XAUUSD", our_frames, timeframe="M15", history=250, max_hold=50, spread=spread)
    print("our:", our_sum)

    A = norm_ref(ref_trades)
    B = norm_our(our_trades)
    mism, na, nb = compare(A, B)
    print(f"count ref={na} our={nb} mismatches(shown up to 10)={len(mism)}")
    for i, ra, rb in mism:
        print("MISMATCH idx", i)
        print(" ref:", ra)
        print(" our:", rb)

    if na == nb and not mism:
        print("PARITY: PASS (identik pada window ini)")
        return 0
    else:
        print("PARITY: FAIL")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
