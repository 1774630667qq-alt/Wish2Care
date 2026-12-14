# Wish2Care 3.0 总体架构升级蓝图（双模型三轮联署定稿版）

- 版本状态：`approved_by_user (2026-12-14 20:35 Asia/Shanghai)`
- 关联冻结基线：
  - `v0.3 CareNode-Mini`：`designs/care_node_mini/`、`firmware/care_node_mini/`（只读保留）
  - `v2.0 R6 CareMesh Pro`：`main@e68242d`（`designs/staging/care_mesh_pro_v2/`、`firmware/care_mesh_pro/`、`artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`、`tools/verify_release_closure.py` `14/14 PASS` 只读冻结防退化）
- 产品定位：**Wish2Care 3.0 — 面向低压离线家庭照护场景的可验证软硬件协同设计编译器（Verifiable Hardware–Software Co-Design Compiler）**

---

## 1. 核心跃迁定义：从“高精度固定参考系统”到“可验证软硬件协同设计编译器”

`Wish2Care 2.0 (R6)` 已证明一套固定三板系统（138 颗器件、403 个电气端点、40 项 GPIO、9 页零告警原理图、3 块双面 `6.0 mil` 严格零 DRC 零飞线 PCB、微米级对位面板与 627 项测试）的工业级实现深度。

`Wish2Care 3.0` 解决的是更高一阶的工程命题：
> **当用户改变一句中文照护需求、替换一颗缺货芯片或发生一处物理装配偏差时，系统能够自动推导受影响的电路拓扑、嘉立创EDA 原生版图、PCB 提取物理网表、同源可实例化 C99 固件与运行时序，重新完成跨层工程计算，并交付可复现的通过证明或物理失败反例。**

| 维度 | Wish2Care 2.0 (R6 冻结基线) | Wish2Care 3.0 (协同设计编译器目标) |
|---|---|---|
| 中文需求入口 | 解析意图并执行 Guard，但 `family-plan` 输出固定三板 | `CareIntentContract` 直接驱动模块选配、板数分区、BOM 与固件生成 |
| 多板拓扑 | 固定 `Hub + Wet + Pager` 三板 | 同一综合器按约束生成 T1 单板、T2 双板无线、T3 三板旗舰、T4 扩展多节点及盲测陌生组合 |
| Z3 / MaxSMT | 验证已落盘固定 GPIO 的物理合法性 | 联合求解模块分区 $x_{m,b}$、候选料号 $p_{m,k}$、GPIO、LEDC 独立定时器、通信链路与三档报价 |
| SPICE 物理模型 | 独立手写常数网表模板 | 从真实 `.epcb2` 焊盘网络、LCSC 器件参数与关键供电铜线几何动态提取可追溯 `.cir` |
| 混合信号仿真 | `ngspice` 批处理样本单向喂给主机进程 | Windows/Ubuntu 共用 `ngspice CLI` 多速率事件驱动 + `.ic` 状态接力，固件 PWM/门控负载反向改变下一区间供电波形 |
| C99 固件架构 | 主机剧场与板端 `main.cpp` 存在入口分叉（`occupied=true` 静态硬编码） | 主机与 ESP32 100% 共用可实例化节点状态机 + `care_occupancy_governor` 三态租约与失联安全退化 |
| 原生 CAD 生成 | 依托既有 17 文件快照变换与精调 `BOARD_GEOMETRY` 锚点 | Native-First 十步建图 + 六步宏块布局、通道容量预筛、动态 `0.1 mil` 预补偿 FreeRouting 与跨层 GND 零浮铜门禁 |
| 跨域审计与 ECO | `SBH-001..010`（正反例经手工字典注入），无自动换芯改板 | 原生 `.epcb2` 端到端故障变异评分 + `SBH-011` 外设供电域检查 + `MorphECO`（`SHT30 -> HDC1080` 四层等价证明 & DFM 自愈） |
| 声学与虚拟验证 | `C255327` 有源蜂鸣器与 `requires_ac_pwm` 跨模块语义分裂 | 按虚拟验证确定性最优原则显式拆分 `ActiveBuzzer`（直流节拍门控，消除 `LEDC_TIMER_0` 串扰）与 `PassiveTransducer`（独立定时器交流驱动），纳入 MorphECO 虚拟验证闭环 |
| 工作台与证据链 | `Workbench v4` 单向离线快照评审器 | `Workbench v5` 同前端双底座（单文件无私钥 Merkle 双生包 + `127.0.0.1` 实时计算 Studio）与四级证据来源徽章 |

---

## 2. 六大 `1 + 1 > 2` 咬合技术支柱

