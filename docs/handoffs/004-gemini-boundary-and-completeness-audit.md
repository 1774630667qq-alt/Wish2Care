# 004 仓库全量审查、工具完备性实机检验与修复交接

- 文档编号：`004`
- 阶段名称：EDA 工具工程边界独立审查、工作流总线固化与完备性审计
- 交接类型：`independent_audit (Gemini -> GPT)`
- 状态：`changes_requested`
- 创建时间：`2026-12-06 17:19 Asia/Shanghai`
- 最后更新：`2026-12-06 17:24 Asia/Shanghai`
- 当前负责人：Gemini 4（独立审核）
- 下一阶段接手者/Agent：Codex / GPT（工程实现）
- 关联 Commit / PR：前置基线 `07a8a17`、初版审查交接 `4cb66fc` 及本次工作流规范固化提交

## 1. 本阶段目标

在不创建或修改正式 `CareNode-Mini` 硬件工程、不改动现有业务代码的前提下，对 `001`–`003` 先期成果、`easyeda-api` / `wish2care-eda-boundary` 技能整合、嘉立创EDA `4.1.126` 双通道工具链完备性及「嘉立创EDA AI生态热身赛（AI Agent 赛道）」合规性进行实机核验，固化用户拍板决策并向 GPT（Codex）输出精确的下一阶段施工任务单。

## 2. 已完成工作

- 审阅全部源码（`wish2care/`、`tests/`、`config/`、`tools/eda_boundary/`）、`AGENTS.md`、`001`–`003` 交接文档及本机 `easyeda-api`（`1.1.89`）与 `wish2care-eda-boundary` 技能包；
- 在本机默认 Windows PowerShell 5.1 环境下实机检验脚本兼容性、Python 3.12 规划器验收用例、`E:\lceda-pro\lceda-pro.exe`（`4.1.126`）CLI 状态及 `127.0.0.1:49620` Bridge 只读探针；
- 实机核验并纠正了 `003` 中“全离线模式无法自动搜索器件”的结论：证实 `eda.lib_LibrariesList.getSystemLibraryUuid()` 与 `eda.lib_Device.search(keyword)` 在 `OFFLINE` 模式下完全可用，同时发现模糊搜索首条结果存在型号偏移风险；
- 实机定位了 `tools/eda_boundary/*.ps1` 在 Windows PowerShell 5.1 下的 2 处 .NET Core API 崩溃缺陷与 1 处 UTF-8 中文跨 CP936 吞闭合双引号导致 JSON 解析失败的缺陷；
- 通过 `4.1.126` `doc api` 只读扫描，确认后续非空原理图连线、PCB 同步、原子回滚、非空 ERC/DRC、制造导出及视觉审查 PNG 渲染所需的 18 项核心接口在当前客户端均已存在；
- 对照赛事规则完成合规与加分项差距审计，并与用户确认了下一阶段的 **3 项核心决策**（见第 5 节）；
- 按用户要求重构升级了 `AGENTS.md`、`docs/workflow.md` 与 `docs/handoff-template.md`，确立了 **「GPT 负责工程实现 ↔ Gemini 4 负责独立审核，全程通过 `docs/handoffs/NNN-*.md` 交接文档流转」** 的双轨闭环规范，并将历史阶段 `001`、`002` 归档为 `accepted`，将 `003` 裁决为 `changes_requested`。

## 3. 产物位置

- 代码：未修改现有业务与工具代码（严格遵守 `AGENTS.md` Gemini 禁写业务代码与 EDA 工程的红线）
- 配置：未修改（待 `005` 由 GPT 按第 7 节清单统一修订）
- 文档：`AGENTS.md`、`docs/workflow.md`、`docs/handoff-template.md`、`docs/handoffs/004-gemini-boundary-and-completeness-audit.md`（及 `001`–`003` 状态同步更新）
- 测试数据或生成物：`artifacts/eda_boundary_probe/gemini-audit-20261206/audit-evidence.json`、`artifacts/eda_boundary_probe/gemini-audit-20261206/sha256-manifest.json`
- 视觉审查渲染图：本阶段无新增 EDA 图元；已在第 7 节要求 GPT 在 `005` 中补齐原理图/PCB PNG 自动导出供下一轮视觉审查

## 4. 已执行验证

