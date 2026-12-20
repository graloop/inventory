// The Supplies screen (/supplies): everything that isn't a board's part, grouped by kind.
// One row per supply, a real link with its spec, how much and its bag.

import { api } from "../core/api.js";
import { plural, t } from "../core/i18n.js";
import { SUPPLY_KINDS, kindLabel } from "../core/kinds.js";
import { screenNumber } from "../core/router.js";
import { draw, el, showStatus } from "../core/ui.js";
import { howMuch, inBag, rowLink } from "../core/widgets.js";

function supplyRow(supply, bagLabel) {
  const badges = [supply.unread ? t("Unread") : "", supply.needs_review ? t("Needs review") : ""];
  return rowLink(
    `/supply/${supply.id}`,
    supply.photos[0],
    supply.spec || kindLabel(supply.kind),
    [supply.spec ? kindLabel(supply.kind) : "", howMuch(supply.qty, supply.amount), inBag(bagLabel)],
    badges.filter(Boolean),
  );
}

export async function render(container) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const head = el(
    "div",
    { class: "screen-head" },
    el("h2", {}, t("Supplies")),
    el("a", { class: "btn", href: "/add?supply=1" }, t("Add supply")),
  );
  draw(container, head, status);
  try {
    const [supplies, bags] = await Promise.all([api("/api/supplies"), api("/api/bags")]);
    if (shown !== screenNumber()) return;
    const labels = new Map(bags.map((bag) => [bag.id, bag.label]));
    // The kinds in the order the pickers show them; a kind this page doesn't know goes last.
    const kinds = [...new Set([...SUPPLY_KINDS, ...supplies.map((s) => s.kind)])];
    const groups = kinds
      .map((kind) => [kind, supplies.filter((s) => s.kind === kind)])
      .filter(([, list]) => list.length);
    draw(
      container,
      head,
      status,
      el("p", { class: "status" }, plural(supplies.length, t("{n} supply"), t("{n} supplies"))),
      ...groups.map(([kind, list]) =>
        el(
          "section",
          { class: "group" },
          el("h3", {}, kindLabel(kind)),
          el("ul", { class: "rows" }, ...list.map((supply) => supplyRow(supply, labels.get(supply.bag_id)))),
        ),
      ),
      supplies.length ? null : el("p", { class: "status" }, t("No supplies yet. Add one.")),
    );
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
  }
}
