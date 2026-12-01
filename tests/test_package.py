# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
"""Signed server packages: everything that is not exactly what was signed is refused."""
import json
import re
import shutil
import zipfile
from pathlib import Path

import pytest

import package

ROOT = Path(__file__).resolve().parents[1]
REQ = package.requirements_hash((ROOT / 'server' / 'requirements.lock').read_bytes())


def source(tmp_path, version='0.8.0'):
    folder = tmp_path / ('src-' + version)
    folder.mkdir()
    for name in package.RUNTIME_FILES:
        shutil.copyfile(ROOT / 'server' / name, folder / name)
    (folder / 'version.py').write_text(f'VERSION = "{version}"\n')
    return folder


def build(tmp_path, priv, version='0.8.0'):
    out = tmp_path / f'expirylens-server-{version}.zip'
    package.pack(source(tmp_path, version), out, version, REQ, priv)
    return out


def rewrite(src, dst, change):
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w') as zout:
        for info in zin.infolist():
            data = change(info, zin.read(info))
            if data is not None:
                zout.writestr(info, data)


def test_roundtrip(tmp_path, keypair):
    priv, keys, _, kid = keypair
    manifest, signer, files, body, sig = package.open_package(build(tmp_path, priv), keys)
    assert manifest['version'] == '0.8.0' and signer == kid and set(files) == set(package.RUNTIME_FILES)
    package.write_tree(files, body, sig, tmp_path / 'tree')
    assert package.verify_tree(tmp_path / 'tree', keys)[0]['version'] == '0.8.0'
    (tmp_path / 'tree' / 'app.py').write_text('evil = True')
    with pytest.raises(package.PackageError):
        package.verify_tree(tmp_path / 'tree', keys)


def test_wrong_key_and_unsigned(tmp_path, keypair):
    priv, keys, _, _ = keypair
    pkg = build(tmp_path, priv)
    _, other, _ = package.generate_key()
    with pytest.raises(package.PackageError):
        package.open_package(pkg, package.parse_public(other))
    bad = tmp_path / 'unsigned.zip'
    rewrite(pkg, bad, lambda i, d: None if i.filename == package.SIGNATURE else d)
    with pytest.raises(package.PackageError, match='not signed'):
        package.open_package(bad, keys)


@pytest.mark.parametrize('case', ['tampered', 'extra', 'traversal', 'symlink', 'missing'])
def test_tampering_refused(tmp_path, keypair, case):
    priv, keys, _, _ = keypair
    pkg = build(tmp_path, priv)
    bad = tmp_path / 'bad.zip'
    if case == 'tampered':
        rewrite(pkg, bad, lambda i, d: b'print(1)' if i.filename == 'app.py' else d)
    elif case == 'missing':
        rewrite(pkg, bad, lambda i, d: None if i.filename == 'i18n.py' else d)
    else:
        shutil.copyfile(pkg, bad)
        with zipfile.ZipFile(bad, 'a') as z:
            if case == 'extra':
                z.writestr('extra.py', 'x = 1')
            elif case == 'traversal':
                z.writestr('../evil.py', 'x = 1')
            else:
                info = zipfile.ZipInfo('link.py')
                info.external_attr = (0o120777 << 16)
                z.writestr(info, 'app.py')
    with pytest.raises(package.PackageError):
        package.open_package(bad, keys)


def test_dockerfile_bundles_the_runtime_files():
    text = (ROOT / 'server' / 'Dockerfile').read_text()
    copy = re.search(r'COPY (app\.py.*?) /opt/expirylens/bundle/', text, re.S).group(1)
    assert set(copy.replace('\\', ' ').split()) == set(package.RUNTIME_FILES)


def test_deploy_embeds_the_committed_release_key(deploy):
    committed = (ROOT / 'server' / 'update.pub').read_text()
    assert deploy.TRUSTED_PUB in committed.splitlines()


def test_lock_matches_requirements():
    """Every pin of requirements.txt is in the hash-pinned lock (regenerate it after a change)."""
    lock = (ROOT / 'server' / 'requirements.lock').read_text().lower()
    for line in (ROOT / 'server' / 'requirements.txt').read_text().splitlines():
        line = line.split('#')[0].strip().lower()
        if '==' in line:
            name, ver = line.split('==')
            assert f"{name.split('[')[0]}=={ver}" in lock, line
    assert '--hash=sha256:' in lock
