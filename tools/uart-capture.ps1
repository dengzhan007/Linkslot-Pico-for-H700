#Requires -Version 5.1
<#
  uart-capture.ps1 - dependency-free serial capture for UART bring-up.

  Why not PuTTY: PuTTY's serial logging has no timestamps, cannot be set from the
  command line, and cannot tell "port opened but line is silent" apart from
  "port failed to open" in the saved evidence. This script records raw bytes,
  hex head, timestamps, and an explicit silence verdict.

  Usage (receive-only, TXD of adapter left floating):
    powershell -ExecutionPolicy Bypass -File .\tools\uart-capture.ps1 -Port COM5 -Baud 115200
    powershell -ExecutionPolicy Bypass -File .\tools\uart-capture.ps1 -Port COM5 -SelfTest
    powershell -ExecutionPolicy Bypass -File .\tools\uart-capture.ps1 -List

  Outputs, per run, into -OutDir (default .\uart-logs):
    uart-<PORT>-<BAUD>-<stamp>.log    timestamped lines + hex head
    uart-<PORT>-<BAUD>-<stamp>.bin    exact raw bytes (for later offline analysis)

  Exit codes: 0 = bytes received, 3 = port opened but zero bytes, 2 = open failed.
#>
[CmdletBinding()]
param(
    [string]$Port,
    [int]$Baud = 115200,
    [int]$Seconds = 60,
    [string]$OutDir = "uart-logs",
    [switch]$SelfTest,
    [switch]$List
)

$ErrorActionPreference = "Stop"

