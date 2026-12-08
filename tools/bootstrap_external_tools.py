"""Idempotently prepare external-tool directories; binaries stay outside Git."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wish2care.toolchain import ensure_layout, toolchain_root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ci", action="store_true")
    parser.add_argument("--manifest", type=Path, default=ROOT / "tools" / "toolchain_manifest.json")
    args = parser.parse_args(argv)
    layout = ensure_layout(ci=args.ci)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8")) if args.manifest.is_file() else {"schema": "wish2care.toolchain-manifest/v1", "tools": {}}
    result = {"root": str(toolchain_root(args.ci)), "layout": layout, "manifest": manifest, "ci": args.ci}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
