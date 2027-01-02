"""W3 11.15.7: Bereich-1-Projektion, netzfrei an den Prozessgrenzen."""
import hashlib
import json
import os
import re
from collections import Counter
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import cockpit_erzeuger as ce
import cockpit_quellen as cq
import pytest
import test_cockpit_seite as seite
import yaml
from bs4 import BeautifulSoup
from test_cockpit_pruefen import pruefer as _pruefer_fixture  # noqa: F401 -- gemeinsame Fixture

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echte Glance-Vorlagen und berechnetes Browser-CSS; Attrappen fangen Rendering- und Kaskadenfehler nicht.',
    zustaendig='Ticket #2818 / SYS-COCKPIT-01 W3-E22',
)
ROOT = Path(__file__).resolve().parents[1]
B1_IDS = ['w_kpi', 'h_kpi', 'wv_kpi', 'hp_kpi', 'w_tab', 'hg_tab', 'hz_halt', 'hz_alter', 'hz_prot', 'wv_tab', 'wv_art']

# Goldens: git show 3b810d70e7~1:tools/cockpit/{glance.yml,assets/cockpit.css}.
# Absichtlich wörtlich, nicht aus dem aktuellen Produkt abgeleitet.
DETAIL_KEYS = ['felder', 'zusatz', 'details', 'reihe', 'art', 'gruppe', 'gruppentitel', 'breiten', 'textfeld', 'alle']
DETAIL_GOLDEN = json.loads(r'''
{"wv_kpi":{"felder":[{"pfad":"daten.faellig","titel":"F\u00e4llig"},{"pfad":"daten.laengste_ueberfaelligkeit_tage","titel":"L\u00e4ngste \u00dcberf\u00e4lligkeit in Tagen"},{"pfad":"daten.stichtag","titel":"Stichtag"},{"pfad":"daten.gesamt","titel":"Park-Eintr\u00e4ge gesamt"},{"pfad":"daten.messweg_fehlt","titel":"Messweg fehlt"}],"zusatz":[],"reihe":"","art":"zahl","breiten":[],"alle":true},"w_kpi":{"felder":[{"pfad":"daten.anzahl","titel":"Wartende"},{"pfad":"daten.aelteste_tage","titel":"\u00c4lteste in Tagen"}],"zusatz":[],"reihe":"","art":"zahl","breiten":[],"alle":true},"h_kpi":{"felder":[{"pfad":"daten.handgriffe.#","titel":"Handgriffe"}],"zusatz":[],"reihe":"daten.handgriffe","art":"zahl","breiten":[],"alle":true},"hp_kpi":{"felder":[{"pfad":"daten.protokolle.#","titel":"Offene Protokolle"}],"zusatz":[],"reihe":"","art":"zahl","breiten":[],"alle":true},"hz_prot":{"felder":[{"pfad":"nr","titel":"Ticket"},{"pfad":"halt","titel":"Halt"},{"pfad":"stellung","titel":"Stellung"},{"pfad":"alter_tage","titel":"Alter in Tagen"},{"pfad":"frage","titel":"Frage"},{"pfad":"wahl","titel":"Vorl\u00e4ufige Wahl"},{"pfad":"rueckholweg","titel":"R\u00fcckholweg"}],"zusatz":[],"reihe":"daten.protokolle","art":"tabelle","breiten":["9ch","9ch","10ch","7ch","55%","9ch","9ch"],"textfeld":"frage","alle":true},"hg_tab":{"felder":[{"pfad":"nr","titel":"Ticket"},{"pfad":"text","titel":"Handgriff"},{"pfad":"warum_nur_hans","titel":"Warum nur Hans"},{"pfad":"alter_tage","titel":"Tage"}],"zusatz":[],"details":[{"pfad":"befehl","titel":"Befehl (nur Text","kein Ausf\u00fchren)":null}],"reihe":"daten.handgriffe","art":"tabelle","breiten":["9ch","55%","9ch","7ch"],"textfeld":"text","alle":true},"hz_halt":{"felder":[],"zusatz":[],"reihe":"daten.protokolle","art":"gruppen","gruppe":"halt","gruppentitel":"Halt","breiten":[],"alle":true},"hz_alter":{"felder":[],"zusatz":[],"reihe":"[daten.protokolle,daten.handgriffe]|@flatten","art":"gruppen","gruppe":"alter_tage","gruppentitel":"Alter in Tagen","breiten":[],"alle":true},"w_tab":{"felder":[{"pfad":"nr","titel":"Ticket"},{"pfad":"titel","titel":"Titel"},{"pfad":"frage","titel":"Frage"},{"pfad":"stand_notiz","titel":"Stand"},{"pfad":"marken","titel":"Marken","typ":"liste"},{"pfad":"alter_tage","titel":"Tage seit \u00c4nderung"}],"zusatz":[],"reihe":"daten.eintraege","art":"tabelle","breiten":["9ch","55%","7ch","9ch","10ch","7ch"],"textfeld":"titel","alle":true},"wv_tab":{"felder":[{"pfad":"id","titel":"Kennung"},{"pfad":"review","titel":"Review"},{"pfad":"tage_ueber","titel":"Tage \u00fcberf\u00e4llig"},{"pfad":"datei","titel":"Datei"},{"pfad":"zeile","titel":"Zeile"},{"pfad":"ausloeser","titel":"Ausl\u00f6ser"}],"zusatz":[{"pfad":"daten.gesamt","titel":"Eintr\u00e4ge gesamt"},{"pfad":"daten.parks_nach_quelle","titel":"Herkunft aller Eintr\u00e4ge","typ":"objekt"},{"pfad":"daten.quellen_gelesen","titel":"Quellen gelesen"}],"details":[{"pfad":"quelle","titel":"Quelle"}],"reihe":"daten.eintraege","art":"tabelle","breiten":["9ch","7ch","7ch","9ch","3ch","55%"],"textfeld":"ausloeser","alle":true},"wv_art":{"felder":[{"pfad":"daten.nach_quelle.bauplan","titel":"Bauplan"},{"pfad":"daten.nach_quelle.ticket","titel":"Ticket"},{"pfad":"daten.nach_quelle.register","titel":"Register"},{"pfad":"daten.messweg_fehlt","titel":"Messweg fehlt"}],"zusatz":[{"pfad":"daten.nach_art","titel":"Arten aller Befunde (review f\u00e4llig / Messweg fehlt / Review fehlt / Review unlesbar / Ausl\u00f6ser fehlt / Messweg unlesbar / Messweg ungemessen)","typ":"objekt"},{"pfad":"daten.gesamt","titel":"Park-Eintr\u00e4ge gesamt"}],"reihe":"","art":"werte","breiten":[],"alle":true}}
''')
# W14 E4: Kennzahlseiten lesen dieselben vollständigen daten.eintraege wie die Listen.
# Nur der zuvor leere Reihenpfad ändert sich; übrige Options-Goldwerte bleiben fest.
# W14 E5: hp_kpi liest dieselben vollständigen Protokolle wie hz_prot.
for _kennung in ('w_kpi', 'wv_kpi', 'hp_kpi'):
    DETAIL_GOLDEN[_kennung]['reihe'] = 'daten.protokolle' if _kennung == 'hp_kpi' else 'daten.eintraege'

