# Wish2Care 工作流

## 角色分工

| 角色 | 默认模型族 | 工作范围 | 不能做什么 |
|---|---|---|---|
| `requirement_agent` | GPT | 解析愿望、追问缺失约束、生成 Wish DSL | 不写 EDA |
| `architecture_agent` | GPT | 系统架构、电源和接口方案 | 不绕过安全规则 |
| `datasheet_reviewer` | Gemini 4 | 数据手册、长文档、封装和参数复核 | 不写 EDA |
| `pcb_visual_reviewer` | Gemini 4 | 原理图/PCB 截图和演示画面复核 | 不写 EDA |
| `eda_agent` | GPT | 在批准后调用 EDA 工具做增量修改 | 必须通过确定性 guards |
| `release_agent` | GPT | README、验收表、复现命令和发布材料 | 不修改设计结果 |
| `guard` | 程序/EDA | 预算、电源、锁定约束、ERC/DRC、高风险阻止 | 不由模型覆盖 |

## 流转

1. `requirement_agent` 接收用户愿望，形成 `Wish DSL`。
2. 规则引擎检查格式、预算、隐私和高风险能力。
3. `architecture_agent` 生成模块边界、接口和候选器件。
4. `datasheet_reviewer` 复核数据手册和封装，输出审查意见。
5. 用户审核愿望、预算和锁定约束。
6. `eda_agent` 只对已批准的变更调用 EDA 工具，并产生 diff。
7. `guard` 执行 ERC/DRC、成本、电源和锁定约束检查。
8. `pcb_visual_reviewer` 检查布局、标注和演示截图。
9. `release_agent` 整理工程、测试记录和交接文档。

任何一步失败，都回到对应阶段，不允许通过改写模型输出“解释掉”失败的规则检查。

## 模型环境变量

```text
WISH2CARE_GPT_MODEL=gpt-4.1
WISH2CARE_GEMINI_MODEL=gemini-4
WISH2CARE_ENABLE_NETWORK_MODE=1  # 当前仓库不建议打开，provider 仍是占位实现
```

仓库不保存密钥。实际 provider 接入时，密钥只能由本机环境变量或受控密钥管理器提供。
