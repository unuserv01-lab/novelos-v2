"""Bridge (SPEC v2 §4): the app-driven side of the autonomous backend.

The Android app is only a bridge: Tuan sends Story Bible + Template (+
premise, genre, characters, schedule) and the VM does the rest. This module
holds everything the mailbox commands need:

- create_bridge_project: store the input verbatim (never invent canon).
- pause/resume per project, revise_episode, kill_switch_global.
- schedule_due_projects: the per-story cron — enqueue the next chapter
  when a project is due, staggered so stories never spike together.
- CRON_HARD_EXPIRY (§5): after the deadline every bridge project becomes
  'dijeda' and nothing new is ever scheduled.

Money: Stream C's total budget (spec §4.5) is enforced in
budget_ledger.reserve via cap_stream_c_usd; the ledger total IS the
Stream C total because this worker's only paid work is novel production.
NOTE: the ledger records est_cost_text per call (0 by default until real
costs are recorded — see the Lebrel adapter usage fix, pending Tuan's
decision). The cap code is correct; it only bites once real costs flow.

Everything here is idempotent on its natural key (project slug / episode
number / command id), so a mailbox command that runs twice — or a worker
restart mid-command — never duplicates a project, a character, or a job.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select

from novelos.autonom import jobs as jobs_mod
from novelos.autonom.mailbox import Mailbox
from novelos.autonom.secrets import redact
from novelos.db import (
    ArcOutline,
    BridgeState,
    BudgetCharge,
    Character,
    Episode,
    Job,
    Location,
    Panel,
    Project,
    StoryBible,
    session_scope,
)
from novelos.libs.models.adapters import make_text
from novelos.rooms.manhwa import studio as studio_mod
from novelos.rooms.manhwa.agents import artist as artist_mod
from novelos.rooms.manhwa.agents import writer as writer_mod
from novelos.rooms.novel import bible_parse as bible_parse_mod
from novelos.rooms.novel.agents import concept as concept_mod

log = logging.getLogger("novelos.autonom.bridge")

WIB = timezone(timedelta(hours=7))
STREAM_C_STOP_RATIO = 0.90  # spec §4.5: self-stop at 90% of the Stream C budget

BRIDGE_STATUSES = ("aktif", "jeda", "dijeda", "needs_attention")


# ------------------------------------------------------------------ helpers
def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text or "").strip().lower()).strip("-")
    return slug or "proyek"


def parse_schedule(raw: dict | None) -> dict:
    """Validate the app's schedule. Defaults: 09:00 WIB, 1 episode/day, max_ahead 10."""
    raw = dict(raw or {})
    try:
        hour = int(raw.get("publish_hour_wib", 9))
    except (TypeError, ValueError):
        hour = 9
    try:
        per_day = int(raw.get("episodes_per_day", 1))
    except (TypeError, ValueError):
        per_day = 1
    try:
        max_ahead = int(raw.get("max_ahead", 10))
    except (TypeError, ValueError):
        max_ahead = 10
    return {
        "publish_hour_wib": min(23, max(0, hour)),
        # 30 Nov 2026 (Tuan): max 96/hari agar proyek bisa jalan tiap 15 mnt
        # (96/hari) atau 30 mnt (48/hari) saat review cepat; default tetap 1/hari.
        "episodes_per_day": min(96, max(1, per_day)),
        "max_ahead": min(50, max(1, max_ahead)),
    }


def _next_publish(schedule: dict, now: datetime, stagger_minutes: int = 0) -> datetime:
    """Next occurrence of publish_hour (WIB) at/after `now`, plus stagger."""
    now_wib = now.astimezone(WIB)
    candidate = datetime.combine(now_wib.date(), time(schedule["publish_hour_wib"], 0),
                                 tzinfo=WIB)
    if candidate <= now_wib:
        candidate += timedelta(days=1)
    return (candidate + timedelta(minutes=stagger_minutes)).astimezone(timezone.utc)


def _utc_naive(dt: datetime) -> datetime:
    """SQLite drops tzinfo on round-trip (DateTime(timezone=True) is a
    no-op there), so every next_due_at write is stored as naive UTC and
    every comparison binds naive UTC. Mixing aware values in would make
    Python-side comparisons raise TypeError."""
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _get_project(factory, slug: str):
    with session_scope(factory) as s:
        return s.scalar(select(Project).where(Project.slug == slug))


def _set_flag(factory, key: str, value: str) -> None:
    with session_scope(factory) as s:
        row = s.get(BridgeState, key)
        if row is None:
            s.add(BridgeState(key=key, value=value))
        else:
            row.value = value


def _get_flag(factory, key: str) -> str:
    with session_scope(factory) as s:
        row = s.get(BridgeState, key)
        return row.value if row else "0"


def stream_c_spent(factory) -> float:
    """Total Stream C spend: the sum of every ledger charge. This worker's
    only paid work is novel production, so the ledger total IS Stream C."""
    with session_scope(factory) as s:
        total = s.scalar(select(func.coalesce(func.sum(BudgetCharge.amount), 0.0)))
        return float(total or 0.0)


def project_cost_spent(factory, slug: str) -> float:
    """Ledger spend for one project's jobs."""
    with session_scope(factory) as s:
        job_ids = select(Job.id).where(Job.project_slug == slug)
        total = s.scalar(select(func.coalesce(func.sum(BudgetCharge.amount), 0.0)).where(
            BudgetCharge.job_id.in_(job_ids)))
        return float(total or 0.0)


def ready_episode_count(factory, project_id: int) -> int:
    """Episodes produced and waiting to be read (awaiting_approval/approved)."""
    with session_scope(factory) as s:
        return int(s.scalar(select(func.count()).select_from(Episode).where(
            Episode.project_id == project_id,
            Episode.status.in_(("awaiting_approval", "approved")))) or 0)


