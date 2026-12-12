"""Declarative, repeatable construction plans for the temporary 007 EDA probe.

The Python side owns the specification, geometry checks, and ECO lock comparison.
EasyEDA mutations are emitted as small JavaScript programs and sent through the
existing Bridge session. The module never opens or edits the formal project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import csv
import io
import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from wish2care.catalog import CATALOG

from .bridge import BridgeError, EdaSession

MM_TO_MIL = 39.37007874015748
SCH_UNIT_PER_MM = 3.937007874015748
BOARD_WIDTH_MM = 60.0
BOARD_HEIGHT_MM = 40.0
TEMPORARY_PROJECT_PREFIX = "Wish2Care 007 Builder ECO Probe"


class BuilderError(ValueError):
    """Raised when a declarative build specification is unsafe or invalid."""


@dataclass(frozen=True)
class BodyBBox:
    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        if self.left > self.right or self.top > self.bottom:
            raise BuilderError("bodyBBox coordinates must be ordered")


@dataclass(frozen=True)
class SchematicComponentSpec:
    ref: str
    catalog_id: str
    x: float
    y: float
    body_bbox: BodyBBox
    rotation: int = 0


@dataclass(frozen=True)
class SchematicWireSpec:
    net: str
    points: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise BuilderError(f"wire {self.net!r} needs at least two points")
        for start, end in zip(self.points, self.points[1:]):
            if start[0] != end[0] and start[1] != end[1]:
                raise BuilderError(f"wire {self.net!r} contains a diagonal segment")


@dataclass(frozen=True)
class PcbComponentSpec:
    ref: str
    catalog_id: str
    x_mm: float
    y_mm: float
    rotation: int = 0
    locked: bool = True
    layer: str = "EPCB_LayerId.TOP"

    @property
    def x_mil(self) -> float:
        return self.x_mm * MM_TO_MIL

    @property
    def y_mil(self) -> float:
        return self.y_mm * MM_TO_MIL


@dataclass(frozen=True)
class PcbTraceSpec:
    net: str
    start_mm: tuple[float, float]
    end_mm: tuple[float, float]
    width_mil: float
    locked: bool = True
    layer: str = "EPCB_LayerId.TOP"

    @property
    def start_mil(self) -> tuple[float, float]:
        return tuple(value * MM_TO_MIL for value in self.start_mm)

    @property
    def end_mil(self) -> tuple[float, float]:
        return tuple(value * MM_TO_MIL for value in self.end_mm)


@dataclass(frozen=True)
class BoardBuildSpec:
    project_name: str
    board_name: str
    board_width_mm: float = BOARD_WIDTH_MM
    board_height_mm: float = BOARD_HEIGHT_MM
    schematic_components: tuple[SchematicComponentSpec, ...] = ()
    schematic_wires: tuple[SchematicWireSpec, ...] = ()
    pcb_components: tuple[PcbComponentSpec, ...] = ()
    pcb_traces: tuple[PcbTraceSpec, ...] = ()
    locked_refs: tuple[str, ...] = ()
    locked_trace_nets: tuple[str, ...] = ()
    # Optional deterministic MCU pin map emitted by the Wish synthesizer.
    # The builder carries it as metadata so firmware generation can consume
    # the exact same contract without changing the EDA geometry API.
    pin_assignments: tuple[tuple[str, int], ...] = ()
    hardware_version: str = "care-node-mini-staging-v0.3"
    # Runtime pin identities are the source of truth for schematic wiring.
    # Each item is ``(net, ((ref, pin_number), ...))``.
    schematic_connections: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()
    # Family staging boards use their IR-defined outlines.  The historical
    # 007 builder keeps its 60x40mm lock unless this explicit opt-in is set.
    allow_custom_outline: bool = False

    def validate(self) -> None:
        normalized_name = "".join(char for char in self.project_name.lower() if char.isalnum())
        if normalized_name == "carenodemini":
            raise BuilderError("formal CareNode-Mini project is behind the human gate")
        if (not self.allow_custom_outline and
                (self.board_width_mm != BOARD_WIDTH_MM or self.board_height_mm != BOARD_HEIGHT_MM)):
            raise BuilderError("007 board outline must remain 60x40mm")
        refs = [item.ref for item in self.pcb_components]
        if len(refs) != len(set(refs)):
            raise BuilderError("PCB designators must be unique")
        for item in (*self.schematic_components, *self.pcb_components):
            catalog_item = CATALOG.get(item.catalog_id)
            if catalog_item is None:
                raise BuilderError(f"unknown catalog item: {item.catalog_id}")
            if not catalog_item.get("lcsc_id"):
                raise BuilderError(f"catalog item {item.catalog_id} has no exact LCSC binding")
        for trace in self.pcb_traces:
            if trace.width_mil < 20 and trace.net in {"VBUS", "3V3"}:
                raise BuilderError(f"power trace {trace.net} must be at least 20mil")
            if trace.width_mil != 10 and trace.net not in {"VBUS", "3V3"}:
                raise BuilderError(f"signal trace {trace.net} must be exactly 10mil")
        assert_schematic_geometry(
            self.schematic_components,
            self.schematic_wires,
            allow_title_block=self.allow_custom_outline,
            compact_symbols=self.allow_custom_outline,
        )
        if any(ref not in refs for ref in self.locked_refs):
            raise BuilderError("locked_refs contains a designator absent from the PCB")
        known_refs = {item.ref for item in self.schematic_components}
        for net, endpoints in self.schematic_connections:
            if not net or len(endpoints) < 1:
                raise BuilderError("schematic connection needs a net and at least one endpoint")
            for ref, pin_number in endpoints:
                if ref not in known_refs or not pin_number:
                    raise BuilderError(f"schematic connection {net!r} references unknown endpoint {ref}:{pin_number}")
        pin_names = [name for name, _pin in self.pin_assignments]
        pin_values = [pin for _name, pin in self.pin_assignments]
        if len(pin_names) != len(set(pin_names)):
            raise BuilderError("pin assignment names must be unique")
        if len(pin_values) != len(set(pin_values)):
            raise BuilderError("GPIO assignments must be conflict-free")
        if any(pin < 0 or pin > 39 for pin in pin_values):
            raise BuilderError("GPIO assignments must use ESP32-WROOM-32 GPIO0..39")

    def locked_snapshot(self) -> dict[str, Any]:
        locked_refs = set(self.locked_refs)
        locked_nets = set(self.locked_trace_nets)
        return {
            "board": [self.board_width_mm, self.board_height_mm],
            "components": {
                item.ref: [item.x_mm, item.y_mm, item.rotation, item.layer]
                for item in self.pcb_components
                if item.ref in locked_refs
            },
            "traces": {
                str(index): [trace.net, trace.start_mm, trace.end_mm, trace.width_mil, trace.layer]
                for index, trace in enumerate(self.pcb_traces)
                if trace.net in locked_nets
            },
        }


def _strictly_inside(value: float, low: float, high: float) -> bool:
    return low < value < high


def _segment_crosses_body(start: tuple[float, float], end: tuple[float, float], bbox: BodyBBox) -> bool:
    if _strictly_inside(start[0], bbox.left, bbox.right) and _strictly_inside(start[1], bbox.top, bbox.bottom):
        return True
    if _strictly_inside(end[0], bbox.left, bbox.right) and _strictly_inside(end[1], bbox.top, bbox.bottom):
        return True
    if start[0] == end[0] and _strictly_inside(start[0], bbox.left, bbox.right):
        low, high = sorted((start[1], end[1]))
        return low < bbox.bottom and high > bbox.top
    if start[1] == end[1] and _strictly_inside(start[1], bbox.top, bbox.bottom):
        low, high = sorted((start[0], end[0]))
        return low < bbox.right and high > bbox.left
    return False


def validate_schematic_geometry(
    components: Iterable[SchematicComponentSpec],
    wires: Iterable[SchematicWireSpec],
    *,
    allow_title_block: bool = False,
    compact_symbols: bool = False,
) -> list[dict[str, Any]]:
    components, wires = tuple(components), tuple(wires)
    violations: list[dict[str, Any]] = []
    envelopes = [(c, schematic_envelope(c, compact_symbols=compact_symbols)) for c in components]
    for index, (component, box) in enumerate(envelopes):
        if not allow_title_block and box.right >= 450 and box.top <= 200:
            violations.append({"ref": component.ref, "rule": "a4_title_block"})
        if box.left < 0 or box.right > 1170 or box.top < 0 or box.bottom > 825:
            violations.append({"ref": component.ref, "rule": "a4_bounds"})
        for other, other_box in envelopes[index + 1:]:
            if (box.left < other_box.right and box.right > other_box.left
                    and box.top < other_box.bottom and box.bottom > other_box.top):
                violations.append({"ref": component.ref, "other": other.ref, "rule": "symbol_envelope_overlap"})
    for component in components:
        for wire in wires:
            for index, (start, end) in enumerate(zip(wire.points, wire.points[1:])):
                if _segment_crosses_body(start, end, component.body_bbox):
                    violations.append({"ref": component.ref, "net": wire.net, "segment": index})
    return violations


def schematic_envelope(component: SchematicComponentSpec, *, compact_symbols: bool = False) -> BodyBBox:
    """Audited symbol/pin/stub clearance, in the A4 y-up coordinate system."""
    body_width = component.body_bbox.right - component.body_bbox.left
    body_height = component.body_bbox.bottom - component.body_bbox.top
    width, height = max(body_width + 60, 140), max(body_height + 60, 80)
    if component.catalog_id == "mcu_esp32_wroom_32":
        width, height = max(width, 180), max(height, 270)
    elif component.catalog_id == "usb_c_input":
        width = max(width, 150)
        height = max(height, 80 if compact_symbols else 230)
    elif not compact_symbols and component.catalog_id in {"temp_humidity", "mmwave_presence"}:
        width, height = max(width, 120), max(height, 100)
    if component.rotation % 180:
        width, height = height, width
    b = component.body_bbox
    return BodyBBox(min(b.left, component.x - width / 2), min(b.top, component.y - height / 2),
                    max(b.right, component.x + width / 2), max(b.bottom, component.y + height / 2))


def assert_schematic_geometry(
    components: Iterable[SchematicComponentSpec],
    wires: Iterable[SchematicWireSpec],
    *,
    allow_title_block: bool = False,
    compact_symbols: bool | None = None,
) -> None:
    if compact_symbols is None:
        compact_symbols = allow_title_block
    violations = validate_schematic_geometry(
        components,
        wires,
        allow_title_block=allow_title_block,
        compact_symbols=compact_symbols,
    )
    if violations:
        raise BuilderError(f"schematic geometry violations: {violations}")


def locked_delta(before: Mapping[str, Any], after: Mapping[str, Any]) -> int:
    """Return the number of changed locked fields between two snapshots."""
    if before == after:
        return 0
    keys = set(before) | set(after)
    delta = 0
    for key in keys:
        left, right = before.get(key), after.get(key)
        if isinstance(left, Mapping) and isinstance(right, Mapping):
            delta += locked_delta(left, right)
        elif left != right:
            delta += 1
    return delta


def compare_locked_layout(before: BoardBuildSpec, after: BoardBuildSpec) -> int:
    before.validate()
    after.validate()
    return locked_delta(before.locked_snapshot(), after.locked_snapshot())


def _component(ref: str, catalog_id: str, x: float, y: float, width: float = 18, height: float = 12) -> SchematicComponentSpec:
    return SchematicComponentSpec(ref, catalog_id, x, y, BodyBBox(x - width / 2, y - height / 2, x + width / 2, y + height / 2))


def baseline_spec(project_name: str = TEMPORARY_PROJECT_PREFIX) -> BoardBuildSpec:
    components = (
        _component("J1", "usb_c_input", 100, 450, 28, 26),
        _component("R1", "cc_pulldown_5k1", 300, 300),
        _component("R2", "cc_pulldown_5k1", 300, 600),
        _component("U1", "reg_3v3", 520, 450, 24, 26),
        _component("C1", "cap_10uf_basic", 720, 300),
        _component("C2", "cap_100nf_basic", 720, 450),
        _component("C3", "cap_10uf_basic", 720, 600),
        _component("C4", "cap_100nf_basic", 900, 300),
        _component("R3", "res_1k_basic", 900, 450),
        _component("D1", "status_led", 1080, 600),
    )
    wires = (
        SchematicWireSpec("CC1", ((360, 280), (400, 280))),
        SchematicWireSpec("CC2", ((360, 520), (400, 520))),
        SchematicWireSpec("VBUS", ((500, 240), (600, 240))),
        SchematicWireSpec("GND", ((500, 560), (600, 560))),
        SchematicWireSpec("3V3", ((700, 240), (800, 240))),
        SchematicWireSpec("LED_A", ((860, 360), (940, 360))),
    )
    pcb_components = (
        PcbComponentSpec("J1", "usb_c_input", 6.0, 20.0),
        PcbComponentSpec("R1", "cc_pulldown_5k1", 10.0, 12.0),
        PcbComponentSpec("R2", "cc_pulldown_5k1", 10.0, 28.0),
        PcbComponentSpec("U1", "reg_3v3", 28.0, 20.0),
        PcbComponentSpec("C1", "cap_10uf_basic", 23.0, 14.0),
        PcbComponentSpec("C2", "cap_100nf_basic", 23.0, 17.0),
        PcbComponentSpec("C3", "cap_10uf_basic", 37.0, 10.0),
        PcbComponentSpec("C4", "cap_100nf_basic", 37.0, 15.0),
        PcbComponentSpec("R3", "res_1k_basic", 43.0, 20.0),
        PcbComponentSpec("D1", "status_led", 50.0, 20.0),
    )
    traces = (
        PcbTraceSpec("VBUS", (3.5, 18.0), (25.0, 18.0), 24),
        PcbTraceSpec("GND", (3.5, 22.0), (25.0, 22.0), 10),
        PcbTraceSpec("3V3", (31.0, 18.0), (38.0, 18.0), 24),
        PcbTraceSpec("LED_A", (31.0, 22.0), (42.0, 22.0), 10),
        PcbTraceSpec("GND", (44.0, 20.0), (49.0, 20.0), 10),
    )
    spec = BoardBuildSpec(
        project_name=project_name,
        board_name="Board1",
        schematic_components=components,
        schematic_wires=wires,
        pcb_components=pcb_components,
        pcb_traces=traces,
        locked_refs=tuple(item.ref for item in pcb_components),
        locked_trace_nets=tuple(trace.net for trace in traces),
        schematic_connections=(
            ("VBUS", (("J1", "A4"), ("J1", "A9"), ("U1", "3"), ("C1", "1"), ("C2", "1"))),
            ("GND", (("J1", "A1"), ("J1", "A12"), ("J1", "0"), ("U1", "1"), ("C1", "2"), ("C2", "2"), ("C3", "2"), ("C4", "2"), ("D1", "2"))),
            ("3V3", (("U1", "2"), ("U1", "4"), ("C3", "1"), ("C4", "1"), ("R3", "1"))),
            ("CC1", (("J1", "A5"), ("R1", "1"))),
            ("CC2", (("J1", "B5"), ("R2", "1"))),
            ("LED_A", (("R3", "2"), ("D1", "1"))),
        ),
    )
    spec.validate()
    return spec


def incremental_spec(baseline: BoardBuildSpec) -> BoardBuildSpec:
    if baseline.board_name != "Board1":
        raise BuilderError("incremental step must use the Step A baseline board")
    components = baseline.schematic_components + (
        _component("J2", "water_leak", 900, 750, 20, 16),
        _component("R4", "res_1k_basic", 700, 750),
        _component("C5", "cap_100nf_basic", 520, 750),
    )
    wires = baseline.schematic_wires + (
        SchematicWireSpec("WATER_VCC", ((420, 92), (410, 92), (410, 72), (395, 72))),
        SchematicWireSpec("WATER_SENSE", ((420, 108), (410, 108), (410, 150), (415, 150))),
    )
    pcb_components = baseline.pcb_components + (
        PcbComponentSpec("J2", "water_leak", 50.0, 10.0),
        PcbComponentSpec("R4", "res_1k_basic", 43.0, 14.0),
        PcbComponentSpec("C5", "cap_100nf_basic", 43.0, 10.0),
    )
    traces = baseline.pcb_traces + (
        PcbTraceSpec("WATER_VCC", (57.0, 29.0), (52.0, 30.0), 10, locked=False),
        PcbTraceSpec("WATER_SENSE", (57.0, 31.0), (52.0, 34.0), 10, locked=False),
    )
    spec = BoardBuildSpec(
        project_name=baseline.project_name,
        board_name=baseline.board_name,
        board_width_mm=baseline.board_width_mm,
        board_height_mm=baseline.board_height_mm,
        schematic_components=components,
        schematic_wires=wires,
        pcb_components=pcb_components,
        pcb_traces=traces,
        locked_refs=baseline.locked_refs,
        locked_trace_nets=baseline.locked_trace_nets,
        schematic_connections=baseline.schematic_connections + (
            ("3V3", (("J2", "1"), ("R4", "1"), ("C5", "1"))),
            ("WATER_SENSE", (("J2", "2"), ("R4", "2"))),
            ("GND", (("C5", "2"),)),
        ),
    )
    spec.validate()
    return spec


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _device_ids(spec: BoardBuildSpec) -> list[str]:
    ids = []
    for item in (*spec.schematic_components, *spec.pcb_components):
        lcsc_id = CATALOG[item.catalog_id]["lcsc_id"]
        if lcsc_id and lcsc_id not in ids:
            ids.append(lcsc_id)
    return ids


def build_stage_script(
    spec: BoardBuildSpec,
    *,
    create_project: bool = False,
    project_uuid: str | None = None,
    incremental_from: BoardBuildSpec | None = None,
    component_refs: Sequence[str] | None = None,
    phase: str = "full",
    job_id: str | None = None,
    append_signals: bool = False,
    signal_range: tuple[int, int] | None = None,
) -> str:
    """Emit a Bridge script that performs one guarded stage on a temp project."""
    spec.validate()
    if phase not in {"full", "schematic", "schematic_place", "schematic_wire", "schematic_flags", "schematic_signals", "schematic_drc", "pcb", "pcb_open_start", "pcb_open_wait", "pcb_open", "pcb_import_start", "pcb_import_wait", "pcb_import", "pcb_prepare", "pcb_place", "pcb_route_start", "pcb_route_poll", "pcb_route", "pcb_route_water_patch", "create"}:
        raise BuilderError(f"unsupported builder phase: {phase}")
    if signal_range is not None:
        if len(signal_range) != 2 or signal_range[0] < 0 or signal_range[1] <= signal_range[0]:
            raise BuilderError("signal_range must be a non-empty half-open interval")
    if incremental_from is not None:
        incremental_from.validate()
        if spec.project_name != incremental_from.project_name or spec.board_name != incremental_from.board_name:
            raise BuilderError("incremental build must keep the same project and board")
        base_refs = {item.ref for item in incremental_from.schematic_components}
        base_wires = {(item.net, item.points) for item in incremental_from.schematic_wires}
        components_for_stage = tuple(item for item in spec.schematic_components if item.ref not in base_refs)
        wires_for_stage = tuple(item for item in spec.schematic_wires if (item.net, item.points) not in base_wires)
    else:
        components_for_stage = spec.schematic_components
        wires_for_stage = spec.schematic_wires
    if component_refs is not None:
        selected_refs = set(component_refs)
        components_for_stage = tuple(item for item in components_for_stage if item.ref in selected_refs)
    component_ordinals = {
        item.ref: index + 1 for index, item in enumerate(spec.schematic_components)
    }
    refs = [
        {
            "ref": item.ref,
            "catalogId": item.catalog_id,
            "lcscId": CATALOG[item.catalog_id]["lcsc_id"],
            "x": item.x,
            "y": item.y,
            "rotation": item.rotation,
            # EasyEDA uses the same deterministic identity pair when it
            # transfers a schematic component to PCB.  Supplying both
            # attributes on the schematic prevents ATTRMATCHCODE warnings
            # during the subsequent real DRC.
            "uniqueId": f"gge{component_ordinals[item.ref]}",
            "channelId": f"$1I{component_ordinals[item.ref] + 1}",
        }
        for item in components_for_stage
    ]
    device_ids = []
    for item in components_for_stage:
        lcsc_id = CATALOG[item.catalog_id]["lcsc_id"]
        if lcsc_id not in device_ids:
            device_ids.append(lcsc_id)
    wires = [{"net": w.net, "points": w.points} for w in wires_for_stage]
    pcb_components = [
        {"ref": item.ref, "x": item.x_mil, "y": item.y_mil, "rotation": item.rotation, "locked": item.locked}
        for item in spec.pcb_components
        if incremental_from is None or item.ref not in {base.ref for base in incremental_from.pcb_components}
    ]
    pcb_traces = [
        {"net": item.net, "start": item.start_mil, "end": item.end_mil, "width": item.width_mil, "locked": item.locked}
        for item in spec.pcb_traces
        if incremental_from is None or item not in incremental_from.pcb_traces
    ]
    new_refs = set()
    if incremental_from is not None:
        new_refs = {item.ref for item in components_for_stage}
    base_wired = {(net, ref, pin) for net, endpoints in incremental_from.schematic_connections
                  for ref, pin in endpoints} if incremental_from else set()
    connection_groups = []
    for net, endpoints in spec.schematic_connections:
        if incremental_from is None:
            stage_endpoints = endpoints
        else:
            stage_endpoints = tuple((ref, pin) for ref, pin in endpoints if (net, ref, pin) not in base_wired)
        if component_refs is not None:
            selected_refs = set(component_refs)
            stage_endpoints = tuple((ref, pin) for ref, pin in stage_endpoints if ref in selected_refs)
        if stage_endpoints:
            connection_groups.append({"net": net, "endpoints": [[ref, pin] for ref, pin in stage_endpoints]})
    expected_pcb_components = len(spec.pcb_components)
    return f"""
