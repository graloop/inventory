// One board (/board/5): its photos at full width (tap one for the original), the
// parts found on it, and the board's name, device and bag. Every change is saved
// the moment a field is left, and "Save and next" also reads every box itself (the Claude
// extension may fill a box without a change event) before it marks the board read.
// Written for the Claude extension too: plain labels, one group of fields per part.

import { api, json } from "../core/api.js";
import { plural, t } from "../core/i18n.js";
import { PART_KINDS, kindLabel } from "../core/kinds.js";
import { go, screenNumber } from "../core/router.js";
import { draw, el, hideStatus, showStatus, twoClickButton } from "../core/ui.js";
import { bagPicker, checkField, devicePicker, field, photoSection, readingBox, select } from "../core/widgets.js";

const TEXT_FIELDS = { designator: "20", marking: "100", part_number: "100", description: "200" };
// The other boxes of an Add part form nobody touched.
const BLANK_PART = { kind: "other", qty: 1, qty_used: 0, needs_review: false };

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
  // One box from a saved part; "needs review" also colours the whole group.
  function fillOne(name, part) {
    if (name === "needs_review") {
      inputs.needs_review.checked = part.needs_review;
      element.classList.toggle("review", part.needs_review);
    } else inputs[name].value = part[name] === null || part[name] === undefined ? "" : String(part[name]);
  }
  function fill(part = BLANK_PART) {
    for (const name of Object.keys(inputs)) fillOne(name, part);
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
  return { inputs, element, fill, fillOne, read };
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
  // What the server last saved, so Save and next sends only what differs.
  const savedBoard = { name: board.name, device_id: board.device_id, bag_id: board.bag_id };
  const remember = (saved) => {
    Object.assign(savedBoard, { name: saved.name, device_id: saved.device_id, bag_id: saved.bag_id });
    heading.textContent = saved.name;
  };
  const nameBody = () => {
    if (!name.value.trim()) throw new Error(t("A board needs a name."));
    return { name: name.value };
  };
  // One box changed: `build` makes what to send (it may create a new device or bag first). Only
  // the name box is put back on a refusal: the device or bag shouldn't undo a name being typed.
  const saveBoard = (build, isName = false) =>
    queue(async () => {
      hideStatus(status);
      try {
        const saved = await api(`/api/boards/${id}`, json("PATCH", await build()));
        remember(saved);
        if (isName) name.value = saved.name;
        showStatus(status, t("Saved"));
      } catch (err) {
        if (isName) name.value = savedBoard.name;
        failed(err);
      }
    });
  name.addEventListener("change", () => saveBoard(async () => nameBody(), true));
  const device = devicePicker(devices, board.device_id, (value) =>
    saveBoard(async () => ({ device_id: await value() })),
  );
  const bag = bagPicker(bags, board.bag_id, (value) => saveBoard(async () => ({ bag_id: await value() })));

  // Runs in the queue, for Save and next: reads the name, device and bag boxes as they are now (the
  // Claude extension may fill them without a change event) and saves what differs.
  async function saveBoardBoxes() {
    try {
      const body = { ...nameBody(), device_id: await device.value(), bag_id: await bag.value() };
      if (Object.keys(body).every((key) => body[key] === savedBoard[key])) return;
      remember(await api(`/api/boards/${id}`, json("PATCH", body)));
      name.value = savedBoard.name;
    } catch (err) {
      throw new Error(`${t("Board")}: ${err.message}`); // the board stays unread, and the page says why
    }
  }

  // The server marks the board unread when photos are added; show the reading instructions without a reload.
  const reading = readingBox(
    t(
      "Look at every photo. If the board is only a number (#12), give it a name and pick its device (New device… if it isn't in the list). Add one row per part you can read: marking as printed, part number, type, short description, quantity. Tick “Needs review” when unsure; never guess. Then press Save and next.",
    ),
  );
  reading.classList.toggle("hidden", !board.unread);
  const photos = photoSection({
    path: `/api/boards/${id}`,
    photos: board.photos,
    status,
    run: queue,
    onAdded: () => reading.classList.remove("hidden"),
  });

  // --- Parts ---
  const list = el("ul", { class: "parts" });
  const rows = []; // one per part on the page: its last saved part and its boxes
  const partsHeading = el("h3", {});
  let numbered = 0; // each part keeps its number, so deleting one never renames the others
  const countParts = () => (partsHeading.textContent = plural(list.children.length, t("{n} part"), t("{n} parts")));

  function partRow(part) {
    const n = ++numbered;
    const fields = partFields();
    fields.fill(part);
    const row = { n, part, fields, item: el("li", {}) };
    rows.push(row);
    // One field changed: send that one, with the "needs review" box as it is shown (a save by hand
    // clears the flag on the server unless it is sent, and a ticked box must stay ticked).
    const change = (key) =>
      queue(async () => {
        hideStatus(status);
        const body = { [key]: fields.read()[key], needs_review: fields.inputs.needs_review.checked };
        try {
          if (["qty", "qty_used"].includes(key) && fields.inputs[key].value === "")
            throw new Error(t("Fill in a number."));
          row.part = await api(`/api/parts/${part.id}`, json("PATCH", body));
          showStatus(status, t("Saved"));
        } catch (err) {
          failed(err);
        }
        // Only this box and "needs review": another box of the row may be waiting for its own save.
        fields.fillOne(key, row.part);
        fields.fillOne("needs_review", row.part);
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
            rows.splice(rows.indexOf(row), 1);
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
  // A plain promise, not async: the callers hold the try.
  const createPart = (body) =>
    api(`/api/boards/${id}/parts`, json("POST", body)).then((part) => {
      list.append(partRow(part));
      countParts();
      newPart.fill();
    });
  addPart.addEventListener("submit", (e) => {
    e.preventDefault();
    // Read now, not when the job runs: by then a first tap has emptied the form, and a second would add a blank part.
    const body = newPart.read();
    addPartButton.disabled = true;
    queue(async () => {
      hideStatus(status);
      try {
        await createPart(body);
      } catch (err) {
        failed(err);
      } finally {
        addPartButton.disabled = false;
      }
    });
  });

  // Runs in the queue. Reads every box as it is now and saves what differs from the last save, then the
  // Add part form if anything is typed in it. The whole part goes, so "needs review" stays as shown.
  async function saveEveryPart() {
    const differs = (row, body) => Object.keys(body).some((key) => (row.part[key] ?? "") !== body[key]);
    let failure = null;
    // The first failure, said with the part it belongs to, so the reader knows which row to fix.
    const fail = (label, err) => (failure ??= new Error(`${label}: ${err.message}`));
    const needNumbers = (fields) => {
      for (const key of ["qty", "qty_used"])
        if (fields.inputs[key].value === "") throw new Error(t("Fill in a number."));
    };
    for (const row of [...rows]) {
      try {
        // read() makes an empty number 1 or 0; the blur handler refuses it, and so does this (even if it
        // then looks unchanged: a cleared box is never left as it was without saying so).
        needNumbers(row.fields);
        const body = row.fields.read();
        if (!differs(row, body)) continue;
        row.part = await api(`/api/parts/${row.part.id}`, json("PATCH", body));
        row.fields.fill(row.part);
      } catch (err) {
        fail(t("Part {n}", { n: row.n }), err);
      }
    }
    // Anything filled in is a part to add, even only a description, or a type and a quantity.
    const typed = newPart.read();
    if (Object.keys(typed).some((key) => (key in BLANK_PART ? typed[key] !== BLANK_PART[key] : typed[key].trim()))) {
      try {
        needNumbers(newPart); // same refusal as a row: an empty box would be saved as 1 or 0
        await createPart(typed);
      } catch (err) {
        fail(t("Add part"), err);
      }
    }
    if (failure) throw failure; // the board stays unread, and the page says why
  }

  // --- Save and next, delete ---
  const saveNext = el("button", { type: "button" }, t("Save and next"));
  saveNext.addEventListener("click", () => {
    saveNext.disabled = true; // a second tap would queue a second save and read
    queue(async () => {
      hideStatus(status);
      try {
        await saveBoardBoxes();
        await saveEveryPart();
        const { next_id } = await api(`/api/boards/${id}/read`, { method: "POST" });
        // No board left: the supplies waiting to be read come next, like a supply's Save and next.
        const supplies = next_id ? [] : await api("/api/supplies?unread=1");
        if (shown === screenNumber())
          go(next_id ? `/board/${next_id}` : supplies.length ? `/supply/${supplies[0].id}` : "/?unread=1");
      } catch (err) {
        failed(err);
      } finally {
        saveNext.disabled = false;
      }
    });
  });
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
      el("a", { class: "btn-ghost btn", href: "/?unread=1" }, t("Transition")),
    ),
    status,
    reading,
    el("section", { class: "panel" }, field(t("Board name"), name), device.element, bag.element),
    photos,
    el("section", { class: "parts-section" }, partsHeading, list),
    addPart,
    el("div", { class: "actions" }, saveNext, removeBoard),
  );
}
