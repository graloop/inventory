// Stub: just a heading so the router works. Task 7 draws the real screen.

import { t } from "../core/i18n.js";
import { el } from "../core/ui.js";

export function render(container) {
  container.replaceChildren(el("h2", {}, t("Supplies")));
}
