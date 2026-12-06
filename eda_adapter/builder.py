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

    def validate(self) -> None:
        if "carenode-mini" in self.project_name.lower() or "care_node_mini" in self.project_name.lower():
            raise BuilderError("007 only permits a disposable project, never CareNode-Mini")
        if self.board_width_mm != BOARD_WIDTH_MM or self.board_height_mm != BOARD_HEIGHT_MM:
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
        assert_schematic_geometry(self.schematic_components, self.schematic_wires)
        if any(ref not in refs for ref in self.locked_refs):
            raise BuilderError("locked_refs contains a designator absent from the PCB")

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
    components: Iterable[SchematicComponentSpec], wires: Iterable[SchematicWireSpec]
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    for component in components:
        for wire in wires:
            for index, (start, end) in enumerate(zip(wire.points, wire.points[1:])):
                if _segment_crosses_body(start, end, component.body_bbox):
                    violations.append({"ref": component.ref, "net": wire.net, "segment": index})
    return violations


def assert_schematic_geometry(
    components: Iterable[SchematicComponentSpec], wires: Iterable[SchematicWireSpec]
) -> None:
    violations = validate_schematic_geometry(components, wires)
    if violations:
        raise BuilderError(f"schematic wire crosses symbol bodyBBox: {violations}")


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
        _component("J1", "usb_c_input", 80, 100, 28, 26),
        _component("R1", "cc_pulldown_5k1", 120, 60),
        _component("R2", "cc_pulldown_5k1", 120, 140),
        _component("U1", "reg_3v3", 210, 100, 24, 26),
        _component("C1", "cap_10uf_basic", 150, 70),
        _component("C2", "cap_100nf_basic", 150, 90),
        _component("C3", "cap_10uf_basic", 270, 70),
        _component("C4", "cap_100nf_basic", 270, 90),
        _component("R3", "res_1k_basic", 320, 120),
        _component("D1", "status_led", 370, 120),
    )
    wires = (
        SchematicWireSpec("CC1", ((125, 85), (110, 85), (110, 60), (100, 60))),
        SchematicWireSpec("CC2", ((125, 115), (105, 115), (105, 140), (100, 140))),
        SchematicWireSpec("VBUS", ((125, 75), (97, 75), (97, 125), (125, 125), (97, 125), (97, 145), (97, 150), (130, 150), (130, 90), (130, 80), (165, 80), (165, 90))),
        SchematicWireSpec("VBUS", ((97, 75), (85, 75), (85, 35), (135, 35), (135, 70))),
        SchematicWireSpec("GND", ((125, 45), (105, 45), (105, 50), (140, 50), (140, 60), (140, 50), (105, 50), (105, 155), (125, 155), (105, 155), (105, 160), (140, 160), (140, 140), (140, 160), (150, 160), (150, 130), (165, 130), (165, 110), (180, 110), (180, 70), (165, 70), (180, 70), (180, 90), (170, 90), (180, 90), (180, 130), (285, 130), (285, 70), (300, 70), (300, 90), (290, 90), (290, 90), (310, 90), (310, 140), (350, 140), (350, 120))),
        SchematicWireSpec("3V3", ((165, 100), (185, 100), (185, 60), (255, 60), (255, 70), (255, 60), (280, 60), (280, 100), (255, 100), (240, 100), (240, 90), (250, 90), (240, 90), (240, 120), (300, 120))),
        SchematicWireSpec("LED_A", ((340, 120), (340, 130), (390, 130), (390, 120))),
    )
    pcb_components = (
        PcbComponentSpec("J1", "usb_c_input", 2.0, 20.0),
        PcbComponentSpec("R1", "cc_pulldown_5k1", 10.0, 12.0),
        PcbComponentSpec("R2", "cc_pulldown_5k1", 10.0, 28.0),
        PcbComponentSpec("U1", "reg_3v3", 28.0, 20.0),
        PcbComponentSpec("C1", "cap_10uf_basic", 23.0, 14.0),
        PcbComponentSpec("C2", "cap_100nf_basic", 23.0, 17.0),
        PcbComponentSpec("C3", "cap_10uf_basic", 33.0, 14.0),
        PcbComponentSpec("C4", "cap_100nf_basic", 33.0, 17.0),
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
    )
    spec.validate()
    return spec


