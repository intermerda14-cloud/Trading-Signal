"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Bar, Liquidity, Snapshot, SymbolInfo, getJSON, qs } from "@/lib/api";
import { num, utc } from "@/lib/format";
import CandleChart, { Level, Zone } from "@/components/CandleChart";

const TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];
const TF_SEC: Record<string, number> = { M1: 60, M5: 300, M15: 900, M30: 1800, H1: 3600, H4: 14400, D1: 86400 };

function fmtCountdown(sec: number): string {
  if (sec < 0) sec = 0;
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function liquidityZones(liq: Liquidity | null): Zone[] {
  return (liq?.zones ?? []).map((z) => ({
    low: z.low,
    high: z.high,
    tone: z.side === "above" ? "warn" : "up",
    label:
      z.side === "above"
        ? `SELL ${z.touches}x · seller menunggu`
        : `BUY ${z.touches}x · buyer menunggu`,
    kind: "liquidity",
  }));
}

export function overlaysFromSnapshot(snap: Snapshot | null): { levels: Level[]; zones: Zone[] } {
  const sc = snap?.scenario;
  if (!sc || !snap?.signal) return { levels: [], zones: [] };
  const plan = sc.plan_a;
  const allLevels: Level[] = [
    { label: `Entry ${num(plan.entry, 2)}`, value: plan.entry, tone: "info" },
    { label: `SL ${num(plan.sl, 2)}`, value: plan.sl, tone: "down" },
    { label: `TP1 ${num(plan.tp1, 2)}`, value: plan.tp1, tone: "up" },
  ];
  const levels = allLevels.filter((l) => Number.isFinite(l.value) && l.value > 0);
  const zones: Zone[] = [
    { low: sc.support[0], high: sc.support[1], tone: "up" as const },
    { low: sc.resistance[0], high: sc.resistance[1], tone: "down" as const },
  ].filter((z) => Number.isFinite(z.low) && Number.isFinite(z.high));
  return { levels, zones };
}

export default function ChartPanel({ refreshKey }: { refreshKey: number }) {
  const [tf, setTf] = useState("M15");
  const [n, setN] = useState(200);
  const [bars, setBars] = useState<Bar[]>([]);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [liq, setLiq] = useState<Liquidity | null>(null);
  const [tick, setTick] = useState<SymbolInfo | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [now, setNow] = useState(() => Math.floor(Date.now() / 1000));
  const [showLiq, setShowLiq] = useState(true);
  const [clearKey, setClearKey] = useState(0);

  useEffect(() => {
    const t = setInterval(() => setNow(Math.floor(Date.now() / 1000)), 1000);
    return () => clearInterval(t);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setErr(null);
    setLiq(null);
    const [b, s, l, t] = await Promise.allSettled([
      getJSON<{ bars: Bar[]; count: number }>(`/mt5/bars${qs({ timeframe: tf, n })}`),
      getJSON<Snapshot>("/strategy/v1/snapshot"),
      getJSON<Liquidity>(`/market/liquidity${qs({ timeframe: tf, n })}`),
      getJSON<SymbolInfo>("/mt5/symbol"),
    ]);
    if (b.status === "fulfilled") setBars(b.value.bars ?? []);
    else setBars([]);
    if (s.status === "fulfilled") setSnap(s.value);
    setLiq(l.status === "fulfilled" ? l.value : null);
    if (t.status === "fulfilled") setTick(t.value);
    if (b.status === "rejected") setErr(String((b.reason as Error)?.message ?? b.reason));
    setLoading(false);
  }, [tf, n]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  useEffect(() => {
    const ms = tf === "M1" ? 5000 : 15000;
    const t = setInterval(() => {
      void load();
    }, ms);
    return () => clearInterval(t);
  }, [load, tf]);

  const last = bars.length ? bars[bars.length - 1] : null;
  const snapZones = overlaysFromSnapshot(snap);
  const levels = snapZones.levels;
  const zones: Zone[] = [...(showLiq ? liquidityZones(liq) : []), ...snapZones.zones];

  const countdown = useMemo(() => {
    const sec = TF_SEC[tf] ?? 900;
    if (!last) return null;
    const closeAt = last.time + sec;
    return { left: closeAt - now, sec, closeAt };
  }, [last, tf, now]);

  return (
    <>
      {err && <div className="err">Gagal ambil bar: {err}</div>}
      <section className="card">
        <div className="hd">
          <div className="row" style={{ gap: 10, alignItems: "baseline" }}>
            <span>Chart - {snap?.scenario?.symbol ?? tick?.name ?? "XAUUSD"} / {tf}</span>
            <b className="mono">{tick?.bid ? num(tick.bid, 2) : last ? num(last.close, 2) : "-"}</b>
            {tick?.bid && tick?.ask ? <span className="small muted">bid {num(tick.bid, 2)} / ask {num(tick.ask, 2)}</span> : null}
          </div>
          <div className="row">
            {TIMEFRAMES.map((t) => (
              <button key={t} className={`btn small ${t === tf ? "primary" : ""}`} onClick={() => setTf(t)}>
                {t}
              </button>
            ))}
            <select value={n} onChange={(e) => setN(Number(e.target.value))} aria-label="Jumlah bar">
              {[100, 200, 300, 500].map((v) => (
                <option key={v} value={v}>{v} bar</option>
              ))}
            </select>
            <button
              className={`btn small ${showLiq ? "primary" : ""}`}
              onClick={() => setShowLiq((v) => !v)}
              title="Tampilkan/sembunyikan zona likuiditas otomatis (per timeframe)"
            >
              {showLiq ? "Zona Otomatis: ON" : "Zona Otomatis: OFF"}
            </button>
            <button className="btn small" onClick={() => void load()} disabled={loading} title="Refresh data + hitung ulang zona untuk TF aktif">
              Refresh Zona
            </button>
            <button className="btn small" onClick={() => { setShowLiq(false); setLiq(null); setClearKey((k) => k + 1); }} title="Hapus zona likuiditas + gambar manual dari chart">
              Hapus Zona
            </button>
          </div>
        </div>

        {last && (
          <div className="row" style={{ marginBottom: 10 }}>
            <span className="tag num">O {num(last.open, 2)}</span>
            <span className="tag num">H {num(last.high, 2)}</span>
            <span className="tag num">L {num(last.low, 2)}</span>
            <span className={`tag num ${last.close >= last.open ? "ok" : "bad"}`}>C {num(last.close, 2)}</span>
            {countdown && (
              <span className={`tag ${countdown.left <= 30 ? "b-warn" : "b-info"}`} title={`Tutup candle ${tf} (UTC ${utc(countdown.closeAt)})`}>
                tutup {tf} {fmtCountdown(countdown.left)}
              </span>
            )}
            <span className="small muted">{utc(last.time)}</span>
            <span className="small muted">{bars.length} bar</span>
          </div>
        )}

        <div className="chartbox">
          <CandleChart key={`c-${tf}-${clearKey}`} bars={bars} levels={levels} zones={zones} height={380} allowDraw />
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          {snap?.signal ? (
            <>
              <span className="tag b-info">Entry</span>
              <span className="tag b-down">SL</span>
              <span className="tag b-up">TP1</span>
            </>
          ) : (
            <span className="small muted">Belum ada sinyal aktif.</span>
          )}
          {showLiq ? (
            <span className="tag b-warn">{liq?.zones?.length ?? 0} zona likuiditas otomatis · ATR {num(liq?.atr, 2)}</span>
          ) : (
            <span className="tag">Zona likuiditas disembunyikan</span>
          )}
          <span className="small muted">BUY = buyer menunggu di bawah harga · SELL = seller menunggu di atas harga · scroll zoom · tarik geser · Zona = gambar manual</span>
        </div>
      </section>
    </>
  );
}