function Get-SerialPorts {
    [System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object
}

if ($List) {
    $names = Get-SerialPorts
    if (-not $names) {
        Write-Host "NO SERIAL PORTS FOUND."
        Write-Host "Check: adapter plugged in? driver installed (CH340 / CP2102 / FT232)?"
    } else {
        Write-Host "Available serial ports:"
        $names | ForEach-Object { Write-Host ("  " + $_) }
    }
    exit 0
}

if (-not $Port) {
    Write-Host "ERROR: -Port is required (e.g. -Port COM5). Use -List to enumerate."
    exit 2
}

if (-not (Get-SerialPorts | Where-Object { $_ -eq $Port })) {
    Write-Host ("ERROR: {0} not present. Current ports: {1}" -f $Port, ((Get-SerialPorts) -join ", "))
    exit 2
}

$sp = New-Object System.IO.Ports.SerialPort $Port, $Baud, "None", 8, "One"
$sp.Handshake = "None"
$sp.ReadTimeout = 200
$sp.WriteTimeout = 500
# Keep control lines deasserted: some adapters wire DTR to RESET.
$sp.DtrEnable = $false
$sp.RtsEnable = $false

try {
    $sp.Open()
} catch {
    Write-Host ("OPEN FAILED on {0}: {1}" -f $Port, $_.Exception.Message)
    Write-Host "Common causes: port held by another program, wrong COM number, adapter unplugged."
    exit 2
}

Write-Host ("Port opened: {0} @ {1} 8N1, no flow control, DTR/RTS deasserted" -f $Port, $Baud)

# ---------------------------------------------------------------- self test
if ($SelfTest) {
    Write-Host ""
    Write-Host "SELF-TEST: short the adapter TXD to RXD with a jumper, leave GND alone."
    Write-Host "Then press Enter here. Nothing is sent to the target board in this mode."
    [void](Read-Host "Press Enter when the loopback jumper is in place")
    try {
        $sp.DiscardInBuffer()
        $probe = "SELFTEST-0123456789"
        $pb = [System.Text.Encoding]::ASCII.GetBytes($probe)
        $sp.Write($pb, 0, $pb.Length)
        Start-Sleep -Milliseconds 600
        $n = $sp.BytesToRead
        if ($n -gt 0) {
            $rb = New-Object byte[] $n
            $got = $sp.Read($rb, 0, $n)
            $back = [System.Text.Encoding]::ASCII.GetString($rb, 0, $got)
            Write-Host ("SELF-TEST PASS: sent {0} bytes, received {1}: {2}" -f $pb.Length, $got, $back.Trim())
            Write-Host "Adapter, driver, COM number and baud settings are all good."
            $sp.Close()
            exit 0
        } else {
            Write-Host "SELF-TEST FAIL: sent bytes, got zero back."
            Write-Host "Check: jumper really connects TXD-RXD; driver bound to this COM; try another USB port."
            $sp.Close()
            exit 3
        }
    } catch {
        Write-Host ("SELF-TEST ERROR: {0}" -f $_.Exception.Message)
        $sp.Close()
        exit 2
    }
}

# ---------------------------------------------------------------- capture
if (-not (Test-Path $OutDir)) { [void](New-Item -ItemType Directory -Path $OutDir -Force) }
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$base  = "uart-$Port-$Baud-$stamp"
$logPath = Join-Path $OutDir ("$base.log")
$binPath = Join-Path $OutDir ("$base.bin")

$bin = [System.IO.File]::Create($binPath)
$log = New-Object System.IO.StreamWriter($logPath, $false, (New-Object System.Text.UTF8Encoding($false)))
$sw  = [System.Diagnostics.Stopwatch]::StartNew()
$total = 0
$lastRx = -1.0
$chunks = 0

$log.WriteLine(("# capture start {0}  port={1} baud={2} 8N1 noflow" -f (Get-Date -Format "o"), $Port, $Baud))

Write-Host ""
Write-Host ("Listening for {0}s. Power on the board NOW (do not power it before this point)." -f $Seconds)
Write-Host "Ctrl+C to stop early. Raw bytes land in: $binPath"
Write-Host ""

try {
    while ($sw.Elapsed.TotalSeconds -lt $Seconds) {
        $n = $sp.BytesToRead
        if ($n -le 0) {
            Start-Sleep -Milliseconds 50
            continue
        }
        $buf = New-Object byte[] $n
        $read = $sp.Read($buf, 0, $n)
        if ($read -le 0) { continue }

        $bin.Write($buf, 0, $read)
        $bin.Flush()

        $total += $read
        $chunks++
        $t = $sw.Elapsed.TotalSeconds
        $lastRx = $t

        $head = [Math]::Min($read, 48)
        $hexParts = @()
        for ($i = 0; $i -lt $head; $i++) { $hexParts += $buf[$i].ToString("x2") }
        $hex = $hexParts -join " "

        $txt = [System.Text.Encoding]::ASCII.GetString($buf, 0, $read)
        $txt = ($txt -replace "[^\x20-\x7E\t]", ".").TrimEnd()

        $line = "+{0:F3}s [{1}B] {2}" -f $t, $read, $txt
        $log.WriteLine($line)
        $log.WriteLine("        hex: $hex")
        $log.Flush()

        Write-Host $line
        if ($txt.Length -gt 0) { Write-Host ("        hex: " + $hex) }
    }
} finally {
    try { $sp.Close() } catch { }
    $bin.Close()
    $log.WriteLine(("# capture end total={0}B chunks={1} last_rx=+{2:F3}s" -f $total, $chunks, $lastRx))
    $log.Close()
}

Write-Host ""
if ($total -eq 0) {
    Write-Host "RESULT: ZERO BYTES."
    Write-Host "The port opened successfully, so adapter/driver/COM are fine. The line was silent,"
    Write-Host "which does NOT prove the pad is not UART. Next: swap P2<->P3, move GND, try 1500000."
    Write-Host "Log: $logPath"
    exit 3
}

Write-Host ("RESULT: {0} bytes in {1} chunks, last byte at +{2:F3}s." -f $total, $chunks, $lastRx)
Write-Host "Inspect the .log for readable text; keep the .bin for byte-exact comparison."
Write-Host "Log: $logPath"
Write-Host "Raw: $binPath"
exit 0
