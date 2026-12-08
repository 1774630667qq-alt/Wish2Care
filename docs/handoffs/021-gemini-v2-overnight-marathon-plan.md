# 021 Gemini 4 Wish2Care 2.0（守望灯塔 · CareMesh Pro）夜间长程五里程碑连续施工规划单（M1 ~ M5 · 一次贯通 30/48 项核心任务）

- 文档编号：`021`
- 阶段名称：Wish2Care 2.0 夜间无人值守五里程碑连续工程战役（`M1: CI修绿与D盘六大工具链` $\rightarrow$ `M2: 36颗实核器件库与多板IR/三大子电路` $\rightarrow$ `M3: Z3形式化架构/SMT换料费/ngspice闭环仿真/Shapely自动布局布线几何内核` $\rightarrow$ `M4: 离线.epcb2解析与10规则静默缺陷猎手` $\rightarrow$ `M5: 三板六闭环C99固件与PlatformIO真实ESP32 .elf/.bin编译`）
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`planned`
- 创建时间：`2026-12-09 00:15 Asia/Shanghai`
- 最后更新：`2026-12-09 00:15 Asia/Shanghai`
- 当前负责人：`Codex / GPT（工程实现）`
- 下一阶段接手者/Agent：`Codex / GPT（夜间连续不间断推进 M1 -> M5，全部自测与远端 CI 变绿后一次性提交 022 提审单交 Gemini 4 晨间审核）`
- 规划基线 Commit：`cee6abb`（v0.3 封版签收基线）
- 仓库内完整规范必读索引（GPT 开工前必须先通读）：
  1. `docs/architecture.md`（2.0 全栈编译器与 `D:\Wish2Care_Toolchains` 六大工业工具链架构）
  2. `docs/v2-master-blueprint.md`（`44 KB` 总体技术规范书：六大 $1+1>2$ 物理因果闭环、精确分压/运放/电源方程、36 颗 `lceda-std.elib` 实核器件引脚映射表、`SBH-001~010` 形式化规则）
  3. `docs/v2-long-horizon-wbs.md`（`78 KB` 48 项原子工程任务总表与逐项规格卡）

---

## 1. 夜间连续长程战役总目标与无人值守安全边界

用户已进入夜间休息时段，明确授权将本轮 `021` 扩容为**不间断长程马拉松战役**，以便 GPT 在夜间持续满负荷推进工程进度。为此，Gemini 4 从 `docs/v2-long-horizon-wbs.md` 的 48 项原子任务中，按拓扑依赖提取出**全部 30 项零 GUI 弹窗阻塞、零人工门禁卡点、100% 可由无头 CLI / 求解器 / 编译器确定性自证的核心工程任务**，编组为顺序衔接的 **`M1 -> M2 -> M3 -> M4 -> M5` 五大里程碑**：

