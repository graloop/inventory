# The boards API: adding a board with its photos, the unread flow, and deleting.

import os
from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import models, storage
from app.database import SessionLocal

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def photo(name="fake-board.jpg"):
    """A multipart file entry for the `files` field, from the fake photos."""
    return ("files", (name, (FIXTURES / name).read_bytes(), "application/octet-stream"))


def _board(client, name="Mainboard", files=(), **fields):
    response = client.post("/api/boards", data={"name": name, **fields}, files=list(files) or None)
    assert response.status_code == 200, response.text
    return response.json()


def test_add_board_with_two_photos_is_unread(client):
    body = _board(client, files=[photo("fake-board.jpg"), photo("fake-board.png")])

    assert [(f["filename"], f["status"]) for f in body["files"]] == [
        ("fake-board.jpg", "added"),
        ("fake-board.png", "added"),
    ]
    assert body["board"]["unread"] is True
    shown = client.get(f"/api/boards/{body['board']['id']}").json()
    assert [(p["width"], p["height"]) for p in shown["photos"]] == [(1200, 900), (1200, 900)]
    assert shown["parts"] == []


def test_a_board_needs_a_name_and_existing_device_and_bag(client):
    assert client.post("/api/boards", data={"name": "  "}).status_code == 422
    assert client.post("/api/boards").json()["detail"] == "A board needs a name or a photo."
    assert client.post("/api/boards", data={"name": "X", "device_id": 99}).status_code == 404
    assert client.post("/api/boards", data={"name": "X", "bag_id": 99}).status_code == 404
    assert client.get("/api/boards").json() == []


def test_same_photo_twice_is_skipped_others_saved(client, db):
    body = _board(client, files=[photo("fake-board.jpg"), photo("fake-board.jpg"), photo("fake-board.png")])
    assert [f["status"] for f in body["files"]] == ["added", "duplicate", "added"]
    assert db.query(models.Photo).count() == 2

    # The phone sending it again later, to another board.
    again = _board(client, "Other", files=[photo("fake-board.png")])
    assert [f["status"] for f in again["files"]] == ["duplicate"]
    assert db.query(models.Photo).count() == 2


def test_a_text_file_is_an_error_others_saved(client, db):
    text = ("files", ("notes.txt", b"not a picture", "text/plain"))
    body = _board(client, files=[text, photo("fake-board.jpg")])

    assert [f["status"] for f in body["files"]] == ["error", "added"]
    assert body["files"][0]["message"] == "This file isn't an image."
    assert db.query(models.Photo).count() == 1
    assert len(os.listdir(storage.PHOTOS_DIR)) == 1


def test_adding_a_photo_makes_a_read_board_unread(client):
    board_id = _board(client, files=[photo("fake-board.jpg")])["board"]["id"]
    client.post(f"/api/boards/{board_id}/read")
    assert client.get(f"/api/boards/{board_id}").json()["unread"] is False

    sent = client.post(f"/api/boards/{board_id}/photos", files=[photo("fake-board.png")])
    assert [f["status"] for f in sent.json()] == ["added"]
    assert client.get(f"/api/boards/{board_id}").json()["unread"] is True
    assert client.post("/api/boards/99/photos", files=[photo()]).status_code == 404


def test_a_duplicate_does_not_make_a_read_board_unread(client):
    board_id = _board(client, files=[photo("fake-board.jpg")])["board"]["id"]
    client.post(f"/api/boards/{board_id}/read")
    client.post(f"/api/boards/{board_id}/photos", files=[photo("fake-board.jpg")])
    assert client.get(f"/api/boards/{board_id}").json()["unread"] is False


def test_read_answers_the_next_unread_board(client):
    first, second, third = (_board(client, n)["board"]["id"] for n in ("A", "B", "C"))

    assert client.post(f"/api/boards/{first}/read").json() == {"next_id": second}
    assert client.post(f"/api/boards/{second}/read").json() == {"next_id": third}
    assert client.post(f"/api/boards/{third}/read").json() == {"next_id": None}
    # Reading the last one while an earlier one is read again: no wrap around.
    client.post(f"/api/boards/{first}/photos", files=[photo()])
    assert client.post(f"/api/boards/{third}/read").json() == {"next_id": first}
    assert client.post("/api/boards/99/read").status_code == 404


def test_list_is_ordered_by_device_then_board_and_can_be_unread_only(client):
    ender = client.post("/api/devices", json={"name": "Ender 3"}).json()["id"]
    router = client.post("/api/devices", json={"name": "Router"}).json()["id"]
    _board(client, "Zeta", device_id=router)
    _board(client, "PSU", device_id=ender)
    read = _board(client, "Mainboard", device_id=ender)["board"]["id"]
    _board(client, "Loose")
    client.post(f"/api/boards/{read}/read")

    assert [b["name"] for b in client.get("/api/boards").json()] == ["Mainboard", "PSU", "Zeta", "Loose"]
    assert [b["name"] for b in client.get("/api/boards?unread=true").json()] == ["PSU", "Zeta", "Loose"]


