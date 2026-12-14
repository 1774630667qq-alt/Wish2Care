"""Pure direction, anchoring, identity and rollback checks. No vendor process."""

from copy import deepcopy
from hashlib import sha256
import pytest

from eda_adapter.schematic_signal_ports import _symbol, restore, splice
from tools.eda_boundary.port_geometry import (FACTS, anchor, assignments, check_delta,
                                               envelope, study_symbol)


def _seed():
    rows=[]
    def add(kind,uid,**v):
        h={"type":kind,"id":uid}
        rows.append((h,v))
    add("DOCHEAD","d",docType="SYMBOL",uuid="old")
    add("META","META",source=FACTS["BI"][1]+"|local",docType=19,title="Netport-BI")
    add("PART","p",BBOX=[0,5,40,-5])
    add("PIN","leg",x=0,y=0,length=10,rotation=0,partId="p",yAxisDirection="up")
    add("POLY","poly",partId="p",closed=True,yAxisDirection="up",
        points=[dict(x=x,y=y) for x,y in ((10,0),(20,5),(30,5),(40,0),(30,-5),(20,-5),(10,0))])
    add("ATTR","binding",key="Symbol",value=FACTS["BI"][1],parentId="p",partId="p")
    for key,value in (("Pin Name","BI"),("Pin Number","1"),("Pin Type","BI")):
        add("ATTR",key,key=key,value=value,parentId="leg",partId="p")
    return rows


@pytest.mark.parametrize("angle",[0,90,180,270])
def test_same_pin_and_envelope_for_each_orientation(angle):
    inside=(180+angle)%360
    assert anchor("IN",inside)==anchor("BI",angle)==anchor("OUT",angle)
    assert envelope("IN",inside)==envelope("BI",angle)==envelope("OUT",angle)
    assert envelope("IN",angle)!=envelope("BI",angle)


@pytest.mark.parametrize("field,error",[
    ("pin","wrong pin"), ("offset","wrong pin"),("tombstone","non-live"),
    ("dangling","orphan"),("unknown","ambiguous"),("source","unexpected local"),("duplicate","duplicate port"),
    ("polygon","polygon"),("bbox","envelope"),("type","pin polarity"),("axis","plane"),
])
def test_fails_closed_for_bad_template(field,error):
    rows=_seed()
    if field=="pin":
        rows[3][1]["partId"]="other"
    elif field=="offset":
        rows[3][1]["x"]=10
    elif field=="unknown":
        rows.extend(rows[:1])
    elif field=="source":
        rows[1][1]["source"]="other"
    elif field=="duplicate":
        rows.append((dict(type="ATTR",id="new"),dict(rows[-1][1])))
    elif field=="polygon":
        rows[4][1]["points"][0]["y"]+=5
    elif field=="bbox":
        rows[2][1]["BBOX"][2]=45
    elif field=="dangling":
        rows[-1][1]["partId"]="foreign"
    elif field=="type":
        rows[-1][1]["value"]="OUT"
    elif field=="axis":
        rows[4][1].pop("yAxisDirection")
    elif field=="tombstone":
        rows.append((dict(type="PIN",id="tmp"),None))
    with pytest.raises(ValueError,match=error):
        study_symbol(rows,"BI")


def test_project_generated_cells_do_not_inherit_external_sources_or_ids():
    symbols=set()
    for page in ("front", "back"):
        for direction in ("IN","OUT"):
            out=_symbol(_seed(),page,direction,"187abc88aaf4891f")
            for field in ("symbol","part","device"):
                assert len(out[field])==16 and out[field] not in symbols
                symbols.add(out[field])
            assert b"external" not in out["symlines"]
            assert b'"partId":"p"' not in out["symlines"]
            assert out["symlines"].count(b'"partId":"'+out["part"].encode()+b'"')==6
            assert FACTS["BI"][1].encode() not in out["symlines"]
            assert b'"source":""' in out["symlines"] and b'"source":""' in out["devlines"]
            assert out["symbol"].encode() in out["devlines"]
            assert b'"Global Net Name"' not in out["devlines"]
            assert b'"rotation":180' in out["symlines"] if direction=="IN" else b'"rotation":0' in out["symlines"]


def test_splice_keeps_all_old_bytes_and_rejects_tampering():
    orig=b"header|\npage|\n"
    result,meta=splice(orig,{8:("symbols",b"local|\n"),len(orig):("patch",b"last|\n")})
    assert restore(result,meta)==orig
    assert sha256(restore(result,meta)).digest()==sha256(orig).digest()
    with pytest.raises(ValueError,match="checksum"):
        restore(result.replace(b"local",b"other"),meta)


def _world():
    m=dict(net="WIRE",alias=None,symbol="bi",type="Netport-BI",angle=0,
           board_global=False,direction="BI",xy=[5,10],node=[0,10])
    r=dict(net="WIRE",markers=["m"],contacts=["p"])
    page=dict(uuid="sheet",ports={"m":m},devices={},pins={"p":dict(role="U1.1")},regions=[r])
    graph=dict(totals={"ports":1},labels={},boards={"test":dict(pcb="board",cross_sheet=[],
               buses={"WIRE":[["sheet","m","BI",None,0]]},pages={"doc":page})})
    motion=dict(net="WIRE",page="doc",marker="m",observed="BI",intent="IN",contacts=["U1.1"],
                directional_symbol_confirmed=False)
    return graph,{"test":{"markers":[motion],"unresolved_directional_symbols":1}}


def test_not_just_a_title_or_a_same_net():
    old,roles=_world()
    targets=assignments(old,roles)
    assert targets["doc"]["m"]["angle"]==180
    result=deepcopy(old)
    port=result["boards"]["test"]["pages"]["doc"]["ports"]["m"]
    port.update(symbol="local",direction="IN",type="Netport-IN",angle=180)
    args=(old,result,targets,{("doc","IN"):"local"})
    with pytest.raises(ValueError,match="net index"):
        check_delta(*args)
    result["boards"]["test"]["buses"]["WIRE"]=[["sheet","m","IN",None,180]]
    assert check_delta(*args)=={"IN":1}
    for key,value in [("angle",0),("net","OTHER"),("xy",[10,10]),("alias","WIRE"),
                      ("symbol","replacement"),("board_global",True)]:
        was=port[key]
        port[key]=value
        with pytest.raises(ValueError):
            check_delta(*args)
        port[key]=was
    roles["test"]["markers"][0]["contacts"]=["U1.2"]
    with pytest.raises(ValueError,match="contact"):
        assignments(old,roles)
