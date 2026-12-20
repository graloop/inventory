# The shapes of what the API accepts and answers. FastAPI checks every request
# against these and answers 422 when something doesn't fit.

from datetime import datetime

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
