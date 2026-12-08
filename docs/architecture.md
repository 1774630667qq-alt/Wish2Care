# Wish2Care 2.0（守望灯塔 · CareMesh Pro）系统架构与外部工业工具链规范

Wish2Care 2.0 将“面向独居老人无感居家安全守护的多板协同硬件家族”与“形式化约束求解 + SPICE 电路物理仿真 + 拓扑自动布线 + 嵌入式交叉编译协同验证工具链”深度融合，构建从中文自然语言愿望到可量产嘉立创EDA 多板工程（`.eprj3 / .esch2 / .epcb2 / .epan2`）与可烧录 ESP32 固件（`.elf / .bin`）的确定性电子设计编译器。

- 总体技术规范书（电路方程、36 颗 `lceda-std.elib` 实核元器件引脚映射、10 条静默缺陷猎手规则）：见 `docs/v2-master-blueprint.md`
- 48 项原子任务长程 WBS 与 DAG 执行手册：见 `docs/v2-long-horizon-wbs.md`
- 双模型研发交接与治理总线：见 `AGENTS.md`、`docs/workflow.md` 与 `docs/handoffs/`

---

## 1. 全栈编译与多物理场闭环架构

```text
中文自然语言照护愿望 / Wish DSL v2.0 (多房间工况 / 无插座续航 / 监测电器功率 / 预算)
        │
        ▼
[1. 确定性安全护栏 Guard + Z3 形式化架构求解器 (z3-solver)]
   ├── 硬阻断高危越权动作 (220V 市电直控继电器 / 燃气阀 / 智能门锁 / 自动给药 / 摄像头)
   ├── 形式化消解 ESP32 ADC1/ADC2 无线冲突、启动绑带脚、GPIO34-39 外置上拉、RTC 睡眠唤醒与飞线交叉最小化
   ├── 单芯片不可满足时输出 UNSAT Core 并自动拆分为「三板一面板」协同拓扑 (CareMesh Pro)
   └── 跨三板嘉立创 SMT 基础库归一整数线性规划 (最小化 BOM + ¥20/种 扩展库换料开机费)
        │
        ▼
[2. 多板参数化电路图中间表示 CircuitGraph IR + 36 颗 lceda-std.elib 只读对账物理器件库]
        │
        ├───────────────────────────────────────────────────────────┐
        ▼                                                           ▼
[3. ngspice 模拟与电源闭环物理仿真器]                     [6a. 双目标 care_hal 生产级 C99 固件生成]
   ├── <1μs 零复位锂电 UPS 断电瞬态压降验证 (3V3 >= 3.20V)      ├── 闭环1/5: 露点斜率消警 + 门磁高边省电 + 占用守恒晕厥 + 过道动线
   ├── MCP6002 1.320V 双量程 CT (1x/7.67x) 幅频与零削顶验证    ├── 闭环2: 1kHz 双量程 CT RMS + 峰值因数阻性/开关电源辨识
   └── 四态 EOLR (10k/22k/10k/3.3k) 容差带 < 2.45V 验证        ├── 闭环3/4: 四态 EOLR 防断线 + 停电逃生照明 + 听损双音扫频 PWM
        │                                                       ├── ESP-NOW + SP3485 有线 RS-485 双栈容灾 + 家属 ACK 绿灯安抚
        ▼                                                       └── PlatformIO (espressif32) 编译真实三板 .elf / .bin 固件
[4. 嘉立创EDA 4.1.126 多板与面板引擎 + Shapely + FreeRouting]                │
   ├── 分区圆角框 + Shapely/A* 避障正交真连线原理图 (.esch2)                  │
   ├── 运行时封装 Courtyard 提取 + Shapely 模拟退火功能岛自动布局             │
   ├── 四角 M3 安装孔 + 丝印电压测试点 + 顶底双层 ESP32 射频禁布区            │
   ├── getDsnFile(.dsn) -> FreeRouting (JDK 17 45°拓扑推挤布线) -> importAutoRouteSesFile(.ses)
   ├── 顶底双面 GND 实心覆铜 + 缝合过孔 + checkDetailed 多轮 DRC 闭环自愈     │
   └── 同工程 3×Board + 1×适老面板 (.epan2) + Gerber/BOM/CPL/STEP/STL 导出    │
        │                                                                     │
        └──────────────────────────────┬──────────────────────────────────────┘
                                       ▼
[5. 跨域静默缺陷猎手 (wish2care audit-project: SBH-001 ~ SBH-010)]
   └── 离线解析 .epcb2 真实焊盘网表 × ngspice 工作点 × C 固件 AST (猎杀直流推无源蜂鸣器、ADC2 死锁、分压超限、锂电接高压差 LDO 等)
                                       │
                                       ▼
[6b. .epcb2 驱动的 ngspice <-> MinGW-W64 GCC 15.2 三节点混合信号五幕灾难剧场 + MorphECO 异构换芯等价证明]
                                       │
                                       ▼
[7. 单文件交互式工程评审与毫米级 (x_mm, y_mm) 万用表实板首调工作台 (engineering-workbench.html)]
```

---

## 2. 六大新增外部工业工具链与本机非 C 盘落盘契约

为防止庞大的嵌入式交叉编译器与包缓存挤占本机 `C:` 盘，Windows 开发环境下所有新增外部工具链、Python 虚拟环境、`pip` 缓存、`PlatformIO` 核心包及仿真临时目录**统一锚定在 `D:\Wish2Care_Toolchains`（支持环境变量 `WISH2CARE_TOOLCHAIN_ROOT` 覆盖至 `E:\Wish2Care_Toolchains`），严禁污染 `C:` 盘**：

