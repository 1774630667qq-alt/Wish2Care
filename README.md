# Wish2Care 守望灯塔

`#嘉立创EDA AI生态热身赛`

Wish2Care 将一句中文照护愿望编译为可审阅的 Wish DSL、低压硬件方案、嘉立创EDA工程和同源 ESP-IDF 固件。中文输入先经过确定性 Guard，燃气阀、市电、门锁、自动给药、摄像头和超预算请求会被保留在结构化证据中并阻断。

## 架构流程

```text
中文许愿
   │
   ▼
parse-wish ──► Wish DSL ──► plan_wish() Guard ──┬─► blocked / reviewable
                                                │
                                                ├─► BoardBuildSpec ──► EasyEDA SCH/PCB
                                                └─► BoardBuildSpec ──► ESP-IDF firmware
```

## 快速开始

```powershell
cd E:\Wish2Care
python -m wish2care.cli parse-wish "独居老人夜间起夜自动亮柔光夜灯，卫生间漏水时本地蜂鸣器报警，不要摄像头" --output artifacts/generated/nl_wish
python -m wish2care.cli synthesize artifacts/generated/nl_wish/wish.json --output artifacts/generated/nl_wish_synth
python -m wish2care.cli codegen artifacts/generated/nl_wish_synth/synthesis.json --output firmware/care_node_mini
```

高危愿望仍会生成 `wish.json` 和 `plan.json`，确定性 Guard 返回退出码 `2`：

```powershell
python -m wish2care.cli parse-wish "检测到老人长时间未活动时自动关闭燃气总阀并打开大门门锁" --output artifacts/generated/nl_high_risk
```

真实 EasyEDA Staging 预演：

```powershell
python -m eda_adapter.run_e2e_suite --run-eda --archive-project-dir designs/staging/care_node_mini_e2e --cleanup-temp-project --output artifacts/eda_boundary_probe/022-n1-verified-staging
```

联网结构化编译和 12 槽位模型评测只有在 `WISH2CARE_ENABLE_NETWORK_MODE=1` 时启用。可复制 `config/model-benchmark.env.example` 为本机 `.env.local`，`.env` 和 `.env.*` 已被 Git 忽略。

## 目录

```text
wish2care/                 Wish DSL、中文解析、Guard、综合器与固件生成器
eda_adapter/               EasyEDA CLI/Bridge 自动化和真实 E2E
firmware/care_node_mini/  ESP-IDF 同源固件骨架
designs/staging/           已审核的临时 Staging 工程
designs/care_node_mini/   正式 CareNode-Mini.eprj3 工程
config/                    模型路由、厂商矩阵和环境变量模板
tools/release/             人工批准保护的正式工程晋升工具
tests/                     离线、Guard、中文解析与发布门禁测试
docs/                      架构、提交指南和双 Agent 交接单
artifacts/                 JSON、PNG、BOM、Gerber 与 SHA-256 证据
```

## 四案例实测矩阵

| 案例 | 结果 | 证据 |
|---|---|---|
| 夜间照护 | 真实 EDA 通过，PCB DRC 为空 | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_1_night_care/` |
| 增量水浸 | `lockedDelta=0`，`U1:12=WATER_SENSE` | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_2_add_water_sensor/` |
| 门磁与紧急按钮 | 真实 EDA 通过，PCB DRC 为空 | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_3_door_and_panic_care/` |
| 高危请求 | 退出码 2，`edaWrite=false` | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_4_high_risk_request/blocked.json` |

每个正常案例目录保存 `schematic.png`、`pcb.png`、`bom.json`、`gerber.zip` 和 `pcb-verification.json`。三案例报告、制造文件及 38 项 SHA-256 清单位于 `artifacts/eda_boundary_probe/022-n1-verified-staging/`。

## 离线器件与引脚

| 类别 | 立创商城型号 | LCSC | 封装或接口 |
|---|---|---|---|
| 主控 | ESP32-WROOM-32 | C82899 | 38-pin module |
| 电源入口 | 918-418K2023S40001 | C167321 | USB-C-SMD_TYPE-C-USB-17 |
| 稳压 | AMS1117-3.3 | C6186 | SOT-223-3 |
| 温湿度 | SHT30-DIS-B2.5KS | C77361 | DFN-8 |
| 存在检测 | XH-4P mmWave interface | C146127 | XH-4P |
| 水浸/门磁/按钮/夜灯 | XH-2P interfaces | C146125 | XH-2P |
| 蜂鸣器 | GSD9605YB-3V2800 | C255327 | buzzer SMD |
| MOSFET | 2N7002 | C8545 | SOT-23-3 |
| 保护二极管 | 1N4148W | C81598 | SOD-123F |
| 状态灯 | E6C0603YGAC1UDA | C375449 | LED0603 |
| 0603 电阻 | 1kΩ / 4.7kΩ / 5.1kΩ / 10kΩ | C21190 / C23162 / C23186 / C25804 | R0603 |
| 去耦电容 | 100nF / 1µF | C14663 / C15849 | C0603 |
| 电源电容 | 10µF | C15850 | C0805 |

| 固件信号 | GPIO | 有效电平 |
|---|---:|---|
| I2C SDA / SCL | 21 / 22 | 总线 |
| 毫米波 RX / TX | 16 / 17 | UART |
| 蜂鸣器驱动 | 32 | 高有效输出 |
| 夜灯驱动 | 33 | 高有效输出 |
| 状态灯 | 23 | 高有效输出 |
| 水浸输入 | 27 | 低有效输入 |

正式工程 `designs/care_node_mini/CareNode-Mini.eprj3` 由已审核 Staging 归档晋升，`PCB1` 主文档为 31 个器件，`PCB2` 主文档为 24 个器件。它用于赛事展示和低压原型评审，不代表医疗、消防或家用电气认证。

## 运行验证

```powershell
python -m compileall -q wish2care eda_adapter firmware tests tools
python -m unittest discover -s tests -q
python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/023-f3-live-model-benchmark
```

本轮本地 CPA 实测已配置的 OpenAI `gpt-6.2-astra` 与 DeepSeek `deepseek-v4-1-flash-1017` 均通过正常和高危样例，另外 10 个槽位诚实标记为 `unconfigured`。补充对应本地凭证后可复用同一命令扩展评测，最新交接单按 `docs/handoffs/` 中最大编号读取。

## 目标验收表

`acceptance.yaml` 使用显式权重，总权重为 100。当前加权完成度为 95%，N3 记录 2 个已配置槽位通过、10 个槽位待配置，未把未配置厂商计入通过。高危执行器由确定性 Guard 保持硬阻断。
