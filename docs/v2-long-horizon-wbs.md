# Wish2Care 2.0（守望灯塔 · CareMesh Pro）长程工程任务总表
## —— 10 大史诗模块（Epics）× 8 大交接批次（Waves）× 48 项原子任务（WBS & DAG 执行手册）

> [!IMPORTANT]
> **治理与执行准则（遵循 `E:\Wish2Care\AGENTS.md` 双模型制衡纪律）**
> - **Gemini 4（全局架构师 & 独立审计官）**：负责按本总表逐批次（`Wave 0` $\rightarrow$ `Wave 7`）签发 `docs/handoffs/021..028-*.md` 工程指令单，并在每一批次提交后执行独立物理仿真核验、`.epcb2` 二进制网表核对、视觉渲染审查与 `git` 记录审计。
> - **GPT / Codex（工程实现与 EDA 执行官）**：严格按每项原子任务的「文件契约、API 签名、电路参数与量化 DoD」完成代码编写、外部工具调用与嘉立创EDA `4.1.126` 临时工程构建，**严禁在未通过人工门禁（Human Gate）前覆盖正式工程目录**。
> - **配套总体技术规范**：电路方程、36 颗离线库实核器件引脚映射及 10 条静默缺陷规则详见 `docs/v2-master-blueprint.md` 与 `docs/architecture.md`。

---

## 一、外部工业级开发工具链底座契约（全工具链开放 + `D:\Wish2Care_Toolchains` 零 C 盘占用铁律）

> [!IMPORTANT]
> **磁盘落盘硬约束（用户已拍板：`C:` 盘仅余 `38.16 GB`，`D:` 盘空闲 `155.58 GB`）**
> 本机所有新增外部工具二进制、Python 虚拟环境、`pip` 轮子缓存、`PlatformIO` 乐鑫交叉编译工具链（约 `1.5 GB`）及临时解压编译目录，**一律落盘于 `D:\Wish2Care_Toolchains\`（支持环境变量 `WISH2CARE_TOOLCHAIN_ROOT` 覆盖，备选 `E:\Wish2Care_Toolchains\`），严禁写入 `C:\Users\...` 或 `C:\Program Files`**：
> - Python 虚拟环境：`D:\Wish2Care_Toolchains\venv`
> - Pip 缓存：`PIP_CACHE_DIR=D:\Wish2Care_Toolchains\pip-cache`
> - PlatformIO 核心与工具链目录：`PLATFORMIO_CORE_DIR=D:\Wish2Care_Toolchains\platformio`
> - `ngspice` 免安装版目录：`D:\Wish2Care_Toolchains\ngspice`
> - `FreeRouting` 无头布线器目录：`D:\Wish2Care_Toolchains\freerouting\freerouting-cli.jar`
> - 构建与仿真临时目录：`TEMP / TMP = D:\Wish2Care_Toolchains\tmp`

本长程计划引入以下 6 类工业级开源硬件综合、电路物理仿真、拓扑自动布线与嵌入式交叉编译工具，彻底取代手写启发式拼模板：

| 工具组件 | 版本 / 运行形态 | Windows 本机就绪状态与 `D:` 盘落盘命令 | Ubuntu GitHub CI 安装命令 | 消费它的下游任务 |
|---|---|---|---|---|
| **1. `MinGW-W64 GCC`** | `15.2.0` (`x86_64-ucrt`) | **本机已就绪**：`C:\MinGW\bin\gcc.exe`（已实测 `-std=c99 -O2 -Werror` 编译运行通过） | Runner 内置 `gcc` | `T-002, T-004, T-040..T-043, T-045` |
| **2. `OpenJDK 17` + `FreeRouting` CLI** | `JDK 17.0.19` + `freerouting-2.x-cli.jar` | **本机已装 JDK 17**；下载官方无头 `freerouting.jar` 固定至 `D:\Wish2Care_Toolchains\freerouting\freerouting-cli.jar`（校验 SHA256，运行附带 `-Djava.io.tmpdir=D:\Wish2Care_Toolchains\tmp`） | `actions/setup-java@v4` (`temurin` `17`) + 缓存 `freerouting.jar` | `T-003, T-019, T-021, T-024..T-026` |
| **3. `Z3` 定理证明器** | `z3-solver >= 4.13` | 装入 `D:\Wish2Care_Toolchains\venv`（`PIP_CACHE_DIR=D:\Wish2Care_Toolchains\pip-cache`） | `python -m pip install z3-solver` | `T-002, T-012, T-013, T-015` |
| **4. `Shapely` + `NetworkX` + `SciPy`** | CSG 几何/图论/信号包 | 装入 `D:\Wish2Care_Toolchains\venv`：`pip install shapely networkx scipy PyYAML pytest` | 同左 | `T-002, T-016, T-017, T-021` |
| **5. `ngspice` 电路仿真器** | `ngspice >= 42` (`ngspice_con.exe` / `ngspice -b`) | 解压官方 64 位免安装包至 `D:\Wish2Care_Toolchains\ngspice\Spice64\bin\ngspice_con.exe`（零注册表/零 C 盘写入） | `sudo apt-get update && sudo apt-get install -y ngspice` | `T-003, T-004, T-014, T-015, T-030, T-040..T-043` |
| **6. `PlatformIO Core`** | `platformio >= 6.1` (`espressif32`) | 装入 `D:\Wish2Care_Toolchains\venv` 并强制绑定 `PLATFORMIO_CORE_DIR=D:\Wish2Care_Toolchains\platformio` | `pip install platformio` + `actions/cache@v4` (`~/.platformio`) | `T-003, T-039, T-045` |

---

## 二、全局战役依赖拓扑图（Epic & Wave DAG）

```mermaid
flowchart TD
    subgraph W0["Wave 0 (Handoff 021): E0 CI修绿与六大工业工具链底座"]
        T001["T-001 修绿PyYAML裸依赖"] --> T002["T-002 Z3/Shapely/GCC工具链自检器"]
        T002 --> T003["T-003 ngspice/FreeRouting/PIO驱动封装"]
        T001 & T002 & T003 --> T004["T-004 GitHub Actions多物理CI门禁"]
    end

    subgraph W1["Wave 1 (Handoff 022): E1 36颗实核器件库与CircuitGraph IR"]
        T002 --> T005["T-005 36颗实核器件与电气热模型"]
        T005 --> T006["T-006 lceda-std.elib只读SQLite核验器"]
        T005 --> T007["T-007 多板CircuitGraph IR"]
        T006 & T007 --> T008["T-008 零复位UPS与高边门控子电路"]
        T006 & T007 --> T009["T-009 MCP6002双量程CT与四态EOLR子电路"]
        T006 & T007 --> T010["T-010 异构传感/RS485/适老声光子电路"]
    end

    subgraph W2["Wave 2 (Handoff 023): E2 Z3形式化架构师与ngspice闭环仿真"]
        T007 --> T011["T-011 多房间工况Wish DSL v2解析"]
        T008 & T009 & T010 & T011 --> T012["T-012 Z3多板拆分与引脚防冲突求解"]
        T012 --> T013["T-013 Z3立创SMT基础库换料费寻优"]
        T003 & T008 & T009 --> T014["T-014 IR->SPICE生成与ngspice仿真验证"]
        T013 & T014 --> T015["T-015 帕累托三方案量化架构报告"]
    end

    subgraph W3["Wave 3 (Handoff 024): E3 分区真连线/Shapely布局/FreeRouting/双面铺铜"]
        T008 & T009 & T010 --> T016["T-016 分区框+A*避障正交真连线原理图"]
        T007 --> T017["T-017 运行时Courtyard提取+Shapely退火布局"]
        T017 --> T018["T-018 M3孔/测试点/RF禁布区/网络类注入"]
        T003 & T018 --> T019["T-019 DSN->FreeRouting 45°布线->SES导回"]
        T019 --> T020["T-020 顶底双面GND铺铜与缝合过孔"]
        T020 --> T021["T-021 checkDetailed多轮闭环DRC自愈"]
        T016 & T021 --> T022["T-022 同工程3×Board+1×Panel编排器"]
        T022 --> T023["T-023 Gerber/CPL/3D STEP/外壳STL/SVG导出"]
    end

    subgraph W4["Wave 4 (Handoff 025): E4 CareMesh Pro三板一面板实机综合"]
        T015 & T022 --> T024["T-024 Board1 CareCore-Hub + Panel1实机落盘"]
        T015 & T022 --> T025["T-025 Board2 CareSentinel-Wet卫浴板实机落盘"]
        T015 & T022 --> T026["T-026 Board3 CarePager-Mate伴侣板实机落盘"]
        T024 & T025 & T026 --> T027["T-027 跨板RS485线束防呆镜像契约校验"]
    end

    subgraph W5["Wave 5 (Handoff 026): E5 静默缺陷猎手 + E6 三板固件与PIO实编译"]
        T005 --> T028["T-028 .esch2/.epcb2无损离线网表解析"]
        T007 --> T029["T-029 C固件外设契约AST静态提取"]
        T014 & T028 & T029 --> T030["T-030 SBH-001~005电气/ADC/压差规则"]
        T028 & T029 --> T031["T-031 SBH-006~010极性/续流/I2C/天线规则"]
        T030 & T031 --> T032["T-032 audit-project CLI与10大反例基准"]
        T012 --> T033["T-033 双目标care_hal硬件抽象层"]
        T033 --> T034["T-034 露点消歧/占用守恒/走廊动线引擎"]
        T033 --> T035["T-035 1kHz双量程CT RMS与峰值因数引擎"]
        T033 --> T036["T-036 四态EOLR/停电UPS卸载/适老声光PWM"]
        T034 & T035 & T036 --> T037["T-037 ESP-NOW+RS485双栈与ACK绿灯安抚"]
        T033 --> T038["T-038 I2C 9-Clock自愈/异构驱动族/上电BIST"]
        T003 & T027 & T032 & T037 & T038 --> T039["T-039 三板固件生成+PIO .elf/.bin+猎手全绿"]
    end

    subgraph W6["Wave 6 (Handoff 027): E7 .epcb2+ngspice+GCC混合信号五幕灾难剧场"]
        T014 & T028 & T039 --> T040["T-040 .epcb2驱动ngspice<->C99混合信号总线"]
        T040 --> T041["T-041 幕1&2: 洗澡消警/滑倒+停电逃生+ACK安抚"]
        T040 --> T042["T-042 幕3&4: 45W电热毯防干烧+EOLR断线报修"]
        T040 --> T043["T-043 幕5: 篡改阻值故障捕获+强电三重拦截"]
    end

    subgraph W7["Wave 7 (Handoff 028): E8 MorphECO异构替料 + E9 交互首调台与正式晋升"]
        T025 & T039 --> T044["T-044 MorphECO SHT30<->HDC1080局部重布零DRC"]
        T041 & T044 --> T045["T-045 异构换芯驱动重写与五幕100%行为等价证明"]
        T015 & T023 & T041 & T042 & T043 & T045 --> T046["T-046 单文件HTML工程评审与毫米级万用表首调台"]
        T004 & T045 & T046 --> T047["T-047 CPA真模型基准与acceptance v2账本"]
        T023 & T046 & T047 --> T048["T-048 Human Gate正式CareMesh-Pro归档与赛事收官"]
    end
