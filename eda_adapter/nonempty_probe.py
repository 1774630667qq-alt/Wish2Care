from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from .bridge import BridgeClient, BridgeError, EdaSession


EXPECTED_PROJECT = "Wish2Care 005 Low Voltage Probe"
EXPECTED_BOARD = "Board2"
EXPECTED_PAGE_UUID = "8d0eaa183a048692"
EXPECTED_PCB_UUID = "96aba03cc9e5329c"
BOARD_WIDTH_MM = 60.0
BOARD_HEIGHT_MM = 40.0


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_result(output: Path, result: dict[str, Any]) -> None:
    """Write a result with a digest of the JSON payload before the digest field.

    Hashing the final file would be self-referential because the digest is part
    of that file. The recorded value therefore covers the stable result
    payload, while the evidence manifest covers the final file bytes.
    """
    payload = dict(result)
    payload.pop("outputSha256", None)
    payload.pop("outputSha256Scope", None)
    canonical = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    result["outputSha256"] = _sha256_bytes(canonical)
    result["outputSha256Scope"] = "json_without_outputSha256_and_outputSha256Scope"
    output.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _encode_file(session: EdaSession, expression: str) -> dict[str, Any] | None:
    code = f"""
const file = await ({expression});
if (!file) return null;
const bytes = new Uint8Array(await file.arrayBuffer());
let binary = '';
for (let i = 0; i < bytes.length; i += 32768) binary += String.fromCharCode(...bytes.subarray(i, Math.min(i + 32768, bytes.length)));
return {{name: file.name || 'export.bin', size: file.size, type: file.type || 'application/octet-stream', base64: btoa(binary)}};
"""
    response = session.execute(code)
    return response.get("result")


def _write_export(output_dir: Path, artifact_name: str, encoded: dict[str, Any] | None) -> dict[str, Any]:
    if not encoded or not encoded.get("base64"):
        raise BridgeError(f"EasyEDA returned no data for export {artifact_name}")
    data = base64.b64decode(encoded["base64"])
    path = output_dir / artifact_name
    path.write_bytes(data)
    return {
        "path": str(path),
        "name": artifact_name,
        "sourceName": encoded.get("name"),
        "type": encoded.get("type"),
        "sourceBytes": encoded.get("size"),
        "bytes": len(data),
        "sha256": _sha256_bytes(data),
    }


def _project_data(response: dict[str, Any]) -> dict[str, Any] | None:
    value = response.get("result")
    return value if isinstance(value, dict) else None


def _find_board(project: dict[str, Any]) -> dict[str, Any] | None:
    for item in project.get("data", []):
        if item.get("itemType") == "Board" and item.get("name") == EXPECTED_BOARD:
            return item
    return None


def _drc(session: EdaSession, domain: str) -> dict[str, Any]:
    if domain == "schematic":
        details = session.execute("return await eda.sch_Drc.check(true,false,true);").get("result")
        passed = session.execute("return await eda.sch_Drc.check(true,false,false);").get("result")
    else:
        details = session.execute("return await eda.pcb_Drc.check(true,false,true);").get("result")
        passed = session.execute("return await eda.pcb_Drc.check(true,false,false);").get("result")
    return {"boolean": bool(passed), "details": details}


