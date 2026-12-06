# Simulasi v1 (Plan A) - Modal $3,000 RESET tiap tahun

Sumber: DOKUMENTASI_STRATEGI_V1_ECN.md (backtest v1, XAUUSDm, M15 causal, spread ECN ekivalen 0.0775 USD/oz).
Periode: 2018-01-01 s/d 2026-12-02 (2026 parsial). Total 3982 trade, Net R +863.39.
Asumsi: modal awal $3,000 di-reset setiap awal tahun; compounding hanya di dalam tahun berjalan.
Bukan hasil live. Tanpa slippage/requote/news filter. Bukan nasihat keuangan.

## Risiko 0.20% / trade (DEFAULT rekomendasi) - ESTIMASI
Estimasi proporsional dari return 0.25% (exact rerun trade-by-trade masih pending). DD lebih rendah dari 0.25%.

| Tahun | Trade | W/L | Modal awal | Akhir (est) | P/L (est) | Return (est) |
|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 308 | 113/195 | $3,000 | $3,249 | +$249 | +8.31% |
| 2019 | 319 | 112/207 | $3,000 | $3,073 | +$73 | +2.43% |
| 2020 | 500 | 127/373 | $3,000 | $3,578 | +$578 | +19.28% |
| 2021 | 435 | 140/295 | $3,000 | $4,584 | +$1,584 | +52.80% |
| 2022 | 480 | 124/356 | $3,000 | $3,349 | +$349 | +11.63% |
| 2023 | 413 | 120/293 | $3,000 | $3,523 | +$523 | +17.43% |
| 2024 | 469 | 122/347 | $3,000 | $3,660 | +$660 | +22.01% |
| 2025 | 495 | 121/374 | $3,000 | $4,747 | +$1,747 | +58.22% |
| 2026* | 563 | 97/466 | $3,000 | $3,033 | +$33 | +1.10% |
| **Total** | **3982** | **1076/2906** |  |  | **+$5,796 (est)** | **avg +$644/thn** |

## Risiko 0.25% / trade (acuan dokumen) - EXACT (dari dokumen)
| Tahun | Trade | W/L | Modal awal | Akhir | P/L | Return | DD tahun (kontinu ref) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 308 | 113/195 | $3,000 | $3,314.77 | +$314.77 | +10.49% | -3.86% |
| 2019 | 319 | 112/207 | $3,000 | $3,091.41 | +$91.41 | +3.05% | -8.23% |
| 2020 | 500 | 127/373 | $3,000 | $3,739.52 | +$739.52 | +24.65% | -9.28% |
| 2021 | 435 | 140/295 | $3,000 | $5,096.71 | +$2,096.71 | +69.89% | -6.40% |
| 2022 | 480 | 124/356 | $3,000 | $3,442.39 | +$442.39 | +14.75% | -7.09% |
| 2023 | 413 | 120/293 | $3,000 | $3,667.18 | +$667.18 | +22.24% | -6.52% |
| 2024 | 469 | 122/347 | $3,000 | $3,846.95 | +$846.95 | +28.23% | -11.45% |
| 2025 | 495 | 121/374 | $3,000 | $5,323.40 | +$2,323.40 | +77.45% | -12.80% |
| 2026* | 563 | 97/466 | $3,000 | $3,041.12 | +$41.12 | +1.37% | -16.10% |
| **Total** | **3982** | **1076/2906** |  |  | **+$7,563.45** | **avg +$840/thn** | max -16.10% |

## Risiko 0.50% / trade (agresif, TIDAK direkomendasikan) - EXACT
| Tahun | Trade | Modal awal | Akhir | P/L | Return | DD tahun (kontinu ref) |
|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 308 | $3,000 | $3,639.81 | +$639.81 | +21.33% | -7.77% |
| 2019 | 319 | $3,000 | $3,165.77 | +$165.77 | +5.53% | -15.87% |
| 2020 | 500 | $3,000 | $4,552.78 | +$1,552.78 | +51.76% | -17.76% |
| 2021 | 435 | $3,000 | $8,395.50 | +$5,395.50 | +179.85% | -12.49% |
| 2022 | 480 | $3,000 | $3,863.90 | +$863.90 | +28.80% | -13.88% |
| 2023 | 413 | $3,000 | $4,406.88 | +$1,406.88 | +46.90% | -12.67% |
| 2024 | 469 | $3,000 | $4,821.32 | +$1,821.32 | +60.71% | -21.66% |
| 2025 | 495 | $3,000 | $9,066.29 | +$6,066.29 | +202.21% | -24.01% |
| 2026* | 563 | $3,000 | $2,992.09 | -$7.91 | -0.26% | -30.48% |
| **Total** | **3982** |  |  | **+$17,904.35** | **avg +$1,989/thn** | max -30.48% |

## Catatan
- 0.20% dipilih: DD jauh lebih terkendali; 0.25% masih batas atas; 0.5% DD bisa -30%.
- 2019 dan 2026 tipis (edge lemah). Tahun tipis + slippage real bisa negatif.
- Net R 2026* positif tapi P/L 0.5% negatif karena path/compounding; ini risiko nyata.
- Untuk angka 0.20% exact: jalankan `backend/.venv/Scripts/python scripts/sim_reset_yearly.py` (hasil ke docs/sim_reset_yearly_3000.md).
- Backtest bukan jaminan. PRD: butuh forward test demo 150-500 trade.
