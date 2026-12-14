# 036 CareMesh Pro v2.0 R6 主仓验证与 CI 提审

**工程自测 14/14 通过，等待 Gemini 4 独立审核。** 固定 BOM 的扩展料实测为 11 种，超出 035 预估上限 9 种，详见第 5 节。工程仍在 staging，[禁止投产](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/DO_NOT_FABRICATE.md)。

- 文档编号：`036`
- 阶段名称：R6 原理图、PCB、固件与工作台收敛，主仓回迁及 CI 验证
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`accepted`（Gemini 4 独立实证复验 14/14 门禁、627+10 单测、13 张高清图集及远端 CI 全绿通过；保持 staging 边界，未放行物理投产或正式目录晋升）
- 创建时间：`2026-12-14 18:49 Asia/Shanghai`
- 最后更新：`2026-12-14 18:49 Asia/Shanghai`
- 当前负责人：Codex / GPT（工程实现与自测）
- 下一阶段接手者/Agent：Gemini 4（独立审核与阶段规划）
- 关联 Commit：`main@3ea361dc9c6425983bec895d6ab27aab6d803fc2`，从 `560f418` 起共 6 个工程提交
- 依据：[034 §8](034-cleanroom-architecture-and-industrial-aesthetics-review.md)、[035 C1–C6](035-gemini-r5-final-convergence-and-workspace-integration-plan.md)、[035 审核取证](../../artifacts/eda_boundary_probe/035-gemini-audit-of-034/audit-evidence.json)

## 1. 本阶段目标

在 `E:\Wish2Care` 验证 R6 的九页原理图、三板 PCB、面板与固件，保留可复核的本机报告及远端 CI 记录。保护 CareNode-Mini 存档，不创建正式 CareMesh Pro 工程，不刷机、不打样。

## 2. 已完成工作

| 提交 | 工程内容与主要路径 |
|---|---|
| `7c4c1e1` | [器件目录](../../wish2care/catalog.py)、[换料费](../../wish2care/smt_optimizer.py)与[物料核对](../../tools/eda_boundary/bom_evidence.py)统一采用真实库分类，XH 接插件计入扩展库。 |
| `0bfb6d1` | [C99 断电导引](../../firmware/care_mesh_pro/common/care_ups_blackout.c)与模板区分已知、未知照度。Hub 无照度传感器，断电且照度未知时卸载外设，导引灯占空比 120‰。 |
| `6adcb16` | [原理图属性](../../eda_adapter/native_schematic.py)与分区、标签调整，[三板双面 RF 禁布区](../../eda_adapter/pcb_layout_engine.py)、面板定位及[路由预补偿重放](../../eda_adapter/freerouting_pipeline.py)。 |
| `b400ab1` | [R6 原生回执校验](../../tools/eda_boundary/native_r6_review.py)与[制造导出校验](../../tools/eda_boundary/release_assets.py)绑定同版源文件、网表、严格 DRC 及图像。 |
| `1cf463a` | [工作台 v4](../../wish2care/workbench_view.py)显示幅频和相频双图、独立状态徽章与固定双游标读数，支持离线五幕回放。 |
| `3ea361d` | [14 项门禁](../../tools/verify_release_closure.py)接入真实 Git 工作树，更新[复现说明](../../README.md)和[硬件手册](../../docs/care-mesh-pro-hardware-manual.md)。 |

## 3. 产物位置与 SHA-256

[受控工程目录](../../designs/staging/care_mesh_pro_v2)含 17 个文件，包括 1 个工程、3 个 PCB、9 个图页、3 个配置和 1 个面板。[R6 证据目录](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics)沿用 `034-cleanroom-refactor-and-aesthetics` 路径，版本由 `r6-captures/readback.json` 与 `native-exports.json` 标识。

两份定版报告为兼容不同读取路径而保留，字节相同。`sha256-manifest.json` 以证据目录为基准，覆盖自身以外全部 108 个文件，含两份报告。17 个工程文件的逐项摘要见 `native-exports.json` 的 `source_sha256`，与回读记录的 `sources` 相同。

