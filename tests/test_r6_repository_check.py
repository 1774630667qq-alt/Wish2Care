"""RG-14 must not overlook changed inputs, skipped tests or leaks in archives."""
from collections import Counter
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from tools.eda_boundary import repository_check as check


def _zip(content):
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as z:
        z.writestr("entry", content)
    return buffer.getvalue()


@pytest.mark.parametrize("encoding", ["utf8", "utf-16", "utf-16-le", "utf-16-be"])
def test_nested_and_wide_data(encoding):
    counts = Counter()
    text = "sk-" + "x" * 20 + "\nhome_address" + '="somewhere"'
    assert check._inspect(_zip(_zip(text.encode(encoding))), "capture.zip", counts) == (True, True)
    assert counts["zip_members"] == 2


def test_inspect_bom_and_templates():
    for encoding in ("utf-16", "utf-16-le", "utf-16-be"):
        assert check._inspect(("家庭地址" + "：未知位置").encode(encoding), "a.csv", Counter()) == (False, True)
    assert check._inspect(b"API_KEY=$FROM_ENV\n", ".example", Counter()) == (False, False)
    assert check._inspect(b"token=abc\0\0sk-" + b"a" * 25, "binary", Counter()) == (True, False)


def test_junit_statistics_include_skips_failures_and_errors():
    xml = (b'<testsuites><testsuite tests="4" failures="1" errors="1" skipped="1">'
           b'<testcase/><testcase><failure/></testcase><testcase><error/></testcase>'
           b'<testcase><skipped/></testcase></testsuite></testsuites>')
    stats = check._summary(xml)
    assert [stats[k] for k in ("passed", "failed", "errors", "skipped")] == [1, 1, 1, 1]
    with pytest.raises(ValueError):
        check._summary(xml.replace(b'tests="4"', b'tests="600"'))


def test_subtests_must_match_the_final_pytest_summary_and_never_raise_the_floor():
    xml = (b'<testsuites><testsuite tests="11" failures="0" errors="0" skipped="0">'
           b'<testcase/></testsuite></testsuites>')
    output = b". [100%]\r\n1 passed, 10 subtests passed in 306.84s (0:05:06)\r\n"
    result = check._summary(xml, output)
    assert (result["passed"], result["subtests_passed"]) == (1, 10)
    for misleading in (b"", output.replace(b"10 subtests", b"9 subtests"),
                       output.replace(b"1 passed", b"2 passed"), output + b"1 failed in 0.1s\n"):
        with pytest.raises(ValueError):
            check._summary(xml, misleading)
    simple = xml.replace(b'tests="11"', b'tests="1"')
    assert check._summary(simple, b"1 passed in 0.30s\n")["subtests_passed"] == 0


@pytest.mark.parametrize("summary", [b"1 warning, 10 subtests passed", b"10 subtests passed, 2 warnings"])
def test_windows_replay_requires_exact_case_and_all_files(tmp_path, summary):
    tests = tmp_path / "tests"
    tests.mkdir()
    for name in ("test_v3_m3_cli", "test_v3_m3_board"):
        (tests / f"{name}.py").touch()
    replay = b"test_verify_archive_replays_native_delivery_offline"
    xml = (b'<testsuite tests="12" failures="0" errors="0" skipped="0">'
           b'<testcase classname="test_v3_m3_cli" name="' + replay + b'"/>'
           b'<testcase classname="tests.test_v3_m3_board.TestBoard" name="test_check[1]"/></testsuite>')
    output = b"2 passed, " + summary + b" in 312.54s (0:05:12)\r\n"
    result = check._summary(xml, output, tmp_path)
    assert result["m3_replay"] == "tests/test_v3_m3_cli.py::" + replay.decode()
    assert result["m3_files"] == ["test_v3_m3_board", "test_v3_m3_cli"]
    assert result["m3_passed"] == result["passed"] == 2 and result["subtests_passed"] == 10
    for incomplete in (xml.replace(replay, b"test_other"), xml.replace(b"_cli", b"_cli.TestClass"),
                       xml.replace(b"_board", b"_other")):
        with pytest.raises(ValueError, match="M3"):
            check._summary(incomplete, output, tmp_path)


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    root, cache = tmp_path / "checkout", tmp_path / "cache"
    root.mkdir()
    cache.mkdir()
    (root / "tracked").write_bytes(b"hello")
    (root / "new").write_bytes(b"world")
    listing = {"--cached": b"tracked\0removed\0", "--others": b"new\0", "--deleted": b"removed\0"}
    monkeypatch.setattr(check, "_git", lambda root, cmd, z, flag, *rest: listing[flag])
    monkeypatch.setattr(check, "_state", lambda root: (b"abc", b"?? new\0", b"index"))
    return root.resolve(), cache, listing


def test_no_environment_file_and_no_archive_skips(snapshot):
    root, cache, listing = snapshot
    (root / "new").write_bytes(b"PK\x03\x04invalid")
    result = check.test_and_scan(root, cache, dict, repr)
    assert result["blocked"] == "BadZipFile" and not result["ok"]
    listing["--others"] = b".env.local\0"
    with pytest.raises(ValueError):
        check._snapshot(root, scan=True)


def test_untracked_content_blocks_before_pytest_without_echo(snapshot):
    root, cache, _ = snapshot
    value = "sk-" + "x" * 24
    (root / "new").write_bytes(value.encode())
    result = check.test_and_scan(root, cache, dict, repr)
    assert not result["ok"] and not result["clean"] and result["pytest"] == "not run"
    assert result["tracked_files"] == result["untracked_files"] == result["deleted_files"] == 1
    assert result["files_matching_key_pattern"] == 1 and value not in str(result)


@pytest.mark.parametrize("failure", ["passed", "returncode", "failed", "errors", "skipped", "mutation", None])
def test_full_count_and_input_stability(snapshot, monkeypatch, failure):
    root, cache, _ = snapshot

    def run(work, temp):
        assert work == root and temp == cache
        report = dict(passed=528, returncode=0, failed=0, errors=0, skipped=0)
        if failure == "mutation":
            (work / "new").write_bytes(b"changed")
        elif failure:
            report[failure] = 527 if failure == "passed" else 1
        return report

    monkeypatch.setattr(check, "_pytest", run)
    result = check.test_and_scan(root, cache, lambda p: {"source": (p / "tracked").read_bytes()}, repr)
    assert result["ok"] is (failure is None)
    assert result["git_unchanged"] and result["inputs_stable"]
    assert result["deliverables_stable"] is (failure != "mutation")
