"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Config, Flag, Profile, getJSON, patchJSON, postJSON } from "@/lib/api";

const LABELS: Record<string, string> = {
  mt5_connector: "Koneksi MT5",
  signal_engine_v1: "Mesin sinyal v1 (Plan A)",
  replay_parity: "Replay parity & tes kausal",
  risk_manager: "Risk manager & kill switch",
  journal: "Jurnal otomatis",
  telegram_bot: "Kirim ke Telegram",
  dashboard: "Dashboard Windows",
  llm_layer: "LLM (opsional, info saja)",
  news_calendar: "News calendar + lane (auto-detect)",
  news_preposition: "[Rencana] Pre-news preposition (eksperimen)",
  pre_news_trade: "Pre-news plan (analisa T-180..T-3)",
  safe_pre_news: "Safe pre-news pending stop (manual confirm)",
  after_news_trade: "After-news plan (tunggu actual+konfirmasi)",
  ota_update: "[Rencana] OTA update (belum ada modul)",
  health_monitor: "Health monitor",
  auto_execution: "Auto-eksekusi (demo)",
};

export default function SettingsPanel({ cfg, refreshKey, onProfileChanged }: { cfg: Config | null; refreshKey: number; onProfileChanged?: () => void }) {
  const [flags, setFlags] = useState<Flag[]>([]);
  const [profiles, setProfiles] = useState<Profile[]>(cfg?.profiles ?? []);
  const [activeProfile, setActiveProfile] = useState<string>(cfg?.active_profile ?? cfg?.profile ?? "");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [profileBusy, setProfileBusy] = useState(false);

  const load = useCallback(async () => {
    setErr(null);
    try {
      setFlags(await getJSON<Flag[]>("/flags"));
    } catch (e) {
      setErr(String((e as Error).message));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  useEffect(() => {
    if (cfg?.profiles) setProfiles(cfg.profiles);
    if (cfg?.active_profile || cfg?.profile) setActiveProfile(cfg.active_profile ?? cfg?.profile ?? "");
  }, [cfg]);

  async function toggle(key: string, enabled: boolean) {
    setBusy(key);
    setErr(null);
    try {
      const updated = await patchJSON<Flag>(`/flags/${key}`, { enabled });
      setFlags((prev) => prev.map((f) => (f.key === key ? updated : f)));
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(null);
    }
  }

  async function activateProfile(profile: string) {
    setProfileBusy(true);
    setErr(null);
    try {
      const res = await postJSON<{active:string; profiles?:Profile[]}>("/profiles/activate", { profile });
      setActiveProfile(res.active);
      await load();
      onProfileChanged?.();
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setProfileBusy(false);
    }
  }

  const flagMap = useMemo(() => new Map(flags.map((f) => [f.key, f])), [flags]);
  const controlKeys = ["telegram_bot", "news_calendar", "pre_news_trade", "safe_pre_news", "after_news_trade", "news_preposition", "llm_layer", "auto_execution", "ota_update", "mt5_connector", "health_monitor"];

  return (
    <>
      {err && <div className="err">{err}</div>}

      <div className="grid">
        <section className="card">
          <div className="hd"><span>Akun / Profil MT5</span><span className="badge b-info">terpisah</span></div>
          <div className="small muted" style={{ marginBottom: 10, lineHeight: 1.6 }}>
            Pilih profil agar akun Vantage dan Exness tidak tercampur (config + DB jurnal terpisah per profil).
          </div>
          <div className="kv">
            <span className="muted">Profil aktif</span>
            <span>
              <select value={activeProfile} disabled={profileBusy} onChange={(e) => void activateProfile(e.target.value)}>
                {(profiles.length ? profiles : [{key: activeProfile || "vantage_live", label: cfg?.profile_label || "Vantage Live (shadow)", kind: "live"} as Profile]).map((p) => (
                  <option key={p.key} value={p.key}>{p.label}{p.config_exists === false ? " (config belum ada)" : ""}</option>
                ))}
              </select>
            </span>
            <span className="muted">Server</span><span>{cfg?.mt5?.server ?? "-"}</span>
            <span className="muted">Symbol</span><span>{cfg?.mt5?.symbol ?? "-"}</span>
            <span className="muted">App mode</span><span>{cfg?.app?.mode ?? "-"}</span>
            <span className="muted">DB</span><span className="small" style={{ textAlign: "right", wordBreak: "break-all" }}>{cfg?.db_path ?? "-"}</span>
          </div>
          <div className="small muted" style={{ marginTop: 10, lineHeight: 1.6 }}>
            Ganti profil = ganti koneksi MT5 + ganti DB. Tidak ada eksekusi otomatis.
          </div>
        </section>

        <section className="card">
          <div className="hd"><span>Kontrol fitur</span><span className="small muted">feature flag</span></div>
          {controlKeys.map((key) => {
            const f = flagMap.get(key);
            const enabled = f?.enabled ?? false;
            const locked = f?.locked ?? false;
            return (
              <div className="lrow" key={key}>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: "var(--text-sm)" }}>{LABELS[key] ?? key}</div>
                  <div className="small muted" style={{ marginTop: 2 }}>
                    <code>{key}</code>{locked ? " · terkunci" : ""}
                  </div>
                </div>
                <label className="sw" title={locked ? "Terkunci" : undefined}>
                  <input
                    type="checkbox"
                    checked={enabled}
                    disabled={!f || locked || busy === key}
                    onChange={(e) => void toggle(key, e.target.checked)}
                  />
                  <i />
                </label>
              </div>
            );
          })}
          <div className="small muted" style={{ marginTop: 10, lineHeight: 1.6 }}>
            Auto-eksekusi diblokir saat server LIVE. Risk manager tetap ON.
          </div>
        </section>

        <section className="card">
          <div className="hd"><span>Konfigurasi</span><span className="badge b-info">redacted</span></div>
          <div className="kv">
            <span className="muted">MT5 server</span><span>{cfg?.mt5?.server ?? "-"}</span>
            <span className="muted">MT5 symbol</span><span>{cfg?.mt5?.symbol ?? "-"}</span>
            <span className="muted">MT5 mode</span><span>{cfg?.mt5?.mode ?? "-"}</span>
            <span className="muted">Terminal path</span><span className="small" style={{ textAlign: "right", wordBreak: "break-all" }}>{cfg?.mt5?.terminal_path ?? "-"}</span>
            <span className="muted">Password</span><span>{cfg?.mt5?.password ? "••••••••" : "(kosong)"}</span>
            <span className="muted">App mode</span><span>{cfg?.app?.mode ?? "-"}</span>
            <span className="muted">Timezone display</span><span>{cfg?.app?.timezone_display ?? "-"}</span>
            <span className="muted">Risk / trade</span><span className="num">{cfg?.risk?.risk_per_trade_pct ?? "-"}%</span>
            <span className="muted">Max daily loss</span><span className="num">{cfg?.risk?.max_daily_loss_pct ?? "-"}%</span>
            <span className="muted">Max weekly loss</span><span className="num">{cfg?.risk?.max_weekly_loss_pct ?? "-"}%</span>
          </div>
          <div className="small muted" style={{ marginTop: 10, lineHeight: 1.6 }}>
            Password tidak pernah dikirim ke UI. Target hardening: Windows Credential Manager.
          </div>
        </section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <div className="hd"><span>Semua feature flag</span><span className="small muted">{flags.length} flag</span></div>
        <div className="small muted" style={{ marginBottom: 10, lineHeight: 1.6 }}>
          Toggle = MANUAL (disimpan backend). Engine tidak auto-ON/OFF. Flag bertanda [Rencana] belum di-wire ke eksekusi; nyalakan hanya sebagai penanda. Deteksi/lane news aktif lewat <code>news_calendar</code>.
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr><th>Key</th><th>Status</th><th>Kontrol</th><th>Deskripsi</th></tr>
            </thead>
            <tbody>
              {flags.map((f) => (
                <tr key={f.key}>
                  <td><code>{f.key}</code></td>
                  <td>{f.enabled ? <span className="badge b-up">ON</span> : <span className="badge b-down">OFF</span>}</td>
                  <td>
                    <label className="sw">
                      <input
                        type="checkbox"
                        checked={f.enabled}
                        disabled={f.locked || busy === f.key}
                        onChange={(e) => void toggle(f.key, e.target.checked)}
                      />
                      <i />
                    </label>
                  </td>
                  <td className="muted small">{f.description}{f.locked ? " (terkunci)" : ""}</td>
                </tr>
              ))}
              {flags.length === 0 && <tr><td colSpan={4} className="muted small">Backend offline / belum jalan.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card" style={{ marginTop: 16 }}>
        <div className="hd"><span>Catatan MVP</span></div>
        <ul className="small muted" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.8 }}>
          <li>v1 Plan A saja (sesuai PRD).</li>
          <li>UI display-only: sinyal & risiko dihitung backend.</li>
          <li>Auto-eksekusi ke LIVE tidak diaktifkan. Server LIVE terdeteksi → blokir.</li>
          <li>LLM opsional, tidak mengambil keputusan trading.</li>
          <li>Data & kredensial tidak ditulis ke log/jurnal.</li>
        </ul>
      </section>
    </>
  );
}
