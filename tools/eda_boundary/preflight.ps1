[CmdletBinding()]
param(
    [string]$CliPath = 'E:\lceda-pro\lceda-pro.exe',
    [string]$SkillDir = 'C:\Users\17746\.agents\skills\easyeda-api',
    [string]$OutputDir = '',
    [string]$WindowId = '',
    [string]$ExpectedProjectPath = '',
    [string]$ExpectedProjectName = '',
    [ValidateRange(1, 120)][int]$CommandTimeoutSeconds = 30,
    [ValidateRange(1, 60)][int]$BridgeTimeoutSeconds = 10,
    [string]$ExpectedCliVersion = '4.1.126',
    [switch]$RequireWindow,
    [switch]$RequireProject,
    [switch]$NoStartBridge
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$evidenceRoot = (Resolve-Path -LiteralPath (Join-Path $repoRoot 'artifacts\eda_boundary_probe')).Path
$runId = Get-Date -Format 'yyyyMMdd-HHmmss-fff'

function Test-UnderRoot {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Root
    )
    $fullPath = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    $fullRoot = [System.IO.Path]::GetFullPath($Root).TrimEnd('\')
    return $fullPath.StartsWith($fullRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)
}

function Resolve-OutputPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    if ([System.IO.Path]::IsPathRooted($Path)) { return [System.IO.Path]::GetFullPath($Path) }
    if ($Path -match '^(?:artifacts[\\/])') { return [System.IO.Path]::GetFullPath((Join-Path $repoRoot $Path)) }
    return [System.IO.Path]::GetFullPath((Join-Path $evidenceRoot $Path))
}

if (-not (Test-Path -LiteralPath $CliPath -PathType Leaf)) { throw "CLI not found: $CliPath" }
if (-not (Test-Path -LiteralPath $SkillDir -PathType Container)) { throw "Skill directory not found: $SkillDir" }

if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $OutputDir = Join-Path $evidenceRoot ('preflight-' + $runId)
} else {
    $OutputDir = Resolve-OutputPath $OutputDir
}
if (-not (Test-UnderRoot -Path $OutputDir -Root $evidenceRoot)) {
    throw "OutputDir must stay under $evidenceRoot"
}
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

function Save-Json {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)]$Value
    )
    $Value | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $Path -Encoding utf8
}

function Get-PropertyValue {
    param(
        $Object,
        [Parameter(Mandatory = $true)][string]$Name,
        $Default = $null
    )
    if ($null -eq $Object) { return $Default }
    if ($Object -is [System.Collections.IDictionary]) {
        if (-not $Object.Contains($Name)) { return $Default }
        return $Object[$Name]
    }
    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property) { return $Default }
    return $property.Value
}

function ConvertTo-Boolean {
    param($Value)
    if ($Value -is [bool]) { return [bool]$Value }
    if ($null -eq $Value) { return $false }
    return ([string]$Value).ToLowerInvariant() -eq 'true'
}

function Get-TextOrNull {
    param($Value)
    if ($null -eq $Value) { return $null }
    $text = [string]$Value
    if ([string]::IsNullOrWhiteSpace($text)) { return $null }
    return $text
}

function New-Check {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][ValidateSet('pass', 'warn', 'skip', 'fail')][string]$Status,
        $Detail = $null,
        [string]$Evidence = ''
    )
    [ordered]@{
        name = $Name
        status = $Status
        ok = ($Status -ne 'fail')
        detail = $Detail
        evidence = if ([string]::IsNullOrWhiteSpace($Evidence)) { $null } else { $Evidence }
    }
}

function ConvertTo-ProcessArgumentString {
    param([string[]]$Arguments)
    $parts = foreach ($argument in $Arguments) {
        if ($null -eq $argument -or $argument.Length -eq 0) { '""'; continue }
        # ProcessStartInfo.ArgumentList is .NET Core-only.  The legacy Arguments
        # property is available in Windows PowerShell 5.1 and is sufficient for
        # the CLI options used here.
        if ($argument -notmatch '[\s"]') { $argument; continue }
        $escaped = $argument -replace '(\\*)"', '$1$1\"'
        $escaped = $escaped -replace '(\\+)$', '$1$1'
        '"' + $escaped + '"'
    }
    return ($parts -join ' ')
}

function Stop-CapturedProcess {
    param($Process)
    if ($null -eq $Process) { return }
    try {
        if (-not $Process.HasExited) { $Process.Kill() }
    } catch {}
}

