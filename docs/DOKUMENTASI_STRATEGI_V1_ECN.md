# Dokumentasi Strategi v1 (XAUUSD Plan A) — ECN, Backtest, dan Perbandingan v2

Tanggal: 2026-12-04
Status: dokumen referensi strategi. Keputusan: **fokus ke v1**, v2 disimpan sebagai pembanding.
Modal acuan: 3000 USD.
Akun acuan: ECN, komisi 6 USD/lot round turn, spread mentah 10–25 poin.
Data: `data/xauusd_m1_clean_mt5.parquet` (MT5 `XAUUSDm`, M1, 2017-01-03 s.d. 2026-12-02).

---

## 1. Ringkasan eksekutif

1. Strategi yang dipakai: **v1 XAUUSD Plan A**, sinyal M15, trend following dengan entry limit di zona support/resistance, konfirmasi candle M5.
2. v1 diuji pada biaya akun ECN riil: spread mentah rata-rata 0.0175 USD/oz + komisi 6 USD/lot round turn = **spread ekivalen 0.0775 USD/oz**.
3. Hasil gabungan 2018-01-01 s.d. 2026-12-02 pada biaya ECN, dijalankan sebagai **satu kurva kontinu**: **3982 trade, PF 1.310, Net R +863.39, expectancy +0.217 R/trade**. Semua tahun positif di level R, tetapi 2019 dan 2026 hampir datar.
4. Hasil DEV 2018-2020 (biaya ECN): 1130 trade, PF 1.207, Net R +150.67. Ini periode terlemah v1.
5. Hasil 2021-2026 (biaya ECN): 2852 trade, PF 1.354, Net R +728.43.
6. Dengan risiko 0.25% per trade dan compounding dari 3000 USD:
   - 2018-2020: modal akhir 4291.64 (+43.05%), max DD -9.28%.
   - 2021-2026: modal akhir 17011.65 (+467.06%), max DD -16.10%.
7. Rekomendasi sizing: **0.25% per trade**. 0.5% hanya bila siap DD 30%.
8. v2 (PA-MTF) gagal gate DEV: PF 0.768, Net R -41.06, hanya 1 dari 3 tahun positif, dan tetap rugi walau seluruh biaya dibuat nol. v2 tidak dipakai.
9. Strategi belum siap uang riil. Tahap berikutnya demo/forward test dengan 0.25% risiko, minimal 100–150 trade, dibandingkan terhadap ekspektasi backtest.

---

## 2. Keputusan strategi

| Keputusan | Isi | Alasan |
|---|---|---|
| Strategi aktif | v1 XAUUSD Plan A | Satu-satunya strategi dengan ekspektasi positif setelah biaya ECN |
| Simbol | XAUUSDm | Likuiditas, data bersih, hasil terbaik di antara XAU dan BTC |
| Timeframe sinyal | M15 | Sinyal cukup sering, noise lebih rendah dari M5 |
| Timeframe konfirmasi | M5 | Pin Bar/Engulfing |
| Timeframe trend | H4 + H1 | Filter arah |
| Model entry | Limit di tengah zona | Menghindari chase |
| Risiko | 0.25% modal berjalan | DD terkendali, MC P95 DD < 20% |
| Biaya | Spread ekiv 0.0775 | Spread mentah + komisi ECN 6/lot RT |
| Modal acuan | 3000 USD | Supaya min-lot 0.01 tidak membuang banyak sinyal |
| v2 | Diarsipkan sebagai pembanding | Gagal gate DEV, edge negatif bahkan tanpa biaya |

Catatan penting: v1 **tidak** lulus ambang gate v2 (PF DEV 1.207 < 1.30). v1 dipilih bukan karena lulus gate v2, tetapi karena:
- PF positif pada seluruh periode 2018–2026 (3982 trade),
- tahan biaya ECN,
- satu-satunya kandidat yang punya ekspektasi positif setelah biaya,
- v2 gagal bahkan pada biaya nol.

Ini keputusan relatif, bukan bukti kualitas absolut.

---

## 3. Data dan metodologi backtest

### 3.1 Data

| Item | Nilai |
|---|---|
| Sumber | MT5 `XAUUSDm`, M1 |
| File | `data/xauusd_m1_clean_mt5.parquet` |
| Rentang | 2017-01-03 s.d. 2026-12-02 |
| Timezone kalkulasi | UTC |
| Timezone laporan | Asia/Jakarta (WIB) |
| Point size | 0.001 (200 poin = 0.20 USD) |
| Timeframe turunan | M5, M15, H1, H4 |
| Gap | tidak diinterpolasi |

### 3.2 Asumsi eksekusi (anti lookahead)

1. Sinyal dihitung setelah bar M15 close. Tidak ada data masa depan di perhitungan.
2. Order dipasang pada bar berikutnya (`i+1`), bukan pada bar sinyal.
3. Order limit hanya terisi bila harga menyentuh level entry.
4. Order kedaluwarsa setelah `max_hold = 50` bar M15 (12.5 jam). Bila tidak tersentuh, tidak ada trade.
5. Harga fill limit memakai harga yang lebih baik bila bar gap melewati level:
   - BUY: `min(open, entry)`
   - SELL: `max(open, entry)`
6. Hanya satu posisi pada satu waktu. Pencarian sinyal baru dimulai setelah bar exit.
7. Bila SL dan TP tersentuh pada bar yang sama, **SL dicek lebih dulu**.
8. Sinyal duplikat (entry + arah sama) diblokir.
9. Berita high-impact **tidak** difilter di backtest (`news_warning=None`).
10. Tidak ada partial close. Seluruh posisi ditutup di TP1, SL, atau timeout.

### 3.3 Yang tidak dimodelkan