| 命令/检查 | 结果 | 证据或输出位置 |
|---|---|---|
| `powershell.exe` 版本与 `pwsh` PATH 检查 | 发现断层（PS `5.1.26100.10068`，PATH 无 `pwsh.exe`） | `audit-evidence.json` |
| PS 5.1 `ProcessStartInfo.ArgumentList` / `Path::GetRelativePath` 存在性检查 | 失败（均为 `False`，PS 5.1 直接运行 `preflight.ps1` / `collect-manifest.ps1` 会崩溃） | `audit-evidence.json`、`tools/eda_boundary/preflight.ps1:133`、`collect-manifest.ps1:53` |
| `python -m compileall -q wish2care tests` | 通过（exit `0`） | Python `3.12.10` 实测通过 |
| `python -m pytest -q` | 失败（本机未安装 `pytest`，`test_model_router.py` 无法直接运行） | `tests/test_model_router.py:1` |
| `wish2care.cli plan` 跑 `night_care.json` 与 `high_risk_request.json`（沙箱输出） | 通过（分别返回 `0` 与阻断码 `2`） | 沙箱验证通过，仓库零污染 |
| `E:\lceda-pro\lceda-pro.exe doctor` / `mode query` / `session list` | 通过（`4.1.126`、`connected:true`、`mode:OFFLINE`） | `audit-evidence.json` |
| Bridge `127.0.0.1:49620` `/health`、`/eda-windows` 与只读 `/execute` | 通过（2 个窗口在线，当前激活窗口 `project:null`） | `audit-evidence.json` |
| Bridge 只读验证 `getSystemLibraryUuid()` + `lib_Device.search()`（`OFFLINE` 模式） | 通过（返回系统库 `0819f05c4eef4c71ace90d822a990e87` 及候选器件含 C 编号与基础/扩展库属性） | `audit-evidence.json` |
| `4.1.126` `doc api --search` 扫描连线/同步/DRC/Gerber/截图 API | 通过（18 个后续必需接口均存在；同时复现未设 UTF-8 编码时中文吞引号问题） | `audit-evidence.json` |

## 5. 仍需审核的内容

### 5.1 用户已拍板确认的决策（GPT 下一阶段可直接按此执行，无需重复追问）

1. **阶段分工与正式工程禁令**：暂不创建或修改正式 `CareNode-Mini` 工程；由 **GPT（Codex）** 接手完成工具链缺陷修复、模型适配底座升级与 `eda_adapter/` 临时探针闭环，完成后交由 **Gemini 4** 进行独立复审及数据手册/PNG 视觉审查。
2. **器件检索与客户端运行模式**：保持当前 **`OFFLINE` 离线模式**；在 `wish2care/catalog.py` 中固化精确立创商城 `lcsc_id`（C 编号，通过 `getByLcscIds` 精确绑定），配合实测可用的 `lib_Device.search()` 辅助发现，并经数据手册复核参数。
3. **多模型兼容性加分架构**：在严格保留角色读写权限隔离（Gemini 审查角色禁写 EDA、GPT `eda_agent` 写入须过确定性 Guard）的前提下，将 `wish2care/providers/` 升级为 **OpenAI-Compatible 通用多厂商适配底座 + 原生适配接口**，支持后续用同一组标准测试样例实测验证 **10+ 家国内外主流大模型厂商**，争取赛事兼容性满分加分。

### 5.2 下一阶段（`005`）完成后需交回审核的事项

- `tools/eda_boundary/*.ps1` 在本机默认 `powershell.exe`（5.1）下是否零报错跑通并消除中文乱码/吞引号；
- `catalog.py` 中新增的精确 LCSC C 编号、封装与电气额定值是否与官方数据手册一致（由 Gemini 4 `datasheet_reviewer` 复核）；
- 临时探针工程副本生成的非空电路原理图 PNG、PCB PNG、正负例 ERC/DRC 结果与制造文件是否真实一致（由 Gemini 4 `pcb_visual_reviewer` 复核）。

## 6. 已知问题与风险

### 6.1 P0 工具链缺陷与文档误判（必须优先修复）

1. **Windows PowerShell 5.1 不兼容**：
   - `tools/eda_boundary/preflight.ps1`（第 133、144 行）与 `run-readonly-probe.ps1`（第 83、91 行）使用了 `.NET Core` 专属的 `$startInfo.ArgumentList.Add(...)` 与 `$process.Kill($true)`；
   - `tools/eda_boundary/collect-manifest.ps1`（第 53 行）使用了 `[System.IO.Path]::GetRelativePath(...)`；
   - 本机默认 `powershell.exe` 为 5.1 且 PATH 无 `pwsh.exe`，大众评审或用户直接执行脚本会立即失败。
2. **子进程标准输出未指定 UTF-8 编码导致 JSON 损坏**：
   - `preflight.ps1` 与 `run-readonly-probe.ps1` 中 `ProcessStartInfo` 未设置 `StandardOutputEncoding = [System.Text.Encoding]::UTF8` 与 `StandardErrorEncoding = [System.Text.Encoding]::UTF8`。在中文 Windows（CP936）下，`lceda-pro.exe` 输出的 UTF-8 中文尾字节会吞掉相邻闭合双引号 `"`，导致 `ConvertFrom-Json` 随机解析失败。
