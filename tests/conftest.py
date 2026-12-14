"""Hash-pinned offline observations; neither test fixture is a release archive."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile

import pytest

_TEST = Path(__file__).resolve().parent
_ROOT = _TEST.parent
_INDEX = {
    "r2": "949aefc1d78538ca5d10c1b4fc31e8ab0d3037c89e99ec196e14c03d21248073",
    "r5": "0ff273e1cf355e5a9bc069ffc5179142122590f672e076fab0bced461b1e58de",
}


def _verified(version):
    directory = _TEST / "fixtures" / version
    assert directory.resolve() == directory
    assert not directory.is_relative_to(_ROOT / "artifacts")
    assert not directory.is_relative_to(_ROOT / "designs")
    files = {}
    for path in directory.rglob("*"):
        assert path.resolve() == path and not path.is_symlink()
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = sha256(path.read_bytes()).hexdigest()
    assert files.pop("index.json") == _INDEX[version]
    assert json.loads((directory / "index.json").read_bytes()) == files
    return directory


@pytest.fixture(scope="session")
def r2_capture():
    """Known bad 3.54/4 mil CAD + negative native replies. Never read by the production CLI."""
    directory = _verified("r2")
    return directory / "staging", directory / "native"


@pytest.fixture(scope="session")
def r5_receipts():
    """Native observations, including non-conformities. CAD comes from current STAGING."""
    return _verified("r5")


class _SessionReuse:
    """Only default positive cases opt in. Store immutable snapshots, never test paths."""

    def __init__(self):
        self._cache = {}
        self.stats = {}

    @staticmethod
    def _digest(paths, seed=""):
        digest = sha256(seed.encode())
        for path in paths:
            files = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
            for file in files:
                digest.update(str(file).encode() + b"\0")
                digest.update(sha256(file.read_bytes()).digest())
        return digest.hexdigest()

    def _spice_key(self):
        from wish2care.toolchain import toolchain_root

        root = toolchain_root(ci=os.environ.get("CI") == "true")
        if os.name == "nt":
            folder = root / "ngspice"
            exe = folder / "ngspice_con.exe"
            if not exe.is_file():
                exe = next(folder.rglob("ngspice_con.exe"), exe)
        else:
            exe = Path(shutil.which("ngspice") or "ngspice")
        return self._digest([exe, _ROOT / "wish2care/spice_verifier.py",
                             _ROOT / "wish2care/runners/ngspice_runner.py"], str(root))

    def _theater_key(self):
        from wish2care.sim import mixed_signal_theater as theater

        compiler = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
        paths = [_ROOT / "wish2care/firmware_templates", _TEST / "c99_host_test_main.c",
                 _ROOT / "tools/compile_c99_host.py", Path(theater.__file__)]
        if compiler:
            paths.append(Path(compiler))
        return self._digest(paths, self._spice_key())

    def _snapshot(self, name, digest, solve):
        stats = self.stats.setdefault(name, {"hits": 0, "misses": 0})
        key = name, digest
        if key in self._cache:
            stats["hits"] += 1
            return self._cache[key]
        stats["misses"] += 1
        report, files = solve()
        snapshot = json.dumps(report, allow_nan=False), files
        if report.get("ok") is True or name == "build_workbench":
            self._cache[key] = snapshot
        return snapshot

    @staticmethod
    def _runs(report):
        yield report["ups"]["run"]
        yield report["ups"]["zero_power_run"]
        yield report["ct"]["run"]
        for state in report["eolr"]["runs"]:
            yield state["run"]

    def verify_circuits(self, *, output_dir=None):
        from wish2care.spice_verifier import verify_circuits

        def solve():
            result = verify_circuits()
            return result, tuple(Path(run["netlist"]).read_bytes() for run in self._runs(result))

        data, netlists = self._snapshot("verify_circuits", self._spice_key(), solve)
        result = json.loads(data)
        if output_dir is not None:
            Path(output_dir).mkdir(parents=True, exist_ok=True)
            for run, content in zip(self._runs(result), netlists, strict=True):
                with tempfile.NamedTemporaryFile(dir=output_dir, suffix=".cir", delete=False) as target:
                    target.write(content)
                    run["netlist"] = target.name
        return result

    def run_theater(self, output):
        from wish2care import spice_verifier
        from wish2care.sim import mixed_signal_theater as theater

        # Leave fault injection on the original production path, even with a warm cache.
        if theater.verify_circuits is not spice_verifier.verify_circuits:
            return theater.run_theater(output)

        def solve():
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(theater, "verify_circuits", self.verify_circuits)
                report = theater.run_theater(output)
            return report, output.read_bytes()

        data, trace = self._snapshot("run_theater", self._theater_key(), solve)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(trace)
        return json.loads(data)

    def build_workbench(self, output):
        from wish2care import workbench

        paths = [workbench.STAGING, _ROOT / "firmware/care_mesh_pro",
                 _ROOT / "artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics",
                 Path(workbench.__file__), _ROOT / "wish2care/workbench_view.py"]
        key = self._digest(paths, self._theater_key())
        trace_path = output.parent / "theater-trace.json"

        def solve():
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(workbench, "run_theater", self.run_theater)
                report = workbench.build_workbench(output)
            return report, (output.read_bytes(), trace_path.read_bytes())

        data, (html, trace) = self._snapshot("build_workbench", key, solve)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(html)
        trace_path.write_bytes(trace)
        return dict(json.loads(data), output=str(output))

    def pareto_report(self):
        from wish2care import pareto

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(pareto, "verify_circuits", self.verify_circuits)
            return pareto.build_pareto_report()


@pytest.fixture(scope="session", name="pytest_reuse")
def _reuse():
    return _SessionReuse()
