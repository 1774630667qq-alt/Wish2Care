"""Native schematic placement and wiring on the caller's guarded, empty SCH_PAGE.

Coordinates are EasyEDA schematic units (10 mil, Y up). The library provides cell
bounds. Only a successful read of *each placed pin* authorizes a wire. Save,
persistence and consistency precede readback. The session owner runs DRC and cold reopen.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
from itertools import combinations
import json
from math import ceil, floor
from pathlib import Path

from tools.eda_boundary.native_records import stream
from tools.eda_boundary.v3_cad_qualification import _SAVE
from tools.eda_boundary.v3_elib import DEFAULT_ELIB, _component, _connect


_ZONES = {
    '01   POWER  /  PROTECTION': ('PowerInputUSB', 'BatterySupply', 'PowerORing', 'LowDropoutRail'),
    '02   MCU  /  CONTROL': ('ESP32Controller',),
    '03   SENSING  /  ANALOG': ('DualRangeCT', 'RadarPresence', 'EnvironmentalI2C', 'WaterSense',
                                 'DoorContact', 'SupervisedLoop'),
    '04   OUTPUTS  /  HMI': ('NightLight', 'AlertOutput', 'HumanAck'),
    '05   COMMUNICATION': ('RS485Endpoint', 'WirelessEndpoint'),
}
_POWER = {'GND', '3V3', 'VBUS', 'VBUS_PROT', 'VSYS', 'VBAT'}
_OUT = {0: (-1, 0), 90: (0, -1), 180: (1, 0), 270: (0, 1)}
# Inside the A4 frame and clear of the native drawing table below Y=191.
_PAGE = (40, 205, 1130, 790)


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _catalog(parts, ids):
    symbols = {}
    with closing(_connect(DEFAULT_ELIB)) as db:
        for sku in sorted({part['sku'] for part in parts.values()}):
            item = ids[sku]
            _, source = _component(db, item['symbol_uuid'], 2)
            records = [json.loads(line) for line in source.splitlines() if line.strip()]
            box, = [v[2]['BBOX'] for v in records if v[0] == 'PART']
            numbers = {v[2]: str(v[4]) for v in records if v[0] == 'ATTR' and v[3] == 'NUMBER'}
            pins = [[numbers[v[1]], v[4], v[5], v[7]] for v in records if v[0] == 'PIN']
            symbols[sku] = {'box': box, 'pins': pins, 'mpn': item['manufacturer_part'],
                            'ids': [item[k + '_uuid'] for k in ('device', 'footprint', 'symbol')]}
    return symbols


def _value(part, symbol):
    name = part['catalog_id']
    if name.startswith('res_'):
        return name.split('_')[1]
    if name.startswith('cap_'):
        return name.split('_')[1].replace('f', 'F')
    if name == 'cc_pulldown_5k1':
        return '5k1'
    return symbol['mpn']


def _width(text, size):
    # Conservative Arial advances, including wide capitals and CJK glyphs.
    return ceil(size * sum(1.12 if ord(c) > 127 else .98 if c in 'MW@' else
                           .41 if c in "Ii.,:()'| l" else .82 if c.isupper() else .68 for c in text))


def _label_box(x, y, text, size, angle):
    w, h = _width(text, size) / 2 + 1, size * .57 + .65
    if angle == 90:
        w, h = h, w
    return x - w, y - h, x + w, y + h


def _union(boxes):
    l, b, r, t = zip(*boxes)
    return min(l), min(b), max(r), max(t)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _body(symbol):
    return _union([symbol['box'], *((x-2, y-2, x+2, y+2) for _, x, y, _ in symbol['pins'])])


def _flag_box(x, y, net):
    return (x-10, y-19, x+10, y) if net == 'GND' else (x-5, y, x+5, y+10)


def _cell(part, symbol, flags):
    """Fan out along library pin axes. Keep bank labels collinear on 10-unit pitch."""
    pins, nets = symbol['pins'], part['pins']
    _need(pins and {p[0] for p in pins} == nets.keys(), f"{part['ref']} pin contract: {pins} vs {nets}")
    box = _body(symbol)
    boxes, wires, seen = [box], [], set()
    for n, x, y, rotation in pins:
        net = nets[n]
        if not net or (x, y) in seen:
            continue
        dx, dy = _OUT[rotation]
        flag = net in flags and len(pins) == 2 and dx and y == 0
        path = [x, y]
        # Two neighbouring pins of one rail share a real U-shaped branch.
        partner = next(((u, v) for m, u, v, r in pins if r == rotation and nets[m] == net
                        and (u, v) not in seen and abs(x-u)+abs(y-v) == 10
                        and dx*(x-u)+dy*(y-v) == 0), None)
        if flag:
            flags.remove(net)
            xf, yf = x + dx * 20, y
            path.extend([xf, yf])
            boxes.append(_flag_box(xf, yf, net))
            label = [xf, yf + (-26 if net == 'GND' else 17), net, 7, 0]
        else:
            reach = 10
            path.extend([x+dx*reach, y+dy*reach])
            if partner:
                u, v = partner
                path.extend([u+dx*reach, v+dy*reach, u, v])
                seen.add(partner)
                x, y = (x+u)//2, (y+v)//2
            single = dx and sum(r == rotation for _, _, _, r in pins) == 1
            distance = (3 if single else reach+3) + ceil(_width(net, 7) / 2)
            label = [x+dx*distance, y+dy*distance + (7 if single else 0), net, 7, 90 if dy else 0]
        for i in range(0, len(path)-2, 2):
            x1, y1, x2, y2 = path[i:i+4]
            boxes.append((min(x1,x2)-1, min(y1,y2)-1, max(x1,x2)+1, max(y1,y2)+1))
        boxes.append(_label_box(*label))
        wires.append({'path': path, 'flag': bool(flag), 'label': label})
        seen.add(tuple(path[:2]))
    # Reference and component value are outside the full vertical fan. Avoid
    # making a passive as tall as its supply marker when the caption fits.
    labels = []
    for text, size, sign in [(part['ref'], 8, 1), (_value(part, symbol), 7, -1)]:
        y = ceil(box[3])+7 if sign == 1 else floor(box[1])-7
        while True:
            for x in (0, -10, 10, -20, 20):
                label = [x, y, text, size, 0]
                bounds = _label_box(*label)
                if not any(_overlap(bounds, other) for other in boxes):
                    break
            else:
                y += sign * 5
                continue
            break
        boxes.append(_label_box(*label))
        labels.append(label)
    l, b, r, t = _union(boxes)
    return {'bounds': [5*floor(l/5), 5*floor(b/5), 5*ceil(r/5), 5*ceil(t/5)],
            'labels': labels, 'wires': wires}


def _pack_group(cells, refs, width, gap):
    """Drop each cell onto the lowest available interval of a 5-unit skyline."""
    levels = [0] * (width // 5)
    placed = {}
    for ref in refs:
        l, b, r, t = cells[ref]['bounds']
        span = (r-l) // 5
        if span > len(levels):
            return None
        # An interval maximum can improve only when the left edge drops.
        y, col = min((max(levels[i:i+span]), i) for i in range(len(levels)-span+1)
                     if i == 0 or levels[i] < levels[i-1])
        placed[ref] = [5*col-l, y-b]
        for i in range(max(0, col-gap//5), min(len(levels), col+span+gap//5)):
            levels[i] = max(levels[i], y+t-b+gap)
    return max(levels) - gap, placed


def _frontier(options):
    """Keep only non-dominated rectangles (minimum height for each width)."""
    best = {}
    for w, h, content in options:
        if w <= _PAGE[2]-_PAGE[0] and h <= _PAGE[3]-_PAGE[1] and (w not in best or h < best[w][0]):
            best[w] = h, content
    result = []
    for w, (h, content) in sorted(best.items()):
        if not result or result[-1][1] > h:
            result.append((w, h, content))
    return result


def _combine(left, right):
    for w, h, a in left:
        for u, v, b in right:
            yield w+u+10, max(h, v), a + [(x+w+10, y, *z) for x, y, *z in b]
            yield max(w, u), h+v+10, a + [(x, y+h+10, *z) for x, y, *z in b]


def _groups(parts, symbols):
    groups, cells = {}, {}
    flags = set(_POWER)
    for title, modules in _ZONES.items():
        refs = sorted((ref for ref, p in parts.items() if p['module'] in modules),
                      key=lambda ref: (modules.index(parts[ref]['module']), parts[ref]['instance_id'], ref))
        if refs:
            groups[title] = refs
        for ref in refs:
            part = parts[ref]
            _need(ref == part['ref'], f'wrong designator {ref}')
            cells[ref] = _cell(part, symbols[part['sku']], flags)
    _need(cells and cells.keys() == parts.keys(), 'unassigned schematic zone')
    _need(not flags.intersection(n for p in parts.values() for n in p['pins'].values()), 'missing rail flag')
    return groups, cells


def _layout(parts, symbols):
    groups, cells = _groups(parts, symbols)
    for gap in (15, 10, 5):
        plans = {}
        for title, refs in groups.items():
            by_height = sorted(refs, key=lambda r: cells[r]['bounds'][1]-cells[r]['bounds'][3])
            options = []
            for w in range(max(160, 10*ceil((_width(title, 11)+20)/10)), _PAGE[2]-_PAGE[0]+1, 10):
                fit = _pack_group(cells, by_height, w-10, gap)
                if fit:
                    h, positions = fit
                    options.append((w, h+35, [(0, 0, w, h+35, title, positions)]))
            plans[(title,)] = _frontier(options)
        for count in range(2, len(groups)+1):
            for names in combinations(groups, count):
                options = []
                for mask in range(1, 2**count-1, 2):
                    a = tuple(n for i, n in enumerate(names) if mask & (1 << i))
                    b = tuple(n for n in names if n not in a)
                    options.extend(_combine(plans[a], plans[b]))
                plans[names] = _frontier(options)
        if plans[tuple(groups)]:
            break
    # On dense boards a short zone can sit beside the bottom-right title block.
    extra = []
    candidates = plans[tuple(groups)]
    if not candidates:
        for name in groups:
            others = tuple(n for n in groups if n != name)
            strip = [p for p in plans[name,] if p[0] <= 400 and p[1] <= 155]
            if strip and plans.get(others):
                candidates = plans[others]
                extra = strip[-1][2]
                break
    _need(candidates, 'schematic exceeds native A4 usable area')
    width, height, plan = min(candidates, key=lambda p: abs(p[0]/p[1] - 1.86))
    x0 = 5 * floor((_PAGE[0]+_PAGE[2]-width)/10)
    y0 = 5 * floor((_PAGE[1]+_PAGE[3]-height)/10)
    zones, anchors = [], {}
    for left, top, w, h, title, positions in plan + extra:
        x, y = (40, 195-h) if extra and title == extra[0][4] else (x0+left, y0+height-top-h)
        zones.append([x, y, w, h, title])
        for ref, (cx, cy) in positions.items():
            anchors[ref] = [x+5+cx, y+5+cy]
    return zones, anchors, cells


def _absolute(label, x, y):
    u, v, *style = label
    return [u+x, v+y, *style]


def _drawing(parts, symbols, layout, live):
    zones, anchors, cells = layout
    labels, wires, occupied, lines, tips = {}, [], [], [], set()
    _need(live.keys() == parts.keys(), 'placed designators differ from IR')
    for ref, (x, y) in anchors.items():
        part, cell = parts[ref], cells[ref]
        symbol = symbols[part['sku']]
        pins = live[ref]['pins']
        _need(live[ref]['xy'] == [x, y] and live[ref]['sku'] == part['sku'] and
              sorted((n, px, py) for n, px, py, _ in pins) ==
              sorted((n, x+dx, y+dy) for n, dx, dy, _ in symbol['pins']), f'{ref} runtime hotspot drift: {pins}')
        connected = {(px, py): (px, py, part['pins'][n]) for n, px, py, _ in pins if part['pins'][n]}
        _need(len(connected) == sum(bool(part['pins'][n]) for n, *_ in pins), f'{ref} coincident pins')
        l, b, r, t = _body(symbol)
        occupied.append(((x+l, y+b, x+r, y+t), ref))
        labels[ref] = [_absolute(label, x, y) for label in cell['labels']]
        for wire in cell['wires']:
            path = [v+(x if i%2 == 0 else y) for i, v in enumerate(wire['path'])]
            label = _absolute(wire['label'], x, y)
            net = label[2]
            # Bind both ends of a branch to actual contacts, including repeated USB 0.
            for index in ([0, len(path)-2] if len(path) == 8 else [0]):
                point = tuple(path[index:index+2])
                _need(point in connected, f'{ref} detached {net}')
                px, py, assigned = connected.pop(point)
                _need(assigned == net, f'{ref} wrong rail at {point}')
                path[index:index+2] = px, py
                tips.add(point)
            if wire['flag']:
                occupied.append((_flag_box(*path[-2:], net), ref+' '+net))
            for i in range(0, len(path)-2, 2):
                lines.append((ref, path[i:i+4]))
            wires.append([wire['flag'], path, label])
        _need(not connected, f'{ref} unconnected hotspots {connected}')
    text = [v for pair in labels.values() for v in pair] + [w[2] for w in wires]
    for x, y, width, height, title in zones:
        text.append([x+width/2, y+height-14, title, 11, 0])
    _check_geometry(occupied, text, lines, tips)
    return labels, wires


def _check_geometry(occupied, labels, lines, tips):
    route = {}
    for ref, (x, y, u, v) in lines:
        _need((x == u) != (y == v) and all(z % 5 == 0 for z in (x, y, u, v)),
              f'{ref} non-Manhattan or off-grid wire')
        dx, dy = (u > x)-(u < x), (v > y)-(v < y)
        for i in range(0, int(abs(u-x)+abs(v-y))+1, 5):
            point = x+dx*i, y+dy*i
            _need(point not in route or (i == 0 and route[point] == ref and point not in tips),
                  f'{ref} wire crossing {point}')
            route[point] = ref
        rect = min(x, u)-.7, min(y, v)-.7, max(x, u)+.7, max(y, v)+.7
        for box, key in occupied:
            if not _overlap(rect, box):
                continue
            # Bound the permitted pin penetration by the 2-unit end-cap margin.
            middle = min(x+dx*3, u-dx*3), min(y+dy*3, v-dy*3), max(x+dx*3, u-dx*3), max(y+dy*3, v-dy*3)
            _need(key.split()[0] == ref and not _overlap(middle, box), f'wire through {key}: {rect}')
    items = occupied + [(_label_box(*label), label[2]) for label in labels]
    for i, (box, key) in enumerate(items):
        _need(_PAGE[0] <= box[0] and box[2] <= _PAGE[2] and box[3] <= _PAGE[3]
              and (_PAGE[1] <= box[1] or (box[2] <= 440 and 40 <= box[1])),
              f'{key} outside A4 drawing area')
        for other, name in items[:i]:
            _need(not _overlap(box, other), f'{key} overlaps {name}: {box} {other}')
        if i >= len(occupied):
            for _, (x, y, u, v) in lines:
                _need(not _overlap(box, (min(x,u)-.7, min(y,v)-.7, max(x,u)+.7, max(y,v)+.7)),
                      f'{key} overlaps wire')


_PLACE = '''
if(a.first) check(!(await S.getAll(ESCH_PrimitiveComponentType.COMPONENT)).length &&
                  !(await eda.sch_PrimitiveWire.getAll()).length,'non-empty sheet');
const lib=check(await eda.lib_LibrariesList.getSystemLibraryUuid(),'library'),placed={};
for(const [ref,sku,x,y,ids] of a.rows){
    const dev=await eda.lib_Device.get(ids[0],lib);
    check(dev?.property.supplierId===sku && dev.property.supplier==='LCSC' && dev.uuid===ids[0] &&
          dev.association.footprintUuid===ids[1] && dev.association.symbolUuid===ids[2],'library '+ref+' '+sku);
    const c=check(await S.create(dev,x,y,'',0,false,true,true),'place '+ref);
    const edit=c.toAsync(), id=c.getState_PrimitiveId();
    edit.setState_Designator(ref);
    edit.setState_UniqueId(id);
    check(await edit.done(),'identity '+ref);
    placed[ref]=id;
}
return placed;
'''
_READ = '''
const rows={};
for(const c of await S.getAll(ESCH_PrimitiveComponentType.COMPONENT)){
    const ref=c.getState_Designator(), id=c.getState_PrimitiveId();
    check(ref&&!rows[ref]&&id&&c.getState_UniqueId()===id&&c.getState_Supplier()==='LCSC','identity '+ref);
    const pins=await S.getAllPinsByPrimitiveId(id);
    check(pins?.length,'pins '+ref);
    rows[ref]={id,sku:c.getState_SupplierId(),xy:[c.getState_X(),c.getState_Y()],
               pins:pins.map(p=>[String(p.getState_PinNumber()),p.getState_X(),p.getState_Y(),
                                  p.getState_NoConnected()===true])};
}
return rows;
'''
_STYLE = '''
const A=eda.sch_PrimitiveAttribute,center=ESCH_PrimitiveTextAlignMode.CENTER;
async function style(parent,key,label,color,value){
    const [x,y,text,fontSize,rotation]=label;
    const attrs=(await A.getAll(parent)).filter(v=>v.getState_Key()===key);
    check(attrs.length===1,'missing '+key+' '+parent+' '+text);
    const opts={x,y,fontSize,rotation,color,fontName:'Arial',alignMode:center,
                valueVisible:true,keyVisible:false,bold:key==='Designator'};
    if(value)opts.value=value;
    check(await A.modify(attrs[0].getState_PrimitiveId(),opts),'style '+text);
}
'''
_DECORATE = _STYLE + '''
for(const [x,y,w,h,title] of a.zones){
    check(await eda.sch_PrimitiveRectangle.create(x,y+h,w,h,0,0,'#8EAAB9','none',1),'zone '+title);
    check(await eda.sch_PrimitiveText.create(x+w/2,y+h-14,title,0,'#14546A','Arial',11,true,false,false,center),'title');
}
for(const [id,ref,name] of a.rows){
    await style(id,'Designator',ref,'#153454');
    await style(id,'Name',name,'#36516A',name[2]);
}
return a.rows.length;
'''
_WIRE = _STYLE + '''
for(const [flag,path,label] of a.rows){
    const net=label[2],W=eda.sch_PrimitiveWire;
    if(flag){
        const [x,y]=path.slice(-2);
        const marker=check(await S.createNetFlag(net==='GND'?'Ground':'Power',net,x,y,0,false),'flag '+net);
        const id=marker.getState_PrimitiveId(), pins=await S.getAllPinsByPrimitiveId(id);
        check(pins.length===1&&pins[0].getState_X()===x&&pins[0].getState_Y()===y,'flag hotspot '+net);
        check(await W.create(path),'rail '+net);
        await style(id,'Name',label,'#963F2D');
    } else {
        const wire=check(await W.create(path,net),'wire '+net+' '+path);
        await style(wire.getState_PrimitiveId(),'Name',label,'#235983');
    }
}
return a.rows.length;
'''
_READ_LINES = _SAVE + '''
const stable=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000});
check(stable.ok,'wire consistency: '+JSON.stringify(stable));
return (await eda.sch_PrimitiveWire.getAll()).map(w=>w.getState_Line());
'''
_NC = '''
let count=0;
for(const [id,numbers] of a.rows){
    for(const pin of await S.getAllPinsByPrimitiveId(id)){
        if(!numbers.includes(String(pin.getState_PinNumber())))continue;
        const p=check(await eda.sch_PrimitivePin.get(pin.getState_PrimitiveId()),'missing NC pin');
        const edit=p.toAsync();
        edit.setState_NoConnected(true);
        check(await edit.done(),'NC '+id);
        count++;
    }
}
return count;
'''


def _batch(rows, count=64):
    for i in range(0, len(rows), count):
        yield rows[i:i+count]


def _route_key(path):
    """W.create accepts one continuous path with adjacent vertices sharing an edge."""
    return tuple(sorted(_segment(*path[i:i+4]) for i in range(0, len(path)-2, 2)))


def _measured_key(lines):
    """getState_Line returns independent x1,y1,x2,y2 records in arbitrary order."""
    _need(lines, 'empty native wire')
    groups = lines if isinstance(lines[0], list) else (lines,)
    _need(all(group and len(group) % 4 == 0 for group in groups), 'incomplete native segment')
    return tuple(sorted(_segment(*group[i:i+4]) for group in groups for i in range(0, len(group), 4)))


def compile_schematic(execute, parts, ids):
    """Place and connect the caller's board. Return JSON evidence for verify_schematic."""
    symbols = _catalog(parts, ids)
    layout = _layout(parts, symbols)
    zones, anchors, _ = layout
    rows = [[ref, p['sku'], *anchors[ref], symbols[p['sku']]['ids']] for ref, p in parts.items()]
    placed = {}
    for batch in _batch(rows):
        placed.update(execute(_PLACE, rows=batch, first=not placed))
    live = execute(_READ)
    _need({ref: p['id'] for ref, p in live.items()} == placed and len(set(placed.values())) == len(parts),
          'component unique IDs')
    labels, wires = _drawing(parts, symbols, layout, live)
    for i, batch in enumerate(_batch([[placed[r], *v] for r, v in labels.items()])):
        _need(execute(_DECORATE, rows=batch, zones=zones if not i else []) == len(batch), 'captions')
    for batch in _batch(wires):
        _need(execute(_WIRE, rows=batch) == len(batch), 'wire count')
    nc = [[placed[r], [n for n, net in p['pins'].items() if not net]] for r, p in parts.items()]
    count = sum(execute(_NC, rows=batch) for batch in _batch([v for v in nc if v[1]], 16))
    actual = Counter(map(_measured_key, execute(_READ_LINES)))
    expected = Counter(_route_key(path) for _, path, _ in wires)
    if actual != expected:
        raise ValueError(f'native wire geometry differs from measured hotspots: '
                         f'missing {expected-actual}, unexpected {actual-expected}')
    final = execute(_READ)
    for ref, p in live.items():
        for pin in p['pins']:
            pin[3] = not parts[ref]['pins'][pin[0]]
        _need(p == final[ref], f'{ref} NC or identity drift')
    _need(final.keys() == parts.keys() and count == sum(v[3] for p in final.values() for v in p['pins']),
          'NC count')
    return {'parts': final, 'library': {k: v['ids'] for k, v in symbols.items()}, 'nc': count,
            'wires': len(wires), 'zones': zones}


