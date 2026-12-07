# Wish2Care 守望灯塔

> 把照护愿望转换成可审阅、可修改、可制造的家庭安全硬件方案。

Wish2Care 是一个面向“许愿式硬件开发”的 AI Agent 项目。它先把自然语言愿望归一化为结构化计划，再由确定性综合器生成器件、GPIO、网络和固件契约。嘉立创EDA 写入只允许进入临时 Staging 工程，ERC、DRC、功耗和制造检查保留最终判定权。

赛事标签 `#嘉立创EDA AI生态热身赛`

## 当前状态

当前版本是 **v0.3 全链路初步交付阶段**，状态为 **review**。M1 构建器双步零 DRC 已有真实证据。M2 Wish DSL 到 `BoardBuildSpec` 的综合、M3 四案例预演、M4 ESP-IDF 骨架和 M5 立项材料已经提交。M3 增量水浸案例的真实 PCB DRC 已清零，三个案例的原理图仍保留 EasyEDA 4.1.126 返回的 `ATTRMATCHCODE` 警告集合，等待 Gemini 4 独立审核后决定阶段状态。

正式 `CareNode-Mini` `.eprj3` 工程仍处于人工批准门禁之后。当前真实写入统一使用 `Wish2Care CareNode-Mini Staging` 前缀。

## 快速开始

需要 Python 3.10 或更高版本。核心路径只使用 Python 标准库。

```powershell
cd E:\Wish2Care
python -m wish2care.cli plan tests/cases/night_care.json --output artifacts/generated/night_care
python -m wish2care.cli synthesize tests/cases/night_care.json --output artifacts/generated/night_care_synth
python -m wish2care.cli codegen artifacts/generated/night_care_synth/synthesis.json --output firmware/care_node_mini
python -m eda_adapter.run_e2e_suite --output artifacts/eda_boundary_probe/021-m3-final-offline
```

需要运行真实临时 EDA 预演时，在已有 Bridge 和一个可用 EasyEDA 窗口的环境执行：

```powershell
python -m eda_adapter.run_e2e_suite --run-eda --window-id <隐藏 Staging 窗口> --output artifacts/eda_boundary_probe/020-m3-water-autoroute-real
```

联网模型矩阵默认 fail closed。显式设置 `WISH2CARE_ENABLE_NETWORK_MODE=1` 后再运行：

```powershell
python -m wish2care.cli provider-matrix --input tests/cases/provider_smoke.json --output artifacts/eda_boundary_probe/provider-matrix.json
```

## 命令流水线

| 步骤 | 命令 | 产物 |
|---|---|---|
| 需求计划 | `python -m wish2care.cli plan ...` | `plan.json`、`requirements.json`、`bom.json`、`workflows.json` |
| 电路综合 | `python -m wish2care.cli synthesize ...` | `synthesis.json`、`spec.json`、`pin-map.json` |
| 固件同源生成 | `python -m wish2care.cli codegen ...` | `firmware/care_node_mini/` |
| EDA Staging 预演 | `python -m eda_adapter.run_e2e_suite --run-eda ...` | PNG、BOM、Gerber、贴片文件、DRC JSON、SHA-256 清单 |
| Provider 矩阵 | `python -m wish2care.cli provider-matrix ...` | 脱敏运行记录和禁网状态 |

## 安全边界

燃气阀、市电开关、门锁、自动给药以及其他可能导致人身或财产损害的执行器始终由确定性 Guard 阻断。蜂鸣器和 5V 夜灯不直接连接 MCU GPIO，综合器会展开 2N7002 低边驱动、10kΩ 栅极电阻和 1N4148W 保护二极管。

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
| M3 | 三个正常案例和一个高危阻断案例 | `artifacts/eda_boundary_probe/020-m3-water-autoroute-real/e2e-report.json` | 真实 PCB DRC 通过，原理图保留 ATTRMATCHCODE 警告，等待审核 |
| M4 | 网表和 ESP-IDF 固件引脚同源 | `firmware/care_node_mini/generation.json`、`tests/test_firmware_gen.py` | 静态和单测通过 |
| M5 | 立项材料、验收表和总交接 | `docs/oshwhub-proposal.md`、`docs/handoffs/010-m3-layout-and-drc-followup.md` | 等待 Gemini 4 审核 |

## 模型分工与阶段交接

Gemini 4 负责阶段规划、数据手册审查和原理图/PCB 视觉复核。GPT 负责业务代码、确定性综合器、EDA 工具调用、测试和交付材料。预算、锁定约束、高危阻断以及 ERC/DRC 由确定性代码和嘉立创EDA 内核最终判定。

最新交接文档位于 `docs/handoffs/010-m3-layout-and-drc-followup.md`。每个阶段都通过编号交接单记录目标、证据、残余风险和下一位接手者。

## License

MIT
