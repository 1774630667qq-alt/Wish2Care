# Wish2Care 工作流详解（研发双轨闭环 + 运行时角色流转）

本项目采用**两层解耦工作流**：
1. **仓库研发治理层**：固定由 **Gemini 4（Antigravity）负责阶段架构规划与独立实机审核**，**GPT（Codex）负责全部工程代码与 EDA 自动化实现**，双方通过 `docs/handoffs/NNN-*.md` 形成「规划 → 实现 → 审核与下一轮规划」闭环；
2. **软件运行时执行层**：Wish2Care 作为参赛 AI Agent，内部划分为权限受限的专业子角色，底层兼容十余家主流大模型厂商并受确定性规则引擎（Guard）硬约束。

---

## 一、 仓库研发治理工作流（Gemini 4 规划+审核 ↔ GPT 工程实现）

```text
[Gemini 4 阶段规划] ──► 探明离线库/API边界、定义模块契约与量化验收断言 (写入 NNN 规划单)
        │
        ▼
[GPT (Codex) 工程实现] ──► 编写代码/脚本/EDA自动构建 ──► 自测留存 JSON+SHA256+PNG ──► Git Commit
        │
        ▼  写入 docs/handoffs/(NNN+1)-*.md (状态: review)
[Gemini 4 独立审核与再规划] ──► PS 5.1/Python 复跑 + Datasheet核对 + 原理图/PCB PNG视觉审查
        │
        ├──► 发现 P0 阻塞缺陷 / 证据失真 / 越界风险
        │         └──► 出具交接单 NNN+2 (状态: changes_requested，列出文件行号与修复标准，退回 GPT 返工)
        │
        └──► 审核通过（非阻塞优化项并入下阶段；关键节点含用户拍板）
                  └──► 出具交接单 NNN+2 (状态: accepted，签发下一阶段完整施工规划移交 GPT)
```

### Gemini 4 每阶段必做的「五维独立审核清单」

1. **跨环境可复现性审查**：在本机默认 `Windows PowerShell 5.1` 与标准 Python 环境下验证命令可运行性、UTF-8 编码完整性、嘉立创EDA绝对路径（`E:\lceda-pro\lceda-pro.exe` 4.1.126，防 PATH 旧版污染）及 `git status` 干净度。
2. **器件与数据手册审查（Datasheet Gate）**：逐颗核查 `wish2care/catalog.py` 与 BOM 中的立创商城 `lcsc_id`（C 编号）、封装焊盘、引脚定义、额定电压/电流余量及嘉立创 SMT 基础库/扩展库分类，杜绝模糊搜索型号偏移。
3. **原理图与 PCB 多模态视觉审查（Visual Gate）**：审查 `eda_adapter` 导出的原理图 PNG 与 PCB PNG（连通可读性、接口边缘摆放、丝印避让焊盘、电源走线宽度、`60x40mm` 等锁定区域零漂移）。
4. **确定性护栏与安全审查（Safety & DRC Gate）**：核验高危执行器阻断、增量改版 `revision_of` 锁定约束校验、非空工程 ERC/DRC 正负例真实性、Bridge 本地端口抗跨站安全性，以及零密钥/零隐私泄露。
5. **赛事完备性审查（Competition Gate）**：核对连续真实 Commit 记录、`#嘉立创EDA AI生态热身赛` 话题标签、至少 3 个端到端可复现测试案例、中文目标验收表（确保 ≥80% AI 核验达成率）及多厂商大模型实测运行日志。

---

## 二、 Wish2Care 软件运行时角色流转与权限契约

