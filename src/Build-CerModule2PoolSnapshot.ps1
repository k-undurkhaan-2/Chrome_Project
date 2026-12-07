[CmdletBinding()]
param(
    [string]$CerPath = 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe',
    [string]$SdkDirectory,
    [string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'Build-CerPoolSnapshot.ps1') -Module2 -CerPath $CerPath `
    -SdkDirectory $SdkDirectory -OutputDirectory $OutputDirectory
