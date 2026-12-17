"""NovelOS v3: concept/production agents, single-Bible buat_proyek, and
Bible parsing. All Lebrel calls go through the deterministic fake in
tests/fakes.py; Firestore is faked — nothing here touches the network."""

from pathlib import Path

import pytest
from sqlalchemy import select

from novelos.autonom import bridge as bridge_mod
from novelos.autonom.mailbox import ACTIONS, Mailbox
from novelos.db import ArcOutline, Character, Location, Project, StoryBible, session_scope
from novelos.rooms.novel import bible_parse as bible_parse_mod
from novelos.rooms.novel.agents import concept as concept_mod
from novelos.rooms.novel.pipeline import NovelPipeline
from tests.fakes import FakeText

DOCS_PROMPTS = (Path(__file__).resolve().parent.parent.parent
                / "docs" / "agen-konsep-dan-produksi-prompts.txt")


# ------------------------------------------------------------------ fakes
class _FakeDoc:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.marks = {}

    def to_dict(self):
        merged = dict(self._data)
        merged.update(self.marks)
        return merged

    @property
    def reference(self):
        doc = self

        class _Ref:
            def set(self, fields, merge=False):
                doc.marks.update(fields)
        return _Ref()


class _FakeCollection:
    def __init__(self, docs):
        self.docs = docs
        self.written = {}

    def limit(self, n):
        return self

    def stream(self):
        return list(self.docs)

    def document(self, doc_id):
        coll = self

        class _Doc:
            def set(self, data, merge=False):
                coll.written[doc_id] = data
        return _Doc()


class _FakeFirestore:
    def __init__(self, docs):
        self._docs = docs
        self.collections = {}

    def collection(self, name):
        if name not in self.collections:
            self.collections[name] = _FakeCollection(
                self._docs if name == "novelos_mailbox" else [])
        return self.collections[name]


@pytest.fixture
def fake_fs(monkeypatch):
    fake = _FakeFirestore([])
    monkeypatch.setattr(Mailbox, "_client_or_none", lambda self: fake)
    return fake


@pytest.fixture
def fake_text():
    return FakeText()


def _project(fase1, slug):
    with session_scope(fase1["factory"]) as s:
        return s.scalar(select(Project).where(Project.slug == slug))


# ------------------------------------------------------- verbatim prompts
def test_agent_prompts_are_verbatim_from_tuans_file():
    """The prompts in code must match Tuan's file word for word."""
    text = DOCS_PROMPTS.read_text(encoding="utf-8")
    # 4 separators -> [comments, "AGEN 1 ...", prompt 1, "AGEN 2 ...", prompt 2]
    parts = [p for p in text.split("=" * 64) if p.strip()]
    assert len(parts) == 5
    assert parts[1].strip().startswith("AGEN 1")
    assert parts[3].strip().startswith("AGEN 2")
    assert parts[2].strip() == concept_mod.AGENT_1_PROMPT.strip()
    assert parts[4].strip() == concept_mod.AGENT_2_PROMPT.strip()


def test_concept_prompt_fills_placeholders_from_payload(fake_text):
    prompt = concept_mod.build_concept_prompt("Misteri", "tanpa hantu", "noir")
    assert "[BIAR AKU YANG ISI]" not in prompt
    assert "Misteri" in prompt and "tanpa hantu" in prompt and "noir" in prompt
    prompt = concept_mod.build_concept_prompt("Misteri")
    assert "Tidak ada" in prompt


def test_parse_concepts_tolerates_bold_labels():
    """The live model writes **Judul:** *Title* — parse it all the same."""
    raw = ("## KONSEP 1\n**Judul:** *Pewaris Kamar 13*\n\n"
           "**Logline:** Seorang perawat harus mengungkap mayat yang hilang.\n\n"
           "**Premise:** Nara bekerja di rumah sakit tua.\n\n"
           "**Diferensiasi:** Bukan horor hantu standar.\n")
    concepts = concept_mod.parse_concepts(raw)
    assert len(concepts) == 1
    assert concepts[0]["judul"] == "Pewaris Kamar 13"
    assert concepts[0]["logline"].startswith("Seorang perawat")


