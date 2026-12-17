# Ruang Puisi — Writer Puisi v2 (Tahap 1)

Spek: `workspace/user/files/Writer_Puisi_v2_-_Spesifikasi.txt` (Claude, 8 Des 2026).
Perintah uji: `workspace/user/files/Perintah_Muse_-_Uji_Writer_v2.txt` (Tahap 1).

## Inti spesifikasi (yang Muse pahami)
- Diagnosis draf lama (DeepSeek, 120 puisi): "Juwita" 109/120 (asli 3/26), "Tuhan" 108/120 (asli 0/26), konsep dijelaskan langkah demi langkah lalu ditutup moral cinta, tanpa humor/kekasaran/belokan.
- Prinsip: tiru sikap dan kontras, bukan token. Setiap penanda punya BATAS ATAS (1,5 x laju asli) dan diukur skrip. Aturan terpenting di AKHIR prompt.
- Yang dilakukan Achmad Rival: pemadatan (bait 4 baris), belokan di 2 baris terakhir, tabrakan sakral x tubuh, sains sebagai argumen (bukan mengajar), humor getir/kekasaran, retorika (pertanyaan, hedge, sapaan berganti).
- Yang jangan: "Tuhan" generik (0/26), menjelaskan konsep langkah demi langkah, alamat yang sama tiap puisi, "pelan" (0 di korpus asli).
- Batas per-6-puisi: "Juwita" maks 1, "Tuhan" 0, hujan/senja/"malam ini" gabungan maks 1, "Kau tahu" maks 1/8, "Maka" maks 1/3, "pelan" maks 1/10, panjang maks 25 baris (median target 12-18).
- Wajib per puisi: belokan di 2 baris terakhir, 1 detail konkret tak puitis, tabrakan nada di 60-90% puisi, 1 SUDUT berbeda per puisi.
- Kolam contoh (16): #2, #3, #4, #5, #7, #9, #11, #12, #13, #15, #16, #17, #18, #20, #23, #25.
- HOLD-OUT (8) — TIDAK BOLEH PERNAH masuk prompt Writer: #6, #10, #14, #19, #21, #22, #24, #26. Dipakai hanya sebagai kontrol "asli" saat uji buta.
- Dikecualikan (bukan puisi): #1, #8.

## Tahap 1 (berurutan, dari Perintah Uji)
1-1. Bangun alat ukur (skrip laju per 1.000 kata + batas.md; reproduksi angka diagnosis).
1-2. Bangun Writer v2 persis bagian 8 spek (rakitan prompt, seed dicatat, prompt tersimpan).
1-3. Bekukan protokol uji (protokol-uji-puisi.md + sha256 di jejak-langkah.md): lengan K (8 hold-out), A (8 draf lama), B (8 Writer v2, 3 kandidat per topik, terbaik dipilih SKRIP). Ambang beku: skor rata-rata B >= A + 1,0 dan semua puisi B dalam batas.md. Tuan baca 24 puisi tanpa label.
1-4. Jalankan (lengan B; revisi bertarget maks 1 putaran, hanya pelanggaran batas.md).
1-5. Verifikator terpisah (PASS/FAIL: hold-out, angka dihitung ulang, pemilihan skrip, protokol tak berubah, tanpa "Tuhan" generik).
1-6. Paket untuk Tuan: BACA-BUTA-TUAN.md, KUNCI-JANGAN-DIBUKA.md terpisah, LAPORAN-1-HALAMAN.md.

Jika gagal: lapor gagal dengan analisis per puisi. JANGAN mengulang sampai lulus. Berhenti, tunggu Tuan.

Status: BELUM dijalankan (8 Des 2026 10:31 WIB). Menunggu perintah Tuan.