3. **离线器件搜索边界结论需修正 + 模糊搜索首条偏移风险**：
   - `003`、`tools/eda_boundary/README.md` 及 `C:\Users\17746\.agents\skills\wish2care-eda-boundary\` 误将 `batchSearchDevices` 报错推广为“离线无法自动搜索”。实测 `lib_Device.search(keyword)` 在 `OFFLINE` 下可用，但搜 `"ESP32-S3-WROOM-1"` 首条返回 `ESP32-WROOM-32 (C82899)`，因此严禁直接盲选 `search()[0]` 下单或画板，必须由 `catalog.py` 精确 `lcsc_id` + `getByLcscIds()` 兜底。

### 6.2 P1 代码断层、安全细节与工程卫生问题

1. **`model_router.py` 未读取 `config/model-routing.yaml`**：`wish2care/model_router.py` 硬编码了 `_ROLE_DEFAULTS`，导致配置文件修改无效；且 `wish2care/providers/` 仍是空壳（0 家真实模型可运行，尚不满足赛事 AI Agent 赛道“必须接入模型并至少实测验证一家厂商”的硬门槛）。
2. **`planner.py` 忽略增量改版 `revision_of` 与锁定约束对比**：`tests/cases/add_water_sensor.json` 含 `"revision_of": "night_care"`，但 `wish2care/planner.py` 未加载基线对比，无法输出增量变更 Diff，也未拦截篡改基线 `locked` 约束的违规输入。
3. **单元测试运行器依赖断层**：本机无 `pytest`，`tests/test_model_router.py` 因顶层 `import pytest` 无法通过标准库 `python -m unittest` 运行。
4. **Bridge 安全与连接状态检查不足**：`C:\Users\17746\.agents\skills\easyeda-api\scripts\bridge-server.mjs` 设置了 `Access-Control-Allow-Origin: *` 且无 `Origin` 头白名单检查，存在浏览器网页跨站请求本地端口执行代码的风险；且 `/eda-windows/select` 未校验目标窗口 `ws.readyState === 1`。
5. **`.gitignore` 与 `README.md` 滞后**：`.gitignore` 未忽略 `artifacts/eda_boundary_probe/preflight-20*` 及 `readonly-rerun-20*` 动态时间戳目录；`README.md` 仍写“尚未接入嘉立创 EDA CLI”、缺少赛事强制要求的 `#嘉立创EDA AI生态热身赛` 话题标签与中文「目标验收表」。

### 6.3 EDA 自动化制板完备性缺口（当前仅完成约 35%）

`eda_adapter/` 目前仅有占位 `README.md`，尚无 Python 实现，且以下 6 个正式制板必需环节尚未在探针工程中实测验证：
- M1：多器件原理图导线连接（`SCH_SourcePrimitiveWire` / `SCH_PrimitiveWire`）与电源/网络旗标（`addNetFlag`，注意官方备注旗标/端口需补齐零长度锚点导线才生效，且新建器件需先 `save()` 才有稳定 `UniqueId`）；
- M2：原理图向关联 PCB 同步变更（`PCB_Document.importChanges`）及增量同步不破坏既有锁定布局；
- M3：PCB 板框绘制、器件摆放、走线/铺铜及基于 `PCB_Document.beginCommandGroup` / `rollbackCommandGroup` 的失败回滚；
- M4：非空工程的 ERC（`SCH_Drc`）与 DRC（`PCB_Drc.check`）正例通过 + 故意违例负例拦截验证；
- M5：Gerber（`getGerberFile`）、贴片坐标（`getPickAndPlaceFile`）、BOM（`getBomFile`）全套制造文件导出；
- M6：原理图/PCB 图像渲染导出（`SCH_Document.renderRegion` / `SCH_ManufactureData.getPngFile` / `DMT_EditorControl.getCurrentRenderedAreaImage`），以支撑 Gemini 4 `pcb_visual_reviewer` 视觉审查闭环。

## 7. 下一步接手清单

请 **Codex / GPT** 创建 `docs/handoffs/005-toolchain-hardening-and-eda-adapter.md`（或分 `005` 工具与路由加固、`006` `eda_adapter` 非空探针闭环两步推进），按以下清单逐项落实并保留连续清晰的 Git Commit：

