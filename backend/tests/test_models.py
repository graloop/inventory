# The tables' rules (what happens on delete, what must be unique) and the photo checks.

import io
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import models, storage
from app.database import SessionLocal, add_missing_columns, engine

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def test_deleting_a_device_keeps_its_boards(db):
    device = models.Device(name="Ender 3")
    board = models.Board(name="Mainboard", device=device)
    db.add(board)
    db.commit()
    db.delete(device)
    db.commit()
    db.refresh(board)
    assert board.device_id is None


def test_deleting_a_board_deletes_its_parts_and_photo_rows(db):
    board = models.Board(name="Mainboard")
    db.add(board)
    db.flush()
    db.add_all(
        [
            models.Part(board_id=board.id, marking="FAKE123"),
            models.Photo(board_id=board.id, file_name="a.jpg", sha256="a" * 64, width=1, height=1),
        ]
    )
    db.commit()
    assert len(board.parts) == 1 and len(board.photos) == 1  # loaded: the cascade must still work
    db.delete(board)
    db.commit()
    assert db.query(models.Part).count() == 0
    assert db.query(models.Photo).count() == 0


def test_deleting_a_supply_deletes_its_photo_rows(db):
    supply = models.Supply(kind="screw")
    supply.photos.append(models.Photo(file_name="a.jpg", sha256="b" * 64, width=1, height=1))
    db.add(supply)
    db.commit()
    assert len(supply.photos) == 1
    db.delete(supply)
    db.commit()
    assert db.query(models.Photo).count() == 0


def test_bag_labels_are_unique(db):
    db.add(models.Bag(label="B1"))
    db.commit()
    db.add(models.Bag(label="B1"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_board_is_unread_until_read_at(db):
    board = models.Board(name="Mainboard")
    assert board.unread
    board.read_at = datetime.now(UTC)
    assert not board.unread


def test_supply_is_unread_until_it_has_a_spec():
    assert models.Supply(kind="screw").unread
    assert not models.Supply(kind="screw", spec="M3 x 8 socket head").unread


def test_storage_refuses_a_pdf():
    with pytest.raises(storage.FileRejected, match="This file isn't an image."):
        storage.check_file(b"%PDF-1.4 fake")


@pytest.mark.parametrize(
    ("name", "extension"), [("fake-board.jpg", ".jpg"), ("fake-board.png", ".png"), ("fake-board.heic", ".heic")]
)
def test_storage_accepts_the_fake_photos(name, extension):
    assert storage.check_file((FIXTURES / name).read_bytes()).extension == extension


def test_thumbnail_is_at_most_480px():
    data = (FIXTURES / "fake-board.heic").read_bytes()
    name = storage.save_file(data, ".heic")
    assert storage.image_size(data) == (1200, 900)
    thumb = Image.open(io.BytesIO(storage.as_jpeg(name, max_side=480)))
    assert thumb.format == "JPEG"
    assert max(thumb.size) == 480
    assert max(Image.open(io.BytesIO(storage.as_jpeg(name))).size) == 1200


def test_a_column_added_by_an_upgrade_keeps_its_foreign_key(db):
    # The parts table as an older version would have made it, before a part had a photo.
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE older AS SELECT * FROM parts"))
        conn.execute(text("ALTER TABLE older DROP COLUMN photo_id"))
        conn.execute(text("DROP TABLE parts"))
        conn.execute(text("ALTER TABLE older RENAME TO parts"))
    engine.dispose()  # as when the app starts: connections kept from other tests remember the newer table
    add_missing_columns()

    photo = models.Photo(file_name="a.jpg", sha256="a" * 64, width=1, height=1)
    db.add(photo)
    db.flush()
    db.execute(text("INSERT INTO parts (id, photo_id) VALUES (1, :photo)"), {"photo": photo.id})
    db.commit()
    db.delete(photo)
    db.commit()
    assert db.execute(text("SELECT id, photo_id FROM parts")).all() == [(1, None)]
    with pytest.raises(IntegrityError):  # and a photo that doesn't exist is refused
        db.execute(text("UPDATE parts SET photo_id = 99"))
