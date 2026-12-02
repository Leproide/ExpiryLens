#!/usr/bin/env python3
# ExpiryLens - shared home inventory with expiry dates
# Copyright (C) 2026 Leproide
# Author: https://github.com/Leproide
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install and update the ExpiryLens container (Python 3.9+, standard library only).

    deploy.py install [--root DIR]   first install (asks the settings)
    deploy.py update  [--root DIR]   install the latest signed image
    deploy.py check   [--root DIR]   show installed and latest version
    deploy.py test    [--root DIR]   build and run the local sources

Nothing is ever scheduled: the image changes only when one of these commands
is run by hand (code updates are installed from the web console).

Everything lives in the chosen folder (default: the current one): .env,
data/ (inventory and catalogs) and app/ (code installed from the web console)
are bind mounts relative to it, on Windows and Linux alike. The release
manifest (release.json) must carry an Ed25519 signature of a trusted key
(.expirylens/update.pub, written at install); it pins the image by digest.
"""
import argparse
from contextlib import contextmanager
import getpass
import hashlib
import json
import locale
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import tempfile
from urllib.parse import urlparse
from urllib.request import Request, urlopen

REPO = "Leproide/ExpiryLens"
IMAGE = "ghcr.io/leproide/expirylens"
TAG = r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
# Trusted release key (public). Rotate by editing .expirylens/update.pub.
TRUSTED_PUB = "expirylens-update-pub-v1 GWIPzIEKGn2BRvpAKvhawsOt99e+hBZN3AZN6VXwYp4="
COMPOSE = """services:
  expirylens:
    image: ${EXPIRYLENS_IMAGE:?}
    restart: unless-stopped
    env_file: .env
    ports:
      - "${BIND_ADDRESS:-0.0.0.0}:${BIND_PORT:-65088}:8000"
    volumes:
      - ./data:/data
      - ./app:/app
    read_only: true
    tmpfs:
      - /tmp:size=64m
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
# Fixed subnet: Docker's fallback pools (192.168.0.0/16) can overlap the LAN and
# send the replies to phones into the bridge. Change EXPIRYLENS_SUBNET in .env
# if 10.213.71.0/24 is used on your network.
networks:
  default:
    ipam:
      config:
        - subnet: ${EXPIRYLENS_SUBNET:-10.213.71.0/24}