# W14 E2b: Detail-Panels mit b1_daten() nach beauftragtem Kopf-/Listenumbau.
# Nur Rahmenattribute neutralisiert; Inhalt bleibt vollständig. S9 prüft zusätzlich
# alle Quellfelder und den neuen Stand-Ort. Startseiten-Goldwerte unverändert.
DETAIL_HTML_GOLDEN = {
    # E4: nur vier beauftragte Detail-Panels auf native Listen umgestellt;
    # S9 vergleicht zuvor unverändert sämtliche Quellfelder und ihre Multimenge.
    # Unabhängiger Vorher-/Nachher-Beleg: test_e4_kein_feld_fehlt_gegenueber_vorher.
    # E4 Review 2fb4ec16057a: fehlende Zeile zeigt wieder den Lückenhinweis.
    # Nur wv_kpi/wv_tab-Detailgoldwerte; Quellmultimenge und Startseite unverändert.
    # W15 Runde 5 q: wv_kpi nur acht data-kurz-Attribute entfernt; DOM sonst gleich (tests_e4_e5.md).
    'wv_kpi': 'f9142457518c4b5c06e837ca610617b8a87022f5d330c111dd770a20e82e199b',
    # W14 E9: Kurzfassung/Marke und Original-Tooltip; S9 prüft zusätzlich zur vollen Quellmultimenge beide Kurzfelder.
    # Unabhängiger Beleg: test_e9_wartende_zeigen_kurzfassung; Startseiten-Goldwerte bleiben unverändert.
    'w_kpi': '4f0002b6615b5eaa6288bc0cf5b1ec469601890b539e52a093087e6a0e35d953',
    # E2d: unbekanntes Alter hat data-alter="" statt Rang 0; nur die zwei Handgriffe-Detailgoldwerte.
    # E2g: HTML vor/nach 4c9178295b sonst zeichengleich; nur a.dl-original
    # mit target="_blank" rel="noopener" (Nachweis: bericht_e2b.md, E2g).
    # W14 E3: echter Vorher-/Nachher-DOM (_runtime/w14/e3_dom_probe.txt):
    # h_kpi/hg_tab nur Titel-Ersatzhinweis + Template-Leerraum; hp_kpi zeigt
    # zusätzlich die drei neuen nullable-Rohfelder. Alle alten Felder bleiben geprüft.
    # E3c: data-titel-fehlt="true" kennzeichnet nur den Ersatzhinweis für die Suche.
    # Nur die zwei Detail-HTML-Goldwerte ändern sich; Quellfeld-/Multimengenprüfung bleibt unverändert.
    # E3b: Optionsmetadaten an select/output und escaped Such-/Sortierwerte in
    # leeren hidden-Spans ändern nur das Listen-Markup. Unabhängiger Vorher-/Nachher-
    # Vergleich: test_handgriffe_seiten_bleiben_nach_umbau_gleich grün; S9 behält
    # den vollständigen Quellfeld-/Multimengenvergleich, Startseiten-Goldwerte unverändert.
    'h_kpi': '096c8f6e890e90d320fc7936eaf9d870768fe8af4b7be09ee7980e509d7ac535',
    # W14 E5: nur die zwei beauftragten Protokoll-Panels; S9 prüft vorher
    # alle Quellwerte samt Links. Unabhängig: E5-Vorher-/Nachher-Vertragstest.
    # E5 Audit: Gruppenkopf zählt Protokolle; Ticket im Fuß genau einmal als Link.
    # Nur diese beiden Detail-Goldwerte; S9 prüft alle Quellfelder plus Kurztext/Marke.
    'hp_kpi': 'c79ec4ebb69a2191d19d214c2d073e370a3a542599b980d33077c040b7871bfa',
    # E13: nur Paneltitel „Halte-Protokolle“; voller Quellvergleich unten und E13-Vorhervergleich bleiben.
    'hz_prot': '5efad9c156a7414594accc7d5a32510289e9e6ac7412d3bae7207e8fab0fad0b',
    'hg_tab': '5497038a3ca740990f4938f6617ec8803958ef5f88324139746241c0d3f5aefe',
    # W14 E10: nur die drei Zähl-Detailpanels nach unabhängigem Quellmultimengen-
    # und Vorher/Nachher-Vertragstest neu; sämtliche Startseiten-Goldwerte bleiben gleich.
    'hz_halt': '878e9c5728111f0de0fdc9767e4304138d77b0e52cc6ea79947faf564b45c8f6',
    'hz_alter': '90c18f7d95022cad398ba5055b40dd557edd90a1f3d54f53276cd5f4390f963c',
    # W14 E9: wie w_kpi nur der beauftragte Kurzfassungs-Umbau; Volltext und neue Kurzzeile separat geprüft.
    # E13: nur Paneltitel „Wartende Tickets“; Inhalt weiterhin vollständig geprüft.
    'w_tab': '4f0002b6615b5eaa6288bc0cf5b1ec469601890b539e52a093087e6a0e35d953',
    # W15 Runde 5 q: wv_tab nur acht data-kurz-Attribute entfernt; DOM sonst gleich (tests_e4_e5.md).
    # E13: nur Paneltitel „Wiedervorlagen“; keine Zeile oder Feldprüfung entfällt.
    'wv_tab': 'f3c758a8f208b57f3eb3414967371d98c9e2e9a3f31b149281bb662a736629e8',
    'wv_art': 'a4398629790bbfe4973f4d9a94eef28eadfb384b62676ff8c16d8ec8e788d7d9',
}
# W14 E13: nur die vier entfallenen Detailseiten aus den Goldens entfernen;
# sämtliche sieben bleibenden Seiten behalten ihre vollständigen Goldwerte.
E13_ZIELE = {'w_kpi': 'w_tab', 'h_kpi': 'hg_tab', 'wv_kpi': 'wv_tab', 'hp_kpi': 'hz_prot'}
for _kennung in E13_ZIELE:
    DETAIL_GOLDEN.pop(_kennung)
    DETAIL_HTML_GOLDEN.pop(_kennung)

BALKEN_GOLDEN = '''.verteilung{display:flex;flex-direction:column;gap:8px;min-width:0}
.balken{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr) minmax(30px,auto);align-items:center;gap:10px;font-size:11.5px}
.balken-label{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--muted)}
.spur{display:block;height:12px;background:var(--track);border-radius:3px;overflow:hidden}
.fuellung{display:block;height:100%;background:var(--info);border-radius:3px}
.balken:nth-child(2) .fuellung{background:#29b6a7}.balken:nth-child(3) .fuellung{background:var(--warn)}.balken:nth-child(4) .fuellung{background:#a78bfa}.balken:nth-child(5) .fuellung{background:#ec6aa7}'''
CSS_KOLLISION_GOLDEN = [
    'pre,.mono{font-family:"Cascadia Mono",Consolas,monospace;font-size:11.5px;white-space:pre-wrap;overflow-wrap:anywhere}',
    '.ks-kompakt .karte-meta .tk,.ks-kompakt .karte-meta.mono{font-size:11px}',
    'svg text.c2{font-size:9px;fill:var(--muted);font-family:inherit}',
]

ZEIT = '2026-12-17T12:00:00+00:00'


def hand(nr, alter, offen=True):
    return {'nr': nr, 'url': f'https://example.test/{nr}', 'text': f'Handgriff {nr}',
            'warum_nur_hans': 'Konto', 'befehl': 'x', 'alter_tage': alter, 'ticket_offen': offen,
            # W14 E3: Fixture erfüllt den additiven nullable-Zeilenvertrag.
            'ticket_titel': None, 'kurz_text': None, 'kurz_aktuell': None}


def prot(nr, alter, offen=True, halt='h5', stellung='aus'):
    return {'nr': nr, 'url': f'https://example.test/{nr}', 'halt': halt, 'stellung': stellung,
            'frage': 'Frage', 'wahl': 'Wahl', 'rueckholweg': 'Zurück',
            'alter_tage': alter, 'ticket_offen': offen,
            # W14 E3: ebenso Protokolle; keine bestehende Feldprüfung entfällt.
            'ticket_titel': None, 'kurz_text': None, 'kurz_aktuell': None}


def daten(hg=(), pr=()):
    d = {'handgriffe': list(hg), 'protokolle': list(pr), 'nicht_lesbar': [],
         'ticketzustand_fehler': None, 'offen_gesamt': len(hg) + len(pr)}
    cq.halte_auswahl(d)
    return d


def rohtext():
    return ('Offen in der Abhak-Ansicht: 2\n'
            '- #1 · Handgriff: H · Befehl: `x` · Warum nur Hans: Konto · 3 Tage alt · [Link](https://example.test/1)\n'
            '- #2 · Halt h5 · Stellung semi · Alter unbekannt · Frage: F · Wahl: W · Rückholweg: R · [Link](https://example.test/2)')


def test_T_LB_01():
    # Bestand: test_offen_nach_ticketzustand; neu: getrennte Listen + Gleichstand.
    # Fängt Projektion/Sortierung, fängt nicht Browser oder echte Ticket-Frische.
    hg = [hand(90, 100, False), hand(8, None), hand(7, 1, None), hand(6, 2),
          hand(5, 3), hand(4, 4), hand(3, 5), hand(2, 5), hand(1, 5)]
    pr = [prot(90, 0, False), prot(8, None), prot(7, 5, None), prot(6, 4),
          prot(5, 3), prot(4, 2), prot(3, 1), prot(2, 1), prot(1, 1)]
    vorher = deepcopy((hg, pr))
    d = daten(hg, pr)
    assert (hg, pr) == vorher  # Rohlisten bleiben unverändert (Detail-Vertrag).
    assert d['offen_tickets'] == {'handgriffe': 7, 'protokolle': 7}
    assert d['geschlossen_tickets'] == {'handgriffe': 1, 'protokolle': 1}
    for key, nummern in [('handgriffe', [1, 2, 3, 4, 5]), ('protokolle', [1, 2, 3, 4, 5])]:
        s = d['sicht'][key]
        assert (s['unbekannt'], s['anzeige']) == (1, 8)
        assert [r['nr'] for r in s['kurz']] == nummern
        assert all(r['ticket_offen'] is not False for r in s['kurz'])
    klein = daten([hand(2, None), hand(1, 0, None)], [prot(2, None), prot(1, 0)])
    for key in ('handgriffe', 'protokolle'):
        assert [r['nr'] for r in klein['sicht'][key]['kurz']] == [1, 2]
    assert daten()['sicht']['handgriffe']['kurz'] == []


def test_T_LB_02(monkeypatch):
    # Bestand: test_halte_unbekanntes_alter_und_formaenderung; neu: gh-Fehlerfälle.
    # Fängt ehrliche unbekannte Zahlen, fängt nicht echten gh-Ausfall oder Takt.
    for antwort in (OSError('Ausfall'), json.dumps([{}] * 500), '{',
                    json.dumps([{'number': 1, 'state': 'BROKEN'}]),
                    json.dumps([{'number': 1, 'state': 'OPEN'}])):
        def aufruf(args, antwort=antwort):
            if args[0] != 'gh':
                return rohtext()
            if isinstance(antwort, Exception):
                raise antwort
            return antwort
        monkeypatch.setattr(cq, 'aufruf', aufruf)
        d = cq.halte()
        fehler = antwort != json.dumps([{'number': 1, 'state': 'OPEN'}])
        assert bool(d['ticketzustand_fehler']) is fehler
        assert d['sicht']['handgriffe']['unbekannt'] == int(fehler)
        assert d['sicht']['protokolle']['unbekannt'] == 1
        assert d['sicht']['handgriffe']['anzeige'] == 1
        assert d['sicht']['protokolle']['anzeige'] == 1
        assert d['offen_gesamt'] == 2
        assert d['handgriffe'][0]['ticket_offen'] is (None if fehler else True)
        assert d['protokolle'][0]['ticket_offen'] is None


