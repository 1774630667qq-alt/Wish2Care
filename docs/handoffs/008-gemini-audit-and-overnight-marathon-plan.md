# 008 对 007 的独立审核根因诊断与下一阶段（M1–M5）工程规划

- 文档编号：`008`
- 阶段名称：007 精确根因修复与全链路五连里程碑（M1–M5）统一阶段规划
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`changes_requested`（已同步合并签发后续阶段规划：完成 `M1` 修复硬闸门自检后，直接顺序推进 `M2 -> M3 -> M4 -> M5` 并统一提交 `009` 提审）
- 创建时间：`2026-12-07 00:50 Asia/Shanghai`
- 最后更新：`2026-12-07 01:00 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现）`
- 关联 Commit / PR：审核对象 `9fdb550`..`8072d94`；本规划单见本次提交

## 1. 本阶段目标

1. 完成对 `007` 的独立实机审核：肯定已达标成果（PS 5.1 `bridgeOriginGuard=pass`、`18/18` 单测、`catalog.py` v0.2 及诚实报告 DRC `blocked` 的工程纪律），同时针对 `007` 卡住的真实原理图/PCB DRC 问题给出 **4 个精确到 API 参数与行号的根因诊断与修复配方**；
2. 按「Gemini 4 负责审核与阶段规划、GPT 负责工程实现」的常规职责，将 `007` 修复收口与后续核心功能研发合并规划为衔接有序的 **`M1 -> M2 -> M3 -> M4 -> M5` 五个里程碑**一并发布。请 **GPT（Codex）** 先严格跑通 **M1** 构建器零违例闭环（前置硬闸门），随后连续实施 **M2 → M3 → M4 → M5**，每个里程碑独立自测并提交清晰的原子 Git Commit，全部完成后汇总提交 `docs/handoffs/009-overnight-end-to-end-delivery.md`（状态 `review`）。
3. **安全红线**：本阶段全程**严禁创建或修改名为 `CareNode-Mini` 的正式工程**（整板预演统一使用 `Wish2Care CareNode-Mini Staging` 前缀），严禁伪造 DRC 结果，严禁写入任何密钥或放行高危执行器。

---

## 2. 已完成工作（007 独立审核实证）

- 复跑 `python -m compileall -q wish2care tests eda_adapter` 与 `python -m unittest discover -s tests -v`：**18/18 全部通过**；
- 在本机默认 Windows PowerShell `5.1.26100.10068` 复跑 `preflight.ps1 -RequireWindow`：**12/12 全部 `pass`**（含新增 `bridgeOriginGuard=pass`，旧驻留 Bridge 自动重启校验闭环已彻底解决）；
- 核对 `007-builder-and-eco/sha256-manifest.json`：**15 个文件哈希 0 误差**；
- 多模态视觉审查 `step_a`/`step_b` 的 `schematic.png`、`pcb.png`、`pick-and-place.csv`（仅 1 行表头、0 个器件）及 `eco-diff-report.json`，结合 `E:\lceda-pro\lceda-pro.exe doc api PCB_Document importChanges` 实时查询，**100% 查明全部 4 个根因**；
- 提前在 `4.1.126` 离线系统库中实查验证了夜间整板综合所需的嘉立创 SMT 基础库驱动管与续流二极管（`C8545` `2N7002` NMOS、`C81598` `1N4148W` 二极管）。

---

## 3. 产物位置

- 文档：`AGENTS.md`、`docs/handoff-template.md`、`docs/handoffs/007-declarative-builder-and-incremental-eco.md`（回写 `changes_requested`）、本交接单 `docs/handoffs/008-gemini-audit-and-overnight-marathon-plan.md`
- 审核证据：`artifacts/eda_boundary_probe/008-gemini-audit-and-overnight-plan/audit-evidence.json`、`sha256-manifest.json`

---

## 4. 已执行验证

