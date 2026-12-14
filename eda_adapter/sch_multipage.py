"""Nine-page allocation and one explicit native-source compiler for CareMesh Pro."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PAGE_ALLOCATION: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "CareCore-Hub": (
        ("P1_Power_ZeroReset_UPS", ("J1", "R1", "R2", "F1", "D1", "D2", "Q1", "R3", "R4", "R5", "R6", "U1", "R7", "J2", "U2", "C1", "C2", "C3")),
        ("P2_ESP32_Core_Debug", ("U3", "R8", "C4", "R9", "C5", "SW1", "J3", "R10", "R11", "R12")),
        ("P3_DualRange_CT_And_EOLR_AFE", ("J5", "R14", "R15", "C7", "R16", "U5", "C8", "R17", "R18", "R19", "C9", "R20", "C10", "J6", "R21", "R22", "R23", "R24")),
        ("P4_RS485_I2C_Actuators", ("U4", "C6", "J4", "R13", "J7", "R25", "R26", "BZ1", "Q2", "R27", "D3", "J8", "Q3", "R28", "D4", "R29", "LED1", "R30", "LED2")),
    ),
    "CareSentinel-Wet": (
        ("P1_Battery_LDO_ESP32", ("J1", "U1", "C1", "C2", "R1", "C3", "R2", "C4", "SW1", "U2", "J2", "R3", "R4", "R5", "R13", "LED1")),
        ("P2_SHT30_Water_Door_Radar", ("U3", "C5", "R6", "R7", "J3", "R8", "J4", "R9", "J5", "Q1", "R10", "R11", "R12")),
    ),
    "CarePager-Mate": (
        ("P1_USB_UPS_LDO", ("J1", "R1", "R2", "D1", "Q1", "R3", "R4", "R5", "R6", "J2", "U1", "C1", "C2", "C3", "R9", "R10", "R11")),
        ("P2_ESP32_RS485", ("U2", "R7", "C4", "J3", "U3", "C6", "J4", "R12")),
        ("P3_Warble_Vib_QuadLED_ACK", ("SW1", "R8", "C5", "BZ1", "Q2", "R13", "D2", "J5", "Q3", "R14", "D3", "R15", "LED1", "R16", "LED2", "R17", "LED3", "R18", "LED4")),
    ),
}


@dataclass(frozen=True)
class SchematicPage:
    board: str
    name: str
    refs: tuple[str, ...]


def pages() -> tuple[SchematicPage, ...]:
    return tuple(SchematicPage(board, name, refs) for board, entries in PAGE_ALLOCATION.items() for name, refs in entries)



# Internal EasyEDA sheet units, 0.01 inch. All component anchors stay above
# the expanded A4 caption. Coordinates are board-local, not copied from Hub.
_GRID = {
    "P1_Power_ZeroReset_UPS": (
        (195,590),(355,660),(355,535),(500,660),(650,660),(800,660),(985,610),
        (815,535),(985,490),(175,405),(175,300),(405,365),(600,315),(615,440),
        (800,370),(940,425),(1030,425),(975,300)),
    "P2_ESP32_Core_Debug": (
        (555,500),(225,630),(225,480),(885,650),(885,510),(1010,510),
        (960,325),(195,325),(365,415),(365,305)),
    "P3_DualRange_CT_And_EOLR_AFE": (
        (155,610),(325,660),(325,550),(435,550),(565,615),(745,610),
        (900,630),(985,630),(985,520),(720,430),(850,430),(720,300),(850,300),
        (155,360),(315,420),(315,300),(480,420),(480,300)),
    "P4_RS485_I2C_Actuators": (
        (160,625),(315,630),(470,625),(590,620),(800,625),(965,650),(965,535),
        (150,445),(310,435),(185,315),(440,445),(355,315),(540,320),(640,325),
        (540,445),(755,435),(955,440),(755,315),(955,320)),
    "P1_Battery_LDO_ESP32": (
        (160,625),(330,630),(480,635),(580,635),(785,635),(950,635),
        (165,450),(165,315),(320,355),(590,415),(955,345),(370,505),
        (800,460),(800,320),(840,555),(985,560)),
    "P2_SHT30_Water_Door_Radar": (
        (260,605),(445,640),(555,640),(665,640),(905,620),(1020,620),
        (935,360),(785,360),(175,365),(350,370),(475,365),(620,425),(620,305)),
    "P1_USB_UPS_LDO": (
        (190,590),(355,660),(355,535),(530,635),(735,630),(555,520),(725,510),
        (905,650),(905,535),(170,365),(370,365),(510,415),(620,415),(515,300),
        (705,325),(935,420),(935,305)),
    "P2_ESP32_RS485": (
        (540,500),(185,650),(185,480),(960,625),(830,375),(990,370),
        (190,330),(680,330)),
    "P3_Warble_Vib_QuadLED_ACK": (
        (180,610),(340,660),(340,525),(535,630),(660,635),(565,515),(785,630),
        (965,640),(955,495),(805,500),(680,510),
        (185,435),(355,440),(185,315),(355,320),
        (630,435),(805,430),(630,315),(805,310)),
}
_VERTICAL = {
    "P1_Power_ZeroReset_UPS": {"R3", "R4", "R5", "R6"},
    "P2_ESP32_Core_Debug": {"R8", "R9", "R11", "R12"},
    "P3_DualRange_CT_And_EOLR_AFE": {"R14", "R15", "R21", "R22", "R23", "R24"},
    "P4_RS485_I2C_Actuators": {"R25", "R26", "R27", "R28"},
    "P1_Battery_LDO_ESP32": {"R1", "R2", "R4", "R5"},
    "P2_SHT30_Water_Door_Radar": {"R6", "R7", "R11", "R12"},
    "P1_USB_UPS_LDO": {"R3", "R4", "R5", "R6", "R10", "R11"},
    "P2_ESP32_RS485": {"R7"},
    "P3_Warble_Vib_QuadLED_ACK": {"R8", "R13", "R14"},
}


def _safe_positions(refs: tuple[str, ...]) -> dict[str, tuple[int, int]]:
    page = next(p for p in pages() if p.refs == refs)
    return dict(zip(refs, _GRID[page.name], strict=True))


def synthesize_pages(template: Path, destination: Path) -> list[Path]:
    """Compile from complete, board-specific native sources, never a Hub-only clone."""
    from .native_schematic import compile_family
    source = template if template.is_dir() else template.parents[2]
    return compile_family(source, destination, pages(), _safe_positions, _VERTICAL)

def allocation_manifest() -> dict[str, object]:
    return {board: {name: list(refs) for name, refs in entries} for board, entries in PAGE_ALLOCATION.items()}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", type=Path, required=True, help="complete native multi-board project")
    parser.add_argument("--output", type=Path, required=True, help="empty staging tree, never the input project")
    args = parser.parse_args()
    for output in synthesize_pages(args.native, args.output):
        print(output)
