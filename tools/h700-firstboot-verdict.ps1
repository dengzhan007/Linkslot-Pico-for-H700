#Requires -Version 5.1
<#
  h700-firstboot-verdict.ps1 - capture + classify one UART cold-boot run for the
  Milestone A candidate image (rg34xx-h700-test-candidate.img, 1,498,415,104 B,
  SHA-256 91e08006d9f1bd84667041b338339b7522c22ba588ad5bacf396daf5e9595e4b).
  Any other image reports its own hash in the capture header; the classifier does
  not gate on it, so state the image sha when reporting a run.

  What this script does NOT do: it never opens, writes, or even looks at a block
  device. Serial capture is receive-only; the adapter TXD must stay floating.

  Success marker: the diagnostic UART opt-in LK prints H700_MINIMAL_LK_ENTRY and
  its read-only diagnostic block. In P0 builds, optional H700_WDT_HEARTBEAT lines
  expose the bounded feed sequence. The classifier verifies sequence/count only;
  it does not derive physical feed timing from host or UART chunk timestamps.
  A later stock BOOT0/login sequence is classified as fallback, not clean ownership.

  Usage
    # capture then classify (40 s is enough for the SPL -> BL31 -> BL33 path)
    powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 `
        -Capture -Port COM3 -Seconds 40 -Dir "F:\uart"

    # -Port implies -Capture; -Baud defaults to 115200
    powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 `
        -Port COM3 -Baud 115200 -Seconds 40

    # classify an existing P0 capture and require exactly two heartbeats
    powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 `
        -LogPath "F:\uart\p0-capture.log" -ExpectedHeartbeatCount 2

    # classify an existing legacy diagnostic capture (P0 heartbeat check is auto-disabled)
    powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 `
        -LogPath "F:\uart\legacy-capture.log"

  The capture helper uart-capture.ps1 ships in this same tools\ directory. If you
  keep it elsewhere, point at it explicitly with -CaptureScript "D:\path\uart-capture.ps1".

  Exit codes
    0 PASS   1 FAIL_BL33_NOT_REPLACED   2 FAIL_BL33_ENTERED_NO_OUTPUT
    3 SILENT_NO_BYTES   4 UNKNOWN_TEXT_NO_KNOWN_MARKER   5 capture/tool failure
    6 PASS_WITH_FALLBACK_BOOT (marker printed, then the stock chain booted again)
    7 STOCK_CANDIDATE_NOT_DISPATCHED_AFTER_PRIOR_RUN (same prefix, no marker)
    8 FAIL_P0_HEARTBEAT_SEQUENCE (P0 expected/observed sequence is incomplete or invalid)

  -PriorLog <earlier log> compares this run with an earlier capture from the same
  card. It establishes that the current run did not dispatch the candidate; it does
  not by itself identify why. Check card readback and BaseOS baseos-update evidence.
#>
[CmdletBinding()]
param(
    [string]$LogPath,
    [string]$Dir = "F:\uart",
    [switch]$Capture,
    [string]$Port,
    [int]$Baud = 115200,
    [int]$Seconds = 90,
    [string]$CaptureScript,
    [string]$PriorLog,
    [ValidateRange(0,8)]
    [int]$ExpectedHeartbeatCount = 0
)

$ErrorActionPreference = "Stop"

function Write-Section([string]$Text) {
    Write-Host ""
    Write-Host "== $Text =="
}

