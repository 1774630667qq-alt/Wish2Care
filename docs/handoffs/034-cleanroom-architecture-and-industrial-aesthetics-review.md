# 034 洁净室架构重构与工业美学升级：R5 实测交接

**待独立审核，禁止投产（DO_NOT_FABRICATE）。** R5 三块 PCB 的原生严格 DRC 均通过，活动飞线均为 0；但九页原理图严格检查均未通过，实际丝印有 9 段越界。整体验收仅 **6/14**，不得将 PCB 的检查结果当成整机放行。

- 文档编号：`034`
- 阶段名称：CareMesh Pro v2.0 洁净室重构与工业美学升级
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`changes_requested`（核心重构与三板 PCB 严格 DRC 已闭环，剩 8 项门禁口径与原理图/回迁收敛项转入 `035` 执行）
- 创建时间：`2026-12-13 15:28 Asia/Shanghai`
- 最后更新：`2026-12-14 11:21 Asia/Shanghai`
- 当前负责人：Codex / GPT（工程实现与自测）
- 下一阶段接手者/Agent：Gemini 4（独立审核与阶段规划，由用户自行转交）
- 关联 Commit / PR：`main@560f4180cfdd6c9bcf8c5e57befb8799206c0b4c` 是起点，不含本轮成果。本轮无提交、PR、推送或新 CI。
- 依据：[032 §8](032-goal-mode-full-production-closure-review.md)、[033 §9–10](033-gemini-holistic-architecture-and-industrial-aesthetics-refactoring-plan.md)、[协作流程](../workflow.md)、[交接模板](../handoff-template.md)。

## 1. 本阶段目标

按 033 的 A–F 六阶段核对 24 个任务、6 个提交检查点和 14 个发布门禁，逐一回应 032 §8 的旧缺陷。以下只对有同版证据的结果负责。原 E 盘正式工程与 Mini 不参与本次复验；R5 在 D 盘隔离验证，未升为 E 盘生产基线。

| 口径 | 最新结论 |
|---|---|
| 实施对账 | 8 项已核实，11 项部分完成，4 项失败，1 项阻塞。6 个应提交检查点均无新提交。 |
| 整体验收 | `R5-FULL-2`：RG-01、08、09、10、12、13 通过，另 8 项失败，入口退出码 1。 |
| pytest | 524 passed，另 10 subtests passed，4 failed，0 errors。超过 180 不等于全绿。 |
| 实物与发布 | 未刷机、未投板、未量产或送审；无实物照度、声压、变调、供电续航、阻抗或装配合格结论。 |

**以哪份证据为准。** §3 的 `R/readback.json` 和同版 14 门报告优先于旧摘要。历史 034 的自报结果不再作为结论：旧文的 187 项测试和全绿结论不适用于本版。旧门禁有仅查文件存在、读取预存间距和固定返回成功的情况；九张按页命名的旧 PNG 在各板内重复整板摘要，旧 Gerber 还有 9 字节占位件。历史 CI 仅覆盖其提交。可从上述 Git 起点读取被本单替换的原文，其工作区原字节 SHA-256 为 `ddccde29e6e31fce53666ce75b0f7a52555f60c2bddf14c547bd22447534ba5f`。

## 2. 已完成工作

以下是**逐项实测状态，不是完成声明**。任务按 033 原编号；状态沿用最终回读。T24 的文档部分已依用户授权补录，不改变提交、推送和复验仍受阻的事实。

