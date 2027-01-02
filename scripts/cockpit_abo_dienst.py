"""E8c-2: lokaler Abo-Dienst, Standardbibliothek und vorhandene KS-Module.

Abhaengigkeiten: rk.ausfuehren (einziger Listen-Schreibweg), rq.preisteil /
preiskachel, ce.sammeln_quelle / lauf_sperre. Konsumenten: die Seite
tools/cockpit/assets/abo_eingabe.js und die Windows-Aufgabe aus
tools/cockpit/abo_dienst_einrichten.ps1.

JSON-Vertrag mit der Seite (Texte nur maskiert einsetzen, dort esc()):
GET /stand -> {merkmal, heute: ISO-Tag, monat, naechster, summe: Zahl|null,
 abos_jetzt, abos_naechst, anbieter: [{name,summe,anteil,aufladbar,
 abos: [{name,titel,preis: Text|null,endet,notiz,ab,bis,geplant: [Abo],
         ende: ISO-Tag|null (Ende der ganzen Reihe),
         absage_bis: ISO-Tag|null (gesetzt, solange die Reihe erst geplant ist;
         `absagen` mit diesem Tag sagt sie ab, Befehl `ende`)}],
 nachtragbar: bool (vergangener Monat, aufladbar, irgendwann Abo oder
 Aufladung: die Aufladungs-Zeile steht dort auch ohne beides im Monat),
 aufladungen: {zahl,summe,zuletzt,keine,erwartet: bool (der Rechenkern
 erwartet in diesem Monat eine Aufladung),eintraege: [Zahlung],letzter_betrag}}],
 aufgaben: [{art,anbieter,name,text,ab?,bis?}], verlauf: [{zeit,anzeigezeit: ISO-Zeit|null,text,ruecknehmbar,zurueckgenommen}],
 erstpreis traegt ab als Text (leer = Abschnitt ohne Beginn); die Aufgabe
 liefert ab/bis als ISO-Tag|null. Die Vorpruefung schuetzt fremde Preisnachtraege.
 liste_stand: ISO-Zeit|null, kosten: monatskosten(), konten_orca: int|null,
 konten_hinweis: Text|null (nur laufender Monat: Orca zaehlt mehr Claude-Konten,
 als Abos laufen, aber nicht mehr, als mit den nicht laufenden in der Liste
 stehen; dann steht dieser Satz statt der Konto-Frage),
 uebersicht: {laeuft: bool,fehler: Text|null,meldung: Text},
 gezeigt: JJJJ-MM, gezeigt_name: Text, lage: vergangen|laufend|kommend,
 zurueck: JJJJ-MM|null, zurueck_name: Text|null, vor: JJJJ-MM|null,
 vor_name: Text|null}.
Die Kopfzeile `X-KS-Monat: JJJJ-MM` waehlt bei GET /stand und POST /eingabe
den gezeigten Monat der Antwort; auf das Schreiben wirkt sie nicht. Falsche
Form oder doppelt: 400 vor jedem Schreiben. Fehlt sie oder liegt der Monat
ausserhalb der Reichweite (frueh: Vormonat oder frueherer erster Monat mit
Eintrag; spaet: Folgemonat): laufender Monat, `gezeigt` sagt welcher.
summe, kosten, anbieter und aufgaben gelten fuer den gezeigten Monat; heute,
monat, naechster und abos_* bleiben beim echten Tag. Ein anderer Monat nennt
nur darin laufende Abos und keine Preis- oder Konto-Frage, ein kommender auch
keine Aufladungs-Frage und rechnet ohne Aufladungen (summe, kosten,
aufladungen.zahl 0). Aktion `keine` gilt nicht fuer kommende Monate.
POST /eingabe -> {art: gespeichert|anzeige|nicht_gespeichert|unklar|doppelt|
 merkmal, meldung, gespeichert: {zeit,text}|null, stand: obiger Stand|null}.
Nur GET enthaelt merkmal. POST hat exakt aktion und die Felder aus AKTIONEN;
alle Werte Text, ja/nein fuer bestaetigt/aufladbar. Aktionen mit betrag duerfen
zusaetzlich betrag_bestaetigt=ja tragen; ohne das fragt ein Betrag ueber
RUECKFRAGE_AB_EUR mit 409 art=hoch nach. Bei art=merkmal ist sicher
nichts geschrieben: GET und genau einmal wiederholen. Nie sonst wiederholen.
409 doppelt fragt nach; Nein sendet KEINE zweite Anfrage. 422/503 vor Erfolg:
nicht gespeichert; Ausnahme waehrend ausfuehren: unklar; nach Erfolg: anzeige.
Beide Antworten tragen zusaetzlich hinweise: [Text], etwa bei Log-Ausfall.
OPTIONS /eingabe oder /stand ist die Vorabfrage, keine Query/anderen Pfade.
"""
from __future__ import annotations