### 夜间无人值守四条最高铁律（违者直接视为阻塞失败）
1. **中途不早退、不虚构卡点**：`M1` 至 `M5` 全部前置依赖与用户决策均已 100% 拍板（见第 2 节）。GPT **必须一鼓作气连续完成 `M1 -> M2 -> M3 -> M4 -> M5`**，每个里程碑完成后立即提交 1–2 个干净内聚的 Git Commit 并自动进入下一里程碑，**严禁只做完 `M1` 就停下等待**！
2. **`D:\Wish2Care_Toolchains` 非 C 盘落盘铁律**：本机 `C:` 盘仅余 `38.16 GB`，而 **`D:` 盘空闲 `155.58 GB`**。所有新增虚拟环境（`venv`）、`pip` 缓存、`PlatformIO` 核心与乐鑫工具链（`PLATFORMIO_CORE_DIR`）、`ngspice` 免安装二进制、`FreeRouting` JAR 及构建/仿真临时目录（`TEMP/TMP`），**必须 100% 落盘于 `D:\Wish2Care_Toolchains\`**，严禁向 `C:\Users\...` 或 `C:\Program Files` 写入包缓存或工具链！
3. **零 GUI 窗口干扰铁律**：用户电脑后台仍开着个人的嘉立创EDA GUI 窗口。本夜间战役（`M1 ~ M5`）对嘉立创EDA 只做 **`E:\lceda-pro\resources\app\assets\db\lceda-std.elib` 的 SQLite 只读查询（`?mode=ro`）** 与 **已有 `.esch2 / .epcb2` 磁盘文件的只读离线解析**——**严禁在夜间连接 Bridge 操作、切换或关闭任何已打开的嘉立创EDA GUI 窗口**（实机 GUI/Bridge 画布三板落盘留待明早 `023` 白天冲刺执行，彻底杜绝夜间弹窗挂死）！
4. **历史归档与零泄密保护**：严禁修改已归档的 `designs/care_node_mini/` 下任何文件；严禁在仓库代码、测试或配置中写入任何 API Key、本地代理端口或私有 IP。

---

## 2. 用户已拍板固化的四大决策（无需追问，直接执行）

1. **全工具链开放授权**：批准引入 `z3-solver`、`shapely`、`networkx`、`scipy`、`ngspice`、`FreeRouting CLI JAR`（基于本机已装 `OpenJDK 17`）与 `PlatformIO Core`（配合本机已装 `MinGW-W64 GCC 15.2.0`）。
2. **存储位置决策**：外部工具补全统一放在 **`D:\Wish2Care_Toolchains`**（环境变量 `WISH2CARE_TOOLCHAIN_ROOT` 可覆盖至 `E:\Wish2Care_Toolchains`，Linux CI 下使用 `~/.cache/wish2care-toolchains` 与系统 `apt` 包）。
3. **旗舰产品形态决策**：确立同一 `.eprj3` 下的 **「三板一面板（`CareMesh-Pro`）」** 协同家族（`Board1: CareCore-Hub 85×60mm` + `Panel1: CareCore-Overlay`、`Board2: CareSentinel-Wet 55×42mm`、`Board3: CarePager-Mate 60×45mm`），保留 v0.3 `CareNode-Mini` 不覆盖。
4. **夜间连续施工授权**：批准在 `021` 中连续推进 `M1 ~ M5` 长程任务集，保持夜间最大工程吞吐率。

---

## 3. 五大里程碑（`M1 -> M5`）逐项施工规格与量化验收标准

> 每个子任务对应的电路方程、36 颗器件精确引脚表与 `SBH-001~010` 判据均已在 `docs/v2-master-blueprint.md` 与 `docs/v2-long-horizon-wbs.md` 中完整给出，以下为精确实施与自检契约：

---

### Milestone M1：修绿 GitHub Actions CI + `D:\Wish2Care_Toolchains` 六大工业工具链底座（对应 `E0: T-001 ~ T-004`）

1. **`T-001`（消除 `PyYAML` 裸导入崩溃 & 升级 `pyproject.toml`）**：
   - 修复 GitHub Actions Run `#48078370795` 失败根因（`tests/test_acceptance.py:4: import yaml -> ModuleNotFoundError`）：在 `tests/test_acceptance.py` 中实现 `_load_acceptance_doc(path)`，优先用 `yaml.safe_load`，若 `yaml` 不可用则用标准库确定性解析器无损解析 `acceptance.yaml` 的 `summary` 与 `checks`，并新增单测在 `patch.dict(sys.modules, {"yaml": None})` 下断言解析结果与 `PyYAML` 100% 一致；
   - 更新 `pyproject.toml`：`version = "2.0.0a1"`，`packages.find` 设为 `include = ["wish2care*", "eda_adapter*"]`；配置 `optional-dependencies`：`v2`（`z3-solver>=4.13`, `shapely>=2.0`, `networkx>=3.2`, `scipy>=1.12`, `PyYAML>=6.0`）、`pio`（`platformio>=6.1`）、`dev`（`pytest>=8.0` + `v2` 全套）。
2. **`T-002`（`wish2care/toolchain.py` & `wish2care doctor-toolchain`）**：
   - Windows 下默认锚定 `D:\Wish2Care_Toolchains`（派生 `venv`, `pip-cache`, `platformio`, `ngspice`, `freerouting`, `downloads`, `tmp`），实现 `assert_non_c_drive()` 硬拦截任何 `C:` 盘工具链路径；
   - 探测并输出 JSON 报告：`z3`, `shapely`, `networkx`, `scipy`, `yaml`, `pytest`、`gcc`（`C:\MinGW\bin\gcc.exe` `15.2.0`）、`java`（`C:\Program Files\Microsoft\jdk-17.0.19.10-hotspot\bin\java.exe` `>=17`）、`ngspice`（Windows 必须优先绑定控制台版 **`ngspice_con.exe`** 严防 GUI 弹窗阻塞！）、`freerouting-cli.jar`（校验 SHA-256）、`platformio`（强制注入 `PLATFORMIO_CORE_DIR=D:\Wish2Care_Toolchains\platformio`）、以及 `E:\lceda-pro\lceda-pro.exe` & `lceda-std.elib`（`--ci` 模式下标记 `skipped_on_ci`）。
