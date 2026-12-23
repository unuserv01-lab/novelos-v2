# Lock Bible Konten — Writer Konten Rivalisme

Status: EXPERIMENTAL, terpasang 23 Desember 2026 atas perintah Founder.
Sumber template: Bible-Writer-Konten.md buatan Astra (ChatGPT "Template
Bible Konten", https://chatgpt.com/c/6b2b2ebd-7eb4-83e8-aebf-39e64db7f070).
File asli Astra belum terunduh ke workspace; instalasi ini menerapkan
spesifikasi terverifikasi dari laporan konsultasi (3 aturan wajib, 10
bagian, 23 tabel isian). Bila file asli tiba, samakan isinya dan catat
selisihnya, jangan diam-diam mengganti registry.

## Tiga aturan wajib

1. **Bible lock narasi.** Elemen berstatus TERKUNCI adalah kanon. Writer
   dilarang mengubah, menambah, mengurangi, atau menafsirkan ulang isinya
   tanpa persetujuan Founder, pencatatan resmi, versi baru, penguncian
   kembali.
2. **Dilarang mengambil ulang narasi sebelumnya.** Adegan, sudut pandang,
   alur, dialog, hook, rumusan yang pernah dipakai tidak boleh dipakai
   lagi, termasuk lewat daur ulang, terjemahan, parafrase tipis. Satu
   unsur khas yang terulang cukup untuk menolak usulan. Membuka lock
   tidak menghapus riwayat pemakaian.
3. **Registrasi dan verifikasi sebelum menulis.** Setiap narasi baru
   wajib ID unik dan lolos pemeriksaan kebaruan (`cek_narasi.py`).
   Arsip/bukti belum memadai = pekerjaan TAHAN.

## Alur writer konten

1. Baca `REGISTRY-NARASI.md` (narasi terpakai/terkunci) sebelum menulis.
2. Isi kartu usulan di `TEMPLATE-BIBLE-KONTEN.md`: ID, premis, hook,
   skenario pembuka, benturan pertama, penutup, fingerprint unsur khas.
3. Jalankan checker terhadap registry:
   `python3 cek_narasi.py --registry registry.json --kandidat <file.txt>`
   Keputusan: LOLOS / TAHAN / DITOLAK. DITOLAK dan TAHAN tidak boleh
   lanjut ke naskah/audio/render.
4. Narasi LOLOS yang disetujui Founder dicatat ke registry dengan status
   TERKUNCI sebelum produksi; sesudah tayang status TERPAKAI.
5. Formula terlarang Founder ("bukan X, melainkan Y" dan kata
   "melainkan") tetap nol di semua naskah; checker menegakkannya.

## Batas jujur

Checker mengukur tumpang-tindih kata/frasa dan unsur khas terdaftar.
Ia tidak memahami makna penuh: parafrase jauh bisa lolos mesin, jadi
penilaian manusia/Astra tetap gerbang akhir. Skor LOLOS bukan ACC
Founder dan bukan izin publikasi.
