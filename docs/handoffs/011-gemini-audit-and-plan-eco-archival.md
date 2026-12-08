# 011 Gemini 4 独立审核结论与下一阶段工程规划（缺陷收口 + `.eprj3` 入库同步 + 多模型评测就绪）

- 文档编号：`011`
- 阶段名称：`009`/`010` 独立实机审核、增量网表/固件极性/版图几何闭环、`.eprj3` 仓库同步清理与十余家模型兼容性评测就绪
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`changes_requested`（含 `N1 -> N4` 连续实施规划，完成后提交 `012` 进 `review`）
- 创建时间：`2026-12-08 08:40 Asia/Shanghai`
- 最后更新：`2026-12-08 08:40 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现）`
- 审核基线 Commit：`d2aa0de`（涵盖 `009` 与 `010` 全部交付）

---

## 1. 独立审核总结与正面确认

Gemini 4 在本机默认 Windows PowerShell 5.1、Python `3.12.10` 及嘉立创EDA `4.1.126` 离线环境下，对 `009` 与 `010` 的源码、测试、制造产物、多模态渲染图以及磁盘 `.eprj3/.esch2/.epcb2` 原始记录流执行了独立只读核验（证据见 `artifacts/eda_boundary_probe/011-gemini-audit/audit-evidence.json`）：

1. **Git 提交治理达标（`AGENTS.md` §4）**：自 `c508835` 规范生效后，GPT 仅产生 `4` 个高内聚 Commit（`b0f73f7`..`d2aa0de`），无刷屏试错提交、无哈希套娃提交，历史 `009-m3-*-rerun-*` 临时目录均已从仓库清理。
2. **M1 构建器闭环通过（`accepted`）**：`008-m1-builder-fixed` 全部 `14` 个文件 SHA-256 零偏差，Step A（10 器件）/ Step B（13 器件）真实 `SCH_Drc=[]`、`PCB_Drc=[]`、`locked_delta=0`、`api_locked_delta=0`，Gerber（14/15 层文件）与 Pick-and-Place（10/13 器件行）完整真实。
3. **M2/M3 核心 PCB 突破确认**：
   - `020-m3-water-autoroute-real`（`35` 文件）与 `021-m3-final-offline`（`20` 文件）SHA-256 全部零偏差；
   - Case 1（28 器件）、Case 2（31 器件，`lockedDelta=0`）、Case 3（24 器件）均实现**真实 `PCB_Drc == []`**，板框严格位于第一象限 `[0..60mm, 0..40mm]`，`ESP32-WROOM-32` 天线端紧贴左板边且天线下方无走线，Case 4 高危愿望确定性阻断（`exitCode=2`、`edaWrite=false`）；
   - 视觉与符号核对确认 **`Q1/Q2`（`C8545` `2N7002`）与 `D2/D3`（`C81598` `1N4148W`）引脚极性完全正确**（`C81598` Pin 1 为阴极接 `3V3`/`VBUS`，Pin 2 为阳极接漏极开关节点，反向并联续流方向正确）；数据手册复核提示：`CJ 2N7002`（`C8545`）额定连续漏极电流 `Id = 115mA`（`Vgs(th) ≤ 2.5V`），驱动无源蜂鸣器与低电流 `5V` 夜灯指示灯带可行，需在 `README.md` / `docs/oshwhub-proposal.md` 注明 `J6` 夜灯接口额定负载 `≤ 80mA`（大电流灯带需升级 `AO3400A`）。
4. **默认终端工具链复验通过**：`28/28` 单元测试全绿（`0.123s`），`wish2care.cli plan/synthesize/codegen` 退出码符合契约，PS 5.1 `tools/eda_boundary/preflight.ps1` `overallOk=true`（`bridgeOriginGuard=403`，无残留隐藏 CLI 窗口）。

---

## 2. 对 `ATTRMATCHCODE` 的正式审核裁决（回应 `010` 第 6.3 项）

