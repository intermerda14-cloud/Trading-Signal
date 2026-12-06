# Design Brief: Signal Trader (untuk agent frontend)

Acuan visual: `reference-dashboard.html` (buka di browser, ini target tampilannya). Token: `design-tokens.css` + `tailwind.tokens.ts`.
Stack: Next.js + TypeScript + Tailwind + shadcn/ui (restyle ke token) + TradingView Lightweight Charts, dibungkus Tauri.

## Karakter
Terminal trading modern: gelap, tenang, padat informasi tapi lega. Emas (accent) hanya untuk elemen aktif dan identitas XAU. Hijau/merah hanya untuk arah dan P/L. Kemewahan datang dari hierarki, jarak, dan detail halus, bukan dari warna ramai.

## Aturan keras
1. Semua warna, radius, bayangan, jarak, dan font lewat token. Dilarang hex/px liar di komponen.
2. Semua angka (harga, lot, P/L, hitung mundur) pakai `.num` (JetBrains Mono, tabular-nums), rata kanan di tabel.
3. Grid jarak 4px. Kartu: padding 16, radius 16, border 1px, gradien halus, bayangan `--shadow`. Kartu penting (sinyal aktif) pakai `--glow`.
4. Gerak: 150 ms untuk hover/toggle, 240 ms untuk perpindahan; easing `--ease`. Hormati `prefers-reduced-motion`.
5. Dua tema (dark default, light) lewat `data-theme`; tidak ada warna yang hanya benar di satu tema. Kontras teks minimal 4.5:1.
6. Fokus keyboard selalu terlihat (outline 2px `--info`). Ikon-saja wajib `aria-label`.
7. Jangan menampilkan skor 0-100 atau persen "probabilitas". Kartu sinyal menampilkan data nyata: tren, trigger, entry/SL/TP1, RR net, tier spread, status pending/terisi/TP1, kedaluwarsa.
8. Setiap fitur punya saklar (komponen Switch). Fitur terkunci (risk manager saat auto-eksekusi) tampil disabled + ikon gembok + tooltip alasan.
9. Setiap panel punya 4 keadaan: loading (skeleton), kosong, error (dengan aksi coba lagi), data. Tampilkan banner "PC offline / data lama" bila heartbeat putus.

## Komponen yang harus ada (nama file di `src/components/`)
AppShell (rail 72px + topbar sticky blur), StatusPill, KpiCard, ChartPanel (Lightweight Charts + overlay entry/SL/TP + zona), SignalCard (stepper Pending/Terisi/TP1, bar kedaluwarsa), NewsPanel, FeatureToggle, DataTable (hover baris, badge status), Badge (up/down/warn/info), ThemeToggle, EmptyState, Skeleton, ConfirmDialog (aksi berisiko).

## Halaman
Dashboard, Sinyal, Chart penuh, News, Backtest/Replay, Jurnal (filter, statistik, import/export), Pengaturan (MT5, tema, LLM, saklar fitur, risiko, Telegram).

## Data dan arsitektur
Frontend tidak memuat logika sinyal atau risiko. Semua data dari API berversi (`/api/v1`) dan WebSocket sesuai `contracts/`. Gunakan data mock yang sama bentuknya dengan kontrak sampai backend siap.

## Cek hasil sebelum selesai
Bandingkan screenshot halaman dengan `reference-dashboard.html` di dark dan light, lebar 1440 dan 1100. Selisih jarak, tipografi angka, atau warna dianggap bug.
