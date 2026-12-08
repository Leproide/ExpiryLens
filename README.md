<img src="docs/expirylens-icon.png" alt="ExpiryLens" width="96" align="right">

# ExpiryLens

[Italiano](README-ITALIAN.md)

> [!IMPORTANT]
> **The first product catalog download takes a long time.** The server downloads
> the Open Food Facts data, several GB, and then converts it into its own catalog.
> The final catalog is much smaller, usually under 1 GB, but the download needs that
> much free space temporarily, and up to about 1 GB of RAM during the conversion
> (`CATALOG_SQLITE_CACHE_MB`, see [Configuration](#configuration)). Progress is shown in the console, **Catalogs** section;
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
name/password, interface language and the countries of the offline catalog, then pulls the image **pinned by digest
in a signed release manifest**. An existing `.env` is reused. Nothing is
scheduled on the host: the container updates itself (see below); an old
`ExpiryLens-…` scheduled task or cron line left by 0.7.x is removed automatically.

Countries are entered as two-letter ISO codes, comma separated (`IT`, `IT,CH`, ...). The
accepted codes and tags are those of the official
[Open Food Facts country list](https://static.openfoodfacts.org/data/taxonomies/countries.json)
(field `country_code_2` for the code, top-level key such as `en:italy` for the tag).
See `CATALOG_COUNTRIES` below to change them later.

At the end the installer registers the console authenticator (see
[Authenticator](#authenticator-totp)): scan the QR code with the app and type a code.
Without a terminal, or if you cancel, it prints the command to run later. How to
reach the server from the LAN, a VPN or a VPS with HTTPS:
[Exposure](#exposure-local-lan-vpn-vps).

## Authenticator (TOTP)

From 0.9.0 a console session needs **username, password and a 6-digit code** from an
authenticator app (Aegis, 2FAS, Google Authenticator, ...). There is no other way into
`/admin/*`: HTTP Basic is not accepted and a phone token is not an administrator
credential. Until an authenticator is registered, console sign-in is disabled.

The authenticator is registered **only from the host**, by whoever controls Docker
there. `deploy.py install`/`update` (and the installers) do it for you when none is
registered yet; by hand, from any folder:

```sh
docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup    # first time: shows key, URI and a QR code, then asks for a code
docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp status   # configured or not (never shows the key)
docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp reset    # lost phone: new authenticator, console sessions signed out
```

- The key is saved only after a valid code confirms it, and that code cannot be used
  to sign in: wait for the next one. Every code works once.
- `setup`/`reset` sign out every console session and void unused pairing codes.
  **Paired phones are not touched**: they keep their own token and need no code.
- The key is stored in `data/inventory.sqlite`: protect backups of `data/` like `.env`.
- The container name above is the one created by the installer (`docker ps` shows it).
  With your own compose file: `docker compose exec expirylens python /opt/expirylens/bundle/adminctl.py totp setup`.
- **Upgrading from 0.8.x**: the container may install 0.9.0 code by itself, but the
  command needs the 0.9.0 image. Run `deploy.py update` (see [Updates](#updates)), then
  `setup` (the 0.8.x updater that runs this first update does not know about TOTP yet;
  from 0.9.0 on, `deploy.py` offers the registration itself). Until then the console
  shows the same instructions on the sign-in page.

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
4. `docker compose up -d`, then `docker compose exec expirylens python /opt/expirylens/bundle/adminctl.py totp setup`
   (see [Authenticator](#authenticator-totp)) and open `PUBLIC_URL` (or `http://127.0.0.1:65088`).

From the sources: `scripts/test-local.ps1` (Windows) or `scripts/test-local.sh`
(Linux) builds the image locally and starts it with the same hardening and bind mounts.

## Exposure: local, LAN, VPN, VPS

Inside the container the server always listens on `0.0.0.0:8000`: that is intended,
Docker needs it to publish the port. **Who can reach it** is decided by
`BIND_ADDRESS` and `BIND_PORT` in `.env` (the host side of the port) and by
`PUBLIC_URL`, the address written in the pairing QR code. ExpiryLens is designed
for a home network reachable from outside through a VPN; publishing it on the
internet needs HTTPS and a security review of your own setup.

**Same computer only** (console on this PC, no phones):

```ini
BIND_ADDRESS=127.0.0.1
BIND_PORT=65088
PUBLIC_URL=http://127.0.0.1:65088
```

**LAN and VPN** (installer default; phones at home or through your VPN):

```ini
BIND_ADDRESS=0.0.0.0
BIND_PORT=65088
PUBLIC_URL=http://192.168.1.10:65088
```

`PUBLIC_URL` must be an address the phones reach both at home and through the VPN
(the LAN address, if the VPN routes the home network). Traffic is plain HTTP inside
the LAN; the VPN encrypts it from outside.

**VPS with HTTPS**, nginx or Apache on the same host:

```ini
BIND_ADDRESS=127.0.0.1
BIND_PORT=65088
PUBLIC_URL=https://expiry.example.com
TRUST_PROXY=true
```

The proxy forwards to `http://127.0.0.1:65088`, as in the examples for
[nginx](examples/nginx-expirylens.conf) and [Apache](examples/apache-expirylens.conf);
replace `expiry.example.com` and the certificate paths. `TRUST_PROXY=true` makes the
server read the client address from `X-Real-IP` (sent by both examples): enable it
only when the port is bound to `127.0.0.1`. Allow request bodies of at least 25 MB
(update packages) and long timeouts (catalog downloads for phones).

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

At every opening the app reads the version of the paired server (`/health`):
if the server is newer it proposes the app update from GitHub (downloaded in
advance on Wi-Fi, verified as above), if it is older it says that the server
needs updating. **Tomorrow** hides the same proposal until the next day. The
server version only triggers the proposal: the APK always comes from the GitHub
release of this repository.

**Reminders.** Every morning around 9 the app posts the products that expire
within the advance notice, reading the inventory saved on the phone: it works
without opening the app, also when the server is unreachable (the notice says
so). A synchronization runs every 15 minutes when Android allows it. In
**Settings → Notifications** allow notifications and **Allow in background**
(battery optimization off): without it Android can delay reminders a lot when
the app is not used for a while. On Xiaomi, Samsung, Huawei and similar phones
also allow autostart or set the app as never sleeping. A force stop cancels
the reminders until the app is opened again.

**Permissions.** Right after pairing, and at the first start of every new app
version, the app asks only for what is still missing: notifications (Android 13+),
then the exclusion from battery optimization. The camera is asked at the first scan
and "install unknown apps" at the first update, when they are needed; daily alarms
and the restart after a reboot need no confirmation.

**Repeat every hour** (on by default): while products are about to expire, the
notice rings again every hour from 8 to 22 until you tap **Enough for today** in the
notification; it starts again the next morning. A notice changed at night or after
**Enough for today** is updated without sound. Hourly alarms need **Allow in
background**: otherwise Android can limit them to a few a day.

**Notification sound.** In **Settings → Notifications**, **Choose sound** opens the
phone's sound picker (default, silent or any notification sound of the phone);
**Other notification settings** opens the system page for vibration, lock screen
and the rest. Android does not let an app change the sound of an existing
notification channel, so each new sound creates a new channel and deletes the old
one: settings changed by hand on the old channel start again from the defaults.

**Editing products.** Identical units (same product, expiry and location) are one
row with their count (`×3`). The row menu has **Edit**: expiry, location and
quantity of the whole group; with fewer units the extra ones are removed, with more
new ones are added. A product consumed meanwhile on another phone is not brought
back by an edit. With a paired server, editing needs server 0.9.6 or later: with an
older server saving stays disabled, with a notice.

> Builds up to 0.7.x were signed with a debug key. Releases from 0.8.0 use the
> publisher's release key: synchronize the inventory, uninstall the old app,
> install the new one and pair it again (one time only).

### Reading the expiry date

Frame only the date inside the viewfinder; tap **Read now** if it does not stop by itself.
Each frame is read as taken and after three kinds of cleanup (local contrast,
dot-matrix dots, dots joined into strokes); dark or light lettering is detected on its own.
A date is proposed when it is read twice, and you always confirm it.

| On the label | Saved as |
|---|---|
| `24/12/2026`, `24.12.26`, `24 12 26`, `2026-12-24`, `2026/12/24` | that day |
| `24 DIC 2026`, `24 dicembre 26`, `DEC 24, 2026`, `24DEC26` | that day |
| `EXP 241226`, `SCAD 24122026` | that day |
| `08/2027`, `08.2027`, `fine 08/27`, `EXP 08/27` | month only (end of month in the calendar) |
| `DEC 2027`, `dic. 2027`, `Dezember 2027`, `DEC 27` | month only |

Month names and abbreviations are recognised in Italian, English, French, German,
Spanish, Portuguese and Dutch. Common misreadings of dot-matrix prints are corrected
(`1Z` → `12`, `0B` → `08`, a slash read as `X`, a year split by a space). A month
with a two-digit year and no day is accepted only after a keyword (`fine`, `EXP`, `BB`, ...)
or a month name, because `12/11` alone is usually a day and a month. Lot codes and
times (`L 111124`, `00:22`) are ignored.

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

**`CATALOG_COUNTRIES`** (default `en:italy`): countries of the **regional catalog**, the smaller
one that phones can download for offline use. Searches through the server always use the
world catalog. The installer asks for two-letter ISO codes (`IT`, `IT,CH`, ...; default: the
region of the system) and converts them with the official
[Open Food Facts country list](https://static.openfoodfacts.org/data/taxonomies/countries.json);
in `.env` the value is a comma-separated list of tags such as `en:italy,en:switzerland`.
Changing it rebuilds the catalogs at the next update.

**`CATALOG_SQLITE_CACHE_MB`** (default `1024`, range 16-4096): RAM used as SQLite cache while
the catalogs are built. With 1024 the whole world catalog (about 500 MB) stays in memory
during a full rebuild, so the disk is written mostly at the end: this matters with slow
storage and with Docker Desktop on Windows, where the data folder goes through file
sharing. The memory is used only during the import and released afterwards. On machines
with 1-2 GB of RAM set `128`-`256`: the rebuild is slower but cannot exhaust the memory.
Incremental updates are small and are not affected.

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

- Admin console: username, password and a single-use TOTP code (registered only from the
  host, see [Authenticator](#authenticator-totp)); the administrative API accepts only that
  session (no HTTP Basic, no phone tokens). Session cookie (HttpOnly, SameSite=Strict,
  Secure on HTTPS), CSRF header, 10 failed logins per 15 minutes per address, strict Content-Security-Policy. Without a
  reverse proxy, Docker Desktop shows every client with the same gateway address, so the
  limit applies to all of them together.
- Pairing codes, code updates and rollbacks require the administrator password again and
  are recorded in the audit log (*System & updates*).
- Container: read-only root filesystem, all capabilities dropped, `no-new-privileges`,
  unprivileged user (uid 10001).
- Updates: Ed25519 signatures (release key fingerprint printed in every release),
  image pinned by digest, APK certificate pinned in CI and checked on the phone (an APK
  without a readable signature, or signed by another certificate, is not offered).
- Phones: one token each (stored server-side as a hash), revocable from the console;
  pairing codes are single use and expire after 5 minutes.

### Audit

Security review (December 2026): login rate limiting, re-authentication
for pairing, session revocation on credential change, CSP, dependency upgrades
(pip-audit clean), signed update chain.

0.9.0: second factor (TOTP) for the console, registered only from the host; HTTP Basic
with the password alone no longer opens `/admin/*`; phone tokens refused on `/admin/*`;
console sessions from 0.8.x ended at the upgrade while phone tokens stay valid; empty
sign-in form; Android update check now refuses APKs whose signature is missing or
unreadable (before it only refused a different certificate). Tested: altered packages
(signature, one byte, extra/missing file, path traversal, edited manifest) and changed
installed files are refused by the updater and the launcher.

## License

GPL-3.0-or-later — see [LICENSE](LICENSE). Catalog data: Open Food Facts, Open
Beauty Facts, Open Pet Food Facts (ODbL).

## Author

[Leproide](https://github.com/Leproide)
