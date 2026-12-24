# Tugas: World Lock (dari Claude, ACC Founder 24 Des 2026)

Dikerjakan setelah tugas nomor 1-3 di TUGAS-UNTUK-RIAS.md, di branch terpisah, dengan tes.

## Masalah
Di pilot 24 panel, lorong dungeon (P001-P010) tergambar sebagai jalan kota pelabuhan.
Lokasi di novelos/db.py (Location) hanya punya nama dan deskripsi teks.

## Yang dibuat (ikuti pola Character Lock yang sudah ada)
1. LocationReference: location_id, path, sha256, status draft|approved.
   Pola: CharacterReference, add_reference, approve_reference, require_approved_references.
2. Generate panel DITOLAK bila lokasinya belum punya referensi approved.
3. Referensi lokasi approved ikut dikirim ke generator bersama referensi tokoh.
4. Prompt lokasi memuat: bentuk ruang, bahan, ada/tidak langit, sumber cahaya, yang dilarang muncul.
5. Waktu/cahaya disimpan per adegan, bukan per lokasi.
6. DB lama harus tetap jalan (migrasi tabel baru).

## Selesai bila
- Tes: tanpa referensi approved ditolak; draft ditolak; approved lolos dan ikut terkirim.
- Bukti gambar: 4 panel lorong dungeon memakai referensi, semuanya terbaca sebagai lorong
  dalam ruangan tanpa langit. Unggah gambar, termasuk yang gagal.
