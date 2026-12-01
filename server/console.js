// ExpiryLens admin console
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
//
// All server data is inserted with textContent (never innerHTML).
'use strict';

const I18N = {
  en: {
    'login.title': 'Sign in to the console', 'login.subtitle': 'Private management of products and expiry dates.',
    'login.user': 'Username', 'login.password': 'Password', 'login.otp': 'Authenticator code', 'login.submit': 'Sign in',
    'login.about': 'ExpiryLens helps you keep track of products and their expiry dates.', 'login.repo': 'ExpiryLens on GitHub',
    'nav.overview': 'Overview', 'nav.catalog': 'Catalogs', 'nav.inventory': 'Inventory', 'nav.custom': 'Custom products',
    'nav.devices': 'Devices', 'nav.system': 'System & updates', 'nav.logout': 'Sign out', 'footer.console': 'Admin console',
    'overview.subtitle': 'Shared inventory and server status', 'overview.items': 'Registered products',
    'overview.due': 'Expired / expiring (3 days)', 'overview.world': 'World catalog', 'overview.devices': 'Paired devices',
    'catalog.title': 'Product catalogs', 'catalog.subtitle': 'Downloaded and converted on the server',
    'catalog.incremental': 'Incremental update', 'catalog.full': 'Full rebuild', 'catalog.confirmFull': 'Download the full catalogs again?',
    'source.food': 'Food', 'source.beauty': 'Cosmetics', 'source.petfood': 'Pet food',
    'phase.prepare': 'Preparing', 'phase.download': 'Download', 'phase.conversion': 'SQLite conversion', 'phase.validate': 'Integrity check',
    'phase.regional': 'Building the regional catalog', 'phase.publish': 'Publishing', 'phase.waiting': 'Waiting for the OFF snapshot',
    'phase.ready': 'Catalogs ready', 'phase.error': 'Update failed', 'phase.idle': 'Idle',
    'catalog.rows': '{n} rows · {ok} valid', 'catalog.ready': '{world} world products · {regional} regional', 'catalog.running': 'Working…',
    'catalog.eta': 'about {m} min', 'catalog.sizes': 'World: {w} · Regional: {r}', 'catalog.last': 'Last success: {t}',
    'catalog.full_mode': 'Full', 'catalog.incr_mode': 'Incremental', 'catalog.checkpoint': 'Checkpoint {t}', 'catalog.deltas': 'Delta {a} / {b}',
    'catalog.requested': 'Update requested: checking Open Food Facts…', 'catalog.done': 'Catalog update completed',
    'catalog.added': '{n} added', 'catalog.changed': '{n} updated', 'catalog.downloaded': '{n} downloaded', 'catalog.missing': '{n} records without code skipped',
    'inventory.title': 'Inventory', 'inventory.refresh': 'Refresh', 'inventory.hint': 'Expiring: from today to the next 3 days included.',
    'stock.all': 'All', 'stock.expired': 'Expired', 'stock.soon': 'Expiring', 'stock.ok': 'OK', 'stock.today': 'Expires today',
    'stock.emptyFilter': 'No product in this category', 'stock.empty': 'No products',
    'col.product': 'Product', 'col.expiry': 'Expiry', 'col.location': 'Location', 'col.status': 'Status', 'col.name': 'Name',
    'col.lastSeen': 'Last seen', 'col.actions': 'Actions', 'col.when': 'When', 'col.event': 'Event', 'col.actor': 'Who', 'col.detail': 'Detail',
    'pairing.title': 'Pair devices', 'pairing.subtitle': 'Generates a one-time code valid for 5 minutes. Confirm with the administrator password.',
    'pairing.generate': 'Generate QR', 'pairing.registered': 'Registered devices', 'pairing.revoke': 'Revoke', 'pairing.confirmRevoke': 'Revoke {name}?',
    'pairing.qrAlt': 'Pairing QR code', 'pairing.valid': 'Valid until {t}',
    'custom.title': 'Custom products', 'custom.name': 'Product name', 'custom.save': 'Save product', 'custom.delete': 'Delete',
    'custom.confirm': 'Delete «{name}» ({ean}) from custom products? Packages in the inventory stay where they are.', 'custom.empty': 'No custom products',
    'common.password': 'Administrator password',
    'system.title': 'System & updates', 'system.check': 'Check for updates', 'system.upload': 'Upload signed package (.zip)',
    'system.install': 'Install and restart', 'system.rollback': 'Restore previous version',
    'system.imageHint': 'The server installs signed releases by itself, Python packages included. Only a new base image (Python or system patches) needs "deploy.py update" on the host.',
    'system.image': 'Container image', 'system.imageUpdate': 'newer base image available (optional: deploy.py update)',
    'system.audit': 'Recent events', 'system.version': 'Running version', 'system.repo': 'Update source', 'system.keys': 'Trusted keys',
    'system.latest': 'Latest release', 'system.checked': 'Last check', 'system.current': 'Active code', 'system.previous': 'Previous code',
    'system.last': 'Last result', 'system.disabled': 'Web updates disabled: {r}', 'system.none': '—', 'system.uptodate': 'up to date',
    'system.staged': 'Version {v} ready to install',
    'system.stagedDetail': 'SHA-256 {s} · key {k} · source {src}', 'system.restarting': 'Restarting… the page reloads in a few seconds.',
    'system.confirmInstall': 'Install version {v} now? The server restarts.', 'system.confirmRollback': 'Restore the previous version? The server restarts.',
    'system.uploading': 'Verifying the package…', 'system.checking': 'Checking…', 'system.auto': 'automatic installation',
    'conn.online': '● Server online', 'conn.lost': 'Connection lost', 'conn.wait': 'Connecting…', 'err.session': 'Invalid credentials or session expired',
  },
  it: {
    'login.title': 'Accedi alla console', 'login.subtitle': 'Gestione privata dei prodotti e delle scadenze.',
    'login.user': 'Nome utente', 'login.password': 'Password', 'login.otp': 'Codice autenticatore', 'login.submit': 'Accedi',
    'login.about': 'ExpiryLens ti aiuta a tenere traccia dei prodotti e delle loro scadenze.', 'login.repo': 'ExpiryLens su GitHub',
    'nav.overview': 'Panoramica', 'nav.catalog': 'Cataloghi', 'nav.inventory': 'Inventario', 'nav.custom': 'Prodotti personalizzati',
    'nav.devices': 'Dispositivi', 'nav.system': 'Sistema e aggiornamenti', 'nav.logout': 'Esci', 'footer.console': 'Console amministrativa',
    'overview.subtitle': 'Inventario condiviso e stato del server', 'overview.items': 'Prodotti registrati',
    'overview.due': 'Scaduti / in scadenza (3 gg)', 'overview.world': 'Catalogo mondiale', 'overview.devices': 'Dispositivi associati',
    'catalog.title': 'Cataloghi prodotti', 'catalog.subtitle': 'Download e conversione sul server',
    'catalog.incremental': 'Aggiorna incrementale', 'catalog.full': 'Ricostruisci completo', 'catalog.confirmFull': 'Scaricare di nuovo i cataloghi completi?',
    'source.food': 'Alimentari', 'source.beauty': 'Cosmetici', 'source.petfood': 'Alimenti animali',
    'phase.prepare': 'Preparazione', 'phase.download': 'Download', 'phase.conversion': 'Conversione SQLite', 'phase.validate': 'Verifica integrità',
    'phase.regional': 'Creazione catalogo regionale', 'phase.publish': 'Pubblicazione', 'phase.waiting': 'In attesa dello snapshot OFF',
    'phase.ready': 'Cataloghi pronti', 'phase.error': 'Aggiornamento fallito', 'phase.idle': 'In attesa',
    'catalog.rows': '{n} righe · {ok} valide', 'catalog.ready': '{world} prodotti mondiali · {regional} regionali', 'catalog.running': 'Operazione in corso…',
    'catalog.eta': 'circa {m} min', 'catalog.sizes': 'Mondiale: {w} · Regionale: {r}', 'catalog.last': 'Ultimo successo: {t}',
    'catalog.full_mode': 'Completo', 'catalog.incr_mode': 'Incrementale', 'catalog.checkpoint': 'Checkpoint {t}', 'catalog.deltas': 'Delta {a} / {b}',
    'catalog.requested': 'Aggiornamento richiesto: controllo Open Food Facts…', 'catalog.done': 'Aggiornamento dei cataloghi completato',
    'catalog.added': '{n} aggiunti', 'catalog.changed': '{n} aggiornati', 'catalog.downloaded': '{n} scaricati', 'catalog.missing': '{n} record senza codice ignorati',
    'inventory.title': 'Inventario', 'inventory.refresh': 'Aggiorna', 'inventory.hint': 'In scadenza da oggi ai prossimi 3 giorni inclusi.',
    'stock.all': 'Tutti', 'stock.expired': 'Scaduti', 'stock.soon': 'In scadenza', 'stock.ok': 'In regola', 'stock.today': 'Scade oggi',
    'stock.emptyFilter': 'Nessun prodotto in questa categoria', 'stock.empty': 'Nessun prodotto',
    'col.product': 'Prodotto', 'col.expiry': 'Scadenza', 'col.location': 'Posizione', 'col.status': 'Stato', 'col.name': 'Nome',
    'col.lastSeen': 'Ultimo accesso', 'col.actions': 'Azioni', 'col.when': 'Quando', 'col.event': 'Evento', 'col.actor': 'Chi', 'col.detail': 'Dettaglio',
    'pairing.title': 'Associazione dispositivi', 'pairing.subtitle': 'Genera un codice monouso valido per 5 minuti. Conferma con la password amministratore.',
    'pairing.generate': 'Genera QR', 'pairing.registered': 'Dispositivi registrati', 'pairing.revoke': 'Revoca', 'pairing.confirmRevoke': 'Revocare {name}?',
    'pairing.qrAlt': 'QR di associazione', 'pairing.valid': 'Valido fino alle {t}',
    'custom.title': 'Prodotti personalizzati', 'custom.name': 'Nome prodotto', 'custom.save': 'Salva prodotto', 'custom.delete': 'Elimina',
    'custom.confirm': 'Eliminare «{name}» ({ean}) dai prodotti personalizzati? Le confezioni in inventario resteranno al loro posto.', 'custom.empty': 'Nessun prodotto personalizzato',
    'common.password': 'Password amministratore',
    'system.title': 'Sistema e aggiornamenti', 'system.check': 'Controlla aggiornamenti', 'system.upload': 'Carica pacchetto firmato (.zip)',
    'system.install': 'Installa e riavvia', 'system.rollback': 'Ripristina versione precedente',
    'system.imageHint': 'Il server installa da solo le release firmate, pacchetti Python compresi. Solo una nuova immagine base (Python o patch di sistema) richiede "deploy.py update" sull\'host.',
    'system.image': 'Immagine del container', 'system.imageUpdate': 'immagine base più recente disponibile (facoltativo: deploy.py update)',
    'system.audit': 'Eventi recenti', 'system.version': 'Versione in esecuzione', 'system.repo': 'Origine aggiornamenti', 'system.keys': 'Chiavi fidate',
    'system.latest': 'Ultima release', 'system.checked': 'Ultimo controllo', 'system.current': 'Codice attivo', 'system.previous': 'Codice precedente',
    'system.last': 'Ultimo esito', 'system.disabled': 'Aggiornamenti web disattivati: {r}', 'system.none': '—', 'system.uptodate': 'aggiornato',
    'system.staged': 'Versione {v} pronta da installare',
    'system.stagedDetail': 'SHA-256 {s} · chiave {k} · origine {src}', 'system.restarting': 'Riavvio in corso… la pagina si ricarica tra qualche secondo.',
    'system.confirmInstall': 'Installare ora la versione {v}? Il server si riavvia.', 'system.confirmRollback': 'Ripristinare la versione precedente? Il server si riavvia.',
    'system.uploading': 'Verifica del pacchetto…', 'system.checking': 'Controllo in corso…', 'system.auto': 'installazione automatica',
    'conn.online': '● Server online', 'conn.lost': 'Connessione interrotta', 'conn.wait': 'Connessione…', 'err.session': 'Credenziali non valide o sessione scaduta',
  },
};

