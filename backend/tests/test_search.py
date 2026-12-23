# Searching parts and supplies: every word, any case, accents ignored.

from app import searching
from app.database import SessionLocal


def _board(client, name="Mainboard", **fields):
    return client.post("/api/boards", data={"name": name, **fields}).json()["board"]["id"]


def _supply(client, **fields):
    response = client.post("/api/supplies", json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def _titles(client, query, **params):
    return [h["title"] for h in client.get("/api/search", params={"q": query, **params}).json()]


def test_search_needs_every_word_ignores_case_and_accents(client):
    _supply(client, kind="brass_insert", spec="M3 × 5 × 4 insert", qty=40)
    client.post(f"/api/boards/{_board(client)}/parts", json={"kind": "regulator", "description": "Régulateur 5V"})

    assert _titles(client, "m3 insert") == ["M3 × 5 × 4 insert"]
    assert _titles(client, "M3 BRASS_INSERT") == ["M3 × 5 × 4 insert"]  # the kind key counts
    assert _titles(client, "regulateur 5v") == ["Régulateur 5V"]
    assert _titles(client, "RÉGULATEUR") == ["Régulateur 5V"]
    assert _titles(client, "m3 wire") == []
    assert _titles(client, "  ") == []


def test_search_finds_kind_names_in_french_and_numbers_with_a_space(client):
    # Claude writes "5 V regulator" in English; the French page searches "régulateur 5V".
    client.post(f"/api/boards/{_board(client)}/parts", json={"kind": "regulator", "description": "5 V regulator"})
    _supply(client, kind="brass_insert", spec="M3 x 5 x 4", amount="lots")

    assert _titles(client, "régulateur 5V") == ["5 V regulator"]
    assert _titles(client, "regulator 5v") == ["5 V regulator"]
    assert _titles(client, "insert laiton m3") == ["M3 x 5 x 4"]
    assert _titles(client, "brass insert") == ["M3 x 5 x 4"]
    assert _titles(client, "condensateur") == []


def test_kind_names_match_the_page():
    # The page's labels live in kinds.js and fr.js; search must use the same words.
    import re
    from pathlib import Path

    from app.kinds import KIND_NAMES, PART_KINDS, SUPPLY_KINDS

    core = Path(__file__).parents[1] / "frontend" / "js" / "core"
    english = dict(re.findall(r'^  (\w+): t\("([^"]+)"\)', (core / "kinds.js").read_text(), re.M))
    french = {
        k.strip('"'): v for k, v in re.findall(r'^  ("[^"]+"|\w+): "([^"]+)"', (core / "fr.js").read_text(), re.M)
    }
    assert set(KIND_NAMES) == set(PART_KINDS) | set(SUPPLY_KINDS)
    for key, (en, fr) in KIND_NAMES.items():
        assert english[key] == en, key
        assert french[en] == fr, key


def test_search_finds_parts_and_supplies_with_their_bag(client):
    device = client.post("/api/devices", json={"name": "Ender 3"}).json()
    bag = client.post("/api/bags", json={}).json()
    board_id = _board(client, device_id=device["id"], bag_id=bag["id"])
    part = client.post(
        f"/api/boards/{board_id}/parts",
        json={"kind": "ic", "marking": "TMC2209", "designator": "U3", "qty": 3, "qty_used": 1},
    ).json()
    supply = _supply(client, kind="screw", spec="M3 x 8", amount="lots", bag_id=bag["id"])
    loose = _supply(client, kind="screw", spec="M4 x 8", qty=12)

    hits = client.get("/api/search", params={"q": "ender tmc"}).json()  # device name matches too
    assert hits == [
        {
            "type": "part", "id": part["id"], "title": "TMC2209", "detail": "U3 · ic", "available": "2 of 3",
            "bag_label": bag["label"], "board_id": board_id, "board_name": "Mainboard",
            "device_name": "Ender 3", "link_path": f"/board/{board_id}",
        }
    ]  # fmt: skip

    by_title = {h["title"]: h for h in client.get("/api/search", params={"q": "screw"}).json()}
    assert by_title["M3 x 8"] == {
        "type": "supply", "id": supply["id"], "title": "M3 x 8", "detail": "screw", "available": "lots",
        "bag_label": bag["label"], "board_id": None, "board_name": None, "device_name": None,
        "link_path": f"/supply/{supply['id']}",
    }  # fmt: skip
    assert (by_title["M4 x 8"]["available"], by_title["M4 x 8"]["bag_label"]) == ("12", None)
    assert loose["id"] == by_title["M4 x 8"]["id"]


def test_used_up_parts_are_hidden_unless_asked(client):
    board_id = _board(client)
    url = f"/api/boards/{board_id}/parts"
    client.post(url, json={"kind": "ic", "marking": "ZZ-used", "qty": 2, "qty_used": 2})
    client.post(url, json={"kind": "ic", "marking": "ZZ-free", "qty": 2, "qty_used": 1})
    _supply(client, kind="nut", spec="ZZ nut gone", qty=0)
    _supply(client, kind="nut", spec="ZZ nut few", amount="few")
    _supply(client, kind="nut", spec="ZZ nut counted", qty=4)

    assert _titles(client, "zz") == ["ZZ nut counted", "ZZ nut few", "ZZ-free"]
    everything = client.get("/api/search", params={"q": "zz", "include_used": True}).json()
    assert [(h["title"], h["available"]) for h in everything] == [
        ("ZZ nut counted", "4"),
        ("ZZ nut few", "few"),
        ("ZZ-free", "1 of 2"),
        ("ZZ nut gone", "0"),
        ("ZZ-used", "0 of 2"),
    ]  # fmt: skip  (available first, then by title)
    with SessionLocal() as db:
        assert [h.title for h in searching.search(db, "zz", include_used=True)][-2:] == ["ZZ nut gone", "ZZ-used"]


def test_unread_supplies_are_not_searched(client):
    _supply(client, kind="screw")  # a photo waiting to be read: nothing to find yet
    _supply(client, kind="screw", spec="M3 x 8", qty=2)

    assert _titles(client, "screw") == ["M3 x 8"]
    assert _titles(client, "screw", include_used="true") == ["M3 x 8"]


def test_micro_is_found_typed_as_u(client):
    board = client.post("/api/boards", data={"name": "PSU"}).json()["board"]["id"]
    client.post(f"/api/boards/{board}/parts", json={"description": "cap 10 µF", "kind": "capacitor"})
    client.post(f"/api/boards/{board}/parts", json={"description": "cap 47 uF", "kind": "capacitor"})
    assert [h["title"] for h in client.get("/api/search?q=10uf").json()] == ["cap 10 µF"]
    assert [h["title"] for h in client.get("/api/search?q=47µF").json()] == ["cap 47 uF"]


def test_a_plural_finds_what_is_stored_in_the_singular(client):
    board = _board(client)
    for part in (
        {"kind": "resistor", "description": "10k 1%"},
        {"kind": "microcontroller", "marking": "ATmega328P"},
        {"kind": "crystal", "description": "16 MHz"},
        {"kind": "ic", "marking": "NE555"},
        {"kind": "other", "description": "tactile switch"},
        {"kind": "other", "description": "coin battery"},
        {"kind": "other", "description": "aluminium heat sink, small"},
    ):
        client.post(f"/api/boards/{board}/parts", json=part)
    _supply(client, kind="brass_insert", spec="M3 × 5 × 4", qty=40)
    _supply(client, kind="other", spec="tuyau silicone", qty=1)

    for query, title in {
        "m3 inserts": "M3 × 5 × 4",
        "inserts en laiton": "M3 × 5 × 4",
        "resistors": "10k 1%",
        "Résistances 10k": "10k 1%",
        "controllers": "microcontroller",
        "microcontrôleurs": "microcontroller",
        "crystals": "16 MHz",
        "cristaux": "16 MHz",
        "ICs": "ic",
        "circuits intégrés": "ic",
        "switches": "tactile switch",
        "batteries": "coin battery",
        "heatsinks": "aluminium heat sink, small",
        "tuyaux": "tuyau silicone",
    }.items():
        # Both searches: everything, and the parts list. (A part with no description is titled by its marking.)
        title = {"microcontroller": "ATmega328P", "ic": "NE555"}.get(title, title)
        assert _titles(client, query) == [title], query
        if "M3" not in title and "tuyau" not in title:
            assert len(client.get("/api/parts", params={"q": query}).json()) == 1, query


def test_a_singular_finds_what_is_stored_in_the_plural():
    for query, stored in [
        ("insert", "M3 inserts"),
        ("battery", "AA batteries"),
        ("switch", "toggle switches"),
        ("signal", "relais 2 signaux"),
        ("tuyau", "tuyaux"),
    ]:
        assert searching.matches(query, stored), query


def test_times_sign_and_x_are_the_same(client):
    _supply(client, kind="screw", spec="M3 × 8", qty=5)
    _supply(client, kind="screw", spec="M4 x 8", qty=5)
    for query in ("m3 x 8", "m3x8", "M3×8", "m3 × 8 screws"):
        assert _titles(client, query) == ["M3 × 8"], query
    assert _titles(client, "m4 × 8") == _titles(client, "m4×8") == ["M4 x 8"]


def test_words_that_only_look_plural_find_nothing_new():
    for query, stored in [
        ("lens", "length 5 mm"),
        ("sens", "vis en laiton"),
        ("bus", "bumper"),
        ("tvs", "TV mainboard"),
        ("gps", "GP 1200"),
        ("cms", "fil 10 cm"),
        ("vis", "video"),
        ("brass", "bras"),
        ("fans", "infant"),
        ("5vs", "5 V"),
        ("lm358s", "LM358"),
        ("irf540ns", "IRF540N"),
    ]:
        assert not searching.matches(query, stored), query
    for query, stored in [
        ("lens", "lens"),
        ("bus", "I2C bus"),
        ("tvs", "TVS diode"),
        ("vis", "Vis M3"),
        ("brass", "brass insert"),
        ("lm358s", "LM358S"),
        ("sensors", "Sensor"),
        ("relais", "Relais"),
    ]:
        assert searching.matches(query, stored), query
