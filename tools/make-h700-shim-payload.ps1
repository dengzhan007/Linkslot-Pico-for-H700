<#
.SYNOPSIS
    Wrap a raw A32 payload into the P4 shim container.

.DESCRIPTION
    64-byte little-endian header + payload, with CRC-32 over the header and the
    payload. The header layout and validation rules are the same ones enforced
    by platform/h700/boot/h700_shim_payload.c; this tool only produces bytes, it
    never touches a card, a device or an image.

    The load window is a board decision. This tool refuses a window that
    overlaps the 32 KiB BL33 loader extent [0x4a000000, 0x4a008000) and refuses
    a window that wraps 32-bit address space.

.PARAMETER InputPath
    Raw payload bytes (already linked for LoadAddress).

.PARAMETER OutputPath
    Container file to write.

.PARAMETER LoadAddress
    Physical address the payload was linked for. Must be 4-byte aligned.

.PARAMETER EntryAddress
    Entry point inside the payload. Must be 4-byte aligned and inside
    [LoadAddress, LoadAddress + payload size).

.PARAMETER ApiVersion
    Payload/shim ABI version. The current loader accepts only 1.

.PARAMETER Arch
    1 = ARMv7-A (A32). This is the only architecture the current loader accepts.

.PARAMETER Force
    Overwrite OutputPath if it already exists.

.EXAMPLE
    .\make-h700-shim-payload.ps1 -InputPath lk-payload.bin -OutputPath shim-payload.bin -LoadAddress 0x50000000 -EntryAddress 0x50000000
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InputPath,
    [Parameter(Mandatory = $true)][string]$OutputPath,
    [Parameter(Mandatory = $true)][uint32]$LoadAddress,
    [Parameter(Mandatory = $true)][uint32]$EntryAddress,
    [uint32]$ApiVersion = 1,
    [uint32]$Arch = 1,
    [string]$ManifestPath = '',
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$HeaderSize = 64
$Magic = [uint32]0x31594150
$LoaderBase = [uint64]0x4a000000
$LoaderEnd = [uint64]0x4a008000

if (-not (Test-Path -LiteralPath $InputPath -PathType Leaf)) {
    throw "input not found: $InputPath"
}
$inputFull = (Resolve-Path -LiteralPath $InputPath).Path
$outputFull = [System.IO.Path]::GetFullPath($OutputPath)
if ($inputFull -eq $outputFull) {
    throw "output must not overwrite the input payload"
}
if ((Test-Path -LiteralPath $outputFull) -and -not $Force) {
    throw "output exists (use -Force): $outputFull"
}

$payload = [System.IO.File]::ReadAllBytes($inputFull)
$size = $payload.Length
if ($size -le 0) { throw "payload is empty" }
if (($size % 4) -ne 0) { throw "payload size must be a multiple of 4 bytes (got $size)" }
if ([uint64]$size -gt ([uint64]0xFFFFFFFFL - [uint64]$HeaderSize)) {
    throw "payload is too large for the 32-bit container"
}
if (($LoadAddress % 4) -ne 0) { throw "load address must be 4-byte aligned" }
if (($EntryAddress % 4) -ne 0) { throw "entry address must be 4-byte aligned" }

$windowEnd = [uint64]$LoadAddress + [uint64]$size
if ($windowEnd -gt [uint64]0x100000000) { throw "load window wraps 32-bit address space" }
if (([uint64]$LoadAddress -lt $LoaderEnd) -and ($windowEnd -gt $LoaderBase)) {
    throw "load window overlaps the BL33 loader extent [0x4a000000,0x4a008000)"
}
if (([uint64]$EntryAddress -lt [uint64]$LoadAddress) -or ([uint64]$EntryAddress -ge $windowEnd)) {
    throw "entry address must lie inside [load, load + size)"
}
if ($ApiVersion -eq 0) { throw "api version must be non-zero" }
if ($Arch -eq 0) { throw "architecture must be non-zero" }

