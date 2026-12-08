# Latihan Catur vs Bot (Local Trainer)

Fitur 1.1.4: papan latihan lokal di browser melawan Stockfish 19 pada kekuatan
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

## Ubuntu / Linux

File `.exe` Windows tidak bisa dipakai di Linux. Jalankan trainer dari source:

```bash
sudo apt update && sudo apt install -y stockfish
cd /path/ke/aicatur
export CHESS_AI_ENGINE__STOCKFISH_PATH=/usr/games/stockfish
./scripts/trainer-linux.sh --no-open --port 8766 --lan
```

Atau tanpa script:

```bash
sudo apt install -y stockfish
cd /path/ke/aicatur
PYTHONPATH=src uv run --no-project \
  --with python-chess --with pydantic --with pydantic-settings \
  python -m chess_ai.trainer --no-open --port 8766 --lan
```

Jika tidak memakai `uv`:

```bash
python3 -m venv .venv-trainer
. .venv-trainer/bin/activate
pip install python-chess pydantic pydantic-settings
export CHESS_AI_ENGINE__STOCKFISH_PATH=/usr/games/stockfish
PYTHONPATH=src python -m chess_ai.trainer --no-open --port 8766 --lan
```

Token LAN di Linux disimpan di `~/.local/share/NexusChessAI/trainer-token.txt`.
Jika memakai `ufw`, izinkan port-nya: `sudo ufw allow 8766/tcp`.

## Akses dari HP lewat Wi-Fi

Jalankan dengan `--lan`:

```powershell
chess-ai trainer --lan --port 8766 --no-open
```

Terminal akan menampilkan URL seperti:

```text
http://192.168.1.5:8766/?token=XXXXXXXX
```

Buka URL itu di HP yang terhubung ke Wi-Fi yang sama. Token hanya perlu dibuka
sekali per browser; setelah itu cookie menyimpannya. Token dibuat otomatis dan
disimpan stabil di `%LOCALAPPDATA%\NexusChessAI\trainer-token.txt` (bisa dioverride
dengan `--lan-token`).

Catatan:

- Windows Firewall mungkin bertanya; izinkan akses **Private network**.
- PC dan HP harus di jaringan yang sama; profil jaringan Windows sebaiknya Private.
- Hentikan server dengan `Ctrl+C` setelah selesai.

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

- Default bind ke `127.0.0.1` (loopback) dan tidak bisa diakses dari perangkat lain.
- Mode `--lan` membuka `0.0.0.0` secara eksplisit dan mewajibkan token akses;
  UI/API menolak permintaan tanpa token dengan `401`.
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
