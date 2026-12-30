"""W13 E3: lesende, datensparsame Projektion der zwei Orca-Limit-Quellen.

Abhaengigkeiten: cockpit_realkosten.ausgeschoepft/RESET_TOLERANZ,
cockpit_erzeuger.quellprozess; Konsumenten: cockpit_quellen/Erzeuger-Schema.
Keine Kachel, keine Schreiboperation, kein anderer Orca-Befehl.
"""
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from cockpit_realkosten import RESET_TOLERANZ, VOLL_PROZENT, _woche, ausgeschoepft
from cockpit_realkosten_quelle import (NAMENSFOLGE, PROZENT, balken, deutsch, eintrag, kennzahl,
                                       seitendetail, sortierung)
from cockpit_erzeuger import quellprozess

# Quelle: W13 Weitere Messbefunde / Router-Brief; feste Anzeige-Reihenfolge.
KONTO_PRAEFIXE = {'936dce7b': 'A', '233eed11': 'B', 'bb420c33': 'C'}
FORMAT_VERSION = 1  # Gemessener Orca-Verlaufvertrag 23.12.2026.
KONTO_PRAEFIX_LAENGE = 8  # W13 Weitere Messbefunde: bekannte Konto-Anfaenge.
KONTO_KURZ_LAENGE = 4  # Router-Brief: unbekanntes Konto nur mit den ersten vier Zeichen.
QUELLTEILE = 4  # Orca-Vertrag 23.12.: local|Anbieter|Konto|Fenster.
PUNKT_FELDER = 3  # Derselbe Vertrag: Sekunden, Prozent, Reset-Sekunden.
MILLISEKUNDEN = 1000  # Orca account list: Millisekunden statt Verlaufs-Sekunden.
EIN_TAG = timedelta(days=1)  # W13 Kennzahl 2: Stand/letzte Messung ueber einen Tag alt.
KURZES_FENSTER = timedelta(hours=5)  # Orca session/gemini-5h: windowMinutes=300 (30.12.2026).
WOCHEN_FENSTER = timedelta(days=7)  # Orca weekly: windowMinutes=10080.
MONATS_FENSTER = timedelta(days=30)  # Orca monthly: windowMinutes=43200.
ZONE = ZoneInfo('Europe/Berlin')  # W13: Ortszeit mit Zone.
ORCA_SEKUNDEN = 60  # Bestand herzschlag.ORCA_SEKUNDEN, kein groesseres Budget.
VERLAUF_PFAD = Path(os.environ.get('APPDATA', ''), 'orca', 'orca-usage-readings.json')
ANDERE = (('codex', 'weekly', 'codex', 'weekly', 'ChatGPT/Codex', 'Woche'),
          ('opencode-go', 'weekly', 'opencodeGo', 'weekly', 'opencode-go', 'Woche'),
          ('opencode-go', 'monthly', 'opencodeGo', 'monthly', 'opencode-go', 'Monat'),
          ('antigravity', 'gemini-weekly', 'antigravity', 'gemini-weekly', 'Agy (Gemini)', 'Woche'))

KURZE = (('codex', 'session', 'codex', 'session', 'ChatGPT/Codex', '5 Stunden'),
         ('opencode-go', 'session', 'opencodeGo', 'session', 'opencode-go', '5 Stunden'),
         ('antigravity', 'gemini-5h', 'antigravity', 'gemini-5h', 'Agy (Gemini)', '5 Stunden'))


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


# W13 E8b-1 Entscheid 1: Messung 21.12. 0,74 s, rund 13-fache Frist.
# 90 s Langfuse + 10 s bleiben unter 120 s Quelle; Ablauf = Vergleich unlesbar.
KONTEN_FRIST_S = 10


def konten_zahl():
    """Existierende Kennungen, niemals Konto-/Rechnernamen ausgeben."""
    try:
        return len(_antwort(json.loads(_kommando(sekunden=KONTEN_FRIST_S)))[2])
    except (OSError, UnicodeError, json.JSONDecodeError, FormatFehler,
            subprocess.SubprocessError):
        return None