def next_chapter_number(factory, slug: str) -> int:
    with session_scope(factory) as s:
        project = s.scalar(select(Project).where(Project.slug == slug))
        if project is None:
            return 1
        highest = s.scalar(select(func.coalesce(func.max(Episode.number), 0)).where(
            Episode.project_id == project.id))
        return int(highest or 0) + 1


# ------------------------------------------------------------------ mirroring
def mirror_project(factory, settings, slug: str) -> dict:
    """Mirror one project's bridge state so the app can list it."""
    project = _get_project(factory, slug)
    if project is None:
        return {"status": "error", "reason": f"unknown project {slug}"}
    schedule = {}
    try:
        schedule = json.loads(project.schedule_json or "{}")
    except (ValueError, TypeError):
        schedule = {}
    data = {
        "type": "project",
        "slug": project.slug,
        "project_id": project.id,
        "name": project.name,
        "genre": project.genre or "",
        "bridge_status": project.bridge_status or "aktif",
        "reason": project.bridge_reason or "",
        "episodes_ready": ready_episode_count(factory, project.id),
        "cost_spent_usd": round(project_cost_spent(factory, project.slug), 6),
        "next_due_at": (project.next_due_at.isoformat()
                        if project.next_due_at else None),
        "schedule": schedule,
    }
    return Mailbox(settings).mirror_doc(f"project-{project.slug}", data)


def mirror_attention(factory, settings, slug: str, kind: str, reason: str) -> dict:
    """Mirror a needs_attention event with its cause (§4.8)."""
    return Mailbox(settings).mirror_doc(f"attention-{slug}", {
        "type": "attention", "project": slug, "kind": kind,
        "reason": reason or "",
    })


# ------------------------------------------------------- concept commands (v3)
def _request_id(command_id: str) -> str:
    """The request id behind `konsep-<id>` / `dokumen-<id>` mirror docs:
    the mailbox command id VERBATIM, including its `uuid-` prefix.

    The Android app polls `konsep-<command_id>` / `dokumen-<command_id>`
    with the full id it generated, so the worker must write the answer
    under exactly that id. (Bug found 1 Des 2026 00:44: the worker
    stripped the `uuid-` prefix, so it wrote `konsep-<hex>` while the
    app waited forever on `konsep-uuid-<hex>` — the concepts were done
    on the server but invisible in the app.)"""
    cid = str(command_id or "").strip()
    return cid or uuid.uuid4().hex


def _prior_command_result(factory, command_id: str) -> dict | None:
    """Idempotency: a finished command (recorded 'done' under its
    command_id) returns its stored result instead of calling Lebrel again."""
    if not command_id:
        return None
    with session_scope(factory) as s:
        job = s.scalar(select(Job).where(Job.command_id == command_id))
        if job is not None and job.status == "done":
            return dict(job.result or {})
    return None


def _record_command(factory, command_id: str, kind: str, result: dict) -> None:
    """Record a finished command as a 'done' job row (never 'queued', so
    the worker never picks it up). Best-effort on a duplicate id."""
    if not command_id:
        return
    try:
        with session_scope(factory) as s:
            s.add(Job(project_slug="", kind=kind, target="", status="done",
                      payload={}, result=dict(result), command_id=command_id))
    except Exception:  # noqa: BLE001 - a duplicate record is not fatal
        log.info("command %s already recorded", command_id)


def buat_konsep(factory, settings, payload: dict, command_id: str = "",
                text=None) -> dict:
    """buat_konsep: Agen 1 (Lebrel) generates 3 concepts from a genre.
    Idempotent on command_id. Writes the concepts to Firestore doc
    `konsep-<request_id>`. `text` is a test-only provider override."""
    prior = _prior_command_result(factory, command_id)
    if prior is not None:
        return dict(prior, already=True)
    genre = str(payload.get("genre") or "").strip()
    if not genre:
        raise ValueError("buat_konsep needs payload.genre")
    batasan = str(payload.get("batasan") or "")
    referensi = str(payload.get("referensi") or "")
    provider = text if text is not None else make_text(settings)
    raw, concepts = concept_mod.generate_concepts(provider, genre, batasan, referensi)
    if not concepts:
        raise ValueError("Agent 1 returned no parseable concepts")
    request_id = _request_id(command_id)
    doc_id = f"konsep-{request_id}"
    mirror = Mailbox(settings).mirror_doc(doc_id, {
        "type": "konsep", "request_id": request_id, "genre": genre,
        "batasan": batasan, "referensi": referensi,
        "concepts": concepts, "raw": raw})
    result = {"request_id": request_id, "doc": doc_id, "genre": genre,
              "concepts": concepts, "mirror": mirror}
    _record_command(factory, command_id, "buat_konsep", result)
    return result


