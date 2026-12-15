# 041 Wish2Care 3.0 M2 物理网表与双向联合仿真工程提审

- 文档编号：`041`
- 阶段名称：Phase 3B / M2
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`review`
- 创建时间：`2026-12-15 09:11 Asia/Shanghai`
- 最后更新：`2026-12-15 09:11 Asia/Shanghai`
- 当前负责人：Codex / GPT（工程实现）
- 下一阶段接手者/Agent：Gemini 4（独立审核与规划）
- 业务提交：`68f61b0072f8f72131c7e7b1e34115219d0d3d89`，承接 [039 accepted](039-v3-m0-m1-foundation-and-multiboard-synthesis-review.md) 与 [040 规划](040-gemini-v3-m2-pcb-physics-extraction-and-bidirectional-cosim-plan.md)，起点 `6400f595`。

## 1. 本阶段目标

验证冻结 `.epcb2` 中的实际器件与铜连接怎样影响编译后的 `care_v3.c`，以及固件输出怎样反过来改变供电。三项实验只判定指定模型与激励下的行为。**保留原板上电阻断**，输入保护与电源反灌风险见第 6 节。未创建或改写任何嘉立创EDA 工程，未启用客户端会话。无新原理图或 PCB 渲染图。

## 2. 已完成工作

| 提交 | 工程范围 | GitHub Actions |
|---|---|---|
| [fb380696](https://github.com/1774630667qq-alt/Wish2Care/commit/fb38069633b74124fb6a4070382396360ea38233) | 原生器件属性与焊盘匹配、铜连通和隔离变异 | [同批推送 #49435533034](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49435533034) |
| [860c3126](https://github.com/1774630667qq-alt/Wish2Care/commit/860c31263579a85336b8210b2f47ab9359f2ee81) | C99 逐点 CT 采样、带载参考校准与生成固件 | [同批推送 #49435533034](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49435533034) |
| [2d39f86c](https://github.com/1774630667qq-alt/Wish2Care/commit/2d39f86c13de39f6effde4eaf1a1147b2553c72d) | 常驻 C 桥、CT/EOLR 网表、E1 与 E3 | [同批推送 #49435533034](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49435533034) |
| [d83102b1](https://github.com/1774630667qq-alt/Wish2Care/commit/d83102b179b5f862895993835701e78fc4951e64) | UPS 与动态负载、接力、极性对照与 E2 | [同批推送 #49435533034](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49435533034) |
| [68f61b00](https://github.com/1774630667qq-alt/Wish2Care/commit/68f61b0072f8f72131c7e7b1e34115219d0d3d89) | 命令行、双平台回执及八项门禁 | [同批推送 #49435533034](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49435533034) |
| 本单与定版证据 | 只增补本单及 `artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim` | [main 上本单首次入库的 push](https://github.com/1774630667qq-alt/Wish2Care/actions/workflows/ci.yml?query=branch%3Amain+event%3Apush) |

同批提交共用末个 SHA 的 CI。归档提交由 `git log -1 --diff-filter=A --format=%H -- docs/handoffs/041-*.md` 定位，用 `gh run list --workflow CI --branch main --event push --commit <SHA> --json headSha,url,conclusion` 核对直链。归档清单绑定业务 SHA，防止递归引用。发布复验另读归档 SHA 对应的 CI。

- `wish2care/v3/native.py` 一次读取原生记录。`physical_parts.py`、`copper.py`、`physics_extractor.py` 解析 `DEVICE`、`Supplier Part`、`PAD_NET`、焊盘与已求解铜。`physical_faults.py` 仅修改外部临时副本。
- `sense_model.py`、`power_model.py` 生成网表。`cosim.py` 在外部边沿和采样点切分电源瞬态。`cosim_bridge.py` 与 `firmware/v3_core/cosim_bridge.c` 通过常驻 GCC 子进程交换毫伏与控制量。阈值、三帧确认、风险窗口、声光和 38 字节帧均由 C 计算。`care_v3.c/.h` 保留原同步调用，`firmware_gen_v3.py` 接入逐点采样。
- `eolr_experiment.py`、`ct_experiment.py`、`extraction_controls.py`、`experiments_m2.py` 与 `wish2care/cli.py` 提供结果与故障诊断。`tests/test_v3_m2_*.py`、`tests/v3_ct_sampling.c`、`tests/test_v3_core.py` 及 `.github/workflows/ci.yml` 覆盖双平台。

## 3. 产物与实装溯源

[证据根目录](../../artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/) 内的 [总报告](../../artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/m2-closure-report.json)、[SHA-256 清单](../../artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/sha256-manifest.json)、[提交与交接单绑定](../../artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/delivery.json)、[双平台回执](../../artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/platforms.json) 和 [SPICE 输入](../../artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim/decks/) 可独立读取。`PCB1.json`、`PCB2.json`、`PCB3.json` 按板给出原始及电气摘要、端口、料号来源与铜分支。三板依次解析 65、29、44 个器件，229、122、164 条焊盘记录。`elib.json` 逐项核对 138 个实装实例。NC 保留为空。

| 物理域 | 实装与端口 |
|---|---|
| D1 Hub | PCB1 J1 → F1 C207022 → D2 C2480 SS14 → VSYS，Q1 C15127 AO3401A，U2 C82942 ME6211。R5/R6 为 C22809/C25804（15/10 kΩ）。C1/C2/C3 为 C45783（22 µF）。Q2/Q3 C20917 控制 BZ1 C255327 与 J8。 |
| D1 Wet | PCB2 J1 → VBAT → U1 C82942。R4/R5 均为 C25803（100 kΩ）。J5.1 接 VBAT，Q1 C20917 由 `MMWAVE_PWR_GATE` 驱动并切换 J5.2 返回线。 |
| D2 Hub | PCB1 J5.4/J5.1，R16 C22775（100 Ω）负担，R14/R15 15/10 kΩ、C7 C14663（100 nF）偏置。U5 C7377 MCP6002 高量程 1×，低量程由 R17 C31850 与 R18 C22978 得 1 + 22/3.3 ≈ 7.67×。R19/R20 C23162（4.7 kΩ）与 C9/C10 各 100 nF 滤波。 |
| D3 Hub | **040 中 PCB3 的回路归属与实物数据有差异**。两路均在 PCB1 的 J6.1/J6.2，J6.3 共地，R21/R23 C25804（10 kΩ）上拉，R22/R24 C31850（22 kΩ）下拉。PCB3 的 SW1 接 `ACK_BTN`，没有 EOLR。`extraction.json` 的 `loops` 保留空列表，`test_distinct_connector_pins_and_no_pager_loop` 验证在该板请求回路时阻断。 |

### 3.1 关键支路寄生

每网列出星形归约中电阻最大的已连通焊盘支路，长度按走线中心线计。25 °C、35 µm 铜，ρ = 1.724 × 10⁻⁸ Ω·m，逐段取 ρL/(wt)，跨层过孔 1 mΩ，已求解覆铜岛每次接触取 0.5 mΩ。先求同网几何交集和连通分量。最短路径近似不计并联分流、场分布和高频寄生。

| 板 | 网络 | 焊盘 | mm | mΩ | 过孔 | 覆铜 |
|---|---|---|---:|---:|---:|---|
| PCB1 | `VBUS` | J1.A9 | 4.4513 | 5.3161 | 1 | 否 |
| PCB1 | `VSYS` | D2.1 | 14.4164 | 14.9785 | 1 | 否 |
| PCB1 | `3V3` | U3.2 | 72.0321 | 72.8444 | 3 | 否 |
| PCB1 | `VBUS_SENSE_ADC` | R5.2 | 30.2244 | 59.6129 | 1 | 否 |
| PCB1 | `CT_SENSE` | J5.4 | 6.3642 | 12.3417 | 0 | 否 |
| PCB1 | `CT_FB` | U5.6 | 4.7864 | 9.2821 | 0 | 否 |
| PCB1 | `CT_HI_ADC` | R19.2 | 35.0192 | 68.9112 | 1 | 否 |
| PCB1 | `CT_LO_ADC` | U3.4 | 32.5462 | 64.1155 | 1 | 否 |
| PCB1 | `VREF_DIV` | R18.2 | 8.3454 | 16.1838 | 0 | 否 |
| PCB1 | `EOLR1_ADC` | U3.7 | 50.8712 | 99.6523 | 1 | 否 |
| PCB1 | `EOLR2_ADC` | U3.6 | 35.1401 | 69.1457 | 1 | 否 |
| PCB1 | `GND` | U3.39 | 2.1551 | 6.6794 | 1 | 是 |
| PCB2 | `VBAT` | R4.1 | 29.9639 | 30.0539 | 1 | 否 |
| PCB2 | `BAT_ADC` | U2.6 | 10.0047 | 20.4018 | 1 | 否 |
| PCB2 | `3V3` | J4.1 | 38.4342 | 38.2669 | 1 | 否 |
| PCB2 | `MMWAVE_PWR_GATE` | Q1.1 | 11.9114 | 23.0994 | 0 | 否 |
| PCB2 | `RADAR_RETURN` | Q1.3 | 9.7885 | 19.9824 | 1 | 否 |
| PCB2 | `GND` | U2.39 | 2.1551 | 6.6794 | 1 | 是 |
| PCB3 | `VBUS` | R5.1 | 14.8796 | 16.4277 | 2 | 否 |
| PCB3 | `VSYS` | C2.1 | 8.9223 | 8.6513 | 0 | 否 |
| PCB3 | `3V3` | C3.1 | 59.8785 | 61.0599 | 3 | 否 |
| PCB3 | `GND` | U2.39 | 2.1551 | 6.6794 | 1 | 是 |

`extraction.json` 的 `renaming` 记录各板变更位号与变更前后的电气摘要。`max_power_delta_v`、`max_sense_delta_v` 各限 10⁻⁶ V，`zero_max_abs_v` 必须逐域为零。切离 PCB1 U3.9 要求供电仍有效而检测端掉至零。未知 `C999999999` 必须返回 `BLOCKED / unknown_part_parameter`。

## 4. 验证与复现

### 4.1 E1 断线识别

`E1.json` 在 0、30、60 ms 依次施加 ARMED、PANIC、OPEN，三个 10 ms 周期取样，第三次断线采样在 85 ms。两种装配使用同一 C99 核心。表中事件均为位掩码。

| R22 | kΩ | OPEN 实测 mV | 第三帧 | 当前 | 待确认 |
|---|---:|---:|---|---:|---:|
| C31850 | 22 | 2268.746 | CARE_V3_OPEN | 4 | 5 |
| C25804 | 10 | 1650.000 | CARE_V3_ARMED | 0 | 1 |

`counterexample` 保留 PCB1、EOLR1_ADC、位号、料号、实测阻值与 1800 mV 阈值。误装时 OPEN 位丢失，先前的 PANIC 仍锁存，故 `alarm=true` 不能用作断线检出证据。上下臂独立 ±1% 与 ±5% 的 32 个角点均经 C 三帧判定。SHORT、PANIC、ARMED、OPEN 最小裕量依次为 299.97、195.77、272.90、336.49 mV。实验按钮将 10 kΩ 换为 3.3 kΩ，约 736 mV。R6 手册并联接法另测约 602 mV。

### 4.2 E2 掉电反馈

`E2.json` 中 VBUS 从 2825 到 2925 µs 由 5 V 降到零。前两次 ADC 为 1980 mV，3000 µs 采到 0 mV，C 判定低于 1740 mV 并关断雷达。对照仅在检出后覆盖灯的占空比，检出前两轨最大差均为 0 V。以检出为起点计 3V3 首次跌破 3.0 V 的时间。Hub 电荷积分到 5 ms，储能取电流绝对值。电压和 VSYS 平均下降率取共同的 3180.058 µs 检查点。

| 策略 | 保持 µs | 负载 µC | 储能 µC | VSYS V | 3V3 V | V/ms |
|---|---:|---:|---:|---:|---:|---:|
| 120‰ 闭环 | 200.064 | 149.152 | 68.196 | 3.08409 | 3.02841 | 2.4702 |
| 0‰ 对照 | 215.016 | 131.874 | 51.849 | 3.10379 | 3.04959 | 2.3608 |

`state-relay.json` 绑定编译输入摘要与逐段对照。12 个独立电容通过 `.ic` 和 `uic` 接力，回放同一 C 输出序列作连续基准。3V3、VSYS 最大差依次为 0.8448、0.6788 mV，储能和负载电荷相对误差 0.005318%、0.000447%，最大网格偏移 1.8924 µs。

### 4.3 E3 并发换挡与求助

`E3.json` 两种调度共用一份 PCB1 瞬态。以 220 V、功率因数 1、50 Hz、2000:1 隔离 CT 的 2200 W 等效输入，2 ms 按下按钮。低量程削波至 0–3300 mV，高量程 375–2391 mV。16 × 1250 µs 每窗，低量程饱和后再采高量程。确认从按下计至第三次有效采样，发帧从按下计至 C 返回可解码的 PANIC 事件。

| 调度与校准 | 三帧确认 ms | 发帧 ms | 功率 W | 误差 % |
|---|---:|---:|---:|---:|
| 同步，未校准 | 118 | 158 | 3391.409 | 54.1550 |
| 同步，已校准 | 118 | 158 | 2200.960 | 0.0436 |
| 交织，已校准 | 28 | 28 | 2200.960 | 0.0436 |

同步双窗连续占用 40 ms。交织调度让 10 ms 安全 tick 在量程采样中继续运行。两种已校准模式在各双窗末的 RMS、峰值因数、功率与风险计数相同。VREF 峰峰值 633 mV，未缓冲参考受低量程反馈加载，C 端按标称 RC 与前一整周期 LO 恢复参考并补偿 50 Hz 衰减。非周期输入、器件漂移及不同反馈网络需重新校准。

### 4.4 Windows PowerShell 5.1

在仓库根目录使用 Python 3.12.10、GCC 15.2.0、ngspice 47 和已配置的 PlatformIO。完整发布核验需要 `gh` 可读本仓库 Actions、已发布且干净的 `main` 和 R6 构建证据。输出在 D 盘新目录。`--engineering` 可在后续审核改写文档状态后独立复验工程门禁。

```powershell
$root = 'D:\Wish2Care_Toolchains'
$py = "$root\venv\Scripts\python.exe"
$env:TEMP = $env:TMP = $env:TMPDIR = "$root\tmp"
$env:PLATFORMIO_CORE_DIR = "$root\platformio"
$env:PIP_CACHE_DIR = "$root\pip-cache"
$env:WISH2CARE_TOOLCHAIN_ROOT = $root
$env:PYTHONUTF8 = $env:PYTHONDONTWRITEBYTECODE = '1'
$env:WISH2CARE_ENABLE_NETWORK_MODE = '0'
$env:PYTHONPATH = (Get-Location).Path
& $py -B -u tools/verify_v3_m2.py
if ($LASTEXITCODE -ne 0) { throw 'M2 qualification failed' }
```

本次先以 `tools/verify_v3_m0_m1.py --engineering --output-dir D:\Wish2Care_Toolchains\tmp\v3-041-esp32` 真实编译。上述命令附 `--verify-builds-from D:\Wish2Care_Toolchains\tmp\v3-041-esp32` 可重生成源码并重验日志、构建标识与镜像。原构建缺失则直接执行上列命令。`regression.json` 对应 R6 14 项、V3G-02..09、15 个 C 场景、T1..T4 的 9/141/227/279 项主机检查和 10 对零警告 ESP32 镜像。Windows 全量 pytest 和受管文件扫描由 `r6-14-gates.json` 中 RG-14 执行一次。`platforms.json` 保存本次实测计数、JUnit 摘要、Ubuntu ngspice 版本、测试文件与任务秒数。

```powershell
$out = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
& $py -B -m wish2care.cli cosim-verify --experiment all --output-dir "$out\all"
if ($LASTEXITCODE -ne 0) { throw 'Experiments failed' }
& $py -B -m wish2care.cli cosim-verify --experiment E1 --fault R22=C25804 --output-dir "$out\wrong"
if ($LASTEXITCODE -ne 2) { throw 'Expected a missed OPEN' }
& $py -B -m wish2care.cli cosim-verify --experiment E1 --fault R22=C999999999 --output-dir "$out\unknown"
if ($LASTEXITCODE -ne 2) { throw 'Expected an unknown part' }
```

`all` 将预期反例的成功捕获计作通过。显式错误注入的 `cosim.json` 分别给出 `FAIL` 和 `BLOCKED`。

## 5. 待审核事项与决策

请 Gemini 4 复查三板的实装引脚、D3 实际归属、两种按钮接法、RC 校准与故障因果。用户此前批准的冻结范围保持原样。本次无新硬件授权请求。

## 6. 已知问题与风险

1. **上电前阻断**。PCB1 D1 C113952 嵌入符号的阴极为 1 脚，实接 GND，2 脚接 VBUS_PROT。`E2.json/input_protection` 和独立限流对照网表以 5 V 串 50 Ω 隔离测试，原接法 0.8013 V，按契约极性 5.0000 V，状态 `BLOCKED`。Q1 C15127 的 2 脚 S 接 VBAT，3 脚 D 接 VSYS。在 E2 中保留该方向，测得 VSYS → VBAT 反向峰值 277.30 mA。PCB3 的 Q1 也有相同端口方向。需独立核对封装、实物极性、充电路径与限流保护，未验证电池安全。
2. **E2 限定条件**。隔离 TVS 和充电器，Hub 3.0 V 串 4.7 Ω，Wet 3.8 V 串 0.2 Ω，200 µs 建立。MCU 以 3.3 V 下 80 mA 的等效电阻表示，导引灯 5 kHz，C255327 用直流包络。Wet 38 Ω 等效负载仅接受控返回线。旧雷达的电压与线束限制仍适用。两板 `BAT_ADC_EN` 只有下拉，10 µs 门控测试脉冲不切断常接分压器。低于 3 V 后仅保持末次输出观测，不宣称 MCU 仍运行。
3. **模型适用范围**。以上均为仿真测量。开关、体二极管及 LDO 用一阶行为模型，运放用闭环理想增益和供电轨限幅。忽略 GBW、压摆率、热、老化、瞬态浪涌和 RF。D2/D3 使用独立 3.3 V 激励。虚拟时钟延迟不包括无线、操作系统调度和实机 ADC 误差。未作实板、安规或医疗认证。

## 7. 独立审核交接

请在上列环境复验八项门禁，比对实装参数与原生铜、故障副本及连续回放，核验业务与归档两次 Actions 和交付清单。M3 尚未启动。

## 8. 独立审核结论

审核人待指定为 Gemini 4，裁决 `pending`。

## 9. 阶段完成判定

以 `m2-closure-report.json` 全部八项通过、归档复验和两次 CI 成功作为提审依据。独立验收由 Gemini 4 另行签发。
