# Laporan Perbandingan r1b — Pilot SEBELUM vs SESUDAH ronde perbaikan fix1

8 Des 2026, diperintahkan Tuan ~15:01 WIB ("Perbaiki itu Muse, habis itu kamu catat dan bandingkan dengan sebelumnya. Kasih laporannya ke aku setelahnya."). Fase TEST saja — antologi 120 TIDAK ditulis ulang.

## Ringkasan verdict

- **Sebelum fix1:** pilot gate FAIL (W2, 15 pelanggaran).
- **Sesudah fix1:** pilot gate MASIH FAIL (W2, 9 pelanggaran) — semua yang masuk lingkup fix1 teratasi; sisa 1 pasangan laten (#14/#15 "dan") di luar lingkup.
- **Gate package TIDAK dibangun. Antologi 120 TIDAK ditulis ulang.**

## Tabel perbandingan (metrik yang sama, sebelum vs sesudah)

| # | Metrik | SEBELUM fix1 — `selection-v2-pilot.json` (8 Des 14:55, sha `e9fab8b1…`) | SESUDAH fix1 — `selection-v2-fix1.json` (8 Des 15:17, sha `4bb9b828…`) | Berubah? |
|---|---|---|---|---|
| 1 | W2 — selector internal | **FAIL (15)** — 12 C3a + 3 C3b | **FAIL (9)** — 9 C3a + 0 C3b | Turun 6 |
| 2 | W2 — cek-jendela mandiri | **FAIL (18)** — berbeda dari internal karena bug artefak | **FAIL (9)** — identik dengan internal | Sepakat kini |
| 3 | C3a kata pertama baris terakhir unik / jendela 10 | **FAIL** — "dan" di #1, #3, #4, #5, #15, #24, #32 (7×); "supaya" di #27, #34 (2×); di #3, #4, #5, #24, #32, #34 SEMUA kandidat melanggar | **FAIL** — 1 pasangan: **#14 + #15, "dan"** (9 entri jendela, pasangan yang sama di semua jendela yang memuat keduanya) | Sisa 1 pasangan |
| 4 | C3b kata pertama baris terakhir ≠ kata pertama sendiri | **FAIL (3 puisi)** — #7, #11, #18 | **PASS (0 puisi)** | Beres |
| 5 | Pelanggaran keras total | **3** (semua C3b) | **0** | Beres |
| 6 | Distinctive vs anggaran | PASS — 0 / 4.168 kata = 0,0/1000 (anggaran ≤35) | PASS — 0 / 4.053 kata = 0,0/1000 (anggaran ≤35) | Tidak berubah |
| 7 | C1 "Aku"-opener vs cap | PASS — 0/34 (cap 5) | PASS — 0/34 (cap 5) | Tidak berubah |
| 8 | C2 tiga kata pembuka unik / jendela 10 (W1) | PASS — 0 pelanggaran, 25 jendela | PASS — 0 pelanggaran, 25 jendela | Tidak berubah |
| 9 | C4 frasa contoh bocor (W3) | PASS — 0 | PASS — 0 | Tidak berubah |
| 10 | C5 4-gram penutup bersama / jendela 10 | PASS — 0 shared | PASS — 0 shared | Tidak berubah |
| 11 | 5-gram vs 26 puisi asli | PASS — 0 hit | PASS — 0 hit | Tidak berubah |
| 12 | Juri belokan pada seleksi | PASS 34/34, high 34/34 | PASS 34/34, all high | Tidak berubah |
| 13 | Juri belokan fix1 (baru, 27 kandidat) | — (belum ada) | **26/27 PASS** — 1 FAIL: #7 cand_1 (T1, medium; penutup hanya melanjutkan kebohongan yang sama). **Tidak terpilih**: selector memilih #7 d = cand_2, PASS/high | Baru |
| 14 | Bentuk (form distribution) | bait 4 baris 15, bait bebas 9, prosa-puisi 5, 1-2 kalimat 3, surat/dialog 2 | Sama persis | Tidak berubah |
| 15 | Kandidat terpilih | primer (a) 27/34; b 2; c 5 | primer (a) 22/34; b 1; c 2; **fix1 d 5, e 4** | 9 pick baru |
| 16 | Swap selector | 11 swap; 6 paksa ("SEMUA kandidat melanggar jendela") | 10 swap; **1 paksa** (#15) | Turun |
| 17 | Kata total | 4.168 | 4.053 | −115 |

## Yang membaik (bukti)

1. **Semua 6 puisi C3a lingkup fix1 bersih** — kandidat baru terpilih di #3 (d), #4 (d), #5 (e), #24 (e), #32 (d), #34 (d), masing-masing PASS/high dari juri. (`selection-v2-fix1.json`, `swaps` — swap dari kandidat terbaik lama karena C3a.)
2. **Semua 3 puisi C3b bersih** — #7 (d, cand_2 PASS), #11 (e), #18 (e). #7/#11 ditulis ulang sebagai tepat 2 kalimat (amandemen fix1 §3 — satu-satunya perubahan assignment).
3. **Pelanggaran keras 3 → 0.**
4. **Cek mandiri kini sepakat dengan selector internal (9 = 9)** — bug `load_poems_from_selection` (meta bentuk produksi menimpa bentuk pilot) diperbaiki di amandemen fix1 §7; 6 hit C3b artefak (#3, #6, #13, #17, #26, #29) hilang; 3 pasangan C3a yang dulu terlewat kini tertangkap. (`cek-jendela-v2-fix1.json`.)
5. **Header handling diperbaiki** — skrip kini strip-if-present (`# Konsep` tidak lagi wajib); selector dan cek-jendela dijalankan langsung atas `candidates-v2/` tanpa temp-copy; reproduksi seleksi lama byte-identik (sha `e9fab8b1…`) terverifikasi sebelum seleksi gabungan.
6. **Juri fix1 bekerja** — 26/27 PASS; satu-satunya FAIL (#7 cand_1) tidak terpilih.

## Yang tidak membaik / tetap gagal

1. **W2 masih FAIL — pasangan laten #14/#15 "dan"** (di luar lingkup fix1):
   - #15 Hukum Archimedes (015_a, terpilih paksa): baris terakhir *"dan ternyata yang berat selama ini bukan aku, melainkan timbangannya."* — dan **ketiga** kandidat lamanya menutup "dan ternyata…": 015_b *"…dan ternyata kau belajar berenang di kolam, bukan di sungai bersamaku."*, 015_c *"…dan ternyata kau sudah lama mengunci sumur itu dari luar."* **#15 tidak punya satu pun kandidat yang menutup selain "dan".**
   - #14 Hukum Ohm (014_a, terpilih): prosa-puisi; kalimat terakhir dibuka *"Dan aku, yang sudah lelah mendengar ceritamu, kini membawa lilin dan korek api…"*.
   - Ronde lama menutupi tabrakan ini: #5_a yang lama menutup "dan" sehingga memblokir #14_a di jendela 5–14 (dulu #14 terpilih sebagai c, yang menutup "Sementara…"). Perbaikan #5 (dipilih #5_e) membuka blokir itu — dan menyingkap tabrakan #14/#15. Selector sudah membuktikan tidak ada jalan keluar dalam 129 kandidat yang ada (1 forced breach, 0 alternatif).
2. **Distinctive tetap 0** — pilot tidak memakai satu pun istilah sains distinctive (0/4.053 kata). Bukan kegagalan gerbang (anggaran adalah batas atas), tapi observasi over-koreksi yang sama seperti sebelum fix1: puisi pilot mungkin kurang memakai kosakata sains dibanding korpus asli (10,10/1000).

## Konteks ronde sebelumnya (untuk perbandingan)

- **v2 (buku 120):** FAILED — sains distinctive 11,97/1000 vs batas 10,10; #36 Tangen belokan gagal.
- **r1a (v2r1, SHA `09caf356…`):** selector 39/39 PASS, tapi verifikator independen FAILED — "aku" membuka 30/120 puisi (batas 20); 4 belokan penutup gagal (#16, #44, #58, #73 — semua kandidat lama). File TIDAK dikirim sebagai lolos.
- **r1b pilot (protokol v2, sebelum fix1):** juri belokan 102/102 PASS; gerbang gagal di W2 (15 pelanggaran) — C3a "dan" 7× + "supaya" 2×, C3b #7/#11/#18.

## Yang tersisa + keputusan yang dibutuhkan Tuan

- Gerbang §9 syarat 4 (semua cek skrip PASS pada set blind 24) **belum terpenuhi** — W2 = 9 pelanggaran, semuanya pasangan #14/#15.
- Pilihan: **(a)** ronde perbaikan baru khusus #15 (dan mungkin #14) dengan kandidat baru di bawah amandemen tercatat; **(b)** berhenti di sini; **(c)** keputusan lingkup lain. Tidak ada pelonggaran C3a yang direkomendasikan — ambang 0 pelanggaran beku dan tidak disentuh.
- Tidak ada paket gerbang, tidak ada penulisan ulang antologi. STOP sesuai protokol §13.

## Jejak proses fix1 (ringkas)

- 9 subagen: amandemen+tools (fix1), 3 Writer (27 kandidat d/e/f), juri (STOP — packet builder tidak bisa subset; diperbaiki tools-fix fix1b), tools-fix (fix1b: mode fix1 `nilai-belokan-v2.py`), juri ulang (26/27 PASS), amandemen selector (fix1c: `--judge-fix1`, scan `[a-f]`), selector (reproduksi byte-identik + seleksi gabungan).
- Amandemen: `protokol-beku-v2-amandemen-fix1.md`, `-fix1b.md`, `-fix1c.md`. Freeze: `freeze-hashes-v2.json` 73/73 hash cocok (judgements fix1 tidak dibekukan — judgements pilot juga tidak dibekukan; sha tercatat: pilot `2f8b8204…`, fix1 `d5372be9…`).
- File kunci: `selection-v2-fix1.json` (sha `4bb9b828…`), `selection-v2-fix1-report.md`, `cek-jendela-v2-fix1.json/.md`, `turn-judgements-v2-fix1.json` (27 entri), `turn-judge-packet-v2-fix1.json`, `laporan-perbandingan-r1b.md` (file ini).
- Waktu: 8 Des 2026 ~15:01–15:17 WIB.

---

# Ronde perbaikan fix2 — SEBELUM vs SESUDAH (8 Des 2026 ~15:24–15:38 WIB)

Diperintahkan Tuan ~15:24 WIB (opsi 2): gerbang TETAP 24 puisi buta; kerja tes/perbaikan per batch 10 judul; pengulangan di luar jendela 10 puisi (mis. n vs n+60) secara eksplisit BUKAN pelanggaran. Fase TEST saja — antologi 120 TIDAK ditulis ulang.

## Ringkasan verdict

- **Sebelum fix2:** pilot gate MASIH FAIL (W2, 9 pelanggaran) — satu pasangan laten #14/#15 "dan".
- **Sesudah fix2:** **SEMUA CEK SKRIP PASS** — selector exit 0, W1/W2/W3 PASS (selector internal dan cek-jendela mandiri). **Paket gerbang DIBANGUN** dan menunggu baca-buta Parent. Antologi 120 tetap TIDAK ditulis ulang.

## Tabel perbandingan (metrik yang sama, sebelum vs sesudah)

| # | Metrik | SEBELUM fix2 — `selection-v2-fix1.json` (8 Des 15:17, sha `4bb9b828…`) | SESUDAH fix2 — `selection-v2-fix2.json` (8 Des 15:37, sha `801de083…`) | Berubah? |
|---|---|---|---|---|
| 1 | W2 — selector internal | **FAIL (9)** — 9 C3a + 0 C3b | **PASS (0)** | Beres |
| 2 | W2 — cek-jendela mandiri | **FAIL (9)** — identik dengan internal | **PASS (0)** — 34 puisi, 25 jendela | Beres |
| 3 | C3a kata pertama baris terakhir unik / jendela 10 | **FAIL** — 1 pasangan: #14 + #15, "dan" | **PASS** — 0 pelanggaran | Beres |
| 4 | C3b kata pertama baris terakhir ≠ kata pertama sendiri | PASS (0 puisi) | PASS (0 puisi) | Tidak berubah |
| 5 | Pelanggaran keras total | **0** | **0** | Tidak berubah |
| 6 | Distinctive vs anggaran | PASS — 0 / 4.053 kata = 0,0/1000 (anggaran ≤35) | PASS — 0 / 4.047 kata = 0,0/1000 (anggaran ≤35) | Tidak berubah (tetap 0 — observasi over-koreksi) |
| 7 | C1 "Aku"-opener vs cap | PASS — 0/34 (cap 5) | PASS — 0/34 (cap 5) | Tidak berubah |
| 8 | C2 tiga kata pembuka unik / jendela 10 (W1) | PASS — 0 pelanggaran, 25 jendela | PASS — 0 pelanggaran, 25 jendela | Tidak berubah |
| 9 | C4 frasa contoh bocor (W3) | PASS — 0 | PASS — 0 | Tidak berubah |
| 10 | C5 4-gram penutup bersama / jendela 10 | PASS — 0 shared | PASS — 0 shared | Tidak berubah |
| 11 | 5-gram vs 26 puisi asli | PASS — 0 hit | PASS — 0 hit | Tidak berubah |
| 12 | Juri belokan pada seleksi | PASS 34/34, all high | PASS 34/34, all high | Tidak berubah |
| 13 | Juri belokan fix2 (baru, 6 kandidat) | — (belum ada) | **6/6 PASS** — #14 3× PASS/high; #15 PASS medium / PASS high / PASS medium | Baru |
| 14 | Bentuk (form distribution) | bait 4 baris 15, bait bebas 9, prosa-puisi 5, 1-2 kalimat 3, surat/dialog 2 | Sama persis | Tidak berubah |
| 15 | Kandidat terpilih | primer (a) 22/34; b 1; c 2; fix1 d 5, e 4 | primer (a) 20/34; b 1; c 4; fix1 d 5, e 3; **fix2 g 1** | #15 a→g; knock-on #17, #24, #26, #29 |
| 16 | Swap selector | 10 swap; 1 paksa (#15) | 11 swap; **0 paksa** | Beres |
| 17 | Kata total | 4.053 | 4.047 | −6 |

## Yang membaik (bukti)

1. **Pasangan #14/#15 "dan" terputus** — #15 memilih g (fix2, menutup "kau", juri PASS/high — mengalahkan h/i medium lewat urutan skor §6 langkah 3); #14 tetap a (menutup "dan", tapi pasangannya kini hilang karena #15 tidak lagi menutup "dan"). `selection-v2-fix2.json`: `window_breaches` [] (kosong).
2. **W2 PASS di kedua run** — selector internal W1/W2/W3 PASS dan cek-jendela mandiri W1/W2/W3 PASS (0 pelanggaran).
3. **Knock-on deterministik (skrip, bukan pilihan tangan)** — #15 g menutup "kau" sehingga #24 a ("dan") bebas (#14 "dan" berjarak 10 — tidak berbagi jendela) dan terpilih tanpa swap; #24 a "dan" lalu memblokir #26 a ("dan") → #26 c ("tapi"); #26 c "tapi" lalu memblokir #29 a ("tapi") → #29 c ("namun"). Total perbedaan fix1→fix2: 4 puisi (#15, #17, #24, #26, #29 — #17 a→b juga C3a).
4. **Juri fix2 6/6 PASS** — semua kandidat baru lolos rubrik belokan (4 high, 2 medium); tidak satu pun kandidat baru gagal.
5. **Paket gerbang dibangun dan terverifikasi** — `paket-gerbang-v2.md` (28.816 byte, sha `852b2bdde…`): 24 puisi blind + 10 sequential, 34/34 teks byte-identik dengan kandidat terpilih, 0 metadata per-puisi (tanpa kelas O/T, skor, sufiks, verdict juri). Menunggu baca-buta Parent (protokol v2 §9).

## Yang tidak membaik / tetap jadi catatan

1. **Distinctive tetap 0** — pilot tidak memakai satu pun istilah sains distinctive (0/4.047 kata). Bukan kegagalan gerbang (anggaran adalah batas atas), tapi observasi over-koreksi yang sama seperti sebelum fix1 dan fix2: puisi pilot mungkin kurang memakai kosakata sains dibanding korpus asli (10,10/1000). Patut perhatian Tuan.
2. **Dua teks stale di `pilih-v2.py` (tidak memengaruhi eksekusi)** — komentar di atas `expected_sufs()` dan docstring header masih menyebut 9 sufiks/kandidat untuk puisi fix2, padahal yang benar 6 / `abcghi`. Dicatat di amandemen-fix2d §2; perbaikan teks butuh amandemen bila diinginkan.

## Jejak proses fix2 (ringkas)

- 8 subagen: amandemen+tools fix2 (amandemen, rakit-v2-fix2.py, mode fix2 juri + selector, re-freeze 79/79), 2 Writer paralel (#14 dan #15, 6 kandidat g/h/i), juri buta fix2 (6/6 PASS), selector (STOP exit 2 — cacat `expected_sufs` menuntut "abcdefghi" untuk #14/#15 padahal d/e/f tidak pernah ada), tools-fix fix2d (amandemen, logika union `abcghi`, reproduksi byte-identik, re-freeze 80/80), selector ulang (ALL PASS), perakit paket gerbang.
- Amandemen: `protokol-beku-v2-amandemen-fix2.md`, `-fix2d.md`. Freeze akhir: `freeze-hashes-v2.json` 80/80 hash cocok (judgements tidak dibekukan — sha tercatat: pilot `2f8b8204…`, fix1 `d5372be9…`, fix2 `91f8b6b0…`).
- File kunci: `selection-v2-fix2.json` (sha `801de083…`), `selection-v2-fix2-report.md`, `cek-jendela-v2-fix2.json/.md`, `turn-judgements-v2-fix2.json` (6 entri), `turn-judge-packet-v2-fix2.json`, `paket-gerbang-v2.md` (sha `852b2bdde…`), `laporan-perbandingan-r1b.md` (file ini).
- Waktu: 8 Des 2026 ~15:24–15:38 WIB.

## Yang tersisa + keputusan yang dibutuhkan

- Gerbang §9 belum dinilai: Parent membaca 24 puisi blind + 10 sequential dari `paket-gerbang-v2.md` (skor 0–10, belokan PASS/FAIL, verdict sequential). Bar lulus: rata-rata ≥7,0; ≤2 di bawah 6,0; tidak ada di bawah 5,0; belokan ≥22/24; semua cek skrip PASS (sudah terverifikasi); sequential PASS.
- Produksi (§12) HANYA bila gerbang LOLOS **DAN** Tuan memerintahkan produksi secara eksplisit. Ruang lingkup produksi tetap: 4 puisi gagal belokan (#16, #44, #58, #73) + perbaikan "aku"-opener (max(0, |S|−18)).
