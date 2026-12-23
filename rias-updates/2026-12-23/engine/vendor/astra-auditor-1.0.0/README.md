# Astra Auditor Lokal 1.0.0

Auditor heuristik prosa Indonesia untuk penulis dan editor Rivalisme. Berjalan di komputer sendiri dengan pustaka standar Python. Tidak memakai internet, layanan AI, akun, API key, telemetri, atau unduhan model.

**Skor 1 berarti sangat khas, skor 10 sangat generik menurut indikator yang diukur.** Skor ini tidak membuktikan apakah AI atau manusia menulis sebuah teks. Alat tidak menggantikan pembacaan editorial. Motif, jargon genre, repetisi yang disengaja, dan dialog wajib dapat terhitung sebagai pola generik.

## Mulai dalam satu perintah

1. Ekstrak seluruh ZIP ke folder yang bisa ditulis. Pertahankan berkas Python dan konfigurasi dalam satu folder.
2. Gunakan Python 3.9 atau lebih baru. Python harus sudah terpasang di komputer. Tidak perlu pip, lingkungan virtual, maupun paket tambahan. Buka Terminal, PowerShell, atau Command Prompt di folder yang memuat astra.py.
3. Jalankan perintah berikut. Ganti path dalam tanda petik dengan lokasi naskah Anda.

```sh
python astra.py "naskah.zip"
```

Di Windows, gunakan `py -3` jika perintah `python` tidak dikenali. Di macOS atau Linux, biasanya gunakan `python3`. Tanpa argumen, `python astra.py` meminta lokasi naskah lewat terminal interaktif.

Lokasi laporan dicetak setelah audit. Buka **laporan.html** dengan peramban biasa secara offline. Untuk langsung melihat contoh tanpa menjalankan kode, buka [laporan v2](contoh/v2/laporan.html). ZIP novel asli tidak disertakan. Laporan memuat kutipan naskah, jadi perlakukan hasilnya sebagai dokumen privat.

## Contoh

Jalankan salah satu baris. Opsi -o memilih folder keluaran. Tanpa -o, alat membuat folder hasil-astra dengan penanda waktu di direktori kerja. Alat menolak menimpa empat nama keluaran yang sudah ada. Pilih folder baru untuk pengujian berikutnya.

```sh
python astra.py "Folder Novel" -o "hasil-folder"
python astra.py "paket-astra-novel-30-bab-v2.zip" -o "hasil-v2"
python astra.py "bab-07.md" -o "hasil-bab7"
python astra.py "Novel Lengkap.txt" -o "hasil-lengkap"
python astra.py "Novel dengan banyak subfolder" --satu-novel
python astra.py "cerita.md" --tanpa-pisah
python astra.py --help
```

Contoh path penuh dengan spasi di Windows dan macOS atau Linux

```text
py -3 astra.py "D:\Novel Saya\kumpulan.zip" -o "D:\Hasil Astra\putaran-1"
python3 astra.py "$HOME/Novel Saya/kumpulan.zip"
```

## Menyiapkan masukan

- Gunakan TXT atau Markdown (.md) dengan UTF-8, UTF-8 dengan BOM, atau UTF-16 dengan BOM. Simpan ulang ke UTF-8 jika ada peringatan pembacaan. ZIP dibaca langsung tanpa diekstrak. ZIP bersandi tidak didukung.
- Untuk banyak novel, gunakan satu folder per judul, misalnya `Paket/Laut/bab-01.md`, `Paket/Laut/bab-02.md` dan `Paket/Hujan/bab-01.md`. Setiap direktori induk yang memuat bab dihitung sebagai satu novel. Berkas lepas di akar menjadi satu kelompok. Gunakan `--satu-novel` jika subfolder hanya memisahkan bagian novel yang sama. Urutan berkas mengikuti angka pada nama, sehingga bab 2 dibaca sebelum bab 10. Awali prolog dengan 00 jika perlu.
- Satu berkas dianggap satu bab, kecuali terdapat beberapa judul bab pada baris tersendiri seperti `# Bab 1 — Gerbang`, `BAB II` atau `Chapter 3`. Teks isi sebelum judul pertama dapat menjadi bagian pembuka. Gunakan `--tanpa-pisah` untuk menonaktifkan pemisahan. Judul baku, heading Markdown, blok kode berpagar, baris pemisah dan baris kosong tidak masuk hitungan kata. Nomor baris asli tetap dipertahankan.
- Secara bawaan, berkas pendukung seperti LEDGER, AUDIT, README, PROMPT, sinopsis, dan catatan dilewati. Dalam direktori yang mempunyai nama bab baku, berkas lain yang namanya tidak menyerupai bab juga dilewati. Tinjau daftar berkas yang dilewati dan peringatan dalam laporan. `--semua` mengikutkan semua TXT/MD biasa, termasuk ledger. Gunakan hanya jika folder sudah bersih. Satu berkas yang ditunjuk langsung tetap diproses. Folder tersembunyi, arsip di dalam arsip, dan tautan simbolis dalam folder tidak diikuti.
- Batas praktis per audit adalah 6 MiB per berkas, 12 MiB teks total, 600.000 kata isi, 1.500 bab dan 150.000 karakter per baris. Pecah proyek besar agar penggunaan memori wajar. Gunakan satu paragraf per baris untuk pola yang bergantung pada baris.
- Kode keluar 0 berarti audit selesai, 1 berarti laporan perlu diperiksa karena ada peringatan, 2 berarti audit gagal atau opsi salah. Periksa pesan di terminal sebelum menyimpulkan hasilnya.

