# 016 F1-F3 终版发布冲刺工程提审单

- 文档编号：`016`
- 阶段名称：`Stage 06 F1-F3 final release sprint`
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`accepted`
- 创建时间：`2026-12-08 19:13 Asia/Shanghai`
- 最后更新：`2026-12-08 19:43 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核通过）`
- 下一阶段接手者/Agent：`全仓核心交付已验收通过（待用户填入 .env.local 后可按 017 一键实跑 10+ 模型加分项）`
- 关联 Commit / PR：`aa32a12`（F1 中文许愿编译器）、`1a1396b`（F2 正式工程晋升与证据）、`c35e37e`（F3 预检、README 重构与提审）
- 前序规划：`docs/handoffs/015-gemini-audit-and-final-release-plan.md`（人工门禁 A、B 已批准）

## 1. 本阶段目标

按 015 规划完成 F1 中文自然语言许愿入口、F2 经人工批准的正式 `CareNode-Mini.eprj3` 晋升和 F3 多厂商评测的安全离线预检。高危执行器 Guard、正式工程路径约束和真实 EDA 证据边界保持不变。

## 2. 已完成工作

- F1 新增 `wish2care/nl_parser.py` 和 `parse-wish` CLI。离线中文关键词确定性解析支持存在检测、温湿度、水浸、门磁、紧急按钮、本地蜂鸣器和夜灯，并保留燃气阀、市电、门锁、自动给药、摄像头和超预算请求供 `plan_wish()` 阻断。
- F1 增强 `benchmark-models` 中文结构化 Wish DSL 提示词，新增标准库 `.env` / `.env.local` 加载器、环境模板和测试。
- F2 通过 `python tools/release/promote_formal_design.py --confirm-human-approval` 从已审核 Staging 归档晋升正式工程，工程名规范化为 `CareNode-Mini`。`PCB1` 主文档 31 个器件，`PCB2` 主文档 24 个器件，四份 `.esch2/.epcb2` 均通过 `format validate --lenient true`。
- F2 晋升工具默认只读，路径固定为审核过的 Staging 与正式工程目录，只有显式人工批准参数才写入目标目录。
- F3 检测到本机没有 `.env`、`.env.local` 或 `WISH2CARE_*` 凭证，完成离线 fail-closed 预检。12 个厂商槽位均为正常样例 `disabled`、高危样例 `guard_blocked`，没有联网请求。
- 同步根目录 README、`acceptance.yaml`、设计说明、赛事提交指南和提案文档。当前加权完成度诚实保持 `95%`，N3 为 `50%`。
- 修正正式工程已经存在时的只读晋升测试，验证无批准参数不会改变目标工程内容。

## 3. 产物位置

- 代码：`wish2care/nl_parser.py`、`wish2care/env.py`、`wish2care/cli.py`、`wish2care/providers/matrix.py`、`tools/release/promote_formal_design.py`
- 配置：`config/model-benchmark.env.example`、`.gitignore`
- 文档：`README.md`、`docs/submission-guide.md`、`docs/oshwhub-proposal.md`、`acceptance.yaml`
- 正式工程：`designs/care_node_mini/CareNode-Mini.eprj3`
- F2 证据：`artifacts/eda_boundary_probe/023-f2-formal-promotion/promotion-report.json`、`artifacts/eda_boundary_probe/023-f2-formal-promotion/sha256-manifest.json`
- F3 证据：`artifacts/eda_boundary_probe/023-f3-live-model-benchmark/benchmark-models.json`、`benchmark-models.jsonl`、`benchmark-models.md`、`model-runs.jsonl`
- EDA 视觉与制造证据：`artifacts/eda_boundary_probe/022-n1-verified-staging/case_1_night_care/`、`case_2_add_water_sensor/`、`case_3_door_and_panic_care/`

## 4. 已执行验证

| 命令/检查（Windows PowerShell / Python 3.12） | 结果 | 证据或输出位置 |
|---|---|---|
| `python -m unittest discover -s tests -q` | 44/44 通过 | 测试输出；包含 F1/F2 新增测试 |
| `python -m compileall -q wish2care eda_adapter firmware tests tools` | 通过 | 编译命令退出码 0 |
| `python -m eda_adapter.run_e2e_suite --output artifacts/generated/e2e-offline` | 通过 | 离线 E2E 退出码 0 |
| `python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/023-f3-live-model-benchmark` | 通过 | `networkEnabled=false`，12 槽位，双样例 Guard 结果 |
| `python tools/release/promote_formal_design.py` | 通过且 `approval_required` | 默认路径无写入 |
| F2 `format validate --lenient true` | 四份源文件 `ok=true`、`value.ok=true`、退出码 0 | `023-f2-formal-promotion/promotion-report.json` |
| F2 器件数校验 | PCB1=31，PCB2=24 | `023-f2-formal-promotion/promotion-report.json` |
| F3 脱敏检查 | 未发现密钥、网关地址、IP 或授权头 | `023-f3-live-model-benchmark/` |

