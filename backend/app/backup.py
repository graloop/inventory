# Makes one dated backup of everything in /data: the database and the photos.
#
# Run it as `python -m app.backup [KEEP]` (scripts/backup.sh does that inside the
# container). The database is copied with SQLite's own backup API, which is safe
# while the app is running: copying inventory.db with cp mid-write could give a
# broken file. The copy and the photos/ folder go into ONE archive,
# /data/backups/inventory-YYYY-MM-DD.tar.gz, so a restore is a single unpack.
# Only the newest KEEP archives are kept in the volume (2 by default: each holds every photo).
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
import zlib

from .config import get_settings

BACKUPS = "backups"
# Only these names are ever counted or deleted: a copy you made by hand
# (inventory-before-upgrade.tar.gz) or a leftover .part file is left alone.
DATED = re.compile(r"inventory-\d{4}-\d{2}-\d{2}\.tar\.gz")
# What SQLite may leave next to the database after a crash. They belong to that very file: without
# them it is half-written, and next to another database they would be written into it.
SIDE_FILES = ("inventory.db-journal", "inventory.db-wal", "inventory.db-shm")


def _add_photos(archive: tarfile.TarFile, data_dir: str) -> None:
    """photos/, one file at a time: one that disappears meanwhile (deleted on the page, or a smaller copy
    still under its temporary name) is left out instead of stopping the whole backup."""
    photos = os.path.join(data_dir, "photos")
    if not os.path.isdir(photos):  # no photo yet: nothing to add
        return
    archive.add(photos, arcname="photos", recursive=False)
    for name in sorted(os.listdir(photos)):
        try:
            archive.add(os.path.join(photos, name), arcname=f"photos/{name}")
        except FileNotFoundError:
            continue


def _write_archive(data_dir: str, final: str) -> None:
    """Writes the database copy and photos/ into one archive at `final`."""
    db = os.path.join(data_dir, "inventory.db")
    partial = final + ".part"  # a backup cut short must never replace a good one

    try:
        with tempfile.TemporaryDirectory() as tmp:
            copy = os.path.join(tmp, "inventory.db")
            # Read-only: never makes an empty database.
            source = sqlite3.connect(f"{pathlib.Path(db).resolve().as_uri()}?mode=ro", uri=True)
            target = sqlite3.connect(copy)
            try:
                with target:
                    source.backup(target)
                # Check the copy opens and reads before trusting it.
                verdict = target.execute("PRAGMA integrity_check").fetchone()[0]
            finally:  # closed even when it fails, so nothing holds the files open
                source.close()
                target.close()
            if verdict != "ok":
                raise SystemExit(f"The backup failed its check ({verdict}); the old backups are untouched.")

            with tarfile.open(partial, "w:gz") as archive:
                archive.add(copy, arcname="inventory.db")
                _add_photos(archive, data_dir)  # backups/ is never added
        # Check the archive reads back and holds the database before it replaces a good one.
        with tarfile.open(partial) as archive:
            if "inventory.db" not in archive.getnames():
                raise SystemExit("The archive has no inventory.db; the old backups are untouched.")
        os.replace(partial, final)
    finally:
        if os.path.exists(partial):  # whatever went wrong, no half-written file stays
            os.remove(partial)


def _write_raw_archive(data_dir: str, final: str) -> None:
    """The files as they are (database, its side files, photos/), for a database too damaged to copy
    with SQLite's backup API, cut off in the middle of a write, or missing: restoring is the very
    time this is likely."""
    partial = final + ".part"
    try:
        with tarfile.open(partial, "w:gz") as archive:
            for name in ("inventory.db", *SIDE_FILES):
                if os.path.exists(os.path.join(data_dir, name)):
                    archive.add(os.path.join(data_dir, name), arcname=name)
            _add_photos(archive, data_dir)
        with tarfile.open(partial) as archive:  # reads back, like the other kind
            archive.getnames()
        os.replace(partial, final)
    finally:
        if os.path.exists(partial):
            os.remove(partial)


def make_backup(data_dir: str, keep: int = 2, today: datetime.date | None = None) -> str:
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


def _unused_name(folder: str, stem: str) -> str:
    """folder/stem.tar.gz, or stem-2, stem-3... if that name is taken: a safety copy is never overwritten."""
    path, n = os.path.join(folder, f"{stem}.tar.gz"), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, f"{stem}-{n}.tar.gz")
    return path


