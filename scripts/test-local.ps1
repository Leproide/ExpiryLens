# ExpiryLens - build and run the local sources of the repository root (Docker Desktop).
# Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
# Uses .env, data\ and app\ of the repository root.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 (Join-Path $Root 'deploy.py') test --root $Root }
else { & python (Join-Path $Root 'deploy.py') test --root $Root }
exit $LASTEXITCODE
