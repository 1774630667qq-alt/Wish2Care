"""Reconcile effective EasyEDA PCB designator attributes with the M3 silk plan."""
from __future__ import annotations

from math import isfinite
from pathlib import Path

from eda_adapter.industrial_silkscreen import FONT, REF_STROKE
from wish2care.v3.native import _documents, _record_key


_TOP_SILK = 3
_CENTER = 'CENTER_MIDDLE'


def _labels(rows, silk):
    if not isinstance(silk, dict) or not silk:
        raise ValueError('missing silk plan')
    labels = {}
    owners = set()
    for attr in rows['ATTR'].values():
        if attr['keyVisible'] is not False:
            raise ValueError(f"unexpected visible silk key {attr['key']}")
        if attr['key'] != 'Designator':
            if attr['valueVisible'] is not False:
                raise ValueError(f"unexpected visible silk value {attr['key']}")
            continue

        parent, ref = attr['parentId'], attr['value']
        if not parent or parent not in rows['COMPONENT'] or parent in owners:
            raise ValueError(f'{ref}: missing or duplicate silk owner {parent}')
        owners.add(parent)
        if not isinstance(ref, str) or not ref or ref not in silk or ref in labels:
            raise ValueError(f'unexpected or duplicate silk designator {ref}')
        if (attr['valueVisible'] is not True or attr['layerId'] != _TOP_SILK or
                attr['origin'] != _CENTER or attr['fontFamily'] != FONT or attr['strokeWidth'] != REF_STROKE or
                attr['mirror'] is not False or attr['reverse'] is not False or
                attr['bold'] != 0 or attr['italic'] != 0 or attr['expansion'] != 0):
            raise ValueError(f'{ref}: wrong silk style or visibility')

        # 4.1.126 saves the center and angle in absolute board coordinates,
        # even when the parent footprint was rotated during placement.
        mark = dict(x=attr['x'], y=attr['y'], angle=attr['angle'], size=attr['fontSize'])
        expected = silk[ref]
        if (mark != expected or mark['size'] <= 0 or
                any(type(v) not in (int, float) or not isfinite(v) for v in mark.values()) or
                any(type(v) not in (int, float) for v in expected.values())):
            raise ValueError(f'{ref}: saved silk {mark} differs from plan {expected}')
        labels[ref] = mark
    if owners != rows['COMPONENT'].keys() or labels.keys() != silk.keys():
        raise ValueError('incomplete silk designator coverage')
    return labels


def verify_silk(pcb: Path, silk: dict) -> dict:
    """Check one visible top-silk reference per component, in native mil and degrees."""
    try:
        documents = _documents(pcb)
        rows, = (doc for (kind, _), doc in documents.items() if kind == 'PCB')
        top, = (layer for key, layer in rows['LAYER'].items() if _record_key(key, 'LAYER', 2) == [_TOP_SILK])
        if (top['layerType'] != 'TOP_SILK' or top.get('layerId', _TOP_SILK) != _TOP_SILK or
                top['use'] is not True or top['show'] is not True):
            raise ValueError('missing or hidden top silkscreen layer')
        labels = _labels(rows, silk)
        return dict(ok=True, visible_labels=len(labels), layer_id=_TOP_SILK, top_visible=True,
                    origin=_CENTER, font=FONT, stroke_mil=REF_STROKE, labels=labels)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f'malformed silk proof input: {exc}') from exc