def restore(data_dir: str, file: str, say=print, now: datetime.datetime | None = None) -> None:
    """Puts an archive back as the current data. The rule: nothing live is deleted unless it is
    in a before-restore archive that was written and read back. Until the swap the live data is
    untouched, and a swap that fails half-way is put back."""
    folder = os.path.join(data_dir, BACKUPS)
    path = file if os.path.isfile(file) else os.path.join(folder, file)
    if not os.path.isfile(path):
        raise SystemExit(f"There is no backup file '{file}' (looked as given and in {folder}). Nothing was changed.")
    say(f"1. Found {path}")

    live_db = os.path.join(data_dir, "inventory.db")
    photos = os.path.join(data_dir, "photos")
    live = [live_db, *(os.path.join(data_dir, name) for name in SIDE_FILES), photos]
    work = tempfile.mkdtemp(prefix=".restore-", dir=data_dir)  # a fresh name each time, so a leftover never collides
    keep_work = False
    try:
        try:
            new = os.path.join(work, "new")
            _unpack(path, new)
            db = os.path.join(new, "inventory.db")
            if not os.path.isfile(db):
                raise SystemExit(
                    "The archive has no inventory.db, so it isn't an Inventory backup. Nothing was changed."
                )
            # Not read-only: files saved as they were after a crash hold a side file too, and opening the
            # database is what makes SQLite finish it (undo the half-written change). Only this copy changes.
            check = sqlite3.connect(db)
            try:
                verdict = check.execute("PRAGMA integrity_check").fetchone()[0]
            finally:  # a damaged file raises here: still close it
                check.close()
            if verdict != "ok":
                raise SystemExit(f"The database in the archive failed its check ({verdict}). Nothing was changed.")
            os.makedirs(os.path.join(new, "photos"), exist_ok=True)  # an archive without photos means none
            say("2. Unpacked it on the side and checked the database: ok")

            saved = None
            if any(os.path.exists(f) for f in live):  # a database, or only photos: either is worth saving
                stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d-%H%M%S")
                os.makedirs(folder, exist_ok=True)
                saved = _unused_name(folder, f"inventory-before-restore-{stamp}")
                try:
                    _write_archive(data_dir, saved)
                except (SystemExit, sqlite3.Error):
                    _write_raw_archive(data_dir, saved)
                    say(
                        "3. The current database looked damaged, was cut off in the middle of a write or was "
                        "missing, so the files were saved as they are"
                    )
                say(f"3. Saved the current data as {saved} (keep it until you're sure; delete it by hand)")
            else:
                say("3. There was no previous data, so nothing to save first")
        except (tarfile.TarError, sqlite3.Error, OSError, EOFError, zlib.error) as error:
            raise SystemExit(f"Restore stopped: {error}. Nothing was changed.") from error

        # Swap: the old files go aside first, then the new ones in; each move is noted so a
        # failure half-way can be undone in reverse.
        old, moves = os.path.join(work, "old"), []

        def move(src: str, dst: str) -> None:
            os.rename(src, dst)
            moves.append((src, dst))

        try:
            os.mkdir(old)
            for f in live:
                if os.path.exists(f):
                    move(f, os.path.join(old, os.path.basename(f)))
            move(db, live_db)
            move(os.path.join(new, "photos"), photos)
        except OSError as error:
            try:
                for src, dst in reversed(moves):
                    os.rename(dst, src)
            except OSError:
                keep_work = True  # the old files may still be in there: never delete them
                where = f"in {saved}, and the half-moved files are kept in {work}" if saved else f"in {old}"
                raise SystemExit(
                    f"Restore failed while swapping the files ({error}) and couldn't be undone. "
                    f"Your previous data is {where}."
                ) from error
            raise SystemExit(f"Restore failed while swapping the files ({error}). Nothing was changed.") from error
        say("4. Swapped the database and photos in")
    finally:
        if not keep_work:
            shutil.rmtree(work, ignore_errors=True)
    say(f"Restored from {path}")


if __name__ == "__main__":
    data_dir = get_settings().data_dir
    if sys.argv[1:2] == ["restore"]:
        if len(sys.argv) != 3:
            raise SystemExit("Usage: python -m app.backup restore FILE")
        restore(data_dir, sys.argv[2])
    else:
        keep = int(sys.argv[1]) if len(sys.argv) > 1 else 2
        if keep < 1:
            raise SystemExit("KEEP must be a number of 1 or more.")
        print(make_backup(data_dir, keep))
