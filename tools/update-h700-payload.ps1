<#
.SYNOPSIS
    Install a P4 shim payload into the inactive A/B slot of a card.

.DESCRIPTION
    The card layout is:

        /linkSlot/payload.a.bin
        /linkSlot/payload.b.bin
        /linkSlot/update.state      "slot=<a|b> gen=<n>"
        /linkSlot/payload.json      installed identity

    The tool never touches the boot chain. It writes the inactive slot, reads it
    back, and only then rewrites update.state - that write is the commit point.
    A failure leaves the previous slot current.

.PARAMETER CardRoot
    Root of the mounted card (for example E:\).

.PARAMETER PayloadPath
    Container produced by make-h700-shim-payload.ps1.

.PARAMETER Force
    Replace an existing payload file in the target slot.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$CardRoot,
    [Parameter(Mandatory = $true)][string]$PayloadPath,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-Sha256([string]$path) {
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Read-State([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) {
        return [pscustomobject]@{ Slot = 'a'; Generation = 0 }
    }
    $text = [System.IO.File]::ReadAllText($path).Trim()
    $match = [regex]::Match($text, '^slot=([ab]) gen=([0-9]{1,9})$')
    if (-not $match.Success) {
        throw "update.state is not a valid state line: '$text'"
    }
    return [pscustomobject]@{
        Slot       = $match.Groups[1].Value
        Generation = [int]$match.Groups[2].Value
    }
}

if (-not (Test-Path -LiteralPath $PayloadPath -PathType Leaf)) {
    throw "payload not found: $PayloadPath"
}
$payloadBytes = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $PayloadPath).Path)
if ($payloadBytes.Length -le 64) {
    throw "payload is too small to hold a header: $($payloadBytes.Length) bytes"
}
$magic = [System.BitConverter]::ToUInt32($payloadBytes, 0)
if ($magic -ne 0x31594150) {
    throw ("payload does not start with the PAY1 header magic (0x{0:x8})" -f $magic)
}

$slotDir = Join-Path $CardRoot 'linkSlot'
if (-not (Test-Path -LiteralPath $slotDir)) {
    New-Item -ItemType Directory -Path $slotDir | Out-Null
}
$statePath = Join-Path $slotDir 'update.state'
$state = Read-State $statePath
$targetSlot = if ($state.Slot -eq 'a') { 'b' } else { 'a' }
$targetPath = Join-Path $slotDir "payload.$targetSlot.bin"
$tempPath = Join-Path $slotDir "payload.$targetSlot.tmp"

if ((Test-Path -LiteralPath $targetPath) -and -not $Force) {
    throw "slot file exists (use -Force): $targetPath"
}

$payloadSha = Get-Sha256 (Resolve-Path -LiteralPath $PayloadPath).Path

try {
    [System.IO.File]::WriteAllBytes($tempPath, $payloadBytes)
    $readBack = Get-Sha256 $tempPath
    if ($readBack -ne $payloadSha) {
        throw "read-back hash mismatch: wrote $payloadSha, read $readBack"
    }
    Move-Item -LiteralPath $tempPath -Destination $targetPath -Force:$Force
} catch {
    if (Test-Path -LiteralPath $tempPath) {
        Remove-Item -LiteralPath $tempPath -Force
    }
    throw
}

# Commit point: the state line is written last.
$newGeneration = $state.Generation + 1
$stateLine = "slot=$targetSlot gen=$newGeneration`n"
[System.IO.File]::WriteAllText($statePath, $stateLine, (New-Object System.Text.UTF8Encoding($false)))

$manifest = [ordered]@{
    schema     = 'h700-payload-install-v1'
    slot       = $targetSlot
    generation = $newGeneration
    bytes      = $payloadBytes.Length
    sha256     = $payloadSha
    installed  = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
}
[System.IO.File]::WriteAllText(
    (Join-Path $slotDir 'payload.json'),
    (($manifest | ConvertTo-Json -Depth 4) + "`n"),
    (New-Object System.Text.UTF8Encoding($false))
)

[pscustomobject]@{
    Slot       = $targetSlot
    Generation = $newGeneration
    Bytes      = $payloadBytes.Length
    Sha256     = $payloadSha
}
