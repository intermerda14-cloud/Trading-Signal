# Signal Capture Engine

## Overview
Automated signal capture system yang menghasilkan chart artifact visual + JSON reason setiap kali ada sinyal recorded, dan mengirim ke Telegram otomatis.

## Features

### 1. Multi-Format Capture
- **PNG**: Clean minimalist chart pakai PIL (dependency-free, works di Windows)
- **SVG**: Vector fallback untuk web/desktop viewer
- **JSON**: Full reason snapshot (risk/signal/spread/event/llm_note)

### 2. Chart Design
- **Minimalist & Clean**: Dark theme, fokus pada price action
- **100 bars M15**: Context trading tanpa noise
- **Level overlay**: Entry (solid blue), SL (dashed red), TP (dashed green)
- **Grid minimal**: 3 horizontal lines saja
- **LLM note**: Max 2 baris di bawah chart

### 3. Telegram Integration
- **Auto-send**: Setiap `record_signal()` dengan status actionable (`shadow_auto`, `shadow_assessed`, `demo_order_sent`, `demo_dry_run`)
- **Format rapi**: Emoji status/direction + struktur clean
- **Photo + Caption**: PNG dikirim sebagai photo (bukan document), caption formatted

### 4. Retention
- **14 hari** auto-cleanup (startup + harian scheduler)
- **Storage**: `data/reason_snapshots/YYYYMMDDTHHMMSS_{kind}.{json,png,svg}`

## Format Telegram

```
👁 SIGNAL CAPTURE
🟢 XAUUSDm BUY_LIMIT

Entry: 2685.50
SL: 2680.20 | TP: 2695.80
RR: 2.0 | Spread: ok
Lot: 0.02 (0.19% risk)

✅ ALLOWED

Trend M15 bullish kuat. Entry zona support. SL di bawah struktur. RR 2:1 net spread ok.

Status: shadow_auto
Mode: shadow | Profile: exness_demo
```

## Status Emoji Map
- `shadow_auto`: 👁 (auto shadow)
- `shadow_assessed`: 📊 (manual assess)
- `demo_order_sent`: ✅ (order sent)
- `demo_dry_run`: 🔍 (dry-run validation)
- `demo_order_failed`: ❌ (order failed)

## Direction Emoji
- BUY: 🟢
- SELL: 🔴

## Technical Stack
- **PIL (Pillow)**: PNG rendering
- **Native SVG**: Text-based vector fallback
- **Telegram Bot API**: `sendPhoto` with caption

## Usage

### Manual Capture
```python
from app.services.capture_service import capture_reason

payload = {
    'ts_utc': '2026-12-07T01:30:00Z',
    'symbol': 'XAUUSDm',
    'strategy': 'v1_plan_a',
    'direction': 'BUY_LIMIT',
    'entry': 2685.50,
    'sl': 2680.20,
    'tp1': 2695.80,
    'rr_net': 2.0,
    'spread_tier': 'ok',
    'status': 'shadow_auto',
    'mode': 'shadow',
    'reason': {
        'signal_status': 'CONFIRMED',
        'risk': {'allowed': True, 'lot': 0.02, 'effective_risk_pct': 0.19},
        'llm_note': 'Trend M15 bullish...'
    }
}

bars = [...]  # M15 OHLC bars

art = capture_reason('manual_test', payload, bars)
# Returns: {'json': '...path...', 'png': '...path...', 'svg': '...path...'}
```

### Auto-Send via record_signal
```python
from app.services.journal_service import record_signal

record_signal(
    ts_utc='2026-12-07T01:30:00Z',
    symbol='XAUUSDm', strategy='v1_plan_a', direction='BUY_LIMIT',
    entry=2685.50, sl=2680.20, tp1=2695.80, rr_net=2.0, spread_tier='ok',
    reason={
        'signal_status': 'CONFIRMED',
        'risk': {'allowed': True, 'lot': 0.02},
        'llm_note': 'Trend bullish...',
        '_bars_snapshot': bars  # M15 bars
    },
    status='shadow_auto', mode='shadow'
)
# Auto-captures PNG+SVG+JSON + sends to Telegram if enabled
```

## Configuration

### Telegram (config/telegram.json)
```json
{
  "token": "...",
  "chat_id": "..."
}
```

### Feature Flag
- `telegram_alert`: ON/OFF (default ON)

## Maintenance

### Cleanup Stale Artifacts
```bash
# Manual
POST /api/v1/maintenance/cleanup?snapshot_days=14

# Auto (startup + daily scheduler)
# Keeps artifacts < 14 days old
```

## Dependencies
- `pillow` (PIL): PNG rendering
- `httpx`: Telegram API calls

## Notes
- PNG preferred over SVG untuk Telegram (native photo display)
- SVG tetap disimpan untuk web/desktop viewer
- Chart width 1200px, height 500px (optimal untuk mobile + desktop)
- Font fallback: Arial/system default
- No external dependencies (Cairo/ReportLab tidak perlu)
