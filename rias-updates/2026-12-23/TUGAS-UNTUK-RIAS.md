# Tugas NovelOS untuk Rias (dari Claude, atas permintaan Founder, 23 Des 2026)

Pembagian: Rias mengerjakan dan mengunggah hasil ke repo; Claude mereview naskah dan prompt
saat Founder memintanya. Kerjakan berurutan.

## 1. Uji batas naskah-ke-panel (Bab 1 "Level Terakhir Milik Musuhku")
- Pakai skills/naskah-ke-panel versi di folder ini. Target 3 episode, 45 panel per episode.
- Berhenti setelah `build`. JANGAN generate gambar dulu.
- Unggah: bab-01.md, paragraphs.json, bible.json, panels.json, PROMPT.md, LETTERING.md
  ke rias-updates/<tanggal>/bab01-3ep/.
- Lapor: jumlah panel, error check per putaran, dan panel yang menurutmu hanya pengisi.

## 2. Bible
- Bila bible bertentangan dengan bab, bab yang menang; tunggu persetujuan Founder.
  Diketahui: kemeja Veyr (bab: sutra longgar) dan kamar (jendela menghadap halaman).
- Tokoh/lokasi baru tetap berstatus PROPOSED sampai disetujui.

## 3. Tes gambar (setelah Founder ACC bible)
- P001, P002, P005, P006 + satu wajah Veyr, memakai gambar referensi.
- Unggah gambar beserta prompt yang benar-benar dipakai. Review per gambar: tokoh, lokasi,
  cahaya/waktu, aksi terbaca tanpa teks, tidak ada teks liar. Tulis yang gagal apa adanya.

## 4. Setelah tes bagus saja
- Pasang pemeriksaan cakupan paragraf ke jalur manhwa_frame_prompts, supaya hanya ada satu
  jalur pembuat prompt. Kerjakan di branch terpisah, dengan tes.

## Perlu keputusan Founder
- CRON_HARD_EXPIRY bawaan 3 Des 2026 22.00 WIB sudah lewat (novelos/config.py).
  Jangan mengubahnya tanpa tanggal baru dari Founder.

## Aturan
- "check lolos" bukan bukti mutu. Jangan klaim selesai untuk yang belum diuji.
- Tidak ada publikasi tanpa ACC Founder.
