from app.strategies import v1_engine


def _bar(t,o,h,l,c):
    return {'time':t,'open':o,'high':h,'low':l,'close':c,'tick_volume':1,'spread':0}


def test_causal_trigger_uses_closed_m5_only():
    # Build frames where last (forming) M5 would be a big bullish engulfing,
    # but the last CLOSED M5 (index -2) is not. Engine must ignore forming bar.
    # Use simple synthetic bars; we just assert trigger is computed from m5[:-1] tail.
    m15 = []
    price = 2000.0
    for i in range(300):
        # gentle uptrend
        o = price + i*0.1
        c = o + 0.05
        m15.append(_bar(1700000000+i*900, o, c+0.2, o-0.2, c))
    # H4/H1 uptrend
    h1 = []
    h4 = []
    for i in range(300):
        o = price + i*0.4
        c = o + 0.2
        h1.append(_bar(1700000000+i*3600, o, c+0.5, o-0.5, c))
    for i in range(300):
        o = price + i*1.6
        c = o + 0.8
        h4.append(_bar(1700000000+i*14400, o, c+1.0, o-1.0, c))

    # M5: last closed is neutral, last forming is bullish engulfing
    m5 = []
    for i in range(400):
        o = price + i*0.03
        c = o + 0.01
        m5.append(_bar(1700000000+i*300, o, c+0.05, o-0.05, c))
    # make index -2 (last closed) neutral small doji
    t = m5[-2]['time']
    m5[-2] = _bar(t, 2100.0, 2100.1, 2099.9, 2100.02)
    # make index -1 (forming) bullish engulfing
    t = m5[-1]['time']
    m5[-1] = _bar(t, 2099.0, 2102.0, 2098.8, 2101.8)

    # caller contract: pass CLOSED bars only (connector drops forming). Last m5 bar is forming -> exclude it.
    s = v1_engine.build_scenario('XAUUSD', {'M15':m15,'M5':m5[:-1],'H1':h1,'H4':h4}, spread=0.0775)
    # trigger must NOT be bullish engulfing because forming bar was not passed
    assert s['trigger'] != 'Engulfing Bullish'
    # and trigger_time must be the last closed bar time
    assert str(s['trigger_waktu']) == str(m5[-2]['time'])


def test_rr_net_blocks_high_spread():
    # direct metric: spread larger than 20% of risk => TOLAK
    m = v1_engine._metrik_spread(entry=2000, sl=1999, tp=2002, spread=0.5)  # risk 1, spread 0.5=50%
    assert m['spread_tier'] == 'TOLAK'
    assert m['rr_net'] < 1.5
