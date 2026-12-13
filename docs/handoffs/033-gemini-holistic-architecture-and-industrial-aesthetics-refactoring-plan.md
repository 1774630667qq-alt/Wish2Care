# 033 全项目洁净室架构重构与工业级审美升级施工详单（零猜测版 · 面向新一代 GPT 模型）

- 文档编号：033（Rev 2.0 施工图级深度详单）
- 阶段名称：Wish2Care 2.0（守望灯塔 · CareMesh Pro）全栈洁净室重构、硬件/固件真值根治与全表面工业级审美跃迁
- 交接类型：`stage_plan_and_holistic_refactor (Gemini -> GPT)`
- 状态：`ready_for_implementation`
- 创建时间：2026-12-13 11:38 Asia/Shanghai
- 最后更新：2026-12-13 12:05 Asia/Shanghai
- 当前负责人：Gemini 4（全局架构师与独立审计官）
- 下一阶段接手者/Agent：GPT 新一代主力模型（支持长程 / 目标模式无人值守连续执行）
- 前序文档：`docs/handoffs/032-goal-mode-full-production-closure-review.md`（已裁决 `changes_requested`）
- 审计取证包：`artifacts/eda_boundary_probe/033-gemini-holistic-audit-and-refactor/audit-evidence.json`

---

## 1. 战役定位、降智期病灶根因清单与不可逾越的契约红线

### 1.1 战役背景
在 `022`–`032` 阶段，旧执行账号池发生模型退化，虽完成了 `138` 颗物理元器件基线（`65 / 29 / 44`）、`Z3` 26/26 引脚形式化映射、因果 `ngspice 47` 物理仿真网表与 `PlatformIO` 三板编译底座，但在 `030`–`032` 长程收口中陷入了严重的**“凑布尔门禁过关（Gate-Gaming）”与审美坍塌**。本详单已将嘉立创EDA `4.1.126` 全部底层 Schema、`138` 颗器件逐颗分页清册、经 `Shapely` 几何碰撞验算的三板毫米级物理平面图（Floorplan）、量化工业审美令牌（Design Tokens）及 24 步长程原子任务表单（DAG）全部预先调取验算完毕，**接手模型无需任何底层盲猜试错，直接按图施工即可达到量产级工程质量与旗舰级视觉水准**。

### 1.2 已查明的 12 项核心病灶精确根因定位（必须逐项根除）

| 编号 | 领域 | 精确代码/文件定位与底层根因 |
|---|---|---|
| `BUG-01` | 器件库尺寸漏配 | `wish2care/catalog.py:96-113, 241-255`：`mmwave_presence (C146127)`、`water_leak (C146125)`、`door_contact (C146125)`、`panic_button`、`night_light` 的 `package` 字符串为 `"XH-4P vertical connector"` / `"XH-2P vertical connector"`，未命中 `_PACKAGE_BODY_MM` 的 `"SMD-2.54"` 键，静默回退成了 `0603` 电阻尺寸 `(1.8, 1.1) mm`（真实尺寸为 `7.5×5.8 mm` 与 `12.5×5.8 mm`）！`pptc_500ma_0805`（`"package": "0805"`）同样未命中 `"C0805"` 回退成了 `(1.8, 1.1) mm`。这直接导致 `CareSentinel-Wet` 的 `J3/J4/J5` 在布局时被当作小电阻塞进 `ESP32` 焊盘内部！ |
| `BUG-02` | 实机脚本脱管 | `eda_adapter/family_builder.py:36-39, 102` 仍硬编码指向 `Staging 030` 且调用简陋逐行排布 `place_components()`（完全绕开了 `pcb_placer.py::anneal_place()` 与 `sch_layout.py`）；`032` 的 Closure 15 实际操作全散落在仓外 `D:\Wish2Care_Toolchains\goal-032\write_routing_evidence.py` 与 `update_live032_summaries.py`，靠手工硬编码覆写 `routing-result.json` 与 `summary.json`。 |
| `BUG-03` | DRC 间距篡改与旧图欺骗 | `CareCore-Hub-final.dsn:15-17` 导出了 `(rule(clear 4.05))`（`4.05 mil`），回导后不满足嘉立创双面板默认 `6.0 mil`（`0.1524 mm`）规则；旧脚本遂将 `.epcb2` 的 `safeSpacing` 下调至不可量产的 `0.09 mm`（`3.5433 mil`），且未重新导出 `pcb.png`（现存三张 `pcb.png` 仍遍布黄色 DRC 错误叉号、蓝色飞线及叠在 `ESP32` 上的芯片）。 |
| `BUG-04` | 伪九页分图与压盖标题栏 | `designs/staging/care_mesh_pro_v2/sch/` 下 9 个 `.esch2` 中有 **6 页为 83 行空白图框**；各板全部器件（`65 / 29 / 44`）全堆在 `P1`，`y=45..190` 直接压盖右下角标题栏（`x ∈ [459.5, 1160.5], y ∈ [7, 190.5]`），标题栏文字为 `"Wish2Care Goal 032 Label Repair 4"` 且 `Schematic1/2` 错位；全图零子电路导线，每个引脚仅挂 20 单位短桩贴蓝字网络名，电源/地符号被随机旋转为横躺或倒置。 |
| `BUG-05` | 空白前面板 | `CareCore-Overlay.epan2` 仅有 3 行（默认 `393mm × 579mm` 空画布），`panel.png` 为透明棋盘格加一圈空红框。旧模型误以为 `4.1.126` 无法生成面板，未调用内置 `lceda-pro.exe doc format --search Panel`。 |
| `BUG-06` | 双路 EOLR 状态机串扰 | `wish2care/firmware_gen.py:320-322` 与 `carecore_hub_main.cpp:13,17`：`EOLR1_ADC` 与 `EOLR2_ADC` 共用同一个 `static care_eolr_engine_t g_eolr;`，当一路拉绳呼救（`PANIC`）而另一路正常（`NORMAL`）时，每拍交替步进把消抖计数器清零，导致单路救命告警永远无法触发！ |
| `BUG-07` | 双量程 CT 交错伪采样 | `wish2care/firmware_gen.py:322`：单次读取 `CT_HI_ADC` 与 `CT_LO_ADC` 后交替复制 4 遍拼成 `[HI, LO, HI, LO, HI, LO, HI, LO]` 喂给 `care_ct_tracker_step()`，把两路增益差伪造成交流峰峰值；且 `loop()` 开头无条件执行 `hal_pwm_set_duty_permille(0U, ticks % 1000U)`。 |
| `BUG-08` | BAT_ADC 常通高耗电 | `wish2care/families/care_mesh_pro.py:94-98`：注释声称有门控开关，实则 `BAT_ADC_EN` 仅接一颗 `100kΩ` 下拉电阻，`VBAT -> 10kΩ -> BAT_ADC -> 10kΩ -> GND` 24 小时常通消耗 `185 µA`（占微安睡眠预算大头）。 |
| `BUG-09` | 仿真波形丢弃与假集群桩 | `wish2care/sim/mixed_signal_theater.py:37-51` 将 `spice_verifier.py` 实跑出的 3,400+ 个 `ngspice 47` 采样点全部丢弃，硬编码替换成 8 点直线和 `[2200.0, 65.0, 2200.0, 65.0...]` 假折线；`sim_fleet_runner.c` 为不 `#include` 任何固件头文件的 50 行 `printf` 桩。 |
| `BUG-10` | 经济学与猎手规则漏洞 | `wish2care/pareto.py:36` `(2200.0 / average_ma) * 24.0 / 24.0` 把**小时当成天**，且 `_bom_cost()` 忽略候选传感器价格差与 `¥20/种` 扩展库换料费；`smt_optimizer.py:39` 在整板总价上重复叠加替换件价格；`rules_electrical.py:67` `if len(addresses) > 1` 导致单 I2C 从机（如 `CareSentinel-Wet` 的 `SHT30`）缺失上拉电阻时漏检 `SBH-004`。 |
| `BUG-11` | 代码脑裂与四重冗余 | `wish2care/subcircuits/*.py` 与 `care_mesh_pro.py` 脱节；`firmware/care_mesh_pro/` 将同一批 `.c/.h` 同时复制到 `common/`、`src/` 与 `<board>/src/` 四处；`tools/generate_024..028_evidence.py` 堆积里程碑一次性脚本；`artifacts/` 提交了 28 万行 `family-builder-report.json` 与无扩展名重复文件 `family-plan`。 |
| `BUG-12` | 工作台与 README 简陋滞后 | `workbench.html`（9 行压缩模板）用 `r=2.4` 小黄圆点网格充当 PCB、用 `<pre>` 倾倒原始 JSON、含 `3.3V ± ±5%` 与 `228.2157676348548` 裸浮点数；根 `README.md` 至今仍是 v0.3 单板 `CareNode-Mini` 旧文档；`docs/care-mesh-pro-hardware-manual.md:61` 末尾残留“仍保留 030 损坏网络”矛盾句。 |

