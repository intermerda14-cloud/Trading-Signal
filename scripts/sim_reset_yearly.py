"""Exact reset-yearly $3000 simulation from full 2018-2026 backtest (our engine).
Writes docs/sim_reset_yearly_3000.md
Run: D:/raipi/Trading-Signal/backend/.venv/Scripts/python scripts/sim_reset_yearly.py
"""
from __future__ import annotations
import sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"backend"))
import pandas as pd
from app.strategies import v1_engine as our

p = Path(r"D:/raipi/TF/pa_mtf/data/xauusd_m1_clean_mt5.parquet")
df = pd.read_parquet(p)
df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
df = df.set_index("time_utc").sort_index()
df = df[["open","high","low","close"]].loc["2018-01-01":"2026-12-02"]
agg = {"open":"first","high":"max","low":"min","close":"last"}
frames = {tf: df.resample(rule).agg(agg).dropna() for tf,rule in [("M15","15min"),("M5","5min"),("H1","1h"),("H4","4h")]}
def to_bars(d):
    out=[]
    for ts,row in d.iterrows():
        out.append({"time":int(ts.timestamp()),"open":float(row.open),"high":float(row.high),"low":float(row.low),"close":float(row.close)})
    return out
our_frames = {k:to_bars(v) for k,v in frames.items()}
trades, summary = our.jalankan_backtest("XAUUSD", our_frames, timeframe="M15", history=250, max_hold=50, spread=0.0775)

lines = []
lines.append("# Simulasi v1 (Plan A) - $3000 reset tiap tahun")
lines.append("")
lines.append("Sumber: backtest engine v1 (causal, M15, Plan A) pada data MT5 XAUUSDm M1 2018-01-01..2026-12-02.")
lines.append("Biaya: ECN ekivalen 0.0775 USD/oz. 2026 parsial s/d 2026-12-02.")
lines.append("Asumsi: reset modal $3000 tiap awal tahun; compounding DI DALAM tahun; tidak ada slippage/requote/news filter.")
lines.append("")
lines.append(f"Summary backtest: {json.dumps(summary)}")
lines.append("")

for risk in [0.20,0.25,0.5]:
    lines.append(f"## Risiko {risk:.2f}% / trade (start $3000 tiap tahun)")
    lines.append("")
    lines.append("| Tahun | Trade | W/L | Net R | Modal awal | Akhir | P/L | Return | Max DD tahun |")
    lines.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    by={}
    for t in trades:
        yr = pd.Timestamp(int(t["waktu_keluar"]), unit="s", tz="UTC").year
        by.setdefault(yr, []).append(t)
    tot_pnl=0
    for yr in sorted(by):
        eq=3000.0; peak=3000.0; maxdd=0.0; wins=loss=sumr=0.0
        for t in by[yr]:
            r=float(t["hasil_r"])
            eq = eq * (1 + (risk/100.0)*r)
            peak=max(peak,eq); maxdd=max(maxdd,(peak-eq)/peak*100)
            sumr+=r
            if r>0: wins+=1
            else: loss+=1
        pnl=eq-3000.0; tot_pnl+=pnl
        lines.append(f"| {yr} | {len(by[yr])} | {wins}/{loss} | {sumr:+.2f} | $3,000.00 | ${eq:,.2f} | ${pnl:+,.2f} | {(eq/3000-1)*100:+.2f}% | -{maxdd:.2f}% |")
    lines.append(f"| **Total** | **{len(trades)}** |  | **{summary.get('net_r',0):+}** |  |  | **${tot_pnl:+,.2f}** |  |  |")
    lines.append("")

out = "\n".join(lines)
(ROOT/"docs/sim_reset_yearly_3000.md").write_text(out, encoding="utf-8")
print(out)
