"""Deterministic Wish DSL to :class:`BoardBuildSpec` compiler.

The planner decides whether a wish is safe and reviewable.  This module turns
that reviewed plan into a repeatable low-voltage board specification.  It does
not call a model, open EasyEDA, or write the formal CareNode-Mini project.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from eda_adapter.builder import (
    BOARD_HEIGHT_MM,
    BOARD_WIDTH_MM,
    BoardBuildSpec,
    BodyBBox,
    PcbComponentSpec,
    PcbTraceSpec,
    SchematicComponentSpec,
    spec_to_dict,
)

from .catalog import CATALOG
from .planner import plan_wish


class SynthesisError(ValueError):
    """Raised when a plan cannot be compiled into a safe board specification."""


# ESP32-WROOM-32 module physical pin numbers from the audited 38-pin module.
# The allocator uses GPIO numbers as its public contract and this table is
# only used when emitting schematic endpoint identities.
GPIO_MODULE_PINS = {
    0: "25", 1: "35", 2: "24", 3: "34", 4: "26", 5: "29",
    12: "14", 13: "16", 14: "13", 15: "23", 16: "27", 17: "28",
    18: "30", 19: "31", 21: "33", 22: "36", 23: "37", 25: "10",
    26: "11", 27: "12", 32: "8", 33: "9", 34: "6", 35: "7",
    36: "4", 39: "5",
}

GPIO_INPUT_ONLY = frozenset(range(34, 40))
GPIO_FLASH = frozenset(range(6, 12))
GPIO_STRAPPING = frozenset({0, 2, 5, 12, 15})
GPIO_FORBIDDEN_OUTPUT = GPIO_INPUT_ONLY | GPIO_FLASH

# Stable order is part of the synthesis contract.  These pins avoid the
# module's flash and boot-strapping pins and leave the input-only pins unused.
PIN_CANDIDATES = {
    "i2c": (21, 22, 18, 19, 23, 25, 26, 27, 32, 33),
    "uart": (16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33),
    "input": (27, 26, 25, 13, 14, 16, 17, 18, 19, 21, 22, 23, 32, 33),
    "output": (32, 33, 23, 18, 19, 25, 26, 27, 13, 14, 16, 17, 21, 22),
}


@dataclass(frozen=True)
class PinAssignment:
    name: str
    gpio: int
    direction: str
    function: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "gpio": self.gpio,
            "direction": self.direction,
            "function": self.function,
            "module_pin": GPIO_MODULE_PINS.get(self.gpio),
        }


@dataclass
class SynthesizedDesign:
    """A board specification plus the deterministic metadata it feeds."""

    plan: dict[str, Any]
    board_spec: BoardBuildSpec
    pins: tuple[PinAssignment, ...]

    @property
    def spec(self) -> BoardBuildSpec:
        """Compatibility alias for callers that use ``design.spec``."""
        return self.board_spec

    @property
    def pin_map(self) -> dict[str, int]:
        return {item.name: item.gpio for item in self.pins}

    @property
    def pin_directions(self) -> dict[str, str]:
        return {item.name: item.direction for item in self.pins}

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "wish2care.synthesis/v1",
            "hardware": {
                "mcu": "ESP32-WROOM-32",
                "mcu_lcsc_id": CATALOG["mcu_esp32_wroom_32"]["lcsc_id"],
                "board_outline_mm": [BOARD_WIDTH_MM, BOARD_HEIGHT_MM],
                "version": self.board_spec.hardware_version,
            },
            "validation": self.plan.get("validation", {}),
            "pins": [item.to_dict() for item in self.pins],
            "pin_map": self.pin_map,
            "board_spec": spec_to_dict(self.board_spec),
            "workflows": self.plan.get("workflows", []),
            "revision": self.plan.get("revision"),
        }


class PinAllocator:
    def __init__(self, existing: Iterable[PinAssignment] = ()) -> None:
        self._assignments: dict[str, PinAssignment] = {item.name: item for item in existing}
        self._used = {item.gpio for item in self._assignments.values()}

    def reserve(self, name: str, gpio: int, direction: str, function: str) -> PinAssignment:
        if name in self._assignments:
            old = self._assignments[name]
            if old.gpio != gpio or old.direction != direction:
                raise SynthesisError(f"locked GPIO assignment changed for {name}: {old.gpio} -> {gpio}")
            return old
        self._check(name, gpio, direction)
        item = PinAssignment(name, gpio, direction, function)
        self._assignments[name] = item
        self._used.add(gpio)
        return item

    def allocate(self, name: str, direction: str, function: str, bank: str) -> PinAssignment:
        if name in self._assignments:
            return self._assignments[name]
        for gpio in PIN_CANDIDATES[bank]:
            try:
                return self.reserve(name, gpio, direction, function)
            except SynthesisError:
                continue
        raise SynthesisError(f"no safe GPIO remains for {name} ({direction})")

    def _check(self, name: str, gpio: int, direction: str) -> None:
        if gpio in self._used:
            owner = next(item.name for item in self._assignments.values() if item.gpio == gpio)
            raise SynthesisError(f"GPIO{gpio} is already assigned to {owner}, cannot assign {name}")
        if gpio < 0 or gpio > 39:
            raise SynthesisError(f"GPIO{gpio} is outside ESP32-WROOM-32")
        if direction == "output" and gpio in GPIO_FORBIDDEN_OUTPUT:
            raise SynthesisError(f"GPIO{gpio} cannot be used as an output for {name}")
        if gpio in GPIO_STRAPPING:
            raise SynthesisError(f"GPIO{gpio} is a boot-strapping pin and is reserved")
        if gpio in GPIO_FLASH:
            raise SynthesisError(f"GPIO{gpio} is reserved for internal SPI flash")

    def assignments(self) -> tuple[PinAssignment, ...]:
        return tuple(self._assignments.values())


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SynthesisError(f"cannot read JSON source {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SynthesisError(f"JSON source must be an object: {path}")
    return value


def _load_wish_source(source: Any) -> dict[str, Any]:
    if isinstance(source, dict):
        if source.get("schema", "").startswith("wish2care.plan/"):
            raw = source.get("input")
            if isinstance(raw, dict):
                return dict(raw)
        return dict(source)
    if isinstance(source, Path):
        return _load_wish_source(_read_json(source))
    if isinstance(source, str):
        candidate = Path(source)
        candidates = [candidate] if candidate.suffix.lower() == ".json" else [
            Path("tests/cases") / f"{source}.json",
            Path("artifacts/generated") / source / "plan.json",
        ]
        for path in candidates:
            if path.is_file():
                return _load_wish_source(_read_json(path))
        raise SynthesisError(f"revision source was not found: {source}")
    raise SynthesisError("synthesis input must be a wish dict, plan dict, or JSON path")


def _reference_design(reference: Any) -> SynthesizedDesign | None:
    if reference is None:
        return None
    if isinstance(reference, SynthesizedDesign):
        return reference
    if isinstance(reference, BoardBuildSpec):
        plan = {"validation": {"status": "ready_for_review"}, "workflows": []}
        pins = tuple(PinAssignment(name, gpio, "unknown", "locked") for name, gpio in reference.pin_assignments)
        return SynthesizedDesign(plan, reference, pins)
    raw = _load_wish_source(reference)
    if raw.get("schema", "").startswith("wish2care.synthesis/"):
        raise SynthesisError("a synthesis artifact must be passed as SynthesizedDesign, not JSON metadata")
    return synthesize_wish(raw)


def _component(ref: str, catalog_id: str, x: float, y: float, width: float = 16, height: float = 12) -> SchematicComponentSpec:
    return SchematicComponentSpec(ref, catalog_id, x, y, BodyBBox(x - width / 2, y - height / 2, x + width / 2, y + height / 2))


def _append_unique(items: list[Any], values: Iterable[Any]) -> None:
    seen = {(item.ref, item.catalog_id) for item in items if hasattr(item, "ref")}
    for value in values:
        key = (value.ref, value.catalog_id) if hasattr(value, "ref") else None
        if key is None or key not in seen:
            items.append(value)
            if key is not None:
                seen.add(key)


def _required_pins(features: set[str], allocator: PinAllocator) -> None:
    if "detect_temperature" in features or "detect_humidity" in features:
        allocator.allocate("I2C_SDA", "bidirectional", "SHT30 SDA", "i2c")
        allocator.allocate("I2C_SCL", "output", "SHT30 SCL", "i2c")
    if "detect_presence" in features:
        allocator.allocate("MMWAVE_RX", "input", "mmWave UART RX", "uart")
        allocator.allocate("MMWAVE_TX", "output", "mmWave UART TX", "uart")
    for capability, label in (
        ("detect_water_leak", "WATER_LEAK_IN"),
        ("detect_door", "DOOR_CONTACT_IN"),
        ("emergency_button", "PANIC_BUTTON_IN"),
    ):
        if capability in features:
            allocator.allocate(label, "input", f"{capability} digital input", "input")
    if "local_alarm" in features:
        allocator.allocate("BUZZER_DRV", "output", "buzzer NMOS gate", "output")
    if "night_light" in features:
        allocator.allocate("NIGHT_LIGHT_DRV", "output", "night-light NMOS gate", "output")
    allocator.allocate("STATUS_LED_DRV", "output", "status LED control", "output")


def _feature_parts(features: set[str]) -> tuple[list[tuple[str, str, float, float]], list[tuple[str, str, float, float]]]:
    """Return schematic and PCB part tuples in stable reference order."""
    parts = [
        ("U1", "mcu_esp32_wroom_32", 560, 420),
        ("J1", "usb_c_input", 180, 420),
        ("R1", "cc_pulldown_5k1", 300, 320),
        ("R2", "cc_pulldown_5k1", 300, 520),
        ("U2", "reg_3v3", 390, 420),
        ("C1", "cap_10uf_basic", 180, 190),
        ("C2", "cap_100nf_basic", 300, 190),
        ("C3", "cap_10uf_basic", 420, 190),
        ("C4", "cap_100nf_basic", 540, 190),
        ("R9", "res_10k_basic", 400, 620),
        ("C8", "cap_1uf_basic", 400, 740),
        ("R8", "res_1k_basic", 700, 470),
        ("D1", "status_led", 820, 500),
    ]
    if "detect_presence" in features:
        parts.append(("J2", "mmwave_presence", 900, 240))
    if "detect_temperature" in features or "detect_humidity" in features:
        parts.extend((("U3", "temp_humidity", 760, 270), ("R12", "res_4k7_basic", 540, 90),
                      ("R13", "res_4k7_basic", 670, 90), ("C9", "cap_100nf_basic", 800, 90)))
    if "detect_water_leak" in features:
        parts.extend((("J3", "water_leak", 940, 360), ("R3", "res_4k7_basic", 820, 340), ("C5", "cap_100nf_basic", 820, 410)))
    if "detect_door" in features:
        # Keep C6 away from the status LED at (820, 500).  Sharing that
        # coordinate makes the generated GND and DOOR_SENSE stubs touch.
        # Keep the door filter above the status LED.  At y=500 the capacitor
        # pin stub shares the LED's horizontal pin corridor and merges
        # DOOR_SENSE with LED_A in the real schematic canvas.
        parts.extend((("J4", "door_contact", 940, 460), ("R4", "res_4k7_basic", 820, 450), ("C6", "cap_100nf_basic", 860, 380)))
    if "emergency_button" in features:
        parts.extend((("J5", "panic_button", 940, 560), ("R5", "res_4k7_basic", 820, 530), ("C7", "cap_100nf_basic", 820, 630)))
    if "local_alarm" in features:
        parts.extend((("BZ1", "buzzer", 780, 560), ("Q1", "nmos_2n7002", 640, 560), ("R6", "res_10k_basic", 570, 520), ("D2", "diode_1n4148w", 920, 560)))
    if "night_light" in features:
        parts.extend((("J6", "night_light", 940, 680), ("Q2", "nmos_2n7002", 640, 680), ("R7", "res_10k_basic", 570, 640), ("D3", "diode_1n4148w", 860, 680)))
    if "local_alarm" in features:
        parts.append(("R10", "res_1k_basic", 440, 560))
    if "night_light" in features:
        parts.append(("R11", "res_1k_basic", 440, 680))

    pcb = [
        ("U1", "mcu_esp32_wroom_32", 17, 29),
        ("J1", "usb_c_input", 5.3, 10),
        ("R1", "cc_pulldown_5k1", 8, 4),
        ("R2", "cc_pulldown_5k1", 9, 16),
        ("U2", "reg_3v3", 15, 11),
        ("C1", "cap_10uf_basic", 12, 5),
        ("C2", "cap_100nf_basic", 13, 17),
        ("C3", "cap_10uf_basic", 24, 12),
        ("C4", "cap_100nf_basic", 17, 18),
        ("R9", "res_10k_basic", 21, 16), ("C8", "cap_1uf_basic", 25, 16),
        ("R8", "res_1k_basic", 29, 33),
        ("D1", "status_led", 30, 37),
    ]
    if "detect_presence" in features:
        pcb.append(("J2", "mmwave_presence", 51, 7))
    if "detect_temperature" in features or "detect_humidity" in features:
        # Leave at least a few millimetres between the DFN-8 sensor and the
        # 0603 pull-ups.  The previous diagonal placement put R13_2 next to
        # the sensor's exposed/ground pad in the real PCB DRC.
        pcb.extend((("U3", "temp_humidity", 34, 8), ("R12", "res_4k7_basic", 29, 5),
                    ("R13", "res_4k7_basic", 29, 12), ("C9", "cap_100nf_basic", 40, 8)))
    if "detect_water_leak" in features:
        # Keep the complete water-sensor island in the middle-right expansion
        # area.  The mmWave UART route leaves J2 at the lower-right edge and
        # crosses the middle of the board, so the island stays clear of the
        # locked RF corridor as far as the current footprint geometry allows.
        # Keep the connector and filter pads clear of the base-board ground
        # corridor and leave a full footprint gap between J3 and C5.
        pcb.extend((("J3", "water_leak", 44, 20), ("R3", "res_4k7_basic", 48, 20), ("C5", "cap_100nf_basic", 50, 25)))
    if "detect_door" in features:
        # XH-2P's lower mounting pad extends below the component centre.
        # y=8mm keeps both mounting pads outside the board-outline clearance.
        pcb.extend((("J4", "door_contact", 36, 8), ("R4", "res_4k7_basic", 34, 13), ("C6", "cap_100nf_basic", 38, 12)))
    if "emergency_button" in features:
        pcb.extend((("J5", "panic_button", 54, 23), ("R5", "res_4k7_basic", 46, 20), ("C7", "cap_100nf_basic", 46, 24)))
    if "local_alarm" in features:
        pcb.extend((("BZ1", "buzzer", 35, 29), ("Q1", "nmos_2n7002", 33, 20), ("R6", "res_10k_basic", 29, 20), ("D2", "diode_1n4148w", 39, 21)))
    if "night_light" in features:
        pcb.extend((("J6", "night_light", 54, 35), ("Q2", "nmos_2n7002", 44, 32), ("R7", "res_10k_basic", 43, 28), ("D3", "diode_1n4148w", 46, 36)))
    if "local_alarm" in features:
        pcb.append(("R10", "res_1k_basic", 30, 24))
    if "night_light" in features:
        pcb.append(("R11", "res_1k_basic", 40, 37))
    return parts, pcb


def _base_connections(features: set[str], pins: Mapping[str, int]) -> list[tuple[str, tuple[tuple[str, str], ...]]]:
    def mcu(role: str) -> tuple[str, str]:
        try:
            return "U1", GPIO_MODULE_PINS[pins[role]]
        except KeyError as exc:
            raise SynthesisError(f"missing GPIO module pin for {role}") from exc

    conns: list[tuple[str, tuple[tuple[str, str], ...]]] = [
        ("VBUS", (("J1", "A4"), ("J1", "A9"), ("U2", "3"), ("C1", "1"), ("C2", "1"))),
        ("GND", (("J1", "A1"), ("J1", "A12"), ("J1", "0"), ("U1", "1"), ("U1", "15"),
                 ("U1", "38"), ("U1", "39"), ("U2", "1"), ("C1", "2"), ("C2", "2"),
                 ("C3", "2"), ("C4", "2"), ("C8", "2"), ("D1", "2"), ("R1", "2"), ("R2", "2"))),
        ("3V3", (("U1", "2"), ("U2", "2"), ("U2", "4"), ("C3", "1"), ("C4", "1"), ("R9", "1"))),
        ("MCU_EN", (("U1", "3"), ("R9", "2"), ("C8", "1"))),
        ("CC1", (("J1", "A5"), ("R1", "1"))),
        ("CC2", (("J1", "B5"), ("R2", "1"))),
        ("STATUS_LED", (mcu("STATUS_LED_DRV"), ("R8", "1"))),
        ("LED_A", (("R8", "2"), ("D1", "1"))),
    ]
    if "detect_presence" in features:
        conns.extend((("VBUS", (("J2", "1"),)), ("GND", (("J2", "2"),)), ("MMWAVE_TX", (("J2", "3"), mcu("MMWAVE_RX"))), ("MMWAVE_RX", (("J2", "4"), mcu("MMWAVE_TX")))))
    if "detect_temperature" in features or "detect_humidity" in features:
        conns.extend((("3V3", (("U3", "5"), ("R12", "1"), ("R13", "1"), ("C9", "1"))),
                      ("GND", (("U3", "2"), ("U3", "7"), ("U3", "8"), ("U3", "9"), ("C9", "2"))),
                      ("I2C_SDA", (("U3", "1"), ("R12", "2"), mcu("I2C_SDA"))),
                      ("I2C_SCL", (("U3", "4"), ("R13", "2"), mcu("I2C_SCL")))))
    for capability, ref, role in (("detect_water_leak", "J3", "WATER_LEAK_IN"), ("detect_door", "J4", "DOOR_CONTACT_IN"), ("emergency_button", "J5", "PANIC_BUTTON_IN")):
        if capability in features:
            resistor = {"J3": "R3", "J4": "R4", "J5": "R5"}[ref]
            capacitor = {"J3": "C5", "J4": "C6", "J5": "C7"}[ref]
            net = {"J3": "WATER_SENSE", "J4": "DOOR_SENSE", "J5": "PANIC_SENSE"}[ref]
            conns.extend((("3V3", ((resistor, "1"),)), (net, ((ref, "2"), (resistor, "2"), (capacitor, "1"), mcu(role))), ("GND", ((ref, "1"), (capacitor, "2")))))
    if "local_alarm" in features:
        conns.extend((("3V3", (("BZ1", "1"), ("D2", "1"))), ("BUZZER_SW", (("BZ1", "2"), ("Q1", "3"), ("D2", "2"))),
                      ("BUZZER_DRV", (mcu("BUZZER_DRV"), ("R10", "1"))), ("BUZZER_GATE", (("R10", "2"), ("R6", "1"), ("Q1", "1"))), ("GND", (("Q1", "2"), ("R6", "2")))))
    if "night_light" in features:
        conns.extend((("VBUS", (("J6", "1"), ("D3", "1"))), ("NIGHT_LIGHT_SW", (("J6", "2"), ("Q2", "3"), ("D3", "2"))),
                      ("NIGHT_LIGHT_DRV", (mcu("NIGHT_LIGHT_DRV"), ("R11", "1"))), ("NIGHT_LIGHT_GATE", (("R11", "2"), ("R7", "1"), ("Q2", "1"))), ("GND", (("Q2", "2"), ("R7", "2")))))
    return conns


def _merge_connections(*groups: Iterable[tuple[str, tuple[tuple[str, str], ...]]]) -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    merged: dict[str, list[tuple[str, str]]] = {}
    for group in groups:
        for net, endpoints in group:
            target = merged.setdefault(net, [])
            for endpoint in endpoints:
                if endpoint not in target:
                    target.append(endpoint)
    return tuple((net, tuple(endpoints)) for net, endpoints in merged.items())


def _compile_board(plan: dict[str, Any], baseline: SynthesizedDesign | None = None) -> SynthesizedDesign:
    features = set(plan.get("input", {}).get("capabilities", []))
    allocator = PinAllocator(baseline.pins if baseline else ())
    _required_pins(features | (set(baseline.plan.get("input", {}).get("capabilities", [])) if baseline else set()), allocator)
    pins = allocator.assignments()
    pin_map = {item.name: item.gpio for item in pins}
    schematic_parts, pcb_parts = _feature_parts(features)
    if baseline:
        base_sch = list(baseline.board_spec.schematic_components)
        base_pcb = list(baseline.board_spec.pcb_components)
        _append_unique(schematic_parts, ((item.ref, item.catalog_id, item.x, item.y) for item in []))
        current_sch = [_component(ref, cid, x, y) for ref, cid, x, y in schematic_parts]
        current_pcb = [PcbComponentSpec(ref, cid, x, y, locked=False) for ref, cid, x, y in pcb_parts]
        by_ref_sch = {item.ref: item for item in current_sch}
        by_ref_pcb = {item.ref: item for item in current_pcb}
        for item in base_sch:
            by_ref_sch[item.ref] = item
        for item in base_pcb:
            by_ref_pcb[item.ref] = item
        schematic_components = tuple(by_ref_sch.values())
        pcb_components = tuple(by_ref_pcb.values())
        project_name = baseline.board_spec.project_name
        board_name = baseline.board_spec.board_name
        base_traces = list(baseline.board_spec.pcb_traces)
        locked_refs = baseline.board_spec.locked_refs
        locked_trace_nets = baseline.board_spec.locked_trace_nets
    else:
        schematic_components = tuple(_component(ref, cid, x, y) for ref, cid, x, y in schematic_parts)
        pcb_components = tuple(PcbComponentSpec(ref, cid, x, y) for ref, cid, x, y in pcb_parts)
        project_name = f"Wish2Care CareNode-Mini Staging - {plan.get('project', 'care_node_mini')}"
        board_name = "Board1"
        base_traces = []
        locked_refs = tuple(item.ref for item in pcb_components)
        locked_trace_nets = ("VBUS", "GND", "3V3")

    trace_candidates = [
        PcbTraceSpec("VBUS", (3.0, 18.0), (16.0, 18.0), 24),
        PcbTraceSpec("GND", (3.0, 22.0), (16.0, 22.0), 10),
        PcbTraceSpec("3V3", (20.0, 18.0), (31.0, 18.0), 24),
    ]
    if baseline:
        existing_nets = {trace.net for trace in base_traces}
        traces = base_traces + [trace for trace in trace_candidates if trace.net not in existing_nets]
    else:
        traces = trace_candidates
    connections = _merge_connections(_base_connections(features, pin_map))
    if baseline:
        connections = list(_merge_connections(baseline.board_spec.schematic_connections, connections))
    spec = BoardBuildSpec(
        project_name=project_name,
        board_name=board_name,
        board_width_mm=BOARD_WIDTH_MM,
        board_height_mm=BOARD_HEIGHT_MM,
        schematic_components=tuple(schematic_components),
        pcb_components=tuple(pcb_components),
        pcb_traces=tuple(traces),
        locked_refs=tuple(locked_refs),
        locked_trace_nets=tuple(locked_trace_nets),
        pin_assignments=tuple((item.name, item.gpio) for item in pins),
        schematic_connections=tuple(connections),
    )
    spec.validate()
    return SynthesizedDesign(plan, spec, pins)


def synthesize_plan(plan: Mapping[str, Any], revision_of: Any = None) -> SynthesizedDesign:
    """Compile an already generated planner result."""
    document = dict(plan)
    validation = document.get("validation", {})
    if validation.get("status") == "blocked":
        raise SynthesisError("blocked plan cannot be synthesized")
    baseline = _reference_design(revision_of) if revision_of is not None else None
    return _compile_board(document, baseline)


def synthesize_wish(source: Any, revision_of: Any = None) -> SynthesizedDesign:
    """Plan and compile a wish DSL document, preserving an optional baseline."""
    raw = _load_wish_source(source)
    explicit_baseline = revision_of
    if explicit_baseline is None and raw.get("revision_of") is not None:
        explicit_baseline = raw.get("revision_of")
    baseline = _reference_design(explicit_baseline) if explicit_baseline is not None else None
    plan = plan_wish(raw)
    return synthesize_plan(plan, baseline)


def write_synthesis_artifacts(design: SynthesizedDesign, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "plan.json").write_text(json.dumps(design.plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "workflows.json").write_text(json.dumps(design.plan.get("workflows", []), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "spec.json").write_text(json.dumps(spec_to_dict(design.board_spec), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "pin-map.json").write_text(json.dumps([item.to_dict() for item in design.pins], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "synthesis.json").write_text(json.dumps(design.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    bom = [{"ref": item.ref, "catalog_id": item.catalog_id, **CATALOG[item.catalog_id]} for item in design.board_spec.pcb_components]
    (output / "bom.json").write_text(json.dumps(bom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# Friendly aliases for callers from earlier prototypes.
compile_wish = synthesize_wish
board_spec_from_plan = synthesize_plan

