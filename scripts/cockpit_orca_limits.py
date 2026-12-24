"""W13 E3: lesende, datensparsame Projektion der zwei Orca-Limit-Quellen.

Abhaengigkeiten: cockpit_realkosten.ausgeschoepft/RESET_TOLERANZ,
start_hilfe.verborgen_kwargs; Konsumenten: cockpit_quellen/Erzeuger-Schema.
Keine Kachel, keine Schreiboperation, kein anderer Orca-Befehl.
"""
from datetime import datetime, timedelta
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from zoneinfo import ZoneInfo

from cockpit_realkosten import RESET_TOLERANZ, ausgeschoepft
from start_hilfe import verborgen_kwargs

# Quelle: W13 Weitere Messbefunde / Router-Brief; feste Anzeige-Reihenfolge.
KONTO_PRAEFIXE = {'936dce7b': 'A', '233eed11': 'B', 'bb420c33': 'C'}
FORMAT_VERSION = 1  # Gemessener Orca-Verlaufvertrag 23.12.2026.
KONTO_PRAEFIX_LAENGE = 8  # W13 Weitere Messbefunde: bekannte Konto-Anfaenge.
KONTO_KURZ_LAENGE = 4  # Router-Brief: unbekanntes Konto nur mit den ersten vier Zeichen.
QUELLTEILE = 4  # Orca-Vertrag 23.12.: local|Anbieter|Konto|Fenster.
PUNKT_FELDER = 3  # Derselbe Vertrag: Sekunden, Prozent, Reset-Sekunden.
MILLISEKUNDEN = 1000  # Orca account list: Millisekunden statt Verlaufs-Sekunden.
EIN_TAG = timedelta(days=1)  # W13 Kennzahl 2: Stand/letzte Messung ueber einen Tag alt.
ZONE = ZoneInfo('Europe/Berlin')  # W13: Ortszeit mit Zone.
ORCA_SEKUNDEN = 60  # Bestand herzschlag.ORCA_SEKUNDEN, kein groesseres Budget.
VERLAUF_PFAD = Path(os.environ.get('APPDATA', ''), 'orca', 'orca-usage-readings.json')
ANDERE = (('codex', 'weekly', 'codex', 'weekly', 'ChatGPT/Codex', 'Woche'),
          ('opencode-go', 'weekly', 'opencodeGo', 'weekly', 'opencode-go', 'Woche'),
          ('opencode-go', 'monthly', 'opencodeGo', 'monthly', 'opencode-go', 'Monat'),
          ('antigravity', 'gemini-weekly', 'antigravity', 'gemini-weekly', 'Agy (Gemini)', 'Woche'))


class FormatFehler(ValueError):
    """Nur feste Diagnosen, niemals fremde Rohfelder oder Dateipfade."""


def _orca_weg():
    """Aufloesung wie herzschlag._orca_weg, ohne dessen Import-Nebenwirkungen.

    herzschlag fuegt beim Import sys.path hinzu und importiert worker_start
    samt breiter Schreib-Infrastruktur. Deshalb hier nur dessen Pfadauflösung.
    """
    roh = (os.environ.get('KS_ORCA_BIN') or '').strip()
    if roh.startswith('['):
        try:
            befehl = json.loads(roh)
        except json.JSONDecodeError:
            raise OSError('Orca-Programmweg ungueltig') from None
        if not isinstance(befehl, list) or not befehl or not all(isinstance(s, str) and s for s in befehl):
            raise OSError('Orca-Programmweg ungueltig')
    else:
        befehl = [roh or 'orca']
    gefunden = shutil.which(befehl[0])
    befehl[0] = gefunden or befehl[0]
    if not gefunden and not roh:
        lokal = os.environ.get('LOCALAPPDATA')
        if lokal:
            installation = Path(lokal, 'Programs', 'orca', 'resources', 'bin', 'orca.exe')
            if installation.is_file():
                befehl[0] = str(installation)
    return befehl


