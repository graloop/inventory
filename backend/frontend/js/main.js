// The page's entry point (loaded by index.html). Each screen's code is in
// views/ and exports render(container, params); what they share is in core/.
// This file only decides which screen an address opens:
//   /                    the boards (/?unread=1: Transition, what waits for Claude in Chrome)
//   /?q=m3+insert        the search
//   /board/5             one board
//   /add                 add a board (/add?supply=1: add a supply)
//   /supplies            the supplies, /supply/5 one supply
//   /bags                the bags, /bag/B7 one bag
//   /settings            language and devices

import "./core/theme.js";
import { translatePage } from "./core/i18n.js";
import { setRouteHandler, start } from "./core/router.js";
import { hideStatus, showStatus, showView } from "./core/ui.js";
import * as add from "./views/add.js";
import * as bag from "./views/bag.js";
import * as bags from "./views/bags.js";
import * as board from "./views/board.js";
import * as boards from "./views/boards.js";
import * as search from "./views/search.js";
import * as settings from "./views/settings.js";
import * as supplies from "./views/supplies.js";
import * as supply from "./views/supply.js";

translatePage();

const appError = document.getElementById("app-error");
const container = document.getElementById("view");

// An address -> its screen, the tab it belongs under, and what it passes to render().
function match(path, query) {
  let found;
  if (path === "/")
    return query.has("q")
      ? ["search", search, "search", { q: query.get("q") }]
      : query.has("unread")
        ? ["boards", boards, "transition", { unread: true }]
        : ["boards", boards, "boards", { unread: false }];
  if ((found = path.match(/^\/board\/(\d+)$/))) return ["board", board, "boards", { id: found[1] }];
  if (path === "/add") return ["add", add, "boards", { supply: query.has("supply") }];
  if (path === "/supplies") return ["supplies", supplies, "supplies", {}];
  if ((found = path.match(/^\/supply\/(\d+)$/))) return ["supply", supply, "supplies", { id: found[1] }];
  if (path === "/bags") return ["bags", bags, "bags", {}];
  if ((found = path.match(/^\/bag\/(.+)$/))) return ["bag", bag, "bags", { label: decodeURIComponent(found[1]) }];
  if (path === "/settings") return ["settings", settings, null, {}];
  return ["boards", boards, "boards", {}];
}

async function handleRoute() {
  // Each screen starts without the last one's message.
  hideStatus(appError);
  try {
    // Inside the try: a bad address (like /bag/%E0%A4%A) makes match() throw, and that is shown too.
    const [name, view, tab, params] = match(location.pathname, new URLSearchParams(location.search));
    showView(name, tab);
    await view.render(container, params);
  } catch (err) {
    showStatus(appError, err.message, true);
  }
}

setRouteHandler(handleRoute);
start();
