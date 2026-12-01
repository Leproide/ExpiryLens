# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
# The server reads its settings at import time: isolate every test run from
# real data before any test module imports app.py.
os.environ['DATA_DIR'] = tempfile.mkdtemp(prefix='expirylens-test-')
os.environ['ADMIN_PASSWORD'] = 'test-password-12345'
os.environ['PUBLIC_URL'] = 'https://expiry.example.test'
os.environ.pop('ADMIN_PASSWORD_HASH', None)


@pytest.fixture(scope='session')
def deploy():
    spec = importlib.util.spec_from_file_location('deploy', ROOT / 'deploy.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def keypair(tmp_path):
    """Throw-away signing key (never the real release key)."""
    import package
    priv, pub, kid = package.generate_key()
    (tmp_path / 'test.key').write_text(priv)
    (tmp_path / 'test.pub').write_text(pub)
    return package.parse_private(priv), package.parse_public(pub), tmp_path / 'test.pub', kid
