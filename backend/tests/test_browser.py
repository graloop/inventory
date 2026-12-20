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

from app.main import app  # noqa: E402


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
