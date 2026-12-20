# Serving and deleting photos, whatever they belong to.

import io
import os

import pytest
from PIL import Image

from app import models, storage
from app.database import SessionLocal
from tests.test_boards import photo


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
