from __future__ import annotations

from typing import Any
from pathlib import Path
import httpx


def _svg_to_jpg(svg_path: Path) -> Path | None:
    """Not needed anymore - use PNG directly."""
    return None


def send_signal_capture_alert(signal_data: dict[str, Any], artifact_paths: dict[str, str | None], settings) -> dict[str, Any]:
    """Send signal capture chart + summary to Telegram."""
    try:
        from app.services.telegram_bot import get_bot
        from pathlib import Path
        
        bot = get_bot()
        if not bot.enabled:
            return {"ok": False, "reason": "telegram disabled"}
        
        # prefer PNG over SVG
        img_path = artifact_paths.get('png') or artifact_paths.get('svg')
        if not img_path:
            return {"ok": False, "reason": "no image artifact"}
        
        img_path = Path(img_path)
        if not img_path.exists():
            return {"ok": False, "reason": "image file missing"}
        
        sym = signal_data.get('symbol', '')
        direction = signal_data.get('direction', '')
        entry = signal_data.get('entry')
        sl = signal_data.get('sl')
        tp1 = signal_data.get('tp1')
        rr = signal_data.get('rr_net')
        spread_tier = signal_data.get('spread_tier', '')
        status = signal_data.get('status', '')
        
        reason = signal_data.get('reason') or {}
        risk = reason.get('risk') or {}
        lot = risk.get('lot')
        risk_pct = risk.get('effective_risk_pct')
        allowed = risk.get('allowed')
        risk_reason = risk.get('reason', '')
        llm_note = reason.get('llm_note', '')
        
        # format with emoji + clean structure
        status_emoji = {
            'shadow_auto': '👁',
            'shadow_assessed': '📊',
            'demo_order_sent': '✅',
            'demo_dry_run': '🔍',
            'demo_order_failed': '❌',
        }.get(status, '📌')
        
        dir_emoji = '🟢' if 'BUY' in direction else '🔴'
        
        lines = [
            f"{status_emoji} SIGNAL CAPTURE",
            f"{dir_emoji} {sym} {direction}",
            "",
        ]
        
        if entry and sl and tp1:
            lines.append(f"Entry: {entry:.2f}")
            lines.append(f"SL: {sl:.2f} | TP: {tp1:.2f}")
        
        if rr:
            lines.append(f"RR: {rr:.1f} | Spread: {spread_tier}")
        
        if lot and risk_pct:
            lines.append(f"Lot: {lot} ({risk_pct:.2f}% risk)")
        
        lines.append("")
        
        if allowed:
            lines.append("✅ ALLOWED")
        else:
            lines.append(f"🚫 BLOCKED: {risk_reason}")
        
        if llm_note:
            lines.append("")
            lines.append(llm_note[:300])
        
        lines.append("")
        lines.append(f"Status: {status}")
        lines.append(f"Mode: {settings.app.mode} | Profile: {settings.profile}")
        
        caption = "\n".join(lines)
        
        # send photo with caption
        try:
            with open(img_path, 'rb') as f:
                url = f'https://api.telegram.org/bot{bot.token}/sendPhoto'
                files = {'photo': (f'signal_{sym}.{img_path.suffix[1:]}', f, 'image/png' if img_path.suffix == '.png' else 'image/jpeg')}
                data = {'chat_id': bot.chat_id, 'caption': caption}
                resp = httpx.post(url, files=files, data=data, timeout=30)
                
                if resp.status_code != 200:
                    # fallback: send message only
                    bot.send_message(caption)
                    return {"ok": False, "reason": f"telegram photo send failed: {resp.status_code}", "sent": "message_only"}
        except Exception as e:
            # fallback
            bot.send_message(caption)
            return {"ok": False, "reason": f"photo send error: {type(e).__name__}", "sent": "message_only"}
        
        return {"ok": True, "sent": "photo+caption"}
    except Exception as e:
        return {"ok": False, "reason": f"{type(e).__name__}: {e}"}
