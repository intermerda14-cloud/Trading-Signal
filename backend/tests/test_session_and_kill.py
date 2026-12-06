from datetime import datetime, timezone
from app.services.session_filter import in_low_liquidity_window, spread_tier_blocked
from app.services.kill_switch import activate, deactivate, get_state


def test_rollover_blocked():
    blocked, reason = in_low_liquidity_window(datetime(2026, 1, 6, 22, 0, tzinfo=timezone.utc))  # Tue 22:00
    assert blocked
    assert "rollover" in reason.lower()


def test_normal_session_ok():
    blocked, _ = in_low_liquidity_window(datetime(2026, 1, 6, 10, 0, tzinfo=timezone.utc))
    assert not blocked


def test_spread_tier_blocked():
    assert spread_tier_blocked("TOLAK")
    assert not spread_tier_blocked("OK")


def test_kill_switch_toggle():
    deactivate("test")
    assert not get_state().active
    activate("manual", "test")
    assert get_state().active
    deactivate("test")
    assert not get_state().active
