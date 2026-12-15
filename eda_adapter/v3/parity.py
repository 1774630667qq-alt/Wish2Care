"""Offline M3 parity between the fitted IR, saved sheet, PCB DOM and saved PCB."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from math import cos, isfinite, radians, remainder, sin
from pathlib import Path

from wish2care.v3.native import _bind_pads, _documents, _parts, _record_key


# META.source is <original item UUID>|<system library UUID> in 4.1.126.
_SYSTEM_LIBRARY = '0819f05c4eef4c71ace90d822a990e87'


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def _attributes(rows):
    fields = defaultdict(dict)
    for row in rows['ATTR'].values():
        parent, key = row['parentId'], row['key']
        _need(key not in fields[parent], f'{parent}: duplicate {key}')
        fields[parent][key] = row['value']
    return fields


def _meta(doc):
    meta, = doc['META'].values()
    return meta


def _library(sch, pcb, device_id, sku, device):
    """Resolve local IDs through BOTH embedded libraries back to the audited elib."""
    attrs = _meta(sch['DEVICE', device_id])['attributes']
    symbol, footprint = attrs['Symbol'], attrs['Footprint']
    identities = {'DEVICE': device_id, 'SYMBOL': symbol, 'FOOTPRINT': footprint}
    for docs in (sch, pcb):
        for kind, uid in identities.items():
            source = _meta(docs[kind, uid])['source']
            _need(source == device[kind.lower() + '_uuid'] + '|' + _SYSTEM_LIBRARY,
                  f'{sku}: {kind} source UUID mismatch')
        fields = _meta(docs['DEVICE', device_id])['attributes']
        _need(fields['Symbol'] == symbol and fields['Footprint'] == footprint and
              fields['Supplier'] == 'LCSC' and fields['Supplier Part'] == device['lcsc_id'] == sku,
              f'{sku}: embedded device mismatch')
    pins = sch['SYMBOL', symbol]['PIN']
    labels = _attributes(sch['SYMBOL', symbol])
    counts = device['pad_counts']
    pads = pcb['FOOTPRINT', footprint]['PAD']
    _need(pads == sch['FOOTPRINT', footprint]['PAD'] and Counter(p['num'] for p in pads.values()) == counts,
          f'{sku}: embedded footprint pads')
    _need(pins == pcb['SYMBOL', symbol]['PIN'] and labels == _attributes(pcb['SYMBOL', symbol]) and
          Counter(labels[i]['Pin Number'] for i in pins) == counts and
          all(labels[i]['Pin Name'] == device['pins'][labels[i]['Pin Number']] for i in pins),
          f'{sku}: embedded symbol pins')
    return symbol, footprint, {i: labels[i]['Pin Number'] for i in pins}


def _wire_nets(page, attrs, flags, terminals):
    """Each generated wire is a connected branch named by NET or a power flag."""
    paths = defaultdict(dict)
    for line in page['LINE'].values():
        path = paths[line['lineGroup']]
        a = line['startX'], line['startY']
        b = line['endX'], line['endY']
        path.setdefault(a, set()).add(b)
        path.setdefault(b, set()).add(a)
    _need(paths.keys() == page['WIRE'].keys(), 'missing or orphaned SCH wire')
    seen = set()
    for uid, path in paths.items():
        names = {flags.pop(p) for p in path if p in flags}
        if name := attrs[uid]['NET']:
            names.add(name)
        _need(len(names) == 1, f'{uid}: ambiguous or missing SCH net')
        net = names.pop()
        contacts = [p for p in path if p in terminals]
        _need(contacts and all(terminals[p] == net for p in contacts), f'{uid}: wrong SCH net {net}')
        _need(seen.isdisjoint(path), f'{uid}: intersecting SCH wires')
        seen.update(path)
        stack = [contacts[0]]
        while stack:
            stack.extend(path.pop(stack.pop(), ()))
        _need(not path, f'{uid}: disconnected SCH wire')
    _need(not flags and all((p in seen) == bool(net) for p, net in terminals.items()),
          'SCH detached flag, missing wire or wired NC')


def _schematic(sch, pcb, parts, devices):
    page, = (doc for (kind, _), doc in sch.items() if kind == 'SCH_PAGE')
    attrs = _attributes(page)
    nc = {a['parentId']: (a['x'], a['y'], a['value']) for a in page['ATTR'].values() if a['key'] == 'NO_CONNECT'}
    terminals, flags, refs, library = {}, {}, {}, {}
    for uid, component in page['COMPONENT'].items():
        fields = attrs[uid]
        symbol = sch['SYMBOL', fields['Symbol']]
        kind = _meta(symbol)['docType']
        x, y = component['x'], component['y']
        if kind in (18, 20):  # Native power flags and drawing frame have no physical part.
            _need('Designator' not in fields and 'Supplier Part' not in fields, 'unexpected SCH part')
            if kind == 18:
                marker, = symbol['PIN'].values()
                _need(marker['x'] == marker['y'] == 0 and (x, y) not in flags, 'invalid flag hotspot')
                flags[x, y] = fields['Name']
            continue
        ref, sku, device_id = fields['Designator'], fields['Supplier Part'], fields['Device']
        _need(kind == 2 and uid and fields['Unique ID'] == uid and ref not in refs and ref in parts and
              parts[ref]['ref'] == ref and parts[ref]['sku'] == sku and fields['Supplier'] == 'LCSC' and
              fields['Add into BOM'] == fields['Convert to PCB'] == 'yes', f'{ref}: SCH identity')
        if (device_id, sku) not in library:
            library[device_id, sku] = _library(sch, pcb, device_id, sku, devices[sku])
        symbol_id, footprint, pins = library[device_id, sku]
        # A null instance Footprint inherits the embedded device's local footprint.
        _need(fields['Symbol'] == symbol_id and fields['Footprint'] in (None, footprint) and
              component['partId'] in symbol['PART'] and not component['isMirror'] and component['rotation'] == 0,
              f'{ref}: SCH symbol or footprint')
        refs[ref] = uid, device_id, footprint
        nets = parts[ref]['pins']
        _need(nets.keys() == devices[sku]['pad_counts'].keys(), f'{ref}: incomplete IR terminals')
        for pin_id, number in pins.items():
            pin = symbol['PIN'][pin_id]
            point = x + pin['x'], y + pin['y']
            _need(pin['partId'] == component['partId'] and point not in terminals, f'{ref}: ambiguous pin')
            terminals[point] = nets[number]
            if not nets[number]:
                _need(nc.pop(f'{uid}-{pin_id}', None) == (*point, 'yes'), f'{ref}.{number}: missing SCH NC')
    _need(refs.keys() == parts.keys() and not nc, 'SCH component set or extra NC')
    _wire_nets(page, attrs, flags, terminals)
    return refs


def _coordinate(actual, saved):
    # importChanges preserves sub-grid origins but serializes just four decimals.
    # The pin API reports tenths, with either neighbour possible at a tie.
    return (type(actual) in (int, float) and isfinite(actual) and
            abs(actual - saved) <= (.05 if round(actual, 1) == actual else .00005) + 1e-9)


def _placement(ref, row, pads, live, nets):
    _need(row['layerId'] == 1 and all(type(a) in (int, float) and isfinite(a) for a in (row['angle'], live['angle']))
          and abs(remainder(live['angle'] - row['angle'], 360)) <= 1e-9 and
          all(_coordinate(live[k], row[k]) for k in ('x', 'y')), f'{ref}: PCB placement')
    angle = radians(row['angle'])
    c, s = cos(angle), sin(angle)
    centers = defaultdict(list)
    for pad in pads.values():
        u, v = pad['centerX'], pad['centerY']
        centers[pad['num']].append((row['x'] + c*u - s*v, row['y'] + s*u + c*v))
    # Consume a physical center once. A dict keyed by pin number would silently
    # collapse the USB receptacle's four separately plated shell contacts.
    _need(len(live['pads']) == len(pads), f'{ref}: DOM pad count')
    for pad in live['pads']:
        n = pad['n']
        _need(n in nets and pad['net'] == nets[n], f'{ref}.{n}: DOM pad net')
        for i, (x, y) in enumerate(centers[n]):
            if _coordinate(pad['x'], x) and _coordinate(pad['y'], y):
                centers[n].pop(i)
                break
        else:
            raise ValueError(f'{ref}.{n}: duplicate or displaced DOM pad')


def parity(sch: Path, pcb: Path, parts: dict, devices: dict, dom: dict) -> dict:
    """Check one warm or reopened DOM against the corresponding saved board."""
    try:
        _need(parts and parts.keys() == dom.keys(), 'empty board or DOM designators')
        documents = _documents(pcb)
        refs = _schematic(_documents(sch), documents, parts, devices)
        rows, = (doc for (kind, _), doc in documents.items() if kind == 'PCB')
        saved = _parts(rows, documents)
        _need(saved.keys() == parts.keys(), 'PCB designators')
        records = _bind_pads(rows, documents, saved)
        nets = {_record_key(key, 'NET', 2)[0] for key in rows['NET']}
        _need(nets - {''} == {p['net'] for p in records.values() if p['net']}, 'PCB net declarations')
        attributes = _attributes(rows)
        for ref, part in saved.items():
            uid, device_id, footprint = refs[ref]
            row, live = rows['COMPONENT'][part['id']], dom[ref]
            inline, fields = row['attrs'], attributes[part['id']]
            _need(fields['Device'] == device_id and fields.get('Unique ID', uid) == uid and
                  inline.get('Footprint', footprint) == footprint and
                  part['id'] == live['id'] and inline['Unique ID'] == uid == live['uid'] and
                  part['lcsc_id'] == parts[ref]['sku'] == live['sku'] and
                  part['device_uuid'] == device_id == json.loads(inline['DeviceName'])['uuid'] and
                  part['footprint_uuid'] == footprint == live['footprint'] and not row['pinSwap'],
                  f'{ref}: PCB identity')
            _need(part['pin_nets'] == parts[ref]['pins'], f'{ref}: saved pad nets')
            _placement(ref, row, documents['FOOTPRINT', footprint]['PAD'], live, part['pin_nets'])
        return dict(ok=True, components=len(parts), nets=len(nets - {''}), pads=len(records),
                    nc=sum(p['net'] == '' for p in records.values()))
    except KeyError as exc:
        raise ValueError(f'missing native parity evidence: {exc}') from exc
