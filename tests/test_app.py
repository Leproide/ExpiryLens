# ExpiryLens tests - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
import os,tempfile,sys,json,base64
from pathlib import Path
from fastapi.testclient import TestClient
from types import SimpleNamespace
import totp
from app import app,db,CATALOG
PW='test-password-12345';hdr={'X-ExpiryLens':'1'}
# Deterministic TOTP: a fake clock that moves one step for every code issued,
# so each login uses a code never seen before (replay protection stays on).
SECRET=totp.new_secret();CLOCK=[1_800_000_000.0]
totp.time=SimpleNamespace(time=lambda: CLOCK[0])
def otp():
    CLOCK[0]+=totp.STEP;return totp.hotp(SECRET,totp.step())
with db() as c:
    c.execute("INSERT INTO meta VALUES('totp_secret',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(SECRET,))
    c.execute("DELETE FROM meta WHERE key='totp_last'")
def login(base_url='https://testserver'):
    b=TestClient(app,base_url=base_url)
    r=b.post('/admin/login',json={'username':'admin','password':PW,'otp':otp()},headers=hdr);assert r.status_code==200,r.text
    return b
client=login();anon=TestClient(app)
def enroll(name):
    p=login().post('/admin/pair',json={'password':PW},headers=hdr);assert p.status_code==200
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
    assert client.delete('/admin/devices/'+b['id'],headers=hdr).status_code==200
    assert sync(b).status_code==401
    assert client.get('/api/catalog/80025825',headers={'Authorization':'Bearer '+a['token']}).json()['name']=='Panna'
def test_update_item():
    a,b=enroll('upd A'),enroll('upd B')
    item={'id':'upd1','ean':'80025825','name':'Panna','expiry':'2026-12-15','location':'Frigo','kind':'expiry'}
    r=sync(a,[{'id':'upd-op1','action':'add','item_id':'upd1','item':item}]);assert 'update' in r.json()['features']
    # Name, EAN and kind in an update are ignored: only expiry and location change.
    changed=dict(item,expiry='2027-01-31',location='Freezer',name='Altro',ean='',kind='unknown')
    op={'id':'upd-op2','action':'update','item_id':'upd1','item':changed}
    expected=dict(item,expiry='2027-01-31',location='Freezer')
    assert [i for i in sync(a,[op]).json()['items'] if i['id']=='upd1']==[expected]
    # Idempotent: the same op id is not applied twice, even with other content.
    assert [i for i in sync(a,[dict(op,item=dict(changed,location='Cantina'))]).json()['items'] if i['id']=='upd1']==[expected]
    assert [i for i in sync(b).json()['items'] if i['id']=='upd1']==[expected]
    # A consumed item is not brought back by a late update from another phone.
    assert sync(b,[{'id':'upd-op3','action':'delete','item_id':'upd1'}]).status_code==200
    late={'id':'upd-op4','action':'update','item_id':'upd1','item':dict(changed,location='Dispensa')}
    assert not [i for i in sync(a,[late]).json()['items'] if i['id']=='upd1']
    # Unknown id: nothing is created.
    ghost={'id':'upd-op5','action':'update','item_id':'ghost','item':dict(item,id='ghost')}
    assert not [i for i in sync(a,[ghost]).json()['items'] if i['id']=='ghost']
    # Malformed updates are refused as a whole batch, before any change.
    for bad in ({'id':'upd-op6','action':'update','item_id':'upd1'},
                {'id':'upd-op7','action':'update','item_id':'other','item':item},
                {'id':'upd-op8','action':'update','item_id':'upd1','item':dict(item,expiry='2027-02-30')},
                {'id':'upd-op9','action':'update','item_id':'upd1','item':dict(item,location='x'*101)}):
        assert sync(a,[bad]).status_code==422
def test_auth_and_csrf():
    assert client.get('/').status_code==200
    assert anon.get('/admin/state').status_code==401
    assert client.post('/admin/pair',json={'password':PW}).status_code==403
    assert client.post('/api/sync',json={'ops':[]}).status_code==401
    assert client.get('/health').json()['status']=='ok'
def test_expired_pair():
    p=client.post('/admin/pair',json={'password':PW},headers=hdr).json();code=json.loads(p['payload'])['code']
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
    assert client.post('/admin/products',headers=hdr,json={'ean':'80025825','name':'Nome corretto'}).status_code==200
    assert client.get('/api/catalog/80025825',headers=auth).json()['name']=='Nome corretto'
    assert client.post('/admin/products',json={'ean':'80025825','name':'X'}).status_code==403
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
    assert client.post('/admin/products',headers=hdr,json={'ean':'80025825','name':'Nome corretto'}).status_code==200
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
    assert browser.post('/admin/login',json={'username':'admin','password':'wrong','otp':otp()},headers=hdr).status_code==401
    assert browser.post('/admin/login',json={'username':'admin','password':PW,'otp':otp()},headers=hdr).status_code==200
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
    it=anon.get('/admin/state',headers={'Accept-Language':'it-IT,it;q=0.9'}).json()['detail']
    en=anon.get('/admin/state',headers={'X-ExpiryLens-Lang':'en'}).json()['detail']
    assert it!=en and 'sessione' in it


def test_session_pairing_needs_password_again():
    browser=login('https://testserver')
    assert browser.post('/admin/pair',json={'password':'wrong-password'},headers=hdr).status_code==403
    assert browser.post('/admin/pair',headers=hdr).status_code==403
    assert browser.post('/admin/pair',json={'password':'test-password-12345'},headers=hdr).status_code==200
    events=[e['event'] for e in browser.get('/admin/system').json()['audit']]
    assert 'pair_code_issued' in events and 'login' in events


def test_bruteforce_limit():
    import app as server
    server.attempts.failures.clear()
    browser=TestClient(app)
    codes=[browser.post('/admin/login',json={'username':'admin','password':'x'*12,'otp':otp()},headers=hdr).status_code for _ in range(12)]
    assert codes[:10]==[401]*10 and codes[-1]==429
    assert browser.post('/admin/login',json={'username':'admin','password':PW,'otp':otp()},headers=hdr).status_code==429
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
    client=login()  # test_changed_credentials revokes the module session
    s=client.get('/admin/system').json()
    assert s['update']['enabled'] is False
    assert client.post('/admin/update/check',headers=hdr).status_code==400
    assert client.post('/admin/update/upload',headers={**hdr,'Content-Type':'application/zip'},content=b'PK').status_code==400
    assert client.post('/admin/update/install',headers=hdr,json={'password':PW,'version':'1.0.0','sha256':'0'*64}).status_code==400


# ---- 0.9.0: console second factor (TOTP) and device compatibility ----

def basic(user='admin',password=PW):
    return {**hdr,'Authorization':'Basic '+base64.b64encode(f'{user}:{password}'.encode()).decode()}


def test_password_without_valid_otp_is_refused():
    import app as server
    server.attempts.failures.clear()
    b=TestClient(app,base_url='https://testserver')
    assert b.post('/admin/login',json={'username':'admin','password':PW},headers=hdr).status_code==401
    assert b.post('/admin/login',json={'username':'admin','password':PW,'otp':'000000'},headers=hdr).status_code==401
    assert b.post('/admin/login',json={'username':'admin','password':PW,'otp':'12345a'},headers=hdr).status_code==401
    # HTTP Basic with the right password opens nothing.
    for method,path in [('get','/admin/state'),('get','/admin/system'),('post','/admin/pair'),('get','/admin/products')]:
        assert getattr(b,method)(path,headers=basic()).status_code==401
    assert b.get('/admin/state').status_code==401
    server.attempts.failures.clear()


def test_valid_login_once_per_code_and_qr():
    import app as server
    server.attempts.failures.clear()
    code=otp()
    first=TestClient(app,base_url='https://testserver')
    assert first.post('/admin/login',json={'username':'admin','password':PW,'otp':code},headers=hdr).status_code==200
    second=TestClient(app,base_url='https://testserver')
    assert second.post('/admin/login',json={'username':'admin','password':PW,'otp':code},headers=hdr).status_code==401
    older=totp.hotp(SECRET,totp.step()-1)    # still inside the drift window, but older than the used one
    assert second.post('/admin/login',json={'username':'admin','password':PW,'otp':older},headers=hdr).status_code==401
    assert second.get('/admin/state').status_code==401
    qr=first.post('/admin/pair',json={'password':PW},headers=hdr)
    assert qr.status_code==200 and qr.json()['qr'].startswith('data:image/png;base64,')
    server.attempts.failures.clear()


def test_new_phone_pairs_with_the_qr_only():
    p=client_fresh().post('/admin/pair',json={'password':PW},headers=hdr).json()
    code=json.loads(p['payload'])['code']
    phone=TestClient(app)        # no cookie, no admin credentials
    r=phone.post('/api/pair',json={'code':code,'name':'Nuovo telefono'})
    assert r.status_code==200 and r.json()['token']
    assert phone.post('/api/pair',json={'code':code,'name':'di nuovo'}).status_code==400
    assert phone.post('/api/sync',headers={'Authorization':'Bearer '+r.json()['token']},json={'ops':[]}).status_code==200


def client_fresh():
    return login()


def test_device_token_is_not_an_admin_credential():
    d=enroll('token admin');bearer={**hdr,'Authorization':'Bearer '+d['token']}
    for method,path in [('get','/admin/state'),('get','/admin/devices'),('post','/admin/pair'),('get','/admin/system')]:
        assert getattr(anon,method)(path,headers=bearer).status_code==401
    assert anon.post('/admin/login',json={'username':'admin','password':d['token'],'otp':otp()},headers=hdr).status_code==401


def test_upgrade_from_08_keeps_devices_and_ends_sessions():
    """A database from 0.8.x: devices keep working, old console sessions and codes end."""
    import app as server
    d=enroll('paired before 0.9');bearer={'Authorization':'Bearer '+d['token']}
    item={'id':'pre09','ean':'80025825','name':'Latte','expiry':'2027-01-10','location':'Frigo','kind':'expiry'}
    assert client.post('/api/sync',headers=bearer,json={'ops':[{'id':'pre09-op','action':'add','item_id':'pre09','item':item}]}).status_code==200
    with db() as c:
        c.execute("DELETE FROM meta WHERE key='auth'")
        c.execute("INSERT INTO admin_sessions VALUES(?,?)",(server.digest('old-session'),2**31))
        c.execute("INSERT INTO pairings VALUES(?,?)",(server.digest('old-code-xxxxxxxxxxxxxxxx'),2**31))
        devices=c.execute('SELECT COUNT(*) FROM devices').fetchone()[0]
    server.init_db()
    with db() as c:
        assert not c.execute('SELECT 1 FROM admin_sessions WHERE token=?',(server.digest('old-session'),)).fetchone()
        assert not c.execute('SELECT 1 FROM pairings').fetchone()
        assert c.execute('SELECT COUNT(*) FROM devices').fetchone()[0]==devices
        assert c.execute("SELECT value FROM meta WHERE key='auth'").fetchone()[0]=='2'
        assert c.execute("SELECT 1 FROM audit WHERE event='auth_upgraded'").fetchone()
    old=TestClient(app,base_url='https://testserver');old.cookies.set('expiry_session','old-session')
    assert old.get('/admin/state').status_code==401
    phone=TestClient(app)
    r=phone.post('/api/sync',headers=bearer,json={'ops':[]})
    assert r.status_code==200 and any(i['id']=='pre09' for i in r.json()['items'])
    assert phone.get('/api/catalog/80025825',headers=bearer).status_code==200
    assert phone.get('/api/catalog-info',headers=bearer).status_code==200
    assert phone.post('/api/pair',json={'code':'old-code-xxxxxxxxxxxxxxxx','name':'x'}).status_code==400
    with db() as c:
        before=c.execute("SELECT COUNT(*) FROM audit WHERE event='auth_upgraded'").fetchone()[0]
    server.init_db()   # runs once: a second start changes nothing
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM audit WHERE event='auth_upgraded'").fetchone()[0]==before


def test_login_disabled_until_authenticator_configured(monkeypatch):
    import app as server
    with db() as c:
        c.execute("DELETE FROM meta WHERE key='totp_secret'")
    try:
        r=anon.post('/admin/login',json={'username':'admin','password':PW,'otp':'123456'},headers={**hdr,'X-ExpiryLens-Lang':'it'})
        assert r.status_code==503 and 'adminctl.py totp setup' in r.json()['detail'] and 'deploy.py update' not in r.json()['detail']
        # code updated from the console on an image older than 0.9.0: the image must be updated first
        monkeypatch.setattr(server.web_updater,'image_version','v0.8.1')
        r=anon.post('/admin/login',json={'username':'admin','password':PW,'otp':'123456'},headers=hdr)
        assert r.status_code==503 and 'deploy.py update' in r.json()['detail']
    finally:
        with db() as c:
            c.execute("INSERT INTO meta VALUES('totp_secret',?)",(SECRET,))


def test_login_page_starts_empty_with_project_link():
    page=anon.get('/').text;js=anon.get('/console.js').text
    import re
    for field in ('user','password','otp'):
        tag=re.search(r'<input id="%s"[^>]*>'%field,page).group(0)
        assert ' value=' not in tag
    assert 'autocomplete="username"' in page and 'autocomplete="one-time-code"' in page
    assert 'SELF-HOSTED' not in page+js and "'admin'" not in js
    assert 'href="https://github.com/Leproide/ExpiryLens"' in page
    assert 'ExpiryLens ti aiuta a tenere traccia dei prodotti e delle loro scadenze.' in js and 'ExpiryLens su GitHub' in js
    assert 'ExpiryLens helps you keep track of products and their expiry dates.' in js and 'ExpiryLens on GitHub' in js


def test_adminctl_setup_reset_status(tmp_path, monkeypatch, capsys):
    """Host command: confirm with a valid code, never reuse it, keep devices."""
    import sqlite3, adminctl
    from contextlib import closing
    import app as server
    enroll('kept by reset')
    with db() as src, closing(sqlite3.connect(tmp_path/'inventory.sqlite')) as dst:
        src.backup(dst)
    monkeypatch.setenv('DATA_DIR',str(tmp_path))
    def con(): return closing(sqlite3.connect(tmp_path/'inventory.sqlite'))
    with con() as c:
        devices=c.execute('SELECT COUNT(*) FROM devices').fetchone()[0]
        c.execute("DELETE FROM meta WHERE key IN ('totp_secret','totp_last')");c.execute("INSERT INTO admin_sessions VALUES('s',?)",(2**31,))
        c.execute("INSERT INTO pairings VALUES('p',?)",(2**31,));c.commit()
    assert adminctl.main(['totp','status'])==1          # not configured yet
    capsys.readouterr()
    assert adminctl.main(['totp','setup'],interactive=False)==2
    seeds=iter([totp.new_secret(),totp.new_secret()]);used=[]
    def fixed():
        used.append(next(seeds));return used[-1]
    monkeypatch.setattr(totp,'new_secret',fixed)
    answers=iter(['999999','__code__'])
    def ask(prompt=''):
        a=next(answers);return totp.hotp(used[-1],totp.step()) if a=='__code__' else a
    CLOCK[0]+=totp.STEP
    assert adminctl.main(['totp','setup'],ask=ask,interactive=True)==0
    out=capsys.readouterr().out
    with con() as c:
        meta=dict(c.execute("SELECT key,value FROM meta WHERE key LIKE 'totp_%'"))
        assert meta['totp_secret']==used[0] and int(meta['totp_last'])==totp.step()
        assert not c.execute('SELECT 1 FROM admin_sessions').fetchone() and not c.execute('SELECT 1 FROM pairings').fetchone()
        assert c.execute('SELECT COUNT(*) FROM devices').fetchone()[0]==devices
        detail=' '.join(r[0] for r in c.execute('SELECT detail FROM audit'))
        assert used[0] not in detail and c.execute("SELECT 1 FROM audit WHERE event='totp_configured'").fetchone()
    assert totp.match(used[0],totp.hotp(used[0],totp.step()),int(meta['totp_last'])) is None   # confirmation code consumed
    assert adminctl.main(['totp','setup'],interactive=True)==1                                 # already configured
    assert adminctl.main(['totp','reset'],ask=lambda p='':'no',interactive=True)==1             # needs RESET
    answers=iter(['RESET','__code__']);CLOCK[0]+=totp.STEP
    assert adminctl.main(['totp','reset'],ask=ask,interactive=True)==0
    assert adminctl.main(['totp','status'])==0
    with con() as c:
        assert c.execute("SELECT value FROM meta WHERE key='totp_secret'").fetchone()[0]==used[1]
        assert c.execute('SELECT COUNT(*) FROM devices').fetchone()[0]==devices
        assert c.execute("SELECT 1 FROM audit WHERE event='totp_reset'").fetchone()


def test_adminctl_refuses_another_user(tmp_path, monkeypatch):
    """`docker exec -u root` would leave -wal/-shm files the server cannot open."""
    import sqlite3, adminctl, pytest
    from contextlib import closing
    with closing(sqlite3.connect(tmp_path/'inventory.sqlite')) as c:
        c.execute('CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    monkeypatch.setenv('DATA_DIR',str(tmp_path))
    monkeypatch.setattr(adminctl.os,'geteuid',lambda: (tmp_path/'inventory.sqlite').stat().st_uid+1)
    with pytest.raises(SystemExit):
        adminctl.main(['totp','status'])
