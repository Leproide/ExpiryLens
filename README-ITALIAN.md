<img src="docs/expirylens-icon.png" alt="ExpiryLens" width="96" align="right">

# ExpiryLens

[English](README.md)

> [!IMPORTANT]
> **Il primo download del catalogo prodotti richiede molto tempo.** Il server scarica
> i dati di Open Food Facts, svariati GB, e poi li converte nel proprio catalogo.
> Il catalogo finale è molto più piccolo, di solito sotto 1 GB, ma durante il download
> serve quello spazio libero temporaneo, e fino a circa 1 GB di RAM durante la conversione
> (`CATALOG_SQLITE_CACHE_MB`, vedi [Configurazione](#configurazione)). L'avanzamento si vede nella console, sezione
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
dell'amministratore, lingua e paesi del catalogo offline, poi scarica l'immagine **fissata per digest in un
manifest di release firmato**. Un `.env` già presente viene riutilizzato. Sull'host non
viene pianificato nulla: il container si aggiorna da solo (vedi sotto); la vecchia
attività `ExpiryLens-…` o riga cron lasciata dalla 0.7.x viene rimossa da sola.

I paesi si inseriscono come codici ISO a due lettere separati da virgola (`IT`, `IT,CH`, ...).
Codici e tag accettati sono quelli dell'[elenco ufficiale dei paesi di Open Food Facts](https://static.openfoodfacts.org/data/taxonomies/countries.json)
(campo `country_code_2` per il codice, chiave principale come `en:italy` per il tag).
Per cambiarli in seguito vedi `CATALOG_COUNTRIES` più sotto.

Alla fine l'installatore registra l'autenticatore della console (vedi
[Autenticatore](#autenticatore-totp)): inquadra il QR code con l'app e inserisci un codice.
Senza terminale interattivo, o se annulli, stampa il comando da eseguire dopo. Come
raggiungere il server dalla LAN, da una VPN o da una VPS con HTTPS:
[Esposizione](#esposizione-locale-lan-vpn-vps).

## Autenticatore (TOTP)

Dalla 0.9.0 una sessione della console richiede **nome utente, password e un codice a
6 cifre** di un'app di autenticazione (Aegis, 2FAS, Google Authenticator, ...). Non c'è
altro modo di accedere a `/admin/*`: HTTP Basic non è accettato e il token di un
telefono non è una credenziale amministrativa. Finché non registri un autenticatore,
l'accesso alla console è disattivato.

L'autenticatore si registra **solo dall'host**, da chi controlla Docker su quella
macchina. `deploy.py install`/`update` (e gli installatori) lo fanno per te se non è
ancora registrato; a mano, da qualsiasi cartella:

```sh
docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup    # prima volta: mostra chiave, URI e QR code, poi chiede un codice
docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp status   # configurato o no (non mostra mai la chiave)
docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp reset    # telefono perso: nuovo autenticatore, sessioni della console chiuse
```

- La chiave viene salvata solo dopo che un codice valido la conferma, e quel codice non
  serve per entrare: aspetta il successivo. Ogni codice vale una volta sola.
- `setup`/`reset` chiudono tutte le sessioni della console e annullano i codici di
  abbinamento non usati. **I telefoni abbinati non sono toccati**: tengono il loro token e
  non devono inserire codici.
- La chiave è salvata in `data/inventory.sqlite`: proteggi i backup di `data/` come il `.env`.
- Il nome del container è quello creato dall'installatore (lo vedi con `docker ps`).
  Con un tuo compose: `docker compose exec expirylens python /opt/expirylens/bundle/adminctl.py totp setup`.
- **Aggiornamento dalla 0.8.x**: il container può installare da solo il codice 0.9.0, ma il
  comando richiede l'immagine 0.9.0. Esegui `deploy.py update` (vedi [Aggiornamenti](#aggiornamenti)),
  poi `setup` (l'aggiornatore 0.8.x che esegue questo primo aggiornamento non conosce ancora
  il TOTP; dalla 0.9.0 in poi è `deploy.py` stesso a proporre la registrazione). Fino ad allora
  la pagina di accesso della console mostra queste istruzioni.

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
4. `docker compose up -d`, poi `docker compose exec expirylens python /opt/expirylens/bundle/adminctl.py totp setup`
   (vedi [Autenticatore](#autenticatore-totp)) e apri `PUBLIC_URL` (oppure `http://127.0.0.1:65088`).

Dai sorgenti: `scripts/test-local.ps1` (Windows) o `scripts/test-local.sh` (Linux)
compila l'immagine in locale e la avvia con le stesse protezioni e gli stessi bind mount.

## Esposizione: locale, LAN, VPN, VPS

Dentro il container il server ascolta sempre su `0.0.0.0:8000`: è voluto, Docker ne
ha bisogno per pubblicare la porta. **Chi può raggiungerlo** lo decidono
`BIND_ADDRESS` e `BIND_PORT` nel `.env` (il lato host della porta) e `PUBLIC_URL`,
l'indirizzo scritto nel QR di abbinamento. ExpiryLens è pensato per la rete di casa,
raggiungibile da fuori tramite VPN; pubblicarlo su internet richiede HTTPS e una
revisione di sicurezza della tua configurazione.

**Solo questo computer** (console sul PC, niente telefoni):

```ini
BIND_ADDRESS=127.0.0.1
BIND_PORT=65088
PUBLIC_URL=http://127.0.0.1:65088
```

**LAN e VPN** (predefinito dell'installatore; telefoni a casa o tramite la tua VPN):

```ini
BIND_ADDRESS=0.0.0.0
BIND_PORT=65088
PUBLIC_URL=http://192.168.1.10:65088
```

`PUBLIC_URL` deve essere un indirizzo che i telefoni raggiungono sia a casa sia dalla
VPN (l'indirizzo LAN, se la VPN instrada la rete di casa). In LAN il traffico è HTTP
in chiaro; da fuori lo cifra la VPN.

**VPS con HTTPS**, nginx o Apache sulla stessa macchina:

```ini
BIND_ADDRESS=127.0.0.1
BIND_PORT=65088
PUBLIC_URL=https://expiry.example.com
TRUST_PROXY=true
```

Il proxy inoltra a `http://127.0.0.1:65088`, come negli esempi per
[nginx](examples/nginx-expirylens.conf) e [Apache](examples/apache-expirylens.conf);
sostituisci `expiry.example.com` e i percorsi dei certificati. `TRUST_PROXY=true` fa
leggere al server l'indirizzo del client da `X-Real-IP` (inviato da entrambi gli
esempi): attivalo solo con la porta legata a `127.0.0.1`. Consenti richieste da almeno
25 MB (pacchetti di aggiornamento) e timeout lunghi (download dei cataloghi dai telefoni).

> Windows + WSL2 in `networkingMode=mirrored`: le porte pubblicate rispondono da
> `localhost` e dagli altri dispositivi, ma non dal PC stesso sul proprio indirizzo
> LAN. Prova da un altro dispositivo.

## Android

Scarica **ExpiryLens.apk** dalla [release più recente](https://github.com/Leproide/ExpiryLens/releases/latest),
installalo e associa il telefono: nella console **Dispositivi → Genera QR**
(serve la password amministratore), poi inquadralo con l'app. L'app controlla
le release stabili ogni sei ore, verifica il download (SHA-256 di GitHub, nome
del pacchetto, versione e **stesso certificato di firma dell'app installata**) e
chiede ad Android di installarlo.

A ogni apertura l'app legge la versione del server associato (`/health`): se il
server è più recente propone l'aggiornamento dell'app da GitHub (scaricato in
anticipo in Wi-Fi e verificato come sopra), se è più vecchio avvisa che va
aggiornato il server. **Domani** nasconde la stessa proposta fino al giorno
successivo. La versione del server fa solo scattare la proposta: l'APK arriva
sempre dalla release GitHub di questo repository.

**Promemoria.** Ogni mattina verso le 9 l'app notifica i prodotti che scadono
entro il preavviso, leggendo l'inventario salvato sul telefono: funziona senza
aprire l'app, anche con il server irraggiungibile (la notifica lo segnala). Una
sincronizzazione parte ogni 15 minuti quando Android lo consente. In
**Impostazioni → Notifiche** abilita le notifiche e **Consenti in background**
(ottimizzazione batteria disattivata): senza, Android può ritardare molto i
promemoria se l'app non viene usata per un po'. Su Xiaomi, Samsung, Huawei e simili
consenti anche l'avvio automatico o imposta l'app come mai in sospensione. Un
arresto forzato annulla i promemoria finché l'app non viene riaperta.

**Permessi.** Subito dopo l'associazione, e al primo avvio di ogni nuova versione
dell'app, l'app chiede solo ciò che ancora manca: notifiche (Android 13+), poi
l'esclusione dall'ottimizzazione batteria. La fotocamera viene chiesta alla prima
scansione e "installa app sconosciute" al primo aggiornamento, quando servono;
allarmi giornalieri e riavvio dopo il reboot non richiedono conferme.

**Notifica continua** (attiva di default): finché ci sono prodotti in scadenza, la
notifica suona di nuovo ogni ora dalle 8 alle 22 finché non tocchi **Basta per oggi**
nella notifica; riparte la mattina dopo. Una notifica cambiata di notte o dopo
**Basta per oggi** si aggiorna senza suono. Gli allarmi orari richiedono **Consenti in
background**: altrimenti Android può limitarli a pochi al giorno.

**Suono di notifica.** In **Impostazioni → Notifiche**, **Scegli suono** apre il
selettore dei suoni del telefono (predefinito, silenzioso o uno qualsiasi dei suoni
di notifica del telefono); **Altre impostazioni di notifica** apre la pagina di
sistema per vibrazione, schermata di blocco e il resto. Android non permette a
un'app di cambiare il suono di un canale di notifica esistente, quindi ogni nuovo
suono crea un nuovo canale ed elimina il vecchio: le impostazioni cambiate a mano
sul vecchio canale ripartono da quelle predefinite.

**Modifica dei prodotti.** Le confezioni identiche (stesso prodotto, scadenza e
posizione) sono una riga con il numero (`×3`). Il menu della riga ha **Modifica**:
scadenza, posizione e quantità di tutto il gruppo; con meno confezioni quelle in
più vengono rimosse, con più ne vengono aggiunte. Un prodotto consumato nel
frattempo su un altro telefono non torna in vita con una modifica. Con un server
associato serve il server 0.9.6 o successivo: con un server più vecchio il
salvataggio resta disattivato, con un avviso.

> Fino alla 0.7.x l'app era firmata con la chiave di debug. Dalla 0.8.0 è firmata
> con la chiave di release: sincronizza l'inventario, disinstalla la vecchia app,
> installa la nuova e riassociala (una sola volta).

### Lettura della scadenza

Inquadra solo la data dentro il mirino; tocca **Leggi ora** se non si ferma da sola.
Ogni fotogramma viene letto così com'è e dopo tre tipi di pulizia (contrasto locale,
punti delle stampanti a matrice, punti uniti in tratti); scritte scure o chiare vengono
riconosciute da sole. Una data viene proposta quando è letta due volte e la confermi sempre tu.

| Sull'etichetta | Salvata come |
|---|---|
| `24/12/2026`, `24.12.26`, `24 12 26`, `2026-12-24`, `2026/12/24` | quel giorno |
| `24 DIC 2026`, `24 dicembre 26`, `DEC 24, 2026`, `24DEC26` | quel giorno |
| `EXP 241226`, `SCAD 24122026` | quel giorno |
| `08/2027`, `08.2027`, `fine 08/27`, `EXP 08/27` | solo mese (fine mese nel calendario) |
| `DEC 2027`, `dic. 2027`, `Dezember 2027`, `DEC 27` | solo mese |

Nomi e abbreviazioni dei mesi sono riconosciuti in italiano, inglese, francese, tedesco,
spagnolo, portoghese e olandese. Gli errori tipici sulle stampe a puntini vengono corretti
(`1Z` → `12`, `0B` → `08`, una barra letta come `X`, un anno spezzato da uno spazio). Un mese
con anno a due cifre senza giorno è accettato solo dopo una parola chiave (`fine`, `EXP`, `BB`, ...)
o un nome di mese, perché `12/11` da solo di solito è giorno e mese. Lotti e orari
(`L 111124`, `00:22`) vengono ignorati.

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

**`CATALOG_COUNTRIES`** (predefinito `en:italy`): paesi del **catalogo regionale**, quello più
piccolo che i telefoni possono scaricare per l'uso offline. Le ricerche tramite il server usano
sempre il catalogo mondiale. L'installatore chiede i codici ISO a due lettere (`IT`, `IT,CH`, ...;
predefinito: la regione del sistema) e li converte con
l'[elenco ufficiale dei paesi di Open Food Facts](https://static.openfoodfacts.org/data/taxonomies/countries.json);
nel `.env` il valore è un elenco di tag separati da virgola, per esempio `en:italy,en:switzerland`.
Se lo cambi, i cataloghi vengono ricostruiti al prossimo aggiornamento.

**`CATALOG_SQLITE_CACHE_MB`** (predefinito `1024`, da 16 a 4096): RAM usata come cache SQLite
mentre si costruiscono i cataloghi. Con 1024 l'intero catalogo mondiale (circa 500 MB) resta in
memoria durante una ricostruzione completa e il disco viene scritto quasi solo alla fine: conta
con dischi lenti e con Docker Desktop su Windows, dove la cartella dati passa dalla condivisione
file. La memoria viene usata solo durante l'import e poi liberata. Su macchine con 1-2 GB di RAM
imposta `128`-`256`: la ricostruzione è più lenta ma non può esaurire la memoria. Gli
aggiornamenti incrementali sono piccoli e non ne risentono.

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

- Console: nome utente, password e codice TOTP monouso (registrato solo dall'host, vedi
  [Autenticatore](#autenticatore-totp)); le API amministrative accettano solo quella sessione
  (niente HTTP Basic, niente token dei telefoni). Cookie di sessione (HttpOnly,
  SameSite=Strict, Secure in HTTPS), header anti-CSRF, 10 login falliti ogni 15 minuti per indirizzo, Content-Security-Policy restrittiva. Senza
  reverse proxy, Docker Desktop mostra tutti i client con lo stesso indirizzo del gateway,
  quindi il limite vale per tutti insieme.
- Codici di abbinamento, aggiornamenti e ripristini richiedono di nuovo la password e
  finiscono nel registro eventi (*Sistema e aggiornamenti*).
- Container: filesystem di root in sola lettura, nessuna capability, `no-new-privileges`,
  utente non privilegiato (uid 10001).
- Aggiornamenti: firme Ed25519 (impronta della chiave indicata in ogni release),
  immagine fissata per digest, certificato APK verificato in CI e sul telefono (un APK
  senza firma leggibile, o firmato con un altro certificato, non viene proposto).
- Telefoni: un token ciascuno (sul server solo il suo hash), revocabile dalla console;
  i codici di abbinamento valgono una volta e scadono dopo 5 minuti.

### Audit

Revisione di sicurezza (dicembre 2026): limite ai tentativi di login,
riconferma della password per l'abbinamento, revoca delle sessioni al cambio
credenziali, CSP, aggiornamento delle dipendenze (pip-audit pulito), catena di
aggiornamento firmata.

0.9.0: secondo fattore (TOTP) per la console, registrabile solo dall'host; HTTP Basic con
la sola password non apre più `/admin/*`; token dei telefoni rifiutati su `/admin/*`;
sessioni della console della 0.8.x chiuse all'aggiornamento, token dei telefoni ancora
validi; modulo di accesso vuoto; il controllo aggiornamenti Android ora rifiuta anche gli
APK con firma assente o illeggibile (prima solo quelli con un altro certificato). Provato:
pacchetti alterati (firma, un byte, file in più o mancante, path traversal, manifest
modificato) e file installati modificati vengono rifiutati da updater e launcher.

## Licenza

GPL-3.0-or-later — vedi [LICENSE](LICENSE). Dati dei cataloghi: Open Food Facts,
Open Beauty Facts, Open Pet Food Facts (ODbL).

## Autore

[Leproide](https://github.com/Leproide)
