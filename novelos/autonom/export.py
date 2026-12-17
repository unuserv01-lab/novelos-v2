"""Chapter / canon text export (Fase 1).

Exports are plain text files under <storage>/exports/<project-slug>/ so the
Owner can paste them anywhere (Fizzo) without a tool. A new version is
written (bab-03-v2.txt) when the file already exists with different
content — exports never silently overwrite.
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select

from novelos.db import Episode, Project, StoryBible, session_scope


def chapter_text(factory, episode_id: int) -> tuple[str, str]:
    """Render an episode as text. Returns (filename, content)."""
    with session_scope(factory) as s:
        ep = s.get(Episode, episode_id)
        if ep is None:
            raise ValueError(f"unknown episode {episode_id}")
        project = s.get(Project, ep.project_id)
        slug = project.slug if project else "project"
        lines = [
            f"# {project.name if project else slug} — Bab {ep.number}",
            f"Status: {ep.status}",
            "",
            "## Premis",
            ep.premise or "",
            "",
        ]
        if isinstance(ep.script, dict) and ep.script:
            lines += ["## Naskah", "", json.dumps(ep.script, ensure_ascii=False, indent=2), ""]
        elif isinstance(ep.script, str) and ep.script:
            lines += ["## Naskah", "", ep.script, ""]
        else:
            lines += ["## Naskah", "", "(draf bab belum ditulis — Writer adalah Fase 2)", ""]
        return f"{slug}-bab-{ep.number:02d}.txt", "\n".join(lines)


def story_bible_text(factory, project_slug: str) -> tuple[str, str]:
    """Render a project's Story Bible as text. Returns (filename, content)."""
    with session_scope(factory) as s:
        project = s.scalar(select(Project).where(Project.slug == project_slug))
        if project is None:
            raise ValueError(f"unknown project {project_slug}")
        bible = s.scalar(select(StoryBible).where(StoryBible.project_id == project.id))
        lines = [f"# Story Bible — {project.name}", ""]
        if bible is None:
            lines.append("(Story Bible belum dibuat)")
        else:
            lines += ["## Lore", bible.lore or "", ""]
            lines += ["## Gaya", bible.style or "", ""]
            lines += ["## Aturan dunia", ""]
            for rule in bible.world_rules or []:
                lines.append(f"- {rule}")
            lines += ["", "## Linimasa", ""]
            for item in bible.timeline or []:
                lines.append(f"- {item}")
        return f"{project_slug}-story-bible.txt", "\n".join(lines) + "\n"


def write_export(storage_dir: str | Path, project_slug: str, filename: str,
                 content: str) -> Path:
    """Write an export file, versioned (never silently overwrites)."""
    outdir = Path(storage_dir) / "exports" / project_slug
    outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / filename
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return path
    version = 1
    while path.exists():
        version += 1
        stem, suffix = filename.rsplit(".", 1)
        path = outdir / f"{stem}-v{version}.{suffix}"
    path.write_text(content, encoding="utf-8")
    return path
