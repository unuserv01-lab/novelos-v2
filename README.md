# Novel.os

Pipeline produksi episode manhwa vertikal: **premis → naskah → storyboard → render panel + QC → komposisi → persetujuan manusia → ekspor PNG panjang + PDF.**
Sejak 29 Nov 2026, langkah komposisi merakit **halaman komik per adegan** memakai 22 template (composer) + lettering, dengan tumpuk vertikal lama sebagai fallback; gerbang konsistensi karakter (referensi approved) berlaku di render + prompt frame. Lihat BUILD-LOG 29 Nov ~22:30.
Ini irisan vertikal **MVP 0.1** dari `NovelOS — Backlog V1` (Fase 0–5, versi ringkas). Rp0 secara default.

Sejak 29 Nov 2026 ada juga **backend otonom (Fase 1)** untuk produksi NOVEL:
**Android (pusat kendali) → Firebase (kotak surat) → VM (mesin produksi, SQLite) → ekspor + Drive.**
Lihat "Fase 1 — backend otonom" dan "Fase 2 — room novel" di bawah. Fase 2 (room novel + 3 agent Architect/Writer/Editor) **selesai 29 Nov 2026, teruji dengan teks mock** (29 tes). Produksi bab asli (Lebrel live) adalah Fase 3 — belum dibangun.


## Mono repo NovelOS v2 — peta lengkap

Repo ini adalah **satu mono repo** untuk seluruh NovelOS: mesin produksi
novel, manhwa, video/explainer, paket Writer, backend otonom, dan tesnya.
Satu clone cukup untuk membaca, mengaudit, dan menjalankan semuanya.

### Diagram arsitektur

```mermaid
flowchart TD
    Owner["Owner / Founder<br/>perintah + persetujuan"] --> Control["Pusat kendali<br/>CLI · FastAPI · Android/Firebase mailbox"]
    Control --> Autonom["novelos/autonom<br/>worker · jobs · budget · resume"]
    Autonom --> Registry["novelos/core/registry<br/>pemilihan room"]
    Registry --> Novel["rooms/novel<br/>Architect → Writer → Editor"]
    Registry --> Manhwa["rooms/manhwa<br/>Writer → Director → Illustrator/Artist → Reviewer"]
    Registry --> Explainer["rooms/explainer<br/>naskah → verifikasi → assembly"]
    Novel --> Canon["Story Bible / canon<br/>berubah hanya setelah approve"]
    Manhwa --> Composer["composer + pages<br/>template halaman + lettering"]
    Explainer --> Media["libs/media/video<br/>assembly video"]
    Novel --> Gate{"Human gate<br/>approve?"}
    Composer --> Gate
    Media --> Gate
    Gate -->|ya| Export["Export berversi<br/>teks · PNG panjang · PDF · MP4/SRT"]
    Gate -->|tidak| Revise["Revisi terbatas<br/>max_regen / needs_attention"]
    Revise --> Registry
    Export --> Drive["Drive auto-save<br/>opsional, bila terhubung"]
    WriterPkg["writer/<br/>spesifikasi + negative prompt + progres"] -.-> Novel
    WriterPkg -.-> Manhwa
    Core["novelos/core<br/>approval · budget · manifest · storage · runner"] -.-> Autonom
    Models["novelos/libs/models<br/>adapter teks/gambar/TTS"] -.-> Novel
    Models -.-> Manhwa
    Models -.-> Explainer
```

### Workflow produksi

```mermaid
sequenceDiagram
    actor Owner
    participant CLI as CLI/API/Mailbox
    participant Worker as autonom/worker
    participant Room as Room (novel/manhwa/explainer)
    participant Gate as Human gate
    participant Export as Export/Drive
    Owner->>CLI: perintah produksi (premis/topik)
    CLI->>Worker: job tercatat di SQLite
    Worker->>Worker: cek budget sebelum panggilan berbayar
    Worker->>Room: jalankan langkah pipeline (resumable)
    Room-->>Worker: draf/panel/video + proposal canon
    Worker->>Gate: awaiting_approval
    alt Owner approve
        Owner->>Gate: approve
        Gate->>Export: ekspor berversi (+ Drive bila terhubung)
    else Owner reject/revisi
        Owner->>Gate: reject / edit dialog
        Gate->>Room: regenerasi terbatas, versi lama tetap disimpan
    end
    Note over Worker: worker mati di tengah jalan → restart melanjutkan<br/>tanpa mengulang langkah yang sudah tercatat
```

