"""Database schema. SQLite by default (zero setup); set DATABASE_URL for PostgreSQL."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    genre: Mapped[str] = mapped_column(String(80), default="fantasy")
    # Room key that produces this project's episodes ("manhwa" | "explainer").
    # Added in langkah 3; old DBs gain the column via ensure_project_type_column().
    project_type: Mapped[str] = mapped_column(String(40), default="manhwa")
    # Fase 2 (novel room): per-project chapter target length, in words.
    # Old DBs gain the column via ensure_project_chapter_target_column().
    chapter_target_words: Mapped[int] = mapped_column(Integer, default=1500)
    # SPEC v2 §4 (bridge): the app's input for a story. Old DBs gain these
    # columns via ensure_bridge_columns().
    premise: Mapped[str] = mapped_column(Text, default="")  # premis awal dari Tuan
    template: Mapped[str] = mapped_column(Text, default="")  # template cerita dari Tuan
    schedule_json: Mapped[str] = mapped_column(Text, default="{}")  # JSON: publish_hour_wib, episodes_per_day, max_ahead
    bridge_status: Mapped[str] = mapped_column(String(20), default="aktif")  # aktif | jeda | dijeda | needs_attention
    bridge_reason: Mapped[str] = mapped_column(Text, default="")  # why needs_attention / dijeda
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BridgeState(Base):
    """Global bridge flags (SPEC v2 §4.3/§5). One row per key:
    kill_switch ("0"/"1") and expired ("0"/"1")."""

    __tablename__ = "bridge_state"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(200), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class StoryBible(Base):
    __tablename__ = "story_bibles"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True)
    lore: Mapped[str] = mapped_column(Text, default="")
    world_rules: Mapped[list] = mapped_column(JSON, default=list)
    timeline: Mapped[list] = mapped_column(JSON, default=list)
    style: Mapped[str] = mapped_column(Text, default="")  # Style Bible, one per project


class Character(Base):
    __tablename__ = "characters"
    __table_args__ = (UniqueConstraint("project_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    code: Mapped[str] = mapped_column(String(40))  # e.g. CHR_KAEL_001
    name: Mapped[str] = mapped_column(String(120))
    identity: Mapped[dict] = mapped_column(JSON, default=dict)  # hair, eyes, face, body
    outfits: Mapped[dict] = mapped_column(JSON, default=dict)
    expressions: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[dict] = mapped_column(JSON, default=dict)  # injuries, location, timeline tag
    references: Mapped[list["CharacterReference"]] = relationship(back_populates="character", cascade="all, delete-orphan")


class CharacterReference(Base):
    __tablename__ = "character_references"
    id: Mapped[int] = mapped_column(primary_key=True)
    character_id: Mapped[int] = mapped_column(ForeignKey("characters.id"))
    path: Mapped[str] = mapped_column(String(500))  # relative to storage dir
    sha256: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(40), default="reference")  # reference | placeholder
    # Character-consistency gate (pola Agent Comic Kit + OpenManga): hanya
    # referensi "approved" yang boleh dipakai generate. Default "draft" supaya
    # referensi baru tidak lolos diam-diam sebelum Owner menyetujuinya.
    # Old DBs gain the column via ensure_character_reference_status_column().
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | approved
    character: Mapped[Character] = relationship(back_populates="references")


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (UniqueConstraint("project_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")


class Episode(Base):
    __tablename__ = "episodes"
    __table_args__ = (UniqueConstraint("project_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    number: Mapped[int] = mapped_column(Integer)
    premise: Mapped[str] = mapped_column(Text)
    # draft -> scripted -> storyboarded -> voiced -> rendered -> awaiting_approval -> approved -> exported
    # side states: needs_attention (shots failed QC), paused_budget (cost cap hit)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    script: Mapped[dict | None] = mapped_column(JSON, default=None)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    panels: Mapped[list["Panel"]] = relationship(back_populates="episode", order_by="Panel.index", cascade="all, delete-orphan")


class Panel(Base):
    __tablename__ = "panels"
    __table_args__ = (UniqueConstraint("episode_id", "index"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id"))
    index: Mapped[int] = mapped_column(Integer)
    scene_no: Mapped[int] = mapped_column(Integer, default=1)
    spec: Mapped[dict] = mapped_column(JSON, default=dict)  # characters, location, camera, emotion, description
    layout: Mapped[dict] = mapped_column(JSON, default=dict)  # height ratio, gap (Director)
    dialog: Mapped[list] = mapped_column(JSON, default=list)  # bubbles + sfx: a layer, never baked into images
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | passed | failed
    current_asset_id: Mapped[int | None] = mapped_column(ForeignKey("generated_assets.id", use_alter=True), default=None)
    episode: Mapped[Episode] = relationship(back_populates="panels")


class GeneratedAsset(Base):
    """Every render is a new immutable version; nothing is overwritten or deleted."""

    __tablename__ = "generated_assets"
    __table_args__ = (UniqueConstraint("panel_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    panel_id: Mapped[int] = mapped_column(ForeignKey("panels.id"))
    version: Mapped[int] = mapped_column(Integer)
    path: Mapped[str] = mapped_column(String(500))
    prompt: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(120))
    references: Mapped[list] = mapped_column(JSON, default=list)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ProductionJob(Base):
    __tablename__ = "production_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id"))
    step: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))  # ok | failed | skipped
    detail: Mapped[str] = mapped_column(Text, default="")
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QCReport(Base):
    __tablename__ = "qc_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    panel_id: Mapped[int] = mapped_column(ForeignKey("panels.id"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("generated_assets.id"))
    kind: Mapped[str] = mapped_column(String(20))  # automated | model
    passed: Mapped[bool] = mapped_column(default=False)
    issues: Mapped[list] = mapped_column(JSON, default=list)


class Job(Base):
    """Autonomous backend job queue (Fase 1). One row = one unit of work the
    worker executes. Idempotency: a job carrying a `command_id` (from the
    Firebase mailbox) is executed at most once (unique); each step is
    recorded once in `job_steps`, so a restart never redoes a finished step.
    Statuses: queued | running | paused_budget | awaiting_approval |
    needs_attention | done | failed.
    """

    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_slug: Mapped[str] = mapped_column(String(80), default="")
    kind: Mapped[str] = mapped_column(String(40))  # produce_chapter | export | selftest
    target: Mapped[str] = mapped_column(String(120), default="")  # e.g. "chapter:3"
    status: Mapped[str] = mapped_column(String(30), default="queued")
    cost_estimate: Mapped[float] = mapped_column(Float, default=0.0)
    cost_spent: Mapped[float] = mapped_column(Float, default=0.0)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, default=None)
    error: Mapped[str] = mapped_column(Text, default="")
    command_id: Mapped[str | None] = mapped_column(String(120), default=None, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class JobStep(Base):
    """One recorded step of a job. The (job_id, name) uniqueness is the
    idempotent guard: a step that already has a row is skipped on resume."""

    __tablename__ = "job_steps"
    __table_args__ = (UniqueConstraint("job_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    name: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))  # ok | failed | skipped
    detail: Mapped[str] = mapped_column(Text, default="")
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BudgetCharge(Base):
    """Persistent ledger of every reserved/spent cost. The per-day guard sums
    today's rows; the per-chapter guard sums a job's rows. Charges are
    recorded BEFORE the call they pay for, so the cap is never overshot."""

    __tablename__ = "budget_charges"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id"), default=None)
    day: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD (UTC)
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    what: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CanonProposal(Base):
    """A proposed change to a project's Story Bible (canon). Canon ONLY
    changes after the Owner approves the proposal; rejecting leaves the
    Story Bible untouched."""

    __tablename__ = "canon_proposals"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    diff: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. {"lore": "...", "timeline": [...]}
    status: Mapped[str] = mapped_column(String(20), default="proposed")  # proposed | approved | rejected
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class ArcOutline(Base):
    """A novel arc outline (Fase 2). The Architect runs ONCE per arc and the
    outline is stored here; later chapters in the same arc reuse it instead
    of re-running the Architect. `chapters` is a list of chapter dicts
    (number, title, goal, beats, characters, locations)."""

    __tablename__ = "arc_outlines"
    __table_args__ = (UniqueConstraint("project_id", "arc_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    arc_number: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(200), default="")
    chapters: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def make_engine(url: str):
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        # WAL: the worker and the API touch the same DB concurrently. WAL
        # lets readers proceed while the worker writes; synchronous=NORMAL
        # keeps the crash-safety WAL promises for this single-writer setup.
        from sqlalchemy import event

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.close()

    return engine


def ensure_project_type_column(engine) -> bool:
    """Add `projects.project_type` to a DB created before langkah 3.

    `create_all` only creates missing *tables*, never missing *columns*, so
    a pre-existing `data/novelos.db` would otherwise keep working but never
    gain the column. This ALTER is idempotent (no-op when the column already
    exists) and backfills old rows with the default 'manhwa'. The same
    statement works on SQLite and PostgreSQL. Returns True when it migrated.
    """
    from sqlalchemy import inspect, text

    if "project_type" in {c["name"] for c in inspect(engine).get_columns("projects")}:
        return False
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE projects ADD COLUMN project_type VARCHAR(40) NOT NULL DEFAULT 'manhwa'"))
    return True


def ensure_project_chapter_target_column(engine) -> bool:
    """Add `projects.chapter_target_words` (Fase 2, novel room) to a DB
    created before Fase 2. Idempotent; backfills old rows with 1500 words."""
    from sqlalchemy import inspect, text

    if "chapter_target_words" in {c["name"] for c in inspect(engine).get_columns("projects")}:
        return False
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE projects ADD COLUMN chapter_target_words INTEGER NOT NULL DEFAULT 1500"))
    return True


def ensure_character_reference_status_column(engine) -> bool:
    """Add `character_references.status` (character-consistency gate) to a DB
    created before the gate. Idempotent; backfills old rows with 'draft'
    (aman: referensi lama tidak langsung lolos, harus di-approve dulu)."""
    from sqlalchemy import inspect, text

    if "status" in {c["name"] for c in inspect(engine).get_columns("character_references")}:
        return False
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE character_references ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'draft'"))
    return True


def ensure_bridge_columns(engine) -> bool:
    """Add the SPEC v2 bridge columns to `projects` + the `bridge_state`
    table. Idempotent; backfills old rows with the defaults above."""
    from sqlalchemy import inspect, text

    changed = False
    cols = {c["name"] for c in inspect(engine).get_columns("projects")}
    wanted = {
        "premise": "ALTER TABLE projects ADD COLUMN premise TEXT NOT NULL DEFAULT ''",
        "template": "ALTER TABLE projects ADD COLUMN template TEXT NOT NULL DEFAULT ''",
        "schedule_json": "ALTER TABLE projects ADD COLUMN schedule_json TEXT NOT NULL DEFAULT '{}'",
        "bridge_status": "ALTER TABLE projects ADD COLUMN bridge_status VARCHAR(20) NOT NULL DEFAULT 'aktif'",
        "bridge_reason": "ALTER TABLE projects ADD COLUMN bridge_reason TEXT NOT NULL DEFAULT ''",
        "next_due_at": "ALTER TABLE projects ADD COLUMN next_due_at TIMESTAMP NULL",
    }
    with engine.begin() as conn:
        for name, stmt in wanted.items():
            if name not in cols:
                conn.execute(text(stmt))
                changed = True
    return changed


def init_db(engine) -> None:
    Base.metadata.create_all(engine)
    ensure_project_type_column(engine)
    ensure_project_chapter_target_column(engine)
    ensure_character_reference_status_column(engine)
    ensure_bridge_columns(engine)


def session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False)


@contextmanager
def session_scope(factory) -> Session:
    s = factory()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
