from __future__ import annotations
from app.services import health_monitor


class _S:
    profile='exness_demo'
    class mt5:
        symbol='XAUUSDm'


def test_health_stale_data_alert(monkeypatch):
    alerts = []
    class FakeConn:
        def __init__(self, cfg): pass
        def ping(self): return True
        def fetch_bars(self, symbol, tf, n, include_forming=False):
            return [{'time': 1}]  # very old
    class FakeBot:
        enabled=True
        def send_message(self, text):
            alerts.append(text)
            return {'ok':True}

    monkeypatch.setattr(health_monitor, 'MT5Connector', FakeConn)
    monkeypatch.setattr(health_monitor, 'get_bot', lambda: FakeBot())
    monkeypatch.setattr(health_monitor, '_log_event', lambda *a, **k: None)
    health_monitor._last_state.update({'ok': None, 'reason': None, 'last_alert_ts': 0.0})

    r = health_monitor.maybe_alert_health(_S(), stale_seconds=60, min_interval_sec=0)
    assert r['ok'] is False
    assert 'data_stale' in str(r['reason'])
    assert r['alerted'] is True
    assert alerts


def test_health_mt5_disconnect(monkeypatch):
    class FakeConn:
        def __init__(self, cfg): pass
        def ping(self): return False
    monkeypatch.setattr(health_monitor, 'MT5Connector', FakeConn)
    r = health_monitor.check_health(_S())
    assert r['ok'] is False
    assert r['reason'] == 'mt5_disconnected'
