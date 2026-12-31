"""E8c-2: lokaler Abo-Dienst, Standardbibliothek und vorhandene KS-Module.

Abhaengigkeiten: rk.ausfuehren (einziger Listen-Schreibweg), rq.preisteil /
preiskachel, ce.sammeln_quelle / lauf_sperre; Konsument E8c-3. Browser und
Windows-Aufgabe bleiben unveraendert (leer).

JSON-Vertrag fuer E8c-3 (Texte immer mit textContent maskieren, nie innerHTML):
GET /stand -> {merkmal, heute: ISO-Tag, monat, naechster, summe: Zahl|null,
 abos_jetzt, abos_naechst, anbieter: [{name,summe,anteil,aufladbar,
 abos: [{name,titel,preis: Text|null,endet,notiz,ab,bis,geplant: [Abo]}],
 aufladungen: {zahl,summe,zuletzt,keine,eintraege: [Zahlung],letzter_betrag}}],
 aufgaben: [{art,anbieter,name,text}], verlauf: [{zeit,text,ruecknehmbar}],
 liste_stand: ISO-Zeit|null, kosten: monatskosten(), konten_orca: int|null,
 uebersicht: {laeuft: bool,fehler: Text|null,meldung: Text}}.
POST /eingabe -> {art: gespeichert|anzeige|nicht_gespeichert|unklar|doppelt|
 merkmal, meldung, gespeichert: {zeit,text}|null, stand: obiger Stand|null}.
Nur GET enthaelt merkmal. POST hat exakt aktion und die Felder aus AKTIONEN;
alle Werte Text, ja/nein fuer bestaetigt/aufladbar. Bei art=merkmal ist sicher
nichts geschrieben: GET und genau einmal wiederholen. Nie sonst wiederholen.
409 doppelt fragt nach; Nein sendet KEINE zweite Anfrage. 422/503 vor Erfolg:
nicht gespeichert; Ausnahme waehrend ausfuehren: unklar; nach Erfolg: anzeige.
Beide Antworten tragen zusaetzlich hinweise: [Text], etwa bei Log-Ausfall.
OPTIONS /eingabe oder /stand ist die Vorabfrage, keine Query/anderen Pfade.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import errno
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading

import cockpit_erzeuger as ce
import cockpit_realkosten as rk
import cockpit_realkosten_quelle as rq
import langfuse_modelle as lm

# Wert/Quelle/Folge: Bauplan W13 E8c, Entscheid Schutz, Wertetabelle.
ABO_PORT = 47932  # Repo-Suche 31.12.: frei; belegt -> Exit 1, kein Ausweichen.
COCKPIT_PORT = 8080  # Bestehender Glance-Standard, KS_COCKPIT_PORT ueberstimmt.
MAX_ANFRAGE_BYTE = 2048  # BAUCH: ca. 120 Byte je Eingabe; groesser -> 413.
MAX_FELD_ZEICHEN = 80  # BAUCH: laengere Texte werden laut abgewiesen.
VERBINDUNG_S = 10  # BAUCH: haengende Verbindungen sammeln sich; nur diese endet.
LETZTE_EINGABEN = 8  # Entwurf A: die letzten acht, Journal bleibt vollstaendig.
MERKMAL_BYTES = 32  # Schutz Regel 4: token_urlsafe(32), neu je Dienststart.
CODE_PRUEF_TAKT_S = 0.5  # Python serve_forever-Standard; Nachzug naechster Takt.
PREIS_WARNUNG = 'neuer Preis wird noch eingerechnet'
MONATE = 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember'.split()
AKTIONEN = {
    'preis': ('anbieter name betrag ab', lambda f, h: ['preis', f['anbieter'], f['name'], f['betrag'], 'ab', f['ab']]),
    'erstpreis': ('anbieter name betrag', lambda f, h: ['abo', f['anbieter'], f['name'], f['betrag']]),
    'ende': ('anbieter name bis', lambda f, h: ['ende', f['anbieter'], f['name'], f['bis']]),
    'weiter': ('anbieter name', lambda f, h: ['weiter', f['anbieter'], f['name']]),
    'neu': ('anbieter name betrag ab aufladbar', lambda f, h: ['abo', f['anbieter'], f['name'], f['betrag'], 'neu', 'ab', f['ab'], *(['aufladbar'] if f['aufladbar'] == 'ja' else [])]),
    'aufladung': ('anbieter betrag datum bestaetigt', lambda f, h: ['aufladung', f['anbieter'], f['datum'], f['betrag']]),
    'keine': ('anbieter', lambda f, h: ['keine-aufladung', f['anbieter'], h.strftime('%Y-%m')]),
    'zuruecknehmen': ('zeit', lambda f, h: ['zuruecknehmen', f['zeit']]),
}


def port_lesen(name, standard):
    port = int(os.environ.get(name, str(standard)))
    if not 1 <= port <= 65535:
        raise ValueError(name + ': Port muss zwischen 1 und 65535 liegen')
    return port


def tag(wert, heute):
    d = date.fromisoformat(wert)
    if d == heute:
        return 'heute'
    if d == heute - rk.VORTAG:
        return 'gestern'
    return f'{d.day}. {MONATE[d.month - 1]}' + (f' {d.year}' if d.year != heute.year else '')


def abo_name(p, n):
    return p if n == 'Abo' else n if n.startswith(p) else p + ' ' + n


def satz(argv, heute):
    def geld(b):
        return rk._geld(rk._eingabe_betrag(b)) + ' €'
    match argv:
        case ['aufladung', p, d, b]:
            return f'{p} {tag(d, heute)} mit {geld(b)} aufgeladen'
        case ['preis', p, n, b, 'ab', d]:
            return f'{abo_name(p, n)} {geld(b)} ab {tag(d, heute)}'
        case ['abo', p, n, b, *o]:
            zusatz = ' ab ' + tag(o[o.index('ab') + 1], heute) if 'ab' in o else ''
            return f'{abo_name(p, n)} {geld(b)}' + zusatz
        case ['ende', p, n, d]:
            return f'{abo_name(p, n)} endet am {tag(d, heute)}'
        case ['weiter', p, n]:
            return f'{abo_name(p, n)} läuft weiter'
        case ['keine-aufladung', p, m]:
            return f'{p} im {MONATE[int(m[5:]) - 1]} nicht aufgeladen'
        case ['zuruecknehmen', zeit]:
            return 'Rücknahme der Eingabe ' + zeit
    return 'Eingabe über den Befehl: ' + argv[0]


def letzter_kontenstand(ziel):
    pfad = Path(ziel) / 'assets/daten/realkosten.json'
    if not pfad.exists():
        return None  # Noch kein Sammlerlauf: ausdruecklich unbekannt.
    h = json.loads(pfad.read_text(encoding='utf-8'))
    if h['daten'] is None:
        return None  # Ausgefallene Quelle ohne letzten Stand.
    ce.schema_pruefen('realkosten', h['daten'])
    return h['daten'].get('konten_orca')  # Vertrag: additive, optionale Zahl.


def stand(ziel, nachzug, *, jetzt=None):
    liste = rk.lade_preisliste()
    jetzt = datetime.now(rk.ANZEIGE_ZONE) if jetzt is None else jetzt.astimezone(rk.ANZEIGE_ZONE)
    h = jetzt.date()
    anfang, ende = date(h.year, h.month, 1), date(h.year, h.month, monthrange(h.year, h.month)[1])
    folge = date(h.year + h.month // 12, h.month % 12 + 1, 1)
    kosten = rk.monatskosten(liste, h.year, h.month)
    # Auch die Abo-Zwischensummen entstehen nur im Rechenkern, nicht hier.
    nur_abos = {**liste, 'aufladungen': []}
    abos_jetzt = rk.monatskosten(nur_abos, h.year, h.month)['bekannt_eur']
    abos_naechst = rk.monatskosten(nur_abos, folge.year, folge.month)['bekannt_eur']
    konten = letzter_kontenstand(ziel)
    aufgaben, anbieter = [], []
    for p, w in kosten['anbieter'].items():
        abos = []
        namen = dict.fromkeys(a['bezeichnung'] for a in liste['abos'] if a['anbieter'] == p)
        for n in namen:
            reihe = sorted((a for a in liste['abos'] if (a['anbieter'], a['bezeichnung']) == (p, n)), key=lambda a: a['ab'] or '')
            if reihe[-1]['bis'] and reihe[-1]['bis'] < anfang.isoformat():
                continue
            aktive = [a for a in reihe if (a['ab'] or '') <= ende.isoformat() and (a['bis'] is None or a['bis'] >= anfang.isoformat())]
            a = aktive[0] if aktive else reihe[0]
            geplant = [x for x in reihe if x is not a and x['ab'] and x['ab'] > h.isoformat()]
            notiz = []
            if a['ab'] and a['ab'] > h.isoformat():
                notiz.append('beginnt am ' + tag(a['ab'], h))
            for x in geplant:
                notiz.append('ab ' + tag(x['ab'], h) + (' Preis fehlt' if x['betrag'] is None else ' ' + rk._geld(x['betrag']) + ' €'))
            if reihe[-1]['bis']:
                notiz.append('endet am ' + tag(reihe[-1]['bis'], h))
            abos.append(dict(name=n, titel=abo_name(p, n), preis=None if a['betrag'] is None else rk._geld(a['betrag']).replace('.', ''),
                             endet=bool(reihe[-1]['bis']), notiz=', '.join(notiz), ab=a['ab'], bis=reihe[-1]['bis'], geplant=geplant))
            if a['betrag'] is None:
                aufgaben.append(dict(art='erstpreis', anbieter=p, name=n, text=abo_name(p, n) + ': Was kostet es?'))
        lad = [z for z in liste['aufladungen'] if z['anbieter'] == p and anfang.isoformat() <= z['datum'] <= ende.isoformat()]
        alle_lad = sorted((z for z in liste['aufladungen'] if z['anbieter'] == p), key=lambda z: z['datum'])
        auf = p in liste['aufladbar']
        keine = rk.keine_aufladung(liste, p, (anfang, ende))
        if auf and not lad and not keine:
            aufgaben.append(dict(art='aufladung', anbieter=p, name='', text=p + ': Was hast Du diesen Monat aufgeladen?'))
        if p in rk.BEKANNTE_ANBIETER and not namen:
            aufgaben.append(dict(art='neu', anbieter=p, name='', text=p + ': Was kostet es?'))
        anbieter.append(dict(name=p, summe=rk._geld(w['bekannt_eur']) + ' €',
            anteil=0 if not kosten['bekannt_eur'] else w['bekannt_eur'] / kosten['bekannt_eur'] * 100,
            abos=abos, aufladbar=auf, aufladungen=dict(zahl=len(lad), summe=rk._geld(w['aufladungen_eur']) + ' €',
            zuletzt=tag(max(z['datum'] for z in lad), h) if lad else '', keine=keine, eintraege=lad,
            letzter_betrag=None if not alle_lad else rk._geld(alle_lad[-1]['betrag']).replace('.', ''))))
    preise = sum(a['betrag'] is not None for a, _, _ in rk._aktive_eintraege(liste, 'Claude', (h, h)))
    if konten is not None and konten > preise:
        aufgaben.append(dict(art='neu', anbieter='Claude', name='', text=f'Claude: {konten} Konten, {preise} Preise. Was kostet das fehlende?'))
    wirksam = rk._wirksame_eingaben(liste['journal'])
    verlauf = [dict(zeit=z['zeit'], text=satz(z['eingabe'], h), ruecknehmbar=i in wirksam)
               for i, z in enumerate(liste['journal'])][-LETZTE_EINGABEN:][::-1]
    return dict(heute=h.isoformat(), monat=MONATE[h.month - 1], naechster=MONATE[folge.month - 1],
        summe=kosten['bekannt_eur'], abos_jetzt=abos_jetzt, abos_naechst=abos_naechst,
        anbieter=anbieter, aufgaben=aufgaben, verlauf=verlauf, kosten=kosten, konten_orca=konten,
        liste_stand=liste['journal'][-1]['zeit'] if liste['journal'] else None, uebersicht=nachzug.lage())


def uebersicht_sofort(ziel, *, jetzt=None):
    """Schritt 1 unter derselben Sperre wie der gesamte Quellenlauf; kein Index."""
    with ce.lauf_sperre(ziel, 'realkosten.lock'):
        pfad = Path(ziel) / 'assets/daten/realkosten.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        daten = h['daten']
        ce.schema_pruefen('realkosten', daten)
        konten = daten.get('konten_orca')
        p = rq.preisteil(jetzt=jetzt, konten=konten)
        if not p['lesbar']:
            raise rk.QuelleNichtLesbar(p['hinweis'])
        daten['preisliste'] = p
        daten['kacheln']['rk_zahlt'] = rq.preiskachel(p, konten)
        bringt = daten['kacheln']['rk_bringt']
        if PREIS_WARNUNG not in bringt['pillen']:
            bringt['pillen'].append(PREIS_WARNUNG)
            bringt['detail']['hinweise'].append(PREIS_WARNUNG)
        ce.json_schreiben(pfad, h)


class Nachzug:
    """Schritt 2: ein Arbeiter, ein boolescher Folgeruf, keine Lauf-Schlange."""
    def __init__(self, ziel, protokoll):
        self.ziel, self.protokoll = ziel, protokoll
        self.cv = threading.Condition()
        self.folge = self.aktiv = self.ende = False
        self.fehler = None
        self.thread = None
        self.angeschlossen = all(os.environ.get(n, '').strip() for n in lm.UMGEBUNG)

    def lage(self):
        with self.cv:
            return dict(laeuft=self.aktiv or self.folge, fehler=self.fehler,
                meldung=('Was das Abo bringt rechnet beim nächsten Durchlauf nach.' if not self.angeschlossen else
                         'Die Übersicht konnte nicht nachrechnen.' if self.fehler else
                         'Die Übersicht rechnet gerade nach.' if self.aktiv or self.folge else ''))

    def anstossen(self):
        if not self.angeschlossen:
            return
        with self.cv:
            self.folge = True
            if self.thread is None:
                self.thread = threading.Thread(target=self.lauf, name='abo-nachzug')
                self.thread.start()
            self.cv.notify_all()

    def lauf(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.folge or self.ende)
                if not self.folge:
                    return
                self.folge, self.aktiv = False, True
                self.fehler = None
            try:
                h = ce.sammeln_quelle('realkosten', [sys.executable, str(ce.ROOT / 'scripts/cockpit_quellen.py'), 'realkosten'], self.ziel)
                fehler = None if h['zustand'] == 'ok' else 'Nachrechnen fehlgeschlagen'
            except Exception:  # Grenze des Hintergrund-Auftrags: niemals Daten ins Log.
                fehler = 'Nachrechnen fehlgeschlagen'
            with self.cv:
                self.fehler, self.aktiv = fehler, False
                self.cv.notify_all()
            self.protokoll('nachzug_fehler' if fehler else 'nachzug_ok')

    def schliessen(self):
        with self.cv:
            self.ende = True
            self.cv.notify_all()
        if self.thread is not None:
            self.thread.join()


def alltag(text, eingabe):
    betrag = eingabe.get('betrag', '')
    if re.fullmatch(rk.TAUSENDER_PUNKT_MUSTER, betrag):
        return 'Bitte ohne Punkt: ' + betrag.replace('.', '') + ' statt ' + betrag
    if re.fullmatch(rk.TAUSENDER_KOMMA_MUSTER, betrag):
        return 'Bitte ohne Komma: ' + betrag.replace(',', '').replace('.', ',') + ' statt ' + betrag
    if 'Betrag' in text:
        return 'Bitte nur eine Zahl über 0, zum Beispiel 20 oder 19,90.'
    return text.replace('ungueltig', 'ungültig').replace('zurueckgenommen', 'zurückgenommen').replace('geaendert', 'geändert')


class Anfrage(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = VERBINDUNG_S

    def log_message(self, *args):
        pass  # BaseHTTP protokolliert Pfad/Angreifertext; nur feste Ereignisse unten.

    def host_ok(self):
        return self.headers.get_all('Host') == [f'127.0.0.1:{self.server.server_port}']

    def tor(self):
        o = self.headers.get_all('Origin')
        return self.host_ok() and o is not None and len(o) == 1 and o[0] in self.server.herkunft

    def antworte(self, code, obj):
        self.server.protokoll('antwort_' + str(code))
        obj['hinweise'] = (['Das Dienst-Protokoll ist nicht schreibbar.']
                           if self.server.protokoll_fehler else [])
        roh = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(code)
        for k, v in [('Content-Type', 'application/json; charset=utf-8'), ('Content-Length', str(len(roh))),
                     ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'),
                     ('Vary', 'Origin'), ('Connection', 'close')]:
            self.send_header(k, v)
        if self.tor():
            self.send_header('Access-Control-Allow-Origin', self.headers['Origin'])
        if self.command == 'OPTIONS' and code == 200:
            self.send_header('Access-Control-Allow-Methods', 'GET, POST')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-KS-Merkmal')
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(roh)
        except OSError:
            self.server.protokoll('antwort_verbindung_abgebrochen')

    def fehler(self, code, art, text):
        self.antworte(code, dict(art=art, meldung=text, gespeichert=None, stand=None))

    def do_GET(self):
        if not self.tor():
            return self.fehler(403, 'herkunft', 'Diese Seite darf nicht zugreifen.')
        if self.path != '/stand':
            return self.fehler(404, 'pfad', 'Diese Adresse gibt es nicht.')
        try:
            st = stand(self.server.ziel, self.server.nachzug)
        except Exception:  # Lese-Systemgrenze; keine Daten oder Exception-Texte loggen.
            return self.fehler(503, 'liste', 'Die Preisliste ist nicht lesbar. Es wird nichts überschrieben.')
        self.antworte(200, dict(merkmal=self.server.merkmal, **st))

    def do_OPTIONS(self):
        if not self.tor():
            return self.fehler(403, 'herkunft', 'Diese Seite darf nicht zugreifen.')
        if self.path not in {'/stand', '/eingabe'}:
            return self.fehler(404, 'pfad', 'Diese Adresse gibt es nicht.')
        self.antworte(200, {})

    def do_POST(self):
        if not self.tor():
            return self.fehler(403, 'herkunft', 'Nicht gespeichert. Diese Seite darf nicht zugreifen.')
        if self.path != '/eingabe':
            return self.fehler(404, 'pfad', 'Nicht gespeichert. Diese Adresse gibt es nicht.')
        laengen = self.headers.get_all('Content-Length')
        if self.headers.get_all('Transfer-Encoding') or not laengen or len(laengen) != 1 or not re.fullmatch(r'[0-9]{1,8}', laengen[0]):
            return self.fehler(411, 'laenge', 'Nicht gespeichert. Die Länge der Anfrage fehlt oder stimmt nicht.')
        n = int(laengen[0])
        if n > MAX_ANFRAGE_BYTE:
            return self.fehler(413, 'laenge', 'Nicht gespeichert. Die Eingabe ist zu lang.')
        if self.headers.get_all('Content-Type') != ['application/json']:
            return self.fehler(415, 'typ', 'Nicht gespeichert. Die Anfrage braucht JSON.')
        merkmale = self.headers.get_all('X-KS-Merkmal')
        if not merkmale or len(merkmale) != 1 or not secrets.compare_digest(merkmale[0].encode(), self.server.merkmal.encode()):
            return self.fehler(409, 'merkmal', 'Nicht gespeichert. Bitte die Seite neu verbinden.')
        try:
            roh = self.rfile.read(n)
            if len(roh) != n:
                raise ValueError('Unvollstaendig')
            def objekt(paare):
                d = {}
                for k, v in paare:
                    if k in d:
                        raise ValueError('Doppeltes Feld')
                    d[k] = v
                return d
            e = json.loads(roh.decode('utf-8'), object_pairs_hook=objekt)
            if not isinstance(e, dict) or not isinstance(e.get('aktion'), str) or e['aktion'] not in AKTIONEN:
                raise ValueError('Aktion')
            felder, bau = AKTIONEN[e['aktion']]
            if set(e) != {'aktion', *felder.split()} or not all(isinstance(v, str) and 0 < len(v) <= MAX_FELD_ZEICHEN and v.isprintable() for v in e.values()):
                raise ValueError('Felder')
            for feld in ('bestaetigt', 'aufladbar'):
                if feld in e and e[feld] not in {'ja', 'nein'}:
                    raise ValueError('Ja/Nein')
        except (ValueError, TypeError, RecursionError, OSError):
            return self.fehler(400, 'eingabe', 'Nicht gespeichert. Die Eingabe ist nicht lesbar.')
        with self.server.eingabe_sperre:
            self.speichern(e, bau)

    def speichern(self, e, bau):
        try:
            zeitpunkt = rk._jetzt()
            jetzt = datetime.fromisoformat(zeitpunkt).astimezone(rk.ANZEIGE_ZONE)
            heute = jetzt.date()
            befehl = bau(e, heute)
        except Exception:  # Sicher VOR dem Schreibaufruf.
            return self.fehler(503, 'nicht_gespeichert', 'Nicht gespeichert. Die Eingabe konnte nicht vorbereitet werden.')
        frage, ruecknahme = [], []
        def vorher(d):
            if e['aktion'] == 'zuruecknehmen':
                ziel = next((z for z in d['journal'] if z['zeit'] == e['zeit']), None)
                if ziel is not None:
                    ruecknahme.append(satz(ziel['eingabe'], heute))
            if e['aktion'] == 'aufladung':
                if rk._datum(e['datum']) > heute:
                    raise rk.EingabeAbgewiesen('Dieser Tag kommt erst noch.')
                if e['bestaetigt'] != 'ja' and dict(anbieter=e['anbieter'], datum=e['datum'], betrag=rk._eingabe_betrag(e['betrag'])) in d['aufladungen']:
                    frage.append(True)
                    raise rk.EingabeAbgewiesen('Diese Zahlung steht schon da. Noch einmal gezahlt?')
        try:
            code, _, fehler = rk.ausfuehren(befehl, vorpruefung=vorher, zeitpunkt=zeitpunkt)
        except Exception:  # Abbruch WAEHREND Schreiben: dessen Ausgang ist unbekannt.
            self.server.protokoll('schreiben_unklar')
            return self.fehler(503, 'unklar', 'Unklar, ob gespeichert, bitte unter Letzte Eingaben nachsehen')
        if code:
            return self.fehler(409 if frage else 422 if code == rk.ABWEISUNG else 503,
                'doppelt' if frage else 'nicht_gespeichert', ('Nicht gespeichert. ' if not frage else '') + alltag(' '.join(fehler), e))
        gespeichert, st = None, None
        anzeigefehler = False
        try:
            uebersicht_sofort(self.server.ziel, jetzt=jetzt)
        except Exception:  # Bestaetigt gespeichert, unabhaengige Schritte weiter versuchen.
            anzeigefehler = True
        try:
            self.server.nachzug.anstossen()
        except Exception:
            anzeigefehler = True
        try:
            st = stand(self.server.ziel, self.server.nachzug, jetzt=jetzt)
            gespeichert = dict(zeit=st['liste_stand'], text=st['verlauf'][0]['text'])
        except Exception:
            anzeigefehler = True
        if anzeigefehler:
            self.server.protokoll('gespeichert_anzeigefehler')
            return self.antworte(200, dict(art='anzeige', meldung='Gespeichert, aber die Anzeige ließ sich nicht erneuern', gespeichert=gespeichert, stand=st))
        meldung = 'Gespeichert'
        if e['aktion'] == 'zuruecknehmen':
            meldung += '. Rückgängig: ' + ruecknahme[0]
        self.antworte(200, dict(art='gespeichert', meldung=meldung, gespeichert=gespeichert, stand=st))


class Dienst(ThreadingHTTPServer):
    # Nicht-daemon: server_close wartet auf laufende Anfragen, Nachzug ebenso.
    daemon_threads = False
    allow_reuse_address = False

    def __init__(self, ziel, *, port=ABO_PORT, cockpit_port=COCKPIT_PORT, protokoll=None, code_dateien=None):
        self.ziel = Path(ziel)
        self.ziel.mkdir(parents=True, exist_ok=True)
        self._protokoll = protokoll if protokoll is not None else self.protokollieren
        self.protokoll_fehler = False
        self.log_sperre = threading.Lock()
        self.eingabe_sperre = threading.Lock()
        self.herkunft = {f'http://127.0.0.1:{cockpit_port}', f'http://localhost:{cockpit_port}'}
        self.merkmal = secrets.token_urlsafe(MERKMAL_BYTES)
        self.code_dateien = [Path(p) for p in code_dateien] if code_dateien is not None else [Path(m.__file__) for m in (sys.modules[__name__], rk, rq, ce, rk.ablage_zustand, lm)]
        self.code_stand = self.code_signatur()
        self.code_neu = False
        self.nachzug = Nachzug(self.ziel, self.protokoll)
        super().__init__(('127.0.0.1', port), Anfrage)

    def code_signatur(self):
        return tuple((s.st_mtime_ns, s.st_size) for p in self.code_dateien for s in [p.stat()])

    def service_actions(self):
        if self.code_neu:
            return
        try:
            neu = self.code_signatur() != self.code_stand
        except OSError:
            neu = True  # Nachzug entfernt/verschiebt Code: ebenfalls sauber beenden.
        if neu:
            self.code_neu = True
            self.protokoll('code_geaendert')
            threading.Thread(target=self.shutdown, name='abo-stopp').start()

    def server_close(self):
        super().server_close()
        self.nachzug.schliessen()

    def handle_error(self, request, client_address):
        self.protokoll('anfrage_abgebrochen')  # Nie Traceback mit Eingabedaten.

    def protokoll(self, ereignis):
        try:
            self._protokoll(ereignis)
        except OSError:
            # Dateisystem-Grenze: Log-Ausfall darf keine Speicherantwort abreissen.
            # Kein stiller Ersatzort: Fehler bleibt in jeder folgenden Antwort laut.
            self.protokoll_fehler = True

    def protokollieren(self, ereignis):
        jetzt = datetime.now(timezone.utc)
        with self.log_sperre, (self.ziel / ('abo_dienst_' + jetzt.strftime('%Y-%m') + '.jsonl')).open('a', encoding='utf-8') as f:
            f.write(json.dumps(dict(zeit=jetzt.isoformat(), ereignis=ereignis)) + '\n')


def main(argv=None):
    if argv:
        return 2
    ziel = ce.ausgabeort()
    ziel.mkdir(parents=True, exist_ok=True)
    try:
        port = port_lesen('KS_ABO_PORT', ABO_PORT)
        cockpit_port = port_lesen('KS_COCKPIT_PORT', COCKPIT_PORT)
        from cockpit_takt_start import orca_fuer_kind
        orca = orca_fuer_kind(os.environ)
        if orca is not None:
            os.environ['KS_ORCA_BIN'] = orca
        dienst = Dienst(ziel, port=port, cockpit_port=cockpit_port)
    except (OSError, ValueError) as exc:
        # Dieselbe Monatsdatei, auch unter pythonw. Keine Exception-Texte mit
        # Nutzereingaben/Pfaden: nur fester Grund und Betriebssystem-Fehlercode.
        if isinstance(exc, ValueError):
            grund = 'Port ungültig. Bitte KS_ABO_PORT und KS_COCKPIT_PORT prüfen.'
        elif exc.errno == errno.EADDRINUSE or getattr(exc, 'winerror', None) == 10048:
            grund = 'Port bereits belegt. Dienst startet nicht.'
        else:
            grund = 'Dienst startet nicht: Betriebssystemfehler ' + str(exc.errno)
        jetzt = datetime.now(timezone.utc)
        with (ziel / ('abo_dienst_' + jetzt.strftime('%Y-%m') + '.jsonl')).open('a', encoding='utf-8') as f:
            f.write(json.dumps(dict(zeit=jetzt.isoformat(), ereignis='start_fehler', grund=grund)) + '\n')
        return 1
    try:
        dienst.protokoll('start')
        dienst.serve_forever(poll_interval=CODE_PRUEF_TAKT_S)
    except KeyboardInterrupt:
        pass
    finally:
        dienst.server_close()
        dienst.protokoll('ende')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
