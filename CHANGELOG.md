<!-- ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later -->
# Changelog

## 0.8.1 — 2026-12

- Installer: the first installation crashed while writing `.env` (`Path.open()` has no
  `opener` argument). Covered by a new test.
- CI: the release job no longer fails on the SDK license prompt (`yes` under `pipefail`).

## 0.8.0 — 2026-12

- The container updates itself: signed packages (Ed25519) from GitHub releases or uploaded,
  new Python packages installed per version from a signed hash-pinned `requirements.lock`,
  self-test, automatic install (or with password confirmation), automatic rollback when a
  version does not start (and no automatic re-install of it), manual rollback.
- `deploy.py`: release manifest signed and verified (no third-party dependencies), image
  pinned by digest, downgrade protection, self-update only from the signed hash, `check`,
  no scheduled tasks or cron jobs at all (the one registered by 0.7.x is removed).
- English and Italian everywhere: console (browser language or `APP_LANG`), server messages,
  installers, Android app (phone language).
- Security: login rate limiting, password re-entry for pairing codes, audit log, sessions and
  unused pairing codes revoked when the administrator credentials change, CSP and security
  headers, read-only container without capabilities, bounded catalog downloads.
- Android: release signing from CI with pinned certificate; the app refuses updates signed by
  another certificate. Builds up to 0.7.x were debug-signed: reinstall once.
- Dependencies upgraded (FastAPI 0.165, Starlette 1.x, PyArrow 26, uvicorn 0.55): pip-audit clean.
- Generic installation: everything in the chosen folder (`.env`, `data/`, `app/` bind mounts).
