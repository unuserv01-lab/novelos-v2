---
name: naskah-ke-panel
description: Pakai saat mengubah satu bab novel utuh menjadi prompt gambar panel manhwa/webtoon yang setia ke adegan, lengkap dengan teks lettering dan pemeriksaan cakupan bab.
---
# Naskah ke Panel

Kamu menyutradarai, script memeriksa. Jangan serahkan prompt yang belum lolos `check`.

## Alur
1. `python3 scripts/panel.py split bab.md -o kerja/` membuat `paragraf.txt` (bernomor) dan `bible.json` kosong bila belum ada.
2. Baca SELURUH bab. Lengkapi `bible.json` (format: references/format.md). Tokoh lama JANGAN diubah. Tokoh/lokasi baru ditambah, lalu minta Founder menyetujui sekali sebelum lanjut.
3. Tanyakan Founder mau berapa episode, tulis `kerja/target.json`. Lalu tulis `kerja/panels.json` berurutan mengikuti bab (format dan aturan: references/format.md). Bab panjang: kerjakan per adegan.
4. `python3 scripts/panel.py check kerja/`. Perbaiki semua ERROR, ulangi sampai lolos. Baca PERINGATAN, jangan diabaikan diam-diam.
5. `python3 scripts/panel.py build kerja/` menghasilkan `PROMPT.md` dan `LETTERING.md`.
6. Buat gambar referensi tiap tokoh dan lokasi dulu. Generate 4 panel tes (wide, dua tokoh, aksi, wajah). Jika gagal, perbaiki arahan sebelum generate sisanya.
7. Review visual tiap gambar (lihat gambarnya, bukan metadata): tokoh benar? lokasi benar? waktu/cahaya benar? aksi terbaca tanpa teks? ada teks liar? Satu saja gagal = perbaiki arahan lalu ulang, maksimal 2 kali, sisanya laporkan ke Founder.

Jika tidak bisa menjalankan script, katakan terus terang; jangan mengaku lolos check.
