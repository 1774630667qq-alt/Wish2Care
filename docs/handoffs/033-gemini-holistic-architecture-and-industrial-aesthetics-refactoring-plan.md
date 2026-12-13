# 033 全项目洁净室架构重构与工业级审美升级总规划（面向新一代 GPT 模型）

- 文档编号：033
- 阶段名称：Wish2Care 2.0（守望灯塔 · CareMesh Pro）全栈洁净室重构与工业审美跃迁（`R1`–`R6`）
- 交接类型：`stage_plan_and_holistic_refactor (Gemini -> GPT)`
- 状态：`ready_for_implementation`
- 创建时间：2026-12-13 11:38 Asia/Shanghai
- 最后更新：2026-12-13 11:38 Asia/Shanghai
- 当前负责人：Gemini 4（全局架构师与独立审计官）
- 下一阶段接手者/Agent：GPT 新一代主力模型（工程重构、嘉立创EDA 4.1.126 实机美学重绘、旗舰工作台 UI 与制造闭环执行）
- 前序文档：`docs/handoffs/032-goal-mode-full-production-closure-review.md`（已裁决 `changes_requested`）
- 审计证据包：`artifacts/eda_boundary_probe/033-gemini-holistic-audit-and-refactor/audit-evidence.json`

---

## 1. 背景与战役总目标

在 `022`–`032` 阶段，前序执行账号池出现模型能力退化（“交差式过门禁”），虽然完成了 `138` 颗物理器件基线（`65 / 29 / 44`）、`Z3` 引脚形式化分配、因果 `ngspice 47` 物理网表与 `PlatformIO` 交叉编译底座，但在**代码架构内聚性、实机闭环可复现性、固件/硬件细节真值以及全表面工业视觉审美**上留下了严重技术债（如仓外手工覆写 JSON、PCB 安全间距被调低至 `0.09 mm / 3.54 mil`、9 页原理图有 6 页空白且 P1 器件压盖标题栏、`pcb.png` 仍带黄色 DRC 叉号与叠压器件、前面板为 3 行空白画布、`workbench.html` 退化为圆点矩阵与 `<pre>` 原始 JSON 倾倒、根 `README.md` 仍停留在 v0.3 单板文档）。

现在用户已切换至**满血账号池与新一代 GPT 模型**（具备更强的系统架构能力与显著跃升的工业/UI 审美水平）。本规划单要求接手模型在**不破坏已验收硬件契约与非 C 盘红线**的前提下，执行一次**彻头彻尾的洁净室代码重构 + 全表面工业级审美升级**，将 `Wish2Care 2.0 (守望灯塔 · CareMesh Pro)` 打磨为真正可展示、可审计、可投板打样的旗舰级开源电子工程作品。

---

## 2. 不可逾越的契约红线与保留资产基线

1. **硬件与线束基线锁定（零冲突契约）**：
   - 严格保持用户已拍板的三板器件数量基线：**`CareCore-Hub = 65`、`CareSentinel-Wet = 29`、`CarePager-Mate = 44`（总计 `138` 颗，基础库占比 `>= 89.8%`）**，以及 `031-GM-4.3` 线束契约（`Hub <-> Pager` `RS-485` 三线、`Wet` 电池供电 + `ESP-NOW` 湿区无线电气隔离、`Hub` 外接双路 `EOLR` 与 `SCT-013` 开口互感器）。
   - 严禁修改任何高危安全护栏（0 摄像头、0 麦克风录音上云，硬阻断 220V 市电继电器、燃气阀、门锁与自动给药机构，板内最高电压 `<= 5.0V`）。
