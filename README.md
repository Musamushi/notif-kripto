# Notif Kripto

Memantau koin pilihan di CoinMarketCap tiap 15 menit (awalnya BTC, ETH, XRP, LTC, ADA, XLM),
lalu mengirim grafik + pesan Telegram bila:

- harga menyentuh **Low** atau **Peak** salah satu tahun sebelumnya (sejak 2017),
- harga mencetak **Low baru** atau **Peak baru** tahun ini, atau
- indeks **Fear & Greed** berubah 10 poin atau lebih dari nilai terakhir yang dilaporkan, atau
  menyentuh ambang ekstrem 25/20/15/10 (Extreme Fear) atau 75/80/85/90 (Extreme Greed). Ambang yang
  sudah dilaporkan baru aktif lagi setelah nilainya menjauh 5 poin.

Pesan berisi grafik Low/Peak per tahun dan harga 1 tahun terakhir, indeks Fear & Greed,
harga sekarang, level terdekat, dan tabel Low/Peak setiap tahun (dolar, rupiah, tanggal, dan jarak
dari harga sekarang: 🟢▲ = level di atas harga, 🔴▼ = level di bawah harga). Setiap harga ditulis dalam dolar diikuti rupiahnya, dengan kurs
USD→IDR hari ini dari CoinMarketCap (cadangan: Yahoo). Peringatan tetap dihitung dalam dolar. Pengaturan (toleransi, dll.) ada di bagian atas `pantau.py`.

## Sinyal strategi (`strategi.py`)

Aturan diuji ulang 2 Januari 2027 dengan data harian 2011–2026: BTC 4 siklus, dan 50 koin terbesar di tiap dasar pasar
**termasuk yang kemudian mati**. Hasil uji data lama, bukan jaminan dan bukan saran keuangan. Setiap pesan berupa gambar +
judul singkat, harga dalam dolar dan rupiah.

**Tangga beli** (hanya terjadi saat pasar anjlok dalam)

| Pesan | Kapan |
|---|---|
| 🚨 Pasar anjlok / ✅ Pasar pulih | BTC turun ≥ 40% dari harga tertinggi 12 bulan / kembali di atas -35% |
| 🟢 BELI TAHAP 1, 2, 3, … | BTC **ditutup di bawah harga beli rata-rata semua pemegangnya** (MVRV < 1, data CoinMetrics), lalu satu tahap lagi tiap 30 hari selama masih di bawah. Satu pesan untuk semua koin |

Rata-rata harga koin pada tanggal-tanggal tahap beli itu disebut **modal**. Ini modal menurut bot, bukan harga beli Anda sendiri.

**Tangga jual**

| Pesan | Kapan | Porsi |
|---|---|---|
| 🔴 JUAL TAHAP 1 | altcoin: 2x modal · BTC: 1,80x harga beli rata-rata pemegang | 30% |
| 🔴 JUAL TAHAP 2 | altcoin: 3x modal · BTC: 2,22x harga beli rata-rata pemegang | 30% |
| 🔴 JUAL CICILAN 1–3 | 9, 12, 15 bulan sesudah halving (±Jan, Apr, Jul 2029) | 10% tiap kali |
| 🔴 JUAL CICILAN 4 | 18 bulan sesudah halving (±Okt 2029) | semua sisanya |

Koin di luar 100 besar CoinMarketCap (misalnya NXPC, peringkat 510) tidak diberi sinyal beli/jual, karena ujinya hanya
mencakup koin besar. Peringkat dicatat sekali per musim.

Hasil uji (1x = modal):

| | Altcoin besar 2018→2021 | Altcoin besar 2022→2025 | BTC |
|---|---|---|---|
| Ikut tangga | 3,1x, 8% koin rugi | 1,9x, 37% koin rugi | terjual di 52–74% dari harga puncak (4 siklus) |
| Ditahan sampai dasar berikutnya | 0,7x, 63% koin rugi | 0,4x, 69% koin rugi | 15–32% dari harga puncak |

Aturan ini dipilih sesudah melihat datanya dan hanya ada 2–4 siklus, jadi hasil ke depan bisa lebih buruk.

Aturan lama yang dibuang karena gagal diuji ulang: perkiraan puncak BTC (meleset +101% di 2021 dan +59% di 2025), zona mahal dan
JUAL KUAT (4 dari 8 kejadian terpisah yang benar dalam 90 hari), BELI UTAMA di -88% (kalah dari beli bertahap), dan euforia (47% turun).

**Risiko & laporan rutin**

