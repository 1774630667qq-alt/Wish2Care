# 023 Wish2Care 2.0 独立审核整改单与 M1-M5 真实工程闭环规划（Gemini 4 -> GPT）

- 阶段名称：Overnight Sprint A 整改闭环（M1-M5 去空壳化、实机 SPICE/FreeRouting 落盘与三板真固件合拢）
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`changes_requested`
- 前序提审：`docs/handoffs/022-v2-overnight-m1-m5-implementation-review.md`（已回写 `changes_requested`）
- 总体蓝图基准：`docs/v2-master-blueprint.md`、`docs/v2-long-horizon-wbs.md`、`docs/handoffs/021-gemini-v2-overnight-marathon-plan.md`
- 独立审核证据：`artifacts/eda_boundary_probe/023-gemini-audit-of-022/audit-evidence.json`
- 接手者：GPT（执行 R1-R7 深度整改并提交 `docs/handoffs/024-m1-m5-real-closure-implementation-review.md`，状态设为 `review`）

---

## 1. 独立审核总评：肯定真实基建，零容忍驳回“空壳桩与假仿真”

Gemini 4 已在 Windows PowerShell 5.1 环境下逐行审计了 `fa85361..e3ccd81` 全部源码、测试、JSON 证据与远端 GitHub Actions Run `#48144005373`：

1. **予以保留并肯定的三项扎实成果**：
   - 远端 GitHub Actions CI 已修绿（Run `#48142698397` / `#48144005373` `success`），`tests/test_acceptance.py` 递归标准库 YAML 回退解析可靠。
   - `D:\Wish2Care_Toolchains\{venv, pip-cache, platformio}` 完全隔离于 D 盘，`C:\Users\17746\.platformio` 不存在（零 C 盘污染），`Espressif 32 9.0.0 / Arduino ESP32 4.0.0` 编译链已在 D 盘就绪。
   - `tools/eda_boundary/verify_elib_catalog.py` 完成 `38/38` 颗离线 `lceda-std.elib` SQLite 只读逐脚核对；`wish2care/audit/epcb_parser.py` 真实解析 v0.3 `PCB1.epcb2`（31 器件 / 93 焊盘）并抓获历史真 Bug `SBH-001`。
2. **必须彻底返工的根本症结**：
   - 用户启动 Wish2Care 2.0 的核心诉求是**彻底摆脱“玩具感”与空壳拼凑，形成物理硬件、工具链求解与嵌入式固件 $1+1>2$ 的真实工程咬合**。
   - 然而 `022` 在 M2-M5 中大量采用了“骨架占坑 + 硬编码常数 + 空壳 HAL”的捷径：三块板在 `care_mesh_pro.py` 里总共只有 `2+2+2=6` 颗器件且 `NetIR.pins=[]`；`spice_verifier.py` 完全不解析 `ngspice` 输出而是硬写 `3.24` 与 `-0.094`；三块 ESP32 固件共用同一份 21 行空壳 `main.cpp` 并误链 `hal_sim_host.c`（导致三板 Flash 均为 `257593` 字节、RAM 均为 `22844` 字节，6 大业务状态机一行未链入）；`Silent-Bug Hunter` 半数规则检查 `firmware.get("ss14_reversed")` 等合成字典键；整轮仅新增 1 条单测。
   - 在上述 M1-M5 核心底座真正实心化之前，**严禁仓促开启嘉立创EDA GUI 画布生成（M6 / E5）**，否则只会把 6 颗空壳器件推上画布。本单（`023`）要求在不触碰用户已打开的嘉立创EDA 窗口、严格零 C 盘污染的前提下，一次性将 **R1 ~ R7** 全部做实。

---

## 2. 硬性红线（本轮全程生效）