| 工具名称 | 核心工程用途 | Windows 本机路径与环境变量契约 | Linux / GitHub Actions CI 契约 |
|---|---|---|---|
| **`z3-solver` (`>=4.13`)** | 多板拓扑拆分、ESP32 引脚全约束分配、`UNSAT Core` 诊断、立创 SMT 基础库换料费 ILP 优化 | 装入 `D:\Wish2Care_Toolchains\venv` | `pip install z3-solver` |
| **`shapely` + `networkx` + `scipy`** | 封装 Courtyard 多边形防碰撞、天线禁布区布尔差集、模拟退火布局、原理图正交 `A*` 真连线寻路、信号频谱校验 | 装入 `D:\Wish2Care_Toolchains\venv`（`PIP_CACHE_DIR=D:\Wish2Care_Toolchains\pip-cache`） | `pip install shapely networkx scipy` |
| **`ngspice` (`>=42`)** | 批处理模拟与电源瞬态（`.tran`）、交流（`.ac`）及容差扫描电路物理仿真 | `D:\Wish2Care_Toolchains\ngspice\Spice64\bin\ngspice_con.exe`（免安装控制台批处理版） | `apt-get install -y ngspice` (`ngspice -b`) |
| **`FreeRouting` CLI + `OpenJDK 17`** | 消费嘉立创EDA `getDsnFile` 导出的 Specctra `.dsn`，执行工业级 45° 推挤拆线拓扑自动布线并输出 `.ses` 导回 EDA | 本机既有 `JDK 17` + `D:\Wish2Care_Toolchains\freerouting\freerouting-cli.jar`（固定 SHA-256 清单于 `tools/toolchain_manifest.json`） | `actions/setup-java@v4` (`temurin 17`) + 缓存 `freerouting-cli.jar` |
| **`PlatformIO Core` (`espressif32`)** | 对生成的三板固件执行真实乐鑫 ESP32 SDK 交叉编译与链接，产出可烧录 `firmware.elf / firmware.bin` 与 Flash/RAM 报告 | 装入 `D:\Wish2Care_Toolchains\venv` 且强制绑定 `PLATFORMIO_CORE_DIR=D:\Wish2Care_Toolchains\platformio` | `pip install platformio` + `actions/cache@v4` |
| **`MinGW-W64 GCC` (`15.2.0`)** | 毫秒级编译三板零分叉 C99 业务内核，驱动 `.epcb2 <-> ngspice <-> C99` 多节点混合信号五幕灾难剧场 | 本机既有 `C:\MinGW\bin\gcc.exe` (`x86_64-ucrt`) | Runner 内置 `gcc` (`build-essential`) |
| **嘉立创EDA `4.1.126` & `lceda-std.elib`** | 多板/面板原理图与 PCB 实机生成、DRC、生产文件/3D 导出，以及 `353MB` 本地离线系统库 SQLite 只读引脚核验 | `E:\lceda-pro\lceda-pro.exe` & `E:\lceda-pro\resources\app\assets\db\lceda-std.elib` (`?mode=ro`) | CI 使用离线核验快照 `tests/fixtures/elib_verified_snapshot.json` 与 `.epcb2` 离线解析器 |

可通过一条 CLI 命令随时核验全套工具链健康度与非 C 盘合规状态：

```powershell
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m wish2care.cli doctor-toolchain --strict --json
```

---

## 3. 「三板一面板」硬件家族与安全红线

1. **`Board1: CareCore-Hub`（`85×60mm` 卧室/客厅主控中枢板）+ `Panel1: CareCore-Overlay.epan2`（毫米级对齐适老前面板）**：
   - `USB-C` 防浪涌 + `TP4056 + AO3401A + SS14 + TLV75733/ME6211` `<1µs` 零复位锂电 UPS、`VBUS_SENSE` 全屋停电检测、零漏电 `BAT_ADC`；
   - `SCT-013` 非侵入式开口电流互感器 `3.5mm` 磁隔离接入 + `MCP6002` `1.320V` 有源虚地双量程前端（`1×` `0–3300W` 取暖器 + `7.67×` `0–430W` 老人电热毯/中药煎药壶）；
   - 四态 `EOLR`（`10k/22k/10k/3.3k`）防断线监督紧急呼救环路、`ALS-PT19` 光感、$\gamma=2.2$ 柔光夜灯驱动、毫米波与门磁接口、Wi-Fi/`ESP-NOW` + `SP3485` 有线 `RS-485` 双通道灾备总线。
2. **`Board2: CareSentinel-Wet`（`55×42mm` 卫浴/厨房无插座微安级卫星板）**：
   - `ME6211C33` 微安级电源树（`632+` 天理论续航）、`SHT30`（支持 `MorphECO` 无痛异构热迁移至 `HDC1080` 或 `BME280`）露点传感、模拟水膜电导前端、门磁 `RTC` 唤醒及 `AO3401A` 毫米波雷达高边断电门控（无人时彻底切断雷达供电省电 95%）。
3. **`Board3: CarePager-Mate`（`60×45mm` 照护者床头/随身多感官伴侣板）**：
   - 100% 复用 `Board1` 零换料费锂电 UPS、`GSD9605` `2.0–2.7kHz` 老年听损敏感频段双音调频 PWM 驱动、床头震动马达驱动、高亮频闪与实体 `ACK` 确认键（家属按下后老人端红闪自动切换为翡翠绿呼吸灯双向心理安抚）。
4. **不可逾越的安全与隐私底线**：
   - 全系 **0 摄像头、0 麦克风录音上云**；
   - 严禁直控 `220V` 强电继电器、燃气阀门、门锁或自动给药机构（电器安全监测 100% 采用全封闭磁隔离电流互感器，板内最高电压 `<= 5.0V`）。
