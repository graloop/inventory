// Pieces several screens share: a labelled field, the device / bag drop-down
// (with "new" next to the existing ones), the photo buttons, the photos of a
// board or supply, and the count texts. Every field has a plain visible label,
// because the Claude extension finds fields by them.

import { api, json } from "./api.js";
import { t } from "./i18n.js";
import { kindLabel } from "./kinds.js";
import { el, hideStatus, showStatus, twoClickButton } from "./ui.js";

export function field(text, input) {
  return el("label", { class: "field" }, el("span", {}, text), input);
}

export function checkField(text, input) {
  return el("label", { class: "field-check" }, input, el("span", {}, text));
}

// options: [[value, text], ...]
export function select(options, selected) {
  const menu = el("select", {}, ...options.map(([value, text]) => el("option", { value: String(value) }, text)));
  menu.value = String(selected);
  return menu;
}

// The plain-words box on an unread board or supply: what the Claude extension should do here.
export function readingBox(text) {
  return el("section", { class: "panel" }, el("p", {}, text));
}

export function badge(text) {
  return el("span", { class: "badge" }, text);
}

const NEW = "new";

// A drop-down of what exists, with "none" first and "new" last. Choosing "new" shows a
// box for its name (`prefill` can fill it: the next bag label).
//   value()     the chosen id, or null for none; first creates the new one if one was asked for
//   onCommit    (optional) called with value when the choice is final, to save it right away
//               (on choosing, on leaving the new name's box, or on its Save button)
//   create(name) -> Promise of { id, text }, called by value() for a new one
export function picker({ label, items, none, add, newLabel, saveLabel, selected = null, create, prefill, onCommit }) {
  const menu = select(
    [["", none], ...items.map((item) => [item.id, item.text]), [NEW, add]],
    selected === null ? "" : selected,
  );
  const name = el("input", { type: "text", maxlength: "100" });
  // With onCommit (editing something that already exists) a button saves the new one, so
  // accepting the prefilled name works too: no edit means no "change" event.
  const saveNew = onCommit && el("button", { type: "button" }, saveLabel);
  const nameField = el("div", { class: "picker" }, field(newLabel, name), saveNew);
  nameField.classList.add("hidden");

  // The create in flight. The name's box, the Save button and a double tap can all ask for
  // the value at once: they wait for this one create instead of each making a device or bag.
  let creating = null;
  async function value() {
    if (creating) return creating;
    if (menu.value !== NEW) return menu.value === "" ? null : Number(menu.value);
    const text = name.value.trim();
    if (!text) throw new Error(t("Fill in: {field}", { field: newLabel }));
    if (saveNew) saveNew.disabled = true;
    creating = create(text)
      .then((made) => {
        menu.insertBefore(el("option", { value: String(made.id) }, made.text), menu.lastElementChild);
        menu.value = String(made.id);
        nameField.classList.add("hidden");
        name.value = "";
        return made.id;
      })
      .finally(() => {
        creating = null;
        if (saveNew) saveNew.disabled = false; // also after an error, so it can be tried again
      });
    return creating;
  }

  menu.addEventListener("change", async () => {
    const isNew = menu.value === NEW;
    nameField.classList.toggle("hidden", !isNew);
    if (!isNew) return onCommit?.(value);
    if (prefill && !name.value) name.value = await prefill().catch(() => "");
    name.focus();
  });
  name.addEventListener("change", () => onCommit?.(value));
  saveNew?.addEventListener("click", () => onCommit(value));
  return { element: el("div", { class: "picker" }, field(label, menu), nameField), value };
}

// The device and bag drop-downs, for the Add screen and for editing a board or supply.
export function devicePicker(devices, selected, onCommit) {
  return picker({
    label: t("Device"),
    items: devices.map((d) => ({ id: d.id, text: d.name })),
    none: t("No device"),
    add: t("New device…"),
    newLabel: t("New device name"),
    saveLabel: t("Save new device"),
    selected,
    create: (name) => api("/api/devices", json("POST", { name })).then((d) => ({ id: d.id, text: d.name })),
    onCommit,
  });
}

export function bagPicker(bags, selected, onCommit) {
  return picker({
    label: t("Bag"),
    items: bags.map((b) => ({ id: b.id, text: b.label })),
    none: t("No bag"),
    add: t("New bag"),
    newLabel: t("New bag label"),
    saveLabel: t("Save new bag"),
    selected,
    // The next free label (B1, B2...), which can be changed before saving.
    prefill: () => api("/api/bags/next-label").then((r) => r.label),
    create: (label) => api("/api/bags", json("POST", { label })).then((b) => ({ id: b.id, text: b.label })),
    onCommit,
  });
}

// "Take photo" opens the camera on a phone, "Upload" the photo library (several at once).
// What is chosen is kept in a list, so photos taken one after the other add up.
export function photoChooser() {
  const files = [];
  const summary = el("p", { class: "status", "aria-live": "polite" });
  const clear = el("button", { type: "button", class: "btn-ghost hidden" }, t("Clear photos"));
  function draw() {
    summary.textContent = files.length ? files.map((file) => file.name).join(", ") : "";
    clear.classList.toggle("hidden", !files.length);
  }
  const input = (attributes) => {
    const box = el("input", { type: "file", accept: "image/*", ...attributes });
    box.addEventListener("change", () => {
      files.push(...box.files);
      box.value = ""; // the same photo can be chosen again after a clear
      draw();
    });
    return box;
  };
  clear.addEventListener("click", () => {
    files.length = 0;
    draw();
  });
  return {
    element: el(
      "div",
      { class: "photo-chooser" },
      field(t("Take photo"), input({ capture: "environment" })),
      field(t("Upload"), input({ multiple: "" })),
      summary,
      clear,
    ),
    files,
    clear: () => clear.click(),
  };
}

