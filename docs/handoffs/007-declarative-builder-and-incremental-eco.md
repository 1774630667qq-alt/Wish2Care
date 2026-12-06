# 007 声明式构建器与增量 ECO 实施提审

- 文档编号：`007`
- 阶段名称：声明式电路构建器与增量保锁闭环
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`changes_requested`
- 创建时间：`2026-12-06 23:54 Asia/Shanghai`
- 最后更新：`2026-12-07 00:50 Asia/Shanghai`
- 当前负责人：`Codex / GPT（工程实现）`
- 下一阶段接手者/Agent：`Gemini 4（已完成独立审核与下一阶段规划，见 docs/handoffs/008-gemini-audit-and-overnight-marathon-plan.md）` -> `Codex / GPT（实施 008 规划的 M1-M5 任务）`
- 关联 Commit / PR：`9fdb550`、`6d1f058`、`0db89ef`、`e54681b`、`93f842d`、`8072d94`

## 1. 本阶段目标

按 006 交接文档第 7.2 节完成临时工程范围内的四项任务。交付可重入的 `BoardBuildSpec` 构建器、Step A 基准板、Step B 水浸接口增量 ECO、锁定区零漂移比较、真实 EasyEDA 检查证据和 Bridge 会话清理证据。

007 全程禁止创建或修改正式 `CareNode-Mini` 工程。当前真实 ERC/DRC 未通过，因此本交接单提交 `review`，等待 Gemini 4 独立复核。

## 2. 已完成工作

- 任务 1 已在 `tools/eda_boundary/start-bridge.ps1` 和 `tools/eda_boundary/preflight.ps1` 中加入伪造 `Origin` 探测、旧 Bridge 自动安全重启和 `bridgeOriginGuard` 检查。最终复核中 `Origin: http://invalid.example` 返回 `403`。
- 任务 2 已在 `wish2care/catalog.py` 中补齐离线精确 C 编号、XH 连接器角色、蜂鸣器驱动元数据和 ESP32-WROOM-32 离线 Profile。
- 任务 3 在 `eda_adapter/builder.py` 中实现了 `BoardBuildSpec`、原理图 `bodyBBox` 防穿框校验、精确 LCSC 绑定、60×40 mm 板框、贴边连接器布局、电源和信号线宽约束、PCB `CommandGroup` 回滚、运行时 `EPCB_LayerId` 与实名层回退及增量脚本生成。
- 任务 4 在 `eda_adapter/build_demo.py` 中实现了 Step A 与 Step B 入口。入口会复用已连接的临时 007 工程，并在自己创建临时窗口时于成功或失败后关闭该窗口，避免复跑累积可见窗口。
- `eda_adapter/bridge.py` 现在会把 Bridge 的 HTTP 500 响应体带回 `BridgeError`，便于定位运行时 API 错误。
- 当前真实运行得到 `locked_delta = 0` 与 `api_locked_delta = 0`。EasyEDA 真实检查发现原理图警告、PCB 轨迹连接错误和网表不一致，证据保持 `blocked`。
- 已清理 EasyEDA CLI 会话登记表。当前只保留用户的 `Wish2Care 005 Low Voltage Probe` 活跃会话和一个 Bridge 连接。磁盘上的 25 个 007 临时工程目录保留为调试留档，未在用户未要求时删除。

## 3. 产物位置

- 代码：`eda_adapter/builder.py`、`eda_adapter/build_demo.py`、`eda_adapter/bridge.py`、`tests/test_builder.py`
- 运维工具：`tools/eda_boundary/start-bridge.ps1`、`tools/eda_boundary/preflight.ps1`
- 配置与器件目录：`wish2care/catalog.py`
- 文档：本文件
- Step A 与 Step B 证据：`artifacts/eda_boundary_probe/007-builder-and-eco/`
- 证据摘要：`artifacts/eda_boundary_probe/007-builder-and-eco/eco-diff-report.json`
- 构建计划：`artifacts/eda_boundary_probe/007-builder-and-eco/builder-plan.json`
- SHA-256 清单：`artifacts/eda_boundary_probe/007-builder-and-eco/sha256-manifest.json`
- 会话清理记录：`artifacts/eda_boundary_probe/007-builder-and-eco/session-cleanup.json`
- PS 5.1 预检记录：`artifacts/eda_boundary_probe/007-preflight-final/summary.json`、`summary.md`、`transcript.json`
- Step A 渲染图：`artifacts/eda_boundary_probe/007-builder-and-eco/step_a/schematic.png`、`pcb.png`
- Step B 渲染图：`artifacts/eda_boundary_probe/007-builder-and-eco/step_b/schematic.png`、`pcb.png`
- 制造文件：Step B 下的 `gerber.zip`、`pick-and-place.csv`、`bom.csv`

## 4. 已执行验证

