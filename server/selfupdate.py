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
"""Web updates of the server code (pattern of the Autotask dashboard remaster).

The administrator either uploads a release package or lets the server fetch
the latest one from the configured GitHub repository. Either way the package
must be signed by a key baked into the image. A verified package is written to
a new folder of the ./app volume and self-tested in a separate process; it is
installed only when the administrator confirms (password again) the exact
version and SHA-256 shown in the console. The launcher then starts it and
rolls back automatically if it never confirms a start.
"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

import launcher
import package
from version import VERSION

READY_TTL = 30 * 60
SELFTEST_TIMEOUT = 90
PIP_TIMEOUT = 1200
DEFAULT_REPO = 'https://github.com/Leproide/ExpiryLens'


def repo_slug(url):
    """owner/repo from https://github.com/owner/repo, or None."""
    m = re.fullmatch(r'https://github\.com/([A-Za-z0-9._-]{1,100})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?', (url or '').strip())
    return f'{m.group(1)}/{m.group(2)}' if m else None


def fetch(url, limit, dest=None):
    """GET over HTTPS with a hard size limit (into memory or a file)."""
    req = Request(url, headers={'User-Agent': 'ExpiryLens/' + VERSION + ' updater', 'Accept': 'application/octet-stream, application/json'})
    with urlopen(req, timeout=60) as response:
        if not response.geturl().startswith('https://'):
            raise package.PackageError('download left HTTPS')
        if dest is None:
            data = response.read(limit + 1)
            if len(data) > limit:
                raise package.PackageError('response too large')
            return data
        done = 0
        with open(dest, 'xb') as out:
            while chunk := response.read(1 << 20):
                done += len(chunk)
                if done > limit:
                    raise package.PackageError('download too large')
                out.write(chunk)
        return done


