[CmdletBinding()]
param([string]$SkillDir = 'C:\Users\17746\.agents\skills\easyeda-api')
$ErrorActionPreference = 'Stop'
$node = (Get-Command node.exe).Source
$existing = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -ge 49620 -and $_.LocalPort -le 49629 }
if ($existing) { Write-Output ('already-listening:' + (($existing | Select-Object -First 1).LocalPort)); exit 0 }
$process = Start-Process -FilePath $node -ArgumentList @('scripts/bridge-server.mjs') -WorkingDirectory $SkillDir -WindowStyle Hidden -PassThru
Start-Sleep -Seconds 3
$health = $null
$port = $null
foreach ($candidate in 49620..49629) {
    try {
        $probe = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/health" -f $candidate) -TimeoutSec 2
        if ($probe.service -eq 'easyeda-bridge') { $health = $probe; $port = $candidate; break }
    } catch {}
}
[ordered]@{ pid = $process.Id; port = $port; health = $health } | ConvertTo-Json -Depth 10
