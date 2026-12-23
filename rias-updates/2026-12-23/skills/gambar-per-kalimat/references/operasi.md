# Operasi lokal dan format data

Jalankan dari folder skill memakai Python 3.11+ standar. Siapkan FFmpeg dan ffprobe lokal untuk video serta Audacity untuk menandai suara. Gunakan file baru untuk setiap keluaran. Semua path di JSON relatif ke folder kerja, hash memakai SHA-256 heksadesimal. Simpan berkas UTF-8. Buka CSV sebagai teks tanpa evaluasi rumus. Gunakan keluaran demo untuk memeriksa tipe dan struktur saja.

## Kunci dan ukur

```sh
python3 scripts/demo.py contoh-uji
python3 scripts/cek.py reconcile aktif.csv rencana-250.csv silang.csv
mkdir kerja
ffmpeg -n -i master.mp4 -map 0:a:0 -ac 1 -ar 48000 -c:a pcm_s16le kerja/suara.wav
ffprobe -v error -show_entries stream=index,codec_type,start_time,r_frame_rate,avg_frame_rate -of json master.mp4
python3 scripts/cek.py timing aktif.csv kerja/suara.wav label.txt 25 kerja/cues.csv
```

Lewati reconcile bila tak ada tabel lama. Kolom minimal rencana ialah sentence_id,priority,route,text_sha256. Hitung hash teks UTF-8 sensitif tanda baca dengan spasi beruntun disatukan dan spasi tepi dibuang. SAME hanya kemiripan teks persis. Tinjau CHANGED, NEW, ABSENT dan HOLD secara manual terhadap naskah dan suara.

Gunakan frame rate master CFR yang sebenarnya, termasuk pecahan seperti 30000/1001. Angka 25 hanya contoh. Pastikan stream narasi benar dan titik nol sama. Jika awal audio dan video berbeda, buat salinan kerja yang mengompensasi offset dan verifikasi awal, tengah serta akhir dengan waveform. Konversi VFR ke salinan CFR dan ukur ulang pada salinan itu. Simpan hash dan log konversi. Jangan mengatur durasi dengan jumlah kata.