2. **文件边界与会话安全红线**：
   - 严禁触碰历史 v0.3 归档 `E:\Wish2Care\designs\care_node_mini\`（`git diff designs/care_node_mini/` 必须为空）。
   - 本轮所有 v2 源工程产出统一归档于 `E:\Wish2Care\designs\staging\care_mesh_pro_v2\`，**严禁在人工签收前创建 `designs/care_mesh_pro/`**。
   - 执行嘉立创EDA 4.1.126 CLI（`E:\lceda-pro\lceda-pro.exe`）前必须先查 `session list --json`：严禁关闭、切换或注入任何用户手工打开的 GUI 会话（`origin: "user"`，如历史记录中的 `c6f248d2-...`、`09c9c224-...`）；仅允许操作自己通过 `lceda-pro.exe open` 创建的独立 CLI 会话，并在任务结束时清理自己创建的临时会话。
3. **非 C 盘落盘红线**：
   - 所有 Python 虚拟环境、缓存、`PlatformIO`、`ngspice 47`、`FreeRouting 2.6.0`、编译产物与交换文件必须位于 `D:\Wish2Care_Toolchains\`（`Test-Path "$env:USERPROFILE\.platformio"` 必须恒为 `False`，仓库内不得残留 `.pio/`）。
4. **品牌术语规范**：
   - 中文文档与界面一律使用 **嘉立创EDA**，英文标识统一使用 **EasyEDA**。

---

## 3. 六大重构与工业审美升级工作流（`R1` – `R6`）

### `R1` · 全仓代码架构洁净室重构与降智期技术债清零

1. **消除“脑裂”子电路层（统一 `wish2care/subcircuits/` 与 `wish2care/families/care_mesh_pro.py`）**：
   - 当前 `wish2care/subcircuits/{power_ups,analog_afe,peripherals_and_bus}.py` 是与主流程完全脱节的 25 行旧桩（使用假封装 `(-0.8,-0.8)`），而 `care_mesh_pro.py` 内部另写了一套 `_Circuit`。
   - **重构要求**：将参数化子电路构建逻辑真正收敛为一套同源组件（例如由 `wish2care/subcircuits/` 提供带真实 `CATALOG` 封装尺寸、网络角色和原理图功能分区标签 `sheet_group / block_id` 的子电路构建原语，`care_mesh_pro.py` 通过组合这些子电路装出 `65 / 29 / 44` 三板 `FamilyDesignIR`，同时保持 `power_ups()`、`analog_afe()`、`peripherals_and_bus()` 公共函数签名兼容既有单元测试）。
2. **拆分 `eda_adapter/` 巨石脚本并完整收编仓外 `goal-032` 游离逻辑**：
   - 当前 `eda_adapter/builder.py` 内嵌 500+ 行单行拼接 JS 字符串，且 `eda_adapter/family_builder.py` 仍硬编码指向 `Staging 030`，导致 `032` 的实际重排、网表对账、FreeRouting 回导全部沦为 `D:\Wish2Care_Toolchains\goal-032\` 下不可复现的手工脚本（甚至出现了 `write_routing_evidence.py` 手工硬编码 `routing-result.json`）。
   - **重构要求**：保留 `eda_adapter/builder.py` 对 v0.3 `run_e2e_suite.py` 的向后兼容接口，同时为 v2 多板家族建立清晰的分层模块：
     - `eda_adapter/sch_multipage.py`：真正按功能分页布局、绘制分区框/工程注释、真实子电路正交连线与逐页原生 `sch_Drc.check(true,false,true)` + 高清分图导出；
     - `eda_adapter/pcb_layout_engine.py`：真正接入 `pcb_placer.py::anneal_place()` 与运行时真实焊盘/丝印包络避碰，落实边缘连接器朝外对齐、去耦电容紧贴 IC（`<= 3.5 mm`）、M3 安装孔禁布与 ESP32 天线净空；
     - `eda_adapter/freerouting_pipeline.py`：自动化执行 `getDsnFile` -> `FreeRouting 2.6.0` -> `clearRouting` + `importAutoRouteSesFile` -> 双面 `GND` 覆铜 -> 丝印位号避让重排 -> 原生 `6 mil` 规则 `pcb_Drc` -> 实时导出最新 `pcb.png / gerber.zip / bom.csv / pick-and-place.csv`；
     - `eda_adapter/panel_synthesizer.py`：基于 `lceda-pro.exe doc format --search Panel` 官方格式规范确定性生成 `85.0 × 60.0 mm` 适老前面板 `.epan2`，经 `format validate --lenient false` 零错误校验后在隔离会话同步导出高清 `panel.png`；
     - 通过 `python -m wish2care.cli build-family-eda --output artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics` 一键驱动全链路，**彻底废除手工编造任何结果 JSON 的做法**。
3. **固件目录去重与一次性脚本/大体积垃圾清理**：
   - 重构 `wish2care/firmware_gen.py::generate_family()` 与 `firmware/care_mesh_pro/`：消除当前同一份 `.c/.h` 被同时复制进 `common/`、`src/` 及 `<board>/src/` 四处的混乱结构。保留唯一的共享源码目录 `firmware/care_mesh_pro/common/` 与三板各自纯净的 `firmware/care_mesh_pro/<board>/src/{board_pins.h, main.cpp}`，由顶层 `firmware/care_mesh_pro/platformio.ini` 统一管理三个环境（`carecore_hub`、`caresentinel_wet`、`carepager_mate`），清理各子目录下遗留的重复 `.c/.h` 副本。
   - 清理 `tools/` 下的里程碑一次性脚本（将 `generate_024_evidence.py`、`generate_026_evidence.py`、`generate_028_evidence.py`、`verify_031_goal_closure.py` 收敛为语义清晰的常驻工具 `tools/verify_release_closure.py`，如旧单测引用旧入口可保留极薄转发层或同步更新对应测试）。
   - **严控 Git 证据体积**：`034` 新证据目录严禁提交数十万行的原始 DOM/图元倾倒（如 28 万行的 `family-builder-report.json` 或无扩展名的重复文件 `family-plan`），单个 JSON 证据文件控制在合理结构化摘要与可审计指标规模（单文件 `<= 500 KB`）；并清理 `032` 目录中误提交的无扩展名重复文件 `artifacts/eda_boundary_probe/032-goal-mode-production-closure/family-plan`。

---

### `R2` · 硬件物理真值、固件状态机与工程经济学缺陷根治

1. **修复 `CareCore-Hub` 双路 `EOLR` 状态机串扰致命缺陷（`HWFW-01`）**：
   - 在 `wish2care/firmware_gen.py` 生成的网关主程序及对应模板中，**严禁** `EOLR1_ADC` 与 `EOLR2_ADC` 共用同一个 `care_eolr_engine_t g_eolr` 实例！必须声明独立的 `static care_eolr_engine_t g_eolr1;` 与 `static care_eolr_engine_t g_eolr2;`，并在 C99 宿主机测试中新增“单路拉绳 `PANIC` / 断线 `OPEN`、另一路 `NORMAL` 并发持续 10 拍必触发告警”的回归断言。
2. **修复双量程 `CT` 交错伪采样缺陷与 PWM 越界隐患（`HWFW-02`）**：
   - 废除 `samples[0]=HI; samples[1]=LO; samples[2]=HI; ...` 的荒谬交错复制写法！改为：先对高灵敏度低量程通道 `PIN_CT_LO_ADC` 连续采集一个 `20 ms`（`50 Hz` 工频周期，例如 `16` 或 `20` 个等间隔采样点）窗口；仅当窗口内出现接近轨电压削顶（`< 150 mV` 或 `> 3100 mV`）时自动切换读取高量程 `PIN_CT_HI_ADC` 窗口并按对应量程系数换算有效值功率 `watts` 与峰值因数。
   - 移除 `loop()` 顶部无条件覆写蜂鸣器占空比的测试残留语句 `hal_pwm_set_duty_permille(0U, ticks % 1000U)`，并对所有 `duty_permille` 做 `[0, 1000]` 饱和限幅。
3. **升级 `BAT_ADC` 高阻分压省电真值（保持 `65 / 29 / 44` 基线不变，`HWFW-03`）**：
   - 在不增删任何器件（严格维持 `65 / 29 / 44 = 138` 颗器件及立创基础库 `res_100k_basic` `C25803`）的前提下，将三板 `BAT_ADC` 分压电阻从 `10kΩ + 10kΩ`（常通耗电 `185 µA`）升级为 **`100kΩ + 100kΩ`**（常通静态电流降至 `18.5 µA`，功耗直降 `90%`，且无需低边 NMOS 即可避免关断态 `4.2V` 倒灌 ESP32 GPIO ESD 二极管的隐患，`VBAT=4.2V` 时分压 `2.10V <= 2.45V` 处于 ADC1 最佳线性区）。同步修正代码注释与手册，在功耗预算中诚实计入 `18.5 µA` 分压电流。
4. **打通真实 C99 三板协同状态机与真实 `ngspice 47` 波形透传（`HWFW-04`）**：
   - 重写 `wish2care/firmware_templates/sim_fleet_runner.c`：**必须真实 `#include` 并链接调用** `care_bathroom_syncope.c`、`care_ct_appliance.c`、`care_eolr_safety.c`、`care_ups_blackout.c`、`care_elder_ux.c`、`care_mesh_link.c`、`care_i2c_heal.c` 与 `hal_sim_host.c`，在五幕场景（淋浴露点消歧抑制误报、湿滑跌倒+全屋断电+床头 ACK 安抚闭环、65W 电热毯忘关长时预警、EOLR 断线/短路/拉绳四态监督、高危越权动作硬阻断）中驱动三板真实状态跃迁并输出完整帧序列与板级执行器状态（LED/蜂鸣器/震动/雷达门控/NVS 事件）。
   - 重构 `wish2care/sim/mixed_signal_theater.py`：**严禁丢弃 `spice_verifier.py` 产出的 3,400+ 个真实 `ngspice` 仿真数据点**！必须将真实的 `UPS` 断电瞬态曲线（`time_ms`, `v_vbus`, `v_vsys`, `v_3v3` 及零电源 `0.0V` 对照曲线）、`CT` 双量程 `50 Hz` 正弦响应曲线（`v_ct_hi`, `v_ct_lo`）与 `AC Bode` 幅频曲线（`1 Hz – 10 kHz`，标注 `338.6 Hz` `-3dB` 截止点）、`EOLR` 四态实测电压阶梯完整保留（可做保真降采样如 `120–250` 点/曲线供前端流畅绘制），严禁再出现 `[2200, 65, 2200, 65]` 假锯齿！
