# 035 终局收敛与主仓回迁实施蓝图：R6 14/14 门禁闭环与 CI 交付规范

- 文档编号：`035`
- 阶段名称：CareMesh Pro v2.0 终局口径收敛、原理图零告警修复、主仓受控回迁与远端 CI 闭环（`R5 -> R6`）
- 交接类型：`stage_plan_and_audit_ruling (Gemini 4 -> Codex / GPT)`
- 状态：`ready_for_implementation`
- 创建时间：`2026-12-14 11:55 Asia/Shanghai`
- 最后更新：`2026-12-14 12:08 Asia/Shanghai`
- 当前负责人：Gemini 4（全局架构规划与独立审核官）
- 下一阶段接手者/Agent：Codex / GPT（工程收敛、主仓同步、测试验证与 CI 闭环）
- 关联基线：
  - Git 主仓起点：`E:\Wish2Care`（`HEAD = main@560f4180cfdd6c9bcf8c5e57befb8799206c0b4c`，当前工作区含未提交的 `R2` 中间态及已更新的 `034/035` 文档）
  - 已核验隔离基线：`D:\Wish2Care_Toolchains\tmp\wish2care-034-resume-6b1e\r3-text-zgc8d5cy\R5-FULL-2\checkout`（`R/readback.json` SHA-256: `c11abe92416f518d6d4f49d507b20881af0b3cace6e99e85be0e53b1cb4bc7f4`）
  - 独立审核取证：`artifacts/eda_boundary_probe/035-gemini-audit-of-034/audit-evidence.json`
  - 依据文档：[033 重构蓝图](033-gemini-holistic-architecture-and-industrial-aesthetics-refactoring-plan.md)、[034 R5 实测交接与 §8 裁决](034-cleanroom-architecture-and-industrial-aesthetics-review.md)

---

## 1. 本阶段定位与唯一目标

经对 `034`（`R5-FULL-2`）的独立实证取证与多模态审计，三块双面 PCB 的 `6.000 mil` 原生严格 DRC（`0` 报错、`0` 飞线、异网铺铜净距 `>= 6.037 mil`）、`403/403` 跨图网表对齐、`40/40` GPIO 契约、C99 固件与主机五幕 `CRC-16-CCITT` 仿真、`ngspice 47` 模拟验证、`SBH-001..010` 零违规及离线双视口工作台核心架构均已实质性建好。

剩余 **8 项未过门禁（`RG-02, 03, 04, 05, 06, 07, 11, 14`）** 的根因已全部查明，可分为三类：
1. **真实待修工程项（2 项）**：九页原理图原生 `sch_Drc(strict=true)` 仍存 **53 条 `ATTRMATCHCODE` 属性匹配告警** 及少量网络标签/长标题视觉碰撞（`RG-04`）；`CareCore-Hub` 断电照明仍保留旧 `PIN_BAT_ADC` 电压传参（`RG-11`，此前等待策略授权）。
2. **物理事实与旧字面门禁冲突（4 项，本单正式签发架构裁决予以对齐）**：`XH` 连接器在 `lceda-std.elib` 实为扩展库（`RG-03`）、封装自身原点偏移与 `ESP32-WROOM-32U`（`18.0×19.2 mm` IPEX 本体）几何及显式 RF `KEEPOUT` 图元/路由脚本等价（`RG-05`）、面板 `200×300 mm` 母材框承载 `85×60 mm` `Layer 3` 成品轮廓以避开夹具禁印区（`RG-06`）、板边过悬接插件 `J1/J5` 手册配合唇边超出 `GKO` 及渲染分辨率/R6 回执绑定（`RG-07`）。
3. **隔离镜像与主仓分裂（2 项）**：`R5-FULL-2` 位于无 `.git`、无只读 `care_node_mini` 历史夹具的 `D:` 临时目录，导致 `git status` 退出 `128`（`RG-02`）及 4 条依赖 `care_node_mini` 的历史回归失败（`RG-14`）。