def test_parse_concepts_returns_three(fake_text):
    concepts = concept_mod.parse_concepts(fake_text.concepts_text)
    assert len(concepts) == 3
    assert concepts[0]["judul"] == "Hujan di Ujung Senja"
    for c in concepts:
        assert c["logline"] and c["premise"] and c["diferensiasi"]


# ------------------------------------------------------- Bible parsing
def test_parse_production_doc(fake_text):
    parsed = bible_parse_mod.parse_production_doc(fake_text.production_doc_text)
    assert parsed["title"] == "Hujan di Ujung Senja"
    assert "Raka" in parsed["premise"]
    assert len(parsed["characters"]) == 2
    raka = parsed["characters"][0]
    assert raka["name"] == "Raka" and raka["role"] == "protagonis"
    assert len(raka["voice_sample"]) == 3
    assert "Hujan tidak pernah berbohong" in raka["voice_sample"][0]
    assert parsed["setting"] and "Kota Hujan" in parsed["setting"]
    assert [loc["name"] for loc in parsed["locations"]] == [
        "Menara Arsip", "Jembatan Basah"]
    assert parsed["world_rules"]
    assert len(parsed["arcs"]) == 2
    assert parsed["chapter_count"] == 4
    numbers = [ch["number"] for a in parsed["arcs"] for ch in a["chapters"]]
    assert numbers == [1, 2, 3, 4]
    for arc in parsed["arcs"]:
        for ch in arc["chapters"]:
            assert ch["goal"] and len(ch["beats"]) >= 3
            assert set(ch["characters"]) <= {"Raka", "Mira"}
            assert not bible_parse_mod.contains_template_filler(
                ch["goal"] + " " + " ".join(ch["beats"]))


# Trimmed shape of a real Agent 2 reply (live, 30 Nov 2026): bold labels,
# "### NAME — ROLE" headers, numbered voice samples, "**Bab N:**" headers,
# "Hook (reveal):" labels, thread notes and a recap block.
LIVE_FORMAT_DOC = """# NOTULEN ORANG MATI — Bahan Produksi

## JUDUL FINAL
**Notulen Orang Mati**

## PREMISE FINAL
Alya, notulen sidang, menemukan notulen orang mati.

---

## TOKOH UTAMA

### ALYA PRAMESWARI — PROTAGONIS
- **Usia & ciri fisik kunci:** 29 tahun, rambut low-bun, dua pulpen.
- **Kepribadian:** Obsesif pada detail; keras kepala soal prinsip.
- **Motivasi utama:** Diakui sebagai notulen profesional.
- **Kebutuhan sejati:** Berhenti jadi penonton hidup orang lain.
- **Ketakutan terbesar:** Suaranya tidak pernah penting.
- **Flaw:** Menunda konfrontasi sampai semuanya meledak.
- **Arc:** Notulen patuh -> menyadari notulen adalah kesaksian -> bersaksi.
- **Voice sample:**
  1. "Maaf, Bapak — ini di luar agenda, tapi izin mencatat."
  2. "Saya nggak pintar bicara. Makanya saya nulis."
  3. "Kalau saya diam sekarang, notulen hari ini isinya satu kata."

### GUSTI HARTONO — ANTAGONIS
- **Usia & ciri fisik kunci:** 52 tahun, jam tangan mahal.
- **Kepribadian:** Karismatik; manipulatif lewat kebaikan.
- **Motivasi utama:** Mengamankan kursi Ketua Yayasan.
- **Kebutuhan sejati:** Diakui sebagai orang baik.
- **Ketakutan terbesar:** Dibongkar oleh catatan.
- **Flaw:** Percaya semua orang bisa dibeli.
- **Arc:** Penguasa rapat -> narasinya runtuh -> wajah aslinya tercatat.
- **Voice sample:**
  1. "Kita semua di sini satu keluarga, kan?"
  2. "Alya, kamu notulen terbaik yang saya tahu."
  3. "Yang penting hasil, bukan proses."

## SETTING RINGKAS

- **Waktu & tempat:** Jakarta, masa kini, musim hujan.
- **Lokasi kunci:**
  - **Ruang Sidang Garuda** — ruang rapat berpanel kayu gelap.
  - **Ruang Arsip Basement** — rak logam, bau kertas lembap.
- **Aturan dunia (unsur spekulatif ringan):** Tidak ada hantu menampakkan diri. Yang "hidup" adalah dokumen.

---

## OUTLINE PER BAB

### ARC 1 — "CATATAN" (Climax Arc: Bab 2 — notulen mulai menjawab)

**Bab 1: Halaman yang Tidak Ada di Agenda**
- Suasana: Formal, canggung, lalu gelisah.
- Latar: Ruang Sidang Garuda, pagi, hujan pertama.
- Karakter terlibat: Alya, Gusti, staf yayasan.
- Yang terjadi: Alya menemukan lembar notulen rapat yang tidak ada di agenda, ditandatangani "Sr. M." seminggu setelah Bu Sri meninggal.
- Hook (reveal): Di kolom Agenda tertulis: "Hari ini akan ada yang membaca halaman ini. Halo, Alya."
- **Thread dibuka:** A — asal usul notulen (tutup di Bab 2).

**Bab 2: Tanda Tangan yang Masih Basah**
- Suasana: Investigatif, tegang.
- Latar: Ruang Notulen + Ruang Arsip Basement, siang.
- Karakter terlibat: Alya, (penjaga gedung sekilas).
- Yang terjadi: Alya mencocokkan tulisan tangan dengan arsip Bu Sri — identik, tinta masih lembap.
- Hook (decision): Alya memutuskan memeriksa lemari B malam itu diam-diam.
- **Climax Arc 1:** notulen bukan pasif — ia mengarahkan Alya.

**Thread yang HARUS ditutup (rekap):**
- A (asal notulen) → tutup Bab 2.
"""