const LANG = (() => {
  const forced = document.documentElement.lang;
  if (forced in I18N) return forced;
  for (const l of navigator.languages || [navigator.language || 'en']) {
    const code = String(l).slice(0, 2).toLowerCase();
    if (code in I18N) return code;
  }
  return 'en';
})();
const LOCALE = LANG === 'it' ? 'it-IT' : 'en-GB';
document.documentElement.lang = LANG;

function tr(key, args = {}) {
  const template = I18N[LANG][key] ?? I18N.en[key] ?? key;
  return template.replace(/\{(\w+)\}/g, (_, k) => (k in args ? String(args[k]) : ''));
}
function applyI18n() {
  for (const node of document.querySelectorAll('[data-i18n]')) node.textContent = tr(node.dataset.i18n);
  for (const node of document.querySelectorAll('[data-i18n-placeholder]')) node.placeholder = tr(node.dataset.i18nPlaceholder);
  el('version').textContent = document.documentElement.dataset.version || '';
  el('connection').textContent = tr('conn.wait');
}

const el = id => document.getElementById(id);
const num = n => Number(n || 0).toLocaleString(LOCALE);
const stamp = n => (n ? new Date(n * 1000).toLocaleString(LOCALE) : '—');
let signed = false;

function view(ok) { signed = ok; el('loginView').hidden = ok; el('dashboard').hidden = !ok; }

