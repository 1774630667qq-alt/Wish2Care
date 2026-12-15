# 042 Wish2Care 3.0 第三战役（M3）：嘉立创EDA 4.1.126 Native-First 十步建图、六步宏块布局与多拓扑原生零 DRC 闭环实施蓝图

- 文档编号：`042`
- 阶段名称：Wish2Care 3.0 Phase 3C（`M3` Native-First 十步原理图编译、六步宏块布局与通道容量预筛、动态 `0.1 mil` 预补偿 FreeRouting、跨层 `GND` 零浮铜门禁与 `M2` 物理回环验收）
- 交接类型：`audit_and_stage_plan (Gemini 4 -> Codex / GPT)`
- 状态：`in_progress`
- 创建时间：`2026-12-15 10:36 Asia/Shanghai`
- 最后更新：`2026-12-15 10:36 Asia/Shanghai`
- 当前负责人：Codex / GPT（Phase 3C / `M3` 工程实施、原生 CAD 建图布线与物理回环取证）
- 下一阶段接手者/Agent：Codex / GPT（工程实现、实机 CAD 与双平台回归验证、自测留证与远端 CI 闭环）
- 关联基线与依据：
  - 前序已验收提审单：[041 M2 物理网表与双向联合仿真工程提审（`accepted`）](041-v3-m2-pcb-physics-and-bidirectional-cosim-review.md)
  - 前序独立审核证据：[artifacts/v3/042-gemini-audit-of-041/audit-evidence.json](../../artifacts/v3/042-gemini-audit-of-041/audit-evidence.json)
  - 3.0 总体架构宪章：[docs/v3-master-blueprint.md](../v3-master-blueprint.md)（重点对应支柱 **P4** 及第五节发布硬门禁 **G04 / G05 / G06 / G07 / G08**）

---

## 1. 本阶段战略目标（打破 `F3` 固定几何天花板，打通 `M1 综合 -> M3 原生落盘 -> M2 物理裁判` 大闭环）

经过 `039`（`M0 + M1`）与 `041`（`M2`）两轮攻坚，Wish2Care 3.0 已拥有统一 Z3/MaxSMT 多板综合器（`wish2care/v3/synthesizer.py`）、`CAD-Q1/Q2` 原生 API 建板探针（`tools/eda_boundary/v3_cad_qualification.py`）以及能够直接发现真实版图极性/反灌/带载参考耦合隐患的 `.epcb2 <-> ngspice <-> care_v3.c` 物理裁判引擎（`wish2care/v3/physics_extractor.py` + `cosim.py`）。

`042`（`Phase 3C / M3`）的核心使命，是**彻底终结 `2.0` 时代依赖固定 17 文件快照与静态 `axis_solution` 锚点的历史限制（F3）**，把 `M1` 综合出的新拓扑真正转化为**嘉立创EDA `4.1.126` 从零原生创建、自动布局布线、严格零 DRC 零飞线零浮铜并通过 `M2` 物理联合仿真的可制造工程**：

