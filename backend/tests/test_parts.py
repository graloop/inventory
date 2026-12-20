# The parts API: adding, changing and deleting a part, and what it refuses.

import pytest

from app import models
from app.database import SessionLocal


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def _board(client):
    return client.post("/api/boards", data={"name": "Mainboard"}).json()["board"]["id"]


def _part(client, board_id, **fields):
    return client.post(f"/api/boards/{board_id}/parts", json={"kind": "ic", "qty": 3, **fields})


def test_add_edit_delete_part(client, db):
    board_id = _board(client)
    created = _part(client, board_id, marking="TMC2209", needs_review=True)
    assert created.status_code == 201, created.text
    part = created.json()
    assert (part["board_id"], part["marking"], part["qty"], part["qty_used"], part["needs_review"]) == (
        board_id, "TMC2209", 3, 0, True,
    )  # fmt: skip
    assert client.get(f"/api/boards/{board_id}").json()["part_count"] == 1

    # Saving by hand clears "needs review", unless the body sets it.
    edited = client.patch(f"/api/parts/{part['id']}", json={"qty_used": 1, "description": " Stepper driver "})
    assert edited.status_code == 200
    assert (edited.json()["qty_used"], edited.json()["description"], edited.json()["needs_review"]) == (
        1, "Stepper driver", False,
    )  # fmt: skip
    kept = client.patch(f"/api/parts/{part['id']}", json={"needs_review": True}).json()
    assert kept["needs_review"] is True
    # A field saved together with the box as it is shown keeps the flag.
    both = client.patch(f"/api/parts/{part['id']}", json={"description": "Stepper", "needs_review": True}).json()
    assert (both["description"], both["needs_review"]) == ("Stepper", True)

    assert client.delete(f"/api/parts/{part['id']}").status_code == 204
    assert client.delete(f"/api/parts/{part['id']}").status_code == 404
    assert db.query(models.Part).count() == 0


def test_cannot_use_more_than_there_are(client, db):
    board_id = _board(client)
    refused = _part(client, board_id, qty=2, qty_used=3)
    assert refused.status_code == 422
    assert refused.json()["detail"] == "More used than there are."

    part = _part(client, board_id, qty=2).json()
    refused = client.patch(f"/api/parts/{part['id']}", json={"qty_used": 3})
    assert refused.status_code == 422
    assert refused.json()["detail"] == "More used than there are."
    # Lowering qty below what is used is the same mistake.
    client.patch(f"/api/parts/{part['id']}", json={"qty_used": 2})
    assert client.patch(f"/api/parts/{part['id']}", json={"qty": 1}).status_code == 422
    assert db.query(models.Part).one().qty_used == 2  # nothing half-saved
    assert db.query(models.Part).one().qty == 2


def test_unknown_kind_is_refused(client):
    board_id = _board(client)
    assert _part(client, board_id, kind="gizmo").status_code == 422
    part = _part(client, board_id).json()
    assert client.patch(f"/api/parts/{part['id']}", json={"kind": "gizmo"}).status_code == 422
    assert client.get("/api/parts?kind=gizmo").status_code == 422
    assert _part(client, board_id, qty=0).status_code == 422


def test_missing_board_or_photo_is_404(client):
    assert _part(client, 99).status_code == 404
    board_id = _board(client)
    assert _part(client, board_id, photo_id=99).status_code == 404
    assert client.patch("/api/parts/99", json={"qty": 1}).status_code == 404


def test_list_parts_filters(client):
    board_id = _board(client)
    _part(client, board_id, kind="regulator", description="Régulateur 5V", qty=1, qty_used=1)
    _part(client, board_id, kind="ic", marking="TMC2209")

    def found(query):
        return [p["kind"] for p in client.get(f"/api/parts?{query}").json()]

    assert found("") == ["regulator", "ic"]
    assert found("kind=ic") == ["ic"]
    assert found("available=true") == ["ic"]
    assert found("available=false") == ["regulator"]
    assert found("q=regulateur") == ["regulator"]
    assert found("q=mainboard+tmc") == ["ic"]