def kembangkan_konsep(factory, settings, payload: dict, command_id: str = "",
                      text=None) -> dict:
    """kembangkan_konsep: Agen 2 (Lebrel) develops one chosen concept into
    the full production doc. Idempotent on command_id. Writes the doc to
    Firestore doc `dokumen-<request_id>`. `text` is a test-only override."""
    prior = _prior_command_result(factory, command_id)
    if prior is not None:
        return dict(prior, already=True)
    konsep = payload.get("konsep") or {}
    if not isinstance(konsep, dict) or not str(konsep.get("judul") or "").strip():
        raise ValueError("kembangkan_konsep needs payload.konsep.judul")
    try:
        jumlah_bab = int(payload.get("jumlah_bab") or 0)
    except (TypeError, ValueError):
        jumlah_bab = 0
    if jumlah_bab < 1:
        raise ValueError("kembangkan_konsep needs payload.jumlah_bab >= 1")
    provider = text if text is not None else make_text(settings)
    doc_text = concept_mod.develop_concept(provider, konsep, jumlah_bab)
    parsed = bible_parse_mod.parse_production_doc(doc_text)
    request_id = _request_id(command_id)
    doc_id = f"dokumen-{request_id}"
    mirror = Mailbox(settings).mirror_doc(doc_id, {
        "type": "dokumen_produksi", "request_id": request_id,
        "konsep": konsep, "jumlah_bab": jumlah_bab, "dokumen": doc_text,
        "parsed_chapters": parsed["chapter_count"],
        "parsed_characters": len(parsed["characters"])})
    result = {"request_id": request_id, "doc": doc_id,
              "jumlah_bab": jumlah_bab, "dokumen": doc_text,
              "parsed_chapters": parsed["chapter_count"],
              "parsed_characters": len(parsed["characters"]),
              "mirror": mirror}
    _record_command(factory, command_id, "kembangkan_konsep", result)
    return result


# ------------------------------------------------------- v3.2: Manhwa frame prompts
# Tuan pastes an episode's text in the app (for testing); the VM runs
# Agent 1 (scene breakdown, LLM) + Agent 3 (frame prompts, pure code)
# and mirrors the batches. The panels are TRANSIENT — this test flow
# never creates Project/Episode rows in the DB (the full pipeline's
# `produce` remains the only path that persists episodes).

MANHWA_MAX_EPISODE_CHARS = 20000

#: Gambit cast (Agent 2 bible) — transcribed from the NOS-002 Character
#: Bible (backups/v2-archive-20261130/bibles/NOS-002_prisoners-gambit/
#: CHARACTER_BIBLE.md). Only the visual identity Agent 3's prompt_block
#: needs is kept here: code, name, identity, outfits, state. Joko has
#: no physical description in the bible (known only by voice) — that is
#: recorded honestly in his identity, not invented.
GAMBIT_CAST = [
    {"code": "CHR_REHAN", "name": "Rehan Ardianto",
     "identity": {"hair": "rambut pendek rapi", "eyes": "mata tajam penuh perhitungan",
                  "face": "wajah tirus, tatapan dingin",
                  "body": "178cm, kurus, jari-jari terbiasa menulis rumus, bekas luka bakar di lengan kanan bawah"},
     "outfits": {"default": "seragam narapidana lapas, lusuh"},
     "state": {"timeline": "dipenjara karena dijebak"}},
    {"code": "CHR_DAMAR", "name": "Damar Wijaya",
     "identity": {"hair": "rambut hitam disisir rapi", "eyes": "mata tenang, tidak berkedip cepat",
                  "face": "wajah bulat, senyum tipis",
                  "body": "165cm, gempal, tangan kekar, kacamata baca di saku kemeja"},
     "outfits": {"default": "kemeja rapi, jam tangan mahal"},
     "state": {}},
    {"code": "CHR_SARI", "name": "Sari",
     "identity": {"hair": "rambut sebahu bergelombang", "eyes": "mata coklat muda sering sembab",
                  "face": "wajah lelah tapi tegap", "body": "160cm, postur tegak"},
     "outfits": {"default": "baju kunjungan sederhana"},
     "state": {}},
    {"code": "CHR_RAFI", "name": "Rafi",
     "identity": {"hair": "rambut ikal tipis", "eyes": "mata polos anak 8 tahun",
                  "face": "wajah anak-anak", "body": "kecil, bekas luka lutut"},
     "outfits": {"default": "baju anak-anak, membawa buku catatan"},
     "state": {}},
    {"code": "CHR_SANTOSO", "name": "Santoso",
     "identity": {"hair": "botak", "eyes": "mata tajam",
                  "face": "kumis tebal", "body": "56 tahun, perut buncit, tangan gemetar"},
     "outfits": {"default": "seragam sipir"},
     "state": {"timeline": "meninggal di Bab 17"}},
    {"code": "CHR_JOKO", "name": "Joko",
     "identity": {"hair": "tidak dideskripsikan", "eyes": "tidak dideskripsikan",
                  "face": "tidak dideskripsikan — hanya dikenal lewat suara, sering batuk malam hari",
                  "body": "napi sel sebelah"},
     "outfits": {"default": "seragam narapidana"},
     "state": {}},
]

GAMBIT_LOCS = [
    {"code": "LOC_LAPAS", "name": "Lapas Sukamiskin",
     "description": "Lapas Kelas I Sukamiskin, Bandung — penjara tua berdinding tinggi, koridor sempit, sel berjeruji."},
    {"code": "LOC_SEL", "name": "Sel Rehan",
     "description": "Sel sempit, kasur tipis, meja kecil penuh rumus, jendela berjeruji."},
    {"code": "LOC_KUNJUNGAN", "name": "Ruang kunjungan",
     "description": "Ruang kunjungan — meja panjang, kaca pembatas, kursi plastik."},
]

GAMBIT_BIBLE = {
    "genre": "thriller psikologis, penjara",
    "lore": ("Lapas Kelas I Sukamiskin, Bandung, 2018-2023. Rehan Ardianto, mantan dosen teori "
             "permainan, dipenjara karena dijebak; Damar Wijaya, bos mafia, mengendalikan lapas dari dalam."),
    "rules": ["Damar tidak pernah mahatahu tanpa sebab yang bisa dilacak",
              "Komunikasi Rehan realistis untuk penjara Indonesia",
              "Santoso mati di Bab 17 — jangan muncul setelah itu kecuali flashback bertanda eksplisit"],
    "timeline": [],
    "style": artist_mod.WEBTOON_STYLE,
}

