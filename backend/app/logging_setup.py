from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_TOKEN_RE = re.compile(r"(bot\d+):[A-Za-z0-9_-]+")
_LOG_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_LOG_KV_SECRET_RE = re.compile(r"(?i)\b(api[_-]?key|token|password|secret)\b\s*[:=]\s*([^\s,;]+)")


def _redact(text: str) -> str:
    if not text:
        return text
    text = _LOG_TOKEN_RE.sub(r"\1:<REDACTED>", text)
    text = _LOG_BEARER_RE.sub(r"\1<REDACTED>", text)
    text = _LOG_KV_SECRET_RE.sub(lambda m: f"{m.group(1)}=<REDACTED>", text)
    return text


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            red = _redact(msg)
            if red != msg:
                record.msg = red
                record.args = ()
            # also scrub common extra fields
            for k in ("url", "request", "body"):
                v = getattr(record, k, None)
                if isinstance(v, str):
                    rv = _redact(v)
                    if rv != v:
                        setattr(record, k, rv)
        except Exception:
            pass
        return True


def setup_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_st_logging_configured", False):
        return
    root.setLevel(logging.INFO)

    # ensure no token-bearing request URLs leak from HTTP clients
    for noisy in ("httpx", "httpcore", "telegram", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    base = Path(__file__).resolve().parents[2] / "logs"
    base.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    redact = RedactFilter()

    fh = RotatingFileHandler(base / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    fh.addFilter(redact)

    eh = RotatingFileHandler(base / "error.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    eh.setLevel(logging.ERROR)
    eh.setFormatter(fmt)
    eh.addFilter(redact)

    # console too (uvicorn may attach handlers later; we still scrub ours)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    sh.addFilter(redact)

    root.addHandler(fh)
    root.addHandler(eh)
    root.addHandler(sh)

    # scrub existing handlers (e.g. uvicorn) so nothing bypasses redaction
    for lg_name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "httpx", "httpcore"):
        lg = logging.getLogger(lg_name)
        for h in list(lg.handlers):
            has = any(isinstance(f, RedactFilter) for f in getattr(h, "filters", []))
            if not has:
                h.addFilter(redact)

    root._st_logging_configured = True  # type: ignore[attr-defined]


def redact_text(text: str) -> str:
    return _redact(text)
