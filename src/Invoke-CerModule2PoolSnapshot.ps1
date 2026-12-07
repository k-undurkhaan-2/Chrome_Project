[CmdletBinding()]
param(
    [string]$ConfigPath,
    [ValidateRange(0, 2147483647)][int]$TargetProcessId = 0,
    [string]$CerPath,
    [string]$DllPath,
    [string]$OutputDirectory,
    [ValidateRange(1, 10080)][int]$TimeoutMinutes = 120
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Get-Setting($Object, [string]$Name, $Default) {
    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property) { return $Default }
    return $property.Value
}
function Read-Answer([string]$Prompt) {
    if ([Console]::IsInputRedirected) {
        Write-Host ($Prompt + ': ') -NoNewline
        return [Console]::ReadLine()
    }
    return Read-Host $Prompt
}
function Read-Default([string]$Prompt, [string]$Default) {
    $answer = Read-Answer "$Prompt [$Default]"
    if ($null -eq $answer) { throw 'Input ended during capture configuration.' }
    if (-not $answer.Trim()) { return $Default }
    return $answer.Trim()
}
function Convert-Unsigned($Value, [bool]$Hexadecimal = $false) {
    if ($null -eq $Value -or $Value -is [bool]) { throw 'Enter an unsigned integer.' }
    $digits = [Convert]::ToString($Value, [Globalization.CultureInfo]::InvariantCulture)
    if ($digits -match '^0[xX]') { $digits = $digits.Substring(2); $Hexadecimal = $true }
    $style = if ($Hexadecimal) { [Globalization.NumberStyles]::AllowHexSpecifier } else { [Globalization.NumberStyles]::None }
    [UInt64]$parsed = 0
    if (-not [UInt64]::TryParse($digits, $style, [Globalization.CultureInfo]::InvariantCulture, [ref]$parsed)) {
        throw "Invalid or overflowing unsigned integer: $Value"
    }
    return $parsed
}
function Write-JsonAtomic([string]$Path, $Value) {
    $temporary = $Path + '.pending'
    $bytes = [Text.UTF8Encoding]::new($false).GetBytes(($Value | ConvertTo-Json -Depth 20) + "`n")
    $stream = [IO.File]::Open($temporary, [IO.FileMode]::Create, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $stream.Write($bytes, 0, $bytes.Length); $stream.Flush($true) } finally { $stream.Dispose() }
    if ([IO.File]::Exists($Path)) { [IO.File]::Replace($temporary, $Path, [System.Management.Automation.Language.NullString]::Value) }
    else { [IO.File]::Move($temporary, $Path) }
}
function Read-Json([string]$Path) {
    return Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
}
function Get-Sha256([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    $hash = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
    finally { $hash.Dispose(); $stream.Dispose() }
}

$settings = [PSCustomObject]@{}
if ($ConfigPath) {
    $settings = Read-Json (Resolve-Path -LiteralPath $ConfigPath).Path
    if ((Get-Setting $settings 'schema' '') -ne 'cer-module2-pool-config/v1') { throw 'Unsupported module2 configuration schema.' }
}
if ((Get-Setting $settings 'value_type' 'u32') -cne 'u32' -or (Convert-Unsigned (Get-Setting $settings 'value' 3)) -ne 3) {
    throw 'Module2 capture requires exact u32=3.'
}
if (-not $PSBoundParameters.ContainsKey('TargetProcessId')) {
    $configuredPid = Convert-Unsigned (Get-Setting $settings 'target_pid' 0)
    if ($configuredPid -gt [int]::MaxValue) { throw 'Invalid target PID.' }
    $TargetProcessId = [int]$configuredPid
}
if (-not $TargetProcessId) {
    $answer = Read-Answer 'Target PID'
    if ($null -eq $answer -or -not [int]::TryParse($answer, [ref]$TargetProcessId) -or $TargetProcessId -le 0) {
        throw 'Enter a positive target PID.'
    }
}
if (-not $PSBoundParameters.ContainsKey('CerPath')) {
    $CerPath = Get-Setting $settings 'cer_path' 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe'
}
$repository = if (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'cer_module2_pool_snapshot.cpp')) {
    Split-Path -Parent $PSScriptRoot
} else { $PSScriptRoot }
if (-not $PSBoundParameters.ContainsKey('DllPath')) {
    $defaultDll = Join-Path $PSScriptRoot 'cer_module2_pool_snapshot.dll'
    if (-not (Test-Path -LiteralPath $defaultDll)) {
        $defaultDll = Join-Path $repository ('reports/{0}/cer-module2-pool-dll/cer_module2_pool_snapshot.dll' -f (Get-Date -Format 'yyyy-MM-dd'))
    }
    $DllPath = Get-Setting $settings 'dll_path' $defaultDll
}
if (-not $PSBoundParameters.ContainsKey('TimeoutMinutes')) {
    $configuredTimeout = Convert-Unsigned (Get-Setting $settings 'timeout_minutes' 120)
    if ($configuredTimeout -lt 1 -or $configuredTimeout -gt 10080) { throw 'Timeout must be 1..10080 minutes.' }
    $TimeoutMinutes = [int]$configuredTimeout
}
$beforeText = Get-Setting $settings 'before' 256
$afterText = Get-Setting $settings 'after' 256
$alignmentText = Get-Setting $settings 'alignment' 1
$startText = Get-Setting $settings 'start' '0x0000000000000000'
$endText = Get-Setting $settings 'end' '0xFFFFFFFFFFFFFFFF'
if (-not $ConfigPath) {
    $beforeText = Read-Default 'Window bytes before' $beforeText
    $afterText = Read-Default 'Window bytes after' $afterText
    $alignmentText = Read-Default 'Scan alignment (1 includes unaligned matches)' $alignmentText
    $startText = Read-Default 'Scan start, hexadecimal, inclusive' $startText
    $endText = Read-Default 'Scan end, hexadecimal, exclusive' $endText
}
$before = Convert-Unsigned $beforeText
$after = Convert-Unsigned $afterText
$alignment = Convert-Unsigned $alignmentText
$scanStart = Convert-Unsigned $startText $true
$scanEnd = Convert-Unsigned $endText $true
if ([decimal]$before + [decimal]$after + 4 -gt [decimal][UInt64]::MaxValue) { throw 'ADDRESS_OVERFLOW: window size.' }
if (-not $alignment -or $alignment -gt [UInt32]::MaxValue -or $scanStart -ge $scanEnd) { throw 'Invalid alignment or scan bounds.' }
$runId = [Guid]::NewGuid().ToString('N')
if (-not $PSBoundParameters.ContainsKey('OutputDirectory')) {
    $fallback = Join-Path $repository ('reports/{0}/module2-pool-{1}-{2}' -f (Get-Date -Format 'yyyy-MM-dd'), (Get-Date -Format 'HHmmss'), $runId)
    $OutputDirectory = Get-Setting $settings 'output_directory' $fallback
    if (-not $ConfigPath) { $OutputDirectory = Read-Default 'New output directory' $OutputDirectory }
}
if (-not $OutputDirectory) { throw 'A new output directory is required.' }
$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
# Provider-qualified paths are not Win32 file names. CER's compilation cache can
# return extended paths; preserve their prefix and normalize native separators.
$cer = (Resolve-Path -LiteralPath $CerPath).ProviderPath.Replace('/', '\')
$dll = (Resolve-Path -LiteralPath $DllPath).ProviderPath.Replace('/', '\')
if (-not (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $cer) 'cer-script-host.exe') -PathType Leaf)) {
    throw 'CER must include cer-script-host.exe for isolated capture.'
}
$target = [Diagnostics.Process]::GetProcessById($TargetProcessId)
try { $creationTime = $target.StartTime.ToFileTimeUtc().ToString([Globalization.CultureInfo]::InvariantCulture) }
finally { $target.Dispose() }
if (Test-Path -LiteralPath $output) { throw 'Output directory already exists; choose a new directory.' }
$null = New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force
$null = New-Item -ItemType Directory -Path $output -ErrorAction Stop
$requestPath = Join-Path $output 'request.json'
$operationPath = Join-Path $output 'operation.json'
$request = [ordered]@{
    schema = 'cer-module2-pool-request/v1'; module = 'module2'; run_id = $runId
    value_type = 'u32'; value = 3; target_pid = $TargetProcessId; target_creation_time = $creationTime
    before = $before; after = $after; alignment = $alignment
    start = ('0x{0:X16}' -f $scanStart); end = ('0x{0:X16}' -f $scanEnd)
    output_directory = $output; timeout_minutes = $TimeoutMinutes
    cer_path = $cer; cer_sha256 = Get-Sha256 $cer; dll_path = $dll; dll_sha256 = Get-Sha256 $dll
}
$published = $false
$terminalRecorded = $false
$phase = 'launching'
$captureExitCode = $null
function Write-Operation([string]$Status, [string]$ErrorText = '') {
    $record = [ordered]@{
        schema = 'cer-pool-operation/v1'; module = 'module2'; run_id = $runId
        status = $Status; phase = $phase; capture_published = $published
        capture = 'capture.json'; annotation = 'annotation.json'
    }
    if ($ErrorText) { $record.error = $ErrorText }
    Write-JsonAtomic $operationPath $record
}
$previousRequest = [Environment]::GetEnvironmentVariable('CER_MODULE2_POOL_REQUEST', 'Process')
try {
    Write-JsonAtomic $requestPath $request
    $requestHash = Get-Sha256 $requestPath
    Write-Operation 'STARTING'
    [Environment]::SetEnvironmentVariable('CER_MODULE2_POOL_REQUEST', $requestPath, 'Process')
    Write-Host "Module2 exact u32=3 capture, isolated host. Output: $output"
    $phase = 'capture'
    & $cer --pid $TargetProcessId dll run $dll --mode isolated --timeout-ms ([long]$TimeoutMinutes * 60000)
    $captureExitCode = $LASTEXITCODE
    if ($captureExitCode -ne 0) { throw "CER capture failed or was interrupted (exit $captureExitCode)." }
    $capture = Read-Json (Join-Path $output 'capture.json')
    $scan = Read-Json (Join-Path $output 'scan.json')
    if ($capture.status -ne 'CAPTURED' -or $capture.module -ne 'module2' -or
        $capture.provenance.run_id -ne $runId -or $capture.provenance.request_sha256 -ne $requestHash -or
        (Get-Sha256 $requestPath) -ne $requestHash -or
        $capture.scan_request.value_type -ne 'u32' -or $capture.scan_request.value -ne '3' -or
        $scan.native.metadata.pid -ne $TargetProcessId -or
        [string]$scan.native.metadata.creation_time -ne $creationTime) {
        throw 'CAPTURE_CONTRACT_MISMATCH: capture does not match this invocation.'
    }
    $published = $true
    $phase = 'annotation'
    Write-Operation 'AWAITING_ANNOTATION'
    Write-Host ("Capture finished: {0} candidates; discovery={1}, bytes={2}, regions={3}." -f
        $capture.initial_candidates, $capture.discovery_complete, $capture.capture_complete, $capture.region_metadata_complete)
    $answer = Read-Answer 'Known ground-truth address (hexadecimal; Enter or skip leaves unlabeled)'
    $annotation = [ordered]@{
        schema = 'cer-ground-truth/v2'; snapshot = 'windows.cersnap'; frame = 0; value_type = 'u32'
        source = 'operator'; other_candidates = 'unlabeled'; status = 'unlabeled'
        ground_truth_address = $null; recall_status = 'unassessed'
    }
    if ($null -eq $answer -or -not $answer.Trim() -or $answer.Trim() -ieq 'skip') {
        $annotation.reason = if ($null -eq $answer) { 'input_ended' } else { 'operator_skipped' }
    } else {
        $truth = Convert-Unsigned $answer.Trim() $true
        if (-not $truth -or $truth -eq [UInt64]::MaxValue -or ($scan.native.metadata.pointer_width -eq 4 -and $truth -gt [UInt32]::MaxValue)) {
            throw 'INVALID_PARAMETER: truth address is outside the target address space.'
        }
        $pool = [IO.File]::Open((Join-Path $output 'initial-pool.bin'), [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
        $reader = $null
        try {
            $count = Convert-Unsigned $capture.initial_candidates
            if ([decimal]$count * 8 -ne $pool.Length) { throw 'FILE_VALIDATION_FAILED: pool length changed.' }
            $hash = [Security.Cryptography.SHA256]::Create()
            try { $poolHash = [BitConverter]::ToString($hash.ComputeHash($pool)).Replace('-', '').ToLowerInvariant() }
            finally { $hash.Dispose() }
            if ($poolHash -ne $capture.initial_pool_sha256) { throw 'FILE_VALIDATION_FAILED: pool checksum changed.' }
            $reader = [IO.BinaryReader]::new($pool)
            [long]$low = 0; [long]$high = $count; $inPool = $false
            while ($low -lt $high) {
                [long]$middle = $low + [long][Math]::Floor(($high - $low) / 2)
                $null = $pool.Seek($middle * 8, [IO.SeekOrigin]::Begin)
                $found = $reader.ReadUInt64()
                if ($found -eq $truth) { $inPool = $true; break }
                if ($found -lt $truth) { $low = $middle + 1 } else { $high = $middle }
            }
        } finally { if ($null -ne $reader) { $reader.Dispose() }; $pool.Dispose() }
        $annotation.status = 'labeled'; $annotation.label = 'positive'
        $annotation.ground_truth_address = '0x{0:X16}' -f $truth
        $annotation.in_initial_pool = $inPool
        $annotation.recall_status = if ($inPool) { 'in_pool' } else { 'not_in_pool' }
        $annotation.candidate_key = if ($inPool) { 'address:{0:X16}:04' -f $truth } else { $null }
    }
    Write-JsonAtomic (Join-Path $output 'annotation.json') $annotation
    Write-Operation 'COMPLETED'
    $terminalRecorded = $true
    Write-Host "Annotation: $($annotation.status); recall: $($annotation.recall_status). Dataset: $output"
} catch {
    $failure = $_
    try {
        $state = if (Test-Path -LiteralPath $operationPath) { Read-Json $operationPath } else { $null }
        if ($null -ne $state) { $published = $published -or [bool](Get-Setting $state 'capture_published' $false) }
        $status = if ($phase -eq 'capture' -and $null -ne $captureExitCode -and $captureExitCode -ne 0 -and
            $null -ne $state -and $state.status -in @('RUNNING', 'AWAITING_ANNOTATION')) { 'INTERRUPTED' } else { 'FAILED' }
        Write-Operation $status $failure.Exception.Message
        $terminalRecorded = $true
    } catch { Write-Warning "Could not save failure receipt: $_" }
    throw $failure
} finally {
    [Environment]::SetEnvironmentVariable('CER_MODULE2_POOL_REQUEST', $previousRequest, 'Process')
    if (-not $terminalRecorded) {
        try { Write-Operation 'INTERRUPTED' 'Launcher interrupted before completion.' }
        catch { Write-Warning "Could not save interruption receipt: $_" }
    }
}