通过对 `Wish2Care CareNode-Mini Staging - care_node_mini 1796662503917/sch/Schematic1/P1.esch2` 内嵌 `DEVICE` 与 `COMPONENT` 属性表逐项比对：
- `ATTRMATCHCODE`（`type: "warn"`，**0 error**）源于嘉立创EDA `4.1.126` 离线系统库中部分较早入库器件（如 `C82899`、`C2765186->C167321`、`C6186`、`C21190`、`C23162`、`C96488->C255327`、`C8545`）的默认属性模板与新版分类标准化字段存在历史差异（例如 `C23186`/`C25804` 含 `Value` 字段不触发，而 `C21190`/`C23162` 仅含 `Manufacturer Part` 触发），并非原理图连线、引脚或电气规则错误。
- **正式裁决**：允许在 `eda_adapter/run_e2e_suite.py`（及 `build_demo.py`）的原理图 DRC 判定函数中将**纯 `type == "warn" and rule == "ATTRMATCHCODE"`** 视为可披露通过（保留原始 `schematicDrc` 数组落盘不删改），**但必须同时满足以下三项硬门禁才可判定案例 `pass`**：
  1. `schematicDrc` 中不存在任何 `type != "warn"` 的错误，也不存在任何 `rule != "ATTRMATCHCODE"` 的其他警告；
  2. 真实 `pcbDrc == []`；
  3. **新增自动化 PCB 网表等价性门禁（`netlistParity == true`，见下节 P0-1）通过**，严防漏连引脚借 `NoConnect` 蒙混过关。

---

## 3. 本轮审计发现的阻塞与几何缺陷清单（必须在 N1 修复）

### [P0-1] 增量 ECO 过滤既有器件端点导致 `case_2` 的 `WATER_SENSE` 完全未连入 `ESP32-WROOM-32`（`U1:12`）
- **精确位置**：`eda_adapter/builder.py` 第 `429–445` 行、第 `476–485` 行；配套单测 `tests/test_builder.py`（`test_incremental_schematic_connections_only_reference_new_primitives`）。
- **实锤证据**：直接解析 `PCB1.epcb2` 的 `PAD_NET` 记录与 `case_2_add_water_sensor/schematic.png` 可见：`J3:2`、`R3:2`、`C5:1` 的 `padNet` 虽为 `"WATER_SENSE"`，但 **`U1`（`ESP32-WROOM-32`）焊盘 `12`（`IO27`，即 `WATER_LEAK_IN = 27`）的 `padNet` 为空字符串 `""`**，原理图上 `U1` 的 `12` 脚仍保留 `case_1` 打上的绿色 `NoConnect (X)` 标记！结果水浸传感器只连成了脱离 MCU 的三焊盘孤岛，而 `SCH_Drc` 与 `PCB_Drc` 均不会对此报错。
- **根因与修复方案**：
  1. `builder.py:439` 在 `incremental_from is not None` 时使用了 `if ref in new_refs`，把新增网络 `"WATER_SENSE"` 上属于旧器件 `U1` 的端点 `("U1", "12")` 误删了。
  2. 应改为基于**已连线端点集合差分**：计算 `base_wired = {(net, ref, pin) for net, eps in incremental_from.schematic_connections for ref, pin in eps}`，增量阶段保留 `tuple((ref, pin) for ref, pin in endpoints if (net, ref, pin) not in base_wired)`。
  3. 在 JS 原理图连线阶段：为 `spec.connections` 涉及到的所有 `ref`（包括既有组件如 `U1`）建立 `pinIndex`；对本次新增接入网络的既有组件引脚（如 `U1:12`），先调用 `setState_NoConnected(false)` 清除 `NoConnect` 标记，再创建外延短线与 `NetPort`/`NetFlag`（注意不得把 `U1` 其余已接好或仍未使用的旧引脚重置错乱）。
  4. **新增 PCB 网表等价性硬断言（Netlist Parity Gate）**：在 `pcb_import` 完成后、布线前后读取 PCB 所有 `pad.getState_Net()`，逐一核对 `spec.schematic_connections` 中声明的每一个 `(ref, pin)` 在 PCB 对应焊盘上的网络名均等于预期 `net`（如 `U1` pad `12` 必须为 `"WATER_SENSE"`），否则立即抛出错误并阻断通过。同步修正 `tests/test_builder.py` 中对应单测。

