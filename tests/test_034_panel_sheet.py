"""Unit fixtures exercise transforms only; they are NOT real glyphs or release evidence."""
from copy import deepcopy
from hashlib import sha256

import pytest

from eda_adapter.native_panel_sheet import BASIS, OFFSET, _position, _project, build, overlay
from eda_adapter.panel_synthesizer import build_panel_records
from tools.eda_boundary.native_records import parse_record
from tools.eda_boundary.panel_print_readback import _caption_box, _inverse_path, logical_rows


def _fixture():
    rows = [parse_record(r) for r in build_panel_records()]
    text = {b["name"]: (h, b) for h, b in rows if h["type"] == "STRING"}
    runs = {}
    for name, (h, b) in text.items():
        run = {"text": b["value"], "weight": b["fontWeight"], "size100": b["fontSize"],
               "em": 1000, "font_sha256": "a"*64, "id":h["id"], "glyphs":[]}
        for i, c in enumerate(b["value"]):
            # Each square is an isolated test shape, not a replacement font cache.
            ring = [0.,0., 500.,0., 500.,750., 0.,750., 0.,0.]
            run["glyphs"].append({"cp":ord(c),"glyph":i+1,"start":i*560,
                                  "advance":560,"rings":[] if c.isspace() else [ring]})
        run["advance"] = len(run["glyphs"])*560
        runs[name] = run
    assert len(runs) == 14
    return rows, {"family":"Noto Sans SC", "generator":"WPF GlyphTypeface.GetGlyphOutline",
                  "native_eda":False,"flatten_per_em":.0004,"runs":runs}


def test_sheet_and_die_are_independent_and_arc_direction_is_reflected():
    rows, proof = _fixture()
    saved = deepcopy(rows)
    sheet = overlay(rows, proof)
    assert saved == rows
    canvas, = [b for h, b in sheet if h["type"] == "CANVAS"]
    assert (canvas["width"], canvas["height"]) == ("200mm", "300mm")
    assert (canvas["orderWidth"], canvas["orderHeight"]) == ("85mm", "60mm")
    restored = logical_rows(sheet)
    for (h, b), (r, a), (n, u) in zip(rows, restored, sheet):
        assert h == r == n
        if h["type"] == "STRING":
            assert a["path"] == u["path"]
            x, y, x2, y2 = _caption_box(a)
            assert x < x2 and y < y2
            a["path"] = []
            a["fontFamily"] = b["fontFamily"]
        if h["type"] == "POLY":
            assert u["matrix"] == BASIS
            for orig, dest in zip(b["ploys"], u["ploys"]):
                assert _inverse_path(dest) == _position(dest, undo=True) == orig
                for i, op in enumerate(orig):
                    if op == "A":
                        assert orig[i+5] + dest[i+5] == 1
        assert b == a
    shifted = [b for h,b in sheet if b.get("name") == "ACK_BUN"][0]["ploys"][0]
    assert shifted[0] == pytest.approx(196.85 + OFFSET[0])
    assert shifted[1] == pytest.approx(-118.11 - OFFSET[1])


@pytest.mark.parametrize("bad", ["y", "ellipse", "arcFlag", "open", "command", "nan"])
def test_unknown_shapes_do_not_pass_geom_readback(bad):
    shape = [1.,2.,"A",3.,3.,0,1,1,4.,5.,"Z"]
    good = _position(shape)
    if bad == "y":
        good[1] *= -1
    elif bad == "ellipse":
        good[3] = 8.
    elif bad == "arcFlag":
        good[7] = 2
    elif bad == "open":
        good.pop()
    elif bad == "command":
        good[2] = "Q"
    else:
        good[0] = float("nan")
    with pytest.raises(ValueError):
        _inverse_path(good)


@pytest.mark.parametrize("bad", ["input", "edit", "hide", "symbol", "space", "affine",
                                  "canvas", "missing", "weight", "invalid_loop", "false_font"])
def test_caption_or_cardinality_tamper_is_rejected(bad):
    rows, proof = _fixture()
    h, b = next(r for r in rows if r[0]["type"] == "STRING" and " " in r[1]["value"])
    run = proof["runs"][b["name"]]
    if bad == "input":
        b["path"] = [[0,0]]
    if bad == "edit":
        b["value"] += "x"
    if bad == "symbol":
        run["glyphs"][0]["glyph"] = 0
    if bad == "space":
        run["glyphs"][b["value"].index(" ")]["rings"] = [[0,0,0,1,1,1,0,0]]
    if bad == "weight":
        run["weight"] = -1
    if bad == "false_font":
        run["font_sha256"] = "c"*64
    with pytest.raises(ValueError):
        shifted = overlay(rows, proof)
        name = b["name"]
        caption = next(b for _, b in shifted if b.get("name") == name)
        if bad == "hide":
            caption["visible"] = False
        if bad == "affine":
            caption["matrix"][3] = 1
        if bad == "canvas":
            next(b for h,b in shifted if h["type"] == "CANVAS")["width"] = "85mm"
        if bad == "missing":
            shifted.remove(next(r for r in shifted if r[1].get("name") == name))
        if bad == "invalid_loop":
            caption["path"][0][-1] += 1
        logical_rows(shifted)


def test_both_sources_must_be_pinned(tmp_path):
    missing = tmp_path/"captions.json"
    original = tmp_path/"overlay.epan2"
    original.write_bytes(b"test")
    missing.write_bytes(b"{}")
    before = original.read_bytes()
    with pytest.raises(ValueError, match="pinned source"):
        build(original,sha256(before).hexdigest(),missing,"0"*64)
    assert original.read_bytes() == before and list(tmp_path.glob("*.epan2")) == [original]


def test_font_self_intersection_must_not_flip_winding():
    _, proof = _fixture()
    run = next(iter(proof["runs"].values()))
    run["glyphs"][0]["rings"] = [[0,0,4,4,0,4,4,0,0,0]]
    with pytest.raises(ValueError,match="conflicting glyph"):
        _project(run)
