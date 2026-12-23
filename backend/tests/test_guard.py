# The public-host guard (app/mcp/guard.py): on the connector's public hostname
# only the connector's paths answer; on the home address they're the ones that don't.

import re

import pytest

from app.config import Settings, get_settings
from app.mcp.passwords import hash_password, verify_password

from .conftest import MCP_HOST as PUBLIC


@pytest.fixture
def public_host():
    assert get_settings().mcp_host == PUBLIC  # set by conftest.py
    return PUBLIC


@pytest.fixture
def settings_changed():
    """Lets a test change the settings; they're put back after it."""
    settings = get_settings()
    saved = settings.model_dump()
    yield settings
    for name, value in saved.items():
        setattr(settings, name, value)


def on(host):
    return {"host": host}


@pytest.mark.parametrize("path", ["/", "/board/1", "/api/boards", "/api/health", "/css/base.css", "/docs"])
def test_public_host_hides_the_app(client, public_host, path):
    response = client.get(path, headers=on(public_host))
    assert response.status_code == 404
    assert response.text == "Not found"


def test_public_host_hides_writes_too(client, public_host):
    for method, path in [("POST", "/api/boards"), ("POST", "/api/supplies"), ("DELETE", "/api/boards/1")]:
        assert client.request(method, path, headers=on(public_host), json={}).status_code == 404


def test_public_host_is_matched_whatever_the_case_or_port(client, public_host):
    for host in ["Inventory-MCP.Example", f"{PUBLIC}:443"]:
        assert client.get("/api/boards", headers=on(host)).status_code == 404


def test_a_trailing_dot_on_the_host_changes_nothing(client, public_host):
    for host in [f"{PUBLIC}.", f"{PUBLIC}.:443"]:
        assert client.get("/api/boards", headers=on(host)).status_code == 404, host
        assert client.post("/mcp", headers=on(host), json={}).status_code == 401, host  # the connector, needs a token
    for host in ["localhost.", "192.168.1.50.:8040"]:  # the home address stays the home address
        assert client.get("/api/boards", headers=on(host)).status_code == 200, host
        assert client.post("/mcp", headers=on(host), json={}).status_code == 404, host


def test_forwarded_host_counts_as_public(client, public_host):
    # A tunnel that rewrites Host to the home one still says where it came from.
    headers = {"host": "inventory:8000", "x-forwarded-host": PUBLIC}
    assert client.get("/api/boards", headers=headers).status_code == 404


def test_anything_through_cloudflare_counts_as_public(client, settings_changed):
    # Even with MCP_HOST not set: a request the tunnel brought in never reaches the app.
    settings_changed.mcp_host = ""
    for header in ["cf-ray", "cf-connecting-ip"]:
        assert client.get("/api/boards", headers={"host": "inventory:8000", header: "x"}).status_code == 404


def test_public_host_lets_the_connector_paths_through(client, public_host):
    assert client.get("/.well-known/oauth-authorization-server", headers=on(public_host)).status_code == 200
    assert client.post("/mcp", headers=on(public_host), json={}).status_code == 401  # needs a token
    # And on the guard's own rule, for every path:
    from app.mcp.guard import allowed

    for path in [
        "/mcp",
        "/mcp/",
        "/oauth/authorize",
        "/oauth/token",
        "/oauth/register",
        "/.well-known/oauth-authorization-server",
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-protected-resource/v1.0/mcp",
    ]:
        assert allowed({"path": path, "headers": [(b"host", PUBLIC.encode())]}, PUBLIC), path
    for path in ["/mcpx", "/oauth/other", "/.well-known/security.txt", "/mcp/../api/boards", "/mcp\n"]:
        assert not allowed({"path": path, "headers": [(b"host", PUBLIC.encode())]}, PUBLIC), path


@pytest.mark.parametrize(
    "path",
    [
        "/.well-known/oauth-x/../../index.html",
        "/.well-known/oauth-x/..%2f..%2findex.html",
        "/.well-known/oauth-x/%2e%2e/%2E%2e/index.html",
        "/.well-known/oauth-x/..\\..\\index.html",
        "/.well-known/oauth-x/..",
        "/.well-known/oauth-x//index.html",
        "/mcp/../api/boards",
    ],
)
def test_public_host_refuses_climbing_paths(client, public_host, path):
    from app.mcp.guard import allowed

    assert not allowed({"path": path, "headers": [(b"host", PUBLIC.encode())]}, PUBLIC)
    # And the real thing, sent exactly as written (no cleaning up by the client).
    request = client.build_request("GET", "/", headers=on(public_host))
    request.url = request.url.copy_with(raw_path=path.encode())
    assert client.send(request).status_code == 404


@pytest.mark.parametrize("path", ["/", "/board/1", "/api/boards", "/api/health"])
def test_home_address_is_untouched(client, public_host, path):
    assert client.get(path, headers=on("localhost")).status_code == 200
    assert client.get(path, headers=on("192.168.1.50:8040")).status_code == 200


@pytest.mark.parametrize("path", ["/mcp", "/mcp/", "/oauth/authorize", "/oauth/token", "/.well-known/oauth-x"])
def test_home_address_has_no_connector(client, public_host, path):
    response = client.get(path, headers=on("localhost"))
    assert response.status_code == 404
    assert response.text == "Not found"


def test_without_mcp_host_everything_is_home(client, settings_changed):
    settings_changed.mcp_host = ""
    assert client.get("/api/boards", headers=on("192.168.1.50:8040")).status_code == 200
    assert client.get("/mcp", headers=on("192.168.1.50:8040")).status_code == 404
    # ...and a name that isn't a home one is refused: it is no longer the connector's, so it's a stranger.
    assert client.get("/api/boards", headers=on(PUBLIC)).status_code == 404


