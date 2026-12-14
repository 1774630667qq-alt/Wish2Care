# Wish2Care 2.0 · CareMesh Pro

**守望灯塔**把中文照护需求转成可检查的低压电子系统。输入“湿区需要异常提醒，床头可以确认，停电也能找到按钮”，可沿着同一份电路设计追踪传感器、引脚、固件和模拟波形。安全规则会拦截燃气阀、市电开关、门锁和自动给药等高危请求。

[离线工作台 v4](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/workbench.html) · [硬件与首调手册](docs/care-mesh-pro-hardware-manual.md) · [嘉立创 EDA 源工程](designs/staging/care_mesh_pro_v2/) · [核验证据](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/)

> **R6 仍处于 staging。** 已开展数字仿真与 CAD 孪生验证，三板固件已编译。尚未打样、上电或刷机，未批准投产。项目仅供低压原型研究，未取得医疗、消防或家用电气认证。

#嘉立创EDA AI生态热身赛

## 从一次断电开始看

1. 下载 `workbench.html`，在本地浏览器打开。回放第二幕，查看 VBUS 下降时的供电波形和 C99 状态。Hub 没有环境光传感器，断电时请求 **12% 占空比**的低亮导引。实际亮度与续航仍需样板测量。
2. 选中 `TP_CORE_VREF`，工作台会定位到 Hub 的 `R16.2`，高亮 `VREF_DIV` 网络。对照 [Hub 第三页](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P3_DualRange_CT_And_EOLR_AFE.png)，可追溯到 1.32 V 偏置与双量程前端。
3. 移动示波器 A、B 游标，在波形下方读取 Δt 和 ΔV。CT 幅频与相频图共用频率刻度。五幕回放中的 20 字节帧来自主机端 C99 模块，支持检查 CRC-16-CCITT、序号和事件字段。

## 三板一面板

| 载体 | 成品尺寸 | 器件 / 端点 / GPIO | 分工 |
|---|---:|---:|---|
| CareCore-Hub | 85 × 60 mm | 65 / 188 / 17 | 电池后备供电、CT 双量程、双路拉绳监督、RS-485 和本地确认 |
| CareSentinel-Wet | 55 × 42 mm | 29 / 87 / 10 | 电池供电，SHT30、门磁、水浸和毫米波输入，ESP-NOW 上报 |
| CarePager-Mate | 60 × 55 mm | 44 / 128 / 13 | RS-485、床头确认、声光和振动反馈 |
| CareCore-Overlay | 85 × 60 mm | 5 层 | 在 200 × 300 mm 母材上定位按键、双 LED 透窗、导音孔和四个安装孔 |

[家族电路定义](wish2care/families/care_mesh_pro.py)汇集 138 个器件和 403 个网络端点。Z3 按 PCB 焊盘网络约束 40 项 GPIO，固件沿用同一套分配。Wet 的 SHT30 地址脚接地，7 位地址为 `0x44`。Hub 和 Pager 的 USB-C 屏蔽端子 `J1.0` 接地。

### 原生图集

| 载体 | 原理图分册 | 版图 |
|---|---|---|
| Hub | [P1 供电与 UPS](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P1_Power_ZeroReset_UPS.png) · [P2 主控与调试](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P2_ESP32_Core_Debug.png) · [P3 CT 与拉绳](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P3_DualRange_CT_And_EOLR_AFE.png) · [P4 总线与输出](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-P4_RS485_I2C_Actuators.png) | [PCB 1](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareCore-Hub-pcb.png) |
| Wet | [P1 电池与主控](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-P1_Battery_LDO_ESP32.png) · [P2 湿区传感](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-P2_SHT30_Water_Door_Radar.png) | [PCB 2](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CareSentinel-Wet-pcb.png) |
| Pager | [P1 电源](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-P1_USB_UPS_LDO.png) · [P2 主控与总线](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-P2_ESP32_RS485.png) · [P3 声光、振动与确认](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-P3_Warble_Vib_QuadLED_ACK.png) | [PCB 3](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/CarePager-Mate-pcb.png) |
| Overlay | [面板源文件](designs/staging/care_mesh_pro_v2/panel/CareCore-Overlay.epan2) | [面板图](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/panel.png) |

原理图要求长边至少 2400 px，PCB 与面板至少 1600 px。复核时按[原生导出清单](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/native-exports.json)检查输入与输出的 SHA-256，再核对 R6 的 `r6-captures/readback.json`。PCB 的双面 RF 禁布区、1 oz 铜最小 6 mil 净距和零飞线均须独立核对。

### 物料与验证范围

[器件库记录](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/elib-bom-r6.json)与[商城属性](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/supplier-properties.json)可按料号查证。三板共有 **109 个基础库位置（78.99%）与 29 个扩展库位置**。扩展库按 11 种料号合并，模型按每种 ¥20 估算换料费，共 ¥220。15 个 XH 插座均计入扩展库。标称节距与焊盘节距相差 0.04 mm，装配前需核对样件。费用仅供方案估算。

| 场景 | 数字验证 | 样板或现场仍需验证 |
|---|---|---|
| 湿区异常 | 门磁、存在信号、水浸与露点变化参与淋浴抑制 | 传感器位置、潮湿环境可靠性、误报与漏报 |
| 停电导引 | ngspice 供电瞬态、零电源反例和未知照度退化策略 | 电池保护、温升、切换、照度与持续时间 |
| 家电负载 | CT 双量程整窗采样与主机注入的离家、无人条件 | 负载标定和现场状态来源 |
| 双路拉绳 | 各通道独立判定短路、呼救、正常和断线 | 线阻、阈值和故障注入 |
| 跨房提醒 | 主机验证帧编解码、坏帧与重放拒绝 | ESP-NOW、RS-485 收发和端到端确认 |
| 适老交互 | CAD 面板对位和固件声光、振动控制 | 触感、声压、装配公差和可辨识度 |

