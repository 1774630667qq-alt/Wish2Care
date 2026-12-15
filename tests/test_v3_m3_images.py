"""Native export receipts and malformed PNGs with freshly computed hashes."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import zlib

import pytest

from eda_adapter.v3.image_proof import verify_images


_T1 = Path(__file__).resolve().parents[1] / 'artifacts/v3/043-m3-native-macro-cad/evidence/t1_bedside/bedside'


def test_043_cold_open_t1_images():
    hashes = json.loads((_T1 / 'board.json').read_text(encoding='utf-8'))['cold']['images']
    report = verify_images(_T1, hashes)
    assert report['ok']
    for name, minimum in [('sheet.png', 2400), ('pcb.png', 1000)]:
        data = (_T1 / name).read_bytes()
        width, height = struct.unpack_from('>II', data, 16)
        assert width >= minimum
        assert report[name] == {'width': width, 'height': height, 'sha256': sha256(data).hexdigest()}


def _chunk(kind, body):
    return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))


def _png(stream, *, width=2400, bits=8, mode=6, extra=b''):
    header = struct.pack('>IIBBBBB', width, 40, bits, mode, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + _chunk(b'IHDR', header) + extra
            + _chunk(b'IDAT', stream[:6]) + _chunk(b'IDAT', stream[6:]) + _chunk(b'IEND', b''))


def _rgba(left=b'\x12\x34\x56\xff', right=b'\x56\x34\x12\xff'):
    # Up-filtered two-tone artwork. Equal gray averages must still be visible.
    return b'\x02' + (left * 1200 + right * 1200) + (b'\x02' + bytes(2400 * 4)) * 39


def _pair(folder, *, sheet=None, pcb=None):
    if sheet is None:
        sheet = _png(zlib.compress(_rgba()))
    if pcb is None:
        row = b'\x00' + bytes(64) + b'\xff' * 64
        pcb = _png(zlib.compress(row * 40), width=1024, mode=3, bits=1,
                   extra=_chunk(b'PLTE', b'\x00\x00\x00\xff\xff\xff'))
    (folder / 'sheet.png').write_bytes(sheet)
    (folder / 'pcb.png').write_bytes(pcb)
    return {'sheet.png': sha256(sheet).hexdigest(), 'pcb.png': sha256(pcb).hexdigest()}


def test_visible_up_filtered_and_packed_palette_exports(tmp_path):
    report = verify_images(tmp_path, _pair(tmp_path))
    assert report['sheet.png']['width'] == 2400
    assert report['pcb.png']['width'] == 1024
    assert json.loads(json.dumps(report)) == report


@pytest.mark.parametrize('name', ['sheet.png', 'pcb.png'])
def test_rejects_missing_and_stale_receipts(tmp_path, name):
    hashes = _pair(tmp_path)
    hashes[name] = '0' * 64
    with pytest.raises(ValueError, match='SHA-256'):
        verify_images(tmp_path, hashes)
    del hashes[name]
    with pytest.raises(ValueError, match='hashes'):
        verify_images(tmp_path, hashes)


def test_sheet_cannot_double_as_pcb_even_with_matching_hashes(tmp_path):
    sheet = _png(zlib.compress(_rgba()))
    with pytest.raises(ValueError, match='identical'):
        verify_images(tmp_path, _pair(tmp_path, sheet=sheet, pcb=sheet))


@pytest.mark.parametrize('name,width', [('sheet.png', 2399), ('pcb.png', 999)])
def test_rejects_small_actual_raster(tmp_path, name, width):
    row = b'\x00' + b'\x03\x04\x05' * (width // 2) + bytes((width - width // 2) * 3)
    data = _png(zlib.compress(row * 40), width=width, mode=2)
    hashes = _pair(tmp_path, **{name.split('.')[0]: data})
    with pytest.raises(ValueError, match='dimensions'):
        verify_images(tmp_path, hashes)


def test_alternating_single_pixel_lines_remain_visible(tmp_path):
    row = b'\x00' + b'\x00\x00\x00\xff\xff\xff' * 500
    pcb = _png(zlib.compress(row * 40), width=1000, mode=2)
    assert verify_images(tmp_path, _pair(tmp_path, pcb=pcb))['ok']


@pytest.mark.parametrize('left,right', [
    (b'\x00\x00\x00\xff', b'\x00\x00\x00\xff'),
    (b'\xf0\x22\x01\x00', b'\xaa\x44\x88\x00'),
])
def test_uniform_or_invisible_rgba_is_blank(tmp_path, left, right):
    hashes = _pair(tmp_path, sheet=_png(zlib.compress(_rgba(left, right))))
    with pytest.raises(ValueError, match='blank'):
        verify_images(tmp_path, hashes)


def test_palette_indices_must_map_to_visible_pixels(tmp_path):
    extra = _chunk(b'PLTE', b'\x01\x02\x03\x07\x08\x09') + _chunk(b'tRNS', b'\x00\x00')
    row = b'\x00' + b'\x00\x01' * 500
    pcb = _png(zlib.compress(row * 40), width=1000, mode=3, extra=extra)
    with pytest.raises(ValueError, match='blank'):
        verify_images(tmp_path, _pair(tmp_path, pcb=pcb))
    bad = _png(zlib.compress(row * 39 + row[:-1] + b'\x02'), width=1000, mode=3, extra=extra)
    with pytest.raises(ValueError, match='palette'):
        verify_images(tmp_path, _pair(tmp_path, pcb=bad))


def test_rejects_corrupt_chunk_and_truncated_container(tmp_path):
    sheet = _png(zlib.compress(_rgba()))
    damaged = bytearray(sheet)
    damaged[41] ^= 1
    for data, message in [(damaged, 'CRC'), (sheet[:-1], 'incomplete'), (sheet + b'x', 'terminator')]:
        with pytest.raises(ValueError, match=message):
            verify_images(tmp_path, _pair(tmp_path, sheet=data))


def test_valid_chunk_crcs_do_not_excuse_incomplete_or_excess_pixels(tmp_path):
    raw = _rgba()
    stream = zlib.compress(raw)
    for broken in (stream[:-1], stream + zlib.compress(b'x'), zlib.compress(raw[:-1]), zlib.compress(raw + b'x')):
        with pytest.raises(ValueError, match='raster'):
            verify_images(tmp_path, _pair(tmp_path, sheet=_png(broken)))
    invalid = raw[:-9601] + b'\x05' + raw[-9600:]
    with pytest.raises(ValueError, match='filter'):
        verify_images(tmp_path, _pair(tmp_path, sheet=_png(zlib.compress(invalid))))
