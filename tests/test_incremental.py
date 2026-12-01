# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
import gzip
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError

import pytest
import catalog_update as sync
import off_feed as feed


def archive(path, records):
    with gzip.open(path, 'wt', encoding='utf-8') as stream:
        for r in records:
            stream.write(json.dumps(r) + '\n')


def row(name, t, code='80025825', country='en:italy'):
    return dict(code=code, product_name=name, countries_tags=[country], last_modified_t=t)


def contents(path):
    with closing(sqlite3.connect(path)) as c:
        return dict(c.execute('SELECT ean,name FROM products'))


@pytest.fixture
def setup_feed(tmp_path, monkeypatch):
    folder = tmp_path / 'data'
    folder.mkdir()
    u = sync.CatalogUpdater(folder)
    start = int(time.time()) - 100
    file = tmp_path / 'base.gz'
    archive(file, [row('Base', start + 8), row('Estero', start, '8053369400273', 'en:france')])
    spans = [(start, start + 10)]
    base = [file.as_uri(), 'revision-a', start]
    monkeypatch.setattr(feed, 'snapshot', lambda: tuple(base))
    monkeypatch.setattr(feed, 'index', lambda: spans.copy())
    monkeypatch.setattr(feed, 'DELTA', tmp_path.as_uri() + '/')
    u.extra = {}
    def delta(a,b,records):
        path = tmp_path / f'openfoodfacts_products_{a}_{b}.json.gz'
        archive(path, records)
        return path
    delta(*spans[0], [row('Precedente', start+3)])
    assert u.update()
    assert contents(u.target) == {'80025825':'Base'}
    return u, start, spans, base, delta


def test_replay_restart_and_region(setup_feed):
    u,t,spans,base,delta = setup_feed
    spans.append((t+10,t+20))
    delta(*spans[-1], [row('Trasferito', t+12, country='en:france'),
                        row('Locale', t+15, '8053369400273'), row('Nuovo', t+16, '42208310')])
    u = sync.CatalogUpdater(u.data)
    u.extra = {}
    assert u.update('incremental')
    assert contents(u.target) == {'8053369400273':'Locale','42208310':'Nuovo'}
    assert contents(u.world)['80025825'] == 'Trasferito'
    generation = u.active()
    assert generation['checkpoint']==t+20
    assert u.update('incremental') and generation==u.active()


def test_invalid_archive_and_interrupted_publication(setup_feed, monkeypatch):
    u,t,spans,base,delta = setup_feed
    before = u.active()
    spans.append((t+10,t+20))
    path = delta(*spans[-1],[row('Dopo',t+14)])
    path.write_bytes(path.read_bytes()[:-5])
    assert not u.update('incremental') and u.active()==before
    delta(*spans[-1],[row('Dopo',t+14)])
    with monkeypatch.context() as patch:
        def fail(*args): raise OSError('interruzione prima della pubblicazione')
        patch.setattr(sync,'durable_json',fail)
        assert not u.update('incremental') and u.active()==before
    assert contents(u.target)['80025825']=='Base'
    assert u.update('incremental') and contents(u.target)['80025825']=='Dopo'


def test_gap_and_recovery(setup_feed):
    u,t,spans,base,delta = setup_feed
    before=u.active()
    spans[:]=[(t+30,t+40)]
    delta(*spans[0],[row('Ripreso',t+35)])
    assert u.update('incremental') and u.active()==before
    assert u.status()['phase']=='waiting'
    base[1:] = ['revision-b',t+31]
    assert u.update('incremental')
    assert u.active()['checkpoint']==t+40 and contents(u.world)['80025825']=='Ripreso'


def test_missing_remote_file(setup_feed, monkeypatch):
    u,t,spans,base,delta=setup_feed
    spans.append((t+10,t+20))
    download=u.download
    def get(url,path):
        if f'_{t+20}.json.gz' in url:
            raise HTTPError(url,404,'retired',{},None)
        download(url,path)
    monkeypatch.setattr(u,'download',get)
    base[1:] = ['revision-b',t+20]
    assert u.update('incremental') and u.active()['snapshot_version']=='revision-b'


def test_secondary_overlap(setup_feed,tmp_path):
    u,t,spans,base,delta=setup_feed
    p=tmp_path/'beauty.tsv'
    p.write_text('code\tproduct_name\tcountries_tags\n80025825\tCrema\ten:italy\n')
    u.extra={'beauty':p.as_uri()}
    assert u.update()
    spans.append((t+10,t+20))
    delta(*spans[-1],[row('Cibo estero',t+15,country='en:france')])
    assert u.update('incremental') and contents(u.target)['80025825']=='Cibo estero'
    spans.append((t+20,t+30))
    delta(*spans[-1],[row('',t+25)])
    assert u.update('incremental') and contents(u.target)['80025825']=='Crema'


def test_version_pinning_and_index_validation(monkeypatch):
    xml = b'<ListVersionsResult><Version><Key>openfoodfacts-products.jsonl.gz</Key><VersionId>a+b</VersionId><IsLatest>true</IsLatest><ETag>x</ETag><Size>9</Size></Version><Version><Key>openfoodfacts-products.jsonl.gz</Key><ETag>y</ETag><LastModified>2026-01-01T00:00:00Z</LastModified></Version></ListVersionsResult>'
    monkeypatch.setattr(feed,'metadata',lambda _:xml)
    url,version,bound=feed.snapshot()
    assert url.endswith('a%2Bb') and bound==1767225599
    monkeypatch.setattr(feed,'metadata',lambda _:b'openfoodfacts_products_20_30.json.gz\nopenfoodfacts_products_10_20.json.gz')
    assert feed.chain(feed.index(),15)==[(10,20),(20,30)]
    with pytest.raises(feed.Gap): feed.chain(feed.index(),9)
    monkeypatch.setattr(feed,'metadata',lambda _:b'bad')
    with pytest.raises(ValueError): feed.index()


def test_pinned_client_download(setup_feed, monkeypatch):
    import app
    u,t,spans,base,delta=setup_feed
    monkeypatch.setattr(app,'updater',u)
    old=u.world.read_bytes()
    response=app.catalog_download('world','test')
    old_version=app.catalog_info('world','test')['version']
    spans.append((t+10,t+20))
    delta(*spans[-1],[row('Versione successiva',t+14)])
    assert u.update('incremental') and old_version!=app.catalog_info('world','test')['version']
    import asyncio
    async def body():
        return b''.join([chunk async for chunk in response.body_iterator])
    assert asyncio.run(body())==old
    assert response.headers['X-Catalog-Version']==old_version

