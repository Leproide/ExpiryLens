<#
.SYNOPSIS
    Installs ExpiryLens (Docker) from the latest signed GitHub release.
.DESCRIPTION
    ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
    Requires Docker Desktop (Linux containers, Compose v2) and Python 3.9+.
    Everything is created inside -Directory: .env, data\ and app\ are bind
    mounts relative to it. Messages follow EXPIRYLENS_LANG or the Windows UI language.
.PARAMETER Directory
    Installation folder (default: .\ExpiryLens under the current folder).
#>
param([string]$Directory = (Join-Path (Get-Location) 'ExpiryLens'))
$ErrorActionPreference = 'Stop'
$it = if ($env:EXPIRYLENS_LANG) { $env:EXPIRYLENS_LANG -like 'it*' } else { (Get-UICulture).TwoLetterISOLanguageName -eq 'it' }
function Msg($en, $itText) { if ($it) { $itText } else { $en } }

docker compose version | Out-Null
if ($LASTEXITCODE) { throw (Msg 'Start Docker Desktop with Compose v2.' 'Avvia Docker Desktop con Compose v2.') }
if (Get-Command py -ErrorAction SilentlyContinue) { $python = 'py'; $pyArgs = @('-3') } else { $python = 'python'; $pyArgs = @() }
& $python @pyArgs -c 'import sys;sys.exit(sys.version_info < (3,9))'
if ($LASTEXITCODE) { throw (Msg 'Install Python 3.9 or later and reopen PowerShell.' 'Installa Python 3.9 o successivo e riapri PowerShell.') }
$tmp = [IO.Path]::GetTempFileName()
try {
    # HTTPS download of the installer; from then on every update is checked
    # against the release signing key that deploy.py writes in .expirylens\update.pub.
    Invoke-WebRequest -UseBasicParsing 'https://github.com/Leproide/ExpiryLens/releases/latest/download/deploy.py' -OutFile $tmp
    & $python @pyArgs $tmp install --root $Directory
    if ($LASTEXITCODE) { throw (Msg 'Installation incomplete: see the message above.' 'Installazione incompleta: vedi il messaggio precedente.') }
} finally { Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue }
