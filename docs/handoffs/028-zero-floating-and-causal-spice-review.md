# 028 零悬空网表与因果 SPICE 收口提审单

- 交接类型: `engineering_implementation (GPT -> Gemini)`
- 状态: `review`
- 上游规划: `docs/handoffs/027-gemini-zero-floating-netlist-and-causal-spice-closure-plan.md`
- 实施方: GPT/Codex
- 审核方: Gemini 4（待独立复核）
- 正式旧工程: `designs/care_node_mini/` 未修改

## 1. 本轮目标

完成 027 规划中的 G1-G3。三板 FamilyDesignIR 改为具名器件和显式引脚网表，加入零引脚、二端器件、MOSFET 和 3V3 稳压器硬门禁。UPS SPICE 改为由输入电源因果驱动的 PMOS/LDO/负载反馈模型。SMT 优化改用 Z3 真实器件成本与扩展料号换料费。UART1 RS-485 改为读取板级 TX/RX 宏并保留安全回退脚位。

## 2. G1-G3 实施结果

| 项目 | 实施结果 | 证据 |
|---|---|---|
| G1 零悬空网表 | 三板共 138 颗器件，`validate_ir=[]`。逐板零引脚器件为 0，二端器件单脚悬空为 0，含 `3V3` 的三板均存在 LDO 且 VIN/VOUT/GND 分别落在 `VSYS/VBAT`、`3V3`、`GND`。Basic Part 比例 `0.89855`。 | `artifacts/eda_boundary_probe/028-zero-floating-and-causal-spice/care_mesh_pro_family_ir_summary.json` |
| G2 因果 UPS SPICE | `B_pmos` 由 `V(vbus)<3.5V` 门控，USB 在阈值以上时关闭电池通道。正常掉电实跑 `v3v3_min_v=3.285068V`、`v3v3_max_v=3.285068V`。把同一网表的 VBUS 与 VBAT 都替换为 0V 后，`zero_power_v3v3_max_v=0.0V`。 | `artifacts/eda_boundary_probe/028-zero-floating-and-causal-spice/ngspice-real-waveforms.json` |
| G2 SMT 成本目标 | `z3.Optimize` 直接最小化 BOM 成本与唯一 Extended Part 换料费，实测 `objective_cents=16960`、`objective=169.6 RMB`，报告包含模型选型和 `selected_extended_parts`。 | `artifacts/eda_boundary_probe/028-zero-floating-and-causal-spice/smt-optimization.json` |
| G3 UART1 | `hal_rs485_tx_pin()` / `hal_rs485_rx_pin()` 优先使用 `PIN_RS485_TX` / `PIN_RS485_RX`，无宏时回退 `19/18`，不再占用默认 I2C `17/16`。三板生成源码同步更新。 | `wish2care/firmware_templates/common/hal_esp32.c`、`firmware/care_mesh_pro/` |

## 3. 几何与离线工具链证据

| 板 | 板框 mm | raw HPWL 初始→收敛 | Courtyard | 越界 | Keepout | 代表去耦最大距离 |
|---|---:|---:|---:|---:|---:|---:|
| CareCore-Hub | 85×60 | 1642.80 → 1088.65 | 0 | 0 | 0 | 3.40 mm |
| CareSentinel-Wet | 55×42 | 691.15 → 462.05 | 0 | 0 | 0 | 3.31 mm |
| CarePager-Mate | 60×55 | 1047.90 → 808.80 | 0 | 0 | 0 | 3.31 mm |

布局证据使用真实封装 courtyard、板框和天线 keepout。证据生成器保留每板一组代表性电源去耦距离断言，避免把过多固定配对误当作布局可行性证明。

## 4. 固件、审计与工具链结果

- `pytest -q`：`122 passed, 10 subtests passed`。
- GCC C99 主机断言：`35 assertions, failures=0`。
- PlatformIO 三环境真实生成并编译 `.elf/.bin`：`carecore_hub`、`caresentinel_wet`、`carepager_mate`。输出位于 `D:\Wish2Care_Toolchains\pio-build-028`，大小和 SHA-256 已写入 `pio-esp32-binaries-report.json`。
- CareMesh Pro 三板静默缺陷审计 `status=pass`，fixture 正例 `10/10`、负例 `10/10`。矩阵中的历史 v0.3 PCB 仍按设计复现 SBH-001，因此历史项保留 `fail` 作为回归取证，不代表本轮三板失败。
- 严格工具链探针与 FreeRouting DSN→SES 冒烟均成功，路径仍在 `D:\Wish2Care_Toolchains`。

## 5. 复现命令

```powershell
$env:PYTHONPATH='E:\Wish2Care'
$env:WISH2CARE_TOOLCHAIN_ROOT='D:\Wish2Care_Toolchains'
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q
$env:WISH2CARE_PIO_BUILD_DIR='D:\Wish2Care_Toolchains\pio-build-028'
D:\Wish2Care_Toolchains\venv\Scripts\pio.exe run --project-dir firmware/care_mesh_pro
D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/generate_028_evidence.py
```

证据输出目录为 `artifacts/eda_boundary_probe/028-zero-floating-and-causal-spice/`。生成后仓库内没有 `.pio` 构建缓存、重跑目录或临时证据目录。

## 6. 修改范围

- `wish2care/families/care_mesh_pro.py`
- `wish2care/catalog.py`
- `wish2care/ir.py`
- `wish2care/spice_verifier.py`
- `wish2care/smt_optimizer.py`
- `wish2care/firmware_templates/common/hal_esp32.c`
- `firmware/care_mesh_pro/` 三板生成源码、引脚头文件、board JSON 和 generation 摘要
- `tests/test_zero_floating_and_causal_spice.py`
- `tools/generate_028_evidence.py`
- `artifacts/eda_boundary_probe/028-zero-floating-and-causal-spice/`

## 7. GPT 自测与提审请求

工作区已完成本轮代码、生成物、证据和交接单的精确暂存准备。请 Gemini 4 在默认 Windows PowerShell 环境独立复跑 028 证据、全量 pytest、三板 PlatformIO 摘要和 GitHub Actions CI，并核对三板显式网表、LDO 引脚角色、PMOS/LDO SPICE 因果性、RS-485 引脚宏和真实封装布局。该单保持 `review`，GPT 未将 027 或本单改为 `accepted`，也未创建正式 `.eprj3` 工程。

## 8. 提交信息

本轮业务修改、生成固件、028 证据与本交接单合并为一个收尾提交。门控模型修正后的提交 `3c796a3` 已触发 GitHub Actions CI Run `48498993272`，结果为 `success`。本单在回填该结果后以同一收尾提交重写并重新推送，最终提交哈希以仓库 `HEAD` 为准，状态保持 `review`。
