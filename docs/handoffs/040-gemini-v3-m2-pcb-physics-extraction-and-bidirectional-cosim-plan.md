# 040 Wish2Care 3.0 第二战役（M2）：`.epcb2` 物理电路反向提取与 `ngspice CLI ↔ 同源 C99` 多速率双向混合信号联合仿真实施蓝图

- 文档编号：`040`
- 阶段名称：Wish2Care 3.0 Phase 3B（`M2` `.epcb2` 物理电路反向提取、多速率虚拟时钟与 `ngspice CLI ↔ 共享 C99` 双向混合信号联合仿真）
- 交接类型：`audit_and_stage_plan (Gemini 4 -> Codex / GPT)`
- 状态：`accepted`
- 创建时间：`2026-12-15 08:25 Asia/Shanghai`
- 最后更新：`2026-12-15 10:36 Asia/Shanghai`
- 当前负责人：Gemini 4（`041` 独立复核已通过并归档，转入 `042` Phase 3C / `M3`）
- 下一阶段接手者/Agent：Codex / GPT（接手 `042` 执行 Phase 3C / `M3` Native-First 原生宏块建图与新拓扑落盘）
- 关联基线与依据：
  - 前序已验收提审单：[039 M0 与 M1 工程提审（`accepted`）](039-v3-m0-m1-foundation-and-multiboard-synthesis-review.md)
  - 前序独立审核证据：[artifacts/v3/040-gemini-audit-of-039/audit-evidence.json](../../artifacts/v3/040-gemini-audit-of-039/audit-evidence.json)
  - 3.0 总体架构宪章：[docs/v3-master-blueprint.md](../v3-master-blueprint.md)（重点对应支柱 **P3**、第三节 **实验一与实验二**、第五节门禁 **G07 / G08 / G09**）

---

## 1. 本阶段战略目标（打通 CAD 版图 -> 物理电路 -> 同源 C99 固件的双向因果闭环）

在 `039`（`M0 + M1`）中，系统已打通“中文需求 -> Z3/MaxSMT 多板拓扑与三档报价 -> 同源可实例化 C99 核心 `firmware/v3_core/`”，并通过 `NGSPICE-Q1` 证明了跨平台 `ngspice CLI` 分段 `.ic / uic` 状态接力的数值可行性（`max_3v3_error_mv = 0.558 mV <= 2.0 mV`）。

`040`（`Phase 3B / M2`）的核心使命，是**彻底消灭 `2.0` 时代“电路与仿真两张皮（F4）”和“单向批处理仿真与运行时序脱节（F5）”两大断层**，建成后续 `M3`（新拓扑原生落盘）与 `M4`（`MorphECO` 异构换芯改板）共同依赖的**跨层物理裁判引擎**：

1. **从真实 `.epcb2` 反向提取可追溯 SPICE 网表（拒绝硬编码模板常数）**：
   - 基于 `wish2care/v3/native.py`（`parse_native_epcb2`）与只读 `lceda-std.elib` / 器件契约，沿 `ModuleInstance -> ElectricalPort -> 焊盘与 PAD_NET -> LCSC 实装器件电参数 -> 关键供电/采样走线寄生电阻` 动态提取 **三大核心物理域**（**D1 UPS 电源路径与受控负载**、**D2 双量程非侵入式 CT 模拟前端**、**D3 四态终端电阻监督回路 EOLR**）的 SPICE 网表（`.cir`）。
   - 改动隔离 `.epcb2` 副本中一颗电阻料号或切断一段供电网络，提取出的 `.cir` 与 `ngspice` 求解波形必须自动随之改变；反之，重命名非接口器件位号（保持 `lcsc_id`、`PAD_NET` 与铜皮几何不变）时，提取的物理方程与仿真波形保持恒等。
2. **建成 Windows / Ubuntu CI 共用的 `ngspice CLI ↔ 真实编译 C99 核心` 多速率双向联合仿真器**：
   - 跨平台统一使用 `ngspice` 命令行批处理 + 经校准的 `.ic / uic` 状态接力，**在循环内直接驱动真实 `GCC` 编译的 `firmware/v3_core/care_v3.c` 状态机实例**（严禁在 Python 中重抄一套阈值判断代替 C99 固件执行）。
   - 实现完整双向反馈：`ngspice` 算出的各模拟节点电压在采样时刻喂入 `care_v3` `adc_mv / ct_window`；`care_v3` 输出的导引灯 `PWM` 占空比、蜂鸣器节拍、毫米波雷达电源门控（`MMWAVE_PWR_GATE`）与电池采样门控（`BAT_ADC_EN`）反向改写下一事件区间的 `ngspice` 动态负载子电路。
