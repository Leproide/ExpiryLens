<img src="docs/expirylens-icon.png" alt="ExpiryLens" width="96" align="right">

# ExpiryLens

[English](README.md)

> [!IMPORTANT]
> **Il primo download del catalogo prodotti richiede molto tempo.** Il server scarica
> i dati di Open Food Facts, svariati GB, e poi li converte nel proprio catalogo.
> Il catalogo finale è molto più piccolo, di solito sotto 1 GB, ma durante il download
> serve quello spazio libero temporaneo. L'avanzamento si vede nella console, sezione
> **Cataloghi**. Per gli alimenti gli aggiornamenti successivi scaricano solo le modifiche.

Inventario domestico condiviso con le scadenze, self-hosted. L'app Android legge
il codice a barre, cerca il prodotto e propone la data letta dall'etichetta; tu
la confermi e scegli dove conservare la confezione. La console web mostra
scaduti e in scadenza, gestisce i cataloghi (famiglia Open Food Facts), i
prodotti personalizzati, i telefoni associati e gli aggiornamenti.

- Server: Python/FastAPI in un container Docker (Windows con Docker Desktop, oppure Linux).
- App Android: codice a barre e OCR della scadenza dentro il mirino, lavoro offline con sincronizzazione, promemoria.
- Interfaccia in **italiano e inglese**: la console segue la lingua del browser, l'app quella del telefono; `APP_LANG=it|en` la forza lato server.
- Aggiornamenti firmati con la chiave Ed25519 dell'autore, installabili **dalla console**, con rollback automatico.

## Screenshot

| Console | |
|---|---|
| ![Panoramica](docs/screenshots/it/overview.png) | ![Inventario](docs/screenshots/it/inventory.png) |
| ![Cataloghi](docs/screenshots/it/catalogs.png) | ![Dispositivi e QR di abbinamento](docs/screenshots/it/devices.png) |
| ![Prodotti personalizzati](docs/screenshots/it/custom-products.png) | ![Sistema e aggiornamenti](docs/screenshots/it/system.png) |

App Android — come funziona (mockup delle schermate e dei testi reali):

<p align="center"><img src="docs/screenshots/it/android-flow.gif" alt="ExpiryLens app flow" width="300"></p>

| Abbinamento | Codice a barre | Scadenza | Conferma | Dispensa | Impostazioni |
|---|---|---|---|---|---|
| ![pair](docs/screenshots/it/android-pair-mockup.png) | ![barcode](docs/screenshots/it/android-barcode-mockup.png) | ![scan](docs/screenshots/it/android-scan-mockup.png) | ![edit](docs/screenshots/it/android-edit-mockup.png) | ![home](docs/screenshots/it/android-home-mockup.png) | ![settings](docs/screenshots/it/android-settings-mockup.png) |

## Struttura della cartella

Tutto sta nella cartella di installazione, su Windows come su Linux. Il
container usa solo bind mount relativi a essa:

| Percorso | Contenuto |
|---|---|
| `.env` | impostazioni e credenziali amministratore (riservato) |
| `data/` | inventario, abbinamenti, prodotti personalizzati, cataloghi (`/data` nel container) |
| `app/` | versioni del codice server installate dalla console (`/app`) |
| `.expirylens/` | `compose.yaml`, aggiornatore (`deploy.py`), chiave fidata delle release, lock |

Fai il backup di `.env`, `data/` e `app/` insieme, a servizio fermo e senza import dei cataloghi in corso.

## Installazione

Requisiti: Docker con Compose v2 (supporto a `--wait`) e Python 3.9+ (solo libreria standard).

**Windows** (Docker Desktop in modalità container Linux), da PowerShell:

```powershell
Invoke-WebRequest https://github.com/Leproide/ExpiryLens/releases/latest/download/install.ps1 -OutFile install.ps1
powershell -ExecutionPolicy Bypass -File .\install.ps1                  # crea .\ExpiryLens
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Directory 'D:\Docker\ExpiryLens'
```

**Linux**, con l'utente che gestirà il servizio (nel gruppo `docker`, oppure Docker rootless):

```sh
curl -fLO https://github.com/Leproide/ExpiryLens/releases/latest/download/install.sh
sh install.sh                      # crea ./ExpiryLens
sh install.sh "$HOME/expirylens"   # cartella a scelta
```

