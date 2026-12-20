# The shapes of what the API accepts and answers. FastAPI checks every request
# against these and answers 422 when something doesn't fit.

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def tidy_text(value):
    """Extra spaces and empty strings out: an empty field is no value."""
    if not isinstance(value, str):
        return value
    return value.strip() or None


# --- Devices ---


class DeviceCreate(BaseModel):
    name: str = Field(max_length=100)
    notes: str | None = None

    _name = field_validator("name", mode="before")(tidy_text)
    _notes = field_validator("notes", mode="before")(tidy_text)


class DeviceUpdate(BaseModel):
    """A change sends only what changed: no name means keep it, notes: null clears them."""

    name: str | None = Field(default=None, max_length=100)
    notes: str | None = None

    _name = field_validator("name", mode="before")(tidy_text)
    _notes = field_validator("notes", mode="before")(tidy_text)


class DeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    notes: str | None
    board_count: int = 0


# --- Bags ---


class BagCreate(BaseModel):
    # Empty: the page asks /api/bags/next-label first, but the API fills it in too.
    label: str | None = Field(default=None, max_length=40)
    notes: str | None = None

    _label = field_validator("label", mode="before")(tidy_text)
    _notes = field_validator("notes", mode="before")(tidy_text)


class BagUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=40)
    notes: str | None = None

    _label = field_validator("label", mode="before")(tidy_text)
    _notes = field_validator("notes", mode="before")(tidy_text)


class BagBoard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    device_id: int | None
    unread: bool


class BagSupply(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    spec: str | None
    qty: int | None
    amount: str | None
    needs_review: bool
    unread: bool


class BagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    notes: str | None
    created_at: datetime


class BagDetail(BagOut):
    boards: list[BagBoard]
    supplies: list[BagSupply]


# --- Photos and boards ---


class PhotoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    width: int
    height: int


class FileResult(BaseModel):
    """What happened to one uploaded file: one bad file never stops the others."""

    filename: str
    status: Literal["added", "duplicate", "error"]
    message: str | None = None


class BoardUpdate(BaseModel):
    """No name means keep it; device_id / bag_id: null takes the board out of it."""

    name: str | None = Field(default=None, max_length=100)
    device_id: int | None = None
    bag_id: int | None = None
    notes: str | None = None

    _name = field_validator("name", mode="before")(tidy_text)
    _notes = field_validator("notes", mode="before")(tidy_text)


class BoardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    device_id: int | None
    bag_id: int | None
    notes: str | None
    unread: bool
    part_count: int
    photos: list[PhotoOut]


class PartOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    board_id: int
    designator: str | None
    marking: str | None
    part_number: str | None
    kind: str
    description: str | None
    qty: int
    qty_used: int
    needs_review: bool
    photo_id: int | None


class BoardDetail(BoardOut):
    parts: list[PartOut]


class BoardCreated(BaseModel):
    board: BoardOut
    files: list[FileResult]


class ReadAnswer(BaseModel):
    next_id: int | None