## 本地复现

从 Windows PowerShell 5.1 的仓库根目录运行。预装 D 盘 Python 虚拟环境、GCC、Java、FreeRouting、ngspice 47 与 PlatformIO，以及嘉立创 EDA 专业版 4.1.126 和对应器件库。临时文件、pytest 缓存与三板构建产物均放到 D 盘。以下操作不烧录设备。

```powershell
$toolchain = 'D:\Wish2Care_Toolchains'
$py = Join-Path $toolchain 'venv\Scripts\python.exe'
$run = Join-Path "$toolchain\tmp" ("caremesh-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $run | Out-Null
$env:WISH2CARE_TOOLCHAIN_ROOT = $toolchain
$env:TEMP = $env:TMP = $env:TMPDIR = $run
$env:PYTHONUTF8 = $env:PYTHONDONTWRITEBYTECODE = '1'
$env:PLATFORMIO_CORE_DIR = "$toolchain\platformio"
$env:PLATFORMIO_BUILD_DIR = "$run\pio-build"
$env:PLATFORMIO_LIBDEPS_DIR = "$run\pio-libdeps"
$env:PLATFORMIO_WORKSPACE_DIR = "$run\pio-workspace"
$env:WISH2CARE_ENABLE_NETWORK_MODE = '0'
& $py -B -m wish2care.cli doctor-toolchain --strict
& $py -B -m wish2care.cli family-plan '独居老人湿区与床头照护' -o "$run\family-plan.json"
& $py -B -m wish2care.cli verify-circuits
& $py -B -m wish2care.cli run-theater -o "$run\trace.json"
& $py -B -m wish2care.cli codegen-family -o "$run\firmware"
1..3 | ForEach-Object {
  & $py -B -m wish2care.cli audit-project --pcb "designs/staging/care_mesh_pro_v2/pcb/PCB$_.epcb2" --firmware firmware/care_mesh_pro -o "$run\audit-$_.json"
}
& $py -B -m wish2care.cli build-workbench -o "$run\workbench.html"
& $py -B tools/rebuild_mesh_firmware.py --build-dir "$run\pio-build" --output "$run\local-build.json"
& $py -B -m pytest -q -p no:cacheprovider
$baseline = "$toolchain\tmp\R6\_tmp\main-build"
& $py -B tools/verify_release_closure.py --output-dir "$run\gates" --build-dir $baseline
```

逐项检查退出码。独立编译把六个镜像与 `local-build.json` 放入新目录。可将其中的 `sources_sha256_lf`、编译退出码和警告数与[主仓编译回执](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/platformio-rebuild.json)核对。路径等构建元数据会影响二进制摘要。RG-11 逐字节核验本次留存的六个 ELF/BIN，需要本机 `$baseline` 原件。原件缺失或哈希不符，门禁会失败。请保留原件，避免在该目录重编。

门禁报告写入 `$run\gates\release-closure-14-gates.json`，其中 `checks` 给出每项判据和结果。复验时请保持工作树和 Git 索引稳定。

## 14 项验收

**R6 在主仓用 Windows PowerShell 5.1 通过 14/14 项门禁。** pytest 通过 627 项测试和 10 项子测试，零失败、零错误、零跳过。九页原理图和三板 PCB 的原生严格 DRC 均为零错误、零告警，三板零活动飞线。13 份 CAD 文档通过严格格式检查，三板 PlatformIO 编译零警告。[逐项实测结果](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/release-closure-14-gates.json)与[文件摘要清单](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/sha256-manifest.json)可供复核。

RG-03 按 035 §3.1 采用实库分类，固定 BOM 查得 11 种扩展料，超过原计划上限 9 种。报告保留 `plan_limit_met=false`。RG-05 对六面实际铺铜逐层计算，计入 4 mil 轮廓余量和数值误差后，最小异网净距下界为 6.036975 mil。

| 门禁 | 核验内容 |
|---|---|
| RG-01 | D 盘工具链和缓存，用户目录无 PlatformIO 缓存 |
| RG-02 | 只读资产、Git 状态与 CLI 会话清理 |
| RG-03 | 家族电路、原生 BOM、库分类及换料费 |
| RG-04 | 九页原理图、布局、属性、原生严格 DRC 和独立分图 |
| RG-05 | 路由重放、RF 净空、双面铺铜、6 mil 与原生严格 DRC |
| RG-06 | 母材夹具区、成品外框和 Hub 孔位对齐 |
| RG-07 | 高清图、Gerber、BOM、贴片坐标及来源摘要 |
| RG-08 | 工程内文档身份与 13 份[严格格式回执](artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/strict-format-r6.json) |
| RG-09 | SBH-001 至 SBH-010、正反例和线束针序 |
| RG-10 | UPS、CT、EOLR 仿真，方案费用及续航估算 |
| RG-11 | 三板编译、C99 主机五幕和断电策略 |
| RG-12 | 工作台证据绑定、1440 px 与 520 px 交互和篡改拒绝 |
| RG-13 | 文档与证据完整性、单个 JSON 不超过 500 KB |
| RG-14 | 主仓全量 pytest 至少 528 项、密钥与隐私扫描、Git 洁净度 |

CareNode-Mini v0.3 作为只读历史基线保留。CareMesh Pro 仅位于 `designs/staging/care_mesh_pro_v2/`。
