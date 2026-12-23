# Photos: adding them to a board, supply or bag (the same per-file steps for all
# three), and serving or deleting any photo by its id. The files are never served
# directly: only this API hands them out.

import hashlib
import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.staticfiles import NotModifiedResponse

from .. import storage
from ..database import get_db
from ..models import Bag, Board, Photo, Supply
from ..schemas import FileResult

router = APIRouter(prefix="/api", tags=["photos"])

SMALL_SIDE = 480  # px, the longest side of ?size=small
# The browser asks again each time; the ETag makes that a cheap 304 (_photo_file). Not cached "for good":
# restoring an older backup can hand an old id to a new photo.
REVALIDATE = {"Cache-Control": "private, no-cache"}


def _add_file(db: Session, upload: UploadFile, owner: dict) -> FileResult:
    filename = upload.filename or "file"
    # One byte over the limit is enough to know it's too big.
    data = upload.file.read(storage.MAX_UPLOAD_BYTES + 1)
    try:
        checked = storage.check_file(data)
        width, height = storage.image_size(data)
        sha256 = hashlib.sha256(data).hexdigest()
        if db.scalar(select(Photo.id).where(Photo.sha256 == sha256)) is not None:
            return FileResult(filename=filename, status="duplicate")
    except storage.FileRejected as err:
        return FileResult(filename=filename, status="error", message=str(err))
    except (OSError, ValueError, SyntaxError):  # Pillow's ways of saying the file is damaged
        return FileResult(filename=filename, status="error", message="This image is damaged and can't be read.")

    stored_name = None
    try:
        stored_name = storage.save_file(data, checked.extension)
        db.add(Photo(file_name=stored_name, sha256=sha256, width=width, height=height, **owner))
        if "board_id" in owner:  # a new photo is something new for Claude to read
            db.get(Board, owner["board_id"]).read_at = None
        db.commit()
    except IntegrityError:
        # The same file, sent twice at the same moment: the first one won.
        db.rollback()
        storage.delete_file(stored_name)
        return FileResult(filename=filename, status="duplicate")
    except (OSError, SQLAlchemyError):
        # One bad file never stops the others: forget this one, whatever was already saved.
        db.rollback()
        storage.delete_file(stored_name)
        return FileResult(filename=filename, status="error", message="This file could not be saved.")
    return FileResult(filename=filename, status="added")


def add_photos(
    db: Session,
    files: list[UploadFile],
    *,
    board: Board | None = None,
    supply: Supply | None = None,
    bag: Bag | None = None,
) -> list[FileResult]:
    """Adds each file to the one owner given; a bad or repeated file doesn't stop the rest."""
    owner = {k: o.id for k, o in (("board_id", board), ("supply_id", supply), ("bag_id", bag)) if o is not None}
    return [_add_file(db, upload, owner) for upload in files]


def nothing_added(results: list[FileResult]) -> JSONResponse:
    """The refusal when a board or supply made only for its photos got none. It says what happened to each
    file: "already saved" and "could not be saved" are not the same news."""
    files = [r.model_dump() for r in results]
    return JSONResponse({"detail": "No photo was added.", "files": files}, status_code=422)


@router.post("/bags/{bag_id}/photos", response_model=list[FileResult])
def add_bag_photos(bag_id: int, files: list[UploadFile], db: Session = Depends(get_db)):
    bag = db.get(Bag, bag_id)
    if bag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bag not found.")
    return add_photos(db, files, bag=bag)


def _get_or_404(db: Session, photo_id: int) -> Photo:
    photo = db.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found.")
    return photo


def _photo_file(request: Request, path: str, media_type: str) -> Response:
    """The file, or a 304 with no picture in it when the browser's copy (the ETag it sends) is still the right one."""
    # os.stat here: a file that's gone is a 404 now, not a 500 while sending. It also gives the ETag.
    response = FileResponse(path, media_type=media_type, headers=REVALIDATE, stat_result=os.stat(path))
    kept = [tag.strip().removeprefix("W/") for tag in request.headers.get("if-none-match", "").split(",")]
    return NotModifiedResponse(response.headers) if response.headers["etag"] in kept else response


@router.get("/photos/{photo_id}")
def get_photo(photo_id: int, request: Request, size: Literal["small"] | None = None, db: Session = Depends(get_db)):
    photo = _get_or_404(db, photo_id)
    extension = photo.file_name[photo.file_name.rfind(".") :]
    try:
        if size == "small" or extension == ".heic":  # browsers can't show HEIC
            path = storage.jpeg_copy_path(photo.file_name, SMALL_SIDE if size else None)
            return _photo_file(request, path, "image/jpeg")
        return _photo_file(request, storage.file_path(photo.file_name), storage.MEDIA_TYPES[extension])
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found.") from None


@router.delete("/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_photo(photo_id: int, db: Session = Depends(get_db)):
    photo = _get_or_404(db, photo_id)
    name = photo.file_name
    db.delete(photo)  # the database leaves the parts that pointed to it with no photo
    db.commit()
    storage.delete_file(name)  # the file only once the row is really gone
