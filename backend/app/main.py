# The FastAPI app: creates the tables at startup, plugs in the API routes and
# serves the front end. Every page address (/board/5, /bag/B7...) answers with
# the same index.html; js/main.js then shows the right screen. The photos are
# not served from here: only the API's image route gives them out.
# With MCP_ENABLED, also Claude's connector: /mcp and its OAuth login (app/mcp/),
# reachable only through the public hostname (the guard, app/mcp/guard.py).

import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from .config import get_settings
from .database import Base, add_missing_columns, engine
from .mcp import auth as mcp_auth
from .mcp import oauth as mcp_oauth
from .mcp.guard import PublicHostGuard
from .mcp.server import McpApp
from .routers import bags, boards, devices, parts, photos, search, supplies
from .version import VERSION

logging.basicConfig(level=logging.INFO)  # What the app says goes to `docker logs`.
log = logging.getLogger("inventory")
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # create_all only creates what's missing, so existing data is left alone.
    Base.metadata.create_all(bind=engine)
    add_missing_columns()
    # The connector: a wrong setting is said clearly in the logs, and only turns it off.
    if problem := settings.mcp_problem():
        log.error(problem)
    if mcp_auth.is_configured():
        log.info("Claude's connector is on at %s/mcp", mcp_auth.public_base())
        async with mcp_app.running():
            yield
    else:
        yield


mcp_app = McpApp()  # Claude's connector; only reachable when mounted further down


app = FastAPI(
    title="Inventory",
    lifespan=lifespan,
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)

# First of all, before any route: the public hostname reaches only the connector.
app.add_middleware(PublicHostGuard)

app.include_router(devices.router)
app.include_router(bags.router)
app.include_router(boards.router)
app.include_router(photos.router)
app.include_router(parts.router)
app.include_router(supplies.router)
app.include_router(search.router)

# Claude's connector, only with MCP_ENABLED and its settings right. Two plain
# routes rather than a mount, so /mcp answers without a redirect to /mcp/.
if mcp_auth.is_configured():
    app.include_router(mcp_oauth.router)
    _mcp_endpoint = mcp_auth.BearerAuth(mcp_app)
    app.router.routes.append(Route("/mcp", endpoint=_mcp_endpoint))
    app.router.routes.append(Route("/mcp/", endpoint=_mcp_endpoint))


@app.get("/api/health")
def health():
    return {"status": "ok"}


class RevalidatingStaticFiles(StaticFiles):
    """Make browsers re-check the front end on every load (a cheap 304 when
    unchanged), so an updated script is never hidden by the cache."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


_FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
# src="/js/main.js", href="/css/base.css": the page's own scripts and stylesheets.
_LOCAL_ASSET = re.compile(r'(src|href)="/([\w/.-]+\.(?:js|css))"')


@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
@app.get("/board/{board_id}", include_in_schema=False)
@app.get("/add", include_in_schema=False)
@app.get("/supplies", include_in_schema=False)
@app.get("/supply/{supply_id}", include_in_schema=False)
@app.get("/bags", include_in_schema=False)
@app.get("/bag/{label:path}", include_in_schema=False)  # a label can hold "/" ("Shelf 2/left")
@app.get("/settings", include_in_schema=False)
def index():
    """index.html with ?v=<mtime> on the files it links: any change gives a new
    URL, so no browser can keep running a stale copy."""
    with open(os.path.join(_FRONTEND_DIR, "index.html"), encoding="utf-8") as f:
        html = f.read()

    def versioned(match: re.Match) -> str:
        path = match.group(2)
        version = int(os.path.getmtime(os.path.join(_FRONTEND_DIR, path)))
        return f'{match.group(1)}="/{path}?v={version}"'

    html = _LOCAL_ASSET.sub(versioned, html).replace("__APP_VERSION__", VERSION)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


app.mount("/", RevalidatingStaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")
