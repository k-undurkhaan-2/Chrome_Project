[CmdletBinding()]
param(
    [ValidateSet('Start', 'Stop', 'Status')][string]$Action = 'Start',
    [ValidateRange(0, 2147483647)][int]$TargetProcessId = 0,
    [string]$DllPath,
    [string]$CerPath = 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe',
    [ValidateRange(1, 10080)][int]$TimeoutMinutes = 1440,
    [ValidateRange(1, 300)][int]$StopWaitSeconds = 30
)
$ErrorActionPreference = 'Stop'
if (-not $DllPath) {
    $DllPath = Join-Path $PSScriptRoot 'cer_id1.dll'
    if (-not (Test-Path -LiteralPath $DllPath)) {
        $versionHeader = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'id1/version.hpp') -Raw
        $productVersion = [regex]::Match($versionHeader, '#define ID1_VERSION_STRING "([0-9]+\.[0-9]+\.[0-9]+)"').Groups[1].Value
        if (-not $productVersion) { throw 'Missing native ID1 product version.' }
        $DllPath = Join-Path (Split-Path -Parent $PSScriptRoot) ('reports/{0}/cer-id1-v{1}-build/cer_id1.dll' -f (Get-Date -Format 'yyyy-MM-dd'), $productVersion)
    }
}
$dll = (Resolve-Path -LiteralPath $DllPath).Path
$folder = Split-Path -Parent $dll
$configPath = Join-Path $folder 'cer_id1.json'
$config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $TargetProcessId) { $TargetProcessId = [int]$config.target_pid }
if (-not $TargetProcessId -and $Action -eq 'Start') {
    $entered = Read-Host 'Target PID'
    if (-not [int]::TryParse($entered, [ref]$TargetProcessId) -or $TargetProcessId -le 0) { throw 'Enter a positive PID.' }
}
if ($TargetProcessId -le 0) { throw 'Pass -TargetProcessId or set target_pid in cer_id1.json.' }
$statusPath = Join-Path $folder ('cer_id1.{0}.status.json' -f $TargetProcessId)
$mutexName = 'Local\CER_ID1_running_{0}' -f $TargetProcessId
$stopName = 'Local\CER_ID1_stop_{0}' -f $TargetProcessId
if ($Action -eq 'Status') {
    if (-not (Test-Path -LiteralPath $statusPath)) { throw "No status for PID $TargetProcessId in $folder" }
    $status = Get-Content -LiteralPath $statusPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $active = $false
    $mutex = $null
    try {
        $mutex = [Threading.Mutex]::OpenExisting($mutexName)
        $acquired = $false
        try { $acquired = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $acquired = $true }
        if ($acquired) { $mutex.ReleaseMutex() } else { $active = $true }
    } catch [Threading.WaitHandleCannotBeOpenedException] {
        $active = $false
    } finally { if ($mutex) { $mutex.Dispose() } }
    $status | Add-Member -NotePropertyName session_active -NotePropertyValue $active
    if ($status.running -and -not $active) { $status.state = 'INTERRUPTED'; $status.running = $false }
    $status | ConvertTo-Json -Depth 8
    return
}
if ($Action -eq 'Stop') {
    $stop = $null
    $mutex = $null
    try {
        try {
            $mutex = [Threading.Mutex]::OpenExisting($mutexName)
            $stop = [Threading.EventWaitHandle]::OpenExisting($stopName)
        } catch [Threading.WaitHandleCannotBeOpenedException] {
            Write-Host "No active ID1 session for PID $TargetProcessId."
            return
        }
        $null = $stop.Set()
        $acquired = $false
        try { $acquired = $mutex.WaitOne([TimeSpan]::FromSeconds($StopWaitSeconds)) }
        catch [Threading.AbandonedMutexException] { $acquired = $true }
        if (-not $acquired) { throw 'Stop requested; still waiting for the native call to finish. Use Ctrl+C in the Start terminal to cancel a CER scan, then check Status. No completion is claimed.' }
        $mutex.ReleaseMutex()
        Write-Host "ID1 stopped for PID $TargetProcessId. The previous value was not restored."
    } finally {
        if ($stop) { $stop.Dispose() }
        if ($mutex) { $mutex.Dispose() }
    }
    return
}
$cer = (Resolve-Path -LiteralPath $CerPath).Path
if (-not (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $cer) 'cer-script-host.exe'))) { throw 'The CER package must include cer-script-host.exe for isolated execution.' }
# Serialize starts using this package, including the config update and DLL load.
$packageLock = [IO.File]::Open((Join-Path $folder 'cer_id1.session.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
try {
    $config.target_pid = $TargetProcessId
    [IO.File]::WriteAllText($configPath, ($config | ConvertTo-Json -Depth 12) + "`n", [Text.UTF8Encoding]::new($false))
    $productVersion = (Get-Item -LiteralPath $dll).VersionInfo.ProductVersion
    Write-Host "Starting ID1 v$productVersion for PID $TargetProcessId using CER isolated mode (external cer-script-host.exe)."
    Write-Host "Status file: $statusPath"
    Write-Host "Stop: Ctrl+C here, or run this launcher with -Action Stop -TargetProcessId $TargetProcessId in another terminal."
    & $cer --pid $TargetProcessId dll run $dll --mode isolated --timeout-ms ([long]$TimeoutMinutes * 60000)
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "CER ID1 exited with code $code. Inspect the CLI error and $statusPath." }
} finally { $packageLock.Dispose() }
