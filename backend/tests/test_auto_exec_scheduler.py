from __future__ import annotations
from datetime import datetime, timezone
from app.services import scheduler
from app.services import execution_service

class S:
    class mt5:
        symbol = "XAUUSDm"
    class app:
        mode = "demo-exec"
    profile = "exness_demo"
    raw = {}

settings = S()


def test_auto_exec_records_decision_on_new_closed_bar(monkeypatch):
    # fake bar source: one closed bar
    monkeypatch.setattr(scheduler, "_new_closed_bar_keys", lambda s: ["M15:1000", "M15:1000"])  # second should dedupe
    # avoid real execution
    calls = []
    def fake_eval(**kw):
        calls.append(kw)
        return {"ok": True, "executed": False, "reason": "no valid signal", "status": "rejected_no_signal"}
    monkeypatch.setattr(execution_service, "evaluate_and_maybe_execute", fake_eval)
    monkeypatch.setattr(scheduler, "_alert_seen", lambda k: False)
    seen = set()
    def mark(k,v="1"): seen.add(k)
    def seen_fn(k): return k in seen
    monkeypatch.setattr(scheduler, "_alert_mark", mark)
    monkeypatch.setattr(scheduler, "_alert_seen", seen_fn)

    # feature flag on
    import types, sys
    fake_registry = types.SimpleNamespace(get=lambda k: types.SimpleNamespace(enabled=True))
    monkeypatch.setitem(sys.modules, "app.feature_flags", types.SimpleNamespace(registry=fake_registry))

    r1 = scheduler.auto_exec_tick(settings, "M15:1000")
    r2 = scheduler.auto_exec_tick(settings, "M15:1000")
    assert len(calls) == 1
    assert r2.get("skipped") == "deduped"