// The files as the form the server reads (the same name for each).
export function filesForm(files, fields = {}) {
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) if (value !== null) form.append(name, value);
  for (const file of files) form.append("files", file);
  return form;
}

// What happened to each uploaded file.
export function resultList(results) {
  const text = { added: t("Added"), duplicate: t("Already saved, skipped") };
  return el(
    "ul",
    { class: "results" },
    ...results.map((r) =>
      el(
        "li",
        { class: r.status === "error" ? "error" : "status" },
        `${r.filename}: ${text[r.status] ?? t(r.message)}`,
      ),
    ),
  );
}

// A save that failed: the message in `status` and, when no photo could be added, why for each file in `done`.
export function uploadFailed(err, status, done) {
  showStatus(status, err.message, true);
  if (err.files) done.replaceChildren(resultList(err.files));
}

// The photos, one under the other at full width (tap one to open the original) with a delete button each.
// target="_blank": the router leaves it to the browser.
export function photoList(photos, onDelete) {
  return el(
    "ul",
    { class: "photos" },
    ...photos.map((photo, index) => {
      const n = index + 1;
      const remove = el("button", { type: "button", class: "btn-ghost", "aria-label": t("Delete photo {n}", { n }) });
      twoClickButton(remove, {
        label: t("Delete photo"),
        confirmLabel: t("Click again to delete"),
        onConfirm: () => onDelete(photo),
      });
      const image = el("img", {
        src: `/api/photos/${photo.id}`,
        alt: t("Photo {n}", { n }),
        width: photo.width,
        height: photo.height,
        loading: "lazy",
      });
      return el(
        "li",
        {},
        el("a", { href: `/api/photos/${photo.id}`, target: "_blank", rel: "noopener" }, image),
        remove,
      );
    }),
  );
}

// The whole Photos panel of a board, supply or bag: its photos, the Take photo / Upload buttons
// and what happened to each file. `path` is the owner's address (/api/bags/3): its photos are
// read from there and sent to `path`/photos. `run` lets a screen put each server call in its own
// queue; errors go to `status`. `onAdded` runs after photos were saved.
export function photoSection({ path, photos, status, run = (job) => job(), onAdded = () => {} }) {
  const holder = el("div", {});
  const uploadResults = el("div", { "aria-live": "polite" });
  const failed = (err) => showStatus(status, err.message, true);
  // Redraws the photos from the server; catches its own errors, so a caller can just call it.
  async function reload() {
    try {
      holder.replaceChildren(photoList((await api(path)).photos, deletePhoto));
    } catch (err) {
      failed(err);
    }
  }
  const deletePhoto = (photo) =>
    run(async () => {
      hideStatus(status);
      try {
        await api(`/api/photos/${photo.id}`, { method: "DELETE" });
        await reload();
      } catch (err) {
        failed(err);
      }
    });
  holder.replaceChildren(photoList(photos, deletePhoto));
  const chooser = photoChooser();
  const add = el("button", { type: "button" }, t("Add photos"));
  add.addEventListener("click", async () => {
    hideStatus(status);
    uploadResults.replaceChildren();
    if (!chooser.files.length) return showStatus(status, t("Choose a photo first."), true);
    add.disabled = true;
    try {
      uploadResults.replaceChildren(
        resultList(await api(`${path}/photos`, { method: "POST", body: filesForm(chooser.files) })),
      );
      chooser.clear();
      onAdded();
      await reload();
    } catch (err) {
      failed(err);
    } finally {
      add.disabled = false;
    }
  });
  return el("section", { class: "panel" }, el("h3", {}, t("Photos")), holder, chooser.element, add, uploadResults);
}

// How much of a supply there is: its count, or few / some / lots; empty when neither is known.
export function howMuch(qty, amount) {
  return qty !== null && qty !== undefined ? String(qty) : amount ? kindLabel(amount) : "";
}

// The search's "available": "2 of 3", "12", "lots".
export function availableText(text) {
  const parts = text.match(/^(\d+) of (\d+)$/);
  return parts ? t("{n} of {total}", { n: parts[1], total: parts[2] }) : kindLabel(text);
}

// An address for a bag: /bag/B7 (a label can have spaces and slashes).
export const bagPath = (label) => `/bag/${encodeURIComponent(label)}`;

export const inBag = (label) => (label ? t("Bag {label}", { label }) : "");

// One line of a list: a real link whose text holds the facts (name, the small grey words
// under it, badges), with a thumbnail of the photo if there is one.
export function rowLink(href, photo, name, facts, badges = []) {
  return el(
    "li",
    {},
    el(
      "a",
      { class: "row-link", href },
      // photo: its first photo, null for a grey square (it has none), false for no picture at all.
      photo === false
        ? null
        : photo
          ? el("img", { class: "thumb", src: `/api/photos/${photo.id}?size=small`, alt: "", loading: "lazy" })
          : el("span", { class: "thumb" }),
      el(
        "span",
        { class: "row-text" },
        el("strong", {}, name),
        el("span", { class: "status" }, facts.filter(Boolean).join(" · ")),
      ),
      ...badges.map(badge),
    ),
  );
}
