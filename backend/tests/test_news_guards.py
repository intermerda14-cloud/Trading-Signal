from __future__ import annotations
from fastapi.testclient import TestClient
from app.main import app
from app.services.api_auth import load_or_create_api_key
from app.feature_flags import registry


def _h():
    return {"X-API-Key": load_or_create_api_key()}


def test_execute_plan_requires_confirm(monkeypatch):
    with TestClient(app) as c:
        r = c.post('/api/v1/news/execute_plan', headers=_h())
        assert r.status_code == 400
        assert 'confirm' in r.text.lower()


def test_execute_plan_blocked_when_flag_off(monkeypatch):
    # ensure OFF
    try: registry.set('pre_news_trade', False)
    except Exception: pass
    try: registry.set('safe_pre_news', False)
    except Exception: pass
    try: registry.set('after_news_trade', False)
    except Exception: pass
    from app.services import news_service
    monkeypatch.setattr(news_service, 'pre_news_decision', lambda: {'decision':'PRE_NEWS_PLAN_READY','event':{},'planned_direction':'BUY','lane':{'lane':'PRE_NEWS'}})
    monkeypatch.setattr(news_service, 'news_lane_state', lambda: {'lane':'PRE_NEWS','daily_blocked':True})
    with TestClient(app) as c:
        r = c.post('/api/v1/news/execute_plan?confirm=true&dry_run=true', headers=_h())
        assert r.status_code == 200
        b=r.json()
        assert b['executed'] is False
        assert 'flag' in (b.get('reason') or '').lower() or b.get('decision')


def test_xauusd_relevance_filter():
    from app.services.news_service import _xauusd_tag
    assert _xauusd_tag('US CPI m/m', 'USD', 'high') in ('CPI','USD-High','High')
    assert _xauusd_tag('ECB Rate Decision', 'EUR', 'high') is None
