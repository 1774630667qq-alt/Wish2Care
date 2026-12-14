"""Additional browser checks for a fully routed projection. Not a release gate.

This does not replace tools/workbench_smoke.py's historical R2 regression.
The page must be bound separately to the four supplied, non-manufacturing
candidate snapshots. No change to the page data is made.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from tools.workbench_smoke import check_page


QA = r"""
<script>
(async () => {
 const report={checks:[],ok:false}, pick=q=>document.querySelector(q);
 const verify=(ok,label)=>{if(!ok)throw Error(label);report.checks.push(label)};
 try{
  verify(JSON.stringify(Object.entries(data.source_sha256).sort())===
         JSON.stringify(Object.entries(__EXPECTED_INPUTS__).sort()),"four SHA-bound inputs");
  const target=__EXPECTED_SNAPSHOT__;
  if(target){
    const observed=data.offline_snapshot,notice=$("native-note");
    verify(observed?.manifest_sha256===target.manifest_sha256 &&
      observed?.project===target.project && observed?.verified_manufacturing===false,
      "candidate identity, not production");
    verify(Object.keys(observed.inputs).length===17 &&
      JSON.stringify(Object.entries(observed.inputs).sort())===JSON.stringify(Object.entries(target.inputs).sort()),
      "all 17 candidate SHA-256 values");
    verify(notice.textContent.includes(target.project) && notice.textContent.includes("非生产包") &&
      notice.title.includes(target.manifest_sha256),"candidate provenance visible at viewport");
  }else{
    verify(!data.offline_snapshot,"a full snapshot requires --source-sha256");
  }
  verify(data.routing_approved===false && native===null &&
    $("native-note").textContent.includes("未绑定"),"no inherited native or production claims");
  verify(data.sbh.length===3 && data.sbh.every(q=>q.issues.length===0),"three SBH reports");
  const expected=[[65,229,664,80,79,3],[29,122,305,30,39,1],[44,164,428,49,53,1]];
  for(let i=0;i<3;i++){
   pick('[data-board="'+i+'"]').click();
   const sizes=[".part",".pad-metal","line.route","[data-layer=via] circle",".legend-ink",".native-target"].map(k=>all(k).length);
   verify(sizes.every((n,j)=>n===expected[i][j]),"native counts "+i+" "+sizes.join("/"));
   verify(all(".mount-hole").length===4 && all(".mount-hole").every(c=>+c.getAttribute("r")===1.6),"four circular cuts "+i);
   verify(all(".pour-envelope").length===2 && ["top","bottom"].every(k=>pick('[data-layer='+k+'] .pour-envelope')?.dataset.net==="GND"),"two GND envelopes "+i);
   verify(boards[i].active_spacing_mil===6 && boards[i].min_spacing_mil===5.9843 &&
          $("status").textContent.includes("5.9843") && $("status").textContent.includes("6 mil"),"rule scope "+i);
   verify(!/(NaN|undefined|Infinity)/.test($("plot").innerHTML) &&
     all("#plot path").every(p=>Number.isFinite(p.getTotalLength()) && p.getTotalLength()>0),"paths render "+i);
   for(const name of ["top","bottom","via","parts","zones","marks"]){
     const button=pick("[data-layer-toggle="+name+"]");
     button.click();const hidden=pick("[data-layer="+name+"]").style.display==="none";button.click();
     verify(hidden && pick("[data-layer="+name+"]").style.display==="","toggle "+i+" "+name);
   }
  }
  const pins=["R26.1","Q1.3","R16.2","R6.1","R7.1"];
  verify(data.points.length===5,"target inventory");
  data.points.forEach((p,i)=>{
   pick('[data-probe="'+p.name+'"]').click();
   const ink=pick('[data-target="'+p.marker_id+'"]'), pad=pick('[data-pad="'+p.pad_id+'"]');
   verify(p.pad===pins[i]&& !p.dedicated_pad && !p.access_verified &&
          ink?.classList.contains("picked")&&pad?.classList.contains("picked")&&
          ink.dataset.net===pad.dataset.net&&net===p.net&&all(".ring").length===1,"silk and copper "+p.name);
  });
  pick('[data-board="3"]').click();
  verify(!data.panel.some(t=>t.legacy) && data.panel.length===37 &&
    all("#plot [data-shape]").length+all("#plot [data-label]").length===37,"panel object inventory");
  verify(all('[data-shape^="M3_HOLE_"]').length===4&&all('[data-shape^="BZ1_SOUND_"]').length===7&&
    all('[data-shape^="LED"]').length===2,"panel openings");
  verify(pick('[data-shape="PrintField"]').getAttribute("d").split("M").length===15 &&
    pick('[data-shape="ACK_GUIDE_RING"]').getAttribute("d").split("M").length===3,"print cut contours");
  const titleNode=pick('[data-label="HeroTitle"]');
  const titlePosition=target?.imprinted ? titleNode.transform.baseVal.getItem(0).matrix.f : +titleNode.getAttribute("y");
  verify(Math.abs(titlePosition-33.858)<.001&&
     all("#plot path").every(p=>p.getTotalLength()>0),"actual panel transform");
  if(target?.imprinted){
    const letters=all("#plot path[data-label]");
    verify(letters.length===14 && letters.every(p=>p.querySelector("title")?.textContent===p.getAttribute("aria-label")) &&
        letters.every(p=>p.getBBox().width>10&&p.getBBox().height>6),"14 accessible measured font paths");
    verify(data.panel.filter(q=>q.glyphs).reduce((a,b)=>a+b.glyphs.length,0)===431&&
        letters.every(p=>{let rect=p.getBBox();return Math.abs(rect.x+rect.width/2)<0.001&&Math.abs(rect.y+rect.height/2)<0.001}),
        "Noto glyph loops and local centering");
    const at=n=>pick('[data-label="'+n+'"]').getBoundingClientRect();
    verify(at("HeroTitle").bottom<at("Subtitle").top && at("AlertState").bottom<at("Acknowledge").top &&
        at("Acknowledge").bottom<at("Reassurance").top && at("Reassurance").bottom<at("Loops").top,
        "editor projection vertical order");
  }
  verify(document.documentElement.scrollWidth <= innerWidth+1,"no overflow");
  await verifyFingerprint();verify($("seal").classList.contains("ok"),"payload signature");
  report.ok=true;
 }catch(err){report.error=String(err)}
 const marker=document.createElement("output");marker.id="smoke";marker.textContent=JSON.stringify(report);
 document.body.appendChild(marker);
})();
</script>
"""


def _snapshot(stage: Path, digest: str):
    """Re-hash all source files independently; never trust page-embedded hashes."""
    from tools.eda_boundary.snapshot_binding import review_snapshot
    result = review_snapshot(stage, digest)
    row = {k: result[k] for k in ("project", "inputs", "manifest_sha256")}
    row["imprinted"] = json.loads((stage.parent / "manifest.json").read_bytes()).get("schema") == "wish2care.bound-value-print/v1"
    return row


def run(page: Path, stage: Path, browser: Path, cache: Path, source_sha256: str | None = None):
    paths = [stage / "pcb" / f"PCB{i}.epcb2" for i in (1, 2, 3)] + [stage / "panel/CareCore-Overlay.epan2"]
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    qa = QA.replace("__EXPECTED_INPUTS__", json.dumps(hashes, sort_keys=True))
    binding = None if source_sha256 is None else _snapshot(stage,source_sha256)
    original=hashlib.sha256(page.read_bytes()).hexdigest()
    qa = qa.replace("__EXPECTED_SNAPSHOT__", json.dumps(binding,sort_keys=True).replace("<",r"\u003c"))
    results = [check_page(page, browser, cache, size, qa=qa) for size in (1440, 520)]
    if any(x["source_sha256"]!=original for x in results) or hashlib.sha256(page.read_bytes()).hexdigest()!=original:
        raise ValueError("workbench changed between viewports")
    if binding and binding != _snapshot(stage,source_sha256):
        raise ValueError("candidate changed between viewports")
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("page", "stage", "browser", "cache", "output"):
        p.add_argument("--" + arg, required=True, type=Path)
    p.add_argument("--source-sha256", help="explicit 17-file candidate manifest")
    a = p.parse_args()
    results = run(a.page, a.stage, a.browser, a.cache, a.source_sha256)
    with a.output.open("x", encoding="utf-8") as dst:
        json.dump(results, dst, ensure_ascii=False, indent=2)
    for result in results:
        print(result["width"], len(result["checks"]), result["ok"], result.get("error"))
    raise SystemExit(0 if all(result["ok"] for result in results) else 1)
