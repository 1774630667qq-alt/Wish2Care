"""Resolve fitted R6 and greenfield devices against the read-only LCSC library."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from tools.eda_boundary.v3_elib import _connect, _devices
from ..catalog import CATALOG
from .native import LCSC_TO_CATALOG, NativeBoard

# Qualify a model only for an exact supplier number and manufacturer part.
# The catalog has marketing names for some parts, including all passives.
_MODELS = {
    "C23186": ("R", "0603WAF5101T5E"), "C21190": ("R", "0603WAF1001T5E"),
    "C25803": ("R", "0603WAF1003T5E"), "C22809": ("R", "0603WAF1502T5E"),
    "C25804": ("R", "0603WAF1002T5E"), "C4190": ("R", "0603WAF2201T5E"),
    "C22787": ("R", "0603WAF1200T5E"), "C22775": ("R", "0603WAF1000T5E"),
    "C31850": ("R", "0603WAF2202T5E"), "C22978": ("R", "0603WAF3301T5E"),
    "C23162": ("R", "0603WAF4701T5E"), "C23138": ("R", "0603WAF3300T5E"),
    "C45783": ("C", "CL21A226MAQNNNE"), "C14663": ("C", "CC0603KRX7R9BB104"),
    "C207022": ("FUSE", "0805L050WR"), "C2480": ("SS14", "SS14"),
    "C15127": ("PMOS", "AO3401A"), "C20917": ("NMOS", "AO3400A"),
    "C82942": ("LDO", "ME6211C33M5G-N"), "C7377": ("OPAMP", "MCP6002T-I/SN"),
    "C328062": ("MCU", "ESP32-WROOM-32U-N4"), "C255327": ("BUZZER", "GSD9605YB-3V2800"),
    "C167321": ("CONNECTOR", "918-418K2023S40001"), "C128989": ("CONNECTOR", "PJ-327F-5A"),
    "C146125": ("CONNECTOR", "XH-2P立贴"), "C146126": ("CONNECTOR", "XH-3P立贴"),
    "C146127": ("CONNECTOR", "XH-4P立贴"), "C81598": ("FLYBACK", "1N4148W"),
    "C16581": ("CHARGER", "TP4056-42-ESOP8"), "C113952": ("TVS", "SMAJ5.0A"),
    "C8963": ("TRANSCEIVER", "SP3485EN-L/TR"), "C77361": ("SENSOR", "SHT30-DIS-B2.5KS"),
    "C72043": ("LED", "19-217/GHC-YR1S2/3T"), "C2286": ("LED", "KT-0603R"),
    "C72038": ("LED", "19-213/Y2C-CQ2R2L/3T(CY)"), "C2290": ("LED", "KT-0603W"),
    "C318884": ("BUTTON", "TS-1187A-B-A-B"),
    "C80270": ("FUSE", "0805L100WR"), "C485517": ("LDO", "TLV75733PDBVR"),
    "C82227": ("SENSOR", "HDC1080DMBR"), "C255316": ("PASSIVE_TRANSDUCER", "GSC8530YA-16R2700"),
    "C64520": ("CONNECTOR", "XH-2PWB"), "C146128": ("CONNECTOR", "XH-5P立贴"),
    "C161860": ("CONNECTOR", "S3B-XH-SM4-TB(LF)(SN)"), "C161861": ("CONNECTOR", "S4B-XH-SM4-TB(LF)(SN)"),
}

# Conditions are specific to each manufacturer part. Only the generic R6
# AO3401A_P device lacks both Rds(on) and gate threshold measurements.
_GENERIC_PMOS = "96dbfcb23d59420482fe6fc2a046d110"
_LABEL_ONLY = {"C21190", "C22775", "C22809", "C23138", "C23162"}
_RATINGS = {
    "C207022": {"Resistance - Initial (Ri) (Min)": "150mΩ", "Hold Current": "500mA", "Trip Current": "1A"},
    "C80270": {"Resistance - Initial (Ri) (Min)": "60mΩ", "Resistance - Post Trip (R1) (Max)": "210mΩ",
               "Hold Current": "1A", "Trip Current": "1.95A", "Operating Voltage (Max)": "6V"},
    "C2480": {"Forward Voltage (Vf@If)": "0.55V@1A"},
    "C20917": {"Type": "N沟道", "Drain Source On Resistance (RDS(on)@Vgs,Id)": "26.5mΩ@10V,5.7A",
               "Gate Threshold Voltage (Vgs(th)@Id)": "1.5V@250μA"},
    "C15127": {"Type": "P沟道", "Drain Source On Resistance (RDS(on)@Vgs,Id)": "44mΩ@10V,4.3A",
               "Gate Threshold Voltage (Vgs(th)@Id)": "1.3V@250μA"},
    "C82942": {"Output Voltage": "3.3V", "Dropout Voltage": "260mV@(200mA)", "Output Current": "500mA"},
    "C485517": {"Output Voltage": "3.3V", "Dropout Voltage": "475mV@(1A)", "Output Current": "1A"},
    "C7377": {"Number of Circuits": "2", "Gain Bandwidth Product（GBP）": "1MHz", "Slew Rate（SR）": "0.6 V/us"},
    "C82227": {"Output Type": "I²C", "Voltage-Supply": "2.7 V ~ 5.5 V", "Accuracy": "±2% RH"},
    "C255327": {"Oscillator Circuit": "有源(内含驱动线路)", "Rated Voltage": "3.3V", "Value": "2700Hz"},
    "C255316": {"Oscillator Circuit": "无源(外部驱动)", "Rated Voltage": "3V", "Value": "2700Hz"},
}
_FIELDS = ("Supplier", "Supplier Part", "Manufacturer Part", "Supplier Footprint", "LCSC Part Name",
           "Value", "Tolerance", "JLCPCB Part Class")
_UNITS = {"R": {"Ω": 0, "kΩ": 3, "KΩ": 3}, "C": {"nF": -9, "uF": -6, "µF": -6, "μF": -6}}


def _passive(kind: str, value: str) -> float:
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)([^0-9.]+)", value) if isinstance(value, str) else None
    if not match or match[2] not in _UNITS[kind]:
        raise ValueError(f"invalid {kind} value {value!r}")
    return float(f"{match[1]}e{_UNITS[kind][match[2]]}")


def _parameters(sku: str, attrs: dict, source_uuid: str = "") -> tuple[str, float | None]:
    if sku not in _MODELS:
        raise ValueError(f"unqualified LCSC part {sku}")
    kind, mpn = _MODELS[sku]
    ratings = _RATINGS.get(sku, {})
    if sku == "C15127" and source_uuid == _GENERIC_PMOS and not (attrs.keys() & ratings.keys()):
        ratings = {}
    expected = {"Supplier": "LCSC", "Supplier Part": sku, "Manufacturer Part": mpn,
                "Add into BOM": "yes", "Convert to PCB": "yes", **ratings}
    for key, value in expected.items():
        if attrs.get(key) != value:
            raise ValueError(f"{sku}: missing or conflicting {key} {attrs.get(key)!r}")
    if kind in _UNITS:
        # Five library resistors state the resistance only in the LCSC name.
        # Validate every available source, including any explicit Value.
        nominal = CATALOG[LCSC_TO_CATALOG[sku]]["name"].split()[0].replace("R", "Ω")
        name = attrs.get("LCSC Part Name")
        if not isinstance(name, str):
            raise ValueError(f"{sku}: missing LCSC Part Name")
        value = _passive(kind, re.split(r"[ (]", name, 1)[0])
        if value != _passive(kind, nominal) or (("Value" in attrs or sku not in _LABEL_ONLY)
                                                 and value != _passive(kind, attrs.get("Value"))):
            raise ValueError(f"{sku}: conflicting {kind} value {attrs.get('Value')!r}")
        return kind, value
    if kind in ("BUZZER", "PASSIVE_TRANSDUCER"):
        return kind, float(attrs["Value"].removesuffix("Hz"))
    if "Value" in attrs:
        raise ValueError(f"{sku}: unexpected {kind} Value")
    return kind, None


def resolve_parts(documents: dict, board: NativeBoard) -> dict[str, dict]:
    """Bind effective DEVICE metadata to each instance, preserving physical pins."""
    rows = documents["PCB", board.pcb_uuid]
    overrides = {}
    for row in rows["ATTR"].values():
        overrides.setdefault(row["parentId"], {})[row["key"]] = row["value"]
    result = {}
    for ref, part in board.components.items():
        uid, ident, sku = part["device_uuid"], part["id"], part["lcsc_id"]
        meta, = documents["DEVICE", uid]["META"].values()
        a = meta["attributes"]
        kind, value = _parameters(sku, a, meta["source"].partition("|")[0])
        fields = {key: a[key] for key in (*_FIELDS, *_RATINGS.get(sku, {})) if key in a}
        footprint, = documents["FOOTPRINT", part["footprint_uuid"]]["META"].values()
        package = a["FootprintName"]
        if isinstance(package, str):
            package = json.loads(package)
        if package.get("uuid") != part["footprint_uuid"] or package.get("name") != footprint["title"]:
            raise ValueError(f"{ref}: conflicting FOOTPRINT for {sku}")
        inline = rows["COMPONENT"][ident]["attrs"]
        descriptor = inline["DeviceName"]
        if isinstance(descriptor, str):
            descriptor = json.loads(descriptor)
        if (descriptor.get("uuid") != uid or descriptor.get("name") != meta["title"]
                or part["catalog_id"] != LCSC_TO_CATALOG[sku] or part["device_name"] != a["Manufacturer Part"]
                or part["footprint_uuid"] != a["Footprint"] or part["value"] != a.get("Value")):
            raise ValueError(f"{ref}: conflicting DEVICE for {sku}")
        for instance in (overrides[ident], inline):
            for key in instance.keys() & (fields.keys() | {"Value", "Footprint", "Add into BOM", "Convert to PCB"}):
                if instance[key] != a.get(key):
                    raise ValueError(f"{ref}: conflicting {key} for {sku}")
        source = {"record": "DEVICE.META", "title": meta["title"], "source": meta["source"], "attributes": fields,
                  "footprint_source": footprint["source"], "footprint_name": footprint["title"]}
        result[ref] = dict(part, kind=kind, value_si=value, source=source)
    return result


def _cross_check(con: sqlite3.Connection, parts: dict, report: dict) -> None:
    devices = _devices(con, (part["lcsc_id"] for part in parts.values()))
    library = {}
    for sku, device in devices.items():
        uuid = device["device_uuid"]
        attrs = dict(con.execute("SELECT key,value FROM attributes WHERE device_uuid=?", (uuid,)))
        key = "Value" if "Value" in attrs else "LCSC Part Name"
        if sku == "C2290" and attrs["Manufacturer Part"] == "KT-0603白灯":
            report["aliases"][sku] = {"elib_mpn": attrs["Manufacturer Part"], "native_mpn": "KT-0603W"}
            attrs["Manufacturer Part"] = "KT-0603W"
        kind, value = _parameters(sku, attrs)
        library[sku] = attrs, kind, value
        evidence = {"mpn": device["manufacturer_part"], "uuid": uuid, "kind": kind}
        if value is not None:
            evidence.update(value_si=value, field=key)
        report["devices"][sku] = evidence

    for label, part in parts.items():
        sku, source = part["lcsc_id"], part["source"]
        attrs, kind, value = library[sku]
        native_uuid = source["source"].partition("|")[0]
        footprint_uuid = devices[sku]["footprint_uuid"]
        if native_uuid != devices[sku]["device_uuid"]:
            # C15127 was placed from the generic AO3401A_P symbol. Require its
            # own database record to point to the same SKU and package.
            alias = dict(con.execute("SELECT key,value FROM attributes WHERE device_uuid=?", (native_uuid,)))
            if (sku != "C15127" or native_uuid != _GENERIC_PMOS or alias.get("Supplier Part") != sku
                    or alias.get("Supplier Footprint") != attrs["Supplier Footprint"]):
                raise ValueError(f"{label}: conflicting library source for {sku}")
            report["aliases"][sku] = {"native_source_uuid": native_uuid}
            footprint_uuid = alias["Footprint"]
        if source["footprint_source"].partition("|")[0] != footprint_uuid:
            raise ValueError(f"{label}: conflicting library footprint for {sku}")
        if (part["kind"], part["value_si"], part["device_name"]) != (kind, value, attrs["Manufacturer Part"]):
            raise ValueError(f"{label}: conflicting library parameters for {sku}")
        for key, actual in source["attributes"].items():
            if key != "Value" and actual != attrs.get(key):
                raise ValueError(f"{label}: conflicting library {key} for {sku}")
        report["checked"] += 1


def verify_elib(parts: dict, db: Path) -> dict:
    """Windows gate only. Cross-check every placement using immutable SQLite."""
    report = {"ok": False, "checked": 0, "devices": {}, "aliases": {}}
    try:
        with closing(_connect(db)) as con:
            _cross_check(con, parts, report)
    except (sqlite3.Error, KeyError, ValueError) as exc:
        report["error"] = str(exc)
    else:
        report["ok"] = bool(parts)
    return report
