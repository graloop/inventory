// One board (/board/5): its photos at full width (tap one for the original), the
// parts found on it, and the board's name, device and bag. Every change is saved
// the moment a field is left, so "Save and next" only has to mark the board read.
// Written for the Claude extension too: plain labels, one group of fields per part.

import { api, json } from "../core/api.js";
import { plural, t } from "../core/i18n.js";
import { PART_KINDS, kindLabel } from "../core/kinds.js";
import { go, screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus, twoClickButton } from "../core/ui.js";
import {
  bagPicker,
  checkField,
  devicePicker,
  field,
  filesForm,
  photoChooser,
  photoList,
  resultList,
  select,
} from "../core/widgets.js";

const TEXT_FIELDS = { designator: "20", marking: "100", part_number: "100", description: "200" };

// The boxes of one part (a row, or the Add part form): what it needs to show, read and fill them.
function partFields() {
  const text = (max) => el("input", { type: "text", maxlength: max });
  const inputs = {
    designator: text(TEXT_FIELDS.designator),
    marking: text(TEXT_FIELDS.marking),
    part_number: text(TEXT_FIELDS.part_number),
    kind: select(
      PART_KINDS.map((key) => [key, kindLabel(key)]),
      "other",
    ),
    description: text(TEXT_FIELDS.description),
    qty: el("input", { type: "number", min: "1", inputmode: "numeric" }),
    qty_used: el("input", { type: "number", min: "0", inputmode: "numeric" }),
    needs_review: el("input", { type: "checkbox" }),
  };
  const element = el(
    "div",
    { class: "part-fields" },
    field(t("Designator"), inputs.designator),
    field(t("Marking"), inputs.marking),
    field(t("Part number"), inputs.part_number),
    field(t("Type"), inputs.kind),
    field(t("Description"), inputs.description),
    field(t("Quantity"), inputs.qty),
    field(t("Used"), inputs.qty_used),
    checkField(t("Needs review"), inputs.needs_review),
  );
  function fill(part = { kind: "other", qty: 1, qty_used: 0, needs_review: false }) {
    for (const name of Object.keys(TEXT_FIELDS)) inputs[name].value = part[name] ?? "";
    inputs.kind.value = part.kind;
    inputs.qty.value = String(part.qty);
    inputs.qty_used.value = String(part.qty_used);
    inputs.needs_review.checked = part.needs_review;
    element.classList.toggle("review", part.needs_review);
  }
  // What the server takes for a whole part.
  function read() {
    const body = { kind: inputs.kind.value, needs_review: inputs.needs_review.checked };
    for (const name of Object.keys(TEXT_FIELDS)) body[name] = inputs[name].value;
    body.qty = Number(inputs.qty.value || 1);
    body.qty_used = Number(inputs.qty_used.value || 0);
    return body;
  }
  fill();
  return { inputs, element, fill, read };
}

