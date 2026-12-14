"""Version 3 electrical and resource contracts.

The contracts in this module are deliberately small, immutable data objects.  They
are used by the M0 qualification probes and are also suitable as inputs to the
M1 module allocator.  No EDA process is required: every qualification returns a
JSON-safe dictionary so the same checks can run in a host-only audit.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

import z3

from ..audit.epcb_parser import parse_epcb2
from ..catalog import CATALOG


_ROOT = Path(__file__).resolve().parents[2]
_V03_PCB = _ROOT / 'designs/care_node_mini/pcb/PCB1.epcb2'
_V03_MAIN = _ROOT / 'firmware/care_node_mini/main/main.c'
_ARCHIVE = _ROOT / 'artifacts/eda_boundary_probe/023-gemini-audit-of-022/audit-evidence.json'
_R6_PCB = _ROOT / 'designs/staging/care_mesh_pro_v2/pcb/PCB2.epcb2'
VoltageRange = tuple[float, float]


def _number(value: Any) -> bool:
    return type(value) in (float, int) and isfinite(value)


def _interval(value: Any) -> bool:
    return (isinstance(value, (tuple, list)) and len(value) == 2
            and all(_number(v) for v in value) and 0 <= value[0] <= value[1])


def _drive_result(kind: str, issues: list[str], code: str) -> dict:
    return {"ok": not issues, "status": "FAIL" if issues else "PASS", "transducer_kind": kind,
            "violations": [{"code": code, "message": message} for message in issues]}


@dataclass(frozen=True)
class ResourceContract:
    """Firmware resource reservation for a module.

    ``ledc_timer_exclusive`` is a hard resource constraint.  ``ledc_timer`` is
    optional while the solver is choosing an instance; ``resource_kind`` keeps
    the distinction between an unassigned timer and no LEDC requirement.
    """

    gpio: str | int | None = None
    ledc_timer: str | None = None
    ledc_channel: str | int | None = None
    ledc_timer_exclusive: bool = False
    resource_kind: str | None = None
    frequency_hz: int | None = None


@dataclass(frozen=True)
class ActiveBuzzer:
    """C255327 active buzzer: DC envelope gating, not an audio carrier.

    The part is an electrically active 3 V buzzer.  A cadence is represented by
    deterministic on/off envelope windows, which makes host verification exact
    and avoids changing a shared dimming timer's carrier frequency.
    """

    lcsc_id: str = "C255327"
    catalog_id: str = "buzzer_2k7_smd"
    part_number: str = "GSD9605YB-3V2800"
    transducer_kind: str = "active_dc_cadence"
    rated_voltage_v: VoltageRange = (2.5, 3.5)
    startup_current_ma: float = 45.0
    steady_current_ma: float = 30.0
    requires_flyback_diode: bool = True
    requires_ac_carrier: bool = False
    on_ms: int = 120
    off_ms: int = 80
    minimum_on_ms: int = 30
    datasheet_url: str = "https://atta.szlcsc.com/upload/public/pdf/source/20190625/C255327_0A267CF12B43AEBE37984B7E83B5206B.pdf"
    resource_contract: ResourceContract = ResourceContract(resource_kind="GPIO_ENVELOPE")

    def validate_drive(self, drive: Mapping[str, Any]) -> dict:
        issues = []
        if drive.get("sweep") or drive.get("mode") == "sweep":
            issues.append("Active buzzer cannot use a frequency sweep")
        on = drive.get("on_ms", self.on_ms)
        off = drive.get("off_ms", self.off_ms)
        if not _number(on) or on < self.minimum_on_ms:
            issues.append(f"Active buzzer needs at least {self.minimum_on_ms} ms ON")
        if not _number(off) or off <= 0:
            issues.append("Active buzzer cadence requires an OFF interval")
        return _drive_result(self.transducer_kind, issues, "SBH-001B")

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class PassiveTransducer:
    """C255316 external-drive magnetic transducer requiring AC PWM."""

    lcsc_id: str = "C255316"
    catalog_id: str = "passive_transducer_gsc8530ya_16r2700"
    part_number: str = "GSC8530YA-16R2700"
    transducer_kind: str = "passive_ac_pwm"
    rated_voltage_v: VoltageRange = (2.0, 4.5)
    carrier_freq_hz_range: tuple[int, int] = (2000, 4000)
    nominal_carrier_freq_hz: int = 2700
    requires_ac_carrier: bool = True
    requires_exclusive_ledc_timer: bool = True
    requires_flyback_diode: bool = True
    datasheet_url: str = "https://atta.szlcsc.com/upload/public/pdf/source/20180813/C255316_59C122BAF907E2DCC7B6EF947FAA7322.pdf"
    rated_current_max_ma: int = 90  # At 3 V, 2700 Hz, 50% duty (datasheet §B).
    resource_contract: ResourceContract = ResourceContract(
        resource_kind="LEDC_TIMER", ledc_timer_exclusive=True, frequency_hz=2700)

    def validate_drive(self, drive: Mapping[str, Any]) -> dict:
        issues = []
        if (drive.get("mode") in ("static", "dc") or drive.get("level") in (1, "HIGH")
                or drive.get("carrier") is not True):
            issues.append("Passive transducer requires an AC carrier")
        else:
            low, high = self.carrier_freq_hz_range
            frequency = drive.get("frequency_hz")
            if not _number(frequency) or not low <= frequency <= high:
                issues.append(f"Carrier frequency must be {low}–{high} Hz")
            duty = drive.get("duty_permille", 500)
            if not _number(duty) or not 0 < duty < 1000:
                issues.append("Static duty cycle produces no AC carrier")
        return _drive_result(self.transducer_kind, issues, "SBH-001A")

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class LEDCRequest:
    """One LEDC timer request consumed by :func:`audit_ledc_isolation`."""

    name: str
    timer: str | None = None
    frequency_hz: int | None = None
    exclusive: bool = False
    sweep: bool = False
    requires_carrier: bool = True
    transducer_kind: str | None = None
    source: str | None = None


def audit_ledc_isolation(requests: Iterable[LEDCRequest | Mapping[str, Any]],
                         timers: Sequence[str] | None = None) -> dict:
    """Solve one board's LEDC allocation, including pinned channels from firmware."""
    pool = tuple(dict.fromkeys(timers)) if timers is not None else tuple(f"LEDC_TIMER_{i}" for i in range(4))
    solver = z3.Solver()
    channels = []
    assignments = {}
    violations = []
    for raw in requests:
        request = raw if isinstance(raw, LEDCRequest) else LEDCRequest(**raw)
        if request.name in assignments:
            raise ValueError(f"duplicate LEDC channel {request.name}")
        assignments[request.name] = request.timer
        passive = request.transducer_kind == PassiveTransducer.transducer_kind
        if request.transducer_kind == ActiveBuzzer.transducer_kind and request.sweep:
            violations.append({"code": "SBH-001B", "request": request.name,
                               "message": "Active buzzer sweep is forbidden"})
        if not (passive or request.requires_carrier or request.timer is not None):
            continue
        variable = z3.Int(f"timer_{len(channels)}")
        solver.add(variable >= 0, variable < len(pool))
        if request.timer is not None:
            solver.add(variable == (pool.index(request.timer) if request.timer in pool else -1))
        frequency = request.frequency_hz
        if not _number(frequency) or frequency <= 0:
            solver.add(False)
        elif passive:
            low, high = PassiveTransducer.carrier_freq_hz_range
            solver.add(low <= frequency <= high)
        exclusive = passive or request.exclusive or request.sweep
        for other, reserved, slot in channels:
            if exclusive or reserved or frequency != other.frequency_hz:
                solver.add(variable != slot)
        channels.append((request, exclusive, variable))
    result = solver.check()
    if result == z3.sat:
        model = solver.model()
        for request, _, slot in channels:
            assignments[request.name] = pool[model.eval(slot).as_long()]
    elif result == z3.unsat:
        violations.append({"code": "SBH-001B", "requests": [r.name for r, _, _ in channels],
                           "message": "No legal LEDC timer assignment for these carriers and reservations"})
    status = "BLOCKED" if result == z3.unknown else "FAIL" if violations else "PASS"
    return {"ok": status == "PASS", "status": status, "solver": "z3", "solver_status": str(result),
            "requests": [asdict(r) for r, _, _ in channels], "assignment": assignments, "violations": violations}


