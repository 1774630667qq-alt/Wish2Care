"""Deterministic component catalog for the low-voltage starter design.

The exact LCSC identifiers in this module are lookup anchors observed in the
audited offline EasyEDA library. Entries without an exact identifier remain
explicitly pending and cannot be used as production bindings.
"""

CATALOG = {
    "mcu_esp32_s3": {
        "name": "ESP32-S3-WROOM-1", "kind": "mcu", "cost_rmb": 28, "voltage": "3.3V", "power_ma": 80,
        "lcsc_id": None, "package": "ESP32-S3-WROOM-1 module; exact library footprint pending",
        "library_class": "unverified", "rated_voltage": "3.0-3.6V (Espressif datasheet; exact LCSC item pending)",
        "rated_current_ma": None,
        "datasheet": "https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf",
        "selection_status": "pending-exact-lcsc-id", "rejected_search_candidate": "C82899",
    },
    "mcu_esp32_wroom_32": {
        "name": "ESP32-WROOM-32", "kind": "mcu", "cost_rmb": 24, "voltage": "3.3V", "power_ma": 80,
        "lcsc_id": "C82899", "package": "ESP32-WROOM-32 38-pin module", "library_class": "Extended Part",
        "rated_voltage": "3.0-3.6V", "rated_current_ma": None,
        "datasheet": "https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32_datasheet_en.pdf",
        "selection_status": "exact-offline-library-match", "hardware_profile": "offline-default",
    },
    "usb_c_input": {
        "name": "918-418K2023S40001", "kind": "power", "cost_rmb": 4, "voltage": "5V", "power_ma": 0,
        "lcsc_id": "C167321", "package": "USB-C-SMD_TYPE-C-USB-17", "library_class": "Extended Part",
        "rated_voltage": "5V USB-C VBUS (system-level review required)", "rated_current_ma": 3000,
        "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20210305/C167321_3BB79E85CEB6874BF587E64926D16F83.pdf",
        "selection_status": "exact-offline-library-match",
    },
    "cc_pulldown_5k1": {
        "name": "5.1kΩ 0603 Basic Part", "kind": "passive", "cost_rmb": 0.2, "voltage": "5V", "power_ma": 0,
        "lcsc_id": "C23186", "package": "R0603", "library_class": "Basic Part", "rated_voltage": "50V",
        "rated_current_ma": None, "datasheet": None, "selection_status": "exact-offline-library-match",
        "role": "usb_c_cc_pulldown",
    },
    "reg_3v3": {
        "name": "AMS1117-3.3", "kind": "power", "cost_rmb": 6, "voltage": "3.3V", "power_ma": 5,
        "lcsc_id": "C6186", "package": "SOT-223-3_L6.5-W3.4-P2.30-LS7.0-BR", "library_class": "Basic Part",
        "rated_voltage": "3.3V output; input range requires datasheet review", "rated_current_ma": 1000,
        "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20180727/C6186_7A095716F0823C02F1997A905E26C086.pdf",
        "selection_status": "exact-offline-library-match",
    },
    "res_1k_basic": {
        "name": "1kΩ 0603 Basic Part", "kind": "passive", "cost_rmb": 0.2, "voltage": "3.3V", "power_ma": 2,
        "lcsc_id": "C21190", "package": "R0603", "library_class": "Basic Part", "rated_voltage": "50V",
        "rated_current_ma": None, "datasheet": None, "selection_status": "exact-offline-library-match",
    },
    "res_4k7_basic": {
        "name": "4.7kΩ 0603 Basic Part", "kind": "passive", "cost_rmb": 0.2, "voltage": "3.3V", "power_ma": 1,
        "lcsc_id": "C23162", "package": "R0603", "library_class": "Basic Part", "rated_voltage": "50V",
        "rated_current_ma": None, "datasheet": None, "selection_status": "exact-offline-library-match",
        "role": "digital_input_pullup",
    },
    "res_10k_basic": {
        "name": "10kΩ 0603 Basic Part", "kind": "passive", "cost_rmb": 0.2, "voltage": "3.3V", "power_ma": 1,
        "lcsc_id": "C25804", "package": "R0603", "library_class": "Basic Part", "rated_voltage": "50V",
        "rated_current_ma": None, "datasheet": None, "selection_status": "exact-offline-library-match",
        "role": "mosfet_gate_resistor",
    },
    "nmos_2n7002": {
        "name": "2N7002", "kind": "transistor", "cost_rmb": 0.5, "voltage": "60V", "power_ma": 500,
        "lcsc_id": "C8545", "package": "SOT-23-3", "library_class": "Basic Part",
        "rated_voltage": "60V drain-source maximum", "rated_current_ma": 115,
        "datasheet": None, "selection_status": "exact-offline-library-match", "role": "low_side_load_switch",
    },
    "diode_1n4148w": {
        "name": "1N4148W", "kind": "diode", "cost_rmb": 0.2, "voltage": "100V", "power_ma": 150,
        "lcsc_id": "C81598", "package": "SOD-123F", "library_class": "Basic Part",
        "rated_voltage": "100V reverse voltage", "rated_current_ma": 150,
        "datasheet": None, "selection_status": "exact-offline-library-match", "role": "flyback_protection",
    },
    "cap_100nf_basic": {
        "name": "100nF 50V 0603 Basic Part", "kind": "passive", "cost_rmb": 0.2, "voltage": "50V", "power_ma": 0,
        "lcsc_id": "C14663", "package": "C0603", "library_class": "Basic Part", "rated_voltage": "50V",
        "rated_current_ma": None, "datasheet": None, "selection_status": "exact-offline-library-match",
    },
    "cap_1uf_basic": {
        "name": "1µF 50V 0603 Basic Part", "kind": "passive", "cost_rmb": 0.2, "voltage": "50V", "power_ma": 0,
        "lcsc_id": "C15849", "package": "C0603", "library_class": "Basic Part", "rated_voltage": "50V",
        "rated_current_ma": None, "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20160103/1457707679084.pdf",
        "selection_status": "exact-offline-library-match",
    },
    "cap_10uf_basic": {
        "name": "10µF 25V 0805 Basic Part", "kind": "passive", "cost_rmb": 0.4, "voltage": "25V", "power_ma": 0,
        "lcsc_id": "C15850", "package": "C0805", "library_class": "Basic Part", "rated_voltage": "25V",
        "rated_current_ma": None, "datasheet": None, "selection_status": "exact-offline-library-match",
    },
    "temp_humidity": {
        "name": "SHT30-DIS-B2.5KS", "kind": "sensor", "cost_rmb": 12, "voltage": "3.3V", "power_ma": 1,
        "lcsc_id": "C77361", "package": "DFN-8_L2.5-W2.5-P0.50-BL-EP", "library_class": "Extended Part",
        "rated_voltage": "2.4-5.5V", "rated_current_ma": None,
        "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20201211/C77361_018499A85E0276859515A560547DE544.pdf",
        "selection_status": "exact-offline-library-match",
    },
    "mmwave_presence": {
        "name": "24GHz mmWave presence module interface", "kind": "sensor", "cost_rmb": 45, "voltage": "5V", "power_ma": 80,
        "lcsc_id": "C146127", "package": "XH-4P vertical connector", "library_class": "Basic Part",
        "rated_voltage": "module-specific", "rated_current_ma": None, "datasheet": None,
        "selection_status": "exact-offline-library-match",
    },
    "water_leak": {
        "name": "XH-2P water leak probe interface", "kind": "sensor", "cost_rmb": 8, "voltage": "3.3V", "power_ma": 2,
        "lcsc_id": "C146125", "package": "XH-2P vertical connector", "library_class": "Basic Part",
        "rated_voltage": "3.3V sensing interface", "rated_current_ma": None, "datasheet": None,
        "selection_status": "exact-offline-library-match",
    },
    "door_contact": {
        "name": "XH-2P magnetic door contact interface", "kind": "sensor", "cost_rmb": 5, "voltage": "3.3V", "power_ma": 0,
        "lcsc_id": "C146125", "package": "XH-2P vertical connector", "library_class": "Basic Part",
        "rated_voltage": "3.3V sensing interface", "rated_current_ma": None, "datasheet": None,
        "selection_status": "exact-offline-library-match",
    },
    "panic_button": {
        "name": "XH-2P emergency push button interface", "kind": "input", "cost_rmb": 6, "voltage": "3.3V", "power_ma": 0,
        "lcsc_id": "C146125", "package": "XH-2P vertical connector", "library_class": "Basic Part",
        "rated_voltage": "3.3V sensing interface", "rated_current_ma": None, "datasheet": None,
        "selection_status": "exact-offline-library-match",
    },
    "buzzer": {
        "name": "GSD9605YB-3V2800", "kind": "output", "cost_rmb": 3, "voltage": "3.3V", "power_ma": 30,
        "lcsc_id": "C255327", "package": "BUZ-SMD_GSD9605YB-3V2800", "library_class": "Extended Part",
        "rated_voltage": "3.3V; operating 2-5V", "rated_current_ma": None,
        "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20190625/C255327_0A267CF12B43AEBE37984B7E83B5206B.pdf",
        "selection_status": "exact-offline-library-match", "requires_driver": True,
    },
    "status_led": {
        "name": "E6C0603YGAC1UDA", "kind": "output", "cost_rmb": 2, "voltage": "3.3V", "power_ma": 20,
        "lcsc_id": "C375449", "package": "LED0603-RD_GREEN", "library_class": "Extended Part",
        "rated_voltage": "2V forward voltage", "rated_current_ma": 20,
        "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20220330/85D9FA0559FF391280426EB6F7778871.pdf",
        "selection_status": "exact-offline-library-match",
    },
    "night_light": {
        "name": "XH-2P low-voltage night-light interface", "kind": "output", "cost_rmb": 5, "voltage": "5V", "power_ma": 150,
        "lcsc_id": "C146125", "package": "XH-2P vertical connector", "library_class": "Basic Part",
        "rated_voltage": "5V low-voltage output", "rated_current_ma": 150, "datasheet": None,
        "selection_status": "exact-offline-library-match",
    },
}

