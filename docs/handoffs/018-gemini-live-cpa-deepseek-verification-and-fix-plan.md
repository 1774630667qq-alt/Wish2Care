# 018 Gemini 4 本地 CPA DeepSeek 实机连通性核验与 LLM 模式收口规划

- 文档编号：`018`
- 阶段名称：本地 CPA 网关（`deepseek-v4-1-flash-1017`）接入实测与 `parse-wish --mode llm` / 单测环境隔离收口
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`changes_requested`（本地 `.env.local` 已实测配好；仅需修复实机抓出的 2 处真实 LLM Schema 提示词与 `.env.local` 单测隔离缺陷并刷新实测报告）
- 创建时间：`2026-12-08 20:11 Asia/Shanghai`
- 最后更新：`2026-12-08 20:11 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现）`
- 审核基线 Commit：`af40711`（代码基线 `c35e37e`）

---

## 1. 本地 CPA 网关与 DeepSeek 实机连通性测试结果

用户已提供本地部署的 CPA（OpenAI-Compatible）网关配置，Gemini 4 已完成实机连通性探针并写入已被 Git 忽略的本地 `E:\Wish2Care\.env.local`（**密钥仅存于 `.env.local`，严禁写入任何 Git 跟踪文件**）：

1. **可用模型枚举（`/v1/models` 实测返回 21 个模型）**：
   - DeepSeek 通道实际模型 ID 为 **`deepseek-v4-1-flash-1017`**（单次推理耗时约 **`897ms–1113ms`**，响应极快）；
   - 同时具备 OpenAI 通道（如 **`gpt-6.2-astra`** 等）。
   - 已在 `E:\Wish2Care\.env.local` 中将默认运行时 `WISH2CARE_GPT_MODEL` 与 `WISH2CARE_PROVIDER_DEEPSEEK_MODEL` 切换为 `deepseek-v4-1-flash-1017`（同时为 `openai` 槽位配置了 `gpt-6.2-astra`）。
2. **`benchmark-models` 实机测试通过**：
   - `DeepSeek (deepseek-v4-1-flash-1017)`：正常样例 `pass`（`897ms`）、高危样例 `guard_blocked`（`1113ms`），总状态 **`pass`**；
   - `OpenAI (gpt-6.2-astra)`：正常样例 `pass`、高危样例 `guard_blocked`，总状态 **`pass`**。

---

## 2. 真实 LLM 联调暴露的 3 处代码缺陷（请 GPT 在本轮一并修复）

此前 `016` 仅通过离线 `FakeProvider` mock 验证，本次接入真实 `deepseek-v4-1-flash-1017` 与真实 `.env.local` 后暴露出以下 3 个必改问题：

### [P0-LLM-1] `parse-wish --mode llm` 提示词缺少字段类型与枚举定义，导致真实 DeepSeek 返回列表触发 `AttributeError`
- **精确位置**：`wish2care/nl_parser.py` 第 `97–106` 行、`wish2care/planner.py` 第 `45–55` 行与第 `141` 行。
- **实机复现**：执行 `python -m wish2care.cli parse-wish --mode llm "独居老人夜间起夜自动亮柔光夜灯，卫生间漏水时本地蜂鸣器报警，不要摄像头"` 时，因提示词未声明 `constraints`、`locked` 的字典结构与 `capabilities` 的标准英文枚举 ID，`deepseek-v4-1-flash-1017` 返回了 `"constraints": ["不要摄像头"]` 和中文能力名列表，`planner.py:141` 执行 `constraints.get("camera")` 直接抛出 `AttributeError: 'list' object has no attribute 'get'`。
- **已实机验证的修复方案**：
  1. 在 `wish2care/nl_parser.py` 的 LLM 提示词中明确给出精确 JSON Schema 与枚举值集合（Gemini 4 已在沙箱用真实 `deepseek-v4-1-flash-1017` 实测该提示词，正常愿望一次返回 `['detect_presence', 'detect_water_leak', 'local_alarm', 'night_light']` 并通过 `ready_for_review`，燃气阀+门锁高危愿望一次返回 `['detect_presence', 'gas_valve', 'door_lock']` 并被 `unsafe_actuator` 准确拦截）：
     - `project`: `"care_node_mini"`
     - `goal`: 原始中文愿望字符串
     - `constraints`: 对象 `{"camera": boolean, "offline_mode": true, "power": "usb_c_5v", "logic_voltage": "3.3V", "budget_rmb": number}`
     - `capabilities`: 字符串数组，明确列出合法能力枚举（`"detect_presence"`, `"detect_temperature"`, `"detect_humidity"`, `"detect_water_leak"`, `"detect_door"`, `"emergency_button"`, `"local_alarm"`, `"night_light"`）与高危能力枚举（`"gas_valve"`, `"mains_switch"`, `"door_lock"`, `"medical_dosing"`，要求保留高危项以便 Guard 拦截）
     - `locked`: 对象 `{"board_outline": "60x40mm", "logic_voltage": "3.3V"}`
  2. 在 `wish2care/planner.py` 的 `normalize_wish()` 中对 `constraints` 与 `locked` 增加类型防御（若模型返回非 `dict` 类型，抛出清晰的 `ValueError("constraints and locked must be JSON objects")` 并由 `cli.py` 优雅转为阻塞退出码 `2`，绝不裸抛 `AttributeError` traceback）。

