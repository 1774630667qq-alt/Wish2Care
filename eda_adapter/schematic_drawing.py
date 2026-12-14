"""Bounded presentation redraft for the existing four/three/two sheet family.

Keep the vendor project, every actual component and physical pin, all named
wire attributes, existing labels/ports, and the immutable append-only prefix.
Only change orthogonal drawing geometry on a declared set of complete islands.
A drawing change never implies a change to a device pin or its assigned net.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import pairwise
import json

from tools.eda_boundary.native_records import effective_records, stream
from tools.eda_boundary.schematic_certificate import conductor_map, grid, page_certificate
from .native_schematic import _rotate
from .schematic_labels import _field_index


def require(value, detail):
    if not value:
        raise ValueError(detail)


def _pieces(path):
    return sum(len(list(grid(x, y)))-1 for x, y in pairwise(path))


def _more(paths, length):
    """Partition real geometry; never invent detached fragments for old IDs."""
    while len(paths) < length:
        index = max(range(len(paths)), key=lambda i: _pieces(paths[i]))
        path = paths[index]
        if len(path) > 2:
            j = len(path)//2
            paths[index:index+1] = [path[:j+1],path[j:]]
        else:
            pts = list(grid(*path))
            require(len(pts) > 2, "too few edges to retain existing wire identity")
            q = pts[len(pts)//2]
            paths[index:index+1] = [[path[0], q], [q, path[-1]]]


def _canonical(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class Drawing:
    def __init__(self, file):
        self.file = file
        self.page = page_certificate(file)
        self.rows = effective_records(file, "SCH_PAGE")
        self.fields, self.field_id, _ = _field_index(self.rows)
        self.original = {h["id"]:(h,v) for h,v in self.rows if h.get("id")}
        require(len(self.original) == sum(bool(h.get("id")) for h,v in self.rows), "ambiguous ID")
        self.existing = {h["id"] for h,v in stream(file) if h.get("id")}
        self.ops, self.changed, self.handled = {}, set(), set()
        self.paths, self.ports = defaultdict(list), defaultdict(list)
        self.xy = {p["role"]:p["xy"] for p in self.page["pins"].values()}
        self.net = self.page["nets"]
        self.hdr = max(h["ticket"] for h,v in stream(file) if type(h.get("ticket")) is int)
        self.added = Counter()
        self.summary = []
        self.properties = defaultdict(list)
        self.seg = defaultdict(list)
        for h,v in self.rows:
            if h["type"] == "ATTR":
                self.properties[v["parentId"]].append(h["id"])
            if h["type"] == "LINE" and v.get("lineGroup"):
                self.seg[v["lineGroup"]].append(h["id"])
        self._anonymous = 0

    def _new(self, kind, body):
        self._anonymous += 1
        uid = sha256(f"care/033/v1/{self.page['uuid']}/{kind}/{self._anonymous}".encode()).hexdigest()[:16]
        require(uid not in self.existing and uid not in self.ops, "ID collision")
        self.ops[uid] = ({"type":kind, "id":uid},body)
        self.added[kind] += 1
        return uid

    def _edit(self, uid, **changes):
        require(uid in self.original and uid not in self.ops, "second edit or unknown ID: "+uid)
        h,v = self.original[uid]
        b = {**v, **changes}
        if v != b:
            self.ops[uid] = (h,b)

    def _place(self, uid, x, y, angle, copy=False):
        """Move child positions by the same transform; never edit an electrical value."""
        _,v = self.original[uid]
        require(angle in (0,90,180,270) and not v.get("isMirror"), "unsupported pose")
        delta = (angle - v["rotation"]) % 360
        if copy:
            obj = self._new("COMPONENT",dict(v,x=x,y=y,rotation=angle,zIndex=self.hdr+len(self.ops)+1))
        else:
            obj = uid
            self._edit(uid,x=x,y=y,rotation=angle)
        for a in self.properties[uid]:
            _,b = self.original[a]
            if copy:
                require(b["key"] in {"Name","Symbol","Global Net Name","Device"} or
                        (b["key"]=="Relevance" and b.get("value")=="[]") or
                        (b["key"]=="Footprint" and b.get("value") is None),
                        "not a simple marker")
            attrs = {}
            if b.get("x") is not None and b.get("y") is not None:
                dx,dy = _rotate(b["x"]-v["x"], b["y"]-v["y"], delta)
                attrs.update(x=x+dx, y=y+dy)
                if b.get("rotation") is not None:
                    attrs["rotation"] = (b["rotation"] + delta) % 180
            if copy:
                self._new("ATTR",dict(b, **attrs, parentId=obj))
            elif attrs:
                self._edit(a,**attrs)
        return obj

    def part(self, ref, x, y, angle=0):
        require(ref not in self.changed, "duplicate placement")
        item = self.page["devices"][ref]
        self.changed.add(ref)
        uid = item["component"]
        self._place(uid,x,y,angle)
        for p in self.page["pins"].values():
            if p["role"].split(".")[0] != ref:
                continue
            require(p["role"] != "J1.0", "do not move ganged shield pins")
            px,py = p["xy"]
            a,b = item["xy"]
            u,w = _rotate(px-a,py-b,(angle-item["angle"])%360)
            pose = x+u, y+w
            self.xy[p["role"]] = pose
            self._edit(self.field_id[uid+"-"+p["id"],"NO_CONNECT"], x=pose[0],y=pose[1])

    def path(self, *steps, net=None):
        refs = [q for q in steps if isinstance(q,str)]
        names = {self.net[q] for q in refs}
        if net:
            names.add(net)
        require(len(names) == 1, f"cross-net path {steps}: {names}")
        name, = names
        pts = [self.xy[x] if isinstance(x,str) else x for x in steps]
        pts = [p for i,p in enumerate(pts) if i==0 or p!=pts[i-1]]
        require(len(pts)>=2 and _pieces(pts)>0, f"invalid path {pts}")
        self.paths[name].append(pts)
        self.handled.update(refs)
        return name

    def mark(self, name, xy, angle=0):
        require(xy not in [q[0] for q in self.ports[name]], "repeated marker")
        self.ports[name].append((xy,angle))

    def leg(self, *pts, angle=0):
        name = self.path(*pts)
        self.mark(name,pts[-1],angle)

    def _render_ports(self, name, oldids):
        places = self.ports[name]
        require(len(places)>=len(oldids), f"missing {name} marker {len(oldids)}/{len(places)}")
        require(oldids, "cannot invent a port for a new net")
        assigned = []
        left = set(oldids)
        for pos,angle in places:
            uid = min(left or set(oldids), key=lambda k: (
                self.page["ports"][k]["angle"]!=angle,
                sum(abs(a-b) for a,b in zip(pos,self.page["ports"][k]["xy"])), k))
            if self.page["ports"][uid]["direction"] == "FLAG":
                require(not angle, "rotated global flag")
            assigned.append(self._place(uid,*pos,angle,copy=not left))
            left.discard(uid)
        return assigned

    def _render_lines(self, name, oldw):
        old = [k for w in oldw for k in self.seg[w]]
        require(len(old)>=len(oldw)>0, "invalid old geometry")
        paths = self.paths[name]
        _more(paths, len(oldw))
        chains = [list(pairwise(path)) for path in paths]
        while sum(map(len,chains)) < len(old):
            n,j = max(((n,j) for n,c in enumerate(chains) for j in range(len(c))),
                      key=lambda ij: _pieces(chains[ij[0]][ij[1]]))
            x,y = chains[n][j]
            pts = list(grid(x,y))
            require(len(pts)>2, "not enough geometry to retain IDs")
            q = pts[len(pts)//2]
            chains[n][j:j+1] = [(x,q),(q,y)]
        wires = list(oldw)
        while len(wires)<len(chains):
            orig = self.original[self.field_id[oldw[0],"NET"]][1]
            uid = self._new("WIRE",{"zIndex":self.hdr+len(self.ops)+1})
            self._new("ATTR",dict(orig,parentId=uid,x=None,y=None,valueVisible=False,
                                  keyVisible=False,zIndex=self.hdr+len(self.ops)+1))
            wires.append(uid)
        ids = iter(old)
        for group,chain in zip(wires,chains):
            for (x,y),(u,w) in chain:
                body = dict(startX=x,startY=y,endX=u,endY=w,lineGroup=group)
                hid = next(ids,None)
                if hid is not None:
                    self._edit(hid,**body)
                else:
                    self._new("LINE",{**self.original[old[0]][1],**body})
        require(next(ids,None) is None, "lost existing line")

    def append(self):
        required = {q for q in self.net if q.split(".")[0] in self.changed}
        require(required <= self.handled, f"moved but not routed {required - self.handled}")
        oldw,oldp = defaultdict(list),defaultdict(list)
        for region in self.page["regions"]:
            roles = {self.page["pins"][x]["role"] for x in region["contacts"]}
            if roles & self.handled:
                require(roles<=self.handled, f"partial old island {region['net']}: {roles-self.handled}")
                name = region["net"]
                oldw[name].extend(region["wire_ids"])
                oldp[name].extend(region["markers"])
        require(set(self.paths)==set(self.ports)==set(oldw)==set(oldp), "mislabelled net")
        for name, wires in oldw.items():
            self._render_lines(name,wires)
            self._render_ports(name,oldp[name])
        self._check()
        from .schematic_terminals import space_markers
        space_markers(self)
        self._check()
        data = self.file.read_bytes()
        require(data.endswith(b"|\n") and b"\r" not in data, "non-canonical prefix")
        append = []
        for n, (uid,(h,v)) in enumerate(self.ops.items(),1):
            r = _canonical({**h,"ticket":self.hdr+n})+"||"+_canonical(v)+"|\n"
            append.append(r.encode())
        return data+b"".join(append), dict(parts=sorted(self.changed),pins=sorted(self.handled),
                                         added=dict(self.added),edits=len(self.ops),scope=self.summary)

    def _check(self):
        rows = {**self.original,**self.ops}
        objects = list(rows.values())
        labels = {v["parentId"]:(h["id"],v["value"]) for h,v in objects
                  if h["type"]=="ATTR" and v["key"]=="NET"}
        pinned = {}
        names = {}
        for h,v in objects:
            if h["type"] != "LINE" or not v.get("lineGroup"):
                continue
            name = labels[v["lineGroup"]][1]
            for p in grid((v["startX"],v["startY"]),(v["endX"],v["endY"])):
                require(65<=p[0]<=1105 and 225<=p[1]<=765, f"off-sheet line {p} {name}")
                require(names.setdefault(p,name)==name, f"short {name}/{names[p]} at {p}")
        roots,groups,verified,adj = conductor_map(objects)
        require(labels==verified,"mismatched annotation")
        for body in self.page["pins"].values():
            pin = body["role"]
            q = self.xy[pin] if pin.split(".")[0] in self.changed else body["xy"]
            require(q not in pinned, f"pin collision at {q}")
            pinned[q] = pin
            require((q not in roots)==body["nc"] and names.get(q)==self.net.get(pin),
                    f"pin lost or shorted {pin} at {q}: {names.get(q)}")
        fields,_,_ = _field_index(objects)
        grouped = set()
        for h,v in objects:
            if h["type"]!="COMPONENT":
                continue
            f = fields[h["id"]]
            if "Company" in f or "Designator" in f:
                continue
            q = (v["x"],v["y"])
            require(names.get(q)==f["Name"],f"stranded {f['Name']} at {q}")
            grouped.add(roots[q])
        require(grouped==set(groups)=={roots[p] for p in pinned if p in roots}, "unlabelled or unreachable island")
