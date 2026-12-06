from app.services.risk_manager import calc_lot, assess_signal
from app.config import Settings


def test_calc_lot_basic():
    # balance 3000, risk 0.2% => $6 risk. stop dist 1.0 on XAUUSD (1 lot=100oz) => 1 lot=$100 risk => 0.06 lot
    lot, eff = calc_lot(balance=3000, risk_pct=0.20, entry=2000.0, sl=1999.0, contract_size=100.0, lot_step=0.01, min_lot=0.01)
    assert lot == 0.06
    assert 0.19 < eff <= 0.2


def test_min_lot_rejects_when_too_risky():
    # small balance, wide stop => raw lot below min lot => 0
    lot, eff = calc_lot(balance=100, risk_pct=0.20, entry=2000.0, sl=1990.0)
    assert lot == 0.0


def test_assess_blocks_when_open_positions_maxed():
    s = Settings()
    s.risk.max_open_positions = 1
    d = assess_signal({"entry":2000,"sl":1999}, s, balance=3000, open_positions=1)
    assert not d.allowed
