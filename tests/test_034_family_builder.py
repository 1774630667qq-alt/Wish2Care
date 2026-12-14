"""No native session or original CAD required: strict cold-builder guards."""
import json
import sys

import pytest

from eda_adapter import family_builder as fb
from eda_adapter.pcb_layout_engine import _path_box, mounting_cuts
from eda_adapter.schematic_labels import _field_index, _hidden, value_for
from tools.eda_boundary.schematic_certificate import conductor_map, grid
from wish2care import cli
from wish2care.catalog import CATALOG


@pytest.fixture
def trial(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    monkeypatch.setattr(fb, "ROOT", root)
    for key in fb.LEGACY_LIVE:
        monkeypatch.delenv(key, raising=False)
    src = root / "sealed" / "snapshot"
    for rel in fb._standard_names() | {"native.eprj3"}:
        fb._put(src / rel, rel.encode())
    inventory = fb._index(src)
    assert len(inventory) == 17
    manifest = src.parent / "manifest.json"
    fb._put(manifest, fb._json({"release": False, "after": inventory}))
    return dict(source=src, source_sha256=fb._sha(manifest), destination=root / "new")


def test_null_parameters_fail_closed(monkeypatch, capsys):
    with pytest.raises(ValueError, match="--source"):
        fb.run()
    monkeypatch.setattr(sys, "argv", ["wish2care", "build-family-eda"])
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 2 and "--source" in capsys.readouterr().err


def test_destination_no_clobber(trial):
    marker = trial["destination"] / "test"
    fb._put(marker, b"keep")
    with pytest.raises(ValueError, match="fresh"):
        fb.run(**trial)
    assert marker.read_bytes() == b"keep" and list(marker.parent.iterdir()) == [marker]


@pytest.mark.parametrize("kind", ["escape", "source", "nested", "report", "protected", "bad-hash",
                                  "missing", "changed", "aborted", "live"])
def test_no_desired_target_on_preflight_failure(trial, kind, monkeypatch):
    source = trial["source"]
    root = source.parent.parent
    if kind == "escape":
        trial["destination"] = root / ".." / "elsewhere"
    elif kind == "source":
        trial["source"] = root.parent / "elsewhere"
    elif kind == "nested":
        trial["destination"] = source.parent / "new"
    elif kind == "report":
        trial["output"] = source / "overwrite.json"
    elif kind == "protected":
        trial["destination"] = root / "designs"
    elif kind == "bad-hash":
        trial["source_sha256"] = "0" * 64
    elif kind == "missing":
        (source / "pcb/PCB2.epcb2").unlink()
    elif kind == "changed":
        (source / "native.eprj3").write_bytes(b"changed")
    elif kind == "aborted":
        fb._put(source.parent / "ABORTED.json", b"{}")
    elif kind == "live":
        monkeypatch.setenv("WISH2CARE_EDA_SESSION", "only-a-test")
    with pytest.raises(ValueError):
        fb.run(**trial)
    assert not (root / "new").exists() and not (source / "overwrite.json").exists()


def test_partial_is_preserved_but_never_a_complete_source(trial, monkeypatch):
    dest = trial["destination"]

    def fail(source, destination, index, project):
        fb._put(destination / "stage" / project, b"partial")
        raise RuntimeError("simulated")

    monkeypatch.setattr(fb, "_assemble", fail)
    with pytest.raises(RuntimeError, match="simulated"):
        fb.run(**trial)
    assert (dest / "stage/native.eprj3").read_bytes() == b"partial"
    assert json.loads((dest / "ABORTED.json").read_bytes())["release"] is False
    assert not (dest / "manifest.json").exists() and not (dest / "build-summary.json").exists()
    with pytest.raises(ValueError, match="fresh"):
        fb.run(**trial)


def test_window_must_be_uniquely_bound_and_live(trial):
    project = trial["source"] / "native.eprj3"
    digest = fb._sha(project)
    created = dict(sessionId="test", renderId=42, path=str(project), headless=False)
    active = dict(created, status="alive", origin="cli")

    def guard(rows, n=1, receipt=created):
        return fb.verify_visible_identity(receipt, rows, project, digest, n)

    assert guard([active]) == "test"
    for rows in ([], [active, active], *([dict(active, **{key: value})] for key, value in
                  [("renderId", 41), ("sessionId", "other"), ("path", str(project.parent)),
                   ("headless", True), ("origin", "user"), ("status", "closed")])):
        with pytest.raises(ValueError):
            guard(rows)
    for n in (0, 2, True):
        with pytest.raises(ValueError):
            guard([active], n)
    with pytest.raises(ValueError):
        guard([active], receipt=dict(created, path=str(project.parent)))
    project.write_bytes(b"not original")
    with pytest.raises(ValueError, match="drift"):
        guard([active])


def wire(uid, x, name="GND"):
    return [({"type":"WIRE", "id":uid}, {}),
            ({"type":"ATTR", "id":"label_"+uid}, {"key":"NET", "parentId":uid, "value":name}),
            ({"type":"LINE", "id":"seg_"+uid},
             {"lineGroup":uid,"startX":x,"endX":x+10,"startY":0,"endY":0})]


def test_islands_assignment_not_visibility():
    a, b, c = wire("a",0), wire("b",10), wire("c",30)
    _, groups, labels, _ = conductor_map(a+b+c)
    assert len(groups) == 2 and len(labels) == 3
    attr = b[1][1]
    b[1] = (b[1][0], _hidden(attr))
    assert conductor_map(a+b+c)[2] == labels and b[1][1]["parentId"] == "b"
    for broken in [a+a, a+wire("c",10,"VSYS"), a+[b[0],b[2]], a+[a[1]], [a[0],c[1],a[2]]]:
        with pytest.raises(ValueError):
            conductor_map(broken)
    with pytest.raises(ValueError):
        _field_index([a[1],a[1]])
    with pytest.raises(ValueError):
        list(grid((0,0),(5,5)))


def test_source_value_cannot_override_identity():
    attrs = {"Supplier Part":"C21190", "Manufacturer":"UNI-ROYAL(厚声)", "Supplier":"LCSC",
             "Supplier Footprint":"0603", "Manufacturer Part":"0603WAF1001T5E",
             "LCSC Part Name":"1KΩ(1001) ±1% 编带"}
    assert value_for(attrs,CATALOG) == "1kΩ"
    for k,v in [("Manufacturer Part", "0603WAF1000T5E"), ("Tolerance","5%"),
                ("Supplier Footprint","0805"), ("LCSC Part Name","1KΩ(1000) ±1% 编带")]:
        with pytest.raises(ValueError):
            value_for({**attrs,k:v}, CATALOG)
    assert value_for({"Supplier Part":"not-in-scope"}, CATALOG) is None


def test_mechanical_cut_not_decoration_or_copper():
    fill = dict(layerId=12, netName="", fillStyle="SOLID",
                path=[["CIRCLE",3/.0254,3/.0254,1.6/.0254]])
    real = ({"type":"FILL","id":"cut"},fill)
    assert len(mounting_cuts([real],40,30)) == 1
    assert not mounting_cuts([(real[0],dict(fill,layerId=3))],40,30)
    for args in ([real,real], [(real[0],dict(fill,netName="GND"))],
                 [(real[0],dict(fill,path=[["CIRCLE",0,0,1.6]]))]):
        with pytest.raises(ValueError):
            mounting_cuts(args,40,30)
    assert _path_box([[0,0,"L",5,0,5,5,0,5,"Z"]]).area == 25
    for invalid in (["ARC",0,1,2,3,4,5], [[0,0,4,0,0,4],[1,1,2,1,1,2]], [0,0,0,2,0,4]):
        with pytest.raises(ValueError):
            _path_box(invalid)
