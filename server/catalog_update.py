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
"""Publish immutable catalog pairs using one durable manifest (single server process)."""
import hashlib
import zlib
import csv
import gzip
import urllib.request
import json
import os
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError

import off_feed as feed
from i18n import LocalizedError, message
from version import VERSION


BASE='https://huggingface.co/datasets/openfoodfacts/product-database/resolve/main/'
URL=BASE+'food.parquet'
DEFAULTS={'food':URL,'beauty':BASE+'beauty.parquet','petfood':BASE+'petfood.parquet'}

def valid(s):
    return len(s) in (8,12,13,14) and s.isascii() and s.isdigit() and sum(int(x)*(1 if i%2==0 else 3) for i,x in enumerate(reversed(s)))%10==0

def localized(value, lang=''):
    if isinstance(value,str): return value.strip()
    if not isinstance(value,list): return ''
    names={str(x.get('lang','')):str(x.get('text') or '').strip() for x in value if isinstance(x,dict)}
    return next((names[k] for k in ('it',lang,'main','en') if names.get(k)),next((n for n in names.values() if n),''))

def rows(source):
    with open(source,'rb') as f: magic=f.read(4)
    if magic==b'PAR1':
        import pyarrow.parquet as pq
        with pq.ParquetFile(source) as pf:
            columns=set(pf.schema_arrow.names)
            if not {'code','product_name','countries_tags'}<=columns: raise LocalizedError('err_parquet_schema')
            selected=[k for k in ('code','product_name','brands','countries_tags','lang','quantity','categories') if k in columns]
            for batch in pf.iter_batches(batch_size=8192,columns=selected): yield from batch.to_pylist()
    else:
        csv.field_size_limit(2**30)
        opener=gzip.open if magic[:2]==b'\x1f\x8b' else open
        with opener(source,'rt',encoding='utf-8',newline='') as f:
            reader=csv.DictReader(f,delimiter='\t')
            if not {'code','product_name','countries_tags'}<=set(reader.fieldnames or []): raise LocalizedError('err_tsv_format')
            yield from reader

# SQLite settings for the files being built. They live in a new generation
# folder and are published only after quick_check and an explicit fsync, so a
# crash just leaves a folder that the next run deletes: no journal on disk and no
# per-commit sync are needed. A large page cache keeps the B-tree in memory
# (the world catalog is about 500 MB), avoiding disk traffic that is slow through
# Docker Desktop's file sharing on Windows. Lower it on small machines.
def _cache_mb():
    try:
        return min(4096, max(16, int(os.getenv('CATALOG_SQLITE_CACHE_MB', '1024') or 1024)))
    except ValueError:  # a typo in .env must not stop the server
        return 1024


CACHE_MB = _cache_mb()
BATCH = 5000


def tune(c):
    c.execute('PRAGMA journal_mode=MEMORY')
    c.execute('PRAGMA synchronous=OFF')
    c.execute('PRAGMA temp_store=MEMORY')
    c.execute(f'PRAGMA cache_size=-{CACHE_MB * 1024}')


def check(c):
    if c.execute('PRAGMA quick_check').fetchone()[0]!='ok': raise LocalizedError('err_sqlite_invalid')


SCHEMA = """CREATE TABLE food(ean TEXT PRIMARY KEY,name TEXT,source TEXT,brand TEXT,quantity TEXT,
 category TEXT,regional INTEGER,modified INTEGER NOT NULL) WITHOUT ROWID;
 CREATE TABLE extras(ean TEXT PRIMARY KEY,name TEXT,source TEXT,brand TEXT,quantity TEXT,
 category TEXT,regional INTEGER) WITHOUT ROWID;
 CREATE VIEW products AS
 SELECT f.ean,f.name,f.source,f.brand,f.quantity,f.category,max(f.regional,coalesce(x.regional,0)) regional
 FROM food f LEFT JOIN extras x ON x.ean=f.ean WHERE f.name IS NOT NULL
 UNION ALL SELECT x.* FROM extras x WHERE NOT EXISTS
 (SELECT 1 FROM food f WHERE f.ean=x.ean AND f.name IS NOT NULL);
 """
