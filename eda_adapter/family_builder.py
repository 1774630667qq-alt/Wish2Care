"""Live three-board CareMesh Pro staging builder.

The declarative family IR remains the source of truth.  This module translates
it into the existing guarded EasyEDA document script and keeps all live
exchange files outside the repository.  The command is intentionally explicit
about the disposable staging project and never targets the archived board.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from wish2care.catalog import CATALOG
from wish2care.families.care_mesh_pro import build_care_mesh_pro

from .builder import (
    BodyBBox,
    BoardBuildSpec,
    PcbComponentSpec,
    SchematicComponentSpec,
    build_stage_script,
    export_stage,
    spec_to_dict,
)
from .pcb_placer import place_components

CLI_PATH = Path(r"E:\lceda-pro\lceda-pro.exe")
SESSION = os.environ.get("WISH2CARE_EDA_SESSION", "17329c9e-6293-444a-bf03-93bda8e998da")
PROJECT_UUID = os.environ.get("WISH2CARE_PROJECT_UUID", "9dd7b02550ae131d717616133b8346ef87852b1bf0e39beb97235347cdca3339")
PROJECT_ROOT = Path(os.environ.get("WISH2CARE_PROJECT_ROOT", r"C:\Users\17746\Documents\LCEDA-Pro\projects\Wish2Care CareMesh-Pro Staging 030"))
EVIDENCE_ROOT = Path("artifacts/eda_boundary_probe/030-m6-m7-live-easyeda-closure")


def _invoke(code: str, *, timeout: int = 600_000) -> dict[str, Any]:
    tmp = Path(r"D:\Wish2Care_Toolchains\tmp\030-live-invoke.js")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(code, encoding="utf-8")
    completed = subprocess.run(
        [str(CLI_PATH), "invoke", "--session", SESSION, "--code-file", str(tmp), "--timeout", str(timeout)],
        capture_output=True,
        text=True,
        timeout=max(timeout / 1000 + 60, 120),
    )
    raw = completed.stdout.strip()
    if not raw:
        raise RuntimeError(f"EasyEDA invoke returned no JSON: {completed.stderr}")
    payload = json.loads(raw)
    if not payload.get("ok"):
        raise RuntimeError(f"EasyEDA invoke failed: {payload}")
    return payload.get("value") or {}


def _component_body(catalog_id: str, x: float, y: float) -> BodyBBox:
    item = CATALOG[catalog_id]
    # The live library symbol controls the rendered body.  These small
    # audited envelopes reserve the pin-channel grid without inventing a
    # package-sized schematic body box.
    width = 1.0
    height = 1.0
    if catalog_id == "mcu_esp32_wroom_32u":
        width, height = 180.0, 270.0
    return BodyBBox(x - width / 2, y - height / 2, x + width / 2, y + height / 2)


def _schematic_positions(board: Any) -> dict[str, tuple[float, float]]:
    """Pack symbols on the A4 page with an explicit MCU exclusion pocket."""
    # Keep the complete symbol envelopes inside the A4 drawing sheet.  The
    # USB-C and multi-pin connector symbols extend well beyond their body
    # center, so the previous 75/46 origin put pins outside the sheet and
    # caused real EasyEDA OBJECTOUTSIDESHEET warnings.
    xs = [85 + 145 * i for i in range(8)]
    # Keep real connector and diode pin envelopes inside the A4 sheet.  The
    # ESP32-WROOM-32U uses a runtime-safe placement override in builder.py.
    ys = [45 + 80 * i for i in range(10)]
    mcu = next((c for c in board.components if c.catalog_id == "mcu_esp32_wroom_32u"), None)
    reserved = {(xs[4], ys[5])}
    if mcu:
        reserved = {(x, y) for x in xs for y in ys if abs(x - xs[4]) < 181 and abs(y - ys[5]) < 185}
    slots = [(x, y) for y in ys for x in xs if (x, y) not in reserved]
    if mcu:
        positions = {mcu.ref: (xs[4], ys[5])}
        slots = [(x, y) for x, y in slots if (x, y) != positions[mcu.ref]]
    else:
        positions = {}
    for component, slot in zip((c for c in board.components if c.ref not in positions), slots):
        positions[component.ref] = slot
    if len(positions) != len(board.components):
        raise ValueError(f"not enough schematic slots for {board.name}")
    return positions


def make_spec(board: Any) -> BoardBuildSpec:
    positions = _schematic_positions(board)
    packed = place_components(
        [
            {
                "ref": component.ref,
                "x_mm": component.x_mm,
                "y_mm": component.y_mm,
                "courtyard": component.courtyard,
            }
            for component in board.components
        ],
        width_mm=board.width_mm,
        height_mm=board.height_mm,
        margin_mm=0.6,
    )
    packed_by_ref = {item["ref"]: item for item in packed}
    schematic = tuple(
        SchematicComponentSpec(
            ref=c.ref,
            catalog_id=c.catalog_id,
            x=positions[c.ref][0],
            y=positions[c.ref][1],
            body_bbox=_component_body(c.catalog_id, positions[c.ref][0], positions[c.ref][1]),
            rotation=int(c.rotation_deg),
        )
        for c in board.components
    )
    connections = tuple(
        (net.name, tuple(tuple(pin.split(".", 1)) for pin in net.pins))
        for net in board.nets
    )
    pcb = tuple(
        PcbComponentSpec(
            c.ref,
            c.catalog_id,
            packed_by_ref[c.ref]["x_mm"],
            packed_by_ref[c.ref]["y_mm"],
            int(c.rotation_deg),
            locked=True,
        )
        for c in board.components
    )
    return BoardBuildSpec(
        project_name="Wish2Care CareMesh-Pro Staging 030",
        board_name=board.name,
        board_width_mm=board.width_mm,
        board_height_mm=board.height_mm,
        schematic_components=schematic,
        pcb_components=pcb,
        locked_refs=tuple(c.ref for c in board.components),
        schematic_connections=connections,
        hardware_version="care-mesh-pro-v2-staging-030",
        allow_custom_outline=True,
    )


def _rename_and_create_boards() -> dict[str, Any]:
    code = """
