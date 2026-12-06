# EasyEDA 工程边界工具

本目录记录当前设备上中国版嘉立创EDA（英文产品名为 EasyEDA）的 CLI/API 能力边界，并提供不修改正式项目的只读复测入口。

## 固定环境

- 客户端：`E:\lceda-pro\lceda-pro.exe`
- 版本：嘉立创EDA 4.1.126（构建 `4.1.126.e878aa07`）
- 当前模式：`OFFLINE`
- 临时测试工程：`C:\Users\17746\Documents\LCEDA-Pro\projects\Wish2Care CLI Probe 20261206`
- 测试工程 UUID：`aa25600712b76c9ba07f7151428bdafe82cfd10ee3cc04711a46aeebedc6214d`
- 证据目录：`artifacts/eda_boundary_probe/`

PowerShell 直接捕获该 GUI 子系统程序的标准输出会得到空结果。运行脚本使用 `Start-Process -Wait -RedirectStandardOutput`，并且所有命令都通过绝对路径调用 4.1.126。当前 `PATH` 中的 `E:\Programs\lceda-pro\lceda-pro.exe` 是 3.2.214，不能作为本阶段的验证客户端。

## 运行只读探针

```powershell
.\tools\eda_boundary\run-readonly-probe.ps1
```

默认输出到 `artifacts/eda_boundary_probe/readonly-rerun-<时间戳>/`。可以显式指定客户端和输出目录：

```powershell
.\tools\eda_boundary\run-readonly-probe.ps1 `
  -CliPath 'E:\lceda-pro\lceda-pro.exe' `
  -OutputDir 'artifacts/eda_boundary_probe/readonly-rerun-manual'
```

脚本只执行帮助、诊断、模式查询、会话列表、API/格式文档搜索和格式验证。它不会打开、写入、保存或删除 EDA 工程，也不会关闭用户会话。

只读探针默认把每个命令的 stdout/stderr、解析结果、`summary.json`、`summary.md`、`transcript.json` 和 SHA-256 清单写入输出目录。使用 `-FailOnCheck` 可让格式文件缺失、顶层 envelope 错误或 `value.ok` 不符合预期时返回退出码 1；不加该参数时仍会完整记录结果，方便离线诊断。

## 开工前统一检查

正式设计前运行统一 preflight：

```powershell
.\tools\eda_boundary\preflight.ps1 -RequireWindow
```

它会在 `artifacts/eda_boundary_probe/preflight-<时间戳>/` 保存 CLI transcript、Bridge 状态、窗口选择、环境探针、工程路径、客户端 SHA-256 和证据清单。默认使用当前 active 窗口；多窗口时可显式指定：

```powershell
.\tools\eda_boundary\preflight.ps1 `
  -RequireWindow `
  -WindowId '窗口UUID' `
  -ExpectedProjectPath '目标工程路径'
```

`-RequireWindow` 会把无连接窗口转为失败。未指定时，工具只报告 warning，便于先检查 CLI 和 Bridge 服务。

常用参数：

| 参数 | 用途 |
|---|---|
| `-RequireWindow` | 要求至少有一个已连接的 EDA 窗口；适合正式设计前检查 |
| `-WindowId <UUID>` | 在多窗口环境中显式选择窗口，并验证选择响应 |
| `-RequireProject` | 要求选中窗口已经打开工程 |
| `-ExpectedProjectName <名称>` | 校验当前工程的 `friendlyName`；比路径更适合 Bridge 场景 |
| `-ExpectedProjectPath <路径>` | 在 API 返回工程路径时做严格路径校验 |
| `-NoStartBridge` | 只复用已有 Bridge；不自动启动新进程 |
| `-OutputDir <目录>` | 把本次证据写入 `artifacts/eda_boundary_probe/` 下的指定目录 |

每次运行都会生成 `summary.json`、可直接阅读的 `summary.md`、完整 `transcript.json`、CLI 标准输出/错误和 `sha256-manifest.json`。检查状态有四种：`pass`、`warn`、`skip`、`fail`；只有 `fail` 会让脚本返回退出码 1。没有打开工程时，普通 preflight 会显示 `skip` 和提示；正式设计建议加 `-RequireProject`。

示例：

```powershell
# 只检查客户端和已有 Bridge，不启动新 Bridge
.\tools\eda_boundary\preflight.ps1 -NoStartBridge

# 正式设计前的强检查；当前窗口应已打开 CareNode-Mini
.\tools\eda_boundary\preflight.ps1 `
  -RequireWindow `
  -RequireProject `
  -ExpectedProjectName 'CareNode-Mini'
```

该命令只读取 CLI/Bridge 状态和当前工程，不创建、修改、保存或删除 EDA 工程；它不能替代 ERC/DRC、功耗、热、绝缘和制造审核。

启动技能 Bridge：

```powershell
.\tools\eda_boundary\start-bridge.ps1
```

技能 Bridge 与 CLI 是独立链路。CLI `doctor` 成功不等于 `/health` 已连接扩展，`/health` 有服务也不等于已经有 EDA 窗口。适配技能的审计结果见 `artifacts/eda_boundary_probe/skill-adapter-audit.json`。

