# 038 Wish2Care 3.0 第一战役（M0 + M1）：跨域真相校准、原生工具链资格预研与参数化多板综合实施蓝图

- 文档编号：`038`
- 阶段名称：Wish2Care 3.0 Phase 3A（`M0` 真相校准与原生/物理资格预研 + `M1` 统一意图契约、`TypedModuleBlock` 16 模块库与 Z3/MaxSMT 多板综合器）
- 交接类型：`audit_and_stage_plan (Gemini 4 -> Codex / GPT)`
- 状态：`accepted`
- 创建时间：`2026-12-14 20:40 Asia/Shanghai`
- 最后更新：`2026-12-15 08:25 Asia/Shanghai`
- 当前负责人：Gemini 4（`039` 独立复核已通过并归档，转入 `040` Phase 3B / `M2`）
- 下一阶段接手者/Agent：Codex / GPT（接手 `040` 执行 Phase 3B / `M2` `.epcb2` 物理提取与双向联合仿真）
- 关联基线与依据：
  - 已封版归档 Git 起点：`main@e68242d`（`origin/main` 已同步 `2.0 R6` 完整证据链）
  - 3.0 总体架构宪章：[docs/v3-master-blueprint.md](../v3-master-blueprint.md)
  - 前序人工拍板记录：[037 封版验收与立项拍板单 §4](037-gemini-audit-and-plan-r6-accepted-and-human-release-gate.md)

---

## 1. 本阶段战略目标（M0 -> M1 顺序贯通）

本规划单是 `Wish2Care 3.0` 的立项首战，按严格前置门禁串联 **`M0`（底座真相校准与高风险工具链资格实验）** 与 **`M1`（参数化多板综合与同源可实例化固件体系）** 两个里程碑：

1. **双代历史基线 100% 零退化保护**：在不破坏 `v0.3 CareNode-Mini` 与已封版 `v2.0 R6 CareMesh Pro`（`tools/verify_release_closure.py` `14/14 PASS` 必须全程保持全绿！）的前提下，开辟清晰的 `3.0` 模块化命名空间（`wish2care/v3/`、`firmware/v3_core/`、`tools/verify_v3_m0_m1.py` 与 `artifacts/v3/039-m0-m1-foundation-and-synthesis/`）。
2. **`M0` 消除六大底层事实分裂并跑通三大工具链资格探针**：
   - 补齐原生 `.epcb2` 解析器完整语义，落地 **`SBH-011`（外接负载供电域/低侧门控线束绕过/回灌检查）** 与虚拟验证友好的 **`ActiveBuzzer / PassiveTransducer` 双类声学及 `LEDC` 独立定时器契约**，建成基于真实 `.epcb2` 变异副本的 **端到端故障变异检出率框架（Mutation Score）**；
   - 建成主机与 ESP32 100% 共用的**可实例化 C99 节点状态机**，落地 **`care_occupancy_governor` 三态占用/离家/失联安全退化状态机** 与带启动代次、心跳租约的版本化多节点帧协议；
   - 实跑 **`NGSPICE-Q1`**（跨平台 `ngspice CLI` 分段 `.ic` 状态接力 vs 连续求解资格对照）以及嘉立创EDA 4.1.126 **`CAD-Q1`（全新空工程从零建板、双电阻连线、`importChanges` 同步与重开逐焊盘对账）** 和 **`CAD-Q2`（`HDC1080 C82227` 与 `2.50 mm` 精确节距 `XH` 封装原生实例化资格对账）**；
   - 清理现有 `pytest` 套件中的重复昂贵构建，建立内容寻址只读会话共享夹具。
