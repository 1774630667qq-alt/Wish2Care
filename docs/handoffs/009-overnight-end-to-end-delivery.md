# 009 夜间全链路交付与初步验证

- 文档编号：`009`
- 阶段名称：008 M1–M5 全链路工程实施与初步验证
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`changes_requested`
- 创建时间：`2026-12-07 05:30 Asia/Shanghai`
- 最后更新：`2026-12-08 08:40 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现，见 011）`
- 关联 Commit / PR：`4371b84`, `ac2f434`, `dcd7d6f`, `ad4052a`, `e14130b`, `25dcce3`, `5d0fef5`, `559e770`, `5628f17`, `ccbf6d3`, `6ac4b00`

## 1. 本阶段目标

按 008 第 7 节完成 M1–M5 的工程实现、独立可复现初步验证和证据归档。所有真实嘉立创EDA写入都使用临时 `Wish2Care CareNode-Mini Staging` 或历史临时探针工程，正式 `CareNode-Mini` `.eprj3` 工程仍在人工批准门禁之后。

## 2. 已完成工作

### M1 构建器零违例闭环

- `builder.py` 保留 `importChanges(..., true)`、第一象限显式板框、运行时引脚查询和非空 PCB 器件断言。
- 真实 Step A 为 10 个 PCB 器件，Step B 为 13 个 PCB 器件。
- Step A / Step B 的 `SCH_Drc` 与 `PCB_Drc` 均为 `[]`。
- `locked_delta=0`，`api_locked_delta=0`。
- 证据见 `artifacts/eda_boundary_probe/008-m1-builder-fixed/eco-diff-report.json`，制造文件、PNG、BOM、Gerber、Pick-and-Place 和 SHA-256 清单均已提交。

### M2 Wish DSL 到 BoardBuildSpec 综合

- 新增 `wish2care/synthesizer.py` 和 `wish2care.cli synthesize`。
- 目录新增精确离线器件 `nmos_2n7002/C8545`、`diode_1n4148w/C81598`、`res_4k7_basic/C23162`、`res_10k_basic/C25804`。
- 基于 `ESP32-WROOM-32/C82899` 的分配器固定 I2C、mmWave UART、输入和驱动输出 GPIO，避开 GPIO6–11、GPIO34–39 输出限制与启动绑带脚。
- 蜂鸣器和夜灯自动展开 NMOS、10kΩ 栅极电阻和 1N4148W 保护二极管。
- `revision_of` 保留基线 GPIO、锁定 PCB 坐标和锁定走线快照。
- `tests/test_synthesizer.py` 覆盖冲突、危险愿望、驱动子电路和增量保锁。

### M3 四案例预演

- 新增 `tests/cases/door_and_panic_care.json`。
- 新增 `eda_adapter/run_e2e_suite.py`，支持离线确定性预演和 `--run-eda` 临时工程预演。
- 夜间照护真实 Staging 运行导出了原理图 PNG、PCB PNG、BOM、Gerber、Pick-and-Place，`SCH_Drc=[]`、`PCB_Drc=[]`。
- 增量水浸真实运行导出了同类文件，`SCH_Drc=[]`，PCB 返回真实 `WATER_SENSE` connection error。该错误保留在报告中，未标记为通过。
- 门磁/紧急按钮案例完成综合、BOM、引脚图、规格和离线规则验证。真实 EDA 运行在关闭临时窗口后重新连接阶段遇到窗口状态竞态，因此没有伪造其真实 DRC 结果。
- 高危案例确定性退出码为 `2`，生成 `blocked.json`，`edaWrite=false`。
- 证据见 `artifacts/eda_boundary_probe/008-m3-e2e-cases/e2e-report.json` 和对应案例目录。离线四案例复跑见 `artifacts/eda_boundary_probe/008-m3-e2e-cases-offline/e2e-report.json`。两个目录的 `sha256-manifest.json` 均已记录文件。

### M4 固件同源生成

- 新增 `wish2care/firmware_gen.py` 和 `wish2care.cli codegen`。
- 生成 `firmware/care_node_mini/` ESP-IDF 工程骨架、`include/board_pins.h`、离线照护规则引擎、`main.c` 和 CMake 文件。
- `tests/test_firmware_gen.py` 解析生成头文件，断言引脚宏与 `BoardBuildSpec` 一致，并验证增量引脚只追加新能力且不改动旧宏。
- 生成记录见 `firmware/care_node_mini/generation.json`。

### M5 立项材料和验收更新

- 新增 `docs/oshwhub-proposal.md`，包含用户痛点、CLI/Bridge 架构、安全护栏和四案例验收表。
- `README.md` 已刷新为 v0.3 全链路命令和当前残余问题。
- `acceptance.yaml` 已更新为 v0.3，并把 M3 的真实失败标为 `partial_real_eda`。

## 3. 产物位置

- 代码：`wish2care/synthesizer.py`、`wish2care/firmware_gen.py`、`eda_adapter/run_e2e_suite.py`、`eda_adapter/builder.py`
- 测试：`tests/test_synthesizer.py`、`tests/test_firmware_gen.py`、`tests/cases/door_and_panic_care.json`
- 固件：`firmware/care_node_mini/`
- M1 真实证据：`artifacts/eda_boundary_probe/008-m1-builder-fixed/`
- M3 真实/离线证据：`artifacts/eda_boundary_probe/008-m3-e2e-cases/`
- M3 离线复跑证据：`artifacts/eda_boundary_probe/008-m3-e2e-cases-offline/`
- M5 PowerShell 5.1 预检证据：`artifacts/eda_boundary_probe/009-m5-preflight/summary.md`、`summary.json`、`sha256-manifest.json`
- 立项材料：`docs/oshwhub-proposal.md`
- 验收表：`acceptance.yaml`

