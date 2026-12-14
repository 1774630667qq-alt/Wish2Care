"""Generate a portable instrument panel bound to actual stage bytes."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from .audit.engine import audit_project
from .audit.sbh_fixtures import run_fixture_matrix
from .families.care_mesh_pro import build_care_mesh_pro
from .ir import validate_ir
from .pareto import pareto_candidates
from .pcb_projection import project_pcb, pad_point
from .sim.mixed_signal_theater import run_theater
from .smt_optimizer import optimize_smt_boards
from .z3_architect import solve_family_architecture
from .workbench_view import HTML
from tools.eda_boundary.native_records import effective_records
from tools.eda_boundary.native_review import observed_summary

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / "designs/staging/care_mesh_pro_v2"


def _parse_epcb2(path: Path) -> dict:
    return project_pcb(path)


def _points(boards) -> list[dict]:
    """Five design-bound silk targets. A plain same-net pad is not a marker."""
    from .bringup import PROBES, measured_target

    family = build_care_mesh_pro()
    if len(boards) != len(family.boards):
        raise ValueError("incomplete board set")
    result, used = [], set()
    for index, intent in enumerate(family.boards):
        board = boards[index]
        for target in intent.test_points:
            spec = PROBES.get(target.name)
            if (not spec or (spec.board, spec.net, *spec.center) !=
                    (index, target.net, target.x_mm, target.y_mm)):
                raise ValueError("unbound target in family: " + target.name)
            part, pad, marker = measured_target(board, spec)
            if (index, marker["id"]) in used or pad_point(part, pad) != spec.center:
                raise ValueError(f"{target.name}: duplicate or displaced physical target")
            used.add((index, marker["id"]))
            x, y = spec.center
            value = (target.expected_voltage + " " + target.tolerance).strip()
            result.append({"board": index, "name": target.name, "net": target.net, "x": x, "y": y,
                           "pad": spec.point, "target": value, "pad_id": pad["native_id"],
                           "marker_id": marker["id"], "dedicated_pad": False, "access_verified": False})
    if len(used) != len(PROBES) or len(used) != sum(len(b.get("markers", [])) for b in boards):
        raise ValueError("unmatched native target")
    return result


def _outline(board):
    paths = board["outlines"]
    if len(paths) != 1:
        raise ValueError("missing or ambiguous board outline")
    points = [n for n in paths[0] if not isinstance(n, str)]
    return [round(max(axis) - min(axis), 2) for axis in (points[::2], points[1::2])]


def _panel(path: Path) -> list[dict]:
    result, modes = [], set()
    rows = effective_records(path, "PANEL")
    canvas = [b for h,b in rows if h["type"] == "CANVAS"]
    imprinted = len(canvas) == 1 and (canvas[0].get("width"), canvas[0].get("height")) == ("200mm","300mm")
    if imprinted:
        from tools.eda_boundary.panel_print_readback import logical_rows
        rows = logical_rows(rows)
    for header, body in rows:
        if header["type"] not in {"POLY", "STRING"}:
            continue
        m = body["matrix"]
        if len(m) != 6:
            raise ValueError("invalid affine panel matrix")
        legacy = m[:4] == [1, 0, 0, 1]
        if not legacy and not (m[:2] == [1, 0] and m[3:5] == [0, 1]):
            raise ValueError("unsupported panel transform")
        modes.add(legacy)
        common = {"layer": body["layer"], "name": body["name"], "legacy": legacy,
                  "id": header["id"], "z": body.get("zIndex", 0)}
        if header["type"] == "POLY":
            if m != ([1, 0, 0, 1, 0, 0] if legacy else [1, 0, 0, 0, 1, 0]):
                raise ValueError("unsupported panel polygon placement")
            paths = body["ploys"]
            if legacy:
                if len(paths) != 1:
                    raise ValueError("unknown legacy panel nesting")
                paths = paths[0]
            if not paths or not all(isinstance(p, list) and len(p) >= 4 and
                                    all(type(v) in (int, float) or v in ("L", "Z", "M", "A", "C", "Q")
                                        for v in p) for p in paths):
                raise ValueError("invalid panel contours")
            result.append(dict(common, points=paths[0], cuts=paths[1:],
                               fill=body["fillColor"] or "none", stroke=body["strokeColor"] or "none",
                               width=body.get("strokeWidth", .8)))
        else:
            result.append(dict(common, text=body["value"], xy=m[4:] if legacy else [m[2], m[5]],
                               size=body["fontSize"], fill=body["strokeColor"],
                               bold=bool(body.get("fontWeight"))))
            if imprinted:
                result[-1]["glyphs"] = body["path"]
    if len(modes) != 1:
        raise ValueError("mixed or empty panel dialect")
    return result


def _bom_projection(report):
    """Offline, compact display. Vendor links remain in the gate evidence."""
    if not report or not report.get("native_binding"):
        return None
    summary = {k: report[k] for k in (
        "ok", "positions", "required_ratio", "catalog_only", "embedded_snapshot", "identity_sha256")}
    for key in ("edition", "extended_skus", "extended_count", "supported_source_positions",
                "plan_extended_limit", "plan_limit_met",
                "setup_rmb", "library_sha256", "library_extract_sha256", "supplier_properties_sha256"):
        if key in report:
            summary[key] = report[key]
    summary["native_binding"] = report["native_binding"]["receipt_sha256"]
    summary["conflict_count"] = len(report["class_conflicts"])
    summary["part_mismatches"] = len(report["physical_source_mismatches"])
    return summary


def _bind_edition(stage, native, classes, economic):
    """Admit only a current, complete native run and an independently matched SMT quote."""
    bound = (classes or {}).get("native_binding") or {}
    if not native or native.get("capture") != "R6" or not bound or classes.get("edition") != "R6":
        raise ValueError("incomplete R6 capture")
    sources = {file.relative_to(stage).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
               for file in stage.rglob("*") if file.is_file()}
    if (len(sources) != 17 or native["input_files"] != sources
            or bound["receipt_sha256"] != native["exports_sha256"]
            or bound["netlist_sha256"] != native["evidence_sha256"]):
        raise ValueError("cross-version R6 source or receipt")
    embedded = classes["embedded_snapshot"]
    if (classes["ok"] is not True or classes["class_conflicts"] or classes["physical_source_mismatches"]
            or embedded.get("Basic Part") != classes["catalog_only"]["basic"]
            or embedded.get("Basic Part") != economic["basic_count"]
            or embedded.get("Extended Part") != classes["positions"] - economic["basic_count"]
            or embedded.get("unclassified", 0) or classes["setup_rmb"] != economic["setup_rmb"]
            or classes["positions"] != 138 or classes["positions"] != economic["cost"]
            or sorted(classes["extended_skus"]) != economic["extended_parts"]
            or classes["extended_count"] != economic["unique_extended_count"]):
        raise ValueError("SMT quote and verified BOM differ")
    expected = {"CareCore-Hub": (65, 188, 17), "CareSentinel-Wet": (29, 87, 10),
                "CarePager-Mate": (44, 128, 13)}
    if (native["verified_manufacturing"] is not False or native["pcb_findings"] != 0
            or native["schematic_findings"] != 0 or native["boards"].keys() != expected.keys()
            or any(b["sch_strict"] is not True or b["pcb_strict"] is not True
                   or b["rats"] != 0 or b["sch_findings"] != 0 or b["pcb_findings"] != 0
                   or (b["positions"], b["endpoints"], b["gpio"]) != expected[name]
                   for name, b in native["boards"].items())):
        raise ValueError("R6 native strict checks incomplete")


def _review_input(source: Path, digest: str) -> dict:
    """Check a complete offline family, never a loose directory of unrelated PCBs."""
    from tools.eda_boundary.snapshot_binding import review_snapshot
    return review_snapshot(source, digest)


def _review_destination(source: Path, output: Path) -> Path:
    """Keep the trace and page in their own newly created folder, away from CAD."""
    from eda_adapter.family_builder import _guard
    parent = _guard(output).parent
    if (output.suffix.lower() != ".html" or parent.exists() or not parent.parent.is_dir()
            or parent.is_relative_to(source.parent) or source.is_relative_to(parent)):
        raise ValueError("a new isolated output directory with a .html target is required")
    return parent


def build_workbench(output: str | Path, *, pcb: str | Path | None = None,
                    source: str | Path | None = None, source_sha256: str | None = None) -> dict[str, Any]:
    output = Path(output)
    if (source is None) != (source_sha256 is None) or (source is not None and pcb is not None):
        raise ValueError("use --source and --source-sha256 together, without --pcb")
    stage = STAGING if source is None else Path(source)
    binding = None
    if source is not None:
        binding = _review_input(stage, source_sha256)
        _review_destination(stage, output).mkdir(exist_ok=False)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
    family = build_care_mesh_pro()
    if validate_ir(family):
        raise ValueError("refusing to render an invalid family")
    boards, sums = [], {}
    alt = Path(pcb) if pcb else None
    if alt and (alt.name not in {"PCB1.epcb2", "PCB2.epcb2", "PCB3.epcb2"} or not alt.is_file()):
        raise ValueError("--pcb must identify PCB1.epcb2, PCB2.epcb2 or PCB3.epcb2")
    for idx, intent in enumerate(family.boards, 1):
        path = stage / "pcb" / f"PCB{idx}.epcb2"
        if alt and alt.name == path.name:
            path = alt
        sums[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        actual = _parse_epcb2(path)
        actual.update(name=intent.name, size=_outline(actual), target=[intent.width_mm, intent.height_mm],
                      target_rf=intent.keepouts[0].polygon, target_holes=[vars(h) for h in intent.holes])
        boards.append(actual)
    panel_path = stage / "panel/CareCore-Overlay.epan2"
    sums[panel_path.name] = hashlib.sha256(panel_path.read_bytes()).hexdigest()
    points = _points(boards)
    trace = run_theater(output.parent / "theater-trace.json")
    if not trace.get("ok"):
        raise RuntimeError("No current trace: " + str(trace.get("error", "fleet failure")))
    toolchain = os.environ.get("WISH2CARE_TOOLCHAIN_ROOT")
    cache = Path(toolchain) / "tmp" if toolchain else Path(tempfile.gettempdir())
    with tempfile.TemporaryDirectory(prefix="w2c-audit-", dir=cache) as tmp:
        matrix = run_fixture_matrix(tmp)
    results = []
    for i, board in enumerate(boards, 1):
        file = stage / "pcb" / f"PCB{i}.epcb2"
        report = audit_project(alt if alt and alt.name == file.name else file, ROOT / "firmware/care_mesh_pro")
        results.append({"name": board["name"], "issues": report["violations"]})
    economic = optimize_smt_boards([{"components": [vars(c) for c in b.components]} for b in family.boards])
    z3 = solve_family_architecture()
    evidence = ROOT / "artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics"
    native = None if alt or binding else observed_summary(stage, evidence)
    from tools.eda_boundary.bom_evidence import audit_bom
    classes = None if alt or binding else audit_bom(family, stage, evidence)
    # Historical captures may exercise an unbound preview, but may never be
    # presented as current native status or material classification.
    if not native or native.get("capture") != "R6":
        native = classes = None
    if not alt and not binding and native:
        _bind_edition(stage, native, classes, economic)
        if any(native["input_files"].get(("pcb/" if name.endswith(".epcb2") else "panel/") + name) != digest
               for name, digest in sums.items()):
            raise ValueError("CAD changed during projection")
    payload = {"schema": "wish2care.workbench/v4", "source_sha256": sums, "native_review": native,
               "hardware": boards, "panel": _panel(panel_path), "points": points,
               "waveforms": trace["waveforms"], "timeline": trace["timeline"], "acts": trace["acts"],
               "limits": trace["limits"], "control": trace["zero_power_max_v"],
               "pareto": pareto_candidates(), "economics": economic, "bom_evidence": _bom_projection(classes), "sbh": results,
               "fixtures": matrix["summary"], "architecture": z3, "routing_approved": False}
    payload["trace_sha256"] = hashlib.sha256((output.parent / "theater-trace.json").read_bytes()).hexdigest()
    if binding:
        expected = {Path(k).name: h for k, h in binding["inputs"].items()
                    if k.startswith(("pcb/", "panel/"))}
        if sums != expected or binding != _review_input(stage, source_sha256):
            raise ValueError("pinned family changed during projection")
        payload["offline_snapshot"] = binding
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    signature = hashlib.sha256(data.encode("utf-8")).hexdigest()
    html = HTML.replace("@@HASH@@", signature).replace("@@PAYLOAD@@", data)
    if binding:
        from eda_adapter.family_builder import _guard
        with _guard(output).open("xb") as fp:
            fp.write(html.encode("utf-8"))
        if output.read_bytes() != html.encode("utf-8") or binding != _review_input(stage, source_sha256):
            raise ValueError("unverified output; keep the partial attempt separate")
    else:
        output.write_bytes(html.encode("utf-8"))
    return {"schema": "wish2care.workbench/v3", "artifact_schema": payload["schema"], "output": str(output),
            "test_points": len(points), "boards": len(boards), "external_fetches": 0,
            **({"manifest_sha256": source_sha256} if binding else {}),
            "signals": list(trace["waveforms"]), "payload_sha256": signature,
            "route_counts": [len(b["lines"]) for b in boards], "verified_manufacturing": False}
