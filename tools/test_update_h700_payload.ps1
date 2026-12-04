<#
.SYNOPSIS
    Host regression for tools/update-h700-payload.ps1.

.DESCRIPTION
    Uses a temporary directory as the card. The payload container comes from the
    real packer, so the magic check and the byte copy are exercised together.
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

$tool = Join-Path $PSScriptRoot 'update-h700-payload.ps1'
$packer = Join-Path $PSScriptRoot 'make-h700-shim-payload.ps1'
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('h700-update-' + [Guid]::NewGuid().ToString('N'))
[System.IO.Directory]::CreateDirectory($tmp) | Out-Null

try {
    $rawPayload = Join-Path $tmp 'payload.raw'
    $container = Join-Path $tmp 'payload.bin'
    $bytes = New-Object 'byte[]' 64
    for ($i = 0; $i -lt 64; $i++) { $bytes[$i] = [byte](($i * 11 + 3) -band 0xFF) }
    [System.IO.File]::WriteAllBytes($rawPayload, $bytes)
    & $packer -InputPath $rawPayload -OutputPath $container -LoadAddress 0x50000000 -EntryAddress 0x50000000 | Out-Null

    # First install: default state (a/0) means the b slot is written.
    $result = & $tool -CardRoot $tmp -PayloadPath $container
    $slotDir = Join-Path $tmp 'linkSlot'
    Assert-True (Test-Path -LiteralPath (Join-Path $slotDir 'payload.b.bin')) 'first install writes slot b'
    Assert-True ([System.IO.File]::ReadAllText((Join-Path $slotDir 'update.state')).Trim() -eq 'slot=b gen=1') 'state commits slot b gen 1'
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $slotDir 'payload.b.tmp'))) 'temporary file is gone'
    $manifest = Get-Content -LiteralPath (Join-Path $slotDir 'payload.json') -Raw | ConvertFrom-Json
    Assert-True ($manifest.sha256 -eq (Get-FileHash -LiteralPath (Join-Path $slotDir 'payload.b.bin') -Algorithm SHA256).Hash.ToLowerInvariant()) 'manifest records the installed hash'
    Assert-True ($manifest.generation -eq 1 -and $manifest.slot -eq 'b') 'manifest records slot and generation'

    # Second install: b is current, so a is written and the generation advances.
    $result = & $tool -CardRoot $tmp -PayloadPath $container
    Assert-True (Test-Path -LiteralPath (Join-Path $slotDir 'payload.a.bin')) 'second install writes slot a'
    Assert-True ([System.IO.File]::ReadAllText((Join-Path $slotDir 'update.state')).Trim() -eq 'slot=a gen=2') 'state commits slot a gen 2'

    # Overwrite without -Force is refused and the state does not move.
    $stateBefore = [System.IO.File]::ReadAllText((Join-Path $slotDir 'update.state'))
    $refused = $false
    try {
        & $tool -CardRoot $tmp -PayloadPath $container | Out-Null
    } catch {
        $refused = $true
    }
    Assert-True $refused 'existing slot file is refused without -Force'
    Assert-True ([System.IO.File]::ReadAllText((Join-Path $slotDir 'update.state')) -eq $stateBefore) 'refused install leaves the state unchanged'

    # A container with a broken magic is rejected before anything is written.
    $bad = Join-Path $tmp 'bad.bin'
    $badBytes = New-Object 'byte[]' 128
    $badBytes[0] = 0x00
    [System.IO.File]::WriteAllBytes($bad, $badBytes)
    $rejected = $false
    try {
        & $tool -CardRoot $tmp -PayloadPath $bad -Force | Out-Null
    } catch {
        $rejected = $true
    }
    Assert-True $rejected 'a payload without the PAY1 magic is rejected'
    Assert-True ([System.IO.File]::ReadAllText((Join-Path $slotDir 'update.state')) -eq $stateBefore) 'rejected payload leaves the state unchanged'
} finally {
    foreach ($file in [System.IO.Directory]::GetFiles($tmp, '*', 'AllDirectories')) {
        [System.IO.File]::Delete($file)
    }
    foreach ($dir in [System.IO.Directory]::GetDirectories($tmp)) {
        [System.IO.Directory]::Delete($dir)
    }
    [System.IO.Directory]::Delete($tmp)
}

if ($script:failures -ne 0) {
    Write-Host "FAILED: $script:failures assertion(s)"
    exit 1
}
Write-Host 'PASS: update-h700-payload contract'
