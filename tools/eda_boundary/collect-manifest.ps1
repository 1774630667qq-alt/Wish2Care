[CmdletBinding()]
param(
    [string]$EvidenceDir = 'E:\Wish2Care\artifacts\eda_boundary_probe\readonly-rerun-ps-final4',
    [string]$OutputPath = ''
)

$ErrorActionPreference = 'Stop'
$evidence = (Resolve-Path -LiteralPath $EvidenceDir).Path
if ([string]::IsNullOrWhiteSpace($OutputPath)) { $OutputPath = Join-Path $evidence 'sha256-manifest.json' }

$files = Get-ChildItem -LiteralPath $evidence -File | Where-Object { $_.Name -ne 'sha256-manifest.json' } | Sort-Object FullName | ForEach-Object {
    $hash = Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256
    [ordered]@{
        path = $_.FullName.Substring($evidence.Length + 1)
        bytes = $_.Length
        sha256 = $hash.Hash.ToLowerInvariant()
    }
}

$gitCommit = (& git -C 'E:\Wish2Care' rev-parse HEAD 2>$null)
$client = Get-Item -LiteralPath 'E:\lceda-pro\lceda-pro.exe'
$manifest = [ordered]@{
    generatedAt = (Get-Date).ToString('o')
    repository = 'E:\Wish2Care'
    gitCommit = ($gitCommit | Select-Object -First 1)
    cli = [ordered]@{
        path = $client.FullName
        productVersion = $client.VersionInfo.ProductVersion
        fileVersion = $client.VersionInfo.FileVersion
        length = $client.Length
        sha256 = (Get-FileHash -LiteralPath $client.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    evidenceRoot = $evidence
    files = @($files)
}
$manifest | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $OutputPath -Encoding UTF8
Write-Output $OutputPath
