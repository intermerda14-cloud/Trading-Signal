from app.strategies import v1_engine


def _bar(t,o,h,l,c):
    return {'time':t,'open':o,'high':h,'low':l,'close':c,'tick_volume':1,'spread':0}


def _frames():
    price=2000.0
    m15=[_bar(1700000000+i*900, price+i*0.2, price+i*0.2+0.3, price+i*0.2-0.3, price+i*0.2+0.1) for i in range(320)]
    m5=[_bar(1700000000+i*300, price+i*0.066, price+i*0.066+0.1, price+i*0.066-0.1, price+i*0.066+0.03) for i in range(960)]
    h1=[_bar(1700000000+i*3600, price+i*0.8, price+i*0.8+0.8, price+i*0.8-0.8, price+i*0.8+0.3) for i in range(140)]
    h4=[_bar(1700000000+i*14400, price+i*3.2, price+i*3.2+2.0, price+i*3.2-2.0, price+i*3.2+1.2) for i in range(100)]
    return {'M15':m15,'M5':m5,'H1':h1,'H4':h4}


def test_plan_b_marked_not_executable():
    s = v1_engine.build_scenario('XAUUSD', _frames(), spread=0.0775)
    b = s.get('plan_b') or {}
    assert b.get('validated') is False
    assert b.get('executable') is False
    assert b.get('rencana') is True


def test_only_plan_a_can_emit_signal():
    # signal_alert reads plan_a only; plan_b presence must not create signal
    frames = _frames()
    s = v1_engine.build_scenario('XAUUSD', frames, spread=0.0775)
    # force a would-be trigger? no - just confirm signal_alert never inspects plan_b
    # monkey-style: make plan_a invalid but plan_b looks good
    s2 = dict(s)
    s2['plan_a'] = dict(s['plan_a'], rr=0.1, rr_net=0.1)
    s2['plan_b'] = dict(s.get('plan_b') or {}, rr=5.0, rr_net=4.9, spread_tier='OK')
    s2['trigger'] = 'Engulfing Bullish'
    s2['trend'] = 'Bullish'
    assert v1_engine.signal_alert(s2) is None
