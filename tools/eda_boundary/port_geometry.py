"""Contact-directed changes to existing BI markers, never to a physical part.

These are static pin and polygon facts, measured in symbol-local coordinates
from easyeda/easyeda-eprj3-skill at acb1ed3a8c25cd4365cff95198885e46902b054d
(templates/library/symbol/PORT_{IN,OUT,BI}.json). The project's embedded
symbol must be checked independently. No plugin, download or remote lookup.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from .schematic_roles import need

DOC_REF = "https://github.com/easyeda/easyeda-eprj3-skill/blob/acb1ed3a8c25cd4365cff95198885e46902b054d/templates/library/symbol/"
FACTS = {
    "BI": ("76c90389152e78212a43cdd03c1ce02802fa26cd", "88f801fa73a24926a78b98f126429f07", 0,
           [(10,0),(20,-5),(30,-5),(40,0),(30,5),(20,5),(10,0)]),
    "IN": ("4e510b7bc507dac0da092d163e0b6ec39f7601cc", "9efc5969ac6c4c83b5123274296715d2", 180,
           [(-10,0),(-20,-5),(-40,-5),(-40,5),(-20,5),(-10,0)]),
    "OUT": ("8acfb4747a217a394a46bcddead76dd08b489f7e", "886278409be54d11a143e9ce378c7103", 0,
            [(10,-5),(30,-5),(40,0),(30,5),(10,5),(10,-5)]),
}
TYPES = {"Netport-"+k:k for k in FACTS}


def anchor(direction, angle):
    need(direction in FACTS and type(angle) in (int,float) and angle in (0,90,180,270),
         "ambiguous pin direction or angle")
    return int((angle+FACTS[direction][2])%360)


def envelope(direction, angle):
    anchor(direction,angle)
    pts=[(0,0),*FACTS[direction][3]]
    for _ in range(int(angle)//90):
        pts=[(-y,x) for x,y in pts]
    return tuple(f(seq) for f in (min,max) for seq in zip(*pts))


def study_symbol(rows,direction,*,own=False):
    """Read effective rows in one doc only. Pin type must be a real PIN child."""
    sha,source,rotation,poly=FACTS[direction]
    classes=defaultdict(list)
    seen=set()
    for h,v in rows:
        typ=h["type"]
        key=(typ,h.get("id"))
        need(key not in seen and isinstance(v,dict),"ambiguous or non-live record")
        seen.add(key)
        classes[typ].append((h,v))
    def single(kind):
        need(len(classes[kind])==1,"expected a single "+kind)
        return classes[kind][0]
    _,doc=single("DOCHEAD")
    need(doc["docType"]=="SYMBOL" and doc.get("uuid"),"unidentified symbol")
    _,meta=single("META")
    part,body=single("PART")
    pin,p=single("PIN")
    _,path=single("POLY")
    need(meta["docType"]==19 and meta["title"]=="Netport-"+direction,"marker title or type")
    if own:
        need(meta["source"]=="","external symbol link")
    else:
        need(meta["source"].split("|")[0]==source,"unexpected local port source")
    need(p["partId"]==part["id"]==path["partId"] and (p["x"],p["y"],p["length"])==(0,0,10)
         and p["rotation"]==rotation, "wrong pin owner, origin or rotation")
    # The official templates use downward screen y. An on-disk 4.1.126
    # document explicitly tagged 'up' carries the vertically reflected points.
    need(path.get("yAxisDirection")==p.get("yAxisDirection")=="up","ambiguous symbol plane")
    need([(pt["x"],-pt["y"]) for pt in path["points"]]==poly and path.get("closed") is True,
         "wrong terminal polygon")
    lo,bot,hi,top=envelope(direction,0)
    need(body.get("BBOX")==[lo,top,hi,bot],"invalid terminal envelope")
    attrs={}
    for h,v in classes["ATTR"]:
        need(v.get("partId")==part["id"] and v.get("parentId") in (part["id"], pin["id"]),
             "orphan library attribute")
        key=(v["parentId"],v["key"])
        need(key not in attrs,"duplicate port attribute")
        attrs[key]=v["value"]
    need({k:v for (pid,k),v in attrs.items() if pid==pin["id"]}==
         {"Pin Number":"1","Pin Type":direction,"Pin Name":direction},"pin polarity mismatch")
    if own:
        need(attrs.get((part["id"],"Symbol"))==doc["uuid"],"detached local symbol")
        need(not any("source" in v and v["source"] for _,v in rows),"external port data")
    return {"part":part["id"],"pin":pin["id"],"direction":direction,"rotation":rotation,
            "template_blob":sha,"reference":DOC_REF+"PORT_"+direction+".json"}


def assignments(graph, directions):
    """Use complete pin sets and the solved firmware/PCB contract. Skip ambiguous labels."""
    moves={}
    need(graph["boards"].keys()==directions.keys(),"incomplete board set")
    owners=set()
    for board,circuit in graph["boards"].items():
        pages=circuit["pages"]
        report=directions[board]
        required={(page,k) for page,s in pages.items() for k in s["ports"]}
        used=set()
        for intent in report["markers"]:
            page,uid=intent["page"],intent["marker"]
            need((page,uid) in required-used,"unknown or repeated marker")
            used.add((page,uid))
            doc=pages[page]
            marker=doc["ports"][uid]
            need(marker["net"]==intent["net"] and intent["observed"]==marker["direction"],
                 "stale role data")
            region,=[r for r in doc["regions"]if uid in r["markers"]]
            pins=sorted({doc["pins"][k]["role"]for k in region["contacts"]})
            need(region["net"]==marker["net"] and pins==intent["contacts"],"contact set drift")
            kind=intent["intent"]
            if kind not in ("IN","OUT"):
                need(kind in {"GLOBAL_FLAG","LOCAL_OR_UNCLASSIFIED","BI","RESERVED","DIRECT_LOCAL"},
                     "unknown circuit role")
                continue
            need(marker["type"]=="Netport-BI"and not marker["board_global"]
                 and not marker["alias"] and marker["direction"]=="BI" and
                 intent["directional_symbol_confirmed"] is False,"not an unclassified BI signal")
            old=marker["angle"]
            angle=(anchor("BI",old)-FACTS[kind][2])%360
            need(envelope("BI",old)==envelope(kind,angle)
                 and anchor(kind,angle)==anchor("BI",old),"terminal envelope drift")
            key=(doc["uuid"],uid)
            need(key not in owners,"duplicate scoped terminal")
            owners.add(key)
            moves.setdefault(page,{})[uid]=dict(kind=kind,angle=angle,old_angle=old,
                    net=marker["net"],contacts=pins,board=board,sheet=doc["uuid"])
        need(required==used and report["unresolved_directional_symbols"]==
             sum(m["intent"]in ("IN","OUT")for m in report["markers"]),"role census drift")
    return moves


def _check_buses(board):
    # The independent board-level net index must agree with all page markers,
    # including angle and global alias. Matching net sets alone are insufficient.
    indexed=defaultdict(list)
    for page in board["pages"].values():
        for key,p in page["ports"].items():
            indexed[p["net"]].append([page["uuid"],key,p["direction"],p["alias"],p["angle"]])
    need(dict(indexed)==board["buses"] and sorted(net for net,f in indexed.items()
                    if len({p[0] for p in f})>1)==board["cross_sheet"],"inconsistent net index")


def check_delta(first, second, moves, symbols):
    """Outside the audited ports, preserve every physical contact and every drawing edge."""
    need(first["totals"]==second["totals"] and first["labels"]==second["labels"] and
         first["boards"].keys()==second["boards"].keys(),
         "circuit totals")
    addressed=set()
    done=Counter()
    seen=set()
    for board,old in first["boards"].items():
        new=second["boards"][board]
        _check_buses(old)
        _check_buses(new)
        need(old["pcb"]==new["pcb"] and old["cross_sheet"]==new["cross_sheet"] and
             old["pages"].keys()==new["pages"].keys(),"PCB or page drift")
        for page,src in old["pages"].items():
            dst=new["pages"][page]
            need({k:v for k,v in src.items()if k!="ports"}==
                 {k:v for k,v in dst.items()if k!="ports"} and
                 src["ports"].keys()==dst["ports"].keys(),"wire, role or device delta")
            for uid,base in src["ports"].items():
                target=dst["ports"][uid]
                change=moves.get(page,{}).get(uid)
                if not change:
                    need(target==base,"non-target marker changed")
                    continue
                mode=change["kind"]
                expected=symbols[page,mode]
                need(change["board"]==board and change["sheet"]==src["uuid"] and
                     change["net"]==base["net"] and not base["board_global"] and
                     base["type"]=="Netport-BI" and change["old_angle"]==base["angle"],
                     "untargeted substitution")
                need(target==dict(base,symbol=expected,type="Netport-"+mode,angle=change["angle"],
                                  direction=mode),"port geometry or binding")
                need(anchor(mode,target["angle"])==anchor("BI",base["angle"]) and
                     envelope(mode,target["angle"])==envelope("BI",base["angle"]),"world anchor")
                addressed.add((page,uid))
                seen.add((page,mode))
                done[mode]+=1
    need(addressed=={(page,k)for page,v in moves.items()for k in v}and seen==set(symbols)
         and len(set(symbols.values()))==len(seen),"missing action or reused symbol")
    return dict(done)
