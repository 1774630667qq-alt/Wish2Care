[CmdletBinding()]
param([string]$SkillDir = 'C:\Users\17746\.agents\skills\easyeda-api')
$ErrorActionPreference = 'Stop'
$bridgeScript = Join-Path $SkillDir 'scripts\bridge-server.mjs'
if (-not (Test-Path -LiteralPath $bridgeScript -PathType Leaf)) { throw "Bridge script not found: $bridgeScript" }
$bridgeSource = Get-Content -LiteralPath $bridgeScript -Raw
$patchPresent = $bridgeSource -match 'activeWindowId:\s*activeEdaWindowId'
$originGuardPresent = $bridgeSource -match 'Access-Control-Allow-Origin' -and $bridgeSource -match 'localhost' -and $bridgeSource -match '127\.0\.0\.1'

function Get-BridgeOriginProbe {
    param([Parameter(Mandatory = $true)][int]$Port)
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri ("http://127.0.0.1:{0}/health" -f $Port) -Headers @{ Origin = 'http://invalid.example' } -TimeoutSec 2
        return [ordered]@{ statusCode = [int]$response.StatusCode; guarded = ([int]$response.StatusCode -eq 403); error = $null }
    } catch {
        $statusCode = $null
        try { $statusCode = [int]$_.Exception.Response.StatusCode.value__ } catch {}
        return [ordered]@{ statusCode = $statusCode; guarded = ($statusCode -eq 403); error = $_.Exception.Message }
    }
}

function Get-BridgeOwner {
    param([Parameter(Mandatory = $true)][int]$Port)
    try {
        $connection = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort $Port -State Listen -ErrorAction Stop | Select-Object -First 1
        if ($null -eq $connection) { return $null }
        $processId = [int]$connection.OwningProcess
        $process = Get-CimInstance Win32_Process -Filter ("ProcessId = {0}" -f $processId) -ErrorAction Stop
        return [ordered]@{ processId = $processId; commandLine = [string]$process.CommandLine; name = [string]$process.Name }
    } catch { return $null }
}

function Stop-StaleBridge {
    param([Parameter(Mandatory = $true)][int]$Port)
    $owner = Get-BridgeOwner -Port $Port
    if ($null -eq $owner) { throw "Bridge on port $Port failed Origin guard, but its process owner could not be resolved; refusing to stop an unknown process" }
    if ([string]::IsNullOrWhiteSpace($owner.commandLine) -or $owner.commandLine -notmatch '(?i)bridge-server\.mjs') {
        throw "Port $Port failed Origin guard and is owned by a process that is not bridge-server.mjs; refusing to stop PID $($owner.processId)"
    }
    Stop-Process -Id $owner.processId -Force -ErrorAction Stop
    $deadline = (Get-Date).AddSeconds(5)
    do {
        Start-Sleep -Milliseconds 200
        $health = $null
        try { $health = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/health" -f $Port) -TimeoutSec 1 } catch {}
        if ($null -eq $health) { return $owner }
    } while ((Get-Date) -lt $deadline)
    throw "Stale Bridge PID $($owner.processId) did not release port $Port"
}

function Wait-HealthyBridge {
    param([Parameter(Mandatory = $true)][int]$TimeoutSeconds)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        Start-Sleep -Milliseconds 250
        foreach ($candidate in 49620..49629) {
            try {
                $probe = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/health" -f $candidate) -TimeoutSec 2
                if ($probe.service -eq 'easyeda-bridge') { return [ordered]@{ port = $candidate; health = $probe } }
            } catch {}
        }
    } while ((Get-Date) -lt $deadline)
    return $null
}

$existing = $null
foreach ($candidate in 49620..49629) {
    try {
        $probe = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/health" -f $candidate) -TimeoutSec 2
        if ($probe.service -eq 'easyeda-bridge') {
            $originProbe = Get-BridgeOriginProbe -Port $candidate
            if (-not $originProbe.guarded) {
                $owner = Stop-StaleBridge -Port $candidate
                $existing = [ordered]@{ port = $candidate; health = $null; reused = $false; restarted = $true; previousOwner = $owner; originProbeBeforeRestart = $originProbe }
            } else {
                $existing = [ordered]@{ port = $candidate; health = $probe; reused = $true; restarted = $false; originProbe = $originProbe }
            }
            break
        }
    } catch {}
}
if ($null -ne $existing) {
    if (-not $existing.restarted) {
        $existing.patchPresent = $patchPresent
        $existing.originGuardPresent = $originGuardPresent
        $existing | ConvertTo-Json -Depth 10
        exit 0
    }
}
$node = (Get-Command node.exe -ErrorAction Stop).Source
$process = Start-Process -FilePath $node -ArgumentList @('scripts/bridge-server.mjs') -WorkingDirectory $SkillDir -WindowStyle Hidden -PassThru
$healthy = Wait-HealthyBridge -TimeoutSeconds 10
if ($null -eq $healthy) {
    Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    throw 'EasyEDA Bridge did not become healthy within 10 seconds'
}
$originProbe = Get-BridgeOriginProbe -Port ([int]$healthy.port)
if (-not $originProbe.guarded) {
    Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    throw "EasyEDA Bridge started on port $($healthy.port), but invalid Origin was not rejected with HTTP 403"
}
[ordered]@{ pid = $process.Id; port = $healthy.port; health = $healthy.health; reused = $false; restarted = ($null -ne $existing -and $existing.restarted); patchPresent = $patchPresent; originGuardPresent = $originGuardPresent; originProbe = $originProbe; previousOwner = if ($null -eq $existing) { $null } else { $existing.previousOwner } } | ConvertTo-Json -Depth 10
