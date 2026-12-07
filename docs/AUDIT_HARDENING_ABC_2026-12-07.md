# Audit Hardening A/B/C — 2026-12-07

Status: **selesai** untuk A, B, C, dengan 2 item tertunda (lihat Gap & Risiko).

Ruang lingkup: Signal Trader MVP (Windows, XAUUSD, v1 Plan A), demo/shadow.
Tidak ada auto-trade live. Tidak ada commit/push.

## Lingkungan uji

- Backend runtime: `backend/.venv` — Python 3.14.2, `MetaTrader5` terpasang.
- Backend test: `backend/.venv311` — Python 3.11.9, tanpa `MetaTrader5` (test memakai mock).
- MT5: `Exness-MT5Trial17`, login `<redacted>`, `trade_mode=0` (demo), simbol `XAUUSDm`.
- App mode: `demo-exec`. Health `http://127.0.0.1:8000/api/v1/health` =
  `{"status":"ok","version":"0.1.0","mt5_connected":true,"mode":"demo-exec"}`.

## A. E2E demo proof

Script: `scripts/e2e_demo_check.py`

Aturan yang dipatuhi:
- Default DRY: tidak mengirim order.
- `--execute`: hanya 1 pending order BUY LIMIT `0.01` lot, 3% di bawah ask,
  magic `260406`, comment `st:e2e`.
- Hanya menyentuh order dengan magic `260406`.
- Berhenti jika akun bukan demo.
- Output laporan ke `audit_out/e2e_<waktu>.txt`.

Hasil:

| Run | Mode | Hasil | Catatan |
| --- | --- | --- | --- |
| `e2e_20261207_225407.txt` | DRY | PASS | `order_check` ok, jumlah order tidak berubah |
| `e2e_20261207_225414.txt` | EXECUTE | FAIL | bukti bug: cancel gagal (lihat Perbaikan) |
| `e2e_20261207_225450.txt` | EXECUTE | PASS | order terpasang, terverifikasi, dibatalkan kill-switch |

Detail run PASS (`225450`):
- Ticket `3014048793`, lot `0.01`, SL `3645.15`, TP `3655.15`,
  magic `260406`, comment `st:e2e`. Semua cek `True`.
- Setelah kill-switch: `app_magic_after_killswitch=0`.
- Journal rows tetap `108`.
- Verifikasi akhir: pending order `0`, app-magic `0`,
  posisi eksternal `2978190176` (magic `0`) tidak disentuh.
- Kill-switch persistence diuji lintas proses:
  proses 1 `activate` → proses 2 `restore_from_db().active=True` → `deactivate` → `False`.

Tertunda: verifikasi otorisasi Telegram `/resume` (admin vs non-admin).
Penyebab: `config/telegram.json` belum berisi `admin_user_ids`.
Catatan: log backend mencatat `telegram get_updates error: HTTPStatusError`
berulang (~13 detik); token dibiarkan apa adanya sesuai keputusan pengguna.

## B. Test mock MT5

Baseline: `43 passed, 1 warning`.
Sesudah: `59 passed, 1 warning` (61.11 detik) — `+16 test`.

Perintah:

```
backend/.venv311/Scripts/python.exe -m pytest backend/tests
```

Test baru dan cakupannya:

| File | Cakupan |
| --- | --- |
| `test_kill_switch_magic_only.py` | kill-switch hanya membatalkan magic aplikasi |
| `test_scheduler_last_bar_persist.py` | dedupe bar M5/M15 tertutup + tidak reproses setelah restart |
| `test_journal_roundtrip.py` | CSV/JSON round-trip, dedupe ticket, tolak input rusak |
| `test_reconcile_partial_idempotent.py` | partial close, merge trailing, idempotensi, backfill |
| `test_llm_fail_safe.py` | LLM mati/gagal tidak memblokir; `/killswitch` cepat saat LLM hang |
| `test_news_guards.py` | relevansi XAUUSD/USD, fail-safe, guard `execute_plan` |
| `test_health_monitor.py` | alert disconnect/stale data + dedupe |
| `test_spread_stats_hourly.py` | `spread_stats_hourly` terbaca |
| `test_execution_idempotency.py` | idempotensi pending order (toleransi entry/SL/TP 0.05) |

Akar masalah kegagalan suite penuh (sebelumnya 2 test gagal hanya saat full run):
`backend/tests/test_journal_reconcile.py` mengubah `js.record_trade` dan
`js.get_conn` secara global saat import. Diperbaiki menjadi test nyata dengan
`monkeypatch.setattr`, sehingga tidak lagi mencemari test lain.

