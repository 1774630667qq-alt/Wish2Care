"""RG-07: identical vendor boilerplate is not a reused design."""
from zipfile import ZipFile

import pytest

from tools.eda_boundary.release_assets import gerber


# Exact inert 94-byte output from three independent native 4.1.126 exports.
NAME = "PCB\u4e0b\u5355\u5fc5\u8bfb.txt"
NOTICE = bytes.fromhex(
    "e5a682e4bd95e8bf9be8a18c504342e4b88be58d950a0ae8afb7e69fa5e79c8b"
    "efbc9a0a68747470733a2f2f70726f646f63732e6c636564612e636e2f636e2f"
    "7063622f6f726465722d6f726465722d7063622f696e6465782e68746d6c"
)


def put(path, tag, *, notes=None, extra=()):
    with ZipFile(path, "w") as f:
        for suffix in ("GTL", "GBL", "GTO", "GKO"):
            f.writestr("plot." + suffix, "%FSLAX45Y45*%\n%MOMM*%\nG04 " + tag + suffix
                       + "*\nG01X0Y0D02*\nG01X1Y1D01*\nM02*")
        f.writestr("holes.DRL", "M48\n;" + tag + "\nMETRIC,LZ\n%\nM30")
        for name, body in ([(NAME, NOTICE)] if notes is None else notes):
            f.writestr(name, body)
        for name, body in extra:
            f.writestr(name, body)
    return path


def test_static_exact_notice_can_repeat_but_is_not_a_layer(tmp_path):
    old = put(tmp_path / "old.zip", "old")
    report = gerber(put(tmp_path / "new.zip", "current"), old)
    assert report["ok"] and report["reused_members"] == 0
    assert report["identical_vendor_notices"] == [NAME] and NAME not in report["layers"]


@pytest.mark.parametrize("data", [NOTICE + b" ", NOTICE[:-1] + b"x", b""])
def test_untrusted_notice_never_exempt(tmp_path, data):
    old = put(tmp_path / "old.zip", "old")
    candidate = put(tmp_path / "new.zip", "current", notes=[(NAME, data)])
    assert "unexpected vendor notice" in gerber(candidate, old)["invalid_or_missing"]


@pytest.mark.parametrize("name", ["../" + NAME, "/" + NAME, "fake/" + NAME, r"C:\flat" + NAME,
                                  NAME + ".", NAME.lower(), "./plot.GTL", "text/" + NAME])
def test_paths_and_case_aliases_refused(tmp_path, name):
    assert not gerber(put(tmp_path / "bad.zip", "x", notes=[(name, NOTICE)]))["ok"]


def test_duplicate_notice_blocks_replay_on_either_side(tmp_path):
    with pytest.warns(UserWarning, match="Duplicate name"):
        duplicate = put(tmp_path / "duplicate.zip", "new", notes=[(NAME, NOTICE)] * 2)
    good = put(tmp_path / "good.zip", "other")
    for args in [(duplicate, good), (good, duplicate)]:
        report = gerber(*args)
        assert not report["ok"] and "ambiguous ZIP member" in report["invalid_or_missing"]
        assert not report["identical_vendor_notices"]


@pytest.mark.parametrize("extra", ["payload.txt", "another.GTO", "alias.bin"])
def test_copied_bytes_including_renamed_files_fail(tmp_path, extra):
    old = put(tmp_path / "old.zip", "old", extra=[("payload.txt", b"old extra")])
    new = put(tmp_path / "new.zip", "new", extra=[(extra, b"old extra")])
    report = gerber(new, old)
    assert not report["ok"] and report["reused_design_members"] == [extra]


def test_all_design_members_still_block(tmp_path):
    report = gerber(put(tmp_path / "new.zip", "same"), put(tmp_path / "old.zip", "same"))
    assert not report["ok"] and report["reused_members"] == 5
    assert "holes.DRL" in report["reused_design_members"]
