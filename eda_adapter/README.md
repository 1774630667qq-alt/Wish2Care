# 嘉立创EDA适配器

`eda_adapter` 是 Wish2Care 的受控 CLI/Bridge 边界层。它只接受显式的临时工程目标，不会猜测当前窗口，也不会把模型输出直接写入 EDA。

## 运行时门禁

- CLI 默认使用 `E:\lceda-pro\lceda-pro.exe`，Bridge 默认扫描 `49620-49629`；
- 目标窗口必须通过 `/eda-windows/select` 校验为在线 WebSocket；
- 写入前必须显式传 `--temporary-project`，并拒绝 `CareNode-Mini` / 正式工程名称；
- `wait_for_persist()` 用于磁盘落盘，`wait_for_consistent()` 用于画布、网表和 ERC/DRC；
- PCB 写操作可使用 `CommandGroup`，异常时自动回滚；
- 任何 CLI/Bridge 错误都保存原始响应，适配器不会输出“看起来成功”的替代结果。

## 只读探针

```powershell
python -m eda_adapter.probe --output artifacts/eda_boundary_probe/005-toolchain-hardening/probe.json
```

探针默认只检查 Bridge、当前工程、窗口和精确 LCSC C 编号，输出不修改 EDA。真实写入实验必须明确使用临时工程名：

```powershell
python -m eda_adapter.probe `
  --temporary-project 'Wish2Care 005 Temporary Probe' `
  --write-temp `
  --output artifacts/eda_boundary_probe/005-toolchain-hardening/nonempty-probe.json
```

输出 JSON 记录每一步的请求、返回值、等待屏障、导出文件元数据和失败原因。`project_info` 返回 `null` 时只表示当前窗口没有打开工程，探针会记录 `no_current_project`，不会把它当作已打开工程。PNG、BOM、网表、Gerber、贴片坐标等文件必须由 EasyEDA 返回后再落盘，未执行或失败时明确标记为 `blocked`。JSON 中的 `outputSha256` 覆盖不含两个摘要字段的稳定载荷，最终文件字节哈希以 `sha256-manifest.json` 为准。
