# PRD dan Roadmap MVP: Signal Trader (Windows, XAUUSD)

Versi 0.1 (draft) · 6 Desember 2026 · Pemilik: Firas · Dibangun oleh AI, dikendalikan lewat dokumen ini

## 1. Ringkasan dan tujuan

Signal Trader adalah aplikasi Windows yang mengubah strategi v1 (Plan A) yang sudah dibacktest menjadi sinyal terstruktur untuk XAUUSD. Data dibaca dari MT5, sinyal disaring risk manager, dicatat otomatis ke jurnal, dikirim ke Telegram beserta screenshot alasannya, lalu (hanya setelah lolos demo) dieksekusi ke MT5. LLM bersifat opsional dan tidak pernah memegang keputusan.

**Tujuan MVP:** membuktikan kualitas eksekusi v1 di akun demo (fill, biaya, kesesuaian dengan backtest). Tujuan MVP bukan profit dan bukan membuktikan edge. Edge baru bisa dinilai setelah sekitar 500 trade.

**Bukan tujuan:** BTCUSD, strategi baru, aplikasi Android, uang riil.

## 2. Keputusan yang sudah dikunci

- **Strategi:** v3 = v1 (Plan A, S0) saja. S1 dibuang, S3 gugur (edge berasal dari lookahead), S2 hanya shadow.
- **Sumber kebenaran aturan strategi:** DOKUMENTASI\_STRATEGI\_V1\_ECN.md. Aplikasi tidak boleh mengubah aturan v1.
- **Status uji:** lolos aturan terkunci pada fill konservatif (c), tetapi varian (d) negatif. Kualitas fill asli hanya bisa diukur di demo.
- **Risiko default:** 0.20% per trade (v1 pada 0.25% punya MC P95 DD sekitar 22%). Bisa diubah, dengan peringatan jika di atas 0.25%.
- **Platform:** Windows dulu. Android menyusul lewat API yang sama.
- **Arsitektur:** backend dan frontend di folder terpisah dalam satu monorepo, berkomunikasi lewat API berversi.
- **Update:** OTA lewat repo GitHub milik sendiri.
- **LLM:** opsional dengan saklar utama, aplikasi harus jalan penuh tanpa LLM.
- **Semua fitur punya saklar on/off.** Risk manager dan kill switch terkunci ON selama auto-eksekusi aktif.

## 3. Ruang lingkup MVP

**Masuk:**

- Koneksi MT5 (akun demo) untuk data dan eksekusi
- Mesin sinyal v1 sebagai plugin
- Harness replay parity dan tes kausal
- Risk manager dan kill switch
- Jurnal otomatis (termasuk shadow trade), import dan export
- Bot Telegram: sinyal, screenshot alasan, perintah kontrol
- Dashboard Windows (chart, sinyal, posisi, jurnal, pengaturan, tema gelap/terang)
- Mode: Shadow (hanya catat), Sinyal (kirim notifikasi), Demo-eksekusi (order di akun demo)
- LLM opsional, kalender ekonomi dan info news, OTA update, health monitor

**Tidak masuk MVP:** BTCUSD, strategi selain v1, uang riil, Android, relay VPS, multi-akun.

## 4. Strategi v1 sebagai plugin

Semua strategi diimplementasikan lewat antarmuka plugin yang sama sehingga strategi lain bisa ditambahkan nanti tanpa mengubah inti aplikasi.

- Aturan rinci (M15 sinyal, konfirmasi M5, filter tren H4 dan H1, entry limit di tengah zona, TP1 di zona lawan, satu posisi pada satu waktu, kedaluwarsa order sekitar 12.5 jam, filter RR net dan tier spread) mengikuti dokumen strategi v1. Jika dokumen dan kode berbeda, dokumen yang menang dan perbedaan dilaporkan.
- Model biaya acuan: ECN, ekuivalen 0.0775 USD per oz, ditambah slippage parametrik.
- Output plugin: sinyal berupa **pending limit order** (arah, zona, entry, SL, TP1, waktu kedaluwarsa, RR net, tier spread, alasan terstruktur). Tidak ada skor 0 sampai 100 dan tidak ada klaim probabilitas.
- Mesin sinyal harus kausal: hanya memakai bar yang sudah tertutup, tanpa fitur dari seluruh sampel.

## 5. Arsitektur

