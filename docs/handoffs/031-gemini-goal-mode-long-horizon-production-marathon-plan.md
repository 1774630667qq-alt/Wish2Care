# 031 Wish2Care 2.0 目标模式无人值守长程终局攻坚规划单（Gemini 4 -> GPT）

- 阶段名称：Autonomous Goal-Mode Marathon（实机三板多图页零 DRC 原理图、FreeRouting 闭环双面铺铜 PCB、全套制造/视觉导出、实板 `.epcb2` 零违规审计、三板 C99 波形联合仿真与内联交互工作台收官）
- 交接类型：`long_horizon_goal_plan (Gemini -> GPT)`
- 状态：`planned`
- 前序提审：`docs/handoffs/030-m6-m7-live-easyeda-multiboard-review.md`（S1 骨架通过；S2-S4 三大阻塞根因已由 Gemini 4 100% 查明并给出确定性解法）
- 独立诊断证据：`artifacts/eda_boundary_probe/031-gemini-audit-of-030/audit-evidence.json`
- 运行模式：**GPT 无人值守目标模式（Goal Mode）—— 用户长时间不在电脑旁，严禁遇到首个 DRC/布线报错即停机交出 `blocked` 半成品；必须按本单自愈循环持续迭代直至 12 项机器终验门禁（`GATE_01 ~ GATE_12`）全部 `PASS`！**
- 接手者：GPT（连续自主推进 `GM-1 ~ GM-7` 共 28 项子任务，最终提交并推送 `docs/handoffs/032-goal-mode-full-production-closure-review.md`，状态设为 `review`）

---

## 1. 目标模式（Goal Mode）无人值守执行铁律与安全护栏

1. **禁止中途畏难停机（Anti-Early-Stop Protocol）**：
   - 在 `030` 中，你遇到原理图连线短接与 `importChanges` 报错即停在了 `blocked`。本轮用户开启了**长时间无人值守目标模式**，你拥有充足时间在独立 CLI 会话中执行 **`微探针实验 -> 读取报错图元精确坐标 -> 修正布局/连线/规则算法 -> 清空重绘重验`** 的闭环自愈迭代，直到三块板全部跑通原生 `SCH_Drc`、`checkNetlistParity`、`FreeRouting DSN->SES`、双面铺铜、`PCB_Drc === true` 与全套 PNG/Gerber/BOM 导出！
