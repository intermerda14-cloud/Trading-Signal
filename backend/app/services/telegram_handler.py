from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.services.kill_switch import get_state as ks_get, activate as ks_on, deactivate as ks_off
from app.services.mt5_connector import MT5Connector
from app.services.journal_service import list_trades

logger = logging.getLogger(__name__)


WHITELIST_IDS: set[int] = {
    # PRD: whitelist dari config. Hardcode MVP; nanti baca dari YAML/env.
    # Format: Telegram user ID (integer). Grup chat ID juga bisa (negatif).
    # Contoh: 123456789, -1005973313793
    -1005973313793,  # grup chat ID dari telegram.json
}


def is_authorized(user_id: int | None, chat_id: int | None) -> bool:
    """Check apakah user/chat boleh kontrol. user_id=None untuk grup chat tanpa user."""
    if user_id and user_id in WHITELIST_IDS:
        return True
    if chat_id and chat_id in WHITELIST_IDS:
        return True
    return False


def handle_command(cmd: str, args: list[str], settings: Settings, user_id: int | None, chat_id: int | None) -> str:
    """Process command /status /posisi /laporan /pause /resume /killswitch. Return reply text."""
    if not is_authorized(user_id, chat_id):
        return "⛔ Unauthorized. Command diabaikan."

    cmd_lower = cmd.lower()

    if cmd_lower == "/status":
        ks = ks_get()
        try:
            mt5 = MT5Connector(settings.mt5)
            acc = mt5.account_info()
            connected = acc.get("connected", False)
            balance = acc.get("balance", 0)
            equity = acc.get("equity", 0)
            server = acc.get("server", "unknown")
        except Exception:
            connected = False
            balance = equity = 0
            server = "error"
        return f"""📊 *Status*

Mode: `{settings.app.mode}`
MT5: `{server}` {'✅' if connected else '❌'}
Balance: `${balance:.2f}`
Equity: `${equity:.2f}`

Kill switch: {'🔴 AKTIF' if ks.active else '🟢 NONAKTIF'}
Reason: {ks.reason or '-'}
"""

    elif cmd_lower == "/posisi":
        # TODO: list open positions dari MT5 atau jurnal
        return "📋 *Posisi terbuka*\n\nBelum ada posisi. (MVP: query MT5 positions_get belum diimplementasi)"

    elif cmd_lower == "/laporan":
        # compute stats inline (endpoint /api/v1/journal/stats does this; reuse logic)
        trades = list_trades(10000)
        closed = [t for t in trades if t.get("r_multiple") is not None or t.get("pnl") is not None]
        wins = [t for t in closed if (t.get("r_multiple") or 0) > 0 or (t.get("pnl") or 0) > 0]
        losses = [t for t in closed if (t.get("r_multiple") or 0) <= 0 and (t.get("pnl") or 0) <= 0]
        net_r = sum(float(t.get("r_multiple") or 0) for t in closed)
        gross_win = sum(float(t.get("r_multiple") or 0) for t in closed if (t.get("r_multiple") or 0) > 0)
        gross_loss = abs(sum(float(t.get("r_multiple") or 0) for t in closed if (t.get("r_multiple") or 0) < 0))
        pf = (gross_win / gross_loss) if gross_loss > 0 else None
        wr = round(100 * len(wins) / len(closed), 2) if closed else 0.0
        exp = round(net_r / len(closed), 4) if closed else 0.0
        return f"""📈 *Laporan Jurnal*

Trade closed: {len(closed)}
Wins / Losses: {len(wins)} / {len(losses)}
Win rate: {wr:.1f}%
Net R: {net_r:.2f}
Profit factor: {pf:.2f if pf else '-'}
Expectancy: {exp:.3f}R
"""

    elif cmd_lower == "/pause":
        # pause = kill switch ON
        if ks_get().active:
            return "⚠️ Kill switch sudah aktif."
        ks_on(reason="manual pause via Telegram", triggered_by="telegram")
        return "⏸ *Paused*. Kill switch aktif. Sinyal baru diblokir."

    elif cmd_lower == "/resume":
        if not ks_get().active:
            return "⚠️ Kill switch sudah nonaktif."
        ks_off()
        return "▶️ *Resumed*. Kill switch nonaktif. Sinyal bisa jalan."

    elif cmd_lower == "/killswitch":
        # toggle
        ks = ks_get()
        if ks.active:
            ks_off()
            return "🟢 Kill switch *nonaktif*."
        else:
            ks_on(reason="manual via Telegram /killswitch", triggered_by="telegram")
            return "🔴 Kill switch *aktif*. Sinyal diblokir."

    else:
        return f"❓ Command tidak dikenal: `{cmd}`\n\nCommand tersedia:\n/status /posisi /laporan /pause /resume /killswitch"
