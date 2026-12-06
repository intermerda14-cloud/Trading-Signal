// Display-only API client. No signal/risk logic lives in the frontend.
const API = "/api/v1";

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${text}`.trim());
  }
  return (await res.json()) as T;
}

export async function getJSON<T>(path: string): Promise<T> {
  return handle<T>(await fetch(`${API}${path}`, { cache: "no-store" }));
}

export async function postJSON<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method: "POST",
    headers: body === undefined ? undefined : { "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return handle<T>(res);
}

export async function patchJSON<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method: "PATCH",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  return handle<T>(res);
}

export function qs(params: Record<string, string | number | boolean | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

// ---- types (only what the UI renders) ----
export type Health = { status: string; version: string; mt5_connected: boolean | null; mode: string };
export type Flag = { key: string; enabled: boolean; locked: boolean; description: string };
export type Config = {
  mt5: { server: string; symbol: string; mode: string; terminal_path: string; password: string };
  risk: {
    risk_per_trade_pct: number;
    max_daily_loss_pct: number;
    max_weekly_loss_pct: number;
    max_open_positions: number;
    max_effective_risk_pct: number;
  };
  app: { mode: string; timezone_display: string };
};
export type Account = {
  connected: boolean | null;
  trade_allowed_terminal: boolean | null;
  server: string;
  currency: string;
  balance: number;
  equity: number;
  leverage: number;
  mode_config: string;
};
export type SymbolInfo = {
  name: string;
  digits: number;
  point: number;
  trade_contract_size: number;
  volume_min: number;
  volume_max: number;
  volume_step: number;
  spread: number;
  currency_profit: string | null;
};
export type Bar = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  tick_volume: number;
  spread: number;
};
export type Plan = {
  order: string;
  entry: number;
  sl: number;
  tp1: number;
  tp2: number;
  rr: number;
  rr_net: number;
  spread_tier: string;
  spread_risk_pct: number;
  arah?: string;
  catatan?: string;
  note?: string;
};
export type Scenario = {
  symbol: string;
  timeframe: string;
  price: number;
  trend: string;
  trigger: string;
  trigger_waktu: string;
  signal_id: string;
  signal_status: string;
  warning: string;
  support: [number, number];
  resistance: [number, number];
  plan_a: Plan;
  plan_b: Plan;
  plan_c: { order: string; pesan: string; penjelasan: string };
  max_hold_bars?: number;
  max_hold_seconds?: number;
  news_status?: string;
  news_warning?: string | null;
};
export type Signal = {
  arah: string;
  entry: number;
  rr: number;
  rr_net: number;
  spread: number;
  signal_id: string;
  mode: string;
};
export type Snapshot = {
  scenario: Scenario;
  signal: Signal | null;
  time: number;
  meta: {
    symbol: string;
    server: string;
    spread_equiv: number;
    mode: string;
    strategy: string;
    version: string;
    doc: string;
  };
};
export type RiskState = {
  kill_switch: { active: boolean; reason: string; triggered_at_utc: string | null; triggered_by: string };
  risk: Config["risk"];
  mode: string;
  session?: { name: string; blocked: boolean; reason: string };
};
export type NewsEvent = { title: string; currency: string; impact: string; time_utc: string };
export type NewsUpcoming = { enabled: boolean; events: NewsEvent[] };

export type LiquidityZone = {
  side: "above" | "below";
  low: number;
  high: number;
  touches: number;
  last_touch_utc: string;
  distance: number;
};

export type Liquidity = {
  symbol: string;
  timeframe: string;
  bars: number;
  price: number;
  atr: number | null;
  zones: LiquidityZone[];
};
export type RiskAssess = {
  allowed: boolean;
  reason: string;
  lot?: number;
  effective_risk_pct?: number;
  details?: Record<string, unknown> | null;
  signal?: Record<string, unknown> | null;
  spread_tier?: string;
  session_blocked?: boolean;
  session_reason?: string;
  scenario_status?: string;
  executed?: boolean;
};
export type PnL = { balance: number; daily_pnl: number; weekly_pnl: number; daily_loss_pct: number; weekly_loss_pct: number };
export type Trade = {
  id: number;
  ticket: string | null;
  symbol: string;
  direction: string | null;
  entry: number | null;
  exit: number | null;
  sl: number | null;
  tp: number | null;
  lot: number | null;
  pnl: number | null;
  r_multiple: number | null;
  opened_at_utc: string | null;
  closed_at_utc: string | null;
  strategy: string | null;
  label: string;
  notes: string;
};
export type JournalSignal = {
  id: number;
  ts_utc: string;
  symbol: string;
  strategy: string;
  direction: string;
  entry: number | null;
  sl: number | null;
  tp1: number | null;
  rr_net: number | null;
  spread_tier: string | null;
  status: string;
  mode: string;
};
export type JournalStats = {
  trades_total: number;
  closed: number;
  wins: number;
  losses: number;
  win_rate: number;
  net_r: number;
  profit_factor: number | null;
  expectancy_r: number;
  max_dd_r: number;
  signals_30d?: number;
  filled_30d?: number;
  fill_rate_30d?: number | null;
};
