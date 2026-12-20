// The Search screen (/?q=m3+insert): parts and supplies together, available first.
// Each hit is a real link whose text holds what it is, how many are available and where it is.

import { api } from "../core/api.js";
import { t } from "../core/i18n.js";
import { kindLabel } from "../core/kinds.js";
import { go, screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus } from "../core/ui.js";
import { availableText, checkField, field, inBag } from "../core/widgets.js";

function hitRow(hit) {
  const where = hit.board_name
    ? t("On board {board}", { board: hit.device_name ? `${hit.board_name} (${hit.device_name})` : hit.board_name })
    : "";
  const facts = [
    hit.detail.split(" · ").map(kindLabel).join(" · "), // the kind comes as its English key
    hit.available ? t("Available: {n}", { n: availableText(hit.available) }) : "",
    inBag(hit.bag_label),
    where,
  ];
  return el(
    "li",
    {},
    el(
      "a",
      { class: "row-link", href: hit.link_path },
      el(
        "span",
        { class: "row-text" },
        el("strong", {}, hit.title),
        el(
          "span",
          { class: "status" },
          `${hit.type === "part" ? t("Part") : t("Supply")} · ${facts.filter(Boolean).join(" · ")}`,
        ),
      ),
    ),
  );
}

export async function render(container, { q }) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const results = el("div", { "aria-live": "polite" });
  const box = el("input", { type: "search", maxlength: "200" });
  const used = el("input", { type: "checkbox" });
  box.value = q;
  const form = el(
    "form",
    { class: "panel" },
    field(t("Search parts and supplies"), box),
    checkField(t("Include used up"), used),
    el("button", { type: "submit" }, t("Search")),
  );
  draw(container, el("h2", {}, t("Search")), form, status, results);

  async function search() {
    hideStatus(status);
    results.replaceChildren();
    if (!box.value.trim()) return;
    try {
      const params = new URLSearchParams({ q: box.value, include_used: used.checked });
      const hits = await api(`/api/search?${params}`);
      if (shown !== screenNumber()) return;
      results.replaceChildren(
        hits.length
          ? el("ul", { class: "rows" }, ...hits.map(hitRow))
          : el("p", { class: "status" }, t("Nothing found.")),
      );
    } catch (err) {
      if (shown === screenNumber()) showStatus(status, err.message, true);
    }
  }
  // The address holds the words, so a search can be bookmarked and shared.
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (box.value.trim() === q.trim()) search();
    else go(`/?q=${encodeURIComponent(box.value)}`);
  });
  used.addEventListener("change", search);
  if (!q) box.focus();
  await search();
}