UPSERT = """INSERT INTO food VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(ean) DO UPDATE SET
 name=excluded.name,brand=excluded.brand,quantity=excluded.quantity,category=excluded.category,
 regional=excluded.regional,modified=excluded.modified WHERE excluded.modified>=food.modified"""
LOCAL = 'CREATE TABLE products(ean TEXT PRIMARY KEY,name TEXT,source TEXT,brand TEXT,quantity TEXT,category TEXT) WITHOUT ROWID'
COLUMNS = 'ean,name,source,brand,quantity,category'


def durable_json(path, value):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(value, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    sync_dir(path.parent)


def sync_dir(path):
    if os.name == 'posix':
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def product(r, kind, countries):
    code = str(r.get('code') or '').strip() or str(r.get('_id') or '').strip()
    if not valid(code):
        return None
    name = (r.get('product_name_it') or localized(r.get('product_name'), r.get('lang'))).strip()
    brand = (r.get('brands') or '').strip()
    if name and brand and brand.casefold() not in name.casefold():
        name = brand + ' – ' + name
    tags = r.get('countries_tags') or []
    if isinstance(tags, str):
        tags = tags.split(',')
    return (code, ' '.join(name.split())[:300] or None, kind, brand[:200],
            str(r.get('quantity') or '')[:100], str(r.get('categories') or '')[:300],
            int(not countries or bool(countries.intersection(tags))))


class CatalogUpdater:
    def __init__(self, data):
        self.data=Path(data);self.target=self.data/'catalog.sqlite';self.world=self.data/'catalog-world.sqlite';self.statefile=self.data/'catalog-status.json'
        self.enabled=os.getenv('CATALOG_AUTO_UPDATE','true').lower() in ('true','1','yes')
        self.url=os.getenv('CATALOG_URL',URL);self.countries=os.getenv('CATALOG_COUNTRIES','en:italy')
        self.extra={k:os.getenv('CATALOG_'+k.upper()+'_URL',v) for k,v in DEFAULTS.items() if k!='food'}
        self.stop=threading.Event();self.wake=threading.Event();self.lock=threading.Lock();self.thread=None
        self.interval = max(1, int(os.getenv('CATALOG_DELTA_HOURS', '6'))) * 3600
        self.extra_interval = max(1, int(os.getenv('CATALOG_UPDATE_HOURS', '168'))) * 3600
        self.max_download = max(1, int(os.getenv('CATALOG_MAX_DOWNLOAD_GB', '40'))) * 1024 ** 3
        self.root = self.data / 'catalog-generations'
        self.root.mkdir(exist_ok=True)
        self.manifest = self.root / 'active.json'
        self.guard = threading.RLock()
        self.pending = None
        self.missing_code = 0

    def save(self,**changes):
        with self.guard:
            state=self.status()
            state.update(changes)
            state.pop('running',None)
            tmp=self.statefile.with_suffix('.tmp')
            tmp.write_text(json.dumps(state))
            os.replace(tmp,self.statefile)
    def download(self,url,path):
        req=urllib.request.Request(url,headers={'User-Agent':'ExpiryLens/'+VERSION+' (self-hosted catalog importer)'})
        with urllib.request.urlopen(req,timeout=60) as response,path.open('wb') as out:
            if not response.geturl().startswith(('https://','file:')): raise LocalizedError('err_not_https')
            total=int(response.headers.get('Content-Length') or 0) or None
            # Bounded download: a broken or hostile source cannot fill the disk.
            if total and total>self.max_download: raise LocalizedError('err_download_too_large')
            start=last=time.monotonic();done=0
            self.save(bytes_done=0,bytes_total=total,bytes_per_second=0,eta_seconds=None)
            while chunk:=response.read(1024*1024):
                out.write(chunk);done+=len(chunk);now=time.monotonic()
                if done>self.max_download: raise LocalizedError('err_download_too_large')
                if now-last>=1:
                    speed=done/max(now-start,.001)
                    self.save(bytes_done=done,bytes_total=total,bytes_per_second=round(speed),eta_seconds=round(max(0,total-done)/speed) if total and speed else None);last=now
            if total and done!=total: raise LocalizedError('err_download_incomplete')
            self.save(bytes_done=done,bytes_total=total,bytes_per_second=round(done/max(time.monotonic()-start,.001)),eta_seconds=0)
    def start(self):
        self.stop.clear();self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def close(self): self.stop.set();self.wake.set()

    def active(self):
        try:
            return json.loads(self.manifest.read_text())
        except FileNotFoundError:
            return {}

    def paths(self, state):
        folder = self.root / state['generation'] if state else self.data
        return folder / 'catalog-world.sqlite', folder / 'catalog.sqlite'

    def status(self):
        with self.guard:
            m = self.active()
            self.world, self.target = self.paths(m)
            try:
                state = json.loads(self.statefile.read_text())
            except (FileNotFoundError, ValueError):
                state = {}
            return {**state, **m, 'queued': self.pending, 'enabled': self.enabled,
                    'interval_hours': self.interval // 3600, 'countries': self.countries,
                    'running': self.lock.locked(), 'available': self.target.exists(),
                    'world_available': self.world.exists(),
                    'world_size': self.world.stat().st_size if self.world.exists() else 0,
                    'regional_size': self.target.stat().st_size if self.target.exists() else 0}

    def request(self, mode):
        with self.guard:
            if self.pending or self.lock.locked():
                return False
            self.pending = mode
            self.wake.set()
            return True

    def ingest_source(self, c, records, kind, countries, span=None):
        accepted = scanned = added = changed = missing_code = 0
        last = time.monotonic()
        batch = []  # full imports: rows written in order with executemany (same result as one by one)
        sql = UPSERT if kind == 'food' else 'INSERT INTO extras VALUES(?,?,?,?,?,?,?) ON CONFLICT(ean) DO UPDATE SET regional=max(extras.regional,excluded.regional)'
        for r in records:
            scanned += 1
            if not (str(r.get('code') or '').strip() or str(r.get('_id') or '').strip()):
                missing_code += 1
                self.missing_code += 1
                continue
            modified = int(r.get('last_modified_t') or 0)
            if span and not span[0] < modified <= span[1]:
                raise LocalizedError('err_timestamp_range')
            item = product(r, kind, countries)
            if item:
                if kind == 'food':
                    if span:  # deltas: per row, the previous state decides the counters
                        previous = c.execute('SELECT name,modified FROM food WHERE ean=?', (item[0],)).fetchone()
                        c.execute('INSERT OR IGNORE INTO touched VALUES(?)', (item[0],))
                        if not previous or modified >= previous[1]:
                            added += int(bool(item[1]) and not (previous and previous[0]))
                            changed += int(bool(previous and previous[0]))
                        c.execute(UPSERT, (*item, modified))
                    else:
                        batch.append((*item, modified))
                elif item[1]:
                    batch.append(item)
                if len(batch) >= BATCH:
                    c.executemany(sql, batch)
                    batch.clear()
                accepted += int(bool(item[1]))
            if time.monotonic() - last >= 1:
                self.save(rows_done=scanned, accepted=accepted, missing_code=self.missing_code)
                last = time.monotonic()
        if batch:
            c.executemany(sql, batch)
        self.save(rows_done=scanned, accepted=accepted, missing_code=self.missing_code)
        if scanned and scanned == missing_code:
            raise LocalizedError('err_no_codes')
        if not span and not accepted:
            raise LocalizedError('err_empty_catalog', kind=kind)
        return added, changed

    def fetch(self, url, temp, kind):
        self.save(phase='download:' + kind, bytes_done=0, bytes_total=None, rows_done=0, rows_total=None)
        self.download(url, temp)
        self.save(phase='conversion:' + kind)
        return temp.stat().st_size

    def clean(self, keep):
        for entry in self.root.iterdir():
            if len(entry.name) == 32 and all(c in '0123456789abcdef' for c in entry.name) and entry.name not in keep:
                shutil.rmtree(entry, ignore_errors=True)

    def build(self, mode):
        m = self.active()
        self.clean({m.get('generation')})
        config = [self.url, self.extra, sorted(set(self.countries.split(',')))]
        countries = {s.strip() for s in self.countries.split(',') if s.strip()}
        official = self.url == URL
        now = int(time.time())
        full = mode == 'full' or m.get('config') != config or now - m.get('full_time', 0) >= 30 * 86400
        if not official:
            full = True
        reason = message('note_recovery') if mode == 'recovery' else ''
        full = full or mode == 'recovery'
        spans = []
        if official:
            try:
                spans = feed.index()
            except Exception as exc:
                if not full:
                    raise
                reason = message('note_index_unavailable', error=exc)
        cursor = m.get('checkpoint')
        pending = []
        if official and not full:
            try:
                if cursor is None:
                    raise feed.Gap('gap_no_reference')
                pending = feed.chain(spans, cursor)
                if now - spans[-1][1] > 72 * 3600:
                    raise feed.Gap('gap_index_stale')
            except feed.Gap as exc:
                full, reason = True, exc.stored()
        version = m.get('snapshot_version')
        source = self.url
        if full and official:
            source, new_version, bound = feed.snapshot()
            if mode != 'full' and m.get('config') == config and new_version == version and reason:
                self.save(phase='waiting', note=message('note_waiting_snapshot', reason=reason))
                return
            version, cursor = new_version, bound
            try:
                pending = feed.chain(spans, cursor) if cursor is not None else []
            except feed.Gap:
                # Publish the full snapshot on its own; keep the real lower bound.
                pending = []
                reason = message('note_snapshot_only')
            resulting = pending[-1][1] if pending else cursor
            if m.get('checkpoint') and (resulting or 0) < m['checkpoint']:
                raise LocalizedError('err_base_before_checkpoint')
        refresh_extras = full or now - m.get('extras_time', 0) >= self.extra_interval
        if not full and not pending and not refresh_extras:
            self.save(phase='ready', note=message('note_no_new_delta'), last_success=now)
            return
        gen = uuid.uuid4().hex
        folder = self.root / gen
        folder.mkdir()
        world, regional = self.paths({'generation': gen})
        temp = folder / 'source.tmp'
        self.save(note=reason, mode='full' if full else 'incremental', deltas_total=len(pending), deltas_done=0)
        if not full:
            for old, new in zip(self.paths(m), (world, regional)):
                shutil.copyfile(old, new)
        downloaded = added = changed = 0
        with closing(sqlite3.connect(world)) as c:
            tune(c)
            if full:
                c.executescript(SCHEMA)
                if official:
                    # The URL identifies an immutable upstream snapshot. Publish the
                    # cache file only after the entire response has been received.
                    key = hashlib.sha256(source.encode()).hexdigest()
                    cached = self.root / ('snapshot-' + key + '.gz')
                    for old in self.root.glob('snapshot-*.gz'):
                        if old != cached:
                            old.unlink()
                    if not cached.exists():
                        downloaded += self.fetch(source, temp, 'food')
                        os.replace(temp, cached)
                    else:
                        self.save(phase='conversion:food', note=message('note_cached_snapshot'))
                    try:
                        self.ingest_source(c, feed.records(cached), 'food', countries)
                    except (gzip.BadGzipFile, EOFError, zlib.error):
                        cached.unlink(missing_ok=True)
                        raise
                else:
                    downloaded += self.fetch(source, temp, 'food')
                    self.ingest_source(c, rows(temp), 'food', countries)
                    temp.unlink()
            c.execute('CREATE TEMP TABLE touched(ean TEXT PRIMARY KEY) WITHOUT ROWID')
            for i, (start, end) in enumerate(pending, 1):
                name = f'openfoodfacts_products_{start}_{end}.json.gz'
                try:
                    downloaded += self.fetch(feed.DELTA + name, temp, 'food')
                except HTTPError as exc:
                    if exc.code in (404, 410):
                        if full:
                            reason = message('note_delta_withdrawn_next')
                            temp.unlink(missing_ok=True)
                            break
                        raise feed.Gap('gap_delta_withdrawn', name=name) from exc
                    raise
                a, b = self.ingest_source(c, feed.records(temp), 'food', countries, (start, end))
                added += a
                changed += b
                temp.unlink()
                cursor = end
                self.save(deltas_done=i)
            if refresh_extras:
                c.execute('DELETE FROM extras')
                for kind, url in self.extra.items():
                    if url:
                        downloaded += self.fetch(url, temp, kind)
                        self.ingest_source(c, rows(temp), kind, countries)
                        temp.unlink()
            c.commit()
            c.execute('ATTACH DATABASE ? AS local', (str(regional),))
            self.save(phase='regional')
            if full:
                c.execute(LOCAL.replace('TABLE products', 'TABLE local.products'))
            if refresh_extras:
                c.execute('DELETE FROM local.products')
                c.execute(f'INSERT INTO local.products SELECT {COLUMNS} FROM main.products WHERE regional=1')
            else:
                c.execute('DELETE FROM local.products WHERE ean IN touched')
                c.execute(f'INSERT INTO local.products SELECT {COLUMNS} FROM main.products WHERE regional=1 AND ean IN touched')
            c.commit()
            self.save(phase='validate')
            check(c)
            if c.execute('PRAGMA local.quick_check').fetchone()[0] != 'ok':
                raise LocalizedError('err_regional_corrupt')
            counts = c.execute('SELECT (SELECT count(*) FROM main.products),(SELECT count(*) FROM local.products)').fetchone()
        state = dict(generation=gen, checkpoint=cursor if official else None, snapshot_version=version if official else None,
                     full_time=now if full else m['full_time'], extras_time=now if refresh_extras else m['extras_time'],
                     world_count=counts[0], count=counts[1], config=config)
        if official and m.get('checkpoint') and (cursor or 0) < m['checkpoint']:
            raise LocalizedError('err_incomplete_recovery')
        for published in (world, regional):
            with published.open('rb+') as f:
                os.fsync(f.fileno())
        sync_dir(folder)
        with self.guard:
            durable_json(self.manifest, state)
            self.world, self.target = world, regional
        if full and official:
            cached.unlink(missing_ok=True)
        self.save(phase='ready', sources_done=['food', *[k for k,v in self.extra.items() if v]],
                  last_success=int(time.time()), added=added, changed=changed, downloaded=downloaded, note=reason)

    def update(self, mode='full'):
        if not self.lock.acquire(False):
            return False
        try:
            self.missing_code = 0
            self.save(last_attempt=int(time.time()), missing_code=0, phase='prepare', error=None, note='', added=0, changed=0,
                      downloaded=0, deltas_done=0, deltas_total=0, sources_done=[], mode=mode)
            try:
                self.build(mode)
            except feed.Gap:
                # File expired between the index and GET. Refresh from a pinned snapshot.
                self.build('recovery')
            return True
        except Exception as exc:
            # Our own errors are stored as message keys (rendered in the reader's
            # language); anything else keeps its original text.
            self.save(phase='error', error=exc.stored() if isinstance(exc, LocalizedError) else {'text': str(exc)[:500]})
            return False
        finally:
            try:
                with self.guard:
                    self.clean({self.active().get('generation')})
            finally:
                self.lock.release()

    def run(self):
        while not self.stop.is_set():
            with self.guard:
                mode, self.pending = self.pending, None
                self.wake.clear()
            state = self.status()
            now = time.time()
            delay = self.interval if self.url == URL else self.extra_interval
            if state.get('phase') == 'error':
                delay = min(delay, 3600)
            if mode or self.enabled and now - state.get('last_attempt', 0) >= delay:
                self.update(mode or 'incremental')
            self.wake.wait(30)

