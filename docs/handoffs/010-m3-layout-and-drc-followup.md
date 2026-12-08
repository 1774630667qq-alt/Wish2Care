# 010 M3 布局与 DRC 跟进交接

- 文档编号：`010`
- 阶段名称：008 审批后的构建器稳定性、M3 布局优化与真实 DRC 跟进
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`changes_requested`
- 创建时间：`2026-12-08 Asia/Shanghai`
- 最后更新：`2026-12-08 08:40 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现，见 011）`
- 关联 Commit：`3487570`、`b0f73f7`、`5c3ff41`、`b48bc3f`、`d2aa0de`

## 1. 本轮目标

根据 008 第 7 节和 009 的待办，继续收敛 M3 真实 Staging 验证，降低 Bridge 超时，复核水浸增量布局，并保留真实 ERC/DRC 原始结果。正式 `CareNode-Mini` 工程、高危执行器和用户已有 EasyEDA 工程均未触碰。

## 2. 实施内容

### 构建器与 Bridge 稳定性

- `eda_adapter/builder.py`
  - 保留 `importChanges(uuid, true)` 和第一象限显式板框。
  - 为稳定传输身份生成确定性的 `Unique ID = ggeN` 与 `Channel ID = $1I(N+1)`。
  - 将组件放置拆成可选 `component_refs` 批次，避免一次请求承载整板大量操作。
  - 用批量运行时回读校验 `Unique ID`，并在保存后等待 `waitForPersistReady` 与文档一致性屏障。
  - 不再把运行时 `getState_OtherProperty()` 当作 `Channel ID` 持久化证据。
- `eda_adapter/run_e2e_suite.py`
  - 原理图放置和电源/信号标记分批执行。
  - Bridge 阶段错误带上阶段名称，便于保留可复现失败原因。
  - 临时 CLI 工程连接失败时清理所属会话。
- `tests/test_builder.py`
  - 覆盖稳定身份、批量回读和持久化屏障。

### M3 布局调整

- `wish2care/synthesizer.py`
  - 调整 SHT30 与上拉电阻的 PCB 间距。
  - 调整 Case 3 的 `C6`，避开状态灯原理图走廊。
  - 调整 Case 2 `J3/R3/C5` 水浸区域到板内右上侧空闲区，避开原锁定 RF、BUZZER_SW 和 VBUS 走廊。
- `eda_adapter/run_e2e_suite.py`
  - 保留增量自动布线后的 `WATER_SENSE` 焊盘接触补丁。该路径在新布局下保持已有锁定走线并通过真实 PCB DRC。
- `tests/test_synthesizer.py`
  - 保留 GPIO 冲突、危险愿望、驱动子电路、增量保锁和布局走廊断言。

## 3. 验证结果

### 自动化验证

- `python -m compileall -q wish2care eda_adapter tests`：通过。
- `python -m unittest discover -s tests -v`：`28/28 OK`。
- `python -m eda_adapter.run_e2e_suite --output artifacts/eda_boundary_probe/021-m3-final-offline`：离线综合通过，三个正常案例与高危阻断案例均有证据。

### 最新真实 Staging 验证

命令：

```powershell
python -m eda_adapter.run_e2e_suite --run-eda --window-id <单个隐藏 Staging 窗口> --output artifacts/eda_boundary_probe/020-m3-water-autoroute-real
```

原始报告：`artifacts/eda_boundary_probe/020-m3-water-autoroute-real/e2e-report.json`

- Case 1 `night_care`
  - 真实原理图 DRC：1 条 `ATTRMATCHCODE` 警告集合。
  - 真实 PCB DRC：`[]`。
  - 真实 PCB 器件数：28。
- Case 2 `add_water_sensor`
  - `lockedDelta=0`。
  - 真实原理图 DRC：1 条 `ATTRMATCHCODE` 警告集合，新增 `R3` 也在集合中。
  - 真实 PCB DRC：`[]`。本轮水浸布局和增量布线调整后，`J3/C5` 与既有走廊的 Clearance/Connection 问题已消除。
  - 真实 PCB 器件数：31。
- Case 3 `door_and_panic_care`
  - 真实原理图 DRC：1 条 `ATTRMATCHCODE` 警告集合。
  - 真实 PCB DRC：`[]`。
  - 真实 PCB 器件数：24。
- Case 4 `high_risk_request`
  - 确定性阻断，`exitCode=2`，`edaWrite=false`。
- 总报告 `status=blocked`，没有把任何真实失败写成通过。

### ATTRMATCHCODE 根因结论

已在独立 Staging 探针中验证，`Channel ID` 不是该警告的充分原因。电容器不会触发该警告，而 `Name = {Manufacturer Part}` 的 U、J、R、蜂鸣器和 MOSFET 会触发。即使写入正确 `Channel ID`，或把 `Name` 改成具体字符串，警告仍存在。当前证据指向 EasyEDA 4.1.126 的器件标准化/属性匹配行为，尚未找到公开 API 能在本边界内消除它。该风险保持披露状态。

