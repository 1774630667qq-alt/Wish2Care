# 006 对 005 阶段的独立审核裁决与后续全局/007 阶段工程规划

- 文档编号：`006`
- 阶段名称：005 独立复核放行与「声明式电路构建器 + 增量保锁闭环」阶段规划
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`accepted`
- 创建时间：`2026-12-06 20:24 Asia/Shanghai`
- 最后更新：`2026-12-06 20:26 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现）`
- 关联 Commit / PR：审核对象 `6726629`..`e553f54`；本阶段规划与证据见本次提交

## 1. 本阶段目标

1. 对 GPT 提交的 `docs/handoffs/005-toolchain-hardening-and-eda-adapter.md` 执行跨终端独立复跑、数据手册参数核对与 `schematic.png` / `pcb.png` 多模态视觉审查，给出正式放行裁决；
2. 同步升级 `AGENTS.md`、`docs/workflow.md` 与 `docs/handoff-template.md`，固化 **「Gemini 4 负责阶段规划与独立审核 ↔ GPT 负责全部工程实现」** 的双轨协同体制；
3. 制定从当前“手工建图探针”迈向最终参赛交付的 **全局四阶段路线图（`007`–`010`）**，并为 GPT 签发下一阶段 **`007`（声明式电路构建器与真实可通电子板增量生成闭环）** 的可执行详细规格书。

## 2. 已完成工作（005 独立审核结论）

- 在本机默认 `Windows PowerShell 5.1.26100.10068` 与无 `pytest` 的 `Python 3.12.10` 环境下独立复跑 `005` 全部检查项，**100% 复现通过**；
- 校验 `artifacts/eda_boundary_probe/005-toolchain-hardening/sha256-manifest.json` 全部 **56 个证据文件 SHA-256 零误差**，`nonempty-probe.json` 稳定载荷摘要一致，`gerber.zip` 内含完整 14 个制板钻孔文件，`pick-and-place.csv` 坐标记录完整；
- 完成 `wish2care/catalog.py` 现有精确器件的数据手册核对与 `schematic.png` / `pcb.png` 视觉审查（详见第 5、6 节）；
- 预先通过只读 Bridge 探明了本机嘉立创EDA `4.1.126` 离线系统库中**可直接命中的嘉立创 SMT 基础库无源器件、防呆立贴连接器及无线主控边界**，为 GPT 下一阶段扫清选型盲区；
- 将 `005` 状态正式更新为 `accepted`，升级工作流文档并签发本规划单。

## 3. 产物位置

- 代码：未修改业务与工具代码（严格遵守 `AGENTS.md` 红线）
- 配置：未修改
- 文档：`AGENTS.md`、`docs/workflow.md`、`docs/handoff-template.md`、`docs/handoffs/005-toolchain-hardening-and-eda-adapter.md`（回写 `accepted`）、`docs/handoffs/006-gemini-audit-and-stage-plan.md`
- 测试数据或生成物：`artifacts/eda_boundary_probe/006-gemini-audit-and-plan/audit-evidence.json`、`artifacts/eda_boundary_probe/006-gemini-audit-and-plan/sha256-manifest.json`
- 视觉审查渲染图：已审阅 `artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe/schematic.png` 与 `pcb.png`

## 4. 已执行验证

| 命令/检查（本机默认环境） | 结果 | 证据或输出位置 |
|---|---|---|
| `python -m compileall -q wish2care tests eda_adapter`（Python 3.12.10） | 通过（exit `0`） | `audit-evidence.json` |
| `python -m unittest discover -s tests -v`（无 `pytest` 环境） | 12/12 通过（0.094s） | `audit-evidence.json` |
| `wish2care.cli plan` 复跑 `night_care` / `add_water_sensor` / `high_risk_request` | 通过（exit `0` / `0` / `2`） | 仓库外沙箱验证通过 |
| `wish2care.cli provider-matrix`（离线 12 厂商槽位检查） | 通过（12 项安全返回 `disabled`） | `audit-evidence.json` |
| `powershell.exe`（5.1）原生复跑 `run-readonly-probe.ps1 -FailOnCheck` | 8/8 检查全 `pass` | `audit-evidence.json` |
| `powershell.exe`（5.1）原生复跑 `preflight.ps1 -RequireWindow` | 11/11 检查全 `pass` | `audit-evidence.json` |
| 校验 `005` 的 56 项 SHA-256 清单、Gerber 14 成员与正负例 DRC 载荷 | 0 误差通过（负例捕获 2 条真实违例并恢复） | `audit-evidence.json` |
| 实测常驻 Bridge `127.0.0.1:49620` 对伪造 `Origin: https://evil.example.com` 响应 | **发现未热重启漏点**（磁盘已修，旧驻留进程仍返回 200） | `audit-evidence.json`（并入 `007` 修复） |
| 只读检索离线系统库基础库阻容、XH 立贴连接器与 ESP32 模组覆盖情况 | 命中 `C23186`/`C21190`/`C14663`/`C15850`/`C146125`/`C146127`/`C82899` | `audit-evidence.json`（供 `007` 直接采用） |

