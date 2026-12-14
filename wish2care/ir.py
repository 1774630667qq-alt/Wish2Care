"""Serializable multi-board CircuitGraph intermediate representation."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar, Iterable, TypeVar
import json
from .catalog import CATALOG


@dataclass
class NetClass:
    name: str = "DEFAULT"
    width_mm: float = 0.2
    clearance_mm: float = 0.2
    max_current_ma: float = 500.0


@dataclass
class AnalogWindowSpec:
    minimum_mv: float = 0.0
    maximum_mv: float = 2450.0
    adc: str = "ADC1"


@dataclass
class ComponentInstanceIR:
    ref: str
    catalog_id: str
    x_mm: float = 0.0
    y_mm: float = 0.0
    rotation_deg: float = 0.0
    side: str = "top"
    value: str | None = None
    locked: bool = False
    courtyard: list[tuple[float, float]] = field(default_factory=list)


@dataclass
class NetIR:
    name: str
    pins: list[str] = field(default_factory=list)
    net_class: NetClass = field(default_factory=NetClass)
    analog_window: AnalogWindowSpec | None = None


@dataclass
class FunctionalZoneIR:
    name: str
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 10.0
    height_mm: float = 10.0
    voltage: str = "3V3"


@dataclass
class TestPointSpec:
    name: str
    net: str
    x_mm: float
    y_mm: float
    expected_voltage: str = "3.3V"
    tolerance: str = "±5%"


@dataclass
class MechanicalHoleSpec:
    name: str
    x_mm: float
    y_mm: float
    diameter_mm: float = 3.2
    plated: bool = False


@dataclass
class KeepoutSpec:
    name: str
    polygon: list[tuple[float, float]] = field(default_factory=list)
    layers: list[str] = field(default_factory=lambda: ["top", "bottom"])
    reason: str = ""


@dataclass
class HarnessLinkSpec:
    name: str
    source_board: str
    target_board: str
    pins: list[str] = field(default_factory=list)
    keyed: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BoardIR:
    name: str
    width_mm: float = 60.0
    height_mm: float = 40.0
    components: list[ComponentInstanceIR] = field(default_factory=list)
    nets: list[NetIR] = field(default_factory=list)
    zones: list[FunctionalZoneIR] = field(default_factory=list)
    test_points: list[TestPointSpec] = field(default_factory=list)
    holes: list[MechanicalHoleSpec] = field(default_factory=list)
    keepouts: list[KeepoutSpec] = field(default_factory=list)


@dataclass
class PanelIR:
    name: str
    width_mm: float = 60.0
    height_mm: float = 45.0
    controls: list[str] = field(default_factory=list)


@dataclass
class FamilyDesignIR:
    name: str
    boards: list[BoardIR] = field(default_factory=list)
    panel: PanelIR | None = None
    harness_links: list[HarnessLinkSpec] = field(default_factory=list)
    schema: str = "wish2care.family-ir/v1"

    def to_dict(self) -> dict[str, Any]:
        return _encode(self)

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FamilyDesignIR":
        return _decode_family(data)

    @classmethod
    def from_json(cls, text: str) -> "FamilyDesignIR":
        return cls.from_dict(json.loads(text))


def _encode(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return {key: _encode(item) for key, item in asdict(value).items()}
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if isinstance(value, dict):
        return {key: _encode(item) for key, item in value.items()}
    return value


def _component(data: dict[str, Any]) -> ComponentInstanceIR:
    return ComponentInstanceIR(**{k: v for k, v in data.items() if k in {"ref", "catalog_id", "x_mm", "y_mm", "rotation_deg", "side", "value", "locked", "courtyard"}})


def _net(data: dict[str, Any]) -> NetIR:
    cls = NetClass(**data.get("net_class", {}))
    analog = data.get("analog_window")
    return NetIR(name=data["name"], pins=list(data.get("pins", [])), net_class=cls, analog_window=AnalogWindowSpec(**analog) if analog else None)


def _decode_family(data: dict[str, Any]) -> FamilyDesignIR:
    boards = []
    for raw in data.get("boards", []):
        boards.append(BoardIR(name=raw["name"], width_mm=raw.get("width_mm", 60), height_mm=raw.get("height_mm", 40),
            components=[_component(item) for item in raw.get("components", [])], nets=[_net(item) for item in raw.get("nets", [])],
            zones=[FunctionalZoneIR(**item) for item in raw.get("zones", [])], test_points=[TestPointSpec(**item) for item in raw.get("test_points", [])],
            holes=[MechanicalHoleSpec(**item) for item in raw.get("holes", [])], keepouts=[KeepoutSpec(**item) for item in raw.get("keepouts", [])]))
    panel_data = data.get("panel")
    panel = PanelIR(**panel_data) if panel_data else None
    links = [HarnessLinkSpec(**item) for item in data.get("harness_links", [])]
    return FamilyDesignIR(name=data.get("name", "CareMesh Pro"), boards=boards, panel=panel, harness_links=links, schema=data.get("schema", "wish2care.family-ir/v1"))


def validate_ir(family: FamilyDesignIR | dict[str, Any]) -> list[str]:
    """Return deterministic topology errors; an empty list means valid."""
    if isinstance(family, dict):
        family = FamilyDesignIR.from_dict(family)
    errors: list[str] = []
    board_names = {board.name for board in family.boards}
    if len(board_names) != len(family.boards):
        errors.append("duplicate board name")
    for board in family.boards:
        refs = [item.ref for item in board.components]
        if len(refs) != len(set(refs)):
            errors.append(f"{board.name}: duplicate component reference")
        if board.width_mm <= 0 or board.height_mm <= 0:
            errors.append(f"{board.name}: invalid outline")
        for item in board.components:
            if not (0 <= item.x_mm <= board.width_mm and 0 <= item.y_mm <= board.height_mm):
                errors.append(f"{board.name}:{item.ref}: component outside board")
        for hole in board.holes:
            if not (0 <= hole.x_mm <= board.width_mm and 0 <= hole.y_mm <= board.height_mm and hole.diameter_mm > 0): errors.append(f"{board.name}:{hole.name}: invalid mechanical hole")
        for point in board.test_points:
            if not (0 <= point.x_mm <= board.width_mm and 0 <= point.y_mm <= board.height_mm): errors.append(f"{board.name}:{point.name}: test point outside board")
        for keepout in board.keepouts:
            if len(keepout.polygon) < 3: errors.append(f"{board.name}:{keepout.name}: keepout needs three points")
        refset = set(refs)
        hole_names = {hole.name for hole in board.holes}
        for ref in refs:
            if ref in hole_names:
                errors.append(f"{board.name}:{ref}: component reference collides with mechanical hole")
        pin_map = {item.ref: CATALOG.get(item.catalog_id, {}).get("pin_roles", {}) for item in board.components}
        assigned_pins: dict[str, str] = {}
        pin_nets: dict[str, set[str]] = {}
        for net in board.nets:
            if len(net.pins) < 2:
                errors.append(f"{board.name}:{net.name}: net needs at least two pins")
            for pin in net.pins:
                if "." not in pin or pin.split(".", 1)[0] not in refset:
                    errors.append(f"{board.name}:{net.name}: unknown pin {pin}")
                    continue
                ref, number = pin.split(".", 1)
                if pin in assigned_pins:
                    errors.append(f"{board.name}: pin {pin} is assigned to both {assigned_pins[pin]} and {net.name}")
                else:
                    assigned_pins[pin] = net.name
                pin_nets.setdefault(ref, set()).add(net.name)
                declared = pin_map.get(ref, {})
                if declared and number not in declared:
                    errors.append(f"{board.name}:{net.name}: {pin} is absent from catalog pin roles")
        # Every physical component must participate in the graph.  Two-terminal
        # parts and MOSFETs are checked pin-by-pin so a one-sided placeholder
        # cannot pass the IR boundary.
        for item in board.components:
            roles = pin_map.get(item.ref, {})
            connected = {pin: ({assigned_pins[f"{item.ref}.{pin}"]} if f"{item.ref}.{pin}" in assigned_pins else set()) for pin in roles}
            if not any(connected.values()):
                errors.append(f"{board.name}:{item.ref}: unconnected component")
            if len(roles) == 2:
                if any(not nets for nets in connected.values()):
                    errors.append(f"{board.name}:{item.ref}: single-pin floating two-terminal")
                elif len({next(iter(nets)) for nets in connected.values()}) != 2:
                    errors.append(f"{board.name}:{item.ref}: two-terminal pins share one net")
            if board.name == "CareSentinel-Wet" and item.catalog_id == "temp_hum_sht30":
                # Plan B: 0x44 requires ADDR low. Neither unused pin may be strapped.
                expected = {"1": "I2C_SDA", "2": "GND", "3": None, "4": "I2C_SCL",
                            "5": "3V3", "6": None, "7": "GND", "8": "GND"}
                for number, required in expected.items():
                    if assigned_pins.get(f"{item.ref}.{number}") != required:
                        errors.append(f"{board.name}:{item.ref}.{number}: SHT30 {roles[number]} requires {required or 'NC'}")
            if item.catalog_id in {"pmos_ao3401a", "nmos_ao3400a", "nmos_2n7002"}:
                if any(not connected.get(pin) for pin in ("1", "2", "3")):
                    errors.append(f"{board.name}:{item.ref}: MOSFET pin floating")
                elif len({next(iter(connected[pin])) for pin in ("1", "2", "3")}) != 3:
                    errors.append(f"{board.name}:{item.ref}: MOSFET pins share one net")
        if any(net.name == "3V3" for net in board.nets):
            regulators = [item for item in board.components if item.catalog_id.startswith("ldo_")]
            if not regulators:
                errors.append(f"{board.name}: 3V3 rail has no LDO regulator")
            for regulator in regulators:
                roles = pin_map.get(regulator.ref, {})
                by_role = {role.upper(): assigned_pins.get(f"{regulator.ref}.{pin}", "")
                           for pin, role in roles.items()}
                if by_role.get("VOUT", by_role.get("OUT")) != "3V3":
                    errors.append(f"{board.name}:{regulator.ref}: LDO output is not on 3V3")
                if by_role.get("VIN", by_role.get("IN")) not in {"VSYS", "VBAT"}:
                    errors.append(f"{board.name}:{regulator.ref}: LDO input is not on VSYS/VBAT")
                if by_role.get("GND", by_role.get("VSS")) != "GND":
                    errors.append(f"{board.name}:{regulator.ref}: LDO ground is not on GND")
        power_rails = {"3V3", "VSYS", "VBUS", "VBUS_PROT", "VBAT"}
        exempt = {"cap", "tvs"}
        for item in board.components:
            roles = pin_map.get(item.ref, {})
            if len(roles) != 2 or item.catalog_id.startswith(("cap_", "tvs_")):
                continue
            connected = [({assigned_pins[f"{item.ref}.{pin}"]} if f"{item.ref}.{pin}" in assigned_pins else set()) for pin in roles]
            if len(connected) != 2:
                continue
            flat = [next(iter(nets), "") for nets in connected]
            if item.catalog_id != "conn_xh_2p" and ((flat[0] in power_rails and flat[1] in {"GND", "GND_RETURN"}) or
                    (flat[1] in power_rails and flat[0] in {"GND", "GND_RETURN"})):
                errors.append(f"{board.name}:{item.ref}: two-terminal power-to-ground short")
    for link in family.harness_links:
        if link.source_board not in board_names or link.target_board not in board_names:
            errors.append(f"{link.name}: unknown board endpoint")
    return errors

