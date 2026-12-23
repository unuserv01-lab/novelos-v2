# Gambar per Kalimat • 1.0.0

Perangkat kerja berbahasa Indonesia untuk mengubah narasi menjadi rencana visual dengan jejak hak, titik nama dan audit terukur. Status EXPERIMENTAL. Dapat dipakai lokal tanpa API berbayar. Pencarian daring dan pemeriksaan manusia tetap diperlukan untuk pemilihan aset eksternal.

## Mulai

Ekstrak folder gambar-per-kalimat utuh ke direktori skill yang didukung aplikasi atau impor ZIP melalui pengelola skill. Untuk menjalankan skrip saja, buka terminal di folder hasil ekstraksi. Python 3.11+ cukup untuk pengujian, rekonsiliasi, timing dan validasi. Untuk mengambil frame, gunakan FFmpeg dan ffprobe di PATH. Untuk mengukur suara gunakan Audacity atau editor yang mengekspor label tab.

```sh
python3 scripts/demo.py
python3 scripts/cek.py --help
```

Demo tanpa argumen membuat data dalam folder sementara dan membersihkannya. Gunakan `python3 scripts/demo.py contoh-uji` untuk menyimpan contoh kerja lengkap pada folder baru. Tiga gerbang sintetis harus berhasil dan delapan kasus rusak harus ditolak. Baris BLOCKED sesudah OK adalah penolakan yang diharapkan. Nada sintetis, hasil buta dan persetujuan demo tidak berlaku untuk proyek mana pun.

Contoh pemicu

> Gunakan $gambar-per-kalimat untuk memetakan kalimat lemah dalam naskah ini, cek hak per file dan beri saya CSV prioritas serta bukti sebelum render.

## Struktur

| Path | Fungsi |
|---|---|
| SKILL.md | Pemicu dan instruksi agen |
| agents/openai.yaml | Identitas di antarmuka |
| references/hak.md | Pemeriksaan hak, kredit dan penolakan |
| references/operasi.md | Format, perintah, label suara, audit dan gerbang |
| references/rivalisme.md | Kebijakan produksi dan perubahan dari draft Rias |
| scripts/cek.py | Rekonsiliasi naskah, onset dan validasi |
| scripts/buta.py | Sampel acak, kontrol dan spread RGB |
| scripts/rekap.py | Uji kontrol dan hitung hasil buta |
| scripts/demo.py | Pembuat contoh lengkap dan uji negatif |
| LICENSE | MIT untuk perangkat ini |

Baca [petunjuk lengkap](references/operasi.md) sebelum mengisi produksi. Siapkan naskah aktif, rekaman, daftar kandidat, media dan bukti di luar folder skill. Keluaran utama berupa tabel per ID, manifest kredit, cue, paket penilai anonim dan laporan gerbang. Tanpa rekaman, keluarkan rencana dengan timing UNVERIFIED. Tanpa bukti hak, tahan aset. Kode tidak mengunggah, menginstal aplikasi, atau mengubah master. Contoh kasus Kebebasan dan medianya didistribusikan terpisah agar kode dapat dibagikan secara mandiri.