export async function render(container, { id }) {
  const shown = screenNumber();
  const status = el("p", { class: "error hidden", "aria-live": "polite" });
  const heading = el("h2", {}, t("Board"));
  draw(container, heading, status);

  let board, devices, bags;
  try {
    [board, devices, bags] = await Promise.all([api(`/api/boards/${id}`), api("/api/devices"), api("/api/bags")]);
  } catch (err) {
    if (shown === screenNumber()) showStatus(status, err.message, true);
    return;
  }
  if (shown !== screenNumber()) return;
  heading.textContent = board.name;

  // Saves happen one after the other, so "Save and next" never leaves one behind.
  // A job catches its own errors, so the line never breaks.
  let pending = Promise.resolve();
  const queue = (job) => (pending = pending.then(job));
  const failed = (err) => showStatus(status, err.message, true);

  // --- Name, device, bag ---
  const name = el("input", { type: "text", maxlength: "100" });
  name.value = board.name;
  // `build` makes the changes to send (it may create a new device or bag first).
  const saveBoard = (build) =>
    queue(async () => {
      hideStatus(status);
      try {
        const saved = await api(`/api/boards/${id}`, json("PATCH", await build()));
        heading.textContent = name.value = saved.name;
        showStatus(status, t("Saved"));
      } catch (err) {
        name.value = heading.textContent;
        failed(err);
      }
    });
  name.addEventListener("change", () =>
    saveBoard(async () => {
      if (!name.value.trim()) throw new Error(t("A board needs a name."));
      return { name: name.value };
    }),
  );
  const device = devicePicker(devices, board.device_id, (value) =>
    saveBoard(async () => ({ device_id: await value() })),
  );
  const bag = bagPicker(bags, board.bag_id, (value) => saveBoard(async () => ({ bag_id: await value() })));

  // --- Photos ---
  const photoHolder = el("div", {});
  const uploadResults = el("div", { "aria-live": "polite" });
  const deletePhoto = (photo) =>
    queue(async () => {
      hideStatus(status);
      try {
        await api(`/api/photos/${photo.id}`, { method: "DELETE" });
        await reloadPhotos();
      } catch (err) {
        failed(err);
      }
    });
  // Redraws the photos from the server; catches its own errors, so a caller can just call it.
  async function reloadPhotos() {
    try {
      const fresh = await api(`/api/boards/${id}`);
      photoHolder.replaceChildren(photoList(fresh.photos, deletePhoto));
    } catch (err) {
      failed(err);
    }
  }
  photoHolder.replaceChildren(photoList(board.photos, deletePhoto));
  const chooser = photoChooser();
  const addPhotos = el("button", { type: "button" }, t("Add photos"));
  addPhotos.addEventListener("click", async () => {
    hideStatus(status);
    uploadResults.replaceChildren();
    if (!chooser.files.length) return showStatus(status, t("Choose a photo first."), true);
    addPhotos.disabled = true;
    try {
      uploadResults.replaceChildren(
        resultList(await api(`/api/boards/${id}/photos`, { method: "POST", body: filesForm(chooser.files) })),
      );
      chooser.clear();
      await reloadPhotos();
    } catch (err) {
      failed(err);
    } finally {
      addPhotos.disabled = false;
    }
  });

  // --- Parts ---
  const list = el("ul", { class: "parts" });
  const partsHeading = el("h3", {});
  let numbered = 0; // each part keeps its number, so deleting one never renames the others
  const countParts = () => (partsHeading.textContent = plural(list.children.length, t("{n} part"), t("{n} parts")));

  function partRow(part) {
    const n = ++numbered;
    const fields = partFields();
    fields.fill(part);
    const row = { part, item: el("li", {}) };
    // One field changed: send that one (the server clears "needs review" on a save by hand, and says so).
    const change = (key) =>
      queue(async () => {
        hideStatus(status);
        const body =
          key === "needs_review" ? { needs_review: fields.inputs[key].checked } : { [key]: fields.read()[key] };
        try {
          if (["qty", "qty_used"].includes(key) && fields.inputs[key].value === "")
            throw new Error(t("Fill in a number."));
          row.part = await api(`/api/parts/${part.id}`, json("PATCH", body));
          showStatus(status, t("Saved"));
        } catch (err) {
          failed(err);
        }
        fields.fill(row.part);
      });
    for (const [key, input] of Object.entries(fields.inputs)) input.addEventListener("change", () => change(key));
    const remove = el("button", { type: "button", class: "btn-ghost", "aria-label": t("Delete part {n}", { n }) });
    twoClickButton(remove, {
      label: t("Delete part"),
      confirmLabel: t("Click again to delete"),
      onConfirm: () =>
        queue(async () => {
          hideStatus(status);
          try {
            await api(`/api/parts/${part.id}`, { method: "DELETE" });
            row.item.remove();
            countParts();
          } catch (err) {
            failed(err);
          }
        }),
    });
    row.item.append(el("fieldset", { class: "part" }, el("legend", {}, t("Part {n}", { n })), fields.element, remove));
    return row.item;
  }
  list.append(...board.parts.map(partRow));
  countParts();

  const newPart = partFields();
  const addPartButton = el("button", { type: "submit" }, t("Add part"));
  const addPart = el("form", { class: "panel" }, el("h3", {}, t("Add part")), newPart.element, addPartButton);
  addPart.addEventListener("submit", (e) => {
    e.preventDefault();
    // Read now, not when the job runs: by then a first tap has emptied the form, and a second would add a blank part.
    const body = newPart.read();
    addPartButton.disabled = true;
    queue(async () => {
      hideStatus(status);
      try {
        list.append(partRow(await api(`/api/boards/${id}/parts`, json("POST", body))));
        countParts();
        newPart.fill();
      } catch (err) {
        failed(err);
      } finally {
        addPartButton.disabled = false;
      }
    });
  });

  // --- Save and next, delete ---
  const saveNext = el("button", { type: "button" }, t("Save and next"));
  saveNext.addEventListener("click", () =>
    queue(async () => {
      hideStatus(status);
      try {
        const { next_id } = await api(`/api/boards/${id}/read`, { method: "POST" });
        if (shown === screenNumber()) go(next_id ? `/board/${next_id}` : "/?unread=1");
      } catch (err) {
        failed(err);
      }
    }),
  );
  const removeBoard = el("button", { type: "button", class: "btn-ghost" });
  twoClickButton(removeBoard, {
    label: t("Delete board"),
    confirmLabel: t("Click again: the board, its parts and photos are deleted"),
    onConfirm: () =>
      queue(async () => {
        hideStatus(status);
        try {
          await api(`/api/boards/${id}`, { method: "DELETE" });
          go("/");
        } catch (err) {
          failed(err);
        }
      }),
  });

  draw(
    container,
    el(
      "div",
      { class: "screen-head" },
      heading,
      el("a", { class: "btn-ghost btn", href: "/?unread=1" }, t("Waiting to be read")),
    ),
    status,
    el("section", { class: "panel" }, field(t("Board name"), name), device.element, bag.element),
    el(
      "p",
      { class: "status" },
      t(
        "To read this board: look at every photo, add one part per row (marking, part number, type, short description, quantity), tick Needs review when unsure, then press Save and next.",
      ),
    ),
    el(
      "section",
      { class: "panel" },
      el("h3", {}, t("Photos")),
      photoHolder,
      chooser.element,
      addPhotos,
      uploadResults,
    ),
    el("section", { class: "parts-section" }, partsHeading, list),
    addPart,
    el("div", { class: "actions" }, saveNext, removeBoard),
  );
}