def _kommando():
    # Nicht cq.aufruf: dessen stderr-Durchreichen koennte Kontonamen verraten.
    # Derselbe fensterlose Start; Prozessfehler gehen bereinigt in cq.main (Exit 1).
    try:
        p = subprocess.run([*_orca_weg(), 'account', 'list', '--json'],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8',
            timeout=ORCA_SEKUNDEN, **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        raise subprocess.TimeoutExpired('orca account list --json', ORCA_SEKUNDEN) from None
    except OSError:
        raise OSError('Orca-Limit-Aufruf fehlgeschlagen') from None
    if p.returncode:
        raise subprocess.CalledProcessError(p.returncode, 'orca account list --json')
    return p.stdout


def _zahl(wert):
    if type(wert) not in (int, float) or not math.isfinite(wert):
        raise FormatFehler('Zahl erwartet')
    return wert


def _zeit(wert, teiler=1):
    try:
        return datetime.fromtimestamp(_zahl(wert) / teiler, ZONE)
    except (ValueError, OverflowError, OSError):
        raise FormatFehler('Zeit ungueltig') from None


def _objekt(wert):
    if not isinstance(wert, dict):
        raise FormatFehler('Objekt erwartet')
    return wert


def _konto(ident):
    if not isinstance(ident, str) or not re.fullmatch(r'[A-Za-z0-9-]+', ident):
        raise FormatFehler('Konto-Kennung ungueltig')
    return KONTO_PRAEFIXE.get(ident[:KONTO_PRAEFIX_LAENGE], 'Konto ' + ident[:KONTO_KURZ_LAENGE])


def _verlauf(roh):
    roh = _objekt(roh)
    if type(roh.get('version')) is not int or roh['version'] != FORMAT_VERSION:
        raise FormatFehler('Version unbekannt')
    series = _objekt(roh.get('series'))
    reihen = {}
    for key, row in series.items():
        teile = key.split('|')
        if len(teile) != QUELLTEILE:
            continue  # Fremde/unbenoetigte Reihen sind kein Limit dieses Vertrags.
        welt, provider, ident, fenster = teile
        benoetigt = (provider == 'claude' and fenster == 'weekly') or any(
            (provider, fenster) == (p, f) for p, f, *_ in ANDERE)
        if welt != 'local' or not benoetigt:
            continue
        row = _objekt(row)
        punkte = row.get('points')
        if not isinstance(punkte, list):
            raise FormatFehler('Punkte-Liste erwartet')
        reihen[provider, ident, fenster] = []
        for p in punkte:
            if not isinstance(p, list) or len(p) != PUNKT_FELDER:
                raise FormatFehler('Punkt ungueltig')
            zeit, prozent = _zeit(p[0]), _zahl(p[1])
            if p[2] is not None:
                reihen[provider, ident, fenster].append((zeit, prozent, _zeit(p[2])))
    return reihen


def _stand(roh, feld):
    if roh is None:
        return None, False
    roh = _objekt(roh)
    status = roh.get('status')
    if status is not None and not isinstance(status, str):
        raise FormatFehler('Status ungueltig')
    error = roh.get('error')
    if error is not None and not isinstance(error, str):
        raise FormatFehler('Fehlerfeld ungueltig')
    abgelaufen = isinstance(error, str) and 'sign in again' in error.lower()
    wert = roh.get(feld)
    if feld == 'gemini-weekly':
        buckets = [] if roh.get('buckets') is None else roh['buckets']
        if not isinstance(buckets, list):
            raise FormatFehler('Buckets ungueltig')
        passende = [_objekt(b) for b in buckets if _objekt(b).get('id') == feld]
        if len(passende) > 1:
            raise FormatFehler('Bucket mehrdeutig')
        wert = passende[0] if passende else None
    # Auch ein Fehler-Datensatz wird auf benoetigte Felder geprueft.
    if wert is not None:
        wert = _objekt(wert)
        prozent = _zahl(wert.get('usedPercent'))
        reset = (None if wert.get('resetsAt') is None
                 else _zeit(wert['resetsAt'], MILLISEKUNDEN))
        stand = _zeit(roh.get('updatedAt'), MILLISEKUNDEN)
        if status == 'ok':
            return (stand, prozent, reset), abgelaufen
    return None, abgelaufen


def _zusammenfuehren(alt, neu):
    """Juengsten Messstand waehlen, Anmelde-Fehler unabhaengig bewahren."""
    if alt is None:
        return neu
    stand = alt[0]
    if neu[0] is not None and (stand is None or neu[0][0] > stand[0]):
        stand = neu[0]
    return stand, alt[1] or neu[1]


def _antwort(roh):
    result = _objekt(_objekt(roh).get('result'))
    rates = _objekt(result.get('rateLimits'))
    claude = _objekt({} if result.get('claude') is None else result['claude'])
    konten = {}
    bekannte_ids = set()
    accounts = [] if claude.get('accounts') is None else claude['accounts']
    if not isinstance(accounts, list):
        raise FormatFehler('Konten-Liste ungueltig')
    for row in accounts:
        ident = _objekt(row).get('id')
        _konto(ident)
        bekannte_ids.add(ident)
    aktiv = claude.get('activeAccountId')
    if aktiv is not None:
        name = _konto(aktiv)
        bekannte_ids.add(aktiv)
        konten[name] = (None, False)
    roh_claude = rates.get('claude')
    metadata = _objekt(roh_claude).get('usageMetadata') if roh_claude is not None else None
    reading = _objekt(metadata).get('readingAccount') if metadata is not None else None
    gemessen = _objekt(reading).get('accountId') if reading is not None else None
    ident = gemessen if gemessen is not None else aktiv
    claude_stand = _stand(roh_claude, 'weekly')
    nicht_zugeordnet = None
    if ident is not None:
        konten[_konto(ident)] = claude_stand
    else:
        nicht_zugeordnet = claude_stand
    inaktive = [] if rates.get('inactiveClaudeAccounts') is None else rates['inactiveClaudeAccounts']
    if not isinstance(inaktive, list):
        raise FormatFehler('Inaktive Konten ungueltig')
    for row in inaktive:
        row = _objekt(row)
        ident = row.get('accountId')
        name = _konto(ident)
        bekannte_ids.add(ident)
        neu = _stand(row.get('rateLimits'), 'weekly')
        konten[name] = _zusammenfuehren(konten.get(name), neu)
    andere = [_stand(rates.get(cmd), feld) for _, _, cmd, feld, _, _ in ANDERE]
    return konten, andere, bekannte_ids, nicht_zugeordnet


def _zeile(punkte, aktuell, jetzt):
    stand, abgelaufen = aktuell
    gueltig = [p for p in punkte if p[0] <= jetzt]
    if stand is not None and stand[0] > jetzt:
        stand = None  # Eine zukuenftige Messung ist kein aktueller Stand.
    aus_kommando = stand is not None
    verlauf = max(gueltig, default=None, key=lambda p: p[0])
    if verlauf is not None and (stand is None or verlauf[0] > stand[0]):
        stand = verlauf
    prefix = 'Anmeldung abgelaufen' if abgelaufen else ('' if aus_kommando else 'kein aktueller Stand')
    if stand is None:
        return dict(prozent=None, stand=None, reset=None,
                    text=(prefix + ', ' if abgelaufen else '') + 'unbekannt', pillen=['Stand unbekannt'])
    zeit, wert, reset = stand
    prozent = None if reset is not None and reset < jetzt else wert
    wert_text = 'unbekannt' if prozent is None else f'{prozent:g} %'
    datum = 'Stand vom ' + zeit.strftime('%d.%m. %H:%M')
    text = (prefix + ', ' if prefix else '')
    if prefix or jetzt - zeit > EIN_TAG:
        text += datum + ': '
    text += wert_text
    return dict(prozent=prozent, stand=zeit.isoformat(),
                reset=reset.isoformat() if reset is not None else None,
                text=text, pillen=[datum] + (['Reset unbekannt'] if reset is None else []))


def _serialisieren(wert):
    if isinstance(wert, datetime):
        return wert.astimezone(ZONE).isoformat()
    if isinstance(wert, dict):
        return {k: _serialisieren(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [_serialisieren(v) for v in wert]
    return wert


def _unlesbar(quelle):
    return dict(lesbar=False, hinweis='Quelle nicht lesbar: ' + quelle,
                konten=[], anbieter=[], tatsache=None, nicht_zugeordnet=None, entfernte_konten=None)


def lesen(*, jetzt=None):
    try:
        reihen = _verlauf(json.loads(VERLAUF_PFAD.read_text(encoding='utf-8')))
    except (OSError, UnicodeError, json.JSONDecodeError, FormatFehler):
        return _unlesbar('Verlauf')
    try:
        text = _kommando()  # Prozessfehler nicht als Formatfehler verstecken.
        aktuell, andere, bekannte_ids, ohne_konto = _antwort(json.loads(text))
    except (UnicodeError, json.JSONDecodeError, FormatFehler):
        return _unlesbar('Kommando')
    jetzt = datetime.now(ZONE) if jetzt is None else jetzt.astimezone(ZONE)
    konten = {k: [] for k in KONTO_PRAEFIXE.values()}
    entfernte_ids = set()
    entfernte_reihen = []
    for (provider, ident, fenster), punkte in reihen.items():
        if provider == 'claude' and ident != 'default':
            try:
                name = _konto(ident)
            except FormatFehler:
                return _unlesbar('Verlauf')
            if name not in KONTO_PRAEFIXE.values() and ident not in bekannte_ids:
                entfernte_ids.add(ident)
                entfernte_reihen.append((None, punkte))
                continue
            konten.setdefault(name, []).extend(punkte)
    # Die Verwaltungsliste bestaetigt nur die Existenz, sie ist kein Messbeleg.
    # Eigene Reihen stehen bereits in konten; ohne Reihe braucht es einen ok-Stand.
    for ident in bekannte_ids:
        name = _konto(ident)
        stand = aktuell.get(name)
        if stand is not None and stand[0] is not None:
            konten.setdefault(name, [])
    nicht_zugeordnet = 0
    # Nur eigene Reihen sind Belege, nie zuvor zugeordnete Defaults.
    # Entfernte Konten bleiben Gegenbelege, aber niemals moegliche Empfaenger.
    zuordnungsreihen = list(konten.items()) + entfernte_reihen
    defaults = reihen.get(('claude', 'default', 'weekly'), [])
    zuordnung = []
    for punkt in defaults:
        passend = [name for name, punkte in zuordnungsreihen if any(
            abs(p[2] - punkt[2]) < RESET_TOLERANZ for p in punkte)]
        if len(passend) == 1 and passend[0] is not None:
            zuordnung.append((passend[0], punkt))
        else:
            nicht_zugeordnet += 1
    if ohne_konto is not None and ohne_konto[0] is not None:
        stand = ohne_konto[0]
        passend = [name for name, punkte in zuordnungsreihen if stand[2] is not None and any(
            abs(p[2] - stand[2]) < RESET_TOLERANZ for p in punkte)]
        if len(passend) == 1 and passend[0] is not None:
            name = passend[0]
            aktuell[name] = _zusammenfuehren(aktuell.get(name), ohne_konto)
        else:
            nicht_zugeordnet += 1
    for name, punkt in zuordnung:
        if punkt not in konten[name]:
            konten[name].append(punkt)
    # A/B/C zuerst; unbekannte Konten dahinter, deterministisch und ohne volle ID.
    namen = list(KONTO_PRAEFIXE.values()) + sorted(set(konten) - set(KONTO_PRAEFIXE.values()))
    konten = {name: konten[name] for name in namen}
    tatsache = ausgeschoepft(konten, jetzt)
    for name, wochen in tatsache['konten'].items():
        for woche in wochen.values():
            if woche is None or woche['seit'] is None:
                continue
            if min(jetzt, woche['reset']) - woche['letzte_messung'] > EIN_TAG:
                woche['seit_text'] += ' · danach nicht gemessen'
    zeilen = [dict(konto=name, **_zeile(punkte, aktuell.get(name, (None, False)), jetzt))
              for name, punkte in konten.items()]
    anbieter = [dict(anbieter=name, fenster=fenster,
        **_zeile(reihen.get((provider, 'default', window), []), stand, jetzt))
        for (provider, window, _, _, name, fenster), stand in zip(ANDERE, andere)]
    anbieter.append(dict(anbieter='Command Code', fenster='', prozent=None, stand=None,
                         reset=None, text='keine Limit-Quelle', pillen=[]))
    return dict(lesbar=True, hinweis='', konten=zeilen, anbieter=anbieter,
                tatsache=_serialisieren(tatsache), nicht_zugeordnet=nicht_zugeordnet,
                entfernte_konten=len(entfernte_ids))
