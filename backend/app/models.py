# The database tables: devices, their boards and the boards' parts, supplies, bags and photos.

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class AppState(Base):
    """Small things to remember between restarts."""

    __tablename__ = "app_state"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))  # e.g. "Ender 3"
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    boards: Mapped[list["Board"]] = relationship(back_populates="device", passive_deletes=True)


class Bag(Base):
    __tablename__ = "bags"

    id: Mapped[int] = mapped_column(primary_key=True)
    # What is written on the bag: B1, B2... UNIQUE so two bags never share a label.
    label: Mapped[str] = mapped_column(String(40), unique=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Board(Base):
    __tablename__ = "boards"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), index=True)
    bag_id: Mapped[int | None] = mapped_column(ForeignKey("bags.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(100))  # e.g. "Mainboard"
    notes: Mapped[str | None] = mapped_column(Text)
    # Empty until Claude has read the photos: that is what "unread" means.
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    device: Mapped[Device | None] = relationship(back_populates="boards")
    # delete-orphan so deleting a board whose collections are loaded deletes the rows too
    # (passive_deletes alone would try to null board_id); passive_deletes skips loading them otherwise.
    parts: Mapped[list["Part"]] = relationship(
        back_populates="board", cascade="all, delete-orphan", passive_deletes=True
    )
    photos: Mapped[list["Photo"]] = relationship(
        back_populates="board", foreign_keys="Photo.board_id", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def unread(self) -> bool:
        return self.read_at is None

    @property
    def part_count(self) -> int:
        return len(self.parts)


class Supply(Base):
    __tablename__ = "supplies"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), default="other")
    spec: Mapped[str | None] = mapped_column(String(200))  # e.g. "M3 x 8 socket head, steel"
    qty: Mapped[int | None] = mapped_column(Integer)  # for things I count
    amount: Mapped[str | None] = mapped_column(String(4))  # few | some | lots, for things I don't
    bag_id: Mapped[int | None] = mapped_column(ForeignKey("bags.id", ondelete="SET NULL"), index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    needs_review: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    photos: Mapped[list["Photo"]] = relationship(
        back_populates="supply", foreign_keys="Photo.supply_id", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def unread(self) -> bool:
        return not self.spec


class Photo(Base):
    """One of three owners: a board, a supply or a bag (the bag's own photo)."""

    __tablename__ = "photos"
    # An id isn't reused while the database lives (a restored backup can still wind it back, so photos aren't cached for good).
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    board_id: Mapped[int | None] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"), index=True)
    supply_id: Mapped[int | None] = mapped_column(ForeignKey("supplies.id", ondelete="CASCADE"), index=True)
    bag_id: Mapped[int | None] = mapped_column(ForeignKey("bags.id", ondelete="SET NULL"), index=True)
    file_name: Mapped[str] = mapped_column(String(100))  # a file name inside photos/
    # UNIQUE lets the database itself refuse the same photo twice.
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    board: Mapped[Board | None] = relationship(back_populates="photos", foreign_keys=[board_id])
    supply: Mapped[Supply | None] = relationship(back_populates="photos", foreign_keys=[supply_id])


class Part(Base):
    __tablename__ = "parts"

    id: Mapped[int] = mapped_column(primary_key=True)
    board_id: Mapped[int] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"), index=True)
    designator: Mapped[str | None] = mapped_column(String(20))  # printed on the board, e.g. U3
    marking: Mapped[str | None] = mapped_column(String(100))  # the text on the part, as printed
    part_number: Mapped[str | None] = mapped_column(String(100))  # what Claude decoded it as
    kind: Mapped[str] = mapped_column(String(20), default="other")
    description: Mapped[str | None] = mapped_column(String(200))
    qty: Mapped[int] = mapped_column(Integer, default=1)
    qty_used: Mapped[int] = mapped_column(Integer, default=0)
    needs_review: Mapped[bool] = mapped_column(default=False)
    # Where it was seen. Deleting the photo keeps the part.
    photo_id: Mapped[int | None] = mapped_column(ForeignKey("photos.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    board: Mapped[Board] = relationship(back_populates="parts")


# --- Claude's connector (app/mcp/) ---
# No accounts: every token belongs to the owner. Codes and tokens are stored as
# SHA-256 hashes only, so a copy of the database can't be used to connect.


class McpClient(Base):
    """A Claude app (web, desktop, phone) that registered itself as a connector."""

    __tablename__ = "mcp_clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    redirect_uris: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class McpAuthCode(Base):
    """The code a successful login hands to Claude, traded once for tokens within minutes."""

    __tablename__ = "mcp_auth_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_id: Mapped[str] = mapped_column(String(64))
    redirect_uri: Mapped[str] = mapped_column(String(255))
    code_challenge: Mapped[str] = mapped_column(String(128))  # PKCE, S256
    password_mark: Mapped[str] = mapped_column(String(16))  # see McpToken
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)


class McpToken(Base):
    """An access token (sent with every /mcp request, 1 hour) or the refresh
    token that gets the next one (MCP_TOKEN_DAYS, replaced at each use)."""

    __tablename__ = "mcp_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(16))  # access | refresh
    client_id: Mapped[str] = mapped_column(String(64))
    # A short fingerprint of MCP_PASSWORD_HASH when the token was made: a new
    # password gives a new fingerprint, and every older token stops working.
    password_mark: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
