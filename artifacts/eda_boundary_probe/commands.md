# EDA 工具工程边界验证命令记录

客户端：`E:\lceda-pro\lceda-pro.exe`
版本：嘉立创EDA（专业版）4.1.126
测试工程：`C:\Users\17746\Documents\LCEDA-Pro\projects\Wish2Care CLI Probe 20261206`
测试工程 UUID：`aa25600712b76c9ba07f7151428bdafe82cfd10ee3cc04711a46aeebedc6214d`

## A. CLI 和会话

```powershell
lceda-pro --help
lceda-pro doctor
lceda-pro mode query
lceda-pro session list
lceda-pro open --path <probe.eprj3> --headless true
lceda-pro session close --session <id> --destroy
```

结果：CLI、桥接连接、离线模式、headless 会话全部可用。

## B. API 文档发现

查询成功：

```text
doc api --search createSchematic
doc api --search createPcb
doc api --search createBoard
doc api --search openDocument
doc api --search waitForDocumentReady
doc api --search SourcePrimitive
doc api --search getBomFile
doc api --search getNetlistFile
doc api --search getAllNetsName
```

## C. 工程树和文档生命周期

- 已读取当前工程、Board、Schematic、Schematic Page、PCB、Panel。
- standalone `createSchematic` + `createSchematicPage` + `deleteSchematic`：通过。
- standalone `createPcb` + `deletePcb`：通过。
- `createBoard()` + `deleteBoard()`：Board 删除通过，但关联的 Schematic/PCB 会留下游离文档；已显式删除残留文档。
- `openDocument` + `waitForDocumentReady`：原理图和 PCB 均通过。
- `getCurrentDocumentInfo`：原理图 `documentType=1`，PCB `documentType=3`。

## D. 校验与制造资料

- 空白原理图 DRC 详细模式：0 条违规。
- 空白 PCB DRC 详细模式：0 条违规。
- 原理图 BOM CSV：生成成功，206 bytes。
- 原理图 JLCEDA 网表：生成成功，1098 bytes。
- PCB BOM CSV：生成成功，206 bytes。
- `format validate` 对已有 `.esch2` / `.epcb2`：`value.ok=true`，各有 CANVAS 缺失 warning 和跨文档引用 info。
- `format validate` 对非法记录流：`value.ok=false`，正确报告 `UNSUPPORTED_FORMAT`。

## E. Source API 写入边界

在临时 P1 图页中：

1. 使用本地 C1523 器件库放置 `CTEST`；
2. `SCH_SourcePrimitiveComponent.get` 读取器件和引脚；
3. `SCH_SourcePin.getGeometry` 返回 2 个引脚坐标、side、length、direction、bodyBBox；
4. `SCH_SourcePrimitiveComponent.remove` 删除器件；
5. `SCH_SourceDocument.waitForPersistReady` 返回成功。

结论：Source API 可用于不依赖画布的原理图增量写入，但必须使用真实 `projectId/schematicName/pageName/libraryUuid/name`，并等待落盘和画布一致性。

## F. PCB 图元写入边界

在临时 PCB1 中：

1. 创建无网络通孔，孔径 20 mil、外径 40 mil；
2. 读取图元 ID和几何状态；
3. `PCB_Document.save()` 返回 true，磁盘文件大小发生变化；
4. 删除通孔，再次保存，图元数量回到 0。

结论：PCB 基础图元写入和保存可用；正式工程仍需验证元件、焊盘、网络、走线和 DRC 联动。

## G. 库与文件系统边界

- `getAllLibrariesList()` 在全离线模式返回空列表；
- `batchSearchDevices()` 在全离线模式明确返回 `UNSUPPORTED`；
- `getByLcscIds('C1523')` 在全离线模式成功，返回本地器件、符号、封装、3D 模型和供应商属性；
- `getProjectsPaths()` 返回 `C:\Users\17746\Documents\LCEDA-Pro\projects` 和 `example-projects`；
- `listFilesOfFileSystem`、`readFileFromFileSystem` 在 CLI `--ext-uuid eda` 下成功。

## H. 尚未验证

- 正式 Wish2Care 工程创建；
- 多器件原理图、真实网络和导线连通性；
- 原理图导入 PCB、PCB 网络同步；
- 非空工程 ERC/DRC、Gerber、坐标文件、STEP；
- 在线/半离线模式下的云端器件搜索、库存、价格和制造服务；
- AI Agent MCP 服务端和真实模型调用；
- GUI 中 API Gateway 的外部客户端连接。
