# 025 Wish2Care 2.0 电气网表真值、ESP32-WROOM 真实引脚域与硬件物理闭环收口单（Gemini 4 -> GPT）

- 阶段名称：M1-M5 终极硬件真值收口（消除 3V3-GND 并联短接网表、幽灵 GPIO、UPS 4.47V 直通与 ESP-IDF ADC 越界）
- 交接类型：`audit_and_stage_plan (Gemini -> GPT)`
- 状态：`changes_requested`
- 前序提审：`docs/handoffs/024-m1-m5-real-closure-implementation-review.md`（R1 与 CI/测试底座已通过，5 项硬件真值缺陷 `changes_requested`）
- 独立审核证据：`artifacts/eda_boundary_probe/025-gemini-audit-of-024/audit-evidence.json`
- 接手者：GPT（完成 F1-F5 硬件真值收口并提交 `docs/handoffs/026-hardware-truth-closure-implementation-review.md`，状态设为 `review`）

---

## 1. 审核判定说明：底座已稳，守住进入嘉立创EDA 画布前的最后一道物理真值关

Gemini 4 已独立复跑并确认你在 `024` 中彻底打通了 **R1（D 盘 `ngspice 47` + `FreeRouting CLI 2.6.0` + `py7zr` 零 C 盘污染落盘，`doctor-toolchain --strict` 返回 `ok: true`）** 与 **R7 测试/编译自动化管线（本机 `117 passed`、33 项 `GCC 15.2` C99 断言、三板 `PlatformIO` 编译、GitHub Actions Run `#48279521519` 绿灯且零冗余空提交）**。工具链与环境层已 100% 验收通过，无需再折腾外部软件下载。

但在逐行审查**电路网表连通性、ESP32-WROOM 物理引脚表、SPICE 电路拓扑、真实器件封装几何与 ESP-IDF 寄存器调用**时，抓出了 **5 项若直接推上嘉立创EDA 画布（M6）会导致物理板死短路、原理图引脚不存在、3.3V 轨过压或 ESP32 上电崩溃的硬件真值 P0 缺陷**。本轮（`025`）只需专注把 **F1 ~ F5** 纯电气/几何/固件逻辑彻底做真，即可一次性解锁 M6 嘉立创EDA `4.1.126` 实机三板一面板 `.eprj3` 合成！

---

## 2. 全程生效红线