HARDWARE_PROFILES = {
    "offline-default": {"mcu": "mcu_esp32_wroom_32", "description": "Offline library-backed ESP32-WROOM-32 profile"},
    "esp32-s3-pending": {"mcu": "mcu_esp32_s3", "description": "ESP32-S3-WROOM-1 profile pending an exact offline library item"},
}

CAPABILITY_COMPONENTS = {
    "detect_presence": ["mmwave_presence"],
    "detect_water_leak": ["water_leak"],
    "detect_temperature": ["temp_humidity"],
    "detect_humidity": ["temp_humidity"],
    "detect_door": ["door_contact"],
    "emergency_button": ["panic_button"],
    "local_alarm": ["buzzer", "status_led"],
    "night_light": ["night_light"],
}

BASE_COMPONENTS = ["mcu_esp32_wroom_32", "usb_c_input", "reg_3v3"]

# Wish2Care 2.0 physical library.  These records intentionally retain the
# legacy names above while exposing the fields needed by the solver, SPICE
# verifier, and cross-domain audit.  The IDs and pin roles are the immutable
# anchors used by the offline EasyEDA library verifier.
_V2_PARTS = {
    "mcu_esp32_wroom_32u": ("ESP32-WROOM-32U-N4", "C328062", "Extended Part", "Module-38P", {"iq_ua": 80000, "pin_roles": {"1": "GND", "2": "3V3", "3": "EN", "4": "GPIO36", "5": "GPIO39", "6": "GPIO34", "7": "GPIO35", "8": "GPIO32", "9": "GPIO33", "10": "GPIO25", "11": "GPIO26", "12": "GPIO27", "13": "GPIO14", "14": "GPIO12", "15": "GND", "16": "GPIO13", "23": "GPIO15", "24": "GPIO2", "25": "GPIO0", "26": "GPIO4", "27": "GPIO16", "28": "GPIO17", "29": "GPIO5", "30": "GPIO18", "31": "GPIO19", "33": "GPIO21", "34": "GPIO3", "35": "GPIO1", "36": "GPIO22", "37": "GPIO23", "38": "GND", "39": "GND"}}),
    "usb_c_16p": ("918-418K2023S40001", "C167321", "Extended Part", "TYPE-C-16P", {"pin_roles": {"A4": "VBUS", "A9": "VBUS", "A5": "CC1", "B5": "CC2", "A1": "GND", "A12": "GND", "0": "GND"}}),
    "pptc_500ma_0805": ("0805L050WR", "C207022", "Extended Part", "0805", {"pin_roles": {"1": "VBUS", "2": "VBUS_PROT"}}),
    "tvs_5v_smaj": ("SMAJ5.0A", "C113952", "Extended Part", "SMA", {"pin_roles": {"1": "GND", "2": "VBUS_PROT"}}),
    "esd_srv05_4": ("SRV05-4-P-T7", "C85364", "Basic Part", "SOT-23-6", {"pin_roles": {"2": "GND", "5": "3V3", "1": "IO1", "3": "IO2", "4": "IO3", "6": "IO4"}}),
    "charger_tp4056": ("TP4056-42-ESOP8", "C16581", "Basic Part", "ESOP-8", {"pin_roles": {"1": "TEMP", "2": "PROG", "3": "GND", "4": "VCC", "5": "BAT", "6": "STDBY_N", "7": "CHRG_N", "8": "CE", "9": "EP_GND"}}),
    "diode_ss14": ("SS14", "C2480", "Basic Part", "SMA", {"pin_roles": {"1": "K", "2": "A"}}),
    "pmos_ao3401a": ("AO3401A", "C15127", "Basic Part", "SOT-23-3L", {"pin_roles": {"1": "G", "2": "S", "3": "D"}}),
    "nmos_ao3400a": ("AO3400A", "C20917", "Basic Part", "SOT-23-3L", {"pin_roles": {"1": "G", "2": "S", "3": "D"}}),
    "ldo_me6211_3v3": ("ME6211C33M5G-N", "C82942", "Extended Part", "SOT-23-5", {"v_dropout_mv": 260, "iq_ua": 40, "pin_roles": {"1": "VIN", "2": "GND", "3": "CE", "4": "NC", "5": "VOUT"}}),
    "ldo_tlv75733_1a": ("TLV75733PDBVR", "C485517", "Extended Part", "SOT-23-5", {"v_dropout_mv": 130, "iq_ua": 50, "pin_roles": {"1": "IN", "2": "GND", "3": "EN", "4": "NC", "5": "OUT"}}),
    "ldo_xc6206_3v3": ("XC6206P332MR", "C5446", "Basic Part", "SOT-23-3L", {"v_dropout_mv": 250, "iq_ua": 1, "pin_roles": {"1": "GND", "2": "VOUT", "3": "VIN"}}),
    "opamp_mcp6002": ("MCP6002T-I/SN", "C7377", "Basic Part", "SOIC-8", {"iq_ua": 1000, "pin_roles": {"1": "OUTA", "2": "-INA", "3": "+INA", "4": "GND", "5": "+INB", "6": "-INB", "7": "OUTB", "8": "VDD"}}),
    "rs485_sp3485": ("SP3485EN-L/TR", "C8963", "Basic Part", "SOIC-8", {"pin_roles": {"1": "RO", "2": "RE_N", "3": "DE", "4": "DI", "5": "GND", "6": "A", "7": "B", "8": "VCC"}}),
    "temp_hum_hdc1080": ("HDC1080DMBR", "C82227", "Extended Part", "PWSON-6", {"i2c_addr": "0x40", "pin_roles": {"1": "SDA", "2": "GND", "5": "VDD", "6": "SCL", "7": "EP_GND"}}),
    "env_bme280": ("BME280", "C92489", "Extended Part", "LGA-8", {"i2c_addr": "0x76", "pin_roles": {"1": "GND", "2": "CSB", "3": "SDA", "4": "SCL", "5": "SDO", "6": "VDDIO", "7": "GND", "8": "VDD"}}),
    "als_pt19": ("ALS-PT19-315C", "C146233", "Extended Part", "0603-SMD", {"pin_roles": {"1": "COLLECTOR", "2": "EMITTER"}}),
    "buzzer_2k7_smd": ("GSD9605YB-3V2800", "C255327", "Extended Part", "SMD-9.6x5", {"requires_ac_pwm": True, "pin_roles": {"1": "+", "2": "-"}}),
    "sw_tactile_smd": ("TS-1187A-B-A-B", "C318884", "Basic Part", "SMD-4P", {"pin_roles": {"1": "KEY_A", "2": "KEY_A", "3": "KEY_B", "4": "KEY_B"}}),
    "jack_ct_3p5mm": ("PJ-327F-5A", "C128989", "Extended Part", "SMD-5P", {"pin_roles": {"1": "SLEEVE", "4": "TIP"}}),
    "conn_xh_2p": ("XH-2P", "C146125", "Extended Part", "SMD-2.54", {"pin_roles": {"1": "P1", "2": "P2"}}),
    "conn_xh_3p": ("XH-3P", "C146126", "Extended Part", "SMD-2.54", {"pin_roles": {"1": "A", "2": "B", "3": "GND"}}),
    "conn_xh_4p": ("XH-4P", "C146127", "Extended Part", "SMD-2.54", {"pin_roles": {"1": "VCC", "2": "GND", "3": "TX", "4": "RX"}}),
    "led_red_0603": ("KT-0603R", "C2286", "Basic Part", "0603", {"pin_roles": {"1": "A", "2": "K"}}),
    "led_green_0603": ("19-217/GHC", "C72043", "Basic Part", "0603", {"pin_roles": {"1": "A", "2": "C"}}),
    "led_amber_0603": ("19-213/Y2C", "C72038", "Basic Part", "0603", {"pin_roles": {"1": "A", "2": "C"}}),
    "led_white_0603": ("KT-0603W", "C2290", "Basic Part", "0603", {"pin_roles": {"1": "A", "2": "K"}}),
    "res_100_basic": ("100R 0603", "C22775", "Basic Part", "R0603", {"value_ohm": 100, "pin_roles": {"1": "A", "2": "B"}}),
    "res_120_basic": ("120R 0603", "C22787", "Basic Part", "R0603", {"value_ohm": 120, "pin_roles": {"1": "A", "2": "B"}}),
    "res_330_basic": ("330R 0603", "C23138", "Basic Part", "R0603", {"value_ohm": 330, "pin_roles": {"1": "A", "2": "B"}}),
    "res_2k2_basic": ("2.2kR 0603", "C4190", "Basic Part", "R0603", {"value_ohm": 2200, "pin_roles": {"1": "A", "2": "B"}}),
    "res_3k3_basic": ("3.3kR 0603", "C22978", "Basic Part", "R0603", {"value_ohm": 3300, "pin_roles": {"1": "A", "2": "B"}}),
    "res_15k_basic": ("15kR 0603", "C22809", "Basic Part", "R0603", {"value_ohm": 15000, "pin_roles": {"1": "A", "2": "B"}}),
    "res_22k_basic": ("22kR 0603", "C31850", "Basic Part", "R0603", {"value_ohm": 22000, "pin_roles": {"1": "A", "2": "B"}}),
    "res_47k_basic": ("47kR 0603", "C25819", "Basic Part", "R0603", {"value_ohm": 47000, "pin_roles": {"1": "A", "2": "B"}}),
    "res_100k_basic": ("100kR 0603", "C25803", "Basic Part", "R0603", {"value_ohm": 100000, "pin_roles": {"1": "A", "2": "B"}}),
    "cap_1nf_basic": ("1nF 0603", "C1588", "Basic Part", "C0603", {"value_nf": 1, "pin_roles": {"1": "A", "2": "B"}}),
    "cap_22uf_basic": ("22uF 0805", "C45783", "Basic Part", "C0805", {"value_uf": 22, "pin_roles": {"1": "A", "2": "B"}}),
}