def _documents(path):
    """Apply edits/deletions within their native document, including embedded libraries."""
    docs = {}
    for header, data in stream(path):
        kind = header['type']
        if kind == 'DOCHEAD':
            key = (data['docType'], data['uuid'])
            _need(key not in docs, f'duplicate native document {key}')
            current = docs[key] = defaultdict(dict)
        elif kind in {'META', 'PART', 'PIN', 'ATTR', 'COMPONENT', 'WIRE', 'LINE', 'RECT', 'TEXT'}:
            key = header['id']
            if data is None:
                current[kind].pop(key, None)
            else:
                current[kind][key] = data
    return docs


def _attributes(doc):
    result = defaultdict(dict)
    for v in doc['ATTR'].values():
        owner, key = v['parentId'], v['key']
        _need(key not in result[owner], f'duplicate {owner} {key}')
        result[owner][key] = v
    return result


def _resolve_visibility(fields, defaults):
    """Page-level null inherits the symbol part setting. Explicit false overrides true."""
    for key, row in fields.items():
        if key in defaults:
            for prop in ('valueVisible', 'keyVisible'):
                if row.get(prop) is None:
                    row[prop] = defaults[key].get(prop)


def _source(doc):
    return doc['META']['META']['source'].split('|')[0]


def _native_parts(docs, page, attrs, parts, evidence):
    anchors, symbols, flags, marked = {}, {}, {}, set()
    frames = 0
    for uid, component in page['COMPONENT'].items():
        fields = {k: v['value'] for k, v in attrs[uid].items()}
        x, y = component['x'], component['y']
        _need(not component['rotation'] and not component['isMirror'], f'component pose {uid}')
        if 'Company' in fields:
            frames += 1
            continue
        sid = fields['Symbol']
        symbol = docs['SYMBOL', sid]
        pin_fields = _attributes(symbol)
        _resolve_visibility(attrs[uid], pin_fields[component['partId']])
        if 'Designator' not in fields:
            net = fields['Name']
            kind = 'Ground-GND' if net == 'GND' else 'Power-5V'
            _need(net in _POWER and net == fields['Global Net Name'] and (x, y) not in flags
                  and symbol['META']['META']['title'] == kind, f'power flag {net}')
            pin, = symbol['PIN'].values()
            _need((pin['x'], pin['y']) == (0, 0), f'flag anchor {net}')
            flags[x, y] = uid, net
            continue
        ref, sku = fields['Designator'], fields['Supplier Part']
        _need(ref in parts and ref not in anchors and parts[ref]['sku'] == sku and fields['Supplier'] == 'LCSC'
              and fields['Unique ID'] == uid == evidence['parts'][ref]['id'], f'component identity {ref}')
        anchors[ref] = [x, y]
        device = docs['DEVICE', fields['Device']]
        props = device['META']['META']['attributes']
        fp = props['Footprint']
        _need(fields['Add into BOM'] == fields['Convert to PCB'] == 'yes'
              and props['Symbol'] == sid and props['Supplier Part'] == sku and props['Supplier'] == 'LCSC'
              and props['Manufacturer Part'] == fields['Manufacturer Part'] and fields.get('Footprint') in (None, '', fp)
              and [_source(device), _source(docs['FOOTPRINT', fp]), _source(symbol)] == evidence['library'][sku],
              f'{ref} native device/footprint/symbol binding')
        pins = []
        for pid, pin in symbol['PIN'].items():
            _need(pin['partId'] == component['partId'], f'{ref} subpart mismatch')
            n = str(pin_fields[pid]['Pin Number']['value'])
            dx, dy = pin['x'], pin['y']
            pins.append([n, dx, dy, pin['rotation']])
            nc = not parts[ref]['pins'][n]
            pin_id = uid+'-'+pid
            mark = attrs[pin_id].get('NO_CONNECT')
            if nc:
                _need(mark and mark['value'] == 'yes' and [mark['x'], mark['y']] == [x+dx, y+dy],
                      f'{ref}.{n} missing or detached NC')
                marked.add(pin_id)
            else:
                _need(not mark or mark['value'] == 'no', f'{ref}.{n} NC on connected pin')
        specs = {'pins': pins, 'box': symbol['PART'][component['partId']]['BBOX'], 'mpn': fields['Manufacturer Part']}
        _need(symbols.setdefault(sku, specs) == specs, f'{ref} conflicting symbols')
        _need(sorted(evidence['parts'][ref]['pins']) == sorted(
            [n, x+u, y+v, not parts[ref]['pins'][n]] for n, u, v, _ in pins), f'{ref} disk/runtime pins or NC')
    _need(frames == 1 and anchors.keys() == parts.keys() and symbols.keys() == evidence['library'].keys(),
          'native sheet inventory')
    _need(len(marked) == evidence['nc'] and marked == {
        k for k, v in attrs.items() if v.get('NO_CONNECT', {}).get('value') == 'yes'}, 'orphan NC')
    return anchors, symbols, flags


