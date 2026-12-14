"""Pin-level CareMesh Pro family contract with real package envelopes."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from ..catalog import CATALOG
from ..ir import (BoardIR, ComponentInstanceIR, FunctionalZoneIR,
                  KeepoutSpec, MechanicalHoleSpec, NetIR)


class Circuit:
    """Declare each part together with its pad-to-net mapping, in symbol pin order."""

    def __init__(self, name, width, height):
        holes = [MechanicalHoleSpec(f"MH{i}", x, y) for i, (x, y) in enumerate(
            ((3, 3), (width - 3, 3), (width - 3, height - 3), (3, height - 3)), 1)]
        # 033 §6: same 18 × 7.5 mm antenna pocket on all three boards.
        # Intent only; PCB audits compare this polygon to actual native records.
        x0, x1, y0, y1 = width - 27, width - 9, height - 8, height - 0.5
        keepout = KeepoutSpec("RF_ANTENNA_KEEP_OUT", [(x0, y0), (x1, y0),
                              (x1, y1), (x0, y1)], reason="ESP32 antenna")
        self.board = BoardIR(name, width, height, holes=holes, keepouts=[keepout])
        self.groups = defaultdict(list)
        self.counts = Counter()
        self.connections = defaultdict(list)

    def add(self, prefix, part, *ordered_nets, pins=None):
        self.counts[prefix] += 1
        ref = f"{prefix}{self.counts[prefix]}"
        record = CATALOG[part]
        w, h = record["body_width_mm"] / 2, record["body_height_mm"] / 2
        index = len(self.board.components)
        x = 5 + index % 5 * (self.board.width_mm - 10) / 5
        y = min(self.board.height_mm - 3, 5 + index // 5 * 4)
        self.board.components.append(ComponentInstanceIR(ref, part, x, y,
            courtyard=[(-w, -h), (w, -h), (w, h), (-w, h)]))
        mapping = pins if pins is not None else dict(enumerate(ordered_nets, 1))
        for pin, net in mapping.items():
            if net is not None:
                self.connections[net].append(f"{ref}.{pin}")

    def resistor(self, value, first, second):
        self.add("R", f"res_{value}_basic", first, second)

    def cap(self, value, rail):
        self.add("C", f"cap_{value}_basic", rail, "GND")

    def led(self, color, gpio):
        anode = gpio + "_ANODE"
        self.resistor("330", gpio, anode)
        self.add("LED", f"led_{color}_0603", anode, "GND")

    def low_side_load(self, part, gpio, drain):
        self.add("BZ" if part.startswith("buzzer") else "J", part, "3V3", drain)
        self.add("Q", "nmos_ao3400a", gpio, "GND", drain)
        self.resistor("100k", gpio, "GND")
        self.add("D", "diode_1n4148w", "3V3", drain)

    def finish(self, zones, points):
        self.board.nets = [NetIR(name, pins) for name, pins in self.connections.items()]
        self.board.zones = zones
        self.board.test_points = points
        return self.board


    def append_block(self, name, builder, *args):
        start = len(self.board.components)
        builder(self, *args)
        self.groups[name].extend(self.board.components[start:])

    def view(self, name, title, zone, **constraints):
        """Project the board's actual pins; expose one-pin cross-block nets as ports."""
        components = self.groups[name]
        if not components:
            raise ValueError(f"{self.board.name} has no {name} block")
        refs = {item.ref for item in components}
        nets, ports = [], {}
        for net, pins in self.connections.items():
            inside = [pin for pin in pins if pin.split(".", 1)[0] in refs]
            if len(inside) > 1:
                nets.append(NetIR(net, inside))
            if inside and len(inside) != len(pins):
                ports[net] = inside
        return SubcircuitIR(title, components, nets, [zone],
                            dict(board=self.board.name, ports=ports, **constraints))


@dataclass
class SubcircuitIR:
    name: str
    components: list[ComponentInstanceIR] = field(default_factory=list)
    nets: list[NetIR] = field(default_factory=list)
    zones: list[FunctionalZoneIR] = field(default_factory=list)
    constraints: dict[str, Any] = field(default_factory=dict)

    def __getitem__(self, key: str):
        return getattr(self, key)

    def to_dict(self):
        return {"name": self.name, "components": [item.__dict__ for item in self.components], "nets": [item.__dict__ for item in self.nets], "zones": [item.__dict__ for item in self.zones], "constraints": self.constraints}