### [P0-2] 硬件上拉低有效电路与固件高有效读取反转、GPIO 未初始化及夜灯触发条件写反
- **精确位置**：`wish2care/synthesizer.py` 第 `360` 行 vs `wish2care/firmware_gen.py` 第 `125` 行、第 `139–156` 行。
- **实锤证据**：
  1. 硬件上 `J3`（水浸）、`J4`（门磁）、`J5`（紧急按钮）均为 `Pin 1 -> GND`、`Pin 2 (*_SENSE) -> 4.7kΩ 上拉至 3V3`，常态开路为高电平（`1`），触发闭合拉低为低电平（`0`，**Active-Low**）；但 `firmware_gen.py:150-154` 生成的是 `gpio_get_level(PIN_*) != 0`（**Active-High**），导致上电空载即持续误报水浸与紧急呼救！
  2. `firmware_gen.py:140` 中 `configure_pins(void)` 函数体为空 `(void)0;`，未调用 `gpio_config()` 配置各输入/输出引脚方向与初始安全低电平。
  3. `firmware_gen.py:125`（生成 `care_rule_engine.c:48`）写成了 `if (inputs->quiet_hours && !inputs->presence) { outputs.night_light = true; }`（无人时亮灯、有人时灭灯），与 `wish2care/planner.py:160` 的 `trigger: "presence_after_quiet_hours"` 完全相反。
- **修复方案**：
  1. 将干接点上拉输入 `WATER_LEAK_IN` / `DOOR_CONTACT_IN` / `PANIC_BUTTON_IN` 统一修正为低电平有效（`gpio_get_level(PIN_*) == 0`），并在 `board_pins.h` 中显式导出 `#define PIN_ACTIVE_LOW_SENSORS 1` 等极性契约宏；
  2. 在 `configure_pins()` 中使用 `gpio_config_t` 正确初始化所有已分配输入脚（`GPIO_MODE_INPUT`）和驱动输出脚（`GPIO_MODE_OUTPUT` 且默认 `gpio_set_level(..., 0)`）；
  3. 将夜灯规则修正为 `if (inputs->quiet_hours && inputs->presence)`，重新生成 `firmware/care_node_mini/`，并在 `tests/test_firmware_gen.py` 增加极性契约、GPIO 初始化生成及规则条件断言。

### [P1-1] 原理图 `yAxisDirection="up"` 坐标系标题栏重叠、元件叠放与 `case_3` PCB 插件禁布区干涉
- **精确位置**：`wish2care/synthesizer.py` 原理图/PCB 坐标表、`eda_adapter/builder.py` 第 `199–216` 行。
- **实锤证据**（多模态 PNG + `P1.esch2` 实测）：
  1. 嘉立创EDA `4.1.126` A4 原理图采用 **`yAxisDirection: "up"`**（画布范围 `x ∈ [0..1170], y ∈ [0..825]`，`y=0` 在底部，右下角 A4 标题栏 `Drawing-Symbol_A4` 的实测 `BBOX` 为 **`x ∈ [459.5..1160.5], y ∈ [7..190.5]`**）；
  2. `case_1`/`case_2` 原理图中：`R12 (540, 90)`、`R13 (680, 90)`、`C9 (810, 90)` 直接画在右下角标题栏表格文字上，且 `±30` 外延短线首尾共线相接视觉混淆为短路；`R6` 侵入 `U1`（实测符号 `BBOX` 为 `120×210`）顶部引脚；`U3` 右侧短线与 `J2` 左侧短线重叠；
  3. `case_3_door_and_panic_care/schematic.png` 中：**`D2` 与 `J5` 在 `y=290` 处直接叠放在同一位置**，线条与位号严重交织；
  4. `case_3_door_and_panic_care/pcb.png` 中：**`R4 (33.5, 14.5)` 与 `C6 (37.0, 14.0)` 直接压在 `J4`（`XH-2P立贴`，位于 `35.0, 11.0`）顶部的塑胶外壳丝印框上**，实物无法焊接/插拔。
- **修复方案**：
  1. 升级 `eda_adapter/builder.py` 的 `validate_schematic_geometry`：按真实符号外扩包围盒（含引脚与 `30` 单位外延 stub，例如二端阻容外扩宽度不少于 `140`、`ESP32-WROOM-32` 不少于 `180×240`）检查**任意两器件包围盒不得相交**，且**任何器件包围盒不得侵入 A4 标题栏禁布区（`x >= 450 and y <= 200`）**；
  2. 调整 `synthesizer.py` 中 `R12/R13/C9`、`R6`、`U3/J2` 以及 `case_3` 中 `D2` vs `J5` 的原理图坐标，确保三张导出 `schematic.png` 图面清爽、不压标题栏、无元件/网络标签叠压；
  3. 调整 `case_3` PCB 中 `R4` 与 `C6` 的坐标（移出 `J4` 外壳禁布区至少 `2.5mm` 以上，例如移至 `J4` 左侧或上方 `y >= 18.0mm`），重跑真实 DRC 保持 `PCB_Drc == []`。

