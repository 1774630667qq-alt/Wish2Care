"""Compile actual board-local EasyEDA symbols into page-local connectivity.

Input is a known complete source archive, not an already-split single sheet.
No editor API or external library is used here. This checks coordinates and
connectivity, not native DRC; an independent editor pass is still mandatory.
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path

from tools.eda_boundary.native_records import parse_record
from wish2care.catalog import CATALOG
from wish2care.families.care_mesh_pro import build_care_mesh_pro

DIRECTION = {0: (-1, 0), 90: (0, -1), 180: (1, 0), 270: (0, 1)}
POWER = {"VBUS", "VBAT", "3V3", "VSYS", "VBUS_PROT"}
NOTES = (
    ("USB-C / UPS", "5 V SELV · CC1 / CC2 · 3V3 LDO"),
    ("MCU / DEBUG", "ESP32 · BAT_ADC 100k / 100k"),
    ("CT / EOLR", "50 Hz · 20 ms · 3 stable samples"),
    ("FIELD BUS / OUTPUTS", "RS-485 · I2C · LOW SIDE"),
    ("POWER / MCU", "VBAT · LDO · 3V3"),
    ("WET SENSORS", "SHT30 0x44 · ADDR = GND · ALERT / nRESET NC"),
    ("USB / UPS", "VBUS · VBAT · 3V3"),
    ("MCU / WIRED LINK", "RS-485 · A / B / GND"),
    ("ACK / SIGNALS", "ACTIVE LOW · PWM 0..1000"),
)


def _json(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _native_docs(path):
    docs = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        header, body = parse_record(line)
        kind = header["type"]
        if kind == "DOCHEAD":
            current = kind_key = (body["docType"], body["uuid"])
            if kind_key in docs:
                raise ValueError(f"duplicate document in {path.name}")
            docs[current] = {}
        key = (kind, header.get("id"))
        if body is None:
            docs[current].pop(key, None)
        else:
            docs[current][key] = (header, body)
    return docs


def _attributes(doc):
    attrs = defaultdict(dict)
    for (kind, _), (_, row) in doc.items():
        if kind == "ATTR":
            attrs[row["parentId"]][row["key"]] = row
    return attrs


def _rotate(x, y, angle):
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[angle]


def _pin_index(source, attrs, component_id, part):
    uid = attrs[component_id]["Symbol"]["value"]
    symbol = source["SYMBOL", uid]
    pin_attrs = _attributes(symbol)
    return [(identifier, str(pin_attrs[identifier]["Pin Number"]["value"]), pin)
            for (kind, identifier), (_, pin) in symbol.items()
            if kind == "PIN" and pin["partId"] == part]


def _points(path):
    for (x, y), (xx, yy) in zip(path, path[1:]):
        if x != xx and y != yy:
            raise ValueError("non-orthogonal line")
        n = max(abs(xx - x), abs(yy - y))
        if n % 5:
            raise ValueError("off-grid wire")
        dx, dy = (xx > x) - (xx < x), (yy > y) - (yy < y)
        for step in range(0, n + 1, 5):
            yield x + dx * step, y + dy * step


def _routes(a, b):
    x, y = a
    xx, yy = b
    yield [a, (xx, y), b]
    yield [a, (x, yy), b]
    for offset in (0, 10, -10, 20, -20, 40, -40):
        xx1 = round((x + xx) / 10) * 5 + offset
        yy1 = round((y + yy) / 10) * 5 + offset
        yield [a, (xx1, y), (xx1, yy), b]
        yield [a, (x, yy1), (xx, yy1), b]


class NativePage:
    def __init__(self, source, header, meta, page, profile, board, pos, vertical):
        self.board = board
        self.page = page
        self.pos = pos
        self.vertical = vertical
        self.rows = []
        self.ticket = 50000
        self.source = source
        self.pins = {}
        self.obstacles = set()
        self.used = {}
        self.links = []
        self.profile = profile
        active = next(d for (kind, _), d in source.items() if kind == "SCH_PAGE")
        self.components = {key: v for (k, key), (_, v) in active.items() if k == "COMPONENT"}
        self.attrs = _attributes(active)
        self.refs = {value["Designator"]["value"]: ident for ident, value in self.attrs.items()
                     if "Designator" in value and ident in self.components}
        if set(self.refs) != {component.ref for component in board.components}:
            raise ValueError(f"{board.name}: a complete board-local source page is required")
        self.nets = {endpoint: net.name for net in board.nets for endpoint in net.pins}
        self.by_ref = {component.ref: component.catalog_id for component in board.components}
        self.rows.extend([header, meta])
        self.emit("CANVAS", {"originX": 0, "originY": 0, "snapXSize": 5, "snapYSize": 5,
                             "yAxisDirection": "up"}, "CANVAS")
        self.draw_frame(meta[1])

    def emit(self, kind, body, ident=None):
        self.ticket += 1
        if not ident:
            ident = hashlib.sha256(f"{self.page.name}:{self.ticket}:{kind}".encode()).hexdigest()[:16]
        self.rows.append(({"type": kind, "ticket": self.ticket, "id": ident}, body))
        return ident

    def draw_frame(self, meta):
        frame = next(i for i in self.components if "Company" in self.attrs[i])
        self.emit("COMPONENT", self.components[frame], frame)
        values = {"@Project Name": "Wish2Care · CareMesh Pro v2.0", "Version": "V2.0",
                  "Company": "Wish2Care Open Hardware", "@Board Name": self.board.name,
                  "@Schematic Name": self.profile["schematics"][meta["schematic"]]["name"],
                  "@Page Name": self.page.name, "@Page No": str(meta["zIndex"]),
                  "@Page Count": str(sum(1 for v in self.profile["sheets"].values()
                                         if v["schematic_uuid"] == meta["schematic"]))}
        for key, row in self.attrs[frame].items():
            self.emit("ATTR", {**row, "value": values.get(key, row.get("value"))})

    def component(self, ref):
        ident = self.refs[ref]
        expected = CATALOG[self.by_ref[ref]]["lcsc_id"]
        source_id = ident
        if self.attrs[ident]["Supplier Part"]["value"] != expected:
            # Use an existing native part with *exactly* the intended part number;
            # never relabel a 10k body as 100k or clone a different board's IC.
            source_id = next(i for i in self.refs.values()
                             if self.attrs[i]["Supplier Part"]["value"] == expected)
        old = self.components[source_id]
        x, y = self.pos[ref]
        angle = 270 if ref.startswith("C") or ref in self.vertical else 0
        self.emit("COMPONENT", {**old, "x": x, "y": y, "rotation": angle}, ident)
        pins = _pin_index(self.source, self.attrs, source_id, old["partId"])
        for key, attr in self.attrs[source_id].items():
            row = dict(attr, parentId=ident)
            if key in ("Designator", "Unique ID"):
                row["value"] = self.attrs[ident][key]["value"]
            if isinstance(attr.get("x"), (int, float)):
                row.update(x=x + attr["x"] - old["x"], y=y + attr["y"] - old["y"])
            if angle and key in {"Designator", "Name"}:
                row.update(x=x + 13, y=y + (10 if key == "Designator" else -8), rotation=0)
            if key == "Name":
                # Keep the original manufacturer and supplier part records
                # intact. Show the value rather than a long resistor MPN.
                value = self.attrs[source_id].get("Value", {}).get("value")
                if value:
                    row["value"] = value
            self.emit("ATTR", row)
        coords = []
        for pin_id, number, pin in pins:
            dx, dy = _rotate(pin["x"], pin["y"], angle)
            p = (x + dx, y + dy)
            coords.append(p)
            role = f"{ref}.{number}"
            net = self.nets.get(role)
            key = ident + "-" + pin_id
            nc = self.attrs[source_id + "-" + pin_id]["NO_CONNECT"]
            self.emit("ATTR", {**nc, "x": p[0], "y": p[1], "parentId": key,
                               "value": "no" if net else "yes"})
            if p in self.pins:
                raise ValueError(f"{self.page.name} duplicate pin anchor {p}")
            self.pins[p] = (role, net, (pin["rotation"] + angle) % 360)
            self.used[p] = net
        xs, ys = zip(*coords)
        for xx in range(min(min(xs) + 5, x - 10), max(max(xs), x + 15), 5):
            for yy in range(min(min(ys) + 5, y - 10), max(max(ys), y + 15), 5):
                self.obstacles.add((xx, yy))

    def wire(self, path, net):
        clean = [v for n, v in enumerate(path) if not n or path[n - 1] != v]
        if len(clean) < 2:
            raise ValueError("zero length wire")
        group = self.emit("WIRE", {"zIndex": self.ticket})
        for (x, y), (xx, yy) in zip(clean, clean[1:]):
            self.emit("LINE", {"fillColor": None, "fillStyle": None, "strokeColor": "#16324F",
                               "strokeStyle": "SOLID", "strokeWidth": 1.5,
                               "startX": x, "startY": y, "endX": xx, "endY": yy, "lineGroup": group,
                               "yAxisDirection": "up"})
        self.emit("ATTR", {"parentId": group, "key": "NET", "value": net,
                           "keyVisible": False, "valueVisible": False, "x": clean[0][0],
                           "y": clean[0][1], "rotation": 0, "zIndex": self.ticket,
                           "yAxisDirection": "up"})
        for point in _points(clean):
            if point in self.used and self.used[point] != net:
                raise ValueError(f"{self.page.name} conflicting pin or wire: {point} {self.used[point]} / {net}")
            self.used[point] = net

    def marker(self, p, net, orientation):
        template_name = "GND" if net == "GND" else "3V3" if net in POWER else "VBAT"
        is_power = template_name != "VBAT"
        angle = 0 if is_power else orientation
        matches = [i for i, v in self.components.items()
                   if self.attrs[i].get("Name", {}).get("value") == template_name
                   and "Designator" not in self.attrs[i]]
        source_id = next((i for i in matches if self.components[i]["rotation"] == angle), matches[0])
        old = self.components[source_id]
        x, y = p
        ident = self.emit("COMPONENT", {**old, "x": x, "y": y, "rotation": angle,
                                         "isMirror": False, "zIndex": self.ticket})
        for key, attr in self.attrs[source_id].items():
            row = dict(attr, parentId=ident)
            if key in ("Name", "Global Net Name"):
                row["value"] = net
            if isinstance(row.get("x"), (float, int)):
                dx, dy = _rotate(row["x"] - old["x"], row["y"] - old["y"],
                                 (angle - old["rotation"]) % 360)
                row.update(x=x + dx, y=y + dy, rotation=0 if angle in (0, 180) else 90)
            self.emit("ATTR", row)

    def connect(self):
        groups = defaultdict(list)
        for point, (role, net, direction) in self.pins.items():
            if net is None:
                continue
            dx, dy = DIRECTION[direction]
            distance = 15 if len(role) < 5 else 20
            end = point[0] + dx * distance, point[1] + dy * distance
            self.wire([point, end], net)
            groups[net].append((end, role, (direction + 180) % 360))
        for net, sites in groups.items():
            parent = list(range(len(sites)))

            def find(i):
                while parent[i] != i:
                    i = parent[i]
                return i

            def distance(a, b):
                return abs(a[0] - b[0]) + abs(a[1] - b[1])

            candidates = sorted((distance(a[0], b[0]), i, j)
                                for i, a in enumerate(sites) for j, b in enumerate(sites[:i]))
            for length, i, j in candidates:
                if find(i) == find(j) or length > (180 if net in POWER or net == "GND" else 330):
                    continue
                a, b = sites[i][0], sites[j][0]
                if a == b:
                    parent[find(i)] = find(j)
                    continue
                for route in _routes(a, b):
                    interior = set(_points(route)) - {a, b}
                    if any(p in self.used or p in self.obstacles or not
                           (65 <= p[0] <= 1105 and 225 <= p[1] <= 735) for p in interior):
                        continue
                    self.wire(route, net)
                    parent[find(i)] = find(j)
                    self.links.append((sites[i][1], sites[j][1], net))
                    break
            for i, (p, role, orientation) in enumerate(sites):
                if find(i) == i:
                    self.marker(p, net, orientation)
        wired = {ref for ref, net, _ in self.pins.values() if net}
        expected = {ref for ref in self.nets if ref.split(".")[0] in self.page.refs}
        if wired != expected:
            raise ValueError(f"pin contract differs: {wired ^ expected}")

    def layout(self, index):
        for ref in self.page.refs:
            self.component(ref)
        self.connect()
        title, note = NOTES[index]
        self.emit("RECT", {"radiusX": 10, "radiusY": 10, "dotX1": 70, "dotY1": 225,
                           "dotX2": 1100, "dotY2": 770, "strokeColor": "#2B5B84", "strokeWidth": 1.5,
                           "strokeStyle": "SOLID", "fillStyle": "none", "fillColor": "none",
                           "rotation": 0, "locked": True, "yAxisDirection": "up", "zIndex": -1})
        for x, text, size in [(95, title, 13), (385, note, 9)]:
            self.emit("TEXT", {"x": x, "y": 750, "rotation": 0, "color": "#16324F" if size > 10 else "#476582",
                               "fontFamily": "Arial", "fontSize": size, "fontWeight": size > 10,
                               "align": "LEFT_TOP", "value": text, "fillColor": "#16324F", "zIndex": 2})
        return self.rows


def compile_family(source: Path, destination: Path, pages, position_func, verticals):
    """Read a complete native board archive, materialize only new page paths."""
    if source.resolve() == destination.resolve():
        raise ValueError("native source and output must be distinct")
    project, = source.glob("*.eprj3")
    profile = json.loads(project.read_text(encoding="utf8"))["profile"]
    family = build_care_mesh_pro()
    outputs = []
    from tools.eda_boundary.normalize_staging_format import normalize
    for board in family.boards:
        board_id, = [i for i, v in profile["boards"].items() if v["title"] == board.name]
        sch_id, = [i for i, v in profile["schematics"].items() if v["board"] == board_id]
        folder = Path("sch") / profile["schematics"][sch_id]["name"]
        first, = (source / folder).glob("P1_*.esch2")
        docs = _native_docs(first)
        library = [row for (kind, _), doc in docs.items() if kind != "SCH_PAGE" for row in doc.values()]
        for index, page in enumerate(pages):
            if page.board != board.name:
                continue
            filename = folder / (page.name + ".esch2")
            sheet, = [uid for uid, v in profile["sheets"].items()
                      if v["title"] == page.name and v["schematic_uuid"] == sch_id]
            template = _native_docs(source / filename)["SCH_PAGE", sheet]
            header, = [row for (kind, _), row in template.items() if kind == "DOCHEAD"]
            meta, = [row for (kind, _), row in template.items() if kind == "META"]
            writer = NativePage(docs, header, meta, page, profile, board, position_func(page.refs), verticals[page.name])
            data = library + writer.layout(index)
            out = destination / filename
            if out.exists() or not out.resolve().is_relative_to(destination.resolve()):
                raise ValueError(f"not a new output path: {out}")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes("".join(_json(h) + "||" + _json(v) + "|\n" for h, v in data).encode())
            normalize(out)
            outputs.append(out)
    return outputs
