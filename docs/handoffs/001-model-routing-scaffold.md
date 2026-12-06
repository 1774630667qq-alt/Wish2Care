# 001 模型分工与 Agent 工作流骨架交接

- 文档编号：`001`
- 阶段名称：模型路由与 Agent 契约 / scaffold
- 状态：`accepted`（已由 `004-gemini-boundary-and-completeness-audit.md` 合并审查归档）
- 创建时间：`2026-12-06 00:00 Asia/Shanghai`
- 最后更新：`2026-12-06 00:00 Asia/Shanghai`
- 当前负责人：Codex（项目主控）
- 下一阶段接手者/Agent：需求与器件约束审核 Agent；审核通过后由 EDA 适配 Agent 接手
- 关联 Commit / PR：`f8a4d85`（模型路由与交接骨架）及本次交接文档提交

## 1. 本阶段目标

把 GPT 系列、Gemini 4 系列和确定性规则引擎的分工固化到仓库，并建立可持续的阶段交接流程；当前不调用模型 API 或嘉立创 EDA 工具。

## 2. 已完成工作

- 增加根目录 `AGENTS.md`，定义阶段状态、角色权限、交接要求和安全边界；
- 增加 `docs/workflow.md`，记录完整模型流转；
- 增加 `docs/handoff-template.md` 和本交接文档；
- 增加 `config/model-routing.yaml`，描述角色、模型族和 guards；
- 增加 `wish2care/model_router.py`，提供网络无关的路由和权限检查；
- 增加 GPT/Gemini provider 占位接口，默认 fail closed；
- 增加模型兼容性和路由测试案例；
- 既有 Wish DSL、确定性规划器和高风险拦截保持不变。

## 3. 产物位置

- 工作流规则：`AGENTS.md`
- 模型路由：`config/model-routing.yaml`
- 路由代码：`wish2care/model_router.py`
- Provider 契约：`wish2care/providers/`
- 工作流说明：`docs/workflow.md`
- 交接规范：`docs/handoff-template.md`

## 4. 已执行验证

| 命令/检查 | 结果 | 证据或输出位置 |
|---|---|---|
| `python -m compileall -q wish2care tests` | 通过 | 本地命令输出：`compileall: PASS` |
| `route_for('eda_agent')` 能返回 GPT 工具路由 | 通过 | 本地路由检查 |
| Gemini 路由执行 `write_eda` 被拒绝 | 通过 | 本地路由检查 |
| Provider 默认不联网 | 已设计为 fail closed | `wish2care/providers/*.py` |

## 5. 仍需审核的内容

- GPT 作为 EDA 执行主控、Gemini 作为资料/视觉审查者的分工是否符合项目偏好；
- `gpt-4.1`、`gemini-4` 是否改为用户实际可用的具体型号；
- 是否接受“Gemini 只能审查、不能直接写 EDA”的权限边界；
- 下一阶段是否先做需求和器件库，还是先实现 EDA CLI 适配器。

## 6. 已知问题与风险

- provider 仍是占位实现，没有真实 API 调用；
- 具体模型名称是可配置默认值，不代表当前账号已经具备对应模型权限；
- 当前路由只做角色和权限检查，尚未记录真实模型运行日志；
- ERC/DRC 仍需接入嘉立创 EDA 工具后才能验证；
- 不能用此阶段产物宣称硬件安全认证或医疗效果。

## 7. 下一步接手清单

1. 审核 `docs/workflow.md` 和 `config/model-routing.yaml`；
2. 确定实际使用的 GPT/Gemini 型号和调用方式；
3. 补充器件库字段、数据手册来源和锁定约束格式；
4. 设计一个低风险电源/传感器子板作为 EDA 适配器的首个目标；
5. 审核通过后创建 `002-eda-adapter-design.md`，再开始工具接入。

## 8. 阶段完成判定

- [x] 代码和文档已加入工作区；
- [x] 本阶段改动完成 Git 提交并推送；
- [x] 未写入 API Key 或家庭传感器数据；
- [x] 下一阶段清单已写明；
- [ ] 用户审核模型分工和下一阶段方向。

