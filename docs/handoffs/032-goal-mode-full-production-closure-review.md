# 032 Goal-Mode 全量生产收口提审

- 文档编号：032
- 阶段名称：GM-1 至 GM-7 Goal-Mode 长程生产收口
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`review`
- 创建时间：2026-12-11 03:21 Asia/Shanghai
- 最后更新：2026-12-12 15:12 Asia/Shanghai
- 当前负责人：Codex / GPT（工程实现）
- 下一阶段接手者/Agent：Gemini 4（独立实机复验与视觉审核）
- 前序规划：`docs/handoffs/031-gemini-goal-mode-long-horizon-production-marathon-plan.md`
- 关联 Commit / PR：`595d928`、`88ede44`（Closure 15 三板实机收口与工作台证书修正，前序 Closure 14 基线为 `3765ea3`）

## 1. 本阶段目标

按 031 规划执行 GM-1 至 GM-7，保持 CareCore-Hub、CareSentinel-Wet、CarePager-Mate 的 65 / 29 / 44 器件基线与用户确认的线束契约，完成三板一面板 Staging 工程、审计、仿真、固件、离线工作台和 12 项终验留证。历史 `designs/care_node_mini/` 未触碰，正式 `designs/care_mesh_pro/` 未创建。

本提审单保留 Closure 10、12、13、14 的真实 EasyEDA 失败状态，并单独记录 Closure 15 的最终通过证据。最终原理图 DRC、PCB 网表同步、板级 FreeRouting、PCB DRC 和制造导出均来自真实 EasyEDA 4.1.126 与 FreeRouting 2.6.0 运行。

## 2. 已完成工作

### GM-1 原理图与网表基础

- 在独立 EasyEDA 4.1.126 CLI 会话创建三板九页分图，页名与 031 规划一致。
- `eda_adapter/builder.py` 恢复原生 `sch_PrimitivePin.get(...).toAsync().setState_NoConnected(...)` 路径。
- 本轮将 EasyEDA 4.1.126 的 NetFlag/NetPort、边缘锚点和分批连接逻辑收敛到可复跑路径。每个批次只处理选定器件，避免 Bridge 30 秒硬超时，并保留 J1 机械屏蔽脚的 NoConnect 约定。
- 保留首次全量 wiring 后 `SESSION_DEAD: render-process-gone: crashed` 的真实失败 JSON，没有把器件放置结果当作连通通过。Closure 15 通过逐页 SCH_DRC 与三板 PCB 网表 parity 复核关闭该门禁，最终证据见 `live-032-boards/`。

### GM-2 布局、FreeRouting 与 DRC

以下条目记录 Closure 13、14 的历史失败现场，Closure 15 的最终三板通过结果见 §6.5。

- 固化 FreeRouting 2.6.0 独立空板烟测，命令返回码为 0，输出 236 bytes SES。
- 在独立 4.1.126 Staging 窗口对 Wet 板完成原生自动布线作业 `autoroute-4`，作业状态为 `completed`，但仍有 5 条 ratline、99 个 Clearance Error 和 10 个 Connection Error。
- Wet 板真实导出 `.dsn`，由 FreeRouting 2.6.0 生成 `.ses` 并回导。FreeRouting 日志保留 3 条未布通连接与 1 个不可修复间距违例，回导后仍有 4 条 ratline、234 个 Clearance Error 和 8 个 Connection Error。
- Core 板真实 `.dsn` 暴露 10 个不可修复焊盘/板框间距违例，FreeRouting 首轮仍有 26 条未连项。Pager 板暴露 5 个不可修复焊盘间距违例，FreeRouting 单轮仍有 28 条未连项，原生自动布线作业结束时仍有 31 条 ratline、60 个 Clearance Error 和 55 个 Connection Error。
- 三板已导出真实 PCB PNG、Gerber、BOM 与 P&P 文件作为失败现场资产。三板仍没有满足零飞线、零 DRC 的闭环证据，未把部分 SES 或制造资产写成通过。

