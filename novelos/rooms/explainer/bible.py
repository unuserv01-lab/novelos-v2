"""Style bible + the verified episode-1 material for the explainer room.

Source of truth for the example problem (verified 27 Nov 2026 against the
material Tuan actually used on 25 Nov 2026 — the 6 keyframes in
~/workspace/satu-soal-tiga-cara/ and the narration script in
~/workspace/satu-soal-tiga-cara/build-narration.sh):

- Format: "Satu Soal, Tiga Cara" — one maths problem, three solution methods,
  vertical 9:16, ~60 s, 2D flat illustration style.
- Characters: Doni (10-year-old boy, orange t-shirt + small orange cap),
  Dina (10-year-old girl, blue dress + two pigtails), pink candies,
  off-white paper background.
- Episode 1 problem: Doni and Dina share 5 candies; Doni has 1 more than
  Dina. System: x + y = 5, x - y = 1. Solution: Doni x = 3, Dina y = 2.
- The three methods are substitusi, eliminasi, MATRIKS — not grafik. (The
  25 Nov material is explicit: scenes 3/4/5 are substitusi/eliminasi/matriks,
  and the narration for scene 5 says "Cara tiga, matriks".) Do not swap the
  third method for a graph without Tuan's say-so.

The narration strings below are verbatim the lines Tuan recorded on 25 Nov
(total 63.3 s, slightly over the 60 s target — that trim decision is still
pending with Tuan; the room keeps the lines as-is).

Visuals are NO LONGER drawn by code (the PIL stickman template was retired
27 Nov 2026 on Tuan's order — every frame looked identical). Each scene now
emits an IMAGE PROMPT: the narration output is directly usable as a
per-scene image-generation prompt, and the design is LOCKED in DESIGN_LOCK
below — it is injected into every prompt, so all frames of all episodes
share the same characters, palette and style. The AI-generated images are
later animated into video. The writer re-derives every image_prompt from
this lock + the scene, so a text provider can never drop the design.
"""

from __future__ import annotations

# ---------------------------------------------------------------- style
PAPER = (253, 246, 227)      # off-white paper background
INK = (43, 43, 43)           # near-black line art
DONI = (232, 116, 28)        # Doni: orange
DINA = (52, 110, 199)        # Dina: blue
CANDY = (244, 130, 178)      # pink candy
BOARD_BG = (255, 255, 255)
BOARD_BORDER = (43, 43, 43)
ACCENT = (34, 139, 92)       # green check / result highlight

FRAME_SIZE = (720, 1280)     # 9:16 vertical Short
TITLE = "Satu Soal, Tiga Cara"

# ---------------------------------------------------------------- characters
# Full character definitions (DRAFT — filled in freely by Muse 27 Nov 2026
# on Tuan's order; style fixed to 2D illustration, Tuan will correct).
# The prose form lives in DESIGN_LOCK below and is injected into every
# image prompt; this dict is the structured source of the same facts.
CHARACTERS = {
    "doni": {
        "name": "Doni",
        "color": DONI,
        "age": 10,
        "hair": "short spiky black hair under a small orange cap, worn slightly tilted",
        "face": "round friendly face, big dark eyes, small smile",
        "clothes": "orange short-sleeve t-shirt with a white star, dark navy shorts, "
                   "white socks, orange sneakers with white soles",
        "proportions": "big head about one third of body height, short arms and legs",
        "expression": "curious and excited, often pointing at the board",
    },
    "dina": {
        "name": "Dina",
        "color": DINA,
        "age": 10,
        "hair": "two blue pigtails tied with small orange ribbons",
        "face": "round face, big dark eyes, small smile with rosy cheeks",
        "clothes": "blue dress with a white collar and white polka dots, "
                   "white leggings, blue shoes with white soles",
        "proportions": "big head about one third of body height, short arms and legs",
        "expression": "thoughtful and cheerful, often explaining with a raised finger",
    },
}