def _segment(x, y, u, v):
    return tuple(sorted(((x, y), (u, v))))


def _signed_wires(page, attrs, expected, flags):
    """Compare whole conductor islands, allowing arbitrary segment direction and ordering."""
    lines = defaultdict(list)
    for row in page['LINE'].values():
        lines[row['lineGroup']].append(_segment(*(row[k] for k in ('startX', 'startY', 'endX', 'endY'))))
    _need(lines.keys() == page['WIRE'].keys() and len(lines) == len(expected), 'wire count or ownership')
    islands = {tuple(sorted(group)): key for key, group in lines.items()}
    for flag, path, label in expected:
        segments = _route_key(path)
        uid = islands.pop(segments, None)
        _need(uid, f'detached or altered wire {label[2]} {path}')
        net = attrs[uid]['NET']
        if flag:
            vertices = [xy for xy in zip(path[::2], path[1::2]) if xy in flags]
            _need(len(vertices) == 1, f'missing or ambiguous flag {label[2]}')
            marker, name = flags.pop(vertices[0])
            _need(name == label[2] and net['value'] in ('', name), f'detached flag {label[2]}')
            yield marker, 'Name', label
        else:
            _need(net['value'] == label[2], f'wrong net on wire {path}')
            yield uid, 'NET', label
    _need(not islands and not flags, 'orphan conductor or flag')