def test_T_LB_03():
    # Bestand: test_offen_protokolle_prioritaet_und_zaehlung; neu: Halt-Verteilung.
    # Fängt verschwundene Arten und falsche Wörter, fängt nicht Balken-Darstellung.
    paare = {'h4': 'Regel-Änderung', 'h5': 'Einwand von Gewicht', 'h7': 'Kontext-Schwelle',
             'start': 'Ticket-Start', 'beispiele': 'Beispiel-Abnahme',
             'abschluss': 'Ticket schließen', 'sonstig': 'übriger Halt'}
    pr = [prot(i, 1, None, h, 'semi') for i, h in enumerate(paare)]
    pr += [prot(20, 1, True, 'h5'), prot(21, 1, True, 'neu', 'an'),
           prot(22, 1, False, 'geschlossen')]
    d = daten([hand(30, 2)], pr)
    zeilen = d['sicht']['halt_zeilen']
    assert [(r['halt'], r['anzahl']) for r in zeilen] == [
        ('h5', 2), *[(h, 1) for h in sorted([*paare.keys() - {'h5'}, 'neu'])]]
    tipps = {
        'h4': 'Halt (4): Änderung am Kern oder an Regeln, Skills und Hooks',
        'h5': 'Halt (5): gebundener Prüfer-Einwand von Gewicht',
        'h7': 'Halt (7): Kontext-Halte-Schwelle erreicht', 'start': 'Ticket-Start-Halt',
        'beispiele': 'Abnahme der Beispiele eines Bauplans',
        'abschluss': 'Halt (8): Schließen und Löschen eines Tickets',
        'sonstig': 'sonstig: fängt alle Halte ohne eigene Zeile'}
    for r in zeilen:
        assert r['wort'] == paare.get(r['halt'], r['halt'])
        assert r['tipp'] == tipps.get(r['halt'], r['halt'])
    assert sum(r['anzahl'] for r in zeilen) == d['sicht']['protokolle']['anzeige'] == 9
    kurz = d['sicht']['protokolle']['kurz']
    assert all(r['halt_wort'] == paare[r['halt']] and r['halt_tipp'] == tipps[r['halt']]
               and r['stellung_wort'] == 'vorläufig vom Set' for r in kurz)
    roh = daten(pr=[prot(1, 0, halt='neu', stellung='an')])['sicht']['protokolle']['kurz'][0]
    assert (roh['halt_wort'], roh['halt_tipp'], roh['stellung_wort']) == ('neu', 'neu', 'an')
    assert daten(pr=[prot(1, 0)])['sicht']['protokolle']['kurz'][0]['stellung_wort'] == 'vom Set'


def test_T_LB_04():
    # Bestand: test_halte_unbekanntes_alter_und_formaenderung; neu: sämtliche Grenzen.
    # Fängt Randfehler/None/Maximum, fängt nicht Alters-Balken oder echte Uhr.
    alter = [0, 1, 2, 3, 4, 7, 8, 14, 15, 21, 22, 40, None]
    d = daten([hand(i, a) for i, a in enumerate(alter)],
              [prot(50, 0, None), prot(51, 99, False)])['sicht']
    assert [(r['name'], r['von'], r['bis'], r['anzahl']) for r in d['alter_stufen']] == [
        ('heute', 0, 0, 2), ('1 Tag', 1, 1, 1), ('2–3 Tage', 2, 3, 2),
        ('4–7 Tage', 4, 7, 2), ('8–14 Tage', 8, 14, 2), ('15–21 Tage', 15, 21, 2),
        ('22 Tage und älter', 22, None, 2)]
    assert d['zeilen'] == {'anzeige': 14, 'alter_unbekannt': 1, 'aelteste_tage': 40}
    assert sum(r['anzahl'] for r in d['alter_stufen']) + d['zeilen']['alter_unbekannt'] == 14
    for leer in (daten(), daten([hand(1, None)]), daten([hand(1, 99, False)])):
        assert leer['sicht']['zeilen']['aelteste_tage'] is None
        assert sum(r['anzahl'] for r in leer['sicht']['alter_stufen']) == 0


def test_T_LB_05():
    # Bestand: test_ticket_offen_nullable_schema; neu: semantische Widersprüche.
    # Fängt ungültige Projektion, fängt nicht Anzeige oder echte Sammler-Prozesse.
    d = daten([hand(1, 4), hand(2, 3, None), hand(3, None)], [prot(1, 2), prot(2, 1)])
    ce.schema_pruefen('halte', d)
    ce.schema_pruefen('halte', cq.halte_parse(rohtext()))
    for fall in ('anzeige', 'geschlossen', 'halt_summe', 'stufen', 'unbekannt',
                 'sortierung', 'zu_lang', 'stufenfolge', 'altersumme', 'zeilensumme', 'zaehler'):
        m = deepcopy(d)
        s = m['sicht']
        if fall == 'anzeige': s['handgriffe']['anzeige'] += 1
        elif fall == 'geschlossen': s['handgriffe']['kurz'][0]['ticket_offen'] = False
        elif fall == 'halt_summe': s['halt_zeilen'][0]['anzahl'] += 1
        elif fall == 'stufen': s['alter_stufen'].pop()
        elif fall == 'unbekannt': s['handgriffe']['unbekannt'] += 1
        elif fall == 'sortierung': s['handgriffe']['kurz'].reverse()
        elif fall == 'zu_lang': s['handgriffe']['kurz'] *= 2
        elif fall == 'stufenfolge': s['alter_stufen'].reverse()
        elif fall == 'altersumme': s['alter_stufen'][0]['anzahl'] += 1
        elif fall == 'zeilensumme': s['zeilen']['anzeige'] += 1
        else: m['geschlossen_tickets']['handgriffe'] += 1
        with pytest.raises(ValueError, match='halte'):
            ce.schema_pruefen('halte', m)


def test_T_LB_06(tmp_path, monkeypatch):
    # Bestand: test_T_MH_32_a3; neu: echter halte-Hüllenwechsel und Nachbarquellen.
    # Fängt Zwei-Lauf-Vertrag, fängt nicht echten Takt/Browser/Live-Quellprozess.
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    gut = daten([hand(1, 2)], [prot(2, 1)])
    alt = deepcopy(gut)
    alt.pop('sicht', None)
    ziel = tmp_path / 'ausgabe'
    pfad = ziel / 'assets/daten/halte.json'
    ce.json_schreiben(pfad, {'schema': 1, 'quelle': 'halte', 'erzeugt_um': ZEIT,
        'versuch_um': ZEIT, 'zustand': 'ok', 'dauer_s': 0, 'fehler': None, 'daten': alt})
    nachbarn = {
        'wartende': {'anzahl': 0, 'aelteste_tage': None, 'eintraege': []},
        'wiedervorlagen': {'stichtag': '2026-12-17', 'faellig': 0, 'gesamt': 0,
            'laengste_ueberfaelligkeit_tage': None, 'nach_quelle': {'bauplan': 0, 'ticket': 0, 'register': 0},
            'messweg_fehlt': 0, 'parks_nach_quelle': {}, 'quellen_gelesen': 0, 'nach_art': {}, 'eintraege': []}}
    aufrufe = []
    def prozess(args, **kw):
        aufrufe.append(args[-1])
        kw['stdout'].write(json.dumps(gut if args[-1] == 'halte' else nachbarn[args[-1]]).encode())
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    for quelle in nachbarn:
        ce.sammeln_quelle(quelle, ['attrappe', quelle], ziel, uhr=lambda: ZEIT)
    vorher = {q: (ziel / f'assets/daten/{q}.json').read_bytes() for q in nachbarn}
    aufrufe.clear()
    ce.sammeln_quelle('halte', ['attrappe', 'halte'], ziel, uhr=lambda: ZEIT)
    h = json.loads(pfad.read_text(encoding='utf-8'))
    assert h['zustand'] == 'ausgefallen' and h['daten'] is None
    assert h['fehler']['art'] == 'ungueltig' and 'Alte Hülle nicht lesbar' in h['fehler']['text']
    assert aufrufe == []
    ce.sammeln_quelle('halte', ['attrappe', 'halte'], ziel, uhr=lambda: ZEIT)
    h = json.loads(pfad.read_text(encoding='utf-8'))
    assert h['zustand'] == 'ok' and h['daten']['sicht'] == gut['sicht']
    assert aufrufe == ['halte']
    for q in nachbarn:
        p = ziel / f'assets/daten/{q}.json'
        assert p.read_bytes() == vorher[q]
        assert json.loads(p.read_text(encoding='utf-8'))['zustand'] == 'ok'


def test_T_LB_09(monkeypatch, tmp_path):
    # E16: Papier-Ort explizit, kein Lesen des Hauptordners.
    for rel in ('docs/vorhaben', 'docs/worker'):
        (tmp_path / rel).mkdir(parents=True)
    monkeypatch.setenv('KS_PAPIER_ROOT', str(tmp_path))
    # Bestand: test_wartende_naeherung; neu: Aufrufzahl aller drei Bereich-1-Quellen.
    # Fängt zusätzliche Abrufe, fängt nicht echte Netzlast oder API-Verbrauch.
    aufrufe = []
    def aufruf(args):
        aufrufe.append(args)
        if args[0] == 'gh':
            return '[]'
        if Path(args[1]).name == 'halte_tafel.py':
            return rohtext()
        if Path(args[1]).name == 'wartet_liste.py':
            return '[]'
        assert Path(args[1]).name == 'park_wiedervorlage.py'
        return json.dumps({'stichtag': '2026-12-17', 'quellen': [], 'parks': [], 'eintraege': []})
    monkeypatch.setattr(cq, 'aufruf', aufruf)
    cq.halte()
    assert len(aufrufe) == 2
    assert Path(aufrufe[0][1]).name == 'halte_tafel.py' and aufrufe[0][-1] == 'offen'
    # E3 liefert Ticket-Titel aus demselben Abruf; weiterhin genau zwei Aufrufe.
    assert aufrufe[1] == ['gh', 'issue', 'list', '--label', 'halte-offen', '--state', 'all',
                          '--limit', '500', '--json', 'number,state,title']
    aufrufe.clear()
    cq.wartende()
    assert len(aufrufe) == 2 and aufrufe[1][0:3] == ['gh', 'issue', 'list']
    aufrufe.clear()
    cq.wiedervorlagen()
    assert len(aufrufe) == 1
    assert aufrufe[0][2:] == ['--json', '--alle', '--root', str(tmp_path), '--github']