3. **`T-003`（`tools/bootstrap_external_tools.py` & 三大外部执行器封装）**：
   - 编写幂等引导脚本 `tools/bootstrap_external_tools.py`（支持本机 Windows 与 `--ci` Ubuntu 模式）及受版本控制的哈希清单 `tools/toolchain_manifest.json`（仅记录上游官方发布 URL、版本号与 SHA-256，二进制本体存放在 `D:\Wish2Care_Toolchains\` 不入 Git！下载自动继承终端环境变量代理配置，禁止硬编码代理）；
   - 实现 `wish2care/runners/ngspice_runner.py`（`run_ngspice_batch`，临时文件放 `D:\Wish2Care_Toolchains\tmp`）、`eda_adapter/freerouting_runner.py`（`run_freerouting`，通过 `-Djava.awt.headless=true -Djava.io.tmpdir=...` 无头完成 `.dsn -> .ses` 转换，务必在实机实测所选 FreeRouting 版本的无头 CLI 参数确保零弹窗零挂起！）、`wish2care/runners/pio_runner.py`（强制绑定 `PLATFORMIO_CORE_DIR` 到 `D:\` 盘）；
   - 编写 `tests/test_toolchain_and_runners.py` 实测：`Z3` 引脚求解、`Shapely` 多边形碰撞、`ngspice` 四态 `EOLR`（`0V / 0.600V / 1.345V / 2.269V` 误差 `<5mV`）与 `338.6Hz` RC 低通 `.ac` 仿真、`FreeRouting` 对 `tests/fixtures/minimal_2net.dsn` 无头产出有效 `.ses`、`GCC 15.2` C99 编译运行及 `C:\Users\<user>\.platformio` 零污染断言。
4. **`T-004`（升级 `.github/workflows/ci.yml` 并率先推绿远端 CI）**：
   - 升级 `.github/workflows/ci.yml`（`Python 3.12` + `Temurin JDK 17` + `apt-get install -y ngspice build-essential` + 缓存 `~/.cache/wish2care-toolchains` + `bootstrap_external_tools.py --ci` + `doctor-toolchain --ci --strict` + `pytest -q` + 屏蔽 `yaml` 裸标准库回退门禁）；
   - **M1 门禁动作**：完成 M1 Commit 后即可先行 `git push origin main` 并用 `gh run watch` 确认 GitHub Actions 首次由红叉变绿 `✓`，随后立即无缝进入 `M2`！

---

### Milestone M2：36 颗离线库实核器件物理库、多板 `CircuitGraph IR` 与三大子电路模板库（对应 `E1: T-005 ~ T-010`）

1. **`T-005`（扩充 `wish2care/catalog.py` 至 36 颗实核器件模型）**：
   - 按 `docs/v2-master-blueprint.md` 第三章完整录入 36 颗器件（保留 v0.3 所有旧键兼容性别名），结构化补齐 `jlcpcb_class`（`Basic Part` 占比 `>=70%`）、`iq_ua`、`v_dropout_mv`、`r_theta_ja`、`pin_roles`、`requires_ac_pwm`、`i2c_addr`、`spice_model_kind`。
2. **`T-006`（`tools/eda_boundary/verify_elib_catalog.py` + CI 离线快照）**：
   - 以 `sqlite3.connect("file:E:/lceda-pro/resources/app/assets/db/lceda-std.elib?mode=ro", uri=True)` 只读直查离线系统库，逐颗核验 `catalog.py` 中 36 颗器件的 `Supplier Part`、`JLCPCB Part Class` 以及符号 `PIN NUMBER / NAME`（特别是 `SS14 C2480: 2=A, 1=K`、`AO3401A C15127: 1=G, 2=S, 3=D`、`AO3400A C20917: 1=G, 2=S, 3=D`、`TP4056 C16581: 1..9`、`ME6211C33 C82942 / TLV75733 C485517: 1..5`、`MCP6002 C7377: 1..8`、`SP3485 C8963: 1..8`、`SHT30 / HDC1080 / BME280`），生成 `tests/fixtures/elib_verified_snapshot.json` 并在 `tests/test_catalog.py` 中强制双向对账。
3. **`T-007`（多板参数化中间表示 `wish2care/ir.py`）**：
   - 实现 `FamilyDesignIR`、`BoardIR`、`PanelIR`、`FunctionalZoneIR`、`ComponentInstanceIR`、`NetIR`（含 `NetClass`、`AnalogWindowSpec`）、`TestPointSpec`、`MechanicalHoleSpec`、`KeepoutSpec`、`HarnessLinkSpec`，支持 JSON 无损序列化往返与 `validate_ir()` 拓扑自检。
4. **`T-008, T-009, T-010`（三大模块化子电路生成器 `wish2care/subcircuits/`）**：
   - `power_ups.py`（`T-008`）：`USB-C + 0805L050WR + SMAJ5.0A` $\rightarrow$ `TP4056 (R_PROG=2.2kΩ C4190 -> 500mA)` + `AO3401A (1=G,2=S,3=D) + SS14 (2=A,1=K)` `<1µs` 零复位 UPS + `2×22µF (C45783)` + `ME6211C33 / TLV75733` + `47kΩ/22kΩ VBUS_SENSE`（5.5V 下 `<=1.76V`）+ `AO3401A+AO3400A+100k/100k` 零漏电 `BAT_ADC` + `Board2` `AO3401A` 毫米波高边断电门控；
   - `analog_afe.py`（`T-009`）：① `PJ-327F-5A + 100Ω (C22775)` + `15kΩ (C22809)/10kΩ (C25804) -> 1.320V` + `MCP6002 (C7377)` `Ch.A` 有源虚地缓冲 + `Ch.B (1 + 100k/15k = 7.67×)` 微功率电热毯/中药煲放大 + `4.7kΩ/100nF (338.6Hz)` 抗混叠滤波 + `SRV05-4 (C85364)` ESD 钳位；② `10kΩ` 上拉 + `22kΩ (C31850)` 下拉钳位 + 现场 `10kΩ EOLR / 3.3kΩ (C22978) TRIG` 四态防断线监督环路；③ `22kΩ/10kΩ/100nF` 模拟水浸电导网；④ `ALS-PT19 (C146233) + 47kΩ` 光感前端；
   - `peripherals_and_bus.py`（`T-010`）：可插拔 `SHT30 / HDC1080 / BME280` 异构温湿度槽位、`SP3485 (C8963) + 120Ω (C22787) + XH-3P` 有线灾备总线、`AO3400A + 1N4148W` 驱动的无源蜂鸣器/柔光夜灯/震动马达、`ESP32 EN/BOOT + 4-Pin UART` 烧录口与基础库四色 `0603` LED 组。

---

### Milestone M3：`Z3` 形式化架构/换料费求解器、`ngspice` 闭环物理验证、帕累托架构师与 `Shapely/A*` 自动布局布线几何内核（对应 `E2: T-011 ~ T-015` + `E3` 纯算法层 `T-016a, T-017` + `T-027` IR 层）

1. **`T-011`（`Wish DSL v2.0` 多房间/续航/电器功率谱/灾备语义解析）**：
   - 升级 `wish2care/nl_parser.py` 与 `wish2care/planner.py`（100% 兼容 v0.3 旧单测与高危硬拦截），支持解析多房间供电条件（如无插座卫浴要求续航 `>=180` 天）、监测电器功率（`45W` 电热毯、`150W` 中药壶、`2200W` 取暖器）、停电逃生照明与四态防断线监督需求。
2. **`T-012`（`wish2care/z3_architect.py`）**：
   - 使用 `z3.Optimize` 形式化求解多板拆分与每块 ESP32 的 GPIO 分配：强制编码 Wi-Fi/`ESP-NOW` 开启时模拟通道 100% 落入 `ADC1`（封禁 `ADC2`）、封禁 SPI Flash `GPIO6..11` 与危险绑带脚（`GPIO12 MTDI` 等）、`GPIO34..39` 仅输入且必须带外部上下拉、`Board2` 门磁睡眠唤醒落入 `RTC_GPIO`，并以最小化芯片三侧物理引脚到外围功能岛飞线交叉数为优化目标；单 MCU 不可满足时自动输出 `UNSAT Core` 原因并生成三板拓扑。
3. **`T-013`（`wish2care/smt_optimizer.py`）**：
   - 使用 `z3.Optimize` 最小化跨板总成本 $\sum \text{BOM} + 20 \times |\bigcup \text{ExtendedParts}|$，产出 `smt-economics.json`（证明三板唯一扩展库种类 `<= 10`、`Basic Part` 占比 `>= 70%`，相比未归一独立选型节省换料开机费 `>= 200 RMB`）。
4. **`T-014`（`wish2care/spice_verifier.py`）**：
   - 从 `CircuitGraph IR` 自动生成 `.cir` 并调 `ngspice_runner` 实跑三大电路仿真验证：
     - **UPS 断电瞬态（`.tran`）**：`VBUS` `5V -> 0V`（`10µs` 跌落，`300mA` 负载脉冲），断言 `V(3V3)_min >= 3.20V` 零掉电复位；
     - **双量程 CT 前端（`.ac` + `.tran`）**：断言 `50Hz` 幅度衰减 `< 0.2dB`、`338.6Hz` 低通正常，`45W`（`Ch.B 7.67×`）与 `3300W`（`Ch.A 1×`）全周期摆幅严格位于 `[150 mV, 2450 mV]` 内零削顶；
     - **四态 `EOLR` 容差扫描**：断言 `SHORT / TRIGGERED / NORMAL / OPEN` 四态最坏保护间隔 `>= 450 mV` 且 `V_OPEN_MAX < 2450 mV`。
5. **`T-015 & T-027-IR`（`wish2care/pareto.py`、`wish2care/families/care_mesh_pro.py`、`wish2care/harness_verifier.py` & `wish2care architect` CLI）**：
   - 联立电池放电积分方程、LDO 结温升方程、SMT 成本与 `ngspice` 报告，自动产出三套帕累托候选方案（经济单板档 / 旗舰三板 `CareMesh Pro` 档 / 工业重装穿墙档），生成完整 `CareMesh Pro` 三板一面板 `FamilyDesignIR` 并完成跨板 `RS-485` 连接器线序防呆镜像校验。
6. **`T-016a & T-017`（纯算法离线几何引擎：`eda_adapter/sch_layout.py` & `eda_adapter/pcb_placer.py`）**：
   - 不连接 GUI，纯 Python + `Shapely` 实现并单测通过：① 原理图 6 大功能分区圆角框排版与基于器件包围盒障碍物的正交网格 `A*` 子电路真导线寻路器（0 穿器件体、0 标题栏重叠）；② PCB 基于 `Shapely` Courtyard 膨胀多边形的功能岛模拟退火自动布局器（接口贴边朝外、去耦电容距 IC 电源脚 `<= 4.0mm`、模拟 CT 区与 2.4GHz 天线禁布区物理隔离、四角 `M3` 孔与测试点自动落位、两两 Courtyard 交集面积 `== 0.0`）。

---

### Milestone M4：离线 `.esch2/.epcb2` 解析器与跨域静默缺陷猎手 `wish2care audit-project`（对应 `E5: T-028 ~ T-032`）

1. **`T-028`（`wish2care/audit/epcb_parser.py`）**：
   - 纯 Python 离线无损解析 `.esch2` 与 `.epcb2`（及 `BoardIR`），提取全部器件位号、LCSC C 编号、`(x_mm, y_mm)` 坐标、每个焊盘的真实物理网络（`PAD -> NET`）、覆铜与禁布区多边形（必须先用仓库已归档的 `designs/care_node_mini/` 真实 `.epcb2` 文件做实测对账！）。
2. **`T-029`（`wish2care/audit/firmware_ast.py`）**：
   - 静态解析 C 固件 `board_pins.h` 与 `.c` 源码中的 GPIO 输入输出方向、内部上下拉、触发极性、`gpio_set_level` vs `ledc` PWM 频率、`adc_oneshot` 通道与衰减档、I2C 地址、`esp_wifi / esp_now` 启用标志及深度睡眠唤醒配置。
3. **`T-030, T-031, T-032`（`SBH-001 ~ SBH-010` 全量 10 条规则、`wish2care audit-project` CLI 与 10 大工程事故基准集）**：
   - 完整实现 `docs/v2-master-blueprint.md` 第四章定义的 `SBH-001 ~ SBH-010` 全部 10 条跨界规则（无源蜂鸣器直流恒高驱动、`ADC2`+Wi-Fi 死锁、`ngspice` `ADC1 >2.45V` 超限、单节锂电串联高压差 `AMS1117` 欠压崩溃、`GPIO12` 等启动绑带变砖、`GPIO34-39` 无上拉悬空、软硬高低有效极性反转、漏接/反接续流与 `SS14 2=A,1=K` 反接、I2C 地址冲突/并联上拉灌电流超限、天线净空侵入与跨板连接器短路）；
   - 构建 10 组故障注入反例夹具断言 **`100%` 检出率、`0%` 误报率**；
   - **历史真 Bug 实抓回归单测**：直接对仓库内 v0.3 的 `designs/care_node_mini/pcb/PCB1.epcb2` + `firmware/care_node_mini` 运行 `audit-project`，断言精准检出 `SBH-001`（`BZ1 C255327` 无源电磁蜂鸣器在 v0.3 `main.c` 中被 `gpio_set_level` 直流驱动）！

---

### Milestone M5：三板六闭环生产级 C99 固件、`GCC 15.2` 单测与 `PlatformIO` 真实 ESP32 `.elf/.bin` 交叉编译（对应 `E6: T-033 ~ T-039`）

1. **`T-033`（零分叉双目标硬件抽象层 `care_hal`）**：
   - 实现 `care_hal.h` 及两套后端：`hal_esp32.c`（基于 ESP-IDF / Arduino-ESP32 官方驱动：`LEDC`、校准毫伏 `ADC1`、`I2C`、`ESP-NOW`、`UART RS-485`、`NVS`、`RTC Deep-Sleep`）与 `hal_sim_host.c`（主机 C99 虚拟毫伏流、虚拟时钟与虚拟跨板总线后端），业务代码 0 `#ifdef` 分叉。
