"""Parametric, pin-level CareMesh Pro family contract."""
from __future__ import annotations

from collections import defaultdict
from ..catalog import CATALOG
from ..ir import BoardIR, ComponentInstanceIR, FamilyDesignIR, FunctionalZoneIR, HarnessLinkSpec, KeepoutSpec, MechanicalHoleSpec, NetIR, PanelIR, TestPointSpec


def _component(ref: str, catalog_id: str, x: float, y: float) -> ComponentInstanceIR:
    return ComponentInstanceIR(ref, catalog_id, x, y, courtyard=[(-1, -1), (1, -1), (1, 1), (-1, 1)])


def _board_components(prefix: str, width: float, height: float, catalog_ids: list[str]) -> list[ComponentInstanceIR]:
    components = []
    for index, catalog_id in enumerate(catalog_ids, 1):
        x = 3.0 + ((index * 7.0) % max(8.0, width - 6.0))
        y = 3.0 + ((index * 11.0) % max(8.0, height - 6.0))
        components.append(_component(f"{prefix}{index}", catalog_id, x, y))
    return components


def _nets(components: list[ComponentInstanceIR]) -> list[NetIR]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for index, item in enumerate(components):
        roles = CATALOG.get(item.catalog_id, {}).get("pin_roles", {})
        available = list(roles) or ["1", "2"]
        ground = next((pin for pin, role in roles.items() if role in {"GND", "VSS", "-VSS", "EP_GND"}), available[0])
        power = next((pin for pin, role in roles.items() if role in {"VCC", "VDD", "VIN", "3V3", "VBUS"}), next((pin for pin in available if pin != ground), available[-1]))
        grouped["GND"].append(f"{item.ref}.{ground}")
        if power != ground:
            grouped["3V3"].append(f"{item.ref}.{power}")
        signal_pin = next((pin for pin in available if pin not in {ground, power}), None)
        if signal_pin is not None:
            signal = "I2C_SDA" if index % 4 == 0 else "RS485_A" if index % 4 == 1 else "EOLR_ADC" if index % 4 == 2 else "AUX_SIG"
            grouped[signal].append(f"{item.ref}.{signal_pin}")
    return [NetIR(name, pins) for name, pins in sorted(grouped.items()) if len(pins) >= 2]


def _holes(width: float, height: float) -> list[MechanicalHoleSpec]:
    return [MechanicalHoleSpec(f"H{i}", x, y) for i, (x, y) in enumerate(((3, 3), (width - 3, 3), (width - 3, height - 3), (3, height - 3)), 1)]


def _keepout(width: float, height: float) -> list[KeepoutSpec]:
    return [KeepoutSpec("RF_ANTENNA_KEEP_OUT", [(width - 18, height - 8), (width - 1, height - 8), (width - 1, height - 1), (width - 18, height - 1)], reason="ESP32 2.4GHz antenna")]


def _points(prefix: str, width: float) -> list[TestPointSpec]:
    values = [("3V3", "3.3V"), ("GND", "0V"), ("VREF_1V32", "1.32V"), ("EOLR_ADC", "1.345V"), ("RS485_A", "1.65V"), ("VBUS", "5V")]
    return [TestPointSpec(f"TP_{prefix}{i}", net, min(width - 3, 4 + i * 5), 5, voltage) for i, (net, voltage) in enumerate(values, 1)]


def _make_board(name: str, prefix: str, width: float, height: float, catalog_ids: list[str]) -> BoardIR:
    components = _board_components(prefix, width, height, catalog_ids)
    return BoardIR(name, width, height, components=components, nets=_nets(components),
        zones=[FunctionalZoneIR("POWER", 2, 2, width * 0.28, height * 0.35, "VBUS"), FunctionalZoneIR("SENSE", width * 0.34, 2, width * 0.3, height * 0.55, "3V3"), FunctionalZoneIR("RF", width * 0.72, height * 0.68, width * 0.22, height * 0.2, "3V3")],
        test_points=_points(prefix, width), holes=_holes(width, height), keepouts=_keepout(width, height))


def build_care_mesh_pro() -> FamilyDesignIR:
    basic = ["res_10k_basic", "res_4k7_basic", "res_1k_basic", "res_2k2_basic", "res_3k3_basic", "res_22k_basic", "res_100_basic", "res_120_basic", "res_330_basic", "cap_100nf_basic", "cap_22uf_basic", "led_red_0603", "led_green_0603", "led_amber_0603", "led_white_0603", "nmos_ao3400a", "diode_1n4148w", "pmos_ao3401a", "opamp_mcp6002", "rs485_sp3485", "charger_tp4056", "diode_ss14", "ldo_xc6206_3v3"]
    board1_ids = ["usb_c_16p", "pptc_500ma_0805", "esd_srv05_4", "charger_tp4056", "conn_xh_2p", "diode_ss14", "pmos_ao3401a", "ldo_me6211_3v3", "mcu_esp32_wroom_32u", "jack_ct_3p5mm", "opamp_mcp6002", "rs485_sp3485", "conn_xh_3p", "conn_xh_4p", "buzzer_2k7_smd", "sw_tactile_smd", "mmwave_presence", "water_leak", *basic[:25]]
    board2_ids = ["conn_xh_2p", "ldo_me6211_3v3", "temp_hum_sht30", "mcu_esp32_wroom_32u", "mmwave_presence", "door_contact", "water_leak", "conn_xh_4p", "sw_tactile_smd", "pmos_ao3401a", *basic[1:18]]
    board3_ids = ["conn_xh_2p", "diode_ss14", "pmos_ao3401a", "mcu_esp32_wroom_32u", "buzzer_2k7_smd", "conn_xh_3p", "conn_xh_4p", "sw_tactile_smd", "nmos_ao3400a", *basic[:22]]
    board1 = _make_board("CareCore-Hub", "H", 85.0, 60.0, board1_ids)
    board2 = _make_board("CareSentinel-Wet", "W", 55.0, 42.0, board2_ids)
    board3 = _make_board("CarePager-Mate", "P", 60.0, 45.0, board3_ids)
    panel = PanelIR("CareCore-Overlay", 85.0, 60.0, ["ACK", "SOS", "STATUS", "POWER", "WATER"])
    links = [HarnessLinkSpec("RS485_CORE_PAGER", board1.name, board3.name, ["A", "B", "GND"], True), HarnessLinkSpec("RS485_CORE_WET", board1.name, board2.name, ["A", "B", "GND"], True), HarnessLinkSpec("EOLR_SUPERVISION_1", board1.name, board2.name, ["EOLR1", "GND"], True), HarnessLinkSpec("EOLR_SUPERVISION_2", board1.name, board3.name, ["EOLR2", "GND"], True), HarnessLinkSpec("SCT013_CT", board1.name, board2.name, ["CT_HI", "CT_LO", "GND"], True)]
    return FamilyDesignIR("CareMesh Pro", [board1, board2, board3], panel, links)

