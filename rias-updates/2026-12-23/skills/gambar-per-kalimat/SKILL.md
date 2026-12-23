---
name: gambar-per-kalimat
description: "Pasangkan narasi per kalimat dengan gambar sumber terbuka atau kartu editorial, lacak hak pakai, buktikan timing audio, dan nilai hasil secara buta. Gunakan untuk permintaan gambar per kalimat, ilustrasi SRT, storyboard naskah, koreksi mismatch visual, nameplate tokoh dan pemeriksaan render video esai seperti Kebebasan. Lewati permintaan satu gambar lepas, transkripsi saja, atau terjemahan saja."
---

# Gambar per Kalimat

Kerjakan sampai ada pemetaan per ID dan daftar hambatan yang dapat diuji. Gunakan bahasa pemilik proyek. Jalankan lokal Rp0. Pertahankan sumber awal tanpa menimpa. Pisahkan bahan proyek dari distribusi terbuka. Hindari mengirim naskah, suara dan potongan video ke layanan luar. Cari dengan frasa singkat generik. Jangan jalankan kode asing yang belum disetujui.

## Tetapkan cakupan

1. Catat versi, hash, tujuan dan jumlah ID. Minta naskah final atau pecah teks yang tersedia menurut kalimat, pertahankan singkatan, desimal, kutipan, jeda dan konteks. Satukan potongan SRT satu kalimat. Simpan relasi banyak cue ke satu ID. Tandai arahan produksi, slogan yang dihapus dan ID hilang di luar audio. Jangan geser nomor lama. Buat ID baru untuk sisipan.
2. Siapkan CSV aktif dengan `sentence_id,text,names` dalam urutan suara. Pakai ejaan yang terdengar, pisahkan semua kemunculan dengan | dan isi tanda minus jika nihil. Bedakan nama orang dengan judul konsep. Catat revisi dan sumber dari setiap baris. Gunakan audio final, gambar asli, manifest, SRT, video dan laporan audit bila tersedia. Dengan bukti parsial, tetap buat rencana dan karya lokal yang dapat dibuat. Tahan status produksi yang belum terbukti.
3. Jika ada audit lama, urutkan P0 lalu P1 lalu P2. Pertahankan verdict historis. Bandingkan teks dengan `reconcile` untuk rencana yang kompatibel. Jangan salin waktu, putusan atau kecocokan ke versi baru. Baca [profil Rivalisme](references/rivalisme.md) untuk Kebebasan dan koreksi atas draft Rias.

## Kerjakan setiap kalimat

1. Baca satu kalimat di kedua sisi. Tulis siapa, tindakan, objek, relasi, negasi dan titik balik. Sebutkan ciri yang wajib terlihat, risiko salah tafsir serta gambar yang dilarang. Pisahkan klausa bila satu gambar akan memberi arti terbalik. Gunakan satu ID induk dan rinci subcue berurutan di instruksi sunting.
2. Cari dengan gabungan objek + verba + zaman dalam Indonesia dan Inggris, tambah judul karya asli atau istilah sejarah. Ikuti [sumber dan lisensi](references/hak.md). Buka halaman item dan piksel asli. Bandingkan minimal tiga kandidat berbeda untuk setiap baris lemah. Simpan ID, sumber, deskripsi piksel atau desain, lisensi, alasan terima/tolak dan bukti. Jika arsip kurang, buat alternatif orisinal nyata hingga tiga desain dapat dibandingkan. Jangan hitung tiga crop satu file atau tiga kueri sebagai kandidat. Jika belum tercapai, biarkan terblokir.
3. Periksa 16:9 pada 720p dan 360p. Pastikan wajah, tangan, objek, panah, penyangkalan dan kredit utuh di semua potongan. Pertahankan rasio, pakai bidang kosong untuk arsip tegak. Tutup detail yang mengganggu lewat komposisi tanpa menghapus bukti sumber. Periksa ulang hitam putih. Gunakan cut di perubahan gagasan, tahan fokus sepanjang verba, potong ke detail saat objek disebut. Catat masuk, keluar, durasi dari suara, perpindahan ke kalimat berikut dan perubahan makna saat memakai ulang aset.
4. Nilai **3** bila objek dan tindakan atau relasi tepat terlihat, **2** bila analogi terbaca tanpa penjelasan tambahan, **1** bila hanya suasana, **0** bila bertentangan, identitas salah atau tak berhubungan. Simpan alasan dan bukti. Skor 0–1 memblokir. Untuk 0 cari ulang atau gambar ulang. Untuk 1 beralih ke kartu orisinal. Untuk 2–3 lanjut hanya jika hak, identitas, keterbacaan dan audio juga lolos. Jangan menebak skor saat hanya melihat judul.
5. Gunakan kartu sendiri untuk antarmuka modern rekaan, data perilaku, pembedaan abstrak, nama yang tidak dapat dibuktikan lewat potret dan konteks yang terlalu sensitif. Gambar tindakan secara spesifik, misalnya urutan dua rekomendasi berubah sesudah satu klik. Pakai label singkat sesuai naskah, simbol netral, tanpa logo, slogan, watermark atau kutipan rekaan. Tandai berita rekaan sebagai ilustrasi. Simpan sumber editable dan riwayat hak. Bila isi naskah meragukan, tahan klaim itu.
6. Tampilkan nama tepat pada awal bunyi nama, termasuk pengulangan dan nama sebelum batas bab. Periksa setiap orang dalam daftar. Pisahkan kartu identitas dari ilustrasi konteks. Larang wajah anonim yang bisa terbaca sebagai tokoh. Bedakan parafrase, terjemahan, sumber buku, penulis dan edisi.

## Buktikan hasil

- Gunakan [panduan eksekusi](references/operasi.md) untuk mengukur suara, menulis `job.json`, memeriksa bukti dengan `scripts/cek.py`, mengacak sampel dengan `scripts/buta.py` dan menilai ulang dengan `scripts/rekap.py`. Lakukan `python3 scripts/demo.py` bila perlu contoh lengkap. Jangan menyalin bukti simulasi ke produksi.
- Serahkan CSV/JSON per ID mencakup keadaan lama, wajib terlihat, pengganti, alternatif dan jalur batal. Sertakan aset atau tautan item, register kandidat, manifest kredit, cue absolut beserta hash, instruksi sunting, log kendala, hasil buta dan keputusan gerbang yang benar-benar dijalankan. Lindungi kunci sampai penilai mengunci jawaban.
- Gunakan PROPOSED untuk rancangan, EXPERIMENTAL untuk uji terbatas, VERIFIED hanya untuk bukti yang diperiksa pada revisi persis itu. Bedakan timing UNVERIFIED dan audit PENDING. Laporkan penyebut aktif, pengecualian, temuan negatif, bagian yang belum ditonton dan tindakan berikutnya. Hasil PASS_STRUKTUR hanya menunjukkan konsistensi data. Dapatkan tinjauan manusia dan ACC terpisah. Jangan memublikasikan.