```

---

## 三、48 项原子工程任务全景索引总表（Master WBS Ledger）

| ID | Epic | 交接批次 | 原子任务名称 | 前置依赖 (`Predecessors`) | 核心外部工具 / EDA API | $1+1>2$ 跨模块协同链路 | 状态 |
|---|---|---|---|---|---|---|---|
| `T-001` | `E0` | `Wave 0 (021)` | 消除 `test_acceptance.py` 裸 `PyYAML` 依赖并完善 `pyproject.toml` 包配置 | `NONE` | `Python stdlib` / `setuptools` | 解锁本机与 GitHub CI 零外部崩溃基线 | `PENDING` |
| `T-002` | `E0` | `Wave 0 (021)` | 构建 `wish2care doctor-toolchain` 六大工业工具链探测与版本契约器 | `T-001` | `z3-solver`, `shapely`, `networkx`, `scipy`, `GCC 15.2`, `JDK 17` | 统一本机与云端 CI 的形式化/几何/C 编译环境 | `PENDING` |
| `T-003` | `E0` | `Wave 0 (021)` | 封装 `ngspice` 批处理执行器、`FreeRouting` CLI 调用器与 `PlatformIO` 构建器 | `T-002` | `ngspice -b`, `java -jar freerouting.jar`, `pio run` | 打通 SPICE 物理仿真、拓扑布线与真实 ESP32 固件交叉编译三大外部引擎 | `PENDING` |
| `T-004` | `E0` | `Wave 0 (021)` | 升级 `.github/workflows/ci.yml` 为多物理全栈门禁并推绿 GitHub `main` | `T-001, T-002, T-003` | GitHub Actions `ubuntu-latest` (`apt ngspice` + `gcc` + `pytest`) | 每次提交自动运行 Python + SPICE + C99 孪生 + `.epcb2` 校验，彻底消除红叉 | `PENDING` |
| `T-005` | `E1` | `Wave 1 (022)` | 扩充 `wish2care/catalog.py` 至 36 颗实核元器件及电气/热/SPICE 元数据 | `T-002` | 36 颗立创 C 编号器件模型 | 同时供给 `Z3` 换料费寻优、`ngspice` 模型映射、EDA 建库与静默缺陷猎手 | `PENDING` |
| `T-006` | `E1` | `Wave 1 (022)` | 实现 `lceda-std.elib` SQLite 只读核验工具防止错号与二极管/MOS 引脚反接 | `T-005` | `sqlite3 (?mode=ro)` 直读 `353MB lceda-std.elib` | 锁定 `SS14 (2=A,1=K)`、`AO3401A`、`TP4056` 等精确引脚契约，杜绝硬件反接事故 | `PENDING` |
| `T-007` | `E1` | `Wave 1 (022)` | 设计多板参数化电路图中间表示 `CircuitGraph IR`（取代单板扁平列表） | `T-005` | `wish2care/ir.py` (`FamilyDesignIR`, `BoardIR`, `SubcircuitBlock`) | 同一份 IR 同时驱动原理图分区、SPICE 网表、PCB 功能岛布局与多板固件生成 | `PENDING` |
| `T-008` | `E1` | `Wave 1 (022)` | 编写子电路模板库 A：`<1µs` 零复位锂电 UPS、`VBUS_SENSE`、零漏电 `BAT_ADC` 与雷达高边电源门控 | `T-006, T-007` | `TP4056(C16581)`, `AO3401A(C15127)`, `SS14(C2480)`, `ME6211/TLV75733` | 电源入口兼任全屋停电传感器；门磁控制 `AO3401A` 砍掉卫浴雷达 95% 空闲功耗 | `PENDING` |
| `T-009` | `E1` | `Wave 1 (022)` | 编写子电路模板库 B：`MCP6002` `1.320V` 有源虚地双量程 CT 前端、四态 `EOLR`、模拟水浸与 `ALS-PT19` | `T-006, T-007` | `MCP6002(C7377)`, `PJ-327F(C128989)`, `10k/22k/3.3k`, `ALS-PT19(C146233)` | 100% 适配 ESP32 `ADC1` `[150..2450mV]` 线性窗，覆盖 `45W` 电热毯至 `3300W` 取暖器及防断线监督 | `PENDING` |
| `T-010` | `E1` | `Wave 1 (022)` | 编写子电路模板库 C：异构温湿度族、`SP3485` 灾备总线、`AO3400A` 适老声光震动驱动与调试烧录标配 | `T-006, T-007` | `SHT30/HDC1080/BME280`, `SP3485(C8963)`, `AO3400A(C20917)`, `TS-1187A` | 支撑 `MorphECO` 无痛换芯、听损双音 + 震动 + 绿灯呼吸安抚及实板烧录首调 | `PENDING` |
| `T-011` | `E2` | `Wave 2 (023)` | 升级中文自然语言与 `Wish DSL v2.0` 多房间/续航/电器功率/灾备语义编译器 | `T-007` | `wish2care/nl_parser.py` & `planner.py` (离线 + CPA 双模) | 将自然语言家庭痛点编译为 `Z3` 可求解的数学约束集，保留强电/摄像头硬拦截 | `PENDING` |
| `T-012` | `E2` | `Wave 2 (023)` | 实现 `Z3` 形式化多板拓扑拆分与 ESP32 全约束引脚分配求解器 | `T-002, T-008, T-009, T-010, T-011` | `z3.Optimize` / `z3.Solver` (`unsat_core`) | 形式化消解 `ADC1/ADC2`、启动绑带、`RTC_GPIO` 与封装边线飞线交叉，不可满足时自动拆分为多板 | `PENDING` |
| `T-013` | `E2` | `Wave 2 (023)` | 实现 `Z3` 跨三板嘉立创 SMT 基础库合并与扩展库换料费（¥20/种）全局寻优器 | `T-005, T-012` | `z3.Optimize` 整数线性规划 | 三板共享电源/阻容/MOS/运放，基础库占比 `>70%`，立省 `>¥280` SMT 换料开机费 | `PENDING` |
| `T-014` | `E2` | `Wave 2 (023)` | 实现 `CircuitGraph IR -> SPICE (.cir)` 转换与 `ngspice` 瞬态/Bode/蒙特卡洛物理验证器 | `T-003, T-008, T-009` | `ngspice` (`tran`, `ac`, Monte-Carlo sweep) | 实仿证明 UPS 断电 `3V3` 跌落 `<50mV`、CT 双量程零削顶、四态 `EOLR` 零重叠 | `PENDING` |
| `T-015` | `E2` | `Wave 2 (023)` | 实现物理第一性原理帕累托架构师（联立电池能量积分、结温 $\Delta T_J$、SMT 成本输出三套方案） | `T-013, T-014` | `wish2care/pareto.py` | 自动证明卫浴板用 `ME6211/XC6206` 续航从 `17.4 天` 跃升至 `632–913 天` | `PENDING` |
| `T-016` | `E3` | `Wave 3 (024)` | 实现带工程电压注释的功能分区框与 `Shapely/A*` 子电路内部正交真连线原理图引擎 | `T-007, T-008, T-009, T-010` | `SCH_PrimitiveRectangle`, `SCH_PrimitiveText`, `SCH_PrimitiveWire` | 彻底告别满屏孤立短飞线，达到人类资深硬件工程师绘制的分区可读原理图水准 | `PENDING` |
| `T-017` | `E3` | `Wave 3 (024)` | 实现运行时真实封装 Courtyard 几何提取与 `Shapely` 模拟退火功能岛自动布局器 | `T-002, T-007` | `Shapely STRtree/Polygon`, `PCB_PrimitiveComponent` | 接口自动贴边、去耦电容紧贴电源脚 `<4mm`、模拟 CT 前端远离 2.4GHz 射频天线 | `PENDING` |
| `T-018` | `E3` | `Wave 3 (024)` | 实现四角 `M3` 安装孔、带电压丝印测试点、顶底双层射频禁布区与 `POWER_MAIN` 网络类注入 | `T-017` | `PCB_PrimitivePad`, `PCB_PrimitiveString`, `PCB_PrimitiveRegion`, `PCB_Drc.createNetClass` | 防止覆铜和自动布线侵入 ESP32 天线净空区，并为实板首调提供精确万用表探针靶点 | `PENDING` |
| `T-019` | `E3` | `Wave 3 (024)` | 实现 `getDsnFile -> FreeRouting CLI (45° 推挤布线) -> importAutoRouteSesFile` 双擎布线管线 | `T-003, T-018` | `PCB_ManufactureData.getDsnFile`, `FreeRouting JAR`, `importAutoRouteSesFile` | 将嘉立创EDA 与工业级 Specctra 拓扑推挤布线器无缝打通，消灭增量飞线断连痛点 | `PENDING` |
| `T-020` | `E3` | `Wave 3 (024)` | 实现顶层/底层双面 `GND` 实心覆铜自动创建、热焊盘重建与缝合地过孔阵列 | `T-019` | `PCB_MathPolygon`, `PCB_PrimitivePour.create`, `rebuildAllCopperRegions`, `PCB_PrimitiveVia` | 提供低阻抗回流地平面与模拟前端屏蔽，消除 v0.3 用 `10mil` 细线走 `GND` 的工程硬伤 | `PENDING` |
| `T-021` | `E3` | `Wave 3 (024)` | 实现基于 `PCB_Drc.checkDetailed` 的多轮几何推挤/拆线重布/丝印避让/重铺铜 DRC 闭环自愈器 | `T-020` | `PCB_Drc.checkDetailed`, `beginCommandGroup / rollbackCommandGroup` | 确保复杂模拟+电源+多连接器双面板 100% 自动收敛至 `PCB_Drc == []` 零违例 | `PENDING` |
| `T-022` | `E3` | `Wave 3 (024)` | 实现单 `.eprj3` 三板（`DMT_Board`）与毫米级对齐适老前面板（`DMT_Panel / .epan2`）协同编排器 | `T-016, T-021` | `DMT_Board.createBoard/modifyBoardName`, `DMT_Panel`, `PNL_Primitive*` | 实现原理图 `.esch2` + PCB `.epcb2` + 适老触觉面板 `.epan2` 同工程毫米级孔位联动 | `PENDING` |
| `T-023` | `E3` | `Wave 3 (024)` | 实现全套量产制造与 3D 视觉资产导出器（Gerber/BOM/CPL/STEP/3D 外壳 STL/光追图/原理图 SVG） | `T-022` | `PCB_ManufactureData.getGerberFile/getPickAndPlaceFile/get3DFile/get3DShellFile`, `SCH_ManufactureData.getSvgFile` | 一键交付可直接投产嘉立创 PCB+SMT+3D 打印外壳的完整工业制造包 | `PENDING` |
| `T-024` | `E4` | `Wave 4 (025)` | 实机综合 `Board1: CareCore-Hub`（`85×60mm` 卧室中枢板 + `Panel1` 前面板）并零 DRC 落盘 | `T-015, T-022` | 嘉立创EDA `4.1.126` 实机会话 | 集成零复位 UPS、`MCP6002` 双量程 CT、四态 `EOLR`、`ALS-PT19`、夜灯与 `RS-485` | `PENDING` |
| `T-025` | `E4` | `Wave 4 (025)` | 实机综合 `Board2: CareSentinel-Wet`（`55×42mm` 卫浴微安级卫星板）并零 DRC 落盘 | `T-015, T-022` | 嘉立创EDA `4.1.126` 实机会话 | 集成 `SHT30` 露点、模拟水浸、门磁 `RTC` 唤醒与 `AO3401A` 雷达高边断电门控 | `PENDING` |
| `T-026` | `E4` | `Wave 4 (025)` | 实机综合 `Board3: CarePager-Mate`（`60×45mm` 照护者声光震动与 `ACK` 伴侣板）并零 DRC 落盘 | `T-015, T-022` | 嘉立创EDA `4.1.126` 实机会话 | 复用 `Board1` 零换料费 UPS，集成 `2.7kHz` 听损蜂鸣、震动驱动、`RS-485` 与实体 `ACK` 键 | `PENDING` |
| `T-027` | `E4` | `Wave 4 (025)` | 跨板有线 `RS-485` 连接器线序防呆镜像校验与系统级家庭布署接线图自动生成 | `T-024, T-025, T-026` | `wish2care/harness_verifier.py` | 保证 `Board1 <-> Board3` 有线灾备端口对插零短路、`120Ω` 终端与 `SRV05-4` 对称齐备 | `PENDING` |
| `T-028` | `E5` | `Wave 5 (026)` | 实现无需启动 GUI 的 `.esch2` / `.epcb2` 离线物理网表、焊盘坐标与阻容值无损解析器 | `T-005` | `wish2care/audit/epcb_parser.py` | 同时供给静默缺陷猎手、混合信号数字孪生与毫米级万用表首调台，在无 GUI 的 CI 中亦可全速运行 | `PENDING` |
| `T-029` | `E5` | `Wave 5 (026)` | 实现 C 固件外设调用契约静态提取器（解析 GPIO 方向/上下拉/极性、`LEDC`、`ADC1/2`、`I2C`、`Wi-Fi`） | `T-007` | `wish2care/audit/firmware_ast.py` | 提取固件对每个物理引脚的真实电气假设，与 `.epcb2` 物理网表逐脚对账 | `PENDING` |
| `T-030` | `E5` | `Wave 5 (026)` | 实现 `SBH-001 ~ SBH-005` 规则（直流推无源蜂鸣器、`ADC2`+Wi-Fi 死锁、`ngspice` `ADC1 >2.45V` 超限、锂电接高压差 LDO、`GPIO12` 绑带变砖） | `T-014, T-028, T-029` | `.epcb2` 网表 × `ngspice` 工作点 × C AST | 猎杀 5 类最隐蔽的模拟/电源/射频跨界硬件死穴 | `PENDING` |
| `T-031` | `E5` | `Wave 5 (026)` | 实现 `SBH-006 ~ SBH-010` 规则（`GPIO34-39` 无上拉悬空、高低有效极性反转、漏接/反接续流与肖特基、I2C 冲突/灌电流超限、天线净空与跨板短路） | `T-028, T-029` | `.epcb2` 几何多边形 × 物理网表 × C AST | 补齐接口、保护器件极性、总线驱动能力与射频净空审计闭环 | `PENDING` |
| `T-032` | `E5` | `Wave 5 (026)` | 开放独立 `wish2care audit-project` CLI 并构建 10 组真实硬件事故正反回归基准集 | `T-030, T-031` | `wish2care audit-project` | 既作内部生成的强制门禁，又能独立审计人类工程师绘制的外部 `.eprj3` 工程（含实抓 v0.3 遗留直流蜂鸣器 Bug！） | `PENDING` |
| `T-033` | `E6` | `Wave 5 (026)` | 构建零分叉双目标硬件抽象层 `care_hal`（ESP32 原生外设后端 + 主机 C99 混合信号电压流注入后端） | `T-012` | C99 `care_hal.h` (`esp32_hal.c` / `sim_hal.c`) | 保证跑在数字孪生里的每一行 C 业务状态机与烧进真实 ESP32 芯片的二进制源码 100% 同一份！ | `PENDING` |
| `T-034` | `E6` | `Wave 5 (026)` | 实现闭环 1 & 5 C99 引擎：露点斜率消警、水膜电导分级、门磁雷达高边供电控制、占用守恒晕厥锁定与跨板走廊动线守恒 | `T-033` | `care_bathroom_syncope.c`, `care_spatial_transit.c` | 实现零摄像头下的淋浴水浸零误报、浴室滑倒昏迷报警、过道跌倒推理与 95% 雷达省电 | `PENDING` |
| `T-035` | `E6` | `Wave 5 (026)` | 实现闭环 2 C99 引擎：`1kHz` 双量程 `CT_HI / CT_LO` 采样、真有效值 $I_{\text{RMS}}$、峰值因数 $\text{CF}$ 阻性辨识与离家/空置防干烧 | `T-033` | `care_ct_appliance.c` | 零强电接触抓出 `45W` 电热毯/`150W` 中药壶/`2200W` 取暖器忘关，并以峰值因数彻底过滤电视/充电器误报 | `PENDING` |
| `T-036` | `E6` | `Wave 5 (026)` | 实现闭环 3 & 4 C99 引擎：四态 `EOLR` 迟滞窗口判决、`VBUS` 停电卸载 + 暗夜应急灯、$\gamma=2.2$ 缓亮与 `2.0–2.7kHz` 听损扫频 PWM | `T-033` | `care_eolr_safety.c`, `care_ups_blackout.c`, `care_elder_ux.c` | 实现消防主机级防断线自检、停电黑夜秒亮逃生导向灯与适老听损高穿透告警 | `PENDING` |
| `T-037` | `E6` | `Wave 5 (026)` | 实现跨板脱网 `ESP-NOW` + `SP3485` `RS-485` 双通道容灾协议、NVS 黑匣子与 `CarePager ACK` 翡翠绿呼吸安抚闭环 | `T-034, T-035, T-036` | `care_mesh_link.c` (`CRC-16`, anti-replay, NVS ring) | 路由器断电瘫痪照样穿墙/有线双路送达告警，家属一键 `ACK` 点亮老人端绿灯呼吸安抚 | `PENDING` |
| `T-038` | `E6` | `Wave 5 (026)` | 实现 I2C `CRC-8` + `9-Clock` 抗静电锁死自愈总线、异构传感驱动族（`SHT30/HDC1080/BME280`）与上电 `BIST` 自检 | `T-033` | `care_i2c_heal.c`, `care_env_drivers.c`, `care_bist.c` | 消除无人值守 I2C 挂死隐患，并为 `MorphECO` 热迁移与实板上电自检打下驱动底座 | `PENDING` |
| `T-039` | `E6` | `Wave 5 (026)` | 升级三板固件生成器、跑通 **`PlatformIO` 真实 ESP32 `.elf/.bin` 交叉编译** 并通过 `audit-project` 10 项全绿门禁 | `T-003, T-027, T-032, T-037, T-038` | `pio run -e care_core_hub -e care_sentinel_wet -e care_pager_mate` | 证明 AI 生成的三板完整固件 100% 通过乐鑫官方工具链编译链接且零跨界硬件静默缺陷！ | `PENDING` |
| `T-040` | `E7` | `Wave 6 (027)` | 构建 `.epcb2` 物理网表驱动的 `ngspice <-> GCC 15.2` 三节点混合信号协同仿真器 | `T-014, T-028, T-039` | `sim/mixed_signal_runner.py` + `sim/cluster_harness.c` | `.epcb2` 上任意电阻阻值或焊盘网络变化直接改变 `ngspice` 节点电压并流入编译后的真实 C 固件！ | `PENDING` |
| `T-041` | `E7` | `Wave 6 (027)` | 实现并跑通第一、二幕混合信号灾难剧本（淋浴蒸汽 vs 爆管；浴室滑倒 + 台风停电 UPS 切换 + `ESP-NOW` + 家属 `ACK` 绿灯安抚） | `T-040` | `tests/test_disaster_theater_act1_act2.py` | 端到端闭环验证闭环 1、3、4、5 的跨板物理涌现行为与毫秒级时序 | `PENDING` |
| `T-042` | `E7` | `Wave 6 (027)` | 实现并跑通第三、四幕混合信号灾难剧本（`45W` 电热毯/`1800W` 水壶离家忘关 vs 电视免误报；`EOLR` 断线 `2.269V` 报修 vs `0.600V` 呼救） | `T-040` | `tests/test_disaster_theater_act3_act4.py` | 端到端闭环验证 `MCP6002` `7.67×` 微功率放大通道、峰值因数谐波辨识与四态防断线监督 | `PENDING` |
| `T-043` | `E7` | `Wave 6 (027)` | 实现并跑通第五幕故障注入与高危越权拦截剧本（篡改分压电阻触发软硬失配报警 + 220V/燃气/门锁/摄像头三重硬阻断） | `T-040` | `tests/test_disaster_theater_act5.py` | 证明混合信号孪生能抓出真板焊错电阻的物理事故，且安全护栏坚不可摧 | `PENDING` |
| `T-044` | `E8` | `Wave 7 (028)` | 实现 `MorphECO` 异构缺货热迁移引擎（`Board2` `SHT30 DFN-8 0x44` $\leftrightarrow$ `HDC1080 PWSON-6 0x40`，`lockedDelta == 0`，`PCB_Drc == []`） | `T-025, T-039` | `eda_adapter/morph_eco.py` | 在嘉立创EDA `4.1.126` 实机完成跨封装、跨引脚数、跨协议的无损外科手术改板 | `PENDING` |
| `T-045` | `E8` | `Wave 7 (028)` | 实现 `MorphECO` 固件驱动自动切换、`PlatformIO` 重编译与五幕灾难剧场 **100% 行为等价性数学证明** | `T-041, T-044` | `tests/test_morph_eco_equivalence.py` | 证明缺货换芯前后，三板系统的报警判据与跨节点输出序列 100% 等价 | `PENDING` |
| `T-046` | `E9` | `Wave 7 (028)` | 生成单文件交互式工程评审与毫米级 `(x_mm, y_mm)` 实板万用表首调排障工作台 `engineering-workbench.html` | `T-015, T-023, T-041, T-042, T-043, T-045` | `wish2care/workbench.py` | 一屏集成三板 SVG/3D 视图、帕累托曲线、SMT 换料费账单、`ngspice` 波形、五幕回放与实板探针导航 | `PENDING` |
| `T-047` | `E9` | `Wave 7 (028)` | 跑通本地 OpenAI-Compatible 网关 (`deepseek-v4-1-flash-1017` / `gpt-6.2-astra`) 中文长愿望到三板家族全链路实测基准并升级 `acceptance.yaml` v2.0 | `T-004, T-045, T-046` | 本地 `.env.local` OpenAI-Compatible 网关（零密钥入库） | 验证真实国产大模型驱动全套工业求解/SPICE/EDA 流水线的确定性与安全性 | `PENDING` |
| `T-048` | `E9` | `Wave 7 (028)` | Human Gate 审批后正式晋升 `designs/care_mesh_pro/CareMesh-Pro.eprj3`、归档量产制造包并升级旗舰 `README.md` 与竞赛提案 | `T-023, T-046, T-047` | `tools/release/promote_formal_design.py` + `format validate` | 完成 `#嘉立创EDA AI生态热身赛` AI Agent 赛道工业级标杆交付 | `PENDING` |

