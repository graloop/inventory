# The devices API: add, rename, delete, and what happens to a device's boards.

from app import models
from app.database import SessionLocal


def test_add_rename_delete_device(client):
    made = client.post("/api/devices", json={"name": "  Ender 3 ", "notes": "printer"})
    assert made.status_code == 201
    device = made.json()
    assert device["name"] == "Ender 3"
    assert device["board_count"] == 0

    renamed = client.patch(f"/api/devices/{device['id']}", json={"name": "Ender 3 V2"})
    assert renamed.json()["name"] == "Ender 3 V2"
    assert renamed.json()["notes"] == "printer"  # not sent, so kept

    cleared = client.patch(f"/api/devices/{device['id']}", json={"notes": None})
    assert cleared.json()["notes"] is None

    assert client.delete(f"/api/devices/{device['id']}").status_code == 204
    assert client.get("/api/devices").json() == []
    assert client.delete(f"/api/devices/{device['id']}").status_code == 404
    assert client.patch(f"/api/devices/{device['id']}", json={"name": "x"}).status_code == 404


def test_a_device_needs_a_name(client):
    assert client.post("/api/devices", json={"name": "   "}).status_code == 422


def test_deleting_a_device_moves_boards_to_no_device(client):
    device_id = client.post("/api/devices", json={"name": "Router"}).json()["id"]
    with SessionLocal() as db:
        db.add_all(
            [models.Board(name="Mainboard", device_id=device_id), models.Board(name="Radio", device_id=device_id)]
        )
        db.commit()
    assert client.get("/api/devices").json()[0]["board_count"] == 2

    assert client.delete(f"/api/devices/{device_id}").status_code == 204
    with SessionLocal() as db:
        boards = db.query(models.Board).all()
        assert len(boards) == 2
        assert all(b.device_id is None for b in boards)
