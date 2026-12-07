"""v1 (Plan A / S0) engine - pure python, causal.

Sumber aturan: docs/DOKUMENTASI_STRATEGI_V1_ECN.md
Referensi implementasi: D:/raipi/BTCXAU-AN/core (indicators/scenarios/backtest).
Engine ini harus identik perilakunya dengan referensi untuk input yang sama.

INVARIAN KAUSAL:
- Hanya bar CLOSED yang dipakai. Caller wajib mengirim bar yang sudah close.
- build_scenario memakai candle M5 terakhir yang sudah close (trigger dari m5_closed[-1]).
- Backtest/replay memasang order mulai bar i+1 (tidak pernah bar sinyal).
- Tidak ada lookback ke masa depan.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Literal


# ---------------- indicators ----------------

def ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2 / (period + 1)
    out = [float(values[0])]
    for v in values[1:]:
        out.append(float(v) * k + out[-1] * (1 - k))
    return out


def trend_label(closes: list[float], period: int = 50) -> str:
    if len(closes) < period + 2:
        return "Sideways"
    e = ema(closes, period)
    harga = closes[-1]
    sekarang = e[-1]
    sebelumnya = e[-2]
    if harga > sekarang and sekarang > sebelumnya:
        return "Bullish"
    if harga < sekarang and sekarang < sebelumnya:
        return "Bearish"
    return "Sideways"


def merge_trend(*labels: str) -> str:
    if "Bullish" in labels and "Bearish" not in labels:
        return "Bullish"
    if "Bearish" in labels and "Bullish" not in labels:
        return "Bearish"
    return "Sideways"


def _cluster(values: list[float], tolerance: float = 0.0015) -> list[tuple[float, float]]:
    zones: list[tuple[float, float]] = []
    for value in sorted(values):
        if zones and abs(value - zones[-1][1]) / max(value, 1e-12) <= tolerance:
            zones[-1] = (min(zones[-1][0], value), max(zones[-1][1], value))
        else:
            zones.append((value, value))
    return zones


def swing_zones(bars: list[dict], lookback: int = 3, limit: int = 8) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Support/resistance dari swing low/high, dikelompokkan jadi zona."""
    n = len(bars)
    if n < lookback * 2 + 2:
        return [], []
    lows = [float(b["low"]) for b in bars]
    highs = [float(b["high"]) for b in bars]
    support: list[float] = []
    resistance: list[float] = []
    for i in range(lookback, n - lookback):
        window_low = min(lows[i - lookback : i + lookback + 1])
        window_high = max(highs[i - lookback : i + lookback + 1])
        if lows[i] == window_low:
            support.append(lows[i])
        if highs[i] == window_high:
            resistance.append(highs[i])
    return _cluster(support[-limit:]), _cluster(resistance[-limit:])


def candle_signal(bars: list[dict]) -> str:
    """Pin Bar / Engulfing pada candle terakhir dari list yang diberikan.
    Caller harus mengirim bar yang SUDAH CLOSE saja.
    """
    if len(bars) < 2:
        return "Tidak ada konfirmasi"
    last = bars[-1]
    prev = bars[-2]
    o = float(last["open"]); c = float(last["close"])
    h = float(last["high"]); l = float(last["low"])
    body = abs(c - o)
    range_hl = h - l
    if range_hl <= 0:
        return "Tidak ada konfirmasi"
    upper = h - max(o, c)
    lower = min(o, c) - l
    if lower >= 2 * body and lower / range_hl >= 0.6:
        return "Pin Bar Bullish"
    if upper >= 2 * body and upper / range_hl >= 0.6:
        return "Pin Bar Bearish"
    prev_o = float(prev["open"]); prev_c = float(prev["close"])
    bull_engulf = (c > o and prev_c < prev_o and c >= prev_o and o <= prev_c)
    bear_engulf = (c < o and prev_c > prev_o and c <= prev_o and o >= prev_c)
    if bull_engulf:
        return "Engulfing Bullish"
    if bear_engulf:
        return "Engulfing Bearish"
    return "Tidak ada konfirmasi"


# ---------------- scenario / Plan A ----------------

AMBANG_SPREAD_OK = 10.0
AMBANG_SPREAD_TOLAK = 20.0


def _rasio(entry: float, sl: float, tp: float) -> float:
    risiko = abs(entry - sl)
    if risiko <= 0:
        return 0.0
    return round(abs(tp - entry) / risiko, 2)


def _id_harga(nilai: float) -> str:
    return f"{nilai:.2f}" if abs(nilai) >= 100 else f"{nilai:.5f}"


