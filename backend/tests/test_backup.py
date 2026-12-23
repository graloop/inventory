# The backup: one archive with the database and the photos, old ones dropped, and a
# restore that brings the board and its photo back. Fake data only.

import datetime
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import textwrap

import pytest

from app.backup import _write_raw_archive, make_backup, restore
from app.config import get_settings
from tests.test_boards import FIXTURES, photo

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _board(client):
    return client.post("/api/boards", data={"name": "Mainboard"}, files=[photo("fake-board.jpg")]).json()["board"]["id"]


def _small_data_dir(tmp_path):
    """A data folder of its own with a tiny database, so these tests never touch the shared one."""
    _set_note(tmp_path, "first")
    return str(tmp_path)


def _set_note(folder, text):
    db = sqlite3.connect(folder / "inventory.db")
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS note (text TEXT)")
        db.execute("DELETE FROM note")
        db.execute("INSERT INTO note VALUES (?)", (text,))
    db.close()


def _note(folder):
    db = sqlite3.connect(folder / "inventory.db")
    (text,) = db.execute("SELECT text FROM note").fetchone()
    db.close()
    return text


def _with_photo(folder, name, data):
    (folder / "photos").mkdir(exist_ok=True)
    (folder / "photos" / name).write_bytes(data)


def test_archive_holds_database_and_photo_but_not_backups(client):
    _board(client)
    data_dir = get_settings().data_dir
    path = make_backup(data_dir)
    assert os.path.basename(path).startswith("inventory-") and path.endswith(".tar.gz")
    again = make_backup(data_dir)  # the second run the same day replaces the first
    assert again == path
    with tarfile.open(path) as archive:
        names = archive.getnames()
    assert "inventory.db" in names
    assert any(n.startswith("photos/") for n in names)
    assert not any("backups" in n for n in names)


def test_keep_removes_the_oldest_and_only_dated_archives(tmp_path):
    data_dir = _small_data_dir(tmp_path)
    folder = tmp_path / "backups"
    folder.mkdir()
    for name in ("inventory-before-upgrade.tar.gz", "inventory-2025-12-31.tar.gz.part"):
        (folder / name).write_bytes(b"mine")
    for day in (1, 2, 3):
        make_backup(data_dir, keep=2, today=datetime.date(2026, 1, day))
    assert sorted(os.listdir(folder)) == [
        "inventory-2025-12-31.tar.gz.part",
        "inventory-2026-01-02.tar.gz",
        "inventory-2026-01-03.tar.gz",
        "inventory-before-upgrade.tar.gz",
    ]


def test_missing_database_fails_and_makes_no_empty_one(tmp_path):
    with pytest.raises(SystemExit, match="no inventory.db"):
        make_backup(str(tmp_path))
    assert not (tmp_path / "inventory.db").exists()


def test_restore_brings_back_the_database_and_photo_bytes(tmp_path, capsys):
    folder = tmp_path
    data_dir = _small_data_dir(folder)
    _with_photo(folder, "a.jpg", b"original bytes")
    archive = make_backup(data_dir)
    _set_note(folder, "changed")
    _with_photo(folder, "b.jpg", b"added later")
    restore(data_dir, os.path.basename(archive))  # a bare name is looked up in backups/
    assert _note(folder) == "first"
    assert (folder / "photos" / "a.jpg").read_bytes() == b"original bytes"
    assert not (folder / "photos" / "b.jpg").exists()
    assert capsys.readouterr().out.strip().endswith(f"Restored from {archive}")
    assert [n for n in os.listdir(folder) if n.startswith(".restore-")] == []


def test_restore_saves_the_current_data_and_can_be_undone(tmp_path):
    data_dir = _small_data_dir(tmp_path)
    archive = make_backup(data_dir)
    _set_note(tmp_path, "newer")
    _with_photo(tmp_path, "new.jpg", b"newer photo")
    restore(data_dir, archive)
    (saved,) = [n for n in os.listdir(tmp_path / "backups") if n.startswith("inventory-before-restore-")]
    restore(data_dir, saved)  # restoring the safety copy rolls back
    assert _note(tmp_path) == "newer"
    assert (tmp_path / "photos" / "new.jpg").read_bytes() == b"newer photo"
    restore(data_dir, archive)  # twice in a row: no leftover collides
    assert _note(tmp_path) == "first"


def test_damaged_live_database_is_saved_as_it_is_and_restore_goes_on(tmp_path):
    data_dir = _small_data_dir(tmp_path)
    archive = make_backup(data_dir)
    junk = b"this is not a database" * 100
    (tmp_path / "inventory.db").write_bytes(junk)
    _with_photo(tmp_path, "live.jpg", b"live photo")
    restore(data_dir, archive)
    assert _note(tmp_path) == "first"
    (saved,) = [n for n in os.listdir(tmp_path / "backups") if n.startswith("inventory-before-restore-")]
    with tarfile.open(tmp_path / "backups" / saved) as tar:
        assert tar.extractfile("inventory.db").read() == junk
        assert tar.extractfile("photos/live.jpg").read() == b"live photo"