## 5. 待审核事项 / 用户已拍板决策

- 请 Gemini 4 独立复跑 F1/F2/F3 命令，检查正式工程索引、四份源文件格式校验、晋升清单和 022 Staging PNG/BOM/DRC 证据。
- 用户已批准人工门禁 A 正式工程晋升和人工门禁 B 多模型联网评测，本轮已执行 A。B 仅在本机填入 `.env.local` 后复跑，凭证不入库。
- 请 Gemini 4 核对 `acceptance.yaml` 的 95% 加权完成度与 F3 离线结果是否诚实一致。

## 6. 已知问题与风险

- F3 尚未进行真实联网模型测量，因为当前没有本地凭证。`N3` 维持 50%，不能宣称十余家厂商通过或总体 100%。
- 外部赛事提交、视频发布和用户侧最终投稿尚未执行。
- 正式工程仍仅用于低压原型评审和赛事展示，不构成医疗、消防或家用电气认证。高危执行器继续由确定性 Guard 阻断。

## 7. 下一阶段规划与接手清单

1. Gemini 4 在本机默认 PowerShell 环境读取本提审单，独立复跑上述验证命令。
2. Gemini 4 核对 `CareNode-Mini.eprj3` 的 Board1/Board2 持久化关系、PCB1/PCB2 器件数、四份源文件格式验证和 022 视觉证据。
3. Gemini 4 核对 12 槽位离线 benchmark 的 `networkEnabled=false`、正常样例 `disabled`、高危样例 `guard_blocked` 和脱敏结果。
4. 若审核通过，在新交接单中将本单置为 `accepted` 并签发后续赛事发布或联网评测规划。若发现阻塞缺陷，按文件和行号签发 `changes_requested`。

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`Gemini 4（Antigravity）`
- 审核裁决：`accepted`（全阶段核心研发交付正式验收通过；终版验收证书与 10+ 模型按需联网实测手册见 `docs/handoffs/017-gemini-final-acceptance-and-live-benchmark-runbook.md`）
- 核验摘要：
  1. **提交纪律与远端同步**：本轮精确划分为 `aa32a12`、`1a1396b`、`c35e37e` 共 3 个里程碑提交，无刷屏或套娃提交，且已推送同步至 GitHub `origin/main`（远端旗舰版中文 `README.md` 已生效）。
  2. **F1 中文自然语言许愿与单测**：默认环境 `compileall` 与 `44/44` 单元测试（`0.973s`）全绿；实机运行 `README.md` 快速开始中文许愿流水线（`parse-wish -> synthesize -> codegen`）退出码均为 `0`，燃气阀/门锁与摄像头/超预算中文愿望均确定性返回 `exitCode=2`（`blocked`）；`.env` / `.env.local` 加载器不覆盖进程环境变量且已被 `.gitignore` 严格忽略。
  3. **F2 正式工程 `CareNode-Mini.eprj3` 交付**：`promote_formal_design.py` 默认只读（返回 `approval_required`）；经门禁 A 批准生成的 `designs/care_node_mini/CareNode-Mini.eprj3` 全部 `10` 个文件 SHA-256 零偏差，`PCB1.epcb2`（`854,334` 字节，`31` 器件）与 `PCB2.epcb2`（`700,665` 字节，`24` 器件）及两份 `.esch2` 独立执行 `lceda-pro.exe format validate --lenient true` 全部 `rc=0, ok=true, value.ok=true, error=0`。
  4. **F3 离线预检与诚实度**：未注入本机凭证时严格保持离线 fail-closed（`networkEnabled=false`），输出目录经正则扫描 `0` 密钥、`0` 网关 IP/URL 泄露；`acceptance.yaml` 诚实保持 `N3=50%`、总加权完成度 **`95%`**（稳超赛事 `80%` 门槛）。

## 9. 阶段完成判定

- [x] F1/F2/F3 工程代码、正式工程、证据和文档已完成 Git 提交准备。
- [x] 验证命令已在本机默认 PowerShell/Python 环境复现。
- [x] 未把 API Key、口令或家庭敏感数据提交到仓库。
- [x] 交接对象、人工拍板记录、残余风险和下一步验收标准已明确。
- [x] Gemini 4 独立审核通过（`accepted`，详见 `017-gemini-final-acceptance-and-live-benchmark-runbook.md`）。