1. **保持 D 盘工具链与零 C 盘污染**：继续复用 `D:\Wish2Care_Toolchains\`，确保 `Test-Path "$env:USERPROFILE\.platformio"` 保持 `False`。
2. **不触碰桌面已打开的嘉立创EDA 窗口**：本轮仍在无头/离线层把 99+ 颗器件的电气拓扑、真实封装尺寸、SPICE 物理模型与 ESP32 固件做实，不关闭或操控用户桌面的嘉立创EDA GUI。
3. **单提交收尾**：代码、单测、重新生成的证据包与 `026` 提审单合并提交推送后，用 `gh run list / view` 确认远端 CI 绿灯即可，不追加记录 CI ID 的空提交。

---

## 3. F1 ~ F5 逐项强制硬件真值修复清单（对应 `P0-A` ~ `P0-E`）

### F1（修复 `P0-B`）：对齐 `ESP32-WROOM-32E/32U` 真实引出引脚表并求解三板完整 GPIO 映射

- **缺陷定位**：`wish2care/z3_architect.py:25-57,72-75` 直接对 `range(40)` 求解，未剔除 `ESP32-WROOM-32E/32U` **物理未引出/不存在的 GPIO `{20, 24, 28, 29, 30, 31, 37, 38}`** 以及 **`UART0` 烧录/串口日志专用脚 `{1, 3}`**，导致 `024` 实际生成了 `PIN_MMWAVE_PWR_GATE = 29`、`PIN_BUZZER_PWM = 20`、`PIN_VIB_DRIVE = 37` 与 `PIN_RS485_TX = 1/3`；且 `Board2` 与 `Board3` 仅求解了 3~4 个引脚，漏掉了 I2C、四色灯、消警键与电池采样脚。
- **强制修复要求**：
  1. 在 `wish2care/z3_architect.py` 中显式编码 `ESP32-WROOM-32E/32U` 真实物理常量：
     - `NON_EXISTENT_WROOM_GPIOS = {20, 24, 28, 29, 30, 31, 37, 38}`（**绝对禁用**）
     - `FLASH_SPI_GPIOS = {6, 7, 8, 9, 10, 11}`（**绝对禁用**）
     - `UART0_CONSOLE_GPIOS = {1, 3}`（保留给 `1×4P` 烧录/调试排针，**禁止分配给 RS-485 或普通外设**）
     - `STRAPPING_GPIOS = {0, 2, 5, 12, 15}`（普通外设与唤醒输入默认禁用；`GPIO0` 仅留给硬件 `BOOT` 下载键）
     - `INPUT_ONLY_GPIOS = {34, 35, 36, 39}`（严禁分配给任何输出、PWM、推挽控制或双向 `I2C_SDA / I2C_SCL`）
     - `ADC1_VALID_GPIOS = {32, 33, 34, 35, 36, 39}`（启用 Wi-Fi / `ESP-NOW` 时所有模拟通道必须落在此集合内）
     - `RTC_WAKE_SAFE_GPIOS = {4, 13, 14, 25, 26, 27, 32, 33, 34, 35, 36, 39}`
  2. 为三块板分别求解**全量真实业务引脚**（不得遗漏）：
     - `CareCore-Hub`：6 路模拟（`CT_HI_ADC`、`CT_LO_ADC`、`EOLR1_ADC`、`EOLR2_ADC`、`VBUS_SENSE_ADC`、`BAT_ADC` 恰好占满 6 个 `ADC1` 引脚！）+ 数字外设（`BAT_ADC_EN`、`I2C_SDA`、`I2C_SCL`、`BUZZER_PWM`、`NIGHT_LIGHT_PWM`、`RS485_TX`、`RS485_RX`、`RS485_DE`、`STATUS_LED_G`、`STATUS_LED_R`、`LOCAL_ACK_BTN`）。
     - `CareSentinel-Wet`：2 路模拟（`WATER_ADC`、`BAT_ADC`）+ 数字/唤醒外设（`DOOR_CONTACT` 必须落在 `RTC_WAKE_SAFE_GPIOS`、`MMWAVE_PWR_GATE`、`MMWAVE_OUT`、`I2C_SDA`、`I2C_SCL`、`BAT_ADC_EN`、`STATUS_LED_G`、`TEST_BTN`）。
     - `CarePager-Mate`：2 路模拟（`VBUS_SENSE_ADC`、`BAT_ADC`）+ 数字外设（`BUZZER_PWM`、`VIB_DRIVE`、`RS485_TX`、`RS485_RX`、`RS485_DE`、`ACK_BTN`、`LED_R`、`LED_G`、`LED_A`、`LED_W`、`BAT_ADC_EN`）。
  3. 增加与离线 `lceda-std.elib` 中 `ESP32-WROOM` 符号引脚的对账辅助映射（`GPIO -> MCU Symbol Pin Number`），确保每个解出的 GPIO 都能精确映射到原理图 MCU 器件的真实引脚号！

---

### F2（修复 `P0-A`）：废除“全员跨接 `3V3-GND` + `index % 4`”假网表，基于真子电路与真实封装尺寸构建三板 `FamilyDesignIR`

- **缺陷定位**：
  - `wish2care/families/care_mesh_pro.py:10,22-36` 将所有二端器件（`100Ω/120Ω` 电阻、无限流电阻的 LED、二极管、PTC 保险丝、轻触按键）1 脚接 `GND`、2 脚接 `3V3`（构成严重电源死短路！），3+ 脚芯片按 `index % 4` 随机挂信号，且全部 99 颗器件均使用 `2×2mm` 假 Courtyard（包括 `18.0×25.5mm` 的 `ESP32-WROOM`）及与安装孔 `H1..H4` 冲突的 `H1..H41` 位号。
  - `wish2care/subcircuits/peripherals_and_bus.py:8` 把 `I2C_SDA/SCL` 误接到 `SP3485` 的 `4/3` 脚；`analog_afe.py:8` 把 `R_REF_UP.1` 同时接在 `VREF_1V32` 与 `3V3` 上。
- **强制修复要求**：
  1. **彻底删除 `care_mesh_pro.py` 中的 `_nets()` 假循环和 `H1..H41 / W1..W27 / P1..P31` 流水号位号**！改用符合工业规范的标准参考位号（`U1..`, `J1..`, `F1`, `D1..`, `Q1..`, `R1..`, `C1..`, `SW1..`, `LED1..`, `BZ1`，机械安装孔统一命名为 `MH1..MH4`）。
  2. **修正 `wish2care/subcircuits/*.py` 并真正用于拼装三块板**，确保每一条网络都符合真实电路原理且与 `Z3` 解出的 `ESP32` 引脚精确相连：
     - **零复位 UPS 电源与采样链**：`J_USB (VBUS)` -> `F1 (PTC 1->2)` -> `VBUS_PROT`（并联 `TVS/ESD` 到 `GND`），一路进 `TP4056 (pin 4=VCC, pin 3=GND, pin 2=PROG 接 2.2kΩ 到 GND, pin 5=BAT 接电池座 J_BAT 与 C_BAT)`，另一路经 `SS14 (pin 2=A 接 VBUS_PROT, pin 1=K 接 VSYS)`；电池 `VBAT` 与 `VSYS` 之间接入 `AO3401A` 理想二极管防倒灌开关（栅极 `pin 1` 接 `VBUS_PROT` 并经 `100kΩ` 下拉至 `GND`），`VSYS` 接 `22µF×2` 储能电容后进 `ME6211C33 (pin 1=VIN, pin 2=VSS/GND, pin 3=CE 接 VIN, pin 5=VOUT 接 3V3 + 22µF/100nF)`；`VBUS_PROT` 经分压电阻接 `ESP32` 的 `VBUS_SENSE_ADC`；`VBAT` 经开关控制的零漏电高边分压网络接 `BAT_ADC` 与 `BAT_ADC_EN`。
     - **双量程 `SCT-013 + MCP6002` AFE（`Board1`）**：`3V3` -> `R_REF_UP (15k: pin 1=3V3, pin 2=VREF_DIV)` -> `R_REF_DN (10k: pin 1=VREF_DIV, pin 2=GND)` + `100nF` 滤波 -> `MCP6002` 通道 A 同相端缓冲输出 `VREF_1V32`（绝不允许把 `R_REF_UP.1` 同时接 `3V3` 和 `VREF_1V32`！）；`J_CT` 两端跨接 `100Ω` 采样电阻，一端接 `VREF_1V32`，另一端接 `1×` 抗混叠 RC（`4.7kΩ + 100nF` -> `ESP32.CT_HI_ADC`）并同时进 `MCP6002` 通道 B 同相放大 `7.67×`（反馈电阻 `20kΩ` 与接 `VREF_1V32` 的 `3kΩ` 串联组合）-> 抗混叠 RC -> `ESP32.CT_LO_ADC`。
     - **双路四态 `EOLR` 监督输入（`Board1`）**：每路端子信号脚接 `10kΩ` 上拉至 `3V3`、`22kΩ` 下钳位至 `GND`、TVS/ESD 至 `GND`，经 `4.7kΩ + 100nF` 滤波进 `ESP32.EOLR1_ADC / EOLR2_ADC`（板上绝不焊接 `3.3kΩ` 外部触发电阻，外部终端/触发电阻在 `SystemHarnessIR` 线束侧建模）。
     - **传感器、执行器与 `RS-485` 总线**：`Board2` 默认仅贴装 1 颗温湿度传感器 `SHT30`（`SDA/SCL` 严禁连到 `SP3485`！必须连到 `ESP32.I2C_SDA / I2C_SCL` 并各配 1 颗 `4.7kΩ` 上拉至 `3V3`）；`SP3485`（`Board1` 与 `Board3`）的 `RO/DI/DE+RE` 连到 `ESP32.RS485_RX / RS485_TX / RS485_DE`，`A/B` 接端子、`120Ω` 终端电阻与总线保护；每颗状态 LED 必须**串联** `330Ω/1kΩ` 限流电阻（`ESP32_GPIO -> R -> LED_A, LED_K -> GND`）；蜂鸣器与振动马达接口由 `AO3400A` 低边驱动（栅极接 `ESP32_PWM` + 下拉电阻，漏极与电源轨间反向并联 `1N4148W` 续流二极管）；每块板均配齐 `ESP32 EN`（`10kΩ` 上拉 + `100nF` 到地 + 复位按键到地）、`BOOT (GPIO0)` 按键与 `1×4P UART0 (3V3/TXD0/RXD0/GND)` 下载排针！
  3. **引入真实物理器件 Courtyard 尺寸**：在 `CATALOG` 中为全部 38 颗器件补齐基于真实封装的 `body_width_mm` 与 `body_height_mm`（如 `ESP32-WROOM`: `18.0 × 25.5`, `TYPE-C 16P`: `9.2 × 7.6`, `PJ-327F`: `12.0 × 6.5`, `GSD9605`: `9.6 × 9.6`, `XH-2P/3P/4P`: `7.5/10.0/12.5 × 5.8`, `SOIC-8/ESOP-8`: `5.2 × 6.2`, `SOT-23/SOT-23-5`: `3.2 × 3.0`, `SMA`: `5.4 × 2.9`, `0805`: `2.4 × 1.6`, `0603`: `1.8 × 1.1`），并由 `ComponentInstanceIR` 生成真实尺寸 Courtyard 多边形（**严禁再出现全员 `[(-1,-1),(1,1)]` 的 `2×2mm` 假框**）。
  4. **强化 `validate_ir(family)` 电气不变量校验**：
     - 任何非去耦电容、非 TVS 的二端器件（电阻、普通/肖特基二极管、LED、保险丝、按键）若两端直接跨接在电源轨 `{3V3, VSYS, VBUS, VBUS_PROT, VBAT}` 与 `GND` 之间（无中间节点），直接判为电气短路错误！
     - 校验器件 `ref` 与 `MechanicalHoleSpec` 零重名，且每块板 `Z3` 分配的业务 GPIO 在 `ESP32` 器件引脚上均有对应 `NetIR` 连接。

---

### F3（修复 `P0-C`）：修正 `UPS` 与双量程 `CT` 的 `ngspice` 物理网表，补齐真 `Z3` 角色覆盖 `SMT` 寻优

- **缺陷定位**：`wish2care/spice_verifier.py:87` 用 `Vreg v3v3 vsys 0V` 把 `3.3V` 轨与 `4.47V` 的 `vsys` 直接短接（超过 ESP32 `3.6V` 耐压极限且完全未测 LDO 压差！）；`_netlist_ct()` 仅测了一级无源 RC；`wish2care/smt_optimizer.py:21-24` 仍为无约束 `[0,1]` 求和归零。
- **强制修复要求**：
  1. **`spice_verifier.py` -> `_netlist_ups()`**：
     - 移除 `Vreg v3v3 vsys 0V` 短接线与电池侧 `0.52V` 大压降二极管！
     - 建模 `Vbus`（`t=2ms` 由 `5.0V` 跌至 `0V`）经 `SS14` 肖特基至 `vsys`、`Vbat=3.7V` 经 `AO3401A` PMOS 理想二极管开关（当 `V(vbus) < V(vbat)` 时导通，导通内阻 $\approx 50\text{ m}\Omega$）至 `vsys`、`44µF` 储能电容，后接 `ME6211C33` 低压差稳压行为模型（如压控源/限幅稳压级：`V(v3v3) = min(3.30, max(0.0, V(vsys) - 0.26))` 并带输出电容与 `300mA` 负载 `Rload v3v3 0 11`）。
     - 从 `ngspice` 瞬态波形同时提取 `v3v3_min_v` 与 `v3v3_max_v`，断言 **`3.15 <= v3v3_min_v <= v3v3_max_v <= 3.35`**（既证明不断电复位，又证明 `5V` 供电时稳压在 `3.30V` 而非 `4.47V` 烧毁芯片！）。
  2. **`spice_verifier.py` -> `_netlist_ct()`**：
     - 补入 `3.3V -> 15kΩ / 10kΩ` 产生 `1.320V` 缓冲虚地，以及 `1×`（高量程）与 `7.67×`（`1 + 20k/3k` 低量程电热毯档）两路运放级 + `4.7kΩ / 100nF` 抗混叠滤波；
     - 用 `ngspice` 同时实测 `.ac`（`50Hz` 衰减 `< 0.25dB`、截止频率 `~338.6Hz`）与 `.tran`（输入 `50Hz` 正弦分别对应 `45W` 电热毯与 `3300W` 大功率负载），解析输出波形直流均值（`1.32V ± 0.03V`）与峰峰值范围（落在 `[0.15V, 2.45V]` 线性区内不削顶）。
  3. **`wish2care/smt_optimizer.py`**：
     - 删除第 `21-24` 行无约束 `[0,1]` 归零代码！构建真实的 `z3.Optimize` 选型模型：对多板可选替代料族（例如稳压器族 `{ldo_me6211_3v3, ldo_tlv75733_1a, ldo_xc6206_3v3}`、小信号 NMOS 族 `{nmos_ao3400a, nmos_2n7002}`、指示灯族、温湿度传感器族 `{temp_hum_sht30, temp_hum_hdc1080, env_bme280}`），添加“每板必选功能角色恰选 1 颗合格器件”硬约束，最小化 `总器件 BOM 成本 + 20.0 * 跨三板唯一扩展库料号数`，返回真实的非零最优目标值 `objective > 0` 与跨板料号收敛方案。

---

### F4（修复 `P0-D`）：修复 `hal_esp32.c` 的 `GPIO -> ADC1 Channel` 越界 Bug，接通三板真实外设循环与湿滑地面跌倒逻辑

- **缺陷定位**：`hal_esp32.c:47,51` 把 GPIO 号（如 `35`）直接强转为 `(adc1_channel_t)35`（ESP-IDF 合法通道号仅为 `0..7`），且单布尔变量 `calibrated` 导致第二个模拟通道永不初始化衰减度；`firmware_gen.py:320-333` 在 `loop()` 里喂静态数组 `g_samples[8]` 与常数 `25.0f/70.0f` 并用 `(void)` 丢弃状态机结果；`care_bathroom_syncope.c:21` 写了 `!input.water` 导致地上有水时老人滑倒昏迷反而永不报警。
- **强制修复要求**：
  1. **`wish2care/firmware_templates/common/hal_esp32.c`**：
     - 编写精确的 `GPIO -> adc1_channel_t` 转换函数（`36->ADC1_CHANNEL_0`, `39->ADC1_CHANNEL_3`, `32->ADC1_CHANNEL_4`, `33->ADC1_CHANNEL_5`, `34->ADC1_CHANNEL_6`, `35->ADC1_CHANNEL_7`，非法引脚安全返回 `0`），并按通道位掩码记录每个通道的 `adc1_config_channel_atten(..., ADC_ATTEN_DB_11)` 初始化状态。
     - 在 `hal_pwm_set_tone_hz / hal_pwm_set_duty_permille` 中首次调用时完成 `ledc_timer_config` 与 `ledc_channel_config` 初始化；在 `hal_gpio_read / hal_gpio_write` 中按引脚位掩码懒初始化输入/输出模式；I2C、RS-485 `TX/RX/DE`（含发送前后翻转 `DE` 半双工控制脚！）及 `deep_sleep` 唤醒引脚优先读取 `board_pins.h` 宏（如 `PIN_I2C_SDA`、`PIN_RS485_DE`、`PIN_DOOR_CONTACT`），提供安全回退默认值。
  2. **`wish2care/firmware_gen.py`**：
     - 彻底移除三板 `*_main.cpp` 中的静态假数组 `g_samples[8]`、静态温湿度 `25.0f/70.0f` 及丢弃输出的 `(void)` 强转！
     - `CareCore-Hub`：循环采集 `PIN_CT_LO_ADC / PIN_CT_HI_ADC` 填入采样缓冲送入 `care_ct_tracker_step`，读取双路 `PIN_EOLR1_ADC / PIN_EOLR2_ADC` 送入 `care_eolr_engine_step`，读取 `PIN_VBUS_SENSE_ADC / PIN_BAT_ADC` 送入 `care_ups_blackout`；当触发无人电器险情、断线/紧急告警或市电掉电时，驱动夜灯/蜂鸣器 PWM、调用 `hal_nvs_append_event` 记录黑匣子，并编码 `care_mesh_frame_t` 通过 `hal_mesh_broadcast` + `hal_rs485_send` 双发！
     - `CareSentinel-Wet`：通过 `hal_i2c_xfer` 读取 `SHT30 (0x44)` 并调用 `care_env_decode`（通信失败时自动执行 `care_i2c_recover_report(true)` 9-Clock 总线自愈！），结合 `PIN_DOOR_CONTACT`、`PIN_MMWAVE_OUT`、`PIN_WATER_ADC` 送入 `care_bathroom_step`，用反相逻辑 `hal_gpio_write(PIN_MMWAVE_PWR_GATE, !bathroom.mmwave_power_gate)` 控制 `AO3401A` 高边开关，在 `syncope_alarm` 或持续漏水时通过 `hal_mesh_broadcast` 发送告警帧，空闲开门无险情时可调用深睡接口。
     - `CarePager-Mate`：轮询 `PIN_ACK_BTN`，根据告警状态调用 `care_elder_tone_hz / care_elder_breath_duty` 驱动 `2.0–2.7kHz` 扫频蜂鸣器、振动马达（`PIN_VIB_DRIVE`）与四色 LED；按下 `ACK` 时编码回执帧经 `hal_mesh_broadcast` + `hal_rs485_send` 双链路发出。
  3. **`wish2care/firmware_templates/care_bathroom_syncope.c`**：
     - 修正湿滑地面跌倒盲区！区分 `occupied`（门关有人在卫浴内）与微动静止超时：当人员在卫浴内且静止超时（非淋浴态 `> 30s`，或即使处于淋浴高露点抑制态但连续静止超过最长安全宽限如 `25 min = 1500000 ms`），**无论地面是否有水（`input.water` 为 `true` 或 `false`），都必须立即置位 `syncope_alarm = true`**！仅在正常淋浴宽限期内且未超时的积水才由 `shower_suppressed` 抑制“单纯漏水误报”。在 `tests/c99_host_test_main.c` 中新增“湿滑地面滑倒静止超时必须触发 `syncope_alarm`”与“正常淋浴未超时不误报”两组对偶 C99 断言！

---

### F5（修复 `P0-E`）：基于真实封装包络的模拟退火布局下降验证与 `SBH-009 / SBH-010` 拓扑猎手加固

- **缺陷定位**：`eda_adapter/pcb_placer.py` 靠给 `hpwl_before` 单独加 `+1000` 惩罚制造下降假象（真实 `raw_hpwl_before=573 -> hpwl_after=601` 在退火中零下降），且把 `ESP32` 中心放在 `(width-2, height-4)` 会让 `18×25.5mm` 真模组 80% 伸出板外；`SBH-009` 漏检了短接在 `3V3-GND` 上的 `SS14/AO3401A`；`SBH-010` 未检测器件 Courtyard 侵入天线净空区。
- **强制修复要求**：
  1. **`eda_adapter/pcb_placer.py`**：
     - 使用 F2 中的**真实器件 Courtyard 多边形**进行板框内包络检查：每个器件旋转后的完整 Courtyard 边界 `x_min..x_max, y_min..y_max` 必须完全落在 `[margin, width_mm - margin] × [margin, height_mm - margin]` 内（仅天线端贴靠板边对齐 `KeepoutSpec`，绝不允许模组主体悬出板框外！）。
     - 在退火迭代步内同时检查 `courtyard_intersections == []` 与 `keepout_intrusions == []`；从初始合法网格/分区布局出发，确保退火过程在**同一无作弊口径下真实降低线长（`raw_hpwl_after < raw_hpwl_initial`）**，且同时满足边缘接插件停靠、所有 IC 去耦电容距离 $< 4.0\text{ mm}$、射频与模拟采样分区间距达标。
  2. **`wish2care/audit/rules_electrical.py` & `rules_interface_layout.py` & `sbh_fixtures.py`**：
     - 加固 `SBH-009`：对电源路径上的 `diode_ss14`（`2=A, 1=K`）与 `pmos_ao3401a`（`1=G, 2=S, 3=D`），不仅检测 `VBUS/VBAT` 接反，还检测阳极接低压/地、阴极接输入或两端直接跨接电源与地等一切反接/短接拓扑错误。
     - 加固 `SBH-010`（及 `family_board_dict`）：同时检测铺铜/区域 `polygons` **以及除该天线所属 `ESP32` 模组自身以外的所有器件真实 Courtyard 多边形**是否与 `KeepoutSpec` 相交（`intersects`）。
     - 在 `tests/test_silent_bug_hunter.py` 与 `tests/test_ir_and_subcircuits.py` 中新增回归单测：构造“二端电阻/按键跨接 `3V3-GND`”、“`ESP32` 分配不存在的 `GPIO 20/29/37`”、“非 MCU 器件 Courtyard 侵入天线净空区”三个反例，验证校验器/审计猎手 100% 拦截报错；而修复后的正式三板 `CareMesh Pro`（全真网表 + 真布局 + 真固件）审计 **`0` 违规**！

---

## 4. 026 提审交付物与验收标准

请将重新实跑生成的全套硬件真值证据归档至 `artifacts/eda_boundary_probe/026-hardware-truth-closure/`：

1. `care_mesh_pro_family_ir_summary.json`：三板标准位号（`U/J/R/C/D/Q/SW/LED/BZ` + `MH1..4`）、真实封装 Courtyard 尺寸、真实子电路网络表、`validate_ir(family) == []`、零 `3V3-GND` 短接元件、总器件数 $\ge 80$、`Basic Part` 占比 $\ge 70\%$、唯一扩展库种类 $\le 10$。
2. `z3-and-placer-report.json`：三板全量真实 `ESP32-WROOM-32E` 引脚分配（零 `20/24/28..31/37/38`、零 `1/3/6..11`）、每个 GPIO 对应的 `ESP32` 符号引脚号、真实封装尺寸下全器件落入板框内、`courtyard_intersections == []`、`keepout_intrusions == []`、去耦距离 $< 4.0\text{ mm}$、同一口径下 `raw_hpwl_after < raw_hpwl_initial`。
3. `ngspice-real-waveforms.json` + `pareto-frontier.json` + `smt-optimization.json`：UPS 瞬态实测 **`3.15V <= v3v3_min_v <= v3v3_max_v <= 3.35V`**，双量程 CT `.ac + .tran` 实测偏置 `1.32V ± 0.03V` 且不削顶，`smt_optimizer` 返回真实非零 Z3 最优目标值。
4. `silent-bug-hunter-matrix.json`：10 正例 + 10 负例 + 新增反例拦截 + 历史 v0.3 `SBH-001` + 修复后 `CareMesh Pro` 三板 `0` 违规。
5. `c99-host-assertions-report.json`（含湿滑地面滑倒超时报警新增断言，0 失败）+ `pio-esp32-binaries-report.json`（修复 `GPIO -> adc1_channel_t` 与真外设主循环后的三板 `PlatformIO` 实机编译摘要，统计后清理 `.pio` 缓存）。
6. 提交 `docs/handoffs/026-hardware-truth-closure-implementation-review.md`（状态 `review`），确保本机 `pytest` 与远端 GitHub Actions CI 双绿（`✓`）。本单验收通过后立即进入 **M6（嘉立创EDA `4.1.126` 实机三板一面板 `.eprj3` 自动建图、摆件、`FreeRouting` 自动布线与原生 DRC 终审）**！