"""

MESSAGES = {
    "en": {
        "too_large": "Release response too large",
        "bad_tag": "Invalid release tag",
        "unstable": "The latest release is not stable",
        "bad_signature": "Release signature not valid for the trusted keys: update refused",
        "bad_manifest": "Release manifest does not match the release",
        "bad_image": "Invalid image reference in the release",
        "env_reused": "Using the existing .env.",
        "ask_port": "Server port [65088]: ",
        "bad_port": "Invalid port",
        "ask_url": "Address reachable from the phone [{default}]: ",
        "ask_user": "Administrator name [admin]: ",
        "ask_password": "Administrator password (at least 12 characters): ",
        "ask_lang": "Interface language: auto, en, it [auto]: ",
        "ask_countries": "Countries of the offline catalog for phones, two-letter ISO codes separated by commas (e.g. IT or IT,CH) [{default}]: ",
        "bad_countries": "Unknown country codes: {items}. Use two-letter ISO codes (IT, CH, DE, US, ...).",
        "no_countries": "No valid country given: installation stopped, nothing was changed.",
        "countries_offline": "The Open Food Facts country list cannot be downloaded now: enter the country tags directly\n(list: " + "https://static.openfoodfacts.org/data/taxonomies/countries.json" + ").",
        "ask_country_tags": "Open Food Facts country tags separated by commas [en:italy]: ",
        "bad_country_tag": "Invalid country tag: {tag} (expected, for example, en:italy).",
        "bad_password": "Invalid password",
        "bad_url": "Invalid address",
        "newer_installed": "Installed version {installed} is newer than {latest}: nothing to do.",
        "downgrade": "Release {latest} is older than version {seen} already installed here: refused.",
        "up_to_date": "Server up to date: {tag}",
        "label_mismatch": "The image version does not match the release",
        "running": "Server running: {tag}",
        "totp_hint": "Console sign-in needs the authenticator and it is not registered yet. On this host run:\n  {command} setup",
        "totp_setup": "No authenticator registered yet: without it nobody can sign in to the console. Register it now.",
        "totp_unknown": "Could not check the console authenticator ({error}). If it is not registered yet, on this host run:\n  {command} setup",
        "rollback": "Start failed: previous image restored.",
        "legacy_removed": "Removed the old scheduled task {name}: updates now run only by hand.",
        "legacy_failed": "Could not remove the old scheduled task {name} ({error}): delete it by hand.",
        "deploy_bad": "deploy.py in the release does not match the signed manifest",
        "self_updated": "Updater updated to {tag}.",
        "check": "Installed: {installed} · latest signed release: {latest}",
        "busy": "Another ExpiryLens operation is running in this folder.",
        "no_version": "versionName not found in android/app/build.gradle.kts",
    },
    "it": {
        "too_large": "Risposta della release troppo grande",
        "bad_tag": "Tag di release non valido",
        "unstable": "L'ultima release non è stabile",
        "bad_signature": "Firma della release non valida per le chiavi fidate: aggiornamento rifiutato",
        "bad_manifest": "Il manifest della release non corrisponde alla release",
        "bad_image": "Riferimento immagine non valido nella release",
        "env_reused": "Uso il .env esistente.",
        "ask_port": "Porta del server [65088]: ",
        "bad_port": "Porta non valida",
        "ask_url": "Indirizzo raggiungibile dal telefono [{default}]: ",
        "ask_user": "Nome amministratore [admin]: ",
        "ask_password": "Password amministratore (almeno 12 caratteri): ",
        "ask_lang": "Lingua dell'interfaccia: auto, en, it [auto]: ",
        "ask_countries": "Paesi del catalogo offline per i telefoni, codici ISO a due lettere separati da virgola (es. IT oppure IT,CH) [{default}]: ",
        "bad_countries": "Codici paese sconosciuti: {items}. Usa i codici ISO a due lettere (IT, CH, DE, US, ...).",
        "no_countries": "Nessun paese valido: installazione interrotta, nulla è stato modificato.",
        "countries_offline": "Ora non riesco a scaricare l'elenco dei paesi di Open Food Facts: inserisci direttamente i tag\n(elenco: " + "https://static.openfoodfacts.org/data/taxonomies/countries.json" + ").",
        "ask_country_tags": "Tag dei paesi di Open Food Facts separati da virgola [en:italy]: ",
        "bad_country_tag": "Tag paese non valido: {tag} (atteso per esempio en:italy).",
        "bad_password": "Password non valida",
        "bad_url": "Indirizzo non valido",
        "newer_installed": "La versione installata {installed} è più recente di {latest}: nessuna azione.",
        "downgrade": "La release {latest} è più vecchia della {seen} già installata qui: rifiutata.",
        "up_to_date": "Server aggiornato: {tag}",
        "label_mismatch": "La versione dell'immagine non corrisponde alla release",
        "running": "Server attivo: {tag}",
        "totp_hint": "Per accedere alla console serve l'autenticatore e non è ancora registrato. Su questo host esegui:\n  {command} setup",
        "totp_setup": "Nessun autenticatore registrato: senza, nessuno può accedere alla console. Registralo adesso.",
        "totp_unknown": "Impossibile verificare l'autenticatore della console ({error}). Se non è ancora registrato, su questo host esegui:\n  {command} setup",
        "rollback": "Avvio fallito: ripristinata l'immagine precedente.",
        "legacy_removed": "Rimossa la vecchia attività pianificata {name}: gli aggiornamenti ora si fanno solo a mano.",
        "legacy_failed": "Impossibile rimuovere la vecchia attività pianificata {name} ({error}): cancellala a mano.",
        "deploy_bad": "deploy.py della release non corrisponde al manifest firmato",
        "self_updated": "Aggiornatore aggiornato alla {tag}.",
        "check": "Installata: {installed} · ultima release firmata: {latest}",
        "busy": "Un'altra operazione ExpiryLens è in corso in questa cartella.",
        "no_version": "versionName non trovato in android/app/build.gradle.kts",
    },
}


def language():
    """EXPIRYLENS_LANG/APP_LANG, then the locale of the system."""
    for key in ("EXPIRYLENS_LANG", "APP_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(key, "").strip().lower()
        if value[:2] in MESSAGES:
            return value[:2]
        if key == "APP_LANG" and value not in ("", "auto"):
            break
    if os.name == "nt":
        try:
            import ctypes
            if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x10:  # LANG_ITALIAN
                return "it"
        except (AttributeError, OSError):
            pass
    name = (locale.getlocale()[0] or "").lower()
    return "it" if name.startswith(("it", "italian")) else "en"


LANG = language()


def t(key, **args):
    return MESSAGES[LANG].get(key, MESSAGES["en"][key]).format(**args)


# ---- Ed25519 verification (RFC 8032, verify only, no dependencies) ----

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _add(a, b):
    p1 = (a[1] - a[0]) * (b[1] - b[0]) % _P
    p2 = (a[1] + a[0]) * (b[1] + b[0]) % _P
    p3 = 2 * a[3] * b[3] * _D % _P
    p4 = 2 * a[2] * b[2] % _P
    e, f, g, h = p2 - p1, p4 - p3, p4 + p3, p2 + p1
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _mul(s, point):
    result = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            result = _add(result, point)
        point = _add(point, point)
        s >>= 1
    return result


def _equal(a, b):
    return (a[0] * b[2] - b[0] * a[2]) % _P == 0 and (a[1] * b[2] - b[1] * a[2]) % _P == 0


def _x(y, sign):
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P:
        x = x * _SQRT_M1 % _P
    if (x * x - x2) % _P:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


def _point(raw):
    if len(raw) != 32:
        return None
    y = int.from_bytes(raw, "little")
    sign, y = y >> 255, y & ((1 << 255) - 1)
    x = _x(y, sign)
    return None if x is None else (x, y, 1, x * y % _P)


_GY = 4 * pow(5, _P - 2, _P) % _P
_G = (_x(_GY, 0), _GY, 1, _x(_GY, 0) * _GY % _P)


def ed25519_verify(public, message, signature):
    if len(signature) != 64:
        return False
    a, r = _point(public), _point(signature[:32])
    s = int.from_bytes(signature[32:], "little")
    if a is None or r is None or s >= _L:
        return False
    h = int.from_bytes(hashlib.sha512(signature[:32] + public + message).digest(), "little") % _L
    return _equal(_mul(s, _G), _add(r, _mul(h, a)))


def trusted_keys(root):
    import base64
    path = root / ".expirylens" / "update.pub"
    text = path.read_text(encoding="utf-8") if path.exists() else TRUSTED_PUB
    keys = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[0] == "expirylens-update-pub-v1":
            raw = base64.b64decode(fields[1], validate=True)
            if len(raw) == 32:
                keys.append(raw)
    if not keys:
        raise ValueError(t("bad_signature"))
    return keys


def verify_signed(body, signature, keys):
    import base64
    try:
        raw = base64.b64decode(json.loads(signature)["sig"], validate=True)
    except (ValueError, KeyError, TypeError):
        raise ValueError(t("bad_signature"))
    for key in keys:
        if ed25519_verify(key, body, raw):
            return hashlib.sha256(key).hexdigest()[:16]
    raise ValueError(t("bad_signature"))


# ---- releases ----

def fetch(url, limit=2_000_000):
    req = Request(url, headers={"User-Agent": "ExpiryLens-updater"})
    with urlopen(req, timeout=30) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError(t("bad_manifest"))
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError(t("too_large"))
    return body


def version(tag):
    match = re.fullmatch(TAG, tag)
    if not match:
        raise ValueError(t("bad_tag"))
    return tuple(map(int, match.groups()))


def latest(root):
    """Verified release manifest of the latest stable GitHub release."""
    release = json.loads(fetch("https://api.github.com/repos/" + REPO + "/releases/latest"))
    tag = release["tag_name"]
    version(tag)
    if release["draft"] or release["prerelease"]:
        raise ValueError(t("unstable"))
    base = "https://github.com/" + REPO + "/releases/download/" + tag + "/"
    body = fetch(base + "release.json", 65536)
    key = verify_signed(body, fetch(base + "release.json.sig", 4096), trusted_keys(root))
    manifest = json.loads(body)
    if manifest.get("name") != "expirylens" or "v" + str(manifest.get("version")) != tag:
        raise ValueError(t("bad_manifest"))
    if not re.fullmatch(re.escape(IMAGE) + r"@sha256:[0-9a-f]{64}", str(manifest.get("image", ""))):
        raise ValueError(t("bad_image"))
    manifest.update(tag=tag, key_id=key, base=base)
    return manifest


def atomic(path, text, mode=0o644):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False, newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(f.name, mode)
    os.replace(f.name, path)


COUNTRIES_URL = "https://static.openfoodfacts.org/data/taxonomies/countries.json"
COUNTRY_TAG = re.compile(r"[a-z]{2}:[a-z0-9-]{1,80}")


def country_tags():
    """Official Open Food Facts country taxonomy: ISO code -> tag, English name -> tag.

    Empty maps when the list cannot be downloaded (the installer then asks for tags)."""
    try:
        data = json.loads(fetch(COUNTRIES_URL, 5_000_000))
    except (OSError, ValueError):
        return {}, {}
    codes, names = {}, {}
    if not isinstance(data, dict):
        return codes, names
    for tag, entry in sorted(data.items()):
        if not COUNTRY_TAG.fullmatch(tag) or not isinstance(entry, dict):
            continue
        code = (entry.get("country_code_2") or {}).get("en") if isinstance(entry.get("country_code_2"), dict) else None
        if isinstance(code, str) and re.fullmatch(r"[A-Za-z]{2}", code.strip()):
            codes.setdefault(code.strip().upper(), tag)
        name = (entry.get("name") or {}).get("en") if isinstance(entry.get("name"), dict) else None
        if isinstance(name, str) and name.strip():
            names.setdefault(name.strip().lower(), tag)
    return codes, names


def region_hint(codes, names):
    """ISO code of this system's region (it_IT, Italian_Italy...), else IT."""
    candidates = [os.environ.get(k, "") for k in ("LC_ALL", "LC_CTYPE", "LANG")] + [locale.getlocale()[0] or ""]
    tags = {v: k for k, v in codes.items()}
    for value in candidates:
        region = re.split(r"[._@]", value.replace("-", "_") + "_")[1] if "_" in value or "-" in value else ""
        if region.upper() in codes:
            return region.upper()
        if region.lower() in names and names[region.lower()] in tags:  # Windows: Italian_Italy
            return tags[names[region.lower()]]
    return "IT" if "IT" in codes else next(iter(sorted(codes)), "IT")


