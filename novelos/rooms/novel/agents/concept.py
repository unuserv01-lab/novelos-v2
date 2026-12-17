"""Agen Konsep + Agen Produksi (NovelOS v3, 30 Nov 2026).

Agen 1 = pembuat 3 konsep dari satu genre. Agen 2 = pengembang dokumen
produksi lengkap dari satu konsep pilihan. Keduanya jalan via Lebrel
(satu-satunya text provider v3) dan dipanggil dari Jembatan dalam 2 tahap:
`buat_konsep` lalu `kembangkan_konsep`; hasil final ditempel Tuan ke SATU
kolom Bible — tanpa kolom terpisah.

Prompt di bawah ini VERBATIM dari Tuan (docs/agen-konsep-dan-produksi-prompts.txt).
Placeholder diisi dari payload saat pemanggilan, tidak pernah di-hardcode:
- [BIAR AKU YANG ISI] = genre; [BATASAN DARI EDITOR, JIKA ADA] = batasan;
  [REFERENSI, JIKA ADA] = referensi vibe.
- [AKU YANG PILIH] = judul konsep pilihan; [AKU YANG TENTUKAN DARI OPSI
  AGENT 1] = premise konsep pilihan; [JUMLAH BAB TARGET] = jumlah bab.
"""

from __future__ import annotations

import re

AGENT_1_PROMPT = """Kamu adalah seorang novelis profesional dan story architect berpengalaman
di genre [BIAR AKU YANG ISI]. Kamu menulis untuk platform serial digital seperti
Fizzo/Wattpad, jadi kamu paham pentingnya hook kuat, karakter yang mudah
diingat, dan premise yang punya "selling point" jelas dalam satu kalimat.

TUGAS: Berikan 3 KONSEP NOVEL BERBEDA untuk genre di atas. Ketiganya harus
punya sudut pandang/twist yang jelas berbeda satu sama lain — jangan variasi
tipis dari ide yang sama.

Batasan: [BATASAN DARI EDITOR, JIKA ADA]
Referensi vibe: [REFERENSI, JIKA ADA]

Untuk TIAP konsep, berikan:
1. Judul (working title)
2. Logline (1 kalimat, format: [Protagonis] harus [tujuan] sebelum [stakes/ancaman])
3. Premise (3-4 kalimat)
4. Apa yang bikin konsep ini beda dari cerita genre sejenis yang sudah umum
   (hindari trope yang sudah terlalu sering dipakai — sebutkan trope apa
   yang sengaja dihindari/dibelokkan)

Format output:
## KONSEP 1
Judul: ...
Logline: ...
Premise: ...
Diferensiasi: ...

## KONSEP 2
(sama)

## KONSEP 3
(sama)"""

AGENT_2_PROMPT = """Bagus, kita lanjutkan dengan KONSEP [AKU YANG PILIH].

Sekarang kembangkan konsep ini menjadi bahan produksi lengkap. Ikuti
format berikut PERSIS karena akan dipakai langsung sebagai dokumen kerja:

## JUDUL FINAL
[AKU YANG PILIH]

## PREMISE FINAL
[AKU YANG TENTUKAN DARI OPSI AGENT 1]

## TOKOH UTAMA
Untuk SETIAP tokoh penting (protagonis, antagonis, minimal 1-2 supporting),
berikan:
- Nama
- Peran (protagonis/antagonis/supporting)
- Usia & ciri fisik kunci (hanya yang relevan ke cerita)
- Kepribadian (3-5 sifat)
- Motivasi utama (apa yang dia INGIN)
- Kebutuhan sejati (apa yang dia BUTUH — sering beda dari yang diinginkan)
- Ketakutan terbesar
- Flaw/kelemahan karakter
- Arc: kondisi awal -> titik balik -> kondisi akhir
- Voice sample: 3 baris contoh dialog yang menunjukkan gaya bicara khasnya
  (WAJIB, jangan lewati ini — ini akan dipakai agent lain untuk konsistensi)

## SETTING RINGKAS
- Waktu & tempat cerita
- Lokasi-lokasi kunci yang akan sering muncul
- Aturan dunia jika ada unsur spekulatif (skip jika realistis)

## OUTLINE PER BAB
Buat outline untuk [JUMLAH BAB TARGET] bab. Untuk SETIAP bab, format:

Bab [N]: [working title singkat]
- Suasana: [tone emosional bab ini]
- Latar: [lokasi + waktu]
- Karakter terlibat: [daftar nama]
- Yang terjadi: [2-3 kalimat inti kejadian]
- Hook/cliffhanger akhir bab: [apa yang bikin pembaca lanjut ke bab berikutnya]

Kelompokkan bab-bab ini ke dalam ARC (minimal 3 arc), tiap arc punya
climax sendiri untuk retensi pembaca platform serial.

PENTING:
- Jangan buat semua bab berakhir dengan jenis hook yang sama (variasikan:
  reveal, danger, decision, twist)
- Tandai di outline kalau ada thread/misteri yang dibuka — sebutkan
  di bab berapa itu HARUS ditutup"""

