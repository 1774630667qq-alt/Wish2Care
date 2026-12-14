"""R6 offline page layout, in EasyEDA 0.01-inch grid units.

The input is one complete 034 page with its project-local symbols. Compute a
new drawing in memory. Keep component identity, attributes, pin mappings and
all intra-zone direct connections. The caller owns persistence and native DRC.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from .native_schematic import _json, _native_docs, _pin_index
from .schematic_labels import _box, _field_index, _Index, _options, _symbols, _text_width
from tools.eda_boundary.schematic_certificate import conductor_map, grid
from tools.eda_boundary.verify_schematic_geometry import scan_page


# Each card is a closed contour, a caption, a note and rigid translations
# of independent signal islands. The audit checks the resulting conductor
# graph, so a stray pin or an uncut cross-card edge rejects the drawing.
ZONES = {
    "P1_Power_ZeroReset_UPS": [
        ((65, 495, 680, 770), "USB-C", "5 V SELV  /  CC1 + CC2  /  TVS",
         [("J1", -20, 55), ("R1 R2", -10, 30), ("D1 F1", -35, 15)]),
        ((270, 225, 680, 485), "TP4056", "Li-ion  /  PROG",
         [("U1 R7 J2", 5, -10)]),
        ((690, 225, 1105, 770), "POWER PATH", "OR-ing  /  3.3 V LDO",
         [("D2 Q1 R3 R4", 0, 40), ("U2 C1 C2 C3", 40, -5)]),
        ((65, 225, 260, 485), "VBUS", "15k + 10k",
         [("R5 R6", -55, -10)]),
    ],
    "P2_ESP32_Core_Debug": [
        ((325, 225, 835, 770), "ESP32-WROOM-32U", "3.3 V  /  IPEX",
         [("U3", 30, -20)]),
        ((845, 225, 1105, 770), "RESET + ACK", "Active low",
         [("R8 C4", 740, -170), ("R9 C5 SW1", 15, 5)]),
        ((65, 225, 315, 770), "UART0 + BAT", "100k + 100k",
         [("J3", -755, 270), ("R10 R11 R12", 0, 0)]),
    ],
    "P3_DualRange_CT_And_EOLR_AFE": [
        ((65, 485, 610, 770), "CT INPUT", "SCT-013  /  1.32 V reference",
         [("J5 R14 R15 R16 C7", -30, 15)]),
        ((620, 225, 1105, 770), "MCP6002", "Dual range  /  50 Hz",
         [("U5 C8 C9 C10 R17 R18 R19 R20", 15, 5)]),
        ((65, 225, 610, 475), "EOLR", "2 channels  /  4 states",
         [("J6", 0, -5), ("R21 R22 R23 R24", 0, -10)]),
    ],
    "P4_RS485_I2C_Actuators": [
        ((65, 535, 712, 770), "RS-485", "SP3485  /  120 Ω",
         [("U4 C6 J4 R13", -15, 20)]),
        ((722, 535, 1105, 770), "I2C", "3.3 V  /  4.7k",
         [("J7 R25 R26", 30, 5)]),
        ((65, 225, 785, 525), "DRIVERS", "Low side",
         [("BZ1 Q2 R27 D3 J8 Q3 R28 D4", -5, -10)]),
        ((795, 225, 1105, 525), "STATUS", "Green  /  Red",
         [("R29 LED1 R30 LED2", 20, 0)]),
    ],
    "P1_Battery_LDO_ESP32": [
        ((65, 225, 390, 770), "CELL + LDO", "3.3 V  /  BAT_ADC",
         [("J1 U1", -25, 10), ("C1 C2", -350, -145), ("R3", -145, -180), ("R4 R5", -590, -55)]),
        ((400, 225, 815, 770), "ESP32-WROOM-32U", "EN  /  3.3 V",
         [("R1 C3", -280, -15), ("U2", 50, -25)]),
        ((825, 225, 1105, 770), "TEST + UART0", "Status LED",
         [("R2 C4 SW1", 745, 85), ("J2", -5, -75), ("R13 LED1", 45, 65)]),
    ],
    "P2_SHT30_Water_Door_Radar": [
        ((65, 520, 715, 770), "SHT30", "0x44  /  ADDR = GND  /  ALERT + nRESET NC",
         [("U3 C5 R6 R7", 0, 5)]),
        ((725, 225, 1105, 770), "DOOR + WATER", "RTC  /  ADC",
         [("J3 R8 J4 R9", 0, 0)]),
        ((65, 225, 715, 510), "RADAR", "24 GHz  /  Power gate",
         [("J5 Q1 R10 R11 R12", -10, -10)]),
    ],
    "P1_USB_UPS_LDO": [
        ((65, 225, 450, 770), "USB-C", "5 V SELV  /  CC1 + CC2",
         [("J1 R1 R2", 5, -80)]),
        ((460, 225, 840, 770), "POWER PATH", "Li-ion  /  3.3 V LDO",
         [("D1 Q1 R3 R4", 10, 30), ("J2 U1", 370, 40), ("C1 C2 C3", 20, -120)]),
        ((850, 225, 1105, 770), "VBUS + BAT", "ADC",
         [("R5 R6", 10, 20), ("R10 R11", -5, -10), ("R9", 305, 110)]),
    ],
    "P2_ESP32_RS485": [
        ((65, 425, 1105, 770), "MCU + DEBUG", "UART0",
         [("U2", 0, 95), ("R7 C4", 0, 15), ("J3", 0, -15)]),
        ((65, 225, 1105, 415), "RS-485", "SP3485  /  120 Ω",
         [("U3 C6", 0, -45), ("J4", 0, -55), ("R12", -200, -20)]),
    ],
    "P3_Warble_Vib_QuadLED_ACK": [
        ((65, 425, 360, 770), "ACK", "Active low",
         [("SW1 R8 C5", -15, 0)]),
        ((370, 425, 1105, 770), "DRIVERS", "Buzzer  /  Vibration",
         [("BZ1 Q2 R13 D2 J5 Q3 R14 D3", 0, 0)]),
        ((65, 225, 1105, 415), "STATUS", "R / G / A / W",
         [("R15 LED1 R16 LED2 R17 LED3 R18 LED4", 0, -10)]),
    ],
}


def _require(test, why):
    if not test:
        raise ValueError(why)


def _segment(v):
    return (v["startX"], v["startY"]), (v["endX"], v["endY"])


def _move(v, dx, dy):
    for k in ("x", "startX", "endX"):
        if v.get(k) is not None:
            v[k] += dx
    for k in ("y", "startY", "endY"):
        if v.get(k) is not None:
            v[k] += dy


class _Page:
    def __init__(self, path):
        self.path = path
        self.docs = _native_docs(path)
        (self.uid, self.main), = [(uid, doc) for (kind, uid), doc in self.docs.items()
                                  if kind == "SCH_PAGE"]
        self.name = self.main["META", "META"][1]["title"]
        self.zones = ZONES[self.name]
        self.serial = max(h.get("ticket", 0) for h, v in self.main.values())
        self.pos = {}
        self.area = {}
        for rect, title, note, sets in self.zones:
            for refs, dx, dy in sets:
                for ref in refs.split():
                    _require(ref not in self.pos, "duplicate card designator")
                    self.pos[ref] = dx, dy
                    self.area[ref] = rect
        self.index()
        _require(self.pos.keys() == self.refs.keys(), "zone allocation differs from devices")

    def index(self):
        self.rows = list(self.main.values())
        self.fields, self.attr_ids, self.raw = _field_index(self.rows)
        self.objs = {k: v for (typ, k), (_, v) in self.main.items() if typ == "COMPONENT"}
        self.refs = {self.fields[k]["Designator"]: k for k in self.objs if "Designator" in self.fields[k]}

    def add(self, kind, row):
        self.serial += 1
        uid = sha256(f"R6/{self.uid}/{self.serial}/{kind}".encode()).hexdigest()[:16]
        _require((kind, uid) not in self.main, "duplicate geometry identifier")
        self.main[kind, uid] = (dict(type=kind, id=uid, ticket=self.serial), row)
        return uid

    def cut(self, net, a, b, *new):
        """Replace one unbranched edge. An absent/different edge is fatal."""
        (key, wire), = [(k, v["lineGroup"]) for k, (_, v) in self.main.items()
                        if k[0] == "LINE" and _segment(v) == (a, b)
                        and self.fields[v["lineGroup"]]["NET"] == net]
        h, v = self.main.pop(key)
        if new:
            for index, (start, end) in enumerate(zip(new, new[1:])):
                list(grid(start, end))
                row = dict(v, startX=start[0], startY=start[1], endX=end[0], endY=end[1])
                if not index:
                    self.main[key] = h, row
                else:
                    self.add("LINE", row)
        if not any(item.get("lineGroup") == wire for _, item in self.main.values()):
            self.drop("WIRE", wire)

    def drop(self, kind, uid):
        self.main.pop((kind, uid))
        for (owner, key), ident in self.attr_ids.items():
            if owner == uid:
                self.main.pop(("ATTR", ident))

    def copy_marker(self, net, at, xy, *, new_net=None):
        uid, = [u for u, c in self.objs.items() if (c["x"], c["y"]) == at
                and self.fields[u].get("Name") == net and "Designator" not in self.fields[u]]
        dx, dy = xy[0]-at[0], xy[1]-at[1]
        comp = deepcopy(self.objs[uid])
        _move(comp, dx, dy)
        comp["zIndex"] = self.serial + 1
        new = self.add("COMPONENT", comp)
        for key in self.fields[uid]:
            row = dict(self.raw[self.attr_ids[uid, key]], parentId=new)
            _move(row, dx, dy)
            if new_net and key == "Name":
                row["value"] = new_net
            self.add("ATTR", row)
        return new

    def prepare(self):
        """Replace five long inter-card links with paired native terminals."""
        for uid, v in self.objs.items():
            fields = self.fields[uid]
            net = fields.get("Name") or ""
            if "Designator" not in fields and net.endswith("_ANODE"):
                x, y = v["x"], v["y"]
                self.cut(net, (x, y-15), (x, y))
                self.drop("COMPONENT", uid)
        if self.name == "P1_Power_ZeroReset_UPS":
            self.cut("VBUS_PROT", (330,440), (175,440))
            self.copy_marker("VBUS_PROT", (170,440), (330,440))
            self.cut("GND", (735,370), (635,370))
            self.cut("GND", (750,370), (735,370), (750,370), (710,370))
            self.cut("GND", (635,370), (635,315))
            self.copy_marker("GND", (635,310), (710,370))
        elif self.name == "P1_USB_UPS_LDO":
            self.cut("GND", (740,325), (740,475))
            self.cut("GND", (740,475), (725,475))
            self.cut("GND", (740,325), (740,310))
            self.cut("GND", (740,310), (620,310))
            self.cut("GND", (620,310), (620,380))
            self.copy_marker("GND", (515,375), (725,475))
            self.copy_marker("GND", (515,375), (740,325))
            # Set C3 alongside C1/C2 with its own 3V3 flag, common ground.
            self.cut("GND", (515,280), (515,265), (720,395), (720,380))
            self.cut("GND", (515,265), (500,265))
            self.cut("GND", (500,265), (500,380))
            self.cut("GND", (500,380), (510,380), (720,380), (620,380))
            self.cut("3V3", (515,320), (515,335), (720,435), (720,450))
            self.shift(self.refs["C3"], 205, 115)
            cap, = [u for u,c in self.objs.items() if (c["x"],c["y"]) == (515,335)]
            self.shift(cap, 205, 115)
        elif self.name == "P2_ESP32_RS485":
            self.cut("GND", (145,320), (125,320))
            self.cut("GND", (125,320), (125,445))
            self.cut("GND", (125,445), (185,445))
            self.copy_marker("GND", (185,440), (145,320))
            self.cut("RS485_RX", (655,470), (655,460))
            self.cut("RS485_RX", (655,460), (770,460))
            self.cut("RS485_RX", (770,460), (770,390), (770,390), (770,415))
            # U3 RO drives the MCU receiver. Copy audited project-local IN
            # and OUT symbols with the same world-facing pin orientation.
            self.copy_marker("RS485_TX", (675,510), (770,415), new_net="RS485_RX")
            new = self.copy_marker("RXD0", (675,530), (675,470), new_net="RS485_RX")
            old, = [u for u, c in self.objs.items() if (c["x"], c["y"]) == (675,470)]
            self.drop("COMPONENT", old)
            port = self.main["COMPONENT", new][1]
            _require(port["rotation"] == 180, "unexpected RX pin direction")
        self.index()

    def shift(self, uid, dx, dy):
        _move(self.objs[uid], dx, dy)
        for key in self.fields[uid]:
            _move(self.raw[self.attr_ids[uid, key]], dx, dy)

    def targets(self):
        roots, groups, labels, _ = conductor_map(self.rows)
        owners = defaultdict(set)
        for ref, uid in self.refs.items():
            obj = self.objs[uid]
            for _, _, v in _pin_index(self.docs, self.attributes, uid, obj["partId"]):
                dx, dy = v["x"], v["y"]
                for _ in range(int(obj["rotation"]) // 90):
                    dx, dy = -dy, dx
                xy = obj["x"] + dx, obj["y"] + dy
                if xy in roots:
                    owners[roots[xy]].add(ref)
        return roots, groups, labels, owners

    def translate(self):
        self.attributes = {uid: {k: self.raw[self.attr_ids[uid,k]] for k in f}
                           for uid,f in self.fields.items()}
        roots, groups, labels, owners = self.targets()
        shifts = {}
        for root, members in groups.items():
            targets = {self.pos[ref] for ref in owners[root]}
            _require(len(targets) == 1, f"{self.name} {root} {owners[root]}: ambiguous translation")
            for wire in members:
                shifts[wire] = next(iter(targets))
        for uid, v in self.objs.items():
            f = self.fields[uid]
            if "Company" in f:
                continue
            if "Designator" in f:
                dx, dy = self.pos[f["Designator"]]
            else:
                dx, dy = shifts[groups[roots[v["x"], v["y"]]][0]]
            self.shift(uid, dx, dy)
        for h, v in self.rows:
            if h["type"] == "LINE":
                _move(v, *shifts[v["lineGroup"]])
        if self.name == "P2_ESP32_Core_Debug":
            # Shorten only the horizontal terminal stubs. At the 20-unit
            # fan-out pitch, long names fit in the outer margin of each port.
            for uid, marker in self.objs.items():
                if "Designator" in self.fields[uid] or marker["x"] not in (425, 735):
                    continue
                xy = marker["x"], marker["y"]
                segment, = [row for h, row in self.rows
                            if h["type"] == "LINE" and _segment(row)[1] == xy]
                dx = 35 if marker["x"] == 425 else -35
                _require(segment["startY"] == xy[1] and
                         (segment["startX"] - xy[0]) * dx > dx * dx,
                         "unexpected MCU fan-out")
                segment["endX"] += dx
                self.shift(uid, dx, 0)
        self.index()

    def graphics(self):
        """Keep exactly one explicit, horizontal label per conductor island."""
        fixed = _Index()
        bounds = _symbols(self.path, self.objs, self.fields)
        for uid, box in bounds.items():
            fixed.add(box, uid)
        roots, groups, labels, owners = self.targets()
        wire_boxes = defaultdict(list)
        markers = defaultdict(list)
        for uid, c in self.objs.items():
            f = self.fields[uid]
            if "Company" not in f and "Designator" not in f:
                markers[roots[c["x"], c["y"]]].append(uid)
        for h, v in self.rows:
            if h["type"] == "LINE":
                box = _box(_segment(v), 1.6)
                fixed.add(box, h["id"])
                wire_boxes[v["lineGroup"]].append(box)
        self.frames(fixed)
        jobs = {}
        for ref, uid in self.refs.items():
            f = self.fields[uid]
            for key in f:
                ident = self.attr_ids[uid, key]
                if not self.raw[ident].get("valueVisible"):
                    continue
                label = f[key]
                if label.startswith("={") and label.endswith("}"):
                    label = f[label[2:-1]]
                role = "Designator" if key == "Designator" else "Name"
                jobs[ident] = (label, 8 if role == "Designator" else 7,
                               [bounds[uid]], role, self.area[ref])
        for root, members in groups.items():
            area, = {self.area[ref] for ref in owners[root]}
            seeds = [bounds[uid] for uid in markers[root]]
            seeds.extend(box for w in members for box in wire_boxes[w])
            survivor = next((w for w in members if self.raw[labels[w][0]].get("valueVisible")), members[0])
            key, net = labels[survivor]
            jobs[key] = (net, 7, seeds, "NET", area)
            # Native hidden NETs with null coordinates can be painted over a
            # component. Keep the individual LINEs and use a single named WIRE.
            for h, v in self.rows:
                if h["type"] == "LINE" and v["lineGroup"] in members:
                    v["lineGroup"] = survivor
            for wire in members:
                if wire != survivor:
                    self.drop("WIRE", wire)
        for key, (x, y) in _place(fixed, jobs):
            text, size, seeds, kind, area = jobs[key]
            self.raw[key].update(x=x, y=y, rotation=0, fontSize=size, fontFamily="Arial",
                                 fontWeight=kind == "Designator", keyVisible=False,
                                 valueVisible=True, align="CENTER_MIDDLE",
                                 color={"Designator": "#16324F", "Name": "#38556C", "NET": "#235983"}[kind])
        self.index()
        conductor_map(self.rows)

    def frames(self, fixed):
        rect, = [v for h, v in self.rows if h["type"] == "RECT"]
        texts = {v["fontSize"]: v for h,v in self.rows if h["type"] == "TEXT" and v.get("y")==750}
        for key, (_, v) in list(self.main.items()):
            if key[0] == "RECT" or (key[0] == "TEXT" and v["y"] == 750):
                self.main.pop(key)
        for box, title, note, sets in self.zones:
            l, b, r, t = box
            self.add("RECT", dict(rect, dotX1=l, dotY1=b, dotX2=r, dotY2=t))
            # Find a free baseline near the top-left, falling back to unused
            # white space over the rails on compact cards.
            for text, size in ((title, 13), (note, 9)):
                width = _text_width(text, size)
                def options():
                    for dy in (12, 30, 48, 66, 84):
                        for x in range(l+14, r-width-8, 4):
                            y = t-dy
                            space = x-3, y-size-3, x+width+3, y+2
                            if _free(fixed, space):
                                yield x, y, space
                choice = next(options(), None)
                _require(choice, f"no whitespace for {text}")
                x, y, space = choice
                fixed.add(space, text)
                self.add("TEXT", dict(texts[size], x=x, y=y, value=text))

    def encode(self):
        # Same shared drawing frame in every sheet. Keep the dynamic project
        # and page formulas so tab names and subsequent renames still work.
        cells = [c for doc in self.docs.values() for h,v in doc.values() if h["type"] == "TABLE"
                 for c in v["tableCell"] if c["value"] == "={@Page Name}"]
        cell, = cells
        cell["fontStyle"]["fontSize"] = 11
        return "".join(_json(h) + "||" + _json(v) + "|\n"
                       for doc in self.docs.values() for h,v in doc.values()).encode("utf8")


def _free(index, rect):
    l,b,r,t = rect
    return not any(l < right and left < r and b < top and bottom < t
                   for cell in index.bins(rect)
                   for (left,bottom,right,top),_ in index.cells.get(cell, ()))


def _place(fixed, jobs):
    pools = {}
    for uid, (text, size, seeds, kind, (l,b,r,t)) in jobs.items():
        pool = _options(fixed, text, size, seeds, kind, 0)
        pools[uid] = [p for p in pool if p[3][0] >= l+6 and p[3][1] >= b+6
                      and p[3][2] <= r-6 and p[3][3] <= t-6]
    for key in sorted(jobs, key=lambda k: (len(pools[k]), -len(jobs[k][0]), k)):
        entry = next((p for p in pools[key] if _free(fixed, p[3])), None)
        _require(entry, f"no free space for {jobs[key][0]} {key}")
        _, x, y, box, _, _ = entry
        fixed.add(box, key)
        yield key, (x, y)


def polish(path: Path) -> bytes:
    """Return an R6 page with no side effects. Reject malformed R5 inputs."""
    path = Path(path)
    page = _Page(path)
    if sum(h["type"] == "RECT" for h,v in page.rows) == len(page.zones):
        _require(not scan_page(path, require_r6=True)["errors"], "invalid pre-existing R6 page")
        return path.read_bytes()
    original = scan_page(path)
    _require(not original["errors"], "invalid R5 geometry")
    page.prepare()
    page.translate()
    page.graphics()
    return page.encode()

