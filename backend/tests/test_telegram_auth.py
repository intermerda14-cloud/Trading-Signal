from app.services.telegram_handler import is_authorized


def test_control_only_admin_user(monkeypatch):
    cfg = {
        "admin_user_ids": [111],
        "group_chat_ids": [-100],
        "ask_user_ids": [222],
    }
    monkeypatch.setattr("app.services.telegram_handler._cfg", lambda: cfg)
    assert is_authorized(111, -100, command="/killswitch") is True
    assert is_authorized(222, -100, command="/killswitch") is False
    assert is_authorized(None, -100, command="/pause") is False  # group but not admin user
    assert is_authorized(999, -100, command="/resume") is False  # normal group member


def test_group_can_read_and_ask_not_control(monkeypatch):
    cfg = {"admin_user_ids": [111], "group_chat_ids": [-100], "ask_user_ids": []}
    monkeypatch.setattr("app.services.telegram_handler._cfg", lambda: cfg)
    # read commands from whitelisted group
    assert is_authorized(999, -100, command="/status") is True
    assert is_authorized(999, -100, command="/signal") is True
    assert is_authorized(999, -100, command="/news") is True
    # ask allowed in group
    assert is_authorized(999, -100, command="/ask") is True
    # control rejected for normal member
    assert is_authorized(999, -100, command="/killswitch") is False
    assert is_authorized(999, -100, command="/pause") is False


def test_unknown_or_non_whitelisted_rejected(monkeypatch):
    cfg = {"admin_user_ids": [111], "group_chat_ids": [-100], "ask_user_ids": []}
    monkeypatch.setattr("app.services.telegram_handler._cfg", lambda: cfg)
    assert is_authorized(999, -999, command="/status") is False
    assert is_authorized(999, -100, command="/rmrf") is False
    assert is_authorized(None, None, command="/status") is False
