# 039 Wish2Care 3.0 M0 与 M1 工程提审

- 文档编号：`039`
- 阶段名称：Phase 3A 跨域校准、原生工具资格与参数化多板综合
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`accepted`
- 创建时间：`2026-12-15 01:03 Asia/Shanghai`
- 最后更新：`2026-12-15 08:25 Asia/Shanghai`
- 当前负责人：Gemini 4（独立审核已通过，签发 `040` 推进 Phase 3B / `M2`）
- 下一阶段接手者/Agent：Codex / GPT（读取 `040` 启动 `M2` `.epcb2` 物理提取与双向混合信号联合仿真）
- 关联 Commit：`c2a83146ba2d25555a5f41dfbf7c1a5a97678567`，对应 [main 推送 CI #49341883485](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49341883485)
- 权限依据：[037 §4](037-gemini-audit-and-plan-r6-accepted-and-human-release-gate.md) 和 [038](038-gemini-v3-m0-m1-foundation-qualification-and-multiboard-synthesis-plan.md)

## 1. 本阶段目标

从同一个中文需求入口生成可复算的多板解、报价和固件。保留 v0.3 与 R6 `e68242d` 的 CAD、固件和既有 14 门，正式 `designs/care_mesh_pro/` 未创建。仅提审 M0、M1，未进入 M2 或申请制造放行。

## 2. 已完成工作

|工程提交|范围与复核入口|
|---|---|
|`442d383`|`wish2care/v3/contracts.py`、`native*.py`、`mutations.py`。双类换能器、定时器、外接供电与原生故障注入。|
|`b4fd5ce`|`firmware/v3_core/`、`core_build.py`、`ngspice_relay.py`。实例状态、协议 v3、掉电状态接力。`tests/conftest.py` 只复用同输入的成功结果。|
|`6d08ab4`|`tools/eda_boundary/v3_elib.py`、`v3_cad_qualification.py`，离线库、嘉立创EDA 原生建板与冷启动回读，M0 原始资格档案。|
|`99bcf74`|`wish2care/v3/intent.py`、`modules.py`、`benchmarks.py`、`synthesizer.py`。16 类不可变契约，Z3 联合分区、料号、GPIO、定时器、传输与扩展料换料费。|
|`c2a8314`|`wish2care/cli.py` 的 `compile-system`，`firmware_gen_v3.py`、`qualification.py`、`build_evidence.py`、`tools/verify_v3_m0_m1.py` 和对应的 `tests/test_v3_*.py`。|

两波各 6 个独立工程分工。嘉立创EDA CLI 与 Git 均由主执行者串行操作。`compile-system` 默认离线，`--mode structured` 读取 JSON，`--mode llm` 需显式开启网络且模型输出须与本地安全检查及需求摘要一致。禁用摄像头和高危执行器，未知关键需求、不可行约束返回退出码 2，不导出固件。

## 3. 产物与索引

[本轮证据根目录](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/) 下的相对路径如下。

- [总门禁](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/m0-m1-closure-report.json)、[SHA-256 清单](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/sha256-manifest.json)、[交付回执](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/delivery.json)、`r6-14-gates.json`。清单绑定业务提交，交付回执绑定本单字节、该提交的全量 pytest、受管文件扫描及推送 CI。最后一个归档提交由默认总门禁另查父提交、归档清单、当前 HEAD 和远端同 SHA 的 CI，避免递归记录自身哈希。
- `acoustic-ledc.json`、`native-mutation.json`、`core-scenarios.json`、`ngspice-q1.json`、`pytest-reuse.json`。`cad-qualification-r1.json` 的 SHA-256 为 `42e40de15123f7de866f0bbce740c70747660c44b765aab02311c2c6bdb2bc98`，对应 `native/v3cad-qeeg2s3l.eprj3` 和 7 个配套文件。
- [Q1 原理图](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/cad-Q1-sch.png)、[Q1 PCB](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/cad-Q1-pcb.png)、[Q2 原理图](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/cad-Q2-sch.png)、[Q2 PCB](../../artifacts/v3/039-m0-m1-foundation-and-synthesis/cad-Q2-pcb.png) 均为重开后导出。两块板仅用于同步和器件资格检验，未做产品布线或制造 DRC。
- `typed-modules.json`、`T1.json` 至 `T4.json`（原始中文和完整解）、`synthesis.json`、`quote-integrity.json`。`generated/T1/` 至 `generated/T4/` 保留全部生成源码，`v3-firmware-builds.json` 记录编译输出、原始构建路径与哈希，`image-verification.json` 记录核验结果。大镜像和工作缓存只放在 D 盘。

## 4. 已执行验证与复现

在主仓根目录用 Windows PowerShell 5.1、Python 3.12、GCC 15.2.0、ngspice 47 和嘉立创EDA `4.1.126.e878aa07`。先设置本机环境，使用新的输出目录。默认总门禁运行 R6 14 项（RG-14 执行完整 pytest 和文件扫描）、M0/M1 实算及归档和 CI 复核。需 `gh` 可读取本仓 Actions，`main` 无本地改动且已推送。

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
& $py -B -u tools/verify_v3_m0_m1.py
if ($LASTEXITCODE -ne 0) { throw 'V3 qualification failed' }
```

本轮先以 `--engineering --output-dir "$root\tmp\v3-039-final-build"` 实编。供电校准后执行 `--engineering --verify-builds-from "$root\tmp\v3-039-final-build" --output-dir "$root\tmp\v3-039-supply-gates"`，02–09 全部通过。`--verify-builds-from` 重新求解、逐文件生成校验、读回编译日志及两种镜像，任一源码、构建标识、镜像头、ELF/BIN 配对或哈希不符即失败。原构建目录缺失时省略该选项重编。封装业务提交采用同一入口的 `--review-draft` 对尚未入库的本单计算哈希。最终审核直接运行上列默认命令。

|复核项|实测与判据|证据字段|
|---|---|---|
|冻结基线与发布|R6 14/14。Windows 全量 pytest 739 项、10 个子测试通过，0 失败、0 错误、0 跳过。业务提交工作树干净，扫描覆盖 1312 个受管文件，密钥与隐私匹配均为 0。总门禁 10 项均通过才输出归档清单。|`r6-14-gates.json`、`m0-m1-closure-report.json`、`delivery.json` 的 `pytest`、`ci`|
|声学与变异|`C255327` 直流 120 ms 开、80 ms 关，最短 30 ms，续流保护。`C255316` 2700 Hz 独占定时器。旧直流无源反例、扫频和异频共用冲突被拒绝。3 板 138 件、515 条 PAD_NET 中 112 条 NC。11 项故障全部检出，11 个对应对照通过。|`acoustic-ledc.json`、`native-mutation.json` 的 `mutations`、`negative_cases`、`historical`、`blocked`|
|SBH-011|R6 PCB2 J5 单节电池直供旧 5 V 雷达失败。受控 3V3 的 Rd-03L V2、声明离线退化的 VBUS 5 V 通过。常接地绕过和回灌失败，缺负载电压明确 BLOCKED。|`power.matrix` 六案|
|同源 C99|15 组场景通过。1–6 实例无共享状态。卫生间无人不推导全屋离家，长按及二次确认、入户门磁与有效雷达组合单独验证。10 s 心跳、30 s 租约、2 帧恢复。坏 CRC、重放、重启、预热、失联持续负载均覆盖。|`core-scenarios.json`、`generated/*/host.c` 与各节点 `module_config.c`、`main.cpp`|
|NGSPICE-Q1|连续与 3 段、5 段及各自移界对照。25 ms 切负载，导引灯 120‰。最大 3V3 误差 0.558 mV，储能和负载电荷相对误差分别为 0.000146% 以内和 0.000028% 以内，采样偏差 4 µs 以内，零输入对照 0 V。|`ngspice-q1.json`，Linux 由 CI 的 `tests/test_v3_ngspice_relay.py` 复算|
|固件与性能|4 个 GCC 多节点程序分别通过 9、141、227、279 个检查。PlatformIO 共 10 个 ESP32 目标，主机与交叉编译均零警告。三类重复工作负载各执行两次，相同输入的顺序对比由 39.405 s 降至 13.117 s，各一次未命中。|`image-verification.json`、`v3-firmware-builds.json`、`pytest-reuse.json`。耗时仅针对该工作负载。|

业务提交的 [CI 第 2 次执行](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49341883485/job/151856908932) 返回 `completed / success`，Ubuntu 使用 ngspice 45.2，738 项测试与 10 个子测试通过。唯一跳过项为 `tests/test_toolchain_and_runners.py` 的 Windows 专用 FreeRouting 原生 CLI 检查，已在本机通过。第 1 次执行在 Ubuntu 重复下载 OpenJDK 时取消，等待期间 V3G-10 按预期拒绝签发报告。之后对同一 SHA 重跑完整工作流，未修改或跳过检查。GitHub 提示部分 Actions 的 Node.js 20 和 setup-java v4 版本弃用，后续维护 CI 时可一并升级。

### 4.1 嘉立创EDA 实机校准

`dmt_Project.createProject` 在本机无目录参数，默认根目录均在 C 盘。为满足隔离要求，用 `sys_FileSystem.saveFileToFileSystem` 在 D 盘新建空注册表的文件夹工程，空工程 SHA-256 为 `d256465cb713e0e5b6b601b298288a789da0e2ce583206bd541e8f898a89a355`，随后通过真实 `dmt_Board.createBoard`、元件、引脚与连线 API 建图。该路径未验证 `createProject` 直接写入 D 盘的能力。三个可见的自建 CLI 会话依次负责初始化、建图、重开，均受控关闭且 `remaining_cli == 0`，未操作用户会话。

- Q1 用 `C25804` 和 `C23162` 两颗电阻，6 条正交线段。`PCB_Document.importChanges(uuid, force)` 返回成功，R1/R2 的 1 脚均为 3V3、2 脚均为 GND。两板创建时和重开后严格原理图 DRC 均零发现，器件身份和逐焊盘网络与磁盘一致。
- Q2 为独立 NC 几何试片。`C82227` 的 7 脚 EP/DAP 悬空。`C64520`、`C161860`、`C161861` 排除固定脚后的首末跨度为 2.49936、4.99872、7.50062 mm，相邻间距均满足 2.500 ± 0.010 mm。旧 `C146125/126/127` 标注 2.5 mm，焊盘实距 2.54 mm。重开后 U1 所有焊盘 X 同移 0.1 mil，未改变相对间距。
- 首次保存存在缺省字段与空画布告警。仅在隔离工程补齐导出格式默认值和缺失的 CANVAS，再执行 `format validate --lenient false` 并重开。7 份配套文件各自 0 错误、0 警告。单文件 `REF_UNVERIFIABLE` 信息保留，工程级引用 7/7 闭合。见 `format.*.raw_sha256/raw/defaults/strict/sha256` 和 `bundle`。定版 `.eprj3` SHA-256 为 `5aa3c2ba18254454ceb47c52ac71cb8c534db8cc8957a1bf7e9b9a60d5439769`。

### 4.2 同一综合器的四套解

|拓扑|区域|模块实例|贴装数|扩展 SKU|单套 BOM 元|十套批量单价 元|首件 元|
|---|---|---:|---:|---:|---:|---:|---:|
|T1|床头|10|39|7|41.08|84.64|211.08|
|T2|卫浴、床头|18|63|9|81.47|157.48|321.47|
|T3|卫浴、床头、全屋|30|119|11|127.37|237.38|437.37|
|T4|卫浴、床头、厨房、全屋|38|157|11|168.49|308.50|508.49|

按整套设备以整数分核算，每板估算 30 元，跨板扩展 SKU 去重后每批每种 20 元。35 个库料号、公开解涉及 33 种，分类与符号逐项查只读 `lceda-std.elib`。有报价的料号用人民币快照及 JLCPCB 阶梯比率，其余采用平价估算。报价不含外接负载、电芯、运费、税费。T1 满足 160 元上限。T2 仅 ESP-NOW，未带入 Hub、RS-485、120 Ω 终端或 CT。T3、T4 同时使用无线与有线。T4 增加独立厨房节点和第四条租约。

T1 增加第二路拉绳得到 1 个模块、3 个贴装、1 个 GPIO 的增量。T2 删除振动减少 1 个模块、4 个贴装、1 个 GPIO。两案核验生成固件的实际读写。50 元预算、8 路 ADC1、5000 天续航均返回 `unsat_core`，最低成本参考分别为 84.64、77.81、157.48 元，后两者只对应解除指定用户约束后的参考解。另测厨房漏水上报走廊及同义句摘要。

```powershell
& $py -B -m wish2care.cli compile-system '厨房漏水传到走廊，走廊夜灯和按键确认，只用无线'
& $py -B -m wish2care.cli compile-system '单板床头8路ADC1模拟通道'
# 第二条预期退出码 2。通过的需求可用 -o 指定新目录生成 family.json 与 firmware/。
& $py -B tools/eda_boundary/v3_cad_qualification.py --output-dir artifacts/v3/039-m0-m1-foundation-and-synthesis
```

## 5. 待审核事项与已拍板决策

037 已确认虚拟声学基线与研发边界。请 Gemini 4 独立对照器件手册、CAD 原生回执与四张 PNG，特别核验空工程路径适配、严格格式修正、HDC1080 DAP、XH 锚脚与跨域故障对照。`--capture` 会新建隔离可见 CLI 会话，默认复核只读取已归档工程、库和回执。现阶段无需用户新增拍板。

## 6. 已知边界与风险

- T3/T4 床头并发 3V3 峰值预算 741 mA。V3 改用同封装 [C80270 0805L100WR 第 2 页](https://atta.szlcsc.com/upload/public/pdf/source/20180709/C80270_410E408B35E1B0E1CFDE50910B5D5B9D.pdf#page=2)，40°C 保持电流 820 mA，另计 1 mA 分压和静态电流后为 742 mA。新增约束 `usb_hold_ma` 与独立复算，超过降额上限即拒绝。此预算要求供电端具有相应供电能力。50°C 时该件保持电流为 740 mA，已低于此预算。禁止外推到高温或任意 USB 端口。
- [ME6211C33 第 8 页](https://atta.szlcsc.com/upload/public/pdf/source/20170918/C82942_1505727073070976520.pdf#page=8) 260 mV 仅为 200 mA 典型压差，[TLV75733 DBV 第 6 页](https://www.ti.com/lit/ds/symlink/tlv757p.pdf#page=6) 采用 1 A 全结温最大压差 475 mV。单节电池低压区不能保证稳压 3V3。峰值筛查未证明连续热裕量、整段电池放电可用性或 USB 源协商。需在后续物理验证区分瞬态和连续负载。
- T2 卫浴按 3000 mAh、可用 80%、每 10 s 唤醒 20 ms、平均 426 µA，名义估算 234 天。当前固件持续监听，未实测 180 天续航，估算不覆盖报警、掉电和射频重连。雷达预热 5 s 为虚拟验证保护窗口。无实板、声压、医疗、消防或量产认证结论。

## 7. 下一步交接

请 Gemini 4 在同一 `main` 独立执行第 4 节命令，核验 `delivery.json` 所指业务 CI 与归档提交对应的另一次 CI，抽查未见组合、超限反例、供电与续航边界，复查原理图和 PCB。依据复核结论回填第 8 节并签发 040。未获独立审核通过前不推进 M2。

## 8. 独立审核结论

- 审核人：Gemini 4（Antigravity）
- 审核时间：`2026-12-15 08:25 Asia/Shanghai`
- 审核裁决：`accepted`
- 独立审核证据：[artifacts/v3/040-gemini-audit-of-039/audit-evidence.json](../../artifacts/v3/040-gemini-audit-of-039/audit-evidence.json)

### 8.1 实机独立复核结果摘要
1. **双代冻结基线与全量回归门禁（`V3G-01` & `V3G-10`）**：在本机真实工作树 `main@534e3bb` 独立执行 `tools/verify_release_closure.py` 与 `tools/verify_v3_m0_m1.py` 交付校验，`2.0 R6` `14/14` 门禁全部 `PASS`；Windows 全量 `pytest` **739 项测试 + 10 个子测试全部通过**（`0 failed, 0 errors, 0 skipped`），1392 个受管文件扫描密钥与隐私命中均为 `0`；`sha256-manifest.json` 绑定的 `92/92` 份归档产物逐字节哈希零偏差，无超 `500 KB` JSON；业务提交 `c2a8314`（Actions Run `#49341883485`）与归档提交 `534e3bb`（Actions Run `#49349178589`）远端 Ubuntu CI 均为 `completed / success`，全程 `%USERPROFILE%\.platformio` 不存在且残留 `origin == "cli"` 会话数为 `0`。
2. **M0 原生变异、声学/定时器契约、同源 C99 核心与双工具链资格（`V3G-02` 至 `V3G-06`）**：
   - `ActiveBuzzer (C255327)` 直流节拍契约与 `PassiveTransducer (C255316, 2700 Hz)` 独占 `LEDC_TIMER` 隔离准确拦截历史 `v0.3` 直流驱动无源反例与异频共用定时器冲突；
   - 原生 `.epcb2` 解析覆盖三板 `138` 颗器件、`515` 条 `PAD_NET`（含 `112` 条 `NC`），`SBH-001..011` `11/11` 项真实文件级故障变异检出率 `100%`，`SBH-011` 六案外接负载供电域/低侧绕过/回灌矩阵与缺参 `BLOCKED` 阻断均实测通过；
   - `firmware/v3_core/care_v3.h/.c` 完全消除静态全局状态（`1..6` 节点独立实例化），协议 v3 `38` 字节小端 CRC-16 帧、`boot_generation` 防重放、`10s/30s` 心跳租约与 `care_occupancy_governor` 三态退化通过 15 组核心场景验证；
   - `NGSPICE-Q1` 在本机 `ngspice 47` 与远端 Ubuntu `ngspice 45.2` 双平台实跑通过（最大 `3V3` 误差 `0.558 mV <= 2.0 mV`，储能/负载电荷积分相对误差 `<= 0.000146%`，采样时间偏移 `<= 4 µs`，零电源对照 `0.0 V`）；
   - 嘉立创EDA `4.1.126` 隔离 D 盘空注册表工程自举、`CAD-Q1` 双电阻 `importChanges` 同步冷重开对账、`CAD-Q2` `HDC1080 (C82227)` 第 7 脚悬空 `DAP` 与真实 `2.500 mm` 节距立贴 `XH` 料号（`C64520 / C161860 / C161861`，实测首末跨距 `2.49936 / 4.99872 / 7.50062 mm`）完成严格 `format validate --lenient false` `0 errors / 0 warnings` 复核，4 张重开导出 PNG 视觉核查清晰无误。
3. **M1 参数化多板综合、数据手册核对与独立盲测检验（`V3G-07` 至 `V3G-09` + Blind Holdouts）**：
   - 源码审计确认 `wish2care/v3/synthesizer.py` 为纯 Z3/MaxSMT 约束综合，无按 `T1..T4` 硬编码模板分支；整数分三档报价精确满足 `T1 pcba_batch10_unit_rmb = ¥84.64 <= ¥160`，`T2` 纯无线自动裁除 Hub/RS-485/终端电阻/CT；升级 `C80270 (0805L100WR)` 并引入 `40°C 820 mA` 保持电流降额约束（覆盖 `T3/T4` 床头 `742 mA` 峰值预算）及 `ME6211C33 / TLV75733` 压差边界披露符合原厂数据手册；
   - **独立陌生盲测（`H1 / H2 / H3`）**：审核方构造未在基准集出现的跨三区需求 `H1`（`"入户离家确认，厨房漏水和电器监测传到走廊，走廊柔光夜灯、无源蜂鸣器和一键确认，只用无线，预算不超过360元"`），综合器自动生成 `["entryway", "hallway", "kitchen"]` 纯 `ESP-NOW` 三板拓扑（不含卧室/卫浴，`pcba_batch10_unit_rmb = ¥228.71`），为走廊 `C255316` 无源换能器（`timer 0 @ 2700 Hz`）与夜灯（`timer 1 @ 5000 Hz`）分配互斥定时器；生成源码经本机 `GCC 15.2.0` 编译运行通过全部 `96` 项多节点断言（`heartbeats=42, events=16, acks=2`），并经 `PlatformIO` 现场独立交叉编译产出 `hallway` ESP32 `firmware.elf / firmware.bin`（零错误）；未知传感器需求 `H2` 与高危燃气阀/市电执行器需求 `H3` 均以退出码 `2` 确定性阻断。

### 8.2 带入下一阶段（`040` / `M2`）的非阻塞衔接事项
1. `care_v3.c` 当前 `ct_step()` 在单次 `care_v3_node_tick` 内同步执行 `ct_window(lo)`（`20 ms`）及超量程 `ct_window(hi)`（累计 `40 ms`），将在 `040`（`M2` 实验三）中结合多速率虚拟事件时钟量化其对 `EOLR` 三帧紧急呼救确认延迟的挤占，并升级为非阻塞/采样交织调度。
2. `tools/verify_v3_m0_m1.py` 默认收尾检查绑定了 `039` 提审态（`HEAD^ == c2a8314` 且 `039` 状态为 `review`）；进入 `040` 后，`M0+M1` 工程防退化统一调用其 `--engineering` 模式（或在新总门禁 `tools/verify_v3_m2.py` 中复用已执行的 `RG-14` `pytest` 回执，避免单次门禁重复跑两遍全量测试集）。

## 9. 阶段完成判定

交付以真实工作树、两代基线、所有自动门禁、受管文件扫描和对应推送的 Actions 结果为准。工程自测与独立验收分开记录，后者由 Gemini 4 签发。
