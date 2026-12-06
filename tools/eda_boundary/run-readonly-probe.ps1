[CmdletBinding()]
param(
    [string]$CliPath = 'E:\lceda-pro\lceda-pro.exe',
    [string]$OutputDir = ''
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $CliPath -PathType Leaf)) { throw "CLI not found: $CliPath" }
if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $OutputDir = Join-Path (Join-Path $PSScriptRoot '..\..\artifacts\eda_boundary_probe') "readonly-rerun-$stamp"
}
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

function Run-ReadOnly([string]$Name, [string]$ArgumentLine) {
    $stdoutPath = Join-Path $OutputDir ($Name + '.stdout')
    $stderrPath = Join-Path $OutputDir ($Name + '.stderr')
    $process = Start-Process -FilePath $CliPath -ArgumentList $ArgumentLine -PassThru `
        -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
    $finished = $process.WaitForExit(30000)
    if (-not $finished) {
        Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
        Add-Content -LiteralPath $stderrPath -Value "`nTIMEOUT after 30 seconds"
    }
}

Run-ReadOnly '01-help' '--help'
Run-ReadOnly '02-doctor' 'doctor'
Run-ReadOnly '03-mode-query' 'mode query'
Run-ReadOnly '04-session-list' 'session list'
Run-ReadOnly '05-api-search' 'doc api --search createBoard'
Run-ReadOnly '06-format-search' 'doc format --search DOCHEAD'
Run-ReadOnly '07-valid-format' 'format validate --file "C:\Users\17746\Documents\LCEDA-Pro\projects\Wish2Care CLI Probe 20261206\sch\Schematic1\P1.esch2"'
Run-ReadOnly '08-invalid-format' 'format validate --file "E:\Wish2Care\artifacts\eda_boundary_probe\invalid.epcb2"'

$manifest = Get-ChildItem -LiteralPath $OutputDir -File | Select-Object Name, Length, LastWriteTime
$manifest | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $OutputDir 'manifest.json') -Encoding UTF8
$summary = foreach ($name in @('01-help', '02-doctor', '03-mode-query', '04-session-list', '05-api-search', '06-format-search', '07-valid-format', '08-invalid-format')) {
    $stdoutPath = Join-Path $OutputDir ($name + '.stdout')
    $raw = Get-Content -LiteralPath $stdoutPath -Raw -ErrorAction SilentlyContinue
    $response = $null
    if (-not [string]::IsNullOrWhiteSpace($raw)) { try { $response = $raw | ConvertFrom-Json } catch {} }
    $topLevel = if ($null -ne $response) { $response.ok } elseif ($raw -match '"ok"\s*:\s*true') { $true } else { $null }
    $business = if ($null -ne $response -and $null -ne $response.value -and $response.value.PSObject.Properties.Name -contains 'ok') { $response.value.ok } elseif ($raw -match '"value"\s*:\s*\{\s*"ok"\s*:\s*true') { $true } elseif ($raw -match '"value"\s*:\s*\{\s*"ok"\s*:\s*false') { $false } else { $null }
    [ordered]@{
        name = $name
        topLevelOk = $topLevel
        businessOk = $business
    }
}
[ordered]@{
    generatedAt = (Get-Date).ToString('o')
    cli = $CliPath
    outputDir = (Resolve-Path -LiteralPath $OutputDir).Path
    checks = @($summary)
    interpretation = @('valid format: topLevelOk=true and businessOk=true', 'invalid format: topLevelOk=true and businessOk=false')
} | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath (Join-Path $OutputDir 'summary.json') -Encoding UTF8
Write-Output ((Resolve-Path -LiteralPath $OutputDir).Path)
