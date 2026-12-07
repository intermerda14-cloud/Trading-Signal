from __future__ import annotations

from types import SimpleNamespace
import random

from app.config import MT5Config
from app.services.mt5_connector import MT5Connector
from app.strategies import v1_engine


TF_SEC = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}


def _rate(t, o, h, l, c):
    # mimic MT5 row (mapping access)
    return {"time": t, "open": o, "high": h, "low": l, "close": c, "tick_volume": 1, "spread": 7}


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    TIMEFRAME_M1 = 1
    TIMEFRAME_M5 = 5
    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_H4 = 16388
    TIMEFRAME_D1 = 16408

    def __init__(self, rates_by_tf, server_now):
        self.rates_by_tf = rates_by_tf
        self.server_now = server_now

    def initialize(self, path=None):
        return True

    def shutdown(self):
        return None

    def last_error(self):
        return (1, "Success")

    def symbol_select(self, symbol, enable):
        return True

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(time=self.server_now, bid=1, ask=2)

    def copy_rates_from_pos(self, symbol, tf, start, n):
        return self.rates_by_tf[tf]


def _connector(rates_by_name, server_now):
    cfg = MT5Config(server="Demo-Server", login=1, password="x", symbol="XAUUSDm")
    c = MT5Connector(cfg)
    name_to_const = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 16385, "H4": 16388, "D1": 16408}
    rates_by_tf = {name_to_const[k]: v for k, v in rates_by_name.items()}
    fake = FakeMT5(rates_by_tf, server_now)
    c.connect = lambda: fake
    c._shutdown = lambda mt5: None
    return c


def test_fetch_bars_drops_forming_bar_for_all_tfs():
    # last bar is forming (time+tf > server_now), previous is closed
    for tf, sec in TF_SEC.items():
        closed_t = 1_700_000_000
        forming_t = closed_t + sec
        server_now = forming_t + 10  # inside forming bar
        rates = [_rate(closed_t - sec, 1, 2, 0.5, 1.5), _rate(closed_t, 2, 3, 1.5, 2.5), _rate(forming_t, 3, 4, 2.5, 3.5)]
        c = _connector({tf: rates}, server_now)
        out = c.fetch_bars(tf, 10)
        assert [b["time"] for b in out] == [closed_t - sec, closed_t], tf
        # include_forming=True keeps it
        out2 = c.fetch_bars(tf, 10, include_forming=True)
        assert [b["time"] for b in out2] == [closed_t - sec, closed_t, forming_t], tf


def test_fetch_bars_keeps_last_when_closed():
    tf = "M15"; sec = 900
    t = 1_700_000_000
    server_now = t + sec  # exactly closed boundary (end == now) -> not forming
    rates = [_rate(t - sec, 1, 2, 0.5, 1.5), _rate(t, 2, 3, 1.5, 2.5)]
    c = _connector({tf: rates}, server_now)
    out = c.fetch_bars(tf, 10)
    assert [b["time"] for b in out] == [t - sec, t]


def _make_frames(n=360, seed=1):
    rnd = random.Random(seed)
    price = 2000.0
    m15=[]; m5=[]; h1=[]; h4=[]
    for i in range(n):
        o = price + i*0.2 + rnd.uniform(-0.1, 0.1)
        c = o + (0.15 if i%3 else -0.05)
        h = max(o,c)+0.3; l = min(o,c)-0.3
        m15.append({"time":1700000000+i*900,"open":o,"high":h,"low":l,"close":c})
    for i in range(n*3):
        o = price + i*0.066 + rnd.uniform(-0.05,0.05)
        c = o + (0.05 if i%2 else -0.02)
        h=max(o,c)+0.1; l=min(o,c)-0.1
        m5.append({"time":1700000000+i*300,"open":o,"high":h,"low":l,"close":c})
    for i in range(n//4+60):
        o=price+i*0.8; c=o+0.3; h=max(o,c)+0.8; l=min(o,c)-0.8
        h1.append({"time":1700000000+i*3600,"open":o,"high":h,"low":l,"close":c})
    for i in range(n//16+60):
        o=price+i*3.2; c=o+1.2; h=max(o,c)+2.0; l=min(o,c)-2.0
        h4.append({"time":1700000000+i*14400,"open":o,"high":h,"low":l,"close":c})
    return {"M15":m15,"M5":m5,"H1":h1,"H4":h4}


def _sig(snap):
    sc = snap.get("scenario") or {}
    a = sc.get("plan_a") or {}
    return (sc.get("signal_status"), sc.get("trigger"), sc.get("trigger_waktu"), a.get("entry"), a.get("sl"), a.get("tp1"), a.get("rr_net"))


def test_replay_bar_by_bar_30_windows_no_diff_vs_closed_reference():
    # 30 random windows: compare snapshot on (closed frames + appended forming bar) after connector drop
    # vs snapshot on closed-only frames. Must be identical.
    diffs = []
    for w in range(30):
        frames = _make_frames(360, seed=100+w)
        # choose a cutoff (enough history)
        cut = 260 + w  # varies
        closed = {
            "M15": frames["M15"][:cut],
            "M5": frames["M5"][:cut*3],
            "H1": frames["H1"][:max(60, cut//4)],
            "H4": frames["H4"][:max(60, cut//16)],
        }
        # build "live" frames that include one forming bar per TF
        forming = {}
        server_now_by_tf = {}
        for tf, sec in TF_SEC.items():
            if tf not in closed:
                continue
            base = list(closed[tf])
            last_t = base[-1]["time"]
            forming_t = last_t + sec
            # forming bar has wild values; must be ignored
            forming_bar = {"time": forming_t, "open": 9999.0, "high": 99999.0, "low": 1.0, "close": 5555.0}
            forming[tf] = base + [forming_bar]
            server_now_by_tf[tf] = forming_t + 5
        # apply same drop logic as connector
        dropped = {}
        for tf, bars in forming.items():
            dropped[tf] = MT5Connector._drop_forming_bars(bars, TF_SEC[tf], server_now_by_tf[tf])
        ref = v1_engine.snapshot(closed, symbol="XAUUSD", spread=0.0775)
        got = v1_engine.snapshot(dropped, symbol="XAUUSD", spread=0.0775)
        if _sig(ref) != _sig(got):
            diffs.append((w, _sig(ref), _sig(got)))
    assert diffs == []
