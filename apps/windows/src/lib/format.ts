export function num(v: unknown, digits = 2): string {
  const n = typeof v === "number" ? v : Number(v);
  if (!Number.isFinite(n)) return "-";
  return n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function money(v: unknown, digits = 2): string {
  const n = typeof v === "number" ? v : Number(v);
  if (!Number.isFinite(n)) return "-";
  return n.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function pct(v: unknown, digits = 2): string {
  const n = typeof v === "number" ? v : Number(v);
  if (!Number.isFinite(n)) return "-";
  return `${n > 0 ? "+" : ""}${n.toFixed(digits)}%`;
}

export function utc(epochSec: unknown): string {
  const n = Number(epochSec);
  if (!Number.isFinite(n) || n <= 0) return "-";
  return new Date(n * 1000).toISOString().replace("T", " ").replace(".000Z", " UTC");
}

export function tierClass(tier?: string | null): string {
  const t = (tier || "").toUpperCase();
  if (t === "OK") return "tag ok";
  if (t === "WASPADA") return "tag warn";
  if (t === "TOLAK") return "tag bad";
  return "tag";
}

export function trendClass(trend?: string | null): string {
  if (trend === "Bullish") return "good";
  if (trend === "Bearish") return "bad";
  return "muted";
}
