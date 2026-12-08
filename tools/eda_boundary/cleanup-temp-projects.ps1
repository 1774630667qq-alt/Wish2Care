[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ProjectsRoot = "$env:USERPROFILE\Documents\LCEDA-Pro\projects",
    [string]$CliPath = 'E:\lceda-pro\lceda-pro.exe',
    [string[]]$PreserveDirectory = @(),
    [string]$OnlyDirectory = '',
    [switch]$Execute
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $ProjectsRoot).Path.TrimEnd('\')
$prefix = $root + '\'
# Fail closed on session lookup errors; session paths refer to project files.
$raw = & $CliPath session list 2>$null | Out-String
if ($LASTEXITCODE -ne 0) { throw 'Cannot read EDA sessions; refusing cleanup.' }
$registry = ($raw -join "`n") | ConvertFrom-Json
if ($registry.ok -ne $true -or $null -eq $registry.value) { throw 'Invalid session registry; refusing cleanup.' }
$alive = @($registry.value | Where-Object { $_.status -eq 'alive' })
$protected = @{}
foreach ($entry in $PreserveDirectory) {
    $protected[[IO.Path]::GetFullPath($entry).TrimEnd('\').ToLowerInvariant()] = 'explicit baseline'
}
foreach ($session in $alive) {
    if ($session.path) {
        $parent = Split-Path -Parent ([IO.Path]::GetFullPath([string]$session.path))
        $protected[$parent.TrimEnd('\').ToLowerInvariant()] = 'active session'
    }
}
$all = @(Get-ChildItem -LiteralPath $root -Directory)
$matching = @($all | Where-Object {
    $_.Name -match '^Wish2Care (007 Builder ECO Probe|CareNode-Mini Staging|Attr Probe) .*\d{13}$'
} | Sort-Object LastWriteTime -Descending)
# Retain the newest temporary baseline even without an explicit preserve path.
if ($matching.Count -gt 0) { $protected[$matching[0].FullName.ToLowerInvariant()] = 'latest baseline' }
$candidates = @()
foreach ($item in $matching) {
    $target = [IO.Path]::GetFullPath($item.FullName)
    if (-not $target.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -or (Split-Path -Parent $target) -ne $root) { throw 'Cleanup target escapes projects root.' }
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { continue }
    if (@(Get-ChildItem -LiteralPath $target -Recurse -Attributes ReparsePoint).Count -gt 0) { continue }
    if ($OnlyDirectory -and $target -ne [IO.Path]::GetFullPath($OnlyDirectory)) { continue }
    if ($protected.ContainsKey($target.ToLowerInvariant())) { continue }
    if (@($alive | Where-Object { $_.title -and ([string]$_.title).StartsWith($item.Name) }).Count -gt 0) { continue }
    $candidates += $item
}
$summary = [ordered]@{ schema = 'wish2care.temp-project-cleanup/v2'; root = $root; execute = [bool]$Execute; beforeCount = $all.Count; protected = $protected; candidates = @($candidates | ForEach-Object { $_.FullName }); deleted = @() }
foreach ($item in $candidates) {
    if ($Execute -and $PSCmdlet.ShouldProcess($item.FullName, 'Remove closed disposable Wish2Care project')) {
        Remove-Item -LiteralPath $item.FullName -Recurse -Force
        $summary.deleted += $item.FullName
    }
}
$summary.afterCount = @(Get-ChildItem -LiteralPath $root -Directory).Count
$summary | ConvertTo-Json -Depth 10
