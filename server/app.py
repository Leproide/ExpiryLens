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
"""ExpiryLens server: admin console API, device pairing/sync, EAN lookup, catalogs."""
import base64
import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import sys
import threading
import time
from collections import deque
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import date
from pathlib import Path

import qrcode
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, model_validator

import i18n
import package
import selfupdate
import totp
from catalog_update import CatalogUpdater, valid as valid_ean
from version import VERSION

DATA = Path(os.getenv('DATA_DIR', './data'))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / 'inventory.sqlite'
CATALOG = DATA / 'catalog.sqlite'
WORLD = DATA / 'catalog-world.sqlite'
ADMIN = os.getenv('ADMIN_USER', 'admin')
PASSWORD = os.getenv('ADMIN_PASSWORD', '')
PUBLIC_URL = os.getenv('PUBLIC_URL', '').rstrip('/')
TRUST_PROXY = os.getenv('TRUST_PROXY', 'false').lower() in ('1', 'true', 'yes')
SESSION_TTL = 12 * 3600
HERE = Path(__file__).resolve().parent

updater = CatalogUpdater(DATA)
# Code updates from the console: never while a catalog import is running.
web_updater = selfupdate.WebUpdater(busy=lambda: updater.lock.locked() or bool(updater.pending))


@asynccontextmanager
async def lifespan(app):
    if not totp_configured():
        # No secret here: only the host command that registers the authenticator.
        before = '' if image_has_adminctl() else 'deploy.py update (this image has no adminctl.py), then '
        print('ExpiryLens: console login disabled until the administrator authenticator is configured. '
              'On the host run: ' + before + TOTP_COMMAND, file=sys.stderr, flush=True)
    updater.start()
    web_updater.confirm_start()
    web_updater.start()
    try:
        yield
    finally:
        web_updater.close()
        updater.close()


app = FastAPI(lifespan=lifespan, title='ExpiryLens', docs_url=None, redoc_url=None, openapi_url=None)
TOTP_COMMAND = 'docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup'


@contextmanager
def db():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def password_usable():
    return len(PASSWORD) >= 12 and not PASSWORD.startswith('CHANGE-ME-')


