# Serving and deleting photos, whatever they belong to.

import io
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image

from app import models, storage
from app.database import SessionLocal
from tests.conftest import MCP_HOST
from tests.test_boards import FIXTURES, photo


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def _board_photo(client, name):
    board_id = client.post("/api/boards", data={"name": "Mainboard"}, files=[photo(name)]).json()["board"]["id"]
    return client.get(f"/api/boards/{board_id}").json()["photos"][0]["id"]


def test_heic_photo_is_served_as_jpeg(client):
    photo_id = _board_photo(client, "fake-board.heic")

    response = client.get(f"/api/photos/{photo_id}")
    assert response.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(response.content)).format == "JPEG"


def test_small_photo_is_480px(client):
    photo_id = _board_photo(client, "fake-board.jpg")

    small = client.get(f"/api/photos/{photo_id}?size=small")
    assert small.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(small.content)).size == (480, 360)
    assert client.get(f"/api/photos/{photo_id}?size=huge").status_code == 422


def test_other_photos_are_served_as_they_were_saved(client):
    photo_id = _board_photo(client, "fake-board.png")

    response = client.get(f"/api/photos/{photo_id}")
    assert response.headers["content-type"] == "image/png"
    with open(_only_file(), "rb") as f:
        assert response.content == f.read()
    assert client.get("/api/photos/99").status_code == 404


CACHE = "private, no-cache"


def test_every_photo_answer_is_checked_again_each_time(client):
    for name in ("fake-board.jpg", "fake-board.heic"):
        photo_id = _board_photo(client, name)
        for query in ("", "?size=small"):
            assert client.get(f"/api/photos/{photo_id}{query}").headers["cache-control"] == CACHE


def test_a_photo_the_browser_already_has_is_not_sent_again(client):
    for name in ("fake-board.jpg", "fake-board.heic"):
        photo_id = _board_photo(client, name)
        for query in ("", "?size=small"):
            url = f"/api/photos/{photo_id}{query}"
            first = client.get(url)
            for sent in (first.headers["etag"], f'W/"other", W/{first.headers["etag"]}'):
                again = client.get(url, headers={"If-None-Match": sent})
                assert (again.status_code, again.content) == (304, b"")
                assert again.headers["cache-control"] == CACHE  # still asked again the next time
                assert again.headers["etag"] == first.headers["etag"]
            changed = client.get(url, headers={"If-None-Match": '"another"'})
            assert (changed.status_code, changed.content) == (200, first.content)

    # Knowing the ETag opens nothing: not on the public host, not once the photo is deleted.
    known = {"If-None-Match": first.headers["etag"]}
    assert client.get(url, headers={**known, "Host": MCP_HOST}).status_code == 404
    client.delete(f"/api/photos/{photo_id}")
    assert client.get(url, headers=known).status_code == 404


def test_the_smaller_copies_are_made_once_and_kept_on_disk(client, monkeypatch):
    jpg = _board_photo(client, "fake-board.jpg")
    heic = _board_photo(client, "fake-board.heic")
    calls = []
    real = storage.as_jpeg
    monkeypatch.setattr(storage, "as_jpeg", lambda *args: calls.append(args) or real(*args))

    first = [
        client.get(f"/api/photos/{jpg}?size=small"),
        client.get(f"/api/photos/{heic}"),
        client.get(f"/api/photos/{heic}?size=small"),
    ]
    assert len(calls) == 3
    second = [
        client.get(f"/api/photos/{jpg}?size=small"),
        client.get(f"/api/photos/{heic}"),
        client.get(f"/api/photos/{heic}?size=small"),
    ]
    assert len(calls) == 3  # nothing made again
    assert [r.content for r in first] == [r.content for r in second]
    assert Image.open(io.BytesIO(second[2].content)).size == (480, 360)


def test_many_new_photos_are_opened_one_at_a_time(monkeypatch):
    # Each big photo takes hundreds of MB while its copy is made: six at once used over 2 GB.
    names = [storage.save_file((FIXTURES / "fake-board.jpg").read_bytes(), ".jpg") for _ in range(3)]
    now, most, made = [], [], []
    real = storage.as_jpeg

    def watched(name, max_side):
        now.append(name)
        most.append(len(now))
        time.sleep(0.05)
        made.append(name)
        try:
            return real(name, max_side)
        finally:
            now.remove(name)

    monkeypatch.setattr(storage, "as_jpeg", watched)
    with ThreadPoolExecutor(6) as pool:  # each photo asked for twice
        paths = list(pool.map(lambda name: storage.jpeg_copy_path(name, 480), names * 2))
    assert max(most) == 1
    assert sorted(made) == sorted(names)
    assert all(os.path.exists(path) for path in paths)


def test_deleting_a_photo_removes_its_smaller_copies(client):
    photo_id = _board_photo(client, "fake-board.heic")
    client.get(f"/api/photos/{photo_id}")
    client.get(f"/api/photos/{photo_id}?size=small")
    assert len(os.listdir(storage.PHOTOS_DIR)) == 3

    client.delete(f"/api/photos/{photo_id}")
    assert os.listdir(storage.PHOTOS_DIR) == []


def _only_file():
    (name,) = os.listdir(storage.PHOTOS_DIR)
    return storage.file_path(name)


def test_a_bag_can_get_a_photo(client, db):
    bag_id = client.post("/api/bags", json={}).json()["id"]

    sent = client.post(f"/api/bags/{bag_id}/photos", files=[photo("fake-board.jpg")])
    assert [f["status"] for f in sent.json()] == ["added"]
    assert db.query(models.Photo).one().bag_id == bag_id
    assert client.post("/api/bags/99/photos", files=[photo()]).status_code == 404


def test_deleting_a_photo_keeps_its_parts(client, db):
    board_id = client.post("/api/boards", data={"name": "Mainboard"}, files=[photo("fake-board.jpg")]).json()["board"][
        "id"
    ]
    photo_row = db.query(models.Photo).one()
    db.add(models.Part(board_id=board_id, kind="ic", designator="U3", photo_id=photo_row.id))
    db.commit()
    photo_id, path = photo_row.id, storage.file_path(photo_row.file_name)

    assert client.delete(f"/api/photos/{photo_id}").status_code == 204
    assert not os.path.exists(path)
    assert client.get(f"/api/photos/{photo_id}").status_code == 404
    db.expire_all()
    part = db.query(models.Part).one()
    assert (part.designator, part.photo_id) == ("U3", None)
    assert client.delete(f"/api/photos/{photo_id}").status_code == 404


def test_a_deleted_photos_id_is_never_given_again(client):
    # One id, one picture: a reused id would show a new photo as an old one.
    first = _board_photo(client, "fake-board.jpg")
    client.delete(f"/api/photos/{first}")
    second = _board_photo(client, "fake-board.png")
    assert second != first


def test_a_photo_whose_file_is_gone_is_not_found(client):
    # e.g. a database restored without its photos folder
    photo_id = client.post("/api/boards", data={"name": "B"}, files=[photo()]).json()["board"]["photos"][0]["id"]
    with SessionLocal() as db:
        os.remove(storage.file_path(db.get(models.Photo, photo_id).file_name))
    assert client.get(f"/api/photos/{photo_id}").status_code == 404
