# 002 嘉立创EDA CLI 可用性验证交接

- 文档编号：`002`
- 阶段名称：EDA 工程生成前置工具验证
- 状态：`accepted`（已由 `004-gemini-boundary-and-completeness-audit.md` 合并审查归档）
- 创建时间：`2026-12-06 11:20 Asia/Shanghai`
- 最后更新：`2026-12-06 11:20 Asia/Shanghai`
- 当前负责人：Codex（项目主控）
- 下一阶段接手者/Agent：EDA 工程生成 Agent
- 关联 Commit / PR：`83130cf`（CLI 可用性验证与测试证据）

## 1. 本阶段目标

确认新安装的中国版嘉立创EDA是否可用于比赛 CLI/API 工作；仅进行版本、连接、API、会话和临时工程探测，不创建正式硬件工程。

## 2. 已完成工作

- 确认新安装路径：`E:\lceda-pro\lceda-pro.exe`；
- 确认版本：嘉立创EDA（专业版）`4.1.126`；
- 确认 CLI 已内置，无需另装独立 CLI；
- `doctor` 返回 `connected:true`、`versionMatch:true`、`resultChannel:true`；
- `mode query` 返回 `OFFLINE`；
- `--help` 能识别 `open`、`invoke`、`session`、`doc api`、`format validate` 等比赛所需命令；
- `doc api --search createProject` 和 `DMT_Project.createProject` 查询成功；
- `open --headless true` 成功创建 CLI 会话；
- `invoke` 成功创建临时工程 `Wish2Care CLI Probe 20261206` 并读取工程信息；
- `functions` 显示 `run-api-gateway` 扩展已启用；
- 关闭了本次创建的 headless CLI 测试会话；
- 在新版本通过核心测试后，删除旧版本目录：
  - `E:\Programs\lceda-pro-3.2.166`
  - `E:\Programs\easyeda-pro`

## 3. 产物位置

- CLI 测试证据：`artifacts/eda_probe/`
- 新客户端：`E:\lceda-pro\lceda-pro.exe`
- 临时测试工程：`C:\Users\17746\Documents\LCEDA-Pro\projects\Wish2Care CLI Probe 20261206`
- 工具说明：`eda_adapter/README.md`

## 4. 已执行验证

| 命令/检查 | 结果 | 证据 |
|---|---|---|
| `E:\lceda-pro\lceda-pro.exe --help` | 通过 | CLI 返回 JLCEDA Pro 4.1.126 命令列表 |
| `E:\lceda-pro\lceda-pro.exe doctor` | 通过 | `connected:true`, `versionMatch:true` |
| `E:\lceda-pro\lceda-pro.exe mode query` | 通过 | `mode: OFFLINE` |
| `E:\lceda-pro\lceda-pro.exe doc api --search createProject` | 通过 | 找到 `DMT_Project.createProject` |
| `open --headless true` | 通过 | 返回 session id |
| `invoke` 创建/读取临时工程 | 通过 | `artifacts/eda_probe/create-project.json` |
| `functions` | 通过 | `run-api-gateway` 已启用 |
| 旧版本路径检查 | 通过 | 两个旧目录均不存在 |

## 5. 仍需审核的内容

- 是否保留当前 `OFFLINE` 模式作为比赛开发模式；
- 是否删除临时测试工程 `Wish2Care CLI Probe 20261206`；
- 正式工程是否放在 `E:\Wish2Care` 旁边的 EasyEDA 项目目录，还是使用客户端项目目录并与 Git 仓库同步；
- 是否开始下一阶段：创建低风险 CareNode-Mini 电源/传感器子板；
- 当前只验证了 CLI 和 API 通道，尚未创建正式原理图、PCB、BOM，也尚未运行 ERC/DRC。

## 6. 已知问题与风险

- 当前用户 GUI 会话仍在运行，不能由 Agent 强制关闭；
- `run-api-gateway` 已显示启用，但正式执行前仍需通过 `doctor`/`functions` 和实际 invoke 再验证桥接状态；
- 离线模式下云端元件库、价格和库存信息可能不完整，器件目录需要本地快照或人工确认；
- 删除旧目录后，如需回退只能重新安装旧版本；
- 临时测试工程不是正式设计，不能用于比赛提交。

## 7. 下一步接手清单

1. 用户审核本阶段结果和临时测试工程处理方式；
2. 在 `E:\lceda-pro` 的 4.1.126 客户端中确认目标项目目录；
3. 创建 `003-eda-adapter-design.md`；
4. 先生成低风险的 USB-C 5V → 3.3V 电源/状态灯小板；
5. 读取真实器件库和封装信息后，再进入原理图、PCB、BOM 和 ERC/DRC 验证。

## 8. 阶段完成判定

- [x] 新中国版客户端可执行；
- [x] CLI/API/会话/临时工程测试通过；
- [x] 旧版本已在新版本通过验证后移除；
- [x] 测试证据已保存到仓库；
- [x] 下一阶段清单已写明；
- [ ] 用户审核并决定是否开始正式 EDA 工程生成。

