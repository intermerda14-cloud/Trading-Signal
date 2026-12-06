"""Zona likuiditas otomatis dari bar harga (baca-saja, bukan sinyal).

Definisi: level swing high/low yang disentuh >=2 kali (equal highs/lows) adalah
kandidat likuiditas, karena di situ biasanya berkumpul stop loss / pending order.
Zona di atas harga = likuiditas atas (stop seller/buy stop), di bawah = likuiditas bawah.

Bukan aturan v1 dan tidak mengubah sinyal/risiko. Hanya overlay chart.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _atr(bars: list[dict[str, Any]], period: int = 14) -> float:
    trs: list[float] = []
    prev_close: float | None = None
    for b in bars:
        h, l = float(b["high"]), float(b["low"])
        if prev_close is None:
            trs.append(h - l)
        else:
            trs.append(max(h - l, abs(h - prev_close), abs(l - prev_close)))
        prev_close = float(b["close"])
    tail = trs[-period:]
    return sum(tail) / len(tail) if tail else 0.0


def _swings(bars: list[dict[str, Any]], k: int = 2) -> tuple[list[tuple[float, int]], list[tuple[float, int]]]:
    highs: list[tuple[float, int]] = []
    lows: list[tuple[float, int]] = []
    for i in range(k, len(bars) - k):
        window = bars[i - k : i + k + 1]
        h = float(bars[i]["high"])
        l = float(bars[i]["low"])
        if h >= max(float(b["high"]) for b in window):
            highs.append((h, int(bars[i]["time"])))
        if l <= min(float(b["low"]) for b in window):
            lows.append((l, int(bars[i]["time"])))
    return highs, lows


def _cluster(points: list[tuple[float, int]], tol: float) -> list[list[tuple[float, int]]]:
    pts = sorted(points, key=lambda p: p[0])
    clusters: list[list[tuple[float, int]]] = []
    cur: list[tuple[float, int]] = []
    for p in pts:
        if not cur or p[0] - cur[0][0] <= tol:
            cur.append(p)
        else:
            clusters.append(cur)
            cur = [p]
    if cur:
        clusters.append(cur)
    return clusters


def liquidity_zones(
    bars: list[dict[str, Any]],
    price: float | None = None,
    atr_mult: float = 0.35,
    min_touches: int = 2,
    max_zones: int = 6,
) -> dict[str, Any]:
    if len(bars) < 30:
        return {"price": price, "atr": None, "zones": [], "note": "bar terlalu sedikit"}

    last_close = float(bars[-1]["close"])
    price = float(price) if price is not None else last_close
    atr = _atr(bars)
    tol = max(atr * atr_mult, last_close * 0.0005, 0.01)

    highs, lows = _swings(bars)
    zones: list[dict[str, Any]] = []

    for side, points in (("above", highs), ("below", lows)):
        for cl in _cluster(points, tol):
            if len(cl) < min_touches:
                continue
            lo = min(p[0] for p in cl)
            hi = max(p[0] for p in cl)
            if hi - lo < tol:
                mid = (lo + hi) / 2
                lo, hi = mid - tol / 2, mid + tol / 2
            if side == "above" and lo <= price:
                continue
            if side == "below" and hi >= price:
                continue
            last_touch = max(p[1] for p in cl)
            zones.append(
                {
                    "side": side,
                    "low": round(lo, 2),
                    "high": round(hi, 2),
                    "touches": len(cl),
                    "last_touch_utc": datetime.fromtimestamp(last_touch, tz=timezone.utc).isoformat(),
                    "distance": round(lo - price if side == "above" else price - hi, 2),
                }
            )

    zones.sort(key=lambda z: z["distance"])
    above = [z for z in zones if z["side"] == "above"][: max(1, max_zones // 2)]
    below = [z for z in zones if z["side"] == "below"][: max(1, max_zones // 2)]
    return {"price": round(price, 2), "atr": round(atr, 2), "zones": above + below}
