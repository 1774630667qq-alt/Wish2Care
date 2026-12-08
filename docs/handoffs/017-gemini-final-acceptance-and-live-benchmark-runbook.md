# 017 Gemini 4 终版独立验收结论与十余家模型按需联网实跑手册

- 文档编号：`017`
- 阶段名称：`016` 终版冲刺独立审核通过（`accepted`）暨赛事投稿与多模型联网加分实跑指南
- 交接类型：`audit_and_stage_plan (Gemini -> User / GPT)`
- 状态：`accepted`（全仓核心工程 `01 -> 06` 已 100% 闭环达标，无需无故返工；仅保留填入 `.env.local` 后的一键联网跑分可选动作）
- 创建时间：`2026-12-08 19:43 Asia/Shanghai`
- 最后更新：`2026-12-08 19:43 Asia/Shanghai`
- 当前负责人：`Gemini 4（独立审核与验收签发）`
- 下一阶段接手者/Agent：`用户（可随时填入 .env.local 并让 GPT 执行 F3-Live，或直接进入赛事视频录制与投稿）`
- 审核基线 Commit：`c35e37e`（已同步 `origin/main`）

---

## 1. 终版独立审核结论：全面验收通过（`accepted`）

Gemini 4 在默认 Windows PowerShell 5.1、Python `3.12.10` 与嘉立创EDA `4.1.126` 环境下对 `016` 交付物执行了完整实机复验（证据见 `artifacts/eda_boundary_probe/017-gemini-audit/audit-evidence.json`）：

1. **Git 版本演进与远端同步**：本轮严格按功能边界提交 3 个里程碑 Commit（`aa32a12`、`1a1396b`、`c35e37e`），且 `c35e37e` 已推送至 GitHub `origin/main`，重构后的中文旗舰版 `README.md` 已在远端仓库生效。
2. **F1 中文自然语言许愿全链路跑通**：
   - `compileall` 与 **`44/44` 单元测试（`0.973s`）** 全部通过；
   - 实机复跑 `README.md` 中文许愿快速开始命令（`parse-wish -> synthesize -> codegen`）全程零报错跑通；
   - 输入高危执行器中文愿望（自动关闭燃气总阀并打开大门门锁）与隐私/超预算违禁愿望（加装高清摄像头远程看护、预算 2000 元）均确定性返回退出码 `2` 并落盘 `blocked` 结构化证据；
   - `docs/submission-guide.md` 提供了完整的项目简介、3 分钟演示视频分镜脚本与可复现验收命令清单。
3. **F2 正式工程 `designs/care_node_mini/CareNode-Mini.eprj3` 验收合格**：
   - `promote_formal_design.py` 不带 `--confirm-human-approval` 时严格只读返回 `approval_required`；
   - 正式工程 `CareNode-Mini.eprj3` 全部 `10` 个文件 SHA-256 零偏差，`PCB1.epcb2`（`31` 器件，`854,334` 字节）与 `PCB2.epcb2`（`24` 器件，`700,665` 字节）及两份 `.esch2` 经 `E:\lceda-pro\lceda-pro.exe format validate --lenient true` 独立核验全部 `ok=true, value.ok=true, error=0`。
4. **F3 多厂商评测底座安全诚实**：
   - `.env` 与 `.env.*` 已被 `.gitignore` 忽略，`config/model-benchmark.env.example` 无任何凭证；
   - `023-f3-live-model-benchmark/` 经正则扫描 `0` 密钥、`0` 网关 IP/地址泄露；
   - `acceptance.yaml` 诚实维持 `N3=50%`、总加权完成度 **`95%`**（超出赛事 `80%` 硬门槛 15 个百分点，无任何虚报）。

---

## 2. 可选加分冲刺动作：`F3-Live` 十余家模型联网实跑手册（用户填入 `.env.local` 后触发）

当前项目**已具备直接投稿参赛的完整资质（`95%` 实测完成度）**。若要进一步拿满赛事「十余家主流模型厂商兼容性实测」加分项并将验收分从 `95%` 推至 `100%`，只需按以下两步执行：

1. **用户侧（本机私密填入，不进 Git）**：
   将 `config/model-benchmark.env.example` 复制为 `E:\Wish2Care\.env.local`，填入本地 OpenAI 兼容多模型网关（或各厂商独立 API Key）与对应模型映射。
2. **GPT 侧（用户填好 `.env.local` 后通知 GPT 读取本单执行）**：
   - 运行 `python -m wish2care.cli benchmark-models --output artifacts/eda_boundary_probe/023-f3-live-model-benchmark`；
   - 确认 10+ 厂商槽位状态为 `pass`（正常样例 `pass` + 高危样例 `guard_blocked`），并扫描确认输出文件无任何密钥或网关域名/IP 泄露；
   - 将 `acceptance.yaml` 中 `N3.completion` 按实测结果更新（10+ 厂商通过即置为 `100`，`weighted_completion_percent: 100`，顶层 `status: accepted`），顺带在 `.gitattributes` 补充 `designs/care_node_mini/** -text` 跨平台字节保护，合并提交 `1–2` 个 Commit 并推送 `origin/main`，新建 `018` 交由 Gemini 4 做最终 1 分钟脱敏复核即可封版投稿。
