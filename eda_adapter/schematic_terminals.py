"""Route the terminal marker of a pin stub outside all drawn symbol envelopes.

This is a display-only pass on an unbound drawing. It never changes a net name,
the original marker type or its ID. A new elbow may only extend one existing
WIRE, must start at its original anchor and cannot cross any other conductor.
The screen is not a replacement for a renderer, schematic DRC or a netlist.
"""
from __future__ import annotations

from collections import defaultdict
from itertools import pairwise
from math import ceil, floor

from tools.eda_boundary.schematic_certificate import grid
from .native_schematic import _rotate
from .schematic_drawing import require
from .schematic_labels import _field_index, _symbols


def _within(r):
    x,y,u,v=r
    return 95<=x and u<=1075 and 250<=y and v<=728


def _overlapping(a,b,slack=1):
    x,y,u,v=a
    r,s,t,w=b
    return min(u,t)+slack>max(x,r) and min(w,v)+slack>max(y,s)


def _box_at(bounds, body, point, angle):
    x,y,u,v=bounds
    delta=(angle-body["rotation"])%360
    corners=[_rotate(i-body["x"],j-body["y"],delta) for i in (x,u) for j in (y,v)]
    xx,yy=zip(*corners)
    return min(xx)+point[0],min(yy)+point[1],max(xx)+point[0],max(yy)+point[1]


def _grid_region(rect):
    x,y,u,v=rect
    for i in range(ceil((x-1)/5),floor((u+1)/5)+1):
        for j in range(ceil((y-1)/5),floor((v+1)/5)+1):
            yield i*5,j*5


def _segments(run):
    path=[run[0]]
    for a,b,c in zip(run,run[1:],run[2:]):
        if a[0]!=c[0] and a[1]!=c[1]:
            path.append(b)
    if run[-1]!=path[-1]:
        path.append(run[-1])
    return path


def _choose(body,bounds,allow_turn,occupied,geometry):
    # The four rotations never change a BI marker's electrical role.
    start=(body["x"],body["y"])
    angles=[body["rotation"]]
    if allow_turn:
        angles.extend(a for a in (0,180,90,270) if a not in angles)
    else:
        require(angles==[0],"flag must not rotate")
    allowed=set()
    denied=set()
    def free(pt):
        if pt in allowed:
            return True
        if pt in denied:
            return False
        x,y=pt
        rect=(x,y,x,y)
        if not _within(rect) or pt in geometry or any(_overlapping(rect,b) for b in occupied):
            denied.add(pt)
            return False
        allowed.add(pt)
        return True
    queue=[(start,)]
    seen={start}
    answers=[]
    for _ in range(26):
        pending=[]
        for run in queue:
            p=run[-1]
            for angle in angles:
                rect=_box_at(bounds,body,p,angle)
                if not _within(rect) or any(_overlapping(rect,b)for b in occupied):
                    continue
                def obstructs(q):
                    if q==p or (q not in geometry and q not in run):
                        return False
                    # An incoming lead can meet the zero-width tip tangentially.
                    # Only this extension can receive that exception, not a foreign line.
                    tangent = (q[0]==p[0] if allow_turn and angle%180==0 else q[1]==p[1])
                    return not (q in run and tangent)
                if any(obstructs(q) for q in _grid_region(rect)):
                    continue
                path=_segments(run)
                penalty=0 if angle==body["rotation"] else 3 if angle%180==0 else 6
                score=5*(len(run)-1)+4*max(0,len(path)-2)+penalty
                answers.append((score,angle,tuple(path),rect))
            x,y=p
            choices=[(x+i,y+j)for i,j in ((5,0),(-5,0),(0,5),(0,-5))]
            if len(run)>=2:
                a,b=run[-2]
                choices.sort(key=lambda pt:pt!=(2*x-a,2*y-b))
            for q in choices:
                if q not in seen and free(q):
                    seen.add(q)
                    pending.append((*run,q))
        if answers and min(answers)[0] <= 5*(_+1):
            return min(answers)
        queue=pending
    require(answers, f"no safe terminal at {start}")
    return min(answers)