def test_parse_production_doc_live_format():
    parsed = bible_parse_mod.parse_production_doc(LIVE_FORMAT_DOC)
    assert parsed["title"] == "Notulen Orang Mati"
    assert parsed["premise"] == "Alya, notulen sidang, menemukan notulen orang mati."
    assert [(c["name"], c["role"]) for c in parsed["characters"]] == [
        ("Alya Prameswari", "protagonis"), ("Gusti Hartono", "antagonis")]
    assert len(parsed["characters"][0]["voice_sample"]) == 3
    assert [loc["name"] for loc in parsed["locations"]] == [
        "Ruang Sidang Garuda", "Ruang Arsip Basement"]
    assert parsed["world_rules"]
    assert parsed["chapter_count"] == 2
    assert len(parsed["arcs"]) == 1
    ch1, ch2 = parsed["arcs"][0]["chapters"]
    assert ch1["title"] == "Halaman yang Tidak Ada di Agenda"
    assert ch1["characters"] == ["Alya", "Gusti"]
    assert ch2["characters"] == ["Alya"]
    assert len(ch1["beats"]) == 4


def test_parse_production_doc_suffixed_outline_header_and_inline_locations():
    """Second live variant: '## OUTLINE PER BAB (+ Penanda Thread)',
    numbered '### 1. NAME' headers, quoted '**Bab 1: "Title"**', and
    inline numbered locations on one line."""
    doc = """## JUDUL FINAL
Pewaris Kabut

## PREMISE FINAL
Ning Ayu mewarisi perkebunan teh dan tujuh amplop wasiat.

## TOKOH UTAMA
### 1. NING AYU
- **Usia & ciri fisik kunci:** 24 tahun.
- **Kepribadian:** Pemberani; keras kepala.
- **Motivasi utama:** Membuktikan wasiat ayahnya.
- **Kebutuhan sejati:** Diakui sebagai pewaris sah.
- **Ketakutan terbesar:** Kehilangan perkebunan.
- **Flaw:** Terlalu percaya pada dokumen.
- **Arc:** Ragu -> menyelidiki -> pewaris.
- **Voice sample:**
  1. "Amplop pertama kubuka malam ini."
  2. "Kalian boleh meragukanku, tapi bukan wasiat ayah."
  3. "Kabut tidak pernah bohong."

## SETTING RINGKAS
- **Waktu & tempat:** Indonesia era 1930-an, perkebunan teh.
- **Lokasi kunci:** (1) *Dalem Agung* — rumah besar tuan tanah, (2) *Pabrik Teh Tua* — bangunan setengah runtuh.
- **Aturan dunia:** Realistis, sistem wasiat berurutan.

## OUTLINE PER BAB (+ Penanda Thread)
### ARC 1 — "TANDA TANGAN DI KABUT"
**Bab 1: "Tujuh Amplop, Tujuh Hari"**
- Suasana: Sunyi dan waspada.
- Latar: Dalem Agung, pagi.
- Karakter terlibat: Ning Ayu.
- Yang terjadi: Ning Ayu menerima tujuh amplop wasiat dari ayahnya.
- Hook (reveal): Amplop pertama berisi nama yang seharusnya sudah mati.
"""
    parsed = bible_parse_mod.parse_production_doc(doc)
    assert parsed["title"] == "Pewaris Kabut"
    assert [c["name"] for c in parsed["characters"]] == ["Ning Ayu"]
    assert len(parsed["characters"][0]["voice_sample"]) == 3
    assert [loc["name"] for loc in parsed["locations"]] == [
        "Dalem Agung", "Pabrik Teh Tua"]
    assert parsed["chapter_count"] == 1
    assert parsed["arcs"][0]["chapters"][0]["title"] == "Tujuh Amplop, Tujuh Hari"


