"""Pin-level CareMesh Pro family contract with real package envelopes."""
from __future__ import annotations

from collections import Counter
from ..catalog import CATALOG
from ..ir import (BoardIR, ComponentInstanceIR, FamilyDesignIR, FunctionalZoneIR,
                   HarnessLinkSpec, KeepoutSpec, MechanicalHoleSpec, NetIR, PanelIR,
                   TestPointSpec)
from ..z3_architect import DEFAULT_FAMILY_REQUIREMENTS, gpio_to_symbol_pin, solve_architecture


def _courtyard(catalog_id: str) -> list[tuple[float, float]]:
    record = CATALOG.get(catalog_id, {})
    width = float(record.get("body_width_mm", 1.8))
    height = float(record.get("body_height_mm", 1.1))
    return [(-width / 2, -height / 2), (width / 2, -height / 2),
            (width / 2, height / 2), (-width / 2, height / 2)]


def _component(ref: str, catalog_id: str, index: int, width: float, height: float) -> ComponentInstanceIR:
    x = 5.0 + (index % 5) * max(7.0, (width - 10.0) / 5.0)
    y = 5.0 + (index // 5) * max(5.0, (height - 10.0) / 8.0)
    return ComponentInstanceIR(ref, catalog_id, min(width - 3.0, x), min(height - 3.0, y), courtyard=_courtyard(catalog_id))


def _ref_for(catalog_id: str, counters: Counter[str]) -> str:
    if catalog_id.startswith(("mcu_", "opamp_", "rs485_", "charger_", "ldo_", "temp_hum_", "env_")):
        prefix = "U"
    elif catalog_id.startswith(("usb_", "conn_", "jack_")):
        prefix = "J"
    elif catalog_id.startswith("pptc_"):
        prefix = "F"
    elif catalog_id.startswith(("pmos_", "nmos_")):
        prefix = "Q"
    elif catalog_id.startswith(("diode_", "tvs_", "esd_")):
        prefix = "D"
    elif catalog_id.startswith("led_") or catalog_id == "status_led":
        prefix = "LED"
    elif catalog_id.startswith("sw_"):
        prefix = "SW"
    elif catalog_id.startswith("buzzer"):
        prefix = "BZ"
    elif catalog_id.startswith("cap_"):
        prefix = "C"
    else:
        prefix = "R"
    counters[prefix] += 1
    return f"{prefix}{counters[prefix]}"


def _components(width: float, height: float, ids: list[str]) -> list[ComponentInstanceIR]:
    counters: Counter[str] = Counter()
    return [_component(_ref_for(catalog_id, counters), catalog_id, index, width, height)
            for index, catalog_id in enumerate(ids)]


def _mcu_nets(mcu: str, extra: dict[str, list[str]], assignments: dict[str, int]) -> list[NetIR]:
    gpio_pin = {"CT_HI_ADC": "8", "CT_LO_ADC": "9", "EOLR1_ADC": "10", "EOLR2_ADC": "11",
                "VBUS_SENSE_ADC": "12", "BAT_ADC": "13", "BAT_ADC_EN": "14", "I2C_SDA": "16",
                "I2C_SCL": "23", "BUZZER_PWM": "24", "NIGHT_LIGHT_PWM": "25", "RS485_TX": "26",
                "RS485_RX": "27", "RS485_DE": "28", "STATUS_LED_G": "29", "STATUS_LED_R": "30",
                "LOCAL_ACK_BTN": "31", "WATER_ADC": "8", "MMWAVE_PWR_GATE": "11", "MMWAVE_OUT": "12",
                "TEST_BTN": "30", "DOOR_CONTACT": "25", "VIB_DRIVE": "25", "ACK_BTN": "33", "LED_R": "16", "LED_G": "29",
                "LED_A": "30", "LED_W": "31"}
    for role, gpio in assignments.items():
        pin = gpio_to_symbol_pin(gpio)
        if pin:
            gpio_pin[role] = pin
    nets = [NetIR("GND", [f"{mcu}.1"]), NetIR("3V3", [f"{mcu}.2"]), NetIR("EN", [f"{mcu}.3"])]
    for name, pins in extra.items():
        nets.append(NetIR(name, [f"{mcu}.{gpio_pin[name]}", *pins]))
    return nets


def _holes(width: float, height: float) -> list[MechanicalHoleSpec]:
    return [MechanicalHoleSpec(f"MH{i}", x, y)
            for i, (x, y) in enumerate(((3, 3), (width - 3, 3), (width - 3, height - 3), (3, height - 3)), 1)]


def _keepout(width: float, height: float) -> list[KeepoutSpec]:
    return [KeepoutSpec("RF_ANTENNA_KEEP_OUT",
                        [(width - 18, height - 8), (width - 1, height - 8),
                         (width - 1, height - 1), (width - 18, height - 1)],
                        reason="ESP32 antenna")]


def _board1(width: float, height: float) -> BoardIR:
    ids = ["usb_c_16p", "pptc_500ma_0805", "tvs_5v_smaj", "charger_tp4056", "pmos_ao3401a",
           "diode_ss14", "ldo_me6211_3v3", "mcu_esp32_wroom_32u", "jack_ct_3p5mm",
           "opamp_mcp6002", "rs485_sp3485", "conn_xh_3p", "conn_xh_4p", "buzzer_2k7_smd",
           "sw_tactile_smd", "nmos_ao3400a", "led_green_0603", "led_red_0603", "res_15k_basic",
           "res_10k_basic", "res_22k_basic", "res_4k7_basic", "res_100_basic", "res_120_basic",
           "res_330_basic", "cap_100nf_basic", "cap_22uf_basic", "res_2k2_basic", "res_3k3_basic",
           "res_100k_basic"]
    components = _components(width, height, ids)
    refs = [item.ref for item in components]
    usb, fuse, tvs, charger, pmos, diode, ldo, mcu, ct, afe, bus, conn3, conn4, buzzer, button, nmos = refs[:16]
    r15, r10, r22, r47, r100, r120, r330, c100, c22, r2k2, r3k3, r100k = refs[18:]
    ledg, ledr = refs[16:18]
    assignments = solve_architecture(DEFAULT_FAMILY_REQUIREMENTS["CareCore-Hub"])["assignments"]
    nets = _mcu_nets(mcu, {
        "CT_HI_ADC": [f"{ct}.4", f"{afe}.3"], "CT_LO_ADC": [f"{afe}.1", f"{r47}.1"],
        "EOLR1_ADC": [f"{r10}.2", f"{r22}.1"], "EOLR2_ADC": [f"{r3k3}.2", f"{r100k}.1"],
        "VBUS_SENSE_ADC": [f"{r15}.2"], "BAT_ADC": [f"{r100}.2"], "BAT_ADC_EN": [f"{pmos}.1"],
        "I2C_SDA": [f"{conn4}.3"], "I2C_SCL": [f"{conn4}.4"], "BUZZER_PWM": [f"{nmos}.1"],
        "NIGHT_LIGHT_PWM": [f"{button}.1"], "RS485_TX": [f"{bus}.4"], "RS485_RX": [f"{bus}.1"],
        "RS485_DE": [f"{bus}.3"], "STATUS_LED_G": [f"{ledg}.1"], "STATUS_LED_R": [f"{ledr}.1"],
        "LOCAL_ACK_BTN": [f"{button}.3"],
    }, assignments)
    nets[0] = NetIR("GND", [f"{mcu}.1", f"{usb}.A1", f"{tvs}.1", f"{charger}.3", f"{ldo}.2", f"{afe}.4", f"{bus}.5", f"{c22}.2", f"{c100}.2"])
    nets[1] = NetIR("3V3", [f"{mcu}.2", f"{ldo}.5", f"{afe}.8", f"{bus}.8"])
    nets[2] = NetIR("EN", [f"{mcu}.3", f"{r100}.1"])
    nets += [
        NetIR("VBUS", [f"{usb}.A4", f"{fuse}.1"]),
        NetIR("VBUS_PROT", [f"{fuse}.2", f"{tvs}.2", f"{charger}.4", f"{diode}.2"]),
        NetIR("VBAT", [f"{charger}.5", f"{pmos}.2"]),
        NetIR("VSYS", [f"{diode}.1", f"{pmos}.3", f"{ldo}.1", f"{c22}.1"]),
        NetIR("VREF_DIV", [f"{r15}.1", f"{r10}.1", f"{c100}.1", f"{afe}.5"]),
        NetIR("RS485_A", [f"{bus}.6", f"{conn3}.1", f"{r120}.1"]),
        NetIR("RS485_B", [f"{bus}.7", f"{conn3}.2", f"{r120}.2"]),
    ]
    return BoardIR("CareCore-Hub", width, height, components, nets,
                   [FunctionalZoneIR("POWER", 2, 2, 22, 30, "VBUS"),
                    FunctionalZoneIR("ANALOG", 30, 2, 24, 30, "3V3"),
                    FunctionalZoneIR("RF", 60, 40, 22, 18, "3V3")],
                   [TestPointSpec("TP_CORE_3V3", "3V3", 10, 5, "3.3V"),
                    TestPointSpec("TP_CORE_VREF", "VREF_DIV", 20, 5, "1.32V")],
                   _holes(width, height), _keepout(width, height))


def _board2(width: float, height: float) -> BoardIR:
    ids = ["conn_xh_2p", "ldo_me6211_3v3", "mcu_esp32_wroom_32u", "temp_hum_sht30",
           "mmwave_presence", "door_contact", "water_leak", "conn_xh_4p", "sw_tactile_smd",
           "pmos_ao3401a", "res_4k7_basic", "res_4k7_basic", "res_10k_basic", "res_22k_basic",
           "cap_100nf_basic", "cap_22uf_basic", "led_green_0603", "res_330_basic", "nmos_ao3400a",
           "diode_1n4148w", "res_1k_basic", "res_2k2_basic", "res_3k3_basic", "res_47k_basic",
           "res_100k_basic", "cap_1nf_basic"]
    components = _components(width, height, ids)
    mcu = components[2].ref
    ldo, sht, mm, door, water, conn, button, pmos = [components[index].ref for index in (1, 3, 4, 5, 6, 7, 8, 9)]
    r_pull1, r_pull2 = components[10].ref, components[11].ref
    assignments = solve_architecture(DEFAULT_FAMILY_REQUIREMENTS["CareSentinel-Wet"])["assignments"]
    nets = _mcu_nets(mcu, {
        "WATER_ADC": [f"{water}.1"], "BAT_ADC": [f"{components[24].ref}.1"],
        "DOOR_CONTACT": [f"{door}.1"], "MMWAVE_PWR_GATE": [f"{pmos}.1"],
        "MMWAVE_OUT": [f"{mm}.3"], "I2C_SDA": [f"{sht}.1", f"{conn}.3", f"{r_pull1}.1"],
        "I2C_SCL": [f"{sht}.2", f"{conn}.4", f"{r_pull2}.1"], "BAT_ADC_EN": [f"{components[25].ref}.1"],
        "STATUS_LED_G": [f"{components[16].ref}.1"], "TEST_BTN": [f"{button}.1"],
    }, assignments)
    nets[0] = NetIR("GND", [f"{mcu}.1", f"{ldo}.2", f"{sht}.4", f"{door}.2", f"{water}.2", f"{conn}.2"])
    nets[1] = NetIR("3V3", [f"{mcu}.2", f"{ldo}.5", f"{sht}.3", f"{r_pull1}.2", f"{r_pull2}.2"])
    nets[2] = NetIR("EN", [f"{mcu}.3", f"{components[14].ref}.1"])
    nets += [NetIR("VSYS", [f"{ldo}.1", f"{pmos}.3", f"{components[15].ref}.1"]),
             NetIR("VBAT", [f"{pmos}.2", f"{components[24].ref}.2"])]
    return BoardIR("CareSentinel-Wet", width, height, components, nets,
                   [FunctionalZoneIR("SENSE", 2, 2, 30, 28, "3V3"), FunctionalZoneIR("RF", 37, 26, 16, 14, "3V3")],
                   [TestPointSpec("TP_WET_3V3", "3V3", 8, 5, "3.3V")],
                   _holes(width, height), _keepout(width, height))


def _board3(width: float, height: float) -> BoardIR:
    ids = ["conn_xh_2p", "diode_ss14", "pmos_ao3401a", "mcu_esp32_wroom_32u", "buzzer_2k7_smd",
           "rs485_sp3485", "conn_xh_3p", "conn_xh_4p", "sw_tactile_smd", "nmos_ao3400a", "led_red_0603",
           "led_green_0603", "led_amber_0603", "led_white_0603", "res_330_basic", "res_330_basic",
           "res_330_basic", "res_330_basic", "res_10k_basic", "res_22k_basic", "cap_22uf_basic",
           "cap_100nf_basic", "diode_1n4148w", "res_120_basic", "res_4k7_basic", "res_1k_basic",
           "res_2k2_basic", "res_3k3_basic", "res_47k_basic", "res_100k_basic", "cap_1nf_basic"]
    components = _components(width, height, ids)
    mcu = components[3].ref
    bus, uart, buz, button, nmos, pmos = [components[index].ref for index in (5, 7, 4, 8, 9, 2)]
    leds = [components[index].ref for index in (10, 11, 12, 13)]
    assignments = solve_architecture(DEFAULT_FAMILY_REQUIREMENTS["CarePager-Mate"])["assignments"]
    nets = _mcu_nets(mcu, {
        "VBUS_SENSE_ADC": [f"{components[27].ref}.1"], "BAT_ADC": [f"{components[28].ref}.1"],
        "BUZZER_PWM": [f"{nmos}.1"], "VIB_DRIVE": [f"{button}.1"],
        "RS485_TX": [f"{bus}.4"], "RS485_RX": [f"{bus}.1"], "RS485_DE": [f"{bus}.3"],
        "ACK_BTN": [f"{button}.3"], "LED_R": [f"{leds[0]}.1"], "LED_G": [f"{leds[1]}.1"],
        "LED_A": [f"{leds[2]}.1"], "LED_W": [f"{leds[3]}.1"], "BAT_ADC_EN": [f"{pmos}.1"],
    }, assignments)
    nets[0] = NetIR("GND", [f"{mcu}.1", f"{bus}.5", f"{uart}.2", f"{components[0].ref}.2"])
    nets[1] = NetIR("3V3", [f"{mcu}.2", f"{bus}.8", f"{uart}.1"])
    nets[2] = NetIR("EN", [f"{mcu}.3", f"{components[20].ref}.1"])
    nets += [
             NetIR("VBUS", [f"{components[0].ref}.1", f"{components[1].ref}.2"]),
             NetIR("VSYS", [f"{components[1].ref}.1", f"{pmos}.2", f"{buz}.1"]),
             NetIR("RS485_A", [f"{bus}.6", f"{components[22].ref}.1"]),
             NetIR("RS485_B", [f"{bus}.7", f"{components[22].ref}.2"])]
    return BoardIR("CarePager-Mate", width, height, components, nets,
                   [FunctionalZoneIR("ALARM", 2, 2, 28, 32, "VSYS"), FunctionalZoneIR("RF", 42, 29, 16, 14, "3V3")],
                   [TestPointSpec("TP_PAGER_3V3", "3V3", 8, 5, "3.3V")],
                   _holes(width, height), _keepout(width, height))


def build_care_mesh_pro() -> FamilyDesignIR:
    board1 = _board1(85.0, 60.0)
    board2 = _board2(55.0, 42.0)
    board3 = _board3(60.0, 55.0)
    panel = PanelIR("CareCore-Overlay", 85.0, 60.0, ["ACK", "SOS", "STATUS", "POWER", "WATER"])
    links = [HarnessLinkSpec("RS485_CORE_PAGER", board1.name, board3.name, ["A", "B", "GND"], True),
             HarnessLinkSpec("RS485_CORE_WET", board1.name, board2.name, ["A", "B", "GND"], True),
             HarnessLinkSpec("EOLR_SUPERVISION_1", board1.name, board2.name, ["EOLR1", "GND"], True),
             HarnessLinkSpec("EOLR_SUPERVISION_2", board1.name, board3.name, ["EOLR2", "GND"], True)]
    return FamilyDesignIR("CareMesh Pro", [board1, board2, board3], panel, links)