#: One extra LLM call (generic episodes only): list the characters and
#: places named in the pasted text, so Agent 1 has codes to use — its
#: prompt forbids any code it was not given. Appearance is described
#: ONLY from what the text says; anything missing stays
#: "tidak dideskripsikan" (never invented).
MANHWA_CAST_SYSTEM = (
    "You are the casting assistant for a manhwa studio. Return ONLY JSON: "
    '{"characters": [{"code": "CHR_01", "name": str, "identity": {"hair": str, "eyes": str, '
    '"face": str, "body": str}, "outfits": {"default": str}}], '
    '"locations": [{"code": "LOC_01", "name": str, "description": str}]}. '
    "List every named character who appears or speaks in the episode text (max 8), "
    "with codes CHR_01, CHR_02, ... in order of first appearance. List every distinct "
    "place (max 6), codes LOC_01, LOC_02, ... . Describe each character's appearance "
    "ONLY from what the text says; write \"tidak dideskripsikan\" for any feature the "
    "text does not give. Do not invent names, places, or looks."
)


def _is_gambit(judul: str, episode_text: str) -> bool:
    """Gambit = Tuan's Prisoner's Gambit episode: the judul says so, or
    the text names its protagonist / antagonist."""
    if "gambit" in judul.casefold():
        return True
    lowered = episode_text.casefold()
    return "rehan" in lowered or "damar" in lowered


def _transient_character(c: dict) -> Character:
    """A Character row that is never persisted — prompt_block only reads
    code/name/identity/outfits/state, all supplied here."""
    return Character(project_id=0, code=c["code"], name=c["name"],
                     identity=dict(c.get("identity") or {}),
                     outfits=dict(c.get("outfits") or {}),
                     expressions=list(c.get("expressions") or []),
                     state=dict(c.get("state") or {}))


def _transient_location(x: dict) -> Location:
    return Location(project_id=0, code=x["code"], name=x["name"],
                    description=str(x.get("description") or ""))


def _extract_cast(provider, episode_text: str) -> tuple[list, list]:
    """Generic episodes: one LLM call listing the cast + places in the
    pasted text. Validates the shape — Agent 1 cannot use a code it was
    not given, so a bad list here fails loudly instead of silently."""
    raw = provider.complete_json(
        "manhwa_cast", MANHWA_CAST_SYSTEM,
        "Episode text:\n" + episode_text, {"episode_text": episode_text})
    if not isinstance(raw, dict):
        raise ValueError("manhwa_cast returned a non-object")
    chars, locs = raw.get("characters") or [], raw.get("locations") or []
    if not isinstance(chars, list) or not chars:
        raise ValueError("manhwa_cast returned no characters")
    seen: set[str] = set()
    clean_chars = []
    for c in chars[:8]:
        if not isinstance(c, dict):
            continue
        code = str(c.get("code") or "").strip().upper()
        name = str(c.get("name") or "").strip()
        if not code or not name or code in seen or not re.fullmatch(r"[A-Z][A-Z0-9_]*", code):
            continue
        seen.add(code)
        ident = c.get("identity") or {}
        if not isinstance(ident, dict):
            ident = {}
        clean_chars.append({
            "code": code, "name": name,
            "identity": {k: str(ident.get(k) or "tidak dideskripsikan")
                         for k in ("hair", "eyes", "face", "body")},
            "outfits": dict(c.get("outfits") or {}),
            "state": dict(c.get("state") or {}),
        })
    if not clean_chars:
        raise ValueError("manhwa_cast returned no usable characters")
    clean_locs = []
    for x in locs[:6]:
        if not isinstance(x, dict):
            continue
        code = str(x.get("code") or "").strip().upper()
        name = str(x.get("name") or "").strip()
        if not code or not name or code in seen or not re.fullmatch(r"[A-Z][A-Z0-9_]*", code):
            continue
        seen.add(code)
        clean_locs.append({"code": code, "name": name,
                           "description": str(x.get("description") or "")})
    if not clean_locs:
        clean_locs = [{"code": "LOC_01", "name": "Tidak disebutkan",
                       "description": "Latar tidak disebutkan dalam teks."}]
    return clean_chars, clean_locs


def _script_to_panels(script) -> list:
    """Script (Agent 1) -> transient Panel rows. Same mapping as the
    pipeline's _step_script, but nothing is persisted."""
    panels = []
    idx = 0
    for sc_no, scene in enumerate(script.scenes, 1):
        for shot in scene.shots:
            panels.append(Panel(
                episode_id=0, index=idx, scene_no=sc_no,
                spec={k: v for k, v in shot.model_dump().items() if k != "lines"},
                dialog=[ln.model_dump() for ln in shot.lines]))
            idx += 1
    return panels