1. Slippage eksekusi.
2. Requote dan rejection.
3. Komisi sebagai komponen terpisah (dikonversi ke spread).
4. Swap (hanya relevan untuk posisi yang menginap; hold rata-rata 5.7–8.7 bar M15).
5. Variasi spread per jam (dipakai satu skalar).
6. Pembulatan lot dan min-lot di backtest v1 (v1 hanya menghasilkan R).
7. Filter berita.

Konsekuensinya, angka v1 adalah **batas optimistis**, bukan hasil yang dijamin.

---

## 4. Aturan strategi v1 (Plan A)

Sumber implementasi: `D:\raipi\BTCXAU-AN\core\scenarios.py`, `core\indicators.py`, `core\backtest.py`.

### 4.1 Trend

EMA 50 dihitung pada close H4 dan H1.

```
Bullish  : close > EMA50 dan EMA50 naik
Bearish  : close < EMA50 dan EMA50 turun
Sideways : selain itu
```

Trend final = gabungan H4 dan H1:

```
Bullish  : H4 Bullish dan H1 tidak Bearish (atau sebaliknya)
Bearish  : H4 Bearish dan H1 tidak Bullish (atau sebaliknya)
Sideways : selain itu
```

Sideways = tidak ada sinyal.

### 4.2 Zona support/resistance

1. Cari swing high dan swing low dengan `lookback = 3` (jendela 7 bar berpusat).
2. Ambil maksimum 8 level terakhir.
3. Gabungkan level yang berjarak <= 0.15% menjadi satu zona `(low, high)`.
4. Support = zona terdekat di bawah harga.
5. Resistance = zona terdekat di atas harga.
6. Bila tidak ada zona, dipakai fallback `price * 0.995` (support) dan `price * 1.005` (resistance).

Lebar zona:

```
lebar = max(resistance_high - resistance_low,
            support_high - support_low,
            price * 0.0005)
```

### 4.3 Plan A — entry limit

**Bullish (BUY LIMIT):**

```
entry = (support_low + support_high) / 2
SL    = support_low - 0.5 * lebar
TP1   = resistance_low
TP2   = resistance_high + lebar
```

**Bearish (SELL LIMIT):**

```
entry = (resistance_low + resistance_high) / 2
SL    = resistance_high + 0.5 * lebar
TP1   = support_high
TP2   = support_low - lebar
```

TP2 tidak dipakai di backtest. Posisi ditutup penuh di TP1.

### 4.4 Trigger konfirmasi

Sinyal hanya aktif bila candle M5 terakhir yang sudah close menunjukkan:

- **Pin Bar Bullish**: lower wick >= 2x body dan lower wick >= 60% range.
- **Pin Bar Bearish**: upper wick >= 2x body dan upper wick >= 60% range.
- **Engulfing Bullish**: candle bullish yang menelan body candle bearish sebelumnya.
- **Engulfing Bearish**: candle bearish yang menelan body candle bullish sebelumnya.

Candle M5 yang masih berjalan tidak dipakai.

### 4.5 Filter RR dan spread

```
risk   = abs(entry - SL)
reward = abs(TP1 - entry)
cost   = spread (USD/oz)

rr_gross = reward / risk
rr_net   = max(0, (reward - cost) / (risk + cost))
```

Sinyal diterima bila:

```
rr_gross >= 1.5
rr_net   >= 1.5
trend    != Sideways
trigger  = Pin Bar atau Engulfing
Plan C   bukan "No Trade"
```

Klasifikasi spread:

| Rasio spread / risk | Tier | Aksi |
|---|---|---|
| <= 10% | OK | Sinyal boleh |
| 10–20% | WASPADA | Sinyal boleh, ukuran diperkecil |
| > 20% | TOLAK | Sinyal ditolak |

### 4.6 Exit

| Kondisi | Hasil R |
|---|---|
| SL tersentuh | `-1.0` |
| TP1 tersentuh | `(TP1 - entry - cost) / (risk + cost)` untuk LONG, kebalikan untuk SHORT |
| Timeout 50 bar M15 | `(close - entry - cost) / (risk + cost)` untuk LONG, kebalikan untuk SHORT |

Urutan pengecekan dalam satu bar: **SL dulu, lalu TP1**.

### 4.7 Manajemen posisi

- Satu posisi aktif.
- Tidak ada averaging, tidak ada grid, tidak ada martingale.
- Sinyal baru dicari setelah posisi sebelumnya keluar.
- Tidak ada trailing stop.

### 4.8 Parameter backtest

| Parameter | Nilai |
|---|---|
| Timeframe sinyal | M15 |
| History lookback | 250 bar |
| Max hold | 50 bar M15 (12.5 jam) |
| Plan | A |
| Lookback swing | 3 |
| Jumlah zona | maksimum 8 |
| Toleransi klaster | 0.15% |
| RR minimum | 1.5 gross dan net |
| Spread | skalar USD/oz |

---

## 5. Model biaya akun ECN

### 5.1 Komponen

| Komponen | Nilai | Catatan |
|---|---|---|
| Spread mentah | 10–25 poin | 1 poin = 0.001 USD, jadi 0.010–0.025 USD/oz |
| Spread rata-rata | 0.0175 USD/oz | Titik tengah 10–25 poin |
| Komisi | 6 USD/lot round turn | Konfirmasi user 2026-12-04 |
| Contract size | 100 oz/lot | `XAUUSDm` |
| Komisi per oz | 6 / 100 = 0.06 USD/oz | Round turn |
| **Spread ekivalen** | **0.0175 + 0.06 = 0.0775 USD/oz** | Dipakai di semua run v1 |

### 5.2 Kenapa dikonversi ke spread

Model v1 hanya menerima satu parameter `spread` (USD/oz). Komisi tidak dimodelkan terpisah. Karena itu komisi dikonversi ke biaya per oz:

```
spread_equiv = avg_raw_spread + commission_round_turn / contract_size
             = 0.0175 + 6 / 100
             = 0.0775 USD/oz
```

