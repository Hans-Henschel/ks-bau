#!/usr/bin/env python3
"""Schritt 0 des KI-Newsfeeds: nur GET/gh-Lesen, kein Modell, keine Dateien schreiben.

--json: genau ein Objekt. --nur-pruefen: Konfiguration/Eingaben lokal pruefen,
keine Netz- oder gh-Aufrufe. Pfade relativ zum Skript-Repo, nicht zum CWD.
--berichte: JSON-Liste von GitHub-Kommentaren {body, created_at}; body enthaelt
<!-- worker-newsfeed: {"stand": ISO, "urls": [...], "suchbegriffe": [...]} -->.
--suchliste: JSON {suchliste: [{suchbegriff: str}]} aus der geprueften E5-Liste.
Leere Liste ist erlaubt; E5 prueft zusaetzlich Anzahl, Herkunft und Beobachtungsliste.
--stichwort: wiederholbar; lokales git grep -F -l, keine feste Themenliste.
"""
import argparse
import calendar
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlencode, urljoin, urlsplit

import feedparser
import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import wurzeln  # noqa: E402  (Papier-Namen)
import worker_tafel  # noqa: E402  (Werkstatt-Wurzel)

def werkstatt_wurzel():
    """Werkstatt-Wurzel der Worker (docs/worker/*): `REPO_ROOT` > Hauptordner aus `wurzeln.systemorte()`;
    kein stilles Umschalten (Regel in `worker_tafel.werkstatt_wurzel`), fehlende Werkstatt bricht laut ab."""
    return worker_tafel.werkstatt_wurzel()


WERKSTATT = werkstatt_wurzel()  # Lese-Ort von docs/worker/* (nicht der __file__-Ort)

# Alle BAUCH-Werte sind aus BAUPLAN_SYS-WORKER-01_W7_KI-Newsfeed, Pipeline-Werte.
REPO_TAGE = 14  # Router-Lesart: nur Repos mit Push innerhalb 14 Tagen.
COMMIT_TITEL = 60  # BAUCH: Rest nur in Haeufigkeit/Zaehler, nicht im Titel-Auszug.
ISSUE_TITEL = 40  # BAUCH: Issues und PRs gemeinsam; Rest explizit gezaehlt.
FEED_EINTRAEGE = 20  # BAUCH: neueste datierte Eintraege im Fenster je Quelle.
# HN_ABRUFE = 20 · Quelle: SUCH_MAX (die Suchliste ist auf hoechstens 20 Begriffe geprueft; Router-Entscheid E2, #2759) ·
# Konsequenz: bis zu 20 HTTP-Abrufe bei hn.algolia.com je Stufe (bis 80 je Lauf bei vier Stufen); eine Rate-Grenze ist
# nicht bekannt, mindestabstand_host_s gilt weiter; ein Ueberlauf bliebe laut ueber suchbegriffe_nicht_gelesen.
HN_ABRUFE = 20
AUSZUG_ZEICHEN = 600  # BAUCH: Mehrzeichen pro Kandidat gezaehlt.
ERST_FENSTER = 7  # BAUCH: ohne letzten Bericht sieben Tage.
MAX_FENSTER = 14  # BAUCH: aeltere Luecke nicht mit Nachrichten auffuellen.
URL_BERICHTE = 7  # BAUCH: URL-Gedaechtnis aus den letzten sieben Berichten.
BEGRIFF_TAGE = 14  # BAUCH: bekannte Suchbegriffe aus zwei Wochen.
# #2585 E8: Stufe 1 sucht mindestens 24 Stunden (Berichts-stand ist die Mitternacht des Berichtstags, ein zweiter Lauf
# am selben Tag hatte nur 6 bis 13 Stunden Fenster; Messung 2026-11-19: 13,3 h 15 Kandidaten, 24 h 40).
# Konsequenz: mehr Kandidaten, das URL-Gedaechtnis haelt Doppelmeldungen auf.
MIN_FENSTER_STUNDEN = 24
HTTP_STILLE = 30  # Plan: requests read timeout, Stille zwischen Bytes, keine Lauf-Stoppuhr.
RETRIES = 1  # Plan / Hans-Auftrag W7-E2: einmal wiederholen, auch HTTP 429; dann Fehlerblock.
API_SEITE = 100  # GitHub REST per_page-Maximum; vollstaendig paginieren, kein Ergebnislimit.
REPO_START = 100  # gh repo list Startseite; bei voller Antwort verdoppeln, kein Repo-Cut.
SUCH_ZEICHEN = 80  # Plan Suchlisten-Pruefung: maximale Laenge pro Begriff.
# BAUPLAN W7, Pipeline-Werte (BAUCH): Abweichung -> ein Neuaufruf,
# danach Teilbefund.
SUCH_MIN = 10
SUCH_MAX = 20
SEITLICH_MIN = 3
SEITLICH_MAX = 5
SUCH_NEUAUFRUFE = 1
KONTEXT_ZEICHEN = 6000
# Lokale Dateibelege erhalten ein Kontext-Budget gleicher Groesse (Plan:
# Kontext 6000 Zeichen); Rest explizit zaehlen, nie ungegrenzt zum Schreiber.
GREP_ZEICHEN = KONTEXT_ZEICHEN
# E4 (#2585): Themen-Prompt-Budget, vorher 60000 (reichte nicht: Messung 2026-11-19, 6 Repos,
# Prompt 134035 Zeichen mit vollem haeufigkeit, 67360 mit 30 Woertern je Repo, 65586 ohne).
# Wert 100000 Zeichen = ca. 25000 Tokens (4 Zeichen je Token, BAUCH); Quelle: gemessen 67360 Zeichen bei
# 6 Repos, 100000 sind ca. +48 % Puffer fuer wachsende Repo-Zahl (BAUCH). Kontextfenster: die Quelle
# docs/referenz/REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten.md (Tabelle ctx) nennt 200k Tokens fuer die dort
# gelisteten Modelle (claude-haiku, deepseek-flash); fuer nicht gelistete routing-freigegebene Modelle
# (gemini-3.8-flash-*, opencode/qwen3.8-flash) ist es ungemessen, 25000 Tokens liegen weit unter ueblichen Fenstern.
# Konsequenz: mehr Tokens je Lauf; reicht es nicht, meldet der Lauf laut "N Repos nicht gelesen".
THEMEN_PROMPT_ZEICHEN = 100000
# E4: haeufigste Woerter je Repo im Themen-Prompt (Entwurf 30 bestaetigt: 30 Woerter kosten nur
# 1774 Zeichen mehr als gar keine, das volle Woerterbuch dagegen 68449). Konsequenz: seltene
# Woerter fehlen im Prompt; die Commit-Titel bleiben vollstaendig.
HAEUFIGKEIT_WOERTER = 30
# E4: eigenes Budget fuer den Repo-Auszug im Rueckfall ohne Themen-KI (vorher KONTEXT_ZEICHEN 6000,
# Lauf 2026-11-19: 4633 Zeilen ungelesen). Wert 30000 Zeichen = ein Viertel von
# worker_start.TEXT_PROMPT_MAX (120000), BAUCH. Konsequenz: wird der Schreiber-Prompt dadurch
# groesser als 120000, kappt text_prompt laut die aeltesten Kandidaten.
REPO_AUSZUG_ZEICHEN = 30000
# E6c (#2585): Ideen-Tickets (Unter-Tickets des Sammel-Tickets mit der Marke `idee`) sind die Quelle fuer Ideen.
# Wert 600 Zeichen je Ideen-Text · Quelle: BAUCH (eine Idee ist ein Ticket-Text mit kurzer Beschreibung; heute
# 0 Eintraege, keine Messbasis; nach den ersten echten Ideen-Tickets pruefen) · Konsequenz: laengere Texte werden
# abgeschnitten; die Zahl der gekuerzten Eintraege steht im Fehlerblock des Berichts (kein stilles Kappen).
IDEEN_TEXT_ZEICHEN = 600
# 200 Zeichen Lesefehler-Grund der Ideen-Tickets · Quelle: gleicher Wert wie worker_start.FEHLER_GRUND_ZEICHEN
# (Kurzgrund je fehler-Zeile, #2585 E7) · Konsequenz: der Grund geht einzeilig und gekuerzt in Bericht und Themen-Prompt.
IDEEN_FEHLER_GRUND_ZEICHEN = 200
IDEEN_MARKE = 'idee'
SUCH_KANDIDATEN = 25
REDDIT_ABSTAND = 70  # Hans-Auftrag W7-E2 / Beispiel 6: Mindestabstand je Plattform-Host (heute nur Product Hunt; Name bleibt), auch Retry.
NUR_FEED_HOSTS = ('www.producthunt.com', 'producthunt.com')  # #2585 E2: Reddit-Hosts entfernt (RSS seit 2026-11-13 abgeschaltet)
MARKER = re.compile(r'<!--\s*worker-newsfeed:\s*(.*?)\s*-->', re.S)


