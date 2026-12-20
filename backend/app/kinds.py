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
