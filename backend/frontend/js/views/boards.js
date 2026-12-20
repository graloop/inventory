// The Boards screen (/): what waits to be read, then each device with its boards
// ("No device" last). /?unread=1 shows only the boards (and supplies) waiting to be read,
// which is where the Claude extension starts.

import { api } from "../core/api.js";
import { plural, t } from "../core/i18n.js";
import { screenNumber } from "../core/router.js";
import { kindLabel } from "../core/kinds.js";
import { draw, el, showStatus } from "../core/ui.js";
import { inBag, rowLink } from "../core/widgets.js";

function drawBoards(container, { boards, devices, bags, unreadSupplies, onlyUnread }) {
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
    : el("p", { class: "status" }, t("Nothing waits to be read."));

  draw(
    container,
    el(
      "div",
      { class: "screen-head" },
      el("h2", {}, onlyUnread ? t("Waiting to be read") : t("Boards")),
      el("a", { class: "btn", href: "/add" }, t("Add board")),
    ),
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
    !shown.length && !(onlyUnread && unreadSupplies.length)
      ? el("p", { class: "status" }, onlyUnread ? t("Nothing to read.") : t("No boards yet. Add one."))
      : null,
  );
}

export async function render(container, { unread }) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  draw(container, el("h2", {}, unread ? t("Waiting to be read") : t("Boards")), status);
  try {
    const [boards, devices, bags, unreadSupplies] = await Promise.all([
      api("/api/boards"),
      api("/api/devices"),
      api("/api/bags"),
      api("/api/supplies?unread=1"),
    ]);
    if (shown !== screenNumber()) return;
    drawBoards(container, { boards, devices, bags, unreadSupplies, onlyUnread: unread });
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
  }
}
