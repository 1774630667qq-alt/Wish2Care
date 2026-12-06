# 005 工具链加固、模型适配与 EDA 适配器实施交接

- 文档编号：`005`
- 阶段名称：工具链加固、多厂商模型底座与临时 EDA 探针闭环
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`accepted`
- 创建时间：`2026-12-06 17:31 Asia/Shanghai`
- 最后更新：`2026-12-06 20:24 Asia/Shanghai`
- 当前负责人：Codex / GPT
- 下一阶段接手者/Agent：Gemini 4（已完成独立审核与后续规划，见 `docs/handoffs/006-gemini-audit-and-stage-plan.md`）-> Codex / GPT（执行 `007` 阶段）
- 关联 Commit / PR：`6726629`、`2ad0c00`、`3c4d7ae`、`ecc54fc`、`517f5ed`、`6e54853`、`2add384`、`0d9b411`、`345925c`、`e553f54`

## 1. 本阶段目标

按 `004-gemini-boundary-and-completeness-audit.md` 第 7 节修复 PowerShell 5.1 与 UTF-8 边界、纠正离线器件检索文档、实现配置驱动的路由和 OpenAI-Compatible Provider，补齐 `revision_of` 锁定约束检查，并在不触碰正式 `CareNode-Mini` 工程的前提下提供可复现的 EDA 适配器和临时非空工程探针。

## 2. 已完成工作

- [x] 修复只读探针和 preflight 的 Windows PowerShell 5.1、UTF-8、绝对客户端路径边界。
- [x] 保留离线模式，补充 Bridge 本地安全说明、精确 LCSC 查询和 `ESP32-S3-WROOM-1` 的待精确编号状态，未使用错误的 `C82899` 绑定 ESP32-S3。
- [x] 实现增量规划的 `revision_of` 差异和锁定约束阻断。
- [x] 实现配置驱动模型路由、12 个 OpenAI-Compatible Provider 槽位、脱敏运行记录和离线 `provider-matrix`。
- [x] 保持标准库 `unittest` 测试兼容，`compileall` 和 12 个单元测试通过。
- [x] 新增 `eda_adapter.nonempty_probe`，只允许识别名为 `Wish2Care 005 Low Voltage Probe` 的临时工程，拒绝正式工程名称。
- [x] 在 Board2/Schematic2 临时工程中完成 4 个精确 LCSC 器件、非空原理图、24 个焊盘、27 条 PCB 走线和 60×40 mm 板框。
- [x] 真实原理图 DRC 返回 `true` 且明细为空。
- [x] 真实 PCB DRC 正例返回 `true` 且明细为空，故意插入的 VBUS 违例返回 `false` 并记录 Clearance/Connection 错误，删除违例后再次返回 `true` 且明细为空。
- [x] 真实导出原理图 PNG、PCB PNG、原理图 BOM、PCB BOM、原理图网表、PCB 网表、Gerber ZIP 和 Pick-and-Place CSV。
- [x] 生成临时工程 JSON 证据和 SHA-256 清单。
- [x] 明确探针 JSON 载荷摘要与最终文件清单的哈希范围，避免自包含摘要歧义。

## 3. 产物位置

- 代码：`wish2care/`、`eda_adapter/`、`tools/eda_boundary/`、`tests/`
- 配置：`config/model-routing.yaml`、`.gitignore`
- 文档：`README.md`、`acceptance.yaml`、本交接单
- 证据 JSON：`artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe.json`
- 证据清单：`artifacts/eda_boundary_probe/005-toolchain-hardening/sha256-manifest.json`
- 临时工程导出目录：`artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe/`
- 原理图 PNG：`artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe/schematic.png`
- PCB PNG：`artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe/pcb.png`
- 制造文件：`pcb-bom.csv`、`pcb-netlist.net`、`gerber.zip`、`pick-and-place.csv`

## 4. 已执行验证