from calendar import monthrange
from contextlib import ExitStack
from datetime import date, datetime, timedelta, timezone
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
COCKPIT_PORT = ce.PORT  # Glance-Vorgabe nur dort; KS_COCKPIT_PORT ueberstimmt.
MAX_ANFRAGE_BYTE = 2048  # BAUCH: ca. 120 Byte je Eingabe; groesser -> 413.
MAX_FELD_ZEICHEN = 80  # BAUCH: laengere Texte werden laut abgewiesen.
VERBINDUNG_S = 10  # BAUCH: haengende Verbindungen sammeln sich; nur diese endet.
LETZTE_EINGABEN = 8  # Entwurf A: die letzten acht, Journal bleibt vollstaendig.
MERKMAL_BYTES = 32  # Schutz Regel 4: token_urlsafe(32), neu je Dienststart.
CODE_PRUEF_TAKT_S = 0.5  # Python serve_forever-Standard; Nachzug naechster Takt.
# BAUCH: Tippfehler-Schutz; darueber fragt die Seite einmal nach.
RUECKFRAGE_AB_EUR = 2000
# Takt der Aufgabe KS_cockpit_takt (cockpit_takt_start.py: 15-Minuten-Takt).
TAKT_S = 15 * 60
# Quellgrenze plus 10 s Reserve (BAUCH). Danach endet der Dienst mit Protokoll
# 'nachzug_ende_unbestimmt' statt an einer gehaltenen Dateisperre zu haengen.
NACHZUG_ENDE_S = ce.ZEITGRENZE_S + 10
PREIS_WARNUNG = rq.PREIS_WARNUNG
MONATE = 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember'.split()
AKTIONEN = {
    'preis': ('anbieter name betrag ab', lambda f, h: ['preis', f['anbieter'], f['name'], f['betrag'], 'ab', f['ab']]),
    'erstpreis': ('anbieter name betrag ab', lambda f, h: ['preis', f['anbieter'], f['name'], f['betrag'], 'ab', f['ab'] or date.min.isoformat()]),
    'ende': ('anbieter name bis', lambda f, h: ['ende', f['anbieter'], f['name'], f['bis']]),
    'absagen': ('anbieter name bis', lambda f, h: ['ende', f['anbieter'], f['name'], f['bis']]),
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


def euro(betrag):
    return rk._geld(rk._eingabe_betrag(betrag)) + ' €'


def gegenstand(argv, heute):
    """Was eine Eingabe war, als Wortgruppe hinter „Zurückgenommen:“."""
    match argv:
        case ['aufladung', p, d, b]:
            wann = tag(d, heute)
            return f'Aufladung {p} {euro(b)} ' + ('von ' if wann in ('heute', 'gestern') else 'vom ') + wann
        case ['preis', *_]:
            return 'Preis ' + satz(argv, heute)
        case ['abo', *_]:
            return 'Abo ' + satz(argv, heute)
        case ['ende', p, n, d]:
            return f'Ende von {abo_name(p, n)} am {tag(d, heute)}'
        case ['weiter', p, n]:
            return f'„Doch behalten“ für {abo_name(p, n)}'
        case ['keine-aufladung', p, m]:
            return f'„Keine Aufladung“ für {p} im {monat_name(m, heute)}'
        case ['kurs', *_]:
            return 'Wechselkurs'
    return 'eine ältere Eingabe'


def journal_satz(bilden, neutral, *args):
    """Einzige Stelle, die aus einem Journal-Eintrag einen Satz fuer die Seite macht.

    Alte, laut Listenvertrag gueltige Eintraege sind nicht immer deutbar: dann neutral.
    """
    try:
        return bilden(*args)
    except (ValueError, IndexError, OverflowError, rk.EingabeAbgewiesen):
        return neutral


def abgesagt(z):
    """Name des Abos, wenn dieser Journal-Eintrag es abgesagt hat, sonst None."""
    argv = z['eingabe']
    if len(argv) != 4 or argv[0] != 'ende':
        return None
    try:
        damals = datetime.fromisoformat(z['zeit']).astimezone(rk.ANZEIGE_ZONE).date()
        ganz = rk.absage(z['vorher']['abos'], *argv[1:], damals)
    except (ValueError, OverflowError):
        return None  # Alte Text-Kennung: eine Absage schreibt immer eine ISO-Zeit.
    return abo_name(*argv[1:3]) if ganz else None


def ruecknahme_satz(zeit, heute, journal):
    """Eine Ruecknahme einer Ruecknahme stellt wieder her; das Ziel wird genannt."""
    eintraege = {z['zeit']: z for z in journal}
    def eingabe(k):
        return eintraege[k]['eingabe'] if k in eintraege else []
    wort, ziel, gesehen = 'Zurückgenommen', zeit, {zeit}
    while len(eingabe(ziel)) == 2 and eingabe(ziel)[0] == 'zuruecknehmen' and eingabe(ziel)[1] not in gesehen:
        ziel = eingabe(ziel)[1]
        gesehen.add(ziel)
        wort = 'Wiederhergestellt' if wort == 'Zurückgenommen' else 'Zurückgenommen'
    name = abgesagt(eintraege[ziel]) if ziel in eintraege else None
    if name:
        return wort + ': Absage von ' + name
    return wort + ': ' + journal_satz(gegenstand, 'eine ältere Eingabe', eingabe(ziel), heute)


def satz(argv, heute, journal=()):
    match argv:
        case ['aufladung', p, d, b]:
            return f'{p} {tag(d, heute)} mit {euro(b)} aufgeladen'
        case ['preis', p, n, b, 'ab', d]:
            return f'{abo_name(p, n)} {euro(b)}' + ('' if d == date.min.isoformat() else ' ab ' + tag(d, heute))
        case ['abo', p, n, b, *o]:
            zusatz = ' ab ' + tag(o[o.index('ab') + 1], heute) if 'ab' in o else ''
            return f'{abo_name(p, n)} {euro(b)}' + zusatz
        case ['ende', p, n, d]:
            vorbei = date.fromisoformat(d) < heute
            return f'{abo_name(p, n)} {"endete" if vorbei else "endet"} am {tag(d, heute)}'
        case ['weiter', p, n]:
            return f'{abo_name(p, n)} läuft weiter'
        case ['keine-aufladung', p, m]:
            return f'{p} im {monat_name(m, heute)} nicht aufgeladen'
        case ['zuruecknehmen', zeit]:
            return ruecknahme_satz(zeit, heute, journal)
        case ['kurs', b, 'usd-je-eur' | 'eur-je-usd', d]:
            rk._zahl(b)  # Kurspruefung: vier Nachkommastellen sind normal.
            rk._datum(d)
            return 'Wechselkurs geändert'
    return 'Eingabe im Cockpit'


def realkosten_huelle(ziel):
    """None heisst: noch kein Sammlerlauf (Datei fehlt oder Quelle ohne letzten Stand)."""
    pfad = Path(ziel) / 'assets/daten/realkosten.json'
    if not pfad.exists():
        return None
    h = json.loads(pfad.read_text(encoding='utf-8'))
    return None if h['daten'] is None else h


def letzter_kontenstand(ziel):
    h = realkosten_huelle(ziel)
    if h is None:
        return None  # Ausdruecklich unbekannt.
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
        notiz.append(('endete am ' if reihe[-1]['bis'] < iso else 'endet am ') + tag(reihe[-1]['bis'], heute))
    # Dieselbe Auswahl wie monatskosten: der erste aktive Tag des Monats zaehlt.
    letzter = heute.replace(day=monthrange(heute.year, heute.month)[1])
    im_monat = sorted(rk._aktive_eintraege({'abos': reihe}, p, (heute.replace(day=1), letzter)), key=lambda t: t[1])
    if im_monat and im_monat[0][0]['betrag'] is not None and any(
            x['betrag'] != im_monat[0][0]['betrag'] for x, _, _ in im_monat):
        notiz.append(f"Preiswechsel im Monat: für {MONATE[heute.month - 1]} zählt {rk._geld(im_monat[0][0]['betrag'])} €")
    return dict(name=n, titel=abo_name(p, n), preis=None if a['betrag'] is None else rk._geld(a['betrag']).replace('.', ''),
                endet=bool(reihe[-1]['bis']), notiz=', '.join(notiz), ab=a['ab'], bis=a['bis'], geplant=geplant,
                ende=reihe[-1]['bis'],
                absage_bis=(rk._datum(reihe[0]['ab']) - rk.VORTAG).isoformat()
                           if reihe[0]['ab'] and reihe[0]['ab'] > iso else None)


def monats_zeile(reihe, p, n, heute, zeitraum):
    """Nur-Lese-Zeile eines anderen Monats; None, wenn das Abo darin nicht lief.

    Preis ist der Abschnitt, den monatskosten zaehlt: der erste im Monat aktive.
    Hinweise nennen nur, was in diesem Monat beginnt, endet oder wechselt.
    """
    anfang, letzter = (t.isoformat() for t in zeitraum)
    aktive = [x for x, _, _ in sorted(rk._aktive_eintraege({'abos': reihe}, p, zeitraum), key=lambda t: t[1])]
    if not aktive:
        return None
    a, notiz = aktive[0], []
    for x in aktive:
        if x['ab'] and (x['ab'] > anfang or (x['ab'] == anfang and x is not a)):
            geld = 'Preis fehlt' if x['betrag'] is None else rk._geld(x['betrag']) + ' €'
            notiz.append('ab ' + tag(x['ab'], heute) + ' ' + geld)
    for links, rechts in zip(reihe, reihe[1:]):
        if links['bis'] and rechts['ab']:
            beginn = (rk._datum(links['bis']) + rk.VORTAG).isoformat()
            ende = (rk._datum(rechts['ab']) - rk.VORTAG).isoformat()
            if beginn <= ende and beginn <= letzter and ende >= anfang:
                notiz.append('kein Abo vom ' + tag(beginn, heute) + ' bis ' + tag(ende, heute))
    ende = reihe[-1]['bis']
    if ende and anfang <= ende <= letzter:
        notiz.append(('endete am ' if ende < heute.isoformat() else 'endet am ') + tag(ende, heute))
    if a['betrag'] is not None and any(x['betrag'] != a['betrag'] for x in aktive):
        notiz.append(f"Preiswechsel im Monat: für {MONATE[zeitraum[0].month - 1]} zählt {rk._geld(a['betrag'])} €")
    return dict(name=n, titel=abo_name(p, n), preis=None if a['betrag'] is None else rk._geld(a['betrag']).replace('.', ''),
                endet=bool(reihe[-1]['bis']), notiz=', '.join(notiz), ab=a['ab'], bis=a['bis'], geplant=[],
                ende=reihe[-1]['bis'], absage_bis=None)


def nachbarmonat(monat, schritt):
    """JJJJ-MM um `schritt` Monate verschoben."""
    jahr, rest = divmod(int(monat[:4]) * 12 + int(monat[5:]) - 1 + schritt, 12)
    return f'{jahr:04d}-{rest + 1:02d}'


def monat_name(monat, heute):
    """Anzeigename; die Jahreszahl nur, wenn es nicht das heutige Jahr ist."""
    return MONATE[int(monat[5:]) - 1] + (' ' + monat[:4] if int(monat[:4]) != heute.year else '')


def wirksamer_tag(abos, e, heute):
    """Tag, ab dem die Seiten-Aktion `preis` wirklich gilt.

    Trifft der gewaehlte Tag einen Abschnitt ohne Preis, auf den ein schon
    begonnener mit eigenem Preis folgt, ist dieser gemeint: Der leere bleibt
    als Frage offen. Der Befehl `preis` selbst bleibt unveraendert, weil
    Journale neu abgespielt werden.
    """
    ab, heute = rk._datum(e['ab']).isoformat(), heute.isoformat()
    reihe = sorted((a for a in abos if (a['anbieter'], a['bezeichnung']) == (e['anbieter'], e['name'])),
                   key=lambda a: a['ab'] or '')
    if reihe:
        gemeint = max(ab, reihe[0]['ab'] or '')  # Vor dem Abo-Beginn gilt er ab Beginn.
        for i, a in enumerate(reihe):
            if (a['ab'] or '') <= gemeint and (a['bis'] is None or a['bis'] >= gemeint):
                if a['betrag'] is None:
                    return next((x['ab'] for x in reihe[i + 1:]
                                 if x['ab'] <= heute and x['betrag'] is not None), ab)
                break
    return ab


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
        name = abgesagt(z)
        text = name + ' abgesagt' if name else journal_satz(satz, 'Eingabe im Cockpit', z['eingabe'], heute, journal)
        try:
            zeit = datetime.fromisoformat(z['zeit'])
            anzeigezeit = zeit.isoformat() if zeit.utcoffset() is not None else None
        except (ValueError, OverflowError):
            anzeigezeit = None  # Listenvertrag erlaubt alte Text-Kennungen.
        verlauf.append(dict(zeit=z['zeit'], anzeigezeit=anzeigezeit, text=text,
                            ruecknehmbar=i in wirksam and text != 'Eingabe im Cockpit' and anzeigezeit is not None,
                            zurueckgenommen=eindeutig and i not in wirksam))
    return verlauf


def summe_oder_null(kosten):
    """0 statt unbekannt, wenn nichts laeuft und bei keinem Anbieter ein Preis fehlt."""
    if kosten['bekannt_eur'] is None and all(w['abo_eur'] is not None for w in kosten['anbieter'].values()):
        return 0
    return kosten['bekannt_eur']


def konten_vergleich(liste, konten, heute):
    """Orcas Claude-Kontenzahl gegen die Liste: (Frage|None, Hinweis|None).

    Nicht laufend ist eine Claude-Bezeichnung ohne Abschnitt am Tag `heute`
    (beendet, pausiert oder erst geplant), je Bezeichnung einmal. Orca liefert
    nur eine Zahl: Welches Konto zu welchem Abo gehoert, ist nicht belegt.
    """
    aktiv = rk._aktive_eintraege(liste, 'Claude', (heute, heute))
    laufende = len(aktiv)
    if konten is None or konten <= laufende:
        return None, None
    laufende_namen = {a['bezeichnung'] for a, _, _ in aktiv}
    ruhend = {}
    for a in liste['abos']:
        if a['anbieter'] == 'Claude' and a['bezeichnung'] not in laufende_namen:
            ruhend.setdefault(a['bezeichnung'], []).append(a)
    fehlend = konten - laufende - len(ruhend)
    if fehlend > 0:
        text = rk.konten_preise_text(konten, rk.claude_preise(liste, heute))
        if ruhend:
            text += (', dazu 1 Abo, das gerade nicht läuft' if len(ruhend) == 1
                     else f', dazu {len(ruhend)} Abos, die gerade nicht laufen')
        frage = 'Was kostet das fehlende?' if fehlend == 1 else f'Was kosten die {fehlend} fehlenden?'
        return text + '. ' + frage, None
    iso = heute.isoformat()

    def lage(reihe):
        beginne = [a['ab'] for a in reihe if a['ab'] and a['ab'] > iso]
        enden = [a['bis'] for a in reihe if a['bis'] and a['bis'] < iso]
        if not enden:
            return 'geplant ab ' + tag(min(beginne), heute)
        if beginne:
            return 'pausiert, wieder ab ' + tag(min(beginne), heute)
        wann = tag(max(enden), heute)
        return 'beendet ' + ('' if wann == 'gestern' else 'am ') + wann

    namen = ', '.join(f'„{abo_name("Claude", n)}“ ({lage(reihe)})' for n, reihe in ruhend.items())
    konto_wort = 'Claude-Konto' if konten == 1 else 'Claude-Konten'
    abo_wort = 'Abo läuft' if laufende == 1 else 'Abos laufen'
    return None, (f'{konten} {konto_wort} in Orca, {laufende} {abo_wort}. Nicht laufend: {namen}. '
                  'Ist doch ein Konto neu, trag es über „Neues Abo“ ein.')


def stand(ziel, nachzug, *, jetzt=None, monat=None):
    liste = rk.lade_preisliste_gesperrt()
    jetzt = datetime.now(rk.ANZEIGE_ZONE) if jetzt is None else jetzt.astimezone(rk.ANZEIGE_ZONE)
    h = jetzt.date()
    laufend = h.isoformat()[:7]
    folge = date(h.year + h.month // 12, h.month % 12 + 1, 1)
    # Abos ohne Beginn verschieben die Grenze nicht: davor waere die Summe geraten.
    frueh = min([nachbarmonat(laufend, -1), *(a['ab'][:7] for a in liste['abos'] if a['ab']),
                 *(z['datum'][:7] for z in liste['aufladungen']),
                 *(m['monat'] for m in liste.get('keine_aufladung', []))])
    spaet = nachbarmonat(laufend, 1)
    gezeigt = monat if monat is not None and frueh <= monat <= spaet else laufend
    lage = 'laufend' if gezeigt == laufend else 'vergangen' if gezeigt < laufend else 'kommend'
    jahr, mon = int(gezeigt[:4]), int(gezeigt[5:])
    anfang, ende = date(jahr, mon, 1), date(jahr, mon, monthrange(jahr, mon)[1])
    zurueck = nachbarmonat(gezeigt, -1) if gezeigt > frueh else None
    vor = nachbarmonat(gezeigt, 1) if gezeigt < spaet else None
    # Auch die Abo-Zwischensummen entstehen nur im Rechenkern, nicht hier.
    nur_abos = {**liste, 'aufladungen': []}
    # Die Vorschau zaehlt keine Aufladung, auch keine mit kuenftigem Datum.
    gerechnet = nur_abos if lage == 'kommend' else liste
    kosten = rk.monatskosten(gerechnet, jahr, mon)
    abos_jetzt = summe_oder_null(rk.monatskosten(nur_abos, h.year, h.month))
    abos_naechst = summe_oder_null(rk.monatskosten(nur_abos, folge.year, folge.month))
    uebersicht = nachzug.lage(jetzt)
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
            if lage != 'laufend':  # Anderer Monat: nur lesen, keine Preis-Frage.
                zeile = monats_zeile(reihe, p, n, h, (anfang, ende))
                if zeile is not None:
                    abos.append(zeile)
                continue
            abos.append(abo_zeile(reihe, p, n, h))
            for a in reihe:
                if a['betrag'] is None:
                    aufgaben.append(dict(art='erstpreis', anbieter=p, name=n, ab=a['ab'], bis=a['bis'],
                        text=abo_name(p, n) + ': Was kostet es?' + (' ab ' + tag(a['ab'], h) if a['ab'] else '')
                             + (' bis ' + tag(a['bis'], h) if a['bis'] else '')))
        lad = [z for z in gerechnet['aufladungen'] if z['anbieter'] == p and anfang.isoformat() <= z['datum'] <= ende.isoformat()]
        alle_lad = sorted((z for z in liste['aufladungen'] if z['anbieter'] == p), key=lambda z: z['datum'])
        auf = p in liste['aufladbar']
        keine = rk.keine_aufladung(liste, p, (anfang, ende))
        erwartet = rk.aufladungen_erwartet(liste, p, (anfang, ende))
        if lage != 'kommend' and erwartet and not lad and not keine:
            wann = 'diesen Monat' if lage == 'laufend' else 'im ' + monat_name(gezeigt, h)
            aufgaben.append(dict(art='aufladung', anbieter=p, name='', text=f'{p}: Was hast Du {wann} aufgeladen?'))
        if lage == 'laufend' and p in rk.BEKANNTE_ANBIETER and not namen:
            aufgaben.append(dict(art='neu', anbieter=p, name='', text=p + ': Was kostet es?'))
        anbieter.append(dict(name=p, summe=rk._geld(w['bekannt_eur']) + ' €',
            anteil=0 if not kosten['bekannt_eur'] else w['bekannt_eur'] / kosten['bekannt_eur'] * 100,
            abos=abos, aufladbar=auf,
            nachtragbar=lage == 'vergangen' and auf and bool(namen or alle_lad), aufladungen=dict(zahl=len(lad), summe=rk._geld(w['aufladungen_eur']) + ' €',
            zuletzt=tag(max(z['datum'] for z in lad), h) if lad else '', keine=keine, erwartet=erwartet, eintraege=lad,
            letzter_betrag=None if not alle_lad else rk._geld(alle_lad[-1]['betrag']).replace('.', ''))))
    frage, konten_hinweis = konten_vergleich(liste, konten, h) if lage == 'laufend' else (None, None)
    if frage is not None:
        aufgaben = [a for a in aufgaben if not (a['art'] == 'neu' and a['anbieter'] == 'Claude')]
        aufgaben.append(dict(art='neu', anbieter='Claude', name='', text=frage))
    verlauf = verlauf_lesen(liste['journal'], h)
    return dict(heute=h.isoformat(), monat=MONATE[h.month - 1], naechster=MONATE[folge.month - 1],
        summe=summe_oder_null(kosten), abos_jetzt=abos_jetzt, abos_naechst=abos_naechst,
        anbieter=anbieter, aufgaben=aufgaben, verlauf=verlauf, kosten=kosten, konten_orca=konten,
        konten_hinweis=konten_hinweis,
        liste_stand=liste['journal'][-1]['zeit'] if liste['journal'] else None, uebersicht=uebersicht,
        gezeigt=gezeigt, gezeigt_name=monat_name(gezeigt, h), lage=lage,
        zurueck=zurueck, zurueck_name=None if zurueck is None else monat_name(zurueck, h),
        vor=vor, vor_name=None if vor is None else monat_name(vor, h))


def uebersicht_sofort(ziel, *, jetzt=None, warten=False):
    """Nur Datei lesen, aktuellen Preis einsetzen und schreiben unter Sperre.

    False meldet den Stoerfall einer belegten Dateisperre; Lese- und
    Schreibfehler werfen. Beides merkt der Aufrufer vor, der Arbeiter holt es
    ausserhalb der HTTP-Antwort nach, auch ohne Langfuse. Ohne Sammlerlauf gibt
    es nichts einzusetzen: kein Fehler, der erste Lauf liest die Liste selbst.
    Jeder Quellenlauf setzt vor seinem Schreiben selbst den neuesten Preis ein.
    """
    with ExitStack() as stack:
        try:
            stack.enter_context(ce.lauf_sperre(ziel, 'realkosten.lock', warte_s=None if warten else SOFORT_SPERR_WARTEN_S))
        except BlockingIOError:
            return False
        h = realkosten_huelle(ziel)
        if h is None:
            return True
        daten = h['daten']
        ce.schema_pruefen('realkosten', daten)
        konten = daten.get('konten_orca')
        p = rq.preisteil(jetzt=jetzt, konten=konten, laden=rk.lade_preisliste_gesperrt)
        if not p['lesbar']:
            raise rk.QuelleNichtLesbar(p['hinweis'])
        rq.preisteil_einsetzen(daten, p, nachrechnen=True)
        ce.json_schreiben(Path(ziel) / 'assets/daten/realkosten.json', h)
        return True


class Nachzug:
    """Schritt 2: ein Arbeiter, ein boolescher Folgeruf, keine Lauf-Schlange."""
    def __init__(self, ziel, protokoll):
        self.ziel, self.protokoll = ziel, protokoll
        self.cv = threading.Condition()
        self.folge = self.aktiv = self.ende = self.preis_folge = False
        self.fehler = self.fehler_um = None
        self.thread = None
        self.angeschlossen = all(os.environ.get(n, '').strip() for n in lm.UMGEBUNG)

    def takt_belegt(self, jetzt):
        """Wahr nur, wenn der letzte Lauf der Quelle hoechstens einen Takt alt ist."""
        try:
            huelle = json.loads((Path(self.ziel) / 'assets/daten/realkosten.json').read_text(encoding='utf-8'))
            alter = jetzt - datetime.fromisoformat(huelle['versuch_um'])
        except (OSError, ValueError, KeyError, TypeError):
            return False  # Unbelegt: die Seite verspricht dann keine Zeit.
        return timedelta(0) <= alter <= timedelta(seconds=TAKT_S)

    def geglueckt_nach(self, zeitpunkt):
        """Wahr, wenn realkosten.json danach ein geglueckter Lauf geschrieben hat."""
        try:
            huelle = json.loads((Path(self.ziel) / 'assets/daten/realkosten.json').read_text(encoding='utf-8'))
            return huelle['zustand'] == 'ok' and datetime.fromisoformat(huelle['erzeugt_um']) > zeitpunkt
        except (OSError, ValueError, KeyError, TypeError):
            return False  # Unbelegt: die Stoerung bleibt gemeldet.

    def lage(self, jetzt=None):
        with self.cv:
            seit = self.fehler_um
        if seit is not None and self.geglueckt_nach(seit):
            with self.cv:
                if self.fehler_um == seit:  # Kein inzwischen neuer Fehler.
                    self.fehler = self.fehler_um = None
        jetzt = datetime.now(rk.ANZEIGE_ZONE) if jetzt is None else jetzt
        wann = f'in spätestens {TAKT_S // 60} Minuten' if self.takt_belegt(jetzt) else 'später'
        with self.cv:
            return dict(laeuft=self.aktiv or self.folge, fehler=self.fehler,
                meldung=('Die Übersicht konnte nicht nachrechnen.' if self.fehler else
                         'Die Übersicht rechnet gerade nach.' if self.aktiv or self.folge or self.preis_folge else
                         f'Was das Abo bringt rechnet {wann} nach.' if not self.angeschlossen else ''))

    def preis_eingesetzt(self):
        """Ohne Langfuse IST der geglueckte Sofort-Schritt die ganze Uebersicht.

        Mit Langfuse belegt erst ein geglueckter Quellenlauf das Ende (lage).
        """
        with self.cv:
            if not self.angeschlossen:
                self.fehler = self.fehler_um = None

    def vormerken(self):
        with self.cv:
            self.preis_folge = True

    def anstossen(self):
        with self.cv:
            if not self.angeschlossen and not self.preis_folge:
                return
            self.folge = True
            if self.thread is None:
                # daemon: nach abgelaufener Ende-Frist haelt er den Prozess nicht fest.
                self.thread = threading.Thread(target=self.lauf, name='abo-nachzug', daemon=True)
                self.thread.start()
            self.cv.notify_all()

    def lauf(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.folge or self.ende)
                if not self.folge:
                    return
                self.folge, self.aktiv, self.preis_folge = False, True, False
                self.fehler = self.fehler_um = None
            try:
                fehler = None
                if self.angeschlossen:
                    h = ce.sammeln_quelle('realkosten', [sys.executable, str(ce.ROOT / 'scripts/cockpit_quellen.py'), 'realkosten'], self.ziel,
                                          preis_laden=rk.lade_preisliste_gesperrt)
                    fehler = None if h['zustand'] == 'ok' else 'Nachrechnen fehlgeschlagen'
                else:
                    # Nur der Stoerfall-Nachzug ohne Langfuse braucht Schritt 1.
                    # Volle Laeufe fuehren Preise selbst vor dem Schreiben zusammen.
                    uebersicht_sofort(self.ziel, warten=True)
            except Exception:  # Grenze des Hintergrund-Auftrags: niemals Daten ins Log.
                fehler = 'Nachrechnen fehlgeschlagen'
            with self.cv:
                self.fehler, self.aktiv = fehler, False
                self.fehler_um = datetime.now(rk.ANZEIGE_ZONE) if fehler else None
                self.cv.notify_all()
            self.protokoll('nachzug_fehler' if fehler else 'nachzug_ok')

    def schliessen(self):
        with self.cv:
            self.ende = True
            self.cv.notify_all()
        if self.thread is not None:
            self.thread.join(NACHZUG_ENDE_S)
            if self.thread.is_alive():
                self.protokoll('nachzug_ende_unbestimmt')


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
              'Dieser Monat kommt erst noch. Bitte den Monat neu ansehen.',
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
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-KS-Merkmal, X-KS-Monat')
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

    def kopf_monat(self):
        """Gewuenschter Anzeigemonat oder None; falsche Form oder doppelt wirft."""
        werte = self.headers.get_all('X-KS-Monat')
        if werte is None:
            return None
        if len(werte) != 1 or not re.fullmatch(rk.MONAT_MUSTER, werte[0]):
            raise ValueError('Monat')
        return werte[0]

    def do_GET(self):
        if not self.tor():
            return self.fehler(403, 'herkunft', 'Diese Seite darf nicht zugreifen.')
        if self.path != '/stand':
            return self.fehler(404, 'pfad', 'Diese Adresse gibt es nicht.')
        try:
            monat = self.kopf_monat()
        except ValueError:
            return self.fehler(400, 'eingabe', 'Der gewünschte Monat ist nicht lesbar.')
        try:
            st = stand(self.server.ziel, self.server.nachzug, monat=monat)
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
            monat = self.kopf_monat()
        except ValueError:
            return self.fehler(400, 'eingabe', 'Nicht gespeichert. Der gewünschte Monat ist nicht lesbar.')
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
            soll = {'aktion', *felder.split()}
            if 'betrag' in soll and 'betrag_bestaetigt' in e:
                soll.add('betrag_bestaetigt')
            if set(e) != soll or not all(
                    isinstance(v, str) and ((e['aktion'] == 'erstpreis' and k == 'ab' and v == '')
                    or (0 < len(v) <= MAX_FELD_ZEICHEN and v.isprintable())) for k, v in e.items()):
                raise ValueError('Felder')
            for feld in ('bestaetigt', 'aufladbar'):
                if feld in e and e[feld] not in {'ja', 'nein'}:
                    raise ValueError('Ja/Nein')
            if e.get('betrag_bestaetigt', 'ja') != 'ja':
                raise ValueError('Ja')
        except (ValueError, TypeError, RecursionError, OSError):
            return self.fehler(400, 'eingabe', 'Nicht gespeichert. Die Eingabe ist nicht lesbar.')
        self.speichern(e, bau, monat)

    def speichern(self, e, bau, monat):
        try:
            zeitpunkt = rk._jetzt()
            jetzt = datetime.fromisoformat(zeitpunkt).astimezone(rk.ANZEIGE_ZONE)
            heute = jetzt.date()
            befehl = bau(e, heute)
        except Exception:  # Sicher VOR dem Schreibaufruf.
            return self.fehler(503, 'nicht_gespeichert', 'Nicht gespeichert. Die Eingabe konnte nicht vorbereitet werden.')
        frage, ruecknahme, bestaetigung, verworfen, abweisung_details = [], [], [], [], []
        hoch, direkt = [], []  # Rueckfrage zum Betrag; eigene, schon fertige Meldung.
        absagen = []  # Name des Abos, wenn der Befehl `ende` ein geplantes Abo absagt.
        def monat_kommt():
            # Erst die Form: ein unlesbarer Monat ist kein kommender, ihn weist `rk` ab.
            return (e['aktion'] == 'keine' and re.fullmatch(rk.MONAT_MUSTER, e['monat']) is not None
                    and e['monat'] > heute.strftime('%Y-%m'))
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
            if monat_kommt():
                raise rk.EingabeAbgewiesen('Dieser Monat kommt erst noch. Bitte den Monat neu ansehen.')
            if e['aktion'] == 'erstpreis':
                treffer = [a for a in d['abos'] if (a['anbieter'], a['bezeichnung'], a['ab']) ==
                           (e['anbieter'], e['name'], e['ab'] or None)]
                if len(treffer) != 1 or treffer[0]['betrag'] is not None:
                    raise rk.EingabeAbgewiesen('Der fehlende Preis wurde inzwischen geändert. Bitte die Seite neu verbinden.')
            if e['aktion'] == 'preis':
                befehl[-1] = wirksamer_tag(d['abos'], e, heute)
            if e['aktion'] == 'neu':
                ab = rk._datum(e['ab']).isoformat()
                if any((a['anbieter'], a['bezeichnung']) == (e['anbieter'], e['name'])
                       and (a['bis'] is None or a['bis'] >= ab) for a in d['abos']):
                    raise rk.EingabeAbgewiesen('Der Name ist in diesem Zeitraum schon belegt. Bitte einen anderen Namen wählen oder den Preis am vorhandenen Abo ändern.')
            if e['aktion'] == 'zuruecknehmen':
                if any(z['zeit'] == e['zeit'] for z in d['journal']):
                    ruecknahme.append(ruecknahme_satz(e['zeit'], heute, d['journal']))
            if e['aktion'] in ('ende', 'absagen'):
                bis = rk._datum(e['bis']).isoformat()
                beginne = [a['ab'] for a in d['abos']
                           if (a['anbieter'], a['bezeichnung']) == (e['anbieter'], e['name'])]
                if rk.absage(d['abos'], e['anbieter'], e['name'], bis, heute):
                    absagen.append(abo_name(e['anbieter'], e['name']))
                elif e['aktion'] == 'absagen':  # Veraltete Seite: nie ein laufendes Abo beenden.
                    direkt.append(True)
                    raise rk.EingabeAbgewiesen('Dieses Abo läuft inzwischen. Bitte neu ansehen.')
                elif beginne and all(b and b > bis for b in beginne):
                    direkt.append(True)
                    raise rk.EingabeAbgewiesen(f'Das Abo beginnt erst am {tag(min(beginne), heute)}. '
                                               'Ein Ende davor lässt sich nicht eintragen.')
            if e['aktion'] == 'aufladung':
                if rk._datum(e['datum']) > heute:
                    raise rk.EingabeAbgewiesen('Dieser Tag kommt erst noch.')
                if e['bestaetigt'] != 'ja' and dict(anbieter=e['anbieter'], datum=e['datum'], betrag=rk._eingabe_betrag(e['betrag'])) in d['aufladungen']:
                    frage.append(True)
                    raise rk.EingabeAbgewiesen('Diese Zahlung steht schon da. Noch einmal gezahlt?')
            if 'betrag' in e and 'betrag_bestaetigt' not in e and rk._eingabe_betrag(e['betrag']) > RUECKFRAGE_AB_EUR:
                hoch.append(True)
                direkt.append(True)
                raise rk.EingabeAbgewiesen(f"{euro(e['betrag'])} sind mehr als {rk._geld(RUECKFRAGE_AB_EUR)} €. Stimmt der Betrag?")
        try:
            # Nur der Schreibaufruf: kein Quellenlauf, keine Anzeige, keine Antwort.
            with self.server.eingabe_sperre:
                code, _, fehler = rk.ausfuehren(befehl, vorpruefung=vorher, zeitpunkt=zeitpunkt,
                    bestaetigung=bestaetigung, verworfene_abos=verworfen, abweisung_details=abweisung_details)
        except rk.NichtsGeschrieben:
            self.server.protokoll('schreiben_vorbereitung_fehler')
            return self.fehler(503, 'nicht_gespeichert', 'Nicht gespeichert. Die Eingabe konnte nicht vorbereitet werden.')
        except Exception:  # Abbruch WAEHREND Schreiben: dessen Ausgang ist unbekannt.
            self.server.protokoll('schreiben_unklar')
            return self.fehler(503, 'unklar', 'Unklar, ob gespeichert, bitte unter Letzte Eingaben nachsehen')
        if code:
            block = abweisung_details[0] if abweisung_details else None
            try:
                text = ' '.join(fehler) if direkt else alltag(' '.join(fehler), e, self.server.protokoll)
                if block is not None:
                    tag_der_eingabe = datetime.fromisoformat(block['zeit']).astimezone(rk.ANZEIGE_ZONE).date()
                    beschreibung = journal_satz(satz, 'eine ältere Eingabe', block['eingabe'], heute) + f' (Eingabe vom {tag_der_eingabe.day}. {MONATE[tag_der_eingabe.month - 1]} {tag_der_eingabe.year})'
                    text = ('Bitte zuerst die Rücknahme der früheren Eingabe aufheben; diese Eingabe braucht sie noch: '
                            if block['art'] == 'voraussetzung' else 'Bitte zuerst diese spätere Eingabe zurücknehmen: ') + beschreibung
            except Exception:  # Abgewiesen ist sicher nichts geschrieben: trotzdem antworten.
                self.server.protokoll('meldung_fehler')
                text = 'Die Eingabe konnte nicht übernommen werden.'
            rueckfrage = 'doppelt' if frage else 'hoch' if hoch else None
            return self.fehler(409 if rueckfrage else 422 if code == rk.ABWEISUNG else 503,
                rueckfrage or ('monat' if monat_kommt() else 'nicht_gespeichert'),
                ('' if rueckfrage else 'Nicht gespeichert. ') + text, blockierende_eingabe=block)
        gespeichert, st = None, None
        anzeigefehler = False
        try:
            # Bestaetigung stammt aus dem Schreib-Schloss, nicht aus einem evtl.
            # schon neueren Stand einer parallel beantworteten zweiten Eingabe.
            eingabe = bestaetigung[0]['eingabe']
            gespeichert = dict(zeit=bestaetigung[0]['zeit'],
                text=ruecknahme[0] if ruecknahme else 'Abgesagt: ' + absagen[0] if absagen
                else satz(eingabe, heute))
            if verworfen and not absagen:  # Die Absage nennt das Ganze schon.
                def geld(a):
                    return 'Preis offen' if a['betrag'] is None else rk._geld(a['betrag']) + ' €'
                # Genau ersetzt ist nur der Preis desselben Abos mit demselben Beginn.
                genau = [a for a in verworfen if eingabe[0] == 'preis' and
                         (a['anbieter'], a['bezeichnung'], a['ab']) == (eingabe[1], eingabe[2], eingabe[-1])]
                rest = [a for a in verworfen if a not in genau]
                if genau:
                    gespeichert['text'] += ' (vorher ' + ', '.join(map(geld, genau)) + ')'
                if rest:
                    gespeichert['text'] += '. Dabei weggefallen: ' + '; '.join(
                        abo_name(a['anbieter'], a['bezeichnung']) + ' ' + geld(a) +
                        (' ab ' + tag(a['ab'], heute) if a['ab'] else '') for a in rest)
        except Exception:  # Bestaetigt gespeichert, unabhaengige Schritte weiter versuchen.
            anzeigefehler = True
        try:
            if uebersicht_sofort(self.server.ziel, jetzt=jetzt):
                self.server.nachzug.preis_eingesetzt()
            else:
                self.server.nachzug.vormerken()
        except Exception:  # Echter Lese-/Schreibfehler: der Arbeiter holt nach.
            anzeigefehler = True
            self.server.nachzug.vormerken()
        try:
            self.server.nachzug.anstossen()
        except Exception:
            anzeigefehler = True
        try:
            st = stand(self.server.ziel, self.server.nachzug, jetzt=jetzt, monat=monat)
            # Der Stand darf neuer als die eigene Bestaetigung sein.
        except Exception:
            anzeigefehler = True
        if anzeigefehler:
            self.server.protokoll('gespeichert_anzeigefehler')
            return self.antworte(200, dict(art='anzeige', meldung='Gespeichert, aber die Anzeige ließ sich nicht erneuern', gespeichert=gespeichert, stand=st))
        meldung = ruecknahme[0] if ruecknahme else 'Gespeichert'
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
