// The Settings screen (the gear): the language, and the devices boards were
// salvaged from (rename, delete). Deleting a device keeps its boards: they go
// to "No device". The version line is at the bottom (index.html, shown here only).

import { api, json } from "../core/api.js";
import { getLang, isSingular, setLang, t } from "../core/i18n.js";
import { screenNumber } from "../core/router.js";
import { el, hideStatus, showStatus, twoClickButton } from "../core/ui.js";

function boardsText(n) {
  return isSingular(n) ? t("{n} board", { n }) : t("{n} boards", { n });
}

function languageSection() {
  const buttons = [
    ["en", "English"],
    ["fr", "Français"],
  ].map(([code, name]) => {
    const button = el(
      "button",
      { type: "button", class: "btn-ghost", "aria-pressed": String(code === getLang()) },
      name,
    );
    button.addEventListener("click", () => code !== getLang() && setLang(code));
    return button;
  });
  return el(
    "section",
    { class: "panel" },
    el("h3", {}, t("Language")),
    el("div", { class: "lang-switch" }, ...buttons),
  );
}

function deviceRow(device, status, reload) {
  const name = el("input", {
    type: "text",
    maxlength: "100",
    value: device.name,
    "aria-label": t("Name of {name}", { name: device.name }),
  });
  name.addEventListener("change", async () => {
    hideStatus(status);
    try {
      if (!name.value.trim()) throw new Error(t("A device needs a name."));
      await api(`/api/devices/${device.id}`, json("PATCH", { name: name.value }));
      reload();
    } catch (err) {
      name.value = device.name;
      showStatus(status, err.message, true);
    }
  });
  const remove = el("button", { type: "button", class: "btn-ghost device-remove" });
  const n = device.board_count;
  twoClickButton(remove, {
    label: t("Delete"),
    confirmLabel: n
      ? t("Click again: its {boards} move to No device", { boards: boardsText(n) })
      : t("Click again to delete"),
    onConfirm: async () => {
      hideStatus(status);
      try {
        await api(`/api/devices/${device.id}`, { method: "DELETE" });
        reload();
      } catch (err) {
        showStatus(status, err.message, true);
      }
    },
  });
  remove.setAttribute("aria-label", t("Delete the device {name}", { name: device.name }));
  return el("li", { class: "device-row" }, name, remove, el("span", { class: "status device-count" }, boardsText(n)));
}

// Fills the devices list. It catches its own errors (shown in the status line under the
// list), so it never rejects: a failed first load or a failed reload after a save is
// told to the user, and the language switch above stays usable.
async function loadDevices(list, status, shown) {
  try {
    const devices = await api("/api/devices");
    if (shown !== screenNumber()) return;
    hideStatus(status);
    const reload = () => loadDevices(list, status, shown);
    list.replaceChildren(
      ...(devices.length
        ? devices.map((device) => deviceRow(device, status, reload))
        : [el("li", { class: "status" }, t("No devices yet. Add one when you add a board."))]),
    );
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
  }
}

// The screen is drawn first, from what needs no server; the devices fill in after.
export async function render(container) {
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const list = el("ul", { class: "device-list" });
  container.replaceChildren(
    el("h2", {}, t("Settings")),
    languageSection(),
    el("section", { class: "panel" }, el("h3", {}, t("Devices")), list, status),
  );
  await loadDevices(list, status, screenNumber());
}