1. **P1 照护需求契约与 `TypedModuleBlock` 强类型模块库**：16 个自包含功能块同时绑定 `ElectricalContract`（拆分 `ConnectorContract` 与 `ExternalLoadContract`）、`ResourceContract`（GPIO、ADC1、RTC、LEDC Timer）、`SchematicMotif`、`PlacementMacro`、`PhysicalModel`、`FirmwareBinding`、`BehaviorContract` 与 `EvidenceBinding`。
2. **P2 Z3/MaxSMT 参数化多板综合与三档透明报价**：同一综合入口生成 T1–T4 及盲测拓扑；冻结三档报价定义——`bom_unit_rmb = B(1)`、`pcba_batch10_unit_rmb = C(10)/10`（未指定批量时的默认预算约束，T1 目标 `<= ¥160`）、`pcba_first_article_rmb = C(1)`。
3. **P3 `.epcb2` 物理电路反向提取与 `ngspice CLI ↔ 共享 C99` 双向联合仿真**：跨平台统一 `ngspice CLI` 单后端；通过连续求解资格对照（`3V3` 关键点绝对误差 `<= 2 mV`、电荷积分相对误差 `<= 1%`、CT 采样时间偏差 `<= 25 µs`）保障 `.ic` 分段状态接力的物理连续性。
4. **P4 嘉立创EDA 4.1.126 Native-First 十步建图与六步宏块布局引擎**：离线 `lceda-std.elib` 预核验 + 自建隔离可见 CLI 会话（`origin=cli` 单写者）原生创建 `.eprj3`、实例化 C 编号器件、读取真实引脚热点连线、`pcb_Document.importChanges` 四层对账、宏块通道容量预筛、动态 `0.1 mil` 预补偿 FreeRouting、双面覆铜与跨层 GND 连通图零浮铜门禁。
5. **P5 原生变异 `SBH-001..011` 与四层契约等价 `MorphECO`**：端到端 `.epcb2` 变异检出率门禁；`SHT30 (C77361) -> HDC1080 (C82227)` 异构换芯（`lockedDelta == 0` + 结构/电气/接口/行为四层等价证明 + `74%–76% RH` 临界区最小可复现分歧反例披露）+ `XH 2.50mm` 节距校准与有源/无源蜂鸣器契约自愈。
6. **P6 Workbench v5 同前端双底座与无私钥 Merkle 证据图**：零外部发布私钥，区分 `design_root` 与 `evidence_root`，保证同冻结输入双次构建 HTML SHA-256 逐字节一致；标注 `NATIVE_CAD_VERIFIED / LOCAL_STUDIO_COMPUTED / ARCHIVED_REPLAY / BENCH_MEASURED` 四类来源徽章，支持离线单文件回放与 `127.0.0.1` Studio 现场重算。

---

## 3. 三大标志性反事实物理实验

1. **实验一（跨域物理排错）**：板级将 `EOLR` 下拉电阻 `R22` 从 `22 kΩ` 误装为 `10 kΩ` -> `.epcb2` 提取网表使 `ngspice` 开路电压从 `2.269 V` 跌至 `1.650 V` -> 落入 C99 固件正常布防阈值（`< 1.80 V`）掩盖拉绳断线 -> 门禁捕获反例自动拒止。
2. **实验二（双向时空耦合）**：① `VBUS` 掉电经真实分压触发 C99 启动 `120‰` 导引灯与外设门控，动态负载反作用于下一区间 `ngspice` 放电轨迹；② `CT` 过载从 `20 ms` 切换为 `40 ms` 双窗重采挤占 `EOLR` 三帧紧急确认延迟，驱动非阻塞周期调度优化。
3. **实验三（全栈自动改板）**：`SHT30` 缺货触发 `MorphECO` 自动切换 `HDC1080`（或有源/无源蜂鸣器契约切换与 `XH 2.50mm` 封装校准），完成局部原理图/PCB 保锁重布线、固件驱动热切换与行为等价/临界反例证明。

---

## 4. `M0 → M5` 演进路线图与 `G01–G12` 发布硬门禁

1. **`M0`（真相校准、虚拟验证契约对齐与工具链资格预研）**：冻结保护 `2.0 R6` 14 门回归；构建 `v3` 基础契约、原生 `.epcb2` 变异 `SBH-001..011`、有源蜂鸣器直流节拍契约与 `LEDC` 定时器资源隔离、`care_occupancy_governor` 三态占用租约与可实例化 C99 核心、`NGSPICE-Q1` 状态接力资格实验、嘉立创EDA `CAD-Q1/Q2` 原生从零建图与新料实例化资格实验、测试集重复计算瘦身。
2. **`M1`（统一需求契约、`TypedModuleBlock` 16 模块库与 Z3/MaxSMT 多板综合）**：打通中文需求到 `T1–T4` 及陌生组合的统一多板综合、三档透明报价、不可行反例核与同源多拓扑 ESP32/Host 固件编译验证。
3. **`M2`（`.epcb2` 物理电路反向提取与 `ngspice CLI ↔ C99` 多速率双向联合仿真）**：跑通三大核心物理域提取、双向动态负载反馈、`R22` 误装与 `CT/EOLR` 并发时序反例实验。
4. **`M3`（Native-First 十步建图、六步宏块布局与新拓扑原生 CAD 闭环）**：将 `T1/T2/T4` 新拓扑真正落盘为嘉立创EDA 原生零 DRC、零飞线、零浮铜工程并通过 M2 物理联合仿真。
5. **`M4`（`MorphECO` 异构换芯、DFM 自愈与 CeGIS 反例驱动修复）**：完成 `SHT30 -> HDC1080`、`XH 2.50mm` 与有源/无源声学换型全栈闭环及四层行为等价证明。
6. **`M5`（`Workbench v5` 双底座、`G01–G12` 参数化门禁、多厂商陌生需求终测与赛事交付收官）**：完成单文件离线 Merkle 双生包、`127.0.0.1` Studio 实时实验台、多模型端到端盲测及赛事提案/正式工程晋升门禁。