def test_parse_production_doc_paren_dash_character_headers():
    """Third live variant: '### 2. BU RATNA (Antagonis — personifikasi
    sistem)' — the dash sits INSIDE the parens and must not split the name."""
    doc = """## JUDUL FINAL
Pencatat Orang Hilang

## PREMISE FINAL
Seorang pencatat desa mencari putrinya yang hilang dari buku.

## TOKOH UTAMA
### 1. NAHIR (Protagonis)
- **Usia & ciri fisik:** 54 tahun.
- **Kepribadian:** Teliti obsesif.
- **Voice sample:**
  - "Tanggal. Nama. Barang bawaan. Sebab."
  - "Saya mencari kolom yang belum terisi."

### 2. BU RATNA (Antagonis — personifikasi sistem)
- **Usia & ciri fisik:** 60-an, kebaya gelap.
- **Kepribadian:** Tenang, otoritatif.
- **Voice sample:**
  - "Yang hilang itu bukan urusan kita. Urusan kita yang tercatat."

### 3. ILHAM (Supporting — anak nelayan, saksi pertama)
- **Usia & ciri fisik:** 19 tahun.
- **Kepribadian:** Bicara cepat.
- **Voice sample:**
  - "Saya lihat dia terakhir di dermaga."

## SETTING RINGKAS
- **Waktu & tempat:** Desa pesisir terpencil.
- **Lokasi kunci:** Balai Desa, Dermaga Tua.
- **Aturan dunia:** Realistis.

## OUTLINE PER BAB
### ARC 1 — "TAKDIR YANG TERCATAT" (Bab 1–2)
**Bab 1: "Buku yang Kehilangan Satu Nama"**
- Suasana: Sunyi.
- Yang terjadi: Nahir menemukan nama Alia hilang dari buku.
- Hook (reveal): Halaman itu kosong, tapi tintanya masih basah.
"""
    parsed = bible_parse_mod.parse_production_doc(doc)
    assert [(c["name"], c["role"]) for c in parsed["characters"]] == [
        ("Nahir", "protagonis"),
        ("Bu Ratna", "antagonis"),
        ("Ilham", "supporting"),
    ]
    assert parsed["chapter_count"] == 1