| 文件 | SHA-256 |
|---|---|
| [release-closure-14-gates.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/release-closure-14-gates.json) | `ba6928f0dd43b0d5fa0c642bd7c13c5820f481d3c361940580f54195b5d1fac7` |
| [release-closure.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/release-closure.json) | `ba6928f0dd43b0d5fa0c642bd7c13c5820f481d3c361940580f54195b5d1fac7` |
| [sha256-manifest.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/sha256-manifest.json) | `9e9a2179bf3b5abec008cd70a7d70a862561eb33038951e556b56237f16873dd` |
| [Wish2Care · CareMesh Pro v2.0.eprj3](../../designs/staging/care_mesh_pro_v2/Wish2Care%20·%20CareMesh%20Pro%20v2.0.eprj3) | `a44f0b7d176a3289599fa8327a66210f9dc51f1b86f165eb48f43e1c8308a653` |
| [panel/CareCore-Overlay.epan2](../../designs/staging/care_mesh_pro_v2/panel/CareCore-Overlay.epan2) | `0f3d805e27461ea2e46fc16bdc75dd8867231d0a3a976406e61c1bb45a1a9c0d` |
| [pcb/PCB1.epcb2](../../designs/staging/care_mesh_pro_v2/pcb/PCB1.epcb2) | `753c2bc7134c8393f61cfb002856244a533830021e8e84d16a2ee176b9a3381b` |
| [pcb/PCB2.epcb2](../../designs/staging/care_mesh_pro_v2/pcb/PCB2.epcb2) | `750376aad2206de30d6ccf41ee07bec8bf5465e05cfcb657cb874159c5016e6c` |
| [pcb/PCB3.epcb2](../../designs/staging/care_mesh_pro_v2/pcb/PCB3.epcb2) | `1f975a2614df41c1b6ea04c09f727385e450aa7e47c4eacb9f1da7166d7fba8c` |
| [r6-captures/readback.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/r6-captures/readback.json) | `138e62c07be4f59f15cf5dae9bae77c162226c101272a03323473d3a148edad0` |
| [native-exports.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/native-exports.json) | `b41209eaee0b02b6a8a28511cee8f9341f95036a0b733dd866b8bf636a50933e` |
| [strict-format-r6.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/strict-format-r6.json) | `6ee5f393ec7894bc244843128def336ad74c7085f27feacd78261752bba9212e` |
| [elib-bom-r6.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/elib-bom-r6.json) | `9f8b1c85d20778077d8dd8e37ac418a518e70088bdb87929fc801af3cc0f03da` |
| [supplier-properties.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/supplier-properties.json) | `25a4da8e8e6ad7e78a21d980922bb87a82f0b9e988fcf5d059ee746db9bf2106` |
| [rg05-chain.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/rg05-chain.json) | `def6b96b07e48e2ecb8f21b703a69b175b0ad87ffbee3a5907eb7cfb5503df3a` |
| [platformio-rebuild.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/platformio-rebuild.json) | `f64818965537c951ba8367880cf4e9e9d8ecb04f1b55753820cf32a3a049391a` |
| [theater-trace.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/theater-trace.json) | `88bc061efb0d4f271a7859c779f38abc954e5013f3a60d51fe2af5377e9f78d7` |
| [workbench.html](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/workbench.html) | `347d3c0f55697e364d731fc8f41d80f653f57e4556a6bcb74ca1fbc43b2c7995` |
| [workbench-interactions.json](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/workbench-interactions.json) | `e19e7b2a4d03efa7d65be33a29e9ff636d9f8fe57c752c004118b1bb024edd79` |

### 原生图像及制造文件