| 运行时角色 | 默认基准模型族（可配置切换多厂商） | 工作范围 | 硬性禁止事项 |
|---|---|---|---|
| `requirement_agent` | GPT / OpenAI-Compatible | 解析自然语言照护愿望、追问缺失约束、生成 `Wish DSL` | 不直接调用或写入 EDA |
| `architecture_agent` | GPT / OpenAI-Compatible | 系统电源树、传感器接口分配与候选模块规划 | 不绕过预算、隐私与安全规则 |
| `datasheet_reviewer` | Gemini 4 / 多模态长上下文模型 | 数据手册提取、LCSC 编号、封装与电气极限参数复核 | **禁写 EDA**（`can_write_eda: false`） |
| `pcb_visual_reviewer` | Gemini 4 / 多模态视觉模型 | 原理图/PCB 渲染图与演示画面视觉审查 | **禁写 EDA**（`can_write_eda: false`） |
| `eda_agent` | GPT / Tool-Use 兼容模型 | 在计划获批后调用 `eda_adapter` 生成或增量更新工程 | **必须通过确定性 `guard`** |
| `release_agent` | GPT / OpenAI-Compatible | 生成中文验收表、工程变更摘要、复现命令说明 | 不篡改底层工程与 DRC 原始结果 |
| `guard` | 确定性 Python 代码 + 嘉立创EDA内核 | 预算、电压/功耗、锁定约束 Diff、ERC/DRC、高危动作拦截 | **最高否决权，不可被模型覆盖** |

### 运行时闭环步骤

1. `requirement_agent` 接收用户愿望，归一化为结构化 `Wish DSL`。
2. `guard` 执行首轮静态检查（Schema、预算、禁摄像头隐私约束、高危执行器拦截、增量 `revision_of` 锁定约束比对）。
3. `architecture_agent` 基于精确器件目录生成供电、引脚分配与本地离线照护工作流。
4. `datasheet_reviewer` 复核关键器件参数、封装与耐压余量，输出结构化审查记录。
5. 用户确认规划方案、预算与锁定约束。
6. `eda_agent` 通过受控 `eda_adapter`（含文档就绪屏障与 `CommandGroup` 事务保护）创建或增量更新嘉立创EDA工程。
7. `guard` 调用嘉立创EDA执行真实非空 ERC/DRC、导出 BOM/网表/制造文件与 PNG 图像，并校验非改动锁定区零破坏。
8. `pcb_visual_reviewer` 审查导出的原理图与 PCB 图像，给出版图可读性与可制造性审查意见。
9. `release_agent` 归档工程产物、模型运行记录（厂商、模型及版本、命令、耗时、摘要）与验收报告。

任何一步失败均立即退回对应环节或触发事务回滚，严禁通过改写提示词或自然语言总结“掩盖”失败的规则检查。

---

## 三、 模型路由与本机外部工具链环境变量约定

仓库内严禁保存任何 API Key。运行时模型与网关通过本机环境变量注入（兼容 OpenAI-Compatible 多厂商网关以支持十余家模型统一评测）；同时 **Wish2Care 2.0 引入的外部工业工具链与虚拟环境在本机必须严格落盘于 `D:` 或 `E:` 盘（默认 `D:\Wish2Care_Toolchains`），严禁挤占 `C:` 盘空间**：

```text
WISH2CARE_GPT_MODEL=gpt-4.1
WISH2CARE_GEMINI_MODEL=gemini-4
WISH2CARE_OPENAI_BASE_URL=          # 可选：指向 OpenAI-Compatible 统一网关或指定厂商端点
WISH2CARE_OPENAI_API_KEY=           # 仅存于本机环境变量，严禁入库
WISH2CARE_GEMINI_API_KEY=           # 仅存于本机环境变量，严禁入库
WISH2CARE_ENABLE_NETWORK_MODE=0     # 默认关闭联网调用（fail closed），实测模型时显式置为 1

# Wish2Care 2.0 外部工业工具链非 C 盘落盘约定（Windows 本机默认锚定 D:\Wish2Care_Toolchains）
WISH2CARE_TOOLCHAIN_ROOT=D:\Wish2Care_Toolchains
PLATFORMIO_CORE_DIR=D:\Wish2Care_Toolchains\platformio
PIP_CACHE_DIR=D:\Wish2Care_Toolchains\pip-cache
```

