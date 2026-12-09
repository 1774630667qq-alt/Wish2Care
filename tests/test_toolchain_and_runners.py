from pathlib import Path
import os
import pytest
from wish2care.toolchain import assert_non_c_drive, ensure_layout, doctor
from wish2care.runners.ngspice_runner import run_ngspice_batch

def test_toolchain_layout_is_explicit():
    root = Path("D:/Wish2Care_Toolchains/pytest-layout")
    layout = ensure_layout(root)
    assert set(layout) == {"venv", "pip-cache", "platformio", "ngspice", "freerouting", "downloads", "tmp"}

@pytest.mark.parametrize("name", ["venv", "pip-cache", "platformio", "ngspice", "freerouting", "downloads", "tmp"])
def test_layout_paths_are_under_requested_root(name):
    root = Path("D:/Wish2Care_Toolchains/pytest-layout")
    assert Path(ensure_layout(root)[name]).parent == root

def test_non_c_guard_accepts_d_drive():
    result = assert_non_c_drive("D:/Wish2Care_Toolchains")
    assert result.drive.upper() == ("D:" if os.name == "nt" else "")

def test_doctor_has_native_ngspice():
    report = doctor(root="D:/Wish2Care_Toolchains", strict=True)
    assert report["commands"]["ngspice"]["found"] and report["checks"]["native_commands"]

def test_ngspice_batch_parses_real_process():
    result = run_ngspice_batch("V1 n 0 1V\nR1 n 0 1k\n.op\n.print op v(n)\n.end\n", output_dir="D:/Wish2Care_Toolchains/tmp/tests")
    assert result["ok"] and "v(n)" in result["stdout"]
