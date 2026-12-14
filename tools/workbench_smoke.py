"""Offline, disposable Chromium profile smoke test. No driver or network needed."""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

# Execute against the actual generated artifact; inject only test code, not page data.
QA = r"""
<script>
(async () => {
 const report = {checks:[],ok:false}, pick=q=>document.querySelector(q);
 function check(test,label){ if(!test) throw Error(label); report.checks.push(label) }
 try{
   await verifyFingerprint();
   check(!pick("main").hidden && $("seal").classList.contains("ok"),"payload sha256");
   check(all("[data-board]").length===4,"four tabs");
   if(__REQUIRE_NATIVE__){
     const evidence=__SOURCES__;
     check(native?.capture==="R6" && native.verified_manufacturing===false &&
           $("native-note").textContent.includes(native.version) &&
           $("native-note").textContent.includes(native.visual) &&
           $("edition").classList.contains("ok") && !data.routing_approved,"native evidence binding");
     check(native.schematic_findings===0&&native.pcb_findings===0&&
           $("metrics").textContent.includes("12 / 12"),"twelve native DRC results");
     check(Object.keys(native.input_files).length===17&&Object.keys(evidence).length===17&&
           Object.entries(evidence).every(([k,v])=>native.input_files[k]===v&&$("hashes").textContent.includes(v)),
           "17 exact source SHA-256 values");
     check(Object.entries(data.source_sha256).length===4&&Object.entries(data.source_sha256).every(([k,v])=>
           evidence[(k.endsWith("epcb2")?"pcb/":"panel/")+k]===v),"four SHA-bound inputs");
     check(data.trace_sha256==="__TRACE__"&&$("hashes").textContent.includes(data.trace_sha256),
           "theater trace SHA-256");
     const note=pick("#bom-note").textContent;
     check(bom.edition==="R6"&&bom.ok&&bom.conflict_count===0&&bom.part_mismatches===0&&
           bom.native_binding===native.exports_sha256&&bom.positions===138&&bom.catalog_only.basic===109&&
           bom.extended_count===11&&bom.extended_skus.length===11&&
           bom.embedded_snapshot["Basic Part"]===109&&bom.embedded_snapshot["Extended Part"]===29&&
           !bom.embedded_snapshot.unclassified&&bom.setup_rmb===220&&data.economics.setup_rmb===220&&
           note.includes("109/138")&&note.includes("基础 109")&&note.includes("扩展 29")&&
           note.includes("未填 0")&&note.includes("C15127")&&
           note.includes("11 种")&&note.includes("原规划上限 9 种")&&note.includes("¥220"),"R6 material reconciliation");
     const receipts=[native.evidence_sha256,native.pages_sha256,native.exports_sha256,native.manifest_sha256,
                     bom.identity_sha256,bom.library_sha256,bom.library_extract_sha256,bom.supplier_properties_sha256];
     check(receipts.every(h=>/^[a-f0-9]{64}$/.test(h)&&$("hashes").textContent.includes(h)),
           "native and material fingerprints");
     check(data.economics.extended_parts.every(k=>bom.extended_skus.includes(k))&&
           data.economics.extended_parts.length===bom.extended_count,"quote uses all extended SKUs");
   }else check(native===null&&!data.routing_approved,"unbound preview");
   check(data.sbh.length===3 && data.sbh.every(q=>q.issues.length===0),"three SBH reports");
   const expected=[[65,229,664,80,79,3],[29,122,305,30,39,1],[44,164,428,49,53,1]];
   for(let i=0;i<4;i++){
     pick('[data-board="'+i+'"]').click();
     if(i<3){
       const same=all(".part").length===boards[i].components.length&&all("line.route").length===boards[i].lines.length;
       check(same&&all(".pad-metal").length===boards[i].components.reduce((a,p)=>a+p.pads.length,0),"board "+(i+1));
       const sizes=[".part",".pad-metal","line.route","[data-layer=via] circle",".legend-ink",".native-target"].map(k=>all(k).length);
       check(sizes.every((n,j)=>n===expected[i][j]),"native counts "+i+" "+sizes.join("/"));
       if(native){
         const state=native.boards[boards[i].name], diff=$("differences").textContent;
         check(state?.pcb_strict&&state.sch_strict&&state.rats===0&&state.endpoints===[188,87,128][i]&&
               state.gpio===[17,10,13][i]&&state.positions===expected[i][0]&&
               diff.includes("飞线 0")&&diff.includes(state.endpoints+" 个端点")&&diff.includes(state.gpio+" 项 GPIO"),"native binding "+i);
       }
       check(all(".mount-hole").length===4 && all(".mount-hole").every(c=>+c.getAttribute("r")===1.6),"four circular cuts "+i);
       check(all(".pour-envelope").length===2 && ["top","bottom"].every(k=>pick('[data-layer='+k+'] .pour-envelope')?.dataset.net==="GND"),"two GND envelopes "+i);
       check(boards[i].active_spacing_mil>=6&&$("status").textContent.includes("6 mil"),"rule scope "+i);
       check(all(".rf-zone").map(p=>p.dataset.side).sort().join()==="1,2"&&
             all(".rf-zone").every(p=>p.getTotalLength()>0),"two RF layers "+i);
       check(all("#plot path").every(p=>Number.isFinite(p.getTotalLength())&&p.getTotalLength()>0),"paths render "+i);
       for(const name of ["top","bottom","via","parts","zones","marks"]){
         const control=pick("[data-layer-toggle="+name+"]");
         control.click();const hidden=pick("[data-layer="+name+"]").style.display==="none";control.click();
         check(hidden&&pick("[data-layer="+name+"]").style.display==="","toggle "+i+" "+name);
       }
       const box=plot.getBoundingClientRect(), original=plot.getAttribute("viewBox");
       plot.dispatchEvent(new WheelEvent("wheel",{clientX:box.x+100,clientY:box.y+100,deltaY:-50}));
       const zoomed=plot.getAttribute("viewBox")!==original;$("reset").click();
       check(zoomed&&plot.getAttribute("viewBox")===original,"zoom and reset "+i);
     }else{
       check(!data.panel.some(t=>t.legacy)&&data.panel.length===37&&
             all("#plot [data-shape]").length+all("#plot [data-label]").length===37,"panel object inventory");
       check(all('[data-shape^="M3_HOLE_"]').length===4&&all('[data-shape^="BZ1_SOUND_"]').length===7&&
             all('[data-shape^="LED"]').length===2,"panel openings");
       check(pick('[data-shape="PrintField"]').getAttribute("d").split("M").length===15 &&
             pick('[data-shape="ACK_GUIDE_RING"]').getAttribute("d").split("M").length===3,"print cut contours");
       const letters=all("#plot path[data-label]");
       check(letters.length===14&&letters.every(p=>p.querySelector("title")?.textContent===p.getAttribute("aria-label"))&&
             letters.every(p=>p.getBBox().width>10&&p.getBBox().height>6),"14 accessible measured font paths");
       check(data.panel.filter(q=>q.glyphs).reduce((a,b)=>a+b.glyphs.length,0)===431&&
             letters.every(p=>{let rect=p.getBBox();return Math.abs(rect.x+rect.width/2)<.001&&Math.abs(rect.y+rect.height/2)<.001}),
             "Noto glyph loops and local centering");
       const at=n=>pick('[data-label="'+n+'"]').getBoundingClientRect();
       check(at("HeroTitle").bottom<at("Subtitle").top&&at("AlertState").bottom<at("Acknowledge").top&&
             at("Acknowledge").bottom<at("Reassurance").top&&at("Reassurance").bottom<at("Loops").top,
             "editor projection vertical order");
     }
     check(!/(NaN|undefined|Infinity)/.test($("plot").innerHTML),"finite geometry "+(i+1));
   }
   const pins=["R26.1","Q1.3","R16.2","R6.1","R7.1"];
   check(data.points.length===5,"target inventory");
   data.points.forEach((p,i)=>{
      pick('[data-probe="'+p.name+'"]').click();
      const ink=pick('[data-target="'+p.marker_id+'"]'), pad=pick('[data-pad="'+p.pad_id+'"]');
      check(p.pad===pins[i]&&!p.dedicated_pad&&!p.access_verified&&
            ink?.classList.contains("picked")&&pad?.classList.contains("picked")&&
            ink.dataset.net===pad.dataset.net&&all(".ring").length===1&&boardIndex===p.board&&
            $("inspector").textContent.includes(p.pad.split(".")[0])&&net===p.net,"silk and copper "+p.name);
   });
   $("clear-net").click();check(!all(".picked,.ring").length,"clear targets");
   check(all("[data-scope]").length===5,"scope count");
   for(const scope of all("[data-scope]")){
     const r=scope.querySelector(".readout"),before=r.textContent,svg=scope.querySelector("svg"),
           rect=r.getBoundingClientRect();
     svg.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowLeft"}));
     check(scope.querySelector(".horizontal.show")&&r.textContent!==before && !/(NaN|undefined|Infinity)/.test(scope.innerHTML),"cursor "+scope.dataset.scope);
     if(r.classList.contains("dual")){
       const primary=scope.querySelector(".primary"),secondary=scope.querySelector(".secondary");
       const samples=data.waveforms[scope.dataset.scope], first=samples[+scope.dataset.sample];
       const a=primary.getAttribute("transform"),b=secondary.getAttribute("transform");
       scope.parentElement.querySelector('[data-cursor="B"]').click();
       svg.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowRight"}));
       check(primary.getAttribute("transform")===a&&secondary.getAttribute("transform")!==b&&
             r.innerText.includes("ΔV")&&r.innerText.includes("Δt"),"dual cursor "+scope.dataset.scope);
       const second=samples[+scope.dataset.sample], delta=r.querySelector(".delta").textContent;
       check(delta.includes("Δt "+f(second.t_ms-first.t_ms,4)+" ms")&&
             all("[data-channel]",scope).every(path=>{
               const k=path.dataset.channel;return delta.includes("ΔV "+f(second[k]-first[k],3)+" V");
             }),"sample deltas "+scope.dataset.scope);
       const next=r.getBoundingClientRect();
       check(next.top>=svg.getBoundingClientRect().bottom-1&&Math.abs(next.top-rect.top)<1&&
             Math.abs(next.height-rect.height)<1&&r.scrollWidth<=r.clientWidth+1,"fixed readout "+scope.dataset.scope);
     }
   }
   const mag=pick("[data-scope=gain_db]"),phase=pick("[data-scope=phase_deg]");
   const ticks=el=>all(".grid-x path",el).map(x=>x.getBoundingClientRect().left);
   const sample=data.waveforms.ct_bode[+phase.dataset.sample];
   check(mag.getBoundingClientRect().bottom<=phase.getBoundingClientRect().top&&ticks(mag).length===5&&
         ticks(mag).every((x,i)=>Math.abs(ticks(phase)[i]-x)<.1)&&mag.dataset.sample===phase.dataset.sample&&
         mag.textContent.includes(f(sample.gain_db,3)+" dB")&&phase.textContent.includes(f(sample.phase_deg,3)+" deg"),
         "paired Bode axes");
   const before=mag.dataset.sample;
   mag.querySelector("svg").dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowRight"}));
   check(phase.dataset.sample===mag.dataset.sample&&before!==mag.dataset.sample,"linked Bode cursor");
   check(data.waveforms.ct_bode.length===200&&data.waveforms.ct_bode.every((p,i,arr)=>
         Number.isFinite(p.phase_deg)&&p.phase_deg<0&&(i===0||p.phase_deg<arr[i-1].phase_deg)),"measured Bode response");
   $("replay").click();check(replayTimer!==null&&current===1,"start replay");
   $("replay").click();check(replayTimer===null,"stop replay");
   let decoded=0;
   for(let i=1;i<=5;i++){
     pick('[data-act="'+i+'"]').click();
     check(all(".node").length===3&&all("[data-step]").length>0&&current===i,"act "+i);
     if(i===2)check($("story").textContent.includes("12%")&&data.acts[1].ambient_known===false&&
          data.acts[1].ambient_policy_verified&&!data.acts[1].device_lux_verified,"unknown ambient guide");
     for(const tick of all("[data-step]")){
       tick.click();
       if(data.timeline[+tick.dataset.step].frame){
         check($("decode").textContent.includes("CRC-16-CCITT")&&all("#decode tbody tr").length===1,"packet "+tick.dataset.step);decoded++;
       }
     }
   }
   check(decoded===7,"seven wire frames");
   check(all("#decode tbody tr").length===5&&all("#decode .hex").length===0,"five blocked intents");
   check(decodeWire("C7030000010000000400740E0000000064E50000")[6]===0xe564,"known vector");
   let rejected=false;try{decodeWire("C7030000010000000400740E0000000064E40000")}catch{rejected=true}
   check(rejected,"tampered frame rejected");
   check(!/(NaN|undefined|Infinity)/.test(document.body.innerText),"no invalid numeric labels");
   check(data.fixtures.positive_pass===10&&data.fixtures.negative_pass===10&&
         Object.values(data.architecture).reduce((n,t)=>n+Object.keys(t.assignments).length,0)===40,"SBH and GPIO inventory");
   check(document.documentElement.scrollWidth<=innerWidth+1,"no viewport overflow");
   const header=pick("header");
   check(header.scrollWidth<=header.clientWidth+1&&$("edition").getBoundingClientRect().bottom<=
         $("seal").getBoundingClientRect().top,"independent status badges");
   report.ok=true;
 }catch(err){ report.error=String(err) }
 const marker=document.createElement("output"); marker.id="smoke"; marker.textContent=JSON.stringify(report);
 document.body.appendChild(marker);
})();
</script>
"""