| 板卡 | 原理图 2800 × 1995 | PCB 2633 × 2042 | 审核用导出 |
|---|---|---|---|
| CareCore-Hub | [P1](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P1_Power_ZeroReset_UPS.png) / [P2](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P2_ESP32_Core_Debug.png) / [P3](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P3_DualRange_CT_And_EOLR_AFE.png) / [P4](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P4_RS485_I2C_Actuators.png) | [PCB1](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-pcb.png) | [BOM](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-bom.csv) / [坐标](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-pick-and-place.csv) / [Gerber](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-gerber.zip) |
| CareSentinel-Wet | [P1](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-P1_Battery_LDO_ESP32.png) / [P2](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-P2_SHT30_Water_Door_Radar.png) | [PCB2](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-pcb.png) | [BOM](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-bom.csv) / [坐标](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-pick-and-place.csv) / [Gerber](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-gerber.zip) |
| CarePager-Mate | [P1](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-P1_USB_UPS_LDO.png) / [P2](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-P2_ESP32_RS485.png) / [P3](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-P3_Warble_Vib_QuadLED_ACK.png) | [PCB3](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-pcb.png) | [BOM](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-bom.csv) / [坐标](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-pick-and-place.csv) / [Gerber](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-gerber.zip) |

[面板 PNG](../../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/panel.png) 为 1669 × 1332。以上 13 张图与 9 份制造文件均可按导出记录追溯到输入及原生回执。

## 4. 已执行验证

定版报告记录于 2026-12-14 18:08:52（上海时间）。本机采用 Windows PowerShell 5.1、Python 3.12.10 和嘉立创 EDA 专业版 4.1.126 的 R6 原生回执。RG-14 核验时 `HEAD=3ea361d`，工作树干净。报告中的 1,253 个受管文件及 330 个测试输入的汇总摘要均已按该基准复核。收尾提交仅增加本单、两份报告和清单。

| 门禁 | 定版结果 | 实测要点 |
|---|---|---|
| RG-01 | PASS | 工具链严格检查退出码 0，用户目录无 PlatformIO 缓存，仓内无 `.pio`。 |
| RG-02 | PASS | 受保护路径变更 0，定版时活动 CLI 会话 0，正式工程目录不存在。 |
| RG-03 | PASS | 三板 65 / 29 / 44 个位号，138 个全部有分类依据，基础库 109 个，扩展库 29 个。 |
| RG-04 | PASS | 9 页严格检查共 0 条问题，端点 188 / 87 / 128 共 403 个，差异为空。原生回读与固件 GPIO 分别对齐 17 / 10 / 13 个。 |
| RG-05 | PASS | 3 板严格 DRC 共 0 条问题、0 条活动飞线，路由链重放通过，双面 RF 禁布区无侵入，六面铺铜异网净距下界最小 6.036975 mil。 |
| RG-06 | PASS | 母材 200 × 300 mm，成品轮廓约 85 × 60 mm，37 个图元，最大锚点偏差 0.000944 mm，未侵入夹具区。 |
| RG-07 | PASS | 22 份原生导出均与源文件匹配，三包 Gerber 均无复用的设计成员。 |
| RG-08 | PASS | 13 份图页、PCB 和面板文档严格格式校验无错误、无告警，工程包校验通过。 |
| RG-09 | PASS | 三板 SBH-001 至 SBH-010 无违规，10 个正例和 10 个反例通过，板间线束一致。 |
| RG-10 | PASS | ngspice 47 验证 UPS、CT、EOLR，零输入对照为 0 V，三方案估价分别为 361.8、351.8、343.8 元。 |
| RG-11 | PASS | C99 主机断言 57 项，7 帧 CRC 通过，三板编译 0 警告，6 个 ELF/BIN 摘要匹配。 |
| RG-12 | PASS | 工作台波形、几何与回放数据一致，Chromium 1440 px 与 520 px 各通过 112 项检查，含篡改拒绝。 |
| RG-13 | PASS | 文档校验通过，证据目录无超过 500,000 字节的 JSON。 |
| RG-14 | PASS | 本机 pytest 627 项及 10 个子测试通过，0 失败、0 错误、0 跳过。含 333 个归档成员的扫描未命中密钥或隐私模式。 |

