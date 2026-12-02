#Requires -Version 5.1
<#
  Host regression for tools/h700-firstboot-verdict.ps1.
  Uses synthetic ASCII UART captures only; never opens a serial port or block device.
#>
$ErrorActionPreference = "Stop"

$verifier = Join-Path $PSScriptRoot "h700-firstboot-verdict.ps1"
if (-not (Test-Path -LiteralPath $verifier -PathType Leaf)) {
    throw "Firstboot verdict script is missing: $verifier"
}
$tokens = $null
$parseErrors = $null
[System.Management.Automation.Language.Parser]::ParseFile($verifier, [ref]$tokens, [ref]$parseErrors) | Out-Null
if ($parseErrors.Count -gt 0) {
    $parseErrors | Format-List | Out-String | Write-Host
    throw "h700-firstboot-verdict.ps1 has PowerShell parse errors."
}

$root = Join-Path ([System.IO.Path]::GetTempPath()) ("h700-firstboot-test-" + [guid]::NewGuid().ToString("N"))
[void](New-Item -ItemType Directory -Path $root -Force)

function New-CaptureFixture {
    param(
        [Parameter(Mandatory=$true)][string]$Name,
        [Parameter(Mandatory=$true)][string[]]$Payload,
        [double]$LineSpacingSeconds = 0.100,
        [switch]$SplitHeartbeatLines
    )

    $dir = Join-Path $root $Name
    [void](New-Item -ItemType Directory -Path $dir -Force)
    $logPath = Join-Path $dir "capture.log"
    $binPath = Join-Path $dir "capture.bin"

    $rawText = ($Payload -join "`n") + "`n"
    [System.IO.File]::WriteAllBytes($binPath, [System.Text.Encoding]::ASCII.GetBytes($rawText))

    $logLines = @("# capture start 2026-12-02T10:00:00.0000000+08:00 port=COMTEST baud=115200 8N1 noflow")
    $time = 0.100
    foreach ($line in $Payload) {
        $wireLine = $line + "`n"
        if ($SplitHeartbeatLines -and $line -match '^H700_WDT_HEARTBEAT=') {
            $splitAt = [Math]::Min(17, $wireLine.Length - 1)
            $segments = @($wireLine.Substring(0, $splitAt), $wireLine.Substring($splitAt))
        } else {
            $segments = @($wireLine)
        }
        foreach ($segment in $segments) {
            $segmentBytes = [System.Text.Encoding]::ASCII.GetBytes($segment)
            $display = ([System.Text.Encoding]::ASCII.GetString($segmentBytes) -replace '[^\x20-\x7E\t]', '.').TrimEnd()
            $logLines += ("+{0:F3}s [{1}B] {2}" -f $time, $segmentBytes.Length, $display)
            $time += $LineSpacingSeconds
        }
    }
    [System.IO.File]::WriteAllLines($logPath, [string[]]$logLines, [System.Text.Encoding]::ASCII)

    return [pscustomobject]@{ LogPath = $logPath; BinPath = $binPath }
}

function Invoke-Classifier {
    param(
        [Parameter(Mandatory=$true)]$Fixture,
        [int]$ExpectedHeartbeatCount = 0,
        [double]$P0MinimumSpanSeconds = 0,
        [int]$TruncatedWindows = -1
    )

    $arguments = @(
        '-NoProfile',
        '-ExecutionPolicy', 'Bypass',
        '-File', $verifier,
        '-LogPath', $Fixture.LogPath
    )
    if ($ExpectedHeartbeatCount -gt 0) {
        $arguments += @('-ExpectedHeartbeatCount', [string]$ExpectedHeartbeatCount)
    }
    if ($P0MinimumSpanSeconds -gt 0) {
        $arguments += @('-P0MinimumSequenceSpanSeconds', [string]$P0MinimumSpanSeconds)
    }
    if ($TruncatedWindows -ge 0) {
        $arguments += @('-P0TruncatedMinimumSpanWindows', [string]$TruncatedWindows)
    }

    $quotedArguments = foreach ($argument in $arguments) {
        '"' + ([string]$argument).Replace('"', '\\"') + '"'
    }
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = (Get-Command powershell.exe).Source
    $startInfo.Arguments = ($quotedArguments -join ' ')
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true

    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $startInfo
    [void]$process.Start()
    $stdout = $process.StandardOutput.ReadToEnd()
    $stderr = $process.StandardError.ReadToEnd()
    $process.WaitForExit()
    return [pscustomobject]@{ Output = ($stdout + "`n" + $stderr); ExitCode = $process.ExitCode }
}
function Assert-Contains {
    param([string]$Text, [string]$Needle, [string]$Message)
    if (-not $Text.Contains($Needle)) { throw $Message }
}

