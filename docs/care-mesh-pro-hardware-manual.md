# CareMesh Pro 硬件与首调手册

**R6 只完成了数字与 CAD 层面的验证工作，尚未打样、上电或刷机。** 本手册列出设计参考值和样板检查项目。正式制造仍须经独立审核与人工批准。请勿依据导出的 Gerber、BOM 和贴片坐标直接投产。

[三板九页图集](../README.md#原生图集) · [工作台 v4](../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/workbench.html) · [器件库对账](../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/elib-bom-r6.json) · [商城资料及来源哈希](../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/supplier-properties.json)

## 1. 先核对版次和装配

| 板卡 | 板框 | 器件 | 主要接口 |
|---|---:|---:|---|
| CareCore-Hub | 85 × 60 mm | 65 | USB-C、电池、双路拉绳、CT、I²C、RS-485、导引灯 |
| CareSentinel-Wet | 55 × 42 mm | 29 | 电池、SHT30、门磁、漏水、毫米波、ESP-NOW |
| CarePager-Mate | 60 × 55 mm | 44 | USB-C、电池、RS-485、确认按键、振动、声光 |
| CareCore-Overlay | 85 × 60 mm | 面板 | Hub 的定位孔、按键、LED 透窗和导音孔 |

三板采用 ESP32-WROOM-32U，模组本体尺寸为 18.0 × 19.2 mm。四角安装孔直径 3.2 mm。IPEX 外接天线出线侧在顶、底两层设置禁布区。复核时检查焊盘、铜与过孔是否侵入，并确认同轴线缆弯曲空间。CAD 净空无法证明射频性能。

面板源文件的 `CANVAS` 表示 200 × 300 mm 母材。Layer 3 的 85 × 60 mm 闭合轮廓才是激光裁切成品。核对四角夹具区、四个 M3 孔，以及 SW1、LED1、LED2、BZ1 相对 Hub 的对位误差，设计限值为 0.10 mm。检查板边时仅允许 Hub 和 Pager 的 USB-C J1（C167321）及 Hub 的 3.5 mm 插座 J5（C128989）指定配合唇边沿插入方向过悬，限值 2.0 mm。其余位号、文字及轮廓均须留在板框内。

### XH 插座的节距差

三种 XH 立贴插座均按扩展库计费。商城标称节距为 **2.50 mm**，现有 PCB 封装焊盘节距约 **2.54 mm**。按首末引脚跨度计算，两者每增加一个间隔就相差约 0.04 mm。

| 料号 | 规格 | 数量 | 首末跨度差 |
|---|---|---:|---:|
| C146125 | XH-2P | 7 | 0.04 mm |
| C146126 | XH-3P | 3 | 0.08 mm |
| C146127 | XH-4P | 5 | 0.12 mm |

打样前将器件尺寸图与 1:1 焊盘图叠合，检查两端焊脚对焊盘的覆盖、贴装公差和壳体定位。再用样件核对配对胶壳、端子与线束方向，记录具体料号和批次。若出现偏脚或插合干涉，应先复核封装，禁止强行装配。

## 2. 逐针核对线束

下表从各板的 1 脚开始，按针号递增。相同针数的插座可能承载完全不同的网络。按板名和位号核对连接器方向、丝印与逐针导通，再接入低压线束。

| 板卡与位号 | 针脚网络 | 用途 |
|---|---|---|
| Hub J2、Wet J1、Pager J2 | VBAT、GND | 各板本地电池 |
| Hub J3、Wet J2、Pager J3 | 3V3、GND、TXD0、RXD0 | UART0 调试口 |
| Hub J4、Pager J4 | RS485_A、RS485_B、GND | 跨房间总线 |
| Hub J5 | 1 脚 VREF_DIV、4 脚 CT_SENSE | SCT-013 模拟量输入 |
| Hub J6 | EOLR1_ADC、EOLR2_ADC、GND | 两路末端电阻监督 |
| Hub J7 | 3V3、GND、I2C_SDA、I2C_SCL | I²C 扩展 |
| Hub J8 | 3V3、NIGHT_LIGHT_LOW | 外接低压导引灯 |
| Wet J3 | DOOR_CONTACT、GND | 门磁 |
| Wet J4 | 3V3、WATER_ADC | 漏水输入 |
| Wet J5 | VBAT、RADAR_RETURN、RADAR_OUT、GND | 雷达电源与信号 |
| Pager J5 | 3V3、VIB_LOW | 振动负载 |

Wet 采用本地电池和 ESP-NOW，不接跨房间 RS-485 或拉绳线缆。Wet J5 的 `RADAR_RETURN` 经 Q1 回到地，不能与第 4 脚直接短接。SHT30 U3 的 ADDR（2）接 GND，固件采用 7 位地址 `0x44`。ALERT（3）与 nRESET（6）未接。传感器引脚可按 [Sensirion SHT3x-DIS 数据手册](https://admin.sensirion.com/media/documents/213E6A3B/63A5A569/Datasheet_SHT3x_DIS.pdf#page=9)复核。

## 3. 电源与模拟量

### 供电和掉电策略

Hub 和 Pager 的 USB-C 屏蔽端子 `J1.0` 接地。两板用 SS14、AO3401A 组成 USB 与电池的供电路径。Hub 另含保险丝、TVS 与 TP4056 充电电路。Pager 和 Wet 没有这套板载充电电路。三板由 ME6211 提供 3.3 V。电池保护、充电温升、切换瞬态和反灌需单独测试。

`BAT_ADC` 常接 100kΩ / 100kΩ 分压（C25803）。Hub 用 R11/R12，Wet 用 R4/R5，Pager 用 R10/R11。`BAT_ADC_EN` 为预留引脚。按 3.7 V 理想电压估算，每组分压消耗 18.5 µA，采样值乘二得到电池电压。实物还需标定 ADC 输入阻抗、采样建立时间和电阻误差。

Hub 的 R5/R6 以 15 kΩ / 10 kΩ 分压采集 VBUS，固件按 2.5 倍还原，达到 4350 mV 时视为外电存在。Hub 没有环境光传感器，`care_ups_blackout_with_ambient` 显式传入 `ambient_known=false`。电池读数只用于电压监测。

| 状态 | 导引请求 | 外设卸载标志 |
|---|---|---|
| VBUS 存在 | 不触发断电导引 | 关闭 |
| 断电，照度未知（Hub 实际调用） | 120‰ 占空比 | 开启 |
| 断电，已知照度低于 8 lux（主机注入） | 120‰ 占空比 | 开启 |
| 断电，已知照度达到或超过 8 lux（主机注入） | 关闭导引 | 开启 |

主机测试只验证状态机和 PWM 请求。接入样板后仍要测量导引灯电流、实际照度、外设功耗与电池持续时间。

### CT 双量程与双路拉绳监督

Hub J5 引入 SCT-013 信号，MCP6002 以 1.32 V 为偏置。小电流通道 `CT_LO` 约 7.67 倍增益，大电流通道 `CT_HI` 为单位增益。两路通过 4.7 kΩ 和 100 nF 滤波。固件每 1250 µs 采一次，先采 LO 的 16 点完整窗口（20 ms）。削顶或采样超时就丢弃整窗，另采 HI 的 16 点，总时长 40 ms。模型中的负载估算还需用实际传感器变比、相位和 ADC 数据校准。只接经过隔离的低压信号。

Hub J6 两路分别采用 10 kΩ 上拉与 22 kΩ 下拉。线尾常接 10 kΩ，呼救时并联 3.3 kΩ。按 3.3 V 理想供电计算，短路、呼救、正常、开路时输入约为 0、0.602、1.344、2.269 V。每路独立使用滞回和三帧确认。实板应逐路记录四种状态的电压和 ADC 值，并将线阻和元件容差纳入阈值复核。

## 4. 声光与确认

[立创商城 C255327](https://www.jlc-smt.com/lcsc/detail/C255327.html) 将 GSD9605YB-3V2800 标为 **3 V 电磁有源蜂鸣器**。Hub 和 Pager 的 BZ1 均由 Q2 低侧开关控制。蜂鸣器内部振荡决定发声特性，固件通过 PWM 控制供电节拍和占空比。

Hub 告警时请求 2700 Hz、20% 占空比，静音时占空比归零。Pager 在 2.5 s 周期内将 PWM 频率从 2 kHz 扫至接近 2.7 kHz，同时调整占空比，按下 ACK 后静音。这些数值描述开关控制。样板需测启动电流、断续响应、实际频谱、声压与面板遮挡。当前无声压分贝或无源双频实测结论。指示灯视角、振动强度和按键触感也待装配验证。

## 5. 样板首调的五个测点

[工作台测点定义](../wish2care/bringup.py)与 PCB 共同标定下表的器件焊盘中心，单位为 mm。坐标采用板内坐标系。丝印弧和名称用于定位，未增设专用测试焊盘。更改布局后必须重取位置，实物探针可达性尚待确认。

| 靶点 | 板 / 网络 / 焊盘 | 中心坐标 (x, y) | 设计参考 |
|---|---|---:|---|
| TP_CORE_3V3 | Hub / 3V3 / R26.1 | (54.4459, 16.1011) | 3.30 V ±5% |
| TP_CORE_VSYS | Hub / VSYS / Q1.3 | (15.3498, 28.0010) | 随 USB、电池和负载变化 |
| TP_CORE_VREF | Hub / VREF_DIV / R16.2 | (32.9529, 12.7000) | 1.32 V ±5% |
| TP_WET_3V3 | Wet / 3V3 / R6.1 | (12.9997, 23.2471) | 3.30 V ±5% |
| TP_PAGER_3V3 | Pager / 3V3 / R7.1 | (54.6989, 38.5455) | 3.30 V ±5% |

取得获准测试的样板后，先断电检查极性、焊点、线束与电源轨对地阻抗。按器件额定值和审核确定的限流条件逐板验证，使用各板本地 GND，避免探针短接相邻焊盘。记录输入电压、各轨电流、温度和上述五点电压，出现异常立即断电。完成电源测试后再分别验证外部低压输入、总线、告警与 ACK，最后检查电池和断电场景。

## 6. 固件与证据

[三板固件](../firmware/care_mesh_pro/)使用 `care_mesh_frame_t` 的 20 字节小端布局。魔数与板号占 0–1 字节，序号占 4–7，事件、电池、带符号露点和负载依次从 8、10、12、14 开始。2–3 和 18–19 是清零填充。CRC-16-CCITT 初值为 `0xFFFF`，多项式为 `0x1021`，覆盖 0–15 字节，低字节存入 16，高字节存入 17。CRC 仅用于检错，不能提供身份认证和加密。

[编译回执](../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/platformio-rebuild.json)记录源码和三组 ELF/BIN 的 SHA-256。[五幕回放](../artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/theater-trace.json)使用主机模拟输入，覆盖设备帧和坏帧处理。实物收发、无线覆盖、远端确认、现场离家与无人状态来源仍需联调。复现命令见 [README](../README.md#本地复现)。

该原型仅用于低压研究，未取得医疗或消防认证。系统禁止直接控制燃气阀、市电、门锁或自动给药设备。
