"""One pin-level source for board IR and standalone subcircuit projections."""
from ._circuit import Circuit
from .analog_afe import add_analog
from .peripherals_and_bus import add_hub, add_pager, add_rs485, add_wet
from .power_ups import add_power


_BOARDS = {
    "CareCore-Hub": (85, 60, add_hub),
    "CareSentinel-Wet": (55, 42, add_wet),
    "CarePager-Mate": (60, 55, add_pager),
}


def compose(board: str, ldo: str = "ldo_me6211_3v3") -> Circuit:
    aliases = {f"Board{index}": name for index, name in enumerate(_BOARDS, 1)}
    name = aliases.get(board, board)
    width, height, interfaces = _BOARDS[name]
    c = Circuit(name, width, height)
    c.append_block("power", add_power, ldo)
    if name != "CareSentinel-Wet":
        c.append_block("interfaces", add_rs485)
    if name == "CareCore-Hub":
        c.append_block("analog", add_analog)
    c.append_block("interfaces", interfaces)
    return c
