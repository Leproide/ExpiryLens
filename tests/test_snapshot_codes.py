# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
import gzip
import json
import sqlite3
import time
from contextlib import closing

import catalog_update as sync
import off_feed as feed


def test_pinned_snapshot_survives_failed_build_and_skips_unusable_records(tmp_path,monkeypatch):
    data=tmp_path/'data'
    data.mkdir()
    updater=sync.CatalogUpdater(data)
    source=tmp_path/'source.gz'
    now=int(time.time())
    with gzip.open(source,'wt') as stream:
        for fields in [{}, {'code':None,'last_modified_t':'bad'}, {'code':'','_id':'80025825','product_name':'Panna','last_modified_t':now}]:
            print(json.dumps(fields),file=stream)
    monkeypatch.setattr(feed,'snapshot',lambda:(source.as_uri(),'revision',now))
    monkeypatch.setattr(feed,'index',lambda:[(now-60,now)])
    aux=tmp_path/'beauty.tsv'
    aux.write_text('invalid')
    updater.extra={'beauty':aux.as_uri()}
    assert not updater.update()
    assert not updater.active()
    assert len(list(updater.root.glob('snapshot-*.gz')))==1
    source.unlink()  # The retry can only succeed from the completed cached download.
    aux.write_text('code\tproduct_name\tcountries_tags\n42208310\tCrema\ten:italy\n')
    assert updater.update()
    assert updater.status()['missing_code']==2
    assert not list(updater.root.glob('snapshot-*.gz'))
    with closing(sqlite3.connect(updater.world)) as db:
        assert db.execute("SELECT name FROM products WHERE ean='80025825'").fetchone()==('Panna',)


def test_bad_record_type_still_rejected(tmp_path):
    import pytest
    f=tmp_path/'bad.gz'
    with gzip.open(f,'wt') as s:s.write('[]\n')
    with pytest.raises(ValueError):list(feed.records(f))

