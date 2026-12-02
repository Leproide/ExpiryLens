# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
"""deploy.py: signed release manifests, image pinning, rollback, .env preservation."""
import json
import os
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import package

IMAGE_REF = 'ghcr.io/leproide/expirylens@sha256:' + '1' * 64


def release(deploy, priv, tag='v0.8.0', **change):
    api = json.dumps({'tag_name': tag, 'draft': False, 'prerelease': False, 'assets': []}).encode()
    manifest = {'name': 'expirylens', 'version': tag[1:], 'image': IMAGE_REF,
                'deploy': {'file': 'deploy.py', 'sha256': '2' * 64, 'size': 1}}
    manifest.update(change)
    body = json.dumps(manifest).encode()
    return [api, body, package.sign_bytes(priv, body)]


@pytest.fixture
def root(tmp_path, keypair):
    (tmp_path / '.expirylens').mkdir()
    (tmp_path / '.expirylens' / 'update.pub').write_text(keypair[2].read_text())
    return tmp_path


def test_signed_release(deploy, keypair, root):
    with patch.object(deploy, 'fetch', side_effect=release(deploy, keypair[0])):
        manifest = deploy.latest(root)
    assert manifest['image'] == IMAGE_REF and manifest['key_id'] == keypair[3]


def test_foreign_signature_refused(deploy, keypair, root):
    other = package.parse_private(package.generate_key()[0])
    with patch.object(deploy, 'fetch', side_effect=release(deploy, other)):
        with pytest.raises(ValueError):
            deploy.latest(root)


def test_manifest_must_match_tag_and_image(deploy, keypair, root):
    for change in ({'version': '0.7.9'}, {'image': 'ghcr.io/evil/expirylens@sha256:' + '1' * 64}, {'name': 'other'}):
        with patch.object(deploy, 'fetch', side_effect=release(deploy, keypair[0], **change)):
            with pytest.raises(ValueError):
                deploy.latest(root)


def test_prerelease_refused(deploy, keypair, root):
    api = json.dumps({'tag_name': 'v0.8.0', 'draft': False, 'prerelease': True}).encode()
    with patch.object(deploy, 'fetch', return_value=api):
        with pytest.raises(ValueError):
            deploy.latest(root)


def test_preserve_environment(deploy, tmp_path):
    env = tmp_path / '.env'
    env.write_bytes(b"# original\r\nX='a$b'\r\n")
    original = env.read_bytes()
    deploy.configure(tmp_path)
    assert env.read_bytes() == original


def test_healthy_release_skips_pull(deploy, root):
    replies = [SimpleNamespace(stdout=v, returncode=0) for v in ['container', 'old-image', 'v0.8.0', 'healthy']]
    with patch('subprocess.run', side_effect=replies) as run:
        assert deploy.deploy(root, 'v0.8.0', 'new-image') is False
        assert run.call_count == 4


def test_failed_health_restores_previous_image(deploy, root):
    launches = []

    def docker(cmd, **opts):
        cmd = tuple(cmd)
        if 'ps' in cmd:
            output = 'container'
        elif cmd[1] == 'inspect':
            output = 'old-image'
        elif cmd[1:3] == ('image', 'inspect'):
            output = 'v0.7.0' if cmd[-1] == 'old-image' else 'v0.8.0'
        else:
            output = ''
        if 'up' in cmd:
            launches.append(opts['env']['EXPIRYLENS_IMAGE'])
            if len(launches) == 1:
                raise subprocess.CalledProcessError(1, cmd)
        return SimpleNamespace(stdout=output, returncode=0)
    with patch('subprocess.run', side_effect=docker), pytest.raises(subprocess.CalledProcessError):
        deploy.deploy(root, 'v0.8.0', 'new-image')
    assert launches == ['new-image', 'expirylens-rollback:local']
    assert (root / 'data').is_dir() and (root / 'app').is_dir()
    compose = (root / '.expirylens' / 'compose.yaml').read_text()
    assert './data:/data' in compose and './app:/app' in compose and 'read_only: true' in compose
    assert 'subnet: ${EXPIRYLENS_SUBNET:-10.213.71.0/24}' in compose


def test_updater_self_update_checks_hash(deploy, root):
    body = b'# new deploy.py\n'
    import hashlib
    rel = {'deploy': {'sha256': hashlib.sha256(body).hexdigest()}, 'base': 'https://x/', 'tag': 'v0.8.1'}
    (root / '.expirylens' / 'deploy.py').write_text('# old\n')
    with patch.object(deploy, 'fetch', return_value=body):
        deploy.install_updater(root, rel)
    assert (root / '.expirylens' / 'deploy.py').read_bytes() == body
    assert (root / '.expirylens' / 'deploy.py.prev').read_text() == '# old\n'
    rel['deploy']['sha256'] = '0' * 64
    with patch.object(deploy, 'fetch', return_value=b'# tampered\n'), pytest.raises(ValueError):
        deploy.install_updater(root, rel)
    assert (root / '.expirylens' / 'deploy.py').read_bytes() == body


def test_legacy_cron_line_removed_and_nothing_scheduled(deploy, root):
    import hashlib
    mark = '# ExpiryLens-' + hashlib.sha256(str(root).encode()).hexdigest()[:10]
    calls = []

    def run(cmd, **opts):
        calls.append((cmd, opts.get('input')))
        if cmd == ['crontab', '-l']:
            return SimpleNamespace(returncode=0, stdout='0 1 * * * backup\n17 */6 * * * python deploy.py update ' + mark + '\n', stderr='')
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    with patch('subprocess.run', side_effect=run), patch.object(deploy.os, 'name', 'posix'):
        deploy.remove_legacy_schedule(root)
    assert calls[-1] == (['crontab', '-'], '0 1 * * * backup\n')
    source = (deploy.__file__ and open(deploy.__file__).read())
    assert 'schtasks", "/Create' not in source and '--auto-update' not in source