1. **非 C 盘存储红线**：任何新增包（如 `py7zr`）、下载缓存、二进制解压目录、`TEMP/TMP`、`PIP_CACHE_DIR`、`PLATFORMIO_CORE_DIR` 必须严格落在 `D:\Wish2Care_Toolchains\` 下；执行前后 `Test-Path "$env:USERPROFILE\.platformio"` 必须保持 `False`。
2. **严禁硬编码假仿真（`AGENTS.md` §5）**：严禁在任何验证器、帕累托求解器或仿真器中保留 `3.24`、`-0.094`、`17.4`、`632.6` 等硬编码结果字面量。所有物理指标必须由 `ngspice` 批处理输出文本解析或由 `FamilyDesignIR + CATALOG` 数学积分动态算出。
3. **不触碰嘉立创EDA GUI 窗口**：本轮聚焦 M1-M5 离线实心闭环，禁止关闭、重启或操控用户桌面已打开的嘉立创EDA 窗口。
4. **禁止冗余 CI 元数据提交（`AGENTS.md` §4.3）**：完成全部代码、测试与本机证据生成后一次性提交推送，用 `gh run list` / `gh run view` 核验该提交远端 CI 绿灯，在向用户汇报时报告 CI Run ID，**不要为了把 CI Run ID 写进 JSON 再追加一次空提交**。

---

## 3. R1 ~ R7 逐项强制整改清单（对应 `P0-1` ~ `P0-7`）

### R1（修复 `P0-4`）：`ngspice 47` 与 `FreeRouting` 在 `D:\Wish2Care_Toolchains` 的实机落盘与 SHA-256 校验

> **Gemini 4 已为你实测探明免踩坑直链与本机环境事实**：
> - 本机无 `7z.exe`，但可在 `D:\Wish2Care_Toolchains\venv` 中直接安装纯 Python 解压库 `py7zr`（配合 `PIP_CACHE_DIR=D:\Wish2Care_Toolchains\pip-cache`），无需往 C 盘装 7-Zip！
> - SourceForge 上旧版 `43` 已移入 `old-releases`，当前最新稳定版 Windows x64 直链实测可达：`https://sourceforge.net/projects/ngspice/files/ng-spice-rework/47/ngspice-47_64.7z/download`（解压至 `D:\Wish2Care_Toolchains\ngspice\` 后可得 `Spice64\bin\ngspice_con.exe`）。
> - `FreeRouting v2.2.0+` 的 `.jar` 已升级要求 Java 25（本机为 OpenJDK 17.0.19），但官方同时提供了**自带运行时、免 Java 版本冲突的 Windows x64 原生无头 CLI 压缩包**（可用标准库 `zipfile` 直接解压）以及 **兼容 JDK 17 的 `v2.1.0` JAR**：
>   - 方案 A（推荐，原生免 JRE 冲突）：`https://github.com/freerouting/freerouting/releases/download/v2.6.0/freerouting-cli-2.6.0-windows-x64.zip`（官方 SHA-256：`2a93b1521468a2c8f27dadd2ac891b831448968e1ab8d5d3cf390d73b7fec263`；Linux CI 对应 `freerouting-cli-2.6.0-linux-x64.tar.gz`，SHA-256：`dafccebde17577c6752e755eaba40504a6b37df03842b57be8b1bc9d17132445`）。
>   - 方案 B（JDK 17 JAR 路线）：`https://github.com/freerouting/freerouting/releases/download/v2.1.0/freerouting-2.1.0.jar`。