def zeit(text):
    value = datetime.fromisoformat(text.replace('Z', '+00:00'))
    if value.tzinfo is None:
        raise ValueError('Datum ohne Zeitzone')
    return value.astimezone(timezone.utc)


def lesen(pfad):
    return json.loads(Path(pfad).read_text(encoding='utf-8'))


def fehler(b, quelle, grund, auswirkung):
    b['fehler'].append({'quelle': quelle, 'grund': str(grund), 'auswirkung': auswirkung})


def befehl(argv):
    p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL)
    if p.returncode:
        raise RuntimeError('%s: %s' % (' '.join(argv[:3]), p.stderr.strip()))
    return p.stdout


def gh(*args):
    for versuch in range(RETRIES + 1):
        try:
            return json.loads(befehl(['gh', *args]))
        except (RuntimeError, ValueError, OSError):
            if versuch == RETRIES:
                raise


def api_liste(pfad, parameter):
    """REST GET explizit: -f wuerde ohne --method GET zum POST werden."""
    daten = []
    seite = 1
    while True:
        query = urlencode(dict(parameter, per_page=API_SEITE, page=seite))
        teil = gh('api', '--method', 'GET', pfad + '?' + query)
        if not isinstance(teil, list):
            raise ValueError('GitHub lieferte keine Liste')
        daten.extend(teil)
        if len(teil) < API_SEITE:
            return daten
        seite += 1


class Http:
    """Nur GET; Mindestabstand je tatsaechlichem Host, auch bei Retry/Redirect."""
    def __init__(self, abstaende, erlaubt=None):
        self.abstaende = abstaende
        # #2585 E3: zusaetzlich erlaubte Artikel-Ursprunge (host, port) aus der GELADENEN Quellenliste
        # (quellen_ursprunge), nie aus Feed-Daten; Standard leer = nur der Ursprung der Quelle.
        self.erlaubt = frozenset(erlaubt or ())
        self.zuletzt = {}

    def get(self, url, ursprung=None):
        for versuch in range(RETRIES + 1):
            try:
                ziel = url
                gesehen = set()
                while True:
                    if ziel in gesehen:
                        raise ValueError('Redirect-Schleife')
                    gesehen.add(ziel)
                    teile = urlsplit(ziel)
                    host = teile.hostname
                    if teile.scheme != 'https' or not host or teile.username or teile.password:
                        raise ValueError('nur HTTPS ohne Zugangsdaten erlaubt')
                    if ursprung is not None:
                        pruefe_artikel_ziel(ziel, ursprung, self.erlaubt)
                    if host in self.zuletzt:
                        pause = self.abstaende.get(host, 0) - (time.monotonic() - self.zuletzt[host])
                        if pause > 0:
                            time.sleep(pause)
                    self.zuletzt[host] = time.monotonic()
                    r = requests.get(ziel, timeout=HTTP_STILLE, allow_redirects=False,
                                     headers={'User-Agent': 'KS-worker-newsfeed/1.0 (RSS reader)'})
                    if r.is_redirect:
                        ziel = urljoin(ziel, r.headers['Location'])
                        r.close()
                        continue
                    try:
                        r.raise_for_status()
                        return r.content
                    finally:
                        r.close()
            except (requests.RequestException, ValueError):
                if versuch == RETRIES:
                    raise


