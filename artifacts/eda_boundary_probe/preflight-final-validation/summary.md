# Wish2Care EDA preflight

- Run: `20261206-162746-256`
- Generated: `2026-12-06T16:27:56.8413567+08:00`
- Result: **PASS**
- CLI: `E:\lceda-pro\lceda-pro.exe` (4.1.126)
- Bridge port: `49620`
- Selected window: `1da4ce5e-4a3d-4630-a275-3011152cff1c`
- Current project: ``

| Check | Status | Detail |
|---|---|---|
| cliVersion | pass | {"actual":"4.1.126","expected":"4.1.126"} |
| cliDoctor | pass | {"ok":true,"value":{"endpoint":"JLCEDAPro8c051334","connected":true,"bridgeVersion":"4.1.126.e878aa07","versionMatch":true,"resultChannel":true},"logs":[],"durationMs":8} |
| cliModeQuery | pass | {"ok":true,"value":{"mode":"OFFLINE"},"logs":[],"durationMs":0} |
| cliSessionList | pass | {"ok":true,"value":[{"sessionId":"a827d5fe-9aca-4f53-8d8a-63007e948156","renderId":2,"status":"alive","headless":false,"origin":"user","path":null,"title":"嘉立创EDA(专业版) - V4.1.126"},{"sessionId":"97eb3d3b-738f-4749-9362-de1fdebce069","renderId":3,"status":"closed","headless":true,"origin":"cli","path":null,"title":null},{"sessionId":"aeb445f7-58e5-4cf1-95a7-3d9214e8ecf6","renderId":4,"status":"closed","headless":true,"origin":"cli","path":"C:/Users/17746/Documents/LCEDA-Pro/projects/Wish2Care CLI Probe 20261206/Wish2Care CLI Probe 20261206.eprj3","title":null},{"sessionId":"0284dbd7-b5af-4a02-b8fb-f16a38830de9","renderId":5,"status":"closed","headless":true,"origin":"cli","path":"C:/Users/17746/Documents/LCEDA-Pro/projects/Wish2Care CLI Probe 20261206/Wish2Care CLI Probe 20261206.eprj3","title":null},{"sessionId":"b71cad27-8ecc-4533-9197-072d6c0a20ab","renderId":6,"status":"closed","headless":true,"origin":"cli","path":"C:/Users/17746/Documents/LCEDA-Pro/projects/Wish2Care CLI Probe 20261206/Wish2Care CLI Probe 20261206.eprj3","title":null},{"sessionId":"881c81e5-a08c-466d-bb22-5ea1a623d233","renderId":7,"status":"closed","headless":true,"origin":"cli","path":"C:/Users/17746/Documents/LCEDA-Pro/projects/Wish2Care CLI Probe 20261206/Wish2Care CLI Probe 20261206.eprj3","title":null}],"logs":[],"durationMs":0} |
| bridgeService | pass | {"port":49620,"health":{"service":"easyeda-bridge","status":"ok","edaConnected":true,"edaWindowCount":2,"activeWindowId":"1da4ce5e-4a3d-4630-a275-3011152cff1c","pendingRequests":0,"timestamp":1796545676270},"reused":true,"processId":null} |
| nodeRuntime | pass | {"path":"C:\\Program Files\\nodejs\\node.exe","version":"v24.22.1","major":24,"minimum":18} |
| bridgeWindow | pass | {"requestedWindowId":"","selectedWindowId":"1da4ce5e-4a3d-4630-a275-3011152cff1c","windows":{"windows":[{"windowId":"1da4ce5e-4a3d-4630-a275-3011152cff1c","connected":true,"active":true},{"windowId":"818fac1c-4974-4fc0-964c-87767d27ab63","connected":true,"active":false}],"activeWindowId":"1da4ce5e-4a3d-4630-a275-3011152cff1c","count":2}} |
| bridgeWindowSelection | pass | {"ok":true,"reusedActiveWindow":true,"activeWindowId":"1da4ce5e-4a3d-4630-a275-3011152cff1c"} |
| bridgeProbe | pass | {"ok":true,"response":{"success":true,"result":{"client":true,"halfOffline":false,"version":"4.1.126","project":null,"document":null},"windowId":"1da4ce5e-4a3d-4630-a275-3011152cff1c"},"error":null} |
| projectPresence | skip | {"projectPath":null,"projectName":null,"expectedProjectPath":"","expectedProjectName":""} |
| bridgePatch | pass | {"path":"C:\\Users\\17746\\.agents\\skills\\easyeda-api\\scripts\\bridge-server.mjs","expected":"activeWindowId: activeEdaWindowId"} |

## Warnings
- Multiple EDA windows detected; the active window was used. Pass -WindowId to make the choice explicit.
- No project is open in the selected EDA window; use -RequireProject before a formal design operation.