def _kommando(*, sekunden=ORCA_SEKUNDEN):
    # Nicht cq.aufruf: dessen stderr-Durchreichen koennte Kontonamen verraten.
    # Derselbe fensterlose Start; Prozessfehler gehen bereinigt in cq.main (Exit 1).
    try:
        # Datei statt PIPE: unter Windows haelt ein Enkel sonst nach Ablauf
        # die Ausgabe offen. quellprozess beendet und wartet den ganzen Baum.
        with tempfile.TemporaryFile() as aus:
            p = quellprozess([*_orca_weg(), 'account', 'list', '--json'],
                             stdout=aus, stderr=subprocess.DEVNULL, timeout=sekunden)
            aus.seek(0)
            roh = aus.read()
    except subprocess.TimeoutExpired:
        raise subprocess.TimeoutExpired('orca account list --json', sekunden) from None
    except OSError:
        raise OSError('Orca-Limit-Aufruf fehlgeschlagen') from None
    if p.returncode:
        raise subprocess.CalledProcessError(p.returncode, 'orca account list --json')
    return roh.decode('utf-8')


def _zahl(wert):
    if type(wert) not in (int, float) or not math.isfinite(wert):
        raise FormatFehler('Zahl erwartet')
    return wert


def _zeit(wert, teiler=1):
    try:
        return datetime.fromtimestamp(_zahl(wert) / teiler, timezone.utc)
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


def _punkte(row):
    punkte = _objekt(row).get('points')
    if not isinstance(punkte, list):
        raise FormatFehler('Punkte-Liste erwartet')
    reihe = []
    for p in punkte:
        if not isinstance(p, list) or len(p) != PUNKT_FELDER:
            raise FormatFehler('Punkt ungueltig')
        zeit, prozent = _zeit(p[0]), _zahl(p[1])
        reset = None if p[2] is None else _zeit(p[2])
        reihe.append((zeit, prozent, reset))
    return reihe


def _verlauf(roh, *, kurze=False):
    """Kurze Reihen nur fuer lesen; lauf_kosten behaelt seinen Trace-Vertrag."""
    roh = _objekt(roh)
    if type(roh.get('version')) is not int or roh['version'] != FORMAT_VERSION:
        raise FormatFehler('Version unbekannt')
    series = _objekt(roh.get('series'))
    reihen = {}
    form_passt = False
    for key, row in series.items():
        teile = key.split('|')
        if len(teile) != QUELLTEILE:
            continue  # Fremde/unbenoetigte Reihen sind kein Limit dieses Vertrags.
        welt, provider, ident, fenster = teile
        if welt == 'local' and all((provider, ident, fenster)):
            form_passt = True
        benoetigt = (provider == 'claude' and fenster == 'weekly') or any(
            (provider, fenster) == (p, f) for p, f, *_ in (ANDERE + KURZE if kurze else ANDERE))
        if welt != 'local' or not benoetigt:
            continue
        try:
            reihen[provider, ident, fenster] = _punkte(row)
        except FormatFehler:
            if not any((provider, fenster) == (p, f) for p, f, *_ in KURZE):
                raise
            # Orca-Systemgrenze: nur diese kurze Reihe ist unbrauchbar.
            reihen[provider, ident, fenster] = []
    if series and not form_passt:
        raise FormatFehler('Schluesselform unbekannt')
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
    if feld in ('gemini-weekly', 'gemini-5h'):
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
    inaktive = [] if rates.get('inactiveClaudeAccounts') is None else rates['inactiveClaudeAccounts']
    if not isinstance(inaktive, list):
        raise FormatFehler('Inaktive Konten ungueltig')
    for row in inaktive:
        ident = _objekt(row).get('accountId')
        _konto(ident)
        bekannte_ids.add(ident)
    roh_claude = rates.get('claude')
    metadata = _objekt(roh_claude).get('usageMetadata') if roh_claude is not None else None
    reading = _objekt(metadata).get('readingAccount') if metadata is not None else None
    gemessen = _objekt(reading).get('accountId') if reading is not None else None
    ident = (None if gemessen in (None, '') else gemessen) if reading is not None else aktiv
    messwert, abgelaufen = _stand(roh_claude, 'weekly')
    claude_stand = (messwert, False)
    nicht_zugeordnet = None
    unbekanntes_messkonto = False
    if ident is not None:
        name = _konto(ident)
        if ident in bekannte_ids:
            konten[name] = _zusammenfuehren(konten.get(name), claude_stand)
        else:
            nicht_zugeordnet = claude_stand
            unbekanntes_messkonto = True
    else:
        nicht_zugeordnet = claude_stand
    attempted = _objekt(metadata).get('attemptedAccount') if metadata is not None else None
    versucht = _objekt(attempted).get('accountId') if attempted is not None else None
    fehler_id = versucht or aktiv
    if abgelaufen and fehler_id is not None:
        name = _konto(fehler_id)
        konten[name] = _zusammenfuehren(konten.get(name), (None, True))
    for row in inaktive:
        row = _objekt(row)
        ident = row.get('accountId')
        name = _konto(ident)
        bekannte_ids.add(ident)
        neu = _stand(row.get('rateLimits'), 'weekly')
        konten[name] = _zusammenfuehren(konten.get(name), neu)
    andere = [_stand(rates.get(cmd), feld) for _, _, cmd, feld, _, _ in ANDERE]
    kurze = []
    for _, _, cmd, feld, _, _ in KURZE:
        try:
            kurze.append(_stand(rates.get(cmd), feld))
        except FormatFehler:
            # Die lange Seite oben prueft bereits die Anbieter-Huelle.
            # Ein kaputter kurzer Wert darf ihren Stand nicht verdecken.
            kurze.append((None, False))
    return konten, andere, bekannte_ids, nicht_zugeordnet, unbekanntes_messkonto, kurze