Alur per room:

| Room | Workflow | Output |
|---|---|---|
| `novel` | Architect (outline arc, sekali per arc) → Writer (draf bab) → Editor (cek deterministik + kritik) → proposal canon → human gate | Bab teks + Story Bible terupdate setelah approve |
| `manhwa` | premis → naskah → storyboard → render panel + QC konsistensi karakter → komposisi halaman (22 template) + lettering → human gate | PNG panjang + PDF per episode; jalur video MP4 + SRT |
| `explainer` | topik → naskah → verifikasi (termasuk math_verify) → assembly | Video explainer |
| `writer/` | paket spesifikasi Writer Novel/Puisi v2 + negative prompt + diagnosis + hasil uji + progres; dibaca agent sebelum menulis | Standar kualitas tulisan, bukan kode runtime |

Aturan yang berlaku di semua workflow: budget dicek **sebelum** panggilan
berbayar, ekspor ditolak tanpa persetujuan manusia, regenerasi dibatasi,
versi lama aset tidak dihapus, canon hanya berubah setelah approve, dan
kunci API hanya dari environment (tidak pernah masuk repo).

### Susunan directory

```text
novelos-v2/
├── README.md                  # dokumen ini: peta, workflow, status jujur
├── BUILD-LOG.md               # log pembangunan kronologis
├── SYNC-NOTES.md              # catatan sinkronisasi kontrak v1→v2
├── pyproject.toml             # paket Python + dependensi
├── firestore.rules            # aturan Firebase mailbox
├── demo-manhwa-dimensi-bab1.py
├── run-v1-episode.py          # runner episode manhwa v1
├── run-zeno.py / run-zeno-real.py / zeno-script.json
├── run-illustrator-test.py
├── _templates/manga/          # template prompt kompositor gambar (AGENT3)
├── deploy/                    # bootstrap.sh + unit systemd api/worker
├── docs/                      # komposisi manhwa + prompt agen konsep/produksi
├── novelos/                   # kode utama
│   ├── __main__.py, cli.py    # entry point CLI
│   ├── api.py                 # FastAPI permukaan lama (localhost)
│   ├── config.py, db.py       # settings dari env + SQLite
│   ├── pipeline.py, sample.py, studio.py
│   ├── core/                  # approval, budget, contract, manifest,
│   │                          # registry room, runner, storage
│   ├── autonom/               # backend otonom Fase 1: worker, jobs,
│   │                          # mailbox Firebase, budget ledger, owner gate,
│   │                          # server API, export, Drive auto-save, secrets
│   ├── libs/
│   │   ├── models/            # adapter teks/gambar/TTS + schemas
│   │   └── media/             # assembly video
│   └── rooms/
│       ├── novel/             # Architect/Writer/Editor + bible + pipeline
│       ├── manhwa/            # agents (writer/director/illustrator/
│       │                      # artist/reviewer), characters, composer,
│       │                      # composition, pages, pipeline, publishing,
│       │                      # quality, room, studio
│       └── explainer/         # writer, bible, math_verify, assemble, room
├── writer/                    # paket Writer NovelOS (spesifikasi, bukan runtime)
│   ├── SKILL.md               # pintu masuk install/pakai untuk agent
│   ├── writer-novel-v2-kerangka.txt
│   ├── writer-puisi-v2-spesifikasi.txt
│   ├── prompt-writer-novelos.txt
│   ├── negative-prompt-v1.txt
│   ├── perintah-uji-writer-v2.txt
│   ├── diagnosis-writer-puisi-2026-12-09.txt
│   ├── hasil-uji/             # puisi/quotes/pandangan premis hasil pengujian
│   └── progres/               # README writer-v2, jejak langkah, gerbang,
│                              # laporan perbandingan, selection pilot report
├── projects/                  # fixture proyek sample (manhwa, explainer, ep002–ep004)
├── out/                       # contoh output komposisi (DIMENSI bab 1)
└── tests/                     # tes: core, autonom, libs, rooms/{novel,manhwa,explainer}
```

