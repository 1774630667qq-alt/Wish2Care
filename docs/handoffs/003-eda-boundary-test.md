# 003 EDA 工具工程边界验证交接

- 文档编号：`003`
- 阶段名称：EDA 工具工程边界验证
- 状态：`changes_requested`（基础双通道已核实，PS 5.1 兼容、UTF-8 编码及离线检索结论待按 `004` 修复）
- 创建时间：`2026-12-06 12:00 Asia/Shanghai`
- 最后更新：`2026-12-06 17:24 Asia/Shanghai`
- 当前负责人：Codex（项目主控）
- 下一阶段接手者/Agent：Gemini 4（已完成独立审查，见 `docs/handoffs/004-gemini-boundary-and-completeness-audit.md`）-> Codex / GPT（执行 `005` 修复与适配）
- 关联 Commit / PR：`3bb2d9b`、`3ebde76`（本次工具优化及交接更新；基础边界验证 `2be4ba0`；已推送 `origin/main`）

## 1. 本阶段目标

详尽确认当前中国版嘉立创EDA 4.1.126 CLI/API 的工程边界：哪些能力可调用、哪些能力需要打开文档、哪些能力只能查询、哪些写入和制造操作尚未验证。

本阶段只使用独立临时工程，不打开或修改 `E:\Wish2Care` 中的正式项目，不生成正式 CareNode-Mini 设计。

工程边界定义和只读复测入口已同步放入 `tools/eda_boundary/`，后续 Agent 先阅读该目录的 README，再执行复测。

## 2. 已完成工作

- CLI、doctor、离线模式和 headless 会话验证通过；
- API 文档查询和精确签名发现通过；
- 工程树、Board、原理图、图页、PCB、Panel 读取通过；
- standalone 原理图/PCB 创建、读取、打开、就绪等待、删除通过；
- `createBoard` 验证通过，并发现删除 Board 不会自动删除其关联游离文档；残留已清理；
- 空白原理图/PCB DRC、BOM、网表出口通过；
- Source API 放置器件、读取器件/引脚几何、删除和落盘等待通过；
- PCB 通孔创建、读取、保存、删除通过；
- `.esch2`、`.epcb2` 格式校验和非法输入报错路径通过；
- 离线库与文件系统边界已记录；
- 在仓库内新增 `tools/eda_boundary/README.md` 和 `run-readonly-probe.ps1`，固化版本、只读命令、通过判定和已知限制；
- 使用绝对路径 `E:\lceda-pro\lceda-pro.exe` 完成只读复跑，结果保存到 `artifacts/eda_boundary_probe/readonly-rerun-validation/`；
- 审计已安装的 `easyeda-api` 技能包，并新增通过 `skill-creator` 校验的 `wish2care-eda-boundary` 适配包；
- 验证 CLI 与技能 Bridge 是两条独立链路，并记录 `health`、窗口发现、环境探针、无窗口执行错误和安全边界；
- 发现并修复上游 Bridge 多窗口选择分支的未定义变量，修复后选择窗口和只读 `/execute` 探针均通过；
- 正式项目未被修改。
- 将 CLI、Bridge、窗口、工程和证据哈希检查收敛到 `tools/eda_boundary/preflight.ps1`；增加了安全的参数传递、超时记录、可选强检查、窗口显式选择、工程名校验和 Markdown 摘要。
- `collect-manifest.ps1` 改为使用仓库相对根目录、递归哈希、Git 状态和可选客户端路径，不再依赖固定证据目录之外的硬编码调用。

## 3. 关键工程边界

### 3.1 Board 删除不是级联删除

`createBoard()` 会创建 Board、关联 Schematic 和 PCB。`deleteBoard()` 删除 Board 后，4.1.126 仍可能留下游离 Schematic/PCB。后续 Agent 必须记录关联 UUID，并在删除 Board 后显式回读和清理残留文档。

### 3.2 离线库搜索不是完整可用

全离线模式下 `batchSearchDevices()` 返回 `UNSUPPORTED`，`getAllLibrariesList()` 返回空列表；已知 LCSC C 编号的 `getByLcscIds()` 可以工作。因此自动选型需要本地器件快照、已知 C 编号或切换到半离线/在线模式后再设计。

### 3.3 Source 写入有两条等待链

Source 写入返回成功只代表进入队列。依赖磁盘时使用 `waitForPersistReady`；依赖画布、网表或 DRC 时使用 `waitForAllDocsConsistent`。两者不能混用。

### 3.4 文档 API 有打开和激活前置条件

图元遍历、网表、DRC 和部分导出必须先 `openDocument`，然后 `waitForDocumentReady`，并确认 `getCurrentDocumentInfo` 的文档类型。

## 4. 产物位置

- 原始 JSON 和命令记录：`artifacts/eda_boundary_probe/`
- 复测工具和边界定义：`tools/eda_boundary/`
- 命令清单：`artifacts/eda_boundary_probe/commands.md`
- 测试工程：`C:\Users\17746\Documents\LCEDA-Pro\projects\Wish2Care CLI Probe 20261206`
- 本文档：`docs/handoffs/003-eda-boundary-test.md`

## 5. 已执行验证

