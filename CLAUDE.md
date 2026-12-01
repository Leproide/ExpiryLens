# ExpiryLens — notes for contributors and coding agents

ExpiryLens manages a shared home inventory. The phone reads the barcode, looks the product up and proposes an expiry date to confirm. The web console shows the inventory, manages custom products, catalogs, paired devices and code updates.

## Installation layout

An installation is one folder (any path, Windows or Linux) with `.env`, `data/` (`/data`), `app/` (`/app`) and `.expirylens/` (generated `compose.yaml`, `deploy.py`, `update.pub`, `state.json`, lock). Keep `.env`, `data/` and `app/` together in backups, taken with the service stopped and no catalog import running. Never commit credentials, databases, APKs, keys (`keys-backup/`) or build caches.

## Where to work

- `server/app.py`: FastAPI, admin auth (session cookie or HTTP Basic, rate limited), one-time pairing (password re-entry, audit), device sync, EAN lookup, catalog downloads, update endpoints. Devices use a Bearer token. Keep operation idempotency and the delete tombstones of the sync.
- `server/index.html` + `server/console.js`: admin console (no inline script, CSP). All text goes through the `I18N` table (en/it); server data only via `textContent`.
- `server/i18n.py`: server messages (en/it). Language: `APP_LANG`, else `X-ExpiryLens-Lang`, else `Accept-Language`. Background work stores message keys (`i18n.message`, `LocalizedError`), rendered per request.
- `server/off_feed.py` reads Open Food Facts delta intervals and the food snapshot; `server/catalog_update.py` builds world and regional SQLite catalogs, applies per-code changes and publishes complete generations. Keep data, checkpoint and generation metadata together; read errors and missing intervals need explicit handling. Incremental mode may require a full rebuild when no reliable base exists.
- Updates: `server/package.py` (signed package format, the only verifier on the server side), `server/launcher.py` (container entry point, runs from the read-only image, chooses/verifies the code version, automatic rollback), `server/selfupdate.py` (check/upload/stage/self-test/install/rollback). Python packages come from `server/requirements.lock` (hash-pinned, signed into packages; a release with a different lock gets its own `<version>/.deps`). `deploy.py` (host, stdlib only, own Ed25519 verifier, never scheduled) installs and updates the base image from the signed `release.json`. `tools/release_sign.py` signs releases. The same rule must hold on every path (console upload, GitHub check, launcher start, deploy.py).
- Android package `org.expirylens`: `MainActivity.kt` screens and confirmation, `CameraScan.kt` viewfinder and reading, `LabelContrast.java` contrast, `Dates.kt` dates and codes, `Store.kt` data and networking, `Reminders.kt` reminders, `ReleaseUpdates.kt` app updates (same signer required). Strings live in `res/values` (en) and `res/values-it`.
- For labels with month and year only, keep that precision in the confirmation; the last day of the month is used for the calendar. OCR uses only the pixels inside the viewfinder and separates date, time and lot.

## Catalog updates and diagnosis

With `CATALOG_AUTO_UPDATE=true` the worker checks periodically (default every 6 h on the standard food source, `CATALOG_DELTA_HOURS`, extras every `CATALOG_UPDATE_HOURS`). After an error the next attempt is possible one hour after the start of the previous one. Diagnose from the Catalogs section and `docker compose -p expirylens logs --tail 100 expirylens`. Code updates are refused while an import runs.

## Verifying changes

Use temporary data. Python 3.13: `pip install -r server/requirements.txt pytest httpx`, then `python -m pytest -q tests` from the root. Android: JDK 17, SDK 35, `./gradlew testDebugUnitTest assembleDebug` in `android/`. Updating an installed app needs the same signing certificate. Check viewfinder, focus and notifications on a real phone. Local Docker test: `scripts/test-local.ps1` / `scripts/test-local.sh`. Releases: `RELEASING.md`.

Every source file carries the GPL-3.0-or-later header and the author attribution (https://github.com/Leproide).
