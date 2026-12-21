# The compact text the connector's tools answer with (server.py): one line per
# hit, board, part, supply and bag. Written for Claude to read and repeat to the
# user, never JSON. Words that came off a photo are copied as they are but always
# on one line: they're data, and Claude is told so (server.INSTRUCTIONS).

from ..config import get_settings
from ..models import Bag, Board, Part, Supply
from ..searching import Hit


def one_line(value: object) -> str:
    """Whatever was read off a board, squeezed onto one line, so a newline in it can't pose as a new answer line,
    and with no "·", so it can't pose as another field ("bag B1")."""
    return " ".join(str(value).replace("·", "-").split())


def joined(*fields: object) -> str:
    """The fields that have something in them, one line, separated by ·"""
    return " · ".join(one_line(f) for f in fields if f)


def count(n: int, word: str, plural: str | None = None) -> str:
    return f"{n} {word if n == 1 else plural or word + 's'}"


def link(path: str | None) -> str:
    """APP_URL + the page's address, or nothing when APP_URL isn't set."""
    base = get_settings().app_url.strip().rstrip("/")
    return f"{base}{path}" if base and path else ""


def board_name(name: str | None, device: str | None) -> str:
    return f"{name} ({device})" if device else f"{name}"


def hit_line(hit: Hit) -> str:
    """part #1 · stepper driver, 2 A · A4988 · U3 · motor_driver · available 2 of 3 · bag B7 · board Mainboard (Ender 3) · <link>"""
    return joined(
        f"{hit.type} #{hit.id}",
        hit.title,
        *hit.detail.split(" · "),  # already "·"-separated pieces (searching.py), each one kept a field
        f"available {hit.available}" if hit.available else "",
        f"bag {hit.bag_label}" if hit.bag_label else "no bag",
        f"board {board_name(hit.board_name, hit.device_name)}" if hit.board_name else "",
        link(hit.link_path),
    )


def board_line(board: Board, bag_label: str | None) -> str:
    """board #5 · Mainboard · 12 parts · bag B7 · UNREAD (...)"""
    return joined(
        f"board #{board.id}",
        board.name,
        count(board.part_count, "part"),
        f"bag {bag_label}" if bag_label else "no bag",
        "UNREAD (Claude hasn't read its photos)" if board.unread else "",
    )


def part_available(part: Part) -> str:
    left = part.qty - part.qty_used
    return f"available {left} of {part.qty}" + (" (all used)" if left <= 0 else "")


def part_line(part: Part) -> str:
    """part #1 · U3 · A4988 · motor_driver · stepper driver, 2 A · available 2 of 3 · NEEDS REVIEW"""
    named = dict.fromkeys(
        one_line(x) for x in (part.designator, part.part_number, part.marking, part.kind, part.description) if x
    )
    return joined(f"part #{part.id}", *named, part_available(part), "NEEDS REVIEW" if part.needs_review else "")


def supply_available(supply: Supply) -> str:
    if supply.qty is not None:
        return f"{supply.qty} (used up)" if supply.qty == 0 else str(supply.qty)
    return supply.amount or "unknown"


def supply_line(supply: Supply, bag_label: str | None) -> str:
    """supply #4 · M3 x 8 socket head, steel · lots · bag B2"""
    return joined(
        f"supply #{supply.id}",
        supply.spec,
        supply_available(supply),
        f"bag {bag_label}" if bag_label else "no bag",
        "NEEDS REVIEW" if supply.needs_review else "",
    )


def bag_line(bag: Bag, boards: list[str], supplies: list[str]) -> str:
    """B7 · boards: Mainboard · supplies: M3 insert, 22 AWG wire"""
    contents = []
    if boards:
        contents.append("boards: " + ", ".join(one_line(b) for b in boards))
    if supplies:
        contents.append("supplies: " + ", ".join(one_line(s) for s in supplies))
    return joined(bag.label, *(contents or ["empty"]), f"notes: {bag.notes}" if bag.notes else "")
