# Wish2Care 双 Agent 交接总线与阶段流转规范

本文件是仓库内所有 AI Agent、自动化脚本和协作者的最高工作边界。

- **研发主线固定**：**GPT（Codex）负责全部工程实现，Gemini 4（Antigravity）负责全部独立审核与多模态把关，确定性代码与嘉立创EDA内核负责电气与安全规则终判。**
- **流转机制固定**：**GPT 与 Gemini 4 之间统一通过 `docs/handoffs/NNN-*.md` 交接文档进行异步工作流流转**（用户无需手工搬运长提示词，只需通知对应 Agent 读取最新交接文档即可接棒）。

任何 Agent 启动任务的第一步，必须先读取本文件、`docs/workflow.md` 以及 `docs/handoffs/` 下**编号最大（最新）**的一份交接文档，核对当前所处状态与接手人是否为自己。

---

## 1. 阶段状态机与推进顺序

阶段文档只能使用以下 6 种状态，严格单向闭环流转：

- `planned`：已定义阶段目标与验收标准，尚未开始实施；
- `in_progress`：GPT 正在实施工程开发或执行修复；
- `review`：GPT 已完成本轮开发、自测留证与 Git Commit，挂起等待 **Gemini 4** 独立审核；
- `changes_requested`：**Gemini 4** 审核发现缺陷、环境不兼容或证据缺失，已出具修复清单退回 **GPT** 返工；
- `accepted`：**Gemini 4** 实机独立复核通过（关键节点含用户拍板），准许 **GPT** 进入下一阶段；
- `blocked`：存在外部依赖缺失、安全红线冲突或必须由用户先行拍板的事项。

```text
[GPT 实施: in_progress] ──(提交代码+证据)──► [GPT 提审单 NNN: review]
        ▲                                              │
        │                                              ▼
        ├──(退回返工: changes_requested)── [Gemini 4 独立实机审核单 NNN+1]
        │                                              │
        ▼                                              ▼
[GPT 下一阶段 NNN+2] ◄────(放行并签发新任务: accepted)──┘
```

项目总体工程演进主线：

```text
01 需求与愿望 DSL 骨架 (001: accepted)
  -> 02 EDA CLI 与双通道边界探测 (002-003: accepted，遗留修复项并入 004 审查单)
  -> 03 工具链加固、多厂商模型底座与 eda_adapter 临时探针闭环 (004 已签发任务 -> 待 GPT 执行 005)
  -> 04 器件精确选型、数据手册复核与电气约束固化
  -> 05 CareNode-Mini 正式 EDA 工程生成与增量改版验证
  -> 06 非空 ERC/DRC、全套制造文件导出与原理图/PCB PNG 视觉审查
  -> 07 十余家模型兼容实测、实物/固件联调与参赛发布
```

---

## 2. 研发双轨权限边界 vs 运行时模型兼容层

### 2.1 仓库研发期权限红线（谁能写什么）

| 协作角色 | 核心职责 | 允许写入的路径与动作 | 严禁越界的红线 |
|---|---|---|---|
| **GPT（Codex，工程实现方）** | 需求/架构落地、编写业务与工具代码、修复缺陷、调用嘉立创EDA CLI/Bridge、编写测试与发布文档 | `wish2care/`、`eda_adapter/`、`firmware/`、`tools/`、`tests/`、`config/`、项目文档、`artifacts/`、经批准的 EDA 工程、`docs/handoffs/NNN-*.md`（置为 `in_progress` / `review`） | **严禁自行将 `review` 改为 `accepted`**；严禁绕过确定性 Guard；未经用户与前序交接单明确放行，严禁创建或修改正式 `CareNode-Mini` 工程 |
| **Gemini 4（Antigravity，独立审核方）** | 源码/脚本缺陷审计、默认终端独立复跑、器件数据手册核对、原理图/PCB 导出 PNG 视觉审查、赛事合规审查 | `docs/handoffs/NNN-*.md`（创建审查交接单，回写前序交接单状态为 `accepted` / `changes_requested` / `blocked`）、`artifacts/*audit*/` 只读核验证据，以及用户授权的治理规范文档 | **严禁直接新增或修改业务工程代码**（`wish2care/`、`eda_adapter/`、`firmware/`、`tools/`、`tests/`）**及任何嘉立创EDA `.eprj3` 工程**；实机检验只允许只读命令或输出至仓库外沙箱 |
| **确定性代码与嘉立创EDA内核** | 预算、电压/功耗、`locked` 锁定约束 Diff、ERC/DRC、格式校验、高危执行器阻断 | 返回结构化判定与退出码 | 任何大模型输出均不能覆盖确定性规则报错 |

