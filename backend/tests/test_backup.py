# The backup: one archive with the database and the photos, old ones dropped, and a
# restore that brings the board and its photo back. Fake data only.

import datetime
import os
import sqlite3
import subprocess
import sys
import tarfile
import textwrap

import pytest

from app.backup import make_backup
from app.config import get_settings
from tests.test_boards import FIXTURES, photo

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _board(client):
    return client.post("/api/boards", data={"name": "Mainboard"}, files=[photo("fake-board.jpg")]).json()["board"]["id"]


def _small_data_dir(tmp_path):
    """A data folder of its own with a tiny database, so these tests never touch the shared one."""
    sqlite3.connect(tmp_path / "inventory.db").close()
    return str(tmp_path)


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


def test_restore_brings_back_the_board_and_its_photo(client, tmp_path):
    board_id = _board(client)
    archive = make_backup(get_settings().data_dir)
    with tarfile.open(archive) as tar:
        tar.extractall(tmp_path, filter="data")
    (restored,) = (tmp_path / "photos").iterdir()
    assert restored.read_bytes() == (FIXTURES / "fake-board.jpg").read_bytes()
    # The app reads DATA_DIR once at start-up, so a fresh process is pointed at the unpacked folder.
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