def _kpi_bindungen():
    """11.15.7: Startseiten-KPI liest die Anzeige statt aller Rohzeilen.

    Nächster: test_feldvertrag_je_kennung prüft die unveränderten Detail-Felder,
    nicht die additive Startseiten-Bindung. Browser/Wortlaut bleiben hier offen.
    """
    vorlage = Path(__file__).resolve().parents[1] / 'tools/cockpit/glance.yml'
    config = yaml.safe_load(vorlage.read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
    widgets = {w['options']['teil']: w['options']
               for w in config['pages'][0]['columns'][0]['widgets']}
    for kennung, pfad in [('w_kpi', 'daten.anzahl'),
                          ('h_kpi', 'daten.sicht.handgriffe.anzeige'),
                          ('wv_kpi', 'daten.faellig'),
                          ('hp_kpi', 'daten.sicht.protokolle.anzeige')]:
        assert widgets[kennung].get('kpi', {}).get('zahl') == pfad


def b1_daten():
    """Drei offen, zwei geschlossen, eins unbekannt; identifizierbare Volltexte."""
    d = seite.probedaten()
    zustaende = [(1, 0, True), (2, 1, True), (3, 27, True),
                (90, 90, False), (91, 91, False), (4, None, None)]
    d['halte'] = daten([hand(*z) for z in zustaende],
                       [prot(*z, halt=h) for z, h in zip(zustaende,
                        ['sonstig', 'h5', 'h4', 'h7', 'start', 'beispiele'], strict=True)])
    d['halte']['handgriffe'][0]['text'] = 'Handgriff **vollständig** `prüfen` ' * 35
    d['halte']['handgriffe'][0]['warum_nur_hans'] = 'Nur Du hast das Konto ' * 30
    d['halte']['protokolle'][0]['frage'] = 'Frage **vollständig** `prüfen` ' * 35
    cq.halte_auswahl(d['halte'])
    w = d['wartende']
    w.update(anzahl=8, aelteste_tage=40)
    w['eintraege'] = [dict(w['eintraege'][0], nr=100+i, alter_tage=40-i,
        titel=f'Titel {i}', frage='Frage **vollständig** `prüfen` ' * 35,
        stand_notiz='Langer belegter Quelltext', marken=['wartet-auf-hans', 'grund:ziel'])
        for i in range(8)]
    wv = d['wiedervorlagen']
    wv.update(faellig=8, gesamt=19, laengste_ueberfaelligkeit_tage=46,
        nach_quelle={'bauplan': 6, 'ticket': 1, 'register': 1},
        nach_art={'review_faellig': 8, 'review_fehlt': 2, 'ausloeser_fehlt': 1,
                 'review_unlesbar': 0, 'messweg_fehlt': 0,
                 'messweg_unlesbar': 0, 'messweg_ungemessen': 0})
    wv['eintraege'] = [dict(wv['eintraege'][0], id=f'Park {i}', review='2026-11-01',
        tage_ueber=46-i, datei='docs/park/Beleg.md', zeile=17+i,
        ausloeser='⏸ Auslöser: Ein echter Auslöser' if i else '') for i in range(8)]
    for q in ('halte', 'wartende', 'wiedervorlagen'):
        cq.diagramm_anteile(q, d[q])
        ce.schema_pruefen(q, d[q])
    return d


@pytest.fixture(scope='module')
def b1_instanz(tmp_path_factory):
    # V2: genau ein echter Glance-Prozess für die neuen Seiten-Verträge.
    with seite.glance_starten(tmp_path_factory.mktemp('cockpit-b1'), True) as instanz:
        yield instanz


@pytest.fixture
def b1(b1_instanz, tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    def kein_netz(*args, **kwargs):
        pytest.fail('Die Seitenprobe darf keinen echten Quell-/gh-Aufruf starten')
    monkeypatch.setattr(cq, 'aufruf', kein_netz)
    url, ziel = b1_instanz
    def laden(d=None, *, alter=0, ausgefallen=False):
        d = deepcopy(d if d is not None else b1_daten())
        zeit = (datetime.now(UTC) - timedelta(minutes=alter)).isoformat()
        for q, obj in d.items():
            h = {'schema': 1, 'quelle': q, 'erzeugt_um': zeit, 'versuch_um': zeit,
                 'zustand': 'ausgefallen' if ausgefallen and q == 'halte' else 'ok',
                 'dauer_s': 0.1, 'fehler': None, 'daten': obj}
            if h['zustand'] == 'ausgefallen':
                h['fehler'] = {'art': 'aufruf', 'text': 'Probe-Ausfall', 'seit': zeit}
            ce.json_schreiben(ziel / f'assets/daten/{q}.json', h)
        # H2: Zustand lesen, keine Synchronisations-Schlafzeit. Kein Produktlimit.
        def aktuell():
            html = seite.http(url + '/api/pages/uebersicht/content/')
            dom = BeautifulSoup(html, 'html.parser')
            ns = [dom.select_one('#p-' + ident) for ident in B1_IDS]
            return html if all(n and n.get('data-erzeugt') == zeit for n in ns) else None
        html = seite.warte_auf(aktuell, 'B1-Hüllen noch nicht übernommen')
        return SimpleNamespace(d=d, zeit=zeit, html=html, dom=BeautifulSoup(html, 'html.parser'),
                               url=url, ziel=ziel)
    return laden


@pytest.fixture
def b1_browser():
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: B1 berechnetes CSS und 1600px-Raster brauchen KS_COCKPIT_BROWSER; HTTP-Verträge laufen ohne Browser')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = b.new_page(viewport={'width': 1600, 'height': 3400})
            page.set_default_timeout(seite.BUDGET * 1000)
            yield page
        finally:
            b.close()


def browser_laden(page, probe):
    # Netzfrei: auch ein versehentlich extern eingebautes Asset wird abgewiesen.
    page.route('**/*', lambda route: route.continue_() if
               route.request.url.startswith(probe.url + '/') else route.abort())
    page.goto(probe.url + '/uebersicht')
    # Erst den auch im Altstand vorhandenen Rahmen abwarten: ohne B1-Markup
    # sofort fachlich rot statt je Browser-Test das volle BUDGET zu verbrauchen.
    page.wait_for_selector('#p-wv_art', state='attached')
    assert page.locator('#g1 .b1-bal').count() > 0, (
        'Bereich-1-Markup fehlt: #g1 .b1-bal nicht vorhanden')
    page.wait_for_selector('#p-wv_art .b1-bal', state='attached')
    page.evaluate("document.querySelectorAll('.ber').forEach(n=>n.open=true)")
    page.wait_for_selector('#ks-kopfzahlen .k b')
    page.wait_for_function('''()=>[...document.querySelectorAll('#g1 .b1-zelle')].every(
      n=>n.classList.contains('b1-kurz')===(n.scrollHeight>n.clientHeight+1))''')


def kachel(probe, ident):
    n = probe.dom.select_one('#p-' + ident)
    assert n is not None, ident
    return n


def text(n):
    return ' '.join(n.stripped_strings)


def balken(n):
    return [(text(r.select_one('.balken-label')), int(text(r.select_one('.num'))))
            for r in n.select('.balken')]


def test_T_LB_S1(b1):
    """Fängt gerenderte Gesamtzahl/alte KPI-Texte; nicht berechnete Farbe (S2)."""
    p = b1()
    for ident, zahl, lab, sub, quelle in [
        ('w_kpi', 8, 'Tickets, die auf Deine Antwort warten', 'Das älteste ruht seit 40 Tagen', 'wartende'),
        ('h_kpi', 4, 'Handgriffe an offenen Tickets', '+2 an geschlossenen Tickets → Detail-Seite', 'halte'),
        ('wv_kpi', 8, 'Wiedervorlagen mit erreichtem Datum', 'von 19 geparkten Einträgen · längste 46 Tage fällig', 'wiedervorlagen'),
        ('hp_kpi', 4, 'Protokoll-Zeilen an offenen Tickets', '+2 an geschlossenen Tickets → Detail-Seite', 'halte')]:
        n = kachel(p, ident)
        assert text(n.select_one('.big.num')) == str(zahl)
        assert text(n.select_one('.lab')) == lab
        assert sub in text(n.select_one('.b1-sub'))
        assert text(n.select_one('.kpi-quelle')) == 'Quelle: ' + quelle
        assert not n.select('.mini-balken,.donut')
        if ident in ('h_kpi', 'hp_kpi'):
            # E13: Kachel bleibt, nur das Ziel wird zusammengeführt.
            assert n.select_one('.b1-sub a')['href'] == '/' + E13_ZIELE[ident] + '-detail'
    _kpi_bindungen()


def test_T_LB_B5_Kpi_Alter_fehlend(b1):
    """Fängt erfundene 0 Tage bei None; nicht CSS, Live-Takt oder Sichtprobe.

    Nächster S1 prüft nur bekannte Alter (40/46), nicht nullable Quellwerte.
    """
    d = b1_daten()
    d['wartende']['aelteste_tage'] = None
    d['wiedervorlagen']['laengste_ueberfaelligkeit_tage'] = None
    p = b1(d)
    assert text(kachel(p, 'w_kpi').select_one('.b1-sub')) == 'kein Alter bekannt'
    assert text(kachel(p, 'wv_kpi').select_one('.b1-sub')) == 'von 19 geparkten Einträgen · kein Alter bekannt'
    # Bekanntes Alter 0 ist weiterhin ein echter Messwert, nicht unbekannt.
    d['wartende']['aelteste_tage'] = 0
    d['wiedervorlagen']['laengste_ueberfaelligkeit_tage'] = 0
    p = b1(d)
    assert text(kachel(p, 'w_kpi').select_one('.b1-sub')) == 'Das älteste ruht seit 0 Tagen'
    assert text(kachel(p, 'wv_kpi').select_one('.b1-sub')) == 'von 19 geparkten Einträgen · längste 0 Tage fällig'


def test_T_LB_B5_Alterhinweis(b1, b1_browser, request, tmp_path, monkeypatch):
    """Fängt blindes P-LB-Grün bei falscher Anzeige; nicht echte Quellen/Frische.

    Nächster S6 liest Stufen der guten Seite, fährt aber nicht Probe.bereich1
    gegen beschädigte DOM-Anzeigen. Systemgrenzen Sammler/gh sind netzfrei.
    """
    from playwright.sync_api import Error
    d = b1_daten()
    d['halte'] = cq.halte_parse(rohtext())
    for key in ('handgriffe', 'protokolle'):
        for z in d['halte'][key]:
            z['ticket_offen'] = True
    cq.halte_auswahl(d['halte'])
    p = b1(d)
    page = b1_browser
    browser_laden(page, p)
    direkt = {'halte': rohtext(), 'halte_tickets': json.dumps([
        {'number': 1, 'state': 'OPEN'}, {'number': 2, 'state': 'OPEN'}]),
        'wartende': json.dumps(d['wartende']['eintraege']),
        'wiedervorlagen': json.dumps({'eintraege': [
            dict(z, art='review_faellig') for z in d['wiedervorlagen']['eintraege']]})}
    pruefer = request.getfixturevalue('_pruefer_fixture')
    probe = pruefer.Probe.__new__(pruefer.Probe)
    probe.cq, probe.pw_error = cq, Error
    probe.ergebnisse = {}
    monkeypatch.setattr(probe, 'direkt', lambda _: deepcopy(direkt))
    monkeypatch.setattr(probe, 'sammler', lambda _: {
        q: json.loads((p.ziel / f'assets/daten/{q}.json').read_text(encoding='utf-8'))
        for q in p.d})
    monkeypatch.setattr(probe, 'speichern', lambda *args: None)
    # Die echte DOM-Auswertung läuft; laden hält die gezielte DOM-Mutation.
    monkeypatch.setattr(probe, 'laden', lambda *args: None)
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))

    probe.bereich1(page)
    gut = probe.ergebnisse['P-LB']
    assert gut['messung']['checks']['stufen-summe'] is True
    assert gut['status'] == 'bestanden', gut
    original = page.locator('#g1').inner_html()
    for mutation in (
        "document.querySelector('#p-hz_alter p.b1-dim').remove()",
        "document.querySelector('#p-hz_alter p.b1-dim').textContent='9 Zeilen mit unbekanntem Alter'",
        "document.querySelector('#p-hz_alter p.b1-dim').style.display='none'",
        "document.querySelector('#p-hz_alter .balken .num').textContent='9'",
        "document.querySelector('#p-hz_halt .facts .num').textContent='9'",
    ):
        page.locator('#g1').evaluate('(n, html)=>n.innerHTML=html', original)
        page.evaluate(mutation)
        probe.bereich1(page)
        falsch = probe.ergebnisse['P-LB']
        assert falsch['messung']['checks']['stufen-summe'] is False, mutation
        assert falsch['status'] == 'verfehlt', mutation
        assert falsch['messung']['ok'] is False, mutation
        assert 'stufen-summe' in falsch['messung']['gruende'], falsch