function Invoke-ProcessCapture {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][int]$TimeoutSeconds,
        [Parameter(Mandatory = $true)][string]$Name
    )

    $stdoutPath = Join-Path $OutputDir ($Name + '.stdout')
    $stderrPath = Join-Path $OutputDir ($Name + '.stderr')
    $startedAt = [DateTimeOffset]::Now
    $process = $null
    $started = $false
    $timedOut = $false
    $exitCode = $null
    $stdout = ''
    $stderr = ''
    $errorText = $null

    try {
        $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
        $startInfo.FileName = $FilePath
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true
        $startInfo.Arguments = ConvertTo-ProcessArgumentString -Arguments $Arguments
        if ($null -ne $startInfo.PSObject.Properties['StandardOutputEncoding']) {
            $startInfo.StandardOutputEncoding = [System.Text.Encoding]::UTF8
            $startInfo.StandardErrorEncoding = [System.Text.Encoding]::UTF8
        }

        $process = [System.Diagnostics.Process]::new()
        $process.StartInfo = $startInfo
        $started = $process.Start()
        if (-not $started) { throw "Unable to start process: $FilePath" }

        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $timedOut = $true
            Stop-CapturedProcess -Process $process
            $process.WaitForExit()
        }
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()
        if ($started) { $exitCode = $process.ExitCode }
    } catch {
        $errorText = $_.Exception.Message
        if ($null -ne $process -and $started) {
            Stop-CapturedProcess -Process $process
        }
    } finally {
        if ($null -ne $process) { $process.Dispose() }
    }

    if ($timedOut -and [string]::IsNullOrWhiteSpace($errorText)) {
        $errorText = "Timed out after $TimeoutSeconds seconds"
    }
    Set-Content -LiteralPath $stdoutPath -Value $stdout -Encoding utf8
    Set-Content -LiteralPath $stderrPath -Value $stderr -Encoding utf8

    $response = $null
    $parseError = $null
    if (-not [string]::IsNullOrWhiteSpace($stdout)) {
        try { $response = $stdout | ConvertFrom-Json }
        catch { $parseError = $_.Exception.Message }
    }

    [ordered]@{
        name = $Name
        file = $FilePath
        arguments = @($Arguments)
        startedAt = $startedAt.ToString('o')
        finishedAt = [DateTimeOffset]::Now.ToString('o')
        started = $started
        exitCode = $exitCode
        timedOut = $timedOut
        error = $errorText
        parseError = $parseError
        stdoutPath = $stdoutPath
        stderrPath = $stderrPath
        stdoutBytes = [System.Text.Encoding]::UTF8.GetByteCount([string]$stdout)
        stderrBytes = [System.Text.Encoding]::UTF8.GetByteCount([string]$stderr)
        response = $response
    }
}

function Invoke-Cli {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    $record = Invoke-ProcessCapture -FilePath $CliPath -Arguments $Arguments -TimeoutSeconds $CommandTimeoutSeconds -Name $Name
    Save-Json -Path (Join-Path $OutputDir ($Name + '.json')) -Value $record
    return $record
}

function Invoke-HttpGet {
    param([Parameter(Mandatory = $true)][string]$Uri)
    try {
        [pscustomobject]@{ ok = $true; response = (Invoke-RestMethod -Uri $Uri -TimeoutSec $BridgeTimeoutSeconds); error = $null }
    } catch {
        [pscustomobject]@{ ok = $false; response = $null; error = $_.Exception.Message }
    }
}

function Invoke-HttpPost {
    param(
        [Parameter(Mandatory = $true)][string]$Uri,
        [Parameter(Mandatory = $true)]$Body
    )
    try {
        [pscustomobject]@{
            ok = $true
            response = Invoke-RestMethod -Method Post -Uri $Uri -ContentType 'application/json' -Body ($Body | ConvertTo-Json -Compress) -TimeoutSec $BridgeTimeoutSeconds
            error = $null
        }
    } catch {
        [pscustomobject]@{ ok = $false; response = $null; error = $_.Exception.Message }
    }
}

function Find-Bridge {
    foreach ($port in 49620..49629) {
        $probe = Invoke-HttpGet -Uri ("http://127.0.0.1:{0}/health" -f $port)
        if ($probe.ok -and (Get-PropertyValue $probe.response 'service') -eq 'easyeda-bridge') {
            return [ordered]@{
                port = $port
                health = $probe.response
                reused = $true
                processId = $null
            }
        }
    }
    return $null
}

