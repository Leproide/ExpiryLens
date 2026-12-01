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
"""Signed ExpiryLens server packages (same design as Hestia's release packages).

A package is a zip holding manifest.json (name, version, requirements hash and
the SHA-256 of every file), manifest.sig (Ed25519 signature of the exact
manifest bytes) and the files. The trusted public keys are baked into the
container image (/etc/expirylens/update.pub, root-owned): the web console can
never change them. This module is the only implementation used by the web
updater, the launcher and tools/release_sign.py.
"""
import base64
import hashlib
import json
import os
import re
import stat
import time
import zipfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

NAME = 'expirylens-server'
PUB_HEADER = 'expirylens-update-pub-v1'
KEY_HEADER = 'expirylens-update-key-v1'
MANIFEST = 'manifest.json'
SIGNATURE = 'manifest.sig'
MAX_PACKAGE = 20 << 20
MAX_FILE = 8 << 20
MAX_TOTAL = 40 << 20
MAX_FILES = 64
VERSION_RE = re.compile(r'(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})')
# Flat layout only: no directories, no hidden files, no path tricks.
FILE_RE = re.compile(r'[A-Za-z0-9_][A-Za-z0-9._-]{0,99}')
# Files of a server package (and of the image bundle, see server/Dockerfile).
RUNTIME_FILES = ('app.py', 'catalog_update.py', 'off_feed.py', 'i18n.py', 'version.py', 'package.py',
                 'launcher.py', 'selfupdate.py', 'totp.py', 'adminctl.py', 'index.html', 'console.js',
                 'requirements.lock')
# Python packages: requirements.lock pins every wheel by SHA-256, and the lock
# itself is covered by the signed manifest.
LOCK = 'requirements.lock'
ALLOWED_SUFFIXES = ('.lock', '.py', '.html', '.js', '.css', '.txt', '.json', '.svg', '.png')


class PackageError(ValueError):
    """Package refused; the message is safe to show to the administrator."""


def requirements_hash(data):
    """Hash of requirements.txt, independent of CRLF/LF checkouts."""
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def version_tuple(value):
    m = VERSION_RE.fullmatch(str(value or ''))
    if not m:
        raise PackageError('invalid version')
    return tuple(int(x) for x in m.groups())


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


# ---- keys ----

def key_id(public_raw):
    return hashlib.sha256(public_raw).hexdigest()[:16]


def generate_key():
    """Returns (private_text, public_text, key_id)."""
    priv = Ed25519PrivateKey.generate()
    seed = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    kid = key_id(pub)
    return (f'{KEY_HEADER} {kid}\n{base64.b64encode(seed).decode()}\n',
            f'# ExpiryLens update signing key {kid}\n{PUB_HEADER} {base64.b64encode(pub).decode()}\n', kid)


def parse_private(text):
    fields = text.split()
    if len(fields) < 3 or fields[0] != KEY_HEADER:
        raise PackageError('not an ExpiryLens update private key')
    try:
        seed = base64.b64decode(fields[2], validate=True)
    except ValueError as exc:
        raise PackageError('bad private key') from exc
    if len(seed) != 32:
        raise PackageError('bad private key')
    return Ed25519PrivateKey.from_private_bytes(seed)


def parse_public(text):
    """Every trusted key in text; comment lines start with #."""
    keys = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        fields = line.split()
        if len(fields) != 2 or fields[0] != PUB_HEADER:
            raise PackageError('bad public key line')
        try:
            raw = base64.b64decode(fields[1], validate=True)
        except ValueError as exc:
            raise PackageError('bad public key') from exc
        if len(raw) != 32:
            raise PackageError('bad public key')
        keys.append(raw)
    if not keys:
        raise PackageError('no trusted update key configured')
    return keys