async function req(path, method = 'GET', body, raw) {
  const headers = { 'X-ExpiryLens': '1', 'X-ExpiryLens-Lang': LANG };
  const init = { method, headers };
  if (raw) { headers['Content-Type'] = 'application/zip'; init.body = raw; }
  else if (body) { headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
  const r = await fetch(path, init);
  if (r.status === 401) { view(false); throw Error(tr('err.session')); }
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw Error(typeof d.detail === 'string' ? d.detail : 'HTTP ' + r.status);
  }
  return r.json();
}
function err(e) { el('status').textContent = e.message; }
function row(parent, values) {
  const tr_ = document.createElement('tr');
  for (const v of values) {
    const td = document.createElement('td');
    if (v instanceof Node) td.append(v); else td.textContent = v;
    tr_.append(td);
  }
  parent.append(tr_);
}
function bytes(n) {
  if (n == null) return '—';
  const u = ['B', 'KiB', 'MiB', 'GiB']; let i = 0;
  while (n >= 1024 && i < 3) { n /= 1024; i++; }
  return n.toLocaleString(LOCALE, { maximumFractionDigits: 1 }) + ' ' + u[i];
}
function dateKey(d) { return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-'); }
function displayDate(iso) { return new Date(iso + 'T00:00:00').toLocaleDateString(LOCALE); }

const pages = { overview: 'nav.overview', catalog: 'nav.catalog', inventory: 'nav.inventory', customPanel: 'nav.custom', pairing: 'nav.devices', system: 'nav.system' };
function current() { const key = location.hash.slice(1); return Object.hasOwn(pages, key) ? key : 'overview'; }

// ---- inventory ----
let stockItems = [], stockFilter = 'all';
function stockStatus(expiry, today, until) { return expiry < today ? 'expired' : expiry <= until ? 'soon' : 'ok'; }
function renderStock(now = new Date()) {
  const today = dateKey(now), limit = new Date(now); limit.setDate(limit.getDate() + 3);
  const until = dateKey(limit), counts = { all: stockItems.length, expired: 0, soon: 0, ok: 0 };
  const body = el('items'); body.replaceChildren(); let visible = 0;
  for (const i of stockItems) {
    const state = stockStatus(i.expiry, today, until); counts[state]++;
    if (stockFilter !== 'all' && state !== stockFilter) continue;
    const badge = document.createElement('span'); badge.className = 'stock-' + state;
    badge.textContent = state === 'expired' ? tr('stock.expired') : state === 'ok' ? tr('stock.ok') : i.expiry === today ? tr('stock.today') : tr('stock.soon');
    row(body, [i.name, displayDate(i.expiry), i.location, badge]); visible++;
  }
  if (!visible) row(body, [stockItems.length ? tr('stock.emptyFilter') : tr('stock.empty'), '—', '—', '—']);
  for (const button of document.querySelectorAll('#stockFilters button')) {
    const key = button.dataset.stock; button.textContent = tr('stock.' + key) + ' (' + num(counts[key]) + ')';
    button.setAttribute('aria-pressed', String(stockFilter === key));
  }
}
for (const button of document.querySelectorAll('#stockFilters button')) button.onclick = () => { stockFilter = button.dataset.stock; renderStock(); };

// ---- page refresh ----
async function refresh() {
  try {
    const page = current();
    if (page === 'overview') {
      const until = new Date(); until.setDate(until.getDate() + 3);
      const s = await req('/admin/overview?until=' + dateKey(until));
      el('itemCount').textContent = num(s.items); el('deviceCount').textContent = num(s.devices);
      el('dueCount').textContent = num(s.due); el('worldCount').textContent = s.world == null ? '—' : num(s.world);
    } else if (page === 'inventory') {
      stockItems = await req('/admin/inventory'); renderStock();
    } else if (page === 'pairing') {
      const devices = await req('/admin/devices'); el('devices').replaceChildren();
      for (const d of devices) {
        const b = document.createElement('button'); b.textContent = tr('pairing.revoke'); b.className = 'secondary';
        b.onclick = async () => { if (confirm(tr('pairing.confirmRevoke', { name: d.name }))) try { await req('/admin/devices/' + encodeURIComponent(d.id), 'DELETE'); await refresh(); } catch (e) { err(e); } };
        row(el('devices'), [d.name, stamp(d.last_seen), b]);
      }
    } else if (page === 'catalog') await catalogRefresh();
    else if (page === 'system') await systemRefresh();
    else await products();
    el('connection').textContent = tr('conn.online');
  } catch (e) { err(e); el('connection').textContent = tr('conn.lost'); }
}
function renderSection() {
  const page = current();
  for (const key of Object.keys(pages)) el(key).hidden = key !== page;
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === '#' + page) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
  }
  el('pageTitle').textContent = tr(pages[page]);
  el('pageSubtitle').hidden = page !== 'overview'; el('status').textContent = '';
  window.scrollTo(0, 0); return refresh();
}
window.addEventListener('hashchange', () => { if (signed) renderSection(); });

