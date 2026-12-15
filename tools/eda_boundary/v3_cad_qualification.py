"""Greenfield qualification on an owned, visible, offline EasyEDA 4.1.126 renderer."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import ntpath
from contextlib import closing
import shutil
import subprocess
import tempfile

from tools.eda_boundary.native_netlists import pcb_identity
from tools.eda_boundary.native_records import effective_records, stream
from tools.eda_boundary.native_r6_review import CLI as AUDITED_CLI_SHA
from tools.eda_boundary.normalize_staging_format import append_records, normalize
from tools.eda_boundary.v3_elib import DEFAULT_ELIB, XH_250, _connect, _xh_geometry, elib_qualification, lookup_bom
from tools.eda_boundary.validate_eprj3_bundle import TYPES, validate_bundle

EDITOR = Path('E:/lceda-pro/lceda-pro.exe')
TMP = Path('D:/Wish2Care_Toolchains/tmp')
PARTS = {
    'Q1': [('R1', 'C25804', 400, 400), ('R2', 'C23162', 600, 400)],
    'Q2': [('U1', 'C82227', 300, 500), ('J1', 'C64520', 550, 500),
           ('J2', 'C161860', 800, 500), ('J3', 'C161861', 550, 250)],
}
RECEIPT = 'cad-qualification-r1.json'


def _need(value, reason):
    if not value:
        raise ValueError(reason)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cli(*args, allow_invalid=False, source=None):
    env = dict(os.environ, TEMP=str(TMP), TMP=str(TMP), TMPDIR=str(TMP))
    env.pop('NODE_OPTIONS', None)
    result = subprocess.run([EDITOR, *args, '--json'], cwd=TMP, env=env, capture_output=True, timeout=130,
                            input=source.encode('utf-8') if source is not None else None)
    envelope = json.loads(result.stdout)
    if allow_invalid and 'value' in envelope and envelope['value'].get('ok') is False:
        return envelope['value']
    _need(result.returncode == 0 and envelope['ok'] is True, (args[0], envelope.get('error')))
    return envelope['value']


def _local_path(value):
    if not value:
        return False
    path = PureWindowsPath(ntpath.normpath(value))
    if os.name == 'nt' and path.is_absolute():
        path = PureWindowsPath(Path(path).resolve())
    return any(path.is_relative_to(base) for base in ('E:/Wish2Care', 'D:/Wish2Care_Toolchains'))


def registry_evidence(rows=None):
    """Record the scope without leaking another project's title, ID or path."""
    rows = _cli('session', 'list') if rows is None else rows
    active = [s for s in rows if s['origin'] == 'cli' and s['status'] != 'closed']
    foreign = []
    unknown = local = 0
    for s in active:
        path = s.get('path')
        if not path or not PureWindowsPath(path).is_absolute():
            unknown += 1
        elif _local_path(path):
            local += 1
        else:
            foreign.append(hashlib.sha256(ntpath.normcase(path).encode()).hexdigest())
    return dict(remaining_cli=local, external_paths_sha256=sorted(foreign), unidentified=unknown,
                active_cli=len(active))


def _identity(opened, prior, rows, path):
    sid = opened['sessionId']
    _need(sid and sid not in prior and opened.get('renderId') and opened.get('headless') is False
          and opened.get('path') and PureWindowsPath(opened['path']) == PureWindowsPath(path), 'not a fresh path-bound session')
    matches = [r for r in rows if r['sessionId'] == sid]
    _need(len(matches) == 1, 'ambiguous renderer')
    row = matches[0]
    _need(row['origin'] == 'cli' and row['status'] == 'alive' and row['headless'] is False
          and row['renderId'] == opened['renderId'] and row.get('path')
          and PureWindowsPath(row['path']) == PureWindowsPath(path), 'unowned renderer')
    return sid