Efeknya pada R sama dengan komisi nyata: biaya mengurangi reward dan menambah risiko.

### 5.3 Sensitivitas biaya

Semua run pada DEV 2018-2020, modal 3000, risiko 0.5%, compounding.

| Spread USD/oz | Setara | Trade | PF | Net R | Modal akhir | Return | Max DD |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0.00 | tanpa biaya | 1286 | 1.465 | +404.11 | 19234.88 | +541.2% | -19.85% |
| 0.07 | komisi 7/lot RT | 1177 | 1.285 | +218.36 | 8139.15 | +171.3% | -19.95% |
| **0.0775** | **komisi 6/lot RT + spread** | **1130** | **1.207** | **+150.67** | **5920.98** | **+97.4%** | **-17.76%** |
| 0.10 | komisi 10/lot RT | 999 | 1.231 | +141.77 | 5774.01 | +92.5% | -20.02% |
| 0.1375 | komisi 6/lot per sisi | 923 | 1.230 | +125.87 | 5387.18 | +79.6% | -18.44% |
| 0.26 | median spread data | 739 | 1.156 | +61.69 | 4000.71 | +33.4% | -11.39% |
| 0.52 | stress 2x | 415 | 0.917 | -16.51 | 2743.99 | -8.5% | -19.66% |

Catatan:
- Jumlah trade turun dari 1286 ke 415 saat biaya naik, karena filter `rr_net >= 1.5` dan `spread_tier` menolak setup.
- PF tidak monoton (1.207 di 0.0775 vs 1.231 di 0.10) karena komposisi trade berubah. Net R dan modal akhir turun monoton, dan itu ukuran yang lebih dapat dipercaya.
- v1 baru rusak (Net R negatif) di sekitar spread 0.52, jauh di atas biaya ECN 0.0775.

---

## 6. Model sizing dan formula ekuitas

### 6.1 Fixed fractional compounding

Risiko per trade = persentase tetap dari modal berjalan.

```
E_t = E_{t-1} * (1 + risk_pct/100 * R_t)
```

- `E_0 = 3000`
- `R_t` = hasil trade dalam R (SL = -1.0, TP/timeout = kelipatan R)
- `risk_pct = 0.25` atau `0.5`

Contoh: modal 3000, risiko 0.25%, trade menang +5.51R:

```
E_1 = 3000 * (1 + 0.0025 * 5.51) = 3000 * 1.013775 = 3041.33
```

Trade rugi -1R:

```
E_1 = 3000 * (1 - 0.0025) = 2992.50
```

### 6.2 Drawdown

```
peak_t = max(E_0 .. E_t)
dd_t   = (E_t - peak_t) / peak_t * 100%
max_dd = min(dd_t)
```

Max DD dihitung terhadap puncak modal sepanjang periode, bukan per tahun.

### 6.3 Monte Carlo drawdown

1. Ambil seluruh R trade.
2. Acak urutan trade 1000 kali.
3. Hitung ulang kurva ekuitas dan max DD untuk setiap urutan.
4. Laporkan median, P95, dan worst DD.

Modal akhir tidak berubah oleh urutan (perkalian komutatif). Yang berubah hanya bentuk drawdown.

### 6.4 Keterbatasan model

- Trade dianggap independen.
- Distribusi R dianggap stasioner.
- Klaster kerugian pada rezim tertentu tidak tertangkap.
- Tidak ada korelasi antar posisi (memang satu posisi, jadi wajar).

---

## 7. Hasil backtest v1 per tahun (level R)

Biaya ECN 0.0775 USD/oz. Angka R tidak bergantung pada modal.

### 7.1 DEV 2018–2020

| Tahun | Trade | PF | Net R | Win | Max DD R |
|---|---:|---:|---:|---:|---:|
| 2018 | 311 | 1.250 | +44.38 | 36.66% | 14.73 |
| 2019 | 319 | 1.072 | +13.28 | 35.11% | 34.14 |
| 2020 | 500 | 1.255 | +93.01 | 25.40% | 38.76 |
| **Total** | **1130** | **1.207** | **+150.67** | **31.24%** | **44.08** |

### 7.2 2021–2026

| Tahun | Trade | PF | Net R | Win |
|---|---:|---:|---:|---:|
| 2021 | 431 | 1.801 | +222.47 | 32.48% |
| 2022 | 480 | 1.172 | +59.64 | 25.83% |
| 2023 | 414 | 1.331 | +92.36 | 29.23% |
| 2024 | 469 | 1.313 | +104.24 | 26.01% |
| 2025 | 495 | 1.657 | +238.04 | 24.44% |
| 2026* | 563 | 1.025 | +11.68 | 17.23% |
| **Total** | **2852** | **1.354** | **+728.43** | **25.40%** |

\* 2026 hanya sampai 2026-12-02.

### 7.3 Gabungan 2018–2026

| Periode | Trade | PF | Net R | Expectancy |
|---|---:|---:|---:|---:|
| 2018–2020 | 1130 | 1.207 | +150.67 | +0.1333 R |
| 2021–2026 | 2852 | 1.354 | +728.43 | +0.2554 R |
| **Jumlah dua segmen terpisah** | **3982** | **1.327** | **+879.10** | **+0.2208 R** |
| **Satu kurva kontinu 2018–2026** | **3982** | **1.310** | **+863.39** | **+0.2170 R** |

Catatan: dua segmen di atas dijalankan terpisah, masing-masing mulai dari 3000 USD. Batas periode mengubah sinyal yang diterima di sekitar 1 Januari 2018/2021, jadi jumlah trade per tahun dan Net R sedikit berbeda dari run kontinu. **Run kontinu adalah angka acuan** untuk riwayat akun (bagian 10).

