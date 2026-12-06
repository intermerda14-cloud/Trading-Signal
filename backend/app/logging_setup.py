import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

REDACT_KEYS = {"password", "token", "api_key", "secret", "login"}


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = str(record.getMessage())
        # crude but safe: never print obvious secret-looking assignments
        lower = msg.lower()
        for k in ("password", "api_key", "token=", "secret"):
            if k in lower and any(x in msg for x in ("=", ":")):
                # do not block, but mask whole message when it looks like credential dump
                record.msg = "[REDACTED: possible secret in log message]"
                record.args = ()
                break
        return True


def setup_logging(log_dir: str = "logs", level: str = "INFO") -> None:
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    fmt = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    sh.addFilter(RedactFilter())
    root.addHandler(sh)
    fh = RotatingFileHandler(
        os.path.join(log_dir, "app.log"), maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    fh.addFilter(RedactFilter())
    root.addHandler(fh)
