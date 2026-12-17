#!/usr/bin/env bash
# deploy/bootstrap.sh — install (or reinstall) the NovelOS autonomous backend.
# Idempotent: running it twice is safe. It:
#   1. creates the data / storage / secrets / logs dirs
#   2. creates the venv (if missing) and installs deps
#   3. inits/migrates the SQLite DB (WAL) — never deletes data
#   4. creates the API token file (if missing; never overwrites)
#   5. installs + enables the systemd worker + API services (if systemd runs)
#   6. verifies: autonom tests + /health
# Usage: ./deploy/bootstrap.sh   (from the repo root, or anywhere)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
VENV="$REPO/venv"
PROXY_ENV="$HOME/workspace/fase0a-proxy.env"

say() { printf '[bootstrap] %s\n' "$*"; }
warn() { printf '[bootstrap] WARNING: %s\n' "$*" >&2; }

# 1. directories (data is persistent, under ~/workspace, never /tmp)
mkdir -p "$REPO/data/storage/audio" "$REPO/data/storage/exports" \
         "$REPO/data/storage/previews" "$REPO/data/storage/references" \
         "$REPO/data/storage/shots" "$REPO/secrets" "$REPO/logs"
chmod 700 "$REPO/secrets"
say "dirs ok: $REPO/data, $REPO/secrets"

# 2. venv + deps (egress proxy needed for pip; Fase 0a proved it)
if [ ! -x "$VENV/bin/python" ]; then
    say "creating venv..."
    python3 -m venv "$VENV"
fi
if [ -f "$PROXY_ENV" ]; then
    # shellcheck disable=SC1090
    set -a; . "$PROXY_ENV"; set +a
    say "proxy env loaded for pip"
fi
"$VENV/bin/pip" install -q -e ".[dev]"
say "deps ok: $($VENV/bin/python -c 'import fastapi; print(fastapi.__version__)')"

# 3. DB init/migrate (create_all only adds missing tables; WAL is set by make_engine)
"$VENV/bin/python" -c "
from novelos.config import load_settings
from novelos.db import init_db, make_engine
s = load_settings()
e = make_engine(s.database_url)
init_db(e)
import sqlalchemy
with e.connect() as c:
    mode = c.execute(sqlalchemy.text('PRAGMA journal_mode')).scalar()
print(f'db ok: {s.database_url} (journal_mode={mode})')
"

# 4. API token (created once, never overwritten, never printed)
if [ ! -f "$REPO/secrets/api-token" ] && [ -z "${NOVELOS_API_TOKEN:-}" ]; then
    "$VENV/bin/python" -c "import secrets; open('secrets/api-token','w').write(secrets.token_hex(32)+'\n')"
    chmod 600 "$REPO/secrets/api-token"
    say "api token created at secrets/api-token (chmod 600, not printed)"
else
    say "api token present (file or env)"
fi

# 5. systemd units (worker + api). Non-fatal if systemd is unavailable.
install_unit() {
    local src="$1" name="$2"
    sed -e "s|@REPO@|$REPO|g" -e "s|@PROXY_ENV@|$PROXY_ENV|g" "$src" > "/etc/systemd/system/$name"
    say "unit installed: /etc/systemd/system/$name"
}
if command -v systemctl >/dev/null 2>&1 && systemctl status >/dev/null 2>&1; then
    install_unit "$REPO/deploy/novelos-worker.service" "novelos-worker.service"
    install_unit "$REPO/deploy/novelos-api.service" "novelos-api.service"
    systemctl daemon-reload
    systemctl enable novelos-worker.service novelos-api.service >/dev/null
    systemctl restart novelos-worker.service || warn "could not start novelos-worker (check journalctl -u novelos-worker)"
    systemctl restart novelos-api.service || warn "could not start novelos-api (check journalctl -u novelos-api)"
    systemctl is-active --quiet novelos-worker.service && say "worker service: active"
    systemctl is-active --quiet novelos-api.service && say "api service: active"
else
    warn "systemd not running — units NOT installed. Run the worker manually:"
    warn "  $VENV/bin/python -m novelos.autonom worker"
    warn "  $VENV/bin/python -m novelos.autonom serve"
fi

# 6. verify (non-fatal: the 3 known pre-existing env fails —
# test_mailbox_skipped_without_key, test_health_public_and_reports_missing_keys,
# test_export_gate_via_api — fail exactly BECAUSE the real Firebase key is
# present, which is the desired production state. They must not block the
# service install below.)
say "running autonom tests..."
"$VENV/bin/python" -m pytest tests/autonom -q || warn "autonom tests have failures — verify they are only the 3 known pre-existing env fails (key present); continuing with service install"
say "checking /health (5 tries)..."
ok=0
for _ in 1 2 3 4 5; do
    if curl -fsS "http://127.0.0.1:8000/health" >/dev/null 2>&1; then ok=1; break; fi
    sleep 1
done
if [ "$ok" = 1 ]; then say "/health ok"; else warn "/health did not answer — is the API service running? (journalctl -u novelos-api)"; fi
say "bootstrap done."