def _metrik_spread(entry: float, sl: float, tp: float, spread: float) -> dict:
    risiko = abs(entry - sl)
    biaya = max(float(spread or 0), 0.0)
    if risiko <= 0:
        return {"spread": biaya, "spread_risk_pct": 100.0, "spread_tier": "TOLAK", "rr_net": 0.0}
    reward = abs(tp - entry)
    net = max(0.0, (reward - biaya) / (risiko + biaya))
    rasio = biaya / risiko
    if rasio <= AMBANG_SPREAD_OK / 100:
        tier = "OK"
    elif rasio <= AMBANG_SPREAD_TOLAK / 100:
        tier = "WASPADA"
    else:
        tier = "TOLAK"
    return {
        "spread": round(biaya, 5),
        "spread_risk_pct": round(rasio * 100, 2),
        "spread_tier": tier,
        "rr_net": round(net, 2),
    }


def status_sinyal(s: dict) -> str:
    a = s.get("plan_a", {})
    if s.get("confirmed"):
        if a.get("spread_tier") == "WASPADA":
            return "VALID - SPREAD WASPADA"
        return "VALID"
    if a.get("spread_tier") == "TOLAK":
        return "TIDAK VALID - SPREAD"
    if s.get("news_warning"):
        return "TIDAK VALID - NEWS"
    if s.get("trend") == "Sideways":
        return "TIDAK VALID - SIDEWAYS"
    if float(a.get("rr_net", 0) or 0) < 1.5:
        return "TIDAK VALID - RR NET"
    if "Tidak ada konfirmasi" in str(s.get("trigger", "")):
        return "MENUNGGU TRIGGER"
    return "TIDAK VALID - CEK PLAN C"


