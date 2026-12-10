"""Build the single-file offline CareMesh Pro engineering workbench."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .families.care_mesh_pro import build_care_mesh_pro
from .pareto import pareto_candidates
from .sim.mixed_signal_theater import run_theater
from .ir import validate_ir

_CSS = ":root{color-scheme:dark;font-family:Inter,Segoe UI,sans-serif}body{margin:0;background:#09121d;color:#e8f0f8}main{max-width:1480px;margin:auto;padding:24px}section{background:#111e2d;border:1px solid #29425a;border-radius:14px;padding:18px;margin:14px 0}h1{margin:0 0 8px}h2{color:#8bd5ff}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}.card{background:#17283b;border-radius:10px;padding:12px}.ok{color:#79e2a0}.board{width:100%;min-height:130px}.board:hover{outline:2px solid #6fc5ff}table{width:100%;border-collapse:collapse}td,th{padding:7px;border-bottom:1px solid #29425a;text-align:left}.meter{font-family:ui-monospace,Consolas,monospace;color:#b7f7c5}.wave{width:100%;height:150px;background:#0c1827;border:1px solid #29425a}code,pre{white-space:pre-wrap}label{display:block;margin:8px 0}"


def _points(family: Any) -> list[dict[str, Any]]:
    return [{"board": board.name, "name": point.name, "net": point.net, "x_mm": point.x_mm, "y_mm": point.y_mm,
             "expected_voltage": point.expected_voltage, "tolerance": point.tolerance}
            for board in family.boards for point in board.test_points]


def _board_svg(board: Any) -> str:
    width, height = 420, max(170, round(420 * board.height_mm / board.width_mm))
    nodes = []
    for component in board.components:
        x = 8 + component.x_mm / board.width_mm * (width - 16)
        y = 8 + component.y_mm / board.height_mm * (height - 16)
        nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4"><title>{component.ref} · {component.catalog_id}</title></circle>')
    keepouts = []
    for zone in board.keepouts:
        pts = " ".join(f"{8+x/board.width_mm*(width-16):.1f},{8+y/board.height_mm*(height-16):.1f}" for x, y in zone.polygon)
        keepouts.append(f'<polygon points="{pts}" fill="#e05d5d" fill-opacity=".18" stroke="#e05d5d"/>')
    return f'<svg class="board" data-board="{board.name}" viewBox="0 0 {width} {height}" role="img" aria-label="{board.name}"><rect x="1" y="1" width="{width-2}" height="{height-2}" rx="6" fill="#0d1726" stroke="#65b8ff"/>{"".join(keepouts)}<g fill="#ffd166">{"".join(nodes)}</g><text x="10" y="{height-10}" fill="#b9d7ee">{board.name} · {board.width_mm:.1f}×{board.height_mm:.1f} mm · {len(board.components)} 器件</text></svg>'


def _wave_svg(points: list[dict[str, Any]], label: str) -> str:
    if not points:
        return f'<svg class="wave" aria-label="{label}"><text x="12" y="24" fill="#e8f0f8">{label} 无数据</text></svg>'
    values = [float(item.get("voltage_v", item.get("power_w", 0.0))) for item in points]
    maximum = max(values) or 1.0
    path = " ".join(f"{10+i*380/max(1,len(values)-1):.1f},{135-v/maximum*105:.1f}" for i, v in enumerate(values))
    return f'<svg class="wave" viewBox="0 0 400 150" aria-label="{label}"><polyline points="{path}" fill="none" stroke="#79e2a0" stroke-width="2"/><text x="10" y="18" fill="#e8f0f8">{label}</text></svg>'


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default
    except (OSError, json.JSONDecodeError):
        return default


def build_workbench(output: str | Path, *, pcb: str | Path | None = None) -> dict[str, Any]:
    output = Path(output)
    family = build_care_mesh_pro()
    points = _points(family)
    try:
        pareto = pareto_candidates()
    except Exception as exc:
        pareto = [{"status": "unavailable", "reason": str(exc)}]
    theater_path = output.parent / "theater-trace.json"
    theater = _read_json(theater_path, {})
    if not theater:
        try:
            theater = run_theater(theater_path)
        except Exception as exc:
            theater = {"ok": False, "error": str(exc), "acts": [], "waveforms": {}}
    sbh = _read_json(output.parent / "live-epcb2-sbh-audit.json", {"ok": False, "status": "not-exported"})
    harness = _read_json(output.parent / "live-harness-verification.json", {"ok": False, "status": "not-exported"})
    boards_html = "".join(f'<div class="card"><h3>{board.name}</h3>{_board_svg(board)}</div>' for board in family.boards)
    point_rows = "".join(f'<tr><td>{p["board"]}</td><td>{p["name"]}</td><td>{p["net"]}</td><td class="meter">{p["expected_voltage"]} ± {p["tolerance"]}</td><td><label><input type="checkbox"> 已测</label></td></tr>' for p in points)
    pareto_rows = "".join(f'<tr><td>{item.get("name", "-")}</td><td>{item.get("cost_rmb", "-")}</td><td>{item.get("runtime_days", "-")}</td><td>{item.get("thermal_margin_c", "-")}</td></tr>' for item in pareto)
    waveforms = theater.get("waveforms", {})
    acts = theater.get("acts", [])
    certificates = {"theater": bool(theater.get("ok")), "sbh": bool(sbh.get("ok") or sbh.get("allSbhsZero")), "harness": bool(harness.get("ok")), "ir": not bool(validate_ir(family))}
    payload = {"family": family.to_dict(), "points": points, "theater": theater, "sbh": sbh, "harness": harness, "pareto": pareto, "certificates": certificates}
    act_options = "".join(f'<option value="{index}">第 {index+1} 幕 · {act.get("name", "")}</option>' for index, act in enumerate(acts))
    html = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CareMesh Pro Workbench v3</title><style>{_CSS}</style></head><body><main>
<h1>CareMesh Pro 工程评审与首调工作台 v3</h1><p><span class="ok">离线单文件</span> · 数据在构建时内联 · 嘉立创EDA、ngspice、GCC 与 Guard 证书保留原始状态。</p>
<section><h2>三板与面板</h2><div class="grid">{boards_html}<div class="card"><h3>CareCore-Overlay</h3><svg class="board" viewBox="0 0 420 300" aria-label="CareCore-Overlay"><rect x="1" y="1" width="418" height="298" fill="#0d1726" stroke="#ffcc66"/><g fill="none" stroke="#ffcc66"><circle cx="30" cy="30" r="9"/><circle cx="390" cy="30" r="9"/><circle cx="30" cy="270" r="9"/><circle cx="390" cy="270" r="9"/></g><text x="24" y="154" fill="#e8f0f8">ACK · SOS · STATUS · POWER · WATER</text></svg></div></div></section>
<section><h2>五点首调清单</h2><table><thead><tr><th>板</th><th>测试点</th><th>网络</th><th>窗口</th><th>状态</th></tr></thead><tbody>{point_rows}</tbody></table></section>
<section><h2>ngspice 物理波形</h2><div class="grid">{_wave_svg(waveforms.get("ups_v3v3", []), "UPS 3V3")}{_wave_svg(waveforms.get("ct_samples", []), "CT 功率采样")}{_wave_svg(waveforms.get("eolr_states", []), "EOLR 状态")}</div></section>
<section><h2>五幕三板回放</h2><select id="act">{act_options}</select><pre id="act-data"></pre></section>
<section><h2>证书与换料经济学</h2><div class="grid"><div class="card"><pre id="cert"></pre></div><div class="card"><table><thead><tr><th>方案</th><th>成本</th><th>续航天</th><th>热余量</th></tr></thead><tbody>{pareto_rows}</tbody></table></div></div></section>
<script>const __DATA__={json.dumps(payload, ensure_ascii=False, separators=(',', ':'))};const select=document.querySelector('#act');const show=()=>document.querySelector('#act-data').textContent=JSON.stringify(__DATA__.theater.acts[Number(select.value)]||{{}},null,2);select.addEventListener('change',show);show();document.querySelector('#cert').textContent=JSON.stringify(__DATA__.certificates,null,2);</script>
</main></body></html>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return {"schema": "wish2care.workbench/v3", "output": str(output), "test_points": len(points), "boards": len(family.boards), "offline": True, "cdn_dependencies": 0, "external_fetches": 0, "certificates": certificates}