3. **跑通三大标志性反事实物理实验（E1 / E2 / E3）并落地非阻塞 `CT` 周期采样升级**：
   - **实验 E1（`R22` 误装掩盖救命拉绳断线）**：在隔离 `PCB1.epcb2` 副本上将 `EOLR` 下拉电阻 `R22` 从 `22 kΩ (C31850)` 改为误装 `10 kΩ (C25804)`，完整复现“`.epcb2` 网表改变 -> `ngspice` 断线开路电压从 `~2.269 V` 跌至 `~1.650 V` -> 落入 `care_v3.c` `< 1800 mV` 的 `CARE_V3_ARMED` 正常区间导致断线漏报 -> 行为契约门禁当场捕获并输出 CeGIS 结构化物理反例”。
   - **实验 E2（外电掉电触发固件动态负载反作用于后续供电波形）**：在同一提取供电网表与同一 `VBUS` 跌落激励下，证明 `care_v3.c` 经真实 `15k/10k` 分压检出掉电后切换导引灯 `120‰` PWM / 外设门控策略，会真实改变下一区间储能电容与 `VSYS / 3V3` 放电轨迹及负载电荷积分。
   - **实验 E3（`CT` 过载 `20 ms -> 40 ms` 双窗换挡挤占 `EOLR` 三帧紧急呼救延迟 & 非阻塞交织修复）**：量化同步阻塞式 `ct_window(lo)+ct_window(hi)` 对并发 `EOLR` `PANIC` 三帧确认延迟的挤占；在不破坏 `M1` 既有接口与 `T1..T4` 固件目标的前提下，为 `firmware/v3_core/` 增补**非阻塞/采样交织 `CT` 窗口调度能力**，证明并发过载下 `EOLR` 紧急呼救三帧确认延迟恢复至有界安全窗口（`<= 30 ms`），且 `CT` 高量程功率收敛准确。

---

## 2. 红线边界、防退化衔接与执行纪律