Tahun positif: **9 dari 9**. Tapi:
- 2019 hanya +13.28 R dari 319 trade (+0.042 R/trade).
- 2026 hanya +11.68 R dari 563 trade (+0.021 R/trade).

Artinya strategi tidak pernah rugi setahun penuh, tetapi ada tahun yang praktis tidak dibayar.

### 7.4 Di mana edge berasal

Distribusi exit 2021–2026 (2852 trade):

| Exit | Trade | Total R | Rata-rata R |
|---|---:|---:|---:|
| SL | 2030 | -2030.00 | -1.00 |
| TP1 | 428 | +2358.17 | +5.51 |
| Timeout (hold) | 394 | +400.25 | +1.02 |

Bacaan:
- 71% trade kalah. Ini strategi low win rate.
- Profit datang dari 15% trade yang mencapai TP1, dengan rata-rata +5.51R.
- TP1 bukan RR tetap 2. TP1 adalah tepi zona lawan, jadi RR bervariasi dan bisa jauh di atas 2.
- Timeout memberi kontribusi kecil positif (+1.02R rata-rata).

Konsekuensi praktis:
- Butuh disiplin menahan banyak loss berurutan.
- Cut perder awal atau mengecilkan target akan menghancurkan edge, karena profit terkonsentrasi di winner besar.
- Jangan pasang target lebih dekat dari TP1.

### 7.5 LONG vs SHORT

| Periode | Arah | Trade | PF | Net R | Win |
|---|---|---:|---:|---:|---:|
| 2018–2020 | LONG | 648 | 1.260 | +108.58 | 31.8% |
| 2018–2020 | SHORT | 482 | 1.135 | +42.09 | 30.5% |
| 2021–2026 | LONG | 1565 | 1.370 | +413.10 | 26.0% |
| 2021–2026 | SHORT | 1287 | 1.335 | +315.33 | 24.7% |
| **Gabungan** | **LONG** | **2213** | — | **+521.68** | — |
| **Gabungan** | **SHORT** | **1769** | — | **+357.42** | — |

Kedua arah positif dan cukup seimbang. Ini berbeda dari v2, yang sisi SHORT-nya rusak.

---

## 8. Hasil P/L per tahun (USD)

Biaya ECN 0.0775. Modal awal 3000. Compounding. DD dihitung terhadap puncak modal sepanjang periode.

### 8.1 Risiko 0.25% per trade

**DEV 2018–2020**

| Tahun | Trade | W/L | Win% | Gross win | Gross loss | Net P/L | Return | Equity akhir | DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 311 | 114/197 | 36.66% | +1695.34 | -1354.21 | +341.13 | +11.37% | 3341.13 | -3.63% |
| 2019 | 319 | 112/207 | 35.11% | +1687.46 | -1585.65 | +101.80 | +3.05% | 3442.93 | -8.23% |
| 2020 | 500 | 127/373 | 25.40% | +4281.40 | -3432.70 | +848.70 | +24.65% | 4291.64 | -9.28% |
| **Total** | **1130** | **353/777** | **31.24%** | **+7664.20** | **-6372.56** | **+1291.64** | **+43.05%** | **4291.64** | **-9.28%** |

**2021–2026**

| Tahun | Trade | W/L | Win% | Gross win | Gross loss | Net P/L | Return | Equity akhir | DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2021 | 431 | 140/291 | 32.48% | +5059.38 | -2911.39 | +2147.99 | +71.60% | 5147.99 | -6.40% |
| 2022 | 480 | 124/356 | 25.83% | +5528.64 | -4769.49 | +759.14 | +14.75% | 5907.14 | -7.09% |
| 2023 | 414 | 121/293 | 29.23% | +6188.81 | -4720.80 | +1468.01 | +24.85% | 7375.14 | -6.52% |
| 2024 | 469 | 122/347 | 26.01% | +8916.46 | -6834.32 | +2082.14 | +28.23% | 9457.28 | -11.45% |
| 2025 | 495 | 121/374 | 24.44% | +18554.24 | -11229.90 | +7324.34 | +77.45% | 16781.62 | -12.80% |
| 2026* | 563 | 97/466 | 17.23% | +18270.56 | -18040.53 | +230.03 | +1.37% | 17011.65 | -16.10% |
| **Total** | **2852** | **725/2127** | **25.40%** | — | — | **+14011.65** | **+467.06%** | **17011.65** | **-16.10%** |

\* 2026 hanya sampai 2026-12-02.

### 8.2 Risiko 0.5% per trade

**DEV 2018–2020**

| Tahun | Trade | W/L | Win% | Gross win | Gross loss | Net P/L | Return | Equity akhir | DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 311 | 114/197 | 36.66% | +3441.65 | -2744.37 | +697.27 | +23.24% | 3697.27 | -7.30% |
| 2019 | 319 | 112/207 | 35.11% | +3790.49 | -3586.20 | +204.29 | +5.53% | 3901.56 | -15.87% |
| 2020 | 500 | 127/373 | 25.40% | +10435.42 | -8416.00 | +2019.42 | +51.76% | 5920.98 | -17.76% |
| **Total** | **1130** | **353/777** | **31.24%** | **+17667.56** | **-14746.57** | **+2920.98** | **+97.37%** | **5920.98** | **-17.76%** |

**2021–2026**

| Tahun | Net P/L | Return | Equity akhir | DD |
|---|---:|---:|---:|---:|
| 2021 | +5565.53 | +185.52% | 8565.53 | -12.49% |
| 2022 | +2466.60 | +28.80% | 11032.13 | -13.88% |
| 2023 | +5869.31 | +53.20% | 16901.44 | -12.67% |
| 2024 | +10261.00 | +60.71% | 27162.44 | -21.66% |
| 2025 | +54925.10 | +202.21% | 82087.54 | -24.01% |
| 2026* | -216.41 | -0.26% | 81871.13 | -30.48% |
| **Total** | **+78871.13** | **+2629.04%** | **81871.13** | **-30.48%** |

