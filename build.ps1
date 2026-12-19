param(
    [string]$GameDir = 'D:\steam\steamapps\common\A Dance of Fire and Ice',
    [ValidateSet('Debug', 'Release')]
    [string]$Configuration = 'Release',
    [string]$Slug = 'update',
    [switch]$NoZip,
    [switch]$NoDeploy
)

$ErrorActionPreference = 'Stop'
$projectDir = $PSScriptRoot

& (Join-Path $projectDir 'tests\verify-game-contract.ps1') -GameDir $GameDir
dotnet build (Join-Path $projectDir 'ADOFAIMemorySwitches.csproj') `
    --configuration $Configuration `
    -p:GameDir="$GameDir"
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

& (Join-Path $projectDir 'tests\verify-wav-writer.ps1') `
    -GameDir $GameDir `
    -ModDll (Join-Path $projectDir 'dist\devmode\devmode.dll')
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

& (Join-Path $projectDir 'tests\verify-asset-resolver.ps1') `
    -LevelFile (Join-Path $GameDir 'CI-X')
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "Package: $projectDir\dist\devmode"

if (-not $NoZip) {
    # Reset first: a native child process (e.g. a trash helper inside a host file-delete guard)
    # can leave a stale nonzero $LASTEXITCODE behind, which then makes a perfectly good build
    # exit nonzero at the end -- masking the real status instead of reporting it.
    $LASTEXITCODE = 0
    & (Join-Path $projectDir 'package.ps1') -Slug $Slug
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

if (-not $NoDeploy) {
    $LASTEXITCODE = 0
    & (Join-Path $projectDir 'deploy.ps1') -GameDir $GameDir
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}
