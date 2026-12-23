# The page itself: that it's served at its addresses, and that nothing is left
# untranslated. The French list is easy to forget, so a test keeps it honest.

import pathlib
import re
from html.parser import HTMLParser

import pytest

from app.kinds import AMOUNTS, PART_KINDS, SUPPLY_KINDS
from app.version import VERSION

ROOT = pathlib.Path(__file__).parent.parent
FRONTEND = ROOT / "frontend"
FR_SOURCE = (FRONTEND / "js/core/fr.js").read_text(encoding="utf-8")
JS_FILES = [p for p in (FRONTEND / "js").rglob("*.js") if p.name != "fr.js"]
JS_SOURCE = "\n".join(p.read_text(encoding="utf-8") for p in JS_FILES)
# Same in both languages, or not language at all.
NOT_TRANSLATED = {"Inventory", "graloop", "gral", "p", "×", "English", "Français", "Inventory v__APP_VERSION__"}
# Every address the page answers (the router in js/main.js shows the right screen for each).
PAGE_ADDRESSES = [
    "/",
    "/?q=m3",
    "/?unread=1",
    "/board/5",
    "/add",
    "/supplies",
    "/supply/5",
    "/bags",
    "/bag/B7",
    "/settings",
]


def french_has(text: str) -> bool:
    bare = text.replace("\\", "")
    keys = re.findall(r'^\s*(?:"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'|(\w+)):', FR_SOURCE, re.M)
    return any(bare == (a or b or c).replace("\\", "") for a, b, c in keys)


class VisibleText(HTMLParser):
    SKIPPED = {"script", "style", "svg"}

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.found = set()

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIPPED:
            self.depth += 1
        for name, value in attrs:
            if name in ("placeholder", "aria-label", "title", "alt") and value:
                self.found.add(value)

    def handle_endtag(self, tag):
        if tag in self.SKIPPED:
            self.depth -= 1

    def handle_data(self, data):
        text = " ".join(data.split())
        if text and not self.depth:
            self.found.add(text)


def test_every_index_html_text_has_french():
    parser = VisibleText()
    parser.feed((FRONTEND / "index.html").read_text(encoding="utf-8"))
    missing = {text for text in parser.found - NOT_TRANSLATED if not french_has(text)}
    assert not missing


def test_every_script_string_has_french():
    strings = re.findall(r"\bt\(\s*(?:\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)')", JS_SOURCE)
    assert strings
    missing = {a or b for a, b in strings if not french_has(a or b)}
    assert not missing


def test_every_server_message_has_french():
    source = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app").rglob("*.py"))
    messages = re.findall(r'FileRejected\("([^"]+)"\)', source)
    messages += re.findall(r'HTTPException\(\s*(?:status\.HTTP_\w+|\d+),\s*"([^"]+)"', source)
    messages += re.findall(r'\bmessage="([^"]+)"', source)  # what an upload says about one file
    messages += re.findall(r'"detail": "([^"]+)", "files"', source)  # an upload with no photo added
    assert len(messages) > 10
    missing = {m for m in messages if not french_has(m)}
    assert not missing