\* 2026 hanya sampai 2026-12-02.

Angka 0.5% terlihat jauh lebih besar karena compounding, bukan karena kualitas per trade lebih baik. DD juga naik dari 16% ke 30%.

---

## 9. Sweep risiko dan drawdown

### 9.1 DEV 2018–2020

| Risiko | Modal akhir | Return | Max DD % | Max DD USD | MC P95 DD | P(modal < 50%) |
|---:|---:|---:|---:|---:|---:|---:|
| **0.25%** | 4291.64 | +43.05% | -9.28% | -360.51 | 16.11% | 0 |
| 0.50% | 5920.98 | +97.37% | -17.76% | -873.53 | 30.13% | 0 |
| 0.75% | 7889.55 | +162.99% | -25.52% | -1552.46 | 41.98% | 0 |
| 1.00% | 10166.36 | +238.88% | -32.60% | -2400.41 | 51.93% | 0.004 |
| 1.50% | 15338.82 | +411.29% | -44.94% | -4553.95 | 67.63% | 0.048 |
| 2.00% | 20510.03 | +583.67% | -55.17% | -7108.18 | 78.67% | 0.133 |
| 2.50% | 24482.65 | +716.09% | -63.62% | -9936.11 | 86.17% | 0.264 |
| 3.00% | 26255.23 | +775.17% | -70.57% | -12270.06 | 91.23% | 0.389 |

### 9.2 2021–2026

| Risiko | Modal akhir | Max DD | MC median DD | MC P95 DD | MC worst DD | P(modal < 50%) |
|---:|---:|---:|---:|---:|---:|---:|
| **0.25%** | 17011.65 | -16.10% | 13.57% | 19.52% | 26.33% | 0 |
| 0.50% | 81871.13 | -30.48% | 25.57% | 35.63% | 45.90% | 0 |

### 9.3 Kesimpulan sizing

**Pakai 0.25%.**

- Satu-satunya level dengan MC P95 DD di bawah 20% **pada tiap segmen DEV dan 2021–2026**.
- DD deterministik 9–16% per segmen; 16.10% pada seluruh 2018–2026.
- MC P95 DD 21.72% dan worst 29.69% bila diukur pada seluruh 9 tahun. Ini angka yang harus dipakai untuk perencanaan.
- Peluang kehilangan setengah modal: 0.
- Return 3 tahun +43% (DEV), 6 tahun +467% (2021–2026), 9 tahun +680% (kontinu).

0.5% masih dapat diterima bila siap DD 30–36%.
0.75% ke atas tidak rasional: return tambahan dibeli dengan DD 40–90%.

---

## 10. Riwayat akun kontinu 2018–2026

Bagian ini memakai satu kurva ekuitas bersambung dari 3000 USD, bukan restart per periode. Tujuannya agar angka tahunan adalah riwayat akun nyata.

Ringkasan run kontinu 2018-01-01 s.d. 2026-12-02, biaya ECN 0.0775 USD/oz:

| Metrik | Nilai |
|---|---:|
| Trade | 3982 |
| Win | 1076 (27.0%) |
| Loss | 2906 |
| PF | 1.310 |
| Net R | +863.39 |
| Expectancy | +0.217 R/trade |
| Max DD level R | 67.64 R |
| Hold rata-rata | 6.5 bar M15 |

### 10.1 Risiko 0.25% per trade, compounding kontinu

| Tahun | Trade | W/L | Win% | Gross win | Gross loss | Net P/L | Return | Equity akhir | DD tahun |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 308 | 113/195 | 36.69% | +1644.14 | -1329.37 | +314.77 | +10.49% | 3314.77 | -3.86% |
| 2019 | 319 | 112/207 | 35.11% | +1674.14 | -1573.14 | +101.00 | +3.05% | 3415.77 | -8.23% |
| 2020 | 500 | 127/373 | 25.40% | +4247.63 | -3405.62 | +842.01 | +24.65% | 4257.78 | -9.28% |
| 2021 | 435 | 140/295 | 32.18% | +7109.04 | -4133.27 | +2975.77 | +69.89% | 7233.55 | -6.40% |
| 2022 | 480 | 124/356 | 25.83% | +7768.40 | -6701.71 | +1066.69 | +14.75% | 8300.24 | -7.09% |
| 2023 | 413 | 120/293 | 29.06% | +8436.80 | -6590.88 | +1845.92 | +22.24% | 10146.16 | -6.52% |
| 2024 | 469 | 122/347 | 26.01% | +12266.59 | -9402.14 | +2864.45 | +28.23% | 13010.60 | -11.45% |
| 2025 | 495 | 121/374 | 24.44% | +25525.52 | -15449.24 | +10076.27 | +77.45% | 23086.87 | -12.80% |
| 2026* | 563 | 97/466 | 17.23% | +25135.24 | -24818.78 | +316.46 | +1.37% | 23403.33 | -16.10% |
| **Total** | **3982** | **1076/2906** | **27.0%** | — | — | **+20403.33** | **+680.11%** | **23403.33** | **-16.10%** |

### 10.2 Risiko 0.5% per trade, compounding kontinu

| Tahun | Trade | Net P/L | Return | Equity akhir | DD tahun |
|---|---:|---:|---:|---:|---:|
| 2018 | 308 | +639.81 | +21.33% | 3639.81 | -7.77% |
| 2019 | 319 | +201.11 | +5.53% | 3840.93 | -15.87% |
| 2020 | 500 | +1988.04 | +51.76% | 5828.97 | -17.76% |
| 2021 | 435 | +10483.41 | +179.85% | 16312.37 | -12.49% |
| 2022 | 480 | +4697.44 | +28.80% | 21009.81 | -13.88% |
| 2023 | 413 | +9852.78 | +46.90% | 30862.59 | -12.67% |
| 2024 | 469 | +18736.92 | +60.71% | 49599.51 | -21.66% |
| 2025 | 495 | +100295.03 | +202.21% | 149894.54 | -24.01% |
| 2026* | 563 | -395.17 | -0.26% | 149499.36 | -30.48% |
| **Total** | **3982** | **+146499.36** | **+4883.31%** | **149499.36** | **-30.48%** |