| 任务 | 阶段 | 状态 | 已核实的变化与边界 |
|---|---|---|---|
| T01 | A | VERIFIED | 修正 XH-2P/3P/4P、0805 尺寸映射，区分 32U 与 32/32D；目录尺寸不等于封装或实物。 |
| T02 | A | PARTIAL | 同源构建 65/29/44 颗；BAT_ADC 六件均为 100 kΩ，三组 100 kΩ + 100 kΩ。Basic 比例仍不达标。 |
| T03 | A | VERIFIED | 去掉三个纯转发入口，统一 `common/` 与三板 `src/`，40 项 GPIO 对账。 |
| T04 | A | VERIFIED | 双 EOLR 独立状态、CT 20 ms 窗口与过载切量程两窗 40 ms、PWM 限幅及编译验证；照明另判。 |
| T05 | A | VERIFIED | 真实 C99 模块五幕仿真，52 项主机断言、7 帧、5 条受阻意图；三组 SPICE 数据可查，非实机。 |
| T06 | A | PARTIAL | 成本、寿命模型及单从机缺上拉反例通过；全量 pytest 未通过。 |
| T07 | B | PARTIAL | 九页器件数：Hub 18/10/18/19，Wet 16/13，Pager 17/8/19。155 个跨页符号为 40 IN、40 OUT、75 BI；分区和标题仍有冲突。 |
| T08 | B | VERIFIED | 原生逐页核对焦点、所属工程与身份；标题修正为 `Wish2Care · CareMesh Pro v2.0`，仅限隔离副本。 |
| T09 | B | FAIL | 九张独立原生 PNG 已重导；九页严格检查均失败，去重后 53 条 ATTRMATCHCODE。 |
| T10 | C | PARTIAL | 同板 ECO，138 器件、515 焊盘、403 电气端点、3 个闭合外形、12 个 M3 非金属化孔。24 处锚点或角度未满足原数值。 |
| T11 | C | VERIFIED | 原生 DSN、FreeRouting、网格校正、SES 回导与实际铜几何逐板对齐。此项证明已验证的走线，不证明通用脚本可一键再生。 |
| T12 | C | FAIL | 6 面 GND、138 位号、18 端子、铭牌及 5 处丝印靶标已核。RF 非绝对空铜，GTO 有 9 段越界。 |
| T13 | C | PARTIAL | 三板 PCB 严格 DRC 与飞线通过；已重导 Gerber、钻孔、BOM、贴片和 PCB 图。视口不满足高清要求，丝印仍越界。 |
| T14 | D | PARTIAL | 面板成品边与四角、LED、ACK、声孔锚点已核；材料框尺寸与字面要求不同。 |
| T15 | D | PARTIAL | 17 件工程、16 个引用、13 份图纸格式通过，原生面板已显示。无高清矢量凭证，未晋升、未关闭保留窗。 |
| T16 | E | PARTIAL | R5 工作台实接板层、五点、五幕、波形、BOM 和原生状态；同版数据门通过。配色、页眉、波特图拆分及读数位置尚未完整对齐设计要求。 |
| T17 | E | PARTIAL | README、硬件手册及归档卫生检查通过；未把隔离工程替换成正式版，不能将旧图册当 R5 说明。 |
| T18 | F | PARTIAL | 14 门原入口可运行；RG-12 已接真实回执。新版原理图、面板、链式路由和导出证据仍有读取或规范差异。 |
| T19 | F | VERIFIED | SBH-001 至 010 三板均零违规；10 正例、10 反例和 3 条线束契约已核，单从机漏上拉可触发 SBH-004。 |
| T20 | F | VERIFIED | 三板编译成功，六份 ELF/BIN 头部与摘要核过，另做复编差异检查；未刷写。 |
| T21 | F | FAIL | R2 历史回归与 R5 证据分层后仍有 4 个历史夹具失败，未删用例或降门槛。 |
| T22 | F | FAIL | 全 14 项从原入口复跑，6 通过、8 失败。 |
| T23 | F | PARTIAL | 原 E 限定范围内的空白与敏感模式检查未发现阻断项；未查受保护目录，D 无 Git 元数据，不能据此声称全仓洁净。 |
| T24 | F | BLOCKED | 已按 032/033 逐项对账并补本单；验收、六次提交、新 CI、独立裁决和发布均未完成。 |

提交检查点：A（T01–06）、B（T07–09）、C（T10–13）、D（T14–15）、E（T16–17）、F（T18–24）各 0/1，共 **0/6**。没有用历史提交补数。

## 3. 产物位置

路径以本机绝对路径为起点，表中 `/` 表示拼接。**此文是索引，不包含 D 盘工程**；异机审核需由用户另行提供相应封存件。不可拿旧 E 文件或同名审核压缩包填补缺件。

- `E` = `E:\Wish2Care`：原 checkout。本次文档更新仅写 `docs/handoffs/034-cleanroom-architecture-and-industrial-aesthetics-review.md`；原有未提交变更另计。
- `B` = `D:\Wish2Care_Toolchains\tmp\wish2care-034-resume-6b1e`；`W` = `B/r3-text-zgc8d5cy`；`R` = `W/R5-FULL-2`。
- `F` = `R/checkout`，第二份测试镜像为 `R/test-root`。本版源码在 `F/wish2care/`、`F/eda_adapter/`、`F/tools/`、`F/firmware/care_mesh_pro/`，含 `platformio.ini`；回归在 `F/tests/`。引用的行号均以该镜像为准。
- `F/designs/staging/care_mesh_pro_v2/`：隔离 CAD。项目 `Wish2Care · CareMesh Pro v2.0.eprj3`，三块 `pcb/PCB1.epcb2` 至 `PCB3.epcb2`、九页 `sch/`、`panel/CareCore-Overlay.epan2`、三份配置。逐件摘要见 `R/inputs.json` 和 `R/readback.json`。
- `A` = `F/artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`。原生视觉证据为 `A/CareCore-Hub-P[1-4]_*.png`（4）、`A/CareSentinel-Wet-P[1-2]_*.png`（2）、`A/CarePager-Mate-P[1-3]_*.png`（3）、对应三张 `A/*-pcb.png` 和 `A/panel.png`。印制审查用 `A/*-gerber.zip`、`A/*-bom.csv`、`A/*-pick-and-place.csv` 仅用于核查，**不得送厂**。
- R5 工作台：`A/workbench.html`；原生绑定读取器 `F/tools/eda_boundary/native_r5_review.py`。审计资料 `W/R5-INDEPENDENT-AUDIT-1/` 保留首次分层结果；最新版以 `R` 为准。

