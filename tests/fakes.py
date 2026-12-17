"""Test-only deterministic provider fakes (v3).

v3 deleted every mock provider from PRODUCTION code: the only text
provider the worker can select is LebrelText. These fakes exist so the
test suite stays offline and deterministic — they are never imported by
``novelos/`` and never feed production. Control knobs live on the
instance (``unknown_name``, ``revise_fixes``, ...) instead of the old
``mock_*`` payload flags, which the worker used to forward from job
payloads — that injection path is gone.
"""

from __future__ import annotations

import hashlib
import io
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from novelos.libs.models.adapters import ProviderError, load_font, normalize_image


def _h(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest(), 16)


class FakeText:
    """Deterministic text provider for tests: manhwa script/storyboard,
    novel arc/draft/revise/critique, and the explainer default script."""

    name = "fake-text"

    def __init__(self):
        # Novel-room control knobs (set by a test before the run).
        self.unknown_name: str | None = None
        self.revise_fixes: bool = True
        self.draft_words: int | None = None
        self.draft_override: dict | None = None
        self.critique_override: dict | None = None
        self.critique_fail: bool = False
        self.calls: list[str] = []
        self.concepts_text: str = _DEFAULT_CONCEPTS
        self.production_doc_text: str = _DEFAULT_PRODUCTION_DOC

    def complete_text(self, system, user):
        """Plain-text completion for the concept/production agents."""
        self.calls.append("concept_text")
        if user.startswith("Kamu adalah seorang novelis profesional"):
            return self.concepts_text
        if user.startswith("Bagus, kita lanjutkan dengan KONSEP"):
            return self.production_doc_text
        raise ProviderError(f"fake: no canned text for {user[:40]!r}")

    def complete_json(self, task, system, user, payload):
        self.calls.append(task)
        if task == "script":
            return self._script(payload)
        if task == "manhwa_cast":
            return self._manhwa_cast(payload)
        if task == "storyboard":
            return self._storyboard(payload)
        if task == "review":
            return {"passed": True, "issues": []}
        if task == "explainer_script":
            from novelos.rooms.explainer.writer import default_script
            return default_script().model_dump()
        if task == "arc_outline":
            return self._arc_outline(payload)
        if task == "chapter_draft":
            return self._chapter_draft(payload)
        if task == "chapter_revise":
            return self._chapter_revise(payload)
        if task == "editor_critique":
            return self._editor_critique(payload)
        raise ProviderError(f"fake: unknown task {task}")

    # ------------------------------------------------------------- manhwa
    @staticmethod
    def _manhwa_cast(p: dict) -> dict:
        """Deterministic cast extraction for the v3.2 test flow: two
        characters + one location. The test episode text names Budi and
        Sari, so the fixed cast matches it."""
        return {
            "characters": [
                {"code": "CHR_01", "name": "Budi",
                 "identity": {"hair": "rambut pendek", "eyes": "mata coklat",
                              "face": "wajah bulat", "body": "tinggi sedang"},
                 "outfits": {"default": "kaus polos dan celana jeans"}},
                {"code": "CHR_02", "name": "Sari",
                 "identity": {"hair": "rambut panjang", "eyes": "mata hitam",
                              "face": "wajah oval", "body": "mungil"},
                 "outfits": {"default": "daster bunga"}},
            ],
            "locations": [
                {"code": "LOC_01", "name": "Rumah Budi",
                 "description": "Rumah tua di ujung gang, cat mengelupas."},
            ],
        }

    @staticmethod
    def _script(p: dict) -> dict:
        chars = p["characters"]  # [{"code","name"}]
        locs = [x["code"] for x in p["locations"]] or ["LOC_UNKNOWN"]
        lead, other = chars[0], chars[1 if len(chars) > 1 else 0]
        premise = p["premise"].strip().rstrip(".")
        beats = [
            ("Pembukaan", "wide establishing shot", "calm", "{a} berdiri di {loc}, membawa beban premis: {premise}.", [("narration", "", "Semuanya dimulai di sini.")]),
            ("Pembukaan", "close-up", "tense", "Wajah {a} mengeras ketika ia menyadari ada yang salah.", [("thought", "{a}", "Ini tidak seharusnya terjadi.")]),
            ("Pembukaan", "medium shot", "alert", "{b} muncul dari balik bayangan di {loc}.", [("speech", "{b}", "Kau terlambat.")]),
            ("Pembukaan", "over-the-shoulder", "defiant", "{a} menatap {b} tanpa mundur.", [("speech", "{a}", "Aku tidak datang untuk mundur.")]),
            ("Konflik", "low angle", "angry", "{b} mengangkat tangan; udara di sekitar mereka bergetar.", [("sfx", "", "ZZZRRT")]),
            ("Konflik", "dynamic wide shot", "fierce", "{a} menghindar dan melompat melintasi {loc}.", [("speech", "{a}", "Kali ini aku siap!")]),
            ("Konflik", "close-up", "pained", "Tangan {a} terluka; darah menetes ke tanah.", [("thought", "{a}", "Sakit... tapi masih bisa.")]),
            ("Konflik", "medium shot", "cold", "{b} tersenyum tipis, tak terpengaruh.", [("speech", "{b}", "Itu saja?")]),
            ("Konflik", "extreme close-up", "resolute", "Mata {a} menyala, tekadnya bulat.", [("sfx", "", "DEG")]),
            ("Puncak", "wide shot", "dramatic", "{a} melancarkan serangan terakhir ke arah {b}.", [("sfx", "", "BOOOM")]),
            ("Puncak", "high angle", "stunned", "Debu mengendap; {b} berlutut, terkejut.", [("speech", "{b}", "Mustahil...")]),
            ("Penutup", "medium shot", "quiet", "{a} berdiri sendirian di {loc}, napas tersengal.", [("narration", "", "Tapi ini baru permulaan.")]),
        ]
        kind_map = {"speech": "dialogue", "thought": "dialogue", "narration": "narration", "sfx": "sfx"}
        scenes: dict[str, list] = {}
        for i, (sc, cam, emo, desc, dlg) in enumerate(beats):
            loc = locs[i % len(locs)] if sc != "Pembukaan" else locs[0]
            fmt = dict(a=lead["name"], b=other["name"], loc=loc, premise=premise)
            lines = [
                {"speaker": (s.format(**fmt) if s else "narrator"), "text": t.format(**fmt),
                 "kind": kind_map[k], "emotion_tone": emo} for k, s, t in dlg
            ]
            scenes.setdefault(sc, []).append(
                {
                    "characters": [lead["code"]] if i in (1, 6, 8, 11) else [lead["code"], other["code"]],
                    "location": loc,
                    "camera": cam,
                    "emotion": emo,
                    "description": desc.format(**fmt),
                    "lines": lines,
                }
            )
        return {
            "title": f"Episode: {premise[:60]}",
            "scenes": [{"summary": name, "shots": ps} for name, ps in scenes.items()],
        }

    @staticmethod
    def _storyboard(p: dict) -> dict:
        out = []
        for shot in p.get("shots", p.get("panels", [])):
            cam = shot["camera"]
            if "wide" in cam or "establishing" in cam:
                motion = "zoom_out"
            elif "close" in cam:
                motion = "zoom_in"
            elif "low" in cam or "high" in cam:
                motion = "pan_left"
            else:
                motion = "zoom_in"
            out.append({"motion": motion, "transition": "cut", "min_duration_sec": 3.0,
                        "subtitle_style": "bottom_box"})
        return {"directions": out}

    # -------------------------------------------------------------- novel
    @staticmethod
    def _lead_and_other(bible: dict) -> tuple[str, str]:
        names = [c["name"] for c in bible.get("characters", [])]
        lead = names[0] if names else "Tokoh"
        other = names[1] if len(names) > 1 else lead
        return lead, other

    @staticmethod
    def _loc(bible: dict, i: int = 0) -> str:
        locs = [loc["name"] for loc in bible.get("locations", [])]
        return locs[i % len(locs)] if locs else "tempat itu"

    def _arc_outline(self, payload: dict) -> dict:
        bible = payload.get("bible") or {}
        premise = str(payload.get("premise") or "Sebuah kisah")
        count = int(payload.get("chapter_count") or 3)
        lead, other = self._lead_and_other(bible)
        loc = self._loc(bible)
        chapters = []
        for i in range(1, count + 1):
            goal = f"{lead} menghadapi babak ke-{i} dari kisahnya"
            beats = [
                f"{lead} memulai babak ke-{i} dari {loc}.",
                f"{lead} bertemu {other} di {loc}.",
                f"{lead} menghadapi rintangan dan menemukan petunjuk.",
                f"{lead} membuat keputusan yang mengubah segalanya.",
            ]
            chapters.append({
                "number": i,
                "title": f"Bab {i}",
                "goal": goal,
                "beats": beats,
                "characters": [c["name"] for c in bible.get("characters", [])],
                "locations": [l["name"] for l in bible.get("locations", [])],
            })
        return {"arc_title": f"Arc: {premise[:60]}", "chapters": chapters}

    _FILLER = [
        "{lead} menatap {loc} dalam diam.",
        "Angin berembus pelan di {loc}.",
        "{lead} mengingat kata-kata {other}.",
        "Di {loc}, waktu terasa berjalan lambat.",
        "{lead} menghela napas panjang.",
        "Suara langkah kaki terdengar dari arah {loc}.",
        "{lead} dan {other} saling bertukar pandang.",
        "Malam itu, {loc} terasa lebih sunyi dari biasanya.",
        "{lead} menggenggam erat benda di tangannya.",
        "Semua yang terjadi di {loc} masih membekas di benak {lead}.",
        "{other} tersenyum tipis, lalu mengangguk pelan.",
        "{lead} tahu jalan pulang tidak akan mudah.",
    ]

    @staticmethod
    def _as_sentence(fragment: str) -> str:
        text = re.sub(r"^(Suasana|Latar|Yang terjadi|Hook)\s*:\s*", "",
                      str(fragment).strip(), flags=re.I)
        if not text:
            return ""
        return text if text.endswith((".", "!", "?")) else text + "."

    @staticmethod
    def _word_count(text: str) -> int:
        return len(text.split())

    def _build_draft_text(self, payload: dict, keep_injection: bool) -> str:
        bible = payload.get("bible") or {}
        chapter = payload.get("chapter") or {}
        target = int(payload.get("target_words") or 1500)
        if self.draft_words is not None:
            target = int(self.draft_words)
        lead, other = self._lead_and_other(bible)
        loc = self._loc(bible)
        fmt = {"lead": lead, "other": other, "loc": loc}
        sentences: list[str] = []
        goal = str(chapter.get("goal") or "")
        sentences.append(f"{lead} berdiri di {loc}.")
        if goal:
            sentences.append(self._as_sentence(goal))
        for beat in chapter.get("beats") or []:
            # Outline beats are labelled fragments ("Hook: Pintu terbuka...")
            # — a real writer turns them into prose; the fake does the same
            # (strip the label, terminate the sentence) so the Editor sees
            # prose, not outline notes glued together.
            sentences.append(self._as_sentence(beat))
            sentences.append(self._FILLER[len(sentences) % len(self._FILLER)].format(**fmt))
        sentences.append(f"{lead} menatap ke depan, tekadnya bulat.")
        i = 0
        while self._word_count(" ".join(sentences)) < target:
            sentences.append(self._FILLER[i % len(self._FILLER)].format(**fmt))
            i += 1
        text = " ".join(sentences)
        if self._word_count(text) > target:
            words = text.split()[:target]
            text = " ".join(words)
            if not text.endswith("."):
                text += "."
        if self.unknown_name and keep_injection:
            text += f" Tiba-tiba {self.unknown_name} muncul dari kegelapan."
        return text

    def _canon_proposal(self, payload: dict) -> dict:
        chapter = payload.get("chapter") or {}
        bible = payload.get("bible") or {}
        lead, _ = self._lead_and_other(bible)
        number = int(chapter.get("number") or 1)
        goal = str(chapter.get("goal") or "")
        return {
            "timeline": [f"Bab {number}: {goal}"],
            "lore": f"Setelah Bab {number}, {lead} melangkah lebih jauh dari sebelumnya.",
        }

    def _chapter_draft(self, payload: dict) -> dict:
        override = self.draft_override
        if isinstance(override, dict) and override.get("text"):
            return {
                "text": str(override["text"]),
                "summary": str(override.get("summary") or ""),
                "canon_proposal": dict(override.get("canon_proposal") or {}),
            }
        text = self._build_draft_text(payload, keep_injection=True)
        chapter = payload.get("chapter") or {}
        goal = str(chapter.get("goal") or "")
        return {
            "text": text,
            "summary": f"Bab {chapter.get('number')}: {goal}",
            "canon_proposal": self._canon_proposal(payload),
        }

    def _chapter_revise(self, payload: dict) -> dict:
        override = self.draft_override
        if isinstance(override, dict) and override.get("text"):
            return {
                "text": str(override["text"]),
                "summary": str(override.get("summary") or ""),
                "canon_proposal": dict(override.get("canon_proposal") or {}),
            }
        text = self._build_draft_text(payload, keep_injection=not self.revise_fixes)
        chapter = payload.get("chapter") or {}
        goal = str(chapter.get("goal") or "")
        return {
            "text": text,
            "summary": f"Bab {chapter.get('number')}: {goal} (revisi)",
            "canon_proposal": self._canon_proposal(payload),
        }

    def _editor_critique(self, payload: dict) -> dict:
        override = self.critique_override
        if isinstance(override, dict):
            return {
                "passed": bool(override.get("passed", True)),
                "issues": list(override.get("issues") or []),
            }
        if self.critique_fail:
            return {"passed": False,
                    "issues": [{"kind": "continuity",
                                "detail": "Alur bab ini melompat tanpa jembatan dari bab sebelumnya."}]}
        return {"passed": True, "issues": []}


