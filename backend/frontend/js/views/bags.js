// The Bags screen (/bags): every bag or box with what's in it, and a form for a new one.
// A new bag's label starts as the next free one (B1, B2...) and can be changed.

import { api, json } from "../core/api.js";
import { plural, t } from "../core/i18n.js";
import { go, screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus } from "../core/ui.js";
import { bagPath, field } from "../core/widgets.js";

function bagRow(bag, boards, supplies) {
  const facts = [
    plural(boards, t("{n} board"), t("{n} boards")),
    plural(supplies, t("{n} supply"), t("{n} supplies")),
    bag.notes,
  ];
  return el(
    "li",
    {},
    el(
      "a",
      { class: "row-link", href: bagPath(bag.label) },
      el(
        "span",
        { class: "row-text" },
        el("strong", {}, bag.label),
        el("span", { class: "status" }, facts.filter(Boolean).join(" · ")),
      ),
    ),
  );
}

function newBagForm(label, status) {
  const input = el("input", { type: "text", maxlength: "40" });
  input.value = label;
  const notes = el("input", { type: "text" });
  const form = el(
    "form",
    { class: "panel" },
    el("h3", {}, t("New bag")),
    field(t("Label"), input),
    field(t("Notes"), notes),
    el("button", { type: "submit" }, t("Create bag")),
  );
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideStatus(status);
    try {
      const bag = await api("/api/bags", json("POST", { label: input.value, notes: notes.value }));
      go(bagPath(bag.label));
    } catch (err) {
      showStatus(status, err.message, true);
    }
  });
  return form;
}

export async function render(container) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const head = el("div", { class: "screen-head" }, el("h2", {}, t("Bags")));
  draw(container, head, status);
  try {
    const [bags, boards, supplies, next] = await Promise.all([
      api("/api/bags"),
      api("/api/boards"),
      api("/api/supplies"),
      api("/api/bags/next-label"),
    ]);
    if (shown !== screenNumber()) return;
    const count = (items, bag) => items.filter((item) => item.bag_id === bag.id).length;
    draw(
      container,
      head,
      el("ul", { class: "rows" }, ...bags.map((bag) => bagRow(bag, count(boards, bag), count(supplies, bag)))),
      bags.length ? null : el("p", { class: "status" }, t("No bags yet. Make one below.")),
      newBagForm(next.label, status),
      status,
    );
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
  }
}