---

## 4. 下一阶段工程实施规划（GPT 接手按 `N1 -> N4` 顺序闭环推进）

为践行用户要求的**工程文件入库 Git 同步、清理历史临时工程目录**并为赛事十余家大模型兼容评测做好准备，请 GPT 在修复上述缺陷后一并推进以下 4 个里程碑，完成后统一新建 `docs/handoffs/012-*.md`（置为 `review`）：

### 里程碑 N1：硬件网表/固件极性/几何缺陷全闭环与真实 Staging 四案例通关
1. 按第 3 节完成 **P0-1（增量旧器件新网络引脚连线 + PCB Netlist Parity Gate）**、**P0-2（固件低有效极性 + `configure_pins` + 夜灯规则修复）**、**P1-1（原理图防叠放/防压标题栏校验 + `case_3` `J4` 禁布区避让）**，并应用第 2 节 **`ATTRMATCHCODE` 门禁策略**。
2. 补充 `README.md` / `docs/oshwhub-proposal.md` 中 `J6` 夜灯驱动电流上限说明（`CJ 2N7002 / C8545`，建议负载 `≤ 80mA`）。
3. 执行一次完整真实 Staging 四案例验证，输出唯一定版证据目录 `artifacts/eda_boundary_probe/022-n1-verified-staging/`：
   - **量化验收标准**：
     - Case 1（28 器件）、Case 2（31 器件，`lockedDelta == 0`，**且 `U1` 焊盘 `12` 实测 `padNet == "WATER_SENSE"`**）、Case 3（24 器件）全部满足：`netlistParity == true`、`pcbDrc == []`、`schematicDrc` 无 error 且无非 `ATTRMATCHCODE` 警告、三张 `schematic.png` 无压标题栏与器件叠放、三张 `pcb.png` 无插件外壳干涉；
     - Case 4 高危请求 `exitCode == 2`、`edaWrite == false`；
     - `e2e-report.json` 顶层 `status == "pass"`！

