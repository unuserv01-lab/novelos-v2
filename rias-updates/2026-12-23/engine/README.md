# NovelOS Engine 1.0.0 — EXPERIMENTAL

Engine produksi novel Rivalisme dengan **Astra Auditor Lokal 1.0.0**
terpasang di `vendor/astra-auditor-1.0.0/` (kode Astra, tidak diubah).
Stdlib Python 3.9+, offline, tanpa API key.

## Pipeline terkunci

```
BIBLE → TULIS → GATE → AUDIT → INTEROGASI → REVISI → AUDIT_ULANG → REVIEW_FOUNDER
```

Aturan Founder yang ditegakkan engine:
- Bible dikunci tuntas **sebelum** bab ditulis (`stage` menolak lompat).
- Interogasi editorial sebelum revisi: INTENTIONAL / ERROR / UNRESOLVED.
- Formula "bukan X, melainkan Y" = FAIL di gate.
- Skor auditor heuristik — pemeriksa awal, bukan pengganti Astra/Founder.
- Engine **tidak pernah mempublikasikan**. Publikasi = ACC eksplisit Founder.
- Paket kirim selalu ber-SHA-256 + manifest (anti paket lama terkirim).

## Perintah

```sh
python3 novelos.py init proyekku --title "Judul" --genre fantasi
python3 novelos.py bible-check proyekku --lock     # sesudah bible lengkap
python3 novelos.py gate proyekku/bab               # cek deterministik
python3 novelos.py audit proyekku/bab --label bab01-10
python3 novelos.py interrogate runs/bab01-10       # pertanyaan ke writer
python3 novelos.py compare runs/bab01-10 runs/bab01-20
python3 novelos.py package proyekku -o paket.zip   # + SHA-256
python3 novelos.py status proyekku
python3 novelos.py stage proyekku REVISI
```

`audit` menerima folder bab, folder multi-novel, atau ZIP. Hasil per run:
`laporan.html`, `audit.json`, `skor.csv`, `bukti.csv` (dari auditor Astra)
+ `RINGKASAN-AUDIT.md` dan `run.json` (dari engine). Vonis skor:
≤4,0 KHAS · ≤5,0 LAYAK REVISI TERARAH · ≤6,5 GENERIK · >6,5 FAIL GENERIK.

## Tes

```sh
python3 -m unittest discover -s tests -v
cd vendor/astra-auditor-1.0.0 && python3 -m unittest test_auditor -v
```

## Batasan jujur

- Belum ada penulis otomatis di engine: writer tetap swarm Muse,
  engine mengatur gerbang, audit, interogasi, dan paket.
- Bible-check memeriksa kelengkapan struktur, bukan kualitas isi bible.
- Skor dialog/penutup sensitif cakupan bab; bandingkan run setara.
- Status EXPERIMENTAL sampai dipakai satu siklus penuh Bab 21–30
  dan dikalibrasi lawan penilaian editorial Astra.