## C. Single instance backend/watchdog

Pengaman di `scripts/backend_watchdog.py`:
- Lock `logs/watchdog.lock` berisi PID; PID hidup → tolak start.
- Port 8000 sudah listen → tolak start duplikat.
- Port listen tapi health gagal → tolak start, jangan timpa proses asing.

Hasil verifikasi:
- Instance kedua: `watchdog already running pid=24428 lock=...` → exit `1`.
- Hanya satu listener: `127.0.0.1:8000` → PID `13336`.
- Health `200`, `mt5_connected=true`.

Penyebab proses ganda yang pernah terlihat:
1. Beberapa `uvicorn`/watchdog dijalankan manual tanpa lock/port guard.
2. Watchdog me-restart uvicorn saat health gagal sementara, proses lama bisa tertinggal.
3. Pasangan PID yang terlihat sekarang adalah parent/child redirector venv
   Python 3.14 (`17416→24428` watchdog, `20672→13336` uvicorn), bukan dua server.

Dengan lock + cek port/health, duplikat nyata kini ditolak.

## Perbaikan kode pada pass ini

- `backend/app/services/mt5_connector.py`
  - `order_check` retcode `0` diterima sebagai sukses (sebelumnya salah dianggap gagal).
  - `account_safe` mengembalikan `login` dan `trade_mode` (dibutuhkan guard demo e2e).
  - `cancel_pending_orders` memakai sesi MT5 yang sudah terbuka; sebelumnya
    `connect`/`shutdown` bersarang hingga cancel gagal.
- `scripts/e2e_demo_check.py`
  - Memakai API konektor nyata: `symbol_info_safe`, `place_pending_order`.
- `backend/app/services/health_monitor.py`
  - `check_health`/`maybe_alert_health`: deteksi disconnect dan data stale,
    tulis `health_events`, alert Telegram, dedupe.
- `backend/app/services/scheduler.py`
  - Simpan bar tertutup terakhir per profile/symbol/timeframe di `app_state`;
    health monitor periodik.
- `backend/app/services/journal_service.py`
  - Reconcile merge per posisi + idempotensi; import CSV/JSON dedupe ticket
    dan tolak JSON rusak.
- `scripts/backend_watchdog.py`
  - Lock single-instance + guard port/health sebelum start.
- `backend/tests/test_journal_reconcile.py`
  - Isolasi monkeypatch (akar masalah kegagalan full suite).
- `.gitignore`
  - Tambah `.venv*/` agar `backend/.venv311` tidak ikut git.

## Artefak

- Laporan e2e: `audit_out/e2e_20261207_225407.txt` (DRY PASS),
  `audit_out/e2e_20261207_225414.txt` (FAIL, bukti bug cancel),
  `audit_out/e2e_20261207_225450.txt` (EXECUTE PASS).
- Log backend: `logs/uvicorn.out.log`, `logs/uvicorn.err.log`, `logs/watchdog.log`.
- Catatan: `audit_out/` dan `logs/` masuk `.gitignore`.

## Gap & risiko

1. Runtime backend masih Python 3.14 (`backend/.venv`) + watchdog.
   Lingkungan 3.11 (`backend/.venv311`) baru dipakai untuk test dan belum punya
   `MetaTrader5`. Bug proactor 3.14 masih alasan watchdog dipertahankan.
2. Telegram `/resume` belum bisa diverifikasi sampai `admin_user_ids` diisi.
   `get_updates` masih `HTTPStatusError`; token tidak diubah.
3. Repo masih dirty (banyak perubahan lain di luar pass ini); belum commit/push.
4. Test 3.11 memakai mock, bukan MT5 nyata. Bukti eksekusi nyata ada di e2e demo
   run `225450`, bukan di suite pytest.

## Cara reproduksi

```
# test suite penuh (Python 3.11)
backend/.venv311/Scripts/python.exe -m pytest backend/tests

# e2e dry-run (tanpa order)
backend/.venv/Scripts/python.exe scripts/e2e_demo_check.py

# e2e execute (demo; magic 260406 / comment st:e2e)
backend/.venv/Scripts/python.exe scripts/e2e_demo_check.py --execute

# watchdog (single instance)
backend/.venv/Scripts/python.exe -u scripts/backend_watchdog.py
```