### 2.1 三层基线零退化保护与 `039` 门禁衔接说明
1. **历史只读冻结路径不可触碰**：`designs/care_node_mini/`、`designs/staging/care_node_mini_e2e/`、`firmware/care_node_mini/`、`designs/staging/care_mesh_pro_v2/`（17 文件只读源）、`firmware/care_mesh_pro/`、`tools/verify_release_closure.py`、`artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/` 与已归档的 `artifacts/v3/039-m0-m1-foundation-and-synthesis/` 保持只读零改动；`designs/care_mesh_pro/` 严禁创建。所有 `.epcb2` 故障变异实验一律在 `D:\Wish2Care_Toolchains\tmp\` 一次性副本上执行。
2. **`firmware/v3_core/` 演进兼容要求**：本阶段允许在 `firmware/v3_core/care_v3.h`、`care_v3.c` 及 `wish2care/v3/firmware_gen_v3.py` 中优雅扩展非阻塞/交织 `CT` 采样与联合仿真桥接能力，但**必须 100% 保持 `M0/M1` 既有 15 组核心场景、`T1..T4` 主机仿真（9 / 141 / 227 / 279 项检查）及 10 个 PlatformIO ESP32 编译目标全部零警告通过**。
3. **避免门禁串联重复跑全量测试集（重要提示）**：
   - 注意 `tools/verify_v3_m0_m1.py` 的默认入口绑定了 `039` 提审归档瞬间（`HEAD^ == c2a8314` 且 `039` 状态为 `review`），现 `039` 已更新为 `accepted` 且 `HEAD` 继续演进，因此 `M2` 校验 `M0/M1` 工程防退化时应直接调用 `tools/verify_v3_m0_m1.py --engineering`（或直接复用其工程校验函数），无需在 `039` 旧账务断言上机械卡死。
   - 在新建 `tools/verify_v3_m2.py` 总门禁时：`verify_release_closure.py` 的 `RG-14` 已经会在干净工作树上完整跑完一遍全仓 `pytest`（739+ 项）与受管文件密钥/隐私扫描；`verify_v3_m2.py` 可直接消费同一次 `HEAD` 的 `RG-14` JUnit/扫描回执并叠加 `M0/M1 --engineering` 与 `M2` 专项门禁，避免单次门禁命令把全套 `pytest` 重复跑两遍，同时确保 Windows 全量非原生回归与 Ubuntu PR CI 耗时严格可控（Ubuntu CI 总时长目标 `<= 4 分钟`）。

### 2.2 环境卫生、离线执行与多子代理并发规范
1. **C 盘零污染与零会话干扰**：所有临时编译、`.epcb2` 变异副本、`ngspice` 工作目录与 PlatformIO 构建缓存 `100%` 置于 `D:\Wish2Care_Toolchains\tmp\` 下，`%USERPROFILE%\.platformio` 必须保持不存在。`M2` 全程依托离线 `.epcb2` 解析、`lceda-std.elib`、`ngspice CLI`、`GCC` 与 `PlatformIO` 即可完成，**严禁触碰任何 `origin == "user"` 的嘉立创EDA 会话**（若运行任何自建 CLI 探针，结束时必须保证 `remaining_cli == 0`）。
2. **积极使用子代理分波次并行（常规 `< 24`，硬上限 `<= 32`）**：按正交模块（如 `.epcb2` 三域物理提取器、C99 联合仿真桥与状态接力调度器、三大反事实实验与 `care_v3` 非阻塞 `CT` 升级、单测与总门禁）分波次并发推进，Git 写入与主仓合龙由唯一主执行者串行负责；整轮提交严格控制在 **`5–8` 个高内聚 Commit**，推送 `origin/main` 并确保业务代码提交与最终归档提交的远端 GitHub Actions CI 全部 `success`。

---

## 3. M2 详细工程架构与子任务规范

### M2.1 位号无关的 `.epcb2` 物理电路与供电寄生提取器（`wish2care/v3/physics_extractor.py`）

在 `wish2care/v3/native.py`（`parse_native_epcb2`）基础上，构建从真实 `.epcb2` 物理图元到参数化 SPICE 子网表的反向提取引擎：

1. **元件电参数真实溯源（禁止按 `ref == "R22"` 硬编码数值）**：
   - 每个元件的阻值、容值、二极管/MOSFET/LDO/运放模型类型必须由 `.epcb2` 解析出的真实 **`lcsc_id`（`Supplier Part`）+ 内嵌 `DEVICE` 属性 / `lceda-std.elib` 元数据 + `PAD_NET` 焊盘网络拓扑角色** 唯一解析确定（例如 `C31850 -> 22 kΩ`、`C25804 -> 10 kΩ`、`C22809 -> 15 kΩ`、`C22978 -> 3.3 kΩ`、`C23162 -> 4.7 kΩ`、`C22775 -> 100 Ω`、`C25803 -> 100 kΩ`、`C14663 -> 100 nF`、`C45783 -> 22 µF` 等；若遇到无法识别电参数的未知无源/有源料号，显式返回结构化 `BLOCKED / unknown_part_parameter`，严禁静默回退默认常数）。
2. **关键走线与覆铜连接寄生提取（诚实一阶铜几何模型）**：
   - 对 `.epcb2` 中的 `LINE`（铜走线）、`VIA`（过孔）与已求解 `POURED`（覆铜多边形）建立同网物理连通图：
     - 对走线主导的供电/采样支路，按实测中心线长度 $L$、线宽 $w$ 与外层 `1 oz` 铜厚（$t = 35\ \mu\text{m}$，$\rho_{25^\circ\text{C}} = 1.724 \times 10^{-8}\ \Omega\cdot\text{m}$，过孔按显式披露的固定等效电阻如 $1.0\text{ m}\Omega/\text{via}$）提取一阶直流寄生电阻 $R_{\text{trace}} = \rho \frac{L}{w \cdot t}$；
     - 对经 `POURED` 覆铜直接连通的参考地/电源焊盘，首先通过几何相交核验焊盘/过孔确实落在对应网络的已求解 `POURED` 多边形内（若切断连接或孤立未连，提取器必须识别为断路而非默认直连 `0` 节点），并以显式文档化的小等效薄片电阻下界接入网表（严禁伪称三维电磁场有限元精度）。
3. **必须完整覆盖的三大提取物理域（基于冻结 `R6` `PCB1..3.epcb2` 只读输入）**：
   - **D1 供电、OR-ing、压差稳压与受控动态负载域**：覆盖 `PCB1`（USB-C 输入、PPTC、`SS14` + `AO3401A` 电源切换、`15k/10k` `VBUS_SENSE_ADC` 真实分压支路、储能电容、LDO、`3V3` 轨及导引灯 PWM / 蜂鸣器 / 基础 MCU 动态负载接口）与 `PCB2`（`VBAT` 输入、电池分压检测支路、外设电源门控开关与 `3V3` LDO 轨）；
   - **D2 双量程非侵入式 `CT` 模拟前端域**：覆盖 `PCB1` `CT` 接口、`100 Ω` 采样负担电阻、`VREF_DIV` 偏置分压与退耦电容、`MCP6002` 双运放缓冲高量程通道（`CT_HI_ADC`，增益 $1\times$）及闭环同相放大低量程通道（`CT_LO_ADC`，增益 $1 + R_{\text{fb}} / R_{\text{g}}$ 由板上实装反馈电阻动态算出，含轨到轨输出摆幅饱和限幅）与输出 `RC` 抗混叠滤波；
   - **D3 四态终端电阻监督回路（`EOLR`）域**：覆盖 `PCB1 / PCB3` 板上上拉电阻、下拉电阻、连接器焊盘网络及外接远端终端电阻/按键/断线/短路四态激励支路。
4. **两项防作弊不变性与断路对照检验**：
   - **位号重命名恒等性（Designator-Renaming Invariance）**：在隔离 `.epcb2` 副本中批量重命名非连接器内部器件位号（例如将 `R22 -> R220`、`R21 -> R210`、`U4 -> U40` 等，保持 `lcsc_id`、`PAD_NET` 与走线几何不变），提取出的规范化子网参数与 `ngspice` 关键节点电压波形差值必须 `<= 1e-6 V`；
   - **零电源与物理断网对照（Zero-Power & Open-Net Controls）**：外部激励源置 `0 V` 时所有提取节点稳态/瞬态电压严格为 `0.0 V`；在隔离 `.epcb2` 副本中将某采样/供电引脚 `PAD_NET` 改为空网或断开连接时，提取网表与仿真结果必须真实反映开路/失电，绝不回退手写常数。

### M2.2 多速率虚拟事件时钟与 `ngspice CLI ↔ 共享 C99` 双向联合仿真器（`wish2care/v3/cosim.py`）

1. **真实编译 C99 核心在环（Compiled Shared-Core-in-the-Loop）**：
   - 通过 `GCC` 将 `firmware/v3_core/care_v3.c` 编译为宿主可调用的受控步进桥接层（可采用 `ctypes` 共享库或长驻标准流确定性步进可执行程序，临时产物统一放 `D:\Wish2Care_Toolchains\tmp\`），直接实例化 `care_v3_node_t` 并注入回调 `care_v3_hal_t`。
   - **单一真相铁律**：所有 `VBUS` 掉电判定（`< 1740 mV`）、`EOLR` 四态迟滞阈值与三帧消抖确认、`CT` 16 点整周期均方根/峰值因数与双窗风险计数、`care_occupancy_governor` 三态转换、声光导引输出占空比及 `38` 字节协议帧编解码，**100% 由编译后的 `care_v3.c` 执行**，Python 调度器只负责推进虚拟事件时钟、交换模拟采样/数字控制量并调用 `ngspice CLI`。
2. **多速率事件驱动与 `.ic / uic` 因果状态接力**：
   - 继承并扩展 `wish2care/v3/ngspice_relay.py`：在相邻固件事件边界 $[t_k, t_{k+1}]$ 上，将上一区间末态全部独立储能元件状态（电容电压、必要的电感电流）通过 `.ic` 注入下一区间网表，并将固件当前时刻输出的 `PWM` 波形（如 `120‰` 或 `600‰` 导引灯、无源蜂鸣器载波）与 `GPIO` 门控开关映射为下一区间的受控分段线性源 `PWL` / 行为负载支路。
   - **因果切分保护**：当外部物理故障事件（如 `VBUS` 跌落边沿、拉绳断线瞬间、家电突加负载）发生在两个常规固件 tick 之间时，事件时钟必须在外部边沿与固件采样时刻精确对齐分段，禁止让固件提前读到未来时刻电压或漏掉状态跳变。
   - **提取网表上的连续求解资格复核（G08 核心判据）**：在从真实 `PCB1.epcb2` 提取出的 **D1 UPS + 动态负载网表** 上，将联合仿真记录下的完整固件输出控制序列回灌至单次不切分连续 `ngspice` 求解器做基准对照，必须同时满足：
     - `3V3` 轨关键检查点与全轨最大绝对电压误差 `max_3v3_error_mv <= 2.0 mV`；
     - 储能支路与负载支路电荷积分相对误差 `storage_error_pct <= 1.0%`、`load_error_pct <= 1.0%`；
     - 采样时刻最大时间网格偏移 `max_sample_offset_us <= 25.0 µs`。

### M2.3 三大反事实物理实验与 `care_v3` 非阻塞采样升级（`wish2care/v3/experiments_m2.py`）

1. **实验 E1：一颗误装的 `R22`（`22 kΩ -> 10 kΩ`），掩盖救命拉绳断线并触发 CeGIS 反例拦截**
   - **基准正例（Nominal `PCB1.epcb2`，`R22 = C31850 22 kΩ`）**：模拟外部拉绳线路经历 `ARMED -> PANIC -> OPEN（拉绳被扯断或线束脱落）`，`.epcb2` 提取网表经 `ngspice` 算出 `OPEN` 态 `V(EOLR_ADC) ≈ 2.269 V`（`>= 1800 mV`），`care_v3.c` 连续 3 帧采样后准确置位 `CARE_V3_LOOP_EVENT(i, CARE_V3_OPEN)` 并触发故障告警。
   - **反事实故障注入（Mutated `PCB1.epcb2` 副本，仅将 `R22` 器件记录从 `C31850 22 kΩ` 替换为 `C25804 10 kΩ`，固件与测试代码一行不改）**：同样施加外部拉绳断线 `OPEN` 故障，提取器自动生成 `10 kΩ` 下拉网表 -> `ngspice` 算出开路分压跌落至 `~1.650 V` -> `care_v3.c` `loop_step()` 因 `1650 mV < 1800 mV` 将断线误判为 `CARE_V3_ARMED`（`0` 告警位，形成致命静默假正常！）-> 联合仿真行为契约校验器立即捕获 `expected=CARE_V3_OPEN, actual=CARE_V3_ARMED`，输出包含 `board / net / ref / actual_lcsc_id / actual_ohm / measured_mv / threshold_mv` 的结构化 **CeGIS 物理反例报告**。
   - **阻值公差四角校核**：对标准 `10 kΩ / 22 kΩ` 组合附加 `±1%` 与 `±5%` 最坏阻值公差角扫描，证明标准选型在 `SHORT / PANIC / ARMED / OPEN` 四态均保有确定性噪声裕量。

2. **实验 E2：外电掉电触发固件 `120‰` 导引灯与外设门控，反向改变后续供电放电轨迹**
   - 在从 `PCB1.epcb2`（及 `PCB2.epcb2` 受控外设支路）提取的真实电源网络上，施加完全相同的 `VBUS` 断电斜坡激励：
     - **闭环组（Firmware Closed-Loop Active）**：`VBUS` 跌落经提取的 `15k/10k` 分压网络使 `V(VBUS_SENSE_ADC)` 跌破 `1740 mV`，`care_v3.c` 在首个检出 tick 置 `ups.peripherals_shed = true`、输出 `120‰` 导引灯 `PWM`（或在存在未确认告警时叠加声光负载；在带 `radar_gate` 的节点切断外设供电门控）；
     - **反事实对照组（Counterfactual Output Policy）**：在同一电路与同一 `VBUS` 掉电时刻下，对比不同固件掉电输出策略（如掉电强制关闭导引灯 `0‰` vs 维持高亮告警 `600‰` / 不切外设门控）。
   - **必验因果判据**：
     1. 在 `care_v3.c` 检出 `VBUS_SENSE_ADC < 1740 mV` 之前的区间 $[0, t_{\text{detect}}]$，两组 `VSYS` 与 `3V3` 电压轨迹必须逐点一致（绝对差 `<= 1e-6 V`，证明无非因果预知）；
     2. 在 $t > t_{\text{detect}}$ 的掉电保持区间，两组储能电容放电斜率、`VSYS / 3V3` 电压轨迹、`3V3` 维持在 `>= 3.0 V` 有效工作阈值以上的保持时长（Hold-up Time）及负载总消耗电荷 $\Delta Q_{\text{load}}$ 呈现严格符合功率守恒的单调物理差异。

3. **实验 E3：`CT` 自动换挡（`20 ms -> 40 ms`）与 `EOLR` 三帧紧急呼救的并发时序冲突及非阻塞交织修复**
   - **物理与时序耦合场景**：在提取的 `PCB1` **D2 双量程 `CT` 前端 + D3 `EOLR` 回路** 同节点上，同时注入：
     - 一路使低量程 `CT_LO_ADC`（`7.67x` 增益）发生轨到轨削波饱和（超出 `[150, 2450] mV`）的家电大功率 `50 Hz` 交流电流（迫使固件从 `LO` 切换到 `HI` 量程重采）；
     - 在第一个 `CT` 窗口启动后不久（如 `+2 ms`），床头老人按下 `EOLR` 紧急呼救按钮（`PANIC`，`V(EOLR_ADC) ≈ 0.68–0.85 V`）。
   - **对比度量与 `care_v3` 调度升级**：
     1. **基线同步阻塞模式度量**：在虚拟事件时钟下真实计入每次 `16 × 1250 µs = 20.0 ms` 的 `CT` 整周期采样耗时；定量测出当 `ct_step()` 在单次 tick 内同步连续阻塞 `LO (20 ms) + HI (20 ms) = 40 ms` 时，`EOLR` 完成 3 帧稳定确认（`stable_frames == 3 -> CARE_V3_PANIC`）的端到端延迟膨胀值（例如从标称 `10 ms` 周期下的 `~20–28 ms` 膨胀至 `>= 80–120 ms`）。
     2. **`firmware/v3_core/` 非阻塞 / 采样交织调度升级**：在 `firmware/v3_core/care_v3.h` 与 `care_v3.c` 中引入清晰、无全局静态状态的**非阻塞 `CT` 逐点/分片状态机接口**（例如支持 `1.25 ms` 逐样本推进或跨 `10 ms` 安全 tick 分步完成 `LO` 窗口与下一周期 `HI` 换挡重采，同时保留原有同步 `care_v3_node_tick + ct_window` 作为兼容包装或无 `CT` 阻塞回退，确保 `M1` 所有既有调用点零破坏！），并同步接入 `wish2care/v3/firmware_gen_v3.py` 生成代码。
     3. **修复后闭环证明**：在**完全相同的并发大功率 `CT` 削波 + `EOLR` 紧急呼救激励**下，证明升级后的非阻塞交织调度将 `EOLR` `CARE_V3_PANIC` 三帧确认延迟恢复至 **`<= 30.0 ms`**（严格满足 `SupervisedLoop` 紧急安全响应契约），同时 `CT` 自动换入 `HI` 量程后的功率解算误差仍控制在额定容差内（如与理论/稳态功率偏差 `<= 5%`），且 `T1..T4` 全部主机仿真与 10 个 ESP32 目标重新编译/核验零警告通过！

### M2.4 CLI 入口、8 项确定性门禁（`tools/verify_v3_m2.py`）与交付归档

1. **新增 CLI 子命令**：在 `wish2care/cli.py` 中新增离线确定性入口 `wish2care cosim-verify`（支持 `--experiment E1|E2|E3|all`、`--output-dir` 及在隔离副本上指定器件故障参数如 `--fault R22=C25804`），正常全绿返回退出码 `0`，检出物理/时序契约违例或缺失关键器件参数（`BLOCKED`）时返回退出码 `2` 并输出结构化诊断 JSON。
2. **新建 Phase 3B 总门禁脚本 `tools/verify_v3_m2.py`**，输出定版证据至 `artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/`（单 JSON `<= 500 KB`，附 `sha256-manifest.json`），逐项硬校验以下 **8 项 `V3M2` 门禁**：
   - `V3M2-01_FROZEN_AND_PHASE3A_NON_REGRESSION`：`v0.3` 与 `v2.0 R6` `14/14` 门禁通过，冻结路径零改动，`M0/M1` `V3G-02..09` 工程防退化全绿；
   - `V3M2-02_EPCB2_THREE_DOMAIN_EXTRACTION_AND_INVARIANCE`：从真实 `.epcb2` 提取 D1/D2/D3 三域网表成功，位号重命名恒等性（`<= 1e-6 V`）、`0 V` 零电源对照（`0.0 V`）、断网对照与未知料号 `BLOCKED` 阻断全部通过；
   - `V3M2-03_COMPILED_C99_MULTIRATE_STATE_RELAY`：真实编译 `care_v3.c` 在环驱动，且在提取的 `PCB1` 电源动态负载网表上分段 `.ic / uic` 状态接力与单次连续 `ngspice` 求解对照满足 `max_3v3_error_mv <= 2.0 mV`、电荷积分相对误差 `<= 1.0%`、采样偏移 `<= 25.0 µs`；
   - `V3M2-04_EXPERIMENT_E1_R22_MISSTUFF_CEGIS`：标准 `22 kΩ` 断线检出 `CARE_V3_OPEN` 通过、`10 kΩ` 误装掩盖断线被自动拦截并产出精确 CeGIS 物理反例、四态阻值公差角扫描通过；
   - `V3M2-05_EXPERIMENT_E2_BIDIRECTIONAL_POWER_FEEDBACK`：掉电检出前波形逐点因果一致，检出后固件 `120‰` PWM / 门控策略真实改变 `ngspice` 储能放电轨迹、保持时间与负载电荷积分；
   - `V3M2-06_EXPERIMENT_E3_CT_EOLR_CONCURRENCY_AND_NONBLOCKING_FIX`：准确测出同步 `40 ms` 双窗阻塞对 `EOLR` 三帧紧急确认延迟的膨胀，升级后的 `care_v3` 非阻塞交织调度将并发 `PANIC` 确认延迟恢复至 `<= 30.0 ms` 且 `CT` 高量程功率收敛准确，`T1..T4` 主机与 10 个 ESP32 目标零警告复核通过；
   - `V3M2-07_CROSS_PLATFORM_PYTEST_AND_CI_SPEED`：新增 `tests/test_v3_m2_*.py` 在 Windows（`ngspice 47`）与 Ubuntu CI（`ngspice 45.2+`）双平台全绿，`0` 失败、`0` 错误，Ubuntu CI 全流程耗时控制在 `<= 4 分钟`；
   - `V3M2-08_DELIVERY_MANIFEST_GIT_AND_CI_CLOSURE`：整轮 `5–8` 个高内聚 Commit，无 C 盘污染与残留 CLI 会话，受管文件密钥/隐私扫描 `0` 命中，定版证据与 `041` 提审单已推送 `origin/main` 且业务提交与归档提交对应 GitHub Actions CI 均为 `success`（避免递归哈希死锁，可沿用 `039` 成熟的双提交/草稿绑定机制，并允许后续阶段状态从 `review` 正常流转为 `accepted` 而不破坏工程复验入口）。

---

## 4. 交付物与提审清单（完成本单后新建 `041` 提审单）

完工并通过全部 8 项 `V3M2` 门禁与远端 GitHub Actions CI 后，请新建 `docs/handoffs/041-v3-m2-pcb-physics-and-bidirectional-cosim-review.md`（`交接类型: engineering_implementation (GPT -> Gemini)`，`状态: review`），清晰列出：
1. 本阶段 `5–8` 个高内聚工程提交表及对应的远端 GitHub Actions Run 链接；
2. D1/D2/D3 三大 `.epcb2` 提取物理域的实测元件溯源清单、走线寄生参数表与位号重命名不变性证据；
3. 实验 E1（`R22` `22 kΩ vs 10 kΩ` 电压与固件状态对比表）、实验 E2（不同固件掉电策略下的保持时间与电荷积分对比表）、实验 E3（同步阻塞 vs 非阻塞交织调度下的 `EOLR` 紧急确认延迟与 `CT` 功率对比表）；
4. Windows PowerShell 5.1 一键复现命令与已知物理模型边界披露（如一阶直流铜寄生与行为级 LDO/运放模型的适用频率/温度范围，严禁夸大宣称芯片晶体管级签核或实板安规认证）。
