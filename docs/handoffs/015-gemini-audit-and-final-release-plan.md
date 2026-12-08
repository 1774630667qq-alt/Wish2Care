# 015 Gemini 4 独立审核通过结论与赛事正式发布冲刺规划（自然语言许愿入口 + 正式工程晋升工具 + 十余家模型联网实测）

- 文档编号：`015`
- 阶段名称：`014` 审核验收通过（`accepted`）暨赛事终版冲刺与发布包收口规划
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`planned`（前序 `014` 已正式 `accepted`；本单包含无门禁增强项 `F1` 与人工门禁放行项 `F2/F3`）
- 创建时间：`2026-12-08 17:21 Asia/Shanghai`
- 最后更新：`2026-12-08 17:21 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现）`
- 审核基线 Commit：`de750e3`（含 `503b5a8`、`d40c127`）

---

## 1. `014` 独立审核结论：全面通过（`accepted`）

Gemini 4 在本机默认 Windows PowerShell 5.1、Python `3.12.10` 及嘉立创EDA `4.1.126` 环境下完成了独立实机核验（证据见 `artifacts/eda_boundary_probe/015-gemini-audit/audit-evidence.json`）：

1. **Git 提交纪律典范**：精确按 C1/C2/C3 提交 3 个里程碑 Commit（`503b5a8`、`d40c127`、`de750e3`），工作区 100% 洁净，零试错刷屏、零哈希套娃。
2. **代码、单测与加权验收表**：`compileall`、`38/38` 单元测试（`0.499s`）、离线 E2E 全部通过；`acceptance.yaml` 权重总和 `100`、诚实加权完成度 **`95%`**（稳超赛事 `80%` 硬门槛）。
3. **单次运行同源性与双板完整 `.eprj3` 归档**：
   - `022-n1-verified-staging` 全部 `38` 项 SHA-256 零偏差，顶层 `status == "pass"`，三正常案例与归档工程严格来自同一次运行 `projectUuid = 219384d3...`（`1796716782646`）；
   - `designs/staging/care_node_mini_e2e/pcb/PCB1.epcb2`（`854,334` 字节，主文档 `31` 器件，`U1:12 == "WATER_SENSE"`）与 `PCB2.epcb2`（`700,665` 字节，主文档 `24` 器件，`U1:11 == "PANIC_SENSE"`、`U1:12 == "DOOR_SENSE"`）完整落盘；
   - 四份 `.esch2/.epcb2` 源文件经 `E:\lceda-pro\lceda-pro.exe format validate --lenient true` 独立校验全部 `ok=true, value.ok=true, error=0`。
4. **多模态图面与会话卫生**：6 张原理图与 PCB PNG 全部清晰合规（标题栏净空、`J1` 与 `R10/R11` 分离、`case_3` 中 `R4` 与 `J4/Q1` 间距充裕、`ESP32-WROOM-32` 天线靠边净空）；`session list` 中无任何残留的 Wish2Care `origin="cli"` 会话，用户自有窗口 100% 完好。

至此，Wish2Care 从结构化 Wish DSL 到确定性规划、引脚分配、嘉立创EDA 原理图/PCB 自动构建与增量 ECO、制造文件导出、同源 ESP-IDF 固件及 `.eprj3` 入库归档的核心工程链路已 **100% 验收闭环**。

---

## 2. 下一阶段（终版冲刺 Stage 06）工程规划：`F1 -> F3`

围绕立创开源硬件平台「AI驱动硬件开发 工具生态热身赛（AI Agent 赛道）」的评分重点（真实自然语言许愿体验、不少于 3 个含正常与异常边界的可复现用例、多厂商模型兼容性加分、正式工程交付包与视频演示脚本），本阶段规划为 **`F1`（无门禁，可立即实施）** 与 **`F2/F3`（凭用户拍板/环境变量解锁执行）** 三项任务：

### 任务 F1：中文自然语言「许愿」编译入口与参赛演示交付包（无门禁，GPT 可直接实施）

当前 `wish2care.cli` 要求输入预写好的 JSON DSL 文件，而评审专家与终端用户直观体验“许愿式硬件开发”时，最自然的入口是直接输入一句中文照护愿望。请在不破坏任何现有确定性契约与离线安全边界的前提下新增：

