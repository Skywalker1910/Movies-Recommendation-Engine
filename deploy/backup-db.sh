#!/bin/bash
# Copy the live SQLite database to ~/db-backups and keep the last 14 copies.
#
#   bash deploy/backup-db.sh              # one backup now
#   bash deploy/backup-db.sh --install    # also run it every night
#
# The copies stay on the same machine: they protect against a bad deploy or a
# mistake, not against losing the server.
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="$HOME/db-backups"
mkdir -p "$DEST"
chmod 700 "$DEST"

compose() { docker compose -f docker-compose.prod.yml "$@"; }

# SQLite's own backup call gives a consistent copy while the app is writing.
compose exec -T backend python - <<'EOF'
import pathlib
import sqlite3

found = list(pathlib.Path("/app/instance").glob("*.sqlite"))
if not found:
    raise SystemExit("no database found in /app/instance")
with sqlite3.connect(found[0]) as source, sqlite3.connect("/tmp/backup.sqlite") as target:
    source.backup(target)
EOF
file="$DEST/movie_db-$(date +%Y%m%d-%H%M%S).sqlite"
compose cp backend:/tmp/backup.sqlite "$file"
chmod 600 "$file"
ls -1t "$DEST"/movie_db-*.sqlite | tail -n +15 | xargs -r rm --
echo "Saved $file"

if [ "${1:-}" = "--install" ]; then
    script="$(pwd)/deploy/backup-db.sh"
    sudo tee /etc/systemd/system/db-backup.service >/dev/null <<EOF
[Unit]
Description=Back up the movie database

[Service]
Type=oneshot
User=$USER
ExecStart=/bin/bash $script
EOF
    sudo tee /etc/systemd/system/db-backup.timer >/dev/null <<'EOF'
[Unit]
Description=Nightly database backup

[Timer]
OnCalendar=*-*-* 04:00:00
Persistent=true

[Install]
WantedBy=timers.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl enable --now db-backup.timer
    echo "Nightly backup installed."
fi
