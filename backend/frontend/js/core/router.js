// The page's address: /, /board/5, /bag/B7, /settings... changes without
// reloading the page. main.js says what each address shows.
// Links inside the page are real links (they can be opened in a new tab, and
// the Claude extension can read where they go); a plain click on one is caught
// here and handled without a reload.

import { forgetAnswers } from "./api.js";

let handler = () => {};
let shown = 0; // goes up by one each time a screen is shown

// Each screen takes this number when it starts and checks it again after
// waiting for the server: if another screen was asked for meanwhile (two quick
// clicks), the slower answer is dropped instead of drawn over it.
export function screenNumber() {
  return shown;
}

export function setRouteHandler(fn) {
  handler = fn;
  window.addEventListener("popstate", () => {
    forgetAnswers();
    shown++;
    handler();
  });
}

export function go(path) {
  if (location.pathname + location.search !== path) history.pushState({}, "", path);
  window.scrollTo(0, 0);
  forgetAnswers();
  shown++;
  handler();
}

// Shows the current address again, after something changed.
export function route() {
  shown++;
  handler();
}

// The first screen, when the page loads.
export function start() {
  forgetAnswers();
  shown++;
  handler();
}

document.addEventListener("click", (e) => {
  const link = e.target.closest("a[href^='/']");
  if (!link || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  // A photo's address opens the image itself, it isn't a screen.
  if (link.target === "_blank" || link.getAttribute("href").startsWith("/api/")) return;
  e.preventDefault();
  go(link.getAttribute("href"));
});
