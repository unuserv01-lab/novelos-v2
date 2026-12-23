# Laporan Rias — Visual QA Gate (21 Desember 2026)

Status gate produksi: **FAIL / PENDING — rendering ditahan**. Tidak ada render, compose_video, revisi video definisi manusia, penimpaan aset lama, atau publikasi dalam mandat ini. Biaya tambahan Rp0.

## Instalasi dan unit test
- Paket `rias-visual-qa.zip` dipasang sebagai modul independen di `workspace/production/novelos-visual-qa/rias-visual-qa/`.
- README.md dan TESTS.txt dibaca. Pillow lokal 10.2.0 memenuhi `Pillow>=10`; tidak ada instalasi jaringan.
- `python3 -m unittest -v`: **7/7 PASS** (gap, gate, license, outputs, quote, repeat, subtitle).
- Demo bawaan: status **PENDING**, exit 2, sesuai README (review manusia belum ada).

## Adapter terhadap NovelOS aktual
- Source aktual diperiksa di clone lokal NovelOS: `novelos/libs/media/video.py`, `novelos/rooms/explainer/assemble.py`, `novelos/rooms/manhwa/quality.py`, `pyproject.toml`.
- `adapter.from_clips` dieksekusi terhadap NovelOS aktual dengan dua ShotClip uji (3s crossfade + 4s): total 6,5s; shot 0,0–3,0 dan 2,5–6,5; SRT staging baru tertulis. Adapter cocok dengan `_timeline` dan `build_srt` aktual.
- Catatan integrasi: `build_srt` membagi cue secara merata di dalam clip, bukan alignment ucapan. Gate eksternal harus dipasang sebelum `compose_video` di explainer/manhwa; paket ini belum mengubah source NovelOS.

## QA atas data produksi yang sudah tersedia
Manifest dibangun dari aset lama tanpa menghasilkan ulang gambar: 217 beat/kalimat-unit, 164 gambar unik (86 pool D, 131 beat pool R), naskah final v12, SRT v12, manifest kredit D/R, timeline beats/meta v12, dan inventaris 10 kutipan dari naskah terkunci + overlay aktual `quotes.ass`.
- Hasil `qa.py`: **FAIL**, exit 2.
- FAIL: `VIDEO_GAP` 1 (timeline beat tidak menutup thumbnail/jeda/montase/akhir secara utuh), `QUOTE_EVIDENCE` 2 (overlay Ibnu Arabi dan Thomas Hobbes tidak ada di `quotes.ass` aktual).
- PENDING: `HUMAN_SEMANTIC` 217 — belum ada keputusan manusia per kartu; kemiripan kata/skor pemetaan tidak dianggap bukti kecocokan semantik dan persetujuan tidak dikarang.
- WARN: `SUBTITLE_READABILITY` 299, `LONG_SHOT` 97 terhadap ambang pilot 1–8 detik.
- Lisensi/provenance metadata 164 aset lolos kebijakan PD/CC0/CC BY pada manifest yang tersedia; ini gate metadata, bukan verifikasi hukum ulang terhadap sumber asli.

## Alignment narasi
Durasi scene berasal dari MP3 per scene aktual, tetapi timestamp kalimat/beat di dalam scene v12 masih proporsional per kata (catatan jujur LAPORAN-V12), bukan forced alignment. Tidak ada data alignment per kalimat dan tidak ada ASR lokal terpasang. Karena itu pemetaan per kalimat dinyatakan **belum terverifikasi alignment**; kebutuhan integrasi berikutnya adalah ekspor alignment aktual dari TTS/ASR sebelum gate bisa PASS.

## Keluaran untuk Founder
- HTML mobile: `report-v12-2026-12-21/index.html`
- Contact sheet: `report-v12-2026-12-21/contact-001.jpg` sampai `contact-010.jpg`
- Report JSON: `report-v12-2026-12-21/report.json`
- Manifest QA: `workspace/production/visual-qa-manifest-definisi-manusia-v12.json`

## Kebutuhan integrasi
1. Ekspor alignment narasi per kalimat aktual (bukan proporsional kata) ke manifest.
2. Timeline shot lengkap termasuk title, jeda, montase, endcard agar tidak ada VIDEO_GAP, atau definisikan rentang QA hanya narasi secara eksplisit.
3. Overlay kutipan Ibnu Arabi dan Hobbes harus ada dan terverifikasi, atau inventaris quote dinyatakan tidak exhaustive dan gate tetap FAIL.
4. Review manusia per hash kartu di reviews.json; tanpa itu status tetap PENDING.
5. Pasang pemanggilan gate sebelum compose_video pada branch integrasi NovelOS terpisah, dengan SRT staging baru; jangan render bila FAIL/PENDING.
