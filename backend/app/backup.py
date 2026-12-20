# Makes one dated backup of everything in /data: the database and the photos.
#
# Run it as `python -m app.backup [KEEP]` (scripts/backup.sh does that inside the
# container). The database is copied with SQLite's own backup API, which is safe
# while the app is running: copying inventory.db with cp mid-write could give a
# broken file. The copy and the photos/ folder go into ONE archive,
# /data/backups/inventory-YYYY-MM-DD.tar.gz, so a restore is a single unpack.
# Only the newest KEEP archives are kept (14 by default).
#
# `python -m app.backup restore FILE` puts an archive back (docs/safety.md). It is code and
# not a few shell lines so that it can be tested and can't half-work: the archive is unpacked
# and checked on the side first, the current data is saved as its own archive, and only then
# are the files swapped in.

import datetime
import os
import pathlib
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile

from .config import get_settings

BACKUPS = "backups"
# Only these names are ever counted or deleted: a copy you made by hand
# (inventory-before-upgrade.tar.gz) or a leftover .part file is left alone.
DATED = re.compile(r"inventory-\d{4}-\d{2}-\d{2}\.tar\.gz")


def _write_archive(data_dir: str, final: str) -> None:
    """Writes the database copy and photos/ into one archive at `final`."""
    db = os.path.join(data_dir, "inventory.db")
    partial = final + ".part"  # a backup cut short must never replace a good one

    with tempfile.TemporaryDirectory() as tmp:
        copy = os.path.join(tmp, "inventory.db")
        # Read-only: never makes an empty database.
        source = sqlite3.connect(f"{pathlib.Path(db).resolve().as_uri()}?mode=ro", uri=True)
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


def _write_raw_archive(data_dir: str, final: str) -> None:
    """The files as they are (database, its -wal/-shm, photos/), for a database too damaged to
    copy with SQLite's backup API: restoring is the very time this is likely."""
    partial = final + ".part"
    with tarfile.open(partial, "w:gz") as archive:
        for name in ("inventory.db", "inventory.db-wal", "inventory.db-shm", "photos"):
            if os.path.exists(os.path.join(data_dir, name)):
                archive.add(os.path.join(data_dir, name), arcname=name)
    os.replace(partial, final)


def make_backup(data_dir: str, keep: int = 14, today: datetime.date | None = None) -> str:
    """Writes today's archive (a second run the same day replaces it), drops the oldest
    ones beyond `keep`, and returns the archive's path."""
    if not os.path.isfile(os.path.join(data_dir, "inventory.db")):
        raise SystemExit(f"There is no inventory.db in {data_dir}: nothing to back up. Is DATA_DIR the right folder?")
    folder = os.path.join(data_dir, BACKUPS)
    os.makedirs(folder, exist_ok=True)
    day = (today or datetime.date.today()).isoformat()
    final = os.path.join(folder, f"inventory-{day}.tar.gz")
    _write_archive(data_dir, final)

    # The names sort by date, so the oldest come first.
    archives = sorted(f for f in os.listdir(folder) if DATED.fullmatch(f))
    for old in archives[:-keep]:
        os.remove(os.path.join(folder, old))
    return final


def _unpack(archive_path: str, into: str) -> None:
    """Unpacks an archive, refusing anything that could land outside `into`. Checked by hand
    (not tarfile's filter="data") so it doesn't depend on the exact Python 3.11 patch version."""
    with tarfile.open(archive_path) as archive:
        members = archive.getmembers()
        for m in members:
            parts = m.name.split("/")
            if m.name.startswith("/") or ".." in parts:
                raise SystemExit(f"The archive has an unsafe path ({m.name}).")
            if not (m.isfile() or m.isdir()):
                raise SystemExit(f"The archive has something that isn't a plain file or folder ({m.name}).")
        archive.extractall(into, members=members)


def restore(data_dir: str, file: str, say=print, now: datetime.datetime | None = None) -> None:
    """Puts an archive back as the current data. Until the very last step the live data is
    untouched, and the current data is first saved as its own archive."""
    folder = os.path.join(data_dir, BACKUPS)
    path = file if os.path.isfile(file) else os.path.join(folder, file)
    if not os.path.isfile(path):
        raise SystemExit(f"There is no backup file '{file}' (looked as given and in {folder}). Nothing was changed.")
    say(f"1. Found {path}")

    work = tempfile.mkdtemp(prefix=".restore-", dir=data_dir)  # a fresh name each time, so a leftover never collides
    try:
        try:
            new = os.path.join(work, "new")
            _unpack(path, new)
            db = os.path.join(new, "inventory.db")
            if not os.path.isfile(db):
                raise SystemExit(
                    "The archive has no inventory.db, so it isn't an Inventory backup. Nothing was changed."
                )
            check = sqlite3.connect(f"{pathlib.Path(db).as_uri()}?mode=ro", uri=True)
            verdict = check.execute("PRAGMA integrity_check").fetchone()[0]
            check.close()
            if verdict != "ok":
                raise SystemExit(f"The database in the archive failed its check ({verdict}). Nothing was changed.")
            os.makedirs(os.path.join(new, "photos"), exist_ok=True)  # an archive without photos means none
            say("2. Unpacked it on the side and checked the database: ok")

            live_db = os.path.join(data_dir, "inventory.db")
            if os.path.isfile(live_db):
                stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d-%H%M%S")
                saved = os.path.join(folder, f"inventory-before-restore-{stamp}.tar.gz")
                os.makedirs(folder, exist_ok=True)
                try:
                    _write_archive(data_dir, saved)
                except (SystemExit, sqlite3.Error):
                    _write_raw_archive(data_dir, saved)
                    say("3. The current database looked damaged, so it was saved as it is")
                say(f"3. Saved the current data as {saved} (keep it until you're sure; delete it by hand)")
            else:
                saved = None
                say("3. There was no current database, so nothing to save first")
        except (tarfile.TarError, sqlite3.Error, OSError) as error:
            raise SystemExit(f"Restore stopped: {error}. Nothing was changed.") from error

        try:
            for suffix in ("", "-wal", "-shm"):
                if suffix and os.path.exists(live_db + suffix):
                    os.remove(live_db + suffix)
            os.replace(db, live_db)
            old_photos = os.path.join(work, "old-photos")
            photos = os.path.join(data_dir, "photos")
            if os.path.isdir(photos):
                os.rename(photos, old_photos)
            os.rename(os.path.join(new, "photos"), photos)
        except OSError as error:
            raise SystemExit(
                f"Restore failed while swapping the files: {error}. Your previous data is in {saved}."
            ) from error
        say("4. Swapped the database and photos in")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    say(f"Restored from {path}")


if __name__ == "__main__":
    data_dir = get_settings().data_dir
    if sys.argv[1:2] == ["restore"]:
        if len(sys.argv) != 3:
            raise SystemExit("Usage: python -m app.backup restore FILE")
        restore(data_dir, sys.argv[2])
    else:
        keep = int(sys.argv[1]) if len(sys.argv) > 1 else 14
        if keep < 1:
            raise SystemExit("KEEP must be a number of 1 or more.")
        print(make_backup(data_dir, keep))
