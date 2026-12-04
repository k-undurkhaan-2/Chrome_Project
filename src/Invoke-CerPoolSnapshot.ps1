[CmdletBinding()]
param(
    [string]$CerPath = 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe',

    [ValidateRange(0, 2147483647)]
    [int]$TargetProcessId = 0,

    [string]$DllPath,

    [ValidateRange(1, 10080)]
    [int]$TimeoutMinutes = 120
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $CerPath -PathType Leaf)) {
    throw "CER executable not found: $CerPath"
}
$cerExecutable = (Resolve-Path -LiteralPath $CerPath).Path
while ($TargetProcessId -eq 0) {
    $enteredProcessId = Read-Host 'Target PID'
    $validProcessId = [int]::TryParse($enteredProcessId, [ref]$TargetProcessId) -and $TargetProcessId -gt 0
    if (-not $validProcessId) {
        $TargetProcessId = 0
        Write-Host 'Enter a positive process ID.'
    }
}
$repository = Split-Path -Parent $PSScriptRoot
$source = Join-Path $PSScriptRoot 'cer_pool_snapshot_loader.cpp'
$cache = Join-Path $repository ('reports/{0}/cer-pool-cache' -f (Get-Date -Format 'yyyy-MM-dd'))
if (-not $DllPath) {
    $DllPath = Join-Path $repository ('reports/{0}/cer-pool-dll/cer_pool_snapshot.dll' -f (Get-Date -Format 'yyyy-MM-dd'))
}
if (-not (Test-Path -LiteralPath $DllPath -PathType Leaf)) {
    throw "Capture DLL not found: $DllPath. Run src/Build-CerPoolSnapshot.ps1 first or pass -DllPath."
}
$captureDll = (Resolve-Path -LiteralPath $DllPath).Path
$helpText = (& $cerExecutable --help | Out-String)
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect CER commands.' }
$supportsDll = $helpText -match '(?m)^\s+dll\s'
$previousDll = [Environment]::GetEnvironmentVariable('CER_POOL_SNAPSHOT_DLL', 'Process')

Push-Location -LiteralPath $repository
try {
    # Keep stdin attached to the operator. The CER REPL and --background compete
    # with the script for input, while isolated mode closes the script's stdin.
    if ($supportsDll) {
        Write-Host "Loading capture DLL through CER dll run: $captureDll"
        & $cerExecutable --pid $TargetProcessId dll run $captureDll --mode inproc `
            --timeout-ms ([long]$TimeoutMinutes * 60000)
    } else {
        Write-Host "Loading capture DLL through CER cpp compatibility entry: $captureDll"
        [Environment]::SetEnvironmentVariable('CER_POOL_SNAPSHOT_DLL', $captureDll, 'Process')
        & $cerExecutable --pid $TargetProcessId cpp $source --mode inproc --profile release `
            --timeout-ms ([long]$TimeoutMinutes * 60000) --cache $cache
    }
    $captureExitCode = $LASTEXITCODE
} finally {
    [Environment]::SetEnvironmentVariable('CER_POOL_SNAPSHOT_DLL', $previousDll, 'Process')
    Pop-Location
}
if ($captureExitCode -ne 0) {
    throw 'Collection operation FAILED. Inspect operation.json, the explicit error and any previously published results. Completeness and annotation status are recorded separately.'
}
