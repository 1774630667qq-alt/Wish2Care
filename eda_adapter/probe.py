from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .bridge import BridgeError, BridgeClient, EdaSession
from .cli import EasyEdaCli
from wish2care.catalog import CATALOG


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_result(output: Path, result: dict[str, Any]) -> None:
    """Write a result with a digest of the JSON payload before the digest field."""
    payload = dict(result)
    payload.pop("outputSha256", None)
    payload.pop("outputSha256Scope", None)
    canonical = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    result["outputSha256"] = hashlib.sha256(canonical).hexdigest()
    result["outputSha256Scope"] = "json_without_outputSha256_and_outputSha256Scope"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _exact_library_probe(session: EdaSession) -> dict[str, Any]:
    ids = [item["lcsc_id"] for item in CATALOG.values() if item.get("lcsc_id")]
    code = f"const ids={json.dumps(ids)}; const out={{}}; for(const id of ids){{try{{out[id]=await eda.lib_Device.getByLcscIds(id)}}catch(e){{out[id]={{error:String(e)}}}}}} return out;"
    return session.execute(code)


def run(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {"schema": "wish2care.eda-adapter-probe/v1", "temporaryProject": args.temporary_project, "writeRequested": bool(args.write_temp), "checks": []}
    if args.write_temp and (not args.temporary_project or "carenode-mini" in args.temporary_project.lower()):
        raise SystemExit("--write-temp requires a non-formal temporary project name")
    try:
        session = EdaSession(BridgeClient(args.bridge_url), window_id=args.window_id)
        result["connection"] = session.connect()
        result["checks"].append({"name": "bridge", "status": "pass"})
        result["project"] = session.project_info()
        if result["project"].get("result") is None:
            result["checks"].append({"name": "current_project", "status": "warn", "code": "no_current_project", "reason": "The selected EDA window has no open project"})
        else:
            result["checks"].append({"name": "current_project", "status": "pass"})
        result["library"] = _exact_library_probe(session)
        result["checks"].append({"name": "exact_lcsc_lookup", "status": "pass"})
        if args.write_temp:
            # The write path is deliberately explicit and currently only runs
            # the state/identity guard. Concrete geometry is supplied by the
            # next probe script after Gemini validates the catalog.
            result["checks"].append({"name": "temporary_write_gate", "status": "blocked", "reason": "non-empty geometry probe requires an approved temporary project copy"})
    except BridgeError as exc:
        result["checks"].append({"name": "bridge", "status": "blocked", "error": str(exc)})
    _write_result(output, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a guarded Wish2Care EasyEDA probe")
    parser.add_argument("--bridge-url", default="http://127.0.0.1:49620")
    parser.add_argument("--window-id", default=None)
    parser.add_argument("--temporary-project", default=None)
    parser.add_argument("--write-temp", action="store_true")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = run(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if all(check.get("status") != "blocked" for check in result.get("checks", [])) else 2


if __name__ == "__main__":
    raise SystemExit(main())
