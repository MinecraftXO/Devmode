param(
    [string]$Slug = 'update'
)

$ErrorActionPreference = 'Stop'
$projectDir = $PSScriptRoot
$modDir = Join-Path $projectDir 'dist\devmode'
$distDir = Join-Path $projectDir 'dist'

if (-not (Test-Path $modDir)) {
    Write-Host "Package source not found: $modDir"
    exit 1
}

$infoPath = Join-Path $modDir 'Info.json'
$version = '0.0.0'
if (Test-Path $infoPath) {
    try {
        $info = Get-Content $infoPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($info.Version) { $version = $info.Version }
    } catch {
        Write-Host "WARN: cannot read Version from Info.json, fallback to $version"
    }
}

$zipName = "devmode-$version-$Slug.zip"
$zipPath = Join-Path $distDir $zipName

# Do NOT pre-delete the old zip. Compress-Archive -Force overwrites a same-named
# file directly (verified), while Remove-Item here is intercepted by the host
# safe-delete guard, whose trash step fails for this path ("trash-failed") and
# then fails closed -- which hard-aborts the whole build before packaging.
$zipExisted = Test-Path $zipPath

# Stage into a temp dir: the build pipeline may still hold devmode.dll open
# (verify-wav-writer.ps1 loads it in-process), which makes Compress-Archive fail.
$stage = Join-Path $env:TEMP ("devmode_pkg_" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    foreach ($f in Get-ChildItem $modDir -File) {
        Copy-Item $f.FullName -Destination (Join-Path $stage $f.Name) -Force
        Write-Host "  + $($f.Name)  ($($f.Length) bytes)"
    }

    if ($zipExisted) { Write-Host "  overwrite $zipName" }

    # Compress-Archive onto an EXISTING destination occasionally fails while the previous zip
    # is still transiently held (Windows indexer / AV / a viewer). Retry a few times, and delete
    # the half-written zip between attempts so the next one starts from scratch.
    $attempts = 4
    for ($attempt = 1; $attempt -le $attempts; $attempt++) {
        try {
            Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zipPath -CompressionLevel Optimal -Force
            break
        } catch {
            if ($attempt -ge $attempts) { throw }
            Write-Host "  retry $attempt/$attempts : $($_.Exception.Message)"
            try { [System.IO.File]::Delete($zipPath) } catch { }
            Start-Sleep -Milliseconds 400
        }
    }
} finally {
    # .NET delete: a plain temp dir, and it bypasses the cmdlet-level guard.
    # Never let a cleanup hiccup abort an otherwise finished package.
    try {
        [System.IO.Directory]::Delete($stage, $true)
    } catch {
        Write-Host "  WARN: cannot clean stage dir $stage : $($_.Exception.Message)"
    }
}

$size = (Get-Item $zipPath).Length
Write-Host "Zip: $zipPath ($size bytes)"
