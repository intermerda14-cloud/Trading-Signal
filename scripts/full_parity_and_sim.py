"""Full 2018-2026 parity (our vs ref) + reset-yearly $3000 sim. Writes docs/full_parity_and_sim.txt.
Run: D:/raipi/Trading-Signal/backend/.venv/Scripts/python scripts/full_parity_and_sim.py
"""
from __future__ import annotations
import sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"backend"))
sys.path.insert(0, r"D:\raipi\BTCXAU-AN")
import pandas as pd
from app.strategies import v1_engine as our
from core.backtest import jalankan_backtest as ref_backtest

out_lines=[]
def log(*a):
    s=" ".join(str(x) for x in a)
    print(s, flush=True)
    out_lines.append(s)

p = Path(r"D:/raipi/TF/pa_mtf/data/xauusd_m1_clean_mt5.parquet")
df = pd.read_parquet(p)
df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
df = df.set_index("time_utc").sort_index()
START = sys.argv[1] if len(sys.argv) > 1 else "2018-01-01"
END = sys.argv[2] if len(sys.argv) > 2 else "2026-12-02"
df = df[["open","high","low","close"]].loc[START:END]
log("window", START, END)
agg = {"open":"first","high":"max","low":"min","close":"last"}
frames = {tf: df.resample(rule).agg(agg).dropna() for tf,rule in [("M15","15min"),("M5","5min"),("H1","1h"),("H4","4h")]}
log("bars", {k:len(v) for k,v in frames.items()})

spread=0.0775
log("running reference...")
ref_trades, ref_sum = ref_backtest("XAUUSD", frames, timeframe="M15", history=250, max_hold=50, plan="A", spread=spread)
log("REF", json.dumps(ref_sum))

def to_bars(d):
    out=[]
    for ts,row in d.iterrows():
        out.append({"time":int(ts.timestamp()),"open":float(row.open),"high":float(row.high),"low":float(row.low),"close":float(row.close)})
    return out
our_frames = {k:to_bars(v) for k,v in frames.items()}
log("running our engine...")
our_trades, our_sum = our.jalankan_backtest("XAUUSD", our_frames, timeframe="M15", history=250, max_hold=50, spread=spread)
log("OUR", json.dumps(our_sum))

# compare
def norm_ref(trades):
    out=[]
    for t in trades:
        def ts(v): return int(v.timestamp()) if hasattr(v,"timestamp") else int(pd.Timestamp(v).timestamp())
        out.append((ts(t["waktu_sinyal"]),ts(t["waktu_entry"]),ts(t["waktu_keluar"]),t["arah"],round(float(t["entry"]),5),round(float(t["sl"]),5),round(float(t["tp1"]),5),round(float(t["hasil_r"]),3),t["alasan"]))
    return out
def norm_our(trades):
    out=[]
    for t in trades:
        out.append((int(t["waktu_sinyal"]),int(t["waktu_entry"]),int(t["waktu_keluar"]),t["arah"],round(float(t["entry"]),5),round(float(t["sl"]),5),round(float(t["tp1"]),5),round(float(t["hasil_r"]),3),t["alasan"]))
    return out
A=norm_ref(ref_trades); B=norm_our(our_trades)
mism=[(i,A[i],B[i]) for i in range(min(len(A),len(B))) if A[i]!=B[i]]
log(f"count ref={len(A)} our={len(B)} mismatches={len(mism)}")
for m in mism[:10]:
    log("MISMATCH", m)
if len(A)==len(B) and not mism:
    log(f"PARITY: PASS ({START}..{END})")
else:
    log("PARITY: FAIL")

# reset-yearly sim
for risk in [0.20,0.25,0.5]:
    log(f"\n=== RESET EACH YEAR | start 3000 | risk {risk}% ===")
    by={}
    for t in our_trades:
        yr = pd.Timestamp(int(t["waktu_keluar"]), unit="s", tz="UTC").year
        by.setdefault(yr, []).append(t)
    tot_pnl=0
    for yr in sorted(by):
        eq=3000.0; peak=3000.0; maxdd=0.0; wins=loss=sumr=0
        for t in by[yr]:
            r=float(t["hasil_r"])
            eq = eq * (1 + (risk/100.0)*r)
            peak=max(peak,eq); maxdd=max(maxdd,(peak-eq)/peak*100)
            sumr+=r
            if r>0: wins+=1
            else: loss+=1
        pnl=eq-3000.0; tot_pnl+=pnl
        log(json.dumps({"year":yr,"trades":len(by[yr]),"wins":wins,"loss":loss,"netR":round(sumr,2),"start":3000.0,"end":round(eq,2),"pnl":round(pnl,2),"ret_pct":round((eq/3000-1)*100,2),"maxDD_pct":round(maxdd,2)}))
    log("TOTAL_PNL "+str(round(tot_pnl,2)))

OUT = ROOT/("docs/full_parity_and_sim.txt" if START == "2018-01-01" and END == "2026-12-02" else f"docs/parity_{START}_{END}.txt")
OUT.write_text("\n".join(out_lines), encoding="utf-8")
log("wrote", OUT)
