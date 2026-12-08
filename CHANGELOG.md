<!-- ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later -->
# Changelog

## 0.9.6 — 2026-12

- Edit registered products: identical units are one row with their count; "Edit" changes
  expiry, location and quantity of the group. New sync operation `update` (expiry and
  location only, idempotent, a consumed item stays consumed, unknown ids create nothing);
  the sync response lists `features` so the app enables editing only with a server that
  accepts it. If a rolled-back server refuses a batch with edits, the queued edits are
  dropped instead of blocking synchronization. The group is re-read inside the edit
  transaction: units removed or changed meanwhile are not touched.
- Notification sound: chosen with the phone's sound picker (only MediaStore or system
  default sounds are accepted); a new channel is created for each sound. Shortcut to the
  system notification settings of the channel.
- Reminders: an edited expiry updates the open notice.
- `gradlew.bat`: wrapper checksum computed with .NET only; `Get-FileHash` failed when the
  build was started from PowerShell 7 (Windows PowerShell inherits its PSModulePath).
- Permissions: after pairing and at the first start of every app version, the app asks for
  what is still missing (notifications on Android 13+, then battery optimization exclusion),
  also on phones updated from older versions with notifications already on.
- "Repeat every hour", on by default: the expiry notice rings again every hour from 08:00 to
  22:00 (alarm with `setAndAllowWhileIdle`) until "Enough for today" in the notification;
  changes at night or after the snooze update the notice silently.

## 0.9.5 — 2026-12

- Android updates: at every opening the app compares its version with the paired server
  (`/health`). Server newer: it proposes the app update from GitHub (prefetched on Wi-Fi,
  same verification of hash, package, version and signing certificate). Server older: it
  says that the server needs updating. "Tomorrow" hides the same proposal until the next day.
  The server version only triggers the proposal, the APK source stays the GitHub release.
- Reminders: daily alarm around 09:00 (`setAndAllowWhileIdle`, no exact-alarm permission)
  that posts the notice from the inventory on the phone, so it arrives even when the app is
  not opened, WorkManager is deferred by Doze or the network is blocked; set again after
  reboot, app update and time-zone change. No new daily notice before 08:00, updates of an
  open notice do not ring again. The notice says when the data is more than a day old.
- Battery: "Allow in background" asks Android to exclude the app from battery optimization
  (asked once after enabling notifications); a warning and a shortcut when Android restricts
  the app in background.

## 0.9.4 — 2026-12

- Android, expiry OCR: the ink polarity is now chosen from the strongest local contrast,
  not from the share of dark pixels (dim photos of black ink on yellow pasta were turned
  into a negative and lost the text). New variant that joins dot-matrix dots into strokes;
  a date only one variant can read still becomes stable (two readings in two cycles).
- Date formats: month names and abbreviations in IT/EN/FR/DE/ES/PT/NL (`DEC 2027`,
  `dic. 2027`, `DEC 24, 2026`, `24 dicembre 26`), `yyyy/mm/dd`, `EXP ddmmyyyy`, month with a
  two-digit year after a keyword or a month name (`fine 08/27`, `DEC 27`, also with the
  keyword on the line above). Dot-matrix misreadings corrected (`1Z` → `12`, `0B` → `08`,
  slash read as `X`, year split by a space). A lone `L` is the lot marker, `IL 12 2027`
  is no longer 11/12/2027, `L.11/12/2026` is no longer read as 01/11/2012.
- README: "Reading the expiry date" section with the supported formats.

## 0.9.3 — 2026-12

- Installer: asks for the countries of the regional (offline) catalog as ISO codes (default:
  the system region) and converts them to Open Food Facts tags with the official country
  taxonomy; without network it accepts the tags directly. README: link to the country list.

## 0.9.2 — 2026-12

- Catalog build cache: `CATALOG_SQLITE_CACHE_MB` now defaults to 1024 MB, enough to keep the
  whole world catalog in memory during a full rebuild (documented in the README; use
  128-256 on machines with 1-2 GB of RAM).

## 0.9.1 — 2026-12

- Faster catalog import (about 2.5x on the food snapshot in our measurement, same
  catalog byte for byte): export lines are decoded reading only the fields the catalog
  uses (new dependency `msgspec`, hash-pinned), rows are written in blocks, and the
  files being built use a 256 MB SQLite cache without on-disk journal and per-commit
  sync (they are published only after quick_check and fsync). `CATALOG_SQLITE_CACHE_MB`
  changes the cache size.

## 0.9.0 — 2026-12

- Console: sign-in needs username, password **and a TOTP code** (authenticator app). The
  authenticator is registered and reset only from the host with
  `docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup|reset|status`;
  the confirmation code and every code used to sign in cannot be reused. `deploy.py install`
  and `update` run the registration at the end when no authenticator exists (interactive
  terminal), otherwise they print the command: a first install never locks you out.
- `/admin/*` accepts only that session: HTTP Basic with the password alone and phone tokens are refused.
- Upgrade: console sessions and unused pairing codes from 0.8.x end once; **paired phones keep
  their token** (no code, no new pairing). The `totp` command needs the 0.9.0 image: run
  `deploy.py update`, then `totp setup`. Until then the sign-in page explains what to do.
- Sign-in form starts empty (no pre-filled `admin`), visible labels, password-manager
  friendly; project description and link to GitHub.
- Android: the update check also refuses an APK whose signature is missing or unreadable.
- README: exposure modes (local, LAN/VPN, VPS with HTTPS) and authenticator commands.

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