Catatan: `data/`, `secrets/`, dan file `.env` **tidak** masuk repo
(lihat `.gitignore`); token API dan kunci service account dibuat lokal
oleh `deploy/bootstrap.sh` dan tidak pernah di-commit.


## Status jujur

| Bagian | Status |
|---|---|
| Pipeline end-to-end dengan adapter **mock** | **Teruji** — 21 tes lolos; pengaman utama diuji dengan mutasi (merusaknya membuat tes gagal) |
| Adapter **Gemini teks** (`gemini-3.8-flash`) | **Teruji live 2026-11-14** — `selftest-live` lolos (JSON mode). Kadang 503 "high demand", retry saja |
| Adapter **Gemini gambar** (`gemini-3.1-flash-image`) | **Tidak bisa di free tier** — limit harian 0 (429), butuh billing. Jangan andalkan tanpa kartu |
| Adapter **Pollinations gambar** (`flux`, gratis, tanpa key) | **Teruji live 2026-11-14 + 27 Nov** — satu panel 800x1280 kembali ~7 detik, kualitas layak draf. Watermark tetap muncul meski `nologo=true`; referensi gambar tidak dikirim (hanya deskripsi teks). Seed stabil per prompt |
| Adapter **OpenRouter teks** | **Teruji live 2026-11-14** — model gratis `nvidia/nemotron-3.5-super-vl:free`. Model default di `.env.example` (google/gemini-2.5-flash) berbayar, jangan pakai dengan key $0 |
| Adapter **OpenRouter gambar** | **Belum teruji live.** Tidak ada model gambar gratis di OpenRouter saat ini (semua model `:free` hanya output teks) |
| Adapter teks **Lebrel** | **Teruji live** (29 Nov 17:53) — `selftest-live` teks=lebrel `{"text_ok": {"ok": true}}` |
| QC visual oleh model | Ada jalurnya (`image.review`), **belum pernah dijalankan** pada gambar asli. Dengan mock, hanya pemeriksaan otomatis (ukuran, kosong, duplikat) yang jalan |
| Konsistensi karakter | **Belum terbukti.** Mekanismenya ada (referensi + blok prompt + QC), tapi risiko terbesar proyek ini baru bisa dinilai dengan gambar asli |
| Referensi karakter sample | **Placeholder** (kotak warna). Ganti dengan gambar asli lewat `add_reference` |
| **Fase 1 — backend otonom** | **Teruji** — 22 tes baru lolos; worker resume live terbukti (kill -9 lalu restart, langkah selesai tidak diulang); bootstrap 2× idempoten; API live teruji (gate, budget, canon). Lihat di bawah |
| **Fase 2 — room novel + 3 agent** | **Teruji dengan teks mock** (29 Nov 2026) — 29 tes baru lolos: Architect sekali per arc, loop Writer-Editor max_regen=2 lalu `needs_attention`, canon hanya berubah setelah approve, ekspor ditolak tanpa approve, resume tidak mengulang langkah, budget menghentikan produksi. Tes memakai mock text provider — **tidak ada panggilan Lebrel live dalam tes**. Produksi bab asli adalah Fase 3 |
| **Firebase mailbox** | **Kode jadi, BELUM teruji live** — tidak ada kunci service account di VM. Tanpa kunci, worker/API hanya mencatat warning dan lanjut tanpa mailbox |
| **Drive auto-save** | **Kode jadi, BELUM teruji live** — tidak ada kunci Drive di VM. Tanpa kunci, ekspor tetap jalan lokal, upload dilewati |
| "Siap produksi" | **Belum.** Ini fondasi yang disiplin, bukan produk jadi |

