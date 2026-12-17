"""Secrets: where credentials live and how errors stay redacted.

Rules (locked spec): keys are NEVER stored in the repo, log or commit.
The API token comes from the NOVELOS_API_TOKEN env var, or from the file
<repo>/secrets/api-token (chmod 600, created by deploy/bootstrap.sh).
Service-account JSON keys live in <repo>/secrets/ and are only ever read
by the module that needs them, never logged, never printed.
"""

from __future__ import annotations

import re
from pathlib import Path

from novelos.config import Settings

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SECRETS_DIR = REPO_ROOT / "secrets"
API_TOKEN_FILE = SECRETS_DIR / "api-token"

# Anything that looks like a credential value gets masked in logs/errors.
_REDACT_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),  # Google API key
    re.compile(r"ya29\.[0-9A-Za-z_\-]+"),  # OAuth access token
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r'"private_key"\s*:\s*"[^"]*"'),
    re.compile(r'"private_key_id"\s*:\s*"[^"]*"'),
    re.compile(r'"client_email"\s*:\s*"[^"]*"'),
)


def redact(text: str) -> str:
    """Mask credential-looking values in a log line / error message."""
    if not text:
        return text
    out = text
    for pat in _REDACT_PATTERNS:
        out = pat.sub("[redacted]", out)
    return out


def resolve_api_token(settings: Settings) -> str:
    """Env var wins; otherwise the secrets file. Empty string = not configured."""
    if settings.api_token:
        return settings.api_token
    try:
        return API_TOKEN_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def key_status(path: str | Path) -> dict:
    """Presence of a service-account key file, WITHOUT reading its content."""
    p = Path(path)
    if not p.is_absolute():
        p = REPO_ROOT / p
    if p.exists():
        return {"present": True, "path": str(p), "size_bytes": p.stat().st_size}
    return {"present": False, "path": str(p), "size_bytes": 0}