def pruefe_konfig(repos, quellen):
    if not isinstance(repos['konten'], list) or not repos['konten']:
        raise ValueError('konten muss eine nichtleere Liste sein')
    for konto in repos['konten']:
        if not re.fullmatch(r'[A-Za-z0-9-]+', konto):
            raise ValueError('ungueltiges Konto')
    for key, wert in [('fenster_tage', REPO_TAGE), ('commit_titel', COMMIT_TITEL),
                      ('issues_prs', ISSUE_TITEL)]:
        if repos[key] != wert:
            raise ValueError('Konfig/Plan-Abweichung: ' + key)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repos['haupt_repo']):
        raise ValueError('ungueltiges Haupt-Repo')
    sammel = repos['ideen_sammel_ticket']
    if type(sammel) is not int or sammel < 1:
        raise ValueError('ideen_sammel_ticket muss eine ganze positive Zahl sein')
    ids = set()
    hn = 0
    for q in quellen['quellen']:
        if q['id'] in ids:
            raise ValueError('doppelte Quellenkennung')
        ids.add(q['id'])
        u = urlsplit(q['url'])
        if u.scheme != 'https' or not u.hostname or u.username or u.password:
            raise ValueError('ungueltige Quellen-URL')
        if q['art'] not in ('feed', 'hn'):
            raise ValueError('unbekannte Quellenart')
        if u.hostname in NUR_FEED_HOSTS:
            if quellen['mindestabstand_host_s'].get(u.hostname, 0) < REDDIT_ABSTAND:
                raise ValueError('Product Hunt braucht mindestens 70 s je Host')
        if q['art'] == 'hn':
            hn += 1
            if u.hostname != 'hn.algolia.com' or u.query:
                raise ValueError('HN nur als Endpunkt ohne Suchvorgabe')
    if hn > 1:
        raise ValueError('nur ein dynamischer HN-Endpunkt')
    for host, sekunden in quellen['mindestabstand_host_s'].items():
        if not host or not isinstance(sekunden, (int, float)) or sekunden < 0:
            raise ValueError('ungueltiger Mindestabstand')


def suchbegriffe(daten):
    result = []
    for e in daten['suchliste']:
        s = e['suchbegriff']
        if not isinstance(s, str) or not s.strip() or len(s) > SUCH_ZEICHEN:
            raise ValueError('ungueltige Suchbegriff-Laenge')
        if not all(c.isalnum() or c in ' -.' for c in s):
            raise ValueError('unzulässige Zeichen im Suchbegriff')
        if re.search(r'(?i)token|password|secret|www\.|https?\b|'
                     r'\b(?:ticket|issue|pr)\s*-?\s*\d+\b|(?<!\S)\d{2,}(?!\S)|'
                     r'\b[\w-]+\.[a-z]{2,}\b|'
                     r'\b\w+\.(?:py|md|json|txt|exe|ya?ml|toml|xml|csv|log|ini|cfg|sh|bat|ps1)\b', s):
            raise ValueError('gesperrtes Muster im Suchbegriff')
        result.append(s.strip())
    return result


ZUSATZFELD_NAMEN_ZEICHEN = 120


def zusatzfelder(daten):
    """Namen der Themen-Antwort-Felder ausser suchliste/kontext (Meldung, nie Weitergabe), sortiert."""
    if not isinstance(daten, dict):
        return []
    return sorted(str(k) for k in daten if k not in ('suchliste', 'kontext'))


def zusatzfelder_grund(namen):
    """Fehlerzeilen-Grund; Namen auf ZUSATZFELD_NAMEN_ZEICHEN gekuerzt (Steuerzeichen raus)."""
    text = ', '.join(''.join(c for c in n if c.isprintable()) for n in namen)
    if len(text) > ZUSATZFELD_NAMEN_ZEICHEN:
        text = text[:ZUSATZFELD_NAMEN_ZEICHEN] + '...'
    return 'Themen-Antwort: %d Zusatzfelder ignoriert: %s' % (len(namen), text)


BEOBACHTUNG_DATEI = 'docs/worker/newsfeed.beobachtung.json'


def beobachtung_pruefen(inhalt):
    """Beobachtungsliste (#2759 E1): {"namen": [{"name": str, "aliasse": [str]?}]}; sonst ValueError.

    Andere Schluessel ausser `namen` werden ignoriert. Rueckgabe: Liste {'name', 'aliasse'}.
    """
    if not isinstance(inhalt, dict) or not isinstance(inhalt.get('namen'), list) or not inhalt['namen']:
        raise ValueError('namen muss eine nichtleere Liste sein')
    result = []
    for e in inhalt['namen']:
        if not isinstance(e, dict) or not isinstance(e.get('name'), str) or not e['name'].strip():
            raise ValueError('Eintrag ohne name')
        aliasse = e.get('aliasse', [])
        if (not isinstance(aliasse, list)
                or any(not isinstance(a, str) or not a.strip() for a in aliasse)):
            raise ValueError('aliasse muss eine Liste von Texten sein')
        result.append({'name': e['name'].strip(), 'aliasse': [a.strip() for a in aliasse]})
    return result