def test_index_is_served_with_versioned_assets(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Inventory" in response.text
    assert re.search(r'src="/js/main\.js\?v=\d+"', response.text)
    assert re.search(r'href="/css/base\.css\?v=\d+"', response.text)


@pytest.mark.parametrize("address", PAGE_ADDRESSES)
def test_every_page_address_opens_the_same_page(client, address):
    response = client.get(address)
    assert response.status_code == 200
    assert response.text == client.get("/").text


def test_the_graloop_logo_is_at_the_top(client):
    html = client.get("/").text
    assert '<span class="logo" role="img" aria-label="graloop">gral<svg' in html
    assert html.index('class="logo"') < html.index("<main>")


def test_the_top_bar_has_the_five_tabs(client):
    html = client.get("/").text
    for tab in ("tab-transition", "tab-boards", "tab-supplies", "tab-bags", "tab-search"):
        assert f'id="{tab}"' in html


def test_scripts_and_styles_are_served(client):
    for path in ("/js/main.js", "/css/base.css", "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon.svg"):
        assert client.get(path).status_code == 200, path


def test_every_module_a_script_imports_exists():
    for script in JS_FILES:
        for target in re.findall(r'(?:from |import )"(\.[^"]+)"', script.read_text(encoding="utf-8")):
            assert (script.parent / target).resolve().exists(), f"{script.name} -> {target}"


def test_scripts_never_build_html_from_strings():
    # A part's marking comes from outside: it must only ever go in as text.
    assert "innerHTML" not in JS_SOURCE
    assert "insertAdjacentHTML" not in JS_SOURCE


def test_scripts_never_use_browser_popups():
    # A pop-up would also stop the Claude extension, which can't answer one.
    assert not re.search(r"\b(?:confirm|alert|prompt)\(", JS_SOURCE)


def test_every_kind_has_a_label_in_the_scripts():
    kinds_js = (FRONTEND / "js/core/kinds.js").read_text(encoding="utf-8")
    for kind in (*PART_KINDS, *SUPPLY_KINDS, *AMOUNTS):
        assert re.search(rf"\b{kind}:", kinds_js), kind


def test_the_scripts_key_lists_match_the_server_s():
    kinds_js = (FRONTEND / "js/core/kinds.js").read_text(encoding="utf-8")
    for name, server in (("PART_KINDS", PART_KINDS), ("SUPPLY_KINDS", SUPPLY_KINDS), ("AMOUNTS", AMOUNTS)):
        body = re.search(rf"export const {name} = \[(.*?)\];", kinds_js, re.S).group(1)
        assert re.findall(r'"(\w+)"', body) == list(server), name


CSS = {p.name: p.read_text(encoding="utf-8") for p in (FRONTEND / "css").glob("*.css")}


def _tokens(block_start: str) -> set[str]:
    block = CSS["base.css"].split(block_start, 1)[1].split("}", 1)[0]
    return set(re.findall(r"(--[\w-]+):", block))


def test_pink_colours():
    base = CSS["base.css"]
    assert "--accent: #db2777" in base
    assert "--nav-bg: #500724" in base
    assert "stroke: #f472b6" in base  # the loop on the dark bar


def test_night_mode_sets_every_colour_the_day_sets():
    day, night = _tokens(":root {"), _tokens(':root[data-theme="dark"] {')
    assert len(day) > 15
    assert day == night


def test_screen_styles_only_use_the_colour_settings():
    # A colour written straight into these files would stay the same at night.
    # White text on a pink button reads well in both.
    for name, css in CSS.items():
        if name == "base.css":
            continue
        colours = set(re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)", css))
        assert colours <= {"#fff"}, (name, colours)


def test_night_mode_is_set_before_the_page_is_drawn(client):
    html = client.get("/").text
    head = html.split("</head>", 1)[0]
    assert "dataset.theme" in head
    assert "inv_theme" in head
    assert head.index("dataset.theme") < head.index("stylesheet")
    assert 'id="theme-switch"' in html and 'role="switch"' in html
    assert "#500724" in head  # theme-color


def test_api_docs_are_off_by_default(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_version_shows_in_settings(client):
    assert f"Inventory v{VERSION}<" in client.get("/").text


SETTINGS_JS = (FRONTEND / "js/views/settings.js").read_text(encoding="utf-8")


def test_settings_draws_the_language_switch_before_asking_the_server():
    # A failed /api/devices must not leave the old screen under the Settings address.
    body = SETTINGS_JS.split("export async function render", 1)[1]
    assert "languageSection()" in body
    assert body.index("languageSection()") < body.index("await ")


def test_settings_server_calls_never_reject_unhandled():
    # Every call is inside a try, so a failure (a reload after a save included) shows in the status line.
    calls = [m.start() for m in re.finditer(r"await api\(", SETTINGS_JS)]
    assert calls
    for at in calls:
        assert "try {" in SETTINGS_JS[max(0, at - 250) : at], at
    # The reload after a save is loadDevices, which catches its own errors.
    assert "render(container)" not in SETTINGS_JS.replace("export async function render(container)", "")


# --- The screens (js/views/) ---

VIEWS = {p.name: p.read_text(encoding="utf-8") for p in (FRONTEND / "js/views").glob("*.js")}
CORE_WIDGETS = FRONTEND / "js/core/widgets.js"


def test_every_screen_in_the_router_has_a_real_view():
    # Not the Task 6 stubs: a screen draws more than its heading.
    for name in ("boards", "add", "board", "supplies", "supply", "bags", "bag", "search"):
        assert len(VIEWS[f"{name}.js"].splitlines()) > 20, name


def test_add_board_photo_input_uses_the_camera():
    # On a phone, one button opens the camera, the other the photo library.
    source = CORE_WIDGETS.read_text(encoding="utf-8")
    assert 'capture: "environment"' in source
    assert 'accept: "image/*"' in source
    assert "multiple" in source
    assert "photoChooser(" in VIEWS["add.js"] and "photoChooser(" in source  # also inside photoSection
    assert all("photoSection(" in VIEWS[name] for name in ("board.js", "supply.js", "bag.js"))


def test_delete_buttons_take_two_clicks():
    # Every view or widget that sends a DELETE does it from twoClickButton (never confirm()).
    for name, source in {**VIEWS, "widgets.js": CORE_WIDGETS.read_text(encoding="utf-8")}.items():
        if '"DELETE"' in source:
            assert "twoClickButton(" in source, name
    assert "confirm(" not in JS_SOURCE


def test_every_screen_call_to_the_server_is_inside_a_try():
    # A failed call shows in a status line; it never leaves a half-drawn screen with nothing said.
    for name, source in VIEWS.items():
        for match in re.finditer(r"await api\(|await getOnce\(", source):
            before = source[: match.start()]
            opened = before.rfind("try {")
            # The nearest try before the call is still open: no catch has closed it.
            assert opened != -1 and "} catch" not in before[opened:], (
                name,
                source[match.start() - 40 : match.start() + 40],
            )


def test_links_to_original_photos_open_the_image_not_the_router():
    widgets = CORE_WIDGETS.read_text(encoding="utf-8")
    assert 'target: "_blank"' in widgets and 'rel: "noopener"' in widgets
    # And the router lets any /api/ address through, whoever forgot the target.
    assert '"/api/"' in (FRONTEND / "js/core/router.js").read_text(encoding="utf-8")


def test_the_screen_styles_are_linked_by_the_page():
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    for name in ("boards", "board", "supplies", "bags"):
        assert f'href="/css/{name}.css"' in html
        assert (FRONTEND / f"css/{name}.css").exists()


def test_confirming_buttons_wrap_on_a_phone():
    # "Click again: its 3 boards move to No device" is longer than a 375 px screen.
    assert re.search(r"\.confirming\s*\{[^}]*white-space:\s*normal", CSS["base.css"])


def test_counts_in_texts_have_a_singular():
    for one, many in (("{n} board", "{n} boards"), ("{n} part", "{n} parts"), ("{n} supply", "{n} supplies")):
        assert french_has(one) and french_has(many)
    assert 'plural(n, t("{n} board"), t("{n} boards"))' in SETTINGS_JS


# --- Review fixes ---


@pytest.mark.parametrize("address", ["/bag/Shelf%202%2Fleft", "/bag/Shelf 2/left", "/bag/Shelf%202/left", "/bag/B7"])
def test_a_bag_label_with_a_slash_opens_the_page(client, address):
    response = client.get(address)
    assert response.status_code == 200
    assert response.text == client.get("/").text


def test_bag_addresses_round_trip_a_slash():
    # bagPath() encodes the label, the router decodes it again.
    assert "encodeURIComponent(label)" in CORE_WIDGETS.read_text(encoding="utf-8")
    main_js = (FRONTEND / "js/main.js").read_text(encoding="utf-8")
    assert re.search(r"/\^\\/bag\\/\(\.\+\)\$/", main_js) and "decodeURIComponent(found[1])" in main_js


def test_double_taps_cannot_save_twice():
    board = VIEWS["board.js"]
    submit = board.split('addPart.addEventListener("submit"', 1)[1].split("// --- Save and next", 1)[0]
    # The form is read before the job is queued (a first tap empties it), and the button waits.
    assert submit.index("newPart.read()") < submit.index("queue(")
    assert "addPartButton.disabled = true" in submit and "addPartButton.disabled = false" in submit
    for name in ("add.js",):
        forms = VIEWS[name].split('form.addEventListener("submit"')[1:]
        assert len(forms) == 2  # a board and a supply
        for form in forms:
            body = form.split("return form;", 1)[0]
            assert "save.disabled = true" in body and "save.disabled = false" in body, name


def test_a_new_device_or_bag_on_the_board_can_be_saved_without_editing_its_name():
    widgets = CORE_WIDGETS.read_text(encoding="utf-8")
    # A visible, labelled button commits the prefilled name (no edit, no "change" event).
    assert 'el("button", { type: "button" }, saveLabel)' in widgets
    assert "saveNew?.addEventListener" in widgets
    for label in ("Save new device", "Save new bag"):
        assert french_has(label)
    board = VIEWS["board.js"]
    assert (
        "devicePicker(devices, board.device_id, (value)" in board and "bagPicker(bags, board.bag_id, (value)" in board
    )


def test_a_new_device_or_bag_is_created_once_however_it_is_asked_for():
    # The name's box, the Save button and a double tap can all call value() while the create runs.
    widgets = CORE_WIDGETS.read_text(encoding="utf-8")
    value = widgets.split("async function value()", 1)[1].split('menu.addEventListener("change"', 1)[0]
    assert "if (creating) return creating;" in value
    assert value.index("if (creating) return creating;") < value.index("create(text)")
    assert "saveNew.disabled = true" in value and "saveNew.disabled = false" in value
    assert ".finally(" in value  # re-enabled after an error too
