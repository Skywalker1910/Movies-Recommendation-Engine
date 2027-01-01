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

umask 077

compose() { docker compose -f docker-compose.prod.yml "$@"; }

# Ask the running backend; if it is down, a one-off container reads the same volume,
# so a broken release can still be backed up before it is replaced.
if [ -n "$(compose ps -q --status running backend)" ]; then
    in_backend=(exec -T backend)
else
    in_backend=(run --rm --no-deps -T backend)
fi

file="$DEST/movie_db-$(date +%Y%m%d-%H%M%S).sqlite"
trap 'rm -f "$file.part"' EXIT

# SQLite's own backup call gives a consistent copy while the app is writing.
status=0
compose "${in_backend[@]}" python - > "$file.part" <<'EOF' || status=$?
import pathlib
import sqlite3
import sys

found = sorted(pathlib.Path("/app/instance").glob("*.sqlite"))
if not found:
    sys.exit(3)
copy = pathlib.Path("/tmp/backup.sqlite")
source, target = sqlite3.connect(found[0]), sqlite3.connect(copy)
source.backup(target)
result = target.execute("PRAGMA quick_check").fetchone()[0]
source.close()
target.close()
if result != "ok":
    sys.exit("the database copy failed its integrity check: " + result)
sys.stdout.buffer.write(copy.read_bytes())
copy.unlink()
EOF

if [ "$status" = 3 ]; then
    echo "No SQLite database in /app/instance yet; nothing to back up."
    exit 0
fi
if [ "$status" != 0 ] || [ "$(head -c 15 "$file.part")" != "SQLite format 3" ]; then
    echo "ERROR: the database backup failed" >&2
    exit 1
fi
mv "$file.part" "$file"
ls -1t "$DEST"/movie_db-*.sqlite | tail -n +15 | xargs -r rm --
echo "Saved $(basename "$file") ($(stat -c%s "$file") bytes)"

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
