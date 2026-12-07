# Latihan Catur vs Bot (Local Trainer)

Fitur 1.1.2: papan latihan lokal di browser melawan Stockfish 19 pada kekuatan
maksimum.

## Cara menjalankan

```powershell
chess-ai trainer
```

atau dengan opsi:

```powershell
chess-ai trainer --port 8766 --color white --time 3
chess-ai trainer --color black --open
```

Halaman terbuka otomatis di browser default:

```text
http://127.0.0.1:8766/
```

Hentikan dengan `Ctrl+C`.

## Orientasi papan

Anda **selalu di atas**, bot **selalu di bawah**. Papan adalah tampilan normal
Anda yang diputar 180°, sehingga perspektif kiri/kanan Anda tetap benar.

- Jika Anda memilih putih: baris putih di atas, file terbaca `h-a` dari kiri.
- Jika Anda memilih hitam: baris hitam di atas, file terbaca `a-h` dari kiri;
  bot putih bergerak lebih dulu.
- Ratu dan raja tidak tertukar: ratu berada di sisi yang sama seperti papan asli
  dari sudut pandang Anda.

## Fitur

- Pilih warna (putih/hitam) sebelum/saat bermain.
- Klik bidak lalu kotak tujuan; promosi memakai dropdown (Ratu/Benteng/Uskup/Kuda).
- Papan selalu persegi (8x8) dan tidak berubah bentuk saat bidak memenuhi kotak.
- Layout penuh layar tanpa scroll; panel samping punya scroll internal bila perlu.
- Label koordinat a-h dan 1-8 di keempat sisi papan dengan warna kontras.
- Langkah Anda langsung tampil dan dianimasikan sebelum bot mulai berpikir.
- Riwayat terpisah untuk langkah Anda dan langkah bot.
- Kotak asal langkah bot diberi sorotan hijau; kotak asal langkah Anda diberi
  sorotan kuning, dan kotak tujuan langkah terakhir diberi sorotan biru.
- Bot Stockfish 19: Threads otomatis (maks 8), Hash 512 MB, Skill Level 20,
  time limit default 3 s dan depth 24.
- Undo (membatalkan langkah Anda + balasan bot).
- Menyerah dan Game Baru.
- Info engine (evaluasi, depth, waktu).
- Tombol "Coba Bot Lagi" bila engine gagal.
- Semua lokal: tidak ada koneksi ke chess.com atau situs kompetitif.

## Keamanan

- Server hanya bind ke `127.0.0.1` (loopback); host non-loopback ditolak.
- CSP ketat, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- Tidak ada akses cookie, credential, atau profil Chrome.
- Fitur ini tidak menggunakan mouse automation dan tidak menyentuh situs remote.
  Ini murni papan latihan lokal.

## Konfigurasi Stockfish

Default discovery: `engines/stockfish/stockfish.exe` relatif terhadap working
directory, atau path dari:

```powershell
$env:CHESS_AI_ENGINE__STOCKFISH_PATH = "C:\path\to\stockfish.exe"
```

Jika Stockfish tidak ditemukan, UI tetap terbuka tetapi bot tidak bisa membalas.

## Batasan

- Hanya satu permainan aktif per proses server.
- Tidak ada persistensi permainan lintas restart (riwayat ada di memori sesi).
- Belum ada clock/waktu, analisis pasca-game, atau variasi.
- Kekuatan selalu maksimum; belum ada level kesulitan.
