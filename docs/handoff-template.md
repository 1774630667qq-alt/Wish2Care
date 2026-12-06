# 阶段交接文档模板（Gemini 4 规划/审核 ↔ GPT 工程实现通用）

- 文档编号：`NNN`
- 阶段名称：
- 交接类型：`engineering_implementation (GPT -> Gemini)` | `audit_and_stage_plan (Gemini -> GPT)` | `audit_and_long_horizon_plan (Gemini -> GPT)`
- 状态：`planned | in_progress | review | changes_requested | accepted | blocked`
- 创建时间：`YYYY-MM-DD HH:mm Asia/Shanghai`
- 最后更新：`YYYY-MM-DD HH:mm Asia/Shanghai`
- 当前负责人：`Codex / GPT（工程实现）` 或 `Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Gemini 4（独立审核与阶段规划）` 或 `Codex / GPT（工程实现）`
- 关联 Commit / PR：

## 1. 本阶段目标

用一两句话描述本阶段要交付或要核验的可量化结果，以及明确不触碰的边界（例如是否禁止修改正式 `CareNode-Mini` 工程）。

## 2. 已完成工作

- 

## 3. 产物位置

- 代码：
- 配置：
- 文档：
- 测试数据或生成物（含 JSON 证据与 SHA-256 清单）：
- 视觉审查渲染图（涉及原理图/PCB 变更时必填 PNG 路径）：

## 4. 已执行验证

| 命令/检查（须注明终端/环境，如 PS 5.1 / Python 3.12） | 结果 | 证据或输出位置 |
|---|---|---|
|  |  |  |

## 5. 待审核事项 / 用户已拍板决策

- 需要 Gemini 4 独立核验的技术点、数据手册参数或原理图/PCB 渲染图；
- 需要用户明确拍板的边界、预算、模式或里程碑事项（若已拍板则在此固化记录，避免后续 Agent 重复追问）。

## 6. 已知问题与风险

- 列出未覆盖范围、残余风险，或审核发现的 P0/P1 缺陷（须精确到文件路径、行号与复现条件）。

## 7. 下一阶段规划与接手清单

1. 若为 GPT 提审单：写明请 Gemini 4 独立复跑、核对数据手册与视觉审查的具体检查项；
2. 若为 Gemini 4 审核与规划单：写明宏观路线位置、下一工程阶段的子模块设计、器件/版图约束与可量化验收标准（供 GPT 直接按单实施）。

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`Gemini 4`（GPT 提审时填 `待审核`）
- 审核裁决：`pending | accepted | changes_requested | blocked`
- 核验摘要：说明独立复跑结果、数据手册/PNG 视觉审查结论及放行或打回依据。

## 9. 阶段完成判定

- [ ] 代码/文档已完成真实 Git 提交且工作区干净（`git status` 无残留）；
- [ ] 验证命令在本机默认环境（含 Windows PowerShell 5.1）可复现；
- [ ] 未把 API Key、口令或家庭敏感数据提交到仓库；
- [ ] 交接对象明确知道当前状态、已定决策与下一步验收标准；
- [ ] 最终回复已引用本交接文档路径，并说明“当前工作完成，等待审核/由下一阶段接手”。