L'installatore chiede porta, indirizzo usato dai telefoni, nome e password
dell'amministratore e lingua, poi scarica l'immagine **fissata per digest in un
manifest di release firmato**. Un `.env` già presente viene riutilizzato. Sull'host non
viene pianificato nulla: il container si aggiorna da solo (vedi sotto); la vecchia
attività `ExpiryLens-…` o riga cron lasciata dalla 0.7.x viene rimossa da sola.

Per esporre il server su Internet usa un reverse proxy HTTPS e imposta
`TRUST_PROXY=true` se invia `X-Real-IP`. In LAN funziona anche in HTTP, ma senza cifratura.

## Docker senza installatore

`deploy.py` è il metodo consigliato (verifica la release firmata). Con Docker
Compose semplice invece, in una cartella vuota:

1. Copia [examples/compose.yaml](examples/compose.yaml) come `compose.yaml` e
   [.env.example](.env.example) come `.env`.
2. Nel `.env` imposta `ADMIN_PASSWORD`, `PUBLIC_URL`, la porta (`BIND_ADDRESS`,
   `BIND_PORT`, predefinito `127.0.0.1:65088`; il container ascolta sempre sulla 8000)
   ed `EXPIRYLENS_IMAGE` = il valore `image` del `release.json` della release
   (`ghcr.io/leproide/expirylens@sha256:…`, fissato per digest).
3. Solo Linux: `mkdir -p data app && sudo chown -R 10001:10001 data app`
   (il container gira come uid 10001).
4. `docker compose up -d`, poi apri `PUBLIC_URL` (oppure `http://127.0.0.1:65088`).

Dai sorgenti: `scripts/test-local.ps1` (Windows) o `scripts/test-local.sh` (Linux)
compila l'immagine in locale e la avvia con le stesse protezioni e gli stessi bind mount.

## Reverse proxy (HTTPS)

Esempi pronti da adattare: [Apache](examples/apache-expirylens.conf) e
[nginx](examples/nginx-expirylens.conf). Dietro un proxy sullo stesso host usa
`BIND_ADDRESS=127.0.0.1`, `PUBLIC_URL=https://tuo.host`, `TRUST_PROXY=true`
(il proxy invia `X-Real-IP`; non attivare mai `TRUST_PROXY` se la porta è
raggiungibile direttamente). Consenti richieste di almeno 25 MB (pacchetti di
aggiornamento) e timeout lunghi (download dei cataloghi sui telefoni).

> Windows + WSL2 con `networkingMode=mirrored`: le porte pubblicate rispondono da
> `localhost` e dagli altri dispositivi, ma non dal PC stesso sul proprio indirizzo
> di LAN. Prova da un altro dispositivo.

## Android

