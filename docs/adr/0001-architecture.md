# ADR 0001 - Arsitektur MVP

- Status: accepted (draft)
- Tanggal: 2026-12-06

## Keputusan
- Monorepo: `backend/` (Python FastAPI) + `apps/windows/` (Next.js + Tailwind + Lightweight Charts, bungkus Tauri) + `contracts/` (OpenAPI) + `strategies/` (plugin).
- Frontend tidak berisi logika sinyal/risiko. Backend sumber kebenaran.
- Komunikasi lewat API berversi (`/api/v1`).
- Strategi = plugin (`StrategyPlugin.generate(bars_by_tf, config) -> list[Signal]`), pure/kausal.
- Data: SQLite dulu (WAL). PostgreSQL nanti.
- Feature flag registry, berlaku tanpa restart; `risk_manager` terkunci ON saat `auto_execution` aktif.
- Kredensial hanya di Windows Credential Manager (target M1 hardening); file YAML lokal hanya sementara dan di-ignore.
- LLM opsional, OFF default, tidak pernah memegang keputusan.

## Konsekuensi
- Tambah strategi = tambah paket plugin + config, tanpa ubah inti.
- Butuh disiplin: jangan bocor secret ke log/jurnal/Telegram.