def manhwa_frame_prompts(factory, settings, payload: dict, command_id: str = "",
                         text=None) -> dict:
    """manhwa_frame_prompts (v3.2): pasted episode text -> Agent 1 script
    (Lebrel) -> Agent 3 frame prompts (pure code) -> mirror doc
    `manhwa-<request_id>`. Idempotent on command_id. Panels are
    transient; nothing is persisted to the DB. `text` is a test-only
    provider override.

    LLM calls per episode: Gambit = 1 (script only, cast is the locked
    bible); other episodes = 2 (cast extraction + script)."""
    prior = _prior_command_result(factory, command_id)
    if prior is not None:
        return dict(prior, already=True)
    episode_text = str(payload.get("episode_text") or "").strip()
    if not episode_text:
        raise ValueError("manhwa_frame_prompts needs payload.episode_text")
    if len(episode_text) > MANHWA_MAX_EPISODE_CHARS:
        raise ValueError(
            f"manhwa_frame_prompts episode_text too long ({len(episode_text)} chars, "
            f"max {MANHWA_MAX_EPISODE_CHARS})")
    judul = str(payload.get("judul") or "").strip()
    provider = text if text is not None else make_text(settings)
    request_id = _request_id(command_id)
    doc_id = f"manhwa-{request_id}"
    try:
        is_gambit = _is_gambit(judul, episode_text)
        if is_gambit:
            cast_dicts = [dict(c) for c in GAMBIT_CAST]
            loc_dicts = [dict(x) for x in GAMBIT_LOCS]
            bible = dict(GAMBIT_BIBLE)
        else:
            cast_dicts, loc_dicts = _extract_cast(provider, episode_text)
            bible = {"genre": "", "lore": "", "rules": [], "timeline": [],
                     "style": artist_mod.WEBTOON_STYLE}
        script = writer_mod.write_script(provider, episode_text, bible,
                                         cast_dicts, loc_dicts)
        panels = _script_to_panels(script)
        cast_by_code = {c["code"]: _transient_character(c) for c in cast_dicts}
        locs = {x["code"]: _transient_location(x) for x in loc_dicts}
        # s=None: no consistency gate — a pasted test episode has no
        # approved references; the gate lives in the full pipeline.
        batches = artist_mod.scene_frame_batches(
            artist_mod.WEBTOON_STYLE, panels, cast_by_code, locs, s=None)
        summaries = {i + 1: sc.summary for i, sc in enumerate(script.scenes)}
        scenes = [{"scene_no": b.scene_no,
                   "summary": summaries.get(b.scene_no, ""),
                   "frame_count": len(b.frames),
                   "prompts": list(b.prompts),
                   "moments": [f.moment for f in b.frames]} for b in batches]
        # Studio composition (AI Manga Studio model): planning + composed
        # pages + drawing briefs. Backwards-compatible: scenes/frames above
        # are unchanged; the new keys are additive only.
        episode_number = payload.get("episode_number")
        try:
            episode_number = int(episode_number) if episode_number is not None else None
        except (TypeError, ValueError):
            episode_number = None
        synopsis = " ".join(summaries.get(n, "") for n in sorted(summaries)[:2])[:500]
        project_slug = str(payload.get("project_slug") or "").strip()
        planning = None
        if project_slug:
            try:
                planning = studio_mod.plan_from_project(
                    factory, project_slug, episode_number, judul, synopsis,
                    extra_characters=cast_dicts, extra_locations=loc_dicts)
            except Exception as e:  # unknown project: fall back to episode-level planning
                log.warning("manhwa_frame_prompts: plan_from_project(%r) failed: %s",
                            project_slug, e)
        if planning is None:
            planning = studio_mod.plan_from_cast(
                cast_dicts, loc_dicts, episode_number=episode_number,
                title=judul, synopsis=synopsis, genre=bible.get("genre", ""))
        names = {c["code"]: c["name"] for c in cast_dicts}
        composed = studio_mod.compose_episode(batches, planning, episode_title=judul, names=names)
        result = {"request_id": request_id, "doc": doc_id, "judul": judul,
                  "is_gambit": is_gambit,
                  "episode_excerpt": episode_text[:500],
                  "scenes": scenes, "total_scenes": len(scenes),
                  "total_frames": sum(len(b.frames) for b in batches),
                  "planning": planning, "pages": composed["pages"],
                  "briefs": composed["briefs"],
                  "total_panels": composed["total_panels"],
                  "total_pages": composed["total_pages"],
                  "style_preset": composed["style_preset"],
                  "volume": composed["volume"]}
    except Exception as e:
        # Mirror the failure so the app shows it instead of waiting
        # forever; the command is still marked failed by the mailbox,
        # and a retry with the same command_id re-runs (nothing was
        # recorded done).
        Mailbox(settings).mirror_doc(doc_id, {
            "type": "manhwa_frame_prompts", "request_id": request_id,
            "judul": judul, "error": redact(str(e))})
        raise
    mirror = Mailbox(settings).mirror_doc(doc_id, dict(
        {"type": "manhwa_frame_prompts"}, **result))
    result = dict(result, mirror=mirror)
    _record_command(factory, command_id, "manhwa_frame_prompts", result)
    return result