# ---------------------------------------------------------------- the problem
# x = permen Doni, y = permen Dina. x + y = 5, x - y = 1 -> x = 3, y = 2.
SAMPLE_SYSTEM = {
    "a": 1, "b": 1, "c": 5,      # x + y = 5
    "d": 1, "e": -1, "f": 1,     # x - y = 1
    "x_name": "Doni",
    "y_name": "Dina",
    "x_label": "x",
    "y_label": "y",
}
SAMPLE_SOLUTION = {"x": 3, "y": 2}

PROBLEM_TEXT = (
    "Doni dan Dina punya permen, totalnya lima. "
    "Doni punya satu lebih banyak dari Dina. "
    "Berapa permen mereka masing-masing?"
)

# ---------------------------------------------------------------- narration (verbatim, 25 Nov 2026)
NARRATION = [
    "Aljabar linear kelihatan ngeri? Padahal ini cuma soal bagi permen. Satu soal, tiga cara. Simak!",
    "Doni dan Dina punya permen, totalnya lima. Doni punya satu lebih banyak dari Dina. Berapa permen mereka masing-masing? Dalam matematika, ini ditulis: x tambah y sama dengan lima, x kurang y sama dengan satu.",
    "Cara satu, substitusi. Anggap Doni itu Dina ditambah satu. Lalu masukkan ke total. Dina tambah satu, tambah Dina, sama dengan lima. Jadi dua Dina sama dengan empat. Dina punya dua permen!",
    "Cara dua, eliminasi. Jumlahkan kedua informasi. Dina yang tambah dan Dina yang kurang saling menghapus! Tinggal dua Doni sama dengan enam. Jadi Doni punya tiga permen!",
    "Cara tiga, matriks. Rapikan semuanya jadi tabel angka. Kurangi baris bawah dengan baris atas. Ketemu: Dina dua, Doni tiga. Cara ini favorit komputer, karena rapi dan bisa untuk ribuan variabel!",
    "Tiga cara, satu jawaban: Doni tiga, Dina dua. Matematika rumit itu cuma butuh analogi yang pas. Mau topik apa selanjutnya? Tulis di komentar!",
]

# ---------------------------------------------------------------- scenes
# kind: hook | soal | substitusi | eliminasi | matriks | kesimpulan
# board: lines drawn on the whiteboard; candies: (who, count) piles shown.
SCENES = [
    {
        "kind": "hook",
        "title": "Hook",
        "narration": NARRATION[0],
        "board": ["Satu soal,", "tiga cara!", "x + y = ?"],
        "candies": [],
        "characters": ["doni", "dina"],
    },
    {
        "kind": "soal",
        "title": "Soalnya",
        "narration": NARRATION[1],
        "board": ["x + y = 5", "x - y = 1", "x = Doni, y = Dina"],
        "candies": [("doni", 3), ("dina", 2)],
        "characters": ["doni", "dina"],
    },
    {
        "kind": "substitusi",
        "title": "Cara 1: Substitusi",
        "narration": NARRATION[2],
        "board": ["x = y + 1", "2y = 4", "y = 2"],
        "candies": [("dina", 2)],
        "characters": ["doni", "dina"],
    },
    {
        "kind": "eliminasi",
        "title": "Cara 2: Eliminasi",
        "narration": NARRATION[3],
        "board": ["(x + y) + (x - y) = 5 + 1", "2x = 6", "x = 3"],
        "candies": [("doni", 3)],
        "characters": ["doni", "dina"],
    },
    {
        "kind": "matriks",
        "title": "Cara 3: Matriks",
        "narration": NARRATION[4],
        "board": ["[1  1 | 5]", "[1 -1 | 1]", "R2 - R1 -> y = 2, x = 3"],
        "candies": [],
        "characters": ["doni", "dina"],
    },
    {
        "kind": "kesimpulan",
        "title": "Kesimpulan",
        "narration": NARRATION[5],
        "board": ["Doni = 3", "Dina = 2", "3 cara, 1 jawaban!"],
        "candies": [("doni", 3), ("dina", 2)],
        "characters": ["doni", "dina"],
    },
]