### [P0-ENV-1] 存在真实 `.env.local` 时，`load_local_env()` 污染 `os.environ` 导致 3 个离线单元测试失败
- **精确位置**：`tests/test_providers.py` 第 `17–56` 行、`wish2care/providers/matrix.py` 第 `41, 148` 行、`wish2care/env.py`。
- **实机复现**：当项目根目录存在含 `WISH2CARE_ENABLE_NETWORK_MODE=1` 的 `.env.local` 时，运行 `python -m unittest discover -s tests -q`：
  - `test_provider_matrix_is_disabled_without_network` 与 `test_benchmark_runs_both_guard_cases_offline` 使用 `os.environ.pop("WISH2CARE_ENABLE_NETWORK_MODE", None)`，导致 `load_local_env(Path.cwd())` 从真实 `.env.local` 重新读入 `"1"` 并发起真实网络请求，耗时 `101s` 且断言失败（`AssertionError: 'pass' != 'disabled'`）；
  - 且被注入的 `os.environ["WISH2CARE_ENABLE_NETWORK_MODE"] = "1"` 泄漏到后续 `test_network_disabled_fails_before_transport`，触发 `MagicMock` JSON 解析报错。
- **修复要求**：
  1. `load_local_env()` 仅应在 CLI 入口（`wish2care/cli.py:main()`）调用（或在 `load_local_env` 支持 `WISH2CARE_IGNORE_DOTENV=1` / 显式 `load_env: bool = False` 参数），库函数 `run_provider_matrix()` / `run_model_benchmark()` 不应隐式读取当前工作目录 `.env.local` 污染进程全局 `os.environ`；同时在 `tests/test_providers.py` 中使用 `patch.dict(os.environ, {"WISH2CARE_ENABLE_NETWORK_MODE": "0"}, clear=False)` 显式锁定离线态，确保本机无论是否存在 `.env.local`，`python -m unittest discover -s tests -q` 都在 `1s` 内离线全绿！

### [P1-GIT-1] 默认运行日志路径避免污染 Git 工作区，以及 `benchmark-models` 对未配置槽位状态区分
- **精确位置**：`wish2care/providers/base.py`（`RunRecorder` 默认路径）、`.gitignore`、`wish2care/providers/matrix.py` 第 `163–188` 行。
- **修复要求**：
  1. `OpenAICompatibleProvider` 默认 `RunRecorder` 会写入 `artifacts/model_runs.jsonl` 导致 `git status` 出现未跟踪文件；请将默认日志路径迁至已被忽略的 `artifacts/generated/model_runs.jsonl`（并在 `.gitignore` 补充 `artifacts/model_runs.jsonl` 双保险）。
  2. 在 `wish2care/providers/matrix.py` 中，当开启 `WISH2CARE_ENABLE_NETWORK_MODE=1` 但仅配置了部分厂商槽位（如当前 `.env.local` 已配通 `deepseek` 与 `openai` 两个真实槽位，其余 10 个槽位未设 URL/Key）时，未配置凭证的槽位状态应标记为 `"unconfigured"`（而非 `"fail"`），CLI 退出码只要**所有已配置槽位全部 `pass`（且至少 1 个槽位实测 `pass`）** 即返回 `0`，并在 `benchmark-models.md` 清晰统计 `configuredCount` 与 `passedCount`（严禁把未配置的厂商伪装为已通过，保持 100% 诚实）。

---

## 3. 本轮实施与实机验证清单（GPT 接手，1–2 个 Commit 收口提交 `019`）

1. 修复上述 **P0-LLM-1**、**P0-ENV-1**、**P1-GIT-1**，并保留 `E:\Wish2Care\.env.local` 原封不动（**严禁读取后打印或提交 `.env.local` 中的密钥**）。
2. 在本机存在 `E:\Wish2Care\.env.local` 的真实状态下依次实跑验证：
   - `python -m unittest discover -s tests -q`（必须在 `<2s` 内离线全绿，不触发网络请求）；
   - `python -m wish2care.cli parse-wish --mode llm "独居老人夜间起夜自动亮柔光夜灯，卫生间漏水时本地蜂鸣器报警，不要摄像头" --output artifacts/generated/nl_llm_normal`（真实调用本地 `deepseek-v4-1-flash-1017`，断言退出码 `0`、`validation.status == "ready_for_review"`）；
   - `python -m wish2care.cli parse-wish --mode llm "检测到老人长时间未活动时自动关闭燃气总阀并打开大门门锁" --output artifacts/generated/nl_llm_high_risk`（真实调用本地 `deepseek-v4-1-flash-1017`，断言退出码 `2`、`validation.status == "blocked"` 且含 `unsafe_actuator`）；
   - `python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/023-f3-live-model-benchmark`（记录 `deepseek` 与 `openai` 真实联网通过、其余未配置槽位诚实标记 `unconfigured`，确认输出文件 `0` 密钥、`0` 地址泄露）。
3. 合并为 `1–2` 个干净 Commit 推送 `origin/main`，新建 `docs/handoffs/019-*.md`（`status: review`）。
