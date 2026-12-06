"""Deterministic component catalog for the low-voltage starter design.

An LCSC identifier is an exact lookup anchor observed in the audited offline
EasyEDA library. It is still subject to datasheet review. Entries without an
exact identifier stay explicitly pending and cannot be used as production
bindings.
"""

CATALOG = {
    "mcu_esp32_s3": {"name": "ESP32-S3-WROOM-1", "kind": "mcu", "cost_rmb": 28, "voltage": "3.3V", "power_ma": 80, "lcsc_id": None, "package": "ESP32-S3-WROOM-1 module; exact library footprint pending", "library_class": "unverified", "rated_voltage": "3.0-3.6V (Espressif datasheet; exact LCSC item pending)", "rated_current_ma": None, "datasheet": "https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf", "selection_status": "pending-exact-lcsc-id", "rejected_search_candidate": "C82899"},
    "usb_c_input": {"name": "918-418K2023S40001", "kind": "power", "cost_rmb": 4, "voltage": "5V", "power_ma": 0, "lcsc_id": "C167321", "package": "USB-C-SMD_TYPE-C-USB-17", "library_class": "Extended Part", "rated_voltage": "5V USB-C VBUS (system-level review required)", "rated_current_ma": 3000, "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20210305/C167321_3BB79E85CEB6874BF587E64926D16F83.pdf", "selection_status": "exact-offline-library-match"},
    "reg_3v3": {"name": "AMS1117-3.3", "kind": "power", "cost_rmb": 6, "voltage": "3.3V", "power_ma": 5, "lcsc_id": "C6186", "package": "SOT-223-3_L6.5-W3.4-P2.30-LS7.0-BR", "library_class": "Basic Part", "rated_voltage": "3.3V output; input range requires datasheet review", "rated_current_ma": 1000, "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20180727/C6186_7A095716F0823C02F1997A905E26C086.pdf", "selection_status": "exact-offline-library-match"},
    "mmwave_presence": {"name": "24GHz mmWave presence module interface", "kind": "sensor", "cost_rmb": 45, "voltage": "5V", "power_ma": 80, "lcsc_id": None, "package": "module interface; geometry pending", "library_class": "interface-only", "rated_voltage": "module-specific", "rated_current_ma": None, "datasheet": None, "selection_status": "interface-only"},
    "temp_humidity": {"name": "SHT30-DIS-B2.5KS", "kind": "sensor", "cost_rmb": 12, "voltage": "3.3V", "power_ma": 1, "lcsc_id": "C77361", "package": "DFN-8_L2.5-W2.5-P0.50-BL-EP", "library_class": "Extended Part", "rated_voltage": "2.4-5.5V", "rated_current_ma": None, "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20201211/C77361_018499A85E0276859515A560547DE544.pdf", "selection_status": "exact-offline-library-match"},
    "water_leak": {"name": "Low-voltage water leak probe interface", "kind": "sensor", "cost_rmb": 8, "voltage": "3.3V", "power_ma": 2, "lcsc_id": None, "package": "2-pin connector; geometry pending", "library_class": "interface-only", "rated_voltage": "3.3V sensing interface", "rated_current_ma": None, "datasheet": None, "selection_status": "interface-only"},
    "door_contact": {"name": "Magnetic door contact interface", "kind": "sensor", "cost_rmb": 5, "voltage": "3.3V", "power_ma": 0, "lcsc_id": None, "package": "2-pin connector; geometry pending", "library_class": "interface-only", "rated_voltage": "3.3V sensing interface", "rated_current_ma": None, "datasheet": None, "selection_status": "interface-only"},
    "panic_button": {"name": "Emergency push button interface", "kind": "input", "cost_rmb": 6, "voltage": "3.3V", "power_ma": 0, "lcsc_id": None, "package": "2-pin connector; geometry pending", "library_class": "interface-only", "rated_voltage": "3.3V sensing interface", "rated_current_ma": None, "datasheet": None, "selection_status": "interface-only"},
    "buzzer": {"name": "GSD9605YB-3V2800", "kind": "output", "cost_rmb": 3, "voltage": "3.3V", "power_ma": 30, "lcsc_id": "C255327", "package": "BUZ-SMD_GSD9605YB-3V2800", "library_class": "Extended Part", "rated_voltage": "3.3V; operating 2-5V", "rated_current_ma": None, "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20190625/C255327_0A267CF12B43AEBE37984B7E83B5206B.pdf", "selection_status": "exact-offline-library-match"},
    "status_led": {"name": "E6C0603YGAC1UDA", "kind": "output", "cost_rmb": 2, "voltage": "3.3V", "power_ma": 20, "lcsc_id": "C375449", "package": "LED0603-RD_GREEN", "library_class": "Extended Part", "rated_voltage": "2V forward voltage", "rated_current_ma": 20, "datasheet": "https://atta.szlcsc.com/upload/public/pdf/source/20220330/85D9FA0559FF391280426EB6F7778871.pdf", "selection_status": "exact-offline-library-match"},
    "night_light": {"name": "Low-voltage night-light connector interface", "kind": "output", "cost_rmb": 5, "voltage": "5V", "power_ma": 150, "lcsc_id": None, "package": "2-pin connector; geometry pending", "library_class": "interface-only", "rated_voltage": "5V low-voltage output", "rated_current_ma": 150, "datasheet": None, "selection_status": "interface-only"},
}

CAPABILITY_COMPONENTS = {
    "detect_presence": ["mmwave_presence"], "detect_water_leak": ["water_leak"],
    "detect_temperature": ["temp_humidity"], "detect_humidity": ["temp_humidity"],
    "detect_door": ["door_contact"], "emergency_button": ["panic_button"],
    "local_alarm": ["buzzer", "status_led"], "night_light": ["night_light"],
}

BASE_COMPONENTS = ["mcu_esp32_s3", "usb_c_input", "reg_3v3"]
