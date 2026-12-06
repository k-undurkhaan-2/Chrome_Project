[CmdletBinding()]
param(
    [string]$CerPath = 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe',
    [string]$SdkDirectory,
    [string]$OutputDirectory,
    [switch]$Quick
)

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
$cerExecutable = (Resolve-Path -LiteralPath $CerPath).Path
if (-not $SdkDirectory) {
    # Distribution packages ship their SDK beside cer.exe. Also retain support
    # for a source checkout's target/release/cer.exe layout.
    $SdkDirectory = Join-Path (Split-Path -Parent $cerExecutable) 'sdk'
    if (-not (Test-Path -LiteralPath (Join-Path $SdkDirectory 'cer.hpp') -PathType Leaf)) {
        $cerRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $cerExecutable))
        $SdkDirectory = Join-Path $cerRoot 'sdk'
    }
}
$sdkHeader = (Resolve-Path -LiteralPath (Join-Path $SdkDirectory 'cer.hpp')).Path
if ((Get-Content -LiteralPath $sdkHeader -Raw) -notmatch 'inline\s+std::string\s+query_regions\s*\(') {
    throw 'The selected CER SDK lacks regions-query. Use the updated CLI package and its matching SDK, or pass -SdkDirectory explicitly.'
}
$cerVersion = (& $cerExecutable --version | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Cannot read CER version.' }
$stem = if ($Quick) { 'cer_pool_snapshot_quick' } else { 'cer_pool_snapshot' }
$folder = if ($Quick) { 'cer-pool-quick' } else { 'cer-pool-dll' }
$defines = @()
if ($Quick) { $defines += '/DCER_POOL_SNAPSHOT_QUICK=1' }
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $repository ('reports/{0}/{1}' -f (Get-Date -Format 'yyyy-MM-dd'), $folder)
}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$destination = (Resolve-Path -LiteralPath $OutputDirectory).Path
$source = Join-Path $PSScriptRoot 'cer_pool_snapshot.cpp'
$dll = Join-Path $destination ($stem + '.dll')

$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$installation = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if ($LASTEXITCODE -ne 0 -or -not $installation) { throw 'MSVC x64 build tools are required.' }
$vcvars = Join-Path $installation 'VC/Auxiliary/Build/vcvars64.bat'
if ($vcvars.IndexOfAny([char[]]'"%') -ge 0 -or $vcvars.Contains("`n") -or $vcvars.Contains("`r")) {
    throw 'Unsupported MSVC installation path.'
}
# cmd only initializes the discovered compiler environment. All source/output
# paths are passed to cl.exe as individual arguments, not shell command text.
$startup = [System.Diagnostics.ProcessStartInfo]::new()
$startup.FileName = 'cmd.exe'
$startup.Arguments = '/d /s /c ""{0}" >nul && set"' -f $vcvars
$startup.UseShellExecute = $false
$startup.CreateNoWindow = $true
$startup.RedirectStandardOutput = $true
$startup.RedirectStandardError = $true
$process = [System.Diagnostics.Process]::Start($startup)
$errorRead = $process.StandardError.ReadToEndAsync()
$environmentLines = $process.StandardOutput.ReadToEnd() -split "`r?`n"
$process.WaitForExit()
$environmentCode = $process.ExitCode
$environmentError = $errorRead.GetAwaiter().GetResult()
$process.Dispose()
if ($environmentCode -ne 0) { throw "MSVC initialization failed: $environmentError" }

$saved = @{}
try {
    foreach ($line in $environmentLines) {
        if ($line -match '^([^=]+)=(.*)$') {
            $name = $Matches[1]
            if ($name -notin @('PATH', 'INCLUDE', 'LIB', 'LIBPATH', 'VCToolsInstallDir')) { continue }
            if ($saved.ContainsKey($name)) { continue }
            $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
            [Environment]::SetEnvironmentVariable($name, $Matches[2], 'Process')
        }
    }
    $compiler = Join-Path $env:VCToolsInstallDir 'bin/Hostx64/x64/cl.exe'
    Push-Location -LiteralPath $destination
    try {
        & $compiler /nologo /LD /std:c++17 /EHsc /W4 /WX /O2 /MT /utf-8 `
            @defines ('/I{0}' -f (Split-Path -Parent $sdkHeader)) $source `
            ('/Fo{0}.obj' -f $stem) ('/Fe{0}.dll' -f $stem) /link /INCREMENTAL:NO /MACHINE:X64 | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Capture DLL build failed: $LASTEXITCODE" }
    } finally { Pop-Location }
} finally {
    foreach ($entry in $saved.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
}

$license = Join-Path $destination 'nlohmann-json-LICENSE.txt'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'vendor/nlohmann/LICENSE.MIT') -Destination $license -Force
$manifest = [ordered]@{
    schema = 'cer-pool-build/v1'
    built_at_utc = [DateTime]::UtcNow.ToString('o')
    architecture = 'x64'
    abi_version = 3
    required_snapshot_version = 3
    required_control_operation = 'regions-query'
    collector_schema = 'cer-initial-pool/v3'
    collector_mode = if ($Quick) { 'quick' } else { 'interactive' }
    compiler_defines = $defines
    working_directory = $repository
    runtime_license = 'nlohmann-json-LICENSE.txt'
    configuration = 'Release, C++17, static MSVC runtime'
    dll = $dll
    dll_sha256 = (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash
    source = $source
    source_sha256 = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
    dependencies = @(
        [ordered]@{
            path = Join-Path $PSScriptRoot 'vendor/nlohmann/json.hpp'
            version = 'nlohmann/json v3.12.0'
            sha256 = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'vendor/nlohmann/json.hpp') -Algorithm SHA256).Hash
        }
    )
    sdk_header = $sdkHeader
    sdk_sha256 = (Get-FileHash -LiteralPath $sdkHeader -Algorithm SHA256).Hash
    cer_executable = $cerExecutable
    cer_version = $cerVersion
    cer_sha256 = (Get-FileHash -LiteralPath $cerExecutable -Algorithm SHA256).Hash
    compiler = $compiler
}
$packageFiles = @($dll, $license)
if ($Quick) {
    $launcher = Join-Path $destination 'Invoke-CerPoolQuick.ps1'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Invoke-CerPoolQuick.ps1') -Destination $launcher -Force
    $manifest.launcher = 'Invoke-CerPoolQuick.ps1'
    $manifest.launcher_sha256 = (Get-FileHash -LiteralPath $launcher -Algorithm SHA256).Hash
    $manifest.fixed_scan_request = [ordered]@{
        value_type = 'f32'; value = '100'; mode = 'exact'; epsilon = 0
        before = 256; after = 256; alignment = 1
        start = '0x0000000000000000'; end = '0xFFFFFFFFFFFFFFFF'
    }
    $packageFiles += $launcher
}
$manifestPath = Join-Path $destination 'build.json'
[IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 4) + "`n", [Text.UTF8Encoding]::new($false))
$packageFiles += $manifestPath
$package = Join-Path $destination ($stem + '.zip')
Compress-Archive -LiteralPath $packageFiles -DestinationPath $package -Force
Write-Host "Built CER V3 x64 DLL with native region metadata: $dll"
[PSCustomObject]@{ DllPath = $dll; BuildManifest = $manifestPath; PackagePath = $package }
