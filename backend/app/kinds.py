# The allowed kinds, stored as these English keys (the page shows them translated).

PART_KINDS = (
    "ic", "microcontroller", "motor_driver", "regulator", "mosfet", "transistor", "diode",
    "capacitor", "resistor", "inductor", "crystal", "connector", "relay", "sensor", "display",
    "module", "fan", "motor", "heater", "other",
)  # fmt: skip

SUPPLY_KINDS = (
    "screw", "nut", "washer", "brass_insert", "standoff", "bearing", "wire",
    "heat_shrink", "connector_housing", "crimp_terminal", "magnet", "spring", "belt", "other",
)  # fmt: skip

# For things that are not counted, like a bag of 200 screws or a spool.
AMOUNTS = ("few", "some", "lots")

# Each kind's name as the page shows it, in English and French, so a search in either language
# finds it. They must match js/core/kinds.js and fr.js (a test checks).
KIND_NAMES = {
    "ic": ("IC", "Circuit intégré"),
    "microcontroller": ("Microcontroller", "Microcontrôleur"),
    "motor_driver": ("Motor driver", "Pilote de moteur"),
    "regulator": ("Regulator", "Régulateur"),
    "mosfet": ("MOSFET", "MOSFET"),
    "transistor": ("Transistor", "Transistor"),
    "diode": ("Diode", "Diode"),
    "capacitor": ("Capacitor", "Condensateur"),
    "resistor": ("Resistor", "Résistance"),
    "inductor": ("Inductor", "Inductance"),
    "crystal": ("Crystal", "Cristal"),
    "connector": ("Connector", "Connecteur"),
    "relay": ("Relay", "Relais"),
    "sensor": ("Sensor", "Capteur"),
    "display": ("Display", "Écran"),
    "module": ("Module", "Module"),
    "fan": ("Fan", "Ventilateur"),
    "motor": ("Motor", "Moteur"),
    "heater": ("Heater", "Chauffage"),
    "other": ("Other", "Autre"),
    "screw": ("Screw", "Vis"),
    "nut": ("Nut", "Écrou"),
    "washer": ("Washer", "Rondelle"),
    "brass_insert": ("Brass insert", "Insert en laiton"),
    "standoff": ("Standoff", "Entretoise"),
    "bearing": ("Bearing", "Roulement"),
    "wire": ("Wire", "Fil"),
    "heat_shrink": ("Heat shrink", "Gaine thermorétractable"),
    "connector_housing": ("Connector housing", "Boîtier de connecteur"),
    "crimp_terminal": ("Crimp terminal", "Cosse à sertir"),
    "magnet": ("Magnet", "Aimant"),
    "spring": ("Spring", "Ressort"),
    "belt": ("Belt", "Courroie"),
}
