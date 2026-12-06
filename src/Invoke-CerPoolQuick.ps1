[CmdletBinding()]
param(
    [ValidateSet('Start')]
    [string]$Action = 'Start',

    [ValidateRange(0, 2147483647)]
    [int]$TargetProcessId = 0,

    [string]$CerPath = 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe',

    [ValidateRange(1, 10080)]
    [int]$TimeoutMinutes = 120
)

$ErrorActionPreference = 'Stop'
# Do not use Mandatory or Read-Host: the PID must be supplied before launching.
if ($TargetProcessId -le 0) {
    throw 'INVALID_PARAMETER: pass -TargetProcessId with a positive PID before starting.'
}
if (-not (Test-Path -LiteralPath $CerPath -PathType Leaf)) {
    throw "CER executable not found: $CerPath"
}
$cerExecutable = (Resolve-Path -LiteralPath $CerPath).Path
$packageDirectory = $PSScriptRoot
$dllName = 'cer_pool_snapshot_quick.dll'
if (-not (Test-Path -LiteralPath (Join-Path $packageDirectory $dllName) -PathType Leaf)) {
    $repository = Split-Path -Parent $PSScriptRoot
    $packageDirectory = Join-Path $repository ('reports/{0}/cer-pool-quick' -f (Get-Date -Format 'yyyy-MM-dd'))
}
$dllPath = Join-Path $packageDirectory $dllName
$buildPath = Join-Path $packageDirectory 'build.json'
if (-not (Test-Path -LiteralPath $dllPath -PathType Leaf) -or
    -not (Test-Path -LiteralPath $buildPath -PathType Leaf)) {
    throw 'Quick capture package not found. Run src/Build-CerPoolSnapshot.ps1 -Quick and use its packaged launcher.'
}
$build = Get-Content -LiteralPath $buildPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($build.collector_mode -ne 'quick' -or
    (Get-FileHash -LiteralPath $dllPath -Algorithm SHA256).Hash -ne $build.dll_sha256) {
    throw 'FILE_VALIDATION_FAILED: quick capture DLL does not match its build receipt.'
}
if (-not $build.working_directory -or -not (Test-Path -LiteralPath $build.working_directory -PathType Container)) {
    throw 'INVALID_PARAMETER: the output working directory recorded in build.json does not exist.'
}
$captureDll = (Resolve-Path -LiteralPath $dllPath).Path
Push-Location -LiteralPath $build.working_directory
try {
    Write-Host "Starting quick pool capture for PID $TargetProcessId. Only true_addr is requested after capture."
    # Foreground inproc keeps the operator's stdin attached for the final label.
    & $cerExecutable --pid $TargetProcessId dll run $captureDll --mode inproc `
        --timeout-ms ([long]$TimeoutMinutes * 60000)
    $captureExitCode = $LASTEXITCODE
} finally { Pop-Location }
if ($captureExitCode -ne 0) {
    throw 'Collection operation FAILED. Inspect the explicit error, operation.json and any previously published results. Completeness and annotation status are recorded separately.'
}
