"""Check actual SCH_PAGE graph, physical anchors and §5.2 drawing motifs.

This reader does not use a drawing plan. All tests are on effective vendor
records, extracted symbols and literal 5-unit conductive paths. It preserves
the distinction between a connected port, its BI library type and signal intent.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import pairwise
import json

from eda_adapter.schematic_labels import _field_index, _symbols as _boxes
from .native_records import effective_records
from .schematic_certificate import certificate, conductor_map, grid
from .schematic_roles import direction_report, need


DIVIDERS = {
    "P1_Power_ZeroReset_UPS": [("R5","R6")],
    "P2_ESP32_Core_Debug":[("R11","R12")],
    "P3_DualRange_CT_And_EOLR_AFE":[("R14","R15"),("R21","R22"),("R23","R24")],
    "P1_Battery_LDO_ESP32":[("R4","R5")],
    "P2_SHT30_Water_Door_Radar":[("R11","R12")],
    "P1_USB_UPS_LDO":[("R5","R6"),("R10","R11")],
}
BYPASS = {
    "P1_Power_ZeroReset_UPS":["C1","C2","C3"],
    "P3_DualRange_CT_And_EOLR_AFE":["C8"],
    "P4_RS485_I2C_Actuators":["C6"],
    "P1_Battery_LDO_ESP32":["C1","C2"],
    "P2_SHT30_Water_Door_Radar":["C5"],
    "P1_USB_UPS_LDO":["C1","C2","C3"],
    "P2_ESP32_RS485":["C6"],
}
DRIVERS = {
    "P4_RS485_I2C_Actuators":[("Q2","R27","BZ1","D3"),("Q3","R28","J8","D4")],
    "P3_Warble_Vib_QuadLED_ACK":[("Q2","R13","BZ1","D2"),("Q3","R14","J5","D3")],
}
LED_FIRST={"P4_RS485_I2C_Actuators":29,"P1_Battery_LDO_ESP32":13,"P3_Warble_Vib_QuadLED_ACK":15}
BUTTON={"P2_ESP32_Core_Debug":("R9","C5"),"P1_Battery_LDO_ESP32":("R2","C4"),
        "P3_Warble_Vib_QuadLED_ACK":("R8","C5")}


def _hash(obj):
    return sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,
                             separators=(",",":"),allow_nan=False).encode()).hexdigest()


def _facts(page):
    rows=effective_records(page,"SCH_PAGE")
    fields,_,_=_field_index(rows)
    objs={h["id"]:v for h,v in rows if h["type"]=="COMPONENT"}
    boxes=_boxes(page,objs,fields)
    boxes={k:(x+2.5,y+2.5,u-2.5,v-2.5) for k,(x,y,u,v) in boxes.items()}
    regions,wires,labels,adj=conductor_map(rows)
    displayed={}
    visible=Counter()
    active={}
    point_names={}
    for h,v in rows:
        if h["type"]=="ATTR" and v.get("key")=="NET":
            key=v["parentId"]
            active[h["id"]]=(key,v["value"])
            if v.get("valueVisible") is True:
                need(v.get("x") is not None and v.get("y") is not None and not v.get("keyVisible"),"empty annotation")
                visible[key]+=1
                displayed[key]=(v["x"],v["y"],v.get("rotation"))
            else:
                need(v.get("valueVisible") is False and v.get("x") is None and v.get("y") is None,
                     "ambiguous hidden annotation")
        if h["type"]=="LINE" and v.get("lineGroup"):
            name=labels[v["lineGroup"]][1]
            for q in grid((v["startX"],v["startY"]),(v["endX"],v["endY"])):
                need(point_names.setdefault(q,name)==name,"cross-net crossing")
    overlaps=[(i,j) for i,(x,y,u,v) in boxes.items() for j,(l,b,r,t) in boxes.items()
              if i<j and max(x,l)<min(u,r) and max(y,b)<min(v,t)]
    interference=[(i,p) for i,(l,b,r,t) in boxes.items() for p in point_names if l<p[0]<r and b<p[1]<t]
    margin=[i for i,(l,b,r,t) in boxes.items() if min(l-95,b-250,1075-r,745-t)<0]
    badpoints=[p for p in point_names if not (95<=p[0]<=1075 and 250<=p[1]<=745)]
    need(not overlaps and not interference and not margin and not badpoints,
         f"{page.name}: body, signal or margin violations {overlaps[:2],interference[:2],margin[:2],badpoints[:2]}")
    need(all(sum(visible[w] for w in section)==1 for section in wires.values()),"wire label multiplicity")
    return dict(points=point_names,edges=adj,active=active,fields=fields,node=regions,
                visible=sum(visible.values()),displayed=displayed,boxes=len(boxes))


def _canonical(page):
    skip={"xy","angle"}
    return {"sheet":page["uuid"],"schematic":page["sch"],"nets":page["nets"],
            "parts":{k:{a:b for a,b in v.items()if a not in skip}for k,v in page["devices"].items()},
            "contact":{k:(v["role"],v["id"],v["nc"]) for k,v in page["pins"].items()}}


def _old_assignments(page):
    return {h["id"]:(v["parentId"],v["value"])for h,v in effective_records(page,"SCH_PAGE")
            if h["type"]=="ATTR" and v.get("key")=="NET"}


def _evidence(source,target,first,second):
    facts=_facts(target)
    old_wire=_old_assignments(source)
    need(_canonical(first)==_canonical(second),"component or pin contract changed")
    need(old_wire.items()<=facts["active"].items(),"existing wire assignment identity changed")
    for uid,p in first["ports"].items():
        q=second["ports"][uid]
        need(all(p[k]==q[k] for k in ("net","alias","type","symbol","direction","board_global")),
             "removed or retagged port")
    for uid,p in second["ports"].items():
        if uid not in first["ports"]:
            need(any(all(q[k]==p[k] for k in ("net","alias","type","symbol","direction","board_global"))
                     for q in first["ports"].values()), "unknown port introduced")
    original=Counter((p["role"],p["nc"]) for p in first["pins"].values())
    need(original==Counter((p["role"],p["nc"]) for p in second["pins"].values()),"pin multiplicity")
    ca=Counter(p["role"] for p in second["pins"].values())
    pin={p["role"]:tuple(p["xy"]) for p in second["pins"].values() if ca[p["role"]]==1}
    net=second["nets"]
    node=facts["node"]
    edges=facts["edges"]
    ports=second["ports"]
    dev=second["devices"]
    name=target.stem
    rows=[]

    def terminals(ref):
        return [q for q in ports.values() if q["node"]==node[pin[ref]]]

    def rail(ref,expected):
        need(net[ref]==expected,"wrong supply rail")
        need(any(p["angle"]==0 and p["alias"]==expected and p["direction"]=="FLAG"
                 for p in terminals(ref)),f"detached or rotated rail: {ref}")

    def connected(*refs):
        need(len({node[pin[q]] for q in refs})==1 and len({net[q]for q in refs})==1,
             "disconnected branch: "+",".join(refs))

    def straight(r,s):
        a,b=pin[r],pin[s]
        need(all(q in edges[p] for p,q in pairwise(grid(a,b))),f"no direct conductor: {r} {s}")

    def one(ref,sku):
        need(dev[ref]["supplier"]==sku,f"{ref}: material mismatch")

    for a,b in DIVIDERS.get(name,()):
        m,n=a+".2",b+".1"
        connected(m,n)
        straight(m,n)
        hi,lo=a+".1",b+".2"
        x,y=pin[m]
        need(pin[hi][0]==x==pin[n][0]==pin[lo][0] and pin[hi][1]>y>pin[n][1]>pin[lo][1],
             "divider orientation")
        branches=[p for p in grid(pin[m],pin[n])if (x+5,p[1])in edges[p]
                  and p not in (pin[m],pin[n])]
        need(bool(branches) and any(p["xy"][0]>x for p in terminals(m)),"missing divider T output")
        rail(lo,"GND")
        if name=="P2_SHT30_Water_Door_Radar":
            need(net[hi]==net["J5.3"]=="RADAR_OUT","radar input changed to supply")
        else:
            rail(hi,net[hi])
        if net[m]=="BAT_ADC":
            one(a,"C25803")
            one(b,"C25803")
        rows.append(("A",a,b,net[m],branches,net[hi],dev[a]["angle"],dev[b]["angle"]))

    for ref in BYPASS.get(name,()):
        a,b=ref+".1",ref+".2"
        need(pin[a][0]==pin[b][0] and pin[a][1]>pin[b][1],"bypass not vertical")
        need(net[a] in {"3V3","VSYS","VBAT"},"unexpected bypass power")
        rail(a,net[a])
        rail(b,"GND")
        if ref=="C1" and "C2" in dev and net[a]==net["C2.1"]:
            connected(a,"C2.1")
        rows.append(("B",ref,net[a],dev[ref]["angle"]))

    for q,r,load,diode in DRIVERS.get(name,()):
        one(q,"C20917")
        one(r,"C25803")
        one(diode,"C81598")
        gate,pull=q+".1",r+".1"
        connected(gate,pull)
        connected(q+".3",load+".2",diode+".2")
        connected(load+".1",diode+".1")
        rail(q+".2","GND")
        rail(r+".2","GND")
        rail(load+".1","3V3")
        x,y=pin[gate]
        u,v=pin[pull]
        need(u<x and v<y and {(u-5,y),(u+5,y),(u,y-5)}<=edges[u,y],"gate pull-down T")
        need(any(p["xy"][0]<u and p["xy"][1]==y for p in terminals(gate)),"missing gate input")
        need(pin[q+".2"][1]<y<pin[q+".3"][1] and pin[diode+".1"][1]>pin[diode+".2"][1],
             "clamp or FET upside down")
        rows.append(("C",q,r,load,diode,net[gate],net[q+".3"]))

    if name in LED_FIRST:
        for lamp in sorted(k for k in dev if k.startswith("LED")):
            r="R"+str(LED_FIRST[name]+int(lamp[3:])-1)
            one(r,"C23138")
            a,b=r+".2",lamp+".1"
            connected(a,b)
            straight(a,b)
            rail(lamp+".2","GND")
            xx=[pin[k] for k in (r+".1",a,b,lamp+".2")]
            need(len({y for x,y in xx})==1 and all(t[0]<q[0] for t,q in pairwise(xx)),
                 "reversed LED or vertical signal branch")
            rows.append(("D",r,lamp,net[a]))

    if name in BUTTON:
        r,c=BUTTON[name]
        one(r,"C25804")
        one(c,"C14663")
        one("SW1","C318884")
        connected(r+".2",c+".1","SW1.1","SW1.2")
        connected(c+".2","SW1.3","SW1.4")
        straight(r+".2",c+".1")
        rail(r+".1","3V3")
        rail(c+".2","GND")
        need(any(len(edges[q])>=3 for q in grid(pin[r+".2"],pin[c+".1"])),"no real RC T node")
        rows.append(("E",r,c,"SW1",net[r+".2"]))

    for mcu,obj in dev.items():
        if obj["supplier"]!="C328062":
            continue
        rail(mcu+".2","3V3")
        for i in (1,15,38,39):
            rail(f"{mcu}.{i}","GND")
        groups=defaultdict(list)
        for role in sorted(q for q in net if q.startswith(mcu+".") and net[q] not in {"3V3","GND"}):
            choices=[x for x in terminals(role) if x["type"]=="Netport-BI"]
            need(len(choices)==1,f"MCU signal lacks one explicit port {role}")
            end=choices[0]
            x,y=end["xy"]
            need(end["angle"]== (180 if x<obj["xy"][0] else 0), "MCU terminal orientation")
            island, = [g for g in second["regions"] if g["node"]==node[pin[role]]]
            token, = [facts["displayed"][w] for w in island["wire_ids"] if w in facts["displayed"]]
            need(token[1]==y and token[2]==0 and
                 (token[0]<x-40 if end["angle"]==180 else token[0]>x+40), "misaligned MCU token")
            groups[x].append((y,role))
        need(len(groups)==2 and min(groups)<obj["xy"][0]<max(groups),"nonaligned MCU columns")
        pitches=[t[0]-r[0] for col in groups.values() for r,t in pairwise(sorted(col))]
        need(min(pitches)>=20,"MCU terminal pitch")
        rows.append(("F",mcu,sorted(groups),min(pitches),sum(map(len,groups.values()))))

    return dict(shape=rows,old_wire=len(old_wire),wire=len(facts["active"]),visible=facts["visible"],
                preserved_markers=len(first["ports"]),markers=len(ports),boxes=facts["boxes"],
                contact_hash=_hash(_canonical(second)),physical_pins=len(second["pins"]),logical=len(net),
                nc=sum(p["nc"] for p in second["pins"].values()))


def assess(first,second,firmware):
    before,after=certificate(first),certificate(second)
    sheets={}
    by_file={f.stem:f for f in second.glob("sch/*/*.esch2")}
    need(len(by_file)==9,"incomplete family")
    for board,content in after["boards"].items():
        old=before["boards"][board]
        need(old["pcb"]==content["pcb"] and old["cross_sheet"]==content["cross_sheet"],
             "changed PCB or cross-page role set")
        for key,p in content["pages"].items():
            file=by_file[key]
            sheets[key]=_evidence(first/file.relative_to(second),file,old["pages"][key],p)
    tally=Counter(q[0]for s in sheets.values()for q in s["shape"])
    need(tally=={"A":9,"B":12,"C":4,"D":7,"E":3,"F":3},"incomplete coverage")
    direction=direction_report(after,firmware)
    unresolved=sum(q["unresolved_directional_symbols"]for q in direction.values())
    angles=Counter(ang for s in sheets.values() for q in s["shape"] if q[0] in ("A","B")
                   for ang in (q[-2:] if q[0]=="A" else q[-1:]))
    return dict(sheets=sheets,direction=direction,tally=dict(tally),presentation_and_pins=True,
                graph_before=before["graph_sha256"],graph_after=after["graph_sha256"],
                inputs=after["totals"],directional_symbols_unconfirmed=unresolved,
                capacitor_and_divider_rotation=dict(angles),
                conventions_complete=(unresolved==0 and set(angles)=={90}),
                native_drc=None,physical_measurements=None,release=False)