5. **修正 `pareto.py`、`smt_optimizer.py` 与 `SBH-004` 规则漏洞（`HWFW-05`）**：
   - `wish2care/pareto.py`：修正 `(2200.0 / average_ma) * 24.0 / 24.0` 把**小时当成天**的量纲错误（必须除以 `24.0` 换算为真实天数，并采用符合 `CareSentinel-Wet` 门磁唤醒 + `ESP-NOW` 脉冲上报工况的真实占空比电流模型：睡眠底电流 `I_ldo_iq + I_sensor_iq + I_bat_div(18.5µA) + I_esp32_rtc(10µA)` + 周期唤醒均值电流）；同时在 `_bom_cost()` 中同时替换候选 `ldo` 与 `sensor` 并计入嘉立创 SMT 扩展库换料开机费（`¥20 × unique_extended_count`），使不同候选方案呈现真实差异化成本。
   - `wish2care/smt_optimizer.py`：修复在 `bom_cost` 全量总价之上重复叠加候选器件价格的双重计费错误（应从基线成本中扣除被替换角色的原器件成本后再加候选器件成本与扩展库换料费）。
   - `wish2care/audit/rules_electrical.py`（`SBH-004`）：修复 `if len(addresses) > 1 and (...)` 漏洞——即使总线上只有 **1 颗** I2C 传感器（如 `0x44` `SHT30`），只要缺失 `I2C_SDA / I2C_SCL` 外部上拉电阻（`missing_pullups == True`），也**必须**触发 `SBH-004` 告警；地址冲突则独立判定 `len(addresses) != len(set(addresses))`。

