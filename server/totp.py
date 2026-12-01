# ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
"""Administrator second factor: TOTP (RFC 6238, HMAC-SHA1, 30 s, 6 digits).

Storage contract (stable across versions, used by the server and by
adminctl.py): table meta, keys
  totp_secret  base32 seed of the confirmed authenticator (absent = not configured)
  totp_last    last accepted time step; a code is accepted only for a later step
The seed is never logged; only adminctl.py shows it, on the host terminal.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
DIGITS = 6
WINDOW = 1  # accepted clock drift, in steps, on each side


def new_secret():
    """160-bit random seed, base32 without padding (what authenticator apps expect)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=')


def _key(secret):
    s = secret.strip().replace(' ', '').upper()
    return base64.b32decode(s + '=' * (-len(s) % 8))


def hotp(secret, counter):
    mac = hmac.new(_key(secret), struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack('>I', mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** DIGITS).zfill(DIGITS)


def step(now=None):
    return int((time.time() if now is None else now) // STEP)


def match(secret, code, last=-1, now=None):
    """Return the time step matched by `code`, or None.

    Only steps after `last` are accepted, so a code (or an older one) can be
    used once. Every candidate is compared in constant time.
    """
    code = (code or '').strip().replace(' ', '')
    if len(code) != DIGITS or not code.isdigit():
        return None
    current = step(now)
    found = None
    for counter in range(current - WINDOW, current + WINDOW + 1):
        if counter > last and hmac.compare_digest(hotp(secret, counter), code) and found is None:
            found = counter
    return found


def uri(secret, account, issuer='ExpiryLens'):
    label = quote(issuer + ':' + account, safe='')
    return (f'otpauth://totp/{label}?secret={secret}&issuer={quote(issuer, safe="")}'
            f'&algorithm=SHA1&digits={DIGITS}&period={STEP}')