// ---- catalogs ----
// Set when the administrator starts an update: the outcome is shown once the
// server reports a new attempt that is no longer running or queued.
let catalogRequest = null, catalogResult = '';
async function catalogRefresh() {
  try {
    const s = await req('/admin/catalog');
    if (catalogRequest && !s.running && !s.queued && (s.last_attempt || 0) !== catalogRequest.since) {
      catalogRequest = null;
      // Errors are shown in red below; otherwise the server note or "completed".
      catalogResult = s.error ? '' : (s.note || tr('catalog.done'));
    }
    if (!catalogRequest) el('catalogNote').textContent = s.error ? '' : (s.note || catalogResult);
    const [phase, kind] = String(s.phase || 'idle').split(':');
    const names = { food: tr('source.food'), beauty: tr('source.beauty'), petfood: tr('source.petfood') };
    el('phase').textContent = (I18N.en['phase.' + phase] ? tr('phase.' + phase) : phase) + (kind ? ' · ' + (names[kind] || kind) : '');
    const done = s.sources_done || [];
    for (const k of Object.keys(names)) el('step-' + k).className = 'step ' + (kind === k && s.running ? 'active' : done.includes(k) ? 'done' : '');
    const total = phase === 'download' ? s.bytes_total : phase === 'conversion' ? s.rows_total : null;
    const n = phase === 'download' ? s.bytes_done : s.rows_done;
    const pct = total > 0 ? Math.min(100, n / total * 100) : phase === 'ready' ? 100 : null;
    const bar = el('progress');
    if (pct === null && s.running) bar.removeAttribute('value'); else bar.value = pct ?? 0;
    el('percent').textContent = pct === null ? '' : pct.toFixed(1) + '%';
    el('detail').textContent = phase === 'download' ? bytes(s.bytes_done) + ' / ' + bytes(s.bytes_total)
      : phase === 'conversion' ? tr('catalog.rows', { n: num(s.rows_done) + (s.rows_total ? ' / ' + num(s.rows_total) : ''), ok: num(s.accepted) })
      : phase === 'ready' ? tr('catalog.ready', { world: num(s.world_count), regional: num(s.count) })
      : s.running ? tr('catalog.running') : '';
    el('rate').textContent = phase === 'download' && s.bytes_per_second ? bytes(s.bytes_per_second) + '/s' + (s.eta_seconds != null ? ' · ' + tr('catalog.eta', { m: Math.ceil(s.eta_seconds / 60) }) : '') : '';
    el('catalogError').textContent = s.error || '';
    el('worldCount').textContent = s.world_available ? num(s.world_count) : '—';
    el('catalogInfo').textContent = tr('catalog.sizes', { w: bytes(s.world_size), r: bytes(s.regional_size) });
    el('lastSuccess').textContent = tr('catalog.last', { t: stamp(s.last_success) });
    el('fullCatalog').disabled = el('updateCatalog').disabled = !!(s.running || s.queued);
    el('deltaInfo').textContent = [s.mode === 'full' ? tr('catalog.full_mode') : tr('catalog.incr_mode'), tr('catalog.checkpoint', { t: stamp(s.checkpoint) }),
      tr('catalog.deltas', { a: num(s.deltas_done), b: num(s.deltas_total) }), tr('catalog.added', { n: num(s.added) }), tr('catalog.changed', { n: num(s.changed) }),
      tr('catalog.downloaded', { n: bytes(s.downloaded) }), s.missing_code ? tr('catalog.missing', { n: num(s.missing_code) }) : ''].filter(Boolean).join(' · ');
    if (catalogRequest === null) catalogLastAttempt = s.last_attempt || 0;
  } catch (e) { err(e); }
}