## Membaca hasil

| Berkas | Isi |
|---|---|
| laporan.html | Skor, tabel tiap bab, pola lintas novel dan lintas bab, pencarian kutipan, filter aspek, dan rincian perhitungan. HTML berisi gaya serta skrip lokal. Jika JavaScript dinonaktifkan, buka kelompok bukti secara manual. |
| audit.json | Data terstruktur, pengaturan, metrik, skor, sampel bukti, dan daftar berkas yang dilewati. |
| skor.csv | Satu baris per paket, novel, dan bab. Kolom skor memakai titik desimal dan pemisah koma. |
| bukti.csv | Satu baris per cuplikan. Nomor id menyatukan beberapa bukti untuk satu catatan. Gunakan JSON untuk nilai asli jika spreadsheet menafsirkan awal teks sebagai rumus. |

Pilih aspek di bagian **Bukti dari naskah** atau cari nama dan kata seperti `besok`. Filter tidak mengubah skor. **Periksa** menandai calon masalah. **Indikasi** menunjukkan pola yang mungkin disengaja. **Konteks** memberi bukti penyeimbang, seperti pilihan yang diikuti risiko. Satu cuplikan bisa mendukung beberapa catatan. Jumlah catatan bukan jumlah kesalahan.

Setiap catatan menyertakan irisan persis dari satu baris, path relatif, nomor baris serta kolom awal cuplikan yang dimulai dari 1. Kolom dihitung menurut karakter Unicode, bukan lebar tab visual. Angka di samping kelompok menunjukkan jumlah kejadian atau unit sesuai keterangannya. Bukti yang ditampilkan merupakan sampel. Cari semua lokasi melalui berkas sumber jika jumlah kemunculan lebih besar dari sampel. Nomor bab lintas berkas mengikuti urutan di tabel.

## Delapan aspek dan keterbatasan

| Aspek | Sinyal yang dipakai |
|---|---|
| 1. Diksi dan identitas bahasa | Rasio kosakata unik per potongan sekitar 100 kata, frasa berulang, dan ungkapan kamus. Tema dan kata dominan ditampilkan untuk diperiksa tanpa penalti langsung. |
| 2. Ritme dan variasi kalimat | Variasi panjang, dominasi kalimat pendek, sedang atau panjang, tiga awalan beruntun, pola seperti “Dulu … Sekarang …”. Titik singkatan dan dialog bisa menyesatkan pemisah kalimat. |
| 3. Dialog dan perbedaan suara | Pengulangan ucapan, kemiripan kata fungsi dan panjang dialog, serta kandidat benturan nama. Atribusi menggunakan penanda eksplisit seperti “kata Raka”, “tanya Liora” dan “kataku”. Indeks suara memakai 80% kemiripan kosinus frekuensi penanda dan 20% rasio panjang ucapan. Tanpa sampel cukup, perbandingan tidak tersedia. Nama tempat, sapaan dan marga bisa disangka nama tokoh. |
| 4. Struktur dan formula bab | Pembuka, baris panel, paparan aturan dan urutan pemicu seperti ujian lalu hasil. Urutan kata belum membuktikan struktur dramatik yang sama. |
| 5. Motivasi dan perkembangan karakter | Tekad eksplisit, pilihan diikuti risiko dalam enam baris, dan nama yang muncul dekat pilihan atau risiko lintas bab. Alat tidak membuktikan sebab-akibat, perubahan batin, atau siapa yang menanggung risiko. |
| 6. Premis dan worldbuilding | Kepadatan istilah genre dibanding ragam benda serta praktik konkret. Tidak ada pembandingan dengan buku lain di luar masukan. Kamus lebih cocok untuk fiksi Indonesia, fantasi dan LitRPG. |
| 7. Penjelasan berlebihan | Penanda simpulan sesudah aksi atau ucapan, gema kosakata antarkalimat, dan blok aturan panjang. Uji dengan membaca ulang tanpa simpulan. Alat tidak mengetahui apakah adegan sudah berhasil secara emosional. |
| 8. Variasi penutup dan cliffhanger | Jendela kata terakhir, penanda besok, bahaya, tenggat, agenda, notifikasi dan perpindahan tempat. Satu bab dapat memuat beberapa penanda. |

Rumus skor bab untuk setiap aspek adalah `5 + dukungan × (9 × sinyal − 4)`. Sinyal dalam rentang 0–1 menggabungkan indikator di atas. Dukungan berawal dari `jumlah kata alfabetis / (jumlah kata alfabetis + kata_penstabil)` dan dikurangi jika pengamatan terbatas. Dukungan 0 memberi skor netral 5. Ini ukuran kecukupan sampel, bukan probabilitas. Koefisien lengkap ada di fungsi chapter dalam mesin.py. Skor disimpan sampai dua desimal untuk reproduksi, tanpa jaminan presisi editorial setara.