$base = @(
    "U-Boot SPL 2026.10",
    "DRAM: 1024 MiB",
    "BL3-1: v1.0",
    "Next image address = 0x4a000000",
    "Next image spsr = 0x1d3",
    "H700_MINIMAL_LK_ENTRY",
    "H700_DIAG_BEGIN",
    "DIAG_CPSR=0x600001d3",
    "DIAG_SP=0x4a003cfc",
    "DIAG_WDT_CTRL=0x00000000",
    "DIAG_WDT_CFG=0x00000001",
    "DIAG_WDT_MODE=0x000000b1",
    "DIAG_DRAM0=0xffd6dfef",
    "DIAG_SELF0=0xea000407",
    "DIAG_SYSCFG=0x00003b02",
    "H700_DIAG_END"
)

try {
    # Valid P0 capture: exact sequence 1,2 followed by the expected stock fallback.
    $validPayload = @($base) + @(
        "H700_WDT_HEARTBEAT=0x00000001",
        "H700_WDT_HEARTBEAT=0x00000002",
        "HELLO! BOOT0 is starting!",
        "Linux version 4.9.170",
        "rg34xx login:"
    )
    $validFixture = New-CaptureFixture -Name "valid-p0" -Payload $validPayload
    # The fixture spaces lines 0.1 s apart, so a deliberately tiny span rule
    # keeps this case about sequence acceptance rather than window coverage.
    $valid = Invoke-Classifier -Fixture $validFixture -ExpectedHeartbeatCount 2 -P0MinimumSpanSeconds 0.05
    if ($valid.ExitCode -ne 6) { throw "Valid P0/fallback fixture expected exit 6; got $($valid.ExitCode). Output: $($valid.Output)" }
    Assert-Contains $valid.Output "P0 heartbeat sequence: PASS" "Valid P0 heartbeat sequence was not accepted."
    Assert-Contains $valid.Output "observed count: 2" "Valid P0 heartbeat count was not reported."
    Assert-Contains $valid.Output "P0 verdict  : PASS_HEARTBEATS_ONLY" "Valid P0 verdict label was not reported."
    Assert-Contains $valid.Output "CTRL=0 does not mean watchdog disabled" "WDT_CTRL register semantics were not explained."
    Assert-Contains $valid.Output "last heartbeat -> fallback:" "P0-to-fallback capture timing was not reported."
    if ($valid.Output.Contains("RTC GP14/GP15 attempt pair")) {
        throw "Stale RTC attempt-pair explanation remains in classifier output."
    }

    # Invalid P0 capture: count is right, but sequence 1,3 is not contiguous.
    $invalidPayload = @($base) + @(
        "H700_WDT_HEARTBEAT=0x00000001",
        "H700_WDT_HEARTBEAT=0x00000003",
        "HELLO! BOOT0 is starting!",
        "Linux version 4.9.170",
        "rg34xx login:"
    )
    $invalidFixture = New-CaptureFixture -Name "invalid-p0" -Payload $invalidPayload
    $invalid = Invoke-Classifier -Fixture $invalidFixture -ExpectedHeartbeatCount 2
    if ($invalid.ExitCode -ne 8) { throw "Invalid P0 fixture expected exit 8; got $($invalid.ExitCode). Output: $($invalid.Output)" }
    Assert-Contains $invalid.Output "FAIL_P0_HEARTBEAT_SEQUENCE" "Invalid P0 sequence did not fail with the dedicated verdict."
    Assert-Contains $invalid.Output "boot verdict: PASS_WITH_FALLBACK_BOOT" "Boot verdict should remain visible when P0 sub-check fails."

    # Legacy diagnostic capture: no heartbeats and no explicit expected count.
    $legacyPayload = @($base) + @(
        "HELLO! BOOT0 is starting!",
        "Linux version 4.9.170",
        "rg34xx login:"
    )
    $legacyFixture = New-CaptureFixture -Name "legacy-no-p0" -Payload $legacyPayload
    $legacy = Invoke-Classifier -Fixture $legacyFixture
    if ($legacy.ExitCode -ne 6) { throw "Legacy capture expected unchanged exit 6; got $($legacy.ExitCode). Output: $($legacy.Output)" }
    if ($legacy.Output.Contains("P0 watchdog heartbeat")) {
        throw "Legacy diagnostic capture unexpectedly entered the P0 heartbeat classifier."
    }

    Write-Host "PASS: valid P0 heartbeat sequence 1..2 is accepted with fallback boot."
    Write-Host "PASS: non-contiguous P0 heartbeat sequence is rejected with exit 8."
    Write-Host "PASS: legacy diagnostic capture without P0 heartbeats keeps its original verdict."
    Write-Host "PASS: watchdog CTRL readback semantics are described without RTC attempt-state claims."

    # Sequence completeness alone is not evidence: eight heartbeats squeezed
    # into a fraction of one window would also pass without any working feed.
    $tightPayload = @($base) + @(
        "H700_WDT_HEARTBEAT=0x00000001",
        "H700_WDT_HEARTBEAT=0x00000002",
        "H700_WDT_HEARTBEAT=0x00000003",
        "H700_WDT_HEARTBEAT=0x00000004",
        "H700_WDT_HEARTBEAT=0x00000005",
        "H700_WDT_HEARTBEAT=0x00000006",
        "H700_WDT_HEARTBEAT=0x00000007",
        "H700_WDT_HEARTBEAT=0x00000008",
        "HELLO! BOOT0 is starting!",
        "Linux version 4.9.170",
        "rg34xx login:"
    )
    $tightFixture = New-CaptureFixture -Name "tight-span-p0" -Payload $tightPayload
    $tight = Invoke-Classifier -Fixture $tightFixture -ExpectedHeartbeatCount 8 -P0MinimumSpanSeconds 16.7
    if ($tight.ExitCode -ne 8) { throw "Tight-span P0 fixture expected exit 8; got $($tight.ExitCode). Output: $($tight.Output)" }
    Assert-Contains $tight.Output "below the 16.7s window" "P0 span check did not explain the short sequence."
    Assert-Contains $tight.Output "FAIL_P0_HEARTBEAT_SEQUENCE" "Tight-span P0 capture did not use the dedicated verdict."

    # The same sequence, this time spread past one capsule window, must pass.
    $spreadFixture = New-CaptureFixture -Name "spread-span-p0-fragmented" -Payload $tightPayload -LineSpacingSeconds 3.0 -SplitHeartbeatLines
    $spread = Invoke-Classifier -Fixture $spreadFixture -ExpectedHeartbeatCount 8 -P0MinimumSpanSeconds 16.7
    if ($spread.ExitCode -ne 6) { throw "Spread-span P0 fixture expected exit 6; got $($spread.ExitCode). Output: $($spread.Output)" }
    Assert-Contains $spread.Output "P0 heartbeat sequence: PASS" "Window-spanning P0 sequence was not accepted."
    Assert-Contains $spread.Output "heartbeat 1 -> 8:" "P0 span was not reported."
    Assert-Contains $spread.Output "heartbeat 1: sequence=1, capture-chunk=+" "A fragmented heartbeat did not inherit its first-byte chunk timestamp."
    if ($spread.Output.Contains("capture-chunk timestamp unavailable")) {
        throw "A fragmented heartbeat lost its timestamp even though the raw .bin and chunk byte lengths match."
    }
    Write-Host "PASS: a complete sequence inside one window is rejected; a fragmented sequence spanning beyond it passes."

    # A capture window can end one heartbeat early. That is not a reset, but it
    # is not a complete count either, so it needs its own tier: contiguous run,
    # several windows of span, and no stock marker behind the LK marker.
    $truncatedPayload = @($base) + @(
        "H700_WDT_HEARTBEAT=0x00000001",
        "H700_WDT_HEARTBEAT=0x00000002",
        "H700_WDT_HEARTBEAT=0x00000003",
        "H700_WDT_HEARTBEAT=0x00000004",
        "H700_WDT_HEARTBEAT=0x00000005",
        "H700_WDT_HEARTBEAT=0x00000006",
        "H700_WDT_HEARTBEAT=0x00000007"
    )
    $truncatedFixture = New-CaptureFixture -Name "truncated-tail-p0" -Payload $truncatedPayload -LineSpacingSeconds 17.0
    $truncated = Invoke-Classifier -Fixture $truncatedFixture -ExpectedHeartbeatCount 8 -P0MinimumSpanSeconds 16.7
    if ($truncated.ExitCode -ne 9) { throw "Truncated-but-spanning P0 fixture expected exit 9; got $($truncated.ExitCode). Output: $($truncated.Output)" }
    Assert-Contains $truncated.Output "P0 heartbeat sequence: PASS (truncated tail)" "Truncated-but-spanning capture was not accepted on the truncated tier."
    Assert-Contains $truncated.Output "captured 7 of 8 lines" "Truncated tier did not report the observed count against the expected one."
    Assert-Contains $truncated.Output "P0 verdict  : PASS_P0_FEED_EXTENDS_WINDOW" "Truncated tier verdict label was not reported."
    Assert-Contains $truncated.Output "never inferred" "Truncated tier did not state that the missing line was not inferred."

    # Same truncation, but the run never reaches several windows: it must fail.
    $shortTruncatedFixture = New-CaptureFixture -Name "truncated-short-p0" -Payload $truncatedPayload -LineSpacingSeconds 0.5
    $shortTruncated = Invoke-Classifier -Fixture $shortTruncatedFixture -ExpectedHeartbeatCount 8 -P0MinimumSpanSeconds 16.7
    if ($shortTruncated.ExitCode -ne 8) { throw "Short truncated P0 fixture expected exit 8; got $($shortTruncated.ExitCode). Output: $($shortTruncated.Output)" }
    Assert-Contains $shortTruncated.Output "FAIL_P0_HEARTBEAT_SEQUENCE" "A truncated run with too little span was not rejected."

    # Truncation plus a stock marker means the SoC actually reset: also a failure.
    $truncatedFallbackPayload = @($truncatedPayload) + @(
        "HELLO! BOOT0 is starting!",
        "Linux version 4.9.170",
        "rg34xx login:"
    )
    $truncatedFallbackFixture = New-CaptureFixture -Name "truncated-fallback-p0" -Payload $truncatedFallbackPayload -LineSpacingSeconds 17.0
    $truncatedFallback = Invoke-Classifier -Fixture $truncatedFallbackFixture -ExpectedHeartbeatCount 8 -P0MinimumSpanSeconds 16.7
    if ($truncatedFallback.ExitCode -ne 8) { throw "Truncated-with-fallback P0 fixture expected exit 8; got $($truncatedFallback.ExitCode). Output: $($truncatedFallback.Output)" }
    Assert-Contains $truncatedFallback.Output "FAIL_P0_HEARTBEAT_SEQUENCE" "A truncated run followed by a stock marker was not rejected."

    # The tier can be switched off to restore strict count-only grading.
    $strictFixture = New-CaptureFixture -Name "truncated-strict-p0" -Payload $truncatedPayload -LineSpacingSeconds 17.0
    $strict = Invoke-Classifier -Fixture $strictFixture -ExpectedHeartbeatCount 8 -P0MinimumSpanSeconds 16.7 -TruncatedWindows 0
    if ($strict.ExitCode -ne 8) { throw "Strict count-only P0 fixture expected exit 8; got $($strict.ExitCode). Output: $($strict.Output)" }

    Write-Host "PASS: a truncated contiguous run spanning several windows passes on the truncated tier and names its missing tail."
    Write-Host "PASS: truncated runs with too little span, or followed by a stock marker, stay failures."
    Write-Host "PASS: -P0TruncatedMinimumSpanWindows 0 restores strict count-only grading."
}
finally {
    if (Test-Path -LiteralPath $root) {
        Remove-Item -LiteralPath $root -Recurse -Force
    }
}