// ---- custom products ----
async function products() {
  try {
    const list = await req('/admin/products'), body = el('custom');
    body.replaceChildren();
    for (const product of list) {
      const button = document.createElement('button');
      button.className = 'secondary'; button.textContent = tr('custom.delete');
      button.setAttribute('aria-label', tr('custom.delete') + ' ' + product.name);
      button.onclick = async () => {
        if (!confirm(tr('custom.confirm', { name: product.name, ean: product.ean }))) return;
        button.disabled = true;
        try { await req('/admin/products/' + encodeURIComponent(product.ean), 'DELETE'); await products(); }
        catch (e) { err(e); button.disabled = false; }
      };
      row(body, [product.ean, product.name, button]);
    }
    if (!list.length) row(body, [tr('custom.empty'), '', '']);
  } catch (e) { err(e); }
}

// ---- system & updates ----
// The staged package shown to the administrator; install sends exactly this
// version and SHA-256, the server refuses anything else.
let staged = null;
function kv(parent, label, value) {
  const a = document.createElement('small'), b = document.createElement('small');
  a.textContent = label; b.textContent = value; parent.append(a, b);
}
async function systemRefresh() {
  const s = await req('/admin/system');
  const u = s.update || {};
  const info = el('updateInfo'); info.replaceChildren();
  kv(info, tr('system.version'), s.version);
  if (!u.enabled) kv(info, tr('system.repo'), tr('system.disabled', { r: u.reason || '—' }));
  else {
    kv(info, tr('system.repo'), (u.repo || '—') + (u.auto_install ? ' · ' + tr('system.auto') : ''));
    kv(info, tr('system.keys'), (u.key_ids || []).join(', ') || '—');
    const latest = u.latest ? u.latest.version + (u.latest.version === s.version ? ' (' + tr('system.uptodate') + ')' : '') : '—';
    kv(info, tr('system.latest'), latest);
    kv(info, tr('system.image'), (u.image_version || '—') + (u.latest && u.latest.image_update ? ' · ' + tr('system.imageUpdate') : ''));
    kv(info, tr('system.checked'), stamp(u.checked));
    kv(info, tr('system.current'), u.current || '—');
    kv(info, tr('system.previous'), u.previous || '—');
    if (u.last_result) kv(info, tr('system.last'), [u.last_result.result, u.last_result.version, u.last_result.error].filter(Boolean).join(' · '));
  }
  const busy = !u.enabled || ['checking', 'staging', 'installing'].includes(u.state);
  el('checkUpdate').disabled = el('uploadFile').disabled = busy;
  el('uploadLabel').setAttribute('aria-disabled', String(busy));
  el('updateError').textContent = u.error || '';
  el('updateLog').hidden = !(u.log && u.log.length); el('updateLog').textContent = (u.log || []).join('\n');
  staged = u.staged || null;
  el('stagedBox').hidden = !staged;
  if (staged) {
    el('stagedTitle').textContent = tr('system.staged', { v: staged.version });
    el('stagedDetail').textContent = tr('system.stagedDetail', { s: staged.sha256, k: staged.key_id, src: staged.source });
    el('stagedNotes').hidden = !staged.notes; el('stagedNotes').textContent = staged.notes || '';
  }
  el('rollbackForm').hidden = !(u.enabled && u.previous);
  const body = el('auditRows'); body.replaceChildren();
  for (const ev of s.audit || []) row(body, [stamp(ev.at), ev.event, ev.actor, ev.ip, ev.detail]);
}
function waitRestart() {
  el('status').textContent = tr('system.restarting');
  let tries = 0;
  const poll = setInterval(async () => {
    tries++;
    try { const r = await fetch('/health', { cache: 'no-store' }); if (r.ok && tries > 3) { clearInterval(poll); location.reload(); } }
    catch (_) { /* restarting */ }
    if (tries > 90) clearInterval(poll);
  }, 2000);
}
el('checkUpdate').onclick = async () => {
  el('updateError').textContent = tr('system.checking');
  try { await req('/admin/update/check', 'POST'); } catch (e) { err(e); }
  await systemRefresh().catch(err);
};
el('uploadLabel').onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); el('uploadFile').click(); } };
el('uploadFile').onchange = async () => {
  const file = el('uploadFile').files[0];
  if (!file) return;
  el('updateError').textContent = tr('system.uploading');
  try { await req('/admin/update/upload', 'POST', null, file); } catch (e) { err(e); }
  el('uploadFile').value = '';
  await systemRefresh().catch(err);
};
el('installForm').onsubmit = async e => {
  e.preventDefault();
  if (!staged || !confirm(tr('system.confirmInstall', { v: staged.version }))) return;
  try {
    await req('/admin/update/install', 'POST', { password: el('installPassword').value, version: staged.version, sha256: staged.sha256 });
    el('installPassword').value = ''; waitRestart();
  } catch (e) { err(e); }
};
el('rollbackForm').onsubmit = async e => {
  e.preventDefault();
  if (!confirm(tr('system.confirmRollback'))) return;
  try { await req('/admin/update/rollback', 'POST', { password: el('rollbackPassword').value }); el('rollbackPassword').value = ''; waitRestart(); }
  catch (e) { err(e); }
};

