<#
.SYNOPSIS
    Host regression for tools/make-h700-shim-payload.ps1.

.DESCRIPTION
    Verifies the produced container with an independent bitwise CRC-32 and a
    manual little-endian header reader, then exercises every rejection path.
    Nothing here touches a device, a card or an image.
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$script:failures = 0

function Assert-True([bool]$condition, [string]$message) {
    if ($condition) {
        Write-Host "ok: $message"
    } else {
        Write-Host "FAIL: $message"
        $script:failures++
    }
}

function Get-Le32([byte[]]$bytes, [int]$offset) {
    return ([uint32]$bytes[$offset]) -bor
           (([uint32]$bytes[$offset + 1]) -shl 8) -bor
           (([uint32]$bytes[$offset + 2]) -shl 16) -bor
           (([uint32]$bytes[$offset + 3]) -shl 24)
}

function Get-Crc32([byte[]]$bytes) {
    [uint64]$crc = 0xFFFFFFFFL
    foreach ($b in $bytes) {
        $crc = $crc -bxor [uint64]$b
        for ($bit = 0; $bit -lt 8; $bit++) {
            if (($crc -band 1) -eq 1) {
                $crc = ($crc -shr 1) -bxor [uint64]0xEDB88320L
            } else {
                $crc = $crc -shr 1
            }
        }
    }
    return [uint32](($crc -bxor [uint64]0xFFFFFFFFL) -band [uint64]0xFFFFFFFFL)
}

function New-Fixture([string]$path, [int]$size, [int]$seed) {
    $bytes = New-Object 'byte[]' $size
    for ($i = 0; $i -lt $size; $i++) {
        $bytes[$i] = [byte](($i * 31 + $seed) -band 0xFF)
    }
    [System.IO.File]::WriteAllBytes($path, $bytes)
    return $bytes
}

$tool = Join-Path $PSScriptRoot 'make-h700-shim-payload.ps1'
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('h700-shim-' + [Guid]::NewGuid().ToString('N'))
[System.IO.Directory]::CreateDirectory($tmp) | Out-Null
$load = [uint32]0x50000000

function Invoke-Tool([hashtable]$arguments) {
    & $tool @arguments | Out-Null
}

function Expect-Reject([hashtable]$arguments, [string]$what) {
    $outPath = $arguments['OutputPath']
    try {
        Invoke-Tool $arguments
        Assert-True $false "$what (expected rejection, tool succeeded)"
    } catch {
        $exists = if ($outPath) { Test-Path -LiteralPath $outPath } else { $false }
        Assert-True (-not $exists) "$what (rejected, no output)"
    }
}

# --- valid container, 300-byte payload, entry at +0x20 --------------------
$in1 = Join-Path $tmp 'payload300.bin'
$payload = New-Fixture $in1 300 7
$out1 = Join-Path $tmp 'container300.bin'
Invoke-Tool @{ InputPath = $in1; OutputPath = $out1; LoadAddress = $load; EntryAddress = [uint32]($load + 0x20) }
$bytes = [System.IO.File]::ReadAllBytes($out1)
Assert-True ($bytes.Length -eq 364) 'container size is header + payload'
Assert-True ((Get-Le32 $bytes 0) -eq 0x31594150) 'magic'
Assert-True ((Get-Le32 $bytes 4) -eq 64) 'header size'
Assert-True ((Get-Le32 $bytes 8) -eq 1) 'api version'
Assert-True ((Get-Le32 $bytes 12) -eq 1) 'architecture'
Assert-True ((Get-Le32 $bytes 16) -eq $load) 'load address'
Assert-True ((Get-Le32 $bytes 20) -eq 300) 'payload size'
Assert-True ((Get-Le32 $bytes 24) -eq ($load + 0x20)) 'entry address'
Assert-True ((Get-Le32 $bytes 36) -eq 0) 'flags are zero'
$reserved = 0
for ($i = 40; $i -lt 64; $i++) { $reserved = $reserved -bor $bytes[$i] }
Assert-True ($reserved -eq 0) 'reserved bytes are zero'

$storedPayloadCrc = Get-Le32 $bytes 32
Assert-True ($storedPayloadCrc -eq (Get-Crc32 $payload)) 'payload CRC matches independent CRC'
$storedHeaderCrc = Get-Le32 $bytes 28
$headerCopy = New-Object 'byte[]' 64
[Array]::Copy($bytes, 0, $headerCopy, 0, 64)
$headerCopy[28] = 0; $headerCopy[29] = 0; $headerCopy[30] = 0; $headerCopy[31] = 0
Assert-True ($storedHeaderCrc -eq (Get-Crc32 $headerCopy)) 'header CRC matches independent CRC'
$payloadCopy = New-Object 'byte[]' 300
[Array]::Copy($bytes, 64, $payloadCopy, 0, 300)
Assert-True ([System.Linq.Enumerable]::SequenceEqual([byte[]]$payload, [byte[]]$payloadCopy)) 'payload bytes are preserved'

# --- -Force overwrite ----------------------------------------------------
$in2 = Join-Path $tmp 'payload64.bin'
New-Fixture $in2 64 3 | Out-Null
Invoke-Tool @{ InputPath = $in2; OutputPath = $out1; LoadAddress = $load; EntryAddress = $load; Force = $true }
$bytes = [System.IO.File]::ReadAllBytes($out1)
Assert-True ($bytes.Length -eq 128) 'overwrite with -Force replaced the container'

