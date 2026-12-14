"""Read-only V3G-09 verification of retained sources, build logs and ESP32 images."""
from __future__ import annotations

from configparser import ConfigParser, Error as ConfigError
from hashlib import sha256
import json
from mmap import ACCESS_READ, mmap
import os
from pathlib import Path
import re
import tempfile

from wish2care.toolchain import toolchain_root

_CORE = Path(__file__).resolve().parents[2] / "firmware/v3_core"
_TARGETS = {"T1": 1, "T2": 2, "T3": 3, "T4": 4}
_FILES = ("board_pins.h", "module_config.h", "module_config.c", "main.cpp", "build_id.h")
_FIELDS = {
    "ACK_BTN": "ack", "DOOR_CONTACT": "door", "MMWAVE_OUT": "radar", "MMWAVE_PWR_GATE": "radar_gate",
    "WATER_ADC": "water", "I2C_SDA": "sda", "I2C_SCL": "scl", "VBUS_SENSE_ADC": "vbus",
    "BAT_ADC": "battery", "BUZZER_PWM": "buzzer", "NIGHT_LIGHT_PWM": "light", "VIB_DRIVE": "vibration",
    "STATUS_LED_R": "led_red", "STATUS_LED_G": "led_green",
}
_CHANNELS = {"EOLR_ADC": "eolr", "CT_HI_ADC": "ct_hi", "CT_LO_ADC": "ct_lo"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _base() -> Path:
    if os.name == "nt":
        return Path("D:/Wish2Care_Toolchains")
    if "WISH2CARE_TOOLCHAIN_ROOT" in os.environ or "WISH2CARE_CI_TOOLCHAIN_ROOT" in os.environ:
        return toolchain_root().resolve()
    return Path(tempfile.gettempdir()) / "wish2care-toolchains"


def _read(path: Path) -> bytes:
    _require(path.resolve(strict=True) == path and path.is_file(), f"invalid evidence path: {path}")
    return path.read_bytes()


def _passed(item):
    _require(item["ok"] is True and item["status"] == "pass", "missing successful qualification")


def _zero(value):
    return type(value) is int and value == 0


def _log(result, path):
    _passed(result)
    _require(_zero(result["returncode"]) and _zero(result["warnings"]), f"{path.name}: build failed or warned")
    _require(Path(result["log_path"]) == path, f"misattributed {path.name}")
    raw = _read(path)
    _require(sha256(raw).hexdigest() == result["log_sha256"], f"{path.name}: SHA-256 mismatch")
    _require(not re.search(rb"(?i)\bwarning\b", raw) and "警告".encode() not in raw, f"{path.name}: warning")
    return raw


def _peer_masks(family, ids):
    masks = {name: {} for name in ids}
    for link in family["links"]:
        a, b = link["source"], link["target"]
        bus = {"ESP-NOW": "RADIO_PEERS", "RS-485": "SERIAL_PEERS"}[link["protocol"]]
        _require(a != b, "self link")
        for src, dst in ((a, b), (b, a)):
            masks[src][bus] = masks[src].get(bus, 0) | (1 << (ids[dst] - 1))
    return masks


def _field(role):
    if role in _FIELDS:
        return _FIELDS[role]
    channel = re.fullmatch(r"(EOLR_ADC|CT_HI_ADC|CT_LO_ADC)(?:_([1-6]))?", role)
    _require(channel, f"unknown GPIO role {role}")
    return f"{_CHANNELS[channel[1]]}[{int(channel[2] or 1) - 1}]"


def _board_sources(board, masks, files):
    name = board["board_id"]
    pins, config, source, main, _ = (files[f"{name}/{key}"] for key in _FILES)
    gpio = board["gpio"]
    defines = {"NODE_ID": str(board["node_id"]), **{k: f"{v}U" for k, v in masks.items()}}
    assigned = {"required_mask": "cfg.peer_mask"}
    if board.get("entryway_confirmation"):
        _require(board["zone"] == "entryway" and {"DOOR_CONTACT", "MMWAVE_OUT"} <= gpio.keys(), "exit sensors")
        assigned["entryway"] = "true"
    used = {}
    rows = []
    for module in board["modules"]:
        _require(module["board_id"] == name, f"{name}: module owner")
        for role, pin in module["gpio"].items():
            _require(role not in used and type(pin) is int and 0 <= pin < 40, f"{name}: {role}")
            used[role] = pin
            defines[f"PIN_{role}"] = str(pin)
            if role not in {"RS485_RX", "RS485_TX", "RS485_DE"}:
                assigned[_field(role)] = f"PIN_{role}"
        timer = "-1"
        if module["ledc_timer"] is not None:
            role, = (key for key in module["gpio"] if key.endswith("_PWM"))
            timer = f"TIMER_{role}"
            defines[timer] = str(module["ledc_timer"])
            defines[f"HZ_{role}"] = f'{module["frequency_hz"]}U'
            _require(f"attach_pwm(PIN_{role}, {timer}, HZ_{role});" in main, f"{name}: timer binding")
            if role == "BUZZER_PWM":
                assigned["passive_buzzer"] = "true"
        if module["module"] == "RadarPresence":
            _require(type(module["warmup_ms"]) is int and module["warmup_ms"] > 0, "radar warm-up")
            assigned["warmup_ms"] = f'{module["warmup_ms"]}U'
        if module["module"] == "EnvironmentalI2C":
            _require(f'sensor = {int(module["i2c_addr"], 0):#04x};' in main, f"{name}: I2C address")
        rows.append(tuple(json.dumps(module[k]) for k in ("instance_id", "module", "candidate")) + (timer,))
    _require(used == gpio and len(set(used.values())) == len(used), f"{name}: module GPIO mismatch")
    macros = re.findall(r"^#define (\w+) (\w+)$", pins, re.M)
    _require(len(macros) == len(defines) and dict(macros) == defines, f"{name}: pin definitions")
    actual = re.findall(r'^\s*\{("[^"]*"), ("[^"]*"), ("[^"]*"), ([\w-]+)\},$', source, re.M)
    _require(rows == actual and f"{name}_modules[{len(rows)}]" in config and f"{name}_modules[]" in source,
             f"{name}: module table")
    values = re.findall(r"cfg\.([\w\[\]]+) = ([^;]+);", source)
    cfg = dict(values)
    _require(len(values) == len(cfg) and set(cfg.pop("peer_mask").split(" | ")) == (set(masks) or {"0"})
             and cfg == assigned, f"{name}: core config")
    _require(all('#include "board_pins.h"' in text and '#include "module_config.h"' in text for text in (main, source))
             and '#include "build_id.h"' in main and 'CARE_BUILD_ID' in main
             and '#include "care_v3.h"' in config and "care_v3_config_default(NODE_ID, generation)" in source
             and all(f"{name}_config(uint32_t generation)" in text for text in (config, source))
             and f"{name}_config(boot)" in main and "care_v3_node_init(&node, &config)" in main
             and "care_v3_node_tick(&node, &hal, now_ms);" in main, f"{name}: shared C99 core")
    for bus, drain in (("RADIO_PEERS", "drain_radio"), ("SERIAL_PEERS", "drain_serial")):
        _require((f"deliver(data, {bus}, now)" in main) == (bus in masks)
                 and (f"{drain}(now_ms);" in main) == (bus in masks), f"{name}: {bus}")


def _sources(root, item, family, masks, core):
    expected = {"host.c", "shared_core.c", "platformio.ini"} | {f"{n}/{p}" for n in masks for p in _FILES}
    _require(set(item["sources_sha256_lf"]) == expected, "incomplete source manifest")
    files, hashes = {}, {}
    for key in sorted(expected):
        raw = _read(root / key).replace(b"\r\n", b"\n")
        hashes[key] = sha256(raw).hexdigest()
        _require(item["sources_sha256_lf"][key] == hashes[key], f"{key}: SHA-256 mismatch")
        files[key] = raw.decode("utf-8")
    _require(files["shared_core.c"].strip() == '#include "care_v3.c"', "shared core wrapper")
    ini = ConfigParser(interpolation=None)
    ini.read_string(files["platformio.ini"])
    _require(set(ini.sections()) == {"platformio", "env", *(f"env:{n}" for n in masks)}
             and dict(ini["platformio"]) == {"src_dir": "."}
             and dict(ini["env"]) == {"platform": "espressif32", "board": "esp32dev", "framework": "arduino",
                                      "build_flags": '-I"${sysenv.CARE_V3_CORE}"'}, "PlatformIO source configuration")
    bound = {k: v for k, v in hashes.items() if not k.endswith("/build_id.h")}
    bound.update({f"firmware/v3_core/{k}": v for k, v in core.items()})
    _require(set(item["build_ids"]) == set(masks), "board build IDs")
    for board in family["boards"]:
        name = board["board_id"]
        _board_sources(board, masks[name], files)
        filters = f"+<shared_core.c> +<{name}/module_config.c> +<{name}/main.cpp>"
        _require(dict(ini[f"env:{name}"]) == {"build_src_filter": filters}, f"{name}: PlatformIO sources")
        payload = {"board_id": name, "sources_sha256_lf": bound}
        digest = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        _require(item["build_ids"][name] == digest and files[f"{name}/build_id.h"].splitlines() == [
            "#pragma once", f'#define CARE_BUILD_ID "W2C_V3_BUILD_ID={digest}"'], f"{name}: source build ID")
    return files["host.c"]


def _host(result, source, boards, masks):
    _require(_zero(result["run_returncode"]), "host execution failed")
    counts = result["counts"]
    keys = ("nodes", "cases", "checks", "heartbeats", "events", "acks")
    _require(set(counts) == set(keys) and all(type(counts[k]) is int and counts[k] >= 0 for k in keys)
             and result["stdout"] == " ".join(f"{k}={counts[k]}" for k in keys), "host stdout/counts mismatch")
    n = len(boards)
    _require(counts["nodes"] == n and f"#define COUNT {n}\n" in source
             and ", ".join(f"{name}_config" for name in masks) in source
             and all(f'#include "{name}/module_config.h"' in source for name in masks)
             and "care_v3_node_tick(&b->node, &b->hal, now);" in source, "host board/core bindings")
    _require(all(check in source for check in ("CARE_V3_OCCUPIED", "CARE_V3_AWAY_CONFIRMED",
             "CARE_V3_LINK_STALE_FAILSAFE", "fresh_heartbeats >= 2", "connected = false;",
             "CHECK(pager->node.alarm);", "CHECK(!sensor->node.pending_events && !pager->node.alarm);")),
             "host occupancy, lease or ACK checks")
    degree = [(m.get("RADIO_PEERS", 0) | m.get("SERIAL_PEERS", 0)).bit_count() for m in masks.values()]
    if n > 1:
        _require(all(degree), "disconnected host node")
    cases = acks = 0
    for i, board in enumerate(boards):
        if "CT_LO_ADC" in board["gpio"]:
            _require("persistent_load_risk && n->ct[k].alert" in source, "host load failsafe")
        for role in board["gpio"]:
            if role != "WATER_ADC" and not role.startswith("EOLR_ADC"):
                continue
            cases += 1
            level = 1800 if role == "WATER_ADC" else 600
            for j, pager in enumerate(boards):
                if "ACK_BTN" not in pager["gpio"]:
                    continue
                call = f"exercise(&boards[{i}], &boards[{j}], boards[{i}].node.config.{_field(role)}, {level});"
                if source.count(call) == 1:
                    acks += degree[j]
                    break
            else:
                raise ValueError(f"host exercise missing: {board['board_id']}/{role}")
    _require(cases > 0 and counts["cases"] == source.count("exercise(&boards[") == cases
             and counts["checks"] >= 2 * n + 4 * cases + 2, "host scenario coverage")
    # One heartbeat at boot and six over 60 s. Each ACK is broadcast once to every peer.
    _require(counts["heartbeats"] == 7 * sum(degree) and counts["acks"] == acks
             and (counts["events"] >= cases if n > 1 else counts["events"] == 0), "host heartbeat, event or ACK count")


def _image(image, directory, kind, digest):
    path = directory / f"firmware.{kind}"
    _require(Path(image[f"{kind}_path"]) == path and path.resolve(strict=True) == path, f"{path}: image owner")
    size = image[f"{kind}_bytes"]
    _require(type(size) is int and path.stat().st_size == size and size > 208, f"{path}: image size")
    with path.open("rb") as stream, mmap(stream.fileno(), 0, access=ACCESS_READ) as data:
        _require(data[:16].hex() == image[f"{kind}_header"], f"{path}: reported header")
        if kind == "elf":
            # ELF32 little-endian executable, EM_XTENSA.
            _require(data[:7] == b"\x7fELF\x01\x01\x01" and data[16:20] == b"\x02\x00\x5e\x00", f"{path}: ELF header")
        else:
            # ESP32 Arduino elf2image embeds the SHA of its input in esp_app_desc_t.
            _require(data[0] == 0xe9 and 1 <= data[1] <= 16 and data[12:14] == b"\0\0"
                     and data[32:36] == b"\x32\x54\xcd\xab", f"{path}: ESP32 app header")
            _require(data[0xb0:0xd0].hex() == image["elf_sha256"], f"{path}: mismatched ELF/BIN pair")
        _require(data.find(f"W2C_V3_BUILD_ID={digest}".encode()) != -1, f"{path}: wrong source build ID")
        _require(sha256(data).hexdigest() == image[f"{kind}_sha256"], f"{path}: SHA-256 mismatch")


def _topology(label, item, family, core, base):
    _passed(item)
    _require(_zero(item["warnings"]) and family["status"] == "sat" and family["topology"] == label
             and family["protocol_version"] == 3, "family or warning status")
    boards = family["boards"]
    ids = {b["board_id"]: b["node_id"] for b in boards}
    leases = family["heartbeat_leases"]
    _require(len(leases) == len(ids) and {row["board_id"]: row["node_id"] for row in leases} == ids
             and all((row["heartbeat_ms"], row["lease_ms"], row["recovery_frames"]) == (10000, 30000, 2)
                     for row in leases), "heartbeat lease configuration")
    _require(len(boards) == len(ids) == len(set(ids.values())) == _TARGETS[label] and item["boards"] == list(ids)
             and all(re.fullmatch(r"[a-zA-Z_]\w*", name) and type(node) is int and 1 <= node <= 6
                     for name, node in ids.items()), "board/node identities")
    root = Path(item["source_dir"])
    _require(root.is_absolute() and root.name == label and root.drive.upper() != "C:", "source root")
    pio = item["platformio"]
    build = Path(pio["build_dir"])
    work = build.parent
    _require(build.name == "build" and work.parent == base / "tmp" and work.name.startswith(f"v3-{label}-")
             and Path(pio["core_dir"]) == base / "platformio", "PlatformIO toolchain or work directory")
    masks = _peer_masks(family, ids)
    host_source = _sources(root, item, family, masks, core)
    host = item["host"]
    _log(host, work / "host.log")
    _require(re.fullmatch(r"15\.2(?:\.\d+)?", host["gcc"]) and host["flags"] == ["-std=c99", "-Wall", "-Wextra", "-Werror"],
             "GCC version or flags")
    _host(host, host_source, boards, masks)
    log = _log(pio, work / "platformio.log")
    _require(all(re.search(rb"\b" + name.encode() + rb"\b", log) for name in ids)
             and b"[FAILED]" not in log, "PlatformIO target log")
    images = pio["images"]
    _require(len(images) == len(ids) and {row["board_id"] for row in images} == set(ids), "image coverage")
    for image in images:
        name = image["board_id"]
        for kind in ("elf", "bin"):
            _image(image, build / name, kind, item["build_ids"][name])
    return {"boards": list(ids), "counts": item["host"]["counts"], "warnings": 0, "image_pairs": len(images)}


def verify_builds(report: dict, families: dict) -> dict:
    """Validate a retained firmware_qualification result against the supplied solved families."""
    verified = {}
    label = "report"
    try:
        _passed(report)
        _require(report["schema"] == "wish2care.v3-firmware-builds/v1"
                 and set(report["topologies"]) == set(families) == set(_TARGETS), "expected exactly T1 through T4")
        core = {key: sha256(_read(_CORE / key).replace(b"\r\n", b"\n")).hexdigest() for key in ("care_v3.c", "care_v3.h")}
        _require(report["core_sha256_lf"] == core, "shared core SHA-256 mismatch")
        base = _base()
        for label in _TARGETS:
            verified[label] = _topology(label, report["topologies"][label], families[label], core, base)
    except (OSError, KeyError, TypeError, ValueError, AttributeError, ConfigError) as exc:
        return {"ok": False, "error": f"{label}: {exc}", "topologies": verified}
    return {"ok": True, "topologies": verified}
