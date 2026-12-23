// Small page helpers every view uses: which tab is current, status lines, and
// building elements. Text always goes in as text, never as HTML, so what a
// photo's marking says can't turn into code on the page.

import { closeMenus } from "./menus.js";

const TABS = ["transition", "boards", "supplies", "bags", "search"];

// Marks the matching tab as the current one (Settings has none), and shows the
// version line only in Settings.
export function showView(name, tab) {
  // Refreshing the same screen keeps a menu open.
  if (document.body.dataset.view !== name) closeMenus();
  document.body.dataset.view = name;
  for (const id of TABS) {
    const link = document.getElementById(`tab-${id}`);
    if (id === tab) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.getElementById("app-version").classList.toggle("hidden", name !== "settings");
}

export function showStatus(element, text, isError = false) {
  element.textContent = text;
  element.classList.remove("hidden", "ok");
  element.classList.toggle("error", isError);
  element.classList.toggle("status", !isError);
}

export function hideStatus(element) {
  element.classList.add("hidden");
}

// el("a", { class: "x", href: "/" }, "text", otherElement)
export function el(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value !== null && value !== undefined) element.setAttribute(name, value);
  }
  element.append(...children.filter((child) => child !== null && child !== undefined));
  return element;
}

// Shows these in the container; a child that is null (an optional part) is left out.
export function draw(container, ...children) {
  container.replaceChildren(...children.filter((child) => child !== null && child !== undefined));
}

// Two clicks instead of the browser's "are you sure" pop-up, which would block the Claude
// extension. The first click turns the button red and asks again; after 4
// seconds without a second click it goes back to normal.
export function twoClickButton(button, { label, confirmLabel, onConfirm }) {
  // A button named by an aria-label ("Delete photo 2") is read by that name, never by its text: a screen
  // reader or the Claude extension would miss the question, so the name changes with the text.
  const name = button.getAttribute("aria-label");
  const show = (text, spoken) => {
    button.textContent = text;
    if (name) button.setAttribute("aria-label", spoken);
  };
  const reset = () => {
    clearTimeout(button.confirmTimer);
    button.classList.remove("confirming");
    show(label, name);
  };
  reset();
  button.onclick = () => {
    if (!button.classList.contains("confirming")) {
      button.classList.add("confirming");
      show(confirmLabel, `${confirmLabel} (${name})`);
      button.confirmTimer = setTimeout(reset, 4000);
      return;
    }
    reset();
    onConfirm();
  };
}
