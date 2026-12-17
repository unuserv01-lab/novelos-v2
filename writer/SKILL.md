---
name: writer-novelos
description: Writer NovelOS — kerangka Writer Novel v2, spesifikasi Writer Puisi v2 (suara Achmad Rival), dan prompt sistem Writer NovelOS Editorial. Pakai saat menulis/merevisi novel atau puisi Rivalisme; suara ditetapkan saat menulis, penanda diberi batas atas, bagian [ISI TUAN] tidak boleh dikarang.
---

# Writer NovelOS

Paket writer yang disimpan Akeno, disalin utuh 17 Des 2026 atas perintah
Founder agar Rias bisa menginstall dan memakainya. Isi ketiga file di folder
ini verbatim dari sumbernya; file ini hanya pintu masuknya.

## Isi paket

- `writer-novel-v2-kerangka.txt` — Writer Novel v2, kerangka untuk semua
  novel NovelOS (disusun Claude, 8 Des 2026). Dipakai ulang untuk tiap buku;
  bagian bertanda [ISI TUAN] diisi per buku dan TIDAK BOLEH dikarang.
  Prinsip: suara ditetapkan saat menulis; apa pun yang disebut di prompt
  membengkak sehingga tiap penanda punya batas atas relatif ke korpus
  rujukan; konteks Writer minimal; aturan terpenting di akhir prompt;
  prompt menulis dan prompt revisi dipisah.
- `writer-puisi-v2-spesifikasi.txt` — Writer Puisi v2, suara Achmad Rival
  (disusun Claude, 8 Des 2026, dari 26 puisi utuh dibandingkan draf lama).
  Prinsip: tiru sikap dan kontras, bukan token; tiap penanda diberi batas
  atas dan diukur; aturan terpenting di akhir prompt; hasilkan 3 kandidat
  per puisi, saring yang melanggar batas, Founder memilih.
- `prompt-writer-novelos.txt` — Prompt si Writer NovelOS Editorial System
  (WRITER_SYSTEM_PROMPT + Negative Prompt v1.0, verbatim). Writer adalah
  satu-satunya komponen yang mengubah teks manuskrip; patuhi Negative
  Prompt, baca shared state buku sebelum menulis, daftarkan nama baru
  sebelum dipakai, laporkan perubahan state. Kontrak revisi v2: satu edit
  per anchor, echo anchor persis, replacement hanya menulis ulang anchor itu.

## Cara pakai

1. Novel: mulai dari kerangka Writer Novel v2, isi komponen prompt sesuai
   urutan bakunya, jangan mengarang bagian [ISI TUAN].
2. Puisi: ikuti spesifikasi Writer Puisi v2 termasuk batas atas penanda;
   jangan menggandakan token mencolok (Juwita/Tuhan/hujan) seperti draf lama.
3. Kerja di sistem editorial NovelOS: pakai prompt sistem Writer apa adanya,
   tambahkan brief bab + spesifikasi bab + kartu suara/tokoh + buku fakta
   + kuota per bab.

## Kelengkapan (perintah Founder 17 Des 2026: lengkap termasuk progres)

- `perintah-uji-writer-v2.txt` — perintah uji Writer v2.
- `negative-prompt-v1.txt` — Negative Prompt v1.0 verbatim dari
  novelos-editorial/data, pasangan wajib prompt sistem Writer.
- `diagnosis-writer-puisi-2026-12-09.txt` — diagnosis Writer Puisi.
- `hasil-uji/` — jawaban diagnosis, 10 puisi bebas, pandangan premis novel
  panjang, quotes dari video, dan 3 puisi uji 11 Des 2026.
- `progres/` — README writer-v2 + puisi, jejak-langkah (log progres),
  paket gerbang v2-r2, laporan perbandingan r1b, selection v2-r2 pilot report.

Jangan menerbitkan hasil ke platform luar sebelum mandat Founder.
