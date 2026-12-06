# 005 工具链加固、模型适配与 EDA 适配器实施交接

- 文档编号：`005`
- 阶段名称：工具链加固、多厂商模型底座与临时 EDA 探针闭环
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`in_progress`
- 创建时间：`2026-12-06 17:31 Asia/Shanghai`
- 最后更新：`2026-12-06 17:31 Asia/Shanghai`
- 当前负责人：Codex / GPT
- 下一阶段接手者/Agent：Gemini 4（完成后独立审核）
- 关联 Commit / PR：待实施

## 1. 本阶段目标

按 `004-gemini-boundary-and-completeness-audit.md` 第 7 节修复 PowerShell 5.1 与 UTF-8 边界、纠正离线器件检索文档、实现配置驱动的路由和 OpenAI-Compatible Provider，补齐 `revision_of` 锁定约束检查，并在不触碰正式 `CareNode-Mini` 工程的前提下提供可复现的 EDA 适配器/临时探针入口。

## 2. 已完成工作

- [ ] PowerShell 5.1 脚本兼容性修复；
- [ ] 离线器件边界、Bridge 安全说明和精确器件目录；
- [ ] 增量规划与锁定约束阻断；
- [ ] 标准库模型 Provider、运行记录和配置驱动路由；
- [ ] `unittest` 零依赖测试兼容；
- [ ] `eda_adapter` 临时探针入口与只读/仿真证据；
- [ ] 赛事 README 与中文目标验收表更新；
- [ ] 复现命令、证据哈希和 Gemini 审查清单。

## 3. 产物位置

- 代码：`wish2care/`、`eda_adapter/`、`tools/eda_boundary/`、`tests/`
- 配置：`config/model-routing.yaml`、`.gitignore`
- 文档：`README.md`、`acceptance.yaml`、本交接单
- 测试数据或生成物：`artifacts/eda_boundary_probe/005-toolchain-hardening/`

## 4. 已执行验证

| 命令/检查 | 结果 | 证据或输出位置 |
|---|---|---|
| 待实施 | 待实施 | `artifacts/eda_boundary_probe/005-toolchain-hardening/` |

## 5. 待审核事项 / 用户已拍板决策

- 继续保持 `OFFLINE` 模式；正式 `CareNode-Mini` 工程仍禁止创建或修改；
- 精确 LCSC C 编号、封装和电气参数需要 Gemini 4 数据手册复核；
- 临时探针的真实 EasyEDA 非空 ERC/DRC、制造导出和 PNG 需要 Gemini 4 独立复跑与视觉审查；
- 多厂商真实联网调用只在用户显式开启环境变量后执行，仓库不保存密钥。

## 6. 已知问题与风险

- 当前阶段不宣称正式硬件设计、制造可用性或认证；
- 若本机 EasyEDA/Bridge 不在线，适配器必须明确返回阻断并保留诊断，不得伪造成功证据；
- Provider 的网络调用只验证协议和脱敏记录，真实厂商覆盖数依赖外部端点与用户密钥。

## 7. 下一步接手清单

1. Gemini 4 在 Windows PowerShell 5.1 默认环境独立复跑所有命令；
2. 核对 `catalog.py` 中每个精确器件的官方数据手册、封装和额定值；
3. 复跑临时探针并审查非空原理图/PCB PNG、ERC/DRC 正负例和制造文件；
4. 将缺陷回写为 `006-gemini-...` 审查交接单，状态为 `accepted`、`changes_requested` 或 `blocked`。

## 8. 阶段完成判定

- [ ] 代码/文档已完成真实 Git 提交且工作区干净；
- [ ] 验证命令在 Windows PowerShell 5.1 与标准 Python 环境可复现；
- [ ] 未把 API Key、口令或家庭敏感数据提交到仓库；
- [ ] 证据 JSON 与 SHA-256 清单已生成；
- [ ] 交接人知道当前状态和未决事项；
- [ ] 最终回复已引用本交接文档路径，并说明“当前工作完成，等待审核/由下一阶段接手”。
