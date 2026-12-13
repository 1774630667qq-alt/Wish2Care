"""Pin-level CareMesh Pro family contract with real package envelopes."""
from __future__ import annotations

from collections import Counter, defaultdict

from ..catalog import CATALOG
from ..ir import (BoardIR, ComponentInstanceIR, FamilyDesignIR, FunctionalZoneIR,
                  HarnessLinkSpec, KeepoutSpec, MechanicalHoleSpec, NetIR, PanelIR,
                  TestPointSpec)
from ..z3_architect import DEFAULT_FAMILY_REQUIREMENTS, solve_architecture


class _Circuit:
    """Declare each part together with its pad-to-net mapping, in symbol pin order."""

    def __init__(self, name, width, height):
        holes = [MechanicalHoleSpec(f"MH{i}", x, y) for i, (x, y) in enumerate(
            ((3, 3), (width - 3, 3), (width - 3, height - 3), (3, height - 3)), 1)]
        keepout = KeepoutSpec("RF_ANTENNA_KEEP_OUT", [(width - 18, height - 8),
                              (width - 1, height - 8), (width - 1, height - 1),
                              (width - 18, height - 1)], reason="ESP32 antenna")
        self.board = BoardIR(name, width, height, holes=holes, keepouts=[keepout])
        self.counts = Counter()
        self.connections = defaultdict(list)

    def add(self, prefix, part, *ordered_nets, pins=None):
        self.counts[prefix] += 1
        ref = f"{prefix}{self.counts[prefix]}"
        record = CATALOG[part]
        w, h = record["body_width_mm"] / 2, record["body_height_mm"] / 2
        index = len(self.board.components)
        x = 5 + index % 5 * (self.board.width_mm - 10) / 5
        y = min(self.board.height_mm - 3, 5 + index // 5 * 4)
        self.board.components.append(ComponentInstanceIR(ref, part, x, y,
            courtyard=[(-w, -h), (w, -h), (w, h), (-w, h)]))
        mapping = pins if pins is not None else dict(enumerate(ordered_nets, 1))
        for pin, net in mapping.items():
            if net is not None:
                self.connections[net].append(f"{ref}.{pin}")

    def resistor(self, value, first, second):
        self.add("R", f"res_{value}_basic", first, second)

    def cap(self, value, rail):
        self.add("C", f"cap_{value}_basic", rail, "GND")

    def led(self, color, gpio):
        anode = gpio + "_ANODE"
        self.resistor("330", gpio, anode)
        self.add("LED", f"led_{color}_0603", anode, "GND")

    def low_side_load(self, part, gpio, drain):
        self.add("BZ" if part.startswith("buzzer") else "J", part, "3V3", drain)
        self.add("Q", "nmos_ao3400a", gpio, "GND", drain)
        self.resistor("100k", gpio, "GND")
        self.add("D", "diode_1n4148w", "3V3", drain)

    def usb(self, fused):
        self.add("J", "usb_c_16p", pins={"A1": "GND", "A12": "GND", "0": "GND",
                 "A4": "VBUS", "A9": "VBUS", "A5": "CC1", "B5": "CC2"})
        for cc in ("CC1", "CC2"):
            self.add("R", "cc_pulldown_5k1", cc, "GND")
        supply = "VBUS_PROT" if fused else "VBUS"
        if fused:
            self.add("F", "pptc_500ma_0805", "VBUS", supply)
            self.add("D", "tvs_5v_smaj", "GND", supply)
        self.add("D", "diode_ss14", "VSYS", supply)
        self.add("Q", "pmos_ao3401a", "OR_GATE", "VBAT", "VSYS")
        self.resistor("1k", supply, "OR_GATE")
        self.resistor("100k", "OR_GATE", "GND")
        self.resistor("15k", supply, "VBUS_SENSE_ADC")
        self.resistor("10k", "VBUS_SENSE_ADC", "GND")

    def logic(self, supply, button):
        self.add("J", "conn_xh_2p", "VBAT", "GND")
        self.add("U", "ldo_me6211_3v3", supply, "GND", supply, None, "3V3")
        self.cap("22uf", supply)
        if supply == "VSYS":
            self.cap("22uf", supply)
        self.cap("22uf", "3V3")
        self.resistor("10k", "3V3", "EN")
        self.cap("100nf", "EN")
        self.resistor("10k", "3V3", button)
        self.cap("100nf", button)
        self.add("SW", "sw_tactile_smd", button, button, "GND", "GND")
        result = solve_architecture(DEFAULT_FAMILY_REQUIREMENTS[self.board.name])
        if result["status"] != "sat":
            raise ValueError(f"{self.board.name}: GPIO assignment failed")
        pins = {p: role for role, p in result["gpio_to_symbol_pin"].items()}
        pins.update({"1": "GND", "2": "3V3", "3": "EN", "15": "GND", "38": "GND",
                     "39": "GND", "35": "TXD0", "34": "RXD0"})
        self.add("U", "mcu_esp32_wroom_32u", pins=pins)
        self.add("J", "conn_xh_4p", "3V3", "GND", "TXD0", "RXD0")
        # Battery sense has an explicit enable node and a real two-resistor
        # divider.  The switch gate is pulled down so it cannot float.
        self.resistor("100k", "BAT_ADC_EN", "GND")
        # High impedance 100k/100k divider keeps the always-on battery sense
        # leakage at approximately 18.5 µA while preserving the two BOM slots.
        self.resistor("100k", "VBAT", "BAT_ADC")
        self.resistor("100k", "BAT_ADC", "GND")

    def rs485(self):
        self.add("U", "rs485_sp3485", "RS485_RX", "RS485_DE", "RS485_DE", "RS485_TX",
                 "GND", "RS485_A", "RS485_B", "3V3")
        self.cap("100nf", "3V3")
        self.add("J", "conn_xh_3p", "RS485_A", "RS485_B", "GND")
        self.resistor("120", "RS485_A", "RS485_B")

    def finish(self, zones, points):
        self.board.nets = [NetIR(name, pins) for name, pins in self.connections.items()]
        self.board.zones = zones
        self.board.test_points = points
        return self.board


def _core():
    c = _Circuit("CareCore-Hub", 85, 60)
    c.usb(fused=True)
    c.add("U", "charger_tp4056", "GND", "PROG", "GND", "VBUS_PROT", "VBAT",
          None, None, "VBUS_PROT", "GND")
    c.resistor("2k2", "PROG", "GND")
    c.logic("VSYS", "LOCAL_ACK_BTN")
    c.rs485()
    c.add("J", "jack_ct_3p5mm", pins={"1": "VREF_DIV", "4": "CT_SENSE"})
    c.resistor("15k", "3V3", "VREF_DIV")
    c.resistor("10k", "VREF_DIV", "GND")
    c.cap("100nf", "VREF_DIV")
    c.resistor("100", "CT_SENSE", "VREF_DIV")
    c.add("U", "opamp_mcp6002", "CT_HI", "CT_HI", "CT_SENSE", "GND",
          "CT_SENSE", "CT_FB", "CT_LO", "3V3")
    c.cap("100nf", "3V3")
    c.resistor("22k", "CT_LO", "CT_FB")
    c.resistor("3k3", "CT_FB", "VREF_DIV")
    for channel in ("CT_HI", "CT_LO"):
        c.resistor("4k7", channel, channel + "_ADC")
        c.cap("100nf", channel + "_ADC")
    c.add("J", "conn_xh_3p", "EOLR1_ADC", "EOLR2_ADC", "GND")
    for adc in ("EOLR1_ADC", "EOLR2_ADC"):
        c.resistor("10k", "3V3", adc)
        c.resistor("22k", adc, "GND")
    c.add("J", "conn_xh_4p", "3V3", "GND", "I2C_SDA", "I2C_SCL")
    for signal in ("I2C_SDA", "I2C_SCL"):
        c.resistor("4k7", "3V3", signal)
    c.low_side_load("buzzer_2k7_smd", "BUZZER_PWM", "BUZZER_LOW")
    c.low_side_load("conn_xh_2p", "NIGHT_LIGHT_PWM", "NIGHT_LIGHT_LOW")
    c.led("green", "STATUS_LED_G")
    c.led("red", "STATUS_LED_R")
    return c.finish([FunctionalZoneIR("POWER", 2, 2, 22, 30, "VBUS"),
                     FunctionalZoneIR("ANALOG", 30, 2, 24, 30, "3V3"),
                     FunctionalZoneIR("RF", 60, 40, 22, 18, "3V3")],
                    [TestPointSpec("TP_CORE_3V3", "3V3", 10, 5, "3.3V"),
                     TestPointSpec("TP_CORE_VREF", "VREF_DIV", 20, 5, "1.32V")])


def _wet():
    c = _Circuit("CareSentinel-Wet", 55, 42)
    c.logic("VBAT", "TEST_BTN")
    c.add("U", "temp_hum_sht30", "I2C_SDA", "3V3", "GND", "I2C_SCL", "3V3",
          "3V3", "GND", "GND")
    c.cap("100nf", "3V3")
    for signal in ("I2C_SDA", "I2C_SCL"):
        c.resistor("4k7", "3V3", signal)
    c.add("J", "door_contact", "DOOR_CONTACT", "GND")
    c.resistor("10k", "3V3", "DOOR_CONTACT")
    c.add("J", "water_leak", "3V3", "WATER_ADC")
    c.resistor("10k", "WATER_ADC", "GND")
    # The external 5 V radar module shares ground and has a switched return.
    c.add("J", "mmwave_presence", "VBAT", "RADAR_RETURN", "RADAR_OUT", "GND")
    c.add("Q", "nmos_ao3400a", "MMWAVE_PWR_GATE", "GND", "RADAR_RETURN")
    c.resistor("100k", "MMWAVE_PWR_GATE", "GND")
    c.resistor("10k", "RADAR_OUT", "MMWAVE_OUT")
    c.resistor("15k", "MMWAVE_OUT", "GND")
    c.led("green", "STATUS_LED_G")
    return c.finish([FunctionalZoneIR("SENSE", 2, 2, 30, 28, "3V3"),
                     FunctionalZoneIR("RF", 37, 26, 16, 14, "3V3")],
                    [TestPointSpec("TP_WET_3V3", "3V3", 8, 5, "3.3V")])


def _pager():
    c = _Circuit("CarePager-Mate", 60, 55)
    c.usb(fused=False)
    c.logic("VSYS", "ACK_BTN")
    c.rs485()
    c.low_side_load("buzzer_2k7_smd", "BUZZER_PWM", "BUZZER_LOW")
    c.low_side_load("conn_xh_2p", "VIB_DRIVE", "VIB_LOW")
    for color, signal in (("red", "LED_R"), ("green", "LED_G"),
                          ("amber", "LED_A"), ("white", "LED_W")):
        c.led(color, signal)
    return c.finish([FunctionalZoneIR("ALARM", 2, 2, 28, 32, "VSYS"),
                     FunctionalZoneIR("RF", 42, 29, 16, 14, "3V3")],
                    [TestPointSpec("TP_PAGER_3V3", "3V3", 8, 5, "3.3V")])


def build_care_mesh_pro() -> FamilyDesignIR:
    core, wet, pager = _core(), _wet(), _pager()
    panel = PanelIR("CareCore-Overlay", 85.0, 60.0, ["ACK", "SOS", "STATUS", "POWER", "WATER"])
    links = [
        HarnessLinkSpec("RS485_CORE_PAGER", core.name, pager.name, ["RS485_A", "RS485_B", "GND"], True,
                        {"domain": "wired_rs485", "source_order": ["RS485_A", "RS485_B", "GND"], "target_order": ["RS485_A", "RS485_B", "GND"]}),
        HarnessLinkSpec("WET_ESP_NOW_ISOLATION", wet.name, core.name, ["VBAT", "GND", "ESP_NOW"], True,
                        {"domain": "wireless_isolation", "physical_cable": False, "local_connectors": ["J1", "J3", "J4", "J5"]}),
        HarnessLinkSpec("CORE_EXTERNAL_EOLR_SCT013", core.name, core.name,
                        ["EOLR1_ADC", "EOLR2_ADC", "GND", "VREF_DIV", "CT_SENSE"], True,
                        {"domain": "external_safety_loop", "eolr": ["10kΩ", "3.3kΩ"], "sct013": ["VREF_DIV", "CT_SENSE"]}),
    ]
    return FamilyDesignIR("CareMesh Pro", [core, wet, pager], panel, links)