const spec={_js({"projectName": spec.project_name, "boardName": spec.board_name, "components": refs, "selectedRefs": sorted(set(component_refs or ())), "wires": wires, "connections": connection_groups, "allConnections": [{"net": net, "endpoints": endpoints} for net, endpoints in spec.schematic_connections], "boardNetNames": sorted({net for net, _ in spec.schematic_connections}), "pcbComponents": pcb_components, "pcbTraces": pcb_traces, "boardWidthMil": spec.board_width_mm * MM_TO_MIL, "boardHeightMil": spec.board_height_mm * MM_TO_MIL, "deviceIds": device_ids, "createProject": create_project, "projectUuid": project_uuid, "incremental": incremental_from is not None, "expectedPcbComponents": expected_pcb_components, "newRefs": sorted(new_refs), "phase": phase, "jobId": job_id, "appendSignals": append_signals, "signalRange": list(signal_range) if signal_range is not None else None})};
const normalizedProjectName=spec.projectName.toLowerCase().replace(/[^a-z0-9]/g,''); if(normalizedProjectName==='carenodemini') throw new Error('formal CareNode-Mini project is forbidden');
let projectUuid=spec.projectUuid;
if(spec.createProject){{ const teams=await eda.dmt_Team.getAllTeamsInfo(); const teamUuid=teams?.[0]?.uuid; if(!teamUuid) throw new Error('no local project team available'); const stamp=Date.now().toString(); projectUuid=await eda.dmt_Project.createProject(spec.projectName+' '+stamp,'wish2care-008-m1-builder-fixed-'+stamp,teamUuid); if(!projectUuid) throw new Error('createProject failed'); return {{projectUuid,created:true}}; }}
let currentProject=await eda.dmt_Project.getCurrentProjectInfo();
if(spec.projectUuid && currentProject?.uuid!==spec.projectUuid){{ if(!await eda.dmt_Project.openProject(spec.projectUuid)) throw new Error('openProject failed'); if(!await eda.dmt_Project.waitForReady(spec.projectUuid,60000)) throw new Error('project not ready'); await new Promise(r=>setTimeout(r,1000)); currentProject=await eda.dmt_Project.getCurrentProjectInfo(); }}
if(spec.projectUuid && currentProject?.uuid!==spec.projectUuid) throw new Error('selected project does not match requested temporary project');
let boards=await eda.dmt_Board.getAllBoardsInfo();
let board=boards.find(b=>b.name===spec.boardName);
let treeProject=await eda.dmt_Project.getCurrentProjectInfo(); let treeBoards=(treeProject?.data||[]).filter(item=>item.itemType==='Board'); let treeBoard=treeBoards.find(item=>item.name===spec.boardName); for(let i=0;i<20 && (!treeBoard?.schematic?.page?.[0]||!treeBoard?.pcb);i++){{ await new Promise(r=>setTimeout(r,500)); treeProject=await eda.dmt_Project.getCurrentProjectInfo(); treeBoards=(treeProject?.data||[]).filter(item=>item.itemType==='Board'); treeBoard=treeBoards.find(item=>item.name===spec.boardName); }} if(treeBoard) board=treeBoard;
if(!board){{ const boardName=await eda.dmt_Board.createBoard(); if(!boardName) throw new Error('createBoard failed'); if(boardName!==spec.boardName && !await eda.dmt_Board.modifyBoardName(boardName,spec.boardName)) throw new Error('modifyBoardName failed'); await eda.dmt_Project.waitForReady(projectUuid,60000); boards=await eda.dmt_Board.getAllBoardsInfo(); board=boards.find(b=>b.name===spec.boardName)||boards.find(b=>b.name===boardName)||boards[boards.length-1]; }}
if(!board?.schematic?.page?.[0]||!board?.pcb){{ const refreshed=await eda.dmt_Project.getCurrentProjectInfo(); const refreshedBoards=(refreshed?.data||[]).filter(item=>item.itemType==='Board'); board=refreshedBoards.find(item=>item.name===spec.boardName)||refreshedBoards[0]||board; }}
if(!board) throw new Error('temporary board not found: '+JSON.stringify(boards));
const page=(board.schematic?.page||[])[0]; const pcb=board.pcb;
if(!page||!pcb) throw new Error('temporary board documents not found: '+JSON.stringify(board));
if(spec.phase==='create') return {{projectUuid,board,created:false}};
let placed=[]; let schematicDrc=null;
if(!['pcb','pcb_open_start','pcb_open_wait','pcb_open','pcb_import_start','pcb_import_wait','pcb_import','pcb_prepare','pcb_place','pcb_route_start','pcb_route_poll','pcb_route','pcb_route_water_patch'].includes(spec.phase)){{
const pageTab=await eda.dmt_EditorControl.openDocument(page.uuid); if(!await eda.dmt_EditorControl.waitForDocumentReady(pageTab,60000)) throw new Error('schematic not ready');
 if(spec.phase==='schematic_drc'){{ const schematicConsistency=await eda.sch_Document.waitForAllDocsConsistent({{timeoutMs:60000}}); if(!schematicConsistency?.ok) throw new Error('schematic consistency barrier did not converge: '+JSON.stringify(schematicConsistency)); const schematicDrc=await eda.sch_Drc.check(true,false,true); return {{projectUuid,board,placed,schematicDrc}}; }}
if(!['schematic_wire','schematic_flags','schematic_signals','schematic_drc'].includes(spec.phase)){{
const sysLib=await eda.lib_LibrariesList.getSystemLibraryUuid(); const devices={{}};
for(const id of spec.deviceIds){{ const found=await eda.lib_Device.getByLcscIds(id); if(!found) throw new Error('LCSC device not found: '+id); devices[id]={{...found,libraryUuid:found.libraryUuid||sysLib}}; }}
const existingComponents=await eda.sch_PrimitiveComponent.getAll();
for(const c of spec.components){{
  let comp=existingComponents.find(item=>item.getState_Designator()===c.ref);
  const gridX=Math.round(c.x/5)*5;
  /* Keep the declarative placement on the audited 5-unit grid.  The USB-C
     symbol needs a slightly higher runtime origin so its mechanical pins
     remain inside the A4 page envelope. */
  const gridY=c.catalogId==='usb_c_16p' ? 130 : Math.round(c.y/5)*5;
  if(!comp) comp=await eda.sch_PrimitiveComponent.create(devices[c.lcscId],gridX,gridY,'',c.rotation,false,true,true);
  if(!comp) throw new Error('failed to place '+c.ref);
  const edit=comp.toAsync();
  edit.setState_X(gridX);
  edit.setState_Y(gridY);
  edit.setState_Rotation(c.rotation);
  edit.setState_Designator(c.ref);
  edit.setState_UniqueId(c.uniqueId);
  edit.setState_AddIntoBom(true);
  edit.setState_AddIntoPcb(true);
  await edit.done();
  placed.push({{ref:c.ref,id:comp.getState_PrimitiveId(),uniqueId:c.uniqueId,channelId:c.channelId}});
}}
const persistedComponents=await eda.sch_PrimitiveComponent.getAll();
for(const c of spec.components){{
  const refreshed=persistedComponents.find(item=>item.getState_Designator()===c.ref);
  if(!refreshed||refreshed.getState_UniqueId()!==c.uniqueId) throw new Error('component '+c.ref+' unique ID did not persist');
}}
  await eda.sch_Document.save(); const schematicConsistency=await eda.sch_Document.waitForAllDocsConsistent({{timeoutMs:60000}}); if(!schematicConsistency?.ok) throw new Error('schematic consistency barrier did not converge: '+JSON.stringify(schematicConsistency)); const persistResult=await eda.sch_SourceDocument.waitForPersistReady({{projectId:projectUuid,timeoutMs:60000}}); if(persistResult===false) throw new Error('schematic source did not become persistent: '+JSON.stringify(persistResult)); await new Promise(r=>setTimeout(r,300));
if(spec.phase==='schematic_place') return {{projectUuid,board,placed,schematicDrc}};
}}
if(['schematic_wire','schematic_flags','schematic_signals','schematic_drc'].includes(spec.phase)){{ const existingComponents=await eda.sch_PrimitiveComponent.getAll(); for(const c of spec.components){{ const old=existingComponents.find(item=>item.getState_Designator()===c.ref); if(!old) throw new Error('component missing before schematic wiring: '+c.ref); placed.push({{ref:c.ref,id:old.getState_PrimitiveId()}}); }} }}
const componentByRef=new Map(); for(const c of await eda.sch_PrimitiveComponent.getAll()){{ const ref=c.getState_Designator(); if(ref) componentByRef.set(ref,c); }}
const pinIndex=new Map(); for(const ref of new Set([...placed.map(item=>item.ref),...spec.connections.flatMap(g=>g.endpoints.map(e=>e[0]))])){{ const comp=componentByRef.get(ref); if(!comp) throw new Error('placed component disappeared: '+ref); const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(comp.getState_PrimitiveId())||[]; for(const pin of pins){{ const key=ref+'|'+pin.pinNumber; if(!pinIndex.has(key)) pinIndex.set(key,[]); pinIndex.get(key).push({{...pin,ref}}); }} }}
const endpointPins=(ref,number)=>{{ const pins=pinIndex.get(ref+'|'+number)||[]; if(pins.length)return pins; throw new Error('missing runtime pin '+ref+':'+number); }};
const isMechanicalUsbShield=(ref,number)=>ref==='J1'&&String(number)==='0';
/* Primitive pin ids are rebuilt by EasyEDA after a pin property mutation.
   Keep the stable designator/pin-number identity for NoConnect decisions so
   later batches cannot accidentally mark an already connected endpoint as
   floating. */
const connectedKeys=new Set(); for(const group of spec.connections){{ for(const [ref,number] of group.endpoints) if(!isMechanicalUsbShield(ref,number)) connectedKeys.add(ref+'|'+String(number)); }}
if(['schematic_wire','schematic_flags','schematic_drc'].includes(spec.phase)){{
  const pinJobs=[];
  const pinRefs=spec.selectedRefs.length ? spec.selectedRefs : Object.keys(Object.fromEntries(placed.map(item=>[item.ref,true])));
  for(const ref of pinRefs){{
    const comp=componentByRef.get(ref); const raw=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(comp.getState_PrimitiveId())||[];
    for(const pin of raw){{ const id=pin.primitiveId; const shouldConnect=connectedKeys.has(ref+'|'+String(pin.pinNumber)); pinJobs.push({{id,ref,number:pin.pinNumber,noConnected:!shouldConnect || isMechanicalUsbShield(ref,pin.pinNumber)}}); }}
  }}
  for(let index=0;index<pinJobs.length;index+=10){{
    const batch=pinJobs.slice(index,index+10);
    const objects=await Promise.all(batch.map(job=>eda.sch_PrimitivePin.get(job.id)));
    if(objects.some(value=>!value)) throw new Error('missing pin in NoConnect batch '+index);
    const results=await Promise.all(objects.map((pin,offset)=>{{ const edit=pin.toAsync(); edit.setState_NoConnected(batch[offset].noConnected); return edit.done(); }}));
    if(results.some(value=>!value)) throw new Error('failed to set NoConnect in batch '+index);
  }}
}}
const cleanPoints=(values)=>{{ const out=[]; for(const point of values){{ const last=out[out.length-1]; if(!last||last[0]!==point[0]||last[1]!==point[1]) out.push(point); }} return out.flat(); }};
const componentCenter=(ref)=>{{ const comp=componentByRef.get(ref); return {{x:comp.getState_X(),y:comp.getState_Y()}}; }};
const outwardStub=(pin,length)=>{{ const center=componentCenter(pin.ref); if(pin.x<center.x) return [pin.x-length,pin.y]; if(pin.x>center.x) return [pin.x+length,pin.y]; if(pin.y<center.y) return [pin.x,pin.y-length]; return [pin.x,pin.y+length]; }};
if(['schematic_wire','schematic_signals'].includes(spec.phase)){{
  const oldWires=await eda.sch_PrimitiveWire.getAll();
  if(oldWires.length&&!spec.appendSignals) await eda.sch_PrimitiveWire.delete(oldWires.map(w=>w.getState_PrimitiveId()));
  if(!spec.appendSignals){{
    const attrs=await eda.sch_PrimitiveAttribute.getAll();
    const oldLabels=attrs.filter(a=>a.getState_Key?.()==='Name' && spec.boardNetNames.includes(a.getState_Value?.()));
    if(oldLabels.length) await eda.sch_PrimitiveAttribute.delete(oldLabels.map(a=>a.getState_PrimitiveId()));
    const oldNetComponents=(await eda.sch_PrimitiveComponent.getAll()).filter(c=>['net_port','netport','net_flag','netflag','net_label'].includes(String(c.getState_ComponentType?.()||'').toLowerCase()) || spec.boardNetNames.includes(c.getState_Net?.()));
    if(oldNetComponents.length) await eda.sch_PrimitiveComponent.delete(oldNetComponents.map(c=>c.getState_PrimitiveId()));
  }}
  const netPortCoords=new Map();
  const netMarkers=new Map();
  for(const item of await eda.sch_PrimitiveComponent.getAll()){{
    const componentType=String(item.getState_ComponentType?.()||'').toLowerCase();
    if(componentType!=='netport'&&componentType!=='netflag') continue;
    const markerPins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(item.getState_PrimitiveId())||[];
    if(markerPins.length) netMarkers.set(item.getState_X()+'|'+item.getState_Y(),{{net:item.getState_Net?.()||'',pin:markerPins[0]}});
    netPortCoords.set(item.getState_X()+'|'+item.getState_Y(),item.getState_Net?.()||'');
  }}
  let signalIndex=0;
  for(const group of spec.connections){{
    for(const [ref,number] of group.endpoints){{
      const currentSignalIndex=signalIndex++;
      if(spec.signalRange && (currentSignalIndex<spec.signalRange[0] || currentSignalIndex>=spec.signalRange[1])) continue;
      if(spec.selectedRefs.length&&!spec.selectedRefs.includes(ref)) continue;
      for(const pin of endpointPins(ref,number)){{
      if(isMechanicalUsbShield(ref,number)) continue;
      const center=componentCenter(ref); const dx=pin.x-center.x; const dy=pin.y-center.y;
      const horizontal=Math.abs(dx)>=Math.abs(dy); const direction=horizontal ? (dx>=0?1:-1) : (dy>=0?1:-1);
      /* EasyEDA 4.1.126 rejects a single schematic wire segment at 25 units
         for some library symbols.  Keep the endpoint stub on the 5-unit
         grid while staying below that runtime limit. */
      let sx=Math.round((pin.x+(horizontal?direction*20:0))/5)*5; let sy=Math.round((pin.y+(horizontal?0:direction*20))/5)*5;
      /* A port anchor exactly on the sheet edge makes both the port glyph
         and its short wire count as outside the A4 page.  Move vertical
         edge anchors one grid pocket inward while retaining a direct wire
         from the real pin. */
      if(!horizontal && sy<=25) sy=35;
      if(!horizontal && sy>=800) sy=790;
      /* Keep the anchor itself away from the vertical A4 frame.  Rotation
         alone does not prevent 4.1.126 from reporting a flag/port whose
         glyph envelope crosses the page edge. */
      if(horizontal && sx<=25) sx=35;
      if(horizontal && sx>=1145) sx=1115;
      let coordKey=sx+'|'+sy;
      for(let attempt=0;attempt<12&&netPortCoords.has(coordKey)&&netPortCoords.get(coordKey)!==group.net;attempt++){{
        if(horizontal) sy+=10; else sx+=10;
        coordKey=sx+'|'+sy;
      }}
      let rotation=horizontal ? (direction>0?0:180) : (direction>0?90:270);
      /* Keep the NetPort glyph inside the A4 drawing frame when an endpoint
         is near an edge.  The electrical hotspot remains at (sx, sy), while
         flipping the glyph inward avoids OBJECTOUTSIDESHEET warnings. */
      if(horizontal && direction<0 && sx<=45) rotation=0;
      if(horizontal && direction>0 && sx>=1140) rotation=180;
      /* EasyEDA 4.1.126 renders the NetPort glyph in the opposite
         orientation from the value accepted by createNetPort.  Flip the
         edge cases so the visible glyph stays inside the A4 sheet while
         keeping the electrical anchor at the pin stub endpoint. */
      if(!horizontal && sy<=25) rotation=270;
      if(!horizontal && sy>=800) rotation=90;
      if(!netPortCoords.has(coordKey)){{
        const port=['GND','3V3'].includes(group.net)
          ? await eda.sch_PrimitiveComponent.createNetFlag(group.net==='GND'?'Ground':'Power',group.net,sx,sy,rotation,false)
          : await eda.sch_PrimitiveComponent.createNetPort('BI',group.net,sx,sy,rotation,false);
        if(!port) throw new Error('failed to create NetPort '+group.net+' '+ref+':'+number);
        const markerPins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(port.getState_PrimitiveId())||[];
        if(!markerPins.length) throw new Error('created NetPort has no runtime pin '+group.net+' '+ref+':'+number);
        const markerPin=markerPins[0];
        const path=cleanPoints([[pin.x,pin.y],[sx,pin.y],[sx,sy],[markerPin.x,sy],[markerPin.x,markerPin.y]]);
        const wire=path.length>2 ? await eda.sch_PrimitiveWire.create(path) : true;
        if(!wire) throw new Error('failed to connect endpoint to runtime NetPort '+group.net+' '+ref+':'+number);
        netPortCoords.set(coordKey,group.net);
        netMarkers.set(coordKey,{{net:group.net,pin:markerPin}});
      }} else {{
        const marker=netMarkers.get(coordKey);
        const markerPin=marker?.pin;
        if(!markerPin) throw new Error('existing NetPort has no runtime pin '+group.net+' '+ref+':'+number);
        const path=cleanPoints([[pin.x,pin.y],[sx,pin.y],[sx,sy],[markerPin.x,sy],[markerPin.x,markerPin.y]]);
        const wire=path.length>2 ? await eda.sch_PrimitiveWire.create(path) : true;
        if(!wire) throw new Error('failed to connect endpoint to existing NetPort '+group.net+' '+ref+':'+number);
      }}
      }}
    }}
  }}
}}
 await eda.sch_Document.save(); const schematicConsistency=await eda.sch_Document.waitForAllDocsConsistent({{timeoutMs:60000}}); if(!schematicConsistency?.ok) throw new Error('schematic consistency barrier did not converge: '+JSON.stringify(schematicConsistency)); await new Promise(r=>setTimeout(r,300));
if(['schematic_flags','schematic_signals'].includes(spec.phase)) return {{projectUuid,board,placed,schematicDrc}};
schematicDrc=await eda.sch_Drc.check(true,false,true);
}}
if(spec.phase==='schematic') return {{projectUuid,board,placed,schematicDrc}};
let pcbTab=null; if(!['pcb_open_start','pcb_open_wait','pcb_import_start','pcb_import_wait','pcb_import','pcb_place','pcb_route_start','pcb_route_poll','pcb_route','pcb_route_water_patch'].includes(spec.phase)){{ pcbTab=await eda.dmt_EditorControl.openDocument(pcb.uuid); if(!await eda.dmt_EditorControl.waitForDocumentReady(pcbTab,60000)) throw new Error('PCB not ready'); }}
if(spec.phase==='pcb_open_start'){{ const pending=eda.dmt_EditorControl.openDocument(pcb.uuid); if(pending&&pending.catch) pending.catch(()=>{{}}); return {{projectUuid,board,placed,schematicDrc,ready:false,routing:{{success:false,mode:'open-started'}}}}; }}
if(spec.phase==='pcb_open_wait'){{ const info=await eda.dmt_SelectControl.getCurrentDocumentInfo(); const ready=Boolean(info&&info.documentType===3&&info.uuid===pcb.uuid); return {{projectUuid,board,placed,schematicDrc,ready,document:info||null,routing:{{success:false,mode:'open-waited'}}}}; }}
if(spec.phase==='pcb_open') return {{projectUuid,board,placed,schematicDrc,imported:false,pcbDrc:null,pcbState:null,routing:{{success:false,mode:'opened'}}}};
const checkNetlistParity=async()=>{{ const pads=[]; for(const c of await eda.pcb_PrimitiveComponent.getAll()){{ for(const p of await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())||[]) pads.push({{ref:c.getState_Designator(),pin:String(p.getState_PadNumber()),net:p.getState_Net()||''}}); }} const checked=[]; const mismatches=[]; for(const group of spec.allConnections){{ for(const [ref,pin] of group.endpoints){{ const actual=pads.filter(p=>p.ref===ref&&p.pin===String(pin)); if(ref==='J1'&&String(pin)==='0'){{ checked.push({{ref,pin,expected:'NC',actual:actual.map(p=>p.net),reason:'USB-C mechanical shield is intentionally NoConnect'}}); continue; }} const entry={{ref,pin,expected:group.net,actual:actual.map(p=>p.net)}}; checked.push(entry); if(!actual.length||actual.some(p=>p.net!==group.net)) mismatches.push(entry); }} }} if(mismatches.length) throw new Error('netlist parity failed: '+JSON.stringify(mismatches)); return {{netlistParity:true,checked}}; }};
if(spec.phase==='pcb_route_start'){{ await checkNetlistParity(); const stageRefs=new Set(spec.newRefs); const stageNets=new Set(); if(spec.incremental){{ for(const c of await eda.pcb_PrimitiveComponent.getAll()){{ if(!stageRefs.has(c.getState_Designator())) continue; const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())||[]; for(const pad of pins){{ if(pad.getState_Net()) stageNets.add(pad.getState_Net()); }} }} }} const props={{layers:[1,2],cornerStyle:0,optimization:1,existingPrimitiveMode:spec.incremental?'keep':'remove'}}; if(spec.incremental) props.RoutingNets=Array.from(stageNets); const handle=await eda.pcb_Document.startAutoRouting(props); if(!handle?.jobId) throw new Error('auto-routing did not return a job id'); return {{projectUuid,board,placed,schematicDrc,imported:false,jobId:handle.jobId,routing:{{success:false,mode:'auto-job-started',nets:Array.from(stageNets)}}}}; }}
if(spec.phase==='pcb_route_poll'){{ const status=await eda.pcb_Document.getAutoJobStatus(spec.jobId); if(!status) throw new Error('auto-routing job not found: '+spec.jobId); if(status.state!=='completed') return {{projectUuid,board,placed,schematicDrc,imported:false,jobId:spec.jobId,jobStatus:status,jobLog:await eda.pcb_Document.getAutoJobLog(spec.jobId),routing:{{success:false,mode:'auto-job-poll'}}}}; if(!spec.incremental){{ for(const line of await eda.pcb_PrimitiveLine.getAll()){{ const asyncLine=line.toAsync(); asyncLine.setState_PrimitiveLock(true); await asyncLine.done(); }} }} await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1000)); const netlist=await checkNetlistParity(); const pcbDrc=await eda.pcb_Drc.check(true,false,true); const layerEnum=globalThis.EPCB_LayerId||{{}}; const outlineLayer=layerEnum.BOARD_OUTLINE??11; const pcbState={{components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}})),traces:(await eda.pcb_PrimitiveLine.getAll()).map(t=>({{id:t.getState_PrimitiveId(),net:t.getState_Net(),start:[t.getState_StartX(),t.getState_StartY()],end:[t.getState_EndX(),t.getState_EndY()],width:t.getState_LineWidth(),locked:t.getState_PrimitiveLock()}})),pads:(await eda.pcb_PrimitivePad.getAll()).map(p=>({{net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y(),layer:p.getState_Layer()}})),outlines:(await eda.pcb_PrimitivePolyline.getAll('',outlineLayer)).map(p=>p.getState_Polygon().getSource())}}; const invalidQuadrant=pcbState.components.filter(c=>c.x<0||c.y<0||c.x>spec.boardWidthMil||c.y>spec.boardHeightMil); if(invalidQuadrant.length) throw new Error('PCB component outside first-quadrant board: '+JSON.stringify(invalidQuadrant)); return {{projectUuid,board,placed,schematicDrc,imported:false,jobId:spec.jobId,jobStatus:status,pcbDrc,pcbState,...netlist,routing:{{success:true,mode:'auto-job-completed'}}}}; }}
if(spec.phase==='pcb_route'||spec.phase==='pcb_route_water_patch'){{
const layerEnum=globalThis.EPCB_LayerId||{{}}; const pcbLayers=await eda.pcb_Layer.getAllLayers(); const topLayer=layerEnum.TOP??pcbLayers.find(item=>item.name==='Top Layer')?.id; const outlineLayer=layerEnum.BOARD_OUTLINE??pcbLayers.find(item=>item.name==='Board Outline Layer')?.id; if(topLayer==null||outlineLayer==null) throw new Error('PCB layer enum is unavailable');
if(spec.phase==='pcb_route_water_patch'){{  const stageRefs=new Set(spec.newRefs); let waterPads=[];  for(let attempt=0;attempt<4&&waterPads.length===0;attempt++){{   waterPads=[];   for(const c of await eda.pcb_PrimitiveComponent.getAll()){{    if(!stageRefs.has(c.getState_Designator())) continue;    const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())||[];    for(const pad of pins) if(pad.getState_Net()==='WATER_SENSE') waterPads.push({{x:pad.getState_X(),y:pad.getState_Y(),ref:c.getState_Designator(),number:pad.getState_PadNumber()}});   }}   if(waterPads.length===0) await new Promise(r=>setTimeout(r,500));  }}  if(!waterPads.length) throw new Error('water patch has no stage pads');  let waterLines=await eda.pcb_PrimitiveLine.getAll('WATER_SENSE');  if(!waterLines.length){{   const retry=await eda.pcb_Document.startAutoRouting({{layers:[1,2],cornerStyle:0,optimization:1,existingPrimitiveMode:'keep',RoutingNets:['WATER_SENSE']}});   if(retry?.jobId){{ for(let attempt=0;attempt<24;attempt++){{ const state=await eda.pcb_Document.getAutoJobStatus(retry.jobId); if(state?.state==='completed'||state?.state==='failed'||state?.state==='canceled') break; await new Promise(r=>setTimeout(r,500)); }} }}   await new Promise(r=>setTimeout(r,500));   waterLines=await eda.pcb_PrimitiveLine.getAll('WATER_SENSE');  }}  if(!waterLines.length) throw new Error('water patch has no existing route after retry');  const lineData=waterLines.map(line=>({{x1:line.getState_StartX(),y1:line.getState_StartY(),x2:line.getState_EndX(),y2:line.getState_EndY()}}));  const nearestPoint=(pad,line)=>{{ const dx=line.x2-line.x1; const dy=line.y2-line.y1; const denom=dx*dx+dy*dy||1; const t=Math.max(0,Math.min(1,((pad.x-line.x1)*dx+(pad.y-line.y1)*dy)/denom)); const x=line.x1+t*dx; const y=line.y1+t*dy; return {{x,y,dx,dy,t,distance:Math.hypot(x-pad.x,y-pad.y)}}; }};  const group=await eda.pcb_Document.beginCommandGroup('wish2care-water-pad-contact'); if(!group?.groupId) throw new Error('water patch command group was not created');  try{{   for(const pad of waterPads){{ let best=null; for(const line of lineData){{ const candidate=nearestPoint(pad,line); if(!best||candidate.distance<best.distance) best=candidate; }} if(!best) throw new Error('water patch could not find a route for '+pad.ref+'_'+pad.number); let endX; let endY; const vx=best.x-pad.x; const vy=best.y-pad.y; const distance=Math.hypot(vx,vy); if(distance<1){{ const length=Math.hypot(best.dx,best.dy)||1; const sign=best.t<0.5?1:-1; endX=pad.x+best.dx/length*3*sign; endY=pad.y+best.dy/length*3*sign; }} else {{ endX=best.x+vx/distance*3; endY=best.y+vy/distance*3; }} const line=await eda.pcb_PrimitiveLine.create('WATER_SENSE',topLayer,pad.x,pad.y,endX,endY,10,false); if(!line) throw new Error('water patch line creation failed for '+pad.ref+'_'+pad.number); }}   await eda.pcb_Document.commitCommandGroup(group.groupId);  }}catch(error){{ try{{ await eda.pcb_Document.rollbackCommandGroup(group.groupId); }}catch(_rollbackError){{}} throw error; }}  await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1000));  const netlist=await checkNetlistParity(); const pcbDrc=await eda.pcb_Drc.check(true,false,true); const pcbState={{components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}}))}}; return {{projectUuid,board,placed,schematicDrc,imported:false,pcbDrc,pcbState,...netlist,routing:{{success:true,mode:'water-pad-contact-patch',pads:waterPads.map(p=>p.ref+'_'+p.number)}}}}; }}
const stageRefs=new Set(spec.newRefs); const padGroups={{}}; for(const c of await eda.pcb_PrimitiveComponent.getAll()){{ const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())||[]; for(const pad of pins){{ const net=pad.getState_Net(); if(!net) continue; if(!padGroups[net]) padGroups[net]=[]; padGroups[net].push({{x:pad.getState_X(),y:pad.getState_Y(),id:pad.getState_PrimitiveId(),ref:c.getState_Designator(),number:pad.getState_PadNumber()}}); }} }}
const stageNets=new Set(Object.keys(padGroups).filter(net=>padGroups[net].some(pad=>stageRefs.has(pad.ref)))); const routedBefore=new Set((await eda.pcb_PrimitiveLine.getAll()).map(line=>line.getState_PrimitiveId())); const routeNets=Object.keys(padGroups).filter(net=>padGroups[net].length>1&&(!spec.incremental||stageNets.has(net))&&(spec.phase!=='pcb_route_water_patch'||net==='WATER_SENSE')); const addPadTrack=async(net,a,b,locked)=>{{ const width=['VBUS','3V3'].includes(net)?24:10; const midX=Math.round((a.x+b.x)/2); const segments=a.x===b.x||a.y===b.y?[[a.x,a.y,b.x,b.y]]:[[a.x,a.y,midX,a.y],[midX,a.y,midX,b.y],[midX,b.y,b.x,b.y]]; for(let segmentIndex=0;segmentIndex<segments.length;segmentIndex++){{ const segment=segments[segmentIndex].slice(); if(segment[0]===segment[2]&&segment[1]===segment[3]) continue; const dx=segment[2]-segment[0]; const dy=segment[3]-segment[1]; const length=Math.hypot(dx,dy); if(length>0&&segmentIndex===0){{ segment[0]-=dx/length*5; segment[1]-=dy/length*5; }} if(length>0&&segmentIndex===segments.length-1){{ segment[2]+=dx/length*5; segment[3]+=dy/length*5; }} const line=await eda.pcb_PrimitiveLine.create(net,topLayer,segment[0],segment[1],segment[2],segment[3],width,locked); if(!line) throw new Error('failed to create pad-driven track '+net); }} }}; const group=await eda.pcb_Document.beginCommandGroup('wish2care-007-builder-route'); if(!group?.groupId) throw new Error('PCB route command group was not created'); try{{ for(const net of routeNets){{ let pads=padGroups[net].slice().filter(pad=>!spec.incremental||stageRefs.has(pad.ref)).sort((a,b)=>a.x-b.x||a.y-b.y); if(spec.incremental){{ const existing=padGroups[net].filter(pad=>!stageRefs.has(pad.ref)); for(const pad of pads){{ const nearest=existing.slice().sort((a,b)=>((a.x-pad.x)**2+(a.y-pad.y)**2)-((b.x-pad.x)**2+(b.y-pad.y)**2))[0]; if(nearest&&!pads.some(item=>item.id===nearest.id)) pads.push(nearest); }} }} for(let index=1;index<pads.length;index++) await addPadTrack(net,pads[index-1],pads[index],!spec.incremental); }} await new Promise(r=>setTimeout(r,1200)); const linesAfter=await eda.pcb_PrimitiveLine.getAll(); for(const line of linesAfter){{ const isNew=!routedBefore.has(line.getState_PrimitiveId()); if(!isNew) continue; const asyncLine=line.toAsync(); const width=['VBUS','3V3'].includes(line.getState_Net())?24:10; asyncLine.setState_LineWidth(width); if(!spec.incremental) asyncLine.setState_PrimitiveLock(true); await asyncLine.done(); }} await eda.pcb_Document.commitCommandGroup(group.groupId); }}catch(error){{ try{{ await eda.pcb_Document.rollbackCommandGroup(group.groupId); }}catch(_rollbackError){{}} throw error; }} await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1000)); const netlist=await checkNetlistParity(); const pcbDrc=await eda.pcb_Drc.check(true,false,true); const pcbState={{components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}})),traces:(await eda.pcb_PrimitiveLine.getAll()).map(t=>({{id:t.getState_PrimitiveId(),net:t.getState_Net(),start:[t.getState_StartX(),t.getState_StartY()],end:[t.getState_EndX(),t.getState_EndY()],width:t.getState_LineWidth(),locked:t.getState_PrimitiveLock()}})),pads:(await eda.pcb_PrimitivePad.getAll()).map(p=>({{net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y(),layer:p.getState_Layer()}})),outlines:(await eda.pcb_PrimitivePolyline.getAll('',outlineLayer)).map(p=>p.getState_Polygon().getSource())}}; const invalidQuadrant=pcbState.components.filter(c=>c.x<0||c.y<0||c.x>spec.boardWidthMil||c.y>spec.boardHeightMil); if(invalidQuadrant.length) throw new Error('PCB component outside first-quadrant board: '+JSON.stringify(invalidQuadrant)); return {{projectUuid,board,placed,schematicDrc,imported:false,pcbDrc,pcbState,...netlist,routing:{{success:true,mode:'pad-driven-manual',nets:routeNets}}}};
}}
if(spec.phase==='pcb_import_start'){{ const pending=eda.pcb_Document.importChanges(board.schematic.uuid,true); if(pending&&pending.catch) pending.catch(()=>{{}}); return {{projectUuid,board,placed,schematicDrc,imported:false,pcbDrc:null,pcbState:null,routing:{{success:false,mode:'import-started'}}}}; }}
let imported=false; if(!['pcb_place','pcb_import_wait'].includes(spec.phase)){{ imported=await eda.pcb_Document.importChanges(board.schematic.uuid,true); if(!imported) throw new Error('PCB importChanges returned false'); await new Promise(r=>setTimeout(r,1500)); }}
if(spec.phase==='pcb_import_wait'){{ const pcbComponents=await eda.pcb_PrimitiveComponent.getAll()||[]; const ready=pcbComponents.length>=spec.expectedPcbComponents; const netlist=ready?await checkNetlistParity():{{netlistParity:false}}; return {{projectUuid,board,placed,schematicDrc,imported:ready,ready,...netlist,pcbDrc:null,pcbState:{{components:pcbComponents.map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}}))}},routing:{{success:false,mode:'import-waited'}}}}; }}
if(spec.phase==='pcb_import') await checkNetlistParity();
if(spec.phase==='pcb_import') return {{projectUuid,board,placed,schematicDrc,imported,pcbDrc:null,pcbState:null,routing:{{success:false,mode:'imported'}}}};
const group=await eda.pcb_Document.beginCommandGroup('wish2care-007-builder'); if(!group?.groupId) throw new Error('PCB command group was not created'); const outputLayerEnum=globalThis.EPCB_LayerId||{{}}; const outputPcbLayers=await eda.pcb_Layer.getAllLayers(); const outputOutlineLayer=outputLayerEnum.BOARD_OUTLINE??outputPcbLayers.find(item=>item.name==='Board Outline Layer')?.id; if(outputOutlineLayer==null) throw new Error('PCB outline layer is unavailable');
const padGroups={{}}; let routedNetNames=[]; try{{ const pcbComponents=await eda.pcb_PrimitiveComponent.getAll(); if(pcbComponents.length<spec.expectedPcbComponents) throw new Error('PCB import incomplete: expected '+spec.expectedPcbComponents+' components, got '+pcbComponents.length); for(const desired of spec.pcbComponents){{ const existing=pcbComponents.find(c=>c.getState_Designator()===desired.ref); if(!existing) throw new Error('PCB component missing after import: '+desired.ref); await eda.pcb_PrimitiveComponent.modify(existing.getState_PrimitiveId(),{{x:desired.x,y:desired.y,rotation:desired.rotation,primitiveLock:desired.locked}}); }}
const finalLayerEnum=globalThis.EPCB_LayerId||{{}}; const finalPcbLayers=await eda.pcb_Layer.getAllLayers(); const finalTopLayer=finalLayerEnum.TOP??finalPcbLayers.find(item=>item.name==='Top Layer')?.id; const finalOutlineLayer=finalLayerEnum.BOARD_OUTLINE??finalPcbLayers.find(item=>item.name==='Board Outline Layer')?.id; if(finalTopLayer==null||finalOutlineLayer==null) throw new Error('PCB layer enum is unavailable');
const outline=eda.pcb_MathPolygon.createPolygon([0,0,'L',spec.boardWidthMil,0,spec.boardWidthMil,spec.boardHeightMil,0,spec.boardHeightMil,0,0]); if(!outline) throw new Error('board outline polygon failed');
if((await eda.pcb_PrimitivePolyline.getAll('',outputOutlineLayer)).length===0) await eda.pcb_PrimitivePolyline.create('',outputOutlineLayer,outline,0,true);
if(spec.phase==='pcb_prepare'||spec.phase==='pcb_place'){{ await eda.pcb_Document.commitCommandGroup(group.groupId); await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1000)); const pcbState={{components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}})),outlines:(await eda.pcb_PrimitivePolyline.getAll('',outputOutlineLayer)).map(p=>p.getState_Polygon().getSource())}}; return {{projectUuid,board,placed,schematicDrc,imported,pcbDrc:null,pcbState,routing:{{success:false,mode:'prepared'}}}}; }}
if(spec.phase==='pcb_route_water_patch'){{  const stageRefs=new Set(spec.newRefs); let waterPads=[];  for(let attempt=0;attempt<4&&waterPads.length===0;attempt++){{   waterPads=[];   for(const c of await eda.pcb_PrimitiveComponent.getAll()){{    if(!stageRefs.has(c.getState_Designator())) continue;    const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())||[];    for(const pad of pins) if(pad.getState_Net()==='WATER_SENSE') waterPads.push({{x:pad.getState_X(),y:pad.getState_Y(),ref:c.getState_Designator(),number:pad.getState_PadNumber()}});   }}   if(waterPads.length===0) await new Promise(r=>setTimeout(r,500));  }}  if(!waterPads.length) throw new Error('water patch has no stage pads');  let waterLines=await eda.pcb_PrimitiveLine.getAll('WATER_SENSE');  if(!waterLines.length){{   const retry=await eda.pcb_Document.startAutoRouting({{layers:[1,2],cornerStyle:0,optimization:1,existingPrimitiveMode:'keep',RoutingNets:['WATER_SENSE']}});   if(retry?.jobId){{ for(let attempt=0;attempt<24;attempt++){{ const state=await eda.pcb_Document.getAutoJobStatus(retry.jobId); if(state?.state==='completed'||state?.state==='failed'||state?.state==='canceled') break; await new Promise(r=>setTimeout(r,500)); }} }}   await new Promise(r=>setTimeout(r,500));   waterLines=await eda.pcb_PrimitiveLine.getAll('WATER_SENSE');  }}  if(!waterLines.length) throw new Error('water patch has no existing route after retry');  const lineData=waterLines.map(line=>({{x1:line.getState_StartX(),y1:line.getState_StartY(),x2:line.getState_EndX(),y2:line.getState_EndY()}}));  const nearestPoint=(pad,line)=>{{ const dx=line.x2-line.x1; const dy=line.y2-line.y1; const denom=dx*dx+dy*dy||1; const t=Math.max(0,Math.min(1,((pad.x-line.x1)*dx+(pad.y-line.y1)*dy)/denom)); const x=line.x1+t*dx; const y=line.y1+t*dy; return {{x,y,dx,dy,t,distance:Math.hypot(x-pad.x,y-pad.y)}}; }};  const group=await eda.pcb_Document.beginCommandGroup('wish2care-water-pad-contact'); if(!group?.groupId) throw new Error('water patch command group was not created');  try{{   for(const pad of waterPads){{ let best=null; for(const line of lineData){{ const candidate=nearestPoint(pad,line); if(!best||candidate.distance<best.distance) best=candidate; }} if(!best) throw new Error('water patch could not find a route for '+pad.ref+'_'+pad.number); let endX; let endY; const vx=best.x-pad.x; const vy=best.y-pad.y; const distance=Math.hypot(vx,vy); if(distance<1){{ const length=Math.hypot(best.dx,best.dy)||1; const sign=best.t<0.5?1:-1; endX=pad.x+best.dx/length*3*sign; endY=pad.y+best.dy/length*3*sign; }} else {{ endX=best.x+vx/distance*3; endY=best.y+vy/distance*3; }} const line=await eda.pcb_PrimitiveLine.create('WATER_SENSE',topLayer,pad.x,pad.y,endX,endY,10,false); if(!line) throw new Error('water patch line creation failed for '+pad.ref+'_'+pad.number); }}   await eda.pcb_Document.commitCommandGroup(group.groupId);  }}catch(error){{ try{{ await eda.pcb_Document.rollbackCommandGroup(group.groupId); }}catch(_rollbackError){{}} throw error; }}  await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1000));  const netlist=await checkNetlistParity(); const pcbDrc=await eda.pcb_Drc.check(true,false,true); const pcbState={{components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}}))}}; return {{projectUuid,board,placed,schematicDrc,imported:false,pcbDrc,pcbState,...netlist,routing:{{success:true,mode:'water-pad-contact-patch',pads:waterPads.map(p=>p.ref+'_'+p.number)}}}}; }}
const stageRefs=new Set(spec.newRefs); const padGroups={{}}; for(const c of await eda.pcb_PrimitiveComponent.getAll()){{ const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())||[]; for(const pad of pins){{ const net=pad.getState_Net(); if(!net) continue; if(!padGroups[net]) padGroups[net]=[]; padGroups[net].push({{x:pad.getState_X(),y:pad.getState_Y(),id:pad.getState_PrimitiveId(),ref:c.getState_Designator(),number:pad.getState_PadNumber()}}); }} }}
const stageNets=new Set(Object.keys(padGroups).filter(net=>padGroups[net].some(pad=>stageRefs.has(pad.ref)))); const routedBefore=new Set((await eda.pcb_PrimitiveLine.getAll()).map(line=>line.getState_PrimitiveId())); const routeNets=Object.keys(padGroups).filter(net=>padGroups[net].length>1&&(!spec.incremental||stageNets.has(net))&&(spec.phase!=='pcb_route_water_patch'||net==='WATER_SENSE')); routedNetNames=routeNets.slice(); const addPadTrack=async(net,a,b,locked)=>{{ const width=['VBUS','3V3'].includes(net)?24:10; const midX=Math.round((a.x+b.x)/2); const segments=a.x===b.x||a.y===b.y?[[a.x,a.y,b.x,b.y]]:[[a.x,a.y,midX,a.y],[midX,a.y,midX,b.y],[midX,b.y,b.x,b.y]]; for(let segmentIndex=0;segmentIndex<segments.length;segmentIndex++){{ const segment=segments[segmentIndex].slice(); if(segment[0]===segment[2]&&segment[1]===segment[3]) continue; const dx=segment[2]-segment[0]; const dy=segment[3]-segment[1]; const length=Math.hypot(dx,dy); if(length>0&&segmentIndex===0){{ segment[0]-=dx/length*5; segment[1]-=dy/length*5; }} if(length>0&&segmentIndex===segments.length-1){{ segment[2]+=dx/length*5; segment[3]+=dy/length*5; }} const line=await eda.pcb_PrimitiveLine.create(net,finalTopLayer,segment[0],segment[1],segment[2],segment[3],width,locked); if(!line) throw new Error('failed to create pad-driven track '+net); }} }}; for(const net of routeNets){{ let pads=padGroups[net].slice().filter(pad=>!spec.incremental||stageRefs.has(pad.ref)).sort((a,b)=>a.x-b.x||a.y-b.y); if(spec.incremental){{ const existing=padGroups[net].filter(pad=>!stageRefs.has(pad.ref)); for(const pad of pads){{ const nearest=existing.slice().sort((a,b)=>((a.x-pad.x)**2+(a.y-pad.y)**2)-((b.x-pad.x)**2+(b.y-pad.y)**2))[0]; if(nearest&&!pads.some(item=>item.id===nearest.id)) pads.push(nearest); }} }} for(let index=1;index<pads.length;index++) await addPadTrack(net,pads[index-1],pads[index],!spec.incremental); }}
await new Promise(r=>setTimeout(r,1200)); const linesAfter=await eda.pcb_PrimitiveLine.getAll(); for(const line of linesAfter){{ const isNew=!routedBefore.has(line.getState_PrimitiveId()); if(!isNew) continue; const asyncLine=line.toAsync(); const width=['VBUS','3V3'].includes(line.getState_Net())?24:10; asyncLine.setState_LineWidth(width); if(!spec.incremental) asyncLine.setState_PrimitiveLock(true); await asyncLine.done(); }}
await eda.pcb_Document.commitCommandGroup(group.groupId); }}catch(error){{ try{{ await eda.pcb_Document.rollbackCommandGroup(group.groupId); }}catch(_rollbackError){{}} throw error; }}
await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1000));
const netlist=await checkNetlistParity(); const pcbDrc=await eda.pcb_Drc.check(true,false,true); const pcbState={{components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}})),traces:(await eda.pcb_PrimitiveLine.getAll()).map(t=>({{id:t.getState_PrimitiveId(),net:t.getState_Net(),start:[t.getState_StartX(),t.getState_StartY()],end:[t.getState_EndX(),t.getState_EndY()],width:t.getState_LineWidth(),locked:t.getState_PrimitiveLock()}})),pads:(await eda.pcb_PrimitivePad.getAll()).map(p=>({{net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y(),layer:p.getState_Layer()}})),outlines:(await eda.pcb_PrimitivePolyline.getAll('',outputOutlineLayer)).map(p=>p.getState_Polygon().getSource())}};
const invalidQuadrant=pcbState.components.filter(c=>c.x<0||c.y<0||c.x>spec.boardWidthMil||c.y>spec.boardHeightMil); if(invalidQuadrant.length) throw new Error('PCB component outside first-quadrant board: '+JSON.stringify(invalidQuadrant));
return {{projectUuid,board,placed,schematicDrc,imported,pcbDrc,pcbState,...netlist,routing:{{success:true,mode:'pad-driven-manual',nets:routedNetNames}}}};
""".replace("\n", " ")


def write_bom(spec: BoardBuildSpec, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    seen: dict[str, int] = {}
    for component in spec.pcb_components:
        item = CATALOG[component.catalog_id]
        seen[component.catalog_id] = seen.get(component.catalog_id, 0) + 1
        rows.append((component.ref, component.catalog_id, item["name"], item["lcsc_id"], item["package"]))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("Designator", "CatalogId", "Value", "LCSC", "Package"))
        writer.writerows(rows)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_sha256_manifest(root: Path, path: Path) -> None:
    import hashlib

    manifest = {}
    for item in sorted(root.rglob("*")):
        if item.is_file() and item != path:
            manifest[str(item.relative_to(root)).replace("\\", "/")] = hashlib.sha256(item.read_bytes()).hexdigest()
    _write_json(path, {"algorithm": "SHA-256", "files": manifest})


def export_stage(session: EdaSession, output_dir: Path, prefix: str, board: Mapping[str, Any]) -> dict[str, Any]:
    """Export manufacturing evidence from the active schematic and PCB tabs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    exports: dict[str, Any] = {}

    def encode(expression: str) -> bytes:
        response = session.execute(f"const f=await ({expression}); if(!f) throw new Error('empty export'); const b=new Uint8Array(await f.arrayBuffer()); let s=''; for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode(...b.subarray(i,Math.min(i+32768,b.length))); return {{name:f.name,size:f.size,base64:btoa(s)}};")
        value = response.get("result") or {}
        import base64
        return base64.b64decode(value["base64"])

    page_uuid = ((board.get("schematic") or {}).get("page") or [{}])[0].get("uuid")
    if not page_uuid:
        raise BridgeError("temporary board did not return a schematic page UUID")
    page_tab = session.execute(f"const tab=await eda.dmt_EditorControl.openDocument({_js(page_uuid)}); const ready=await eda.dmt_EditorControl.waitForDocumentReady(tab,60000); return {{tab,ready}};").get("result") or {}
    if not page_tab.get("ready"):
        raise BridgeError("schematic document did not become ready for export")
    info = session.execute("return await eda.dmt_SelectControl.getCurrentDocumentInfo();").get("result") or {}
    document_type = info.get("documentType")
    if document_type not in (None, 1) and "SCHEMATIC" not in str(document_type).upper():
        raise BridgeError("active document is not schematic before export")
    data = encode(f"eda.sch_ManufactureData.getPngFile('{prefix}_Schematic',{{width:1600}})")
    (output_dir / "schematic.png").write_bytes(data)
    exports["schematic.png"] = len(data)
    data = encode(f"eda.sch_ManufactureData.getBomFile('{prefix}_Schematic_BOM','csv')")
    (output_dir / "bom.csv").write_bytes(data)
    exports["bom.csv"] = len(data)
    pcb_uuid = (board.get("pcb") or {}).get("uuid")
    if not pcb_uuid:
        raise BridgeError("temporary board did not return a PCB UUID")
    pcb_tab = session.execute(f"const tab=await eda.dmt_EditorControl.openDocument({_js(pcb_uuid)}); const ready=await eda.dmt_EditorControl.waitForDocumentReady(tab,60000); return {{tab,ready}};").get("result") or {}
    if not pcb_tab.get("ready"):
        raise BridgeError("PCB document did not become ready for export")
    exports["pcbDrc"] = session.execute("return await eda.pcb_Drc.check(true,false,true);").get("result")
    data = encode(f"(async()=>{{const i=await eda.dmt_SelectControl.getCurrentDocumentInfo(); await eda.dmt_EditorControl.zoomToAllPrimitives(i.tabId); return await eda.dmt_EditorControl.getCurrentRenderedAreaImage(i.tabId);}})()")
    (output_dir / "pcb.png").write_bytes(data)
    exports["pcb.png"] = len(data)
    data = encode(f"eda.pcb_ManufactureData.getGerberFile('{prefix}_Gerber')")
    (output_dir / "gerber.zip").write_bytes(data)
    exports["gerber.zip"] = len(data)
    data = encode(f"eda.pcb_ManufactureData.getPickAndPlaceFile('{prefix}_PickAndPlace','csv')")
    (output_dir / "pick-and-place.csv").write_bytes(data)
    exports["pick-and-place.csv"] = len(data)
    return exports