class WebUpdater:
    def __init__(self, busy=lambda: False):
        self.root = Path(os.getenv('EXPIRYLENS_APP_ROOT', '/app'))
        self.code_dir = os.getenv('EXPIRYLENS_CODE_DIR', '')
        self.repo = os.getenv('UPDATE_REPO', DEFAULT_REPO).strip()
        self.slug = repo_slug(self.repo) if self.repo else None
        self.check_hours = max(0, int(os.getenv('UPDATE_CHECK_HOURS', '6') or 0))
        # Default: verified releases are installed by the server itself.
        self.auto_install = os.getenv('UPDATE_AUTO_INSTALL', 'true').lower() in ('1', 'true', 'yes')
        self.pip_index = os.getenv('UPDATE_PIP_INDEX_URL', '').strip()
        try:
            self.image_version = Path('/etc/expirylens/image-version').read_text(encoding='utf-8').strip()[:40]
        except OSError:
            self.image_version = None
        self.busy = busy  # e.g. a catalog import must not be interrupted
        self.lock = threading.Lock()
        self.state = 'idle'
        self.log = []
        self.latest = None
        self.error = None
        self.checked = None
        self.stop = threading.Event()
        self.thread = None
        self.reason = ''
        try:
            self.keys = package.load_trusted(launcher.TRUSTED)
            self.key_ids = [package.key_id(k) for k in self.keys]
        except package.PackageError as exc:
            self.keys, self.key_ids, self.reason = [], [], str(exc)
        if not self.code_dir:
            self.reason = self.reason or 'not started by the container launcher'

    # ---- helpers ----
    @property
    def enabled(self):
        return bool(self.keys) and bool(self.code_dir) and not self.reason

    def note(self, text):
        line = time.strftime('%H:%M:%S') + '  ' + text
        with self.lock:
            self.log = (self.log + [line])[-100:]

    def status(self):
        state = launcher.load_state(self.root) if self.enabled else {}
        staged = state.get('staged') if isinstance(state.get('staged'), dict) else None
        if staged and time.time() - staged.get('at', 0) > READY_TTL:
            staged = None
        with self.lock:
            return {'enabled': self.enabled, 'reason': self.reason, 'version': VERSION, 'state': self.state,
                    'log': list(self.log), 'staged': staged, 'latest': self.latest, 'error': self.error,
                    'checked': self.checked, 'repo': self.repo if self.slug else None, 'key_ids': self.key_ids,
                    'auto_install': self.auto_install, 'image_version': self.image_version,
                    'current': state.get('current'),
                    'previous': state.get('previous'), 'last_result': state.get('last_result')}

    def _begin(self, state):
        with self.lock:
            if self.state in ('checking', 'staging', 'installing'):
                return False
            self.state, self.error, self.log = state, None, []
            return True

    def _end(self, error=None):
        with self.lock:
            self.state = 'failed' if error else 'idle'
            self.error = str(error)[:500] if error else None
        if error:
            self.note('ERROR: ' + str(error)[:300])

    def confirm_start(self):
        """Called once the server started: the pending version is good."""
        if not self.enabled:
            return
        with self.lock:
            state = launcher.load_state(self.root)
            pending = state.get('pending')
            if isinstance(pending, dict) and pending.get('name') == state.get('current'):
                state['pending'] = None
                state['last_result'] = {'result': 'installed', 'version': VERSION}
                launcher.save_state(state, self.root)

    # ---- staging ----
    def stage_file(self, path, source):
        """Verify a package file, unpack it into a new folder and self-test it."""
        manifest, kid, files, body, signature = package.open_package(path, self.keys)
        version = manifest['version']
        if package.version_tuple(version) <= package.version_tuple(VERSION):
            raise package.PackageError(f'version {version} is not newer than the running {VERSION}')
        if manifest['python'] != '%d.%d' % sys.version_info[:2]:
            raise package.PackageError(f"version {version} needs Python {manifest['python']}: update the container image with deploy.py")
        digest = package.sha256_file(path)
        self.note(f'package {version} verified (key {kid}, sha256 {digest[:16]}…)')
        name = f'v{version}-{secrets.token_hex(6)}'
        (self.root / 'versions').mkdir(exist_ok=True)
        folder = self.root / 'versions' / name
        package.write_tree(files, body, signature, folder)
        try:
            if manifest['requirements_sha256'] != launcher.image_requirements():
                self.install_deps(folder, manifest['requirements_sha256'])
            self.selftest(folder, version)
        except Exception:
            self._discard(folder)
            raise
        with self.lock:
            state = launcher.load_state(self.root)
            old = state.get('staged')
            state['staged'] = {'name': name, 'version': version, 'sha256': digest, 'key_id': kid,
                               'source': source, 'notes': str(manifest.get('notes', ''))[:2000], 'at': int(time.time())}
            launcher.save_state(state, self.root)
        if isinstance(old, dict) and old.get('name') != name:
            self._discard(self.root / 'versions' / str(old.get('name')))
        launcher.cleanup(launcher.load_state(self.root), self.root)
        self.note(f'version {version} ready to install')
        return state['staged']

    def _discard(self, folder):
        if launcher.NAME_RE.fullmatch(folder.name):
            shutil.rmtree(folder, ignore_errors=True)

    def install_deps(self, folder, requirements_sha256):
        """pip install the signed, hash-pinned lock into <version>/.deps (wheels only,
        no build scripts run, no cache). The marker is written last."""
        target = Path(folder) / launcher.DEPS
        self.note('installing Python packages (requirements.lock, hash-pinned)…')
        cmd = [sys.executable, '-m', 'pip', 'install', '--no-deps', '--require-hashes', '--only-binary=:all:',
               '--no-cache-dir', '--no-compile', '--disable-pip-version-check', '--no-input',
               '--target', str(target), '-r', str(Path(folder) / package.LOCK)]
        if self.pip_index:
            cmd[4:4] = ['--index-url', self.pip_index]
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, PIP_CONFIG_FILE=os.devnull, PYTHONPATH='')
            out = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=PIP_TIMEOUT)
        if out.returncode != 0:
            raise package.PackageError('package installation failed: ' + (out.stderr or out.stdout).strip()[-400:])
        (target / launcher.DEPS_MARK).write_text(requirements_sha256, encoding='utf-8')
        self.note('Python packages installed')

    def selftest(self, folder, version):
        deps = Path(folder) / launcher.DEPS
        with tempfile.TemporaryDirectory() as data:
            env = dict(os.environ, DATA_DIR=data, CATALOG_AUTO_UPDATE='false', UPDATE_CHECK_HOURS='0',
                       EXPIRYLENS_CODE_DIR='', PYTHONDONTWRITEBYTECODE='1',
                       PYTHONPATH=str(deps) if (deps / launcher.DEPS_MARK).is_file() else '')
            code = ('import sys; sys.path.insert(0, "."); import app, version; '
                    'print("SELFTEST OK " + version.VERSION)')
            out = subprocess.run([sys.executable, '-c', code], cwd=folder, env=env, capture_output=True,
                                 text=True, timeout=SELFTEST_TIMEOUT)
        if out.returncode != 0 or f'SELFTEST OK {version}' not in out.stdout:
            raise package.PackageError('self-test failed: ' + (out.stderr or out.stdout).strip()[-400:])
        self.note('self-test OK')

    def upload(self, stream_path):
        if not self.enabled:
            raise package.PackageError(self.reason or 'web updates disabled')
        if not self._begin('staging'):
            raise package.PackageError('another update operation is running')
        try:
            staged = self.stage_file(stream_path, 'upload')
            self._end()
            return staged
        except Exception as exc:
            self._end(exc)
            raise

    # ---- GitHub ----
    def check(self, download=True):
        """Read the signed release manifest of the latest GitHub release."""
        if not self.enabled or not self.slug:
            raise package.PackageError(self.reason or 'no update repository configured')
        if not self._begin('checking'):
            raise package.PackageError('another update operation is running')
        try:
            api = json.loads(fetch(f'https://api.github.com/repos/{self.slug}/releases/latest', 1 << 20))
            tag = str(api.get('tag_name', ''))
            if api.get('draft') or api.get('prerelease') or not tag.startswith('v'):
                raise package.PackageError('latest release is not a stable version')
            package.version_tuple(tag[1:])
            base = f'https://github.com/{self.slug}/releases/download/{tag}/'
            body = fetch(base + 'release.json', 64 << 10)
            kid = package.verify_bytes(body, fetch(base + 'release.json.sig', 4096), self.keys)
            release = json.loads(body)
            server = release.get('server') or {}
            if release.get('name') != 'expirylens' or release.get('version') != tag[1:]:
                raise package.PackageError('release manifest does not match the release tag')
            if not re.fullmatch(r'expirylens-server-[0-9.]+\.zip', str(server.get('file', ''))) or \
                    not re.fullmatch(r'[0-9a-f]{64}', str(server.get('sha256', ''))):
                raise package.PackageError('release manifest without server package')
            version = release['version']
            with self.lock:
                image = (self.image_version or '').lstrip('v').split('-')[0]
                try:
                    image_older = package.version_tuple(image) < package.version_tuple(version)
                except package.PackageError:
                    image_older = False
                # Informational: a newer base image (Python/OS patches) is applied
                # only by the administrator with deploy.py; the code updates here.
                self.latest = {'version': version, 'key_id': kid, 'image_update': image_older}
                self.checked = int(time.time())
            self.note(f'latest release {version} (signed by {kid})')
            if package.version_tuple(version) <= package.version_tuple(VERSION) or not download:
                self._end()
                return self.status()
            staged = launcher.load_state(self.root).get('staged') or {}
            if staged.get('version') == version and staged.get('sha256') == server['sha256'] and \
                    time.time() - staged.get('at', 0) <= READY_TTL:
                self._end()
                return self.status()
            work = self.root / 'work'
            work.mkdir(exist_ok=True)
            tmp = work / ('download-' + secrets.token_hex(6) + '.zip')
            try:
                fetch(base + server['file'], package.MAX_PACKAGE, tmp)
                if package.sha256_file(tmp) != server['sha256']:
                    raise package.PackageError('downloaded package does not match the signed release')
                with self.lock:
                    self.state = 'staging'
                self.stage_file(tmp, 'github')
            finally:
                tmp.unlink(missing_ok=True)
            self._end()
            return self.status()
        except Exception as exc:
            with self.lock:
                self.checked = int(time.time())
            self._end(exc)
            raise

    # ---- install / rollback ----
    def install(self, version, sha256):
        """Install exactly the staged package the administrator confirmed."""
        if not self.enabled:
            raise package.PackageError(self.reason or 'web updates disabled')
        if self.busy():
            raise package.PackageError('a catalog import is running: try again when it ends')
        if not self._begin('installing'):
            raise package.PackageError('another update operation is running')
        try:
            with self.lock:
                state = launcher.load_state(self.root)
                staged = state.get('staged')
                if not isinstance(staged, dict) or staged.get('version') != version or \
                        staged.get('sha256') != sha256 or time.time() - staged.get('at', 0) > READY_TTL:
                    raise package.PackageError('no matching package ready: check or upload it again')
                # Re-verify right before switching (files may have changed since staging).
                launcher.check_version(staged['name'], self.keys, self.root)
                state['previous'] = state.get('current') or launcher.BUNDLED
                state['current'] = staged['name']
                state['pending'] = {'name': staged['name'], 'attempts': 0}
                state['staged'] = None
                state['last_result'] = {'result': 'installing', 'version': version}
                launcher.save_state(state, self.root)
            self.note(f'version {version} installed: restarting')
            self._end()
            return True
        except Exception as exc:
            self._end(exc)
            raise

    def rollback(self):
        if not self.enabled:
            raise package.PackageError(self.reason or 'web updates disabled')
        if self.busy():
            raise package.PackageError('a catalog import is running: try again when it ends')
        with self.lock:
            state = launcher.load_state(self.root)
            previous = state.get('previous')
            if not previous:
                raise package.PackageError('no previous version available')
            launcher.check_version(previous, self.keys, self.root)
            state['failed_version'] = launcher.version_of_name(state.get('current'))
            state['current'], state['previous'] = previous, state.get('current')
            state['pending'] = {'name': previous, 'attempts': 0}
            state['last_result'] = {'result': 'rollback', 'version': previous}
            launcher.save_state(state, self.root)
        self.note('previous version restored: restarting')
        return True

    @staticmethod
    def restart(delay=1.0):
        """Exit gracefully; Docker (restart: unless-stopped) starts the container again."""
        def later():
            time.sleep(delay)
            os.kill(os.getpid(), signal.SIGTERM)
        threading.Thread(target=later, daemon=True).start()

    # ---- periodic check ----
    def start(self):
        if not self.enabled or not self.slug or not self.check_hours:
            return
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()

    def run(self):
        if self.stop.wait(120):  # let the server settle after a start
            return
        while not self.stop.is_set():
            try:
                self.check(download=True)
                state = launcher.load_state(self.root)
                staged = state.get('staged')
                # A version that was rolled back is never installed again automatically.
                if self.auto_install and isinstance(staged, dict) and staged.get('version') != state.get('failed_version'):
                    self.install(staged['version'], staged['sha256'])
                    self.restart()
                    return
            except Exception:
                pass  # recorded in status/error
            self.stop.wait(self.check_hours * 3600)