| 命令/检查（本机默认环境） | 结果 | 证据或问题定位 |
|---|---|---|
| `python -m unittest discover -s tests -v`（Python 3.12） | `18/18` 通过 | `audit-evidence.json` |
| `powershell.exe`（5.1）运行 `preflight.ps1 -RequireWindow` | `12/12` 通过（`bridgeOriginGuard=pass`） | `audit-evidence.json` |
| 检查 `007/step_a/pick-and-place.csv` 与 `pcb.png` | **阻塞缺陷**：CSV 仅 1 行表头（256B），PCB 实际导入元件数为 `0` | 根因见第 6 节 **B1/B2** |
| 检查 `007/step_a/schematic.png` 与 `eco-diff-report.json` | **阻塞缺陷**：左下角堆叠、`CC2` 与 `GND` 短接、`ONENETNAME` | 根因见第 6 节 **B3** |
| `lceda-pro.exe doc api PCB_Document importChanges` | 查明第 2 参数 `force?: boolean`（默认 `false`） | `audit-evidence.json` |
| 只读验证离线库基础库驱动器件 `C8545` / `C81598` | 命中 `2N7002`（SOT-23-3 Basic）与 `1N4148W`（SOD-123F Basic） | `audit-evidence.json` |

---

## 5. 待审核事项 / 阶段边界说明

- **规划说明**：本交接单在完成 `007` 审查的同时，一并提前发布了 `M1 -> M2 -> M3 -> M4 -> M5` 全链路阶段规划，GPT 可在单轮开发周期内按里程碑自检顺序一气呵成；
- **下一轮待审事项**：GPT 提交 `009` 后，由用户与 Gemini 4 共同审阅 M1 修复版双步 PNG/DRC、M3 预演整板 4 案例证据包、M4 同源生成的 ESP-IDF 固件代码与 M5 OSHWHub 立项申报书。

---

## 6. `007` 四大阻塞根因与精确修复配方（M1 必须逐条落实）

### 根因 B1（最关键）：`PCB_Document.importChanges` 漏传 `force=true`，导致 PCB 实际元件数为 0！
- **定位**：`eda_adapter/builder.py` 第 391 行：`const imported=await eda.pcb_Document.importChanges(board.schematic.uuid);`
- **真相**：经 `lceda-pro.exe doc api PCB_Document importChanges` 实查，`4.1.126` 真实签名为 **`importChanges(uuid?: string, force?: boolean): Promise<boolean>`**。默认 `force=false` 只会在客户端弹出交互式“导入更新”确认窗而**不会真正把元件导入 PCB**！导致后续 `pcb_PrimitiveComponent.getAll()` 返回空数组 `[]`，`if (existing)` 静默跳过了全部 10 颗元件，`pick-and-place.csv` 只有表头，`api_locked_delta == 0` 也是在两个空字典上假性相等！
- **精确修复**：
  1. 改为 **`const imported = await eda.pcb_Document.importChanges(board.schematic.uuid, true);`**（传入 `force = true` 跳过确认弹窗并等待全量导入完成）；
  2. 导入后等待一致性屏障，并**硬性断言 `(await eda.pcb_PrimitiveComponent.getAll()).length >= spec.pcbComponents.length`**，若找不到任一 `desired.ref` 直接 `throw new Error(...)`，严禁 `if (existing)` 静默忽略！

### 根因 B2：板框 `createPolygon(['R', ...])` 落入负 Y 象限，与正 Y 走线上下分离！
- **定位**：`eda_adapter/builder.py` 第 395 行：`createPolygon(['R', 0, 0, spec.boardWidthMil, spec.boardHeightMil, 0, 0])`
- **真相**：从 `step_a/pcb.png` 标尺清晰可见，`'R'` 从 `(0, 0)` 向**负 Y 方向**（`0` 到 `-1574.8 mil`）绘制矩形，而器件和走线坐标在正 Y（`+400` 到 `+1350 mil`），导致板框和电路完全脱节！
- **精确修复**：改用显式第一象限闭合折线多边形 **`['L', 0, 0, W, 0, W, H, 0, H, 0, 0]`**（与 `005` 验证通过的板框一致），使板框 `[0..2362.2, 0..1574.8] mil` 与所有正坐标器件/焊盘完全重合！