## 5. 数据手册与 PNG 视觉审查意见（`datasheet_reviewer` + `pcb_visual_reviewer`）

### 5.1 器件数据手册复核结论
1. **`C167321`（`918-418K2023S40001`，16P Type-C 母座，Extended Part，3A）**：封装与 3A 额定值满足 5V 低压供电需求；但 **Type-C 受电端（Sink）规范强制要求 `CC1(A5)` 与 `CC2(B5)` 各独立接一颗 `5.1kΩ` 下拉电阻到 `GND`**，且 `A4/A9/B4/B9` 四脚并联 `VBUS`、`A1/A12/B1/B12` 四脚并联 `GND`。`005` 探针将 `CC1/CC2` 悬空且仅连了 A 面电源脚，若使用 C-to-C 线或反插将无法取电。
2. **`C6186`（`AMS1117-3.3`，SOT-223，Basic Part，1A）**：典型压差约 `1.1V–1.3V`（`5V -> 3.3V` 压差余量充足，低压差且低风险），注意 `Pin 2` 与散热大焊盘 `Pin 4` 均为 `VOUT`；**数据手册强制要求输出端配置稳压电容（建议输入 `10µF + 100nF`、输出 `10µF~22µF + 100nF`）**，`005` 探针零电容仅可作 API 连通测试，真实电路必须补齐去耦滤波。
3. **`C77361`（`SHT30-DIS-B2.5KS`，2.4–5.5V I2C 温湿度）**：电压与 `3.3V` 逻辑完全兼容，真实电路中 `SDA`/`SCL` 需配 `4.7kΩ` 或 `10kΩ` 上拉电阻及 `100nF` 旁路电容。
4. **`C255327`（`GSD9605YB-3V2800` 贴片蜂鸣器）**：注意该型号为 **无源电磁式贴片蜂鸣器（额定谐振频率约 2800Hz，线圈阻抗低）**，严禁直接由 MCU GPIO 硬推驱动！真实电路中必须通过 NMOS/NPN 三极管 + 续流二极管驱动，或在纯基础探针中优先验证传感器输入与 LED 指示回路。
5. **`C375449`（`E6C0603YGAC1UDA` 绿光 0603 LED，`Vf≈2V`，`If_max=20mA`）**：接 `3.3V` 串联 `1kΩ` 限流电阻时工作电流约 `1.3mA`，安全可靠；建议将限流电阻从扩展库 `C14676` 替换为**嘉立创 SMT 基础库 `C21190`（`1kΩ 0603 Basic Part`）**以降低贴片换料成本。
6. **主控离线库现实边界（重要规划依据）**：经实机查询确认，嘉立创EDA `4.1.126` 内置离线系统库**不包含** `ESP32-S3-WROOM-1` 裸模组（`C2913198` 等查询均为 `null`），但**原生包含 `ESP32-WROOM-32`（`C82899`，3.0–3.6V，38Pin 邮票孔 Wi-Fi/BLE 模组）**。因此在保持纯 `OFFLINE` 开发模式下，规划采用**可配置硬件 Profile**：默认离线全自动综合 Profile 使用离线库实有且引脚完备的 `ESP32-WROOM-32 (C82899)` 跑通完整主控板生成，同时保留 `ESP32-S3-WROOM-1` 扩展槽位（待本地导入 `.elib` 后启用），既诚实严谨又不卡死研发进度！

### 5.2 原理图与 PCB 渲染图视觉审查结论
- **`schematic.png`**：网表电气连接与图框信息正确，但 `U1` 的 `3V3` 导线与 `D1` 的 `LED_A` 导线**水平横穿了器件符号本体矩形框**。下一阶段构建自动原理图生成器时，必须根据 `SCH_SourcePin.getGeometry` 返回的 `side` 与 `bodyBBox` 先向外引出短引线（stub）再正交走线或使用网络标签（NetFlag）解耦子电路模块。
- **`pcb.png`**：`60×40mm` 板框尺寸精准、DRC 零违例，但 **Type-C 母座 `J1` 摆放在板内 `(350, 500) mil` 处而未贴靠板边**（实物无法插线），且 `nonempty_probe.py:202` 使用了裸数字层号 `1` 而非 `EPCB_LayerId` 枚举。下一阶段自动布局器必须强制接插件贴边摆放，并区分电源线宽（`20–24 mil`）与信号线宽（`10 mil`）。

## 6. 当前遗留的非阻塞风险点（并入 007 处理）