BAD_PAYLOAD = r"""
<script>
(async()=>{
 const verified=await verifyFingerprint();
 const hidden=document.querySelector("main").hidden&&!document.getElementById("integrity").hidden;
 const marker=document.createElement("output");marker.id="smoke";
 marker.textContent=JSON.stringify({ok:!verified&&hidden,checks:["tampered payload rejected"]});
 document.body.appendChild(marker);
})();
</script>
"""


def check_page(page: Path, browser: Path, cache: Path, width: int, *, qa: str = QA, preview=False):
    original = page.read_bytes()
    if qa != QA:
        return _render(original, browser, cache, width, qa)
    source = Path(__file__).resolve().parents[1] / "designs/staging/care_mesh_pro_v2"
    sums = {} if preview else {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in source.rglob("*") if p.is_file()}
    trace = hashlib.sha256((page.parent / "theater-trace.json").read_bytes()).hexdigest()
    qa = qa.replace("__REQUIRE_NATIVE__", json.dumps(not preview)).replace("__TRACE__", trace)
    qa = qa.replace("__SOURCES__", json.dumps(sums).replace("<", r"\u003c"))
    result = _render(original, browser, cache, width, qa)
    if not result["ok"]:
        return result
    altered = original.replace(trace.encode(), hashlib.sha256(b"changed trace").hexdigest().encode(), 1)
    if altered == original:
        raise ValueError("trace SHA-256 absent from page")
    control = _render(altered, browser, cache, width, BAD_PAYLOAD)
    if not control["ok"] or page.read_bytes() != original:
        raise ValueError("modified payload accepted or source changed")
    result["checks"].extend(control["checks"])
    result["tampered_sha256"] = control["source_sha256"]
    return result