def _blocked_history(reason: str) -> dict:
    return {"ok": False, "status": "BLOCKED", "detected": False, "code": None,
            "message": reason, "violations": []}


def historical_v03_trigger(board: Mapping | Path = _V03_PCB, firmware: Mapping | Path | str = _V03_MAIN,
                           *, archive: Path | None = None) -> dict:
    """Replay the archived passive contract without changing the native part identity."""
    try:
        if isinstance(board, (str, Path)):
            board = parse_epcb2(board)
        if isinstance(firmware, Path):
            text = firmware.read_text(encoding="utf-8")
        else:
            text = firmware.get("text") if isinstance(firmware, Mapping) else firmware
        if not board or not text or board.get("errors"):
            return _blocked_history("Board and firmware evidence are required")
        parts = {p["ref"]: p for p in board.get("components", ())}
        buzzer = parts["BZ1"] if parts else board
        native_id = buzzer["lcsc_id"]
        historical_id = native_id
        evidence = {"native_lcsc_id": native_id}
        if archive is not None:
            raw = archive.read_bytes()
            evidence.update(archive_sha256=sha256(raw).hexdigest(), archive=archive.name)
            record = json.loads(raw)["verified_positive_foundations"]
            capture = record["v03_historical_bug_capture"]["captured_violation"]
            identity = re.search(r"Passive buzzer BZ1 (C\d+)\b", capture)
            if not identity:
                return _blocked_history("Historical passive identity missing")
            historical_id = identity[1]
            evidence.update(capture=capture, mode="archived_passive_contract_replay")
        if parts:
            pins = {ref: parts[ref]["pin_nets"] for ref in ("BZ1", "Q1", "R10", "U1")}
            header = (_V03_MAIN.parents[1] / "include/board_pins.h").read_text(encoding="utf-8")
            if not (pins["BZ1"]["1"] == "3V3" and pins["BZ1"]["2"] == pins["Q1"]["3"] == "BUZZER_SW"
                    and pins["Q1"]["2"] == "GND" and pins["Q1"]["1"] == pins["R10"]["2"] == "BUZZER_GATE"
                    and pins["R10"]["1"] == pins["U1"]["8"] == "BUZZER_DRV"
                    and re.search(r"#define\s+PIN_BUZZER_DRV\s+32\b", header)):
                return _blocked_history("Unbound v0.3 buzzer drive path")
            evidence.update(drive_path="GPIO32/U1.8 → R10 → Q1 → BZ1.2")
    except (OSError, KeyError, ValueError) as exc:
        return _blocked_history(str(exc))
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    high = re.search(r"\b(?:gpio_set_level|digitalWrite)\s*\(\s*PIN_BUZZER_DRV\s*,\s*"
                     r"(?:1[Uu]?|true|HIGH|outputs->buzzer\s*\?\s*1\s*:\s*0)\s*\)", text)
    carrier = re.search(r"\b(?:ledcWriteTone|tone|pwm_set\w*)\s*\(\s*PIN_BUZZER_DRV\s*,", text)
    evidence.update(historical_lcsc_id=historical_id, static_gpio=high[0] if high else None,
                    carrier_call=carrier[0] if carrier else None, identity_matches=native_id == historical_id)
    violations = []
    if historical_id == "C96488" and high and not carrier:
        violations = PassiveTransducer().validate_drive({"mode": "static", "level": 1})["violations"]
    return {"ok": not violations, "status": "FAIL" if violations else "PASS", "detected": bool(violations),
            "code": violations[0]["code"] if violations else None, "violations": violations, "evidence": evidence}


