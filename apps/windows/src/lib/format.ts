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

export function utc(value: unknown): string {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "string") {
    const s = value.trim();
    if (!s) return "-";
    // ISO timestamp
    if (s.includes("T") || s.includes("-")) {
      const d = new Date(s);
      if (!Number.isNaN(d.getTime())) return d.toISOString().replace("T", " ").replace(".000Z", " UTC");
    }
    const n = Number(s);
    if (Number.isFinite(n) && n > 0) {
      const ms = n > 1e12 ? n : n * 1000;
      return new Date(ms).toISOString().replace("T", " ").replace(".000Z", " UTC");
    }
    return "-";
  }
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return "-";
  const ms = n > 1e12 ? n : n * 1000;
  return new Date(ms).toISOString().replace("T", " ").replace(".000Z", " UTC");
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
