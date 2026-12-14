# Wish2Care 双 Agent 交接总线与阶段流转规范

本文件是仓库内所有 AI Agent、自动化脚本和协作者的最高工作边界。

- **研发主线固定**：**Gemini 4（Antigravity）负责全局/阶段规划与全部独立审核（架构拆解、验收契约定义、实机复验、数据手册与原理图/PCB 视觉把关），GPT（Codex）负责全部工程实现（业务代码、工具脚本、EDA 自动化与测试交付），确定性代码与嘉立创EDA内核负责电气与安全规则终判。**
- **流转机制固定**：**Gemini 4 与 GPT 之间统一通过 `docs/handoffs/NNN-*.md` 交接文档进行异步工作流流转**（用户无需手工搬运长提示词，只需通知对应 Agent 读取最新交接文档即可接棒）。

任何 Agent 启动任务的第一步，必须先读取本文件、`docs/workflow.md` 以及 `docs/handoffs/` 下**编号最大（最新）**的一份交接文档，核对当前所处状态与接手人是否为自己。

---

## 1. 阶段状态机与推进顺序

阶段文档只能使用以下 6 种状态，严格单向闭环流转：

- `planned`：已由 Gemini 4 定义阶段架构目标与验收标准，待 GPT 启动实施；
- `in_progress`：GPT 正在实施工程开发或执行修复；
- `review`：GPT 已完成本轮开发、自测留证与 Git Commit，挂起等待 **Gemini 4** 独立审核；
- `changes_requested`：**Gemini 4** 审核发现阻塞缺陷、环境不兼容或证据缺失，出具修复清单退回 **GPT** 返工；
- `accepted`：**Gemini 4** 实机独立复核通过（关键节点含用户拍板），并在新交接单中直接签发下一阶段工程规划移交 **GPT**；
- `blocked`：存在外部依赖缺失、安全红线冲突或必须由用户先行拍板的事项。

```text
[Gemini 4 签发规划单 NNN (accepted/planned)]
                   │
                   ▼
       [GPT 工程实现 (in_progress)] ──(代码+证据+Commit)──► [GPT 提审单 NNN+1 (review)]
                   ▲                                                      │
                   │                                                      ▼
                   ├──(发现阻塞问题: changes_requested)─── [Gemini 4 独立实机审核 & 规划]
                   │                                                      │
                   └──────(审核通过 + 签发下一阶段规划单 NNN+2: accepted)──┘
```

项目总体工程演进路线图（由 Gemini 4 动态规划维护）：