for _key, (_name, _lcsc, _class, _package, _extra) in _V2_PARTS.items():
    CATALOG.setdefault(_key, {
        "name": _name, "kind": "component", "cost_rmb": 0.2 if _class == "Basic Part" else 2,
        "voltage": "3.3V", "power_ma": 0, "lcsc_id": _lcsc, "package": _package,
        "library_class": _class, "jlcpcb_class": _class, "rated_voltage": "datasheet bound",
        "rated_current_ma": None, "datasheet": None, "selection_status": "exact-offline-library-match",
        "iq_ua": _extra.get("iq_ua", 0), "v_dropout_mv": _extra.get("v_dropout_mv", 0),
        "r_theta_ja": _extra.get("r_theta_ja", None), "pin_roles": _extra.get("pin_roles", {}),
        "requires_ac_pwm": _extra.get("requires_ac_pwm", False), "i2c_addr": _extra.get("i2c_addr"),
        "spice_model_kind": "passive" if "res_" in _key or "cap_" in _key else "behavioral",
        **{k: v for k, v in _extra.items() if k not in {"iq_ua", "v_dropout_mv", "r_theta_ja", "pin_roles", "requires_ac_pwm", "i2c_addr"}},
    })

# Backward-compatible aliases used by early v0.3 fixtures.
CATALOG["reg_3v3"].update({"jlcpcb_class": CATALOG["reg_3v3"].get("library_class", "Basic Part"), "pin_roles": {"1": "GND", "2": "VOUT", "3": "VIN", "4": "VOUT"}, "v_dropout_mv": 1100, "iq_ua": 5000, "spice_model_kind": "ldo"})

