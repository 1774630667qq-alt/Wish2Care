"""Native PCB operations on the caller's guarded 4.1.126 document."""
from __future__ import annotations

import json
from math import cos, pi, sin, tau
from pathlib import Path
import shutil
import sys

from eda_adapter.industrial_silkscreen import FONT
from tools.eda_boundary.v3_cad_qualification import _need, _sha
from .dynamic_freerouting import route
from .gnd_continuity import audit_ground
from .macro_placer import place
from .silk import plan_silk

READ_PCB = '''
const data={};
for(const c of await P.getAll()){
    const id=c.getState_PrimitiveId(),ref=c.getState_Designator();
    const pads=await P.getAllPinsByPrimitiveId(id);
    check(ref&&!data[ref]&&pads.length,'pads '+ref);
    data[ref]={id,uid:c.getState_UniqueId(),sku:c.getState_SupplierId(),footprint:c.getState_Footprint()?.uuid,
        x:c.getState_X(),y:c.getState_Y(),angle:c.getState_Rotation(),pads:pads.map(p=>({n:String(p.getState_PadNumber()),
        x:p.getState_X(),y:p.getState_Y(),net:p.getState_Net()||''}))};
}
return data;
'''
_SAVE = '''
check(await eda.pcb_Document.save(),'save PCB');
check((await eda.sch_SourceDocument.waitForPersistReady({projectId:a.pid,timeoutMs:30000})).ok,'PCB persist');
'''
_RULES = '''
const drc=eda.pcb_Drc, cfg=(await drc.getCurrentRuleConfiguration()).config;
const safe=cfg.Spacing['Safe Spacing'].copperThickness1oz;
check(safe.isSetDefault&&safe.unit==='mm'&&safe.row[7]==='Copper/Plane Zone','unexpected stackup');
for(const [i,row] of safe.tables[1].content.entries()){
    for(let j=0;j<row.length;j++) row[j]=Math.max(row[j],(i===7||j===7?12:6)*.0254);
}
const via=cfg.Physics['Via Size'].viaSize;
check(via.unit==='mm','via unit');
via.form.viaOuterdiameterDefault=.6096;
via.form.viaInnerdiameterDefault=.3048;
check(await drc.overwriteCurrentRuleConfiguration(cfg),'clearance rules');
'''
_LAYOUT = '''
const doc=eda.pcb_Document, outline=eda.pcb_PrimitivePolyline, attr=eda.pcb_PrimitiveAttribute;
const L=EPCB_LayerId, {groupId}=await doc.beginCommandGroup('Wish2Care macro placement');
try {
    const old=await outline.getAll(undefined,L.BOARD_OUTLINE);
    check(old.length===Number(a.replace),'unexpected outline');
    if(old.length)check(await outline.delete(old),'replace outline');
    const frame=eda.pcb_MathPolygon.createPolygon(a.frame);
    check(await outline.create('',L.BOARD_OUTLINE,frame,1,false),'outline');
    const components=await P.getAll();
    check(components.length===Object.keys(a.origins).length,'inventory');
    for(const c of components){
        const ref=c.getState_Designator(),id=c.getState_PrimitiveId();
        const {x,y,angle}=a.origins[ref];
        check(await P.modify(id,{x,y,rotation:angle}),'place '+ref);
        const mark=a.silk[ref];
        let seen=0;
        for(const label of await attr.getAll(id)){
            const key=label.getState_Key(), lid=label.getState_PrimitiveId();
            if(key==='Designator'){
                check(await attr.modify(lid,{x:mark.x,y:mark.y,rotation:mark.angle,layer:L.TOP_SILKSCREEN,
                    fontFamily:a.font,fontSize:mark.size,lineWidth:6,alignMode:EPCB_PrimitiveStringAlignMode.CENTER,
                    keyVisible:false,valueVisible:true,mirror:false,reverse:false}),'silk '+ref);
                seen++;
            }else if(label.getState_ValueVisible()){
                check(await attr.modify(lid,{keyVisible:false,valueVisible:false}),'hide '+key);
            }
        }
        check(seen===1,'designator '+ref);
    }
    check(await doc.commitCommandGroup(groupId),'placement commit');
}catch(error){await doc.rollbackCommandGroup(groupId);throw error;}
'''
_DSN = '''
const dsn=check(await eda.pcb_ManufactureData.getDsnFile('board'),'DSN');
check(await eda.sys_FileSystem.saveFileToFileSystem(a.path,dsn),'DSN export');
return dsn.size;
'''
_IMPORT = '''
const ses=new File([__SESSION_TEXT__],'projected.ses',{type:'text/plain'});
check(ses.size===a.size&&await eda.pcb_Document.importAutoRouteSesFile(ses),'SES import');
'''
_FINISH = '''
const L=EPCB_LayerId, R=EPCB_PrimitiveRegionRuleType, doc=eda.pcb_Document;
const polygon=shape=>eda.pcb_MathPolygon.createPolygon(shape);
const rules=[R.NO_WIRES,R.NO_FILLS,R.NO_POURS];
const {groupId}=await doc.beginCommandGroup('Wish2Care mechanical guards and ground');
try {
    for(const [x,y,shape] of a.holes){
        check(await eda.pcb_PrimitivePad.create(L.MULTI,'',x,y,0,[EPCB_PrimitivePadShapeType.ELLIPSE,126,126],
            '',[EPCB_PrimitivePadHoleType.ROUND,126],0,0,0,false),'NPTH');
        check(await eda.pcb_PrimitiveRegion.create(L.MULTI,polygon(shape),[R.NO_COMPONENTS,...rules],
            'Mounting clearance',1,true),'hole region');
    }
    for(const shape of a.rf)check(await eda.pcb_PrimitiveRegion.create(L.MULTI,polygon(shape),rules,
        'U.FL clearance',1,true),'RF region');
    for(const layer of [L.TOP,L.BOTTOM]){
        check(await eda.pcb_PrimitivePour.create('GND',layer,polygon(a.fill),EPCB_PrimitivePourFillMethod.SOLID,
            false,layer===L.TOP?'GND_TOP':'GND_BOTTOM',0,.2,true),'plane '+layer);
    }
    check(await doc.commitCommandGroup(groupId),'guard commit');
}catch(error){await doc.rollbackCommandGroup(groupId);throw error;}
'''
_STITCH = '''
for(const [x,y] of a.points)check(await eda.pcb_PrimitiveVia.create('GND',x,y,12,24),'stitch');
'''
_TRIM = '''
for(const [layer,shape] of a.cuts)check(await eda.pcb_PrimitiveRegion.create(layer,
    eda.pcb_MathPolygon.createPolygon(shape),[EPCB_PrimitiveRegionRuleType.NO_POURS],
    'Isolated pour clearance',1,true),'trim island');
'''
_REPOUR = '''
const poured=await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
check(poured.length===2,'unsolved plane');
'''
DRC = '''
const strict=await eda.pcb_Drc.check(true,false,false),drc=await eda.pcb_Drc.check(true,false,true);
const rats=await eda.pcb_Document.getRatlines({limit:12});
return {strict,drc,rats};
'''
_EXPORT = '''
const M=eda.pcb_ManufactureData, sizes={};
for(const [name,generate] of [['bom.csv',()=>M.getBomFile('bom','csv')],
                             ['pnp.csv',()=>M.getPickAndPlaceFile('pnp','csv')],
                             ['gerber.zip',()=>M.getGerberFile('gerber')]]){
    const file=check(await generate(),name);
    check(file.size>0&&await eda.sys_FileSystem.saveFileToFileSystem(a.files[name],file),'save '+name);
    sizes[name]=file.size;
}
return sizes;
'''


