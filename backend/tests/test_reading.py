# Sorting with the Claude extension: the unread chain, the plain-words instructions on
# the page, and that Save and next saves what is in the boxes before it marks anything read.

from pathlib import Path

from tests.test_boards import _board, photo

PHOTOS = ("fake-board.jpg", "fake-board.png", "fake-board.heic")
FRONTEND = Path(__file__).parent.parent / "frontend/js"
BOARD_JS = (FRONTEND / "views/board.js").read_text(encoding="utf-8")
SUPPLY_JS = (FRONTEND / "views/supply.js").read_text(encoding="utf-8")
BOARDS_JS = (FRONTEND / "views/boards.js").read_text(encoding="utf-8")
FR_JS = (FRONTEND / "core/fr.js").read_text(encoding="utf-8")

BOARD_COPY = (
    "Look at every photo. If the board is only a number (#12), give it a name and pick its device "
    "(New device… if it isn't in the list). Add one row per part you can read: marking as printed, part number, type, "
    "short description, quantity. Tick “Needs review” when unsure; never guess. Then press Save and next."
)
SUPPLY_COPY = (
    "Look at the photo. Fill in the type, the size or spec, and a count or an amount. "
    "Tick “Needs review” when unsure; never guess. Then press Save and next."
)


def test_save_and_next_walks_every_unread_board(client):
    ids = [_board(client, f"Board {n}", files=[photo(name)])["board"]["id"] for n, name in enumerate(PHOTOS)]
    seen, current = [], ids[0]
    while current is not None:
        seen.append(current)
        current = client.post(f"/api/boards/{current}/read").json()["next_id"]
    assert seen == ids
    assert client.get("/api/boards?unread=1").json() == []


def test_reading_instructions_are_on_the_page():
    assert BOARD_COPY in BOARD_JS
    assert SUPPLY_COPY in SUPPLY_JS
    for copy in (BOARD_COPY, SUPPLY_COPY):
        assert f'"{copy}"' in FR_JS


def test_save_and_next_saves_the_rows_before_it_marks_read():
    # The extension may set a box's value without a change event, so the button reads every box itself.
    handler = BOARD_JS[BOARD_JS.index("saveNext.addEventListener") :]
    assert 0 < handler.index("await saveEveryPart(") < handler.index("/read`")
    handler = SUPPLY_JS[SUPPLY_JS.index("saveNext.addEventListener") :]
    assert 0 < handler.index("await save(") < handler.index("/api/supplies?unread=1")


def test_the_unread_list_says_nothing_left_once():
    assert BOARDS_JS.count("Nothing left to read") == 1
    assert "Nothing to read." not in BOARDS_JS + FR_JS


def test_the_fake_boards_for_the_real_try_are_distinct():
    fixtures = Path(__file__).parent / "fixtures"
    files = [fixtures / f"fake-{name}.jpg" for name in ("a4988", "ams1117", "atmega328")]
    assert len({f.read_bytes() for f in files}) == 3


def test_save_and_next_refuses_an_empty_number_names_the_part_and_disables_the_button():
    saving = BOARD_JS[BOARD_JS.index("async function saveEveryPart") : BOARD_JS.index("// --- Save and next")]
    assert 'inputs[key].value === ""' in saving
    # the same check guards the Add part row, before it is created
    assert saving.index("needNumbers(newPart)") < saving.index("await createPart(")
    assert saving.count("needNumbers(") == 2  # a row, the Add part row
    assert 't("Fill in a number.")' in saving
    assert saving.index("needNumbers(row") < saving.index("differs(row")  # first, then
    assert saving.index("needNumbers(row") < saving.index('json("PATCH"')  # refused before anything is sent
    assert 't("Part {n}", { n: row.n })' in saving
    for source in (BOARD_JS, SUPPLY_JS):
        click = source[source.index("saveNext.addEventListener") :]
        assert click.index("saveNext.disabled = true") < click.index("saveNext.disabled = false")
        assert "finally" in click