def build_scenario(
    symbol: str,
    frames: dict[str, list[dict]],
    *,
    timeframe: str = "M15",
    news_warning: str | None = None,
    spread: float = 0.0,
) -> dict:
    df = frames.get(timeframe) or frames.get("M15") or []
    if len(df) == 0:
        raise ValueError("frame sinyal kosong")
    last = df[-1]
    price = float(last["close"])

    h4 = frames.get("H4") or df
    h1 = frames.get("H1") or df
    h4_closes = [float(b["close"]) for b in h4]
    h1_closes = [float(b["close"]) for b in h1]
    trend = merge_trend(trend_label(h4_closes), trend_label(h1_closes))

    support, resistance = swing_zones(df)
    sup = next((z for z in reversed(support) if z[1] < price), None)
    res = next((z for z in resistance if z[0] > price), None)
    if sup is None:
        sup = (price * 0.995, price * 0.995)
    if res is None:
        res = (price * 1.005, price * 1.005)

    lebar = max(res[1] - res[0], sup[1] - sup[0], price * 0.0005)
    closes = [float(b["close"]) for b in df]
    ema50 = ema(closes, 50)[-1] if closes else price

    m5 = frames.get("M5") or df
    # CAUSAL: trigger hanya dari candle M5 yang sudah close.
    # Caller (MT5Connector.fetch_bars default include_forming=False) sudah drop forming bar.
    # Jangan double-drop di sini; tetap aman untuk input historis (semua bar sudah close).
    m5_closed = m5
    trigger = candle_signal(m5_closed)
    trigger_waktu = str(m5_closed[-1].get("time", "-")) if m5_closed else "-"

    if trend == "Bullish":
        entry = (sup[0] + sup[1]) / 2
        sl = sup[0] - lebar * 0.5
        tp1 = res[0]
        tp2 = res[1] + lebar
        arah = f"BUY pullback ke support {timeframe}"
        break_entry = res[1] + lebar * 0.2
        break_sl = res[0] - lebar * 0.5
        break_tp1 = break_entry + abs(break_entry - break_sl) * 1.5
        break_tp2 = break_entry + abs(break_entry - break_sl) * 3
        break_note = f"Beli jika resistance {timeframe} ditembus candle {timeframe} close."
        order_a, order_b = "BUY LIMIT", "BUY STOP"
        catatan_a = (f"BUY LIMIT di zona support {timeframe}. Eksekusi hanya setelah harga menyentuh zona dan M5 memberi Pin Bar/Engulfing bullish.")
        catatan_b = (f"BUY STOP di atas resistance {timeframe}. Eksekusi hanya jika candle {timeframe} close di atas resistance, bukan sekadar menyentuh.")
    elif trend == "Bearish":
        entry = (res[0] + res[1]) / 2
        sl = res[1] + lebar * 0.5
        tp1 = sup[1]
        tp2 = sup[0] - lebar
        arah = f"SELL pullback ke resistance {timeframe}"
        break_entry = sup[0] - lebar * 0.2
        break_sl = sup[1] + lebar * 0.5
        break_tp1 = break_entry - abs(break_entry - break_sl) * 1.5
        break_tp2 = break_entry - abs(break_entry - break_sl) * 3
        break_note = f"Jual jika support {timeframe} ditembus candle {timeframe} close."
        order_a, order_b = "SELL LIMIT", "SELL STOP"
        catatan_a = (f"SELL LIMIT di zona resistance {timeframe}. Eksekusi hanya setelah harga menyentuh zona dan M5 memberi Pin Bar/Engulfing bearish.")
        catatan_b = (f"SELL STOP di bawah support {timeframe}. Eksekusi hanya jika candle {timeframe} close di bawah support.")
    else:
        entry = price
        sl = price - lebar
        tp1 = price + lebar
        tp2 = price + lebar * 2
        arah = "Netral - tidak ada arah dominan"
        break_entry = price; break_sl = price - lebar
        break_tp1 = price + lebar; break_tp2 = price + lebar * 2
        break_note = "Tidak ada breakout valid saat trend Sideways."
        order_a = order_b = "NO ORDER"
        catatan_a = "Tidak ada entry. H4/H1 sideways: tidak ada arah dominan."
        catatan_b = "Tidak ada breakout valid saat sideways. Tunggu trend jelas."

    rr = _rasio(entry, sl, tp1)
    break_rr = _rasio(break_entry, break_sl, break_tp1)
    spread = max(float(spread or 0), 0.0)
    metrik_a = _metrik_spread(entry, sl, tp1, spread)
    metrik_b = _metrik_spread(break_entry, break_sl, break_tp1, spread)

    if news_warning:
        warning = f"No Trade / Wait - {news_warning}"
        alasan = "News high-impact dalam 2 jam. Spread/spike bisa merusak SL. Tunggu 15 menit setelah rilis sebelum entry."
    elif trend == "Sideways":
        warning = "No Man's Land - H4/H1 Sideways. Tidak ada edge."
        alasan = "Tidak ada arah dominan di H4/H1. Entry akan berupa tebakan."
    elif rr < 1.5 or metrik_a["rr_net"] < 1.5:
        warning = f"No Man's Land - R:R net {metrik_a['rr_net']} < 1.5 (gross {rr}, spread {metrik_a['spread_risk_pct']}% risiko)."
        alasan = "Setelah biaya spread, risiko lebih besar dari target."
    elif metrik_a["spread_tier"] == "TOLAK":
        warning = f"No Trade / Wait - spread {metrik_a['spread_risk_pct']}% dari risiko. Terlalu lebar."
        alasan = "Spread terlalu besar dibanding jarak SL. Cari saat likuiditas tinggi atau tunggu spread turun."
    elif "Tidak ada konfirmasi" in trigger:
        warning = f"Tunggu trigger M5/M1: Pin Bar atau Engulfing di zona {timeframe}."
        alasan = "Harga belum memberi konfirmasi. Jangan masuk hanya karena menyentuh zona."
    elif metrik_a["spread_tier"] == "WASPADA":
        warning = f"Trigger terlihat. Spread {metrik_a['spread_risk_pct']}% dari risiko - waspada."
        alasan = "Trigger valid, tapi biaya spread cukup besar. Kurangi lot atau tunggu spread turun."
    else:
        warning = "Trigger terlihat. Validasi manual sebelum entry."
        alasan = "Trigger valid. Cek ulang arah trend, zona, dan spread sebelum entry."

    hasil = {
        "symbol": symbol,
        "timeframe": timeframe,
        "price": price,
        "ema50": ema50,
        "trend": trend,
        "trigger": trigger,
        "trigger_waktu": trigger_waktu,
        "support": sup,
        "resistance": res,
        "plan_a": {
            "label": "Plan A - Trend Following",
            "order": order_a,
            "arah": arah,
            "entry": entry,
            "sl": sl,
            "tp1": tp1,
            "tp2": tp2,
            "rr": rr,
            "rr_net": metrik_a["rr_net"],
            "spread": metrik_a["spread"],
            "spread_risk_pct": metrik_a["spread_risk_pct"],
            "spread_tier": metrik_a["spread_tier"],
            "catatan": catatan_a,
        },
        "plan_b": {
            "label": "Plan B - Breakout (Rencana, tidak aktif)",
            "order": order_b,
            "entry": break_entry,
            "sl": break_sl,
            "tp1": break_tp1,
            "tp2": break_tp2,
            "rr": break_rr,
            "rr_net": metrik_b["rr_net"],
            "spread": metrik_b["spread"],
            "spread_risk_pct": metrik_b["spread_risk_pct"],
            "spread_tier": metrik_b["spread_tier"],
            "note": break_note,
            "catatan": catatan_b,
            "validated": False,
            "executable": False,
            "rencana": True,
        },
        "plan_c": {"label": "Plan C - Warning", "order": "NO TRADE", "pesan": warning, "penjelasan": alasan},
        "warning": warning,
        "spread": spread,
        "news_warning": news_warning,
        "news_status": news_warning or "Tidak ada high-impact USD dalam 2 jam ke depan.",
        "max_hold_bars": 50,
        "max_hold_seconds": 50 * 15 * 60,
    }
    arah_sinyal = "LONG" if trend == "Bullish" else "SHORT" if trend == "Bearish" else "NONE"
    hasil["signal_id"] = f"{symbol}-{timeframe}-A-NONE" if arah_sinyal == "NONE" else f"{symbol}-{timeframe}-A-{arah_sinyal}-{_id_harga(entry)}"
    hasil["confirmed"] = signal_alert(hasil) is not None
    hasil["signal_status"] = status_sinyal(hasil)
    return hasil


