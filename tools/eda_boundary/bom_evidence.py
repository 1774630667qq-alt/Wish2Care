"""Offline RG-03 reconciliation of native BOM, design, catalogue and JLC library.

R6 pins every SKU to the read-only SQLite extract. The six public observations
and their old arithmetic apply only to the historical R2/R5 controls.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3

from tools.eda_boundary.native_netlists import pcb_identity, _unique
from tools.eda_boundary.native_records import effective_records, stream
from tools.eda_boundary.validate_eprj3_bundle import validate_bundle
from wish2care.audit.epcb_parser import parse_epcb2
from wish2care.catalog import CATALOG
from wish2care.smt_optimizer import quote_bom

BASIC, EXTENDED = "Basic Part", "Extended Part"
CLASSES = {BASIC, EXTENDED}
_ELIB_SHA = "61b9c9b73e3d6f613fa15f618c710137b711c7dcef21c253114b2e342f5d84b8"
_EXTRACT_SHA = "9f8b1c85d20778077d8dd8e37ac418a518e70088bdb87929fc801af3cc0f03da"
_SUPPLIER_SHA = "25a4da8e8e6ad7e78a21d980922bb87a82f0b9e988fcf5d059ee746db9bf2106"
_BOARDS = {"CareCore-Hub": 65, "CareSentinel-Wet": 29, "CarePager-Mate": 44}
# Library family checked on 2026-12-13 UTC. Index times are relative crawl
# labels, not inventory timestamps or domestic SMT purchase commitments.
_PREFIX = "https://jlcpcb.com/partdetail/"
_VENDOR = {
    "C146125": (EXTENDED, _PREFIX + "BOOMELE_Boom_Precision_Elec-XH_2P/C146125", "last week"),
    "C146126": (EXTENDED, _PREFIX + "BOOMELE_Boom_Precision_Elec-XH_3P/C146126", "last year"),
    "C146127": (EXTENDED, _PREFIX + "BOOMELE_Boom_Precision_Elec-C146127/C146127", "2 weeks ago"),
    "C15127": (BASIC, _PREFIX + "C15127", "today"),
    "C25803": (BASIC, _PREFIX + "C25803", "today"),
    "C25804": (BASIC, _PREFIX + "C25804", "today"),
}
_XH = frozenset(("C146125", "C146126", "C146127"))
_REQUIRED = _XH | {"C15127", "C25803", "C25804"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _sha(file):
    digest = hashlib.sha256()
    with file.open("rb") as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def library_snapshot(family, db: Path) -> bytes:
    """Deterministic extract for replay on machines without the editor installed."""
    counts = Counter(CATALOG[p.catalog_id]["lcsc_id"] for b in family.boards for p in b.components)
    _require(len(counts) == 37 and sum(counts.values()) == 138, "unexpected BOM")
    digest = _sha(db)
    records = defaultdict(dict)
    sql = """
        SELECT a.value, a.device_uuid, x.key, x.value
        FROM attributes a JOIN devices d ON d.uuid=a.device_uuid
        JOIN attributes x ON x.device_uuid=d.uuid
        WHERE a.key='Supplier Part' AND a.value IN (%s)
        AND x.key IN ('Supplier Part','Manufacturer Part','JLCPCB Part Class')
    """ % ",".join("?" for _ in counts)
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as con:
        for sku, uuid, field, value in con.execute(sql, tuple(counts)):
            item = records[sku].setdefault(uuid, {})
            _require(field not in item, "duplicate elib field")
            item[field] = value
    _require(records.keys() == counts.keys() and _sha(db) == digest, "incomplete or changing elib")
    data = {"schema": "wish2care.elib-bom-r6/v1", "library": db.name, "sha256": digest,
            "quantities": counts, "devices": records}
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _library(file):
    """Reject ambiguous DEVICE classification rather than taking the last META."""
    result, owner = {}, None
    for h, item in stream(file):
        if h["type"] == "DOCHEAD":
            owner = item["uuid"] if item["docType"] == "DEVICE" else None
        elif owner and h["type"] == "META":
            _require(owner not in result and isinstance(item, dict), "ambiguous DEVICE metadata")
            result[owner] = item["attributes"]
    return result


def _part_fields(props, meta):
    """Resolve inherited fields, rejecting overrides of physical part identity."""
    fields = ("Supplier Part", "Supplier", "Manufacturer Part", "Manufacturer",
              "Value", "JLCPCB Part Class", "Footprint")
    for key in fields:
        if props.get(key) is not None:
            _require(props[key] == meta.get(key, ""), f"instance disagrees with DEVICE: {key}")
    land = json.loads(meta["FootprintName"], object_pairs_hook=_unique)
    _require(land["uuid"] == meta["Footprint"] and land["name"], "unbound land pattern")
    _require(meta.get("Name") in ("={Value}", "={Manufacturer Part}"), "unsupported native name formula")
    display = meta[meta["Name"][2:-1]]
    _require(display and props.get("Name", meta["Name"]) == meta["Name"], "instance name override")
    return {**{key: meta.get(key, "") for key in fields}, "footprint_name": land["name"], "Comment": display}


def _rows(family, stage, *, detailed=False):
    closure = validate_bundle(stage)
    _require(closure["ok"] and not closure["missing_uuids"] and not closure["duplicate_uuids"],
             "invalid project or document identities")
    project, = stage.glob("*.eprj3")
    profile = json.loads(project.read_bytes())["profile"]
    sources = {project.name: _sha(project)}
    _require(len(profile["boards"]) == len(profile["pcbs"]) == len(family.boards) == 3,
             "expected three unique PCB documents")
    rows, documents = [], set()
    for board in family.boards:
        board_id, = [k for k, row in profile["boards"].items() if row["title"] == board.name]
        pcb_id, = [k for k, row in profile["pcbs"].items() if row["board"] == board_id]
        title = profile["pcbs"][pcb_id]["title"]
        _require(title in {"PCB1", "PCB2", "PCB3"} and pcb_id not in documents, "ambiguous PCB lookup")
        documents.add(pcb_id)
        file = stage / "pcb" / (title + ".epcb2")
        _require(file.resolve().is_relative_to(stage.resolve()), "PCB path escapes staging")
        sources[file.relative_to(stage).as_posix()] = _sha(file)
        independent = parse_epcb2(file)
        _require(not independent["errors"] and independent["pcb_uuid"] == pcb_id
                 and independent["board_uuid"] == board_id, "ambiguous native bindings: " + board.name)
        devices = _library(file)
        actual = pcb_identity(file, pcb_id)
        expected = {part.ref: part.catalog_id for part in board.components}
        _require(actual.keys() == expected.keys()
                 and len(expected) == len(board.components) == len(independent["components"]),
                 "missing or duplicate BOM positions: " + board.name)
        for ref, catalog_id in sorted(expected.items()):
            part = CATALOG[catalog_id]
            props = actual[ref][0]
            device = props["Device"]
            meta = devices[device]
            sku = meta["Supplier Part"]
            native = meta.get("JLCPCB Part Class") or None
            _require(sku == props["Supplier Part"] and re.fullmatch(r"C[0-9]+", sku)
                     and props["Unique ID"] and props["Footprint"], "unbound physical SKU: " + ref)
            _require(not part.get("library_class") or not part.get("jlcpcb_class")
                     or part["jlcpcb_class"] == part["library_class"], "conflicting catalogue aliases: " + ref)
            rows.append({"board": board.name, "board_uuid": board_id, "pcb_uuid": pcb_id,
                         "ref": ref, "unique_id": props["Unique ID"], "device": device,
                         "physical_sku": sku, "source_sku": part["lcsc_id"], "embedded": native,
                         "catalog": part.get("jlcpcb_class", part.get("library_class"))})
            if detailed:
                name = json.loads(props["DeviceName"], object_pairs_hook=_unique)
                _require(name["uuid"] == device and name["name"], "inconsistent placement device")
                rows[-1]["device_name"] = name["name"]
                rows[-1]["pads"] = sum(map(len, actual[ref][2].values()))
                rows[-1]["catalog_id"] = catalog_id
                rows[-1]["fields"] = _part_fields(props, meta)
    _require(all(_sha(stage / path) == digest for path, digest in sources.items()),
             "PCB or descriptor changed during classification")
    return rows, sources


def _evaluate(rows, vendor):
    """Replay the historical 034 threshold on R2/R5 evidence only."""
    _require(set(vendor) == _REQUIRED and all(
        cls in CLASSES and link.startswith(_PREFIX) and link.rsplit("/", 1)[-1] == code and crawl
        for code, (cls, link, crawl) in vendor.items()), "missing or invalid vendor evidence")
    _require(len(rows) == 138 == len({(r["board"], r["ref"]) for r in rows})
             == len({(r["pcb_uuid"], r["unique_id"]) for r in rows}), "duplicate/missing PCB position")
    _require(Counter(r["board"] for r in rows) == _BOARDS, "unexpected board census")
    by_sku = defaultdict(set)
    conflicts, missing, changed = [], [], []
    native, declared, corrected = Counter(), 0, 0
    supported = 0
    for r in rows:
        raw, sku, claimed = r["embedded"], r["physical_sku"], r["catalog"]
        _require(claimed in CLASSES and raw in CLASSES | {None}, "noncanonical classification")
        native[raw or "unclassified"] += 1
        declared += int(claimed == BASIC)
        # Sensitivity case ONLY. Never used as the release decision.
        corrected += int((vendor[r["source_sku"]][0] if r["source_sku"] in _XH else claimed) == BASIC)
        pub = vendor[sku][0] if sku in vendor else None
        evidence = {x for x in (raw, pub) if x}
        by_sku[sku].update(evidence)
        item = {"board": r["board"], "ref": r["ref"], "physical_sku": sku,
                "expected_sku": r["source_sku"], "catalog": claimed, "embedded": raw, "public": pub}
        if sku != r["source_sku"]:
            changed.append(item)
        if not evidence:
            missing.append(item)
        elif len(evidence) != 1 or claimed not in evidence:
            conflicts.append(item)
        elif sku == r["source_sku"] and claimed == BASIC:
            supported += 1
    ambiguous = sorted(code for code, values in by_sku.items() if len(values) > 1)
    # Explicit integer comparison: 123/138 is insufficient; no rounded pass.
    ok = not (conflicts or ambiguous or missing or changed) and supported * 1000 >= 898 * len(rows)
    return {"ok": ok, "positions": len(rows), "required_ratio": 0.898,
            "catalog_only": {"basic": declared, "ratio": declared / len(rows)},
            "xh_only_scenario": {"basic": corrected, "ratio": corrected / len(rows),
                                 "qualification": "Counterfactual only; other catalog classes unchanged"},
            "embedded_snapshot": dict(native), "supported_source_positions": supported,
            "class_conflicts": conflicts, "ambiguous_skus": ambiguous, "missing_class_evidence": missing,
            "physical_source_mismatches": changed,
            "vendor_snapshots": {sku: {"class": cls, "url": url, "checked_utc_date": "2026-12-13",
                                      "index_age_at_check": age}
                                 for sku, (cls, url, age) in vendor.items()},
            "scope": "Staging DEVICE plus six public snapshots; not live stock or an SMT quotation."}


def _pinned_json(path, digest):
    raw = path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == digest, "evidence changed: " + path.name)
    return json.loads(raw, object_pairs_hook=_unique)


def _r6_snapshot(archive):
    snapshot = _pinned_json(archive / "elib-bom-r6.json", _EXTRACT_SHA)
    supplier = _pinned_json(archive / "supplier-properties.json", _SUPPLIER_SHA)
    _require(snapshot["schema"] == "wish2care.elib-bom-r6/v1" and snapshot["sha256"] == _ELIB_SHA
             and snapshot["library"] == "lceda-std.elib", "unexpected R6 library source")
    return snapshot, supplier


def _resolve_devices(devices, supplier):
    """Embedded DEVICE IDs are project-local. Join the library by verified supplier code."""
    _require(len(devices) == 37 and devices.keys() == supplier.keys(), "library SKU census")
    resolved, ids = {}, set()
    for sku, records in devices.items():
        complete = []
        for uid, row in records.items():
            _require(re.fullmatch("[0-9a-f]{32}", uid) and uid not in ids
                     and row["Supplier Part"] == sku, "elib identity mismatch: " + sku)
            ids.add(uid)
            if row == {"Supplier Part": "C15127"} and uid == "96dbfcb23d59420482fe6fc2a046d110":
                # Legacy AO3401A_P entry only supplies a code. The second
                # AO3401A entry must supply the model and the actual class.
                continue
            _require(row.get("JLCPCB Part Class") in CLASSES and row.get("Manufacturer Part"),
                     "unclassified elib device: " + sku)
            complete.append(row)
        _require(len(complete) == 1, "missing or ambiguous elib evidence: " + sku)
        item = supplier[sku]
        model = complete[0]["Manufacturer Part"]
        _require(item["componentCode"] == sku and item["componentBrand"]
                 and item["url"] == "https://www.jlc-smt.com/lcsc/detail/" + sku + ".html"
                 and re.fullmatch("[0-9a-f]{64}", item["sha256"])
                 and (model == item["componentModel"]
                      or (sku, model, item["componentModel"]) == ("C2290", "KT-0603白灯", "KT-0603W")),
                 "official product identity mismatch: " + sku)
        resolved[sku] = complete[0]["JLCPCB Part Class"]
    return resolved


def _evaluate_r6(rows, snapshot, supplier):
    """035 §3.1 binds the fixed population, including every extended SKU."""
    _require(len(rows) == 138 == len({(r["board"], r["ref"]) for r in rows})
             == len({(r["pcb_uuid"], r["unique_id"]) for r in rows})
             and Counter(r["board"] for r in rows) == _BOARDS, "duplicate or missing R6 position")
    quantities = Counter(r["physical_sku"] for r in rows)
    _require(dict(quantities) == snapshot["quantities"] and quantities.keys() == snapshot["devices"].keys(),
             "fixed part quantities changed")
    classes = _resolve_devices(snapshot["devices"], supplier)
    for row in rows:
        sku = row["physical_sku"]
        fields = row["fields"]
        part = CATALOG[row["catalog_id"]]
        product = supplier[sku]
        _require(fields["Supplier Part"] == sku == row["source_sku"] == part["lcsc_id"]
                 and fields["Supplier"] == "LCSC" and fields["Manufacturer"] == product["componentBrand"]
                 and fields["Manufacturer Part"] == product["componentModel"]
                 and fields["Comment"] == product.get("passiveValue", product["componentModel"])
                 and ("passiveValue" not in product or fields["Value"] == product["passiveValue"]),
                 "part identity or passive value mismatch: " + sku)
        _require(classes[sku] == row["embedded"] == fields["JLCPCB Part Class"]
                 == row["catalog"] == part["library_class"] == part["jlcpcb_class"],
                 "catalogue/DEVICE/elib class mismatch: " + sku)
    native = Counter(r["embedded"] for r in rows)
    basic = native[BASIC]
    extended = {sku: quantities[sku] for sku in sorted(quantities) if classes[sku] == EXTENDED}
    # The frozen 37-SKU extract fixes quantities as well as identities. The
    # 035 estimate of nine distinct extended parts cannot cover this BOM.
    _require(basic * 100 >= 77 * len(rows) and len(extended) == 11 and native[EXTENDED] == 29,
             "unexpected R6 class population")
    quote = quote_bom(r["catalog_id"] for r in rows)
    _require(quote["basic_count"] == basic and quote["unique_extended_count"] == len(extended)
             and quote["extended_parts"] == sorted(extended) and quote["setup_rmb"] == len(extended) * 20,
             "SMT quote and native classes differ")
    return {"edition": "R6", "positions": len(rows), "required_ratio": 0.77,
            "catalog_only": {"basic": basic, "ratio": basic / len(rows)},
            "embedded_snapshot": dict(native), "supported_source_positions": len(rows),
            "class_conflicts": [], "ambiguous_skus": [], "missing_class_evidence": [],
            "physical_source_mismatches": [], "extended_count": len(extended),
            "extended_skus": sorted(extended), "extended_quantities": extended,
            "plan_extended_limit": 9, "plan_limit_met": len(extended) <= 9,
            "setup_rmb": quote["setup_rmb"], "library_sha256": snapshot["sha256"],
            "library_extract_sha256": _EXTRACT_SHA, "supplier_properties_sha256": _SUPPLIER_SHA,
            "scope": "035 §3.1 fixed BOM and elib census. Setup fees are estimates."}


def _check_schematics(stage, rows):
    project, = stage.glob("*.eprj3")
    profile = json.loads(project.read_bytes(), object_pairs_hook=_unique)["profile"]
    expected = {(r["board_uuid"], r["ref"]): r for r in rows}
    hashes, seen = {}, set()
    for sheet in profile["sheets"].values():
        parent = profile["schematics"][sheet["schematic_uuid"]]
        path = stage / "sch" / parent["name"] / (sheet["title"] + ".esch2")
        _require(path.resolve().is_relative_to(stage.resolve()), "schematic escapes staging")
        hashes[path.relative_to(stage).as_posix()] = _sha(path)
        devices = _library(path)
        attrs = defaultdict(dict)
        operations = effective_records(path, "SCH_PAGE")
        for header, body in operations:
            if header["type"] == "ATTR":
                fields = attrs[body["parentId"]]
                _require(body["key"] not in fields, "duplicate schematic attribute")
                fields[body["key"]] = body.get("value")
        for header, body in operations:
            if header["type"] != "COMPONENT":
                continue
            props = attrs[header["id"]]
            if "Designator" not in props:
                continue
            key = (parent["board"], props["Designator"])
            _require(key not in seen and key in expected, "unexpected schematic position")
            seen.add(key)
            pcb = expected[key]
            _require(props["Device"] == pcb["device"] and props["Unique ID"] == pcb["unique_id"]
                     and props["Supplier Part"] == pcb["physical_sku"]
                     and _part_fields(props, devices[props["Device"]]) == pcb["fields"],
                     "schematic/PCB mismatch: " + pcb["board"] + "/" + pcb["ref"])
    _require(len(hashes) == 9 and seen == expected.keys(), "schematic BOM incomplete")
    return hashes


def _csv_rows(raw):
    return csv.DictReader(io.StringIO(raw.decode("utf-16"), newline=""), delimiter="\t", strict=True)


def _check_tables(bom_raw, placement_raw, expected):
    """Require exactly one BOM line and one placement per board designator."""
    bom = _csv_rows(bom_raw)
    _require(bom.fieldnames == ["No.", "Quantity", "Comment", "Designator", "Footprint", "Value",
                                "Manufacturer Part", "Manufacturer", "Supplier Part", "Supplier"],
             "BOM schema")
    exported = {}
    for i, item in enumerate(bom, 1):
        _require(None not in item and None not in item.values() and int(item["No."]) == i, "BOM row")
        refs = [ref.strip() for ref in item["Designator"].split(",")]
        _require(len(refs) == int(item["Quantity"]), "BOM quantity mismatch")
        for ref in refs:
            _require(ref in expected and ref not in exported, "unknown or duplicate BOM designator")
            exported[ref] = item
            fields = expected[ref]["fields"]
            for key in ("Supplier Part", "Manufacturer Part", "Manufacturer", "Supplier", "Value",
                        "Footprint", "Comment"):
                field = "footprint_name" if key == "Footprint" else key
                _require(item[key] == fields[field], f"PCB/BOM mismatch: {ref}/{key}")
    placed = set()
    placement = _csv_rows(placement_raw)
    _require(placement.fieldnames == [
        "Designator", "Device", "Footprint", "Mid X", "Mid Y", "Ref X", "Ref Y", "Pad X", "Pad Y",
        "Pins", "Layer", "Rotation", "SMD", "Comment", "Value", "Type", "Supplier", "Datasheet"],
        "placement schema")
    for item in placement:
        ref = item["Designator"]
        _require(None not in item and None not in item.values() and ref not in placed and ref in exported,
                 "unknown, incomplete or duplicate placement")
        placed.add(ref)
        _require(item["Device"] == expected[ref]["device_name"] and int(item["Pins"]) == expected[ref]["pads"]
                 and all(item[k] == exported[ref][k] for k in ("Comment", "Value", "Footprint", "Supplier")),
                 "placement/BOM mismatch: " + ref)
    _require(placed == exported.keys() == expected.keys(), "incomplete manufacturing tables")


def _bundle_files(archive, stage, rows, observed, receipt):
    """The native reader validates focus, PCB netlist, CSV hash and source UUIDs."""
    pins = observed["input_files"]
    _require(observed["capture"] == "R6" and len(pins) == 17 and observed["schematic_findings"] == 0
             and observed["pcb_findings"] == 0 and observed["exports_sha256"] == receipt["receipt_sha256"]
             and observed["evidence_sha256"] == receipt["netlist_sha256"], "incomplete R6 native evidence")
    hashes = _check_schematics(stage, rows)
    _require(all(pins.get(k) == digest for k, digest in hashes.items()), "schematic changed")
    exports = _pinned_json(archive / "native-exports.json", receipt["receipt_sha256"])["exports"]
    tables = {}
    for name in _BOARDS:
        expected = {r["ref"]: r for r in rows if r["board"] == name}
        raw = []
        for suffix in ("-bom.csv", "-pick-and-place.csv"):
            filename = name + suffix
            item = exports[filename]
            body = (archive / filename).read_bytes()
            tables[filename] = hashlib.sha256(body).hexdigest()
            _require(item["board"] == name and item["docUUID"] == item["focused_document"]
                     == receipt["boards"][name]["pcb_uuid"] and item["sha256"] == tables[filename],
                     "unbound R6 table: " + filename)
            raw.append(body)
        _check_tables(*raw, expected)
    return {"schematics_sha256": hashes, "tables_sha256": tables}


def _receipt(rows, sources, stage, archive):
    """Match native PCB netlist projections independent of active tab or array order."""
    if (archive / "r5-captures").exists():
        from tools.eda_boundary.native_r5_review import status
        return status(stage, archive, rows, sources)[1]
    from tools.eda_boundary.native_review import captured_session

    proof, _ = captured_session(stage, archive)
    _require(all(proof["inputs"][k] == v for k, v in sources.items()), "archive inputs differ")
    delta_file = archive / "netlist-delta.json"
    _require(_sha(delta_file) == proof["netlist_sha256"], "unbound netlist deltas")
    deltas = json.loads(delta_file.read_bytes())
    f = archive / "native-bom-identity-r2.json"
    saved = json.loads(f.read_bytes())
    _require(saved["schema"] == "wish2care.native-bom-identity-r2/v1"
             and saved["netlist_delta_sha256"] == proof["netlist_sha256"]
             and saved["inputs_sha256"] == sources, "different native binding")
    _require(set(saved["boards"]) == set(deltas) == {r["board"] for r in rows}, "board set changed")
    _require(len({d["pcb_sha256"] for d in deltas.values()}) == 3, "duplicated native source")
    by_board = {}
    for name, d in sorted(deltas.items()):
        board = saved["boards"][name]
        group = [r for r in rows if r["board"] == name]
        positions = {r["ref"]: [r["unique_id"], r["device"], r["physical_sku"]] for r in group}
        _require(d["refs"] == len(group) == len(positions)
                 and {r["pcb_uuid"] for r in group} == {d["pcb_uuid"]} == {board["pcb_uuid"]}
                 and board["pcb_netlist_sha256"] == d["pcb_sha256"] and board["positions"] == positions,
                 "physical position or native netlist identity changed: " + name)
        by_board[name] = {"pcb_uuid": board["pcb_uuid"], "refs": len(group),
                          "pcb_netlist_sha256": d["pcb_sha256"],
                          "classes": dict(Counter(r["embedded"] or "unclassified" for r in group))}
    return {"receipt_sha256": _sha(f), "netlist_delta_sha256": proof["netlist_sha256"], "boards": by_board}


def audit_bom(family, stage: Path, archive: Path | None = None):
    """A missing, conflicting or unreadable source must be a failing gate."""
    try:
        r6 = archive is not None and (archive / "r6-captures" / "readback.json").is_file()
        rows, sources = _rows(family, stage, detailed=r6)
        digest = hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        _require(archive is not None, "native BOM receipt not supplied")
        if r6:
            from tools.eda_boundary.native_r6_review import status
            summary = _evaluate_r6(rows, *_r6_snapshot(archive))
            observed, receipt = status(stage, archive, rows, sources)
            bundle = _bundle_files(archive, stage, rows, observed, receipt)
            return {**summary, "ok": True, "inputs_sha256": sources, "identity_sha256": digest,
                    "bundle": bundle, "native_binding": receipt}
        receipt = _receipt(rows, sources, stage, archive)
        return {**_evaluate(rows, _VENDOR), "inputs_sha256": sources, "identity_sha256": digest,
                "native_binding": receipt}
    except (OSError, KeyError, csv.Error, ValueError, TypeError, AttributeError, IndexError, StopIteration) as e:
        return {"ok": False, "failure": type(e).__name__ + ": " + str(e)[:180]}
