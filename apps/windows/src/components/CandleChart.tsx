"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Bar } from "@/lib/api";
import { num } from "@/lib/format";

export type Level = { label: string; value: number; tone: "up" | "down" | "info" | "warn" };
export type Zone = {
  low: number;
  high: number;
  tone: "up" | "down" | "info" | "warn";
  label?: string;
  kind?: "band" | "liquidity";
};

const W = 1000;
const AXIS = 64;
const MIN_BARS = 10;

const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));

function toSvgPoint(svg: SVGSVGElement, clientX: number, clientY: number) {
  const pt = svg.createSVGPoint();
  pt.x = clientX;
  pt.y = clientY;
  return pt.matrixTransform(svg.getScreenCTM()!.inverse());
}

type Drawn = { id: number; t0: number; t1: number; low: number; high: number };

export default function CandleChart({
  bars,
  levels = [],
  zones = [],
  height = 340,
  allowDraw = false,
}: {
  bars: Bar[];
  levels?: Level[];
  zones?: Zone[];
  height?: number;
  allowDraw?: boolean;
}) {
  const H = height;
  const plotW = W - AXIS;
  const svgRef = useRef<SVGSVGElement | null>(null);
  const drag = useRef<{ x: number; s: number; e: number } | null>(null);
  const idRef = useRef(1);

  const [view, setView] = useState<{ s: number; e: number } | null>(null);
  const [panOn, setPanOn] = useState(true);
  const [drawOn, setDrawOn] = useState(false);
  const [drawn, setDrawn] = useState<Drawn[]>([]);
  const [draft, setDraft] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);

  const n = bars.length;
  const s = clamp(view?.s ?? 0, 0, Math.max(0, n - MIN_BARS));
  const e = clamp(view?.e ?? n, Math.min(n, s + MIN_BARS), n);

  const geom = useMemo(() => {
    const vis = bars.slice(s, e);
    if (vis.length === 0) return null;
    const prices = [
      ...vis.flatMap((b) => [b.low, b.high]),
      ...levels.map((l) => l.value),
      ...drawn.flatMap((d) => [d.low, d.high]),
    ];
    let min = Math.min(...prices);
    let max = Math.max(...prices);
    if (min === max) {
      min -= 1;
      max += 1;
    }
    const pad = (max - min) * 0.06;
    min -= pad;
    max += pad;
    const slot = plotW / vis.length;
    const bodyW = Math.max(1, Math.min(slot * 0.62, 10));
    const y = (v: number) => H - 8 - ((v - min) / (max - min)) * (H - 16);
    const priceAt = (py: number) => min + ((H - 8 - py) / (H - 16)) * (max - min);
    return { vis, min, max, slot, bodyW, y, priceAt };
  }, [bars, s, e, levels, H, drawn]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (ev: WheelEvent) => {
      ev.preventDefault();
      const span = e - s;
      const factor = ev.deltaY > 0 ? 1.2 : 1 / 1.2;
      const nextSpan = clamp(Math.round(span * factor), MIN_BARS, n);
      const p = toSvgPoint(svg, ev.clientX, ev.clientY);
      const ax = clamp(p.x / plotW, 0, 1);
      const anchor = s + ax * span;
      const ns = clamp(Math.round(anchor - ax * nextSpan), 0, n - nextSpan);
      setView({ s: ns, e: ns + nextSpan });
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [s, e, n, plotW]);

  if (n === 0) {
    return (
      <div className="muted small" style={{ height: H, display: "grid", placeItems: "center" }}>
        Belum ada data bar.
      </div>
    );
  }

  const zoom = (factor: number) => {
    const span = e - s;
    const nextSpan = clamp(Math.round(span * factor), MIN_BARS, n);
    const center = s + span / 2;
    const ns = clamp(Math.round(center - nextSpan / 2), 0, n - nextSpan);
    setView({ s: ns, e: ns + nextSpan });
  };

  function onDown(ev: React.PointerEvent<SVGSVGElement>) {
    if (ev.button !== 0) return;
    const svg = svgRef.current;
    if (!svg || !geom) return;
    const p = toSvgPoint(svg, ev.clientX, ev.clientY);
    if (drawOn) {
      setDraft({ x0: p.x, y0: p.y, x1: p.x, y1: p.y });
      try {
        svg.setPointerCapture(ev.pointerId);
      } catch {
        /* synthetic event */
      }
      return;
    }
    if (panOn) {
      drag.current = { x: p.x, s, e };
      try {
        svg.setPointerCapture(ev.pointerId);
      } catch {
        /* synthetic event */
      }
    }
  }

  function onMove(ev: React.PointerEvent<SVGSVGElement>) {
    const svg = svgRef.current;
    if (!svg || !geom) return;
    if (drawOn && draft) {
      const p = toSvgPoint(svg, ev.clientX, ev.clientY);
      setDraft((d) => (d ? { ...d, x1: p.x, y1: p.y } : d));
      return;
    }
    const d = drag.current;
    if (!d) return;
    const p = toSvgPoint(svg, ev.clientX, ev.clientY);
    const span = d.e - d.s;
    const shift = Math.round(((p.x - d.x) / plotW) * span);
    const ns = clamp(d.s - shift, 0, n - span);
    setView({ s: ns, e: ns + span });
  }

  function onUp(ev: React.PointerEvent<SVGSVGElement>) {
    const svg = svgRef.current;
    if (drawOn && draft && geom) {
      const x0 = Math.min(draft.x0, draft.x1);
      const x1 = Math.max(draft.x0, draft.x1);
      if (x1 - x0 > 4 && Math.abs(draft.y1 - draft.y0) > 4) {
        const i0 = clamp(Math.floor(x0 / geom.slot), 0, geom.vis.length - 1);
        const i1 = clamp(Math.floor(x1 / geom.slot), 0, geom.vis.length - 1);
        const p0 = geom.priceAt(Math.min(draft.y0, draft.y1));
        const p1 = geom.priceAt(Math.max(draft.y0, draft.y1));
        setDrawn((z) => [
          ...z,
          { id: idRef.current++, t0: geom.vis[i0].time, t1: geom.vis[i1].time, low: p0, high: p1 },
        ]);
      }
      setDraft(null);
    }
    drag.current = null;
    try {
      if (svg?.hasPointerCapture?.(ev.pointerId)) svg.releasePointerCapture(ev.pointerId);
    } catch {
      /* synthetic event */
    }
  }

  const gridLevels = [0, 0.25, 0.5, 0.75, 1];
  const visTimes = geom!.vis.map((b) => b.time);
  const firstT = visTimes[0];
  const lastT = visTimes[visTimes.length - 1];
  const xAt = (t: number) => {
    if (t <= firstT) return 0;
    if (t >= lastT) return plotW;
    const j = visTimes.findIndex((v) => v >= t);
    return j < 0 ? plotW : j * geom!.slot;
  };

  return (
    <div className="chart-wrap" style={{ position: "relative" }}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        height={H}
        role="img"
        aria-label="Chart candlestick XAUUSD dengan level entry, SL, TP dan zona"
        style={{
          touchAction: "none",
          cursor: drawOn ? "crosshair" : panOn ? "grab" : "default",
          userSelect: "none",
        }}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
      >
        {gridLevels.map((f) => {
          const price = geom!.min + (geom!.max - geom!.min) * f;
          const yy = geom!.y(price);
          return (
            <g key={f}>
              <line x1={0} x2={plotW} y1={yy} y2={yy} stroke="var(--border)" strokeWidth={1} />
              <text x={W - 6} y={yy + 3} fill="var(--text-3)" fontSize={11} textAnchor="end" fontFamily="var(--font-num)">
                {num(price, 2)}
              </text>
            </g>
          );
        })}

        {zones.map((z, i) => {
          const yTop = geom!.y(z.high);
          const hgt = Math.max(2, geom!.y(z.low) - yTop);
          return (
            <g key={`z${i}`}>
              <rect
                x={0}
                y={yTop}
                width={plotW}
                height={hgt}
                fill={`var(--${z.tone}-soft)`}
                stroke={z.kind === "liquidity" ? `var(--${z.tone})` : "none"}
                strokeOpacity={0.35}
                strokeDasharray="6 4"
              />
              {z.label && (
                <text x={6} y={yTop + 12} fill={`var(--${z.tone})`} fontSize={10} fontFamily="var(--font-num)">
                  {z.label}
                </text>
              )}
            </g>
          );
        })}

        {drawn.map((d) => {
          if (d.t1 < firstT || d.t0 > lastT) return null;
          const x0 = xAt(d.t0);
          const x1 = xAt(d.t1) + geom!.slot;
          const yTop = geom!.y(d.high);
          const yBot = geom!.y(d.low);
          return (
            <g key={d.id}>
              <rect
                x={x0}
                y={yTop}
                width={Math.max(2, x1 - x0)}
                height={Math.max(2, yBot - yTop)}
                fill="var(--accent)"
                fillOpacity={0.12}
                stroke="var(--accent)"
                strokeOpacity={0.7}
                strokeDasharray="4 3"
              />
              <text x={x0 + 4} y={yTop + 12} fill="var(--accent)" fontSize={11} fontFamily="var(--font-num)">
                {num(d.high, 2)} / {num(d.low, 2)}
              </text>
              <g
                style={{ cursor: "pointer" }}
                onPointerDown={(ev) => ev.stopPropagation()}
                onClick={(ev) => {
                  ev.stopPropagation();
                  setDrawn((z) => z.filter((x) => x.id !== d.id));
                }}
              >
                <rect x={x1 - 16} y={yTop} width={16} height={16} fill="var(--accent)" fillOpacity={0.25} />
                <text x={x1 - 11} y={yTop + 12} fill="var(--text)" fontSize={12} textAnchor="middle">
                  ×
                </text>
              </g>
            </g>
          );
        })}

        {draft && (
          <rect
            x={Math.min(draft.x0, draft.x1)}
            y={Math.min(draft.y0, draft.y1)}
            width={Math.abs(draft.x1 - draft.x0)}
            height={Math.abs(draft.y1 - draft.y0)}
            fill="var(--accent)"
            fillOpacity={0.12}
            stroke="var(--accent)"
            strokeDasharray="4 3"
          />
        )}

        {geom!.vis.map((b, i) => {
          const cx = i * geom!.slot + geom!.slot / 2;
          const up = b.close >= b.open;
          const color = up ? "var(--up)" : "var(--down)";
          const yo = geom!.y(b.open);
          const yc = geom!.y(b.close);
          const top = Math.min(yo, yc);
          const h = Math.max(1, Math.abs(yc - yo));
          return (
            <g key={b.time} stroke={color} fill={color}>
              <line x1={cx} x2={cx} y1={geom!.y(b.high)} y2={geom!.y(b.low)} strokeWidth={1} />
              <rect x={cx - geom!.bodyW / 2} y={top} width={geom!.bodyW} height={h} rx={1} />
            </g>
          );
        })}

        {levels.map((l) => (
          <g key={l.label}>
            <line
              x1={0}
              x2={plotW}
              y1={geom!.y(l.value)}
              y2={geom!.y(l.value)}
              stroke={`var(--${l.tone})`}
              strokeWidth={1}
              strokeDasharray="5 4"
            />
            <text x={W - 6} y={geom!.y(l.value) - 5} fill={`var(--${l.tone})`} fontSize={11} textAnchor="end" fontFamily="var(--font-num)">
              {l.label}
            </text>
          </g>
        ))}
      </svg>

      <div className="chart-tools">
        <button className="btn small" aria-label="Perbesar" title="Perbesar" onClick={() => zoom(1 / 1.25)}>
          +
        </button>
        <button className="btn small" aria-label="Perkecil" title="Perkecil" onClick={() => zoom(1.25)}>
          −
        </button>
        <button className="btn small" aria-label="Reset zoom" title="Reset zoom" onClick={() => setView(null)}>
          ⟲
        </button>
        <button
          className={`btn small ${panOn ? "primary" : ""}`}
          aria-pressed={panOn}
          title="Geser chart bebas"
          onClick={() => setPanOn((v) => !v)}
        >
          Gerak
        </button>
        {allowDraw && (
          <>
            <button
              className={`btn small ${drawOn ? "primary" : ""}`}
              aria-pressed={drawOn}
              title="Gambar zona (tarik di chart)"
              onClick={() => setDrawOn((v) => !v)}
            >
              Zona
            </button>
            {drawn.length > 0 && (
              <button className="btn small" title="Hapus semua zona gambar" onClick={() => setDrawn([])}>
                Hapus
              </button>
            )}
          </>
        )}
      </div>
    </div>
  );
}
