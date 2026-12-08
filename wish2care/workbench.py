from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .families.care_mesh_pro import build_care_mesh_pro


_CSS = """
:root{color-scheme:dark;font-family:system-ui,Segoe UI,sans-serif}body{margin:0;background:#101923;color:#e8f0f5}main{max-width:1200px;margin:auto;padding:24px}section{background:#172633;border:1px solid #2b4557;border-radius:12px;padding:16px;margin:12px 0}table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #2b4557;text-align:left}.tp{cursor:pointer;color:#7ee787}.badge{display:inline-block;padding:4px 8px;border-radius:99px;background:#1f6f4a}
"""


def _points(pcb: Path | None) -> list[dict[str, Any]]:
    family = build_care_mesh_pro()
    points = []
    for board in family.boards:
        for point in board.test_points:
            points.append({"board": board.name, "name": point.name, "net": point.net, "x_mm": point.x_mm, "y_mm": point.y_mm, "expected_voltage": point.expected_voltage, "tolerance": point.tolerance})
    return points


def build_workbench(output: str | Path, *, pcb: str | Path | None = None) -> dict[str, Any]:
    output = Path(output)
    points = _points(Path(pcb) if pcb else None)
    data = {"points": points, "family": build_care_mesh_pro().to_dict()}
    html = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Wish2Care Engineering Workbench</title><style>{_CSS}</style></head><body><main><h1>CareMesh Pro 工程评审与首调工作台</h1><p><span class="badge">离线可复现</span> 测试点坐标来自 FamilyDesignIR；所有电气动作仍受 Guard 约束。</p><section><h2>五点万用表首调导航</h2><table><thead><tr><th>板</th><th>测试点</th><th>网络</th><th>坐标(mm)</th><th>合格区间</th></tr></thead><tbody id="tp"></tbody></table></section><section><h2>操作提示</h2><p>TP_EOLR 约 2.27V 表示外部呼救线开路或终端 10kΩ 脱落；约 0.60V 表示触发呼救。</p></section></main><script>const DATA={json.dumps(data, ensure_ascii=False)};document.querySelector('#tp').innerHTML=DATA.points.map(p=>`<tr><td>${{p.board}}</td><td class="tp">${{p.name}}</td><td>${{p.net}}</td><td>(${{p.x_mm.toFixed(2)}}, ${{p.y_mm.toFixed(2)}})</td><td>${{p.expected_voltage}} ${{p.tolerance}}</td></tr>`).join('');</script></body></html>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return {"schema": "wish2care.workbench/v1", "output": str(output), "test_points": len(points), "offline": True}
