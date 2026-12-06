# Upstream Bridge hotfix

在 2026-12-06 使用 `easyeda-api` 1.1.89 和嘉立创EDA 4.1.126 的双窗口测试中，`scripts/bridge-server.mjs` 的 `POST /eda-windows/select` 分支返回了未定义变量 `activeWindowId`，导致选择窗口时 Bridge 进程退出。

已对本机技能包做最小修复：

```diff
- res.end(JSON.stringify({ success: true, activeWindowId }));
+ res.end(JSON.stringify({ success: true, activeWindowId: activeEdaWindowId }));
```

修复目标文件：`C:\Users\17746\.agents\skills\easyeda-api\scripts\bridge-server.mjs`

回归结果：重启 Bridge 后，`POST /eda-windows/select` 返回 `success=true`，进程保持在线，随后 `POST /execute` 返回嘉立创EDA 4.1.126 的只读环境探针结果。

这不是嘉立创EDA客户端补丁。技能包升级后需要重新检查该行，并重新运行 `tools/eda_boundary/start-bridge.ps1` 与 `/eda-windows/select` 回归测试。
