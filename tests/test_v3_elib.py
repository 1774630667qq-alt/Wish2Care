"""Offline CAD-Q2 edge cases with measured EasyEDA component records."""
from __future__ import annotations

import json
import sqlite3

import pytest

from tools.eda_boundary.v3_elib import (
    _offer, _pads, _pins, _xh_geometry, elib_qualification, lookup_bom,
)


# The C146126 footprint is out of order. Its published Pitch says 2.5mm,
# but its three signal lands are on a 100 mil grid. 4 and 5 are hold-downs.
def test_legacy_xh_uses_pin_order_and_excludes_hold_downs():
    pads = {k: {"x_mil": x, "y_mil": y} for k, x, y in (
        ("3", 99.995, -105.315), ("5", 226.005, 105.315), ("4", -226.005, 105.315),
        ("2", -0.005, -105.315), ("1", -100.005, -105.315),
    )}
    result = _xh_geometry(pads, 3)
    assert result["span_mm"] == 5.08
    assert result["adjacent_mm"] == [2.54, 2.54]
    assert result["pitch_254_ok"] and not result["pitch_250_ok"]


def test_xh_middle_pin_shift_fails_even_if_total_span_is_correct():
    pads = _pads('''
["PAD","e27",0,"",1,"1",-98.4,134.2,0,null,["RECT",51.2,177.2],[],0,0,90,1,0,2,2,0,0,0]
["PAD","e28",0,"",1,"2",0,134.2,0,null,["RECT",51.2,177.2],[],0,0,90,1,0,2,2,0,0,0]
["PAD","e29",0,"",1,"3",98.4,134.2,0,null,["RECT",51.2,177.2],[],0,0,90,1,0,2,2,0,0,0]
["PAD","e30",0,"",1,"4",-224.4,-134.2,0,null,["RECT",70.9,153.5],[],0,0,90,1,0,2,2,0,0,0]
["PAD","e31",0,"",1,"5",224.4,-134.2,0,null,["RECT",70.9,153.5],[],0,0,90,1,0,2,2,0,0,0]
''')
    good = _xh_geometry(pads, 3)
    assert good["pitch_250_ok"] and good["adjacent_mm"] == [2.49936, 2.49936]
    pads["2"]["x_mil"] += 1
    shifted = _xh_geometry(pads, 3)
    assert shifted["span_mm"] == good["span_mm"] == 4.99872
    assert not shifted["pitch_250_ok"]


def test_xh_euclidean_distance_and_inclusive_tolerance():
    # In a rotated footprint neither axis delta is the actual pitch.
    for pitch, accepted in ((2.49, True), (2.51, True), (2.510001, False)):
        mil = pitch / 0.0254
        pads = {"1": {"x_mil": 0, "y_mil": 0}, "2": {"x_mil": mil * 0.6, "y_mil": mil * 0.8}}
        assert _xh_geometry(pads, 2)["pitch_250_ok"] is accepted


def test_hdc_ep_number_is_not_the_pin_flag_or_a_ground_alias():
    symbol = '''
["PIN","e8",1,1,-40,0,10,0,null,0,0,1]
["ATTR","e9","e8","NAME","GND",false,true,-26.3,-5.91498,0,"st3",0]
["ATTR","e10","e8","NUMBER","2",false,true,-30.5,-0.91498,0,"st4",0]
["PIN","e28",1,1,40,15,10,180,null,0,0,1]
["ATTR","e29","e28","NAME","EP",false,true,28,10.08502,0,"st4",0]
["ATTR","e30","e28","NUMBER","7",false,true,30,14.08502,0,"st3",0]
'''
    assert _pins(symbol) == {"2": "GND", "7": "EP"}
    with pytest.raises(ValueError, match="duplicate PIN number"):
        _pins(symbol.replace('"7"', '"2"'))
    ep = '["PAD","e9",0,"",1,"7",0,0,0,null,["RECT",59.1,94.5],[],0,0,90,1,0,2,2,0,0,0]'
    with pytest.raises(ValueError, match="PAD number"):
        _pads(ep + "\n" + ep.replace('"e9"', '"e10"'))


def test_offer_cannot_be_reused_after_mpn_change():
    with pytest.raises(ValueError, match="C485517"):
        _offer("C485517", "ME6211C33M5G-N")


def test_missing_library_fails_without_creating_sqlite_file(tmp_path):
    file = tmp_path / "missing.elib"
    report = elib_qualification(file)
    assert json.loads(json.dumps(report))["ok"] is False
    assert report["error"] and not report["parts"]
    with pytest.raises(sqlite3.OperationalError):
        lookup_bom(["C82227"], file)
    assert not file.exists()