def beobachtung_treffer(text, beobachtung):
    """Erster Name oder Alias der Beobachtungsliste, der als Wort (Casefold, Wortgrenze) im Text steht, sonst None."""
    if not isinstance(text, str):
        return None
    text = text.casefold()
    for e in beobachtung:
        for n in [e['name']] + list(e.get('aliasse', [])):
            if re.search(r'(?<!\w)' + re.escape(n.casefold()) + r'(?!\w)', text):
                return e['name']
    return None


def pruefe_suchliste(daten, bekannt):
    """Harte Grenzen vor Web; die Beobachtungsliste ist Anregung, kein Tor (#2759 F1).

    Sie lenkt nur noch den Prompt (`newsfeed.themen.md`); eine Liste aus reinem Repo-Jargon wird
    angenommen, solange die uebrigen Grenzen halten. Pflicht sind suchliste und kontext;
    Zusatzfelder werden ignoriert (der Aufrufer zaehlt sie laut ueber `zusatzfelder`) und
    ueberqueren nie die Grenze: nur diese zwei Felder werden gelesen.
    """
    if not isinstance(daten, dict) or not {'suchliste', 'kontext'} <= set(daten):
        raise ValueError('Themen-Antwort: suchliste und kontext sind Pflicht')
    if (not isinstance(daten['kontext'], str) or not daten['kontext'].strip()
            or len(daten['kontext']) > KONTEXT_ZEICHEN):
        raise ValueError('Kontext fehlt oder ueber 6000 Zeichen')
    liste = daten['suchliste']
    if not isinstance(liste, list) or not SUCH_MIN <= len(liste) <= SUCH_MAX:
        raise ValueError('Suchliste braucht 10 bis 20 Begriffe (zu wenig Stoff)')
    for e in liste:
        if (not isinstance(e, dict) or set(e) != {'block', 'suchbegriff', 'anlass'}
                or e['block'] not in ('direkt', 'seitlich')
                or not isinstance(e['anlass'], str) or not e['anlass'].strip()):
            raise ValueError('Suchliste: block/suchbegriff/anlass ungueltig')
    begriffe = suchbegriffe(daten)
    normal = [s.casefold() for s in begriffe]
    if len(set(normal)) != len(normal):
        raise ValueError('Suchliste: doppelte Begriffe')
    seitlich = sum(e['block'] == 'seitlich' for e in liste)
    if not SEITLICH_MIN <= seitlich <= SEITLICH_MAX:
        raise ValueError('Suchliste braucht 3 bis 5 seitliche Begriffe (zu wenig Stoff)')
    bekannt = {s.casefold() for s in bekannt}
    return [{'suchbegriff': s, 'bekannt': s.casefold() in bekannt} for s in begriffe]


