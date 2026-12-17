"""Character Identity System: IDs, identity, outfits, current state and visual references.

A seed does not make a character consistent. Consistency comes from reference images sent with every
panel, a prompt block built from this record, and a QC pass over the result.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from novelos.db import Character, CharacterReference, Project
from novelos.core.storage import Storage, sha256


def create_character(s: Session, project: Project, code: str, name: str, identity: dict, outfits: dict | None = None,
                     expressions: list | None = None, state: dict | None = None) -> Character:
    c = Character(project_id=project.id, code=code, name=name, identity=identity, outfits=outfits or {},
                  expressions=expressions or [], state=state or {})
    s.add(c)
    s.flush()
    return c


def get_by_code(s: Session, project_id: int, code: str) -> Character | None:
    return s.scalar(select(Character).where(Character.project_id == project_id, Character.code == code))


def update_state(s: Session, c: Character, **patch) -> Character:
    """Merge state. Injuries are cumulative and only leave when explicitly healed."""
    state = dict(c.state or {})
    for k, v in patch.items():
        if k == "add_injury":
            state["injuries"] = sorted(set(state.get("injuries", [])) | {v})
        elif k == "heal_injury":
            state["injuries"] = [i for i in state.get("injuries", []) if i != v]
        else:
            state[k] = v
    c.state = state  # reassign so SQLAlchemy sees the JSON change
    s.flush()
    return c


def add_reference(s: Session, storage: Storage, c: Character, data: bytes, kind: str = "reference") -> CharacterReference:
    digest = sha256(data)
    rel = storage.write(f"references/{c.code}/{digest[:16]}.png", data)
    ref = CharacterReference(character_id=c.id, path=rel, sha256=digest, kind=kind)
    s.add(ref)
    s.flush()
    return ref


def approve_reference(s: Session, ref: CharacterReference) -> CharacterReference:
    """Setujui satu referensi (aksi Owner). Hanya referensi approved yang boleh
    dipakai generate — ini gerbang konsistensi karakter, pola Agent Comic Kit
    ("comic cast approve") + OpenManga (status approved/locked)."""
    ref.status = "approved"
    s.flush()
    return ref


def approved_references(s: Session, c: Character) -> list[CharacterReference]:
    """Referensi karakter ini yang sudah di-approve (urut id)."""
    return list(s.scalars(
        select(CharacterReference)
        .where(CharacterReference.character_id == c.id,
               CharacterReference.status == "approved")
        .order_by(CharacterReference.id)))


def require_approved_references(s: Session, cast: list[Character]) -> None:
    """Gerbang keras: tiap karakter di `cast` WAJIB punya minimal satu referensi
    approved. Kalau ada yang belum, raise ValueError yang menyebut kode karakter
    + perintah approve — generate TIDAK boleh jalan diam-diam tanpa referensi."""
    for c in cast:
        if not approved_references(s, c):
            raise ValueError(
                f"character '{c.code}' ({c.name}) has no approved reference; "
                f"approve one with characters.approve_reference(session, ref) "
                f"before generating prompts/images for this character")


def approved_reference_bytes(s: Session, storage: Storage, c: Character, limit: int = 3) -> list[tuple[str, bytes]]:
    """Byte referensi APPROVED saja (yang dikirim ke model gambar)."""
    return [(r.path, storage.read(r.path)) for r in approved_references(s, c)[:limit]
            if storage.exists(r.path)]


def reference_bytes(storage: Storage, c: Character, limit: int = 3) -> list[tuple[str, bytes]]:
    return [(r.path, storage.read(r.path)) for r in c.references[:limit] if storage.exists(r.path)]


def prompt_block(c: Character, outfit: str | None = None, emotion: str | None = None) -> str:
    ident = ", ".join(f"{k}: {v}" for k, v in c.identity.items())
    parts = [f"CHARACTER:{c.code} {c.name} — {ident}"]
    wear = c.outfits.get(outfit) if outfit else next(iter(c.outfits.values()), None)
    if wear:
        parts.append(f"outfit: {wear}")
    if emotion:
        parts.append(f"expression: {emotion}")
    st = c.state or {}
    if st.get("injuries"):
        parts.append("visible injuries that must persist: " + "; ".join(st["injuries"]))
    if st.get("timeline"):
        parts.append(f"story state: {st['timeline']}")
    return " | ".join(parts)