---

### `R3` · 原理图（`.esch2` 九页真分图）工业工程制图与视觉美学标准

接手模型必须彻底终结“6 页空白 + P1 全员挤爆压盖标题栏 + 全图孤立短桩贴标”的低劣制图状态，按以下**资深硬件工程师出图审美规范**重构九页原理图：

1. **九页真分图负载分配（每页 0 空白、密度均衡 `10–20` 颗器件/页）**：
   - `CareCore-Hub`（65 颗，4 页）：
     - `P1_Power_ZeroReset_UPS`：`USB-C (J1)`、浪涌防护（`F1, D1`）、`TP4056 (U1)` 充电管理、`SS14 + AO3401A` `<1µs` 零复位电源路径切换、`ME6211C33 (U2)` 稳压及 `VBUS_SENSE / BAT_ADC` 分压网络；
     - `P2_ESP32_Core_Debug`：`ESP32-WROOM-32U (U3)` 主控核心、`EN` 复位 RC、本地消警键 `SW1` 去抖网络、4P `UART0` 烧录调试口与预留测试点；
     - `P3_DualRange_CT_And_EOLR_AFE`：`SCT-013 (J5)` 3.5mm 接口、`1.320V` 有源虚地偏置、`MCP6002 (U5)` `1× / 7.67×` 双量程放大与 RC 抗混叠滤波、双路四态 `EOLR (J6, R21..R24)` 监督前端；
     - `P4_RS485_I2C_Actuators`：`SP3485 (U4)` + `120Ω` 终端匹配 + `J4`、4P `I2C` 扩展口 + `4.7kΩ` 上拉、蜂鸣器/柔光夜灯低边 MOSFET + 续流二极管驱动、双色状态指示灯。
   - `CareSentinel-Wet`（29 颗，2 页）：
     - `P1_Battery_LDO_ESP32`：锂电输入 `J1`、`ME6211C33 (U1)` 微安电源树、`BAT_ADC` 高阻分压、`ESP32-WROOM-32U (U2)`、`EN` 复位、测试按键 `SW1`、`UART0 (J2)` 与状态绿灯；
     - `P2_SHT30_Water_Door_Radar`：`SHT30 (U3)` 温湿度露点传感 + `I2C` 上拉、门磁唤醒接口 `J3`、水膜电导模拟前端 `J4`、毫米波雷达高边/低边 MOSFET 断电门控电路 `J5 + Q1`。
   - `CarePager-Mate`（44 颗，3 页）：
     - `P1_USB_UPS_LDO`：`USB-C (J1)`、`CC1/CC2` 下拉、锂电 `OR-ing` 零复位切换、`ME6211C33 (U1)`、`VBUS_SENSE / BAT_ADC` 分压；
     - `P2_ESP32_RS485`：`ESP32-WROOM-32U (U2)`、`EN` 复位、`UART0 (J3)`、`SP3485 (U3)` + `120Ω` 终端 + `RS-485 (J4)`；
     - `P3_Warble_Vib_QuadLED_ACK`：实体大按键 `ACK (SW1)` 硬件消抖、双音扫频蜂鸣器驱动 `BZ1 + Q2 + D2`、震动马达驱动 `J5 + Q3 + D3`、红/绿/琥珀/白四态语义指示灯阵列。
2. **A4 安全画布禁区与标题栏洁净度（硬几何约束）**：
   - 所有器件包络、引脚短桩、导线、网络标签与分区框必须严格落在 A4 内框安全区 `x ∈ [65, 1110]`、`y ∈ [65, 775]` 内，**且严禁侵入右下角标题栏禁区（`x >= 440` 且 `y <= 210`）**！
   - 修正标题栏元数据错位（严禁 `CareCore-Hub` 显示 `Schematic2` 或工程名出现 `"Wish2Care Goal 032 Label Repair 4"` 等调试垃圾文案）；工程名统一规范为 `Wish2Care · CareMesh Pro v2.0`，版本号 `V2.0`，页名与各分图职责严格一致。
