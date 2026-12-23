# The supplies API: things counted or just "lots", read or unread, with photos.

import os
from pathlib import Path

import pytest

from app import models, storage
from app.database import SessionLocal
from tests.test_boards import photo

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def test_supply_with_count_or_amount(client):
    counted = client.post("/api/supplies", json={"kind": "brass_insert", "spec": "M3 x 5", "qty": 40})
    assert counted.status_code == 201, counted.text
    assert (counted.json()["qty"], counted.json()["amount"], counted.json()["unread"]) == (40, None, False)

    lots = client.post("/api/supplies", json={"kind": "wire", "spec": "22 AWG red", "amount": "lots"})
    assert lots.status_code == 201
    assert lots.json()["amount"] == "lots"

    assert client.post("/api/supplies", json={"spec": "x", "amount": "tons"}).status_code == 422
    assert client.post("/api/supplies", json={"spec": "x", "kind": "gizmo", "qty": 1}).status_code == 422
    assert client.post("/api/supplies", json={"spec": "x", "qty": -1}).status_code == 422
    assert client.post("/api/supplies", json={"spec": "x", "qty": 1, "bag_id": 9}).status_code == 404


def test_supply_needs_an_amount_once_read(client):
    # No spec yet: an unread supply, waiting for Claude to read its photo.
    unread = client.post("/api/supplies", json={})
    assert unread.status_code == 201
    assert unread.json()["unread"] is True
    assert [s["id"] for s in client.get("/api/supplies?unread=true").json()] == [unread.json()["id"]]

    refused = client.post("/api/supplies", json={"spec": "M3 x 8 socket head"})
    assert refused.status_code == 422
    assert refused.json()["detail"] == "A supply needs a count or an amount."

    # Reading it means giving a count or an amount; 0 is a count (used up).
    sid = unread.json()["id"]
    assert client.patch(f"/api/supplies/{sid}", json={"spec": "M3 x 8"}).status_code == 422
    done = client.patch(f"/api/supplies/{sid}", json={"spec": "M3 x 8", "qty": 0})
    assert done.status_code == 200
    assert done.json()["unread"] is False
    assert client.get("/api/supplies?unread=true").json() == []
    assert client.get("/api/supplies?kind=screw").json() == []
    assert len(client.get("/api/supplies?kind=other").json()) == 1


def test_supply_edit_and_delete_removes_its_photos(client, db):
    sid = client.post("/api/supplies", json={}).json()["id"]
    data = (FIXTURES / "fake-board.jpg").read_bytes()
    added = client.post(f"/api/supplies/{sid}/photos", files=[("files", ("a.jpg", data, "image/jpeg"))])
    assert [f["status"] for f in added.json()] == ["added"]
    shown = client.get(f"/api/supplies/{sid}").json()
    assert len(shown["photos"]) == 1
    assert client.post("/api/supplies/99/photos", files=[("files", ("a.jpg", data, "image/jpeg"))]).status_code == 404

    bag = client.post("/api/bags", json={}).json()
    patched = client.patch(f"/api/supplies/{sid}", json={"bag_id": bag["id"], "notes": " box ", "qty": 5})
    assert (patched.json()["bag_id"], patched.json()["notes"]) == (bag["id"], "box")

    assert len(os.listdir(storage.PHOTOS_DIR)) == 1
    assert client.delete(f"/api/supplies/{sid}").status_code == 204
    assert os.listdir(storage.PHOTOS_DIR) == []
    assert db.query(models.Photo).count() == 0
    assert client.get(f"/api/supplies/{sid}").status_code == 404
    assert client.delete(f"/api/supplies/{sid}").status_code == 404


def test_a_supply_is_counted_or_by_amount_never_both(client):
    sid = client.post("/api/supplies", json={"kind": "screw", "spec": "M3 x 8", "qty": 5}).json()["id"]

    to_amount = client.patch(f"/api/supplies/{sid}", json={"amount": "lots"}).json()
    assert (to_amount["qty"], to_amount["amount"]) == (None, "lots")
    to_count = client.patch(f"/api/supplies/{sid}", json={"qty": 7}).json()
    assert (to_count["qty"], to_count["amount"]) == (7, None)

    both = client.patch(f"/api/supplies/{sid}", json={"qty": 1, "amount": "few"})
    assert both.status_code == 422
    assert both.json()["detail"] == "Give a count or an amount, not both."
    assert client.post("/api/supplies", json={"spec": "x", "qty": 1, "amount": "few"}).status_code == 422
    assert client.get(f"/api/supplies/{sid}").json()["qty"] == 7  # nothing half-saved


def test_a_read_supply_keeps_its_spec(client):
    supply = client.post("/api/supplies", json={"kind": "screw", "spec": "M3 x 8", "amount": "lots"}).json()["id"]
    refused = client.patch(f"/api/supplies/{supply}", json={"spec": "  "})
    assert (refused.status_code, refused.json()["detail"]) == (422, "A supply needs a spec.")
    assert client.get(f"/api/supplies/{supply}").json()["unread"] is False


def test_an_absurd_count_is_refused_not_a_crash(client):
    assert client.post("/api/supplies", json={"kind": "screw", "spec": "M3", "qty": 10**30}).status_code == 422


def test_a_new_supply_with_no_spec_and_no_photo_added_is_not_kept(client):
    board = client.post("/api/boards", files=[photo()]).json()["board"]["id"]  # the same photo, already saved

    def send(supply, address="photos?new=1", name="fake-board.jpg"):
        return client.post(f"/api/supplies/{supply['id']}/{address}", files=[photo(name)])

    refused = send(client.post("/api/supplies", json={}).json())
    assert (refused.status_code, refused.json()["detail"]) == (422, "No photo was added.")
    assert [f["status"] for f in refused.json()["files"]] == ["duplicate"]
    assert client.get("/api/supplies").json() == []

    # One with a spec, one whose photo was added, and one that was already there are all kept.
    for supply, address, name in (
        ({"spec": "M3 x 8", "qty": 5}, "photos?new=1", "fake-board.jpg"),
        ({}, "photos?new=1", "fake-board.png"),
        ({}, "photos", "fake-board.jpg"),
    ):
        assert send(client.post("/api/supplies", json=supply).json(), address, name).status_code == 200
    assert len(client.get("/api/supplies").json()) == 3
    assert client.get(f"/api/boards/{board}").json()["photos"]
