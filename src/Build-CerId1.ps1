[CmdletBinding()]
param(
    [string]$CerPath = 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe',
    [string]$SdkDirectory,
    [string]$OutputDirectory,
    [ValidatePattern('^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$')][string]$ReleaseVersion,
    [ValidatePattern('^[0-9a-f]{40}$')][string]$SourceCommit,
    [switch]$BuildTests,
    [switch]$ScoringOnly
)
$ErrorActionPreference = 'Stop'
if ([bool]$ReleaseVersion -ne [bool]$SourceCommit) { throw 'Pass both -ReleaseVersion and -SourceCommit for a release build.' }
$repository = Split-Path -Parent $PSScriptRoot
$cerExecutable = (Resolve-Path -LiteralPath $CerPath).Path
if (-not $SdkDirectory) { $SdkDirectory = Join-Path (Split-Path -Parent $cerExecutable) 'sdk' }
$sdkHeader = (Resolve-Path -LiteralPath (Join-Path $SdkDirectory 'cer.hpp')).Path
$version = (& $cerExecutable --version | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Cannot read CER version.' }
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $repository ('reports/{0}/cer-id1-isolated-build' -f (Get-Date -Format 'yyyy-MM-dd')) }
if ($ReleaseVersion -and (Test-Path -LiteralPath $OutputDirectory) -and (Get-ChildItem -LiteralPath $OutputDirectory -Force | Select-Object -First 1)) {
    throw 'Release builds require a new empty output directory; private configuration must not be reused.'
}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$destination = (Resolve-Path -LiteralPath $OutputDirectory).Path
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$installation = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if ($LASTEXITCODE -ne 0 -or -not $installation) { throw 'MSVC x64 build tools are required.' }
$vcvars = Join-Path $installation 'VC/Auxiliary/Build/vcvars64.bat'
if ($vcvars.IndexOfAny([char[]]'"%') -ge 0 -or $vcvars.Contains("`n") -or $vcvars.Contains("`r")) { throw 'Unsupported MSVC installation path.' }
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
            if ($name -notin @('PATH', 'INCLUDE', 'LIB', 'LIBPATH', 'VCToolsInstallDir') -or $saved.ContainsKey($name)) { continue }
            $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
            [Environment]::SetEnvironmentVariable($name, $Matches[2], 'Process')
        }
    }
    $compiler = Join-Path $env:VCToolsInstallDir 'bin/Hostx64/x64/cl.exe'
    $flags = @('/nologo', '/std:c++17', '/EHsc', '/W4', '/WX', '/O2', '/MT', '/utf-8', '/fp:strict', ('/I{0}' -f $PSScriptRoot), ('/I{0}' -f $SdkDirectory))
    $scoring = Join-Path $PSScriptRoot 'id1/scoring.cpp'
    Push-Location -LiteralPath $destination
    try {
        if (-not $ScoringOnly) {
            & $compiler @flags /LD (Join-Path $PSScriptRoot 'id1/runtime.cpp') $scoring /Fecer_id1.dll /link /INCREMENTAL:NO /MACHINE:X64 | Out-Host
            if ($LASTEXITCODE -ne 0) { throw 'ID1 DLL build failed.' }
        }
        if ($BuildTests -or $ScoringOnly) {
            & $compiler @flags (Join-Path $repository 'tests/fixtures/id1_score_driver.cpp') $scoring /Feid1_score_driver.exe /link /INCREMENTAL:NO /MACHINE:X64 | Out-Host
            if ($LASTEXITCODE -ne 0) { throw 'ID1 scoring driver build failed.' }
        }
        if ($BuildTests -and -not $ScoringOnly) {
            & $compiler @flags (Join-Path $repository 'tests/fixtures/id1_runtime_driver.cpp') (Join-Path $PSScriptRoot 'id1/runtime.cpp') $scoring /Feid1_runtime_driver.exe /link /INCREMENTAL:NO /MACHINE:X64 | Out-Host
            if ($LASTEXITCODE -ne 0) { throw 'ID1 runtime driver build failed.' }
        }
    } finally { Pop-Location }
} finally {
    foreach ($entry in $saved.GetEnumerator()) { [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process') }
}
if ($ScoringOnly) { return }
$dll = Join-Path $destination 'cer_id1.dll'
$files = @('id1/runtime.cpp', 'id1/scoring.cpp', 'id1/scoring.hpp', 'id1/context_model.hpp', 'vendor/nlohmann/json.hpp')
$receipt = [ordered]@{
    schema = 'cer-id1-build/v1'; architecture = 'x64'; abi_version = 3
    version = $ReleaseVersion; source_commit = $SourceCommit
    launcher_mode = 'isolated'; required_host = 'cer-script-host.exe'
    built_at_utc = [DateTime]::UtcNow.ToString('o'); cer_version = $version
    cer_sha256 = (Get-FileHash -LiteralPath $cerExecutable -Algorithm SHA256).Hash
    sdk_sha256 = (Get-FileHash -LiteralPath $sdkHeader -Algorithm SHA256).Hash
    dll_sha256 = (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash
    compiler = $compiler; flags = $flags
    sources = @($files | ForEach-Object { @{ path = $_; sha256 = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $_) -Algorithm SHA256).Hash } })
    # Reference hashes record the local parity baseline, not runtime/build inputs.
    reference_sources = @(@('mvp0_candidate_report.lua', 'mvp0_foundlist_collector.lua', 'mvp0_frozen_choice.lua', 'ce_mvp.lua') | ForEach-Object {
        $referencePath = Join-Path $PSScriptRoot $_
        if (Test-Path -LiteralPath $referencePath) { @{ path = $_; sha256 = (Get-FileHash -LiteralPath $referencePath -Algorithm SHA256).Hash } }
        else { @{ path = $_; available = $false } }
    })
}
$manifest = Join-Path $destination 'build.json'
[IO.File]::WriteAllText($manifest, ($receipt | ConvertTo-Json -Depth 6) + "`n", [Text.UTF8Encoding]::new($false))
$config = Join-Path $destination 'cer_id1.json'
if (-not (Test-Path -LiteralPath $config)) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'id1/config.example.json') -Destination $config }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Invoke-CerId1.ps1') -Destination $destination -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'vendor/nlohmann/LICENSE.MIT') -Destination (Join-Path $destination 'nlohmann-json-LICENSE.txt') -Force
Copy-Item -LiteralPath (Join-Path $repository 'LICENSE') -Destination (Join-Path $destination 'LICENSE') -Force
Copy-Item -LiteralPath (Join-Path $repository 'docs/cer_id1.md') -Destination (Join-Path $destination 'README.md') -Force
$packageFiles = @('cer_id1.dll', 'cer_id1.json', 'Invoke-CerId1.ps1', 'build.json', 'LICENSE', 'nlohmann-json-LICENSE.txt', 'README.md') | ForEach-Object { Join-Path $destination $_ }
$packageName = if ($ReleaseVersion) { "armedforces-io-v$ReleaseVersion-cpp-id1-win-x64.zip" } else { 'cer_id1.zip' }
$packagePath = Join-Path $destination $packageName
Compress-Archive -LiteralPath $packageFiles -DestinationPath $packagePath -Force
[PSCustomObject]@{ DllPath = $dll; PackagePath = $packagePath; Manifest = $manifest }