---

## 四、48 项原子工程任务逐项深度规格卡（Detailed Engineering Cards）

### Epic E0：CI 修绿与六大外部工业工具链底座（`Wave 0 / Handoff 021`）

#### `T-001` — 消除 `test_acceptance.py` 裸 `PyYAML` 依赖并完善 `pyproject.toml` 包发现
- **前置依赖 (`Predecessors`)**：`NONE` ｜ **下游解锁**：`T-002, T-004`
- **$1+1>2$ 协同点**：既保留 `PyYAML` 作为开发依赖，又为 `acceptance.yaml` 提供标准库零依赖回退解析，确保无论裸 Python 环境还是完整 CI 环境均永不因缺单个解析包崩溃。
- **目标文件与契约**：
  - `tests/test_acceptance.py`：封装 `_load_acceptance_yaml(path: Path) -> dict`（优先 `yaml.safe_load`，若 `ImportError` 则使用内置确定性缩进/JSON-subset 解析器或将 `acceptance.yaml` 规范为合法 JSON-compatible YAML 语法——注：**所有合法 JSON 同时是 100% 标准 YAML 1.2 子集**，或提供 30 行标准库键值列表解析器同时兼容现有缩进格式！）。
  - `pyproject.toml`：`[tool.setuptools.packages.find]` 更新为 `include = ["wish2care*", "eda_adapter*"]`，更新 `version = "2.0.0-alpha.1"`。
- **量化 DoD 与验收命令**：在卸载或屏蔽 `yaml` 模块（`python -c "import sys; sys.modules['yaml']=None; import unittest; ..."`）及正常环境下运行 `python -m pytest -q`，现有 `46/46` 测试 100% 通过。

#### `T-002` — 构建 `wish2care doctor-toolchain` 六大工业工具链探测与版本契约器
- **前置依赖 (`Predecessors`)**：`T-001` ｜ **下游解锁**：`T-003, T-004, T-005, T-012, T-017`
- **$1+1>2$ 协同点**：统一探测并锁定 `Python 3.12`、`z3-solver`、`shapely`、`networkx`、`scipy`、`MinGW-W64 GCC 15.2`（`C:\MinGW\bin\gcc.exe` / Linux `gcc`）、`JDK 17`（`java -version`）及嘉立创EDA `4.1.126` CLI/离线库路径，输出机器可读的健康清单 JSON。
- **目标文件与契约**：
  - 新增 `wish2care/toolchain.py`：`probe_toolchain() -> ToolchainReport`；
  - `wish2care/cli.py`：新增子命令 `wish2care doctor-toolchain --json --strict`；
  - `pyproject.toml`：`dependencies` / `[project.optional-dependencies]` 明确声明 `z3-solver>=4.13`, `shapely>=2.0`, `networkx>=3.2`, `scipy>=1.12`。
- **量化 DoD 与验收命令**：本机执行 `pip install -e ".[dev]"` 后运行 `python -m wish2care.cli doctor-toolchain --strict`，返回退出码 `0`，且 `z3`、`shapely`、`gcc`、`java` 探测状态均为 `ready`。

#### `T-003` — 封装 `ngspice` 批处理执行器、`FreeRouting` CLI 调用器与 `PlatformIO` 构建器
- **前置依赖 (`Predecessors`)**：`T-002` ｜ **下游解锁**：`T-004, T-014, T-019, T-039`
- **$1+1>2$ 协同点**：把三大异构外部二进制工具（模拟电路 SPICE 内核、Java Specctra 拓扑自动布线器、乐鑫 Xtensa/RISC-V 固件交叉编译器）全部封装为带超时保护、确定性日志落盘与 SHA256 校验的 Python 标准调用接口。
- **目标文件与契约**：
  - 新增 `tools/bootstrap_external_tools.py`：自动检测/安装或校验 `ngspice`（`ngspice_con.exe` / `ngspice`）、下载并校验固定版本 `freerouting-cli.jar` 至 `tools/vendor/freerouting/`（gitignored 二进制，保留版本与 SHA256 清单文件 `tools/vendor/manifest.json`）、检测 `pio` CLI；
  - 新增 `wish2care/runners/ngspice_runner.py`：`run_ngspice_batch(cir_text: str, timeout_s: float = 30.0) -> SpiceRawResult`（运行 `ngspice -b` 并解析 `.print` / `.wrdata` 表格数据）；
  - 新增 `eda_adapter/freerouting_runner.py`：`run_freerouting_dsn_to_ses(dsn_path: Path, ses_path: Path, max_passes: int = 30) -> FreeRoutingReport`；
  - 新增 `wish2care/runners/pio_runner.py`：`compile_esp32_firmware(project_dir: Path) -> PioBuildReport`。
