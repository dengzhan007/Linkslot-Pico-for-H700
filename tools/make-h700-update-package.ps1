<#
.SYNOPSIS
    Wrap a P4 shim container into a UPD1 update package.

.DESCRIPTION
    Layout: 64-byte UPD1 header followed by the container bytes.

        0  magic        0x31445055 ("UPD1")
        4  header_size  64
        8  format       1
       12  payload_off  64
       16  payload_len
       20  sha256[32]   over the container bytes
       52  flags        must stay 0 (L1 integrity; signatures are reserved)
       56  reserved

.PARAMETER ContainerPath
    Container produced by make-h700-shim-payload.ps1.

.PARAMETER OutputPath
    Package to write.

.PARAMETER Force
    Overwrite an existing package.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ContainerPath,
    [Parameter(Mandatory = $true)][string]$OutputPath,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $ContainerPath -PathType Leaf)) {
    throw "container not found: $ContainerPath"
}
$outputFull = [System.IO.Path]::GetFullPath($OutputPath)
if ((Test-Path -LiteralPath $outputFull) -and -not $Force) {
    throw "output exists (use -Force): $outputFull"
}

$container = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $ContainerPath).Path)
if ($container.Length -le 64) {
    throw "container is too small: $($container.Length) bytes"
}
$magic = [System.BitConverter]::ToUInt32($container, 0)
if ($magic -ne 0x31594150) {
    throw ("container does not start with the PAY1 magic (0x{0:x8})" -f $magic)
}

$sha = [System.Security.Cryptography.SHA256]::Create()
try {
    $digest = $sha.ComputeHash($container)
} finally {
    $sha.Dispose()
}

$header = New-Object 'byte[]' 64
[System.Array]::Copy([System.BitConverter]::GetBytes([uint32]0x31445055), 0, $header, 0, 4)
[System.Array]::Copy([System.BitConverter]::GetBytes([uint32]64), 0, $header, 4, 4)
[System.Array]::Copy([System.BitConverter]::GetBytes([uint32]1), 0, $header, 8, 4)
[System.Array]::Copy([System.BitConverter]::GetBytes([uint32]64), 0, $header, 12, 4)
[System.Array]::Copy([System.BitConverter]::GetBytes([uint32]$container.Length), 0, $header, 16, 4)
[System.Array]::Copy($digest, 0, $header, 20, 32)
# bytes 52..63 stay zero: flags and reserved.

$stream = [System.IO.File]::Open($outputFull, [System.IO.FileMode]::Create, [System.IO.FileAccess]::Write)
try {
    $stream.Write($header, 0, $header.Length)
    $stream.Write($container, 0, $container.Length)
} finally {
    $stream.Dispose()
}

$written = [System.IO.File]::ReadAllBytes($outputFull)
if ($written.Length -ne 64 + $container.Length) {
    throw "package size mismatch: $($written.Length)"
}
$readBack = [System.BitConverter]::ToUInt32($written, 0)
if ($readBack -ne 0x31445055) {
    throw "package header did not read back"
}

[pscustomobject]@{
    OutputPath = $outputFull
    Bytes      = $written.Length
    PayloadLen = $container.Length
    Sha256     = ([System.BitConverter]::ToString($digest) -replace '-', '').ToLowerInvariant()
}
