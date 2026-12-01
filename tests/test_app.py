# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
import os,tempfile,sys,json,base64
from pathlib import Path
from fastapi.testclient import TestClient
from app import app,db,CATALOG
client=TestClient(app);admin=('admin','test-password-12345');hdr={'X-ExpiryLens':'1'}
def enroll(name):
    p=client.post('/admin/pair',auth=admin,headers=hdr);assert p.status_code==200
    code=json.loads(p.json()['payload'])['code']; r=client.post('/api/pair',json={'code':code,'name':name});assert r.status_code==200
    assert client.post('/api/pair',json={'code':code,'name':'reuse'}).status_code==400
    return r.json()
def sync(d,ops=[]):return client.post('/api/sync',headers={'Authorization':'Bearer '+d['token']},json={'ops':ops})
def test_shared_inventory():
    a,b=enroll('A'),enroll('B');item={'id':'item1','ean':'80025825','name':'Panna','expiry':'2026-12-15','location':'Frigo','kind':'expiry'};op={'id':'op1','action':'add','item_id':'item1','item':item}
    assert sync(a,[op]).json()['items']==[item]
    assert sync(a,[op]).json()['items']==[item]
    assert sync(b).json()['items']==[item]
    assert sync(b,[{'id':'op2','action':'delete','item_id':'item1'}]).json()['items']==[]
    assert sync(a,[{'id':'op3','action':'add','item_id':'item1','item':item}]).json()['items']==[]
    assert client.delete('/admin/devices/'+b['id'],auth=admin,headers=hdr).status_code==200
    assert sync(b).status_code==401
    assert client.get('/api/catalog/80025825',headers={'Authorization':'Bearer '+a['token']}).json()['name']=='Panna'
def test_auth_and_csrf():
    assert client.get('/').status_code==200
    assert client.get('/admin/state').status_code==401
    assert client.post('/admin/pair',auth=admin).status_code==403
    assert client.post('/api/sync',json={'ops':[]}).status_code==401
    assert client.get('/health').json()['status']=='ok'
def test_expired_pair():
    p=client.post('/admin/pair',auth=admin,headers=hdr).json();code=json.loads(p['payload'])['code']
    with db() as c:c.execute('UPDATE pairings SET expires=0')
    assert client.post('/api/pair',json={'code':code,'name':'expired'}).status_code==400
def test_catalog_lookup(tmp_path):
    import sqlite3
    from contextlib import closing
    out=tmp_path/'catalog.sqlite'
    with closing(sqlite3.connect(out)) as c, c:
        c.execute('CREATE TABLE products(ean TEXT PRIMARY KEY,name TEXT NOT NULL) WITHOUT ROWID')
        c.execute("INSERT INTO products VALUES('80025825','Chef – Panna test')")
    CATALOG.write_bytes(out.read_bytes());a=enroll('Catalog test')
    assert client.get('/api/catalog/80025825',headers={'Authorization':'Bearer '+a['token']}).json()['name']=='Chef – Panna test'

def test_automatic_catalog_update_and_failed_refresh(tmp_path):
    import gzip,sqlite3
    from catalog_update import CatalogUpdater
    source=tmp_path/'fixture.csv.gz';folder=tmp_path/'data';folder.mkdir()
    with gzip.open(source,'wt') as f:f.write('code\tproduct_name\tbrands\tcountries_tags\n80025825\tPanna\tChef\ten:italy\n8053369400273\tEstero\t\ten:france\n')
    updater=CatalogUpdater(folder);updater.url=source.as_uri();updater.extra={};updater.countries='en:italy'
    assert updater.update();assert updater.status()['count']==1
    old=updater.target.read_bytes()
    with gzip.open(source,'wt') as f:f.write('bad data')
    assert not updater.update();assert updater.target.read_bytes()==old;assert updater.status()['error']
    assert not (folder/'catalog-download.csv.gz').exists()

def test_manual_catalog_sync_and_download():
    a,b=enroll('manual A'),enroll('manual B');auth={'Authorization':'Bearer '+a['token']}
    op={'id':'custom-op-1','action':'product','item_id':'20570255','product':{'ean':'20570255','name':'Pasta personalizzata'}}
    assert sync(a,[op]).status_code==200
    assert sync(b).json()['products']==[op['product']]
    assert client.get('/api/catalog/20570255',headers={'Authorization':'Bearer '+b['token']}).json()['name']=='Pasta personalizzata'
    assert client.post('/admin/products',auth=admin,headers=hdr,json={'ean':'80025825','name':'Nome corretto'}).status_code==200
    assert client.get('/api/catalog/80025825',headers=auth).json()['name']=='Nome corretto'
    assert client.post('/admin/products',auth=admin,json={'ean':'80025825','name':'X'}).status_code==403
    info=client.get('/api/catalog-info',headers=auth).json();res=client.get('/api/catalog-download',headers=auth)
    assert res.status_code==200 and res.content==CATALOG.read_bytes()
    assert res.headers['X-Catalog-Version']==info['version'] and len(res.content)==info['size']
    assert client.get('/api/catalog-download').status_code==401