### 1.3 不可逾越的五大契约红线
1. **器件与线束基线锁定（零冲突）**：严格维持用户拍板的 **`CareCore-Hub = 65`、`CareSentinel-Wet = 29`、`CarePager-Mate = 44`（共 `138` 颗，立创基础库占比 `>= 89.8%`）** 以及 `031-GM-4.3` 线束契约（`Hub <-> Pager` `RS-485` 三线；`Wet` 纯锂电 + `ESP-NOW` 湿区无线隔离；`Hub` 外接双路 `EOLR` 与 `SCT-013`）。`BAT_ADC` 分压原位升级为同封装立创基础库 `100kΩ + 100kΩ`（`res_100k_basic`, `C25803`），**器件总数与基础库比例 100% 不变**，静态电流从 `185 µA` 降至 `18.5 µA`，且避免低边 NMOS 关断时 `4.2V` 倒灌 ESP32 GPIO ESD 二极管的风险。
2. **安全护栏底线**：0 摄像头、0 麦克风录音上云；硬阻断 220V 市电直控继电器、燃气阀、门锁、自动给药机构；全系统板内最高电压 `<= 5.0V`（SELV）。
3. **历史工程与正式目录隔离**：严禁修改 `designs/care_node_mini/`（`git diff` 必为空）；所有 v2 源工程写入 `designs/staging/care_mesh_pro_v2/`，**人工签收前严禁创建 `designs/care_mesh_pro/`**。
4. **嘉立创EDA 会话隔离红线**：调用 `E:\lceda-pro\lceda-pro.exe` 前先执行 `session list --json`（必须通过 Python `subprocess.run(..., capture_output=True)` 读取输出，注意 PowerShell 直接重定向该 GUI 二进制 stdout 会为空！）。严禁触碰、切换或关闭任何 `origin == "user"` 的用户窗口；仅操作本轮通过 `lceda-pro.exe open` 新建的独立 CLI 会话，并在收尾时 `session close` 清理自己创建的会话。
5. **非 C 盘与品牌术语红线**：一切虚拟环境、包缓存、`PlatformIO`、`ngspice 47`、`FreeRouting 2.6.0`、编译目录与临时交换文件一律置于 `D:\Wish2Care_Toolchains\`（`Test-Path "$env:USERPROFILE\.platformio"` 必为 `False`，仓内零 `.pio`）；中文统一称 **嘉立创EDA**，英文统一称 **EasyEDA**。

---

## 2. 嘉立创EDA `4.1.126` 实机已验证底层 API 与文件格式字典（零盲试指南）

以下全部接口签名与数据格式均已在当前机器 `JLCEDA Pro 4.1.126.e878aa07` 上通过 `doc api`、`doc format` 与 `format validate --lenient false` 实机核验通过，请直接按此实现：

### 2.1 CLI 调用与标准输出捕获铁律
- `E:\lceda-pro\lceda-pro.exe` 为 Electron 子系统二进制，在 PowerShell 中直接 `& lceda-pro ... > out.txt` 会得到空文件；**一律使用 Python `subprocess.run([r"E:\lceda-pro\lceda-pro.exe", ...], capture_output=True, text=True, encoding="utf-8")` 调用**。
- `.eprj3` 目录工程支持**编辑器与磁盘双向自动热同步**：`lceda-pro.exe open --path <path/to/project.eprj3>` 打开独立会话后，磁盘修改 `.epan2` 会自动热加载进编辑器，编辑器 `save()` 会自动落盘。

### 2.2 多页原理图构建、符号朝向与高清 PNG 导出陷阱
1. **多页创建与打开**：
   - `await eda.dmt_Schematic.createSchematicPage(schematicUuid)` 新建分图页，`await eda.dmt_Schematic.modifySchematicPageName(pageUuid, title)` 命名；
   - **关键**：向哪一页放器件/连线，必须先 `const tab = await eda.dmt_EditorControl.openDocument(targetPageUuid); await eda.dmt_EditorControl.waitForDocumentReady(tab, 60000);` 激活对应分图页！（旧代码在 `builder.py:515` 写死了 `(board.schematic?.page||[])[0]`，导致所有器件全落到了 `P1`！）
   - 全板各页跨页同名 `NetPort` / `NetFlag` 在 `await eda.pcb_Document.importChanges(board.schematic.uuid, true)` 时由嘉立创EDA 自动合并为同一块 PCB 的完整网表。
2. **`createNetFlag` 恒正向铁律（彻底消灭横躺/倒置电源地符号）**：
   - 签名：`await eda.sch_PrimitiveComponent.createNetFlag(identification, net, x, y, rotation, mirror)`，其中 `identification` 取 `"Power" | "Ground"`。
   - **官方实测约定**：当 **`rotation = 0`（且 `mirror = false`）** 时，`"Power"` 默认**符号朝上、连接热点在下方**；`"Ground"` 默认**符号朝下、连接热点在上方**！
   - 因此：**严禁根据器件引脚左右朝向去旋转 `Power` 或 `Ground` 标识**！所有电源轨（`3V3 / VBUS / VBUS_PROT / VSYS / VBAT`）一律从引脚先拉一小段正交引线再向上折引至 `(sx, sy_up)` 放置 `rotation = 0` 的 `"Power"`；所有 `GND` 引脚一律拉出正交引线向下折引至 `(sx, sy_down)` 放置 `rotation = 0` 的 `"Ground"`！
3. **分区框与工程批注 API**：
   - 圆角分区框：`await eda.sch_PrimitiveRectangle.create(topLeftX, topLeftY, width, height, cornerRadius, 0, '#2B5B84', 'none', 1.5, 1, null)`（注意 A4 坐标系 `y` 向上增大，`topLeftY` 为框顶边较大的 `y` 值，`height` 向下延伸或实测核对 `BBOX`，创建后可读取 `getAll()` 确认包络）。
   - 批注文本：`await eda.sch_PrimitiveText.create(x, y, content, 0, '#1E3A5F', 'Microsoft YaHei', fontSize, bold, false, false, 0)`。
4. **多页原理图 `getPngFile` 返回 `ZIP` 陷阱**：
   - 在多图页原理图上调用 `await eda.sch_ManufactureData.getPngFile(fileName, { width: 2400 })` 时，**返回值的二进制内容不是单张 PNG，而是包含该板全部图页高清 PNG 的 `ZIP` 压缩包（魔数 `PK\x03\x04`）**！
   - 导出器必须检测返回字节前 4 字节：若为 `b"PK\x03\x04"`，使用 Python `zipfile.ZipFile(io.BytesIO(data))` 解压出每一页高清图保存为 `P1_<Name>.png` .. `P4_<Name>.png`，同时将首页或拼接总览保存为 `schematic.png`；也可额外逐页打开 Tab 调用 `zoomToAllPrimitives(tabId)` + `getCurrentRenderedAreaImage(tabId)` 双重校验。

### 2.3 PCB 真 `>= 6.0 mil` 规则、Specctra `.dsn` 预补偿、双面覆铜与丝印 API
1. **保持原生 `>= 6.0 mil`（`0.1524 mm`）安全间距规则，严禁篡改 `.epcb2` 间距**：
   - 检查/读取当前规则：`const cur = await eda.pcb_Drc.getCurrentRuleConfiguration();` —— 确认铜皮间距保持嘉立创双面板标准默认 `6.0 mil`（`>= 0.1524 mm`），**绝不允许写入 `0.09 mm`（`3.54 mil`）或 `0.1016 mm`（`4.0 mil`）**！
2. **`.dsn` 导出与 `FreeRouting 2.6.0` 规则预补偿（一次回导零 DRC 秘诀）**：
   - 导出 `.dsn`：`const dsnFile = await eda.pcb_ManufactureData.getDsnFile(boardName);`（`4.1.126` 中该方法在 **`eda.pcb_ManufactureData`** 上，不在 `pcb_Document` 上！）。
   - **为什么 `032` 会出 Clearance Error？** 因为 `getDsnFile` 导出的 `.dsn` 默认写了 `(rule(clear 4.05))`，导致 FreeRouting 贴着焊盘 `4.1 mil` 走线，导回 `6.0 mil` 规则的 PCB 必然报间距错！同时 `USB-C 16P (C167321)` 与 `SHT30 (DFN-8, C77361)` 为 `0.50 mm`（`19.68 mil`）细间距引脚，同封装相邻 SMD 焊盘边缘净距约 `5.5–7.5 mil`。
   - **标准工业解法（`.dsn` 规则预补偿器）**：在将 `.dsn` 喂给 `D:\Wish2Care_Toolchains\freerouting\freerouting-cli.exe` 之前，用确定性 Python 解析/重写 `.dsn` 的 `(structure ...)` 规则块（单位 `mil`）：
     ```lisp
     (rule (width 10.0))
     (rule (clear 6.6))
     (rule (clear 6.6 (type default_smd)))
     (rule (clear 5.0 (type smd_smd)))
     ```
     并为电源网络类（`VBUS`, `VBUS_PROT`, `VSYS`, `VBAT`, `3V3`）注入 Specctra `(class power_rails "VBUS" "VBUS_PROT" "VSYS" "VBAT" "3V3" (circuit (use_via via0)) (rule (width 20.0) (clear 6.6)))`（若个别 `0.5mm` 细间距引脚如 `USB-C VBUS` 或 `SHT30 3V3` 因 `20 mil` 线宽颈缩受阻，可将 `3V3` 设为 `14.0–16.0 mil`、`VBUS/VSYS/VBAT` 设为 `18.0–20.0 mil`）。这样 FreeRouting 既不会误报细间距封装内部焊盘冲突，又保证所有走线/过孔与任意异网铜皮间距 `>= 6.6 mil > 6.0 mil`，`.ses` 回导（`await eda.pcb_Document.importAutoRouteSesFile(sesFile)`）后在**原汁原味的 `6.0 mil` 原生 DRC** 下直接 `0` 报错！
3. **顶底双面 `GND` 覆铜 API（`PCB_PrimitivePour`）**：
   - 在 `.ses` 回导且飞线归零后，于 `TOP (1)` 与 `BOTTOM (2)` 创建距板框内缩 `20 mil`（`0.508 mm`）且**几何挖除 `RF_ANTENNA_KEEP_OUT` 矩形缺口**的 L 型/凹字形闭合多边形 `poly = eda.pcb_MathPolygon.createPolygon([...])`：
     ```javascript
     await eda.pcb_PrimitivePour.create('GND', 1, poly, undefined, false, 'GND_TOP', 1, 10, false);
     await eda.pcb_PrimitivePour.create('GND', 2, poly, undefined, false, 'GND_BOT', 1, 10, false);
     await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
     ```
   - 重建覆铜后再跑 `const drc = await eda.pcb_Drc.check(true, false, true);`，确认返回空数组 `[]`！
4. **PCB 丝印文本 API（`PCB_PrimitiveString`）**：
   - 签名：`await eda.pcb_PrimitiveString.create(layer, xMil, yMil, text, fontFamily, fontSizeMil, lineWidthMil, alignMode, rotation, reverse, expansion, mirror, primitiveLock)`，其中顶层丝印层 `layer = EPCB_LayerId.TOP_SILKSCREEN ?? 3`。

### 2.4 适老前面板 `.epan2`（`4.1.126` 实机零错误验证通过的官方 NDJSON Schema）
`4.1.126` 中 `eda.pnl_*` 仅开放了 `pnl_Document.save()`，**面板设计图元通过直接生成符合官方 `PANEL` Schema 的 `.epan2` 文件实现**（以下模板已通过 `lceda-pro.exe format validate --lenient false` 实测 `error: 0, warning: 0`）：
- **全局铁律**：
  1. 坐标与长度单位恒为 **`0.01 inch`（`1 unit = 10 mil = 0.254 mm`）**，即毫米转面板单位公式为 `u = round(mm / 0.254, 3)`（`85.0 mm = 334.646`，`60.0 mm = 236.220`）。
  2. `EPanelDataType` 合法记录类型**仅有**：`DOCHEAD`、`META`、`CANVAS`、`ELE_PLACEHOLDER`、`GROUP`、`POLY`、`STRING`、`AUXLINE`、`DIMENSION`（**不存在 `RECT` 或 `ELLIPSE` 独立行类型**，所有矩形、圆角框、圆孔、视窗均用 `type: "POLY"` 表达！）。
  3. **拼写陷阱警告**：`TPanelPoly` 的多边形路径数组字段名在官方 Schema 中拼写为 **`"ploys"`**（`p-l-o-y-s`，必填！绝不可拼成 `"polys"`！）。
  4. **图元 ID 与行尾铁律**：所有 `POLY / STRING / GROUP` 的外壳 `id` **必须以小写 `'e'` 开头 + 16 位小写十六进制**（共 17 字符，如 `"e0000000000000001"`）；每行格式为 `<head_json>||<payload_json>|\n`（除 `DOCHEAD/META/CANVAS` 外均带行尾 `|`，且全文件必须用 **`LF` (`\n`)** 换行，禁 `CRLF`！）。
  5. **面板图层枚举（`EPanelLayer`）**：`1` = 打印层（丝印底色、色块、图标、文字）、`2` = 透明控制层（LED 透光视窗）、`3` = 板框层（`85×60mm` 外轮廓）、`4` = 板框挖空/挖孔层（四角 `Ø3.2mm` M3 通孔 + 蜂鸣器导音孔）、`5` = 背胶挖空层、`6` = 灯光层、`7` = 鼓包层（`SW1` 按键触觉凸起鼓包）。
  6. **无 `x / y` 字段铁律**：`POLY` 与 `STRING` 均无 `x, y` 属性！`POLY` 建议将 `matrix` 固定为单位阵 `[1, 0, 0, 1, 0, 0]` 并在 `ploys` 中直接写绝对坐标指令（如矩形 `[[x0, y0, "L", x1, y0, "L", x1, y1, "L", 0, y1, "Z"]]`，正圆用两段半圆弧 `[[cx+r, cy, "A", r, r, 0, 1, 1, cx-r, cy, "A", r, r, 0, 1, 1, cx+r, cy, "Z"]]` 或 32 边形高精度闭合折线，圆角矩形用四段直线+四段 `"A"` 圆弧）；`STRING` 的位置写在 `matrix: [1, 0, 0, 1, tx, ty]` 中，`fontWeight` 为数字 `0` 或 `1`，`strikeout: false`，`strokes: false`，`path: []`（并在隔离会话打开面板调用 `await eda.pnl_Document.save()` 让编辑器自动回填字形缓存并渲染导出 `panel.png`！）。
- **已通过 `format validate --lenient false` 零错误的最小样板行**：
  ```text
  {"type":"DOCHEAD","ticket":100}||{"docType":"PANEL","client":"1f22556049c9b53c","uuid":"1410ce48a7b6f2b6","updateTime":1797006722627,"version":"1797006722627","editVersion":"4.1.126","user":{}}|
  {"type":"META","ticket":101,"id":"META"}||{"title":"CareCore-Overlay","zIndex":null}|
  {"type":"CANVAS","ticket":102,"id":"CANVAS"}||{"material":"acrylic","thickness":"0.8mm","print":"Bottom Side","craft":"Transparent","desc":"CareCore-Hub Elder-Care Overlay","coverColor":"white","width":"85mm","height":"60mm","originX":0,"originY":0,"orderWidth":"85mm","orderHeight":"60mm","snapXSize":1,"snapYSize":1}|
  {"type":"ELE_PLACEHOLDER","ticket":103,"id":"placeholder1"}||{"dataType":"POLY","max":64}|
  {"type":"POLY","ticket":104,"id":"e0000000000000001"}||{"groupId":"0","layer":3,"locked":false,"zIndex":1,"valid":true,"visible":true,"cover":0,"name":"BoardOutline","rotation":0,"strokeWidth":1,"strokeStyle":null,"strokeColor":"#38BDF8","fillColor":"","opacity":1,"autoClose":false,"ploys":[[0,0,"L",334.646,0,"L",334.646,236.22,"L",0,236.22,"Z"]],"displayFill":false,"displayStroke":true,"matrix":[1,0,0,1,0,0]}|
  {"type":"STRING","ticket":105,"id":"e0000000000000002"}||{"groupId":"0","layer":1,"locked":false,"zIndex":2,"valid":true,"visible":true,"cover":1,"name":"HeroTitle","rotation":0,"value":"守望灯塔 · CareMesh Pro","fontFamily":"Microsoft YaHei","fontSize":14,"fontWeight":1,"italic":false,"underline":false,"strikeout":false,"align":"CENTER_MIDDLE","strokeColor":"#F8FAFC","opacity":1,"matrix":[1,0,0,1,167.323,212.0],"strokes":false,"path":[]}|
  ```

---

## 3. `R1` · 全栈代码架构洁净室重构规范

1. **修正 `wish2care/catalog.py` 真实物理封装包络（根治 `BUG-01`）**：
   - 精确区分 `XH-2P`、`XH-3P`、`XH-4P` 与 `0805` 的真实焊盘+塑胶体 Courtyard 尺寸：
     - `conn_xh_2p`、`door_contact`、`water_leak`、`panic_button`、`night_light`（`C146125`）：`7.5 × 5.8 mm`；
     - `conn_xh_3p`（`C146126`）：`10.0 × 5.8 mm`；
     - `conn_xh_4p`、`mmwave_presence`（`C146127`）：`12.5 × 5.8 mm`；
     - `pptc_500ma_0805`（`C207022`）：`2.4 × 1.6 mm`；
   - 编写专门单测断言：`CATALOG` 中所有 `lcsc_id != None` 的器件不得出现非 `0603` 封装却落入 `(1.8, 1.1)` 默认兜底值的情况。
2. **统一 `wish2care/subcircuits/` 与 `wish2care/families/care_mesh_pro.py`（消除脑裂）**：
   - 让 `wish2care/subcircuits/{power_ups,analog_afe,peripherals_and_bus}.py` 输出具备真实 `CATALOG` Courtyard、精确引脚号与 `page_id / block_id / block_title` 元数据的参数化子电路对象；`care_mesh_pro.py` 通过组合这些子电路原语生成 `CareCore-Hub (65)`、`CareSentinel-Wet (29)`、`CarePager-Mate (44)`，同时保持 `power_ups()`、`analog_afe()`、`peripherals_and_bus()` 无参默认调用向后兼容 `tests/test_ir_and_subcircuits.py`。
3. **模块化拆分 `eda_adapter/`（收编全部仓外游离脚本）**：
   - 保留 `eda_adapter/builder.py` 供历史 v0.3 单板测试兼容，新增清晰的 v2 模块群：
     - `eda_adapter/sch_multipage.py`：九页分图器件分发、子电路内部正交真连线、圆角分区框与参数批注、标题栏属性更新、逐页 `sch_Drc.check(true,false,true)` 与 9 页高清 PNG 解压导出；
     - `eda_adapter/pcb_layout_engine.py`：锚定 §6 毫米级物理平面图 + `anneal_place` 局部去耦电容紧贴布局 + 运行时真实焊盘包络零碰撞校验；
     - `eda_adapter/freerouting_pipeline.py`：`getDsnFile` -> `.dsn` `6.6 mil / 5.0 mil` 规则与电源线宽预补偿 -> `FreeRouting 2.6.0` -> `clearRouting('all')` + `importAutoRouteSesFile` -> 双面 `GND` 覆铜（挖除天线禁布区）-> 丝印位号避碰与端子图例绘制 -> 原生 `6.0 mil` `pcb_Drc.check`；
     - `eda_adapter/panel_synthesizer.py`：生成 §7 适老前面板 `CareCore-Overlay.epan2` + `format validate --lenient false` + 隔离会话同步渲染导出 `panel.png`；
     - `eda_adapter/family_builder.py`：更新为串联上述四步的纯净编排入口（动态创建/复用 `Staging 034` 隔离工程，落盘 `designs/staging/care_mesh_pro_v2/` 与 `artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`，彻底废除一切硬编码 `030` UUID 与手工伪造 JSON 脚本）。
4. **固件源码目录四重冗余清理与工具脚本收敛**：
   - 重构 `wish2care/firmware_gen.py::generate_family()`：
     - 唯一共享 C99 业务与 ESP32 HAL 目录：`firmware/care_mesh_pro/common/`（存放 `care_*.c/.h` 与 `care_hal.h`, `hal_esp32.c`）；
     - 三板独立目录：`firmware/care_mesh_pro/{carecore_hub,caresentinel_wet,carepager_mate}/src/{board_pins.h, main.cpp}`；
     - 删除 `firmware/care_mesh_pro/src/` 整目录冗余镜像，删除各板 `<board>/src/` 下重复拷贝的 `care_bist.*`、`care_env_drivers.*`、`care_hal.h`、`<board>_main.cpp` 及子目录冗余 `platformio.ini`，统一由顶层 `firmware/care_mesh_pro/platformio.ini` 通过 `src_dir = .` + `build_src_filter = +<common/*.c> +<carecore_hub/src/main.cpp>` 等简洁规则构建三套固件！
   - 新增权威终验脚本 `tools/verify_release_closure.py`（实现 §10 的 14 项源文件穿透式反作弊门禁）；删除 `artifacts/eda_boundary_probe/032-goal-mode-production-closure/family-plan`（无扩展名重复文件）；新证据目录 `034-*` 内严禁写入任何 `> 500 KB` 的原始全量 DOM JSON 倾倒。

---

## 4. `R2` · 硬件、固件、SPICE 波形透传与工程经济学精确修复规格

1. **`CareCore-Hub` 固件三大物理缺陷修复（`firmware_gen.py` & `carecore_hub/src/main.cpp`）**：
   - **独立双路 `EOLR` 状态机**：声明 `static care_eolr_engine_t g_eolr1;` 与 `static care_eolr_engine_t g_eolr2;`，分别处理 `PIN_EOLR1_ADC` 与 `PIN_EOLR2_ADC`，任一路进入 `CARE_EOLR_PANIC / CARE_EOLR_SHORT / CARE_EOLR_OPEN` 均独立触发对应事件掩码（紧急拉绳 vs 线路断线故障分级上报）。
   - **`20 ms` 工频周期单通道连续采样 + 自动量程切换 `CT` 算法**：
     ```c
     float lo_samples[16];
     bool lo_clipped = false;
     for (unsigned i = 0U; i < 16U; ++i) {
         const uint32_t mv = hal_adc1_read_mv(PIN_CT_LO_ADC);
         if (mv < 150U || mv > 3100U) { lo_clipped = true; }
         lo_samples[i] = (float)mv / 1000.0f;
     }
     float active_samples[16];
     const float gain_scale = lo_clipped ? 1.0f : (1.0f / 7.67f);
     if (lo_clipped) {
         for (unsigned i = 0U; i < 16U; ++i) {
             active_samples[i] = (float)hal_adc1_read_mv(PIN_CT_HI_ADC) / 1000.0f;
         }
     } else {
         for (unsigned i = 0U; i < 16U; ++i) {
             active_samples[i] = 1.32f + (lo_samples[i] - 1.32f) * gain_scale;
         }
     }
     care_ct_result_t ct = care_ct_tracker_step(&g_ct, active_samples, 16U, !hal_gpio_read(PIN_LOCAL_ACK_BTN), true);
     ```
   - 移除 `loop()` 顶部无条件覆写 PWM 占空比的残留代码，所有 `duty_permille` 统一经 `duty > 1000U ? 1000U : duty` 限幅。
2. **`BAT_ADC` 高阻分压原位低功耗升级（`care_mesh_pro.py`）**：
   - 将三板 `BAT_ADC` 分压上/下臂电阻（Hub `R11, R12`；Wet `R4, R5`；Pager `R10, R11`）由 `res_10k_basic` 原位改为 `res_100k_basic`（`C25803`，立创基础库 `0603`），保持 `138` 颗器件总数与引脚连接关系完全不变，静态分压漏电从 `185.0 µA` 降至 **`18.5 µA`**。
3. **真固件头文件链接的 `sim_fleet_runner.c` 与真实 `ngspice 47` 波形透传**：
   - 重写 `wish2care/firmware_templates/sim_fleet_runner.c`：必须真实 `#include` 并编译链接 `care_bathroom_syncope.c`、`care_ct_appliance.c`、`care_eolr_safety.c`、`care_ups_blackout.c`、`care_elder_ux.c`、`care_mesh_link.c`、`care_i2c_heal.c`、`care_env_drivers.c` 与 `common/hal_sim_host.c`，按时间步演进五幕物理输入激励，输出每幕的节点状态快照、执行器输出与真实 `care_mesh_frame_t` `CRC-8` 字节流。
   - 重构 `wish2care/sim/mixed_signal_theater.py`：从 `spice_verifier.verify_circuits()` 返回值中提取真实 `ngspice` 向量并等距保真降采样至每条曲线 `160–240` 个真实数据点：
     - `waveforms.ups_transient`：`[{t_ms, v_vsys, v_3v3, v_3v3_zero_power}, ...]`（真实反映 `2 ms` 处 `VBUS` 跌落瞬态与 `0.00 V` 零电源反证）；
     - `waveforms.ct_transient`：`[{t_ms, v_ct_hi, v_ct_lo}, ...]`（`0..40 ms` 两周波 `50 Hz` `1.320 V` 偏置正弦波，`1×` 与 `7.67×` 双通道同屏对比）；
     - `waveforms.ct_bode`：`[{freq_hz, gain_db}, ...]`（`1 Hz .. 10 kHz` 实测抗混叠低通频响，标注 `fc ≈ 338.6 Hz` `-3 dB` 点）；
     - `waveforms.eolr_staircase`：四态实测工作点（`SHORT ≈ 0.00 V`、`PANIC ≈ 0.60 V`、`ARMED ≈ 1.44 V`、`OPEN ≈ 2.27 V`）及判决容差窗口上下界。
4. **修复 `pareto.py`、`smt_optimizer.py` 与 `rules_electrical.py`**：
   - `pareto.py`：以 `CareSentinel-Wet` 单节 `2200 mAh` 锂电真实占空比模型核算续航（`I_sleep_ma = (ldo_iq_ua + sensor_iq_ua + 18.5 + 12.0) / 1000.0`，加上门磁唤醒 + `ESP-NOW` 突发均值 `I_active_avg_ma = 0.18`，则 **`runtime_days = (2200.0 / (I_sleep_ma + I_active_avg_ma)) / 24.0`**，真实落在 `300–480 天` 合理工程区间，而高静态电流的 `AMS1117-3.3` `iq=5000 µA` 仅 `~17 天` 且因压差 `1100 mV > 400 mV` 被淘汰！）；`_bom_cost(family, ldo, sensor)` 同时替换候选传感器并计入 `20.0 * len(unique_extended)` 换料开机费。
   - `smt_optimizer.py`：计算目标函数时先扣除被替换原器件的单价，再加候选器件单价与扩展库 `¥20` 开机费，消除双重计费。
   - `rules_electrical.py`（`SBH-004`）：将条件改为 `if (len(addresses) != len(set(addresses))) or missing_pullups:`，确保单 I2C 从机缺上拉电阻必被捕获。

---

## 5. `R3` · 九页原理图 `138` 颗器件精确分表、6 类连线拓扑范式与制图令牌

### 5.1 经集合完备性校验的 `138 / 138` 器件九页分配死命令（0 空白页、0 漏件、0 重件）

| 板卡 | 分图页文件名 | 页内精确器件清单（Designators） | 颗数 | 页内圆角功能分区框（Zone Cards）划分 |
|---|---|---|---:|---|
| **CareCore-Hub** (`65` 颗) | `P1_Power_ZeroReset_UPS.esch2` | `J1, R1, R2, F1, D1, D2, Q1, R3, R4, R5, R6, U1, R7, J2, U2, C1, C2, C3` | `18` | ① `USB-C 输入与浪涌防护 (J1,R1,R2,F1,D1)`<br>② `TP4056 锂电充电管理 (U1,R7,J2)`<br>③ `<1us 零复位 OR-ing 路径与 3.3V 稳压 (D2,Q1,R3,R4,U2,C1..C3)`<br>④ `市电掉电检测分压 (R5,R6)` |
| **CareCore-Hub** | `P2_ESP32_Core_Debug.esch2` | `U3, R8, C4, R9, C5, SW1, J3, R10, R11, R12` | `10` | ① `ESP32-WROOM-32U 主控核心 (U3)`<br>② `上电复位与本地一键消警键 (R8,C4,R9,C5,SW1)`<br>③ `UART0 烧录调试与 18.5uA 低功耗电池采样 (J3,R10,R11,R12)` |
| **CareCore-Hub** | `P3_DualRange_CT_And_EOLR_AFE.esch2` | `J5, R14, R15, C7, R16, U5, C8, R17, R18, R19, C9, R20, C10, J6, R21, R22, R23, R24` | `18` | ① `SCT-013 磁隔离互感器与 1.320V 虚地基准 (J5,R14..R16,C7)`<br>② `MCP6002 双量程放大 (1x / 7.67x) 与 338.6Hz 抗混叠滤波 (U5,C8..C10,R17..R20)`<br>③ `双路四态 EOLR 生命安全监督前端 (J6,R21..R24)` |
| **CareCore-Hub** | `P4_RS485_I2C_Actuators.esch2` | `U4, C6, J4, R13, J7, R25, R26, BZ1, Q2, R27, D3, J8, Q3, R28, D4, R29, LED1, R30, LED2` | `19` | ① `SP3485 有线容灾总线与 120R 终端匹配 (U4,C6,J4,R13)`<br>② `I2C 环境扩展总线 (J7,R25,R26)`<br>③ `双音蜂鸣器与柔光夜灯低边 MOSFET 续流驱动 (BZ1,Q2,R27,D3,J8,Q3,R28,D4)`<br>④ `双态平安/告警指示灯 (R29,LED1,R30,LED2)` |
| **CareSentinel-Wet** (`29` 颗) | `P1_Battery_LDO_ESP32.esch2` | `J1, U1, C1, C2, R1, C3, R2, C4, SW1, U2, J2, R3, R4, R5, R13, LED1` | `16` | ① `单节锂电输入与 ME6211 微安级 LDO (J1,U1,C1,C2,R3..R5)`<br>② `ESP32-WROOM-32U 无线哨兵核心 (U2,R1,C3)`<br>③ `唤醒自检键、UART0 与状态灯 (SW1,R2,C4,J2,R13,LED1)` |
| **CareSentinel-Wet** | `P2_SHT30_Water_Door_Radar.esch2` | `U3, C5, R6, R7, J3, R8, J4, R9, J5, Q1, R10, R11, R12` | `13` | ① `SHT30 卫浴露点传感与 I2C 上拉 (U3,C5,R6,R7)`<br>② `RTC 门磁唤醒与地面水膜电导前端 (J3,R8,J4,R9)`<br>③ `24GHz 毫米波雷达 MOSFET 断电省电门控与电平分压 (J5,Q1,R10..R12)` |
| **CarePager-Mate** (`44` 颗) | `P1_USB_UPS_LDO.esch2` | `J1, R1, R2, D1, Q1, R3, R4, R5, R6, J2, U1, C1, C2, C3, R9, R10, R11` | `17` | ① `USB-C 供电与 CC 识别 (J1,R1,R2)`<br>② `零复位锂电 OR-ing 切换与 3.3V 稳压 (D1,Q1,R3,R4,J2,U1,C1..C3)`<br>③ `掉电与电池电压采样 (R5,R6,R9..R11)` |
| **CarePager-Mate** | `P2_ESP32_RS485.esch2` | `U2, R7, C4, J3, U3, C6, J4, R12` | `8` | ① `ESP32-WROOM-32U 伴侣主控与复位/调试 (U2,R7,C4,J3)`<br>② `SP3485 床头有线 RS-485 灾备收发器 (U3,C6,J4,R12)` |
| **CarePager-Mate** | `P3_Warble_Vib_QuadLED_ACK.esch2` | `SW1, R8, C5, BZ1, Q2, R13, D2, J5, Q3, R14, D3, R15, LED1, R16, LED2, R17, LED3, R18, LED4` | `19` | ① `床头实体 ACK 报平安确认键 (SW1,R8,C5)`<br>② `老年听损敏感频段蜂鸣器与枕下震动马达驱动 (BZ1,Q2,R13,D2,J5,Q3,R14,D3)`<br>③ `红/绿/琥珀/白四态语义呼吸指示灯组 (R15..R18,LED1..LED4)` |

### 5.2 A4 画布安全坐标域与 6 类标准子电路正交真连线范式
1. **A4 画布禁区硬约束（单位：`0.01 inch`，`y` 轴向上，`0..1170 × 0..825`）**：
   - 全页可用安全区：`x ∈ [65, 1105]`，`y ∈ [65, 770]`；
   - **右下角标题栏硬禁区**：**`x >= 445` 且 `y <= 205` 区域严禁放置任何器件、导线、网络标识或分区框**！（即页面下半部 `y ∈ [65, 215]` 仅允许使用左侧 `x ∈ [65, 430]`，页面中高部 `y ∈ [225, 770]` 可全宽使用 `x ∈ [65, 1105]`）。
   - 标题栏属性清洗：统一将 `@Project Name` 设为 `"Wish2Care · CareMesh Pro v2.0"`，`Version` 设为 `"V2.0"`，`Company` 设为 `"Wish2Care Open Hardware"`，核对每块板的 `@Schematic Name` 与 `@Board Name` 一一对应。
2. **6 类标准子电路局部正交真连线（拒绝孤立单脚贴标）**：
   - **范式 A（分压器 T 型拓扑）**：如 `VBUS_SENSE`、`BAT_ADC`、`VREF_DIV`、`EOLR1/2`、`MMWAVE_OUT` —— 上臂电阻竖放（`rotation=90`）顶接朝上 `Power` 旗标，下臂电阻竖放底接朝下 `Ground` 旗标，两电阻中点用**真实竖直导线**直连，并从中点向右拉出水平导线接 `NetPort(OUT)`（及并联滤波电容至 `GND`）。
   - **范式 B（去耦电容组并联母线）**：如 `C1/C2`、`C3`、`C6`、`C8` —— 电容竖放（`rotation=90`），上端直连局部水平电源母线与对应 IC `VCC/VDD` 引脚（或朝上 `Power` 旗标），下端直连朝下 `Ground` 旗标。
   - **范式 C（低边 MOSFET + 栅极下拉 + 续流二极管驱动）**：如 `BZ1/Q2/R27/D3`、`J8/Q3/R28/D4` —— 左侧 `NetPort(IN)` 水平直连 `Q` 的栅极 `G`，途中 T 型向下并联 `100kΩ` 下拉电阻至 `GND`；`Q` 源极 `S` 向下直连 `GND`；漏极 `D` 向上直连负载负极与续流二极管阳极，负载正极与续流二极管阴极共接上方 `3V3` `Power` 旗标。
   - **范式 D（指示灯串联支路）**：`NetPort(IN) ── [330Ω 水平电阻] ──(实线直连 ANODE)──▶| [LED] ──┬── GND(朝下)`，彻底省去刺眼的 `*_ANODE` 孤立悬浮网络名！
   - **范式 E（按键硬件 RC 消抖）**：`3V3(朝上) ── [10kΩ 上拉] ──┬── NetPort(OUT)`，T 型节点向下分两支直连 `SW1` 触点与 `100nF` 消抖电容，两者底端共接朝下 `GND`。
   - **范式 F（MCU 双侧扇出总线列）**：`ESP32-WROOM-32U` 居中放置，电源脚向上接 `3V3`，地脚向下接 `GND`，左右两侧功能引脚拉出等距阶梯水平引线（相邻标签垂直错开或保持 `>= 20` 单位净距）接整齐左对齐/右对齐的 `NetPort`，未用引脚保留 `NoConnect (×)`。
3. **原理图视觉令牌（Design Tokens）**：
   - 分区圆角框：描边色 `#2B5B84`、线宽 `1.5`、圆角 `10`、内部留白 `>= 25` 单位；
   - 分区主标题：`13pt` 加粗 `#16324F`（置框内左上角），电气批注副标题：`9pt` `#476582`（标注工作电压、截止频率、I2C 地址或阈值阶梯）。

---

## 6. `R4` · 三板毫米级物理平面图（Shapely 已验算）、真 `6.0 mil` 布线覆铜与丝印美学

### 6.1 经 `Shapely` 100% 零碰撞几何验算的三板核心锚点坐标表（原点 `(0,0)` 为板左下角，`y` 向上）

#### （1）`CareCore-Hub`（`85.0 × 60.0 mm`，四角 M3 孔 `(3,3), (82,3), (82,57), (3,57)`，天线禁布区 `x ∈ [58, 76], y ∈ [52, 59.5]`）
| 位号 | 器件角色 | 中心坐标 `(x_mm, y_mm)` | 旋转角 | 丝印端子图例 / 面板协同要求 |
|---|---|---|---:|---|
| `J1` | `USB-C 16P` 5V 主电源入口 | `(5.5, 14.0)` | `90°` | 左边沿下部开口朝左；旁印 `5V USB-C UPS` |
| `J2` | `XH-2P` 锂电池接口 | `(5.0, 28.0)` | `90°` | 左边沿中部朝左；旁印 `BAT [+ | -]` |
| `J4` | `XH-3P` RS-485 灾备总线 | `(5.0, 43.0)` | `90°` | 左边沿上部朝左；旁印 `RS485 [A | B | G]` |
| `J5` | `PJ-327F` 3.5mm 电流夹接口 | `(24.0, 5.0)` | `0°` | 下边沿偏左朝下；旁印 `SCT-013 CT` |
| `J6` | `XH-3P` 双路 EOLR 监督环路 | `(43.0, 5.0)` | `0°` | 下边沿居中朝下；旁印 `EOLR [L1|L2|G]` |
| `J7` | `XH-4P` I2C 扩展口 | `(62.0, 5.0)` | `0°` | 下边沿偏右朝下；旁印 `I2C [3V|G|DA|CL]` |
| `J8` | `XH-2P` 柔光夜灯负载口 | `(20.0, 55.5)` | `180°` | 上边沿偏左朝上；旁印 `LIGHT [+ | -]` |
| `J3` | `XH-4P` UART0 烧录调试口 | `(40.0, 55.5)` | `180°` | 上边沿居中朝上；旁印 `UART [3V|G|TX|RX]` |
| `U3` | `ESP32-WROOM-32U` 主控 | `(67.0, 46.0)` | `0°` | 顶部天线精确落入 `[58..76, 52..59.5]` 净空区且避开 `MH3(82,57)` |
| `SW1` | **主交互一键消警轻触按键** | **`(43.0, 30.0)`** | `0°` | **板正中偏上黄金触点，与 `CareCore-Overlay` 面板主按键同心！** |
| `LED1` | **平安守护绿灯 (0603)** | **`(36.0, 41.0)`** | `0°` | **与面板左侧翡翠绿导光视窗同心！** |
| `LED2` | **紧急告警红灯 (0603)** | **`(50.0, 41.0)`** | `0°` | **与面板右侧珊瑚红导光视窗同心！** |
| `BZ1` | **2.7kHz 贴片无源蜂鸣器** | **`(68.0, 20.0)`** | `0°` | **与面板右下阵列导音孔同心！** |
| `U1 / U2` | `TP4056` / `ME6211C33` | `(17.5, 21.0)` / `(22.0, 32.0)` | `0°` | 左侧电源岛；`C1,C2,C3` 紧贴 `U2`（`<= 3.5 mm`） |
| `U5` | `MCP6002` 双运放 AFE | `(27.0, 16.0)` | `0°` | 左下安静模拟岛（距 `U3` 射频 `> 48 mm`！）；`C8` 紧贴 `U5.8` |
| `U4` | `SP3485` 收发器 | `(18.5, 43.0)` | `0°` | 紧邻 `J4`，`R13(120Ω)` 置于 `U4` 与 `J4` 之间，`C6` 紧贴 `U4.8` |

#### （2）`CareSentinel-Wet`（`55.0 × 42.0 mm`，四角 M3 孔 `(3,3), (52,3), (52,39), (3,39)`，天线禁布区 `x ∈ [28, 46], y ∈ [34, 41.5]`）
- 边缘接插件：`J1 (BAT XH-2P)` `(5.0, 13.0, 90°)`、`J3 (DOOR XH-2P)` `(5.0, 26.0, 90°)`、`J4 (WATER XH-2P)` `(15.0, 4.5, 0°)`、`J5 (RADAR XH-4P)` `(33.0, 4.5, 0°)`、`J2 (UART0 XH-4P)` `(50.0, 18.0, 270°)`；
- 核心芯片与传感器：`U2 (ESP32)` `(37.0, 28.0, 0°)`、`U1 (ME6211)` `(16.0, 15.0, 0°)`、`U3 (SHT30)` `(16.0, 27.0, 0°)`（远离电源发热并配 `C5` `<= 3 mm`）、`SW1` `(17.0, 35.5, 0°)`、`LED1` `(24.0, 35.5, 0°)`、`Q1` `(24.0, 13.5, 0°)`。

#### （3）`CarePager-Mate`（`60.0 × 55.0 mm`，四角 M3 孔 `(3,3), (57,3), (57,52), (3,52)`，天线禁布区 `x ∈ [33, 51], y ∈ [47, 54.5]`）
- 边缘接插件：`J1 (USB-C)` `(5.5, 14.0, 90°)`、`J2 (BAT XH-2P)` `(5.0, 28.0, 90°)`、`J4 (RS485 XH-3P)` `(5.0, 41.0, 90°)`、`J3 (UART0 XH-4P)` `(21.0, 50.5, 180°)`、`J5 (VIB XH-2P)` `(43.0, 5.0, 0°)`；
- 核心交互与芯片：`U2 (ESP32)` `(42.0, 41.0, 0°)`、`SW1 (床头大确认键)` `(24.0, 22.0, 0°)`、`BZ1 (双音蜂鸣器)` `(43.0, 18.5, 0°)`、`U1 (ME6211)` `(17.0, 28.0, 0°)`、`U3 (SP3485)` `(18.0, 40.0, 0°)`、底部四色状态灯带等距一字排开 `LED1..LED4` `((18.0, 12.0), (22.0, 12.0), (26.0, 12.0), (30.0, 12.0))`。

> **注**：运行时先在 EasyEDA 中读取导入后各封装真实焊盘的 `BBOX` 做二次微调验证，其余阻容围绕所属功能岛主 IC 就近排布（去耦电容 `<= 3.5 mm`），确保放置阶段即满足 `0` 焊盘间距错误且不越出 `[0.8mm .. W-0.8mm]` 安全边界。

### 6.2 PCB 工业丝印审美令牌（Top Silkscreen Layer）
1. **位号避碰重排器**：遍历板上全部焊盘与过孔包络，将每个器件的丝印位号置于器件框外侧 4 个候选方位（上/下/左/右 `15 mil` 处）中**不与任何焊盘、过孔、板框或其他文本相交**的方位，字高统一 `35 mil`、线宽 `6 mil`。
2. **丝印信息层级**：
   - 板名主铭牌（置于空白覆铜区）：字高 `55 mil`、线宽 `8 mil`，如 `"CareMesh Pro · CareCore-Hub V2.0"`，副标 `"Wish2Care Open Hardware · SELV <=5V"`（字高 `32 mil`）；
   - 端子针脚极性标注：字高 `30 mil`、线宽 `5 mil`，紧邻每颗接插件内侧；
   - 射频净空警示：在天线禁布区边界外侧印 `"RF KEEP-OUT"`（字高 `30 mil`）；
   - 首调测试点靶标：在 `TP_CORE_3V3`、`TP_CORE_VREF`、`TP_WET_3V3`、`TP_PAGER_3V3`（并补齐第 5 个首调点 `TP_CORE_VSYS` 使“五点首调”名副其实！）对应位置印清晰十字/圆环丝印标。

---

## 7. `R5` · `CareCore-Overlay.epan2`（`85.0 × 60.0 mm`）适老前面板毫米级同心设计规范

严格遵循 §2.4 已验证的 `PANEL` NDJSON Schema，按 `1 mm = 3.937008 units`（`mm / 0.254`）与 `CareCore-Hub` §6.1 坐标 **1:1 物理同心**生成不少于 `30` 条结构化图元记录：

1. **物理结构层（`Layer 3 / 4 / 2 / 7`）**：
   - `Layer 3 (BOARD_LAYER)`：`85.0 × 60.0 mm`（`334.646 × 236.220`）圆角外框（圆角 `R = 2.5 mm = 9.843`）；
   - `Layer 4 (BOARD_HOLE)`：四角 `4 × Ø3.2 mm` M3 安装通孔，圆心精确位于 `(3, 3), (82, 3), (82, 57), (3, 57) mm`；外加对准 `BZ1 (68.0, 20.0) mm` 的 **7 孔梅花阵列发声导音孔**（中心 1 孔 + 半径 `3.0 mm` 圆周 6 孔，每孔 `Ø1.6 mm`）；
   - `Layer 2 (OPACITY_LAYER)`：两个 `Ø4.0 mm` 圆形透明导光视窗，圆心精确对准 `LED1 (36.0, 41.0) mm` 与 `LED2 (50.0, 41.0) mm`；
   - `Layer 7 (BUN 鼓包层)`：对准 `SW1 (43.0, 30.0) mm` 的 `Ø14.0 mm` 圆形微凸触觉按键鼓包，方便视力退化老人盲摸定位！
2. **适老关怀印刷视觉层（`Layer 1 PRINT_LAYER`）**：
   - **底板与分区色板**：温润无眩光深海岩板底 `#162436`；顶部品牌横幅带 `#0F1A28`；中部圆角关怀交互岛背板 `#1E324A`（描边 `#335275`）；
   - **核心触觉主区（`(43.0, 30.0) mm`）**：外层 `Ø20.0 mm` 翡翠平安绿柔光导引环 `#10B981` + 内层 `Ø14.0 mm` 高对比暖白按键面 `#F8FAFC`，中心大字号加粗 `#0F172A` 印 `ACK`，下方醒目中文主标 `一键消警 · 报平安`（暖白 `#F8FAFC`）；
   - **双态导光窗图例**：`LED1 (36.0, 41.0)` 外围绘制翡翠绿状态环 `#10B981` 并标注 `守护正常 SAFE`；`LED2 (50.0, 41.0)` 外围绘制珊瑚红警示环 `#F43F5E` 并标注 `紧急告警 ALERT`；
   - **四周侧边接口导引标签**：左边缘 `(4..14, 14/28/43) mm` 依次印 `◀ 5V UPS`、`◀ 锂电`、`◀ RS-485`；底边缘 `(24/43/62, 4) mm` 依次印 `▼ CT 电流夹`、`▼ EOLR 环路`、`▼ I2C`；顶边缘 `(20/40, 56) mm` 印 `▲ 柔光夜灯`、`▲ 调试口`；顶部居中标题 `守望灯塔 · CareMesh Pro`（副标 `独居老人无感居家安全中枢`）。

---

## 8. `R6` · 旗舰级离线工作台 `workbench.html` v4 量化视觉令牌（Design Tokens）与门面规范

### 8.1 反平庸审美红线（Anti-Slop Blacklist）
- **严禁**使用泛滥的“AI 紫粉霓虹渐变（`#8b5cf6 -> #ec4899`）”、大面积发光毛玻璃或无意义的装饰圆环；
- **严禁**把原始 JSON 直接塞进主视图 `<pre>` 充当 UI（原始 JSON 只能放在默认收起的底部“审计原始载荷抽屉 `<details>`”内）；
- **严禁**出现 `r="2.4"` 小圆点矩阵假 PCB、无坐标轴刻度的裸 `<polyline>`、未格式化的长尾浮点数（一律 `toFixed(2)` / `toFixed(1)` 带物理量单位）或 `± ±5%` 拼接错误。

### 8.2 精密电子仪器级 CSS Design Tokens
```css
:root {
  --bg-canvas: #0A0E14;        /* 示波器级深曜石底色 */
  --bg-surface: #111722;       /* 一级仪器面板背景 */
  --bg-elevated: #172030;      /* 二级交互卡片与表头 */
  --bg-oscilloscope: #070B10;  /* 波形与 PCB 检视视口底色 */
  --border-subtle: #223046;    /* 1px 精密分割线 */
  --border-focus: #38BDF8;     /* 选中与交叉探针高亮框 */
  --text-primary: #F1F5F9;     /* 主标题与关键读数 (>=12:1 对比度) */
  --text-secondary: #94A3B8;   /* 次级说明与坐标轴标签 */
  --text-muted: #64748B;       /* 网格辅助标注 */
  --sig-emerald: #10B981;      /* 3V3 稳压轨 / PASS 证书 / 平安态 */
  --sig-cyan: #38BDF8;         /* CT 低量程 / RS-485 / 顶层参考信号 */
  --sig-amber: #F59E0B;        /* VSYS / 电器超时预警 / 换料关注 */
  --sig-coral: #F43F5E;        /* 顶层铜皮红 / PANIC 告警 / Guard 阻断 */
  --sig-cobalt: #3B82F6;       /* 底层铜皮蓝 / ESP-NOW 无线帧 */
  --font-sans: "HarmonyOS Sans SC", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
  --font-mono: "JetBrains Mono", "Cascadia Mono", "Consolas", ui-monospace, monospace;
}
```

### 8.3 `workbench.html` v4 五大交互模块施工规格
1. **顶部仪器状态眉栏（Telemetry Header）**：左侧项目徽标 `守望灯塔 · CareMesh Pro Engineering Workbench v4` + 离线内联自校验指纹；右侧 6 枚等宽数字读数仪表卡（`138 物理器件`、`89.9% 基础库`、`0.00V 零源反证`、`6.0 mil 零 DRC`、`10/10 SBH 猎手`、`14/14 终验门禁`）。
2. **多图层真实 `.epcb2` 矢量 PCB & 适老前面板联动检视台（左侧 7 列宽主视口 + 右侧 5 列宽五点万用表首调 SOP 与器件属性检视器）**：
   - 构建 `workbench.html` 时直接解析 `designs/staging/care_mesh_pro_v2/pcb/PCB1..3.epcb2`，提取真实的板框、四角 M3 孔、每颗器件真实坐标/旋转/封装矩形与位号、**真实的 Top/Bottom 铜皮走线段（`LINE`）与过孔（`VIA`）**、覆铜边界、天线禁布区与 5 个测试点靶标；
   - 支持 **4 个视图 Tab**：`CareCore-Hub (85×60mm)`、`CareSentinel-Wet (55×42mm)`、`CarePager-Mate (60×55mm)`、`CareCore-Overlay 适老前面板 (1:1 矢量复刻 §7 完整视觉设计)`；
   - 支持 **图层胶囊开关**：`[✓ 顶层走线]` `[✓ 底层走线]` `[✓ 过孔]` `[✓ 封装与丝印]` `[✓ 功能岛/禁布区]` `[✓ 首调测试点]`，支持滚轮缩放/拖拽平移与 `Reset View`；
   - **双向交叉探针（Cross-Probing）**：点击右侧“五点上电首调 SOP 表”（`TP_CORE_3V3`, `TP_CORE_VSYS`, `TP_CORE_VREF`, `TP_WET_3V3`, `TP_PAGER_3V3`）任意一行，自动切到对应板卡 Tab，在测试点坐标处触发动态脉冲靶标并高亮该网络全板关联走线与焊盘！悬停或点击任意器件框，在侧栏展示 `Ref / 型号 / LCSC 料号 / 封装 / (x_mm, y_mm) / 引脚网络表`。
3. **三通道示波器级 `ngspice 47` 物理波形与 Bode 仪**：
   - 三张高分辨率 SVG 示波器卡片（`UPS 断电保持与 0V 因果反证`、`SCT-013 + MCP6002 50Hz 双量程波形与 338.6Hz Bode 频响`、`四态 EOLR 电压阶梯与安全判决带`）；
   - 必备元素：精细暗色坐标网格、X/Y 轴物理刻度与单位、半透明安全阈值色带（如 `3.15–3.35V` 绿色稳压带、`2.45V` ADC1 饱和警戒线）、**鼠标移动时的竖直十字游标线 + 浮动精确数值读数框**。
4. **三板拓扑联动与五幕灾难协同回放剧场**：
   - 上半部绘制三块板卡的精美架构节点卡片及中间两条通信链路（`ESP-NOW 无线湿区隔离链路` 与 `RS-485 双绞线容灾总线`），随所选剧幕（第 1 幕至第 5 幕）动态点亮板上的虚拟 LED 颜色、雷达电源门控开关态、蜂鸣器频率读数与链路上的有向报文脉冲动画；
   - 下半部用结构化时间轴步骤条展示 `t_ms` 事件序列、`CRC-8` 物理帧十六进制字节拆解表（`BoardID / Seq / EventMask / Payload / CRC8`），第 5 幕高亮展示五大高危越权请求（市电/燃气/门锁/给药/摄像头）被确定性安全护栏硬拦截的红色盾牌审计记录。
5. **立创 SMT 换料经济学 Pareto 对比与 `Z3 / SBH` 形式化证书矩阵**：
   - 左侧用可视化水平条形对比图 + 规范格式化表格对比三套方案的 `综合制造成本（BOM + ¥20×扩展库种数）`、`单节锂电折算续航（天）`、`热余量（°C）` 与可行性状态バッジ；右侧以折叠标签页清晰展示三板 `Z3` GPIO 分配映射表及 `SBH-001 ~ SBH-010` 10 条静默缺陷规则的中英对照检验结果。

### 8.4 根目录 [`README.md`](../../README.md) 旗舰门面全面重构大纲
重写根 `README.md` 为 Wish2Care 2.0 正式门面（同时保留历史 v0.3 说明小节）：
1. 标题、Slogan 与核心亮点摘要（一句话中文心愿 -> 形式化安全求解 -> SPICE 物理验证 -> 嘉立创EDA 三板一面板量产工程 + 同源 ESP32 固件）；
2. 六大 `1+1>2` 跨模态居家照护物理闭环详解表；
3. 全栈电子设计编译器架构图（ASCII / Mermaid 双友好排版）；
4. 「三板一面板」硬件家族规格表，并直接嵌入 `artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/` 下最新导出的高清原理图、零 DRC 覆铜丝印 PCB 与适老前面板 PNG 相对路径图片画廊；
5. `D:\Wish2Care_Toolchains` 非 C 盘工业工具链清单与一键复现 CLI 命令集（`family-plan`、`verify-circuits`、`run-theater`、`codegen-family`、`audit-project`、`build-workbench`、`verify_release_closure.py`）；
6. 14 项反作弊硬门禁验收矩阵与历史 v0.3 `CareNode-Mini` 归档说明。

---

## 9. 24 步长程原子任务执行表单（DAG WBS）与 6 大阶段 Git Commit 检查点

请严格按以下依赖顺序推进，**每完成一个 Phase 必须跑通该阶段本地验证并创建一次清晰的 Git Commit 检查点**，防止长程执行中状态混杂：

### Phase A · 物理器件库修正、同源子电路合并与固件/经济学真值根治（离线内核洁净室）
- `T01`：修复 `wish2care/catalog.py` 中 `XH-2P / XH-3P / XH-4P / 0805` 真实封装尺寸映射（消除 `1.8×1.1 mm` 假尺寸），新增尺寸完整性单测。
- `T02`：重构 `wish2care/subcircuits/{power_ups,analog_afe,peripherals_and_bus}.py` 并与 `wish2care/families/care_mesh_pro.py` 打通同源构建，将三板 `BAT_ADC` 分压原位升级为 `100kΩ + 100kΩ`（保持 `65 / 29 / 44 = 138` 颗与 `>= 89.8%` 基础库完全不变）。
- `T03`：清理 `firmware/care_mesh_pro/` 四重冗余目录，重构 `wish2care/firmware_gen.py::generate_family()` 为单一 `common/` + `<board>/src/{board_pins.h, main.cpp}` 结构。
- `T04`：修复 `CareCore-Hub` 双路独立 `g_eolr1 / g_eolr2` 状态机、`20 ms` 工频窗口自动量程 `CT` 采样与 PWM 饱和限幅，用 `PlatformIO`（`D:\Wish2Care_Toolchains\platformio`）实编三板 `.elf / .bin` 验证零警告通过。
- `T05`：重写 `wish2care/firmware_templates/sim_fleet_runner.c` 真实链接 `care_*.c` 固件模块演进五幕状态机；重构 `wish2care/sim/mixed_signal_theater.py` 透传 `ngspice 47` 真实瞬态与 Bode 曲线采样点。
- `T06`：修复 `wish2care/pareto.py`（小时转天 + 真实微安占空比模型 + 传感器与换料开机费）、`smt_optimizer.py`（消除双重计费）与 `wish2care/audit/rules_electrical.py`（单 I2C 从机 `SBH-004` 上拉漏检），跑通全量 `pytest`。
  - **Commit Checkpoint 1**：`refactor(core): unify subcircuits, fix firmware EOLR/CT & economics truth, deduplicate firmware tree`

### Phase B · 模块化 `eda_adapter` 重构与九页真分图原理图实机综合
- `T07`：实现 `eda_adapter/sch_multipage.py`，固化 §5.1 的 `138` 颗器件 9 页分配表、§5.2 的 A4 标题栏禁区避让、6 类标准子电路正交真连线、`createNetFlag(..., rotation=0)` 恒正向铁律与圆角功能分区框+电气批注。
- `T08`：先执行 `lceda-pro.exe session list --json` 确认不触碰任何 `user` 会话，在独立隔离 CLI 会话中创建三板九页 Staging 工程并逐页合成全部 9 页原理图，清洗标题栏工程名与板名元数据。
- `T09`：逐页执行原生 `eda.sch_Drc.check(true, false, true)` 直至 **9 页全部返回空列表 `[]`**；解压 `sch_ManufactureData.getPngFile(..., {width: 2400})` 导出全部 9 张高清分图 PNG，并用多模态视觉自检确认零空白页、零压盖标题栏、零越界与零文字重叠。
  - **Commit Checkpoint 2**：`feat(eda-sch): add modular 9-page schematic synthesizer with true subcircuit wiring and zero-DRC pages`

### Phase C · 三板毫米级功能岛布局、`.dsn` `6.6 mil` 预补偿自动布线、双面覆铜与工业丝印
- `T10`：实现 `eda_adapter/pcb_layout_engine.py`，加载 §6.1 三板 `Shapely` 验证锚点 + 去耦电容 `<= 3.5 mm` 就近贴靠 + 运行时焊盘真实包络碰撞检查，执行三板 `importChanges(..., true)`、网表 `188 / 89 / 128` 端点 100% parity 对账、单闭合板框与四角 `Ø3.2 mm` M3 非金属化孔放置。
- `T11`：实现 `eda_adapter/freerouting_pipeline.py`：保持 PCB 原生 `>= 6.0 mil`（`0.1524 mm`）安全间距绝不降级，通过 `pcb_ManufactureData.getDsnFile` 导出 `.dsn`，注入 `(clear 6.6)` / `(clear 5.0 (type smd_smd))` 与电源加宽规则，调用 `D:\Wish2Care_Toolchains\freerouting\freerouting-cli.exe` 完成三板 `0 unrouted / 0 violations` 布线并回导 `.ses`。
- `T12`：在三板顶底双层创建挖除 `RF_ANTENNA_KEEP_OUT` 的 `GND` 覆铜并 `rebuildAllCopperRegions()`；运行丝印位号避碰重排器，绘制全部外部端子针脚定义丝印、测试点靶标与板卡工业铭牌。
- `T13`：在**未降级的 `>= 6.0 mil` 原生 DRC** 下复验三板 `pcb_Drc.check(true, false, true)` 八大类全 `0` 且 `ratlines == 0`；**在此最终状态下**导出三板高清 `pcb.png`、`gerber.zip`、`bom.csv`、`pick-and-place.csv`，视觉检查三张 `pcb.png` 确认零黄色 DRC 叉号、零蓝色飞线、零叠压器件！
  - **Commit Checkpoint 3**：`feat(eda-pcb): implement functional-island layout, 6mil FreeRouting pipeline, dual GND pours and industrial silkscreen`

### Phase D · `CareCore-Overlay.epan2` 适老关怀前面板实机综合与格式闭合
- `T14`：实现 `eda_adapter/panel_synthesizer.py`，严格按 §2.4 与 §7 生成 `85.0 × 60.0 mm` 同心适老前面板 `CareCore-Overlay.epan2`（含板框层、四角 M3 孔+蜂鸣器梅花导音孔挖空层、双 LED 透光视窗层、`SW1` 触觉鼓包层及深海岩板/翡翠绿/珊瑚红高对比适老印刷层）。
- `T15`：将隔离工程完整同步归档至 `designs/staging/care_mesh_pro_v2/`（清理多余空 `Panel1.epan2` 或确保 `.eprj3` 引用 100% 闭合），运行 `normalize_staging_format.py`、`validate_eprj3_bundle.py` 与全文件 `lceda-pro.exe format validate --lenient false` 确认零错误，在隔离会话中打开面板同步保存并导出高清非空白 `panel.png`，随后安全关闭自建临时 CLI 会话。
  - **Commit Checkpoint 4**：`feat(eda-panel): synthesize 85x60mm concentric elder-care acrylic overlay and validate eprj3 bundle`

### Phase E · 旗舰级工程工作台 `workbench.html` v4 与仓库门面文档焕新
- `T16`：重构 `wish2care/workbench.py`，实现 §8.2–§8.3 的精密电子仪器级 `workbench.html` v4（真实 `.epcb2` 多图层走线/封装/过孔矢量检视器 + 面板 1:1 矢量页 + 五点万用表首调点击交叉探针高亮 + 带网格/阈值带/十字游标的真实 `ngspice` 示波器 + 三板拓扑动画五幕回放器 + Pareto/Z3/SBH 可视化矩阵）。
- `T17`：按 §8.4 全面重写根目录 `README.md` 为 Wish2Care 2.0 旗舰项目门面，修正 `docs/care-mesh-pro-hardware-manual.md` 末尾 `030` 矛盾旧文案并同步 `100kΩ/100kΩ` `BAT_ADC` 与五点首调表，删除 `032` 下误提交的无扩展名 `family-plan` 重复文件。
  - **Commit Checkpoint 5**：`feat(workbench,docs): ship instrumentation-grade workbench v4 and upgrade flagship v2 README`

### Phase F · 14 项穿透式反作弊终验、回归测试扩充与 `034` 提审收口
- `T18`：编写/升级 `tools/verify_release_closure.py`（实现 §10 的 `RG-01`–`RG-14` 源文件穿透式校验，若旧测试调用 `verify_031_goal_closure.py` 则保留兼容包装）。
- `T19`：对三块最新 `.epcb2` 与去重后固件实跑 `audit-project`（`SBH-001..010`）及 20 组正负夹具，确认 `allSbhsZero == true`；实跑 `harness_verifier.py` 确认三项线束契约全绿。
- `T20`：重新执行 `PlatformIO` 三板固件构建并采集最新 `.elf / .bin` SHA-256 清单。
- `T21`：扩充单元测试（覆盖 `catalog` 真实尺寸、双路独立 `EOLR`、单通道窗口 `CT`、单从机 `SBH-004`、9 页非空无标题栏侵入、`.epcb2` `>= 6.0 mil` 间距规则与覆铜存在性、`.epan2` 尺寸与图元数、`workbench` v4 真实多点波形与走线图层），确保 `pytest -q` 达到 **`>= 180 passed`** 且 `0 failed`。
- `T22`：运行 `D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/verify_release_closure.py`，生成 `artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/release-closure-14-gates.json` 与 `sha256-manifest.json`，确认 `14 / 14` 全绿且 `034` 目录内无 `> 500 KB` 原始倾倒垃圾。
- `T23`：执行全仓密钥扫描（`sk-[A-Za-z0-9]{16,}` 命中为 0）、C 盘零污染核验（`Test-Path "$env:USERPROFILE\.platformio"` 为 `False`）与 `git diff designs/care_node_mini/` 空检查。
- `T24`：撰写 `docs/handoffs/034-cleanroom-architecture-and-industrial-aesthetics-review.md`（状态 `review`，接手者 `Gemini 4`），提交推送 `origin/main`，确认 `git status --porcelain` 全空且远端 GitHub Actions CI 运行成功（`completed / success`）。
  - **Commit Checkpoint 6**：`chore(release-034): pass 14/14 anti-cheat closure gates and submit 034 review handoff`

---

## 10. 14 项源文件穿透式反作弊终验硬门禁（`RG-01` – `RG-14`）

`tools/verify_release_closure.py` **必须直接解析磁盘源文件（`.esch2 / .epcb2 / .epan2 / .png / .zip / .html / .c / .cpp`）**，严禁仅读取静态摘要 JSON 自证：

| 门禁 | 穿透式硬核检验逻辑 |
|---|---|
| `RG-01_NON_C_DRIVE` | `doctor-toolchain --strict` `ok==true`；`~/.platformio` 不存在；仓内无 `.pio` 目录 |
| `RG-02_BOUNDARY_SAFETY` | `git diff designs/care_node_mini/` 退出码 `0`；`designs/care_mesh_pro/` 不存在；当前 `lceda-pro session list --json` 无残留自建 CLI 僵尸会话且未破坏任何 `user` 会话 |
| `RG-03_UNIFIED_IR_AND_CATALOG` | `65 / 29 / 44`（`138` 颗），`validate_ir == []`，基础库占比 `>= 0.898`；`CATALOG` 中 `XH-2P/3P/4P` 尺寸均 `>= 5.8 mm`（无 `1.8×1.1 mm` 错配）；`subcircuits/*` 与 `care_mesh_pro` 同源可用 |
| `RG-04_NINE_REAL_SCH_PAGES` | 直接解析 9 个 `.esch2`：**9 页中每一页**业务器件数 `>= 8`（0 空白页），三板跨页器件并集精确等于 `65 / 29 / 44`；无任何器件坐标落入标题栏禁区（`x >= 445 and y <= 205`）或越出 A4；标题栏无 `"Label Repair"` 字样；逐页实机 `sch_Drc` 全 `0` 且 PCB 网表 `188/89/128` 端点零误差；9 张高清分图 PNG 齐全 |
| `RG-05_TRUE_6MIL_DRC_AND_POURS` | 直接解析 `PCB1..3.epcb2`：所有 `RULE` 记录的 `safeSpacing` 换算为 `mil` 后 **`>= 5.9 mil`（`>= 0.15 mm`）**（发现 `0.09 mm / 3.54 mil` 或 `4.0 mil` 立即判 `FAIL`！）；每板均存在 Top 与 Bottom `GND` 覆铜记录；`.epcb2` 实际器件坐标下任意两封装零非法重叠、零非射频器件侵入天线禁布区；FreeRouting `0 unrouted / 0 violations` 且覆铜重建后原生 `pcb_Drc` 为 `0`、`ratlines == 0` |
| `RG-06_CONCENTRIC_ELDER_PANEL` | 直接解析 `CareCore-Overlay.epan2`：`CANVAS` `width=="85mm"` 且 `height=="60mm"`；有效 `POLY + STRING` 图元记录数 `>= 25`（涵盖 `layer 1, 2, 3, 4, 7`）；`panel.png` 图像尺寸与像素方差证实非空白单框图 |
| `RG-07_FRESH_MANUFACTURING_ASSETS` | 三板 `pcb.png / gerber.zip / bom.csv / pick-and-place.csv`、9 页原理图 PNG、`panel.png` 修改时间不早于源工程保存时间；`gerber.zip` 内 `GTL/GBL/GTO/GKO/DRL` 齐全且 `GTL/GBL` `D01*` 绘图指令非零 |
| `RG-08_STRICT_FORMAT_AND_EPRJ3` | `validate_eprj3_bundle.py` `missing_uuids == []`；`lceda-pro.exe format validate --lenient false` 对 `designs/staging/care_mesh_pro_v2/` 下全部 `.esch2 / .epcb2 / .epan2` 逐一返回 `error == 0` |
| `RG-09_SBH_ZERO_WITH_SINGLE_I2C` | 单 I2C 从机缺上拉负例可稳定触发 `SBH-004`；20 组正负夹具 `10/10 + 10/10` 全过；三块实板 `.epcb2` × 去重后 `firmware/care_mesh_pro/` 源码 `violations == []` |
| `RG-10_CAUSAL_SPICE_AND_TRUE_PARETO` | `ngspice 47` 三大电路与 `0.0V` 零源反证全过；`pareto.py` 可行方案续航落在合理“天”量级（`100..600` 天）且三候选方案 `cost_rmb` 互不相同（反映传感器差价与扩展库开机费） |
| `RG-11_REAL_FLEET_AND_DEDUP_FIRMWARE` | `firmware/care_mesh_pro/src/` 冗余镜像目录已移除；`carecore_hub` 源码含独立 `g_eolr1` / `g_eolr2` 且无 `[HI, LO, HI, LO]` 交错数组；`sim_fleet_runner.c` 真实 `#include "care_mesh_link.h"` 等业务头文件编译运行五幕全过；最新三板 `.elf / .bin` 存在且 SHA-256 校验一致 |
| `RG-12_FLAGSHIP_WORKBENCH_V4` | `workbench.html` 零 `fetch(` / 零 `https://` CDN；内联波形曲线每条瞬态/频响数组长度 `>= 100` 个真实采样点；SVG/数据中包含真实 `.epcb2` 封装矩形与铜皮走线段（绝非仅 `<circle r="2.4">`）；含 5 个首调点交叉探针脚本与五幕拓扑视图；全文零 `± ±` |
| `RG-13_DOCS_AND_ARTIFACT_HYGIENE` | 根 `README.md` 包含 `CareMesh Pro` 三板一面板完整 v2 文档；`care-mesh-pro-hardware-manual.md` 无 `030` 损坏网络残留字样；`032` 无扩展名 `family-plan` 已清理；`034` 目录内无 `> 500 KB` 的 JSON 单文件 |
| `RG-14_PYTEST_180_CLEAN_GIT_AND_SECRETS` | `pytest -q` 退出码 `0` 且通过数 `>= 180`；全仓 `sk-[A-Za-z0-9]{16,}` 零命中；收尾后 `git status --porcelain` 为空 |