- **量化 DoD 与验收命令**：编写 `tests/test_external_runners.py`：① 用 `ngspice` 实跑一个 RC 低通滤波器 `.cir` 断言 `338.6Hz` `-3dB` 幅度误差 `< 0.1dB`；② 验证 `java -jar freerouting-cli.jar --help` / 最小 `.dsn` 跑通；③ 验证 `gcc` C99 测试编译通过。

#### `T-004` — 升级 `.github/workflows/ci.yml` 为多物理全栈门禁并推绿 GitHub `main`
- **前置依赖 (`Predecessors`)**：`T-001, T-002, T-003` ｜ **下游解锁**：`T-047`
- **$1+1>2$ 协同点**：第一时间修复用户在 GitHub Commits 页面看到的红叉 `✕ 0 / 1`，并将 CI 一步到位升级为包含 `apt-get install -y ngspice build-essential`、`pip install -e ".[dev]"`、`pytest`、`ngspice` 电路冒烟仿真及 `.epcb2` 归档完整性门禁的工业级流水线。
- **目标文件与契约**：`.github/workflows/ci.yml`。
- **量化 DoD 与验收命令**：推送至 `origin/main` 后，通过 `gh run list --repo 1774630667qq-alt/Wish2Care --limit 1` 与 `gh run watch` 验证 GitHub Actions 状态变为 **`✓ 1 / 1` 绿灯**！

---

### Epic E1：36 颗实核元器件物理库与多板 `CircuitGraph IR`（`Wave 1 / Handoff 022`）

#### `T-005` — 扩充 `wish2care/catalog.py` 至 36 颗实核元器件及电气/热/SPICE 元数据
- **前置依赖 (`Predecessors`)**：`T-002` ｜ **下游解锁**：`T-006, T-007, T-013, T-028`
- **$1+1>2$ 协同点**：每颗器件不仅存 `lcsc_id` 和价格，还结构化存储 **`jlcpcb_class`（`Basic Part` / `Extended Part`）、静态电流 `iq_ua`、压差 `v_dropout_mv`、热阻 `r_theta_ja`、引脚极性表 `pin_roles`、`requires_ac_pwm`、I2C 地址与 SPICE 子模型映射**，一次建模同时服务 5 大下游引擎。
- **目标文件与契约**：`wish2care/catalog.py`（完整录入总体技术规范书第三章全部 36 类 `lceda-std.elib` 实核元器件，向下兼容 v0.3 原有键别名）。
- **量化 DoD 与验收命令**：`pytest tests/test_catalog.py` 验证全部生产可用器件 `lcsc_id` 非空、`Basic Part` 占比 `>= 70%`、无重复冲突属性。

#### `T-006` — 实现 `lceda-std.elib` SQLite 只读核验工具防止错号与二极管/MOS 引脚反接
- **前置依赖 (`Predecessors`)**：`T-005` ｜ **下游解锁**：`T-008, T-009, T-010`
- **$1+1>2$ 协同点**：直接以 `?mode=ro` 只读打开 `E:\lceda-pro\resources\app\assets\db\lceda-std.elib`，自动比对 `catalog.py` 中每一颗器件的 `Supplier Part`、`JLCPCB Part Class` 及 `components.dataStr` 中的 `PIN NUMBER / NAME`（如强制断言 `SS14 C2480` 的 `2=A, 1=K`、`AO3401A C15127` 的 `1=G, 2=S, 3=D`、`TP4056 C16581` 的 `1..9` 引脚名完全吻合）。
- **目标文件与契约**：新增 `tools/eda_boundary/verify_elib_catalog.py` 及离线快照夹具 `tests/fixtures/elib_verified_snapshot.json`（供无本地 EDA 客户端的 Ubuntu CI 对账）。
- **量化 DoD 与验收命令**：本机运行 `python tools/eda_boundary/verify_elib_catalog.py --strict` 输出 `36/36 verified, 0 pin mismatches`，并在 CI 离线对账快照通过。

#### `T-007` — 设计多板参数化电路图中间表示 `CircuitGraph IR`
- **前置依赖 (`Predecessors`)**：`T-005` ｜ **下游解锁**：`T-008..T-011, T-016, T-017, T-029`
- **$1+1>2$ 协同点**：以强类型图结构统一表达**家族（`FamilyDesignIR`）$\rightarrow$ 单板（`BoardIR`）/ 面板（`PanelIR`）$\rightarrow$ 功能分区子电路块（`FunctionalZoneIR`）$\rightarrow$ 器件实例/网络属性（`NetClass`, `AnalogWindowSpec`, `TestPointSpec`, `MechanicalHoleSpec`, `KeepoutSpec`）**，消除原理图、SPICE、PCB 和固件之间的信息割裂。
- **目标文件与契约**：新增 `wish2care/ir.py`（提供无损 JSON 序列化 `to_dict() / from_dict()` 及拓扑不变式自检 `validate_ir()`）。
- **量化 DoD 与验收命令**：`pytest tests/test_ir.py` 覆盖多板序列化往返一致性、跨板线束端口引用完整性与非法引脚号拦截。

#### `T-008` — 编写子电路模板库 A：`<1µs` 零复位锂电 UPS、`VBUS_SENSE`、零漏电 `BAT_ADC` 与雷达高边门控
- **前置依赖 (`Predecessors`)**：`T-006, T-007` ｜ **下游解锁**：`T-012, T-014, T-016`
- **$1+1>2$ 协同点**：实现总体规范书 2.2 节闭环 3 与闭环 1 的核心电源协同子电路——`0805L050WR + SMAJ5.0A` 防浪涌、`TP4056 (R_PROG=2.2kΩ -> 500mA)`、`AO3401A (1=G,2=S,3=D) + SS14 (2=A,1=K)` 零复位切换、`ME6211C33 / TLV75733` 低压差稳压、`47kΩ/22kΩ` `VBUS_SENSE` 全屋停电检测、`AO3401A+AO3400A+100kΩ/100kΩ` 零漏电 `BAT_ADC` 以及 `Board2` 毫米波雷达 `AO3401A` 高边断电门控。
- **目标文件与契约**：新增 `wish2care/subcircuits/power_ups.py`。
- **量化 DoD 与验收命令**：单元测试断言所有引脚号与 `elib_verified_snapshot.json` 100% 匹配，无悬空必连引脚，且 `VBUS_SENSE` 在 `5.5V` 极限输入下分压 `<= 1.76V < 2.45V`。

#### `T-009` — 编写子电路模板库 B：`MCP6002` `1.320V` 有源虚地双量程 CT 前端、四态 `EOLR`、模拟水浸与 `ALS-PT19`
- **前置依赖 (`Predecessors`)**：`T-006, T-007` ｜ **下游解锁**：`T-012, T-014, T-016`
- **$1+1>2$ 协同点**：实现总体规范书 2.2 节闭环 2 与闭环 4 的精密模拟前端——① `PJ-327F-5A + 100Ω` 采样 + `15kΩ/10kΩ -> 1.320V` + `MCP6002 Ch.A` 有源虚地缓冲 + `Ch.B (1 + 100k/15k = 7.67×)` 微功率电热毯放大 + `4.7kΩ/100nF (338.6Hz)` 抗混叠滤波 + `SRV05-4` ESD 保护；② `10kΩ` 上拉 + `22kΩ` 下拉钳位 + 现场 `10kΩ EOLR / 3.3kΩ TRIG` 四态监督环路；③ 模拟水浸电导网与 `ALS-PT19 + 47kΩ` 光感前端。
- **目标文件与契约**：新增 `wish2care/subcircuits/analog_afe.py`。
- **量化 DoD 与验收命令**：单元测试核对所有模拟输出端口均显式标记 `requires_adc1=True`、`linear_window_mv=(150, 2450)` 及对应测试点 `TP_VREF_1V32`、`TP_EOLR`、`TP_CT_HI`、`TP_CT_LO`。

#### `T-010` — 编写子电路模板库 C：异构温湿度族、`SP3485` 灾备总线、`AO3400A` 适老声光震动驱动与调试烧录标配
- **前置依赖 (`Predecessors`)**：`T-006, T-007` ｜ **下游解锁**：`T-012, T-016`
- **$1+1>2$ 协同点**：实现：① `SHT30 (C77361)`、`HDC1080 (C82227)`、`BME280 (C92489)` 三种异构封装传感器的统一插槽契约（服务 `MorphECO`）；② `SP3485 (C8963) + 120Ω (C22787) + XH-3P (C146126)` 有线防屏蔽灾备总线；③ `AO3400A + 1N4148W` 驱动的 `GSD9605` 无源蜂鸣器、柔光夜灯与床头震动马达；④ 全板标配 `ESP32 EN/BOOT` 自动/手动下载电路、`4-Pin UART` 排针与红/绿/黄/白基础库 LED 组。
- **目标文件与契约**：新增 `wish2care/subcircuits/peripherals_and_bus.py`。
- **量化 DoD 与验收命令**：单元测试断言所有感性负载（蜂鸣器、马达、外接灯带）100% 带有反向续流二极管 `1N4148W`，I2C 总线仅在一处挂载 `4.7kΩ` 上拉防并联过流。

---

### Epic E2：`Z3` 形式化帕累托架构师与 `ngspice` 闭环物理验证（`Wave 2 / Handoff 023`）

#### `T-011` — 升级中文自然语言与 `Wish DSL v2.0` 多房间/续航/电器功率/灾备语义编译器
- **前置依赖 (`Predecessors`)**：`T-007` ｜ **下游解锁**：`T-012`
- **$1+1>2$ 协同点**：在 100% 兼容 v0.3 测试用例的基础上，扩展 `Wish DSL v2.0` 支持表达：`rooms`（如卧室有市电、卫浴无插座需电池续航 `>= 180` 天、家属房间床头伴侣）、`monitored_appliances`（`45W` 电热毯、`150W` 中药煲、`2200W` 取暖器）、`blackout_survival_hours`、`supervised_wiring=true` 及总预算约束，离线规则与 CPA LLM 双模一致输出。
- **目标文件与契约**：升级 `wish2care/nl_parser.py`、`wish2care/planner.py` 与 `docs/wish-dsl.md`。
- **量化 DoD 与验收命令**：`pytest tests/test_nl_parser.py tests/test_planner.py`（v0.3 旧用例 + 10 个新增 v2.0 多房间复杂场景与高危拦截用例全部通过）。

#### `T-012` — 实现 `Z3` 形式化多板拓扑拆分与 ESP32 全约束引脚分配求解器
- **前置依赖 (`Predecessors`)**：`T-002, T-008, T-009, T-010, T-011` ｜ **下游解锁**：`T-013, T-033`
- **$1+1>2$ 协同点**：用 `z3.Optimize` 取代手写 `for` 循环分配引脚，将以下硬件物理定律编码为形式化布尔与整数约束：
  1. 启用 Wi-Fi/`ESP-NOW` 时，所有模拟网络强制分配至 `ADC1`（`GPIO32..36, 39`），**绝对封禁 `ADC2`**；
  2. `GPIO34..39` 仅允许输入且必须绑定外部实体上下拉网络（无内部上下拉）；
  3. 封禁 SPI Flash `GPIO6..11` 与高危启动绑带 `GPIO0/2/5/12/15`（除专用 `BOOT` 按键用 `GPIO0` 外）；
  4. `Board2` 深度睡眠门磁唤醒脚强制落在 `RTC_GPIO` 且支持 `EXT0/EXT1`；
  5. **软目标函数**：根据 `ESP32-WROOM-32` 真实左/底/右三侧物理引脚方位与外围功能岛方位，**最小化 PCB 飞线曼哈顿距离与交叉数**！若单块 MCU 因空间隔离（无插座卫浴 + 卧室插座）或 `ADC1` 通道数超限而 `UNSAT`，自动提取 `unsat_core()` 解释原因并拆分为 `CareCore-Hub + CareSentinel-Wet + CarePager-Mate` 三板拓扑！
