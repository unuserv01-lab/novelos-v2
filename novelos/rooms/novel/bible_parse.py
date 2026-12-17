"""Parse a v3 production doc (Agent 2 output, one single Bible column)
into the structured rows production needs: characters (with voice
samples), setting, locations, and a REAL per-chapter outline grouped in
arcs.

The parser is lenient about the model's exact markdown — bold labels
(**Judul:**, **Bab 1:**), '### NAME — ROLE' character headers, numbered
voice-sample lists, 'Hook (reveal):' labels, thread-tracking notes —
but strict about one thing: if the OUTLINE PER BAB section yields zero
chapters, the caller must NOT invent an outline — the project goes to
needs_attention instead.
"""

from __future__ import annotations

import re

_TEMPLATE_FILLER_STRINGS = ("babak ke-", "memulai babak", "menghadapi babak")


def contains_template_filler(text: str) -> bool:
    """True when the text carries the old template-filler outline phrases
    ("... menghadapi babak ke-N ...") instead of a real outline."""
    low = (text or "").lower()
    return any(s in low for s in _TEMPLATE_FILLER_STRINGS)


def _strip_fences(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"^```(?:markdown|md)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    return text.strip()


def _clean_text(value: str) -> str:
    """Strip surrounding markdown emphasis (never straight quotes — they
    delimit voice samples and quoted titles)."""
    return re.sub(r"^[\s*_“”]+|[\s*_“”]+$", "", (value or "").strip())


def _split_sections(text: str) -> dict[str, str]:
    """Split on ## headers -> {normalised header: body}."""
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    for line in _strip_fences(text).splitlines():
        # Only ## headers split sections. ### headers are content inside a
        # section (character names, arc titles) and are parsed later.
        if line.strip() in ("---", "***"):
            continue  # horizontal rule, not content
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = re.sub(r"\s+", " ",
                             re.sub(r"[^a-z0-9 ]", "", m.group(1).lower())).strip()
            buf = []
        elif current is not None:
            buf.append(line)
        elif line.strip():
            # Text before the first header (e.g. a title line).
            sections.setdefault("_preamble", "")
            sections["_preamble"] += line + "\n"
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return sections


def _first_text(body: str) -> str:
    lines = [ln.strip() for ln in (body or "").splitlines() if ln.strip()]
    return _clean_text(lines[0]) if lines else ""


_FIELD_LABELS = ("nama", "peran", "usia", "kepribadian", "motivasi",
                 "kebutuhan", "ketakutan", "flaw", "arc", "voice sample")


def _parse_character_field(entry: dict, line: str) -> None:
    """Parse one field line (or continuation) into the entry's fields."""
    fm = re.match(r"^(?:-\s*)?\*{0,2}([\w\s&/()]+?)\*{0,2}\s*:\s*(.*)$", line)
    label = fm.group(1).strip().lower() if fm else ""
    # Labels carry suffixes in the wild ("Usia & ciri fisik kunci",
    # "Motivasi utama", "Voice sample (kutipan notulen)") — match by prefix.
    canon = next((f for f in _FIELD_LABELS
                  if label == f or label.startswith(f + " ")
                  or label.startswith(f + "&")), None) if fm else None
    if fm and canon:
        entry["fields"][canon] = _clean_text(fm.group(2))
        entry["_field"] = canon
        return
    field = entry.get("_field")
    if field:
        entry["fields"][field] = (
            entry["fields"].get(field, "") + " " + line.lstrip("-• ").strip()
        ).strip()


def _split_header(head: str) -> tuple[str, str]:
    """Split 'NAME — ROLE' on the first dash OUTSIDE parentheses — the model
    writes roles inside parens too, e.g. 'BU RATNA (Antagonis — personifikasi
    sistem)', where a naive dash split corrupts the name."""
    depth = 0
    for i, ch in enumerate(head):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch in "—–-" and depth == 0 and 0 < i < len(head) - 1:
            if head[i - 1] in " \t" or head[i + 1] in " \t":
                return head[:i].strip(), head[i + 1:].strip()
    return head, ""


def _parse_characters(body: str) -> list[dict]:
    """One entry per '- Nama:' line or '### NAME — ROLE' header block.

    A block yields a character only when it has a name AND at least one
    known field (or a role from the header) — a stray '###' subsection
    without character fields is not a character."""
    blocks: list[dict] = []
    current: dict | None = None
    for raw_line in (body or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        header_m = re.match(r"^#{2,3}\s+(.+?)\s*$", line)
        name_m = re.match(r"^(?:-\s*)?Nama\s*:?\s+(.+?)\s*$", line, re.I)
        if header_m and not name_m:
            head = header_m.group(1).strip()
            if head.lower() in _FIELD_LABELS:
                continue
            name_part, role = _split_header(head)
            paren_m = re.search(r"\(([^)]*)\)\s*$", name_part)
            paren_role = ""
            if paren_m:
                paren_role = paren_m.group(1)
                name_part = name_part[:paren_m.start()].strip()
            else:
                name_part = re.sub(r"\s*\([^)]*$", "", name_part).strip()
            name = re.sub(r"^\d+[\.\)]\s*", "", name_part)
            role = re.sub(r"\(.*\)", "", role).strip().lower() if role else ""
            if not role and paren_role:
                # "(Antagonis — personifikasi sistem)" -> role is the part
                # before the inner dash; "(PAMAN)" -> "paman".
                role = re.split(r"\s*[—–-]\s*", paren_role, maxsplit=1)[0].strip().lower()
            if name.isupper():
                name = name.title()
            current = {"name": _clean_text(name), "role": role, "fields": {}}
            blocks.append(current)
            continue
        if name_m:
            name = name_m.group(1).strip()
            if name.isupper():
                name = name.title()
            current = {"name": _clean_text(name), "role": "", "fields": {}}
            blocks.append(current)
            continue
        if current is None:
            continue
        _parse_character_field(current, line)
    out = []
    for b in blocks:
        if not b["name"]:
            continue
        if not b["fields"] and not b["role"]:
            continue  # a header without any character fields is not a character
        f = b["fields"]
        voice_raw = f.get("voice sample", "")
        quoted = (re.findall(r'"([^"]+)"', voice_raw)
                  or re.findall(r"“([^”]+)”", voice_raw))
        if quoted:
            voice = [q.strip() for q in quoted if q.strip()]
        else:
            voice = [ln.strip().strip("\"'“”").strip()
                     for ln in re.split(r"[\n;]+", voice_raw) if ln.strip()]
        desc_parts = []
        for label in ("usia", "kepribadian", "motivasi", "kebutuhan",
                      "ketakutan", "flaw", "arc"):
            if f.get(label):
                desc_parts.append(f"{label}: {f[label]}")
        out.append({
            "name": b["name"],
            "role": f.get("peran", "") or b["role"],
            "description": "; ".join(desc_parts),
            "voice_sample": voice,
        })
    return out


def _parse_inline_locations(text: str, locations: list[dict]) -> None:
    """Locations written inline on one line: "(1) *Dalem Agung* — rumah
    besar..., (2) *Pabrik Teh Tua* — ..." or a comma list of names."""
    text = (text or "").strip()
    if not text:
        return
    if re.search(r"\(\d+\)", text):
        for part in re.split(r"\(\d+\)\s*", text):
            part = part.strip().strip(",").strip()
            if not part:
                continue
            seg = re.split(r"\s*(?::|—|–)\s*|\s+-\s+", part, maxsplit=1)
            name = _clean_text(seg[0])
            desc = _clean_text(seg[1]) if len(seg) > 1 else ""
            if name:
                locations.append({"name": name, "description": desc})
    else:
        for name in text.split(","):
            name = _clean_text(name)
            if name:
                locations.append({"name": name, "description": ""})


def _parse_setting(body: str) -> tuple[str, list[dict], list[str]]:
    """Returns (setting_text, locations, world_rules)."""
    setting_text = (body or "").strip()
    locations: list[dict] = []
    world_rules: list[str] = []
    in_locations = False
    in_rules = False
    for raw_line in (body or "").splitlines():
        line = raw_line.strip()
        low = line.lower()
        if "lokasi" in low and "kunci" in low:
            in_locations, in_rules = True, False
            # Locations may be inline on the same line:
            # "- **Lokasi kunci:** (1) *Dalem Agung* — ..., (2) ..."
            if ":" in line:
                _parse_inline_locations(line.split(":", 1)[1], locations)
            continue
        if "aturan dunia" in low:
            in_locations, in_rules = False, True
            rest = re.sub(r"^(?:-\s*)?\*{0,2}aturan dunia.*?:\s*", "", line,
                          flags=re.I).strip()
            rest = _clean_text(rest)
            if rest and rest.lower() not in ("skip", "tidak ada", "-"):
                world_rules.append(rest)
            continue
        if line.startswith("-") and in_locations:
            item = line.lstrip("-• ").strip()
            if not item:
                continue
            # Split "Name: description" / "Name — description" / "Name - desc".
            # A bare hyphen inside a name (Sel Blok C-7) must NOT split.
            parts = re.split(r"\s*(?::|—|–)\s*|\s+-\s+", item, maxsplit=1)
            name = _clean_text(parts[0])
            desc = _clean_text(parts[1]) if len(parts) > 1 else ""
            if not name:
                name = item
            locations.append({"name": name, "description": desc})
            continue
        if line.startswith("-") and in_rules:
            item = line.lstrip("-• ").strip()
            if item and item.lower() not in ("skip", "tidak ada"):
                world_rules.append(_clean_text(item))
            continue
        if line and not line.startswith("-"):
            in_locations = False
    return setting_text, locations, world_rules


_CHAPTER_RE = re.compile(
    # Chapter lines: '**Bab 1: Title**', '**Bab 18 (Climax Arc I): Title**'
    # (5th live variant, 1 Des 2026 — parenthetical note between number
    # and colon), 'Bab 3 - Title'. The parenthetical is dropped; the
    # title after the colon is kept.
    r"^\*{0,2}Bab\s+(\d+)\s*(?:\([^)]*\)\s*)?[:.\-–—]\s*(.+?)\*{0,2}\s*$", re.I)
# Arc headers: "ARC 1" (digits) or "ARC I/II/III" (Roman numerals — 4th
# live variant, 1 Des 2026: Agent 2 wrote '### ARC I — "RUMAH KOSONG"').
_ARC_RE = re.compile(r"^(?:#{1,4}\s*)?arc\s+(?:\d+|[ivxlcdm]+)\b.*$", re.I)
_CHAPTER_FIELD_RE = re.compile(
    r"^(?:-\s*)?\*{0,2}(Suasana|Latar|Karakter terlibat|Yang terjadi|Hook[^:]*?)\*{0,2}\s*:\s*(.*)$", re.I)


def _parse_outline(body: str) -> list[dict]:
    """OUTLINE PER BAB -> [{title, chapters: [{number, title, goal, beats,
    characters, locations}]}]. Chapters before any Arc header go to Arc 1."""
    arcs: list[dict] = [{"title": "Arc 1", "chapters": []}]
    current_arc = arcs[0]
    chapter: dict | None = None
    field: str | None = None
    in_recap = False

    def _flush_chapter():
        nonlocal chapter, field
        if chapter is not None:
            beats = []
            for label in ("suasana", "latar", "yang terjadi", "hook"):
                if chapter["fields"].get(label):
                    beats.append(f"{label.capitalize()}: {chapter['fields'][label]}")
            current_arc["chapters"].append({
                "number": chapter["number"],
                "title": chapter["title"],
                "goal": chapter["fields"].get("yang terjadi") or chapter["title"],
                "beats": beats,
                "characters": chapter.get("characters", []),
                "locations": chapter.get("locations", []),
            })
        chapter, field = None, None

    for raw_line in (body or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        if "thread yang harus ditutup" in low or "variasi hook" in low:
            in_recap = True
            continue
        if in_recap:
            continue
        # Thread/climax notes inside a chapter are tracking, not beats.
        if re.match(r"^(?:-\s*)?\*{0,2}(Thread|Climax)", line):
            continue
        if _ARC_RE.match(line) and not _CHAPTER_RE.match(line):
            _flush_chapter()
            title = re.sub(r"^#{1,4}\s*", "", line).strip()
            title = re.sub(r"\s*\(.*\)\s*$", "", title).strip()
            current_arc = {"title": _clean_text(title), "chapters": []}
            arcs.append(current_arc)
            continue
        cm = _CHAPTER_RE.match(line)
        if cm:
            _flush_chapter()
            title = _clean_text(cm.group(2))
            title = re.sub(r"\s*[—–-]\s*\(.*\)\s*$", "", title).strip()
            title = _clean_text(title)
            title = re.sub(r'^["\u201c\u201d]+|["\u201c\u201d]+$', '', title).strip()
            chapter = {"number": int(cm.group(1)), "title": title,
                       "fields": {}, "characters": [], "locations": []}
            field = None
            continue
        if chapter is None:
            continue
        fm = _CHAPTER_FIELD_RE.match(line)
        if fm:
            field = fm.group(1).strip().lower()
            if field.startswith("hook"):
                field = "hook"
            chapter["fields"][field] = _clean_text(fm.group(2))
            if field == "karakter terlibat":
                names = []
                for n in re.split(r",|\bdan\b", chapter["fields"][field]):
                    n = _clean_text(n)
                    n = re.sub(r"\s*\(.*\)", "", n).strip().rstrip(".").strip()
                    if not n or n.startswith("("):
                        continue
                    low_n = n.lower()
                    if (low_n in ("staf", "seluruh staf")
                            or low_n.startswith("staf ")
                            or low_n.startswith("seluruh staf")
                            or "staf yayasan" in low_n):
                        continue
                    names.append(n)
                chapter["characters"] = names
            continue
        if field:
            chapter["fields"][field] = (
                chapter["fields"].get(field, "") + " " + line.lstrip("-• ").strip()
            ).strip()
    _flush_chapter()
    # Drop the placeholder Arc 1 when no chapters landed in it and real
    # arcs exist; renumber the rest.
    arcs = [a for a in arcs if a["chapters"]]
    for i, arc in enumerate(arcs, start=1):
        arc["arc_number"] = i
        if arc["title"] == "Arc 1" and len(arcs) > 1:
            arc["title"] = f"Arc {i}"
    return arcs


def _section(sections: dict[str, str], name: str) -> str:
    """Section body by exact header, or by header prefix — the model
    appends notes to headers ("OUTLINE PER BAB (+ Penanda Thread)")."""
    if name in sections:
        return sections[name]
    for key, body in sections.items():
        if key.startswith(name + " "):
            return body
    return ""


def _outline_section(sections: dict[str, str]) -> str:
    """Outline body: 'OUTLINE PER BAB' (+ suffixes) or 'OUTLINE <N> BAB'
    (4th live variant, 1 Des 2026 — Agent 2 wrote '## OUTLINE 60 BAB';
    the plain 'outline per bab' lookup missed it and yielded 0 chapters)."""
    body = _section(sections, "outline per bab")
    if body:
        return body
    for key, value in sections.items():
        if re.match(r"^outline \d+ bab(?: |$)", key):
            return value
    return ""


def parse_production_doc(text: str) -> dict:
    """Parse a full Agent 2 production doc into structured data."""
    sections = _split_sections(text or "")
    title = _first_text(_section(sections, "judul final") or sections.get("_preamble", ""))
    premise = " ".join(
        ln.strip() for ln in _section(sections, "premise final").splitlines() if ln.strip())
    premise = _clean_text(premise)
    characters = _parse_characters(_section(sections, "tokoh utama"))
    setting, locations, world_rules = _parse_setting(_section(sections, "setting ringkas"))
    arcs = _parse_outline(_outline_section(sections))
    total_chapters = sum(len(a["chapters"]) for a in arcs)
    return {
        "title": title,
        "premise": premise,
        "setting": setting,
        "world_rules": world_rules,
        "characters": characters,
        "locations": locations,
        "arcs": arcs,
        "chapter_count": total_chapters,
    }