def test_parse_production_doc_outline_numbered_header_and_roman_arcs():
    """Fourth live variant (1 Des 2026, job #8 'Kolektor Orang yang Tak
    Berguna'): '## OUTLINE 60 BAB', '### ARC I/II/III' (Roman numerals),
    and '**Bab N: Title**' chapter lines. The old lookup only knew
    'OUTLINE PER BAB', so this real 60-chapter doc parsed as 0 chapters
    and a project built from it would have gone to needs_attention."""
    doc = """## JUDUL FINAL
Kolektor Orang yang Tak Berguna

## PREMISE FINAL
Ripan mengumpulkan orang-orang yang tak tercatat.

## TOKOH UTAMA
### RIPAN — Protagonis
- **Usia & ciri fisik kunci:** 40 tahun.
- **Kepribadian:** Pendiam.
- **Voice sample:**
  - "Yang tak tercatat tetap manusia."

## SETTING RINGKAS
- **Waktu & tempat:** Jakarta, masa kini.
- **Lokasi kunci:** Pasar Sungsang, Gudang Ripan.

## OUTLINE 60 BAB

### ARC I — "RUMAH KOSONG" (Bab 1–2)
**Climax Arc I (Bab 2):** Gudang Ripan terancam diinspeksi.

> **CATATAN THREAD:** (A) Misteri gudang dibuka Bab 1 → WAJIB ditutup Bab 2.

**Bab 1: Minyak jelantah**
- Suasana: Getir, lucu.
- Latar: Pasar Sungsang, pagi.
- Yang terjadi: Ripan menemukan gudang bernomor resmi tapi tanpa isi.
- Hook (reveal): Nomor gudang itu tercatat atas nama orang mati.

**Bab 2 (Climax Arc I): Pintu yang tak berkunci**
- Suasana: Tegang.
- Latar: Gudang Ripan, malam.
- Yang terjadi: Ripan menyembunyikan orang pertama di gudang.
- Hook (decision): Ia memutuskan gudang itu jadi rumah.

### ARC II — "KERTAS LEBIH KUAT DARI ORANG" (Bab 3–4)

**Bab 3: Sensus datang**
- Suasana: Panik.
- Latar: Kelurahan, siang.
- Yang terjadi: Petugas sensus menanyakan enam nama yang tak ada di data.
- Hook (reveal): Salah satu nama itu milik Ripan sendiri.

**Bab 4: Arsip yang bernapas**
- Suasana: Sunyi.
- Latar: Ruang arsip, malam.
- Yang terjadi: Ripan menemukan berkasnya sendiri sudah dicap mati.
- Hook (reveal): Cap itu bertanggal besok.
"""
    parsed = bible_parse_mod.parse_production_doc(doc)
    assert parsed["chapter_count"] == 4
    assert len(parsed["arcs"]) == 2
    assert [len(a["chapters"]) for a in parsed["arcs"]] == [2, 2]
    assert parsed["arcs"][0]["chapters"][0]["title"] == "Minyak jelantah"
    assert parsed["arcs"][1]["chapters"][1]["title"] == "Arsip yang bernapas"


def test_parse_production_doc_without_outline_is_zero_chapters():
    doc = ("## JUDUL FINAL\nX\n\n## PREMISE FINAL\nSebuah kisah.\n\n"
           "## TOKOH UTAMA\n- Nama: Raka\n- Peran: protagonis\n")
    parsed = bible_parse_mod.parse_production_doc(doc)
    assert parsed["chapter_count"] == 0
    assert len(parsed["characters"]) == 1


# ------------------------------------------------------- mailbox actions
def test_mailbox_actions_include_concept_commands():
    assert "buat_konsep" in ACTIONS
    assert "kembangkan_konsep" in ACTIONS


# ------------------------------------------------------- buat_konsep
def test_request_id_kept_verbatim_for_app():
    """Regression (1 Des 2026): the app polls `konsep-<command_id>` with
    the FULL id it generated, so the worker must not strip the prefix —
    stripping it wrote the answer to a doc the app never looks at."""
    assert bridge_mod._request_id("uuid-abc123") == "uuid-abc123"
    assert bridge_mod._request_id("abc123") == "abc123"
    assert bridge_mod._request_id("") != ""


def test_buat_konsep_writes_mirror_doc(fase1, fake_fs, fake_text):
    res = bridge_mod.buat_konsep(
        fase1["factory"], fase1["settings"],
        {"genre": "Misteri"}, "uuid-abc123", text=fake_text)
    assert res["request_id"] == "uuid-abc123"
    assert res["doc"] == "konsep-uuid-abc123"
    assert len(res["concepts"]) == 3
    mirror = fake_fs.collection("novelos_mirror")
    assert "konsep-uuid-abc123" in mirror.written
    assert len(mirror.written["konsep-uuid-abc123"]["concepts"]) == 3
    # Idempotent: same command id does not call the agent again.
    calls = len(fake_text.calls)
    again = bridge_mod.buat_konsep(
        fase1["factory"], fase1["settings"],
        {"genre": "Misteri"}, "uuid-abc123", text=fake_text)
    assert again["already"] is True
    assert len(fake_text.calls) == calls


