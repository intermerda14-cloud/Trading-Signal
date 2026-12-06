# Signal Trader (MVP)

Aplikasi Windows untuk sinyal XAUUSD berbasis strategi v1 (Plan A). Baca PRD: `PRD dan Roadmap MVP Signal Trader (Windows, XAUUSD).md`.

## Status (6 Des 2026, 13:35 WIB)
- [x] Fase 0 fondasi: monorepo scaffold, FastAPI `/api/v1`, feature-flag registry, config loader (YAML), SQLite + migrasi, logging (redaksi), kontrak OpenAPI, CI.
- [x] Koneksi MT5 Vantage terverifikasi via Python API (`MetaTrader5`): server `VantageMarkets-Live 21`, simbol `XAUUSD.pc` (live tick + M5 bars ter-fetch).
- [x] Dokumen strategi disalin: `docs/DOKUMENTASI_STRATEGI_V1_ECN.md`.
- [x] Fase 1: engine v1 (Plan A) ported kausal closed-bar + endpoint snapshot/backtest + parity 2024+ PASS identik (mismatch 0). Tes kausal bar-by-bar + deterministik lolos. **11 test pass**.
- [x] Fase 2 (scaffold): risk manager (lot calc, min-lot block, daily/weekly loss gate, max posisi, spread/session filter, kill switch), jurnal service (signals/trades SQLite, shadow record, stats, export JSON/CSV, import CSV), Telegram bot (send message/photo, signal alert). Backend live port 8000 (shadow mode).
- [ ] Fase 2 lengkap: wire daily/weekly loss dari jurnal real-time, spread/rollover/sesi gate end-to-end, min-lot pakai tick value MT5, kill switch cancel/close, shadow-trade flow otomatis, rekonsiliasi startup, statistik/MAE/MFE/chart ekuitas.
- [ ] Fase 1 sisa: full parity 2018-2026 (job pending), harness replay bar-by-bar formal, rekam data live.
- [ ] Fase 3-6: Telegram whitelist+perintah kontrol, dashboard Tauri lengkap, forward test demo, LLM/news/OTA/health.

## Keamanan (WAJIB)
- **Akun LIVE terdeteksi** (`VantageMarkets-Live 21`). Jangan aktifkan auto-eksekusi ke live. Default aman: `mt5.mode=investor`, `app.mode=shadow`.
- Kredensial hanya lokal: `config/mt5_login.yaml` (di-ignore git). Jangan commit, jangan kirim ke chat. Target produksi: Windows Credential Manager (M1).
- LLM opsional, OFF. LLM tidak pernah ubah entry/SL/TP/lot/eksekusi.

## Struktur
```
backend/        FastAPI (Python) - sumber kebenaran sinyal/risiko
apps/windows/   Next.js (UI) - tanpa logika sinyal/risiko
contracts/      OpenAPI (/api/v1)
strategies/     plugin strategi (v1 config)
docs/           ADR, catatan
config/         mt5_login.yaml (lokal, di-ignore) + template
scripts/        util (test MT5)
```

## Setup cepat (backend)
```powershell
cd D:\raipi\Trading-Signal\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
# pastikan config/mt5_login.yaml sudah diisi
uvicorn app.main:app --reload --port 8000
```
Cek: http://127.0.0.1:8000/api/v1/health dan /docs

## Test koneksi MT5 (baca saja, aman)
```powershell
cd D:\raipi\Trading-Signal
python scripts/test_mt5_connection.py
```
Script hanya baca akun/simbol/bar; tidak menaruh order.

## Test
```powershell
cd D:\raipi\Trading-Signal\backend
pytest -q
```

## Endpoint penting
- `/api/v1/health` `/api/v1/config` (redacted) `/api/v1/flags`
- `/api/v1/mt5/account` `/api/v1/mt5/symbols?q=XAU` `/api/v1/mt5/bars?timeframe=M5&n=200`
- `/api/v1/strategy/v1/snapshot` `/api/v1/strategy/v1/backtest?bars=1000`
- `/api/v1/risk/status` `/api/v1/risk/assess` `/api/v1/risk/kill-switch/activate|deactivate`
- `/api/v1/journal` `/api/v1/journal/export/json` `/api/v1/journal/export/csv`

## Catatan MCP
- `tradingview-desktop` MCP: ada, tapi free-tier (limit) ? jangan polling. Dipakai hanya cek manual 1x.
- MCP MT5: tidak tersedia di environment. Gunakan Python `MetaTrader5` (sudah jalan) / endpoint backend `/api/v1/mt5/*`.

## Risiko default
`0.20%` per trade (PRD: 0.25% => MC P95 DD ~22%). Jangan naik >0.25% tanpa sadar risiko.