\* 2026 hanya sampai 2026-12-02.

### 10.3 Monte Carlo 2018–2026 (1000 shuffle)

| Risiko | Modal akhir | Max DD aktual | MC median DD | MC P95 DD | MC worst DD | P(modal < 50%) |
|---:|---:|---:|---:|---:|---:|---:|
| **0.25%** | 23403.33 | -16.10% | 14.83% | 21.72% | 29.69% | 0 |
| 0.50% | 149499.36 | -30.48% | 27.92% | 39.31% | 50.80% | 0 |

Catatan penting: pada seluruh riwayat 9 tahun, MC P95 DD risiko 0.25% adalah **21.72%**, bukan di bawah 20%. Angka < 20% hanya berlaku untuk DEV 2018–2020 dan 2021–2026 bila diukur per segmen. Untuk perencanaan modal jangka panjang, pakai 21.72% (P95) dan 29.69% (worst).

### 10.4 Cara membaca

1. Kurva ini tidak pernah negatif setahun penuh, tetapi 2019 (+3.05%) dan 2026 (+1.37%) praktis datar.
2. 2021 dan 2025 adalah dua tahun terbaik. Keduanya menyumbang mayoritas kenaikan modal.
3. DD terbesar terjadi 2025–2026 (-12.80% lalu -16.10%), bukan di tahun-tahun awal.
4. Dengan 0.25%, modal 3000 menjadi 23403 dalam 9 tahun; dengan 0.5%, menjadi 149499. Selisih besar itu berasal dari compounding, bukan dari edge yang lebih baik.

---

## 11. Perbandingan v1 vs v2

### 11.1 Perbedaan aturan

| Aspek | v1 (XAU Plan A) | v2 (PA-MTF bp1) |
|---|---|---|
| Trend/bias | EMA50 H4 + H1 | Bias H1 dari struktur zona |
| Zona | Swing high/low M15, lookback 3, klaster 0.15% | Pivot H1, lookback 400 bar, klaster 0.5 ATR, min 2 touch |
| Setup | Satu setup: limit di tengah zona | Setup A breakout-retest + Setup B pin bar rejection |
| Konfirmasi | Pin Bar/Engulfing M5 | Engulfing atau HL/LH-BOS M5 |
| Entry | Limit, berlaku 50 bar M15 | Limit/stop, timeout konfirmasi 6 bar M15 |
| SL | Di luar zona, buffer 0.5 lebar zona | Buffer 1.5 ATR M15 |
| TP | TP1 = tepi zona lawan, RR bervariasi | RR tetap 2.0 |
| Max hold | 50 bar M15 (12.5 jam) | 24 jam |
| Biaya | Spread skalar | Spread per tahun x jam + slippage + komisi + swap |
| Sizing | R, lalu diturunkan ke fixed-fractional | R, realistic (lot), fixed-fractional |
| Filter berita | Tidak ada di backtest | news_warning tersedia |
| Universe uji | 2018–2026 | DEV 2018–2020, holdout tertutup |

v1 lebih sederhana: satu setup, satu TP, RR tidak tetap. v2 lebih kompleks dan lebih ketat secara metodologi, tetapi aturannya belum menghasilkan edge.

### 11.2 Gate DEV v2 (2018–2020)

Ambang: trade/setup >= 300, trade/setup-arah >= 100, PF > 1.30, DD < 15%, MC P95 DD < 25%, tahun positif >= 2/3, stress PF > 1.00.

| Gate | Ambang | bp1 | bp2 | bp3 |
|---|---:|---:|---:|---:|
| Trade realistic | — | 278 | 263 | 229 |
| Trade/setup | >= 300 | 19 | 18 | 20 |
| Trade/setup-arah | >= 100 | 9 | 8 | 9 |
| PF realistic | > 1.30 | **0.768** | **0.860** | **0.813** |
| Net R realistic | > 0 | **-41.06** | **-22.37** | **-26.55** |
| Max DD | < 15% | **-17.23%** | -12.89% | -12.68% |
| Tahun positif | >= 2/3 | 1 | 1 | 1 |
| Stress PF | > 1.00 | **0.506** | **0.524** | **0.458** |
| Stress Net R | > 0 | **-83.06** | **-73.56** | **-75.35** |
| Null test | > P95 | gagal | gagal | gagal |

Status: **gagal semua varian**. Holdout 2021–2023, 2024–2025, dan forward 2026 tidak dibuka.

### 11.3 v2 per tahun (bp1, realistic)

| Tahun | Trade | PF | Net R | Win |
|---|---:|---:|---:|---:|
| 2018 | 146 | 0.855 | -13.32 | 32.19% |
| 2019 | 114 | 0.593 | -31.06 | 25.44% |
| 2020 | 18 | 1.366 | +3.33 | 33.33% |
| **Total** | **278** | **0.768** | **-41.06** | **29.50%** |

### 11.4 v2 per setup-arah (bp1, realistic)

| Setup | Arah | Trade | PF | Net R |
|---|---|---:|---:|---:|
| A | LONG | 142 | 0.954 | -3.80 |
| A | SHORT | 117 | 0.580 | -35.71 |
| B | LONG | 9 | 2.297 | +4.60 |
| B | SHORT | 10 | 0.060 | -6.15 |

SHORT adalah sumber kerugian utama. Setup B tidak konklusif karena sampel < 100.