3. **`M1` 终结自然语言与多板硬件的双轨割裂**：
   - 落地 `CareIntentContract` 与 16 个 `TypedModuleBlock` 强类型软硬协同功能块；
   - 建成统一的 **Z3 / MaxSMT 多板分区、器件选型、GPIO、LEDC 定时器、通信链路与三档透明报价综合器**，由**同一个编译入口**真实生成 **T1（单板床头 `pcba_batch10_unit_rmb <= ¥160`）、T2（双板纯无线 ESP-NOW，无 Hub/RS-485）、T3（三板全功能）、T4（四板跨区扩展）** 四套差异化 `FamilyDesignIR` 与同源可实例化 C99 固件，并通过 GCC 主机仿真与 PlatformIO ESP32 全目标零警告编译！

---

## 2. 红线边界、防退化分层与执行纪律（必守提示词级约束）

### 2.1 双代冻结基线防破坏红线（关键！）
`tools/verify_release_closure.py`（`2.0 R6` 14 门校验器）对以下路径有逐字节/LF-SHA256 或精确结构绑定，**严禁直接篡改破坏**：
- 只读历史 CAD 与固件目录：`designs/care_node_mini/`、`firmware/care_node_mini/`、`designs/staging/care_node_mini_e2e/`、`designs/staging/care_mesh_pro_v2/`（17 文件）、`firmware/care_mesh_pro/`（绑定 `034-.../platformio-rebuild.json`）、`artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`；正式目录 `designs/care_mesh_pro/` 未经后续 M5 Human Gate 批准严禁创建。
- 兼容性契约：`build_care_mesh_pro()`、`run_theater()`、`run_fixture_matrix()`（`20` 例 v2 矩阵摘要）的既有 `v2` 默认返回契约必须保持兼容，确保 **`tools/verify_release_closure.py` 在本阶段完工后依然 `14/14 PASS`**。所有 `3.0` 新架构代码统一组织在 `wish2care/v3/`、`firmware/v3_core/`（及生成的 `firmware/care_mesh_v3/` 或 `D:` 盘构建树）、`tools/eda_boundary/v3_*.py`、`tools/verify_v3_m0_m1.py` 与 `wish2care.cli` 新增的 `v3-*` 子命令下（同时将 `family-plan` 增加 `--engine v3` 或新增 `compile-system` 统一入口）。