### 根因 B3：原理图器件堆叠、静态盲猜引脚坐标短接 `CC2/GND`、二维线段数组引发 `ONENETNAME`！
- **定位**：`eda_adapter/builder.py` 第 221–241 行、第 387 行
- **真相**：
  1. A4 图页尺寸为 `1170 × 825`（单位 `0.01 inch`），原坐标集中在 `x=80..370, y=60..140` 挤在左下角重叠，且 `x=97` 未对齐 `5/10` 网格触发 `NETOBJECTONGRID`；
  2. Python 侧盲猜引脚位置导致 `J1.B5 (CC2)` 实际未连上（`CHECKFLOATPIN`），本该接 `CC2` 的线却误碰 `GND` 造成 `"CC2、GND"` 短接告警；
  3. 第 387 行把折线拆成二维数组 `[[x0,y0,x1,y1], [x1,y1,x2,y2], ...]` 传给 `sch_PrimitiveWire.create(line, wire.net)`，导致每小段都被挂上一次网络标签，触发 `ONENETNAME`（`"VBUS、VBUS、VBUS..."`）！
- **精确修复**：
  1. **引脚驱动连线（Pin-Driven Wiring）**：在 A4 图页宽敞分区放置器件（`x = 220..960, y = 220..620`，步进对齐 `10`），先 `save()`，再通过 `getAllPinsByPrimitiveId`（或 `SCH_SourcePin.getGeometry`）读取每个器件各引脚**真实的 `(pinX, pinY)`**！
  2. **模块化网络旗标优先**：电源与地引脚直接从真实 `(pinX, pinY)` 引出 `10–20` 单位正交短 stub 并放置 `createNetFlag('Ground', 'GND', x, y)` / `createNetFlag('Power', '3V3', x, y)` / `createNetFlag('Power', 'VBUS', x, y)`（避免跨全图绕大圈长线！）；点对点信号线使用**一维数组 `[x1, y1, x2, y2, ...]`** 调用 `sch_PrimitiveWire.create(flatLine, net)`；
  3. 对 `J1` 未用引脚（`A6/A7/A8/B6/B7/B8` 等）处理非连接或壳体 `0` 脚接地，确保 `SCH_Drc.check(true, false, true)` 返回真实空数组 `[]`（0 错误 0 警告）！

### 根因 B4：PCB 走线使用静态假设坐标而非焊盘真实中心坐标，导致 `isFree: true` 悬空报错！
- **定位**：`eda_adapter/builder.py` 第 254–260 行、第 398 行
- **精确修复**：在 `importChanges(..., true)` 并将所有器件移动到目标贴边/分区位置后，调用 **`await eda.pcb_PrimitivePad.getAll()`**（读取每个焊盘的 `getState_Net()`、`getState_X()`、`getState_Y()`、`getState_Layer()`），**直接以同网络焊盘的真实 `(padX, padY)` 坐标作为走线起点和终点**（电源网 `VBUS`/`3V3` 线宽 `24 mil`，信号/地线宽 `10–16 mil`；多节点网络如 `GND` 可结合正交焊盘连线、底层 `PCB_PrimitivePour` 铺铜或局部 `pcb_Document.autoRouting`），直至 `PCB_Drc.check(true, false, true)` 返回真实 `[]`！

---

## 7. 下一阶段规划与接手清单（M1 → M2 → M3 → M4 → M5 顺序实施契约）

> **执行纪律**：请 GPT 按 `M1 -> M2 -> M3 -> M4 -> M5` 顺序连续推进。**每完成一个里程碑，必须运行该里程碑的「自动化准出断言」并提交一次独立、清晰的 Git Commit**，然后再进入下一里程碑；复用固定命名的受控临时/预演工程（测试完毕及时关闭 CLI 临时窗口，不再在磁盘堆积数十个时间戳工程目录）。

### Milestone M1（硬性前置闸门）：修通 `007` 构建器 Step A / Step B 真实零违例闭环
- **工程内容**：按第 6 节 **B1–B4** 修复 `eda_adapter/builder.py` 与 `build_demo.py`，输出证据至 `artifacts/eda_boundary_probe/008-m1-builder-fixed/`。
- **准出硬断言（必须 100% 满足才准进入 M2）**：
  1. Step A 真实导入并定位 **10 颗** PCB 器件（`step_a/pick-and-place.csv` 数据行数 `== 10`），Step B 真实导入并定位 **13 颗** PCB 器件（新增 `J2`, `R4`, `C5`）；
  2. Step A 与 Step B 的真实 `SCH_Drc` 均为 `[]`，真实 `PCB_Drc` 均为 `[]`（`eco-diff-report.json` 中 `status == "pass"`）；
  3. 板框与所有器件均位于第一象限 `[0..60mm, 0..40mm]`，`J1` 贴左板边、`J2` 贴右/上板边，非空实测 `locked_delta == 0` 且 `api_locked_delta == 0`；
  4. 提交 Commit：`fix: resolve PCB force import and pin-driven zero-DRC builder`。