### 11.5 Perbandingan modal pada pengujian sama (DEV 2018–2020, modal 3000, risiko 0.5%)

| Varian | Trade | PF | Net R | Modal akhir | Return | Max DD |
|---|---:|---:|---:|---:|---:|---:|
| v1 Plan A base (spread 0.26) | 739 | 1.156 | +61.69 | 4000.71 | +33.36% | -11.39% |
| v1 Plan A stress 2x (0.52) | 415 | 0.917 | -16.51 | 2743.99 | -8.53% | -19.66% |
| v2 bp1 base (native lot) | 424 | 0.783 | -55.48 | 2359.61 | -21.35% | -26.38% |
| v2 bp1 base (fixed frac) | 424 | 0.783 | -55.48 | 2255.43 | -24.82% | -26.38% |
| v2 bp1 stress (native lot) | 382 | 0.560 | -120.90 | 1781.03 | -40.63% | -46.40% |
| v2 bp1 stress (fixed frac) | 382 | 0.560 | -120.90 | 1627.12 | -45.76% | -46.40% |

Catatan: v1 stress juga rugi. Tidak ada varian yang lulus uji spread 2x.

### 11.6 Perbandingan tanpa spread / ECN (DEV 2018–2020, modal 3000, risiko 0.5%)

| Varian | Trade | PF | Net R | Modal akhir | Return | Max DD |
|---|---:|---:|---:|---:|---:|---:|
| v1 spread 0 (batas atas) | 1286 | 1.465 | +404.11 | 19234.88 | +541.2% | -19.85% |
| v1 spread 0.0775 (ECN 6/lot) | 1130 | 1.207 | +150.67 | 5920.98 | +97.4% | -17.76% |
| v2 spread 0 + slip 0.05 | 430 | 0.854 | -36.76 | 2476.19 | -17.5% | -19.64% |
| v2 ECN komisi 7/lot | 429 | 0.821 | -46.04 | 2363.88 | -21.2% | -23.09% |
| v2 costless penuh | 431 | 0.875 | -31.15 | 2546.60 | -15.1% | -17.48% |

Kesimpulan:
1. v1 sensitif biaya, tetapi tetap positif pada biaya ECN.
2. v2 tetap rugi walau biaya nol total (PF 0.875). Masalah v2 ada di aturan sinyal, bukan di biaya.
3. Gap v1 vs v2 pada titik biaya yang setara sangat besar.

### 11.7 Kenapa v2 ditinggalkan

1. PF 0.768 di DEV, jauh di bawah 1.30.
2. Hanya 2020 positif, dan itupun hanya 18 trade.
3. SHORT sistematis rugi (PF 0.58, -35.71 R).
4. Stress test PF 0.506.
5. Null test: PF strategi di bawah P95 distribusi acak.
6. Costless tetap negatif, jadi bukan masalah biaya.
7. Bug lookahead sempat memberi PF 1.44; setelah diperbaiki, edge hilang.

---

## 12. Keterbatasan dan risiko yang harus diterima

1. **Model v1 optimistis.** SL selalu tepat -1R, padahal spread nyata membuat loss sedikit lebih dari 1R. Fill limit memakai harga lebih baik saat gap.
2. **Tidak ada slippage, requote, komisi terpisah, dan swap** di model v1.
3. **Spread satu skalar.** Kenyataannya spread melebar saat rollover, news, dan sesi sepi.
4. **2019 dan 2026 hampir datar.** Forward test bisa masuk rezim seperti itu dan tidak menghasilkan apa pun selama berbulan-bulan.
5. **Profit tidak merata.** 2025 menyumbang +238 R dari +728 R pada 2021–2026 (33%). Tanpa 2025, total turun signifikan.
6. **Win rate rendah (25–31%).** Butuh kesabaran menahan loss beruntun.
7. **DD nyata bisa melebihi backtest.** MC worst DD 2018–2026 mencapai 29.69% pada risiko 0.25%, dan 50.80% pada 0.5%.
8. **Belum ada uji prefix-invariance/future-scramble untuk v1.** v1 tidak memakai pivot future, tetapi uji formal belum dijalankan.
9. **Modal kecil mengganggu sizing.** Pada 1196.78 dan risiko 0.25%, sekitar 23–32% sinyal membutuhkan lot < 0.01. Min lot 0.01 membuat risiko efektif melebihi target pada SL lebar (p99: 0.58% DEV, 1.23% pada 2021–2026).
10. **Tidak ada holdout murni untuk v1.** Periode 2021–2026 sudah pernah dipakai baseline lama, jadi bukan out-of-sample bersih.
11. **Hasil 2026 bukan tahun penuh.** Hanya sampai 2 Desember.

Risiko terbesar bukan drawdown, tetapi **edge yang menghilang pelan-pelan**: win rate turun dari 32.5% (2021) ke 17.2% (2026), dan profit 2026 hampir nol.

---

## 13. Rencana forward test dan kriteria evaluasi

### 13.1 Setup demo

| Item | Nilai |
|---|---|
| Akun | Exness demo `Exness-MT5Trial17` |
| Modal | 3000 USD (disarankan) atau 1196.78 USD bila memakai akun sekarang |
| Risiko | 0.25% per trade |
| Simbol | XAUUSDm |
| Timeframe | M15 sinyal, M5 konfirmasi, H1/H4 trend |
| Eksekusi | Limit di tengah zona, expiry 12.5 jam |
| Exit | TP1 penuh, SL, atau timeout |
| Posisi | Satu pada satu waktu |
| Komisi acuan | 6 USD/lot round turn |
| Spread acuan | 0.0775 USD/oz ekivalen |

Bila memakai modal 1196.78, gunakan 0.5% atau terima risiko efektif sampai ~1.2% pada SL lebar. Jangan memaksa 0.25% lalu membulatkan lot ke atas tanpa batas.