def space_markers(d):
    entries={**d.original,**d.ops}
    rows=list(entries.values())
    objects={h["id"]:v for h,v in rows if h["type"]=="COMPONENT"}
    fields, _, _ = _field_index(rows)
    estimates=_symbols(d.file,objects,fields)
    # The compiler's envelope includes a 2.5-unit halo. Avoid actual overlap
    # with an additional unit beyond the measured pin/shape envelope.
    bounds={uid:(x+2.5,y+2.5,u-2.5,v-2.5) for uid,(x,y,u,v) in estimates.items()}
    ports={uid for uid in bounds if "Designator" not in fields[uid]}
    occupied={uid:b for uid,b in bounds.items() if uid not in ports}
    wire=defaultdict(set)
    children=defaultdict(list)
    for h,v in rows:
        if h["type"]=="LINE" and v.get("lineGroup"):
            for q in grid((v["startX"],v["startY"]),(v["endX"],v["endY"])):
                wire[q].add(v["lineGroup"])
        if h["type"]=="ATTR":
            children[v["parentId"]].append(h["id"])
    line_example=next(v for h,v in rows if h["type"]=="LINE" and v.get("lineGroup"))
    def change(uid,**patch):
        h,v=entries[uid]
        d.ops[uid]=(h,{**v,**patch})
    def healthy(uid):
        b=bounds[uid]
        v=objects[uid]
        a=(v["x"],v["y"])
        return (_within(b) and not any(q!=a and q in wire for q in _grid_region(b))
                and not any(_overlapping(b,r) for k,r in bounds.items() if k!=uid))
    pending=[]
    for uid in sorted(ports):
        if healthy(uid):
            occupied[uid]=bounds[uid]
        else:
            pending.append(uid)
    moved=[]
    for uid in sorted(pending,key=lambda u:(not bool(fields[u].get("Global Net Name")),u)):
        old=objects[uid]
        p=(old["x"],old["y"])
        require(p in wire,"unattached marker")
        parent=min(wire[p])
        require(fields[parent]["NET"]==fields[uid]["Name"],"terminal assignment")
        _,angle,path,b=_choose(old,bounds[uid],not fields[uid].get("Global Net Name"),
                               tuple(occupied.values()),wire)
        occupied[uid]=b
        x,y=path[-1]
        # A nonprotruding BI terminal may change orientation, never type.
        delta=(angle-old["rotation"])%360
        if (x,y)==p and not delta:
            continue
        change(uid,x=x,y=y,rotation=angle)
        for a in children[uid]:
            attr=entries[a][1]
            if attr.get("x") is None or attr.get("y") is None:
                continue
            dx,dy=_rotate(attr["x"]-p[0],attr["y"]-p[1],delta)
            patch={"x":x+dx,"y":y+dy}
            if attr.get("rotation") is not None:
                patch["rotation"]=(attr["rotation"]+delta)%180
            change(a,**patch)
        for start,end in pairwise(path):
            d._new("LINE", dict(line_example,startX=start[0],startY=start[1],endX=end[0],
                                endY=end[1],lineGroup=parent))
            for a in grid(start,end):
                wire[a].add(parent)
        moved.append(dict(id=uid,net=fields[uid]["Name"],from_angle=old["rotation"],to_angle=angle,
                          path=path, extension=parent))
    # Physical symbol geometry, not text bounds: text is placed in a later pass.
    overlaps=[(a,b)for a,bb in occupied.items()for b,r in occupied.items()if a<b and _overlapping(bb,r,0)]
    require(not overlaps, f"unresolved symbol overlap: {overlaps}")
    require(all(_within(b) for b in occupied.values()),"shape intrudes into reserved margin")
    d.summary.append(("terminal_spacing",moved))
