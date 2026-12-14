"""Create project-local one-pin direction symbols only in an unbound variant.

Only normalized facts from the official single-pin port geometry are used.
No original library device or personal workspace is copied into the new cells.
The previous byte stream can be recovered exactly by removing the recorded
insertions; the immutable input project is never opened or changed.
"""
from __future__ import annotations

from hashlib import sha256
import json

from tools.eda_boundary.native_records import effective_records, stream
from tools.eda_boundary.port_geometry import FACTS, study_symbol, envelope
from .schematic_labels import _field_index, _guard


def _pack(v):
    return json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(",",":"))


def _record(header,body):
    return (_pack(header)+"||"+_pack(body)+"|\n").encode("utf8")


def _guid(*keys):
    return sha256(_pack(("caremesh-port/1",*keys)).encode()).hexdigest()[:16]


def _groups(path):
    raw=path.read_bytes()
    _guard(raw.endswith(b"|\n") and b"\r" not in raw,"noncanonical diagram")
    chunks={}
    starts={}
    position=0
    kinds=[]
    for line,(h,v) in zip(raw.splitlines(keepends=True),stream(path),strict=True):
        kind=h["type"]
        if kind=="DOCHEAD":
            key=v["docType"],v["uuid"]
            _guard(key not in chunks,"duplicate document identity")
            chunks[key]={}
            starts[key]=position
            if not kinds or kinds[-1]!=key[0]:
                kinds.append(key[0])
        oid=kind,h.get("id","")
        if v is None:
            chunks[key].pop(oid,None)
        else:
            chunks[key][oid]=(h,v)
        position+=len(line)
    _guard(position==len(raw) and kinds in (
        ["SYMBOL","FOOTPRINT","DEVICE","BLOB","SCH_PAGE"],
        ["SYMBOL","FOOTPRINT","DEVICE","SCH_PAGE"]),"unsupported document ordering")
    return raw,chunks,starts


def _symbol(seed, sheet, mode, client):
    _guard(mode in ("IN","OUT"),"not a unidirectional terminal")
    info=study_symbol(seed,"BI")
    name="Netport-"+mode
    symbol=_guid(sheet,"SYMBOL",mode)
    part=_guid(sheet,"PART",mode)
    device=_guid(sheet,"DEVICE",mode)
    sign=-1 if mode=="IN" else 1
    lo,bot,hi,top=envelope(mode,0)
    body=[]
    for index,(head,v) in enumerate(seed):
        k=head["type"]
        h={"type":k} if k=="DOCHEAD" else dict(type=k,id=head["id"],ticket=index)
        b=dict(v)
        if k=="DOCHEAD":
            _guard(index==0 and v["docType"]=="SYMBOL","wrong symbol")
            b=dict(docType="SYMBOL",uuid=symbol,client=client)
        elif k=="META":
            b=dict(title=name,description=name,tags=[],docType=19,source="")
        elif k=="PART":
            h=dict(h,id=part)
            b=dict(BBOX=[lo,top,hi,bot],title="")
        elif k=="PIN":
            b.update(partId=part,rotation=FACTS[mode][2])
        elif k=="POLY":
            # Official shape numbers use y-down; serialize the local y-up form.
            b.update(partId=part,points=[{"x":x,"y":-y}for x,y in FACTS[mode][3]])
        elif k=="ATTR":
            key=b["key"]
            _guard(not b.get("keyVisible") and not b.get("valueVisible"),"visible library text")
            _guard(b.get("parentId") in (info["pin"],info["part"]),"unbound port attribute")
            _guard(b.get("partId")==info["part"],"foreign port part")
            b["partId"]=part
            if b["parentId"]==info["part"]:
                b["parentId"]=part
            if key=="Symbol":
                b["value"]=symbol
            elif key in ("Pin Name","Pin Type"):
                b["value"]=mode
            else:
                _guard((key=="Pin Number" and b.get("value")=="1") or
                       (key in ("Name","Relevance") and not b.get("value")),"unexpected library field")
            if sign<0 and b.get("x") is not None:
                b["x"]=-b["x"]
                if b.get("align")=="LEFT_MIDDLE":
                    b["align"]="RIGHT_MIDDLE"
        else:
            _guard(k in ("CANVAS","ELE_PLACEHOLDER"),"unsupported port primitive")
        body.append((h,b))
    _guard(study_symbol(body,mode,own=True)["part"]==part,"inconsistent generated symbol")
    attributes={"Symbol":symbol,"Name":"","Relevance":"","Description":name,
                "SymbolName":_pack({"name":name,"uuid":symbol,"source":""})}
    dev=[({"type":"DOCHEAD"},dict(docType="DEVICE",client=client,uuid=device)),
         ({"type":"META","ticket":1,"id":"META"},
          dict(title=name,tags=[],source="",images=[],attributes=attributes))]
    def flatten(rows):
        return b"".join(_record(h,v) for h,v in rows)
    text=flatten(body)
    _guard(info["part"] not in [q.get("partId") for _,q in body] and
           all(v[1].encode() not in text for v in FACTS.values()),"legacy library linkage")
    return dict(symbol=symbol,part=part,device=device,symlines=text,devlines=flatten(dev))


