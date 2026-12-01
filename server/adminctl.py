#!/usr/bin/env python3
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
"""Host-only administration of the console second factor (TOTP).

Runs inside the container, started by whoever controls Docker on the host.
It is taken from the image (needs image 0.9.0 or later) and only uses the
storage contract documented in totp.py, so it also fits newer code installed
by the web updater:

  docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup
  docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp reset
  docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp status

setup  registers the authenticator (first time only)
reset  replaces it (lost phone): console sessions and unused pairing codes are
       revoked; paired phones keep their tokens
status says whether an authenticator is configured (never shows the seed)

The seed is printed only on this terminal (docker exec output is not part of
the container logs) and saved only after a valid code confirms it. The code
used for the confirmation is consumed: it cannot open a console session.
"""
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

import totp

MESSAGES = {
    'en': {
        'usage': 'Usage: adminctl.py totp setup|reset|status',
        'no_db': 'Database {db} not found: start the server once, then run this command again.',
        'owner': 'Run this command as the owner of {db} (the container user, the default of docker exec; do not use -u root): '
                 'files created by another user would block the server.',
        'no_tty': 'Interactive terminal required: use "docker exec -it ...".',
        'configured': 'An authenticator is already configured. To replace it use: totp reset',
        'not_configured': 'No authenticator configured: console login is disabled until "totp setup" is run.',
        'status_on': 'Authenticator configured. Console login requires username, password and code.',
        'confirm_reset': 'This replaces the current authenticator and signs out every console session.\n'
                         'Paired phones are not affected. Type RESET to continue: ',
        'aborted': 'Nothing changed.',
        'intro': 'Add this account to an authenticator app (Aegis, 2FAS, Google Authenticator, ...):',
        'account': 'Account: {account}',
        'secret': 'Key (manual entry, TOTP, SHA1, 6 digits, 30 s): {secret}',
        'uri': 'Setup URI: {uri}',
        'qr': 'Or scan this QR code:',
        'ask': 'Code shown by the app (empty to cancel): ',
        'bad': 'Wrong code. Check the phone clock and try again.',
        'too_many': 'Too many wrong codes: nothing saved.',
        'race': 'Another administrator configured the authenticator meanwhile: nothing saved.',
        'done': 'Authenticator saved. Console sessions revoked: {sessions}; unused pairing codes revoked: {codes}.\n'
                'Sign in to the console with username, password and a NEW code from the app.',
    },
    'it': {
        'usage': 'Uso: adminctl.py totp setup|reset|status',
        'no_db': 'Database {db} non trovato: avvia il server una volta e poi ripeti questo comando.',
        'owner': 'Esegui il comando come proprietario di {db} (l\'utente del container, predefinito di docker exec; non usare -u root): '
                 'file creati da un altro utente bloccherebbero il server.',
        'no_tty': 'Serve un terminale interattivo: usa "docker exec -it ...".',
        'configured': 'Un autenticatore è già configurato. Per sostituirlo usa: totp reset',
        'not_configured': 'Nessun autenticatore configurato: l\'accesso alla console è bloccato finché non esegui "totp setup".',
        'status_on': 'Autenticatore configurato. L\'accesso alla console richiede nome utente, password e codice.',
        'confirm_reset': 'Questo sostituisce l\'autenticatore attuale e chiude tutte le sessioni della console.\n'
                         'I telefoni abbinati non sono toccati. Scrivi RESET per continuare: ',
        'aborted': 'Nessuna modifica.',
        'intro': 'Aggiungi questo account a un\'app di autenticazione (Aegis, 2FAS, Google Authenticator, ...):',
        'account': 'Account: {account}',
        'secret': 'Chiave (inserimento manuale, TOTP, SHA1, 6 cifre, 30 s): {secret}',
        'uri': 'URI di configurazione: {uri}',
        'qr': 'Oppure inquadra questo QR code:',
        'ask': 'Codice mostrato dall\'app (vuoto per annullare): ',
        'bad': 'Codice errato. Controlla l\'ora del telefono e riprova.',
        'too_many': 'Troppi codici errati: nulla è stato salvato.',
        'race': 'Nel frattempo un altro amministratore ha configurato l\'autenticatore: nulla è stato salvato.',
        'done': 'Autenticatore salvato. Sessioni della console revocate: {sessions}; codici di abbinamento non usati revocati: {codes}.\n'
                'Accedi alla console con nome utente, password e un NUOVO codice dell\'app.',
    },
}


