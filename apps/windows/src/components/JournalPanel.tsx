"use client";

import { useCallback, useEffect, useState } from "react";
import { JournalSignal, JournalStats, Trade, getJSON } from "@/lib/api";
import { money, num, pct } from "@/lib/format";

export default function JournalPanel({ refreshKey }: { refreshKey: number }) {
  const [stats, setStats] = useState<JournalStats | null>(null);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [signals, setSignals] = useState<JournalSignal[]>([]);
  const [tab, setTab] = useState<"trades" | "signals">("trades");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setErr(null);
    const [s, t, g] = await Promise.allSettled([
      getJSON<JournalStats>("/journal/stats"),
      getJSON<Trade[]>("/journal?limit=200"),
      getJSON<JournalSignal[]>("/signals?limit=200"),
    ]);
    if (s.status === "fulfilled") setStats(s.value);
    if (t.status === "fulfilled") setTrades(t.value ?? []);
    if (g.status === "fulfilled") setSignals(g.value ?? []);
    const failed = [s, t, g].find((x) => x.status === "rejected") as PromiseRejectedResult | undefined;
    if (failed) setErr(String(failed.reason?.message ?? failed.reason));
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  async function exportAs(kind: "json" | "csv") {
    setMsg(null);
    setErr(null);
    try {
      const res = await getJSON<{ path: string; trades?: number; signals?: number }>(`/journal/export/${kind}`);
      setMsg(`Export ${kind.toUpperCase()}: ${res.path}${res.trades !== undefined ? ` (${res.trades} trade)` : ""}`);
    } catch (e) {
      setErr(String((e as Error).message));
    }
  }

  return (
    <>
      {err && <div className="err">{err}</div>}
      {msg && <div className="banner info">{msg}</div>}

      <div className="grid3">
        <section className="card"><div className="stat"><b>{stats?.closed ?? 0}</b><span>Closed trade</span></div></section>
        <section className="card"><div className="stat"><b className={Number(stats?.net_r) >= 0 ? "good" : "bad"}>{num(stats?.net_r, 2)}R</b><span>Net R</span></div></section>
        <section className="card"><div className="stat"><b>{num(stats?.win_rate, 1)}%</b><span>Win rate</span></div></section>
      </div>

      <div className="grid3" style={{ marginTop: 16 }}>
        <section className="card"><div className="stat"><b>{num(stats?.profit_factor, 2)}</b><span>Profit factor</span></div></section>
        <section className="card"><div className="stat"><b>{num(stats?.expectancy_r, 3)}R</b><span>Expectancy</span></div></section>
        <section className="card"><div className="stat"><b className="bad">{num(stats?.max_dd_r, 2)}R</b><span>Max drawdown</span></div></section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 style={{ margin: 0 }}>Jurnal</h2>
          <div className="row">
            <button className={`btn small ${tab === "trades" ? "primary" : ""}`} onClick={() => setTab("trades")}>Trades</button>
            <button className={`btn small ${tab === "signals" ? "primary" : ""}`} onClick={() => setTab("signals")}>Signals</button>
            <button className="btn small" onClick={() => void exportAs("csv")}>Export CSV</button>
            <button className="btn small" onClick={() => void exportAs("json")}>Export JSON</button>
            <button className="btn small" onClick={() => void load()}>Refresh</button>
          </div>
        </div>

        <div className="scroll" style={{ marginTop: 10 }}>
          {tab === "trades" ? (
            <table>
              <thead>
                <tr>
                  <th>#</th><th>Symbol</th><th>Dir</th><th className="num">Entry</th><th className="num">Exit</th>
                  <th className="num">Lot</th><th className="num">P/L</th><th className="num">R</th><th>Label</th><th>Closed</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((t) => (
                  <tr key={t.id}>
                    <td>{t.id}</td>
                    <td>{t.symbol}</td>
                    <td>{t.direction ?? "-"}</td>
                    <td className="num">{num(t.entry, 2)}</td>
                    <td className="num">{num(t.exit, 2)}</td>
                    <td className="num">{num(t.lot, 2)}</td>
                    <td className={`num ${Number(t.pnl) >= 0 ? "good" : "bad"}`}>{t.pnl === null ? "-" : money(t.pnl)}</td>
                    <td className={`num ${Number(t.r_multiple) >= 0 ? "good" : "bad"}`}>{num(t.r_multiple, 2)}</td>
                    <td><span className="tag">{t.label}</span></td>
                    <td className="small muted">{t.closed_at_utc ?? "-"}</td>
                  </tr>
                ))}
                {trades.length === 0 && <tr><td colSpan={10} className="muted">Belum ada trade. Jalankan shadow di tab Sinyal.</td></tr>}
              </tbody>
            </table>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>#</th><th>Waktu</th><th>Dir</th><th className="num">Entry</th><th className="num">SL</th>
                  <th className="num">TP1</th><th className="num">RR net</th><th>Spread</th><th>Status</th><th>Mode</th>
                </tr>
              </thead>
              <tbody>
                {signals.map((s) => (
                  <tr key={s.id}>
                    <td>{s.id}</td>
                    <td className="small muted">{s.ts_utc}</td>
                    <td>{s.direction}</td>
                    <td className="num">{num(s.entry, 2)}</td>
                    <td className="num">{num(s.sl, 2)}</td>
                    <td className="num">{num(s.tp1, 2)}</td>
                    <td className="num">{num(s.rr_net, 2)}</td>
                    <td><span className="tag">{s.spread_tier ?? "-"}</span></td>
                    <td>{s.status}</td>
                    <td className="small muted">{s.mode}</td>
                  </tr>
                ))}
                {signals.length === 0 && <tr><td colSpan={10} className="muted">Belum ada sinyal tercatat.</td></tr>}
              </tbody>
            </table>
          )}
        </div>
      </section>

      <div className="small muted" style={{ marginTop: 10 }}>
        P/L harian/mingguan dihitung backend dari tabel journal (field pnl). Shadow trade = tanpa uang nyata.
      </div>
    </>
  );
}