def _zeile(punkte, aktuell, jetzt, fenster=WOCHEN_FENSTER):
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
    # W13 E5h: ein bekannter Reset nach dem Messpunkt begrenzt auch
    # einen juengeren Punkt derselben Reihe, dessen Reset-Angabe fehlt.
    # W13 E6: auch ein gueltiger aelterer Kommandostand belegt den Reset.
    kommando = aktuell[0]
    belege = [*gueltig, *([kommando] if kommando is not None and kommando[0] <= jetzt else [])]
    bekannte_resets = [p[2] for p in belege if p[2] is not None and p[0] <= zeit < p[2]]
    veraltet = (reset <= jetzt if reset is not None else
                jetzt - zeit > fenster or any(r <= jetzt for r in bekannte_resets))
    prozent = None if veraltet else wert
    wert_text = 'unbekannt' if prozent is None else f'{prozent:g} %'
    datum = 'Stand vom ' + zeit.astimezone(ZONE).strftime('%d.%m. %H:%M')
    text = (prefix + ', ' if prefix else '')
    if prefix or jetzt - zeit > EIN_TAG:
        text += datum + ': '
    text += wert_text
    return dict(prozent=prozent, stand=zeit.astimezone(ZONE).isoformat(),
                reset=reset.astimezone(ZONE).isoformat() if reset is not None else None,
                text=text, pillen=[datum] + (['Reset unbekannt'] if reset is None else []))


