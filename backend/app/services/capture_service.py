from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import json


def _base() -> Path:
    d = Path(__file__).resolve().parents[3] / 'data' / 'reason_snapshots'
    d.mkdir(parents=True, exist_ok=True)
    return d


def _esc(s: Any) -> str:
    return str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')


def save_reason_json(kind: str, payload: dict[str, Any]) -> str | None:
    try:
        ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        p = _base() / f"{ts}_{kind}.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        return str(p)
    except Exception:
        return None


def save_reason_png(kind: str, payload: dict[str, Any], bars: list[dict[str, Any]] | None = None) -> str | None:
    """Professional TradingView-style chart."""
    try:
        from app.services.chart_renderer import render_professional_chart
        path = render_professional_chart(payload, bars)
        return str(path) if path else None
    except Exception:
        # Fallback to simple chart
        return _save_simple_png(kind, payload, bars)


def _save_simple_png(kind: str, payload: dict[str, Any], bars: list[dict[str, Any]] | None = None) -> str | None:
    """Fallback simple chart if professional renderer fails."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        
        ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        p = _base() / f"{ts}_{kind}.png"
        
        W, H = 1200, 500
        pad_l, pad_r, pad_t, pad_b = 16, 16, 50, 50
        chart_w = W - pad_l - pad_r
        chart_h = H - pad_t - pad_b
        
        # colors
        bg = (13, 17, 23)
        grid = (33, 38, 45)
        text_primary = (230, 237, 243)
        text_secondary = (139, 148, 158)
        green = (46, 160, 67)
        red = (218, 54, 51)
        blue = (88, 166, 255)
        
        img = Image.new('RGB', (W, H), bg)
        draw = ImageDraw.Draw(img)
        
        try:
            font_title = ImageFont.truetype('arial.ttf', 14)
            font_level = ImageFont.truetype('arial.ttf', 11)
            font_price = ImageFont.truetype('arial.ttf', 10)
        except Exception:
            font_title = ImageFont.load_default()
            font_level = ImageFont.load_default()
            font_price = ImageFont.load_default()
        
        # header
        sym = payload.get('symbol', '')
        direction = payload.get('direction', '')
        entry = payload.get('entry')
        sl = payload.get('sl')
        tp1 = payload.get('tp1')
        rr = payload.get('rr_net')
        reason = payload.get('reason') or {}
        risk = reason.get('risk') or {}
        lot = risk.get('lot')
        risk_pct = risk.get('effective_risk_pct')
        
        hdr = f"{sym} {direction}"
        if entry: hdr += f" • Entry {entry:.2f}"
        if sl: hdr += f" SL {sl:.2f}"
        if tp1: hdr += f" TP {tp1:.2f}"
        if rr: hdr += f" • RR {rr:.1f}"
        if lot: hdr += f" • {lot} lot"
        if risk_pct: hdr += f" ({risk_pct:.2f}%)"
        
        bbox = draw.textbbox((0, 0), hdr, font=font_title)
        hdr_w = bbox[2] - bbox[0]
        draw.text((W//2 - hdr_w//2, 24), hdr, fill=text_primary, font=font_title)
        
        bars = list(bars or [])[-100:]
        
        if bars:
            highs = [float(b.get('high', 0)) for b in bars]
            lows = [float(b.get('low', 0)) for b in bars]
            hi, lo = max(highs), min(lows)
            rng = (hi - lo) or 1.0
            margin = rng * 0.02
            hi += margin
            lo -= margin
            rng = hi - lo
            
            def x(i): return pad_l + int((i + 0.5) * (chart_w / max(1, len(bars))))
            def y(v): return pad_t + int((hi - float(v)) * (chart_h / rng))
            
            # grid
            for k in [0, 2, 4]:
                yy = pad_t + k * chart_h//4
                vv = hi - k*rng/4
                draw.line([(pad_l, yy), (pad_l+chart_w, yy)], fill=grid, width=1)
                draw.text((W-pad_r+4, yy), f"{vv:.2f}", fill=text_secondary, font=font_price)
            
            # candles
            bw = max(1.5, (chart_w / max(1, len(bars))) * 0.5)
            for i, b in enumerate(bars):
                o = float(b.get('open', 0))
                h = float(b.get('high', 0))
                l = float(b.get('low', 0))
                c = float(b.get('close', 0))
                xx = x(i)
                is_up = c >= o
                color = green if is_up else red
                # wick
                draw.line([(xx, y(h)), (xx, y(l))], fill=color, width=1)
                # body
                top, bot = (o, c) if o >= c else (c, o)
                body_h = max(1, abs(y(o) - y(c)))
                draw.rectangle([xx - bw//2, y(top), xx + bw//2, y(top) + body_h], fill=color)
            
            # levels
            sig = payload.get('signal') or {}
            for key, color, label in [('entry', blue, 'ENTRY'), ('sl', red, 'SL'), ('tp1', green, 'TP')]:
                val = payload.get(key)
                if val is None and isinstance(sig, dict):
                    val = sig.get(key)
                if val is None and isinstance(risk.get('signal'), dict):
                    val = risk['signal'].get(key)
                try:
                    fv = float(val)
                except Exception:
                    continue
                if lo <= fv <= hi:
                    yy = y(fv)
                    # dashed line for SL/TP
                    if key in ('sl', 'tp1'):
                        for xx in range(pad_l, pad_l + chart_w, 8):
                            draw.line([(xx, yy), (min(xx + 4, pad_l + chart_w), yy)], fill=color, width=2)
                    else:
                        draw.line([(pad_l, yy), (pad_l + chart_w, yy)], fill=color, width=2)
                    draw.text((pad_l + 8, yy - 15), label, fill=color, font=font_level)
                    draw.text((W - pad_r - 50, yy - 15), f"{fv:.2f}", fill=color, font=font_level)
            
            # LLM note at bottom
            llm_note = reason.get('llm_note')
            if llm_note:
                words = str(llm_note).split()
                lines_text = []
                line = []
                for w in words:
                    if len(' '.join(line + [w])) > 90:
                        lines_text.append(' '.join(line))
                        line = [w]
                    else:
                        line.append(w)
                if line:
                    lines_text.append(' '.join(line))
                
                for i, nl in enumerate(lines_text[:2]):
                    draw.text((pad_l, H - pad_b + 20 + i * 14), nl, fill=text_secondary, font=font_price)
        else:
            draw.text((W//2 - 50, H//2), "No chart data", fill=text_secondary, font=font_title)
        
        img.save(p, 'PNG', optimize=True)
        return str(p)
    except Exception:
        return None


def save_reason_svg(kind: str, payload: dict[str, Any], bars: list[dict[str, Any]] | None = None) -> str | None:
    """Clean minimalist SVG chart: focused on price action + key levels."""
    try:
        ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        p = _base() / f"{ts}_{kind}.svg"
        W, H = 1200, 500
        pad_l, pad_r, pad_t, pad_b = 16, 16, 50, 50
        chart_w = W - pad_l - pad_r
        chart_h = H - pad_t - pad_b

        bars = list(bars or [])[-100:]
        parts = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}'>",
                 "<rect width='100%' height='100%' fill='#0d1117'/>"]

        # header: minimal, clean
        sym = payload.get('symbol', '')
        direction = payload.get('direction', '')
        entry = payload.get('entry')
        sl = payload.get('sl')
        tp1 = payload.get('tp1')
        rr = payload.get('rr_net')
        reason = payload.get('reason') or {}
        risk = reason.get('risk') or {}
        lot = risk.get('lot')
        risk_pct = risk.get('effective_risk_pct')
        
        # compact header line
        hdr = f"{sym} {direction}"
        if entry: hdr += f" • Entry {entry:.2f}"
        if sl: hdr += f" SL {sl:.2f}"
        if tp1: hdr += f" TP {tp1:.2f}"
        if rr: hdr += f" • RR {rr:.1f}"
        if lot: hdr += f" • {lot} lot"
        if risk_pct: hdr += f" ({risk_pct:.2f}%)"
        
        parts.append(f"<text x='{W/2}' y='24' font-size='14' fill='#e6edf3' font-family='system-ui,-apple-system,sans-serif' text-anchor='middle' font-weight='500'>{_esc(hdr)}</text>")

        if bars:
            highs = [float(b.get('high', 0)) for b in bars]
            lows = [float(b.get('low', 0)) for b in bars]
            hi, lo = max(highs), min(lows)
            rng = (hi - lo) or 1.0
            # add 2% padding top/bottom
            margin = rng * 0.02
            hi += margin
            lo -= margin
            rng = hi - lo
            
            def x(i): return pad_l + (i + 0.5) * (chart_w / max(1, len(bars)))
            def y(v): return pad_t + (hi - float(v)) * (chart_h / rng)
            
            # minimal grid: 3 lines only
            for k in [0, 2, 4]:
                yy = pad_t + k * chart_h/4
                vv = hi - k*rng/4
                parts.append(f"<line x1='{pad_l}' y1='{yy:.1f}' x2='{pad_l+chart_w}' y2='{yy:.1f}' stroke='#21262d' stroke-width='1'/>")
                parts.append(f"<text x='{W-pad_r+4}' y='{yy+4:.1f}' font-size='10' fill='#6e7681' font-family='system-ui'>{vv:.2f}</text>")
            
            # candles: thinner, cleaner
            bw = max(1.5, (chart_w / max(1,len(bars))) * 0.5)
            for i,b in enumerate(bars):
                o,h,l,c = float(b.get('open',0)),float(b.get('high',0)),float(b.get('low',0)),float(b.get('close',0))
                xx = x(i)
                is_up = c >= o
                color = '#2ea043' if is_up else '#da3633'
                # wick
                parts.append(f"<line x1='{xx:.1f}' y1='{y(h):.1f}' x2='{xx:.1f}' y2='{y(l):.1f}' stroke='{color}' stroke-width='1' opacity='0.6'/>")
                # body
                top, bot = (o,c) if o>=c else (c,o)
                bh = max(0.5, abs(y(o)-y(c)))
                parts.append(f"<rect x='{xx-bw/2:.1f}' y='{y(top):.1f}' width='{bw:.1f}' height='{bh:.1f}' fill='{color}' stroke='none'/>")

            # levels: clean, bold
            sig = payload.get('signal') or {}
            for key, color, label, style in [
                ('entry', '#58a6ff', 'ENTRY', 'solid'),
                ('sl', '#da3633', 'SL', 'dash'),
                ('tp1', '#2ea043', 'TP', 'dash')
            ]:
                val = payload.get(key)
                if val is None and isinstance(sig, dict): val = sig.get(key)
                if val is None and isinstance(risk.get('signal'), dict): val = risk['signal'].get(key)
                try:
                    fv = float(val)
                except Exception:
                    continue
                if lo <= fv <= hi:
                    yy = y(fv)
                    dash = '4,3' if style == 'dash' else 'none'
                    parts.append(f"<line x1='{pad_l}' y1='{yy:.1f}' x2='{pad_l+chart_w}' y2='{yy:.1f}' stroke='{color}' stroke-dasharray='{dash}' stroke-width='1.5' opacity='0.9'/>")
                    parts.append(f"<text x='{pad_l+8}' y='{yy-5:.1f}' font-size='11' fill='{color}' font-family='system-ui' font-weight='600'>{label}</text>")
                    parts.append(f"<text x='{W-pad_r-45}' y='{yy-5:.1f}' font-size='11' fill='{color}' font-family='system-ui' font-weight='500'>{fv:.2f}</text>")
            
            # LLM note at bottom if exists
            llm_note = reason.get('llm_note')
            if llm_note:
                note_lines = []
                words = str(llm_note).split()
                line = []
                for w in words:
                    if len(' '.join(line + [w])) > 90:
                        note_lines.append(' '.join(line))
                        line = [w]
                    else:
                        line.append(w)
                if line:
                    note_lines.append(' '.join(line))
                
                for i, nl in enumerate(note_lines[:2]):
                    parts.append(f"<text x='{pad_l}' y='{H-pad_b+20+i*14}' font-size='11' fill='#8b949e' font-family='system-ui'>{_esc(nl)}</text>")
        else:
            parts.append(f"<text x='{W/2}' y='{H/2}' font-size='13' fill='#6e7681' font-family='system-ui' text-anchor='middle'>No chart data</text>")

        parts.append('</svg>')
        p.write_text('\n'.join(parts), encoding='utf-8')
        return str(p)
    except Exception:
        return None


def capture_reason(kind: str, payload: dict[str, Any], bars: list[dict[str, Any]] | None = None) -> dict[str, str | None]:
    return {'json': save_reason_json(kind, payload), 'png': save_reason_png(kind, payload, bars), 'svg': save_reason_svg(kind, payload, bars)}