def test_catalog_scheduler_first_start(tmp_path):
    import gzip,time
    from catalog_update import CatalogUpdater
    source=tmp_path/'fixture.csv.gz';folder=tmp_path/'data';folder.mkdir()
    with gzip.open(source,'wt') as f:f.write('code\tproduct_name\tbrands\tcountries_tags\n80025825\tPanna\tChef\ten:italy\n')
    updater=CatalogUpdater(folder);updater.enabled=True;updater.url=source.as_uri();updater.extra={};updater.countries='en:italy';updater.start()
    try:
        until=time.monotonic()+3
        while time.monotonic()<until and not updater.status().get('last_success'):time.sleep(.02)
        assert updater.status().get('last_success') and updater.target.exists()
    finally:updater.close();updater.thread.join(1)

def test_world_regional_three_sources_and_rollback(tmp_path):
    import gzip,sqlite3
    from catalog_update import CatalogUpdater
    from app import WORLD
    folder=tmp_path/'data';folder.mkdir()
    def fixture(name,lines):
        p=tmp_path/(name+'.csv.gz')
        with gzip.open(p,'wt') as f:f.write('code\tproduct_name\tbrands\tcountries_tags\n'+lines)
        return p
    food=fixture('food','80025825\tPanna\tChef\ten:italy\n8053369400273\tEstero\t\ten:france\n')
    beauty=fixture('beauty','42208310\tCrema\t\ten:italy\n')
    pet=fixture('petfood','20329204\tCrocchette\t\t\n')
    u=CatalogUpdater(folder);u.url=food.as_uri();u.extra={'beauty':beauty.as_uri(),'petfood':pet.as_uri()};u.countries='en:italy'
    assert u.update(); assert u.status()['world_count']==4; assert u.status()['count']==2
    with sqlite3.connect(u.world) as c: assert dict(c.execute('SELECT ean,source FROM products'))=={'80025825':'food','8053369400273':'food','42208310':'beauty','20329204':'petfood'}
    with sqlite3.connect(u.target) as c: assert {r[0] for r in c.execute('SELECT ean FROM products')}=={'80025825','42208310'}
    old=(u.world.read_bytes(),u.target.read_bytes());pet.write_bytes(b'bad')
    assert not u.update();assert (u.world.read_bytes(),u.target.read_bytes())==old
    WORLD.write_bytes(old[0]);CATALOG.write_bytes(old[1]);a=enroll('world test');auth={'Authorization':'Bearer '+a['token']}
    assert client.get('/api/catalog/8053369400273',headers=auth).json()['name']=='Estero'
    assert client.get('/api/catalog/20329204',headers=auth).json()['name']=='Crocchette'
    assert client.post('/admin/products',auth=admin,headers=hdr,json={'ean':'80025825','name':'Nome corretto'}).status_code==200
    assert client.get('/api/catalog/80025825',headers=auth).json()['name']=='Nome corretto'
    for scope,path in [('regional',CATALOG),('world',WORLD)]:
        info=client.get('/api/catalog-info',params={'scope':scope},headers=auth).json()
        res=client.get('/api/catalog-download',params={'scope':scope},headers=auth)
        assert res.content==path.read_bytes() and info['version']==res.headers['X-Catalog-Version']
    assert client.get('/api/catalog-download?scope=bad',headers=auth).status_code==400
    assert client.get('/api/catalog-download?scope=world').status_code==401

def test_parquet_names_and_import(tmp_path):
    import pytest
    from catalog_update import localized,CatalogUpdater
    assert localized([{'lang':'main','text':'Milk'},{'lang':'it','text':'Latte'}],'en')=='Latte'
    pa=pytest.importorskip('pyarrow');pq=pytest.importorskip('pyarrow.parquet')
    p=tmp_path/'food.parquet';pq.write_table(pa.Table.from_pylist([{'code':'80025825','product_name':[{'lang':'main','text':'Milk'},{'lang':'it','text':'Latte'}],'brands':'','countries_tags':['en:italy'],'lang':'en'}]),p)
    folder=tmp_path/'data';folder.mkdir();u=CatalogUpdater(folder);u.url=p.as_uri();u.extra={};assert u.update()
    import sqlite3
    with sqlite3.connect(u.world) as c: assert c.execute('SELECT name FROM products').fetchone()[0]=='Latte'