function Get-BridgeOriginProbe {
    param([Parameter(Mandatory = $true)][int]$Port)
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri ("http://127.0.0.1:{0}/health" -f $Port) -Headers @{ Origin = 'http://invalid.example' } -TimeoutSec $BridgeTimeoutSeconds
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
    $deadline = [DateTimeOffset]::Now.AddSeconds(5)
    do {
        Start-Sleep -Milliseconds 200
        $health = Invoke-HttpGet -Uri ("http://127.0.0.1:{0}/health" -f $Port)
        if (-not $health.ok) { return $owner }
    } while ([DateTimeOffset]::Now -lt $deadline)
    throw "Stale Bridge PID $($owner.processId) did not release port $Port"
}

function Start-BridgeIfNeeded {
    $existing = Find-Bridge
    if ($null -ne $existing) {
        $originProbe = Get-BridgeOriginProbe -Port ([int]$existing.port)
        if ($originProbe.guarded) {
            $existing.originProbe = $originProbe
            $existing.restarted = $false
            return $existing
        }
        $owner = Stop-StaleBridge -Port ([int]$existing.port)
        $existing.originProbeBeforeRestart = $originProbe
        $existing.previousOwner = $owner
        $existing.restarted = $true
    }
    if ($NoStartBridge) {
        return [ordered]@{ port = $null; health = $null; reused = $false; processId = $null; error = 'Bridge not found and -NoStartBridge was specified' }
    }

    $nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($null -eq $nodeCommand) {
        return [ordered]@{ port = $null; health = $null; reused = $false; processId = $null; error = 'node.exe was not found on PATH' }
    }
    $bridgeScript = Join-Path $SkillDir 'scripts\bridge-server.mjs'
    if (-not (Test-Path -LiteralPath $bridgeScript -PathType Leaf)) {
        return [ordered]@{ port = $null; health = $null; reused = $false; processId = $null; error = "Bridge script not found: $bridgeScript" }
    }

    try {
        $process = Start-Process -FilePath $nodeCommand.Source -ArgumentList @('scripts/bridge-server.mjs') `
            -WorkingDirectory $SkillDir -WindowStyle Hidden -PassThru
    } catch {
        return [ordered]@{ port = $null; health = $null; reused = $false; processId = $null; error = $_.Exception.Message }
    }

    $deadline = [DateTimeOffset]::Now.AddSeconds($BridgeTimeoutSeconds)
    do {
        Start-Sleep -Milliseconds 250
        $bridge = Find-Bridge
        if ($null -ne $bridge) {
            $bridge.reused = $false
            $bridge.processId = $process.Id
            $bridge.restarted = ($null -ne $existing -and (Get-PropertyValue $existing 'restarted') -eq $true)
            $bridge.previousOwner = if ($null -eq $existing) { $null } else { Get-PropertyValue $existing 'previousOwner' }
            $bridge.originProbe = Get-BridgeOriginProbe -Port ([int]$bridge.port)
            if (-not $bridge.originProbe.guarded) {
                try { if (-not $process.HasExited) { $process.Kill() } } catch {}
                return [ordered]@{ port = $null; health = $null; reused = $false; processId = $process.Id; restarted = $bridge.restarted; error = 'Bridge started but invalid Origin was not rejected with HTTP 403'; originProbe = $bridge.originProbe }
            }
            return $bridge
        }
    } while ([DateTimeOffset]::Now -lt $deadline)

    try { if (-not $process.HasExited) { $process.Kill() } } catch {}
    return [ordered]@{
        port = $null
        health = $null
        reused = $false
        processId = $process.Id
        error = "Bridge did not become healthy within $BridgeTimeoutSeconds seconds"
    }
}

function Invoke-Bridge {
    param(
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$Code,
        [string]$TargetWindowId = ''
    )
    $payload = [ordered]@{ code = $Code }
    if (-not [string]::IsNullOrWhiteSpace($TargetWindowId)) { $payload.windowId = $TargetWindowId }
    return Invoke-HttpPost -Uri ("http://127.0.0.1:{0}/execute" -f $Port) -Body $payload
}

function Normalize-PathForComparison {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return '' }
    try {
        if ([System.IO.Path]::IsPathRooted($Path)) { return [System.IO.Path]::GetFullPath($Path).TrimEnd('\') }
        return [System.IO.Path]::GetFullPath((Join-Path $repoRoot $Path)).TrimEnd('\')
    } catch { return $Path.TrimEnd('\') }
}

$checks = @()
$warnings = @()
$fatalErrors = @()
$cliRecords = @()
$bridge = $null
$windows = [ordered]@{ windows = @(); activeWindowId = $null; count = 0 }
$windowsResponse = $null
$selection = $null
$bridgeProbe = $null
$bridgeOriginProbe = $null
$projectPath = $null
$projectName = $null
$targetWindow = $WindowId
$nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
$nodeVersionText = $null
$nodeMajor = $null
if ($null -ne $nodeCommand) {
    try {
        $nodeVersionText = (& $nodeCommand.Source --version 2>$null | Select-Object -First 1)
        if ([string]$nodeVersionText -match '^v(?<major>\d+)') { $nodeMajor = [int]$Matches.major }
    } catch {}
}
$skillBridge = Join-Path $SkillDir 'scripts\bridge-server.mjs'
$patchPresent = (Test-Path -LiteralPath $skillBridge -PathType Leaf) -and ((Get-Content -LiteralPath $skillBridge -Raw) -match 'activeWindowId:\s*activeEdaWindowId')
$cliFile = Get-Item -LiteralPath $CliPath

try {
    $doctor = Invoke-Cli -Name '01-doctor' -Arguments @('doctor')
    $mode = Invoke-Cli -Name '02-mode-query' -Arguments @('mode', 'query')
    $sessions = Invoke-Cli -Name '03-session-list' -Arguments @('session', 'list')
    $cliRecords = @($doctor, $mode, $sessions)

    $doctorResponse = Get-PropertyValue $doctor 'response'
    $doctorValue = Get-PropertyValue $doctorResponse 'value'
    $doctorOk = (Get-PropertyValue $doctorResponse 'ok') -eq $true -and
        (Get-PropertyValue $doctor 'exitCode') -eq 0 -and
        -not (ConvertTo-Boolean (Get-PropertyValue $doctor 'timedOut')) -and
        (ConvertTo-Boolean (Get-PropertyValue $doctorValue 'connected')) -and
        (ConvertTo-Boolean (Get-PropertyValue $doctorValue 'versionMatch')) -and
        (ConvertTo-Boolean (Get-PropertyValue $doctorValue 'resultChannel'))
    $modeResponse = Get-PropertyValue $mode 'response'
    $modeValue = Get-PropertyValue $modeResponse 'value'
    $modeOk = (Get-PropertyValue $modeResponse 'ok') -eq $true -and
        (Get-PropertyValue $mode 'exitCode') -eq 0 -and
        -not (ConvertTo-Boolean (Get-PropertyValue $mode 'timedOut')) -and
        -not [string]::IsNullOrWhiteSpace([string](Get-PropertyValue $modeValue 'mode'))
    $sessionResponse = Get-PropertyValue $sessions 'response'
    $sessionOk = (Get-PropertyValue $sessionResponse 'ok') -eq $true -and
        (Get-PropertyValue $sessions 'exitCode') -eq 0 -and
        -not (ConvertTo-Boolean (Get-PropertyValue $sessions 'timedOut'))

    $version = $cliFile.VersionInfo.ProductVersion
    $versionStatus = if ([string]::IsNullOrWhiteSpace($ExpectedCliVersion)) { 'skip' } elseif ($version -eq $ExpectedCliVersion) { 'pass' } else { 'fail' }
    $checks += New-Check -Name 'cliVersion' -Status $versionStatus -Detail ([ordered]@{ actual = $version; expected = $ExpectedCliVersion }) -Evidence $CliPath
    $checks += New-Check -Name 'cliDoctor' -Status $(if ($doctorOk) { 'pass' } else { 'fail' }) -Detail $doctorResponse -Evidence (Join-Path $OutputDir '01-doctor.json')
    $checks += New-Check -Name 'cliModeQuery' -Status $(if ($modeOk) { 'pass' } else { 'fail' }) -Detail $modeResponse -Evidence (Join-Path $OutputDir '02-mode-query.json')
    $checks += New-Check -Name 'cliSessionList' -Status $(if ($sessionOk) { 'pass' } else { 'fail' }) -Detail $sessionResponse -Evidence (Join-Path $OutputDir '03-session-list.json')

    $bridge = Start-BridgeIfNeeded
    $bridgePort = Get-PropertyValue $bridge 'port'
    $bridgeHealth = Get-PropertyValue $bridge 'health'
    $bridgeOriginProbe = Get-PropertyValue $bridge 'originProbe'
    Save-Json -Path (Join-Path $OutputDir 'bridge-health.json') -Value ([ordered]@{
        generatedAt = [DateTimeOffset]::Now.ToString('o')
        bridge = $bridge
        node = [ordered]@{ path = if ($null -eq $nodeCommand) { $null } else { $nodeCommand.Source }; version = $nodeVersionText; major = $nodeMajor }
        skillBridge = $skillBridge
    })
    $bridgeServiceOk = $null -ne $bridgeHealth -and (Get-PropertyValue $bridgeHealth 'service') -eq 'easyeda-bridge'
    $bridgeRequired = $RequireWindow -or $RequireProject -or -not [string]::IsNullOrWhiteSpace($WindowId) -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectPath) -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectName)
    $bridgeServiceStatus = if ($bridgeServiceOk) { 'pass' } elseif ($bridgeRequired) { 'fail' } else { 'warn' }
    $checks += New-Check -Name 'bridgeService' -Status $bridgeServiceStatus -Detail $bridge -Evidence (Join-Path $OutputDir 'bridge-health.json')
    if (-not $bridgeServiceOk -and -not $bridgeRequired) { $warnings += 'Bridge service is unavailable; CLI-only checks passed, but EDA operations are not ready.' }
    $originGuardStatus = if ($bridgeServiceOk -and $bridgeOriginProbe -and (ConvertTo-Boolean (Get-PropertyValue $bridgeOriginProbe 'guarded'))) { 'pass' } elseif ($bridgeServiceOk -or $bridgeRequired) { 'fail' } else { 'warn' }
    $checks += New-Check -Name 'bridgeOriginGuard' -Status $originGuardStatus -Detail $bridgeOriginProbe -Evidence (Join-Path $OutputDir 'bridge-health.json')
    if ($originGuardStatus -eq 'warn') { $warnings += 'Bridge Origin guard was not exercised because the Bridge service is unavailable.' }
    $nodeStatus = if ($null -ne $nodeMajor -and $nodeMajor -ge 18) { 'pass' } elseif ($bridgeRequired) { 'fail' } else { 'warn' }
    $checks += New-Check -Name 'nodeRuntime' -Status $nodeStatus -Detail ([ordered]@{ path = if ($null -eq $nodeCommand) { $null } else { $nodeCommand.Source }; version = $nodeVersionText; major = $nodeMajor; minimum = 18 }) -Evidence (Join-Path $OutputDir 'bridge-health.json')

    if ($bridgeServiceOk) {
        $windowsResult = Invoke-HttpGet -Uri ("http://127.0.0.1:{0}/eda-windows" -f [int]$bridgePort)
        $windowsResponse = $windowsResult
        Save-Json -Path (Join-Path $OutputDir 'bridge-windows.json') -Value $windowsResult
        if ($windowsResult.ok) {
            $windowsPayload = $windowsResult.response
            $windowItems = @(Get-PropertyValue $windowsPayload 'windows' @())
            $windows = [ordered]@{
                windows = $windowItems
                activeWindowId = Get-PropertyValue $windowsPayload 'activeWindowId'
                count = if ($null -ne (Get-PropertyValue $windowsPayload 'count')) { [int](Get-PropertyValue $windowsPayload 'count') } else { $windowItems.Count }
            }
            if ([string]::IsNullOrWhiteSpace($targetWindow)) { $targetWindow = $windows.activeWindowId }

            $targetInfo = $windowItems | Where-Object { (Get-PropertyValue $_ 'windowId') -eq $targetWindow } | Select-Object -First 1
            if (-not [string]::IsNullOrWhiteSpace($WindowId)) {
                if ($null -eq $targetInfo -or -not (ConvertTo-Boolean (Get-PropertyValue $targetInfo 'connected'))) {
                    $selection = [ordered]@{ ok = $false; error = "Requested window is not connected: $WindowId" }
                } else {
                    $selectionResult = Invoke-HttpPost -Uri ("http://127.0.0.1:{0}/eda-windows/select" -f [int]$bridgePort) -Body @{ windowId = $WindowId }
                    $selection = $selectionResult
                    if ($selectionResult.ok) {
                        $selectionPayload = $selectionResult.response
                        $selection.ok = (ConvertTo-Boolean (Get-PropertyValue $selectionPayload 'success')) -and
                            (Get-PropertyValue $selectionPayload 'activeWindowId') -eq $WindowId
                        $selection.response = $selectionPayload
                    }
                }
                Save-Json -Path (Join-Path $OutputDir 'bridge-selection.json') -Value $selection
            } else {
                $selection = [ordered]@{ ok = $true; reusedActiveWindow = $true; activeWindowId = $targetWindow }
                Save-Json -Path (Join-Path $OutputDir 'bridge-selection.json') -Value $selection
            }
            $targetInfo = $windowItems | Where-Object { (Get-PropertyValue $_ 'windowId') -eq $targetWindow } | Select-Object -First 1
            $windowConnected = $null -ne $targetInfo -and (ConvertTo-Boolean (Get-PropertyValue $targetInfo 'connected'))
            $selectionOk = ConvertTo-Boolean (Get-PropertyValue $selection 'ok')
            $windowStatus = if ($windowConnected) { 'pass' } elseif ($RequireWindow -or -not [string]::IsNullOrWhiteSpace($WindowId)) { 'fail' } else { 'warn' }
            $windowDetail = [ordered]@{ requestedWindowId = $WindowId; selectedWindowId = $targetWindow; windows = $windows }
            $checks += New-Check -Name 'bridgeWindow' -Status $windowStatus -Detail $windowDetail -Evidence (Join-Path $OutputDir 'bridge-windows.json')
            $selectionStatus = if ($selectionOk) { 'pass' } elseif (-not [string]::IsNullOrWhiteSpace($WindowId)) { 'fail' } else { 'skip' }
            $checks += New-Check -Name 'bridgeWindowSelection' -Status $selectionStatus -Detail $selection -Evidence (Join-Path $OutputDir 'bridge-selection.json')
            if ($windows.count -gt 1 -and [string]::IsNullOrWhiteSpace($WindowId)) { $warnings += 'Multiple EDA windows detected; the active window was used. Pass -WindowId to make the choice explicit.' }
            if (-not $windowConnected) { $warnings += 'No connected EDA window was selected; pass -RequireWindow to make this a failure.' }

            if ($windowConnected) {
                $probeCode = 'const p=await eda.dmt_Project.getCurrentProjectInfo(); const d=await eda.dmt_SelectControl.getCurrentDocumentInfo(); return {client:eda.sys_Environment.isClient(),halfOffline:eda.sys_Environment.isHalfOfflineMode(),version:eda.sys_Environment.getEditorCurrentVersion(),project:p??null,document:d??null}'
                $bridgeProbe = Invoke-Bridge -Port ([int]$bridgePort) -Code $probeCode -TargetWindowId $targetWindow
                Save-Json -Path (Join-Path $OutputDir 'bridge-probe.json') -Value $bridgeProbe
                $probeOk = $bridgeProbe.ok -and (Get-PropertyValue $bridgeProbe.response 'success') -eq $true
                $checks += New-Check -Name 'bridgeProbe' -Status $(if ($probeOk) { 'pass' } else { 'fail' }) -Detail $bridgeProbe -Evidence (Join-Path $OutputDir 'bridge-probe.json')
                if ($probeOk) {
                    $probePayload = Get-PropertyValue $bridgeProbe.response 'result'
                    $project = Get-PropertyValue $probePayload 'project'
                    $projectPath = Get-TextOrNull (Get-PropertyValue $project 'path')
                    if ([string]::IsNullOrWhiteSpace($projectPath)) { $projectPath = Get-TextOrNull (Get-PropertyValue $project 'projectPath') }
                    $projectName = Get-TextOrNull (Get-PropertyValue $project 'friendlyName')
                    if ([string]::IsNullOrWhiteSpace($projectName)) { $projectName = Get-TextOrNull (Get-PropertyValue $project 'name') }
                    $projectRequired = $RequireProject -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectPath) -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectName)
                    if ($projectRequired) {
                        $projectStatus = if ($null -ne $project) { 'pass' } else { 'fail' }
                        $projectDetail = [ordered]@{ projectPath = $projectPath; projectName = $projectName; expectedProjectPath = $ExpectedProjectPath; expectedProjectName = $ExpectedProjectName; project = $project }
                    } else {
                        $projectStatus = if ($null -ne $project) { 'pass' } else { 'skip' }
                        $projectDetail = [ordered]@{ projectPath = $projectPath; projectName = $projectName; expectedProjectPath = $ExpectedProjectPath; expectedProjectName = $ExpectedProjectName }
                    }
                    if (-not [string]::IsNullOrWhiteSpace($ExpectedProjectPath) -and $null -ne $project) {
                        if ((Normalize-PathForComparison $projectPath) -ne (Normalize-PathForComparison $ExpectedProjectPath)) { $projectStatus = 'fail' }
                    }
                    if (-not [string]::IsNullOrWhiteSpace($ExpectedProjectName) -and $null -ne $project) {
                        if ($projectName -ne $ExpectedProjectName) { $projectStatus = 'fail' }
                    }
                    $checks += New-Check -Name 'projectPresence' -Status $projectStatus -Detail $projectDetail -Evidence (Join-Path $OutputDir 'bridge-probe.json')
                    if ($projectStatus -eq 'skip') { $warnings += 'No project is open in the selected EDA window; use -RequireProject before a formal design operation.' }
                }
            } else {
                $checks += New-Check -Name 'bridgeProbe' -Status 'skip' -Detail 'Skipped because no connected EDA window was selected.' -Evidence (Join-Path $OutputDir 'bridge-probe.json')
                Save-Json -Path (Join-Path $OutputDir 'bridge-probe.json') -Value ([ordered]@{ skipped = $true; reason = 'no-connected-window' })
                $projectStatus = if ($RequireProject -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectPath) -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectName)) { 'fail' } else { 'skip' }
                $checks += New-Check -Name 'projectPresence' -Status $projectStatus -Detail 'No window was available to inspect the current project.' -Evidence (Join-Path $OutputDir 'bridge-probe.json')
            }
        } else {
            Save-Json -Path (Join-Path $OutputDir 'bridge-selection.json') -Value ([ordered]@{ skipped = $true; reason = $windowsResult.error })
            Save-Json -Path (Join-Path $OutputDir 'bridge-probe.json') -Value ([ordered]@{ skipped = $true; reason = 'eda-windows request failed' })
            $windowStatus = if ($RequireWindow -or -not [string]::IsNullOrWhiteSpace($WindowId)) { 'fail' } else { 'warn' }
            $checks += New-Check -Name 'bridgeWindow' -Status $windowStatus -Detail $windowsResult.error -Evidence (Join-Path $OutputDir 'bridge-windows.json')
            $checks += New-Check -Name 'bridgeWindowSelection' -Status 'skip' -Detail $windowsResult.error -Evidence (Join-Path $OutputDir 'bridge-selection.json')
            $checks += New-Check -Name 'bridgeProbe' -Status 'skip' -Detail 'Skipped because /eda-windows failed.' -Evidence (Join-Path $OutputDir 'bridge-probe.json')
            $projectStatus = if ($RequireProject -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectPath) -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectName)) { 'fail' } else { 'skip' }
            $checks += New-Check -Name 'projectPresence' -Status $projectStatus -Detail 'No window list was available to inspect the current project.' -Evidence (Join-Path $OutputDir 'bridge-probe.json')
        }
    } else {
        Save-Json -Path (Join-Path $OutputDir 'bridge-windows.json') -Value ([ordered]@{ skipped = $true; reason = 'bridge-service-unavailable' })
        Save-Json -Path (Join-Path $OutputDir 'bridge-selection.json') -Value ([ordered]@{ skipped = $true; reason = 'bridge-service-unavailable' })
        Save-Json -Path (Join-Path $OutputDir 'bridge-probe.json') -Value ([ordered]@{ skipped = $true; reason = 'bridge-service-unavailable' })
        $windowStatus = if ($RequireWindow -or -not [string]::IsNullOrWhiteSpace($WindowId)) { 'fail' } else { 'warn' }
        $checks += New-Check -Name 'bridgeWindow' -Status $windowStatus -Detail 'Bridge service unavailable.' -Evidence (Join-Path $OutputDir 'bridge-windows.json')
        $checks += New-Check -Name 'bridgeWindowSelection' -Status 'skip' -Detail 'Bridge service unavailable.' -Evidence (Join-Path $OutputDir 'bridge-selection.json')
        $checks += New-Check -Name 'bridgeProbe' -Status 'skip' -Detail 'Bridge service unavailable.' -Evidence (Join-Path $OutputDir 'bridge-probe.json')
        $projectStatus = if ($RequireProject -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectPath) -or -not [string]::IsNullOrWhiteSpace($ExpectedProjectName)) { 'fail' } else { 'skip' }
        $checks += New-Check -Name 'projectPresence' -Status $projectStatus -Detail 'Bridge service unavailable.' -Evidence (Join-Path $OutputDir 'bridge-probe.json')
    }

    $patchStatus = if ($patchPresent) { 'pass' } elseif ($bridgeRequired) { 'fail' } else { 'warn' }
    $checks += New-Check -Name 'bridgePatch' -Status $patchStatus -Detail ([ordered]@{ path = $skillBridge; expected = 'activeWindowId: activeEdaWindowId' }) -Evidence $skillBridge
    if (-not $patchPresent) { $warnings += 'The audited Bridge window-selection patch was not found.' }
    if ($null -eq $nodeCommand -and -not (ConvertTo-Boolean (Get-PropertyValue $bridge 'reused'))) { $warnings += 'node.exe is unavailable; the Bridge could not be started.' }
} catch {
    $fatalErrors += $_.Exception.Message
}

$checks = @($checks)
$failedChecks = @($checks | Where-Object { $_.status -eq 'fail' })
$overallOk = $fatalErrors.Count -eq 0 -and $failedChecks.Count -eq 0
$summary = [ordered]@{
    schema = 'wish2care.eda-preflight/v1'
    runId = $runId
    generatedAt = [DateTimeOffset]::Now.ToString('o')
    repository = $repoRoot
    inputs = [ordered]@{
        cliPath = $CliPath
        skillDir = $SkillDir
        outputDir = $OutputDir
        windowId = $WindowId
        expectedProjectPath = $ExpectedProjectPath
        expectedProjectName = $ExpectedProjectName
        expectedCliVersion = $ExpectedCliVersion
        requireWindow = [bool]$RequireWindow
        requireProject = [bool]$RequireProject
        noStartBridge = [bool]$NoStartBridge
        commandTimeoutSeconds = $CommandTimeoutSeconds
        bridgeTimeoutSeconds = $BridgeTimeoutSeconds
    }
    cli = [ordered]@{
        path = $cliFile.FullName
        version = $cliFile.VersionInfo.ProductVersion
        fileVersion = $cliFile.VersionInfo.FileVersion
        sha256 = (Get-FileHash -LiteralPath $cliFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        records = @($cliRecords | ForEach-Object { [ordered]@{ name = $_.name; exitCode = $_.exitCode; timedOut = $_.timedOut; responseOk = (Get-PropertyValue $_.response 'ok') } })
    }
    bridge = [ordered]@{
        port = Get-PropertyValue $bridge 'port'
        reused = Get-PropertyValue $bridge 'reused'
        processId = Get-PropertyValue $bridge 'processId'
        health = Get-PropertyValue $bridge 'health'
        windows = $windows
        selection = $selection
        probe = $bridgeProbe
        node = [ordered]@{ path = if ($null -eq $nodeCommand) { $null } else { $nodeCommand.Source }; version = $nodeVersionText; major = $nodeMajor }
    }
    projectPath = $projectPath
    projectName = $projectName
    checks = $checks
    warnings = @($warnings)
    fatalErrors = @($fatalErrors)
    overallOk = $overallOk
}

Save-Json -Path (Join-Path $OutputDir 'summary.json') -Value $summary
$summaryMarkdown = @(
    '# Wish2Care EDA preflight',
    '',
    "- Run: ``$runId``",
    "- Generated: ``$($summary.generatedAt)``",
    "- Result: **$(if ($overallOk) { 'PASS' } else { 'FAIL' })**",
    "- CLI: ``$($summary.cli.path)`` ($($summary.cli.version))",
    "- Bridge port: ``$($summary.bridge.port)``",
    "- Selected window: ``$($summary.bridge.windows.activeWindowId)``",
    "- Current project: ``$projectPath``",
    '',
    '| Check | Status | Detail |',
    '|---|---|---|'
)
foreach ($check in $checks) {
    $detailText = if ($null -eq $check.detail) { '' } elseif ($check.detail -is [string]) { [string]$check.detail } else { ($check.detail | ConvertTo-Json -Compress -Depth 20) }
    $detailText = $detailText.Replace('|', '\|').Replace("`r", ' ').Replace("`n", ' ')
    $summaryMarkdown += "| $($check.name) | $($check.status) | $detailText |"
}
if ($warnings.Count -gt 0) {
    $summaryMarkdown += ''
    $summaryMarkdown += '## Warnings'
    foreach ($warning in $warnings) { $summaryMarkdown += "- $warning" }
}
if ($fatalErrors.Count -gt 0) {
    $summaryMarkdown += ''
    $summaryMarkdown += '## Errors'
    foreach ($errorText in $fatalErrors) { $summaryMarkdown += "- $errorText" }
}
Set-Content -LiteralPath (Join-Path $OutputDir 'summary.md') -Value ($summaryMarkdown -join "`n") -Encoding utf8

$transcript = [ordered]@{
    schema = 'wish2care.eda-preflight-transcript/v1'
    runId = $runId
    generatedAt = [DateTimeOffset]::Now.ToString('o')
    cli = @($cliRecords)
    bridge = [ordered]@{ health = $bridge; windows = $windowsResponse; selection = $selection; probe = $bridgeProbe }
    checks = $checks
    warnings = @($warnings)
    fatalErrors = @($fatalErrors)
}
Save-Json -Path (Join-Path $OutputDir 'transcript.json') -Value $transcript

$manifestScript = Join-Path $PSScriptRoot 'collect-manifest.ps1'
try {
    & $manifestScript -EvidenceDir $OutputDir -RepositoryRoot $repoRoot -CliPath $CliPath | Out-Null
} catch {
    $fatalErrors += "Failed to create SHA-256 manifest: $($_.Exception.Message)"
    $summary.fatalErrors = @($fatalErrors)
    $summary.overallOk = $false
    Save-Json -Path (Join-Path $OutputDir 'summary.json') -Value $summary
}

$summary | ConvertTo-Json -Depth 100
if (-not $summary.overallOk) { exit 1 }
