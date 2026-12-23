# Finding parts and supplies by words. Used by the search route and the parts list.

import re
from dataclasses import dataclass
from functools import lru_cache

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


def other_numbers(word: str) -> set[str]:
    """The singulars an English or French plural may come from, and the plurals that change the word's end
    ("relay" is already inside "relays", but "battery" isn't inside "batteries"). Some aren't real words
    ("chassi"): they are only looked for as the end of a word, so they find nothing."""
    # A part number (LM358S) or a size is never a plural, nor a short word (TVS, bus, vis), IC aside.
    if any(c.isdigit() for c in word) or (len(word) < 4 and word != "ics"):
        return set()
    found = set()
    if word.endswith("s") and not word.endswith("ss"):
        found.add(word[:-1])  # resistors, résistances
    if word.endswith(("ches", "shes", "sses", "ses", "xes", "zes")):
        found.add(word[:-2])  # switches, boxes
    if word.endswith("ies"):
        found.add(word[:-3] + "y")  # batteries
    if word.endswith(("aux", "eux", "oux")):
        found.add(word[:-1])  # tuyaux
    if word.endswith("aux"):
        found.add(word[:-3] + "al")  # cristaux
    if word.endswith("al"):
        found.add(word[:-2] + "aux")
    if re.search("[^aeiou]y$", word):
        found.add(word[:-1] + "ies")
    return found


_LETTER = r"[^\W\d_]"


@lru_cache(maxsize=256)
def _other_number_pattern(word: str) -> re.Pattern | None:
    """Finds one of other_numbers() as the end of a word ("controller" in "microcontroller", but not
    "len" in "length"), or as several whole words put together ("heatsink" for "heat sink")."""
    found = [
        f"{re.escape(other)}(?!{_LETTER})|(?<!{_LETTER}){' ?'.join(map(re.escape, other))}(?!{_LETTER})"
        for other in sorted(other_numbers(word))
    ]
    return re.compile("|".join(found)) if found else None


def matches(query: str, *fields: str | None) -> bool:
    """Every word of the query is somewhere in the fields; case, accents and singular or plural don't count."""
    text = fold(" ".join(f for f in fields if f))
    squeezed = text.replace(" ", "")  # so "5v" finds "5 V"
    return all(
        word in text or word in squeezed or ((other := _other_number_pattern(word)) and other.search(text))
        for word in fold(query).split()
    )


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
