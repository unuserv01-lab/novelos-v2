# Hasil verifikasi · 22 Desember 2026

Pengujian dijalankan di Linux dengan Node 24.24.0, npm 11.21.3 dan Chromium headless. Pemeriksaan diulang dari direktori bersih dengan package-lock.json. Rincian lingkungan lokal, token dan data proyek pengguna tidak dibutuhkan oleh tes.

| Pemeriksaan | Hasil |
| --- | --- |
| npm ci | Berhasil di direktori kosong yang diisi berkas proyek tanpa node_modules |
| npm test | 18 lulus, 0 gagal, 0 dilewati. Termasuk pengujian API nyata di loopback dan gateway HTTP tiruan |
| npm run examples | Enam panel. Audit awal 75,2 dengan 3 temuan. Audit sesudah revisi 100 dengan 0 temuan |
| npm run typecheck | TypeScript strict lulus |
| npm run build | Satu HTML mandiri, aset dan dependensi antarmuka tertanam |
| npm run test:browser | Lulus pada mode server dan file mandiri. Kode ada di scripts/browser.ts |
| Pengujian server dev | Vite melayani editor lewat Node dan lolos alur interaksi browser |

## Cakupan uji alur

1. Muat enam panel, periksa tiga temuan, terapkan dua perubahan dengan persetujuan dan satu perbaikan jarak.
2. Setujui seluruh panel, unduh ZIP dan baca enam PNG dari ZIP. Lebar 1080 px. Tinggi 1176, 1176, 1144, 1240, 760, 1440 px sesuai gutter terkoreksi.
3. Muat ulang IndexedDB, simpan snapshot server untuk mode HTTP, geser balon dan verifikasi persetujuan panel terpengaruh gugur, lalu urungkan.
4. Duplikasi, hapus, pecah, gabung, tambah panel dan beri komentar. Ganti gambar, gambar zona wajah, simpan anotasi dan tolak panel.
5. Buat draf dari scene. Ubah viewport ke 390 × 844 dan periksa navigasi daftar, kanvas, inspektur dan lebar dokumen. Ini simulasi lebar seluler di Chromium.

## Cara membaca hasil

Data contoh memuat kesalahan yang diketahui. Skor tinggi setelah perbaikan hanya memverifikasi aturan pada data tersebut. Belum ada uji akurasi model vision, performa Flow, episode produksi panjang, uji fisik iOS/Android, Safari atau Firefox, beban banyak pengguna, ataupun klaim dampak bisnis.

Vite dapat memberi peringatan dari direktif komponen React milik paket ikon serta anotasi optimasi Zod saat bundling. Peringatan tersebut tidak menggagalkan build dan kedua bentuk aplikasi lulus uji Chromium. Ukuran teks aktual tetap tergantung font peramban, sehingga ekspor mengukur ulang teks.
