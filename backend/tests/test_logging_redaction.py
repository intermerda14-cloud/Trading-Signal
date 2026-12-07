import logging
from app.logging_setup import redact_text, RedactFilter


def test_redact_bot_token():
    s = "GET https://api.telegram.org/bot123456789:AAABBBcccDDD_eee/sendMessage ok"
    out = redact_text(s)
    assert "AAABBBcccDDD_eee" not in out
    assert "bot123456789:<REDACTED>" in out


def test_redact_bearer_and_kv():
    s = "Authorization: Bearer sk-SECRET123 api_key=abc123 password=hunter2"
    out = redact_text(s)
    assert "sk-SECRET123" not in out
    assert "abc123" not in out
    assert "hunter2" not in out
    assert "<REDACTED>" in out


def test_filter_scrubs_record():
    f = RedactFilter()
    r = logging.LogRecord("t", logging.INFO, __file__, 1, "token bot1:SECRET_XYZZY sent", args=(), exc_info=None)
    f.filter(r)
    assert "SECRET_XYZZY" not in r.getMessage()
    assert "<REDACTED>" in r.getMessage()


def test_existing_logs_have_no_bot_tokens():
    # scan current backend logs (scrubbed); ensures no leaked bot token remains
    import re, pathlib
    pat = re.compile(r"bot\d+:[A-Za-z0-9_-]+")
    root = pathlib.Path(__file__).resolve().parents[2] / 'backend' / 'logs'
    offenders = []
    if root.exists():
        for p in root.glob('*.log*'):
            t = p.read_text(encoding='utf-8', errors='ignore')
            if pat.search(t):
                offenders.append(p.name)
    assert offenders == []