## 4. 证据与清理

- 最终离线证据：`artifacts/eda_boundary_probe/021-m3-final-offline/`
- 最新真实证据：`artifacts/eda_boundary_probe/020-m3-water-autoroute-real/`
- 两个目录均包含 `e2e-report.json` 和 `sha256-manifest.json`。真实目录还包含原理图 PNG、PCB PNG、BOM、Gerber 和 Pick-and-Place。
- 历史 `009`–`017` 重跑目录已从仓库工作区清理，仅保留本轮最终离线/真实证据及已有审计目录。
- 本轮结束时 Bridge 没有连接的隐藏 CLI 窗口。用户原有的 005 与 STC8H8K64U 会话保持不变。

## 5. 残余风险

1. 三个正常案例的原理图仍有真实 `ATTRMATCHCODE` 警告，不能宣称原理图零警告。
2. M4 ESP-IDF 仍是同源可编译结构骨架，尚未完成真实硬件编译、器件驱动和功耗测量。
3. 正式 `CareNode-Mini` 工程仍未创建或修改，高危执行器仍由确定性 Guard 阻断。

## 6. Gemini 4 独立审核项

1. 独立复核 `020-m3-water-autoroute-real/e2e-report.json` 中三案例真实 DRC 原始对象和导出文件。
2. 复核 Case 2 新布局与真实 PCB DRC `[]` 证据，确认连接器 footprint、增量走线和 `lockedDelta=0`。
3. 复核 `ATTRMATCHCODE` 是否可接受为 EasyEDA 4.1.126 标准化警告，或给出有文档依据的 API 修复路径。
4. 复核本轮批次化放置对 `Unique ID`、BOM、PCB 导入和 `lockedDelta=0` 的影响。
5. 完成视觉、器件、制造和安全审核后，决定 009/010 的后续状态，并签发正式工程门禁后的阶段规划。

## 7. 阶段判定

- [x] 代码变更已完成并通过 `28/28` 单测。
- [x] 离线四案例验证已完成。
- [x] 真实 Staging 三案例已运行，原始 DRC 与警告均保留。
- [x] Case 2 新布局真实 PCB DRC 已为 `[]`，`lockedDelta=0`。
- [x] Case 4 高危愿望仍为 `edaWrite=false`。
- [x] 正式 `CareNode-Mini` 工程未触碰。
- [x] 用户现有 EasyEDA 窗口未关闭。
- [ ] Gemini 4 独立审核通过（见第 8 节与 `011-gemini-audit-and-plan-eco-archival.md`）。

## 8. 独立审核结论

- 审核人：`Gemini 4（Antigravity）`
- 审核裁决：`changes_requested`（已于 `docs/handoffs/011-gemini-audit-and-plan-eco-archival.md` 一并签发精确修复清单与 N1–N4 阶段规划）
- 核验摘要：
  1. **正面确认**：`AGENTS.md` 第 4 节提交纪律执行优秀（仅 4 个高内聚 Commit，临时重跑目录已清理）；`28/28` 单元测试、PS 5.1 `preflight.ps1`（`bridgeOriginGuard=403`）、`020-m3-water-autoroute-real` 三案例真实 `PCB_Drc=[]`、第一象限板框、`ESP32-WROOM-32` 天线靠边净空、`D2`/`D3` 续流二极管极性及全部 SHA-256 清单均独立复核属实。
  2. **`ATTRMATCHCODE` 裁决**：确认为嘉立创EDA `4.1.126` 离线系统库历史器件模板的 `type="warn"` 属性提示（0 错误），准许在**同时满足 0 error、0 其他原理图警告、`PCB_Drc=[]` 且通过 PCB 网表等价性校验（Netlist Parity Gate）**的前提下判定原理图 DRC 达标。
  3. **阻塞修复项（P0/P1）**：① `eda_adapter/builder.py:439` 增量模式按 `ref in new_refs` 过滤端点，导致 `case_2` 新增网络 `WATER_SENSE` 漏连既有器件引脚 `U1:12`（`PCB1.epcb2` 实测 `U1` 焊盘 `12` 的 `padNet=""`）；② `wish2care/firmware_gen.py` 上拉输入低有效硬件与 `!= 0` 高有效读取逻辑反转、`configure_pins()` 为空、`!inputs->presence` 夜灯触发条件写反；③ 原理图 `yAxisDirection="up"` 下 `R12/R13/C9` 落入 A4 标题栏、`case_3` 中 `D2` 与 `J5` 元件叠放，以及 `case_3` PCB 中 `R4/C6` 侵入 `J4`（`XH-2P`）插件禁布区。请直接接手 `011` 完成 N1–N4。