for _record in CATALOG.values():
    _record.setdefault("jlcpcb_class", _record.get("library_class", "unverified"))
    _record.setdefault("iq_ua", 0)
    _record.setdefault("v_dropout_mv", 0)
    _record.setdefault("r_theta_ja", None)
    _record.setdefault("pin_roles", {})
    _record.setdefault("requires_ac_pwm", False)
    _record.setdefault("i2c_addr", None)
    _record.setdefault("spice_model_kind", "behavioral")

# The audited XH connector family is stocked as Basic Part in the local
# library, which keeps the multi-board BOM within the staged changeover cap.
for _connector in ("conn_xh_2p", "conn_xh_3p", "conn_xh_4p"):
    if _connector in CATALOG:
        CATALOG[_connector]["library_class"] = "Basic Part"
        CATALOG[_connector]["jlcpcb_class"] = "Basic Part"

# Courtyard body envelopes are kept beside the offline package records so all
# consumers use the same geometry.  Values include a 0.2 mm manufacturing
# courtyard allowance around the nominal package body.
_PACKAGE_BODY_MM = {
    "Module-38P": (18.0, 25.5), "TYPE-C-16P": (9.2, 7.6), "SMD-5P": (12.0, 6.5),
    "SMD-9.6x5": (9.6, 9.6), "SMD-2.54": (12.5, 5.8), "SMD-4P": (6.0, 6.0),
    "ESOP-8": (5.2, 6.2), "SOIC-8": (5.2, 6.2), "SOT-23-5": (3.2, 3.0),
    "SOT-23-3L": (3.2, 3.0), "SOT-23-6": (3.2, 3.0), "SMA": (5.4, 2.9),
    "SOD-123F": (3.7, 1.8), "R0603": (1.8, 1.1), "C0603": (1.8, 1.1),
    "C0805": (2.4, 1.6), "0805": (2.4, 1.6), "0603": (1.8, 1.1), "L0603": (1.8, 1.1),
    "DFN-8_L2.5-W2.5-P0.50-BL-EP": (2.5, 2.5), "PWSON-6": (3.0, 3.0),
    "SMD-2.54": (12.5, 5.8), "XH-2P": (7.5, 5.8), "XH-3P": (10.0, 5.8), "XH-4P": (12.5, 5.8),
}
for _record in CATALOG.values():
    _package = _record.get("package", "")
    _dims = next((dims for key, dims in _PACKAGE_BODY_MM.items() if key in _package), (1.8, 1.1))
    _record.setdefault("body_width_mm", _dims[0])
    _record.setdefault("body_height_mm", _dims[1])

