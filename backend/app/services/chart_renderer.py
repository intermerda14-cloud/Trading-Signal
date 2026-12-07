"""Ultra-clean professional TradingView-style chart renderer."""
from __future__ import annotations
from typing import Any
from pathlib import Path
from datetime import datetime, timezone


def render_professional_chart(payload: dict[str, Any], bars: list[dict[str, Any]] | None = None) -> Path | None:
    """Render clean professional chart like TradingView."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        import math
        
        # Setup
        ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        base_dir = Path(__file__).resolve().parents[3] / 'data' / 'reason_snapshots'
        base_dir.mkdir(parents=True, exist_ok=True)
        output_path = base_dir / f"{ts}_pro.png"
        
        # Canvas - clean proportions
        W, H = 1200, 700
        margin = 60
        chart_w = W - margin * 2
        chart_h = H - margin * 2
        
        # Professional TradingView colors
        bg = (22, 27, 39)  # Dark background
        chart_bg = (16, 20, 30)  # Darker chart area
        grid = (28, 33, 45)  # Subtle grid
        border = (45, 52, 67)  # Border lines
        
        text_white = (220, 225, 235)
        text_gray = (145, 155, 170)
        text_dim = (95, 105, 120)
        
        bull = (34, 171, 148)  # Teal green
        bear = (242, 54, 69)   # Red
        entry_color = (59, 130, 246)  # Blue
        
        img = Image.new('RGB', (W, H), bg)
        draw = ImageDraw.Draw(img)
        
        # Fonts
        try:
            font_lg = ImageFont.truetype('arial.ttf', 15)
            font_md = ImageFont.truetype('arial.ttf', 12)
            font_sm = ImageFont.truetype('arial.ttf', 10)
            font_xs = ImageFont.truetype('arial.ttf', 9)
        except:
            font_lg = font_md = font_sm = font_xs = ImageFont.load_default()
        
        # Extract data
        sym = payload.get('symbol', 'XAUUSD')
        direction = payload.get('direction', '')
        is_long = 'BUY' in direction
        
        entry = payload.get('entry')
        sl = payload.get('sl')
        tp = payload.get('tp1')
        rr = payload.get('rr_net')
        
        reason = payload.get('reason') or {}
        risk = reason.get('risk') or {}
        allowed = risk.get('allowed', False)
        
        # Header - clean and minimal
        draw.text((20, 15), sym, fill=text_white, font=font_lg)
        
        dir_txt = "▲ LONG" if is_long else "▼ SHORT"
        dir_col = bull if is_long else bear
        draw.text((20, 38), dir_txt, fill=dir_col, font=font_md)
        
        # Status badge
        status_txt = "✓" if allowed else "✗"
        status_col = bull if allowed else bear
        badge_x, badge_y = 110, 36
        draw.rectangle([badge_x, badge_y, badge_x + 24, badge_y + 20], fill=status_col, outline=status_col)
        draw.text((badge_x + 6, badge_y + 3), status_txt, fill=(255, 255, 255), font=font_md)
        
        # Key levels - top right corner, clean layout
        info_x = W - 160
        info_y = 15
        line_h = 20
        
        if entry:
            draw.text((info_x, info_y), f"Entry", fill=text_dim, font=font_xs)
            draw.text((info_x, info_y + 10), f"{entry:.2f}", fill=entry_color, font=font_md)
            info_y += line_h + 10
        
        if sl:
            draw.text((info_x, info_y), f"Stop", fill=text_dim, font=font_xs)
            draw.text((info_x, info_y + 10), f"{sl:.2f}", fill=bear, font=font_md)
            info_y += line_h + 10
        
        if tp:
            draw.text((info_x, info_y), f"Target", fill=text_dim, font=font_xs)
            draw.text((info_x, info_y + 10), f"{tp:.2f}", fill=bull, font=font_md)
            info_y += line_h + 10
        
        if rr:
            draw.text((info_x, info_y), f"Risk/Reward", fill=text_dim, font=font_xs)
            draw.text((info_x, info_y + 10), f"{rr:.1f}:1", fill=text_gray, font=font_md)
        
        # Chart area border
        chart_x = margin
        chart_y = margin + 60
        draw.rectangle([chart_x, chart_y, chart_x + chart_w, chart_y + chart_h], outline=border, width=1)
        
        bars = list(bars or [])[-80:]  # 80 bars for clean spacing
        
        if bars and len(bars) > 10:
            # Calculate price range
            highs = [float(b['high']) for b in bars]
            lows = [float(b['low']) for b in bars]
            hi = max(highs)
            lo = min(lows)
            rng = hi - lo
            
            if rng == 0:
                rng = 1.0
            
            # Add padding
            padding = rng * 0.1
            hi += padding
            lo -= padding
            rng = hi - lo
            
            # Coordinate helpers
            def x(i):
                return chart_x + int((i + 0.5) * chart_w / len(bars))
            
            def y(price):
                return chart_y + int((hi - price) * chart_h / rng)
            
            # Grid - horizontal lines only, very subtle
            num_lines = 5
            for i in range(num_lines + 1):
                yy = chart_y + i * (chart_h // num_lines)
                price_at_line = hi - i * (rng / num_lines)
                
                # Grid line
                draw.line([(chart_x + 1, yy), (chart_x + chart_w - 1, yy)], fill=grid, width=1)
                
                # Price label - right side
                draw.text((chart_x + chart_w + 8, yy - 5), f"{price_at_line:.2f}", fill=text_dim, font=font_xs)
            
            # Candles - clean and sharp
            candle_w = max(2, int(chart_w / len(bars) * 0.7))
            
            for i, bar in enumerate(bars):
                o = float(bar['open'])
                h = float(bar['high'])
                l = float(bar['low'])
                c = float(bar['close'])
                
                xx = x(i)
                is_up = c >= o
                color = bull if is_up else bear
                
                # Wick (thin line)
                draw.line([(xx, y(h)), (xx, y(l))], fill=color, width=1)
                
                # Body (rectangle)
                body_top = max(o, c)
                body_bot = min(o, c)
                body_h = max(1, abs(y(o) - y(c)))
                
                if body_h < 2:  # Doji
                    draw.line([(xx - candle_w//2, y(o)), (xx + candle_w//2, y(o))], fill=color, width=2)
                else:
                    draw.rectangle([
                        xx - candle_w//2, y(body_top),
                        xx + candle_w//2, y(body_top) + body_h
                    ], fill=color, outline=color)
            
            # Trade levels - clean lines with labels
            level_line_width = 2
            
            # Entry level
            if entry and lo <= entry <= hi:
                yy = y(entry)
                # Solid line
                draw.line([(chart_x + 1, yy), (chart_x + chart_w - 1, yy)], fill=entry_color, width=level_line_width)
                # Label with background
                label = f"ENTRY {entry:.2f}"
                bbox = draw.textbbox((0, 0), label, font=font_sm)
                label_w = bbox[2] - bbox[0]
                label_h = bbox[3] - bbox[1]
                label_x = chart_x + 10
                label_y = yy - label_h - 8
                
                # Background rectangle
                draw.rectangle([label_x - 4, label_y - 2, label_x + label_w + 4, label_y + label_h + 2], fill=entry_color)
                draw.text((label_x, label_y), label, fill=(255, 255, 255), font=font_sm)
            
            # Stop Loss
            if sl and lo <= sl <= hi:
                yy = y(sl)
                # Dashed line
                dash_len = 8
                for xx in range(chart_x, chart_x + chart_w, dash_len * 2):
                    draw.line([(xx, yy), (min(xx + dash_len, chart_x + chart_w), yy)], fill=bear, width=level_line_width)
                
                label = f"STOP {sl:.2f}"
                bbox = draw.textbbox((0, 0), label, font=font_sm)
                label_w = bbox[2] - bbox[0]
                label_h = bbox[3] - bbox[1]
                label_x = chart_x + 10
                label_y = yy + 8
                
                draw.rectangle([label_x - 4, label_y - 2, label_x + label_w + 4, label_y + label_h + 2], fill=bear)
                draw.text((label_x, label_y), label, fill=(255, 255, 255), font=font_sm)
            
            # Take Profit
            if tp and lo <= tp <= hi:
                yy = y(tp)
                # Dashed line
                dash_len = 8
                for xx in range(chart_x, chart_x + chart_w, dash_len * 2):
                    draw.line([(xx, yy), (min(xx + dash_len, chart_x + chart_w), yy)], fill=bull, width=level_line_width)
                
                label = f"TARGET {tp:.2f}"
                bbox = draw.textbbox((0, 0), label, font=font_sm)
                label_w = bbox[2] - bbox[0]
                label_h = bbox[3] - bbox[1]
                label_x = chart_x + chart_w - label_w - 14
                label_y = yy - label_h - 8
                
                draw.rectangle([label_x - 4, label_y - 2, label_x + label_w + 4, label_y + label_h + 2], fill=bull)
                draw.text((label_x, label_y), label, fill=(255, 255, 255), font=font_sm)
        
        else:
            # No data
            draw.text((W//2 - 50, H//2), "No chart data", fill=text_dim, font=font_md)
        
        # Footer - analysis note
        llm_note = reason.get('llm_note', '')
        if llm_note:
            footer_y = H - 45
            # Word wrap
            words = llm_note.split()
            lines = []
            line = []
            max_width = W - 40
            
            for word in words:
                test = ' '.join(line + [word])
                bbox = draw.textbbox((0, 0), test, font=font_xs)
                if bbox[2] - bbox[0] > max_width:
                    if line:
                        lines.append(' '.join(line))
                    line = [word]
                else:
                    line.append(word)
            if line:
                lines.append(' '.join(line))
            
            # Draw up to 2 lines
            for i, ln in enumerate(lines[:2]):
                draw.text((20, footer_y + i * 12), ln, fill=text_gray, font=font_xs)
        
        # Watermark
        draw.text((W - 110, H - 15), "Signal Trader", fill=text_dim, font=font_xs)
        
        img.save(output_path, 'PNG', optimize=True)
        return output_path
        
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Chart render failed: {e}")
        return None