```text
[v0.3 基线已封版通过 (001-020: accepted, CareNode-Mini 归档保留)]
  -> Overnight Sprint A (021 -> 022): 夜间五里程碑连续施工 M1~M5 (一次贯通 30/48 项无 GUI 阻塞核心任务):
       * M1 (E0: T-001~T-004): GitHub CI 推绿 + D:\Wish2Care_Toolchains 六大外部工业工具链底座
       * M2 (E1: T-005~T-010): 36颗 lceda-std.elib 只读对账器件库 + 多板 CircuitGraph IR + 三大模拟/UPS/总线子电路库
       * M3 (E2+E3几何: T-011~T-015, T-016a, T-017): Z3 形式化多板拆分/引脚/SMT换料费寻优 + ngspice 闭环验证 + 帕累托三方案 + Shapely/A* 离线自动布局布线几何内核
       * M4 (E5: T-028~T-032): 离线 .epcb2 解析器 + 跨域静默缺陷猎手 (SBH-001~010，含实抓 v0.3 直流蜂鸣器旧 Bug)
       * M5 (E6: T-033~T-039): 双目标 care_hal + 六大物理闭环 C99 生产固件 + GCC 15.2 单测 + PlatformIO 真实编译三板 ESP32 .elf/.bin
  -> Daytime Sprint B (023 -> 024): [Human Gate 1 确认帕累托定型] + E3/E4 嘉立创EDA 4.1.126 实机生成「三板一面板」(DSN->FreeRouting->SES + 双面铺铜 + DRC自愈 + 制造/3D导出) [Human Gate 2]
  -> Finale Sprint C (025 -> 036): E7 五幕混合信号剧场 + 首调台 Workbench v4 + 洁净室重构与工业美学升级 (033 -> 036 R6: 14/14 门禁、627+10 单测、9页SCH+3板PCB原生严格零DRC零飞线，已封版归档于 main@e68242d)
  -> Wish2Care 3.0 协同设计编译器演进主线 (详见 docs/v3-master-blueprint.md，保持 v0.3 与 v2.0 R6 双基线只读防退化):
       * Phase 3A (038 -> 039: M0 + M1): M0 跨域真相校准、原生 .epcb2 变异 SBH-001..011、有源/无源蜂鸣器与 LEDC 定时器虚拟验证契约、care_occupancy_governor 三态占用与可实例化 C99 核心、NGSPICE-Q1 状态接力资格与 CAD-Q1/Q2 嘉立创EDA 4.1.126 原生从零建图资格预研 + M1 CareIntentContract、16 个 TypedModuleBlock 与 Z3/MaxSMT 参数化多板综合器 (T1..T4 + 三档报价 + 多拓扑固件编译)
       * Phase 3B (M2): .epcb2 物理电路反向提取与 ngspice CLI <-> 同源 C99 多速率双向混合信号联合仿真 (R22 误装反例 + 动态负载反馈 + CT/EOLR 时序耦合)
       * Phase 3C (M3): Native-First 十步建图、六步宏块布局、通道容量预筛、动态预补偿 FreeRouting 与跨层 GND 零浮铜门禁 (T1/T2/T4 新拓扑原生零 DRC 落盘)
       * Phase 3D (M4): MorphECO 异构换芯 (SHT30 -> HDC1080 四层行为等价与临界区反例) + XH 2.50mm / 声学换型 DFM 自愈 (lockedDelta == 0)
       * Phase 3E (M5): Workbench v5 同前端双底座 (无私钥 Merkle 双生包 + 127.0.0.1 实时 Studio) + G01..G12 参数化门禁 + 多厂商陌生需求终测与赛事收官 [Human Gate]
```

---

## 2. 研发双轨权限边界 vs 运行时模型兼容层

### 2.1 仓库研发期权限红线（谁能写什么）