$crcSource = @(
    'public static class H700ShimCrc32'
    '{'
    '    public static uint Compute(byte[] data, int offset, int count)'
    '    {'
    '        uint crc = 0xFFFFFFFFu;'
    '        for (int i = 0; i < count; i++) {'
    '            crc ^= data[offset + i];'
    '            for (int bit = 0; bit < 8; bit++)'
    '                crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));'
    '        }'
    '        return crc ^ 0xFFFFFFFFu;'
    '    }'
    '}'
) -join [Environment]::NewLine
if (-not ('H700ShimCrc32' -as [type])) {
    Add-Type -TypeDefinition $crcSource
}

function Set-Le32([byte[]]$buffer, [int]$offset, [uint32]$value) {
    $buffer[$offset + 0] = [byte]($value -band 0xFF)
    $buffer[$offset + 1] = [byte](($value -shr 8) -band 0xFF)
    $buffer[$offset + 2] = [byte](($value -shr 16) -band 0xFF)
    $buffer[$offset + 3] = [byte](($value -shr 24) -band 0xFF)
}

$payloadCrc = [H700ShimCrc32]::Compute($payload, 0, $size)

$header = New-Object 'byte[]' $HeaderSize
Set-Le32 $header 0  $Magic
Set-Le32 $header 4  ([uint32]$HeaderSize)
Set-Le32 $header 8  $ApiVersion
Set-Le32 $header 12 $Arch
Set-Le32 $header 16 $LoadAddress
Set-Le32 $header 20 ([uint32]$size)
Set-Le32 $header 24 $EntryAddress
Set-Le32 $header 28 ([uint32]0)
Set-Le32 $header 32 $payloadCrc
Set-Le32 $header 36 ([uint32]0)
for ($i = 40; $i -lt $HeaderSize; $i += 4) { Set-Le32 $header $i ([uint32]0) }

$headerCrc = [H700ShimCrc32]::Compute($header, 0, $HeaderSize)
Set-Le32 $header 28 $headerCrc

$stream = [System.IO.File]::Open($outputFull, [System.IO.FileMode]::Create, [System.IO.FileAccess]::Write)
try {
    $stream.Write($header, 0, $HeaderSize)
    $stream.Write($payload, 0, $size)
} finally {
    $stream.Dispose()
}

$manifestFull = ''
if ($ManifestPath -ne '') {
    $manifestFull = [System.IO.Path]::GetFullPath($ManifestPath)
    if (Test-Path -LiteralPath $manifestFull) {
        if (-not $Force) { throw "manifest exists (use -Force): $manifestFull" }
    }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $containerBytes = [System.IO.File]::ReadAllBytes($outputFull)
        $containerHash = ([System.BitConverter]::ToString($sha.ComputeHash($containerBytes)) -replace '-', '').ToLowerInvariant()
        $payloadHash = ([System.BitConverter]::ToString($sha.ComputeHash($payload)) -replace '-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
    $manifest = [ordered]@{
        schema          = 'h700-shim-payload-manifest-v1'
        tool            = 'tools/make-h700-shim-payload.ps1'
        container       = [ordered]@{ file = [System.IO.Path]::GetFileName($outputFull); bytes = [int64]($HeaderSize + $size); sha256 = $containerHash }
        payload         = [ordered]@{ file = [System.IO.Path]::GetFileName($inputFull); bytes = [int64]$size; sha256 = $payloadHash }
        header_crc32    = ('0x{0:x8}' -f $headerCrc)
        payload_crc32   = ('0x{0:x8}' -f $payloadCrc)
        api_version     = $ApiVersion
        arch            = $Arch
        load_address    = ('0x{0:x8}' -f $LoadAddress)
        entry_address   = ('0x{0:x8}' -f $EntryAddress)
        limits          = [ordered]@{ executed = $false; device_io_performed = $false; installable = $false }
    }
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $manifestFull -Encoding utf8
}

[pscustomobject]@{
    OutputPath   = $outputFull
    OutputBytes  = [int64]($HeaderSize + $size)
    PayloadBytes = [int64]$size
    LoadAddress  = ('0x{0:x8}' -f $LoadAddress)
    EntryAddress = ('0x{0:x8}' -f $EntryAddress)
    ApiVersion   = $ApiVersion
    Arch         = $Arch
    HeaderCrc32  = ('0x{0:x8}' -f $headerCrc)
    PayloadCrc32 = ('0x{0:x8}' -f $payloadCrc)
    ManifestPath = $manifestFull
} | Format-List