2. **四大绝对不可逾越的安全边界（全程自动自检）**：
   - **会话隔离红线**：严禁触碰或关闭用户的两个自有会话（`c6f248d2-c2ff-43b6-a3e3-f4525e18f7c4`、`09c9c224-4efe-4084-b746-bd682196b0ac`）！全程仅使用独立 CLI 会话（如 `17329c9e-6293-444a-bf03-93bda8e998da` 或新建专用 CLI session，实验完及时清理临时废板，保持 Staging 工程干爽整洁）。
   - **目录门禁红线（`AGENTS.md` §3.1）**：严禁修改历史归档工程 `designs/care_node_mini/`（`git diff designs/care_node_mini/` 必须为空）；严禁越权创建正式发布目录 `designs/care_mesh_pro/`（所有实机 `.eprj3` 与 `.esch2/.epcb2/.epan2` 统一同步到 **`designs/staging/care_mesh_pro_v2/`**，留待用户归来后由 Gemini 4 开图执行终局视觉签收再晋升）。
   - **非 C 盘红线**：所有构建输出（`PlatformIO` `pio-build-032`）、C99 编译产物、`.dsn/.ses` 交换文件、微探针脚本一律放在 **`D:\Wish2Care_Toolchains\`** 下；`Test-Path "$env:USERPROFILE\.platformio"` 必须始终为 `False`。
   - **严禁假跑红线（`AGENTS.md` §5）**：每一张 PNG、每一份 Gerber/BOM/DSN/SES、每一次 `SCH_Drc / PCB_Drc` 必须由 `E:\lceda-pro\lceda-pro.exe`（`4.1.126`）与 `FreeRouting 2.6.0` / `ngspice 47` / `GCC 15.2` 真实产出。

---

## 2. Gemini 4 已为你查明的 `030` 阻塞根因与确定性破局方案

在动手写代码前，请先吃透 Gemini 4 对 `030` 失败现场的精确解剖，避免走任何弯路：

1. **破局 1 —— 为何 `030` 中 `CareCore-Hub` 报 `NUMBERTOPIN` 致命错误且 `Board2/3` 90% 焊盘全被短接成了 `"3V3"`？**
   - **根因**：`eda_adapter/builder.py:568-573` 写了 `const line = [pin.x, pin.y, stub[0], stub[1], busX, stub[1], busX, busY]` —— 其中水平线段 `[stub[0], stub[1], busX, stub[1]]` 在 `y = pin.y` 高度横穿整张图纸直奔 `x = 1120+`，**直接从同一行右侧其余 7 列元件的引脚热点上碾了过去**，把整张图几乎所有引脚短接成了同一个超级网络 `3V3`！同时 `stub = 18` 与 `busX` 步进 `1` 脱离了原理图 `5` 单位网格（报 `NETOBJECTONGRID`），且 `550` 行写死 `if (false && ...)` 禁用了空脚 `NoConnect` 标记（报 `CHECKFLOATPIN`）。
   - **确定性解法（多图页分区 + 5 单位网格对齐 + 每脚独立向外短桩配对旋转精确的 `NetFlag / NetPort`）**：
     - 在嘉立创EDA 中，当年 `v0.3` 之所以没连上网，是因为旧代码写了 `if (!netAnchors.has(group.net))` **只给每个网络的第 1 个引脚放了 `NetPort`，其余引脚只画了悬空短线没放 `NetPort`**！
     - 只要对网络中的**每一个引脚（`pinIndex = 0 .. pins.length - 1`，一个都不能漏！）**：
       1) 先用 `5` 单位对齐坐标（`x % 5 === 0, y % 5 === 0`）摆放器件，且采用**多图页功能分区（`eda.dmt_Schematic.createSchematicPage(schematicUuid)`）**将每页器件控制在 `10 ~ 18` 颗以内，留出宽裕的 `>= 260 × 220` 间距；
       2) 从每个引脚 `(pin.x, pin.y)` 沿远离器件中心的正交方向画一段 **`20` 或 `25` 单位（严格 `5` 的整数倍）** 的不碰撞短导线至 `(stubX, stubY)`；
       3) 在**每一个** `(stubX, stubY)` 端点上放置具有相同网络名 `group.net` 的 `createNetFlag('Ground' | 'Power', group.net, stubX, stubY, flagRot, false)`（电源/地网络）或 `createNetPort('BI', group.net, stubX, stubY, portRot, false)`（信号网络）！注意先在 `GM-1.1` 用 2 颗电阻做一次 10 秒微探针：实测上/下/左/右四个出线方向下 `createNetFlag` 与 `createNetPort` 的引脚热点落在 `(stubX, stubY)` 所需的精确 `rotation` 角度（例如 `Ground` 默认朝下热点在上方，`Power` 默认朝上热点在下方；`NetPort` 验证 `0/90/180/270` 哪个角度其连接点恰好重合在 `(stubX, stubY)` 且不延伸回撞器件引脚！或者直接读取创建的 NetPort 图元的 `getAllPinsByPrimitiveId` 坐标并把短导线精确连到该 NetPort 的真实 pin 坐标上——**直接连到 NetPort 的真实运行时 pin 坐标是 100% 零猜想、绝对必通的终极杀招！**）；
       4) 重新启用空脚 `setState_NoConnected(true)`（所有未在 `spec.connections` 中出现的器件引脚一律标 `NoConnect=true`，已连引脚标 `NoConnect=false`）。

2. **破局 2 —— 为何真实 `.epcb2` 上 `SBH-004` 误报？**
   - **根因**：`wish2care/audit/firmware_ast.py:33` 用 `re.findall(r"0x[0-9A-Fa-f]{2}", text)` 把 C 代码里的 SHT30 命令字节 `0x2C, 0x06`、CRC 种子 `0xFF`、帧魔数 `0xC7` 全算成了“多个 I2C 地址”；且 `rules_electrical.py:39` 仅匹配字面量 `"4.7k"`，不认识真实 `.epcb2` 器件的 `"4.7kΩ"` / `"C25900"` 与真实 `I2C_SDA/SCL -> 焊盘 -> 3V3` 上拉拓扑。

---

## 3. 七大长程里程碑与 28 项子任务（`GM-1` ~ `GM-7`）

请按以下顺序稳步推进，每完成一个里程碑在本地落盘阶段验证 JSON，全部打通后再统一打包提审：

### GM-1：原理图微探针标定、多图页功能分区建图、原生 `SCH_Drc` 归零与 100% 网表同步
- **`GM-1.1`（10 秒连接微探针）**：在独立 CLI session 的临时测试页放 2 颗 `0603` 电阻，通过 `getAllPinsByPrimitiveId` 读取器件与 `NetFlag/NetPort` 的精确引脚热点坐标并连线，调用 `sch_Drc.check(true,false,true)` + `pcb_Document.importChanges` 验证 **`0` 警告且焊盘网络 100% 同步**，固化成通用连接原语后删除临时测试页。
- **`GM-1.2`（多图页高可读工程原理图编排）**：升级 `eda_adapter/sch_layout.py` 与 `eda_adapter/family_builder.py`，利用 `eda.dmt_Schematic.createSchematicPage(schematicUuid)` 为三块板建立清晰的多图页工程图纸（每页用 `sch_PrimitiveRectangle` + `sch_PrimitiveText` 绘制功能分区边框与中英文标题，符号间距 $\ge 260 \times 220$ 且严格对齐 `5` 单位网格）：
  - `CareCore-Hub`（4 页）：`P1_Power_ZeroReset_UPS`、`P2_ESP32_Core_Debug`、`P3_DualRange_CT_And_EOLR_AFE`、`P4_RS485_I2C_Actuators`；
  - `CareSentinel-Wet`（2 页）：`P1_Battery_LDO_ESP32`、`P2_SHT30_Water_Door_Radar`；
  - `CarePager-Mate`（3 页）：`P1_USB_UPS_LDO`、`P2_ESP32_RS485`、`P3_Warble_Vib_QuadLED_ACK`。
- **`GM-1.3`（全引脚连线、空脚 `NoConnect` 与 `UniqueId` 同步）**：恢复并加固未使用引脚 `setState_NoConnected(true)` 逻辑，确保三板原理图 `eda.sch_Drc.check(true, false, true)` 达成 **`0` `fatalError`、`0` `NUMBERTOPIN`、`0` `ONENETNAME`、`0` `SHOWDANDLING`、`0` `CHECKFLOATPIN`、`0` `NETOBJECTONGRID`**。
- **`GM-1.4`（三板 PCB 导入 100% 网表对齐门禁）**：在三块板 PCB 上执行 `eda.pcb_Document.importChanges(board.schematic.uuid, true)` 与 `checkNetlistParity()`，断言三板 `65 / 29 / 44` 颗器件、全部焊盘网络与 `FamilyDesignIR` **100% 精确一致（0 错网、0 漏件）**！

### GM-2：三板真实封装防碰撞布局、`FreeRouting 2.6.0` `DSN->SES` 闭环布线、双面铺铜与 `PCB_Drc` 零错误
- **`GM-2.1`（实测焊盘包络反馈布局）**：导入 PCB 后读取嘉立创EDA 内每颗器件的真实焊盘包络范围（`mil`），驱动 `eda_adapter/pcb_placer.py` 在第一象限 `[0, widthMil] × [0, heightMil]` 完成精确摆件与旋转（边缘接口贴边朝外、`ESP32-WROOM` 天线贴边对齐净空区、去耦电容 $<4.0\text{ mm}$、主控射频与模拟 CT 分区隔离 $\ge 30\text{ mm}$、真实封装/焊盘零重叠）。
- **`GM-2.2`（板框、M3 机械孔、射频禁布区与首调丝印）**：为三板创建闭合 `BOARD_OUTLINE`（`85×60`、`55×42`、`60×55 mm`）、四角 `4 × M3` 非金属化安装孔（`3.2 mm`）、`ESP32` 天线顶底双层禁布禁铺铜净空区（`RF_ANTENNA_KEEP_OUT`），以及顶层丝印层板名、接口线序（`A/B/GND`、`+BAT/-`、`EOLR1/2`）与万用表测试点标称电压丝印。
- **`GM-2.3`（实板 `DSN -> FreeRouting 2.6.0 -> SES` 自动布线闭环）**：在每块激活 PCB 上调用 `eda.pcb_ManufactureData.getDsnFile(boardName)` 取回真实板级 `.dsn`，落盘并用 `D:\Wish2Care_Toolchains\freerouting\freerouting-cli.exe -de <board>.dsn -do <board>.ses` 完成无头全局自动布线，再通过 `new File([sesText], ...)` + `eda.pcb_Document.importAutoRouteSesFile(...)` 免弹窗回导！
- **`GM-2.4`（残余飞线清零、电源加粗与双面 `GND` 铺铜）**：检查回导后 `getRatlines()`，若有极个别残余飞线则用 `startAutoRouting({layers:[1,2], existingPrimitiveMode:'keep', ...})` 或局部修正补齐至 **`unroutedRatlines === 0`**；对主电源干线执行合理线宽加固，并在顶层与底层创建避开天线净空区的 `GND` 铺铜（`pcb_PrimitivePour`），触发重算并保存。
- **`GM-2.5`（原生 `PCB_Drc` 硬门禁自愈闭环）**：对三块板逐一运行 `eda.pcb_Drc.check(true, false, true)`（及明细查询）；若存在任何间距/丝印/铜皮冲突，自动微调违规图元并重跑 DRC，直至**三块板全部达成 `pcbDrc === true`（0 错误、0 飞线）**！

### GM-3：老人友好前面板精修、全套高清渲染图与制造文件包导出及 `.eprj3` 容器校验器
- **`GM-3.1`（`CareCore-Overlay` 前面板工程化设计）**：升级 `CareCore-Overlay.epan2`（`85.0 × 60.0 mm`），绘制外框倒角/边框、对齐主控板的 `4 × M3` 孔位、大尺寸 `ACK 一键消警 / 自检` 按键开窗、四区状态导光窗及老人高对比度功能文字标识，导出高清 `panel.png`。
- **`GM-3.2`（全量视觉与制造资产导出）**：为三块板导出**每一张原理图分图页高清 PNG**（`P1.png..Pn.png` 及首页 `schematic.png`，宽 $\ge 1600\text{ px}$）、缩放适中的 **`pcb.png`**、**`gerber.zip`**（用 Python `zipfile` 自动核验压缩包非空且含顶底铜层/阻焊/丝印/边框/钻孔文件）、**`bom.csv`**、**`pick-and-place.csv`**、真实板级 **`<board>.dsn`** 与 **`<board>.ses`**。
- **`GM-3.3`（Staging 工程同步与双层格式校验）**：同步全套工程文件至 `designs/staging/care_mesh_pro_v2/`；对全部 `.esch2 / .epcb2 / .epan2` 运行 `lceda-pro.exe format validate`（断言 `ok === true` 且 `value.ok === true`）；新增 `tools/eda_boundary/validate_eprj3_bundle.py` 校验 `.eprj3` JSON 容器内所有板/原理图/分图页/PCB/面板 UUID 与磁盘文件 100% 闭合对应。

### GM-4：`Silent-Bug Hunter` 真实 `.epcb2` 图拓扑升级、实板零违规审计与跨板线束防呆核验
- **`GM-4.1`（`SBH-004` 精准 AST 与真实 `.epcb2` 上拉电阻图搜索修复）**：修正 `wish2care/audit/firmware_ast.py` 仅从实际 I2C 传输调用（`hal_i2c_xfer` / `Wire.beginTransmission` / `I2C_ADDR_*`）提取 7-bit 从机地址（彻底排除 `0x2C, 0x06, 0xFF, 0xC7` 等数据字节）；升级 `epcb_parser.py` 与 `rules_electrical.py` 支持解析真实 `.epcb2` 阻值字符串（如 `"4.7kΩ"` / 立创料号 `C25900`）并通过 `PAD -> NET` 连通图验证 `I2C_SDA` 与 `I2C_SCL` 网络各自经上拉电阻连接至 `3V3`。
- **`GM-4.2`（三份实板 `.epcb2` 零违规闭环）**：针对 `designs/staging/care_mesh_pro_v2/pcb/PCB1..3.epcb2` + `firmware/care_mesh_pro/*` 重新执行 `audit-project`，确保**三块真实 `.epcb2` 板 `allSbhsZero === true`（0 违规）**，同时保持 `10/10` 正例夹具、`10/10` 负例夹具与历史 v0.3 `SBH-001` 检出率 100% 不退化。
- **`GM-4.3`（锁定 65/29/44 三板器件基线，修订对齐真实线束契约并执行实板防插反核验）**：**明确保持 `028` 已封板的 `65 / 29 / 44`（共 138 颗器件、41/19/32 网）三板板级电路基线不变**！授权同步修正 `wish2care/families/care_mesh_pro.py` 末尾的 `harness_links` 元数据并升级 `wish2care/harness_verifier.py`，直接读取三份真实 `.epcb2` 中接插件焊盘的网络顺序与电气属性，按真实物理拓扑核验三大线束域（输出 `live-harness-verification.json`）：
  1) **跨板有线总线（`Board1 <-> Board3`）**：`CareCore-Hub` 与 `CarePager-Mate` 之间的 `XH-3P RS-485`（`1=RS485_A, 2=RS485_B, 3=GND`）引脚一一对应、零 `A/B` 反接与零镜像电源对地短路；
  2) **卫浴湿区无线电气隔离（`Board2 <-> Board1`）**：`CareSentinel-Wet` 采用纯电池供电 + `ESP-NOW` 无线加密帧与 `CareCore-Hub` 通信（湿区物理上不拉跨房间 RS-485/EOLR 有线电缆，确保卫浴安规隔离），在 `PCB2.epcb2` 上核验其本地外接传感器尾线座（`J1 VBAT/GND`、`J3 DOOR_CONTACT/GND`、`J4 3V3/WATER_ADC`、`J5 毫米波雷达 4P`）；
  3) **主控外设与生命安全外部回路（`Board1` 外部线束 + 三板 `UART0` 排针）**：核验 `PCB1.epcb2` 上双路四态监督座（`XH-3P: 1=EOLR1_ADC, 2=EOLR2_ADC, 3=GND` 接外部床头/墙面 `10kΩ` 终端 + `3.3kΩ` 拉绳急停盒）、`PJ-327F`（`1=VREF_DIV, 4=CT_SENSE` 接外部 `SCT-013` 开口互感器）、`I2C` 扩展座（`1=3V3, 2=GND, 3=I2C_SDA, 4=I2C_SCL`）以及三块板统一线序的 `XH-4P UART0` 烧录口（`1=3V3, 2=GND, 3=TXD0, 4=RXD0`）。

### GM-5：基于真实 `ngspice 47` 时间序列驱动的三板 C99 集群联合仿真剧场（5 幕端到端因果联动）
- **`GM-5.1`（三板 C99 集群联合仿真器）**：编写并用 `GCC 15.2 (-std=c99 -Wall -Wextra -Werror)` 编译主机端三板集群联合运行器（`wish2care/firmware_templates/sim_fleet_runner.c`），同时实例化 `Board1 (CareCore-Hub)`、`Board2 (CareSentinel-Wet)`、`Board3 (CarePager-Mate)` 真实业务状态机与 CRC 帧收发总线（模拟 `ESP-NOW` + `RS-485` 双链路故障切换与去重）。
- **`GM-5.2`（`ngspice -> C99 Fleet` 真实波形注入五幕剧场）**：升级 `wish2care/sim/mixed_signal_theater.py`，将 `ngspice 47` 实跑产出的时间序列电压表（UPS `5V->0V` 瞬态波形、双量程 CT `65W` 电热毯 `7.67×` 与 `2200W` 热水壶 `1×` 正弦采样序列、四态 `EOLR` 短路/呼救/正常/断线跃迁电压、淋浴高露点上升与湿滑地面昏迷轨迹）逐帧喂入三板 C99 集群运行器，输出带毫秒级时间戳、跨板报文流向与 PWM/GPIO/NVS 动作明细的 `theater-trace.json`（完整演绎淋浴防误报、停电跌倒双链路呼救与 `ACK` 闭环消警、无人电热毯防忘关、老鼠咬线 `EOLR` 断线识别、危险家电安全拦截五幕大戏）。

### GM-6：免 `fetch` 跨域、内联真实波形与 PCB 矢量交互的离线工程工作台 v3（`wish2care/workbench.py`）
- **`GM-6.1`（彻底解决 `file://` 双击打开无数据问题）**：移除 `fetch('theater-trace.json')` 外部请求，改为在 `build-workbench` 构建时直接将三板实机布局/焊盘/禁布区/测试点数据、`ngspice 47` 真实波形曲线点集、五幕三板联合仿真报文时间轴、`Z3` 引脚矩阵、`Pareto & SMT` 换料费经济学明细、实板 `SCH_Drc / PCB_Drc` 成绩单与 `Silent-Bug Hunter` `.epcb2` 零违规证书**全量内联进单文件 `workbench.html`（0 外部 CDN，浏览器 `file://` 直接打开 100% 交互可用）**。
- **`GM-6.2`（丰富可视化交互）**：在 `workbench.html` 内提供三板 + 面板 SVG 缩放/悬停器件与网络高亮、内联 SVG 绘制的 `ngspice` 三大物理波形图（UPS 掉电曲线、CT 双量程正弦波、EOLR 四态阶梯图）、五幕剧场分步回放控制器以及首调万用表逐点打勾核对表。

### GM-7：中文自然语言心愿到三板家族编译器打通、硬件首调手册、`>= 150` 单测与 12 门禁终验推送
- **`GM-7.1`（NL -> 多板家族规划 CLI 合拢）**：在 `wish2care/cli.py` 中新增 `family-plan` 子命令，支持输入中文照护心愿（离线确定性编译 + 安全护栏拦截高危执行器）直接映射并输出 `CareMesh Pro` 三板裁剪/完整家族配置、BOM 经济学、Z3 引脚表与首调清单。
- **`GM-7.2`（完整工程与硬件首调手册）**：编写 `docs/care-mesh-pro-hardware-manual.md`，系统整理 `CareMesh Pro` 六大跨模态物理闭环方程、三板原理架构、138 颗器件 BOM 与嘉立创 SMT 基础库优化策略、跨板 `RS-485 / EOLR / SCT-013` 接线图、五点万用表上电首调 SOP 与 `PlatformIO` 烧录指南。
- **`GM-7.3`（全栈回归单测扩容至 `>= 150 passed`）**：新增多图页无碰撞原理图网格检查、`.eprj3` 容器完整性校验、真实 `.epcb2` `SBH-004` 图上拉检测、跨板线束校验、三板 C99 集群联合仿真与内联 `workbench.html` 自检单测，使全仓 `pytest` 达到 **`>= 150 passed`**（Linux 无头 CI 同样 100% 绿灯通过）。
- **`GM-7.4`（编写并跑通 12 门禁自动终验脚本 `tools/verify_031_goal_closure.py` + 远端 CI 绿灯推送）**：
  编写 `tools/verify_031_goal_closure.py`，逐项硬核校验以下 **12 项终局布尔门禁**（只有 12 项全为 `True` 且退出码为 `0` 时，才允许结束目标模式！）：
  1. `GATE_01_NON_C_DRIVE`：`doctor-toolchain --strict` `ok == true` 且 `C:\Users\17746\.platformio` 不存在，仓库内无 `.pio` 残留目录；
  2. `GATE_02_LEGACY_UNTOUCHED`：`git diff designs/care_node_mini/` 为空，且未越权创建 `designs/care_mesh_pro/`；
  3. `GATE_03_FAMILY_IR_ZERO_FLOATING`：三板 138 颗器件 `validate_ir == []`、0 孤岛、0 单端悬空、`Basic Part >= 70%`；
  4. `GATE_04_LIVE_SCH_DRC_AND_PARITY`：三板实机原理图 `0` `fatalError` / `0` 短接悬空错误，且三板 PCB `importChanges` + `checkNetlistParity` 全部 `true`；
  5. `GATE_05_LIVE_FREEROUTING_AND_PCB_DRC`：三板均产出真实非空 `.dsn` 与 `FreeRouting 2.6.0` `.ses`、双面铺铜完成、`unroutedRatlines == 0` 且实机 **`pcbDrc === true`**；
  6. `GATE_06_MANUFACTURING_AND_PNG_ASSETS`：三板全套分图页 `P*.png / schematic.png`、`pcb.png`、`panel.png`、`gerber.zip`（含完整铜层/阻焊/丝印/边框/钻孔）、`bom.csv`、`pick-and-place.csv` 全部非空落盘；
  7. `GATE_07_FORMAT_AND_EPRJ3_VALID`：`designs/staging/care_mesh_pro_v2/` 下全部 `.esch2 / .epcb2 / .epan2` 通过 `lceda-pro.exe format validate`（`ok && value.ok`），且 `.eprj3` 容器内所有 UUID 引用 100% 闭合；
  8. `GATE_08_LIVE_EPCB2_SBH_ZERO`：针对三份实机导出 `.epcb2` + 三板固件运行 `audit-project` 达成 **`allSbhsZero === true`**（且 `10/10` 正例、`10/10` 负例与 v0.3 `SBH-001` 回归全过）；
  9. `GATE_09_CAUSAL_SPICE_AND_PARETO`：`ngspice 47` 三大电路 `ok == true`（含零电源输入反证 `zero_power_v3v3_max_v < 0.05V`）与动态帕累托前沿完成；
  10. `GATE_10_FLEET_COSIM_AND_PIO_BINARIES`：`GCC 15.2` C99 单机断言与三板集群五幕波形联合仿真 `ok == true`，且三板 `PlatformIO` `.elf/.bin` 实机编译成功并记录 SHA-256；
  11. `GATE_11_INLINE_WORKBENCH_V3`：`workbench.html` 含内联实测波形 SVG、三板矢量视图、五幕时间轴与 DRC/SBH 证书，零 `fetch(` 相对文件依赖、零外部 CDN；
  12. `GATE_12_PYTEST_150_AND_CLEAN_GIT`：全量 `pytest` **`>= 150 passed`**、零失败。

---

## 4. 032 最终提审与远端推送要求

当且仅当 `D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/verify_031_goal_closure.py` 返回 **`12/12 PASS`（退出码 `0`）** 后：
1. 将全套新证据统一归档至 `artifacts/eda_boundary_probe/032-goal-mode-production-closure/`（含 `goal-closure-12-gates.json` 与 `sha256-manifest.json`），同步更新 `designs/staging/care_mesh_pro_v2/`；
2. 撰写详实的 `docs/handoffs/032-goal-mode-full-production-closure-review.md`（状态设为 `review`）；
3. 执行秘密扫描（确保无 `sk-` 泄露），合并提交并 **`git push origin main` 推送至远端仓库**，随后用 `gh run list / gh run view` 确认该提交在 GitHub Actions Ubuntu CI 上 **`completed / success`（绿灯 `✓`）**，等待用户归来后由 Gemini 4 执行终局视觉签收与正式目录晋升！
