# The boards: adding one with its photos, listing what is still unread, changing
# or deleting a board, and marking it read (Claude is done with its photos).

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import storage
from ..database import get_db
from ..models import Bag, Board, Device
from ..schemas import BoardCreated, BoardDetail, BoardOut, BoardUpdate, FileResult, ReadAnswer, tidy_text
from .photos import add_photos

router = APIRouter(prefix="/api/boards", tags=["boards"])


def _get_or_404(db: Session, board_id: int) -> Board:
    board = db.get(Board, board_id)
    if board is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Board not found.")
    return board


def _require_device_and_bag(db: Session, device_id: int | None, bag_id: int | None) -> None:
    if device_id is not None and db.get(Device, device_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found.")
    if bag_id is not None and db.get(Bag, bag_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bag not found.")


@router.get("", response_model=list[BoardOut])
def list_boards(unread: bool = False, db: Session = Depends(get_db)):
    query = (
        select(Board)
        .outerjoin(Device)
        .options(selectinload(Board.photos), selectinload(Board.parts))
        # Boards with no device last, after every device's.
        .order_by(Device.name.is_(None), func.lower(Device.name), func.lower(Board.name), Board.id)
    )
    if unread:
        query = query.where(Board.read_at.is_(None))
    return list(db.scalars(query))


@router.get("/{board_id}", response_model=BoardDetail)
def get_board(board_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, board_id)


@router.post("", response_model=BoardCreated)
def create_board(
    name: str | None = Form(None, max_length=100),
    device_id: int | None = Form(None),
    bag_id: int | None = Form(None),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    name = tidy_text(name)
    if name is None and not files:
        raise HTTPException(422, "A board needs a name or a photo.")
    _require_device_and_bag(db, device_id, bag_id)
    board = Board(name=name or "", device_id=device_id, bag_id=bag_id)
    db.add(board)
    if name is None:  # from the Transition tab: "#12" until Claude in Chrome gives it a real name
        db.flush()
        board.name = f"#{board.id}"
    db.commit()  # a named board is kept even if every photo fails: the person can add them again
    results = add_photos(db, files, board=board)
    if name is None and not any(r.status == "added" for r in results):
        # Only photos, and none was added (all repeats or not images): an empty "#12" would sit unread for nothing.
        db.delete(board)
        db.commit()
        raise HTTPException(422, "No photo was added: they were already saved, or aren't images.")
    return BoardCreated(board=board, files=results)


@router.patch("/{board_id}", response_model=BoardOut)
def update_board(board_id: int, body: BoardUpdate, db: Session = Depends(get_db)):
    board = _get_or_404(db, board_id)
    _require_device_and_bag(db, body.device_id, body.bag_id)
    if body.name is not None:
        board.name = body.name
    for field in ("device_id", "bag_id", "notes"):
        if field in body.model_fields_set:
            setattr(board, field, getattr(body, field))
    db.commit()
    return board


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_board(board_id: int, db: Session = Depends(get_db)):
    board = _get_or_404(db, board_id)
    names = [p.file_name for p in board.photos]  # the rows go with the board, the files don't
    db.delete(board)
    db.commit()
    for name in names:  # files only once the rows are really gone
        storage.delete_file(name)


@router.post("/{board_id}/photos", response_model=list[FileResult])
def add_board_photos(board_id: int, files: list[UploadFile], db: Session = Depends(get_db)):
    return add_photos(db, files, board=_get_or_404(db, board_id))


@router.post("/{board_id}/read", response_model=ReadAnswer)
def mark_read(board_id: int, db: Session = Depends(get_db)):
    board = _get_or_404(db, board_id)
    board.read_at = datetime.now(UTC)
    db.commit()
    # Save and next: the unread board with the lowest id, this one never.
    next_id = db.scalar(select(func.min(Board.id)).where(Board.read_at.is_(None), Board.id != board.id))
    return ReadAnswer(next_id=next_id)