## Sengaja berbeda dari backlog
- SQLite default (PostgreSQL lewat `DATABASE_URL`, paket `psycopg`); belum dites di PostgreSQL.
- Tanpa Next.js Studio: antarmuka = CLI + FastAPI. Tanpa Redis/RQ: render berjalan berurutan (resumable).
- Tanpa tabel `scenes` terpisah (nomor adegan ada di panel). Tanpa Docker, OpenCV, FFmpeg, LoRA.
- PDF memuat panel utuh per halaman (800×1600), bukan potongan acak.

## Pakai (manhwa, CLI + API lama)
```bash
pip install -e ".[dev]"
python -m novelos init                       # DB + proyek sample (Kael, Vorn, Lyra)
python -m novelos new "premis episode"       # -> episode_id
python -m novelos produce 1                  # berhenti di awaiting_approval
python -m novelos approve 1                  # human gate
python -m novelos export 1                   # data/storage/exports/ep001/v1/{episode.png,episode.pdf,manifest.json}
python -m novelos edit-dialog <panel_id> '[{"speaker":"Kael","text":"...","kind":"speech"}]'   # tanpa render ulang; membatalkan approval
pytest
uvicorn novelos.api:app --host 127.0.0.1   # set NOVELOS_API_TOKEN; jangan buka ke internet
```
Provider nyata: salin `.env.example`, set `NOVELOS_TEXT_PROVIDER` / `NOVELOS_IMAGE_PROVIDER` dan kunci di shell, lalu `python -m novelos selftest-live`.

## Fase 1 — backend otonom (novel)

Stack: FastAPI + worker (systemd) + SQLite (WAL) + disk lokal. Tanpa Temporal/Postgres/Redis/pgvector/R2/Docker.
Data (DB + aset) di `data/` (persisten, `~/workspace`), bukan `/tmp`.

```bash
./deploy/bootstrap.sh   # idempoten: dir + deps + DB + token + service systemd + verifikasi
# Layanan: novelos-worker.service (worker) + novelos-api.service (API 127.0.0.1:8000)
# Token API: secrets/api-token (chmod 600, dibuat bootstrap; jangan di-commit)
#   pakai header:  curl -H "X-Token: $(cat secrets/api-token)" http://127.0.0.1:8000/health
python -m novelos.autonom worker --once   # satu iterasi worker (tanpa service)
python -m novelos.autonom serve           # API saja (127.0.0.1:8000)
```

Endpoint (OpenAPI di `/openapi.json`, `/docs`):
`GET /health`, `GET/POST /projects`, `POST /production/start`,
`GET /jobs`, `GET /jobs/{id}`, `GET /jobs/{id}/log`,
`POST /jobs/{id}/pause|resume|stop`,
`GET /chapters/{id}`, `POST /chapters/{id}/approve|reject|export`,
`GET /canon/{slug}`, `POST /canon/{slug}/propose`,
`POST /canon/proposals/{id}/approve|reject`.

Aturan yang dijaga (dan diuji):
- **Worker resume:** job yang ditinggal `running` oleh worker yang mati dihidupkan lagi saat start; langkah yang sudah tercatat tidak diulang (guard `job_steps`).
- **BudgetGuard:** batas per bab (`NOVELOS_CAP_CHAPTER_USD`, default $1) dan per hari (`NOVELOS_CAP_DAY_USD`, default $5). Job yang akan melampaui batas berhenti di `paused_budget` — tidak pernah diam-diam melebihi batas.
- **Gerbang Owner:** ekspor bab ditolak tanpa persetujuan (`409`); canon (Story Bible) hanya berubah setelah proposal disetujui; penolakan tidak menghapus draf.
- **Mailbox Firebase:** worker polling koleksi `novelos_mailbox` (perintah start/approve/reject/pause, id unik, dieksekusi sekali) dan cermin ke `novelos_mirror`. Butuh kunci service account di `secrets/firebase-service-account.json` (peran `roles/datastore.user` saja). **Tanpa kunci: mailbox nonaktif, worker/API tetap jalan.**
- **Drive auto-save:** tiap bab disetujui / canon berubah, file teks diekspor dan diunggah ke folder Drive `NovelOS` (satu file per bab + satu file Story Bible). Memakai koneksi Drive Tuan yang sudah ada (OAuth, akun EMAIL) lewat CLI `hatch_gws_cli drive` — TIDAK butuh kunci service account terpisah. **Tanpa koneksi: upload dilewati, ekspor lokal tetap jalan.** Folder tujuan bisa diubah lewat `NOVELOS_DRIVE_FOLDER_ID`.
- **Room novel (Fase 2, selesai 29 Nov 2026):** `produce_chapter` menjalankan pipeline penuh: Architect (outline arc, sekali per arc) → Writer (draf bab) → Editor (cek deterministik + kritik LLM) → proposal canon → gerbang Owner → ekspor. Loop Writer-Editor dibatasi `max_regen` (default 2); lewat itu episode berhenti di `needs_attention`. Lihat "Fase 2 — room novel" di bawah.