@pytest.mark.parametrize(
    "host", ["192.168.1.50:8040", "[fd00::5]:8040", "localhost:8000", "homeserver:8040", "nas.local", "srv.home.arpa"]
)
def test_home_names_reach_the_page(client, host):
    assert client.get("/api/boards", headers=on(host)).status_code == 200


def test_dns_rebinding_names_are_refused(client):
    # A page from elsewhere that pointed its own name at the server: its requests carry that name.
    for host in ["attacker.example", "evil.com:8040", ""]:
        response = client.get("/api/boards", headers=on(host))
        assert (response.status_code, response.text) == (404, "Not found"), host


def test_the_app_url_name_reaches_the_page(client, settings_changed):
    assert client.get("/api/boards", headers=on("inventory.graloop.com")).status_code == 404
    settings_changed.app_url = "https://Inventory.Graloop.com/"
    assert client.get("/api/boards", headers=on("inventory.graloop.com")).status_code == 200


def test_changes_from_another_site_are_refused(client, settings_changed):
    home = {"host": "192.168.1.50:8040"}
    made = client.post("/api/devices", headers={**home, "origin": "http://192.168.1.50:8040"}, json={"name": "A"})
    assert made.status_code == 201  # the page itself
    assert client.post("/api/devices", headers=home, json={"name": "B"}).status_code == 201  # no Origin: curl, scripts
    for origin in ["https://evil.example", "null", "http://192.168.1.51:8040"]:
        sent = client.post("/api/devices", headers={**home, "origin": origin}, json={"name": "C"})
        assert sent.status_code == 404, origin
    # Reading is left alone (a page elsewhere can't see the answer anyway), and the page behind the proxy works.
    assert client.get("/api/devices", headers={**home, "origin": "https://evil.example"}).status_code == 200
    settings_changed.app_url = "https://inventory.graloop.com"
    proxied = {"host": "192.168.1.50:8040", "origin": "https://inventory.graloop.com"}
    assert client.post("/api/devices", headers=proxied, json={"name": "D"}).status_code == 201
    assert [d["name"] for d in client.get("/api/devices").json()] == ["A", "B", "D"]


def test_settings_tidy_the_hostname():
    assert Settings(mcp_host=" https://Inventory-MCP.Example/mcp ").mcp_host == PUBLIC
    assert Settings(mcp_host="inventory-mcp.example:443").mcp_host == PUBLIC
    assert Settings(mcp_host="Inventory-MCP.Example.").mcp_host == PUBLIC  # a trailing dot, as on the request side
    assert Settings(mcp_host="https://inventory-mcp.example.:443/").mcp_host == PUBLIC


def test_settings_say_what_is_missing():
    assert Settings(mcp_enabled=False).mcp_problem() is None
    problem = Settings(mcp_enabled=True, mcp_host="", mcp_password_hash="").mcp_problem()
    assert "MCP_HOST and MCP_PASSWORD_HASH" in problem
    assert "isn't a hash" in Settings(mcp_enabled=True, mcp_host=PUBLIC, mcp_password_hash="hunter2").mcp_problem()
    assert Settings(mcp_enabled=True, mcp_host=PUBLIC, mcp_password_hash=hash_password("x")).mcp_problem() is None


# A hash made before the fields were separated by ":" (password "an old fake password").
OLD_HASH = "scrypt$16384$8$1$ZmFrZSBzYWx0IDEyMzQ1Ng==$b3KkKbyQaRKxcKu8atO0lZ+cnZHXy89S6ZkYyh3ZcKg="


def _as_compose_reads_it(value: str) -> str:
    """What Docker Compose makes of an unquoted value: $name is a variable, here an unset one."""
    return re.sub(r"\$[A-Za-z_][A-Za-z0-9_]*", "", value)


def test_a_new_hash_survives_docker_compose_unquoted():
    for _ in range(20):  # the salt is random
        stored = hash_password("correct horse battery")
        assert _as_compose_reads_it(stored) == stored
        assert not set(stored) & set("$#'\"\\ ")  # nothing a .env file or YAML gives a meaning to


def test_a_hash_from_before_with_dollars_still_works():
    assert verify_password("an old fake password", OLD_HASH)
    assert not verify_password("wrong", OLD_HASH)
    assert Settings(mcp_enabled=True, mcp_host=PUBLIC, mcp_password_hash=OLD_HASH).mcp_problem() is None


def test_a_damaged_hash_keeps_the_connector_off_and_says_so(settings_changed, caplog):
    from fastapi.testclient import TestClient

    from app.main import app

    new = hash_password("x")
    for damaged in (_as_compose_reads_it(OLD_HASH), new[:-10], new.rsplit(":", 1)[0], new + ":", "scrypt:"):
        assert "damaged" in Settings(mcp_enabled=True, mcp_host=PUBLIC, mcp_password_hash=damaged).mcp_problem()
    settings_changed.mcp_password_hash = _as_compose_reads_it(OLD_HASH)
    with TestClient(app) as again:
        assert again.get("/api/health").status_code == 200
    assert "MCP_PASSWORD_HASH is damaged" in caplog.text
    assert "connector is on" not in caplog.text


def test_a_wrong_setting_does_not_crash_the_app(settings_changed, caplog):
    from fastapi.testclient import TestClient

    from app.main import app

    settings_changed.mcp_host = ""
    settings_changed.mcp_password_hash = ""
    with TestClient(app) as again:
        assert again.get("/api/health").status_code == 200
    assert "MCP_HOST and MCP_PASSWORD_HASH is empty" in caplog.text


def test_password_hash_round_trip():
    stored = hash_password("correct horse battery")
    assert stored.startswith("scrypt:16384:8:1:")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("anything", "")
    assert not verify_password("anything", "not-a-hash")