1. **修复边界脚本并兼容 Windows PowerShell 5.1**：
   - 改造 `preflight.ps1`、`run-readonly-probe.ps1`、`collect-manifest.ps1`，移除对 `ArgumentList`、`Kill(bool)`、`Path::GetRelativePath` 的硬依赖，补齐 `ProcessStartInfo` 的 UTF-8 标准输出/错误编码，确保在 `powershell.exe`（5.1）下完整复跑通过；
   - 更新 `.gitignore` 排除临时时间戳探针目录（保留命名固定的基准回归证据目录）。
2. **修正离线库文档、加固 Bridge 并升级精确 `catalog.py`**：
   - 更新 `tools/eda_boundary/README.md` 与 `C:\Users\17746\.agents\skills\wish2care-eda-boundary\` 关于 `OFFLINE` 模式下 `lib_Device.search()` 可用但须防首条偏移的边界说明；
   - 在 `bridge-server.mjs` 增加本地 `Origin` 安全检查与 `/eda-windows/select` 的 `readyState === 1` 校验，更新 `tools/eda_boundary/bridge-patch.md`；
   - 在 `wish2care/catalog.py` 中为 `CareNode-Mini` 低压基础器件补齐精确 `lcsc_id`、封装名、额定电压/电流与嘉立创 SMT 基础库/扩展库分类。
3. **补齐 `planner.py` 增量锁定校验与 `unittest` 零依赖测试**：
   - 在 `wish2care/planner.py` 支持解析 `revision_of`（加载基线方案对比，输出新增/变更组件 Diff，若基线 `locked` 约束被篡改则标记 `error` 阻断并回退）；
   - 改造 `tests/` 使其在无 `pytest` 时直接运行 `python -m unittest discover -s tests -v` 也能 100% 执行并通过全部断言（同时保持 GitHub Actions `pytest` 兼容）。
4. **升级 `model_router.py` 与 OpenAI-Compatible 多厂商适配层 + 赛事文档合规**：
   - 让 `wish2care/model_router.py` 真正解析 `config/model-routing.yaml`；
   - 在保留角色权限护栏（`check_action`）的前提下，在 `wish2care/providers/` 实现标准库 HTTP 驱动的 `OpenAICompatibleProvider` 及标准运行记录归档器（记录厂商、模型名及版本、输入样例、运行命令、耗时与摘要，严禁记录密钥），提供 CLI 子命令便于使用同一测试集验证 10+ 家模型厂商；
   - 更新 `README.md` 与 `acceptance.yaml`：补充赛事必填话题 `#嘉立创EDA AI生态热身赛`、真实进度说明与中文「目标验收表」初稿。
5. **实现 `eda_adapter/` Python 包并在临时探针副本跑通非空最小电路闭环**：
   - 在 `eda_adapter/` 封装 CLI + Bridge 调用、会话/窗口选择、文档激活、双等待屏障（`waitForPersistReady` / `waitForAllDocsConsistent`）及 `CommandGroup` 回滚；
   - **仅在临时探针工程副本中**（严禁触碰正式 `CareNode-Mini`）完成最小低压电路（如 Type-C 5V 输入 + 3.3V 稳压 + 状态指示灯）端到端验证：放置真实 C 编号器件 -> 导线与 `GND`/`3V3`/`VBUS` 网络旗标连线 -> `importChanges` 同步 PCB -> 绘制 `60x40mm` 板框与基础连线 -> 运行非空 ERC/DRC（含 1 个零违例正例 + 1 个故意违例拦截负例）-> 导出 BOM/网表/Gerber/PickAndPlace 及原理图/PCB PNG 预览图；
   - 将产物路径、SHA-256 清单与待审查项写入 `005` 交接文档并置状态为 `review`，交回 Gemini 4 执行数据手册与 PNG 视觉复审。

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`Gemini 4`
- 审核裁决：`changes_requested`
- 核验摘要：`001`–`002` 骨架与 CLI 探测归档通过（`accepted`）；`003` 双通道链路跑通但存在 PowerShell 5.1 崩溃、UTF-8 编码吞引号及离线检索边界误判 3 项 P0 问题，且距离真实制板闭环与赛事多模型要求仍有明显缺口。现签发本审查单移交 GPT（Codex）执行 `005` 工程修复与适配开发，完成后须提交 `005-*.md`（状态 `review`）交回 Gemini 4 复审。

## 9. 阶段完成判定

- [x] 代码/文档已完成真实 Git 提交且工作区干净（`git status` 无残留）；
- [x] 验证命令在本机默认环境（含 Windows PowerShell 5.1）可复现；
- [x] 未把 API Key、口令或家庭敏感数据提交到仓库；
- [x] 交接对象明确知道当前状态、已定决策与下一步验收标准；
- [x] 最终回复已引用本交接文档路径，并说明“当前工作完成，等待审核/由下一阶段接手”。
