# ExpiryLens - shared home inventory with expiry dates
# Copyright (C) 2026 Leproide
# Author: https://github.com/Leproide
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Server-side messages in English and Italian.

The language is chosen per request: APP_LANG=it|en forces one, APP_LANG=auto
(default) follows the client (X-ExpiryLens-Lang header sent by the console,
then Accept-Language). Background work stores message keys, not text, so the
console shows them in the language of whoever reads them.
"""
import os

SUPPORTED = ("en", "it")

MESSAGES = {
    "en": {
        "bad_credentials": "Wrong username, password or authenticator code",
        "totp_not_configured": "Console sign-in is disabled until the authenticator is configured on the host: docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup (see the README, section Authenticator).",
        "totp_needs_image": "Console sign-in is disabled until the authenticator is configured. This container image is older than 0.9.0: on the host first update the image (deploy.py update, see the README), then run: docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup",
        "session_expired": "Invalid credentials or session expired",
        "too_many_attempts": "Too many failed attempts. Try again in a few minutes.",
        "reauth_required": "Enter the administrator password again to confirm.",
        "admin_password_weak": "ADMIN_PASSWORD is missing or shorter than 12 characters: set it in .env and restart.",
        "request_rejected": "Request rejected",
        "token_required": "Device token required",
        "device_unauthorized": "Device not authorized",
        "public_url_missing": "Set PUBLIC_URL in .env",
        "pair_code_invalid": "Code expired or already used",
        "scope_invalid": "Invalid scope",
        "catalog_unavailable": "Catalog not available",
        "mode_invalid": "Invalid mode",
        "update_in_progress": "An update is already running",
        "ean_invalid": "Invalid EAN",
        "product_unknown": "Unknown product",
        "update_refused": "Update refused: {error}",
        "package_too_large": "Package too large (max 20 MiB)",
        # Catalog importer
        "note_recovery": "Delta withdrawn upstream, full recovery",
        "note_index_unavailable": "Delta index unavailable: {error}",
        "gap_no_reference": "Base has no time reference",
        "gap_index_stale": "OFF index not updated for more than 72 hours",
        "gap_range": "OFF interval missing or ambiguous",
        "gap_delta_withdrawn": "Delta withdrawn: {name}",
        "note_waiting_snapshot": "{reason} · waiting for a new OFF snapshot",
        "note_snapshot_only": "Full snapshot available; delta interval not yet covered",
        "note_no_new_delta": "No new delta from Open Food Facts: catalogs already up to date",
        "note_cached_snapshot": "Using the snapshot already downloaded",
        "note_delta_withdrawn_next": "Delta withdrawn; will check again next time",
        "err_base_before_checkpoint": "The available base precedes the published checkpoint",
        "err_incomplete_recovery": "Incomplete recovery: published checkpoint kept",
        "err_regional_corrupt": "Regional catalog damaged",
        "err_sqlite_invalid": "Invalid SQLite file",
        "err_parquet_schema": "Invalid Parquet schema",
        "err_tsv_format": "Invalid TSV format",
        "err_not_https": "Source is not HTTPS",
        "err_download_incomplete": "Incomplete download",
        "err_download_too_large": "Download larger than CATALOG_MAX_DOWNLOAD_GB",
        "err_timestamp_range": "Product timestamp outside the OFF interval",
        "err_no_codes": "Source has no product codes at all",
        "err_empty_catalog": "Empty catalog: {kind}",
        "off_metadata_too_large": "OFF metadata too large",
        "off_index_format": "Unknown OFF index format",
        "off_span_invalid": "Invalid OFF interval",
        "off_index_empty": "Empty OFF index",
        "off_snapshot_missing": "Official snapshot missing",
        "off_snapshot_unversioned": "Snapshot has no version",
        "off_record_format": "Invalid OFF record format",
    },
    "it": {
        "bad_credentials": "Nome utente, password o codice dell'autenticatore errati",
        "totp_not_configured": "L'accesso alla console è disattivato finché l'autenticatore non viene configurato sull'host: docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup (vedi il README, sezione Autenticatore).",
        "totp_needs_image": "L'accesso alla console è disattivato finché l'autenticatore non viene configurato. L'immagine di questo container è precedente alla 0.9.0: sull'host aggiorna prima l'immagine (deploy.py update, vedi il README), poi esegui: docker exec -it expirylens-expirylens-1 python /opt/expirylens/bundle/adminctl.py totp setup",
        "session_expired": "Credenziali non valide o sessione scaduta",
        "too_many_attempts": "Troppi tentativi falliti. Riprova tra qualche minuto.",
        "reauth_required": "Inserisci di nuovo la password amministratore per confermare.",
        "admin_password_weak": "ADMIN_PASSWORD assente o più corta di 12 caratteri: impostala nel .env e riavvia.",
        "request_rejected": "Richiesta rifiutata",
        "token_required": "Token del dispositivo richiesto",
        "device_unauthorized": "Dispositivo non autorizzato",
        "public_url_missing": "Configurare PUBLIC_URL nel .env",
        "pair_code_invalid": "Codice scaduto o già utilizzato",
        "scope_invalid": "Ambito non valido",
        "catalog_unavailable": "Catalogo non disponibile",
        "mode_invalid": "Modalità non valida",
        "update_in_progress": "Aggiornamento già in corso",
        "ean_invalid": "EAN non valido",
        "product_unknown": "Prodotto sconosciuto",
        "update_refused": "Aggiornamento rifiutato: {error}",
        "package_too_large": "Pacchetto troppo grande (massimo 20 MiB)",
        "note_recovery": "Delta ritirato, recupero completo",
        "note_index_unavailable": "Indice delta indisponibile: {error}",
        "gap_no_reference": "Base priva di riferimento temporale",
        "gap_index_stale": "Indice OFF fermo da oltre 72 ore",
        "gap_range": "Intervallo OFF mancante o ambiguo",
        "gap_delta_withdrawn": "Delta ritirato: {name}",
        "note_waiting_snapshot": "{reason} · in attesa di un nuovo snapshot OFF",
        "note_snapshot_only": "Snapshot completo disponibile; intervallo delta ancora scoperto",
        "note_no_new_delta": "Nessun nuovo delta da Open Food Facts: cataloghi già aggiornati",
        "note_cached_snapshot": "Uso dello snapshot già scaricato",
        "note_delta_withdrawn_next": "Delta ritirato; verifica al prossimo controllo",
        "err_base_before_checkpoint": "La base disponibile precede il checkpoint già pubblicato",
        "err_incomplete_recovery": "Recupero incompleto: mantenuto il checkpoint pubblicato",
        "err_regional_corrupt": "Catalogo regionale danneggiato",
        "err_sqlite_invalid": "SQLite non valido",
        "err_parquet_schema": "Schema Parquet non valido",
        "err_tsv_format": "Formato TSV non valido",
        "err_not_https": "Sorgente non HTTPS",
        "err_download_incomplete": "Download incompleto",
        "err_download_too_large": "Download più grande di CATALOG_MAX_DOWNLOAD_GB",
        "err_timestamp_range": "Timestamp prodotto fuori intervallo OFF",
        "err_no_codes": "Sorgente interamente priva di codici",
        "err_empty_catalog": "Catalogo vuoto: {kind}",
        "off_metadata_too_large": "Metadati OFF troppo grandi",
        "off_index_format": "Formato indice OFF sconosciuto",
        "off_span_invalid": "Intervallo OFF non valido",
        "off_index_empty": "Indice OFF vuoto",
        "off_snapshot_missing": "Snapshot ufficiale assente",
        "off_snapshot_unversioned": "Snapshot privo di versione",
        "off_record_format": "Formato record OFF non valido",
    },
}


def configured():
    """Language forced by APP_LANG, or '' for automatic selection."""
    value = os.getenv("APP_LANG", "auto").strip().lower()[:2]
    return value if value in SUPPORTED else ""


def pick(*candidates):
    """First supported language among candidates (header values, locale names)."""
    forced = configured()
    if forced:
        return forced
    for candidate in candidates:
        for part in str(candidate or "").split(","):
            code = part.split(";")[0].strip().lower()[:2]
            if code in SUPPORTED:
                return code
    return "en"


def text(key, lang="en", **args):
    """Translated message; unknown keys are returned unchanged."""
    table = MESSAGES.get(lang, MESSAGES["en"])
    template = table.get(key, MESSAGES["en"].get(key, key))
    try:
        return template.format(**args)
    except (KeyError, IndexError, ValueError):
        return template


def message(key, **args):
    """Language-neutral message stored in status files: rendered later."""
    return {"key": key, "args": {k: _arg(v) for k, v in args.items()}}


def _arg(value):
    # Nested messages stay structured; everything else becomes bounded text.
    return value if isinstance(value, dict) else str(value)[:500]


def render(value, lang):
    """Render a stored message (dict from message(), legacy plain text or None)."""
    if isinstance(value, dict) and "key" in value:
        args = {k: render(v, lang) if isinstance(v, dict) else v for k, v in (value.get("args") or {}).items()}
        return text(value["key"], lang, **args)
    if isinstance(value, dict) and "text" in value:
        return str(value["text"])
    return value


class LocalizedError(ValueError):
    """ValueError carrying a message key; str() is the English text."""

    def __init__(self, key, **args):
        self.key = key
        self.args_map = {k: _arg(v) for k, v in args.items()}
        super().__init__(render(message(key, **self.args_map), "en"))

    def stored(self):
        return message(self.key, **self.args_map)
