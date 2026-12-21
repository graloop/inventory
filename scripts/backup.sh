#!/usr/bin/env bash
# Backs up Inventory from the running container, on the home server.
#
# The work is done by `python -m app.backup` inside the container (backend/app/backup.py):
# it asks SQLite itself for a copy of inventory.db (safe while the app is running) and
# puts that plus the photos/ folder into one archive,
# /data/backups/inventory-YYYY-MM-DD.tar.gz, inside the volume. This script then copies that
# archive to the folder you give, so a copy also lives outside Docker (ideally on another disk,
# a NAS or a synced folder). The folder keeps the newest KEEP (14 by default); the volume only
# the newest IN_VOLUME (2): each archive holds every photo, and 14 of them in the volume would
# fill the server's disk.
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
IN_VOLUME=2
# The container's name, from container_name in docker-compose.yml.
CONTAINER="${INVENTORY_CONTAINER:-inventory}"

if [ -z "$DEST" ]; then
  echo "Usage: $0 /path/to/backup/folder [KEEP]" >&2
  exit 1
fi
case "$KEEP" in
  '' | *[!0-9]* | 0) echo "KEEP must be a number of 1 or more (got '$KEEP')." >&2; exit 1 ;;
esac
# Not made here: a NAS or disk that isn't mounted would leave an empty folder on the server's own
# disk, and the backups would quietly fill it.
if [ ! -d "$DEST" ]; then
  echo "The backup folder '$DEST' doesn't exist. Is the disk or NAS mounted? (Make it once with mkdir.)" >&2
  exit 1
fi
if ! docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null | grep -q true; then
  echo "The container '$CONTAINER' isn't running: start the stack in Portainer first." >&2
  exit 1
fi

# The last line it prints is the archive it just made (its path inside the container).
ARCHIVE="$(docker exec "$CONTAINER" python -m app.backup "$IN_VOLUME" | tail -n 1)"
case "$ARCHIVE" in
  /data/backups/inventory-????-??-??.tar.gz) ;;
  *) echo "The backup didn't say where it put the archive (got '$ARCHIVE')." >&2; exit 1 ;;
esac
echo "Backed up to $ARCHIVE"

# Copy only that one out of the volume, then keep the newest KEEP dated archives in the folder.
# Names you made by hand (inventory-before-upgrade.tar.gz) never match, so they are never deleted.
docker cp "$CONTAINER:$ARCHIVE" "$DEST/"
# Lists all but the newest KEEP (awk, because `head -n -N` isn't on every system).
ls -1 "$DEST"/inventory-????-??-??.tar.gz | sort | awk -v keep="$KEEP" '{ f[NR] = $0 } END { for (i = 1; i <= NR - keep; i++) print f[i] }' \
  | while read -r old; do rm -f "$old"; done
echo "$(date '+%Y-%m-%d %H:%M') copied to $DEST: $(ls -1 "$DEST"/inventory-????-??-??.tar.gz | wc -l | tr -d ' ') backups."
