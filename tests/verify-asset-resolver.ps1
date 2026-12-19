param(
    [string]$LevelFile = 'D:\steam\steamapps\common\A Dance of Fire and Ice\CI-X',
    [string]$ExtraAssetDir = 'C:\Users\miden\Downloads\CI-TX_REINCARNATION\CI-TX_REINCARNATION',
    [int]$ExpectImages = 302
)

# Regression guard for the v2.49.4 fix ("some decoration images have the wrong size").
#
# Background: the official level CI-X ships as a single extension-less JSON file sitting
# next to the game executable, while its 302 images and the song live in a separate
# download folder. v2.49.3 cleared GCS.internalLevelName, which also switched off the
# built-in Resources path that official levels used to load their textures from. Result:
# a converted level carried zero images, the game fell back to the placeholder sprite,
# and every decoration that used the official scale (tuned to the real tiny textures)
# rendered at a wildly wrong size.
#
# This runs the module's own AssetPathResolver (compiled straight from src/, no copy)
# against the real level and the real asset folder. It must resolve all 302 images.

$ErrorActionPreference = 'Stop'
$projectDir = Split-Path -Parent $PSScriptRoot
$harness = Join-Path $projectDir 'tests\asset-resolver-harness\AssetResolverHarness.csproj'

if (-not (Test-Path $LevelFile)) {
    Write-Host "Skip asset-resolver check: level file not found at $LevelFile"
    exit 0
}

if (-not (Test-Path $ExtraAssetDir)) {
    Write-Host "Skip asset-resolver check: extra asset dir not found at $ExtraAssetDir"
    exit 0
}

dotnet run --project $harness -c Release -- $LevelFile $ExtraAssetDir $ExpectImages
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host 'Asset resolver verified: every referenced official-level image resolves from the extra asset folder.'