const project=await eda.dmt_Project.getCurrentProjectInfo();
if(!project || project.uuid!==%s) throw new Error('wrong staging project');
const boards=(project.data||[]).filter(x=>x.itemType==='Board');
const first=boards[0];
if(first && first.name!=='CareCore-Hub') await eda.dmt_Board.modifyBoardName(first.name,'CareCore-Hub');
let current=await eda.dmt_Project.getCurrentProjectInfo();
let named=(current.data||[]).filter(x=>x.itemType==='Board');
for(const name of ['CareSentinel-Wet','CarePager-Mate']){
  if(!named.some(x=>x.name===name)){
    const created=await eda.dmt_Board.createBoard();
    if(!created) throw new Error('createBoard failed for '+name);
    if(created!==name && !(await eda.dmt_Board.modifyBoardName(created,name))) throw new Error('rename failed '+name);
    await eda.dmt_Project.waitForReady(%s,60000);
    current=await eda.dmt_Project.getCurrentProjectInfo();
    named=(current.data||[]).filter(x=>x.itemType==='Board');
  }
}
return {project:await eda.dmt_Project.getCurrentProjectInfo(),boards:await eda.dmt_Board.getAllBoardsInfo()};
""" % (json.dumps(PROJECT_UUID), json.dumps(PROJECT_UUID))
    return _invoke(code)


def _create_panel() -> dict[str, Any]:
    code = """
const project=await eda.dmt_Project.getCurrentProjectInfo();
let panel=(project.data||[]).find(x=>x.itemType==='Panel' && x.name==='CareCore-Overlay');
if(!panel){ const uuid=await eda.dmt_Panel.createPanel(); if(!uuid) throw new Error('createPanel failed'); await new Promise(r=>setTimeout(r,1500)); await eda.dmt_Panel.modifyPanelName(uuid,'CareCore-Overlay'); }
const p=await eda.dmt_Project.getCurrentProjectInfo();
const target=(p.data||[]).find(x=>x.itemType==='Panel' && x.name==='CareCore-Overlay');
if(!target) throw new Error('panel missing');
const tab=await eda.dmt_EditorControl.openDocument(target.uuid); if(!await eda.dmt_EditorControl.waitForDocumentReady(tab,60000)) throw new Error('panel not ready');
const capabilities={rectangleApi:typeof eda.pnl_PrimitiveRectangle==='object',textApi:typeof eda.pnl_PrimitiveText==='object'};
const saved=await eda.pnl_Document.save();
return {panel:target,saved,capabilities,geometry:'unavailable-in-4.1.126-runtime'};
"""
    return _invoke(code)


def _create_schematic_pages() -> dict[str, Any]:
    code = """
