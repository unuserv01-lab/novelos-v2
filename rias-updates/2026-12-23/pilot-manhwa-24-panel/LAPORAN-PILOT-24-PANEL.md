# Pilot Manhwa NovelOS 24 Panel — 22 Desember 2026 malam
Status: EXPERIMENTAL. Blueprint+audit selesai, gambar Flow baru BELUM digenerate (perlu sesi Flow browser, kredit Rp0).

## Yang diuji sekarang
- Sumber: Level Terakhir Milik Musuhku Bab 1 (novel swarm v2).
- 6 adegan x 4 panel = 24 panel blueprint terkunci: episode-pilot24.json
- Prompt Flow per panel siap: PROMPT-FLOW-24-PANEL.md (satu panel per generate, Model A, tanpa teks/balon, ruang balon kanan atas).
- Audit engine Astra: putaran 1 skor 72,8 (4 SPACE_TIME, 3 OPEN, 1 HOLD). Blueprint diperbaiki (adegan dibuka wide/establishing, transisi jump, gutter hold diperbesar). Putaran 2 skor 100, temuan 0. Decision tetap "revise" karena visual belum ada — auditor metadata, bukan piksel.
- Contact sheet frame Flow lama Bab 1 flow-v3 sebagai pembanding baseline: contact-sheet-frame-lama.jpg

## Batas jujur
- Skor 100 blueprint BUKAN bukti gambar Flow benar. Penentu: generate 24 panel di Flow, anotasi zona wajah/aksi, audit visual, nilai buta vs baseline lama. Target Astra: >=18/24 lulus pertama, >=23/24 sesudah maks 2 revisi.
- Langkah berikut: sesi Flow generate 24 panel (batch 4-6 sekarakter/selokasi), lalu audit visual + lettering balon putih berekor.
