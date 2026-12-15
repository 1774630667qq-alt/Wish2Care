"""Manufacturing regressions using actual native exports and independently saved PCB records."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

import pytest

from eda_adapter.v3.fabrication import manufacturing
from wish2care.v3.native import _documents, board_from_documents

_ROOT = Path(__file__).resolve().parents[1]
_ARCHIVE = _ROOT / 'artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics'
_FILES = {'bom.csv': 'bom.csv', 'pnp.csv': 'pick-and-place.csv', 'gerber.zip': 'gerber.zip'}


def _saved_board(index, name, folder):
    docs = _documents(_ROOT / f'designs/staging/care_mesh_pro_v2/pcb/PCB{index}.epcb2')
    board = board_from_documents(docs)
    pcb = docs['PCB', board.pcb_uuid]
    path, = [p['path'] for p in pcb['POLY'].values() if p['layerId'] == 11]
    layout = {'width': path[5], 'height': path[6], 'placements': {},
              'holes': [p['path'][0][1:3] for p in board.fills if p['layerId'] == 12]}
    parts = {}
    for ref, part in board.components.items():
        parts[ref] = {'sku': part['lcsc_id'], 'pins': part['pin_nets']}
        source = pcb['COMPONENT'][part['id']]
        layout['placements'][ref] = {key: source[key] for key in ('x', 'y', 'angle')}
    for target, suffix in _FILES.items():
        copyfile(_ARCHIVE / f'{name}-{suffix}', folder / target)
    return parts, layout


@pytest.mark.parametrize('index, name', [(1, 'CareCore-Hub'), (2, 'CareSentinel-Wet'), (3, 'CarePager-Mate')])
def test_native_bytes_match_saved_population_and_board(tmp_path, index, name):
    parts, layout = _saved_board(index, name, tmp_path)
    receipt = manufacturing(tmp_path, parts, layout)
    assert receipt['ok'], receipt
    assert receipt['components'] == receipt['placements'] == len(parts)
    assert receipt['gerber']['probe_pads'] == sum(len(p['pins']) for p in parts.values()) + 3 * sum(
        p['sku'] == 'C167321' for p in parts.values())  # four distinct shield lands numbered 0
    assert receipt['sha256'] == {k: sha256((_ARCHIVE / f'{name}-{suffix}').read_bytes()).hexdigest()
                                 for k, suffix in _FILES.items()}
    assert json.loads(json.dumps(receipt, allow_nan=False)) == receipt


@pytest.fixture(scope='module')
def saved(tmp_path_factory):
    folder = tmp_path_factory.mktemp('manufacturing')
    return folder, *_saved_board(2, 'CareSentinel-Wet', folder)


@pytest.fixture
def board(tmp_path, saved):
    folder, parts, layout = saved
    for name in _FILES:
        copyfile(folder / name, tmp_path / name)
    return parts, layout


@pytest.mark.parametrize('name, before, after', [
    ('bom.csv', 'C1,C2', 'C1,C1'),
    ('bom.csv', 'C45783', 'C14663'),
    ('bom.csv', '2\t22uF', '1\t22uF'),
    ('pnp.csv', 'CL21A226MAQNNNE_C45783', 'CL21A226MAQNNNE_C14663'),
    ('pnp.csv', '"C0805"', '"C0603"'),
    ('pnp.csv', '"T"', '"B"'),
    ('pnp.csv', '"90"', '"270"'),
    ('pnp.csv', '"C2"', '"C1"'),
    ('pnp.csv', '"16.551mm"\t"12.101mm"\t"16.551mm"', '"16.551mm"\t"12.101mm"\t"16.561mm"'),
    ('pnp.csv', '"15.551mm"', '"16.551mm"'),
    ('pnp.csv', '"15.551mm"', '"17.551mm"'),  # valid land on C1, but pin 2
])
def test_equal_row_counts_do_not_cover_identity_or_physical_drift(tmp_path, board, name, before, after):
    file = tmp_path / name
    text = file.read_bytes().decode('utf-16')
    file.write_bytes(text.replace(before, after, 1).encode('utf-16'))
    result = manufacturing(tmp_path, *board)
    assert not result['ok'] and name in result['errors'][0], result


def test_utf16_byte_order_and_digest_are_explicit(tmp_path, board):
    file = tmp_path / 'bom.csv'
    data = file.read_bytes().decode('utf-16').encode('utf-16-be')
    file.write_bytes(b'\xfe\xff' + data)
    receipt = manufacturing(tmp_path, *board)
    assert receipt['ok'] and receipt['sha256']['bom.csv'] == sha256(file.read_bytes()).hexdigest(), receipt
    file.write_bytes(data.decode('utf-16-be').encode('utf-16-le'))
    receipt = manufacturing(tmp_path, *board)
    assert not receipt['ok'] and 'byte order mark' in receipt['errors'][0], receipt


def _members(folder):
    with ZipFile(folder / 'gerber.zip') as source:
        return {name: source.read(name) for name in source.namelist()}


def _rewrite(folder, entries):
    with ZipFile(folder / 'gerber.zip', 'w') as target:
        for name, data in entries.items():
            target.writestr(name, data)


def test_mating_outline_exception_rejects_an_unrelated_overhanging_stroke(tmp_path, board):
    entries = _members(tmp_path)
    name = 'Gerber_TopSilkscreenLayer.GTO'
    entries[name] = entries[name].replace(b'G04 PolygonModel Start*',
        b'G04 PolygonModel Start*\nG54D10*\nG01X100000Y-1000D02*\nG01X200000Y-1000D01*', 1)
    _rewrite(tmp_path, entries)
    report = manufacturing(tmp_path, *board)
    assert not report['ok'] and 'silk outside board' in report['errors'][0], report


def test_asymmetric_origin_keeps_mid_on_pad_bounds(tmp_path, board):
    # Offset the origin by the 0.05 mil seen on the 2.50 mm XH, leaving the lands fixed.
    parts, layout = board
    positions = layout['placements']
    layout = dict(layout, placements=dict(positions, C1=dict(positions['C1'], x=651.55)))
    entries = _members(tmp_path)
    probe = 'FlyingProbeTesting.json'
    entries[probe] = entries[probe].replace(b'"C1", "T", 651.6', b'"C1", "T", 651.55')
    _rewrite(tmp_path, entries)
    pnp = tmp_path / 'pnp.csv'
    text = pnp.read_bytes().decode('utf-16').replace('"12.101mm"\t"16.551mm"', '"12.101mm"\t"16.549mm"', 1)
    pnp.write_bytes(text.encode('utf-16'))
    receipt = manufacturing(tmp_path, parts, layout)
    assert receipt['ok'], receipt
    pnp.write_bytes(text.replace('"16.551mm"', '"16.549mm"', 1).encode('utf-16'))
    result = manufacturing(tmp_path, parts, layout)
    assert not result['ok'] and 'Mid' in result['errors'][0], result


@pytest.mark.parametrize('index, name, standalone', [(1, 'CareCore-Hub', True), (2, 'CareSentinel-Wet', False)])
def test_combined_drills_required_for_dip_pads_and_r6_cutouts(tmp_path, index, name, standalone):
    parts, layout = _saved_board(index, name, tmp_path)
    if standalone:
        layout['hole_keepout_radius'] = 197
    entries = _members(tmp_path)
    del entries['Drill_PTH_Through.DRL']
    _rewrite(tmp_path, entries)
    result = manufacturing(tmp_path, parts, layout)
    assert not result['ok'] and 'Drill_PTH_Through.DRL' in result['errors'][0], result


@pytest.mark.parametrize('before, after', [
    (b'T02C0.70104', b'T02C0.80104'),
    (b'X2.61493Y18.32102G85X1.91643Y18.32102', b'X2.26568Y18.32102'),
    (b'X2.61493Y18.32102G85X1.91643Y18.32102', b'X2.26568Y18.67027G85X2.26568Y17.97177'),
])
def test_same_centre_does_not_hide_plated_slot_drift(tmp_path, before, after):
    parts, layout = _saved_board(1, 'CareCore-Hub', tmp_path)
    entries = _members(tmp_path)
    name = 'Drill_PTH_Through.DRL'
    entries[name] = entries[name].replace(before, after, 1)
    _rewrite(tmp_path, entries)
    result = manufacturing(tmp_path, parts, layout)
    assert not result['ok'] and 'plated drill geometry' in result['errors'][0], result


def test_standalone_mounts_and_via_only_smd_board(tmp_path, board):
    # Convert the R6 cutouts on a copy into 126 mil standalone NPTH pads.
    parts, layout = board
    entries = _members(tmp_path)
    del entries['Drill_PTH_Through.DRL']
    holes = [(3, 3), (3, 39), (52, 3), (52, 39)]
    layout = dict(layout, hole_keepout_radius=197, holes=[(x/.0254, y/.0254) for x, y in holes])
    npth = 'Drill_NPTH_Through.DRL'
    entries[npth] = entries[npth].replace(b'T01C3.20000', b'T01C3.20040')
    flash = ''.join(f'G01X{x*100000}Y{y*100000}D03*\n' for x, y in holes)
    for name in ('Gerber_TopLayer.GTL', 'Gerber_BottomLayer.GBL',
                 'Gerber_TopSolderMaskLayer.GTS', 'Gerber_BottomSolderMaskLayer.GBS'):
        diameter = '3.302' if 'Mask' in name else '3.2004'
        entries[name] = entries[name].replace(b'G75*', f'%ADD99C,{diameter}*%\nG75*'.encode()).replace(
            b'M02*', f'G04 Pad Start*\nG54D99*\n{flash}G04 Pad End*\nM02*'.encode())
    _rewrite(tmp_path, entries)
    result = manufacturing(tmp_path, parts, layout)
    assert result['ok'] and 'PTH_Through' not in result['gerber']['drills'], result
    mask = 'Gerber_BottomSolderMaskLayer.GBS'
    entries[mask] = entries[mask].replace(b'99C,3.302', b'99C,3.2004')
    _rewrite(tmp_path, entries)
    result = manufacturing(tmp_path, parts, layout)
    assert not result['ok'] and 'mounting hole aperture' in result['errors'][0], result


@pytest.mark.parametrize('member, before, after', [
    ('Gerber_BoardOutlineLayer.GKO', b'X5499989', b'X5499900'),
    ('Gerber_BottomLayer.GBL', b'M02*', b''),
    ('Gerber_TopLayer.GTL', b'X1755064Y1210056D03*', b'X1755074Y1210056D03*'),
    ('Gerber_TopPasteMaskLayer.GTP', b'G36*', b''),
    ('Drill_NPTH_Through.DRL', b'X3.0Y3.0', b'X4.0Y3.0'),
    ('Drill_PTH_Through.DRL', b'X10.78992Y14.00048', b'X10.78992Y14.10048'),
    ('FlyingProbeTesting.json', b'"C1", "T", 651.6', b'"C1", "T", 651.7'),
    ('FlyingProbeTesting.json', b'"VBAT"', b'"GND"'),
    ('Gerber_InnerLayer1.G1', None, None),
])
def test_native_archive_rejects_mismatched_plots_and_drills(tmp_path, board, member, before, after):
    entries = _members(tmp_path)
    if before is None:
        entries[member] = entries['Gerber_TopLayer.GTL']
    else:
        entries[member] = entries[member].replace(before, after, 1)
    _rewrite(tmp_path, entries)
    result = manufacturing(tmp_path, *board)
    assert not result['ok'] and 'gerber.zip' in result['errors'][0], result