def init_db():
    with db() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,name TEXT NOT NULL,token TEXT NOT NULL UNIQUE,last_seen INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pairings(token TEXT PRIMARY KEY,expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY,ean TEXT NOT NULL,name TEXT NOT NULL,expiry TEXT NOT NULL,location TEXT NOT NULL,kind TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS custom_products(ean TEXT PRIMARY KEY,name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS admin_sessions(token TEXT PRIMARY KEY,expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS removed_custom_products(ean TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS operations(id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at INTEGER NOT NULL,event TEXT NOT NULL,actor TEXT NOT NULL,ip TEXT NOT NULL,detail TEXT NOT NULL);
        INSERT OR IGNORE INTO meta VALUES('schema','1');''')
        # Admin sessions and unused pairing codes are bound to the credentials
        # that created them: a changed ADMIN_USER/ADMIN_PASSWORD revokes both.
        c.execute('BEGIN IMMEDIATE')
        secret = c.execute("SELECT value FROM meta WHERE key='secret'").fetchone()
        if not secret:
            c.execute("INSERT INTO meta VALUES('secret',?)", (secrets.token_hex(32),))
            secret = c.execute("SELECT value FROM meta WHERE key='secret'").fetchone()
        fingerprint = hmac.new(bytes.fromhex(secret[0]), (ADMIN + '\0' + PASSWORD).encode(), hashlib.sha256).hexdigest()
        stored = c.execute("SELECT value FROM meta WHERE key='credentials'").fetchone()
        if not stored or not hmac.compare_digest(stored[0], fingerprint):
            sessions = c.execute('DELETE FROM admin_sessions').rowcount
            codes = c.execute('DELETE FROM pairings').rowcount
            c.execute("INSERT INTO meta VALUES('credentials',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (fingerprint,))
            if stored:
                audit(c, 'credentials_changed', 'system', '-', f'sessions={sessions} codes={codes}')
        # 0.9.0: console sessions need password + TOTP. Sessions opened before
        # (password only, or HTTP Basic) and their pairing codes end here, once.
        # Device tokens are never touched.
        if c.execute("SELECT value FROM meta WHERE key='auth'").fetchone() is None:
            sessions = c.execute('DELETE FROM admin_sessions').rowcount
            codes = c.execute('DELETE FROM pairings').rowcount
            c.execute("INSERT INTO meta VALUES('auth','2')")
            if sessions or codes:
                audit(c, 'auth_upgraded', 'system', '-', f'sessions={sessions} codes={codes}')


def image_has_adminctl():
    """Images before 0.9.0 lack adminctl.py even when the web updater installed newer code."""
    try:
        return package.version_tuple((web_updater.image_version or '').lstrip('v').split('-')[0]) >= (0, 9, 0)
    except Exception:  # local builds ('dev') and runs outside the container
        return True


def totp_configured():
    with db() as c:
        return c.execute("SELECT 1 FROM meta WHERE key='totp_secret'").fetchone() is not None


def audit(c, event, actor, ip, detail=''):
    c.execute('INSERT INTO audit(at,event,actor,ip,detail) VALUES(?,?,?,?,?)',
              (int(time.time()), event, actor[:200], ip[:100], detail[:300]))
    c.execute('DELETE FROM audit WHERE id <= (SELECT max(id) FROM audit) - 1000')


init_db()


# ---- language and errors ----

def lang(request):
    if request is None:  # direct calls (tests, internal use)
        return i18n.pick()
    return i18n.pick(request.headers.get('x-expirylens-lang'), request.headers.get('accept-language'))


def fail(request, status, key, headers=None):
    return HTTPException(status, i18n.text(key, lang(request)), headers=headers)


def csrf(request):
    # Custom header: browsers cannot send it cross-site without a CORS
    # preflight, which this server never allows.
    if request.headers.get('X-ExpiryLens') != '1':
        raise fail(request, 403, 'request_rejected')


# ---- brute-force protection ----

def client_ip(request):
    if TRUST_PROXY:
        real = request.headers.get('x-real-ip', '').strip()
        if real:
            return real[:100]
    return (request.client.host if request.client else '-')[:100]


class Attempts:
    """Failed admin logins per client address in a sliding window."""

    def __init__(self, limit=10, window=900, max_clients=10000):
        self.limit, self.window, self.max_clients = limit, window, max_clients
        self.failures = {}
        self.lock = threading.Lock()

    def _prune(self, now):
        for ip in [ip for ip, q in self.failures.items() if not q or q[-1] <= now - self.window]:
            del self.failures[ip]

    def check(self, request):
        now = time.monotonic()
        with self.lock:
            q = self.failures.get(client_ip(request))
            while q and q[0] <= now - self.window:
                q.popleft()
            if q and len(q) >= self.limit:
                raise fail(request, 429, 'too_many_attempts', {'Retry-After': str(self.window)})

    def failed(self, request):
        now = time.monotonic()
        with self.lock:
            if len(self.failures) >= self.max_clients:
                self._prune(now)
            if len(self.failures) < self.max_clients:
                self.failures.setdefault(client_ip(request), deque()).append(now)

    def reset(self, request):
        with self.lock:
            self.failures.pop(client_ip(request), None)


attempts = Attempts()


def correct_credentials(username, password):
    return (password_usable() and hmac.compare_digest(username.encode(), ADMIN.encode())
            and hmac.compare_digest(password.encode(), PASSWORD.encode()))


def admin(request: Request):
    """Administrative API: only a console session opened with password + TOTP.

    There is no other way in: HTTP Basic and device Bearer tokens are ignored
    here (a device token authenticates /api/* only)."""
    token = request.cookies.get('expiry_session', '')
    if token:
        with db() as c:
            if c.execute('SELECT 1 FROM admin_sessions WHERE token=? AND expires>?', (digest(token), int(time.time()))).fetchone():
                return True
    raise fail(request, 401, 'session_expired')


# ---- models ----

class Login(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=1000)
    otp: str = Field(default='', max_length=12)


class Reauth(BaseModel):
    password: str = Field(default='', max_length=1000)


class Install(BaseModel):
    password: str = Field(max_length=1000)
    version: str = Field(max_length=20)
    sha256: str = Field(pattern='^[0-9a-f]{64}$')


class Pair(BaseModel):
    code: str = Field(min_length=20, max_length=200)
    name: str = Field(min_length=1, max_length=100)


class Item(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    ean: str = Field(max_length=32)
    name: str = Field(min_length=1, max_length=300)
    expiry: date
    location: str = Field(max_length=100)
    kind: str = Field(pattern='^(expiry|best_before|unknown)$')


class Product(BaseModel):
    ean: str = Field(max_length=32)
    name: str = Field(min_length=1, max_length=300)

    @model_validator(mode='after')
    def valid(self):
        if not valid_ean(self.ean) or not self.name.strip():
            raise ValueError('Invalid EAN or name')
        self.name = self.name.strip()
        return self


class Op(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    action: str = Field(pattern='^(add|update|delete|product)$')
    item_id: str = Field(min_length=1, max_length=80)
    item: Item | None = None
    product: Product | None = None

    @model_validator(mode='after')
    def valid(self):
        if self.action in ('add', 'update') and (not self.item or self.item.id != self.item_id):
            raise ValueError('Invalid item_id')
        if self.action == 'product' and (not self.product or self.product.ean != self.item_id):
            raise ValueError('Invalid product')
        return self


class Sync(BaseModel):
    ops: list[Op] = Field(default_factory=list, max_length=500)


# ---- static console ----

SECURITY_HEADERS = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'no-referrer',
    'Cache-Control': 'no-store',
}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")


@app.middleware('http')
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


@app.get('/health')
def health():
    return {'status': 'ok', 'version': VERSION}


@app.get('/', response_class=HTMLResponse)
def home():
    forced = i18n.configured()
    page = (HERE / 'index.html').read_text(encoding='utf-8')
    page = page.replace('{{LANG}}', forced).replace('{{VERSION}}', VERSION)
    return HTMLResponse(page, headers={'Content-Security-Policy': CSP})


@app.get('/console.js')
def console_js():
    return Response((HERE / 'console.js').read_bytes(), media_type='text/javascript; charset=utf-8',
                    headers={'Content-Security-Policy': CSP})


# ---- admin session ----

@app.post('/admin/login')
def login(p: Login, request: Request, response: Response):
    """New console session: username, password and a TOTP code not used before."""
    csrf(request)
    attempts.check(request)
    if not password_usable():
        raise fail(request, 503, 'admin_password_weak')
    if not totp_configured():
        raise fail(request, 503, 'totp_not_configured' if image_has_adminctl() else 'totp_needs_image')
    token = secrets.token_urlsafe(48)
    password_ok = correct_credentials(p.username, p.password)
    with db() as c:
        # The code is checked and consumed in the same write transaction that
        # creates the session: two logins with one code cannot both succeed.
        c.execute('BEGIN IMMEDIATE')
        secret = c.execute("SELECT value FROM meta WHERE key='totp_secret'").fetchone()
        last = c.execute("SELECT value FROM meta WHERE key='totp_last'").fetchone()
        counter = totp.match(secret[0], p.otp, int(last[0]) if last else -1) if secret and password_ok else None
        if counter is None:
            attempts.failed(request)
            raise fail(request, 401, 'bad_credentials')
        c.execute("INSERT INTO meta VALUES('totp_last',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(counter),))
        c.execute('DELETE FROM admin_sessions WHERE expires<=?', (int(time.time()),))
        c.execute('INSERT INTO admin_sessions VALUES(?,?)', (digest(token), int(time.time()) + SESSION_TTL))
        audit(c, 'login', ADMIN, client_ip(request))
    attempts.reset(request)
    response.set_cookie('expiry_session', token, max_age=SESSION_TTL, httponly=True, samesite='strict',
                        secure=PUBLIC_URL.startswith('https://'), path='/')
    return {'ok': True}


@app.post('/admin/logout')
def logout(request: Request, response: Response):
    csrf(request)
    with db() as c:
        c.execute('DELETE FROM admin_sessions WHERE token=?', (digest(request.cookies.get('expiry_session', '')),))
    response.delete_cookie('expiry_session', path='/')
    return {'ok': True}


@app.get('/admin/session')
def session(_=Depends(admin)):
    return {'ok': True}


# ---- devices ----

def device(request: Request):
    auth = request.headers.get('authorization', '')
    if not auth.startswith('Bearer '):
        raise fail(request, 401, 'token_required')
    with db() as c:
        row = c.execute('SELECT id FROM devices WHERE token=?', (digest(auth[7:]),)).fetchone()
        if not row:
            raise fail(request, 401, 'device_unauthorized')
        c.execute('UPDATE devices SET last_seen=? WHERE id=?', (int(time.time()), row['id']))
        return row['id']


def reauth(request, password):
    """Sensitive actions need the administrator password again, inside the session."""
    attempts.check(request)
    if not correct_credentials(ADMIN, password or ''):
        attempts.failed(request)
        raise fail(request, 403, 'reauth_required')
    attempts.reset(request)


@app.post('/admin/pair')
def create_pair(request: Request, body: Reauth | None = None, _=Depends(admin)):
    """One-time pairing code. A device token is a credential for someone else:
    the session must confirm the administrator password first."""
    csrf(request)
    reauth(request, body.password if body else '')
    if not PUBLIC_URL.startswith(('https://', 'http://')):
        raise fail(request, 503, 'public_url_missing')
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    expires = now + 300
    with db() as c:
        c.execute('DELETE FROM pairings WHERE expires<?', (now,))
        c.execute('INSERT INTO pairings VALUES(?,?)', (digest(token), expires))
        audit(c, 'pair_code_issued', ADMIN, client_ip(request))
    payload = json.dumps({'url': PUBLIC_URL, 'code': token}, separators=(',', ':'))
    buf = io.BytesIO()
    qrcode.make(payload).save(buf, format='PNG')
    return {'payload': payload, 'qr': 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode(), 'expires': expires}


@app.post('/api/pair')
def pair(p: Pair, request: Request):
    token = secrets.token_urlsafe(48)
    ident = secrets.token_hex(16)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('DELETE FROM pairings WHERE token=? AND expires>=?', (digest(p.code), int(time.time()))).rowcount:
            raise fail(request, 400, 'pair_code_invalid')
        c.execute('INSERT INTO devices VALUES(?,?,?,?)', (ident, p.name, digest(token), int(time.time())))
        audit(c, 'device_paired', p.name, client_ip(request), 'id=' + ident)
    return {'token': token, 'id': ident}


@app.post('/api/sync')
def sync(s: Sync, d=Depends(device)):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM devices WHERE id=?', (d,)).fetchone():
            raise HTTPException(401)
        for op in s.ops:
            # Idempotent: a retried batch never applies an operation twice.
            if not c.execute('INSERT OR IGNORE INTO operations VALUES(?)', (op.id,)).rowcount:
                continue
            if op.action == 'add':
                i = op.item
                c.execute('INSERT OR IGNORE INTO items VALUES(?,?,?,?,?,?,0)',
                          (i.id, i.ean, i.name, i.expiry.isoformat(), i.location, i.kind))
            elif op.action == 'update':
                # Only expiry and location change. A consumed item (tombstone) stays
                # consumed, and an update for an unknown id creates nothing.
                i = op.item
                c.execute('UPDATE items SET expiry=?, location=? WHERE id=? AND deleted=0',
                          (i.expiry.isoformat(), i.location, i.id))
            elif op.action == 'product':
                p = op.product
                c.execute('INSERT INTO custom_products VALUES(?,?) ON CONFLICT(ean) DO UPDATE SET name=excluded.name', (p.ean, p.name))
            else:
                # A delete that arrives before its add leaves a tombstone.
                c.execute("INSERT INTO items VALUES(?, '', '', '1970-01-01', '', 'unknown',1) ON CONFLICT(id) DO UPDATE SET deleted=1", (op.item_id,))
        return {'acked': [o.id for o in s.ops],
                # Lets the app know which operations this server accepts (0.9.6+: update).
                'features': ['update'],
                'removed_products': [r[0] for r in c.execute('SELECT ean FROM removed_custom_products EXCEPT SELECT ean FROM custom_products')],
                'products': [dict(r) for r in c.execute('SELECT * FROM custom_products')],
                'items': [dict(r) for r in c.execute('SELECT id,ean,name,expiry,location,kind FROM items WHERE deleted=0 ORDER BY expiry')]}


@app.get('/api/catalog/{ean}')
def lookup(ean: str, d=Depends(device), request: Request = None):
    if not valid_ean(ean):
        raise fail(request, 400, 'ean_invalid')
    with db() as c:
        r = c.execute('SELECT name FROM custom_products WHERE ean=?', (ean,)).fetchone()
        if r:
            return {'ean': ean, 'name': r[0]}
    with updater.guard:
        paths = updater.paths(updater.active())
        path = next((p for p in paths if p.exists()), None)
        catalog = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True) if path else None
    if catalog:
        with closing(catalog):
            r = catalog.execute('SELECT name FROM products WHERE ean=?', (ean,)).fetchone()
            if r:
                return {'ean': ean, 'name': r[0]}
    with db() as c:
        r = c.execute("SELECT name FROM items WHERE ean=? AND NOT EXISTS (SELECT 1 FROM removed_custom_products r WHERE r.ean=items.ean) AND name<>'' ORDER BY rowid DESC LIMIT 1", (ean,)).fetchone()
        if r:
            return {'ean': ean, 'name': r[0]}
    raise fail(request, 404, 'product_unknown')


# ---- admin views ----

@app.get('/admin/overview')
def overview(until: date, _=Depends(admin)):
    with db() as c:
        counts = c.execute('SELECT count(*),count(CASE WHEN expiry<=? THEN 1 END) FROM items WHERE deleted=0', (until.isoformat(),)).fetchone()
        devices = c.execute('SELECT count(*) FROM devices').fetchone()[0]
    catalog = updater.status()
    return dict(items=counts[0], due=counts[1], devices=devices, world=catalog.get('world_count'))


@app.get('/admin/inventory')
def inventory(_=Depends(admin)):
    with db() as c:
        return [dict(r) for r in c.execute('SELECT id,name,expiry,location FROM items WHERE deleted=0 ORDER BY expiry')]


@app.get('/admin/devices')
def devices(_=Depends(admin)):
    with db() as c:
        return [dict(r) for r in c.execute('SELECT id,name,last_seen FROM devices ORDER BY name')]


@app.get('/admin/state')
def state(_=Depends(admin)):
    with db() as c:
        return {'devices': [dict(r) for r in c.execute('SELECT id,name,last_seen FROM devices')],
                'items': [dict(r) for r in c.execute('SELECT id,ean,name,expiry,location,kind FROM items WHERE deleted=0 ORDER BY expiry')]}


@app.delete('/admin/devices/{ident}')
def revoke(ident: str, request: Request, _=Depends(admin)):
    csrf(request)
    with db() as c:
        removed = c.execute('DELETE FROM devices WHERE id=?', (ident,)).rowcount
        if removed:
            audit(c, 'device_revoked', ADMIN, client_ip(request), 'id=' + ident[:64])
    return {'ok': True}


# ---- system: version, code updates, audit ----

def update_error(request, exc):
    return HTTPException(400, i18n.text('update_refused', lang(request), error=str(exc)[:400]))


@app.get('/admin/system')
def system(_=Depends(admin)):
    with db() as c:
        events = [dict(r) for r in c.execute('SELECT at,event,actor,ip,detail FROM audit ORDER BY id DESC LIMIT 30')]
    return {'version': VERSION, 'update': web_updater.status(), 'audit': events}


@app.post('/admin/update/check')
def update_check(request: Request, _=Depends(admin)):
    csrf(request)
    try:
        return web_updater.check(download=True)
    except (OSError, ValueError) as exc:
        raise update_error(request, exc)


@app.post('/admin/update/upload')
async def update_upload(request: Request, _=Depends(admin)):
    """Raw body: a signed expirylens-server-X.Y.Z.zip (max 20 MiB)."""
    csrf(request)
    if not web_updater.enabled:
        raise update_error(request, web_updater.reason or 'web updates disabled')
    declared = request.headers.get('content-length', '')
    if declared.isdigit() and int(declared) > package.MAX_PACKAGE:
        raise fail(request, 413, 'package_too_large')
    work = web_updater.root / 'work'
    work.mkdir(exist_ok=True)
    tmp = work / ('upload-' + secrets.token_hex(8) + '.zip')
    try:
        size = 0
        with open(tmp, 'xb') as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > package.MAX_PACKAGE:
                    raise fail(request, 413, 'package_too_large')
                f.write(chunk)
        staged = await run_in_threadpool(web_updater.upload, tmp)
    except (OSError, ValueError) as exc:
        raise update_error(request, exc)
    finally:
        tmp.unlink(missing_ok=True)
    with db() as c:
        audit(c, 'update_staged', ADMIN, client_ip(request), f"version={staged['version']} sha256={staged['sha256'][:16]} via=upload")
    return staged


@app.post('/admin/update/install')
def update_install(body: Install, request: Request, _=Depends(admin)):
    csrf(request)
    reauth(request, body.password)
    try:
        web_updater.install(body.version, body.sha256)
    except (OSError, ValueError) as exc:
        raise update_error(request, exc)
    with db() as c:
        audit(c, 'update_installed', ADMIN, client_ip(request), f'version={body.version} sha256={body.sha256[:16]}')
    web_updater.restart()
    return {'ok': True, 'restarting': True}


@app.post('/admin/update/rollback')
def update_rollback(body: Reauth, request: Request, _=Depends(admin)):
    csrf(request)
    reauth(request, body.password)
    try:
        web_updater.rollback()
    except (OSError, ValueError) as exc:
        raise update_error(request, exc)
    with db() as c:
        audit(c, 'update_rollback', ADMIN, client_ip(request), 'from=' + VERSION)
    web_updater.restart()
    return {'ok': True, 'restarting': True}


# ---- catalogs ----

def catalog_path(request, scope):
    world, regional = updater.paths(updater.active())
    if scope == 'regional':
        return regional
    if scope == 'world':
        return world
    raise fail(request, 400, 'scope_invalid')


def catalog_version(path, st):
    if path.parent == DATA:
        return f'{st.st_mtime_ns}-{st.st_size}'
    return path.parent.name + '-' + path.name


@app.get('/api/catalog-info')
def catalog_info(scope: str = 'regional', d=Depends(device), request: Request = None):
    with updater.guard:
        path = catalog_path(request, scope)
        try:
            st = path.stat()
        except FileNotFoundError:
            return {'version': None, 'size': 0}
        return {'version': catalog_version(path, st), 'size': st.st_size, 'scope': scope}


@app.get('/api/catalog-download')
def catalog_download(scope: str = 'regional', d=Depends(device), request: Request = None):
    with updater.guard:
        path = catalog_path(request, scope)
        try:
            f = path.open('rb')
        except FileNotFoundError:
            raise fail(request, 404, 'catalog_unavailable')
        st = os.fstat(f.fileno())
        version = catalog_version(path, st)

    def chunks():
        with f:
            while chunk := f.read(1024 * 1024):
                yield chunk
    return StreamingResponse(chunks(), media_type='application/vnd.sqlite3',
                             headers={'Content-Length': str(st.st_size), 'X-Catalog-Version': version})


@app.get('/admin/catalog')
def catalog_status(request: Request, _=Depends(admin)):
    s = updater.status()
    language = lang(request)
    s['note'] = i18n.render(s.get('note'), language) or ''
    s['error'] = i18n.render(s.get('error'), language)
    return s


@app.post('/admin/catalog/refresh')
def catalog_refresh(request: Request, mode: str = 'incremental', _=Depends(admin)):
    csrf(request)
    if mode not in ('incremental', 'full'):
        raise fail(request, 400, 'mode_invalid')
    if not updater.request(mode):
        raise fail(request, 409, 'update_in_progress')
    return {'ok': True}


# ---- custom products ----

@app.get('/admin/products')
def products(_=Depends(admin)):
    with db() as c:
        return [dict(r) for r in c.execute('SELECT * FROM custom_products ORDER BY name')]


@app.post('/admin/products')
def add_product(p: Product, request: Request, _=Depends(admin)):
    csrf(request)
    with db() as c:
        c.execute('INSERT INTO custom_products VALUES(?,?) ON CONFLICT(ean) DO UPDATE SET name=excluded.name', (p.ean, p.name))
    return {'ok': True}


@app.delete('/admin/products/{ean}')
def delete_product(ean: str, request: Request, _=Depends(admin)):
    csrf(request)
    if not valid_ean(ean):
        raise fail(request, 400, 'ean_invalid')
    with db() as c:
        removed = c.execute('DELETE FROM custom_products WHERE ean=?', (ean,)).rowcount
        if removed:
            # The inventory keeps its original labels. Do not suggest a removed
            # override again from those historical labels during a lookup.
            c.execute('INSERT OR IGNORE INTO removed_custom_products VALUES(?)', (ean,))
    return {'ok': True, 'removed': bool(removed)}