Scarica **ExpiryLens.apk** dalla [release più recente](https://github.com/Leproide/ExpiryLens/releases/latest),
installalo e associa il telefono: nella console **Dispositivi → Genera QR**
(serve la password amministratore), poi inquadralo con l'app. L'app controlla
le release stabili ogni sei ore, verifica il download (SHA-256 di GitHub, nome
del pacchetto, versione e **stesso certificato di firma dell'app installata**) e
chiede ad Android di installarlo.

> Fino alla 0.7.x l'app era firmata con la chiave di debug. Dalla 0.8.0 è firmata
> con la chiave di release: sincronizza l'inventario, disinstalla la vecchia app,
> installa la nuova e riassociala (una sola volta).

## Aggiornamenti

**Il container si aggiorna da solo.** Ogni `UPDATE_CHECK_HOURS` (predefinito 6) e
con *Controlla aggiornamenti* nella console (*Sistema e aggiornamenti*) il server:

1. legge l'ultima release GitHub e ne verifica il `release.json` firmato, scarica
   `expirylens-server-X.Y.Z.zip` e ne controlla lo SHA-256 (oppure carichi tu il
   pacchetto, per le installazioni offline);
2. lo accetta solo se firmato con una chiave inclusa nell'immagine
   (`/etc/expirylens/update.pub`, sola lettura): pacchetti non firmati o modificati,
   versioni più vecchie, percorsi anomali o file in più vengono rifiutati;
3. lo estrae in una nuova cartella di `app/`; se la release richiede altri pacchetti
   Python, li installa dal suo `requirements.lock` firmato (ogni wheel fissata per
   SHA-256, solo wheel) dentro quella cartella; poi lo autotesta in un processo separato;
4. lo installa e si riavvia (`UPDATE_AUTO_INSTALL=true`, predefinito). Con
   `UPDATE_AUTO_INSTALL=false` aspetta *Installa e riavvia* (di nuovo la password),
   che installa esattamente versione e SHA-256 mostrati.

Se una nuova versione non parte, dopo tre tentativi il launcher torna alla
precedente e quella versione non viene più reinstallata in automatico; *Ripristina
versione precedente* è sempre disponibile. Con `UPDATE_CHECK_HOURS=0` controlla
solo a richiesta, con `UPDATE_REPO=` (vuoto) disattivi GitHub (solo caricamento
manuale). Il container deve poter uscire in HTTPS verso GitHub e PyPI
(`UPDATE_PIP_INDEX_URL` per un mirror).

Sull'host non viene pianificato nulla. L'unica cosa che il container non può
sostituire è la propria **immagine base** (Python stesso, librerie di sistema): la
console segnala quando ne esiste una più recente e la applichi quando vuoi, dalla
cartella di installazione:

```sh
python3 .expirylens/deploy.py update --root .     # Linux
py -3 .expirylens\deploy.py update --root .       # Windows
python3 .expirylens/deploy.py check --root .      # mostra solo le versioni
```

`deploy.py` verifica il manifest firmato con `.expirylens/update.pub`, rifiuta i
downgrade, scarica l'immagine per digest, riavvia e ripristina l'immagine
precedente se l'healthcheck fallisce; poi si sostituisce solo con la copia il cui
hash è nel manifest firmato. Un'immagine più recente prevale sempre sul codice più
vecchio installato dal container.

Gli aggiornamenti dei cataloghi (Open Food Facts) sono separati: sezione *Cataloghi* della console.

### Migrare un'installazione esistente (0.6/0.7)

Dalla cartella esistente (es. quella con `.env` e `data/`): ferma il servizio,
fai il backup di `.env` e `data/`, poi esegui l'installatore indicando la stessa
cartella (`-Directory` / argomento). Il `.env` viene riusato, `app/` viene creata.

## Configurazione

Vedi [.env.example](.env.example). Chiavi principali: `ADMIN_USER`, `ADMIN_PASSWORD`
(≥ 12 caratteri; cambiarla chiude tutte le sessioni e annulla i codici di
abbinamento non usati), `PUBLIC_URL`, `BIND_ADDRESS`, `BIND_PORT`, `APP_LANG`,
`TRUST_PROXY`, `CATALOG_*`, `UPDATE_*`.

## Sviluppo

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r server/requirements.txt pytest httpx
python -m pytest -q tests
```

Android (JDK 17, SDK 35): `cd android && ./gradlew testDebugUnitTest assembleDebug`
oppure `scripts\build-android.ps1 -DebugBuild` su Windows. Per provare i sorgenti
in Docker: `scripts/test-local.ps1` / `scripts/test-local.sh` (compila l'immagine e usa `.env`,
`data/`, `app/` della cartella del repository, tutti esclusi da git).
Pubblicazione: vedi [RELEASING.md](RELEASING.md).

## Sicurezza

- Console: cookie di sessione (HttpOnly, SameSite=Strict, Secure in HTTPS), header anti-CSRF,
  10 login falliti ogni 15 minuti per indirizzo, Content-Security-Policy restrittiva. Senza
  reverse proxy, Docker Desktop mostra tutti i client con lo stesso indirizzo del gateway,
  quindi il limite vale per tutti insieme.
- Codici di abbinamento, aggiornamenti e ripristini richiedono di nuovo la password e
  finiscono nel registro eventi (*Sistema e aggiornamenti*).
- Container: filesystem di root in sola lettura, nessuna capability, `no-new-privileges`,
  utente non privilegiato (uid 10001).
- Aggiornamenti: firme Ed25519 (impronta della chiave indicata in ogni release),
  immagine fissata per digest, certificato APK verificato in CI e sul telefono.

### Audit

Revisione di sicurezza (dicembre 2026): limite ai tentativi di login,
riconferma della password per l'abbinamento, revoca delle sessioni al cambio
credenziali, CSP, aggiornamento delle dipendenze (pip-audit pulito), catena di
aggiornamento firmata.

## Licenza

GPL-3.0-or-later — vedi [LICENSE](LICENSE). Dati dei cataloghi: Open Food Facts,
Open Beauty Facts, Open Pet Food Facts (ODbL).

## Autore

[Leproide](https://github.com/Leproide)