# Shape of https://static.openfoodfacts.org/data/taxonomies/countries.json (excerpt)
TAXONOMY = json.dumps({
    'en:italy': {'name': {'en': 'Italy', 'it': 'Italia'}, 'country_code_2': {'en': 'IT'}, 'country_code_3': {'en': 'ITA'}},
    'en:switzerland': {'name': {'en': 'Switzerland'}, 'country_code_2': {'en': 'CH'}},
    'en:united-states': {'name': {'en': 'United States'}, 'country_code_2': {'en': 'US'}},
    'en:republika-srpska': {'name': {'en': 'Republika Srpska'}, 'language_codes': {'en': 'sr'}},
    'bad key': {'country_code_2': {'en': 'XX'}},
}).encode()


@pytest.mark.parametrize('answers,expected', [
    (['', ], 'en:italy'),                              # default from the system region (it_IT)
    (['US'], 'en:united-states'),
    (['it,CH; it'], 'en:italy,en:switzerland'),        # case, separators and duplicates
    (['en:switzerland'], 'en:switzerland'),            # a tag of the taxonomy is accepted as is
    (['ZZ', 'xx', 'CH'], 'en:switzerland'),            # unknown codes: asked again
])
def test_ask_countries(deploy, monkeypatch, capsys, answers, expected):
    monkeypatch.setattr(deploy, 'fetch', lambda url, limit=0: TAXONOMY)
    monkeypatch.setenv('LANG', 'it_IT.UTF-8')
    replies = iter(answers)
    monkeypatch.setattr('builtins.input', lambda prompt='': next(replies))
    assert deploy.ask_countries() == expected


def test_ask_countries_gives_up_and_windows_region(deploy, monkeypatch):
    monkeypatch.setattr(deploy, 'fetch', lambda url, limit=0: TAXONOMY)
    monkeypatch.setattr('builtins.input', lambda prompt='': 'XX')
    with pytest.raises(ValueError):
        deploy.ask_countries()
    for key in ('LC_ALL', 'LC_CTYPE', 'LANG'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(deploy.locale, 'getlocale', lambda: ('Italian_Switzerland', '1252'))
    codes, names = deploy.country_tags()
    assert codes == {'IT': 'en:italy', 'CH': 'en:switzerland', 'US': 'en:united-states'}
    assert deploy.region_hint(codes, names) == 'CH'


def test_ask_countries_offline(deploy, monkeypatch):
    def down(url, limit=0):
        raise OSError('no network')
    monkeypatch.setattr(deploy, 'fetch', down)
    monkeypatch.setattr('builtins.input', lambda prompt='': '')
    assert deploy.ask_countries() == 'en:italy'
    monkeypatch.setattr('builtins.input', lambda prompt='': 'en:italy, EN:France')
    assert deploy.ask_countries() == 'en:italy,en:france'
    monkeypatch.setattr('builtins.input', lambda prompt='': 'italy')
    with pytest.raises(ValueError):
        deploy.ask_countries()


def test_configure_writes_env(deploy, tmp_path, monkeypatch):
    """Interactive install: answers end up quoted in a new .env (never overwritten)."""
    answers = iter(['65088', 'http://192.168.1.100:65088', 'admin', 'it', 'it, ch'])
    monkeypatch.setattr('builtins.input', lambda prompt='': next(answers))
    monkeypatch.setattr(deploy, 'fetch', lambda url, limit=0: TAXONOMY)
    monkeypatch.setattr(deploy.getpass, 'getpass', lambda prompt='': 'pa$s"wo\\rd!1234')
    deploy.configure(tmp_path)
    env = (tmp_path / '.env').read_text(encoding='utf-8')
    assert 'ADMIN_PASSWORD="pa$$s\\"wo\\\\rd!1234"\n' in env
    assert 'PUBLIC_URL="http://192.168.1.100:65088"' in env and 'APP_LANG="it"' in env
    assert 'CATALOG_COUNTRIES="en:italy,en:switzerland"' in env
    if os.name != 'nt':
        assert (tmp_path / '.env').stat().st_mode & 0o777 == 0o600
    deploy.configure(tmp_path)  # existing .env is reused, not rewritten
    assert (tmp_path / '.env').read_text(encoding='utf-8') == env


@pytest.mark.parametrize('status,interactive,setup_rc,expected,setup_called', [
    (0, True, 0, True, False),     # already configured: nothing to do
    (1, False, 0, False, False),   # not configured, no terminal: print the command
    (1, True, 0, True, True),      # not configured, terminal: register it now
    (1, True, 1, False, True),     # cancelled / wrong codes: print the command
    (127, True, 0, False, False),  # container or adminctl.py missing: print the command
])
def test_ensure_totp(deploy, tmp_path, capsys, status, interactive, setup_rc, expected, setup_called):
    calls = []
    def run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=status if cmd[-1] == 'status' else setup_rc, stdout='')
    with patch.object(deploy.subprocess, 'run', run):
        assert deploy.ensure_totp(tmp_path, 'image@sha256:' + '0' * 64, interactive=interactive) is expected
    assert calls[0][-6:] == ['-T', 'expirylens', 'python', '/opt/expirylens/bundle/adminctl.py', 'totp', 'status']
    setup = [c for c in calls if c[-1] == 'setup']
    assert bool(setup) is setup_called
    if setup:
        assert '-T' not in setup[0] and setup[0][-5:] == ['expirylens', 'python', '/opt/expirylens/bundle/adminctl.py', 'totp', 'setup']
    out = capsys.readouterr().out
    assert ('adminctl.py totp setup' in out) is (not expected)
