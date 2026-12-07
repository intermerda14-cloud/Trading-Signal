from __future__ import annotations

from types import SimpleNamespace

from app.config import MT5Config
from app.services.mt5_connector import MT5Connector


class FakeMT5:
    # constants
    ORDER_TYPE_BUY_LIMIT = 2
    ORDER_TYPE_SELL_LIMIT = 3
    ORDER_TYPE_BUY_STOP = 4
    ORDER_TYPE_SELL_STOP = 5
    TRADE_ACTION_PENDING = 5
    ORDER_TIME_GTC = 0
    ORDER_FILLING_RETURN = 2
    TRADE_RETCODE_DONE = 10009
    TRADE_RETCODE_PLACED = 10008
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 2

    def __init__(self, *, trade_mode=0, login=111, server="Demo-Server"):
        self.trade_mode = trade_mode
        self.login = login
        self.server = server
        self.order_send_calls = []
        self.order_check_calls = []
        self.orders = []
        self.positions = []
        self.initialized = False

    def initialize(self, path=None):
        self.initialized = True
        return True

    def shutdown(self):
        self.initialized = False

    def last_error(self):
        return (1, "Success")

    def symbol_select(self, symbol, enable):
        return True

    def symbol_info(self, symbol):
        return SimpleNamespace(name=symbol)

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=2000.0, ask=2000.2)

    def account_info(self):
        return SimpleNamespace(trade_mode=self.trade_mode, login=self.login, server=self.server, balance=1000.0, equity=1000.0)

    def order_check(self, request):
        self.order_check_calls.append(dict(request))
        return SimpleNamespace(retcode=10009, comment="check ok", order=0, deal=0, volume=request.get("volume"), price=request.get("price"), request_id=7)

    def order_send(self, request):
        self.order_send_calls.append(dict(request))
        # simulate side effect: would create order
        self.orders.append({"ticket": 999, **request})
        return SimpleNamespace(retcode=10009, comment="sent", order=999, deal=0, volume=request.get("volume"), price=request.get("price"), request_id=8)

    def positions_get(self, symbol=None):
        return list(self.positions)

    def orders_get(self, symbol=None):
        return list(self.orders)


def _cfg(**kw):
    base = dict(server="Demo-Server", login=111, password="x", mode="trading", terminal_path="", symbol="XAUUSDm", allow_live=False)
    base.update(kw)
    return MT5Config(**base)


def _connector(fake):
    c = MT5Connector(_cfg())
    c.connect = lambda: fake
    c._shutdown = lambda mt5: None
    return c


def test_dry_run_uses_order_check_not_send_and_keeps_state():
    fake = FakeMT5(trade_mode=0, login=111, server="Demo-Server")
    c = _connector(fake)
    before_orders = list(fake.orders)
    before_pos = list(fake.positions)

    res = c.place_limit_order(symbol="XAUUSDm", direction="BUY_LIMIT", lot=0.01, entry=2000.0, sl=1990.0, tp=2020.0, dry_run=True)

    assert res["dry_run"] is True
    assert res["checked_only"] is True
    assert res["ok"] is True
    assert res["retcode"] == 10009
    assert len(fake.order_check_calls) == 1
    assert len(fake.order_send_calls) == 0
    assert fake.orders == before_orders
    assert fake.positions == before_pos


def test_real_send_uses_order_send():
    fake = FakeMT5(trade_mode=0, login=111, server="Demo-Server")
    c = _connector(fake)

    res = c.place_limit_order(symbol="XAUUSDm", direction="BUY_LIMIT", lot=0.01, entry=2000.0, sl=1990.0, tp=2020.0, dry_run=False)

    assert res["dry_run"] is False
    assert res["ok"] is True
    assert len(fake.order_check_calls) == 0
    assert len(fake.order_send_calls) == 1
    assert len(fake.orders) == 1


def test_guard_blocks_real_account():
    fake = FakeMT5(trade_mode=2, login=111, server="Live-Server")  # REAL
    c = _connector(fake)
    res = c.place_limit_order(symbol="XAUUSDm", direction="BUY_LIMIT", lot=0.01, entry=2000.0, sl=1990.0, tp=2020.0, dry_run=False)
    assert res["ok"] is False
    assert "demo" in res["error"].lower() or "real" in res["error"].lower() or "trade_mode" in res["error"].lower()
    assert len(fake.order_send_calls) == 0
    assert len(fake.order_check_calls) == 0


def test_guard_blocks_login_mismatch():
    fake = FakeMT5(trade_mode=0, login=222, server="Demo-Server")
    c = _connector(fake)
    res = c.place_limit_order(symbol="XAUUSDm", direction="BUY_LIMIT", lot=0.01, entry=2000.0, sl=1990.0, tp=2020.0, dry_run=True)
    assert res["ok"] is False
    assert "login" in res["error"].lower()
    assert len(fake.order_send_calls) == 0
    assert len(fake.order_check_calls) == 0


def test_guard_blocks_server_mismatch():
    fake = FakeMT5(trade_mode=0, login=111, server="Other-Server")
    c = _connector(fake)
    res = c.place_limit_order(symbol="XAUUSDm", direction="BUY_LIMIT", lot=0.01, entry=2000.0, sl=1990.0, tp=2020.0, dry_run=True)
    assert res["ok"] is False
    assert "server" in res["error"].lower()
    assert len(fake.order_send_calls) == 0


def test_guard_blocks_allow_live_true():
    fake = FakeMT5(trade_mode=0, login=111, server="Demo-Server")
    c = MT5Connector(_cfg(allow_live=True))
    c.connect = lambda: fake
    c._shutdown = lambda mt5: None
    res = c.place_limit_order(symbol="XAUUSDm", direction="BUY_LIMIT", lot=0.01, entry=2000.0, sl=1990.0, tp=2020.0, dry_run=True)
    assert res["ok"] is False
    assert "allow_live" in res["error"].lower()
    assert len(fake.order_send_calls) == 0
    assert len(fake.order_check_calls) == 0
