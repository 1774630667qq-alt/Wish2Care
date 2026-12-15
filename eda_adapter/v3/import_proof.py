"""Replay native SCH, first import and routed PCB evidence across a cold reopen."""
from __future__ import annotations

from pathlib import Path

from wish2care.v3.native import _documents
from .parity import _need, _placement, parity
from .route_proof import _drc, _matches
from .sch_compiler import verify_schematic


def _strict(stage, sch, pcb):
    _need(sch['stable'] is True and sch['strict'] is True and sch['findings'] == [],
          f'{stage} schematic DRC')
    _drc(pcb, stage)


def _import_status(receipt, count):
    persist = receipt['persist']
    _need(receipt['imported'] is True and receipt['saved'] is True and persist['ok'] is True
          and type(receipt['count']) is int and receipt['count'] == count, 'PCB import or save')
    result = persist['value']
    _need(result['pendingDocs'] == [] and type(result['waitedMs']) is int and result['waitedMs'] >= 0,
          'incomplete PCB import persistence')


def _cold_sheet(warm, cold):
    _need(cold.keys() == warm.keys(), 'cold schematic designators')
    for ref, part in warm.items():
        reopened = cold[ref]
        # Native pin enumeration order can change. Preserve repeated numbers and NC states.
        _need(all(part[k] == reopened[k] for k in ('id', 'sku', 'xy'))
              and sorted(part['pins']) == sorted(reopened['pins'])
              and all(type(pin[3]) is bool for row in (part, reopened) for pin in row['pins']),
              f'{ref}: cold schematic identity, hotspot or NC drift')


def _initial_dom(pcb, parts, initial, warm):
    _need(initial.keys() == parts.keys(), 'initial PCB designators')
    documents = _documents(pcb)
    for ref, live in initial.items():
        _need(all(live[k] == warm[ref][k] for k in ('id', 'uid', 'sku', 'footprint')),
              f'{ref}: initial PCB identity')
        # Only placement changes during routing. Replay the unrotated footprint
        # at the measured import origin using native four-decimal serialization.
        pads = documents['FOOTPRINT', live['footprint']]['PAD']
        pose = dict(layerId=1, angle=0, x=round(live['x'], 4), y=round(live['y'], 4))
        _need(type(live['angle']) in (int, float) and live['angle'] == 0, f'{ref}: initial rotation')
        _placement(ref, pose, pads, live, parts[ref]['pins'])


def verify_import(sheet: Path, pcb: Path, parts: dict, devices: dict, report: dict) -> tuple[dict, dict]:
    """Bind the import receipt to the same parts and pads before and after routing."""
    try:
        sch, warm, cold = report['sch'], report['pcb'], report['cold']
        _import_status(report['imported'], len(parts))
        _strict('warm', report['sch_drc'], warm['drc'])
        _strict('cold', cold['sch_drc'], cold['drc'])
        _cold_sheet(sch['parts'], cold['sch_parts'])
        _initial_dom(pcb, parts, report['initial'], warm['dom'])
        schematic = verify_schematic(sheet, parts, sch)
        routed = parity(sheet, pcb, parts, devices, warm['dom'])
        _need(_matches(report['initial_parity'], routed), 'initial parity summary')
        _need(parity(sheet, pcb, parts, devices, cold['dom']) == routed, 'cold PCB parity')
        return (dict(schematic, strict=report['sch_drc']['strict'], cold_strict=cold['sch_drc']['strict']),
                dict(routed, imported=report['imported']['count'], strict=warm['drc']['strict'],
                     cold_strict=cold['drc']['strict'], ratlines=cold['drc']['rats']['total']))
    except (AttributeError, IndexError, KeyError, OverflowError, TypeError) as exc:
        raise ValueError(f'malformed native import evidence: {exc}') from exc
