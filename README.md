# Wish2Care 守望灯塔

> 把照护愿望转换成可审阅、可修改、可制造的家庭安全硬件方案。

Wish2Care 是一个面向“许愿式硬件开发”的 AI Agent 项目。第一阶段不直接驱动危险设备，也不宣称医疗或消防认证，而是先建立一个稳定的需求、约束、器件和工程验证基础。

## 当前状态

当前版本是 **v0.1 工具链加固阶段**，已经包含：

- 愿望 DSL（JSON）输入格式；
- 确定性的需求和器件规划器；
- 基础 BOM、成本估算和照护工作流输出；
- 锁定约束和高风险能力检查；
- 示例输入和自动化单元测试结构；
- 嘉立创 EDA CLI/Bridge 边界探针、PowerShell 5.1 兼容层和受控 `eda_adapter`；
- 配置驱动的模型路由、OpenAI-Compatible Provider 接口和脱敏运行记录。

当前仍未生成正式 `CareNode-Mini` `.eprj3` 工程；所有写入实验必须使用临时副本，并由 ERC/DRC、制造文件和 Gemini 4 独立审查放行。

## 快速开始

需要 Python 3.10 或更高版本。项目目前只使用 Python 标准库运行核心规划器。

```powershell
cd E:\Wish2Care
python -m wish2care.cli plan tests/cases/night_care.json --output artifacts/generated/night_care
```

输出目录包含：

- `plan.json`：完整规划结果；
- `requirements.json`：需求和验收条件；
- `bom.json`：器件和成本估算；
- `workflows.json`：本地照护工作流。

## 项目边界

首个硬件目标是 `CareNode-Mini`：ESP32-S3、Type-C 供电、毫米波人体存在模块接口、温湿度、水浸、门磁、紧急按钮、蜂鸣器和低压灯接口。

高风险动作（燃气阀、门锁、市电开关、自动给药）在 v0.1 中会被阻止并要求独立安全评审。Agent 不直接把自然语言连接到继电器或高压设备。

## 目录

```text
wish2care/                 核心数据处理和规划器
tests/cases/               可复现的 JSON 愿望案例
tests/                     单元测试
designs/care_node_mini/    目标硬件设计目录，占位
eda_adapter/               嘉立创 EDA 适配器，占位
firmware/                  节点固件目录，占位
docs/                      设计和验收文档
artifacts/                 本地生成物，不提交生成缓存
```

## 目标验收表（中文初稿）

| 编号 | 目标 | 当前证据 | 状态 |
|---|---|---|---|
| A1 | 愿望 DSL 生成可审阅计划 | `tests/cases/night_care.json`、规划器输出 | 已通过 |
| A2 | 高危执行器硬阻断 | `high_risk_request.json` 返回退出码 2 | 已通过 |
| A3 | 增量改版保留锁定板框/逻辑电压 | `revision_of` Diff 与篡改阻断测试 | 已通过 |
| A4 | PowerShell 5.1 边界探针 | `tools/eda_boundary/*.ps1` 兼容实现 | PS 5.1 独立复跑通过 |
| A5 | 精确 LCSC 器件绑定 | `catalog.py` + `getByLcscIds()` 证据 | 精确 C 编号已留证，待 Gemini 数据手册复核 |
| A6 | 非空原理图/PCB、ERC/DRC、制造文件和 PNG | `artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe/` | 真实临时 EDA 闭环通过，待 Gemini 视觉复核 |
| A7 | 多厂商模型兼容运行记录 | `provider-matrix` 同一输入和脱敏 JSONL | 离线矩阵已通过，待端点实测 |

## 后续里程碑

1. 完善需求 DSL 和器件目录；
2. 接入模型适配层，保存可复现的模型运行记录；
3. 编写嘉立创 EDA CLI 适配器；
4. 从简单电源/传感器板开始生成真实工程；
5. 加入 ERC/DRC、成本、功耗和增量修改回归检查；
6. 打样并完成真实硬件演示。

## 参赛记录

本仓库从赛事期间的新项目开始，持续记录设计决策、代码变更、测试结果和硬件验证。提交参赛材料时会补充中文验收表、模型版本、运行命令和演示视频。

赛事标签：`#嘉立创EDA AI生态热身赛`

## License

MIT

## 模型分工与阶段交接

当前工作流已经写入 `AGENTS.md`。GPT 系列负责需求解析、系统架构、EDA 工具调用和发布材料；Gemini 4 系列负责数据手册、长文档、原理图/PCB 和演示材料审查；预算、电源、锁定约束和 ERC/DRC 由确定性代码或 EDA 工具最终判定。

- 路由配置：`config/model-routing.yaml`
- 路由和权限检查：`wish2care/model_router.py`
- Provider 与运行记录：`wish2care/providers/`
- 工作流说明：`docs/workflow.md`
- 交接模板：`docs/handoff-template.md`
- 当前交接：`docs/handoffs/005-toolchain-hardening-and-eda-adapter.md`

每完成一个阶段，都要创建或更新交接文档，写清已完成内容、验证证据、待审核问题和下一位接手者。Provider 当前默认 fail closed，只有显式设置网络模式和环境变量后才会联网。
