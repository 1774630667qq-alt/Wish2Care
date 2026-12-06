# Wish2Care 工具目录

这里保存项目级的可复用工具、边界定义和复测入口。工具只负责可复现的检查和证据整理，正式设计仍需经过 `AGENTS.md` 规定的阶段审核。

## 目录

- `eda_boundary/`：中国版嘉立创EDA 4.1.126 CLI/API 的工程边界探针、只读复测脚本和检查矩阵。
- 项目适配技能：`C:\Users\17746\.agents\skills\wish2care-eda-boundary`，上游 API 技能仍在 `C:\Users\17746\.agents\skills\easyeda-api`，两者不重复维护完整 API 文档。

## 使用约定

1. 先阅读根目录 `AGENTS.md` 和最近的 `docs/handoffs/` 交接文档。
2. 运行工具前确认目标是临时测试工程或工程副本，不能直接指向正式设计。
3. 每次运行保存命令、版本、返回 JSON 和输入输出文件哈希。
4. CLI 结果先检查顶层 `ok`。`invoke` 还要检查返回值，`format validate` 还要检查 `value.ok`。
5. 工具发现的限制写入 `docs/handoffs/`，不要把一次成功运行当成正式设计已通过。

推荐入口是 `tools/eda_boundary/preflight.ps1`。它把 CLI `doctor/mode/session`、本地 Bridge、窗口选择、当前工程和证据哈希收敛成一次检查；普通模式允许没有打开工程，正式设计前使用 `-RequireWindow -RequireProject`，多窗口时使用 `-WindowId` 或 `-ExpectedProjectName` 固定目标。