def ask_countries():
    """CATALOG_COUNTRIES for the regional (offline) catalog, as Open Food Facts tags."""
    codes, names = country_tags()
    if codes:
        default = region_hint(codes, names)
        known = set(codes.values())
        for _ in range(3):
            raw = input(t("ask_countries", default=default)).strip() or default
            items = [x.strip() for x in raw.replace(";", ",").split(",") if x.strip()]
            tags = [codes.get(x.upper()) or (x.lower() if x.lower() in known else None) for x in items]
            bad = [x for x, tag in zip(items, tags) if not tag]
            if items and not bad:
                return ",".join(dict.fromkeys(tags))
            print(t("bad_countries", items=", ".join(bad) or "-"))
        raise ValueError(t("no_countries"))
    print(t("countries_offline"))
    raw = input(t("ask_country_tags")).strip().lower() or "en:italy"
    tags = [x.strip() for x in raw.replace(";", ",").split(",") if x.strip()]
    for tag in tags:
        if not COUNTRY_TAG.fullmatch(tag):
            raise ValueError(t("bad_country_tag", tag=tag))
    if not tags:
        raise ValueError(t("no_countries"))
    return ",".join(dict.fromkeys(tags))


def configure(root):
    path = root / ".env"
    if path.exists():
        print(t("env_reused"))
        return
    try:
        ip = socket.gethostbyname(socket.gethostname())
    except OSError:
        ip = "127.0.0.1"
    port = input(t("ask_port")).strip() or "65088"
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError(t("bad_port"))
    default = "http://" + ip + ":" + port
    url = input(t("ask_url", default=default)).strip() or default
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        raise ValueError(t("bad_url"))
    user = input(t("ask_user")).strip() or "admin"
    password = getpass.getpass(t("ask_password"))
    if len(password) < 12 or password.startswith("CHANGE-ME-"):
        raise ValueError(t("bad_password"))
    lang = (input(t("ask_lang")).strip().lower() or "auto")
    if lang not in ("auto", "en", "it"):
        lang = "auto"
    countries = ask_countries()
    fields = dict(ADMIN_USER=user, ADMIN_PASSWORD=password, PUBLIC_URL=url, BIND_PORT=port,
                  BIND_ADDRESS="0.0.0.0", APP_LANG=lang, CATALOG_AUTO_UPDATE="true", CATALOG_COUNTRIES=countries)

    def quote(value):
        # Docker Compose double-quoted dotenv values support escaped dollars and quotes.
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$") + '"'
    # Built-in open(): Path.open() has no "opener" argument. "x" never overwrites an existing .env.
    with open(path, "x", encoding="utf-8", newline="\n", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        for key, value in fields.items():
            f.write(key + "=" + quote(value) + "\n")


@contextmanager
def locked(path):
    with path.open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(t("busy"))
        yield


def read_state(root):
    try:
        return json.loads((root / ".expirylens" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def deploy(root, tag, ref, local=False):
    meta = root / ".expirylens"
    compose = meta / "compose.yaml"
    atomic(compose, COMPOSE)
    args = ["docker", "compose", "-p", "expirylens",
            "--project-directory", str(root), "--env-file", str(root / ".env"), "-f", str(compose)]
    env = dict(os.environ, EXPIRYLENS_IMAGE=ref)

    def docker(*cmd, capture=False):
        return subprocess.run(cmd, env=env, cwd=root, check=True, text=True,
                              stdout=subprocess.PIPE if capture else None).stdout

    def label(image):
        return docker("docker", "image", "inspect", "--format",
                      '{{index .Config.Labels "org.opencontainers.image.version"}}', image, capture=True).strip()
    cid = docker(*args, "ps", "-aq", "expirylens", capture=True).strip()
    previous = None
    if cid:
        previous = docker("docker", "inspect", "--format", "{{.Image}}", cid, capture=True).strip()
        current = label(previous)
        plain = current[:-5] if current.endswith("-test") else current
        if not local and re.fullmatch(TAG, plain) and version(plain) > version(tag):
            print(t("newer_installed", installed=plain, latest=tag))
            return False
        if not local and current == tag and docker("docker", "inspect", "--format",
                                                   "{{if .State.Health}}{{.State.Health.Status}}{{end}}", cid, capture=True).strip() == "healthy":
            print(t("up_to_date", tag=tag))
            return False
    expected = tag + "-test" if local else tag
    if local:
        docker("docker", "build", "--build-arg", "VERSION=" + expected, "-t", ref, str(root / "server"))
    else:
        docker("docker", "pull", ref)
    if label(ref) != expected:
        raise ValueError(t("label_mismatch"))
    for folder in ("data", "app"):
        (root / folder).mkdir(exist_ok=True)
    if os.name != "nt":
        # The container runs as uid 10001: fix ownership inside the Docker
        # namespace only when it cannot write (also works with rootless Docker).
        mounts = ["--mount", "type=bind,src=" + str(root / "data") + ",dst=/data",
                  "--mount", "type=bind,src=" + str(root / "app") + ",dst=/app"]
        probe = subprocess.run(["docker", "run", "--rm", "--user", "10001:10001", *mounts, "--entrypoint", "python", ref, "-c",
                                "import os,sys;sys.exit(0 if all(os.access(p,os.W_OK) for p in ('/data','/app')) else 1)"],
                               env=env, cwd=root)
        if probe.returncode:
            docker("docker", "run", "--rm", "--user", "0", *mounts, "--entrypoint", "chown", ref, "-R", "10001:10001", "/data", "/app")
    try:
        docker(*args, "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "180")
    except subprocess.CalledProcessError:
        if previous:
            docker("docker", "tag", previous, "expirylens-rollback:local")
            env["EXPIRYLENS_IMAGE"] = "expirylens-rollback:local"
            docker(*args, "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "180")
            print(t("rollback"))
        raise
    print(t("running", tag=tag))
    return True


ADMINCTL = ["python", "/opt/expirylens/bundle/adminctl.py", "totp"]
TOTP_COMMAND = "docker exec -it expirylens-expirylens-1 " + " ".join(ADMINCTL)


def ensure_totp(root, ref, interactive=None):
    """Without an authenticator nobody can sign in to the console: register it now.

    Runs adminctl.py inside the running container as its own user (docker
    exec default). Never fails the deployment: on any problem it prints the
    command to run by hand. Returns True when an authenticator is configured."""
    args = ["docker", "compose", "-p", "expirylens", "--project-directory", str(root),
            "--env-file", str(root / ".env"), "-f", str(root / ".expirylens" / "compose.yaml")]
    env = dict(os.environ, EXPIRYLENS_IMAGE=ref)
    status = subprocess.run(args + ["exec", "-T", "expirylens"] + ADMINCTL + ["status"], env=env, cwd=root,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if status.returncode == 0:
        return True
    if status.returncode != 1:  # container not running, image without adminctl.py, ...
        print(t("totp_unknown", command=TOTP_COMMAND, error="exit " + str(status.returncode)))
        return False
    if interactive is None:
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if not interactive:
        print(t("totp_hint", command=TOTP_COMMAND))
        return False
    print(t("totp_setup"))
    done = subprocess.run(args + ["exec", "expirylens"] + ADMINCTL + ["setup"], env=env, cwd=root).returncode == 0
    if not done:
        print(t("totp_hint", command=TOTP_COMMAND))
    return done


def install_updater(root, release):
    """Replace .expirylens/deploy.py with the signed copy of the release."""
    entry = root / ".expirylens" / "deploy.py"
    meta = release.get("deploy") or {}
    if not re.fullmatch(r"[0-9a-f]{64}", str(meta.get("sha256", ""))):
        raise ValueError(t("deploy_bad"))
    if entry.exists() and hashlib.sha256(entry.read_bytes()).hexdigest() == meta["sha256"]:
        return
    body = fetch(release["base"] + "deploy.py", 1_000_000)
    if hashlib.sha256(body).hexdigest() != meta["sha256"]:
        raise ValueError(t("deploy_bad"))
    if entry.exists():
        atomic(root / ".expirylens" / "deploy.py.prev", entry.read_text(encoding="utf-8"))
    atomic(entry, body.decode("utf-8"))
    print(t("self_updated", tag=release["tag"]))


def remove_legacy_schedule(root):
    """Delete the periodic task that ExpiryLens 0.7.x registered for this folder.

    Updates never run unattended: the image changes only when someone runs
    deploy.py. Only the task/cron line named after this folder is touched.
    """
    key = hashlib.sha256(str(root).encode()).hexdigest()[:10]
    name = "ExpiryLens-" + key
    try:
        if os.name == "nt":
            found = subprocess.run(["schtasks", "/Query", "/TN", name], capture_output=True, text=True)
            if found.returncode == 0:
                subprocess.run(["schtasks", "/Delete", "/F", "/TN", name], check=True, capture_output=True)
                print(t("legacy_removed", name=name))
            return
        current = subprocess.run(["crontab", "-l"], capture_output=True, text=True, env=dict(os.environ, LC_ALL="C"))
        if current.returncode:
            return  # no crontab (or no cron at all): nothing to remove
        mark = "# " + name
        lines = current.stdout.splitlines()
        kept = [line for line in lines if not line.endswith(mark)]
        if len(kept) != len(lines):
            subprocess.run(["crontab", "-"], input="\n".join(kept) + "\n", text=True, check=True)
            print(t("legacy_removed", name=name))
    except (OSError, subprocess.SubprocessError) as exc:
        print(t("legacy_failed", name=name, error=exc), file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="ExpiryLens installer/updater")
    parser.add_argument("mode", choices=["install", "update", "check", "test"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    opts = parser.parse_args()
    root = opts.root.resolve()
    meta = root / ".expirylens"
    meta.mkdir(parents=True, exist_ok=True)
    entry = meta / "deploy.py"
    with locked(meta / "update.lock"):
        remove_legacy_schedule(root)
        subprocess.run(["docker", "compose", "version"], check=True, stdout=subprocess.DEVNULL)
        if opts.mode == "test":
            source = (root / "server" / "version.py").read_text(encoding="utf-8")
            match = re.search(r'^VERSION\s*=\s*"([0-9.]+)"', source, re.M)
            if not match:
                raise ValueError(t("no_version"))
            tag = "v" + match.group(1)
            version(tag)
            configure(root)
            deploy(root, tag, "expirylens-test:" + tag, local=True)
            ensure_totp(root, "expirylens-test:" + tag)
            # The local updater replaces any older copy (kept as deploy.py.prev).
            current = Path(__file__).resolve()
            if current != entry.resolve():
                if entry.exists():
                    atomic(meta / "deploy.py.prev", entry.read_text(encoding="utf-8"))
                atomic(entry, current.read_text(encoding="utf-8"))
            if not (meta / "update.pub").exists():
                atomic(meta / "update.pub", "# ExpiryLens trusted release key\n" + TRUSTED_PUB + "\n")
        else:
            if opts.mode == "install" and not (meta / "update.pub").exists():
                atomic(meta / "update.pub", "# ExpiryLens trusted release key\n" + TRUSTED_PUB + "\n")
            release = latest(root)
            state = read_state(root)
            seen = state.get("max_version")
            if opts.mode == "check":
                print(t("check", installed=seen or "-", latest=release["tag"]))
                return
            if seen and re.fullmatch(TAG, seen) and version(release["tag"]) < version(seen):
                raise ValueError(t("downgrade", latest=release["tag"], seen=seen))
            if opts.mode == "install":
                configure(root)
            deploy(root, release["tag"], release["image"])
            if not seen or version(release["tag"]) > version(seen):
                atomic(meta / "state.json", json.dumps({"max_version": release["tag"]}))
            install_updater(root, release)
            ensure_totp(root, release["image"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