## Fase 2 — room novel + 3 agent (29 Nov 2026)

Kode: `novelos/rooms/novel/` — `agents/architect.py`, `agents/writer.py`, `agents/editor.py`, `pipeline.py`, `room.py`, `bible.py`, `texting.py`. Terdaftar di `novelos/core/registry.py` dengan kunci `"novel"`; worker Fase 1 (`novelos/autonom/worker.py`, handler `produce_chapter`) menjalankan pipeline sebagai langkah tercatat.

Aturan yang dijaga (dan diuji, 29 tes di `tests/rooms/novel/`, semua dengan mock text provider — tidak ada panggilan API berbayar dalam tes):
- **Architect sekali per arc:** bab kedua di arc yang sama memakai outline yang sudah ada, tidak mengulang outline.
- **Writer-Editor loop terbatas:** `max_regen` default 2; kalau Editor tetap gagal, episode berhenti di `needs_attention` — tidak lanjut diam-diam.
- **Canon hanya berubah setelah approve:** Writer hanya mengajukan proposal canon (diff Story Bible); Story Bible tidak berubah sampai Owner menyetujui proposal itu.
- **Ekspor ditolak tanpa approve:** `export` mengembalikan 409 / menolak kalau bab belum disetujui Owner.
- **Resume:** langkah yang sudah tercatat tidak diulang saat worker restart di tengah jalan.
- **Budget:** estimasi biaya di atas cap menghentikan produksi di `paused_budget` sebelum teks dipanggil.
- **Story Bible fixture:** tes memakai Story Bible kecil buatan (tokoh/lokasi fiktif). Story Bible asli untuk proyek nyata diminta ke Tuan di Fase 3 — tidak pernah diada-adakan.

## Pengaman yang ada (dan diuji)
- Ekspor **ditolak** tanpa persetujuan manusia; menyunting dialog membatalkan persetujuan.
- Regenerasi dibatasi (`NOVELOS_MAX_REGEN`); versi lama aset tidak pernah dihapus.
- Budget guard memesan biaya **sebelum** memanggil API; berhenti di `paused_budget` dan bisa dilanjutkan tanpa membayar ulang panel yang sudah lolos.
- Naskah dengan tokoh/lokasi/pembicara tak dikenal gagal **sebelum** ada gambar yang dibayar.
- Dialog/bubble/SFX digambar saat komposisi, tidak pernah dibakar ke gambar panel.
- Kunci API hanya dari environment; pesan error menyensor kunci.
- Kunci service account (Firebase/Drive) hanya di `secrets/` (chmod 600, di `.gitignore`); tidak pernah masuk repo/log/commit.

## Langkah berikut yang disarankan
1. `selftest-live` dengan satu kunci Gemini (free tier), lalu satu episode asli.
2. Ganti referensi placeholder dengan gambar karakter asli dan nilai sendiri konsistensinya.
3. Hanya jika itu lolos: Studio UI, antrean, PostgreSQL, Docker.
4. Fase 2 → Fase 3 (produksi bab asli dengan Lebrel live, Story Bible asli dari Tuan) hanya atas perintah Tuan; kunci Firebase/Drive dulu kalau mau mailbox + Drive live.
