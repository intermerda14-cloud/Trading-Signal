"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Account,
  Bar,
  Config,
  Flag,
  Health,
  JournalSignal,
  JournalStats,
  Liquidity,
  NewsUpcoming,
  PnL,
  RiskState,
  Snapshot,
  SymbolInfo,
  Trade,
  getJSON,
  patchJSON,
  qs,
} from "@/lib/api";
import { money, num, pct, trendClass, utc } from "@/lib/format";
import CandleChart from "@/components/CandleChart";
import { overlaysFromSnapshot, liquidityZones } from "@/components/ChartPanel";
const TF_SEC: Record<string, number> = { M1: 60, M5: 300, M15: 900, M30: 1800, H1: 3600, H4: 14400, D1: 86400 };
function fmtCountdown(sec: number): string {
  if (sec < 0) sec = 0;
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

const TODAY = () => new Date().toISOString().slice(0, 10);

function hms(sec: number): string {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  return [h, m, s].map((v) => String(v).padStart(2, "0")).join(":");
}

function dirOf(raw?: string | null): string {
  const d = (raw || "").toUpperCase();
  if (d.startsWith("BUY") || d === "LONG") return "BUY";
  if (d.startsWith("SELL") || d === "SHORT") return "SELL";
  return "-";
}

function statusBadge(status?: string | null): { label: string; cls: string } {
  const s = (status || "").toUpperCase();
  if (s.startsWith("VALID")) return { label: "Aktif", cls: "b-up" };
  if (s.includes("SHADOW")) return { label: "Shadow", cls: "b-info" };
  if (s.includes("EXPIRE")) return { label: "Kedaluwarsa", cls: "b-warn" };
  if (s.includes("SL")) return { label: "SL kena", cls: "b-down" };
  if (s.includes("TP")) return { label: "TP1 tercapai", cls: "b-up" };
  return { label: status || "-", cls: "b-info" };
}

type TableRow = {
  key: string;
  ts: number;
  time: string;
  trigger: string;
  ageMin: number | null;
  source: string;
  dir: string;
  entry: number | null;
  status: string;
  statusCls: string;
  result: number | null;
  reason: string;
};

export default function DashboardPanel({
  health,
  cfg,
  refreshKey,
  onRefresh,
  isLive,
}: {
  health: Health | null;
  cfg: Config | null;
  refreshKey: number;
  onRefresh: () => void;
  isLive: boolean;
}) {
  const [account, setAccount] = useState<Account | null>(null);
  const [symbol, setSymbol] = useState<SymbolInfo | null>(null);
  const [risk, setRisk] = useState<RiskState | null>(null);
  const [pnl, setPnl] = useState<PnL | null>(null);
  const [stats, setStats] = useState<JournalStats | null>(null);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [bars, setBars] = useState<Bar[]>([]);
  const [signals, setSignals] = useState<JournalSignal[]>([]);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [flags, setFlags] = useState<Flag[]>([]);
  const [news, setNews] = useState<NewsUpcoming | null>(null);
  const [newsDecision, setNewsDecision] = useState<any>(null);
  const [liq, setLiq] = useState<Liquidity | null>(null);
  const [showLiq, setShowLiq] = useState(true);
  const [tf, setTf] = useState("M15");
  const [now, setNow] = useState(() => Date.now());
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setErr(null);
    setLiq(null);
    const results = await Promise.allSettled([
      getJSON<Account>("/mt5/account"),
      getJSON<SymbolInfo>("/mt5/symbol"),
      getJSON<RiskState>("/risk/status"),
      getJSON<PnL>("/risk/pnl").catch(() => ({ balance: 0, daily_pnl: 0, weekly_pnl: 0, daily_loss_pct: 0, weekly_loss_pct: 0 } as PnL)),
      getJSON<JournalStats>("/journal/stats"),
      getJSON<Snapshot>("/strategy/v1/snapshot"),
      getJSON<{ bars: Bar[] }>(`/mt5/bars${qs({ timeframe: tf, n: 160 })}`),
      getJSON<JournalSignal[]>("/signals?limit=20"),
      getJSON<Trade[]>("/journal?limit=20"),
      getJSON<Flag[]>("/flags"),
      getJSON<NewsUpcoming>("/news/upcoming?limit=8&xauusd_only=true&impact=high"),
      getJSON<Liquidity>(`/market/liquidity${qs({ timeframe: tf, n: 300 })}`),
      getJSON<any>("/news/decision"),
    ]);
    const [a, s, r, p, st, sn, b, sg, tr, fl, nw, ld, nd] = results;
    if (a.status === "fulfilled") setAccount(a.value);
    if (s.status === "fulfilled") setSymbol(s.value);
    if (r.status === "fulfilled") setRisk(r.value);
    if (p.status === "fulfilled") setPnl(p.value);
    if (st.status === "fulfilled") setStats(st.value);
    if (sn.status === "fulfilled") setSnap(sn.value);
    if (b.status === "fulfilled") setBars(b.value.bars ?? []);
    if (sg.status === "fulfilled") setSignals(sg.value ?? []);
    if (tr.status === "fulfilled") setTrades(tr.value ?? []);
    if (fl.status === "fulfilled") setFlags(fl.value ?? []);
    if (nw.status === "fulfilled") setNews(nw.value);
    if (nd.status === "fulfilled") setNewsDecision(nd.value);
    setLiq(ld.status === "fulfilled" ? ld.value : null);
    const failed = results.find((x) => x.status === "rejected") as PromiseRejectedResult | undefined;
    if (failed) setErr(String(failed.reason?.message ?? failed.reason));
  }, [tf]);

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

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  async function toggleKill() {
    if (!risk) return;
    setBusy(true);
    try {
      const next = risk.kill_switch.active
        ? await fetch("/api/v1/risk/kill-switch/deactivate", { method: "POST" }).then((r) => r.json())
        : await fetch("/api/v1/risk/kill-switch/activate?reason=manual", { method: "POST" }).then((r) => r.json());
      setRisk(next.kill_switch ? { ...risk, kill_switch: next.kill_switch } : risk);
      onRefresh();
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function toggleFlag(key: string, enabled: boolean) {
    setBusy(true);
    try {
      const updated = await patchJSON<Flag>(`/flags/${key}`, { enabled });
      setFlags((prev) => prev.map((f) => (f.key === key ? updated : f)));
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  }

  const sc = snap?.scenario;
  const plan = sc?.plan_a;
  const { levels, zones } = overlaysFromSnapshot(snap);
  const chartZones = [...(showLiq ? liquidityZones(liq) : []), ...zones];
  const signalActive = Boolean(snap?.signal);
  const lastBar = bars.length ? bars[bars.length - 1] : null;
  const tfSec = TF_SEC[tf] ?? 900;
  const candleLeft = lastBar ? lastBar.time + tfSec - Math.floor(now / 1000) : null;

  const hold = Number(sc?.max_hold_seconds ?? 45000) || 45000;
  const triggerSec = Number(sc?.trigger_waktu);
  const countdown =
    signalActive && Number.isFinite(triggerSec) && triggerSec > 0
      ? Math.max(0, Math.floor(triggerSec + hold - now / 1000))
      : null;
  const progress =
    signalActive && Number.isFinite(triggerSec) && triggerSec > 0
      ? Math.min(100, Math.max(0, ((now / 1000 - triggerSec) / hold) * 100))
      : 0;

  const rows = useMemo<TableRow[]>(() => {
    const parseTs = (v: unknown): number => {
      if (v === null || v === undefined || v === "") return 0;
      if (typeof v === "number") return v > 1e12 ? v : v * 1000;
      const s = String(v).trim();
      if (!s) return 0;
      const asNum = Number(s);
      if (Number.isFinite(asNum) && asNum > 0) return asNum > 1e12 ? asNum : asNum * 1000;
      const d = Date.parse(s);
      return Number.isFinite(d) ? d : 0;
    };
    const fmtTs = (v: unknown): string => {
      const ms = parseTs(v);
      if (!ms) return "-";
      return new Date(ms).toISOString().replace("T", " ").slice(5, 16);
    };
    const parseReason = (raw: unknown): any => {
      if (!raw) return {};
      if (typeof raw === "object") return raw as any;
      try { return JSON.parse(String(raw)); } catch { return {}; }
    };

    const fromSignals: TableRow[] = signals.map((s) => {
      const ts = parseTs(s.ts_utc);
      const reason = parseReason((s as any).reason_json);
      const triggerRaw = reason?.trigger_waktu ?? reason?.trigger_time ?? reason?.risk?.signal?.trigger_waktu ?? null;
      const triggerMs = parseTs(triggerRaw);
      const ageMin = triggerMs ? Math.max(0, Math.round((Date.now() - triggerMs) / 60000)) : (ts ? Math.max(0, Math.round((Date.now() - ts) / 60000)) : null);
      const reasonText = reason?.reject_reason || reason?.decision || reason?.reason || (s.status || "");
      const b = statusBadge(s.status);
      return {
        key: `s${s.id}`,
        ts,
        time: fmtTs(s.ts_utc),
        trigger: triggerMs ? fmtTs(triggerRaw) : "-",
        ageMin,
        source: "signal",
        dir: dirOf(s.direction),
        entry: s.entry,
        status: b.label,
        statusCls: b.cls,
        result: null,
        reason: String(reasonText || "-").slice(0, 80),
      };
    });
    const fromTrades: TableRow[] = trades.map((t) => {
      const raw = t.closed_at_utc ?? t.opened_at_utc;
      const ts = parseTs(raw);
      const r = t.r_multiple === null ? null : Number(t.r_multiple);
      const b =
        r === null
          ? { label: "Terbuka", cls: "b-info" }
          : r > 0
            ? { label: "Profit", cls: "b-up" }
            : r < 0
              ? { label: "SL kena", cls: "b-down" }
              : { label: "BE", cls: "b-warn" };
      return {
        key: `t${t.id}`,
        ts,
        time: fmtTs(raw),
        trigger: "-",
        ageMin: ts ? Math.max(0, Math.round((Date.now() - ts) / 60000)) : null,
        source: t.label ? `trade:${t.label}` : "trade",
        dir: dirOf(t.direction),
        entry: t.entry,
        status: b.label,
        statusCls: b.cls,
        result: r,
        reason: t.notes || t.strategy || "-",
      };
    });
    return [...fromTrades, ...fromSignals].sort((x, y) => y.ts - x.ts).slice(0, 12);
  }, [signals, trades]);

  const todayRows = rows.filter((r) => {
    if (!r.ts) return false;
    return new Date(r.ts).toISOString().slice(0, 10) === TODAY();
  });
  const shownRows = todayRows.length ? todayRows : rows;

  const fillRate = stats?.fill_rate_30d;
  const autoBlocked = isLive && !(flags.find((f) => f.key === "auto_execution")?.enabled ?? false);
  const flagMap = useMemo(() => new Map(flags.map((f) => [f.key, f])), [flags]);

  return (
    <>
      {err && <div className="err">Sebagian data gagal dimuat: {err}</div>}

      <div className="grid4">
        <section className="card kpi">
          <div className="hd">Ekuitas {cfg?.app?.mode ?? "shadow"}</div>
          <b>{account ? money(account.equity) : "-"}</b>
          <span className="small muted">balance {account ? money(account.balance) : "-"}</span>
        </section>
        <section className="card kpi">
          <div className="hd">P/L hari ini</div>
          <b className={Number(pnl?.daily_pnl) >= 0 ? "good" : "bad"}>{pnl ? money(pnl.daily_pnl) : "-"}</b>
          <span className="small muted">{pnl ? `${pct(pnl.daily_loss_pct)} dari jurnal` : "dari jurnal"}</span>
        </section>
        <section className="card kpi">
          <div className="hd">Fill rate (30 hari)</div>
          <b>{typeof fillRate === "number" ? `${num(fillRate, 1)}%` : "-"}</b>
          <span className="small muted">
            {stats ? `${stats.filled_30d ?? 0} terisi / ${stats.signals_30d ?? 0} sinyal` : "target minimal 85%"}
          </span>
        </section>
        <section className="card kpi">
          <div className="hd">Drawdown</div>
          <b className="bad">{stats ? `${num(stats.max_dd_r, 2)}R` : "-"}</b>
          <span className="small muted">batas P95 22%</span>
        </section>
      </div>

      <section className="card col8">
        <div className="hd">
          <span>
            {sc?.symbol ?? symbol?.name ?? cfg?.mt5?.symbol ?? "XAUUSD"} - {tf}
          </span>
          <div className="row">
            {["M1", "M5", "M15", "H1", "H4"].map((t) => (
              <button key={t} className={`btn small ${t === tf ? "primary" : ""}`} onClick={() => setTf(t)}>
                {t}
              </button>
            ))}
            <button className={`btn small ${showLiq ? "primary" : ""}`} onClick={() => setShowLiq((v) => !v)} title="Tampilkan/sembunyikan zona likuiditas">
              {showLiq ? "Zona ON" : "Zona OFF"}
            </button>
            <button className="btn small" onClick={() => { setShowLiq(false); setLiq(null); }} title="Hapus zona dari chart">Hapus Zona</button>
          </div>
        </div>
        <div className="row" style={{ marginBottom: 10 }}>
          <span className={trendClass(sc?.trend)} style={{ fontWeight: 500 }}>tren {sc?.trend ?? "-"}</span>
          <span className="tag">{sc?.trigger ?? "-"}</span>
          <span className="tag">{sc?.signal_status ?? "-"}</span>
          {candleLeft !== null && (
            <span className={`tag ${candleLeft <= 30 ? "b-warn" : "b-info"}`}>tutup {tf} {fmtCountdown(candleLeft)}</span>
          )}
          <span className="small muted">{sc ? utc(sc.trigger_waktu) : "-"}</span>
        </div>
        <div className="chartbox">
          <CandleChart key={`d-${tf}-${showLiq ? "on" : "off"}`} bars={bars} levels={levels} zones={chartZones} height={320} />
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          {signalActive ? (
            <>
              <span className="tag b-info">Entry {num(plan?.entry, 2)}</span>
              <span className="tag b-down">SL {num(plan?.sl, 2)}</span>
              <span className="tag b-up">TP1 {num(plan?.tp1, 2)}</span>
              <span className="tag">RR net 1:{num(plan?.rr_net, 2)}</span>
              <span className="tag">{plan?.spread_tier ?? "-"}</span>
            </>
          ) : (
            <span className="small muted">Belum ada sinyal aktif. Zona = area likuiditas (bukan sinyal).</span>
          )}
        </div>
      </section>

      <aside className="col4 stack">
        <section className="card" style={{ boxShadow: "var(--glow)" }}>
          <div className="hd">
            <span>Sinyal aktif</span>
            <span className={`badge ${signalActive ? (dirOf(snap?.signal?.arah) === "BUY" ? "b-up" : "b-down") : "b-info"}`}>
              {signalActive ? (dirOf(snap?.signal?.arah) === "BUY" ? "BUY LIMIT" : "SELL LIMIT") : "BELUM ADA"}
            </span>
          </div>
          <div className="steps" aria-hidden>
            <i className={signalActive ? "c" : ""} />
            <i />
            <i />
          </div>
          <div className="small muted" style={{ display: "flex", justifyContent: "space-between" }}>
            <span>Pending</span>
            <span>Terisi</span>
            <span>TP1</span>
          </div>
          <div className="cellgrid" style={{ marginTop: 12 }}>
            <div className="cell"><span>Entry</span><b>{num(plan?.entry, 2)}</b></div>
            <div className="cell"><span>SL</span><b className="bad">{num(plan?.sl, 2)}</b></div>
            <div className="cell"><span>TP1</span><b className="good">{num(plan?.tp1, 2)}</b></div>
            <div className="cell"><span>RR net</span><b>1 : {num(plan?.rr_net, 2)}</b></div>
          </div>
          <div className="hd" style={{ margin: "12px 0 8px" }}>
            <span>Kedaluwarsa</span>
            <span className="num">{countdown === null ? "--:--:--" : hms(countdown)}</span>
          </div>
          <div className="bar">
            <span style={{ width: `${progress.toFixed(1)}%` }} />
          </div>
          <p className="small muted" style={{ lineHeight: 1.6, margin: "12px 0 0" }}>
            {sc?.warning || plan?.catatan || plan?.note || "Menunggu kondisi tren dan trigger."}
          </p>
        </section>

        <section className="card">
          <div className="hd">
            <span>News / Lane</span>
            {(() => {
              const ln = (typeof (newsDecision as any)?.lane === "string" ? (newsDecision as any).lane : (newsDecision?.lane as any)?.lane) || (newsDecision?.lane_state as any)?.lane || "DAILY";
              const blocked = !!newsDecision?.daily_blocked || !!(newsDecision?.lane_state as any)?.daily_blocked;
              const cls = ln === "PRE_NEWS" || ln === "AFTER_NEWS" || ln === "NO_TRADE_NEWS_WINDOW" ? "b-warn" : "b-info";
              return <span className={`badge ${cls}`}>{blocked ? `BLOK DAILY (${ln})` : ln}</span>;
            })()}
          </div>
          <div className="small" style={{ lineHeight: 1.7, marginBottom: 8 }}>
            <div><span className="muted">Decision: </span><b>{newsDecision?.decision ?? "-"}</b></div>
            <div><span className="muted">Plan: </span>{newsDecision?.planned_direction ?? "-"}</div>
            {newsDecision?.gate_reasons?.length ? (
              <div className="muted" style={{ marginTop: 4 }}>
                {newsDecision.gate_reasons.map((g: string, i: number) => <div key={i}>- {g}</div>)}
              </div>
            ) : null}
          </div>
          <div className="hd" style={{ marginTop: 4 }}><span className="small muted">Event berikutnya</span><span className="small muted">{news?.source ?? "-"}</span></div>
          {news?.events?.length ? (
            news.events.slice(0, 3).map((ev) => {
              const left = Math.max(0, Math.floor((Date.parse(ev.time_utc) - now) / 1000));
              return (
                <div className="lrow" key={`${ev.title}-${ev.time_utc}`}>
                  <span>{ev.title}{ev.actual ? ` (A:${ev.actual})` : ev.forecast ? ` (F:${ev.forecast})` : ""}</span>
                  <span className="num muted">{hms(left)}</span>
                </div>
              );
            })
          ) : (
            <div className="small muted" style={{ lineHeight: 1.6 }}>
              {news && !news.enabled ? "Kalender berita nonaktif (flag news_calendar OFF)." : "Belum ada event high-impact terjadwal."}
        <div className="small muted" style={{ marginTop: 4 }}>
          Hanya event high-impact USD (FOMC/CPI/NFP) yang ditampilkan. Event pair lain hanya
          berpengaruh tidak langsung ke XAUUSD/BTCUSD lewat USD/DXY.
        </div>
              {sc?.news_status ? ` ${sc.news_status}` : ""}
            </div>
          )}
        </section>

        <section className="card">
          <div className="hd">
            <span>Kontrol fitur</span>
            <span className={risk?.kill_switch.active ? "tag bad" : "tag ok"}>
              {risk?.kill_switch.active ? "KILL AKTIF" : "NORMAL"}
            </span>
          </div>
          {[
            { key: "telegram_bot", label: "Kirim ke Telegram" },
            { key: "llm_layer", label: "LLM" },
            { key: "auto_execution", label: "Auto-eksekusi (demo)" },
          ].map(({ key, label }) => {
            const f = flagMap.get(key);
            const enabled = f?.enabled ?? false;
            const disabled = !f || busy || (key === "auto_execution" && isLive && !enabled);
            return (
              <div className="lrow" key={key}>
                <span>{label}</span>
                <label className="sw" title={key === "auto_execution" && isLive ? "Diblokir: server LIVE, mode bukan demo-exec" : undefined}>
                  <input
                    type="checkbox"
                    checked={enabled}
                    disabled={disabled}
                    onChange={(e) => void toggleFlag(key, e.target.checked)}
                  />
                  <i />
                </label>
              </div>
            );
          })}
          <div className="lrow">
            <span className="small muted">Kill switch</span>
            <button
              className={`btn small ${risk?.kill_switch.active ? "" : "danger"}`}
              onClick={toggleKill}
              disabled={busy || !risk}
            >
              {risk?.kill_switch.active ? "Nonaktifkan" : "Aktifkan"}
            </button>
          </div>
          <div className="small muted" style={{ marginTop: 10 }}>
            {autoBlocked
              ? `Auto-eksekusi diblokir: server LIVE (${cfg?.mt5?.server ?? "-"}), mode ${cfg?.app?.mode ?? "-"}.`
              : "UI ini tidak mengirim order. Kill switch memblokir assess sinyal."}
          </div>
        </section>
      </aside>

      <section className="card col12">
        <div className="hd">
          <span>Sinyal dan posisi terakhir</span>
          <span className="small muted">{todayRows.length ? "Hari ini" : "Terakhir (hari ini kosong)"} · gabungan sinyal + jurnal</span>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Waktu catat (UTC)</th><th>Trigger</th><th>Umur</th><th>Sumber</th><th>Arah</th><th className="num">Entry</th><th>Status</th><th>Alasan</th><th className="num">Hasil</th>
              </tr>
            </thead>
            <tbody>
              {shownRows.map((r) => (
                <tr key={r.key}>
                  <td className="num small">{r.time}</td>
                  <td className="num small">{r.trigger}</td>
                  <td className="num small">{r.ageMin === null ? "-" : `${r.ageMin}m`}</td>
                  <td className="small muted">{r.source}</td>
                  <td><span className={`badge ${r.dir === "BUY" ? "b-up" : r.dir === "SELL" ? "b-down" : "b-info"}`}>{r.dir}</span></td>
                  <td className="num">{r.entry === null ? "-" : num(r.entry, 2)}</td>
                  <td><span className={`badge ${r.statusCls}`}>{r.status}</span></td>
                  <td className="small muted" title={r.reason}>{r.reason}</td>
                  <td className={`num ${r.result === null ? "muted" : r.result > 0 ? "good" : r.result < 0 ? "bad" : "muted"}`}>
                    {r.result === null ? "-" : `${r.result > 0 ? "+" : ""}${num(r.result, 2)} R`}
                  </td>
                </tr>
              ))}
              {shownRows.length === 0 && (
                <tr><td colSpan={9} className="muted small">Belum ada sinyal/trade. Buka tab Sinyal lalu catat shadow.</td></tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="small muted" style={{ marginTop: 10 }}>
          MT5 {health?.mt5_connected ? "terhubung" : "tidak"} - server {account?.server ?? cfg?.mt5?.server ?? "-"} - spread {symbol ? `${num(symbol.spread, 0)} pts` : "-"} - risk {num(cfg?.risk?.risk_per_trade_pct, 2)}%/trade. Trigger snapshot: {sc?.trigger_waktu ? utc(sc.trigger_waktu) : "-"} ({sc?.signal_status ?? "-"}).
        </div>
      </section>
    </>
  );
}
