"""Single-file offline CareMesh Pro review and bring-up workbench."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .families.care_mesh_pro import build_care_mesh_pro
from .pareto import pareto_candidates

_CSS = ":root{color-scheme:dark;font-family:Inter,Segoe UI,sans-serif}body{margin:0;background:#0b1220;color:#e5edf6}main{max-width:1400px;margin:auto;padding:24px}section{background:#111d2e;border:1px solid #263c55;border-radius:14px;padding:18px;margin:14px 0}h1{margin:0 0 6px}h2{margin:4px 0 12px;color:#8bd5ff}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}.card{background:#17263a;border-radius:10px;padding:12px}.ok{color:#7ee787}.board{width:100%;cursor:pointer}.board:hover{outline:2px solid #65b8ff}table{width:100%;border-collapse:collapse}td,th{padding:7px;border-bottom:1px solid #263c55;text-align:left}.meter{font-family:ui-monospace,Consolas,monospace;color:#b7f7c5}button{background:#1c6fa8;color:white;border:0;padding:8px 12px;border-radius:8px;cursor:pointer}"


def _points() -> list[dict[str, Any]]:
    return [{"board": board.name, "name": point.name, "net": point.net, "x_mm": point.x_mm, "y_mm": point.y_mm,
             "expected_voltage": point.expected_voltage, "tolerance": point.tolerance}
            for board in build_care_mesh_pro().boards for point in board.test_points]


def _board_svg(board: Any) -> str:
    width = 360
    height = round(width * board.height_mm / board.width_mm)
    nodes = []
    for component in board.components:
        x = 8 + component.x_mm / board.width_mm * (width - 16)
        y = 8 + component.y_mm / board.height_mm * (height - 16)
        nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2"><title>{component.ref} {component.catalog_id}</title></circle>')
    return f'<svg class="board" data-board="{board.name}" viewBox="0 0 {width} {height}" role="img" aria-label="{board.name}"><rect x="1" y="1" width="{width-2}" height="{height-2}" rx="6" fill="#0d1726" stroke="#65b8ff"/><g fill="#ffd166">{"".join(nodes)}</g><text x="10" y="{height-10}" fill="#b9d7ee">{board.name} · {board.width_mm:.1f}×{board.height_mm:.1f} mm</text></svg>'


def build_workbench(output: str | Path, *, pcb: str | Path | None = None) -> dict[str, Any]:
    output = Path(output)
    family = build_care_mesh_pro()
    points = _points()
    try:
        pareto = pareto_candidates()
    except Exception as exc:
        pareto = [{"status": "unavailable", "reason": str(exc)}]
    boards_html = "".join(f'<div class="card"><h3>{b.name}</h3>{_board_svg(b)}<p>{len(b.components)} 器件 · {len(b.nets)} 网络</p></div>' for b in family.boards)
    point_rows = "".join(f'<tr><td>{p["board"]}</td><td>{p["name"]}</td><td>{p["net"]}</td><td class="meter">{p["expected_voltage"]} ± {p["tolerance"]}</td></tr>' for p in points)
    pareto_rows = "".join(f'<tr><td>{item.get("name", "-")}</td><td>{item.get("cost_rmb", "-")}</td><td>{item.get("runtime_days", "-")}</td><td>{item.get("thermal_margin_c", "-")}</td></tr>' for item in pareto)
    html = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CareMesh Pro Workbench</title><style>{_CSS}</style></head><body><main>
<h1>CareMesh Pro 工程评审与首调工作台</h1><p><span class="ok">离线单文件</span> · FamilyDesignIR 三板一面板视图 · 电气动作仍由 Guard 和嘉立创EDA规则终判。</p>
<section><h2>S1 三板一面板总览</h2><div class="grid">{boards_html}<div class="card"><h3>CareCore-Overlay</h3><svg viewBox="0 0 360 255" aria-label="CareCore-Overlay"><rect x="1" y="1" width="358" height="253" fill="#0d1726" stroke="#ffcc66"/><g fill="none" stroke="#ffcc66"><circle cx="30" cy="30" r="8"/><circle cx="330" cy="30" r="8"/><circle cx="30" cy="225" r="8"/><circle cx="330" cy="225" r="8"/></g><text x="18" y="130" fill="#e5edf6">ACK · SOS · STATUS · POWER · WATER</text></svg><p>85.0×60.0 mm · 4×M3 对位孔</p></div></div></section>
<section><h2>万用表首调导航</h2><table><thead><tr><th>板</th><th>测试点</th><th>网络</th><th>合格窗口</th></tr></thead><tbody>{point_rows}</tbody></table></section>
<section><h2>多物理仿真与帕累托看板</h2><div class="grid"><div class="card"><b>UPS / SCT-013 / EOLR</b><p>证据由 <code>verify-circuits</code> 运行 ngspice 47 生成。</p><button onclick="alert('请运行 python -m wish2care.cli run-theater -o theater-trace.json')">运行命令</button></div><div class="card"><b>SMT 经济学</b><table><thead><tr><th>方案</th><th>成本</th><th>续航天</th><th>热余量</th></tr></thead><tbody>{pareto_rows}</tbody></table></div></div></section>
<section><h2>五幕回放与 SBH 证书</h2><p>工作台会读取同目录 <code>theater-trace.json</code> 和 <code>live-epcb2-sbh-audit.json</code>，不会把缺失或失败的实机证据标为通过。</p><pre id="status">等待加载本地证据…</pre></section>
<script>for(const name of ['theater-trace.json','live-epcb2-sbh-audit.json'])fetch(name).then(r=>r.json()).then(v=>document.querySelector('#status').textContent+=`\n${{name}}: ${{v.ok??v.status??'loaded'}}`).catch(()=>document.querySelector('#status').textContent+=`\n${{name}}: 未提供`);</script>
</main></body></html>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return {"schema": "wish2care.workbench/v2", "output": str(output), "test_points": len(points), "boards": len(family.boards), "offline": True, "cdn_dependencies": 0}
