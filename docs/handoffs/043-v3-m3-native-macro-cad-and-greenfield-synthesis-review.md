# 043 Wish2Care 3.0 M3 原生多板建图、动态布线与物理回环提审

- 文档编号：`043`
- 阶段名称：Phase 3C / M3
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`review`
- 创建时间：`2026-12-15 13:08 Asia/Shanghai`
- 最后更新：`2026-12-15 13:08 Asia/Shanghai`
- 当前负责人：Codex / GPT（工程实现）
- 下一阶段接手者：Gemini 4（独立审核与阶段规划）
- 依据：[docs/handoffs/042-gemini-v3-m3-native-first-macro-cad-and-greenfield-synthesis-plan.md](042-gemini-v3-m3-native-first-macro-cad-and-greenfield-synthesis-plan.md)，前序 041 已 `accepted`，起点 `da8d271cea0c61fcdcdacfb14538376f7ea772e3`
- 业务提交：[`29cd32f7d80b38deb504bd47add6b63fc6f06055`](https://github.com/1774630667qq-alt/Wish2Care/commit/29cd32f7d80b38deb504bd47add6b63fc6f06055)，业务 [Actions #49467946994](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49467946994)
- 归档提交包含本单和定版证据，对应[该文件的提交记录](https://github.com/1774630667qq-alt/Wish2Care/commits/main/docs/handoffs/043-v3-m3-native-macro-cad-and-greenfield-synthesis-review.md)及 [main 的 CI 推送记录](https://github.com/1774630667qq-alt/Wish2Care/actions/workflows/ci.yml?query=branch%3Amain+event%3Apush)。由最终发布检查按归档 SHA 读取第二次运行。

## 1. 本阶段目标

将 M1 解编译为嘉立创EDA 4.1.126 原生文件夹工程，从保存后的 `.epcb2` 重建 M2 电路并调用同源 C99 核心。交付范围为 T1 床头、T2 卫浴与床头、T4 独立厨房节点。T4 保留四节点综合解与主机通信测试，原生建板只选 `kitchen`。

**实板上电仍需阻断。** 三块双源板在 5 V 平台满足 042 的反向电流要求。拔电时电池端有反向脉冲，卫浴板雷达启动引起 MCU 欠压。波形指标和仿真限制见 §4、§6。

## 2. 已完成工作与提交

| 业务提交 | 内容 |
|---|---|
| [`23e18689`](https://github.com/1774630667qq-alt/Wish2Care/commit/23e186899c945d1cd5d1eea0973de72071eaeaf9) | 对齐 XH、PTC 与实装引脚，按自建会话和器件语义核验 |
| [`1b701efb`](https://github.com/1774630667qq-alt/Wish2Care/commit/1b701efb30a8dd861dc972bc015877117eab4ad2) | 从真实引脚热点生成原理图，核对 NC、导入焊盘和固件绑定 |
| [`6df929ee`](https://github.com/1774630667qq-alt/Wish2Care/commit/6df929ee26866472ec2bccf8af5edea65ad54792) | 宏块布局、通道容量预筛、动态 0.1 mil 布线和 20 变体基准 |
| [`8fb626ac`](https://github.com/1774630667qq-alt/Wish2Care/commit/8fb626ac39b70d885f3cd81ae48689a3f3f0139d) | 从新板提取电路，联算电源、雷达、拉绳和厨房并发采样 |
| [`cb4434a0`](https://github.com/1774630667qq-alt/Wish2Care/commit/cb4434a069e43e4fbb81fe3ce4e447fe2f9b261f) | 交付建图命令、三套原生工程、冷重开及制造核验 |
| [`29cd32f7`](https://github.com/1774630667qq-alt/Wish2Care/commit/29cd32f7d80b38deb504bd47add6b63fc6f06055) | 串联八项门禁，绑定 R6 原始记录、双平台 JUnit 和两次 CI |

- `wish2care/v3/` 的器件库、报价、原生解析与物理提取保留 R6 料号，区分新旧 XH。`tools/eda_boundary/v3_cad_qualification.py` 与 `eda_adapter/v3/` 按精确料号核对只读器件记录，整库 SHA-256 用于追溯。三套工程分别核对 23、26、22 种实装料号。
- `eda_adapter/v3/build.py`、`sch_compiler.py`、`parity.py` 从空注册表建板，按功能区放置器件，运行时读引脚热点、生成正交连线和命名网络、显式标记 NC。保存并等待一致性屏障，原理图严格 DRC 通过后执行 `importChanges`。逐焊盘比较 IR、原理图、运行中 PCB 和保存文件。布线后和冷重开后再核对。
- `macro_placer.py`、`dynamic_freerouting.py`、`pcb_compiler.py` 由局部宏块几何生成板框、四角安装孔、板边退让和 RF 禁布区，按通道容量筛选槽位。将非网格焊盘中心重定基并反向平移焊盘轮廓，按 10 / 20 mil 信号 / 电源线宽、6.6 mil 净距求解 DSN，量化 SES 后回导。`gnd_continuity.py` 用实铺多边形、接地焊盘、走线及过孔核对跨层连通性。
- `greenfield_physics.py`、`cosim.py`、`power_model.py`、`sense_model.py`、`firmware/v3_core/cosim_bridge.c` 联合验证实装电源、模拟量和 C 输出。`eda_adapter/v3/archive.py` 可在无编辑器环境重算布局、网表、铜、制造文件与仿真，检查保存的原生回执。

## 3. 交付物与冷重开图纸

归档根目录为 [`artifacts/v3/043-m3-native-macro-cad/`](../../artifacts/v3/043-m3-native-macro-cad/)。原生工程分别为 [T1](../../artifacts/v3/043-m3-native-macro-cad/native/t1_bedside/t1_bedside.eprj3)、[T2](../../artifacts/v3/043-m3-native-macro-cad/native/t2_wireless/t2_wireless.eprj3)、[T4 厨房](../../artifacts/v3/043-m3-native-macro-cad/native/t4_kitchen/t4_kitchen.eprj3)。复制工程时带上同目录的 `sch/`、`pcb/`、`panel/`。表中序号对应 `sch/SchematicN/P1.esch2` 和 `pcb/PCBN.epcb2`。

| 板 | 工程 / 序号 | 原理图（px） | PCB（px） | 制造数据与原生记录 |
|---|---|---|---|---|
| T1 床头 | `t1_bedside` / 1 | [sheet.png 2400 × 1711](../../artifacts/v3/043-m3-native-macro-cad/evidence/t1_bedside/bedside/sheet.png) | [pcb.png 1570 × 910](../../artifacts/v3/043-m3-native-macro-cad/evidence/t1_bedside/bedside/pcb.png) | [BOM](../../artifacts/v3/043-m3-native-macro-cad/evidence/t1_bedside/bedside/bom.csv) · [PnP](../../artifacts/v3/043-m3-native-macro-cad/evidence/t1_bedside/bedside/pnp.csv) · [Gerber](../../artifacts/v3/043-m3-native-macro-cad/evidence/t1_bedside/bedside/gerber.zip) · [回执](../../artifacts/v3/043-m3-native-macro-cad/evidence/t1_bedside/bedside/board.json) |
| T2 卫浴 | `t2_wireless` / 1 | [sheet.png 2400 × 1711](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bathroom/sheet.png) | [pcb.png 1241 × 880](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bathroom/pcb.png) | [BOM](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bathroom/bom.csv) · [PnP](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bathroom/pnp.csv) · [Gerber](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bathroom/gerber.zip) · [回执](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bathroom/board.json) |
| T2 床头 | `t2_wireless` / 2 | [sheet.png 2400 × 1711](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bedside/sheet.png) | [pcb.png 1241 × 880](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bedside/pcb.png) | [BOM](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bedside/bom.csv) · [PnP](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bedside/pnp.csv) · [Gerber](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bedside/gerber.zip) · [回执](../../artifacts/v3/043-m3-native-macro-cad/evidence/t2_wireless/bedside/board.json) |
| T4 厨房 | `t4_kitchen` / 1 | [sheet.png 2400 × 1711](../../artifacts/v3/043-m3-native-macro-cad/evidence/t4_kitchen/kitchen/sheet.png) | [pcb.png 1241 × 880](../../artifacts/v3/043-m3-native-macro-cad/evidence/t4_kitchen/kitchen/pcb.png) | [BOM](../../artifacts/v3/043-m3-native-macro-cad/evidence/t4_kitchen/kitchen/bom.csv) · [PnP](../../artifacts/v3/043-m3-native-macro-cad/evidence/t4_kitchen/kitchen/pnp.csv) · [Gerber](../../artifacts/v3/043-m3-native-macro-cad/evidence/t4_kitchen/kitchen/gerber.zip) · [回执](../../artifacts/v3/043-m3-native-macro-cad/evidence/t4_kitchen/kitchen/board.json) |

`evidence/<工程>/family.json` 保存完整 M1 解，`project.json` 保存构建和冷重开两次会话、器件记录、工程树及逐文件严格校验。每板目录另含 `board.dsn`、`projected.ses`。下列结果可从 [清单](../../artifacts/v3/043-m3-native-macro-cad/sha256-manifest.json) 按文件逐一复核。

## 4. 已执行验证

### 4.1 原生检查、四层对账与真实覆铜

`schematics.json`、`parity.json`、`routing.json`、`boards.json` 对应 V3M3-02 至 05。四板共 151 个器件、580 个焊盘。每块板在生成与冷重开两轮检查中均为严格模式，原理图无发现，PCB 无违例与飞线。15 份工程文档通过 `format validate --lenient false`，错误和警告均为零。各板全部地焊盘跨层连成一个分量。下表列顶、底层覆铜至异网图元的净距下界，最后一列为冷重开记录。

| 板 | Gerber 外形 mm | 器件 | 网络 | 焊盘 | NC | 峰值通道占用 % | 覆铜净距 mil 顶 / 底 | 地焊盘 | 浮铜岛 | SCH / PCB / 飞线 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T1 床头 | 68.326 × 64.008 | 40 | 22 | 149 | 39 | 56.25 | 12.0615 / 12.0993 | 35 | 0 | 0 / 0 / 0 |
| T2 卫浴 | 72.644 × 66.294 | 28 | 17 | 121 | 40 | 40.00 | 12.0993 / 12.0993 | 22 | 0 | 0 / 0 / 0 |
| T2 床头 | 74.676 × 69.088 | 44 | 24 | 160 | 40 | 64.29 | 12.0301 / 12.0993 | 37 | 0 | 0 / 0 / 0 |
| T4 厨房 | 74.676 × 59.690 | 39 | 22 | 150 | 42 | 66.67 | 12.0993 / 12.0993 | 32 | 0 | 0 / 0 / 0 |

| 板 | 原理图导线 | 标签 | 保存线段 | 过孔 | 覆铜裁切 | 地铜图最小净距 mil |
|---|---:|---:|---:|---:|---:|---:|
| T1 床头 | 108 | 188 | 317 | 35 | 1 | 6.60 |
| T2 卫浴 | 80 | 136 | 256 | 23 | 0 | 6.60 |
| T2 床头 | 118 | 206 | 357 | 34 | 1 | 6.60 |
| T4 厨房 | 105 | 183 | 309 | 30 | 0 | 6.60 |

全部走线和过孔通过 0.1 mil 网格复算。T2 以标准无线需求加「床头拉绳监督回路、柔光夜灯。」综合。两板仅有 ESP-NOW 对端，经四层对账、BOM、制造与固件检查，SP3485 `C8963`、120 Ω `C22787`、MCP6002 `C7377`、PJ-327F `C128989` 均为零。对应主机检查为 T1 9 项、扩展 T2 160 项、完整 T4 279 项。

### 4.2 可布性基准

[20 组变体](../../artifacts/v3/043-m3-native-macro-cad/routability-benchmark.json) 按实装 SKU 多重集去重，来自 T1 / T2 / T3 / T4 各 15 / 3 / 1 / 1 组，每板 14 至 48 个器件、2 至 7 个连接器。占用超过 75% 的割集在路由前扩宽。04、16、18、19 号分别扩宽 2、1、1、1 次，送入路由器时最大占用 75%。首次 FreeRouting 布通 20/20，受限调整后仍为 20/20，无需第二次路由。全部 SES 回算无未布网、净距违例或离格点。此统计覆盖离线求解，嘉立创EDA 实机 DRC 覆盖上表四块交付板。

### 4.3 新生板与 R6 物理对照

[新板实装仿真](../../artifacts/v3/043-m3-native-macro-cad/greenfield-physics.json) 与 [041 E2](../../artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/E2.json) 使用各自版图上的管脚方向。TVS 单独用 5 V 串 50 Ω 测试。新板 `C113952` 的 2 脚接地，`C80270` 为 1 A 保持电流的 0805L100WR。`C15127` 的 2 / 3 脚分别为 S / D。新板按 500 至 2825 µs 的 5 V 平台检查 1 mA 上限，另统计 2825 至 3000 µs 拔电窗口。R6 的 277.30 mA 取自原 E2 全程峰值，旧板电池与负载条件不同，未按新窗口重算。

| 板 | TVS 1 脚阴极 | 隔离测试 V | Q1 S / D | 反向峰值 mA（R6 全程，新板平台） | 拔电峰值 mA | 拔电高于 1 mA 时长 µs | 回灌电荷 µC |
|---|---|---:|---|---:|---:|---:|---:|
| R6 PCB1 | GND | 0.8013 | VBAT / VSYS | 277.30 | — | — | — |
| T1 床头 | VBUS_PROT | 5.0000 | VSYS / VBAT | 0.3964 | 1121.00 | 80.40 | 33.659 |
| T2 床头 | VBUS_PROT | 5.0000 | VSYS / VBAT | 0.3941 | 1101.06 | 81.65 | 33.525 |
| T4 厨房 | VBUS_PROT | 5.0000 | VSYS / VBAT | 0.3980 | 1117.07 | 80.67 | 33.660 |

- T1 / T2 床头按 ARMED、PANIC、OPEN、SHORT 顺序进行三帧判定，末帧分别为 1341 / 734 / 2263 / 0 mV 和 1340 / 733 / 2261 / 0 mV。3000 µs 检出掉电，导引灯切换到 120‰。两板带灯 / 关灯的负载电荷分别为 183.17 / 159.38 µC 和 182.98 / 159.28 µC。
- T2 卫浴电池上下分压臂均约 100 kΩ。16.5 Ω 雷达等效负载启用后为 3.226 V、195.49 mA。台架强制 GPIO 拉低后为 0.835 mV、0.022 µA。电池供电策略仍开启雷达，关断测试单独验证隔离。
- T4 厨房以 1250 µs 间隔交织采样。2200 W 激励在 40、80 ms 输出均为 2200.852 W，误差 0.03872%。30 ms 高量程采到第 8 点时漏水输入 1645 mV，同时锁存并发帧，最大阻塞 0 µs。卫浴板也在 30 ms 锁存并发出漏水事件。
- XH 相邻信号焊盘实测 2P `C64520` 为 2.49936 mm，4P `C161861` 为 2.499995 至 2.5000204 mm，5P 雷达 `C146128` 为 2.540 mm。四板未装 3P `C161860`，该料由实库与 039 CAD-Q2 原生样片测试覆盖。

### 4.4 冻结基线、会话与双平台测试

- `tools/verify_v3_m3.py --engineering` 通过 V3M3-01 至 06。`regression.json` 绑定 039、041 两套原始清单、V3G-02 至 09、V3M2-02 至 06 和 R6 原始报告。标准 T1 至 T4 使用 GCC 15.2 主机检查 9 / 141 / 227 / 279 项，PlatformIO 生成 10 对 ESP32 ELF / BIN，编译警告为零。
- Windows 工程自检中冻结 R6 原判 **13/14**，仅 RG-02 因全局活跃 CLI 数为 1 未通过。按 042 §2.2 核对同次 `session list` 原始响应 SHA-256，唯一活跃 CLI 属于仓外工程，未识别和 Wish2Care 残留均为零。`regression.json` 的 `r6.registry`、`r6.after` 可与 `r6-14-gates.json` 的 `RG-02` 核对。三套交付工程各自建一次可见会话和一次冷重开会话，6 个独立 ID 均 `closed`，每次前后各有 1 个外部 CLI。外部会话仅保留路径摘要，未附着或关闭。
- Windows 工程自检通过 1370 项和 10 个子测试，零跳过。业务提交的 [Ubuntu 作业](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49467946994/job/152280891752) 用时 150 秒，通过 1369 项，唯一跳过项是 Windows 专用 `test_freerouting_dsn_to_ses_smoke`。两平台 M3 同为 26 个文件、563 项，包含全部四板离线回放，零失败、零错误。Ubuntu 用 ngspice 45.2 复跑 M2 和 M3，两个回执来自同一份 JUnit，摘要 `ae77f96f2381af173f36f657401cd7a23a852a36c6821770ce8b7b126783e765`。
- [八项报告](../../artifacts/v3/043-m3-native-macro-cad/m3-closure-report.json)、[双平台证据](../../artifacts/v3/043-m3-native-macro-cad/platforms.json)、[交付回执](../../artifacts/v3/043-m3-native-macro-cad/delivery.json) 绑定已推送的业务提交与本单字节。RG-14 在干净业务树重跑全量 Windows 测试并扫描受管文件。归档后独立运行同一门禁，核验本单、归档清单、两次 CI 和远端 `main`，最终结果输出在 D 盘，不改写已提交证据。

### 4.5 Windows PowerShell 5.1 复验

在仓库根目录执行。使用 D 盘 Python 3.12 环境、GCC 15.2、ngspice 47、已安装的 PlatformIO 与 R6 构建目录。完整发布检查还需 `gh` 可读取本仓库 Actions，当前分支为已发布且干净的 043 `main`。工程复验在 `tools/verify_v3_m3.py` 后加 `--engineering`，适用于审核方已更新交接单的情况。

```powershell
$root = 'D:\Wish2Care_Toolchains'
$py = "$root\venv\Scripts\python.exe"
$env:TEMP = $env:TMP = $env:TMPDIR = "$root\tmp"
$env:WISH2CARE_TOOLCHAIN_ROOT = $root
$env:PLATFORMIO_CORE_DIR = "$root\platformio"
$env:PIP_CACHE_DIR = "$root\pip-cache"
$env:PYTHONUTF8 = $env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = (Get-Location).Path
$env:WISH2CARE_ENABLE_NETWORK_MODE = '0'
$env:GODEBUG = 'http2client=0'
$env:GH_PROMPT_DISABLED = '1'
$env:GIT_TERMINAL_PROMPT = '0'
& $py -B -u tools/verify_v3_m3.py
if ($LASTEXITCODE -ne 0) { throw 'M3 qualification failed' }
```

本次先执行 `tools/verify_v3_m0_m1.py --engineering --output-dir D:\Wish2Care_Toolchains\tmp\v3-043-esp32`，随后在 M3 命令附加 `--verify-builds-from D:\Wish2Care_Toolchains\tmp\v3-043-esp32`，重新生成源码，检查构建 ID、日志、镜像头和摘要。缺少原构建时直接运行上面的命令。默认输出在新的 D 盘临时目录。

以下命令可单独离线重算交付集。它复核严格 DRC 记录，重新求解 M1、核对网表和版图、解码并重算保存的 SES、执行 ngspice 和主机固件。Ubuntu CI 使用同一路径。实际编辑器检查在建板与冷重开时执行。

```powershell
& $py -B -m wish2care.cli build-native-cad --verify-archive
if ($LASTEXITCODE -ne 0) { throw 'Archive replay failed' }
```

如需复做实机建图，在已安装嘉立创EDA 4.1.126、只读标准库和 FreeRouting 的离线环境串行运行。使用 `family.json` 保留此次需求和板级选择。每次使用新目录，保留现有会话。

```powershell
$proof = 'artifacts/v3/043-m3-native-macro-cad/evidence'
$dest = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
& $py -B -m wish2care.cli build-native-cad "$proof/t1_bedside/family.json" --name t1_bedside -o "$dest/T1"
if ($LASTEXITCODE -ne 0) { throw 'T1 failed' }
& $py -B -m wish2care.cli build-native-cad "$proof/t2_wireless/family.json" --name t2_wireless --board bathroom --board bedside -o "$dest/T2"
if ($LASTEXITCODE -ne 0) { throw 'T2 failed' }
& $py -B -m wish2care.cli build-native-cad "$proof/t4_kitchen/family.json" --name t4_kitchen --board kitchen -o "$dest/T4"
if ($LASTEXITCODE -ne 0) { throw 'T4 kitchen failed' }
```

重跑 20 组离线布线基准可用下列命令。输出保留独立的求解目录。

```powershell
@'
from pathlib import Path
from tempfile import mkdtemp
from eda_adapter.v3.routability import benchmark
out = Path(mkdtemp())
print(out)
report = benchmark(out)
print(report['first_rate'], report['final_rate'])
raise SystemExit(int(not report['ok']))
'@ | & $py -B -
if ($LASTEXITCODE -ne 0) { throw 'Routing benchmark failed' }
```

## 5. 待审核事项与授权边界

请 Gemini 4 核验三套工程的原生建图、逐焊盘对账、覆铜边界、连接器朝向及全部冷重开 PNG，逐项对照 C113952、C15127、C80270、雷达及 XH 的数据手册。v0.3、R6、039、041 保持只读，未创建正式 `designs/care_mesh_pro/`。本轮无新增用户拍板请求。

## 6. 已知问题与风险

1. **USB 拔电反灌。** `greenfield-physics.json` 的 `oring` 将 5 V 平台和拔电区间分开。拔电时储能电容经已导通的 PMOS 向电池放电。三块板均有约 1.1 A 的反向峰值。上电前须评估独立反向阻断、限流、电池可接受的脉冲及器件热应力。
2. **雷达启动欠压。** `t2_wireless/bathroom` 的 `radar.enable_min_rail_v` 为 2.4357 V，低于 3 V 约 64.26 µs。台架保持门控，后一采样点按独立重启处理。需验证限斜率开关、电源完整性和实机复位恢复。不能据此推断无缝运行或 180 天续航。
3. **模型范围。** 电源采用一阶开关、等效负载及 3.8 V 电池源，CT 以标称输入和校准模型测试。仿真时间指虚拟时钟。未实测浪涌、温升、射频、机械装配、ADC 漂移或电池安全。制造文件和原生 DRC 通过仅供工程审核，不构成打样、上电、医疗或安规批准。

## 7. 独立复核交接

请 Gemini 4 从发布的 043 提交复跑八项门禁，复核 `delivery.json` 与 `platforms.json` 对应的业务提交，再以归档提交的独立 CI 与本地最终报告核验两个提交的关联。用 `regression.json` 对照原始 `r6-14-gates.json`，检查外部会话归属、器件语义和两个瞬态反例。M4 尚未启动。

## 8. 独立审核结论

- 审核人：待审核
- 审核裁决：`pending`

## 9. 阶段完成判定

以 `tools/verify_v3_m3.py` 在归档提交上输出 `published archive`、8/8 及两个独立的成功 CI 回执作为工程交付判据。独立审核与下一阶段规划由 Gemini 4 签发。
