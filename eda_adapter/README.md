# 嘉立创EDA适配器

本机已验证中国版嘉立创EDA CLI可用：

- 可执行文件：`E:\lceda-pro\lceda-pro.exe`
- 版本：`4.1.126`
- `doctor`：`connected=true`、`versionMatch=true`
- 运行模式：`OFFLINE`
- 已启用扩展：`run-api-gateway`

本阶段只验证 CLI、API 和临时工程创建，不代表 CareNode-Mini 已经生成原理图或 PCB。正式接入时必须：

1. 先使用 `doc api` 查询当前客户端的精确签名；
2. 只在 EasyEDA 项目目录中创建或修改工程；
3. 每次关键命令保存 JSON 证据；
4. 在打开正式工程前确认项目路径和文档类型；
5. 通过 ERC/DRC、BOM、净表和截图复核后才算完成。

验证记录见 `docs/handoffs/002-eda-cli-availability.md` 和 `artifacts/eda_probe/`。
