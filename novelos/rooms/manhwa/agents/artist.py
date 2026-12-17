"""Artist Agent: shot spec + character identity + references -> image prompt -> image frame.

Model lama (tetap didukung): 1 panel -> 1 prompt "Video frame..." via build_prompt.
Model baru (reset 28 Nov 2026, spek `spek-reset-output-agent-manhwa.txt`):
1 adegan -> puluhan prompt frame (1 prompt per frame/momen), format webtoon AGENT3,
dikirim sekali jalan ke Google Flow sebagai satu batch, lalu dirakit jadi panel panjang.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from novelos.db import Character, Location, Panel
from novelos.rooms.manhwa import characters as chars
from novelos.core.storage import Storage

# Video frame sizes (v2 pipeline passes the size explicitly; kept here for callers that need a default).
FRAME_16_9: tuple[int, int] = (1280, 720)
FRAME_9_16: tuple[int, int] = (720, 1280)


def panel_size(panel: Panel, aspect_ratio: str = "16:9") -> tuple[int, int]:
    """Frame size for a shot. The v2 pipeline computes this itself; kept for
    backward compatibility with callers that sized panels from the layout."""
    return FRAME_9_16 if aspect_ratio == "9:16" else FRAME_16_9


def build_prompt(style: str, panel: Panel, cast: list[Character], location: Location | None, notes: list[str]) -> str:
    spec = panel.spec
    parts = [
        f"Video frame for a narrated story video, full colour, cinematic. Style: {style}",
        f"Scene: {spec['description']}",
        f"Camera: {spec['camera']}. Mood: {spec['emotion']}.",
    ]
    if location:
        parts.append(f"Location {location.code}: {location.name}. {location.description}")
    parts += [chars.prompt_block(c, emotion=spec["emotion"]) for c in cast]
    parts.append("Keep each character's face, hair, eye colour and body proportions identical to the attached reference images.")
    parts.append("Do NOT draw any text, speech bubbles, captions or sound effects in the image.")
    if notes:
        parts.append("REVISION — fix these problems from the previous attempt: " + "; ".join(notes))
    return "\n".join(parts)


def render(image, storage: Storage, prompt: str, cast: list[Character], size: tuple[int, int],
           s=None) -> tuple[bytes, list[str]]:
    """Generate satu frame. Kalau `s` (Session) diberikan, gerbang konsistensi
    aktif: karakter tanpa referensi approved ditolak, dan HANYA byte referensi
    approved yang dikirim ke model. Tanpa `s`, perilaku lama (semua referensi)."""
    if s is not None:
        chars.require_approved_references(s, cast)
        refs = [pair for c in cast for pair in chars.approved_reference_bytes(s, storage, c)]
    else:
        refs = [pair for c in cast for pair in chars.reference_bytes(storage, c)]
    png = image.generate(prompt, [b for _, b in refs], size)
    return png, [p for p, _ in refs]


# ------------------------------------------------------------------ model frame-per-adegan
# Reset output Agent 3 (28 Nov 2026): 1 adegan dipecah jadi frame-frame (momen),
# 1 frame = 1 prompt gambar format webtoon AGENT3 (bahasa Indonesia). Kumpulan prompt
# satu adegan dikirim SEKALI JALAN ke Google Flow, lalu frame dirakit jadi panel panjang.
# build_prompt lama di atas TIDAK diubah — model video narasi tetap memakainya.

#: Gaya seni kunci AGENT3 — sama persis di semua frame, dari Agent 2.
WEBTOON_STYLE = "Digital webtoon art, clean lineart, cel-shading, warna cerah semi-realistis."

#: Jenis baris dialog yang menjadi satu beat (= satu frame). SFX bukan momen visual.
_BEAT_KINDS = ("narration", "dialogue")


@dataclass
class Frame:
    """Satu 'frame' (momen) di dalam satu adegan — unit yang diubah Agent 3 jadi prompt gambar."""

    scene_no: int
    frame_no: int = 0          # 1-based di dalam adegan; diisi oleh split_scene_into_frames
    frame_total: int = 0       # jumlah frame di adegan ini; diisi setelah split selesai
    moment: str = ""           # beat frame ini, mis. "Rehan duduk sendirian di sel"
    shot: str = "medium shot"  # posisi kamera frame ini
    action: str = ""           # aksi/komposisi visual frame ini
    characters: list[str] = field(default_factory=list)  # kode karakter yang terlibat
    expression: str = "neutral"  # mood/ekspresi frame ini
    setting: str = ""          # latar/background frame ini
    emphasis: str = "sedang"   # tinggi panel saat dirakit: kecil | sedang | besar
    dialogue: list[dict] = field(default_factory=list)  # baris dialog/narasi frame ini
    # (shot frame = semua baris dialog shot itu; beat frame = satu barisnya).
    # Dipakai studio composition untuk bubble + text block; prompt tidak berubah.


def split_scene_into_frames(panels: list[Panel], locs: dict[str, Location] | None = None,
                            names: dict[str, str] | None = None) -> list[Frame]:
    """Pecah 1 adegan (daftar Panel dengan scene_no yang sama) jadi frame-frame.

    Aturan pecah (deterministik, tanpa keputusan kreatif baru):
    - tiap shot (Panel) = 1 frame aksi, memakai kamera/emosi/deskripsi shot itu;
    - tiap baris dialog/narasi di dalam shot = 1 frame beat tambahan (fokus pada
      penutur + emotion_tone baris itu); baris sfx TIDAK jadi frame (efek suara
      ditempel belakangan sebagai teks, bukan gambar);
    - frame pertama adegan = establishing, emphasis "besar"; sisanya "sedang".
    """
    if not panels:
        raise ValueError("split_scene_into_frames needs at least one panel")
    scene_nos = {p.scene_no for p in panels}
    if len(scene_nos) != 1:
        raise ValueError(f"panels must belong to one scene, got scene_nos={sorted(scene_nos)}")
    scene_no = panels[0].scene_no
    locs = locs or {}
    names = names or {}

    def _setting(panel: Panel) -> str:
        loc = locs.get((panel.spec or {}).get("location", ""))
        if loc is not None:
            return loc.description or loc.name
        return (panel.spec or {}).get("location", "")

    def _label(code: str) -> str:
        return names.get(code, code)

    frames: list[Frame] = []
    for panel in sorted(panels, key=lambda p: p.index):
        spec = panel.spec or {}
        characters = list(spec.get("characters", []))
        setting = _setting(panel)
        frames.append(Frame(
            scene_no=scene_no, moment=spec.get("description", ""), shot=spec.get("camera", "medium shot"),
            action=spec.get("description", ""), characters=characters,
            expression=spec.get("emotion", "neutral"), setting=setting,
            emphasis="besar" if not frames else "sedang",
            # Shot frame carries only the sfx lines: spoken/narration lines
            # get their own beat frame below, so no line is ever shown twice.
            dialogue=[dict(ln) for ln in (panel.dialog or []) if ln.get("kind") == "sfx"],
        ))
        for line in panel.dialog or []:
            if line.get("kind") not in _BEAT_KINDS:
                continue  # sfx: bukan momen visual
            speaker = line.get("speaker", "narrator")
            label = "Narator" if speaker == "narrator" else _label(speaker)
            frames.append(Frame(
                scene_no=scene_no, moment=f"{label} ({line.get('kind')})",
                shot=spec.get("camera", "medium shot"), action=spec.get("description", ""),
                characters=characters, expression=line.get("emotion_tone") or spec.get("emotion", "neutral"),
                setting=setting, emphasis="sedang",
                dialogue=[dict(line)],
            ))
    for i, f in enumerate(frames, 1):
        f.frame_no, f.frame_total = i, len(frames)
    return frames


def build_frame_prompt(style: str, frame: Frame, cast: list[Character], notes: list[str] | None = None,
                       s=None) -> str:
    """Satu prompt gambar format webtoon AGENT3 (bahasa Indonesia) untuk satu frame.

    `style` kosong -> pakai WEBTOON_STYLE. `cast` = karakter yang terlibat di frame
    ini (prompt_block mereka = bible karakter Agent 2 yang terkunci). Bukan prompt
    video — ini prompt GAMBAR per frame untuk panel webtoon.

    Gerbang konsistensi: kalau `s` (Session) diberikan, tiap karakter di `cast`
    wajib punya referensi approved (`require_approved_references`) — kalau tidak,
    raise ValueError SEBELUM prompt dirakit. Tanpa `s`, perilaku lama (tanpa gerbang,
    untuk frame tanpa karakter / pemakaian lama).
    """
    if s is not None:
        chars.require_approved_references(s, cast)
    art_style = (style or "").strip() or WEBTOON_STYLE
    names = [c.name for c in cast]
    if names:
        ref_line = ("Referensi karakter: gambar yang di-attach "
                    f"({', '.join(names)}). Pertahankan wajah, warna rambut, dan ciri khas "
                    "fisik sesuai referensi — JANGAN diubah.")
    else:
        ref_line = "Referensi karakter: tidak ada — frame ini hanya latar."
    if names:
        who = f"{', '.join(names)} — {frame.expression}"
    else:
        who = frame.expression or "—"
    parts = [
        art_style,
        "",
        ref_line,
    ]
    parts += [chars.prompt_block(c, emotion=frame.expression) for c in cast]
    parts += [
        "",
        f"Frame {frame.frame_no} dari {frame.frame_total} — Adegan {frame.scene_no}: {frame.moment}",
        f"Shot: {frame.shot}",
        f"Adegan: {frame.action}",
        f"Karakter & ekspresi: {who}",
        f"Setting/background: {frame.setting}",
        "Format: panel webtoon vertical scroll, rasio lebar tetap, "
        f"tinggi {frame.emphasis}.",
        "",
        "JANGAN sertakan teks/tulisan apa pun di dalam gambar.",
    ]
    if notes:
        parts.append("REVISI — perbaiki masalah dari percobaan sebelumnya: " + "; ".join(notes))
    return "\n".join(parts)


@dataclass
class SceneFrameBatch:
    """Kumpulan prompt satu adegan — satu batch yang dikirim sekali jalan ke Google Flow."""

    scene_no: int
    frames: list[Frame] = field(default_factory=list)
    prompts: list[str] = field(default_factory=list)

    def as_text(self) -> str:
        """Semua prompt batch digabung, siap tempel sekali jalan."""
        return "\n\n---\n\n".join(self.prompts)


def build_scene_frame_prompts(style: str, panels: list[Panel], cast_by_code: dict[str, Character],
                              locs: dict[str, Location] | None = None,
                              notes: list[str] | None = None, s=None) -> SceneFrameBatch:
    """Pecah 1 adegan jadi frame-frame dan hasilkan prompt gambar per frame (satu batch).

    `s` (Session) diteruskan ke build_frame_prompt: kalau diberikan, gerbang
    konsistensi aktif untuk semua frame di batch ini."""
    if not panels:
        raise ValueError("build_scene_frame_prompts needs at least one panel")
    scene_no = panels[0].scene_no
    names = {code: c.name for code, c in cast_by_code.items()}
    frames = split_scene_into_frames(panels, locs=locs, names=names)
    prompts = []
    for frame in frames:
        cast = [cast_by_code[c] for c in frame.characters if c in cast_by_code]
        prompts.append(build_frame_prompt(style, frame, cast, notes=notes, s=s))
    return SceneFrameBatch(scene_no=scene_no, frames=frames, prompts=prompts)


def scene_frame_batches(style: str, panels: list[Panel], cast_by_code: dict[str, Character],
                        locs: dict[str, Location] | None = None,
                        notes: list[str] | None = None, s=None) -> list[SceneFrameBatch]:
    """Semua adegan dalam satu episode -> satu batch prompt per adegan, urut scene_no.

    `s` (Session) diteruskan: kalau diberikan, gerbang konsistensi aktif."""
    grouped: dict[int, list[Panel]] = {}
    for panel in sorted(panels, key=lambda p: (p.scene_no, p.index)):
        grouped.setdefault(panel.scene_no, []).append(panel)
    return [build_scene_frame_prompts(style, group, cast_by_code, locs=locs, notes=notes, s=s)
            for _, group in sorted(grouped.items())]