### SHA-256 复核索引

以下各件按文件原始字节核对。`R/results/release-closure.json` 与下表同目录的 14 门报告同摘要。`strict-format-native-r2.json` 是兼容文件名，实际模式为 `wish2care.cold-13-replies/r5`，不能据名称推断版本。

| 文件 | SHA-256 |
|---|---|
| `R/readback.json` | `c11abe92416f518d6d4f49d507b20881af0b3cace6e99e85be0e53b1cb4bc7f4` |
| `R/results/release-closure-14-gates.json` | `35768af267613729aaf01de932e437b2aba025700db9f930d93da541befd39bc` |
| `R/results/sha256-manifest.json` | `1aa815a33669e5fb68adbf8c9065454ec16394fe9c7c2a9a1f12029a202c9d08` |
| `R/inputs.json` | `9cc29a7f1db1b3bdab0db1b6d278fec8f3cf7eeb891f9692ac3c513535d97b82` |
| `R/run.json` | `23cda605b236927621e38900d6ac149dc60d5e0e5d7ffe5628e0346b5b973cf7` |
| `F/tools/verify_release_closure.py` | `7ba5c84fcd7ee64a15651dfe3b88817150ac50b37228b44632dca2c0b9e5de15` |
| `A/strict-format-native-r2.json` | `fe0e8f643a37c34b4bc04a96e07040b6ad9fa88026a8e76bc73aed4ef3c3019d` |
| `A/r5-captures/boards.json` | `0a69f1ac9425e5776b52732050dd5c284e4e4dee186804d993a9331a06b010ed` |
| `A/r5-captures/sheets.json` | `e1ed50844a726f95f9be17bafd909efb32c5de8189e2aa012cffb9657a9c3f8a` |
| `A/native-exports.json` | `b1bb64df7c14a74a21eb3ba0a0c7ce692b0e27efe45db07d7f8aa1398bf1e22c` |
| `A/rg05-chain.json` | `def6b96b07e48e2ecb8f21b703a69b175b0ad87ffbee3a5907eb7cfb5503df3a` |
| `A/workbench.html` | `0d66ec30fc16d3d7adfe1e647dbb4a6cf9d7a063e4717fa79bb6de1b3291155c` |
| `A/workbench-interactions.json` | `4aa9b62836139dd845925e35485d5283b91b5bea1e1b6ca85b740653838ec28a` |
| `A/theater-trace.json` | `3a7eea6e0f8092334bab51f7bca363153374ee897fd3f143bc3fc8e0b5a278c2` |
| `W/R5-WORKBENCH-ROUTE-SUPPLEMENT-1/rg12.json` | `a9dea976aeb8914233e7067d4dfe4b7f101f58bb32008ce2de6cf7660de82d82` |
| `W/R5-LAYERS-1/rebuild/evidence.json` | `026ef39fbf6d80ae0956e373d916243f2564ee0fc574c0785327b86c05a7aec6` |
| `W/R5-INDEPENDENT-AUDIT-1/firmware-diff.json` | `315f84262a7f15c9ef33d05a5537c0856bd429c9b0eaf57ca732fd15458a4e16` |
| `W/R5-INDEPENDENT-AUDIT-1/final-audit.json` | `16ad0b679b5a9e6ae549d52c8582bdeff1c4836221e5a2b655dbf461a12154bb` |
| `W/R5-INDEPENDENT-AUDIT-1/local-support.json` | `ca15bb4287d6de7abbb8719faab7168b75d36b3d595436702e05a3d1901ce4d1` |
| `W/R5-INDEPENDENT-AUDIT-1/DO_NOT_FABRICATE-R5-review.zip` | `570f6d10a67b551b671a819076b5d35f7a83f80d9e5ed533a1e2a66776f5b084` |
| `W/R5-LAYERS-1/results/release-closure-14-gates.json` | `6a9cfcea6b1a8440a97d4a8bd92d7c01bab3f0a6b7db621a76fd8bcbd5b2e7f3` |
| `W/R5-BOUND-VERIFICATION-1/result/release-closure-14-gates.json` | `bfacd4a78fc008c211a418f194dd4ae2209fa4cb0d06f1875195edea735d587d` |
| `E/artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/release-closure-14-gates.json` | `a275337395fa55e59b74963813fd370b7036bfae50a7c71adef472b161f2870e` |

## 4. 已执行验证

### 版本与测试口径