def _render(data: bytes, browser: Path, cache: Path, width: int, qa: str):
    browser, cache = browser.resolve(), cache.resolve()
    if os.name == "nt" and cache.drive.upper() == "C:":
        raise ValueError("browser cache must use non-system toolchain storage")
    content = data.decode("utf-8")
    if content.count("</body>") != 1 or any(t in content for t in ("https://", "http://", "fetch(")):
        raise ValueError("expected offline, single-file workbench")
    with tempfile.TemporaryDirectory(prefix="review-browser-", dir=cache, ignore_cleanup_errors=True) as scratch:
        folder = Path(scratch)
        probe = folder / "probe.html"
        probe.write_bytes(content.replace("</body>", qa + "</body>").encode("utf-8"))
        args = [str(browser), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                "--disable-background-networking", "--disable-sync", "--disable-extensions", "--disable-component-update",
                "--disable-default-apps", "--disable-breakpad", "--disable-crash-reporter", "--no-proxy-server",
                "--host-resolver-rules=MAP * ~NOTFOUND", "--virtual-time-budget=6500", "--dump-dom",
                f"--user-data-dir={folder / 'profile'}", f"--disk-cache-dir={folder / 'cache'}",
                f"--window-size={width},1024", probe.as_uri()]
        proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45,
                              cwd=folder, env=dict(os.environ, TEMP=str(folder), TMP=str(folder)),
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        match = re.search(r'<output id="smoke">([^<]*)</output>', proc.stdout.decode("utf-8", "replace"))
        if proc.returncode or not match:
            raise RuntimeError(f"headless renderer exit {proc.returncode}, missing smoke result")
        result = json.loads(html.unescape(match[1]))
        return {**result, "width":width, "source_sha256": hashlib.sha256(data).hexdigest()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("page", type=Path)
    p.add_argument("--browser", required=True, type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--cache", type=Path, default=Path(os.environ.get("WISH2CARE_TOOLCHAIN_ROOT", r"D:\Wish2Care_Toolchains")) / "tmp")
    a = p.parse_args()
    results = [check_page(a.page, a.browser, a.cache, width) for width in (1440, 520)]
    body = json.dumps(results, indent=2, ensure_ascii=False)
    print(body)
    if a.output:
        a.output.write_bytes((body + "\n").encode("utf-8"))
    raise SystemExit(0 if all(r["ok"] for r in results) else 1)
