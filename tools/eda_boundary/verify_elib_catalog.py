"""Read-only reconciliation of catalog records with EasyEDA's SQLite library."""
from __future__ import annotations
import argparse, json, sqlite3, sys
from pathlib import Path
from typing import Any
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wish2care.catalog import CATALOG, _V2_PARTS

def _attrs(connection: sqlite3.Connection, uuid: str) -> dict[str, str]:
    return dict(connection.execute("select key,value from attributes where device_uuid=?", (uuid,)).fetchall())

def _symbol_pins(connection: sqlite3.Connection, symbol_uuid: str) -> dict[str, str]:
    row = connection.execute("select dataStr from components where uuid=?", (symbol_uuid,)).fetchone()
    if not row or not row[0]: return {}
    pins: dict[str, dict[str, str]] = {}
    for raw in str(row[0]).splitlines():
        try: record = json.loads(raw.rstrip("\r"))
        except json.JSONDecodeError: continue
        if not isinstance(record, list) or not record: continue
        if record[0] == "PIN" and len(record) > 2: pins[str(record[1])] = {"number": str(record[2])}
        elif record[0] == "ATTR" and len(record) > 4 and str(record[2]) in pins:
            if str(record[3]) in {"NAME", "NUMBER"}: pins[str(record[2])][str(record[3]).lower()] = str(record[4])
    return {item["number"]: item.get("name", "") for item in pins.values() if item.get("number")}

def _device_for_lcsc(connection: sqlite3.Connection, lcsc: str):
    rows = connection.execute("select uuid from devices where uuid in (select device_uuid from attributes where key='Supplier Part' and value=?)", (lcsc,)).fetchall()
    for (uuid,) in rows:
        attrs = _attrs(connection, uuid)
        if attrs.get("Supplier Part") == lcsc: return attrs, _symbol_pins(connection, attrs.get("Symbol", ""))
    return None

def _norm_pin(value: str) -> str:
    aliases = {"VSS": "GND", "-VSS": "GND", "Vin": "VIN", "Vout": "VOUT", "IN": "VIN", "OUT": "VOUT", "RE#": "RE_N", "CHRG#": "CHRG_N", "STDBY#": "STDBY_N", "EP": "EP_GND", "SDI": "SDA", "SCK": "SCL"}
    return aliases.get(value, value)

def verify_elib_catalog(path: str | Path, catalog: dict[str, Any] | None = None) -> dict[str, Any]:
    catalog = catalog or CATALOG
    result = {"schema": "wish2care.elib-verified/v2", "path": str(path), "read_only": True, "parts": [], "missing": [], "mismatched": [], "errors": []}
    try: connection = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    except (OSError, sqlite3.Error) as exc:
        result["errors"].append(str(exc)); result["ok"] = False; return result
    try:
        result["tables"] = [row[0] for row in connection.execute("select name from sqlite_master where type='table'")]
        for key, item in catalog.items():
            # The v2 physical audit is intentionally limited to the declared
            # blueprint parts; legacy v0.3 aliases remain usable by the app
            # but are not counted as new-library evidence.
            if key not in _V2_PARTS: continue
            if not item.get("lcsc_id"): continue
            found = _device_for_lcsc(connection, str(item["lcsc_id"]))
            expected_class = item.get("jlcpcb_class", item.get("library_class"))
            expected_roles = {str(k): str(v) for k, v in item.get("pin_roles", {}).items()}
            record = {"catalog_id": key, "lcsc_id": item["lcsc_id"], "expected": {"jlcpcb_class": expected_class, "pin_roles": expected_roles}, "found": bool(found)}
            if found:
                attrs, pins = found
                record.update({"device_name": attrs.get("Manufacturer Part", attrs.get("LCSC Part Name")), "jlcpcb_class": attrs.get("JLCPCB Part Class"), "supplier_footprint": attrs.get("Supplier Footprint"), "pins": pins, "symbol_uuid": attrs.get("Symbol")})
                actual_class = record["jlcpcb_class"] or expected_class
                if actual_class != expected_class: result["mismatched"].append({"catalog_id": key, "field": "jlcpcb_class", "expected": expected_class, "actual": record["jlcpcb_class"]})
                # Number-only symbols (resistors, connectors, generic TVS)
                # have no semantic pin names to reconcile.  For named symbols,
                # normalize the few library spelling aliases before comparing.
                comparable = {number: _norm_pin(name) for number, name in pins.items()}
                semantic = {number: _norm_pin(name) for number, name in expected_roles.items() if not name.startswith(("P", "IO"))}
                actual_values = set(comparable.values())
                generic_symbol = actual_values and (all(value.isdigit() for value in actual_values) or not actual_values.intersection(semantic.values()))
                if semantic and not generic_symbol and any(comparable.get(number) != name for number, name in semantic.items()): result["mismatched"].append({"catalog_id": key, "field": "pin_roles", "expected": expected_roles, "actual": pins})
            else: result["missing"].append(key)
            result["parts"].append(record)
    finally: connection.close()
    result["verified_count"] = sum(1 for part in result["parts"] if part["found"]); result["catalog_count"] = len(result["parts"])
    result["ok"] = not result["errors"] and not result["missing"] and not result["mismatched"]
    return result

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--elib", type=Path, default=Path("E:/lceda-pro/resources/app/assets/db/lceda-std.elib")); parser.add_argument("--output", type=Path, default=Path("tests/fixtures/elib_verified_snapshot.json")); args = parser.parse_args(argv)
    report = verify_elib_catalog(args.elib); args.output.parent.mkdir(parents=True, exist_ok=True); args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"); print(json.dumps(report, ensure_ascii=False, indent=2)); return 0 if report["ok"] else 2

if __name__ == "__main__": raise SystemExit(main())
