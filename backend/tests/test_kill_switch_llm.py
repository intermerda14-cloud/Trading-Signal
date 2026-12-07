from __future__ import annotations
import time
from app.services import kill_switch
from app.services import llm_service

class Conn:
    def __init__(self, store):
        self.store = store
        self._sql = ""
    def execute(self, sql, params=()):
        if "INSERT INTO app_state" in sql:
            # params: (value, updated_at_utc); key is literal in SQL
            for k in ("kill_switch_reason","kill_switch_by","kill_switch"):
                if f"'{k}'" in sql:
                    self.store[k] = params[0]
                    break
        self._sql = sql
        return self
    def fetchone(self):
        for k in ("kill_switch_reason","kill_switch_by","kill_switch"):
            if f"'{k}'" in self._sql:
                if k in self.store:
                    return {"value": self.store[k]}
                return None
        return None
    def commit(self): pass
    def close(self): pass


def test_kill_switch_persist_restore(monkeypatch):
    store = {}
    monkeypatch.setattr("app.services.kill_switch.get_conn", lambda: Conn(store))
    monkeypatch.setattr("app.config.load_settings", lambda: (_ for _ in ()).throw(RuntimeError("no mt5 in test")))
    kill_switch.deactivate("test")
    kill_switch.activate("manual test", "dashboard")
    st = kill_switch.get_state()
    assert st.active is True
    assert st.reason == "manual test"
    assert store.get("kill_switch") == "1"
    # simulate restart
    kill_switch._state.active = False
    kill_switch._state.reason = ""
    kill_switch._state.triggered_by = ""
    kill_switch.restore_from_db()
    st2 = kill_switch.get_state()
    assert st2.active is True
    assert st2.reason == "manual test"


def test_llm_timeout_and_circuit_breaker(monkeypatch):
    llm_service._cb_reset_for_test()
    llm_service.LLM_HARD_TIMEOUT_S = 0.05

    class S:
        raw = {"llm": {"enabled": True}}
    settings = S()

    import types, sys
    fake_registry = types.SimpleNamespace(get=lambda k: types.SimpleNamespace(enabled=True))
    monkeypatch.setitem(sys.modules, "app.feature_flags", types.SimpleNamespace(registry=fake_registry))

    def slow(*a, **k):
        time.sleep(0.2)
        return {"ok": True}
    monkeypatch.setattr(llm_service, "_ask_llm_once", slow)

    r = llm_service.ask_llm("hi", settings, {}, purpose="chat")
    assert r["ok"] is False
    assert "timeout" in r.get("reason", "")

    llm_service.ask_llm("hi", settings, {}, purpose="chat")
    llm_service.ask_llm("hi", settings, {}, purpose="chat")
    r = llm_service.ask_llm("hi", settings, {}, purpose="chat")
    assert r["ok"] is False
    assert "circuit_open" in r.get("reason", "")

    llm_service.LLM_HARD_TIMEOUT_S = 8.5
    llm_service._cb_reset_for_test()
