"""Saved 4.1.126 ATTR and LAYER mutations, including out-of-order native tickets."""
import json

import pytest

from eda_adapter.v3.silk_proof import verify_silk


_TOP = '["LAYER",3]'
_PLAN = {'BZ1': dict(x=319.6, y=1171.3, angle=0, size=36),
         'R16': dict(x=1177.7, y=469.4, angle=90, size=32)}


@pytest.fixture
def board(tmp_path):
    pcb = tmp_path / 'labels.epcb2'
    top = dict(layerId=3, layerType='TOP_SILK', use=True, show=True)
    label = dict(parentId='a', layerId=3, x=319.6, y=1171.3, key='Designator', value='BZ1',
                 keyVisible=False, valueVisible=True, fontFamily='黑体', fontSize=36, strokeWidth=6,
                 bold=0, italic=0, origin='CENTER_MIDDLE', angle=0, reverse=False, expansion=0, mirror=False)
    second = dict(label, parentId='b', value='R16', angle=90, x=1177.7, y=469.4, fontSize=32)
    device = dict(parentId='a', key='Device', value='device', keyVisible=False, valueVisible=False)

    def write(f, kind, ident, ticket, body):
        head = json.dumps(dict(type=kind, id=ident, ticket=ticket))
        f.write(head + '||' + (json.dumps(body) if body is not None else '') + '|\n')

    def audit(*updates, plan=_PLAN):
        with pcb.open('w', encoding='utf-8') as f:
            f.write('{"type":"DOCHEAD"}||{"docType":"SYMBOL","uuid":"library"}|\n')
            write(f, 'ATTR', 'ae21', 100, dict(label, value='BZ?', valueVisible=False))
            f.write('{"type":"DOCHEAD"}||{"docType":"PCB","uuid":"board"}|\n')
            write(f, 'LAYER', _TOP, 2, top)
            write(f, 'COMPONENT', 'a', 3, dict(angle=180))
            write(f, 'COMPONENT', 'b', 4, dict(angle=0))
            write(f, 'ATTR', 'ae21', 5, label)
            write(f, 'ATTR', 'be16', 6, second)
            write(f, 'ATTR', 'ae0', 7, device)
            for update in updates:
                write(f, *update)
        return verify_silk(pcb, plan)

    return audit, top, label, device


def test_only_live_pcb_attributes_and_highest_tickets_count(board):
    audit, top, label, _ = board
    report = audit(('ATTR', 'ae21', 1, dict(label, x=0)), ('LAYER', _TOP, 1, dict(top, show=False)),
                   ('ATTR', 'extra', 8, label), ('ATTR', 'extra', 9, None))
    assert report['ok'] and report['visible_labels'] == 2 and report['top_visible']
    assert report['labels'] == _PLAN and report['stroke_mil'] == 6 and report['font'] == '黑体'


@pytest.mark.parametrize('change', [
    dict(valueVisible=False), dict(valueVisible=1), dict(keyVisible=True), dict(layerId=4),
    dict(origin='LEFT_BOTTOM'), dict(mirror=True), dict(reverse=True), dict(expansion=1),
    dict(fontFamily='default'), dict(strokeWidth=5), dict(bold=1), dict(italic=1),
    dict(x=319.61), dict(y=-1171.3), dict(angle=90), dict(angle=False), dict(fontSize=32),
    dict(parentId='missing'), dict(parentId='b'), dict(value='R16'), dict(value='BZ2'),
])
def test_saved_label_drift(board, change):
    audit, _, label, _ = board
    with pytest.raises(ValueError, match='silk'):
        audit(('ATTR', 'ae21', 8, dict(label, **change)))


@pytest.mark.parametrize('change', [dict(show=False), dict(use=False), dict(layerType='BOTTOM_SILK'), dict(layerId=4)])
def test_hidden_or_reassigned_layer(board, change):
    audit, top, _, _ = board
    with pytest.raises(ValueError, match='top silkscreen'):
        audit(('LAYER', _TOP, 8, dict(top, **change)))


def test_deleted_or_duplicate_owner_and_unplanned_text(board):
    audit, _, label, device = board
    for update in [('ATTR', 'ae21', 8, None), ('COMPONENT', 'b', 8, None), ('ATTR', 'extra', 8, label),
                   ('ATTR', 'ae0', 8, dict(device, valueVisible=True)), ('ATTR', 'ae0', 8, dict(device, keyVisible=True))]:
        with pytest.raises(ValueError, match='silk'):
            audit(update)
    with pytest.raises(ValueError, match='coverage'):
        audit(plan=dict(_PLAN, C1=_PLAN['BZ1']))