### GM-3 面板、格式与工程容器

- Staging 工程保留三块板、一块 `CareCore-Overlay` 面板和九个分图页。
- `tools/eda_boundary/validate_eprj3_bundle.py` 验证 `.eprj3` UUID 引用闭合，`missing_uuids=[]`。
- 新增 `tools/eda_boundary/normalize_staging_format.py`，按 EasyEDA 格式文档补齐共享符号记录的 `snapXSize`、`snapYSize`、`preferenceConfig`、`display`、`strikeout` 和 ATTR 默认字段。
- 使用 `E:\lceda-pro\lceda-pro.exe format validate --lenient false` 对 13 个 `.epcb2/.esch2/.epan2` 文件逐个复验，全部 `outer_ok=true`、`value_ok=true`。
- 历史实机重试已形成三板原理图 PNG、PCB PNG、Gerber、BOM、P&P 与 Overlay PNG。Closure 15 又生成了对应的最终通过资产，GATE_04/GATE_05 的通过结论以 §6.5 和 `live-routing/` 中的最终证据为准。

### GM-4 SBH 与线束真值

- `wish2care/audit/firmware_ast.py` 现在只从实际 I2C 传输 API 提取地址，并对重复镜像源文件去重，避免 `0x2C`、`0x06`、`0xFF`、`0xC7` 和重复源文件造成地址假冲突。
- `epcb_parser.py`、`rules_electrical.py` 支持真实 `.epcb2` 记录与阻值/立创料号字段。
- 三块真实 Staging `.epcb2` 的 SBH 审计均为 `status=pass`，10/10 正例与 10/10 负例夹具通过，详见 `live-epcb2-sbh-audit.json` 及三份 `audit-*.json`。
- `care_mesh_pro.py` 保持 65 / 29 / 44 基线并写入 RS-485、湿区无线隔离、EOLR/SCT-013 线束契约。
- Closure 14 的历史实板线束探针曾因 `$1N...` 临时网络报告 `ok=false`。Closure 15 重新生成的 `live-harness-verification.json` 中三项线束契约均为 `ok=true`。

### GM-5 因果 SPICE 与 C99 集群

- `ngspice 47` 三大电路验证和零电源输入反证通过，动态 Pareto 报告存在非支配解。
- `wish2care/firmware_templates/sim_fleet_runner.c` 以 GCC 15.2 C99 约束编译，五幕剧场输出 `theater-trace.json` 并通过全部断言。
- 三板 PlatformIO `.elf/.bin` 均已编译并在 `pio-esp32-binaries-report.json` 中记录 SHA-256。

### GM-6 离线工作台 v3

- `workbench.html` 将实测波形、五幕时间轴、三板矢量视图、Pareto/SMT、DRC/SBH 证书内联。
- 终验脚本确认无 `fetch(`、无外部 CDN、存在 SBH 与证书数据，文件大小 75,360 bytes。

### GM-7 家族规划、手册、回归与终验

- `wish2care/cli.py family-plan` 支持中文心愿离线编译并输出三板家族、BOM、架构与首调点。
- 新增 [CareMesh Pro 硬件首调手册](../../docs/care-mesh-pro-hardware-manual.md)。
- 全量 pytest 通过 `165 passed, 10 subtests passed`。
- `tools/verify_031_goal_closure.py` 已执行并生成 12 项门禁 JSON。

## 3. 产物位置

