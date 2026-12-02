# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
"""Faster catalog import (0.9.1): same records and same database as before."""
import gzip
import json
import sqlite3
from contextlib import closing

import pytest

import catalog_update as cu
import off_feed as feed
from i18n import LocalizedError

LINES = [
    {'_id': '8001234567897', 'code': '8001234567897', 'product_name': 'Latte', 'product_name_it': 'Latte intero',
     'lang': 'it', 'brands': 'Stalla', 'countries_tags': ['en:italy'], 'quantity': '1 l', 'categories': 'Latte',
     'last_modified_t': 1700000001, 'nutriments': {'energy': 64}, 'images': {'1': {'sizes': {'100': {'h': 1}}}},
     'ingredients': [{'id': 'en:milk', 'product_name': 'NOT THIS'}]},
    {'code': '', '_id': '', 'product_name': 'senza codice'},
    {'code': 8001234567897, 'product_name': ['x'], 'quantity': 500, 'categories': ['a'], 'countries_tags': 'en:italy,en:france',
     'last_modified_t': None, 'brands': None, 'product_name_it': None, 'lang': None},
    {'code': '4006381333931', 'product_name': [{'lang': 'de', 'text': 'Stift'}, {'lang': 'it', 'text': 'Matita'}],
     'lang': 'de', 'countries_tags': ['en:germany'], 'last_modified_t': 1700000002, 'extra': {'deep': [1, {'code': 'NO'}]}},
    {'code': '4006381333931', 'product_name': 'Matita nuova', 'lang': 'it', 'countries_tags': ['en:italy'],
     'last_modified_t': 1700000003, 'product_name_it': 'A \"quoted\" è name'},
]


def write(tmp_path, lines, name='export.jsonl.gz'):
    path = tmp_path / name
    with gzip.open(path, 'wb') as f:
        for line in lines:
            f.write((line if isinstance(line, bytes) else json.dumps(line).encode()) + b'\n')
    return path


def test_fast_records_match_stdlib(tmp_path, monkeypatch):
    path = write(tmp_path, LINES)
    fast = list(feed.records(path))
    monkeypatch.setattr(feed, 'msgspec', None)
    slow = list(feed.records(path))
    assert fast == slow and len(fast) == len(LINES)
    assert all(set(r) == set(feed.FIELDS) for r in fast)
    countries = {'en:italy'}
    full = [json.loads(json.dumps(x)) for x in LINES]
    assert [cu.product(r, 'food', countries) for r in fast] == [cu.product(r, 'food', countries) for r in full]


@pytest.mark.parametrize('fast', [True, False])
def test_records_refuse_non_objects(tmp_path, monkeypatch, fast):
    if not fast:
        monkeypatch.setattr(feed, 'msgspec', None)
    with pytest.raises(LocalizedError):
        list(feed.records(write(tmp_path, [LINES[0], b'[1, 2]'])))


def test_fast_records_refuse_broken_json(tmp_path):
    with pytest.raises(LocalizedError):
        list(feed.records(write(tmp_path, [b'{"code": "1",'])))


def build(tmp_path, monkeypatch, batch, name):
    """Full import of the same export, written row by row (batch=1) or in blocks."""
    monkeypatch.setattr(cu, 'BATCH', batch)
    (tmp_path / name).mkdir()
    u = cu.CatalogUpdater(tmp_path / name)
    db = tmp_path / (name + '.sqlite')
    lines = LINES * 3 + [dict(LINES[0], last_modified_t=1600000000, product_name_it='Più vecchio')]  # older duplicate loses
    with closing(sqlite3.connect(db)) as c:
        cu.tune(c)
        c.executescript(cu.SCHEMA)
        u.ingest_source(c, feed.records(write(tmp_path, lines, name + '.gz')), 'food', {'en:italy'})
        u.ingest_source(c, iter([{'code': '4006381333931', 'product_name': 'Cosmetico', 'countries_tags': ['en:italy']}]),
                        'beauty', {'en:italy'})
        c.commit()
        return (list(c.execute('SELECT * FROM food ORDER BY ean')), list(c.execute('SELECT * FROM extras ORDER BY ean')),
                list(c.execute('SELECT * FROM products ORDER BY ean')))


def test_batched_writes_give_the_same_catalog(tmp_path, monkeypatch):
    one = build(tmp_path, monkeypatch, 1, 'one')
    many = build(tmp_path, monkeypatch, 5000, 'many')
    assert one == many
    food = {r[0]: r for r in one[0]}
    assert food['8001234567897'][1] == 'Stalla – Latte intero'          # older duplicate did not win
    assert food['4006381333931'][1] == 'A "quoted" è name'
