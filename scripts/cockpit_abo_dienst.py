"""E8c-2: lokaler Abo-Dienst, Standardbibliothek und vorhandene KS-Module.

Abhaengigkeiten: rk.ausfuehren (einziger Listen-Schreibweg), rq.preisteil /
preiskachel, ce.sammeln_quelle / lauf_sperre; Konsument E8c-3. Browser und
Windows-Aufgabe bleiben unveraendert (leer).

JSON-Vertrag fuer E8c-3 (Texte immer mit textContent maskieren, nie innerHTML):
GET /stand -> {merkmal, heute: ISO-Tag, monat, naechster, summe: Zahl|null,
 abos_jetzt, abos_naechst, anbieter: [{name,summe,anteil,aufladbar,
 abos: [{name,titel,preis: Text|null,endet,notiz,ab,bis,geplant: [Abo]}],
 aufladungen: {zahl,summe,zuletzt,keine,eintraege: [Zahlung],letzter_betrag}}],
 aufgaben: [{art,anbieter,name,text,ab?,bis?}], verlauf: [{zeit,anzeigezeit: ISO-Zeit|null,text,ruecknehmbar,zurueckgenommen}],
 erstpreis traegt ab als Text (leer = Abschnitt ohne Beginn); die Aufgabe
 liefert ab/bis als ISO-Tag|null. Die Vorpruefung schuetzt fremde Preisnachtraege.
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
from contextlib import ExitStack
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import errno
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys
import threading
import time

import cockpit_erzeuger as ce
import cockpit_realkosten as rk
import cockpit_realkosten_quelle as rq
import langfuse_modelle as lm

# Wert/Quelle/Folge: Bauplan W13 E8c, Entscheid Schutz, Wertetabelle.
ABO_PORT = ce.ABO_PORT  # Gemeinsamer Wert, Bauplan Schutz-Wertetabelle.
# Stoerfall-Grenze unveraendert 0 s (Nachbesserung 1: hoechstens 1 s).
# Normale Quellenlaeufe halten diese kurze Dateisperre nicht mehr.
SOFORT_SPERR_WARTEN_S = 0.0
COCKPIT_PORT = 8080  # Bestehender Glance-Standard, KS_COCKPIT_PORT ueberstimmt.
MAX_ANFRAGE_BYTE = 2048  # BAUCH: ca. 120 Byte je Eingabe; groesser -> 413.
MAX_FELD_ZEICHEN = 80  # BAUCH: laengere Texte werden laut abgewiesen.
VERBINDUNG_S = 10  # BAUCH: haengende Verbindungen sammeln sich; nur diese endet.
LETZTE_EINGABEN = 8  # Entwurf A: die letzten acht, Journal bleibt vollstaendig.
MERKMAL_BYTES = 32  # Schutz Regel 4: token_urlsafe(32), neu je Dienststart.
CODE_PRUEF_TAKT_S = 0.5  # Python serve_forever-Standard; Nachzug naechster Takt.
PREIS_WARNUNG = rq.PREIS_WARNUNG
MONATE = 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember'.split()
AKTIONEN = {
    'preis': ('anbieter name betrag ab', lambda f, h: ['preis', f['anbieter'], f['name'], f['betrag'], 'ab', f['ab']]),
    'erstpreis': ('anbieter name betrag ab', lambda f, h: ['preis', f['anbieter'], f['name'], f['betrag'], 'ab', f['ab'] or date.min.isoformat()]),
    'ende': ('anbieter name bis', lambda f, h: ['ende', f['anbieter'], f['name'], f['bis']]),
    'weiter': ('anbieter name', lambda f, h: ['weiter', f['anbieter'], f['name']]),
    'neu': ('anbieter name betrag ab aufladbar', lambda f, h: ['abo', f['anbieter'], f['name'], f['betrag'], 'neu', 'ab', f['ab'], *(['aufladbar'] if f['aufladbar'] == 'ja' else [])]),
    'aufladung': ('anbieter betrag datum bestaetigt', lambda f, h: ['aufladung', f['anbieter'], f['datum'], f['betrag']]),
    'keine': ('anbieter monat', lambda f, h: ['keine-aufladung', f['anbieter'], f['monat']]),
    'zuruecknehmen': ('zeit', lambda f, h: ['zuruecknehmen', f['zeit']]),
}


port_lesen = ce.port_lesen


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
            return f'{abo_name(p, n)} {geld(b)}' + ('' if d == date.min.isoformat() else ' ab ' + tag(d, heute))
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
            d = datetime.fromisoformat(zeit).astimezone(rk.ANZEIGE_ZONE).date()
            return 'Rücknahme der Eingabe vom ' + tag(d.isoformat(), heute)
        case ['kurs', b, 'usd-je-eur', d]:
            rk._eingabe_betrag(b)
            rk._datum(d)
            return 'Wechselkurs geändert'
    return 'Eingabe im Cockpit'


def letzter_kontenstand(ziel):
    pfad = Path(ziel) / 'assets/daten/realkosten.json'
    if not pfad.exists():
        return None  # Noch kein Sammlerlauf: ausdruecklich unbekannt.
    h = json.loads(pfad.read_text(encoding='utf-8'))
    if h['daten'] is None:
        return None  # Ausgefallene Quelle ohne letzten Stand.
    ce.schema_pruefen('realkosten', h['daten'])
    return h['daten'].get('konten_orca')  # Vertrag: additive, optionale Zahl.


def abo_zeile(reihe, p, n, heute):
    """Einzige Auswahl- und Darstellungsregel fuer eine Abo-Zeile (Entwurf A).

    Lage                  | Betrag / vorbelegtes Feld | Hinweis
    heute aktiv           | heute laufender Abschnitt | Wechsel im Monat + Plan
    heute Luecke / davor  | naechster geplanter       | kein Abo / Beginn + Plan
    alle beendet          | juengster beendeter       | Ende
    Jeder weitere Monatsabschnitt und jeder Plan wird genannt; vergangene
    Preise mit bis, neue mit ab. Luecken bleiben sichtbar, nie als Laufzeit.
    Die MonatsSUMME kommt unabhaengig hiervon ausschliesslich aus monatskosten.
    """
    reihe = sorted(reihe, key=lambda a: a['ab'] or '')
    iso = heute.isoformat()
    anfang = heute.replace(day=1).isoformat()
    aktive = [a for a in reihe if (a['ab'] or '') <= iso and (a['bis'] is None or a['bis'] >= iso)]
    geplant = [a for a in reihe if a['ab'] and a['ab'] > iso]
    a = aktive[0] if aktive else geplant[0] if geplant else reihe[-1]
    notiz = []
    if not aktive:
        notiz.append('Zurzeit kein laufendes Abo')
        if geplant:
            notiz.append('beginnt am ' + tag(a['ab'], heute))
    sichtbar = [x for x in reihe if (x['bis'] is None or x['bis'] >= anfang)]
    for x in sichtbar:
        geld = 'Preis fehlt' if x['betrag'] is None else rk._geld(x['betrag']) + ' €'
        if x['bis'] and x['bis'] < iso:
            notiz.append('bis ' + tag(x['bis'], heute) + ' ' + geld)
        if x['ab'] and (x['ab'] > anfang or x is not a):
            notiz.append('ab ' + tag(x['ab'], heute) + ' ' + geld)
    for links, rechts in zip(reihe, reihe[1:]):
        if links['bis'] and rechts['ab']:
            beginn = rk._datum(links['bis']) + rk.VORTAG
            ende = rk._datum(rechts['ab']) - rk.VORTAG
            if beginn <= ende and ende.isoformat() >= anfang:
                notiz.append('kein Abo vom ' + tag(beginn.isoformat(), heute) + ' bis ' + tag(ende.isoformat(), heute))
    if reihe[-1]['bis']:
        notiz.append('endet am ' + tag(reihe[-1]['bis'], heute))
    return dict(name=n, titel=abo_name(p, n), preis=None if a['betrag'] is None else rk._geld(a['betrag']).replace('.', ''),
                endet=bool(reihe[-1]['bis']), notiz=', '.join(notiz), ab=a['ab'], bis=a['bis'], geplant=geplant)


def verlauf_lesen(journal, heute):
    """Alte, laut Listenvertrag gueltige Eintraege blockieren die Seite nicht."""
    start = max(0, len(journal) - LETZTE_EINGABEN)
    letzte = list(enumerate(journal[start:], start))
    eindeutig = True
    try:
        wirksam = rk._wirksame_eingaben(journal)
    except rk.EingabeAbgewiesen:
        eindeutig = False
        wirksam = set()  # Doppelte Kennungen / alte Ruecknahmen sind nicht gezielt adressierbar.
    verlauf = []
    for i, z in reversed(letzte):
        try:
            text = satz(z['eingabe'], heute)
        except (ValueError, rk.EingabeAbgewiesen, IndexError, OverflowError):
            text = 'Eingabe im Cockpit'
        try:
            zeit = datetime.fromisoformat(z['zeit'])
            anzeigezeit = zeit.isoformat() if zeit.utcoffset() is not None else None
        except (ValueError, OverflowError):
            anzeigezeit = None  # Listenvertrag erlaubt alte Text-Kennungen.
        verlauf.append(dict(zeit=z['zeit'], anzeigezeit=anzeigezeit, text=text,
                            ruecknehmbar=i in wirksam and text != 'Eingabe im Cockpit' and anzeigezeit is not None,
                            zurueckgenommen=eindeutig and i not in wirksam))
    return verlauf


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
    uebersicht = nachzug.lage()
    try:
        konten = letzter_kontenstand(ziel)
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        konten = None  # Abgeleitete Datei defekt, nicht die Preisliste.
        uebersicht = {**uebersicht, 'meldung': 'Die Übersicht ist gerade nicht lesbar. Eintragen geht weiterhin.'}
    aufgaben, anbieter = [], []
    for p, w in kosten['anbieter'].items():
        abos = []
        namen = dict.fromkeys(a['bezeichnung'] for a in liste['abos'] if a['anbieter'] == p)
        for n in namen:
            reihe = sorted((a for a in liste['abos'] if (a['anbieter'], a['bezeichnung']) == (p, n)), key=lambda a: a['ab'] or '')
            abos.append(abo_zeile(reihe, p, n, h))
            for a in reihe:
                if a['betrag'] is None:
                    aufgaben.append(dict(art='erstpreis', anbieter=p, name=n, ab=a['ab'], bis=a['bis'],
                        text=abo_name(p, n) + ': Was kostet es?' + (' ab ' + tag(a['ab'], h) if a['ab'] else '')
                             + (' bis ' + tag(a['bis'], h) if a['bis'] else '')))
        lad = [z for z in liste['aufladungen'] if z['anbieter'] == p and anfang.isoformat() <= z['datum'] <= ende.isoformat()]
        alle_lad = sorted((z for z in liste['aufladungen'] if z['anbieter'] == p), key=lambda z: z['datum'])
        auf = p in liste['aufladbar']
        keine = rk.keine_aufladung(liste, p, (anfang, ende))
        if rk.aufladungen_erwartet(liste, p, (anfang, ende)) and not lad and not keine:
            aufgaben.append(dict(art='aufladung', anbieter=p, name='', text=p + ': Was hast Du diesen Monat aufgeladen?'))
        if p in rk.BEKANNTE_ANBIETER and not namen:
            aufgaben.append(dict(art='neu', anbieter=p, name='', text=p + ': Was kostet es?'))
        anbieter.append(dict(name=p, summe=rk._geld(w['bekannt_eur']) + ' €',
            anteil=0 if not kosten['bekannt_eur'] else w['bekannt_eur'] / kosten['bekannt_eur'] * 100,
            abos=abos, aufladbar=auf, aufladungen=dict(zahl=len(lad), summe=rk._geld(w['aufladungen_eur']) + ' €',
            zuletzt=tag(max(z['datum'] for z in lad), h) if lad else '', keine=keine, eintraege=lad,
            letzter_betrag=None if not alle_lad else rk._geld(alle_lad[-1]['betrag']).replace('.', ''))))
    laufende = len(rk._aktive_eintraege(liste, 'Claude', (h, h)))
    preise = sum(a['betrag'] is not None for a, _, _ in rk._aktive_eintraege(liste, 'Claude', (h, h)))
    if konten is not None and konten > laufende:
        aufgaben = [a for a in aufgaben if not (a['art'] == 'neu' and a['anbieter'] == 'Claude')]
        aufgaben.append(dict(art='neu', anbieter='Claude', name='', text=f'Claude: {konten} Konten, {preise} Preise. Was kostet das fehlende?'))
    verlauf = verlauf_lesen(liste['journal'], h)
    return dict(heute=h.isoformat(), monat=MONATE[h.month - 1], naechster=MONATE[folge.month - 1],
        summe=kosten['bekannt_eur'], abos_jetzt=abos_jetzt, abos_naechst=abos_naechst,
        anbieter=anbieter, aufgaben=aufgaben, verlauf=verlauf, kosten=kosten, konten_orca=konten,
        liste_stand=liste['journal'][-1]['zeit'] if liste['journal'] else None, uebersicht=uebersicht)


def uebersicht_sofort(ziel, *, jetzt=None, warten=False):
    """Nur Datei lesen, aktuellen Preis einsetzen und schreiben unter Sperre.

    False meldet den Stoerfall einer belegten Dateisperre. Der vorgemerkte
    Arbeiter uebernimmt dann ausserhalb der HTTP-Antwort, auch ohne Langfuse.
    Jeder Quellenlauf setzt vor seinem Schreiben selbst den neuesten Preis ein.
    """
    with ExitStack() as stack:
        try:
            stack.enter_context(ce.lauf_sperre(ziel, 'realkosten.lock', warte_s=None if warten else SOFORT_SPERR_WARTEN_S))
        except BlockingIOError:
            return False
        pfad = Path(ziel) / 'assets/daten/realkosten.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        daten = h['daten']
        ce.schema_pruefen('realkosten', daten)
        konten = daten.get('konten_orca')
        p = rq.preisteil(jetzt=jetzt, konten=konten)
        if not p['lesbar']:
            raise rk.QuelleNichtLesbar(p['hinweis'])
        rq.preisteil_einsetzen(daten, p, nachrechnen=True)
        ce.json_schreiben(pfad, h)
        return True


class Nachzug:
    """Schritt 2: ein Arbeiter, ein boolescher Folgeruf, keine Lauf-Schlange."""
    def __init__(self, ziel, protokoll):
        self.ziel, self.protokoll = ziel, protokoll
        self.cv = threading.Condition()
        self.folge = self.aktiv = self.ende = self.preis_folge = False
        self.fehler = None
        self.thread = None
        self.angeschlossen = all(os.environ.get(n, '').strip() for n in lm.UMGEBUNG)

    def lage(self):
        with self.cv:
            return dict(laeuft=self.aktiv or self.folge, fehler=self.fehler,
                meldung=('Die Übersicht konnte nicht nachrechnen.' if self.fehler else
                         'Die Übersicht rechnet gerade nach.' if self.aktiv or self.folge or self.preis_folge else
                         'Was das Abo bringt rechnet beim nächsten Durchlauf nach.' if not self.angeschlossen else ''))

    def vormerken(self):
        with self.cv:
            self.preis_folge = True

    def anstossen(self):
        with self.cv:
            if not self.angeschlossen and not self.preis_folge:
                return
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
                self.folge, self.aktiv, self.preis_folge = False, True, False
                self.fehler = None
            try:
                fehler = None
                if self.angeschlossen:
                    h = ce.sammeln_quelle('realkosten', [sys.executable, str(ce.ROOT / 'scripts/cockpit_quellen.py'), 'realkosten'], self.ziel)
                    fehler = None if h['zustand'] == 'ok' else 'Nachrechnen fehlgeschlagen'
                else:
                    # Nur der Stoerfall-Nachzug ohne Langfuse braucht Schritt 1.
                    # Volle Laeufe fuehren Preise selbst vor dem Schreiben zusammen.
                    uebersicht_sofort(self.ziel, warten=True)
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


def alltag(text, eingabe, protokoll):
    betrag = eingabe.get('betrag', '')
    if re.fullmatch(rk.TAUSENDER_PUNKT_MUSTER, betrag):
        return 'Bitte ohne Punkt: ' + betrag.replace('.', '') + ' statt ' + betrag
    if re.fullmatch(rk.TAUSENDER_KOMMA_MUSTER, betrag):
        return 'Bitte ohne Komma: ' + betrag.replace(',', '').replace('.', ',') + ' statt ' + betrag
    uebersetzungen = [
        ('Betrag braucht Ziffern', 'Bitte nur eine Zahl über 0, zum Beispiel 20 oder 19,90.'),
        ('Betrag/Kurs', 'Bitte nur eine Zahl über 0, zum Beispiel 20 oder 19,90.'),
        ('Datum muss', 'Bitte einen Tag im Format JJJJ-MM-TT eingeben.'),
        ('Datum ungueltig:', 'Diesen Tag gibt es nicht. Bitte das Datum prüfen.'),
        ('Monat muss', 'Bitte einen Monat im Format JJJJ-MM eingeben.'),
        ('Quelle nicht lesbar', 'Die Preisliste ist nicht lesbar. Es wird nichts überschrieben.'),
        ('Nicht geschrieben:', 'Die Preisliste konnte nicht gespeichert werden. Bitte später noch einmal versuchen.'),
        ('Kein laufender Eintrag;', 'An diesem Tag lief das Abo nicht. Bitte einen anderen Beginn wählen.'),
        ('An diesem Tag lief das Abo nicht', 'An diesem Tag lief das Abo nicht. Bitte einen anderen Beginn wählen.'),
        ('ab muss nach dem juengsten Eintrag liegen', 'Der Beginn muss nach dem letzten eingetragenen Zeitraum liegen.'),
        ('Vortag nicht darstellbar', 'Bitte einen späteren Beginn wählen.'),
        ('bis liegt vor ab', 'Das Ende liegt vor dem Beginn. Bitte das Datum prüfen.'),
        ('Name/Text muss nicht leer sein', 'Bitte einen Namen eingeben.'),
        ('Abo nicht gefunden', 'Dieses Abo ist nicht mehr in der Liste. Bitte die Seite neu verbinden.'),
        ('Anbieter nicht aufladbar;', 'Für diesen Anbieter sind noch keine Aufladungen vorgesehen.'),
        ('Unbekannter Anbieter', 'Dieser Anbieter steht noch nicht in der Liste. Bitte Neues Abo wählen.'),
        ('Kein beendetes Abo', 'Dieses Abo läuft bereits ohne Ende weiter.'),
        ('In diesem Monat ist schon eine Aufladung eingetragen', 'In diesem Monat steht schon eine Aufladung. Bitte unter Letzte Eingaben nachsehen.'),
        ('Dieser Monat ist schon so eingetragen', 'Für diesen Monat ist bereits eingetragen, dass es keine Aufladung gab.'),
        ('Diese Eingabe gibt es nicht mehr', 'Diese Eingabe gibt es nicht mehr.'),
        ('Diese Eingabe ist schon zurueckgenommen', 'Diese Eingabe wurde schon zurückgenommen.'),
        ('Diese Kennung ist nicht eindeutig', 'Diese ältere Eingabe lässt sich nicht einzeln zurücknehmen.'),
        ('Ruecknahme im Journal hat kein eindeutiges frueheres Ziel', 'Diese ältere Eingabe lässt sich nicht einzeln zurücknehmen.'),
        ('Datum der Journal-Eingabe nicht bestimmbar:', 'Diese ältere Eingabe lässt sich nicht einzeln zurücknehmen.'),
        ('Abspielen ergibt nicht den heutigen Zustand', 'Dort wurde inzwischen etwas geändert. Es wurde nichts zurückgenommen.'),
        ('Danach wurde an derselben Stelle etwas geaendert', 'Dort wurde inzwischen etwas geändert. Es wurde nichts zurückgenommen.'),
        ('Eine spätere Eingabe baut darauf auf:', 'Eine spätere Eingabe braucht diese noch. Bitte zuerst die spätere Eingabe zurücknehmen.'),
        ('Voraussetzung fehlt für ', 'Bitte zuerst die Rücknahme der früheren Eingabe aufheben.'),
    ]
    # Nur diese selbst erzeugten Meldungen duerfen unveraendert zur Seite.
    eigene = {'Dieser Tag kommt erst noch.', 'Diese Zahlung steht schon da. Noch einmal gezahlt?',
              'Der Name ist in diesem Zeitraum schon belegt. Bitte einen anderen Namen wählen oder den Preis am vorhandenen Abo ändern.',
              'Der fehlende Preis wurde inzwischen geändert. Bitte die Seite neu verbinden.',
              'Der angezeigte Monat ist vorbei. Bitte den neuen Monat ansehen.',
              'Mehrere Anbieter haben diese Schreibweise. Bitte die Liste prüfen.'}
    if text in eigene:
        return text
    for anfang, uebersetzung in uebersetzungen:
        if text.startswith(anfang):
            return uebersetzung
    protokoll('meldung_unbekannt')  # Nie Rohtext, Namen, Betraege oder Argumente loggen.
    return 'Die Eingabe konnte nicht übernommen werden. Bitte die Seite neu verbinden und die Angaben prüfen.'


class Anfrage(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = VERBINDUNG_S

    def setup(self):
        super().setup()
        # Gesamtfrist auch fuer troepfelnde Kopfzeilen/Koerper, nicht je read().
        # Nur die Leserichtung beenden; eine bestaetigte Speicherantwort bleibt moeglich.
        self.lesefrist = time.monotonic() + VERBINDUNG_S
        self.lesewecker = threading.Timer(VERBINDUNG_S, self.lesen_beenden)
        self.lesewecker.start()

    def lesen_beenden(self):
        try:
            self.connection.shutdown(socket.SHUT_RD)
        except OSError:
            pass  # Verbindung wurde inzwischen geschlossen.

    def finish(self):
        self.lesewecker.cancel()
        self.lesewecker.join()
        super().finish()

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

    def koerper_verwerfen(self):
        """Fruehe Ablehnung: begrenzt lesen, auch bei getrenntem Kopf/Koerper.

        MAX_ANFRAGE_BYTE / VERBINDUNG_S aus Schutz-Wertetabelle. Bei fehlender
        oder widerspruechlicher Laenge nur bis EOF, Grenze oder Gesamtfrist.
        """
        laengen = self.headers.get_all('Content-Length')
        n = MAX_ANFRAGE_BYTE
        if laengen and len(laengen) == 1 and re.fullmatch(r'[0-9]{1,8}', laengen[0]):
            n = min(n, int(laengen[0]))
        frist = self.lesefrist
        try:
            while n:
                rest = frist - time.monotonic()
                if rest <= 0:
                    break
                self.connection.settimeout(rest)
                teil = self.rfile.read1(n)
                if not teil:
                    break
                n -= len(teil)
        except OSError:
            self.server.protokoll('ablehnung_koerper_unvollstaendig')
        finally:
            self.connection.settimeout(VERBINDUNG_S)

    def fehler(self, code, art, text, *, blockierende_eingabe=None):
        if self.command == 'POST' and not self.koerper_gelesen:
            self.koerper_verwerfen()
            self.koerper_gelesen = True
        self.antworte(code, dict(art=art, meldung=text, gespeichert=None, stand=None,
                                blockierende_eingabe=blockierende_eingabe))

    def do_GET(self):
        if not self.tor():
            return self.fehler(403, 'herkunft', 'Diese Seite darf nicht zugreifen.')
        if self.path != '/stand':
            return self.fehler(404, 'pfad', 'Diese Adresse gibt es nicht.')
        try:
            st = stand(self.server.ziel, self.server.nachzug)
        except rk.QuelleNichtLesbar:
            return self.fehler(503, 'liste', 'Die Preisliste ist nicht lesbar. Es wird nichts überschrieben.')
        except Exception:  # Produktgrenze: keine falsche Ursachenbehauptung.
            self.server.protokoll('stand_fehler')
            return self.fehler(503, 'anzeige', 'Die Anzeige konnte nicht geladen werden. Bitte später noch einmal versuchen.')
        self.antworte(200, dict(merkmal=self.server.merkmal, **st))

    def do_OPTIONS(self):
        if not self.tor():
            return self.fehler(403, 'herkunft', 'Diese Seite darf nicht zugreifen.')
        if self.path not in {'/stand', '/eingabe'}:
            return self.fehler(404, 'pfad', 'Diese Adresse gibt es nicht.')
        self.antworte(200, {})

    def do_POST(self):
        self.koerper_gelesen = False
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
            self.koerper_gelesen = True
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
            if set(e) != {'aktion', *felder.split()} or not all(
                    isinstance(v, str) and ((e['aktion'] == 'erstpreis' and k == 'ab' and v == '')
                    or (0 < len(v) <= MAX_FELD_ZEICHEN and v.isprintable())) for k, v in e.items()):
                raise ValueError('Felder')
            for feld in ('bestaetigt', 'aufladbar'):
                if feld in e and e[feld] not in {'ja', 'nein'}:
                    raise ValueError('Ja/Nein')
        except (ValueError, TypeError, RecursionError, OSError):
            return self.fehler(400, 'eingabe', 'Nicht gespeichert. Die Eingabe ist nicht lesbar.')
        self.speichern(e, bau)

    def speichern(self, e, bau):
        try:
            zeitpunkt = rk._jetzt()
            jetzt = datetime.fromisoformat(zeitpunkt).astimezone(rk.ANZEIGE_ZONE)
            heute = jetzt.date()
            befehl = bau(e, heute)
        except Exception:  # Sicher VOR dem Schreibaufruf.
            return self.fehler(503, 'nicht_gespeichert', 'Nicht gespeichert. Die Eingabe konnte nicht vorbereitet werden.')
        frage, ruecknahme, bestaetigung, verworfen, abweisung_details = [], [], [], [], []
        def vorher(d):
            if 'anbieter' in e:
                bekannte = dict.fromkeys([*rk.BEKANNTE_ANBIETER, *d['aufladbar'],
                    *(a['anbieter'] for a in d['abos']), *(a['anbieter'] for a in d['aufladungen'])])
                treffer = [p for p in bekannte if p.casefold() == e['anbieter'].strip().casefold()]
                if len(treffer) > 1:
                    raise rk.EingabeAbgewiesen('Mehrere Anbieter haben diese Schreibweise. Bitte die Liste prüfen.')
                if treffer:
                    e['anbieter'] = treffer[0]
                    befehl[:] = bau(e, heute)
            if e['aktion'] == 'keine' and e['monat'] != heute.strftime('%Y-%m'):
                raise rk.EingabeAbgewiesen('Der angezeigte Monat ist vorbei. Bitte den neuen Monat ansehen.')
            if e['aktion'] == 'erstpreis':
                treffer = [a for a in d['abos'] if (a['anbieter'], a['bezeichnung'], a['ab']) ==
                           (e['anbieter'], e['name'], e['ab'] or None)]
                if len(treffer) != 1 or treffer[0]['betrag'] is not None:
                    raise rk.EingabeAbgewiesen('Der fehlende Preis wurde inzwischen geändert. Bitte die Seite neu verbinden.')
            if e['aktion'] == 'neu':
                ab = rk._datum(e['ab']).isoformat()
                if any((a['anbieter'], a['bezeichnung']) == (e['anbieter'], e['name'])
                       and (a['bis'] is None or a['bis'] >= ab) for a in d['abos']):
                    raise rk.EingabeAbgewiesen('Der Name ist in diesem Zeitraum schon belegt. Bitte einen anderen Namen wählen oder den Preis am vorhandenen Abo ändern.')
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
            # Nur der Schreibaufruf: kein Quellenlauf, keine Anzeige, keine Antwort.
            with self.server.eingabe_sperre:
                code, _, fehler = rk.ausfuehren(befehl, vorpruefung=vorher, zeitpunkt=zeitpunkt,
                    bestaetigung=bestaetigung, verworfene_abos=verworfen, abweisung_details=abweisung_details)
        except Exception:  # Abbruch WAEHREND Schreiben: dessen Ausgang ist unbekannt.
            self.server.protokoll('schreiben_unklar')
            return self.fehler(503, 'unklar', 'Unklar, ob gespeichert, bitte unter Letzte Eingaben nachsehen')
        if code:
            block = abweisung_details[0] if abweisung_details else None
            text = alltag(' '.join(fehler), e, self.server.protokoll)
            if block is not None:
                tag_der_eingabe = datetime.fromisoformat(block['zeit']).astimezone(rk.ANZEIGE_ZONE).date()
                beschreibung = satz(block['eingabe'], heute) + f' (Eingabe vom {tag_der_eingabe.day}. {MONATE[tag_der_eingabe.month - 1]} {tag_der_eingabe.year})'
                text = ('Bitte zuerst die Rücknahme der früheren Eingabe aufheben; diese Eingabe braucht sie noch: '
                        if block['art'] == 'voraussetzung' else 'Bitte zuerst diese spätere Eingabe zurücknehmen: ') + beschreibung
            monat_alt = e['aktion'] == 'keine' and e['monat'] != heute.strftime('%Y-%m')
            return self.fehler(409 if frage else 422 if code == rk.ABWEISUNG else 503,
                'doppelt' if frage else 'monat' if monat_alt else 'nicht_gespeichert',
                ('Nicht gespeichert. ' if not frage else '') + text, blockierende_eingabe=block)
        gespeichert, st = None, None
        anzeigefehler = False
        try:
            # Bestaetigung stammt aus dem Schreib-Schloss, nicht aus einem evtl.
            # schon neueren Stand einer parallel beantworteten zweiten Eingabe.
            gespeichert = dict(zeit=bestaetigung[0]['zeit'], text=satz(bestaetigung[0]['eingabe'], heute))
            if verworfen:
                gespeichert['text'] += '. Dabei weggefallen: ' + '; '.join(
                    abo_name(a['anbieter'], a['bezeichnung']) + ' ' +
                    ('Preis offen' if a['betrag'] is None else rk._geld(a['betrag']) + ' €') +
                    (' ab ' + tag(a['ab'], heute) if a['ab'] else '') for a in verworfen)
            if not uebersicht_sofort(self.server.ziel, jetzt=jetzt):
                self.server.nachzug.vormerken()
        except Exception:  # Bestaetigt gespeichert, unabhaengige Schritte weiter versuchen.
            anzeigefehler = True
        try:
            self.server.nachzug.anstossen()
        except Exception:
            anzeigefehler = True
        try:
            st = stand(self.server.ziel, self.server.nachzug, jetzt=jetzt)
            # Der Stand darf neuer als die eigene Bestaetigung sein.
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
