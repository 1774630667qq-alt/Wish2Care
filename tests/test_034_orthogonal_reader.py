"""Exercise the independent schematic reader with no EDA session or CAD writes."""

from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

import pytest

from eda_adapter.schematic_drawing import Drawing, _more, _pieces
from eda_adapter.schematic_labels import value_for
from eda_adapter.schematic_terminals import _box_at, _choose, _segments, _within
from tools.eda_boundary import orthogonal_audit as audit
from tools.eda_boundary.schematic_certificate import conductor_map, grid
from tools.eda_boundary.schematic_roles import _circuit
from wish2care.catalog import CATALOG


def _wire(uid, name, a, b, *, visible=True):
    attrs = dict(key="NET", parentId=uid, value=name, valueVisible=visible,
                 x=a[0] if visible else None, y=a[1] if visible else None,
                 keyVisible=False, rotation=0)
    return [
        (dict(type="WIRE", id=uid), {}),
        (dict(type="ATTR", id="net_"+uid), attrs),
        (dict(type="LINE", id="line_"+uid), dict(lineGroup=uid, startX=a[0],
              startY=a[1], endX=b[0], endY=b[1])),
    ]


def _junction(name="BAT_ADC", visible=False):
    return (_wire("one", "BAT_ADC", (110,300), (110,340)) +
            _wire("two", name, (110,315), (160,315), visible=visible))


def _facts(monkeypatch, rows, boxes=None):
    monkeypatch.setattr(audit, "effective_records", lambda *_: rows)
    monkeypatch.setattr(audit, "_boxes", lambda *_: boxes or {})
    return audit._facts(Path("fixture.esch2"))


@pytest.mark.parametrize("line", [
    ((0,0),(5,5)), ((0,0),(0,0)), ((0,1),(0,5)), ((0,0),(2000,0)),
    ((False,0),(0,5)), ((0,0),(0,4.99999)),
])
def test_reject_invalid_grid_segment(line):
    with pytest.raises(ValueError, match="Manhattan"):
        list(grid(*line))


def test_real_t_and_distinct_same_name_island(monkeypatch):
    rows = _junction() + _wire("three","BAT_ADC",(190,310),(230,310))
    got = _facts(monkeypatch, rows)
    assert len(set(got["node"].values())) == got["visible"] == 2
    assert got["edges"][(110,315)] == {(110,310),(110,320),(115,315)}
    assert got["active"]["net_two"] == ("two","BAT_ADC")
    assert got["node"][(160,315)] != got["node"][(190,310)]


def test_touching_labels_cannot_define_a_short():
    with pytest.raises(ValueError,match="short"):
        conductor_map(_junction("GND"))


def test_duplicate_and_unlabelled_wire():
    rows = _junction()
    with pytest.raises(ValueError,match="duplicate wire"):
        conductor_map(rows + [rows[0]])
    with pytest.raises(ValueError,match="missing or reused"):
        conductor_map(rows[:1] + rows[2:])
    with pytest.raises(ValueError,match="duplicate NET"):
        conductor_map(rows + [rows[1]])
    # The second wire has a disconnected segment under its original identity.
    with pytest.raises(ValueError):
        conductor_map(rows + [_wire("two","BAT_ADC",(200,310),(225,310))[-1]])


@pytest.mark.parametrize("fault",["both","neither","hidden_xy","empty_visible","outside",
                                  "line_through_body","body_overlap"])
def test_annotation_and_symbol_fail_closed(monkeypatch, fault):
    rows = _junction(visible=(fault=="both"))
    boxes = {}
    if fault=="neither":
        rows[1][1].update(valueVisible=False,x=None,y=None)
    elif fault=="hidden_xy":
        rows[4][1].update(x=140,y=310)
    elif fault=="empty_visible":
        rows[1][1].update(y=None)
    elif fault=="outside":
        rows[-1][1].update(endX=1080)
    elif fault=="line_through_body":
        boxes = {"r": (120,305,145,325)}
    elif fault=="body_overlap":
        boxes = {"r": (200,350,230,380),"c": (210,355,235,380)}
    with pytest.raises(ValueError):
        _facts(monkeypatch, rows, boxes)


def test_splitting_preserves_only_the_existing_grid():
    paths = [[(100,300),(100,320),(110,320)]]
    before = set(grid((100,300),(100,320))) | set(grid((100,320),(110,320)))
    _more(paths, 6)
    assert len(paths)==6 and sum(map(_pieces, paths))==6
    assert set(p for q in paths for p in q)==before
    with pytest.raises(ValueError,match="too few edges"):
        _more(paths, 7)


