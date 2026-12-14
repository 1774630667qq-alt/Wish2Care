"""Source-bound audit of isolated visible native checks. No editor calls."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path


def _digest(blob):
    return hashlib.sha256(blob).hexdigest()


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _read(path, expected=None):
    blob = path.read_bytes()
    _require(len(blob) <= 500_000, "oversized proof")
    if expected is not None:
        _require(_digest(blob) == expected, f"{path.name}: wrong digest")
    return json.loads(blob)


def _receipt(archive, proof, label):
    row = proof["checks"][label]
    _require(row["exit"] == 0 and row["outer_ok"] is True and row["start"] < row["end"],
             f"{label}: native call did not succeed")
    _require(Path(label).name == label, "invalid operation")
    record = _read(archive / "native-checks-r2" / (label + ".json"), row["raw_envelope_sha256"])
    _require(record["action"] == label and all(record[k] == row[k] for k in (
        "code_sha256", "exit", "outer_ok", "start", "end", "elapsed_ms", "timeout_ms")),
        f"{label}: inconsistent receipt")
    return record["value"]


def captured_session(stage, archive):
    """A closed *historical* isolated session, not a current active-session query."""
    proof = _read(archive / "native-visible-r2.json")
    last = _read(archive / "native-postflight-r2.json")
    hashes = {p.relative_to(stage).as_posix(): _digest(p.read_bytes()) for p in stage.rglob("*")
              if p.is_file() and p.suffix in (".esch2", ".epcb2", ".epan2", ".ecfg", ".eprj3")}
    _require(len(hashes) == 17 and hashes == proof["inputs"], "R2 source changed")
    _require(proof["native_version"] == "4.1.126" and proof["app_sha256"] ==
             "6595d03d5a4416fd7390bb07269384df3151a276d9aa2f345e2babed9f0633f4", "unrecognized client")
    _require(proof["opened"] is True and proof["open_exit"] == 0
             and proof["preflight"] == "OFFLINE/0 active/0 visible", "preflight missing")
    binding = proof["binding"]
    _require(all(binding.get(k) is True for k in ("session_id_match", "render_id_match", "path_match"))
             and binding["origin"] == "cli" and binding["headless"] is False
             and binding["visible"] == binding["active"] == 1 and binding["input_count"] == 17,
             "ambiguous session binding")
    focus = _receipt(archive, proof, "focused-page")
    project = _receipt(archive, proof, "project-binding")
    _require(all(focus[k] is True for k in ("documentPresent", "pageMatches", "hasTab", "hasParent"))
             and all(project[k] is True for k in ("focus", "parentMatches", "hasUUID", "hubContainsPage"))
             and project["boardCount"] == 3, "unverified original focus")
    _require(last["initial_open_utc"] == proof["open_utc"] and last["ownership_confirmed"] is True
             and last["active_before"] == last["visible_before"] == 1 and last["closed"] is True
             and last["remaining_sessions"] == last["visible_after"] == last["close_exit"] == 0
             and last["close_outer_ok"] is True, "unverified shutdown")
    t = datetime.fromisoformat
    _require(proof["api_receipts"] == len(proof["checks"]) and
             all(t(proof["open_utc"]) < t(row["start"]) < t(row["end"])
                 < t(last["verified_utc"]) < t(last["end"]) and row["exit"] == 0 and row["outer_ok"] is True
                 for row in proof["checks"].values()), "unbound check chronology")
    return proof, last


def _pcb_leaves(nodes):
    _require(isinstance(nodes, list), "PCB DRC is not the expected tree")
    rows = []
    for group in nodes:
        if "list" in group:
            nested = _pcb_leaves(group["list"])
            _require(type(group["count"]) is int and len(nested) == group["count"] and nested,
                     "invalid PCB branch or total")
            rows.extend(nested)
        else:
            _require(group.get("errorType") and group.get("ruleName") and group.get("globalIndex"),
                     "invalid PCB leaf")
            rows.append((group["errorType"], group["ruleName"], group["globalIndex"]))
    _require(len(rows) == len(set(rows)), "duplicate PCB findings")
    return rows


def _sch_leaves(groups, pages):
    _require(isinstance(groups, list), "schematic DRC is not the expected array")
    leaves = set()
    for group in groups:
        _require(group.get("type") and group.get("rule") and group.get("primitives"),
                 "schematic DRC group has no primitives")
        for row in group["primitives"]:
            key = (group["rule"], row["sheet"], row["primitiveId"])
            _require(row["sheet"] in pages and row["primitiveId"] and key not in leaves,
                     "unknown or duplicate primitive")
            leaves.add(key)
    return leaves


def _board_info(profile, kind, uid):
    if kind == "PCB":
        doc = profile["pcbs"][uid]
        return profile["boards"][doc["board"]]["title"], {uid}
    parent = profile["sheets"][uid]["schematic_uuid"]
    doc = profile["schematics"][parent]
    return (profile["boards"][doc["board"]]["title"],
            {k for k, v in profile["sheets"].items() if v["schematic_uuid"] == parent})


def read_drc(stage, archive, kind):
    """Count actual leaves. Schematic API covers the active schematic, not one page."""
    expected = {"PCB": 3, "SCH_PAGE": 9}[kind]
    report = {"ok": False, "bound": False, "verified": 0, "expected": expected, "boards": {}}
    try:
        if (archive / "r6-captures/readback.json").is_file():
            from tools.eda_boundary.native_r6_review import status
            observed, _ = status(stage, archive)
            for i, (name, board) in enumerate(observed["boards"].items()):
                pcb = kind == "PCB"
                result = {"strict": board["pcb_strict" if pcb else "sch_strict"],
                          "findings": board["pcb_findings" if pcb else "sch_findings"], "rules": {}}
                if pcb:
                    result["ratlines"] = board["rats"]
                else:
                    result["focus_count"] = (4, 2, 3)[i]
                report["boards"][name] = result
            report.update(bound=True, verified=expected, total_findings=sum(
                b["findings"] for b in report["boards"].values()), capture="R6",
                evidence_sha256=observed["evidence_sha256"])
            report["ok"] = len(report["boards"]) == 3 and all(
                b["strict"] and not b["findings"] and not b.get("ratlines") for b in report["boards"].values())
            return report
        proof, _ = captured_session(stage, archive)
        profile = _read(next(stage.glob("*.eprj3")))["profile"]
        required = set(profile["pcbs" if kind == "PCB" else "sheets"])
        _require(len(required) == expected and set(proof["results"]) == set(profile["pcbs"]) | set(profile["sheets"]),
                 "document census mismatch")
        report["bound"] = True
        observed, grouped = {}, defaultdict(list)
        for uid in sorted(required):
            row = proof["results"][uid]
            name, scope = _board_info(profile, kind, uid)
            _require(row["kind"] == kind and row["board"] == name and row["ready"] is True
                     and row["focus_retained"] is True, "unverified document focus")
            _require(row["operation"] in proof["checks"] and row["operation"].endswith("-drc")
                     and Path(uid).name == uid, "unbound operation")
            payload = _read(archive / "drc" / (uid + ".json"), row["raw_sha256"])
            _require(payload["doc"] == uid and isinstance(payload["drc"], list)
                     and len(payload["drc"]) == row["group_count"], "wrong DRC payload")
            suffix = "-pcb-strict" if kind == "PCB" else "-strict"
            gate = _receipt(archive, proof, name + suffix)
            _require(gate["owned"] is True and gate["focusRetained"] is True
                     and type(gate["strict"]) is bool and gate["strict"] is row["strict"],
                     "no strict boolean proof")
            if kind == "PCB":
                leaves = _pcb_leaves(payload["drc"])
                rats = _receipt(archive, proof, name + "-ratlines")
                _require(rats["owned"] is True and rats["doc"] == uid and rats["focusRetained"] is True
                         and rats["valid"] is True and rats["pages"] >= 1 and rats["status"] == "active"
                         and rats["total"] == rats["expected"] == len(rats["data"]) == row["ratlines"],
                         "unverified ratline coverage")
                report["boards"][name] = {
                    "strict": gate["strict"], "ratlines": rats["total"], "pours_rebuilt": row["pours_rebuilt"],
                    "findings": len(leaves), "rules": dict(Counter(key[1] for key in leaves)),
                    "categories": dict(Counter(key[0] for key in leaves))}
            else:
                _require(row["consistent"] is True, "canvas consistency not observed")
                leaves = _sch_leaves(payload["drc"], scope)
                existing = observed.setdefault(name, leaves)
                _require(existing == leaves, "DRC changed across page focuses")
                grouped[name].append(uid)
            _require(len(leaves) == row["leaf_count"], "incorrect DRC leaf count")
            report["verified"] += 1
        if kind == "SCH_PAGE":
            for name, leaves in observed.items():
                saved = proof["schematic_scopes"][name]
                keys = [(a["rule"], a["sheet"], a["primitiveId"]) for a in saved["findings"]]
                counts = Counter(profile["sheets"][key[1]]["title"] for key in leaves)
                _require(set(keys) == leaves and len(keys) == len(leaves) == saved["unique_by_rule_sheet_primitive"]
                         and saved["per_page"] == dict(counts) and len(grouped[name]) == saved["sheets"],
                         "incorrect per-sheet attribution")
                report["boards"][name] = {
                    "strict": proof["results"][grouped[name][0]]["strict"], "focus_count": len(grouped[name]),
                    "findings": len(leaves), "per_page": dict(counts),
                    "rules": dict(Counter(key[0] for key in leaves))}
        boards = list(report["boards"].values())
        report["total_findings"] = sum(b["findings"] for b in boards)
        strict = len(boards) == 3 and all(b["strict"] and not b["findings"] for b in boards)
        # A stale declaration cannot prove copper rebuild; this capture never
        # ran it. A separate post-import native receipt is required for release.
        copper = (kind != "PCB" or all(b["ratlines"] == 0 and b["pours_rebuilt"] is True
                  and (n + "-rebuild-pours") in proof["checks"] for n, b in report["boards"].items()))
        report["ok"] = report["verified"] == expected and strict and copper
        report["scope"] = "focused schematic, deduplicated by rule/sheet/primitive" if kind == "SCH_PAGE" else "board"
    except (ValueError, OSError, KeyError, TypeError, StopIteration, IndexError, AttributeError) as exc:
        report["failure"] = type(exc).__name__ + ": " + str(exc)[:175]
    return report


def observed_summary(stage, archive):
    """Small, source-bound view for the offline workbench. Never imply manufacturing approval."""
    try:
        if (archive / "r6-captures/readback.json").is_file():
            from tools.eda_boundary.native_r6_review import status
            return status(stage, archive)[0]
        if (archive / "r5-captures").exists():
            from tools.eda_boundary.native_r5_review import status
            return status(stage, archive)[0]
        proof, _ = captured_session(stage, archive)
        sch, pcb = read_drc(stage, archive, "SCH_PAGE"), read_drc(stage, archive, "PCB")
        if not all(r["verified"] == r["expected"] and not r.get("failure") for r in (sch, pcb)):
            return None
        delta = _read(archive / "netlist-delta.json", proof["netlist_sha256"])
        profile = _read(next(stage.glob("*.eprj3")))["profile"]
        if set(delta) != set(sch["boards"]) or set(delta) != set(pcb["boards"]):
            return None
        brief = {}
        for board, state in sorted(delta.items()):
            pd = pcb["boards"][board]
            sd = sch["boards"][board]
            if _board_info(profile, "PCB", state["pcb_uuid"])[0] != board:
                return None
            if _board_info(profile, "SCH_PAGE", state["focused_page"])[0] != board:
                return None
            brief[board] = {
                "pcb_findings": pd["findings"], "pcb_rules": pd["categories"],
                "rats": pd["ratlines"], "sch_findings": sd["findings"],
                "strict": pd["strict"] and sd["strict"],
                "signals": sorted(state["endpoint_delta"]),
                "parts": {k: [x["Value"]["pcb"], x["Value"]["sch"]] for k, x in state["device_delta"].items()},
            }
        return {"capture": "R2", "version": proof["native_version"],
                "evidence_sha256": _digest((archive / "native-visible-r2.json").read_bytes()),
                "boards": brief, "schematic_findings": sch["total_findings"],
                "pcb_findings": pcb["total_findings"], "visual": proof["visual"]["status"]}
    except (ValueError, OSError, KeyError, TypeError, StopIteration, IndexError, AttributeError):
        return None
