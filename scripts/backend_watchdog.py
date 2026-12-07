"""Keep the backend accepting connections.

Python 3.14 (Windows proactor) can kill uvicorn's accept loop after a client
aborts a connection; the process stays alive but refuses new connections.
This watchdog restarts uvicorn when /api/v1/health stops answering.

Single-instance guard:
- lock file `logs/watchdog.lock` stores PID
- refuses to start if another watchdog PID is alive
- refuses to start uvicorn if port 8000 is already healthy/listened by another process

Run: backend/.venv/Scripts/python.exe scripts/backend_watchdog.py
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
LOGS = ROOT / "logs"
LOCK = LOGS / "watchdog.lock"
HEALTH = "http://127.0.0.1:8000/api/v1/health"
HOST = "127.0.0.1"
PORT = 8000
CHECK_SEC = 20
FAILS_TO_RESTART = 2


def log(msg: str) -> None:
    LOGS.mkdir(exist_ok=True)
    line = f"{datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    with (LOGS / "watchdog.log").open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        # Windows: tasklist; also os.kill(pid,0) can behave oddly, use tasklist
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV"],
                           capture_output=True, text=True, check=False)
        return str(pid) in (r.stdout or "")
    except Exception:
        try:
            os.kill(pid, 0)
            return True
        except Exception:
            return False


def acquire_lock() -> None:
    LOGS.mkdir(exist_ok=True)
    if LOCK.exists():
        try:
            old = int((LOCK.read_text(encoding="utf-8").strip() or "0"))
        except Exception:
            old = 0
        if old and _pid_alive(old) and old != os.getpid():
            raise SystemExit(f"watchdog already running pid={old} lock={LOCK}")
    LOCK.write_text(str(os.getpid()), encoding="utf-8")


def release_lock() -> None:
    try:
        if LOCK.exists():
            txt = LOCK.read_text(encoding="utf-8").strip()
            if txt == str(os.getpid()):
                LOCK.unlink()
    except Exception:
        pass


def port_open(host: str = HOST, port: int = PORT, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def start() -> subprocess.Popen:
    LOGS.mkdir(exist_ok=True)
    if healthy():
        log("backend already healthy; not starting second uvicorn")
        return subprocess.Popen(["cmd", "/c", "echo", "noop-watchdog-attached"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if port_open() and not healthy():
        log(f"port {PORT} already in use but unhealthy; refusing to start duplicate backend")
        raise RuntimeError(f"port {PORT} in use")
    out = (LOGS / "uvicorn.out.log").open("a", encoding="utf-8")
    err = (LOGS / "uvicorn.err.log").open("a", encoding="utf-8")
    proc = subprocess.Popen(
        [str(BACKEND / ".venv" / "Scripts" / "python.exe"), "-m", "uvicorn",
         "app.main:app", "--host", HOST, "--port", str(PORT), "--log-level", "info"],
        cwd=str(BACKEND), stdout=out, stderr=err,
    )
    log(f"started uvicorn pid={proc.pid}")
    return proc


def healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def stop(proc: subprocess.Popen) -> None:
    if proc is None or proc.pid is None:
        return
    if proc.args and isinstance(proc.args, list) and proc.args[:3] == ["cmd", "/c", "echo"]:
        return
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                   capture_output=True, check=False)
    try:
        proc.wait(timeout=15)
    except Exception:
        pass


def main() -> None:
    acquire_lock()
    log(f"watchdog start pid={os.getpid()}")
    proc = start()
    fails = 0
    try:
        while True:
            time.sleep(CHECK_SEC)
            # attached mode: we didn't own uvicorn
            if proc.args and isinstance(proc.args, list) and proc.args[:3] == ["cmd", "/c", "echo"]:
                if not healthy():
                    log("attached backend unhealthy; trying to own restart")
                    proc = start()
                continue
            if proc.poll() is not None:
                log(f"uvicorn exited code={proc.returncode}, restarting")
                proc = start()
                fails = 0
                continue
            if healthy():
                fails = 0
                continue
            fails += 1
            log(f"health fail {fails}/{FAILS_TO_RESTART}")
            if fails >= FAILS_TO_RESTART:
                stop(proc)
                proc = start()
                fails = 0
    finally:
        release_lock()


if __name__ == "__main__":
    sys.exit(main())