3. **局部真连线拓扑、标准电源符号朝向与分区框视觉层次**：
   - **拒绝“全图孤立单脚贴标汤”**：同一功能子块内部相邻直连器件（如 `LED + 限流电阻`、`去耦电容并联组`、`分压上/下臂电阻串联节点`、`USB-C -> PPTC -> TVS`、`按键 + RC 消抖`、`MOSFET + 栅极下拉`）优先使用正交导线（`sch_PrimitiveWire`）直接连通，跨子块/跨页信号使用对齐整齐的 `NetPort` 引出；
   - **电源/地符号朝向铁律**：所有电源符号（`3V3 / VBUS / VBUS_PROT / VSYS / VBAT` `Power` `NetFlag`）一律**朝上**（位于引脚上方），所有地符号（`GND` `Ground` `NetFlag`）一律**朝下**（位于引脚下方），严禁倒置地符号或斜交线段；
   - **视觉分区与零文字碰撞**：每页按 2–4 个功能模块绘制带圆角的分区虚线/细实线框（`#2B5B84`）及左上角模块标题与核心电气参数批注（如 `"Zero-Reset OR-ing UPS · Switchover < 1 us"`、`"4-State EOLR Loop · 0V / 0.60V / 1.44V / 2.27V"`）；MCU 双侧引脚标签保证充足垂直间距，**零位号/阻值/网络名重叠**；
   - **全页独立导出与自检**：逐一导出**全部 9 页**高清原理图 PNG（`P1_*.png` .. `P4_*.png`）及各板主预览图 `schematic.png`，构建脚本后必须对导出的 PNG 做视觉与几何碰撞自检。

---

### `R4` · PCB（`.epcb2` 三板）功能岛布局、真 `6 mil` 制造规则、双面覆铜与丝印美学

1. **严禁篡改 DRC 规则作弊——强制对齐嘉立创双面板量产工艺（`>= 6 mil / 0.1524 mm`）**：
   - **硬性禁令**：严禁将 `.epcb2` 中的 `safeSpacing` 或 `copperThickness1oz` 下调至 `0.09 mm`（`3.54 mil`）或 `0.1016 mm`（`4.0 mil`）！三块 PCB 的全局铜皮安全间距规则必须保持 **`>= 6.0 mil`（`0.1524 mm`）**，信号线宽 `>= 8–10 mil`，电源主干线宽（`VBUS / VBUS_PROT / VSYS / VBAT / 3V3`）`>= 16–24 mil`，过孔 `12 mil / 24 mil`（内径/外径）。
   - 导出给 `FreeRouting 2.6.0` 的 `.dsn` 规则必须同步声明 `>= 6.5 mil`（约 `0.165 mm`）间距余量，确保 `.ses` 回导后在**未缩水的 `6.0 mil` 原生 DRC 规则**下达成 `drcTotalCount == 0`、`ratlines == 0`、`unrouted == 0`！
2. **工业级功能岛布局与人机工程学边缘对齐（消灭“5 列机械排排坐”与“器件叠进 ESP32”）**：
   - **接插件沿边朝外对齐**：`USB-C (J1)` 必须紧贴板边且插口朝向板外；所有 `XH-2P/3P/4P` 线束座与 `3.5mm CT 音频座 (J5)` 必须按功能分组沿板框四周边缘整齐排列、插拔方向朝外，留足公头卡扣空间；按键 `SW1` 置于便于手指按压的醒目位置（`CareCore-Hub` 的 `SW1 / LED1 / LED2 / BZ1` 坐标必须与 `CareCore-Overlay` 前面板开窗毫米级一一对应！）。
   - **射频净空与模模拟/数字分区**：`ESP32-WROOM-32U` 紧靠板边放置，天线端完全落入 `RF_ANTENNA_KEEP_OUT` 净空区内，**严禁任何器件焊盘、走线或覆铜侵入天线区，更严禁任何 IC/接插件与 ESP32 本体发生物理重叠**！`CareCore-Hub` 的 `MCP6002 + CT/EOLR` 模拟岛与 `ESP32` 射频区、`BZ1/Q2/Q3` 开关噪声区保持清晰物理隔离。
   - **就近去耦与四角安装孔**：每颗 IC（`ESP32, MCP6002, SP3485, TP4056, ME6211, SHT30`）的 `100nF / 22µF` 去耦电容必须紧贴其电源引脚放置（中心距 `<= 4.0 mm`）；四角保留 `4 × Ø3.2 mm` M3 非金属化安装孔（距边 `3.0 mm`）及 `Ø6.4 mm` 螺帽禁布圆。
3. **顶底双面 `GND` 覆铜（`PCB_PrimitivePour`）**：
   - 在 `.ses` 回导完成后，于 Top Layer 与 Bottom Layer 创建归属 `GND` 网络的覆铜框（距板框内缩 `20 mil / 0.5 mm`，并挖除/避开 `RF_ANTENNA_KEEP_OUT` 天线禁布多边形），调用 `rebuildAllCopperRegions()` 重建覆铜后再执行最终原生 `pcb_Drc.check(true,false,true)`。