def signal_alert(s: dict) -> dict | None:
    picu = s.get("trigger", "")
    if "Engulfing" not in picu and "Pin Bar" not in picu:
        return None
    if s.get("trend") not in {"Bullish", "Bearish"}:
        return None
    plan = s.get("plan_a", {})
    rr = float(plan.get("rr", 0) or 0)
    rr_net = float(plan.get("rr_net", rr) or 0)
    if rr < 1.5 or rr_net < 1.5:
        return None
    if plan.get("spread_tier") == "TOLAK":
        return None
    if "No Trade" in s.get("plan_c", {}).get("pesan", ""):
        return None
    return {
        "arah": "LONG" if s["trend"] == "Bullish" else "SHORT",
        "symbol": s.get("symbol", ""),
        "entry": float(plan["entry"]),
        "rr": rr,
        "rr_net": rr_net,
        "spread": float(plan.get("spread", 0) or 0),
        "signal_id": s.get("signal_id", ""),
        "mode": "limit",
    }


# ---------------- backtest / replay (causal, bar-by-bar) ----------------

def _potong(bars: list[dict], t: int, n: int) -> list[dict]:
    # bars sorted by time asc; t is epoch seconds
    # take bars with time <= t (closed at/before t), last n
    # linear scan from end is fine for n small; keep simple
    out = [b for b in bars if int(b["time"]) <= int(t)]
    return out[-n:]


def simulasi_trade(df: list[dict], i: int, info: dict, plan: dict, *, max_hold: int = 50, spread: float = 0.0) -> dict | None:
    arah = info["arah"]
    mode = info.get("mode", "limit")
    try:
        entry = float(plan["entry"]); sl = float(plan["sl"]); tp1 = float(plan["tp1"]); rr = float(plan.get("rr", 0) or 0)
    except (KeyError, TypeError, ValueError):
        return None
    if entry <= 0 or sl <= 0 or tp1 <= 0:
        return None
    risiko = abs(entry - sl)
    biaya = max(float(spread or 0), 0.0)
    penyebut = risiko + biaya if risiko + biaya > 0 else 1.0
    terisi = False
    harga_entry = entry
    bar_entry = -1
    bar_keluar = -1
    hasil: float | None = None
    alasan = ""
    akhir = min(i + max_hold + 1, len(df))

    for j in range(i + 1, akhir):
        bar = df[j]
        o = float(bar["open"]); h = float(bar["high"]); l = float(bar["low"]); c = float(bar["close"])
        bar_keluar = j
        if not terisi:
            if mode == "stop":
                if arah == "LONG" and h >= entry:
                    harga_entry = max(o, entry); terisi = True; bar_entry = j
                elif arah == "SHORT" and l <= entry:
                    harga_entry = min(o, entry); terisi = True; bar_entry = j
                else:
                    continue
            elif arah == "LONG" and l <= entry:
                harga_entry = min(o, entry); terisi = True; bar_entry = j
            elif arah == "SHORT" and h >= entry:
                harga_entry = max(o, entry); terisi = True; bar_entry = j
            else:
                continue
        if arah == "LONG":
            if l <= sl:
                hasil, alasan = -1.0, "SL"; break
            if h >= tp1:
                hadiah = tp1 - harga_entry
                hasil, alasan = (hadiah - biaya) / penyebut, "TP1"; break
        else:
            if h >= sl:
                hasil, alasan = -1.0, "SL"; break
            if l <= tp1:
                hadiah = harga_entry - tp1
                hasil, alasan = (hadiah - biaya) / penyebut, "TP1"; break

    if not terisi:
        return None
    if hasil is None:
        tutup = float(df[bar_keluar]["close"])
        gerak = tutup - harga_entry if arah == "LONG" else harga_entry - tutup
        hasil = (gerak - biaya) / penyebut
        alasan = "HOLD"
    return {
        "waktu_sinyal": df[i].get("time"),
        "waktu_entry": df[bar_entry].get("time"),
        "waktu_keluar": df[bar_keluar].get("time"),
        "arah": arah,
        "tipe": mode,
        "entry": round(harga_entry, 5),
        "sl": round(sl, 5),
        "tp1": round(tp1, 5),
        "rr": rr,
        "hasil_r": round(float(hasil), 3),
        "alasan": alasan,
        "bar": bar_keluar - bar_entry,
        "bar_keluar": bar_keluar,
    }