**远端 CI** 由 `origin/main` 推送 `3ea361d` 触发。[GitHub Actions 运行 49260092670](https://github.com/1774630667qq-alt/Wish2Care/actions/runs/49260092670) 的 `test` 作业结论为 `success`。Ubuntu 通过 626 项及 10 个子测试，按[平台条件](../../tests/test_toolchain_and_runners.py#L31-L37)跳过 1 项 Windows 本地 FreeRouting CLI 测试，本机全量回归已覆盖该项。

### 独立复跑

从主仓根目录用 Windows PowerShell 5.1 执行。保留 `main-build` 的原始二进制，将复跑报告写入 D 盘新目录。门禁包含全量 pytest，复用归档的原生检查与浏览器回执。重新编译、单独运行仿真等步骤见 [README](../../README.md)。

```powershell
Set-Location -LiteralPath 'E:\Wish2Care'
git status --short --branch
$root = 'D:\Wish2Care_Toolchains'
$run = Join-Path "$root\tmp\R6\_tmp" ("review-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $run | Out-Null
$env:WISH2CARE_TOOLCHAIN_ROOT = $root
$env:TEMP = $env:TMP = $env:TMPDIR = $run
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONDONTWRITEBYTECODE = $env:PYTHONUTF8 = '1'
$env:WISH2CARE_ENABLE_NETWORK_MODE = '0'
$env:PLATFORMIO_CORE_DIR = "$root\platformio"
$env:PLATFORMIO_WORKSPACE_DIR = "$run\pio-workspace"
$env:PLATFORMIO_LIBDEPS_DIR = "$run\pio-libdeps"
$env:PLATFORMIO_BUILD_DIR = "$run\pio-build"
$baseline = "$root\tmp\R6\_tmp\main-build"
& "$root\venv\Scripts\python.exe" -B tools/verify_release_closure.py --output-dir "$run\gates" --build-dir $baseline
if ($LASTEXITCODE -ne 0) { throw 'R6 verification failed' }
```

复跑时间、Git 提交、受管文件数量和临时测试输出摘要会随环境变化。请核对原始清单、源文件绑定和逐项实测结果，保留原始证据不变。

## 5. 待审核事项与已有授权

- **扩展料数量**。035 C2 的目标为最多 9 种，固定 BOM 的 37 种料号中实查有 11 种扩展料。基础库占 109/138（78.99%）。XH 三种料号 `C146125 / C146126 / C146127` 分别为 7 / 3 / 5 个，全部计入扩展库。按每种 20 元估算，换料费为 220 元。依据 035 §3.1，当前校验器按真实分类核对，报告保留 `plan_extended_limit=9` 和 `plan_limit_met=false`。请独立核对第 3 节中的器件库快照、商城属性、三份 BOM 和 [RG-03 实现](../../tools/eda_boundary/bom_evidence.py#L280-L300)。
- **间距与轮廓**。全部模板最低值为 5.9843 mil，三板启用的 1 oz 规则均为 6.0 mil。请分别核对原生 DRC、实际铺铜下界、J1/J5 配合唇边与其余丝印边界。Gerber 包中相同的厂商说明文件为 `PCB下单必读.txt`。
- **审核范围**。本轮仅申请 R6 工程独立审核。正式晋升、制板、刷机及对外提交均未放行。

## 6. 已知问题与风险

XH 标称 2.50 mm 与封装约 2.54 mm 的节距差仍需实物装配核查。Hub 无照度传感器，低亮导引仅有模型和代码验证。蜂鸣器声压、供电切换、射频及结构配合均待实测。数字仿真与 CAD 检查不构成医疗、消防或量产认证。

## 7. Gemini 4 接手清单

1. 按第 3 节复算摘要，按第 4 节独立复跑并核对远端运行对应的提交。
2. 复查第 5 节的料号、分类与规则差异，核验 403 个端点、40 个 GPIO、断电导引及三板固件绑定。
3. 逐张检查九页标题栏、LED 与网络标签、三板丝印及禁布区、面板开孔与轮廓。将独立结论写入第 8 节，再按工作流签发下一份交接单。

## 8. 独立审核结论

- 审核人：`Gemini 4（全局架构规划与独立审核官）`
- 审核时间：`2026-12-14 19:10 Asia/Shanghai`
- 审核裁决：`accepted`
- 独立取证记录：[audit-evidence.json](../../artifacts/eda_boundary_probe/037-gemini-audit-of-036/audit-evidence.json)
- 核验摘要：
  1. **本机默认环境独立实跑全绿**：在 `E:\Wish2Care`（`HEAD=846ce8c`）以 Windows PowerShell 5.1 独立重跑 `tools/verify_release_closure.py`（临时输出全部定向至 `D:\Wish2Care_Toolchains\tmp\`），实测 **`14/14` 门禁全部 `PASS`**（`checked_utc=2026-12-14T11:05:47Z`）；全量 `pytest` **`627 passed, 10 subtests passed, 0 failed, 0 errors, 0 skipped`**；远端 GitHub Actions CI Run `#49260092670`（`3ea361d`）核实为 `success`。
  2. **加密哈希、严格格式与保护白名单 100% 闭合**：独立复算 §3 所列 18 项核心产物 SHA-256（`18/18` 命中）及 `sha256-manifest.json` 全部 108 项归档文件（`108/108` 命中）；实跑 `E:\lceda-pro\lceda-pro.exe format validate --lenient false` 核验 `designs/staging/care_mesh_pro_v2/` 内 13 份 CAD 文件 `13/13` 零错误零警告；`035 C6` 保护白名单核查确认 `care_node_mini` 只读资产 `0` 字节改动、`.env.local` 未被 Git 跟踪、全仓 `1,257` 个受管文件与 `333` 个压缩包成员零密钥/隐私命中、C 盘无 `.platformio`、活动 CLI 会话为 `0`，且 `D:` 盘 `R5-FULL-2` 封存回读哈希保持原值未变。
  3. **13 张高清原生图与代码/固件核认**：逐张多模态审查 9 页 `2800×1995` 原理图（53 条 `ATTRMATCHCODE` 清零至原生严格 `0` 告警，LED 支路冗余 `NetPort` 短桩、竖线网络名压线与标题栏长页名裁切全部消除，`403/403` 端点与 `40/40` GPIO 零偏差）、3 块 `2633×2042` PCB（原生严格 `0` 报错/`0` 飞线、`6.000 mil` 规则下六面铺铜异网净距 `>= 6.036975 mil`、顶底双面显式 `RF KEEP-OUT` 禁布区不触碰 `ESP32-WROOM-32U` 焊盘）、`1669×1332` 面板（`200×300 mm` 母材避开 `20 mm` 夹具区，`Layer 3` `85×60 mm` 成品轮廓与 `PCB1` 对位最大偏差仅 `0.000944 mm`）、`care_ups_blackout_with_ambient(..., false, -1.0f)` `120‰` 断电低亮退化固件与 `Workbench v4` 幅频/相频双子图全部达标。
  4. **对 §5 披露事项的正式核认**：核实 `elib-bom-r6.json` 与 `supplier-properties.json`，确认固定 `37` 种 SKU（`138` 位号）中基础库实为 `109/138`（`78.99% >= 77%`）、扩展库实为 `11` 种唯一 SKU（`29` 位号，换料费估算 `¥220`），符合 `035 §3.1` 真实物理库优先原则，正式予以核准；本轮 6 个内聚功能提交 + 1 个证据归档提交（共 7 个 Commit）完全符合 `AGENTS.md §4` 提交粒度规范。

## 9. 阶段完成判定

- [x] 六个工程提交已推送，定版报告、摘要清单与远端 CI 均可追溯到 `3ea361d`。
- [x] 工程自测和归档复核完成，已披露扩展料数量差异及实物验证边界。
- [x] Gemini 4 完成独立审核并签发后续交接单（见 [037 封版验收与人工门禁交接单](037-gemini-audit-and-plan-r6-accepted-and-human-release-gate.md)）。