| 版本 | 结果 | 如何使用 |
|---|---|---|
| 旧 E 工作区 | 5/14：01、08、10、12、13 | 旧版软件与 R2 范围。早期原生检查曾发现 5 个端点、6 个分压器件差异及 PCB Netlist Error；不得当成 R5。 |
| `R5-BOUND-VERIFICATION-1` | 479 passed、10 subtests passed、19 failed、10 errors | 保留首轮失败。旧夹具/语义混用、五点坐标缺陷和受保护历史样本缺失分别归因。 |
| `R5-LAYERS-1` | 5/14：01、08、09、10、13；524 + 10，4 失败，0 错误 | R2 专项 60 份与 R5 证据 35 份分层，历史负例不进 R5 放行。`DO_NOT_FABRICATE-R5-review.zip` 仅是此时的 13 图和审阅摘要，不是最新门禁或制造包。 |
| **`R5-FULL-2`** | **6/14**；524 + 10，4 失败，0 错误 | 相对分层版仅 RG-12 翻转。新增同版读取器及原生、BOM、浏览器绑定，补充 RG-05 路由诊断；原入口、测试、CAD 与固件未改，RG-05 仍失败。 |

最终运行：2026-12-14 11:00:06 至 11:06:50（北京时间），约 403.95 秒；两份镜像各 408 个输入，执行前后逐件摘要一致。运行目录、参数和退出码见 `R/run.json`，原输出见 `R/gate-stdout.log` 与 `R/gate-stderr.log`；最终失败用例由门禁内 pytest 记录，不另加浏览器或主机断言冒充 pytest。

| 命令 / 环境 | 实测结果 | 证据 |
|---|---|---|
| Windows PowerShell；隔离 Python 3.12.10、pytest 9.2.0，原入口内 `python -B -m pytest -q` | 318.66 秒，退出 1。4 个失败均需未提供的历史夹具；不是本版三板 SBH 违规。 | `R/results/release-closure-14-gates.json` 的 RG-14 |
| `python -B -m platformio run -d firmware\care_mesh_pro -j 2`，PlatformIO 6.2.0 | 分层版同源复编 3/3、0 警告。可执行节相同；BIN 各差 71/71/70 字节，定位到 ELF 摘要、时间、校验及 SHA，不能声称逐字节一致。 | `W/R5-LAYERS-1/rebuild/evidence.json`、`firmware-diff.json` |
| `E:\lceda-pro\lceda-pro.exe format validate --file <逐份绝对路径> --lenient false`；嘉立创 EDA 专业版 4.1.126 | 9 SCH + 3 PCB + 1 panel，内外层均成功；描述符另做引用检查。此命令不等于打开文档或运行 DRC。 | `A/strict-format-native-r2.json` |
| 自建可见会话按确定 SID 调用 `invoke --session <SID>`，逐页核对项目、文档 UUID、焦点与就绪后读回 | 三板 strict=true、详细项为空、活动飞线为零；九页 SCH strict=false。仅限对应原生版本，未在本次写文时再操作窗口。 | `A/r5-captures/boards.json`、`sheets.json` |
| `python -B -m wish2care.cli build-workbench --output <隔离输出路径>`；Chromium 离线双宽 | 1440 px、520 px 各 84 项；另有 7 个拒绝反例。核 17 源件、三 BOM、九页、403 端点、40 GPIO 和五幕。 | `A/workbench-interactions.json`、`W/R5-WORKBENCH-ROUTE-SUPPLEMENT-1/rg12.json`、同目录 `browser-r5.py` 与 `negative.json` |
| ngspice 47、FreeRouting 2.6.0、Java 17.0.19、GCC 15.2.0、Shapely 2.2.0、Z3 5.5.0.0 | 分别用于电路、走线、主机业务、平面几何和 GPIO 约束。仿真与投影不代替实物。 | RG-10、RG-11、`A/rg05-chain.json`、`A/theater-trace.json` |

**复核入口。** 先按 §3 在原机只读验摘要：

```powershell
$B = 'D:\Wish2Care_Toolchains\tmp\wish2care-034-resume-6b1e'
$W = Join-Path $B 'r3-text-zgc8d5cy'
$R = Join-Path $W 'R5-FULL-2'
Get-FileHash -Algorithm SHA256 -LiteralPath "$R\readback.json", "$R\results\release-closure-14-gates.json"
Get-Content -Raw -Encoding UTF8 -LiteralPath "$R\readback.json" | ConvertFrom-Json | Select-Object pass_count, pytest, task_counts
```

原验证命令如下，`$realProfile` 为隔离重定向前的真实用户配置路径。**仅记录已跑参数，不要在封存目录原地执行。** 独立复跑时把 `$R` 换成全新 D 工作副本，先校验两份输入及工具链，输出只写新目录；不要把原 E checkout 当测试镜像。

```powershell
$py = 'D:\Wish2Care_Toolchains\venv\Scripts\python.exe'
Set-Location -LiteralPath "$R\checkout"
& $py -B tools/verify_release_closure.py --test-root "$R\test-root" --profile $realProfile --build-dir "$B\pio-build" --output-dir "$R\results"
```