### 里程碑 N2：`.eprj3` 硬件工程同步入库 Git（`designs/`）与本地 113 个临时工程安全清理
实测确认嘉立创EDA `4.1.126` 的 `.eprj3` 目录格式（`*.eprj3` + `sch/**/*.esch2` + `pcb/*.epcb2` + `panel/*.epan2`，全纯文本约 `3.8MB`，**零硬编码绝对路径**）完全具备跨路径可移植性与 Git 版本管理条件，且本机 `C:\Users\17746\Documents\LCEDA-Pro\projects\` 下已积压 **113 个临时试跑工程目录**（`67` 个 `Wish2Care 007 Builder ECO Probe *`、`44` 个 `Wish2Care CareNode-Mini Staging *`、`1` 个 `Wish2Care Attr Probe *`、`1` 个 `Wish2Care007BuilderECOs`）。请完成：
1. **同步定版 Staging 工程入库 Git**：
   - 新增同步辅助逻辑（可集成于 `eda_adapter/run_e2e_suite.py --archive-project-dir designs/staging/care_node_mini_e2e` 或独立脚本），在 N1 真实 Staging 验证通过并完成持久化保存、关闭临时 CLI 会话后，将定版 `.eprj3` 工程完整目录复制并规范化命名至仓库 **`designs/staging/care_node_mini_e2e/`**（含 `Board1` 对应 Case 1+2 增量终态与 `Board2` 对应 Case 3，以及 `designs/README.md` 说明各 Board 对应案例与打开方式）；
   - 使用 `E:\lceda-pro\lceda-pro.exe format validate --file <仓库内 .esch2/.epcb2 路径> --lenient true` 对入库后的全部 `.esch2` 与 `.epcb2` 执行离线格式校验，断言 `ok == true` 且 `value.ok == true`（`error == 0`），将校验摘要记入证据；
   - **人工门禁边界保持**：正式 `designs/care_node_mini/CareNode-Mini.eprj3` 路径继续保留门禁，待用户明确回复放行后即可一键由 `designs/staging/` 晋升生成正式工程。
2. **安全清理本地 `Documents\LCEDA-Pro\projects\` 积压临时工程并防止再生长**：
   - 编写 PowerShell 5.1 兼容的清理脚本 `tools/eda_boundary/cleanup-temp-projects.ps1`（默认 `-WhatIf` / `-DryRun` 列出待删清单，传入 `-Execute` 执行清理）：
     - **白名单绝对保护（严禁触碰）**：用户自有工程及备份（`STC8H8K64U*`、`deno1*` 及任何非 `Wish2Care ` 前缀目录）、早期审计基线探针（`Wish2Care CLI Probe 20261206`、`Wish2Care 005 Low Voltage Probe*`）、当前正在连接的活跃会话目录，以及最新 1 份已归档基线副本；
     - **清理范围**：仅删除已关闭会话的历史时间戳临时试跑目录（`Wish2Care 007 Builder ECO Probe *`、`Wish2Care CareNode-Mini Staging *`、`Wish2Care Attr Probe *`、`Wish2Care007BuilderECOs`）；
   - 执行一次该清理并记录清理前后目录计数摘要；同时在 `build_demo.py` / `run_e2e_suite.py` 中增加可选 `--cleanup-temp-project`（或在完成导出/归档并关闭自有 CLI 会话后自动清理本次新建的一次性时间戳目录），根治临时目录无限堆积。

### 里程碑 N3：十余家大模型厂商兼容性实测命令就绪（冲刺赛事多模型加分项）
为让用户配置环境变量后即可一键跑出赛事加分所需的「同一作品版本 + 同一组测试样例 + 十余家主流模型厂商运行记录」：
1. 在 `wish2care/cli.py` 与 `wish2care/providers/` 中提供 `python -m wish2care.cli benchmark-models` 子命令：
   - 对 `config/provider-matrix.json` 中的 `12` 个厂商槽位执行统一的**双样例评测**：① 正常照护愿望编译/结构化规划校验；② 高危执行器愿望（含燃气阀/门锁/市电等）编译后必须被确定性 Guard 拦截阻断；
   - **支持统一网关回退（贴合用户多模型网关场景）**：除各厂商独立 `WISH2CARE_PROVIDER_<ID>_BASE_URL` / `API_KEY` 外，支持可选统一回退环境变量 `WISH2CARE_GATEWAY_BASE_URL` 与 `WISH2CARE_GATEWAY_API_KEY`（当单厂商未单独设置 Base URL/Key 时自动回退走统一 OpenAI-Compatible 网关并携带该厂商 `model` 标识请求）；
   - 默认离线安全（未设置 `WISH2CARE_ENABLE_NETWORK_MODE=1` 时不发网络请求，返回清晰 `disabled` 状态）；开启联网时自动输出脱敏 JSONL/Markdown 评测报告（保留厂商名、模型名、输入样例 ID、耗时、结构化校验结果与阻断判定，**严禁落盘任何 API Key、网关 IP/域名或隐私信息**），并补充离线 mock 单元测试验证统一网关回退与脱敏逻辑。

### 里程碑 N4：验收表、文档与单轮 Commit 预算收口
1. 更新 `acceptance.yaml` 与 `README.md`，准确映射 `022-n1-verified-staging`、`designs/staging/care_node_mini_e2e/` 与 `benchmark-models` 用法（绝不夸大尚未联网实跑的模型数量或正式工程门禁状态）。
2. **严格执行 `AGENTS.md` §4 提交纪律**：本轮 `N1 -> N4` 全部开发与收尾交接单 `012` **总 Commit 数严格控制在 `5–10` 个以内**；所有嘉立创EDA联调必须在本地工作区跑通 `status == "pass"` 后再提交，**零试错刷屏提交、零哈希套娃提交**。

---

## 5. 人工拍板门禁（Human Gate 提示用户）

以下两项可在用户方便时拍板（**不阻塞 GPT 立即启动 N1–N4**）：
1. **正式工程解锁确认**：待 N1/N2 将验证通过的 `.eprj3` 归档至 `designs/staging/care_node_mini_e2e/` 后，是否批准解锁正式工程名 `CareNode-Mini`（同步生成 `designs/care_node_mini/CareNode-Mini.eprj3`）？
2. **十余家模型联网实测注入**：待 N3 `benchmark-models` 就绪后，是否通过本机环境变量注入多模型网关 / 各厂商 Key，实跑生成 10+ 厂商实测日志？
