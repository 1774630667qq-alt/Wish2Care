[CmdletBinding()]
param([string]$SkillDir = 'C:\Users\17746\.agents\skills\easyeda-api')
$ErrorActionPreference = 'Stop'
$bridgeScript = Join-Path $SkillDir 'scripts\bridge-server.mjs'
if (-not (Test-Path -LiteralPath $bridgeScript -PathType Leaf)) { throw "Bridge script not found: $bridgeScript" }
$patchPresent = (Get-Content -LiteralPath $bridgeScript -Raw) -match 'activeWindowId:\s*activeEdaWindowId'
$existing = $null
foreach ($candidate in 49620..49629) {
    try {
        $probe = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/health" -f $candidate) -TimeoutSec 2
        if ($probe.service -eq 'easyeda-bridge') { $existing = [ordered]@{ port = $candidate; health = $probe; reused = $true }; break }
    } catch {}
}
if ($null -ne $existing) {
    $existing.patchPresent = $patchPresent
    $existing | ConvertTo-Json -Depth 10
    exit 0
}
$node = (Get-Command node.exe -ErrorAction Stop).Source
$process = Start-Process -FilePath $node -ArgumentList @('scripts/bridge-server.mjs') -WorkingDirectory $SkillDir -WindowStyle Hidden -PassThru
$health = $null
$port = $null
$deadline = (Get-Date).AddSeconds(10)
do {
    Start-Sleep -Milliseconds 500
    foreach ($candidate in 49620..49629) {
        try {
            $probe = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/health" -f $candidate) -TimeoutSec 2
            if ($probe.service -eq 'easyeda-bridge') { $health = $probe; $port = $candidate; break }
        } catch {}
    }
} while ($null -eq $health -and (Get-Date) -lt $deadline)
if ($null -eq $health) {
    Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    throw 'EasyEDA Bridge did not become healthy within 10 seconds'
}
[ordered]@{ pid = $process.Id; port = $port; health = $health; reused = $false; patchPresent = $patchPresent } | ConvertTo-Json -Depth 10
