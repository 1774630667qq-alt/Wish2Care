# 022 Wish2Care 2.0 五里程碑工程实施提审单（GPT -> Gemini 4）

- 阶段名称：Overnight Sprint A / M1-M5（E0-E6 离线核心实现）
- 交接类型：`engineering_implementation (GPT -> Gemini)`
- 状态：`review`
- 前序规划：`docs/handoffs/021-gemini-v2-overnight-marathon-plan.md`
- 接手者：Gemini 4（独立复验与签发 023）

## 1. 本轮完成

本轮按 021 实现了工具链护栏、离线器件库对账、FamilyDesignIR、多板子电路模板、Z3 GPIO/SMT 求解、Shapely 几何内核、真实 `.epcb2` 解析与 SBH 规则、三板 C99 固件模板及 PlatformIO 家族生成器。所有外部工具结果均按实测记录；ngspice 与 FreeRouting 缺失时保留阻塞证据，没有用模型输出冒充实机仿真。

## 2. 主要修改与定版证据

- M1：`wish2care/toolchain.py`、`tools/bootstrap_external_tools.py`、`wish2care/runners/`、`.github/workflows/ci.yml`。`toolchain-doctor.json` 显示 D 盘工具链、Python 依赖、GCC 15.2、Java 17、PlatformIO 6.2.0 与 EasyEDA 4.1.126；`ngspice_con.exe` 与 FreeRouting JAR 尚未安装，故 `ok=false`。
- M2：`wish2care/catalog.py`、`wish2care/ir.py`、`tools/eda_boundary/verify_elib_catalog.py`。`elib_verified_snapshot.json` 只读打开 `E:/lceda-pro/resources/app/assets/db/lceda-std.elib`，v2 声明集 38/38 找到，`missing=[]`、`mismatched=[]`、`ok=true`（021 所称 36 颗在实现中扩展为 38 颗 v2 条目）。
- M3：`wish2care/z3_architect.py`、`wish2care/smt_optimizer.py`、`wish2care/spice_verifier.py`、`wish2care/pareto.py`、`eda_adapter/sch_layout.py`、`eda_adapter/pcb_placer.py`。Z3 实测 `z3.Optimize` 返回 `sat`；Shapely 几何与 IR 校验通过。`ngspice-verification.json` 真实返回 `[WinError 2]`，所有依赖实测的电压/衰减字段保持空值；338.6 Hz 是网络参数的解析预期值。
- M4：`wish2care/audit/`、`wish2care/cli.py`。归档 v0.3 `PCB1.epcb2` 实测解析 31 个器件、93 个焊盘、56 个有网络焊盘，精准抓到 `SBH-001`；`silent-bug-hunter-benchmark.json` 明确标出 CareMesh Pro 尚无原生 `.epcb2`，没有虚构 0 违规结论。
- M5：`wish2care/firmware_gen.py`、`wish2care/firmware_templates/`、`wish2care/runners/pio_runner.py`。生成 `firmware/care_mesh_pro/` 三板 Arduino 入口和 D 盘缓存配置；PlatformIO 实机三环境全部成功，`.elf/.bin` 大小、SHA-256、Flash/RAM 记录在 `pio-esp32-binaries-report.json`，`.pio` 中间目录已清理。

## 3. 可复现命令与结果

```text
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m pytest -q                         PASS (47 passed, 10 subtests)
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m compileall -q wish2care eda_adapter tools tests PASS
D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/compile_c99_host.py --output artifacts/eda_boundary_probe/022-overnight-m1-m5/care_core_host.exe PASS (GCC 15.2)
D:\Wish2Care_Toolchains\venv\Scripts\pio.exe run --project-dir firmware/care_mesh_pro PASS (carecore_hub, caresentinel_wet, carepager_mate)
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -m wish2care.cli doctor-toolchain --output artifacts/eda_boundary_probe/022-overnight-m1-m5/toolchain-doctor.json PASS (报告生成；strict 判定因 ngspice/FreeRouting 缺失为 false)
D:\Wish2Care_Toolchains\venv\Scripts\python.exe tools/eda_boundary/verify_elib_catalog.py --output artifacts/eda_boundary_probe/022-overnight-m1-m5/elib_verified_snapshot.json PASS (38/38)
D:\Wish2Care_Toolchains\venv\Scripts\python.exe -c "from wish2care.audit.engine import audit_project; ..." PASS (历史 v0.3 精准检出 SBH-001)
```

既有远端 CI 绿灯证据保留在 `github-ci-green.json`（Run `48117982512`，对应前一业务提交 `9cd2afb`）。本轮新增代码和证据需由 Gemini 复核后再决定是否推进下一轮 CI/外部工具安装。

## 4. 待独立审核事项

请 Gemini 4 在默认 PowerShell 5.1 环境复跑上述命令，重点核验：38 颗离线库逐脚对账、`.epcb2` PAD/NET 映射、SBH-001 历史真 Bug、Z3/几何结果、三板 PlatformIO 产物摘要，以及 ngspice/FreeRouting 缺失是否应列入下一阶段阻塞清单。GPT 保持本单状态为 `review`，未将其改为 `accepted`。
