from __future__ import annotations
from app.services import kill_switch
from app.services.kill_switch import KillSwitchState


def test_activate_cancels_only_app_magic(monkeypatch):
    calls = {}

    class FakeConn:
        def __init__(self, cfg): self.cfg = cfg
        def cancel_pending_orders(self, *, symbol=None, magic=None):
            calls['symbol'] = symbol
            calls['magic'] = magic
            return {'ok': True, 'removed': [1], 'errors': [], 'count': 1}

    class FakeSettings:
        profile = 'exness_demo'
        class mt5:
            symbol = 'XAUUSDm'
            server = 'Exness-MT5Trial17'

    monkeypatch.setattr(kill_switch, '_state', KillSwitchState())
    monkeypatch.setattr(kill_switch, '_persist', lambda: None)
    monkeypatch.setattr('app.config.load_settings', lambda: FakeSettings())
    monkeypatch.setattr('app.services.mt5_connector.MT5Connector', FakeConn)

    st = kill_switch.activate('test', by='test')
    assert st.active is True
    assert calls['symbol'] == 'XAUUSDm'
    assert calls['magic'] == 260406
