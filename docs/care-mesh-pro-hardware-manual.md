# CareMesh Pro 硬件与首调手册

本手册对应 CareMesh Pro 三板基线。板级器件数量固定为 CareCore-Hub 65 颗、CareSentinel-Wet 29 颗、CarePager-Mate 44 颗，共 138 颗。线束契约采用 031-GM-4.3 修订版，湿区使用电池供电与 ESP-NOW 隔离，Hub 与 Pager 使用 RS-485，Hub 外接双路 EOLR 与 SCT-013。

## 1. 三板职责

| 板卡 | 主要功能 | 电源与通信 |
| --- | --- | --- |
| CareCore-Hub | UPS、ESP32 主控、CT 双量程、电阻末端监督、声光告警 | USB-C/电池 OR-ing，RS-485，I2C |
| CareSentinel-Wet | SHT30、门磁、漏水、毫米波存在检测 | 单节电池与 3.3 V LDO，ESP-NOW |
| CarePager-Mate | ACK、蜂鸣器、振动、四态指示灯与 RS-485 从站 | USB-C/电池 OR-ing，RS-485 |

板框分别为 85 × 60 mm、55 × 42 mm、60 × 55 mm。四角安装孔采用 3.2 mm 非金属化孔，ESP32 天线区域保持禁布、禁铺铜。

## 2. 电气闭环

### 电源与掉电

USB VBUS 经过保险丝、TVS 与肖特基二极管进入 VSYS。TP4056 管理锂电池，ME6211 输出 3.3 V。掉电时 Hub 保留告警逻辑与 NVS 状态，Pager 通过 RS-485 接收呼救帧。3.3 V 负载电流满足 `I_3V3 = I_MCU + I_sensor + I_indicator`，LDO 热耗散按 `P_LDO = (V_in - 3.3) × I_3V3` 复核。

### CT 双量程

SCT-013 外部线圈接 `VREF_DIV` 与 `CT_SENSE`。MCP6002 将信号分为高量程 `CT_HI` 与低量程 `CT_LO`，两路经 4.7 kΩ 抗混叠电阻和 100 nF 电容进入 ADC。软件按量程阈值选择 65 W 电热毯与 2200 W 热水壶的判定范围。

### EOLR 四态

Hub 的 `EOLR1_ADC` 与 `EOLR2_ADC` 分别接外部 10 kΩ 终端和 3.3 kΩ 拉绳急停盒。10 kΩ 上拉、22 kΩ 下拉形成可区分的短路、呼救、正常、断线电压阶梯。首调时记录四态电压，并以 `V_state = V_3V3 × R_down / (R_up + R_down)` 复核 ADC 窗口。

### 湿区隔离

Wet 不连接跨房间 RS-485 或 EOLR 电缆。J1 为 VBAT/GND，J3 为门磁，J4 为漏水，J5 为毫米波雷达。Wet 通过 ESP-NOW 加密帧上报 Hub，雷达回路由 MOSFET 进行电源门控。

## 3. 线束端子

| 端子 | 针脚顺序 |
| --- | --- |
| Hub ↔ Pager XH-3P RS-485 | 1 = RS485_A，2 = RS485_B，3 = GND |
| Hub 外部 EOLR XH-3P | 1 = EOLR1_ADC，2 = EOLR2_ADC，3 = GND |
| Hub SCT-013 PJ-327F | 1 = VREF_DIV，4 = CT_SENSE |
| Hub I2C 扩展 XH-4P | 1 = 3V3，2 = GND，3 = I2C_SDA，4 = I2C_SCL |
| 三板 UART0 XH-4P | 1 = 3V3，2 = GND，3 = TXD0，4 = RXD0 |

通电前逐条核对连接器丝印、线束颜色和万用表导通关系。RS-485 的 A/B 不能交换，外部线束不能把 3V3 接到 GND。

## 4. 五点上电首调 SOP

1. 不插入外部 EOLR、SCT-013、雷达和 RS-485 线束，限流电源设为 5 V、100 mA。
2. 测量 Hub 与 Pager 的 `VBUS`、`VSYS`、`3V3`，确认 5 V 输入、无异常反向电流，3.3 V 位于额定容差内。
3. 测量 `VREF_DIV`，确认其处于 ADC 中点附近。短接 `CT_SENSE` 到参考点，确认 ADC 不饱和。
4. 依次接入 EOLR 短路、呼救、正常、断线四态，记录 `EOLR1_ADC` 和 `EOLR2_ADC` 电压并保存为校准表。
5. 最后接入 RS-485 与外部传感器，确认 A/B/GND 顺序、ESP-NOW 湿区上报、Pager ACK 与 Hub NVS 消警闭环。

高危执行器保持软件安全阻断。该设计不驱动燃气阀、市电开关、门锁或自动给药机构。

## 5. 固件构建与烧录

所有工具链位于 `D:\Wish2Care_Toolchains`。设置 `PLATFORMIO_CORE_DIR=D:\Wish2Care_Toolchains\platformio` 后，在 `firmware/care_mesh_pro` 执行三板环境编译。烧录使用三板 UART0 端子，先接 GND，再接 3V3、TXD0、RXD0，确认串口号后单板操作。每次发布保存 `.elf`、`.bin` 和 SHA-256。

## 6. 证据与复核

离线工作台、混合信号剧场、Family IR、格式校验、EPRJ3 闭合、SBH 和线束证据统一归档在 `artifacts/eda_boundary_probe/032-goal-mode-production-closure/`。真实 staging 网表当前仍保留 030 的损坏网络和 format schema 错误，必须由 EasyEDA 实机修复后再申请终局签收。
