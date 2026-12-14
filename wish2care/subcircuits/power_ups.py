"""Power and MCU rail primitives shared by standalone views and the family."""
from ..ir import FunctionalZoneIR
from ..z3_architect import DEFAULT_FAMILY_REQUIREMENTS, solve_architecture
from ._circuit import Circuit, SubcircuitIR


def usb(c: Circuit, fused):
    c.add("J", "usb_c_16p", pins={"A1": "GND", "A12": "GND", "0": "GND",
             "A4": "VBUS", "A9": "VBUS", "A5": "CC1", "B5": "CC2"})
    for cc in ("CC1", "CC2"):
        c.add("R", "cc_pulldown_5k1", cc, "GND")
    supply = "VBUS_PROT" if fused else "VBUS"
    if fused:
        c.add("F", "pptc_500ma_0805", "VBUS", supply)
        c.add("D", "tvs_5v_smaj", "GND", supply)
    c.add("D", "diode_ss14", "VSYS", supply)
    c.add("Q", "pmos_ao3401a", "OR_GATE", "VBAT", "VSYS")
    c.resistor("1k", supply, "OR_GATE")
    c.resistor("100k", "OR_GATE", "GND")
    c.resistor("15k", supply, "VBUS_SENSE_ADC")
    c.resistor("10k", "VBUS_SENSE_ADC", "GND")


def logic(c: Circuit, supply, button, ldo):
    c.add("J", "conn_xh_2p", "VBAT", "GND")
    if ldo not in {"ldo_me6211_3v3", "ldo_tlv75733_1a"}:
        raise ValueError(f"{ldo} is not a pin-compatible five-pin regulator")
    c.add("U", ldo, supply, "GND", supply, None, "3V3")
    c.cap("22uf", supply)
    if supply == "VSYS":
        c.cap("22uf", supply)
    c.cap("22uf", "3V3")
    c.resistor("10k", "3V3", "EN")
    c.cap("100nf", "EN")
    c.resistor("10k", "3V3", button)
    c.cap("100nf", button)
    c.add("SW", "sw_tactile_smd", button, button, "GND", "GND")
    result = solve_architecture(DEFAULT_FAMILY_REQUIREMENTS[c.board.name])
    if result["status"] != "sat":
        raise ValueError(f"{c.board.name}: GPIO assignment failed")
    pins = {p: role for role, p in result["gpio_to_symbol_pin"].items()}
    pins.update({"1": "GND", "2": "3V3", "3": "EN", "15": "GND", "38": "GND",
                 "39": "GND", "35": "TXD0", "34": "RXD0"})
    c.add("U", "mcu_esp32_wroom_32u", pins=pins)
    c.add("J", "conn_xh_4p", "3V3", "GND", "TXD0", "RXD0")
    # Reserved GPIO pull-down; the divider is always connected, not switched.
    c.resistor("100k", "BAT_ADC_EN", "GND")
    # High impedance 100k/100k divider keeps the always-on battery sense
    # leakage at approximately 18.5 µA while preserving the two BOM slots.
    c.resistor("100k", "VBAT", "BAT_ADC")
    c.resistor("100k", "BAT_ADC", "GND")


def add_power(c: Circuit, ldo: str) -> None:
    if c.board.name == "CareCore-Hub":
        usb(c, fused=True)
        c.add("U", "charger_tp4056", "GND", "PROG", "GND", "VBUS_PROT", "VBAT",
              None, None, "VBUS_PROT", "GND")
        c.resistor("2k2", "PROG", "GND")
        logic(c, "VSYS", "LOCAL_ACK_BTN", ldo)
    elif c.board.name == "CareSentinel-Wet":
        logic(c, "VBAT", "TEST_BTN", ldo)
    else:
        usb(c, fused=False)
        logic(c, "VSYS", "ACK_BTN", ldo)


def power_ups(*, board: str = "Board1", ldo: str = "ldo_me6211_3v3",
              page_id: str = "P1", block_id: str = "POWER_UPS") -> SubcircuitIR:
    from .family import compose
    c = compose(board, ldo)
    rail = "VBAT" if c.board.name == "CareSentinel-Wet" else "VBUS"
    return c.view("power", "usb-lipo-zero-reset-ups", FunctionalZoneIR("POWER", 0, 0, 20, 8, rail),
                  page_id=page_id, block_id=block_id, block_title="Power, MCU and battery sense",
                  bat_adc_leakage_ua=18.5,
                  **({"r_prog_ohm": 2200} if c.board.name == "CareCore-Hub" else {}))
