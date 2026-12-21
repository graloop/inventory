# Finding parts and supplies by words. Used by the search route and the parts list.

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .database import fold
from .kinds import KIND_NAMES
from .models import Bag, Board, Part, Supply


@dataclass
class Hit:
    type: str  # "part" or "supply"
    id: int
    title: str
    detail: str
    available: str  # "2 of 3", "12", "lots"
    bag_label: str | None
    board_id: int | None
    board_name: str | None
    device_name: str | None
    link_path: str


def matches(query: str, *fields: str | None) -> bool:
    """Every word of the query is somewhere in the fields; case and accents don't count."""
    text = fold(" ".join(f for f in fields if f))
    squeezed = text.replace(" ", "")  # so "5v" finds "5 V"
    return all(word in text or word in squeezed for word in fold(query).split())


def kind_words(kind: str) -> str:
    """The kind's key and its English and French names, all searchable."""
    return " ".join((kind, *KIND_NAMES.get(kind, ())))


def part_matches(query: str, part: Part) -> bool:
    device = part.board.device
    return matches(
        query, part.marking, part.part_number, part.designator, kind_words(part.kind), part.description,
        part.board.name, device.name if device else None,
    )  # fmt: skip


def supply_matches(query: str, supply: Supply) -> bool:
    return matches(query, kind_words(supply.kind), supply.spec, supply.notes)


def supply_used_up(supply: Supply) -> bool:
    return supply.qty == 0 and not supply.amount


def search(db: Session, q: str, include_used: bool = False) -> list[Hit]:
    """Available hits first, then by title. A blank query finds nothing."""
    if not q.strip():
        return []
    bags = dict(db.execute(select(Bag.id, Bag.label)).all())
    found: list[tuple[bool, str, Hit]] = []  # (used up, title, hit): what the order is made from

    # shortcut: Python-side matching over all rows, fine to tens of thousands of rows;
    # move to SQLite FTS if it gets slow.
    parts = db.scalars(select(Part).options(joinedload(Part.board).joinedload(Board.device)))
    for part in parts:
        used_up = part.qty - part.qty_used <= 0
        if (used_up and not include_used) or not part_matches(q, part):
            continue
        title = part.description or part.part_number or part.marking or part.kind
        # "·" separates them: one inside a marking becomes "-", so it can't split into a fake field.
        others = dict.fromkeys(
            x.replace("·", "-") for x in (part.part_number, part.marking, part.designator, part.kind) if x
        )
        board = part.board
        found.append((used_up, fold(title), Hit(
            "part", part.id, title, " · ".join(x for x in others if x != title),
            f"{part.qty - part.qty_used} of {part.qty}", bags.get(board.bag_id), board.id, board.name,
            board.device.name if board.device else None, f"/board/{board.id}",
        )))  # fmt: skip

    for supply in db.scalars(select(Supply)):
        used_up = supply_used_up(supply)
        if supply.unread or (used_up and not include_used) or not supply_matches(q, supply):
            continue
        title = supply.spec or supply.kind
        available = str(supply.qty) if supply.qty else supply.amount or ("" if supply.qty is None else "0")
        found.append((used_up, fold(title), Hit(
            "supply", supply.id, title, supply.kind if supply.spec else "", available,
            bags.get(supply.bag_id), None, None, None, f"/supply/{supply.id}",
        )))  # fmt: skip

    found.sort(key=lambda row: row[:2])
    return [hit for _, _, hit in found]