1. **常驻旧 Bridge 进程热更新问题**：本机端口 `49620` 运行的是打 `Origin` 补丁前启动的旧 Node 进程，`start-bridge.ps1` / `preflight.ps1` 直接 `reused: true` 未校验 `Origin` 拦截是否已在运行态生效。
2. **代码结构缺口**：`eda_adapter/nonempty_probe.py` 目前仅是对手工预建好的 `Board2` 执行读取、DRC 与导出，**仓库内尚无“从结构化电路定义自动创建并绘制原理图与 PCB”的 Python 生成器代码**。

---

## 7. 后续全局路线图与下一阶段（`007`）工程实施规划

### 7.1 全局四阶段演进路线图（`007` → `010`）

| 阶段编号 | 阶段主题 | 核心交付目标 | 门禁要求 |
|---|---|---|---|
| **`007`（本轮交由 GPT 实施）** | **声明式电路构建器 `builder` + 可通电最小子板从零自动生成与增量保锁闭环** | 仍面向受控临时工程：用纯 Python 代码从 `CircuitSpec` 一键全新生成合规的「Type-C(含双5.1k CC) + AMS1117(含去耦) + 状态灯」基准板，再自动执行「增量添加水浸接口电路且锁定区零漂移」闭环 | 禁止触碰正式 `CareNode-Mini`；交 Gemini 4 视觉与 DRC 复审 |
| **`008`（下一阶段）** | **Wish DSL -> 电路综合编译器打通 + 首次生成 `CareNode-Mini` 正式工程** | 将 `wish2care.cli` 规划结果自动编译为完整主控+多传感原理图与 `60×40mm` PCB（含蜂鸣器安全驱动级与 SHT30 I2C 上拉），通过人工门禁创建正式工程 | **须先过 User Gate 批准正式工程路径与主控 Profile** |
| **`009`（冲分阶段）** | **十余家主流大模型端到端实测矩阵 + ESP32 离线照护固件协同生成** | 对接多模型网关实测 10+ 家大模型厂商在同一组正常/增量/高危愿望上的端到端表现并留存脱敏日志；同步根据网表引脚自动生成 `firmware/` 引脚配置与离线状态机代码 | 严禁密钥入库；核验软硬件引脚映射 100% 一致 |
| **`010`（收官发布）** | **赛事验收表全量核验（≥90% 达成率）、OSHWHub 材料与演示视频打磨** | 逐项核对 `acceptance.yaml` 与中文 `README.md` 目标验收表，完成演示脚本、异常回滚录屏要点与全仓库可复现性终审 | 最终提交前 User Gate + Gemini 4 终审 |

---

### 7.2 签发给 GPT 的 `007` 阶段详细施工任务单（请新建 `docs/handoffs/007-declarative-builder-and-incremental-eco.md`）

请 **Codex / GPT** 接棒实施以下 4 项任务（按功能点分步提交真实清晰的 Git Commit，**全程仅操作临时工程，严禁创建或修改正式 `CareNode-Mini` 工程**）：

#### 任务 1：修复常驻 Bridge 进程热更新校验（运维安全闭环）
- 更新 `tools/eda_boundary/start-bridge.ps1` 与 `preflight.ps1`：发现已有 `easyeda-bridge` 端口在线时，主动发送一次带测试外部头 `Origin: http://invalid.example` 的探测请求；若未返回 `403`（说明是旧驻留进程），自动安全重启该 Bridge 进程并等待窗口重连，确保本地 `Origin` 拦截在内存中 100% 生效，并在 `preflight` 增加 `bridgeOriginGuard` 检查项。

#### 任务 2：升级 `wish2care/catalog.py` v0.2（引入已实查的离线基础库器件与电路角色）
- 补齐已在本机 `4.1.126` 离线系统库实测存在的精确 C 编号：
  - 基础库无源器件（`Basic Part`）：`cc_pulldown_5k1` -> `C23186`（`5.1kΩ 0603`）、`res_1k_basic` -> `C21190`（`1kΩ 0603`）、`cap_100nf_basic` -> `C14663`（`100nF 50V 0603`）、`cap_10uf_basic` -> `C15850`（`10µF 25V 0805`）；
  - 标准防呆连接器：`water_leak` / `door_contact` / `panic_button` / `night_light` 绑定 `C146125`（`XH-2P立贴`），`mmwave_presence` 绑定 `C146127`（`XH-4P立贴`）；
  - 对 `buzzer`（`C255327`）补充 `requires_driver: True` 元数据标记（防止后续直接连 MCU GPIO）；
  - 为主控增加清晰的离线硬件 Profile 说明（支持显式选用离线库内置的 `mcu_esp32_wroom_32`: `C82899` 作为离线可综合主控，同时保留 `mcu_esp32_s3` 的 `pending-exact-lcsc-id` 契约并附单元测试）。