2. **`T-034 ~ T-038`（六大 $1+1>2$ 物理涌现闭环 C99 核心模块）**：
   - `care_bathroom_syncope.c` & `care_spatial_transit.c`（`T-034`）：Magnus 露点斜率淋浴水浸消警、四级水膜电导、门磁驱动 `AO3401A` 毫米波高边断电省电、关门未再开门贝叶斯占用守恒卫浴晕厥告警、跨板 `180s` 走廊过道盲区滞留预警；
   - `care_ct_appliance.c`（`T-035`）：`1.0 kHz` 动态去虚地偏置、高低双量程（`<400W` 用 `7.67×` 通道，`>=400W` 用 `1×` 通道）真有效值 $I_{\text{RMS}}$ 与峰值因数 $\text{CF} = I_{\text{peak}}/I_{\text{RMS}}$ 辨识（精准区分 `CF≈1.41` 的 `45W` 电热毯/`150W` 中药壶/`2200W` 取暖器 vs `CF>2.1` 的电视/充电器开关电源），联动离家门磁与雷达空置输出防干烧告警；
   - `care_eolr_safety.c`, `care_ups_blackout.c`, `care_elder_ux.c`（`T-036`）：带 `40mV` 迟滞与防抖的四态 `EOLR`（`<300mV SHORT`, `300..965mV PANIC`, `965..1800mV ARMED`, `>1800mV OPEN`）、`VBUS` 掉电中断联动 `ALS-PT19` 暗夜 `12%` 应急导向夜灯与动态功耗卸载、$\gamma=2.2$ `2.5s` 缓亮夜灯及 `2.0–2.7kHz` 老年听损双音调频扫频 PWM；
   - `care_mesh_link.c`（`T-037`）：32 字节紧凑跨板帧（`CRC-16-CCITT` + 单调 `seq_id` 防重放）、`ESP-NOW` + `SP3485 RS-485` 双路并发自动去重、NVS 掉电环形黑匣子，以及 `CarePager-Mate` 按下 `ACK` 键后点亮老人侧翡翠绿呼吸灯的双向心理安抚闭环；
   - `care_i2c_heal.c`, `care_env_drivers.c`, `care_bist.c`（`T-038`）：I2C `SDA` 卡死 `9-Clock` 自动解锁恢复、`SHT30 (0x44 + CRC-8)` / `HDC1080 (0x40)` / `BME280 (0x76)` 三套可插拔真实寄存器驱动、上电 `BIST` 硬件自检。
