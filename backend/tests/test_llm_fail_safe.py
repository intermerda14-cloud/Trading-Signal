from __future__ import annotations
import time
from fastapi.testclient import TestClient
from app.main import app
from app.services import llm_service, telegram_handler
from app.services.api_auth import load_or_create_api_key
from app.feature_flags import registry


class _S:
    profile='exness_demo'
    raw={}
    class app: mode='demo-exec'
    class mt5: symbol='XAUUSDm'


def test_llm_ask_timeout_returns_error(monkeypatch):
    llm_service._cb_reset_for_test()
    def slow(*a, **k):
        time.sleep(2)
        return {'ok':True,'text':'late'}
    monkeypatch.setattr(llm_service, '_ask_llm_once', slow)
    
    s=_S(); s.raw={'llm':{'enabled':True,'base_url':'http://127.0.0.1:1','api_key':'x','model':'m','timeout_sec':8}}
    monkeypatch.setattr(llm_service, 'LLM_HARD_TIMEOUT_S', 0.1)
    t0=time.time()
    out = llm_service.ask_llm('test', s, {})
    dt=time.time()-t0
    assert out['ok'] is False
    assert dt < 1.5


def test_command_handler_still_works_when_llm_dead(monkeypatch):
    monkeypatch.setattr(telegram_handler, 'is_authorized', lambda *a, **k: True)
    out = telegram_handler.handle_command('/status', [], _S(), user_id=1, chat_id=1)
    assert 'STATUS:' in out


def test_telegram_ask_safe_when_llm_down(monkeypatch):
    monkeypatch.setattr(telegram_handler, 'is_authorized', lambda *a, **k: True)
    monkeypatch.setattr('app.feature_flags.registry.get', lambda k: type('F',(),{'enabled': True})())
    monkeypatch.setattr(telegram_handler, '_ask_llm_safe', lambda q,s: 'LLM error: timeout')
    out = telegram_handler.handle_command('/ask', ['halo'], _S(), user_id=1, chat_id=1)
    assert 'LLM error' in out
