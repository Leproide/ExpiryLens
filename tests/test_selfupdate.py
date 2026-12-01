# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
"""Web code updates and launcher decisions, on temporary folders (no Docker)."""
import json
import shutil
import time
from pathlib import Path

import pytest

import launcher
import package
from test_package import ROOT, REQ, build, source


@pytest.fixture
def env(tmp_path, keypair, monkeypatch):
    priv, keys, pubfile, kid = keypair
    bundle = source(tmp_path, '0.8.0')
    root = tmp_path / 'app'
    root.mkdir()
    monkeypatch.setattr(launcher, 'APP_ROOT', root)
    monkeypatch.setattr(launcher, 'BUNDLE', bundle)
    monkeypatch.setattr(launcher, 'TRUSTED', pubfile)
    monkeypatch.setattr(launcher, 'REQUIREMENTS', ROOT / 'server' / 'requirements.lock')
    monkeypatch.setenv('EXPIRYLENS_APP_ROOT', str(root))
    monkeypatch.setenv('EXPIRYLENS_CODE_DIR', str(bundle))
    monkeypatch.setenv('UPDATE_CHECK_HOURS', '0')
    import selfupdate
    monkeypatch.setattr(selfupdate, 'VERSION', '0.8.0')
    return selfupdate.WebUpdater(), priv, keys, root, tmp_path


def test_stage_install_start_confirm(env):
    up, priv, keys, root, tmp = env
    assert launcher.choose(keys=keys) == launcher.BUNDLE
    staged = up.upload(build(tmp, priv, '0.8.1'))
    assert staged['version'] == '0.8.1' and 'self-test OK' in '\n'.join(up.log)
    with pytest.raises(package.PackageError):          # not what the admin confirmed
        up.install('0.8.1', '0' * 64)
    up.install('0.8.1', staged['sha256'])
    state = launcher.load_state(root)
    assert state['current'] == staged['name'] and state['previous'] == 'bundle' and state['pending']['attempts'] == 0
    folder = launcher.choose(keys=keys)
    assert folder.name == staged['name'] and launcher.load_state(root)['pending']['attempts'] == 1
    import selfupdate
    selfupdate.VERSION = '0.8.1'
    up.confirm_start()
    assert launcher.load_state(root)['pending'] is None


def test_unconfirmed_version_rolls_back(env):
    up, priv, keys, root, tmp = env
    staged = up.upload(build(tmp, priv, '0.8.1'))
    up.install('0.8.1', staged['sha256'])
    for _ in range(launcher.MAX_ATTEMPTS):
        assert launcher.choose(keys=keys).name == staged['name']
    assert launcher.choose(keys=keys) == launcher.BUNDLE
    state = launcher.load_state(root)
    assert state['failed'] == staged['name'] and state['last_result']['result'] == 'rolled_back'
    assert not (root / 'versions' / staged['name']).exists()     # cleaned up


def test_tampered_installed_code_is_not_run(env):
    up, priv, keys, root, tmp = env
    staged = up.upload(build(tmp, priv, '0.8.1'))
    up.install('0.8.1', staged['sha256'])
    (root / 'versions' / staged['name'] / 'app.py').write_text('import os; os.system("evil")')
    assert launcher.choose(keys=keys) == launcher.BUNDLE
    assert launcher.load_state(root)['last_result']['result'] == 'refused'


def test_refuses_old_version_and_other_python(env, monkeypatch):
    up, priv, keys, root, tmp = env
    other = tmp / 'other'
    other.mkdir()
    with pytest.raises(package.PackageError, match='not newer'):
        up.upload(build(other, priv, '0.8.0'))
    src = source(tmp, '0.9.0')
    pkg = tmp / 'py.zip'
    package.pack(src, pkg, '0.9.0', REQ, priv, python='3.99')
    with pytest.raises(package.PackageError, match='Python 3.99'):
        up.upload(pkg)
    assert not list((root / 'versions').glob('v*'))


def test_new_requirements_are_installed_per_version(env, monkeypatch):
    up, priv, keys, root, tmp = env
    monkeypatch.setattr(launcher, 'image_requirements', lambda: 'f' * 64)   # image has other packages
    calls = []

    def fake_pip(cmd, **opts):
        calls.append(cmd)
        target = Path(cmd[cmd.index('--target') + 1])
        target.mkdir()
        from types import SimpleNamespace
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    import selfupdate
    real_run = selfupdate.subprocess.run
    monkeypatch.setattr(selfupdate.subprocess, 'run', lambda cmd, **o: fake_pip(cmd, **o) if 'pip' in cmd else real_run(cmd, **o))
    staged = up.upload(build(tmp, priv, '0.8.1'))
    cmd = calls[0]
    assert '--require-hashes' in cmd and '--only-binary=:all:' in cmd and '--no-deps' in cmd
    folder = root / 'versions' / staged['name']
    assert launcher.deps_ready(folder, REQ)
    up.install('0.8.1', staged['sha256'])
    assert launcher.choose(keys=keys).name == staged['name']
    (folder / launcher.DEPS / launcher.DEPS_MARK).unlink()                  # packages missing -> refused
    assert launcher.choose(keys=keys) == launcher.BUNDLE


def test_failed_selftest_leaves_nothing(env):
    up, priv, keys, root, tmp = env
    src = source(tmp, '0.8.2')
    (src / 'app.py').write_text('raise SystemExit(3)\n')
    pkg = tmp / 'broken.zip'
    package.pack(src, pkg, '0.8.2', REQ, priv)
    with pytest.raises(package.PackageError, match='self-test'):
        up.upload(pkg)
    assert not [p for p in (root / 'versions').iterdir() if p.name.startswith('v0.8.2')]
    assert launcher.load_state(root).get('staged') is None


def test_newer_image_wins_and_rollback(env):
    up, priv, keys, root, tmp = env
    staged = up.upload(build(tmp, priv, '0.8.1'))
    up.install('0.8.1', staged['sha256'])
    launcher.choose(keys=keys)
    launcher.BUNDLE.joinpath('version.py').write_text('VERSION = "0.9.0"\n')
    assert launcher.choose(keys=keys) == launcher.BUNDLE
    state = launcher.load_state(root)
    assert state['current'] == 'bundle' and state['previous'] == staged['name']
    up.rollback()
    assert launcher.load_state(root)['current'] == staged['name']


def test_disabled_without_launcher(monkeypatch, tmp_path):
    monkeypatch.delenv('EXPIRYLENS_CODE_DIR', raising=False)
    import selfupdate
    assert not selfupdate.WebUpdater().enabled


def test_rolled_back_version_is_not_auto_installed(env):
    up, priv, keys, root, tmp = env
    staged = up.upload(build(tmp, priv, '0.8.1'))
    up.install('0.8.1', staged['sha256'])
    for _ in range(launcher.MAX_ATTEMPTS + 1):
        launcher.choose(keys=keys)
    assert launcher.load_state(root)['failed_version'] == '0.8.1'


def test_cleanup_removes_stale_leftovers(env):
    import os
    up, priv, keys, root, tmp = env
    (root / 'work').mkdir()
    old, fresh = root / 'work' / 'upload-abc.zip', root / 'work' / 'download-def.zip'
    old.write_bytes(b'x'); fresh.write_bytes(b'y')
    os.utime(old, (time.time() - 7200, time.time() - 7200))
    launcher.cleanup({}, root)
    assert not old.exists() and fresh.exists()