def _audit_label(row, expected):
    actual = [row['x'], row['y'], row['value'], row['fontSize'], row['rotation']]
    _need(actual == expected and row['align'] == 'CENTER_MIDDLE' and row['fontFamily'] == 'Arial',
          f'label geometry {actual} expected {expected}')


def verify_schematic(path, parts, evidence):
    """Replay active .esch2 geometry offline against the solved board and measured pin evidence."""
    docs = _documents(Path(path))
    page, = [doc for (kind, _), doc in docs.items() if kind == 'SCH_PAGE']
    attrs = _attributes(page)
    anchors, symbols, flags = _native_parts(docs, page, attrs, parts, evidence)
    groups, cells = _groups(parts, symbols)
    zones = evidence['zones']
    _need(len(zones) == len(groups) == len(page['RECT']) == len(page['TEXT'])
          and {z[4] for z in zones} == groups.keys(), 'functional zone count')
    rectangles = Counter((min(v['dotX1'], v['dotX2']), min(v['dotY1'], v['dotY2']),
                          abs(v['dotX2']-v['dotX1']), abs(v['dotY2']-v['dotY1'])) for v in page['RECT'].values())
    _need(rectangles == Counter(tuple(z[:4]) for z in zones)
          and all(not row.get('rotation') for row in page['RECT'].values()), 'zone outlines')
    captions = {v['value']: v for v in page['TEXT'].values()}
    boxes = []
    for x, y, w, h, title in zones:
        box = x, y, x+w, y+h
        _need(_PAGE[0] <= x and x+w <= _PAGE[2] and y+h <= _PAGE[3] and
              (y >= _PAGE[1] or (x+w <= 440 and y >= 40)) and w >= _width(title, 11)+20,
              f'{title} outside frame or too narrow')
        _need(not any(_overlap((x-10, y-10, x+w+10, y+h+10), other) for other in boxes), 'zone clearance')
        boxes.append(box)
        _audit_label(captions[title], [x+w/2, y+h-14, title, 11, 0])
        for ref in groups[title]:
            u, v = anchors[ref]
            l, b, r, t = cells[ref]['bounds']
            _need(x+5 <= u+l and u+r <= x+w-5 and y+5 <= v+b and v+t <= y+h-30, f'{ref} zone intrusion')
    labels, wires = _drawing(parts, symbols, (zones, anchors, cells), evidence['parts'])
    _need(len(wires) == evidence['wires'], 'runtime wire count')
    expected = {(evidence['parts'][ref]['id'], key): label for ref, pair in labels.items()
                for key, label in zip(('Designator', 'Name'), pair)}
    flag_count = len(flags)
    for uid, key, label in _signed_wires(page, attrs, wires, flags):
        expected[uid, key] = label
    for (uid, key), label in expected.items():
        row = attrs[uid][key]
        _need(row['valueVisible'] and not row['keyVisible'], f'hidden {key} {label[2]}')
        _audit_label(row, label)
    for uid, fields in attrs.items():
        if 'Company' in fields:
            continue
        for key, row in fields.items():
            if row.get('keyVisible') or (row.get('valueVisible') and row['value']):
                _need((uid, key) in expected, f'unexpected visible label {uid} {key}')
    return {'ok': True, 'parts': len(parts), 'pins': sum(len(p['pins']) for p in evidence['parts'].values()),
            'nc': evidence['nc'], 'wires': len(wires), 'segments': len(page['LINE']), 'flags': flag_count,
            'labels': len(expected), 'zones': len(zones)}
