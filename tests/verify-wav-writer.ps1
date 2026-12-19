param(
    [string]$GameDir = 'D:\steam\steamapps\common\A Dance of Fire and Ice',
    [string]$ModDll = (Join-Path $PSScriptRoot '..\dist\devmode\devmode.dll')
)

$ErrorActionPreference = 'Stop'
$managedDir = Join-Path $GameDir 'A Dance of Fire and Ice_Data\Managed'
$ummDir = Join-Path $managedDir 'UnityModManager'
foreach ($assemblyPath in @(
    (Join-Path $managedDir 'UnityEngine.CoreModule.dll'),
    (Join-Path $managedDir 'UnityEngine.AudioModule.dll'),
    (Join-Path $managedDir 'UnityEngine.IMGUIModule.dll'),
    (Join-Path $ummDir '0Harmony.dll'),
    (Join-Path $ummDir 'UnityModManager.dll')
)) {
    [void][System.Reflection.Assembly]::LoadFrom($assemblyPath)
}

$assembly = [System.Reflection.Assembly]::LoadFrom((Resolve-Path $ModDll))
$type = $assembly.GetType('ADOFAIMemorySwitches.AudioClipWavExporter', $true)
$method = $type.GetMethod(
    'WriteFromSamples',
    [System.Reflection.BindingFlags]::Static -bor [System.Reflection.BindingFlags]::NonPublic)
if ($null -eq $method) {
    throw 'Missing AudioClipWavExporter.WriteFromSamples test seam.'
}

[string]$wavPath = Join-Path ([IO.Path]::GetTempPath()) ('devmode-wav-' + [Guid]::NewGuid().ToString('N') + '.wav')
try {
    [single[]]$samples = @(-1.0, 0.0, 0.5, 1.0)
    [object[]]$invokeArguments = [object[]]::new(4)
    $invokeArguments[0] = [string]$wavPath
    $invokeArguments[1] = [int]2
    $invokeArguments[2] = [int]8000
    $invokeArguments[3] = [single[]]$samples
    [void]$method.Invoke($null, $invokeArguments)

    $stream = [IO.File]::OpenRead($wavPath)
    $reader = [IO.BinaryReader]::new($stream)
    try {
        $ascii = [Text.Encoding]::ASCII
        if ($ascii.GetString($reader.ReadBytes(4)) -ne 'RIFF') { throw 'Invalid RIFF signature.' }
        if ($reader.ReadUInt32() -ne 44) { throw 'Invalid RIFF size.' }
        if ($ascii.GetString($reader.ReadBytes(4)) -ne 'WAVE') { throw 'Invalid WAVE signature.' }
        if ($ascii.GetString($reader.ReadBytes(4)) -ne 'fmt ') { throw 'Invalid fmt signature.' }
        if ($reader.ReadUInt32() -ne 16) { throw 'Invalid fmt chunk size.' }
        if ($reader.ReadUInt16() -ne 1) { throw 'WAV is not PCM.' }
        if ($reader.ReadUInt16() -ne 2) { throw 'Invalid channel count.' }
        if ($reader.ReadUInt32() -ne 8000) { throw 'Invalid sample rate.' }
        if ($reader.ReadUInt32() -ne 32000) { throw 'Invalid byte rate.' }
        if ($reader.ReadUInt16() -ne 4) { throw 'Invalid block alignment.' }
        if ($reader.ReadUInt16() -ne 16) { throw 'Invalid bits per sample.' }
        if ($ascii.GetString($reader.ReadBytes(4)) -ne 'data') { throw 'Invalid data signature.' }
        if ($reader.ReadUInt32() -ne 8) { throw 'Invalid PCM data size.' }
        [int[]]$expected = @(-32768, 0, 16384, 32767)
        foreach ($value in $expected) {
            if ($reader.ReadInt16() -ne $value) { throw "Unexpected PCM16 sample; expected $value." }
        }
        if ($stream.Position -ne $stream.Length -or $stream.Length -ne 52) {
            throw "Unexpected WAV file length: $($stream.Length)"
        }
    }
    finally {
        $reader.Dispose()
        $stream.Dispose()
    }

    Write-Host 'PCM16 WAV writer verified with stereo synthetic samples.'
}
finally {
    if (Test-Path -LiteralPath $wavPath) {
        Remove-Item -LiteralPath $wavPath -Force
    }
}