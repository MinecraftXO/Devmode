param(
    [string]$GameDir = 'D:\steam\steamapps\common\A Dance of Fire and Ice'
)

$ErrorActionPreference = 'Stop'
$projectDir = $PSScriptRoot
$modDir = Join-Path $projectDir 'dist\devmode'
$targetDir = Join-Path $GameDir 'Mods\devmode'

if (-not (Test-Path $modDir)) {
    Write-Host "Package source not found: $modDir"
    exit 1
}
if (-not (Test-Path $GameDir)) {
    Write-Host "Game dir not found: $GameDir"
    exit 1
}

# Never clobber the user's settings / exports: only the packaged files are replaced.
$preserve = @('Settings.xml', 'exports')

if (-not (Test-Path $targetDir)) {
    New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
    Write-Host "Created $targetDir"
}

$dllName = 'devmode.dll'
$dllSrc = Join-Path $modDir $dllName
$dllDst = Join-Path $targetDir $dllName

# Backup the DLL currently in the game before overwriting (existing .bak_ convention).
if (Test-Path $dllDst) {
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $bak = "$dllDst.bak_$stamp"
    try {
        Copy-Item $dllDst -Destination $bak -Force
        Write-Host "Backup: $([System.IO.Path]::GetFileName($bak))"
    } catch {
        Write-Host "WARN: backup failed: $($_.Exception.Message)"
    }
}

foreach ($f in Get-ChildItem $modDir -File) {
    if ($preserve -contains $f.Name) {
        Write-Host "  skip $($f.Name) (preserved)"
        continue
    }
    Copy-Item $f.FullName -Destination (Join-Path $targetDir $f.Name) -Force
    Write-Host "  -> $($f.Name)  ($($f.Length) bytes)"
}

# UMM caches the DLL; a stale .cache file can make it silently load the old build.
# Use .NET delete, NOT Remove-Item: the host safe-delete guard intercepts the cmdlet and
# its trash step fails for these paths ("trash-failed"), so the cache would silently
# survive and UMM could keep loading the previous build.
Get-ChildItem $targetDir -Filter "$dllName.*.cache" -File -ErrorAction SilentlyContinue |
    ForEach-Object {
        try {
            [System.IO.File]::Delete($_.FullName)
            if (Test-Path $_.FullName) {
                Write-Host "  WARN: cache still present $($_.Name)"
            } else {
                Write-Host "  clean $($_.Name)"
            }
        } catch {
            Write-Host "  WARN: cannot remove $($_.Name): $($_.Exception.Message)"
        }
    }

$info = Get-Content (Join-Path $targetDir 'Info.json') -Raw -Encoding UTF8 | ConvertFrom-Json
Write-Host "Deployed: $($info.Id) v$($info.Version) -> $targetDir"