- **目标文件与契约**：新增 `wish2care/z3_architect.py`。
- **量化 DoD 与验收命令**：`pytest tests/test_z3_architect.py` 验证单板/双板/三板求解耗时 `< 500 ms`、零绑带/ADC2 违例，并验证故意构造 `9` 路 `ADC1` 单板请求时准确产出 `UNSAT Core` 并自动触发双板拆分。

#### `T-013` — 实现 `Z3` 跨三板嘉立创 SMT 基础库合并与扩展库换料费全局寻优器
- **前置依赖 (`Predecessors`)**：`T-005, T-012` ｜ **下游解锁**：`T-015`
- **$1+1>2$ 协同点**：构建整数线性规划目标 $\min \left(\sum_{b} \text{BOM\_Cost}(b) + 20\text{ RMB} \times \left|\bigcup_{b} \text{ExtendedParts}(b)\right|\right)$，在满足压差、静态电流和阻值精度约束的前提下，自动将三块板的阻容、MOSFET、二极管、运放、按键、LED 归一至 `Basic Part`，并将必须使用的扩展库 LDO/连接器跨三板合并复用。
- **目标文件与契约**：新增 `wish2care/smt_optimizer.py`（产出 `smt-economics.json`：对比未优化独立选型 vs 全局跨板基础库归一后的扩展库种类数、节省的换料开机费与单套打样总成本）。
- **量化 DoD 与验收命令**：`pytest tests/test_smt_optimizer.py` 断言三板家族唯一扩展库器件数 `<= 10` 种、`Basic Part` 覆盖率 `>= 70%`，相比未归一基线节省换料费 `>= 200 RMB`。

#### `T-014` — 实现 `CircuitGraph IR -> SPICE (.cir)` 转换与 `ngspice` 瞬态/Bode/蒙特卡洛物理验证器
- **前置依赖 (`Predecessors`)**：`T-003, T-008, T-009` ｜ **下游解锁**：`T-015, T-030, T-040`
- **$1+1>2$ 协同点**：直接将 `CircuitGraph IR`（以及后续从 `.epcb2` 反提的网表）编译为标准 `ngspice` 网表并自动执行三项硬核物理仿真：
  1. **UPS 断电瞬态仿真（`.tran 2us 5ms`）**：`VBUS` 在 `10µs` 内从 `5.0V` 跌至 `0V`、负载拉取 `300mA` 脉冲电流，验证 `AO3401A` 切换期间 `V(3V3)` 最低谷值 `>= 3.20V`（远高于 ESP32 `2.43–2.80V` 掉电复位阈值）；
  2. **双量程 CT 模拟前端交流与瞬态仿真（`.ac dec 50 1 100k` + `.tran 20us 60ms`）**：验证 `50Hz` 基波幅度误差 `< 1.5%`、`338.6Hz` 低通滚降正常，且 `45W`（`Ch.B 7.67×`）与 `3300W`（`Ch.A 1×`）全周期波形严格落在 `[150 mV, 2450 mV]` 内零削顶；
  3. **四态 `EOLR` 容差带扫描（`.dc` / 批量参数扫描）**：验证 `SHORT`、`TRIGGERED`、`NORMAL`、`OPEN` 四态极值间隔均 `>= 450 mV` 且 `V_OPEN_MAX < 2450 mV`。
- **目标文件与契约**：新增 `wish2care/spice_verifier.py`（输出节点波形 CSV/JSON 供 `engineering-workbench.html` 可视化嵌入）。
- **量化 DoD 与验收命令**：`pytest tests/test_spice_verifier.py` 调用真实 `ngspice` 完成全部 3 大电路仿真且物理断言 100% 通过。

#### `T-015` — 实现物理第一性原理帕累托架构师（输出三套量化对比方案）
- **前置依赖 (`Predecessors`)**：`T-013, T-014` ｜ **下游解锁**：`T-024, T-025, T-026, T-046`
- **$1+1>2$ 协同点**：联立 `Z3`、`ngspice`、电池放电积分方程与封装结温升方程 $\Delta T_J = P_{\text{diss}} \cdot R_{\theta JA}$，针对用户愿望自动生成并对比三套帕累托前沿方案：
  - *方案 A（极简经济单板档）*；
  - *方案 B（推荐平衡旗舰档：三板协同 `CareMesh Pro`，卫浴 `632 天` 续航 + 全屋停电 UPS + 双量程 CT 防干烧 + 四态 `EOLR`）*；
  - *方案 C（工业重装穿墙档：IPEX 外置高增益天线 `C328062` + 全有线 `RS-485` 双冗余）*。
- **目标文件与契约**：新增 `wish2care/pareto.py` 及 CLI 子命令 `wish2care architect <wish.json> -o <dir>`。
- **量化 DoD 与验收命令**：`pytest tests/test_pareto.py` 验证三套方案帕累托非支配性（无被全面劣化的废方案）及卫浴板 `AMS1117 (17.4天)` vs `ME6211 (632.6天)` 淘汰推导日志。

---

### Epic E3：嘉立创EDA `4.1.126` 分区真连线、几何布局、`FreeRouting` 拓扑布线与双面铺铜引擎（`Wave 3 / Handoff 024`）

#### `T-016` — 实现带工程电压注释的功能分区框与 `Shapely/A*` 子电路内部正交真连线原理图引擎
- **前置依赖 (`Predecessors`)**：`T-007, T-008, T-009, T-010` ｜ **下游解锁**：`T-022`
- **$1+1>2$ 协同点**：调用 `eda.sch_PrimitiveRectangle.create` 绘制圆角分区框（如 `[Zone 1: Zero-Reset Li-Ion UPS]`、`[Zone 3: MCP6002 Dual-Range CT AFE (Vref=1.320V)]`），调用 `eda.sch_PrimitiveText.create` 写入关键电压与测试点指标；先通过 `sch_PrimitiveComponent.getAllPinsByPrimitiveId` 读取真实运行时引脚坐标，再以所有器件包围盒为 `Shapely` 障碍物，运行正交网格 `A*` 寻路生成 **子电路内部点对点真导线（`sch_PrimitiveWire.create`）**，彻底终结满屏孤立 15 单位短飞线！
- **目标文件与契约**：新增 `eda_adapter/sch_layout.py`，升级 `eda_adapter/builder.py`。
- **量化 DoD 与验收命令**：在临时探测工程实机验证：`sch_Drc.check(true, false, true)` 零错误、**0 导线穿器件本体、0 图框标题栏重叠、分区框内局部网络真导线直连率 `>= 75%`**。

#### `T-017` — 实现运行时真实封装 Courtyard 几何提取与 `Shapely` 模拟退火功能岛自动布局器
- **前置依赖 (`Predecessors`)**：`T-002, T-007` ｜ **下游解锁**：`T-018`
- **$1+1>2$ 协同点**：彻底废除 `synthesizer.py` 中写死的 `(x_mm, y_mm)` 常数表！在导入器件到 PCB 后，实时读取每颗器件全部焊盘与外形包络构建精确 `Shapely` 膨胀安全多边形（`courtyard.buffer(clearance_mm)`），执行带硬几何约束的功能岛布局算法：
  1. **板边连接器锚定**：`USB-C`、`3.5mm` CT 座、`XH` 接口贴靠板框边缘且开口朝外，`ESP32` PCB 天线紧贴顶边向外净空；
  2. **高频去耦紧贴约束**：每颗 IC 的 `100nF / 10µF` 去耦电容距离对应电源焊盘欧氏距离 **`<= 4.0 mm`**；
  3. **强弱/射频分区隔离**：`SCT-013` + `MCP6002` 模拟区与 `ESP32` 2.4GHz 射频区、大电流开关夜灯驱动区物理分岛，并用模拟退火最小化总加权飞线半周长（HPWL）。
- **目标文件与契约**：新增 `eda_adapter/pcb_placer.py`。
- **量化 DoD 与验收命令**：`pytest tests/test_pcb_placer.py` 验证任意合法 `BoardIR` 生成的布局满足：`Shapely` Courtyard 两两交集面积 `== 0.0`、全部器件严格位于第一象限板框内、去耦电容距主芯片电源脚 `<= 4.0 mm`。

#### `T-018` — 实现四角 `M3` 安装孔、带电压丝印测试点、顶底双层射频禁布区与 `POWER_MAIN` 网络类注入
- **前置依赖 (`Predecessors`)**：`T-017` ｜ **下游解锁**：`T-019`
- **$1+1>2$ 协同点**：利用已实核的嘉立创EDA `4.1.126` 原生 API 自动补齐真板工程标配：
  - 四角距边 `3.5 mm` 处调用 `pcb_PrimitivePad.create(EPCB_LayerId.MULTI, 'MH', x, y, 0, ['ELLIPSE', 220, 220], '', ['ROUND', 126], 0, 0, 0, false, ...)` 创建非金属化 `M3` 安装孔；
  - 为关键网络创建 `60 mil` 贴片测试焊盘并在 `EPCB_LayerId.TOP_SILKSCREEN (3)` 用 `pcb_PrimitiveString.create` 标注预期正常电压（如 `TP_VREF 1.32V`、`TP_EOLR 1.35V`、`TP_3V3 3.30V`）；
  - 在 `ESP32` 天线区域顶层与底层同时创建 `pcb_PrimitiveRegion.create(layer, poly, [2, 5, 6, 7], 'RF_ANTENNA_KEEPOUT', 10, true)`；
  - 调用 `pcb_Drc.createNetClass('POWER_MAIN', ['VBUS', 'VBUS_PROT', 'VBAT', 'VSYS', '3V3'])` 设定电源网络加粗线宽规则。
- **目标文件与契约**：新增 `eda_adapter/pcb_craft.py`。
- **量化 DoD 与验收命令**：临时工程实机读回断言：`M3` 孔数 `== 4`、测试点数 `>= 5`、顶底两层 `RF_ANTENNA_KEEPOUT` 均已持久化落盘。

#### `T-019` — 实现 `getDsnFile -> FreeRouting CLI (45° 推挤布线) -> importAutoRouteSesFile` 双擎布线管线
- **前置依赖 (`Predecessors`)**：`T-003, T-018` ｜ **下游解锁**：`T-020`
- **$1+1>2$ 协同点**：打通嘉立创EDA `4.1.126` 最强大的外部工业布线通道——调用 `await eda.pcb_ManufactureData.getDsnFile('board.dsn')` 导出标准 Specctra `.dsn`，在 Python 侧调用 `java -jar freerouting-cli.jar -de board.dsn -do board.ses -mp 30` 执行真正的 **45° 拓扑推挤拆线重布与自动打过孔**，再调用 `await eda.pcb_Document.importAutoRouteSesFile(sesFile)` 导回画布！（同时内置 `eda.pcb_Document.startAutoRouting` 作业模型作为无缝备用通道，彻底淘汰 v0.3 手写硬编码的 `water_patch` 补丁）。
- **目标文件与契约**：新增 `eda_adapter/router.py`。
- **量化 DoD 与验收命令**：在 `30+` 器件复杂临时板上实测跑通 `.dsn -> FreeRouting -> .ses` 闭环，读回 `pcb_Document.getRatlines()` 确认 **剩余未布通飞线（Unrouted Ratlines，`GND` 铺铜前除 `GND` 外）`== 0`**！

#### `T-020` — 实现顶层/底层双面 `GND` 实心覆铜自动创建、热焊盘重建与缝合地过孔阵列
- **前置依赖 (`Predecessors`)**：`T-019` ｜ **下游解锁**：`T-021`
- **$1+1>2$ 协同点**：在板框内缩 `0.4 mm (16 mil)` 构造矩形轮廓 `eda.pcb_MathPolygon.createPolygon(['R', ...])`，在 `EPCB_LayerId.TOP (1)` 与 `EPCB_LayerId.BOTTOM (2)` 分别调用 `eda.pcb_PrimitivePour.create('GND', layer, polygon, 'solid', false, ...)` 创建无死铜孤岛（`preserveSilos=false`）的双层 `GND` 覆铜，并在空白走廊自动布置 `GND` 缝合过孔（`pcb_PrimitiveVia.create('GND', x, y, 12, 24)`，`0.3mm/0.6mm` 立创免费工艺孔径！），最后调用 `await eda.pcb_PrimitivePour.rebuildAllCopperRegions()` 完成全部 `GND` 焊盘十字热焊盘连通与天线禁布区自动避空！
- **目标文件与契约**：新增 `eda_adapter/copper_pour.py`。
- **量化 DoD 与验收命令**：实机读回 `pcb_PrimitivePour.getAll('GND')` 长度 `== 2`，`getRatlines()` 包含 `GND` 在内的 **全板剩余飞线数 `== 0`**，且天线禁布区内零覆铜侵入。

