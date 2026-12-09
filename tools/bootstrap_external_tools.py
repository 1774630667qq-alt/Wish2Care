"""Idempotently prepare external-tool directories; binaries stay outside Git."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import zipfile
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wish2care.toolchain import ensure_layout, toolchain_root


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _validate_manifest(manifest: dict) -> list[str]:
    errors = []
    for name, item in manifest.get("tools", {}).items():
        if not item.get("url") or not item.get("version"):
            errors.append(f"{name}: official url and version are required")
        sha = item.get("sha256")
        if sha is not None and (not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdefABCDEF" for c in sha)):
            errors.append(f"{name}: sha256 must be a 64-character hex digest")
    return errors

def _download_and_extract(name: str, item: dict, layout: dict[str, str]) -> dict:
    downloads = Path(layout["downloads"]); downloads.mkdir(parents=True, exist_ok=True)
    archive = downloads / item.get("archive", f"{name}.download")
    if not archive.is_file():
        urllib.request.urlretrieve(item["url"], archive)
    digest = _sha256(archive)
    if item.get("sha256") and digest.lower() != item["sha256"].lower():
        raise RuntimeError(f"{name}: SHA-256 mismatch expected {item['sha256']} got {digest}")
    target = Path(layout[name]); target.mkdir(parents=True, exist_ok=True)
    if archive.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive) as handle: handle.extractall(target)
    elif archive.suffix.lower() == ".7z":
        import py7zr
        with py7zr.SevenZipFile(archive) as handle: handle.extractall(target)
    return {"archive": str(archive), "sha256": digest, "target": str(target)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ci", action="store_true")
    parser.add_argument("--manifest", type=Path, default=ROOT / "tools" / "toolchain_manifest.json")
    parser.add_argument("--install-python", action="store_true", help="install declared Python packages into the approved venv")
    parser.add_argument("--install-tools", action="store_true", help="download and extract declared ngspice/FreeRouting archives")
    args = parser.parse_args(argv)
    layout = ensure_layout(ci=args.ci)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8")) if args.manifest.is_file() else {"schema": "wish2care.toolchain-manifest/v1", "tools": {}}
    errors = _validate_manifest(manifest)
    install = None
    tools = {}
    if args.install_tools and not args.ci:
        for name in ("ngspice", "freerouting"):
            try: tools[name] = {"ok": True, **_download_and_extract(name, manifest["tools"][name], layout)}
            except Exception as exc: tools[name] = {"ok": False, "error": str(exc)}; errors.append(f"{name}: {exc}")
    if args.install_python:
        venv_python = Path(layout["venv"]) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not venv_python.is_file():
            subprocess.run([sys.executable, "-m", "venv", layout["venv"]], check=True)
        packages = ["pytest", "PyYAML", "z3-solver", "shapely", "networkx", "scipy", "platformio"]
        env = os.environ.copy()
        env["PIP_CACHE_DIR"] = layout["pip-cache"]
        env["PLATFORMIO_CORE_DIR"] = layout["platformio"]
        proc = subprocess.run([str(venv_python), "-m", "pip", "install", "--cache-dir", layout["pip-cache"], *packages], capture_output=True, text=True, env=env)
        install = {"returncode": proc.returncode, "stdout": proc.stdout[-2000:], "stderr": proc.stderr[-2000:], "python": str(venv_python), "packages": packages}
        if proc.returncode:
            errors.append("python dependency installation failed")
    result = {"root": str(toolchain_root(args.ci)), "layout": layout, "manifest": manifest, "manifest_errors": errors, "install": install, "tools": tools, "ci": args.ci}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
