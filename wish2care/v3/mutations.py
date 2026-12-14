"""M0 fault injections in disposable copies of the frozen native and C sources."""
from __future__ import annotations

from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from tools.eda_boundary.native_records import parse_record
from ..toolchain import toolchain_root
from .contracts import ExternalLoadContract, power_qualification
from .native import parse_native_epcb2
from .native_rules import audit_native_rule

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "designs/staging/care_mesh_pro_v2"
FIRMWARE = ROOT / "firmware/care_mesh_pro"
DONOR = ROOT / "designs/care_node_mini/pcb/PCB1.epcb2"


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _replace(path, old, new):
    data = path.read_bytes()
    if data.count(old.encode()) != 1:
        raise ValueError(f"{path.name}: missing or ambiguous mutation site {old}")
    path.write_bytes(data.replace(old.encode(), new.encode()))


def _json(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _record(path, ident, field, old, new):
    data = path.read_bytes()
    prefix = ('"id":' + _json(ident) + '}||').encode()
    if data.count(prefix) != 1:
        raise ValueError(f"{ident}: ambiguous record")
    start = data.index(prefix) + len(prefix)
    end = data.index(b'|', start)
    body = json.loads(data[start:end])
    if body[field] != old:
        raise ValueError(f"{ident}: unexpected {field}")
    body[field] = new
    path.write_bytes(data[:start] + _json(body).encode() + data[end:])


def _pad(path, board, ref, pin, old, new):
    ident, = [ident for ident, record in board.pad_net_records.items()
              if record["ref"] == ref and record["pin"] == pin]
    _record(path, ident, "padNet", old, new)


def _regulator(path, board):
    """Transplant the real C6186 device, footprint and four-pad assignment."""
    donor = DONOR.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    blocks = {}
    regulators = []
    for line in donor:
        head, body = parse_record(line.rstrip("\n"))
        if head["type"] == "DOCHEAD":
            key = body["docType"], body["uuid"]
            blocks[key] = []
        blocks[key].append(line)
        if key[0] == "DEVICE" and head["type"] == "META" and body["attributes"].get("Supplier Part") == "C6186":
            regulators.append((key[1], body["attributes"]["Footprint"]))
    (device, footprint), = regulators
    pcb, = [lines for (kind, _), lines in blocks.items() if kind == "PCB"]
    rows = [parse_record(line.rstrip("\n")) for line in pcb]
    original, = [h["id"] for h, b in rows if h["type"] == "COMPONENT" and b and device in b["attrs"]["DeviceName"]]
    donor_part, = [b for h, b in rows if h["type"] == "COMPONENT" and h["id"] == original]
    target = board.components["U1"]["id"]
    replacements = []
    for h, b in rows:
        if h["type"] == "PAD_NET" and json.loads(h["id"])[1] == original:
            h["id"] = h["id"].replace(original, target)
            if b["padNet"] == "VBUS":
                b["padNet"] = "VBAT"
            replacements.append(_json(h) + "||" + _json(b) + "|\n")
    dest = blocks["DEVICE", device] + blocks["FOOTPRINT", footprint]
    for line in path.read_text(encoding="utf-8-sig").splitlines(keepends=True):
        h, b = parse_record(line.rstrip("\n"))
        if h["type"] == "PAD_NET" and json.loads(h["id"])[1] == target:
            continue
        if h["type"] == "ATTR" and b and b["parentId"] == target and b["key"] == "Device":
            b["value"] = device
        elif h["type"] == "COMPONENT" and h["id"] == target:
            dest.extend(replacements)
            b["attrs"]["DeviceName"] = donor_part["attrs"]["DeviceName"]
            b["pinSwapInfo"] = {i.replace(original, target): v for i, v in donor_part["pinSwapInfo"].items()}
        else:
            dest.append(line)
            continue
        dest.append(_json(h) + "||" + _json(b) + "|\n")
    path.write_bytes("".join(dest).encode())


def _mutate(code, path, board):
    if code == 1:
        _replace(path, "hal_gpio_write(PIN_BUZZER_PWM, alarm && hal_time_ms() % 200U < 120U);",
                 "hal_pwm_set_tone_hz(0U, alarm ? 2700U : 2200U); hal_pwm_set_duty_permille(0U, alarm ? 200U : 0U);")
    elif code == 2:
        _pad(path, board, "U2", "5", "WATER_ADC", "")
        _pad(path, board, "U2", "10", "", "WATER_ADC")
    elif code == 3:
        _replace(path, "1.86f : 1.80f", "2.66f : 2.60f")
    elif code == 4:
        _pad(path, board, "R6", "1", "3V3", "GND")
    elif code == 5:
        _regulator(path, board)
    elif code == 6:
        _replace(path, "adc1_channel_t channel;", "adc1_channel_t channel;\n    gpio_set_direction(PIN_BAT_ADC, GPIO_MODE_OUTPUT);")
    elif code == 7:
        _replace(path, "= input.occupied || input.door_open;", "= !(input.occupied || input.door_open);")
    elif code in (8, 9):
        ref = "D2" if code == 8 else "D1"
        first, second = (board.components[ref]["pin_nets"][pin] for pin in ("1", "2"))
        _pad(path, board, ref, "1", first, second)
        _pad(path, board, ref, "2", second, first)
    elif code == 10:
        top, = [p for p in board.pours if p["layer"] == 1]
        contour = top["path"][0]
        # Extend the edge bounding the RF recess into the forbidden area.
        y = min(point[1] for point in board.keepouts[0]["polygon"]) / .0254
        moved = [n + 100 if isinstance(n, (int, float)) and abs(n - y + 12) < .01 else n for n in contour]
        _record(path, top["id"], "path", top["path"], [moved, *top["path"][1:]])
    elif code == 11:
        _pad(path, board, "J5", "2", "RADAR_RETURN", "GND")


# Numbering follows the shipped audit/sbh_fixtures.py regression matrix.
_CASES = (
    (1, 1, "main.cpp", "SBH-001B"), (2, 2, None, "ADC2"), (3, 1, "care_eolr_safety.c", "classifier"),
    (4, 2, None, "I2C_SDA"), (5, 2, None, "C6186"), (6, 2, "hal_esp32.c", "GPIO34"),
    (7, 2, "care_bathroom_syncope.c", "inverted"), (8, 3, None, "flyback"),
    (9, 3, None, "SS14"), (10, 2, None, "layer 1 POUR"), (11, 2, None, "SBH-011-LOW-SIDE-BYPASS"),
)


def _run(work, stage, firmware, report):
    projects = list(stage.glob("*.eprj3"))
    if len(projects) != 1:
        raise ValueError("missing or ambiguous R6 project profile")
    project, = projects
    profile = json.loads(project.read_bytes())["profile"]
    common = work / "common"
    shutil.copytree(firmware / "common", common)
    report["common_sources"] = {p.name: _sha(p) for p in sorted(common.iterdir()) if p.is_file()}
    report["regulator_donor_sha256"] = _sha(DONOR)
    boards = {}
    for i in (1, 2, 3):
        source = stage / "pcb" / f"PCB{i}.epcb2"
        pcb = work / source.name
        shutil.copyfile(source, pcb)
        board = parse_native_epcb2(pcb)
        if profile["pcbs"][board.pcb_uuid]["board"] != board.board_uuid:
            raise ValueError("PCB/board identity mismatch")
        target = profile["boards"][board.board_uuid]["title"].lower().replace("-", "_")
        if target not in {"carecore_hub", "caresentinel_wet", "carepager_mate"}:
            raise ValueError("unknown firmware target")
        shutil.copytree(firmware / target / "src", work / target / "src")
        boards[i] = board, pcb, target
        report["boards"][target] = {"pcb": pcb.name, "sha256": _sha(pcb), "board_uuid": board.board_uuid,
                                    "sources": {p.relative_to(work).as_posix(): _sha(p)
                                                for p in sorted((work / target / "src").iterdir()) if p.is_file()},
                                    "components": len(board.components), "pads": len(board.pad_net_records),
                                    "nc": sum(not r["net"] for r in board.pad_net_records.values()),
                                    "keepouts": [r["layer"] for r in board.keepouts],
                                    "pours": [r["layer"] for r in board.pours],
                                    "connectors": {ref: asdict(c) for ref, c in board.connectors.items()},
                                    "loads": {ref: asdict(load) for ref, load in board.loads.items()}}
    radar = ExternalLoadContract.radar_rd_03l_v2()
    for number, i, source, expected in _CASES:
        code = f"SBH-{number:03}"
        board, pcb, target = boards[i]
        path = pcb
        if source:
            path = (work / target / "src" if source == "main.cpp" else common) / source
        original = path.read_bytes()
        load = radar if number == 11 else None
        if number in (1, 11):
            history = audit_native_rule(code, pcb, work, target)
            report["historical"].append(history)
            if number == 1:
                _replace(path, "hal_pwm_set_tone_hz(0U, alarm ? 2700U : 2200U);",
                         "hal_gpio_write(PIN_BUZZER_PWM, alarm && hal_time_ms() % 200U < 120U);")
                _replace(path, "hal_pwm_set_duty_permille(0U, alarm ? 200U : 0U);", "")
            else:
                _pad(path, board, "J5", "1", "VBAT", "3V3")
                report["blocked"].append(audit_native_rule(code, pcb, work, target, replace(radar, input_voltage_v=None)))
        before = _sha(path)
        clean = audit_native_rule(code, pcb, work, target, load)
        report["negative_cases"].append(dict(clean, sha256=before, target=target))
        _mutate(number, path, board)
        after = _sha(path)
        mutant = audit_native_rule(code, pcb, work, target, load)
        killed = (clean["status"] == "PASS" and before != after and mutant["status"] == "FAIL" and
                  any(expected in issue for issue in mutant["violations"]))
        report["mutations"].append(dict(mutant, file=path.relative_to(work).as_posix(), pcb=pcb.name,
                                         baseline_status=clean["status"], baseline_violations=clean["violations"],
                                         target=target, original_sha256=hashlib.sha256(original).hexdigest(),
                                         before_sha256=before, after_sha256=after, expected=expected, killed=killed))
        path.write_bytes(original)
    _, pcb, target = boards[2]
    report["blocked"].append(audit_native_rule("SBH-007", pcb, work, boards[1][2]))
    report["blocked"].append(audit_native_rule("SBH-010", work / "missing.epcb2", work, target))
    report["blocked"].append(audit_native_rule("SBH-007", pcb, work / "missing", target))
    source = common / "care_bathroom_syncope.c"
    _replace(source, "output->mmwave_power_gate = input.occupied || input.door_open;", "")
    report["blocked"].append(audit_native_rule("SBH-007", pcb, work, target))
    shutil.copyfile(firmware / "common" / source.name, source)
    _pad(pcb, boards[2][0], "J5", "2", "RADAR_RETURN", "")
    report["blocked"].append(audit_native_rule("SBH-011", pcb, work, target, radar))


def mutation_qualification(*, stage: Path = STAGE, firmware: Path = FIRMWARE) -> dict:
    report = {"ok": False, "boards": {}, "mutations": [], "negative_cases": [], "historical": [],
              "blocked": [], "score_percent": 0.0}
    try:
        report["power"] = power_qualification()
        tmp = toolchain_root() / "tmp"
        tmp.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(prefix="v3-native-", dir=tmp) as work:
            _run(Path(work), Path(stage), Path(firmware), report)
    except (ValueError, KeyError, OSError, TypeError, IndexError) as exc:
        report.update(status="BLOCKED", reason=str(exc))
        for number, *_ in _CASES[len(report["mutations"]):]:
            report["mutations"].append({"rule": f"SBH-{number:03}", "status": "BLOCKED", "applicable": True,
                                        "inputs_complete": False, "executed": False, "detected": False, "killed": False})
        return report
    killed = sum(row["killed"] for row in report["mutations"])
    report["score_percent"] = 100 * killed / len(_CASES)
    report["ok"] = (killed == len(_CASES) and report["power"]["ok"] and
                    all(r["status"] == "BLOCKED" and not r["detected"] for r in report["blocked"]) and
                    all(r["detected"] for r in report["historical"]))
    incomplete = any(r["status"] == "BLOCKED" for key in ("mutations", "negative_cases", "historical") for r in report[key])
    report["status"] = "BLOCKED" if incomplete else "PASS" if report["ok"] else "FAIL"
    return report
