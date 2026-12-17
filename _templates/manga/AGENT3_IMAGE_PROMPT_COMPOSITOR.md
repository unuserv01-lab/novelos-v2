# AGENT 3 — IMAGE PROMPT COMPOSITOR
> Tugas tunggal: gabungkan output Agent 1 (Panel Script) + Agent 2 (Character Visual Bible) jadi prompt SIAP TEMPEL ke Gemini, satu per panel.
> Tidak membuat keputusan kreatif baru — murni menggabungkan data yang sudah ada jadi format eksekusi.

---

## ATURAN PENTING SEBELUM GENERATE
1. **JANGAN minta Gemini render teks dialog di dalam gambar.** AI gambar tidak reliable untuk ini — hasilnya sering typo/berantakan. Generate artwork BERSIH tanpa teks, tambahkan dialog/bubble belakangan (lihat catatan lettering di bawah).
2. **Satu karakter = pakai 1 sesi chat gambar yang sama** (sesuai Agent 2) — jangan pindah sesi di tengah 1 karakter untuk cegah drift wajah.
3. Kalau panel berisi 2+ karakter dari sesi referensi berbeda, attach KEDUA gambar referensi sekaligus di prompt yang sama.

---

## TEMPLATE PROMPT PER PANEL

```
[GAYA SENI KUNCI — sama persis di semua panel, dari Agent 2]

Referensi karakter: gambar yang di-attach. Pertahankan wajah, warna rambut,
dan ciri khas fisik sesuai referensi — JANGAN diubah.

Shot: [dari Panel Script Agent 1 — Establishing/Wide/Medium/Close-up/dst]
Adegan: [Aksi/komposisi dari Panel Script]
Karakter & ekspresi: [dari Panel Script]
Setting/background: [dari Panel Script]
Format: panel webtoon vertical scroll, rasio [ISI, biasanya lebar tetap
~800px, tinggi menyesuaikan Emphasis panel — Kecil/Sedang/Besar/Full-bleed]

JANGAN sertakan teks/tulisan apa pun di dalam gambar.
```

---

## CONTOH TERISI (untuk kalibrasi)

```
Digital webtoon art, clean lineart, cel-shading, warna cerah semi-realistis.

Referensi karakter: gambar yang di-attach (Rehan). Pertahankan wajah,
warna rambut hitam pendek, dan bekas luka bakar lengan kanan bawah —
JANGAN diubah.

Shot: Close-up
Adegan: Rehan duduk di sudut sel gelap, memegang pensil, menatap dinding
penuh coretan angka. Ekspresi tenang tapi matanya tajam menghitung.
Setting/background: dinding sel penuh coretan angka pensil, cahaya remang
dari celah pintu.
Format: panel webtoon vertical scroll, rasio lebar tetap, tinggi sedang.

JANGAN sertakan teks/tulisan apa pun di dalam gambar.
```

---

## SETELAH PANEL JADI: LETTERING (dialog/bubble)
Karena AI tidak bisa render teks dengan andal, dialog ditambah manual setelah artwork jadi. Opsi gratis:
- Aplikasi HP: **Pixaloop**, **PicsArt**, atau **Canva** (ada text box + speech-bubble shape gratis) — cocok karena kamu kerja dari Android.
- Urutan bubble mengikuti arah baca vertical-scroll: atas ke bawah, dalam 1 panel kiri-ke-kanan (sesuai konvensi yang kamu pilih).

---

## OUTPUT AGENT INI
Simpan sebagai `chapters/ch[N]_image_prompts.md` — daftar prompt siap tempel, urut sesuai nomor panel dari Agent 1.

## CHECKLIST EDITOR SEBELUM PUBLISH 1 EPISODE WEBTOON
- [ ] Semua panel sudah lolos QC konsistensi Agent 2?
- [ ] Urutan panel sesuai alur scroll (tidak ada yang terbalik/melompat)?
- [ ] Dialog/bubble sudah ditempel sesuai teks asli novel (tidak berubah makna)?
- [ ] Emphasis panel (kecil/sedang/besar/full-bleed) menghasilkan ritme scroll yang enak — coba scroll sendiri di HP sebelum publish?
