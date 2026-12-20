// One supply (/supply/5): kind, spec, how much (a count or few / some / lots, never both),
// bag, notes and photos. An unread supply has photos and no spec yet: Claude fills it in here.

import { api, json } from "../core/api.js";
import { t } from "../core/i18n.js";
import { AMOUNTS, SUPPLY_KINDS, kindLabel } from "../core/kinds.js";
import { go, screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus, twoClickButton } from "../core/ui.js";
import { bagPicker, checkField, field, photoSection, select } from "../core/widgets.js";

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
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideStatus(status);
    try {
      const saved = await api(
        `/api/supplies/${id}`,
        json("PATCH", {
          kind: kind.value,
          spec: spec.value,
          qty: count.value === "" ? null : Number(count.value),
          amount: amount.value || null,
          bag_id: await bag.value(),
          notes: notes.value,
          needs_review: review.checked,
        }),
      );
      heading.textContent = title(saved);
      showStatus(status, t("Saved"));
    } catch (err) {
      showStatus(status, err.message, true);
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
    form,
    photos,
    el("div", { class: "actions" }, remove),
  );
}
