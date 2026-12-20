// One bag (/bag/B7): its label and notes, and what's in it (boards and supplies, as links).
// Deleting a bag keeps what was in it: those boards and supplies just have no bag any more.

import { api, json } from "../core/api.js";
import { plural, t } from "../core/i18n.js";
import { go, screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus, twoClickButton } from "../core/ui.js";
import { bagPath, field, howMuch, photoSection, rowLink } from "../core/widgets.js";
import { kindLabel } from "../core/kinds.js";

export async function render(container, { label }) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const heading = el("h2", {}, t("Bag {label}", { label }));
  draw(container, heading, status);

  let bag;
  try {
    // The address holds the label; the server finds a bag by its number.
    const all = await api("/api/bags");
    const found = all.find((b) => b.label === label) ?? all.find((b) => b.label.toLowerCase() === label.toLowerCase());
    if (!found) throw new Error(t("Bag not found."));
    bag = await api(`/api/bags/${found.id}`);
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
    return;
  }
  if (shown !== screenNumber()) return;
  heading.textContent = t("Bag {label}", { label: bag.label });

  const name = el("input", { type: "text", maxlength: "40" });
  const notes = el("textarea", { rows: "2" });
  name.value = bag.label;
  notes.value = bag.notes ?? "";
  const form = el(
    "form",
    { class: "panel" },
    field(t("Label"), name),
    field(t("Notes"), notes),
    el("button", { type: "submit" }, t("Save bag")),
  );
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideStatus(status);
    try {
      const saved = await api(`/api/bags/${bag.id}`, json("PATCH", { label: name.value, notes: notes.value }));
      // The label is in the address, so a new label is a new address.
      if (saved.label !== bag.label) go(bagPath(saved.label));
      else showStatus(status, t("Saved"));
    } catch (err) {
      showStatus(status, err.message, true);
    }
  });

  const remove = el("button", { type: "button", class: "btn-ghost" });
  twoClickButton(remove, {
    label: t("Delete bag"),
    confirmLabel:
      bag.boards.length || bag.supplies.length
        ? t("Click again: {boards} and {supplies} stay, with no bag", {
            boards: plural(bag.boards.length, t("{n} board"), t("{n} boards")),
            supplies: plural(bag.supplies.length, t("{n} supply"), t("{n} supplies")),
          })
        : t("Click again to delete"),
    onConfirm: async () => {
      hideStatus(status);
      try {
        await api(`/api/bags/${bag.id}`, { method: "DELETE" });
        go("/bags");
      } catch (err) {
        showStatus(status, err.message, true);
      }
    },
  });

  const boardRows = bag.boards.map((b) => rowLink(`/board/${b.id}`, false, b.name, [], b.unread ? [t("Unread")] : []));
  const supplyRows = bag.supplies.map((s) =>
    rowLink(
      `/supply/${s.id}`,
      false,
      s.spec || kindLabel(s.kind),
      [s.spec ? kindLabel(s.kind) : "", howMuch(s.qty, s.amount)],
      [s.unread ? t("Unread") : "", s.needs_review ? t("Needs review") : ""].filter(Boolean),
    ),
  );
  const photos = photoSection({ path: `/api/bags/${bag.id}`, photos: bag.photos, status });
  draw(
    container,
    el("div", { class: "screen-head" }, heading, el("a", { class: "btn-ghost btn", href: "/bags" }, t("Bags"))),
    status,
    el("section", { class: "group" }, el("h3", {}, t("Boards")), el("ul", { class: "rows" }, ...boardRows)),
    boardRows.length ? null : el("p", { class: "status" }, t("No boards in this bag.")),
    el("section", { class: "group" }, el("h3", {}, t("Supplies")), el("ul", { class: "rows" }, ...supplyRows)),
    supplyRows.length ? null : el("p", { class: "status" }, t("No supplies in this bag.")),
    form,
    photos,
    el("div", { class: "actions" }, remove),
  );
}
