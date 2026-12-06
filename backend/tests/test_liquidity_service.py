from app.services.liquidity_service import liquidity_zones


def _bars(n: int = 60) -> list[dict]:
    bars = []
    for i in range(n):
        bars.append({"time": 1_700_000_000 + i * 900, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0})
    # equal highs above price, equal lows below price (2 touches each)
    for i in (20, 40):
        if i < n:
            bars[i]["high"] = 110.0
    for i in (25, 45):
        if i < n:
            bars[i]["low"] = 90.0
    return bars


def test_detects_equal_highs_and_lows():
    out = liquidity_zones(_bars())
    sides = {z["side"] for z in out["zones"]}
    assert sides == {"above", "below"}
    assert all(z["touches"] >= 2 for z in out["zones"])
    above = next(z for z in out["zones"] if z["side"] == "above")
    below = next(z for z in out["zones"] if z["side"] == "below")
    assert above["low"] > out["price"]
    assert below["high"] < out["price"]
    assert above["distance"] > 0 and below["distance"] > 0


def test_too_few_bars_returns_empty():
    out = liquidity_zones(_bars(10))
    assert out["zones"] == []
    assert out["atr"] is None
