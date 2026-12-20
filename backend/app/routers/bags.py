# The labelled bags (or boxes, drawers) that hold everything unsorted. A bag's
# label is what is written on it; deleting a bag keeps its boards and supplies,
# with no bag, but removes the bag's own photos.

import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..database import get_db
from ..models import Bag, Board, Photo, Supply
from ..schemas import BagBoard, BagCreate, BagDetail, BagOut, BagSupply, BagUpdate, PhotoOut

router = APIRouter(prefix="/api/bags", tags=["bags"])

_NUMBERED = re.compile(r"B(\d+)", re.IGNORECASE)  # labels are unique whatever the case


def next_bag_label(db: Session) -> str:
    """B1, B2...: one more than the highest B<number> in use ("Drawer 2" doesn't count)."""
    numbers = [int(m.group(1)) for label in db.scalars(select(Bag.label)) if (m := _NUMBERED.fullmatch(label))]
    return f"B{max(numbers, default=0) + 1}"


def _get_or_404(db: Session, bag_id: int) -> Bag:
    bag = db.get(Bag, bag_id)
    if bag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bag not found.")
    return bag


def _require_free_label(db: Session, label: str, ignore_id: int | None = None) -> None:
    # casefold() in Python rather than SQLite's lower(), which only knows ASCII.
    for other in db.scalars(select(Bag)):
        if other.label.casefold() == label.casefold() and other.id != ignore_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "This label is already used by another bag.")


# Declared before "/{bag_id}" so "next-label" isn't read as an id.
@router.get("/next-label")
def next_label(db: Session = Depends(get_db)):
    return {"label": next_bag_label(db)}


@router.get("", response_model=list[BagOut])
def list_bags(db: Session = Depends(get_db)):
    return list(db.scalars(select(Bag).order_by(Bag.id)))


@router.get("/{bag_id}", response_model=BagDetail)
def get_bag(bag_id: int, db: Session = Depends(get_db)):
    bag = _get_or_404(db, bag_id)
    boards = db.scalars(select(Board).where(Board.bag_id == bag.id).order_by(Board.id))
    supplies = db.scalars(select(Supply).where(Supply.bag_id == bag.id).order_by(Supply.id))
    photos = db.scalars(select(Photo).where(Photo.bag_id == bag.id).order_by(Photo.id))
    return BagDetail(
        **BagOut.model_validate(bag).model_dump(),
        boards=[BagBoard.model_validate(b) for b in boards],
        supplies=[BagSupply.model_validate(s) for s in supplies],
        photos=[PhotoOut.model_validate(p) for p in photos],
    )


@router.post("", response_model=BagOut, status_code=status.HTTP_201_CREATED)
def create_bag(body: BagCreate, db: Session = Depends(get_db)):
    label = body.label or next_bag_label(db)
    _require_free_label(db, label)
    bag = Bag(label=label, notes=body.notes)
    db.add(bag)
    db.commit()
    return bag


@router.patch("/{bag_id}", response_model=BagOut)
def update_bag(bag_id: int, body: BagUpdate, db: Session = Depends(get_db)):
    bag = _get_or_404(db, bag_id)
    if body.label is not None:
        _require_free_label(db, body.label, ignore_id=bag.id)
        bag.label = body.label
    if "notes" in body.model_fields_set:
        bag.notes = body.notes
    db.commit()
    return bag


@router.delete("/{bag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bag(bag_id: int, db: Session = Depends(get_db)):
    bag = _get_or_404(db, bag_id)
    # The bag's own photos would be left with no owner at all, so they go too.
    photos = list(db.scalars(select(Photo).where(Photo.bag_id == bag.id)))
    names = [p.file_name for p in photos]
    for photo in photos:
        db.delete(photo)
    db.delete(bag)  # the database leaves its boards and supplies with no bag
    db.commit()
    for name in names:  # files only once the rows are really gone
        storage.delete_file(name)
