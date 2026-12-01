<img src="docs/expirylens-icon.png" alt="ExpiryLens" width="96" align="right">

# ExpiryLens

[Italiano](README-ITALIAN.md)

> [!IMPORTANT]
> **The first product catalog download takes a long time.** The server downloads
> the Open Food Facts data, several GB, and then converts it into its own catalog.
> The final catalog is much smaller, usually under 1 GB, but the download needs that
> much free space temporarily. Progress is shown in the console, **Catalogs** section;
> later food catalog updates only fetch the changes.

Self-hosted shared home inventory with expiry dates. The Android app reads the
barcode, looks the product up and proposes the expiry date read from the label;
you confirm it and choose where the package is stored. The web console shows
expired and expiring items, manages the product catalogs (Open Food Facts
family), custom products, paired phones and updates.

- Server: Python/FastAPI in a Docker container (Windows with Docker Desktop, or Linux).
- Android app: barcode and expiry-date OCR inside the viewfinder, offline work with sync, reminders.
- Interface in **English and Italian**: the console follows the browser language, the app the phone language; `APP_LANG=it|en` forces the server side.
- Updates signed with the publisher's Ed25519 key, installable **from the console**, with automatic rollback.

## Screenshots

| Console | |
|---|---|
| ![Overview](docs/screenshots/en/overview.png) | ![Inventory](docs/screenshots/en/inventory.png) |
| ![Catalogs](docs/screenshots/en/catalogs.png) | ![Devices and pairing QR](docs/screenshots/en/devices.png) |
| ![Custom products](docs/screenshots/en/custom-products.png) | ![System and updates](docs/screenshots/en/system.png) |

Android app — how it works (mockups of the real screens and texts):

<p align="center"><img src="docs/screenshots/en/android-flow.gif" alt="ExpiryLens app flow" width="300"></p>

| Pairing | Barcode | Expiry date | Confirmation | Pantry | Settings |
|---|---|---|---|---|---|
| ![pair](docs/screenshots/en/android-pair-mockup.png) | ![barcode](docs/screenshots/en/android-barcode-mockup.png) | ![scan](docs/screenshots/en/android-scan-mockup.png) | ![edit](docs/screenshots/en/android-edit-mockup.png) | ![home](docs/screenshots/en/android-home-mockup.png) | ![settings](docs/screenshots/en/android-settings-mockup.png) |

## Folder layout

Everything lives in the folder you install into, on Windows and Linux alike.
The container only uses bind mounts relative to it:

| Path | Content |
|---|---|
| `.env` | settings and administrator credentials (keep private) |
| `data/` | inventory, pairings, custom products, catalogs (`/data` in the container) |
| `app/` | server code versions installed from the console (`/app`) |
| `.expirylens/` | `compose.yaml`, updater (`deploy.py`), trusted release key, lock |

Back up `.env`, `data/` and `app/` together, with the service stopped and no catalog import running.

## Install

Requirements: Docker with Compose v2 (`--wait` support) and Python 3.9+ (standard library only).

**Windows** (Docker Desktop in Linux-container mode), in PowerShell:

```powershell
Invoke-WebRequest https://github.com/Leproide/ExpiryLens/releases/latest/download/install.ps1 -OutFile install.ps1
powershell -ExecutionPolicy Bypass -File .\install.ps1                  # creates .\ExpiryLens
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Directory 'D:\Docker\ExpiryLens'
```

**Linux**, as the user who manages the service (member of the `docker` group, or rootless Docker):

```sh
curl -fLO https://github.com/Leproide/ExpiryLens/releases/latest/download/install.sh
sh install.sh                      # creates ./ExpiryLens
sh install.sh "$HOME/expirylens"   # chosen folder
```

The installer asks for port, the address the phones will use, administrator
name/password and interface language, then pulls the image **pinned by digest
in a signed release manifest**. An existing `.env` is reused. Nothing is
scheduled on the host: the container updates itself (see below); an old
`ExpiryLens-…` scheduled task or cron line left by 0.7.x is removed automatically.

To expose the server on the Internet use an HTTPS reverse proxy and set
`TRUST_PROXY=true` if it sends `X-Real-IP`. On the LAN, plain HTTP works but is
not encrypted.

## Docker without the installer

`deploy.py` is the recommended way (it verifies the signed release). With plain
Docker Compose instead, in an empty folder:

1. Copy [examples/compose.yaml](examples/compose.yaml) as `compose.yaml` and
   [.env.example](.env.example) as `.env`.
2. In `.env` set `ADMIN_PASSWORD`, `PUBLIC_URL`, the port (`BIND_ADDRESS`,
   `BIND_PORT`, default `127.0.0.1:65088`; the container always listens on 8000)
   and `EXPIRYLENS_IMAGE` = the `image` value of `release.json` of the release
   (`ghcr.io/leproide/expirylens@sha256:…`, pinned by digest).
3. Linux only: `mkdir -p data app && sudo chown -R 10001:10001 data app`
   (the container runs as uid 10001).
4. `docker compose up -d`, then open `PUBLIC_URL` (or `http://127.0.0.1:65088`).

From the sources: `scripts/test-local.ps1` (Windows) or `scripts/test-local.sh`
(Linux) builds the image locally and starts it with the same hardening and bind mounts.

## Reverse proxy (HTTPS)