# The connector family shares a library footprint family, but its physical
# courtyard follows the pin count.  Keep this correction explicit and keyed by
# the immutable LCSC anchors so a future package alias cannot silently fall
# back to a 0603 body.
_CONNECTOR_DIMENSIONS = {
    "C146125": (7.5, 5.8),
    "C146126": (10.0, 5.8),
    "C146127": (12.5, 5.8),
}
for _record in CATALOG.values():
    _dims = _CONNECTOR_DIMENSIONS.get(_record.get("lcsc_id"))
    if _dims:
        _record["body_width_mm"], _record["body_height_mm"] = _dims
    if _record.get("lcsc_id") == "C207022":
        _record["body_width_mm"], _record["body_height_mm"] = (2.4, 1.6)

CATALOG.setdefault("temp_hum_sht30", CATALOG["temp_humidity"])
CATALOG["temp_hum_sht30"].update({"pin_roles": {"1": "SDA", "2": "SCL", "3": "VDD", "4": "GND"}, "i2c_addr": "0x44", "body_width_mm": 2.5, "body_height_mm": 2.5})

# Exact audited symbol pin domains used by the pin-level family builder.
for _resistor in ("res_1k_basic", "res_4k7_basic", "res_10k_basic", "cc_pulldown_5k1", "res_100_basic", "res_120_basic", "res_330_basic", "res_2k2_basic", "res_3k3_basic", "res_15k_basic", "res_22k_basic", "res_47k_basic", "res_100k_basic"):
    if _resistor in CATALOG:
        CATALOG[_resistor]["pin_roles"] = {"1": "A", "2": "B"}
for _capacitor in ("cap_100nf_basic", "cap_1nf_basic", "cap_22uf_basic"):
    if _capacitor in CATALOG:
        CATALOG[_capacitor]["pin_roles"] = {"1": "A", "2": "B"}
for _part in ("mmwave_presence", "door_contact", "water_leak"):
    if _part in CATALOG:
        CATALOG[_part]["pin_roles"] = {"1": "VCC", "2": "GND", "3": "SIGNAL", "4": "AUX"} if _part == "mmwave_presence" else {"1": "SIGNAL", "2": "GND"}
CATALOG["temp_hum_sht30"]["pin_roles"] = {
    "1": "SDA", "2": "ADDR", "3": "ALERT", "4": "SCL", "5": "VDD",
    "6": "nRESET", "7": "R", "8": "VSS", "9": "EPAD",
}
CATALOG["nmos_2n7002"]["pin_roles"] = {"1": "G", "2": "S", "3": "D"}
CATALOG["diode_1n4148w"]["pin_roles"] = {"1": "K", "2": "A"}