def acoustic_qualification() -> dict:
    active, passive = ActiveBuzzer(), PassiveTransducer()
    dimmer = LEDCRequest("NIGHT_LIGHT_PWM", "LEDC_TIMER_0", 1000)
    alert = LEDCRequest("PASSIVE_ALERT_PWM", frequency_hz=passive.nominal_carrier_freq_hz,
                        exclusive=passive.resource_contract.ledc_timer_exclusive,
                        transducer_kind=passive.transducer_kind)
    active_pwm = LEDCRequest("ACTIVE_ALERT_PWM", dimmer.timer, 2000, transducer_kind=active.transducer_kind)
    board = parse_epcb2(_V03_PCB)
    source = _V03_MAIN.read_text(encoding="utf-8")
    history = historical_v03_trigger(board, source, archive=_ARCHIVE)
    checks = {
        "active_contract": active.validate_drive({"mode": "cadence", "on_ms": active.on_ms, "off_ms": active.off_ms}),
        "passive_contract": passive.validate_drive({"mode": "pwm", "carrier": True, "frequency_hz": alert.frequency_hz}),
        "ledc_isolation": audit_ledc_isolation([dimmer, alert]),
        "native_v03": historical_v03_trigger(board, source),
    }
    negatives = {
        "active_sweep": active.validate_drive({"mode": "sweep"}),
        "active_short_pulse": active.validate_drive({"on_ms": 29}),
        "passive_static": passive.validate_drive({"mode": "static", "level": 1}),
        "active_shared_timer": audit_ledc_isolation([dimmer, active_pwm]),
        "passive_shared_timer": audit_ledc_isolation([replace(dimmer, frequency_hz=alert.frequency_hz),
                                                      replace(alert, timer=dimmer.timer)]),
    }
    ok = (all(c["ok"] for c in checks.values()) and history["code"] == "SBH-001A"
          and checks["native_v03"]["evidence"]["native_lcsc_id"] == active.lcsc_id
          and all(c["status"] == "FAIL" and c.get("solver_status", "unsat") == "unsat"
                  and c["violations"][0]["code"] == ("SBH-001A" if name == "passive_static" else "SBH-001B")
                  for name, c in negatives.items()))
    return {"ok": ok, "status": "PASS" if ok else "FAIL", "active_buzzer": active.to_dict(),
            "passive_transducer": passive.to_dict(), "checks": {**checks, "historical_v03_trigger": history},
            "negative_cases": negatives, "pcb": _V03_PCB.relative_to(_ROOT).as_posix(),
            "firmware": _V03_MAIN.relative_to(_ROOT).as_posix(), "archive": _ARCHIVE.relative_to(_ROOT).as_posix()}


