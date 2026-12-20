// One supply (/supply/5): kind, spec, how much (a count or few / some / lots, never both),
// bag, notes and photos. An unread supply has photos and no spec yet: Claude fills it in here
// and presses Save and next, which saves the boxes and opens the next unread supply.

import { api, json } from "../core/api.js";
import { t } from "../core/i18n.js";
import { AMOUNTS, SUPPLY_KINDS, kindLabel } from "../core/kinds.js";
import { go, screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus, twoClickButton } from "../core/ui.js";
import { bagPicker, checkField, field, photoSection, readingBox, select } from "../core/widgets.js";

export async function render(container, { id }) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const heading = el("h2", {}, t("Supply"));
  draw(container, heading, status);

  let supply, bags;
  try {
    [supply, bags] = await Promise.all([api(`/api/supplies/${id}`), api("/api/bags")]);
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
    return;
  }
  if (shown !== screenNumber()) return;
  const title = (s) => s.spec || kindLabel(s.kind);
  heading.textContent = title(supply);

  const kind = select(
    SUPPLY_KINDS.map((key) => [key, kindLabel(key)]),
    supply.kind,
  );
  const spec = el("input", { type: "text", maxlength: "200" });
  const count = el("input", { type: "number", min: "0", inputmode: "numeric" });
  const amount = select([["", t("No amount")], ...AMOUNTS.map((key) => [key, kindLabel(key)])], supply.amount ?? "");
  const notes = el("textarea", { rows: "3" });
  const review = el("input", { type: "checkbox" });
  const bag = bagPicker(bags, supply.bag_id);
  spec.value = supply.spec ?? "";
  count.value = supply.qty ?? "";
  notes.value = supply.notes ?? "";
  review.checked = supply.needs_review;
  // A supply has a count or an amount, never both: filling one empties the other.
  count.addEventListener("input", () => count.value && (amount.value = ""));
  amount.addEventListener("change", () => amount.value && (count.value = ""));

  const form = el(
    "form",
    { class: "panel" },
    field(t("Kind"), kind),
    field(t("Spec"), spec),
    field(t("Count"), count),
    field(t("Amount"), amount),
    bag.element,
    field(t("Notes"), notes),
    checkField(t("Needs review"), review),
    el("button", { type: "submit" }, t("Save supply")),
  );
  // Reads the boxes as they are now (not from change events), so it also works on values set by script.
  async function save() {
    const body = {
      kind: kind.value,
      spec: spec.value,
      qty: count.value === "" ? null : Number(count.value),
      amount: amount.value || null,
      bag_id: await bag.value(),
      notes: notes.value,
      needs_review: review.checked,
    };
    return api(`/api/supplies/${id}`, json("PATCH", body)).then((saved) => {
      heading.textContent = title(saved);
      showStatus(status, t("Saved"));
      return saved;
    });
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideStatus(status);
    try {
      await save();
    } catch (err) {
      showStatus(status, err.message, true);
    }
  });

  // An unread supply has no spec; once it has one it is read. Next: the next unread supply, then the
  // next unread board, then the unread list.
  const saveNext = el("button", { type: "button" }, t("Save and next"));
  saveNext.addEventListener("click", async () => {
    saveNext.disabled = true; // a second tap would save and move on twice
    hideStatus(status);
    try {
      if (!spec.value.trim()) throw new Error(t("Fill in: {field}", { field: t("Spec") }));
      await save();
      const supplies = (await api("/api/supplies?unread=1")).filter((other) => other.id !== supply.id);
      const boards = supplies.length ? [] : await api("/api/boards?unread=1");
      if (shown === screenNumber())
        go(supplies.length ? `/supply/${supplies[0].id}` : boards.length ? `/board/${boards[0].id}` : "/?unread=1");
    } catch (err) {
      showStatus(status, err.message, true);
    } finally {
      saveNext.disabled = false;
    }
  });

  const photos = photoSection({ path: `/api/supplies/${id}`, photos: supply.photos, status });

  const remove = el("button", { type: "button", class: "btn-ghost" });
  twoClickButton(remove, {
    label: t("Delete supply"),
    confirmLabel: t("Click again: the supply and its photos are deleted"),
    onConfirm: async () => {
      hideStatus(status);
      try {
        await api(`/api/supplies/${id}`, { method: "DELETE" });
        go("/supplies");
      } catch (err) {
        showStatus(status, err.message, true);
      }
    },
  });

  draw(
    container,
    el("div", { class: "screen-head" }, heading, el("a", { class: "btn-ghost btn", href: "/supplies" }, t("Supplies"))),
    status,
    supply.unread
      ? readingBox(
          t(
            "Look at the photo. Fill in the type, the size or spec, and a count or an amount. Tick “Needs review” when unsure; never guess. Then press Save and next.",
          ),
        )
      : null,
    form,
    photos,
    el("div", { class: "actions" }, supply.unread ? saveNext : null, remove),
  );
}
