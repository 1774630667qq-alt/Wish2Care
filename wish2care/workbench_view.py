"""Inline offline workbench views."""
HTML = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>守望灯塔 · CareMesh Pro Engineering Workbench v4</title>
<style>
:root{color-scheme:dark;--bg:#0a111a;--panel:#101d2a;--ink:#f0f6fb;--sub:#9db1c4;--edge:#273a4d;--a:#62d0ff;--ok:#57dabb;--warn:#ffbf68;--bad:#ff8393;--mono:Consolas,"SFMono-Regular",monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 system-ui,"Microsoft YaHei",sans-serif}main{max-width:1536px;margin:auto;padding:26px clamp(14px,3.4vw,55px) 48px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(22px,3vw,33px);letter-spacing:-.7px}h2{font-size:19px}h3{font-size:15px}small,.dim,figcaption{color:var(--sub)}small{font-size:12px}code,.mono,big,.metric strong,.stamp,td{font-family:var(--mono);font-variant-numeric:tabular-nums}
.stamp{color:var(--a);font-size:12px;letter-spacing:1.5px;text-transform:uppercase}.row,.between,.tabs{display:flex;gap:9px;align-items:center;flex-wrap:wrap}.between{justify-content:space-between}.badge{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--edge);border-radius:6px;padding:5px 10px;color:var(--sub);font-size:12px}.badge:before{content:"";height:6px;width:6px;border-radius:50%;background:currentColor}
.ok{color:var(--ok)!important}.warn{color:var(--warn)!important}.bad{color:var(--bad)!important}.blue{color:var(--a)!important}
.metrics{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:1px;overflow:hidden;background:var(--edge);margin:20px 0 22px;border:1px solid var(--edge);border-radius:12px}.metric{background:var(--panel);padding:15px 18px}.metric strong{font-size:clamp(19px,2vw,26px);display:block}.metric span{font-size:12px;color:var(--sub)}
article,figure{margin:0;background:var(--panel);border:1px solid var(--edge);border-radius:12px;min-width:0;overflow:hidden}section{margin:25px 0}.pad{padding:18px}.pair,.layout{display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}.layout{grid-template-columns:minmax(0,1.65fr) minmax(314px,1fr)}
.head{display:flex;gap:12px;align-items:baseline;margin:0 0 12px}.head code{font-size:12px;color:var(--a)}.head .dim{font-size:12px}
button,summary{font:inherit;color:var(--sub);cursor:pointer}button{background:#162131;border:1px solid #293d54;border-radius:7px;padding:8px 12px;transition:.16s}button:hover,button:focus-visible,button[aria-pressed=true],button.active{background:#11314a;border-color:var(--a);color:#ddf5ff}button:focus-visible,summary:focus-visible{outline:2px solid var(--a);outline-offset:2px}button:disabled{opacity:.4;cursor:default}.tabs button{font-size:12px;padding:7px 11px}.tabs{margin-bottom:12px}
.toolbar{display:flex;flex-wrap:wrap;gap:6px;padding:12px 14px;border-bottom:1px solid var(--edge)}.toolbar button{font-size:12px;padding:5px 9px;border-radius:14px}.toolbar button[aria-pressed=true]:before{content:"● ";color:var(--ok)}
.viewport{background:#090f16;background-image:radial-gradient(#223346 1px,transparent 1px);background-size:18px 18px;overflow:hidden;position:relative}#plot{display:block;width:100%;aspect-ratio:1.48;max-height:69vh;min-height:260px;cursor:grab;touch-action:none;user-select:none}#plot:active{cursor:grabbing}#plot text{font-family:var(--mono);pointer-events:none}.route{fill:none;stroke-linecap:round;opacity:.8}.l1{stroke:#c4764e}.l2{stroke:#4787cf}.target{stroke-dasharray:1 .6;stroke:#f5b550;fill:#f5b5500a;stroke-width:.17}.cross{stroke:#bef264;fill:#14281d;stroke-width:.16;cursor:pointer}.part{cursor:pointer}.part rect.env{stroke:#a5c0ca;fill:#173442;fill-opacity:.65;stroke-width:.09}.part.selected rect.env,.part:hover rect.env{stroke:var(--a);stroke-width:.24;fill:#123d57}.part text{font-size:1.04px;fill:#f8fafc;paint-order:stroke;stroke:#10232b;stroke-width:.24px}.pad-metal{fill:#c6b383;stroke:#213226;stroke-width:.06}.faded{opacity:.13!important}.picked{stroke:#d9fc7f!important;opacity:1!important;filter:drop-shadow(0 0 .15px #8dff97)}.pad-metal.picked{fill:#c9ff76}.ring{animation:target 1.45s infinite;transform-box:fill-box;transform-origin:center;pointer-events:none}.viewport footer{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;background:#101924;padding:12px 15px;font:12px var(--mono)}
.notice{padding:11px 13px;background:#33281a;border-left:3px solid #ecad46;color:#f8cf88;font-size:13px;border-radius:3px 7px 7px 3px}.notice a{color:inherit}.bodycopy{font-size:13px;color:#bccadd;margin-top:8px}.probes{display:grid;gap:6px;margin:12px 0}.probe{display:grid;grid-template-columns:1fr auto;align-items:center;text-align:left;column-gap:10px;padding:7px 11px}.probe strong{color:var(--ink);font:600 13px var(--mono)}.probe small{font-size:11px}.probe span{grid-column:2;grid-row:1/3;color:#b7d1e6;font:12px var(--mono);max-width:154px}.probe[aria-pressed=true] span{color:var(--ok)}hr{height:1px;border:0;background:var(--edge);margin:15px 0}.pinnets{display:flex;gap:5px;flex-wrap:wrap;max-height:108px;overflow:auto;margin-top:8px}.pinnets button{font:11px var(--mono);padding:3px 6px}
header{gap:18px!important;padding-bottom:16px;border-bottom:1px solid var(--edge)}
.identity{display:flex;align-items:center;gap:17px}.identity svg{width:53px;height:60px;flex:none}.identity h1{font-size:clamp(22px,2.5vw,30px);letter-spacing:.01em;line-height:1.3}.identity .dim{font:500 15px var(--mono);margin-left:8px;white-space:nowrap}.identity .stamp{font-size:11px;letter-spacing:.13em;margin-bottom:3px}
#seal{margin-top:8px;text-align:right;letter-spacing:.5px}.badge.ok{background:#0b2d2d;border-color:#25625d}.badge.warn{background:#33281b;border-color:#5e4529}#native-note.verified{color:#c1d8e8;background:#102734;border-left-color:var(--ok)}
.scope{background:#09131d}.scope svg{display:block;width:100%;touch-action:pan-y;cursor:crosshair}.scope text{font:12px var(--mono);fill:var(--sub)}
.scope .readout{font:12px/1.55 var(--mono);color:var(--a);min-height:46px;padding:12px 16px;border-top:1px solid var(--edge);background:#0d1a27}
.scope .cursor{stroke:var(--a);stroke-dasharray:4 3;stroke-width:1;opacity:0}.scope .cursor.show{opacity:.85}.scope .cursor.secondary{stroke:var(--warn)}.scope .cursor.horizontal{opacity:.5}.scope .secondary{stroke-dasharray:2 3}.scope .pin-b,.scope .pin-a{font-weight:700}
.scope .pin-a{fill:var(--a)}.scope .pin-b{fill:var(--warn)}
.scope .readout.dual{display:grid;grid-template-columns:1fr 1fr;gap:7px;min-height:144px;align-content:start}
.dual > div{min-width:0}.dual span{display:block;color:var(--sub)}.dual strong{font-size:13px}.dual .delta{grid-column:1/-1;display:grid;grid-template-columns:1fr 1fr;gap:4px 7px;border-bottom:1px solid var(--edge);padding-bottom:6px}
.scope-controls{display:flex;gap:3px}.scope-controls button{font:12px var(--mono);padding:4px 10px}.scope-controls [data-cursor="B"][aria-pressed=true]{border-color:var(--warn);color:var(--warn);background:#35291a}
figure figcaption{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:12px 16px;font-size:12px}figcaption b{color:var(--ink);font-size:14px}
.bode-stack .scope + .scope{border-top:1px solid var(--edge)}.scope .channel{stroke-linejoin:round}.channel-key{display:inline-flex;align-items:center;gap:7px}.channel-key:before{content:"";height:2px;width:12px;background:currentColor}.scope-legend{display:flex;gap:14px;flex-wrap:wrap}
.scope-summary{padding:12px 16px;color:var(--sub);font-size:13px}.scope-summary th,.scope-summary td{padding:8px 5px}.scope-summary p{margin-top:8px}
@media(max-width:770px){#seal{text-align:left}.identity svg{width:44px}.identity .dim{display:block;font-size:13px;margin:3px 0 0}.scope .readout.dual{min-height:140px;padding:10px 12px}}
.mesh{display:grid;grid-template-columns:1fr .62fr 1fr .62fr 1fr;align-items:center;padding:18px 0}.node{background:#0c1520;border:1px solid #2b3e54;padding:15px;border-radius:10px}.node.live{border-color:var(--ok);box-shadow:0 0 14px #10b98114}.node .lamp{display:inline-block;background:#455366;width:9px;height:9px;border-radius:100%;margin-right:8px}.live .lamp{background:var(--ok);box-shadow:0 0 8px var(--ok)}.link{font:11px var(--mono);text-align:center;color:var(--sub);overflow:hidden}.link i{height:1px;display:block;background:#405168;position:relative;margin-top:8px}.link.live i:after{content:"";position:absolute;height:3px;width:24px;background:var(--a);top:-1px;left:0;animation:send 1.55s linear infinite}.timeline{display:flex;flex-wrap:wrap;gap:8px;margin:11px 0}.timeline button{font:12px var(--mono);text-align:left}.timeline button span{display:block;color:var(--sub);font-size:11px}.hex{word-break:break-all;font:15px/1.9 var(--mono);letter-spacing:1px;color:var(--a)}.rack{overflow:auto;max-width:100%}table{border-collapse:collapse;width:100%;font-size:12px}td,th{padding:8px 9px;text-align:left;white-space:nowrap;border-bottom:1px solid var(--edge)}th{font-weight:500;color:var(--sub)}tr:last-child td{border:none}details{border-bottom:1px solid var(--edge);padding:9px 0}summary{font-size:13px}.bars{margin-top:12px}.bar{height:5px;border-radius:8px;overflow:hidden;background:var(--edge);margin:5px 0 11px}.bar div{height:100%;background:var(--a)}.smallcap{font:11px var(--mono);color:var(--sub);letter-spacing:.2px}.foot{border-top:1px solid var(--edge);padding-top:15px;word-break:break-word}code{overflow-wrap:anywhere}
@keyframes target{to{transform:scale(2.15);opacity:0}}@keyframes send{from{left:-30%}to{left:105%}}
@media(max-width:990px){.metrics{grid-template-columns:repeat(3,minmax(0,1fr))}.layout,.pair{grid-template-columns:1fr}.mesh{padding-top:10px}.node{padding:10px}.head{flex-wrap:wrap}.head .dim{width:100%}}
@media(max-width:560px){#board-tabs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}#board-tabs button{height:100%;padding:8px 4px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.metric,.pad{padding:12px}.mesh{grid-template-columns:1fr;gap:8px}.link{padding:2px 0}.tabs button{flex:1}.stamp{font-size:10px}.head{gap:6px}.hex{font-size:12px}#plot{min-height:230px}.probe span{max-width:112px;white-space:normal}.scope .readout{font-size:11px}.node{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:5px}}
@media(prefers-reduced-motion:reduce){*,*:after{animation:none!important;transition:none!important}}
</style></head><body>
<p class="notice" id="integrity" role="alert">正在核对离线数据的 SHA-256 摘要。</p>
<main hidden>
<header class="between"><div class="identity">
<svg viewBox="0 0 56 64" aria-hidden="true" fill="none" stroke="var(--a)" stroke-width="2" stroke-linejoin="round"><path d="M28 3 51 16v31L28 60 5 47V16Z" stroke="#325873"/><path d="M16 27 28 18l12 9M20 28h16m-14 0-3 18h18l-3-18M16 47h24"/><path stroke="var(--ok)" stroke-width="3" d="M28 14V8M20 18l-5-5m21 5 5-5M28 32v7"/></svg>
<div><div class="stamp">Wish2Care · Engineering Workbench v4</div><h1>守望灯塔<span class="dim">CareMesh Pro v2.0</span></h1></div></div>
<div><div class="row"><span class="badge" id="edition">原生回执未绑定</span><span class="badge warn">尚未打样刷机</span></div>
<div id="seal" class="smallcap">SHA-256 · 校验中</div></div></header>
<div id="metrics" class="metrics"></div>
<div class="notice" id="native-note">未绑定此版原生核验。几何预览和演练不能代替实板验证。</div>
<section><div class="head"><code>01</code><h2>几何与网络检视</h2><span class="dim">来自当前 .epcb2 / .epan2 · 单位 mm</span></div>
<nav id="board-tabs" class="tabs"></nav><div class="layout">
<article><div class="toolbar" id="tools"></div>
<div class="viewport"><svg id="plot" role="img" aria-label="板层与焊盘"></svg><footer><span id="board-stats"></span><span id="position">滚轮缩放 · 拖动平移</span></footer></div>
<div class="pad"><h3 id="status"></h3><p class="bodycopy" id="differences"></p></div></article>
<article class="pad"><div class="between"><h3>首调 SOP · 五点交叉探针</h3><button id="clear-net">清除高亮</button></div><p class="bodycopy">靶标取自同网实际焊盘，非已确认的独立测试点。数值是设计预期，不是电表实测。</p><div class="probes" id="probes"></div>
<hr><div id="inspector" aria-live="polite"></div></article></div></section>
<section><div class="head"><code>02</code><h2>瞬态与频率响应</h2><span class="dim">ngspice · 切换 A/B 后移动游标，也可使用 ← / → 微调</span></div><div id="scopes" class="pair"></div></section>
<section><div class="head"><code>03</code><h2>五幕联调回放</h2><span class="dim">C99 生产模块 × 模拟 HAL · 非上板抓包</span></div>
<article class="pad"><div class="between"><div id="acts" class="tabs"></div><button id="replay">▶ 顺序回放</button></div><div id="mesh" class="mesh"></div><div id="story"></div><div id="timeline" class="timeline"></div><div id="decode"></div>
<p class="bodycopy">设备帧为 20 字节小端序。CRC-16-CCITT 初值 FFFF，多项式 1021，覆盖首 16 字节。中枢无环境光传感器，已知照度仅用于仿真阈值测试。</p></article></section>
<section><div class="head"><code>04</code><h2>方案成本与交叉审计</h2></div><div class="pair"><article class="pad"><h3>SMT · 目录估算与换料费</h3><p class="bodycopy" id="bom-note"></p><div id="price"></div></article><article class="pad"><h3>Z3 引脚约束与 SBH 扫描</h3><div id="audit"></div></article></div></section>
<footer class="foot"><small>只读快照 · SHA-256 核查输入版本。原生检查和数字仿真均不代表实物验证或生产放行。</small><div id="hashes"></div></footer></main>
<script id="__DATA__" type="application/json">@@PAYLOAD@@</script>
<script>
"use strict";
const $=id=>document.getElementById(id), all=(q,r=document)=>[...r.querySelectorAll(q)];
const raw=$("__DATA__").textContent, data=JSON.parse(raw), boards=data.hardware, sig="@@HASH@@";
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const f=(n,k=2)=>Number(n).toFixed(k);
const button=(label,key,index,active=false)=>'<button data-'+key+'="'+esc(index)+'" aria-pressed="'+active+'">'+esc(label)+'</button>';
const table=(heads,rows)=>'<div class="rack"><table><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(t=>'<td>'+esc(t)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
async function verifyFingerprint(){
 const seal=$("seal"), notice=$("integrity"), main=document.querySelector("main");
 let match=false;
 if(globalThis.crypto?.subtle){
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(raw)));
  match=[...digest].map(x=>x.toString(16).padStart(2,"0")).join("")===sig;
 }
 main.hidden=!match;notice.hidden=match;
 if(!match)notice.textContent="离线数据摘要不匹配或浏览器不支持 SHA-256，已停止展示。";
 seal.textContent=match?"SHA-256 · "+sig.slice(0,16)+" · 已核对":"输入摘要未通过";
 seal.className="smallcap "+(match?"ok":"bad");
 return match;
}
const count=boards.reduce((v,b)=>v+b.components.length,0);
const native=data.native_review;
const snapshot=data.offline_snapshot;
if(snapshot){
 $("native-note").textContent="独立候选 · "+snapshot.project+" · 17 项文件逐一核对。原生验收未绑定，非生产包。";
 $("native-note").setAttribute("title","清单 SHA-256 · "+snapshot.manifest_sha256);
}
const currentEdition=native?.capture==="R6";
const strict=currentEdition&&native.pcb_findings===0&&native.schematic_findings===0&&
  Object.values(native.boards).length===3&&Object.values(native.boards).every(n=>n.pcb_strict&&n.sch_strict&&!n.rats);
if(currentEdition){
 const label=strict?"原理图 9/9 页与 PCB 3/3 板严格检查通过，零告警、零飞线。":"严格检查未全部通过。";
 $("native-note").textContent="嘉立创EDA "+native.version+" · "+label+"图面"+native.visual+"。本版仅用于工程审阅。";
 $("native-note").classList.toggle("verified",strict);
 $("native-note").title="源版本 "+native.manifest_sha256+" · PCB "+native.evidence_sha256+" · 图页 "+native.pages_sha256;
 $("edition").textContent=native.capture+(strict?" · 原生检查通过":" · 原生检查未通过");
 $("edition").className="badge "+(strict?"ok":"bad");
}else if(native){
 $("native-note").textContent="历史记录 "+native.capture+" · 图页告警 "+native.schematic_findings+" 项，未绑定本版验收。";
}
const activeClearance=boards.every(b=>b.active_spacing_mil!=null)?Math.min(...boards.map(b=>b.active_spacing_mil)):null;
const metrics=[["实体器件",count,""],["基础库占比",data.bom_evidence?.ok?f(100*data.bom_evidence.catalog_only.ratio,2)+"%":"待核",data.bom_evidence?.ok?"ok":"warn"],["零电源对照",f(data.control)+" V",data.control===0?"ok":"bad"],["启用间距下限",activeClearance!==null?f(activeClearance,3)+" mil":"待核",activeClearance>=6?"ok":"warn"],["SBH 对照样例",data.fixtures.positive_pass+data.fixtures.negative_pass+" / "+data.fixtures.total,""],["原生 DRC",strict?"12 / 12":native?"未通过":"未绑定",strict?"ok":"warn"]];
$("metrics").innerHTML=metrics.map(([label,val,color])=>'<div class="metric"><span>'+label+'</span><strong class="'+color+'">'+esc(val)+'</strong></div>').join("");
const layers={top:"顶层",bottom:"底层",via:"过孔",parts:"封装与丝印",zones:"功能区 / 禁布",marks:"首调靶标"};
const enabled=new Set(Object.keys(layers));
const plot=$("plot");let boardIndex=0,net="",chosen="",activePoint="",view=[],initial=[],drag=null;
const names=boards.map(b=>b.name+" · "+b.size.join("×")).concat(["CareCore-Overlay · 85×60"]);
const pathFor=a=>"M"+a.map(x=>typeof x==="number"?x:(["L","A","M","Z","C","Q"].includes(x)?x:"")).join(" ");
function vector(b){
 const [w,h]=b.size, H=Math.max(h,b.target[1]),W=Math.max(w,b.target[0]);
 initial=[-2,-2,W+4,H+4];const g=(key,body)=>`<g data-layer="${key}">${body}</g>`;
 const traces=side=>b.lines.filter(l=>l.layer===side).map(l=>`<line class="route l${side}" data-net="${esc(l.net)}" x1="${l.a[0]}" y1="${l.a[1]}" x2="${l.b[0]}" y2="${l.b[1]}" stroke-width="${l.width}"/>`).join("");
 const contours=q=>Array.isArray(q.path[0])?q.path:[q.path];
 const fills=side=>b.fills.filter(q=>q.layer===side).map(q=>`<path class="pour-envelope" d="${contours(q).map(pathFor).join(" ")}" fill="#34d39913" stroke="#39a692" stroke-width=".08" data-net="${esc(q.net||"")}"><title>${esc(q.kind+" "+(q.net||""))} · 边界，不代表实际填充</title></path>`).join("");
 const holes=b.fills.filter(q=>q.kind==="FILL"&&q.layer===12&&!q.net).flatMap(contours).filter(p=>p[0]==="CIRCLE").map(([,x,y,r])=>`<circle class="mount-hole" cx="${x}" cy="${y}" r="${r}" fill="#060c14" stroke="#97adbc" stroke-width=".10"><title>圆形挖槽 Ø${f(r*2,2)} mm</title></circle>`).join("");
 const via=b.vias.map(v=>`<circle cx="${v.center[0]}" cy="${v.center[1]}" r="${(v.diameter+v.hole)/4}" stroke="#dcb781" stroke-width="${(v.diameter-v.hole)/2}" fill="#061014" data-net="${esc(v.net)}"/>`).join("");
 const components=b.components.map((c,i)=>{
  const [x,y,width,height]=c.box;
  const metal=c.pads.map(p=>`<rect class="pad-metal" data-net="${esc(p.net)}" x="${p.x-p.w/2}" y="${p.y-p.h/2}" width="${p.w}" height="${p.h}" rx="${p.type==="OVAL"?Math.min(p.w,p.h)/2:0}" data-pad="${esc(p.native_id)}"><title>${esc(c.ref+"."+p.n+" · "+(p.net||"NC"))}</title></rect>`).join("");
  const label=b.legend.some(t=>t.ref===c.native_id)?"":`<text transform="scale(1 -1)" text-anchor="middle" y="-.3">${esc(c.ref)}</text>`;
  return `<g class="part" tabindex="0" data-piece="${i}" transform="translate(${c.x} ${c.y})"><g transform="rotate(${c.rotation})"><rect class="env" x="${x-.18}" y="${y-.18}" width="${width+.36}" height="${height+.36}" rx=".18"/>${metal}</g>${label}</g>`
 }).join("");
 const zones=`<rect class="target" width="${b.target[0]}" height="${b.target[1]}"/><polygon class="target" points="${b.target_rf.map(p=>p.join(",")).join(" ")}"/>`+b.target_holes.map(q=>`<circle class="target" cx="${q.x_mm}" cy="${q.y_mm}" r="${q.diameter_mm/2}"/>`).join("");
 const rf=b.declared_rf.map((path,i)=>`<path class="rf-zone" data-side="${b.rf_layers?.[i]}" fill="#ffa83e0e" stroke="var(--warn)" stroke-width=".12" d="${pathFor(path)}"><title>IPEX 禁布区 · L${b.rf_layers?.[i]}</title></path>`).join("");
 const ink=b.legend.map(t=>`<text class="legend-ink" data-native="${esc(t.id)}" text-anchor="middle" dominant-baseline="central" transform="translate(${t.xy.join(" ")}) rotate(${t.angle}) scale(1 -1)" font-size="${t.height}" font-family="SimHei, system-ui" fill="${t.ref?"#f8fafc":"#fde68a"}" pointer-events="none">${esc(t.text)}</text>`).join("");
 const rings=b.markers.map(q=>`<path class="native-target" data-target="${esc(q.id)}" data-net="${esc(q.net)}" d="${pathFor(q.path)}" fill="none" stroke="#ffe490" stroke-width="${q.width}" stroke-linecap="round"/>`).join("");
 const targets=data.points.filter(p=>p.board===boardIndex).map(p=>`<g class="cross" data-tp="${esc(p.name)}" transform="translate(${p.x} ${p.y})"><circle r="1.05"/><circle class="pulse" r="1.35" fill="none"/><path d="M-1.55 0H1.55M0 -1.55V1.55"/><title>${esc(p.name)}</title></g>`).join("");
 return `<g transform="translate(0 ${H}) scale(1 -1)"><path d="${pathFor(b.outlines[0])}" fill="#0e2a2a" stroke="#65c6bc" stroke-width=".19"/>${g("bottom",fills(2)+traces(2))}${g("top",fills(1)+traces(1))}${holes}${g("via",via)}${g("zones",zones+rf)}${g("parts",components+ink)}${g("marks",rings+targets)}</g>`;
}
function overlay(){
 initial=[-5,-5,344.646,246.22];
 const ordered=[1,3,2,4,7].flatMap(n=>data.panel.filter(v=>v.layer===n&&v.points).sort((a,b)=>a.z-b.z));
 const legacy=data.panel[0].legacy;
 const artwork=ordered.map(q=>`<path data-shape="${esc(q.name)}" d="${[q.points,...q.cuts].map(pathFor).join(" ")}" stroke="${esc(q.stroke)}" stroke-width="${q.width}" fill-rule="nonzero" fill="${q.layer===4?"#060c14":esc(q.fill)}"><title>${esc(q.name)}</title></path>`).join("");
 const labels=data.panel.filter(p=>p.text).map(q=>q.glyphs?`<path data-label="${esc(q.name)}" role="img" aria-label="${esc(q.text)}" transform="translate(${q.xy[0]} ${236.22-q.xy[1]})" fill-rule="nonzero" fill="${esc(q.fill)}" d="${q.glyphs.map(pathFor).join(" ")}"><title>${esc(q.text)}</title></path>`:`<text data-label="${esc(q.name)}" text-anchor="middle" dominant-baseline="central" x="${q.xy[0]}" y="${legacy?q.xy[1]:236.22-q.xy[1]}" font-size="${q.size}" font-family="Microsoft YaHei,system-ui" font-weight="${q.bold?700:400}" fill="${esc(q.fill)}">${esc(q.text)}</text>`).join("");
 return `<g transform="${legacy?"translate(0 0)":"translate(0 236.22) scale(1 -1)"}">${artwork}</g>`+labels;
}
function inspector(index){
 const c=boards[boardIndex]?.components[index];if(!c)return;
 $("inspector").innerHTML=`<h3>${esc(c.ref)} · ${esc(c.name)}</h3><p class="smallcap">${esc(c.lcsc||"无料号")} · ${esc(c.footprint||"焊盘外接框")} · ${f(c.x)}, ${f(c.y)} mm · ${c.rotation}°</p><div class="pinnets">${c.pads.map(p=>`<button data-connect="${esc(p.net)}" ${p.net?"":"disabled"}>${esc(p.n+" / "+(p.net||"NC"))}</button>`).join("")}</div>`;
}
function mark(){
 all("[data-layer]",plot).forEach(l=>l.style.display=enabled.has(l.dataset.layer)?"":"none");
 all("[data-net]",plot).forEach(el=>{el.classList.toggle("picked",!!net&&el.dataset.net===net);el.classList.toggle("faded",!!net&&el.dataset.net!==net)});
 all("[data-piece]",plot).forEach(el=>el.classList.toggle("selected",el.dataset.piece===chosen));
 all(".pulse",plot).forEach(c=>c.classList.toggle("ring",c.parentElement.dataset.tp===activePoint));
 all("[data-probe]").forEach(el=>el.setAttribute("aria-pressed",el.dataset.probe===activePoint));
}
function apply(){plot.setAttribute("viewBox",view.join(" "))}
function draw(i){
 boardIndex=i;net=chosen=activePoint="";const b=boards[i];
 $("board-tabs").innerHTML=names.map((name,j)=>button(name,"board",j,j===i)).join("");
 $("tools").innerHTML=(b?Object.entries(layers).map(([k,v])=>button(v,"layer-toggle",k,enabled.has(k))).join(""):"")+'<button id="reset">重置视图</button>';
 plot.innerHTML=b?vector(b):overlay();view=initial.slice();apply();mark();
 $("board-stats").textContent=b?`${b.components.length} 件 · ${b.lines.length} 段铜线 · ${b.vias.length} 个过孔`:"85 × 60 mm · 五个图层 · 源矢量";
 $("status").textContent=b?`实际 ${b.size.join(" × ")} mm · 启用规则 ${b.active_spacing_mil??"待核"} mil · 全部模板最低 ${b.min_spacing_mil??"待核"} mil · 目标 ${b.target.join(" × ")} mm / 6 mil`:"适老面板 · 源文件几何预览";
 $("differences").textContent=b?"虚线为设计目标。琥珀色实线标出板源文件中的双面射频禁布区。"+(b.markers.length?"深色圆为多层圆形挖槽。绿色显示覆铜边界。丝印靶标复用器件焊盘，探针可达性尚待实测。":"存量 FILL 尺寸异常，不计有效覆铜。首调点仅推荐同网焊盘，未核实原生靶标。"):(data.panel[0].legacy?"旧版面板几何示意。":"按 0.254 mm/单位、行主序矩阵与实际开窗轮廓绘制。")+"面板装配仍需实物核验。";
 if(b&&currentEdition){
  const n=native.boards[b.name];
  $("differences").textContent+="  "+native.capture+" · 原理图告警 "+n.sch_findings+" 项，PCB 告警 "+n.pcb_findings+" 项，飞线 "+n.rats+"。网表核对 "+n.positions+" 个料位 / "+n.endpoints+" 个端点 / "+n.gpio+" 项 GPIO。";
 }
 $("inspector").innerHTML="<p class='dim'>单击器件或焊盘，核对位号、封装、坐标和引脚网络。</p>";
 if(b)inspector(0)
}
function probe(id){
 const p=data.points.find(x=>x.name===id);if(!p)return;
 enabled.add("marks");enabled.add("parts");if(!enabled.has("top")&&!enabled.has("bottom"))enabled.add("top");draw(p.board);activePoint=id;net=p.net;
 chosen=String(boards[p.board].components.findIndex(c=>c.ref===p.pad.split(".")[0]));inspector(+chosen);mark();
}
$("probes").innerHTML=data.points.map((p,i)=>`<button class="probe" data-probe="${p.name}"><strong>0${i+1} / ${p.name}</strong><small>${esc(p.pad)} · ${esc(p.net)} · ${p.marker_id?"共用焊盘":"建议落点"}</small><span>${esc(p.target)}</span></button>`).join("");
document.addEventListener("click",e=>{
 const el=e.target.closest("button,[data-piece],[data-tp]");if(!el)return;const a=el.dataset;
 if(a.act||a.step!==undefined)stopReplay();
 if(a.board!==undefined)draw(+a.board);
 else if(a.probe||a.tp)probe(a.probe||a.tp);
 else if(a.layerToggle){const k=a.layerToggle;enabled.has(k)?enabled.delete(k):enabled.add(k);el.setAttribute("aria-pressed",enabled.has(k));mark()}
 else if(el.id==="reset"){view=initial.slice();apply()}
 else if(el.id==="clear-net"){net=activePoint=chosen="";mark()}
 else if(a.piece!==undefined){chosen=a.piece;inspector(+chosen);activePoint="";net=e.target.dataset.net||"";mark()}
 else if(a.connect){net=a.connect;activePoint="";mark()}
 else if(a.act)play(+a.act);
 else if(a.step!==undefined)showStep(+a.step)
});
plot.addEventListener("focusin",e=>{if(e.target.dataset.piece!==undefined)inspector(+e.target.dataset.piece)});
plot.addEventListener("pointerover",e=>{const p=e.target.closest("[data-piece]");if(p&&chosen==="")inspector(+p.dataset.piece)});
function world(e){return new DOMPoint(e.clientX,e.clientY).matrixTransform(plot.getScreenCTM().inverse())}
plot.addEventListener("wheel",e=>{e.preventDefault();const p=world(e),s=e.deltaY>0?1.15:1/1.15;if(view[2]*s<initial[2]/10||view[2]*s>initial[2]*1.5)return;view=[p.x+(view[0]-p.x)*s,p.y+(view[1]-p.y)*s,view[2]*s,view[3]*s];apply()},{passive:false});
plot.addEventListener("pointerdown",e=>{if(e.target.closest("[data-piece],[data-tp]"))return;drag={p:world(e),id:e.pointerId};plot.setPointerCapture(e.pointerId)});
plot.addEventListener("pointermove",e=>{const p=world(e);if(drag){view[0]+=drag.p.x-p.x;view[1]+=drag.p.y-p.y;apply()}const b=boards[boardIndex];$("position").textContent=b?f(p.x)+" / "+f(Math.max(b.size[1],b.target[1])-p.y)+" mm":f(p.x*.254)+" / "+f(p.y*.254)+" mm"});
["pointerup","lostpointercapture","pointercancel"].forEach(t=>plot.addEventListener(t,()=>drag=null));

function scope(key,title,unit,channels,domain,band,axis="t_ms",stack=null){
 const dual=axis==="t_ms",log=axis==="freq_hz",samples=data.waveforms[key],n=samples.length;
 const xVal=s=>log?Math.log10(s[axis]):s[axis];
 const left=xVal(samples[0]),right=xVal(samples[n-1]),X=s=>54+532*(xVal(s)-left)/(right-left),
       Y=v=>185-156*(v-domain[0])/(domain[1]-domain[0]);
 const lines=channels.map(([id,label,col])=>{
  const coords=samples.map((s,i)=>`${i?"L":"M"}${f(X(s))} ${f(Y(s[id]))}`).join(" ");
  const stepped=axis==="index"?samples.map((s,i)=>`${i?"H"+f(X(s))+"V":"M"+f(X(s))+" "}${f(Y(s[id]))}`).join(" "):coords;
  return `<path class="channel" data-channel="${id}" d="${stepped}" stroke="${col}" stroke-width="2.3" fill="none"/>`
 }).join("");
 const yGrid=Array.from({length:5},(_,i)=>{const val=domain[0]+i*(domain[1]-domain[0])/4,y=Y(val);return `<path d="M54 ${y}H586" stroke="#203649"/><text x="46" y="${y+4}" text-anchor="end">${f(val,1)}</text>`}).join("");
 const xGrid=Array.from({length:axis==="index"?4:5},(_,i)=>{
  const a=axis==="index"?i/3:i/4,x=54+532*a,val=left+(right-left)*a;
  return `<g class="grid-x"><path d="M${x} 29V185" stroke="#203649"/><text x="${x}" y="204" text-anchor="${i===0?"start":a===1?"end":"middle"}">${axis==="index"?samples[i].state:log?Math.round(10**val):f(val,1)}</text></g>`
 }).join("");
 const highlight=band?`<rect x="54" y="${Y(band[1])}" width="532" height="${Math.max(1,Y(band[0])-Y(band[1]))}" fill="${band[2]}" opacity=".22"/>`:"";
 const extra=axis==="index"?samples.map((v,i)=>`<rect x="${54+532*i/3-(i?88.6:0)}" width="${i===0||i===3?88.6:177.3}" y="${Y(v.upper_v)}" height="${Y(v.lower_v)-Y(v.upper_v)}" fill="${i===2?"var(--ok)":"var(--warn)"}" opacity=".1"/>`).join(""):"";
 const figure=stack||document.createElement("figure"), label=log?channels[0][0]:key;
 const legend=channels.map(c=>`<span class="channel-key" style="color:${c[2]}">${c[1]}</span>`).join("");
 const choose=dual?`<div class="scope-controls">${button("A","cursor","A",true)}${button("B","cursor","B")}</div>`:"";
 if(!stack)figure.innerHTML=`<figcaption><b>${title}</b><div class="scope-legend">${legend}</div>${choose}</figcaption>`;
 const area=document.createElement("div");
 area.className="scope";area.dataset.scope=label;
 const second=dual?'<path class="cursor secondary" d="M0 29V185"/><text class="pin-b" y="20" text-anchor="middle">B</text><text class="pin-a" y="20" text-anchor="middle">A</text>':"";
 area.innerHTML=`<svg tabindex="0" role="img" aria-label="${title}" viewBox="0 0 620 226"><text x="14" y="17">${log?title+" / ":""}${unit}</text>${xGrid}${yGrid}${highlight}${extra}${lines}<path class="cursor primary" d="M0 29V185"/>${second}<path class="cursor horizontal" d="M54 0H586"/><text x="584" y="221" text-anchor="end">${axis==="index"?"DC / 四个工作点":log?"Hz · log₁₀":"ms"} · ${n} pts</text></svg><div class="readout${dual?" dual":""}"></div>`;
 figure.append(area);if(!stack)$("scopes").append(figure);
 const graph=area.querySelector("svg"),read=area.querySelector(".readout");
 const near=samples.reduce((i,v,k)=>log&&Math.abs(v.freq_hz-data.acts[2].ct_cutoff_hz)<Math.abs(samples[i].freq_hz-data.acts[2].ct_cutoff_hz)?k:i,0);
 const indices=dual?[Math.round(n*.18),Math.round(n*.46)]:[log?near:Math.floor(n/2)];
 let selected=0;
 function pick(i,broadcast=true){
  const idx=Math.max(0,Math.min(n-1,i));
  indices[selected]=idx;
  const s=samples[idx],h=area.querySelector(".horizontal");
  area.dataset.sample=idx;
  h.setAttribute("transform","translate(0,"+Y(s[channels[0][0]])+")");h.classList.add("show");
  indices.forEach((k,j)=>{
   const line=area.querySelector(j?".secondary":".primary");
   line.setAttribute("transform","translate("+X(samples[k])+",0)");line.classList.add("show");
   if(dual){
    const tag=area.querySelector(j?".pin-b":".pin-a"), adjacent=Math.abs(X(samples[indices[1]])-X(samples[indices[0]]))<15;
    tag.setAttribute("x",X(samples[k])+(adjacent?(j?8:-8):0));
   }
  });
  if(dual){
   const [a,b]=indices.map(k=>samples[k]);
   const readings=channels.map(([id,txt,col])=>`<span style="color:${col}">${txt} ΔV ${f(b[id]-a[id],3)} V</span>`).join("");
   const pair=[a,b].map((p,j)=>`<div><strong class="${j?"warn":"blue"}">${j?"B":"A"} · ${f(p.t_ms,4)} ms</strong>${channels.map(([id,label])=>`<span>${label} ${f(p[id],4)} V</span>`).join("")}</div>`).join("");
   read.innerHTML=`<div class="delta"><strong>Δt ${f(b.t_ms-a.t_ms,4)} ms</strong>${readings}</div>${pair}`;
  }else{
   read.textContent=(log?f(s.freq_hz,2)+" Hz":s.state)+"  ·  "+channels.map(([id,label])=>label+" "+f(s[id],id==="voltage_v"?6:3)+" "+unit).join(" / ");
   if(log&&broadcast)stack.dispatchEvent(new CustomEvent("frequency",{detail:idx}));
  }
 }
 if(log)stack.addEventListener("frequency",e=>pick(e.detail,false));
 if(dual)all("[data-cursor]",figure).forEach((control,j)=>control.addEventListener("click",()=>{
  selected=j;all("[data-cursor]",figure).forEach((b,k)=>b.setAttribute("aria-pressed",k===j));pick(indices[j])
 }));
 function move(e){const x=new DOMPoint(e.clientX,e.clientY).matrixTransform(graph.getScreenCTM().inverse()).x;let d=Infinity,i=0;samples.forEach((v,k)=>{if(Math.abs(X(v)-x)<d){d=Math.abs(X(v)-x);i=k}});pick(i)}
 graph.addEventListener("pointermove",move);graph.addEventListener("pointerdown",move);
 graph.addEventListener("keydown",e=>{if(["ArrowRight","ArrowLeft"].includes(e.key)){e.preventDefault();pick(indices[selected]+(e.key==="ArrowRight"?1:-1))}});
 pick(indices[0]);
 return figure;
}
scope("ups_transient","UPS / 掉电保持","V",[["v_vsys","VSYS","var(--a)"],["v_3v3","3V3","var(--ok)"],["v_3v3_zero_power","零源","var(--bad)"]],[-.2,5],[3.15,3.35,"var(--ok)"]);
scope("ct_transient","CT / 50 Hz 双量程","V",[["v_ct_hi","1×","var(--a)"],["v_ct_lo","7.67×","var(--warn)"]],[0,2.6],[2.45,2.6,"var(--bad)"]);
const bode=document.createElement("figure");bode.className="bode-stack";
bode.innerHTML=`<figcaption><b>CT / 低通频响</b><span>仿真截止频率 ${f(data.acts[2].ct_cutoff_hz,1)} Hz · 联动游标</span></figcaption>`;
$("scopes").append(bode);
scope("ct_bode","幅频","dB",[["gain_db","增益","var(--a)"]],[-32,2],[-3.3,-2.7,"var(--ok)"],"freq_hz",bode);
scope("ct_bode","相频","deg",[["phase_deg","相位","var(--warn)"]],[-90,0],[-46,-44,"var(--ok)"],"freq_hz",bode);
const loops=scope("eolr_staircase","双环 / 判决窗口","V",[["voltage_v","ADC","var(--warn)"]],[0,3.3],[2.45,2.5,"var(--bad)"],"index");
loops.insertAdjacentHTML("beforeend",`<div class="scope-summary"><h3>四态工作点</h3>${table(["回路状态","下限 V","仿真 V","上限 V"],data.waveforms.eolr_staircase.map(row=>[row.state,f(row.lower_v,3),f(row.voltage_v,4),f(row.upper_v,3)]))}<p>阴影标记判决区间。表内上下限为标称阈值，固件还会依据上一状态应用迟滞，连续三帧一致后才更新状态。</p></div>`);
const scenes=["淋浴抑制","断电与消警","负载提醒","双环判决","安全拦截"];
let current=0, replayTimer=null;
function stopReplay(){
 clearTimeout(replayTimer);replayTimer=null;$("replay").textContent="▶ 顺序回放";
}
$("replay").addEventListener("click",()=>{
 if(replayTimer!==null){ stopReplay();return }
 let i=0;$("replay").textContent="■ 停止回放";
 function advance(){
   const s=data.timeline[i];if(!s){stopReplay();return}
   if(s.act!==current)play(s.act);showStep(i++);
   replayTimer=setTimeout(advance,1800);
 }
 advance();
});
function play(n){
 current=n;const a=data.acts[n-1];
 $("acts").innerHTML=scenes.map((title,i)=>button("0"+(i+1)+"  "+title,"act",i+1,i===n-1)).join("");
 const detail=[`湿度 ${f(a.humidity_pct)}% · 雷达供电 ${a.mmwave_power_gate?"ON":"OFF"} · 告警 ${a.alarm_count} 次`,
 `闭门静止超时 · 中枢照度未知，导引亮度 ${a.guide_duty_permille/10}% · 模拟稳压下限 ${f(a.v3v3_min_v,4)} V · ACK 前后占空比 ${a.duty_before} → ${a.duty_after} ‰`,
 `正常 ${a.idle_window_us/1000} ms · LO 削顶后切换 HI 共 ${a.overload_window_us/1000} ms · 注入离家、无人条件`,
 "两环分别正序与反序扫描四种状态。连续 3 帧确认，每条记录可独立解码。","策略层拒绝请求，未向设备下发指令。"];
 $("story").textContent=detail[n-1];
 $("timeline").innerHTML=data.timeline.map((s,k)=>s.act===n?`<button data-step="${k}"><span>${s.t_ms} ms · ${esc(s.board)}</span>${esc(s.event)}</button>`:"").join("");
 showStep(data.timeline.findIndex(s=>s.act===n));
}
function crc16(bytes){
 let crc=0xffff;
 for(const v of bytes.slice(0,16)){crc^=v<<8;for(let i=0;i<8;i++)crc=(crc&0x8000)?((crc<<1)^0x1021)&65535:(crc<<1)&65535}
 return crc;
}
function decodeWire(hex){
 if(!/^[A-Fa-f0-9]{40}$/.test(hex))throw Error("frame length");
 const bytes=Uint8Array.from(hex.match(/../g),x=>parseInt(x,16)),v=new DataView(bytes.buffer);
 if(bytes[0]!==0xc7||bytes[2]||bytes[3]||bytes[18]||bytes[19]||crc16(bytes)!==v.getUint16(16,true))throw Error("CRC / ABI 不匹配");
 return [bytes[1],v.getUint32(4,true),v.getUint16(8,true),v.getUint16(10,true),v.getInt16(12,true)/100,v.getUint16(14,true),v.getUint16(16,true)];
}
function showStep(i){
 const s=data.timeline[i],a=data.acts[current-1],n=current;
 if(!s||s.act!==current)return;
 all("[data-step]").forEach(x=>x.setAttribute("aria-pressed",Number(x.dataset.step)===i));
 const packet=s.frame,wireless=s.board==="Wet"&&!!packet,wired=!!packet&&!wireless;
 const node=(title,desc,lit)=>`<div class="node ${lit?"live":""}"><h3><i class="lamp"></i>${title}</h3><small>${esc(desc)}</small></div>`;
 const link=(text,active)=>`<div class="link ${active?"live":""}">${text}<i></i></div>`;
 $("mesh").innerHTML=node("Sentinel · 湿区",n===1?"雷达开启 · 抑制":wireless?"静止告警":"待机",wireless||n===1)+link("ESP-NOW",wireless)+node("Core · 中枢",n===3?f(a.power_w)+" W":n===4?s.event:n===5?"无下发":"联动监视",!!packet)+link("RS-485",wired)+node("Pager · 寻呼",n===2?(s.board==="Pager"?"ACK · 静音":a.tone_hz+" Hz"):"待机",wired);
 if(n===5){$("decode").innerHTML=table(["请求","实际决策","原因"],a.decisions.map(d=>[d.request,d.blocked?"已拦截":"漏拦截",d.reason]));return}
 if(!packet){$("decode").innerHTML='<p class="dim">没有发送帧，不生成虚构报文。</p>';return}
 try{
  const fields=decodeWire(packet.wire_hex),hex=packet.wire_hex.match(/../g);
  $("decode").innerHTML=`<div class="between"><code class="hex">${hex.join(" ")}</code><span class="badge ok">CRC-16-CCITT 复核一致</span></div>`+table(["BoardID","Seq","事件掩码","电池 mV","露点 °C","负载 W","CRC16"],[[fields[0],fields[1],"0x"+fields[2].toString(16).toUpperCase(),fields[3],fields[0]===2?fields[4]:"未上报",n===3?fields[5]:"未上报","0x"+fields[6].toString(16).padStart(4,"0").toUpperCase()]]);
 }catch(err){$("decode").textContent=err.message}
}
const prices=data.pareto;
const bom=data.bom_evidence;
if(bom?.native_binding && bom?.embedded_snapshot){
 const c=bom.catalog_only, s=bom.embedded_snapshot;
 $("bom-note").textContent="RG-03 · "+(bom.ok?"已核对":"未通过")+"。基础库 "+c.basic+"/"+bom.positions+"（"+f(100*c.ratio,2)+"%），门槛 "+f(bom.required_ratio*100,0)+"%。板内快照有基础 "+(s["Basic Part"]||0)+"、扩展 "+(s["Extended Part"]||0)+"、未填 "+(s.unclassified||0)+"。C15127 的两个位号采用同料号的完整库记录。扩展库 "+bom.extended_count+" 种"+(bom.plan_limit_met===false?"（原规划上限 "+bom.plan_extended_limit+" 种，按真实器件库核算）":"")+"，合并换料费 ¥"+f(data.economics.setup_rmb,0)+"。以下为目录估算，未查询实时报价。";
}else{$("bom-note").textContent="缺少本版物料证据，无法核实基础库占比。以下仅为目录估算。"}
$("price").innerHTML='<div class="bars">'+prices.map(c=>`<div class="between"><span>${esc(c.name.replace("caremesh-","").toUpperCase())}</span><span class="mono ${c.feasible?"ok":"bad"}">¥ ${f(c.cost_rmb)}</span></div><div class="bar"><div style="width:${100*c.cost_rmb/Math.max(...prices.map(t=>t.cost_rmb))}%;background:${c.feasible?"var(--a)":"var(--bad)"}"></div></div>`).join("")+'</div>'+table(["方案","续航 / 天","热余量 °C","扩展料","可行性"],prices.map(c=>[c.ldo.replace("ldo_",""),f(c.runtime_days,1),f(c.thermal_margin_c,1),c.unique_extended_parts.length,c.feasible?"模型可行":"压差不足"]))+'<p class="bodycopy">每个扩展料号计一次换料费 ¥20。续航按 2200 mAh、平均唤醒负载 0.18 mA 估算，非实测。经济性假设不替换原板器件。</p>';
const rules=["蜂鸣器驱动与 PWM","ADC2 与 Wi-Fi","ADC 判决窗口","I²C 地址与上拉","LDO 压差","输入脚外部偏置","驱动极性","感性负载续流","电源路径与极性","天线禁布区"];
$("audit").innerHTML=data.sbh.map(b=>`<p class="bodycopy ${b.issues.length?"warn":"ok"}">${esc(b.name)} · ${b.issues.length?esc(b.issues.map(x=>x.code+" "+x.message).join("; ")):"本次 SBH 未报错"}</p>`).join("")+Object.entries(data.architecture).map(([k,v])=>`<details><summary>${esc(k)} · Z3 ${esc(v.status)} · ${Object.keys(v.assignments).length} 项</summary>${table(["信号","GPIO","模块引脚"],Object.entries(v.assignments).map(([n,b])=>[n,b,v.gpio_to_symbol_pin[n]]))}</details>`).join("")+`<details><summary>SBH 规则 · 缺陷 ${data.fixtures.positive_pass}/10 · 对照 ${data.fixtures.negative_pass}/10</summary>${table(["规则","检查","板图扫描"],rules.map((label,i)=>{const id="SBH-"+String(i+1).padStart(3,"0");return [id,label,data.sbh.some(b=>b.issues.some(p=>p.code===id))?"发现不一致":"无报告"]}))}</details>`;
const stamps=currentEdition?{"原生记录":native.evidence_sha256,"图页":native.pages_sha256,"导出":native.exports_sha256,"输入清单":native.manifest_sha256,"物料核对":bom.identity_sha256,"本地器件库":bom.library_sha256,"库摘录":bom.library_extract_sha256,"商城属性":bom.supplier_properties_sha256,...native.input_files}:snapshot?{"清单":snapshot.manifest_sha256,...snapshot.inputs}:data.source_sha256;
$("hashes").innerHTML="<details><summary>版本摘要 · "+(Object.keys(stamps).length+1)+" 项</summary>"+Object.entries({...stamps,"五幕仿真":data.trace_sha256}).map(([name,sum])=>`<div class="smallcap">${esc(name)} · <code>${esc(sum)}</code></div>`).join("")+"</details>";
draw(0);play(1);verifyFingerprint();
</script></body></html>
'''
