# Download the pinned tool suite into this checkout. No driver or PATH changes.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Tools = Join-Path $Root '.tools'
$Archive = 'oss-cad-suite-windows-x64-20261227.tgz'
$Digest = 'd20e66824d8a1a640cf54fc8fa19aa60994e2946f094ad198574625d772fb9e5'
$Source = "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-12-27/$Archive"
$Path = Join-Path $Tools $Archive
New-Item -ItemType Directory -Path $Tools -Force | Out-Null
if (-not (Test-Path -LiteralPath $Path)) {
    Write-Host "Downloading $Archive"
    curl.exe --fail --show-error --location --retry 3 --output $Path $Source
    if ($LASTEXITCODE) { throw 'OSS CAD Suite download failed' }
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash -ne $Digest) {
    throw "Digest mismatch for $Path"
}
if (-not (Test-Path -LiteralPath (Join-Path $Tools 'oss-cad-suite\bin\yosys.exe'))) {
    tar.exe -xzf $Path -C $Tools
    if ($LASTEXITCODE) { throw 'OSS CAD Suite extraction failed' }
}
& (Join-Path $Tools 'oss-cad-suite\bin\yosys.exe') -V
if ($LASTEXITCODE) { throw 'Yosys version check failed' }
