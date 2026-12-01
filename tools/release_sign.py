#!/usr/bin/env python3
# ExpiryLens - release signing tool
# Copyright (C) 2026 Leproide
# Author: https://github.com/Leproide
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. See the LICENSE file.
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Release machine / CI tool (needs the 'cryptography' package).

  release_sign.py keygen --dir DIR
  release_sign.py id --pub update.pub
  release_sign.py pack --key update.key --version X.Y.Z --out expirylens-server-X.Y.Z.zip [--notes FILE]
  release_sign.py manifest --key update.key --version X.Y.Z --image REF --server ZIP --apk APK
                           --apk-cert SHA256 --deploy deploy.py --out release.json
  release_sign.py verify --pub update.pub (--package ZIP | --manifest release.json)

The private key never leaves the release machine (GitHub secret in CI). The
signed manifest is verified twice: with 'cryptography' and with the
dependency-free verifier of deploy.py, so both implementations must agree.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import package  # noqa: E402


def load_deploy():
    spec = importlib.util.spec_from_file_location('deploy', ROOT / 'deploy.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    data = Path(path).read_bytes()
    return {'file': Path(path).name, 'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)}


def requirements_sha256():
    return package.requirements_hash((ROOT / 'server' / package.LOCK).read_bytes())


def image_python():
    """Python minor version of the image (FROM python:X.Y-... in server/Dockerfile)."""
    import re
    m = re.search(r'^FROM python:(3\.\d+)', (ROOT / 'server' / 'Dockerfile').read_text(encoding='utf-8'), re.M)
    if not m:
        sys.exit('cannot read the Python version from server/Dockerfile')
    return m.group(1)


def private_key(path):
    return package.parse_private(Path(path).read_text(encoding='utf-8'))


def cmd_keygen(a):
    folder = Path(a.dir)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    priv, pub, kid = package.generate_key()
    # Exclusive creation: an existing key is never overwritten.
    for name, text, mode in (('update.key', priv, 0o600), ('update.pub', pub, 0o644)):
        fd = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    print(f'key id {kid}\nprivate: {folder / "update.key"} (secret, keep an offline copy)\npublic:  {folder / "update.pub"}')


def cmd_id(a):
    for key in package.load_trusted(a.pub):
        print(package.key_id(key))


def cmd_pack(a):
    notes = Path(a.notes).read_text(encoding='utf-8') if a.notes else ''
    with tempfile.TemporaryDirectory() as tmp:
        for name in package.RUNTIME_FILES:
            shutil.copyfile(ROOT / 'server' / name, Path(tmp) / name)
        manifest = package.pack(tmp, a.out, a.version, requirements_sha256(), private_key(a.key), notes, image_python())
    version = (ROOT / 'server' / 'version.py').read_text(encoding='utf-8')
    if f'VERSION = "{a.version}"' not in version:
        sys.exit('server/version.py does not match ' + a.version)
    print(f"{a.out}: {manifest['version']}, {len(manifest['files'])} files, signed")


def cmd_manifest(a):
    package.version_tuple(a.version)
    if len(a.apk_cert) != 64 or any(c not in '0123456789abcdef' for c in a.apk_cert):
        sys.exit('--apk-cert must be a lowercase SHA-256')
    manifest = {'name': 'expirylens', 'version': a.version, 'created': int(time.time()), 'image': a.image,
                'requirements_sha256': requirements_sha256(), 'server': digest(a.server),
                'apk': {**digest(a.apk), 'cert_sha256': a.apk_cert}, 'deploy': digest(a.deploy)}
    body = json.dumps(manifest, indent=2, sort_keys=True).encode()
    Path(a.out).write_bytes(body)
    Path(a.out + '.sig').write_bytes(package.sign_bytes(private_key(a.key), body))
    print(f'{a.out} (+ .sig) for {a.version}')


def cmd_verify(a):
    keys = package.load_trusted(a.pub)
    if a.package:
        manifest, kid, files, _, _ = package.open_package(a.package, keys)
        print(f"OK package {manifest['version']} signed by {kid}, {len(files)} files")
    else:
        body = Path(a.manifest).read_bytes()
        signature = Path(a.manifest + '.sig').read_bytes()
        kid = package.verify_bytes(body, signature, keys)
        deploy = load_deploy()
        if deploy.verify_signed(body, signature, keys) != kid:
            sys.exit('deploy.py verifier disagrees')
        print(f"OK manifest {json.loads(body)['version']} signed by {kid} (both verifiers)")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    k = sub.add_parser('keygen'); k.add_argument('--dir', required=True)
    i = sub.add_parser('id'); i.add_argument('--pub', required=True)
    pk = sub.add_parser('pack'); pk.add_argument('--key', required=True); pk.add_argument('--version', required=True)
    pk.add_argument('--out', required=True); pk.add_argument('--notes')
    m = sub.add_parser('manifest')
    for opt in ('--key', '--version', '--image', '--server', '--apk', '--apk-cert', '--deploy', '--out'):
        m.add_argument(opt, required=True)
    v = sub.add_parser('verify'); v.add_argument('--pub', required=True)
    g = v.add_mutually_exclusive_group(required=True); g.add_argument('--package'); g.add_argument('--manifest')
    a = p.parse_args()
    try:
        {'keygen': cmd_keygen, 'id': cmd_id, 'pack': cmd_pack, 'manifest': cmd_manifest, 'verify': cmd_verify}[a.cmd](a)
    except (OSError, ValueError) as exc:
        sys.exit('error: ' + str(exc))


if __name__ == '__main__':
    main()