Ready-to-adapt examples: [Apache](examples/apache-expirylens.conf) and
[nginx](examples/nginx-expirylens.conf). Behind a proxy on the same host use
`BIND_ADDRESS=127.0.0.1`, `PUBLIC_URL=https://your.host`, `TRUST_PROXY=true`
(the proxy sends `X-Real-IP`; never enable `TRUST_PROXY` when the port is
reachable directly). Allow request bodies of at least 25 MB (update packages)
and long timeouts (catalog downloads for phones).

> Windows + WSL2 in `networkingMode=mirrored`: published ports answer from
> `localhost` and from other devices, but not from the PC itself on its own LAN
> address. Test from another device.

## Android

Download **ExpiryLens.apk** from the [latest release](https://github.com/Leproide/ExpiryLens/releases/latest),
install it and pair the phone: in the console, **Devices → Generate QR**
(administrator password required), then scan it with the app. The app checks
the stable releases every six hours, verifies the download (GitHub SHA-256,
package name, version and **same signing certificate as the installed app**)
and asks Android to install it.

> Builds up to 0.7.x were signed with a debug key. Releases from 0.8.0 use the
> publisher's release key: synchronize the inventory, uninstall the old app,
> install the new one and pair it again (one time only).

## Updates

**The container updates itself.** Every `UPDATE_CHECK_HOURS` (default 6) and on
*Check for updates* in the console (*System & updates*) the server:

1. reads the latest GitHub release and verifies its signed `release.json`, downloads
   `expirylens-server-X.Y.Z.zip` and checks its SHA-256 (or you upload the package
   yourself, for offline installs);
2. accepts it only if it is signed by a key baked into the image
   (`/etc/expirylens/update.pub`, read-only): unsigned or modified packages, older
   versions, path tricks or extra files are refused;
3. unpacks it into a new folder of `app/`; if the release needs other Python packages,
   installs them from its signed `requirements.lock` (every wheel pinned by SHA-256,
   wheels only) into that folder; then self-tests it in a separate process;
4. installs it and restarts (`UPDATE_AUTO_INSTALL=true`, default). With
   `UPDATE_AUTO_INSTALL=false` it waits for *Install and restart* (password again),
   which installs exactly the version and SHA-256 shown.

If a new version never starts, the launcher goes back to the previous one after
three attempts and that version is not installed again automatically; *Restore
previous version* is always available. `UPDATE_CHECK_HOURS=0` checks only on
demand, `UPDATE_REPO=` (empty) disables GitHub (uploads only). The container needs
outbound HTTPS to GitHub and PyPI (`UPDATE_PIP_INDEX_URL` for a mirror).

Nothing is scheduled on the host. The only thing the container cannot replace is
its own **base image** (Python itself, system libraries): the console shows when a
newer one exists, and you apply it when you want, from the installation folder:

```sh
python3 .expirylens/deploy.py update --root .     # Linux
py -3 .expirylens\deploy.py update --root .       # Windows
python3 .expirylens/deploy.py check --root .      # only show versions
```

`deploy.py` verifies the signed release manifest with `.expirylens/update.pub`,
refuses downgrades, pulls the image by digest, restarts and restores the previous
image if the health check fails; it then replaces itself only with the copy whose
hash is in the signed manifest. A newer image always wins over older code
installed by the container.

Catalog updates (Open Food Facts) are separate: *Catalogs* section of the console.

### Migrating an existing installation (0.6/0.7)

Stop the service, back up `.env` and `data/`, then run the installer on the same
folder (`-Directory` / folder argument). The `.env` is reused and `app/` is created.

## Configuration

See [.env.example](.env.example). Main keys: `ADMIN_USER`, `ADMIN_PASSWORD`
(≥ 12 characters; changing it signs out every session and voids unused pairing
codes), `PUBLIC_URL`, `BIND_ADDRESS`, `BIND_PORT`, `APP_LANG`, `TRUST_PROXY`,
`CATALOG_*`, `UPDATE_*`.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r server/requirements.txt pytest httpx
python -m pytest -q tests
```

Android (JDK 17, SDK 35): `cd android && ./gradlew testDebugUnitTest assembleDebug`
or `scripts\build-android.ps1 -DebugBuild` on Windows. Test the local sources in
Docker with `scripts/test-local.ps1` / `scripts/test-local.sh` (builds the image, reuses `.env`,
`data/`, `app/` of the repository folder, all ignored by git).
Releases: see [RELEASING.md](RELEASING.md).

## Security

- Admin console: session cookie (HttpOnly, SameSite=Strict, Secure on HTTPS), CSRF header,
  10 failed logins per 15 minutes per address, strict Content-Security-Policy. Without a
  reverse proxy, Docker Desktop shows every client with the same gateway address, so the
  limit applies to all of them together.
- Pairing codes, code updates and rollbacks require the administrator password again and
  are recorded in the audit log (*System & updates*).
- Container: read-only root filesystem, all capabilities dropped, `no-new-privileges`,
  unprivileged user (uid 10001).
- Updates: Ed25519 signatures (release key fingerprint printed in every release),
  image pinned by digest, APK certificate pinned in CI and checked on the phone.

### Audit

Security review (December 2026): login rate limiting, re-authentication
for pairing, session revocation on credential change, CSP, dependency upgrades
(pip-audit clean), signed update chain.

## License

GPL-3.0-or-later — see [LICENSE](LICENSE). Catalog data: Open Food Facts, Open
Beauty Facts, Open Pet Food Facts (ODbL).

## Author

[Leproide](https://github.com/Leproide)
