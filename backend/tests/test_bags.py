# The bags API: labels (suggested, unique), and what a bag shows and leaves behind.

import os

import pytest

from app import models, storage
from app.database import SessionLocal
from app.routers.bags import next_bag_label
from tests.test_boards import photo


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def _bag(client, label=None):
    return client.post("/api/bags", json={"label": label} if label else {}).json()


def test_next_bag_label(client, db):
    assert client.get("/api/bags/next-label").json() == {"label": "B1"}
    db.add_all([models.Bag(label="B1"), models.Bag(label="B3"), models.Bag(label="Drawer 2")])
    db.commit()
    assert client.get("/api/bags/next-label").json() == {"label": "B4"}
    assert next_bag_label(db) == "B4"


def test_next_label_counts_a_lowercase_bag(client, db):
    db.add(models.Bag(label="b1"))
    db.commit()
    assert client.get("/api/bags/next-label").json() == {"label": "B2"}


def test_a_new_bag_without_a_label_gets_the_next_one(client):
    assert _bag(client)["label"] == "B1"
    assert _bag(client)["label"] == "B2"


def test_bag_label_taken_is_409(client):
    first = _bag(client, "B1")
    taken = client.post("/api/bags", json={"label": "b1"})
    assert taken.status_code == 409
    assert taken.json()["detail"] == "This label is already used by another bag."

    other = _bag(client, "B2")
    clash = client.patch(f"/api/bags/{other['id']}", json={"label": "B1"})
    assert clash.status_code == 409
    # Keeping its own label is not a clash.
    assert client.patch(f"/api/bags/{first['id']}", json={"label": "B1", "notes": "top shelf"}).status_code == 200


def test_deleting_a_bag_leaves_its_things_with_no_bag(client, db):
    bag = _bag(client)
    db.add_all([models.Board(name="Mainboard", bag_id=bag["id"]), models.Supply(kind="screw", bag_id=bag["id"])])
    db.commit()

    assert client.delete(f"/api/bags/{bag['id']}").status_code == 204
    assert client.get(f"/api/bags/{bag['id']}").status_code == 404
    db.expire_all()
    assert db.query(models.Board).one().bag_id is None
    assert db.query(models.Supply).one().bag_id is None


def test_deleting_a_bag_removes_its_own_photos(client, db):
    bag = _bag(client)
    other = _bag(client)
    mine = storage.save_file(b"fake", ".jpg")
    theirs = storage.save_file(b"fake2", ".jpg")
    db.add_all(
        [
            models.Photo(bag_id=bag["id"], file_name=mine, sha256="a" * 64, width=1, height=1),
            models.Photo(bag_id=other["id"], file_name=theirs, sha256="b" * 64, width=1, height=1),
        ]
    )
    db.commit()

    assert client.delete(f"/api/bags/{bag['id']}").status_code == 204
    db.expire_all()
    assert [p.file_name for p in db.query(models.Photo)] == [theirs]
    assert not os.path.exists(storage.file_path(mine))
    assert os.path.exists(storage.file_path(theirs))


def test_bag_shows_its_boards_and_supplies(client, db):
    bag = _bag(client)
    other = _bag(client)
    db.add_all(
        [
            models.Board(name="Mainboard", bag_id=bag["id"]),
            models.Board(name="Elsewhere", bag_id=other["id"]),
            models.Supply(kind="insert", spec="M3 brass insert", amount="lots", bag_id=bag["id"]),
            models.Supply(kind="wire", bag_id=other["id"]),
        ]
    )
    db.commit()

    shown = client.get(f"/api/bags/{bag['id']}").json()
    assert shown["label"] == "B1"
    assert [b["name"] for b in shown["boards"]] == ["Mainboard"]
    assert shown["boards"][0]["unread"] is True
    assert [(s["kind"], s["spec"], s["amount"]) for s in shown["supplies"]] == [("insert", "M3 brass insert", "lots")]
    assert [b["label"] for b in client.get("/api/bags").json()] == ["B1", "B2"]


def test_bag_shows_its_photos(client, db):
    bag = _bag(client)
    other = _bag(client)
    client.post(f"/api/bags/{bag['id']}/photos", files=[photo("fake-board.jpg")])
    client.post(f"/api/bags/{other['id']}/photos", files=[photo("fake-board.png")])

    shown = client.get(f"/api/bags/{bag['id']}").json()
    (one,) = shown["photos"]
    assert one["id"] == db.query(models.Photo).filter_by(bag_id=bag["id"]).one().id
    assert set(one) == {"id", "width", "height"}