#### `T-021` — 实现基于 `PCB_Drc.checkDetailed` 的多轮闭环 DRC 自愈器
- **前置依赖 (`Predecessors`)**：`T-020` ｜ **下游解锁**：`T-022`
- **$1+1>2$ 协同点**：调用 `eda.pcb_Drc.checkDetailed()` 获取扁平化违例明细（违例类型、坐标、涉及图元 ID）：
  - 若为丝印压焊盘（Silkscreen over Pad）：自动平移或调整器件位号丝印位置；
  - 若为间距/短路违例：在 `CommandGroup` 事务保护下微调冲突走线/过孔或局部重跑布线 + `rebuildAllCopperRegions()`；
  - 最多迭代 5 轮直至违例清零，若任一轮恶化则 `rollbackCommandGroup` 回退。
- **目标文件与契约**：新增 `eda_adapter/drc_healer.py`。
- **量化 DoD 与验收命令**：实机测试构造丝印越界与局部间距违例样本，自愈引擎在 `<= 3` 轮内自动修复至 `checkDetailed` 违例数 `== 0`。

#### `T-022` — 实现单 `.eprj3` 三板（`DMT_Board`）与毫米级对齐适老前面板（`DMT_Panel / .epan2`）协同编排器
- **前置依赖 (`Predecessors`)**：`T-016, T-021` ｜ **下游解锁**：`T-023..T-026`
- **$1+1>2$ 协同点**：在同一临时/预演 `.eprj3` 工程中，通过 `dmt_Board.createBoard()` + `modifyBoardName()` + `dmt_Project.waitForReady()` 顺序构建 `CareCore-Hub`、`CareSentinel-Wet`、`CarePager-Mate` 三块独立而又共享器件库的 Board；并读取 `CareCore-Hub` 上 `M3` 孔、`SOS/ACK` 按键中心、`LED` 导光窗与蜂鸣器坐标，调用 `DMT_Panel` / `PNL_Primitive*`（或 `.epan2` 规范源生成 + `format validate` 校验）自动生成孔位 **毫米级对齐** 的适老大字前面板！
- **目标文件与契约**：新增 `eda_adapter/multiboard.py`。
- **量化 DoD 与验收命令**：单次构建后调用 `lceda-pro.exe format validate --file <path> --lenient true` 校验全部 `.eprj3`、3 份 `.esch2`、3 份 `.epcb2` 与 `.epan2` 均 `ok == true`，且落盘文件大小与 `projectUuid` 100% 一致（无 012 阶段截断竞态）。

#### `T-023` — 实现全套量产制造与 3D 视觉资产导出器（Gerber/BOM/CPL/STEP/3D 外壳 STL/原理图 SVG）
- **前置依赖 (`Predecessors`)**：`T-022` ｜ **下游解锁**：`T-046, T-048`
- **$1+1>2$ 协同点**：对每块已过零 DRC 的单板，批量调用 `pcb_ManufactureData` 导出：`Gerber` 制板压缩包、立创 SMT 标准 `BOM (.csv)`、`PickAndPlace (.csv)` 贴片坐标、`IPC-D-356A` 飞针测试文件、`get3DFile(..., 'step', ..., 'Outfit', true)` 3D 装配模型、`get3DShellFile(..., 'stl')` 自动 3D 外壳模型（及在 GUI 可用时导出 `pcb_RayTracerEngine.exportImage()` 光追效果图），并调用 `sch_ManufactureData.getSvgFile / getPngFile` 导出高清原理图。
- **目标文件与契约**：新增 `eda_adapter/manufacture_export.py`。
- **量化 DoD 与验收命令**：断言每块板导出的 Gerber、BOM、CPL、STEP、STL、SVG 文件均非空且 BOM 行数与 `BoardIR` 贴片元件数严格相等。

---

### Epic E4：`CareMesh Pro` 三板一面板家族实机综合与线束防呆（`Wave 4 / Handoff 025`）

#### `T-024` — 实机综合 `Board1: CareCore-Hub`（`85×60mm` 卧室中枢板 + `Panel1` 前面板）并零 DRC 落盘
- **前置依赖 (`Predecessors`)**：`T-015, T-022` ｜ **下游解锁**：`T-027`
- **$1+1>2$ 协同点**：在嘉立创EDA `4.1.126` 临时预演工程中实机跑通 `Board1` 全量约 `45+` 颗器件（零复位 UPS + `MCP6002` 双量程 CT AFE + 四态 `EOLR` + `ALS-PT19` + 毫米波口 + 门磁口 + 柔光夜灯 MOSFET + `SP3485` + 三色基础库 LED + `BOOT/RST/UART` + 4×`M3` + 6×`TP` + 双面 `GND` 铺铜 + `Panel1`）。
- **目标文件与契约**：`wish2care/families/care_mesh_pro.py`（`Board1` 规格定义）与预演归档 `designs/staging/care_mesh_pro_e2e/`。
- **量化 DoD 与验收命令**：`sch_Drc == []`、`pcb_Drc == []`、`netlistParity == true`、`unroutedRatlines == 0`、`format validate` 全绿。

#### `T-025` — 实机综合 `Board2: CareSentinel-Wet`（`55×42mm` 卫浴微安级卫星板）并零 DRC 落盘
- **前置依赖 (`Predecessors`)**：`T-015, T-022` ｜ **下游解锁**：`T-027, T-044`
- **$1+1>2$ 协同点**：在同一 `.eprj3` 内实机跑通 `Board2`（锂电 `PH/XH-2P` + `ME6211C33` 微功耗轨 + 零漏电 `BAT_ADC` + `SHT30-DIS` I2C 露点 + 模拟水浸电导前端 + 门磁 `RTC_GPIO` 唤醒 + `AO3401A` 毫米波高边供电门控 + `BOOT/RST/UART` + 4×`M3` + 双面 `GND` 铺铜）。
- **目标文件与契约**：`wish2care/families/care_mesh_pro.py`（`Board2` 规格定义）。
- **量化 DoD 与验收命令**：`sch_Drc == []`、`pcb_Drc == []`、`netlistParity == true`、`unroutedRatlines == 0`。

#### `T-026` — 实机综合 `Board3: CarePager-Mate`（`60×45mm` 照护者声光震动与 `ACK` 伴侣板）并零 DRC 落盘
- **前置依赖 (`Predecessors`)**：`T-015, T-022` ｜ **下游解锁**：`T-027`
- **$1+1>2$ 协同点**：在同一 `.eprj3` 内实机跑通 `Board3`（100% 复用 `Board1` 零复位锂电 UPS 子电路 + `GSD9605` 听损双音蜂鸣器驱动 + 震动马达低边驱动 + 红/绿/白高亮频闪组 + 实体 `ACK` 大按键 + `SP3485` 有线灾备接口 + 双面 `GND` 铺铜）。
- **目标文件与契约**：`wish2care/families/care_mesh_pro.py`（`Board3` 规格定义）。
- **量化 DoD 与验收命令**：同一 `.eprj3` 下 `Board1 + Board2 + Board3` 同时存在、`projectUuid` 唯一一致、三板全部 `pcb_Drc == []` 且跨板扩展库种类 `<= 10`。

#### `T-027` — 跨板有线 `RS-485` 连接器线序防呆镜像校验与系统级家庭布署接线图自动生成
- **前置依赖 (`Predecessors`)**：`T-024, T-025, T-026` ｜ **下游解锁**：`T-039`
- **$1+1>2$ 协同点**：自动读取 `Board1` 与 `Board3` `.epcb2` 中 `J_RS485 (XH-3P)` 各引脚焊盘网络（`1=RS485_A, 2=RS485_B, 3=GND`）、两端 `120Ω` 终端匹配电阻与 `SRV05-4` TVS 钳位对称性，生成跨板线束测试报告与家庭安装矢量接线拓扑图 SVG。
- **目标文件与契约**：新增 `wish2care/harness_verifier.py`。
- **量化 DoD 与验收命令**：`pytest tests/test_harness_verifier.py` 验证正常线序 `PASS`，故意颠倒一端 `A/GND` 时精确报出跨板线束镜像短路错误。

---

### Epic E5：跨域静默缺陷猎手 `Cross-Domain Silent-Bug Hunter`（`Wave 5A / Handoff 026`）

#### `T-028` — 实现无需启动 GUI 的 `.esch2` / `.epcb2` 离线物理网表、焊盘坐标与阻容值无损解析器
- **前置依赖 (`Predecessors`)**：`T-005` ｜ **下游解锁**：`T-030, T-031, T-040`
- **$1+1>2$ 协同点**：依据本地 `format-types.schema-QUB4JTG4.json` 规范，纯 Python 流式解析 `.esch2` 与 `.epcb2` 记录流，无损还原所有元件位号、立创 C 编号、`(x_mm, y_mm)` 物理坐标、每个焊盘绑定的真实物理网络（`PAD -> NET`）、覆铜区域及禁布区多边形，在无 GUI 的 GitHub Ubuntu Runner 上毫秒级运行。
- **目标文件与契约**：新增 `wish2care/audit/epcb_parser.py`。
- **量化 DoD 与验收命令**：对已归档的 `CareNode-Mini` 与 `CareMesh Pro` `.epcb2` 解析结果与 Bridge 运行时导出的网表 100% 逐焊盘吻合。

#### `T-029` — 实现 C 固件外设调用契约静态提取器
- **前置依赖 (`Predecessors`)**：`T-007` ｜ **下游解锁**：`T-030, T-031`
- **$1+1>2$ 协同点**：解析 `board_pins.h` 宏绑定与 `.c` 源码中的 `gpio_config`、`gpio_set_level`、`gpio_get_level` 判据极性、`ledc_timer_config / ledc_channel_config`（提取 PWM 频率 Hz）、`adc_oneshot_config_channel`（提取衰减档与引脚）、`i2c_param_config`、`esp_wifi_start / esp_now_init` 及 `esp_sleep_enable_ext0_wakeup`。
- **目标文件与契约**：新增 `wish2care/audit/firmware_ast.py`。
- **量化 DoD 与验收命令**：`pytest tests/test_firmware_ast.py` 对正反 C 代码样本 100% 准确提取引脚驱动模式、有效极性与射频并发标志。

#### `T-030` — 实现 `SBH-001 ~ SBH-005` 电气-模拟-固件联立审计规则
- **前置依赖 (`Predecessors`)**：`T-014, T-028, T-029` ｜ **下游解锁**：`T-032`
- **$1+1>2$ 协同点**：严格实现总体技术规范书第四章前 5 条跨界规则：`SBH-001`（无源蜂鸣器直流恒高驱动）、`SBH-002`（Wi-Fi/`ESP-NOW` 与 `ADC2` 硬件仲裁死锁）、`SBH-003`（自动调 `ngspice` 检验模拟分压是否突破 ESP32 `ADC1` `[150..2450mV]` 线性窗）、`SBH-004`（`3.7V` 单节锂电串联高压差 `AMS1117` 欠压崩溃）、`SBH-005`（`GPIO12 MTDI` 等启动绑带脚外围上下拉变砖）。
- **目标文件与契约**：新增 `wish2care/audit/rules_electrical.py`。
- **量化 DoD 与验收命令**：每条规则配备至少 1 组正例（`0` 告警）与 1 组故障注入反例（精准命中对应 `SBH-00x` 错误码与修复建议）。

#### `T-031` — 实现 `SBH-006 ~ SBH-010` 接口-保护极性-版图净空联立审计规则
- **前置依赖 (`Predecessors`)**：`T-028, T-029` ｜ **下游解锁**：`T-032`
- **$1+1>2$ 协同点**：严格实现后 5 条跨界规则：`SBH-006`（`GPIO34..39` 无内部上下拉悬空或误配输出）、`SBH-007`（软硬高低有效极性反转）、`SBH-008`（感性负载漏接/反接续流二极管与 `SS14 2=A,1=K` 肖特基极性反接）、`SBH-009`（I2C 地址冲突与并联上拉灌电流 `>3mA` 或缺失）、`SBH-010`（`Shapely` 几何核验 `ESP32` 天线区覆铜/走线侵入与跨板连接器线序短路）。
- **目标文件与契约**：新增 `wish2care/audit/rules_interface_layout.py`。
- **量化 DoD 与验收命令**：正反例单测 100% 命中对应规则码、精准定位到具体元件位号（如 `D_OR: SS14 pin 2/1 reversed`）与 C 源码行号。

