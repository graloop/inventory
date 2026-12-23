# The page in a real browser (Chromium, through Playwright): the flow Claude in Chrome depends on.
# "Save and next" must save what is in every box, even a box filled without a change event (the
# extension can do that), and the Add part form, before it marks the board read.
# Skipped when Playwright or its browser isn't installed (`python -m playwright install chromium`).

import socket
import threading
import time

import pytest
import uvicorn

sync_api = pytest.importorskip("playwright.sync_api")

from app import storage  # noqa: E402
from app.main import app  # noqa: E402
from tests.test_boards import FIXTURES, photo  # noqa: E402


@pytest.fixture
def base_url():
    """The app on a free local port, in a thread, for the browser to open."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def page(base_url):
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except sync_api.Error:
            pytest.skip("Playwright's Chromium isn't installed")
        yield browser.new_page(base_url=base_url)
        browser.close()


def test_save_and_next_saves_every_box_then_marks_the_board_read(client, page):
    board = client.post("/api/boards", data={"name": "Mainboard"}).json()["board"]["id"]
    client.post(f"/api/boards/{board}/parts", json={"marking": "old"})
    page.goto(f"/board/{board}")

    row = page.locator("fieldset", has_text="Part 1")
    # Set without any event, the way a script can: only Save and next's own read of the boxes sees it.
    row.get_by_label("Marking").evaluate("(box, text) => { box.value = text; }", "A4988")
    new_part = page.locator("form", has=page.get_by_role("heading", name="Add part"))
    new_part.get_by_label("Marking").fill("AMS1117")
    new_part.get_by_label("Quantity").fill("2")

    page.get_by_role("button", name="Save and next").click()
    page.wait_for_url("**/?unread=1")  # no other board or supply waits: back to Transition

    parts = client.get(f"/api/boards/{board}").json()
    assert [(p["marking"], p["qty"]) for p in parts["parts"]] == [("A4988", 1), ("AMS1117", 2)]
    assert parts["unread"] is False


def test_after_the_last_board_save_and_next_opens_a_supply_waiting_to_be_read(client, page):
    board = client.post("/api/boards", data={"name": "PSU"}).json()["board"]["id"]
    supply = client.post("/api/supplies", json={"kind": "screw"}).json()["id"]  # no spec: unread
    page.goto(f"/board/{board}")
    page.get_by_role("button", name="Save and next").click()
    page.wait_for_url(f"**/supply/{supply}")


def test_save_and_next_saves_the_name_device_and_bag_boxes_too(client, page):
    # A Transition board: Claude in Chrome names it and picks its device, maybe without change events.
    board = client.post("/api/boards", files=[photo()]).json()["board"]["id"]
    device = client.post("/api/devices", json={"name": "Ender 3"}).json()["id"]
    page.goto(f"/board/{board}")
    page.get_by_label("Board name").evaluate("(box) => { box.value = 'Mainboard'; }")
    page.locator("label.field:has(> span:text-is('Device')) select").evaluate(
        "(menu, id) => { menu.value = String(id); }", device
    )
    page.get_by_role("button", name="Save and next").click()
    page.wait_for_url("**/?unread=1")
    saved = client.get(f"/api/boards/{board}").json()
    assert (saved["name"], saved["device_id"], saved["unread"]) == ("Mainboard", device, False)


def test_choosing_a_device_keeps_a_name_being_typed(client, page):
    board = client.post("/api/boards", data={"name": "Old"}).json()["board"]["id"]
    device = client.post("/api/devices", json={"name": "Ender 3"}).json()["id"]
    page.goto(f"/board/{board}")
    page.get_by_label("Board name").evaluate("(box) => { box.value = 'New'; }")
    page.locator("label.field:has(> span:text-is('Device')) select").select_option(str(device))
    page.get_by_text("Saved").wait_for()
    assert page.get_by_label("Board name").input_value() == "New"


def test_a_new_part_with_only_a_description_is_added(client, page):
    board = client.post("/api/boards", data={"name": "PSU"}).json()["board"]["id"]
    page.goto(f"/board/{board}")
    page.locator("form", has=page.get_by_role("heading", name="Add part")).get_by_label("Description").fill("big cap")
    page.get_by_role("button", name="Save and next").click()
    page.wait_for_url("**/?unread=1")
    assert [p["description"] for p in client.get(f"/api/boards/{board}").json()["parts"]] == ["big cap"]


def test_a_new_part_with_only_a_type_and_quantity_is_added(client, page):
    board = client.post("/api/boards", data={"name": "PSU"}).json()["board"]["id"]
    page.goto(f"/board/{board}")
    form = page.locator("form", has=page.get_by_role("heading", name="Add part"))
    form.get_by_label("Type").select_option("capacitor")
    form.get_by_label("Quantity").fill("4")
    page.get_by_role("button", name="Save and next").click()
    page.wait_for_url("**/?unread=1")
    assert [(p["kind"], p["qty"]) for p in client.get(f"/api/boards/{board}").json()["parts"]] == [("capacitor", 4)]


def test_an_untouched_add_part_form_adds_nothing(client, page):
    board = client.post("/api/boards", data={"name": "PSU"}).json()["board"]["id"]
    page.goto(f"/board/{board}")
    page.get_by_role("button", name="Save and next").click()
    page.wait_for_url("**/?unread=1")
    assert client.get(f"/api/boards/{board}").json()["parts"] == []


def test_two_quick_edits_in_one_part_row_are_both_saved(client, page):
    board = client.post("/api/boards", data={"name": "PSU"}).json()["board"]["id"]
    client.post(f"/api/boards/{board}/parts", json={"marking": "old"})
    page.goto(f"/board/{board}")
    row = page.locator("fieldset", has_text="Part 1")
    row.get_by_label("Marking").fill("A4988")
    row.get_by_label("Part number").fill("A4988SETTR")  # leaving Marking sends its save
    row.get_by_label("Description").focus()  # leaving Part number sends the second
    # Asked again until it's there: wait_for_function takes an async function's first answer, even a "no".
    for _ in range(100):
        if client.get("/api/parts?q=a4988settr").json():
            break
        page.wait_for_timeout(50)
    saved = client.get(f"/api/boards/{board}").json()["parts"][0]
    assert (saved["marking"], saved["part_number"]) == ("A4988", "A4988SETTR")
    assert row.get_by_label("Part number").input_value() == "A4988SETTR"


def test_transition_says_why_a_photo_was_not_added(client, page, monkeypatch):
    def full_disk(data, extension):
        raise OSError("disk full")

    monkeypatch.setattr(storage, "save_file", full_disk)
    page.goto("/?unread=1")
    page.get_by_label("Upload").set_input_files(FIXTURES / "fake-board.jpg")
    page.get_by_role("button", name="Save photos").click()
    page.get_by_text("fake-board.jpg: This file could not be saved.").wait_for()
    assert page.get_by_text("No photo was added.").is_visible()
    assert page.get_by_text("already saved").count() == 0


def test_the_second_click_is_asked_in_the_buttons_name_too(client, page):
    # What a screen reader and the Claude extension go by.
    board = client.post("/api/boards", data={"name": "PSU"}, files=[photo()]).json()["board"]["id"]
    client.post(f"/api/boards/{board}/parts", json={"marking": "A4988"})
    page.goto(f"/board/{board}")
    for what in ("Delete photo 1", "Delete part 1"):
        page.get_by_role("button", name=what, exact=True).click()
        asked = page.get_by_role("button", name=f"Click again to delete ({what})", exact=True)
        assert asked.inner_text() == "Click again to delete"
        asked.click()
        asked.wait_for(state="detached")
    left = client.get(f"/api/boards/{board}").json()
    assert (left["photos"], left["parts"]) == ([], [])


def test_a_blank_supply_is_not_saved(client, page):
    client.post("/api/boards", files=[photo()])
    page.goto("/add?supply=1")
    page.get_by_role("button", name="Save supply").click()
    page.get_by_text("A supply needs a spec or a photo.").wait_for()
    assert client.get("/api/supplies").json() == []

    page.get_by_label("Upload").set_input_files(FIXTURES / "fake-board.jpg")  # already saved, with the board
    page.get_by_role("button", name="Save supply").click()
    page.get_by_text("fake-board.jpg: Already saved, skipped").wait_for()
    assert client.get("/api/supplies").json() == []

    page.get_by_role("button", name="Clear photos").click()
    page.get_by_label("Upload").set_input_files(FIXTURES / "fake-board.png")
    page.get_by_role("button", name="Save supply").click()
    page.get_by_role("link", name="Open the supply").wait_for()
    (supply,) = client.get("/api/supplies").json()
    assert (supply["unread"], len(supply["photos"])) == (True, 1)