def incremental_spec(baseline: BoardBuildSpec) -> BoardBuildSpec:
    if baseline.board_name != "Board1":
        raise BuilderError("incremental step must use the Step A baseline board")
    components = baseline.schematic_components + (
        _component("J2", "water_leak", 430, 100, 20, 16),
        _component("R4", "res_1k_basic", 375, 72),
        _component("C5", "cap_100nf_basic", 400, 150),
    )
    wires = baseline.schematic_wires + (
        SchematicWireSpec("WATER_VCC", ((420, 92), (410, 92), (410, 72), (395, 72))),
        SchematicWireSpec("WATER_SENSE", ((420, 108), (410, 108), (410, 150), (415, 150))),
    )
    pcb_components = baseline.pcb_components + (
        PcbComponentSpec("J2", "water_leak", 58.0, 30.0),
        PcbComponentSpec("R4", "res_1k_basic", 51.0, 30.0),
        PcbComponentSpec("C5", "cap_100nf_basic", 51.0, 34.0),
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
) -> str:
    """Emit a Bridge script that performs one guarded stage on a temp project."""
    spec.validate()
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
    refs = [
        {"ref": item.ref, "catalogId": item.catalog_id, "lcscId": CATALOG[item.catalog_id]["lcsc_id"], "x": item.x, "y": item.y, "rotation": item.rotation}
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
    return f"""
const spec={_js({"projectName": spec.project_name, "boardName": spec.board_name, "components": refs, "wires": wires, "pcbComponents": pcb_components, "pcbTraces": pcb_traces, "boardWidthMil": spec.board_width_mm * MM_TO_MIL, "boardHeightMil": spec.board_height_mm * MM_TO_MIL, "deviceIds": device_ids, "createProject": create_project, "projectUuid": project_uuid, "incremental": incremental_from is not None})};
if(spec.projectName.toLowerCase().includes('carenode-mini')||spec.projectName.toLowerCase().includes('care_node_mini')) throw new Error('formal CareNode-Mini project is forbidden');
let projectUuid=spec.projectUuid;
if(spec.createProject){{ const teams=await eda.dmt_Team.getAllTeamsInfo(); const teamUuid=teams?.[0]?.uuid; if(!teamUuid) throw new Error('no local project team available'); const stamp=Date.now().toString(); projectUuid=await eda.dmt_Project.createProject(spec.projectName+' '+stamp,'wish2care-007-builder-eco-'+stamp,teamUuid); if(!projectUuid) throw new Error('createProject failed'); return {{projectUuid,created:true}}; }}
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
const pageTab=await eda.dmt_EditorControl.openDocument(page.uuid); if(!await eda.dmt_EditorControl.waitForDocumentReady(pageTab,60000)) throw new Error('schematic not ready');
const sysLib=await eda.lib_LibrariesList.getSystemLibraryUuid(); const devices={{}};
for(const id of spec.deviceIds){{ const found=await eda.lib_Device.getByLcscIds(id); if(!found) throw new Error('LCSC device not found: '+id); devices[id]={{...found,libraryUuid:found.libraryUuid||sysLib}}; }}
const placed=[]; const existingComponents=await eda.sch_PrimitiveComponent.getAll();
for(const c of spec.components){{ const old=existingComponents.find(item=>item.getState_Designator()===c.ref); let comp=old; if(!comp){{ try{{ comp=await eda.sch_PrimitiveComponent.create(devices[c.lcscId],c.x,c.y,'',c.rotation,false,true,true); }}catch(error){{ throw new Error('component '+c.ref+' create failed: '+error.message); }} }} if(!comp) throw new Error('failed to place '+c.ref); try{{ const updated=await eda.sch_PrimitiveComponent.modify(comp.getState_PrimitiveId(),{{x:c.x,y:c.y,rotation:c.rotation,designator:c.ref,addIntoBom:true,addIntoPcb:true}}); if(updated) comp=updated; }}catch(error){{ throw new Error('component '+c.ref+' properties failed: '+error.message); }} const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(comp.getState_PrimitiveId()); placed.push({{ref:c.ref,id:comp.getState_PrimitiveId(),pins}}); }}
const sameLine=(a,b)=>{{ const normalize=value=>Array.isArray(value)&&Array.isArray(value[0])?value.flat():value; const left=normalize(a); const right=normalize(b); if(!Array.isArray(left)||left.length!==right.length)return false; const same=(x,y)=>x.every((value,index)=>value===y[index]); const reversePairs=[]; for(let i=left.length-2;i>=0;i-=2)reversePairs.push(left[i],left[i+1]); return same(left,right)||same(left,reversePairs); }};
for(const wire of spec.wires){{ const line=wire.points.slice(1).map((point,index)=>[wire.points[index][0],wire.points[index][1],point[0],point[1]]); const existing=await eda.sch_PrimitiveWire.getAll(wire.net); if(existing.some(item=>sameLine(item.getState_Line(),line))) continue; let created; try{{ created=await eda.sch_PrimitiveWire.create(line,wire.net); }}catch(error){{ throw new Error('wire '+wire.net+' create failed: '+error.message); }} if(!created) throw new Error('failed to create wire '+wire.net); }}
await eda.sch_Document.save(); await new Promise(r=>setTimeout(r,1000));
const schematicDrc=await eda.sch_Drc.check(true,false,true);
const pcbTab=await eda.dmt_EditorControl.openDocument(pcb.uuid); if(!await eda.dmt_EditorControl.waitForDocumentReady(pcbTab,60000)) throw new Error('PCB not ready');
const imported=await eda.pcb_Document.importChanges(board.schematic.uuid); if(!imported) throw new Error('PCB importChanges returned false'); await new Promise(r=>setTimeout(r,1000));
const group=await eda.pcb_Document.beginCommandGroup('wish2care-007-builder'); if(!group?.groupId) throw new Error('PCB command group was not created');
try{{ const pcbComponents=await eda.pcb_PrimitiveComponent.getAll();
for(const desired of spec.pcbComponents){{ const existing=pcbComponents.find(c=>c.getState_Designator()===desired.ref); if(existing) await eda.pcb_PrimitiveComponent.modify(existing.getState_PrimitiveId(),{{x:desired.x,y:desired.y,rotation:desired.rotation,primitiveLock:desired.locked}}); }}
const outline=eda.pcb_MathPolygon.createPolygon(['R',0,0,spec.boardWidthMil,spec.boardHeightMil,0,0]); if(!outline) throw new Error('board outline polygon failed');
const layerEnum=globalThis.EPCB_LayerId||{{}}; const pcbLayers=await eda.pcb_Layer.getAllLayers(); const topLayer=layerEnum.TOP??pcbLayers.find(item=>item.name==='Top Layer')?.id; const outlineLayer=layerEnum.BOARD_OUTLINE??pcbLayers.find(item=>item.name==='Board Outline Layer')?.id; if(topLayer==null||outlineLayer==null) throw new Error('PCB layer enum is unavailable');
if((await eda.pcb_PrimitivePolyline.getAll('',outlineLayer)).length===0) await eda.pcb_PrimitivePolyline.create('',outlineLayer,outline,0,true);
for(const trace of spec.pcbTraces){{ await eda.pcb_PrimitiveLine.create(trace.net,topLayer,trace.start[0],trace.start[1],trace.end[0],trace.end[1],trace.width,trace.locked); }}
await eda.pcb_Document.commitCommandGroup(group.groupId); }}catch(error){{ try{{ await eda.pcb_Document.rollbackCommandGroup(group.groupId); }}catch(_rollbackError){{}} throw error; }}
await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1000));
const pcbDrc=await eda.pcb_Drc.check(true,false,true); const pcbDetails=await eda.pcb_Drc.check(true,false,true); const pcbState={{components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({{ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()}})),traces:(await eda.pcb_PrimitiveLine.getAll()).map(t=>({{net:t.getState_Net(),start:[t.getState_StartX(),t.getState_StartY()],end:[t.getState_EndX(),t.getState_EndY()],width:t.getState_LineWidth(),locked:t.getState_PrimitiveLock()}}))}};
return {{projectUuid,board,placed,schematicDrc,imported,pcbDrc,pcbDetails,pcbState}};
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
        "pcbComponents": [{"ref": item.ref, "catalogId": item.catalog_id, "xMm": item.x_mm, "yMm": item.y_mm, "rotation": item.rotation, "locked": item.locked, "layer": item.layer} for item in spec.pcb_components],
        "pcbTraces": [{"net": item.net, "startMm": item.start_mm, "endMm": item.end_mm, "widthMil": item.width_mil, "locked": item.locked, "layer": item.layer} for item in spec.pcb_traces],
        "lockedRefs": spec.locked_refs,
        "lockedTraceNets": spec.locked_trace_nets,
    }