def splice(raw,pieces):
    """Insert after libraries of the same type and append scoped page revisions."""
    out=bytearray()
    cursor=0
    receipt=[]
    for position,(label,blob) in sorted(pieces.items()):
        _guard(label and cursor<=position<=len(raw) and blob.endswith(b"|\n"),"invalid insertion")
        out.extend(raw[cursor:position])
        start=len(out)
        out.extend(blob)
        receipt.append(dict(name=label,offset=start,size=len(blob),sha256=sha256(blob).hexdigest()))
        cursor=position
    out.extend(raw[cursor:])
    result=bytes(out)
    _guard(restore(result,receipt)==raw,"failed exact reversal")
    return result,receipt


def restore(blob,receipt):
    source=bytearray()
    pos=0
    for entry in receipt:
        begin=entry["offset"]
        end=begin+entry["size"]
        _guard(pos<=begin<end<=len(blob) and
               sha256(blob[begin:end]).hexdigest()==entry["sha256"],"insertion checksum")
        source.extend(blob[pos:begin])
        pos=end
    source.extend(blob[pos:])
    return bytes(source)


def render_directions(page, targets, before):
    """Apply exactly one checked polarity plan to an in-memory copy of a sheet."""
    raw,docs,starts=_groups(page)
    if not targets:
        return raw,dict(marks=[],changes={},insertions=[],ids={})
    rows=effective_records(page,"SCH_PAGE")
    parts={h["id"]:(h,v)for h,v in rows if h["type"]=="COMPONENT"}
    fields,by_key,attrs=_field_index(rows)
    attr_heads={h["id"]:h for h,v in rows if h["type"]=="ATTR"}
    page_id=before["uuid"]
    _guard(("SCH_PAGE",page_id) in docs and len([d for d,_ in docs if d=="SCH_PAGE"])==1,
           "sheet not bound")
    seed,={(fields[uid]["Symbol"],fields[uid]["Device"])for uid in targets}
    old_symbol=list(docs["SYMBOL",seed[0]].values())
    identity=study_symbol(old_symbol,"BI")
    meta,=[v for h,v in docs["DEVICE",seed[1]].values()if h["type"]=="META"]
    _guard(meta["title"]=="Netport-BI" and meta["attributes"]["Symbol"]==seed[0]
           and not meta["attributes"].get("Global Net Name"),"unexpected BI device")
    client=_guid("offline",page_id)
    made={mode:_symbol(old_symbol,page_id,mode,client)
          for mode in sorted({row["kind"]for row in targets.values()})}
    fresh=[p[k]for p in made.values()for k in ("symbol","device","part")]
    registered={v for _,v in docs} | {uid for body in docs.values() for _,uid in body}
    _guard(len(set(fresh))==len(fresh) and not set(fresh)&registered,"library id collision")
    pending={}
    def move(h, v, **edits):
        _guard(h["id"] not in pending,"double write")
        applied={k:x for k,x in edits.items() if v.get(k)!=x}
        if applied:
            pending[h["id"]]=(h,dict(v,**applied),sorted(applied))
    proof=[]
    for uid,row in sorted(targets.items()):
        mode=row["kind"]
        item=made[mode]
        h,v=parts[uid]
        attrs0=fields[uid]
        base=before["ports"][uid]
        _guard(row["sheet"]==page_id and row["net"]==base["net"]==attrs0["Name"] and
               (attrs0["Symbol"],attrs0["Device"])==seed and v["partId"]==identity["part"] and
               (v["x"],v["y"])==tuple(base["xy"]) and base["type"]=="Netport-BI" and
               v["rotation"]==base["angle"]==row["old_angle"] and not v.get("isMirror")
               and not attrs0.get("Global Net Name") and not attrs0.get("Footprint")
               and not attrs0.get("Designator") and not attrs0.get("Supplier Part"),
               "not an existing BI terminal")
        _guard(v.get("attrs")=={"Footprints":"[]","Devices":"[]","DeviceName":None,
                                "FootprintName":None},"unexamined nested association")
        _guard(set(attrs0)<={"Symbol","Name","Relevance","Footprint","Device","SymbolName","DeviceName"},
               "unsupported marker properties")
        _guard(all("partId" not in attrs[by_key[uid,k]] for k in attrs0),
               "explicit host ATTR partId requires a new audited mapping")
        move(h,v,partId=item["part"],rotation=row["angle"])
        for key,now in (("Symbol",item["symbol"]),("Device",item["device"])):
            idx=by_key[uid,key]
            val=attrs[idx]
            _guard(not val.get("valueVisible") and not val.get("keyVisible"),
                   "cannot replace displayed attribute")
            move(attr_heads[idx],val,value=now)
            title=key+"Name"
            if title in attrs0:
                idx=by_key[uid,title]
                val=attrs[idx]
                old=json.loads(val["value"])
                _guard(not val.get("valueVisible") and not val.get("keyVisible")and
                       old["name"]=="Netport-BI"and old["uuid"]==attrs0[key]and
                       set(old)<={"name","uuid","source"},"stale lookup")
                move(attr_heads[idx],val,value=_pack(dict(name="Netport-"+mode,uuid=now,source="")))
        proof.append(dict(marker=uid,mode=mode,origin=list(base["xy"]),net=base["net"],
                          before=base["angle"],after=row["angle"]))
    maximum=max(h['ticket']for h,v in stream(page)if type(h.get("ticket"))is int)
    edits=b"".join(_record(dict(h,ticket=maximum+i),v)
                   for i,(uid,(h,v,_)) in enumerate(sorted(pending.items()),1))
    syms=b"".join(z["symlines"]for z in made.values())
    devs=b"".join(z["devlines"]for z in made.values())
    at_sym=min(pos for (d,_),pos in starts.items()if d!="SYMBOL")
    at_dev=min(pos for (d,_),pos in starts.items()if d in ("BLOB","SCH_PAGE"))
    _guard(0<at_sym<at_dev<len(raw),"missing insertion anchor")
    result,insertions=splice(raw,{at_sym:("symbols",syms),at_dev:("devices",devs),
                                   len(raw):("instances",edits)})
    return result,dict(marks=proof,insertions=insertions,
                       changes={k:names for k,(_,_,names)in pending.items()},
                       ids={mode:{k:cell[k]for k in ("symbol","device","part")}
                            for mode,cell in made.items()})


