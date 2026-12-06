# Docs

- `../PRD dan Roadmap MVP Signal Trader (Windows, XAUUSD).md` - PRD & roadmap (sumber kebenaran produk).
- `DOKUMENTASI_STRATEGI_V1_ECN.md` - **WAJIB** ditambahkan (sumber kebenaran aturan strategi v1). Belum ada di repo; plugin v1 fail-safe sampai dokumen ini ada.
- `adr/` - Architecture Decision Records.

## Status fase (6 Des 2026)
- Fase 0 (Fondasi): scaffold dibuat (backend FastAPI, contracts, feature flags, config, SQLite+migrasi, logging redaksi, CI, skeleton FE Windows). Tests 6 lulus.
- Fase 1 (Data/MT5/v1): konektor MT5 Python jalan (fetch XAUUSD.pc). Dokumen strategi v1 disalin. Engine v1 (Plan A) di-port ke `backend/app/strategies/v1_engine.py` (causal, closed-bar only). Endpoint snapshot/backtest read-only jalan terhadap MT5 live feed.
- Sisa Fase 1: replay parity penuh vs engine referensi (`D:/raipi/BTCXAU-AN/core`) pada data `D:/raipi/TF/pa_mtf/data/xauusd_m1_clean_mt5.parquet` + harness bar-per-bar (butuh pandas+pyarrow di env venv).
- MT5 target: Vantage `VantageMarkets-Live 21`, simbol `XAUUSD.pc` (terverifikasi). Mode: investor+shadow. **Jangan auto-exec ke live.**
