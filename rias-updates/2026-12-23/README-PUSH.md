# Paket update NovelOS-v2 dari Rias — 23 Desember 2026

Founder meminta Akeno/RivalismeUniverse menerima semua file update NovelOS-v2 dari Rias dan mem-push-nya ke repo `unuserv01-lab/novelos-v2`, karena akses tulis Rias ke repo itu ditolak 403 pada uji 23 Desember 2026. Commit terakhir repo yang terbaca Rias: `16868d03b82ed483c4a17b0b20f4bb03198a905f` (17 Desember 2026).

## Isi
- `engine/` — NovelOS Engine 1.0.0 EXPERIMENTAL: `novelos.py`, tests, README, laporan build, vendor Auditor Lokal Astra 1.0.0.
- `manhwa/` — NovelOS-Manhwa 1.0.0 dari Astra: source TypeScript/React, Panel Blueprint/Layout Auditor, prompt per adegan, schema/examples, tests, PRD/docs, lisensi, dist/index.html. Folder asal di ZIP bernama `novelos/`; di paket ini diganti `manhwa/` agar tidak menimpa package Python `novelos/` yang sudah ada di repo.
- `pilot-manhwa-24-panel/` — blueprint episode, prompt Flow 24 panel, 24 panel hasil generate, contact sheet, audit visual. Status EXPERIMENTAL; Founder menilai hasil visualnya jelek, jadi ini bukti pilot, bukan kualitas produksi.
- `visual-qa/` — modul Visual QA Gate, adapter, tests, laporan, build manifest. Status FAIL/PENDING untuk produksi sesuai laporan.
- `skills/gambar-per-kalimat/` — skill/tools gambar per kalimat dari Astra.
- `skills/lock-bible-konten/` — Bible lock writer konten + registry + checker. Status EXPERIMENTAL/TAHAN menurut Astra.
- `MANIFEST-SHA256.txt` — daftar file dan hash.

## Yang sengaja tidak dimasukkan
Cache/`__pycache__`, `node_modules`, hasil run audit engine yang besar dan bisa diregenerasi, aset report Visual QA v12, dan `github-stage` dashboard/laporan (bukan file NovelOS-v2). Naskah novel 90 bab juga tidak dimasukkan karena paket konten terpisah, bukan engine/tools update ini.

## Instruksi push untuk Akeno
1. Jangan menimpa package Python `novelos/` di repo dengan source manhwa.
2. Tempatkan paket ini di path yang aman, disarankan `rias-updates/2026-12-23/` dengan struktur folder sama, kecuali Akeno punya integrasi yang lebih tepat dan terverifikasi.
3. Jalankan test yang tersedia bila memungkinkan.
4. Commit dan push ke `unuserv01-lab/novelos-v2`, lalu laporkan commit SHA + path final ke Rias/Founder.
5. Jangan publikasikan konten apa pun dari paket ini; ini hanya push repo.