_SYSTEM = "You are a professional novelist and story architect. Answer in Indonesian."


def _complete_text(text, system: str, user: str) -> str:
    """Plain-text completion. The provider exposes `complete_text`; a fake
    without it falls back to complete_json with a `text` field."""
    fn = getattr(text, "complete_text", None)
    if callable(fn):
        out = fn(system, user)
        if not isinstance(out, str) or not out.strip():
            raise ValueError("text provider returned no text")
        return out
    raw = text.complete_json("concept", system, user, {})
    out = raw.get("text") if isinstance(raw, dict) else None
    if not isinstance(out, str) or not out.strip():
        raise ValueError("text provider returned no text")
    return out


# ------------------------------------------------------------------ Agen 1
def build_concept_prompt(genre: str, batasan: str = "", referensi: str = "") -> str:
    """Agent 1 prompt with placeholders filled from the request payload."""
    return (AGENT_1_PROMPT
            .replace("[BIAR AKU YANG ISI]", genre)
            .replace("[BATASAN DARI EDITOR, JIKA ADA]", batasan or "Tidak ada")
            .replace("[REFERENSI, JIKA ADA]", referensi or "Tidak ada"))


# Labels may carry markdown emphasis ("**Judul:** ...") — the model
# does that even when the prompt shows plain labels.
_FIELD_RE = re.compile(r"^\*{0,2}(Judul|Logline|Premise|Diferensiasi)\*{0,2}\s*:\s*(.*)$")


def parse_concepts(raw: str) -> list[dict]:
    """Parse Agent 1's markdown into [{judul, logline, premise, diferensiasi}].
    Field values may span lines; a section without a Judul is skipped."""
    raw = (raw or "").strip()
    parts = re.split(r"^##\s*KONSEP\s*\d+\s*$", raw, flags=re.M)
    concepts: list[dict] = []
    for part in parts[1:]:
        fields: dict[str, str] = {}
        current: str | None = None
        for line in part.splitlines():
            m = _FIELD_RE.match(line.strip())
            if m:
                current = {"Judul": "judul", "Logline": "logline",
                           "Premise": "premise", "Diferensiasi": "diferensiasi"}[m.group(1)]
                fields[current] = re.sub(r"^[\s*_]+|[\s*_]+$", "",
                                         m.group(2))
            elif current and line.strip():
                fields[current] = (fields[current] + " " + line.strip()).strip()
        if fields.get("judul"):
            concepts.append({
                "judul": fields.get("judul", ""),
                "logline": fields.get("logline", ""),
                "premise": fields.get("premise", ""),
                "diferensiasi": fields.get("diferensiasi", ""),
            })
    return concepts


def generate_concepts(text, genre: str, batasan: str = "",
                      referensi: str = "") -> tuple[str, list[dict]]:
    """Agen 1: 3 konsep dari satu genre. Returns (raw_text, concepts)."""
    genre = (genre or "").strip()
    if not genre:
        raise ValueError("buat_konsep needs a genre")
    raw = _complete_text(text, _SYSTEM, build_concept_prompt(genre, batasan, referensi))
    return raw, parse_concepts(raw)


# ------------------------------------------------------------------ Agen 2
def build_production_prompt(konsep: dict, jumlah_bab: int) -> str:
    """Agent 2 prompt with placeholders filled from the chosen concept."""
    judul = str((konsep or {}).get("judul") or "").strip()
    premise = str((konsep or {}).get("premise") or "").strip()
    if not judul:
        raise ValueError("kembangkan_konsep needs konsep.judul")
    if int(jumlah_bab) < 1:
        raise ValueError("kembangkan_konsep needs jumlah_bab >= 1")
    prompt = (AGENT_2_PROMPT
              .replace("[AKU YANG PILIH]", judul)
              .replace("[AKU YANG TENTUKAN DARI OPSI AGENT 1]", premise or judul)
              .replace("[JUMLAH BAB TARGET]", str(int(jumlah_bab))))
    # Full chosen concept as context (logline + diferensiasi have no
    # placeholder in the verbatim prompt, but Agent 2 needs them).
    extra = [f"Judul: {judul}"]
    if (konsep or {}).get("logline"):
        extra.append(f"Logline: {konsep['logline']}")
    if premise:
        extra.append(f"Premise: {premise}")
    if (konsep or {}).get("diferensiasi"):
        extra.append(f"Diferensiasi: {konsep['diferensiasi']}")
    return prompt + "\n\nKONSEP YANG DIPILIH (lengkap):\n" + "\n".join(extra)


def develop_concept(text, konsep: dict, jumlah_bab: int) -> str:
    """Agen 2: dokumen produksi lengkap dari satu konsep pilihan.
    Returns the raw production-doc text."""
    return _complete_text(text, _SYSTEM, build_production_prompt(konsep, jumlah_bab))