### 2.2 软件运行时模型路由（面向赛事十余家厂商兼容性加分）

仓库研发分工（GPT 实现 + Gemini 审核）不限制 Wish2Care 软件自身运行时的模型兼容性：
- 运行时子角色（见 `config/model-routing.yaml` 与 `wish2care/model_router.py`）保留严格动作护栏（审查类角色 `can_write_eda: false`，`eda_agent` 强制 `requires_guards: true`）；
- 底层 Provider 支持统一 **OpenAI-Compatible + 原生多厂商适配**，允许用同一作品版本与同一组标准测试样例实测验证十余家主流模型厂商并留存运行日志。

---

## 3. 交接文档总线操作规程（每次接棒必守）

1. **接棒自检**：先运行 `git status` 确认工作区状态，阅读编号最大的 `docs/handoffs/NNN-*.md` 第 5、6、7 节，确认交接对象是自己。
2. **GPT 实施与提审规程**：
   - 按上份 Gemini 审查单第 7 节「下一步接手清单」逐项实现，每个独立功能点留下真实连续的 Git Commit（严禁截止前一次性堆砌提交）；
   - 自测通过后，新建下一编号 `docs/handoffs/NNN-*.md`（`交接类型: engineering_implementation (GPT -> Gemini)`，`状态: review`），写明修改文件、复现命令、JSON/SHA-256 证据路径及导出的原理图/PCB PNG 路径，提交 Git 使工作区保持干净后结束回合。
3. **Gemini 4 独立审核与签发规程**：
   - 读取 GPT 提交的最新 `review` 交接单，在本机默认环境（Windows PowerShell 5.1 + 标准 Python + 只读 CLI/Bridge 探针）独立复验，核对数据手册与 PNG 渲染图；
   - 回写更新该份 GPT 交接单的状态与第 8 节「独立审核结论」，同时新建下一编号审查交接单 `docs/handoffs/(NNN+1)-gemini-audit-*.md`（`交接类型: independent_audit (Gemini -> GPT)`）：
     - 若放行：状态置为 `accepted`，在第 7 节直接签发下一阶段的明确工程任务与验收断言；
     - 若退回：状态置为 `changes_requested`（或 `blocked`），在第 6、7 节给出精确到文件与行号的缺陷清单与回归要求；
   - 将交接文档与只读核验证据提交 Git，保持工作区干净后结束回合。
4. **人工拍板门禁（Human Gate）**：首次创建/修改正式 `CareNode-Mini` `.eprj3` 工程、修改已锁定硬件约束（板框/逻辑电压等）、调整安全红线或对外提交参赛作品前，必须在交接单中获得用户确认。
5. **向用户汇报的统一格式**：每次回合结束向用户简明汇报 4 句话——**① 本轮完成了什么、② 最新交接单路径与当前状态、③ 是否有需用户拍板的事项、④ 下一步可直接让哪个 Agent（GPT 或 Gemini 4）读取该交接单接手**。

---

## 4. 安全与赛事合规红线

- **高危执行器硬阻断**：燃气阀、市电开关、门锁、自动给药及其他可能危及人身/财产安全的执行器，未经独立安全评审、器件级验证与人工批准前一律阻止。
- **严禁假跑与越界宣称**：不得用模型推理替代 ERC/DRC、功耗、耐压、热与制造审核；不得宣称医疗或消防认证；不得使用预设结果代替嘉立创EDA真实运行。
- **密钥与隐私零入库**：API Key 仅通过本机环境变量注入；模型运行记录须保留厂商、模型名称及版本、输入样例、运行命令与摘要，严禁提交密钥、家庭地址或原始传感器隐私数据。
- **赛事规范**：中文 `README.md`、目标验收表及演示视频简介须完整保留 `#嘉立创EDA AI生态热身赛`，确保核心立项目标加权完成度可被自动化核验且稳定高于 80%。