def test_change_a_board(client):
    bag = client.post("/api/bags", json={}).json()["id"]
    device = client.post("/api/devices", json={"name": "Ender 3"}).json()["id"]
    board_id = _board(client, device_id=device)["board"]["id"]

    changed = client.patch(f"/api/boards/{board_id}", json={"name": " Mainboard v2 ", "bag_id": bag, "notes": "burnt"})
    assert changed.status_code == 200
    assert (changed.json()["name"], changed.json()["bag_id"], changed.json()["notes"]) == ("Mainboard v2", bag, "burnt")
    assert changed.json()["device_id"] == device  # not sent: kept

    cleared = client.patch(f"/api/boards/{board_id}", json={"device_id": None, "bag_id": None}).json()
    assert (cleared["device_id"], cleared["bag_id"]) == (None, None)
    assert client.patch(f"/api/boards/{board_id}", json={"bag_id": 99}).status_code == 404
    assert client.patch("/api/boards/99", json={"name": "X"}).status_code == 404


def test_deleting_a_board_removes_its_files(client, db):
    board_id = _board(client, files=[photo("fake-board.jpg"), photo("fake-board.png")])["board"]["id"]
    kept = _board(client, "Other", files=[photo("fake-board.heic")])["board"]["id"]
    db.add(models.Part(board_id=board_id, kind="ic"))
    db.commit()
    names = {p.file_name for p in db.query(models.Photo).filter_by(board_id=board_id)}
    assert len(names) == 2

    assert client.delete(f"/api/boards/{board_id}").status_code == 204
    assert client.get(f"/api/boards/{board_id}").status_code == 404
    assert not any(os.path.exists(storage.file_path(n)) for n in names)
    db.expire_all()
    assert [p.board_id for p in db.query(models.Photo)] == [kept]
    assert db.query(models.Part).count() == 0
    assert client.delete(f"/api/boards/{board_id}").status_code == 404


def test_unreadable_image_after_check_is_an_error_others_saved(client, db, monkeypatch):
    real = storage.image_size
    calls = []

    def flaky(data):
        calls.append(1)
        if len(calls) == 1:
            raise SyntaxError("broken file")  # what Pillow raises on some damaged files
        return real(data)

    monkeypatch.setattr(storage, "image_size", flaky)
    body = _board(client, files=[photo("fake-board.jpg"), photo("fake-board.png")])

    assert [f["status"] for f in body["files"]] == ["error", "added"]
    assert body["files"][0]["message"]
    assert db.query(models.Photo).count() == 1
    assert len(os.listdir(storage.PHOTOS_DIR)) == 1


def test_a_file_that_cannot_be_saved_is_an_error_and_leaves_nothing(client, db, monkeypatch):
    def full_disk(data, extension):
        raise OSError("disk full")

    monkeypatch.setattr(storage, "save_file", full_disk)
    body = _board(client, files=[photo("fake-board.jpg")])

    assert [f["status"] for f in body["files"]] == ["error"]
    assert db.query(models.Photo).count() == 0
    assert not os.path.exists(storage.PHOTOS_DIR) or os.listdir(storage.PHOTOS_DIR) == []


def test_a_failed_commit_removes_the_file_already_saved(client, db, monkeypatch):
    board_id = _board(client)["board"]["id"]

    def broken_commit(self):
        raise OperationalError("COMMIT", {}, Exception("database is locked"))

    monkeypatch.setattr(Session, "commit", broken_commit)
    added = client.post(f"/api/boards/{board_id}/photos", files=[photo("fake-board.jpg")])
    monkeypatch.undo()

    assert [f["status"] for f in added.json()] == ["error"]
    assert db.query(models.Photo).count() == 0
    assert os.listdir(storage.PHOTOS_DIR) == []


def test_a_board_with_only_photos_is_numbered_and_unread(client):
    # The Transition tab: photos only, Claude in Chrome names it later.
    body = client.post("/api/boards", files=[photo()]).json()
    board = body["board"]
    assert (board["name"], board["device_id"], board["unread"]) == (f"#{board['id']}", None, True)
    assert [f["status"] for f in body["files"]] == ["added"]


def test_photos_only_with_nothing_added_leaves_no_board(client):
    client.post("/api/boards", files=[photo()])
    again = client.post("/api/boards", files=[photo()])
    message = "No photo was added."
    assert (again.status_code, again.json()["detail"]) == (422, message)
    assert [f["status"] for f in again.json()["files"]] == ["duplicate"]
    bad = client.post("/api/boards", files=[("files", ("notes.txt", b"hello", "text/plain"))])
    assert (bad.status_code, bad.json()["detail"]) == (422, message)
    assert bad.json()["files"] == [{"filename": "notes.txt", "status": "error", "message": "This file isn't an image."}]
    assert [b["name"] for b in client.get("/api/boards").json()] == ["#1"]


def test_photos_only_that_fail_to_save_are_not_called_already_saved(client, monkeypatch):
    def full_disk(data, extension):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(storage, "save_file", full_disk)
        full = client.post("/api/boards", files=[photo()])
    monkeypatch.setattr(storage, "MAX_UPLOAD_BYTES", 1000)
    big = client.post("/api/boards", files=[photo()])
    for answer, why in (
        (full, "This file could not be saved."),
        (big, "This file is too big (15 MB maximum)."),
    ):
        assert (answer.status_code, answer.json()["detail"]) == (422, "No photo was added.")
        assert answer.json()["files"] == [{"filename": "fake-board.jpg", "status": "error", "message": why}]
    assert client.get("/api/boards").json() == []