# --- rejections ----------------------------------------------------------
$odd = Join-Path $tmp 'odd.bin'
New-Fixture $odd 65 1 | Out-Null
Expect-Reject @{ InputPath = $odd; OutputPath = (Join-Path $tmp 'odd.out'); LoadAddress = $load; EntryAddress = $load } 'payload not multiple of 4'

$empty = Join-Path $tmp 'empty.bin'
[System.IO.File]::WriteAllBytes($empty, (New-Object 'byte[]' 0))
Expect-Reject @{ InputPath = $empty; OutputPath = (Join-Path $tmp 'empty.out'); LoadAddress = $load; EntryAddress = $load } 'empty payload'

Expect-Reject @{ InputPath = (Join-Path $tmp 'missing.bin'); OutputPath = (Join-Path $tmp 'missing.out'); LoadAddress = $load; EntryAddress = $load } 'missing input'

$before = [System.IO.File]::ReadAllBytes($in2)
try {
    Invoke-Tool @{ InputPath = $in2; OutputPath = $in2; LoadAddress = $load; EntryAddress = $load }
    Assert-True $false 'output equals input (expected rejection)'
} catch {
    $after = [System.IO.File]::ReadAllBytes($in2)
    Assert-True ([System.Linq.Enumerable]::SequenceEqual([byte[]]$before, [byte[]]$after)) 'output equals input rejected, input unchanged'
}

$in3 = Join-Path $tmp 'payload256.bin'
New-Fixture $in3 256 5 | Out-Null
Expect-Reject @{ InputPath = $in3; OutputPath = (Join-Path $tmp 'e1.out'); LoadAddress = $load; EntryAddress = [uint32]($load + 256) } 'entry at end of payload'
Expect-Reject @{ InputPath = $in3; OutputPath = (Join-Path $tmp 'e2.out'); LoadAddress = $load; EntryAddress = [uint32]($load + 2) } 'entry not 4-byte aligned'
Expect-Reject @{ InputPath = $in3; OutputPath = (Join-Path $tmp 'e3.out'); LoadAddress = [uint32]0x50000002; EntryAddress = [uint32]0x50000004 } 'load address not aligned'
Expect-Reject @{ InputPath = $in3; OutputPath = (Join-Path $tmp 'e4.out'); LoadAddress = [uint32]0x4a000000; EntryAddress = [uint32]0x4a000000 } 'window inside the loader extent'
Expect-Reject @{ InputPath = $in3; OutputPath = (Join-Path $tmp 'e5.out'); LoadAddress = [uint32]0x4a007fe0; EntryAddress = [uint32]0x4a007fe0 } 'window partially overlaps the loader extent'
Expect-Reject @{ InputPath = $in3; OutputPath = (Join-Path $tmp 'e6.out'); LoadAddress = [uint32]0xFFFFFFF0L; EntryAddress = [uint32]0xFFFFFFF0L } 'window wraps the address space'

$existing = Join-Path $tmp 'existing.out'
New-Fixture $existing 8 9 | Out-Null
$beforeExisting = [System.IO.File]::ReadAllBytes($existing)
try {
    Invoke-Tool @{ InputPath = $in2; OutputPath = $existing; LoadAddress = $load; EntryAddress = $load }
    Assert-True $false 'refuses to overwrite without -Force (expected rejection)'
} catch {
    $afterExisting = [System.IO.File]::ReadAllBytes($existing)
    Assert-True ([System.Linq.Enumerable]::SequenceEqual([byte[]]$beforeExisting, [byte[]]$afterExisting)) 'refuses to overwrite without -Force, existing file unchanged'
}

# --- manifest: same container, plus a machine-readable identity -----------
$in4 = Join-Path $tmp 'manifest-payload.bin'
New-Fixture $in4 128 11 | Out-Null
$out4 = Join-Path $tmp 'manifest.out'
$man4 = Join-Path $tmp 'manifest.json'
Invoke-Tool @{ InputPath = $in4; OutputPath = $out4; LoadAddress = $load; EntryAddress = $load; ManifestPath = $man4 }
Assert-True (Test-Path -LiteralPath $man4) 'manifest written'
$manifest = Get-Content -LiteralPath $man4 -Raw | ConvertFrom-Json
$container = [System.IO.File]::ReadAllBytes($out4)
Assert-True ($manifest.schema -eq 'h700-shim-payload-manifest-v1') 'manifest schema'
Assert-True ($manifest.container.bytes -eq $container.Length) 'manifest container size matches'
Assert-True ($manifest.payload.bytes -eq 128) 'manifest payload size matches'
Assert-True ($manifest.payload_crc32 -eq ('0x{0:x8}' -f (Get-Le32 $container 32))) 'manifest payload CRC matches the header'
Assert-True ($manifest.header_crc32 -eq ('0x{0:x8}' -f (Get-Le32 $container 28))) 'manifest header CRC matches the header'
$expectedHash = (Get-FileHash -LiteralPath $out4 -Algorithm SHA256).Hash.ToLowerInvariant()
Assert-True ($manifest.container.sha256 -eq $expectedHash) 'manifest container SHA-256 matches'
Assert-True (($manifest.limits.executed -eq $false) -and ($manifest.limits.device_io_performed -eq $false)) 'manifest limits stay false'
# --- cleanup (files only; no recursive delete) ---------------------------
foreach ($file in [System.IO.Directory]::GetFiles($tmp)) { [System.IO.File]::Delete($file) }
[System.IO.Directory]::Delete($tmp)

if ($script:failures -ne 0) {
    Write-Host "FAILED: $script:failures assertion(s)"
    exit 1
}
Write-Host 'PASS: make-h700-shim-payload contract'