### 13.2 Yang dicatat per trade

1. Waktu sinyal, waktu entry, waktu exit (UTC dan WIB).
2. Arah, entry, SL, TP1.
3. Spread saat entry (USD/oz).
4. Lot, risiko USD, risiko % modal.
5. Hasil R dan hasil USD.
6. Alasan exit (SL/TP/timeout/manual).
7. Kondisi berita saat entry.

### 13.3 Kriteria evaluasi

Setelah 100–150 trade:

| Metrik | Target minimum |
|---|---|
| Expectancy | > +0.10 R/trade |
| PF | > 1.15 |
| Win rate | 20–35% (wajar untuk strategi ini) |
| Max DD | < 15% pada risiko 0.25% |
| Selisih vs backtest | tidak lebih buruk > 0.15 R/trade |
| Disiplin aturan | > 90% trade sesuai aturan |

Bila expectancy negatif setelah 150 trade, hentikan dan audit. Jangan menambah risiko untuk mengejar.

### 13.4 Yang tidak boleh dilakukan

1. Menambah risiko setelah loss beruntun.
2. Menggeser SL lebih dekat.
3. Mengambil profit sebelum TP1.
4. Trading saat spread > 20% dari risiko.
5. Menambah setup baru tanpa uji terpisah.
6. Menilai strategi dari 20–30 trade.

---

## 14. Artefak dan cara reproduksi

### 14.1 Skrip

| Skrip | Fungsi |
|---|---|
| `run_v1_ecn_yearly_pl.py` | P/L per tahun DEV 2018–2020, USD |
| `run_v1_ecn_analysis.py` | Sweep risiko, Monte Carlo, breakdown tahun |
| `run_v1_ecn_2021_2026.py` | Backtest 2021–2026 |
| `run_v1_ecn_full_history.py` | Riwayat kontinu 2018–2026 |
| `compare_capital_v1_v2.py` | Perbandingan modal v1 vs v2 |
| `run_no_spread.py` | Uji tanpa spread dan ECN |
| `run_dev_matrix.py` | Matrix DEV v2 |
| `run_robustness_all.py` | Robustness v2 |

### 14.2 Output

| File | Isi |
|---|---|
| `logs/compare/v1_ecn_yearly_pl.json` | P/L tahunan DEV dalam USD |
| `logs/compare/v1_ecn_yearly_trades.csv` | Trade DEV |
| `logs/compare/v1_ecn_per_year_dd.json` | Sweep risiko dan MC DEV |
| `logs/compare/v1_ecn_2021_2026.json` | Hasil 2021–2026 |
| `logs/compare/v1_ecn_2021_2026_trades.csv` | Trade 2021–2026 |
| `logs/compare/v1_ecn_full_history.json` | Riwayat kontinu 2018–2026 |
| `logs/compare/v1_ecn_full_history_trades.csv` | Trade riwayat kontinu |
| `logs/compare/capital_comparison.json` | v1 vs v2 modal |
| `logs/compare/no_spread_comparison.json` | Uji tanpa spread |
| `logs/compare/v1_ecn_sensitivity.csv` | Sensitivitas spread |
| `logs/matrix/final_summary.json` | Gate DEV v2 |
| `logs/robustness/dev_bp{1,2,3}_robustness.json` | Robustness v2 |

### 14.3 Perintah

```powershell
cd D:\raipi\TF\pa_mtf
.venv\Scripts\python.exe run_v1_ecn_yearly_pl.py
.venv\Scripts\python.exe run_v1_ecn_analysis.py
.venv\Scripts\python.exe run_v1_ecn_2021_2026.py
.venv\Scripts\python.exe run_v1_ecn_full_history.py
.venv\Scripts\python.exe compare_capital_v1_v2.py
.venv\Scripts\python.exe run_no_spread.py
```

### 14.4 Konstanta biaya

Di `run_v1_ecn_analysis.py`:

```python
AVG_SPREAD_USD = 0.0175
COMMISSION_RT_LOT = 6.0
CONTRACT_SIZE = 100.0
COST_EQUIV_RT = AVG_SPREAD_USD + COMMISSION_RT_LOT / CONTRACT_SIZE  # 0.0775
```

Bila komisi broker berubah, ubah `COMMISSION_RT_LOT` lalu jalankan ulang semua skrip.

---

## 15. Dokumen terkait

| Dokumen | Isi |
|---|---|
| `STEP5_DEV_FINAL_REPORT.md` | Laporan final DEV v2 setelah perbaikan lookahead |
| `STEP6_CAPITAL_COMPARISON.md` | Perbandingan modal v1 vs v2 |
| `STEP7_V1_ECN_DD_REPORT.md` | Detail v1 ECN: tahunan, sweep risiko, DD |
| `rules_spec.md` | Spesifikasi aturan v2 |
| `config.yaml` | Status, parameter, gate v2 |
| `D:\raipi\BTCXAU-AN\data\catatan_baseline_vs_pa_mtf_v2.md` | Baseline lama dan alasan pindah ke v2 |

---

## 16. Kesimpulan

1. v1 adalah satu-satunya strategi yang punya ekspektasi positif setelah biaya ECN.
2. Ekspektasi gabungan 2018–2026: +0.217 R/trade dari 3982 trade, PF 1.310. Modal 3000 menjadi 23403 (+680%) pada risiko 0.25%.
3. Sizing 0.25% memberi DD 16% pada kurva aktual, MC P95 21.72%, worst 29.69%, dengan peluang kehilangan setengah modal nol.
4. v2 gagal dan diarsipkan. Kegagalannya struktural, bukan soal biaya.
5. Langkah berikutnya: demo/forward test 0.25%, 100–150 trade, dibandingkan terhadap angka di dokumen ini.
6. Jangan pakai uang riil sebelum forward test membuktikan expectancy dan DD sesuai ekspektasi.
