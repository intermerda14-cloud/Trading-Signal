@echo off
cd /d %~dp0backend
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate
pip install -e ".[dev]" >nul
uvicorn app.main:app --reload --port 8000
