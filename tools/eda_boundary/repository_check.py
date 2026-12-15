"""RG-14: test the live checkout and scan all deliverable bytes without logging them."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


_KEY = re.compile(
    rb"sk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{30,}"
    rb"|akia[a-z0-9]{16}|aiza[a-z0-9_-]{35}|-----begin (?:[a-z0-9]+ )?private key-----"
    rb"|bearer\s+[a-z0-9._~+/-]{16,}"
    rb"|(?:api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)[\"']?\s*[:=]\s*"
    rb"[\"']?[a-z0-9_./+=-]{16,}"
)
_LABELS = ("家庭地址", "家庭住址", "原始传感器数据")
_PRIVATE = re.compile(
    rb"(?:home[_-]?address|residential[_-]?address|raw[_-]?sensor(?:[_-]?data)?|sensor[_-]?raw|"
    + "|".join(_LABELS).encode()
    + rb")[\"']?\s*(?:[:=]|\xef\xbc\x9a)\s*[\"']?[^\s,\"'<>}\]]"
)


def _inspect(data, name, counts, depth=0):
    """Return only category flags. Read ZIP members in memory and fail closed on missing coverage."""
    views = [data.lower()]
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        views.append(data.decode("utf-16").encode().lower())
    elif b"\x00" in data:
        # Also catch unmarked LE/BE tabular exports, including ASCII key material in binary files.
        views.append(data.replace(b"\x00", b"").lower())
    # An unmarked Chinese field and separator can contain no NUL bytes at all.
    for encoding in ("utf-16-le", "utf-16-be"):
        if any(label.encode(encoding) in data for label in _LABELS):
            views.append(data.decode(encoding, errors="replace").encode().lower())
    key, private = (any(pattern.search(v) for v in views) for pattern in (_KEY, _PRIVATE))
    if name.lower().endswith(".zip") or data.startswith(b"PK\x03\x04"):
        if depth >= 4:
            raise ValueError("archive nesting exceeds scan budget")
        with ZipFile(BytesIO(data)) as z:
            for entry in z.infolist():
                if entry.is_dir():
                    continue
                counts["zip_members"] += 1
                counts["expanded_bytes"] += entry.file_size
                if counts["expanded_bytes"] > 512 * 1024**2:
                    raise ValueError("archive expansion exceeds scan budget")
                found, personal = _inspect(z.read(entry), entry.filename, counts, depth + 1)
                key |= found
                private |= personal
    return key, private


def _git(root, *args):
    run = subprocess.run(["git", "--no-optional-locks", *args], cwd=root, capture_output=True,
                         timeout=120)
    if run.returncode:
        raise ValueError("git inspection failed")
    return run.stdout


def _state(root):
    if Path(_git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise ValueError("not the Git checkout root")
    if _git(root, "ls-files", "-z", "--unmerged"):
        raise ValueError("unresolved index entries")
    status = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    return _git(root, "rev-parse", "HEAD").strip(), status, _git(root, "ls-files", "-z", "--stage")


def _snapshot(root, *, scan):
    def names(*flags):
        return set(_git(root, "ls-files", "-z", *flags).decode().split("\0")) - {""}

    tracked, others = names("--cached"), names("--others", "--exclude-standard")
    removed = names("--deleted")
    if not tracked or not removed <= tracked:
        raise ValueError("Git file inventory unavailable")
    counts = Counter(tracked_files=len(tracked - removed), untracked_files=len(others),
                     deleted_files=len(removed), zip_members=0, files_matching_key_pattern=0,
                     files_matching_privacy_pattern=0)
    hashes = {}
    for name in (tracked - removed) | others:
        path = root / name
        if (path.name.lower() in {".env", ".env.local"} or not path.is_relative_to(root)
                or path.resolve() != path or not path.is_file()):
            raise ValueError("unsafe Git entry or local environment in delivery set")
        data = path.read_bytes()
        hashes[name] = sha256(data).hexdigest()
        if scan:
            key, private = _inspect(data, name, counts)
            counts["files_matching_key_pattern"] += key
            counts["files_matching_privacy_pattern"] += private
    counts["files_scanned"] = len(hashes) if scan else 0
    return hashes, dict(counts)


M3_REPLAY = "tests/test_v3_m3_cli.py::test_verify_archive_replays_native_delivery_offline"


def m3_files(root):
    return sorted(p.stem for p in (root / "tests").glob("test_v3_m3_*.py") if p.is_file())


def m3_coverage(cases, root):
    """Bind the offline replay and module inventory to distinct passing JUnit cases."""
    files = set()
    passed = set()
    for case in cases:
        classname = case.get("classname", "").removeprefix("tests.")
        module = classname.partition(".")[0]
        if not module.startswith("test_v3_m3_"):
            continue
        name = case.get("name")
        if not name or (classname, name) in passed or any(case.find(tag) is not None
                                                         for tag in ("skipped", "failure", "error")):
            raise ValueError("invalid or unsuccessful M3 test")
        files.add(module)
        passed.add((classname, name))
    modules = m3_files(root)
    path, name = M3_REPLAY.split("::")
    if sorted(files) != modules or (Path(path).stem, name) not in passed:
        raise ValueError("incomplete M3 suite or missing offline archive replay")
    return dict(m3_passed=len(passed), m3_files=modules, m3_replay=M3_REPLAY)


def _summary(xml, stdout=b"", root=None):
    suite, = ET.fromstring(xml).iter("testsuite")
    cases = suite.findall("testcase")
    stats = {k: sum(c.find(tag) is not None for c in cases)
             for k, tag in (("failures", "failure"), ("errors", "error"), ("skipped", "skipped"))}
    passed = len(cases) - sum(stats.values())
    # pytest 9 counts successful subtests in testsuite.tests, but reports only
    # their parent as a testcase. Require independent evidence from this run's
    # final summary. Subtests never contribute to the minimum test count.
    subtests = 0
    if stdout:
        summary = stdout.rstrip().splitlines()[-1]
        success = re.fullmatch(rb"(\d+) passed(?:, (\d+) subtests? passed(?:, \d+ warnings?)?"
                               rb"|, \d+ warnings?(?:, (\d+) subtests? passed)?)?"
                               rb" in [\d.]+s(?: \([\d:]+\))?", summary)
        if success:
            if int(success[1]) != passed or any(stats.values()):
                raise ValueError("pytest summary disagrees with XML")
            subtests = int(success[2] or success[3] or 0)
        elif not any(stats.values()):
            raise ValueError("unrecognized pytest summary")
    if any(int(suite.attrib[k]) != n for k, n in {**stats, "tests": len(cases) + subtests}.items()):
        raise ValueError("inconsistent pytest report")
    coverage = m3_coverage(cases, root) if root is not None and not any(stats.values()) else {}
    return dict(passed=passed, subtests_passed=subtests, failed=stats["failures"],
                errors=stats["errors"], skipped=stats["skipped"], junit_sha256=sha256(xml).hexdigest(),
                stdout_sha256=sha256(stdout).hexdigest(), **coverage)


def _pytest(root, cache):
    with TemporaryDirectory(prefix="rg14-", dir=cache) as tmp:
        report = Path(tmp) / "tests.xml"
        env = {**os.environ, "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1",
               "PYTEST_ADDOPTS": "", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
               "WISH2CARE_ENABLE_NETWORK_MODE": "0", "TMP": tmp, "TEMP": tmp, "TMPDIR": tmp}
        run = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "--color=no", "-p", "no:cacheprovider",
                              "--junitxml", str(report)], cwd=root, env=env, capture_output=True, timeout=1200)
        return {"returncode": run.returncode, **_summary(report.read_bytes(), run.stdout, root)}


def test_and_scan(root, cache, index_files, fingerprint):
    """Measure stability separately from cleanliness so pre-commit results are explicit."""
    result = {"ok": False, "pytest": "not run", "minimum_passed": 528}
    try:
        root, cache = Path(root).resolve(), Path(cache).resolve()
        if cache.is_relative_to(root) or (os.name == "nt" and cache.drive.upper() != "D:"):
            raise ValueError("pytest cache must be external on the toolchain drive")
        state = _state(root)
        head, status, _ = state
        result.update(git_exit=0, head=head.decode("ascii"), clean=not status,
                      status_records=status.count(b"\0"))
        files, scan = _snapshot(root, scan=True)
        result.update(**scan, deliverables_sha256=fingerprint(files))
        if scan["files_matching_key_pattern"] or scan["files_matching_privacy_pattern"]:
            return result
        inputs = index_files(root)
        result.update(input_count=len(inputs), source_sha256=fingerprint(inputs))
        result.update(_pytest(root, cache))
        result.update(pytest="JUnit XML", inputs_stable=inputs == index_files(root),
                      deliverables_stable=files == _snapshot(root, scan=False)[0],
                      git_unchanged=state == _state(root))
        result["ok"] = (result["passed"] >= result["minimum_passed"]
                        and not any(result[k] for k in ("failed", "errors", "skipped", "returncode"))
                        and all(result[k] for k in ("git_unchanged", "inputs_stable", "deliverables_stable")))
    except (OSError, ValueError, RuntimeError, KeyError, BadZipFile, ET.ParseError,
            subprocess.SubprocessError) as exc:
        result["blocked"] = type(exc).__name__
    return result
