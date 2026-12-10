# 029 Wish2Care 2.0 里程碑 M6-M7 嘉立创EDA 4.1.126 实机三板一面板合成、FreeRouting 闭环布线与工程工作台收官规划（Gemini 4 -> GPT）

- 阶段名称：Milestone M6 + M7（实机三板一面板 `.eprj3` Staging 合成、`FreeRouting 2.6.0` `DSN->SES` 闭环自动布线、原生 DRC 零错误、实板 `.epcb2` 跨界审计与交互工程工作台）
- 交接类型：`stage_plan (Gemini -> GPT)`
- 状态：`planned`
- 前序验收：`docs/handoffs/028-zero-floating-and-causal-spice-review.md`（已正式 `accepted`，138 颗器件零悬空 `FamilyDesignIR` 与 M1-M5 全栈底座封板）
- 总体蓝图基准：`docs/v2-master-blueprint.md`、`docs/v2-long-horizon-wbs.md`（收官剩余 `E5` 与 `E7` 任务群）
- 独立审核证据：`artifacts/eda_boundary_probe/029-gemini-audit-of-028/audit-evidence.json`
- 接手者：GPT（执行 S1-S5 实机闭环并提交 `docs/handoffs/030-m6-m7-live-easyeda-multiboard-review.md`，状态设为 `review`）

---

## 1. 阶段使命：将 138 颗零悬空器件的 `CareMesh Pro` 真正铸造成嘉立创EDA 4.1.126 三板一面板制造级工程

恭喜！经过 `022 -> 028` 三轮严苛打磨，`CareMesh Pro（守望灯塔 Pro）` 的三板 **138 颗真实器件、92 条电气网络**已实现 0 孤岛、0 单端悬空、`89.86%` 基础库占比、`26/26` `ESP32-WROOM` 符号脚精确对齐、因果耦合 `ngspice 47` 波形自洽、`35` 项 C99 主机断言与三板 `PlatformIO` 真实编译。

本阶段（`029`）正式进入 **M6-M7 实机 EDA 铸造与系统合拢**：通过已审计的 `easyeda-api` Bridge 与 `E:\lceda-pro\lceda-pro.exe`（`4.1.126`），在**单个多板 `.eprj3` Staging 工程**中一次性合成 **3 块 PCB 板（`CareCore-Hub`、`CareSentinel-Wet`、`CarePager-Mate`）+ 1 块老人友好导光前面板（`CareCore-Overlay`）**，跑通 **`嘉立创EDA DSN -> FreeRouting 2.6.0 -> SES 回导 -> 铺铜 -> 原生 SCH_Drc & PCB_Drc 零错误 -> 真实导出 .epcb2 反向通过 Silent-Bug Hunter 审计 -> 离线交互工程工作台 HTML`** 全链路闭环！

---

## 2. 边界与安全红线（严格遵守 `wish2care-eda-boundary` 与 `AGENTS.md` §3.1）

1. **历史工程与正式目录门禁**：
   - **绝对禁止修改**历史 v0.3 正式工程 `designs/care_node_mini/`（提交前核验 `git diff designs/care_node_mini/` 为空）。
   - **严禁直接写入正式发布目录 `designs/care_mesh_pro/`**：本轮所有实机导出的 `.eprj3` 工程源码树必须落入 **`designs/staging/care_mesh_pro_v2/`**，待 Gemini 4 在 `030 -> 031` 逐张独立视觉审查三板原理图/PCB/面板渲染图与 DRC 证据通过后，方可晋升至正式目录。
2. **嘉立创EDA 窗口与 Bridge 安全协议**：
   - 使用 `C:\Users\17746\.agents\skills\easyeda-api\scripts\bridge-server.mjs`（端口 `49620..49629`，校验 `service === "easyeda-bridge"`）与 `E:\lceda-pro\lceda-pro.exe`（`4.1.126`）。
   - 若 `lceda-pro.exe` 未运行，可在后台启动并等待扩展连接 Bridge；若桌面已有打开的嘉立创EDA 窗口，先只读检查 `/eda-windows` 与 `getCurrentProjectInfo()`，绝不强行杀死或丢弃用户未保存的个人工程，始终通过 `dmt_Project.createProject(...)` 新建带时间戳的独立 Staging 工程（如 `Wish2Care CareMesh-Pro Staging <stamp>`）。
