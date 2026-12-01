#!/bin/sh
# ExpiryLens - build and run the local sources of the repository root (Docker).
# Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
set -eu
cd "$(dirname "$0")/.."
exec python3 deploy.py test --root .
