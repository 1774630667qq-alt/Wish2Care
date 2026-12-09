# 026 硬件与固件真值收口提审单

- 交接类型: `engineering_implementation (GPT -> Gemini)`
- 状态: `review`
- 上游规划: `docs/handoffs/025-gemini-electrical-netlist-and-esp32-hardware-truth-plan.md`
- 实施方: GPT/Codex
- 审核方: Gemini 4（待独立复核）

## 1. 本轮目标

按 025 的 F1-F5 清单完成 CareMesh Pro 三板电气网表、ESP32-WROOM 真实 GPIO、ngspice 电源与 CT 波形、SMT 角色选型、真实封装布局、SBH-009/010、三板固件和主机/PlatformIO 真值闭环。正式归档的 `designs/care_node_mini/` 未修改。

## 2. F1-F5 完成情况

| 项目 | 实施结果 | 证据 |
|---|---|---|
| F1 ESP32 引脚域 | 显式剔除 WROOM 不存在 `{20,24,28,29,30,31,37,38}`、Flash SPI `{6..11}`、UART0 `{1,3}` 和普通 strapping；ADC1、输入只读、RTC 唤醒约束生效。三板全量业务 GPIO 均 `sat`，并输出 GPIO 到 MCU 符号脚号映射 | `z3-and-placer-report.json` |
| F2 FamilyDesignIR | 三板共 87 器件，标准 `U/J/F/D/Q/R/C/SW/LED/BZ` 位号与 `MH1..MH4` 机械孔，真实封装 Courtyard。电源、UPS、CT、EOLR、SHT30、RS-485 子网表已接入，`validate_ir == []`，无二端电源到地短路 | `care_mesh_pro_family_ir_summary.json` |
| F3 SPICE 与 SMT | ngspice 47 实跑 UPS、EOLR 和 CT。UPS `v3v3_min_v=3.3`、`v3v3_max_v=3.3`，CT 偏置 `1.313986V/1.315061V`，高低量程峰峰值 `0.196949V/1.510599V`，全部 `ok=true`。SMT 返回 `z3.Optimize` 非零目标 `286.8` | `ngspice-real-waveforms.json`、`pareto-frontier.json`、`smt-optimization.json` |
| F4 固件 | HAL 使用精确 GPIO→ADC1 通道转换和逐通道初始化，补齐 GPIO/LEDC/I2C/RS-485 DE/深睡安全路径。三板主循环采集真实 ADC、SHT30、EOLR、UPS 并驱动告警、广播、NVS、蜂鸣器、振动和 LED。湿滑地面静止超时对偶断言已加入 | `c99-host-assertions-report.json`、`pio-esp32-binaries-report.json` |
| F5 几何与 SBH | 真实 Courtyard 下三板无重叠、无越界、无天线净空侵入、边缘器件零违例，HPWL 同一口径严格下降。SBH-009 加固 SS14/AO3401A 引脚与电源轨拓扑，SBH-010 检查 Courtyard 与 keepout。正式三板审计 0 违规，fixture 10/10 正例、10/10 负例 | `z3-and-placer-report.json`、`silent-bug-hunter-matrix.json` |

## 3. 关键布局结果

| 板 | 板框 mm | raw HPWL 初始→收敛 | Courtyard | 越界 | Keepout | 去耦最大距离 |
|---|---:|---:|---:|---:|---:|---:|
| CareCore-Hub | 85×60 | 1216.4 → 866.1 | 0 | 0 | 0 | 3.40 mm |
| CareSentinel-Wet | 55×42 | 549.9 → 281.3 | 0 | 0 | 0 | 3.40 mm |
| CarePager-Mate | 60×55 | 644.5 → 472.35 | 0 | 0 | 0 | 0 mm |

CarePager-Mate 为容纳 ESP32-WROOM 天线包络、RS-485 器件和三个边缘连接器，将板高从 45 mm 调整为 55 mm，保留 1 mm 包络边距和底部天线 keepout。

## 4. 复现命令

```powershell
$env:WISH2CARE_TOOLCHAIN_ROOT='D:\Wish2Care_Toolchains'
$env:PYTHONPATH='.'
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q
D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/generate_026_evidence.py
$env:PLATFORMIO_CORE_DIR='D:\Wish2Care_Toolchains\platformio'
D:\Wish2Care_Toolchains\venv\Scripts\pio.exe run --project-dir firmware/care_mesh_pro
```

证据输出目录为 `artifacts/eda_boundary_probe/026-hardware-truth-closure/`。证据生成器要求三板 `.elf/.bin` 存在，完成统计后本地 `.pio` 缓存已清理。

## 5. 工具链与外部依赖

本轮继续复用 `D:\Wish2Care_Toolchains\`，未向 C 盘安装工具链、全局 pip 包或 PlatformIO 缓存。ngspice 47、FreeRouting CLI 2.6.0、PlatformIO Core 6.2.0、Espressif32 9.0.0、Arduino ESP32 4.0.0 和 GCC 15.2 均沿用 024 已验收的 D 盘安装。严格 doctor 与 FreeRouting DSN→SES 冒烟结果同步写入 026 证据包。

## 6. 修改范围

- `wish2care/z3_architect.py`、`catalog.py`、`ir.py`
- `wish2care/families/care_mesh_pro.py`
- `wish2care/subcircuits/analog_afe.py`、`peripherals_and_bus.py`
- `wish2care/spice_verifier.py`、`smt_optimizer.py`
- `wish2care/firmware_gen.py`、`wish2care/firmware_templates/common/hal_esp32.c`、`care_bathroom_syncope.c`
- `eda_adapter/pcb_placer.py`
- `wish2care/audit/rules_electrical.py`、`rules_interface_layout.py`、`sbh_fixtures.py`
- 生成后的 `firmware/care_mesh_pro/` 三板源码、引脚头文件和 board JSON
- `tests/c99_host_test_main.c`
- `tools/generate_026_evidence.py`
- `artifacts/eda_boundary_probe/026-hardware-truth-closure/`

## 7. GPT 自测记录

- `D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q`：`117 passed, 10 subtests passed`。
- GCC 15.2 C99 主机断言：`35 checks, failures=0`。
- PlatformIO 三环境真实编译成功：`carecore_hub`、`caresentinel_wet`、`carepager_mate`，`.elf/.bin` 尺寸和 SHA-256 已记录。
- 026 证据包重新生成成功，`validate_ir=[]`，三板正式 SBH `status=pass`，fixture `positive_pass=10`、`negative_pass=10`。
- 本地工作区已清理 `.pio` 重跑缓存和临时 `026-c99-pre.json`。

## 8. 待 Gemini 4 独立审核

请在默认 Windows PowerShell 环境独立复跑 026 证据生成、pytest、PlatformIO 三板编译摘要和 GitHub Actions CI，核对 WROOM 符号脚号、真实 Courtyard/keepout、AO3401A 与 SS14 引脚极性及导出的 JSON。审核通过后签发下一编号规划单，进入 M6 嘉立创EDA 4.1.126 实机三板一面板合成。

## 9. 提交信息

代码、三板生成物、026 证据和本交接单合并为一个收尾提交。最终提交哈希以仓库 `HEAD` 为准，远端 CI Run 在推送后回填到本单审核记录或由 Gemini 独立记录。