def test_T_LB_S2(b1, b1_browser):
    """Fängt berechnete Grün-/Info-Farbe, Ausfall und Alters-Pille; keinen Takt."""
    page = b1_browser
    for kwargs in ({}, {'alter': 16}, {'ausgefallen': True}):
        p = b1(**kwargs)
        browser_laden(page, p)
        for ident in ('w_kpi', 'h_kpi', 'wv_kpi', 'hp_kpi'):
            v = page.locator('#p-' + ident + ' .big').evaluate('''n=>{
              const p=n.closest('.teil'),s=document.createElement('span');p.append(s);
              s.style.color='var('+((p.dataset.zustand==='ausgefallen')?'--bad':'--text')+')';
              const v={farbe:getComputedStyle(n).color,soll:getComputedStyle(s).color,
                klassen:[...n.classList],zustand:n.dataset.zustand,panel:p.dataset.zustand};s.remove();return v;}''')
            assert v['farbe'] == v['soll']
            assert not {'ok', 'info', 'warn'} & set(v['klassen'])
            assert v['zustand'] == v['panel']
        if kwargs.get('alter'):
            assert page.locator('#p-h_kpi .ds.warn .ks-alter').count() == 1


def test_T_LB_S3(b1, b1_browser):
    """Fängt Köpfe/title/Markdown/Ellipsis/Überlauf; nicht Hans' Sicht-Abnahme."""
    page = b1_browser
    browser_laden(page, b1())
    koepfe = {'w_tab': ['Ticket', 'Titel', 'Frage an Dich', 'Marken', 'Ruht seit'],
              'hg_tab': ['Ticket', 'Handgriff', 'Warum nur Du', 'Alter'],
              'hz_prot': ['Ticket', 'Halt', 'Entschieden', 'Alter', 'Frage', 'Vorläufige Wahl', 'So holst Du es zurück'],
              'wv_tab': ['Kennung', 'Review-Datum', 'Tage fällig', 'Datei', 'Zeile', 'Auslöser']}
    for ident, soll in koepfe.items():
        n = page.locator('#p-' + ident)
        assert n.locator('thead th').all_text_contents() == soll
        assert n.locator('thead').is_visible()
        assert n.locator('tbody tr').count() <= 5
        assert '`' not in n.inner_text() and '**' not in n.inner_text()
        werte = n.locator('tbody td').evaluate_all('''ns=>ns.map(n=>{
          const z=n.querySelector('.b1-zelle'),r=n.getBoundingClientRect(),p=n.closest('.teil').getBoundingClientRect();
          return {title:n.getAttribute('title'),hoehe:z.getBoundingClientRect().height,
            ellipsis:[getComputedStyle(n).textOverflow,getComputedStyle(z).textOverflow].includes('ellipsis'),
            innerhalb:r.left>=p.left&&r.right<=p.right,kurz:z.classList.contains('b1-kurz'),
            ueber:z.scrollHeight>z.clientHeight+1};})''')
        assert all(w['title'] is not None and w['hoehe'] <= 36.1 and
                   not w['ellipsis'] and w['innerhalb'] for w in werte)
        assert all(w['kurz'] == w['ueber'] for w in werte)
        print(ident, 'Zellen mit Verlauf:', sum(w['kurz'] for w in werte))
    # Volltext steht am td und bleibt trotz JS einschließlich Stand erhalten.
    assert 'Langer belegter Quelltext' in page.locator('#p-w_tab td').nth(1).get_attribute('title')
    assert len(page.locator('#p-hg_tab tbody tr').nth(2).locator('td').nth(1).get_attribute('title')) > 500
    spalten = page.locator('#p-w_tab col').evaluate_all('ns=>ns.map(n=>n.getBoundingClientRect().width)')
    assert spalten[0] <= 96 and spalten[1] / sum(spalten) >= .309 and spalten[2] / sum(spalten) >= .309


def test_T_LB_S4(b1):
    """Fängt geschlossene Zeilen in echten Tabellen; nicht die Quelle (T-LB-01)."""
    p = b1()
    for ident, soll in [('hg_tab', [3, 2, 1, 4]), ('hz_prot', [1, 2, 3, 4])]:
        n = kachel(p, ident)
        assert [int(a.get_text().split()[0][1:]) for a in n.select('tbody a.tk')] == soll
        assert '2' in text(n.select_one('.b1-fuss')) and 'geschlossenen Tickets' in text(n)
    assert len(kachel(p, 'w_tab').select('tbody tr')) == 5
    assert len(kachel(p, 'wv_tab').select('tbody tr')) == 5
    protokoll = text(kachel(p, 'hz_prot'))
    assert 'sonstig · übriger Halt' in protokoll and 'vom Set' in protokoll and 'heute' in protokoll