| 分层 | 结果 | 证据 |
|---|---|---|
| CLI / doctor / mode / session | 通过 | `open-probe.json`、命令输出 |
| API 文档发现 | 通过 | `DMT_*`、`SCH_*`、`PCB_*`、`LIB_*` 查询 JSON |
| 工程树读取 | 通过 | `current-project-tree.json` |
| 原理图/PCB创建删除 | 通过 | `create-delete-docs.json`、`cleanup-orphans.json` |
| 文档打开与就绪 | 通过 | `document-and-checks.json` |
| DRC/BOM/网表 | 通过 | `document-and-checks.json` |
| Source 器件写入/删除 | 通过 | `source-write-remove.json` |
| PCB 通孔写入/保存/删除 | 通过 | `pcb-write-save-remove.json` |
| 格式校验 | 通过 | `validate-schematic.json`、`validate-pcb.json`、`validate-invalid.json` |
| 离线库/文件系统 | 部分可用，边界明确 | `library-and-files.json` |
| 只读 CLI 复跑 | 通过 | `readonly-rerun-validation/summary.json`、`readonly-rerun-validation/sha256-manifest.json`、`tools/eda_boundary/run-readonly-probe.ps1` |
| 技能包适配与 Bridge 审计 | 通过/有边界 | `skill-adapter-audit.json`、`tools/eda_boundary/start-bridge.ps1` |
| Bridge 多窗口选择回归 | 通过 | `tools/eda_boundary/bridge-patch.md`、`skill-adapter-audit.json` |
| 统一 preflight 成功路径 | 通过 | `artifacts/eda_boundary_probe/preflight-final-validation/summary.json`、`summary.md`、`sha256-manifest.json` |
| preflight 显式窗口选择 | 通过 | `artifacts/eda_boundary_probe/preflight-window-selection-test/bridge-selection.json` |
| preflight 错误窗口阻断 | 按预期失败 | `artifacts/eda_boundary_probe/preflight-invalid-window-test/summary.json` |
| preflight `-RequireProject` 阻断 | 按预期失败 | `artifacts/eda_boundary_probe/preflight-require-project-test/summary.json` |
| PowerShell 语法解析 | 通过 | `preflight.ps1`、`collect-manifest.ps1`、`start-bridge.ps1` |
| Python 编译和核心 CLI/路由冒烟 | 通过 | `python -m compileall -q wish2care tests`、案例输出目录 |
| 只读探针重构与 `value.ok` 判定 | 通过 | `artifacts/eda_boundary_probe/readonly-rerun-preflight-validation/summary.json`、`transcript.json`、`sha256-manifest.json` |
| Python pytest 完整套件 | 未执行 | 当前 Python 3.11/3.12 均未安装 `pytest` |

## 6. 仍需审核的内容

- 是否保留当前 `OFFLINE` 模式作为正式开发模式；
- 正式项目是否使用本地器件快照，或允许切换半离线/在线获取元件数据；
- 是否允许下一阶段创建正式工程；
- 正式工程的存储目录、Git 同步方式和工程清理策略。

## 7. 已知问题与风险

- 测试工程保留为边界验证夹具，不是正式设计；
- 当前空白工程 DRC 通过不能代表非空设计正确；
- CAD API 文档中仍有 beta 接口，必须按当前客户端 `doc api` 重新查询签名；
- `format validate` 对生成文件只报告结构级结果，不能替代 ERC/DRC 或制造审核；
- 当前未验证在线服务、云端库存、价格、Gerber/STEP 和模型 MCP。
- `preflight.ps1` 的工程路径校验依赖 Bridge 返回路径；当前客户端的 Bridge 工程信息可能只有名称/UUID，因此正式设计更推荐 `-ExpectedProjectName`，并同时使用 `-RequireProject`。
- `PATH` 当前仍可能解析到 `E:\Programs\lceda-pro\lceda-pro.exe` 3.2.214。该版本不属于本阶段验证对象，复测必须使用 `E:\lceda-pro\lceda-pro.exe`。

## 8. 下一步接手清单

1. 用户审核这份边界报告；
2. 暂不启动正式项目，保留临时测试工程作为回归夹具；
3. 如果开始 EDA 工程生成，先创建 `004-eda-design-contract.md`；
4. 正式工程首个目标应限制为低风险电源/传感器子板；
5. 将 Board、Schematic、PCB 的 UUID 和清理动作纳入 Agent 事务日志。
6. 后续任何边界扩展都应先在 `tools/eda_boundary/` 增加可复现入口，再更新本交接文档和证据矩阵。
7. 正式设计前运行 `preflight.ps1 -RequireWindow -RequireProject -ExpectedProjectName <名称>`，保存本次 `summary.md` 和 `sha256-manifest.json`。

## 9. 阶段完成判定

- [x] 所有测试分层都有结果；
- [x] 证据 JSON 已保存；
- [x] 正式项目未被修改；
- [x] 未提交 API Key 或敏感数据；
- [x] 工程残留已清理；
- [x] 用户知道哪些能力已经验证、哪些仍未验证；
- [x] 用户审核并决定是否开始正式 EDA 工程生成（已由 Gemini 4 审查并经用户拍板：暂不创建正式 CareNode-Mini 工程，先按 `004-gemini-boundary-and-completeness-audit.md` 完成工具链修复与 `eda_adapter` 探针闭环）。

## 10. 独立审核结论（Gemini 4）

- 审核人：`Gemini 4`
- 审核裁决：`changes_requested`
- 核验摘要：嘉立创EDA `4.1.126` CLI 与 Bridge 双通道连通性核实无误，但实机复测发现 `tools/eda_boundary/*.ps1` 在本机默认 Windows PowerShell 5.1 下崩溃、子进程未设 UTF-8 编码存在吞引号解析风险，且 `OFFLINE` 模式下 `lib_Device.search()` 实际可用（原结论误判）。请按 `docs/handoffs/004-gemini-boundary-and-completeness-audit.md` 第 7 节清单在 `005` 中完成修复与 `eda_adapter` 探针闭环后重新提审。
