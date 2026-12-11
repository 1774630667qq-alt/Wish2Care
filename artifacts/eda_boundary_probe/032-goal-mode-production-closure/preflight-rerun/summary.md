# Wish2Care EDA preflight

- Run: `20261211-044822-444`
- Generated: `2026-12-11T04:48:29.7563045+08:00`
- Result: **PASS**
- CLI: `E:\lceda-pro\lceda-pro.exe` (4.1.126)
- Bridge port: `49620`
- Selected window: `bad862a7-b798-4b9e-87c1-384b6b2e9651`
- Current project: ``

| Check | Status | Detail |
|---|---|---|
| cliVersion | pass | {"actual":"4.1.126","expected":"4.1.126"} |
| cliDoctor | pass | {"ok":true,"value":{"endpoint":"JLCEDAPro8c051334","connected":true,"bridgeVersion":"4.1.126.e878aa07","versionMatch":true,"resultChannel":true},"logs":[],"durationMs":10} |
| cliModeQuery | pass | {"ok":true,"value":{"mode":"OFFLINE"},"logs":[],"durationMs":0} |
| cliSessionList | pass | {"ok":true,"value":[{"sessionId":"c6f248d2-c2ff-43b6-a3e3-f4525e18f7c4","renderId":2,"status":"alive","headless":false,"origin":"user","path":null,"title":"嘉立创EDA(专业版) - V4.1.126"},{"sessionId":"88fced09-49d0-4d3d-8d20-3e67366a3b52","renderId":3,"status":"closed","headless":false,"origin":"cli","path":"E:\\zilao\\zs\\02_STC8\\01_PCB硬件\\ProPrj_STC8H-HW_2026-11-30.epro2","title":null},{"sessionId":"66214e57-28e4-46ce-9504-0c75686008e9","renderId":4,"status":"closed","headless":false,"origin":"cli","path":"E:\\zilao\\zs\\02_STC8\\01_PCB硬件\\扩展板_v0.4.eprj2","title":null},{"sessionId":"09c9c224-4efe-4084-b746-bd682196b0ac","renderId":5,"status":"alive","headless":false,"origin":"cli","path":"E:\\zilao\\zs\\02_STC8\\01_PCB硬件\\STC8H-HW.eprj2","title":"STC8H-HW \| 嘉立创EDA(专业版) - V4.1.126"},{"sessionId":"decdae91-e864-40a8-9203-e03f8b6b27d9","renderId":6,"status":"alive","headless":true,"origin":"cli","path":null,"title":"嘉立创EDA(专业版) - V4.1.126"},{"sessionId":"17329c9e-6293-444a-bf03-93bda8e998da","renderId":7,"status":"closed","headless":true,"origin":"cli","path":"E:\\Wish2Care\\designs\\staging\\care_mesh_pro_v2.eprj3","title":null},{"sessionId":"e56fe8ec-71a0-453e-a5e1-8466b35a26ee","renderId":8,"status":"alive","headless":true,"origin":"cli","path":null,"title":"Wish2Care Goal 032 Live Repair \| 嘉立创EDA(专业版) - V4.1.126"}],"logs":[],"durationMs":0} |
| bridgeService | pass | {"port":49620,"health":{"service":"easyeda-bridge","status":"ok","edaConnected":true,"edaWindowCount":2,"activeWindowId":"bad862a7-b798-4b9e-87c1-384b6b2e9651","pendingRequests":0,"timestamp":1796935709357},"reused":true,"processId":null,"originProbe":{"statusCode":403,"guarded":true,"error":"Response status code does not indicate success: 403 (Forbidden)."},"restarted":false} |
| bridgeOriginGuard | pass | {"statusCode":403,"guarded":true,"error":"Response status code does not indicate success: 403 (Forbidden)."} |
| nodeRuntime | pass | {"path":"C:\\Program Files\\nodejs\\node.exe","version":"v24.22.1","major":24,"minimum":18} |
| bridgeWindow | pass | {"requestedWindowId":"","selectedWindowId":"bad862a7-b798-4b9e-87c1-384b6b2e9651","windows":{"windows":[{"windowId":"bad862a7-b798-4b9e-87c1-384b6b2e9651","connected":true,"active":true},{"windowId":"a93e33a5-9633-46e2-a958-24648269ba19","connected":true,"active":false}],"activeWindowId":"bad862a7-b798-4b9e-87c1-384b6b2e9651","count":2}} |
| bridgeWindowSelection | pass | {"ok":true,"reusedActiveWindow":true,"activeWindowId":"bad862a7-b798-4b9e-87c1-384b6b2e9651"} |
| bridgeProbe | pass | {"ok":true,"response":{"success":true,"result":{"client":true,"halfOffline":false,"version":"4.1.126","project":null,"document":null},"windowId":"bad862a7-b798-4b9e-87c1-384b6b2e9651"},"error":null} |
| projectPresence | skip | {"projectPath":null,"projectName":null,"expectedProjectPath":"","expectedProjectName":""} |
| bridgePatch | pass | {"path":"C:\\Users\\17746\\.agents\\skills\\easyeda-api\\scripts\\bridge-server.mjs","expected":"activeWindowId: activeEdaWindowId"} |

## Warnings
- Multiple EDA windows detected; the active window was used. Pass -WindowId to make the choice explicit.
- No project is open in the selected EDA window; use -RequireProject before a formal design operation.