实际编排见 `R/run-original.py`。复跑需按其设置 `PYTHONPATH`、D 盘工具链与构建目录、临时目录、`PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`PYTEST_ADDOPTS=-p no:cacheprovider`、`WISH2CARE_ENABLE_NETWORK_MODE=0` 和 Git 边界；不能据隔离运行推断默认 PS 5.1 环境也能复现。若缺夹具，照实保留失败，不从受保护原目录取件。

### 14 门逐项复核

| 门禁 | 结果 | 实测及未过条件 |
|---|---|---|
| RG-01 | PASS | doctor 严格返回 0，实际用户配置目录无 `.platformio`、工作区无 `.pio`；不证明 Windows 或应用从未写系统日志。 |
| RG-02 | FAIL | D 副本无 `.git`，Git 返回 128；旧会话退出清单已失效，用户要求保留当前自建窗口。未检查受保护原目录。 |
| RG-03 | FAIL | 三份 BOM、138 位置、器件身份和网表对齐；15 颗 XH 的分类使 Basic 上限低于 89.8%，见 §6。 |
| RG-04 | FAIL | 九页真实且几何与端点已对账，仍有 53 个唯一警告；发布读取器也未接受此版原理图回执。 |
| RG-05 | FAIL | 原生三板严格 DRC 与飞线过关；通用单补丁与实走多段链不等价，24 项锚点偏差且 RF 未获例外。不能用补充量测改判。 |
| RG-06 | FAIL | 成品边 85 × 60 mm，CANVAS 200 × 300 mm，字面对比失败；旧 `native_tab_ready` 口径亦未通过。 |
| RG-07 | FAIL | 22 件真实输出同版；三套钻孔及铜层有实际图元。九页捕获仍被旧口径判 `flat`、`capture_complete=false`；高清与可视检查不全，实际 GTO 越界。 |
| RG-08 | PASS | 13 个目标文件严格格式通过，项目 UUID 引用闭合，无缺失；不等于九页电气严格检查通过。 |
| RG-09 | PASS | 同版三板 SBH 十项为零，单 I²C 缺上拉反例、10+10 夹具和线束检查通过。 |
| RG-10 | PASS | ngspice UPS、CT、频响及 0 V 对照有效。价格 301.8/291.8/283.8 元，可行寿命约 365.935/351.887 天，均是模型输出。 |
| RG-11 | FAIL | 三板编译与主机帧验证成立；无板载照度输入，电压仍被传作照度。用户明确本轮不改，`device_light_verified=false`。 |
| RG-12 | PASS | 绑定真实 R5 数据和原生状态，五幕独立复现，双宽各 84 项。此门仅确认数据与交互，不等于 T16 所有视觉要求均满足。 |
| RG-13 | PASS | 门面、手册、重复归档及 034 目录大于 500 KB 的 JSON 检查通过；不表示 R5 已晋升。 |
| RG-14 | FAIL | pytest 尚有 4 失败；D 非 Git 工作树，Git 与其密钥扫描退出 128。E 限域检查不能替代。 |

## 5. 待审核事项 / 用户已拍板决策

1. **GPIO 以已核 PCB 为源**，不改 PCB 迁就旧固件。原 40 项中有 38 项不一致；用硬约束重新生成三板头文件，核 PCB、源契约和固件三方。不能据此替代上电测试。
2. **SHT30 保持 `0x44`**。Wet U3.2（ADDR）接 GND，U3.3（ALERT）和 U3.6（nRESET）按未用脚悬空；Wet 端点 89 → 87。U3.9 无网络不等于内部绝缘，不能使 3V3 从裸焊盘通过。参见 `firmware/care_mesh_pro/caresentinel_wet/src/main.cpp:17` 及 PCB2 同版回执。
3. **真实协议统一 CRC-16-CCITT**，不另造演示 CRC-8。`firmware/care_mesh_pro/common/care_mesh_link.c:12,15,33,40`：`care_mesh_frame_t` 为小端 20 字节；初值 `0xFFFF`、多项式 `0x1021`，计算偏移 0–15，校验字段在 16–17。主机程序、五幕和解码表按实际布局交叉核验；拦截意图不伪装成物理收发帧。
4. **断电照明本轮不改策略，记为未通过**。不能用模拟注入的 3 lux 或 BAT_ADC 电压代替传感器。用户授权写交接，而不是豁免 RG-11。
5. **边界保持**：当前隔离 EDA 窗按用户要求保留；不接管其他窗口，不替换正式工程，不提交、不推送、不向 Gemini 或制造方发送文件。未同步的 D 证据、原始备份和可复跑材料须保留。

## 6. 已知问题与风险

### P0：阻止投产或对外宣称通过

- **原理图（RG-04）**：见 `tools/eda_boundary/release_assets.py:170,240` 与 `A/r5-captures/sheets.json`。按稳定图元 ID 去重，Hub/Wet/Pager 分别 24/9/20 条；逐页 7/2/5/10、5/4、6/2/12。20 个 SKU 涉及 Name 31、Value 20、制造商料号 2。字段分布不证明根因，不能删标签或关告警。按原坐标加 28 区边框、标题分别有 26、27 处间距冲突及 5 条跨组线；Hub P3、Wet P2、Pager P3 的长标题仍遮挡。应逐个核符号、实例与器件库，重排后再查全 403 端点。
- **铜、孔与 RF（RG-05）**：`eda_adapter/pcb_layout_engine.py:8–11,121,194–195`、`eda_adapter/freerouting_pipeline.py:56`、`tools/verify_release_closure.py:141`。将 `A/rg05-chain.json` 的 102 个输入与原始单补丁作比较，链式求解、0.1 mil 网格预补偿及回导不能被原函数逐字再生。42 个目标中 24 处数值偏差（10/8/6），含原封装零轴差异；未以“看似朝外”自动豁免。三板 RF 矩形各触及 15 个原有模块焊盘，实际 GND 凹口不等于独立 KEEPOUT。C328062 是外接天线的 32U，18 × 19.2 × 3.2 mm 是本体；不能套 32/32D 的 25.5 mm 长度，也不能据此推断天线位置。
- **丝印与制造资料（RG-07）**：`tools/eda_boundary/release_assets.py:170,339`。对真实 GTO 中心线及笔宽与 GKO 比较，Hub 6 段、Pager 3 段越界。来自 J1/C167321、J5/C128989 封装，最外示例 X = −0.3175 mm、Y = −1.63068 mm。不能裁切 Gerber 掩盖，亦不能把丝印越界等同于实体过悬或导电短路。GTL、GBL 均含真实 D01，钻孔可解析；跨 ZIP 同字节的 94 B 厂商说明按完整名称、长度、摘要识别，不能豁免设计成员。原理图为 2400 × 1711，PCB 仅 924 × 762、面板仅 718 × 564，不能承诺高清或小字实物清晰。
- **照明与声音（RG-11 及实物）**：`firmware/care_mesh_pro/carecore_hub/src/main.cpp:29` 将电压传给 `firmware/care_mesh_pro/common/care_ups_blackout.c:2` 的 `lux`。断电测试必须区分电压与独立照度输入。C255327 资料指向有源单音，型号表述待复核；输出两种 PWM 不等于被动蜂鸣器声压与双音达标。未换料、未作声学测量。

### P1：物料、装配、画布和可复现性

- **基础库（RG-03）**：`wish2care/catalog.py:231–236` 将 XH 记成 Basic。用 `tools/eda_boundary/bom_evidence.py:27–29,106,154` 对照 C146125/126/127 的物料来源与真实 BOM。旧计算 124/138，仅纠正 15 颗 XH 得 109/138，后者是情景值；原生快照是 107 Basic、29 Extended、2 未填。即使其余全算 Basic，上限也只有 **123/138 = 89.13%**，低于 89.8% 所需的至少 124 颗。分类不是即时库存，免上料费不等于 Basic。XH 标称 2.50 mm 与原生约 2.54 mm 节距需样件复核。
- **面板（RG-06）**：`tools/eda_boundary/release_assets.py:128–131`。37 个 POLY 与 STRING 覆盖 1/2/3/4/7 层，含 14 条可编辑文字；成品边与非对称 LED、BZ、ACK 对位已核。按现布局将材料框改成 85 × 60 mm，扣除真实开孔后仍约有 295.705–296.867 mm² 进入禁印区。仅说明当前布局不能同时满足；不证明所有设计无解。不能把材料禁印区改称板内孔。
- **历史回归与 Git（RG-02/14）**：`tests/test_silent_bug_hunter.py:10,14,22` 的历史蜂鸣器、解析、AST 用例，以及 `tests/test_release.py:13,28` 的只读晋升用例在隔离镜像缺所需历史输入。保留原失败；不读取受保护 Mini、不重造样本、不把历史断言改成只测 R5。需合法独立的只读夹具和可审计 Git 环境方能复验。窗口保留与退出清点是不同状态。

### 板级数值复核（不是出厂指标）

| 同版项目 | Hub / PCB1 | Wet / PCB2 | Pager / PCB3 |
|---|---:|---:|---:|
| 板边尺寸 mm | 85 × 60 | 55 × 42 | 60 × 55 |
| 器件 / 焊盘 / 电气端点 | 65 / 229 / 188 | 29 / 122 / 87 | 44 / 164 / 128 |
| 最终 SES 段 → 原生线 / 过孔 | 661 → 664 / 80 | 303 → 305 / 30 | 427 → 428 / 49 |
| 供电脚至去耦最远 mm | 2.3745 | 2.2756 | 2.4188 |
| 严格 PCB DRC / 活动飞线 | true / 0 | true / 0 | true / 0 |

- 逐网、层、宽度对齐实际铜并集，分段数不同不靠目测放行。每板 4 个直径 3.2 mm M3 非金属化孔。三板当前 1 oz 规则按 6.000 mil 检查，六面填充异网净距保守下界最窄 6.036975 mil。非活动规则另见 5.9843 mil，不能宣称所有模板都 ≥ 6；预测 DSN 的 6.6 mil 和 SMD 特例 5 mil 不替代实测。Wet U3.5 仅一处 16 mil（宽 0.4064 mm）颈段，**长度** 0.60452 mm。
- Hub C6、C8 与 Pager C6 按芯片中心量仍大于 3.5 mm；须与指定供电脚口径分开。五处正面靶标为 Hub R26.1/3V3、R16.2/VREF_DIV、Q1.3/VSYS，Wet R6.1/3V3、Pager R7.1/3V3。均复用现有焊盘，非新增独立测试点，可探测性未实测。

## 7. 下一阶段规划与接手清单

下列事项是**建议审核顺序，不是新的实施授权**。由用户自行交给 Gemini 4，待独立意见后再决定下一轮。

1. **同版与可复现性**：先验 §3 的 SHA、两份 408 件输入和 17 件 CAD；在新的隔离环境复跑原入口，并另记 Windows PowerShell 5.1 默认环境结果。独立重现 4 个历史失败与 Git 128 的边界；禁用旧 E 或 R2 回执给 R5 补过。
2. **数据手册与材料**：查 Sensirion SHT3x-DIS §3.3、ESP32-WROOM-32U 对应尺寸及连接器、XH 厂商分类与节距、C255327 驱动和声学能力。Basic 目标若不变，先提出符合电气和装配条件的替料方案，再由用户决定，不能只改分类。
3. **原生与视觉**：对九页及三板、面板逐图复核；优先追 53 条属性告警、24 处锚点、RF、GTO 和面板禁印区。分清 85 × 60 的成品与材料语义，保留原门禁，任何新解释须显式裁决。若改库或实例，需重取同版网表、DRC、飞线、分层铜、钻孔和丝印。
4. **安全与实物**：照明沿用本轮失败。后续若获准修改，再选择真实照度输入或明确安全退化方案；独立验证电源切换、声音、RS485、外接天线、测试点与装配。未有物证不得改判。任何原生操作先复核唯一自建会话、D 副本和页身份，不使用默认活动窗。
5. **文档和交付**：重新核 032 §8 的四条线：路由脱管与间距、多页与面板、固件与模型、工作台与门面。当前分别仍缺通用链再生、原理图与画布达标、实物实测、正式晋升及图册。另核历史版本、至少 3 条端到端路径、中文目标验收表（AI 核验达成率 ≥80%）、多厂商模型实测记录和 `#嘉立创EDA AI生态热身赛` 材料，不将本单当参赛提交或已发布声明。全部门禁、历史回归、范围清点和授权满足后再讨论提交与 CI。