- **backend/** (Python, FastAPI): konektor MT5, mesin strategi, risk manager, jurnal, bot Telegram, lapisan LLM, event bus, scheduler.
- **apps/windows/** (Next.js, Tailwind, TradingView Lightweight Charts, dibungkus Tauri jadi .exe).
- **apps/android/** (nanti).
- **contracts/**: OpenAPI dan skema event bersama. Perubahan API wajib naik versi (/api/v1, /api/v2).
- **strategies/**: paket strategi dan konfigurasi (YAML/JSON), bertanda tangan.
- **docs/**: PRD ini, catatan keputusan arsitektur, panduan operasi.
- **Data:** SQLite dulu (satu file, mudah backup). PostgreSQL bila perlu.
- **Event bus:** sinyal, order, posisi, status, news dipublikasikan sebagai event. Telegram, dashboard, dan klien lain hanya berlangganan.
- **Aturan emas:** frontend tidak boleh berisi logika sinyal atau risiko. Backend tidak peduli klien mana yang memanggil.
- **Feature flag registry:** setiap modul punya saklar di Pengaturan, berlaku tanpa restart, dengan aturan ketergantungan (misal auto-eksekusi mengunci risk manager).

## 6. Kebutuhan fungsional per modul

### M1. Data dan konektor MT5

- Ambil bar M1/M5/M15/H1/H4 dan tick terbaru dari terminal MT5 yang sudah login. Simpan lokal.
- Kredensial (login, password, server, lokasi terminal) disimpan di Windows Credential Manager, tidak pernah di file teks atau log. Mode default: investor (hanya baca).
- Deteksi putus koneksi dan data macet, lalu laporkan ke health monitor.
- Default: ON.

### M2. Mesin strategi (plugin v1)

- Jalankan v1 pada bar yang baru tertutup. Hasilkan sinyal dan alasan terstruktur.
- Kedaluwarsa dan pembatalan sinyal dihitung otomatis.
- Default: ON (mode Shadow).

### M3. Replay parity dan tes kausal

- Rekam data live. Jalankan ulang mesin backtest v1 pada data rekaman. Sinyal harus identik dengan yang dihasilkan bot live. Selisih dilaporkan per sinyal.
- Tes replay bar-per-bar (data disuapkan satu bar demi satu) wajib lolos untuk setiap plugin sebelum dipakai. Tes prefix saja tidak cukup.
- Default: ON.

### M4. Risk manager dan kill switch

- Lot dihitung dari persen risiko, SL, dan tick value. Min-lot dimodelkan: jika risiko efektif melebihi batas (default 0.5%), sinyal ditolak dan diberi peringatan.
- Batas loss harian dan mingguan, batas posisi terbuka, batas risiko terbuka total.
- Filter kondisi: spread melebar, rollover, jam likuiditas rendah, koneksi buruk.
- Kill switch satu tombol (dashboard dan Telegram): batalkan order pending, hentikan sinyal baru, opsional tutup posisi.
- Terkunci ON saat auto-eksekusi aktif.

### M5. Jurnal otomatis

- Catat setiap posisi yang closed di akun terhubung: entry, exit, SL, TP, lot, P/L, R-multiple, spread dan slippage, MAE/MFE, sesi, versi strategi, alasan sinyal, screenshot entry dan exit.
- Catat juga **shadow trade** (sinyal yang tidak diambil) dengan label terpisah, dan trade manual dengan label manual.
- Rekonsiliasi saat aplikasi menyala untuk menarik trade yang terlewat.
- Catatan manual, tag emosi, rating (opsional).
- Menu Jurnal dengan filter dan statistik (win rate, expectancy, PF, DD, kurva ekuitas, per sesi dan arah). Import dan export CSV, backup penuh JSON.
- Metrik kualitas eksekusi: fill rate, slippage, biaya realisasi dibanding model.

### M6. Bot Telegram

- Sinyal dikirim sebagai pending limit order lengkap, disertai screenshot chart beranotasi (zona, entry, SL, TP, alasan).
- Perintah tetap: /status, /posisi, /laporan, /pause, /resume, /killswitch. Perintah kontrol hanya dari ID Telegram yang di-whitelist, aksi berisiko butuh konfirmasi.
- Whitelist grup dan pengguna. Pesan dari luar daftar diabaikan. Rate limit.
- Reply ke bot di grup dijawab LLM jika LLM aktif (lihat M7), jika tidak, bot membalas templat singkat.

### M7. Lapisan LLM (opsional)

- Saklar utama dan saklar per provider: OpenCode (Big Pickle), Hermes, OmniRoute (proxy kompatibel OpenAI), Claude (API key). Urutan cadangan dan batas waktu bisa diatur.
- Peran: ringkas news, tulis penjelasan alasan sinyal, jawab pertanyaan di Telegram. Jawaban berbasis data aplikasi lewat fungsi baca saja.
- LLM tidak pernah mengubah entry, SL, TP, lot, pengaturan, atau memicu eksekusi.
- Circuit breaker: provider yang lambat atau gagal dilewati otomatis, lalu mode offline. Sinyal tidak pernah menunggu LLM.
- Skor sentimen dari LLM tidak dipakai di MVP.
- Default: OFF.

### M8. Dashboard Windows

- Layout mengikuti mockup yang disetujui: topbar status, sidebar, chart besar dengan zona/entry/SL/TP, kartu sinyal aktif, panel news, tabel posisi dan sinyal, kontrol fitur.
- Kartu sinyal menampilkan data nyata v1 (tren, trigger, RR net, tier spread, sisa waktu kedaluwarsa). Tidak ada skor atau persen probabilitas.
- Halaman: Dashboard, Sinyal, Chart penuh, News, Backtest dan replay, Jurnal dan statistik, Pengaturan.
- Pengaturan: koneksi MT5, tema gelap/terang/sistem, LLM, saklar fitur, risiko, Telegram.

### M9. News dan kalender

- Kalender ekonomi dengan dampak dan hitung mundur. Filter pembekuan entry di sekitar rilis berdampak tinggi bersifat opsional dan **belum terbukti**: harus diuji A/B di backtest sebelum dijadikan aturan.
- Default: tampilkan info saja, tanpa memblokir sinyal.

### M10. OTA update

- Tiga lapis: shell Tauri (updater bawaan), bundle backend dan UI berversi, paket strategi dan konfigurasi bertanda tangan.
- Sumber: GitHub Releases pada repo privat milik sendiri. Tanda tangan digital dan checksum wajib. Rollback otomatis. Update tidak dipasang saat ada posisi terbuka atau auto-eksekusi aktif.
- Perubahan yang memengaruhi eksekusi tidak pernah diterapkan diam-diam: tampilkan changelog dan minta persetujuan.

### M11. Health monitor

- Pantau koneksi MT5, kesegaran data, bot Telegram, disk, dan heartbeat. Peringatan lewat Telegram dan notifikasi Windows.

## 7. Kebutuhan non-fungsional dan keamanan

- Kredensial dan API key hanya di Windows Credential Manager, tidak pernah di log, jurnal, screenshot, atau pesan Telegram.
- Semua perintah kontrol diautentikasi. Aksi berisiko butuh konfirmasi.
- Log terstruktur dengan rotasi. Backup otomatis database jurnal.
- Latensi: sinyal dihitung dan dikirim dalam hitungan detik setelah bar tertutup.
- Semua perhitungan waktu dalam UTC, tampilan dalam zona waktu pengguna.
- Aplikasi tetap berfungsi penuh tanpa internet selain feed MT5 dan Telegram, serta tanpa LLM.
- Tes otomatis: unit, replay parity, kausalitas, dan simulasi kegagalan (MT5 putus, Telegram gagal, LLM timeout).

## 8. Roadmap fase

Setiap fase punya kriteria selesai. Fase berikutnya tidak dimulai sebelum kriteria terpenuhi.

**Fase 0. Fondasi.** Struktur monorepo, kontrak API (OpenAPI), feature flag registry, konfigurasi, logging, database dan migrasi, CI. *Selesai bila:* kerangka backend dan frontend berjalan, kontrak terdokumentasi, tes dasar hijau.

**Fase 1. Data, MT5, dan mesin v1.** Konektor MT5, penyimpanan bar, plugin v1, harness replay parity, tes kausal bar-per-bar. *Selesai bila:* mesin v1 menghasilkan sinyal yang identik dengan backtest pada data historis, dan lolos tes replay bar-per-bar.

**Fase 2. Risk manager, jurnal, shadow.** Risk manager lengkap, kill switch, jurnal otomatis, shadow trade, rekonsiliasi, import dan export. *Selesai bila:* semua trade di akun demo tercatat benar, risiko efektif dihitung benar termasuk min-lot, dan skenario kegagalan ditangani.

**Fase 3. Telegram.** Bot, sinyal pending order, screenshot beranotasi, perintah tetap, whitelist. *Selesai bila:* sinyal dan screenshot terkirim akurat, perintah kontrol hanya diterima dari ID terdaftar.

**Fase 4. Dashboard Windows.** UI sesuai mockup, pengaturan, tema, bungkus Tauri jadi .exe. *Selesai bila:* semua fungsi MVP bisa dipakai dari UI dan semua saklar bekerja.

**Fase 5. Demo forward test, Tahap 1.** Mode Demo-eksekusi di akun demo (lihat bagian 9). *Selesai bila:* kriteria Tahap 1 terpenuhi.

**Fase 6. Tambahan.** Lapisan LLM, kalender dan info news, OTA update, health monitor penuh. Fase ini bisa berjalan paralel dengan Fase 5 selama tidak menyentuh jalur sinyal dan eksekusi.

**Setelah MVP:** Tahap 2 forward test, uji A/B filter news, strategi tambahan lewat plugin, BTCUSD (butuh data dan validasi sendiri), aplikasi Android, relay.

## 9. Rencana forward test

150 trade tidak cukup untuk membuktikan edge (galat standar expectancy sekitar 0.19 R), jadi dibagi dua tahap.

**Tahap 1 (sekitar 150 trade, kira-kira 3 bulan), kualitas eksekusi.** Lolos bila:

- fill rate order limit minimal 85%
- biaya realisasi (spread dan slippage) maksimal 1.5 kali model
- replay parity: sinyal live identik dengan hasil mesin backtest pada data rekaman
- tidak ada bug risk manager atau eksekusi yang menyebabkan pelanggaran batas risiko

**Tahap 2 (sampai sekitar 500 trade), evaluasi hasil.** Bandingkan expectancy dengan interval kepercayaan, DD terhadap Monte Carlo P95 (sekitar 22% pada 0.25%), dan kontribusi per periode.

**Uang riil:** hanya setelah dua tahap lolos, dengan lot kecil dan uang yang siap hilang. Dokumen ini bukan nasihat keuangan.

## 10. Kriteria penerimaan MVP

- Mesin v1 lolos replay parity dan tes kausal bar-per-bar.
- Sinyal tidak pernah dikirim dari data bar yang belum tertutup.
- Risk manager menolak sinyal yang melanggar batas, termasuk risiko efektif akibat min-lot.
- Seluruh trade demo tercatat otomatis di jurnal, lengkap dengan screenshot dan metrik eksekusi.
- Aplikasi tetap berjalan benar dengan LLM mati dan saat internet terganggu.
- Setiap saklar fitur bekerja, dan kunci ketergantungan (risk manager saat auto-eksekusi) berfungsi.
- Kredensial tidak muncul di log, jurnal, atau pesan.

## 11. Risiko dan mitigasi

- **Edge v1 melemah** (2026 hampir datar, sekitar separuh Net R dari dua tahun). Mitigasi: forward test dua tahap, risiko 0.2%, tidak ada uang riil dulu.
- **Fill limit di dunia nyata lebih buruk dari proxy.** Mitigasi: ukur fill rate dan slippage di demo, kriteria Tahap 1.
- **Bug lookahead di kode live.** Mitigasi: tes kausal bar-per-bar dan replay parity.
- **MT5 atau PC mati.** Mitigasi: health monitor, rekonsiliasi, dan nanti watchdog terpisah.
- **Kebocoran kredensial atau API key.** Mitigasi: Credential Manager, tanpa logging rahasia, whitelist Telegram.
- **Overfitting karena terus menambah strategi.** Mitigasi: strategi baru hanya lewat hipotesis tertulis dan data baru.
- **Penyalahgunaan bot di grup.** Mitigasi: whitelist, rate limit, LLM hanya baca.

## 12. Pertanyaan terbuka

- Apakah PC berjalan 24/7, atau perlu laptop bekas atau Windows VPS sebagai host?
- Nama repo GitHub dan struktur rilis untuk OTA.
- Akun demo yang dipakai (broker, simbol XAUUSDm) dan modal acuan untuk uji min-lot.
- Risiko default final: 0.20% atau 0.25%.
- Zona waktu tampilan dan jam sesi yang dipakai di filter.
