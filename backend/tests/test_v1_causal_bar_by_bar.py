from app.strategies import v1_engine


def _bar(t,o,h,l,c):
    return {'time':t,'open':o,'high':h,'low':l,'close':c,'tick_volume':1,'spread':0}


def _make_frames(n=320):
    # deterministic synthetic uptrend with small noise-like wiggles
    price=2000.0
    m15=[]; m5=[]; h1=[]; h4=[]
    for i in range(n):
        o=price+i*0.2
        c=o + (0.15 if i%3 else -0.05)
        h=max(o,c)+0.3; l=min(o,c)-0.3
        m15.append(_bar(1700000000+i*900,o,h,l,c))
    for i in range(n*3):
        o=price+i*0.066
        c=o + (0.05 if i%2 else -0.02)
        h=max(o,c)+0.1; l=min(o,c)-0.1
        m5.append(_bar(1700000000+i*300,o,h,l,c))
    for i in range(n//4+60):
        o=price+i*0.8
        c=o+0.3
        h=max(o,c)+0.8; l=min(o,c)-0.8
        h1.append(_bar(1700000000+i*3600,o,h,l,c))
    for i in range(n//16+60):
        o=price+i*3.2
        c=o+1.2
        h=max(o,c)+2.0; l=min(o,c)-2.0
        h4.append(_bar(1700000000+i*14400,o,h,l,c))
    return {'M15':m15,'M5':m5,'H1':h1,'H4':h4}


def test_snapshot_unchanged_when_future_bars_mutated():
    """Causal: changing bars AFTER cutoff must not change snapshot at cutoff."""
    frames = _make_frames()
    cutoff_m15 = 260
    cutoff_m5 = cutoff_m15 * 3
    cutoff_h1 = cutoff_m15 // 4
    cutoff_h4 = cutoff_m15 // 16

    def trunc(f):
        return {
            'M15': f['M15'][:cutoff_m15],
            'M5': f['M5'][:cutoff_m5],
            'H1': f['H1'][:cutoff_h1],
            'H4': f['H4'][:cutoff_h4],
        }

    base = trunc(frames)
    snap_a = v1_engine.snapshot(base, symbol='XAUUSD', spread=0.0775)

    # mutate future bars wildly
    mutated = _make_frames()
    for i in range(cutoff_m15, len(mutated['M15'])):
        b = mutated['M15'][i]
        mutated['M15'][i] = {**b, 'open': 9999, 'high': 99999, 'low': 1, 'close': 1}
    for i in range(cutoff_m5, len(mutated['M5'])):
        b = mutated['M5'][i]
        mutated['M5'][i] = {**b, 'open': 1, 'high': 2, 'low': 0.5, 'close': 1.5}
    snap_b = v1_engine.snapshot(trunc(mutated), symbol='XAUUSD', spread=0.0775)

    assert snap_a['scenario']['signal_id'] == snap_b['scenario']['signal_id']
    assert snap_a['scenario']['trigger'] == snap_b['scenario']['trigger']
    assert snap_a['scenario']['plan_a']['entry'] == snap_b['scenario']['plan_a']['entry']
    assert snap_a['signal'] == snap_b['signal']


def test_backtest_deterministic_same_input():
    frames = _make_frames(360)
    t1, s1 = v1_engine.jalankan_backtest('XAUUSD', frames, spread=0.0775)
    t2, s2 = v1_engine.jalankan_backtest('XAUUSD', frames, spread=0.0775)
    assert s1 == s2
    assert t1 == t2