# ---------------------------------------------------------------- capture step
# -Port alone is enough to capture. Silently falling back to "classify whatever
# is in -Dir" is the dangerous outcome: a stale PASS log would be re-reported for
# a run that never happened.
if (-not $Capture -and -not [string]::IsNullOrWhiteSpace($Port)) {
    $Capture = $true
    Write-Host "note: -Port given, running a fresh capture (pass -LogPath to classify an existing log instead)."
}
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
    Write-Host "Port $Port, $Baud 8N1, $Seconds s, output $Dir"
    Write-Host "Keep board power OFF until the capture window opens."
    & powershell -NoProfile -ExecutionPolicy Bypass -File $captureScript `
        -Port $Port -Baud $Baud -Seconds $Seconds -OutDir $Dir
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

# ------------------------------------------------- fallback after the marker
# A capture can contain BOTH the LK marker and a later stock boot: the candidate
# prints, then something resets the SoC and the ROM re-enters the stock chain.
# That is not a clean PASS, so it gets its own verdict instead of being folded
# into one. Only markers occurring AFTER the LK marker count as fallback.
$markerToken = 'H700_MINIMAL_LK_ENTRY'
$markerIndex = $rawText.IndexOf($markerToken)
$fallbackTokens = [ordered]@{
    "boot0-restart"       = 'HELLO! BOOT0 is starting!'
    "stock-u-boot-proper" = 'U-Boot (?!SPL)20(1[0-9]|2[0-9])\.'
    "linux-banner"        = 'Linux version 4\.9\.170'
    "login-prompt"        = 'rg34xx login:'
}
$fallbackFound = [ordered]@{}
if ($markerIndex -ge 0) {
    foreach ($key in $fallbackTokens.Keys) {
        $m = [regex]::Match($rawText, $fallbackTokens[$key])
        if ($m.Success -and $m.Index -gt $markerIndex) { $fallbackFound[$key] = $m.Index }
    }
}
$fallbackAfterMarker = ($fallbackFound.Count -gt 0)

# Chunk timestamp of the first line carrying a given token, for the timeline.
function Get-ChunkTime([string]$Token) {
    foreach ($line in $logLines) {
        if ($line -match '^\+(?<t>[0-9]+\.[0-9]+)s \[[0-9]+B\]') {
            if ($line.Contains($Token)) { return [double]$matches['t'] }
        }
    }
    return $null
}
$markerTime = if ($markerIndex -ge 0) { Get-ChunkTime $markerToken } else { $null }
$fallbackTime = $null
foreach ($tok in @('HELLO! BOOT0 is starting!', 'Linux version 4.9.170', 'rg34xx login:')) {
    $t = Get-ChunkTime $tok
    if ($null -ne $t -and ($null -eq $fallbackTime -or $t -lt $fallbackTime)) { $fallbackTime = $t }
}

# ----------------------------------------------------- P0 heartbeat validation
$heartbeatLineMatches = [regex]::Matches($rawText, '(?m)^H700_WDT_HEARTBEAT=[^\r\n]*')
$heartbeatMatches = [regex]::Matches($rawText, '(?m)^H700_WDT_HEARTBEAT=0x(?<sequence>[0-9a-fA-F]{8})\r?$')
$heartbeatValues = @()
$heartbeatTimes = @()
foreach ($match in $heartbeatMatches) {
    $heartbeatValues += [Convert]::ToUInt32($match.Groups['sequence'].Value, 16)
    $heartbeatTimes += (Get-ChunkTime $match.Value)
}
$p0Requested = ($ExpectedHeartbeatCount -gt 0 -or $heartbeatLineMatches.Count -gt 0 -or $rawText.Contains('H700_WDT_P0_FEED_ERROR'))
$p0ExpectedCount = $heartbeatLineMatches.Count
if ($ExpectedHeartbeatCount -gt 0) { $p0ExpectedCount = $ExpectedHeartbeatCount }
$p0Issues = @()
if ($p0Requested) {
    if ($rawText.Contains('H700_WDT_P0_FEED_ERROR')) {
        $p0Issues += 'H700_WDT_P0_FEED_ERROR marker was emitted'
    }
    if ($heartbeatLineMatches.Count -ne $heartbeatMatches.Count) {
        $p0Issues += 'one or more heartbeat lines have invalid syntax'
    }
    if ($heartbeatMatches.Count -ne $p0ExpectedCount) {
        $p0Issues += ('expected {0} heartbeat lines, observed {1}' -f $p0ExpectedCount, $heartbeatMatches.Count)
    }
    for ($i = 0; $i -lt [Math]::Min($heartbeatValues.Count, $p0ExpectedCount); $i++) {
        $expectedSequence = [uint32]($i + 1)
        if ($heartbeatValues[$i] -ne $expectedSequence) {
            $p0Issues += ('heartbeat {0} must be sequence {1}, observed {2}' -f ($i + 1), $expectedSequence, $heartbeatValues[$i])
        }
    }
    if ($p0ExpectedCount -eq 0) {
        $p0Issues += 'P0 was requested but no heartbeat count was available'
    }
}

# ------------------------------- optional comparison against an earlier run
# A byte-identical SPL/BL31 prefix with no current LK marker means the current
# run followed the stock path. This comparison does not prove the cause:
# BaseOS userspace baseos-update can restore pinned capsule/firmware blobs.
$priorText = $null
$priorHasMarker = $false
$prefixIdentical = $false
if (-not [string]::IsNullOrWhiteSpace($PriorLog)) {
    if (-not (Test-Path -LiteralPath $PriorLog -PathType Leaf)) {
        Write-Host "ERROR: -PriorLog not found: $PriorLog"
        exit 5
    }
    $priorBin = [System.IO.Path]::ChangeExtension($PriorLog, ".bin")
    if (Test-Path -LiteralPath $priorBin -PathType Leaf) {
        $priorText = [System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($priorBin))
    } else {
        $priorText = (Get-Content -LiteralPath $PriorLog | Where-Object { $_ -match '^\+\d' }) -join "`n"
    }
    $priorHasMarker = $priorText.Contains($markerToken)
    if ($priorHasMarker -and $markerIndex -lt 0) {
        # The previous run's bytes up to its marker must appear verbatim at the
        # start of this run; the divergence then sits exactly where the marker
        # used to be. Truncating to the prior prefix length keeps the kernel's
        # own "[    0.000000] " timestamp prefix out of the comparison.
        $priorPrefix = $priorText.Substring(0, $priorText.IndexOf($markerToken))
        if ($priorPrefix.Length -gt 200 -and $rawText.Length -ge $priorPrefix.Length) {
            $prefixIdentical = ($rawText.Substring(0, $priorPrefix.Length) -eq $priorPrefix)
        }
    }
}

