"""Settings come from environment variables only. API keys are never stored in files or logged."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


def parse_cron_hard_expiry(raw: str) -> datetime:
    """Parse CRON_HARD_EXPIRY (ISO-8601). Raises ValueError on bad input —
    a wrong expiry must fail loudly at startup, never silently run forever."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("CRON_HARD_EXPIRY is empty")
    candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    value = datetime.fromisoformat(candidate)
    if value.tzinfo is None:
        raise ValueError(f"CRON_HARD_EXPIRY {raw!r} needs a timezone offset")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class Settings:
    database_url: str
    storage_dir: Path
    text_provider: str  # v3: lebrel only
    image_provider: str  # gemini | openrouter | pollinations (free, no key) | lebrel (paid, $0.009/image)
    tts_provider: str  # edge-tts (100% free, no key)
    tts_voice: str  # default Edge TTS voice name, e.g. id-ID-ArdiNeural
    gemini_text_model: str
    gemini_image_model: str
    openrouter_text_model: str
    openrouter_image_model: str
    pollinations_model: str  # free, no key: flux is the default image model
    lebrel_text_model: str  # e.g. lebrel/deepseek-v4.1-flash-uncensored (text only; $0.15/$0.60 per 1M tokens)
    lebrel_image_model: str  # e.g. lebrel/chroma1-hd (the only image model)
    lebrel_image_quality: str  # hd | standard (same price; hd = 1216x1792 portrait)
    max_regen_per_panel: int  # extra attempts after the first render
    max_cost_per_episode: float  # USD, compared against the estimated cost below
    est_cost_text: float  # USD per text call (0 on a free tier)
    est_cost_image: float  # USD per image call (0 on a free tier)
    est_cost_tts: float  # USD per TTS call (0 on a free tier)
    http_timeout: float
    # --- Fase 1 (autonomous backend) ---
    api_token: str  # from NOVELOS_API_TOKEN env; may be empty (resolved from secrets file by autonom)
    cap_chapter_usd: float  # per-chapter cost cap (USD); production pauses at paused_budget
    cap_day_usd: float  # per-day cost cap (USD) across all jobs
    firebase_project: str  # GCP project id for the Firestore mailbox
    firebase_key_path: str  # service-account JSON for the VM (may not exist yet)
    mailbox_collection: str  # Firestore collection for commands from Android
    mirror_collection: str  # Firestore collection for results mirrored to Android
    cron_hard_expiry: datetime  # SPEC v2 §5: after this, no new production (UTC)
    cap_stream_c_usd: float  # SPEC v2 §4.5: Stream C (Lebrel burn) total budget, USD
    drive_key_path: str  # service-account JSON for Google Drive (may not exist yet)
    drive_folder: str  # Drive folder name for auto-saved chapters / Story Bible
    drive_folder_id: str  # if set, upload into this Drive folder id instead
    worker_poll_seconds: float  # worker loop poll interval


def load_settings(env: dict | None = None) -> Settings:
    e = os.environ if env is None else env
    home = Path(e.get("NOVELOS_HOME", "data")).resolve()
    # Secrets live in <repo>/secrets (never in the repo, never in data/).
    repo_root = Path(__file__).resolve().parent.parent
    return Settings(
        database_url=e.get("DATABASE_URL", f"sqlite:///{home / 'novelos.db'}"),
        storage_dir=home / "storage",
        text_provider=e.get("NOVELOS_TEXT_PROVIDER", "lebrel"),
        image_provider=e.get("NOVELOS_IMAGE_PROVIDER", "pollinations"),
        tts_provider=e.get("NOVELOS_TTS_PROVIDER", "edge-tts"),
        tts_voice=e.get("NOVELOS_TTS_VOICE", "id-ID-ArdiNeural"),
        # Model names are defaults only: check the provider's current model list and override.
        # gemini-2.5-flash / gemini-2.5-flash-image are retired for new users (404 since 2026-11-14);
        # the current models are gemini-3.8-flash (text) and gemini-3.1-flash-image (image, paid).
        gemini_text_model=e.get("GEMINI_TEXT_MODEL", "gemini-3.8-flash"),
        gemini_image_model=e.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image"),
        openrouter_text_model=e.get("OPENROUTER_TEXT_MODEL", "google/gemini-2.5-flash"),
        openrouter_image_model=e.get("OPENROUTER_IMAGE_MODEL", "google/gemini-2.5-flash-image"),
        pollinations_model=e.get("POLLINATIONS_MODEL", "flux"),
        lebrel_text_model=e.get("LEBREL_TEXT_MODEL", "lebrel/deepseek-v4.1-flash-uncensored"),
        lebrel_image_model=e.get("LEBREL_IMAGE_MODEL", "lebrel/chroma1-hd"),
        lebrel_image_quality=e.get("LEBREL_IMAGE_QUALITY", "hd"),
        max_regen_per_panel=int(e.get("NOVELOS_MAX_REGEN", "2")),
        max_cost_per_episode=float(e.get("NOVELOS_MAX_COST_USD", "0.50")),
        est_cost_text=float(e.get("NOVELOS_EST_COST_TEXT", "0")),
        est_cost_image=float(e.get("NOVELOS_EST_COST_IMAGE", "0")),
        est_cost_tts=float(e.get("NOVELOS_EST_COST_TTS", "0")),
        http_timeout=float(e.get("NOVELOS_HTTP_TIMEOUT", "120")),
        # Fase 1 (autonomous backend)
        api_token=e.get("NOVELOS_API_TOKEN", ""),
        cap_chapter_usd=float(e.get("NOVELOS_CAP_CHAPTER_USD", "1.00")),
        cap_day_usd=float(e.get("NOVELOS_CAP_DAY_USD", "5.00")),
        firebase_project=e.get("NOVELOS_FIREBASE_PROJECT", "gen-lang-client-0936734513"),
        firebase_key_path=e.get(
            "NOVELOS_FIREBASE_KEY", str(repo_root / "secrets" / "firebase-service-account.json")
        ),
        mailbox_collection=e.get("NOVELOS_MAILBOX_COLLECTION", "novelos_mailbox"),
        mirror_collection=e.get("NOVELOS_MIRROR_COLLECTION", "novelos_mirror"),
        # SPEC v2 §5: hard stop for all production cron. Default 3 Dec 2026
        # 22:00 WIB (buffer before the Lebrel trial ends ~4 Dec). After this
        # the scheduler expires every bridge project to 'dijeda' and starts
        # nothing new. Changeable via env, never past the trial end.
        cron_hard_expiry=parse_cron_hard_expiry(
            e.get("NOVELOS_CRON_HARD_EXPIRY", "2026-12-03T22:00:00+07:00")),
        cap_stream_c_usd=float(e.get("NOVELOS_CAP_STREAM_C_USD", "15.00")),
        drive_key_path=e.get(
            "NOVELOS_DRIVE_KEY", str(repo_root / "secrets" / "google-drive-service-account.json")
        ),
        drive_folder=e.get("NOVELOS_DRIVE_FOLDER", "NovelOS"),
        drive_folder_id=e.get("NOVELOS_DRIVE_FOLDER_ID", ""),
        worker_poll_seconds=float(e.get("NOVELOS_WORKER_POLL_SECONDS", "5")),
    )