**本阶段（`035 -> 036`）唯一交付目标**：
在不修改封存目录 `R5-FULL-2` 原字节的前提下，派生全新 `R6` 工作副本完成下列 **C1–C6** 六项收敛，将验证全绿的 `R6` 工程按保护白名单完整同步回 `E:\Wish2Care` 主仓，在真实 Git 工作树下跑通 **`tools/verify_release_closure.py` 14/14 全部 PASS** 与 **`pytest` 100% 全绿（0 failed, 0 errors）**，完成规范 Git 提交、推送 `origin/main` 并确认远端 GitHub Actions CI 全绿，最后提交 `docs/handoffs/036-r6-final-convergence-and-ci-closure-review.md`。

---

## 2. 红线边界与封存保护要求

1. **封存证据只读**：严禁在 `D:\Wish2Care_Toolchains\tmp\wish2care-034-resume-6b1e\r3-text-zgc8d5cy\R5-FULL-2` 原地修改或写入任何文件，确保 `034 §3` 的 23 项历史 SHA-256 永久可复核。请先从 `R5-FULL-2\checkout` 拷贝至全新 `D:\Wish2Care_Toolchains\tmp\...` 下的 `R6` 工作目录开展修改。
2. **C 盘零污染红线**：所有 Python 虚拟环境、PlatformIO 核心/编译缓存（`PLATFORMIO_CORE_DIR`、`--build-dir`）、`pytest` 缓存与浏览器临时目录必须 `100%` 位于 `D:\Wish2Care_Toolchains\` 下，保持 `%USERPROFILE%\.platformio` 不存在、仓内无 `.pio`。
3. **嘉立创EDA 会话边界**：
   - 严禁附着、劫持或关闭任何 `origin == "user"` 的用户会话。
   - 对于 `034` 阶段遗留的 CLI 自建可见会话 `acb109f9-d06b-45c7-91ad-78060c8a4380`（`origin: "cli"`）：本轮允许在 `R6` 原生验证完成后将其受控关闭（或使用全新自建 CLI 会话执行 `R6` 原生检查与导出后将全部 `origin == "cli"` 会话受控关闭），以生成新鲜的会话清理回执满足 `RG-02` 零泄漏要求。
4. **只读保护资产**：`E:\Wish2Care` 中的 `designs/care_node_mini/`、`firmware/care_node_mini/`、`designs/staging/care_node_mini_e2e/` 严禁修改；正式发布目录 `designs/care_mesh_pro/` 未获人类显式放行前严禁创建或晋升（本轮全部 v2.0 CAD 产物仍保持在 `designs/staging/care_mesh_pro_v2/`）。

---

## 3. 执行策略、行为纠偏与多子代理并发编排规范（必读提示词级约束）

为确保本轮一次合龙闭环，接手执行的 Codex / GPT Agent 必须严格贯彻以下三条执行准则：

### 3.1 纠偏“过度字面教条”：物理安全刚性，非安全字面冲突授权自适应对齐
- **严格区分两类边界**：
  1. **不可妥协的物理与安全硬不变量**：`403/403` 跨图网表端点与 `40/40` GPIO 零偏差、嘉立创EDA 原生严格 `sch_Drc` 与 `pcb_Drc` 零错误/零警告/零活动飞线、`1oz` 激活铜间距 `>= 6.0 mil`、`SBH-001..010` 零违规、禁伪造/硬编码假数据、C 盘零污染、禁触碰 `origin == "user"` 会话、只读保护 `care_node_mini` 历史资产。
  2. **明确授权自主对齐的字面/工具表征细节（禁止机械自锁）**：当 `lceda-std.elib` 真实器件库元数据、器件手册外形、编译器时间戳头、原生导出固定说明文件或脚本路径/分区框边距等**客观物理与工具事实**，与旧阶段估算值、旧正则匹配或旧门禁字面写法发生非安全性摩擦时，**明确授权你直接按经实测验证的物理事实同步更新校验器、适配器与测试断言，并在 `036` 中附实测证据与 SHA-256 说明依据**。
- **反卡死指令**：严禁在电气拓扑完全正确的情况下，仅因“不敢改动旧校验字面表达式”而任由门禁保持 `FAIL` 并停摆交回半成品；只有在出现必须更改真实硬件电路拓扑或增减 BOM 物理器件且超出本单授权的实质电气矛盾时，才允许请求人工裁决。

### 3.2 纠偏“沙盒孤岛综合征”：单层 D 盘跳板预验，强制合回 E 盘主仓与 CI 收官
- **禁止多层套娃沙盒**：在 `D:\Wish2Care_Toolchains\tmp\` 下仅建立**单一、扁平、命名清晰的 `R6` 隔离工作目录**完成修改与原生预验（保留 `R5-FULL-2` 只读不动即可，严禁在 `D:` 盘层层套嵌 4–5 套冗余镜像目录消耗时间与磁盘）。
- **禁止成果滞留沙盒（Mandatory Mainline Closure）**：`D:` 盘隔离目录只是施工跳板，**绝不是交付终点**。一旦 `R6` 预验达标，**必须在本轮内**按 `C6` 保护白名单将成果完整回迁同步至 `E:\Wish2Care` 主工作树，在真实 Git 仓库内跑通 `14/14 PASS` 与全量 `pytest` 全绿，并完成规范 `git commit`、`git push origin main` 及远端 GitHub Actions CI 绿灯验证。**凡成果仅留在 `D:` 盘而未落入 `E:\Wish2Care` 主仓并推绿远端 CI 的，一律判定为交付未完成**。

### 3.3 积极创建子代理并行推进与并发水位硬约束（常规 `< 24`，硬上限 `<= 32`）
- **积极启用多子代理分治**：严禁单代理串行慢跑。你应当**积极创建职责清晰的子代理（Subagents）**并行拆解独立任务流，例如：
  - **Wave 1（并发调研与离线代码/版面计算）**：并行派发子代理分别处理 ① 20 个 SKU 在 `lceda-std.elib` 中的 `ATTRMATCHCODE` 零告警属性模板提取；② 9 页 `.esch2` 的 LED `NetPort` 清理、网络标签避让与分区/标题框几何精算；③ `catalog.py` / `smt_optimizer.py` / `pareto.py` 扩展库口径统一（`C2`）；④ `care_ups_blackout_with_ambient` C99 安全退化固件与主机单测（`C4`）；⑤ `freerouting_pipeline.py` `0.1 mil` 预补偿代码化与 `pcb_layout_engine.py` 锚点/RF `KEEPOUT` 坐标构建（`C3`）；⑥ `Workbench v4` 幅频/相频双子图及 UI 精修与 `README.md` / 硬件手册草拟（`C5`）。
  - **Wave 2（原生会话单写执行 + 并发离线复核）**：汇总 Wave 1 产物后，由**唯一专属会话持有者**串行驱动嘉立创EDA CLI 会话完成 9 页 `sch_Drc`、3 板 `pcb_Drc`、面板核验与高清制造包重导；随后立即并发拉起多个只读复核子代理并行核验 Gerber `GTO/GKO`、BOM 四方一致性、PlatformIO 三板编译、无头 Chromium 双视口交互与 SHA-256 绑定。
  - **Wave 3（主仓同步、全量回归与 CI 闭环）**：主控串行同步回 `E:\Wish2Care`，并发执行文档链接/密钥卫生审计与 `14/14` 门禁实跑，最后串行完成 Git 提交、推送与远端 CI 核验。
- **并发度硬性上限（Concurrency Governance）**：
  - 任意时刻同时运行的活动子代理数量 **常规应控制在 `24` 个以下（`< 24`），绝对峰值硬上限不得超过 `32` 个（`<= 32`）**。
  - 当待并行子任务超过 `20–24` 项时，必须采用**分波次队列（Wave Batching）**回收一批再启动下一批。
- **共享资源“多读单写”防冲突铁律**：对于同一个嘉立创EDA CLI 会话（`invoke --session <SID>`）的焦点切换/保存/导出操作，以及对同一份目标文件的最终落盘与 `E:\Wish2Care` Git 索引操作，必须**单写者串行化**，杜绝多子代理并发抢占窗口焦点或覆盖写。

---

## 4. 六大收敛任务与正式架构裁决（C1–C6）

### C1：九页原理图零告警修复、版面消碰与 R6 原生重导（关闭 `RG-04`）

1. **彻底消除 53 条 `ATTRMATCHCODE` 原生告警（禁止屏蔽规则或豁免 `sch_Drc`）**：
   - 根因定位：`R5` 中 20 个 SKU 的器件实例改写了 `Name`（如 `BZ1` 写成 `"2700Hz"`、电阻写成 `"15kΩ"`）或触发 `lceda-std.elib` 嵌入 `DEVICE` 模板的 `Name / Value / Manufacturer Part` 一致性校验（`different_Name` 31 处、`Value / empty_both_Value` 20 处、`Manufacturer Part` 2 处）。
   - 修复规范：以 `lceda-std.elib` 对应 `Supplier Part`（`Cxxxxx`）嵌入 `DEVICE` 的原始标准属性为准，在生成/回写脚本（`eda_adapter/native_schematic.py` / `sch_multipage.py`）中对齐实例 `Name`、`Value` 与 `Manufacturer Part`（若某内置器件模板要求 `Value` 与 `Manufacturer Part` 或标准阻容值一致，先在自建 CLI 会话中以单页 `sch_Drc(strict=true)` 实测确认零告警属性组合，再批量应用至全部 138 颗实例）。需要展示的工程辅助注释可放入不触发 `ATTRMATCHCODE` 的非受检文本或分区副标题，不得篡改受检器件码字段。
2. **清理视觉碰撞与图框长标题裁切**：
   - **移除冗余 LED 阳极 `NetPort` 短桩**：在同页已用实线 `WIRE` 直连的 `330Ω -> LED` 支路（`Hub P4 LED1/LED2`、`Wet P1 LED1`、`Pager P3 LED1..LED4`）上，删除多余向上伸出的 `*_ANODE` `NetPort` 图元，并隐藏或平移与 LED 符号重叠的蓝色网络名标签。
   - **竖向导线网络标签避让**：消除竖向导线上旋转 90° 的自动蓝色网络名（如 `VBUS_SENSE_ADC`、`LOCAL_ACK_BTN` 等）与导线节点/器件引脚的文字压线。
   - **分区框与图框标题栏精修**：微调子电路分区框边距与跨组走线使 `verify_schematic_geometry.py / audit_schematics()` 达到 **0 间距冲突**；缩短或调整 `Hub P3`、`Wet P2`、`Pager P3` 在右下角标题栏 `图页` 单元格内的显示字号/短标题，确保文字上下边缘与表格线留有清晰留白、零裁切。
3. **网表不变量与原生验证**：
   - 修复后在嘉立创EDA 自建会话中逐页执行严格 `sch_Drc`，确认 **9/9 页 `strict=true` 且告警数为 `0`**。
   - 复核三板原理图与 `PCB1..3.epcb2` 网表端点仍为 **`188 / 87 / 128`（共 `403/403`，`delta == {}`）**，重导 9 张 `>= 2400 px` 独立原生 PNG。

### C2：采纳真实立创库扩展件分类并统一 BOM / 换料费口径（关闭 `RG-03`）

1. **正式架构裁决（`RULING-01`）**：经核实 `lceda-std.elib` 与立创商城物料属性，`C146125`（`XH-2P`）、`C146126`（`XH-3P`）、`C146127`（`XH-4P`）共 15 颗接插件确属 **Extended Part（扩展库）**。工程门禁必须服从真实物理库数据，禁止伪造物料等级。
2. **代码与门禁同步修改**：
   - 删除 `wish2care/catalog.py:231-236` 将 `conn_xh_2p / conn_xh_3p / conn_xh_4p` 强行改写为 `"Basic Part"` 的旧覆盖循环，保留 `_V2_PARTS`（`185-187` 行）的 `"Extended Part"` 真实定义；同时核清原生快照中 2 项未填分类记录，使 `138/138` 颗位号的库分类全部明确可查。
   - 同步更新 `wish2care/smt_optimizer.py`、`wish2care/pareto.py` 及相关单测中的扩展库换料费计数，确保成本模型与真实分类同源一致。
   - 将 `tools/verify_release_closure.py`（`unified()` / `RG-03`）中的基础库比例阈值正式更新为 **`basic / 138 >= 0.77`（`>= 107 / 138` 颗真实 Basic Part）且三板合并唯一扩展库 SKU 数 `<= 9`**，同时保持 `counts == [65, 29, 44]`、`validate_ir() == []`、`shared_source == True` 与 `audit_bom()["ok"] == True`。
   - 在 `docs/care-mesh-pro-hardware-manual.md` 中如实补充 `XH` 标称 `2.50 mm` 与封装 `2.54 mm` 焊盘节距的打样装配核对说明。

### C3：PCB 几何契约对齐、显式 RF `KEEPOUT`、面板母材语义与高清制造包（关闭 `RG-05, RG-06, RG-07`）

1. **PCB 布局锚点、`32U` 尺寸、显式 RF `KEEPOUT` 与路由链重放（`RG-05` / `RULING-03`）**：
   - **封装零轴与 `32U` 几何核准**：在 `wish2care/catalog.py` 中补充 `_PART_BODY_MM["C328062"] = (18.0, 19.2)`（对应 `ESP32-WROOM-32U` IPEX 外接天线模组本体尺寸）；在 `eda_adapter/pcb_layout_engine.py` 的 `BOARD_GEOMETRY` 中将 `anchors` 更新为经 `R5` 原生验证通过的实际封装原点坐标与朝外旋转角（同时保留外向朝边、零焊盘重叠、IC 供电焊盘去耦间距 `<= 3.5 mm`、`4 × Ø3.2 mm` M3 孔、`active_spacing_mil >= 6.0` 等硬几何断言）。
   - **补入显式 RF / IPEX 净空区 `KEEPOUT` 图元**：在 `PCB1.epcb2`、`PCB2.epcb2`、`PCB3.epcb2` 顶边模组 `U3/U2` 的 IPEX 同轴座及射频出线侧（避开模组自身 39 个焊盘包络）写入真实双面 `KEEPOUT` 禁布区记录，同步更新 `BOARD_GEOMETRY[board]["rf_keepout"]` 使其与 `declared_rf` 精确一致（`rf_matches == True`，`rf_intrusion == []`），并在原生会话复验三板 `pcb_Drc(strict=true) == True`、`ratlines == 0`、六面异网铺铜最小净距 `>= 6.0 mil`。
   - **路由预补偿变换代码化**：将 `rg05-chain.json` 中使用的确定性 `0.1 mil` 网格预补偿与 DSN 规则注入链收编进 `eda_adapter/freerouting_pipeline.py`（如 `prepare_compensated_dsn()`），使 `verify_release_closure.py:routing()` 可直接由代码确定性重放校验 `export.dsn -> compensated.dsn` 与 `result.ses / router.log`（`0 unrouted, 0 violations`）的加密绑定。
2. **面板母材 `CANVAS` 与 `Layer 3` 成品轮廓裁决（`RG-06` / `RULING-04`）**：
   - 正式核准 `CareCore-Overlay.epan2` 采用 **`CANVAS = 200mm × 300mm` 母材画布 + `Layer 3 (BOARD_LAYER) = 85.0 × 60.0 mm` 闭合激光裁切成品轮廓** 的嘉立创面板标准结构（确保成品区 `100%` 避开母材四角夹具禁印区）。
   - 更新 `tools/eda_boundary/release_assets.py` 的 `panel_report()`：校验 `CANVAS` 足以容纳成品且禁印区零侵入、`Layer 3` 成品外框尺寸精确等于 `85.0 × 60.0 mm`（`±0.05 mm`）、与 `PCB1.epcb2` 的 `4 × M3` 孔及 `SW1 / LED1 / LED2 / BZ1` 锚点同心误差 `<= 0.10 mm`、覆盖 `[1, 2, 3, 4, 7]` 五层且图元数 `>= 25`、无 `\r`，并绑定 `R6` 原生标签焦点与导出回执。
3. **探边接插件丝印边界与高清原生渲染图（`RG-07` / `RULING-05`）**：
   - 在丝印越界检查中，正式允许板边过悬接插件 **`J1`（`C167321` USB-C 母座）** 与 **`J5`（`C128989` `PJ-327F-5A` 3.5 mm 插座）** 的标准封装配合唇边轮廓线段按器件手册机械过悬方向超出 `GKO` `<= 2.0 mm`；其余全部板内器件丝印、位号、引脚标注及铭牌文字维持 **`0` 越界** 硬约束。
   - 重新从嘉立创EDA 原生导出高分辨率渲染图：三张 `*-pcb.png` 与 `panel.png` 长边均须 **`>= 1600 px`**（九张原理图 PNG 长边维持 **`>= 2400 px`**），同步重导与最新 `.epcb2` SHA-256 绑定的 `*-gerber.zip`、`*-bom.csv`、`*-pick-and-place.csv`。
4. **升级原生回执读取器至 `R6`**：
   - 新增或通用化原生回执校验模块（如 `tools/eda_boundary/native_r6_review.py` 或支持 `R6` 零告警契约的 `native_capture_review.py`，保留 `R2/R5` 历史单测专用读取器不破坏），使 `release_assets.py`、`verify_isolated_staging.py` 与 `verify_release_closure.py` 的 `RG-04 / 05 / 06 / 07 / 12` 全部指向 `R6` 同版加密绑定回执，要求 `pcb_findings == 0` 且 `schematic_findings == 0`。

### C4：`CareCore-Hub` 断电应急照明安全退化接口与声学边界披露（关闭 `RG-11`）

1. **正式架构裁决（`RULING-06`）**：`CareCore-Hub` 板载无环境光传感器（`ALS`），严禁将 `PIN_BAT_ADC` 电池电压伪装成 `lux` 传入照度判断，必须采用显式“照度未知 -> 安全退化低亮导引”契约。
2. **C99 固件与模板同步实现**：
   - 在 `firmware/care_mesh_pro/common/care_ups_blackout.h/.c` 及 `wish2care/firmware_templates/care_ups_blackout.h/.c` 中新增：
     `care_ups_state_t care_ups_blackout_with_ambient(bool vbus_present, bool ambient_known, float ambient_lux);`
     - 当 `!vbus_present && !ambient_known` 时，进入断电安全退化导引态：`emergency_light = true`、`duty_permille = 120U`、`peripherals_shed = true`（并在状态结构体中记录 `ambient_known = false`）。
     - 保留原 `care_ups_blackout(bool vbus_present, float lux)` 作为调用 `care_ups_blackout_with_ambient(vbus_present, true, lux)` 的兼容包装函数，不破坏既有单测。
   - 修改 `firmware/care_mesh_pro/carecore_hub/src/main.cpp` 及对应生成模板：移除将 `bat_mv / 1000.0f` 传入 `care_ups_blackout` 的代码，改为调用 `care_ups_blackout_with_ambient(vbus_mv >= 4350U, false, -1.0f)`。
   - 更新 `sim_fleet_runner.c`、`tests/c99_host_test_main.c` 与 `tools/verify_release_closure.py:firmware()`（`RG-11`）：同时验证已知照度（`< 8 lux` 开启 / `>= 8 lux` 关闭）与 `CareCore-Hub` 无照度传感器安全退化分支，重新执行 PlatformIO 三板编译（`0` 警告）并更新 `platformio-rebuild.json` 二进制 SHA-256 绑定。
3. **蜂鸣器 `C255327` 客观边界说明**：保持现有 BOM 与 PCB 封装不变，在 `docs/care-mesh-pro-hardware-manual.md` 中客观注明 `C255327`（`GSD9605YB-3V2800`）器件声学驱动特性与固件断续节拍/PWM 调制边界，不宣称未经实测的声压分贝或无源双频实测指标。

### C5：Workbench v4 四项视觉收尾与门面文档同版刷新（完善 `RG-12, RG-13`）

1. **补齐 `034 T16` 自报的四项工作台版式细节**：
   - 在 `wish2care/workbench_view.py` / `workbench.py` 中：（a）将 `CT` 波特图拆分为上下独立对齐的 **幅频（dB）+ 相频（deg）** 双子图；（b）优化页眉工程标识栏与 `R6` 原生状态徽章布局；（c）固定示波器双游标 `Δt / ΔV` 读数条位置避免遮挡波形；（d）统一整体配色层级。
   - 重新生成绑定 `R6` 全部最新 SHA-256 的 `workbench.html`，并在离线无头 Chromium（`1440 px` 与 `520 px` 双视口）复跑全部正向交互与篡改拒绝反例。
2. **刷新 `README.md` 与硬件手册**：
   - 清除 `R5-FULL-2/checkout/README.md` 中残留的 `R2` 过时描述（如旧 `ADDR` 接 `3V3`、`native-review-r2` 路径等），更新为与 `R6` 完全一致的真实架构概览、三板/九页/面板原生高清图集引用、14 门实测状态及“数字与 CAD 孪生已验证、尚未打样刷机”的严谨工程边界声明。

### C6：主仓受控回迁、全量 528+ 回归清零、Git 提交与远端 CI 闭环（关闭 `RG-02, RG-14`）

1. **主仓回迁保护白名单（Workspace Integration Preservation Whitelist）**：
   在将 `R6` 验证通过的代码、CAD 与证据目录同步回 `E:\Wish2Care` 时，**必须严格保留以下路径不被覆盖或误删**：
   - `.git/`（Git 版本库元数据）
   - `.env.local`（本地未跟踪环境文件，保持 `.gitignore` 忽略，**严禁 `git add` 或提交**）
   - 只读历史 v1 基线与夹具：`designs/care_node_mini/`、`firmware/care_node_mini/`、`designs/staging/care_node_mini_e2e/`、`artifacts/eda_boundary_probe/023-f2-formal-promotion/`
   - 全部既有历史交接文档与历史证据目录：`docs/handoffs/001-*.md` 至 `033-*.md`、`docs/handoffs/034-cleanroom-architecture-and-industrial-aesthetics-review.md`（含 Gemini §8 审核结论）、本文件 `docs/handoffs/035-gemini-r5-final-convergence-and-workspace-integration-plan.md`、以及 `artifacts/eda_boundary_probe/035-gemini-audit-of-034/audit-evidence.json`
2. **清理 `E:\Wish2Care` 中的 `R2` 脏残留**：
   - 移除 `E:\Wish2Care\designs\staging\care_mesh_pro_v2\` 下旧命名的 `Wish2Care CareMesh-Pro Staging 032 1797005501991.eprj3`，确保 `designs/staging/care_mesh_pro_v2/` 内精确仅含 `R6` 的 **17 个受控文件**（`Wish2Care · CareMesh Pro v2.0.eprj3` + 3 `.epcb2` + 9 `.esch2` + 3 `.ecfg` + 1 `.epan2`）。
   - 用 `R6` 最新同版归档替换 `artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/`（或新建清晰命名的 `036-r6-final-convergence/` 并同步更新 `ARTIFACTS` 常量与 `RG-13` `<= 500 KB` JSON 体积卫生检查），移除 `R2` 临时 `DO_NOT_FABRICATE` 散落子目录，同时保留硬件尚未投板实测的客观边界声明。
3. **真实 Git 工作树 14/14 门禁与默认 PowerShell 5.1 复跑验证**：
   - 受控关闭全部 `origin == "cli"` 的嘉立创EDA 验证会话并记录新鲜的 `session list` 会话清理回执（确认 `origin == "cli"` 活动会话为 `0`）。
   - 在 `E:\Wish2Care` 真实 Git 工作树上（测试输出与 PlatformIO 编译目录指向 `D:\Wish2Care_Toolchains\tmp\...`）运行 `tools/verify_release_closure.py`，确认：
     - **`RG-01` 至 `RG-14` 全部 `14/14 PASS`**（退出码 `0`）；
     - **全量 `pytest` `100%` 通过**（`>= 528 passed, 0 failed, 0 errors`，含只读 `care_node_mini` 历史回归）；
     - 全仓受管文件密钥与隐私扫描 `0` 命中。
4. **分阶段清晰 Git 提交、推送与远端 GitHub Actions CI 绿灯**：
   - 按职责拆分为清晰的逻辑提交（例如：① 物料库/固件断电退化与单测；② 九页原理图零告警、三板显式 RF `KEEPOUT` 与制造包/工作台更新；③ 14 门 `R6` 校验绑定、文档刷新与 `034/035/036` 交接归档），每次提交前核验 `git status` 不含 `.env.local` 或临时缓存。
   - 推送至 `origin/main`，等待并核实远端 GitHub Actions CI workflow 运行成功（`conclusion == success`）。
   - 编写并提交 `docs/handoffs/036-r6-final-convergence-and-ci-closure-review.md`，如实记录 `R6` 各关键产物 SHA-256、14 门实测结果、Git 提交哈希与远端 CI Run ID。

---

## 5. 035 -> 036 验收核对表

- [ ] **执行纪律达标**：积极启用多子代理分波次并行加速（活动并发峰值严格满足常规 `< 24`、硬上限 `<= 32`，GUI 会话与 Git 单写无冲突），无机械字面自锁，无成果滞留 `D:` 盘孤岛。
- [ ] **C1 原理图零告警**：9 页 `.esch2` 原生 `sch_Drc(strict=true)` 全部 `0` 告警（`53 -> 0`），LED 冗余 `NetPort` 与标签碰撞/长标题裁切清零，`403/403` 端点零偏差，9 张 `>= 2400 px` PNG 重导。
- [ ] **C2 真实 BOM 口径**：`catalog.py` 移除 `XH` 虚假 Basic 覆盖，`RG-03` 按真实 `>= 77% Basic / <= 9 Extended SKUs` 与 `smt_optimizer.py` 同源闭环。
- [ ] **C3 PCB / 面板 / 高清导出**：`PCB1..3.epcb2` 补入显式 RF `KEEPOUT` 且严格 PCB DRC 仍为 `0` 报错/`0` 飞线/`>= 6.0 mil`；路由预补偿变换代码可重放；`RG-06` 校验 `Layer 3 == 85×60 mm`；`RG-07` 区分 `J1/J5` 探边配合唇边并导出 `>= 1600 px` PCB 与面板 PNG。
- [ ] **C4 断电安全退化**：`care_ups_blackout_with_ambient(..., ambient_known=false, ...)` 落地，彻底移除 `PIN_BAT_ADC` 伪照度调用，三板固件 `0` 警告复编绑定。
- [ ] **C5 工作台与文档**：`workbench.html` 完成波特图双子图拆分等四项视觉细节并通过双视口 Chromium 校验；`README.md` 彻底更新至 `R6` 口径。
- [ ] **C6 主仓与 CI 全绿**：`E:\Wish2Care` 按保护白名单完成回迁，`verify_release_closure.py` 达成 **`14/14 PASS`**，全量 `pytest` **`0 failed, 0 errors`**，工作区干净，推送 `origin/main` 后远端 GitHub Actions CI 全绿，并交付 `036` 交接单。