@contextmanager
def _session(report, project):
    from eda_adapter.family_builder import _guard
    path = str(_guard(project))
    _need(project.suffix == '.eprj3' and project.is_file(), 'project path required')
    before = _cli('session', 'list')
    prior = {s['sessionId'] for s in before}
    _need(not any(s['status'] != 'closed' and s.get('path') and PureWindowsPath(s['path']) == project
                  for s in before), 'target already open')
    opened = _cli('open', '--headless', 'false', '--path', path)

    def owned():
        return _identity(opened, prior, _cli('session', 'list'), path)

    sid = owned()
    row = dict(origin='cli', headless=False, project=project.name, session_sha256=hashlib.sha256(sid.encode()).hexdigest(),
               before=registry_evidence(before), calls=[])
    report['sessions'].append(row)

    def call(code, **args):
        encoded = json.dumps(args, ensure_ascii=False, separators=(',', ':'))
        # Generated SES payloads can exceed the Windows command-line limit.
        result = _cli('invoke', '--session', owned(), '--ext-uuid', 'eda', '--timeout', '95000',
                      '--code-file', '-', '--args', encoded, source=code)
        row['calls'].append(hashlib.sha256((code + '\n' + encoded).encode()).hexdigest())
        return result

    try:
        yield call
    finally:
        closed = _cli('session', 'close', '--session', owned(), '--destroy', 'true')
        _need(closed['sessionId'] == sid and closed['status'] == 'closed', 'close failed')
        after = _cli('session', 'list')
        _need(all(r['status'] == 'closed' for r in after if r['sessionId'] == sid), 'session still active')
        row.update(status=closed['status'], **registry_evidence(after))
        _need(row['remaining_cli'] == 0, 'Wish2Care CLI session still active')


def empty_project(project, sku):
    """Bootstrap an empty folder descriptor before the first path-bound open."""
    from eda_adapter.family_builder import _guard
    _guard(project)
    device = lookup_bom(sku)[sku]['device_uuid']
    with closing(_connect(DEFAULT_ELIB)) as db:
        owner, = db.execute('SELECT owner_uuid FROM devices WHERE uuid=?', (device,)).fetchone()
    _need(owner and project.suffix == '.eprj3' and not any(project.parent.iterdir()), 'fresh folder required')
    profile = {key: {} for key in ('boards', 'schematics', 'sheets', 'pcbs', 'panels', 'blockSymbols',
                                   'simSchematics', 'simulations')}
    profile['owner'] = {'uuid': owner}
    doc = dict(name=project.stem, creator_uuid=owner, modifier_uuid=owner, owner_uuid=owner,
               format='folder', ticket=1, g_ticket=1, boards=[], config={'settings': {}}, profile=profile)
    with project.open('xb') as handle:
        handle.write(json.dumps(doc, separators=(',', ':')).encode())
    _need(json.loads(project.read_bytes()) == doc, 'empty folder descriptor')
    return dict(saved=True, sha256=_sha(project))


