#!/bin/sh
# ExpiryLens installer - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
# Usage: sh install.sh [DIRECTORY]
# Everything is created inside DIRECTORY (default ./ExpiryLens): .env, data/ and
# app/ are bind mounts relative to it. Messages follow EXPIRYLENS_LANG or LANG.
set -eu
case "${EXPIRYLENS_LANG:-${LC_ALL:-${LANG:-}}}" in it*) it=1 ;; *) it=0 ;; esac
msg() { if [ "$it" = 1 ]; then echo "$2"; else echo "$1"; fi; }
command -v docker >/dev/null && docker compose version >/dev/null 2>&1 || { msg "Install Docker with Compose v2." "Installa Docker con Compose v2."; exit 1; }
command -v python3 >/dev/null || { msg "Install Python 3.9 or later." "Installa Python 3.9 o successivo."; exit 1; }
root="${1:-$PWD/ExpiryLens}"
script=$(mktemp)
trap 'rm -f "$script"' EXIT
curl -fsSL --proto '=https' --tlsv1.2 https://github.com/Leproide/ExpiryLens/releases/latest/download/deploy.py -o "$script"
python3 "$script" install --root "$root"
