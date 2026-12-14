"""Source-level 034 release gate. Read-only with respect to EDA and project source.

Run from the Git checkout with a pinned session-list probe and a disposable
directory for results. Absent, unresolved or stale evidence is never a PASS.
No project opening, project promotion, firmware upload or routing.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.eda_boundary.release_assets import (assets_report, panel_report, schematic_report,
                                               sha, strict_bundle)
from tools.eda_boundary.verify_isolated_staging import check_drc
from wish2care.families.care_mesh_pro import build_care_mesh_pro

STAGING = ROOT / "designs/staging/care_mesh_pro_v2"
ARTIFACTS = ROOT / "artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics"
FW = ROOT / "firmware/care_mesh_pro"
ROLES = ("carecore_hub", "caresentinel_wet", "carepager_mate")
NAMES = ("CareCore-Hub", "CareSentinel-Wet", "CarePager-Mate")
PROTECTED = ("designs/care_node_mini", "designs/care_mesh_pro")


def git(*args):
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True, timeout=120)


def lf_sha(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def index_files(root):
    """Bind tests to sources, build configuration and actual CAD bytes, not just HEAD."""
    result = {"pyproject.toml": lf_sha(root / "pyproject.toml")}
    for folder in ("wish2care", "eda_adapter", "tests", "tools", "firmware/care_mesh_pro"):
        for p in (root/folder).rglob("*"):
            if p.is_file() and p.suffix in {".py", ".c", ".cpp", ".h", ".ini"}:
                result[p.relative_to(root).as_posix()] = lf_sha(p)
    for p in (root/STAGING.relative_to(ROOT)).rglob("*"):
        if p.is_file() and p.suffix in {".ecfg", ".epcb2", ".esch2", ".epan2", ".eprj3"}:
            result[p.relative_to(root).as_posix()] = sha(p)
    # Include immutable test inputs in the mirror fingerprint. These are never
    # candidates for native release receipts, even when a basename is the same.
    for p in (root / "tests/fixtures").rglob("*"):
        if p.is_symlink() or p.resolve() != p.absolute():
            raise ValueError("test fixture path escapes its version")
        if p.is_file():
            result[p.relative_to(root).as_posix()] = sha(p)
    return dict(sorted(result.items()))


def fingerprint(entries):
    return hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def toolchain(home):
    probe = subprocess.run([sys.executable, "-B", "-m", "wish2care.cli", "doctor-toolchain", "--strict"],
                           cwd=ROOT, capture_output=True, timeout=100)
    doctor = json.loads(probe.stdout)
    dirs = []
    # Neither open protected projects nor use a redirected home as proof of the real profile.
    for base, children, _ in os.walk(ROOT):
        children[:] = [n for n in children if n not in {".git", "__pycache__"}
                       and (Path(base)/n).relative_to(ROOT).as_posix() not in PROTECTED]
        if ".pio" in children:
            dirs.append((Path(base)/".pio").relative_to(ROOT).as_posix())
            children.remove(".pio")
    user_cache = (home / ".platformio").exists() if home and home.is_dir() else None
    core = Path(os.environ.get("PLATFORMIO_CORE_DIR", ""))
    pinned = core.resolve() == Path(doctor["platformio"]["core_dir"]).resolve()
    return {"ok": probe.returncode == 0 and doctor["ok"] and not dirs and user_cache is False and pinned
            and doctor["non_c_drive_verified"] and not doctor["platformio"]["core_dir_on_c_drive"],
            "doctor_exit": probe.returncode, "doctor_strict": doctor["ok"], "checks": doctor["checks"],
            "versions": {k: v["version"] for k, v in doctor["commands"].items()},
            "actual_profile_cache_exists": user_cache, "repository_pio": dirs, "core_pinned": pinned}


def boundary():
    """Read the session registry only. Never open, focus or dispose a document."""
    from tools.eda_boundary.native_r6_review import CLI, postflight
    check = git("status", "--porcelain=v1", "-z", "--", *PROTECTED,
                "firmware/care_node_mini", "designs/staging/care_node_mini_e2e",
                "artifacts/eda_boundary_probe/023-f2-formal-promotion")
    post = postflight(ARTIFACTS)
    formal = (ROOT / PROTECTED[1]).exists()
    executable = Path(os.environ.get("WISH2CARE_LCEDA_CLI", r"E:\lceda-pro\lceda-pro.exe"))
    if sha(executable) != CLI:
        raise ValueError("unexpected editor build")
    result = subprocess.run([str(executable), "session", "list", "--json"], cwd=ROOT,
                            capture_output=True, timeout=60)
    registry = json.loads(result.stdout)
    rows = registry["value"]
    if not isinstance(rows, list) or any("origin" not in row or "status" not in row for row in rows):
        raise ValueError("incomplete registry")
    active = sum(row["origin"] == "cli" and row["status"] != "closed" for row in rows)
    return {"ok": check.returncode == 0 and not check.stdout and not formal and not active
            and result.returncode == 0 and registry["ok"] is True, "git_exit": check.returncode,
            "protected_git_changes": check.stdout.count(b"\0"), "formal_exists": formal,
            "last_registry_active": active, "last_registry_utc": datetime.now(timezone.utc).isoformat(),
            "registry_source": "session list --json", "exit": result.returncode,
            "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
            "postflight_utc": post["registry"]["end"], "fresh_registry": True}


def unified(family, *, stage=STAGING, archive=ARTIFACTS):
    from tools.eda_boundary.bom_evidence import audit_bom
    from wish2care.catalog import CATALOG
    from wish2care.ir import validate_ir
    from wish2care.subcircuits.family import compose
    counts = [len(b.components) for b in family.boards]
    basic = sum(CATALOG[p.catalog_id].get("jlcpcb_class", CATALOG[p.catalog_id].get("library_class"))
                == "Basic Part" for b in family.boards for p in b.components)
    xh = {i: [CATALOG[f"conn_xh_{i}p"]["body_width_mm"], CATALOG[f"conn_xh_{i}p"]["body_height_mm"]]
          for i in (2,3,4)}
    errors = validate_ir(family)
    rebuilt = [compose(b.name).finish([], []) for b in family.boards]
    identical = all(b.components == c.components and b.nets == c.nets for b,c in zip(family.boards, rebuilt))
    classified = audit_bom(family, stage, archive)
    return {"ok": counts == [65,29,44] and not errors and basic * 100 >= 77 * 138 and classified["ok"]
            and classified.get("edition") == "R6" and classified["catalog_only"]["basic"] == basic
            and all(min(v) >= 5.8 for v in xh.values()) and identical,
            "parts": counts, "catalog_basic": basic, "catalog_basic_ratio": basic/138,
            "bom_evidence": classified,
            "dimensions_mm": xh, "errors": errors, "shared_source": identical}


def routing():
    from eda_adapter.pcb_layout_engine import audit_layout
    from eda_adapter.freerouting_pipeline import replay_routing
    from tools.eda_boundary.pour_clearance import measure_pours
    boards = {}
    for i in range(1, 4):
        name = f"PCB{i}"
        f = STAGING / "pcb" / (name + ".epcb2")
        row = audit_layout(f, name)
        proof = ARTIFACTS / "routing" / name
        try:
            replay = replay_routing(proof, f)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            replay = {"ok": False, "error": str(exc)}
        boards[name] = {"source_sha256": sha(f), "route_proven": replay["ok"], "poured": measure_pours(f),
                        "route_replay": replay, **row}
    drc = check_drc(STAGING, ARTIFACTS, "PCB")
    return {"ok": drc["ok"] and all(b["route_proven"] and b["offline_screen_ok"] and b["poured"]["ok"]
                                    for b in boards.values()),
            "boards": boards, "native_drc": drc, "note": "Polygon/rectangular screens cannot substitute for DRC."}


def sbh(cache):
    from wish2care.audit.sbh_fixtures import run_fixture_matrix
    from wish2care.harness_verifier import verify_live_harness
    fixtures = run_fixture_matrix(cache)
    case = next(r for r in fixtures["positive_cases"] if r["expected"] == ["SBH-004"])
    checked, paths = {}, {}
    for i, name in enumerate(NAMES, 1):
        file = STAGING / "pcb" / f"PCB{i}.epcb2"
        paths[name] = file
        report = cache / f"audit-{i}.json"
        p = subprocess.run([sys.executable, "-B", "-m", "wish2care.cli", "audit-project", "--pcb", str(file),
                            "--firmware", str(FW), "-o", str(report)], capture_output=True, timeout=90, cwd=ROOT)
        result = json.loads(report.read_bytes())
        checked[name] = {"exit": p.returncode, "sha256": sha(file), "violations": result["violations"]}
    harness = verify_live_harness(paths)
    cases_ok = fixtures["summary"] == {"positive_pass": 10, "negative_pass": 10, "total": 20}
    singles = case["detected"] == ["SBH-004"]
    clean = all(not b["violations"] and b["exit"] == 0 for b in checked.values())
    return {"ok": cases_ok and singles and clean and harness["ok"], "summary": fixtures["summary"],
            "single_i2c_missing_pullup": singles, "allSbhsZero": clean, "boards": checked, "harness": harness}


def analog(cache):
    from wish2care.pareto import pareto_candidates
    from wish2care.spice_verifier import verify_circuits
    from wish2care.toolchain import toolchain_root
    results, cases = verify_circuits(output_dir=cache/"circuits"), pareto_candidates()
    exe = next((toolchain_root()/"ngspice").rglob("ngspice_con.exe"))
    p = subprocess.run([str(exe), "--version"], capture_output=True, timeout=10)
    v47 = p.returncode == 0 and bool(re.search(rb"(?i)ngspice[- ]47\b", p.stdout+p.stderr))
    prices = [item["cost_rmb"] for item in cases]
    days = [item["runtime_days"] for item in cases if item["feasible"]]
    zero = results["ups"]["zero_power_v3v3_max_v"]
    return {"ok": results["ok"] and zero == 0 and v47 and len(set(prices)) == len(cases) == 3
            and bool(days) and all(100 <= d <= 600 for d in days),
            "ngspice_47": v47, "circuits": {k: results[k]["ok"] for k in ("ups","ct","eolr")},
            "zero_volts": zero, "prices": prices, "feasible_days": days}


def firmware(trace, build):
    """Bind the simulated UPS, generated Hub, and six compiled images to the same source."""
    from wish2care.sim.mixed_signal_theater import decode_wire

    templates = ROOT / "wish2care/firmware_templates"
    h = (FW / "carecore_hub/src/main.cpp").read_text("utf-8")
    c = (templates / "sim_fleet_runner.c").read_text("utf-8")
    recorded = json.loads((ARTIFACTS / "platformio-rebuild.json").read_bytes())
    sources = {f.relative_to(ROOT).as_posix(): lf_sha(f) for f in FW.rglob("*")
               if f.is_file() and f.suffix in {".c", ".h", ".cpp", ".ini"}}
    common = [*templates.glob("care_*.c"), *templates.glob("care_*.h"),
              templates / "common/care_hal.h", templates / "common/hal_esp32.c"]
    shared = all(lf_sha(p) == lf_sha(FW / "common" / p.name) for p in common)
    bound = (recorded["sources_sha256_lf"] == sources and shared and recorded["ok"] is True
             and recorded["upload"] is False and recorded["returncode"] == recorded["warnings"] == 0)
    binaries = {}
    build = Path(build).resolve()
    if os.name == "nt" and build.drive.upper() != "D:":
        raise ValueError("PlatformIO outputs must remain on the toolchain drive")
    for row in recorded["outputs"]:
        if row["board"] not in ROLES or row["format"] not in {"elf", "bin"}:
            raise ValueError("unexpected output")
        file = build / row["board"] / ("firmware." + row["format"])
        magic = b"\x7fELF" if row["format"] == "elf" else b"\xe9"
        key = file.relative_to(build).as_posix()
        if key in binaries or file.resolve() != file:
            raise ValueError("duplicate or redirected firmware output")
        binaries[key] = (file.is_file() and file.stat().st_size == row["bytes"]
                         and sha(file) == row["sha256"] and file.read_bytes().startswith(magic))

    loops = all(f"care_eolr_engine_step(&g_eolr{i}," in h for i in (1, 2))
    window = ("care_ct_capture(PIN_CT_LO_ADC, PIN_CT_HI_ADC" in h and "i % 2" not in h
              and trace["acts"][2]["idle_window_us"] == 20000 and trace["acts"][2]["overload_window_us"] == 40000)
    real = all(f'#include "{v}.h"' in c for v in ("care_mesh_link", "care_eolr_safety",
                                                     "care_ct_appliance", "care_ups_blackout"))
    host = trace["c99_host"]
    host_ok = (host["ok"] is True and host["compile_returncode"] == host["run_returncode"] == host["failures"] == 0
               and host["assertions"] == trace["c99_host_assertions"] >= 57)
    sim = trace["fleet"]
    frames = [item["frame"] for item in trace["timeline"] if item["frame"] is not None]
    core_frame, wet_frame, pager_frame = sim["frames"]
    def valid_frame(frame):
        decoded = decode_wire(frame["wire_hex"])
        decoded.pop("magic")  # The decoder already verifies the protocol discriminator.
        return frame == dict(decoded, wire_hex=frame["wire_hex"])

    frame_ok = (len(frames) == 7 and frames == [wet_frame, pager_frame, core_frame, *sim["loop_frames"]]
                and all(valid_frame(f) for f in frames))
    fleet = (trace["ok"] is True and host_ok and frame_ok and sim["ok"] is True and sim["returncode"] == 0
             and sim["acts"] == trace["acts"] and [a["act"] for a in trace["acts"]] == [1, 2, 3, 4, 5]
             and all(a["ok"] is True for a in trace["acts"]))

    # Only the VBUS divider may control mains detection. The Hub has no illuminance input.
    def hub_policy(source):
        compact = re.sub(r"\s+", "", re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.S))
        calls = re.findall(r"care_ups_blackout(?:_with_ambient)?\([^;]*\);", compact)
        return (calls == ["care_ups_blackout_with_ambient(vbus_mv>=4350U,false,-1.0f);"]
                and "vbus_mv=5U*hal_adc1_read_mv(PIN_VBUS_SENSE_ADC)/2U;" in compact
                and "hal_pwm_set_duty_permille(1U,ups.peripherals_shed?ups.duty_permille:" in compact)

    hub = hub_policy(h) and hub_policy((ROOT / "wish2care/firmware_gen.py").read_text("utf-8"))
    branch = trace["acts"][1]
    known = (branch["known_dim_light"] is True and branch["known_bright_light"] is False
             and branch["model_lux"] < 8 and branch["model_light"] is True)
    unknown = (branch["ambient_known"] is False and branch["guide_duty_permille"] == 120
               and branch["peripherals_shed"] is True and branch["device_lux_verified"] is False
               and trace["limits"]["physical_capture"] is False and sim["fixtures"]["hardware_capture"] is False)
    lighting = hub and known and unknown and branch["ambient_policy_verified"] is True
    clean = not (FW / "src").exists()
    core = real and loops and clean and window and fleet and bound and len(binaries) == 6 and all(binaries.values())
    return {"ok": core and lighting, "firmware_build_and_sim": core, "sources_bound": bound,
            "templates_bound": shared, "build_warnings": recorded["warnings"], "binaries_bound": binaries,
            "host_assertions": host["assertions"], "fleet": fleet, "frame_count": len(frames), "frame_crc": frame_ok,
            "legacy_src_removed": clean, "loops": loops, "capture_window": window, "hub_control": hub,
            "known_thresholds": known, "unknown_light_failsafe": unknown, "ambient_policy_verified": lighting,
            "guide_duty_permille": branch["guide_duty_permille"], "device_lux_verified": branch["device_lux_verified"],
            "device_policy": trace["limits"]["device_light_policy"]}


def workbench(trace):
    """Replay source and trace projections, including both offline Chromium controls."""
    from tools.eda_boundary.bom_evidence import audit_bom
    from tools.eda_boundary.native_review import observed_summary
    from wish2care.pareto import pareto_candidates
    from wish2care.pcb_projection import project_pcb
    from wish2care.smt_optimizer import optimize_smt_boards
    from wish2care.workbench import _points, _panel, _outline, _bom_projection, _bind_edition
    from wish2care.workbench_view import HTML
    from wish2care.z3_architect import solve_family_architecture

    page = (ARTIFACTS / "workbench.html").read_bytes()
    source = page.decode("utf-8")
    raw, = re.findall(r'<script id="__DATA__" type="application/json">(.*?)</script>', source, re.S)
    data = json.loads(raw)
    payload_hash = hashlib.sha256(raw.encode()).hexdigest()
    signed = HTML.replace("@@HASH@@", payload_hash).replace("@@PAYLOAD@@", raw) == source
    family = build_care_mesh_pro()
    observed = observed_summary(STAGING, ARTIFACTS)
    bill = audit_bom(family, STAGING, ARTIFACTS)
    quote = optimize_smt_boards([{"components": [vars(c) for c in b.components]} for b in family.boards])
    _bind_edition(STAGING, observed, bill, quote)
    native_status = observed == data.get("native_review") and data["routing_approved"] is False
    material = _bom_projection(bill)
    bom_bound = (bool(material) and data.get("bom_evidence") == material and data["economics"] == quote
                 and data["pareto"] == pareto_candidates())
    points = _points(data["hardware"])
    exact, counts, sums = [], [], {}
    for i, (board, intent) in enumerate(zip(data["hardware"], family.boards), 1):
        pcb = STAGING / "pcb" / f"PCB{i}.epcb2"
        sums[pcb.name] = sha(pcb)
        expected = project_pcb(pcb)
        expected.update(name=intent.name, size=_outline(expected), target=[intent.width_mm, intent.height_mm],
                        target_rf=intent.keepouts[0].polygon, target_holes=[vars(h) for h in intent.holes])
        exact.append(board == json.loads(json.dumps(expected)))
        counts.append(len(board["lines"]))
    panel = STAGING / "panel/CareCore-Overlay.epan2"
    sums[panel.name] = sha(panel)
    exact.append(data["panel"] == _panel(panel))
    geometry = (data["source_sha256"] == sums and len(exact) == 4 and all(exact)
                and points == data["points"] and len(points) == 5)
    audit = (data["sbh"] == [{"name": b.name, "issues": []} for b in family.boards]
             and data["fixtures"] == {"positive_pass": 10, "negative_pass": 10, "total": 20}
             and data["architecture"] == solve_family_architecture())
    trace_path = ARTIFACTS / "theater-trace.json"
    trace_sha = sha(trace_path)
    waves = ("ct_transient", "ct_bode", "ups_transient")
    measured = (data["waveforms"] == trace["waveforms"] and data["control"] == trace["zero_power_max_v"]
                and all(len(data["waveforms"][k]) == 200 for k in waves))
    frames = (trace["ok"] is True and data["trace_sha256"] == trace_sha
              and json.loads(trace_path.read_bytes()) == trace
              and all(data[k] == trace[k] for k in ("timeline", "acts", "limits")))
    inline = not any(s in source for s in ("fetch(", "http://", "https://", "± ±", "<script src="))
    interactions = json.loads((ARTIFACTS / "workbench-interactions.json").read_bytes())
    required = {
        "payload sha256", "four tabs", "native evidence binding", "twelve native DRC results",
        "17 exact source SHA-256 values", "four SHA-bound inputs", "theater trace SHA-256",
        "R6 material reconciliation", "native and material fingerprints", "quote uses all extended SKUs",
        "three SBH reports", "panel object inventory", "panel openings", "print cut contours",
        "14 accessible measured font paths", "Noto glyph loops and local centering",
        "editor projection vertical order", "target inventory", "clear targets", "scope count",
        "cursor gain_db", "cursor phase_deg", "cursor eolr_staircase", "paired Bode axes",
        "linked Bode cursor", "measured Bode response", "start replay", "stop replay",
        "unknown ambient guide", "seven wire frames", "five blocked intents", "known vector",
        "tampered frame rejected", "no invalid numeric labels", "SBH and GPIO inventory",
        "no viewport overflow", "independent status badges", "tampered payload rejected",
    }
    required.update(f"{check} {wave}" for check in ("cursor", "dual cursor", "sample deltas", "fixed readout")
                    for wave in ("ups_transient", "ct_transient"))
    required.update(f"silk and copper {p['name']}" for p in points)
    required.update(f"act {i}" for i in range(1, 6))
    required.update(f"packet {i}" for i, s in enumerate(trace["timeline"]) if s["frame"] is not None)
    required.update(f"finite geometry {i}" for i in range(1, 5))
    for i, board in enumerate(data["hardware"]):
        required.update(f"{check} {i}" for check in ("native binding", "four circular cuts", "two GND envelopes",
                                                     "rule scope", "two RF layers", "paths render", "zoom and reset"))
        required.update(f"toggle {i} {layer}" for layer in ("top", "bottom", "via", "parts", "zones", "marks"))
        sizes = [len(board["components"]), sum(len(c["pads"]) for c in board["components"]),
                 len(board["lines"]), len(board["vias"]), len(board["legend"]), len(board["markers"])]
        required.update((f"board {i+1}", f"native counts {i} " + "/".join(map(str, sizes))))
    # Reproduce the smoke driver's negative input hash independently of its success flag.
    changed = page.replace(trace_sha.encode(), hashlib.sha256(b"changed trace").hexdigest().encode(), 1)
    altered_hash = hashlib.sha256(changed).hexdigest()
    page_hash = hashlib.sha256(page).hexdigest()
    browser = (changed != page and len(interactions) == 2 and {r["width"] for r in interactions} == {520, 1440}
               and all(r["source_sha256"] == page_hash and r["ok"] is True and r["tampered_sha256"] == altered_hash
                       and required <= set(r["checks"]) and len(set(r["checks"])) == len(r["checks"])
                       and "unbound preview" not in r["checks"] for r in interactions))
    return {"ok": (signed and geometry and measured and frames and browser and inline and native_status and bom_bound
                   and audit and data["schema"] == "wish2care.workbench/v4"),
            "bom_projection_bound": bom_bound, "native_status_bound": native_status, "payload_hash": signed,
            "page_sha256": page_hash, "trace_sha256": trace_sha, "route_counts": counts, "geometry_match": exact,
            "samples_match": measured, "trace_match": frames, "cross_probes": len(points), "self_contained": inline,
            "audit_match": audit, "browser_checks": [len(r["checks"]) for r in interactions],
            "browser_required": len(required), "browser_provenance": browser}


def hygiene():
    root = (ROOT/"README.md").read_text("utf-8")
    manual = (ROOT/"docs/care-mesh-pro-hardware-manual.md").read_text("utf-8")
    old = ARTIFACTS.parent/"032-goal-mode-production-closure/family-plan"
    big = [p.relative_to(ARTIFACTS).as_posix() for p in ARTIFACTS.rglob("*.json") if p.stat().st_size > 500_000]
    docs = (all(tag in root for tag in (*NAMES, "CareCore-Overlay", "CareMesh Pro", "CRC-16", "v0.3"))
            and all("RG-%02d" % n in root for n in range(1,15))
            and "030" not in manual and "CRC-16" in manual and "100k" in manual)
    return {"ok": docs and not big and not old.exists(), "docs": docs,
            "extensionless_plan": old.exists(), "oversized_json": big}


def test_and_scan(test_root, cache):
    from tools.eda_boundary.repository_check import test_and_scan as verify_checkout
    if test_root is not None and test_root.resolve() != ROOT:
        raise ValueError("R6 requires the actual Git worktree")
    return verify_checkout(ROOT, cache, index_files, fingerprint)


def verify(*, test_root=None, home=None, build=None):
    from wish2care.sim.mixed_signal_theater import run_theater
    from wish2care.toolchain import toolchain_root
    base = toolchain_root() / "tmp" / "R6" / "_tmp"
    base.mkdir(parents=True, exist_ok=True)
    if os.name == "nt" and base.resolve().drive.upper() != "D:":
        raise RuntimeError("set WISH2CARE_TOOLCHAIN_ROOT on D: before verification")
    build = build or Path(os.environ.get("PLATFORMIO_BUILD_DIR", base/"missing-pio"))
    checks = []
    family = build_care_mesh_pro()
    def measure(name, func):
        try:
            detail = func()
            state = detail["ok"] is True
        except Exception as exc:
            detail = {"ok": False, "blocked": type(exc).__name__, "reason": str(exc)[:300]}
            state = False
        checks.append({"gate": name, "ok": state, "detail": detail})
        print(("PASS" if state else "BLOCKED / FAIL"), name, flush=True)
    with tempfile.TemporaryDirectory(prefix="w2c-release-", dir=base) as tmp:
        cache = Path(tmp)
        measure("RG-01_NON_C_DRIVE", lambda: toolchain(home or Path.home()))
        measure("RG-02_BOUNDARY_SAFETY", boundary)
        measure("RG-03_UNIFIED_IR_AND_CATALOG", lambda: unified(family))
        measure("RG-04_NINE_REAL_SCH_PAGES", lambda: schematic_report(STAGING, ARTIFACTS, family))
        measure("RG-05_TRUE_6MIL_DRC_AND_POURS", routing)
        measure("RG-06_CONCENTRIC_ELDER_PANEL", lambda: panel_report(STAGING, ARTIFACTS))
        measure("RG-07_FRESH_MANUFACTURING_ASSETS", lambda: assets_report(STAGING, ARTIFACTS))
        measure("RG-08_STRICT_FORMAT_AND_EPRJ3", lambda: strict_bundle(STAGING, ARTIFACTS))
        measure("RG-09_SBH_ZERO_WITH_SINGLE_I2C", lambda: sbh(cache))
        measure("RG-10_CAUSAL_SPICE_AND_TRUE_PARETO", lambda: analog(cache))
        trace = run_theater(cache/"theater.json")
        measure("RG-11_REAL_FLEET_AND_DEDUP_FIRMWARE", lambda: firmware(trace, build))
        measure("RG-12_FLAGSHIP_WORKBENCH_V4", lambda: workbench(trace))
        measure("RG-13_DOCS_AND_ARTIFACT_HYGIENE", hygiene)
        measure("RG-14_PYTEST_528_REAL_GIT_AND_SECRETS", lambda: test_and_scan(test_root, cache))
    return {"schema":"wish2care.release-closure/v2", "checked_utc": datetime.now(timezone.utc).isoformat(),
            "passed":sum(c["ok"] for c in checks), "total":len(checks), "checks":checks,
            "ok": len(checks) == 14 and all(c["ok"] for c in checks)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--test-root", type=Path, help="Git worktree (defaults to the current checkout).")
    ap.add_argument("--profile", type=Path, help="Actual home for the .platformio existence check when HOME is redirected.")
    ap.add_argument("--build-dir", type=Path, help="Existing, local, non-C PlatformIO outputs")
    ap.add_argument("--output-dir", type=Path, default=ARTIFACTS)
    args = ap.parse_args()
    report = verify(test_root=args.test_root, home=args.profile, build=args.build_dir)
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    def write(name, obj):
        (out/name).write_bytes((json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode("utf-8"))
    write("release-closure-14-gates.json", report)
    write("release-closure.json", report)
    # Both legacy and new paths are retained for audit clients. The manifest
    # excludes itself, but covers the actual final bytes at either location.
    files = {p.relative_to(ARTIFACTS).as_posix(): sha(p) for p in ARTIFACTS.rglob("*")
             if p.is_file() and p.name != "sha256-manifest.json"}
    for name in ("release-closure.json", "release-closure-14-gates.json"):
        files[name] = sha(out/name)
    write("sha256-manifest.json", {"schema":"wish2care.evidence-digests/v2",
          "note":"Integrity only; not approval to fabricate.", "files":dict(sorted(files.items()))})
    print(f"{report['passed']}/{report['total']} verified; release={report['ok']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