1. **建成与固定快照彻底解耦的 Native-First 十步原理图与六步宏块 PCB 编译器（`eda_adapter/v3/`）**：
   - 输入任意受控 `FamilyDesignIR` 板级解，在 `D:\Wish2Care_Toolchains\tmp\` 自举全新 `.eprj3` 文件夹工程，从只读 `lceda-std.elib` 实例化精确 LCSC 料号、按运行时真实引脚热点完成高审美正交分区原理图连线、通过严格 `sch_Drc == 0` 后调用 `pcb_Document.importChanges(schUuid, true)` 完成四层逐焊盘对账。
   - 通过 **六步宏块布局 + 粗网格通道容量预筛（拥塞度 `> 75%` 提前重排/淘汰）+ 动态 `0.1 mil` 焊盘重定基与网格预补偿 FreeRouting（零静态 `axis_solution` 见证依赖）+ 双面 `>= 6.0 mil` 净距 `GND` 覆铜 + 跨层 `GND` 过孔连通图与零浮铜死岛门禁**，在真实嘉立创EDA 内核达成严格 `pcb_Drc` 零错误、零警告、零飞线与冷启动重开零漂移。
2. **交付三套代表性拓扑共 4 块全新原生零 DRC 样板工程，并完成 `>= 20` 变体可布性统计门禁（`G05`）**：
   - **原生实机建板集（4 块全新板卡，覆盖 `T1 / T2 / T4` 三类非 R6 拓扑与全部核心功能块）**：
     1. **`T1` 单板极简床头版（1 块板：`bedside`）**：单板集成 USB 供电、LDO、ESP32、夜灯、单路 `EOLR` 拉绳、有源蜂鸣器与本地确认键；
     2. **`T2` 双板纯无线协同套系（2 块板：`bathroom` 电池卫浴哨兵 + `bedside` 无线床头伴侣）**：相对 `T3` 自动裁除 Hub、`SP3485`、`120 Ω` 终端电阻与 `CT` 前端，证明删减需求后生成的原生 `.eprj3`（原理图、PCB、BOM、制造导出包）与固件同步彻底物理净除冗余电路；
     3. **`T4` 多节点厨房扩展板（1 块新增独立板：`kitchen` 漏水 + 双量程 `CT` + 无线节点）**：代表 `T4` 第四节点绿色建板，验证全新板卡上的 `DualRangeCT` 模拟前端、`WaterSense` 与 USB 电源轨原生落盘。
   - **`>= 20` 个独立合成板级拓扑变体的可布性基准测试**：检验六步宏块布局 + 通道容量预筛 + 动态 `0.1 mil` FreeRouting 引擎的泛化能力，达成首次尝试布通率 `>= 80%`、受限自动调整后布通率 `>= 95%`、全部入库交付板 `100%` 零飞线零违例。
3. **用 `M2` 物理裁判反验 `M3` 新生 `.epcb2`，闭环根治 `041` 揭露的旧板物理缺陷（`1 + 1 > 2` 标志性证明）**：
   - 在 `M3` 新生成的原生 `.epcb2` 上直接运行 `M2` 物理提取与联合仿真：证明新板按 `3.0` 正确引脚契约实装了 **`C80270 (0805L100WR)` 升规 PTC**、**`C113952` 单向 TVS 正确极性（阴极 `1` 脚接 `VBUS_PROT`、`2` 脚接 `GND`，`input_protection == PASS` `~5.000 V`，彻底消除旧板 `0.8013 V` 正向钳位）**、**`C15127 (AO3401A)` 正确源漏方向（`2` 脚 `S` 接 `VSYS`、`3` 脚 `D` 接 `VBAT`，彻底阻断 `5 V` 外电向电池端 `277.30 mA` 反灌）** 以及 **`2.500 mm` 精确节距立贴 `XH` 连接器（`C64520 / C161860 / C161861`，除声明必须保留 `2.54 mm` 的 5P 雷达线束外）**！

---

## 2. 红线边界与两项本机实测环境兼容铁律（必读！）

### 2.1 冻结基线与目录边界
1. `designs/care_node_mini/`、`designs/staging/care_node_mini_e2e/`、`firmware/care_node_mini/`、`designs/staging/care_mesh_pro_v2/`、`firmware/care_mesh_pro/`、`tools/verify_release_closure.py`、`artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/` 以及已归档的 `artifacts/v3/039-*` 和 `artifacts/v3/041-*` **严格保持只读零改动**；正式目录 `designs/care_mesh_pro/` 仍严禁创建。
2. 所有 `M3` 新建原生 CAD 工程在构建与 FreeRouting 迭代期间均位于 `D:\Wish2Care_Toolchains\tmp\` 隔离目录；定版通过全部门禁后，将精简干净的原生工程包（`.eprj3 / .esch2 / .epcb2`）、重开导出的高清 PNG、制造摘要回执与门禁 JSON 归档入 `artifacts/v3/043-m3-native-macro-cad/`（单 JSON `<= 500 KB`，大体积中间日志/临时二进制留于 D 盘不入库）。

### 2.2 `041` 独立审核实测发现的两项本机环境兼容铁律（防止误拦与误关外部窗口！）
在 `041` 实机复核期间，审核方观测到本机真实并发使用场景下的两项重要行为，**必须在 `M3` 代码与门禁中原生兼容**：
1. **精确 `sessionId` 归属隔离（严禁误拦或误关用户其他项目的 `origin == "cli"` 会话！）**：
   - 用户在本机可能同时打开其他非 Wish2Care 项目的嘉立创EDA 窗口（包括通过 CLI 启动的外部工程，如 `E:\zilao\...`，其在 `lceda-pro.exe session list --json` 中同样显示 `origin: "cli", status: "alive"`）。
   - **硬性规则**：
     - **严禁**因为系统中已存在路径不属于 `Wish2Care` 的外部 `origin == "cli"` 会话而报错罢工（需升级 `v3` 会话管理器，移除 `not _active()` 一刀切前置断言）；
     - **严禁**附着、调用或关闭任何非本次进程亲自通过 `open --path <D:\Wish2Care_Toolchains\tmp\...>` 创建的 `sessionId`（把所有非自建 `sessionId` 视同 `origin == "user"` 最高保护级别！）；
     - 会话收尾检查（Postflight）改为严格断言：**本次任务自建的全部 `sessionId` 均已 `status == "closed"`，且活跃会话列表中属于 `E:\Wish2Care` 或 `D:\Wish2Care_Toolchains` 路径的残留 CLI 会话数为 `0`**（在 `verify_v3_m3.py` 调用历史 R6 检查时，若仅因用户外部无关工程会话在线导致冻结的 `RG-02` 报全局 `last_registry_active > 0`，须核验活跃会话路径确属仓外非 Wish2Care 工程并记录审计证明，绝不触碰外部窗口）。
2. **`lceda-std.elib` 器件语义等价校验（兼容编辑器后台 SQLite 文件头刷新）**：
   - 当嘉立创EDA 客户端运行其他工程时，可能会刷新 `E:\lceda-pro\resources\app\assets\db\lceda-std.elib` 的 SQLite 文件头计数器（导致整库文件二进制 `sha256` 改变，但所有器件记录 `parts` `100%` 不变）。
   - 请同步更新 `tools/eda_boundary/v3_cad_qualification.py`（`verify_cad`）及 `M3` 库校验逻辑：**以受检器件集合的结构化记录语义完全一致（`library['ok'] and library['parts'] == report['library']['parts']`）作为通过判据**，同时把当前库文件 `sha256` 作为溯源元数据记录，消除因整库文件头时间戳变动引起的假阳性失败。

### 2.3 多子代理并发与单写者锁纪律
- 积极组织多波次子代理并行开发离线几何/布局/通道预筛/DSN 动态预补偿/GND 连通图/物理提取扩展与单元测试（常规并发 `< 24`，硬上限 `<= 32`）；
- **所有嘉立创EDA CLI `open / invoke / close` 窗口操作与主仓 Git 提交必须由唯一主写者串行执行**；整轮保持 **`5–8` 个高内聚 Commit**，推送 `origin/main` 并确保业务提交与归档提交两次远端 GitHub Actions CI 全绿。

---

## 3. M3 详细工程架构与子任务规范

### M3.1 器件契约对齐与 Native-First 十步原理图编译器（`eda_adapter/v3/sch_compiler.py`）

1. **`M1 -> M3 -> M2` 料号与引脚极性统一校准**：
   - 将 `M0 CAD-Q2` 已验证的真实 `2.500 mm` 节距立贴 `XH` 料号（`2P: C64520`、`3P: C161860`、`4P: C161861`）正式纳入 `wish2care/v3/modules.py`、`physical_parts.py` 与 `native.py` 映射（保留 `RadarPresence` 明确声明必须使用 `2.54 mm` 5P 线束的 `C146128`，同时继续兼容读取冻结 `R6` 上的旧 `C146125/126/127` 与 `C207022`），并同步刷新 `M1` 报价/模块单测，确保 `FamilyDesignIR ↔ SCH ↔ PCB ↔ BOM ↔ M2 物理提取器` 料号 `100%` 同源。
   - 在 `physical_parts.py` 中补齐 `M1/M3` 实装新料（如 `C80270 0805L100WR` 1A PTC、`C64520/C161860/C161861` 2.50mm XH、`C146128` 5P XH、`C82227` HDC1080、`C485517` TLV75733、`C255316` 无源蜂鸣器等）的电参数解析支持，使 `M2` 提取器不仅能读 `R6`，更能无缝提取任意 `M3` 新生成的 `.epcb2`！
2. **十步参数化原理图原生建图与工业级图面审美**：
   - 从 `FamilyDesignIR` 的每个 `BoardPlan` 出发：
     1. `lceda-std.elib` 只读预核验全部实装 SKU 的 `device_uuid / symbol_uuid / footprint_uuid` 与引脚角色；
     2. 在 `D:\Wish2Care_Toolchains\tmp\` 自举空注册表 `.eprj3` 并按板数调用 `dmt_Board.createBoard`；
     3. 聚焦目标原理图页，按功能分区（电源与防护区、MCU 核心区、传感/模拟前端区、声光与人机交互区、通信接口区）计算无重叠网格布局；
     4. 调用 `sch_PrimitiveComponent.create` 实例化真实 LCSC 器件并绑定确定性位号与 `UniqueId`；
     5. 运行时回读 `getAllPinsByPrimitiveId` 真实引脚热点坐标（严禁盲猜离线引脚偏移）；
     6. 正交曼哈顿走线连接模块内部支路与电源/地符号（`3V3 / VBUS / VBUS_PROT / VSYS / VBAT / GND`），跨模块信号使用清晰的命名网络标签/端口，**严格保证导线不穿器件本体、文字标签不重叠、引脚热点零悬空错位**；
     7. 对所有故意悬空引脚（如 `ESP32` 未用引脚、`HDC1080` 第 7 脚悬空 `DAP`、`XH` 机械固定焊盘、`USB-C` 未用 `D+/D-/SBU` 等）显式设置原生 `NoConnected (NC)` 标记；
     8. 保存并等待 `waitForPersistReady` 与 `waitForAllDocsConsistent`；
     9. 执行严格原生原理图检查 **`sch_Drc.check(true, false, true)`，要求返回 `strict == true` 且 `findings == []`（零错误、零警告）**；
     10. 冷重开后导出宽度 `>= 2400 px` 的高清原理图 PNG 供独立视觉审查。

### M3.2 六步宏块可布性引擎、动态 `0.1 mil` FreeRouting 与零浮铜门禁（`eda_adapter/v3/`）

1. **`pcb_Document.importChanges` 与四层跨层一致性对账（`G04`）**：
   - 在空白目标 PCB 上调用 `pcb_Document.importChanges(schUuid, true)`，立即对 `FamilyDesignIR`、`.esch2`、运行态 PCB DOM 与落盘 `.epcb2` 执行四层一致性核验：器件数量、位号、`Supplier Part`、`Footprint` 及每一个焊盘的 `padNet` `100%` 一一对应。
2. **六步宏块布局与粗网格通道容量预筛（`eda_adapter/v3/macro_placer.py`）**：
   - **Step 1（宏块内预验证相对几何）**：为每个 `TypedModuleBlock` 定义紧凑、退耦电容紧贴电源脚、采样电阻紧贴运放/连接器、满足焊盘间距的局部宏块相对布局模板与逃逸方向；
   - **Step 2（板框、安装孔与物理禁布区合成）**：根据板内激活宏块总面积与边缘连接器周长需求自适应生成圆角/矩形板框、四角安装孔（`5 mm` 禁布保护圈）、板边 `12 mil` 铜退让带以及 `ESP32-WROOM-32U` 天线净空 `PROHIBIT / KEEPOUT` 区（板边接插件 `USB-C / XH / PJ-327F` 朝外对齐板边，严禁倒置朝内）；
   - **Step 3（Z3 / 离散组合宏块摆位与消叉）**：联合求解各宏块在板内的非重叠槽位坐标与朝向，最小化跨宏块飞线曼哈顿总长与交叉数；
   - **Step 4（通道容量预筛）**：在宏块间隙与板边通道上按有效可用宽度 $W$、安全边距 $m$、线宽 $w$（信号 `10 mil` / 电源 `20 mil`）与净距 $s$（`6.6 mil`）计算边界通道容量 $C_e = \max\left(0, \left\lfloor \frac{W - 2m + s}{w + s} \right\rfloor\right)$；若任一割集需求跨越数 / $C_e > 75\%$，在进入外部布线器前自动触发间距扩展或槽位重排，并输出预筛容量报告；
   - **Step 5（完全脱离静态见证的动态 `0.1 mil` 预补偿 FreeRouting 管线 `eda_adapter/v3/dynamic_freerouting.py`）**：
     - 导出原生 `.dsn` -> 动态将已连接非 `0.1 mil` 网格焊盘中心重定基至 `0.1 mil` 整数格点并反向平移 padstack 多边形顶点（保证物理铜焊盘位置零移动，彻底移除旧 `freerouting_pipeline.py` 对 `R6` `state["rebased_only"]` 与 `projection["axis_solution"]` 的静态绑定）-> 注入 `20 mil` 电源 / `10 mil` 信号线宽与 `6.6 mil` 安全净距规则及板边/安装孔/RF keepout -> 调用 `FreeRouting` 求解 `.ses` -> 动态将全部走线拐点与过孔量化收敛至 `0.1 mil` 整数网格（对极短退化段自动几何消解合并并复验零间距违例）-> 原生回导 `.ses`；
   - **Step 6（双面 `GND` 覆铜、跨层 `GND` 零浮铜门禁与冷重开严格 `pcb_Drc` `eda_adapter/v3/gnd_continuity.py`）**：
     - 在顶层与底层创建 `GND` 覆铜并触发原生重铺（实测铜皮至异网图元最小几何净距 **`>= 6.0 mil`**，调用 `pour_clearance.py` 几何复算证明）；
     - 基于已求解 `POURED` 多边形、电镀通孔焊盘与 `GND` 过孔（必要时在覆铜分立区自动补打缝合 `GND` 过孔并重铺），构建跨层 `GND` 铜连通图，**强制门禁：① 板上全部 `GND` 焊盘同属唯一连通主地网（连通分量数 `== 1`）；② 顶底层已求解 `POURED` 铜岛中不存在任何未与主地网相连的孤立死铜/浮铜岛（`floating_islands == 0`）**；
     - 执行严格原生 **`pcb_Drc`（`strict == true, drc == [], rats.total == 0`）**，归一化并执行 `lceda-pro format validate --lenient false`（全部工程文档 `0 errors, 0 warnings`），**冷关闭会话后重新打开工程**复核 `sch_Drc == 0`、`pcb_Drc == 0`、零飞线，并导出高清 PCB 视口 PNG 与制造资产（BOM / Pick-and-Place / Gerber，校验 SHA-256 与器件数一致，`G06`）。

### M3.3 多拓扑原生落盘交付集（`T1 + T2 + T4-kitchen`）与 `>= 20` 变体可布性基准（`G05`）

1. **4 块全新原生零 DRC 交付板（归档于 `artifacts/v3/043-m3-native-macro-cad/`）**：
   - **`T1` 单板工程（`t1_bedside.eprj3`，1 板）**：验证单板极简床头拓扑从 `compile-system` 到原生零 DRC PCB + 制造导出的全自动生成；
   - **`T2` 双板纯无线工程（`t2_wireless.eprj3`，2 板：`bathroom` + `bedside`）**：验证双板工程原生多板建图，且严格断言原理图、PCB、BOM 与固件中 **`SP3485 (C8963)`、`120 Ω (C22787)`、`MCP6002 (C7377)`、`PJ-327F (C128989)` 出现次数均为 `0`**；
   - **`T4` 扩展节点工程（`t4_kitchen.eprj3`，至少包含 `T4` 新增独立 `kitchen` 漏水 + 双量程 `CT` + 无线节点板；若耗时允许也可生成完整 `T4` 四板工程，以 `kitchen` 板原生零 DRC + `DualRangeCT` 物理提取回环为硬必达标）**：补齐新综合板上双量程 `CT` 模拟前端与 `WaterSense` 的原生建板与物理仿真闭环。
2. **`>= 20` 个参数化拓扑变体可布性统计实验（`routability-benchmark.json`）**：
   - 构造不少于 `20` 组合法且互不相同的模块组合变体（覆盖单板/多板子板、不同传感器/声学换能器/连接器数量组合），完整跑过 **六步宏块摆位 -> 通道容量预筛 -> 动态 `0.1 mil` FreeRouting 求解与网格收敛检验**，统计并满足：**首次布局布通率 `>= 80%`，受限自动重排/搜索后布通率 `>= 95%`，4 块原生落盘交付板 `100%` 严格零 DRC 零飞线**。

### M3.4 `M2` 物理裁判回环验收新板：证明 `R6` 历史版图物理隐患在新板上彻底清零（`G07 / G08`）

将 `M3` 新生成的 4 块原生 `.epcb2` 直接送入 `M2` 的 `physics_extractor.py` 与 `cosim.py` 进行物理验收（`greenfield-physics.json`）：
1. **电源防护与防反灌闭环消缺证明**：
   - 在含 USB 输入的新生板（`T1-bedside`、`T2-bedside`、`T4-kitchen`）上，`M2` `input_polarity` 实测 `C113952` 单向 TVS 阴极接 `VBUS_PROT`、阳极接 `GND`，**`status == "PASS"` 且 `5 V` 串 `50 Ω` 稳态电压 `>= 4.95 V`（彻底消除 `R6` 旧板的 `0.8013 V BLOCKED` 缺陷）**；
   - 在同时含 `PowerInputUSB` 与 `BatterySupply + PowerORing` 的新生板（如 `T2-bedside` 或配置双电源 OR-ing 的目标板；若 `T1/T2` 标准解未同板启用双源 OR-ing，须至少在其中一块含双源 OR-ing 的原生板或 `T3/OR-ing` 变体板上验证）实测 `AO3401A` `S=VSYS, D=VBAT`，`5 V` 外电供电时 `VSYS -> VBAT` 反向电流峰值 **`<= 1.0 mA`（彻底消除 `R6` 旧板的 `277.30 mA` 反灌）**；
2. **新板模拟/传感/掉电联合仿真闭环**：
   - 从 `T1-bedside.epcb2` / `T2-bedside.epcb2` 提取真实 `EOLR` 与供电网络跑通 `care_v3.c` 四态识别与掉电导引反馈；
   - 从 `T2-bathroom.epcb2` 提取电池分压与 `3V3` 雷达门控供电网络跑通低功耗门控核验；
   - 从 `T4-kitchen.epcb2` 提取真实 `DualRangeCT` + `WaterSense` 网络跑通 `2200 W` 非阻塞交织采样功率解算（误差 `<= 5%`）。
3. **连接器真实 `2.500 mm` 节距几何核验**：核验新板上全部 2P/3P/4P `XH` 连接器（`C64520 / C161860 / C161861`）相邻信号焊盘实测中心距满足 `2.500 ± 0.010 mm`（仅 5P 雷达连接器保留契约声明的 `2.540 mm`）。

### M3.5 CLI 入口、8 项确定性门禁（`tools/verify_v3_m3.py`）与提审归档

1. **新增 CLI 入口**：在 `wish2care/cli.py` 新增 `wish2care build-native-cad`（支持从中文需求或 `family.json` 一键驱动综合 -> 原生建图 -> 宏块布局与动态 FreeRouting -> 严格 DRC -> `M2` 物理验收，离线无嘉立创EDA 环境如 Linux CI 下支持 `--verify-archive` 离线几何/网表/物理全量复核）。
2. **新建 Phase 3C 总门禁 `tools/verify_v3_m3.py`**，逐项硬校验以下 **8 项 `V3M3` 门禁**：
   - `V3M3-01_FROZEN_AND_PHASE3AB_NON_REGRESSION`：`v0.3`、`v2.0 R6`、`039 (M0+M1)`、`041 (M2)` 冻结归档零破坏，历史防退化与新扩展料号全绿（采用精确自建 `sessionId` 检查与 `lceda-std.elib` 器件语义等价校验）；
   - `V3M3-02_TEN_STEP_NATIVE_SCHEMATIC_ZERO_DRC`：`T1 / T2 / T4-kitchen` 全部新建原理图页原生严格 `sch_Drc` 零错误零警告，未用脚显式 `NC`，冷重开高清 PNG 齐全且导线/文本几何无穿模重叠；
   - `V3M3-03_FOUR_LAYER_PARITY_AND_MACRO_CHANNEL_PRESCREEN`：`Family IR ↔ SCH ↔ PCB DOM ↔ .epcb2` 逐焊盘 `100%` 一致，通道容量预筛与板边/RF keepout 约束零违规；
   - `V3M3-04_DYNAMIC_0P1MIL_FREEROUTING_AND_20_VARIANT_BENCHMARK`：无任何静态 `axis_solution` 依赖完成动态预补偿布线；`>= 20` 变体首次布通率 `>= 80%`、受限调整后 `>= 95%`、交付板 `100%` 零飞线；
   - `V3M3-05_TRUE_6MIL_POURS_ZERO_FLOATING_GND_AND_STRICT_PCB_DRC`：交付板双面覆铜实测净距 `>= 6.0 mil`，跨层 `GND` 焊盘单连通分量且孤立浮铜死岛数 `== 0`，冷重开严格 `pcb_Drc` 零错误零警告零飞线，`format validate --lenient false` 零错误零警告，制造 BOM/PnP/Gerber 齐全闭合；
   - `V3M3-06_GREENFIELD_M2_PHYSICS_AND_POLARITY_HEALING`：新生 `.epcb2` 全部通过 `M2` 物理提取与 `care_v3.c` 联合仿真，`C113952` `input_protection == PASS`，`AO3401A` 反灌消除，2P/3P/4P `XH` 实测节距 `2.500 ± 0.010 mm`，`T2` 彻底净除有线总线与 `CT` 器件；
   - `V3M3-07_CROSS_PLATFORM_PYTEST_AND_CI_SPEED`：新增 `tests/test_v3_m3_*.py`（Linux CI 离线完整复核全部归档 `.esch2 / .epcb2` 几何、四层网表、浮铜门禁与 `M2` `ngspice + gcc` 物理仿真）双平台零失败，Ubuntu CI 总耗时保持 `<= 4 分钟`；
   - `V3M3-08_DELIVERY_MANIFEST_SESSION_HYGIENE_AND_CI_CLOSURE`：`5–8` 个高内聚 Commit，自建 CLI 会话 `100%` 关闭且未触碰任何外部会话，C 盘零污染，密钥/隐私扫描 `0` 命中，`043` 提审单与归档清单已推送 `origin/main` 且业务/归档两次 GitHub Actions CI 均为 `success`。

---

## 4. 交付物与提审清单（完工后新建 `043` 提审单）

完工并通过全部 8 项 `V3M3` 门禁与远端 CI 后，请新建 `docs/handoffs/043-v3-m3-native-macro-cad-and-greenfield-synthesis-review.md`（`交接类型: engineering_implementation (GPT -> Gemini)`，`状态: review`），列出提交表与 Actions 链接、4 块全新原生板的尺寸/器件数/网络数/覆铜净距/浮铜岛数/DRC 摘要、重开导出的全部原理图与 PCB PNG 索引、`>= 20` 变体可布性统计结果、新板 vs `R6` 旧板在 `M2` 物理提取下的防护极性与反灌对比表，以及 Windows PowerShell 5.1 复现命令与诚实边界说明。