const names={"CareCore-Hub":["P1_Power_ZeroReset_UPS","P2_ESP32_Core_Debug","P3_DualRange_CT_And_EOLR_AFE","P4_RS485_I2C_Actuators"],"CareSentinel-Wet":["P1_Battery_LDO_ESP32","P2_SHT30_Water_Door_Radar"],"CarePager-Mate":["P1_USB_UPS_LDO","P2_ESP32_RS485","P3_Warble_Vib_QuadLED_ACK"]};
let project=await eda.dmt_Project.getCurrentProjectInfo(); const result={};
for(const [boardName,titles] of Object.entries(names)){
  project=await eda.dmt_Project.getCurrentProjectInfo(); const board=(project.data||[]).find(x=>x.itemType==='Board'&&x.name===boardName); if(!board) throw new Error('missing board '+boardName);
  const schematic=board.schematic; let pages=[...(schematic.page||[])];
  for(let i=pages.length;i<titles.length;i++){ const uuid=await eda.dmt_Schematic.createSchematicPage(schematic.uuid); if(!uuid) throw new Error('create page failed '+boardName); await eda.dmt_Project.waitForReady(project.uuid); project=await eda.dmt_Project.getCurrentProjectInfo(); const refreshed=(project.data||[]).find(x=>x.itemType==='Board'&&x.name===boardName); pages=[...(refreshed.schematic.page||[])]; }
  const pageResults=[];
  for(let i=0;i<titles.length;i++){ const page=pages[i]; await eda.dmt_Schematic.modifySchematicPageName(page.uuid,titles[i]); const tab=await eda.dmt_EditorControl.openDocument(page.uuid); if(!await eda.dmt_EditorControl.waitForDocumentReady(tab,60000)) throw new Error('page not ready '+titles[i]); const rects=await eda.sch_PrimitiveRectangle.getAll(); if(!rects.length) await eda.sch_PrimitiveRectangle.create(40,40,1080,700,12,0,'#3973a8','none',3,0,null); const texts=await eda.sch_PrimitiveText.getAll(); if(!texts.length) await eda.sch_PrimitiveText.create(70,75,titles[i],0,'#16324f','Arial',24,true,false,false,1); await eda.sch_Document.save(); pageResults.push({uuid:page.uuid,name:titles[i],rectangles:(await eda.sch_PrimitiveRectangle.getAll()).length}); }
  result[boardName]=pageResults;
}
return result;
"""
    return _invoke(code)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _copy_staging() -> Path:
    destination = Path("designs/staging/care_mesh_pro_v2")
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    for item in PROJECT_ROOT.iterdir():
        if item.name == "eprj3-intro.md":
            continue
        target = destination / item.name
        if item.is_dir(): shutil.copytree(item, target)
        else: shutil.copy2(item, target)
    return destination


def run() -> dict[str, Any]:
    family = build_care_mesh_pro()
    specs = {board.name: make_spec(board) for board in family.boards}
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    tree = _rename_and_create_boards()
    _write_json(EVIDENCE_ROOT / "s1-project-tree.json", tree)
    pages = _create_schematic_pages()
    _write_json(EVIDENCE_ROOT / "s1-schematic-pages.json", pages)
    panel = _create_panel()
    _write_json(EVIDENCE_ROOT / "boards" / "CareCore-Overlay" / "panel-build.json", panel)
    report: dict[str, Any] = {"schema": "wish2care.family-builder/v1", "projectUuid": PROJECT_UUID, "boards": {}}
    for name, spec in specs.items():
        board_dir = EVIDENCE_ROOT / "boards" / name
        board_dir.mkdir(parents=True, exist_ok=True)
        _write_json(board_dir / "spec.json", spec_to_dict(spec))
        stages: dict[str, Any] = {}
        for phase in ("schematic_place", "schematic_flags"):
            script = build_stage_script(spec, project_uuid=PROJECT_UUID, phase=phase)
            stages[phase] = _invoke(script, timeout=900_000)
            _write_json(board_dir / f"{phase}.json", stages[phase])
        signal_count = sum(len(endpoints) for _, endpoints in spec.schematic_connections)
        signal_batches = []
        for start in range(0, signal_count, 8):
            end = min(signal_count, start + 8)
            script = build_stage_script(
                spec,
                project_uuid=PROJECT_UUID,
                phase="schematic_signals",
                append_signals=start > 0,
                signal_range=(start, end),
            )
            signal_batches.append(_invoke(script, timeout=900_000))
        stages["schematic_signals"] = {
            "batchCount": len(signal_batches),
            "signalCount": signal_count,
            "batches": signal_batches,
        }
        _write_json(board_dir / "schematic_signals.json", stages["schematic_signals"])
        for phase in ("schematic_drc", "pcb"):
            script = build_stage_script(spec, project_uuid=PROJECT_UUID, phase=phase)
            stages[phase] = _invoke(script, timeout=900_000)
            _write_json(board_dir / f"{phase}.json", stages[phase])
        report["boards"][name] = stages
    staging = _copy_staging()
    report["stagingRoot"] = str(staging)
    _write_json(EVIDENCE_ROOT / "family-builder-report.json", report)
    return report


if __name__ == "__main__":
    result = run()
    print(json.dumps({"projectUuid": result["projectUuid"], "boards": list(result["boards"]), "stagingRoot": result["stagingRoot"]}, ensure_ascii=False, indent=2))
