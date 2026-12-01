# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
"""The dependency-free verifier in deploy.py against RFC 8032 and 'cryptography'."""
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

# RFC 8032, section 7.1, TEST 1 and TEST 2.
VECTORS = [
    ('d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a', '',
     'e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b'),
    ('3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c', '72',
     '92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00'),
]


def test_rfc8032_vectors(deploy):
    for pub, msg, sig in VECTORS:
        pub, msg, sig = bytes.fromhex(pub), bytes.fromhex(msg), bytes.fromhex(sig)
        assert deploy.ed25519_verify(pub, msg, sig)
        assert not deploy.ed25519_verify(pub, msg + b'x', sig)
        bad = bytearray(sig); bad[10] ^= 1
        assert not deploy.ed25519_verify(pub, msg, bytes(bad))


def test_random_keys_agree_with_cryptography(deploy):
    for _ in range(5):
        priv = Ed25519PrivateKey.generate()
        pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        msg = os.urandom(200)
        sig = priv.sign(msg)
        assert deploy.ed25519_verify(pub, msg, sig)
        other = Ed25519PrivateKey.generate().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        assert not deploy.ed25519_verify(other, msg, sig)


def test_malleable_or_malformed_signatures_rejected(deploy):
    pub, msg, sig = (bytes.fromhex(x) for x in VECTORS[1])
    s = int.from_bytes(sig[32:], 'little') + deploy._L  # same point, non-canonical S
    assert not deploy.ed25519_verify(pub, msg, sig[:32] + s.to_bytes(32, 'little'))
    assert not deploy.ed25519_verify(pub, msg, sig[:63])
    assert not deploy.ed25519_verify(b'\xff' * 32, msg, sig)
