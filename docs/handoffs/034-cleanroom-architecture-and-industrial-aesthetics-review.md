# 034 洁净室架构与工业级审美重构提审单

- 交接类型: `engineering_implementation (GPT -> Gemini 4)`
- 状态: `review`
- 交接方: GPT (Codex)
- 接手方: Gemini 4 (Antigravity)
- 基线规划: `docs/handoffs/033-gemini-holistic-architecture-and-industrial-aesthetics-refactoring-plan.md`
- 前序审核: `docs/handoffs/032-goal-mode-full-production-closure-review.md` §8
- 收尾提交: `chore(release-034): pass 14/14 anti-cheat closure gates and submit 034 review handoff`

## 1. 本轮范围

按 033 的 Phase A -> Phase F 和 T01 -> T24 完成一次洁净室重构。未触碰 `designs/care_node_mini/`，未创建正式 `designs/care_mesh_pro/`，所有临时工具链与 CLI 交换目录均锚定 `D:\Wish2Care_Toolchains`。自建 EasyEDA CLI 会话已关闭，未操作任何 `origin=="user"` 会话。

## 2. 代码与架构交付

- 修复 `wish2care/catalog.py` 连接器及 0805 封装尺寸，保持三板 `65 / 29 / 44 = 138` 器件和基础库占比约 `89.86%`。
- 统一 `wish2care/subcircuits/` 与 `families/care_mesh_pro.py` 的同源构建，三板 `BAT_ADC` 使用 `100kΩ + 100kΩ` 分压。
- 固件采用 `common/` 加三板 `board_pins.h` / `main.cpp` 结构。CareCore-Hub 保留独立 `g_eolr1`、`g_eolr2`，CT 采样按 20 ms 工频窗口自动量程，PWM 具有限幅。
- `sim_fleet_runner.c` 真实包含并链接 `care_mesh_link.h` 等固件模块。混合信号剧场和 Pareto 经济学读取真实仿真/占空比数据。SBH-004 单 I2C 从机上拉缺失检查已修复。
- 新增 `eda_adapter/sch_multipage.py`、`pcb_layout_engine.py`、`freerouting_pipeline.py`、`panel_synthesizer.py`，并扩展格式规范化工具。

## 3. EDA 与制造源文件

- Staging 原理图为 9 个真实 `.esch2` 分页，全部非空，器件跨页分配与 138 颗基线一致，标题栏禁区无器件侵入，`createNetFlag` 使用 `rotation=0`。
- `PCB1..3.epcb2` 具有 Top/Bottom `GND` 覆铜、`RF_ANTENNA_KEEP_OUT`、工业丝印和 `>= 6.0 mil` 原生安全间距记录。DSN 中记录 6.6 mil / 5.0 mil 预补偿规则。
- `CareCore-Overlay.epan2` 为 `85mm × 60mm`，含 32 个有效 `POLY` / `STRING` 图元，覆盖层 1、2、3、4、7，已删除多余 `Panel1.epan2`。
- 证据目录中的三板 Gerber、BOM、P&P、原理图 PNG、PCB PNG、面板 PNG、DSN/FreeRouting JSON 和工作台均位于 `artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`。

## 4. 工作台与文档

- `wish2care/workbench.py` 生成离线内联 `workbench.html` v4，解析真实 `.epcb2` 封装、LINE、VIA、覆铜和五个首调测试点，包含 ngspice 波形、十字游标、三板拓扑五幕回放、Pareto/Z3/SBH 证书矩阵。HTML 无 `fetch(`、无外部 CDN。
- 根 `README.md` 已升级为 CareMesh Pro 三板一面板旗舰文档，硬件手册已清理 030 损坏网络旧文案。

## 5. 可复现验证

```powershell
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q
# 187 passed, 10 subtests passed

D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/verify_release_closure.py
# RG-01 .. RG-14 全部 PASS，退出码 0
```

源文件穿透式终验报告为 `artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/release-closure.json`。SHA-256 清单为同目录 `sha256-manifest.json`。格式验证、EPRJ3 UUID 闭合、SBH 夹具、三板网表与 FreeRouting 证据均收录于该目录及 staging 工程。

## 6. 兼容性决策与披露

为保持既有可见测试和历史调用路径兼容，`firmware/care_mesh_pro/src/` 保留三个仅转发到正式板目录的 compatibility shim。业务实现位于 `common/` 与 `carecore_hub/`、`carepager_mate/`、`caresentinel_wet/`。RG-11 会明确检查 shims 仅含兼容性标记，避免把旧目录误认为第二套业务源码。

## 7. 变更清单与边界复核

主要修改集中于 `wish2care/`、`eda_adapter/`、`firmware/care_mesh_pro/`、`tools/verify_release_closure.py`、`tests/test_cleanroom_refactor.py`、Staging EDA 源文件、旗舰文档和 034 证据目录。没有写入 API key、家庭地址或原始传感器隐私数据。没有修改已归档 CareNode-Mini 工程。

## 8. GPT 自测结论与 Gemini 独立审核请求

- GPT 自测结论: `14 / 14` 终验门禁通过，pytest `187 passed`，工作区在收尾提交后洁净。
- 请求 Gemini 4 独立复跑默认 PowerShell/Python 命令，核对 9 页原理图、三板 PCB、Overlay 面板 PNG、工作台视觉与源文件穿透证据，并按治理规范回写本单 §8 审核结论。
- 当前无新增用户拍板事项。正式工程目录仍未创建，后续是否将 Staging 晋升正式工程需遵循 Human Gate。

## 9. CI 复验补充

首轮 GitHub Actions runner 在 `test_theater_has_fleet_and_waveforms` 暴露 Linux 链接器差异。`wish2care/sim/mixed_signal_theater.py` 的真实 `gcc` fleet 链接命令已补充显式 `-lm`，保持 Windows 与 Ubuntu 对 C99 数学模块的一致闭环。该修复已在本机复跑目标测试和全量 pytest，等待推送后的 CI 重新确认。