def load_trusted(path):
    try:
        return parse_public(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError as exc:
        raise PackageError('no trusted update key configured') from exc


def sign_bytes(priv, data):
    pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return json.dumps({'keyId': key_id(pub), 'sig': base64.b64encode(priv.sign(data)).decode()}).encode()


def verify_bytes(data, signature, keys):
    """Key id of the trusted key that signed data; PackageError otherwise."""
    try:
        sig = json.loads(signature)
        raw = base64.b64decode(sig['sig'], validate=True)
    except (ValueError, KeyError, TypeError) as exc:
        raise PackageError('signature is not valid for the trusted keys') from exc
    for pub in keys:
        try:
            Ed25519PublicKey.from_public_bytes(pub).verify(raw, data)
            return key_id(pub)
        except InvalidSignature:
            continue
    raise PackageError('signature is not valid for the trusted keys')


# ---- packing (release machine / CI) ----

def pack(source_dir, out, version, requirements_sha256, priv, notes='', python=None):
    version_tuple(version)
    files = []
    for entry in sorted(Path(source_dir).iterdir()):
        if entry.name in (MANIFEST, SIGNATURE):
            raise PackageError('unexpected file name ' + entry.name)
        if not entry.is_file() or entry.is_symlink() or not FILE_RE.fullmatch(entry.name) or not entry.name.endswith(ALLOWED_SUFFIXES):
            raise PackageError('unexpected entry ' + entry.name)
        data = entry.read_bytes()
        files.append({'path': entry.name, 'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)})
    if python is None:
        import sys
        python = '%d.%d' % sys.version_info[:2]
    manifest = {'name': NAME, 'version': version, 'requirements_sha256': requirements_sha256, 'python': python,
                'created': int(time.time()), 'notes': notes[:2000], 'files': files}
    body = json.dumps(manifest, indent=2, sort_keys=True).encode()
    tmp = Path(str(out) + '.tmp')
    try:
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, body)
            z.writestr(SIGNATURE, sign_bytes(priv, body))
            for f in files:
                z.write(Path(source_dir) / f['path'], f['path'])
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return manifest


# ---- verification (server) ----

def _read(z, info, limit):
    if info.file_size > limit:
        raise PackageError(info.filename + ' too large')
    with z.open(info) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise PackageError(info.filename + ' too large')
    return data


def open_package(path, keys):
    """Verify a package file completely.

    Returns (manifest, key_id, {name: bytes}, manifest_bytes, signature_bytes):
    callers write exactly the bytes that were verified.

    Refuses: oversize archives, too many entries, directories, links or special
    files, names outside the flat allow-list, duplicates, files missing from
    or not listed in the signed manifest, and any checksum mismatch.
    """
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_PACKAGE:
        raise PackageError('package too large or not a regular file')
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise PackageError('not a valid zip package') from exc
    with z:
        infos = z.infolist()
        if len(infos) > MAX_FILES + 2:
            raise PackageError('too many files in package')
        entries = {}
        for info in infos:
            mode = (info.external_attr >> 16) & 0o170000
            if info.is_dir() or mode not in (0, stat.S_IFREG) or info.filename in entries:
                raise PackageError('bad entry in package')
            if info.filename not in (MANIFEST, SIGNATURE) and not (FILE_RE.fullmatch(info.filename) and info.filename.endswith(ALLOWED_SUFFIXES)):
                raise PackageError('bad entry in package')
            entries[info.filename] = info
        if MANIFEST not in entries or SIGNATURE not in entries:
            raise PackageError('package is not signed')
        body = _read(z, entries[MANIFEST], 1 << 20)
        signature = _read(z, entries[SIGNATURE], 4096)
        kid = verify_bytes(body, signature, keys)
        try:
            manifest = json.loads(body)
        except ValueError as exc:
            raise PackageError('manifest is not valid JSON') from exc
        if not isinstance(manifest, dict) or manifest.get('name') != NAME or not isinstance(manifest.get('files'), list):
            raise PackageError('not an ExpiryLens server package')
        version_tuple(manifest.get('version'))
        if not re.fullmatch(r'[0-9a-f]{64}', str(manifest.get('requirements_sha256', ''))):
            raise PackageError('manifest without requirements hash')
        if not re.fullmatch(r'3\.\d{1,2}', str(manifest.get('python', ''))):
            raise PackageError('manifest without Python version')
        files, total = {}, 0
        listed = {MANIFEST, SIGNATURE}
        for entry in manifest['files']:
            name = entry.get('path') if isinstance(entry, dict) else None
            if name in listed or name not in entries:
                raise PackageError('manifest entry missing or duplicated')
            listed.add(name)
            data = _read(z, entries[name], MAX_FILE)
            total += len(data)
            if total > MAX_TOTAL:
                raise PackageError('package too large once extracted')
            if len(data) != entry.get('size') or hashlib.sha256(data).hexdigest() != entry.get('sha256'):
                raise PackageError('checksum mismatch for ' + name)
            files[name] = data
        if set(entries) != listed:
            raise PackageError('file not listed in the manifest')
        if requirements_hash(files.get(LOCK, b'')) != manifest['requirements_sha256']:
            raise PackageError('requirements.lock does not match the manifest')
        for required in ('app.py', 'version.py', 'launcher.py'):
            if required not in files:
                raise PackageError('package incomplete: ' + required)
        return manifest, kid, files, body, signature


def write_tree(files, manifest, signature, dest):
    """Write verified files into a NEW directory (never over existing code)."""
    dest = Path(dest)
    dest.mkdir(mode=0o750)
    for name, data in files.items():
        with open(dest / name, 'xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    (dest / MANIFEST).write_bytes(manifest)
    (dest / SIGNATURE).write_bytes(signature)


def verify_tree(folder, keys):
    """Check an installed version against its own signed manifest."""
    folder = Path(folder)
    body = (folder / MANIFEST).read_bytes()
    kid = verify_bytes(body, (folder / SIGNATURE).read_bytes(), keys)
    manifest = json.loads(body)
    if manifest.get('name') != NAME:
        raise PackageError('not an ExpiryLens server package')
    for entry in manifest['files']:
        name = entry['path']
        if not FILE_RE.fullmatch(name) or sha256_file(folder / name) != entry['sha256']:
            raise PackageError('installed file changed: ' + name)
    return manifest, kid