3. **`T-039`（多板固件生成器 v2 + `GCC 15.2` 单测 + `PlatformIO` 真实 `.elf/.bin` 编译 + 静默缺陷猎手全绿门禁）**：
   - 升级 `wish2care/firmware_gen.py`（保持 v0.3 单板 `codegen` 向下兼容！新增多板家族生成能力）从 `CareMesh Pro` `FamilyDesignIR` 一键生成 `firmware/care_mesh_pro/{care_core_hub, care_sentinel_wet, care_pager_mate}` 与 `platformio.ini`；
   - **双重实机编译与跨界审计验收**：
     1. 用本机 `C:\MinGW\bin\gcc.exe` (`-std=c99 -O2 -Wall -Wextra -Werror`) 编译并跑通全部 C99 六大闭环主机测试套件（并在 GitHub Actions Ubuntu `gcc` 上同步自动运行！）；
     2. 用 `pio_runner.py`（`PLATFORMIO_CORE_DIR=D:\Wish2Care_Toolchains\platformio`）真实调用 `pio run` 编译产出 **`CareCore-Hub`、`CareSentinel-Wet`、`CarePager-Mate` 三份真实可烧录 ESP32 `firmware.elf` 与 `firmware.bin`**，提取记录三板 Flash / RAM 占用字节数至证据 JSON（注意不要把几十 MB 的 `.pio/build` 中间目标文件提交进 Git，仅在 `artifacts/eda_boundary_probe/022-overnight-m1-m5/pio-build-report.json` 记录产物大小、SHA-256 与内存表！）；
     3. 用 `M4` 的 `wish2care audit-project` 对 `CareMesh Pro` 三板综合网表 + 生成的三板 C 固件执行 10 项联立审计，断言 **`0` 条 `SBH-001 ~ SBH-010` 违例**！