#### `T-032` — 开放独立 `wish2care audit-project` CLI 并构建 10 组真实硬件事故回归基准集
- **前置依赖 (`Predecessors`)**：`T-030, T-031` ｜ **下游解锁**：`T-039`
- **$1+1>2$ 协同点**：在 `wish2care/cli.py` 暴露 `wish2care audit-project --pcb <epcb2/eprj3> --firmware <dir> --output <report.json>`，并将 **旧版 v0.3 的 `firmware/care_node_mini` + `CareNode-Mini.eprj3` 作为真实历史回归样本**——验证猎手当场一针见血揪出 v0.3 的 `SBH-001`（`GSD9605` 无源蜂鸣器被 `gpio_set_level` 直流驱动）缺陷！
- **目标文件与契约**：新增 `wish2care/audit/engine.py`、`tests/fixtures/silent_bugs/`（10 组经典事故样本）与 `tests/test_silent_bug_hunter.py`。
- **量化 DoD 与验收命令**：10 组事故反例 100% 检出率（Recall = `100%`），合规设计误报率 `0%`（False Positive = `0%`）。

---

### Epic E6：生产级三板协同 C 固件与 `PlatformIO` 真实 `.elf/.bin` 编译（`Wave 5B / Handoff 026`）

#### `T-033` — 构建零分叉双目标硬件抽象层 `care_hal`
- **前置依赖 (`Predecessors`)**：`T-012` ｜ **下游解锁**：`T-034..T-036, T-038`
- **$1+1>2$ 协同点**：定义纯 C99 接口 `care_hal.h`（涵盖校准毫伏读取 `hal_adc1_read_mv`、`hal_pwm_set_tone_hz`、`hal_pwm_set_duty_permille`、`hal_gpio_read/write`、`hal_i2c_xfer`、`hal_i2c_bus_recover_9clk`、`hal_mesh_broadcast`、`hal_rs485_send`、`hal_nvs_append_event`、`hal_enter_deep_sleep`），同时提供 **ESP32 原生实现 (`hal_esp32.c`)** 与 **主机混合信号仿真注入实现 (`hal_sim_host.c`)**，确保核心业务与 DSP 代码在两套环境下 **零 `#ifdef` 逻辑分叉**！
- **目标文件与契约**：新增 `wish2care/firmware_templates/common/care_hal.h`、`hal_esp32.c`、`hal_sim_host.c`。
- **量化 DoD 与验收命令**：`GCC 15.2 -std=c99 -Wall -Wextra -Werror` 零警告编译通过。

#### `T-034` — 实现闭环 1 & 5 C99 引擎：露点消歧、水膜电导、雷达高边门控、卫浴晕厥守恒与走廊动线守恒
- **前置依赖 (`Predecessors`)**：`T-033` ｜ **下游解锁**：`T-037`
- **$1+1>2$ 协同点**：实现 Magnus-Tetens 露点温度 $T_{dp}$ 与斜率滤波器、四级水膜电导判别、门磁 `OCCUPIED` 状态驱动 `AO3401A` 毫米波电源高边门控、关门未再开门贝叶斯占用守恒晕厥锁定状态机，以及 `Board1 (BED_EXIT) -> Board2 (BATHROOM_ENTER)` `180s` 跨房间过道滞留推理状态机。
- **目标文件与契约**：新增 `care_bathroom_syncope.h/.c`、`care_spatial_transit.h/.c`。
- **量化 DoD 与验收命令**：C99 单元测试覆盖淋浴蒸汽零误报、无人爆管秒报、关门滑倒昏迷报警、正常开门离开休眠省电及过道 `180s` 滞留预警 5 大分支。

#### `T-035` — 实现闭环 2 C99 引擎：`1kHz` 双量程 CT 真有效值 $I_{\text{RMS}}$、峰值因数 $\text{CF}$ 与离家/空置防干烧
- **前置依赖 (`Predecessors`)**：`T-033` ｜ **下游解锁**：`T-037`
- **$1+1>2$ 协同点**：实现 `1.0 kHz` 采样环形缓冲区的直流虚地动态去偏（消除 `1.320V` 温漂）、高低双量程自动无缝切换（`<400W` 自动采用 `MCP6002 Ch.B 7.67×` 高信噪比通道，`>=400W` 切 `Ch.A 1×` 通道）、`200 ms`（10 工频周期）真有效值 $I_{\text{RMS}}$ 与峰值因数 $\text{CF} = I_{\text{peak}} / I_{\text{RMS}}$ 解算，结合在场雷达空闲时长与门磁离家向量输出分级干烧告警。
- **目标文件与契约**：新增 `care_ct_appliance.h/.c`。
- **量化 DoD 与验收命令**：C99 单测注入 `45W` 纯正弦（`CF=1.414`）、`2200W` 纯正弦与 `200W` 窄脉冲整流波（`CF=2.5`），功率测量误差 `< 3%` 且脉冲开关电源负载 100% 免误报。

