"use client";

import { useCallback, useEffect, useState } from "react";
import { Bar, Config, Health, RiskState, getJSON, qs } from "@/lib/api";
import { num } from "@/lib/format";
import DashboardPanel from "@/components/DashboardPanel";
import SignalsPanel from "@/components/SignalsPanel";
import ChartPanel from "@/components/ChartPanel";
import JournalPanel from "@/components/JournalPanel";
import SettingsPanel from "@/components/SettingsPanel";

type TabKey = "dashboard" | "signals" | "chart" | "journal" | "settings";
type Theme = "dark" | "light" | "system";

const NAV: { key: TabKey; label: string; path: string }[] = [
  { key: "dashboard", label: "Dashboard", path: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z" },
  { key: "signals", label: "Sinyal", path: "M13 2 4 14h7l-1 8 9-12h-7z" },
  { key: "chart", label: "Chart", path: "M3 3v18h18M7 15l4-4 3 3 5-6" },
  { key: "journal", label: "Jurnal", path: "M4 4h12a4 4 0 0 1 4 4v12H8a4 4 0 0 1-4-4zM8 9h8M8 13h6" },
];

const THEME_LABEL: Record<Theme, string> = { dark: "Gelap", light: "Terang", system: "Sistem" };

export default function Page() {
  const [tab, setTab] = useState<TabKey>("dashboard");
  const [health, setHealth] = useState<Health | null>(null);
  const [cfg, setCfg] = useState<Config | null>(null);
  const [bars, setBars] = useState<Bar[]>([]);
  const [refreshKey, setRefreshKey] = useState(0);
  const [bootError, setBootError] = useState<string | null>(null);
  const [session, setSession] = useState<string | null>(null);
  const [sessionBlocked, setSessionBlocked] = useState(false);
  const [theme, setTheme] = useState<Theme>("system");
  const [navOpen, setNavOpen] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem("st-theme") as Theme | null;
    if (saved) setTheme(saved);
    setNavOpen(localStorage.getItem("st-nav") === "open");
  }, []);

  useEffect(() => {
    localStorage.setItem("st-nav", navOpen ? "open" : "closed");
  }, [navOpen]);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const apply = () => {
      const resolved = theme === "system" ? (mq.matches ? "light" : "dark") : theme;
      document.documentElement.dataset.theme = resolved;
    };
    apply();
    localStorage.setItem("st-theme", theme);
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [theme]);

  const loadShell = useCallback(async () => {
    setBootError(null);
    const [h, c, b, r] = await Promise.allSettled([
      getJSON<Health>("/health"),
      getJSON<Config>("/config"),
      getJSON<{ bars: Bar[] }>(`/mt5/bars${qs({ timeframe: "M15", n: 2 })}`),
      getJSON<RiskState>("/risk/status"),
    ]);
    setHealth(h.status === "fulfilled" ? h.value : null);
    if (c.status === "fulfilled") setCfg(c.value);
    else setBootError(String(h.status === "rejected" ? h.reason?.message : (c.reason as Error)?.message ?? c.reason));
    setBars(b.status === "fulfilled" ? b.value.bars ?? [] : []);
    setSession(r.status === "fulfilled" ? r.value.session?.name ?? null : null);
    setSessionBlocked(r.status === "fulfilled" ? Boolean(r.value.session?.blocked) : false);
  }, []);

  useEffect(() => {
    void loadShell();
  }, [loadShell]);

  const refreshAll = useCallback(() => {
    void loadShell();
    setRefreshKey((k) => k + 1);
  }, [loadShell]);

  const server = cfg?.mt5?.server || "(belum diisi)";
  const symbol = cfg?.mt5?.symbol || "XAUUSD.pc";
  const mode = cfg?.app?.mode || "shadow";
  const isLive = String(server).toLowerCase().includes("live");
  const last = bars.length ? bars[bars.length - 1].close : null;
  const prev = bars.length > 1 ? bars[bars.length - 2].close : null;
  const chg = last !== null && prev ? ((last - prev) / prev) * 100 : null;

  return (
    <div className={`wrap ${navOpen ? "nav-open" : ""}`}>
      <nav className="side" aria-label="Navigasi utama">
        <div className="brand">
          <div className="mark">
            <img src="/icon.jpg" alt="Signal Trader" style={{ width: "100%", height: "100%", objectFit: "cover", borderRadius: "inherit" }} />
          </div>
          <div className="brand-text">
            <b>Signal Trader</b>
            <span>XAUUSD - v1 Plan A</span>
          </div>
        </div>

        <button
          className="nav-toggle"
          onClick={() => setNavOpen((v) => !v)}
          aria-label={navOpen ? "Ciutkan sidebar" : "Lebarkan sidebar"}
          aria-expanded={navOpen}
          title={navOpen ? "Ciutkan sidebar" : "Lebarkan sidebar"}
        >
          <svg viewBox="0 0 24 24" aria-hidden>
            <path d="M9 6l6 6-6 6" />
          </svg>
        </button>

        {NAV.map((t) => (
          <div
            key={t.key}
            className={`item ${tab === t.key ? "active" : ""}`}
            onClick={() => setTab(t.key)}
            role="button"
            tabIndex={0}
            aria-label={t.label}
            aria-current={tab === t.key ? "page" : undefined}
            title={t.label}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") setTab(t.key);
            }}
          >
            <svg viewBox="0 0 24 24" aria-hidden>
              <path d={t.path} />
            </svg>
            <span className="nav-label">{t.label}</span>
          </div>
        ))}

        <div className="spacer" />

        <div
          className={`item ${tab === "settings" ? "active" : ""}`}
          onClick={() => setTab("settings")}
          role="button"
          tabIndex={0}
          aria-label="Pengaturan"
          aria-current={tab === "settings" ? "page" : undefined}
          title="Pengaturan"
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") setTab("settings");
          }}
        >
          <svg viewBox="0 0 24 24" aria-hidden>
            <circle cx="12" cy="12" r="3.2" />
            <path d="M12 2.5 13.2 4l1.8.5 1.6-1 1.4 1.4-1 1.6.5 1.8 1.5 1.2v2l-1.5 1.2-.5 1.8 1 1.6-1.4 1.4-1.6-1-1.8.5L12 21.5 10.8 20l-1.8-.5-1.6 1-1.4-1.4 1-1.6L6.5 16 5 14.8v-2L6.5 11l.5-1.8-1-1.6L7.4 6.2 9 7.2 10.8 6.7 12 2.5Z" />
          </svg>
          <span className="nav-label">Pengaturan</span>
        </div>
      </nav>

      <main className="main">
        <header className="top">
          <strong className="sym">{symbol}</strong>
          <span className="price">{last !== null ? num(last, 2) : "-"}</span>
          {chg !== null && <span className={`num ${chg >= 0 ? "good" : "bad"}`}>{chg >= 0 ? "+" : ""}{chg.toFixed(2)}%</span>}
          <div className="pills">
            <span className={`pill ${health?.mt5_connected ? "ok" : "warn"}`}>MT5 {health?.mt5_connected ? "terhubung" : "tidak"}</span>
            <span className={`pill ${mode === "shadow" ? "" : "warn"}`}>Mode {mode}</span>
            {session && <span className={`pill ${sessionBlocked ? "warn" : ""}`}>Sesi {session}</span>}
            <span className={`pill ${isLive ? "bad" : ""}`}>{server}{isLive ? " (LIVE)" : ""}</span>
            <span className={`pill ${health ? "ok" : "bad"}`}>API {health ? "online" : "offline"}</span>
            <button
              className="btn"
              onClick={() => setTheme(theme === "dark" ? "light" : theme === "light" ? "system" : "dark")}
              title="Ganti tema"
            >
              Tema: {THEME_LABEL[theme]}
            </button>
            <button className="btn" onClick={refreshAll}>
              Refresh
            </button>
          </div>
        </header>

        {bootError && !health && <div className="err">Backend tidak terjangkau. Jalankan backend di :8000. ({bootError})</div>}

        {isLive && (
          <div className="banner">
            <b>PERINGATAN:</b> Server LIVE terdeteksi ({server}). Auto-eksekusi ke live tidak diaktifkan. Gunakan akun demo untuk forward test Fase 5. Mode aman: investor + shadow.
          </div>
        )}

        {tab === "dashboard" && <DashboardPanel health={health} cfg={cfg} refreshKey={refreshKey} onRefresh={refreshAll} isLive={isLive} />}
        {tab === "signals" && <SignalsPanel refreshKey={refreshKey} />}
        {tab === "chart" && <ChartPanel refreshKey={refreshKey} />}
        {tab === "journal" && <JournalPanel refreshKey={refreshKey} />}
        {tab === "settings" && <SettingsPanel cfg={cfg} refreshKey={refreshKey} />}
      </main>
    </div>
  );
}
