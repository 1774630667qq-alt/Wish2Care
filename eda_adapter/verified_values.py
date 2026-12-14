"""Bound, reversible board-side Value metadata only. No editor or GUI calls.

Input selections must come from a board-identified schematic/PCB comparison.
Each resistor already has an unambiguous MPN, footprint and electrical identity.
The sole addition is a non-printed COMPONENT.attrs.Value override, analogous to
the existing non-printed supplier/MPN overrides. Never edit a DEVICE/FOOTPRINT
library or an ATTR (including its visibility, layer and z order). A successful
offline readback is not native DRC, approval or a manufacturing release.

Schema: https://prodocs.lceda.cn/cn/format/primitives/pcb/component/
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from tools.eda_boundary.native_records import effective_records, stream
from tools.eda_boundary.native_netlists import pcb_identity

DELTAS = (10, 4, 6)
COUNTS = ((65, 229, 664, 80), (29, 122, 305, 30), (44, 164, 428, 49))


def _expect(ok, reason):
    if not ok:
        raise ValueError(reason)


def _encode(item):
    return json.dumps(item, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _index(rows):
    index = {}
    for head, body in rows:
        key = (head["type"], str(head.get("id", "")))
        _expect(key not in index, "duplicate live record")
        index[key] = head, body
    return index


def _old(f, number, file_sha, board_id, picks):
    _expect(number in (1, 2, 3) and isinstance(number, int) and not isinstance(number, bool),
            "bad PCB number")
    _expect(f.is_absolute() and f.resolve() == f and f.name == f"PCB{number}.epcb2" and
            f.stat().st_nlink == 1 and not f.is_symlink(), "not an independent input")
    raw = f.read_bytes()
    _expect(sha256(raw).hexdigest() == file_sha and raw.endswith(b"}") and
            raw.count(b"|\n") == raw.count(b"\n") and b"\r" not in raw, "different baseline framing")
    physical = pcb_identity(f, board_id)
    items = list(stream(f))
    libraries = {}
    for h, body in items:
        if h["type"] == "DOCHEAD":
            terminal = body
        elif h["type"] == "META" and terminal["docType"] == "DEVICE":
            libraries[terminal["uuid"]] = body["attributes"]
    _expect(terminal["uuid"] == board_id and terminal["docType"] == "PCB" and
            terminal["editVersion"] == "4.1.126" and len(items) == raw.count(b"\n") + 1,
            "not the selected native PCB segment")
    active = _index(effective_records(f, "PCB"))
    tally = Counter(h[0] for h in active)
    _expect(tuple(tally[t] for t in ("COMPONENT", "PAD_NET", "LINE", "VIA")) == COUNTS[number-1]
            and tally["POURED"] == tally["POUR"] == 2 and tally["FILL"] == 4 and
            tally["RULE"] == 17 and len(picks) == DELTAS[number-1], "inventory mismatch")
    ref_by_id = {}
    for (kind, _), (header, body) in active.items():
        if kind != "ATTR":
            continue
        _expect(body.get("key") != "Value", "separate Value ATTR must be reviewed")
        if body.get("key") == "Designator":
            _expect(body["parentId"] not in ref_by_id, "duplicate designator parent")
            ref_by_id[body["parentId"]] = body["value"]
    _expect(len(ref_by_id) == len(set(ref_by_id.values())) == len(physical) == tally["COMPONENT"],
            "ambiguous designator mapping")
    from eda_adapter.schematic_labels import RESISTOR, value_for
    from wish2care.catalog import CATALOG
    from wish2care.families.care_mesh_pro import build_care_mesh_pro
    ir = {c.ref: c for c in build_care_mesh_pro().boards[number-1].components}
    _expect(set(ir) == set(physical), "wrong source board")
    selected = {}
    for ref, pick in sorted(picks.items()):
        key = "COMPONENT", pick["component"]
        _, body = active[key]
        attrs = body["attrs"]
        fields, pins, _ = physical[ref]
        _expect(key not in selected and ref_by_id[key[1]] == ref and ref.startswith("R") and
                body["locked"] is True and body["zIndex"] == -1 and
                "Value" not in attrs and not pick["old_instance_value"], "not a fresh hidden value")
        _expect(pick["sku"] == fields["Supplier Part"] and pick["sku"] in RESISTOR and
                pick["device"] == fields["Device"] and pick["footprint"] == fields["Footprint"]
                and pick["uid"] == attrs["Unique ID"] and pick["channel"] == attrs["Channel ID"]
                and pick["pins"] == pins and set(pins) == {"1", "2"}, "selection not bound to pins")
        _expect(ir[ref].catalog_id == pick["source_ir"] == RESISTOR[pick["sku"]][0] and
                ir[ref].value in (None, "", pick["value"]), "resistor contract mismatch")
        rating = libraries[fields["Device"]]
        _expect(rating["Supplier Part"] == pick["sku"] and rating["Manufacturer Part"] == pick["mpn"]
                and rating["LCSC Part Name"] == pick["manufacturer_rating"]
                and rating["Footprint"] == pick["footprint"], "library differs from selected device")
        _expect(value_for(rating, CATALOG) == pick["value"], "nominal value not corroborated")
        selected[key] = pick["value"]
    _expect(f.read_bytes() == raw, "input changed")
    return raw, active, selected, max(h.get("ticket", 0) for h, _ in items)


def proposal(f: Path, number: int, file_sha: str, board_id: str, picks: dict) -> bytes:
    """Return file bytes only. No path is ever modified or opened in an application."""
    raw, active, selected, start = _old(f, number, file_sha, board_id, picks)
    edits = []
    for ticket, (key, value) in enumerate(selected.items(), start + 1):
        h, body = deepcopy(active[key])
        h["ticket"] = ticket
        body["attrs"]["Value"] = value
        edits.append(_encode(h) + b"||" + _encode(body))
    return raw + b"|\n" + b"|\n".join(edits) + b"|\n"


def verify(f: Path, new: Path, number: int, file_sha: str, board_id: str, picks: dict) -> dict:
    """Independent parsed-row and native-record readback, not just a hash comparison."""
    raw, active, selected, last_ticket = _old(f, number, file_sha, board_id, picks)
    _expect(new.is_absolute() and new.resolve() == new and new != f and
            new.name == f.name and new.stat().st_nlink == 1, "unexpected output path")
    payload = new.read_bytes()
    _expect(payload.startswith(raw + b"|\n") and payload.endswith(b"|\n"),
            "changed non-target prefix or malformed tail")
    history, current_history = list(stream(f)), list(stream(new))
    tail = current_history[len(history):]
    _expect(current_history[:len(history)] == history and len(tail) == len(selected) and
            {h["id"] for h, _ in tail} == {key[1] for key in selected} and
            all(h["type"] == "COMPONENT" and b is not None for h, b in tail) and
            [h["ticket"] for h, _ in tail] == list(range(last_ticket+1,last_ticket+1+len(tail))),
            "not a complete ordered append")
    final = _index(effective_records(new, "PCB"))
    _expect(final.keys() == active.keys(), "unexpected active object change")
    protected = sha256()
    for key, before in active.items():
        after = deepcopy(final[key])
        if key in selected:
            _expect(after[0]["ticket"] > last_ticket and
                    after[1]["attrs"].pop("Value") == selected[key], "different Value")
            after[0]["ticket"] = before[0]["ticket"]
        _expect(_encode(after) == _encode(before), "unexpected board change: " + str(key))
        protected.update(_encode(before) + b"\n")
    # Independently recover every physical pad; only the selected instance fields may differ.
    before_parts = pcb_identity(f, board_id)
    after_parts = pcb_identity(new, board_id)
    for ref, pick in picks.items():
        _expect(after_parts[ref][0].pop("Value") == pick["value"], "not an effective override")
    _expect(before_parts == after_parts and f.read_bytes() == raw and new.read_bytes() == payload,
            "device, pad, net or input drift")
    return {"before": file_sha, "after": sha256(payload).hexdigest(),
            "prefix_bytes": len(raw), "tail_sha256": sha256(payload[len(raw):]).hexdigest(),
            "active_objects": len(active), "invariant_digest": protected.hexdigest(),
            "changed": len(selected), "new_tickets": [last_ticket + 1, last_ticket + len(selected)],
            "attribute": "COMPONENT.attrs.Value", "printed_attributes_changed": 0,
            "native_drc": None, "release": False}