1. Dengarkan suara dari nol dalam [Audacity](https://manual.audacityteam.org/man/label_tracks.html). Sorot rentang bunyi tiap kalimat termasuk ekor suku kata. Tambah label dengan Ctrl+B, misalnya S001. Beri titik di fonem pertama masing-masing nama dengan label S001#1, S001#2 dan seterusnya. Periksa pelan 0,5× dan normal. Pakai satu track untuk rentang dan satu untuk titik bila perlu. Ekspor mode standar tiga kolom, gabungkan baris tanpa header. Gunakan paling banyak enam angka desimal. Detik awal, detik akhir dan ID dipisahkan tab. Awal sama dengan akhir untuk titik.
2. Simpan CSV aktif seperti contoh berikut. Hindari tumpang tindih antarbaris. Tanda minus menyatakan tak ada nama. Gunakan tanda kutip CSV jika teks berkoma.

```csv
sentence_id,text,names
S001,Ari dan Dita berjalan.,Ari|Dita
S002,Mereka berhenti.,-
```

3. Catat nomor frame dari nol dengan pembulatan ke atas atas onset × fps. Selisih yang diterima dari suara sampai frame pertama kurang dari satu frame. Pada 25 fps, 1,215 s jatuh di frame 31 atau 1,240 s. Simpan potongan WAV sekitar ±0,5 s, tangkapan waveform, tiga frame sebelum/saat/sesudah, PTS, penilai dan tanggal. Di frame sebelumnya nama belum muncul, di target nama terlihat utuh dan di berikutnya bertahan. Jika diulang saat masih tampil, ubah fokus tepat di target. Bedakan orang dan label konsep. Ukur pergeseran cut juga pada versi enkode. Bila bising, ulang bersama pendengar kedua atau tahan.
4. Contoh inspeksi frame 30–32. Gunakan nomor hasil pengukuran sendiri.

```sh
ffmpeg -n -i master.mp4 -vf "select='between(n,30,32)',showinfo" -fps_mode vfr bukti-%02d.png
```

## Kontrak kerja

Jadikan `contoh-uji/job.json` sebagai acuan bentuk. Buat job terpisah di folder kerja berisi hanya data produksi. Gunakan bidang berikut.

- `cycle` 1 atau 2, `fps` string, `script_sha256`, `wav`, `wav_sha256`, `evidence` kamus kunci ke path bukti dan `hashes` kamus path ke hash. Gunakan WAV PCM. Simpan hasil timing sebagai cues.csv. Bukti wajib merekam hash materi yang ditinjau, tanggal, pemeriksa dan keputusan. Dilarang memakai log simulasi.
- `shots` satu entri setiap ID aktif. Tulis `sentence_id,score,must_show,visible,edit,rationale,reviewer,alignment_evidence,timing,identity_checked,name_frames,weak,candidates,assets`. Catat nama pemeriksa, tautan bukti audio, nomor frame aktual sebagai larik angka bulat dalam urutan suara, nilai boolean untuk identitas dan kelemahan, VERIFIED hanya setelah ditinjau. Isikan `reuse_delta` jika berkas sama dipakai kembali.
- Tandai setiap mismatch, ambiguitas, visual yang diubah atau belum diperiksa sebagai weak. Tiap kandidat memuat id, source (HTTPS item atau original/ di log desain), reason serta rincian hak dan hasil inspeksi. Buat tiga kandidat berbeda yang benar-benar diperiksa. Untuk tiap aset terpilih masukkan file, sha256, evidence, evidence_sha256, rights, license, license_url, title, creator, credit, changes, basis, checked_by, checked_on (YYYY-MM-DD), source. Gunakan bidang tambahan untuk detil asal. Simpan ORIGINAL dengan source berawalan original/ dan bukti pembuatan. Untuk BY, salin nilai title, creator, source, license_url dan changes utuh di credit.
- `preview` memerlukan bukti audio_listened, no_formula, credits, no_watermark, names_checked dan v4_locked. Jalankan per bab dengan CSV, cue dan video yang sama titik nolnya. Periksa semua nama dan suara melalui operator. Render internal hanya setelah pemeriksaan itu.
- `full` menambahkan blind_independent, controls_ok, preview_acc, all_chapters dan exceptions_signed. Gabungkan bab yang disetujui dalam preview utuh. Gunakan ID aktif urut dan waktu absolut. Sertakan blind.csv beserta blind_sha256 serta blind dan note per shot sesuai hasil rekap. Catat nihil pengecualian bila semua MATCH.
- `delivery` menambahkan full_acc, full_watched, srt_separate, ident, no_slogan, mono_checked, 720p dan final_blind. Ulangi audit pada master penuh dengan kunci baru. Masukkan hasil buta terbaru, master dan master_sha256 untuk video penuh, nilai spread numerik 0, srt dan srt_sha256. SRT harus memuat kata naskah dalam urutan sama. Periksa durasi, overlap, kredit dan baca layar secara manual. Hash dengan `sha256sum` bila tersedia. Alternatif universal `python3 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" aktif.csv`.

## Gerbang dan audit independen

```sh
python3 scripts/cek.py gate aktif.csv kerja preview
python3 scripts/buta.py aktif.csv kerja/cues.csv preview.mp4 audit1 --controls kontrol.csv
python3 scripts/rekap.py aktif.csv audit1/kunci.csv audit1/penilai/nilai.csv kerja/blind.csv
python3 scripts/cek.py gate aktif.csv kerja full
python3 scripts/cek.py gate aktif.csv kerja delivery
```

Siapkan kontrol.csv dengan header text_id,frame_id. Pilih satu pasangan jelas salah atau lebih per bab dari ID aktif, misalnya ucapan soal sepatu dipasangkan dengan kartu filsuf. Jangan pakai metafora masuk akal. Kunci pemilihan sebelum melihat skor. Berikan hanya folder penilai. Gunakan pembaca independen yang belum melihat peta, versi, prioritas, skor atau solusi. Kunci jawaban di luar folder itu. Larang pengungkapan sumber prediksi. Sampel memakai posisi 10/50/90% setiap rentang. Lihat juga klip anonim untuk gerak, cut dan nama, terutama bila beberapa sampel jatuh dalam satu frame.

Isi verdict MATCH bila subjek dan relasi terbaca, MISMATCH bila salah, AMBIGUOUS bila bukti ganda. Tulis note untuk semua keraguan dan kesalahan. Minta pengamatan bebas sebelum membuka kunci. Jika kontrol salah tidak terdeteksi, batalkan putaran dan ganti penilai. Bandingkan sampel baseline dan kandidat teracak pada teks setara saja. Simpan satu bab yang tidak dipakai menyetel aturan. Keluarkan kontrol dari penyebut. Nol MISMATCH, MATCH lebih dari setengah, pengecualian tertulis disahkan dan cakupan penuh wajib. Dua revisi gagal berarti tahan unit, pulihkan versi aman dan eskalasi.

Kode keluar 0 menunjukkan pemeriksaan yang diprogram berhasil. Kode 2 berarti terblokir. Buang hasil parsial percobaan gagal. Skrip memeriksa struktur, hash dan nilai yang diserahkan. Skrip tidak membuktikan isi gambar, hak, keaslian persetujuan, kebenaran transkripsi, identitas, atau kelengkapan penyebutan nama. Uji sendiri semuanya. Baca [dokumentasi FFmpeg](https://ffmpeg.org/ffmpeg.html) jika perlu mengubah pilihan stream.