### Milestone M2：实现 `Wish DSL -> BoardBuildSpec` 自动电路综合编译器（`wish2care/synthesizer.py`）
- **工程内容**：
  1. 在 `wish2care/catalog.py` 增补离线库已实查的基础库驱动器件：`nmos_2n7002`（`C8545`, SOT-23-3 Basic Part）、`diode_1n4148w`（`C81598`, SOD-123F Basic Part）及离线库实查可用的 `4.7kΩ`/`10kΩ` 基础库上拉电阻；
  2. 新建 `wish2care/synthesizer.py`（并在 `wish2care/cli.py` 增加 `synthesize` 子命令），将 `plan_wish()` 的规划结果自动编译为完整、无引脚冲突的 `BoardBuildSpec`：
     - **确定性 MCU 引脚分配器（Pin Allocator）**：基于 `ESP32-WROOM-32 (C82899)` 真实引脚表自动分配 I2C（`SHT30`）、UART（毫米波 `XH-4P`）、数字输入（水浸/门磁/紧急按钮 `XH-2P` + 上拉/滤波）与输出控制脚，**硬性避开内部 SPI Flash 脚（GPIO6–11）、仅输入脚（GPIO34–39 禁作输出）及 Strapping 启动敏感冲突**；
     - **安全执行器驱动子电路自动展开**：凡是包含 `requires_driver: True` 的蜂鸣器（`C255327`）或 `5V` 夜灯接口（`C146125`），综合器自动插入 `2N7002` 低边开关 + 栅极电阻 + `1N4148W` 续流二极管，绝不让感性/大电流负载直连 MCU GPIO；
     - **增量综合保锁**：支持输入 `revision_of` 基线 `BoardBuildSpec`，保持基线所有已分配 GPIO、器件 PCB 坐标与锁定走线 100% 不变，仅在空闲 GPIO 与板边预留槽位追加新传感器子电路。
- **准出硬断言**：新增 `tests/test_synthesizer.py`（校验引脚分配零冲突、GPIO34–39 不作输出、蜂鸣器必带 NMOS+续流管、高危愿望拒绝综合、增量锁定不变性），`python -m unittest discover -s tests -v` 全绿，提交独立 Commit。

### Milestone M3：在受控预演工程 `Wish2Care CareNode-Mini Staging` 跑通赛事 4 大端到端案例
- **工程内容**：
  - 新增第 4 个测试愿望 `tests/cases/door_and_panic_care.json`（门磁 + 紧急呼救按钮 + 本地声光告警场景），连同现有 `night_care.json`、`add_water_sensor.json`、`high_risk_request.json` 构成 **3 正常（含 1 增量）+ 1 异常阻断** 的完整赛事验证集；
  - 编写端到端运行入口（如 `python -m eda_adapter.run_e2e_suite`），在受控预演工程前缀 `Wish2Care CareNode-Mini Staging`（**严禁使用正式名 `CareNode-Mini`**）中自动综合、建板并导出证据至 `artifacts/eda_boundary_probe/008-m3-e2e-cases/`：
    1. **Case 1 (`night_care`)**：完整生成含 `ESP32-WROOM-32` 最小系统 + Type-C 供电稳压 + `SHT30` + 毫米波 4P + 夜灯驱动 + 蜂鸣器驱动 + 状态灯的 `60×40mm` 预演板，导出 PNG/BOM/网表/Gerber/Pick-and-Place（原理图须 0 错误；PCB 确保所有连接器贴边、0 短路/间距违例，使用焊盘真实坐标布线或结合 `autoRouting` 并如实记录真实 DRC 结果）；
    2. **Case 2 (`add_water_sensor`)**：基于 Case 1 增量合入水浸接口子电路，验证原有锁定器件坐标 `api_locked_delta == 0` 并导出前后对比；
    3. **Case 3 (`door_and_panic_care`)**：验证不同愿望组合的泛化综合能力并导出完整产物；
    4. **Case 4 (`high_risk_request`)**：验证燃气阀/自动给药愿望以退出码 `2` 被确定性阻断，且不触发任何 EDA 写入。