def _serialisieren(wert):
    if isinstance(wert, datetime):
        return wert.astimezone(ZONE).isoformat()
    if isinstance(wert, dict):
        return {k: _serialisieren(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [_serialisieren(v) for v in wert]
    return wert


def _kachel(daten, jetzt=None):
    """W13 E5b: Anzeige fertig aus Python; keine Limits-/Zahlrechnung im HTML.

    Abhaengigkeiten: lesen/_unlesbar -> Schema -> rk_voll und Subrequest
    rk_bringt.tatsache; alte ke_*/lf0 bleiben leer als Konsumenten.
    """
    def zeit(wert):
        return (datetime.fromisoformat(wert).astimezone(ZONE).strftime('%d.%m. %H:%M')
                if wert is not None else 'unbekannt')
    def kurz(text):
        return text.removesuffix(' · danach nicht gemessen')
    def zeile(name, w):
        return dict(name=name, wert=w['text'], breite=max(0, min(PROZENT, w['prozent']))
                    if w['prozent'] is not None else 0,
                    info=[] if w['text'] == 'keine Limit-Quelle' else
                    ['Reset ' + zeit(w['reset']) + ' · Stand ' + zeit(w['stand'])], pillen=[])
    k = dict(text='Quelle nicht lesbar', grund=daten['hinweis'], zeilen=[], konten=[],
             pillen=[], fehlt=[], datenalter='Datenalter: Stand je Konto unbekannt',
             kennzeichnung='', annahme='', kopf_zusatz='', fenster='', details=[], schwelle=VOLL_PROZENT,
             detail=seitendetail([], [], liste_titel='Konten und Anbieter', zaehler='Einträgen'),
             tatsache=dict(text='Quelle nicht lesbar', zeilen=[], pillen=[]))
    if daten['lesbar']:
        t = daten['tatsache']
        voll = sum(w['prozent'] is not None and w['prozent'] >= VOLL_PROZENT for w in daten['konten'])
        unbekannt = sum(w['prozent'] is None for w in daten['konten'])
        k.update(text=f'{voll} von {len(daten["konten"])} voll',
                 grund='Claude-Konten, laufende Woche' + (f' · {unbekannt} unbekannt' if unbekannt else '') +
                       f' · Strich = {VOLL_PROZENT} %',
                 datenalter='Datenalter: Stand je Konto und Anbieter, siehe Zeilen',
                 tatsache=dict(text=t['text'], zeilen=[], pillen=t['pillen']))
        for w in daten['konten']:
            name = w['konto']
            z = zeile('Claude-Konto ' + name.removeprefix('Konto '), w)
            z['wert'] = (f'{w["prozent"]:g}'.replace('.', ',') + ' %'
                         if w['prozent'] is not None else 'unbekannt')
            z['alt'] = bool(w['stand'] and jetzt is not None and
                            jetzt - datetime.fromisoformat(w['stand']) > EIN_TAG)
            z['pillen'] = [p for p in w['pillen'] if not p.startswith('Stand vom ') or z['alt']]
            if w['text'].startswith('Anmeldung abgelaufen'):
                z['pillen'].insert(0, 'Anmeldung abgelaufen')
            wochen = t['konten'][name]
            aktuell, letzte = wochen['laufende_woche'], wochen['letzte_woche']
            if aktuell is not None and aktuell['seit_text'] is not None:
                z['info'].insert(0, 'voll ' + kurz(aktuell['seit_text']))
            else:
                z['info'].insert(0, 'unbekannt' if w['prozent'] is None else
                                 'voll, seit wann unbekannt' if w['prozent'] >= VOLL_PROZENT else 'noch nicht voll')
            z['letzte'] = ('letzte volle Woche: ' + deutsch(letzte['max_prozent']) + ' %'
                           if letzte is not None else 'letzte volle Woche: unbekannt')
            z['letzte_breite'] = max(0, min(PROZENT, letzte['max_prozent'])) if letzte else 0
            for label, woche in wochen.items():
                if woche and woche['seit_text']:
                    label = {'laufende_woche': 'laufende Woche', 'letzte_woche': 'letzte Woche'}[label]
                    k['details'].append('Konto ' + name.removeprefix('Konto ') + ' · ' + label + ': ' + woche['seit_text'])
            k['konten'].append(z)
            k['tatsache']['zeilen'].append(dict(name='Konto ' + name.removeprefix('Konto '),
                wert=('voll ' + kurz(letzte['seit_text']) if letzte and letzte['seit_text'] else
                      'unbekannt' if letzte is None else
                      'nicht bis zum Ende gemessen' if letzte['unvollstaendig'] else 'nicht ausgeschöpft'), breite=0,
                info=[],
                pillen=[]))
        k['zeilen'] = []
        for w in daten['anbieter']:
            z = zeile(w['anbieter'] + (' · ' + w['fenster'] if w['fenster'] else ''), w)
            if w['text'] != 'keine Limit-Quelle':
                z['wert'] = (f'{w["prozent"]:g}'.replace('.', ',') + ' %'
                             if w['prozent'] is not None else 'unbekannt')
            if w['text'].startswith('Anmeldung abgelaufen'):
                z['pillen'].append('Anmeldung abgelaufen')
            k['zeilen'].append(z)
        if daten['nicht_zugeordnet']:
            k['pillen'].append(f'{daten["nicht_zugeordnet"]} Messpunkte ohne Zuordnung')
        if daten['entfernte_konten']:
            k['pillen'].append(f'{daten["entfernte_konten"]} entfernte Konten')
    # W13 E6b: nur die Seite fuehrt Zusatzwissen beim Konto. Die kurze Kachel
    # behaelt ihre bisherigen Zeilen; der danach-nicht-gemessen-Beleg bleibt voll.
    k['tatsache']['detail_zeilen'] = []
    for roh, z in zip(daten['konten'], k['tatsache']['zeilen']):
        wochen = daten['tatsache']['konten'][roh['konto']]
        info = []
        aktuell, letzte = wochen['laufende_woche'], wochen['letzte_woche']
        if aktuell and aktuell['seit_text']:
            info.append('laufende Woche: ' + aktuell['seit_text'])
        # Zeitpunkt/Abstand der letzten Woche steht schon im Zeilenwert.
        if letzte and letzte['seit_text'] and letzte['seit_text'].endswith(' · danach nicht gemessen'):
            info.append('letzte Woche: danach nicht gemessen')
        k['tatsache']['detail_zeilen'].append(dict(z, info=info))
    k['detail'] = _detail(daten, k)
    daten['kachel'] = k
    return daten


def _detail(daten, k):
    """W13 E6: fertige Zeilen der Seite rk_voll aus denselben Werten wie die Kachel."""
    def zeit(wert):
        return (datetime.fromisoformat(wert).astimezone(ZONE).strftime('%d.%m. %H:%M')
                if wert is not None else 'unbekannt')

    def woche(w):
        if w is None:
            return 'unbekannt'
        return ('höchstens ' + deutsch(w['max_prozent']) + ' %' +
                (', voll ' + w['seit_text'] if w['seit_text'] else ', nicht als voll gemessen') +
                ', Reset ' + zeit(w['reset']) + ', letzte Messung ' + zeit(w['letzte_messung']) +
                (', nicht bis zum Ende gemessen' if w['unvollstaendig'] else ''))

    eintraege = []
    if daten['lesbar']:
        for roh, z in zip(daten['konten'], k['konten']):
            wochen = daten['tatsache']['konten'][roh['konto']]
            eintraege.append(eintrag(z['name'], z['wert'], neben='Claude-Konto', info=[
                *z['info'], 'laufende Woche: ' + woche(wochen['laufende_woche']), z['letzte'],
                'letzte volle Woche im Einzelnen: ' + woche(wochen['letzte_woche'])],
                pillen=z['pillen'], balken=[balken('laufend', z['breite']),
                                            balken('letzte', z['letzte_breite'])],
                sort_wert=roh['prozent']))
        for roh, z in zip(daten['anbieter'], k['zeilen']):
            eintraege.append(eintrag(z['name'], z['wert'], neben='Anbieter', info=z['info'],
                pillen=z['pillen'], sort_wert=roh['prozent'],
                balken=[] if z['wert'] == 'keine Limit-Quelle' else [balken('Limit', z['breite'])]))
    return seitendetail([kennzahl('Claude-Konten voll', k['text'], [k['grund']])], eintraege,
                        liste_titel='Konten und Anbieter', zaehler='Einträgen',
                        sortierungen=[sortierung('wert', 'Am vollsten zuerst'), NAMENSFOLGE])


def _unlesbar(quelle):
    return _kachel(dict(lesbar=False, hinweis='Quelle nicht lesbar: ' + quelle,
                konten=[], anbieter=[], kurze_fenster=[], tatsache=None,
                nicht_zugeordnet=None, entfernte_konten=None))


def lesen(*, jetzt=None):
    try:
        reihen = _verlauf(json.loads(VERLAUF_PFAD.read_text(encoding='utf-8')), kurze=True)
    except (OSError, UnicodeError, json.JSONDecodeError, FormatFehler):
        return _unlesbar('Verlauf')
    try:
        text = _kommando()  # Prozessfehler nicht als Formatfehler verstecken.
        aktuell, andere, bekannte_ids, ohne_konto, unbekanntes_messkonto, kurze = _antwort(json.loads(text))
    except (UnicodeError, json.JSONDecodeError, FormatFehler):
        return _unlesbar('Kommando')
    jetzt = (datetime.now(timezone.utc) if jetzt is None else jetzt).astimezone(timezone.utc)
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
        if punkt[2] is None:
            continue  # Anzeige ohne Reset erlaubt, Zuordnungsbeleg nicht.
        passend = [name for name, punkte in zuordnungsreihen if any(
            p[2] is not None and abs(p[2] - punkt[2]) < RESET_TOLERANZ for p in punkte)]
        if len(passend) == 1 and passend[0] is not None:
            zuordnung.append((passend[0], punkt))
        else:
            nicht_zugeordnet += 1
    if ohne_konto is not None and ohne_konto[0] is not None:
        stand = ohne_konto[0]
        passend = [name for name, punkte in zuordnungsreihen
                   if not unbekanntes_messkonto and stand[2] is not None and any(
            p[2] is not None and abs(p[2] - stand[2]) < RESET_TOLERANZ for p in punkte)]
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
    wochenreihen = {name: [p for p in punkte if p[2] is not None]
                    for name, punkte in konten.items()}
    tatsache = ausgeschoepft(wochenreihen, jetzt)
    for name, wochen in tatsache['konten'].items():
        for woche in wochen.values():
            if woche is None or woche['seit'] is None:
                continue
            if min(jetzt, woche['reset']) - woche['letzte_messung'] > EIN_TAG:
                woche['seit_text'] += ' · danach nicht gemessen'
    zeilen = [dict(konto=name, **_zeile(punkte, aktuell.get(name, (None, False)), jetzt))
              for name, punkte in konten.items()]
    # W13 E8a-3: nur eine zuvor volle laufende Woche berichtigen, und nur
    # aus genau dem Stand, den _zeile nach dem Quellenvergleich anzeigt.
    for zeile in zeilen:
        wochen = tatsache['konten'][zeile['konto']]
        woche = wochen['laufende_woche']
        if (woche is not None and woche['seit'] is not None
                and zeile['stand'] is not None and zeile['prozent'] is not None
                and zeile['prozent'] < VOLL_PROZENT
                and datetime.fromisoformat(zeile['stand']) > woche['letzte_messung']
                # Ein kleinerer Stand im selben Reset-Fenster widerlegt nicht,
                # dass diese Woche bereits als voll gemessen wurde.
                and (zeile['reset'] is None or abs(datetime.fromisoformat(
                    zeile['reset']) - woche['reset']) >= RESET_TOLERANZ)):
            wochen['laufende_woche'] = (_woche(
                [(datetime.fromisoformat(zeile['stand']), zeile['prozent'])],
                datetime.fromisoformat(zeile['reset'])) if zeile['reset'] is not None else None)
    anbieter = [dict(anbieter=name, fenster=fenster,
        **_zeile(reihen.get((provider, 'default', window), []), stand, jetzt,
                 MONATS_FENSTER if window == 'monthly' else WOCHEN_FENSTER))
        for (provider, window, _, _, name, fenster), stand in zip(ANDERE, andere)]
    anbieter.append(dict(anbieter='Command Code', fenster='', prozent=None, stand=None,
                         reset=None, text='keine Limit-Quelle', pillen=[]))
    kurze_fenster = [dict(anbieter=name, fenster=fenster,
        **_zeile(reihen.get((provider, 'default', window), []), stand, jetzt, KURZES_FENSTER))
        for (provider, window, _, _, name, fenster), stand in zip(KURZE, kurze)]
    return _kachel(dict(lesbar=True, hinweis='', konten=zeilen, anbieter=anbieter,
                kurze_fenster=kurze_fenster,
                tatsache=_serialisieren(tatsache), nicht_zugeordnet=nicht_zugeordnet,
                entfernte_konten=len(entfernte_ids)), jetzt=jetzt)
