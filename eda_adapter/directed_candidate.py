"""An offline direction trial, rooted in a pinned, already audited generation."""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import os
from tools.eda_boundary.native_records import stream

from .family_builder import (_guard, _index, _json, _need, _put, _read_source, _sha, LEGACY_LIVE)
from .schematic_signal_ports import render_directions, verify_variant
from tools.eda_boundary.orthogonal_audit import _facts
from tools.eda_boundary.port_geometry import assignments, check_delta, FACTS
from tools.eda_boundary.schematic_certificate import certificate
from tools.eda_boundary.schematic_roles import direction_report
from tools.eda_boundary.validate_eprj3_bundle import validate_bundle


def _index_pages(graph):
    pages={}
    for board in graph["boards"].values():
        for page,data in board["pages"].items():
            _need(page not in pages,"duplicate page name")
            pages[page]=data
    _need(len(pages)==9,"not a full family")
    return pages


def _verify(source, output, proof, graph, motions):
    signatures={}
    lookup={}
    ids=set()
    bases=set()
    for f in sorted(output.glob("sch/*/*.esch2")):
        rel=f.relative_to(output).as_posix()
        page=f.stem
        entry=proof[rel]
        note=entry["edits"]
        plan=motions.get(page,{})
        previous=source/rel
        for h,v in stream(previous):
            if h["type"]=="DOCHEAD":
                bases.add(v["uuid"])
            if "id" in h:
                bases.add(h["id"])
        _need(entry["before"]==_sha(previous) and entry["after"]==_sha(f),"unidentified page")
        _need(verify_variant(previous,f,note,plan)==len(plan),"incomplete page")
        for mode,uid in note["ids"].items():
            signatures[page,mode]=uid["symbol"]
            _need(not any(q in ids for q in uid.values()),"reused cell identifier")
            ids.update(uid.values())
        if plan:
            lookup[page]={k:{**v,**note["ids"][v["kind"]]}for k,v in plan.items()}
        left,right=_facts(previous),_facts(f)
        for key in ("edges","node","active","points","displayed","visible","boxes"):
            _need(left[key]==right[key],"drawing constraints changed: "+key)
    _need(not bases&ids,"existing object or document ID collision")
    after=certificate(output,verified_ports=lookup)
    summary=check_delta(graph,after,motions,signatures)
    _need(len(ids)==3*len(signatures)and len(lookup)==len(motions),"unplanned symbol/dependency")
    return after,summary,sorted(ids)


def run(source: Path,source_sha256: str,destination: Path):
    _need(not any(os.environ.get(k)for k in LEGACY_LIVE),"cannot operate on a live project")
    _need(_guard(destination).parent.is_dir() and not destination.exists(),"fresh destination required")
    _need(not destination.is_relative_to(source.parent) and not source.is_relative_to(destination),
          "overlapping candidates")
    before,proj=_read_source(source,source_sha256)
    reference=json.loads((source.parent/"manifest.json").read_bytes())
    _need(reference.get("schema")=="wish2care.family-builder/v2" and
          reference.get("orthogonal") is True and reference.get("native_session") is False and
          Path(reference["stagingRoot"])==source and reference.get("release") is False,"not an audited draft")
    graph=certificate(source)
    _need(graph["graph_sha256"]==reference["graph"]["sha256"],"graph or sheet order changed")
    pages=_index_pages(graph)
    firmware=Path(__file__).resolve().parents[1]/"firmware/care_mesh_pro"
    roles=direction_report(graph,firmware)
    moves=assignments(graph,roles)
    pending=sum(map(len,moves.values()))
    _need(pending and pending==reference["motifs"]["directional_symbols_unconfirmed"],
          "stale polarity request")
    _need(set(moves)<=set(pages),"unexpected page")
    stage=destination/"stage"
    prepared={}
    proof={}
    for name,h in sorted(before.items()):
        file=_guard(source/name)
        if file.suffix==".esch2":
            stem=file.stem
            data,note=render_directions(file,moves.get(stem,{}),pages[stem])
            proof[name]=dict(before=h,edits=note)
        else:
            data=file.read_bytes()
        _need(_sha(file)==h, "snapshot drift during planning")
        prepared[name]=data
    _need(_read_source(source,source_sha256)==(before,proj),"unsealed source")
    destination.mkdir(exist_ok=False)
    try:
        _put(destination/"attempt.json",_json(dict(source_manifest=source_sha256,release=False)))
        for name,data in prepared.items():
            _put(stage/name,data)
            if name in proof:
                proof[name]["after"]=_sha(stage/name)
        after,summary,ids=_verify(source,stage,proof,graph,moves)
        reassessed=direction_report(after,firmware)
        for board in roles:
            for field in ("controller","header_sha256","gpio","auxiliary"):
                _need(roles[board][field]==reassessed[board][field],"direction source drift")
        unresolved=sum(q["unresolved_directional_symbols"]for q in reassessed.values())
        _need(not unresolved and sum(summary.values())==pending,"unresolved source direction")
        status=validate_bundle(stage)
        _need(status["ok"]and not status["errors"] and not status["missing_uuids"]
              and not status["duplicate_uuids"]and status["referenced_uuid_count"]==
              status["present_uuid_count"]==16,"document binding failed")
        after_files=_index(stage)
        _need(before.keys()==after_files.keys() and all(before[k]==v for k,v in after_files.items()
              if not k.endswith(".esch2")),"non-schematic delta")
        scans={"bundles":status,"moves":moves,"pages":proof,"roles":reassessed}
        logs={}
        for title,body in scans.items():
            dest=destination/"checks"/(title+".json")
            _put(dest,_json(body))
            _need(dest.stat().st_size<=500_000,"oversize trace")
            logs[title]=_sha(dest)
        _need(_read_source(source,source_sha256)==(before,proj) and _index(stage)==after_files,
              "trial changed before seal")
        manifest=dict(schema="wish2care.port-binding/v1",source_manifest=source_sha256,
            original_manifest=reference["source_manifest"],before=before,after=after_files,checks=logs,
            original_graph=graph["graph_sha256"],graph=after["graph_sha256"],counts=after["totals"],
            changes=summary,directional_symbols_unconfirmed=unresolved,local_id_count=len(ids),
            upstream_blobs={k:q[0]for k,q in FACTS.items()},stagingRoot=str(stage),native_session=False,
            native_drc=None,format_validated=False,physical_verified=False,release=False)
        _put(destination/"manifest.json",_json(manifest))
        return manifest
    except Exception as exc:
        _put(destination/"ABORTED.json",_json(dict(failure=type(exc).__name__,release=False)))
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--source-sha256",required=True)
    p.add_argument("--destination",type=Path,required=True)
    opts=p.parse_args()
    result=run(**vars(opts))
    print("verified offline only",result["changes"],result["counts"],_sha(opts.destination/"manifest.json"))
