"""Deny unbound CAD overrides even if a caller recomputes a tampered tail SHA."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from eda_adapter.verified_values import _index, proposal
from tools.eda_boundary.snapshot_binding import _verify_board_append


def _fixture(tmp_path, tamper):
    ids = ["a", "b", "c", "d"]
    parts = {f"R{i}": {"component": k, "uid":"u"+k, "channel":"c"+k, "value":"100k"}
             for i,k in enumerate(ids, 1)}
    original = [({"type":"DOCHEAD","id":"doc","ticket":1},{"docType":"PCB"})]
    for i, k in enumerate(ids, 2):
        original.append(({"type":"COMPONENT","id":k,"ticket":i},
                         {"attrs":{"Unique ID":"u"+k, "Channel ID":"c"+k}, "locked":True,
                          "x":i+1, "zIndex":-1}))
    tail = deepcopy(original[1:])
    for i, (h, b) in enumerate(tail, 6):
        h["ticket"] = i
        b["attrs"]["Value"] = "100k"
    first, body = tail[0]
    if tamper == "lock":
        body["locked"] = False
    if tamper == "x":
        body["x"] += .1
    if tamper == "uid":
        body["attrs"]["Unique ID"] = "uc"
    if tamper == "channel":
        parts["R2"]["channel"] = "wrong"
    if tamper == "z":
        body["zIndex"] += 1
    if tamper == "value":
        body["attrs"]["Value"] = "10k"
    if tamper == "designator":
        body["attrs"]["Designator"] = "R3"
    if tamper == "ticket":
        first["ticket"] += 5
    if tamper == "duplicate":
        parts["R2"]["component"] = "a"
    if tamper == "missing":
        del tail[-1]
    def pack(values):
        return b"|\n".join((json.dumps(h)+"||"+json.dumps(b)).encode() for h,b in values)
    head = pack(original)
    extra = b"|\n"+pack(tail)+b"|\n"
    file = tmp_path/"PCB2.epcb2"
    file.write_bytes(head+extra)
    before = sha256(head).hexdigest()
    now = sha256(head+extra).hexdigest()
    if tamper == "prefix":
        file.write_bytes(head.replace(b'"x": 3',b'"x": 4')+extra)
        now = sha256(file.read_bytes()).hexdigest()
    proof = {"before":before,"after":now,"prefix_bytes":len(head),"tail_sha256":sha256(extra).hexdigest(),
             "changed":4,"new_tickets":[6,9],"attribute":"COMPONENT.attrs.Value",
             "printed_attributes_changed":0,"native_drc":None,"release":tamper == "claim"}
    return file,2,before,now,proof,parts


def test_exact_append_has_no_production_claim(tmp_path):
    args = _fixture(tmp_path,None)
    raw = args[0].read_bytes()
    assert _verify_board_append(*args) is None
    assert raw == args[0].read_bytes()


@pytest.mark.parametrize("tamper", ["lock","x","uid","channel","z","value","designator","ticket",
                                    "duplicate","missing","claim","prefix"])
def test_metadata_only_rejects_other_semantics(tmp_path, tamper):
    args = _fixture(tmp_path,tamper)
    before = args[0].read_bytes()
    with pytest.raises(ValueError):
        _verify_board_append(*args)
    assert args[0].read_bytes() == before


@pytest.mark.parametrize("board", [False, True, 0, 4, 2.0, "2"])
def test_invalid_board_never_opens_input(tmp_path, board):
    with pytest.raises(ValueError, match="bad PCB number"):
        proposal(tmp_path/"PCB2.epcb2",board,"f"*64,"unbound",{})


def test_bad_hash_or_duplicate_identity(tmp_path):
    with pytest.raises(ValueError, match="duplicate live"):
        _index([({"type":"COMPONENT","id":5},{}),({"type":"COMPONENT","id":"5"},{})])
    fake = tmp_path/"PCB2.epcb2"
    fake.write_bytes(b'{}')
    with pytest.raises(ValueError,match="different baseline"):
        proposal(fake,2,"0"*64,"ignored",{})
    assert fake.read_bytes() == b'{}'