def _create_project_from_production_doc(factory, settings, payload: dict,
                                       command_id: str = "") -> dict:
    """buat_proyek (v3): ONE Bible column holding the full production doc.
    The doc is parsed into characters (with voice samples), setting,
    locations and a REAL per-chapter outline (arc_outlines rows grouped
    in arcs). Zero parsed chapters (or zero characters) -> the project is
    created as needs_attention with the cause — an outline is NEVER
    invented as a fallback."""
    bible_text = str(payload.get("bible") or "")
    parsed = bible_parse_mod.parse_production_doc(bible_text)
    # Template-filler chapters are not real chapters: drop them.
    for arc in parsed["arcs"]:
        arc["chapters"] = [
            ch for ch in arc["chapters"]
            if not bible_parse_mod.contains_template_filler(
                (ch.get("goal") or "") + " " + " ".join(ch.get("beats") or []))]
    parsed["arcs"] = [a for a in parsed["arcs"] if a["chapters"]]
    for i, arc in enumerate(parsed["arcs"], start=1):
        arc["arc_number"] = i
    parsed["chapter_count"] = sum(len(a["chapters"]) for a in parsed["arcs"])
    title = str(payload.get("judul") or payload.get("title")
                or parsed["title"] or "").strip()
    slug = slugify(payload.get("slug") or title)
    genre = str(payload.get("genre") or "novel")
    premise = parsed["premise"] or str(payload.get("premise") or "")
    schedule_raw = payload.get("schedule")
    if isinstance(schedule_raw, str):
        try:
            schedule_raw = json.loads(schedule_raw)
        except (ValueError, TypeError):
            schedule_raw = None
    schedule = parse_schedule(schedule_raw if isinstance(schedule_raw, dict) else None)
    problems: list[str] = []
    if parsed["chapter_count"] == 0:
        problems.append("dokumen produksi tidak menghasilkan outline bab "
                        "(0 bab terparse dari OUTLINE PER BAB)")
    if not parsed["characters"]:
        problems.append("dokumen produksi tidak menghasilkan tokoh "
                        "(0 tokoh terparse dari TOKOH UTAMA)")
    existing = _get_project(factory, slug)
    if existing is not None:
        with session_scope(factory) as s:
            bible = s.scalar(select(StoryBible).where(
                StoryBible.project_id == existing.id))
            stored = (bible.lore if bible else "") or ""
            if stored.strip() and stored.strip() != bible_text.strip():
                raise ValueError(
                    f"project {slug} already exists with a different Story Bible — "
                    "use a new slug (the Bible is never overwritten silently)")
        mirror_project(factory, settings, slug)
        return {"project": slug, "status": existing.bridge_status, "created": False}
    status = "needs_attention" if problems else "aktif"
    reason = "; ".join(problems)
    with session_scope(factory) as s:
        project = Project(slug=slug, name=title or slug, genre=genre,
                          project_type="novel", premise=premise, template="",
                          schedule_json=json.dumps(schedule),
                          bridge_status=status, bridge_reason=reason)
        s.add(project)
        s.flush()
        s.add(StoryBible(project_id=project.id, lore=bible_text,
                         style=parsed["setting"],
                         world_rules=parsed["world_rules"]))
        seen_codes: set[str] = set()
        for i, ch in enumerate(parsed["characters"]):
            name = str(ch.get("name") or "").strip()
            if not name:
                continue
            code = slugify(name)[:30] or f"chr-{i + 1:03d}"
            base, n = code, 1
            while code in seen_codes:
                n += 1
                code = f"{base}-{n}"
            seen_codes.add(code)
            s.add(Character(project_id=project.id, code=code, name=name,
                            identity={"description": str(ch.get("description") or ""),
                                      "role": str(ch.get("role") or ""),
                                      "voice_sample": list(ch.get("voice_sample") or [])}))
        seen_locs: set[str] = set()
        for i, loc in enumerate(parsed["locations"]):
            name = str(loc.get("name") or "").strip()
            if not name:
                continue
            code = slugify(name)[:30] or f"loc-{i + 1:03d}"
            base, n = code, 1
            while code in seen_locs:
                n += 1
                code = f"{base}-{n}"
            seen_locs.add(code)
            s.add(Location(project_id=project.id, code=code, name=name,
                           description=str(loc.get("description") or "")))
        for arc in parsed["arcs"]:
            s.add(ArcOutline(project_id=project.id,
                             arc_number=int(arc["arc_number"]),
                             title=str(arc.get("title") or ""),
                             chapters=list(arc.get("chapters") or [])))
        active = s.scalar(select(func.count()).select_from(Project).where(
            Project.bridge_status == "aktif")) or 0
        stagger = min(int(active) - 1, 8) * 15
        project.next_due_at = _utc_naive(
            _next_publish(schedule, datetime.now(timezone.utc), stagger))
    mirror_project(factory, settings, slug)
    if problems:
        mirror_attention(factory, settings, slug, "needs_attention", reason)
    return {"project": slug, "status": status, "created": True,
            "chapters": parsed["chapter_count"],
            "characters": len(parsed["characters"]),
            "next_due_at": _get_project(factory, slug).next_due_at.isoformat()}


# ------------------------------------------------------------------ commands
def create_bridge_project(factory, settings, payload: dict, command_id: str = "") -> dict:
    """buat_proyek: store Tuan's input verbatim. Idempotent on slug: a
    repeat with the same slug returns the existing project; a different
    bible for the same slug is a conflict (never silently overwritten).

    v3 payload: {judul, genre, bible (full production-doc text), jadwal}
    — parsed into characters, setting and a real per-chapter outline.
    The old payload {title, bible_text, template, characters} still works.
    """
    if isinstance(payload.get("bible"), str) and payload.get("bible", "").strip():
        return _create_project_from_production_doc(
            factory, settings, payload, command_id)
    slug = slugify(payload.get("slug") or payload.get("title") or "")
    title = str(payload.get("title") or slug)
    genre = str(payload.get("genre") or "novel")
    premise = str(payload.get("premise") or "")
    bible_text = str(payload.get("bible_text") or "")
    template = str(payload.get("template") or "")
    characters = payload.get("characters") or []
    if not bible_text.strip():
        raise ValueError("buat_proyek needs a Story Bible (bible_text) from Tuan")
    if not characters:
        raise ValueError("buat_proyek needs at least one character (tokoh)")
    schedule_raw = payload.get("schedule")
    if isinstance(schedule_raw, str):
        try:
            schedule_raw = json.loads(schedule_raw)
        except (ValueError, TypeError):
            schedule_raw = None
    schedule = parse_schedule(schedule_raw if isinstance(schedule_raw, dict) else None)
    existing = _get_project(factory, slug)
    if existing is not None:
        with session_scope(factory) as s:
            bible = s.scalar(select(StoryBible).where(
                StoryBible.project_id == existing.id))
            stored = (bible.lore if bible else "") or ""
            if stored.strip() and stored.strip() != bible_text.strip():
                raise ValueError(
                    f"project {slug} already exists with a different Story Bible — "
                    "use a new slug (the Bible is never overwritten silently)")
        mirror_project(factory, settings, slug)
        return {"project": slug, "status": existing.bridge_status, "created": False}
    with session_scope(factory) as s:
        project = Project(slug=slug, name=title, genre=genre, project_type="novel",
                          premise=premise, template=template,
                          schedule_json=json.dumps(schedule),
                          bridge_status="aktif", bridge_reason="")
        s.add(project)
        s.flush()
        s.add(StoryBible(project_id=project.id, lore=bible_text))
        seen_codes: set[str] = set()
        for i, ch in enumerate(characters):
            name = str((ch or {}).get("name") or "").strip()
            if not name:
                continue
            code = slugify(name)[:30] or f"chr-{i + 1:03d}"
            base, n = code, 1
            while code in seen_codes:
                n += 1
                code = f"{base}-{n}"
            seen_codes.add(code)
            s.add(Character(project_id=project.id, code=code, name=name,
                            identity={"description": str((ch or {}).get("description") or "")}))
        # Stagger the first run: each active project starts 15 min after the
        # previous one, so stories never spike together (§4.4).
        active = s.scalar(select(func.count()).select_from(Project).where(
            Project.bridge_status == "aktif")) or 0
        stagger = min(int(active) - 1, 8) * 15
        project.next_due_at = _utc_naive(
            _next_publish(schedule, datetime.now(timezone.utc), stagger))
    mirror_project(factory, settings, slug)
    return {"project": slug, "status": "aktif", "created": True,
            "next_due_at": _get_project(factory, slug).next_due_at.isoformat()}


