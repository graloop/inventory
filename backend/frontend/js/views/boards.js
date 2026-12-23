// The Boards screen (/): what waits to be read, then each device with its boards
// ("No device" last). /?unread=1 is the Transition tab: photos saved with nothing else
// filled in, and every board (and supply) waiting to be read. The Claude extension starts there.

import { api } from "../core/api.js";
import { plural, t } from "../core/i18n.js";
import { screenNumber } from "../core/router.js";
import { kindLabel } from "../core/kinds.js";
import { draw, el, hideStatus, showStatus } from "../core/ui.js";
import { filesForm, inBag, photoChooser, resultList, rowLink, uploadFailed } from "../core/widgets.js";

// Transition: take the photos of one board and save, nothing to fill in. The board is named
// "#12", with no device, until Claude in Chrome reads it. `saved` redraws the list.
function quickAdd(saved) {
  const photos = photoChooser();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const done = el("div", { "aria-live": "polite" });
  const save = el("button", { type: "submit" }, t("Save photos"));
  const form = el(
    "form",
    { class: "panel" },
    el("p", {}, t("Photos only: Claude in Chrome names it, files it under a device and adds its parts.")),
    photos.element,
    save,
    status,
    done,
  );
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideStatus(status);
    done.replaceChildren();
    if (!photos.files.length) return showStatus(status, t("Choose a photo first."), true);
    save.disabled = true; // a second tap while the first is on its way would save a second board
    try {
      const answer = await api("/api/boards", { method: "POST", body: filesForm(photos.files) });
      photos.clear();
      draw(
        done,
        el("p", { class: "status ok" }, t("Saved: {name}", { name: answer.board.name })),
        resultList(answer.files),
      );
      await saved();
    } catch (err) {
      uploadFailed(err, status, done);
    } finally {
      save.disabled = false;
    }
  });
  return form;
}

function drawBoards(container, { boards, devices, bags, unreadSupplies, onlyUnread, adder }) {
  const names = new Map(devices.map((device) => [device.id, device.name]));
  const labels = new Map(bags.map((bag) => [bag.id, bag.label]));
  const unreadBoards = boards.filter((board) => board.unread).length;
  const shown = onlyUnread ? boards.filter((board) => board.unread) : boards;

  // Boards come in device-name order from the server, so each device's boards are together.
  const groups = new Map();
  for (const board of shown) {
    if (!groups.has(board.device_id)) groups.set(board.device_id, []);
    groups.get(board.device_id).push(board);
  }
  // In Transition, the order they were added ("#9" before "#10"), so the newest photos are last.
  if (onlyUnread) for (const list of groups.values()) list.sort((a, b) => a.id - b.id);

  const waiting = unreadBoards || unreadSupplies.length;
  const banner = waiting
    ? el(
        "a",
        { class: "banner", href: "/?unread=1" },
        t("{boards} and {supplies} wait to be read", {
          boards: plural(unreadBoards, t("{n} board"), t("{n} boards")),
          supplies: plural(unreadSupplies.length, t("{n} supply"), t("{n} supplies")),
        }),
      )
    : el("p", { class: "status" }, onlyUnread ? t("Nothing left to read") : t("Nothing waits to be read."));

  draw(
    container,
    el(
      "div",
      { class: "screen-head" },
      el("h2", {}, onlyUnread ? t("Transition") : t("Boards")),
      el("a", { class: "btn", href: "/add" }, t("Add board")),
    ),
    adder,
    banner,
    onlyUnread ? el("a", { href: "/" }, t("Show all boards")) : null,
    ...[...groups].map(([deviceId, list]) =>
      el(
        "section",
        { class: "group" },
        el("h3", {}, deviceId === null ? t("No device") : names.get(deviceId)),
        el(
          "ul",
          { class: "rows" },
          ...list.map((board) =>
            rowLink(
              `/board/${board.id}`,
              board.photos[0],
              board.name,
              [plural(board.part_count, t("{n} part"), t("{n} parts")), inBag(labels.get(board.bag_id))],
              board.unread ? [t("Unread")] : [],
            ),
          ),
        ),
      ),
    ),
    onlyUnread && unreadSupplies.length
      ? el(
          "section",
          { class: "group" },
          el("h3", {}, t("Supplies waiting to be read")),
          el(
            "ul",
            { class: "rows" },
            ...unreadSupplies.map((supply) =>
              rowLink(
                `/supply/${supply.id}`,
                supply.photos[0],
                kindLabel(supply.kind),
                [inBag(labels.get(supply.bag_id))],
                [t("Unread")],
              ),
            ),
          ),
        )
      : null,
    !onlyUnread && !shown.length ? el("p", { class: "status" }, t("No boards yet. Add one.")) : null,
  );
}

export async function render(container, { unread }) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  draw(container, el("h2", {}, unread ? t("Transition") : t("Boards")), status);
  // Kept across redraws, so what the last save said stays under it.
  const adder = unread ? quickAdd(() => load()) : null;
  async function load() {
    const [boards, devices, bags, unreadSupplies] = await Promise.all([
      api("/api/boards"),
      api("/api/devices"),
      api("/api/bags"),
      api("/api/supplies?unread=1"),
    ]);
    if (shown !== screenNumber()) return;
    drawBoards(container, { boards, devices, bags, unreadSupplies, onlyUnread: unread, adder });
  }
  try {
    await load();
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
  }
}