def test_drawing_rejects_net_and_port_changes():
    d = object.__new__(Drawing)
    d.net = {"R4.2":"BAT_ADC", "R5.1":"BAT_ADC", "R5.2":"GND"}
    d.xy = {"R4.2":(100,320), "R5.1":(100,300), "R5.2":(100,280)}
    d.paths,d.ports,d.handled = defaultdict(list),defaultdict(list),set()
    d.path("R4.2", "R5.1")
    with pytest.raises(ValueError,match="cross-net"):
        d.path("R4.2", "R5.2")
    with pytest.raises(ValueError,match="cross-net"):
        d.path("R4.2", "R5.1", net="GND")
    d.mark("BAT_ADC",(150,310))
    with pytest.raises(ValueError,match="repeated marker"):
        d.mark("BAT_ADC",(150,310))
    with pytest.raises(ValueError,match="invent"):
        d._render_ports("BAT_ADC", [])
    with pytest.raises(ValueError,match="missing"):
        d._render_ports("BAT_ADC", ["uid","uid2"])


def test_port_box_is_relative_to_attachment_and_flag_never_rotates():
    body = dict(x=300, y=310, rotation=180)
    assert _box_at((300,305,325,315),body,(200,310),0)==(175,305,200,315)
    assert _within((95,250,1075,728))
    assert not _within((95,250,1075,729))
    assert _segments([(100,300),(100,305),(100,310),(105,310),(110,310)]) == [
        (100,300),(100,310),(110,310)]
    with pytest.raises(ValueError,match="flag"):
        _choose(body,(300,305,325,315),False,[],{})


def test_contact_direction_not_net_spelling():
    tables = [_circuit(name) for name in ("CareCore-Hub","CareSentinel-Wet","CarePager-Mate")]
    roles = Counter(v[0] for table in tables for v in table.values())
    assert roles == {"IN":17,"OUT":16,"BI":4,"RESERVED":3}
    hub,wet,pager = tables
    for pins, table, expected in (
        ("U4.1", hub,"IN"), ("U4.4",hub,"OUT"), ("U4.3 U4.2",hub,"OUT"),
        ("R6.2 U3.1",wet,"BI"), ("R7.2 U3.4",wet,"BI"), ("R3.1",wet,"RESERVED"),
        ("R10.1 Q1.1",wet,"OUT"), ("R4.2 R5.1",wet,"IN"), ("R9.1",pager,"RESERVED"),
        ("R8.2 C5.1 SW1.1 SW1.2",pager,"IN"),
    ):
        assert table[frozenset(pins.split())][0] == expected
    with pytest.raises(ValueError,match="unknown"):
        _circuit("unknown")


def test_graph_pose_does_not_hide_electrical_changes():
    page = dict(uuid="S", sch="U", nets={"R5.1":"VBAT"},
                devices={"R5":dict(component="C",supplier="C25803",xy=[0,1],angle=0)},
                pins={"x":dict(role="R5.1",id="p",nc=False,xy=(5,10))})
    changed = deepcopy(page)
    changed["devices"]["R5"].update(xy=[4,2],angle=270)
    assert audit._canonical(page)==audit._canonical(changed)
    changed["pins"]["x"]["nc"]=True
    assert audit._canonical(page)!=audit._canonical(changed)
    changed["pins"]["x"]["nc"]=False
    changed["devices"]["R5"]["supplier"]="C25804"
    assert audit._canonical(page)!=audit._canonical(changed)


def _resistor(sku, code, value):
    return {"Supplier Part":sku, "Supplier":"LCSC", "Manufacturer":"UNI-ROYAL(厚声)",
            "Supplier Footprint":"0603", "Tolerance":"±1%",
            "Manufacturer Part":"0603WAF"+code+"T5E",
            "LCSC Part Name":value.replace("k","K")+"("+code+") ±1% 编带"}


@pytest.mark.parametrize(("sku","code","value"), [
    ("C21190","1001","1kΩ"), ("C22809","1502","15kΩ"), ("C23138","3300","330Ω"),
    ("C22775","1000","100Ω"), ("C23162","4701","4.7kΩ"),
])
def test_value_patch_requires_all_bom_facts(sku,code,value):
    row = _resistor(sku,code,value)
    assert value_for(row,CATALOG)==value
    assert value_for({**row,"Supplier Part":"unknown"},CATALOG) is None
    for key, other in (("Tolerance","±5%"),("Supplier Footprint","0402"),("Value","1MΩ"),
                       ("Manufacturer Part","999"),("LCSC Part Name","999")):
        with pytest.raises(ValueError):
            value_for({**row,key:other},CATALOG)
