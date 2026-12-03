[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('ui','game')]
    [string]$Phase,
    [string]$Serial = '',
    [ValidateRange(10,300)]
    [int]$Seconds = 30,
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$OutputRoot = '',
    [switch]$NoPrompt,
    [ValidateRange(5,120)]
    [int]$AdbTimeoutSeconds = 20
)

$ErrorActionPreference = 'Stop'

function ConvertTo-WindowsArgument([string]$Argument) {
    if ($Argument.Length -gt 0 -and $Argument -notmatch '[\s"]') { return $Argument }
    $builder = New-Object System.Text.StringBuilder
    [void]$builder.Append('"')
    $slashes = 0
    foreach ($ch in $Argument.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') {
            for ($i = 0; $i -lt (2 * $slashes + 1); $i++) { [void]$builder.Append('\') }
            [void]$builder.Append('"')
        } else {
            for ($i = 0; $i -lt $slashes; $i++) { [void]$builder.Append('\') }
            [void]$builder.Append($ch)
        }
        $slashes = 0
    }
    for ($i = 0; $i -lt (2 * $slashes); $i++) { [void]$builder.Append('\') }
    [void]$builder.Append('"')
    return $builder.ToString()
}

function Invoke-AdbText([string[]]$AdbArgs) {
    # Bounded wait: a stale ADB transport cannot keep an agent terminal blocked forever.
    $adbCommand = Get-Command adb -ErrorAction Stop
    $adbPath = if ($adbCommand.Source) { $adbCommand.Source } else { $adbCommand.Path }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $adbPath
    $psi.Arguments = (($AdbArgs | ForEach-Object { ConvertTo-WindowsArgument ([string]$_) }) -join ' ')
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    try {
        if (-not $proc.Start()) { throw 'Could not start adb.' }
        $stdoutTask = $proc.StandardOutput.ReadToEndAsync()
        $stderrTask = $proc.StandardError.ReadToEndAsync()
        if (-not $proc.WaitForExit($AdbTimeoutSeconds * 1000)) {
            try { $proc.Kill() } catch {}
            throw "adb timed out after $AdbTimeoutSeconds seconds: adb $($AdbArgs -join ' ')"
        }
        $proc.WaitForExit()
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()
        if ($proc.ExitCode -ne 0) {
            throw "adb $($AdbArgs -join ' ') failed ($($proc.ExitCode)): $($stdout + $stderr)"
        }
        return ($stdout + $stderr).TrimEnd([char]13,[char]10)
    } finally {
        $proc.Dispose()
    }
}

function Save-AdbText([string]$Name, [string[]]$AdbArgs) {
    $value = Invoke-AdbText $AdbArgs
    [IO.File]::WriteAllText((Join-Path $OutDir $Name), $value + "`n", [Text.UTF8Encoding]::new($false))
    return $value
}

function Get-DisplayIrqRows([string]$Text) {
    $rows = @()
    foreach ($line in ($Text -split "`r?`n")) {
        if ($line -match '^\s*(\d+):\s+((?:\d+\s+)+)(.*)$' -and $Matches[3] -match '(?i)dispaly|display|lcd|tcon|de[0-9._-]') {
            $counts = @([regex]::Matches($Matches[2], '\d+') | ForEach-Object { [int64]$_.Value })
            $rows += [pscustomobject]@{
                irq=[int]$Matches[1]; counts=$counts; label=$Matches[3].Trim()
                total=([int64](($counts | Measure-Object -Sum).Sum))
            }
        }
    }
    return ,$rows
}

if (-not (Get-Command adb -ErrorAction SilentlyContinue)) { throw 'adb was not found in PATH.' }
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { throw 'python was not found in PATH; the FDT parser requires Python 3.' }
$pythonPath = if ($python.Source) { $python.Source } else { $python.Path }
$parser = Join-Path $RepoRoot 'tools/inspect_h700_fdt.py'
if (-not (Test-Path $parser)) { throw "FDT parser not found: $parser (pass -RepoRoot pointing at the project checkout)." }

$devices = Invoke-AdbText @('devices')
$connected = @($devices -split "`r?`n" | Where-Object { $_ -match '^\S+\s+device$' } | ForEach-Object { ($_ -split '\s+')[0] })
if ([string]::IsNullOrWhiteSpace($Serial)) {
    if ($connected.Count -ne 1) { throw "Expected exactly one connected adb device; found $($connected.Count). Pass -Serial explicitly.`n$devices" }
    $Serial = $connected[0]
} elseif ($connected -notcontains $Serial) {
    throw "ADB serial '$Serial' is not in device state. Connected: $($connected -join ', ')"
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
if ([string]::IsNullOrWhiteSpace($OutputRoot)) { $OutputRoot = Join-Path $RepoRoot 'reports/pvaibhav-slot-runtime' }
$OutDir = Join-Path $OutputRoot "$stamp-$Phase"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

Write-Host "Device: $Serial"
Write-Host "Phase: $Phase; duration: $Seconds seconds"
if ($Phase -eq 'ui') {
    Write-Host 'Keep slot-pvaibhav on its main UI. During sampling, scroll a few menus/pages at a normal pace.'
} else {
    Write-Host 'Keep a game running in slot-pvaibhav at a representative scene. Do not pause or open menus.'
}
if (-not $NoPrompt) { [void](Read-Host 'Press Enter when the device is ready to start read-only sampling') }

# Static read-only identity and display snapshots.
$null = Save-AdbText 'device.txt' @('-s',$Serial,'shell','uname','-a')
$display = Save-AdbText 'display-state.txt' @('-s',$Serial,'shell','sh','-c','cat /sys/class/disp/disp/attr/sys 2>/dev/null || echo NOT_PRESENT')
$null = Save-AdbText 'framebuffer.txt' @('-s',$Serial,'shell','sh','-c','for a in name mode modes virtual_size stride pan bits_per_pixel; do f=/sys/class/graphics/fb0/$a; if [ -r "$f" ]; then echo "[$a]"; cat "$f"; else echo "[$a] NOT_PRESENT"; fi; done; echo "[/proc/fb]"; cat /proc/fb 2>/dev/null || true')
$null = Save-AdbText 'display-clocks.txt' @('-s',$Serial,'shell','sh','-c','f=/sys/kernel/debug/clk/clk_summary; if [ -r "$f" ]; then grep -iE "pll_video|tcon|display|disp|lcd|de_clk" "$f"; else echo NOT_PRESENT; fi')
$null = Save-AdbText 'kernel-and-cpu.txt' @('-s',$Serial,'shell','sh','-c','echo [uname]; uname -a; echo [online]; cat /sys/devices/system/cpu/online 2>/dev/null || true; echo [governor]; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || true; echo [min]; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_min_freq 2>/dev/null || true; echo [max]; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq 2>/dev/null || true; echo [processes]; ps -A 2>/dev/null || ps')
$null = Save-AdbText 'thermal-zones.txt' @('-s',$Serial,'shell','sh','-c','for d in /sys/class/thermal/thermal_zone*; do [ -d "$d" ] || continue; echo "-- $d --"; for a in type temp; do [ -r "$d/$a" ] && { echo "[$a]"; cat "$d/$a"; }; done; done')
$null = Save-AdbText 'refresh-control-availability.txt' @('-s',$Serial,'shell','sh','-c','for f in /sys/class/sunxi_dump/write /sys/class/sunxi_dump/dump; do if [ -e "$f" ]; then ls -l "$f"; else echo "NOT_PRESENT: $f"; fi; done')
$null = Save-AdbText 'slot-state-candidates.txt' @('-s',$Serial,'shell','sh','-c','for f in /mnt/SDCARD/Config/slot.state /mnt/SDCARD/config/slot.state /mnt/sdcard/Config/slot.state /mnt/SDCARD/.userdata/slot-pvaibhav/Config/slot.state /mnt/SDCARD/.userdata/slot-pvaibhav/config/slot.state /mnt/SDCARD/.userdata/slot-pvaibhav/slot.state; do if [ -r "$f" ]; then echo "-- $f --"; cat "$f"; fi; done; echo [userdata_candidates]; for d in /mnt/SDCARD/.userdata/slot-pvaibhav /mnt/SDCARD/.userdata/slot-pvaibhav/Config /mnt/SDCARD/.userdata/slot-pvaibhav/config; do [ -e "$d" ] && ls -ld "$d"; done')

# Pull the live flattened device tree and parse exact lcd_* timing fields.
$dtb = Join-Path $OutDir 'live-fdt.dtb'
try {
    $null = Invoke-AdbText @('-s',$Serial,'pull','/sys/firmware/fdt',$dtb)
    if (Test-Path $dtb) {
        $parsed = & $pythonPath -B $parser $dtb -o (Join-Path $OutDir 'live-fdt.json') 2>&1
        if ($LASTEXITCODE -ne 0) {
            [IO.File]::WriteAllText((Join-Path $OutDir 'fdt-parser-error.txt'), (($parsed | Out-String) + "`n"), [Text.UTF8Encoding]::new($false))
        }
    }
} catch {
    [IO.File]::WriteAllText((Join-Path $OutDir 'fdt-unavailable.txt'), ($_.Exception.Message + "`n"), [Text.UTF8Encoding]::new($false))
}

# Detect the real frontend despite BaseOS multi-frontend naming. The process
# may have comm=slot, comm=slot-pvaibhav, or an executable under .system/slot-pvaibhav.
$processScanCommand = @'
for p in /proc/[0-9]*; do
    [ -r "$p/comm" ] || continue
    pid=${p##*/}
    comm=$(cat "$p/comm" 2>/dev/null | tr -d '\r\n')
    cmd=$(tr '\000' ' ' < "$p/cmdline" 2>/dev/null || true)
    exe=$(readlink "$p/exe" 2>/dev/null || true)
    match=0
    case "$comm" in slot|slot-pvaibhav|slot-pvaibhav*) match=1 ;; esac
    case "$cmd $exe" in *slot-pvaibhav*|*'/.system/slot/'*|*'/.system/slot-pvaibhav/'*) match=1 ;; esac
    if [ "$match" -eq 1 ]; then printf '%s\t%s\t%s\t%s\n' "$pid" "$comm" "$exe" "$cmd"; fi
done
'@
$processRows = Invoke-AdbText @('-s',$Serial,'shell','sh','-c',$processScanCommand)
[IO.File]::WriteAllText((Join-Path $OutDir 'slot-process-scan.txt'), $processRows + "`n", [Text.UTF8Encoding]::new($false))
$null = Save-AdbText 'process-snapshot.txt' @('-s',$Serial,'shell','sh','-c','ps -A 2>/dev/null || ps')
$pids = @()
foreach ($row in ($processRows -split "`r?`n")) {
    if ($row -match '^(\d+)\t') { $pids += $Matches[1] }
}
$pids = @($pids | Select-Object -Unique)
[IO.File]::WriteAllText((Join-Path $OutDir 'slot-pids.txt'), (($pids -join "`n") + "`n"), [Text.UTF8Encoding]::new($false))
if ($pids.Count -eq 0) {
    [IO.File]::WriteAllText((Join-Path $OutDir 'process-warning.txt'), "No matching Slot process found. Display sampling continues, but frontend/core attribution is missing.`n", [Text.UTF8Encoding]::new($false))
}
foreach ($slotPid in $pids) {
    $procDir = Join-Path $OutDir "proc-$slotPid"
    New-Item -ItemType Directory -Force -Path $procDir | Out-Null
    foreach ($entry in @(@('comm','comm'),@('cmdline','cmdline'),@('status','status'),@('stat','stat'),@('maps','maps'),@('mountinfo','mountinfo'))) {
        $raw = Invoke-AdbText @('-s',$Serial,'shell','sh','-c',"cat /proc/$slotPid/$($entry[0]) 2>/dev/null || true")
        [IO.File]::WriteAllText((Join-Path $procDir $entry[1]), $raw + "`n", [Text.UTF8Encoding]::new($false))
    }
    foreach ($entry in @(@('exe','exe.txt'),@('cwd','cwd.txt'))) {
        $raw = Invoke-AdbText @('-s',$Serial,'shell','sh','-c',"readlink /proc/$slotPid/$($entry[0]) 2>/dev/null || true")
        [IO.File]::WriteAllText((Join-Path $procDir $entry[1]), $raw + "`n", [Text.UTF8Encoding]::new($false))
    }
    $envCommand = "tr '\000' '\n' < /proc/$slotPid/environ 2>/dev/null | grep -E '^(SLOT_ROOT|SLOT_[A-Z0-9_]*|BASEOS_[A-Z0-9_]*|SYSTEM_PATH|DEVICE|PLATFORM|HOME|XDG_CONFIG_HOME)=' || true"
    $envText = Invoke-AdbText @('-s',$Serial,'shell','sh','-c',$envCommand)
    [IO.File]::WriteAllText((Join-Path $procDir 'selected-environ.txt'), $envText + "`n", [Text.UTF8Encoding]::new($false))
}

# Sample interrupt counters plus vendor-reported scanout fps. This is read-only.
$samples = @()
$irqRawDir = Join-Path $OutDir 'interrupt-samples'
New-Item -ItemType Directory -Force -Path $irqRawDir | Out-Null
$timer = [Diagnostics.Stopwatch]::StartNew()
$index = 0
while ($timer.Elapsed.TotalSeconds -lt $Seconds) {
    $now = [DateTimeOffset]::Now
    $irqText = Invoke-AdbText @('-s',$Serial,'shell','cat','/proc/interrupts')
    $dispText = Invoke-AdbText @('-s',$Serial,'shell','sh','-c','cat /sys/class/disp/disp/attr/sys 2>/dev/null || echo NOT_PRESENT')
    $cpuText = Invoke-AdbText @('-s',$Serial,'shell','sh','-c','cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null || echo NOT_PRESENT')
    $tempText = Invoke-AdbText @('-s',$Serial,'shell','sh','-c','cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo NOT_PRESENT')
    $rawName = ('interrupts-{0:D3}.txt' -f $index)
    [IO.File]::WriteAllText((Join-Path $irqRawDir $rawName), $irqText + "`n", [Text.UTF8Encoding]::new($false))
    $irqRows = @(Get-DisplayIrqRows $irqText)
    $fps = $null; $refFps = $null; $cpu = $null; $temp = $null
    if ($dispText -match '(?i)fps\s*:\s*([0-9.]+)') { $fps = [double]$Matches[1] }
    if ($dispText -match '(?i)ref_fps\s*:\s*([0-9.]+)') { $refFps = [double]$Matches[1] }
    if ($cpuText -match '\d+') { $cpu = [int64]$Matches[0] }
    if ($tempText -match '-?\d+') { $temp = [int64]$Matches[0] }
    $samples += [pscustomobject]@{
        sample=$index; timestamp=$now.ToString('o'); elapsed_s=[Math]::Round($timer.Elapsed.TotalSeconds,3)
        display_fps_reported=$fps; ref_fps_reported=$refFps; cpu0_scaling_khz=$cpu; thermal_zone0_millic=$temp
        display_irqs=@($irqRows | ForEach-Object { [pscustomobject]@{irq=$_.irq;label=$_.label;total=$_.total;cpu_counts=$_.counts} })
    }
    $index++
    Start-Sleep -Milliseconds 800
}
$samples | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $OutDir 'samples.json')

# Capture process information once more in case the emulator core loaded after launch.
$processRowsEnd = Invoke-AdbText @('-s',$Serial,'shell','sh','-c',$processScanCommand)
[IO.File]::WriteAllText((Join-Path $OutDir 'slot-process-scan-end.txt'), $processRowsEnd + "`n", [Text.UTF8Encoding]::new($false))

# Compute each display-labelled IRQ's estimated rate from counter deltas.
$rateRows = @()
if ($samples.Count -ge 2) {
    $first = $samples[0]; $last = $samples[-1]
    $span = $last.elapsed_s - $first.elapsed_s
    if ($span -gt 0) {
        $firstIrqs = @{}; foreach ($i in $first.display_irqs) { $firstIrqs[[string]$i.irq] = [int64]$i.total }
        foreach ($i in $last.display_irqs) {
            $key = [string]$i.irq
            if ($firstIrqs.ContainsKey($key)) {
                $delta = [int64]$i.total - $firstIrqs[$key]
                $rateRows += [pscustomobject]@{irq=$i.irq;label=$i.label;delta=$delta;seconds=[Math]::Round($span,3);hz=[Math]::Round(($delta / $span),3)}
            }
        }
    }
}
$rateRows | Format-Table -AutoSize | Out-String | Set-Content -Encoding UTF8 (Join-Path $OutDir 'display-irq-rates.txt')

$summary = @(
    "# pvaibhav/slot runtime capture ($Phase)", "", "- Serial: $Serial", "- Phase: $Phase",
    "- Samples: $($samples.Count)", "- Requested duration: $Seconds seconds",
    "- Slot PID(s) from /proc scan: $($pids -join ', ')", "", "## Display IRQ rates", "",
    '| IRQ | label | delta | seconds | estimated Hz |', '|---:|---|---:|---:|---:|'
)
foreach ($r in $rateRows) { $summary += "| $($r.irq) | $($r.label) | $($r.delta) | $($r.seconds) | $($r.hz) |" }
$summary += @(
    "", 'IRQ rates are kernel interrupt-counter deltas (scanout/vblank proxies), not UI present FPS or emulator committed game FPS.',
    'The vendor `fps` and `ref_fps` values are driver reports; `ref_fps` may be stale.',
    'Process discovery matches comm, cmdline and executable path, including generic `slot` binaries launched from `.system/slot-pvaibhav`.',
    'No mode-set, MMIO, `sunxi_dump` write, input injection, ROM/save write, or boot-package write is performed.'
)
$summary -join "`n" | Set-Content -Encoding UTF8 (Join-Path $OutDir 'SUMMARY.md')

Write-Host "Capture completed: $OutDir"
Write-Host 'Display IRQ rates:'
$rateRows | Format-Table -AutoSize
if ($pids.Count -eq 0) { Write-Warning 'No Slot process matched. Display samples are still useful, but frontend/core attribution is missing.' }
Write-Host 'Review live-fdt.json, display-state.txt, slot-process-scan.txt, samples.json and proc-*/maps.'