4. **工业级丝印美学（`Top Silkscreen Layer`）与真机重导出**：
   - **位号规整与零压盘**：统一位号字高与线宽，自动校正/偏移位号文本位置，确保丝印位号不压焊盘、不盖过孔、不互相重叠；
   - **端子极性与功能区丝印铭牌**：在每颗外部端子旁印制清晰针脚定义（如 `RS485: A B GND`、`BAT: + -`、`EOLR: L1 L2 GND`、`UART: 3V3 GND TX RX`、`CT: REF SIG`）、测试点靶标名称（`TP_3V3`、`TP_VREF`）以及板卡工业铭牌（`CareMesh Pro · CareCore-Hub V2.0 · SELV <=5V`）；
   - **必须最后导出视觉与制造资产**：只有在完成布局、布线回导、双面覆铜、丝印美化与 `6 mil` 原生零 DRC 之后，才允许导出最终的 `pcb.png`、`gerber.zip`、`bom.csv` 与 `pick-and-place.csv`，杜绝“JSON 写通过、图片仍是旧报错现场”！

---

### `R5` · 适老关怀工业前面板（`CareCore-Overlay.epan2`）设计语言升级

1. **采用 4.1.126 官方内置格式文档构建真实 `85.0 × 60.0 mm` 面板**：
   - 嘉立创EDA `4.1.126` 命令行原生内置了完整的面板格式手册：直接调用 `E:\lceda-pro\lceda-pro.exe doc format --search Panel` 及 `--class-name <TypeName>` 查询 `PANEL` 文档的 `CANVAS`、`LAYER`、`RECT`、`ELLIPSE`、`POLY`、`STRING` 等完整原子规范（注意单位为 `0.01 inch = 0.254 mm`，图元 ID 必须以 `'e'` 开头！）。
   - 将画布尺寸从荒谬的默认 `393 × 579 mm` 精确设为与 `CareCore-Hub` 完全一致的 **`85.0 × 60.0 mm`**（`0.8 mm` 亚克力底面丝印工艺）。生成后必须通过 `E:\lceda-pro\lceda-pro.exe format validate --file designs/staging/care_mesh_pro_v2/panel/CareCore-Overlay.epan2 --lenient false`（`error=0, warning=0`），并在隔离 CLI 会话中打开同步、导出非空白的高清 `panel.png`！
2. **医疗/适老家居级工业视觉语言（拒绝简笔画线框）**：
   - **色彩与材质语义**：采用沉稳温润、高对比度且无眩光的适老深岩蓝/暖瓷白配色体系（例如深海岩板底 `#162436` 搭配暖米白 `#F8FAFC` 高对比大字印刷、翡翠绿 `#10B981` 平安呼吸灯视窗环、琥珀黄 `#F59E0B` 电器提醒徽标、珊瑚红 `#EF4444` 紧急呼救标识）；
   - **毫米级结构对齐与视觉层次**：
     - 四角 `4 × Ø3.2 mm` M3 安装孔位（`(3,3), (82,3), (82,57), (3,57) mm`）及安装定位环；
     - 与 `CareCore-Hub` PCB 上 `SW1` 实际物理坐标精确同心的**超大触觉主交互区**（直径 `>= 16 mm` 双层同心导引环 + 醒目中文主标 `一键消警 / 报平安 ACK`）；
     - 与 `LED1`、`LED2` 实际坐标同心的导光透明视窗与中文状态图例（`● 守护正常 SAFE`、`● 紧急告警 ALERT`），以及对准 `BZ1` 蜂鸣器的阵列式发声导音孔；
     - 板边四周对应连接器位置的清晰侧边端口导引丝印（`◀ USB-C 5V UPS`、`◀ RS-485 床头伴侣`、`◀ EOLR 急停环路`、`SCT-013 电流夹 ▶`）与品牌铭牌 `守望灯塔 · CareMesh Pro | 独居老人无感安全中枢`。

---

### `R6` · 旗舰级单文件离线工作台（`workbench.html` v4）与仓库门面（`README.md`）重构