def pause_project(factory, settings, slug: str) -> dict:
    """jeda: stop scheduling + pause queued/running jobs of the project."""
    project = _get_project(factory, slug)
    if project is None:
        raise ValueError(f"unknown project {slug}")
    with session_scope(factory) as s:
        proj = s.get(Project, project.id)
        proj.bridge_status = "jeda"
        proj.bridge_reason = ""
        jobs = s.scalars(select(Job).where(
            Job.project_slug == slug, Job.status.in_(("queued", "running")))).all()
        paused = 0
        for job in jobs:
            job.status = "paused"
            paused += 1
    mirror_project(factory, settings, slug)
    return {"project": slug, "status": "jeda", "paused_jobs": paused}


def resume_project(factory, settings, slug: str) -> dict:
    """lanjut: resume one project — or all of them when slug is '*'
    (also clears a global kill switch)."""
    if slug == "*":
        _set_flag(factory, "kill_switch", "0")
        resumed: list[str] = []
        with session_scope(factory) as s:
            projects = s.scalars(select(Project).where(
                Project.bridge_status.in_(("jeda", "dijeda")))).all()
            for proj in projects:
                proj.bridge_status = "aktif"
                proj.bridge_reason = ""
                resumed.append(proj.slug)
        for item in resumed:
            _resume_jobs_and_mirror(factory, settings, item)
        return {"project": "*", "status": "aktif", "resumed": resumed}
    project = _get_project(factory, slug)
    if project is None:
        raise ValueError(f"unknown project {slug}")
    with session_scope(factory) as s:
        proj = s.get(Project, project.id)
        proj.bridge_status = "aktif"
        proj.bridge_reason = ""
    _resume_jobs_and_mirror(factory, settings, slug)
    return {"project": slug, "status": "aktif"}


def _resume_jobs_and_mirror(factory, settings, slug: str) -> None:
    with session_scope(factory) as s:
        proj = s.scalar(select(Project).where(Project.slug == slug))
        if proj is None:
            return
        schedule = {}
        try:
            schedule = json.loads(proj.schedule_json or "{}")
        except (ValueError, TypeError):
            schedule = {}
        proj.next_due_at = _utc_naive(_next_publish(parse_schedule(schedule),
                                              datetime.now(timezone.utc)))
        jobs = s.scalars(select(Job).where(
            Job.project_slug == slug, Job.status == "paused")).all()
        for job in jobs:
            job.status = "queued"
    mirror_project(factory, settings, slug)


def revise_episode(factory, settings, payload: dict, command_id: str = "") -> dict:
    """revisi_episode: reset the draft so the Writer drafts it fresh, with
    Tuan's note attached to the premise. The old text is kept under
    script.previous_text — nothing is deleted. Idempotent: a second run
    with the same note does not reset twice."""
    slug = slugify(payload.get("project") or "")
    chapter = int(payload.get("chapter") or payload.get("episode_number") or 0)
    note = str(payload.get("note") or "").strip()
    if not slug or chapter <= 0:
        raise ValueError("revisi_episode needs project + chapter")
    if not note:
        raise ValueError("revisi_episode needs a note (catatan)")
    project = _get_project(factory, slug)
    if project is None:
        raise ValueError(f"unknown project {slug}")
    with session_scope(factory) as s:
        ep = s.scalar(select(Episode).where(
            Episode.project_id == project.id, Episode.number == chapter))
        if ep is None:
            raise ValueError(f"unknown episode {slug} chapter {chapter}")
        script = dict(ep.script or {})
        if script.get("revision_note") == note and ep.status == "draft":
            return {"project": slug, "chapter": chapter, "status": "draft",
                    "already": True}
        old_text = script.get("text") or ""
        ep.script = {"previous_text": old_text, "revision_note": note}
        ep.status = "draft"
        if f"Revisi: {note}" not in (ep.premise or ""):
            ep.premise = ((ep.premise or "") + f"\nRevisi: {note}").strip()
    job_id = jobs_mod.create_job(
        factory, slug, "produce_chapter", target=f"chapter:{chapter}",
        payload={"chapter": chapter, "note": note}, command_id=command_id or None)
    Mailbox(settings).mirror_chapter(factory, _episode_id(factory, slug, chapter))
    return {"project": slug, "chapter": chapter, "job_id": job_id, "status": "draft"}