---

## 4. Commit 粒度纪律与晨间交付证据清单

1. **高信噪比里程碑式 Git Commit 纪律（严格遵守 `AGENTS.md` 第 4 节）**：
   - 按 `M1 -> M2 -> M3 -> M4 -> M5` 顺序推进，每个里程碑在本地彻底跑通对应 `pytest` / `ngspice` / `gcc` / `pio` 后提交 **`1–2` 个内聚功能 Commit**，最后提交 **`1` 个 `022` 提审单与定版证据 Commit**；
   - 整晚总 Commit 数严格控制在 **`6–11` 个** 高质量里程碑提交以内，严禁边试错边刷屏提交！
2. **定版证据目录**：统一归档至 `artifacts/eda_boundary_probe/022-overnight-m1-m5/`：
   - `toolchain-doctor.json`（含 `D:\Wish2Care_Toolchains` 全绿与 `non_c_drive_verified: true`）；
   - `elib-36parts-audit.json`（36 颗离线库器件逐脚对账报告）；
   - `pareto-and-smt-economics.json` + `ngspice-verification.json`（三套帕累托方案、立创 SMT 换料费节省账单与 UPS/CT/EOLR 真实 SPICE 仿真指标）；
   - `silent-bug-hunter-benchmark.json`（10 大事故 100% 检出 + v0.3 `SBH-001` 实抓报告 + v2.0 `CareMesh Pro` 0 违例报告）；
   - `pio-esp32-binaries-report.json`（三板真实 ESP32 `.elf/.bin` 编译成功耗时、Flash/RAM 占用与 SHA-256）；
   - `github-ci-green.json`（`git push origin main` 后最新 GitHub Actions Run ID、URL 与 `conclusion: "success"` 实证）。

---

## 5. 夜间收官完成判定（GPT 提交 `022` 前逐项自检）

- [ ] `M1 ~ M5` 共 30 项核心任务已全部按契约实现，无半成品空桩（No Stubs）；
- [ ] `D:\Wish2Care_Toolchains` 已完整部署，`C:\Users\<user>\.platformio` 未被创建，`C:` 盘零污染；
- [ ] `D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q` 全仓单测（预计 `100+` 项，含 `Z3`、`Shapely`、`ngspice`、`FreeRouting`、`GCC C99`、静默缺陷猎手）100% 通过；
- [ ] `PlatformIO` 已在 `D:` 盘成功编译出 `CareCore-Hub`、`CareSentinel-Wet`、`CarePager-Mate` 三块板的真实 ESP32 `firmware.bin`；
- [ ] 全程未触碰任何嘉立创EDA GUI 窗口，`designs/care_node_mini/` `git diff` 为空，全仓零密钥/代理端口泄漏；
- [ ] 最新代码已推送至 `origin/main` 且 GitHub Actions 远端实测为 **`completed / success`（绿灯 `✓`）**；
- [ ] 已新建 `docs/handoffs/022-v2-overnight-m1-m5-implementation-review.md`（`状态: review`），`git status` 100% 干净。