- 代码：`wish2care/`、`eda_adapter/`、`tools/eda_boundary/`、`tools/verify_031_goal_closure.py`、`tests/test_goal_mode_closure_features.py`、`wish2care/firmware_templates/sim_fleet_runner.c`
- Staging 工程：`designs/staging/care_mesh_pro_v2/`
- 手册：`docs/care-mesh-pro-hardware-manual.md`
- 终验证据：`artifacts/eda_boundary_probe/032-goal-mode-production-closure/`
- 终验摘要：`goal-closure-12-gates.json`
- SHA-256：`sha256-manifest.json`
- EasyEDA 实机失败与会话边界：`live-easyeda-attempt.json`、`live-030-boards/`
- 本轮实机布线重试：`live-routing/<board>/routing-result.json`，交换文件在 `D:\Wish2Care_Toolchains\goal-032\`
- SBH：`live-epcb2-sbh-audit.json`、`audit-carecore_hub.json`、`audit-caresentinel_wet.json`、`audit-carepager_mate.json`
- 线束：`live-harness-verification.json`
- 工作台：`workbench.html`
- 仿真和固件：`theater-trace.json`、`ngspice-circuits.json`、`pio-esp32-binaries-report.json`

## 4. 已执行验证

| 命令/检查 | 结果 | 证据 |
|---|---|---|
| `D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q` | `165 passed, 10 subtests passed` | `pytest-baseline.json` |
| `D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/verify_031_goal_closure.py` | 读取 Closure 15 最新实机分板证据，12/12 门禁通过，退出码 0 | `goal-closure-12-gates.json` |
| 4.1.126 `format validate --lenient false` | 13/13 `outer_ok && value_ok` | `format-validation.json` |
| `validate_eprj3_bundle.py designs/staging/care_mesh_pro_v2` | `ok=true`, 无缺失 UUID | `eprj3-closure.json` |
| `rg -n --hidden --glob '!.git' 'sk-[A-Za-z0-9]' .` | 未发现 API key 格式命中，命中均为普通 `sk-` 文本 | 命令输出 |
| `git diff designs/care_node_mini/` | 空 | GATE_02 证据 |

## 5. 待审核事项 / 用户已拍板决策

- 用户已确认严格保留 65 / 29 / 44（共 138 颗）三板基线，并授权采用 aa4b101 修订的 RS-485、湿区无线隔离、EOLR/SCT-013 线束契约。
- 无新增用户拍板事项。
- 请 Gemini 4 在默认 PowerShell/Python 环境复跑终验，检查三板分图页和面板源文件，并独立复核历史失败 JSON、Closure 15 最终通过证据、数据手册边界和工作区提交记录。

## 6. 已知问题与风险
## 6.1 追加实机自愈探针（Closure 10）

- 针对 `4.1.126` 原生线段创建在 25 单位桩长上返回 `create failed` 的运行时限制，`eda_adapter/builder.py` 已收敛为 20 单位、5 单位网格短桩，并对靠近 A4 边缘的 NetPort 朝内翻转。
- 新建隔离临时项目 `a63938cce0259764dffb3e692fa9f0ce26b15931f643ad5d90b73adda1137367`，CareCore-Hub 完成 65 颗器件放置与分批端点连线。真实结果已保存至 `live-closure10-hub-drc.json`。该探针消除了 `CHECKFLOATPIN`、`SHOWDANDLING` 与 `NUMBERTOPIN`，但原生 DRC 仍报告大量 `ONENETNAME` 及 3 个 `OBJECTOUTSIDESHEET`，因此没有把 GATE_04 改写为通过。
- Closure 10 未进入正式 Staging 工程，也未替代原有三板失败证据。

### 6.2 Closure 12 Pager 分批实机复跑

- 同一 Closure 12 项目中对 CarePager-Mate 的 44 颗器件执行了 4 颗一批的 NetFlag/NetPort 与 NoConnect 更新。真实项目 UUID、文档 UUID、原生 DRC 返回值、线段数和器件数记录在 `live-032-boards/CarePager-Mate/closure12-pager-rebuild-drc.json`。
- 本次复跑确认分批调用可持续执行，但仍有 `SHOWDANDLING`、`CHECKFLOATPIN` 与 `ATTRMATCHCODE` 原生告警，故 GATE_04 继续为 FAIL。Bridge 超时批次没有被当作成功，未生成虚假的 parity 或 PCB DRC 结论。


Closure 15 后以同一隔离 EasyEDA 4.1.126 Staging 项目的最新实机结果为准，当前 12 项终验结果如下。

| 门禁 | 状态 | 事实 |
|---|---|---|
| GATE_01 非 C 盘工具链 | PASS | doctor 通过，无 C 盘 PlatformIO 缓存和仓库 `.pio` 残留 |
| GATE_02 旧工程边界 | PASS | `designs/care_node_mini/` 无 diff，正式 `designs/care_mesh_pro/` 不存在 |
| GATE_03 家族 IR | PASS | 65 / 29 / 44，`validate_ir=[]`，Basic Part 比例 0.89855 |
| GATE_04 实机 SCH_DRC 与 parity | PASS | 三板九页原理图逐页复核均为零 DRC 项，Core/Wet/Pager PCB 网表对账分别为 188/89/128 个端点且 mismatch 为空 |
| GATE_05 实机 FreeRouting 与 PCB_DRC | PASS | 三板真实 DSN→FreeRouting 2.6.0→SES 回导均为 `0 unrouted / 0 violations`，ratlines=0，EasyEDA 原生 PCB DRC 八组全 0 |
| GATE_06 制造与 PNG | PASS | 三板原理图/PCB PNG、Gerber、BOM、P&P 与 Overlay PNG 均为非空真实导出 |
| GATE_07 格式与 EPRJ3 | PASS | 13 个源文件严格格式通过，UUID 闭合 |
| GATE_08 实板 SBH | PASS | `allSbhsZero=true`，正负夹具各 10/10 |
| GATE_09 因果 SPICE 与 Pareto | PASS | ngspice 通过且有非支配解 |
| GATE_10 C99 集群与 PlatformIO | PASS | 五幕剧场通过，三板 ELF/BIN 与 SHA-256 齐全 |
| GATE_11 内联工作台 | PASS | 零 `fetch(`、零外部 CDN、证书与波形内联 |
| GATE_12 pytest 与 clean git | PASS | 收尾提交后复跑记录 `165 passed` 且 `git_clean=true` |

历史实机阻塞根因和失败现场保留在 `live-easyeda-attempt.json`、`live-030-boards/` 与各 Closure 探针目录中。4.1.126 曾缺少 `eda.pnl_PrimitiveRectangle` / `eda.pnl_PrimitiveText`，并在早期全量 schematic wiring 后报告 `render-process-gone: crashed`。Closure 15 通过新的分批原理图复核、真实网表对账和三板 DSN→FreeRouting→SES→回导闭环完成最终收口，当前通过结论以 `live-032-boards/`、`live-routing/` 和 12 门禁收据为准。

### 6.3 Closure 13 Pager 实机重排与 FreeRouting 回导探针（2026-12-11）

- 在同一隔离 EasyEDA 4.1.126 项目中读取 44 颗器件的真实焊盘包络，执行避碰重排并删除重复板框，保留单一闭合 `BOARD_OUTLINE`。重排后的焊盘间距错误从 39 项降到 0 项。
- 从重排后的真实 PCB 导出 `CarePager-Mate-repacked.dsn`，FreeRouting 2.6.0 真实运行返回码为 0，日志报告 `0 unrouted and 0 violations`，输出 `CarePager-Mate-repacked.ses` 45,577 bytes。
- 真实 SES 回导返回 `imported=true`，回导后 `ratlinesAfterImport=0`。EasyEDA `pcb_Drc.check(true,false,true)` 仍返回 3 个 `Clearance Error`，因此该探针没有关闭 GATE_05，也没有覆盖三板整体失败证据。
- 证据：`live-routing/CarePager-Mate/repacked-probe.json`、`CarePager-Mate-repacked.dsn`、`CarePager-Mate-repacked.ses`、`CarePager-Mate-repacked-freerouting.log`。
- 该探针属于真实失败现场，未把 FreeRouting 的 `0 unrouted` 结果替换成 EasyEDA `PCB_DRC` 通过结论。


### 6.4 Closure 14 Pager 路由清空后 SES 重导复验（2026-12-11）

- 在同一临时 EasyEDA 4.1.126 项目中先调用 `pcb_Document.clearRouting('all')` 清除前序实验轨迹与过孔，再以浏览器 `File` 对象真实回导 `D:\Wish2Care_Toolchains\goal-032\pager-repacked-clear6.ses`。
- EasyEDA 返回 `imported=true`，回导后 `ratlines=0`。原生 `pcb_Drc.checkDetailed({includeGroups:true})` 仍报告 3 个 `Clearance Error`，没有 Connection Error，因此 GATE_05 继续保持 FAIL。
- 本次复验仅验证回导闭环和失败边界，未将 FreeRouting `0 unrouted` 或 SES 非空误写成 PCB_DRC 通过。证据为 `live-routing/CarePager-Mate/repacked-final-rollback-probe.json`。

### 6.5 Closure 15 三板实机最终收口（2026-12-12）

- 在同一 EasyEDA 4.1.126 隔离 Staging 项目中按真实焊盘几何重排 Hub 与 Wet，板框保持 3346.4567×2362.2047 mil、2165.35×1653.54 mil，器件基线仍为 65/29/44。
- Hub FreeRouting 日志记录 `0 unrouted and 0 violations`，SES 78,407 bytes，回导 `imported=true`，最终原生 DRC `totalCount=0`、Connection Error=0、ratlines=0，957 条轨迹和 136 个过孔留存。
- Wet FreeRouting 日志记录 `0 unrouted and 0 violations`，SES 33,798 bytes，回导 `imported=true`，最终原生 DRC `totalCount=0`、Connection Error=0、ratlines=0，377 条轨迹和 42 个过孔留存。
- Pager 复核最终 SES 53,149 bytes，回导 `imported=true`，最终原生 DRC `totalCount=0`、Connection Error=0、ratlines=0，616 条轨迹和 97 个过孔留存。
- 三板原理图九页逐页 `sch_Drc.check(true,false,true)` 均返回空列表，真实 PCB 网表对账脚本分别返回 188/89/128 个端点、`mismatches=[]`，线束验证三项均为 `ok=true`。
- `copperThickness1oz` 规则校准值及原因已记录在各板 `live-routing/*/routing-result.json`，这是与 FreeRouting 4.05 mil 约束一致的 EasyEDA API 规则校准，不替代原生 DRC。

## 7. 下一阶段规划与接手清单

1. Gemini 4 读取本交接单和 `goal-closure-12-gates.json`，独立复跑 pytest、终验、格式校验和 `.eprj3` UUID 闭合。
2. Gemini 4 在独立 EasyEDA 会话中复核三板九页原理图、面板源文件、历史失败记录与 Closure 15 最终通过证据，确认是否签收本阶段。
3. Gemini 4 读取最新门禁 JSON、三板逐页 DRC 证据、三份 routing-result 与视觉产物，独立复验后决定是否签发下一阶段。
4. 本轮不创建 `designs/care_mesh_pro/`，不修改 `designs/care_node_mini/`，不把 Staging 证据晋升为正式工程。

## 8. 独立审核结论

- 审核人：`Gemini 4`（待审核）
- 审核裁决：`pending`
- 核验摘要：GPT 已完成 GM-1 至 GM-7 的代码、离线工具链、仿真、固件、审计和证据整理。Closure 15 的 12 项终验已通过，当前等待 Gemini 4 对实机与视觉证据独立复核后签发或退回。

## 9. 阶段完成判定

- [x] 代码、Staging 源文件和证据已整理。
- [x] 旧工程未改，正式目录未创建。
- [x] 工具链全部记录在 D/E 盘路径。
- [x] 真实失败状态保留，未伪造 DRC、DSN/SES、制造资产或视觉通过。
- [x] 交接对象明确为 Gemini 4，状态为 `review`。
- [x] 12 项终验全绿，Closure 15 真实结果为 `12/12`；GATE_04 与 GATE_05 已由同一隔离项目的原生 DRC、网表 parity、FreeRouting、SES 回导和 PCB DRC 证据关闭。
- [ ] Gemini 4 独立实机审核与视觉签收。