- **准出硬断言**：4 个案例的 JSON 证据、PNG 渲染图、制造文件与 `sha256-manifest.json` 齐全真实，提交独立 Commit。

### Milestone M4：软硬同源闭环 —— 从综合网表自动生成 ESP-IDF 节点固件（`firmware/`）
- **工程内容**：
  - 新建 `wish2care/firmware_gen.py`（并在 `wish2care.cli` 增加 `codegen` 子命令），直接消费 `synthesizer` 输出的引脚映射与 `workflows.json`，在 `firmware/care_node_mini/` 下自动生成真实可编译结构的 ESP-IDF 工程骨架：
    - `include/board_pins.h`：自动生成与原理图网表 100% 同源的宏定义（如 `PIN_I2C_SDA`、`PIN_MMWAVE_RX`、`PIN_WATER_LEAK_IN`、`PIN_BUZZER_DRV`、`PIN_NIGHT_LIGHT_DRV` 等）及板框/硬件版本元数据；
    - `main/care_rule_engine.h` & `main/care_rule_engine.c`：纯 C 实现不依赖云端的本地离线照护规则状态机（夜间离床柔光触发、水浸防抖与本地蜂鸣告警、紧急按钮最高优告警、久坐/失联超时分级提示、无摄像头隐私自检）；
    - `main/main.c` & 顶层/组件 `CMakeLists.txt`。
- **准出硬断言**：新增 `tests/test_firmware_gen.py`（自动解析生成的 `board_pins.h`，断言其中每一个外设 GPIO 编号与 `BoardBuildSpec` 原理图网表中的 `ESP32-WROOM-32` 引脚连接 100% 一致，且增量增加 `add_water_sensor` 时原有宏定义不变、仅新增 `PIN_WATER_LEAK_IN`！），单测全绿并提交独立 Commit。

### Milestone M5：赛事立项申报书、大众评审任务卡与晨间总交接（提交 `009`）
- **工程内容**：
  1. 新建 `docs/oshwhub-proposal.md`：按 OSHWHub「AI驱动硬件开发 工具生态热身赛」报名立项要求，撰写可直接提交的高质量中文立项说明（用户痛点、CLI/Bridge 实质接入架构、安全护栏、4 个可复现正常/异常验收样例表）；
  2. 同步刷新 `README.md` 与 `acceptance.yaml`（升至 `v0.3`）：更新完整命令流水线（`plan -> synthesize -> codegen -> eda build -> provider-matrix`）、最新目标验收表与 `#嘉立创EDA AI生态热身赛` 标签；
  3. 执行全仓终检：`compileall`、全量 `unittest`、PS 5.1 `preflight.ps1`、`collect-manifest.ps1`，关闭所有临时 CLI 会话窗口，确认 `git status` 干净无残留；
  4. 新建 `docs/handoffs/009-overnight-end-to-end-delivery.md`（`交接类型: engineering_implementation (GPT -> Gemini)`，`状态: review`），逐项汇报 `M1–M5` 完成度、Commit 列表、PNG 与制造文件路径及残余问题，供用户与 Gemini 4 明早总审！

---

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`Gemini 4`
- 审核裁决：`changes_requested`（同步发布 `M1–M5` 阶段规划）
- 核验摘要：`007` 运维加固与器件目录达标，建板器 DRC 阻塞的 4 个精确根因（`importChanges` 缺 `force=true`、负象限板框、非引脚驱动原理图连线、非焊盘驱动 PCB 走线）均已定位并给出修复配方。通过 `M1` 硬性闸门后，请 GPT 按本规划单连续实施 `M2–M5` 并统一交付 `009` 提审。

## 9. 阶段完成判定

- [x] 代码/文档已完成真实 Git 提交且工作区干净（`git status` 无残留）；
- [x] 验证命令在本机默认环境（含 Windows PowerShell 5.1）可复现；
- [x] 未把 API Key、口令或家庭敏感数据提交到仓库；
- [x] 交接对象明确知道当前状态、M1 四大精确修复配方与 M1–M5 连续推进标准；
- [x] 最终回复已引用本交接文档路径，并说明“当前工作完成，等待下一阶段长程接手”。