| Pesan | Kapan |
|---|---|
| 🔔 Waspada sell the news | H-7 sampai hari acara, bila harga sudah naik ≥ 30% dalam 60 hari (8 dari 9 kasus turun; sampel kecil, belum diuji ulang) |
| 🚨 Kasus khusus koin | turun ≥ 25% lebih dalam dari BTC dalam 7 hari + volume ≥ 2x (XRP-SEC 2020, SOL-FTX 2022); dilampiri judul berita terkait |
| 📉 Kesehatan jaringan | bulanan; penggunaan (TVL DefiLlama dalam jumlah koin) turun ≥ 30% dalam 12 bulan, pesan hanya bila status berubah |
| 🗓 Ringkasan mingguan | Senin mulai 07:00 WIB: tangga semua koin, status pasar, acara 30 hari |

Tanggal halving ada di `HALVING` pada `strategi.py`; halving 2028 masih perkiraan, betulkan bila sudah pasti. Kalender acara
tersimpan di `data/acara.json` (diatur dengan `/acara`). Skrip, data, dan hasil ujinya
disimpan di `analisis_2027-01-02.zip` di komputer (tidak perlu diunggah).

## Perintah Telegram

| Perintah | Fungsi |
|---|---|
| `/cek` | ringkasan harga semua koin |
| `/cek XRP` | grafik dan detail satu koin |
| `/siklus` | tangga beli & jual semua koin (gambar); `/siklus XRP` = satu koin |
| `/acara` | kalender acara; `/acara tambah 2027-07-28 LTC Halving LTC`; `/acara hapus 2` |
| `/daftar` | koin yang sedang dipantau |
| `/tambah SOL` | tambah koin (boleh beberapa: `/tambah SOL DOGE`) |
| `/hapus XLM` | berhenti memantau koin |
| `/bantuan` | cara pakai |

Perintah dibaca setiap pemeriksaan, jadi balasannya bisa datang beberapa menit kemudian.
Hanya pesan dari `TELEGRAM_CHAT_ID` yang dilayani. Daftar koin tersimpan di `data/koin.json`.

## 1. Buat bot Telegram

1. Di Telegram, buka **@BotFather** → kirim `/newbot` → ikuti petunjuk → salin **token**-nya.
2. Buka bot baru Anda dan kirim pesan apa saja (misalnya `halo`).
3. Di PowerShell, dari folder ini:
   ```
   $env:TELEGRAM_TOKEN = "token-dari-botfather"
   python pantau.py --chat-id
   ```
   Salin angka **chat id** yang muncul.

## 2. Pasang di GitHub (gratis)

1. Buat repository baru di GitHub, lalu unggah seluruh isi folder ini
   (termasuk folder `.github` dan `data`).
2. **Settings → Secrets and variables → Actions → New repository secret**, isi dua:
   - `TELEGRAM_TOKEN`: token dari BotFather
   - `TELEGRAM_CHAT_ID`: chat id dari langkah 1
3. **Actions** → pilih **Pantau Kripto** → **Run workflow** → mode **tes**.
   Kalau berhasil, grafik Fear & Greed dan grafik setiap koin masuk ke Telegram.

Setelah itu program berjalan sendiri tiap 15 menit.

Catatan:
- Repository **public**: menit GitHub Actions gratis tanpa batas. Token tetap aman di Secrets;
  yang terlihat orang hanya kode dan data harga.
- Repository **private**: jatah gratis 2.000 menit/bulan, tidak cukup untuk tiap 15 menit.
  Ubah jadwal di `.github/workflows/pantau.yml` menjadi `*/30 * * * *`.
- Jadwal GitHub bisa telat 5–20 menit saat server GitHub sibuk. Harga yang turun lalu naik lagi
  di antara dua pemeriksaan tidak akan terdeteksi.

## Uji di komputer sendiri

```
pip install -r requirements.txt   # sekali saja, untuk grafik
python pantau.py --kering        # tampilkan pesan di layar, grafik disimpan ke folder pratinjau
python pantau.py --tes           # kirim laporan semua koin ke Telegram
python uji_pantau.py             # uji logika peringatan (tanpa internet/Telegram)
```

## Cara kerja singkat

- `data/riwayat.json`: Low/Peak per tahun dari candle harian CoinMarketCap, sama dengan tabel
  di halaman *Historical Data* koin, misalnya https://coinmarketcap.com/currencies/xrp/historical-data/.
  Low = low harian terendah dalam setahun, Peak = high harian tertinggi (tanggal menurut UTC). Tahun lampau
  diambil sekali saja; tahun berjalan diperbarui sekali sehari.
- `data/status.json`: posisi harga terhadap tiap level, supaya peringatan yang sama tidak
  terkirim berulang. Level yang sudah dilaporkan baru aktif lagi setelah harga menjauh 5%.
- Kalau pesan gagal terkirim, statusnya tidak disimpan, jadi peringatan diulang di pemeriksaan berikutnya.
- Data diambil dari endpoint internal yang dipakai situs CoinMarketCap sendiri (tanpa API key).
  Kalau suatu saat berubah atau diblokir, harga otomatis diambil dari Yahoo Finance dan
  Fear & Greed dari alternative.me (ditandai di pesan).