@dataclass(frozen=True)
class RadarProfile:
    """Traceable low-power 3.3 V radar profile for the runtime power model."""

    profile_id: str = "ai_thinker_rd_03l_v2"
    model: str = "Ai-Thinker Rd-03L_V2"
    supply_voltage_v: VoltageRange = (3.0, 3.6)
    nominal_voltage_v: float = 3.3
    peak_current_ma: float = 200.0
    average_current_ua_by_hz: tuple[tuple[int, float], ...] = (
        (1, 73.322), (2, 144.708), (3, 165.111), (4, 271.132),
        (5, 336.190), (6, 395.625), (7, 457.393), (8, 491.944),
    )
    pins: tuple[tuple[int, str, str], ...] = (
        (1, "3V3", "input_power"), (2, "GND", "ground"), (3, "TX", "UART_TX"),
        (4, "RX", "UART_RX"), (5, "OT2", "presence_output"),
    )
    interface: str = "UART + OT2"
    source_url: str = "https://docs.ai-thinker.com/en/Rd-03L_V2/index.html"
    datasheet_url: str = "https://aithinker-static.oss-cn-shenzhen.aliyuncs.com/docs/Public%20Document%20Center/Radar/rd-03/Rd-03L_V2/Specification/Rd-03L_V2_V2.0.0%20Specification-20250422.pdf"

    @property
    def min_voltage_v(self) -> float:
        return self.supply_voltage_v[0]

    @property
    def max_voltage_v(self) -> float:
        return self.supply_voltage_v[1]

    @property
    def average_current_ma_at_1hz(self) -> float:
        return dict(self.average_current_ua_by_hz)[1] / 1000.0

    @property
    def power_contract(self) -> dict[str, Any]:
        return {
            "supply_voltage_v": list(self.supply_voltage_v),
            "nominal_voltage_v": self.nominal_voltage_v,
            "peak_current_ma": self.peak_current_ma,
            "average_current_ua_by_hz": {str(freq): current for freq, current in self.average_current_ua_by_hz},
            "measurement": "Spec V2.0.0 Table 4, 3.3 V, 25 C, equal work and distance reporting rates",
            "peak_basis": "Table 1 minimum source capacity, not measured startup current",
            "source_url": self.source_url,
            "datasheet_url": self.datasheet_url,
        }

    @property
    def connection_contract(self) -> dict[str, Any]:
        return {
            "pins": {str(number): {"name": name, "role": role} for number, name, role in self.pins},
            "interface": self.interface,
            "logic_voltage_v": list(self.supply_voltage_v),
            "harness": ["3V3_RADAR_SW", "RADAR_RETURN", "NC", "NC", "RADAR_OUT"],
            "host_input": "OT2 active high, high impedance without pull when gated off",
            "power_loss": "offline_invalid",
            "source_url": self.source_url,
            "datasheet_url": self.datasheet_url,
        }

    def to_dict(self) -> dict[str, Any]:
        return {"profile_id": self.profile_id, "model": self.model, **self.power_contract,
                "connection_contract": self.connection_contract, "interface": self.interface}