_TREE = '''
const a=__CLI__.args, project=eda.dmt_Project, B=eda.dmt_Board;
const deadline=Date.now()+45000;
let p;
do {
    p=await project.getCurrentProjectInfo();
    if(p) break;
    await new Promise(resolve=>setTimeout(resolve,200));
} while(Date.now()<deadline);
if(p?.friendlyName!==a.name || !(await project.waitForReady(p.uuid,20000))) throw Error('project not ready');
// The offline editor can signal READY before it materializes the first blank board.
async function populated(count) {
    const until=Date.now()+18000;
    do {
        const rows=await B.getAllBoardsInfo();
        if(rows.length===count && rows.every(b=>b.schematic?.page?.[0]?.uuid && b.pcb?.uuid)) return rows;
        if(rows.length>count) throw Error('unexpected board count '+rows.length);
        await new Promise(resolve=>setTimeout(resolve,200));
    } while(Date.now()<until);
    throw Error('board tree incomplete');
}
let created;
const count=a.count??2;
if(a.create) {
    for(let n=1;n<count;n++){
        await populated(n);
        created=await B.createBoard();
        if(!created || !(await project.waitForReady(p.uuid,20000))) throw Error('new board');
    }
}
const boards=await populated(count);
return {uuid:p.uuid,created,boards:boards.map(b=>({name:b.name,board:b.uuid,sch:b.schematic.uuid,
 page:b.schematic.page[0].uuid,pcb:b.pcb.uuid})).sort((l,r)=>l.name.localeCompare(r.name))};
'''
_OPEN = '''
const a=__CLI__.args, D=eda.dmt_EditorControl;
if((await eda.dmt_Project.getCurrentProjectInfo())?.uuid!==a.pid) throw Error('wrong project');
const tab=await D.openDocument(a.doc);
if(!tab||!(await D.waitForDocumentReady(tab,20000))) throw Error('document not ready');
return (await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid===a.doc;
'''
_GUARD = '''
const a=__CLI__.args, check=(x,m)=>{if(!x)throw Error(m);return x;};
const S=eda.sch_PrimitiveComponent, P=eda.pcb_PrimitiveComponent, D=eda.dmt_EditorControl;
check((await eda.dmt_Project.getCurrentProjectInfo())?.uuid===a.pid,'wrong project');
const current=await eda.dmt_SelectControl.getCurrentDocumentInfo();
const tabId=current?.uuid===a.doc?current.tabId:await D.openDocument(a.doc);
check(tabId&&await D.waitForDocumentReady(tabId,30000),'tab not ready');
const f=await eda.dmt_SelectControl.getCurrentDocumentInfo();
check(f?.uuid===a.doc&&f.tabId===tabId&&f.parentProjectUuid===a.pid,'document identity');
check(f.documentType===(a.pcb?EDMT_EditorDocumentType.PCB:EDMT_EditorDocumentType.SCHEMATIC_PAGE),'type');
'''
_PLACE = '''
check(!(await S.getAll(ESCH_PrimitiveComponentType.COMPONENT)).length,'non-empty sheet');
const lib=await eda.lib_LibrariesList.getSystemLibraryUuid(), placed={};
for(const [ref,sku,x,y] of a.parts){
    const dev=await eda.lib_Device.getByLcscIds(sku,lib);
    check(dev?.otherProperty['Supplier Part']===sku && dev.uuid===a.ids[sku][0]
          && dev.footprintUuid===a.ids[sku][1],'wrong library binding');
    const c=check(await S.create(dev,x,y,'',0,false,true,true),'place');
    const edit=c.toAsync(), id=c.getState_PrimitiveId();
    edit.setState_Designator(ref);
    edit.setState_UniqueId(id);
    check(await edit.done(),'commit designator and identity');
    placed[ref]={sku,device:dev.uuid,footprint:dev.footprintUuid,id};
}
return placed;
'''
_WIRE = '''
const ends={};
for(const c of await S.getAll(ESCH_PrimitiveComponentType.COMPONENT)){
    const pins=await S.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
    ends[c.getState_Designator()]=Object.fromEntries(pins.map(p=>[p.getState_PinNumber(),[p.getState_X(),p.getState_Y()]]));
}
for(const [kind,n,i,dy] of [['Power','3V3','1',60],['Ground','GND','2',-60]]){
    const p=ends.R1[i], q=ends.R2[i];
    const flag=check(await S.createNetFlag(kind,n,p[0],p[1]+dy),n);
    const [pin]=await S.getAllPinsByPrimitiveId(flag.getState_PrimitiveId());
    const x=pin.getState_X(),y=pin.getState_Y();
    check(p[0]===x && await eda.sch_PrimitiveWire.create([...p,x,y,q[0],y,...q]),'connect '+n);
}
'''
_ISOLATE = '''
// Unpowered geometry coupon. An async pin edit preserves the native Y direction.
for(const c of await S.getAll(ESCH_PrimitiveComponentType.COMPONENT)){
    for(const pin of await S.getAllPinsByPrimitiveId(c.getState_PrimitiveId())){
        const edit=(await eda.sch_PrimitivePin.get(pin.getState_PrimitiveId())).toAsync();
        edit.setState_NoConnected(true);
        check(await edit.done(),'NC');
    }
}
'''
_SAVE = '''
check(await eda.sch_Document.save(),'save');
check((await eda.sch_SourceDocument.waitForPersistReady({projectId:a.pid,timeoutMs:25000})).ok,'persist');
'''
_DRC = '''
const stable=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:25000});
check(stable.ok,'consistency');
const strict=await eda.sch_Drc.check(true,false,false);
return {stable:stable.ok,strict,findings:await eda.sch_Drc.check(true,false,true)};
'''
_IMPORT = '''
check(!(await P.getAll()).length,'non-empty PCB');
const imported=check(await eda.pcb_Document.importChanges(a.sch,true),'import');
const saved=check(await eda.pcb_Document.save(),'save');
const persist=await eda.sch_SourceDocument.waitForPersistReady({projectId:a.pid,timeoutMs:30000});
check(persist.ok,'persist');
return {imported,saved,persist,count:(await P.getAll()).length};
'''
_READ_SCH = '''
const data={};
for(const c of await S.getAll(ESCH_PrimitiveComponentType.COMPONENT)){
    const id=c.getState_PrimitiveId(),ref=c.getState_Designator();
    const pins=await S.getAllPinsByPrimitiveId(id);
    check(ref&&!data[ref]&&pins.length,'components');
    data[ref]={id,uid:c.getState_UniqueId(),pins:pins.map(p=>({n:p.getState_PinNumber(),
        name:p.getState_PinName(),x:p.getState_X(),y:p.getState_Y(),nc:p.getState_NoConnected()}))};
}
return data;
'''
_READ_PCB = '''
const data={};
for(const c of await P.getAll()){
    const id=c.getState_PrimitiveId(),ref=c.getState_Designator();
    const pads=await P.getAllPinsByPrimitiveId(id);
    check(ref&&!data[ref]&&pads.length,'pads');
    data[ref]={id,uid:c.getState_UniqueId(),pads:pads.map(p=>({n:p.getState_PadNumber(),
        x:p.getState_X(),y:p.getState_Y(),net:p.getState_Net()||''}))};
}
return data;
'''
_PNG = '''
let img;
if(a.pcb){
    check(await D.zoomToAllPrimitives(f.tabId),'zoom');
    await new Promise(resolve=>setTimeout(resolve,550));
    img=await D.getCurrentRenderedAreaImage(f.tabId);
}else img=await eda.sch_ManufactureData.getPngFile('coupon',{width:2400});
check(img?.type==='image/png' && await eda.sys_FileSystem.saveFileToFileSystem(a.path,img),'PNG');
return img.size;
'''