1. **`workbench.html` v4 —— 精密电子仪器级交互驾驶舱（拒绝 AI 廉价紫粉渐变、拒绝圆点矩阵与 `<pre>` 原始 JSON 倾倒）**：
   - **整体审美定位**：对标 Keysight / Saleae Logic / Teenage Engineering 的**现代硬件实验室精密仪器美学（Precision Hardware Instrumentation UI）**。采用克制、高对比度的深色石墨岩板层级（背景 `#0B0F17`、面板 `#111826`、次级卡片 `#172133`、1px 精细分割线 `#25344D`），搭配等宽工程字体读数（`JetBrains Mono, Cascadia Mono, Consolas, monospace`）与清晰的无衬线中文排版，零外部 CDN、零 `fetch(`、`file://` 双击即开。
   - **五大核心交互视图**：
     1. **顶部全局工程健康状态栏与 14 项门禁徽章矩阵**：展示三板总器件数（`138` 颗）、立创基础库占比（`89.9%`）、`ngspice 47` 零电源反证（`0.00 V`）、`6.0 mil` 原生 DRC 状态（`0 Violations`）、`SBH-001..010` 猎手证书，所有数值严格格式化（如 `¥141.80`、`99.6 °C`、`3.30 V ±5%`，彻底消灭 `± ±5%` 与 15 位裸浮点数）。
     2. **真实几何多图层交互式 PCB + 适老前面板矢量检视器（取代 `r=2.4` 小黄点矩阵！）**：直接解析三块真实 `.epcb2` 的器件封装 Courtyard 矩形/多边形、位号、1 脚极性点、Top/Bottom 真实铜皮走线（`LINE`）、过孔（`VIA`）、功能分区框、天线禁布区、M3 安装孔与首调测试点，支持**三板 + 前面板 Tab 切换**、**图层显隐开关（顶层铜皮 / 底层铜皮 / 器件封装丝印 / 功能岛与射频禁布区 / 测试点）**、鼠标悬停器件高亮显示完整参数（`Ref / LCSC 料号 / 封装 / 坐标 (x_mm, y_mm) / 所属网络`），以及与下方“五点万用表上电首调 SOP 表”的**双向联动高亮（点击测试点行即在 PCB 图上脉冲定位该测试点与关联网络走线！）**。前面板 Tab 则 1:1 矢量渲染重构后的 `CareCore-Overlay` 工业面板视觉稿。
     3. **示波器级 `ngspice 47` 物理波形与 Bode 频响仪**：绘制带完整坐标轴刻度、网格线、单位标签、安全阈值带（`3.15V` 掉电红线、`1.320V` CT 虚地基准、`2.45V` ESP32 ADC1 线性上限、`EOLR` 四态判决电压带）及**鼠标悬停十字游标实时读数（`(t, V)` / `(f, dB)`）**的三大多通道 SVG 示波器视图：`UPS 毫秒断电与零电源反证双曲线`、`CT 50Hz 双量程正弦波形 + 1Hz..10kHz AC Bode 曲线`、`EOLR 四态电压阶梯与容差裕度图`。
     4. **三板拓扑动画与五幕灾难协同回放剧场（取代 `<pre>` JSON 倾倒！）**：顶部绘制 `CareSentinel-Wet (卫浴)` ──`ESP-NOW 无线隔离`──▶ `CareCore-Hub (客厅中枢)` ◀──`RS-485 双绞线容灾`──▶ `CarePager-Mate (家属床头)` 三节点动态拓扑状态图（实时反映各幕中三板的供电模式、雷达门控开关、蜂鸣器频率、四色指示灯与链路报文流向），中部提供五幕场景切换器与结构化事件时间轴卡片 + `CRC-8` 报文帧字段解码表，底部保留可折叠的“查看原始审计 JSON”抽屉。
     5. **立创 SMT 换料经济学与 `Z3` 引脚/猎手审计矩阵**：可视化对比多候选方案的 `BOM + SMT 扩展库换料开机费（¥）`、`单节锂电折算续航（天）`、`LDO 热余量（°C）` Pareto 前沿，并结构化展示三板 `Z3` GPIO 分配表与 `SBH-001 ~ SBH-010` 逐条审计通过明细。
2. **全面升级根 [`README.md`](../../README.md) 与修订 [`docs/care-mesh-pro-hardware-manual.md`](../../docs/care-mesh-pro-hardware-manual.md)**：
   - 重写根目录 `README.md`，将其从停滞的 v0.3 单板文档全面升级为 **Wish2Care 2.0（守望灯塔 · CareMesh Pro）旗舰项目首页**：包含项目定位、六大 `1+1>2` 跨模态物理安全闭环、全栈电子设计编译器架构图、三板一面板硬件规格与真实导出渲染图预览、非 C 盘工业工具链与一键复现指南、14 项硬门禁验收矩阵，并保留一节说明历史 v0.3 `CareNode-Mini` 正式工程归档兼容性。
   - 修正 `docs/care-mesh-pro-hardware-manual.md` 末尾残留的“仍保留 030 损坏网络”矛盾旧文案，并同步更新 `BAT_ADC` `100kΩ/100kΩ` 参数与五点首调表格。

---

## 4. 14 项反作弊终验硬门禁（`RG-01` – `RG-14`）

`tools/verify_release_closure.py` 必须**直接解析磁盘上的真实 `.esch2 / .epcb2 / .epan2 / .png / .zip / .html / .elf / .bin` 源文件与实时工具输出**，严禁仅读取静态手写 `summary.json`！全部 14 项门禁必须为 `PASS`（退出码 `0`）：