def _episode_id(factory, slug: str, chapter: int) -> int:
    with session_scope(factory) as s:
        project = s.scalar(select(Project).where(Project.slug == slug))
        ep = s.scalar(select(Episode).where(
            Episode.project_id == project.id, Episode.number == chapter))
        return ep.id if ep else 0


def kill_switch(factory, settings) -> dict:
    """kill_switch_global: stop everything. One-way in this pass: resume
    with lanjut '*' (or per project)."""
    _set_flag(factory, "kill_switch", "1")
    paused_projects: list[str] = []
    with session_scope(factory) as s:
        projects = s.scalars(select(Project).where(
            Project.bridge_status.in_(("aktif", "jeda", "needs_attention")))).all()
        for proj in projects:
            proj.bridge_status = "dijeda"
            proj.bridge_reason = "kill_switch_global"
            paused_projects.append(proj.slug)
        jobs = s.scalars(select(Job).where(
            Job.status.in_(("queued", "running")))).all()
        paused_jobs = 0
        for job in jobs:
            job.status = "paused"
            paused_jobs += 1
    for item in paused_projects:
        mirror_project(factory, settings, item)
    Mailbox(settings).mirror_doc("bridge-global", {
        "type": "global", "kill_switch": True,
        "projects_paused": paused_projects})
    return {"kill_switch": True, "projects": paused_projects,
            "paused_jobs": paused_jobs}


# ------------------------------------------------------------------ scheduler
def expire_if_needed(factory, settings, now: datetime | None = None) -> bool:
    """CRON_HARD_EXPIRY (§5): once past the deadline, expire every bridge
    project to 'dijeda' and remember it. Returns True when expired."""
    now = now or datetime.now(timezone.utc)
    if now < settings.cron_hard_expiry:
        return False
    if _get_flag(factory, "expired") == "1":
        return True
    _set_flag(factory, "expired", "1")
    expired: list[str] = []
    with session_scope(factory) as s:
        projects = s.scalars(select(Project).where(
            Project.bridge_status.in_(("aktif", "jeda", "needs_attention")))).all()
        for proj in projects:
            proj.bridge_status = "dijeda"
            proj.bridge_reason = "cron_expired"
            expired.append(proj.slug)
        jobs = s.scalars(select(Job).where(
            Job.status.in_(("queued", "running")))).all()
        for job in jobs:
            job.status = "paused"
    for item in expired:
        mirror_project(factory, settings, item)
    log.warning("CRON_HARD_EXPIRY reached — %d project(s) dijeda, no new production",
                len(expired))
    return True


def schedule_due_projects(factory, settings, now: datetime | None = None) -> dict:
    """Per-story cron (§4.4): enqueue the next chapter for every due,
    active project. Never raises (the worker loop must survive it)."""
    now = now or datetime.now(timezone.utc)
    try:
        if expire_if_needed(factory, settings, now):
            return {"status": "expired", "enqueued": []}
        if _get_flag(factory, "kill_switch") == "1":
            return {"status": "killed", "enqueued": []}
        enqueued: list[dict] = []
        with session_scope(factory) as s:
            due = s.scalars(select(Project).where(
                Project.bridge_status == "aktif",
                Project.next_due_at.is_not(None),
                Project.next_due_at <= _utc_naive(now))).all()
            due_slugs = [p.slug for p in due]
        for slug in due_slugs:
            try:
                enqueued.append(_enqueue_next_chapter(factory, settings, slug, now))
            except Exception as e:  # noqa: BLE001 - one bad project must not stop the rest
                log.warning("schedule %s failed: %s", slug, redact(str(e)))
        return {"status": "ok", "enqueued": [e for e in enqueued if e]}
    except Exception as e:  # noqa: BLE001 - scheduler must never kill the worker
        log.warning("scheduler failed: %s", redact(str(e)))
        return {"status": "error", "reason": redact(str(e)), "enqueued": []}


def _enqueue_next_chapter(factory, settings, slug: str, now: datetime) -> dict | None:
    project = _get_project(factory, slug)
    if project is None:
        return None
    schedule = parse_schedule(json.loads(project.schedule_json or "{}")
                              if project.schedule_json else {})
    if ready_episode_count(factory, project.id) >= schedule["max_ahead"]:
        log.info("schedule %s: max_ahead %d reached — waiting", slug, schedule["max_ahead"])
        return None
    with session_scope(factory) as s:
        busy = s.scalar(select(func.count()).select_from(Job).where(
            Job.project_slug == slug, Job.kind == "produce_chapter",
            Job.status.in_(("queued", "running"))))
        if busy:
            return None
    chapter = next_chapter_number(factory, slug)
    job_id = jobs_mod.create_job(
        factory, slug, "produce_chapter", target=f"chapter:{chapter}",
        payload={"chapter": chapter, "premise": project.premise or ""})
    per_day = schedule["episodes_per_day"]
    interval_hours = 24.0 / per_day
    with session_scope(factory) as s:
        proj = s.get(Project, project.id)
        # Several episodes/day: space them evenly (next = now + interval).
        # One/day: next publish hour.
        if per_day > 1:
            proj.next_due_at = _utc_naive(now + timedelta(hours=interval_hours))
        else:
            proj.next_due_at = _utc_naive(_next_publish(schedule, now))
    mirror_project(factory, settings, slug)
    return {"project": slug, "chapter": chapter, "job_id": job_id}
