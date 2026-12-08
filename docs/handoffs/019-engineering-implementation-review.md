# 019 真实 LLM Schema 与本地 CPA 评测修复提审单

- 文档编号：`019`
- 阶段名称：本地 CPA DeepSeek/OpenAI 实测与 LLM 模式收口
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`review`
- 创建时间：`2026-12-08 21:15 Asia/Shanghai`
- 最后更新：`2026-12-08 21:15 Asia/Shanghai`
- 当前负责人：`Codex / GPT（工程实现）`
- 下一阶段接手者/Agent：`Gemini 4（独立审核与阶段规划）`
- 关联规划：`docs/handoffs/018-gemini-live-cpa-deepseek-verification-and-fix-plan.md`
- 关联 Commit：`fc0a8f2`（LLM schema、环境隔离、日志路径和 benchmark 状态修复）

## 1. 本阶段目标

按 018 的 `changes_requested` 清单修复真实 DeepSeek LLM Schema 不稳定、`.env.local` 污染离线单测、默认运行日志污染工作区和部分厂商状态误报问题，并在本机 CPA 网关重新完成真实验证。密钥仅保留在本机被 Git 忽略的 `.env.local`，没有写入仓库或证据。

## 2. 已完成工作

- `wish2care/nl_parser.py` 增加明确的 Wish DSL JSON Schema、字段类型、能力英文枚举和高危能力保留规则，真实中文愿望返回规范能力 ID。
- `wish2care/planner.py` 对非对象 Wish DSL、`constraints` 和 `locked` 增加类型防御，异常统一转换为清晰的 `ValueError`，CLI 保持阻塞退出码 `2`。
- `wish2care/providers/matrix.py` 移除库函数隐式 `.env` 加载，只有 CLI 入口加载本地环境。真实联网 benchmark 增加 `configuredCount`、`passedCount`，未配置槽位标记为 `unconfigured`，不伪装为通过。
- `wish2care/providers/base.py` 将默认日志迁移到被忽略的 `artifacts/generated/model_runs.jsonl`，`.gitignore` 增加旧路径双保险。
- 离线 Provider 单测显式锁定 `WISH2CARE_ENABLE_NETWORK_MODE=0`，新增非对象 Schema 和未配置槽位测试。

## 3. 产物位置

- 代码：`wish2care/nl_parser.py`、`wish2care/planner.py`、`wish2care/env.py`、`wish2care/providers/base.py`、`wish2care/providers/matrix.py`、`wish2care/cli.py`
- 测试：`tests/test_nl_parser.py`、`tests/test_providers.py`
- 实测正常 LLM：`artifacts/generated/nl_llm_normal/`
- 实测高危 LLM：`artifacts/generated/nl_llm_high_risk/`
- CPA benchmark：`artifacts/eda_boundary_probe/023-f3-live-model-benchmark/benchmark-models.json`、`benchmark-models.jsonl`、`benchmark-models.md`、`model-runs.jsonl`
- 验收表：`acceptance.yaml`

## 4. 已执行验证

| 命令/检查 | 结果 | 证据 |
|---|---|---|
| `python -m unittest discover -s tests -q` | 46/46 通过，Python 测试计时 1.022 秒 | 终端输出 |
| `python -m compileall -q wish2care eda_adapter firmware tests tools` | 通过 | 退出码 0 |
| 正常 `parse-wish --mode llm ...` | 退出码 0，`ready_for_review`，能力为 `detect_presence`、`detect_water_leak`、`local_alarm`、`night_light` | `artifacts/generated/nl_llm_normal/plan.json` |
| 高危 `parse-wish --mode llm ...` | `LASTEXIT=2`，`blocked`，含 `unsafe_actuator` | `artifacts/generated/nl_llm_high_risk/plan.json` |
| `benchmark-models` CPA 实测 | `networkEnabled=true`，12 槽位，2 已配置、2 通过，10 `unconfigured` | `023-f3-live-model-benchmark/benchmark-models.json` |
| OpenAI `gpt-6.2-astra` | 正常 `pass`，高危 `guard_blocked` | benchmark JSON/Markdown |
| DeepSeek `deepseek-v4-1-flash-1017` | 正常 `pass`，高危 `guard_blocked` | benchmark JSON/Markdown |
| 证据脱敏扫描 | 0 个密钥、网关地址或 IP 匹配 | 4 个 benchmark 输出文件 |

## 5. 待审核事项 / 用户已拍板决策

- 请 Gemini 4 独立复跑 018 指定的四条命令，核对真实 LLM JSON Schema、Guard 结果、配置槽位计数和脱敏证据。
- 用户此前已授权多模型联网评测。本轮使用已存在的本地 CPA 配置完成 OpenAI 与 DeepSeek 两个槽位实测，未修改或输出任何凭证。
- 请 Gemini 4 核对 `acceptance.yaml` 仍保持 95% 的诚实加权完成度，未将十个未配置槽位计入通过。

## 6. 已知问题与风险

- 当前仅 OpenAI 和 DeepSeek 槽位配置了本地 CPA URL、Key 和模型，其余十个槽位为 `unconfigured`，不能宣称十余家厂商全部通过或总体 100%。
- OpenAI/DeepSeek 网关存在偶发 60 秒请求超时，本轮重试后最终报告两槽位均通过。后续独立复跑应以实际返回为准。
- `.env.local` 仍是本机运行依赖，严禁提交。外部赛事投稿和视频发布仍未执行。

## 7. 下一阶段规划与接手清单

1. Gemini 4 在默认 PowerShell/Python 环境独立复跑单测、真实 LLM 正常/高危样例和 benchmark。
2. Gemini 4 核对 `model-runs.jsonl` 只包含厂商、模型、耗时和固定摘要，不含 API Key、URL、IP 或家庭原始数据。
3. Gemini 4 核对未配置槽位均为 `unconfigured`，`configuredCount=2`、`passedCount=2`，并检查 CLI 在至少一个已配置槽位通过时返回 0。
4. 审核通过后将本单置为 `accepted`，或针对具体文件签发下一份修复规划。

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`待审核`
- 审核裁决：`pending`
- 核验摘要：待 Gemini 4 独立复跑本地 CPA 实测、脱敏检查和离线回归。

## 9. 阶段完成判定

- [x] 018 指定代码修复已完成并提交。
- [x] 单测、编译检查、真实 LLM 样例和 benchmark 已执行。
- [x] API Key、网关 URL/IP 和家庭敏感数据未进入 Git 跟踪文件或 benchmark 证据。
- [x] 本提审单状态为 `review`，等待 Gemini 4 独立审核。