Setiap bab mempunyai suara yang sama dalam rata-rata novel. Setiap novel mempunyai bobot yang sama dalam rata-rata paket. Fungsi aggregate memperhitungkan pengulangan lintas unit, kemiripan suara berdasarkan gabungan dialog novel, serta benturan nama lintas novel. Koreksi terlihat pada bagian **Perhitungan skor** dan metrik penyesuaian di JSON. Hasil per aspek dibatasi 1–10. Total adalah rata-rata tertimbang delapan aspek. Gunakan konfigurasi dan susunan novel yang sama untuk membandingkan versi.

## Mengubah bobot dan ambang

Salin `konfigurasi.json` menjadi `setelan-saya.json`. Ubah angka di salinan menggunakan editor teks lalu jalankan

```sh
python astra.py "naskah.zip" -c "setelan-saya.json" -o "uji-setelan"
```

Pertahankan semua kunci JSON, tanda kutip ganda, dan titik desimal. Tanpa komentar atau koma di akhir daftar. Pengaturan bawaan dibaca dari konfigurasi.json di samping astra.py.

- Dalam `bobot`, ubah nilai “Dialog dan perbedaan suara” dari 1 ke 2 untuk menggandakan pengaruhnya terhadap total. Nilai 0 mengeluarkan aspek dari total, tetapi skor aspek tetap ditampilkan. Minimal satu bobot harus positif.
- Dalam `ambang`, gunakan tabel berikut. Beberapa ambang mengatur tampilan bukti saja.

| Kunci | Bawaan | Pengaruh |
|---|---:|---|
| jendela_akhir | 80 | Jumlah kata dari akhir bab, 5–500. |
| panjang_frasa | 4 | Panjang urutan token berdekatan dalam satu baris, 2–10. |
| ulang_frasa | 3 | Frekuensi minimum frasa di satu bab, 2–50. |
| ulang_bab | 2 | Minimal bab untuk pola bersama, 2–100. Lintas novel memakai sekurangnya dua novel. |
| tema_min, tema_per_1000 | 5, 4 | Syarat minimum frekuensi dan kepadatan untuk menyoroti kata. Penghitung tema tetap ditampilkan. |
| dialog_min | 3 | Minimum ucapan beratribusi per tokoh, 2–100. Minimal empat kata penanda juga diperlukan. |
| kemiripan_suara | 0.76 | Batas 0–1 untuk menampilkan kandidat pasangan. Skor memakai kemiripan kontinu. |
| nama_min | 3 | Ambang awal kandidat nama di satu novel. Nama mapan juga dicari pada novel lain walau hanya muncul sekali. |
| panjang_blok_aturan | 80 | Kata minimum dalam satu baris yang memiliki tiga atau lebih pemicu aturan. |
| jarak_penjelasan | 2 | Jarak antarkalimat, 0–5. Nol masih mengizinkan simpulan dalam kalimat yang sama. |
| kata_penstabil | 250 | Angka lebih besar menarik skor bab pendek mendekati 5. |
| batas_contoh, batas_kelompok | 4, 8 | Jumlah contoh per catatan dan batas kelompok teratas pada daftar yang diringkas. |

Daftar `tema` mencocokkan penggalan kata tanpa membedakan kapital. Contohnya `catat` mencakup mencatat, catatan, dan tercatat. Satu token dihitung sekali per tema yang cocok. Ini tidak melakukan analisis morfologi. Tambahkan kata tunggal ke `nama_tambahan`, `abaikan_nama`, `abaikan_kata`, `istilah_genre_tambahan`, dan `detail_dunia_tambahan`. Untuk nama majemuk gunakan token pembeda. Daftar `klise_tambahan` juga menerima frasa harfiah. Contoh satu pengaturan adalah `"abaikan_nama": ["Dermaga", "Majelis"]`.

## Uji yang dapat diulang

Jalankan tes mandiri tanpa naskah pengguna dari direktori ini

```sh
python -m unittest discover -s tests -v
```

Untuk menghasilkan ulang contoh, gunakan ZIP v2 asli dengan konfigurasi bawaan. Laporan dibuat dengan pustaka standar saja. Skor alat pada v2 adalah **4,66/10**. Selisih +0,66 dari penilaian editorial 4/10 wajar untuk indikator permukaan. Dialog yang harus berulang dalam cerita dan istilah permainan dapat menambah skor. Kritik psikologis yang tersirat bisa terlewat. Kalibrasi memakai naskah yang sudah dikenal, sehingga hasil ini tidak mengukur akurasi pada naskah lain.

Pengujian langsung dilakukan pada Linux dengan Python 3.12 dan 3.13. Kode menggunakan fungsi lintas platform Python. Windows dan macOS belum diuji langsung. Keluaran contoh tidak memuat keseluruhan berkas asli.
