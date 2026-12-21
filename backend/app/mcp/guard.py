# The public-host guard: the one thing that makes the connector's public hostname
# safe. It runs before everything else (main.py) and decides from the address
# alone, before any route or file is looked at:
# - on the public hostname (MCP_HOST), only the connector's paths get through;
#   the page, /api/* and everything else is a bare 404;
# - on the home address, the connector's paths are a 404, so there's one way in.
# - on the home address, only home names: a web page from elsewhere can't use DNS
#   rebinding (its own name pointed at the server) to read the page, and can't send
#   changes from another site (a POST whose Origin isn't the page's own).
# It holds even if the Cloudflare tunnel is set up wrong, and even with the
# connector turned off.

import ipaddress
import re
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send

from ..config import get_settings

# The only paths the public hostname may reach.
# The well-known tail is plain names only ("/mcp"), so no ".." can ride along: the static
# files mount cleans a path up, and "oauth-x/../../index.html" would have served the page.
PUBLIC_PATHS = re.compile(r"^/(mcp/?|oauth/(authorize|token|register)|\.well-known/oauth-[\w-]+(/[\w-]+(\.[\w-]+)*)*)$")

# Anything that could climb out of a folder, however it is spelled; refused on the public host.
_CLIMBING = re.compile(r"\\|%(2e|2f|5c)|(^|/)\.\.(/|$)", re.IGNORECASE)

# What the home address never answers: the connector lives on the public hostname only.
CONNECTOR_PATHS = re.compile(r"^/(mcp(/.*)?|oauth(/.*)?|\.well-known(/.*)?)$")

# Headers Cloudflare's tunnel adds to every request it brings in. Requests from
# the home network don't have them, so seeing one means "came from the internet",
# even if the tunnel was told to rewrite the Host header to the home one.
_FROM_CLOUDFLARE = (b"cf-ray", b"cf-connecting-ip")


def _hostname(value: bytes) -> str:
    """ "Inventory-MCP.graloop.com.:443" -> "inventory-mcp.graloop.com"."""
    host = value.decode("latin-1").strip().lower()
    if host.startswith("["):  # an IPv6 address: [::1]:8000
        return host.split("]")[0] + "]"
    return host.split(":")[0].rstrip(".")  # "example.com." is the same name with its root dot


# Names that only mean something inside a home network (beside IP numbers and one-word names
# like "homeserver" or "localhost"). The page's own APP_URL name is allowed too.
_HOME_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain")
_SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


def _is_home_name(host: str, app_host: str) -> bool:
    if not host:
        return False
    if host == app_host or "." not in host or host.endswith(_HOME_SUFFIXES):
        return True
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def _home_allowed(scope: Scope, app_host: str) -> bool:
    headers = dict(scope.get("headers") or [])
    host = _hostname(headers.get(b"host", b""))
    if not _is_home_name(host, app_host):
        return False  # DNS rebinding: a page from elsewhere, using its own name
    origin = headers.get(b"origin")
    if origin is not None and scope.get("method", "GET") not in _SAFE_METHODS:
        # A change sent by the browser from another site (it always says which one).
        sender = _hostname((urlsplit(origin.decode("latin-1")).hostname or "").encode())
        return bool(sender) and sender in (host, app_host)
    return True


def is_public(scope: Scope, mcp_host: str) -> bool:
    """Whether this request came in through the public hostname."""
    headers = dict(scope.get("headers") or [])
    if any(name in headers for name in _FROM_CLOUDFLARE):
        return True
    if not mcp_host:
        return False
    hosts = [headers.get(b"host", b""), headers.get(b"x-forwarded-host", b"")]
    return any(_hostname(h.split(b",")[0]) == mcp_host for h in hosts if h)


def allowed(scope: Scope, mcp_host: str, app_url: str = "") -> bool:
    path = scope.get("path", "")
    if is_public(scope, mcp_host):
        return bool(PUBLIC_PATHS.fullmatch(path)) and not _CLIMBING.search(path)
    app_host = _hostname((urlsplit(app_url).hostname or "").encode())
    return not CONNECTOR_PATHS.match(path) and _home_allowed(scope, app_host)


class PublicHostGuard:
    """ASGI middleware: answers a bare 404 to anything `allowed` refuses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        settings = get_settings()
        if scope["type"] in ("http", "websocket") and not allowed(scope, settings.mcp_host, settings.app_url):
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
                return
            # Nothing that says what's here or why: the same answer as an unknown address.
            await send(
                {
                    "type": "http.response.start",
                    "status": 404,
                    "headers": [(b"content-type", b"text/plain"), (b"content-length", b"9")],
                }
            )
            await send({"type": "http.response.body", "body": b"Not found"})
            return
        await self.app(scope, receive, send)