def test_T_LB_S5(b1):
    """Fängt fehlende Arten, Summe, Langtext und Ring; Farbe misst S12."""
    d = b1_daten()
    d['halte'] = daten([hand(1, 2)], [prot(i, i, halt=h) for i, h in enumerate(
        ['h5', 'h5', 'h4', 'h7', 'start', 'beispiele', 'abschluss', 'sonstig'])] + [prot(90, 90, False)])
    p = b1(d)
    n = kachel(p, 'hz_halt')
    s = d['halte']['sicht']
    assert balken(n) == [(r['halt'] + ' · ' + r['wort'], r['anzahl']) for r in s['halt_zeilen']] + [('Handgriffe · nur Du kannst', 1)]
    assert int(text(n.select_one('.facts .num'))) == sum(v for _, v in balken(n)) == 9
    assert n.select_one('.b1-trenn') is n.select('.balken')[-1]
    for r, soll in zip(n.select('.balken')[:-1], s['halt_zeilen'], strict=True):
        assert soll['tipp'] in r['title']
    assert '+1 an geschlossenen Tickets → Detail-Seite' in text(n)
    assert not n.select('.donut') and 'weitere' not in text(n)


def test_T_LB_S6(b1):
    """Fängt Alters-Kasten als Anzahl, Reihenfolge und Länge; nicht echte Uhr."""
    p = b1()
    n = kachel(p, 'hz_alter')
    stufen = p.d['halte']['sicht']['alter_stufen']
    assert balken(n) == [(r['name'], r['anzahl']) for r in stufen]
    assert 'Alter in Tagen' in text(n.select_one('.b1-kopf'))
    assert text(n.select_one('.facts')) == 'Älteste offene Zeile 27 Tage'
    assert sum(v for _, v in balken(n)) + 2 == 8
    maximum = max(r['anzahl'] for r in stufen)
    for f, r in zip(n.select('.fuellung'), stufen, strict=True):
        assert float(re.search(r'width:([\d.]+)%', f['style'])[1]) == pytest.approx(r['anzahl'] / maximum * 100)


def test_T_LB_S7(b1, b1_browser):
    """Fängt Rohschlüssel, Nullzeilen, falsche Befund-/Park-Summe und Überhöhe."""
    p = b1()
    n = kachel(p, 'wv_art')
    assert [text(x) for x in n.select('.facts>div')] == ['fällig aus Bauplan 6', 'fällig aus Ticket 1', 'fällig aus Register 1']
    assert 'Befund-Art (11 Befunde bei 19 geparkten Einträgen)' in text(n)
    assert dict(balken(n)) == {'Review-Datum erreicht': 8, 'Review-Datum fehlt': 2,
        'Auslöser fehlt': 1, 'Review-Datum unlesbar': 0, 'Messweg fehlt': 0,
        'Messweg unlesbar': 0, 'Messweg ungemessen': 0}
    assert len(n.select('.b1-null')) == 4 and not n.select('.donut')
    assert 'review_faellig' not in text(n)
    browser_laden(b1_browser, p)
    assert b1_browser.locator('#p-wv_art').bounding_box()['height'] <= b1_browser.locator('#p-wv_tab').bounding_box()['height'] * 1.15
    assert b1_browser.locator('#p-wv_art .b1-null').first.evaluate('n=>Number(getComputedStyle(n).opacity)') < 1


def test_T_LB_S8(b1):
    """Fängt ISO-Datum, Pfad statt Dateiname, Präfix und erfundenen Auslöser."""
    p = b1()
    rows = kachel(p, 'wv_tab').select('tbody tr')
    for i, r in enumerate(rows):
        z = r.select('td')
        assert [text(c) for c in z[:5]] == [f'Park {i}', '01.11.2026', f'{46-i} Tage', 'Beleg.md', f'Zeile {17+i}']
        assert z[3]['title'] == 'docs/park/Beleg.md'
        assert text(z[5]) == ('Ein echter Auslöser' if i else 'Quelle fehlt: Auslöser')
        assert '⏸' not in text(z[5]) and 'Auslöser:' not in text(z[5])


def test_T_LB_S8b(b1):
    """Fängt das stehenbleibende Präfix „Auslöser: “ ohne ⏸ in der Tabelle wv_tab."""
    d = b1_daten()
    for e in d['wiedervorlagen']['eintraege']:
        if e['ausloeser']:
            e['ausloeser'] = 'Auslöser: Ein echter Auslöser'
    p = b1(d)
    rows = kachel(p, 'wv_tab').select('tbody tr')
    for i, r in enumerate(rows):
        z = r.select('td')
        assert text(z[5]) == ('Ein echter Auslöser' if i else 'Quelle fehlt: Auslöser')
        assert 'Auslöser:' not in text(z[5]) and '⏸' not in text(z[5])


def test_e5_kurzfelder_nicht_als_rohfeld(b1):
    """Technische Feldnamen fehlen; die nativen Listen behalten ihre Nutzdaten.

    Naechster Test: test_T_LB_S9 sichert B1-Details, nicht Ideen oder gefuellte
    Kurzfelder. Nur dieser Test faengt die nativen Listen w_kpi, hp_kpi, vg_ideen
    mit echten Kurzwerten (#5201: w_kpi Runde 4 m, hp_kpi W14 E5, vg_ideen W14 E6).
    """
    d = b1_daten()
    # E13: dieselben vollständigen Kurzfeld-Prüfungen an den bleibenden Seiten.
    faelle = [('w_tab', 'wartende', 'eintraege'),
              ('hz_prot', 'halte', 'protokolle'),
              ('vg_ideen', 'vergessen', 'ideen')]
    for _, quelle, liste in faelle:
        for row in d[quelle][liste]:
            row.update(kurz_text='Technischer Kurzsatz', kurz_aktuell=True)
    p = b1(d)
    for ident, quelle, liste in faelle:
        soup = BeautifulSoup(seite.http(p.url + '/api/pages/' + ident + '-detail/content/'),
                             'html.parser')
        dom = soup.select_one('#p-' + ident)
        assert dom is not None, ident
        assert 'kurz_text' not in text(dom) and 'kurz_aktuell' not in text(dom), ident
        erwartet = d[quelle][liste]
        if ident == 'w_tab':
            # E13: bisherige w_kpi-Prüfung unverändert auf w_tab.
            # Runde 4 m/V7: keine KV-Paare mehr; dieselben vollstaendigen
            # Datensaetze in den nativen Feldern pruefen, nicht die Auswahl kuerzen.
            rows = dom.select('.dl-eintrag')
            assert len(rows) == len(erwartet)
            for node, row in zip(rows, erwartet, strict=True):
                assert node['data-nr'] == str(row['nr'])
                assert text(node.select_one('.dl-roh')) == row['titel']
                # W14 E9: gültiger Kurzsatz jetzt in der Kurzzeile; voller Titel weiterhin oben geprüft.
                assert text(node.select_one('.dl-kurz')) == f"#{row['nr']} {row['kurz_text']}"
                assert any(row['titel'] in n.get('title', '') for n in node.select('summary [title]'))
                assert not node.select('.dl-marke')
                assert node.select_one('a.dl-original')['href'] == row['url']
                assert text(node.select_one('.dl-alter')) == f"{row['alter_tage']} Tage"
                for titel, feld in [('Frage an Dich', 'frage'), ('Stand laut Ticket', 'stand_notiz'),
                                    ('Marken', 'marken'), ('Zuletzt geändert', 'zuletzt_aktiv')]:
                    h = next(h for h in node.select('h3') if text(h) == titel)
                    wert = text(h.find_next_sibling())
                    if feld == 'marken':
                        assert [text(m) for m in h.find_next_sibling().select('.pill')] == row[feld]
                    elif feld == 'zuletzt_aktiv':
                        # Native Liste formatiert RFC3339 als lokale Zeit, kein time-Element.
                        assert wert == datetime.fromisoformat(row[feld]).astimezone().strftime('%d.%m.%Y %H:%M')
                    else:
                        assert wert == row[feld].strip()
            continue
        # W14 E5/E6: hp_kpi und vg_ideen sind gemeinsame Listen statt „Feld für Feld“. Nicht schwächer:
        # jeder Datensatz der Quelle, zugeordnet über data-pos (Platz in der Quelle), jeder gezeigte Wert
        # gegen die Quelle; dazu die gültige Kurzfassung als Kurzzeile.
        rows = dom.select('details.dl-eintrag')
        assert erwartet and len(rows) == len(erwartet), ident
        assert sorted(int(n['data-pos']) for n in rows) == list(range(len(erwartet))), ident
        for node in rows:
            row = erwartet[int(node['data-pos'])]
            summary = node.select_one('summary')
            alter = row['alter_tage']
            alterwort = ('Alter unbekannt' if alter is None else 'heute' if alter == 0
                         else '1 Tag' if alter == 1 else f'{alter} Tage')
            assert text(summary.select_one('.dl-alter')) == alterwort, ident
            assert text(summary.select_one('.dl-kurz')) == row['kurz_text'], ident
            assert not node.select('.dl-marke'), ident
            assert [a['href'] for a in node.select('a.dl-original')] == [row['url']], ident
            abschnitte = {text(h): h.find_next_sibling() for h in node.select('h3')}
            if ident == 'vg_ideen':
                nummer = summary.select_one(f'a[href="{row["url"]}"]')
                assert text(nummer).startswith(f"#{row['nr']}"), ident
                assert text(summary.select_one('.dl-titel')) == row['titel'].strip(), ident
                angelegt = datetime.fromisoformat(row['angelegt']).astimezone()
                assert re.fullmatch(rf'{angelegt:%d}\.{angelegt:%m}\.(?:{angelegt:%Y})?,? {angelegt:%H:%M}',
                                    text(abschnitte['Angelegt'])), ident
                assert text(abschnitte['Alter']) == alterwort, ident
                continue
            assert node['data-nr'] == str(row['nr'])
            assert text(summary.select_one('.dl-ticket')) == f"#{row['nr']}"
            assert text(summary.select_one('.dl-warum')).endswith(row['wahl'])
            for klasse, roh in (('.dl-halt', 'halt'), ('.dl-stellung', 'stellung')):
                wort = summary.select_one(klasse)
                assert text(wort) == row[roh + '_wort'], (ident, roh)
                assert f'Original: {row[roh]}' in wort['title'], (ident, roh)
            assert row['halt_tipp'] in summary.select_one('.dl-halt')['title'], ident
            assert text(node.select_one('.dl-roh')) == row['frage'].strip()
            assert text(abschnitte['Gewählt (vorläufig)']) == row['wahl']
            assert text(abschnitte['So holst Du es zurück']) == row['rueckholweg']
            ganz = text(node)
            zustand = {True: 'Ticket offen', False: 'Ticket geschlossen',
                       None: 'Zustand unbekannt'}[row['ticket_offen']]
            for wert in (row['halt_wort'], row['stellung_wort'], zustand,
                         row['ticket_titel'] or 'Titel nicht abrufbar'):
                assert wert in ganz, (ident, wert)