def test_web_session():
    browser=TestClient(app,base_url='https://testserver')
    assert browser.post('/admin/login',json={'username':'admin','password':'wrong'},headers=hdr).status_code==401
    assert browser.post('/admin/login',json={'username':'admin','password':'test-password-12345'},headers=hdr).status_code==200
    assert browser.get('/admin/state').status_code==200
    assert browser.post('/admin/logout',headers=hdr).status_code==200
    assert browser.get('/admin/state').status_code==401

def test_progress_reporting(tmp_path):
    from catalog_update import CatalogUpdater
    folder=tmp_path/'data';folder.mkdir();source=tmp_path/'fixture.tsv'
    source.write_text('code\tproduct_name\tbrands\tcountries_tags\n80025825\tPanna\tChef\ten:italy\n')
    u=CatalogUpdater(folder);u.url=source.as_uri();u.extra={};history=[];save=u.save
    def record(**changes):
        save(**changes);history.append(u.status())
    u.save=record
    assert u.update()
    assert any(s.get('phase')=='download:food' and s.get('bytes_done')==source.stat().st_size for s in history)
    assert any(s.get('phase')=='conversion:food' and s.get('rows_done')==1 and s.get('accepted')==1 for s in history)
    assert u.status()['phase']=='ready'


def test_console_headers_and_language():
    r=client.get('/')
    assert 'script-src \'self\'' in r.headers['content-security-policy'] and r.headers['x-frame-options']=='DENY'
    assert '{{' not in r.text and client.get('/console.js').status_code==200
    it=client.get('/admin/state',headers={'Accept-Language':'it-IT,it;q=0.9'}).json()['detail']
    en=client.get('/admin/state',headers={'X-ExpiryLens-Lang':'en'}).json()['detail']
    assert it!=en and 'sessione' in it


def test_session_pairing_needs_password_again():
    browser=TestClient(app,base_url='https://testserver')
    assert browser.post('/admin/login',json={'username':'admin','password':'test-password-12345'},headers=hdr).status_code==200
    assert browser.post('/admin/pair',json={'password':'wrong-password'},headers=hdr).status_code==403
    assert browser.post('/admin/pair',headers=hdr).status_code==403
    assert browser.post('/admin/pair',json={'password':'test-password-12345'},headers=hdr).status_code==200
    events=[e['event'] for e in browser.get('/admin/system').json()['audit']]
    assert 'pair_code_issued' in events and 'login' in events


def test_bruteforce_limit():
    import app as server
    server.attempts.failures.clear()
    browser=TestClient(app)
    codes=[browser.post('/admin/login',json={'username':'admin','password':'x'*12},headers=hdr).status_code for _ in range(12)]
    assert codes[:10]==[401]*10 and codes[-1]==429
    assert browser.post('/admin/login',json={'username':'admin','password':'test-password-12345'},headers=hdr).status_code==429
    server.attempts.failures.clear()


def test_changed_credentials_revoke_sessions_and_codes(monkeypatch):
    import app as server
    with db() as c:
        c.execute("INSERT INTO admin_sessions VALUES('s',?)",(2**31,));c.execute("INSERT INTO pairings VALUES('p',?)",(2**31,))
    monkeypatch.setattr(server,'PASSWORD','another-password-123')
    server.init_db()
    with db() as c:
        assert not c.execute('SELECT 1 FROM admin_sessions').fetchone() and not c.execute('SELECT 1 FROM pairings').fetchone()
        assert c.execute("SELECT 1 FROM audit WHERE event='credentials_changed'").fetchone()
    monkeypatch.setattr(server,'PASSWORD','test-password-12345');server.init_db()


def test_update_endpoints_disabled_outside_container():
    s=client.get('/admin/system',auth=admin).json()
    assert s['update']['enabled'] is False
    assert client.post('/admin/update/check',auth=admin,headers=hdr).status_code==400
    assert client.post('/admin/update/upload',auth=admin,headers={**hdr,'Content-Type':'application/zip'},content=b'PK').status_code==400
    assert client.post('/admin/update/install',auth=admin,headers=hdr,json={'password':'x','version':'1.0.0','sha256':'0'*64}).status_code==400
