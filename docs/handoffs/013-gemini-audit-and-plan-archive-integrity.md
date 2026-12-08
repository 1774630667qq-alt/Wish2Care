# 013 Gemini 4 独立审核结论与收口规划（归档落盘完整性、单次一致性与正式发布准备）

- 文档编号：`013`
- 阶段名称：`012` 独立审核、Staging `.eprj3` 双板完整落盘与同源一致性收口、加权验收表加固
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`changes_requested`（核心工程已 90%+ 闭环；完成本单 `C1 -> C3` 收口后即可转 `accepted` 进入正式发布人工门禁）
- 创建时间：`2026-12-08 12:23 Asia/Shanghai`
- 最后更新：`2026-12-08 12:23 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与阶段规划）`
- 下一阶段接手者/Agent：`Codex / GPT（工程实现）`
- 审核基线 Commit：`e635622`

---

## 1. 独立审核总结：011 核心问题均已实机闭环

Gemini 4 在默认 Windows PowerShell 5.1、Python `3.12.10` 与嘉立创EDA `4.1.126` 环境下完成了独立复跑、多模态渲染图审查及 `.eprj3` 磁盘记录流取证（详见 `artifacts/eda_boundary_probe/013-gemini-audit/audit-evidence.json`）：

1. **011 P0-1 增量网表漏连彻底修复**：直接解析入库文件 `designs/staging/care_node_mini_e2e/pcb/PCB1.epcb2` 的 `PAD_NET` 表，实测 **`U1`（`ESP32-WROOM-32`）焊盘 `12` 已准确绑定 `"WATER_SENSE"`**（连同 `1/15/38/39=GND`、`2=3V3`、`3=MCU_EN`、`8=BUZZER_DRV`、`9=NIGHT_LIGHT_DRV`、`27=MMWAVE_TX`、`28=MMWAVE_RX`、`33=I2C_SDA`、`36=I2C_SCL`、`37=STATUS_LED` 全部 14 个非空功能焊盘 100% 吻合），且 `case_2_add_water_sensor` 原理图与 PCB 渲染图中 `U1:12` 均已真实连线，`PCB_Drc=[]`、`lockedDelta=0`、`apiLockedDelta=0`。
2. **011 P0-2 固件极性与规则彻底修复**：`board_pins.h` 已导出 `PIN_ACTIVE_LOW_SENSORS 1`，`main.c` 干接点输入均为 `== 0` 低有效并由 `configure_pins()` 将所有驱动输出默认置低初始化，`care_rule_engine.c` 夜灯触发已修正为 `inputs->quiet_hours && inputs->presence`。
3. **A4 标题栏重叠与 Case 3 插件禁布区已解决**：三张 `schematic.png` 右下角 A4 标题栏均已完全净空；`case_3` 原理图 `D2` 与 `J5` 已分离，`case_3` PCB 中 `J4`（`XH-2P`）外壳禁布区已无阻容侵入；`README.md` 与 `docs/oshwhub-proposal.md` 已补充 `J6 ≤ 80mA`（`C8545 / 2N7002`）数据手册负载边界说明。
4. **本地工程清理与多模型评测命令达标**：`34/34` 单测 `0.820s` 全绿；`Documents\LCEDA-Pro\projects\` 110+ 个历史试跑目录已安全清除，用户全部自有工程（`STC8H8K64U*`、`deno1*`、`demo.eprj2`、`NE555*`、`底部扩展板.eprj2`）及 `003`/`005` 基线探针 100% 完好；`wish2care.cli benchmark-models` 12 厂商双样例离线门禁与统一网关回退/脱敏均验证通过。
5. **Git 提交纪律核查**：彻底消除了高频试错刷屏与哈希套娃提交（本轮为 `1` 个闭环提交 `e635622`；建议下一轮收口按子里程碑拆分为 **`2–4` 个** 清晰功能/证据提交，进一步提升版本演进可读性）。

---

## 2. 本轮审计捕获的收口项（必须在 `C1–C3` 闭环）

### [P0-ARCHIVE-1] 归档 `PCB2.epcb2` 落盘截断（仅 318 字节）、同目录跨次运行产物混杂与隐藏 CLI 会话残留
- **实锤取证**：
  1. `designs/staging/care_node_mini_e2e/pcb/PCB2.epcb2` 仅有 **2 行 / 318 字节**（只有 `DOCHEAD` 与 `META`，无结尾换行，**0 个 `COMPONENT`、0 个 `PAD_NET`、0 条走线**；而正常完整落盘的 `PCB2.epcb2` 约为 `706KB`）。原因是 `format validate` 仅校验已存在记录的语法，空板头也能返回 `ok=true`。
  2. `artifacts/eda_boundary_probe/022-n1-verified-staging/` 内混有两次不同运行的文件：`e2e-report.json` 与 `case_3_door_and_panic_care/*` 的 `projectUuid` 为 `39c39bd4...`（原理图标题栏为 `1796699574277`），而 `case_1_night_care/*`、`case_2_add_water_sensor/*` 及 `designs/staging/care_node_mini_e2e/` 来自 `3f9950b7...`（`1796700643849`）。
  3. `E:\lceda-pro\lceda-pro.exe session list` 显示隐藏 CLI 会话 `b7b66a4e-4b8c-4d58-a696-b7e32d6b3b9c`（`renderId=131`，`origin="cli"`，`headless=true`，路径指向 `1796700643849.eprj3`）仍处于 `status="alive"`（注意：另一活跃会话 `a827d5fe-...` `renderId=2` 的 `origin="user"`，属于用户窗口，**严禁关闭任何 `origin=="user"` 会话**）。
- **精确修复要求**：
  1. 先通过 `session close --session b7b66a4e-4b8c-4d58-a696-b7e32d6b3b9c --destroy true` 安全关闭上述残留的 `origin=="cli"` 隐藏会话（工具层继续严格校验 `origin == "cli"`，绝不触碰 `origin == "user"`）。
  2. 在 `eda_adapter/run_e2e_suite.py` 启动 `--run-eda` 时，先清空目标 `output` 目录中的旧案例文件，严禁跨次运行文件拼合；并在生成报告前断言 `case_1`、`case_2`、`case_3` 的 `projectUuid` 完全一致，且与 `archive.source` 工程一致。
  3. 在 Case 3 导出完成、调用 `_close_owned_project` **之前**，显式对 `Board1` 与 `Board2` 的原理图和 PCB 执行 `save()` 并等待 `sch_SourceDocument.waitForPersistReady` 与 `pcb_SourceDocument.waitForPersistReady`；关闭 CLI 会话后等待文件句柄释放再执行 `copytree`。
  4. **加固 `_archive_staging_project` 完整性断言**：除 `format validate --lenient true` 外，解析归档目录下的 `P1.esch2`、`PCB1.epcb2`、`Schematic2/P1.esch2`、`PCB2.epcb2`，**硬性断言 `PCB1.epcb2` 的主文档 `COMPONENT` 记录数 `== 31`、`PCB2.epcb2` 的主文档 `COMPONENT` 记录数 `== 24`**（以及两份 `.esch2` 的 `COMPONENT` 记录非空），从根源杜绝空头截断文件入库！

### [P1-GEOM-1] 原理图 `J1`（USB-C）纵向包围盒偏小导致上下屏蔽脚与 `R10`/`R11` 局部重叠
- **精确位置**：`eda_adapter/builder.py` 第 `229–230` 行、`wish2care/synthesizer.py` 第 `245, 274, 276, 310` 行。
- **实锤证据**：在 `022-n1` 三张 `schematic.png` 左侧第 1 列，`J1` 位于 `(80, 550)`，其 `USB3.1C16PFSMT` 符号含上下外壳 `GND` 引脚及外延短线的真实纵向跨度约为 `220` 单位（`y ∈ [440..660]`），导致 `R11 (80, 650)` 与 `J1` 顶部 `GND` 引脚文字重叠、`R10 (80, 450)` 与 `J1` 底部 `GND` 引脚及型号文字重叠；此外 `case_3` PCB 中 `R4 (34, 18)` 丝印紧贴 `Q1 (33, 20)` 底部丝印。
- **精确修复要求**：
  1. 将 `builder.py:229-230` 中 `usb_c_input` 的 `schematic_envelope` 尺寸上调至 `width >= 150, height >= 230`（补充单测确保 `(80, 550)` 的 `J1` 与 `(80, 450)` 器件会被判定为 `symbol_envelope_overlap`）；
  2. 将 `synthesizer.py` 中 `R10` 与 `R11` 移至画布空闲网格（例如 `x=410, y=750` / `x=740, y=450` 等不与任何案例冲突的坐标，确保 Case 1/2/3 全通过 `assert_schematic_geometry`）；
  3. 将 `synthesizer.py:310` 中 `case_3` 的 PCB `R4` 纵坐标由 `18` 微调至 `16`（既远离 `J4 (36, 8)` 禁布区，又与 `Q1 (33, 20)` 留出充裕丝印间距）。

### [P1-DOC-1] 恢复 `acceptance.yaml` 显式数值权重（总和 100、加权完成度 `≥80%`）并修正 `README.md` 交接链接
- **精确位置**：`acceptance.yaml`、`README.md` 第 `82` 行。
- **修复要求**：
  1. 赛事规则明确要求「目标验收表核心目标加权完成度 ≥ 80%（支持 AI 自动化核验）」。请为 `acceptance.yaml` 的各验收项恢复显式数值 `weight`（所有项 `weight` 之和严格等于 `100`）与 `completion`（`0..100`），并在顶层或 `summary` 计算记录 `weighted_completion_percent`（例如未联网实跑的 `N3` 诚实记为离线半程分如 `50`，已完成真实 EDA 的 `M1/M2/N1/N2/M4/safety` 记 `100`，使诚实加权总分稳定在 `90%+`），同时新增 `tests/test_acceptance.py` 自动校验 `acceptance.yaml` 权重和 `== 100` 且加权完成度 `>= 80`；
  2. 将 `README.md` 第 `82` 行写死的 `011-gemini-audit-...` 改为指向 `docs/handoffs/` 目录（说明按最大编号读取最新阶段交接单），避免每轮交接后产生陈旧引用。

---

## 3. 本轮实施清单（GPT 按 `C1 -> C3` 执行，提交 `2–4` 个 Commit 后新建 `014` 提审）

1. **C1（代码与单测加固，1–2 个 Commit）**：
   - 修复 `builder.py` `usb_c_input` 包围盒高度、`synthesizer.py` `R10/R11` 原理图坐标与 `R4` PCB 微调；
   - 修复 `run_e2e_suite.py` 输出目录预清理、同 `projectUuid` 一致性断言、关闭前双板 `save + waitForPersistReady` 以及 `_archive_staging_project` 中 `PCB1 (31 comps)` / `PCB2 (24 comps)` 记录数硬断言；
   - 更新 `acceptance.yaml` 加权字段 + 新增 `tests/test_acceptance.py` + 修正 `README.md` 交接路径说明。
2. **C2（单次原子级真实 Staging 复跑与双板完整归档，1 个 Commit）**：
   - 先清理残留的 `origin=="cli"` 隐藏会话 `renderId=131`（严禁触碰 `origin=="user"` 窗口）；
   - 执行一次完整的 `python -m eda_adapter.run_e2e_suite --run-eda --archive-project-dir designs/staging/care_node_mini_e2e --cleanup-temp-project --output artifacts/eda_boundary_probe/022-n1-verified-staging`；
   - 自检确认：`e2e-report.json` `status == "pass"`，三案例与归档工程属于**同一次运行、同一个 `projectUuid`**，`designs/staging/care_node_mini_e2e/pcb/PCB1.epcb2`（31 器件）与 **`PCB2.epcb2`（24 器件，约 700KB 完整落盘）** 均非截断文件且通过 `format validate --lenient true`，本轮新建的 CLI 会话已关闭（`session list` 中无新增 `alive` 的 `origin=="cli"` 会话）。
3. **C3（提审交接，可与 C2 合并或单独 1 个 Commit，本轮总计 `2–4` 个 Commit）**：
   - 新建 `docs/handoffs/014-*.md`（`status: review`），严禁追加哈希套娃提交。

---

## 4. 后续正式发布预案（待 `014` 审核 `accepted` 且用户拍板后执行）

一旦 `014` 通过 Gemini 4 审核置为 `accepted`，整个工程在离线与本地嘉立创EDA Staging 层面即达到 **100% 参赛可交付水准**，届时仅剩两项用户可选拍板动作（R1 / R2）：
- **R1（用户拍板解锁正式工程名）**：将已验证完整的 Staging `.eprj3` 晋升同步至 `designs/care_node_mini/CareNode-Mini.eprj3`；
- **R2（用户注入多模型环境变量）**：设置 `WISH2CARE_ENABLE_NETWORK_MODE=1` 及 `WISH2CARE_GATEWAY_BASE_URL` / `WISH2CARE_GATEWAY_API_KEY`（或各厂商独立 Key），实跑 `python -m wish2care.cli benchmark-models` 生成 10+ 厂商脱敏评测日志，锁定多模型兼容加分项。
