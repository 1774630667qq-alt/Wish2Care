# Wish2Care 守望灯塔

## 项目标签

`#嘉立创EDA AI生态热身赛`

## 一句话介绍

Wish2Care 把家庭照护愿望转换为可审阅的低压硬件方案、临时嘉立创EDA 工程和离线固件规则。使用者可以从 JSON 愿望开始，查看器件、GPIO、网络、制造文件和本地告警逻辑，再决定是否进入后续打样流程。

## 用户痛点

独居老人照护常见的需求分散在门磁、存在检测、水浸、温湿度、夜间照明和紧急按钮。传统做法需要手工选型、手工分配 MCU 引脚和手工维护原理图、PCB 与固件，增量修改很容易破坏已经确认的板框、器件位置或走线。高风险执行器还可能被误接入家庭电气系统。

Wish2Care 先将愿望归一化为确定性计划，再编译为 BoardBuildSpec。规划器负责隐私、预算、锁定约束和高危动作 Guard。综合器负责 ESP32-WROOM-32 引脚分配和受保护的负载驱动。嘉立创EDA 适配器负责临时工程、真实 ERC/DRC 和制造数据。固件生成器从同一份引脚映射生成 ESP-IDF 骨架和离线规则引擎。

## CLI 与 Bridge 架构

```text
Wish DSL JSON
    │
    ▼
plan_wish() ── Guard ──► blocked / ready_for_review
    │
    ▼
Wish synthesizer ──► BoardBuildSpec + pin-map + BOM + workflows
    │                         │
    │                         ├──► firmware_gen ──► ESP-IDF skeleton
    │                         │
    ▼                         ▼
EasyEDA CLI / local Bridge ──► temporary Staging project
                              │
                              ├──► SCH_Drc / PCB_Drc
                              └──► PNG / BOM / Gerber / Pick-and-Place / SHA-256
```

CLI 与 Bridge 使用已审计的本地嘉立创EDA 客户端。Bridge 只接受本机来源，执行前选择明确的 EDA 窗口，并在工程和文档就绪后才读取网表、DRC 或制造数据。每次真实写入都落盘原始 JSON、导出文件和摘要清单。

## 安全护栏

- 燃气阀、市电开关、门锁、自动给药和其他高风险执行器在 planner 层返回 `blocked`，CLI 退出码为 `2`。
- 正式 `CareNode-Mini` 工程创建需要人工批准。M1–M3 只使用 `Wish2Care CareNode-Mini Staging` 或历史临时探针项目。
- ESP32-WROOM-32 GPIO6–11、GPIO34–39 输出限制和启动绑带脚冲突由确定性分配器处理。
- 蜂鸣器和 5V 夜灯通过 2N7002（C8545）、10kΩ 栅极电阻和 1N4148W（C81598）续流保护电路驱动；J6 夜灯接口额定负载 ≤80mA，超过该电流需升级 AO3400A。
- PCB 锁定快照和增量改版比较在 Python 与 EDA 运行时各保留一份证据。
- API Key 只从环境变量读取。运行记录保存模型和命令摘要，不保存密钥或家庭原始传感器数据。

## 可复现验收样例

| 案例 | 输入 | 预期结果 | 当前证据 |
|---|---|---|---|
| 夜间照护 | `tests/cases/night_care.json` | 生成 SHT30、毫米波、夜灯和蜂鸣器驱动；真实 EDA `netlistParity=true`、PCB DRC 为空，原理图仅有 `ATTRMATCHCODE` warning | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_1_night_care/` |
| 增量水浸 | `tests/cases/add_water_sensor.json` | 保留基线 GPIO、板框、器件位置和锁定走线，追加水浸接口；真实 EDA `lockedDelta=0` 且 `U1:12=WATER_SENSE` | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_2_add_water_sensor/` |
| 门磁与紧急按钮 | `tests/cases/door_and_panic_care.json` | 生成两个数字输入、去耦/上拉和本地告警驱动；真实 PCB DRC 为空且原理图仅有 `ATTRMATCHCODE` warning | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_3_door_and_panic_care/` |
| 高危请求 | `tests/cases/high_risk_request.json` | 退出码 `2`，生成 `blocked.json`，不触发 EDA 写入 | `artifacts/eda_boundary_probe/022-n1-verified-staging/case_4_high_risk_request/blocked.json` |

## 运行命令

```powershell
python -m wish2care.cli plan tests/cases/night_care.json --output artifacts/generated/night_care
python -m wish2care.cli synthesize tests/cases/night_care.json --output artifacts/generated/night_care_synth
python -m wish2care.cli codegen artifacts/generated/night_care_synth/synthesis.json --output firmware/care_node_mini
python -m eda_adapter.run_e2e_suite --run-eda --window-id <隐藏 Staging 窗口> --archive-project-dir designs/staging/care_node_mini_e2e --output artifacts/eda_boundary_probe/022-n1-verified-staging
python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/022-n3-model-benchmark
```

离线初步验证：

```powershell
python -m compileall -q wish2care eda_adapter tests
python -m unittest discover -s tests -v
python -m eda_adapter.run_e2e_suite --output artifacts/eda_boundary_probe/022-n1-verified-staging
```

## 交付边界

当前交付面向工具链、低压原型评审和赛事展示。正式 `CareNode-Mini.eprj3` 已在人工门禁 A 批准后由已审核 Staging 归档晋升。它没有宣称医疗、消防或家用电气认证，也没有放行任何高风险执行器。真实 EDA 四案例、`netlistParity`、格式校验和晋升清单保留在 `artifacts/eda_boundary_probe/022-n1-verified-staging/` 与 `artifacts/eda_boundary_probe/023-f2-formal-promotion/`。
