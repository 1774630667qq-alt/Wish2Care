import pytest

from tools.eda_boundary.normalize_staging_format import append_records, fix_record_boundaries, normalize


HEAD = b'{"type":"VIA","ticket":31476,"id":"17a8cce6def2f81f"}||'
FILL = '{"type":"FILL","ticket":90000,"id":"GND_TOP_PCB3"}||{"netName":"GND"}|'


@pytest.mark.parametrize("payload", [b"", b'{"parent":null}', b'{"text":"A||B"}'])
def test_transition_from_eof_to_interior_preserves_bytes(payload):
    bare = HEAD + payload
    assert fix_record_boundaries(bare) == (bare, [])
    joined = append_records(bare, [FILL])
    assert joined == bare + b"|\n" + FILL.encode() + b"\n"
    assert fix_record_boundaries(joined) == (joined, [])


def test_empty_operations_keep_their_separator_and_no_defaults(tmp_path):
    path = tmp_path / "PCB3.epcb2"
    original = HEAD + b"|\n" + HEAD + b"\n" + FILL.encode() + b"\n"
    path.write_bytes(original)
    assert normalize(path, boundaries_only=True) == 1
    assert path.read_bytes().splitlines() == [HEAD + b"|", HEAD + b"|", FILL.encode()]
    assert normalize(path, boundaries_only=True) == 0


def test_repair_preserves_header_literals_and_crlf():
    row = b'{"type":"LINE","id":"x||y"}||{"locked":true}'
    assert fix_record_boundaries(row + b"\r\n") == (row + b"|\r\n", [1])


@pytest.mark.parametrize("bad", [b"not-json", HEAD + b"{", b'{"type":"LINE"}||'])
def test_truncated_records_are_not_silently_patched(tmp_path, bad):
    path = tmp_path / "preview.epcb2"
    path.write_bytes(HEAD + b"\n" + bad + b"\n")
    with pytest.raises(ValueError, match="line 2"):
        normalize(path, boundaries_only=True)
    assert path.read_bytes() == HEAD + b"\n" + bad + b"\n"
