<#
.SYNOPSIS
    Builds the ExpiryLens APK on Windows (debug, or release signed with the keystore).
.DESCRIPTION
    ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
    Needs JDK 17 (JAVA_HOME or Android Studio's jbr) and the Android SDK 35.
    Release: -Keystore points to the PKCS12 keystore (default keys-backup\expirylens-release.p12);
    the password is asked without echo and kept only in this process. The APK
    certificate is compared with android\release-cert.sha256.
.EXAMPLE
    .\scripts\build-android.ps1 -DebugBuild
.EXAMPLE
    .\scripts\build-android.ps1
#>
[CmdletBinding()]
param([switch]$DebugBuild, [string]$Keystore, [string]$KeyAlias = 'expirylens')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$android = Join-Path $repo 'android'
$dist = Join-Path $repo 'dist'
if (-not $env:JAVA_HOME) {
    $jbr = Join-Path $env:ProgramFiles 'Android\Android Studio\jbr'
    if (Test-Path (Join-Path $jbr 'bin\java.exe')) { $env:JAVA_HOME = $jbr }
}
New-Item -ItemType Directory -Force -Path $dist | Out-Null
Push-Location $android
try {
    if ($DebugBuild) {
        & .\gradlew.bat --no-daemon testDebugUnitTest assembleDebug
        if ($LASTEXITCODE) { throw 'Gradle build failed' }
        $apk = 'app\build\outputs\apk\debug\app-debug.apk'
    } else {
        if (-not $Keystore) { $Keystore = Join-Path $repo 'keys-backup\expirylens-release.p12' }
        if (-not (Test-Path $Keystore)) { throw "Keystore not found: $Keystore" }
        $secure = Read-Host 'Keystore password' -AsSecureString
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
        $env:EXPIRYLENS_KEYSTORE_PATH = (Resolve-Path $Keystore).Path
        $env:EXPIRYLENS_KEY_ALIAS = $KeyAlias
        $env:EXPIRYLENS_KEYSTORE_PASSWORD = $plain
        $env:EXPIRYLENS_KEY_PASSWORD = $plain
        try {
            & .\gradlew.bat --no-daemon testDebugUnitTest assembleRelease
            if ($LASTEXITCODE) { throw 'Gradle build failed' }
        } finally {
            Remove-Item Env:EXPIRYLENS_KEYSTORE_PASSWORD, Env:EXPIRYLENS_KEY_PASSWORD -ErrorAction SilentlyContinue
            $plain = $null
        }
        $apk = 'app\build\outputs\apk\release\app-release.apk'
    }
    $version = (Select-String -Path 'app\build.gradle.kts' -Pattern 'versionName = "([0-9.]+)"').Matches[0].Groups[1].Value
    $suffix = if ($DebugBuild) { '-debug' } else { '' }
    $out = Join-Path $dist "ExpiryLens-$version$suffix.apk"
    Copy-Item $apk $out -Force
    Write-Host "APK: $out"
    Write-Host ('SHA-256: ' + (Get-FileHash $out -Algorithm SHA256).Hash.ToLower())
    if (-not $DebugBuild) { Write-Host ('Expected certificate: ' + (Get-Content (Join-Path $android 'release-cert.sha256')).Trim()) }
} finally { Pop-Location }
