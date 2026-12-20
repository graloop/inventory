#!/usr/bin/env bash
# Backs up Inventory from the running container, on the home server.
#
# The work is done by `python -m app.backup` inside the container (backend/app/backup.py):
# it asks SQLite itself for a copy of inventory.db (safe while the app is running) and
# puts that plus the photos/ folder into one archive,
# /data/backups/inventory-YYYY-MM-DD.tar.gz, inside the volume. Only the newest KEEP are
# kept (14 by default). This script then copies them to the folder you give, so a copy
# also lives outside Docker (ideally on another disk, a NAS or a synced folder).
#
# Usage:
#   scripts/backup.sh /path/to/backup/folder [KEEP]
#
# Every day at 3:15 with cron: run `crontab -e` on the server and add this line
# (with your real paths; the log shows what the last runs said):
#   15 3 * * * /home/me/inventory/scripts/backup.sh /mnt/backups/inventory >> /home/me/inventory-backup.log 2>&1
#
# Restoring one is in docs/safety.md.
set -euo pipefail

DEST="${1:-}"
KEEP="${2:-14}"
# The container's name, from container_name in docker-compose.yml.
CONTAINER="${INVENTORY_CONTAINER:-inventory}"

if [ -z "$DEST" ]; then
  echo "Usage: $0 /path/to/backup/folder [KEEP]" >&2
  exit 1
fi
case "$KEEP" in
  '' | *[!0-9]* | 0) echo "KEEP must be a number of 1 or more (got '$KEEP')." >&2; exit 1 ;;
esac
if ! docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null | grep -q true; then
  echo "The container '$CONTAINER' isn't running: start the stack in Portainer first." >&2
  exit 1
fi

docker exec "$CONTAINER" python -m app.backup "$KEEP"

# Copy them out of the volume, then keep the same number in the folder.
mkdir -p "$DEST"
docker cp "$CONTAINER:/data/backups/." "$DEST/"
rm -f "$DEST"/*.part
# Lists all but the newest KEEP (awk, because `head -n -N` isn't on every system).
ls -1 "$DEST"/inventory-*.tar.gz | sort | awk -v keep="$KEEP" '{ f[NR] = $0 } END { for (i = 1; i <= NR - keep; i++) print f[i] }' \
  | while read -r old; do rm -f "$old"; done
echo "$(date '+%Y-%m-%d %H:%M') copied to $DEST: $(ls -1 "$DEST"/inventory-*.tar.gz | wc -l | tr -d ' ') backups."
