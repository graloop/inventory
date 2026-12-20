# The parts found on a board: adding one, listing them all, changing or deleting one.

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..kinds import PART_KINDS
from ..models import Board, Part, Photo
from ..schemas import PartCreate, PartOut, PartUpdate
from ..searching import part_matches

router = APIRouter(prefix="/api", tags=["parts"])


def _get_or_404(db: Session, part_id: int) -> Part:
    part = db.get(Part, part_id)
    if part is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Part not found.")
    return part


def _check(db: Session, qty: int, qty_used: int, photo_id: int | None) -> None:
    if qty_used > qty:
        raise HTTPException(422, "More used than there are.")
    if photo_id is not None and db.get(Photo, photo_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found.")


@router.get("/parts", response_model=list[PartOut])
def list_parts(q: str = "", kind: str | None = None, available: bool | None = None, db: Session = Depends(get_db)):
    if kind is not None and kind not in PART_KINDS:
        raise HTTPException(422, "Unknown kind.")
    query = select(Part).options(joinedload(Part.board).joinedload(Board.device)).order_by(Part.id)
    if kind is not None:
        query = query.where(Part.kind == kind)
    if available is not None:
        query = query.where((Part.qty - Part.qty_used > 0) == available)
    return [p for p in db.scalars(query) if part_matches(q, p)]


@router.post("/boards/{board_id}/parts", response_model=PartOut, status_code=status.HTTP_201_CREATED)
def add_part(board_id: int, body: PartCreate, db: Session = Depends(get_db)):
    if db.get(Board, board_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Board not found.")
    _check(db, body.qty, body.qty_used, body.photo_id)
    part = Part(board_id=board_id, **body.model_dump())
    db.add(part)
    db.commit()
    return part


@router.patch("/parts/{part_id}", response_model=PartOut)
def update_part(part_id: int, body: PartUpdate, db: Session = Depends(get_db)):
    part = _get_or_404(db, part_id)
    changes = body.model_dump(exclude_unset=True)
    # A field sent as null is "keep it", except the text ones and photo_id, which it clears.
    for field in ("kind", "qty", "qty_used", "needs_review"):
        if changes.get(field, 0) is None:
            del changes[field]
    _check(db, changes.get("qty", part.qty), changes.get("qty_used", part.qty_used), changes.get("photo_id"))
    changes.setdefault("needs_review", False)  # saved by hand: it has been looked at
    for field, value in changes.items():
        setattr(part, field, value)
    db.commit()
    return part


@router.delete("/parts/{part_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_part(part_id: int, db: Session = Depends(get_db)):
    db.delete(_get_or_404(db, part_id))
    db.commit()
