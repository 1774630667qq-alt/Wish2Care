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

## 2026-12-06 本地 Origin 与连接状态加固

本阶段在同一份本机技能包脚本中追加了两项最小安全修复：

```diff
- Access-Control-Allow-Origin: *
+ 仅允许缺省 Origin 或 localhost/127.0.0.1 的 http/https Origin
- 仅检查 `edaClients.has(windowId)`
+ 同时要求目标 WebSocket `readyState === 1`
```

目标文件仍为 `C:\Users\17746\.agents\skills\easyeda-api\scripts\bridge-server.mjs`。`node --check` 必须通过；回归时需要分别验证无 Origin、本地 Origin、外部 Origin 和断开窗口的 `/eda-windows/select` 响应。
