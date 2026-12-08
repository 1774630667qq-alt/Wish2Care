"""Read-only reconciliation of the 2.0 catalog with lceda-std.elib."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sqlite3
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wish2care.catalog import CATALOG


def _tables(connection):
    return [row[0] for row in connection.execute("select name from sqlite_master where type='table'").fetchall()]


def verify_elib_catalog(path: str | Path, catalog: dict | None = None) -> dict:
    catalog = catalog or CATALOG
    result = {"schema": "wish2care.elib-verified/v1", "path": str(path), "read_only": True, "parts": [], "missing": [], "errors": []}
    try:
        connection = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    except (OSError, sqlite3.Error) as exc:
        result["errors"].append(str(exc))
        result["ok"] = False
        return result
    try:
        tables = _tables(connection)
        result["tables"] = tables
        # Different EasyEDA versions use different table names. Search all
        # text columns conservatively, never writing or altering the database.
        for key, item in catalog.items():
            lcsc = item.get("lcsc_id")
            if not lcsc:
                continue
            found = False
            for table in tables:
                try:
                    columns = [row[1] for row in connection.execute(f'pragma table_info("{table}")').fetchall()]
                    text_columns = [col for col in columns if any(token in col.lower() for token in ("lcsc", "supplier", "part", "number", "name"))]
                    if not text_columns:
                        continue
                    where = " or ".join(f'cast("{col}" as text)=?' for col in text_columns)
                    if connection.execute(f'select 1 from "{table}" where {where} limit 1', [lcsc] * len(text_columns)).fetchone():
                        found = True
                        break
                except sqlite3.Error:
                    continue
            item_report = {"catalog_id": key, "lcsc_id": lcsc, "expected": {"jlcpcb_class": item.get("jlcpcb_class", item.get("library_class")), "pin_roles": item.get("pin_roles", {})}, "found": found}
            result["parts"].append(item_report)
            if not found:
                result["missing"].append(key)
    finally:
        connection.close()
    # A missing local EDA installation is an environmental skip, not a false
    # claim of verification; CI can consume the same schema with a fixture DB.
    result["ok"] = not result["errors"] and not result["missing"]
    result["verified_count"] = sum(1 for item in result["parts"] if item["found"])
    result["catalog_count"] = len(result["parts"])
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elib", type=Path, default=Path("E:/lceda-pro/resources/app/assets/db/lceda-std.elib"))
    parser.add_argument("--output", type=Path, default=Path("tests/fixtures/elib_verified_snapshot.json"))
    args = parser.parse_args(argv)
    report = verify_elib_catalog(args.elib)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