def _untouched(tmp_path):
    assert _note(tmp_path) == "live"
    assert (tmp_path / "photos" / "live.jpg").read_bytes() == b"live photo"
    assert [n for n in os.listdir(tmp_path) if n.startswith(".restore-")] == []
    assert not [n for n in os.listdir(tmp_path / "backups") if "before-restore" in n]


def _live(tmp_path):
    _set_note(tmp_path, "live")
    _with_photo(tmp_path, "live.jpg", b"live photo")
    (tmp_path / "backups").mkdir()
    return str(tmp_path)


def _tar(path, files):
    """An archive of {name: bytes} (a name ending in / is a folder)."""
    import io

    with tarfile.open(path, "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_bad_archives_change_nothing(tmp_path):
    data_dir = _live(tmp_path)
    (tmp_path / "backups" / "not-an-archive.tar.gz").write_bytes(b"junk")
    whole = tmp_path / "whole.tar.gz"
    _tar(whole, {"inventory.db": b"x" * 50000})
    (tmp_path / "backups" / "truncated.tar.gz").write_bytes(whole.read_bytes()[:200])
    _tar(tmp_path / "backups" / "no-db.tar.gz", {"photos/x.jpg": b"x"})
    _tar(tmp_path / "backups" / "bad-db.tar.gz", {"inventory.db": b"this is not a database" * 100})
    _tar(tmp_path / "backups" / "escape.tar.gz", {"../evil": b"x", "inventory.db": b"x"})
    for name in (
        "not-an-archive.tar.gz",
        "truncated.tar.gz",
        "no-db.tar.gz",
        "bad-db.tar.gz",
        "escape.tar.gz",
        "missing.tar.gz",
    ):
        with pytest.raises(SystemExit, match="Nothing was changed|unsafe path"):
            restore(data_dir, name)
        _untouched(tmp_path)
    assert not (tmp_path.parent / "evil").exists()


def test_restored_folder_serves_the_board_and_photo(client, tmp_path):
    board_id = _board(client)
    archive = make_backup(get_settings().data_dir)
    sqlite3.connect(tmp_path / "inventory.db").close()  # a fresh folder with an empty database
    restore(str(tmp_path), archive)
    # The app reads DATA_DIR once at start-up, so a fresh process is pointed at the restored folder.
    (restored,) = (tmp_path / "photos").iterdir()
    assert restored.read_bytes() == (FIXTURES / "fake-board.jpg").read_bytes()
    script = textwrap.dedent(
        f"""
        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app) as c:
            board = c.get("/api/boards/{board_id}").json()
            assert board["name"] == "Mainboard", board
            photo_id = board["photos"][0]["id"]
            assert c.get(f"/api/photos/{{photo_id}}").status_code == 200
        print("restored")
        """
    )
    env = {**os.environ, "DATA_DIR": str(tmp_path)}
    done = subprocess.run([sys.executable, "-c", script], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert "restored" in done.stdout, done.stderr


def test_photos_with_no_database_are_saved_before_restore(tmp_path):
    data_dir = _small_data_dir(tmp_path)
    archive = make_backup(data_dir)
    (tmp_path / "inventory.db").unlink()
    _with_photo(tmp_path, "orphan.jpg", b"only copy of this photo")
    restore(data_dir, archive)
    assert _note(tmp_path) == "first"
    (saved,) = [n for n in os.listdir(tmp_path / "backups") if n.startswith("inventory-before-restore-")]
    with tarfile.open(tmp_path / "backups" / saved) as tar:
        assert tar.extractfile("photos/orphan.jpg").read() == b"only copy of this photo"


def test_before_restore_names_are_never_overwritten(tmp_path):
    data_dir = _small_data_dir(tmp_path)
    archive = make_backup(data_dir)
    when = datetime.datetime(2026, 1, 1, 12, 0, 0)
    for _ in range(2):
        restore(data_dir, archive, now=when)
    names = sorted(n for n in os.listdir(tmp_path / "backups") if n.startswith("inventory-before-restore-"))
    assert names == [
        "inventory-before-restore-2026-01-01-120000-2.tar.gz",
        "inventory-before-restore-2026-01-01-120000.tar.gz",
    ]


def test_failed_swap_is_put_back(tmp_path, monkeypatch):
    data_dir = _small_data_dir(tmp_path)
    _with_photo(tmp_path, "live.jpg", b"live photo")
    archive = make_backup(data_dir)
    _set_note(tmp_path, "live")
    real = os.rename

    failed = []

    def flaky(src, dst):
        if str(dst) == str(tmp_path / "photos") and not failed:  # the last step of the swap, once
            failed.append(1)
            raise OSError("disk trouble")
        real(src, dst)

    monkeypatch.setattr(os, "rename", flaky)
    with pytest.raises(SystemExit, match="Nothing was changed"):
        restore(data_dir, archive)
    monkeypatch.undo()
    assert _note(tmp_path) == "live"
    assert (tmp_path / "photos" / "live.jpg").read_bytes() == b"live photo"
    assert [n for n in os.listdir(tmp_path) if n.startswith(".restore-")] == []


def test_failed_archive_leaves_no_part_file(tmp_path):
    data_dir = _small_data_dir(tmp_path)
    (tmp_path / "backups").mkdir()
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "x.jpg").write_bytes(b"x")
    final = str(tmp_path / "backups" / "no-such-folder" / "a.tar.gz")  # the .part can't even be created
    with pytest.raises(OSError):
        from app.backup import _write_archive

        _write_archive(data_dir, final)
    assert not list((tmp_path / "backups").rglob("*.part"))


def _crashed_copy(tmp_path, folder, journal_mode, *statements):
    """`folder` as a crash would leave it: copied while a connection still has `statements` in flight."""
    running = tmp_path / "running"
    running.mkdir()
    db = sqlite3.connect(running / "inventory.db", isolation_level=None)
    db.execute(f"PRAGMA journal_mode={journal_mode}")
    db.execute("CREATE TABLE note (text TEXT)")
    db.execute("CREATE TABLE filler (x TEXT)")
    db.execute("INSERT INTO note VALUES ('live')")
    db.execute("BEGIN")
    db.executemany("INSERT INTO filler VALUES (?)", [("a" * 500,)] * 500)
    db.execute("COMMIT")
    db.execute("PRAGMA cache_size=5")  # so a big change reaches the file before it is committed
    for statement in statements:
        db.execute(statement)
    folder.mkdir(exist_ok=True)
    for name in os.listdir(running):
        shutil.copy(running / name, folder)
    db.close()


HALF_WRITTEN = ("BEGIN", "UPDATE note SET text = 'half'", "UPDATE filler SET x = replace(x, 'a', 'b')")


def _healthy(folder, note):
    db = sqlite3.connect(folder / "inventory.db")
    assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert db.execute("SELECT text FROM note").fetchall() == [(note,)]
    filler = db.execute("SELECT count(*), sum(x LIKE 'b%') FROM filler").fetchone()
    db.close()
    assert os.listdir(folder / "photos") == []
    assert not [n for n in os.listdir(folder) if n.startswith("inventory.db-")]
    return filler


def test_restore_after_a_crash_in_the_middle_of_a_write(tmp_path):
    good, folder = tmp_path / "good", tmp_path / "data"
    good.mkdir()
    db = sqlite3.connect(good / "inventory.db")
    with db:
        db.execute("CREATE TABLE note (text TEXT)")
        db.execute("CREATE TABLE filler (x TEXT)")
        db.execute("INSERT INTO note VALUES ('backup')")
        db.executemany("INSERT INTO filler VALUES (?)", [("c" * 700,)] * 900)
    db.close()
    archive = make_backup(str(good))
    _crashed_copy(tmp_path, folder, "DELETE", *HALF_WRITTEN)
    assert (folder / "inventory.db-journal").stat().st_size > 0

    restore(str(folder), archive)
    assert _healthy(folder, "backup")[0] == 900  # the old journal was not written into it

    # Nothing was lost either: the crashed database is in the safety copy, with the journal that repairs it.
    (saved,) = os.listdir(folder / "backups")
    restore(str(folder), saved)
    assert _healthy(folder, "live") == (500, 0)


def test_files_saved_as_they_are_keep_what_was_only_in_the_wal(tmp_path):
    crashed, folder = tmp_path / "crashed", tmp_path / "data"
    _crashed_copy(tmp_path, crashed, "WAL", "UPDATE note SET text = 'only in the wal'")
    folder.mkdir()
    _write_raw_archive(str(crashed), str(tmp_path / "raw.tar.gz"))
    restore(str(folder), str(tmp_path / "raw.tar.gz"))
    assert _healthy(folder, "only in the wal") == (500, 0)


def test_a_photo_deleted_during_the_backup_does_not_stop_it(tmp_path, monkeypatch):
    data_dir = _small_data_dir(tmp_path)
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        _with_photo(tmp_path, name, name.encode())
    real = tarfile.TarFile.gettarinfo

    def deleted_meanwhile(self, name=None, arcname=None, fileobj=None):
        if str(name).endswith("a.jpg"):  # b.jpg goes away while a.jpg is being added
            (tmp_path / "photos" / "b.jpg").unlink()
        return real(self, name, arcname, fileobj)

    monkeypatch.setattr(tarfile.TarFile, "gettarinfo", deleted_meanwhile)
    with tarfile.open(make_backup(data_dir)) as archive:
        assert archive.getnames() == ["inventory.db", "photos", "photos/a.jpg", "photos/c.jpg"]
        assert archive.extractfile("photos/c.jpg").read() == b"c.jpg"