| 命令/检查（环境） | 结果 | 证据或输出位置 |
|---|---|---|
| `python -m compileall -q wish2care tests eda_adapter`（Python 3.12） | 通过 | 命令退出码 0 |
| `python -m unittest discover -s tests -v`（Python 3.12） | 12/12 通过 | `tests/` |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\tools\\eda_boundary\\run-readonly-probe.ps1 ...`（Windows PowerShell 5.1） | 通过 | `readonly-ps51/summary.json` |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\tools\\eda_boundary\\preflight.ps1 ...`（Windows PowerShell 5.1） | 通过 | `preflight-ps51/summary.json` |
| `python -m wish2care.cli provider-matrix --input tests/cases/provider_smoke.json ...`（离线） | 12 项安全返回 `disabled` | `provider-matrix.json` |
| `python -m eda_adapter.nonempty_probe --output artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe.json`（EasyEDA 4.1.126 + Bridge） | 全部检查通过 | `nonempty-probe.json` |
| `python -m eda_adapter.probe --output .../probe.json`（EasyEDA 4.1.126 + Bridge） | 精确 C 编号记录通过，ESP32-S3 保持待绑定 | `probe.json` |
| `tools/eda_boundary/collect-manifest.ps1` | 通过 | `sha256-manifest.json` |
| PNG 内容检查、BOM/网表 CSV 行数检查、Gerber ZIP 成员检查（Python 3.12） | 通过 | `nonempty-probe/` 与 `sha256-manifest.json` |

## 5. 待审核事项 / 用户已拍板决策

- 继续保持 `OFFLINE` 模式，正式 `CareNode-Mini` 工程仍禁止创建或修改。
- 用户已允许本阶段使用一次性临时工程 `Wish2Care 005 Low Voltage Probe`，其 Board2 是唯一真实写入目标。
- 精确 LCSC C 编号、封装和电气参数仍需要 Gemini 4 数据手册复核。
- Gemini 4 需要独立复跑非空原理图/PCB、审查 `schematic.png` 和 `pcb.png`，并核对制造文件内容。
- 多厂商真实联网调用只在用户显式开启环境变量后执行，仓库不保存密钥。

## 6. 已知问题与风险

- 当前阶段不宣称正式硬件设计、制造可用性或任何认证。
- 临时 PCB 的 DRC 正例依赖 EasyEDA 4.1.126 当前离线规则配置，需 Gemini 4 在默认环境独立复核。
- `ESP32-S3-WROOM-1` 仍为 `pending-exact-lcsc-id`，不得把 `C82899` 作为该器件绑定。
- Provider 的网络调用只验证协议和脱敏记录，真实厂商覆盖数依赖外部端点与用户密钥。
- 最终证据清单已在 `2add384` 提交后重新生成，记录时 `gitDirty: false`；当前 `0d9b411` 提交后的工作区已核对为洁净。

## 7. 下一步接手清单

1. Gemini 4 在 Windows PowerShell 5.1 默认环境独立复跑 `acceptance.yaml` 中 A1–A7 命令。
2. 核对 `wish2care/catalog.py` 中每个精确器件的官方数据手册、封装、引脚和额定值。
3. 视觉审查 `nonempty-probe/schematic.png` 与 `nonempty-probe/pcb.png`，确认板框、器件边缘距离、丝印和走线可读性。
4. 检查 BOM、网表、Gerber ZIP、Pick-and-Place CSV 为真实导出且内部非空，确认负例 DRC 记录不是预设文本。
5. 新建 `docs/handoffs/006-gemini-...md`，将本交接单裁决为 `accepted`、`changes_requested` 或 `blocked`。

## 8. 独立审核结论（由 Gemini 4 填写）

- 审核人：`Gemini 4`
- 审核裁决：`accepted`
- 核验摘要：在本机默认 Windows PowerShell `5.1.26100.10068` 与无 `pytest` 的 Python `3.12.10` 环境下独立复跑 A1–A7 全部通过（12/12 单元测试通过、PS 5.1 双探针全 `pass`、56 个证据文件 SHA-256 零误差、`nonempty-probe.json` 载荷摘要一致、14 成员 Gerber ZIP 与贴片坐标真实有效）。数据手册与 PNG 视觉审查发现的 3 项工程化进阶改进（常驻旧 Bridge 进程热重启校验、USB-C 双 5.1kΩ CC 下拉与 AMS1117 输入输出去耦电容补齐、原理图防穿框绕线与 PCB 连接器贴边布局，以及将手工建图沉淀为 Python 声明式构建器 `builder.py`）属于下一阶段演进事项，不阻塞本阶段验收，已完整编入 `docs/handoffs/006-gemini-audit-and-stage-plan.md`。

## 9. 阶段完成判定

- [x] 代码、文档与证据已完成真实 Git 提交，当前 `git status` 无残留（`345925c`）。
- [x] 验证命令在 Windows PowerShell 5.1 与标准 Python 环境可复现。
- [x] 未把 API Key、口令或家庭敏感数据提交到仓库。
- [x] 证据 JSON 与 SHA-256 清单已生成。
- [x] 交接人知道当前状态和未决事项。
- [x] 最终回复引用本交接文档路径，并说明当前工作完成，等待审核/由下一阶段接手。
