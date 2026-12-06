[CmdletBinding()]
param(
    [string]$EvidenceDir = '',
    [string]$OutputPath = '',
    [string]$RepositoryRoot = '',
    [string]$CliPath = ''
)

$ErrorActionPreference = 'Stop'
$scriptRepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path

function Save-Json {
    param([string]$Path, $Value)
    $Value | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $Path -Encoding utf8
}

if ([string]::IsNullOrWhiteSpace($RepositoryRoot)) { $RepositoryRoot = $scriptRepoRoot }
$RepositoryRoot = (Resolve-Path -LiteralPath $RepositoryRoot).Path
$probeRoot = (Resolve-Path -LiteralPath (Join-Path $RepositoryRoot 'artifacts\eda_boundary_probe')).Path

function Test-UnderRoot {
    param([string]$Path, [string]$Root)
    $fullPath = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    $fullRoot = [System.IO.Path]::GetFullPath($Root).TrimEnd('\')
    return $fullPath.StartsWith($fullRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)
}

function Get-RelativePathCompat {
    param([string]$Root, [string]$Path)
    $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $pathFull = [System.IO.Path]::GetFullPath($Path)
    if ($pathFull.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $pathFull.Substring($rootFull.Length).Replace('\', '/')
    }
    # This branch is defensive; all evidence files are expected under Root.
    $rootUri = New-Object System.Uri($rootFull)
    $pathUri = New-Object System.Uri($pathFull)
    return [System.Uri]::UnescapeDataString($rootUri.MakeRelativeUri($pathUri).ToString())
}

if ([string]::IsNullOrWhiteSpace($EvidenceDir)) {
    $latest = Get-ChildItem -LiteralPath $probeRoot -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($null -eq $latest) { throw "No evidence directory found under $probeRoot" }
    $EvidenceDir = $latest.FullName
} elseif (-not [System.IO.Path]::IsPathRooted($EvidenceDir)) {
    $EvidenceDir = Join-Path $RepositoryRoot $EvidenceDir
}
$evidence = (Resolve-Path -LiteralPath $EvidenceDir).Path
if (-not (Test-UnderRoot -Path $evidence -Root $probeRoot)) { throw "EvidenceDir must stay under $probeRoot" }

if ([string]::IsNullOrWhiteSpace($OutputPath)) { $OutputPath = Join-Path $evidence 'sha256-manifest.json' }
elseif (-not [System.IO.Path]::IsPathRooted($OutputPath)) { $OutputPath = Join-Path $evidence $OutputPath }
$OutputPath = [System.IO.Path]::GetFullPath($OutputPath)
if (-not (Test-UnderRoot -Path $OutputPath -Root $evidence)) { throw "OutputPath must stay under $evidence" }

if ([string]::IsNullOrWhiteSpace($CliPath)) { $CliPath = 'E:\lceda-pro\lceda-pro.exe' }
$client = $null
if (Test-Path -LiteralPath $CliPath -PathType Leaf) { $client = Get-Item -LiteralPath $CliPath }

$manifestPath = [System.IO.Path]::GetFullPath($OutputPath)
$files = Get-ChildItem -LiteralPath $evidence -Recurse -File | Where-Object {
    [System.IO.Path]::GetFullPath($_.FullName) -ne $manifestPath
} | Sort-Object FullName | ForEach-Object {
    $hash = Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256
    [ordered]@{
        path = Get-RelativePathCompat -Root $evidence -Path $_.FullName
        bytes = $_.Length
        sha256 = $hash.Hash.ToLowerInvariant()
    }
}

$gitCommit = (& git -C $RepositoryRoot rev-parse HEAD 2>$null | Select-Object -First 1)
$gitStatus = @(& git -C $RepositoryRoot status --short 2>$null)
$manifest = [ordered]@{
    schema = 'wish2care.sha256-manifest/v1'
    generatedAt = [DateTimeOffset]::Now.ToString('o')
    repository = $RepositoryRoot
    gitCommit = if ($null -eq $gitCommit) { $null } else { [string]$gitCommit }
    gitDirty = ($gitStatus.Count -gt 0)
    gitStatus = $gitStatus
    cli = if ($null -eq $client) {
        [ordered]@{ path = $CliPath; available = $false }
    } else {
        [ordered]@{
            path = $client.FullName
            available = $true
            productVersion = $client.VersionInfo.ProductVersion
            fileVersion = $client.VersionInfo.FileVersion
            length = $client.Length
            sha256 = (Get-FileHash -LiteralPath $client.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
    evidenceRoot = $evidence
    files = @($files)
}

Save-Json -Path $OutputPath -Value $manifest
Write-Output $OutputPath