def _box(x, y, u, v):
    return [x, y, 'L', x, v, u, v, u, y, x, y]


def _mount(x, y, clearance):
    r = (clearance + .1) / cos(pi / 32)
    points = [(round(x + r*cos(i*tau/32), 1), round(y + r*sin(i*tau/32), 1)) for i in range(33)]
    return [x, y, [*points[0], 'L', *(v for pair in points[1:] for v in pair)]]


def export_board(execute, folder: Path):
    files = {name: str(folder / name) for name in ('bom.csv', 'pnp.csv', 'gerber.zip')}
    sizes = execute(_EXPORT, files=files)
    _need(all(Path(path).stat().st_size == sizes[name] > 0 for name, path in files.items()), 'incomplete manufacturing export')
    return {name: _sha(folder / name) for name in files}


def compile_pcb(execute, parts, pcb: Path, folder: Path, scratch: Path):
    """Export the real unrouted board. Add native NPTHs after the guarded route.

    Native 4.1.126 writes the polygon vertices unchanged into .epcb2 and
    subtracts the lower outline corner during DSN export. Use positive Y for
    all primitives, keeping (0, 0) as the common origin.
    """
    attempts = []
    for attempt in range(3):
        work = scratch / str(attempt)
        work.mkdir(parents=True)
        layout = place(parts, attempt=attempt)
        silk = plan_silk(parts, layout)
        width, height = layout['width'], layout['height']
        _need(layout['channels']['ok'] and layout['channels']['max_utilization'] <= .75, 'channel capacity')
        dsn = work / 'board.dsn'
        size = execute(('' if attempt else _RULES) + _LAYOUT + _SAVE + _DSN,
                       origins=layout['placements'], silk=silk, font=FONT, frame=_box(0, 0, width, height),
                       replace=bool(attempt), path=str(dsn))
        _need(size == dsn.stat().st_size > 0, 'incomplete DSN')
        result = route(dsn, work / 'router', layout)
        attempts.append({k: v for k, v in result.items() if k != 'ses'})
        print('FreeRouting', pcb.name, attempt, result.get('error', result['summary']), file=sys.stderr, flush=True)
        if result['ok']:
            break
    _need(result['ok'], attempts)
    ses = Path(result['ses'])
    _need(_sha(ses) == result['sha256s']['ses'] and _sha(dsn) == result['sha256s']['dsn'], 'changed router files')
    shutil.copyfile(dsn, folder / 'board.dsn')
    shutil.copyfile(ses, folder / 'projected.ses')
    execute(_IMPORT.replace('__SESSION_TEXT__', json.dumps(ses.read_bytes().decode())) + _SAVE,
            size=ses.stat().st_size)
    execute(_FINISH + _REPOUR + _SAVE, holes=[_mount(x, y, layout['hole_keepout_radius']) for x, y in layout['holes']],
            rf=[_box(*bounds) for bounds in layout['keepouts']], fill=_box(20, 20, width-20, height-20))
    stitches, trims = [], []
    ground = audit_ground(pcb)
    for _ in range(3):
        if points := ground['stitch_candidates']:
            execute(_STITCH + _REPOUR + _SAVE, points=points)
            stitches.extend(dict(x=x, y=y) for x, y in points)
        elif cuts := ground['trim_candidates']:
            execute(_TRIM + _REPOUR + _SAVE, cuts=[[layer, _box(*bounds)] for layer, *bounds in cuts])
            trims.extend(cuts)
        else:
            break
        ground = audit_ground(pcb)
    return dict(layout=layout, silk=silk, attempts=attempts, stitches=stitches, trims=trims, ground=ground,
                dom=execute(READ_PCB), drc=execute(DRC))