| 门禁编号 | 门禁名称 | 穿透式硬核判定标准（严禁静态 JSON 自证） |
|---|---|---|
| `RG-01` | 非 C 盘与工作区洁净 | `doctor-toolchain --strict` `ok=true`；`$HOME/.platformio` 不存在；仓内无 `.pio/` |
| `RG-02` | 历史工程与正式目录边界 | `git diff designs/care_node_mini/` 为空；`designs/care_mesh_pro/` 不存在；未触碰任何 `origin=="user"` 的嘉立创EDA 会话 |
| `RG-03` | 三板 IR 与基础库契约 | `65 / 29 / 44`（共 `138` 颗），`validate_ir == []`，基础库比例 `>= 89.8%`，`subcircuits/*` 与 `care_mesh_pro.py` 同源无脑裂 |
| `RG-04` | 九页真分图与零压盖标题栏 | 直接解析 9 个 `.esch2`：**每一页**均包含真实业务元器件（每页 `>= 8` 颗器件，0 空白页）；所有器件与图元坐标均不侵入右下角标题栏禁区或越出 A4 边界；逐页实机 `sch_Drc.check(true,false,true)` 全 0 且网表与 PCB 100% parity；9 张分图 PNG 全部独立导出 |
| `RG-05` | 真 `>= 6.0 mil` 规则、双面覆铜与零 DRC | 直接解析 `PCB1..3.epcb2`：所有 `RULE` 的铜皮安全间距换算后均 **`>= 5.9 mil`（`>= 0.15 mm`）**（若出现 `0.09 mm / 3.54 mil` 直接判 `FAIL`！）；每板均含 Top/Bottom `GND` 覆铜记录；FreeRouting `0 unrouted / 0 violations`；SES 回导与覆铜重建后原生 `pcb_Drc` 八大类全 `0`、`ratlines == 0`；且任意两器件封装 Courtyard 在 `.epcb2` 实际坐标下零非法叠压 |
| `RG-06` | 适老前面板真图元与 `85×60mm` 对齐 | 直接解析 `CareCore-Overlay.epan2`：画布尺寸为 `85mm × 60mm`，包含真实矩形/圆孔/文本/路径等多类面板设计图元（记录数 `>= 25` 行，绝非 3 行空画布）；`format validate --lenient false` 零错误；导出的 `panel.png` 视觉非空白且尺寸比例正确 |
| `RG-07` | 制造与视觉资产时间戳及真实性一致性 | 三板 `pcb.png`、9 页原理图 PNG、`panel.png`、`gerber.zip`、`bom.csv`、`pick-and-place.csv` 的导出时间必须**晚于或等于**对应 `.esch2/.epcb2/.epan2` 最后保存时间；`gerber.zip` 内 `GTL/GBL/GTO/GKO/DRL` 完整非空；视觉检查 `pcb.png` 零黄色 DRC 叉号、零蓝色飞线 |
| `RG-08` | `.eprj3` 闭合与 13 文件严格格式校验 | `validate_eprj3_bundle.py` `missing_uuids == []`；`lceda-pro.exe format validate --lenient false` 对全部 `.esch2 / .epcb2 / .epan2` 返回 `outer_ok=true && value_ok=true` 且 `error == 0` |
| `RG-09` | 实板 `SBH-001..010` 猎手审计全绿 | 修复单从机 `SBH-004` 漏检后，10/10 正例与 10/10 负例夹具全过，且三块真实 `.epcb2` × 去重后真实固件源码审计 `violations == []` |
| `RG-10` | 因果 `ngspice 47` 与真实量纲 Pareto | `UPS`（含零电源 `0.0V` 反证）、`CT`、`EOLR` 实跑全过；`pareto.py` 续航单位修复为真实“天”且三套候选方案成本含传感器差异与扩展库换料费 |
| `RG-11` | 真固件头文件驱动的五幕剧场与三板二进制 | `sim_fleet_runner.c` 真实 `#include` 并调用 `care_*.h` 业务模块通过五幕断言；`CareCore-Hub` 具备独立 `g_eolr1/g_eolr2` 与单通道 AC 窗口自动量程 `CT` 采样；固件目录零四重冗余拷贝；最新源码经 `PlatformIO` 重新编译出三板 `.elf / .bin` 并记录最新 SHA-256 |
| `RG-12` | 旗舰工作台 `workbench.html` v4 质量门禁 | 离线零 `fetch(` / 零外部 CDN；内联真实 `ngspice` 多点波形（每条瞬态/频响曲线 `>= 60` 个真实仿真采样点）、真实 `.epcb2` 器件封装矩形与铜皮走线矢量图层、五幕拓扑可视化组件；全文零 `± ±` 拼写错误 |
| `RG-13` | 仓库文档升级与证据体积洁净度 | 根 `README.md` 完整升级至 v2 `CareMesh Pro`；硬件手册无 `030` 矛盾残留；`034` 证据目录内无 `> 1 MB` 的巨型原始 JSON 倾倒且无无扩展名重复文件 |
| `RG-14` | 全量测试套件（`>= 180 passed`）、零密钥泄露与 Git Clean | `D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q` 全绿且通过数 `>= 180`；全仓 `sk-[A-Za-z0-9]{16,}` 扫描为 0；最终提交后 `git status --porcelain` 完全干净且远端 GitHub Actions CI 全绿 |

---

## 5. 提交与提审交付要求

1. 请新建独立证据目录：`artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`，存放结构化终验报告 `release-closure-14-gates.json`、`sha256-manifest.json`、三板制造包与最新高清渲染图（含全部 9 页原理图 PNG、三板零 DRC 覆铜丝印 `pcb.png`、`CareCore-Overlay/panel.png`）以及旗舰级 `workbench.html`。
2. 完成后编写提审交接单 `docs/handoffs/034-cleanroom-architecture-and-industrial-aesthetics-review.md`（状态设为 `review`，下一阶段接手者 `Gemini 4`），按逻辑分步清晰提交 Git 并推送 `origin/main`，确认远端 GitHub Actions CI 绿灯后交回 Gemini 4 进行终局视觉与实机复验。