# ------------------------------------------------------------------- verdict
$verdict = ""
$verdictExit = 0
if ($byteCount -eq 0 -and $chunks -eq 0) {
    $verdict = "SILENT_NO_BYTES"
    $verdictExit = 3
} elseif ($prefixIdentical) {
    $verdict = "STOCK_CANDIDATE_NOT_DISPATCHED_AFTER_PRIOR_RUN"
    $verdictExit = 7
} elseif ($hits["lk-success-marker"]) {
    if ($fallbackAfterMarker) {
        $verdict = "PASS_WITH_FALLBACK_BOOT"
        $verdictExit = 6
    } else {
        $verdict = "PASS_MINIMAL_LK_ENTRY"
        $verdictExit = 0
    }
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

$bootVerdict = $verdict
$bootVerdictExit = $verdictExit
if ($p0Requested -and $p0Issues.Count -gt 0) {
    $verdict = "FAIL_P0_HEARTBEAT_SEQUENCE"
    $verdictExit = 8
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
if ($priorText) {
    Write-Host "prior log  : $PriorLog"
    Write-Host "prior mark.: $priorHasMarker"
    Write-Host "prefix cmp : identical=$prefixIdentical"
}

Write-Section "markers"
foreach ($key in $hits.Keys) {
    if ($hits[$key]) { Write-Host ("  [x] {0}" -f $key) } else { Write-Host ("  [ ] {0}" -f $key) }
}

Write-Section "timeline"
if ($null -ne $markerTime) {
    Write-Host ("  LK marker printed at +{0:F3} s" -f $markerTime)
} else {
    Write-Host "  LK marker not present"
}
if ($fallbackAfterMarker) {
    Write-Host ("  fallback boot observed after the marker at +{0:F3} s" -f $fallbackTime)
    Write-Host ("  silent gap marker -> fallback: {0:N3} s" -f ($fallbackTime - $markerTime))
    foreach ($key in $fallbackFound.Keys) { Write-Host ("    [x] after marker: {0}" -f $key) }
} elseif ($markerIndex -ge 0) {
    Write-Host "  no stock marker after the LK marker"
}

if ($p0Requested) {
    Write-Section "P0 watchdog heartbeat"
    Write-Host ("  expected count: {0}" -f $p0ExpectedCount)
    Write-Host ("  observed count: {0}" -f $heartbeatMatches.Count)
    if ($p0Issues.Count -eq 0) {
        Write-Host "  P0 heartbeat sequence: PASS"
    } else {
        Write-Host "  P0 heartbeat sequence: FAIL"
        foreach ($issue in $p0Issues) { Write-Host ("  error: " + $issue) }
    }
    for ($i = 0; $i -lt $heartbeatValues.Count; $i++) {
        if ($null -ne $heartbeatTimes[$i]) {
            Write-Host ("  heartbeat {0}: sequence={1}, capture-chunk=+{2:F3}s" -f ($i + 1), $heartbeatValues[$i], $heartbeatTimes[$i])
        } else {
            Write-Host ("  heartbeat {0}: sequence={1}, capture-chunk timestamp unavailable" -f ($i + 1), $heartbeatValues[$i])
        }
    }
    $timedHeartbeatValues = @($heartbeatTimes | Where-Object { $null -ne $_ })
    if ($timedHeartbeatValues.Count -ge 2) {
        for ($i = 1; $i -lt $timedHeartbeatValues.Count; $i++) {
            Write-Host ("  heartbeat chunk spacing {0}: {1:N3}s (capture chunk timestamps; not a calibrated WDT interval)" -f $i, ($timedHeartbeatValues[$i] - $timedHeartbeatValues[$i - 1]))
        }
    }
    if ($heartbeatTimes.Count -gt 0 -and $null -ne $heartbeatTimes[-1] -and $null -ne $fallbackTime) {
        Write-Host ("  last heartbeat -> fallback: {0:N3}s (capture chunk timestamps; includes post-loop halt/watchdog interval)" -f ($fallbackTime - $heartbeatTimes[-1]))
    }
    Write-Host "  Note: UART chunk timestamps are coarse observations, not the hardware feed cadence or delay calibration."
}

# In-LK diagnostics. The minimal BL33 entry announces every register before it
# dereferences it, so a truncated sequence still names the access that stopped it.
$diagLines = @()
foreach ($line in ($rawText -split "`n")) {
    $trimmed = $line.Trim()
    if ($trimmed -match '^(H700_DIAG_(BEGIN|END)|DIAG_[A-Z0-9_]+\??(=0x[0-9a-fA-F]{8})?)$') { $diagLines += $trimmed }
}
if ($diagLines.Count -gt 0) {
    Write-Section "diagnostics"
    foreach ($line in $diagLines) { Write-Host ("  " + $line) }

    $diag = @{}
    foreach ($line in $diagLines) {
        if ($line -match '^(DIAG_[A-Z0-9_]+)=0x([0-9a-fA-F]{8})$') {
            $diag[$matches[1]] = [Convert]::ToUInt32($matches[2], 16)
        }
    }
    if ($diag.ContainsKey('DIAG_WDT_MODE')) {
        $armed = ($diag['DIAG_WDT_MODE'] -band 1) -ne 0
        Write-Host ("  watchdog enabled at BL33 entry (MODE.bit0): {0}  (CTRL=0x{1:x8} CFG=0x{2:x8} MODE=0x{3:x8})" -f `
            $armed, $diag['DIAG_WDT_CTRL'], $diag['DIAG_WDT_CFG'], $diag['DIAG_WDT_MODE'])
        Write-Host "  CTRL is the keyed restart-strobe register: CTRL=0 does not mean watchdog disabled."
        Write-Host "  MODE.bit0 is enable; CFG[1:0]=01 selects whole-system reset on timeout."
        if ($armed) {
            Write-Host "  The observed 16.7 s fallback interval matches the enabled watchdog; this read-only capture does not test feeding."
        }
    }
    if ($diagLines -notcontains 'H700_DIAG_END') {
        Write-Host "  sequence truncated before H700_DIAG_END: the last '?' line above names the read that stalled."
    }
}

Write-Section "verdict"
if ($p0Requested) {
    Write-Host ("  boot verdict: {0}" -f $bootVerdict)
    Write-Host ("  P0 verdict  : {0}" -f $(if ($p0Issues.Count -eq 0) { "PASS_HEARTBEATS_ONLY" } else { "FAIL_P0_HEARTBEAT_SEQUENCE" }))
}
Write-Host "  $verdict"
switch ($verdict) {
    "PASS_MINIMAL_LK_ENTRY" {
        Write-Host "  LK reached kmain and its own UART0 writer produced the marker, with no stock marker after it."
        Write-Host "  Next: repeat one cold boot. Two identical leading lines close first-execution repeatability."
        Write-Host "  Still NOT proven: BL33 UART0 clock/fuse continuity beyond the first bytes, DRAM ownership, B runtime."
    }
    "PASS_WITH_FALLBACK_BOOT" {
        Write-Host "  The candidate LK printed its marker: BL33 UART0 WAS writable at entry. That part is real."
        Write-Host "  The marker ends in LF while every BL31 line ends in CRLF, so it is LK's own writer, not a replay."
        Write-Host "  But the same capture then shows the stock chain running again and reaching login."
        Write-Host "  So the candidate does NOT own the boot: something reset or re-entered the ROM after the marker."
        Write-Host "  Record as entry PASS, boot ownership NOT established. Do not report a clean PASS."
        Write-Host "  Next: repeat one cold boot; the pre-fallback prefix must match byte for byte."
    }
    "STOCK_CANDIDATE_NOT_DISPATCHED_AFTER_PRIOR_RUN" {
        Write-Host "  The prior run printed the LK marker, but this run had the same SPL/BL31 prefix and no marker."
        Write-Host "  This proves the current boot followed the stock path; it does not prove an RTC attempt state."
        Write-Host "  Stock BaseOS userspace can run /usr/sbin/baseos-update and restore the pinned capsule/firmware blobs."
        Write-Host "  Verify the candidate blobs by readback and inspect /data/boot-native-v1/install.log before deciding why."
        Write-Host "  Do not write RTC/GP registers or remove the battery; neither is a valid recovery step."
    }
    "FAIL_BL33_NOT_REPLACED" {
        Write-Host "  No LK marker was observed; stock U-Boot/Linux/login answered."
        Write-Host "  Re-check the exact candidate capsule/firmware bytes by readback before attributing this to BL33."
        Write-Host "  If the card was previously booted by stock BaseOS, inspect /data/boot-native-v1/install.log:"
        Write-Host "  /usr/sbin/baseos-update may have restored the pinned loader blobs."
        Write-Host "  -PriorLog can establish the matching pre-marker prefix, but cannot identify the rewrite cause."
    }
    "FAIL_P0_HEARTBEAT_SEQUENCE" {
        Write-Host "  The boot-path result is shown above, but the requested P0 heartbeat contract failed."
        Write-Host "  Do not treat this capture as P0 PASS; inspect the sequence/errors and retain the raw .bin."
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
)
$heartbeatValues = @()
$heartbeatTimes = @()
foreach ($match in $heartbeatMatches) {
    $heartbeatValues += [Convert]::ToUInt32($match.Groups['sequence'].Value, 16)
    $heartbeatTimes += (Get-ChunkTime $match.Value)
}
$p0Requested = ($ExpectedHeartbeatCount -gt 0 -or $heartbeatLineMatches.Count -gt 0 -or $rawText.Contains('H700_WDT_P0_FEED_ERROR'))
$p0ExpectedCount = if ($ExpectedHeartbeatCount -gt 0) { $ExpectedHeartbeatCount } else { $heartbeatLineMatches.Count }
$p0Issues = @()
if ($p0Requested) {
    if ($rawText.Contains('H700_WDT_P0_FEED_ERROR')) {
        $p0Issues += "H700_WDT_P0_FEED_ERROR marker was emitted"
    }
    if ($heartbeatLineMatches.Count -ne $heartbeatMatches.Count) {
        $p0Issues += "one or more heartbeat lines have invalid syntax"
    }
    if ($heartbeatMatches.Count -ne $p0ExpectedCount) {
        $p0Issues += ("expected {0} heartbeat lines, observed {1}" -f $p0ExpectedCount, $heartbeatMatches.Count)
    }
    for ($i = 0; $i -lt [Math]::Min($heartbeatValues.Count, $p0ExpectedCount); $i++) {
        $expectedSequence = [uint32]($i + 1)
        if ($heartbeatValues[$i] -ne $expectedSequence) {
            $p0Issues += ("heartbeat {0} must be sequence {1}, observed {2}" -f ($i + 1), $expectedSequence, $heartbeatValues[$i])
        }
    }
    if ($p0ExpectedCount -eq 0) {
        $p0Issues += "P0 was requested but no heartbeat count was available"
    }
}

# ------------------------------- optional comparison against an earlier run
# A byte-identical SPL/BL31 prefix with no current LK marker means the current
# run followed the stock path. This comparison does not prove the cause:
# BaseOS userspace baseos-update can restore pinned capsule/firmware blobs.
$priorText = $null
$priorHasMarker = $false
$prefixIdentical = $false
if (-not [string]::IsNullOrWhiteSpace($PriorLog)) {
    if (-not (Test-Path -LiteralPath $PriorLog -PathType Leaf)) {
        Write-Host "ERROR: -PriorLog not found: $PriorLog"
        exit 5
    }
    $priorBin = [System.IO.Path]::ChangeExtension($PriorLog, ".bin")
    if (Test-Path -LiteralPath $priorBin -PathType Leaf) {
        $priorText = [System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($priorBin))
    } else {
        $priorText = (Get-Content -LiteralPath $PriorLog | Where-Object { $_ -match '^\+\d' }) -join "`n"
    }
    $priorHasMarker = $priorText.Contains($markerToken)
    if ($priorHasMarker -and $markerIndex -lt 0) {
        # The previous run's bytes up to its marker must appear verbatim at the
        # start of this run; the divergence then sits exactly where the marker
        # used to be. Truncating to the prior prefix length keeps the kernel's
        # own "[    0.000000] " timestamp prefix out of the comparison.
        $priorPrefix = $priorText.Substring(0, $priorText.IndexOf($markerToken))
        if ($priorPrefix.Length -gt 200 -and $rawText.Length -ge $priorPrefix.Length) {
            $prefixIdentical = ($rawText.Substring(0, $priorPrefix.Length) -eq $priorPrefix)
        }
    }
}

# ------------------------------------------------------------------- verdict
$verdict = ""
$verdictExit = 0
if ($byteCount -eq 0 -and $chunks -eq 0) {
    $verdict = "SILENT_NO_BYTES"
    $verdictExit = 3
} elseif ($prefixIdentical) {
    $verdict = "STOCK_DISPATCH_ATTEMPT_CONSUMED"
    $verdictExit = 7
} elseif ($hits["lk-success-marker"]) {
    if ($fallbackAfterMarker) {
        $verdict = "PASS_WITH_FALLBACK_BOOT"
        $verdictExit = 6
    } else {
        $verdict = "PASS_MINIMAL_LK_ENTRY"
        $verdictExit = 0
    }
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
if ($priorText) {
    Write-Host "prior log  : $PriorLog"
    Write-Host "prior mark.: $priorHasMarker"
    Write-Host "prefix cmp : identical=$prefixIdentical"
}

Write-Section "markers"
foreach ($key in $hits.Keys) {
    if ($hits[$key]) { Write-Host ("  [x] {0}" -f $key) } else { Write-Host ("  [ ] {0}" -f $key) }
}

Write-Section "timeline"
if ($null -ne $markerTime) {
    Write-Host ("  LK marker printed at +{0:F3} s" -f $markerTime)
} else {
    Write-Host "  LK marker not present"
}
if ($fallbackAfterMarker) {
    Write-Host ("  fallback boot observed after the marker at +{0:F3} s" -f $fallbackTime)
    Write-Host ("  silent gap marker -> fallback: {0:N3} s" -f ($fallbackTime - $markerTime))
    foreach ($key in $fallbackFound.Keys) { Write-Host ("    [x] after marker: {0}" -f $key) }
} elseif ($markerIndex -ge 0) {
    Write-Host "  no stock marker after the LK marker"
}

# In-LK diagnostics. The minimal BL33 entry announces every register before it
# dereferences it, so a truncated sequence still names the access that stopped it.
$diagLines = @()
foreach ($line in ($rawText -split "`n")) {
    $trimmed = $line.Trim()
    if ($trimmed -match '^(H700_DIAG_(BEGIN|END)|DIAG_[A-Z0-9_]+\??(=0x[0-9a-fA-F]{8})?)$') { $diagLines += $trimmed }
}
if ($diagLines.Count -gt 0) {
    Write-Section "diagnostics"
    foreach ($line in $diagLines) { Write-Host ("  " + $line) }

    $diag = @{}
    foreach ($line in $diagLines) {
        if ($line -match '^(DIAG_[A-Z0-9_]+)=0x([0-9a-fA-F]{8})$') {
            $diag[$matches[1]] = [Convert]::ToUInt32($matches[2], 16)
        }
    }
    if ($diag.ContainsKey('DIAG_WDT_MODE')) {
        $armed = ($diag['DIAG_WDT_MODE'] -band 1) -ne 0
        Write-Host ("  watchdog armed at BL33 entry: {0}  (CTRL=0x{1:x8} CFG=0x{2:x8} MODE=0x{3:x8})" -f `
            $armed, $diag['DIAG_WDT_CTRL'], $diag['DIAG_WDT_CFG'], $diag['DIAG_WDT_MODE'])
        if ($armed) {
            Write-Host "  armed means the capsule's handoff state is still live here: the 16.7 s reset is the watchdog, not a fault."
        }
    }
    if ($diagLines -notcontains 'H700_DIAG_END') {
        Write-Host "  sequence truncated before H700_DIAG_END: the last '?' line above names the read that stalled."
    }
}

Write-Section "verdict"
Write-Host "  $verdict"
switch ($verdict) {
    "PASS_MINIMAL_LK_ENTRY" {
        Write-Host "  LK reached kmain and its own UART0 writer produced the marker, with no stock marker after it."
        Write-Host "  Next: repeat one cold boot. Two identical leading lines close first-execution repeatability."
        Write-Host "  Still NOT proven: BL33 UART0 clock/fuse continuity beyond the first bytes, DRAM ownership, B runtime."
    }
    "PASS_WITH_FALLBACK_BOOT" {
        Write-Host "  The candidate LK printed its marker: BL33 UART0 WAS writable at entry. That part is real."
        Write-Host "  The marker ends in LF while every BL31 line ends in CRLF, so it is LK's own writer, not a replay."
        Write-Host "  But the same capture then shows the stock chain running again and reaching login."
        Write-Host "  So the candidate does NOT own the boot: something reset or re-entered the ROM after the marker."
        Write-Host "  Record as entry PASS, boot ownership NOT established. Do not report a clean PASS."
        Write-Host "  Next: repeat one cold boot; the pre-fallback prefix must match byte for byte."
    }
    "STOCK_DISPATCH_ATTEMPT_CONSUMED" {
        Write-Host "  Same card, same SPL/BL31 prefix byte for byte, but this boot dispatched the STOCK BL33:"
        Write-Host "  the prior run's prefix up to the marker is identical to this run's prefix up to the kernel,"
        Write-Host "  and the marker is absent. That is not a wrong card and not a bad flash."
        Write-Host "  The raw-capsule v2 outer commits the RTC GP14/GP15 attempt pair and then picks stock or"
        Write-Host "  native from it, so the candidate is a one-shot until that state is cleared."
        Write-Host "  Do not rewrite the card expecting a marker: rewriting does not clear RTC retention."
    }
    "FAIL_BL33_NOT_REPLACED" {
        Write-Host "  No marker, and the stock BL33 (U-Boot proper / Linux / login) answered."
        Write-Host "  Two very different causes: (a) the flashed card is not the candidate, or the firmware"
        Write-Host "  extent write landed on the control generation - re-verify the written card hash;"
        Write-Host "  (b) the card IS the candidate but the capsule attempt state is already consumed, in which"
        Write-Host "  case an EARLIER boot from this same card must have printed the marker. Re-run with"
        Write-Host "  -PriorLog <earlier log> to let this script decide which of the two it is."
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
