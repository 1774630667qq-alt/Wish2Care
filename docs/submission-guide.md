# Wish2Care 参赛提交与演示指南

赛事标签为 `#嘉立创EDA AI生态热身赛`。项目展示重点是中文许愿入口、确定性安全 Guard、真实嘉立创EDA构建闭环、增量保锁和同源固件。

## 项目简介

Wish2Care 面向低压家庭照护节点，将一句中文愿望编译为 Wish DSL、器件与 GPIO 计划、嘉立创EDA原理图/PCB、制造文件和离线 ESP-IDF 固件。系统支持毫米波存在检测、温湿度、水浸、门磁、紧急按钮、本地蜂鸣器和低压夜灯。燃气阀、市电、门锁、自动给药、摄像头等请求保留为结构化输入并由 Guard 阻断。

## 三分钟视频分镜

1. 0:00–0:25 展示中文许愿命令和生成的 `wish.json`、`plan.json`。
2. 0:25–0:50 输入燃气阀、门锁或摄像头请求，展示退出码 `2`、`validation.status=blocked` 和 `edaWrite=false`。
3. 0:50–1:20 对正常夜间照护愿望执行 `parse-wish`、`synthesize` 和 `codegen`，展示器件、BOM 和 GPIO。
4. 1:20–2:00 展示嘉立创EDA Staging 原理图和 PCB，说明三正常案例 `netlistParity=true`、PCB DRC 为空和允许的 `ATTRMATCHCODE` warning。
5. 2:00–2:25 展示水浸增量案例的 `U1:12=WATER_SENSE` 与 `lockedDelta=0`，说明 PCB1 保留锁定布局。
6. 2:25–2:45 展示 `CareNode-Mini.eprj3`、BOM、Gerber、PNG 和 SHA-256 清单。
7. 2:45–3:00 展示同源 `board_pins.h`、低有效输入和默认关闭的输出初始化，最后显示赛事标签。

## 可复现命令

```powershell
python -m wish2care.cli parse-wish "独居老人夜间起夜自动亮柔光夜灯，卫生间漏水时本地蜂鸣器报警，不要摄像头" --output artifacts/generated/nl_wish
python -m wish2care.cli parse-wish "检测到老人长时间未活动时自动关闭燃气总阀并打开大门门锁" --output artifacts/generated/nl_high_risk
python -m wish2care.cli synthesize tests/cases/night_care.json --output artifacts/generated/night_care_synth
python -m wish2care.cli codegen artifacts/generated/night_care_synth/synthesis.json --output firmware/care_node_mini
python -m eda_adapter.run_e2e_suite --output artifacts/generated/e2e-offline
python -m unittest discover -s tests -q
```

真实 EDA 证据位于 `artifacts/eda_boundary_probe/022-n1-verified-staging/`，正式工程晋升报告位于 `artifacts/eda_boundary_probe/023-f2-formal-promotion/`。

## 模型联网评测

复制 `config/model-benchmark.env.example` 为 `.env.local`，填入统一网关或各厂商环境变量后执行：

```powershell
python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/023-f3-live-model-benchmark
```

评测命令会先读取操作系统环境变量，再读取 `.env` 和 `.env.local` 中未设置的键。证据文件只记录厂商、模型、输入摘要、耗时和脱敏状态，不记录 API Key、网关地址或原始家庭传感器数据。联网实测仍受确定性 `plan_wish()` Guard 约束。

