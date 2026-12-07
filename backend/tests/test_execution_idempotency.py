from __future__ import annotations
from app.services import execution_service


class _S:
    profile='exness_demo'
    raw={}
    class app: mode='demo-exec'
    class mt5: symbol='XAUUSDm'


def test_pending_order_duplicate_tolerance(monkeypatch):
    # make deps deterministic
    monkeypatch.setattr(execution_service, '_balance_from_mt5', lambda s: 1000.0)
    monkeypatch.setattr(execution_service, 'v1_snapshot', lambda s: {
        'scenario': {'signal_status':'SIGNAL_READY','trigger_waktu':'2026-01-01T00:00:00Z','plan_a':{'entry':100.0,'sl':99.0,'tp1':102.0,'rr_net':2.0,'spread_tier':'OK'}},
        'signal': {'arah':'BUY','entry':100.0,'sl':99.0,'tp1':102.0,'direction':'BUY'}
    })
    monkeypatch.setattr(execution_service, 'daily_loss_pct', lambda b: 0.0)
    monkeypatch.setattr(execution_service, 'weekly_loss_pct', lambda b: 0.0)
    monkeypatch.setattr(execution_service, 'open_positions_count', lambda: 0)
    monkeypatch.setattr(execution_service, 'in_low_liquidity_window', lambda: (False,''))
    monkeypatch.setattr(execution_service, 'spread_tier_blocked', lambda t: False)
    monkeypatch.setattr(execution_service, 'active_xauusd_news_warning', lambda: None, raising=False)
    class D: allowed=True; reason='ok'; lot=0.01; effective_risk_pct=0.2; details={}
    monkeypatch.setattr(execution_service, 'assess_signal', lambda *a, **k: D())
    class K: active=False
    monkeypatch.setattr(execution_service, 'ks_get', lambda: K())
    monkeypatch.setattr(execution_service, 'record_signal', lambda **k: None)
    class FakeConn:
        def __init__(self,cfg): pass
        def symbol_info_safe(self,s): return {'trade_contract_size':100,'volume_step':0.01,'volume_min':0.01,'trade_tick_value':1}
        def orders_safe(self,s): return [{'price_open':100.02,'sl':99.01,'tp':102.03,'magic':260406,'comment':'st:e2e'}]
        def order_send_limit(self, **k): raise AssertionError('should not send duplicate')
        def order_check_limit(self, **k): raise AssertionError('should not check-send duplicate')
    monkeypatch.setattr(execution_service, 'MT5Connector', FakeConn)

    r = execution_service.evaluate_and_maybe_execute(settings=_S(), source='test', dry_run=False, confirm=True, magic=260406, auto=False)
    assert r['executed'] is False
    assert r['reason'] == 'duplicate pending order terdeteksi'