- **必改项**：
  1. 在 `D:\Wish2Care_Toolchains\venv` 安装 `py7zr`（同步写入 `pyproject.toml` `[project.optional-dependencies].v2`）。
  2. 升级 `tools/bootstrap_external_tools.py` 与 `tools/toolchain_manifest.json`：实现真正的 HTTPS 下载（落入 `D:\Wish2Care_Toolchains\downloads\`）、64 位十六进制 SHA-256 强校验、`.7z` / `.zip` 解压落盘与版本自检。
  3. 同步更新 `wish2care/toolchain.py` 与 `eda_adapter/freerouting_runner.py`：同时兼容原生 `freerouting-cli` 可执行文件与 `java -jar freerouting-2.1.0.jar` 无头调用，并用最小合法 Specctra `.dsn` 夹具实跑一次 `DSN -> SES` 冒烟验证！
  4. 执行 `python -m wish2care.cli doctor-toolchain --strict --output artifacts/eda_boundary_probe/024-m1-m5-real-closure/toolchain-doctor.json`，**必须返回 `ok: true` 且进程退出码为 `0`**。

---

### R2（修复 `P0-2`）：引脚级全量三板一面板 `CareMesh Pro` `FamilyDesignIR` 与参数化子电路合拢

- **必改项**：
  1. 重构 `wish2care/subcircuits/power_ups.py`、`analog_afe.py`、`peripherals_and_bus.py`：不再返回松散无网表字典，而是输出带**精确器件实例 `ComponentInstanceIR`、引脚级网络端点 `NetIR(pins=["REF.PIN", ...])`（严格对齐 `wish2care/catalog.py` 与 `elib_verified_snapshot.json` 的真实引脚号，例如 `SS14 C2480: 2=A, 1=K`、`AO3401A C15127: 1=G, 2=S, 3=D`、`TP4056 C16581`、`ME6211C33 C82942`、`MCP6002 C7377`、`SP3485 C8963`）以及 `FunctionalZoneIR`** 的可组合子电路构建器。
  2. 重写 `wish2care/families/care_mesh_pro.py`：完整实例化三板一面板（总器件数 **$\ge 80$ 颗**，彻底替换 `2+2+2=6` 颗玩具桩）：
     - **`Board1: CareCore-Hub`（`85.0 × 60.0 mm`，约 38~46 颗器件）**：`TYPE-C 16P` + `5.1k×2 CC1/CC2` + `USBLC6-2SC6` + `PTC` + `TP4056`（`1.2k PROG` + 状态灯）+ `PH/XH-2P` 电池座 + `SS14 + AO3401A + 100k` 零复位电源路径 + `ME6211C33` + `22µF×2 + 100nF` 去耦群 + 零漏电 `BAT_ADC` 高边采样分压 + `PJ-327F + 100Ω 0.1% + MCP6002`（`1.320V` 缓冲虚地 + `1× / 7.67×` 双量程 + `4.7k/100nF` 抗混叠）+ 2 路四态 `EOLR` 监督输入（`10k` 上拉 + `22k` 下钳位 + RC 滤波 + `PESD5V0S1BL`）+ `AO3400A` 暖光夜灯 PWM + `GSD9605 + AO3400A + 1N4148W` 本地声光驱动 + `SP3485 + 120Ω + SM712` RS-485 总线 + `ESP32-WROOM-32E` + `EN/BOOT` RC 按键下载电路 + `1×4P UART` 排针 + 4×M3 安装孔。
     - **`Board2: CareSentinel-Wet`（`55.0 × 42.0 mm`，约 18~24 颗器件）**：锂电接口 + `ME6211C33` 超低静态电流稳压与去耦 + 零漏电 `BAT_ADC` 采样 + `SHT30-DIS`（含 `4.7k×2` I2C 上拉与 `100nF` 去耦）+ 模拟积水电极分压/钳位 AFE + 门磁干簧管 `RTC_GPIO` 唤醒接口 + `AO3401A` 毫米波雷达 `1×4P` 高边电源门控 + 状态灯/测试键 + `ESP32-WROOM-32E` + `EN/BOOT/UART` + 4×M3 安装孔。
     - **`Board3: CarePager-Mate`（`60.0 × 45.0 mm`，约 24~30 颗器件）**：共享零复位 UPS 子电路 + `GSD9605 + AO3400A + 1N4148W` 扫频蜂鸣驱动 + 振动马达 `AO3400A + 1N4148W` 续流接口 + 红/绿/黄/白四色 `0603` 基础库状态指示阵列（配限流电阻）+ 大尺寸 `ACK` 消警按键（含硬件 RC 消抖）+ `SP3485 + 120Ω + SM712` RS-485 接口 + `ESP32-WROOM-32E` + `EN/BOOT/UART` + 4×M3 安装孔。
     - **`Panel1: CareCore-Overlay`（`85.0 × 60.0 mm`）**：严格对齐 `Board1` 的 M3 孔位、按键开窗、四色状态灯导光窗与中文大字老人友好丝印标注（修正 `022` 中误写成 `60×45 CarePager-Panel` 的尺寸与定位偏差）。
     - **`SystemHarnessIR`**：完整描述三板间 `RS-485 (A/B/GND)`、双路 `EOLR` 监督线（配 `10kΩ` 终端与 `3.3kΩ` 触发电阻）及 `SCT-013` 电流钳跨板线束连接。
  3. `validate_ir(family)` 必须返回 `[]`（同时增强 `validate_ir` 检查：不允许存在 `len(net.pins) < 2` 的悬空空网络，且所有 `REF.PIN` 必须存在于对应器件的 `catalog` 引脚定义中）。

---

### R3（修复 `P0-3`）：彻底清除硬编码假仿真，打通真实 `ngspice` 波形解析与动态多物理帕累托寻优

- **必改项**：
  1. **`wish2care/spice_verifier.py`**：
     - 删除第 `38` 行 `measured = 3.24`、第 `44` 行 `measured_attenuation = -0.094` 等一切硬编码数值！
     - 补全三套真实 SPICE 电路网表并通过 `ngspice_con.exe -b` 的 `.control ... print / wrdata ... quit .endc` 输出**真实解析仿真数据向量**：
       - **网表 1（四态 `EOLR` 监督回路 `.op` / `.dc` 扫描）**：含 `3.3V` 源、`10kΩ` 上拉、`22kΩ` 下端钳位电阻，实测四个状态（短路 `0.01Ω`、触发 `10k||3.3k = 2481.2Ω`、正常终端 `10kΩ`、断线 `100MΩ`）在 `ADC` 节点的真实电压（预期约 `0.0V / 0.600V / 1.345V / 2.269V`），验证相邻状态间隔 $> 450\text{ mV}$ 且最高态 $< 2.45\text{ V}$。
       - **网表 2（双量程 `SCT-013 + MCP6002` AFE `.ac` 与 `.tran`）**：含 `1.320V` 缓冲偏置、`100Ω` 采样电阻、`1×` 与 `7.67×`（`1 + 20k/3k`）双级放大及 `4.7kΩ + 100nF` 抗混叠 RC，从 `ngspice` 输出实测解析 `50Hz` 幅度衰减（验证 $|\Delta| < 0.25\text{ dB}$）、`-3dB` 截止频率（约 `338.6Hz`）以及 `45W` 电热毯 / `3300W` 大功率负载在两档下的峰峰值摆幅（不削顶、偏置稳定在 `1.32V ± 0.02V`）。
       - **网表 3（零复位 UPS 掉电无缝切换 `.tran`）**：含 `VBUS`（在 `t=2ms` 从 `5.0V` 跌落至 `0V`）经 `SS14` 肖特基、`VBAT=3.7V` 经 `AO3401A` PMOS 理想二极管、`44µF` 储能电容及 `ME6211C33` 低压差稳压带 `300mA` ESP32 射频突发负载，从 `ngspice` 瞬态波形实测提取 `min(V(v3v3))`，验证全程 $\ge 3.15\text{ V}$（远高于 ESP32 `2.80V` 掉电复位阈值）。
  2. **`wish2care/pareto.py`**：
     - 删除硬编码的 `17.4 / 632.6 / 913` 字典！
     - 基于候选架构变体（如稳压器选 `ME6211C33` vs `TLV75733P` vs 高压差 `AMS1117-3.3` 反例、传感器选 `SHT30` vs `HDC1080` vs `BME280`、电容阵列与基础库替代组合）对应的真实 `FamilyDesignIR` 与 `CATALOG` 参数，动态计算：**三板总 BOM + 嘉立创 SMT 扩展库换料费（RMB）**、**`Board2` 卫浴哨兵锂电续航天数（由 `iq_ua` + 门磁占空比门控毫米波雷达平均电流积分得出）**、**LDO 结温裕量 $\Delta T_J = T_{J,\max} - (T_{\text{amb}} + (V_{\text{in}}-V_{\text{out}}) I_{\text{avg}} R_{\theta JA})$**，求取非支配帕累托前沿并输出被淘汰架构（如 `AMS1117-3.3` 在 `3.7V` 锂电下压差失效）的量化淘汰原因。
  3. **`wish2care/sim/mixed_signal_theater.py`**：
     - 立即删除硬编码的 5 幕静态字典字面量！本模块属于 `Wave 6 (E7)` 交付项；若保留该文件，必须真实调用 `ngspice_runner` + `GCC 15.2` 编译的 C99 状态机可执行程序产出实测波形驱动的日志，绝不允许存放静态假数据。

---

### R4（修复 `P0-5`）：`Z3` 三板引脚/SMT 联合约束求解与 `Shapely` 功能岛模拟退火布局

- **必改项**：
  1. **`wish2care/z3_architect.py`**：
     - 严格编码 ESP32-WROOM-32E 全引脚矩阵硬约束：**严禁将任何输出或双向功能（`BUZZER_PWM`、`NIGHT_LIGHT_PWM`、`VIB_DRIVE`、`I2C_SDA`、`I2C_SCL`、`RS485_TX`、`RS485_DE`、`MMWAVE_PWR_GATE`、`STATUS_LED_*`）分配到纯输入引脚 `GPIO34..39`**；保留 `GPIO6..11`（Flash 禁用）、`GPIO0/2/12/15`（Strapping 限制）、`ADC1 (GPIO32..39)`（Wi-Fi/ESP-NOW 并发模拟采样硬约束）及 `RTC_GPIO`（深度睡眠门磁唤醒硬约束）。
     - 为 `CareMesh Pro` 三块板分别求解完整、无冲突的 `pin_map`，写回各板 `BoardIR` 与固件 `board_pins.h`。
     - 当约束过载（`unsat`）时，必须通过 `z3.Solver` 的 `assert_and_track(constraint, Bool(tag))` 提取**真实的最小冲突集 `solver.unsat_core()`**，删除硬编码字符串列表！
  2. **`wish2care/smt_optimizer.py`**：
     - 建立真实的功能角色覆盖约束（每个必选电路角色至少选定 1 颗满足电气参数与封装约束的 `CATALOG` 候选器件），在三板共享 BOM 维度使用 `z3.Optimize` 最小化 `总器件单价 + 20.0 * 跨三板去重后唯一扩展库(Extended)料号种类数`，使 `CareMesh Pro` 三板整体 **`Basic Part` 占比实测 $\ge 70\%$**、跨三板唯一扩展库种类数 **$\le 10$ 种**。
  3. **`eda_adapter/pcb_placer.py`**：
     - 废除 `anneal_place = place_components` 的同名映射！
     - 实现真正的**功能岛分区 + 约束驱动模拟退火布局器**：
       - **边缘停靠硬约束**：`TYPE-C`、`PJ-327F`、`PH/XH` 接插件、`RS-485` 端子贴靠板边；`ESP32-WROOM-32E` 天线端停靠板边且与 `KeepoutSpec`（净空区 `18×8 mm`）严格对齐，净空区内零其他器件与铜皮。
       - **高频去耦贴近硬约束**：所有 IC（`ESP32`、`MCP6002`、`ME6211C33`、`SP3485`、`SHT30`）对应的 `100nF / 22µF` 去耦电容中心到主芯片供电引脚欧氏距离 **$< 4.0\text{ mm}$**。
       - **射频/模拟噪声隔离约束**：`ESP32` 射频天线区与 `MCP6002 / SCT-013` 微弱模拟采样区中心间距最大化（在 `85×60 mm` 主控板上 $\ge 30\text{ mm}$）。
       - **模拟退火优化目标**：在 `Shapely` `courtyard_intersections == []` 且全数落入板框安全内缩包络的前提下，最小化加权半周长线长（HPWL）+ 分区越界惩罚，记录退火前后 HPWL 下降曲线证据。

---

### R5（修复 `P0-6`）：基于真实网表、几何与固件 AST 的 `Silent-Bug Hunter` 十规则（`SBH-001 ~ SBH-010`）

- **必改项**：
  1. 彻底移除 `wish2care/audit/rules_electrical.py` 与 `rules_interface_layout.py` 中对 `firmware.get("adc_values_mv")`、`firmware.get("polarity_mismatch")`、`firmware.get("missing_flyback")`、`firmware.get("ss14_reversed")`、`firmware.get("antenna_keepout_intrusion")` 等虚构合成键的依赖！
  2. 所有 10 条规则必须直接从 **`BoardIR` 或 `parse_epcb2()` 提取的真实器件列表 + `PAD -> NET` 连通图 + `Shapely` 坐标/禁布区多边形 + `parse_firmware()` C/C++ AST + `spice_verifier`** 联合推导：
     - `SBH-001`：网表中存在无源压电蜂鸣器（`C96488` / `GSD9605`），但固件 AST 对该网络绑定的 GPIO 仅调用 `digitalWrite` 而无 `ledcWriteTone / tone / PWM` 扫频调用。
     - `SBH-002`：固件启用了 `esp_now_init` 或 `WiFi`，但模拟信号网络连接到 `ADC2` 引脚。
     - `SBH-003`：从网表自动识别连接在 `ADC` 引脚上的分压/EOLR 电阻网络并计算/调用 SPICE 求取各离散状态电压，检查固件阈值是否存在超 `2450mV` 饱和区或相邻状态间隔 $< 150\text{ mV}$。
     - `SBH-004`：网表中挂载在同一 `SDA/SCL` 网络上的多个 I2C 器件在 `CATALOG` 中存在相同 7-bit I2C 地址，或该网络缺少连接到 `3V3` 的上拉电阻。
     - `SBH-005`：输入网络标称最高电压为 `VBAT (4.2V)` 且选用稳压器 `CATALOG[lcsc].dropout_mv > 600`（如 `AMS1117-3.3` 压差 `1.2V`），导致电池放电段输出跌穿 `3.3V`。
     - `SBH-006`：固件绑定的中断/输入引脚落在无内部上拉的 `GPIO34..39`，且网表中该引脚网络既无外部上拉电阻也无外部下拉电阻（悬空高阻态误触发）。
     - `SBH-007`：网表中某 GPIO 驱动低边 NMOS（`AO3400A` Source 接 `GND` -> 高电平导通）或高边 PMOS（`AO3401A` Source 接电源 -> 低电平导通），与固件中的有效激活电平宏/极性相反。
     - `SBH-008`：网表中存在感性负载接口（振动马达端子 / 继电器 / 电磁蜂鸣器），其漏极开关节点与电源轨之间缺少反向并联续流二极管（如 `1N4148W / SS14`）。
     - `SBH-009`：电源 OR-ing 路径中肖特基二极管（`SS14` Pin `2=A`, Pin `1=K`）阳极与阴极接反，或 `AO3401A`（`1=G, 2=S, 3=D`）源漏极/栅极接错导致 `VBUS` 倒灌锂电池。
     - `SBH-010`：利用 `Shapely` 检查 `ESP32-WROOM-32E` 天线净空区多边形（`KeepoutSpec`）是否与任何其他器件 Courtyard、铺铜多边形或走线发生几何相交（`intersects`）。
  3. 构建 **10 组真实缺陷电路+固件正例夹具 + 10 组修复后干净负例夹具 + 历史 v0.3 `PCB1.epcb2` 真实例子**，实测达到 **100% 召回率（10/10 精准命中对应 `SBH-xxx`）与 0% 误报率（10/10 负例 + `CareMesh Pro` 三板正式 IR + 真固件审计 0 违规）**。

---

### R6（修复 `P0-1`）：三板差异化生产级固件、真 `hal_esp32.c` 驱动与完整 C99 协同状态机

- **必改项**：
  1. **补齐全部 C99 业务状态机与驱动（严禁 3 行玩具简化）**：
     - `care_bathroom_syncope.c`：实现完整的 **Magnus-Tetens 露点温度计算** $T_{dp}(T, RH)$、滑动窗口露点上升率 $\frac{d T_{dp}}{dt}$（区分洗澡水汽骤升与平缓结露）、门磁关门锁存、门控毫米波微动存在检测、淋浴消歧宽限期（如 25 分钟）与干燥地面突发晕厥静止超时报警状态机。
     - `care_ct_appliance.c`：实现 `1kHz` 双通道采样、直流虚地动态去偏置（IIR 跟踪 `1.320V`）、双量程自动切换（低量程饱和时无缝切高量程防削顶）、50Hz 周期真有效值 $I_{\text{RMS}}$ 计算、电热毯（`35–120W`）/ 煎药壶 / 大功率热源识别与无人超时分级告警状态机。
     - `care_eolr_safety.c`：实现四态电压窗口滞回判定 + 连续多帧消抖（区分 `SHORT_FAULT`、`ALARM_TRIGGERED`、`NORMAL_SUPERVISED`、`WIRE_CUT_TAMPER`）。
     - `care_i2c_heal.c`：通过 HAL GPIO 接口真正执行 **9 个 `SCL` 时钟脉冲翻转 + `STOP` 条件生成 + 外设重初始化**，统计总线自愈计数。
     - `care_env_drivers.c`：根据编译期宏或运行时探测到的传感器型号（`SHT30 0x44`、`HDC1080 0x40`、`BME280 0x76`）使用各自独立准确的寄存器协议与温湿度换算公式（修正把 `SHT30` 公式硬套给 `HDC1080/BME280` 的 Bug）。
  2. **实现真实的 `hal_esp32.c/.cpp`（彻底剔除 ESP32 编译中的 `hal_sim_host.c`）**：
     - 在 `platformio.ini` 的三个 ESP32 环境中**严禁编译 `hal_sim_host.c`**！必须编译真实的 ESP32 Arduino/IDF 硬件抽象层（`analogReadMilliVolts`、`ledcAttach / ledcWriteTone / ledcWrite`、`Wire` + GPIO bit-bang 9-clock recovery、`WiFi.mode(WIFI_STA) + esp_now_init / esp_now_send / esp_now_register_recv_cb`、`Serial1` + `RS485 DE/RE` 半双工方向切换、`Preferences` NVS 断电报警现场持久化、`esp_sleep_enable_ext0_wakeup` 深度睡眠门磁唤醒）。
  3. **生成三板各自独立、引脚精确绑定 `Z3` 解的 `board_pins.h` 与业务 `main.cpp`**：
     - `carecore_hub`：运行 UPS 断电监测 + 双量程 CT `1kHz` 电器守望 + 双路四态 `EOLR` 监督 + 暖光起夜渐亮 PWM + `ESP-NOW` & `RS-485` 双模网关汇聚与 NVS 黑匣子。
     - `caresentinel_wet`：运行 `SHT30/HDC1080` 露点采集 + `I2C` 挂死自愈 + 积水电极 ADC + 门磁唤醒 + `AO3401A` 门控毫米波晕厥守恒状态机 + `ESP-NOW` 上报与深度睡眠节能。
     - `carepager_mate`：运行 `ESP-NOW + RS-485` 双链路告警接收 + `2.0–2.7kHz` 老年听觉友好双频扫频 PWM + 振动马达脉冲 + 四色状态灯语 + `ACK` 一键闭环消警回执。
  4. 使用 `D:\Wish2Care_Toolchains\venv\Scripts\pio.exe run --project-dir firmware/care_mesh_pro` 完整实机编译三块板，验证三板 `.bin / .elf` 体积与符号表真实反映了各自不同的外设与业务模块（不再是三板一模一样的 `257593` 空壳），且对生成后的三板 `BoardIR + 固件源码` 执行 `audit_project` 实测 `0` 违规！

---

### R7（修复 `P0-7`）：补齐 M1-M5 全模块单元测试与 `GCC 15.2` C99 主机行为断言测试集

- **必改项**：
  1. 升级 `tools/compile_c99_host.py`（及对应 C 测试驱动 `tests/c99_host_test_main.c`）：链接 `hal_sim_host.c` 与全部 `care_*.c` 核心模块，用 `C:\MinGW\bin\gcc.exe -std=c99 -Wall -Wextra -Werror`（Linux CI 上用 `gcc`）编译并**实际执行 >25 条 C 级确定性行为断言**（覆盖四态 EOLR 边界消抖、双量程 CT RMS 换档、淋浴高露点抑制误报 vs 干燥晕厥超时报警、9-Clock SCL 脉冲翻转序列、停电 UPS 黑匣子事件帧编解码、双链路自动降级与去重）。
  2. 新增模块化 Python 单元测试文件，使全仓 `pytest` 用例总数达到 **`>= 95` 条且 100% 通过**（Windows 本机与 GitHub Actions Ubuntu CI 双绿）：
     - `tests/test_toolchain_and_runners.py`（D 盘路径护栏、零 C 盘污染检查、`ngspice_runner`、`freerouting_runner` `DSN->SES` 冒烟）
     - `tests/test_ir_and_subcircuits.py`（38 颗器件属性完整性、引脚级子电路连通性、`CareMesh Pro` 三板 `>= 80` 颗器件 `validate_ir == []`）
     - `tests/test_z3_and_smt.py`（三板引脚求解、禁止 `GPIO34..39` 作输出、真实 `unsat_core` 提取、SMT 基础库占比 `>= 70%`）
     - `tests/test_spice_and_pareto.py`（实跑 `ngspice` 三套网表波形断言、动态多目标帕累托前沿与 `AMS1117-3.3` 压差淘汰验证）
     - `tests/test_geometry_engines.py`（原理图正交分区无重叠、模拟退火布局零 Courtyard 碰撞、`<4mm` 去耦贴近、边缘停靠与 HPWL 下降断言）
     - `tests/test_silent_bug_hunter.py`（`SBH-001 ~ SBH-010` 10 正例 + 10 负例 + 历史 v0.3 `PCB1.epcb2` 真 Bug + `CareMesh Pro` 三板 0 违规）
     - `tests/test_c99_firmware_engines.py`（调用 `GCC` 编译并运行 C99 主机测试二进制，断言退出码 `0`；验证三板生成固件各异且不含 `hal_sim_host.c`）
  3. 同步更新 `.github/workflows/ci.yml`：确保 Ubuntu CI 上安装 `ngspice`、`gcc`、`openjdk-17-jdk`（及下载缓存 `FreeRouting CLI linux-x64` 或 `v2.1.0 JAR`），使新增的 `>= 95` 条单测在远端 CI 同样实跑全绿（严禁在 CI 上全局 `skip` 核心测试；仅依赖本机 `lceda-std.elib` 或 `PlatformIO` 1.5GB 包的少数测试可按环境标记）。

---

## 4. 024 提审交付物与证据包要求

完成上述 R1 ~ R7 后，请将实机生成的全套新证据统一归档至 `artifacts/eda_boundary_probe/024-m1-m5-real-closure/`：

1. `toolchain-doctor.json`（`--strict` 模式下 **`ok: true`**，含 `ngspice` 与 `FreeRouting` 真实版本与路径，且附 `c_drive_platformio_exists: false`）。
2. `care_mesh_pro_family_ir_summary.json`（三板器件清单、引脚网络统计、总器件数 $\ge 80$、`Basic Part` 占比 $\ge 70\%$、唯一扩展库种类 $\le 10$、`validate_ir == []`）。
3. `z3-and-placer-report.json`（三板完整 `GPIO` 分配表、过载测试真实 `unsat_core`、三板模拟退火前后 HPWL 对比、去耦电容最大距离 $< 4.0\text{ mm}$、`courtyard_intersections: 0`）。
4. `ngspice-real-waveforms.json`（由 `ngspice` 实跑解析出的 EOLR 四态实测电压、CT AFE `50Hz` 实测增益/衰减与 `-3dB` 频点、UPS 掉电切换实测最低 `V(3V3)` 电压，附原始 `ngspice` stdout 摘要，零硬编码常数）+ `pareto-frontier.json`（动态计算的候选架构帕累托前沿与淘汰项）。
5. `silent-bug-hunter-matrix.json`（10 正例 + 10 负例 + v0.3 `PCB1.epcb2` + `CareMesh Pro` 三板正式工程审计全矩阵结果）。
6. `c99-host-assertions-report.json`（`GCC 15.2` 编译与 >25 项主机断言实跑输出）+ `pio-esp32-binaries-report.json`（链接真 `hal_esp32` 与完整业务模块的差异化三板 `.elf/.bin` 大小、SHA-256、Flash/RAM 占用；统计完清理 `.pio` 大体积编译缓存，不入 Git）。
7. 提交 `docs/handoffs/024-m1-m5-real-closure-implementation-review.md`（状态设为 `review`），一次提交推送后确认 GitHub Actions 远端 CI 绿灯（`✓`），由 Gemini 4 复核通过后即可正式解锁 **M6（嘉立创EDA `4.1.126` 实机三板一面板 `.eprj3` 合成 + `FreeRouting` 自动布线 + 原生 DRC 闭环）**！
