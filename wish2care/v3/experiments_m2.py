"""Offline M2 experiment entry point. The controller is compiled once per run."""
from __future__ import annotations

from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from .cosim import run_e2
from .cosim_bridge import Host
from .ct_experiment import run_e3
from .eolr_experiment import evaluate_loop, run_e1
from .extraction_controls import input_polarity
from .physical_faults import mutated_board
from .physics_extractor import Blocked, board_path, extract


def experiments(hub, wet, selection, fault, decks):
    selected = ('E1', 'E2', 'E3') if selection == 'all' else (selection,)
    if fault:
        ref, sku = fault.split('=')
        part = hub.parts[ref]
        nets = set(part['pin_nets'].values())
        loop = nets.intersection(('EOLR1_ADC', 'EOLR2_ADC'))
        if loop:
            relevant = {'E1'} | ({'E3'} if 'EOLR1_ADC' in loop else set())
        elif any(net.startswith(('CT_', 'VREF_')) for net in nets):
            relevant = {'E3'}
        elif nets.intersection({'VBAT', 'VBUS', 'VBUS_PROT', 'VSYS', 'OR_GATE', 'VBUS_SENSE_ADC',
                                'BAT_ADC', 'BAT_ADC_EN', 'NIGHT_LIGHT_LOW', 'BUZZER_LOW'}) or nets == {'3V3', 'GND'}:
            relevant = {'E2'}
        else:
            relevant = set()
        if not relevant.intersection(selected) or part['lcsc_id'] != sku:
            raise Blocked('fault_outside_experiment', fault=fault, experiment=selection)
    results = {}
    with Host() as host:
        if 'E1' in selected:
            results['E1'] = (evaluate_loop(hub, host, loop_net=next(iter(loop), 'EOLR1_ADC'), decks=decks)
                             if fault else run_e1(hub, host, decks=decks))
        if 'E2' in selected:
            results['E2'] = run_e2(hub, wet, host, decks=decks)
            protection = input_polarity(hub, decks)
            results['E2'].update(input_protection=protection, fixture='TVS and charger isolated, separate Wet cell')
            results['E2']['ok'] &= (protection['status'] == 'BLOCKED' and protection['fitted_v'] < 1.5
                                    and protection['contract_v'] > 4.9)
        if 'E3' in selected:
            results['E3'] = run_e3(hub, host, decks=decks)
        proof = host.proof
    ok = bool(results) and all(r['ok'] for r in results.values())
    return {'ok': ok, 'status': 'PASS' if ok else 'FAIL', 'fault': fault,
            'host': proof, 'experiments': results,
            'decks': {name: sha256(content.encode()).hexdigest() for name, content in decks.items()}}


def write_decks(folder: Path, decks: dict):
    folder.mkdir(parents=True, exist_ok=False)
    for filename, content in decks.items():
        (folder / filename).write_bytes(content.encode())


def verify_experiments(selection='all', *, fault=None, output_dir=None):
    decks = {}
    original = board_path(1)
    try:
        with (mutated_board(original, fault=fault) if fault is not None else nullcontext(original)) as path:
            hub = extract(path)
            wet = extract(board_path(2)) if selection in ('all', 'E2') else None
            result = experiments(hub, wet, selection, fault, decks)
            result['source_sha256'] = sha256(path.read_bytes()).hexdigest()
            result['electrical_sha256'] = hub.electrical_digest()
    except Blocked as exc:
        result = dict(ok=False, status='BLOCKED', reason=exc.reason, detail=exc.detail, fault=fault)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        result = dict(ok=False, status='BLOCKED', reason=str(exc), fault=fault)
    if output_dir is not None:
        try:
            output_dir.mkdir(parents=True, exist_ok=False)
            if decks:
                write_decks(output_dir / 'decks', decks)
            (output_dir / 'cosim.json').write_bytes((json.dumps(result, ensure_ascii=False,
                                                                 allow_nan=False, indent=2) + '\n').encode())
        except OSError as exc:
            return dict(ok=False, status='BLOCKED', reason=str(exc))
    return result