生成复跑证据后，可以用下面的命令为每个文件和客户端生成 SHA-256 清单：

```powershell
.\tools\eda_boundary\collect-manifest.ps1 `
  -EvidenceDir 'artifacts/eda_boundary_probe/readonly-rerun-validation'
```

## 边界矩阵

| 层级 | 已验证能力 | 当前结论 | 证据 |
|---|---|---|---|
| CLI | `--help`、`doctor`、`mode query`、headless `open`、`session list/close` | 4.1.126 可用，必须检查 JSON envelope | `commands.md`、只读复测目录 |
| 文档发现 | `doc api`、`doc format`、精确签名查询 | 可发现当前版本签名，不能沿用旧示例 | `DMT_*.json`、`SCH_*.json`、`PCB_*.json` |
| 工程树 | Project、Board、Schematic、Page、PCB、Panel 的读取 | 可读 | `current-project-tree.json` |
| 文档生命周期 | 创建、打开、就绪等待、删除 | standalone 文档可用；Board 删除可能留下关联游离文档 | `create-delete-docs.json`、`cleanup-orphans.json` |
| 原理图 Source | 放置器件、读取器件和引脚几何、删除、落盘等待 | 可用；写入后要区分磁盘落盘和画布一致性 | `source-write-remove.json`、`SCH_Source*.json` |
| PCB 基础图元 | 通孔创建、读取、保存、删除 | 可用；真实元件、焊盘、网络、走线仍未验证 | `pcb-write-save-remove.json` |
| 检查与导出 | 空白 DRC、BOM、网表 | 接口可用，空白通过不代表非空设计正确 | `document-and-checks.json`、`SCH_Manufacture_*.json`、`PCB_Manufacture_*.json` |
| 格式校验 | 有效 `.esch2/.epcb2` 与非法输入 | 结构级校验可用；顶层 `ok=true` 时仍需查看 `value.ok` | `validate-*.json` |
| 离线器件库 | 已知 C 编号查询 | `getByLcscIds` 可用 | `device-by-lcsc.json` |
| 离线器件搜索 | `batchSearchDevices`、`lib_Device.search()`、库列表 | 当前离线模式下批量搜索和库列表可能不可用，但 `lib_Device.search(keyword)` 可返回候选；搜索结果不能按首条直接选型 | `LIB_Device_batchSearch.json`、`LIB_Device_search.json`、`libraries-list.json` |
| 文件系统 | 项目路径、目录遍历、读取和保存 | 受项目路径白名单约束 | `library-and-files.json`、`SYS_FileSystem_paths.json` |

## 明确的使用边界

### 必须先做的状态检查

1. 确认 `dmt_Project.getCurrentProjectInfo()` 返回目标工程。
2. 用 `dmt_EditorControl.openDocument()` 打开目标页，并等待 `waitForDocumentReady()`。
3. 用 `dmt_SelectControl.getCurrentDocumentInfo()` 确认当前文档类型与 API 域一致。
4. Source 写入后需要 `waitForPersistReady()` 才能依赖磁盘文件，依赖网表、DRC 或画布时还要等待 `waitForAllDocsConsistent()`。

### 当前已发现的限制

- `createBoard()` 创建的关联 Schematic/PCB 不一定随 `deleteBoard()` 级联删除。必须记录关联 UUID，删除 Board 后回读工程树并显式清理残留。
- 全离线模式下 `batchSearchDevices()` 可能返回 `UNSUPPORTED`，`getAllLibrariesList()` 可能为空。`lib_Device.search(keyword)` 仍可用于发现候选，但会发生型号偏移，例如搜索 `ESP32-S3-WROOM-1` 的首条结果可能是 `ESP32-WROOM-32 (C82899)`。生产绑定必须使用经过复核的精确 C 编号调用 `getByLcscIds()`，并校验名称、封装和库分类，禁止直接使用 `search()[0]`。
- `format validate` 只做结构、字段和引用检查，不能代替 ERC、DRC、功耗、热、绝缘和制造审核。
- 当前验证只覆盖空白工程和简单图元，尚未证明真实多器件网络、原理图到 PCB 同步、Gerber、坐标、STEP、在线库存价格或模型 MCP 调用可用。
- `PATH` 中仍可见 3.2.214 旧客户端。复测必须显式指定 `E:\lceda-pro\lceda-pro.exe`，不要混用两个版本的 bridge 或文档。

## 安全和回滚边界

- 工具不自动接入燃气阀、市电开关、门锁、自动给药等执行器。
- 尚未通过独立安全评审、器件级验证和人工批准的高风险动作必须被上层 Agent 阻止。
- 正式工程生成前，应在副本中完成写入、落盘等待、重开、网表/BOM/DRC/渲染图回读和前后差异检查。
- 一次成功的 API 返回只表示调用被接受。必须保存原始 JSON、检查文件存在性，并验证对象数量、网络和检查结果。

## 下一阶段前置条件

正式 EDA 工程开始前要完成用户审核，并新建 `docs/handoffs/004-eda-design-contract.md`。首个正式目标应限制为低风险的电源/传感器子板，继续保留当前临时工程作为回归夹具。