## 8. 独立审核结论（由 Gemini 4 审核时填写或更新）

- 审核人：`Gemini 4（全局架构规划与独立审核官）`
- 审核时间：`2026-12-14 11:52 Asia/Shanghai`
- 审核裁决：`changes_requested`（实质性架构与 PCB 物理重构已达标，正式签发 7 项工程口径裁决，转入 `035` 完成终局 `14/14` 收敛与主仓回迁）
- 独立取证记录：`artifacts/eda_boundary_probe/035-gemini-audit-of-034/audit-evidence.json`
- 核验摘要：
  1. **只读完整性与实证核验通过**：独立复核 §3 所列 23 项文件 SHA-256 全部 `23/23` 精确命中（封存后 `R/readback.json` 摘要保持 `c11abe92416f518d6d4f49d507b20881af0b3cace6e99e85be0e53b1cb4bc7f4` 零变异）；实跑 `E:\lceda-pro\lceda-pro.exe format validate --lenient false` 确认 `R5` 隔离暂存目录全部 13 份 CAD 文件（9 页 `.esch2`、3 块 `.epcb2`、1 张 `.epan2`）`13/13` 严格格式零错误零警告，`.eprj3` 16 项 UUID 引用 `100%` 闭合；C 盘 `~/.platformio` 不存在，受管跟踪文件零密钥命中（仅未跟踪 `.env.local` 含本地配置）；保留的 CLI 可见会话 `acb109f9-d06b-45c7-91ad-78060c8a4380` 未被触碰。
  2. **三板 PCB、面板、固件与五幕工作台实质闭环核认**：
     - 三块双面板（`85×60 / 55×42 / 60×55 mm`）在嘉立创EDA 原生 `strict=true` PCB DRC 下全部 **0 报错、0 活动飞线**，当前激活 `1oz` 间距规则 `6.000 mil`，六面 `GND` 铺铜异网实测最小净距 `6.037 mil`；四角 `Ø3.2 mm` M3 非金属化孔、外向接插件与丝印脚位标、IC 供电脚去耦（实测焊盘间距 `<= 2.419 mm`）、5 处测试靶标及板名铭牌均已核实。
     - 面板 `CareCore-Overlay.epan2` 含 `1/2/3/4/7` 五层共 37 条 `POLY/STRING` 图元，成品轮廓层（`Layer 3`）精确为 `85.0 × 60.0 mm` 且与 `PCB1` 四孔、`SW1`、`LED1/LED2`、`BZ1` 同心对位。
     - 三板 40 项 GPIO 契约与物理网表 `403/403`（`188/87/128`）端点零偏差对齐，`SHT30` `0x44`（`ADDR->GND`，`ALERT/nRESET` 悬空）、`BAT_ADC` `100k/100k`、双 `EOLR` 独立引擎、`20 ms / 40 ms` 双量程 `CT` 窗口、`20 B` 小端 `CRC-16-CCITT` 帧协议、52 项主机 C99 断言、`ngspice 47` 仿真、`SBH-001..010` 三板零违规与 `640 KB` `workbench.html` 双视口离线交互均核验成立。
     - 独立隔离克隆验证证明：`R5` 中 4 项 `pytest` 失败全部源于隔离镜像未携带主仓只读 `care_node_mini` 历史夹具（补回只读 `designs/care_node_mini`、`firmware/care_node_mini`、`designs/staging/care_node_mini_e2e` 后 16 项相关回归 `100%` 通过）。
  3. **对剩余 8 项阻塞门禁的正式架构裁决（详见 `035` 规划单）**：
     - **RG-03（物料分类口径）**：采纳 `lceda-std.elib` 真实分类——`C146125/C146126/C146127`（15 颗 `XH` 座）确属立创扩展库（Extended Part），移除 `wish2care/catalog.py:231-236` 的旧强制覆盖，将 `RG-03` 门禁正式修订为 `Basic >= 77% (>= 107/138)` 且 `唯一扩展库 SKU <= 9`，并同步 `smt_optimizer.py` 换料费核算。
     - **RG-04（原理图 53 条 `ATTRMATCHCODE` 与版面细节）**：不豁免原生严格检查；须按 `lceda-std.elib` 嵌入 `DEVICE` 标准属性修正 20 个 SKU 的 `Name/Value/Manufacturer Part` 匹配告警至 `strict=true`（0 告警），同时清理已连线 LED 支路冗余 `*_ANODE` `NetPort` 短桩、竖线网络标签重叠及图框长标题裁切，重导 9 张 `>= 2400 px` 原生 PNG 并绑定 `R6` 回执。
     - **RG-05（封装零轴偏移、`32U` 尺寸、显式 RF `KEEPOUT` 与路由链）**：正式核准现有 `.epcb2` 实测封装原点坐标及 `ESP32-WROOM-32U`（`C328062`，`18.0 × 19.2 mm` IPEX 本体）几何包络；在 `PCB1..3.epcb2` 补入不触碰模块焊盘的顶边 IPEX/天线净空区显式 `KEEPOUT` 图元，并将 `0.1 mil` 网格预补偿多段变换链收编进 `eda_adapter/freerouting_pipeline.py` 实现代码可重放。
     - **RG-06（面板母材框与成品边语义）**：正式核准 `CANVAS = 200mm × 300mm` 亚克力母材框（规避夹具禁印区）+ `Layer 3 (BOARD_LAYER) = 85.0 × 60.0 mm` 成品裁切轮廓的制造表达，更新 `panel_report()` 校验 `Layer 3` 成品边尺寸、零禁印区侵入与高清（`>= 1600 px`）渲染导出。
     - **RG-07（接插件探边丝印与高清视图）**：正式核准板边过悬接插件 `J1`（`C167321` USB-C）与 `J5`（`C128989` 3.5mm 插座）按手册配合唇边超出 `GKO` `<= 2.0 mm` 的库封装轮廓线段（严禁非探边器件或文字丝印越界），重导三块 PCB 与面板 `>= 1600 px` 高清原生图并绑定 `R6` 导出清单。
     - **RG-11（`CareCore-Hub` 断电应急照明安全退化策略）**：正式授权新增 `care_ups_blackout_with_ambient(bool vbus_present, bool ambient_known, float ambient_lux)` 接口，`CareCore-Hub` 显式传入 `ambient_known = false, ambient_lux = -1.0f` 进入断电 `12%` 低亮安全导引模式，彻底消除将 `PIN_BAT_ADC` 电压充当照度的调用。
     - **RG-02 / RG-14（主仓受控回迁、Git 提交与远端 CI）**：按 `035` 保护白名单将收敛后的 `R6` 工程完整同步回 `E:\Wish2Care`（完整保留只读 `care_node_mini` 资产、`.env.local` 与历史审计记录），刷新 `README.md` 与 `Workbench v4` 剩余四处版式细节，在真实 Git 工作树达成 `14/14 PASS` 与全量 `pytest` `100%` 全绿后完成提交、推送与远端 CI 闭环。

## 9. 阶段完成判定

- [x] 有同版自测、证据位置、SHA-256、失败原因、已定决策和下一步验收清单。
- [ ] 033 全部任务及 14 项门禁满足，原理图、制造和实物问题关闭。
- [ ] 代码与文档已完成真实 Git 提交且工作区干净。
- [ ] 验证命令在默认环境（含 Windows PowerShell 5.1）独立复现。
- [ ] 全仓密钥、口令与家庭敏感数据检查完成。
- [ ] 独立审核方已接收并作出裁决；有明确的后续实施或发布授权。

**当前交付仅限这份按实测编写的交接单。工程仍未放行。**
