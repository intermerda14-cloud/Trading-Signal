// Petakan token CSS ke Tailwind. Gunakan kelas seperti bg-surface, text-text-2, border-border, text-up.
import type { Config } from "tailwindcss";
const v = (n: string) => `var(--${n})`;
export default {
  darkMode: ["selector", '[data-theme="dark"]'],
  content: ["./src/**/*.{ts,tsx}"],
  theme: { extend: {
    colors: { bg: v("bg"), raised: v("bg-raised"), surface: v("surface"), "surface-2": v("surface-2"),
      border: v("border"), "border-strong": v("border-strong"), text: v("text"), "text-2": v("text-2"), "text-3": v("text-3"),
      accent: v("accent"), up: v("up"), down: v("down"), info: v("info"), warn: v("warn") },
    borderRadius: { sm: v("r-sm"), md: v("r-md"), lg: v("r-lg") },
    boxShadow: { card: v("shadow"), glow: v("glow") },
    fontFamily: { ui: v("font-ui"), num: v("font-num") },
    transitionTimingFunction: { out: "cubic-bezier(.2,.7,.2,1)" },
  } },
} satisfies Config;