def ringkas(trades: list[dict]) -> dict:
    if not trades:
        return {"total": 0, "menang": 0, "kalah": 0, "win_rate": 0.0, "net_r": 0.0, "profit_factor": None, "avg_r": 0.0, "max_drawdown_r": 0.0, "hold_rata": 0.0}
    hasil = [t["hasil_r"] for t in trades]
    menang = [r for r in hasil if r > 0]
    kalah = [r for r in hasil if r <= 0]
    ekuitas = []
    s = 0.0
    for r in hasil:
        s += r; ekuitas.append(s)
    puncak = -10**9; tarikan = 0.0
    for nilai in ekuitas:
        puncak = max(puncak, nilai)
        tarikan = max(tarikan, puncak - nilai)
    return {
        "total": len(hasil),
        "menang": len(menang),
        "kalah": len(kalah),
        "win_rate": round(100 * len(menang) / len(hasil), 1),
        "net_r": round(sum(hasil), 2),
        "profit_factor": (round(sum(menang) / abs(sum(kalah)), 2) if sum(kalah) < 0 else None),
        "avg_r": round(sum(hasil) / len(hasil), 3),
        "max_drawdown_r": round(tarikan, 2),
        "hold_rata": round(sum(t["bar"] for t in trades) / len(trades), 1),
    }


def jalankan_backtest(
    symbol: str,
    frames: dict[str, list[dict]],
    *,
    timeframe: str = "M15",
    history: int = 250,
    max_hold: int = 50,
    spread: float = 0.0,
) -> tuple[list[dict], dict]:
    sinyal = frames.get(timeframe) or []
    if len(sinyal) == 0:
        raise ValueError(f"Frame {timeframe} kosong")
    for nama in ("H4", "H1", "M5"):
        if not frames.get(nama):
            raise ValueError(f"Frame {nama} kosong")

    trades: list[dict] = []
    terlihat: set[str] = set()
    blokir_sampai = 0
    i = max(history, 1)

    while i < len(sinyal) - 1:
        if i < blokir_sampai:
            i += 1
            continue
        waktu = int(sinyal[i]["time"])
        potongan = {
            nama: _potong(frames[nama], waktu, history)
            for nama in dict.fromkeys((timeframe, "H4", "H1", "M5"))
        }
        s = build_scenario(symbol, potongan, timeframe=timeframe, news_warning=None, spread=spread)
        dibuka = False
        info = signal_alert(s)
        if info is not None:
            kunci = f"{symbol}:A:{info['arah']}:{info['entry']:.5f}"
            if kunci not in terlihat:
                trade = simulasi_trade(sinyal, i, info, s["plan_a"], max_hold=max_hold, spread=spread)
                if trade is not None:
                    terlihat.add(kunci)
                    trade["symbol"] = symbol
                    trade["plan"] = "A"
                    trades.append(trade)
                    blokir_sampai = trade["bar_keluar"] + 1
                    dibuka = True
        i = blokir_sampai if dibuka else i + 1

    return trades, ringkas(trades)


def snapshot(frames: dict[str, list[dict]], *, symbol: str, timeframe: str = "M15", history: int = 250, spread: float = 0.0) -> dict:
    """Snapshot sinyal terakhir (kausal). frames berisi bar CLOSED."""
    potongan = {k: (v[-history:] if len(v) > history else v) for k, v in frames.items()}
    s = build_scenario(symbol, potongan, timeframe=timeframe, news_warning=None, spread=spread)
    info = signal_alert(s)
    return {"scenario": s, "signal": info, "time": (potongan.get(timeframe) or [{}])[-1].get("time")}
