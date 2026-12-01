#Requires -Version 5.1
<#
  h700-firstboot-verdict.ps1 - capture + classify one UART cold-boot run for the
  Milestone A candidate image (rg34xx-h700-test-candidate.img, 1,498,415,104 B,
  SHA-256 88d6ec7501379c6caa769a20dcc60047065154481a70f38ff842e228536b8918).

  What this script does NOT do: it never opens, writes, or even looks at a block
  device. Serial capture is receive-only; the adapter TXD must stay floating.

  Success marker: the 6,420 B UART opt-in LK prints exactly
      H700_MINIMAL_LK_ENTRY
  A candidate boot must NOT reach Linux and must NOT print "rg34xx login:".

  Usage
    # capture 90 s, then classify
    powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 `
        -Capture -Port COM3 -Seconds 90 -Dir "F:\uart"

    # classify an existing capture
    powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 `
        -LogPath "F:\uart\uart-COM3-115200-20261201-200000.log"

  The capture helper uart-capture.ps1 ships in this same tools\ directory. If you
  keep it elsewhere, point at it explicitly with -CaptureScript "D:\path\uart-capture.ps1".

  Exit codes
    0 PASS   1 FAIL_BL33_NOT_REPLACED   2 FAIL_BL33_ENTERED_NO_OUTPUT
    3 SILENT_NO_BYTES   4 UNKNOWN_TEXT_NO_KNOWN_MARKER   5 capture/tool failure
#>
[CmdletBinding()]
param(
    [string]$LogPath,
    [string]$Dir = "F:\uart",
    [switch]$Capture,
    [string]$Port,
    [int]$Seconds = 90,
    [string]$CaptureScript
)

$ErrorActionPreference = "Stop"

function Write-Section([string]$Text) {
    Write-Host ""
    Write-Host "== $Text =="
}

# ---------------------------------------------------------------- capture step
if ($Capture) {
    if ([string]::IsNullOrWhiteSpace($Port)) {
        Write-Host "ERROR: -Capture requires -Port (example: -Port COM3)."
        exit 5
    }
    # Resolve the capture helper. It normally sits next to this script, but it is
    # also frequently invoked from a workspace-level tools\ directory, so probe a
    # few sibling locations before giving up. -CaptureScript overrides everything.
    $captureCandidates = @()
    if (-not [string]::IsNullOrWhiteSpace($CaptureScript)) {
        $captureCandidates += $CaptureScript
    } else {
        $captureCandidates += (Join-Path $PSScriptRoot "uart-capture.ps1")
        $captureCandidates += (Join-Path (Split-Path -Parent $PSScriptRoot) "tools\uart-capture.ps1")
        $captureCandidates += (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "tools\uart-capture.ps1")
        if ($PWD) { $captureCandidates += (Join-Path $PWD.Path "uart-capture.ps1") }
        if ($PWD) { $captureCandidates += (Join-Path $PWD.Path "tools\uart-capture.ps1") }
    }
    $captureScript = $null
    foreach ($candidate in $captureCandidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            $captureScript = (Resolve-Path -LiteralPath $candidate).Path
            break
        }
    }
    if (-not $captureScript) {
        Write-Host "ERROR: uart-capture.ps1 could not be located."
        Write-Host "Searched:"
        $captureCandidates | Where-Object { $_ } | ForEach-Object { Write-Host ("  " + $_) }
        Write-Host "Fix: copy uart-capture.ps1 next to this script, or pass -CaptureScript <path>."
        exit 5
    }
    Write-Host "capture helper: $captureScript"
    if (-not (Test-Path -LiteralPath $Dir)) {
        [void](New-Item -ItemType Directory -Path $Dir -Force)
    }
    Write-Section "capture"
    Write-Host "Port $Port, 115200 8N1, $Seconds s, output $Dir"
    Write-Host "Keep board power OFF until the capture window opens."
    & powershell -NoProfile -ExecutionPolicy Bypass -File $captureScript `
        -Port $Port -Baud 115200 -Seconds $Seconds -OutDir $Dir
    $captureExit = $LASTEXITCODE
    Write-Host "capture exit code: $captureExit  (0=bytes, 3=silent, 2=open failed)"
    if ($captureExit -eq 2) {
        Write-Host "VERDICT: TOOL_FAILURE_PORT_NOT_OPENED - the adapter or COM number is wrong; the board was never observed."
        exit 5
    }
}

# ------------------------------------------------------------- locate evidence
if ([string]::IsNullOrWhiteSpace($LogPath)) {
    if (-not (Test-Path -LiteralPath $Dir)) {
        Write-Host "ERROR: no -LogPath and directory '$Dir' does not exist."
        exit 5
    }
    $newest = Get-ChildItem -LiteralPath $Dir -Filter "*.log" |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $newest) {
        Write-Host "ERROR: no *.log found in $Dir."
        exit 5
    }
    $LogPath = $newest.FullName
}
if (-not (Test-Path -LiteralPath $LogPath -PathType Leaf)) {
    Write-Host "ERROR: log not found: $LogPath"
    exit 5
}

$LogPath = [System.IO.Path]::GetFullPath($LogPath)
$BinPath = [System.IO.Path]::ChangeExtension($LogPath, ".bin")
$logLines = Get-Content -LiteralPath $LogPath
$header = $logLines | Where-Object { $_ -like "# capture start*" } | Select-Object -First 1

$rawText = ""
$byteCount = 0
if (Test-Path -LiteralPath $BinPath -PathType Leaf) {
    $bytes = [System.IO.File]::ReadAllBytes($BinPath)
    $byteCount = $bytes.Length
    $rawText = [System.Text.Encoding]::ASCII.GetString($bytes)
} else {
    # Fall back to the printable payload recorded in the log itself.
    $rawText = ($logLines | Where-Object { $_ -match '^\+\d' }) -join "`n"
}

