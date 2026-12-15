"""Step a private GCC-built care_v3 node over a bounded, local stdio channel."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as ReadTimeout
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Mapping, Sequence

from wish2care.toolchain import assert_non_c_drive, toolchain_root
from .core_build import CORE, ROOT


def _build(work: Path, env: dict[str, str]) -> tuple[Path, dict]:
    gcc = shutil.which("gcc")
    if not gcc:
        raise FileNotFoundError("cosimulation requires GCC")
    sources = (CORE / "care_v3.c", CORE / "cosim_bridge.c")
    hashes = {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for p in (*sources, CORE / "care_v3.h")}
    exe = work / ("cosim.exe" if os.name == "nt" else "cosim")
    flags = ["-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic"]
    if os.name == "nt":
        flags.append("-Wl,--no-insert-timestamp")
    version = subprocess.run([gcc, "-dumpfullversion"], cwd=work, env=env, check=True,
                             capture_output=True, text=True, timeout=5).stdout.strip()
    build = subprocess.run([gcc, *flags, *sources, "-lm", "-o", exe], cwd=work, env=env,
                           capture_output=True, timeout=30)
    if build.returncode or build.stderr:
        raise RuntimeError((build.stderr or build.stdout).decode(errors="replace")[-3000:])
    return exe, {"sources_sha256_lf": hashes, "executable_sha256": sha256(exe.read_bytes()).hexdigest(),
                 "gcc_version": version, "flags": flags}


def _mv(value: int) -> str:
    if type(value) is not int or not 0 <= value <= 65535:
        raise ValueError("expected an unsigned 16-bit integer in mV")
    return str(value)


# Wire order shared with reset() in cosim_bridge.c. The historical combined
# fixture has virtual pins, while a single fitted board supplies actual GPIOs.
_PORTS = ("EOLR_ADC", "VBUS_SENSE_ADC", "BAT_ADC", "BAT_ADC_EN", "MMWAVE_OUT",
          "MMWAVE_PWR_GATE", "NIGHT_LIGHT_PWM", "BUZZER_PWM", "CT_LO_ADC", "CT_HI_ADC", "WATER_ADC")


class Host:
    """Compile once per context. Reset the node before each independent trace.

    Advance in nondecreasing integer microseconds. At a shared instant deliver
    the async sample before the safety tick to make it visible in that tick.
    The caller accounts for the returned synchronous blocking interval.
    """

    def __init__(self) -> None:
        self._resources: ExitStack | None = None
        self._ct: str | None = None

    def __enter__(self) -> Host:
        if self._resources is not None:
            raise RuntimeError("cosimulation host already running")
        base = assert_non_c_drive(toolchain_root(ci=os.environ.get("CI") == "true") / "tmp")
        base.mkdir(parents=True, exist_ok=True)
        with ExitStack() as stack:
            tmp = stack.enter_context(tempfile.TemporaryDirectory(prefix="v3-cosim-", dir=base))
            env = dict(os.environ, TMP=tmp, TEMP=tmp, TMPDIR=tmp)
            exe, self.proof = _build(Path(tmp), env)
            self._reader = stack.enter_context(ThreadPoolExecutor(max_workers=1))
            self._process = stack.enter_context(subprocess.Popen(
                [exe], cwd=tmp, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
            stack.callback(self._stop)
            self.proof.update(self._response())
            self.thresholds = self.proof["thresholds_mv"]
            self.hysteresis = self.proof["hysteresis_mv"]
            self.loop_events = self.proof["loop_events"]
            self._resources = stack.pop_all()
        return self

    def _stop(self) -> None:
        proc = self._process
        proc.stdin.close()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
            raise

    def __exit__(self, *exc) -> None:
        stack, self._resources = self._resources, None
        self._ct = None
        stack.close()

    def _response(self) -> dict:
        proc = self._process
        try:
            line = self._reader.submit(proc.stdout.readline, 2048).result(timeout=5)
        except ReadTimeout as exc:
            proc.kill()
            raise TimeoutError("care_v3 step timed out") from exc
        if not line.endswith(b"\n"):
            raise RuntimeError("missing or oversized care_v3 response")
        return json.loads(line)

    def _send(self, command: str) -> dict:
        if self._resources is None:
            raise RuntimeError("use Host as a context manager")
        pipe = self._process.stdin
        pipe.write((command + "\n").encode("ascii"))
        pipe.flush()
        return self._response()

    def reset(self, *, eolr: bool = False, power: bool = False, ct: str = "off",
              calibrated: bool = False, pins: Mapping[str, int] | None = None) -> None:
        """Select the combined M2 fixture or a subset of real single-board GPIOs."""
        mode = ("off", "sync", "async").index(ct)
        if any(type(v) is not bool for v in (eolr, power, calibrated)):
            raise ValueError("expected boolean lab settings")
        if pins is None:
            pins = {name: i for i, name in enumerate(_PORTS[:10])
                    if (eolr if i == 0 else power if i < 8 else mode != 0)}
        elif (eolr or power or pins.keys() - set(_PORTS)
              or any(type(v) is not int or not 0 <= v <= 39 for v in pins.values())
              or len(set(pins.values())) != len(pins)
              or any((p in pins) != (mode != 0) for p in ("CT_LO_ADC", "CT_HI_ADC"))):
            raise ValueError("invalid fitted GPIO binding")
        ports = " ".join(str(pins.get(name, -1)) for name in _PORTS)
        self._send(f"R {mode} {int(calibrated)} {ports}")
        self._ct = ct
        self._time_us = 0

    def _check_time(self, now_us: int) -> None:
        if self._ct is None:
            raise RuntimeError("reset the node before stepping")
        if type(now_us) is not int or now_us < self._time_us:
            raise ValueError("expected nondecreasing integer microseconds")

    def sample(self, now_us: int, lo_mv: int, hi_mv: int) -> None:
        """Deliver just this pair to the firmware's asynchronous sampler."""
        self._check_time(now_us)
        if self._ct != "async":
            raise ValueError("sample requires async CT")
        self._send(f"S {now_us & 0xffffffff} {_mv(lo_mv)} {_mv(hi_mv)}")
        self._time_us = now_us

    def tick(self, now_us: int, *, eolr_mv: int = 0, vbus_mv: int = 0, battery_mv: int = 0,
             water_mv: int = 0, lo: Sequence[int] | None = None, hi: Sequence[int] | None = None) -> dict:
        self._check_time(now_us)
        command = f"T {(now_us // 1000) & 0xffffffff} {_mv(eolr_mv)} {_mv(vbus_mv)} {_mv(battery_mv)} {_mv(water_mv)}"
        if self._ct == "sync":
            count = self.proof["ct_samples"]
            if lo is None or hi is None or len(lo) != count or len(hi) != count:
                raise ValueError(f"sync CT requires two {count}-sample windows")
            command += " " + " ".join(map(_mv, lo)) + " " + " ".join(map(_mv, hi))
        elif lo is not None or hi is not None:
            raise ValueError("only sync CT accepts window inputs")
        result = self._send(command)
        self._time_us = now_us
        return result
