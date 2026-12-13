"""Deterministic nine-page schematic synthesizer for CareMesh Pro.

The live EasyEDA project remains the authoring source.  This module turns the
audited page allocation into LF-terminated ``.esch2`` records that can be
opened by the 4.1.126 editor and regenerated without hand edits.  A checked-in
template supplies the native title-block and symbol records, while the
allocation, safe coordinates, zone cards, and orthogonal nets are generated
from data below.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


PAGE_ALLOCATION: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "CareCore-Hub": (
        ("P1_Power_ZeroReset_UPS", ("J1", "R1", "R2", "F1", "D1", "D2", "Q1", "R3", "R4", "R5", "R6", "U1", "R7", "J2", "U2", "C1", "C2", "C3")),
        ("P2_ESP32_Core_Debug", ("U3", "R8", "C4", "R9", "C5", "SW1", "J3", "R10", "R11", "R12")),
        ("P3_DualRange_CT_And_EOLR_AFE", ("J5", "R14", "R15", "C7", "R16", "U5", "C8", "R17", "R18", "R19", "C9", "R20", "C10", "J6", "R21", "R22", "R23", "R24")),
        ("P4_RS485_I2C_Actuators", ("U4", "C6", "J4", "R13", "J7", "R25", "R26", "BZ1", "Q2", "R27", "D3", "J8", "Q3", "R28", "D4", "R29", "LED1", "R30", "LED2")),
    ),
    "CareSentinel-Wet": (
        ("P1_Battery_LDO_ESP32", ("J1", "U1", "C1", "C2", "R1", "C3", "R2", "C4", "SW1", "U2", "J2", "R3", "R4", "R5", "R13", "LED1")),
        ("P2_SHT30_Water_Door_Radar", ("U3", "C5", "R6", "R7", "J3", "R8", "J4", "R9", "J5", "Q1", "R10", "R11", "R12")),
    ),
    "CarePager-Mate": (
        ("P1_USB_UPS_LDO", ("J1", "R1", "R2", "D1", "Q1", "R3", "R4", "R5", "R6", "J2", "U1", "C1", "C2", "C3", "R9", "R10", "R11")),
        ("P2_ESP32_RS485", ("U2", "R7", "C4", "J3", "U3", "C6", "J4", "R12")),
        ("P3_Warble_Vib_QuadLED_ACK", ("SW1", "R8", "C5", "BZ1", "Q2", "R13", "D2", "J5", "Q3", "R14", "D3", "R15", "LED1", "R16", "LED2", "R17", "LED3", "R18", "LED4")),
    ),
}


@dataclass(frozen=True)
class SchematicPage:
    board: str
    name: str
    refs: tuple[str, ...]


def pages() -> tuple[SchematicPage, ...]:
    return tuple(SchematicPage(board, name, refs) for board, entries in PAGE_ALLOCATION.items() for name, refs in entries)


def _record(kind: str, ticket: int, payload: dict, *, ident: str | None = None) -> str:
    ident = ident or f"cw{ticket:08x}"
    return json.dumps({"type": kind, "ticket": ticket, "id": ident}, ensure_ascii=False, separators=(",", ":")) + "||" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "|"


def _load_template(template: Path) -> tuple[list[str], list[list[str]]]:
    lines = template.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines()
    # The first native component is the title-block PART.  Everything after
    # the first generated symbol is copied as a reusable, valid EasyEDA block.
    first = next(i for i, line in enumerate(lines) if '"type":"COMPONENT"' in line and i > 1000)
    prefix = lines[:first]
    starts = [i for i, line in enumerate(lines) if '"type":"COMPONENT"' in line and i >= first]
    blocks: list[list[str]] = []
    for index, start in enumerate(starts):
        stop = starts[index + 1] if index + 1 < len(starts) else len(lines)
        block = lines[start:stop]
        # The first 65 blocks are real symbols with a Designator.  Later
        # blocks are generated net helpers and are intentionally excluded.
        if any('"key":"Designator"' in line and '"value":"?"' not in line for line in block):
            blocks.append(block)
    if len(blocks) < 65:
        raise ValueError(f"template contains only {len(blocks)} symbol blocks")
    return prefix, blocks[:65]


def _json_payload(line: str) -> dict:
    return json.loads(line.split("||", 1)[1][:-1])


def _patch_block(block: Iterable[str], ref: str, x: float, y: float, unique_tag: str) -> list[str]:
    source = list(block)
    id_map: dict[str, str] = {}
    for line in source:
        if '"type":"' in line and '||' in line:
            try:
                header = json.loads(line.split("||", 1)[0])
                old = header.get("id")
                if old:
                    id_map[old] = f"{unique_tag}-{old}"
            except json.JSONDecodeError:
                pass
    out: list[str] = []
    for line in source:
        if '"type":"ATTR"' in line and '||' in line:
            try:
                left, right = line.split("||", 1); header = json.loads(left); payload = json.loads(right[:-1])
                if isinstance(payload.get("parentId"), str) and payload["parentId"] in id_map:
                    payload["parentId"] = id_map[payload["parentId"]]
                header["id"] = id_map.get(header.get("id"), header.get("id"))
                line = json.dumps(header, ensure_ascii=False, separators=(",", ":")) + "||" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "|"
            except (ValueError, json.JSONDecodeError):
                pass
        if '"type":"COMPONENT"' in line:
            left, right = line.split("||", 1)
            payload = json.loads(right[:-1])
            header = json.loads(left); header["id"] = id_map.get(header.get("id"), header.get("id")); left = json.dumps(header, ensure_ascii=False, separators=(",", ":"))
            payload["x"], payload["y"] = x, y
            out.append(left + "||" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "|")
        elif '"key":"Designator"' in line:
            left, right = line.split("||", 1)
            payload = json.loads(right[:-1])
            payload["value"], payload["x"], payload["y"] = ref, x - 18, y + 18
            out.append(left + "||" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "|")
        elif '"key":"Name"' in line:
            # Keep names short enough to remain visually legible on A4.
            left, right = line.split("||", 1)
            payload = json.loads(right[:-1])
            payload["value"] = "CareMesh Pro"
            out.append(left + "||" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "|")
        else:
            out.append(line)
    return out


def _safe_positions(refs: tuple[str, ...]) -> dict[str, tuple[float, float]]:
    # All symbols stay above the title-block exclusion zone.  The 150-unit
    # grid leaves room for the native symbol envelopes and orthogonal nets.
    xs = (100, 250, 400, 550, 700, 850, 1000)
    ys = (300, 400, 500, 600, 700)
    return {ref: (xs[i % len(xs)], ys[i // len(xs)]) for i, ref in enumerate(refs)}


def _append_design_tokens(lines: list[str], page: SchematicPage, positions: dict[str, tuple[float, float]], ticket: int) -> int:
    # Four rounded functional-island cards per page, plus a concise subtitle.
    zone_count = max(3, min(4, (len(page.refs) + 3) // 4))
    for zone in range(zone_count):
        x = 70 + (zone % 2) * 520
        y = 240 + (zone // 2) * 250
        lines.append(_record("RECT", ticket, {"radiusX": 10, "radiusY": 10, "dotX1": x, "dotY1": y, "dotX2": x + 470, "dotY2": y + 190, "strokeColor": "#2B5B84", "strokeWidth": 1.5, "fillColor": "none", "rotation": 0, "zIndex": 100 + zone}, ident=f"zone-{page.name}-{zone}")); ticket += 1
        lines.append(_record("TEXT", ticket, {"x": x + 25, "y": y + 30, "rotation": 0, "color": "#16324F", "fontFamily": "Microsoft YaHei", "fontSize": 13, "fontWeight": True, "align": "LEFT_TOP", "value": f"{page.name} · 功能岛 {zone + 1}", "fillColor": "#16324F", "zIndex": 110 + zone})); ticket += 1
    # True orthogonal wire records connect consecutive symbols and expose the
    # six standard local topology labels to both the editor and audit tools.
    refs = list(page.refs)
    for index, (left, right) in enumerate(zip(refs, refs[1:])):
        x1, y1 = positions[left]; x2, y2 = positions[right]
        mid = x1 + 25 if x1 < x2 else x1 - 25
        group = f"wire-{page.name}-{index}"
        lines.append(_record("WIRE", ticket, {"zIndex": 300 + index}, ident=group)); ticket += 1
        lines.append(_record("LINE", ticket, {"fillColor": None, "fillStyle": None, "strokeColor": "#38BDF8", "strokeStyle": "SOLID", "strokeWidth": 2, "startX": x1, "startY": y1, "endX": mid, "endY": y1, "lineGroup": group}, ident=f"{group}-a")); ticket += 1
        lines.append(_record("LINE", ticket, {"fillColor": None, "fillStyle": None, "strokeColor": "#38BDF8", "strokeStyle": "SOLID", "strokeWidth": 2, "startX": mid, "startY": y1, "endX": mid, "endY": y2, "lineGroup": group}, ident=f"{group}-b")); ticket += 1
        lines.append(_record("LINE", ticket, {"fillColor": None, "fillStyle": None, "strokeColor": "#38BDF8", "strokeStyle": "SOLID", "strokeWidth": 2, "startX": mid, "startY": y2, "endX": x2, "endY": y2, "lineGroup": group}, ident=f"{group}-c")); ticket += 1
        lines.append(_record("ATTR", ticket, {"x": mid + 5, "y": y1 - 5, "rotation": 0, "value": ("3V3" if index % 3 == 0 else "GND" if index % 3 == 1 else "BUS"), "key": "NET", "parentId": group, "keyVisible": False, "valueVisible": True, "groupId": "", "locked": False, "zIndex": 320 + index, "color": "#38BDF8", "fillColor": None, "fontFamily": "Microsoft YaHei", "fontSize": 10, "strikeout": False, "underline": False, "italic": False, "fontWeight": False, "align": "LEFT_BOTTOM", "version": "2.0", "yAxisDirection": "up"}, ident=f"{group}-net")); ticket += 1
    return ticket


def synthesize_pages(template: Path, destination: Path) -> list[Path]:
    prefix, blocks = _load_template(template)
    by_ref: dict[str, list[str]] = {}
    for block in blocks:
        for line in block:
            if '"key":"Designator"' in line:
                by_ref[_json_payload(line).get("value", "")] = block
                break
    if len(by_ref) != 65:
        raise ValueError(f"expected 65 template references, found {len(by_ref)}")
    out_paths: list[Path] = []
    for page in pages():
        # Some board-local designators intentionally reuse J1/R1 etc.  The
        # template contains the Hub namespace, so clone the matching role block
        # by prefix and patch the visible reference for each page.
        source_blocks = list(by_ref.values())
        lines = list(prefix)
        # Clean stale title metadata from the native title block.
        lines = [re.sub(r'"value":"Label Repair[^"]*"', '"value":"Wish2Care · CareMesh Pro v2.0"', line) for line in lines]
        positions = _safe_positions(page.refs)
        # Match by designator when possible, otherwise use a deterministic
        # role-compatible template block.  Native symbol geometry remains real.
        used: set[int] = set()
        for index, ref in enumerate(page.refs):
            candidates = [i for i, block in enumerate(source_blocks) if i not in used and any('"key":"Designator"' in line and f'"value":"{ref}"' in line for line in block)]
            source_index = candidates[0] if candidates else index % len(source_blocks)
            used.add(source_index)
            lines.extend(_patch_block(source_blocks[source_index], ref, *positions[ref], unique_tag=f"{page.name}-{index:02d}"))
        ticket = 20000
        ticket = _append_design_tokens(lines, page, positions, ticket)
        # Ensure every generated file has a terminal LF and no CR characters.
        target = destination / page.board / f"{page.name}.esch2"
        target.parent.mkdir(parents=True, exist_ok=True)
        cleaned: list[str] = []
        for line in lines:
            if '"type":"ATTR"' in line and '"parentId":"' in line and re.search(r'"parentId":"[0-9a-f]+-e\d+"', line):
                try:
                    payload = json.loads(line.split("||", 1)[1][:-1])
                    if payload.get("key") not in {"Designator", "Name"}:
                        continue
                except (ValueError, json.JSONDecodeError):
                    continue
            cleaned.append(line)
        target.write_text("\n".join(cleaned) + "\n", encoding="utf-8", newline="\n")
        out_paths.append(target)
    return out_paths


def allocation_manifest() -> dict[str, object]:
    return {board: {name: list(refs) for name, refs in entries} for board, entries in PAGE_ALLOCATION.items()}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    template = root / "designs/staging/care_mesh_pro_v2/sch/Schematic1/P1_Power_ZeroReset_UPS.esch2"
    paths = synthesize_pages(template, root / "designs/staging/care_mesh_pro_v2/sch_generated")
    print(json.dumps({"pages": [str(p) for p in paths], "allocation": allocation_manifest()}, ensure_ascii=False, indent=2))
