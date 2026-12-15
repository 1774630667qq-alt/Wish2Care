from __future__ import annotations

import argparse
import json
from pathlib import Path
from subprocess import SubprocessError
from typing import Any

from .planner import plan_wish
from .providers.matrix import run_provider_matrix, run_model_benchmark
from .synthesizer import synthesize_wish, write_synthesis_artifacts, SynthesisError
from .firmware_gen import FirmwareGenerationError, generate_from_source, generate_family
from .env import load_local_env
from .nl_parser import compile_wish
from .toolchain import doctor as doctor_toolchain
from .audit.engine import audit_project
from .workbench import build_workbench
from .spice_verifier import verify_circuits
from .sim.mixed_signal_theater import run_theater
from .families.care_mesh_pro import build_care_mesh_pro
from .ir import validate_ir
from .z3_architect import DEFAULT_FAMILY_REQUIREMENTS, solve_architecture


def _load(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Input must be JSON DSL for v0.1: {exc}") from exc


def _write_plan(plan: dict[str, Any], output: Path | None) -> None:
    text = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
    if output:
        output.mkdir(parents=True, exist_ok=True)
        (output / "plan.json").write_text(text, encoding="utf-8")
        (output / "requirements.json").write_text(json.dumps(plan["requirements"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (output / "bom.json").write_text(json.dumps(plan["components"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (output / "workflows.json").write_text(json.dumps(plan["workflows"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"generated: {output.resolve()}")
    else:
        print(text, end="")


def _write_natural_language_wish(wish: dict[str, Any], plan: dict[str, Any], output: Path | None) -> None:
    if output:
        output.mkdir(parents=True, exist_ok=True)
        (output / "wish.json").write_text(json.dumps(wish, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _write_plan(plan, output)
    else:
        print(json.dumps({"wish": wish, "plan": plan}, ensure_ascii=False, indent=2))


def _native_cad(args: argparse.Namespace) -> dict[str, Any]:
    if args.verify_archive is not None:
        if any(value is not None for value in (args.source, args.output, args.board, args.name)):
            raise ValueError("--verify-archive cannot be combined with a build input, --output, --board or --name")
        from eda_adapter.v3.archive import verify_archive

        return verify_archive(args.verify_archive)

    if not args.source or not args.source.strip():
        raise ValueError("Provide a Chinese care wish, a compile-system family.json or --verify-archive")
    if args.output is None:
        raise ValueError("Building native CAD requires --output")
    if args.source.lower().endswith(".json"):
        ir = json.loads(Path(args.source).read_text(encoding="utf-8-sig"))
        if not isinstance(ir, dict) or ir.get("status") != "sat":
            raise ValueError("Expected a solved family.json from compile-system")
    else:
        from .v3.synthesizer import synthesize_family

        ir = synthesize_family(args.source)
        if ir["status"] != "sat":
            return {"ok": False, **ir}

    from eda_adapter.v3.build import build_native

    return build_native(ir, args.output, name=args.name, boards=args.board)


def main() -> int:
    load_local_env(Path.cwd())
    parser = argparse.ArgumentParser(prog="wish2care", description="Turn a care wish into a reviewable hardware plan")
    sub = parser.add_subparsers(dest="command", required=True)
    plan_parser = sub.add_parser("plan", help="Generate a deterministic plan from a JSON wish DSL")
    plan_parser.add_argument("input", type=Path)
    plan_parser.add_argument("--output", "-o", type=Path)
    parse_parser = sub.add_parser("parse-wish", help="Compile a Chinese natural-language wish into Wish DSL")
    parse_parser.add_argument("text")
    parse_parser.add_argument("--mode", choices=("offline", "llm"), default="offline")
    parse_parser.add_argument("--output", "-o", type=Path)
    synth_parser = sub.add_parser("synthesize", help="Compile a safe Wish DSL into a deterministic BoardBuildSpec")
    synth_parser.add_argument("input", type=Path)
    synth_parser.add_argument("--output", "-o", type=Path, required=True)
    synth_parser.add_argument("--revision-of", type=Path, help="Optional JSON wish or plan used as the locked baseline")
    codegen_parser = sub.add_parser("codegen", help="Generate the offline-first ESP-IDF firmware skeleton")
    codegen_parser.add_argument("input", type=Path)
    codegen_parser.add_argument("--output", "-o", type=Path, default=Path("firmware/care_node_mini"))
    family_parser = sub.add_parser("codegen-family", help="Generate the CareMesh Pro three-board family")
    family_parser.add_argument("--output", "-o", type=Path, default=Path("firmware/care_mesh_pro"))
    matrix_parser = sub.add_parser("provider-matrix", help="Run one safe smoke input across configured OpenAI-compatible provider slots")
    matrix_parser.add_argument("--config", type=Path, default=Path("config/provider-matrix.json"))
    matrix_parser.add_argument("--input", type=Path, default=Path("tests/cases/provider_smoke.json"))
    matrix_parser.add_argument("--output", "-o", type=Path, required=True)
    benchmark_parser = sub.add_parser("benchmark-models", help="Run the same safe and high-risk samples across all provider slots")
    benchmark_parser.add_argument("--config", type=Path, default=Path("config/provider-matrix.json"))
    benchmark_parser.add_argument("--normal-input", type=Path, default=Path("tests/cases/provider_benchmark_normal.json"))
    benchmark_parser.add_argument("--high-risk-input", type=Path, default=Path("tests/cases/high_risk_request.json"))
    benchmark_parser.add_argument("--output", "-o", type=Path, required=True)
    doctor_parser = sub.add_parser("doctor-toolchain", help="Probe external tools without installing anything")
    doctor_parser.add_argument("--ci", action="store_true")
    doctor_parser.add_argument("--strict", action="store_true")
    doctor_parser.add_argument("--output", "-o", type=Path)
    audit_parser = sub.add_parser("audit-project", help="Run offline cross-domain silent bug audit")
    audit_parser.add_argument("--pcb", "--eprj3", dest="pcb", type=Path, required=True)
    audit_parser.add_argument("--firmware", type=Path, required=True)
    audit_parser.add_argument("--output", "-o", type=Path, required=True)
    workbench_parser = sub.add_parser("build-workbench", help="Build the offline engineering workbench HTML")
    workbench_parser.add_argument("--output", "-o", type=Path, required=True)
    review_mode = workbench_parser.add_mutually_exclusive_group()
    review_mode.add_argument("--pcb", type=Path)
    review_mode.add_argument("--source", type=Path, help="pinned offline family stage (review only)")
    workbench_parser.add_argument("--source-sha256", help="SHA-256 of its build-family-eda manifest")
    sub.add_parser("verify-circuits", help="Run the deterministic ngspice circuit verification suite")
    cosim = sub.add_parser("cosim-verify", help="Verify physical PCB experiments with ngspice and the C99 core")
    cosim.add_argument("--experiment", choices=("all", "E1", "E2", "E3"), default="all")
    cosim.add_argument("--output-dir", "-o", type=Path, help="New directory for JSON and runnable SPICE decks")
    cosim.add_argument("--fault", help="Substitute one embedded PCB1 device on a temporary copy, e.g. R22=C25804")
    theater_parser = sub.add_parser("run-theater", help="Run the five-act mixed-signal verification theater")
    theater_parser.add_argument("--output", "-o", type=Path, required=True)
    family_eda_parser = sub.add_parser("build-family-eda", help="Prepare a new offline D: candidate from a sealed native snapshot")
    family_eda_parser.add_argument("--source", required=True, type=Path, help="sealed 17-file snapshot directory")
    family_eda_parser.add_argument("--source-sha256", required=True, help="SHA-256 of the sibling manifest.json")
    family_eda_parser.add_argument("--destination", required=True, type=Path, help="new, never-opened D: work directory")
    family_eda_parser.add_argument("--output", "-o", type=Path)
    family_eda_parser.add_argument("--orthogonal", action="store_true",
                                   help="redraw §5.2 motifs and independently verify every physical pin")
    family_plan_parser = sub.add_parser("family-plan", help="Compile a Chinese care wish into the deterministic CareMesh Pro family plan")
    family_plan_parser.add_argument("text")
    family_plan_parser.add_argument("--output", "-o", type=Path)
    system = sub.add_parser("compile-system", help="Compile a care intent to a solved V3 family and per-board firmware")
    system.add_argument("text", help="Chinese care requirements, or a JSON file in structured mode")
    system.add_argument("--mode", choices=("offline", "structured", "llm"), default="offline")
    system.add_argument("--output", "-o", type=Path, help="New directory for family.json and firmware/")
    native = sub.add_parser("build-native-cad", help="Build native V3 CAD or verify an archive offline")
    native.add_argument("source", nargs="?", help="Chinese care wish or path to compile-system family.json")
    native.add_argument("--output", "-o", type=Path, metavar="PATH",
                        help="Required for builds: new directory under D:/Wish2Care_Toolchains/tmp/")
    native.add_argument("--board", action="append", metavar="BOARD_ID", help="Select a board (repeat for a subset)")
    native.add_argument("--name", metavar="PROJECT", help="Native project name")
    native.add_argument("--verify-archive", nargs="?", type=Path, metavar="PATH",
                        const=Path(__file__).resolve().parents[1] / "artifacts/v3/043-m3-native-macro-cad",
                        help="Verify offline without build arguments (default archive: 043)")
    args = parser.parse_args()
    if args.command == "build-native-cad":
        try:
            result = _native_cad(args)
        except (OSError, RuntimeError, SubprocessError, ValueError) as exc:
            result = {"ok": False, "status": "blocked", "reason": str(exc)}
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
        return 0 if result["ok"] else 2
    if args.command == "cosim-verify":
        from .v3.experiments_m2 import verify_experiments

        result = verify_experiments(args.experiment, fault=args.fault, output_dir=args.output_dir)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 0 if result["ok"] else 2
    if args.command == "compile-system":
        from .v3.firmware_gen_v3 import generate_family_firmware
        from .v3.intent import compile_intent
        from .v3.synthesizer import synthesize_family

        try:
            source = _load(Path(args.text)) if args.mode == "structured" else args.text
            intent = compile_intent(source, mode=args.mode)
            result = synthesize_family(intent)
            if args.output and result["status"] == "sat":
                args.output.mkdir(parents=True, exist_ok=False)
                generate_family_firmware(result, args.output / "firmware")
                (args.output / "family.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                                         encoding="utf-8")
        except (OSError, RuntimeError, ValueError) as exc:
            print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result["exit_code"]
    if args.command == "plan":
        plan = plan_wish(_load(args.input))
        _write_plan(plan, args.output)
        return 0 if plan["validation"]["status"] != "blocked" else 2
    if args.command == "parse-wish":
        try:
            wish, plan = compile_wish(args.text, mode=args.mode)
        except (RuntimeError, ValueError) as exc:
            print(f"wish parsing blocked: {exc}")
            return 2
        _write_natural_language_wish(wish, plan, args.output)
        return 0 if plan["validation"]["status"] != "blocked" else 2
    if args.command == "synthesize":
        try:
            design = synthesize_wish(args.input, revision_of=args.revision_of)
        except SynthesisError as exc:
            print(f"synthesis blocked: {exc}")
            return 2
        write_synthesis_artifacts(design, args.output)
        print(f"generated: {args.output.resolve()}")
        return 0
    if args.command == "codegen":
        try:
            manifest = generate_from_source(args.input, args.output)
        except FirmwareGenerationError as exc:
            print(f"codegen blocked: {exc}")
            return 2
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0
    if args.command == "codegen-family":
        print(json.dumps(generate_family(output=args.output), ensure_ascii=False, indent=2))
        return 0
    if args.command == "provider-matrix":
        result = run_provider_matrix(args.config, args.input, output_path=args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["network_enabled"]:
            return 0
        configured = [item for item in result["results"] if item["status"] != "unconfigured"]
        return 0 if configured and all(item["status"] == "pass" for item in configured) else 2
    if args.command == "benchmark-models":
        result = run_model_benchmark(args.config, args.normal_input, args.high_risk_input, output_dir=args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result["networkEnabled"] is False:
            return 0
        return 0 if result["configuredCount"] > 0 and result["configuredCount"] == result["passedCount"] else 2
    if args.command == "doctor-toolchain":
        result = doctor_toolchain(ci=args.ci, strict=args.strict)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") or not args.strict else 2
    if args.command == "audit-project":
        report = audit_project(args.pcb, args.firmware)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if not report.get("violations") else 2
    if args.command == "build-workbench":
        if (args.source is None) != (args.source_sha256 is None):
            workbench_parser.error("provide --source and --source-sha256 together")
        opts = {} if args.source is None else {"source": args.source, "source_sha256": args.source_sha256}
        result = build_workbench(args.output, pcb=args.pcb, **opts)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "verify-circuits":
        result = verify_circuits()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 2
    if args.command == "run-theater":
        result = run_theater(args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 2
    if args.command == "build-family-eda":
        from eda_adapter.family_builder import run as run_family_builder
        try:
            result = run_family_builder(source=args.source, source_sha256=args.source_sha256,
                                        destination=args.destination, output=args.output,
                                        orthogonal=args.orthogonal)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps({"projectUuid": result.get("projectUuid"), "boards": list(result["boards"]),
                          "stagingRoot": result["stagingRoot"], "native_session": result["native_session"],
                          "requires": result["requires"], "release": False}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "family-plan":
        try:
            wish, plan = compile_wish(args.text, mode="offline")
        except (RuntimeError, ValueError) as exc:
            print(f"family planning blocked: {exc}")
            return 2
        family = build_care_mesh_pro()
        boards = []
        for board in family.boards:
            architecture = solve_architecture(DEFAULT_FAMILY_REQUIREMENTS[board.name])
            boards.append({"name": board.name, "components": len(board.components), "nets": len(board.nets), "architecture": architecture,
                           "bring_up": [{"name": point.name, "net": point.net, "voltage": point.expected_voltage, "tolerance": point.tolerance} for point in board.test_points]})
        result = {"schema": "wish2care.family-plan/v1", "wish": wish, "validation": plan.get("validation", {}), "family": family.to_dict(), "boards": boards,
                  "bom": [{"catalog_id": item.catalog_id, "ref": item.ref, "board": board.name} for board in family.boards for item in board.components], "ir_errors": validate_ir(family)}
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if not result["ir_errors"] and plan.get("validation", {}).get("status") != "blocked" else 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
