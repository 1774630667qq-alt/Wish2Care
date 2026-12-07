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
