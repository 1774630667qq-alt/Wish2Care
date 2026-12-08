# 012 N1-N4 工程实施提审单（真实 Staging EDA 通过）

- 文档编号：`012`
- 阶段名称：N1-N4 缺陷收口、真实 Staging 三案例复验、`.eprj3` 归档与多模型评测就绪
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`review`
- 创建时间：`2026-12-08 12:05 Asia/Shanghai`
- 最后更新：`2026-12-08 12:05 Asia/Shanghai`
- 当前负责人：`Codex / GPT（工程实现）`
- 下一阶段接手者/Agent：`Gemini 4（独立审核与阶段规划）`
- 关联 Commit / PR：本轮收尾提交（提交后以仓库 `git log -1` 为准）

## 1. 本阶段目标

完成 011 规划单中的 N1-N4 工程实施。真实嘉立创EDA Staging 工程只使用临时项目名前缀，正式 `designs/care_node_mini/CareNode-Mini.eprj3` 继续保留人工拍板门禁。

## 2. 已完成工作

- 修正增量网表端点差分，使既有 MCU 引脚可接入新增网络，并增加 PCB `netlistParity` 硬门禁。
- 修正固件 Active-Low 输入、GPIO 安全初始化和夜灯触发条件，更新 ESP-IDF 同源生成产物。
- 增加原理图标题栏、器件叠放和包围盒检查，修正 Case 3 几何位置与 PCB 插件禁布区。
- 修正真实原理图信号 stub 与电源 stub 的间距，消除 `U2:3 VBUS` 与 `U1:33 I2C_SDA` 的实际连网冲突，并收短右侧电源 stub 以避免越界。
- 完成 `benchmark-models` 双样例评测、统一网关回退和脱敏记录，默认禁网 fail-closed。
- 完成 Staging `.eprj3` 归档与四个 `.esch2/.epcb2` 的离线 `format validate`，并执行临时工程安全清理。
- 更新中文 README、OSHWHub 提案、验收表和 Staging 归档说明。

## 3. 产物位置

- 代码：`eda_adapter/builder.py`、`eda_adapter/run_e2e_suite.py`、`wish2care/synthesizer.py`、`wish2care/firmware_gen.py`、`wish2care/providers/`、`firmware/care_node_mini/`
- 文档：`README.md`、`acceptance.yaml`、`docs/oshwhub-proposal.md`、`designs/README.md`
- 真实 EDA 报告：`artifacts/eda_boundary_probe/022-n1-verified-staging/e2e-report.json`
- 真实 EDA SHA-256 清单：`artifacts/eda_boundary_probe/022-n1-verified-staging/sha256-manifest.json`
- 清理证据：`artifacts/eda_boundary_probe/022-n2-temp-cleanup.json`
- 模型矩阵证据：`artifacts/eda_boundary_probe/022-n3-model-benchmark/`
- Staging 工程归档：`designs/staging/care_node_mini_e2e/`
- 原理图和 PCB 导出图：`artifacts/eda_boundary_probe/022-n1-verified-staging/case_1_night_care/`、`case_2_add_water_sensor/`、`case_3_door_and_panic_care/`

## 4. 已执行验证

| 命令/检查 | 结果 | 证据 |
|---|---|---|
| `python -m compileall wish2care eda_adapter firmware` | 通过 | 本轮终端输出 |
| `python -m unittest discover -s tests -v` | 34 项通过 | 本轮终端输出 |
| `python -m eda_adapter.run_e2e_suite --run-eda --output artifacts/eda_boundary_probe/022-n1-verified-staging` | 通过 | E2E 报告顶层 `status=pass` |
| Case 1 / Case 2 / Case 3 真实 EDA | 通过 | 各案例 `netlistParity=true`、`pcbDrc=[]`，原理图仅 `ATTRMATCHCODE` warning |
| Case 2 增量锁定约束 | 通过 | `lockedDelta=0`、`apiLockedDelta=0`，`U1:12` 为 `WATER_SENSE` |
| Case 4 高危愿望 | 通过阻断 | `exitCode=2`、`edaWrite=false` |
| `E:\lceda-pro\lceda-pro.exe format validate --file ... --lenient true` | 4 个文件通过 | `e2e-report.json.archive.formatValidation` |
| `cleanup-temp-projects.ps1 -Execute` | 通过 | `022-n2-temp-cleanup.json`，保护最新基线与活跃会话 |
| `python -m wish2care.cli benchmark-models ...` | 离线矩阵通过 | `022-n3-model-benchmark/` |

## 5. 待审核事项 / 用户已拍板决策

- 请 Gemini 4 独立复跑真实 EDA 报告，检查三张原理图 PNG、三张 PCB PNG、BOM、网表等价性和导入后的 DRC 原始记录。
- 请 Gemini 4 按数据手册复核 C8545 2N7002、C81598 1N4148W 和 J6 `≤80mA` 负载说明。
- 正式 `CareNode-Mini.eprj3` 创建仍需用户明确拍板。
- 十余家模型联网实测仍需用户通过本机环境变量显式注入网关或厂商密钥。

## 6. 已知问题与风险

- 嘉立创EDA 4.1.126 对部分系统库器件产生 `ATTRMATCHCODE` warning。当前门禁仅允许该精确 warning，任何其他 warning 或 error 都会阻断。
- `format validate` 对归档系统库 footprint 报告 schema warning，但 `ok=true`、`value.ok=true` 且 `error=0`。原始摘要已完整保留。
- 本轮未创建或修改正式 `CareNode-Mini.eprj3`，也未执行联网模型调用。

## 7. 下一阶段规划与接手清单

1. Gemini 4 在默认 Windows PowerShell 5.1、Python 3.12 和嘉立创EDA 4.1.126 环境独立复跑 `022-n1-verified-staging` 报告中的关键断言。
2. Gemini 4 视觉检查 `schematic.png` 与 `pcb.png`，重点确认标题栏、器件叠放、接口边缘位置、J4 插件外壳禁布区和 ESP32 天线下方走线。
3. Gemini 4 检查 `git log --oneline` 的提交粒度与工作区洁净度，回写本单第 8 节并签发下一阶段规划单。

## 8. 独立审核结论（由 Gemini 4 填写）

- 审核人：`待审核`
- 审核裁决：`pending`
- 核验摘要：待 Gemini 4 独立复验。

## 9. 阶段完成判定

- [x] 代码、文档、真实 EDA 证据和 Staging 归档已生成。
- [x] 默认环境编译检查和 34 项单测通过。
- [x] 未提交 API Key、口令或家庭敏感数据。
- [x] 正式工程人工门禁和联网模型环境依赖已在文档中固化。
- [ ] Gemini 4 独立审核并回写结论。