# --------------------------------------------------------------- timing window
$firstSeen = $null
$lastSeen = $null
$chunks = 0
foreach ($line in $logLines) {
    $m = [regex]::Match($line, '^\+(?<t>[0-9]+\.[0-9]+)s \[(?<n>[0-9]+)B\]')
    if ($m.Success) {
        $chunks++
        $t = [double]$m.Groups['t'].Value
        if ($null -eq $firstSeen -or $t -lt $firstSeen) { $firstSeen = $t }
        if ($null -eq $lastSeen -or $t -gt $lastSeen) { $lastSeen = $t }
    }
}

# ------------------------------------------------------------------- markers
$markers = [ordered]@{
    "u-boot-spl-banner"        = 'U-Boot SPL 20'
    "dram-size"                = 'DRAM:'
    "bl31-notice"              = 'BL3-1: v1\.0'
    "bl31-next-image-address"  = 'Next image address = 0x4a000000'
    "bl31-next-image-spsr"     = 'Next image spsr = 0x1d3'
    "lk-success-marker"        = 'H700_MINIMAL_LK_ENTRY'
    "stock-u-boot-proper"      = 'U-Boot (?!SPL)20(1[0-9]|2[0-9])\.'
    "linux-banner"             = 'Linux version 4\.9\.170'
    "login-prompt"             = 'rg34xx login:'
}

$hits = [ordered]@{}
foreach ($key in $markers.Keys) {
    $hits[$key] = [bool]([regex]::IsMatch($rawText, $markers[$key]))
}

# ------------------------------------------------------------------- verdict
$verdict = ""
$verdictExit = 0
if ($byteCount -eq 0 -and $chunks -eq 0) {
    $verdict = "SILENT_NO_BYTES"
    $verdictExit = 3
} elseif ($hits["lk-success-marker"]) {
    $verdict = "PASS_MINIMAL_LK_ENTRY"
    $verdictExit = 0
} elseif ($hits["stock-u-boot-proper"] -or $hits["login-prompt"] -or $hits["linux-banner"]) {
    $verdict = "FAIL_BL33_NOT_REPLACED"
    $verdictExit = 1
} elseif ($hits["u-boot-spl-banner"] -or $hits["bl31-notice"] -or $hits["bl31-next-image-address"]) {
    $verdict = "FAIL_BL33_ENTERED_NO_OUTPUT"
    $verdictExit = 2
} else {
    $verdict = "UNKNOWN_TEXT_NO_KNOWN_MARKER"
    $verdictExit = 4
}

# -------------------------------------------------------------------- report
Write-Section "evidence"
Write-Host "log        : $LogPath"
Write-Host "bin        : $BinPath"
if ($header) { Write-Host "capture    : $header" }
Write-Host "bytes      : $byteCount"
Write-Host "chunks     : $chunks"
if ($null -ne $firstSeen) { Write-Host "first chunk: +$firstSeen s" }
if ($null -ne $lastSeen) { Write-Host "last chunk : +$lastSeen s" }

Write-Section "markers"
foreach ($key in $hits.Keys) {
    if ($hits[$key]) { Write-Host ("  [x] {0}" -f $key) } else { Write-Host ("  [ ] {0}" -f $key) }
}

Write-Section "verdict"
Write-Host "  $verdict"
switch ($verdict) {
    "PASS_MINIMAL_LK_ENTRY" {
        Write-Host "  LK reached kmain and its own UART0 writer produced the marker."
        Write-Host "  Next: repeat one cold boot. Two identical leading lines close first-execution repeatability."
        Write-Host "  Still NOT proven: BL33 UART0 clock/fuse continuity beyond the first bytes, DRAM ownership, B runtime."
    }
    "FAIL_BL33_NOT_REPLACED" {
        Write-Host "  The stock BL33 (U-Boot proper / Linux / login) answered, so the flashed card is NOT the candidate,"
        Write-Host "  or the firmware extent write landed on the control generation. Re-verify the written card hash."
    }
    "FAIL_BL33_ENTERED_NO_OUTPUT" {
        Write-Host "  SPL and BL31 printed, then nothing. BL31 handed off to 0x4a000000 but LK produced no byte."
        Write-Host "  This is the known open gap: UART0 writability at BL33 entry, not a capture problem."
        Write-Host "  Do not touch the wiring first: the same wiring already proved P3 = PH0/TX twice."
    }
    "SILENT_NO_BYTES" {
        Write-Host "  Port opened, zero bytes. Check power-on order (capture must start first),"
        Write-Host "  then GND on P1, RX on P3, TXD floating, then card seating."
        Write-Host "  Silence never proves the pad is not UART."
    }
    default {
        Write-Host "  Bytes arrived but none of the known markers matched. Inspect the .log text directly"
        Write-Host "  before drawing any conclusion; keep the .bin for byte-exact comparison."
    }
}

exit $verdictExit
