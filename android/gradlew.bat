@echo off
rem ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
setlocal
set "ROOT=%~dp0"
set "JAR=%ROOT%gradle\wrapper\gradle-wrapper.jar"
set "HASH=498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $p=$env:JAR; if (!(Test-Path -LiteralPath $p)) { $tmp=$p+'.'+[guid]::NewGuid()+'.tmp'; try { Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/gradle/gradle/v8.9.0/gradle/wrapper/gradle-wrapper.jar' -OutFile $tmp; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $tmp).Hash -ne $env:HASH) { throw 'Checksum Gradle Wrapper errato' }; Move-Item -LiteralPath $tmp -Destination $p -Force } finally { Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue } }; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash -ne $env:HASH) { throw 'Checksum Gradle Wrapper errato' }"
if errorlevel 1 exit /b 1
if not defined JAVA_HOME if exist "%ProgramFiles%\Android\Android Studio\jbr\bin\java.exe" set "JAVA_HOME=%ProgramFiles%\Android\Android Studio\jbr"
set "JAVA=java.exe"
if defined JAVA_HOME set "JAVA=%JAVA_HOME%\bin\java.exe"
cd /d "%ROOT%"
"%JAVA%" -classpath "%JAR%" org.gradle.wrapper.GradleWrapperMain %*
exit /b %ERRORLEVEL%
