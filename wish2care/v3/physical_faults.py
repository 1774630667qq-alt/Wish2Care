"""Per-instance fault injection in disposable copies of native R6 snapshots."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import Iterator
from uuid import NAMESPACE_OID, uuid5

from tools.eda_boundary.native_records import parse_record
from ..toolchain import toolchain_root
from .native import LCSC_TO_CATALOG, parse_native_epcb2


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _record(head, body):
    return f"{_json(head)}||{_json(body)}|\n"


def _replacement(part, sku, devices, output):
    if sku in devices:
        uid, meta = devices[sku]
        if meta["attributes"]["Footprint"] != part["footprint_uuid"]:
            raise ValueError(f"{part['ref']}: incompatible footprint for {sku}")
        return uid, meta["title"]
    if sku in LCSC_TO_CATALOG:
        raise ValueError(f"no embedded DEVICE for {sku}")

    # Give the unknown part its own document. Inheriting the old value or
    # overwriting a shared DEVICE would invalidate the missing-parameter control.
    uid = uuid5(NAMESPACE_OID, f"{part['id']}:{sku}").hex[:16]
    output.write(_record({"type": "DOCHEAD", "ticket": 1}, {"docType": "DEVICE", "uuid": uid}))
    output.write(_record({"type": "META", "ticket": 1, "id": "META"}, {
        "title": sku, "attributes": {"Supplier Part": sku, "Footprint": part["footprint_uuid"]}}))
    return uid, sku


def _mutate(source, output, fault, rename, cut):
    board = parse_native_epcb2(source)
    target = None
    if fault is not None:
        if not re.fullmatch(r"[A-Z]+[0-9]+=C[0-9]+", fault):
            raise ValueError("expected a fault of the form R22=C25804")
        ref, sku = fault.split("=")
        if ref not in board.components:
            raise ValueError(f"unknown designator {ref}")
        target = board.components[ref]["id"]

    pad_id = None
    if cut:
        pad_id, = (i for i, pad in board.pad_net_records.items() if pad["net"] == "VBUS_SENSE_ADC"
                   and board.components[pad["ref"]]["catalog_id"].startswith("mcu_"))

    # R6 embeds the library documents before the PCB. Preserve every unrelated
    # record byte-for-byte, including footprint and symbol designators.
    devices = {}
    doc = None
    with source.open(encoding="utf-8", newline="") as original:
        for line in original:
            head, body = parse_record(line.lstrip("\ufeff").rstrip("\r\n"))
            kind = head["type"]
            if kind == "DOCHEAD":
                doc = body["docType"]
                if doc == "DEVICE":
                    device_id = body["uuid"]
                elif doc == "PCB" and target:
                    uid, title = _replacement(board.components[ref], sku, devices, output)
            elif doc == "DEVICE" and target and kind == "META" and body:
                devices[body["attributes"]["Supplier Part"]] = device_id, body
            elif doc == "PCB" and body:
                if kind == "ATTR" and body["key"] == "Designator" and rename and body["value"] not in board.connectors:
                    body["value"] += "0"
                elif kind == "ATTR" and body["key"] == "Device" and body["parentId"] == target:
                    body["value"] = uid
                elif kind == "COMPONENT" and head["id"] == target:
                    attrs = body["attrs"]
                    attrs["DeviceName"] = _json({"name": title, "source": "", "uuid": uid})
                    for field in ("Value", "Manufacturer", "Manufacturer Part", "Supplier"):
                        attrs.pop(field, None)
                elif kind == "PAD_NET" and head["id"] == pad_id:
                    body["padNet"] = ""
                else:
                    output.write(line)
                    continue
                line = _record(head, body)
            output.write(line)


@contextmanager
def mutated_board(source: Path, *, fault: str | None = None, rename: bool = False,
                  cut: bool = False) -> Iterator[Path]:
    """Apply a REF=SKU substitution, internal renumbering and/or an MCU sense cut."""
    tmp = toolchain_root(ci=os.environ.get("CI") == "true") / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="v3-fault-", dir=tmp) as work:
        copy = Path(work) / source.name
        with copy.open("x", encoding="utf-8", newline="") as output:
            _mutate(source, output, fault, rename, cut)
        yield copy
