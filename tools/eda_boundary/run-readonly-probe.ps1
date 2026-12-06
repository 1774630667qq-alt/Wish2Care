[CmdletBinding()]
param(
    [string]$CliPath = 'E:\lceda-pro\lceda-pro.exe',
    [string]$OutputDir = '',
    [string]$ValidFormatFile = 'C:\Users\17746\Documents\LCEDA-Pro\projects\Wish2Care CLI Probe 20261206\sch\Schematic1\P1.esch2',
    [string]$InvalidFormatFile = '',
    [ValidateRange(1, 120)][int]$CommandTimeoutSeconds = 30,
    [switch]$FailOnCheck
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$evidenceRoot = (Resolve-Path -LiteralPath (Join-Path $repoRoot 'artifacts\eda_boundary_probe')).Path
$runId = Get-Date -Format 'yyyyMMdd-HHmmss-fff'

function Test-UnderRoot {
    param([string]$Path, [string]$Root)
    $fullPath = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    $fullRoot = [System.IO.Path]::GetFullPath($Root).TrimEnd('\')
    return $fullPath.StartsWith($fullRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)
}

function Resolve-OutputPath {
    param([string]$Path)
    if ([System.IO.Path]::IsPathRooted($Path)) { return [System.IO.Path]::GetFullPath($Path) }
    if ($Path -match '^(?:artifacts[\\/])') { return [System.IO.Path]::GetFullPath((Join-Path $repoRoot $Path)) }
    return [System.IO.Path]::GetFullPath((Join-Path $evidenceRoot $Path))
}

function Save-Json {
    param([string]$Path, $Value)
    $Value | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $Path -Encoding utf8
}

function Get-PropertyValue {
    param($Object, [string]$Name, $Default = $null)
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

function ConvertTo-ProcessArgumentString {
    param([string[]]$Arguments)
    $parts = foreach ($argument in $Arguments) {
        if ($null -eq $argument -or $argument.Length -eq 0) { '""'; continue }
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

if (-not (Test-Path -LiteralPath $CliPath -PathType Leaf)) { throw "CLI not found: $CliPath" }
if ([string]::IsNullOrWhiteSpace($InvalidFormatFile)) { $InvalidFormatFile = Join-Path $evidenceRoot 'invalid.epcb2' }
if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $OutputDir = Join-Path $evidenceRoot ('readonly-rerun-' + $runId)
} else {
    $OutputDir = Resolve-OutputPath $OutputDir
}
if (-not (Test-UnderRoot -Path $OutputDir -Root $evidenceRoot)) { throw "OutputDir must stay under $evidenceRoot" }
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

function Invoke-ProcessCapture {
    param([string]$Name, [string[]]$Arguments)
    $stdoutPath = Join-Path $OutputDir ($Name + '.stdout')
    $stderrPath = Join-Path $OutputDir ($Name + '.stderr')
    $process = $null
    $started = $false
    $timedOut = $false
    $exitCode = $null
    $stdout = ''
    $stderr = ''
    $errorText = $null
    $startedAt = [DateTimeOffset]::Now
    try {
        $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
        $startInfo.FileName = $CliPath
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
        if (-not $started) { throw "Unable to start process: $CliPath" }
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($CommandTimeoutSeconds * 1000)) {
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
    if ($timedOut -and [string]::IsNullOrWhiteSpace($errorText)) { $errorText = "Timed out after $CommandTimeoutSeconds seconds" }
    Set-Content -LiteralPath $stdoutPath -Value $stdout -Encoding utf8
    Set-Content -LiteralPath $stderrPath -Value $stderr -Encoding utf8
    $response = $null
    $parseError = $null
    if (-not [string]::IsNullOrWhiteSpace($stdout)) {
        try { $response = $stdout | ConvertFrom-Json } catch { $parseError = $_.Exception.Message }
    }
    [ordered]@{
        name = $Name
        file = $CliPath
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

function New-SkippedRecord {
    param([string]$Name, [string[]]$Arguments, [string]$Reason)
    $record = [ordered]@{
        name = $Name
        file = $CliPath
        arguments = @($Arguments)
        startedAt = $null
        finishedAt = $null
        started = $false
        exitCode = $null
        timedOut = $false
        error = $null
        parseError = $null
        skipReason = $Reason
        stdoutPath = $null
        stderrPath = $null
        stdoutBytes = 0
        stderrBytes = 0
        response = $null
    }
    Save-Json -Path (Join-Path $OutputDir ($Name + '.json')) -Value $record
    return $record
}

function Invoke-ProbeCommand {
    param([hashtable]$Spec)
    if ($Spec.ContainsKey('skipReason')) { return New-SkippedRecord -Name $Spec.name -Arguments $Spec.arguments -Reason $Spec.skipReason }
    $record = Invoke-ProcessCapture -Name $Spec.name -Arguments $Spec.arguments
    Save-Json -Path (Join-Path $OutputDir ($Spec.name + '.json')) -Value $record
    return $record
}

$specs = @(
    @{ name = '01-help'; arguments = @('--help'); expectation = 'help' },
    @{ name = '02-doctor'; arguments = @('doctor'); expectation = 'top' },
    @{ name = '03-mode-query'; arguments = @('mode', 'query'); expectation = 'top' },
    @{ name = '04-session-list'; arguments = @('session', 'list'); expectation = 'top' },
    @{ name = '05-api-search'; arguments = @('doc', 'api', '--search', 'createBoard'); expectation = 'top' },
    @{ name = '06-format-search'; arguments = @('doc', 'format', '--search', 'DOCHEAD'); expectation = 'top' }
)
if (Test-Path -LiteralPath $ValidFormatFile -PathType Leaf) {
    $specs += @{ name = '07-valid-format'; arguments = @('format', 'validate', '--file', $ValidFormatFile); expectation = 'valid-format' }
} else {
    $specs += @{ name = '07-valid-format'; arguments = @('format', 'validate', '--file', $ValidFormatFile); expectation = 'skip'; skipReason = "Valid format file not found: $ValidFormatFile" }
}
if (Test-Path -LiteralPath $InvalidFormatFile -PathType Leaf) {
    $specs += @{ name = '08-invalid-format'; arguments = @('format', 'validate', '--file', $InvalidFormatFile); expectation = 'invalid-format' }
} else {
    $specs += @{ name = '08-invalid-format'; arguments = @('format', 'validate', '--file', $InvalidFormatFile); expectation = 'skip'; skipReason = "Invalid format fixture not found: $InvalidFormatFile" }
}

$records = @{}
$checks = @()
$warnings = @()
foreach ($spec in $specs) {
    $record = Invoke-ProbeCommand -Spec $spec
    $records[$spec.name] = $record
    $status = 'fail'
    $actual = [ordered]@{
        started = ConvertTo-Boolean (Get-PropertyValue $record 'started')
        exitCode = Get-PropertyValue $record 'exitCode'
        timedOut = ConvertTo-Boolean (Get-PropertyValue $record 'timedOut')
        topLevelOk = Get-PropertyValue (Get-PropertyValue $record 'response') 'ok'
        businessOk = Get-PropertyValue (Get-PropertyValue (Get-PropertyValue $record 'response') 'value') 'ok'
        stdoutBytes = [int](Get-PropertyValue $record 'stdoutBytes' 0)
        parseError = Get-PropertyValue $record 'parseError'
        skipped = -not (ConvertTo-Boolean (Get-PropertyValue $record 'started')) -and $null -ne (Get-PropertyValue $record 'skipReason')
    }
    switch ($spec.expectation) {
        'help' {
            if ($actual.exitCode -eq 0 -and -not $actual.timedOut -and $actual.stdoutBytes -gt 0) { $status = 'pass' }
        }
        'top' {
            if ($actual.exitCode -eq 0 -and -not $actual.timedOut -and $actual.topLevelOk -eq $true) { $status = 'pass' }
        }
        'valid-format' {
            if ($actual.exitCode -eq 0 -and $actual.topLevelOk -eq $true -and $actual.businessOk -eq $true) { $status = 'pass' }
        }
        'invalid-format' {
            if ($actual.exitCode -eq 0 -and $actual.topLevelOk -eq $true -and $actual.businessOk -eq $false) { $status = 'pass' }
        }
        'skip' {
            $status = 'skip'
            $warnings += [string]$spec.skipReason
        }
    }
    $checks += [ordered]@{
        name = $spec.name
        expectation = $spec.expectation
        status = $status
        ok = ($status -ne 'fail')
        arguments = @($spec.arguments)
        record = Join-Path $OutputDir ($spec.name + '.json')
        actual = $actual
    }
}

$cliFile = Get-Item -LiteralPath $CliPath
$blockingChecks = @($checks | Where-Object { $_.status -eq 'fail' -or ($FailOnCheck -and $_.status -eq 'skip') })
$overallOk = $blockingChecks.Count -eq 0
$summary = [ordered]@{
    schema = 'wish2care.eda-readonly-probe/v1'
    runId = $runId
    generatedAt = [DateTimeOffset]::Now.ToString('o')
    repository = $repoRoot
    cli = [ordered]@{
        path = $cliFile.FullName
        productVersion = $cliFile.VersionInfo.ProductVersion
        fileVersion = $cliFile.VersionInfo.FileVersion
        sha256 = (Get-FileHash -LiteralPath $cliFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    inputs = [ordered]@{
        validFormatFile = $ValidFormatFile
        invalidFormatFile = $InvalidFormatFile
        commandTimeoutSeconds = $CommandTimeoutSeconds
        failOnCheck = [bool]$FailOnCheck
    }
    checks = @($checks)
    warnings = @($warnings)
    overallOk = $overallOk
}
Save-Json -Path (Join-Path $OutputDir 'summary.json') -Value $summary

$markdown = @(
    '# Wish2Care read-only EDA probe',
    '',
    "- Run: ``$runId``",
    "- Result: **$(if ($overallOk) { 'PASS' } else { 'FAIL' })**",
    "- CLI: ``$($cliFile.FullName)`` ($($cliFile.VersionInfo.ProductVersion))",
    '',
    '| Check | Expected | Status |',
    '|---|---|---|'
)
foreach ($check in $checks) { $markdown += "| $($check.name) | $($check.expectation) | $($check.status) |" }
if ($warnings.Count -gt 0) {
    $markdown += ''
    $markdown += '## Warnings'
    foreach ($warning in $warnings) { $markdown += "- $warning" }
}
Set-Content -LiteralPath (Join-Path $OutputDir 'summary.md') -Value ($markdown -join "`n") -Encoding utf8

$transcript = [ordered]@{
    schema = 'wish2care.eda-readonly-probe-transcript/v1'
    runId = $runId
    generatedAt = [DateTimeOffset]::Now.ToString('o')
    commands = @($records.Values)
    checks = @($checks)
    warnings = @($warnings)
}
Save-Json -Path (Join-Path $OutputDir 'transcript.json') -Value $transcript

& (Join-Path $PSScriptRoot 'collect-manifest.ps1') -EvidenceDir $OutputDir -RepositoryRoot $repoRoot -CliPath $CliPath | Out-Null
$summary | ConvertTo-Json -Depth 100
if ($FailOnCheck -and -not $overallOk) { exit 1 }
