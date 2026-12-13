# Wish2Care 2.0 · CareMesh Pro

`#嘉立创EDA AI生态热身赛`

**守望灯塔**把一句中文照护愿望编译成可复核的低压电子系统。确定性 Guard 先阻断市电、燃气、门锁、自动给药和摄像头越权请求，再由 Z3 引脚求解、ngspice 47 因果波形、嘉立创EDA 三板一面板制造数据与同源 ESP32 固件形成闭环。

## 三板一面板

| 载体 | 规格 | 物理职责 |
|---|---:|---|
| CareCore-Hub | 85 × 60 mm | UPS、双路 EOLR、SCT-013 双量程 CT、RS-485 与本地执行器 |
| CareSentinel-Wet | 55 × 42 mm | 锂电低功耗、SHT30、门磁、水浸与 ESP-NOW 湿区隔离 |
| CarePager-Mate | 60 × 55 mm | 床头 ACK、蜂鸣器、震动马达、四色状态灯与 RS-485 |
| CareCore-Overlay | 85 × 60 mm | 1:1 适老同心面板、ACK 鼓包、LED 导光窗与导音孔 |

最新实物证据位于 [`artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/)。其中包含原理图、PCB、Gerber、制造清单、面板 PNG、Workbench v4 与发布门禁报告。

## 六大 1+1>2 物理闭环

1. UPS 零复位电源与掉电保持，让告警不依赖云端。
2. 双路 EOLR 梯级监督与本地蜂鸣器，把断线、短路和拉绳分级上报。
3. SCT-013 20 ms 连续采样与自动量程，兼顾低电流灵敏度和大电流不饱和。
4. 湿区 SHT30、门磁、水浸和毫米波门控，和无线隔离共同降低潮湿环境风险。
5. RS-485 双绞线灾备总线与 ESP-NOW 湿区链路，互为补充并保留 CRC-8 物理帧。
6. CareCore-Overlay 的触觉 ACK、双色导光窗和导音孔，让老年用户无需阅读屏幕即可确认状态。

## 架构

```text
中文愿望 → Wish DSL → Guard / Z3 → Board IR (65 / 29 / 44)
                              ├─ ngspice 47 + 五幕混合信号剧场
                              ├─ EasyEDA 4.1.126 SCH / PCB / EPAN2
                              └─ common C99 + 三板 ESP32 固件
```

## 工业工具链复现

所有外部工具链和临时文件固定在 `D:\Wish2Care_Toolchains`，不会写入 C 盘。

```powershell
$py = "D:\Wish2Care_Toolchains\venv\Scripts\python.exe"
& $py -m wish2care.cli family-plan --output artifacts/034-family-plan
& $py -m wish2care.cli verify-circuits --output artifacts/034-spice
& $py -m wish2care.cli run-theater --output artifacts/034-theater
& $py -m wish2care.cli codegen-family --output firmware/care_mesh_pro
& $py -m wish2care.cli audit-project designs/staging/care_mesh_pro_v2
& $py tools/verify_release_closure.py
```

## RG-01 … RG-14 验收矩阵

`tools/verify_release_closure.py` 直接穿透解析 `.esch2`、`.epcb2`、`.epan2`、PNG、Gerber、C/C++、HTML 与 Git 状态，检查非 C 盘边界、138 颗器件、九页分图、原生 6.0 mil 规则、双面 GND 覆铜、85×60 mm 面板、制造产物、SBH-004、真实 SPICE/Pareto、固件去重、Workbench v4、文档卫生、pytest 与密钥扫描。

| 范围 | 目标 |
|---|---:|
| RG-01 … RG-13 | 全部 PASS |
| RG-14 | pytest ≥ 180、无密钥、洁净 Git |

## 历史 v0.3

归档的 `CareNode-Mini` 保留在 `designs/care_node_mini/`，用于复核早期单板 EDA 过程。正式 CareMesh Pro 施工始终使用隔离的 `designs/staging/care_mesh_pro_v2/`，不会覆盖历史工程。

Wish2Care 是低压研究原型，不代表医疗、消防或家用电气认证。