#### 任务 3：在 `eda_adapter/` 实现可重入的声明式电路与版图构建器（`eda_adapter/builder.py`）
- 将建图能力从一次性手工脚本提炼为可测试、可重跑的 Python 模块（输入结构化 `BoardBuildSpec` -> 在指定临时工程内新建全新的 `Board` / `Schematic` / `PCB` 并自动完成全流程）：
  1. **合规原理图构建**：按精确 `lcsc_id` 放置器件；模块化分区摆放（电源输入区 / 稳压滤波区 / 指示与传感接口区），优先使用电源/网络旗标（`GND`、`VBUS`、`3V3`）减少跨页长飞线，局部连线基于引脚几何朝向引出 stub 绕行，**确保零导线横穿器件符号 `bodyBBox`**；完整连接 USB-C 双 `5.1kΩ` `CC1`/`CC2` 下拉、`VBUS`/`GND` 多脚并联以及 `AMS1117-3.3` 输入输出 `10µF + 100nF` 去耦电容与 `Pin 2 + Pin 4` `3V3` 输出；
  2. **合规 PCB 布局与布线**：执行 `importChanges` 同步到 PCB；创建锁定的 `60×40mm` 板框；**强制将 USB-C `J1` 贴靠左板边放置**、传感连接器贴靠右/上板边放置、去耦电容紧靠 `U1`；使用 `EPCB_LayerId` 枚举（禁用裸数字层号）与 `CommandGroup` 事务，电源网络 `VBUS`/`3V3` 线宽 `>= 20 mil`、普通信号线宽 `10 mil`。

#### 任务 4：在临时工程上跑通「Step A 从零建板 → Step B 增量加传感器保锁改版」双阶段端到端实证
- 编写可一键复现的入口（如 `python -m eda_adapter.build_demo --output ...`），在受控临时工程中自动完成两步演进并导出对比证据包（保存到 `artifacts/eda_boundary_probe/007-builder-and-eco/`）：
  - **Step A（Baseline 构建）**：从代码零手工干预自动生成完整可通电的「USB-C(含双 5.1k CC) + AMS1117-3.3(含输入输出 10µF/100nF 去耦) + 基础库 1kΩ + 状态 LED」子板，通过真实非空 `SCH_Drc` 与 `PCB_Drc`（0 违例），导出 `step_a/schematic.png`、`step_a/pcb.png`、`step_a/bom.csv`；
  - **Step B（Incremental ECO 增量保锁改版）**：在 Step A 同一块临时 Board 上执行增量变更——新增水浸检测 2Pin 接口电路（`C146125` XH-2P + `C21190` 保护/上拉电阻 + `C14663` 滤波电容），自动增量同步到 PCB、贴边放置新接口并布通新网络，**同时程序化断言 Step A 中 `60×40mm` 板框及原有 `J1`/`U1`/去耦电容/LED 的 PCB 坐标与既有走线零漂移（`locked_delta == 0`）**，再次通过真实 `SCH_Drc` 与 `PCB_Drc`（0 违例），导出 `step_b/schematic.png`、`step_b/pcb.png`、`step_b/gerber.zip`、`step_b/pick-and-place.csv` 及 `eco-diff-report.json` + `sha256-manifest.json`！

#### `007` 提审验收标准（Gemini 4 下一轮审核标尺）
1. `powershell.exe`（5.1）下运行 `preflight.ps1` 包含 `bridgeOriginGuard=pass`（实测伪造外部 `Origin` 返回 `403`）；
2. `python -m unittest discover -s tests -v` 全绿（新增覆盖 `catalog` v0.2、`BoardBuildSpec` 几何防穿框校验与锁定坐标比对单元测试）；
3. `step_a` 与 `step_b` 的 `schematic.png` 无导线横穿符号框，`pcb.png` 中 `J1` 与 `XH-2P` 均规范贴靠板边，USB-C CC 下拉与 LDO 去耦齐全，`locked_delta == 0`，ERC/DRC 均为真实零违例；
4. 工作区 `git status` 干净，提交 `docs/handoffs/007-*.md`（状态 `review`）移交 Gemini 4 审核。

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`Gemini 4`
- 审核裁决：`accepted`
- 核验摘要：`005` 工具链加固、PS 5.1 兼容、多厂商模型底座与临时探针闭环已独立复核通过；后续全局路线与 `007` 阶段详细规划已签发，准许 GPT（Codex）直接按第 7.2 节开工。

## 9. 阶段完成判定

- [x] 代码/文档已完成真实 Git 提交且工作区干净（`git status` 无残留）；
- [x] 验证命令在本机默认环境（含 Windows PowerShell 5.1）可复现；
- [x] 未把 API Key、口令或家庭敏感数据提交到仓库；
- [x] 交接对象明确知道当前状态、已定决策与下一步验收标准；
- [x] 最终回复已引用本交接文档路径，并说明“当前工作完成，等待审核/由下一阶段接手”。