# ---------------------------------------------------------------- locked design (image prompts)
# The visual design is LOCKED in this text block: it is injected into EVERY
# image prompt the writer emits, so all frames of all episodes share the
# same characters, palette and style. A provider may draft its own
# image_prompt, but the writer re-derives it from this block + the scene —
# the lock can never be dropped by a model reply.
DESIGN_LOCK = (
    "LOCKED DESIGN — use exactly this in every frame: 2D flat illustration, "
    "clean dark outlines, flat colours, no gradients, no 3D, not anime, not "
    "stickman, on off-white paper (#FDF6E3), vertical 9:16 portrait, 720x1280. "
    "Doni, a cheerful 10-year-old boy: short spiky black hair under a small "
    "orange cap worn slightly tilted, round friendly face, big dark eyes, "
    "small smile; orange short-sleeve t-shirt with a white star, dark navy "
    "shorts, white socks, orange sneakers with white soles. Dina, a cheerful "
    "10-year-old girl: two blue pigtails tied with small orange ribbons, "
    "round face, big dark eyes, small smile with rosy cheeks; blue dress "
    "with a white collar and white polka dots, white leggings, blue shoes "
    "with white soles. Both have a big head about one third of their height "
    "and short arms and legs. Setting: a cozy study corner with a light "
    "wooden table and a whiteboard on a stand behind them. Props: pink round "
    "candies, a whiteboard with handwritten equations, a green check mark "
    "for the final answer. Keep faces, clothes, colours, proportions and "
    "style identical in every frame."
)

# One visual action line per scene kind (what the characters are doing).
SCENE_ACTION = {
    "hook": "Doni and Dina stand in front of a giant question mark, curious and excited.",
    "soal": "Doni and Dina stand beside the whiteboard, counting the items on the table.",
    "substitusi": "Dina points at the whiteboard while Doni watches; one pile of items is highlighted.",
    "eliminasi": "Doni and Dina push two equation cards together; the matching terms cancel out.",
    "matriks": "A neat table of numbers (a matrix) on the whiteboard; Doni points at the row being subtracted.",
    "kesimpulan": "Doni and Dina celebrate under a big green check mark; the final answer is on the board.",
}

_CHARACTER_NAMES = {"doni": "Doni", "dina": "Dina"}


def _field(scene, name, default=None):
    if isinstance(scene, dict):
        return scene.get(name, default)
    return getattr(scene, name, default)


def build_image_prompt(scene) -> str:
    """Complete image-generation prompt for one scene.

    Accepts an ExplainerScene or a plain scene dict (same fields). The
    locked design always comes first; the scene contributes its title, its
    board equations, its characters and candy piles, and its narration as
    context (marked "do not draw the words" — the words are the voiceover,
    not picture content). Two scenes never produce the same prompt: the
    board lines and the action line differ per scene.
    """
    kind = _field(scene, "kind", "")
    title = _field(scene, "title", "")
    board = _field(scene, "board") or []
    candies = _field(scene, "candies") or []
    characters = _field(scene, "characters") or []
    narration = _field(scene, "narration", "") or ""
    lines = [DESIGN_LOCK, f"Scene: {title}. {SCENE_ACTION.get(kind, '')}"]
    if board:
        lines.append("Whiteboard shows exactly these handwritten equations: "
                     + " | ".join(board) + ".")
    if characters:
        lines.append("Characters in frame: "
                     + ", ".join(_CHARACTER_NAMES.get(c, c) for c in characters) + ".")
    if candies:
        piles = ", ".join(f"{_CHARACTER_NAMES.get(who, who)} has {n}" for who, n in candies)
        lines.append(f"Pink candies on the table: {piles}.")
    if narration:
        lines.append("Narration for this scene (context only — do not draw the words): "
                     + narration)
    lines.append("No captions, no speech bubbles, no watermark, no extra text "
                 "besides the whiteboard equations.")
    return "\n".join(lines)