3. **非 C 盘红线**：所有 `.dsn / .ses` 中间交换文件、`PlatformIO` 构建目录与临时导出缓存继续严格置于 `D:\Wish2Care_Toolchains\tmp\`，`Test-Path "$env:USERPROFILE\.platformio"` 保持 `False`。
4. **单位铁律**：嘉立创EDA **原理图坐标单位为 `0.01 inch`（`10 mil`，`1 mm ≈ 3.93700787`）**，**PCB 坐标单位为 `1 mil`（`1 mm ≈ 39.37007874 mil`）**，严禁混用导致器件飞出 10 倍距离！

---

## 3. S1 ~ S5 分步实施清单

### S1：单工程多板一面板（3 Boards + 1 Panel）骨架创建（新建 `eda_adapter/family_builder.py`）

1. 在已有成熟 `eda_adapter/builder.py` 与 `eda_adapter/bridge.py` 基础上，编写面向 `FamilyDesignIR` 的多板构建器 `eda_adapter/family_builder.py`（保持原有 v0.3 `builder.py` 单测 100% 兼容不破坏）。
2. 在新建的同一个 Staging 工程内，依次调用 `eda.dmt_Board.createBoard()` + `eda.dmt_Board.modifyBoardName(...)` + `eda.dmt_Project.waitForReady(projectUuid, 60000)` 构建三块板：
   - `Board 1`: **`CareCore-Hub`**（`85.0 × 60.0 mm`，65 颗器件，41 条网络）
   - `Board 2`: **`CareSentinel-Wet`**（`55.0 × 42.0 mm`，29 颗器件，19 条网络）
   - `Board 3`: **`CarePager-Mate`**（`60.0 × 55.0 mm`，44 颗器件，32 条网络）
3. 调用 `eda.dmt_Panel.createPanel()`（等待 `1500ms` 落地后 `openDocument(panelUuid)` 并调用 `eda.dmt_Panel.modifyPanelName(panelUuid, "CareCore-Overlay")`），创建 **`85.0 × 60.0 mm` 的 `CareCore-Overlay` 面板文档**，绘制面板外框、4×M3 对位孔标记以及 `ACK（一键消警） / SOS / STATUS / POWER / WATER` 五大老人友好中文开窗/功能标识图元并保存。

---

### S2：三板分区可视化原理图合成与原生 `SCH_Drc` 闭环

1. 对三块板各自的原理图页，通过 `eda.lib_Device.getByLcscIds(lcscId)` 精确解析 `CATALOG` 中已对账的立创 C 编号（严禁使用模糊 `search()[0]`！），并为每颗器件写入确定性 `Designator` 与 `UniqueId`。
2. **高可读性分区原理图排版**（结合 `eda_adapter/sch_layout.py`）：
   - 按电路功能分区（如 `POWER & ZERO-RESET UPS`、`ESP32-WROOM & BOOT/UART`、`DUAL-RANGE CT & 4-STATE EOLR AFE`、`I2C ENV & WET SENSORS`、`RS-485 & LOW-SIDE ACTUATORS`）分块排布符号，留足引脚外延走线通道，**严禁器件符号重叠、严禁斜线、严禁导线横穿器件本体**；可用原理图矩形框/文本标注各功能分区标题，使导出的 `schematic.png` 具备真正的工程图纸美感与可读性。
3. **引脚级精确连线与悬空脚 `NoConnect` 显式标记**：
   - 运行时通过 `eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(...)` 获取真实引脚坐标，创建正交外延短线并挂载 `Ground / Power` 电源符号（`createNetFlag`）与双向网络端口（`createNetPort`）。
   - 对未入网的芯片空脚（如 `TP4056` 的 `6/7` 脚、`ME6211` 的 `4=NC` 脚、`SHT30` 的未用脚、`ESP32` 未分配的空余 GPIO 脚）显式设置 `setState_NoConnected(true)`，对已入网引脚确保 `setState_NoConnected(false)`。
4. 每张原理图执行 `sch_Document.save()` -> `waitForAllDocsConsistent` -> `waitForPersistReady`，并运行 `eda.sch_Drc.check(true, false, true)` 记录真实原理图 DRC 结果（要求通过且零未连接错误）。

---

### S3：三板 PCB 同步、真实焊盘防碰撞摆件、`FreeRouting 2.6.0` `DSN->SES` 闭环自动布线与双面铺铜

对三块板的每张 PCB 文档依次执行：
1. **原理图导入与网表一致性硬核验**：
   - 打开目标板 PCB 文档，调用 `eda.pcb_Document.importChanges(board.schematic.uuid, true)`，执行 `checkNetlistParity()` 逐焊盘核验全部 `65 / 29 / 44` 颗器件与 `BoardIR.nets` 100% 一致（0 漏件、0 错网）。
2. **板框、M3 安装孔、天线净空区、丝印测试点与真实封装摆件**：
   - 在第一象限 `[0, widthMil] × [0, heightMil]` 绘制闭合 `BOARD_OUTLINE`；
   - 放置四角 `4 × M3` 非金属化机械安装孔（`MH1..MH4`，孔径 `3.2 mm`）；
   - 在 `ESP32-WROOM` 天线区域创建顶层/底层禁布禁铺铜净空区（`RF_ANTENNA_KEEP_OUT`，确保除该 `ESP32` 模组外无任何其他焊盘、走线或铜皮侵入）；
   - 应用 `eda_adapter/pcb_placer.py` 的约束退火坐标（`MM_TO_MIL`），并读取嘉立创EDA 导入后的**真实器件焊盘/外框坐标**做二次防碰撞微调校验，确保真实 PCB 画布上 0 器件重叠、0 越出第一象限板框、边缘连接器贴边朝外、去耦电容紧贴芯片供电脚；
   - 在丝印层添加板名版本号（如 `CareCore-Hub v2.0`）及关键万用表首调测试点丝印标识（`TP_CORE_3V3 3.3V`、`TP_CORE_VREF 1.32V` 等）。
3. **内存级免弹窗 `DSN -> FreeRouting 2.6.0 -> SES` 闭环自动布线**：
   - 通过 Bridge 在内存中调用 `eda.pcb_ManufactureData.getDsnFile(boardName)` 转 Base64/文本取回 Specctra `.dsn`，落盘至 `D:\Wish2Care_Toolchains\tmp\<boardName>.dsn`（同时归档一份至证据目录）；
   - 调用已落盘 D 盘的 `D:\Wish2Care_Toolchains\freerouting\freerouting-cli.exe -de <boardName>.dsn -do <boardName>.ses` 执行无头全局拓扑自动布线；
   - 将生成的 `.ses` 文本在 Bridge 侧构造 `new File([sesText], boardName + '.ses', { type: 'text/plain' })`，调用 `await eda.pcb_Document.importAutoRouteSesFile(sesFile)` 免弹窗回导至当前激活 PCB！
   - 回导后检查剩余飞线（`getRatlines`）与电源线宽（`VBUS / VBUS_PROT / VBAT / VSYS / 3V3` 干线加粗或铺铜承载）：若回导后仍有极个别残余飞线，可调用 `eda.pcb_Document.startAutoRouting({layers:[1,2], existingPrimitiveMode:'keep', ...})` 补齐最后飞线，确保**剩余未布通飞线数为 `0`**！
4. **双面 `GND` 铺铜与原生 `PCB_Drc` 终检**：
   - 在顶层（`EPCB_LayerId.TOP`）与底层（`EPCB_LayerId.BOTTOM`）创建 `GND` 网络铺铜（`pcb_PrimitivePour`，避开 `RF_ANTENNA_KEEP_OUT` 天线净空区），触发画布重算并 `pcb_Document.save()`；
   - 调用 `await eda.pcb_Drc.check(true, false, true)`（若支持 `checkDetailed` 一并采集明细），**三块板均必须达成 `pcbDrc === true`（0 DRC 错误、0 剩余飞线）**！

---

### S4：制造文件全套导出、Staging `.eprj3` 落盘校验与真实 `.epcb2` 反向跨界静默缺陷审计

1. **三板一面板全套视觉与制造交付物导出**（存入 `artifacts/eda_boundary_probe/030-m6-m7-live-easyeda-closure/boards/<board_or_panel>/`）：
   - 每块板导出：`schematic.png`（宽度 $\ge 1600\text{ px}$ 清晰渲染图）、`pcb.png`（`zoomToBoardOutline / zoomToAllPrimitives` 全局清晰渲染图）、`gerber.zip`、`bom.csv`、`pick-and-place.csv`、`<board>.dsn`、`<board>.ses` 及 `drc-and-routing-summary.json`（含器件数、网络数、走线段数、过孔数、铺铜数、飞线数=`0`、`schDrc`、`pcbDrc`）；
   - 面板 `CareCore-Overlay` 导出：`panel.png` 清晰渲染图与面板图元清单。
2. **Staging `.eprj3` 工程源码树落盘与 CLI 格式校验**：
   - 将该 3 板 1 面板工程导出/保存至 `designs/staging/care_mesh_pro_v2/`（包含 `.eprj3` 及解包/持久化的 `sch/`、`pcb/*.epcb2`、`panel/*.epan2`）；
   - 调用 `E:\lceda-pro\lceda-pro.exe` 的 `format validate` 校验落盘工程，**同时检查外层 `ok === true` 与 `value.ok === true`**。
3. **固件 1 字符极性对齐 + 真实 `.epcb2` 跨界 `Silent-Bug Hunter` 实证闭环**：
   - 将 `wish2care/firmware_gen.py:327` 中 `CareSentinel-Wet` 的 `!bathroom.mmwave_power_gate` 修正为正逻辑 `bathroom.mmwave_power_gate`（对齐 `care_mesh_pro.py:167` 的低边 NMOS `nmos_ao3400a`），重新生成并编译三板 `PlatformIO` 固件（构建输出指向 `D:\Wish2Care_Toolchains\pio-build-030`，仓库不留 `.pio`）；
   - 对 **`designs/staging/care_mesh_pro_v2/pcb/` 下由嘉立创EDA 真实导出的三份 `.epcb2` 物理文件** + `firmware/care_mesh_pro/` 三板固件，逐一运行 `python -m wish2care.cli audit-project`，实测验证 **真实 `.epcb2` 解析成功且 `SBH-001 ~ SBH-010` 全部 `0` 违规**！

---

### S5：升级多板交互工程工作台（`wish2care/workbench.py`）与 CLI 统一入口（`E7` 收官）

1. 升级 `wish2care/workbench.py`（`python -m wish2care.cli build-workbench --output artifacts/eda_boundary_probe/030-m6-m7-live-easyeda-closure/workbench.html`），打造无外部 CDN 依赖、单文件离线可交互的 **CareMesh Pro 工程评审与首调驾驶舱**：
   - **三板一面板总览与万用表首调导航**：展示三板真实尺寸、器件布局 SVG 交互图与全部测试点合格电压窗口；
   - **多物理仿真与帕累托看板**：内嵌 `ngspice 47` 实测 `UPS` 零复位掉电保持、`SCT-013` 双量程波形、四态 `EOLR` 电压阶梯与 `Pareto` 架构选型对比；
   - **形式化求解与立创 SMT 经济学面板**：展示三板 `Z3` `ESP32-WROOM` 引脚分配矩阵、`89.86%` 基础库占比与跨板共享扩展库节省换料费明细；
   - **五幕混合信号回放剧场（`run_theater()`）与实板 `.epcb2` `Silent-Bug Hunter` 零违规审计证书**。
2. 在 `wish2care/cli.py` 中暴露清晰的子命令（如 `verify-circuits`、`run-theater`、`build-family-eda`），并为 `family_builder` 的离线契约装配、`.epcb2` 实板反向审计及升级版 `workbench.html` 补充单元测试（确保全仓 `pytest` 本地与远端 Ubuntu CI 全绿；仅实机 GUI Bridge 调用按环境隔离，绝不破坏 Linux 无头 CI）。

---

## 4. 030 提审交付物与终局视觉门禁清单

完成后请提交 `docs/handoffs/030-m6-m7-live-easyeda-multiboard-review.md`（状态设为 `review`），确保以下证据齐备：

1. `designs/staging/care_mesh_pro_v2/`：完整的三板一面板 Staging 工程文件树（通过 `lceda-pro.exe format validate` 外层 `ok` + `value.ok` 双校验），且 `designs/care_node_mini/` 零改动。
2. `artifacts/eda_boundary_probe/030-m6-m7-live-easyeda-closure/`：
   - `boards/CareCore-Hub/{schematic.png, pcb.png, gerber.zip, bom.csv, pick-and-place.csv, CareCore-Hub.dsn, CareCore-Hub.ses, summary.json}`
   - `boards/CareSentinel-Wet/{schematic.png, pcb.png, gerber.zip, bom.csv, pick-and-place.csv, CareSentinel-Wet.dsn, CareSentinel-Wet.ses, summary.json}`
   - `boards/CarePager-Mate/{schematic.png, pcb.png, gerber.zip, bom.csv, pick-and-place.csv, CarePager-Mate.dsn, CarePager-Mate.ses, summary.json}`
   - `boards/CareCore-Overlay/{panel.png, summary.json}`
   - `live-epcb2-sbh-audit.json`（针对三份真实导出 `.epcb2` + 三板 ESP32 固件的 `Silent-Bug Hunter` 零违规实测报告）
   - `format-validate.json`、`pio-esp32-binaries-report.json`、`theater-trace.json`、`workbench.html` 及 `sha256-manifest.json`。
3. 本机 `pytest` 全绿、零 C 盘污染（`C:\Users\17746\.platformio == False`）、单提交推送且远端 GitHub Actions CI 绿灯（`✓`）。随后由 Gemini 4 逐张开图执行硬件视觉终审与用户晋升签收！
