"""The four delivered M3 boards. The other T4 zones belong to the solved family only."""
import json
from pathlib import Path

from eda_adapter.v3.netlist import board_parts


_ROOT = Path(__file__).resolve().parents[1] / 'artifacts/v3/043-m3-native-macro-cad'
_PROJECTS = {
    't1_bedside': ('T1', {'bedside'}),
    't2_wireless': ('T2', {'bedside', 'bathroom'}),
    't4_kitchen': ('T4', {'kitchen'}),
}


def archived_projects():
    for name, (topology, zones) in _PROJECTS.items():
        evidence = _ROOT / 'evidence' / name
        report = json.loads((evidence / 'project.json').read_bytes())
        family = json.loads((evidence / 'family.json').read_bytes())
        assert family['topology'] == topology
        assert set(report['zones']) == zones and len(report['zones']) == len(zones)
        boards = {zone: board_parts(family, zone) for zone in report['zones']}
        assert report['library']['ok'] is True
        assert report['library']['parts'].keys() == {p['sku'] for b in boards.values() for p in b.values()}
        yield topology, _ROOT / 'native' / name, report, boards