class FakeImage:
    """Deterministic image fake for tests: gradient panel + character
    circles. ``can_render = False`` so the explainer room treats it as
    'no real image provider' and stops honestly at prompts_ready."""

    name = "fake-image"
    can_render = False

    def __init__(self, fail_every: int = 0):
        self.fail_every = fail_every

    def generate(self, prompt: str, references: list[bytes], size: tuple[int, int]) -> bytes:
        w, h = size
        seed = _h(prompt.split("REVISION")[0])
        im = Image.new("RGB", size)
        d = ImageDraw.Draw(im)
        c1 = ((seed >> 8) % 120 + 40, (seed >> 16) % 120 + 40, (seed >> 24) % 120 + 80)
        for y in range(h):
            t = y / max(h - 1, 1)
            d.line([(0, y), (w, y)], fill=tuple(int(c * (1 - 0.5 * t)) for c in c1))
        if self.fail_every and "REVISION" not in prompt and seed % self.fail_every == 0:
            return normalize_image(self._blank(size), size)
        names = re.findall(r"CHARACTER:(\w+)", prompt)
        for i, code in enumerate(names):
            cx = int(w * (i + 1) / (len(names) + 1))
            col = (_h(code) % 156 + 100, _h(code, 1) % 156 + 100, _h(code, 2) % 156 + 100)
            d.ellipse([cx - 60, h // 3 - 60, cx + 60, h // 3 + 60], fill=col, outline=(255, 255, 255), width=4)
            d.rounded_rectangle([cx - 80, h // 3 + 70, cx + 80, h - 80], 30, fill=col, outline=(255, 255, 255), width=4)
            d.text((cx - 70, h // 3 + 90), code.replace("CHR_", "")[:12], fill=(0, 0, 0), font=load_font(22))
        d.text((24, 20), f"FAKE PANEL  refs={len(references)}", fill=(255, 255, 255), font=load_font(20))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()

    @staticmethod
    def _blank(size) -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", size, (0, 0, 0)).save(buf, "PNG")
        return buf.getvalue()

    def review(self, image: bytes, checklist: str) -> dict | None:
        return None


class FakeTTS:
    """Deterministic TTS fake for tests: a silent MP3 of plausible duration."""

    name = "fake-tts"

    def synthesize(self, text: str, voice_id: str | None = None) -> tuple[bytes, float]:
        duration = max(1.0, round(len(text) / 13.0, 2))
        with tempfile.TemporaryDirectory(prefix="novelos_faketts_") as tmp:
            out = Path(tmp) / "silent.mp3"
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                 "-t", f"{duration:.2f}", "-c:a", "libmp3lame", "-q:a", "9", str(out)],
                capture_output=True, text=True)
            if r.returncode != 0 or not out.exists():
                raise ProviderError(f"fake TTS could not render silence: {(r.stderr or '')[-200:]}")
            return out.read_bytes(), duration


_DEFAULT_CONCEPTS = """## KONSEP 1
Judul: Hujan di Ujung Senja
Logline: Raka harus menemukan pintu yang hanya muncul saat hujan sebelum kota melupakannya selamanya.
Premise: Raka, penjaga malam di kota hujan, menemukan pintu yang hanya muncul saat hujan deras. Di balik pintu itu ada arsip kota yang terlupakan. Setiap kali ia masuk, satu kenangan kota hilang.
Diferensiasi: Menghindari trope pintu ajaib sebagai jalan pintas — pintunya justru menghapus, bukan memberi.

## KONSEP 2
Judul: Arsip yang Basah
Logline: Mira harus menyelamatkan arsip terakhir kota sebelum banjir menghapus semua bukti.
Premise: Mira, arsiparis muda, menemukan bahwa banjir tahunan bukan bencana alam melainkan ritual kota. Ia harus memilih antara menyelamatkan arsip atau menyelamatkan keluarganya.
Diferensiasi: Menghindari trope bencana sebagai latar pasif — bencana di sini adalah keputusan kolektif.

## KONSEP 3
Judul: Penjaga Malam Terakhir
Logline: Raka harus melatih penggantinya sebelum malam terakhir kota tiba.
Premise: Kota hanya punya satu penjaga malam tersisa. Ketika penjaga itu pensiun, kota akan kehilangan malamnya. Raka menolak pensiun dan mencari pengganti di antara orang-orang yang sudah ia lupakan.
Diferensiasi: Menghindari trope mentor bijak — mentor di sini justru yang paling tidak siap melepaskan.
"""

_DEFAULT_PRODUCTION_DOC = """## JUDUL FINAL
Hujan di Ujung Senja

## PREMISE FINAL
Raka, penjaga malam di kota hujan, menemukan pintu yang hanya muncul saat hujan deras dan menyimpan arsip kota yang terlupakan.

## TOKOH UTAMA
- Nama: Raka
- Peran: protagonis
- Usia & ciri fisik kunci: 28, tinggi kurus, jaket hujan kuning yang sudah lusuh
- Kepribadian: pendiam, teliti, keras kepala
- Motivasi utama: menjaga kota tetap ingat pada dirinya sendiri
- Kebutuhan sejati: berani melepaskan apa yang sudah hilang
- Ketakutan terbesar: dilupakan oleh kota yang ia jaga
- Flaw/kelemahan karakter: tidak bisa meminta bantuan
- Arc: penjaga yang menyendiri -> membuka pintu arsip -> penjaga yang berbagi beban
- Voice sample: "Hujan tidak pernah berbohong, Mira. Yang berbohong itu kita." "Aku tidak menjaga kota ini supaya ia ingat aku. Aku menjaganya supaya ia ingat dirinya sendiri." "Kalau pintunya muncul lagi malam ini, aku masuk. Sendiri atau tidak."

- Nama: Mira
- Peran: supporting
- Usia & ciri fisik kunci: 35, arsiparis, selalu membawa payung hitam
- Kepribadian: cerewet, berani, setia kawan
- Motivasi utama: menyelamatkan arsip terakhir kota
- Kebutuhan sejati: percaya bahwa masa lalu pantas dipertahankan
- Ketakutan terbesar: semua bukti hilang tanpa jejak
- Flaw/kelemahan karakter: terlalu cepat percaya pada orang baru
- Arc: arsiparis yang ragu -> sekutu Raka -> penjaga arsip yang baru
- Voice sample: "Raka, arsip itu bukan sampah. Itu bukti kita pernah ada." "Kau boleh keras kepala, tapi jangan keras kepala sendirian." "Kalau kau masuk pintu itu lagi, aku ikut. Titik."

## SETTING RINGKAS
- Waktu & tempat cerita: Kota Hujan, masa kini, musim hujan tanpa henti
- Lokasi-lokasi kunci yang akan sering muncul:
  - Menara Arsip: gedung tua tempat arsip kota disimpan
  - Jembatan Basah: jembatan tempat pintu misterius muncul
- Aturan dunia: Pintu hanya muncul saat hujan deras dan hanya bisa dimasuki sekali per malam

## OUTLINE PER BAB
### ARC 1 — Pintu Pertama
Bab 1: Hujan Pertama
- Suasana: sunyi dan waspada
- Latar: Menara Arsip, tengah malam saat hujan deras
- Karakter terlibat: Raka, Mira
- Yang terjadi: Raka menemukan pintu yang hanya muncul saat hujan dan mendengar suara arsip dari baliknya. Mira memperingatkannya agar tidak masuk sendirian.
- Hook/cliffhanger akhir bab: Pintu terbuka sendiri dan menyebut nama Raka.

Bab 2: Arsip yang Hilang
- Suasana: tegang dan penasaran
- Latar: Menara Arsip, dini hari
- Karakter terlibat: Raka, Mira
- Yang terjadi: Raka dan Mira menemukan satu rak arsip kosong dan menyadari kenangan kota mulai hilang setiap kali pintu dibuka.
- Hook/cliffhanger akhir bab: Mira menemukan namanya sendiri di rak yang kosong.

### ARC 2 — Harga Sebuah Pintu
Bab 3: Sekali Per Malam
- Suasana: mencekam
- Latar: Jembatan Basah, tengah malam
- Karakter terlibat: Raka, Mira
- Yang terjadi: Raka masuk pintu untuk kedua kalinya dan mendapati aturan kota: setiap kunjungan menghapus satu kenangan.
- Hook/cliffhanger akhir bab: Raka sadar ia sudah lupa wajah ibunya.

Bab 4: Pilihan Penjaga
- Suasana: haru dan genting
- Latar: Menara Arsip, menjelang fajar
- Karakter terlibat: Raka, Mira
- Yang terjadi: Raka harus memilih antara menutup pintu selamanya atau menyelamatkan arsip terakhir dengan mengorbankan ingatannya sendiri.
- Hook/cliffhanger akhir bab: Mira mengambil kunci pintu dari tangan Raka dan melangkah masuk duluan.
"""