def test_buat_konsep_needs_genre(fase1, fake_text):
    with pytest.raises(ValueError, match="genre"):
        bridge_mod.buat_konsep(fase1["factory"], fase1["settings"],
                               {}, "uuid-x", text=fake_text)


# ------------------------------------------------------- kembangkan_konsep
def test_kembangkan_konsep_writes_mirror_doc(fase1, fake_fs, fake_text):
    konsep = {"judul": "Hujan di Ujung Senja",
              "logline": "Raka harus menemukan pintu.",
              "premise": "Raka menemukan pintu arsip.",
              "diferensiasi": "Pintu menghapus, bukan memberi."}
    res = bridge_mod.kembangkan_konsep(
        fase1["factory"], fase1["settings"],
        {"konsep": konsep, "jumlah_bab": 4}, "uuid-def456", text=fake_text)
    assert res["doc"] == "dokumen-uuid-def456"
    assert res["parsed_chapters"] == 4
    assert res["parsed_characters"] == 2
    mirror = fake_fs.collection("novelos_mirror")
    assert "dokumen-uuid-def456" in mirror.written
    assert "## OUTLINE PER BAB" in mirror.written["dokumen-uuid-def456"]["dokumen"]


def test_mailbox_poll_executes_buat_konsep(fase1, monkeypatch, fake_text):
    """Full path: mailbox command doc -> konsep mirror doc, processed once."""
    doc = _FakeDoc("uuid-cmd-k1", {
        "command_id": "uuid-cmd-k1", "action": "buat_konsep",
        "payload": {"genre": "Misteri"}, "processed": False})
    fake = _FakeFirestore([doc])
    monkeypatch.setattr(Mailbox, "_client_or_none", lambda self: fake)
    # The worker's mailbox path builds the real provider; point it at the fake.
    monkeypatch.setattr(bridge_mod, "make_text", lambda settings: fake_text)
    mb = Mailbox(fase1["settings"])
    res = mb.poll_once(fase1["factory"])
    assert res == {"status": "ok", "executed": 1, "skipped": 0, "failed": 0}
    assert doc.marks.get("processed") is True
    mirror = fake.collection("novelos_mirror")
    assert "konsep-uuid-cmd-k1" in mirror.written


# ------------------------------------------------------- buat_proyek v3
def _v3_payload(doc_text, **over):
    base = {"judul": "Hujan di Ujung Senja", "genre": "Misteri",
            "bible": doc_text,
            "jadwal": {"publish_hour_wib": 9, "episodes_per_day": 1,
                       "max_ahead": 7}}
    base.update(over)
    return base


def test_buat_proyek_v3_parses_bible(fase1, fake_fs, fake_text):
    res = bridge_mod.create_bridge_project(
        fase1["factory"], fase1["settings"],
        _v3_payload(fake_text.production_doc_text), "cmd-v3-1")
    assert res["created"] is True and res["status"] == "aktif"
    assert res["project"] == "hujan-di-ujung-senja"
    assert res["chapters"] == 4 and res["characters"] == 2
    proj = _project(fase1, "hujan-di-ujung-senja")
    assert proj is not None and proj.bridge_status == "aktif"
    with session_scope(fase1["factory"]) as s:
        chars = list(s.scalars(select(Character).where(
            Character.project_id == proj.id).order_by(Character.id)).all())
        assert [c.name for c in chars] == ["Raka", "Mira"]
        assert len(chars[0].identity["voice_sample"]) == 3
        assert chars[0].identity["role"] == "protagonis"
        locs = list(s.scalars(select(Location).where(
            Location.project_id == proj.id).order_by(Location.id)).all())
        assert [loc.name for loc in locs] == ["Menara Arsip", "Jembatan Basah"]
        outlines = list(s.scalars(select(ArcOutline).where(
            ArcOutline.project_id == proj.id).order_by(ArcOutline.arc_number)).all())
        assert len(outlines) == 2
        all_chapters = [ch for o in outlines for ch in o.chapters]
        assert [ch["number"] for ch in all_chapters] == [1, 2, 3, 4]
        assert all_chapters[0]["title"] == "Hujan Pertama"
        blob = str([o.chapters for o in outlines])
        assert "babak ke-" not in blob and "memulai babak" not in blob
        bible = s.scalar(select(StoryBible).where(
            StoryBible.project_id == proj.id))
        assert bible.lore == fake_text.production_doc_text