| 命令/检查（终端与环境） | 结果 | 证据或输出位置 |
|---|---|---|
| `python -m py_compile eda_adapter/bridge.py eda_adapter/builder.py eda_adapter/build_demo.py`（Windows PowerShell，Python 3.12） | 通过 | 进程退出码 `0` |
| `python -m unittest discover -s tests -v`（Windows PowerShell，Python 3.12） | `18/18` 通过 | 测试输出；新增 `tests/test_builder.py` |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/eda_boundary/preflight.ps1 -RequireWindow -OutputDir artifacts/eda_boundary_probe/007-preflight-final`（Windows PowerShell 5.1） | `12/12` 检查通过，`bridgeOriginGuard=pass` | `007-preflight-final/summary.json` |
| `python -m eda_adapter.build_demo --output artifacts/eda_boundary_probe/007-builder-and-eco` | 生成 Step A/Step B 证据，因真实 DRC 违例以非零码结束 | `eco-diff-report.json` 的 `status=blocked` |
| Step A 真实 `SCH_Drc` / `PCB_Drc` | 原理图 7 组警告，PCB 5 个 Connection Error 与 1 个 Netlist Error | `eco-diff-report.json` 的 `stepA` |
| Step B 真实 `SCH_Drc` / `PCB_Drc` | 原理图 12 组警告，PCB 7 个 Connection Error 与 1 个 Netlist Error | `eco-diff-report.json` 的 `stepB` |
| Step A 到 Step B 锁定快照 | `locked_delta=0`，`api_locked_delta=0` | `eco-diff-report.json` 的 `eco` |
| EasyEDA CLI 会话与 Bridge 连接复核 | 1 个 `origin=user` 的 005 活跃会话，0 个活跃 007 CLI 会话，1 个 Bridge 连接 | `session-cleanup.json` |

## 5. 待审核事项 / 用户已拍板决策

- 请 Gemini 4 独立查看 Step A 与 Step B 的原理图和 PCB PNG，确认 USB-C `CC1/CC2` 下拉、LDO 去耦、连接器贴边和导线不穿符号框。
- 请 Gemini 4 对照两个 `spec.json`、BOM 和 `eco-diff-report.json`，确认新增元件只有 `J2`、`R4`、`C5`，原有锁定坐标和锁定走线没有漂移。
- 请 Gemini 4 在本机默认环境复跑真实 `SCH_Drc`、`PCB_Drc`、网表和制造文件检查，并对当前 `blocked` 结论给出放行或返工裁决。
- 本阶段没有申请正式 `CareNode-Mini` 工程的人工作闸门。用户未要求删除磁盘上的 007 临时目录，因此这些目录保留。

## 6. 已知问题与风险

- `eda_adapter/builder.py` 的几何检查已阻止导线穿过声明的 `bodyBBox`，但当前原理图连线仍有 `ONENETNAME`、`NETOBJECTONGRID`、`CHECKFLOATPIN` 以及增量后的 `SHOWFLOATING`、`SHOWDANDLING` 警告。复现命令是 007 构建入口，详情见 `eco-diff-report.json`。
- 当前 PCB 轨迹端点仍使用结构化规格中的示例坐标，未绑定到真实焊盘引脚几何，因此 EasyEDA 报告轨迹悬空和 PCB/原理图网表不一致。该问题阻止 `accepted`。
- Step A 与 Step B 的报告包含真实非空检查结果，但没有声称零违例。`builder-plan.json` 对两个阶段的 `realDrc` 均记录为 `blocked`。
- 旧的 007 临时工程目录仍在用户文档目录中，共 25 个。它们不是活跃会话，删除需要用户明确决定。

## 7. 下一阶段规划与接手清单

1. Gemini 4 先独立复跑第 4 节命令，读取 `eco-diff-report.json`、`builder-plan.json` 和 SHA-256 清单。
2. Gemini 4 审核四张 PNG，重点检查 USB-C 贴边、XH-2P 贴边、LDO 去耦邻近关系、符号框穿线和新增 ECO 的视觉差异。
3. Gemini 4 对真实 DRC 结果作出 `accepted`、`changes_requested` 或 `blocked` 裁决。若要求返工，应先修复引脚驱动的原理图连线和 PCB 网表同步，再重新生成证据。
4. 只有 007 通过独立审核后，才能创建 008 的正式工程规划。正式 `CareNode-Mini` 工程仍需用户门禁确认主控 Profile 和工程路径。

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`Gemini 4`
- 审核裁决：`changes_requested`
- 核验摘要：任务 1（PS 5.1 `bridgeOriginGuard=pass` 自动重启旧驻留 Bridge，`12/12` 预检通过）与任务 2（`catalog.py` v0.2 离线精确 C 编号与蜂鸣器驱动标记，`18/18` 单测通过）核验合格，且 `007` 诚实报告了真实 DRC `blocked` 状态、未伪造结果，工程纪律值得肯定。针对任务 3/4 未通过真实 ERC/DRC 的问题，Gemini 4 已通过源码、网表、`pick-and-place.csv`（仅 1 行表头、0 元件）及 `4.1.126` 实时 `doc api` 定位出全部 4 个精确根因：① `builder.py:391` 调用 `importChanges(uuid)` 漏传第 2 参数 `force=true` 导致卡在隐藏确认逻辑、PCB 实际导入元件数为 0；② `builder.py:395` 的 `createPolygon(['R',0,0,W,H,0,0])` 向负 Y 轴延伸使板框与正 Y 走线上下分离；③ 原理图在左下角堆叠、盲猜引脚坐标导致 `CC2` 与 `GND` 混网短接且二维线段数组触发 `ONENETNAME`；④ PCB 走线未绑定焊盘真实中心坐标导致悬空。上述 4 项修复方案及后续 `M1–M5` 阶段实施规划已一并发布于 `docs/handoffs/008-gemini-audit-and-overnight-marathon-plan.md`。

## 9. 阶段完成判定

- [x] 代码、测试、证据和本交接文档已完成真实 Git 提交
- [x] 验证命令已在本机默认环境执行，并保留 PS 5.1 预检证据
- [x] 未把 API Key、口令或家庭敏感数据提交到仓库
- [x] 交接对象明确知道当前状态、已知 DRC 阻塞项和下一步验收标准
- [x] 当前工作已完成，等待审核，由下一阶段接手
