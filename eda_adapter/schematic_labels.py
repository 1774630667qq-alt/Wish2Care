"""Label-only compiler for already separated vendor SCH_PAGEs (4.1.126).

Retain pins, line geometry, layer/port identity and all device bindings. Current
renderer settings can display every WIRE.NET at its first pin even when
valueVisible=False. Write one unambiguous explicit NET per conductor island.
Retain every WIRE.NET key, value, host and ID. Separate display style from
assignment. Preserve the source prefix and all active aliases and roles. The plan is not a rendered font metric or a native DRC receipt.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from math import hypot, ceil
from pathlib import Path
import re

from tools.eda_boundary.native_records import effective_records, stream
from tools.eda_boundary.schematic_certificate import conductor_map, page_certificate
from .native_schematic import _native_docs, _rotate


# Never infer a replacement part. These five old device records lack Value.
# Match all of the catalog, supplier number, original printed value and MPN.
RESISTOR = {
    "C21190": ("res_1k_basic", "1001", "1kΩ"),
    "C22809": ("res_15k_basic", "1502", "15kΩ"),
    "C23138": ("res_330_basic", "3300", "330Ω"),
    "C22775": ("res_100_basic", "1000", "100Ω"),
    "C23162": ("res_4k7_basic", "4701", "4.7kΩ"),
}


def _guard(condition, detail):
    if not condition:
        raise ValueError(detail)


def value_for(attrs, catalog):
    sku = attrs["Supplier Part"]
    if sku not in RESISTOR:
        return None
    key, code, expected = RESISTOR[sku]
    source = catalog[key]
    _guard(source["lcsc_id"] == sku and source["package"] == "R0603"
           and source["name"].split()[0].replace("R","Ω") == expected, "catalog mismatch")
    _guard(attrs.get("Manufacturer") == "UNI-ROYAL(厚声)" and attrs.get("Supplier") == "LCSC"
           and attrs.get("Supplier Footprint") == "0603", "maker/package mismatch")
    _guard(attrs.get("LCSC Part Name") == f"{expected.replace('k','K')}({code}) ±1% 编带"
           and attrs.get("Tolerance") in (None,"","±1%"), "supplier tolerance mismatch")
    _guard(attrs.get("Manufacturer Part") == "0603WAF" + code + "T5E", "unexpected MPN")
    _guard(attrs.get("LCSC Part Name", "").split("(")[0].replace("K", "k") == expected,
           "supplier resistance mismatch")
    number = int(code[:3])*10**int(code[3])
    _guard(expected == (f"{number/1000:g}kΩ" if number >= 1000 else f"{number}Ω"),
           "MPN resistance mismatch")
    _guard(not attrs.get("Value") or attrs["Value"] == expected, "conflicting value")
    return expected


def _box(points, gap=0):
    xs, ys = zip(*points)
    return (min(xs)-gap, min(ys)-gap, max(xs)+gap, max(ys)+gap)


def _distance(a, b):
    return hypot(max(a[0]-b[2], b[0]-a[2], 0), max(a[1]-b[3], b[1]-a[3], 0))


class _Index:
    def __init__(self):
        self.cells = defaultdict(list)

    @staticmethod
    def bins(box):
        x0, y0, x1, y1 = box
        for x in range(int(x0//25), int(x1//25)+1):
            for y in range(int(y0//25), int(y1//25)+1):
                yield x, y

    def add(self, box, tag):
        for cell in self.bins(box):
            self.cells[cell].append((box, tag))

    def free(self, box):
        x0, y0, x1, y1 = box
        if not (95 <= x0 and x1 <= 1075 and 250 <= y0 and y1 <= 720):
            return False
        return not any(x0 < r and l < x1 and y0 < t and b < y1
                       for k in self.bins(box) for (l,b,r,t),_ in self.cells.get(k,()))


def _symbols(page, objects, properties):
    docs = _native_docs(page)
    bounds = {}
    for uid, c in objects.items():
        attrs = properties[uid]
        if "Company" in attrs:
            continue
        lib = docs["SYMBOL", attrs["Symbol"]]
        pts = [(0,0)]
        for (kind,_), (_,body) in lib.items():
            if body.get("partId") != c["partId"]:
                continue
            if kind == "PIN":
                pts.append((body["x"],body["y"]))
            elif kind == "RECT":
                pts.extend([(body["dotX1"],body["dotY1"]), (body["dotX2"],body["dotY2"])])
            elif kind == "POLY":
                pts.extend((v["x"],v["y"]) for v in body["points"])
            elif kind == "CIRCLE":
                x,y,r = body["centerX"],body["centerY"],body["radius"]
                pts.extend([(x-r,y-r),(x+r,y+r)])
        poses = [_rotate(x, y, c["rotation"]) for x,y in pts]
        bounds[uid] = _box([(x+c["x"], y+c["y"]) for x,y in poses], 2.5)
    return bounds


def _text_width(text, size):
    # Conservative allowance for uppercase MPNs, CJK/Greek and visible strokes.
    return ceil(size * sum(
        1.12 if ord(ch) > 127 else .98 if ch in "MW@" else .41 if ch in "Ii.,:()'| l"
        else .82 if ch.isupper() else .68 for ch in text))


def _options(obstacles, text, size, seeds, kind, axis):
    # Prefer horizontal labels. Vertical port axes may use a parallel outward label.
    w = _text_width(text, size)
    half, high = w/2+1.5, size*.70+1.5
    table = {}
    for index,b in enumerate(seeds):
        x0,y0,x1,y1 = b
        cx,cy = (x0+x1)/2,(y0+y1)/2
        for space in (1,6,12,18,25,34,45):
            for move in (0,-6,6,-13,13,-22,22,-34,34):
                anchors = [(cx+move,y1+high+space),(cx+move,y0-high-space),
                           (x1+half+space,cy+move),(x0-half-space,cy+move)]
                if kind != "NET":
                    anchors.extend([(x0+half+move,y1+high+space),(x0+half+move,y0-high-space)])
                for n,(x,y) in enumerate(anchors):
                    x,y=round(x),round(y)
                    if (x,y) in table:
                        continue
                    rect=(x-half,y-high,x+half,y+high)
                    if not obstacles.free(rect):
                        continue
                    side = (0 if n in (0,4) else 7 if n in (1,5) else 3) if kind=="Designator" else (
                        (0 if n in (1,5) else 10 if n in (0,4) else 3) if kind=="Name" else 0)
                    score = (space * 2 + abs(move) * .78 + side + min(index,5)*1.5
                             + (.04*abs(y-cy)) + (.02*abs(x-cx)))
                    table[x,y] = (round(score,3),x,y,rect,_distance(rect,b))
        if len(table)>200 and index>=1:
            break
    options=[(*v, 0) for v in table.values()]
    if kind=="NET" and axis in (90,270):
        b=seeds[0]
        x=round((b[0]+b[2])/2)
        direction=1 if axis==90 else -1
        # A vertical port bank has 10-unit pin pitch. Stagger the baselines;
        # keep labels collinear with each net instead of floating mid-channel.
        for st in (0,5,10,18,25):
            dist=1+st
            y=round((b[3] if direction==1 else b[1])+direction*(half+dist))
            rect=(x-4.75,y-half,x+4.75,y+half)
            if obstacles.free(rect):
                options.append((dist-3,x,y,rect,_distance(rect,b),90))
    return sorted(options)


def _allocate(fixed, jobs):
    pools = {uid:_options(fixed,job["text"],job["size"],job["seeds"],job["kind"],job.get("axis"))
             for uid,job in jobs.items()}
    for uid,job in jobs.items():
        if not job.get("fan"):
            continue
        b=job["seeds"][0]
        side=-1 if job["axis"]==180 else 1
        half=_text_width(job["text"],job["size"])/2+1.5
        height=job["size"]*.70+1.5
        x=round((b[0] if side<0 else b[2])+side*(half+2))
        y=round((b[1]+b[3])/2)
        rect=(x-half,y-height,x+half,y+height)
        if fixed.free(rect):
            pools[uid].insert(0,(-1,x,y,rect,_distance(rect,b),0))
    for key, pool in pools.items():
        _guard(pool, f"no legal text location: {key} {jobs[key]['text']} {jobs[key]['seeds'][:2]}")
    occupied = _Index()
    solved = {}
    # Scarce, close alternatives first; a stable ID breaks ties.
    order = sorted(jobs, key=lambda k:(not jobs[k].get("fan"),len([e for e in pools[k] if e[0]<20]),
                                       len(pools[k]),-len(jobs[k]["text"]), k))
    for uid in order:
        available = next((t for t in pools[uid] if occupied.free(t[3])), None)
        _guard(available, f"crowded: {jobs[uid]['text']} {uid}")
        score,x,y,rect,gap,angle = available
        solved[uid] = dict(x=x,y=y,box=rect,angle=angle,score=score,nearest=round(gap,2))
        occupied.add(rect,uid)
    return solved


def _hidden(attr):
    return dict(attr, valueVisible=False, keyVisible=False, x=None, y=None, rotation=None, align=None)


def _append(path, edits, *, additions=None):
    prefix=path.read_bytes()
    _guard(prefix.endswith(b"|\n") and b"\r" not in prefix, "noncanonical input")
    highest=max(h["ticket"] for h,_ in stream(path) if isinstance(h.get("ticket"),int))
    catalogue={h["id"]:h for h,v in effective_records(path,"SCH_PAGE") if h["type"]=="ATTR"}
    _guard(set(edits) <= set(catalogue), "unidentified attribute")
    extra=additions or {}
    _guard(not(set(extra)&{h.get("id")for h,_ in stream(path)}), "used attribute ID")
    _guard([v.get("docType")for h,v in stream(path)if h["type"]=="DOCHEAD"][-1]=="SCH_PAGE",
           "page not last in file")
    def pack(x):
        return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    tail=[]
    for n,(uid,v) in enumerate(sorted({**edits,**extra}.items()),1):
        h=dict(catalogue.get(uid, {"type":"ATTR","id":uid}),ticket=highest+n)
        tail.append((pack(h)+"||"+pack(v)+"|\n").encode())
    return prefix+b"".join(tail)


def _field_index(rows):
    fields,attr_id,original=defaultdict(dict),{},{}
    for h,v in rows:
        if h["type"]=="ATTR":
            prop=(v["parentId"],v["key"])
            _guard(prop not in attr_id and h["id"] not in original, "ambiguous attribute")
            attr_id[prop]=h["id"]
            original[h["id"]]=v
            fields[prop[0]][prop[1]]=v.get("value")
    return fields,attr_id,original


def value_delta(page, board, catalog):
    """Metadata-only proposal. Do not rewrite Device, Name, library, tolerance or MPN."""
    rows=effective_records(page,"SCH_PAGE")
    fields,attr_id,original=_field_index(rows)
    template, *_ = [v for _,v in original.items() if v["key"]=="Value"
                    and v.get("x") is None and not v.get("valueVisible")]
    ir={x.ref:x for x in board.components}
    additions={}
    for uid,f in fields.items():
        if "Designator" not in f or f.get("Supplier Part") not in RESISTOR:
            continue
        sku=f["Supplier Part"]
        value=value_for(f,catalog)
        requested=ir[f["Designator"]]
        _guard(requested.catalog_id==RESISTOR[sku][0] and requested.value in (None,"",value), "IR value")
        if (uid,"Value") in attr_id:
            _guard(f["Value"]==value, "conflicting existing Value")
            continue
        key=sha256(("4.1.126/value/"+uid+"/"+sku).encode()).hexdigest()[:16]
        additions[key]=dict(template,parentId=uid,value=value)
    return _append(page,{},additions=additions),additions


def _visible_label_material(fields):
    sku=fields["Supplier Part"]
    name=fields.get("Name")
    if sku in RESISTOR and fields.get("Value"):
        return "Value",fields["Value"]
    if not name:
        return "Manufacturer Part",fields["Manufacturer Part"]
    if name.startswith("={") and name.endswith("}"):
        return "Name",fields[name[2:-1]]
    return "Name",name


def label_plan(path):
    """Change only drawing attributes. Caller must still compare full graphs."""
    rows=effective_records(path,"SCH_PAGE")
    fields,attr_id,original=_field_index(rows)
    pg=page_certificate(path)
    components={h["id"]:v for h,v in rows if h["type"]=="COMPONENT"}
    roots,groups,labels,adjacency=conductor_map(rows)
    fixed=_Index()
    bounds=_symbols(path,components,fields)
    for uid,box in bounds.items():
        fixed.add(box,uid)
    for point,neighbours in adjacency.items():
        if len(neighbours)>2:
            fixed.add(_box([point],4),"junction")
    wire_boxes=defaultdict(list)
    for h,v in rows:
        if h["type"]=="LINE" and v.get("lineGroup"):
            bounds1=_box([(v["startX"],v["startY"]),(v["endX"],v["endY"])],1.3)
            fixed.add(bounds1,h["id"])
            wire_boxes[v["lineGroup"]].append(bounds1)
    jobs={}
    updates={}
    def request(uid,text,size,anchors,kind):
        _guard(uid in original and uid not in jobs and text and anchors, "label request")
        jobs[uid]=dict(text=text,size=size,seeds=anchors,kind=kind)
    for ref,x in pg["devices"].items():
        uid=x["component"]
        box=bounds[uid]
        request(attr_id[uid,"Designator"],ref,8,[box],"Designator")
        key,text=_visible_label_material(fields[uid])
        request(attr_id[uid,key],text,7,[box],"Name")
        if key!="Name":
            _guard(key in ("Value","Manufacturer Part") and fields[uid][key], "wrong text")
            old=attr_id[uid,"Name"]
            updates[old]=_hidden(original[old])
    fans={r:obj["xy"][0] for r,obj in pg["devices"].items()
          if obj["supplier"]=="C328062" and obj["angle"]==90}
    for region in pg["regions"]:
        markers=region["markers"]
        _guard(markers and all(pg["ports"][p]["net"] == region["net"] for p in markers), "marker mismatch")
        port=markers[0]
        candidates=region["wire_ids"]
        p=tuple(pg["ports"][port]["xy"])
        _guard(p in roots and roots[p]==region["node"], "marker island")
        owners=[key for key in candidates if any(_distance(_box([p]),b)==0 for b in wire_boxes[key])]
        _guard(owners and all(q in labels for q in candidates), "wire ownership")
        owner=sorted(owners)[0]
        seeds=[*(bounds[k] for k in markers), *wire_boxes[owner]]
        for w in sorted(candidates):
            if w!=owner:
                seeds.extend(wire_boxes[w])
            ident,name=labels[w]
            _guard(name==region["net"], "wire label alias changed")
            if w!=owner:
                updates[ident]=_hidden(original[ident])
        # Keep the symbol, Name/Global Net Name and role in place. Only one
        # type=ATTR key=NET annotation is intended to be visible on each island.
        request(labels[owner][0],region["net"],7,seeds,"NET")
        job=jobs[labels[owner][0]]
        job["axis"]=pg["ports"][port]["angle"]
        job["fan"]=(job["axis"] in (0,180) and any(
            abs(p[0]-x)==155 and any(k.startswith(ref+".") for k in region["contacts"])
            for ref,x in fans.items()))
    solution=_allocate(fixed,jobs)
    for uid,entry in solution.items():
        job=jobs[uid]
        updates[uid]=dict(original[uid],x=entry["x"],y=entry["y"],fontSize=job["size"],
                          fontWeight=job["kind"]=="Designator",keyVisible=False,valueVisible=True,
                          rotation=entry["angle"],align="CENTER_MIDDLE",fontFamily="Arial",
                          color={"Designator":"#16324F","Name":"#38556C","NET":"#235983"}[job["kind"]])
        entry.update(text=job["text"],role=job["kind"],owner=original[uid]["parentId"])
        if job.get("fan"):
            entry.update(fan=True,aligned=entry["score"]==-1)
    allowed={"x","y","fontSize","fontWeight","keyVisible","valueVisible","rotation","align","fontFamily","color"}
    for key,updated in updates.items():
        old=original[key]
        _guard({k for k in set(updated)|set(old) if old.get(k)!=updated.get(k)} <= allowed, "non-style delta")
    _guard(sum(v["key"]=="NET" for v in updates.values())==len(labels), "lost assignment")
    _guard(sum(v["key"]=="NET" and v["valueVisible"] for v in updates.values())==len(groups), "visibility count")
    return _append(path,updates),dict(labels=solution,edits=len(updates),nets=len(labels),visible=len(groups))