def _run_probe(session: EdaSession, output_dir: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "schema": "wish2care.eda-adapter-nonempty-probe/v1",
        "temporaryProject": EXPECTED_PROJECT,
        "board": EXPECTED_BOARD,
        "checks": [],
        "exports": [],
        "errors": [],
    }

    result["connection"] = session.connect()
    result["checks"].append({"name": "bridge", "status": "pass"})

    project_response = session.project_info()
    project = _project_data(project_response)
    result["project"] = project
    if not project:
        raise BridgeError("No current project is open in the selected EasyEDA window")
    project_name = project.get("friendlyName") or project.get("name")
    if project_name != EXPECTED_PROJECT:
        raise BridgeError(f"Selected project is {project_name!r}, expected disposable {EXPECTED_PROJECT!r}")
    if "carenode-mini" in str(project_name).lower():
        raise BridgeError("Formal CareNode-Mini project is never accepted by this probe")
    result["checks"].append({"name": "temporary_project_guard", "status": "pass", "project": project_name})

    board = _find_board(project)
    if not board:
        raise BridgeError(f"Disposable project does not contain {EXPECTED_BOARD}")
    page = (board.get("schematic") or {}).get("page", [{}])[0]
    page_uuid = page.get("uuid") or EXPECTED_PAGE_UUID
    pcb_uuid = (board.get("pcb") or {}).get("uuid") or EXPECTED_PCB_UUID
    result["documents"] = {"pageUuid": page_uuid, "pcbUuid": pcb_uuid}

    session.execute(
        "await eda.dmt_EditorControl.openDocument(" + json.dumps(page_uuid) + "); "
        "const ready=await eda.dmt_EditorControl.waitForDocumentReady(" + json.dumps(page_uuid) + ",60000); "
        "if(!ready) throw new Error('schematic document did not become ready'); return ready;"
    )
    schematic_drc = _drc(session, "schematic")
    result["schematicDrc"] = schematic_drc
    result["checks"].append(
        {
            "name": "schematic_drc_positive",
            "status": "pass" if schematic_drc["boolean"] and schematic_drc["details"] == [] else "blocked",
            "drc": schematic_drc,
        }
    )
    encoded = _encode_file(session, "eda.sch_ManufactureData.getPngFile('Wish2Care005_Schematic',{width:1600})")
    result["exports"].append(_write_export(output_dir, "schematic.png", encoded))
    encoded = _encode_file(session, "eda.sch_ManufactureData.getBomFile('Wish2Care005_Schematic_BOM','csv')")
    result["exports"].append(_write_export(output_dir, "schematic-bom.csv", encoded))
    encoded = _encode_file(session, "eda.sch_ManufactureData.getNetlistFile('Wish2Care005_Schematic_Netlist')")
    result["exports"].append(_write_export(output_dir, "schematic-netlist.net", encoded))

    session.execute(
        "await eda.dmt_EditorControl.openDocument(" + json.dumps(pcb_uuid) + "); "
        "const ready=await eda.dmt_EditorControl.waitForDocumentReady(" + json.dumps(pcb_uuid) + ",60000); "
        "if(!ready) throw new Error('PCB document did not become ready'); return ready;"
    )
    board_state = session.execute(
        """
const info=await eda.dmt_SelectControl.getCurrentDocumentInfo();
const polys=await eda.pcb_PrimitivePolyline.getAll();
const lines=await eda.pcb_PrimitiveLine.getAll();
const components=await eda.pcb_PrimitiveComponent.getAll();
const pads=await eda.pcb_PrimitivePad.getAll();
const outline=polys.find(p=>p.getState_Layer()===11);
return {
  info,
  componentCount:components.length,
  padCount:pads.length,
  trackCount:lines.length,
  outlineCount:polys.filter(p=>p.getState_Layer()===11).length,
  outlineId:outline?.getState_PrimitiveId(),
  outlineSource:outline?.getState_Polygon().getSource(),
  components:components.map(c=>({id:c.getState_PrimitiveId(),designator:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y()})),
  nets:[...new Set(pads.map(p=>p.getState_Net()).filter(Boolean))].sort()
};
"""
    ).get("result")
    result["pcbState"] = board_state
    source = (board_state or {}).get("outlineSource") or []
    coordinates = [float(item) for item in source if isinstance(item, (int, float))]
    xs = coordinates[0::2]
    ys = coordinates[1::2]
    width_mil = max(xs) - min(xs) if xs else 0.0
    height_mil = max(ys) - min(ys) if ys else 0.0
    dimensions = {"widthMm": width_mil * 0.0254, "heightMm": height_mil * 0.0254, "source": source}
    result["boardOutline"] = dimensions
    outline_ok = (
        abs(dimensions["widthMm"] - BOARD_WIDTH_MM) < 0.01
        and abs(dimensions["heightMm"] - BOARD_HEIGHT_MM) < 0.01
        and (board_state or {}).get("componentCount", 0) > 0
        and (board_state or {}).get("padCount", 0) > 0
        and (board_state or {}).get("trackCount", 0) > 0
    )
    result["checks"].append({"name": "pcb_nonempty_and_60x40mm", "status": "pass" if outline_ok else "blocked", "dimensions": dimensions, "pcbState": board_state})

    clean_drc = _drc(session, "pcb")
    result["pcbDrcClean"] = clean_drc
    result["checks"].append(
        {
            "name": "pcb_drc_positive",
            "status": "pass" if clean_drc["boolean"] and clean_drc["details"] == [] else "blocked",
            "drc": clean_drc,
        }
    )

    violation = session.execute(
        "const p=await eda.pcb_PrimitiveLine.create('VBUS',1,1000,250,1000,350,10,false); "
        "if(!p) throw new Error('failed to create DRC negative probe track'); "
        "await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1500)); "
        "return {id:p.getState_PrimitiveId(),drc:(await eda.pcb_Drc.check(true,false,true))};"
    ).get("result")
    if not violation or not violation.get("id"):
        raise BridgeError("Negative PCB DRC probe did not create a track")
    negative_drc = {"boolean": False, "details": violation.get("drc")}
    result["pcbDrcNegative"] = negative_drc
    result["checks"].append(
        {
            "name": "pcb_drc_negative",
            "status": "pass" if violation.get("drc") else "blocked",
            "violationId": violation.get("id"),
            "drc": violation.get("drc"),
        }
    )
    cleanup = session.execute(
        "const deleted=await eda.pcb_PrimitiveLine.delete(" + json.dumps([violation["id"]]) + "); "
        "const saved=await eda.pcb_Document.save(); await new Promise(r=>setTimeout(r,1500)); "
        "return {deleted,saved,drc:(await eda.pcb_Drc.check(true,false,true))};"
    ).get("result")
    result["pcbDrcCleanup"] = cleanup
    if not cleanup or not cleanup.get("deleted") or cleanup.get("drc") != []:
        raise BridgeError(f"Negative PCB DRC cleanup did not restore a clean board: {cleanup}")
    result["checks"].append({"name": "pcb_drc_negative_cleanup", "status": "pass", "cleanup": cleanup})

    encoded = _encode_file(session, "eda.pcb_ManufactureData.getBomFile('Wish2Care005_PCB_BOM','csv')")
    result["exports"].append(_write_export(output_dir, "pcb-bom.csv", encoded))
    encoded = _encode_file(session, "eda.pcb_ManufactureData.getNetlistFile('Wish2Care005_PCB_Netlist')")
    result["exports"].append(_write_export(output_dir, "pcb-netlist.net", encoded))
    encoded = _encode_file(session, "eda.pcb_ManufactureData.getGerberFile('Wish2Care005_Gerber')")
    result["exports"].append(_write_export(output_dir, "gerber.zip", encoded))
    encoded = _encode_file(session, "eda.pcb_ManufactureData.getPickAndPlaceFile('Wish2Care005_PickAndPlace','csv')")
    result["exports"].append(_write_export(output_dir, "pick-and-place.csv", encoded))
    encoded = _encode_file(
        session,
        "(async()=>{const i=await eda.dmt_SelectControl.getCurrentDocumentInfo(); await eda.dmt_EditorControl.zoomToAllPrimitives(i.tabId); return await eda.dmt_EditorControl.getCurrentRenderedAreaImage(i.tabId);})()",
    )
    result["exports"].append(_write_export(output_dir, "pcb.png", encoded))
    result["checks"].append({"name": "manufacturing_and_png_exports", "status": "pass", "count": len(result["exports"])})
    return result


def run(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output_dir = output.parent / output.stem
    output_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any]
    try:
        session = EdaSession(BridgeClient(args.bridge_url), window_id=args.window_id)
        result = _run_probe(session, output_dir)
    except (BridgeError, OSError, ValueError, KeyError) as exc:
        result = {
            "schema": "wish2care.eda-adapter-nonempty-probe/v1",
            "temporaryProject": EXPECTED_PROJECT,
            "checks": [{"name": "nonempty_probe", "status": "blocked", "error": str(exc)}],
            "exports": [],
            "errors": [str(exc)],
        }
    _write_result(output, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a guarded non-empty temporary EasyEDA probe")
    parser.add_argument("--bridge-url", default="http://127.0.0.1:49620")
    parser.add_argument("--window-id", default=None)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = run(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if all(check.get("status") != "blocked" for check in result.get("checks", [])) else 2


if __name__ == "__main__":
    raise SystemExit(main())