#### `T-036` — 实现闭环 3 & 4 C99 引擎：四态 `EOLR` 迟滞判决、停电 UPS 卸载/应急灯与适老听损声光 PWM
- **前置依赖 (`Predecessors`)**：`T-033` ｜ **下游解锁**：`T-037`
- **$1+1>2$ 协同点**：实现带 `40 mV` 施密特迟滞与 `80 ms` 防抖的四态 `EOLR` 状态机（`<300mV SHORT`、`300..965mV PANIC`、`965..1800mV ARMED`、`>1800mV OPEN`）；`VBUS_SENSE` 掉电中断联动 `ALS-PT19` 暗夜 `12%` 应急导向灯与外设功耗卸载；$\gamma=2.2` `2.5s` 整数查表法缓亮夜灯及 `2.0kHz ↔ 2.7kHz` 听损友好双音调频扫频发生器。
- **目标文件与契约**：新增 `care_eolr_safety.h/.c`、`care_ups_blackout.h/.c`、`care_elder_ux.h/.c`。
- **量化 DoD 与验收命令**：C99 单测覆盖四态电压边界迟滞抗抖、深夜 vs 白天停电照明响应差异及 `2000–2700Hz` PWM 频率输出断言。

#### `T-037` — 实现跨板脱网 `ESP-NOW` + `SP3485` `RS-485` 双通道容灾协议、NVS 黑匣子与 `ACK` 绿灯安抚闭环
- **前置依赖 (`Predecessors`)**：`T-034, T-035, T-036` ｜ **下游解锁**：`T-039`
- **$1+1>2$ 协同点**：设计紧凑 32 字节二进制跨板帧（Magic、BoardID、 monotonic `seq_id` 防重放、EventMask、BatteryMv、DewPoint、ApplianceWatts、`CRC-16-CCITT`），无线 `ESP-NOW` 与有线 `RS-485` 双路并发发送、接收端自动去重；实现 `CarePager-Mate` 按下 `ACK` 键后广播 `CARE_CMD_CAREGIVER_ACK`，使老人侧 `Board1/Board2` 立即从红灯急闪切入翡翠绿正弦呼吸灯安抚模式，并将全过程写入 NVS 环形掉电黑匣子。
- **目标文件与契约**：新增 `care_mesh_link.h/.c`。
- **量化 DoD 与验收命令**：C99 单测验证无线丢包 100% 时有线 `RS-485` 无缝接管、篡改字节被 `CRC-16` 拒收、重放旧帧被幂等丢弃及 `ACK` 双向状态灯翻转。

#### `T-038` — 实现 I2C `CRC-8` + `9-Clock` 总线自愈、异构传感驱动族（`SHT30/HDC1080/BME280`）与上电 `BIST` 自检
- **前置依赖 (`Predecessors`)**：`T-033` ｜ **下游解锁**：`T-039`
- **$1+1>2$ 协同点**：统一抽象 `care_env_sensor_ops_t` 虚函数表，完整实现 `SHT30 (0x44 + Sensirion CRC-8 0x31)`、`HDC1080 (0x40 + 15ms 转换状态机)`、`BME280 (0x76 + Bosch 定点补偿公式)` 三套真实寄存器协议；实现 `SDA` 卡低时自动触发 `9-Clock` 脉冲解锁恢复；实现上电 `BIST` 自检（逐项核验 `3V3`、`VREF 1.32V`、`EOLR ARMED`、I2C 应答并通过串口 JSON + 状态灯输出硬件体检报告）。
- **目标文件与契约**：新增 `care_i2c_heal.h/.c`、`care_env_drivers.h/.c`、`care_bist.h/.c`。
- **量化 DoD 与验收命令**：C99 单测用虚拟从机寄存器精确校验三颗异构传感器在 `28.0°C / 92.0% RH` 下解算输出偏差 `< 0.05°C / 0.1% RH`，以及模拟 `SDA` 死锁在第 6 个恢复时钟释放后的自动自愈。

#### `T-039` — 升级三板固件生成器、跑通 `PlatformIO` 真实 ESP32 `.elf/.bin` 编译并通过静默缺陷猎手全绿审计
- **前置依赖 (`Predecessors`)**：`T-003, T-027, T-032, T-037, T-038` ｜ **下游解锁**：`T-040, T-044`
- **$1+1>2$ 协同点**：升级 `wish2care/firmware_gen.py` 从 `FamilyDesignIR` 一键生成 `firmware/care_mesh_pro/{care_core_hub, care_sentinel_wet, care_pager_mate}` 三个完整固件工程及顶层 `platformio.ini`（Pin 宏与传感器驱动完全由综合网表确定性绑定，零手写魔法数字！）；调用 `pio run` 编译产出三份真实 ESP32 可烧录 `firmware.elf` 与 `firmware.bin`，并立即用 `wish2care audit-project` 对三块 `.epcb2` + 三套 C 固件执行联立审计！
- **目标文件与契约**：升级 `wish2care/firmware_gen.py`。
- **量化 DoD 与验收命令**：① `pio run` 三环境全部退出码 `0`、`firmware.bin` 均存在且 Flash 占用 `< 75%`；② `wish2care audit-project` 对三块板均输出 **`0` 条 `SBH-001..010` 违例**！

---

### Epic E7：`.epcb2` + `ngspice` + `GCC 15.2` 混合信号多节点五幕灾难剧场（`Wave 6 / Handoff 027`）

#### `T-040` — 构建 `.epcb2` 物理网表驱动的 `ngspice <-> GCC 15.2` 三节点混合信号协同仿真器
- **前置依赖 (`Predecessors`)**：`T-014, T-028, T-039` ｜ **下游解锁**：`T-041, T-042, T-043`
- **$1+1>2$ 协同点**：真正的**硬件-软件物理闭环验证**——不信任任何软件侧元数据，直接用 `epcb_parser.py` 从落盘的三块 `.epcb2` 文件提取焊盘连接与 BOM 阻容值生成 `ngspice` 电路模型，解算物理激励下的每个 MCU 引脚毫伏电压轨迹，再通过共享内存/JSON 流喂入由 `GCC 15.2` 编译的三板真实 C 固件集群进程（`Board1 + Board2 + Board3` 虚拟无线 `ESP-NOW` + 有线 `RS-485` 信道互联）！
- **目标文件与契约**：新增 `wish2care/sim/mixed_signal_theater.py` 与 `wish2care/sim/cluster_runner.c`。
- **量化 DoD 与验收命令**：全套三板编译 + 仿真单次运行耗时 `< 10 秒`，输出毫秒级多板事件与引脚波形日志 `theater-trace.json`。

#### `T-041` — 实现并跑通第一、二幕混合信号灾难剧本（淋浴消警/爆管；浴室滑倒 + 台风停电逃生 + 家属 `ACK` 安抚）
- **前置依赖 (`Predecessors`)**：`T-040` ｜ **下游解锁**：`T-045, T-046`
- **$1+1>2$ 协同点**：严格按总体技术规范书 5.2 节第一、二幕物理参数执行 `ngspice` + 三板 C 集群联合仿真。
- **目标文件与契约**：新增 `tests/test_disaster_theater_act1_act2.py`。
- **量化 DoD 与验收命令**：自动化断言：① 洗澡蒸汽期 `alarm_count == 0` 且 `mmwave_power_gate == ON`；② 无人爆管 `< 1.0s` 报警；③ 关门滑倒 + `VBUS -> 0V` 期间 `V(3V3)_min >= 3.20V`（零复位）、黑夜导向夜灯 `duty == 12%`、Wi-Fi 停用切 `ESP-NOW`、`Board3` 蜂鸣器频率在 `[2000, 2700] Hz` 且震动开启；④ `Board3` 按下 `ACK` 后 `Board1/2` 红灯熄灭、绿灯进入呼吸波形！

#### `T-042` — 实现并跑通第三、四幕混合信号灾难剧本（`45W` 电热毯/`1800W` 水壶离家防干烧；`EOLR` 断线报修与紧急呼救）
- **前置依赖 (`Predecessors`)**：`T-040` ｜ **下游解锁**：`T-046`
- **$1+1>2$ 协同点**：由 `ngspice` 真实仿真 `SCT-013 + MCP6002` 双通道对 `180W` 尖峰脉冲波（电视机）与 `45W / 1800W` 正弦阻性波（电热毯 / 电水壶）的输出电压序列，以及四态 `EOLR` 外线开路/短路/按下时的 `V(EOLR_ADC)` 电压。
- **目标文件与契约**：新增 `tests/test_disaster_theater_act3_act4.py`。
- **量化 DoD 与验收命令**：自动化断言：① `180W` 电视机开关电源 + 离家 `alarm_count == 0`；② `45W` 电热毯经 `7.67×` 通道检出 + 离家门磁即刻触发 `APPLIANCE_UNATTENDED_ALERT`；③ `EOLR` 外线断开（`~2.27V`）即刻触发黄色 `FAULT_WIRE_OPEN` 维护告警，闭合呼救键（`~0.60V`）`< 100ms` 触发 `PANIC_EMERGENCY`！

#### `T-043` — 实现并跑通第五幕硬件焊错故障注入与高危越权指令三重硬阻断剧本
- **前置依赖 (`Predecessors`)**：`T-040` ｜ **下游解锁**：`T-046`
- **$1+1>2$ 协同点**：① 在虚拟网表中模拟工厂贴错料（将 `EOLR` 下拉钳位电阻 `22kΩ` 篡改为 `220kΩ`，使断线电压升至 `3.0V` 撞上 ESP32 `ADC1` 饱和区），断言 `ngspice` + `audit-project` + 数字孪生 `BIST` 自检当场捕获硬件参数故障！② 向自然语言、规划层、综合层、固件层注入 `220V` 继电器、燃气总阀、智能门锁、自动喂药与摄像头指令，断言三重 100% 硬阻断。
- **目标文件与契约**：新增 `tests/test_disaster_theater_act5.py`。
- **量化 DoD 与验收命令**：`pytest tests/test_disaster_theater_act5.py` 100% 通过。

---

### Epic E8：`MorphECO` 异构缺货无痛替料热迁移与等价证明（`Wave 7A / Handoff 028`）

#### `T-044` — 实现 `MorphECO` 异构芯片外科手术替换引擎（`SHT30 DFN-8 0x44` $\leftrightarrow$ `HDC1080 PWSON-6 0x40`）
- **前置依赖 (`Predecessors`)**：`T-025, T-039` ｜ **下游解锁**：`T-045`
- **$1+1>2$ 协同点**：模拟主力传感器 `SHT30-DIS (C77361, DFN-8 9焊盘)` 突发断供，在嘉立创EDA `4.1.126` 实机对 `Board2` 执行外科手术式热替换为封装尺寸、焊盘数量（7 焊盘）、引脚排布和 I2C 协议均完全不同的 `HDC1080DMBR (C82227, PWSON-6)`（亦支持 `BME280 C92489`）：保持板上其余全部锁定元件坐标与锁定电源/信号走线 **`lockedDelta == 0`**，仅重布传感器局部连接并调用 `rebuildAllCopperRegions()` 重灌双面覆铜！
- **目标文件与契约**：新增 `eda_adapter/morph_eco.py` 与 CLI 子命令 `wish2care morph-eco --board Board2 --replace U_ENV:temp_hum_hdc1080`。
- **量化 DoD 与验收命令**：实机比对替换前后快照断言：`lockedDelta == 0`、新传感器 `PAD_NET` 100% 正确（`1=I2C_SDA, 6=I2C_SCL, 5=3V3, 2/7=GND`）、`pcb_Drc == []`、`unroutedRatlines == 0`。

#### `T-045` — 实现 `MorphECO` 固件驱动自动切换、`PlatformIO` 重编译与五幕灾难剧场 100% 行为等价证明
- **前置依赖 (`Predecessors`)**：`T-041, T-044` ｜ **下游解锁**：`T-046, T-047`
- **$1+1>2$ 协同点**：`MorphECO` 自动将 `Board2` 固件配置从 `SHT30 (0x44)` 切换至 `HDC1080 (0x40)` 驱动，重新通过 `PlatformIO` 交叉编译 `.elf/.bin`、重新通过 `audit-project` 10 项审计，并在替换后的 `.epcb2` 网表上重跑 `T-041` 淋浴消警与卫浴晕厥灾难剧场，数学比对两版系统的告警状态机输出时间序列！
- **目标文件与契约**：新增 `tests/test_morph_eco_equivalence.py`。
- **量化 DoD 与验收命令**：替换前后三板系统在全部测试时间步上的 `alert_level`、`shower_suppressed`、`mmwave_gate` 与 `ack_green_led` 状态序列 **汉明距离 `== 0`（100% 行为等价）**！

---

### Epic E9：交互式毫米级首调工作台、真模型基准与正式交付收官（`Wave 7B / Handoff 028`）

#### `T-046` — 生成单文件交互式工程评审与毫米级 `(x_mm, y_mm)` 万用表首调工作台 `engineering-workbench.html`
- **前置依赖 (`Predecessors`)**：`T-015, T-023, T-041, T-042, T-043, T-045` ｜ **下游解锁**：`T-047, T-048`
- **$1+1>2$ 协同点**：零后端依赖、单文件自包含 HTML 交互工作台，汇集整条工业编译链的全部硬核证据：
  1. **三板一面板交互式画布**：嵌入原理图矢量 `.svg`、PCB 顶底双面焊盘/走线交互高亮图（点击任一网络同时高亮原理图、PCB 焊盘与 C 固件引脚宏！）及 3D 渲染预览；
  2. **帕累托与 SMT 经济性看板**：展示续航/温升帕累托对比与立创 SMT 基础库归一省下的 `>¥280` 换料费明细表；
  3. **`ngspice` 实仿波形与五幕灾难剧场交互时间轴**：可拖动时间轴查看停电 `<1µs` 切换波形、`45W/2200W` CT 模拟包络、四态 `EOLR` 电压台阶与三板 `ESP-NOW / ACK` 报文流；
  4. **实板焊接首调万用表探针导航树（Hardware Bring-Up Wizard）**：从 `.epcb2` 提取 `TP_VBUS`、`TP_VBAT`、`TP_3V3`、`TP_VREF_1V32`、`TP_EOLR` 的 **精确毫米坐标 `(x_mm, y_mm)`**、正常电压合格区间及异常故障定位分支（如“若 `TP_EOLR` 测得 `2.27V`，说明外部呼救按钮两芯线未插紧或终端 `10kΩ` 脱落”）。
- **目标文件与契约**：新增 `wish2care/workbench.py` 与 CLI `wish2care build-workbench`。
- **量化 DoD 与验收命令**：生成 `engineering-workbench.html`（无外部 CDN 断链依赖，离线浏览器直开零 JS 报错），自动化测试核验内嵌测试点坐标与 `.epcb2` 误差 `< 0.01 mm`。

#### `T-047` — 跑通本地 CPA (`deepseek-v4-1-flash-1017` / `gpt-6.2-astra`) 全链路实测基准并升级 `acceptance.yaml` v2.0
- **前置依赖 (`Predecessors`)**：`T-004, T-045, T-046` ｜ **下游解锁**：`T-048`
- **$1+1>2$ 协同点**：使用本地 `.env.local` 配置的 CPA 网关对 5 组复杂中文家庭照护长愿望 + 3 组高危越权对抗愿望执行端到端 `parse-wish --mode llm -> architect (Z3+ngspice) -> codegen -> audit-project` 实测基准；升级 `acceptance.yaml` 为涵盖 2.0 全部 10 大史诗维度的量化验收账本，并对全仓执行密钥/私有端口零泄漏扫描。
- **目标文件与契约**：更新 `acceptance.yaml`、`wish2care/providers/matrix.py` 与 `tests/test_release.py`。
- **量化 DoD 与验收命令**：全仓 `pytest`（预计 `120+` 项单测与集成测试）100% 通过，`git ls-files` 敏感词/密钥扫描 `0` 命中，加权完成度 `>= 96%`。

#### `T-048` — Human Gate 审批后正式晋升 `designs/care_mesh_pro/CareMesh-Pro.eprj3` 并完成竞赛旗舰文档收官
- **前置依赖 (`Predecessors`)**：`T-023, T-046, T-047` ｜ **下游解锁**：`FINAL_RELEASE`
- **$1+1>2$ 协同点**：在用户审阅 `engineering-workbench.html` 与预演三板工程并批准 **Human Gate** 后，将三板一面板正式工程晋升至 `designs/care_mesh_pro/CareMesh-Pro.eprj3`（同时完整保留 v0.3 `designs/care_node_mini/` 历史里程碑不破坏！），归档 Gerber/BOM/CPL/3D STEP/外壳 STL/固件 `.bin`，并升级中英旗舰级 `README.md`、`docs/architecture.md` 与 `docs/oshwhub-proposal.md`（完整带上 `#嘉立创EDA AI生态热身赛` 标签与可复现一键演示指南）。
- **目标文件与契约**：升级 `tools/release/promote_formal_design.py`、`README.md`、`docs/architecture.md`、`docs/oshwhub-proposal.md`。
- **量化 DoD 与验收命令**：正式归档目录下全部 `.eprj3 / .esch2 / .epcb2 / .epan2` 通过 `lceda-pro.exe format validate` `0` 错误，GitHub Actions CI 绿灯 `✓`，所有文档链接与图表 100% 真实可核查。

---

## 五、双模型交接批次节奏与三大人工门禁（Governance & Human Gates）

| 批次 | Gemini 签发规划单 | GPT 交付范围 | Gemini 独立审计重点 | 是否需用户人工门禁（Human Gate） |
|---|---|---|---|---|
| **Wave 0** | `021` | `E0 (T-001..T-004)` | 核验 GitHub Actions 变绿 `✓ 1/1`、`z3/shapely/ngspice/freerouting/pio/gcc` 实机跑通 | 否（全自动修绿与工具就绪） |
| **Wave 1** | `022` | `E1 (T-005..T-010)` | 独立复跑 `lceda-std.elib` SQLite 对账，严查 `SS14`、`AO3401A`、`TP4056`、`MCP6002` 无一脚接反 | 否 |
| **Wave 2** | `023` | `E2 (T-011..T-015)` | 独立复跑 `ngspice` 核验 UPS `<50mV` 压降、CT 双量程 `[150..2450mV]` 零削顶、四态 `EOLR` 容差带与 SMT 换料费节省账单 | **Human Gate 1**：请用户确认帕累托推荐的 `CareMesh Pro` 三板定型指标 |
| **Wave 3** | `024` | `E3 (T-016..T-023)` | 审计原理图 `.svg` 视觉可读性、`.dsn -> FreeRouting -> .ses` 零飞线、双面 `GND` 铺铜、天线禁布区与 DRC 自愈能力 | 否 |
| **Wave 4** | `025` | `E4 (T-024..T-027)` | 在只读模式下核查预演 `.eprj3` 内三板一面板 `projectUuid` 一致性、`PCB_Drc == []`、无截断落盘与零残留临时垃圾工程 | **Human Gate 2**：请用户在嘉立创EDA 或预览图中审阅三板版图与前面板外观 |
| **Wave 5** | `026` | `E5 + E6 (T-028..T-039)` | 核查 `PlatformIO` 真实产出的三份 ESP32 `firmware.bin` 及 `audit-project` 对 v0.3 旧 Bug 检出与 v2.0 零缺陷报告 | 否 |
| **Wave 6** | `027` | `E7 (T-040..T-043)` | 独立重跑 `.epcb2 + ngspice + GCC 15.2` 五幕灾难剧场，检查每一幕波形与跨板 `ACK` 时序无任何假桩跳过 | 否 |
| **Wave 7** | `028` | `E8 + E9 (T-044..T-048)` | 核验 `MorphECO` `SHT30 -> HDC1080` `lockedDelta == 0` + 行为等价汉明距离 `== 0`，审阅 `engineering-workbench.html` | **Human Gate 3**：批准正式晋升 `designs/care_mesh_pro/` 并发布 GitHub 2.0 里程碑 |
