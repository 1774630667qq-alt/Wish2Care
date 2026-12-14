"""Prepare an isolated, auditable three-board candidate. Never bind an active editor.

The input is an explicitly pinned 17-file offline snapshot with the real routed
boards, not a single blank schematic or the user's working CAD project. Each
output is fresh. No folder is overwritten, no CLI is launched and no production
archive is promoted by this command. Opening and routing in a verified native
session are separate operations and must supply independent evidence.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
from typing import Any

from tools.eda_boundary.native_records import effective_records
from tools.eda_boundary.panel_geometry import review_panel
from tools.eda_boundary.schematic_certificate import certificate
from tools.eda_boundary.validate_eprj3_bundle import validate_bundle
from wish2care.catalog import CATALOG
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from .panel_synthesizer import synthesize
from .pcb_layout_engine import audit_layout
from .sch_multipage import pages
from .schematic_labels import label_plan, value_delta

ROOT = Path("D:/Wish2Care_Toolchains/tmp")
TITLE = "Wish2Care · CareMesh Pro v2.0"
PANEL = "panel/CareCore-Overlay.epan2"
LEGACY_LIVE = ("WISH2CARE_EDA_SESSION", "WISH2CARE_PROJECT_UUID", "WISH2CARE_PROJECT_ROOT")


def _need(value, reason):
    if not value:
        raise ValueError(reason)


def _sha(p: Path):
    return sha256(p.read_bytes()).hexdigest()


def _json(obj):
    return (json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n").encode()


def _guard(path: Path):
    _need(ROOT.is_absolute() and ROOT.resolve(strict=True) == ROOT and path.is_absolute()
          and ".." not in path.parts and path != ROOT and path.is_relative_to(ROOT)
          and not any(v.casefold() in (".git", "care_node_mini", "care_mesh_pro", "designs")
                      for v in path.parts)
          and all(":" not in k for k in path.parts[1:]), "not a disposable workspace path")
    _need(path.resolve() == path, "noncanonical or redirected path")
    for p in (path, *path.parents):
        _need(not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(), "linked path")
        if p == ROOT:
            break
    if path.is_file():
        _need(path.stat().st_nlink == 1, "hard-linked input")
    return path


def _put(path, data):
    _guard(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with _guard(path).open("xb") as f:
        f.write(data)
    _need(_guard(path).read_bytes() == data, "write/read mismatch")


def _index(folder):
    _guard(folder)
    result = {}
    for path in folder.rglob("*"):
        _guard(path)
        if path.is_file():
            result[path.relative_to(folder).as_posix()] = _sha(path)
        else:
            _need(path.is_dir(), "special entry in project")
    return result


def _standard_names():
    family = build_care_mesh_pro()
    ids = {board.name:i for i,board in enumerate(family.boards, 1)}
    known = {f"pcb/PCB{i}.epcb2" for i in range(1, 4)}
    known.update(f"sch/Schematic{i}/Schematic{i}.ecfg" for i in range(1, 4))
    known.update(f"sch/Schematic{ids[p.board]}/{p.name}.esch2" for p in pages())
    return known | {PANEL}


def verify_visible_identity(created, entries, project: Path, sha: str, visible: int):
    """Pure guard for a separately authorized native operation. Does not invoke it.

    Supply the exact creation receipt and the *full active* registry. A CLI
    default, title match, headless session or foreign window is never enough.
    """
    _guard(project)
    _need(project.suffix == ".eprj3" and project.is_file() and _sha(project) == sha, "project drift")
    _need(type(visible) is int and visible == 1 and len(entries) == 1, "window count")
    entry, = entries
    sid, renderer = created.get("sessionId"), created.get("renderId")
    _need(isinstance(sid, str) and sid.strip() and renderer not in (None, "", False)
          and created.get("headless") is False and entry.get("origin") == "cli"
          and entry.get("sessionId") == sid and entry.get("renderId") == renderer
          and entry.get("headless") is False and entry.get("status") == "alive",
          "session identity")
    for item in (created, entry):
        _need(item.get("path") and _guard(Path(item["path"])) == project, "session path")
    return sid


def _read_source(source, digest):
    _need(_guard(source).name in ("snapshot", "stage") and source.is_dir(), "sealed snapshot required")
    manifest = _guard(source.parent / "manifest.json")
    _need(re.fullmatch("[0-9a-f]{64}", digest) and manifest.is_file() and _sha(manifest) == digest,
          "manifest digest mismatch")
    _need(not _guard(source.parent / "ABORTED.json").exists(), "aborted source")
    receipt = json.loads(manifest.read_bytes())
    source_index = receipt.get("after")
    _need(receipt.get("release") is False and isinstance(source_index, dict)
          and len(source_index) == 17 and source_index == _index(source), "source bytes changed")
    projects = set(source_index) - _standard_names()
    _need(len(projects) == 1, "source inventory mismatch")
    project, = projects
    _need(Path(project).name == project and project.endswith(".eprj3"), "wrong descriptor")
    return source_index, project


def _assert_attributes(source: Path, revised: Path, extra):
    def collect(p):
        return {(h["type"],h.get("id")):v for h,v in effective_records(p,"SCH_PAGE")}
    old, new = collect(source), collect(revised)
    _need(set(new)-set(old) == {("ATTR",k) for k in extra} and not (set(old)-set(new)),
          "unexpected additions or deletions")
    style={"x","y","align","rotation","color","fontSize","fontWeight","fontFamily",
           "valueVisible","keyVisible"}
    for key,v in new.items():
        if key not in old:
            supplied = extra[key[1]]
            _need(v["key"] == "Value" and v["value"] == supplied["value"] and
                  v["parentId"] == supplied["parentId"] and
                  {k for k in set(v) | set(supplied) if v.get(k) != supplied.get(k)} <= style,
                  "unauthorized attribute")
        elif v != old[key]:
            _need(key[0]=="ATTR" and old[key]["key"] in {"NET","Name","Designator","Manufacturer Part","Value"}
                  and {x for x in set(v)|set(old[key]) if v.get(x)!=old[key].get(x)} <= style,
                  "not a display-only change")


def _assemble(source, destination, index, project, *, orthogonal=False):
    graphs = certificate(source)
    _need(validate_bundle(source)["ok"], "incomplete project index")
    output = destination / "stage"
    temp = destination / "metadata-only"
    board_set = build_care_mesh_pro().boards
    evidence = {"before": index, "pages": {}, "boards": {}, "release": False}
    for rel, original in sorted(index.items()):
        path = _guard(source / rel)
        _need(_sha(path)==original, "source drift during build")
        target = output / rel
        if rel == project:
            descriptor = json.loads(path.read_bytes())
            descriptor["name"] = TITLE
            _put(output / (TITLE+".eprj3"), _json(descriptor))
        elif rel == PANEL:
            synthesize(target.parent, template=path)
        elif path.suffix == ".esch2":
            board = board_set[int(path.parent.name[-1])-1]
            raw, extra = value_delta(path, board, CATALOG)
            _need(raw.startswith(path.read_bytes()), "metadata history rewritten")
            _put(temp / rel, raw)
            labels_from = temp / rel
            _assert_attributes(path, labels_from, extra)
            drawing = {}
            if orthogonal:
                from .schematic_motifs import render
                body, drawing = render(labels_from)
                _need(body.startswith(raw), "geometry discarded the source prefix")
                labels_from = destination / "geometry" / rel
                _put(labels_from, body)
            data, plan = label_plan(labels_from)
            _need(data.startswith(labels_from.read_bytes()), "page history rewritten")
            _put(target, data)
            _assert_attributes(labels_from, target, {})
            details = {"value_additions":extra, **plan, "metadata":_sha(temp / rel),
                       "geometry":drawing, "label_input":_sha(labels_from)}
            proof = destination / "pages" / (path.stem+".json")
            _put(proof, _json(details))
            evidence["pages"][rel] = {"summary":_sha(proof), "input_bytes":path.stat().st_size,
                                      "value_count":len(extra), "labels":plan["nets"],
                                      "visible_intent":plan["visible"], "metadata":details["metadata"]}
        else:
            # Never synthesize or silently change native routes in a label pass.
            _put(target, path.read_bytes())
    after = certificate(output)
    if orthogonal:
        from tools.eda_boundary.orthogonal_audit import assess
        firmware = Path(__file__).resolve().parents[1] / "firmware/care_mesh_pro"
        result = assess(source, output, firmware)
        _need(result["presentation_and_pins"] and result["graph_before"] == graphs["graph_sha256"]
              and result["graph_after"] == after["graph_sha256"], "geometry audit disagreement")
        file = destination / "checks/motifs.json"
        _put(file, _json(result))
        evidence["motifs"] = {k:result[k] for k in ("tally", "directional_symbols_unconfirmed",
                                                     "conventions_complete", "native_drc")}
        evidence["motifs"]["sha256"] = _sha(file)
    else:
        _need(after == graphs, "graph, alias, port, assignment, NC, device or PCB change")
    evidence["graph"] = {"sha256":after["graph_sha256"], "counts":after["totals"],
                         "native_drc":"not run by offline builder"}
    evidence["panel"] = review_panel(output / PANEL, output / "pcb/PCB1.epcb2")
    for n, board in enumerate(board_set,1):
        file = output / f"pcb/PCB{n}.epcb2"
        _need(_sha(file) == index[f"pcb/PCB{n}.epcb2"], "changed native board")
        facts = audit_layout(file,f"PCB{n}")
        evidence["boards"][board.name] = {"screen":facts["checks"], "counts":facts["counts"],
                                        "unchanged_pcb_sha256":_sha(file)}
        _put(destination / "checks" / f"PCB{n}.json", _json(facts))
    validation = validate_bundle(output)
    _need(validation["ok"], "native document index mismatch")
    _put(destination / "checks/bundle.json", _json(validation))
    evidence["after"] = _index(output)
    _need(len(evidence["after"]) == 17 and _index(source)==index, "file set changed")
    return evidence


def run(*, source: Path | None = None, source_sha256: str | None = None,
        destination: Path | None = None, output: Path | None = None,
        orthogonal: bool = False) -> dict[str, Any]:
    if not source or not source_sha256 or not destination:
        raise ValueError("build-family-eda requires --source, --source-sha256 and --destination")
    if any(os.environ.get(key) for key in LEGACY_LIVE):
        raise ValueError("live session / project parameters are not accepted for offline assembly")
    _need(_guard(destination).parent.is_dir() and not destination.exists(), "fresh destination required")
    _need(not destination.is_relative_to(source.parent) and not source.is_relative_to(destination),
          "source overlap")
    summary = output or destination / "build-summary.json"
    _need(_guard(summary).parent == destination and summary.suffix.lower()==".json"
          and summary.name.casefold() not in {"manifest.json","attempt.json","aborted.json"},
          "output must be a new sibling report inside destination")
    index, project = _read_source(source,source_sha256)
    destination.mkdir(exist_ok=False)
    try:
        _put(destination/"attempt.json",_json({"source_manifest":source_sha256,"release":False}))
        evidence = _assemble(source,destination,index,project, **({"orthogonal":True} if orthogonal else {}))
        evidence["orthogonal"] = bool(orthogonal)
        _need(_read_source(source,source_sha256)==(index,project), "source changed before sealing")
        evidence.update(schema="wish2care.family-builder/v2", source_manifest=source_sha256,
                        projectUuid=None, stagingRoot=str(destination/"stage"), native_session=False,
                        requires=["strict native file validation", "live document and project binding",
                                  "schematic and PCB DRC", "native render", "independent review"])
        _put(summary,_json(evidence))
        _put(destination/"manifest.json",_json(evidence))
        return evidence
    except Exception as exc:
        _put(destination/"ABORTED.json",_json({"failure":type(exc).__name__,"release":False,
                                              "retry":"keep partial evidence, use a fresh directory"}))
        raise


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--source-sha256", required=True)
    p.add_argument("--destination", type=Path, required=True)
    p.add_argument("--output", "-o", type=Path)
    p.add_argument("--orthogonal", action="store_true")
    print(json.dumps(run(**vars(p.parse_args())),ensure_ascii=False,indent=2))