// ---- session and actions ----
async function openDash() { view(true); await renderSection(); }
el('loginForm').onsubmit = async e => {
  e.preventDefault();
  try { await req('/admin/login', 'POST', { username: el('user').value, password: el('password').value, otp: el('otp').value }); el('password').value = ''; el('otp').value = ''; el('loginError').textContent = ''; await openDash(); }
  catch (e) { el('otp').value = ''; el('loginError').textContent = e.message; }
};
el('logout').onclick = async () => { try { await req('/admin/logout', 'POST'); el('qr').replaceChildren(); view(false); } catch (e) { err(e); } };
el('refresh').onclick = refresh;
let catalogLastAttempt = 0;
async function startCatalog(mode) {
  try {
    await req('/admin/catalog/refresh' + (mode === 'full' ? '?mode=full' : ''), 'POST');
    catalogRequest = { since: catalogLastAttempt }; catalogResult = '';
    el('updateCatalog').disabled = el('fullCatalog').disabled = true;
    el('catalogNote').textContent = tr('catalog.requested');
    setTimeout(catalogRefresh, 1200);
  } catch (e) { err(e); }
}
el('updateCatalog').onclick = () => startCatalog('incremental');
el('fullCatalog').onclick = () => { if (confirm(tr('catalog.confirmFull'))) startCatalog('full'); };
el('pairForm').onsubmit = async e => {
  e.preventDefault();
  try {
    const p = await req('/admin/pair', 'POST', { password: el('pairPassword').value });
    el('pairPassword').value = '';
    const img = document.createElement('img'), t = document.createElement('small');
    img.src = p.qr; img.alt = tr('pairing.qrAlt'); t.textContent = tr('pairing.valid', { t: stamp(p.expires) });
    el('qr').replaceChildren(img, t);
  } catch (e) { err(e); }
};
el('productForm').onsubmit = async e => {
  e.preventDefault();
  try { await req('/admin/products', 'POST', { ean: el('ean').value, name: el('name').value }); e.target.reset(); await products(); } catch (e) { err(e); }
};

applyI18n();
req('/admin/session').then(openDash).catch(() => view(false));
setInterval(() => { if (signed && current() === 'catalog' && !document.hidden) catalogRefresh(); }, 2000);
setInterval(() => { if (signed && current() !== 'catalog' && !document.hidden) refresh(); }, 15000);