def test_T_LB_S9(b1, request):
    """Fängt verlorene/doppelte Detail-Zeilen, auch geschlossen; nicht Live-Takt."""
    pruefer = request.getfixturevalue('_pruefer_fixture')
    p = b1()
    cfg = yaml.safe_load((ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
    h = {q: {'zustand': 'ok', 'daten': d} for q, d in p.d.items()}
    detail_hashes = {}
    for s in [s for s in cfg['pages'] if s['slug'].endswith('-detail')]:
        w = s['columns'][0]['widgets'][0]
        ident = w['options']['teil']
        if ident not in B1_IDS:
            continue
        soup = BeautifulSoup(seite.http(p.url + '/api/pages/' + s['slug'] + '/content/'), 'html.parser')
        dom = soup.select_one('#p-' + ident)
        assert dom and not dom.select('.mehr,.mdl')
        # W14 E2b: Stand/Alter einmal im Kopf; Panel darf sie nicht duplizieren.
        kopf = soup.select_one('.detail-kopf')
        assert kopf and kopf.select_one('.ds .ks-alter')
        assert not dom.select('.ds,.ks-alter')
        golden = deepcopy(dom)
        golden.attrs.clear()
        # W14 E2: nur Detail-Goldwerte für Kopfverschiebung/native Liste neu;
        # Startseiten-Goldwerte und vollständiger Quellvergleich bleiben streng.
        detail_hashes[ident] = hashlib.sha256(' '.join(str(golden).split()).encode()).hexdigest()
        for a in dom.select('.gh'):
            if a.get_text(strip=True).startswith('#'):
                a.string = re.sub(r'\s*↗$', '', a.get_text())
            else:
                a.decompose()
        # Derselbe DOM-Text-Vertrag wie detailseiten_vollstaendig():
        # Blockgrenzen trennen, Inline-Satzzeichen bleiben am Wort.
        for block in dom.select('li dt,.detail-zusatz p'):
            block.append(' ')
        def detail_text(n):
            return pruefer.dom_text(n.get_text())
        soll, _ = pruefer.w8_zeilen_soll(w, h, alle=True)
        if ident in ('hg_tab', 'h_kpi'):
            # W14 E2: alle acht Volltextfelder statt alter Tabellen-/KV-Zeilen.
            ist = [[detail_text(e.select_one(feld)) for feld in
                    ('.dl-feld-ticket', '.dl-roh', '.dl-grund', '.dl-tage', '.dl-befehl')]
                   + [e.select_one('a.dl-original')['href'],
                      detail_text(e.select_one('.dl-status')),
                      detail_text(e.select_one('a.dl-original'))]
                   for e in dom.select('.dl-eintrag')]
        elif ident in ('w_kpi', 'w_tab', 'wv_kpi', 'wv_tab'):
            # W14 E4: gleiche vollständige Multimenge aus benannten Volltextfeldern,
            # Alter und Original-Link statt alter Tabellen-/Schlüssel-Wert-Zeilen.
            def feld(e, titel):
                h = next(x for x in e.select('h3') if x.get_text() == titel)
                return detail_text(h.find_next_sibling())
            ist = []
            for e in dom.select('.dl-eintrag'):
                if ident.startswith('w_'):
                    ist.append([detail_text(e.select_one('.dl-kurz a')), detail_text(e.select_one('.dl-roh')),
                                feld(e, 'Frage an Dich'), feld(e, 'Stand laut Ticket'), feld(e, 'Marken'),
                                feld(e, 'Zuletzt geändert'), detail_text(e.select_one('.dl-alter')),
                                e.select_one('a.dl-original')['href'],
                                # W14 E9: Kurzzeile und Veraltet-Marke zusätzlich zum unveränderten Volltext prüfen.
                                text(e.select_one('.dl-kurz')),
                                detail_text(e.select_one('.dl-marke')) if e.select_one('.dl-marke') else ''])
                else:
                    ist.append([detail_text(e.select_one('.dl-roh')), feld(e, 'Auslöser'), feld(e, 'Prüfdatum'),
                                feld(e, 'Datei'), feld(e, 'Zeile'), feld(e, 'Quelle'), detail_text(e.select_one('.dl-alter'))])
        elif ident in ('hp_kpi', 'hz_prot'):
            # W14 E5: gleiche vollständige Multimenge aus den Volltextfeldern,
            # einschließlich Rückholweg, Original- und Ticket-Link statt KV/Tabelle.
            def feld(e, titel):
                h = next(x for x in e.select('h3') if x.get_text() == titel)
                return detail_text(h.find_next_sibling())
            ist = [[detail_text(e.select_one('.dl-feld-ticket')), detail_text(e.select_one('.dl-roh')),
                    feld(e, 'Gewählt (vorläufig)'), detail_text(e.select_one('.dl-tage')),
                    e.select_one('a.dl-original')['href'], detail_text(e.select_one('.dl-status')),
                    detail_text(e.select_one('footer span:not([class])')), detail_text(e.select_one('.dl-halt')),
                    detail_text(e.select_one('a.dl-original')), feld(e, 'So holst Du es zurück'), detail_text(e.select_one('.dl-stellung')),
                    e.select_one('footer a:not(.dl-original)')['href'],
                    # Audit E5: auch sichtbare Kurzzeile und Marke prüfen, nicht nur Volltext.
                    detail_text(e.select_one('.dl-kurz')),
                    detail_text(e.select_one('.dl-marke')) if e.select_one('.dl-marke') else '']
                   for e in dom.select('.dl-eintrag')]
        else:
            # W14 E10: dieselbe vollständige Zählung aus sichtbaren Balkenzeilen,
            # Original am Wort und Zahl mit Einheit; alte Tabellenzweige sind unerreichbar.
            assert w['options'].get('zaehlbalken'), ident
            ist = [[block['data-block'], r['data-schluessel'],
                    pruefer.dom_text(r.select_one('.zb-wort [title]')['title']),
                    detail_text(r.select_one('.zb-zahl'))]
                   for block in dom.select('.zb-block') for r in block.select('.zb-zeile')]
        # V7: JSON-Listen dürfen Leerraum nach Kommas haben; sämtliche Werte,
        # Reihenfolge und Mehrfachzeilen bleiben erhalten (zusätzlich HTML-Golden).
        def norm_zeile(row):
            def json_liste(match):
                return json.dumps(json.loads(match[0]), ensure_ascii=False, separators=(',', ':'))
            return tuple(re.sub(r'\["[^\[\]]*\]', json_liste, z) for z in row)
        assert Counter(map(norm_zeile, soll)) == Counter(map(norm_zeile, ist)), ident
        # W14 E5: Protokoll-Schlüssel jetzt lesbar mit #, dieselben Tickets.
        if ident in ('hg_tab', 'h_kpi', 'hp_kpi', 'hz_prot'):
            assert '#90' in text(dom) and '#91' in text(dom)
    assert detail_hashes == DETAIL_HTML_GOLDEN, json.dumps(detail_hashes, indent=2)


def test_T_LB_S10(b1, b1_browser):
    """Fängt alte Paarliste/Lücken/Stretch in fremden Bereichen; keine Sichtprobe."""
    page = b1_browser
    browser_laden(page, b1())
    for ident in ('w_tab', 'hg_tab', 'hz_prot'):
        assert page.locator('#p-' + ident).evaluate('n=>getComputedStyle(n.closest(".ks-widget")).gridColumnStart') == 'span 6'
    for a, b in [('hz_halt', 'hz_alter'), ('wv_tab', 'wv_art')]:
        # Glance animiert den gemeinsamen .page-content mit translateY.
        # Zwei Playwright-Aufrufe können verschiedene Animationsframes messen
        # (B5: scheinbarer Y-Versatz 1,28 px). Ein synchroner Browser-Aufruf
        # misst beide Kacheln im selben Frame, ohne Animation/Wartezeit zu ändern.
        x, y = page.evaluate('''ids=>ids.map(id=>document.querySelector(
          '#p-'+id).getBoundingClientRect().toJSON())''', [a, b])
        assert abs(x['y'] - y['y']) <= 1 and x['x'] + x['width'] <= y['x']
        assert abs(x['height'] - y['height']) <= 1
    assert page.locator('#g1>.grid').evaluate('n=>getComputedStyle(n).alignItems') == 'stretch'
    assert page.locator('.ber:not(#g1)>.grid').evaluate_all('ns=>ns.length===11&&ns.every(n=>getComputedStyle(n).alignItems==="start")')


def test_T_LB_S11(b1):
    """Fängt ISO-Stand/fehlende Alterspille oder Zeitbindung; keinen echten Takt."""
    p = b1()
    for ident in B1_IDS:
        n = kachel(p, ident)
        assert n['data-erzeugt'] == p.zeit
        ds = n.select_one('.ds')
        assert re.search(r'Stand \d{2}\.\d{2}\. \d{2}:\d{2}', text(ds))
        assert not re.search(r'\d{4}-\d{2}-\d{2}T', text(ds))
        assert ds.select_one('.ks-alter') is not None


def test_T_LB_S12(b1, b1_browser):
    """Fängt echte CSS-Kaskade und Balken-Maße gegen te_ci; keine Ästhetik."""
    page = b1_browser
    browser_laden(page, b1())
    def stil(ident):
        return page.locator('#p-' + ident + ' .balken').first.evaluate('''n=>{
          const s=getComputedStyle(n),p=getComputedStyle(n.querySelector('.spur'));
          return {schrift:s.fontSize,zeile:s.lineHeight,hoehe:n.getBoundingClientRect().height,
            spur:p.height,rahmen:s.borderWidth,klassen:['.balken-label','.spur','.fuellung'].every(x=>n.querySelector(x)),
            traeger:n.parentElement.classList.contains('verteilung')};}''')
    for ident in ('hz_halt', 'hz_alter', 'wv_art'):
        assert stil(ident) == stil('te_ci')
        assert page.locator('#p-' + ident + ' .fuellung').evaluate_all('''ns=>ns.every(n=>{
          const s=document.createElement('span');n.append(s);s.style.color='var(--info)';
          const ok=getComputedStyle(n).backgroundColor===getComputedStyle(s).color;s.remove();return ok;})''')
    css = (ROOT / 'tools/cockpit/assets/cockpit.css').read_text(encoding='utf-8')
    assert BALKEN_GOLDEN in css


def test_T_LB_S13():
    """Fängt Entwurfs-Namenskollisionen; nicht die berechnete Farbe (S12)."""
    css = (ROOT / 'tools/cockpit/assets/cockpit.css').read_text(encoding='utf-8')
    alt, neu = css.split('/* E22:', 1)
    for selektor in re.findall(r'([^{}]+)\{', neu):
        assert not re.search(r'\.(?:c2|mono|num|k)(?![\w-])|mo_hinweis', selektor)
        assert '#g1' in selektor or selektor.strip().startswith('@media')
    for regel in CSS_KOLLISION_GOLDEN:
        assert regel in alt


def test_T_LB_S14(b1, request):
    """Fängt tote Fenster und falsche dynamische Seitensumme; keine Klickprobe."""
    pruefer = request.getfixturevalue('_pruefer_fixture')
    p = b1()
    for ident in ('hg_tab', 'hz_prot', 'wv_tab'):
        assert not kachel(p, ident).select('.mdl,a.mo')
    ist = len(p.dom.select('.mdl'))
    assert ist == seite.fensterzahl(p.d)
    assert ist == pruefer.fenster_erwartet({q: {'daten': d} for q, d in p.d.items()})


def test_T_LB_S15(b1, b1_browser):
    """Fängt Null als Ausfall/Division durch null; keine echte leere Live-Quelle."""
    d = b1_daten()
    d['halte'] = daten([hand(90, 30, False)], [prot(91, 90, False)])
    p = b1(d)
    n = kachel(p, 'h_kpi')
    assert text(n.select_one('.big')) == '0'
    assert 'Keine Handgriffe an offenen Tickets' in text(n)
    assert '+1 an geschlossenen Tickets' in text(n)
    assert not kachel(p, 'hg_tab').select('a.tk')
    for ident in ('hz_alter', 'hz_halt'):
        n = kachel(p, ident)
        assert all(v == 0 for _, v in balken(n))
        assert all(re.search(r'width:0(?:\.0+)?%', f['style']) for f in n.select('.fuellung'))
        assert 'NaN' not in str(n) and 'Inf' not in str(n)
    assert len(kachel(p, 'hz_alter').select('.balken')) == 7
    browser_laden(b1_browser, p)
    assert b1_browser.locator('#p-h_kpi .big').evaluate('''n=>{
      const s=document.createElement('span');n.append(s);s.style.color='var(--text)';
      const ok=getComputedStyle(n).color===getComputedStyle(s).color;s.remove();return ok;}''')
    assert kachel(p, 'h_kpi')['data-zustand'] == 'ok'


def test_T_LB_S16(b1, b1_browser):
    """Fängt Kopf/Kachel-Widerspruch nach echtem JS; nicht Live-Quellgleichheit."""
    p = b1()
    page = b1_browser
    browser_laden(page, p)
    assert page.locator('#ks-kopfzahlen .k>span:first-child').all_text_contents() == ['Wartende', 'Handgriffe', 'Fällige Wiedervorlagen', 'Halte-Protokolle']
    assert page.locator('#ks-kopfzahlen .k>b').all_text_contents() == ['8', '4', '8', '4']
    for i, ident in enumerate(('w_kpi', 'h_kpi', 'wv_kpi', 'hp_kpi')):
        assert page.locator('#ks-kopfzahlen .k>b').nth(i).inner_text() == page.locator('#p-' + ident + ' .big').inner_text()


def test_b1_kopf_wartende_neutral_ohne_ueberlauf(b1, b1_browser):
    """B7: Bereichskopf wie Entwurf; nicht die separate Vier-Zahlen-Kopfzeile."""
    page = b1_browser
    browser_laden(page, b1())
    kopf = page.locator('#g1>summary')
    assert kopf.locator('.kz span').inner_text() == 'Wartende'
    assert kopf.locator('.kz b').inner_text() == '8'
    messung = kopf.evaluate('''n=>{
      const zahl=n.querySelector('.kz b');
      const referenz=document.createElement('span');
      referenz.style.color='var(--text)';n.append(referenz);
      const neutral=getComputedStyle(zahl).color===getComputedStyle(referenz).color;
      referenz.remove();
      return {neutral, ueberlauf:[...n.querySelectorAll('.kz, .kz b, .kz span')].map(e=>({
        text:e.textContent, scroll:e.scrollWidth, client:e.clientWidth,
        hoch:e.scrollHeight, innen:e.clientHeight, overflowY:getComputedStyle(e).overflowY})),
        fremd:[...document.querySelectorAll('.ber:not(#g1)>summary .kz b')].every(e=>{
          const r=document.createElement('span');r.style.color='var(--info)';e.append(r);
          const gleich=getComputedStyle(e).color===getComputedStyle(r).color;
          r.remove();return gleich;})};}''')
    assert messung['neutral'], messung
    for e in messung['ueberlauf']:
        assert e['scroll'] <= e['client'], e
        # V7: Font-Ink darf die Zeilenbox überragen, wenn overflow sichtbar ist;
        # das ist kein Abschneiden. Horizontale Ellipsis bleibt strikt verboten.
        assert e['hoch'] <= e['innen'] or e['overflowY'] == 'visible', e
    assert messung['fremd'], messung


def test_T_LB_S17(b1):
    """Fängt stummen gh-Ausfall und fehlenden Einzel-Unbekannt-Hinweis."""
    d = b1_daten()
    p = b1(d)
    for ident in ('h_kpi', 'hp_kpi'):
        assert 'davon 1 mit unbekanntem Ticket-Zustand' in text(kachel(p, ident))
    for key in ('handgriffe', 'protokolle'):
        for r in d['halte'][key]:
            r['ticket_offen'] = None
    d['halte']['ticketzustand_fehler'] = 'gh nicht lesbar'
    cq.halte_auswahl(d['halte'])
    p = b1(d)
    for ident in ('h_kpi', 'hp_kpi'):
        n = kachel(p, ident)
        assert text(n.select_one('.big')) == '6'
        assert 'Ticket-Zustand nicht lesbar: alle Zeilen gezählt' in text(n)
        assert 'davon' not in text(n)


def test_T_LB_S18(b1):
    """Fängt stille Änderungen geerbter Detail-Optionen und offene Detail-Zahl."""
    cfg = yaml.safe_load((ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
    ist = {}
    for s in [s for s in cfg['pages'] if s['slug'].endswith('-detail')]:
        o =s['columns'][0]['widgets'][0]['options']
        if o['teil'] in B1_IDS:
            ist[o['teil']] = {k: o[k] for k in DETAIL_KEYS if k in o}
    # W14 E2: h_kpi nutzt dieselbe vollständige Handgriff-Quelle wie hg_tab.
    # Alle übrigen geerbten Optionen bleiben gegen die feste Basis geprüft.
    assert ist == DETAIL_GOLDEN
    p = b1()
    # E13: Kopfzahlen und vollständige Listen weiter an den bleibenden Seiten prüfen.
    for ident, wort in [('hg_tab', 'Handgriffe'), ('hz_prot', 'Offene Protokolle')]:
        dom = BeautifulSoup(seite.http(p.url + '/api/pages/' + ident + '-detail/content/'), 'html.parser')
        # W14 E2/E5: dieselbe Zahl und vollständige Liste, jetzt jeweils im Kopf.
        if ident == 'hg_tab':
            fact = dom.select_one('.detail-kopf .dk-kennzahl')
            assert fact and text(fact.select_one('span')) == 'Handgriffe, die nur Du machen kannst'
            assert text(fact.select_one('b')) == '6'
            assert len(dom.select('#p-hg_tab .dl-eintrag')) == 6
        else:
            fact = dom.select_one('.detail-kopf [data-feld="daten.protokolle.#"]')
            assert text(fact.select_one('span')) == wort
            assert text(fact.select_one('b')) == '6'
            assert len(dom.select('#p-hz_prot .dl-eintrag')) == 6
