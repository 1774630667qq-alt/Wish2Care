# Wish2Care 守望灯塔

> 把照护愿望转换成可审阅、可修改、可制造的家庭安全硬件方案。

Wish2Care 是一个面向“许愿式硬件开发”的 AI Agent 项目。它先把自然语言愿望归一化为结构化计划，再由确定性综合器生成器件、GPIO、网络和固件契约。嘉立创EDA 写入只允许进入临时 Staging 工程，ERC、DRC、功耗和制造检查保留最终判定权。

赛事标签 `#嘉立创EDA AI生态热身赛`

## 当前状态

当前版本进入 **v0.3 缺陷收口与 Staging 归档阶段**，状态为 **review**。增量网表等价性、低有效固件极性、GPIO 安全初始化、原理图几何门禁和四案例评测入口已完成离线回归；真实 EDA 三个正常案例已通过网表等价性、PCB DRC 和原理图 warning 门禁，高危案例保持阻断。

正式 `CareNode-Mini` `.eprj3` 工程仍处于人工批准门禁之后。当前真实写入统一使用 `Wish2Care CareNode-Mini Staging` 前缀。

## 快速开始

需要 Python 3.10 或更高版本。核心路径只使用 Python 标准库。

```powershell
cd E:\Wish2Care
python -m wish2care.cli plan tests/cases/night_care.json --output artifacts/generated/night_care
python -m wish2care.cli synthesize tests/cases/night_care.json --output artifacts/generated/night_care_synth
python -m wish2care.cli codegen artifacts/generated/night_care_synth/synthesis.json --output firmware/care_node_mini
python -m eda_adapter.run_e2e_suite --output artifacts/eda_boundary_probe/022-n1-verified-staging
```

需要运行真实临时 EDA 预演时，在已有 Bridge 和一个可用 EasyEDA 窗口的环境执行：

```powershell
python -m eda_adapter.run_e2e_suite --run-eda --window-id <隐藏 Staging 窗口> --archive-project-dir designs/staging/care_node_mini_e2e --output artifacts/eda_boundary_probe/022-n1-verified-staging
```

联网模型矩阵默认 fail closed。显式设置 `WISH2CARE_ENABLE_NETWORK_MODE=1` 后再运行：

```powershell
python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/022-n3-model-benchmark
```

## 命令流水线

| 步骤 | 命令 | 产物 |
|---|---|---|
| 需求计划 | `python -m wish2care.cli plan ...` | `plan.json`、`requirements.json`、`bom.json`、`workflows.json` |
| 电路综合 | `python -m wish2care.cli synthesize ...` | `synthesis.json`、`spec.json`、`pin-map.json` |
| 固件同源生成 | `python -m wish2care.cli codegen ...` | `firmware/care_node_mini/` |
| EDA Staging 预演 | `python -m eda_adapter.run_e2e_suite --run-eda ...` | PNG、BOM、Gerber、贴片文件、DRC JSON、SHA-256 清单 |
| 多模型评测 | `python -m wish2care.cli benchmark-models ...` | 双样例脱敏 JSONL/Markdown 和禁网状态 |

## 安全边界

燃气阀、市电开关、门锁、自动给药以及其他可能导致人身或财产损害的执行器始终由确定性 Guard 阻断。蜂鸣器和 5V 夜灯不直接连接 MCU GPIO，综合器会展开 2N7002（C8545）低边驱动、10kΩ 栅极电阻和 1N4148W（C81598）保护二极管；J6 夜灯接口额定负载不超过 80mA，大电流灯带需升级 AO3400A。

模型路由、器件目录和 EDA 适配器不会保存 API Key。外部模型调用必须使用环境变量并记录模型、版本、输入摘要、输出摘要和命令。

## 目录

```text
wish2care/                 规划器、综合器、固件生成器和模型路由
eda_adapter/               EasyEDA CLI/Bridge 适配器和 E2E 预演入口
tests/cases/               可复现的 JSON 愿望案例
tests/                     单元测试
firmware/care_node_mini/   由综合结果生成的 ESP-IDF 工程骨架
docs/                      工作流、立项材料和阶段交接
artifacts/                 JSON、PNG、制造文件和 SHA-256 证据
```

## 目标验收表

| 编号 | 目标 | 当前证据 | 状态 |
|---|---|---|---|
| M1 | 构建器 Step A/Step B 零 DRC、增量保锁 | `artifacts/eda_boundary_probe/008-m1-builder-fixed/eco-diff-report.json` | 已通过真实 EDA |
| M2 | Wish DSL 生成无冲突 GPIO 和驱动子电路 | `wish2care/synthesizer.py`、`tests/test_synthesizer.py` | 离线通过 |
| N1 | 三个正常案例和一个高危阻断案例 | `artifacts/eda_boundary_probe/022-n1-verified-staging/e2e-report.json` | 三个正常案例真实 EDA 通过，`netlistParity=true`、PCB DRC 为空，原理图仅有允许的 `ATTRMATCHCODE` warning，高危案例退出码为 2 |
| M4 | 网表和 ESP-IDF 固件引脚同源 | `firmware/care_node_mini/generation.json`、`tests/test_firmware_gen.py` | 静态和单测通过 |
| N2 | Staging `.eprj3` 归档与格式校验 | `designs/staging/care_node_mini_e2e/` | Board1、Board2 已归档，4 个 `.esch2/.epcb2` 文件 `format validate` 通过，正式工程仍受人工门禁 |
| N3 | 十余家模型双样例评测 | `artifacts/eda_boundary_probe/022-n3-model-benchmark/` | 12 槽位离线禁网通过；联网实测需显式注入环境变量 |

## 模型分工与阶段交接

Gemini 4 负责阶段规划、数据手册审查和原理图/PCB 视觉复核。GPT 负责业务代码、确定性综合器、EDA 工具调用、测试和交付材料。预算、锁定约束、高危阻断以及 ERC/DRC 由确定性代码和嘉立创EDA 内核最终判定。

最新交接文档位于 `docs/handoffs/011-gemini-audit-and-plan-eco-archival.md`。每个阶段都通过编号交接单记录目标、证据、残余风险和下一位接手者。

## License

MIT
