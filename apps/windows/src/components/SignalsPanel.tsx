"use client";

import { useCallback, useEffect, useState } from "react";
import { RiskAssess, Snapshot, getJSON, postJSON, qs } from "@/lib/api";
import { num, pct, trendClass, utc } from "@/lib/format";

function PlanCard({ title, plan, active }: { title: string; plan: Snapshot["scenario"]["plan_a"]; active?: boolean }) {
  return (
    <section className="card" style={active ? { boxShadow: "var(--glow)" } : undefined}>
      <div className="hd">
        <span>{title}</span>
        <span className={`badge ${plan.order.startsWith("BUY") ? "b-up" : plan.order.startsWith("SELL") ? "b-down" : "b-info"}`}>
          {plan.order}
        </span>
      </div>
      <div className="steps" aria-hidden>
        <i className="d" />
        <i className="d" />
        <i className="c" />
      </div>
      <div className="cellgrid">
        <div className="cell"><span>Entry</span><b>{num(plan.entry, 2)}</b></div>
        <div className="cell"><span>SL</span><b className="bad">{num(plan.sl, 2)}</b></div>
        <div className="cell"><span>TP1</span><b className="good">{num(plan.tp1, 2)}</b></div>
        <div className="cell"><span>TP2</span><b>{num(plan.tp2, 2)}</b></div>
        <div className="cell"><span>RR net</span><b>1 : {num(plan.rr_net, 2)}</b></div>
        <div className="cell"><span>Spread</span><b>{plan.spread_tier || "-"} / {num(plan.spread_risk_pct, 2)}%</b></div>
      </div>
      {(plan.arah || plan.note) && <div className="small muted" style={{ marginTop: 10 }}>{plan.arah || plan.note}</div>}
      {plan.catatan && <div className="small muted" style={{ marginTop: 6 }}>{plan.catatan}</div>}
    </section>
  );
}

export default function SignalsPanel({ refreshKey }: { refreshKey: number }) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [assess, setAssess] = useState<RiskAssess | null>(null);
  const [balance, setBalance] = useState("3000");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setErr(null);
    try {
      setSnap(await getJSON<Snapshot>("/strategy/v1/snapshot"));
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  async function runAssess() {
    setErr(null);
    setLoading(true);
    try {
      const res = await postJSON<RiskAssess>(`/risk/assess${qs({ balance: Number(balance) || 3000 })}`);
      setAssess(res);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setLoading(false);
    }
  }

  async function runShadow() {
    setErr(null);
    setLoading(true);
    try {
      const res = await postJSON<RiskAssess>(`/shadow/run-once${qs({ balance: Number(balance) || 3000 })}`);
      setAssess(res);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setLoading(false);
    }
  }

  const sc = snap?.scenario;

  return (
    <>
      {err && <div className="err">{err}</div>}

      <section className="card">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div className="hd" style={{ margin: 0 }}>Snapshot v1 Plan A</div>
          <button className="btn small" onClick={() => void load()} disabled={loading}>Refresh</button>
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          <span className={trendClass(sc?.trend)}>trend: {sc?.trend ?? "-"}</span>
          <span className="tag">{sc?.trigger ?? "-"}</span>
          <span className="tag">{sc?.signal_status ?? "-"}</span>
          <span className="small muted">trigger: {sc ? utc(sc.trigger_waktu) : "-"}</span>
        </div>
        <div className="kv" style={{ marginTop: 12 }}>
          <span className="muted">Harga</span><span>{num(sc?.price, 2)}</span>
          <span className="muted">Support zone</span><span>{sc ? `${num(sc.support[0], 2)} - ${num(sc.support[1], 2)}` : "-"}</span>
          <span className="muted">Resistance zone</span><span>{sc ? `${num(sc.resistance[0], 2)} - ${num(sc.resistance[1], 2)}` : "-"}</span>
          <span className="muted">Signal id</span><span><code>{sc?.signal_id ?? "-"}</code></span>
          <span className="muted">Signal aktif</span>
          <span className={snap?.signal ? "good" : "muted"}>{snap?.signal ? `${snap.signal.arah} @ ${num(snap.signal.entry, 2)}` : "belum ada"}</span>
        </div>
        {sc?.warning && <div className="banner info" style={{ marginTop: 12, marginBottom: 0 }}>{sc.warning}</div>}
      </section>

      <div className="grid" style={{ marginTop: 16 }}>
        {sc && <PlanCard title="Plan A - Trend Following" plan={sc.plan_a} active />}
        {sc && <PlanCard title="Plan B - Breakout" plan={sc.plan_b} />}
      </div>

      {sc && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>Plan C - Warning / No Trade</h2>
          <div className="row">
            <span className="tag bad">{sc.plan_c.order}</span>
            <span className="small">{sc.plan_c.pesan}</span>
          </div>
          <div className="small muted" style={{ marginTop: 8 }}>{sc.plan_c.penjelasan}</div>
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Risk Assess (shadow, tanpa eksekusi)</h2>
        <div className="row">
          <label className="small muted">Balance</label>
          <input value={balance} onChange={(e) => setBalance(e.target.value)} style={{ width: 120 }} inputMode="decimal" />
          <button className="btn primary" onClick={() => void runAssess()} disabled={loading}>Assess</button>
          <button className="btn" onClick={() => void runShadow()} disabled={loading}>Catat shadow ke jurnal</button>
        </div>

        {assess && (
          <div style={{ marginTop: 12 }}>
            <div className="row">
              <span className={assess.allowed ? "tag ok" : "tag bad"}>{assess.allowed ? "ALLOWED" : "BLOCKED"}</span>
              <span className="small">{assess.reason}</span>
              {assess.executed === false && <span className="tag">executed: false</span>}
            </div>
            <div className="kv" style={{ marginTop: 10 }}>
              <span className="muted">Lot</span><span>{num(assess.lot, 2)}</span>
              <span className="muted">Effective risk</span><span>{num(assess.effective_risk_pct, 3)}%</span>
              <span className="muted">Spread tier</span><span>{assess.spread_tier ?? "-"}</span>
              <span className="muted">Session</span><span>{assess.session_blocked ? `blocked: ${assess.session_reason}` : "ok"}</span>
            </div>
          </div>
        )}
      </section>
    </>
  );
}