| 协作角色 | 核心职责 | 允许写入的路径与动作 | 严禁越界的红线 |
|---|---|---|---|
| **Gemini 4（Antigravity，阶段规划与独立审核方）** | **规划**：制定后续阶段路线图、模块接口契约、器件选型边界、版图几何规范与量化验收标准；<br>**审核**：源码/脚本缺陷审计、默认终端独立复跑、数据手册核对、原理图/PCB 导出 PNG 视觉审查、赛事合规把关 | `docs/handoffs/NNN-*.md`（签发审核结论与下一阶段规划单，回写前序交接单状态为 `accepted` / `changes_requested` / `blocked`）、`artifacts/*audit*/` 只读核验证据，以及治理与总体规划规范文档（`AGENTS.md`、`docs/workflow.md`、`docs/handoff-template.md`、`docs/architecture.md`、`docs/v2-master-blueprint.md`、`docs/v2-long-horizon-wbs.md`、`docs/v3-master-blueprint.md`） | **严禁直接新增或修改业务工程代码**（`wish2care/`、`eda_adapter/`、`firmware/`、`tools/`、`tests/`）**及任何嘉立创EDA `.eprj3` 工程**；实机核验与选型探针只允许执行只读命令或输出至仓库外沙箱 |
| **GPT（Codex，工程实现方）** | 按 Gemini 4 签发的阶段规划编写业务与工具代码、修复缺陷、调用嘉立创EDA CLI/Bridge 生成与验证工程、编写自动化测试与发布文档 | `wish2care/`、`eda_adapter/`、`firmware/`、`tools/`、`tests/`、`config/`、项目文档、`artifacts/`、经批准的 EDA 工程、`docs/handoffs/NNN-*.md`（置为 `in_progress` / `review`）；本机外部工具链统一落盘于 `D:\Wish2Care_Toolchains\`（备选 `E:\Wish2Care_Toolchains\`） | **严禁自行将 `review` 改为 `accepted`**；严禁脱离当前交接单规划擅自跨越阶段；严禁绕过确定性 Guard；**严禁向 `C:` 盘安装外部工具链、全局 pip 包或 `~/.platformio` 缓存**；严禁破坏已归档的 `designs/care_node_mini/CareNode-Mini.eprj3`；未经用户与前序规划单明确放行，严禁创建或覆盖正式 `designs/care_mesh_pro/CareMesh-Pro.eprj3` |
| **确定性代码与嘉立创EDA内核** | 预算、电压/功耗、`locked` 锁定约束 Diff、ERC/DRC、格式校验、高危执行器阻断 | 返回结构化判定与退出码 | 任何大模型输出均不能覆盖确定性规则报错 |

### 2.2 软件运行时模型路由（面向赛事十余家厂商兼容性加分）

仓库研发分工（Gemini 4 规划与审核 + GPT 工程实现）不限制 Wish2Care 软件自身运行时的模型兼容性：
- 运行时子角色（见 `config/model-routing.yaml` 与 `wish2care/model_router.py`）保留严格动作护栏（审查类角色 `can_write_eda: false`，`eda_agent` 强制 `requires_guards: true`）；
- 底层 Provider 支持统一 **OpenAI-Compatible + 原生多厂商适配**（见 `config/provider-matrix.json`），允许用同一作品版本与同一组标准测试样例实测验证十余家主流模型厂商并留存脱敏运行日志。

---

## 3. 交接文档总线操作规程（每次接棒必守）

1. **接棒自检**：先运行 `git status` 确认工作区洁净，阅读编号最大的 `docs/handoffs/NNN-*.md`，确认交接对象是自己。
2. **GPT 工程实施与提审规程**：
   - 按最新 Gemini 规划单中签发的实施清单（可包含单个任务或按顺序衔接的 `M1 -> Mn` 多子里程碑，存在前置修复项时须先通过前置自检断言再进入后续里程碑）逐项实现，严格遵守第 4 节**闭环驱动的适度粒度 Git Commit 规范**（既禁止赛末一次性巨型提交，也**严禁短时间高频刷屏式试错提交**）；
   - 自测全部通过后，新建下一编号 `docs/handoffs/NNN-*.md`（`交接类型: engineering_implementation (GPT -> Gemini)`，`状态: review`），写明修改文件、复现命令、JSON/SHA-256 证据路径及导出的原理图/PCB PNG 路径，提交 Git 保持工作区干净后结束回合。
3. **Gemini 4 独立审核与下一阶段规划规程**：
   - 读取 GPT 提交的最新 `review` 交接单，在本机默认环境（Windows PowerShell 5.1 + 标准 Python + 只读 CLI/Bridge 探针）独立复验，核对数据手册与 PNG 渲染图；
   - 回写更新该份 GPT 交接单的状态与第 8 节「独立审核结论」，同时新建下一编号交接单 `docs/handoffs/(NNN+1)-gemini-audit-and-plan-*.md`（`交接类型: audit_and_stage_plan (Gemini -> GPT)`）：
     - **若审核通过（无阻塞问题）**：将状态置为 `accepted`，将非阻塞优化点与**下一工程阶段的完整架构设计、子任务拆解、器件/几何约束及量化验收断言**写入第 7 节，直接移交 GPT 开工；
     - **若存在阻塞缺陷**：将状态置为 `changes_requested`（或 `blocked`），在第 6、7 节给出精确到文件与行号的修复清单及回归要求，移交 GPT 修复重审；
   - 将交接文档与只读核验证据提交 Git，保持工作区干净后结束回合。
4. **人工拍板门禁（Human Gate）**：首次创建/修改正式 `CareNode-Mini` `.eprj3` 工程、修改已锁定硬件约束（板框/逻辑电压等）、调整安全红线或对外提交参赛作品前，必须在交接单中获得用户明确确认。
5. **向用户汇报的统一格式**：每次回合结束向用户简明汇报 4 句话——**① 本轮完成了什么、② 最新交接单路径与当前状态、③ 是否有需用户拍板的事项、④ 下一步可直接让哪个 Agent（GPT 或 Gemini 4）读取该交接单接手**。

---

## 4. 闭环验证驱动的适度粒度 Git Commit 规范（禁绝试错刷屏与套娃提交）

赛事核查的是“清晰、高信噪比、里程碑式的真实研发演进记录”，**不是比拼 Commit 数量**。严禁在未跑通真实闭环前边试错边频繁 Commit，也严禁在几分钟内把同一功能切碎成大量微型提交。所有 Agent 写入仓库必须严格遵守以下四条准则：

1. **严禁提交“调试与试错中间态”（No Trial-and-Error / Debugging Commits）**：
   - 在联调嘉立创EDA CLI/Bridge、调整原理图/PCB 几何布局、处理异步等待或消解 ERC/DRC 违例时，**所有实验性改动、坐标微调与反复重跑必须在本地工作区完成闭环验证**；
   - **只有当该子目标在真实目标环境中完整跑通收敛（例如真实 EDA 导入/布线/DRC 达标且单元测试全绿）后，才允许整理提交 1 个干净的 Commit**。严禁出现“改几行跑一次失败 → 提交一个 `fix` → 几分钟后再改几行又提交一个 `fix`”的连续试错刷屏。
2. **内聚合一与硬性数量上限（Cohesive Feature Commits & Hard Caps）**：
   - **禁止人为切碎**：同属一个子功能的“数据结构 + 核心逻辑 + CLI 接线 + 对应单元测试”**必须合并为 1 个完整内聚的功能 Commit**，严禁在数分钟内拆成多个间隔几十秒的碎片提交；
   - **严格控制每阶段提交数**：
     - **单个里程碑（如 `M1`）控制在 `1–2` 个代码 Commit + 最多 `1` 个定版证据 Commit（合计 `1–3` 个）**；
     - **一整轮交接开发周期（即使包含 `M1–M5` 多个里程碑）总 Commit 数严格控制在 `5–12` 个以内**，严禁单轮产生数十个同质化 `fix(...)` 提交。
3. **废除“为记录 Commit Hash 而反复套娃提交”（No Bookkeeping Hash Ping-Pong）**：
   - 交接文档（`docs/handoffs/`）与 `sha256-manifest.json` 只需指向本阶段最后一个**业务代码 Commit** 的哈希即可；
   - **严禁**为了把交接文档自身哈希写进文档或反复刷新清单 `gitDirty`/`gitCommit` 字段，而连续追加 `link handoff commit`、`refresh manifest`、`record final commit` 等纯账务套娃提交。阶段收尾的所有定版证据与交接文档应合并为 **1 个收尾 Commit** 一步到位。
4. **临时重跑目录清理与精确路径暂存（Workspace Hygiene）**：
   - 联调期间产生的 `*-rerun-*`、`*-temp-*` 等多次尝试目录，必须在定版提交前清理干净，每个里程碑最多只保留 **1 份最终通过的基准证据目录**入库；
   - 提交时继续使用精确路径 `git add <明确文件路径...>`（或 `git commit -m "..." -- <文件路径...>`），**严禁盲目执行 `git add .` 或 `git add -A`**；提交信息采用 `<type>(<scope>): <完整功能或根因总结>`，禁止使用含糊描述。
5. **独立审核挂钩**：
   - Gemini 4 每轮审核必查 `git log --oneline`；无论“整项目仅单次巨型打包”还是“短时间内数十次试错刷屏提交”，均视为研发规范不合规。

---

## 5. 安全与赛事合规红线

- **高危执行器硬阻断**：燃气阀、市电开关、门锁、自动给药及其他可能危及人身/财产安全的执行器，未经独立安全评审、器件级验证与人工批准前一律阻止。
- **严禁假跑与越界宣称**：不得用模型推理替代 ERC/DRC、功耗、耐压、热与制造审核；不得宣称医疗或消防认证；不得使用预设结果代替嘉立创EDA真实运行。
- **密钥与隐私零入库**：API Key 仅通过本机环境变量注入；模型运行记录须保留厂商、模型名称及版本、输入样例、运行命令与摘要，严禁提交密钥、家庭地址或原始传感器隐私数据。
- **赛事规范**：中文 `README.md`、目标验收表及演示视频简介须完整保留 `#嘉立创EDA AI生态热身赛`，确保核心立项目标加权完成度可被自动化核验且稳定高于 80%。
