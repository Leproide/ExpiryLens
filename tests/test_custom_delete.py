# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
import sqlite3
from contextlib import closing

import pytest
from fastapi import HTTPException
from starlette.requests import Request


def test_remove_override_and_sync(monkeypatch,tmp_path):
    import app as server

    path=tmp_path/'inventory.sqlite'
    # Copy only the empty test schema into the isolated inventory.
    with server.db() as template, closing(sqlite3.connect(path)) as dest:
        for (ddl,) in template.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            dest.execute(ddl)
    monkeypatch.setattr(server,'DB',path)
    monkeypatch.setattr(server,'updater',server.CatalogUpdater(tmp_path))
    code='4006381333931'
    auth=Request({'type':'http','headers':[(b'x-expirylens',b'1')]})
    missing_header=Request({'type':'http','headers':[]})
    p=server.Product(ean=code,name='Nome errato')
    server.add_product(p,auth)
    with server.db() as c:
        c.execute("INSERT INTO devices VALUES('del-test','test','test-token',0)")
        c.execute("INSERT INTO items VALUES('del-test',?,'Confezione originale','2027-01-01','Dispensa','unknown',0)",(code,))
    with pytest.raises(HTTPException) as denied:
        server.delete_product(code,missing_header)
    assert denied.value.status_code==403
    assert server.lookup(code,'del-test')['name']==p.name
    assert server.delete_product(code,auth)['removed']
    assert not server.delete_product(code,auth)['removed']
    snapshot=server.sync(server.Sync(ops=[]),'del-test')
    assert code in snapshot['removed_products']
    assert code not in {r['ean'] for r in snapshot['products']}
    assert any(r['id']=='del-test' and r['name']=='Confezione originale' for r in snapshot['items'])
    with pytest.raises(HTTPException) as missing:
        server.lookup(code,'del-test')
    assert missing.value.status_code==404
    world,_=server.updater.paths({})
    with closing(sqlite3.connect(world)) as c, c:
        c.execute('CREATE TABLE products(ean TEXT PRIMARY KEY,name TEXT)')
        c.execute('INSERT INTO products VALUES(?,?)',(code,'Nome catalogo'))
    assert server.lookup(code,'del-test')['name']=='Nome catalogo'
    server.add_product(server.Product(ean=code,name='Nome corretto'),auth)
    assert server.lookup(code,'del-test')['name']=='Nome corretto'
    assert code not in server.sync(server.Sync(ops=[]),'del-test')['removed_products']