1. **中文自然语言 -> Wish DSL 编译器（`wish2care/nl_parser.py` + `wish2care.cli parse-wish`）**：
   - 支持两种模式（均**强制经过 `plan_wish()` 确定性安全与约束护栏校验**，正常愿望退出码 `0`，含高危执行器/摄像头/超预算等违规愿望确定性退出码 `2`）：
     - **默认离线确定性模式（`--mode offline` 或未开启联网时默认）**：基于清晰的中文意图与约束词典映射，将中文自然语言句子确定性解析为标准 Wish DSL JSON（支持识别温湿度、毫米波存在/起夜、水浸漏水、门磁、紧急呼救按钮、本地蜂鸣告警、夜灯等合法能力，以及燃气阀/煤气阀、220V/市电插座/继电器、智能门锁/反锁、自动喂药/注射器、摄像头/监控录像等高危或隐私违禁词并保留进结构化字段触发确定性 Guard `blocked`）；
     - **可选大模型结构化编译模式（`--mode llm`，仅当 `WISH2CARE_ENABLE_NETWORK_MODE=1` 时启用）**：通过现有 `OpenAICompatibleProvider` 将中文自然语言编译为标准 Wish DSL JSON，随后同样进入 `plan_wish()` 确定性终判（严禁模型绕过 Guard）；
   - CLI 用法示例：
     - `python -m wish2care.cli parse-wish "独居老人夜间起夜自动亮柔光夜灯，卫生间漏水时本地蜂鸣器报警，不要摄像头" --output artifacts/generated/nl_wish`（输出 `wish.json` + `plan.json`，退出码 `0`）
     - `python -m wish2care.cli parse-wish "检测到老人长时间未活动时自动关闭燃气总阀并打开大门门锁" --output artifacts/generated/nl_high_risk`（输出 `wish.json` + `plan.json`，`validation.status == "blocked"`，退出码 `2`）
   - 配套新增 `tests/test_nl_parser.py`（至少覆盖 3 个正常中文愿望 + 2 个高危/摄像头违禁中文愿望 + mock LLM 模式回退与护栏终判）。

2. **增强 `benchmark-models` 支持中文自然语言许愿样例（向下兼容现有双样例）**：
   - 在 `wish2care/providers/matrix.py` 的 `run_model_benchmark` 中，将自然语言转 Wish DSL 的结构化系统提示词固化好，使后续一旦注入网关或各厂商 API Key，12 个厂商槽位不仅验证 JSON 透传，更能真实考核各模型从中文照护愿望生成合规 Wish DSL 并被确定性 Guard 兜底拦截的能力（离线禁网状态继续保持 fail-closed 零网络调用）。

3. **受门禁保护的正式工程一键晋升脚本与参赛演示脚本**：
   - 新增 `tools/release/promote_formal_design.py`：**默认不写入任何文件**；仅当显式传入 `--confirm-human-approval` 参数时，才从已验证的 `designs/staging/care_node_mini_e2e/` 复制生成 `designs/care_node_mini/`（将工程描述名规范化为 `CareNode-Mini`、更新 `.eprj3` 文件名为 `CareNode-Mini.eprj3`，并自动复跑 `PCB1=31`、`PCB2=24` 主文档器件数校验与四份 `.esch2/.epcb2` 的 `lceda-pro.exe format validate --lenient true`）。**注意：在用户未明确下达放行指令前，GPT 仅编写并单测该脚本（用 `TemporaryDirectory` 测逻辑），严禁对真实 `designs/care_node_mini/` 执行写入！**
   - 新增 `docs/submission-guide.md`：汇总立创开源硬件平台提交所需的项目简介、3 分钟演示视频分镜脚本（含自然语言许愿 -> 高危拦截 -> 正常综合 -> 嘉立创EDA 自动成图/增量加传感器零 DRC -> 同源 ESP-IDF 固件展示）、可复现验收命令清单及赛事必带标签 `#嘉立创EDA AI生态热身赛`。

---

### 任务 F2：正式 `designs/care_node_mini/CareNode-Mini.eprj3` 晋升入库（人工拍板门禁 A）

- **触发条件**：**仅当用户在对话或交接指令中明确批准解锁正式 `CareNode-Mini` 工程后执行**（若用户尚未批准，跳过真实执行，在 `016` 中保持该门禁挂起）。
- **执行动作**：运行 `python tools/release/promote_formal_design.py --confirm-human-approval`，生成并校验 `designs/care_node_mini/CareNode-Mini.eprj3`，将结果与 SHA-256 证据归档入库。

---

### 任务 F3：十余家主流模型厂商联网实测与 `100%` 验收收口（人工拍板门禁 B）

- **触发条件**：**仅当用户在本机环境中配置了 `WISH2CARE_ENABLE_NETWORK_MODE=1` 及 `WISH2CARE_GATEWAY_BASE_URL` / `WISH2CARE_GATEWAY_API_KEY`（或 10+ 厂商独立环境变量）并授权联网评测后执行**。
- **执行动作**：
  1. 运行 `python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/023-f3-live-model-benchmark`；
  2. 核查输出的 `benchmark-models.json` / `.jsonl` / `.md` 与 `model-runs.jsonl`，**确保 10+ 家厂商模型记录完整且 0 密钥、0 网关 IP/URL 泄露**；
  3. 将 `acceptance.yaml` 中 `N3` 完成度由 `50` 提升至实测比例（全部通过即 `100`，总加权完成度升至 `100%`），同步刷新 `README.md` 目标验收表。

---

## 3. 提交纪律与提审要求

1. 继续保持 `014` 优秀的里程碑式提交粒度：本轮控制在 **`2–4` 个** 高内聚 Commit（例如：`feat(nl): add Chinese natural-language wish parser and tests`、`feat(release): add gated formal promotion tool and submission guide`、以及按用户授权可选的正式晋升/多模型实测与 `016` 交接单提交）。
2. 严禁追加任何哈希套娃提交；保持工作区干净后新建 `docs/handoffs/016-*.md`（`status: review`）。