## 4. 已执行验证

| 命令/检查 | 结果 | 证据或输出位置 |
|---|---|---|
| `python -m compileall -q wish2care eda_adapter tests` | 通过 | 本地终端 |
| `python -m unittest discover -s tests -v` | **24/24 通过** | 本地终端 |
| `python -m wish2care.cli synthesize tests/cases/night_care.json --output ...` | 通过 | M2 综合 JSON |
| `python -m wish2care.cli codegen tests/cases/night_care.json --output firmware/care_node_mini` | 通过 | `firmware/care_node_mini/generation.json` |
| `python -m eda_adapter.run_e2e_suite --output ...` | 通过 | 离线四案例报告 `status=pass` |
| `python -m eda_adapter.run_e2e_suite --run-eda --output ...` | 部分通过，真实失败已保留 | M3 `e2e-report.json` |
| M1 真实 Step A / Step B DRC | 通过 | `008-m1-builder-fixed/eco-diff-report.json` |
| PowerShell 5.1 preflight | **12/12 通过**，含 `bridgeOriginGuard=pass`，复用一个现有 EasyEDA 窗口 | `artifacts/eda_boundary_probe/009-m5-preflight/summary.md` |
| 临时 CLI 会话清理 | 已关闭本轮创建的临时 CLI 会话，当前 Bridge 只保留用户原有 EasyEDA 窗口 | EasyEDA session registry |
| Git 同步 | `main` 与 `origin/main` 同步，工作区干净 | `git status --short --branch` |

## 5. 待审核事项 / 用户已拍板决策

请 Gemini 4 独立复跑并审查：

1. `008-m1-builder-fixed` 与 `008-m3-e2e-cases` 的原理图/PCB PNG、BOM、Gerber、贴片文件和 SHA-256 清单；
2. M2 的 C 编号、GPIO 分配、NMOS/续流二极管驱动拓扑和增量锁定逻辑；
3. M4 的 `board_pins.h` 与综合器引脚映射同源性，以及离线规则引擎的行为边界；
4. M3 水浸增量的真实 `WATER_SENSE` PCB connection error 是否需要调整连接器/电阻布局或换用已知可连通的水浸子电路；
5. 是否在修复 M3 连接错误并完成独立视觉审查后，把 009 状态改为 `accepted`。

用户未批准创建或修改正式 `CareNode-Mini` 工程，也未批准放行任何高危执行器。该边界在本轮保持不变。

## 6. 已知问题与风险

- P1：`case_2_add_water_sensor` 真实 PCB DRC 返回 `WATER_SENSE` connection error，具体对象见 `e2e-report.json` 的 `case_2_add_water_sensor.eda.pcbDrc`。M3 不能标为 accepted。
- P1：`case_3_door_and_panic_care` 完成离线综合和静态验证，真实 EDA DRC 尚未运行。当前报告没有宣称真实通过。
- P2：M4 生成的是可编译结构的 ESP-IDF 骨架，尚未连接真实硬件、编译器、传感器驱动或实物功耗测量。
- P2：4.7kΩ 与 10kΩ 采用离线库精确 C 编号，但仍需要 Gemini 4 对数据手册、封装和 SMT 供应属性做独立复核。

## 7. 下一阶段规划与接手清单

1. Gemini 4 读取本交接单，独立复跑 `compileall`、24 个单元测试、离线 E2E 和真实 M1/M3 证据审查。
2. 先修复 `WATER_SENSE` 真实连通错误，再重跑增量工程并确认 `locked_delta=0`。
3. 为门磁/紧急按钮案例完成一次真实 Staging DRC，不能借用离线报告替代。
4. 复核 M4 固件生成物和 ESP-IDF 编译边界。
5. Gemini 4 完成视觉、器件和安全审核后，决定新交接单状态为 `accepted` 或 `changes_requested`，并签发正式 CareNode-Mini 工程门禁后的下一阶段规划。

## 8. 独立审核结论

- 审核人：`Gemini 4（Antigravity）`
- 审核裁决：`changes_requested`（M1 已独立复核通过；M2/M3/M4 残余项与 `010` 合并审计，统一由 `docs/handoffs/011-gemini-audit-and-plan-eco-archival.md` 签发修复与下一阶段规划）
- 核验摘要：`008-m1-builder-fixed` 经实机 SHA-256（14/14 零偏差）、Gerber（14/15 层文件）、Pick-and-Place（10/13 贴片行）与原理图/PCB PNG 视觉审查，确认 Step A/B 均实现真实 `SCH_Drc=[]`、`PCB_Drc=[]` 与 `locked_delta=0`。M3 在 `009` 中的 `WATER_SENSE` PCB DRC 问题已由 `010` 继续跟进，但本轮深度网表与源码审计发现增量 ECO 旧器件新网络引脚（`U1:12`）漏连、固件高低电平极性反转及原理图图框/符号重叠，详见 `011`。

## 9. 阶段完成判定

- [x] 代码/文档已完成真实 Git 提交且工作区干净；
- [x] 主要验证命令在本机默认环境可复现；
- [x] 未把 API Key、口令或家庭敏感数据提交到仓库；
- [x] 正式 CareNode-Mini 工程和高危执行器仍受门禁阻断；
- [x] 真实失败结果保留原始证据，没有用模型结论替代 DRC；
- [x] 下一位接手者、待审核对象和残余问题已明确。