def language():
    for value in (os.getenv('APP_LANG', ''), os.getenv('LC_ALL', ''), os.getenv('LANG', '')):
        value = value.lower()
        if value.startswith('it'):
            return 'it'
        if value.startswith('en'):
            return 'en'
    return 'en'


LANG = language()


def t(key, **args):
    return MESSAGES[LANG][key].format(**args)


def connect(db):
    if not db.is_file():
        raise SystemExit(t('no_db', db=db))
    # SQLite may create -wal/-shm files: they must belong to the server's user.
    if hasattr(os, 'geteuid') and os.geteuid() != db.stat().st_uid:
        raise SystemExit(t('owner', db=db))
    c = sqlite3.connect(db, timeout=30, isolation_level=None)
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone():
        c.close()
        raise SystemExit(t('no_db', db=db))
    return c


def configured(c):
    return c.execute("SELECT 1 FROM meta WHERE key='totp_secret'").fetchone() is not None


def show(secret, account):
    print(t('intro'))
    print(t('account', account=account))
    print(t('secret', secret=' '.join(secret[i:i + 4] for i in range(0, len(secret), 4))))
    link = totp.uri(secret, account)
    print(t('uri', uri=link))
    try:
        import qrcode
        print(t('qr'))
        qr = qrcode.QRCode(border=2)
        qr.add_data(link)
        qr.print_ascii(invert=True)
    except Exception:  # the QR is a convenience: the key above is enough
        pass


def enroll(c, replace, account, ask=input):
    secret = totp.new_secret()
    show(secret, account)
    for _ in range(5):
        code = ask(t('ask')).strip()
        if not code:
            print(t('aborted'))
            return False
        counter = totp.match(secret, code)
        if counter is None:
            print(t('bad'))
            continue
        c.execute('BEGIN IMMEDIATE')
        try:
            if not replace and configured(c):
                c.execute('ROLLBACK')
                print(t('race'))
                return False
            for key, value in (('totp_secret', secret), ('totp_last', str(counter))):
                c.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
            # A new or replaced second factor ends every console session and
            # voids pairing codes not used yet; device tokens stay valid.
            sessions = c.execute('DELETE FROM admin_sessions').rowcount
            codes = c.execute('DELETE FROM pairings').rowcount
            c.execute('INSERT INTO audit(at,event,actor,ip,detail) VALUES(?,?,?,?,?)',
                      (int(time.time()), 'totp_reset' if replace else 'totp_configured', 'host', '-',
                       f'sessions={sessions} codes={codes}'))
            c.execute('COMMIT')
        except BaseException:
            c.execute('ROLLBACK')
            raise
        print(t('done', sessions=sessions, codes=codes))
        return True
    print(t('too_many'))
    return False


def main(argv=None, ask=input, interactive=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] != 'totp' or argv[1] not in ('setup', 'reset', 'status'):
        print(t('usage'))
        return 2
    db = Path(os.getenv('DATA_DIR', '/data')) / 'inventory.sqlite'
    with closing(connect(db)) as c:
        if argv[1] == 'status':  # exit code 0 = configured, 1 = not configured (used by deploy.py)
            on = configured(c)
            print(t('status_on') if on else t('not_configured'))
            return 0 if on else 1
        if interactive is None:
            interactive = sys.stdin.isatty()
        if not interactive:
            print(t('no_tty'))
            return 2
        replace = argv[1] == 'reset'
        if not replace and configured(c):
            print(t('configured'))
            return 1
        if replace and ask(t('confirm_reset')).strip() != 'RESET':
            print(t('aborted'))
            return 1
        return 0 if enroll(c, replace, os.getenv('ADMIN_USER', 'admin'), ask) else 1


if __name__ == '__main__':
    sys.exit(main())
