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
"""Container entry point: chooses the code version to run, then execs uvicorn.

The image bundles one version of the server (/opt/expirylens/bundle, read-only)
and the trusted update key. Versions installed from the web console live in
the ./app bind mount (/app/versions/<name>) and are recorded in
/app/active.json as {"current", "previous", "pending"}. Only file renames are
used to switch versions (reliable on Windows and Linux bind mounts).

Safety rules:
- a web-installed version runs only if its files still match its manifest
  signed by a trusted key, it targets this Python version and either uses the
  Python packages of the image or brings its own, installed from the signed
  hash-pinned requirements.lock into <version>/.deps;
- a version that was just installed is "pending": the server confirms it once
  started; after 3 starts without confirmation the launcher goes back to the
  previous version (or the bundled one);
- an image newer than the installed code wins (the code is bundled with it).
This launcher always runs from the image, never from the writable volume.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import package  # noqa: E402  (bundled next to this file)

APP_ROOT = Path(os.getenv('EXPIRYLENS_APP_ROOT', '/app'))
BUNDLE = Path(os.getenv('EXPIRYLENS_BUNDLE', str(HERE)))
TRUSTED = Path(os.getenv('EXPIRYLENS_TRUSTED_KEYS', '/etc/expirylens/update.pub'))
REQUIREMENTS = Path(os.getenv('EXPIRYLENS_REQUIREMENTS', '/opt/expirylens/requirements.lock'))
DEPS = '.deps'             # per-version Python packages (when they differ from the image)
DEPS_MARK = '.expirylens-deps'
NAME_RE = re.compile(r'v\d{1,4}\.\d{1,4}\.\d{1,4}-[0-9a-f]{12}')
MAX_ATTEMPTS = 3
BUNDLED = 'bundle'


def log(msg):
    print('[launcher] ' + msg, flush=True)


def read_version(folder):
    text = (Path(folder) / 'version.py').read_text(encoding='utf-8')
    m = re.search(r'^VERSION\s*=\s*"([0-9.]+)"\s*$', text, re.M)
    if not m:
        raise package.PackageError('version.py without VERSION')
    package.version_tuple(m.group(1))
    return m.group(1)


def image_requirements():
    return package.requirements_hash(REQUIREMENTS.read_bytes())


def load_state(root=None):
    root = Path(root or APP_ROOT)
    try:
        with open(root / 'active.json', 'rb') as f:
            raw = f.read(65537)
        state = json.loads(raw) if len(raw) <= 65536 else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log('active.json unreadable: using the bundled version')
        return {}
    return state if isinstance(state, dict) else {}


def save_state(state, root=None):
    root = Path(root or APP_ROOT)
    tmp = root / ('.active.json.' + os.urandom(4).hex())
    with open(tmp, 'x', encoding='utf-8') as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, root / 'active.json')


def valid_name(name):
    return name == BUNDLED or (isinstance(name, str) and NAME_RE.fullmatch(name) is not None)


def folder_of(name, root=None):
    return BUNDLE if name == BUNDLED else Path(root or APP_ROOT) / 'versions' / name


def check_version(name, keys, root=None):
    """Version string of an installed version, or PackageError."""
    if not valid_name(name):
        raise package.PackageError('invalid version name')
    folder = folder_of(name, root)
    if name == BUNDLED:
        return read_version(folder)
    manifest, _ = package.verify_tree(folder, keys)
    if manifest.get('python') != '%d.%d' % sys.version_info[:2]:
        raise package.PackageError('built for Python %s' % manifest.get('python'))
    if manifest.get('requirements_sha256') != image_requirements() and not deps_ready(folder, manifest['requirements_sha256']):
        raise package.PackageError('its Python packages are not installed')
    if read_version(folder) != manifest['version']:
        raise package.PackageError('version.py does not match the manifest')
    return manifest['version']


def version_of_name(name):
    """'v1.2.3-abcdef012345' -> '1.2.3' (None for the bundle or bad names)."""
    return name[1:].split('-')[0] if isinstance(name, str) and NAME_RE.fullmatch(name) else None


def deps_ready(folder, requirements_sha256):
    try:
        return (Path(folder) / DEPS / DEPS_MARK).read_text(encoding='utf-8').strip() == requirements_sha256
    except OSError:
        return False


def cleanup(state, root=None, now=None):
    """Remove versions nobody references (failed or superseded installs) and the
    leftovers of interrupted operations (downloads, uploads, state temp files)."""
    import time
    root = Path(root or APP_ROOT)
    now = now or time.time()
    stale = [(root / 'work', ('download-', 'upload-')), (root, ('.active.json.',))]
    for folder, prefixes in stale:
        try:
            for entry in folder.iterdir():
                # Older than an hour: never a file an operation is still writing.
                if entry.is_file() and entry.name.startswith(prefixes) and now - entry.stat().st_mtime > 3600:
                    entry.unlink(missing_ok=True)
        except OSError:
            pass
    versions = root / 'versions'
    keep = {state.get('current'), state.get('previous'), (state.get('pending') or {}).get('name'),
            (state.get('staged') or {}).get('name')}
    try:
        entries = list(versions.iterdir())
    except FileNotFoundError:
        return
    for entry in entries:
        if entry.name not in keep and (NAME_RE.fullmatch(entry.name) or entry.name.startswith('.staging-')):
            shutil.rmtree(entry, ignore_errors=True)


def choose(root=None, keys=None):
    """Decide the version to run and persist the decision. Returns its folder."""
    root = Path(root or APP_ROOT)
    bundle_version = read_version(BUNDLE)
    try:
        (root / 'versions').mkdir(parents=True, exist_ok=True)
        save_state(load_state(root), root)  # probe: is the volume writable?
    except OSError as exc:
        log(f'{root} not writable ({exc}): running the bundled version, web updates disabled')
        return BUNDLE
    state = load_state(root)
    if keys is None:
        try:
            keys = package.load_trusted(TRUSTED)
        except package.PackageError as exc:
            log(f'no trusted update key ({exc}): only the bundled version can run')
            keys = []
    pending = state.get('pending')
    if isinstance(pending, dict):
        attempts = int(pending.get('attempts', 0)) + 1
        if attempts > MAX_ATTEMPTS:
            log(f"version {pending.get('name')} never confirmed a start: rolling back")
            state['failed'] = pending.get('name')
            # Never re-install this version automatically (see selfupdate.run).
            state['failed_version'] = version_of_name(pending.get('name'))
            state['current'] = state.get('previous') or BUNDLED
            state['previous'] = None
            state['pending'] = None
            state['last_result'] = {'result': 'rolled_back', 'version': pending.get('name')}
        else:
            state['pending'] = {'name': pending.get('name'), 'attempts': attempts}
    current = state.get('current') or BUNDLED
    try:
        version = check_version(current, keys, root)
    except (OSError, ValueError) as exc:
        log(f'version {current!r} refused ({exc}): using the bundled version')
        state['last_result'] = {'result': 'refused', 'version': str(current)[:40], 'error': str(exc)[:300]}
        current, version, state['pending'] = BUNDLED, bundle_version, None
    if current != BUNDLED and package.version_tuple(bundle_version) > package.version_tuple(version):
        log(f'image brings {bundle_version}, newer than installed {version}: using the image version')
        state['previous'], current = current, BUNDLED
        state['pending'] = None
    state['current'] = current
    previous = state.get('previous')
    if previous and not valid_name(previous):
        state['previous'] = None
    save_state(state, root)
    cleanup(state, root)
    log(f'running {current} ({read_version(folder_of(current, root))})')
    return folder_of(current, root)


def main():
    # Temporary files on disk (catalog builds can be large): TMPDIR=/data/.tmp.
    tmp = os.environ.get('TMPDIR')
    if tmp:
        try:
            Path(tmp).mkdir(parents=True, exist_ok=True)
        except OSError:
            os.environ.pop('TMPDIR')
    folder = choose()
    os.environ['EXPIRYLENS_CODE_DIR'] = str(folder)
    if folder != BUNDLE and (folder / DEPS / DEPS_MARK).is_file():
        # Verified in choose(): this version brings its own packages.
        os.environ['PYTHONPATH'] = str(folder / DEPS)
    else:
        os.environ.pop('PYTHONPATH', None)
    os.chdir(folder)
    args = [sys.executable, '-m', 'uvicorn', 'app:app', '--app-dir', str(folder),
            '--host', '0.0.0.0', '--port', '8000', '--no-proxy-headers']  # TRUST_PROXY is handled by app.py
    os.execv(sys.executable, args)


if __name__ == '__main__':
    main()
