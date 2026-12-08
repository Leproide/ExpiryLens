@echo off
rem ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
setlocal
set "ROOT=%~dp0"
set "JAR=%ROOT%gradle\wrapper\gradle-wrapper.jar"
set "HASH=498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17"
rem Only .NET calls: Get-FileHash fails in Windows PowerShell started from PowerShell 7 (inherited PSModulePath).
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; function ExpiryLensSha256($f) { $a=[Security.Cryptography.SHA256]::Create(); $s=[IO.File]::OpenRead($f); try { -join ($a.ComputeHash($s) | ForEach-Object { $_.ToString('x2') }) } finally { $s.Dispose(); $a.Dispose() } }; $p=$env:JAR; if (-not [IO.File]::Exists($p)) { $tmp=$p+'.'+[guid]::NewGuid()+'.tmp'; try { [Net.ServicePointManager]::SecurityProtocol=[Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; $w=[Net.WebClient]::new(); try { $w.DownloadFile('https://raw.githubusercontent.com/gradle/gradle/v8.9.0/gradle/wrapper/gradle-wrapper.jar',$tmp) } finally { $w.Dispose() }; if ((ExpiryLensSha256 $tmp) -ne $env:HASH) { throw 'Checksum Gradle Wrapper errato' }; [IO.File]::Move($tmp,$p) } finally { if ([IO.File]::Exists($tmp)) { [IO.File]::Delete($tmp) } } }; if ((ExpiryLensSha256 $p) -ne $env:HASH) { throw 'Checksum Gradle Wrapper errato' }"
if errorlevel 1 exit /b 1
if not defined JAVA_HOME if exist "%ProgramFiles%\Android\Android Studio\jbr\bin\java.exe" set "JAVA_HOME=%ProgramFiles%\Android\Android Studio\jbr"
set "JAVA=java.exe"
if defined JAVA_HOME set "JAVA=%JAVA_HOME%\bin\java.exe"
cd /d "%ROOT%"
"%JAVA%" -classpath "%JAR%" org.gradle.wrapper.GradleWrapperMain %*
exit /b %ERRORLEVEL%