def _coupon(call, pid, board, label, ids, work, *, create):
    result = {}
    for kind, doc in [('sch', board['page']), ('pcb', board['pcb'])]:
        context = dict(pid=pid, doc=doc, pcb=kind == 'pcb')
        _need(call(_OPEN, **context), 'open document')

        def execute(script, **kwargs):
            return call(_GUARD + script, **context, **kwargs)

        if kind == 'sch':
            if create:
                result['placed'] = execute(_PLACE, parts=PARTS[label], ids=ids)
                result['drc'] = execute((_WIRE if label == 'Q1' else _ISOLATE) + _SAVE + _DRC)
            else:
                result['drc'] = execute(_DRC)
            _need(result['drc'] == {'strict': True, 'findings': [], 'stable': True}, result['drc'])
            result[kind] = execute(_READ_SCH)
        else:
            if create:
                result['import'] = execute(_IMPORT, sch=board['sch'])
            result[kind] = execute(_READ_PCB)
        for part in result[kind].values():
            part['pads' if kind == 'pcb' else 'pins'].sort(key=lambda item: item['n'])
        if not create:
            path = work / f'cad-{label}-{kind}.png'
            size = execute(_PNG, path=str(path))
            _need(path.stat().st_size == size and path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'), 'PNG export')
            result[path.name] = _sha(path)
    return result


def _format(file):
    raw = _sha(file)
    before = _cli('format', 'validate', '--file', file, '--lenient', 'false', allow_invalid=True)
    edits = 0
    if not before['ok'] or before['summary']['warning']:
        edits = normalize(file)
        if file.suffix in ('.esch2', '.epan2'):
            records = effective_records(file, TYPES[file.suffix][1])
            if not any(h['type'] == 'CANVAS' for h, _ in records):
                header = {'type': 'CANVAS', 'id': 'CANVAS', 'ticket': 1 + max(h['ticket'] for h, _ in records)}
                body = dict(originX=0, originY=0, snapXSize=1, snapYSize=1)
                if file.suffix == '.esch2':
                    body.update(yAxisDirection='up')
                else:  # Empty panel created by the editor along with Board1.
                    body.update(material='acrylic', thickness='0.8mm', print='Bottom Side', craft='Transparent',
                                desc='', coverColor='#FFFFFF', width='200mm', height='300mm',
                                orderWidth='200mm', orderHeight='300mm')
                record = json.dumps(header) + '||' + json.dumps(body) + '|'
                file.write_bytes(append_records(file.read_bytes(), [record]))
                edits += 1
    final = _cli('format', 'validate', '--file', file, '--lenient', 'false') if edits else before
    _need(final['ok'] and not (final['summary']['error'] or final['summary']['warning']), final['summary'])
    return {'raw_sha256': raw, 'raw': before['summary'], 'defaults': edits,
            'sha256': _sha(file), 'ok': final['ok'], 'strict': final['summary']}


def _physical(work, board, bundle):
    files = {r['uuid']: work / r['path'] for r in bundle['files']}
    records = effective_records(files[board['page']], 'SCH_PAGE')
    attrs, lines = {}, []
    for header, row in records:
        if header['type'] == 'LINE':
            lines.append([row[k] for k in ('startX', 'startY', 'endX', 'endY')])
        if header['type'] == 'ATTR':
            attrs.setdefault(row['parentId'], {})[row['key']] = row.get('value')
    parts = {}
    for ref, (fields, pads, _) in pcb_identity(files[board['pcb']], board['pcb']).items():
        uid = fields['Unique ID']
        for key in ('Device', 'Unique ID', 'Designator', 'Supplier Part'):
            _need(fields[key] == attrs[uid][key], f'{ref} native SCH/PCB {key}')
        parts[ref] = dict(uid=uid, sku=fields['Supplier Part'], device=fields['Device'],
                          footprint=fields['Footprint'], pads=pads)
    return {'parts': parts, 'lines': lines}


def _compare(report, library):
    geometry = {}
    for label, parts in PARTS.items():
        warm, cold = report['created'][label], report['reopened'][label]
        disk = report['physical'][label]
        _need(warm['import']['count'] == len(parts) and warm['import']['imported'] is True
              and warm['import']['saved'] is True and warm['import']['persist']['ok'] is True, 'import')
        _need(warm['drc'] == cold['drc'] == {'stable': True, 'strict': True, 'findings': []}, 'DRC')
        _need(warm['sch'] == cold['sch'] and warm['pcb'].keys() == cold['pcb'].keys(), f'{label} cold readback')
        expected = {r for r, *_ in parts}
        _need(warm['sch'].keys() == warm['pcb'].keys() == disk['parts'].keys() == expected, 'designators')
        if label == 'Q1':
            _need(len(disk['lines']) == 6 and all((x == u) != (y == v) for x, y, u, v in disk['lines']), 'wiring')
        for ref, sku, *_ in parts:
            part = warm['placed'][ref]
            sch, pcb, saved = warm['sch'][ref], warm['pcb'][ref], disk['parts'][ref]
            _need(sch['id'] == sch['uid'] == pcb['uid'] == part['id'] == saved['uid'] and pcb['id'], 'unique ID')
            restored = cold['pcb'][ref]
            _need(pcb['uid'] == restored['uid'] and pcb['id'] == restored['id'], 'cold PCB identity')
            _need([(p['n'], p['net']) for p in pcb['pads']] == [(p['n'], p['net']) for p in restored['pads']],
                  f'{ref} cold pad nets')
            # importChanges rounds the origin on the persisted 0.1 mil grid. A
            # common translation is distinct from a change in any pad spacing.
            for axis in ('x', 'y'):
                shifts = {round(q[axis] - p[axis], 8) for p, q in zip(pcb['pads'], restored['pads'])}
                _need(len(shifts) == 1 and abs(shifts.pop()) <= 0.1, f'{ref} cold {axis} pad drift')
            _need(part['sku'] == saved['sku'] == sku and [part['device'], part['footprint']] == report['ids'][sku], 'SKU')
            pads, pins = ({item['n']: item for item in items} for items in (pcb['pads'], sch['pins']))
            _need(len(pads) == len(pcb['pads']) == len(sch['pins']) and pins.keys() == pads.keys(), 'pin bijection')
            nets = {'1': '3V3', '2': 'GND'} if label == 'Q1' else {p: '' for p in pins}
            _need({k: v['net'] for k, v in pads.items()} == saved['pads'] == nets, 'pad nets')
            _need(all(pin['nc'] is (label == 'Q2') for pin in pins.values()), 'NC')
            if label == 'Q2':
                source = library['parts'][sku]
                _need({k: p['name'] for k, p in pins.items()} == source['pins'], 'pin roles')
                centers = {p['n']: dict(x_mil=p['x'], y_mil=p['y']) for p in restored['pads']}
                for axis in ('x_mil', 'y_mil'):
                    shifts = [centers[k][axis] - source['pads'][k][axis] for k in centers]
                    _need(max(shifts) - min(shifts) < 0.11, f'{sku} {axis} relative centers differ')
                if sku in XH_250:
                    geometry[sku] = _xh_geometry(centers, XH_250[sku])
                    _need(geometry[sku]['pitch_250_ok'], 'live XH pitch')
                else:
                    geometry[sku] = source['exposed_pad']
    return geometry


def _verify_sources(work, report):
    bundle = validate_bundle(work)
    _need(bundle == report['bundle'] and bundle['ok'] and len(bundle['files']) == 7, 'native project tree')
    _need(_sha(work / bundle['project']) == report['project_sha256'], 'native project hash')
    files = {item['uuid']: work / item['path'] for item in bundle['files']}
    for board in report['tree']['boards']:
        label = 'Q1' if board['name'] == report['board_created'] else 'Q2'
        physical = _physical(work, board, bundle)
        _need(physical == report['physical'][label], f'{label} persisted board')
        # The document registry uses project-local 16-digit IDs. The embedded
        # library source maps them to the 32-digit offline device/footprint IDs.
        source = {}
        doc = None
        for header, body in stream(files[board['page']]):
            if header['type'] == 'DOCHEAD':
                doc = (body['docType'], body['uuid'])
            elif header['type'] == 'META' and body and body.get('source'):
                source[doc] = body['source'].partition('|')[0]
        for ref, part in physical['parts'].items():
            ids = [source['DEVICE', part['device']], source['FOOTPRINT', part['footprint']]]
            _need(ids == report['ids'][part['sku']], f'{label} {ref} embedded device/footprint')


def verify_cad(directory):
    report = json.loads((directory / RECEIPT).read_bytes())
    _need(report['app_sha256'] == AUDITED_CLI_SHA == _sha(EDITOR) and report['version'].startswith('4.1.126.'), 'editor')
    _need(report['mode'] == 'OFFLINE' and report['bootstrap']['saved'] and report['board_created'], 'bootstrap')
    _need(report['import_params'] == ['uuid', 'force'] and report['bundle']['ok'], 'native API and bundle')
    sessions = report['sessions']
    count = 2 if 'sha256' in report['bootstrap'] else 3
    _need(len(sessions) == len({s['session_sha256'] for s in sessions}) == count and report['remaining_cli'] == 0
          and all(s['status'] == 'closed' and s['origin'] == 'cli' and s['headless'] is False
                  and s['remaining_cli'] == 0 for s in sessions), 'CLI postflight')
    library = elib_qualification()
    _need(library['ok'] and library['parts'] == report['library']['parts'], 'elib')
    _need(report['ids'] == _bindings() and report['geometry'] == _compare(report, library), 'live geometry')
    for label in PARTS:
        for kind in ('sch', 'pcb'):
            name = f'cad-{label}-{kind}.png'
            _need(_sha(directory / name) == report['reopened'][label][name], name)
    _need({r['path'] for r in report['bundle']['files']} == report['format'].keys(), 'strict source coverage')
    work = directory / 'native'
    _verify_sources(work, report)
    for relative, item in report['format'].items():
        _need(item['ok'] and item['strict']['error'] == item['strict']['warning'] == 0, relative)
        path = work / relative
        _need(path.resolve().is_relative_to(work.resolve()) and _sha(path) == item['sha256'], relative)
    return {'ok': True, 'geometry': report['geometry'], 'remaining_cli': report['remaining_cli'],
            'library_sha256': library['sha256'], 'recorded_library_sha256': report['library']['sha256'],
            'sha256': _sha(directory / RECEIPT), 'strict_documents': len(report['format'])}


def _bindings():
    devices = lookup_bom(sku for parts in PARTS.values() for _, sku, *_ in parts)
    return {sku: [v['device_uuid'], v['footprint_uuid']] for sku, v in devices.items()}


def capture(directory):
    _need(TMP.resolve() == TMP and _sha(EDITOR) == AUDITED_CLI_SHA, 'toolchain boundary')
    doctor = _cli('doctor')
    mode = _cli('mode', 'query')['mode']
    _need(doctor['connected'] and doctor['versionMatch'] and mode == 'OFFLINE', 'offline editor required')
    api = _cli('doc', 'api', '--class-name', 'PCB_Document', '--method-name', 'importChanges')
    params = [p['name'] for p in api['params']]
    _need(params == ['uuid', 'force'] and api['returns']['type'] == 'boolean', 'import API changed')
    library = elib_qualification()
    _need(library['ok'], 'library metadata required before placement')
    report = dict(version=doctor['bridgeVersion'], mode=mode, app_sha256=_sha(EDITOR), sessions=[],
                  import_params=params, library=library, ids=_bindings(), timestamp=datetime.now(timezone.utc).isoformat())
    work = Path(tempfile.mkdtemp(dir=TMP, prefix='v3cad-'))
    project = work / (work.name + '.eprj3')
    report['directory'] = str(work)
    print('CAD-Q1/Q2', work, flush=True)
    report['bootstrap'] = empty_project(project, 'C25804')
    report['blank_sha256'] = report['bootstrap']['sha256']
    with _session(report, project) as call:
        tree = call(_TREE, name=work.name, create=True)
        created = report['board_created'] = tree.pop('created')
        _need(len(tree['boards']) == 2, 'board count')
        boards = {('Q1' if b['name'] == created else 'Q2'): b for b in tree['boards']}
        report['tree'] = tree
        report['created'] = {k: _coupon(call, tree['uuid'], boards[k], k, report['ids'], work, create=True) for k in PARTS}
    print('Validating persisted native sources', flush=True)
    report['format'] = {p.relative_to(work).as_posix(): _format(p) for p in sorted(work.rglob('*')) if p.suffix in TYPES}
    report['project_sha256'] = _sha(project)
    bundle = report['bundle'] = validate_bundle(work)
    _need(bundle['ok'], bundle)
    report['physical'] = {k: _physical(work, board, bundle) for k, board in boards.items()}
    with _session(report, project) as call:
        _need(call(_TREE, name=work.name, create=False) == tree, 'cold project tree mismatch')
        report['reopened'] = {k: _coupon(call, tree['uuid'], boards[k], k, report['ids'], work, create=False) for k in PARTS}
    report['remaining_cli'] = registry_evidence()['remaining_cli']
    (work / 'readback.json').write_bytes(json.dumps(report, ensure_ascii=False).encode())
    report['geometry'] = _compare(report, library)
    directory.mkdir(parents=True, exist_ok=True)
    for relative in (project.name, *report['format']):
        target = directory / 'native' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work / relative, target)
    for path in work.glob('cad-*.png'):
        shutil.copyfile(path, directory / path.name)
    (directory / RECEIPT).write_bytes((json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode())
    return verify_cad(directory)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--capture', action='store_true', help='Create a fresh disposable D: project in owned sessions')
    args = parser.parse_args()
    print(json.dumps((capture if args.capture else verify_cad)(args.output_dir), indent=2))