def verify_variant(source, result, proof, targets):
    """Trace exact byte reversibility and whitelist only directional instance fields."""
    raw,prior,_=_groups(source)
    fresh,now,_=_groups(result)
    _guard(restore(fresh, proof["insertions"])==raw,"source variant changed outside insertions")
    _guard(set(targets)=={row["marker"] for row in proof["marks"]} and
           len(proof["marks"])==len(targets),"incomplete changes")
    sheet,=[k for k in prior if k[0]=="SCH_PAGE"]
    old_fields,_,_=_field_index(list(prior[sheet].values()))
    added=set()
    for mode,item in proof["ids"].items():
        # Recreate from the sealed BI seed. This checks the entire cell including
        # hidden part associations rather than just the display name.
        original,={old_fields[u]["Symbol"] for u,r in targets.items() if r["kind"]==mode}
        expected=_symbol(list(prior["SYMBOL",original].values()),sheet[1],mode,
                         _guid("offline",sheet[1]))
        _guard(all(expected[k]==item[k] for k in ("symbol","device","part")),
               "unbound identity")
        for kind,code in (("SYMBOL","symlines"),("DEVICE","devlines")):
            payload=b"".join(_record(h,v) for h,v in now[kind,item[kind.lower()]].values())
            _guard(payload==expected[code],"unexpected symbol record or hidden dependency")
        key="SYMBOL",item["symbol"]
        facts=study_symbol(list(now[key].values()),mode,own=True)
        _guard(facts["part"]==item["part"],"wrong local part")
        added.add(key)
        key="DEVICE",item["device"]
        tmp=list(now[key].values())
        _guard(len(tmp)==2 and tmp[0][1]["docType"]=="DEVICE" and tmp[1][0]["type"]=="META",
               "unexpected device document")
        v=tmp[1][1]
        attrib=v["attributes"]
        _guard(v["source"]==""and v["title"]=="Netport-"+mode
               and attrib["Symbol"]==item["symbol"] and not attrib.get("Global Net Name")
               and not attrib.get("Footprint") and not attrib.get("Supplier Part")
               and json.loads(attrib["SymbolName"])=={"name":v["title"],"uuid":item["symbol"],"source":""},
               "unresolved or external device")
        added.add(key)
    _guard(set(now)-set(prior)==added and set(prior)<=set(now) and
           all(now[k]==prior[k] for k in prior if k[0]!="SCH_PAGE"), "existing libraries changed")
    src,dst=prior[sheet],now[sheet]
    _guard(src.keys()==dst.keys(),"sheet object census changed")
    real={}
    for key,(head,v) in src.items():
        hdr,b=dst[key]
        if (head,v)==(hdr,b):
            continue
        kind,uid=key
        changed=sorted(k for k in set(v)|set(b) if v.get(k)!=b.get(k))
        ref=uid if kind=="COMPONENT" else v.get("parentId")
        _guard(ref in targets and head.get("ticket",-1)<hdr["ticket"]and
               dict(head,ticket=hdr["ticket"])==hdr,"unexpected host or header change")
        rule=targets[ref]
        ids=proof["ids"][rule["kind"]]
        if kind=="COMPONENT":
            _guard(set(changed)<={"partId","rotation"} and b["partId"]==ids["part"] and
                   b["rotation"]==rule["angle"] and b["y"]==v["y"] and b["x"]==v["x"],
                   "unapproved component delta")
        else:
            keyattr=b.get("key","")
            _guard(kind=="ATTR" and changed==["value"] and
                   keyattr in ("Symbol","Device","SymbolName","DeviceName"),"unapproved field")
            family=keyattr.removesuffix("Name").lower()
            if keyattr.endswith("Name"):
                _guard(json.loads(b["value"])=={"name":"Netport-"+rule["kind"],
                       "uuid":ids[family],"source":""},"lookup drift")
            else:
                _guard(b["value"]==ids[family],"library binding drift")
        real[uid]=changed
    _guard(real==proof["changes"],"operation log mismatch")
    host_fields,_,_=_field_index(list(dst.values()))
    for uid,rule in targets.items():
        entry=proof["ids"][rule["kind"]]
        _guard(host_fields[uid]["Name"]==rule["net"] and
               host_fields[uid]["Device"]==entry["device"] and
               host_fields[uid]["Symbol"]==entry["symbol"] and
               dst["COMPONENT",uid][1]["partId"]==entry["part"],"unbound terminal")
    return len(targets)
