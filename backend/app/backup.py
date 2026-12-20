# Makes one dated backup of everything in /data: the database and the photos.
#
# Run it as `python -m app.backup [KEEP]` (scripts/backup.sh does that inside the
# container). The database is copied with SQLite's own backup API, which is safe
# while the app is running: copying inventory.db with cp mid-write could give a
# broken file. The copy and the photos/ folder go into ONE archive,
# /data/backups/inventory-YYYY-MM-DD.tar.gz, so a restore is a single unpack.
# Only the newest KEEP archives are kept (14 by default). Restoring: docs/safety.md.

import datetime
import os
import pathlib
import re
import sqlite3
import sys
import tarfile
import tempfile

from .config import get_settings

BACKUPS = "backups"
# Only these names are ever counted or deleted: a copy you made by hand
# (inventory-before-upgrade.tar.gz) or a leftover .part file is left alone.
DATED = re.compile(r"inventory-\d{4}-\d{2}-\d{2}\.tar\.gz")


def make_backup(data_dir: str, keep: int = 14, today: datetime.date | None = None) -> str:
    """Writes today's archive (a second run the same day replaces it), drops the oldest
    ones beyond `keep`, and returns the archive's path."""
    db = os.path.join(data_dir, "inventory.db")
    if not os.path.isfile(db):
        raise SystemExit(f"There is no inventory.db in {data_dir}: nothing to back up. Is DATA_DIR the right folder?")
    folder = os.path.join(data_dir, BACKUPS)
    os.makedirs(folder, exist_ok=True)
    day = (today or datetime.date.today()).isoformat()
    final = os.path.join(folder, f"inventory-{day}.tar.gz")
    partial = final + ".part"  # a backup cut short must never replace a good one

    with tempfile.TemporaryDirectory() as tmp:
        copy = os.path.join(tmp, "inventory.db")
        source = sqlite3.connect(
            f"{pathlib.Path(db).resolve().as_uri()}?mode=ro", uri=True
        )  # read-only: never makes an empty one
        target = sqlite3.connect(copy)
        with target:
            source.backup(target)
        source.close()
        # Check the copy opens and reads before trusting it.
        verdict = target.execute("PRAGMA integrity_check").fetchone()[0]
        target.close()
        if verdict != "ok":
            raise SystemExit(f"The backup failed its check ({verdict}); the old backups are untouched.")

        with tarfile.open(partial, "w:gz") as archive:
            archive.add(copy, arcname="inventory.db")
            photos = os.path.join(data_dir, "photos")
            if os.path.isdir(photos):  # no photo yet: nothing to add; backups/ is never added
                archive.add(photos, arcname="photos")
    # Check the archive reads back and holds the database before it replaces a good one.
    with tarfile.open(partial) as archive:
        if "inventory.db" not in archive.getnames():
            os.remove(partial)
            raise SystemExit("The archive has no inventory.db; the old backups are untouched.")
    os.replace(partial, final)

    # The names sort by date, so the oldest come first.
    archives = sorted(f for f in os.listdir(folder) if DATED.fullmatch(f))
    for old in archives[:-keep]:
        os.remove(os.path.join(folder, old))
    return final


if __name__ == "__main__":
    keep = int(sys.argv[1]) if len(sys.argv) > 1 else 14
    if keep < 1:
        raise SystemExit("KEEP must be a number of 1 or more.")
    print(make_backup(get_settings().data_dir, keep))
