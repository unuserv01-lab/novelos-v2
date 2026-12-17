# Laporan Seleksi v2 — set pilot (pilih-v2.py)

Seleksi SKRIP, urutan skor beku protokol §6: pelanggaran keras -> putusan juri -> keyakinan juri -> kelebihan distinctive -> distinctive -> primer -> seed.

## Ringkasan

- Total pelanggaran keras: 0
- Total distinctive: 0 pada 4043 kata = 0.0/1000 kata (anggaran total <= 35) — PASS
- C1 'Aku'-opener: 0/34 (cap 5) — PASS; repair C1: 0
- Juri belokan pada pilihan: PASS 33, FAIL 1
- Kandidat primer (a) terpilih: 12/34
- Swap: 16, repair distinctive: 0
- Uji jendela W1/W2/W3: W1=PASS, W2=PASS, W3=PASS
- 5-gram vs 26 puisi asli: 0 hit

## C6/C7 + bukan/melainkan (mode r2, amandemen §6.1)

- C6 domestik maks/jendela: 0 (batas 3) — PASS
- C7 non-romantis min/jendela: 3 (batas >= 3) — PASS
- Bukan/melainkan: total 0, maks/jendela 0 (cap 1 per 10; metrik, bukan pelanggaran keras)

## Swap

- #2 Bilangan Bulat: terbaik a -> dipilih f. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan)); b: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan)); c: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #3 Pertidaksamaan: terbaik b -> dipilih c. swap dari b: b: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #4 Peluang Bersyarat: terbaik a -> dipilih e. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #5 Nilai Harapan: terbaik a -> dipilih d. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #7 Uji Hipotesis: terbaik a -> dipilih c. swap dari a: a: jendela (C3a kata pertama baris terakhir berulang dalam 10)
- #13 Hambatan: terbaik b -> dipilih d. swap dari b: b: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #14 Tegangan: terbaik a -> dipilih e. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #16 Tumbukan: terbaik a -> dipilih e. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan)); f: jendela (C3a kata pertama baris terakhir berulang dalam 10); b: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #17 Hukum Hooke: terbaik a -> dipilih d. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #20 Periode: terbaik a -> dipilih e. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #21 Intensitas: terbaik c -> dipilih f. swap dari c: c: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #23 Peluruhan Alfa: terbaik a -> dipilih f. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan)); b: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))
- #25 Translasi: terbaik a -> dipilih b. swap dari a: a: jendela (tiga kata pembuka sama dalam 10 puisi)
- #28 Diameter: terbaik a -> dipilih c. swap dari a: a: jendela (tiga kata pembuka sama dalam 10 puisi; C3a kata pertama baris terakhir berulang dalam 10)
- #31 Rangkaian Seri: terbaik c -> dipilih f. swap dari c: c: jendela (C3a kata pertama baris terakhir berulang dalam 10)
- #34 Radiasi: terbaik a -> dipilih f. swap dari a: a: jendela (penutup diawali 'dan' (kata pertama baris terakhir = dan))

## Pilihan per puisi

| # | Konsep | Kandidat | Bentuk | Primer | Pelanggaran keras | Distinctive | Juri | Keyakinan |
|---|---|---|---|---|---|---|---|---|
| 1 | Persamaan Linear | f | bait bebas | tidak | 0 | 0 | PASS | high |
| 2 | Bilangan Bulat | f | bait 4 baris | tidak | 0 | 0 | PASS | high |
| 3 | Pertidaksamaan | c | bait 4 baris | tidak | 0 | 0 | PASS | high |
| 4 | Peluang Bersyarat | e | bait bebas | tidak | 0 | 0 | PASS | high |
| 5 | Nilai Harapan | d | bait 4 baris | tidak | 0 | 0 | PASS | high |
| 6 | Distribusi Poisson | a | bait 4 baris | ya | 0 | 0 | PASS | high |
| 7 | Uji Hipotesis | c | prosa-puisi | tidak | 0 | 0 | PASS | high |
| 8 | Simpangan Baku | a | bait 4 baris | ya | 0 | 0 | PASS | high |
| 9 | Desil | c | prosa-puisi | tidak | 0 | 0 | PASS | high |
| 10 | Persentil | a | 1-2 kalimat | ya | 0 | 0 | PASS | high |
| 11 | Refleksi | a | prosa-puisi | ya | 0 | 0 | PASS | high |
| 12 | Rotasi | a | bait bebas | ya | 0 | 0 | PASS | medium |
| 13 | Hambatan | d | bait 4 baris | tidak | 0 | 0 | PASS | high |
| 14 | Tegangan | e | bait bebas | tidak | 0 | 0 | PASS | high |
| 15 | Usaha | a | bait 4 baris | ya | 0 | 0 | PASS | high |
| 16 | Tumbukan | e | bait 4 baris | tidak | 0 | 0 | PASS | medium |
| 17 | Hukum Hooke | d | surat/dialog | tidak | 0 | 0 | PASS | high |
| 18 | Osilasi | a | bait 4 baris | ya | 0 | 0 | PASS | high |
| 19 | Amplitudo | f | 1-2 kalimat | tidak | 0 | 0 | PASS | high |
| 20 | Periode | e | bait bebas | tidak | 0 | 0 | PASS | high |
| 21 | Intensitas | f | bait bebas | tidak | 0 | 0 | PASS | high |
| 22 | Isotop | a | bait 4 baris | ya | 0 | 0 | PASS | high |
| 23 | Peluruhan Alfa | f | prosa-puisi | tidak | 0 | 0 | PASS | high |
| 24 | Fusi Nuklir | a | bait 4 baris | ya | 0 | 0 | PASS | high |
| 25 | Translasi | b | bait 4 baris | tidak | 0 | 0 | PASS | high |
| 26 | Volume | d | bait bebas | tidak | 0 | 0 | PASS | high |
| 27 | Jari-jari | b | bait bebas | tidak | 0 | 0 | PASS | high |
| 28 | Diameter | c | 1-2 kalimat | tidak | 0 | 0 | PASS | medium |
| 29 | Poligon | b | bait 4 baris | tidak | 0 | 0 | PASS | high |
| 30 | Hukum Kirchhoff | a | prosa-puisi | ya | 0 | 0 | FAIL | medium |
| 31 | Rangkaian Seri | f | surat/dialog | tidak | 0 | 0 | PASS | high |
| 32 | Konduksi | a | bait bebas | ya | 0 | 0 | PASS | high |
| 33 | Konveksi | a | bait 4 baris | ya | 0 | 0 | PASS | high |
| 34 | Radiasi | f | bait 4 baris | tidak | 0 | 0 | PASS | high |