def such_funde(daten, funde):
    """Datierte Web-Antwort -> E2-Kandidaten. Kein nachtraeglicher URL-Abruf.

    datum ist laut Suchauftrag das Datum aus der Seite, keine Suchmaschinen-Zeit.
    Der Starter kann diesen Modell-Beleg nicht unabhaengig bestaetigen.
    """
    if not isinstance(funde, list):
        raise ValueError('Such-KI: Kandidaten muessen eine JSON-Liste sein')
    seit, jetzt = zeit(daten['fenster_seit']), zeit(daten['stand'])
    bekannt = set(daten['gedaechtnis']['urls'])
    gesehen = {k['url'] for k in daten['kandidaten']}
    kennungen = {k['id'] for k in daten['kandidaten']}
    zaehler = Counter()
    for i, k in enumerate(funde):
        if i >= SUCH_KANDIDATEN:
            zaehler['ueber 25'] += 1
            continue
        try:
            if not isinstance(k, dict):
                raise ValueError('kein Objekt')
            datum = k['datum']
            if isinstance(datum, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', datum):
                datum += 'T00:00:00+00:00'
            datum = zeit(datum)
        except (KeyError, ValueError, TypeError, AttributeError):
            zaehler['ohne belegtes Datum'] += 1
            continue
        if not seit <= datum <= jetzt:
            zaehler['Datum ausserhalb Fenster'] += 1
            continue
        try:
            if not isinstance(k['url'], str):
                raise ValueError('URL ist keine Zeichenkette')
            u = urlsplit(k['url'])
            if (u.scheme != 'https' or not u.hostname or u.username or u.password
                    or any(c.isspace() or ord(c) < 32 for c in k['url'])
                    or any(not isinstance(k[f], str) or not k[f].strip()
                           for f in ('id', 'titel', 'auszug'))
                    or len(k['auszug']) > AUSZUG_ZEICHEN):
                raise ValueError('ungueltiger Kandidat')
        except (KeyError, ValueError, TypeError):
            zaehler['ungueltig'] += 1
            continue
        kennung = hashlib.sha256(('web:' + k['url']).encode()).hexdigest()
        if k['url'] in bekannt or k['url'] in gesehen or kennung in kennungen:
            zaehler['bekannt/doppelt'] += 1
            continue
        gesehen.add(k['url'])
        kennungen.add(kennung)
        daten['kandidaten'].append({'id': kennung,
                                    'titel': k['titel'], 'url': k['url'],
                                    'datum': datum.isoformat(), 'auszug': k['auszug'],
                                    'quelle': 'Such-KI', 'bild': None})
    for grund, zahl in sorted(zaehler.items()):
        fehler(daten, 'Such-KI', grund, '%d Kandidaten verworfen' % zahl)
    return dict(zaehler)


def gedaechtnis(kommentare, jetzt, b, fenster_stunden=None):
    """URL-/Begriffs-Gedaechtnis und Fensteranfang.

    Ohne `fenster_stunden` (Stufe 1): `seit = min(letzter Bericht, jetzt - 24 h)`, ohne Bericht ERST_FENSTER,
    nie aelter als MAX_FENSTER; URL-Gedaechtnis aus den letzten URL_BERICHTE Berichten.
    Mit `fenster_stunden` (Stufen 2 bis 4, #2585 E8): `seit = jetzt - N h`; URL-Gedaechtnis aus allen
    Berichten der letzten MAX_FENSTER Tage.
    """
    if fenster_stunden is not None and not 0 < fenster_stunden <= MAX_FENSTER * 24:
        raise ValueError('--fenster-stunden muss zwischen 1 und %d liegen' % (MAX_FENSTER * 24))
    berichte = []
    for kommentar in kommentare:
        for match in MARKER.finditer(kommentar['body']):
            try:
                merkmal = json.loads(match.group(1))
                datum = zeit(merkmal['stand'])
                if datum > jetzt:
                    raise ValueError('Bericht aus der Zukunft')
                if not all(isinstance(x, str) for x in merkmal['urls'] + merkmal['suchbegriffe']):
                    raise ValueError('Merkmal erwartet Zeichenkettenlisten')
                berichte.append((datum, merkmal))
            except (ValueError, KeyError, TypeError) as exc:
                fehler(b, 'Gedaechtnis', exc, 'Ein Berichtsmerkmal nicht gelesen')
    berichte.sort(key=lambda e: e[0], reverse=True)
    urls = set()
    begriffe = set()
    minimum = jetzt - timedelta(days=MAX_FENSTER)
    if fenster_stunden is None:
        url_berichte = berichte[:URL_BERICHTE]
    else:
        url_berichte = [e for e in berichte if e[0] >= minimum]
    for _, m in url_berichte:
        urls.update(m['urls'])
    for datum, m in berichte:
        if datum >= jetzt - timedelta(days=BEGRIFF_TAGE):
            begriffe.update(s.casefold() for s in m['suchbegriffe'])
    if fenster_stunden is not None:
        seit = jetzt - timedelta(hours=fenster_stunden)
    else:
        seit = jetzt - timedelta(days=ERST_FENSTER)
        if berichte:
            seit = min(berichte[0][0], jetzt - timedelta(hours=MIN_FENSTER_STUNDEN))
    b['fenster_begrenzt'] = seit < minimum
    return urls, begriffe, max(seit, minimum)


def haupt_dateien(commits, name):
    """Netto-Aenderungen des Remote-Defaultzweigs: zwei Git-Baeume, keine Dateiinhalte."""
    if not commits:
        return []
    neu = gh('api', '--method', 'GET', 'repos/' + name + '/git/trees/' +
             commits[0]['commit']['tree']['sha'] + '?recursive=1')
    alt = {'tree': [], 'truncated': False}
    eltern = commits[-1]['parents']
    if eltern:
        basis = gh('api', '--method', 'GET', 'repos/' + name + '/git/commits/' + eltern[0]['sha'])
        alt = gh('api', '--method', 'GET', 'repos/' + name + '/git/trees/' +
                 basis['tree']['sha'] + '?recursive=1')
    if neu['truncated'] or alt['truncated']:
        raise ValueError('GitHub-Baum abgeschnitten; Dateiliste nicht vollstaendig gelesen')
    vorher = {e['path']: e['sha'] for e in alt['tree'] if e['type'] == 'blob'}
    dateien = []
    for e in neu['tree']:
        p = e['path']
        if e['type'] != 'blob':
            continue
        if _ist_bauplan_pfad(p):
            if p not in vorher:
                dateien.append({'status': 'A', 'pfad': p})
            elif vorher[p] != e['sha']:
                dateien.append({'status': 'M', 'pfad': p})
        elif p.startswith('regeln/') and p not in vorher:
            dateien.append({'status': 'A', 'pfad': p})
    return sorted(dateien, key=lambda e: e['pfad'])


def _ist_bauplan_pfad(p):
    """Plan im Vorhaben-Ordner in der Tiefe `<bereich>/<nr>-<name>/` (der Ordner `bauplaene/` ist abgeschafft)."""
    teile = p.split('/')
    return (p.startswith(wurzeln.REL_VORHABEN + '/') and len(teile) == 5 and p.endswith('.md')
            and teile[-1].startswith('BAUPLAN_') and re.match(r'^\d+-.+$', teile[3]) is not None)


def repo_aktivitaet(konfig, jetzt, b):
    seit = jetzt - timedelta(days=REPO_TAGE)
    for konto in konfig['konten']:
        try:
            limit = REPO_START
            while True:
                repos = gh('repo', 'list', konto, '--limit', str(limit), '--json',
                           'nameWithOwner,pushedAt,isEmpty')
                if len(repos) < limit:
                    break
                limit *= 2
        except (RuntimeError, ValueError, OSError) as exc:
            fehler(b, konto, exc, 'Repo-Kreis dieses Kontos nicht gelesen')
            continue
        for repo in repos:
            name = repo['nameWithOwner']
            try:
                if repo['isEmpty'] or not repo['pushedAt'] or zeit(repo['pushedAt']) < seit:
                    continue
                commits = api_liste('repos/' + name + '/commits', {'since': seit.isoformat()})
                commits.sort(key=lambda c: c['commit']['committer']['date'], reverse=True)
                titel = [c['commit']['message'].splitlines()[0] for c in commits]
                bewegte = api_liste('repos/' + name + '/issues',
                                    {'since': seit.isoformat(), 'state': 'all',
                                     'sort': 'updated', 'direction': 'desc'})
                bewegte = [i for i in bewegte if seit <= zeit(i['updated_at']) <= jetzt]
                bewegte.sort(key=lambda i: i['updated_at'], reverse=True)
                anzahl_rest = max(0, len(titel) - COMMIT_TITEL)
                issue_rest = max(0, len(bewegte) - ISSUE_TITEL)
                eintrag = {'repo': name, 'push': repo['pushedAt'], 'commits_gesamt': len(titel),
                           'commit_titel': titel[:COMMIT_TITEL],
                           'haeufigkeit': dict(Counter(w.casefold() for t in titel
                                                       for w in re.findall(r'\w+', t))),
                           'commits_nicht_gelesen': anzahl_rest,
                           'issues_prs': [{'nummer': i['number'], 'titel': i['title'],
                                          'status': i['state'], 'art': 'issue' if 'pull_request' not in i else 'pr'}
                                         for i in bewegte[:ISSUE_TITEL]],
                           'issues_nicht_gelesen': issue_rest,
                           'hinweis': '%d Commit-Titel nicht gelesen (nur Haeufigkeit); %d Issues/PRs nicht gelesen'
                                      % (anzahl_rest, issue_rest)}
                b['repos'].append(eintrag)
                if name.casefold() == konfig['haupt_repo'].casefold():
                    try:
                        eintrag['dateien'] = haupt_dateien(commits, name)
                        eintrag['dateien_stand'] = 'Remote-Defaultzweig, Netto-Aenderungen im Pushfenster'
                    except (RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
                        fehler(b, name + ':Dateien', exc, 'Remote-Plan-/Regel-Aenderungen nicht gelesen')
            except (RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
                fehler(b, name, exc, 'Aktivitaet dieses Repos nicht gelesen')


def feed_daten(inhalt):
    parsed = feedparser.parse(inhalt)  # Bytes, niemals URL: alle Abrufe durch Http.get.
    if not parsed.version or parsed.bozo:
        raise ValueError('kein gueltiges RSS/Atom: %s' % parsed.get('bozo_exception', 'Format unbekannt'))
    daten = []
    for e in parsed.entries:
        datum = None
        for feld in ('published_parsed', 'updated_parsed'):
            if e.get(feld):
                datum = datetime.fromtimestamp(calendar.timegm(e[feld]), timezone.utc)
                break
        daten.append({'titel': e.get('title', ''), 'url': e.get('link', ''),
                      'datum': datum, 'auszug': e.get('summary', ''), 'bild': feed_bild(e)})
    return daten, len(daten)


class ErstesImg(HTMLParser):
    """Nur das erste <img src> eines Feed-Inhalts lesen; HTML wird nie ausgefuehrt."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.src = None

    def handle_starttag(self, tag, attrs):
        if tag == 'img' and self.src is None:
            src = dict(attrs).get('src')
            if src and src.strip():
                self.src = src.strip()


def _https_bild(url, basis):
    """Absolute HTTPS-URL ohne Zugangsdaten oder None (ein Feed-Bild wird nur verlinkt, nie abgerufen)."""
    if not isinstance(url, str) or not url.strip():
        return None
    bild = urljoin(basis or '', url.strip())
    teile = urlsplit(bild)
    if teile.scheme != 'https' or not teile.hostname or teile.username or teile.password:
        return None
    return bild


def feed_bild(e):
    """#2585 E3: Bild aus dem Feed-Eintrag: media_thumbnail, media_content (Bild-Typ oder ohne Typ),
    enclosure image/*, erstes <img src> im Inhalt; nur HTTPS ohne Zugangsdaten, sonst None."""
    basis = e.get('link', '')
    kandidaten_urls = [t.get('url') for t in e.get('media_thumbnail') or [] if isinstance(t, dict)]
    for m in e.get('media_content') or []:
        if isinstance(m, dict) and (not m.get('type') or str(m['type']).casefold().startswith('image/')):
            kandidaten_urls.append(m.get('url'))
    for z in e.get('enclosures') or []:
        if isinstance(z, dict) and str(z.get('type') or '').casefold().startswith('image/'):
            kandidaten_urls.append(z.get('href') or z.get('url'))
    for url in kandidaten_urls:
        bild = _https_bild(url, basis)
        if bild:
            return bild
    texte = [c.get('value', '') for c in e.get('content') or [] if isinstance(c, dict)]
    texte.append(e.get('summary', ''))
    for text in texte:
        parser = ErstesImg()
        parser.feed(text or '')
        parser.close()
        bild = _https_bild(parser.src, basis)
        if bild:
            return bild
    return None


class OpenGraphBild(HTMLParser):
    """Nur og:image-Metadaten lesen; HTML/Skripte niemals ausfuehren."""
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.bild = None

    def handle_starttag(self, tag, attrs):
        if tag != 'meta' or self.bild is not None:
            return
        werte = dict(attrs)
        if (werte.get('property') or '').casefold() != 'og:image':
            return
        inhalt = werte.get('content')
        if not inhalt or not inhalt.strip():
            return
        bild = urljoin(self.url, inhalt.strip())
        teile = urlsplit(bild)
        if teile.scheme != 'https' or not teile.hostname or teile.username or teile.password:
            raise ValueError('ungueltige og:image-URL (nur HTTPS ohne Zugangsdaten)')
        self.bild = bild


def quellen_ursprunge(quellen):
    """(Host, Port) aller HTTPS-Quellen der geladenen Quellenliste; Quelle der Erlaubnisliste (#2585 E3)."""
    erlaubt = set()
    for q in quellen['quellen']:
        teile = urlsplit(q['url'])
        if teile.scheme == 'https' and teile.hostname:
            erlaubt.add((teile.hostname, teile.port or 443))
    return frozenset(erlaubt)


def pruefe_artikel_ziel(url, ursprung, erlaubt=None):
    """Feed-Daten duerfen keinen neuen Netzwerk-Ursprung bestimmen.

    Erlaubt sind nur HTTPS-Ziele mit (Host, effektivem Port) der konfigurierten Quelle, ihres
    `www.`-Zwillings (in beide Richtungen) und der uebergebenen Erlaubnisliste `erlaubt`
    ((Host, Port)-Paare aller konfigurierten Quellen, aus der geladenen Quellenliste, nie aus
    Feed-Daten); dies gilt vor dem ersten GET und vor jedem Redirect, ohne Subdomain-Wildcard.
    """
    ziel = urlsplit(url)
    quelle = urlsplit(ursprung)
    host, port = quelle.hostname, quelle.port or 443
    zwilling = None
    if host:
        zwilling = host[4:] if host.startswith('www.') else 'www.' + host
    zulaessig = {(host, port), (zwilling, port)} | set(erlaubt or ())
    if (ziel.scheme != 'https' or not ziel.hostname or ziel.username or ziel.password
            or (ziel.hostname, ziel.port or 443) not in zulaessig):
        raise ValueError('Artikelabruf ausserhalb des konfigurierten Quellen-Ursprungs gesperrt')


def artikel_bild(http, url, b, ursprung, erlaubt=None):
    """Nur Artikel an erlaubten Ursprungs-Hosts lesen, Bild selbst nicht abrufen."""
    try:
        pruefe_artikel_ziel(url, ursprung, getattr(http, 'erlaubt', None) if erlaubt is None else erlaubt)
        parser = OpenGraphBild(url)
        parser.feed(http.get(url, ursprung).decode('utf-8', errors='replace'))
        parser.close()
        return parser.bild
    except (requests.RequestException, RuntimeError, ValueError, OSError) as exc:
        fehler(b, url, exc, 'Artikelbild nicht gelesen; Kandidat bleibt mit bild=null')
        return None


def kandidaten(q, http, begriffe, seit, jetzt, urls, geaendert, b, erlaubt=None):
    if erlaubt is None:  # Standard: die Erlaubnisliste des Http-Objekts (aus der geladenen Quellenliste)
        erlaubt = getattr(http, 'erlaubt', None)
    statistik = {'quelle': q['id'], 'kandidaten': 0, 'ohne_datum': 0, 'ausserhalb': 0,
                 'bekannt': 0, 'doppelt': 0, 'ungueltig': 0, 'nicht_gelesen': 0, 'auszug_zeichen_nicht_gelesen': 0,
                 'suchbegriffe_nicht_gelesen': 0, 'gelesen': 0, 'mit_bild': 0, 'bild_aus_feed': 0}
    b['quellen'].append(statistik)
    kennungen = {k['id'] for k in b['kandidaten']}
    abrufe = [(q['url'], q['id'])]
    if q['art'] == 'hn':
        statistik['suchbegriffe_nicht_gelesen'] = max(0, len(begriffe) - HN_ABRUFE)
        abrufe = [(q['url'] + '?' + urlencode({'query': s, 'tags': 'story',
                   'hitsPerPage': FEED_EINTRAEGE, 'numericFilters': 'created_at_i>=%d' % seit.timestamp()}),
                   q['id'] + ':' + s) for s in begriffe[:HN_ABRUFE]]
    for url, quelle in abrufe:
        try:
            inhalt = http.get(url)
            if q['art'] == 'feed':
                daten, gesamt = feed_daten(inhalt)
            else:
                antwort = json.loads(inhalt)
                gesamt = antwort['nbHits']
                daten = [{'titel': e['title'], 'url': e['url'], 'datum': zeit(e['created_at']),
                          'auszug': ''} for e in antwort['hits']]
                statistik['nicht_gelesen'] += max(0, gesamt - len(daten))
            statistik['gelesen'] += len(daten)
            gueltig = []
            for e in daten:
                if e['datum'] is None:
                    statistik['ohne_datum'] += 1
                elif e['datum'] > jetzt or (e['datum'] < seit and e['url'] not in geaendert):
                    statistik['ausserhalb'] += 1
                elif urlsplit(e['url'] or '').scheme != 'https' or not e['titel']:
                    statistik['ungueltig'] += 1
                elif e['url'] in urls and e['url'] not in geaendert:
                    statistik['bekannt'] += 1
                else:
                    gueltig.append(e)
            gueltig.sort(key=lambda e: e['datum'], reverse=True)
            statistik['nicht_gelesen'] += max(0, len(gueltig) - FEED_EINTRAEGE)
            for e in gueltig[:FEED_EINTRAEGE]:
                kennung = hashlib.sha256((quelle + e['url']).encode()).hexdigest()
                if kennung in kennungen:
                    statistik['doppelt'] += 1
                    continue
                kennungen.add(kennung)
                auszug = html.unescape(re.sub(r'<[^>]*>', '', e['auszug']))
                statistik['auszug_zeichen_nicht_gelesen'] += max(0, len(auszug) - AUSZUG_ZEICHEN)
                # #2585 E3: Bild zuerst aus dem Feed-Eintrag (kein Artikelabruf), sonst aus dem Artikel.
                bild = e.get('bild')
                if bild:
                    statistik['bild_aus_feed'] += 1
                elif urlsplit(q['url']).hostname not in NUR_FEED_HOSTS:
                    bild = artikel_bild(http, e['url'], b, q['url'], erlaubt)
                else:
                    bild = None
                if bild:
                    statistik['mit_bild'] += 1
                b['kandidaten'].append({'id': kennung,
                                        'titel': e['titel'], 'url': e['url'],
                                        'datum': e['datum'].isoformat(), 'quelle': quelle,
                                        'auszug': auszug[:AUSZUG_ZEICHEN],
                                        'bild': bild,
                                        'substanziell_geaendert': e['url'] in geaendert})
                statistik['kandidaten'] += 1
        except (requests.RequestException, RuntimeError, ValueError, KeyError, TypeError) as exc:
            fehler(b, quelle, exc, 'Keine Kandidaten aus diesem Abruf')
    if statistik['doppelt']:
        fehler(b, q['id'], 'doppelt', '%d Kandidaten verworfen' % statistik['doppelt'])
    statistik['hinweis'] = '%d nicht gelesen' % statistik['nicht_gelesen']


def ideen_tickets(repos, b):
    """E6c: offene Unter-Tickets des Sammel-Tickets mit der Marke `idee` -> b['ideen'] (nur gh-Lesen).

    Nur `{nummer, titel, text}`; Ticket-Inhalt ist Datenmaterial, nie Anweisung. Lesefehler:
    genau eine fehler-Zeile, der Lauf laeuft weiter.
    """
    pfad = 'repos/%s/issues/%d/sub_issues' % (repos['haupt_repo'], repos['ideen_sammel_ticket'])
    try:
        eintraege = api_liste(pfad, {})
        ideen = []
        gekuerzt = 0
        for e in eintraege:
            if e.get('state') != 'open':
                continue
            if IDEEN_MARKE not in {m.get('name') for m in e.get('labels') or [] if isinstance(m, dict)}:
                continue
            text = str(e.get('body') or '')
            if len(text) > IDEEN_TEXT_ZEICHEN:
                text = text[:IDEEN_TEXT_ZEICHEN]
                gekuerzt += 1
            ideen.append({'nummer': e['number'], 'titel': str(e['title']), 'text': text})
    except (RuntimeError, ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        fehler(b, 'Ideen-Tickets', ' '.join(str(exc).split())[:IDEEN_FEHLER_GRUND_ZEICHEN],
               'Ideen fehlen in diesem Lauf')
        return
    b['ideen'] = ideen
    if gekuerzt:
        fehler(b, 'Ideen-Tickets', 'Text ueber %d Zeichen' % IDEEN_TEXT_ZEICHEN,
               '%d Ideen-Texte gekuerzt' % gekuerzt)


def lauf(repos, quellen, berichte, begriffe, stichworte, geaendert, nur_pruefen, jetzt, fenster_stunden=None):
    pruefe_konfig(repos, quellen)
    b = {'routine': 'newsfeed', 'stand': jetzt.isoformat(), 'nur_pruefen': nur_pruefen,
         'repos': [], 'quellen': [], 'kandidaten': [], 'fehler': [], 'grep': [],
         'ideen': []}
    urls, bekannt, seit = gedaechtnis(berichte, jetzt, b, fenster_stunden)
    b['fenster_seit'] = seit.isoformat()
    b['gedaechtnis'] = {'urls': sorted(urls), 'suchbegriffe': sorted(bekannt)}
    b['suchbegriffe'] = [{'suchbegriff': s, 'bekannt': s.casefold() in bekannt} for s in begriffe]
    if nur_pruefen:
        return b
    repo_aktivitaet(repos, jetzt, b)
    ideen_tickets(repos, b)
    erlaubt = quellen_ursprunge(quellen)
    http = Http(quellen['mindestabstand_host_s'], erlaubt)
    for q in quellen['quellen']:
        kandidaten(q, http, begriffe, seit, jetzt, urls, geaendert, b)
    lokale_stichworte(stichworte, b, ROOT)
    return b


def lokale_stichworte(stichworte, b, root):
    """Lesender Dateibeleg fuer die von Schritt 1 geprueften Stichworte."""
    zeichen = 0
    for s in stichworte:
        p = subprocess.run(['git', 'grep', '-F', '-l', '-e', s, '--'], cwd=root,
                           capture_output=True, text=True, encoding='utf-8', errors='replace',
                           stdin=subprocess.DEVNULL)
        if p.returncode not in (0, 1):
            fehler(b, 'git grep', p.stderr, 'Stichwort nicht im lokalen Stand geprueft')
        else:
            dateien = p.stdout.splitlines()
            gelesen = []
            for pfad in dateien:
                kosten = len(json.dumps(pfad, ensure_ascii=False)) + 2
                if zeichen + kosten > GREP_ZEICHEN:
                    break
                gelesen.append(pfad)
                zeichen += kosten
            rest = len(dateien) - len(gelesen)
            b['grep'].append({'stichwort': s, 'dateien': gelesen,
                              'dateien_nicht_gelesen': rest})
            if rest:
                fehler(b, 'git grep', 'Dateibeleg-Budget %d Zeichen' % GREP_ZEICHEN,
                       '%s: %d Dateien nicht gelesen' % (s, rest))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--nur-pruefen', action='store_true')
    ap.add_argument('--repos', type=Path, default=WERKSTATT / 'docs/worker/newsfeed.repos.json')
    ap.add_argument('--quellen', type=Path, default=WERKSTATT / 'docs/worker/newsfeed.quellen.json')
    ap.add_argument('--berichte', type=Path, help='GitHub-Kommentare als JSON-Liste, nur lesen')
    ap.add_argument('--suchliste', type=Path, help='gepruefte E5-Suchliste, nur lesen')
    ap.add_argument('--stichwort', action='append', default=[])
    ap.add_argument('--fenster-stunden', type=int, metavar='N',
                    help='Stufen 2 bis 4 (#2585 E8): Fenster = jetzt - N Stunden, hoechstens %d' % (MAX_FENSTER * 24))
    ap.add_argument('--substanziell-geaendert', action='append', default=[], metavar='URL',
                    help='expliziter externer Aenderungsnachweis, keine automatische Vermutung')
    args = ap.parse_args(argv)
    worker_tafel.werkstatt_pruefen(WERKSTATT)  # fehlt docs/worker am gewaehlten Ort: laut, kein Wechsel
    try:
        berichte = []
        begriffe = []
        if args.berichte:
            berichte = lesen(args.berichte)
        if args.suchliste:
            begriffe = suchbegriffe(lesen(args.suchliste))
        b = lauf(lesen(args.repos), lesen(args.quellen), berichte, begriffe, args.stichwort,
                 set(args.substanziell_geaendert), args.nur_pruefen, datetime.now(timezone.utc),
                 args.fenster_stunden)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print('FEHLER: %s' % exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(b, ensure_ascii=True))
    else:
        print('Newsfeed: %d Repos, %d Kandidaten, %d offene Fehler' %
              (len(b['repos']), len(b['kandidaten']), len(b['fehler'])))
        print(json.dumps(b, ensure_ascii=True, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
