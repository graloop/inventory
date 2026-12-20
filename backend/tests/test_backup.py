# The backup: one archive with the database and the photos, old ones dropped, and a
# restore that brings the board and its photo back. Fake data only.

import datetime
import os
import shutil
import subprocess
import sys
import tarfile
import textwrap

from app.backup import make_backup
from app.config import get_settings
from tests.test_boards import photo

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _board(client):
    return client.post("/api/boards", data={"name": "Mainboard"}, files=[photo("fake-board.jpg")]).json()["board"]["id"]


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


def test_keep_removes_the_oldest(client):
    data_dir = get_settings().data_dir
    shutil.rmtree(os.path.join(data_dir, "backups"), ignore_errors=True)  # other tests' archives
    for day in (1, 2, 3):
        make_backup(data_dir, keep=2, today=datetime.date(2026, 1, day))
    left = sorted(os.listdir(os.path.join(data_dir, "backups")))
    assert left == ["inventory-2026-01-02.tar.gz", "inventory-2026-01-03.tar.gz"]


def test_restore_brings_back_the_board_and_its_photo(client, tmp_path):
    board_id = _board(client)
    archive = make_backup(get_settings().data_dir)
    with tarfile.open(archive) as tar:
        tar.extractall(tmp_path, filter="data")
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
