// The Add screen: a board with its photos (/add), or a supply (/add?supply=1).
// A board is saved at once as unread, so the Claude extension can read it later.
// Choosing "New device" or "New bag" here creates it when the form is saved.

import { api, json } from "../core/api.js";
import { t } from "../core/i18n.js";
import { AMOUNTS, SUPPLY_KINDS, kindLabel } from "../core/kinds.js";
import { screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus } from "../core/ui.js";
import {
  bagPicker,
  devicePicker,
  field,
  filesForm,
  photoChooser,
  resultList,
  select,
  uploadFailed,
} from "../core/widgets.js";

// Shows what the save did, under the form: the per-file list, and where to go next.
function showDone(done, title, href, openText, results) {
  draw(
    done,
    el("p", { class: "status ok" }, title),
    results.length ? resultList(results) : null,
    el("a", { class: "btn-link", href }, openText),
  );
}

function boardForm({ devices, bags }, done, status) {
  const name = el("input", { type: "text", maxlength: "100", required: "" });
  const device = devicePicker(devices, null);
  const bag = bagPicker(bags, null);
  const photos = photoChooser();
  const save = el("button", { type: "submit" }, t("Save board"));
  const form = el("form", {}, field(t("Board name"), name), device.element, bag.element, photos.element, save);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideStatus(status);
    done.replaceChildren();
    save.disabled = true; // a second tap while the first is on its way would save a second one
    try {
      const body = filesForm(photos.files, {
        name: name.value,
        device_id: await device.value(),
        bag_id: await bag.value(),
      });
      const answer = await api("/api/boards", { method: "POST", body });
      showDone(
        done,
        t("Saved: {name}", { name: answer.board.name }),
        `/board/${answer.board.id}`,
        t("Open the board"),
        answer.files,
      );
      name.value = "";
      photos.clear(); // the device and the bag stay: the next board is often from the same bag
    } catch (err) {
      showStatus(status, err.message, true);
    } finally {
      save.disabled = false;
    }
  });
  return form;
}

function supplyForm({ bags }, done, status) {
  const kind = select(
    SUPPLY_KINDS.map((key) => [key, kindLabel(key)]),
    "other",
  );
  const spec = el("input", { type: "text", maxlength: "200" });
  const count = el("input", { type: "number", min: "0", inputmode: "numeric" });
  const amount = select([["", t("No amount")], ...AMOUNTS.map((key) => [key, kindLabel(key)])], "");
  const bag = bagPicker(bags, null);
  const photos = photoChooser();
  const save = el("button", { type: "submit" }, t("Save supply"));
  // A supply has a count or an amount, never both: filling one empties the other.
  count.addEventListener("input", () => count.value && (amount.value = ""));
  amount.addEventListener("change", () => amount.value && (count.value = ""));
  const form = el(
    "form",
    {},
    field(t("Kind"), kind),
    field(t("Spec (empty: waits to be read)"), spec),
    field(t("Count"), count),
    field(t("Amount"), amount),
    bag.element,
    photos.element,
    save,
  );
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideStatus(status);
    done.replaceChildren();
    save.disabled = true; // a second tap while the first is on its way would save a second one
    try {
      // With neither, it would wait to be read forever: there is nothing to read.
      if (!spec.value.trim() && !photos.files.length) throw new Error(t("A supply needs a spec or a photo."));
      const made = await api(
        "/api/supplies",
        json("POST", {
          kind: kind.value,
          spec: spec.value,
          qty: count.value === "" ? null : Number(count.value),
          amount: amount.value || null,
          bag_id: await bag.value(),
        }),
      );
      // The supply is saved; a photo that fails is told below it, and can be added again on its page. Only a
      // supply with no spec and no photo added isn't kept (err.files says why for each photo).
      const results = photos.files.length
        ? await api(`/api/supplies/${made.id}/photos?new=1`, { method: "POST", body: filesForm(photos.files) }).catch(
            (err) => {
              if (err.files) throw err;
              return [{ filename: t("Photos"), status: "error", message: err.message }];
            },
          )
        : [];
      showDone(done, t("Saved"), `/supply/${made.id}`, t("Open the supply"), results);
      spec.value = "";
      count.value = "";
      amount.value = "";
      photos.clear();
    } catch (err) {
      uploadFailed(err, status, done);
    } finally {
      save.disabled = false;
    }
  });
  return form;
}

export async function render(container, { supply }) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const done = el("div", { "aria-live": "polite" });
  const heading = el(
    "div",
    { class: "screen-head" },
    el("h2", {}, supply ? t("Add supply") : t("Add board")),
    el(
      "a",
      { class: "btn-ghost btn", href: supply ? "/add" : "/add?supply=1" },
      supply ? t("Add a board instead") : t("Add a supply instead"),
    ),
  );
  draw(container, heading, status);
  try {
    const [devices, bags] = await Promise.all([api("/api/devices"), api("/api/bags")]);
    if (shown !== screenNumber()) return;
    const lists = { devices, bags };
    draw(
      container,
      heading,
      el(
        "section",
        { class: "panel" },
        supply ? supplyForm(lists, done, status) : boardForm(lists, done, status),
        status,
        done,
      ),
    );
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
  }
}