def test_buat_proyek_v3_zero_chapters_goes_needs_attention(fase1, fake_fs):
    doc = ("## JUDUL FINAL\nTanpa Outline\n\n## PREMISE FINAL\nSebuah kisah.\n\n"
           "## TOKOH UTAMA\n- Nama: Raka\n- Peran: protagonis\n\n"
           "## SETTING RINGKAS\n- Waktu & tempat cerita: Kota Hujan\n\n"
           "## OUTLINE PER BAB\nBelum ditulis.\n")
    res = bridge_mod.create_bridge_project(
        fase1["factory"], fase1["settings"],
        _v3_payload(doc, judul="Tanpa Outline"), "cmd-v3-2")
    assert res["created"] is True and res["status"] == "needs_attention"
    proj = _project(fase1, "tanpa-outline")
    assert proj.bridge_status == "needs_attention"
    assert "0 bab" in proj.bridge_reason
    with session_scope(fase1["factory"]) as s:
        outlines = list(s.scalars(select(ArcOutline).where(
            ArcOutline.project_id == proj.id)).all())
        assert outlines == []


def test_buat_proyek_v3_template_filler_chapters_are_dropped(fase1, fake_fs):
    doc = ("## JUDUL FINAL\nFiller\n\n## PREMISE FINAL\nSebuah kisah.\n\n"
           "## TOKOH UTAMA\n- Nama: Raka\n- Peran: protagonis\n\n"
           "## SETTING RINGKAS\n- Waktu & tempat cerita: Kota Hujan\n\n"
           "## OUTLINE PER BAB\n"
           "Bab 1: Awal\n"
           "- Suasana: tenang\n"
           "- Latar: Menara Arsip\n"
           "- Karakter terlibat: Raka\n"
           "- Yang terjadi: Raka menghadapi babak ke-1 dari kisahnya.\n"
           "- Hook/cliffhanger akhir bab: Pintu terbuka.\n")
    res = bridge_mod.create_bridge_project(
        fase1["factory"], fase1["settings"], _v3_payload(doc), "cmd-v3-3")
    assert res["status"] == "needs_attention"
    assert res["chapters"] == 0


# ------------------------------------------------------- E2E: chapter 1 from a real outline
def test_produce_chapter_1_from_real_outline(fase1, fake_fs, fake_text):
    bridge_mod.create_bridge_project(
        fase1["factory"], fase1["settings"],
        _v3_payload(fake_text.production_doc_text), "cmd-v3-e2e")
    pipe = NovelPipeline(fase1["factory"], fase1["settings"], fake_text)
    out = pipe.run_chapter("hujan-di-ujung-senja", 1,
                           premise="Raka menemukan pintu arsip.")
    assert out["status"] == "awaiting_approval"
    assert out["chapter"] == 1
    from novelos.db import Episode
    with session_scope(fase1["factory"]) as s:
        ep = s.scalar(select(Episode).where(
            Episode.project_id == _project(fase1, "hujan-di-ujung-senja").id,
            Episode.number == 1))
        text = ep.script["text"]
        assert "Raka" in text
        assert "babak ke-" not in text and "memulai babak" not in text
        outline_ch = ep.script["outline_chapter"]
        assert outline_ch["number"] == 1 and outline_ch["title"] == "Hujan Pertama"
    # Chapter 4 lives in arc 2 — the pipeline must find it across arcs.
    out4 = pipe.run_chapter("hujan-di-ujung-senja", 4,
                            premise="Raka menemukan pintu arsip.")
    assert out4["status"] == "awaiting_approval"
