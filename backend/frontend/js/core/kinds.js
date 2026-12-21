// The part, supply and amount kinds. The server stores the English key
// ("brass_insert"); the page shows its label through t(). The key lists are in
// the order the pickers show them, and match backend/app/kinds.py (a test checks).

import { t } from "./i18n.js";

const LABELS = {
  // Parts
  ic: t("IC"),
  microcontroller: t("Microcontroller"),
  motor_driver: t("Motor driver"),
  regulator: t("Regulator"),
  mosfet: t("MOSFET"),
  transistor: t("Transistor"),
  diode: t("Diode"),
  capacitor: t("Capacitor"),
  resistor: t("Resistor"),
  inductor: t("Inductor"),
  crystal: t("Crystal"),
  connector: t("Connector"),
  relay: t("Relay"),
  sensor: t("Sensor"),
  display: t("Display"),
  module: t("Module"),
  fan: t("Fan"),
  motor: t("Motor"),
  heater: t("Heater"),
  // Supplies
  screw: t("Screw"),
  nut: t("Nut"),
  washer: t("Washer"),
  brass_insert: t("Brass insert"),
  standoff: t("Standoff"),
  bearing: t("Bearing"),
  wire: t("Wire"),
  heat_shrink: t("Heat shrink"),
  connector_housing: t("Connector housing"),
  crimp_terminal: t("Crimp terminal"),
  magnet: t("Magnet"),
  spring: t("Spring"),
  belt: t("Belt"),
  // Both
  other: t("Other"),
  // How much, for supplies that aren't counted
  few: t("Few"),
  some: t("Some"),
  lots: t("Lots"),
};

export const PART_KINDS = [
  "ic", "microcontroller", "motor_driver", "regulator", "mosfet", "transistor", "diode",
  "capacitor", "resistor", "inductor", "crystal", "connector", "relay", "sensor", "display",
  "module", "fan", "motor", "heater", "other",
]; // prettier-ignore

export const SUPPLY_KINDS = [
  "screw", "nut", "washer", "brass_insert", "standoff", "bearing", "wire",
  "heat_shrink", "connector_housing", "crimp_terminal", "magnet", "spring", "belt", "other",
]; // prettier-ignore

export const AMOUNTS = ["few", "some", "lots"];

// A key the page doesn't know (a newer server) is shown as it is.
export function kindLabel(key) {
  return Object.hasOwn(LABELS, key) ? LABELS[key] : key; // own keys only: "toString" is just text
}