### 2.2 环境、会话与仓库卫生红线
1. **C 盘零污染**：所有临时工作区、PlatformIO 构建目录（`PLATFORMIO_CORE_DIR`、`--build-dir`）、嘉立创EDA 资格探针临时工程（`CAD-Q1/Q2`）与 `pytest` 缓存必须 `100%` 位于 `D:\Wish2Care_Toolchains\` 下，`%USERPROFILE%\.platformio` 保持不存在，仓内无 `.pio`。
2. **嘉立创EDA 会话边界**：严禁附着、操作或关闭任何 `origin == "user"` 的用户窗口；`CAD-Q1/Q2` 必须使用自建隔离可见 CLI 会话（`origin == "cli"`）在 `D:\Wish2Care_Toolchains\tmp\` 隔离目录下执行，验证完毕并采集回执后**必须受控关闭全部 `origin == "cli"` 会话**（`remaining_cli == 0`）。
3. **JSON 证据体积卫生**：入库至 `artifacts/v3/039-m0-m1-foundation-and-synthesis/` 的单个 JSON 文件体积严格控制在 `<= 500 KB`，不提交大型临时二进制或 `.env.local`。

### 2.3 行为纠偏与多子代理并发编排规范（常规 `< 24`，硬上限 `<= 32`）
1. **物理安全刚性 vs 非安全字面自适应对齐（禁止机械自锁）**：严守电气正确性、网表/引脚零偏差、原生严格 DRC 零错误零警告、真实求解零假数据等硬不变量；当遇到 `lceda-std.elib` 库字段、4.1.126 API 参数签名（如 `importChanges` 参数个数实测）、编译器头或工具输出格式的非安全性表征差异时，**明确授权你按实测物理真相直接校准适配器与校验脚本，并在 `039` 中附 SHA-256 证据披露**，严禁因抠旧字面值而自判 `FAIL` 停摆。
2. **严禁“沙盒孤岛综合征”（强制主仓合龙与远端 CI 绿灯）**：`D:\Wish2Care_Toolchains\tmp\` 仅用于存放单层扁平的 `CAD-Q1/Q2` 临时 CAD 探针与 PlatformIO/ngspice 临时编译产物（严禁套娃 4–5 层镜像副本）；**所有 `3.0` 源码、单测、资格回执摘要与交接文档必须完整落入 `E:\Wish2Care` 主仓，在真实 Git 工作树通过全量验证，完成规范分阶段 Commit（整轮控制在 `5–8` 个高内聚提交，禁试错刷屏），推送 `origin/main` 并确认远端 GitHub Actions CI 全绿！**
3. **积极创建子代理分波次并行推进（常规 `< 24`，绝对上限 `<= 32`）**：
   - 积极使用子代理（Subagents）并行拆解正交工作流，任意时刻活动子代理并发数**常规控制在 `24` 以下（推荐峰值 `8–18`），绝对峰值硬上限不超过 `32`（`<= 32`）**；超出时分波次（Wave Batching）回收再拉起。
   - **多读单写防撞锁**：嘉立创EDA CLI 会话 `invoke --session` 调用与 `E:\Wish2Care` Git 提交操作必须由**唯一专属写者串行执行**，严禁多子代理并发抢占窗口焦点。

---

## 3. M0 详细工程规范：跨域真相校准与三大工具链资格预研

### M0.1 声学器件虚拟验证最优契约与 `LEDC` 定时器资源隔离（用户立项第 3 条拍板）
为实现 `100%` 确定性虚拟验证（无需麦克风声学暗室即可严格证明电气与软件驱动正确性），在 `wish2care/v3/contracts.py` 中显式拆分两类声学换能器模型：
1. **`ActiveBuzzer`（有源直流电磁/压电蜂鸣器，`C255327 / GSD9605YB-3V2800` 正式归口此类）**：
   - 电气与驱动契约：`transducer_kind = "active_dc_cadence"`，`rated_voltage_v = (2.5, 3.5)`，`startup_current_ma = 45`，`steady_current_ma = 30`，`requires_flyback_diode = True`，`requires_ac_carrier = False`。
   - 固件控制契约：采用**确定性通断节拍包络门控**（如告警态 `120 ms ON / 80 ms OFF` 周期脉冲或固定频段独立占空比开关，最小有效导通脉宽 `>= 30 ms`），**严禁在共用 `LEDC` 定时器上执行伪扫频**，从根源消除扫频篡改同定时器 `NIGHT_LIGHT_PWM` 载波频率的串扰缺陷。
2. **`PassiveTransducer`（无源交流压电/电磁换能器，预留 `lceda-std.elib` 真实无源料号供 M1/M4 选配与换型）**：
   - 电气与驱动契约：`transducer_kind = "passive_ac_pwm"`，`carrier_freq_hz_range = (2000, 4000)`，`requires_ac_carrier = True`，**在 `ResourceContract` 中强制申请独占 `LEDC_TIMER` 实例**（禁止与不同频率的调光 PWM 共用同一 `LEDC_TIMER`）。
3. **`SBH-001` v3 双向升级（保持 v0.3 历史直流蜂鸣器负例 100% 兼容）**：
   - `SBH-001A`：`PassiveTransducer` 被静态直流常高驱动（无交流载波）-> `FAIL`；
   - `SBH-001B`：`ActiveBuzzer` 被接入变频扫频驱动或与异频 PWM 通道争用同一 `LEDC_TIMER` -> `FAIL`。

### M0.2 原生 `.epcb2` 完整解析、`SBH-011` 外设供电域检查与端到端故障变异框架
1. **原生解析补齐**：在不破坏旧接口的前提下扩展 `.epcb2` 物理提取器，从原生记录完整恢复 `lcsc_id -> catalog_id` 双向映射、双面 `KEEPOUT` 多边形、全部 `PAD_NET`、覆铜区域以及连接器位号到 `ConnectorContract / ExternalLoadContract` 的绑定。
2. **新增 `SBH-011`（外接负载供电域、门控拓扑与回灌适配检查）**：
   - 设电源轨扣除路径与开关压降后的负载端有效电压区间为 $[V_{\text{sup,min}}, V_{\text{sup,max}}]$，外接模块允许输入区间为 $[V_{\text{load,min}}, V_{\text{load,max}}]$，峰值供电能力 $I_{\text{avail,peak}} \ge I_{\text{startup,peak}}$。
   - 必须覆盖并固化 6 类确定性判定矩阵：① 单节锂电 `VBAT (3.0–4.2V)` 直供仅支持 `5V (4.5–5.5V)` 的外接毫米波模块 -> `FAIL`（将 R6 `PCB2 J5 VBAT + 旧 5V 雷达配置` 作为标准反例样本！）；② `3V3` 受控电源轨挂载经手册核实的 `3.3V` 微功耗毫米波模块 Profile -> `PASS`；③ 带 `5V VBUS` 节点挂载 `5V` 模块（且明确标注掉电离线退化语义）-> `PASS`；④ 低侧开关 `Q1`（`RADAR_RETURN`）被外接线束常接 `GND` 引脚短接绕过 -> `FAIL`；⑤ 外接模块无电压规格元数据 -> `BLOCKED`（严禁缺数据折算为零违规！）。
3. **端到端原生 `.epcb2` 故障变异评分（Mutation Framework）**：
   - 对 `SBH-001..011` 建立基于**隔离真实 `.epcb2` + C99 固件副本变异**的端到端测试集（在真实 `.epcb2` 文本记录与 C 源码上注入可控故障，经完整 `文件读取 -> 原生解析 -> 规则引擎` 链路检测），输出每条规则的 `applicable / inputs_complete / executed / detected` 四元组及总体 `Mutation Score = 100%`（所有有效注入变体 100% 检出）。

### M0.3 可实例化同源 C99 节点核心与 `care_occupancy_governor` 三态占用状态机
在 `firmware/v3_core/` 下构建与具体拓扑板数解耦的 C99 生产固件核心：
1. **彻底消除静态全局状态**：将 `care_bathroom_syncope`、`care_ct_appliance`、`care_eolr_safety`、`care_ups_blackout`、`care_mesh_link` 全部封装为纯实例上下文结构体（支持同一主机进程内并发实例化 1–6 个独立节点而不串状态）。
2. **`care_occupancy_governor` 三态状态机与版本化心跳租约协议（`protocol_version = 3`）**：
   - 帧结构显式包含：`magic`、`protocol_version (3)`、`node_id`、`boot_generation`、`seq_id`、`frame_kind (HEARTBEAT / EVENT / ACK / AWAY_CMD)`、`presence_flags`（门磁、存在、观测有效位、传感器预热位）、`battery_mv`、`dewpoint_centi_c`、`appliance_w`、`crc16`。
   - **三态转移铁律**：
     - `OCCUPIED`：存在有效本地按键/确认活动窗口（`60 s`）或任一房间有效在场观测；**注意：仅卫生间无人绝不推导为全屋离家**；
     - `AWAY_CONFIRMED`：仅当无活跃未确认告警时，经显式全屋离家确认手势（长按 `3 s` + `10 s` 内二次确认，或 `T4` 专设入户离家传感器组合确认）进入，任何新在场观测立即退出至 `OCCUPIED`；
     - `LINK_STALE_FAILSAFE`：冷启动未同步、必需传感节点心跳租约到期（常规心跳 `10 s`，租约超时 `30 s`，连续 `2` 帧新鲜有效心跳恢复）或传感器断电/预热观测无效时进入。
   - **失联安全退化不变量**：持续异常电器负载提醒条件固定为 $\text{Alert} = \text{PersistentLoadRisk} \land (\text{State} \in \{\text{AWAY\_CONFIRMED}, \text{LINK\_STALE\_FAILSAFE}\})$——**严禁因无线失联静默吞掉持续负载提醒，亦严禁把失联谎报为确认全屋无人**。
   - **主机与设备 100% 同源循环**：主机联合仿真器与 ESP32 `main.cpp` 必须调用同一个 `care_v3_node_tick(&node, &hal, now_ms)` 入口，且主机模拟引脚必须 `100%` 读取目标板生成的 `board_pins.h` 真实宏定义，彻底消灭“主机可达、板端不可达”断层。

### M0.4 三大高风险工具链资格实验（`NGSPICE-Q1` + `CAD-Q1` + `CAD-Q2`）
1. **`NGSPICE-Q1`（跨平台 CLI 分段 `.ic` 状态接力资格实验，`wish2care/v3/ngspice_relay.py`）**：
   - 针对包含储能电容、LDO 压差/ESR 与动态切换负载（模拟固件在 $t = 25\text{ ms}$ 读到掉电后开启 `120‰` 导引灯并切换外设负载）的 UPS/RC 电路，用同一激励分别执行：**① 单次完整连续 `ngspice` 瞬态求解**、**② 分为 3 段与 5 段的 `.ic / UIC` 状态接力求解**、**③ 移动分段边界后的重复接力求解**。
   - 硬验收判据：分段接力与单次连续求解相比，`3V3` 关键采样点最大绝对误差 `<= 2.0 mV`、储能与负载电荷积分相对误差 `<= 1.0%`、采样时间对齐偏差 `<= 25 µs`、零电源输入对照输出恒为 `0 V`，且在 Windows 与 Linux `ngspice` CLI 下均兼容通过。
2. **`CAD-Q1`（嘉立创EDA 4.1.126 从零建工程与 `importChanges` 闭环资格实验，`tools/eda_boundary/v3_cad_qualification.py`）**：
   - 在 `D:\Wish2Care_Toolchains\tmp\` 隔离目录中，启动自建 CLI 会话（`origin == "cli"`）：核实本机 `PCB_Document.importChanges` 真实 API 签名 -> `dmt_Project.createProject` 新建空白 `.eprj3` -> `dmt_Board.createBoard` -> `sch_PrimitiveComponent.create` 精确按 LCSC C 编号放置两颗真实电阻并读取运行时引脚热点完成正交连线与 `GND/3V3` 端口 -> 原生 `sch_Drc(strict=true)` 零错误零警告 -> `pcb_Document.importChanges` 同步至 PCB -> 核对 API 返回值、PCB 器件数、逐焊盘 `PAD_NET` -> 保存并关闭会话 -> 实跑 `format validate --lenient false` 零错误零警告 -> 重新打开回读确认器件 UUID 与逐焊盘网络 `100%` 持久保持 -> 关闭 CLI 会话确认 `remaining_cli == 0`。
3. **`CAD-Q2`（`HDC1080 C82227` 与 `2.50 mm` 节距 `XH` 接插件原生实例化资格对账）**：
   - 先由只读 `lceda-std.elib` 核查 `C82227`（`HDC1080DMBR`）以及库内 `2.50 mm` 精确节距立贴/卧贴连接器候选（对比现有 `C146125/126/127` 的 `2.54 mm` 焊盘跨度），再在自建 CLI 隔离会话中真实实例化至测试原理图并导入测试 PCB，逐针读取并归档其真实引脚角色、焊盘中心坐标、首末跨度（精确核验相邻焊盘中心距是否为 `2.500 mm ± 0.01 mm`）与散热焊盘 `EP` 属性，形成供 `M3/M4` 直接复用的已核实器件几何档案 `cad-qualification-r1.json`。
4. **测试集重复计算瘦身**：
   - 梳理 `tests/` 中重复调用 `build_workbench()`、`run_theater()`、`verify_circuits()` 的慢速测试，在不删减任何断言、不跳过真实求解的前提下，利用输入哈希绑定的只读 `pytest` 会话级共享夹具消除同一测试进程内的完全相同重复求解，记录优化前后耗时对比。

---

## 4. M1 详细工程规范：统一需求契约、`TypedModuleBlock` 与 Z3/MaxSMT 多板综合

在 `M0` 全部资格断言通过后，立即进入 `M1`：

### M1.1 `CareIntentContract` 与中文需求规范化编译器（`wish2care/v3/intent.py`）
1. 将中文照护愿望（支持离线确定性规则解析与 OpenAI-Compatible 模型结构化编译双入口汇合）编译为强类型 `CareIntentContract`：
   - 空间域（`zones`: `bedside / bathroom / kitchen / hallway / entryway` 等）；
   - 功能需求列表（每条含唯一 `req_id`、所在 `zone`、所需能力、响应目标区域、确认方式）；
   - 全局物理与经济约束（`budget_rmb_max`、`order_quantity` 默认 `10`、`battery_autonomy_days_min`、`prefer_wireless`、`allow_wired_rs485`、`blackout_guide_required`）；
   - 硬安全护栏（`camera: forbidden`、燃气阀/市电开关/门锁/自动给药等高危执行器在进入综合前直接 `blocked` 并返回退出码 `2`；**无法识别的关键物理需求显式返回 `unrecognized_requirement` 阻断，严禁静默回退成固定三板**）。
2. 同义中文表达（例如不同句式描述“卫生间漏水防晕倒无线传床头，不要有线总线”）必须归一化为等价的需求图摘要。

### M1.2 16 个 `TypedModuleBlock` 强类型功能块库（`wish2care/v3/modules.py`）
构建解耦于固定板名和固定位号的 16 个标准模块（`PowerInputUSB`、`BatterySupply`、`PowerORing`、`LowDropoutRail`、`ESP32Controller`、`EnvironmentalI2C`（含 `SHT30 C77361` 与 `HDC1080 C82227` 双候选契约）、`WaterSense`、`DoorContact`、`RadarPresence`（绑定经 `M0.2` 核准的 `3.3V` 受控电源域契约）、`SupervisedLoop`、`DualRangeCT`、`RS485Endpoint`、`WirelessEndpoint`、`NightLight`、`AlertOutput`（支持 `ActiveBuzzer` 与 `PassiveTransducer` 候选）、`HumanAck`）。
- 每个模块为纯不可变数据契约（严禁写成耦合外部进程的巨型上帝类），完整携带八维契约字段（电气、资源含 `LEDC_TIMER`、原理图局部端口契约、PCB 宏块包络尺寸与板边亲和性、SPICE 子电路接口、固件插件绑定、行为时限契约、LCSC 证据摘要）。

### M1.3 Z3 / MaxSMT 参数化多板综合器与三档报价引擎（`wish2care/v3/synthesizer.py`）
1. **真实联合约束求解（严禁写 `if T1 / elif T2` 静态模板分支！）**：
   - 由 Z3 / MaxSMT 求解模块到候选板实例分配 $x_{m,b}$、板实例启用 $y_b$、模块候选器件 $p_{m,k}$（例如在预算/续航压力下自动选择 `ME6211` vs `TLV75733`、`SHT30` vs `HDC1080`、基础库 vs 扩展库复用）、每板 ESP32 GPIO 分配 $g_{m,r}$（满足 `ADC1`、输入专用脚、启动绑带脚禁用、`RTC` 唤醒、以及**焊盘方位软目标优化**）、`LEDC_TIMER` 频率无冲突分配、跨区通信链路选择（同板直连 vs 跨板 `ESP-NOW` vs 跨板 `RS-485`）以及跨板共享扩展 SKU 换料费变量 $z_s$。
2. **三档透明报价数学实现（定点整数分核算，零浮点舍入漂移）**：
   - 对任意综合结果同步输出：`bom_unit_rmb = B(1)`、`pcba_batch10_unit_rmb = C(10)/10`、`pcba_first_article_rmb = C(1)`（明确标注换料费、物料阶梯价与估算边界）；
   - 未声明批量时严格执行 `pcba_batch10_unit_rmb <= budget_rmb_max`；若预算或续航物理不可达（例如要求 `<= ¥50` 或单板上请求 `8` 路 `ADC1` 模拟通道），求解器必须诚实返回 `status = "unsat"`、精确的 `unsat_core` 约束名称及最低可行成本参考值。
3. **同一综合器必须跑通并验证 4 套公开基准拓扑 + 反事实增删测试**：
   - **T1（单板极简床头守护版）**：床头柔光夜灯 + 拉绳监督回路 + 本地有源蜂鸣器/指示灯 + 一键确认，USB-C + 电池后备，**自动收敛为 `1` 块板**，且 `pcba_batch10_unit_rmb <= 160.00`；
   - **T2（双板纯无线卫浴-床头协同版）**：卫浴温湿露点/门磁/水浸/毫米波防晕厥（电池续航 `>= 180` 天）+ 床头声光振动确认伴侣，纯 `ESP-NOW` 无线组网，**自动收敛为 `2` 块板，且 BOM/IR/固件中完全不含 `SP3485`、`120Ω` 终端电阻、`CT` 前端与 `Hub` 中枢板**；
   - **T3（三板全功能旗舰版）**：覆盖全屋电器 `CT` + 双路 `EOLR` + 卫浴哨兵 + 跨房有线/无线双冗余床头伴侣，**自动收敛为 `3` 块板**；
   - **T4（四板多区扩展版）**：在全功能基础上新增独立厨房漏水/电器监测节点或走廊/入户离家确认节点，**自动收敛为 `4` 块板并建立 4 节点心跳租约表**；
   - **单调增删反作弊测试**：对任一拓扑在中文需求中增/删一项能力（如删掉“振动提醒”或新增“第二路拉绳”），必须观察到 `FamilyDesignIR` 中的模块实例、器件数、GPIO 分配与生成的固件源码同步精确增减！

### M1.4 多拓扑同源固件生成与 GCC 主机 + PlatformIO ESP32 全编译验证
1. `wish2care/v3/firmware_gen_v3.py` 直接消费任意综合产出的 `SolvedFamilyIR`（**禁止在代码生成器内部偷读默认配置或重新求解覆盖已有 GPIO 解！**），为该拓扑下的每一块启用板生成独立的 `board_pins.h`、模块实例配置表与 `main.cpp`（调用 `firmware/v3_core/` 共享状态机）。
2. **双目标真实编译闭环**：
   - **GCC 15.2 主机多节点联合执行验证**：对 `T1`、`T2`、`T3`、`T4` 分别编译主机多节点仿真运行器，验证各拓扑下的告警传播、ACK 闭环、`care_occupancy_governor` 状态迁移与失联安全退化；
   - **PlatformIO ESP32 真实交叉编译验证**：在 `D:\Wish2Care_Toolchains\tmp\` 构建目录下，对生成的 `T1`（1 板）、`T2`（2 板）、`T3`（3 板）、`T4`（4 板）全部节点目标执行真实 PlatformIO ESP32 编译，验证 **`0` 编译警告**、产出真实 `.elf / .bin` 固件镜像并将源码与二进制 SHA-256 记录入 `artifacts/v3/039-m0-m1-foundation-and-synthesis/v3-firmware-builds.json`（保留 `T3` 或全部拓扑代表性生成源码于受控目录供静态审计）。

---

## 5. 阶段总门禁（`tools/verify_v3_m0_m1.py`）与交付清单

新建确定性验收脚本 `tools/verify_v3_m0_m1.py`，一键执行并输出结构化报告 `artifacts/v3/039-m0-m1-foundation-and-synthesis/m0-m1-closure-report.json`，必须 **10/10 全项 `PASS`（退出码 `0`）**：

1. **`V3G-01_FROZEN_BASELINES_INTACT`**：`v0.3` 保护路径零修改，且调用 `tools/verify_release_closure.py` 验证 **`2.0 R6` 既有 `14/14` 门禁 100% 保持 `PASS`**，C 盘无 `.platformio`、活动 CLI 会话为 `0`。
2. **`V3G-02_ACOUSTIC_AND_TIMER_CONTRACT`**：`ActiveBuzzer`（`C255327`）直流节拍包络与 `PassiveTransducer` 独立 `LEDC_TIMER` 契约齐备，异频共用定时器冲突可被 Z3 阻止且可被 `SBH-001B` 检出，同时 `v0.3` 直流无源蜂鸣器历史负例继续被 `SBH-001A` 检出。
3. **`V3G-03_NATIVE_MUTATION_SBH_011`**：`SBH-001..011` 全部接通真实 `.epcb2` 原生解析链路（含 `SBH-011` 6 类供电域/低侧线束绕过矩阵），隔离 `.epcb2` 变异样本检出率 **`Mutation Score == 100%`**，缺输入显式返回 `BLOCKED`。
4. **`V3G-04_OCCUPANCY_AND_SHARED_C99_CORE`**：`care_occupancy_governor` 8 组必过正反例（含卫生间无人不误判全屋离家、心跳租约超时进入 `LINK_STALE_FAILSAFE` 不漏报持续负载、坏 CRC/重放帧不刷租约、重启代次同步）全部通过，主机与板端 `100%` 共享同一 C99 节点步进函数与真实 `board_pins.h`。
5. **`V3G-05_NGSPICE_RELAY_QUALIFICATION`**：`NGSPICE-Q1` 跨平台 CLI 分段 `.ic` 状态接力与单次连续求解对照满足 `3V3` 误差 `<= 2.0 mV`、电荷积分相对误差 `<= 1.0%`、采样时间偏差 `<= 25 µs`、零电源对照 `0 V`。
6. **`V3G-06_NATIVE_CAD_GREENFIELD_QUALIFICATION`**：嘉立创EDA 4.1.126 `CAD-Q1`（空白 `.eprj3` 双电阻建树、连线、严格 `sch_Drc==0`、`importChanges` 同步、保存关闭、`format validate --lenient false`、重开逐焊盘零偏差）与 `CAD-Q2`（`HDC1080 C82227` 及 `2.50 mm` 连接器封装原生实例化与焊盘跨度核验）回执完整绑定且 SHA-256 可复核。
7. **`V3G-07_UNIFIED_Z3_MULTIBOARD_SYNTHESIS`**：同一综合器编译中文需求产出 `T1`（1 板，`pcba_batch10_unit_rmb <= ¥160`）、`T2`（2 板无线，零 RS-485/CT 残留）、`T3`（3 板）、`T4`（4 板）及同义句等价摘要；单调增删功能时 IR/BOM/GPIO/固件精确联动；超限冲突需求返回精确 `unsat_core`。
8. **`V3G-08_THREE_TIER_QUOTE_INTEGRITY`**：定点整数分三档报价（`bom_unit_rmb`、`pcba_batch10_unit_rmb`、`pcba_first_article_rmb`）与 `lceda-std.elib` 真实基础/扩展库分类同源一致。
9. **`V3G-09_MULTI_TOPOLOGY_ESP32_AND_HOST_BUILDS`**：`T1–T4` 生成固件在 GCC 15.2 主机多节点仿真与 PlatformIO ESP32 交叉编译下全部 **`0` 警告通过**，`.elf/.bin` 头部与 SHA-256 完整绑定。
10. **`V3G-10_PYTEST_SPEED_GIT_AND_CI_CLOSURE`**：测试集重复计算瘦身生效，全量 `pytest` `0 failed, 0 errors, 0 skipped`（Windows 本机），受管文件零密钥/隐私命中，Git 工作树干净，整轮提交数符合 `AGENTS.md §4`（`5–8` 个高内聚 Commit），推送 `origin/main` 后远端 GitHub Actions CI `conclusion == success`，并提交 `docs/handoffs/039-v3-m0-m1-foundation-and-multiboard-synthesis-review.md`（状态置为 `review`）。