RADAR_PROFILE_RD_03L_V2 = RadarProfile()


def radar_profile() -> dict[str, Any]:
    """Return the traceable radar profile as a JSON-safe mapping."""

    return RADAR_PROFILE_RD_03L_V2.to_dict()


@dataclass(frozen=True)
class ConnectorContract:
    ref: str
    supply_net: str | None = None
    return_net: str | None = None
    signal_nets: tuple[str, ...] = ()
    side: str | None = None
    board: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExternalLoadContract:
    """Electrical contract for a connector-fed external module."""

    load_id: str = "external_load"
    name: str = "external load"
    input_voltage_v: VoltageRange | None = None
    startup_current_ma: float | None = None
    steady_current_ma: float | None = None
    supply_net: str | None = None
    return_net: str | None = None
    requires_controlled_rail: bool = False
    backfeed_protection_required: bool = True
    backfeed_protection_present: bool | None = None
    power_loss_behavior: str | None = None
    source_url: str | None = None
    datasheet_url: str | None = None
    connector: ConnectorContract | None = None
    profile_id: str | None = None

    @classmethod
    def radar_rd_03l_v2(cls, connector_ref: str = "J5") -> "ExternalLoadContract":
        profile = RADAR_PROFILE_RD_03L_V2
        return cls(
            load_id=profile.profile_id,
            name=profile.model,
            input_voltage_v=profile.supply_voltage_v,
            startup_current_ma=profile.peak_current_ma,
            steady_current_ma=profile.average_current_ma_at_1hz,
            supply_net="3V3_RADAR_SW",
            return_net="RADAR_RETURN",
            requires_controlled_rail=True,
            backfeed_protection_required=True,
            backfeed_protection_present=True,
            power_loss_behavior="offline_invalid",
            source_url=profile.source_url,
            datasheet_url=profile.datasheet_url,
            connector=ConnectorContract(connector_ref, "3V3_RADAR_SW", "RADAR_RETURN", ("RADAR_TX", "RADAR_RX", "RADAR_OUT")),
            profile_id=profile.profile_id,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PowerCase:
    """Inputs to one deterministic SBH-011 matrix row."""

    case_id: str = "power_case"
    source_rail: str | None = None
    source_voltage_v: VoltageRange | None = None
    load_voltage_v: VoltageRange | None = None
    available_peak_current_ma: float | None = None
    startup_current_ma: float | None = None
    steady_current_ma: float | None = None
    supply_controlled: bool = False
    connector_ref: str | None = None
    return_net: str | None = None
    harness_return_net: str | None = None
    bypassed: bool = False
    backfeed: bool = False
    backfeed_protection_present: bool | None = None
    power_loss_behavior: str | None = None
    offline_degradation_declared: bool = False
    board_ref: str | None = None
    load_name: str | None = None
    load: ExternalLoadContract | None = None
    path_drop_v: VoltageRange = (0.0, 0.0)
    switch_drop_v: VoltageRange = (0.0, 0.0)
    driven_when_off: tuple[str, ...] = ()


def _audit_power(case: PowerCase) -> dict:
    """Verify extrema at the load, using the largest loss at the lowest rail voltage."""
    load = case.load
    voltage = load.input_voltage_v if load else case.load_voltage_v
    startup = load.startup_current_ma if load and load.startup_current_ma is not None else case.startup_current_ma
    protection = case.backfeed_protection_present
    if protection is None and load:
        protection = load.backfeed_protection_present
    behavior = case.power_loss_behavior or (load.power_loss_behavior if load else None)
    checks, blocked, violations = [], [], []

    def check(name: str, valid: bool, message: str) -> None:
        checks.append({"name": name, "ok": valid})
        if not valid:
            violations.append({"code": "SBH-011-" + name, "message": message})

    effective = None
    if not _interval(voltage) or voltage[0] <= 0:
        blocked.append("load_voltage_v")
    if not _interval(case.source_voltage_v) or case.source_voltage_v[0] <= 0 or not case.source_rail:
        blocked.append("source_voltage_v")
    if not _interval(case.path_drop_v) or not _interval(case.switch_drop_v):
        blocked.append("path_or_switch_loss")
    if not blocked:
        effective = []
        for end in (0, 1):
            rail = Decimal(str(case.source_voltage_v[end]))
            wire = Decimal(str(case.path_drop_v[1 - end]))
            switch = Decimal(str(case.switch_drop_v[1 - end]))
            effective.append(float(rail - wire - switch))
        check("VOLTAGE-DOMAIN", voltage[0] <= effective[0] and effective[1] <= voltage[1],
              "Effective input voltage exceeds load limits")
    peak = case.available_peak_current_ma
    if not _number(peak) or peak < 0 or not _number(startup) or startup <= 0:
        blocked.append("peak_current_ma")
    else:
        check("PEAK-CURRENT", peak >= startup, "Insufficient startup peak current")
    expected_return = load.return_net if load and load.return_net else case.return_net
    actual_return = case.harness_return_net or case.return_net
    if expected_return and expected_return != "GND" and not actual_return:
        blocked.append("return_path")
    else:
        check("LOW-SIDE-BYPASS", not case.bypassed and (not expected_return or actual_return == expected_return),
              "Harness bypasses the switched return")
    if (load and load.requires_controlled_rail) or expected_return == "RADAR_RETURN":
        check("CONTROLLED-RAIL", case.supply_controlled, "Power gate is not controllable")
    if protection is None and load and load.backfeed_protection_required and not case.backfeed and not case.driven_when_off:
        blocked.append("backfeed_protection")
    else:
        check("BACKFEED", not (case.backfeed or case.driven_when_off or protection is False),
              "Unpowered peripheral has a live signal or supply path")
    if case.source_rail in ("VBUS", "5V_VBUS"):
        if not behavior and not case.offline_degradation_declared:
            blocked.append("power_loss_semantics")
        else:
            check("POWER-LOSS", behavior in (None, "offline", "offline_invalid"),
                  "Observation must be invalid when VBUS is lost")
    status = "BLOCKED" if blocked else "FAIL" if violations else "PASS"
    code = "SBH-011-BLOCKED" if blocked else violations[0]["code"] if violations else None
    return {"ok": status == "PASS", "status": status, "code": code, "case_id": case.case_id,
            "board_ref": case.board_ref, "connector_ref": case.connector_ref, "source_rail": case.source_rail,
            "source_voltage_v": case.source_voltage_v, "path_drop_v": case.path_drop_v,
            "switch_drop_v": case.switch_drop_v, "effective_voltage_v": effective, "load_voltage_v": voltage,
            "load_name": load.name if load else case.load_name, "available_peak_current_ma": peak,
            "startup_current_ma": startup, "power_loss_behavior": behavior, "return_net": expected_return,
            "harness_return_net": actual_return, "driven_when_off": case.driven_when_off,
            "checks": checks, "blocked": blocked, "violations": violations}


def power_matrix() -> list[dict]:
    """Evaluate six profiles. The R6 counterexample uses J5 and Q1 from the frozen board."""
    pcb = parse_epcb2(_R6_PCB)
    parts = {part["ref"]: part for part in pcb["components"]}
    j5 = parts["J5"]["pin_nets"]
    q1 = parts["Q1"]["pin_nets"]
    legacy = CATALOG["mmwave_presence"]
    r6 = PowerCase(case_id="R6_PCB2_J5_VBAT_5V_RADAR", board_ref="PCB2", connector_ref="J5",
                   source_rail=j5["1"], source_voltage_v=(3.0, 4.2) if j5["1"] == "VBAT" else None,
                   load_name=legacy["name"], load_voltage_v=(4.5, 5.5) if legacy["voltage"] == "5V" else None,
                   available_peak_current_ma=500, startup_current_ma=200, steady_current_ma=legacy["power_ma"],
                   return_net=q1["3"], harness_return_net=j5["2"], supply_controlled=q1["2"] == "GND")
    radar = ExternalLoadContract.radar_rd_03l_v2()
    controlled = PowerCase(case_id="CONTROLLED_3V3_RD03L_V2", connector_ref=radar.connector.ref,
                           source_rail=radar.connector.supply_net, source_voltage_v=(3.2, 3.5),
                           path_drop_v=(0.0, 0.04), switch_drop_v=(0.0, 0.06),
                           available_peak_current_ma=250, return_net=radar.connector.return_net,
                           supply_controlled=True, load=radar)
    vbus = PowerCase(case_id="VBUS_5V_OFFLINE_DECLARED", source_rail="VBUS", source_voltage_v=(4.75, 5.25),
                     load_voltage_v=(4.5, 5.5), available_peak_current_ma=500, startup_current_ma=300,
                     return_net="GND", load_name="5V module", backfeed_protection_present=True,
                     power_loss_behavior="offline_invalid")
    cases = (
        (r6, "FAIL", "SBH-011-VOLTAGE-DOMAIN"),
        (controlled, "PASS", None),
        (vbus, "PASS", None),
        (replace(controlled, case_id="Q1_RADAR_RETURN_EXTERNAL_GND_BYPASS", harness_return_net=j5["4"]),
         "FAIL", "SBH-011-LOW-SIDE-BYPASS"),
        (replace(controlled, case_id="EXTERNAL_RADAR_BACKFEED", driven_when_off=("RADAR_RX",)),
         "FAIL", "SBH-011-BACKFEED"),
        (replace(controlled, case_id="EXTERNAL_LOAD_VOLTAGE_UNSPECIFIED", load=replace(radar, input_voltage_v=None)),
         "BLOCKED", "SBH-011-BLOCKED"),
    )
    rows = [dict(_audit_power(case), expected=expected, expected_code=code) for case, expected, code in cases]
    rows[0].update(pcb=_R6_PCB.relative_to(_ROOT).as_posix(), j5=j5, q1=q1, parse_errors=pcb["errors"],
                   contract="038 M0.2 legacy 5V profile, peak budgets are design assumptions")
    return rows


def power_qualification(case: PowerCase | Mapping | None = None, **kwargs: Any) -> dict:
    """Check a single power path, or qualify the matrix with no arguments."""
    if case is not None or kwargs:
        if isinstance(case, PowerCase):
            return _audit_power(replace(case, **kwargs) if kwargs else case)
        data = dict(case or {})
        data.update(kwargs)
        if isinstance(data.get("load"), Mapping):
            data["load"] = ExternalLoadContract(**data["load"])
        return _audit_power(PowerCase(**data))
    rows = power_matrix()
    errors = [r["case_id"] for r in rows if r["status"] != r["expected"] or r["code"] != r["expected_code"]]
    if (rows[0]["parse_errors"] or rows[0]["q1"] != {"1": "MMWAVE_PWR_GATE", "2": "GND", "3": "RADAR_RETURN"}
            or rows[0]["j5"] != {"1": "VBAT", "2": "RADAR_RETURN", "3": "RADAR_OUT", "4": "GND"}):
        errors.append("R6_NATIVE_BINDING")
    return {"ok": not errors, "status": "FAIL" if errors else "PASS", "matrix": rows, "matrix_size": len(rows),
            "violations": errors, "radar_profile": radar_profile()}