def build_demo_plan(output_dir: Path) -> dict[str, Any]:
    """Create offline reproducibility files without claiming a real DRC run."""
    output_dir.mkdir(parents=True, exist_ok=True)
    step_a = baseline_spec()
    step_b = incremental_spec(step_a)
    write_bom(step_a, output_dir / "step_a" / "bom.csv")
    _write_json(output_dir / "step_a" / "spec.json", spec_to_dict(step_a))
    _write_json(output_dir / "step_b" / "spec.json", spec_to_dict(step_b))
    result = {
        "schema": "wish2care.builder-demo/v1",
        "status": "blocked",
        "reason": "The real EasyEDA build did not complete, so SCH_Drc/PCB_Drc evidence is pending",
        "stepA": {"validation": "pass", "realDrc": "pending"},
        "stepB": {"validation": "pass", "locked_delta": compare_locked_layout(step_a, step_b), "realDrc": "pending"},
    }
    _write_json(output_dir / "builder-plan.json", result)
    return result


def spec_to_dict(spec: BoardBuildSpec) -> dict[str, Any]:
    return {
        "projectName": spec.project_name,
        "boardName": spec.board_name,
        "boardOutlineMm": [spec.board_width_mm, spec.board_height_mm],
        "schematicComponents": [{"ref": item.ref, "catalogId": item.catalog_id, "x": item.x, "y": item.y, "bodyBBox": item.body_bbox.__dict__} for item in spec.schematic_components],
        "schematicWires": [{"net": item.net, "points": item.points} for item in spec.schematic_wires],
        "schematicConnections": [{"net": net, "endpoints": endpoints} for net, endpoints in spec.schematic_connections],
        "pcbComponents": [{"ref": item.ref, "catalogId": item.catalog_id, "xMm": item.x_mm, "yMm": item.y_mm, "rotation": item.rotation, "locked": item.locked, "layer": item.layer} for item in spec.pcb_components],
        "pcbTraces": [{"net": item.net, "startMm": item.start_mm, "endMm": item.end_mm, "widthMil": item.width_mil, "locked": item.locked, "layer": item.layer} for item in spec.pcb_traces],
        "lockedRefs": spec.locked_refs,
        "lockedTraceNets": spec.locked_trace_nets,
        "pinAssignments": [{"name": name, "gpio": pin} for name, pin in spec.pin_assignments],
        "hardwareVersion": spec.hardware_version,
    }





