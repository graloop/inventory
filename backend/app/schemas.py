# The shapes of what the API accepts and answers. FastAPI checks every request
# against these and answers 422 when something doesn't fit.

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .kinds import AMOUNTS, PART_KINDS, SUPPLY_KINDS

MAX_COUNT = 1_000_000  # more than any bag holds; a bigger number is a typo (and too big for SQLite)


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


class PhotoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    width: int
    height: int


class BagDetail(BagOut):
    boards: list[BagBoard]
    supplies: list[BagSupply]
    photos: list[PhotoOut]


# --- Photos and boards ---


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


# --- Parts ---


class PartCreate(BaseModel):
    designator: str | None = Field(default=None, max_length=20)
    marking: str | None = Field(default=None, max_length=100)
    part_number: str | None = Field(default=None, max_length=100)
    kind: Literal[PART_KINDS] = "other"
    description: str | None = Field(default=None, max_length=200)
    qty: int = Field(default=1, ge=1, le=MAX_COUNT)
    qty_used: int = Field(default=0, ge=0, le=MAX_COUNT)
    needs_review: bool = False
    photo_id: int | None = None

    _text = field_validator("designator", "marking", "part_number", "description", mode="before")(tidy_text)


class PartUpdate(BaseModel):
    """Only what changed. Saving by hand clears needs_review unless the body sets it."""

    designator: str | None = Field(default=None, max_length=20)
    marking: str | None = Field(default=None, max_length=100)
    part_number: str | None = Field(default=None, max_length=100)
    kind: Literal[PART_KINDS] | None = None
    description: str | None = Field(default=None, max_length=200)
    qty: int | None = Field(default=None, ge=1, le=MAX_COUNT)
    qty_used: int | None = Field(default=None, ge=0, le=MAX_COUNT)
    needs_review: bool | None = None
    photo_id: int | None = None

    _text = field_validator("designator", "marking", "part_number", "description", mode="before")(tidy_text)


# --- Supplies ---


class SupplyCreate(BaseModel):
    kind: Literal[SUPPLY_KINDS] = "other"
    spec: str | None = Field(default=None, max_length=200)  # empty: not read yet
    qty: int | None = Field(default=None, ge=0, le=MAX_COUNT)
    amount: Literal[AMOUNTS] | None = None
    bag_id: int | None = None
    notes: str | None = None
    needs_review: bool = False

    _text = field_validator("spec", "notes", mode="before")(tidy_text)


class SupplyUpdate(BaseModel):
    kind: Literal[SUPPLY_KINDS] | None = None
    spec: str | None = Field(default=None, max_length=200)
    qty: int | None = Field(default=None, ge=0, le=MAX_COUNT)
    amount: Literal[AMOUNTS] | None = None
    bag_id: int | None = None
    notes: str | None = None
    needs_review: bool | None = None

    _text = field_validator("spec", "notes", mode="before")(tidy_text)


class SupplyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    spec: str | None
    qty: int | None
    amount: str | None
    bag_id: int | None
    notes: str | None
    needs_review: bool
    unread: bool
    photos: list[PhotoOut]
