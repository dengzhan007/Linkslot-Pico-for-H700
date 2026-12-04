<#
.SYNOPSIS
    Host regression for tools/make-h700-update-package.ps1.
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$script:failures = 0
function Assert-True([bool]$condition, [string]$message) {
    if ($condition) { Write-Host "ok: $message" } else { Write-Host "FAIL: $message"; $script:failures++ }
}

$packer = Join-Path $PSScriptRoot 'make-h700-shim-payload.ps1'
$wrapper = Join-Path $PSScriptRoot 'make-h700-update-package.ps1'
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('h700-updpkg-' + [Guid]::NewGuid().ToString('N'))
[System.IO.Directory]::CreateDirectory($tmp) | Out-Null

try {
    $raw = Join-Path $tmp 'payload.raw'
    $container = Join-Path $tmp 'payload.bin'
    $package = Join-Path $tmp 'update.pkg'
    $bytes = New-Object 'byte[]' 64
    for ($i = 0; $i -lt 64; $i++) { $bytes[$i] = [byte](($i * 7 + 1) -band 0xFF) }
    [System.IO.File]::WriteAllBytes($raw, $bytes)
    & $packer -InputPath $raw -OutputPath $container -LoadAddress 0x50000000 -EntryAddress 0x50000000 | Out-Null

    & $wrapper -ContainerPath $container -OutputPath $package | Out-Null
    $containerBytes = [System.IO.File]::ReadAllBytes($container)
    $packageBytes = [System.IO.File]::ReadAllBytes($package)

    Assert-True ($packageBytes.Length -eq 64 + $containerBytes.Length) 'package is header plus container'
    Assert-True ([System.BitConverter]::ToUInt32($packageBytes, 0) -eq 0x31445055) 'UPD1 magic'
    Assert-True ([System.BitConverter]::ToUInt32($packageBytes, 4) -eq 64) 'header size is 64'
    Assert-True ([System.BitConverter]::ToUInt32($packageBytes, 8) -eq 1) 'format is 1'
    Assert-True ([System.BitConverter]::ToUInt32($packageBytes, 12) -eq 64) 'payload offset is 64'
    Assert-True ([System.BitConverter]::ToUInt32($packageBytes, 16) -eq $containerBytes.Length) 'payload length matches'
    Assert-True ([System.BitConverter]::ToUInt32($packageBytes, 52) -eq 0) 'flags stay zero at L1'

    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { $expected = $sha.ComputeHash($containerBytes) } finally { $sha.Dispose() }
    $matches = $true
    for ($i = 0; $i -lt 32; $i++) {
        if ($packageBytes[20 + $i] -ne $expected[$i]) { $matches = $false }
    }
    Assert-True $matches 'header digest covers the container'

    $refused = $false
    try { & $wrapper -ContainerPath $container -OutputPath $package | Out-Null } catch { $refused = $true }
    Assert-True $refused 'existing package is refused without -Force'

    $bad = Join-Path $tmp 'bad.bin'
    [System.IO.File]::WriteAllBytes($bad, (New-Object 'byte[]' 128))
    $rejected = $false
    try { & $wrapper -ContainerPath $bad -OutputPath (Join-Path $tmp 'bad.pkg') | Out-Null } catch { $rejected = $true }
    Assert-True $rejected 'a container without the PAY1 magic is rejected'
} finally {
    foreach ($file in [System.IO.Directory]::GetFiles($tmp)) { [System.IO.File]::Delete($file) }
    [System.IO.Directory]::Delete($tmp)
}

if ($script:failures -ne 0) { Write-Host "FAILED: $script:failures assertion(s)"; exit 1 }
Write-Host 'PASS: update package wrapper'
