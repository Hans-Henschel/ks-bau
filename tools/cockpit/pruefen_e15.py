"""E15 lesende System-Probe; Attrappen nur in _runtime/w3/probe, Port 8081.

Abhängigkeiten: cockpit_erzeuger (Hüllen/atomare Ausgabe), lesende Bestands-CLI,
gh GET, Glance 0.8.8, Edge via Playwright/CDP. Keine Aufgabe, keine echte Ablage
beschreiben. Betroffen: dieser Prüfer, cockpit_quellen.py und dessen Quelltests.
Konsumenten: Probe.run → ausfall; tests/test_cockpit_pruefen.py.
Fix-Abhängigkeit: cockpit_quellen.vergessen → wiedervorlagen → park-CLI;
Schema und Glance-vg_liste akzeptieren null samt Hinweis (§4).
Betroffene Stellen: Sammler.sammeln → abgeschlossene Wiedervorlagen-Hülle →
vergessen; Prüfer.vergleich/fenster_chips/zeitproben/ausfall und Regressionen.
Neue Netz-/Schreibkonsumenten: leer. lage()-Änderung: leer.
P-gh-Last: Probe.run -> sammler_mit_raten -> rate_verlauf/gh_last ->
Hüllen/index.schreibfehler -> Urteil; Rate-Limit-Verlauf im Probe-Belegordner.
Regression: test_cockpit_pruefen.py, Belege: docs/belege/cockpit_w3/e15.
Schreibfehler-Anzeige: glance.yml -> cockpit.js.uhr -> test_cockpit_seite.py.
Sammler-Vertrag bleibt unverändert; worker_tafel/lage-Aufrufer unberührt.
worker_tafel/Prometheus-Vertrag/Regeln bleiben unberührt. Notwendigkeit: muss.
Playwright: context7 /microsoft/playwright-python, abgerufen 2026-11-29.
"""
import argparse
import ast
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from start_hilfe import verborgen_kwargs
from cockpit_quellen import KARTE_ZEIT_S

# W13 E5c: Soll-Menge aus der kanonischen Konfiguration, keine Kopie 57/8.
_KONFIG = yaml.safe_load((ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
_TEILE = _KONFIG['pages'][0]['columns'][0]['widgets']
TEILZAHL = len(_TEILE)
HINWEISFENSTER = sum(w['options']['art'] == 'hinweis' and bool(w['options'].get('fenster')) for w in _TEILE)
REAL_IDS = frozenset(('ke_woche', 'ke_modelle', 'lf0'))

# Plan E21 §8(d): vollstaendige harte Ersatzskript-Matrix; d6-Haenger separat.
ROUTINEN_FAELLE = frozenset(('d1', 'd1a', 'd1c', 'd2', 'd3', 'd4-fehler',
    'd4-unbekannt', 'd5', 'd7', 'd1b-exit', 'd1b-muell', 'd1b-leer',
    'd1b-form', 'd1b-typ', 'd1b-fehlend', 'd2-ueberlappung'))

# V2: 120 s je Quelle; V3-E19/B6: 21 Quellen, fünf zugleich, fünf Wellen, maximal 600 s Sammler.
V2, WELLEN = 120, 5
# V5/V15: echte Zeit, keine Browser-Uhr-Attrappe.
V5, V15 = 300, 60
# V13: höchstens drei Klammern; instabile Quelle bleibt offen.
V13 = 3
# V16/V18: 21 min 20 s Hart-Grenze für P-Test.
FRISCHE = 21 * 60 + 20
# Technische Bereitschaft 0,1 s pollen (Messwahl, keine Sollgrenze).
POLL = 0.1
# Cockpit-Skript ist mit ?v=<hash> versioniert (#2818): Praefix statt exakter URL.
COCKPIT_SKRIPT_SELEKTOR = 'script[src^="/assets/cockpit.js"]'
# Runde 5: 10 s Abtastung bei search-Fenstern von ca. 60 s laut
# resources.search.reset (GitHub REST rate-limit); mehrere Lesungen je Fenster.
# 60 s ist die Fensterbreite, kein Sammler-Abbruch: größere Messlücken sind
# nicht auswertbar. GET /rate_limit belastet search nicht (GitHub REST-Doku).
RATE_TAKT_S, SEARCH_FENSTER_S = 10, 60
KENNUNGEN = ('P-Z2', 'P-Ampel', 'P-Test', 'P-Z5', 'P-Ausfall', 'P-Treue',
             'P-Reload', 'P-Browser', 'P-145', 'P-Esc', 'P-Chip', 'P-gh-Last', 'P-Herzschlag', 'P-Routinen',
             'P-Mutation', 'P-Hinweise', 'P-LB')
PRUEFPLAN = {
    'P-LB': ('11.15.9(a)-(i): offene Zahlen/Zeilen, Balken, Tabellen, Raster, Frische, Fenster und Gestaltung',
             'unabhaengige Rohtext-/Ticket-Klammer A/B, Probe-Huellen und Edge bei 1600 px; Hoehenanker sind Messwerte'),
    'P-Hinweise': ('E19c/A3: 11.12(a)-(i), 11.14(l) Modell-/Paar-Gleichheit und (m) Zeilenzahl/Höhe, Ausfallisolation, 47/49 h, Teile/Chips aus glance.yml, lesende Quelle; (j)/(k) bleiben offen',
                   'echte Hinweis-Datei, Probe-Ablage, echter Sammler und Edge/Glance; fuenf Quelllaeufe, HTTP-Linkprobe'),
    'P-Routinen': ('E21: Zeilen, Abgleich, Ampel und Ausfall wie §8 P-Routinen',
                   'Karten-/Tafel-Klammer, KS_KARTE_SKRIPT, Probe-Hüllen und DOM; echte Orca-Schließung bleibt Messweg fehlt'),
    'P-Z2': ('Abweichung 0 für vier Kopfzahlen', 'V13: direkte Quelle A → Sammler → B → DOM'),
    'P-Ampel': ('Listen und handgerechnete Ampel gleich', 'V13: worker_tafel lage A/B, JSON und DOM'),
    'P-Test': ('Einträge/Lauf gleich; Alter ≤1280 s; CI-Laufzeit gleich A und Laufalter wächst', 'V13: Quarantänedatei/gh A/B, Hüllen und DOM; CI-Alter zweimal'),
    'P-Z5': ('0 Browser-/Python-Schreibaufrufe und 0 Schaltflächen mit Systemwirkung', 'statische Muster, getrennte Dateiarten; alle Schaltflächen mit Fund-/Handlerzeile und Einordnung'),
    'P-Ausfall': ('f1–f8: nur eigene Kacheln; vergessen bleibt bei Wiedervorlagen-Ausfall ok; bei Ausfall `halte`: nolese-Kasten ‚Zum Abhaken nicht lesbar‘, keine alten Zahlen/Zeilen; unabhängige Tafel bleibt sichtbar', 'Probe-Hüllen, Edge-DOM; f3 ≥120 s; f7 Exit/f8 echter V2-Hänger'),
    'P-Treue': ('12 Bereiche, Teile aus glance.yml', 'DOM zählen; Hans-Abnahme bleibt außerhalb der Zählung'),
    'P-Reload': ('a/c1/c2 und wachsende Uhr; BAUCH 305s/5s/75s', 'Edge, wirkliche V5/V15-Zeit, performance.timeOrigin'),
    'P-Browser': ('geänderter Wert im DOM gleich Probe-Quelle', 'DOM nach wirklichem Auto-Erneuern'),
    'P-145': ('N_F=N_erwartet; alle auf/zu; BAUCH load ≤5s', 'Zeilen aus Hüllen, DOM, jedes Fenster, Navigation Timing'),
    'P-Esc': ('alle Fenster Esc/Tab/Fokusrückkehr', 'jedes echte DOM-Fenster öffnen, Tastaturereignisse'),
    'P-Chip': ('Chips laut glance.yml alle an/aus, Auswahl nach manuell/auto gleich', 'DOM-Klicks, localStorage und Auswahl-DOM'),
    'P-Herzschlag': ('E18: Runner, Protokollzahlen gleich den Quellen (A=B); Ausfall-, Datei-, Zeilen-, Grenz-, Empfangs- und Färbefälle wie im Plan, nur eigene Kachel betroffen', 'echte Quelle gegen unabhängige Lesung; Attrappen über KS_GH_BIN/KS_ORCA_BIN/KS_ABLAGE_ORDNER nur im Probe-Ordner; DOM der Kachel'),
    'P-Mutation': ('E20: Kachel gleich der Tabelle aus `zeigen` (A = B, Abweichung 0); neun Ausfallfälle mit Grund und letzter guter Zahl, Verlauf-, Status-, Delta-, Fenster- und Alterfälle wie im Plan, 0 Schwellen, echter Holweg einmal (core <= 4, graphql <= 1, search = 0 nur unter Ruhe)', 'echte Quelle gegen `mutation_trend.py zeigen`; Attrappen über KS_GH_BIN/KS_COCKPIT_ORDNER nur im Probe-Ordner; DOM der Kachel'),
    'P-gh-Last': ('search=0; BAUCH core/graphql je ≤125', 'rate_limit vor/nach und alle 10 s während eines Sammler-Laufs; Abfragen belasten search nicht'),
}
LISTEN = (('routinen', 'routinen'), ('graph', 'laeufe'),
    ('tests_quarantaene', 'datei_zeilen'), ('tests_quarantaene', 'test_zeilen'),
    ('modelle', 'matrix'), ('hooks_skripte', 'hooks'), ('tickets', 'zuletzt'))
BEREICH1 = frozenset(('w_kpi', 'h_kpi', 'wv_kpi', 'hp_kpi', 'w_tab', 'hg_tab',
                      'hz_halt', 'hz_alter', 'hz_prot', 'wv_tab', 'wv_art'))


def halte_nicht_geschlossen(halte, tickets_roh):
    """P-Z2/P-LB: nur belegt CLOSED ausschliessen; Limit ist kein Beleg.

    500 entspricht dem lesenden Quellaufruf (11.15.9). Bei voller Liste
    oder ungueltiger Antwort gilt wie in der Anzeige: alle Zeilen zaehlen.
    """
    try:
        tickets = json.loads(tickets_roh)
    except (ValueError, TypeError):
        tickets = None
    lesbar = (isinstance(tickets, list) and len(tickets) < 500
              and all(isinstance(t, dict) and type(t.get('number')) is int
                      and t.get('state') in ('OPEN', 'CLOSED') for t in tickets))
    geschlossen = {t['number'] for t in tickets if t['state'] == 'CLOSED'} if lesbar else set()
    return {k: [z for z in halte[k] if z['nr'] not in geschlossen]
            for k in ('handgriffe', 'protokolle')}


def pid_bereit(pfad):
    """Zeilenende ist Publikationsmarker: auch ein Ziffernpraefix ist nicht bereit."""
    try:
        text = pfad.read_text(encoding='ascii')
    except FileNotFoundError:
        return None
    return int(text) if re.fullmatch(r'[1-9][0-9]*\n', text) else None


def fenster_erwartet(huellen):
    """W13: Top 5 plus die in glance.yml benannten Hinweisfenster."""
    for q, _ in LISTEN:
        if huellen[q]['daten'] is None:
            raise ValueError('P-145 ohne Daten nicht auswertbar: ' + q)
    # Quelle der Grenze 5: BAUPLAN W8 §2; te_quar teilt sie über beide Gruppen.
    quar = huellen['tests_quarantaene']['daten']
    return (HINWEISFENSTER + min(5, len(quar['datei_zeilen']) + len(quar['test_zeilen']))
            + sum(min(5, len(huellen[q]['daten'][k])) for q, k in LISTEN
                  if q != 'tests_quarantaene'))


def tabellensatz_messen(page):
    """W9 C/D: echte Browser-Geometrie bei 1600 px (Plan C Testgrenzen).

    Ellipse ist erlaubt: scrollWidth ist deshalb kein Ueberlauf-Beweis.
    Gemessen werden Zellhoehe und der geometrische Rand zur Kachel.
    Andere Fensterbreiten und Farbwirkung bleiben ungemessen.
    """
    return page.evaluate('''() => {
      const mehrzeilig = [], ueberlauf = [];
      let zellen = 0;
      document.querySelectorAll('.ber .tbl td').forEach(n => {
        const r = n.getBoundingClientRect();
        if (!r.width || !r.height) return;
        zellen++;
        const s = getComputedStyle(n), panel = n.closest('.teil').getBoundingClientRect();
        // 2 px = bestehende G1-Messtoleranz fuer Subpixel/Tabellenraender.
        // W12 E3: eine Pille ist ein eigener Inline-Block mit eigener
        // Schrift/Padding/Rand. Dessen EINZEILIGE Hoehe gehoert zur Zeile;
        // tatsaechliche Blockhoehe nicht verwenden (wuerde Umbruch erlauben).
        const inlineHoehen = [...n.parentElement.querySelectorAll('.pill')].map(p => {
          const ps = getComputedStyle(p);
          return parseFloat(ps.lineHeight) + parseFloat(ps.paddingTop) + parseFloat(ps.paddingBottom)
            + parseFloat(ps.borderTopWidth) + parseFloat(ps.borderBottomWidth);
        });
        // Tabellenzellen teilen sich die Zeilenhoehe. Auch eine kleinere
        // Ergebnis-Schrift erbt die EINZEILIGE Hoehe der Nachbarzellen.
        const zeilen = [...n.parentElement.cells].map(c => parseFloat(getComputedStyle(c).lineHeight));
        const zeile = Math.max(...zeilen, ...inlineHoehen);
        const hoehe = zeile + parseFloat(s.paddingTop) + parseFloat(s.paddingBottom) + 2;
        const id = n.closest('.teil').dataset.id;
        if (r.height > hoehe) mehrzeilig.push({id, text:n.textContent, ist:r.height, soll:hoehe});
        if (r.right > panel.right + 2 || r.left < panel.left - 2) ueberlauf.push({id, rechts:r.right, panel:panel.right});
      });
      return {breite:innerWidth, zellen, mehrzeilig, ueberlauf,
        kopf:[...document.querySelectorAll('.ber>summary .kz b')].map(n => getComputedStyle(n).fontSize)};
    }''')


def norm(text):
    # Text-Abruf und Quelldatei verwenden dieselben Zeilengrenzen, auch CRLF
    # und Unicode-Trenner; ein mehrzeiliger Eintrag bleibt genau ein Eintrag.
    return re.sub(r'seit \d+ min ohne Ablage-Zeile', 'seit N min ohne Ablage-Zeile',
                  re.sub(r'\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]', '\n', text))


def dom_text(text):
    return ' '.join(norm(text).split())


def kostenquellen(huelle, realkosten):
    """Beide Quellen unabhaengig: Ausfall bleibt je Konsument ein Befund."""
    kacheln, befunde = {}, {}
    for name, h, ids in (
            ('langfuse', huelle, {w['options']['teil'] for w in _TEILE
                                 if w.get('url', '').endswith('/langfuse.json')
                                 and (w['options'].get('fenster') or w['options'].get('bereich') == 7)}),
            ('realkosten', realkosten, REAL_IDS)):
        grund = ''
        if not isinstance(h, dict):
            grund = 'Hülle fehlt'
        elif h.get('schema') != 1:
            grund = 'Hülle nicht lesbar: Schema'
        elif h.get('zustand') != 'ok' or not isinstance(h.get('daten'), dict):
            fehler = h.get('fehler') or {}
            grund = 'Quelle nicht auswertbar: ' + str(fehler.get('text') or h.get('zustand') or 'Daten fehlen')
        elif name == 'langfuse' and h['daten'].get('angeschlossen') is False:
            # Nicht-Anschluss ist ein gueltiger Quellzustand, kein Zahlenblock.
            # Der regulaere DOM-Vergleich muss den Hinweis je Kachel nachweisen.
            kacheln.update({ident: dict(text='nicht angeschlossen', fehler='', zeilen=[])
                            for ident in ids})
        elif not isinstance(h['daten'].get('kacheln'), dict):
            grund = 'Quelle nicht auswertbar: Kacheln fehlen'
        else:
            for ident in ids:
                k = h['daten']['kacheln'].get(ident)
                if not isinstance(k, dict):
                    befunde[ident] = dict(ok=False, grund=name + ': Kachel fehlt')
                else:
                    kacheln[ident] = k
        if grund:
            befunde.update({ident: dict(ok=False, grund=name + ': ' + grund) for ident in ids})
    return kacheln, befunde


def langfuse_zahlen_vergleich(page, huelle, realkosten=None):
    """W9 G/Z2: sichtbare Texte/Originalwerte gegen jeden Quellblock.

    Keine Probe-Konstanten und kein stilles Auslassen fehlender Zahlen.
    Rechenregeln aus Rohzeilen werden separat in den Quelltests geprueft.
    """
    kacheln, befunde = kostenquellen(huelle, realkosten)
    def anzeige_text(text):
        # Bestehender G1-Vertrag cockpit.js kurzDatum: nur Datums-Schreibweise,
        # keine Zahlen-/Quote-Toleranz. Betrifft Tageslabels und Pruefstand.
        text = re.sub(r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?',
                      lambda m: f'{m[3]}.{m[2]}. {m[4]}:{m[5]}', text)
        return dom_text(re.sub(r'\b\d{4}-(\d{2})-(\d{2})\b', lambda m: f'{m[2]}.{m[1]}.', text))
    for ident, k in kacheln.items():
        if ident.startswith('rk_'):
            continue  # W13: anderer RK_KACHEL-Vertrag, nicht lf-zahlen.
        panel = page.locator('#p-' + ident)
        # Bereiche sind initial zugeklappt; textContent prueft auch B7,
        # ohne eine leere innerText-Antwort als Quellenfehler zu verwechseln.
        text = dom_text(panel.text_content())
        soll = 'nicht abgerufen: ' + k['fehler'] if k['fehler'] else k['text']
        zeilen = []
        for row in k['zeilen']:
            if 'fehler' in row:
                wert = 'nicht abgerufen: ' + row['fehler']
            elif 'wert' in row:
                wert = w8_text(row['wert'])
            else:
                wert = w8_text(row['anzahl'])
            zeilen.append(dom_text(row['name'] + ': ' + wert
                          + (f' (n {row["n"]})' if 'n' in row else '')))
        # W12 E3: Label/Wert strukturiert lesen, nicht den weggefallenen
        # Darstellungs-Doppelpunkt voraussetzen. Weiter dieselben Werte,
        # Zeilen und Reihenfolge pruefen; weder Tooltip noch Quelle als Ist.
        ist = [dom_text(s) for s in panel.locator('.ks-lf-werte>li').evaluate_all('''ns=>ns.map(n=>{
            // Zwei aktuelle Formen: strukturierter Bereich 7 und Bereich 12.
            if(!n.closest('[data-w12-werte]')) return n.textContent;
            const label=n.querySelector(':scope > .lw-l');
            const wert=n.cloneNode(true);wert.querySelector(':scope > .lw-l').remove();
            return label.textContent.trim()+': '+wert.textContent.trim();
        })''')]
        befunde[ident] = {'ok': anzeige_text(soll) in anzeige_text(text)
                          and list(map(anzeige_text, zeilen)) == list(map(anzeige_text, ist)),
                          'soll': [soll, *zeilen], 'ist': [text, *ist]}
    return befunde


def seitenzeilen(page, ident, seite=None):
    """W13 E6: sichtbare Zeilen einer Detailseite als "Name[ · Anbieter]: Wert"."""
    neu = None
    if seite is None and hasattr(page, 'context'):
        basis = urlsplit(page.url)
        if basis.scheme not in ('http', 'https'):
            # set_content hat keine Adresse: die Seiten prueft detailseiten_vollstaendig.
            return None
        seite = neu = page.context.browser.new_page()
        seite.goto(basis.scheme + '://' + basis.netloc + '/' + ident + '-detail',
                   wait_until='load', timeout=V2 * 1000)
        seite.locator('#p-' + ident).wait_for(state='attached', timeout=V2 * 1000)
    try:
        return [dom_text(s) for s in (seite or page).locator(
            '#p-' + ident + ' .detail-liste .dl-eintrag').evaluate_all('''ns=>ns.map(n=>{
                const t=s=>n.querySelector('summary '+s).textContent.trim();
                const name=t('.dl-name'), a=n.dataset.anbieter;
                return (a && !name.endsWith(' · '+a) ? name+' · '+a : name)+': '+t('.dl-wert');
            })''')]
    finally:
        if neu is not None:
            neu.close()


def fenster_werte_vergleich(page, huelle, realkosten=None, *, seiten=None):
    """W10 H3 / W13 E6: eigene Listen (Seite bzw. lf0-Fenster) exakt gegen die Quelle."""
    kacheln, fehler = kostenquellen(huelle, realkosten)
    befunde = {k: v for k, v in fehler.items() if k in REAL_IDS}
    for ident, feld in [('ke_woche', 'fenster_tage'), ('ke_modelle', 'fenster_modelle'), ('lf0', 'zeilen')]:
        if ident not in kacheln:
            continue
        k = kacheln[ident]
        if k['fehler']:
            befunde[ident] = {'ok': 'nicht abgerufen' in page.locator('#p-' + ident).text_content(), 'grund': k['fehler']}
            continue
        soll = [dom_text(r['name'] + ': ' + w8_text(r['wert'])) for r in k[feld]]
        if ident == 'lf0':
            ist = [dom_text(s) for s in page.locator('#m-' + ident + ' .ks-fenster-werte>li').all_text_contents()]
        else:
            ist = seitenzeilen(page, ident, (seiten or {}).get(ident))
            if ist is None:
                continue
        befunde[ident] = {'ok': soll == ist, 'soll': soll, 'ist': ist}
    return befunde


def w8_pfad(obj, pfad):
    """Kleine, explizite Lesemenge der Anzeige-Pfade; unbekannt bleibt ein Fehler."""
    if pfad.startswith('[') and pfad.endswith(']|@flatten'):
        return [v for p in pfad[1:-10].split(',') for v in w8_pfad(obj, p)]
    for key in pfad.split('.'):
        if key == '#':
            obj = len(obj)
        else:
            obj = obj[key]
    return obj


def w8_text(wert):
    if wert is None or wert == '':
        return 'Quelle liefert dazu nichts'
    if isinstance(wert, bool):
        return str(wert).lower()
    if isinstance(wert, float) and wert.is_integer():
        return str(int(wert))
    if isinstance(wert, (dict, list)):
        return json.dumps(wert, ensure_ascii=False, separators=(',', ':'))
    return dom_text(str(wert))


def w8_kv(row):
    # Wie zelle: technische W15-E5-Felder, Kurzzeilen-Anzeige gehoert #5201.
    return dom_text(' '.join(str(k) + ' ' + ('Original öffnen ↗' if k == 'url' and v
                                          else w8_text(v)) for k, v in row.items()
                            if k not in {'kurz_text', 'kurz_aktuell'}))


def w12_wort_soll(text):
    """Unabhängige E2-Anzeigeprojektion aus Plan/MAP, nie aus dem DOM-Tooltip."""
    woerter = {'true': 'ja', 'false': 'nein', 'laeuft': 'läuft', 'fehler': 'Fehler',
        'beendet': 'beendet', 'kein_termin_im_fenster': 'kein Termin',
        'nicht_messbar': 'nicht messbar', 'uebersprungen': 'übersprungen',
        'unbekannt': 'unbekannt', 'up': 'oben', 'down': 'unten'}
    if text in woerter:
        return woerter[text]
    m = re.fullmatch(r'.+ · letzter Lauf .+ · (fehler|bericht|eingeschränkt) · Exit (-?[0-9]+|None)', text)
    if m:
        return '● ' + {'fehler': 'Fehler', 'bericht': 'ok', 'eingeschränkt': 'eingeschränkt'}[m[1]] + ' · Exit ' + m[2]
    return text


def e13_markenwort_soll(roh):
    """Unabhängiger Prüfvertrag für Detail-Marken, nicht die Startseiten-Wortliste."""
    woerter = {'wartet-auf-hans': 'wartet auf Dich', 'laeuft': 'läuft',
        'halte-offen': 'Halt offen', 'geparkt': 'geparkt', 'idee': 'Idee',
        'dauer': 'Dauerticket', 'antrag-an-bot': 'Antrag an den Review-Bot',
        'rolle:planer': 'Rolle: Planer',
        'queued': 'in der Warteschlange', 'dequeued': 'aus der Warteschlange',
        'ks-burst': 'Vorrang in der Warteschlange',
        'dringlichkeit:d1': 'Dringlichkeit: eilt (D1)',
        'dringlichkeit:d2': 'Dringlichkeit: wertvoll (D2)',
        'dringlichkeit:d3': 'Dringlichkeit: kann warten (D3)',
        'grund:sperre': 'Halt: Sperre', 'grund:konflikt': 'Halt: Konflikt',
        'grund:landung': 'Halt: Landung', 'grund:ziel': 'Halt: Ziel',
        'grund:aktivierung': 'Halt: Aktivierung',
        'weg:schlank': 'Landeweg: schlank', 'weg:alt': 'Landeweg: alt'}
    if roh in woerter:
        return woerter[roh]
    for vorsatz, wort in (('notwendigkeit:', 'Notwendigkeit: '),
                          ('projekt:', 'Projekt: '), ('rebase:', 'Nachziehen: ')):
        if roh.startswith(vorsatz) and (vorsatz != 'notwendigkeit:' or roh.split(':')[1] in {'muss', 'soll', 'kann'}):
            return wort + roh[len(vorsatz):]
    return roh


def w12_meldung_soll(row):
    """E2 sieben Spalten, restlicher Originaltext steht im Zeilen-Tooltip.

    Meldungsdetails sind optionale Tokens im unstrukturierten Quelltext.
    Die leere Anzeige ist wie im Plan-Entwurf ein Strich, keine Messzahl.
    """
    teile = row['text'].split(' · ')
    felder = dict(t.split(': ', 1) for t in teile[1:] if ': ' in t)
    datei, _, funktion = felder.get('detail', '').partition('::')
    return [w12_wort_soll(row['art']), teile[0], felder.get('grund', '—'),
            datei if datei else '—', funktion if funktion else '—',
            felder.get('zeile', '—'), felder.get('vertrauen', '—')]


def w12_systemzeilen_soll(werte):
    """W12 Lauf12/E3: System-Listen sind Tabellen bereits vor dem Cockpit-JS.

    w12-listentabelle nimmt die Schluessel der ersten Quellzeile als
    Spaltenfolge; Kerne/GB behalten die zwei Dezimalstellen des Templates.
    Die Detailseite bleibt beim bisherigen vollstaendigen Rohtext-Vertrag.
    """
    if not werte:
        return []
    keys = list(werte[0])
    rows = []
    for r in werte:
        row = []
        for k in keys:
            if k in {'kerne', 'gb'}:
                text = f"{r[k]:.2f} " + ('Kerne' if k == 'kerne' else 'GB')
            else:
                text = w8_text(r[k])
            row.append(dom_text(w12_wort_soll(text) if k == 'lage' else text))
        rows.append(row)
    return rows


# W14 E11c: Detailseite ro_meld zeigt diese zwei Arten als Wort (glance.yml, Wortart "meldung"); Startseite nicht.
E7_MELDUNGSWORT = {'eingeschraenkt': 'Eingeschränkt', 'kein_ergebnis': 'Kein Ergebnis'}
# W14 E13 Runde 2 c: nur Detailseite gl_tab; die Startkachel bleibt roh.
E7_GRAPHWORT = {'ohne_ende_ungeprueft': 'ohne Ende, ungeprüft'}


def e7_zeilen_soll(ident, daten):
    """W14 E7: alle bisherigen Daten, unabhängig auf den nativen Listenvertrag projiziert."""
    def text(wert):
        if wert is None or wert == '':
            return 'Quelle liefert dazu nichts'
        return dom_text(str(wert).lower() if isinstance(wert, bool) else str(wert))
    def wort(wert):
        return w12_wort_soll(text(wert))
    def zeit(wert):
        if not wert:
            return text(None)
        try:
            return datetime.fromisoformat(wert).astimezone().strftime('%d.%m.%Y %H:%M')
        except ValueError:
            # Schema routinen.letzter_lauf ist Text: unlesbare Originale bleiben sichtbar statt Nullzeit.
            return text(wert)
    if ident == 'ro_alle':
        return [[text(r['welt']), text(r['name']), text(r['takt']), text(r['bot']), wort(r['zustand']),
                 wort(r['ergebnis']), zeit(r['naechster_lauf']), zeit(r['letzter_lauf']),
                 f'{r["dauer_ms"] / 1000:.0f} s' if r['dauer_ms'] is not None else text(None), text(r['grund'])]
                for r in daten['alle_routinen']]
    if ident == 'gl_tab':
        return [[text(r['welle']), '#' + str(r['ticket']) if r['ticket'] else text(None),
                 E7_GRAPHWORT.get(r['stand']) or wort(r['stand']),
                 zeit(r['juengster_start']), text(r['text']), text(r['quittungen']),
                 # E7-Nachbesserung: kein Ticket, kein Link (Vertrag „gl_tab ohne Ticket: E7_LEER als Text, kein Link“).
                 'https://github.com/Hans-Henschel/kalter-stern/issues/' + str(r['ticket']) if r['ticket'] else '']
                for r in daten['laeufe']]
    if ident == 'ro_meld':
        rows = [['fall', text(r['routine']), text(r['text']), zeit(r['seit'])] for r in daten['faelle']]
        rows += [['meldung', E7_MELDUNGSWORT.get(r['art']) or wort(r['art']), text(r['text'])]
                 for r in daten['handlungsbedarf'] if r['art'] != 'fall']
        for liste in ('ausgeblieben', 'nachgeholt', 'verspaetet_offen', 'laeuft'):
            rows += [['termin', liste, text(r)] for r in daten[liste]]
        if daten.get('faelle_gleich') is not True:
            rows += [['handlung', text(r['text'])] for r in daten['handlungsbedarf'] if r['art'] == 'fall']
        return rows
    faelle, termine, meldungen = {}, {}, {}
    for r in daten['faelle']:
        faelle.setdefault(r['routine'], []).append(dom_text(text(r['text']) + ' · ' + zeit(r['seit'])))
    for liste in ('ausgeblieben', 'verspaetet_offen', 'nachgeholt'):
        for r in daten[liste]:
            termine.setdefault(r.split(' · ', 1)[0], []).append(text(r))
    for r in daten['handlungsbedarf']:
        if daten.get('faelle_gleich') is not True or r['art'] != 'fall':
            meldungen.setdefault(r['text'].split(' · ', 1)[0], []).append(text(r['text']))
    return [[text(r['routine']), wort(r['status']), zeit(r['letzter_lauf']), wort(r['eingeschraenkt']),
             f'Letzte Meldung: {text(r["art"])} · Exit {text(r["exit"])}',
             f'Fälle: {len(faelle.get(r["routine"], []))}',
             ' '.join(termine.get(r['routine'], ['Quelle fehlt: Fällig seit (kein offener Fälligkeitseintrag)'])),
             ' '.join(faelle.get(r['routine'], [])), ' '.join(meldungen.get(r['routine'], []))]
            for r in daten['routinen']]


def e8_zeit(wert):
    """W14 E8: RFC3339-Zeitstempel in System-Ortszeit wie detail-e7-zeit; Nicht-ISO bleibt im Original."""
    if not wert:
        return 'Quelle liefert dazu nichts'
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})', wert):
        return datetime.fromisoformat(wert).astimezone().strftime('%d.%m.%Y %H:%M')
    return dom_text(wert)


def e8_zeilen_soll(ident, daten):
    """W14 E8: vollständige Quellprojektion der fünf Detailseiten am neuen Listen-Ort."""
    def text(wert):
        if wert is None or wert == '':
            return 'Quelle liefert dazu nichts'
        return dom_text(str(wert).lower() if isinstance(wert, bool) else str(wert))

    if ident == 'te_mut':
        rows = []
        for ziel in daten['ziele']:
            for r in ziel['eintraege']:
                zahlen = ['–' if r[k] is None else str(int(r[k])) for k in
                          ('mutanten', 'getoetet', 'ueberlebt', 'zeitueberschreitung', 'fehler')]
                dauer = '–' if r['dauer_s'] is None else format(r['dauer_s'], '.0f')
                rows.append([e8_zeit(r['datum']), dom_text(ziel['ziel']), dom_text(r['status']),
                             dom_text(r['quote_text']), dom_text(r['commit']), *zahlen,
                             dom_text(r['delta_text']), dauer])
        return rows
    if ident == 'te_quar':
        return ([['Datei', text(r['pfad']), text(r['grund']), text(r['wieder_rein_wenn']), '', '', '']
                 for r in daten['datei_zeilen']]
                + [['Einzeltest', text(r['pfad']), text(r['grund']), text(r['wieder_rein_wenn']),
                    text(r['test']), text(r['zustaendig']), text(r['bis'])]
                   for r in daten['test_zeilen']])
    if ident == 'te_ci':
        from urllib.parse import unquote
        return [[e8_zeit(r['zeit']), text(r['ergebnis']), text(r['titel']), unquote(r.get('url') or '')]
                for r in daten['laeufe']]
    if ident == 'sy_kenn':
        return [[text(r['laufwerk']), f'{r["frei_gb"]:.1f}'] for r in daten['laufwerke']]
    # E8 Nachtrag: auch Lage wird aus dem Original-Tooltip gelesen (up/down bleiben Rohwerte).
    return ([['Dienst', text(r['name']), text(r['lage']), text(r['info']), '', '']
             for r in daten['dienste']]
            + [['Prometheus-Auftrag', text(r['job']), text(r['lage']), text(r['info']),
                text(r['intervall']), w8_text(r['scrape_s'])]
               for r in daten['prometheus_jobs']])


def e10_zeilen_soll(optionen, huelle):
    """E10: vollständige Quelle; Original aus sichtbarem Wort-Tooltip, Zahl mit Einheit."""
    from collections import Counter
    rows = []
    for block in optionen['zb_bloecke']:
        for pfad in block['pfade']:
            if w8_pfad(huelle, pfad) is None:
                raise ValueError('Quellfeld fehlt: ' + pfad)
        quelle = w8_pfad(huelle, block['pfad'])
        namen = {}
        if block['typ'] == 'gruppen':
            werte = Counter('' if r.get(block['feld']) is None else str(r[block['feld']]) for r in quelle)
            if block.get('halt'):
                for r in quelle:
                    roh = str(r.get('halt') or '')
                    if r.get('halt_wort') and roh not in namen:
                        namen[roh] = 'Original: ' + roh + ' · ' + (r.get('halt_tipp') or '')
                hand = len(huelle['daten']['handgriffe'])
                if sum(werte.values()) or hand:
                    werte['Handgriffe'] = hand
        elif block['typ'] == 'zeilen':
            werte = [(str(r.get(block['feld']) or ''), r[block['wert']]) for r in quelle]
        else:
            werte = {str(k): v for k, v in quelle.items()
                     if not block.get('vorsatz') or str(k).startswith(block['vorsatz'])}
        for roh, n in (werte.items() if isinstance(werte, dict) else werte):
            zahl = f'{n:.2f}' if block['typ'] == 'zeilen' else str(n)
            einheit = block['ein'] if n == 1 else block['mehr']
            rows.append([block['id'], roh, dom_text(namen.get(roh, 'Original: ' + roh)), zahl + ' ' + einheit])
    return rows


def e10_kopf_soll(optionen, huelle):
    """Kopfzahlen separat aus vollständiger Quelle, nicht aus dem Balken-DOM."""
    out = {}
    for karte in optionen['zb_karten']:
        werte = [w8_pfad(huelle, pfad) for pfad in karte['pfade']]
        if any(v is None for v in werte):
            out[karte['feld']] = ['Bestand nicht ermittelt']
            continue
        typ = karte.get('typ')
        if typ == 'anzahl':
            n = sum(len(v) for v in werte)
        elif typ == 'summe':
            n = sum(w8_pfad(huelle, karte['pfad'].split('|')[0]).values())
        elif typ == 'marken':
            n = sum(v for k, v in huelle['daten']['marken_zaehlung'].items() if k.startswith(karte['vorsatz']))
        else:
            n = w8_pfad(huelle, karte['pfad'])
        einheit = karte.get('einzahl') if n == 1 and karte.get('einzahl') else karte.get('einheit')
        out[karte['feld']] = [str(n) + (' ' + einheit if einheit else '')]
    return out


def w8_zeilen_soll(widget, huellen, *, alle=False):
    """W8 §2: unabhängige Projektion der sichtbaren Top 5, keine Fensterzählung.

    Inhalt und Reihenfolge stammen aus der vollständigen Quell-Hülle. Die
    Detail-Prüfungen bleiben zusätzlich bestehen. Rang ohne Altersfeld bleibt
    Quellrang; keine neue Grenze auf der Detail-Seite.
    """
    o = widget['options']
    ident, art = o['teil'], o.get('art', 'werte')
    q = widget['url'].rsplit('/', 1)[-1].removesuffix('.json')
    huelle = huellen[q]
    rows = []
    if alle and o.get('zaehlbalken'):
        # E10: dieselben vollständigen Daten am Balken-Ort statt alter Tabelle/KV.
        return e10_zeilen_soll(o, huelle), 0
    if alle and ident in {'ro_tab', 'ro_meld', 'ro_alle', 'gl_tab'}:
        # E7: Vollständigkeit weiterhin über alle Daten, neuer DOM-Ort statt alter Tabelle/Facts.
        return e7_zeilen_soll(ident, huelle['daten']), 0
    if alle and ident in {'te_mut', 'te_quar', 'te_ci', 'sy_kenn', 'sy_dienste'}:
        # W14 E8: vollständige Quelle am neuen Listen-Ort; keine Zeilen oder Felder entfallen.
        return e8_zeilen_soll(ident, huelle['daten']), 0
    if alle and ident in {'hp_kpi', 'hz_prot', 'ht_tafel'}:
        # W14 E5: gleiche vollständige Quelle, unabhängig aus benannten
        # aufgeklappten Feldern statt alter Tabellen/KV-Zeilen lesen.
        from cockpit_quellen import HALT_KURZ
        daten = huelle['daten']
        zeilen = daten['handgriffe'] + daten['protokolle'] if ident == 'ht_tafel' else daten['protokolle']
        for i, r in enumerate(zeilen):
            # Auftrag 9b/10a: Quelllisten bestimmen die Zeilenart, nicht das
            # optionale Feld wahl. Handgriffe haben dieses Feld auch dann nicht,
            # wenn die Quelle es versehentlich mitliefert; Protokolle behalten
            # bei fehlendem Wert den bisherigen strengen Lueckensatz.
            ist_protokoll = ident != 'ht_tafel' or i >= len(daten['handgriffe'])
            def feld(wert):
                return dom_text(wert) if wert not in (None, '') else 'Quelle liefert dazu nichts'
            tage = r.get('alter_tage')
            alter = 'Alter unbekannt' if tage is None else 'heute' if tage == 0 else '1 Tag' if tage == 1 else f'{tage} Tage'
            status = {True: 'Ticket offen', False: 'Ticket geschlossen', None: 'Zustand unbekannt'}[r['ticket_offen']]
            halt = HALT_KURZ.get(r.get('halt'), (r.get('halt', ''), ''))[0]
            stellung = {'aus': 'vom Set', 'semi': 'vorläufig vom Set'}.get(r.get('stellung'), r.get('stellung', ''))
            zeile = [f"#{r['nr']}", feld(r.get('text', r.get('frage'))), feld(r.get('wahl')) if ist_protokoll else '',
                     alter, r['url'], status, dom_text(r.get('ticket_titel') or 'Titel nicht abrufbar'), halt,
                     'Original-Kommentar am Ticket öffnen ↗']
            if ident == 'ht_tafel':
                match = re.search(r'issuecomment-([0-9]+)', r['url'])
                zeile.append(dom_text(f'python scripts/halte_tafel.py abhaken --ticket {r["nr"]} --zeile {match[1] if match else ""} --wortlaut "…"'))
            else:
                zeile.extend([feld(r.get('rueckholweg')), stellung, r['url'].split('#')[0]])
            # Audit E5: sichtbare Kurzzeile und ihre Marke unabhängig aus der Quelle.
            roh = r.get('text', r.get('frage')) or ''
            kurz = r.get('kurz_text') or ''
            aktuell = r.get('kurz_aktuell') is True
            zeile.extend([dom_text(kurz if kurz and aktuell else roh or 'Quelle liefert dazu nichts'),
                          'Rohtext' if not kurz else 'Kurzfassung veraltet' if not aktuell else ''])
            # Auftrag 11: Nur die gemischte Tafel braucht die Zusatzspalte;
            # jede Zelle bleibt Text, der Protokollseiten-Vertrag unveraendert.
            if ident == 'ht_tafel':
                zeile.append('vorhanden' if ist_protokoll else 'nicht vorhanden')
            rows.append(zeile)
        return rows, 0
    if ident == 'ht_tafel':
        # W9-A/R3: Startseite liest beide Quellen; E5-Details sind oben behandelt.
        halte = huellen['halte']['daten']
        symbole = {'an': '✓', 'semi': '◐', 'aus': '○'}
        for r in huelle['daten']['stellungen']:
            # W12 E3 / umbau2.py Rang: Schalter, Stellung, Wofür, Herkunft.
            rows.append([r['schluessel'], symbole[r['stellung']] + ' ' + r['stellung'],
                         r['bezeichnung'], r['herkunft']])
        for r in halte['kurzliste']:
            unbekannt = ' Zustand unbekannt' if r['ticket_offen'] is None else ''
            rows.append([dom_text(f"#{r['nr']} · {r['art']} · {r['kurztext']}" + unbekannt)])
        return rows, halte['weitere']
    if ident == 'rb_bot':
        ent = huelle['daten']['entscheide']
        if not ent['lesbar']:
            return [], 0
        eintraege = ent['eintraege']
        if alle:
            for r in eintraege:
                rows.append([e8_zeit(r['zeit']), '#' + str(r['ticket']),
                             dom_text(r['gegenstand'] or r['antrag_id']),
                             dom_text(r['wort']), dom_text(r['antrag_id']), r['url']])
            return rows, 0
        gh_lesbar = huelle['daten']['github']['lesbar']
        for r in eintraege[:5]:
            zeit = datetime.fromisoformat(r['zeit'].replace('Z', '+00:00')).strftime('%d.%m. %H:%M')
            zusatz = ' · Ticket-Zustand nicht geprüft' if (not gh_lesbar and r['ticket_offen'] is None) else ''
            rows.append([dom_text(f"{r['gegenstand'] or r['antrag_id']} · {r['wort']} · {zeit} · #{r['ticket']}{zusatz}")])
        return rows, max(0, len(eintraege) - 5)
    # W14 E2: beide Handgriff-Details haben denselben vollständigen Lesevertrag.
    # Explizite Quellprojektion statt alter Tabellen-/Schlüsselbeschriftung;
    # Wortlaut, Vorgeschichte, Grund, Alter, Ticket, Zustand und Link bleiben Pflicht.
    if alle and ident in {'hg_tab', 'h_kpi'}:
        for r in huelle['daten']['handgriffe']:
            status = ('Ticket offen' if r.get('ticket_offen') is True else
                      'Ticket geschlossen' if r.get('ticket_offen') is False else 'Zustand unbekannt')
            tage = r.get('alter_tage')
            alter = ('Alter unbekannt' if tage is None else 'heute' if tage == 0
                     else '1 Tag' if tage == 1 else f'{tage} Tage')
            rows.append([f"#{r['nr']}", dom_text(r['text']), dom_text(r['warum_nur_hans']),
                         alter, dom_text(r['befehl']), r['url'], status,
                         'Original-Kommentar am Ticket öffnen ↗'])
    elif alle and ident in {'w_kpi', 'w_tab', 'wv_kpi', 'wv_tab'}:
        # W14 E4: gleiche Quellwerte, jetzt aus den benannten Volltextfeldern;
        # keine hidden-Suchmetadaten als Ersatz. Auch optionale Werte bleiben geprüft.
        def e4_feld(wert):
            # Unabhängiger Lesevertrag: leere Quellfelder nennen die Lücke;
            # die Stand-Notiz hat ihren eigenen Text. Keine DOM-Übernahme.
            return dom_text(wert) if wert not in (None, '', []) else 'Quelle liefert dazu nichts'

        for r in huelle['daten']['eintraege']:
            tage = r.get('alter_tage' if ident.startswith('w_') else 'tage_ueber')
            alter = ('Alter unbekannt' if tage is None else 'heute' if tage == 0 else '1 Tag' if tage == 1 else f'{tage} Tage')
            if ident.startswith('w_'):
                zeit = r.get('zuletzt_aktiv')
                # E4: unabhängig vom Go-Template in die System-Ortszeit umrechnen;
                # astimezone am Zeitpunkt berücksichtigt Sommer/Winter, kein fixer Versatz.
                zeit = datetime.fromisoformat(zeit).astimezone().strftime('%d.%m.%Y %H:%M') if zeit else ''
                rows.append([f"#{r['nr']}", dom_text(r['titel'] or ''), e4_feld(r.get('frage')),
                             dom_text(r.get('stand_notiz') or 'Keine Stand-Notiz am Ticket.'),
                             e4_feld(' '.join(r.get('marken') or [])), e4_feld(zeit), alter, r.get('url') or '',
                             # E9: zusätzlich Kurzzeile und Veraltet-Marke, kein Ersatz für den Volltitel.
                             dom_text(f"#{r['nr']} " + (r.get('kurz_text') if r.get('kurz_text') and r.get('kurz_aktuell') is True else r.get('titel') or '')),
                             'Kurzfassung veraltet' if r.get('kurz_text') and r.get('kurz_aktuell') is not True else ''])
            else:
                rows.append([dom_text(r.get('id') or ''), e4_feld(r.get('ausloeser')),
                             e4_feld(r.get('review')), e4_feld(r.get('datei')),
                             e4_feld(None if r.get('zeile') is None else str(r['zeile'])),
                             e4_feld(r.get('quelle')), alter])
    elif alle and ident in {'ti_zuletzt', 'vg_ideen', 'vg_liste'}:
        # W14 E6: gleiche vollständige Quelle, jetzt native Listeneinträge und Kopfkarten.
        # Jeder Volltext bleibt seinem Ticket zugeordnet; hidden-Metadaten zählen nicht.
        def e6_text(wert):
            return dom_text(wert) if wert not in (None, '', []) else 'Quelle liefert dazu nichts'

        def e6_zeit(wert):
            return datetime.fromisoformat(wert).astimezone().strftime('%d.%m.%Y %H:%M') if wert else e6_text(None)

        def e6_alter(wert):
            return e6_text(None) if wert is None else 'heute' if wert == 0 else '1 Tag' if wert == 1 else f'{wert} Tage'

        daten = huelle['daten']
        if ident == 'vg_liste':
            for f in o['felder']:
                if f.get('typ') != 'liste':
                    wert = w8_pfad(huelle, f['pfad'])
                    rows.append(['nicht ermittelt' if wert is None else str(wert), f['titel'], dom_text(f['grund'])])
        else:
            for r in daten['zuletzt' if ident == 'ti_zuletzt' else 'ideen']:
                kurz = r.get('kurz_text') or ''
                gueltig = r.get('kurz_aktuell') is True and bool(kurz)
                z = [f"#{r['nr']}", e6_text(r.get('titel')), r.get('url') or '',
                     kurz if gueltig else '',
                     'Kurzfassung veraltet' if kurz and r.get('kurz_aktuell') is False else '']
                if ident == 'ti_zuletzt':
                    kommentare = r.get('kommentare') or []
                    text = ' '.join(f"{e6_zeit(k.get('zeit'))} · {e6_text(k.get('autor'))} {e6_text(k.get('text'))}"
                                    for k in kommentare) if kommentare else e6_text(None)
                    z += [e6_zeit(r.get('zuletzt_aktiv')), ' '.join(e13_markenwort_soll(m) for m in r.get('marken', [])),
                          e6_text(r.get('text')), dom_text(text), dom_text(r.get('kommentare_hinweis') or '')]
                else:
                    z += [e6_alter(r.get('alter_tage')), e6_zeit(r.get('angelegt')), e6_alter(r.get('alter_tage'))]
                rows.append(z)
        # Hinweise und Sichtungsregel bleiben eigenständige sichtbare Pflichtangaben.
        if ident != 'ti_zuletzt':
            rows += [[dom_text(t)] for t in daten.get('hinweise', [])]
            if ident == 'vg_ideen':
                rows.append([dom_text(o['hinweis']), 'https://github.com/Hans-Henschel/kalter-stern/issues/2618'])
    elif alle and ident in {'ho_tab', 'sk_tab', 'mo_matrix', 'le_dienste'}:
        # E9: dieselben vollständigen Felder am aufgeklappten Listen-Ort; Kopfzahlen separat.
        # Zustände werden wie E8 am Original-Tooltip der sichtbaren Zelle gelesen, nicht aus Suchattributen.
        for r in w8_pfad(huelle, o['reihe']):
            z = []
            for f in o['felder']:
                v = r.get(f['pfad'])
                z.append(dom_text(' '.join(map(str, v)) if isinstance(v, list) and v else
                                  'Quelle liefert dazu nichts' if v in (None, '', []) else w8_text(v)))
            if ident == 'ho_tab':
                kurz = r.get('kurz_text') or ''
                gueltig = bool(kurz) and r.get('kurz_aktuell') is True
                # E10: nur die Kurzzeile ist bereinigt; Volltext oben bleibt original.
                z += [dom_text((kurz if gueltig else r.get('zweck') or 'Quelle liefert dazu nichts').replace('**', '').replace('`', '')),
                      'Kurzfassung veraltet' if kurz and not gueltig else '']
            rows.append(z)
    elif alle and ident == 'mo_hinweis':
        # E10: auch Modellbalken, nicht nur Paare, gehören zum vollständigen Bestand.
        for gruppe in huelle['daten']['gruppen']:
            for m in gruppe['modelle']:
                rows.append([dom_text(m['modell']), dom_text(f'{m["prozent"]:.0f} % · {m["k"]}/{m["n"]} · [{m["von"] * 100:.0f}–{m["bis"] * 100:.0f}]')])
        for p in huelle['daten']['paare']:
            rows.append([dom_text(f'{p["satz"]} schwächer: {p["schwaecher"]["treffer"]}'
                                  f' · stärker: {p["staerker"]["treffer"]}')])
    elif art == 'tabelle':
        daten = list(w8_pfad(huelle, o['reihe']))
        sortierung = {'w_tab': ('alter_tage', True), 'hg_tab': ('alter_tage', True),
                      'hz_prot': ('alter_tage', False), 'wv_tab': ('tage_ueber', True),
                      'gl_tab': ('juengster_start', True), 'ro_tab': ('letzter_lauf', True)}
        if ident in sortierung:
            feld, reverse = sortierung[ident]
            daten.sort(key=lambda r: r.get(feld) or 0 if feld in {'alter_tage', 'tage_ueber'}
                       else r.get(feld) or '', reverse=reverse)
        if ident == 'sk_tab':
            daten.sort(key=lambda r: r.get('zweck') == 'Zweck nicht dokumentiert')
        for row in daten:
            zellen = []
            for f in o['felder']:
                v = row.get(f['pfad'])
                if ident == 'mo_matrix' and f['pfad'] == 'rollen':
                    # #5536: sechs Punkte-Spalten einschliesslich Code-Review.
                    # Unabhaengige Projektion direkt aus den Quell-Rollen;
                    # E9: der Detailfall wird vorher vollständig projiziert; hier nur Startseiten-Punkte.
                    text = ''.join('●' if rolle in v else '–' for rolle in
                                   ('pruefung', 'bau', 'bau-aufsicht', 'recon', 'routing', 'code-review'))
                elif f.get('typ') == 'liste':
                    text = ' '.join(map(str, v or []))
                elif f['pfad'] in {'nr', 'ticket'} and v is not None and v != '':
                    text = '#' + str(v)
                else:
                    text = w8_text(v)
                if not alle and f['pfad'] in {'status', 'stand', 'lage', 'oben', 'eingeschraenkt'}:
                    text = w12_wort_soll(text)
                zellen.append(dom_text(text))
            rows.append(zellen)
            if alle:
                for feld in o.get('details', []):
                    # K7: Zusatz bleibt beim Hauptdatensatz (inkl. Kennung),
                    # nicht als unabhängiges Element der Multimenge.
                    rows[-1].append(dom_text(feld['titel'] + ': ' + w8_text(row.get(feld['pfad']))))
    elif ident == 'ro_alle':
        # W12 E3: Uebersicht nach Rang, Ergebnis zuletzt; Detail bleibt E21.
        felder = o['detail_felder'] + o['details'] if alle else o['lesbar_spalten']
        for row in huelle['daten']['alle_routinen']:
            zellen = []
            for f in felder:
                wert = w8_text(row.get(f['pfad'])) if row.get(f['pfad']) not in (None, '') else '–'
                if f['pfad'] == 'dauer_ms' and row['dauer_ms'] is not None:
                    wert = f"{row['dauer_ms'] / 1000:.0f} s"
                if not alle and f['pfad'] in {'zustand', 'ergebnis'}:
                    wert = w12_wort_soll(wert)
                zellen.append(dom_text(wert))
            rows.append(zellen)
    elif art == 'tickets':
        # Aufrufsuche E6: art=tickets hat nur ti_zuletzt; alle=True wird oben projiziert.
        for row in sorted(huelle['daten']['zuletzt'], key=lambda r: r['zuletzt_aktiv'], reverse=True):
            rows.append(['#' + str(row['nr']), row['zuletzt_aktiv'],
                         dom_text(row['titel']), dom_text(' '.join(w12_wort_soll(m) for m in row['marken']))])
    elif art == 'gruppen':
        daten = w8_pfad(huelle, o['reihe'])
        feld = o['gruppe']
        gruppen = list(dict.fromkeys(r.get(feld) for r in daten))
        if ident == 'hz_alter':
            gruppen.sort(key=lambda v: v or 0, reverse=True)
        rows = [[w8_text(g), str(sum(r.get(feld) == g for r in daten))] for g in gruppen]
        if ident == 'hz_halt':
            rows.append(['Handgriffe', str(len(huelle['daten']['handgriffe']))])
    elif art == 'quarantaene':
        rows = [[w8_kv(r) if alle else dom_text(r['pfad'] + ' · ' + r['grund'])]
                for g in o['gruppen'] for r in w8_pfad(huelle, g['pfad'])]
    elif art == 'einordnung':
        rows = [[dom_text(k + ': ' + str(v))] for g in o['gruppen']
                for k, v in huelle['daten']['marken_zaehlung'].items() if re.search(g['muster'], k)]
    else:
        # Kennzahl-Kacheln haben keine Listen; deren Zahlenverträge bleiben separat.
        for f in o.get('felder', []) + o.get('zusatz', []):
            typ = f.get('typ')
            if typ not in {'liste', 'zeilen', 'objekt'}:
                continue
            value = w8_pfad(huelle, f['pfad'])
            if typ == 'objekt':
                # W14 E8: optionale Objekte (z. B. te_ci.letzter_aussagekraeftiger = null) sind leer, kein Absturz.
                if isinstance(value, dict):
                    rows.extend([[str(k), 'Original öffnen ↗' if alle and k == 'url' and v else w8_text(v)] for k, v in value.items()])
            elif not alle and ident in {'sy_top5', 'sy_kenn'} and typ == 'zeilen':
                rows.extend(w12_systemzeilen_soll(value))
            elif not alle and ident == 'vg_ideen' and f['pfad'] == 'daten.ideen':
                # W12 Lauf13/E3: Nr, Alter, Titel; URL bleibt eigener Linkvertrag.
                rows.extend([[dom_text(w8_text(r[k])) for k in ('nr', 'alter_tage', 'titel')]
                             + [r['url']] for r in value])
            elif not alle and ident == 'ro_meld' and f['pfad'] == 'daten.handlungsbedarf':
                rows.extend([list(map(dom_text, w12_meldung_soll(r))) for r in value])
            else:
                rows.extend([[w8_kv(r) if typ == 'zeilen' else w8_text(r)] for r in value])
    # Auch Tabellen-Zusatzlisten teilen das Budget; keine fünf je Unterliste.
    # E4: Zusatzzahlen sind in den Kopf umgezogen, keine Listen-Datensätze.
    # Der echte Kopf wird in detailseiten_vollstaendig separat abgeglichen.
    if (art in {'tabelle', 'gruppen', 'tickets', 'quarantaene', 'einordnung'}
            and not (alle and ident in {'w_kpi', 'w_tab', 'wv_kpi', 'wv_tab', 'ti_zuletzt'})):
        for f in o.get('zusatz', []):
            v = w8_pfad(huelle, f['pfad'])
            if f.get('typ') == 'objekt':
                if isinstance(v, dict):
                    rows.extend([[str(k), 'Original öffnen ↗' if alle and k == 'url' and x else w8_text(x)] for k, x in v.items()])
            elif f.get('typ') == 'zeilen':
                if not alle and ident == 'sy_dienste':
                    rows.extend(w12_systemzeilen_soll(v))
                else:
                    rows.extend([[w8_kv(r)] for r in v])
    return (rows, 0) if alle else (rows[:5], max(0, len(rows) - 5))


def w8_zeilen_gleich(widget, huellen, ist, weitere):
    soll, rest = w8_zeilen_soll(widget, huellen)
    return ist == soll and weitere == rest


def w8_g1_text(text, label=''):
    """Unabhängige R1/R3/R4/R6-Anzeigeprojektion; Volltext bleibt Detailvertrag."""
    from decimal import Decimal, ROUND_HALF_UP
    text = dom_text(text)
    voll = text
    # G2 R10: unabhängig aus der Quelle abgeleiteter sichtbarer Plaintext.
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'\*\*|`+', '', text)
    text = re.sub(r'(^|\s)#{2,6}\s*', r'\1', text)
    if text in {'Quelle liefert dazu nichts', 'Zweck nicht dokumentiert'}:
        return '—'
    text = re.sub(r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?',
                  lambda m: f'{m[3]}.{m[2]}. {m[4]}:{m[5]}', text)
    text = re.sub(r'\b\d{4}-(\d{2})-(\d{2})\b', lambda m: f'{m[2]}.{m[1]}.', text)
    if re.search(r'hülle|skript|pfad|datei|beleg', label, re.I):
        match = re.search(r'''([^/\\\s"']+\.(?:sh|py|md|json|jsonl|yml))(?=["'\s:]|$)''', voll)
        if match:
            return match[1]
    if re.fullmatch(r'-?\d+(?:\.\d+)?', text) and label.lower() not in {'nr', 'ticket'}:
        zahl = Decimal(text)
        stellen = 1 if re.search('gb', label, re.I) else 0 if re.search('prozent|percent|%|cpu|gesamt-last', label, re.I) else 0 if zahl == int(zahl) else 1
        wert = zahl.quantize(Decimal(10) ** -stellen, rounding=ROUND_HALF_UP)
        # DOM-Projektion normalisiert alle Leerraumarten, einschließlich R3 U+202F.
        return dom_text(format(wert, f',.{stellen}f').replace(',', '\u202f').replace('.', ','))
    return text


def w8_g2_label(text):
    """R9: Quellschlüssel in Kategorienbeschriftungen, keine Datenwert-Umdeutung."""
    namen = {'review_faellig': 'Review fällig', 'messweg_fehlt': 'Messweg fehlt',
             'review_fehlt': 'Review fehlt', 'review_unlesbar': 'Review unlesbar',
             'ohne_ende_ungeprueft': 'Ohne Ende (ungeprüft)',
             'ausloeser_fehlt': 'Auslöser fehlt', 'messweg_unlesbar': 'Messweg unlesbar',
             'messweg_ungemessen': 'Messweg ungemessen'}
    if text in namen:
        return namen[text]
    return text.replace('_', ' ').capitalize() if re.fullmatch(r'[a-zäöü]+(?:_[a-zäöü0-9]+)+', text) else text


def w8_g1_zeilen_soll(widget, huellen, *, budget=5):
    """G1 migriert die Start-Anzeige, nie die vollständigen Detail-Verträge."""
    o = widget['options']
    ident, art = o['teil'], o.get('art', 'werte')
    q = widget['url'].rsplit('/', 1)[-1].removesuffix('.json')
    h = huellen[q]
    alt, rest = w8_zeilen_soll(widget, huellen)
    if ident == 'ht_tafel':
        return alt, rest  # W9-A: eigene Darstellung, keine G1-Kuerzung/Top-5 auf Schalter.
    if ident == 'rb_bot':
        # B6: .rb-liste läuft im Browser durch formregeln (kurzDatum/lesetext).
        return [[w8_g1_text(v) for v in row] for row in alt], rest
    if art in {'tabelle', 'tickets', 'gruppen', 'quarantaene'} or ident == 'ro_alle':
        labels = [f['titel'] for f in o.get('felder', [])]
        if ident == 'ro_alle':
            labels += ['Dauer', 'Grund']
        if art == 'tickets':
            labels = ['Ticket', 'Zuletzt aktiv', 'Titel', 'Marken']
        if art == 'gruppen':
            labels = [o['gruppentitel'], 'Anzahl']
        basis_widget = dict(widget, options=dict(o, zusatz=[]))
        basis, _ = w8_zeilen_soll(basis_widget, huellen)
        rows = [[w8_g1_text(v, labels[i] if i < len(labels) else '') for i, v in enumerate(row)] for row in basis]
        if art == 'gruppen':
            rows = [[w8_g2_label(row[0]), *row[1:]] for row in rows]
        if o.get('zusatz'):
            zusatz_widget = dict(widget, options=dict(o, art='werte', felder=[]))
            weitere, _ = w8_g1_zeilen_soll(zusatz_widget, huellen, budget=max(0, 5 - len(basis)))
            rows.extend(weitere)
        return rows, rest
    if art == 'einordnung':
        return [[w8_g2_label(key), wert] for row in alt for key, wert in [row[0].rsplit(': ', 1)]], rest
    rows = []
    gesehen = 0
    # Dieselbe feste Grenze 5 wie W8 §2, aber eigener Quell-/Formabgleich.
    for feld in o.get('felder', []) + o.get('zusatz', []):
        typ = feld.get('typ')
        if typ not in {'liste', 'zeilen', 'objekt'}:
            continue
        wert = w8_pfad(h, feld['pfad'])
        if typ == 'objekt':
            paare = list(wert.items())[:max(0, budget - gesehen)] if isinstance(wert, dict) else []
            gesehen += len(paare)
            if paare and all(isinstance(v, (int, float)) and not isinstance(v, bool) for _, v in paare):
                rows.extend([[w8_g2_label(str(k)), w8_g1_text(w8_text(v), str(k))] for k, v in paare])
            elif paare:
                rows.append([w8_g1_text('Original öffnen ↗' if k == 'url' and v else w8_text(v), str(k)) for k, v in paare])
        else:
            auswahl = wert[:max(0, budget - gesehen)]
            gesehen += len(auswahl)
            if ident == 'sy_top5':
                for r in auswahl:
                    key, unit = ('kerne', 'Kerne') if 'kerne' in r else ('gb', 'GB')
                    rows.append([r['gruppe'], w8_g1_text(f'{r[key]:.2f}', unit) + ' ' + unit])
            elif ident == 'ro_meld' and feld['pfad'] == 'daten.handlungsbedarf':
                # E2-Tabelle wird vom JS weder gekürzt noch umbeschriftet.
                rows.extend([list(map(dom_text, w12_meldung_soll(r))) for r in auswahl])
            elif typ == 'zeilen':
                keys = list(dict.fromkeys(k for r in auswahl for k in r))
                if ident == 'vg_ideen':
                    keys = ['nr', 'alter_tage', 'titel']
                for r in auswahl:
                    row = [w8_g1_text('Original öffnen ↗' if k == 'url' and r.get(k) else w8_text(r.get(k)), k) for k in keys]
                    if ident == 'sy_dienste':
                        # W12 Lauf12/E2: Prometheus-Jobs sind jetzt Template-
                        # Tabellen mit wort-Pillen; JSON/Details bleiben roh.
                        row = [w12_wort_soll(v) if k == 'lage' else v
                               for k, v in zip(keys, row, strict=True)]
                    if ident == 'vg_ideen':
                        # K11: Original-Ziel aus der Quelle, nicht nur Linkvorhandensein.
                        row.append(r.get('url') or '')
                    rows.append(row)
            else:
                for v in auswahl:
                    text = w8_text(v)
                    match = re.fullmatch(r'(.+):\s*(\d+)', text)
                    rows.append([match[1], match[2]] if match else [w8_g1_text(text)])
    return rows, rest


def routine_namen():
    from worker_werte import WorkerFehler, lesen
    try:
        from worker_tafel import werkstatt_wurzel
        return {r['routine'] for r in json.loads(lesen('zeitplan.json', wurzel=werkstatt_wurzel()))['routinen']}
    except WorkerFehler as exc:
        raise ValueError('Vollstaendigkeit nicht messbar: ' + str(exc)) from exc


def routine_kopf(zeile, namen):
    return any(zeile.startswith(n + ' · ') for n in namen)


def ampel_mehrdeutig(daten, namen):
    """E212: JSON nur auf zitierte Kopfzeilen prüfen, niemals daraus zählen."""
    return [f'Eintrag {i}, Zeile {j}: {z}'
            for i, e in enumerate(daten['handlung'], 1)
            for j, z in enumerate(e['text'].splitlines()[1:], 2)
            if routine_kopf(z, namen) or z in ('HANDLUNGSBEDARF', 'AUSGEBLIEBEN', 'VERSPÄTET (NICHT BESTÄTIGT)', 'LÄUFT')]


def ampel_text(text, namen=None):
    """Unabhängige E4-Handrechnung aus dem Text, nicht aus dessen JSON-Ampel."""
    listen = {k: [] for k in ('handlungsbedarf', 'ausgeblieben', 'verspaetet_offen', 'laeuft')}
    koepfe = dict(zip(('HANDLUNGSBEDARF', 'AUSGEBLIEBEN', 'VERSPÄTET (NICHT BESTÄTIGT)', 'LÄUFT'), listen))
    gruppe = None
    if namen is None:
        namen = routine_namen()
    zeilen = text.splitlines()
    # lage_text hängt Status-Zeilen und Hinweise an. Vom echten Footer rückwärts
    # abtrennen; dieselben Wörter innerhalb eines Eintrags bleiben Folgezeilen.
    if zeilen and zeilen[-1].startswith('Rest-Risiko:'):
        zeilen.pop()
        while zeilen and (zeilen[-1].startswith(('OFFEN · ', 'HINWEIS · ')) or
                re.search(r' · letzter Lauf .* · Exit |^\S+ · noch nie gelaufen$', zeilen[-1])):
            zeilen.pop()
    for z in zeilen:
        if z in koepfe:
            gruppe = koepfe[z]
        elif z.startswith('Fall bearbeitet? Schließen mit `python scripts/worker_tafel.py fall-erledigt '):
            gruppe = None
        elif gruppe == 'handlungsbedarf':
            if routine_kopf(z, namen):
                listen[gruppe].append(norm(z))
            elif listen[gruppe]:
                listen[gruppe][-1] += '\n' + norm(z)
            else:
                raise ValueError('P-Ampel: Eintrag ohne Routine-Kopf: ' + z)
        elif any(z.startswith(p) for p in ('Fall bearbeitet?', 'HINWEIS', 'Kein Handlungsbedarf',
                    'OFFEN', 'Rest-Risiko:')) or re.search(r' · letzter Lauf .* · Exit |^\S+ · noch nie gelaufen$', z):
            gruppe = None
        elif gruppe is not None and z:
            listen[gruppe].append(norm(z))
    rot = any(re.match(r'^\S+ · (?:FEHLER|gestartet, kein Ergebnis) · ', z.splitlines()[0])
              for z in listen['handlungsbedarf'])
    ampel = 'rot' if rot else ('gelb' if any(listen[k] for k in
              ('handlungsbedarf', 'ausgeblieben', 'verspaetet_offen')) else 'gruen')
    return {'listen': listen, 'ampel': ampel}


def ampel_abgleich(rechnung, tafel, karte):
    """E21: unabhaengige Handrechnung; niemals die Quellen-Ampel uebernehmen."""
    def minute(iso):
        t = datetime.fromisoformat(iso.replace('Z', '+00:00'))
        if t.utcoffset() is None:
            raise ValueError('P-Ampel: Termin ohne Zone')
        return t.astimezone(timezone.utc).replace(second=0, microsecond=0)
    belegt = set()
    if karte['zustand'] == 'gelesen' and karte['routinen'] is not None:
        belegt = {(r['name'], minute(t['termin'])) for r in karte['routinen'] if 'termine' in r
                  for t in r['termine'] if t['zustand'] == 'nachgeholt'}
    liste = rechnung['listen']['verspaetet_offen']
    if len(liste) != len(tafel['verspaetet_offen_termine']):
        raise ValueError('P-Ampel: Tafel-Termine nicht parallel zur Textliste')
    listen = dict(rechnung['listen'])
    listen['verspaetet_offen'] = [z for z, t in zip(liste, tafel['verspaetet_offen_termine'])
        if (t['routine'], minute(t['faellig'])) not in belegt]
    ampel = ('rot' if rechnung['ampel'] == 'rot' else 'gelb' if any(listen[k] for k in
             ('handlungsbedarf', 'ausgeblieben', 'verspaetet_offen')) else 'gruen')
    return dict(listen=listen, ampel=ampel)


def wertung(hart, messbefunde):
    return {'status': ('unvollständig' if any(str(b).startswith(
                       ('Offen: P-Routinen (', 'Messweg fehlt: P-Routinen ('))
                       for b in messbefunde) else 'bestanden') if hart else 'verfehlt',
            'komplett': bool(hart and not messbefunde), 'messbefunde': messbefunde}


def messwerte(k, m):
    """Nur Messgrößen; Quelltexte und DOM-Zeilen bleiben ohne Kürzung in roh.json.

    V13: A/B werden vollständig verglichen, erst die Beleg-Ausgabe zählt die
    Listen. V9: Rohbelege bleiben im eigenen _runtime-Ausgabeort. Keine Kappe.
    """
    if k == 'P-Ampel':
        return {'ampel_A': m['A']['ampel'], 'ampel_B': m['B']['ampel'], 'kopf': m['kopf'],
            'A_gleich_B': m['A'] == m['B'], 'dom_listen': m['dom_listen'],
            **({'frische': m['frische']} if 'frische' in m else {}),
            'listen': {name: {'A': len(werte), 'B': len(m['B']['listen'][name]),
                'datei': len(m['datei_listen'][name]), 'dom': len(m['dom_ist'][name]),
                'datei_gleich_A': m['datei_listen'][name] == werte,
                'dom_gleich_A': m['dom_ist'][name] == [dom_text(e) for e in werte]}
                for name, werte in m['A']['listen'].items()}}
    if k == 'P-Test':
        return {**{f: m[f] for f in ('alter_s', 'dom_ci', 'dom_quarantaene',
                    'datei_ci_gleich', 'datei_quar_gleich')},
            **({'ci_alter': m['ci_alter']} if 'ci_alter' in m else {}),
            'ci_zaehlung': m['ci']['zaehlung'],
            'quarantaene_zeilen': len(m['quarantaene']['datei_zeilen']) + len(m['quarantaene']['test_zeilen']),
            'quarantaene_dom_zeilen': len(m['quarantaene_dom_zeilen']),
            **{f: m[f] for f in ('quarantaene_roh_anzahl', 'quarantaene_defekte_anzahl',
                'quarantaene_anzahl_gleich', 'quarantaene_defekte_sichtbar') if f in m}}
    if k == 'P-Ausfall':
        return [{'fall': r['fall'], 'ok': r['ok'],
            'kacheln': len(r['kacheln']),
            'rot': sum(n['rot'] for n in r['kacheln']),
            'gelb': sum(n['gelb'] for n in r['kacheln']),
            **{f: r[f] for f in ('vergessen_zustand', 'unabhaengige_werte_gleich',
                'datei_fehlt', 'fehler_art_dom', 'andere_verfaerbt', 'ohne_alter', 'tafel') if f in r}}
            for r in m]
    if k == 'P-Esc':
        return {'N_F': m['N_F'], 'fenster_gemessen': len(m['fenster']),
            'erfuellt': {f: sum(f in r and bool(r[f]) for r in m['fenster'])
                for f in ('fokus', 'tab', 'ruecktab', 'zu', 'zurueck')}}
    if k == 'P-Chip':
        c = m['chip']
        return {'chips': len(c['chips']),
            'erfuellt': {f: sum(bool(r[f]) for r in c['chips']) for f in ('um', 'sicht', 'zurueck')},
            'auswahl_nach_reload_gleich': c['auswahl'] == c['nach_reload'],
            'auswahl_nach_auto_gleich': c['auswahl'] == m['nach_auto'],
            'dom_nach_reload_gleich': sorted(json.loads(c['auswahl'])) == c['dom_nach_reload'],
            'dom_nach_auto_gleich': sorted(json.loads(c['auswahl'])) == m['dom_auto']}
    if k == 'P-Z5':
        return m  # (c): vollständige Liste mit Fund-/Handlerzeilen und Einordnung.
    # Die übrigen Prüfungen liefern bereits Messwerte (Zeiten, Zahlen, Zustände),
    # keine Quell-/DOM-Listen. Vollständig erhalten, nie nach Größe abschneiden.
    return m


def kurzergebnis(obj, rohdatei):
    """Serialisierungs-Vertrag für Einzel- und Gesamtbeleg; Urteil unverändert."""
    kurz = {k: v for k, v in obj.items() if k not in ('messung', 'pruefungen')}
    kurz['rohdatei'] = str(rohdatei)
    if 'pruefungen' in obj:
        kurz['pruefungen'] = [kurzergebnis(r, rohdatei) for r in obj['pruefungen']]
    else:
        k = obj['kennung']
        kurz['soll'], kurz['messweg'] = PRUEFPLAN[k]
        if 'messung' in obj:
            kurz['messung'] = messwerte(k, obj['messung'])
    return kurz


def beleg_verdichten(pfad):
    """Vorhandenen versionierten Beleg verlustfrei nach _runtime auslagern.

    Nur Darstellung ändern: Zeit, Code-Hash und Urteile stammen aus dem alten
    Lauf, nicht aus dem jetzt laufenden Prüfer. Kein neuer Messlauf behauptet.
    """
    from cockpit_erzeuger import atomar
    pfad = pfad.resolve()
    basis = ROOT / 'docs/belege/cockpit_w3'
    rel = pfad.relative_to(basis)
    obj = json.loads(pfad.read_text(encoding='utf-8'))
    if 'rohdatei' in obj:
        raise ValueError('Beleg bereits verdichtet: ' + str(pfad))
    rohdatei = ROOT / '_runtime/w3/belege/vortest-roh' / rel
    rohdatei.parent.mkdir(parents=True, exist_ok=True)
    atomar(rohdatei, json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    kurz = kurzergebnis(obj, rohdatei.relative_to(ROOT).as_posix())
    atomar(pfad, json.dumps(kurz, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    return kurz


def reload_hart(starts, mess, alter_ok):
    """V5: Navigation ANFORDERN und Wert EINTRETEN getrennt beurteilen.

    c1 muss vor dem nächsten periodischen Termin anfordern; c2 darf vor
    seinem ersten V5-Termin keine Navigation anfordern. Kein 5-s-Hartlimit:
    der DOM-Wert darf bis 2×V5 nach dem Schließen brauchen (§2/§8).
    """
    if not alter_ok or not all(k in mess for k in ('a', 'c1', 'c2')):
        return False
    nav = mess['navigationen']
    if not nav['c1'] or not nav['c2']:
        return False
    close = mess['c1_close_epoch']
    return (mess['c1_vor_close_origin'] == starts['c1']
        and close <= nav['c1'][0] < starts['c1']/1000 + 2*V5
        and nav['c2'][0] >= starts['c2']/1000 + V5
        and mess['a']['seit_load_s'] <= 2*V5
        and mess['c2']['seit_load_s'] <= 2*V5
        and mess['c1']['epoch'] - close <= 2*V5)


def quar_dom_gleich(quar, zeilen):
    """§8 P-Test: jedes Feld jeder Zeile, keine bloße Pfad-Teilstringsuche."""
    erwartet = quar['datei_zeilen'] + quar['test_zeilen']
    return [{k: dom_text(v) for k, v in e.items()} for e in erwartet] == zeilen


def ampel_dom_gleich(erwartet, fakten):
    """Exakte Listen, einschließlich leerer Listen und ihrer Zuordnung."""
    titel = {'handlungsbedarf': 'Handlungsbedarf', 'ausgeblieben': 'Ausgeblieben',
             'verspaetet_offen': 'Verspätet, nicht bestätigt', 'laeuft': 'Läuft'}
    ist = {}
    form_ok = True
    for k, name in titel.items():
        feld = fakten[name]
        form_ok = form_ok and not (feld['texte'] if k == 'handlungsbedarf' else feld['zeilen'])
        ist[k] = ([dom_text(e['text']) for e in feld['zeilen']] if k == 'handlungsbedarf'
                  else [dom_text(e) for e in feld['texte']])
    soll = {k: [dom_text(e) for e in v] for k, v in erwartet.items()}
    if fakten.get('e7'):
        # E7: Handlungsbedarf ist auf Meldungen/Fälle aufgeteilt; Quellreihenfolge ist dort keine Anzeigeordnung.
        # Identität und Mehrfachheit bleiben vollständig geprüft; Termine behalten ihre Quellfolge.
        from collections import Counter
        return (form_ok and Counter(ist['handlungsbedarf']) == Counter(soll['handlungsbedarf'])
                and all(ist[k] == soll[k] for k in soll if k != 'handlungsbedarf')), ist
    return form_ok and ist == soll, ist


def ci_dom_gleich(ci, fakten):
    """V12/§8: Zählung, jeder Lauf samt URL, jüngster aussagekräftiger Lauf."""
    ortszeit = bool(fakten.get('e8'))
    def zelle(e):
        return {k: (e8_zeit(v) if ortszeit and k == 'zeit' else dom_text(str(v))) for k, v in e.items()}
    # W14: fehlende Ist-Felder sind ein Fehlbefund (z. B. Ausfallansicht),
    # keine Voraussetzung für einen anderen DOM-Zweig und keinen KeyError.
    zahl = fakten.get('Zehn Läufe (V12)', {}).get('objekt')
    letzter = fakten.get('Jüngster abgeschlossener nicht übersprungener Lauf', {})
    letzter_ok = (letzter.get('wert') == 'Quelle liefert dazu nichts' if ci['letzter_aussagekraeftiger'] is None
                  else letzter.get('objekt') == zelle(ci['letzter_aussagekraeftiger']))
    links = fakten.get('Läufe und Links', {})
    return (zahl == zelle(ci['zaehlung']) and letzter_ok
            and links.get('texte') == []
            and links.get('zeilen') == [zelle(r) for r in ci['laeufe']])


def code_stand():
    # V9: Prüfer und alle direkt ausgeführten Produkt-/Darstellungsdateien binden.
    pfade = [ROOT / p for p in ('scripts/cockpit_erzeuger.py', 'scripts/cockpit_quellen.py',
        'scripts/worker_tafel.py', 'tools/cockpit/pruefen_e15.py', 'tools/cockpit/glance.yml')]
    pfade.extend(p for p in (ROOT / 'tools/cockpit/assets').rglob('*') if p.is_file())
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pfade)}


def historie(belege):
    """Alle archivierten Haupt- UND Teil-Ergebnisse, auch verfehlte/offene."""
    zeilen = ['## Frühere Läufe (unverändert archiviert)', '',
              '| Ergebnis-Datei | Ergebnis | Ursache / Messbefunde |', '|---|---|---|']
    for p in sorted(belege.rglob('ergebnis.json')):
        rel = p.relative_to(belege)
        if rel.parts[0] not in ('archiv', 'ausfall-nachpruefung') and not rel.parts[0].startswith('wiedervorlagen-fix'):
            continue
        obj = json.loads(p.read_text(encoding='utf-8'))
        results = obj['pruefungen'] if 'pruefungen' in obj else [obj]
        status = '; '.join(f"{r['kennung']}: {r['status']}" for r in results)
        gruende = [r['grund'] for r in results if 'grund' in r]
        gruende.extend(str(r['messbefunde']) for r in results if r.get('messbefunde'))
        for r in results:
            if r['status'] == 'verfehlt':
                gruende.append(r['kennung'] + ': ' + json.dumps(r.get('messung'), ensure_ascii=False))
        # Rohmessungen bleiben in der verlinkten Datei; keine langen DOM-Kopien im Bericht.
        grund = '; '.join(gruende) if not any(r['status'] == 'verfehlt' for r in results) else 'Verfehlung: Einzelwerte/Ursache in verlinkter Rohdatei; ' + '; '.join(r['grund'] for r in results if 'grund' in r)
        ort = p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p)
        zeilen.append(f"| `{ort}` (lokal, nicht versioniert) | {status} | {grund.replace('|', '/').replace(chr(10), ' ')} |")
    return zeilen


def rate_delta(a, b, ende=None):
    deltas = {}
    for k in ('core', 'graphql', 'search'):
        if (k == 'search' and ende is not None and ende >= a[k]['reset']
                and b[k]['reset'] > a[k]['reset']):
            # Runde 5: schon aufsummierte Fenster bleiben erhalten; nach einem
            # belegten Reset ist used der Verbrauch des neuen Fensters.
            deltas[k] = b[k]['used']
            continue
        # GitHub gibt bei unbenutztem search einen wandernden reset=jetzt+60
        # zurück. Vor Ablauf des ALTEN reset kann kein Zähler verborgen sein.
        unbenutzt = (k == 'search' and a[k]['used'] == b[k]['used'] == 0
                     and ende is not None and ende < a[k]['reset'])
        if (a[k]['reset'] != b[k]['reset'] and not unbenutzt) or b[k]['used'] < a[k]['used']:
            raise ValueError('Rate-Limit-Eimer zurückgesetzt: ' + k)
        deltas[k] = b[k]['used'] - a[k]['used']
    return deltas


def rate_verlauf(messungen):
    """Fensterweise Differenzen; kein über 60 s unbeobachtetes Fenster grün."""
    if len(messungen) < 2:
        raise ValueError('search: Anfangs-/Endmessung fehlt; nicht auswertbar')
    delta = dict.fromkeys(('core', 'graphql', 'search'), 0)
    for (ta, a), (tb, b) in pairwise(messungen):
        if tb - ta > SEARCH_FENSTER_S:
            raise ValueError(f'search: Messlücke {tb - ta:.1f} s > '
                             f'{SEARCH_FENSTER_S} s Fenster; nicht auswertbar')
        for k, wert in rate_delta(a, b, tb).items():
            delta[k] += wert
    return delta


def minuten(text):
    m = re.fullmatch(r'vor (?:(\d+) h )?(\d+) min', text)
    if not m:
        raise ValueError('Alterstext ungültig: '+text)
    return int(m[2]) + (int(m[1])*60 if m[1] else 0)


def ohne_alter(kacheln):
    return bool(kacheln) and all(n['keine'] and n['alter_anzahl'] == 0 for n in kacheln)


def unabhaengige_werte(daten):
    """f7/f8: Quell-Isolation messen, nicht das Weiterlaufen der Uhr.

    §4/V19: Alter ist abgeleitet und darf während des echten V2-Hängers
    eine Tagesgrenze überschreiten. Identität, Anzahl und Inhalte bleiben
    verglichen; nur Wiedervorlagen-Folgefelder und Alterswerte entfallen.
    Konsument: ausfall_wiedervorlagen; Regression test_cockpit_pruefen.
    """
    if isinstance(daten, dict):
        return {k: unabhaengige_werte(v) for k, v in daten.items()
                if k not in ('faellige_wiedervorlagen', 'hinweise',
                             'alter_tage', 'aelteste_idee_tage')}
    if isinstance(daten, list):
        return [unabhaengige_werte(v) for v in daten]
    return daten


# E8c-3: strukturell begrenzter lokaler Eingabeweg, keine Artefakt-Hashes.
Z5_ABO_AKTIONEN = frozenset(('preis', 'erstpreis', 'ende', 'absagen', 'weiter', 'neu',
                            'aufladung', 'keine', 'zuruecknehmen'))
Z5_ABO_KNOEPFE = frozenset(('sichern', 'zu', 'auf', 'doppelja', 'weiter',
                           'keine', 'neu', 'absagen', 'undo', 'verlauf', 'monat'))


# Code-Stueck bzw. Stueck im Vorlagen-Text (Rueckstriche). Ein „//“ oder ein
# Anfuehrungszeichen darin ist Inhalt, kein Kommentar und kein Zeichenketten-Beginn.
JS_CODE = re.compile(r'''(?P<kommentar>//[^\n]*|/\*[\s\S]*?\*/)'''
                     r'''|'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"'''
                     # Regex-Literal nur dort, wo keine Division stehen kann.
                     r'''|(?<=[(,=:!&|?;{}\[>])[ \t]*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/'''
                     r'''|[\s\S]''')
JS_VORLAGE = re.compile(r'\\[\s\S]|\$\{|[\s\S]')


def js_ohne_kommentare(js):
    """Entfernt nur Kommentare; auch in verschachtelten ${…}-Ausdruecken."""
    aus, ebenen, i = [], [0], 0  # None: Vorlagen-Text; Zahl: offene { im Code
    while i < len(js):
        tiefe = ebenen[-1]
        m = (JS_VORLAGE if tiefe is None else JS_CODE).match(js, i)
        stueck, i = m[0], m.end()
        if tiefe is not None and m['kommentar']:
            continue
        if stueck == '`':
            if tiefe is None:
                ebenen.pop()
            else:
                ebenen.append(None)
        elif tiefe is None and stueck == '${':
            ebenen.append(0)
        elif tiefe is not None and stueck == '{':
            ebenen[-1] += 1
        elif tiefe is not None and stueck == '}':
            if tiefe:
                ebenen[-1] -= 1
            elif len(ebenen) > 1:
                ebenen.pop()
        aus.append(stueck)
    return ''.join(aus)


def z5_abo_ausnahme(root):
    """Einzige Z5-Ausnahme: feste Adresse, Aktionen, Knoepfe und ein fetch.

    Kommentare und andere inhaltsneutrale Aenderungen brauchen keine Freigabe.
    Dynamische Knoepfe/Aktionen und alternative Netzwege sind nicht erlaubt.
    Die Python-Aktionsliste wird als AST gelesen, nie als Text ausgefuehrt.
    """
    try:
        js = (root / 'tools/cockpit/assets/abo_eingabe.js').read_text(encoding='utf-8')
        yml = (root / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
        dienst = (root / 'scripts/cockpit_abo_dienst.py').read_text(encoding='utf-8')
        baum = ast.parse(dienst)
        aktionen = next(n.value for n in baum.body if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == 'AKTIONEN' for t in n.targets))
        namen = {ast.literal_eval(k) for k in aktionen.keys}
        # Keine nachtraegliche Erweiterung, auch nicht per Subskript/update().
        aktion_mutationen = [n for n in ast.walk(baum)
            if isinstance(n, ast.Name) and n.id == 'AKTIONEN' and isinstance(n.ctx, ast.Store)]
        indizierte_mutationen = [n for n in ast.walk(baum)
            if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name)
            and n.value.id == 'AKTIONEN' and isinstance(n.ctx, (ast.Store, ast.Del))]
        methoden_mutationen = [n for n in ast.walk(baum)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name) and n.func.value.id == 'AKTIONEN']
        schreibaufrufe = [n for n in ast.walk(baum) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
            and n.func.value.id == 'rk' and n.func.attr == 'ausfuehren']
        # Nur Kommentare entfernen, Zeichenketten bleiben erhalten (auch URLs).
        js = js_ohne_kommentare(js)
        # Jede Schreibweise des Attributs: Gross/klein, Leerraum, ', " oder ohne.
        knoepfe = {''.join(w) for w in re.findall(
            r'''data-act\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>'"`]+))''', js, re.I)}
        kopf = '<script src="/assets/abo_eingabe.js?v=@@ABO_JS_V@@" data-dienst="http://127.0.0.1:@@ABO_PORT@@" defer></script>'
        # DIENST endet ohne Schraegstrich: nur feste Pfade, sonst waere ein
        # fremder Host moeglich („@…“). Neben der Definition keine andere Nutzung.
        feste_aufrufe = re.findall(r'''(?<!function )\bruf\(\s*(?:'/stand'\s*\)|'/eingabe'\s*,\s*koerper\s*\))''', js)
        return (len(aktion_mutationen) == 1 and not indizierte_mutationen
            and len(re.findall(r'\basync function ruf\(pfad, koerper\) \{', js)) == 1
            and len(re.findall(r'\bruf\b', js)) == len(feste_aufrufe) + 1
            and not re.search(r'\bpfad\s*(?:[-+*/%&|^?]{1,3})?=(?!=)', js)
            and not methoden_mutationen and len(schreibaufrufe) == 1
            and len(re.findall(r'\bfetch\b', js)) == 1
            and len(re.findall(r'fetch\s*\(', js)) == 1
            and len(re.findall(r'\bmethod\s*:', js)) == 1
            and "fetch(DIENST + pfad," in js and "method: 'POST'" in js
            and "const DIENST = document.currentScript.dataset.dienst;" in js
            and len(re.findall(r'\bDIENST\s*=(?!=)', js)) == 1
            and not re.search(r'XMLHttpRequest|sendBeacon|WebSocket|EventSource|<form\b', js, re.I)
            # Adressen, die der Browser selbst abruft: Bild, Fenster, Attribut, CSS.
            and not re.search(r'\bImage\b', js)
            and not re.search(r'\b(?:src|href)\s*\+?=(?!=)|\burl\s*\(', js, re.I)
            and not re.search(r'\bwindow\s*\.\s*open\b|(?<![\w.$])open\s*\(', js)
            and not re.search(r'\beval\s*\(|\bFunction\s*\(|\bimport\s*\(', js)
            and all(re.fullmatch(r'''\s*(['"])(?:p|section|details)\1\s*''', arg)
                    for arg in re.findall(r'createElement\s*\(([^)]*)\)', js))
            and all(re.fullmatch(r'''\s*(['"])(?!data-act\1|type\1|src\1|href\1)[a-z-]+\1\s*''', arg)
                    for arg in re.findall(r'setAttribute\s*\(([^,]*),', js))
            and not re.search(r'\blocation(?:\s*\.\s*(?:href|host|hostname|protocol))?\s*=|\blocation\s*\.\s*(?:assign|replace)\s*\(', js)
            and not re.search(r'\.dataset\s*\.\s*act\s*=(?!=)', js)
            and not re.search(r'''\[\s*['"](?:createElement|setAttribute|fetch|src|href|open)['"]\s*\]''', js)
            and knoepfe == Z5_ABO_KNOEPFE
            and namen == Z5_ABO_AKTIONEN
            and yml.count(kopf) == 1 and yml.count('data-dienst=') == 1)
    except (OSError, ValueError, SyntaxError, StopIteration, AttributeError):
        return False


# W18 E2: die gelesenen Ansichts-Knöpfe der Leitstand-Seite. Jede Quellzeile ist wortgleich an
# genau eine wortgleiche Handler-Zeile derselben Datei gebunden; jede Abweichung bleibt ein Fund.
Z5_LEITSTAND_KNOEPFE = (
    ("element('button', {type: 'button', 'data-ls': 'zeile', 'data-nr': i.nr, title: i.titel}, markiert(i.titel))),",
     "else if (aktion === 'zeile') oeffnen(Number(b.dataset.nr));", 'Initiative aus der Tabelle öffnen'),
    ("return element('button', {type: 'button', class: 'li', 'data-ls': 'liste', 'data-nr': i.nr, title: i.titel},",
     "else if (aktion === 'liste') oeffnen(Number(b.dataset.nr));", 'Initiative aus der Seitenspalte öffnen'),
    ("? element('button', {type: 'button', class: 'li', 'data-ls': 'verbindung', 'data-nr': nr, title: da.get(nr).titel},",
     "else if (aktion === 'verbindung') oeffnen(Number(b.dataset.nr));", 'Verbundene Initiative öffnen'),
    ("element('button', {type: 'button', id: 'ls-zurueck', class: 'btn', 'data-ls': 'zurueck'}, '← zurück (Esc)'),",
     "else if (aktion === 'zurueck') zurueck();", 'Zurück zur Übersicht'),
    ("element('button', {type: 'button', class: 'name', 'data-ls': 'umschalten', 'data-id': reglerId(r), title: name + ': auf 100 oder 0'}, name),",
     "else if (aktion === 'umschalten') umschalten(b.dataset.id);", 'Regler auf 100 oder 0'),
    ("r.frei ? element('button', {type: 'button', 'data-ls': 'entfernen', 'data-id': reglerId(r), 'aria-label': 'Regler ' + r.name + ' entfernen'}, '✕') : null),",
     "else if (aktion === 'entfernen') entfernen(b.dataset.id);", 'Eigenen Regler entfernen'),
    ("element('button', {type: 'button', id: 'ls-dazu', class: 'btn', 'data-ls': 'dazu'}, 'als Regler dazu'),",
     "if (aktion === 'dazu') dazu();", 'Suchwort als Regler (Browser-Speicher)'),
    ("element('button', {type: 'button', id: 'ls-vorgabe', class: 'btn', 'data-ls': 'vorgabe'}, 'zurück auf Vorgabe'))),",
     "else if (aktion === 'vorgabe') zurVorgabe();", 'Regler auf Vorgabe (Browser-Speicher)'),
    ("root.addEventListener('click', klick);",
     "root.addEventListener('click', klick);", 'Klicks am Seitenrahmen: Ansicht umstellen'),
    # W18 E4: Ordnung und Filter der Abnahme-Seite.
    ("const ordnung = (wert, text) => element('button', {type: 'button', id: 'ls-ab-o-' + wert, class: 'btn', 'data-ls': 'ab-ordnung', 'data-wert': wert, 'aria-pressed': String(s.o === wert)}, text);",
     "else if (aktion === 'ab-ordnung') abOrdnung(b.dataset.wert);", 'Abnahme-Seite ordnen (Browser-Speicher)'),
    ("const zeigen = wert => element('button', {type: 'button', id: 'ls-ab-z-' + wert, class: 'btn', 'data-ls': 'ab-zeigen', 'data-wert': wert, 'aria-pressed': String(!s.aus.includes(wert))}, wert);",
     "else if (aktion === 'ab-zeigen') abZeigen(b.dataset.wert);", 'Zustand ein-/ausblenden (Browser-Speicher)'),
    ("const nur = (wert, an, text, grund) => element('button', {type: 'button', id: 'ls-ab-n-' + wert, class: 'btn', 'data-ls': 'ab-nur', 'data-wert': wert, 'aria-pressed': String(an), 'aria-disabled': grund === null ? null : 'true', title: grund}, text);",
     "else if (aktion === 'ab-nur') abNur(b.dataset.wert);", 'Nur teils / wartet zeigen (Browser-Speicher)'),
)


def z5_funde(root):
    browser = re.compile(r'fetch\s*\(|XMLHttpRequest|sendBeacon|<form\b|\bmethod\s*:', re.I)
    python = re.compile(
        r'\bgh[\s\"\x27,]+issue[\s\"\x27,]+(?:comment|edit|close|create|label)\b|'
        r'\bgh[\s\"\x27,]+api[^\n]*(?:-X|--method)[\s\"\x27,]+(?:POST|PUT|PATCH|DELETE)\b|'
        r'(?:urlopen|Request|requests\.(?:post|put|patch|delete))\([^\n]*(?:data\s*=|method\s*=\s*[\x27\"](?:POST|PUT|PATCH|DELETE))', re.I)
    funde = {'browser_konfiguration': [], 'python': [], 'schaltflaechen': [], 'schaltflaechen_mit_wirkung': []}
    abo_ok = z5_abo_ausnahme(root)
    abo_pfad = root / 'tools/cockpit/assets/abo_eingabe.js'
    if abo_pfad.exists() and not abo_ok:
        funde['browser_konfiguration'].append('E8c: lokales Eingabefeld ausserhalb der eng gebundenen Z5-Ausnahme')
    # Gelesene Handler: nur Darstellung/Navigation und lokaler Browser-Speicher.
    # Unbekannte Treffer bleiben laut ungeprüft und verfehlen (c), nie automatisch grün.
    gelesen = (
        # W14 E2: vier neue Ansichts-Knöpfe und ihre zwei gelesenen Handler.
        # Eng an Klasse/Bindungszeile: unbekannte Knöpfe bleiben ungeprüft.
        ('<button type="button" class="dl-ansicht"', "bedienung.querySelectorAll('.dl-ansicht').forEach(b => b.addEventListener", 'Detail-Ansicht umstellen'),
        ('<button type="button" class="dl-alle"', "bedienung.querySelectorAll('.dl-alle').forEach(b => b.addEventListener", 'Detail-Volltexte auf-/zuklappen'),
        ("bedienung.querySelectorAll('.dl-ansicht').forEach(b => b.addEventListener", "bedienung.querySelectorAll('.dl-ansicht').forEach(b => b.addEventListener", 'Detail-Ansicht umstellen'),
        ("bedienung.querySelectorAll('.dl-alle').forEach(b => b.addEventListener", "bedienung.querySelectorAll('.dl-alle').forEach(b => b.addEventListener", 'Detail-Volltexte auf-/zuklappen'),
        ('<button type="button" class="x"', "if (x) { dashboard.toggle", 'Browser-Auswahl entfernen'),
        ("element('button', 'pre'", 'if (pre) dashboard.preset', 'Browser-Auswahl voreinstellen'),
        ("element('button', 'btn'", "katbtn.addEventListener('click'", 'Katalog ein-/ausklappen'),
        ("element('button', 'chip'", 'if (chip) { dashboard.toggle', 'Browser-Auswahl umschalten'),
        ("katbtn.addEventListener('click'", "katbtn.addEventListener('click'", 'Katalog ein-/ausklappen'),
        ("d.addEventListener('click'", "d.addEventListener('click'", 'Navigation/Fenster und Browser-Auswahl'))
    js = root / 'tools/cockpit/assets/cockpit.js'
    handler = js.read_text(encoding='utf-8').splitlines() if js.exists() else []
    knopf = re.compile(r'<button\b|[Ee]lement\(\s*[\x27"]button[\x27"]|onclick\b|addEventListener\(\s*[\x27"]click[\x27"]')
    ls_js = root / 'tools/cockpit/assets/leitstand.js'
    ls_zeilen = [z.strip() for z in ls_js.read_text(encoding='utf-8').splitlines()] if ls_js.exists() else []
    for p in (root / 'tools/cockpit').rglob('*'):
        if p.suffix in ('.js', '.css', '.yml', '.yaml', '.html'):
            if abo_ok and p == abo_pfad:
                funde['schaltflaechen'].append({'fundstelle': str(p.relative_to(root)) + ':1',
                    'zeile': 'E8c-3: strukturell feste data-act-Liste',
                    'handler': ['abo_eingabe.js::klick/senden -> cockpit_abo_dienst.py::speichern'],
                    'einordnung': 'Einzige freigegebene lokale Abo-Eingabe (Z5-Ausnahme)'})
                continue
            for n, z in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
                if browser.search(z):
                    funde['browser_konfiguration'].append(f'{p.relative_to(root)}:{n}: {z}')
                if knopf.search(z) and p == ls_js:
                    hs = [(i, s, art) for quelle, h, art in Z5_LEITSTAND_KNOEPFE
                          if quelle == z.strip() and ls_zeilen.count(quelle) == 1
                          for i, s in enumerate(ls_zeilen, 1) if s == h]
                    ok = len(hs) == 1
                    row = {'fundstelle': f'{p.relative_to(root)}:{n}', 'zeile': z,
                           'handler': [f'tools/cockpit/assets/leitstand.js:{i}: {s}' for i, s, _ in hs],
                           'einordnung': hs[0][2] if ok else 'ungeprüft; Wirkung nicht ausgeschlossen'}
                    funde['schaltflaechen'].append(row)
                    if not ok:
                        funde['schaltflaechen_mit_wirkung'].append(row)
                elif knopf.search(z):
                    klassifikation = [(h, art) for muster, h, art in gelesen if muster in z]
                    hs = [(i, s, art) for h, art in klassifikation for i, s in enumerate(handler, 1) if h in s]
                    ok = len(hs) == 1 and p.relative_to(root).as_posix() in (
                        'tools/cockpit/assets/cockpit.js', 'tools/cockpit/glance.yml')
                    row = {'fundstelle': f'{p.relative_to(root)}:{n}', 'zeile': z,
                           'handler': [f'tools/cockpit/assets/cockpit.js:{i}: {s}' for i, s, _ in hs],
                           'einordnung': hs[0][2] if ok else 'ungeprüft; Wirkung nicht ausgeschlossen'}
                    funde['schaltflaechen'].append(row)
                    if not ok:
                        funde['schaltflaechen_mit_wirkung'].append(row)
    for name in ('cockpit_erzeuger.py', 'cockpit_quellen.py', 'cockpit_leitstand.py', 'cockpit_review_bot.py'):
        p = root / 'scripts' / name
        for n, z in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            if python.search(z):
                funde['python'].append(f'{p.relative_to(root)}:{n}: {z}')
    return funde


class Probe:
    def __init__(self, ziel, belege):
        self.ziel, self.belege = ziel.resolve(), belege.resolve()
        erlaubt = (ROOT / '_runtime/w3/probe').resolve()
        if not self.ziel.is_relative_to(erlaubt) or self.ziel == erlaubt:
            raise ValueError('V9: eigener Unterordner von _runtime/w3/probe erforderlich')
        if not self.belege.is_relative_to((ROOT / '_runtime/w3/belege/e15').resolve()):
            raise ValueError('Belege außerhalb des eigenen Ausgabeorts')
        if os.environ.get('KS_ABLAGE_ORDNER'):
            raise ValueError('V9: KS_ABLAGE_ORDNER muss ungesetzt sein')
        self.env = dict(os.environ, KS_COCKPIT_ORDNER=str(self.ziel), KS_COCKPIT_PORT='8081',
                        PYTHONIOENCODING='utf-8', GH_PROMPT_DISABLED='1', GH_PAGER='cat')
        self.env.pop('KS_ABLAGE_ORDNER', None)
        self.ergebnisse = {}
        self.stand = code_stand()

    def meta(self):
        return {'code_sha256': self.stand, 'probe': str(self.ziel), 'cwd': str(ROOT)}

    def speichern(self, k, name, obj):
        p = self.belege / k / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if name == 'ergebnis.json':
            obj = dict(obj, **self.meta())
            rohtext = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n'
            # V9: unveränderlicher Rohbeleg; Archivieren eines Ergebnisses oder
            # ein späterer Lauf darf dessen Verweis nicht auf neue Daten lenken.
            rohdatei = self.belege / 'rohdaten' / (hashlib.sha256(rohtext.encode('utf-8')).hexdigest()+'.json')
            rohdatei.parent.mkdir(parents=True, exist_ok=True)
            self.ce.atomar(rohdatei, rohtext)
            obj = kurzergebnis(obj, rohdatei.relative_to(ROOT).as_posix())
        if isinstance(obj, str):
            self.ce.atomar(p, obj)
        else:
            self.ce.atomar(p, json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

    def ergebnis(self, k, hart, messung, messbefunde=()):
        obj = dict(kennung=k, zeit=datetime.now(timezone.utc).isoformat(),
                   messung=messung, **wertung(hart, list(messbefunde)))
        self.ergebnisse[k] = obj
        self.speichern(k, 'ergebnis.json', obj)
        print(json.dumps({k:v for k,v in obj.items() if k != 'messung'}, ensure_ascii=True), flush=True)

    def aufruf(self, args, k, name, budget=V2):
        beginn = time.time()
        p = subprocess.run(args, cwd=ROOT, env=self.env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding='utf-8', timeout=budget, **verborgen_kwargs())
        self.speichern(k, name + '.json', {'args': args, 'exit': p.returncode,'beginn_epoch':beginn,'ende_epoch':time.time(),
                        'stdout': p.stdout, 'stderr': p.stderr})
        p.check_returncode()
        return p.stdout

    def huellen(self):
        return {q: json.loads((self.ziel / 'assets/daten' / (q + '.json')).read_text(encoding='utf-8'))
                for q in (*self.ce.QUELLEN, 'tafel')}

    def sammler(self, name):
        self.aufruf([sys.executable, 'scripts/cockpit_erzeuger.py', *self.ce.QUELLEN],
                     'P-gh-Last', name, WELLEN * V2 + V2)
        # W9-A: fuer die isolierte E15-Probe auch den unabhaengigen Einstieg
        # einmal fahren; der Gesamtlauf selbst schreibt weiterhin nie tafel.json.
        self.aufruf([sys.executable, 'scripts/cockpit_erzeuger.py', '--tafel'],
                     'P-gh-Last', name + '-tafel', V2)
        # Auftrag 3e: kein stiller sofortiger Voll-Retry bei GitHub-5xx.
        # Nur betroffene Prüfungen später mit --nur wiederholen (≥5 min,
        # höchstens drei Wiederholungen, BAUCH); das steuert der Aufrufer.
        return self.huellen()

    def fakten(self, page, selector):
        """Gerenderte Fakten lesen: keine JSON-Datei als Ersatz für DOM-Treue."""
        rows = page.locator(selector + ' .facts > div').evaluate_all('''ns=>ns.map(n=>{
          const dl = d=>Object.fromEntries([...d.querySelectorAll(':scope > dt')].map(t=>{
            const v=t.nextElementSibling,a=v.querySelector('a[href]');
            return [t.textContent.trim(),a?a.getAttribute('href'):v.textContent.trim().replace(/\\s+/g,' ')];}));
          const lis=[...n.querySelectorAll(':scope > ul > li')];
          const leer=lis.length===1&&!lis[0].querySelector('dl')&&lis[0].textContent.trim()==='Keine Einträge.';
          const obj=n.querySelector(':scope > dl');
          return {titel:n.querySelector(':scope > span').textContent.trim(),
            objekt:obj?dl(obj):null,
            zeilen:lis.filter(l=>l.querySelector('dl')).map(l=>dl(l.querySelector('dl'))),
            texte:leer?[]:lis.filter(l=>!l.querySelector('dl')).map(l=>l.textContent.trim()),
            wert:n.querySelector(':scope > p,:scope > b')?.textContent.trim()};})''')
        if len({r['titel'] for r in rows}) != len(rows):
            raise ValueError('Doppelte Fakten-Titel im DOM: ' + selector)
        return {r['titel']: r for r in rows}

    def direkt(self, suffix):
        import wurzeln
        self.cq.ticket_repo_binden(self.env)
        anfang, snapshots = {}, {}
        commands = {
            'wartende': [sys.executable, 'scripts/wartet_liste.py'],
            'halte': [sys.executable, 'scripts/halte_tafel.py', 'offen'],
            'halte_tickets': ['gh', 'issue', 'list', '--label', 'halte-offen', '--state', 'all',
                              '--limit', '500', '--json', 'number,state'],
            'wiedervorlagen': None,  # Papier-Ort erst im Leser: Ausfall bleibt quellbezogen.
            'routinen': [sys.executable, 'scripts/worker_tafel.py', 'lage'],
            'tests_ci': self.cq.tests_ci_befehl(),
        }
        def lesen(item):
            q, cmd = item
            try:
                anfang[q] = time.time()
                if q == 'wiedervorlagen':
                    cmd = self.cq.wiedervorlagen_befehl()
                if q == 'routinen':
                    json_cmd = [*cmd, '--json']
                    vorher = self.aufruf(json_cmd, 'P-Ampel', suffix + '-tafel-vorher')
                    text = self.aufruf(cmd, 'P-Ampel', suffix + '-routinen')
                    nachher = self.aufruf(json_cmd, 'P-Ampel', suffix + '-tafel-nachher')
                    if vorher != nachher:
                        raise ValueError('P-Ampel: JSON-Klammer geaendert, nicht auswertbar')
                    tafel = json.loads(vorher)
                    funde = ampel_mehrdeutig(tafel, routine_namen())
                    if funde:
                        raise ValueError('P-Ampel: mehrdeutige Folgezeile: ' + '; '.join(funde))
                    karte = json.loads(self.aufruf([sys.executable, 'scripts/routinen_karte.py'],
                        'P-Ampel', suffix + '-karte'))
                    snapshots.update(routinen_json=tafel, routinen_karte=karte)
                    return q, text
                return q, self.aufruf(cmd, 'P-Z2' if q in ('wartende', 'halte', 'halte_tickets', 'wiedervorlagen')
                    else ('P-Ampel' if q == 'routinen' else 'P-Test'), suffix + '-' + q)
            except (OSError, ValueError, subprocess.SubprocessError, wurzeln.WurzelFehler) as exc:
                # Ein externer Leser-Ausfall ist kein Beweis einer DOM-Abweichung.
                return q, {'fehler': f'{type(exc).__name__}: {exc}'}
        with ThreadPoolExecutor(max_workers=4) as pool:  # V3: schonender Fächer
            daten = dict(pool.map(lesen, commands.items()))
        daten.update(snapshots)
        daten['beginn_epoch'] = anfang['routinen']
        daten['quarantaene'] = (ROOT / 'scripts/testgate_ausnahmen.txt').read_text(encoding='utf-8')
        self.speichern('P-Test', suffix + '-quarantaene.txt', daten['quarantaene'])
        return daten

    def ampel_kollisionsprobe(self):
        """Einmal je Lauf; getrennte JSON-Einträge zeigen Text-Kollisionen."""
        try:
            roh = self.aufruf([sys.executable, 'scripts/worker_tafel.py', 'lage', '--json'],
                              'P-Ampel', 'mehrdeutigkeit')
            funde = ampel_mehrdeutig(json.loads(roh), routine_namen())
            if funde:
                self.offen('P-Ampel', 'E212: mehrdeutige Folgezeile: ' + '; '.join(funde))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.offen('P-Ampel', 'E212: Kollisionsprobe fehlgeschlagen: ' + str(exc))

    def ci_alter(self, page, ci):
        """E116: tatsächlich gezeigtes Laufalter zweimal lesen (V15/V19)."""
        from playwright.sync_api import TimeoutError as BrowserTimeout
        letzter = ci['letzter_aussagekraeftiger']
        if letzter is None:
            ok = page.locator('#p-te_ci .ks-laufalter').count() == 0
            return {'ok': ok, 'grund': 'Kein aussagekräftiger Lauf; kein Laufalter erwartet'}
        loc = page.locator('#p-te_ci .ks-laufalter')
        script = 'n=>({zeit:n.dataset.laufzeit,text:n.textContent,jetzt:Date.now()})'
        a = loc.evaluate(script)
        # V19 zeigt Minuten, V15 aktualisiert spätestens alle 60 s:
        # bis nächste Minute + V15, vorhandenes V2=120 s als Messbudget.
        gewachsen = True
        try:
            page.wait_for_function('s=>document.querySelector("#p-te_ci .ks-laufalter").textContent!==s',
                                   arg=a['text'], timeout=V2 * 1000)
        except BrowserTimeout:
            gewachsen = False  # stehende Uhr ist ein Soll-Verfehlen, kein Abbruch anderer Prüfungen
        b = loc.evaluate(script)
        def stimmt(r):
            alter = r['jetzt'] / 1000 - datetime.fromisoformat(r['zeit']).timestamp()
            # V15: DOM-Uhr darf höchstens einen Takt hinter der Echtzeit liegen.
            return (r['zeit'] == letzter['zeit'] and
                    max(0, int((alter - V15) // 60)) <= minuten(r['text']) <= max(0, int(alter // 60)))
        ok = gewachsen and stimmt(a) and stimmt(b) and minuten(b['text']) > minuten(a['text'])
        return {'ok': ok, 'vorher': a, 'nachher': b,
                'wachstum_min': minuten(b['text']) - minuten(a['text'])}

    @contextmanager
    def glance(self, exe):
        # V9: keine fremde Instanz auf 8081 irrtümlich als eigene Probe lesen.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',8081))
        logpfad = self.ziel / 'glance.log'
        with logpfad.open('w', encoding='utf-8') as log:
            p = subprocess.Popen([str(exe), '--config', str(self.ziel / 'glance/glance.yml')],
                cwd=self.ziel, env=self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                **verborgen_kwargs())
            try:
                ende = time.monotonic() + V2
                while True:
                    if p.poll() is not None:
                        raise RuntimeError(logpfad.read_text(encoding='utf-8'))
                    try:
                        with urlopen('http://127.0.0.1:8081/', timeout=V2) as r:
                            if r.status == 200:
                                break
                    except URLError:
                        if time.monotonic() >= ende:
                            raise
                        time.sleep(POLL)
                yield p
            finally:
                if p.poll() is None:
                    p.terminate()
                p.wait(timeout=V2)
                self.speichern('infrastruktur', 'glance-ende.json', {'pid': p.pid, 'exit': p.returncode})

    def laden(self, page, slug='uebersicht'):
        page.goto('http://127.0.0.1:8081/' + slug, wait_until='load', timeout=V2 * 1000)
        page.wait_for_function(f"document.querySelectorAll('.teil').length>={TEILZAHL} && document.querySelector('#ks-kopfzahlen .k')", timeout=V2 * 1000)
        return page.evaluate('performance.now()/1000')  # inklusive dynamischem DOM

    @contextmanager
    def detailseite(self, page, kennung):
        """W8: vollständiger Quellvertrag am echten Detail-Konsumenten.

        Separater Tab lässt die Startseite für Fenster-/Ausfallprüfungen stehen.
        V2 unverändert; kein neues Zeitbudget.
        """
        detail = page.context.browser.new_page()
        try:
            basis = urlsplit(page.url)
            detail.goto(basis.scheme + '://' + basis.netloc + '/' + kennung + '-detail',
                        wait_until='load', timeout=V2 * 1000)
            detail.locator('#p-' + kennung).wait_for(state='attached', timeout=V2 * 1000)
            yield detail
        finally:
            detail.close()

    def ro_alle_zeilen(self, page, js):
        """E21 an W8: die Startseite zeigt von ro_alle nur Top 5; alle Zeilen stehen auf der Detail-Seite."""
        # Die Detail-Seite hat einen eigenen 1-s-Glance-Cache: auf die Huelle der
        # Startseite warten (Ereignis), nicht auf die Uhr; sonst stehen Zeilen des Vorfalls.
        soll = page.locator('#p-ro_alle').get_attribute('data-erzeugt')
        with self.detailseite(page, 'ro_alle') as detail:
            ende = time.monotonic() + V2
            while detail.locator('#p-ro_alle').get_attribute('data-erzeugt') != soll:
                if time.monotonic() >= ende:
                    raise ValueError('Routinen-Huelle nicht auf der Detail-Seite angekommen')
                time.sleep(POLL)
                detail.reload(wait_until='load', timeout=V2 * 1000)
                detail.locator('#p-ro_alle').wait_for(state='attached', timeout=V2 * 1000)
            # W14 E7: alle Routinen jetzt als native Details, weiterhin echte sichtbare Felder.
            # E7-Nachbesserung: Quellfolge statt Bildschirmfolge — der Leser sortiert
            # nach data-pos nach, da die Seite die Zeilen nach Anzeige-Reihenfolge
            # (JS-Sortierung) bewegt und die Pruefer-Loeser an der Quellfolge haengen.
            eintraege = detail.locator('#p-ro_alle .detail-liste .dl-eintrag')
            werte = eintraege.evaluate_all(js)
            plaetze = eintraege.evaluate_all("ns => ns.map(n => Number(n.dataset.pos))")
            folge = sorted(range(len(werte)), key=lambda i: plaetze[i])
            return [werte[i] for i in folge]

    def vollstaendige_fakten(self, page, kennung):
        with self.detailseite(page, kennung) as detail:
            if kennung == 'ro_meld':
                # E7: vollständige sichtbare Meldungen, Fälle und Termine statt alter Facts-Zellen.
                return detail.locator('#p-ro_meld').evaluate(r'''n=>{
                  const norm=n=>n.textContent.trim().replace(/\s+/g,' ');
                  const feld=(e,t)=>{const h=[...e.querySelectorAll('h3')].find(h=>h.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : '';};
                  const texte=[...n.querySelectorAll('.rm-meldung p')].map(norm);
                  if(n.querySelector('.rm-hinweis')) texte.push(...[...n.querySelectorAll('.rm-fall')].map(norm));
                  else for(const e of n.querySelectorAll('.dl-eintrag')) {
                    const zeit=feld(e,'Seit').replace(/^(\d{2})\.(\d{2})\.(\d{4}) (\d{2}:\d{2})$/, '$3-$2-$1 $4');
                    texte.push(feld(e,'Routine')+' · '+feld(e,'Text')+' · seit '+zeit);
                  }
                  const out={e7:true,Handlungsbedarf:{texte:[],zeilen:texte.map(text=>({text}))}};
                  for(const [id,titel] of [['ausgeblieben','Ausgeblieben'],['verspaetet_offen','Verspätet, nicht bestätigt'],['laeuft','Läuft']])
                    out[titel]={zeilen:[],texte:[...n.querySelectorAll('.rm-termin[data-liste="'+id+'"] p')].map(norm).filter(t=>t!=='Keine Einträge.')};
                  return out;
                }''')
            if kennung == 'te_ci':
                # W14 E8: Zählung und jüngster Lauf stehen in .detail-kopf, die Läufe in .detail-liste.
                return detail.evaluate(r'''() => {
                  const norm = x => x.textContent.trim().replace(/\s+/g, ' ');
                  // E8 Nachtrag: Vergleich bleibt auf Rohwerten, die sichtbare Pille trägt sie im Tooltip.
                  const roh = x => x?.querySelector('[title^="Original: "]')?.getAttribute('title').slice(10) ?? '';
                  const kopf = document.querySelector('.detail-kopf');
                  const zaehlung = {};
                  for (const k of ['success', 'failure', 'skipped', 'sonstige']) {
                    const b = kopf?.querySelector(`[data-feld="daten.zaehlung.${k}"] b`);
                    if (b) zaehlung[k] = norm(b);
                  }
                  const lk = kopf?.querySelector('[data-feld="daten.letzter_aussagekraeftiger"]');
                  const z = lk?.querySelector('.ci-zeit');
                  const letzter = z ? {objekt: {
                    zeit: norm(z), ergebnis: roh(lk.querySelector('.ci-ergebnis')),
                    titel: norm(lk.querySelector('.ci-titel')),
                    url: lk.querySelector('a')?.getAttribute('href') || ''
                  }} : {wert: 'Quelle liefert dazu nichts'};
                  const zeilen = [...document.querySelectorAll('#p-te_ci .detail-liste details.dl-eintrag')]
                    .map(e => [Number(e.dataset.pos), {
                      zeit: norm(e.querySelector('.dl-zeit')),
                      ergebnis: roh(e.querySelector('.dl-status')),
                      titel: norm(e.querySelector('.dl-titel')),
                      url: e.querySelector('.dl-volltext a')?.getAttribute('href') || ''
                    }]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
                  return {
                    e8: true,
                    'Zehn Läufe (V12)': {objekt: zaehlung},
                    'Jüngster abgeschlossener nicht übersprungener Lauf': letzter,
                    'Läufe und Links': {texte: [], zeilen}
                  };
                }''')
            return self.fakten(detail, '#p-' + kennung)

    def detailseiten_vollstaendig(self, page, h, *, kennungen=None):
        """K3: jede konfigurierte Detailseite, Zahl UND Identität der Datensätze.

        Soll aus Quell-JSON/YAML, Ist aus sichtbaren DOM-Zeilen, nie aus einer
        versteckten JSON-Kopie. Hauptzellen (inkl. Datensatz-Kennung) und
        zugehörige Zusätze bilden gemeinsam einen Multimengen-Eintrag;
        auch doppelte Kennungen bleiben erhalten. Sortierung ist separat.
        """
        from collections import Counter
        cfg = yaml.safe_load((ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
        befunde = {}
        for seite in [s for s in cfg['pages'] if s['slug'].endswith('-detail')]:
            widget = seite['columns'][0]['widgets'][0]
            ident = widget['options']['teil']
            # Gezielte Mutationsprobe: nur das veränderte Ziel erneut laden;
            # normaler Prüflauf (None) prüft weiterhin sämtliche Detailseiten.
            if kennungen is not None and ident not in kennungen:
                continue
            q = widget['url'].rsplit('/', 1)[-1].removesuffix('.json')
            if q not in h or h[q].get('zustand') != 'ok':
                befunde[seite['slug']] = {'ok': False, 'grund': 'Quelle nicht auswertbar'}
                continue
            if widget['options'].get('kopfkarten') == 'rk':
                # W13 E6: Bereich 7 liefert seine Seitenzeilen fertig im Feld detail.
                daten = h[q]['daten']
                k = daten.get('kachel') if ident == 'rk_voll' else (daten.get('kacheln') or {}).get(ident)
                zeilen = ((k or {}).get('detail') or {}).get('eintraege')
                if zeilen is None:
                    # Nur ohne Anschluss erlaubt: dann steht der Quellhinweis als Zeile da.
                    soll = ([(daten.get('hinweis'), '')] if daten.get('angeschlossen') is False
                            else [('Detaildaten fehlen', '')])
                else:
                    soll = [(e['name'], e['wert']) for e in zeilen] or [('Keine Einträge.', '')]
                with self.detailseite(page, ident) as detail:
                    ist = detail.locator(
                        '#p-' + ident + ' .detail-liste .dl-eintrag, #p-' + ident + ' .w8-quellzeilen>li'
                    ).evaluate_all('''ns=>ns.map(n=>n.matches('li') ? [n.textContent,''] :
                        ['.dl-name','.dl-wert'].map(s=>n.querySelector('summary '+s)?.textContent || ''))''')
                soll = Counter((dom_text(a or ''), dom_text(b)) for a, b in soll)
                ist = Counter((dom_text(a), dom_text(b)) for a, b in ist)
                befunde[seite['slug']] = {'ok': soll == ist, 'soll': sorted(soll), 'ist': sorted(ist)}
                continue
            # W14 E7–E9: Quellbestand vor der Projektion prüfen. Fehlende
            # Listen sind weder leere Listen noch eine vergleichbare Quelle;
            # bei zusammengesetzten Reihen muss jedes Quellfeld vorliegen.
            optionen = widget['options']
            if optionen.get('e7') or optionen.get('e8'):
                felder = optionen.get('reihen_felder') or [
                    'daten.ziele' if optionen.get('e8') == 'mut' else optionen['reihe']]
                fehlt = []
                for feld in felder:
                    wert = h[q]
                    for key in feld.split('.'):
                        if not isinstance(wert, dict) or key not in wert:
                            wert = None
                            break
                        wert = wert[key]
                    if not isinstance(wert, list):
                        fehlt.append(feld)
                if fehlt:
                    befunde[seite['slug']] = {'ok': False, 'grund': 'Quellliste nicht auswertbar: ' + ', '.join(fehlt)}
                    continue
            try:
                soll, _ = w8_zeilen_soll(widget, h, alle=True)
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                # E10/E8: unvollständige Quelle wird ungleich, nie Prüfer-Abbruch.
                befunde[seite['slug']] = {'ok': False, 'grund': 'Quelle nicht auswertbar: ' + str(exc)}
                continue
            kopf_soll, kopf_ist = {}, {}
            with self.detailseite(page, ident) as detail:
                if optionen.get('zaehlbalken'):
                    try:
                        kopf_soll = e10_kopf_soll(optionen, h[q])
                    except (KeyError, TypeError, ValueError, AttributeError) as exc:
                        befunde[seite['slug']] = {'ok': False, 'grund': 'Kopfquelle nicht auswertbar: ' + str(exc)}
                        continue
                    kopf_ist = detail.locator('.detail-kopf .dk-kennzahl[data-feld]').evaluate_all('''ns=>{
                      const out={};for(const n of ns)(out[n.dataset.feld] ||= []).push(n.querySelector(':scope > b')?.textContent.trim() || '');return out;}''')
                if ident in {'w_kpi', 'w_tab', 'wv_kpi', 'wv_tab'}:
                    # Quelle -> unabhängiger Kopfvertrag, auch für leere Listen.
                    # Jede Zahl muss genau einmal vorkommen; fehlend ist nicht 0.
                    daten = h[q]['daten']
                    felder = (('anzahl', 'aelteste_tage') if ident.startswith('w_') else
                              ('faellig', 'laengste_ueberfaelligkeit_tage', 'gesamt',
                               'stichtag', 'quellen_gelesen', 'messweg_fehlt'))
                    kopf_soll = {'daten.' + f: [str(daten[f]) if daten[f] is not None else 'unbekannt']
                                 for f in felder}
                    for feld in widget['options'].get('kopf_verteilungen', []):
                        kopf_soll.update({f'daten.{feld}.{k}': [str(v)] for k, v in daten[feld].items()})
                    kopf_ist = detail.locator('.detail-kopf [data-feld]').evaluate_all(r'''nodes=>{
                      const werte={};
                      for(const n of nodes) {
                        const b=n.querySelector('b');
                        const text=(b || n).textContent.trim().replace(/\s+/g,' ');
                        const wert=b ? text.replace(/ Tage$/, '') : text.slice(text.lastIndexOf(':')+1).trim();
                        (werte[n.getAttribute('data-feld')] ||= []).push(wert);
                      }
                      return werte;
                    }''')
                if ident in {'ti_zuletzt', 'vg_ideen'}:
                    # E6: Quellzahlen sind nicht aus der Anzahl sichtbarer Zeilen abgeleitet.
                    felder = ('offen', 'wartend', 'laeuft', 'geparkt') if ident == 'ti_zuletzt' else ('ideen_offen', 'aelteste_idee_tage')
                    kopf_soll = {'daten.' + f: [str(h[q]['daten'][f]) if h[q]['daten'][f] is not None else 'nicht ermittelt'] for f in felder}
                    kopf_ist = detail.locator('.detail-kopf [data-feld]').evaluate_all('''ns=>{
                      const out={};for(const n of ns)(out[n.dataset.feld] ||= []).push(n.querySelector('b')?.textContent.trim() || '');return out;}''')
                if ident in {'ho_tab', 'sk_tab', 'mo_matrix', 'le_dienste'}:
                    # E9: explizite unabhängige Zahlenverträge, einschließlich Einheiten und fehlender Werte.
                    daten = h[q]['daten']
                    if ident == 'le_dienste':
                        kopf_soll = {f'daten.ziele.{lage}': [f"{sum(r.get('oben') is wert for r in daten['ziele'])} Dienste"]
                                     for lage, wert in (('oben', True), ('unten', False))}
                    else:
                        karten = {'ho_tab': [('hook_eintraege', 'Einträge'), ('huellen', 'Dateien')],
                                  'sk_tab': [('skripte_gesamt', 'Skripte'), ('python_dateien', 'Dateien'),
                                             ('eintraege_gesamt', 'Einträge'), ('hook_dateien', 'Dateien')],
                                  'mo_matrix': [('basismodelle', 'Modelle'), ('abrufnamen', 'Namen'),
                                                ('mit_freigabe', 'Modelle'), ('bauer_kandidaten', 'Kandidaten'),
                                                ('pruefer_kandidaten', 'Kandidaten')]}[ident]
                        kopf_soll = {'daten.' + f: [f'{daten[f]} {einheit}' if daten.get(f) is not None
                                                  else 'Bestand nicht ermittelt'] for f, einheit in karten}
                    kopf_ist = detail.locator('.detail-kopf [data-feld]').evaluate_all('''ns=>{
                      const out={};for(const n of ns)(out[n.dataset.feld] ||= []).push((n.querySelector('b') || n.querySelector('.nolese'))?.textContent.trim() || '');return out;}''')
                ist = detail.locator('#p-' + ident).evaluate(r'''(n,ident)=>{
                    const c=n.cloneNode(true);
                    c.querySelectorAll('.mdl').forEach(x=>x.remove());
                    c.querySelectorAll('.gh').forEach(x=>{
                      if(x.textContent.trim().startsWith('#')) x.textContent=x.textContent.replace(/\s*↗$/, '');
                      else x.remove();
                    });
                    c.querySelectorAll('li dt,.detail-zusatz p').forEach(x=>x.append(' '));
                    c.querySelectorAll('.ks-modell-paar>small').forEach(x=>x.prepend(' '));
                    // W9-A: Blockabsatz vor dem Befehl trennt sichtbare Texte.
                    c.querySelectorAll('li>p').forEach(x=>x.prepend(' '));
                    // Fehlende DOM-Zelle ist ein leerer Istwert und damit ein Fehlbefund, kein Browser-Absturz.
                    const norm=x=>x ? x.textContent.trim().replace(/\s+/g,' ') : '';
                    // E10: Original aus dem sichtbaren Wort, niemals data-schluessel als alleiniger Ersatz.
                    if(c.querySelector('.zb-block')) return [...c.querySelectorAll('.zb-block')].flatMap(b=>
                      [...b.querySelectorAll('.zb-zeile')].map(r=>[b.dataset.block,r.dataset.schluessel,
                        norm({textContent:r.querySelector('.zb-wort [title]')?.getAttribute('title') || ''}),norm(r.querySelector('.zb-zahl'))]));
                    if(ident==='mo_hinweis') return [
                      ...[...c.querySelectorAll('.mh-zeile')].map(r=>[r.querySelector('.balken-label')?.getAttribute('title') || '',norm(r.querySelector('b.num'))]),
                      ...[...c.querySelectorAll('.ks-modell-paare>li')].map(r=>[norm(r)])];
                    // E9: aufgeklappte Pflichtfelder; Original nur aus der sichtbaren Zustandszelle.
                    if(['ho_tab','sk_tab','mo_matrix','le_dienste'].includes(ident)) {
                      const feld=(e,t,roh=false)=>{
                        const h=[...e.querySelectorAll('.dl-volltext h3')].find(x=>x.textContent===t);
                        const p=h?.nextElementSibling;if(!p)return '';
                        return roh ? [...p.querySelectorAll('[title^="Original: "]')].map(x=>x.getAttribute('title').slice(10)).join(' ') || norm(p) : norm(p);
                      };
                      const es=[...c.querySelectorAll('.detail-liste details.dl-eintrag')];
                      if(ident==='ho_tab')return es.map(e=>[feld(e,'Ereignis',true),feld(e,'Auslöser'),feld(e,'Hülle'),feld(e,'Zweck'),norm(e.querySelector('[data-spalte="Zweck"] > span')),e.querySelector('.dl-marke')?.textContent.trim() || '']);
                      if(ident==='sk_tab')return es.map(e=>[feld(e,'Skript'),feld(e,'Zweck')]);
                      if(ident==='mo_matrix')return es.map(e=>[feld(e,'Modell'),feld(e,'Hersteller'),feld(e,'Stärke',true),feld(e,'Freigegebene Rollen',true)]);
                      return es.map(e=>[feld(e,'Dienst'),feld(e,'Oben',true)]);
                    }
                    // E8 + B6: neue Detailseiten am nativen Listen-Ort; weder Suchwerte noch JSON als Ersatz-DOM.
                    if(['te_mut','te_quar','te_ci','sy_kenn','sy_dienste','rb_bot'].includes(ident)) {
                      const text=(e,s)=>{const x=e.querySelector(s);return x ? norm(x) : '';};
                      const feld=(e,t)=>{const h=[...e.querySelectorAll('.dl-volltext h3')].find(x=>x.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : '';};
                      const es=[...c.querySelectorAll('.detail-liste details.dl-eintrag')];
                      // E8 Nachtrag: Zustandswort nicht mit Quellwert verwechseln; Original aus derselben sichtbaren Zelle.
                      const roh=(e,s)=>e.querySelector(s+' [title^="Original: "]')?.getAttribute('title').slice(10) ?? '';
                      if(ident==='rb_bot') return es.map(e=>[text(e,'.dl-zeit'),text(e,'.dl-ticket'),text(e,'.dl-titel'),text(e,'.dl-status'),feld(e,'Antrag-Id'),e.querySelector('.dl-volltext a')?.getAttribute('href') || '']);
                      if(ident==='te_mut') return es.map(e=>[text(e,'.dl-zeit'),text(e,'.dl-titel'),roh(e,'.dl-status'),text(e,'.dl-quote'),...['Commit','Mutanten','getötet','überlebt','Zeitüberschreitung','Fehler','Δ Quote','Dauer (s)'].map(t=>feld(e,t))]);
                      if(ident==='te_quar') return es.map(e=>[text(e,'.dl-status'),text(e,'.dl-titel'),text(e,'.dl-kurz'),feld(e,'wieder rein wenn'),feld(e,'Test'),feld(e,'zuständig'),feld(e,'bis')]);
                      if(ident==='te_ci') return es.map(e=>[text(e,'.dl-zeit'),roh(e,'.dl-status'),text(e,'.dl-titel'),decodeURI(e.querySelector('.dl-volltext a')?.getAttribute('href') || '').replace(/%27/gi,"'").replace(/%28/gi,'(').replace(/%29/gi,')').replace(/%3c/gi,'<').replace(/%3e/gi,'>')]);
                      if(ident==='sy_kenn') return es.map(e=>[text(e,'.dl-titel'),text(e,'.dl-zahl')]);
                      return es.map(e=>[text(e,'.dl-status'),text(e,'.dl-titel'),roh(e,'.dl-lage'),text(e,'.dl-kurz'),feld(e,'Intervall'),feld(e,'Scrape-Dauer (s)')]);
                    }
                    // E7: vollständige Felder am neuen Ort; weder Suchwerte noch JSON als Ersatz-DOM.
                    if(['ro_tab','ro_meld','ro_alle','gl_tab'].includes(ident)) {
                      const text=(e,s)=>{const x=e.querySelector(s);return x ? norm(x) : '';};
                      const feld=(e,t)=>{const h=[...e.querySelectorAll('.dl-volltext h3')].find(x=>x.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : '';};
                      const es=[...c.querySelectorAll('.detail-liste .dl-eintrag')];
                      if(ident==='ro_alle') return es.map(e=>['Welt','Name','Takt','Bot','Zustand','Ergebnis','Nächster Lauf','Letzter Lauf','Dauer','Grund'].map(t=>feld(e,t)));
                      if(ident==='gl_tab') return es.map(e=>[text(e,'.dl-titel'),text(e,'.dl-ticket'),text(e,'.dl-status'),text(e,'.dl-zeit'),feld(e,'Beleg'),feld(e,'Quittungen'),e.querySelector('.dl-volltext a')?.getAttribute('href') || '']);
                      if(ident==='ro_tab') return es.map(e=>[text(e,'.dl-titel'),text(e,'.dl-status'),text(e,'.dl-zeit'),text(e,'.dl-eingeschraenkt'),text(e,'.dl-letztemeldung'),text(e,'.dl-fallzahl'),[...e.querySelectorAll('.dl-termine p')].map(norm).join(' '),[...e.querySelectorAll('.dl-faelle p')].map(norm).join(' '),[...e.querySelectorAll('.dl-meldungen p')].map(norm).join(' ')]);
                      return [...es.map(e=>['fall',feld(e,'Routine'),feld(e,'Text'),feld(e,'Seit')]),
                        ...[...c.querySelectorAll('.rm-meldung')].map(e=>['meldung',text(e,'.rm-art'),text(e,'p')]),
                        ...[...c.querySelectorAll('.rm-termin')].flatMap(e=>[...e.querySelectorAll('p')].filter(p=>norm(p)!=='Keine Einträge.').map(p=>['termin',e.dataset.liste,norm(p)])),
                        ...[...c.querySelectorAll('.rm-handlung .rm-fall')].map(e=>['handlung',norm(e)])];
                    }
                    // W14 E2: aus den aufklappbaren Volltext-Feldern lesen, nicht
                    // Kurzzeile/Tooltip/data-* als Ersatz für verlorenen Inhalt nehmen.
                    if(['hg_tab','h_kpi'].includes(ident)) {
                      const text=(e,s)=>{const x=e.querySelector(s);return x ? norm(x) : '';};
                      return [...c.querySelectorAll('.detail-liste .dl-eintrag')].map(e=>[
                        text(e,'.dl-feld-ticket'), text(e,'.dl-roh'), text(e,'.dl-grund'),
                        text(e,'.dl-tage'), text(e,'.dl-befehl'),
                        e.querySelector('a.dl-original')?.getAttribute('href') || '',
                        text(e,'.dl-status'), text(e,'a.dl-original')]);
                    }
                    // E5: alle vollständigen Zeilen, keine Suchattribute als Inhaltsersatz.
                    if(['hp_kpi','hz_prot','ht_tafel'].includes(ident)) {
                      const text=(e,s)=>{const x=e.querySelector(s);return x ? norm(x) : '';};
                      const feld=(e,t)=>{const h=[...e.querySelectorAll('h3')].find(x=>x.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : '';};
                      return [...c.querySelectorAll('.detail-liste .dl-eintrag')].map(e=>{
                        const z=[text(e,'.dl-feld-ticket'),text(e,'.dl-roh'),feld(e,'Gewählt (vorläufig)'),
                          text(e,'.dl-tage'),e.querySelector('a.dl-original')?.getAttribute('href') || '',
                          text(e,'.dl-status'),text(e,'footer span:not([class])'),text(e,'.dl-halt'),text(e,'a.dl-original')];
                        const voll=ident==='ht_tafel' ? [...z,text(e,'code')] : [...z,feld(e,'So holst Du es zurück'),
                          text(e,'.dl-stellung'),e.querySelector('footer a:not(.dl-original)')?.getAttribute('href') || ''];
                        // Auftrag 9b/10a: fehlendes Feld bleibt leer, niemals
                        // zum Lueckensatz ergaenzen. Praesenz separat pruefen:
                        // auch ein leerer unerlaubter Handgriff-Feldkopf ist rot.
                        const hatWahl=[...e.querySelectorAll('h3')].some(x=>x.textContent==='Gewählt (vorläufig)');
                        // Auftrag 11: Textzelle nur fuer die gemischte Tafel;
                        // reine Protokollseiten behalten ihren Zeilenvertrag.
                        const zeile=[...voll,text(e,'.dl-kurz'),text(e,'.dl-marke')];
                        if(ident==='ht_tafel') zeile.push(hatWahl ? 'vorhanden' : 'nicht vorhanden');
                        return zeile;
                      });
                    }
                    // E4: vollständige native Listeneinträge statt Tabellen-/KV-Zeilen.
                    if(['w_kpi','w_tab','wv_kpi','wv_tab'].includes(ident)) {
                      // Fehlende Pflichtzelle ergibt einen abweichenden Wert, keinen Prüfer-Absturz.
                      const text=(e,s)=>{const x=e.querySelector(s);return x ? norm(x) : '';};
                      const feld=(e,t)=>{const h=[...e.querySelectorAll('h3')].find(x=>x.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : '';};
                      return [...c.querySelectorAll('.dl-eintrag')].map(e=>ident.startsWith('w_') ? [
                        text(e,'.dl-kurz a'), text(e,'.dl-roh'),
                        feld(e,'Frage an Dich'), feld(e,'Stand laut Ticket'), feld(e,'Marken'),
                        feld(e,'Zuletzt geändert'), text(e,'.dl-alter'),
                        e.querySelector('a.dl-original')?.getAttribute('href') || '',
                        // E9: CSS trennt Ticket-Link und Kurztext; textContent des Klons nicht zusammenkleben.
                        [...(e.querySelector('.dl-kurz')?.childNodes || [])].map(x=>norm(x)).filter(Boolean).join(' '),text(e,'.dl-marke')] : [
                        text(e,'.dl-roh'), feld(e,'Auslöser'), feld(e,'Prüfdatum'),
                        feld(e,'Datei'), feld(e,'Zeile'), feld(e,'Quelle'), text(e,'.dl-alter')]);
                    }
                    // E6: sichtbare Titel, Zeiten, Wortmarken und zugeordnete Volltexte.
                    if(['ti_zuletzt','vg_ideen','vg_liste'].includes(ident)) {
                      // Blockgrenzen im Klon als Leerraum erhalten (wie .detail-zusatz p oben).
                      c.querySelectorAll('.dl-kommentare p,.dl-kommentartext').forEach(x=>x.append(' '));
                      const text=(e,s)=>{const x=e.querySelector(s);return x ? norm(x) : '';};
                      const feld=(e,t)=>{const h=[...e.querySelectorAll('h3')].find(x=>x.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : '';};
                      const rows=[...c.querySelectorAll('.dl-eintrag')].map(e=>{
                        if(ident==='vg_liste') return [text(e,'.dl-zahl'),text(e,'.dl-titel'),text(e,'.dl-volltext p')];
                        const z=[text(e,'.dl-ticket'),text(e,'.dl-titel'),e.querySelector('a.dl-original')?.getAttribute('href') || '',text(e,'.dl-kurz'),text(e,'.dl-marke')];
                        return ident==='ti_zuletzt' ? [...z,text(e,'.dl-alter'),[...e.querySelectorAll('.dl-wortmarke')].map(norm).join(' '),text(e,'.dl-roh'),text(e,'.dl-kommentare'),text(e,'.dl-volltext .nolese')]
                          : [...z,text(e,'.dl-alter'),feld(e,'Angelegt'),feld(e,'Alter')];
                      });
                      if(ident!=='ti_zuletzt') {
                        const titel=ident==='vg_liste' ? 'Hinweise und Messlücken' : 'Hinweise zur Zuordnung';
                        let p=[...c.querySelectorAll('h3')].find(x=>x.textContent===titel)?.nextElementSibling;
                        const hinweise=[];
                        while(p && p.tagName==='P'){hinweise.push(norm(p));p=p.nextElementSibling;}
                        if(ident==='vg_ideen') {
                          const regel=hinweise.pop();rows.push(...hinweise.map(x=>[x]));
                          rows.push([regel,c.querySelector('a[href$="/issues/2618"]')?.getAttribute('href') || '']);
                        } else rows.push(...hinweise.map(x=>[x]));
                      }
                      return rows;
                    }
                    const sel=['w_kpi','h_kpi','hp_kpi','wv_kpi'].includes(ident)
                      ? '.w8-quellzeilen>li' : 'tbody tr,ul.top5>li,ol.top5>li,dl.kv.top5>dt';
                    // Einordnung benutzt einfache Listen; Zusatz-Auswertungen
                    // stehen als Absätze und werden nicht als Datensatz gezählt.
                    const selector=ident==='ht_tafel' ? 'li' : sel;
                    const rows=[];
                    for(const r of c.querySelectorAll(selector)) {
                      if(r.tagName==='TR') {
                        const zellen=[...r.children].map(norm);
                        // K7: die unmittelbar folgende Zusatzzeile gehört zur
                        // Hauptzeile mit Kennung, nicht in eine lose Menge.
                        if(r.classList.contains('detail-zusatz') && rows.length)
                          rows[rows.length-1].push(...zellen);
                        else rows.push(zellen);
                      } else if(r.tagName==='DT') {
                        rows.push([norm(r),norm(r.nextElementSibling)]);
                      } else rows.push([norm(r)]);
                    }
                    return rows.filter(r=>r.length===0 || !r[0].startsWith('Keine Einträge'));
                }''', ident)
            befunde[seite['slug']] = {'ok': (Counter(map(tuple, soll)) == Counter(map(tuple, ist))
                                               and kopf_soll == kopf_ist),
                                      'anzahl_soll': len(soll), 'anzahl_ist': len(ist),
                                      'soll': soll, 'ist': ist, 'kopf_soll': kopf_soll, 'kopf_ist': kopf_ist}
        return befunde

    def startseite_top5(self, page, h):
        """K2: echte angezeigte Zeilen gegen Quell-Top-5, nicht nur Details."""
        cfg = yaml.safe_load((ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
        # G ist trotz bisheriger art=hinweis eine echte lesende Zahlenquelle.
        befunde = langfuse_zahlen_vergleich(page, h.get('langfuse'), h.get('realkosten'))
        befunde.update({'fenster-' + k: v for k, v in fenster_werte_vergleich(page, h.get('langfuse'), h.get('realkosten')).items()})
        for widget in cfg['pages'][0]['columns'][0]['widgets']:
            o = widget['options']
            ident = o['teil']
            if o['art'] == 'hinweis' or ident in BEREICH1 | {'te_ci', 'te_mut', 'ro_herz', 'mo_hinweis'}:
                continue
            q = widget['url'].rsplit('/', 1)[-1].removesuffix('.json')
            if q not in h or h[q].get('zustand') != 'ok':
                befunde[ident] = {'ok': False, 'grund': 'Quelle nicht auswertbar'}
                continue
            kompakt = 'ks-kompakt' in (page.locator('#p-' + ident).get_attribute('class') or '')
            ist = page.locator('#p-' + ident).evaluate('''n=>{
                const c=n.cloneNode(true);
                c.querySelectorAll('.mdl,.gh').forEach(x=>x.remove());
                // D2(6): fuenf Fund-Kennzahlen sind jetzt Ampel-Zeilen statt
                // facts-Kaesten, bleiben aber Kennzahlen, keine Top-5-Eintraege.
                // Zahlen/Grund/Pille separat im echten test_d2_vergessen_*.
                // W12 E1: Tagespunkte sind Zeitreihen, keine Top-5-Einträge;
                // die alten Quellzeilen werden unverändert vollständig geprüft.
                c.querySelectorAll('.vergessen,.ks-verlauf').forEach(x=>x.remove());
                c.querySelectorAll('li dt').forEach(x=>x.append(' '));
                const norm=x=>x.textContent.trim().replace(/\\s+/g,' ');
                const rows=[...c.querySelectorAll('tbody tr,li,dl.kv.top5>dt,.g1-objekt>div,.balken')].map(r=>{
                  if(r.matches('.balken')) return [norm(r.querySelector('.balken-label')),norm(r.querySelector('.num'))];
                  if(r.matches('.g1-objekt>div')) return [norm(r.querySelector('span')),norm(r.querySelector('b'))];
                  if(r.tagName==='TR') {
                    const cells=[...r.children].filter(x=>!x.querySelector('a.mo:not(.tk)')).map(norm);
                    // W12 Ideen sind schon im Template eine verlinkte Tabelle.
                    // Das Original-Ziel gilt vor und nach der JS-Projektion.
                    if(c.dataset.id==='vg_ideen') {
                      cells.push(r.querySelector('td:first-child a[href]')?.getAttribute('href') || '');
                    }
                    return cells;
                  }
                  if(r.tagName==='DT') return [norm(r),norm(r.nextElementSibling)];
                  return [norm(r)];
                }).filter(r=>!r[0].startsWith('Keine Einträge'));
                const mehr=c.querySelector('.mehr');
                const m=mehr&&mehr.textContent.match(/weitere\\s+(\\d+)/);
                // K12: Der Detailweg gehört auch ohne Restmenge zum Vertrag.
                const detailLinks=[...c.querySelectorAll('a[href]')].map(a=>a.getAttribute('href'));
                return {rows,weitere:m?Number(m[1]):0,detailLinks};
            }''')
            soll, rest = w8_g1_zeilen_soll(widget, h) if kompakt else w8_zeilen_soll(widget, h)
            detail_ok = ident != 'vg_ideen' or '/' + ident + '-detail' in ist['detailLinks']
            befunde[ident] = {'ok': ist['rows'] == soll and ist['weitere'] == rest and detail_ok,
                              'soll': soll, 'ist': ist, 'weitere_soll': rest,
                              'detail_ok': detail_ok}
        return befunde

    def vergleich(self, page, a, b, h):
        gruppen = {'P-Z2': ('wartende','halte','halte_tickets','wiedervorlagen'),
                   'P-Ampel': ('routinen',), 'P-Test': ('tests_ci','tests_quarantaene')}
        for k, quellen in gruppen.items():
            if k in self.ergebnisse:
                continue
            fehler = []
            for q in quellen:
                for seite, daten in (('A', a), ('B', b)):
                    if q in daten and isinstance(daten[q], dict):
                        fehler.append(f'{q} {seite}: {daten[q]["fehler"]}')
                if q in h and h[q]['zustand'] != 'ok':
                    fehler.append(f'{q} Sammler: {h[q]["fehler"]}')
            if fehler:
                self.offen(k, '; '.join(fehler))
        def zahlen(d):
            halte = halte_nicht_geschlossen(self.cq.halte_parse(d['halte']), d['halte_tickets'])
            return [len(json.loads(d['wartende'])), len(halte['handgriffe']),
                sum(e['art'] == 'review_faellig' for e in json.loads(d['wiedervorlagen'])['eintraege']), len(halte['protokolle'])]
        if 'P-Z2' not in self.ergebnisse:
            za, zb = zahlen(a), zahlen(b)
            kopf = page.locator('#ks-kopfzahlen .k b').all_text_contents()
            if za == zb:
                self.ergebnis('P-Z2', kopf == list(map(str, za)), {'A': za, 'B': zb, 'kopf': kopf})
        if 'P-Ampel' not in self.ergebnisse:
            try:
                index = json.loads((self.ziel / 'assets/daten/index.json').read_text(encoding='utf-8'))
                dom_stand = page.locator('.ks-sammler').get_attribute('data-sammler')
                stand = index['sammler_lauf_um']
                frisch = datetime.fromisoformat(stand).timestamp() > a['beginn_epoch']
                if dom_stand != stand or not frisch:
                    self.offen('P-Ampel', f'E207: Sammlerstand nicht nach A oder Seite abgekoppelt: '
                               f'A beginn_epoch={a["beginn_epoch"]}, index={stand}, DOM={dom_stand}')
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.offen('P-Ampel', 'E207: Frische-Nachweis nicht lesbar: ' + str(exc))
        ra = ampel_text(a['routinen']) if 'P-Ampel' not in self.ergebnisse else None
        rb = ampel_text(b['routinen']) if 'P-Ampel' not in self.ergebnisse else None
        if ra is not None and rb is not None:
            # Ohne offene Verspaetung ist der Abgleich die Identitaet.
            for rechnung, roh in ((ra, a), (rb, b)):
                if rechnung['listen']['verspaetet_offen']:
                    abgeglichen = ampel_abgleich(rechnung, roh['routinen_json'], roh['routinen_karte'])
                    rechnung.update(abgeglichen)
        if 'P-Ampel' not in self.ergebnisse and ra == rb:
            d = h['routinen']['daten']
            listen = {k: [norm(e['text'] if k == 'handlungsbedarf' else e) for e in d[k]] for k in ra['listen']}
            dom = page.locator('#ks-ampel').inner_text()
            fakten = self.vollstaendige_fakten(page, 'ro_meld')
            dom_listen, ist = ampel_dom_gleich(ra['listen'], fakten)
            self.ergebnis('P-Ampel', listen == ra['listen'] and d['gesamt_ampel'] == ra['ampel']
                and ra['ampel'].upper() in dom and dom_listen,
                 {'A': ra, 'B': rb, 'datei_listen': listen, 'kopf': dom, 'dom_listen': dom_listen,'dom_ist':ist,
                  'frische': {'beginn_epoch': a['beginn_epoch'], 'sammler_lauf_um': stand, 'dom': dom_stand}})
        if ('P-Test' not in self.ergebnisse and json.loads(a['tests_ci']) == json.loads(b['tests_ci'])
                and a['quarantaene'] == b['quarantaene']):
            ci = self.cq.ci_auswahl(json.loads(a['tests_ci']))
            # §8 P-Test/V13: unabhängiges Soll aus ALLEN aktiven Rohzeilen,
            # nicht aus dem Produkt-Parser (auch defekte/doppelte Zeilen zählen).
            erwartet = sum(bool(z.strip()) and not z.lstrip().startswith('#')
                           for z in a['quarantaene'].splitlines())
            quar = h['tests_quarantaene']['daten']
            defekte = h['tests_quarantaene']['defekte_anzahl']
            ages = page.locator('#p-te_ci,#p-te_quar').evaluate_all('(ns)=>ns.map(n=>(Date.now()-Date.parse(n.dataset.erzeugt))/1000)')
            ci_fakten = self.vollstaendige_fakten(page, 'te_ci')
            dom_ci = ci_dom_gleich(ci, ci_fakten)
            ci_alter = self.ci_alter(page, ci)
            with self.detailseite(page, 'te_quar') as detail:
                # W14 E8: te_quar-detail liegt in .detail-liste; nach data-pos in Quellfolge ordnen.
                zeilen = detail.locator('#p-te_quar .detail-liste details.dl-eintrag').evaluate_all(r'''ns=>ns.map(e=>{
                    const norm=x=>x.textContent.trim().replace(/\s+/g,' ');
                    const feld=t=>{const h=[...e.querySelectorAll('.dl-volltext h3')].find(x=>x.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : null;};
                    const z={pfad:norm(e.querySelector('.dl-titel')),grund:norm(e.querySelector('.dl-kurz')),wieder_rein_wenn:feld('wieder rein wenn')||''};
                    for(const [titel,key] of [['Test','test'],['zuständig','zustaendig'],['bis','bis']]){const v=feld(titel);if(v!==null)z[key]=v;}
                    return [Number(e.dataset.pos),z];
                }).sort((a,b)=>a[0]-b[0]).map(x=>x[1])''')
            dom_quar = quar_dom_gleich(quar, zeilen)
            hinweise = page.locator('#p-te_quar .ks-fehler').all_text_contents()
            defekte_sichtbar = defekte == 0 or (
                f'Quarantäne unvollständig: {defekte} defekte Zeilen.' in hinweise)
            anzahl_gleich = len(zeilen) + defekte == erwartet
            self.ergebnis('P-Test', ci == h['tests_ci']['daten']
                and anzahl_gleich and defekte_sichtbar
                and max(ages) <= FRISCHE and dom_ci and dom_quar and ci_alter['ok'],
                {'ci': ci, 'quarantaene': quar, 'alter_s': ages, 'dom_ci': dom_ci, 'dom_quarantaene': dom_quar,
                   'quarantaene_roh_anzahl': erwartet, 'quarantaene_defekte_anzahl': defekte,
                   'quarantaene_anzahl_gleich': anzahl_gleich, 'quarantaene_defekte_sichtbar': defekte_sichtbar,
                   'quarantaene_dom_zeilen':zeilen,
                   'datei_ci_gleich':ci == h['tests_ci']['daten'],
                   'datei_quar_gleich':len(quar['datei_zeilen']) + len(quar['test_zeilen']) + defekte == erwartet,
                    'ci_dom_fakten':ci_fakten, 'ci_alter': ci_alter})

    def fenster_chips(self, page, h):
        dom_ladezeit = self.laden(page)
        actual, expected = page.locator('.mdl').count(), fenster_erwartet(h)
        top5 = self.startseite_top5(page, h)
        details = self.detailseiten_vollstaendig(page, h)
        ladezeit = page.evaluate('performance.getEntriesByType("navigation")[0].loadEventEnd/1000')
        rows = page.evaluate('''() => {
          document.querySelectorAll('.ber').forEach(n=>n.open=true);
          return [...document.querySelectorAll('.mdl')].map(m=>{
            const a=document.querySelector('a[href="#'+m.id+'"]');
            if(!a)return {id:m.id,fehler:'Anker fehlt'};
            a.focus();a.click();const offen=m.classList.contains('open');
            const fokus=document.activeElement===m.querySelector('.mdl-x');
            const fs=[...m.querySelectorAll('a[href]:not([tabindex="-1"]),button:not([disabled]),[tabindex="0"]')];
            fs.at(-1).focus();document.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true}));
            const tab=document.activeElement===fs[0];
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',shiftKey:true,bubbles:true}));
            const ruecktab=document.activeElement===fs.at(-1);
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
            return {id:m.id,offen,fokus,tab,ruecktab,zu:!m.classList.contains('open'),zurueck:document.activeElement===a};
          });}''')
        self.speichern('P-145', 'fenster.json', rows)
        self.ergebnis('P-145', actual == expected and all(r.get('offen') and r.get('zu') for r in rows)
            and all(b['ok'] for b in top5.values()) and all(b['ok'] for b in details.values()),
            {'N_F': actual, 'N_erwartet': expected, 'top5': top5, 'details': details, 'ladezeit_s': ladezeit,
             'dynamisches_dom_bereit_s': dom_ladezeit,
             'hinweis': 'load misst das HTML-Skelett; dynamisches DOM separat gemessen'},
            [] if ladezeit <= 5 else [f'§8 BAUCH: load {ladezeit} s > 5 s'])
        self.ergebnis('P-Esc', actual == expected and all(all(r.get(k) for k in
            ('fokus', 'tab', 'ruecktab', 'zu', 'zurueck')) for r in rows), {'N_F': actual, 'fenster': rows})
        self.treue(page)
        self.laden(page, 'mein-dashboard')
        page.wait_for_function(f"document.querySelectorAll('.chip').length==={TEILZAHL}")
        chips = page.evaluate('''() => [...document.querySelectorAll('.chip')].map(c=>{
          const vorher=c.getAttribute('aria-pressed');c.click();
          const um=c.getAttribute('aria-pressed')!==vorher;
          const sicht=!!document.querySelector('#dgrid [data-id="'+c.dataset.id+'"]')===(vorher==='false');
          c.click();return {id:c.dataset.id,um,sicht,zurueck:c.getAttribute('aria-pressed')===vorher};})''')
        page.locator('.pre').first.click()
        auswahl = page.evaluate("localStorage.getItem('ks_w1_r5b_auswahl_v1')")
        self.laden(page, 'mein-dashboard')
        return {'chips': chips, 'auswahl': auswahl,
                'nach_reload':page.evaluate("localStorage.getItem('ks_w1_r5b_auswahl_v1')"),
                'dom_nach_reload':page.locator('#dgrid .teil').evaluate_all('ns=>ns.map(n=>n.dataset.id).sort()'),
                 'start_origin': self.lesen_nach_navigation(page, 'performance.timeOrigin')}

    def treue(self, page):
        teile = page.locator('.teil').evaluate_all('ns=>ns.map(n=>({id:n.dataset.id,bereich:n.dataset.area,fehlt:n.hasAttribute("data-fehlt")}))')
        echte = [n for n in teile if not n['fehlt']]
        self.ergebnis('P-Treue', len(echte) == len({n['id'] for n in echte}) == TEILZAHL
            and len({n['bereich'] for n in echte}) == page.locator('.ber').count() == 12
            and not any(n['fehlt'] for n in teile),
            {'bereiche': page.locator('.ber').count(), 'teile': len(echte),
             'platzhalter': [n['id'] for n in teile if n['fehlt']]})

    def lesen_nach_navigation(self, page, ausdruck):
        """Nur lesende Messungen: V5-Neuladen ist ein Messfall, kein Abbruch."""
        # V2: bestehende 120-s-Ladegrenze auch für die Browser-Systemgrenze;
        # kein Ersatzwert und keine eigene Wiederholungszahl. V5 kann den
        # Kontext während JEDER Lesung zerstören: nach load erneut lesen.
        ende = time.monotonic() + V2
        while True:
            try:
                return page.evaluate(ausdruck)
            except self.pw_error as exc:
                if 'Execution context was destroyed' not in str(exc):
                    raise
                rest = min(V2, ende - time.monotonic())  # Gleitkomma-Rest nie über V2
                if rest <= 0:
                    raise
                print(json.dumps({'messfall': 'V5 Navigation', 'wiederholung': ausdruck,
                    'grund': str(exc), 'ladegrenze': 'V2', 'rest_s': rest}, ensure_ascii=True), flush=True)
                page.wait_for_load_state('load', timeout=rest * 1000)

    def browserwert(self, page, origin, pfad):
        """P-Browser: nach Navigation nur den aktuellen Dateiwert akzeptieren."""
        data = self.lesen_nach_navigation(page, '''() => ({origin:performance.timeOrigin,wert:document.querySelector('#p-w_kpi .num')?.textContent})''')
        erwartet = str(json.loads(pfad.read_text(encoding='utf-8'))['daten']['anzahl'])
        if data['origin'] != origin and data['wert'] == erwartet:
            return data
        return None

    def zeitproben(self, context, chip_page, chip):
        pfad = self.ziel / 'assets/daten/wartende.json'
        original = json.loads(pfad.read_text(encoding='utf-8'))
        pages = {k: context.new_page() for k in ('a', 'c1', 'c2')}
        starts, mess = {}, {'navigationen': {k: [] for k in pages}}
        for k, p in pages.items():
            self.laden(p); starts[k] = self.lesen_nach_navigation(p, 'performance.timeOrigin')
            # Lesende Beobachtung des Navigationsauftrags: ein asynchrones
            # reload() kann nicht zwischen Esc und timeOrigin-Lesung verschwinden.
            def navigation(request, kennung=k):
                if request.is_navigation_request() and request.frame == pages[kennung].main_frame:
                    mess['navigationen'][kennung].append(time.time())
            p.on('request', navigation)
        start = time.monotonic()
        changed, opened, closed = False, set(), set()
        ages, ticks = [], []
        naechste_lesung = 0
        # §8 Probe-Zeiten c2: offen 1min, Änderung 2min, zu 3min;
        # c1: offen 4min, Änderung 4,5min, zu 5,5min. Keine Soll-Umdeutung.
        # §8: c1 schließt bei 330 s und hat DANACH volle 2×V5 zum Eintreten.
        # Kein globaler 600-s-Deckel für ein erst später beginnendes Soll.
        ende = start + 330 + 2 * V5
        while time.monotonic() <= ende:
            t = time.monotonic() - start
            if 'c2' in opened and 'c2' not in closed and t >= naechste_lesung:
                sample = pages['c2'].locator('#p-w_kpi').evaluate('n=>({text:n.querySelector(".ks-alter").textContent,erzeugt:n.dataset.erzeugt,jetzt:Date.now()})')
                sample['t_s'] = t
                if not ticks or sample['text'] != ticks[-1]['text']:
                    sample['verzug_s'] = sample['jetzt']/1000-datetime.fromisoformat(sample['erzeugt']).timestamp()-minuten(sample['text'])*60
                ticks.append(sample)
                naechste_lesung = t+15  # §8/V15 Messabstand 15 s
            if t >= 60 and 'c2' not in opened:
                self.open_first(pages['c2']); opened.add('c2')
                ages.append({'t':t,'text':pages['c2'].locator('#p-w_kpi .ks-alter').inner_text()})
            if t >= 120 and not changed:
                h = json.loads(json.dumps(original)); h['daten']['anzahl'] = 150015
                self.ce.json_schreiben(pfad,h); changed = True
            if 'c2' in opened and t >= ages[0]['t']+120 and 'c2' not in closed:
                ages.append({'t':t,'text':pages['c2'].locator('#p-w_kpi .ks-alter').inner_text()})
                pages['c2'].keyboard.press('Escape'); closed.add('c2')
                mess['c2_close_origin'] = self.lesen_nach_navigation(pages['c2'], 'performance.timeOrigin')
            if t >= 240 and 'c1' not in opened:
                self.open_first(pages['c1']); opened.add('c1')
            if t >= 270 and 'change_c1' not in closed:
                h = json.loads(json.dumps(original)); h['daten']['anzahl'] = 150027
                self.ce.json_schreiben(pfad,h); closed.add('change_c1')
            if t >= 330 and 'c1' not in closed:
                mess['c1_vor_close_origin'] = self.lesen_nach_navigation(pages['c1'], 'performance.timeOrigin')
                mess['c1_close_epoch'] = time.time()
                pages['c1'].keyboard.press('Escape'); closed.add('c1'); mess['c1_close_t'] = t
                ende = time.monotonic() + 2 * V5  # volle Frist ab tatsächlichem Schließen
            for k,p in pages.items():
                if k in mess or (k == 'c1' and 'c1' not in closed):
                    continue
                data = self.browserwert(p, starts[k], pfad)
                # §8 P-Browser: exakt der JETZT in der Probe-Datei stehende Wert,
                # nicht irgendein früherer Wert. c1 muss Änderung 150027 zeigen.
                if data is not None and changed:
                    mess[k] = {'t_s':t, **data, 'epoch':time.time(), 'seit_load_s':(time.time()*1000-starts[k])/1000}
            if 'chip_auto' not in mess and self.lesen_nach_navigation(chip_page, 'performance.timeOrigin') != chip['start_origin']:
                chip_page.wait_for_function(f"document.querySelectorAll('.chip').length==={TEILZAHL}")
                mess['chip_auto'] = chip_page.evaluate("localStorage.getItem('ks_w1_r5b_auswahl_v1')")
                mess['chip_dom'] = chip_page.locator('#dgrid .teil').evaluate_all('ns=>ns.map(n=>n.dataset.id).sort()')
            if all(k in mess for k in pages) and 'chip_auto' in mess:
                break
            chip_page.wait_for_timeout(1000)  # fortlaufende Messung; echte Zeit ist Prüfziel
        self.ce.json_schreiben(pfad,original)
        alter_ok = len(ages) == 2 and ages[1]['t']-ages[0]['t'] >= 120 and minuten(ages[1]['text']) > minuten(ages[0]['text'])
        hart = reload_hart(starts, mess, alter_ok)
        befunde = []
        for sample in ticks[1:]:
            if 'verzug_s' in sample and sample['verzug_s'] > V15+15:
                befunde.append(f"V15 BAUCH Minutensprung: {sample['verzug_s']} s")
        if 'a' in mess and mess['a']['seit_load_s'] > V5+5:
            befunde.append(f"V5 BAUCH a: {mess['a']['seit_load_s']} s")
        if 'c1' in mess and mess['c1']['t_s']-mess['c1_close_t'] > 5:
            befunde.append(f"§8 BAUCH c1: {mess['c1']['t_s']-mess['c1_close_t']} s")
        self.ergebnis('P-Reload',hart,{'starts':starts,'messungen':mess,'alter':ages,'uhr_lesungen':ticks},befunde)
        self.ergebnis('P-Browser',all(k in mess for k in pages),mess)
        self.ergebnis('P-Chip',len(chip['chips']) == TEILZAHL and all(all(r[k] for k in ('um','sicht','zurueck')) for r in chip['chips'])
            and chip['auswahl'] == chip['nach_reload'] == mess.get('chip_auto')
            and sorted(json.loads(chip['auswahl'])) == chip['dom_nach_reload'] == mess.get('chip_dom'),
            {'chip':chip,'nach_auto':mess.get('chip_auto'),'dom_auto':mess.get('chip_dom')})
        for p in pages.values():
            p.close()

    @staticmethod
    def open_first(page):
        page.evaluate("document.querySelectorAll('.ber').forEach(n=>n.open=true);document.querySelector('a.mo[href^=\"#m-\"]').click()")

    def ausfall(self,page):
        originals = self.huellen()
        ip = self.ziel/'assets/daten/index.json'
        index = json.loads(ip.read_text(encoding='utf-8'))
        result = []
        fresh = datetime.now(timezone.utc).isoformat()
        # V6: andere Quellen frisch/gesund, Dienste getrennt neutralisieren.
        for q,h in originals.items():
            h = json.loads(json.dumps(h)); h.update(zustand='ok',erzeugt_um=fresh,fehler=None)
            if q == 'system' and h['daten']:
                for d in h['daten']['dienste']:
                    d['lage'] = 'oben'
            if q == 'leistung' and h['daten']:
                for d in h['daten']['ziele']:
                    d['oben'] = True
            self.ce.json_schreiben(self.ziel/'assets/daten'/(q+'.json'),h)
        pfad = self.ziel/'assets/daten/wartende.json'
        basis = json.loads(pfad.read_text(encoding='utf-8'))
        try:
            for f in range(1,7):
                h = json.loads(json.dumps(basis))
                idx = dict(index,sammler_lauf_um=datetime.now(timezone.utc).isoformat())
                if f == 1:
                    # W2 f1/§8: echte fehlende Quell-Datei, keine Exit-Attrappe.
                    # Eigene nie versionierte V9-Probe-Datei; finally stellt sie wieder her.
                    pfad.unlink()
                    h.update(zustand='ausgefallen', erzeugt_um=None, daten=None)
                elif f <= 3:
                    h.update(zustand='ausgefallen',fehler={'art':('fehlt','ungueltig','exit')[f-1],'text':'E15 f'+str(f),'seit':fresh})
                    if f == 2:
                        # §8 f1/f2: tatsächlich frischer Sammler-Ort, nie gut gelaufen.
                        ziel = self.ziel/('erstlauf-f'+str(f))
                        code = "print('kein JSON')"
                        h = self.ce.sammeln_quelle('wartende',[sys.executable,'-c',code],ziel)
                        self.speichern('P-Ausfall','f'+str(f)+'-sammler.json',h)
                elif f in (4,5):
                    h['erzeugt_um'] = (datetime.now(timezone.utc)-timedelta(minutes=35 if f == 4 else 65)).isoformat()
                else:
                    idx['sammler_lauf_um'] = (datetime.now(timezone.utc)-timedelta(minutes=65)).isoformat()
                if f != 1:
                    self.ce.json_schreiben(pfad,h)
                self.ce.json_schreiben(ip,idx)
                ende = time.monotonic()+V2
                while True:
                    self.laden(page)
                    seen = page.locator('.teil[data-quelle="wartende"]').evaluate_all('(ns)=>ns.map(n=>({z:n.dataset.zustand,t:n.dataset.erzeugt}))')
                    if seen and all(s['z'] == h['zustand'] and s.get('t') == h['erzeugt_um'] for s in seen):
                        break
                    if time.monotonic() > ende:
                        raise ValueError('V8: Ausfall-Attrappe nicht übernommen')
                snap = page.locator('.teil').evaluate_all('''ns=>ns.map(n=>({id:n.dataset.id,q:n.dataset.quelle,rot:n.classList.contains('ks-rot'),gelb:n.classList.contains('ks-alt'),alter:n.querySelector('.ks-alter')?.textContent,alter_anzahl:n.querySelectorAll('.ks-alter').length,keine:n.textContent.includes('noch keine Daten')}))''')
                target = [n for n in snap if n['q'] == 'wartende']
                others = [n for n in snap if n['q'] != 'wartende' and (n['rot'] or n['gelb'])]
                kopf = page.locator('.ks-sammler-text').inner_text()
                ok = not others and all(n['rot'] if f in (1,2,3,5) else (n['gelb'] and not n['rot'] if f == 4 else not n['gelb'] and not n['rot']) for n in target)
                if f <= 2:
                    ok = ok and ohne_alter(target)
                extra = {}
                if f == 1:
                    arten = page.locator('.teil[data-quelle="wartende"] .ks-fehler').all_text_contents()
                    extra = {'datei_fehlt': not pfad.exists(), 'fehler_art_dom': arten,
                             'andere_verfaerbt': len(others), 'ohne_alter': ohne_alter(target)}
                    ok = (ok and extra['datei_fehlt'] and len(arten) == len(target)
                          and all('Quelle ausgefallen: fehlt · HTTP 404' in a for a in arten))
                if f == 3:
                    alter1 = page.locator('#p-w_kpi .ks-alter').inner_text(); t1 = time.monotonic()
                    page.wait_for_function('(s)=>performance.now()>=s',arg=page.evaluate('performance.now()')+120000,timeout=(120+V2)*1000)
                    alter2 = page.locator('#p-w_kpi .ks-alter').inner_text()
                    ok = ok and minuten(alter2) >= minuten(alter1)+1
                    self.speichern('P-Ausfall','f3-alter.json',{'vorher':alter1,'nachher':alter2,'abstand_s':time.monotonic()-t1})
                ok = ok and (('Daten veraltet' in kopf) == (f == 6))
                row = {'fall':'f'+str(f),'ok':ok,'kacheln':snap,'kopf':kopf, **extra}
                result.append(row); self.speichern('P-Ausfall','f'+str(f)+'.json',row)
            self.ce.json_schreiben(pfad,basis)
            self.ce.json_schreiben(ip,dict(index,sammler_lauf_um=datetime.now(timezone.utc).isoformat()))
            result.append(self.ausfall_wiedervorlagen(page))
            result.append(self.ausfall_wiedervorlagen(page, haengt=True))
            result.append(self.ausfall_halte(page))
            self.ergebnis('P-Ausfall',all(r['ok'] for r in result),result)
        finally:
            for q,h in originals.items():
                self.ce.json_schreiben(self.ziel/'assets/daten'/(q+'.json'),h)
            self.ce.json_schreiben(ip,index)

    HERZ_ATTRAPPE = '''import json, os, sys, time
cfg = json.load(open(os.environ['KS_HERZ_ATTRAPPE'], encoding='utf-8'))
rolle, a = sys.argv[1], sys.argv[2:]
with open(os.environ['KS_HERZ_ATTRAPPE'] + '.aufrufe', 'a', encoding='utf-8') as log:
    log.write(json.dumps([rolle, *a]) + '\\n')
assert rolle == 'orca', 'Nur Postfach-Lesung erlaubt'
print(json.dumps({'id': 'x', 'ok': True, 'result': {'messages': cfg['postfach']}}))
'''

    def herz_fall(self, name, ordner, cfg, zeilen=None, *, roh=None, mtime_alter=None, orca_fehlt=False):
        """E18: eine Attrappen-Lage durch die ECHTE Quelle (eigener Prozess, V2) und den echten Sammler-Weg.

        Mehrfachaufruf im selben Ordner: die Hülle behält beim Ausfall die letzte gute Zahl (V19).
        """
        ordner.mkdir(parents=True, exist_ok=True)
        skript = ordner / 'herz_attrappe.py'
        skript.write_text(self.HERZ_ATTRAPPE, encoding='utf-8')
        konfig = ordner / 'attrappe.json'
        konfig.write_text(json.dumps(cfg), encoding='utf-8')
        log = ordner / 'attrappe.json.aufrufe'
        log.unlink(missing_ok=True)
        ablage = ordner / 'ablage'
        ablage.mkdir(exist_ok=True)
        prot = ablage / 'herzschlag.jsonl'
        if zeilen is not None or roh is not None:
            prot.write_bytes(roh if roh is not None else ''.join(json.dumps(z) + '\n' for z in zeilen).encode('utf-8'))
            if mtime_alter is not None:
                t = time.time() - mtime_alter
                os.utime(prot, (t, t))
        elif prot.exists():
            prot.unlink()
        # Dauer-Stempel statt externer Rechnerliste; ausschliesslich eigener Probeordner.
        from herzschlag_dauer import STEMPEL_NAME
        status = cfg.get('dauer_status', 'online')
        stempel = ablage / STEMPEL_NAME
        if status != 'fehlt':
            zeit = (datetime.now(timezone.utc) - timedelta(seconds=120 if status == 'veraltet' else 0)).isoformat()
            self.ce.json_schreiben(stempel, {'schema': 1, 'eintraege': {
                'zeit': zeit if status != 'unlesbar' else 'kaputt', 'pid': 1234,
                'letzter_kommentar_id': None}})
        elif stempel.exists():
            stempel.unlink()
        neu = {'KS_HERZ_ATTRAPPE': str(konfig), 'KS_ABLAGE_ORDNER': str(ablage),
               'KS_ORCA_BIN': str(ordner / 'orca-gibt-es-nicht.exe') if orca_fehlt
                              else json.dumps([sys.executable, str(skript), 'orca'])}
        alt = {k: os.environ.get(k) for k in neu}
        os.environ.update(neu)
        try:
            h = self.ce.sammeln_quelle('herzschlag', [sys.executable, 'scripts/cockpit_quellen.py', 'herzschlag'], ordner / 'ziel')
        finally:
            for k, v in alt.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.herz_aufrufe = [json.loads(z) for z in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
        self.speichern('P-Herzschlag', name + '-huelle.json', h)
        return h

    def herz_dom(self, page, h, *, schreiben=True):
        """Hülle als herzschlag.json einspielen (oder die vom Sammler geschriebene nehmen), Kachel samt Farben lesen.

        Glance hält Widgets 1 s im Zwischenspeicher: gelesen wird erst, wenn der DOM die NEU geschriebene Marke
        trägt. Jeder Fall bekommt einen eigenen, eindeutigen `erzeugt_um` (bei Ausfall mit letzter guter Zahl um
        Mikrosekunden verschoben, das Alter bleibt erhalten); ohne guten Lauf (kein `data-erzeugt`) trägt der
        Fehlertext eine eindeutige Marke.
        """
        pfad = self.ziel / 'assets/daten/herzschlag.json'
        marke = None
        if schreiben:
            self.herz_nr = getattr(self, 'herz_nr', 0) + 1
            h = dict(h)
            marke = f'[Marke {self.herz_nr}-{time.time_ns()}]'
            if h['erzeugt_um'] is None:
                h['fehler'] = dict(h['fehler'], text=h['fehler']['text'] + ' ' + marke)
            else:
                h['erzeugt_um'] = (datetime.fromisoformat(h['erzeugt_um']) + timedelta(microseconds=self.herz_nr)).isoformat()
            self.ce.json_schreiben(pfad, h)
        else:
            h = json.loads(pfad.read_text(encoding='utf-8'))
        ende = time.monotonic() + V2
        while True:
            self.laden(page)
            wert = page.locator('#p-ro_herz').evaluate('''n=>({zustand:n.dataset.zustand,ausfall:n.dataset.dienstAusfall,
              dauer_original:n.querySelector('[data-herz-status]')?.getAttribute('title')||null,
              erzeugt:n.dataset.erzeugt||null,rot:n.classList.contains('ks-rot'),
              text:n.textContent.replace(/\\s+/g,' ').trim(),alter:n.querySelector('.ks-alter')?.textContent||null,
              rotzeilen:[...n.querySelectorAll('.ks-fehler')].map(e=>e.textContent.replace(/\\s+/g,' ').trim()),
              laufzeiten:[...n.querySelectorAll('.ks-laufalter')].map(e=>({zeit:e.dataset.laufzeit,text:e.textContent.trim()}))})''')
            uebernommen = (wert['erzeugt'] == h['erzeugt_um']) if h['erzeugt_um'] is not None else (marke is None or marke in wert['text'])
            if uebernommen and wert['zustand'] == h['zustand'] and (h['erzeugt_um'] is None or wert['alter']):
                break
            if time.monotonic() >= ende:
                raise ValueError('V8: Herzschlag-Attrappe nicht übernommen (Marke nicht im DOM)')
        andere = page.locator('.teil:not(#p-ro_herz)').evaluate_all('ns=>ns.filter(n=>n.classList.contains("ks-rot")).map(n=>n.dataset.id)')
        return dict(wert, andere_rot=andere)

    def herzschlag(self, page, huellen):
        """P-Herzschlag (Plan E18, §8 (a)-(g)): Attrappen-Lagen durch Quelle, Sammler-Weg und Seite; echte Gegenprobe.

        Nur lesend: GET bei GitHub, Postfach lesen, Dateien lesen. Attrappen und Probe nur unter _runtime/w3/probe.
        Planfall -> Fallname: siehe `PLANFAELLE`.
        """
        original = self.ziel / 'assets/daten/herzschlag.json'
        gesichert = original.read_text(encoding='utf-8')
        basis = self.ziel / 'herz-faelle'
        # Andere Kacheln können unabhängig von E18 rot sein (z. B. alte Quelle): nur die Abweichung zählt.
        andere_vorher = set(self.herz_dom(page, json.loads(gesichert))['andere_rot'])
        def bauen():
            """Alle Fälle frisch mit aktueller Uhr: Altersgrenzen (12 h, 120 s, 3 h) dürfen nicht über die Laufzeit der Prüfung driften."""
            jetzt = datetime.now(timezone.utc)

            def iso(vor):
                return (jetzt - timedelta(seconds=vor)).isoformat()

            def zeile(erg='gesendet', vor=60, ticket='100', kid='9000', sitzung='S-1', verzug=10.0):
                return {'zeit': iso(vor), 'empfangen': iso(vor), 'zugestellt': iso(vor) if erg == 'gesendet' else None,
                        'ticket': ticket, 'kommentar_id': kid, 'erstellt': iso(vor), 'autor': 'x', 'orca_bin': 'o',
                        'orca_quelle': 'PATH', 'ergebnis': erg, 'grund': None, 'sitzung': sitzung,
                        'verzug_s': verzug if erg == 'gesendet' else None}

            def url(z):
                return f"https://github.com/Hans-Henschel/kalter-stern/issues/{z['ticket']}#issuecomment-{z['kommentar_id']}"

            def post(z, an=None, vor=30, geliefert=True, read=1, adresse=None, vorschau='V'):
                return {'to_handle': an or 'orca_session_id:' + z['sitzung'], 'created_at': iso(vor),
                        'delivered_at': iso(vor) if geliefert else None, 'read': read,
                        'body': f"Neuer Kommentar an ticket-{z['ticket']}: {vorschau} - {adresse or url(z)}\nAutomatisch"}

            def fuenf_zeilen(ab=3000):
                return [zeile(vor=ab - 100 * i, ticket=str(100 + i), kid=str(9000 + i), sitzung=f'S-{i}') for i in range(5)]

            fuenf = fuenf_zeilen()
            gesund = {'postfach': [post(z) for z in fuenf]}
            z0 = fuenf[0]
            kaputt = (json.dumps(fuenf[0]) + '\n{kaputt\n' + ''.join(json.dumps(z) + '\n' for z in fuenf[1:])).encode('utf-8')
            halb = (''.join(json.dumps(z) + '\n' for z in fuenf) + '{"zeit": "halb').encode('utf-8')
            rot_keine = lambda d: not d['rotzeilen']  # noqa: E731
            # 2h: erste Zeile endet auf eine ANDERE Adresse; die gesuchte ID steht nur im Vorschautext und in einer späteren Zeile.
            fremd = dict(z0, ticket='999', kommentar_id='1')
            vorschau_fremd = dict(post(fremd), body=f"Neuer Kommentar an ticket-999: V #issuecomment-{z0['kommentar_id']} - {url(fremd)}" + chr(10) + url(z0),
                                  to_handle='orca_session_id:' + z0['sitzung'])
            # (Fallname, Konfiguration, Protokollzeilen, Optionen, Prüfung(Hülle, DOM)) in der Reihenfolge des Plans §8 P-Herzschlag.
            faelle = [
                ('d2-datei-fehlt', gesund, None, {}, lambda h, d: h['zustand'] == 'ok' and h['daten']['protokoll']['vorhanden'] is False
                    and 'Protokoll fehlt (' in d['text'] and 'Dauerprozess: läuft' in d['text']
                    # W12 E4: Wortanzeige, unveränderter Rohstatus im Tooltip.
                    and d['dauer_original'] == 'Original: online' and 'noch keine Zeilen' not in d['text']
                    and any(r.startswith('Protokoll fehlt') for r in d['rotzeilen'])),
                ('d2-datei-leer', gesund, [], {}, lambda h, d: h['daten']['protokoll']['zeilen'] == 0 and 'noch keine Zeilen' in d['text']
                    and 'Protokoll fehlt' not in d['text']),
                ('d4a-endzeile-jung', gesund, None, {'roh': halb, 'mtime_alter': 10},
                    lambda h, d: h['daten']['protokoll']['unlesbar'] == 0 and h['daten']['protokoll']['endzeile_unvollstaendig_seit_s'] is None and rot_keine(d)),
                ('d4c-endzeile-alt', gesund, None, {'roh': halb, 'mtime_alter': 300},
                    lambda h, d: h['daten']['protokoll']['unlesbar'] == 0 and any('unvollständig seit' in r for r in d['rotzeilen'])),
                ('d4b-beschaedigt', gesund, None, {'roh': kaputt},
                    lambda h, d: h['zustand'] == 'ok' and h['daten']['protokoll']['unlesbar'] == 1 and 'unlesbare Protokollzeilen: 1' in d['rotzeilen']),
                ('dauer-veraltet', dict(gesund, dauer_status='veraltet'), fuenf, {}, lambda h, d: h['daten']['dauer']['status'] == 'veraltet' and d['ausfall'] == 'true'),
                ('dauer-fehlt', dict(gesund, dauer_status='fehlt'), fuenf, {}, lambda h, d: h['daten']['dauer']['status'] == 'fehlt' and d['ausfall'] == 'true'),
                ('dauer-unlesbar', dict(gesund, dauer_status='unlesbar'), fuenf, {}, lambda h, d: h['daten']['dauer']['status'] == 'unlesbar' and d['ausfall'] == 'true'),
                ('d8-1-angekommen', gesund, fuenf, {}, lambda h, d: 'angekommen 5 von 5 · gelesen 5' in d['text'] and rot_keine(d) and d['ausfall'] == 'false'),
                ('d8-2-nicht-im-postfach', dict(gesund, postfach=gesund['postfach'][:4]), fuenf, {},
                    lambda h, d: 'angekommen 4 von 5' in d['text'] and 'nicht prüfbar (nicht im Postfach): 1' in d['text'] and rot_keine(d)),
                ('d8-2b-fenster-deckt-nicht', dict(gesund, postfach=[post(dict(z0, ticket='1', kommentar_id='1'), vor=5)] * 1000), fuenf, {},
                    lambda h, d: 'nicht prüfbar (nicht im Postfach): 5' in d['text'] and rot_keine(d)),
                ('d8-2c-unzugestellt-3h', gesund, fuenf + [zeile('unzugestellt', vor=600, ticket='555')], {},
                    lambda h, d: 'angekommen 5 von 5' in d['text'] and any(r.startswith('nicht zugestellt: 1 (unzugestellt)') and '#555' in r for r in d['rotzeilen'])),
                ('d8-2c-unzugestellt-aelter-3h', gesund, fuenf + [zeile('unzugestellt', vor=3 * 3600 + 60, ticket='555')], {},
                    lambda h, d: rot_keine(d) and '1 unzugestellt' in d['text']),
                ('d8-2c2-fehler-neben-erfolg', gesund, fuenf_zeilen(7200) + [zeile('fehler', vor=600, ticket='321')], {},
                    lambda h, d: 'angekommen 5 von 5' in d['text'] and any(r.startswith('nicht zugestellt: 1 (fehler)') and '#321' in r for r in d['rotzeilen'])),
                ('d8-2c3-keine-sitzung-neutral', gesund, fuenf + [zeile('keine_sitzung', vor=600)], {}, lambda h, d: 'ohne Sitzung: 1 (3 h)' in d['text'] and rot_keine(d)),
                ('d8-2d-keine-zustellung-24h', gesund, [zeile(vor=25 * 3600)], {}, lambda h, d: 'keine Zustellung in 24 h – Empfang nicht geprüft' in d['text'] and rot_keine(d)),
                ('d8-2e-ohne-zustellmarke-alt', dict(gesund, postfach=[post(z0, vor=400, geliefert=False)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: any('im Postfach, nicht zugestellt: #100' in r for r in d['rotzeilen'])),
                ('d8-2e-offen-jung-ab-created_at', dict(gesund, postfach=[post(z0, vor=30, geliefert=False)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: 'noch offen: 1' in d['text'] and rot_keine(d)),  # Sendung 3000 s alt, Nachricht 30 s: Alter ab created_at
                ('d8-2f-ungelesen', dict(gesund, postfach=[post(z0, read=0)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: 'zugestellt, ungelesen: 1' in d['text'] and rot_keine(d)),
                ('d8-2g-url-praefix', dict(gesund, postfach=[post(z0, adresse=url(z0) + '9')] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and 'nicht prüfbar (nicht im Postfach): 1' in d['text'] and rot_keine(d)),
                ('d8-2h-id-nur-im-vorschautext', dict(gesund, postfach=[vorschau_fremd] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and 'nicht prüfbar (nicht im Postfach): 1' in d['text'] and rot_keine(d)),
                ('d8-2i-zwei-treffer', dict(gesund, postfach=[post(z0, vor=10), post(z0, vor=5000), post(z0, vor=300, geliefert=False)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and any('im Postfach, nicht zugestellt: #100' in r for r in d['rotzeilen'])),
                ('d8-2j-andere-sitzung', dict(gesund, postfach=[post(z0, an='orca_session_id:ANDERE')] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and h['daten']['empfang']['nicht_im_postfach'] == 1 and rot_keine(d)),
                ('d8-2k-nur-run-adresse', dict(gesund, postfach=[post(z0, an='run:r1')] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: 'nicht prüfbar (an Lauf adressiert): 1' in d['text'] and rot_keine(d)),
                ('d8-4-orca-fehlt', gesund, fuenf, {'orca_fehlt': True},
                    lambda h, d: h['zustand'] == 'ok' and 'Empfang nicht prüfbar:' in d['text'] and rot_keine(d) and '5 versendet' in d['text']),
                ('e-eintrag-30h', gesund, [zeile(vor=30 * 3600)], {}, lambda h, d: d['ausfall'] == 'false' and rot_keine(d)),
            ]
            return {'faelle': faelle, 'gesund': gesund, 'fuenf': fuenf, 'kaputt': kaputt}

        ergebnisse = []

        try:
            for nr in range(len(bauen()['faelle'])):
                name, cfg, zeilen, opt, pruefung = bauen()['faelle'][nr]
                h = self.herz_fall(name, basis / name, cfg, zeilen, **opt)
                dom = self.herz_dom(page, h)
                ergebnisse.append({'fall': name, 'ok': bool(pruefung(h, dom)) and set(dom['andere_rot']) == andere_vorher,
                                   'zustand': h['zustand'], 'dom': dom})
            # (d4b) Quelle `ok` auch im zweiten Lauf bei dauerhaft beschädigter Zeile.
            frisch = bauen()
            zweiter = self.herz_fall('d4b-zweiter-lauf', basis / 'd4b-beschaedigt', frisch['gesund'], None, roh=frisch['kaputt'])
            ergebnisse.append({'fall': 'd4b-zweiter-lauf', 'ok': zweiter['zustand'] == 'ok' and zweiter['daten']['protokoll']['unlesbar'] == 1})
            # (d8-4) echte Messung: Dauer des einen Aufrufs `orca orchestration inbox` in 3 Läufen (nur lesend).
            ergebnisse.append(self.herz_orca_dauer())
            # (a)-(c) echter Sammler-Lauf zwischen A und B, Hülle und DOM feldweise.
            ergebnisse.append(self.herz_echt(page, huellen))
        finally:
            original.write_text(gesichert, encoding='utf-8')
        self.speichern('P-Herzschlag', 'faelle.json', ergebnisse)
        nicht = next((r['nicht_auswertbar'] for r in ergebnisse if r.get('nicht_auswertbar')), None)
        if nicht:
            # Nie als Übereinstimmung werten: Vergleichsquelle (`lage`) oder stabiles A = B fehlt.
            self.offen('P-Herzschlag', 'nicht auswertbar: ' + nicht)
            return
        self.ergebnis('P-Herzschlag', all(r['ok'] for r in ergebnisse), ergebnisse,
                      ['Zuwachs beschädigter Zeilen (f1) und ausgefallene Takte (f2) misst die E18-Nachmessung, nicht dieser Lauf'])

    def herz_orca_dauer(self):
        """Echter Aufruf des Postfachs, dreimal (nur lesend), Dauer als Messwert ohne Soll; Obergrenze 8 s ist die der Quelle."""
        import herzschlag as hz
        dauern = []
        for _ in range(3):
            beginn = time.monotonic()
            p = subprocess.run([*hz._orca_weg(), 'orchestration', 'inbox', '--limit', '1000', '--full', '--json'], capture_output=True,
                               text=True, encoding='utf-8', timeout=60, **verborgen_kwargs())
            dauern.append(round(time.monotonic() - beginn, 2))
            if p.returncode != 0:
                return {'fall': 'd8-4-orca-dauer', 'ok': False, 'nicht_auswertbar': f'orca inbox Exit {p.returncode}: {p.stderr.strip()[:200]}', 'dauer_s': dauern}
        return {'fall': 'd8-4-orca-dauer', 'ok': max(dauern) < 8, 'dauer_s': dauern}

    PLANFAELLE = {
        'd2': 'd2-datei-fehlt, d2-datei-leer',
        'd4a': 'd4a-endzeile-jung', 'd4b': 'd4b-beschaedigt, d4b-zweiter-lauf', 'd4c': 'd4c-endzeile-alt',
        'dauer': 'dauer-veraltet, dauer-fehlt, dauer-unlesbar',
        'd8-1': 'd8-1-angekommen', 'd8-2': 'd8-2-nicht-im-postfach', 'd8-2b': 'd8-2b-fenster-deckt-nicht',
        'd8-2c': 'd8-2c-unzugestellt-3h, d8-2c-unzugestellt-aelter-3h', 'd8-2c2': 'd8-2c2-fehler-neben-erfolg',
        'd8-2c3': 'd8-2c3-keine-sitzung-neutral', 'd8-2d': 'd8-2d-keine-zustellung-24h',
        'd8-2e': 'd8-2e-ohne-zustellmarke-alt, d8-2e-offen-jung-ab-created_at', 'd8-2f': 'd8-2f-ungelesen',
        'd8-2g': 'd8-2g-url-praefix', 'd8-2h': 'd8-2h-id-nur-im-vorschautext', 'd8-2i': 'd8-2i-zwei-treffer',
        'd8-2j': 'd8-2j-andere-sitzung', 'd8-2k': 'd8-2k-nur-run-adresse', 'd8-4': 'd8-4-orca-fehlt, d8-4-orca-dauer',
        'e': 'e-eintrag-30h', 'a-c': 'a-c-echt (echter Sammler-Lauf A–B)',
    }

    @staticmethod
    def herz_protokoll_unabhaengig(pfad, jetzt):
        """Eigener Zähler (nicht die Funktion der Quelle): Zeilen, letzte Zeiten, Zählung der letzten 24 h je Ergebnis."""
        zeilen, unlesbar = [], 0
        if pfad.is_file():
            teile = pfad.read_bytes().decode('utf-8', errors='replace').split('\n')[:-1]
            for roh in teile:
                if not roh.strip():
                    continue
                try:
                    z = json.loads(roh)
                    z['_s'] = datetime.fromisoformat(z['zeit'].replace('Z', '+00:00')).timestamp()
                    zeilen.append(z)
                except (ValueError, KeyError, TypeError, AttributeError):
                    unlesbar += 1
        frisch = [z for z in zeilen if jetzt - z['_s'] <= 24 * 3600]
        namen = ('gesendet', 'eigen', 'gefiltert', 'keine_sitzung', 'unzugestellt', 'fehler', 'abgelegt')
        zaehl = {n: sum(z['ergebnis'] == n for z in frisch) for n in namen}
        zaehl['sonstige'] = sum(z['ergebnis'] not in namen for z in frisch)
        gesendet = [z for z in zeilen if z['ergebnis'] == 'gesendet']
        return {'zeilen': len(zeilen), 'unlesbar': unlesbar, 'letzter': zeilen[-1]['_s'] if zeilen else None,
                'versand': gesendet[-1]['_s'] if gesendet else None,
                'verzug': gesendet[-1].get('verzug_s') if gesendet else None, 'zaehlung': zaehl,
                'verspaetet': sum(z['ergebnis'] == 'gesendet' and (z.get('verzug_s') or 0) > 120 for z in frisch)}

    def herz_unabhaengig(self):
        """Unabhängige Lesung von `lage` und Protokoll; lage-Fehler sind keine Zahlen."""
        import herzschlag as hz
        jetzt = datetime.now(timezone.utc)
        p = subprocess.run([sys.executable, 'scripts/herzschlag.py', 'lage'], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8', **verborgen_kwargs())
        grund = None
        if p.returncode != 0:
            grund = f'`herzschlag.py lage` Exit {p.returncode}: {(p.stderr or p.stdout).strip()[:200]}'
        return {'jetzt': jetzt.timestamp(), 'lage_grund': grund,
                'protokoll': self.herz_protokoll_unabhaengig(hz._protokoll_pfad(), jetzt.timestamp())}

    def herz_echt(self, page, huellen):
        """(a)-(c) mit V13-Klammer A–Sammler–B: unabhängige Lesung vor und nach dem Lauf der echten Quelle.

        Stabil (A = B, sonst Wiederholung, höchstens 3) muss die Hülle UND der DOM der Kachel feldweise gleich sein:
        Protokoll (Zeilen, letzter
        Eintrag, letzter Versand mit Verzug, Zählung je Ergebnis, verspätet) und der Alterstext beider Zeilen.
        """
        versuche = []
        for n in range(1, V13 + 1):
            a = self.herz_unabhaengig()
            # Echter Sammler-Lauf (wie P-Ausfall/P-gh-Last) schreibt die Hülle in den Probe-Ausgabeort; die Anzeige liest sie.
            self.ce.sammeln(self.ziel, {'herzschlag': [sys.executable, 'scripts/cockpit_quellen.py', 'herzschlag']})
            h = json.loads((self.ziel / 'assets/daten/herzschlag.json').read_text(encoding='utf-8'))
            b = self.herz_unabhaengig()
            dom = self.herz_dom(page, h, schreiben=False)
            h = h['daten'] if h['zustand'] == 'ok' else None
            if h is None:
                versuche.append({'versuch': n, 'nicht_auswertbar': 'Sammler-Lauf der Quelle herzschlag ausgefallen'})
                continue
            versuch = {'versuch': n, 'A': a, 'B': b, 'dom': dom}
            versuche.append(versuch)
            if a['lage_grund'] or b['lage_grund']:
                versuch['nicht_auswertbar'] = a['lage_grund'] or b['lage_grund']
                continue
            stabil = (a['protokoll']['zeilen'] == b['protokoll']['zeilen']
                      and a['protokoll']['zaehlung'] == b['protokoll']['zaehlung'])
            if not stabil:
                versuch['instabil'] = True
                continue
            pa, pq = a['protokoll'], h['protokoll']
            ps = re.search(r'(\d+) versendet · (\d+) eigen · (\d+) gefiltert · (\d+) ohne Sitzung · (\d+) unzugestellt · (\d+) Fehler · (\d+) abgelegt · (\d+) sonstige · davon verspätet: (\d+)', dom['text'])

            def minuten_ok(eintrag, zeit_s):
                """Alterstext der Kachel gleich jetzt - Zeit, Toleranz T = 120 s (V19)."""
                soll_min = (datetime.now(timezone.utc).timestamp() - zeit_s) / 60
                return abs(minuten(eintrag['text']) - soll_min) <= 2

            felder = {
                'zeilen': pq['zeilen'] == pa['zeilen'] and pq['unlesbar'] == pa['unlesbar'],
                'letzter_eintrag': (pq['letzter_eintrag'] is None) == (pa['letzter'] is None)
                                   and (pa['letzter'] is None or abs(datetime.fromisoformat(pq['letzter_eintrag']).timestamp() - pa['letzter']) < 0.01),
                'letzter_versand': (pq['letzte_zustellung'] is None) == (pa['versand'] is None)
                                   and (pa['versand'] is None or (abs(datetime.fromisoformat(pq['letzte_zustellung']['zeit']).timestamp() - pa['versand']) < 0.01
                                                                  and pq['letzte_zustellung']['verzug_s'] == pa['verzug'])),
                'zaehlung_huelle': pq['zaehlung_24h'] == pa['zaehlung'] and pq['verspaetet_24h'] == pa['verspaetet'],
                'zaehlung_dom': bool(ps) and [int(x) for x in ps.groups()] == [pa['zaehlung'][k] for k in ('gesendet', 'eigen', 'gefiltert', 'keine_sitzung', 'unzugestellt', 'fehler', 'abgelegt', 'sonstige')] + [pa['verspaetet']],
                'laufzeit_dom': len(dom['laufzeiten']) == 2 and abs(datetime.fromisoformat(dom['laufzeiten'][0]['zeit']).timestamp() - pa['letzter']) < 0.01
                                and abs(datetime.fromisoformat(dom['laufzeiten'][1]['zeit']).timestamp() - pa['versand']) < 0.01,
                'alterstext': len(dom['laufzeiten']) == 2 and minuten_ok(dom['laufzeiten'][0], pa['letzter']) and minuten_ok(dom['laufzeiten'][1], pa['versand']),
            }
            versuch['felder'] = felder
            if all(felder.values()):
                return {'fall': 'a-c-echt', 'ok': True, 'versuche': n, 'felder': felder}
        grund = next((v['nicht_auswertbar'] for v in reversed(versuche) if 'nicht_auswertbar' in v), None)
        if grund is None and all(v.get('instabil') for v in versuche):
            grund = 'V13: nach drei Klammern kein stabiles A = B (Protokoll wechselte)'
        letzter = versuche[-1]
        return {'fall': 'a-c-echt', 'ok': False, 'nicht_auswertbar': grund, 'versuche': len(versuche),
                'felder': letzter.get('felder'), 'letzter_versuch': {k: v for k, v in letzter.items() if k != 'dom'}}

    MUT_ATTRAPPE = '''import json, os, sys, time
cfg = json.load(open(os.environ['KS_MUT_ATTRAPPE'], encoding='utf-8'))
a = sys.argv[1:]
with open(os.environ['KS_MUT_ATTRAPPE'] + '.aufrufe', 'a', encoding='utf-8') as log:
    log.write(json.dumps(a) + '\\n')
if cfg.get('schlaeft'):
    time.sleep(cfg['schlaeft'])
if cfg.get('gh_exit'):
    print('Attrappe: gh scheitert', file=sys.stderr); raise SystemExit(cfg['gh_exit'])
if a[0] == 'api':
    if cfg.get('kein_json'):
        print('kein json'); raise SystemExit(0)
    print(json.dumps({'total_count': cfg.get('total', len(cfg['artefakte'])), 'artifacts': cfg['artefakte']}))
else:
    if cfg.get('download_exit'):
        print('Attrappe: gh run download scheitert', file=sys.stderr); raise SystemExit(cfg['download_exit'])
    if cfg.get('verlauf') is not None:
        with open(os.path.join(a[a.index('-D') + 1], 'verlauf.jsonl'), 'w', encoding='utf-8') as f:
            f.write(cfg['verlauf'])
'''

    def mut_fall(self, name, ordner, cfg):
        """E20: eine Attrappen-Lage durch die ECHTE Quelle (eigener Prozess, V2) und den echten Sammler-Weg.

        Mehrfachaufruf im selben Ordner: die Hülle behält beim Ausfall die letzte gute Zahl (V19). Der Arbeitsordner
        der Quelle liegt im Probe-Ausgabeort `ordner/ziel` (KS_COCKPIT_ORDNER); nach dem Lauf darf nichts darin liegen.
        """
        ordner.mkdir(parents=True, exist_ok=True)
        skript = ordner / 'mut_attrappe.py'
        skript.write_text(self.MUT_ATTRAPPE, encoding='utf-8')
        konfig = ordner / 'attrappe.json'
        konfig.write_text(json.dumps(cfg), encoding='utf-8')
        log = ordner / 'attrappe.json.aufrufe'
        log.unlink(missing_ok=True)
        neu = {'KS_MUT_ATTRAPPE': str(konfig), 'KS_COCKPIT_ORDNER': str(ordner / 'ziel'),
               'KS_GH_BIN': json.dumps([sys.executable, str(skript)])}
        alt = {k: os.environ.get(k) for k in neu}
        os.environ.update(neu)
        try:
            h = self.ce.sammeln_quelle('mutation_trend', [sys.executable, 'scripts/cockpit_quellen.py', 'mutation_trend'], ordner / 'ziel')
        finally:
            for k, v in alt.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.mut_aufrufe = [json.loads(z) for z in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
        arbeit = ordner / 'ziel' / '.cockpit_arbeit'
        self.mut_rest = [p.name for p in arbeit.iterdir()] if arbeit.is_dir() else []
        self.speichern('P-Mutation', name + '-huelle.json', h)
        return h

    def mut_dom(self, page, h, *, schreiben=True):
        """Hülle als mutation_trend.json einspielen (oder die vom Sammler geschriebene nehmen), Kachel `te_mut` lesen.

        Wie `herz_dom`: eindeutiger `erzeugt_um` je Fall (bei Ausfall mit guter Zahl um Mikrosekunden verschoben),
        ohne guten Lauf trägt der Fehlertext eine eindeutige Marke; gelesen wird erst, wenn der DOM sie trägt.
        """
        pfad = self.ziel / 'assets/daten/mutation_trend.json'
        marke = None
        if schreiben:
            self.mut_nr = getattr(self, 'mut_nr', 0) + 1
            h = dict(h)
            marke = f'[Marke {self.mut_nr}-{time.time_ns()}]'
            if h['erzeugt_um'] is None:
                h['fehler'] = dict(h['fehler'], text=h['fehler']['text'] + ' ' + marke)
            else:
                h['erzeugt_um'] = (datetime.fromisoformat(h['erzeugt_um']) + timedelta(microseconds=self.mut_nr)).isoformat()
            self.ce.json_schreiben(pfad, h)
        else:
            h = json.loads(pfad.read_text(encoding='utf-8'))
        ende = time.monotonic() + V2
        while True:
            self.laden(page)
            # W8: Tabellen-/Verlaufsvertrag auf Details, Ausfallisolation
            # weiterhin auf der unveränderten Startseite prüfen.
            with self.detailseite(page, 'te_mut') as detail:
                # W14 E2/E8: Frische und Listenalter stehen im Detailkopf; Einträge in .detail-liste nach Gruppen.
                wert = detail.locator('#p-te_mut').evaluate(r'''n=>{
                  const norm=x=>x.textContent.trim().replace(/\s+/g,' ');
                  const text=(e,s)=>{const x=e.querySelector(s);return x ? norm(x) : '';};
                  const feld=(e,t)=>{const h=[...e.querySelectorAll('.dl-volltext h3')].find(x=>x.textContent===t);return h?.nextElementSibling ? norm(h.nextElementSibling) : '';};
                  const kopf=document.querySelector('.detail-kopf');
                  return {zustand:n.dataset.zustand,ausfall:n.dataset.dienstAusfall||null,
                    erzeugt:n.dataset.erzeugt||null,rot:n.classList.contains('ks-rot'),
                    text:norm(n),alter:kopf?.querySelector('.ks-alter')?.textContent||null,
                    rotzeilen:[...n.querySelectorAll('.ks-fehler')].map(norm),
                    listenalter:kopf?.querySelector('.ks-listenalter')?.textContent||null,
                    listenstand:kopf?.querySelector('[data-listenstand]')?.dataset.listenstand||null,
                    aelter:[...n.querySelectorAll('.dl-aelter')].map(norm),
                    tabellen:[...n.querySelectorAll('.detail-liste details.dl-gruppe')].map(g=>({
                      ziel:g.dataset.nr,
                      zeilen:[...g.querySelectorAll('details.dl-eintrag')]
                        .sort((a,b)=>Number(a.dataset.pos)-Number(b.dataset.pos))
                        .map(e=>({
                          klasse:e.classList.contains('nolese-zeile') ? 'nolese-zeile' : '',
                          // E8 Nachtrag: Status wird als deutsches Wort angezeigt; Quellvergleich aus Tooltip.
                          zellen:[text(e,'.dl-zeit'),feld(e,'Commit'),e.querySelector('.dl-status [title^="Original: "]')?.getAttribute('title').slice(10) ?? '',
                            feld(e,'Mutanten'),feld(e,'getötet'),feld(e,'überlebt'),
                            feld(e,'Zeitüberschreitung'),feld(e,'Fehler'),text(e,'.dl-quote'),
                            feld(e,'Δ Quote'),feld(e,'Dauer (s)')]}))}))};
                }''')
            uebernommen = (wert['erzeugt'] == h['erzeugt_um']) if h['erzeugt_um'] is not None else (marke is None or marke in wert['text'])
            if uebernommen and wert['zustand'] == h['zustand'] and (h['erzeugt_um'] is None or wert['alter']):
                break
            if time.monotonic() >= ende:
                raise ValueError('V8: Mutations-Trend-Attrappe nicht übernommen (Marke nicht im DOM)')
        andere = page.locator('.teil:not(#p-te_mut)').evaluate_all('ns=>ns.filter(n=>n.classList.contains("ks-rot")).map(n=>n.dataset.id)')
        return dict(wert, andere_rot=andere)

    @staticmethod
    def mut_grund(text, art):
        """Der Grund hinter „Quelle ausgefallen: <art> · “ im Text der Kachel; leer, wenn keiner folgt."""
        m = re.search(r'Quelle ausgefallen: ' + re.escape(art) + r' · (\S[^·]*)', text)
        return m.group(1).strip() if m else ''

    @staticmethod
    def mut_zeile(ziel='z1', datum='2026-12-01T00:00:00Z', status='ok', quote=0.5, mutanten=100, dauer=60.0, commit='a' * 40):
        ok = status == 'ok'
        getoetet = round(quote * mutanten) if ok else None
        return {'datum': datum, 'commit': commit, 'ziel': ziel, 'mutanten': mutanten if ok else None, 'getoetet': getoetet,
                'ueberlebt': mutanten - getoetet if ok else None, 'zeitueberschreitung': 0 if ok else None,
                'fehler': 0 if ok else None, 'quote': quote if ok else None, 'dauer_s': dauer, 'status': status}

    @staticmethod
    def mut_text(*zeilen, ende='\n'):
        return ''.join(json.dumps(z) + ende for z in zeilen)

    @staticmethod
    def mut_md(text):
        """Parst die Markdown-Tabellen von `mutation_trend.py zeigen` (nur hier, nie in der Quelle): {ziel: (Zeilen, aelter)}."""
        erg, ziel = {}, None
        for z in text.splitlines():
            if z.startswith('## '):
                ziel = z[3:].strip()
                erg[ziel] = ([], 0)
            elif z.startswith('| 2') and ziel:
                erg[ziel][0].append([c.strip().strip('`') for c in z.strip().strip('|').split('|')])
            elif ' ältere Einträge im Verlauf' in z and ziel:
                erg[ziel] = (erg[ziel][0], int(z.split()[0]))
        return erg

    def mut_vergleich(self, md, dom):
        """Je Ziel und Zeile Text für Text gleich der Tabelle aus `zeigen`; gleiche Zeilenzahl, gleicher Satz „N ältere Einträge“."""
        if sorted(md) != sorted(t['ziel'] for t in dom['tabellen']):
            return {'ok': False, 'grund': 'Ziele verschieden', 'md': sorted(md), 'dom': [t['ziel'] for t in dom['tabellen']]}
        abweichungen = 0
        saetze = []
        # W14 E8: `zeigen` schreibt ISO-UTC, die Detailseite zeigt Ortszeit (TT.MM.JJJJ HH:MM); Spalte 0 gleich projizieren.
        def norm_zeile(z):
            return [e8_zeit(z[0]), *z[1:]] if z else z
        for t in dom['tabellen']:
            zeilen, aelter = md[t['ziel']]
            gezeigt = [z['zellen'] for z in t['zeilen']]
            abweichungen += abs(len(zeilen) - len(gezeigt)) + sum(norm_zeile(a) != norm_zeile(b) for a, b in zip(zeilen, gezeigt))
            if aelter:
                saetze.append(f'{aelter} ältere Einträge im Verlauf, hier nicht gezeigt.')
        ok = abweichungen == 0 and sorted(saetze) == sorted(dom['aelter'])
        return {'ok': ok, 'abweichungen': abweichungen, 'aelter_saetze': dom['aelter']}

    def mut_artefakt_holen(self, ziel):
        """Echter Holweg wie die Quelle (nur lesend): jüngstes nicht abgelaufenes Artefakt in `ziel`; Prüfsumme der Datei."""
        liste = json.loads(subprocess.run(['gh', 'api', 'repos/{owner}/{repo}/actions/artifacts?name=mutation-trend&per_page=100'],
                                          capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT, timeout=60,
                                          **verborgen_kwargs()).stdout)
        frisch = [a for a in liste['artifacts'] if a['expired'] is False]
        jung = max(frisch, key=lambda a: a['created_at'])
        ziel.mkdir(parents=True, exist_ok=True)
        subprocess.run(['gh', 'run', 'download', str(jung['workflow_run']['id']), '-n', 'mutation-trend', '-D', str(ziel)],
                       capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT, timeout=60, **verborgen_kwargs())
        datei = ziel / 'verlauf.jsonl'
        return {'datei': datei, 'sha256': hashlib.sha256(datei.read_bytes()).hexdigest(), 'artefakt': jung['id']}

    def mut_rate(self):
        """`gh api rate_limit` je Eimer (zählt selbst nicht): {core, graphql, search: used}."""
        r = json.loads(subprocess.run(['gh', 'api', 'rate_limit'], capture_output=True, text=True, encoding='utf-8', check=True,
                                      cwd=ROOT, timeout=60, **verborgen_kwargs()).stdout)['resources']
        return {k: r[k]['used'] for k in ('core', 'graphql', 'search')}

    def mut_echt(self, page):
        """(a) Gleichheit und (h) echter Holweg einmal: V13-Klammer A, Sammler-Lauf von Hand, B, Seite; nur lesend.

        A = B (Prüfsumme der `verlauf.jsonl`) sonst höchstens 3 Wiederholungen. Messbefund-Soll nur unter der
        Ruhe-Bedingung (zwei Leerlauf-Ablesungen mit gleichem `used`), sonst „ungetrennt, Messwert ohne Soll“.
        """
        versuche = []
        for n in range(1, V13 + 1):
            try:
                a = self.mut_artefakt_holen(self.ziel / f'mut-a{n}')
                md_pfad = self.ziel / f'mut-a{n}' / 'zeigen.md'
                md_pfad.unlink(missing_ok=True)
                subprocess.run([sys.executable, 'scripts/mutation_trend.py', 'zeigen', '--verlauf', str(a['datei']), '--md', str(md_pfad)],
                               capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT, timeout=60, **verborgen_kwargs())
                ruhe1, ruhe2 = self.mut_rate(), self.mut_rate()
                vor = self.mut_rate()
                self.ce.sammeln(self.ziel, {'mutation_trend': [sys.executable, 'scripts/cockpit_quellen.py', 'mutation_trend']})
                nach = self.mut_rate()
                b = self.mut_artefakt_holen(self.ziel / f'mut-b{n}')
            except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                return {'fall': 'a-echt', 'ok': False, 'nicht_auswertbar': f'echter Holweg scheitert: {type(exc).__name__}: {str(exc)[:200]}'}
            h = json.loads((self.ziel / 'assets/daten/mutation_trend.json').read_text(encoding='utf-8'))
            dom = self.mut_dom(page, h, schreiben=False)
            versuch = {'versuch': n, 'sha_a': a['sha256'], 'sha_b': b['sha256'], 'zustand': h['zustand']}
            versuche.append(versuch)
            if h['zustand'] != 'ok':
                versuch['nicht_auswertbar'] = 'Sammler-Lauf der Quelle mutation_trend ausgefallen: ' + str((h['fehler'] or {}).get('text'))
                continue
            if a['sha256'] != b['sha256']:
                versuch['instabil'] = True
                continue
            gleich = self.mut_vergleich(self.mut_md(md_pfad.read_text(encoding='utf-8')), dom)
            ruhe = ruhe1 == ruhe2
            delta = {k: nach[k] - vor[k] for k in nach}
            rest, fremd = self.mut_arbeit_rest(self.ziel / '.cockpit_arbeit')
            messung = {'dauer_s': h['dauer_s'], 'rate_delta': delta, 'ruhe': ruhe, 'arbeit_rest': rest, 'arbeit_fremd': fremd,
                       'soll': 'core <= 4 und graphql <= 1, search = 0' if ruhe else 'ungetrennt, Messwert ohne Soll'}
            hart = gleich['ok'] and h['dauer_s'] < V2 and not rest and (delta['search'] == 0 or not ruhe)
            weich = (not ruhe) or (delta['core'] <= 4 and delta['graphql'] <= 1)
            return {'fall': 'a-echt', 'ok': hart, 'versuche': n, 'gleichheit': gleich, 'messung': messung,
                    'messbefund_soll_erfuellt': weich}
        grund = next((v['nicht_auswertbar'] for v in reversed(versuche) if 'nicht_auswertbar' in v), None)
        if grund is None:
            grund = 'V13: nach drei Klammern kein stabiles A = B (das Artefakt entsteht wöchentlich)'
        return {'fall': 'a-echt', 'ok': False, 'nicht_auswertbar': grund, 'versuche': versuche}

    @staticmethod
    def mut_arbeit_rest(arbeit):
        """Reste im Arbeitsordner: (eigene `mutation_trend-*`, fremde). Nur eigene Reste verfehlen (E20); Fremdes wird gemeldet, nicht gewertet."""
        namen = sorted(p.name for p in arbeit.iterdir()) if arbeit.is_dir() else []
        return [n for n in namen if n.startswith('mutation_trend-')], [n for n in namen if not n.startswith('mutation_trend-')]

    @staticmethod
    def mut_statisch(yml_text=None, quelle_text=None):
        """(g) Quelltext von `mutation_trend()` und der Baustein `te_mut`: keine Schwelle, keine Färbung, kein Schreibweg.

        Der Baustein wird vom Anfang seines Zweigs bis zum Anfang des nächsten Bausteins (`{{/* E18`) ausgeschnitten, gesucht
        erst ab dem eigenen Anfang. Ein leerer oder merkmalloser Ausschnitt ist ein Fehler, nie ein Bestehen. P-Z5 (b) wird
        mit derselben Funktion `z5_funde` über beide Python-Dateien wiederholt (Fundstellen im Beleg).
        """
        quelle = quelle_text if quelle_text is not None else (ROOT / 'scripts/cockpit_quellen.py').read_text(encoding='utf-8')
        # K3/E: der Prüfbereich gehört zur Mutation, nicht zu nachfolgenden
        # Quellen. AST-Ende statt 'alles bis LESER' verhindert Fremd-Treffer,
        # ohne Schwellen-/Schreibmuster im Mutations-Leser auszunehmen.
        import ast
        funktion = next(n for n in ast.parse(quelle).body
                        if isinstance(n, ast.FunctionDef) and n.name == 'mutation_trend')
        block = '\n'.join(quelle.splitlines()[:funktion.end_lineno])
        block = block[block.index('MUTATION_GH_SEKUNDEN = '):]
        code = ' '.join(z for z in block.splitlines() if not z.lstrip().startswith('#'))
        yml = yml_text if yml_text is not None else (ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
        # W14 E8: te_mut besteht aus den Kopfkarten (`detail-e8-zahlen`, art "mut") und dem Seitenanker `&o_te_mut_d`.
        a1 = yml.find('{{ else if eq $art "mut" }}')
        e1 = yml.find('{{ else if eq $art "quar" }}', a1) if a1 >= 0 else -1
        a2 = yml.find('x-options: &o_te_mut_d')
        e2 = yml.find('\n  - name:', a2) if a2 >= 0 else -1
        teil1 = yml[a1:e1] if 0 <= a1 < e1 else ''
        teil2 = yml[a2:e2] if 0 <= a2 < e2 else ''
        baustein = (teil1 + '\n' + teil2) if teil1 and teil2 else ''
        merkmal = 'data-feld="daten.zeilen_gesamt"' in baustein and 'ks-mutation-trend.yml' in baustein
        if len(baustein) <= 500 or not merkmal:
            raise ValueError(f'Baustein te_mut nicht ausgeschnitten (Länge {len(baustein)}, Merkmal {merkmal})')
        schreib = [m for m in ('"send"', '"POST"', '"issue"', '"comment"', '"workflow"', '"delete"', '.write_text', 'open(', '--method', '-X') if m in code]
        schwellen = (re.findall(r'(?:quote|alter|delta)\w*\s*(?:<=|>=|<|>)\s*\d', code, re.I)
                     + re.findall(r'\b(?:gt|lt|ge|le)\s+\(?\.(?:JSON\.)?(?:Int|Float|String)\s+"[^"]*(?:quote|alter|delta|tage)', baustein, re.I))
        faerbung = [k for k in ('ks-fehler', 'ks-rot', 'ks-alt', 'data-dienst-ausfall') if k in baustein]
        z5 = z5_funde(ROOT)['python']
        return {'fall': 'g-statisch', 'ok': not (schreib or schwellen or faerbung or z5), 'schreibmuster': schreib,
                'schwellen': schwellen, 'faerbung': faerbung, 'baustein_laenge': len(baustein), 'baustein_merkmal': merkmal,
                'p_z5_python_funde': z5}

    def mut_last(self, echt):
        """(i) Last im Gesamtlauf wie P-gh-Last; der Anteil von E20 je Eimer steht eigens da (aus der Messung von (h)).

        Ist P-gh-Last in diesem Lauf nicht auswertbar, steht (i) als „nicht auswertbar“ mit Grund, nie als bestanden.
        """
        anteil = (echt.get('messung') or {}).get('rate_delta')
        last = self.ergebnisse.get('P-gh-Last')
        if last is None or last.get('status') == 'nicht auswertbar':
            grund = 'P-gh-Last nicht gelaufen' if last is None else str(last.get('grund'))
            return {'fall': 'i-last-im-gesamtlauf', 'ok': False, 'nicht_auswertbar': 'P-gh-Last: ' + grund, 'anteil_e20': anteil}
        return {'fall': 'i-last-im-gesamtlauf', 'ok': last.get('status') == 'bestanden', 'gesamtlauf': last.get('messung'),
                'anteil_e20': anteil}

    def mutation(self, page, huellen):
        """P-Mutation (Plan E20, §8 (a)-(j)): Attrappen-Lagen durch Quelle, Sammler-Weg und Seite; echter Holweg einmal.

        Nur lesend: GET bei GitHub, Artefakt in den Probe-Ordner laden. Attrappen und Probe nur unter _runtime/w3/probe.
        Planfall -> Fallname: siehe `PLANFAELLE_MUT`. (j) Unter der Aufgabe misst die Sitzung nach dem Landen (P-gh, E16).
        """
        original = self.ziel / 'assets/daten/mutation_trend.json'
        gesichert = original.read_text(encoding='utf-8') if original.exists() else None
        basis = self.ziel / 'mut-faelle'
        art = {'id': 15984807794, 'name': 'mutation-trend', 'expired': False, 'created_at': '2026-12-06T11:25:57Z',
               'expires_at': '2027-03-06T09:26:36Z', 'workflow_run': {'id': 47633136908}}
        zeile = self.mut_zeile
        ergebnisse = []

        def mit(verlauf):
            return {'artefakte': [art], 'verlauf': verlauf}

        def gut_cfg():
            jetzt = datetime.now(timezone.utc)
            return mit(self.mut_text(zeile(datum=(jetzt - timedelta(days=2)).strftime('%Y-%m-%dT%H:%M:%SZ'))))

        def ausfall(name, cfg_aus, art_erwartet, text, *, grenze_s=None, letzte_gute=True):
            """(b): erst ein guter Lauf im selben Fallordner (außer b9), dann der Fall; nur die eigene Kachel färbt sich."""
            ordner = basis / name
            gut = self.mut_fall(name + '-gut', ordner, gut_cfg()) if letzte_gute else None
            beginn = time.monotonic()
            aus = self.mut_fall(name, ordner, cfg_aus)
            dauer = time.monotonic() - beginn
            rest = list(self.mut_rest)
            dom = self.mut_dom(page, aus)
            grund = self.mut_grund(dom['text'], art_erwartet)
            ok = (aus['zustand'] == 'ausgefallen' and aus['fehler']['art'] == art_erwartet and text in aus['fehler']['text']
                  and bool(grund) and text in grund
                  and not rest and (grenze_s is None or dauer < grenze_s) and set(dom['andere_rot']) == andere_vorher)
            if letzte_gute:
                ok = ok and (gut['zustand'] == 'ok' and aus['daten'] == gut['daten'] and aus['erzeugt_um'] == gut['erzeugt_um']
                             and '%' in dom['text'] and dom['alter'] is not None)
            else:
                ok = ok and aus['daten'] is None and 'noch keine Daten' in dom['text'] and '%' not in dom['text']
            return {'fall': name, 'ok': ok, 'zustand': aus['zustand'], 'dauer_s': round(dauer, 1), 'rest': rest, 'grund': grund, 'dom': dom}

        def lage(name, cfg, pruefung):
            h = self.mut_fall(name, basis / name, cfg)
            dom = self.mut_dom(page, h)
            return {'fall': name, 'ok': bool(pruefung(h, dom)), 'zustand': h['zustand'], 'dom': dom}

        def zellen(dom, ziel_name):
            return next((t['zeilen'] for t in dom['tabellen'] if t['ziel'] == ziel_name), [])

        try:
            andere_vorher = set(self.mut_dom(page, self.mut_fall('basis', basis / 'basis', gut_cfg()))['andere_rot'])
            # (b) Ausfall: neun Fälle, bei (b1) bis (b8) mit letzter guter Zahl.
            ergebnisse += [
                ausfall('b1-leere-liste', {'artefakte': [], 'total': 0}, 'exit', 'kein Artefakt mutation-trend vorhanden'),
                ausfall('b2-alle-abgelaufen', {'artefakte': [dict(art, expired=True), dict(art, expired=True, id=2)]}, 'exit', 'alle 2 Artefakte mutation-trend abgelaufen'),
                ausfall('b3-gh-exit-1', {'gh_exit': 1}, 'exit', 'gh'),
                ausfall('b4-kein-json', {'kein_json': True, 'artefakte': [art]}, 'ungueltig', 'Expecting value'),
                ausfall('b5-haengt-30-s', {'schlaeft': 75, 'artefakte': [art]}, 'exit', '30', grenze_s=50),
                ausfall('b6-liste-unvollstaendig', {'artefakte': [art], 'total': 5}, 'exit', 'Liste unvollständig'),
                ausfall('b7-abruf-exit-1', {'artefakte': [art], 'download_exit': 1}, 'exit', 'gh run download'),
                ausfall('b8-ohne-verlauf', {'artefakte': [art], 'verlauf': None}, 'exit', 'verlauf.jsonl'),
                ausfall('b9-nie-ein-guter-lauf', {'artefakte': [], 'total': 0}, 'exit', 'kein Artefakt', letzte_gute=False),
            ]
            ok_zeile = zeile()
            faelle = [
                ('c1-leere-datei', mit(''), lambda h, d: h['zustand'] == 'ok' and h['daten']['zeilen_gesamt'] == 0 and 'Verlauf leer' in d['text'] and not d['rotzeilen']),
                ('c2-nur-leerzeilen', mit('\n\n  \n'), lambda h, d: h['zustand'] == 'ok' and 'Verlauf leer' in d['text'] and 'noch keine Verlaufszeile' in d['text'] and not d['rotzeilen']),
                ('c3-beschaedigte-zeile-2', mit(self.mut_text(ok_zeile) + '{kaputt\n'), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'exit' and ':2:' in h['fehler']['text']),
                ('c4-falsche-felder', mit(json.dumps({'datum': 'x'}) + '\n'), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'exit'),
                ('c4-unbekannter-status', mit(self.mut_text(dict(ok_zeile, status='neu'))), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'exit'),
                ('c5-datum-kein-iso', mit(self.mut_text(zeile(datum='gestern'))), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'ungueltig'),
                ('d-fuenf-status', mit(self.mut_text(*[zeile('a', f'2026-11-0{i + 1}T00:00:00Z', s, quote=0.5 + i / 100)
                                                       for i, s in enumerate(('ok', 'kein_bericht', 'unlesbar', 'budget_gesperrt', 'job_ausgefallen'))],
                                                     zeile('a', '2026-11-06T00:00:00Z', quote=0.6), zeile('b', '2026-11-01T00:00:00Z'))),
                    lambda h, d: [z['zellen'][2] for z in zellen(d, 'a')] == ['ok', 'kein_bericht', 'unlesbar', 'budget_gesperrt', 'job_ausgefallen', 'ok']
                    and all(z['zellen'][3:10] == ['–'] * 7 and z['klasse'] == 'nolese-zeile' for z in zellen(d, 'a')[1:5])
                    and zellen(d, 'a')[5]['zellen'][9] == '–' and zellen(d, 'a')[5]['zellen'][8] == '60.00 %'  # Δ nach Nicht-ok-Zeile (Plan §8 d)
                    and zellen(d, 'b')[0]['zellen'][8] == '50.00 %' and zellen(d, 'b')[0]['klasse'] == ''
                    and not re.search(r'(?<![\d.])0(\.00)? %', d['text']) and not d['rotzeilen'] and not d['rot']),
                ('e-delta-verschachtelt', mit(self.mut_text(zeile('a', '2026-12-01T00:00:00Z', quote=0.5), zeile('b', '2026-12-01T12:00:00Z', quote=0.9),
                                                            zeile('a', '2026-12-02T00:00:00Z', quote=0.55), zeile('b', '2026-12-02T12:00:00Z', quote=0.8),
                                                            zeile('a', '2026-12-03T00:00:00Z', quote=0.54))),
                    lambda h, d: [z['zellen'][9] for z in zellen(d, 'a')] == ['–', '+5.00 pp', '-1.00 pp'] and [z['zellen'][9] for z in zellen(d, 'b')] == ['–', '-10.00 pp']),
                ('e-fenster-31', mit(self.mut_text(*[zeile(datum=f'2026-11-{i + 1:02d}T00:00:00Z' if i < 30 else '2026-12-01T00:00:00Z') for i in range(31)])),
                    lambda h, d: len(zellen(d, 'z1')) == 30 and d['aelter'] == ['1 ältere Einträge im Verlauf, hier nicht gezeigt.']),
            ]
            for name, cfg, pruefung in faelle:
                ergebnisse.append(lage(name, cfg, pruefung))
            # (f) Alter: volle Tage, Toleranz T = 120 s, Tagesgrenze 23 h 59 min / 24 h 1 min.
            for name, stunden in (('f-alter-23h50', 23 + 50 / 60), ('f-alter-24h10', 24 + 10 / 60)):
                datum = (datetime.now(timezone.utc) - timedelta(hours=stunden)).strftime('%Y-%m-%dT%H:%M:%SZ')
                h = self.mut_fall(name, basis / name, mit(self.mut_text(zeile(datum=datum))))
                dom = self.mut_dom(page, h)
                zeit = datetime.fromisoformat(datum.replace('Z', '+00:00')).timestamp()
                erlaubt = {f'Alter {int(max(0, datetime.now(timezone.utc).timestamp() + d - zeit) // 86400)} Tage' for d in (-120, 0, 120)}
                # Abstand 10 min zur Tagesgrenze: die Toleranz ±120 s trennt beide Seiten eindeutig, es gilt genau ein Text.
                ergebnisse.append({'fall': name, 'ok': len(erlaubt) == 1 and dom['listenalter'] in erlaubt and dom['listenstand'] == datum, 'alter': dom['listenalter'], 'erlaubt': sorted(erlaubt)})
            ergebnisse.append(self.mut_statisch())
            echt = self.mut_echt(page)
            ergebnisse.append(echt)
            ergebnisse.append(self.mut_last(echt))
        except ValueError as exc:
            self.offen('P-Mutation', str(exc))
            return
        finally:
            if gesichert is not None:
                original.write_text(gesichert, encoding='utf-8')
        self.speichern('P-Mutation', 'faelle.json', ergebnisse)
        nicht = next((r['nicht_auswertbar'] for r in ergebnisse if r.get('nicht_auswertbar')), None)
        if nicht:
            self.offen('P-Mutation', 'nicht auswertbar: ' + nicht)
            return
        self.ergebnis('P-Mutation', all(r['ok'] for r in ergebnisse), ergebnisse,
                      ['(j) Unter der Aufgabe KS_cockpit_takt und das echte Ablaufen des Artefakts misst die Sitzung nach dem Landen'])

    PLANFAELLE_MUT = {
        'a': 'a-echt (echter Holweg, A = B)', 'b1': 'b1-leere-liste', 'b2': 'b2-alle-abgelaufen', 'b3': 'b3-gh-exit-1',
        'b4': 'b4-kein-json', 'b5': 'b5-haengt-30-s', 'b6': 'b6-liste-unvollstaendig', 'b7': 'b7-abruf-exit-1',
        'b8': 'b8-ohne-verlauf', 'b9': 'b9-nie-ein-guter-lauf', 'c1': 'c1-leere-datei', 'c2': 'c2-nur-leerzeilen',
        'c3': 'c3-beschaedigte-zeile-2', 'c4': 'c4-falsche-felder, c4-unbekannter-status', 'c5': 'c5-datum-kein-iso',
        'd': 'd-fuenf-status', 'e': 'e-delta-verschachtelt, e-fenster-31', 'f': 'f-alter-23h50, f-alter-24h10',
        'g': 'g-statisch', 'h': 'a-echt (Messung rate_limit; dauer_s; Arbeitsordner)', 'i': 'i-last-im-gesamtlauf',
    }

    def ausfall_halte(self, page):
        """W9-A: halte-Ausfall betrifft Zahlen/Zeilen, nicht die eigene Tafel-Quelle."""
        pfad = self.ziel / 'assets/daten/halte.json'
        original = json.loads(pfad.read_text(encoding='utf-8'))
        try:
            self.ce.json_schreiben(pfad, dict(original, zustand='ausgefallen',
                fehler={'art': 'exit', 'text': 'E15 halte', 'seit': datetime.now(UTC).isoformat()}))
            ende = time.monotonic() + V2  # E219/V2: 120 s Übernahme, wie f7/f8.
            while True:
                self.laden(page)
                # W9-A/R3: ht_tafel liest tafel.json und halte als Subrequest.
                # Nur dessen nolese-Kasten belegt die Übernahme; Tafel-Stand
                # und Tafel-Alter dürfen bei einem halte-Ausfall weiterleben.
                tafel = page.locator('#p-ht_tafel').evaluate('''n=>{
                const h=[...n.querySelectorAll('.nolese')].find(
                    h=>h.textContent.includes('Zum Abhaken nicht lesbar'));
                return ({nolese:!!h, hinweis:h?h.textContent:null,
                zaehler:n.querySelectorAll('.ks-tafel-zaehler').length,
                zeilen:n.querySelectorAll('.ks-abhaken').length,
                alter:n.querySelectorAll('.ks-tafel-zaehler .ks-alter').length,
                letzte:n.querySelectorAll('.ks-tafel-zaehler[data-erzeugt]').length});}''')
                if (tafel['nolese'] and tafel['hinweis'] is not None
                        and 'Zum Abhaken nicht lesbar' in tafel['hinweis']):
                    break
                if time.monotonic() >= ende:
                    raise ValueError('V8: Halte-Ausfall nicht übernommen')
            ok = (tafel['nolese'] and tafel['hinweis'] is not None
                  and 'Zum Abhaken nicht lesbar' in tafel['hinweis']
                  and tafel['zaehler'] == 0 and tafel['zeilen'] == 0
                  and tafel['alter'] == 0 and tafel['letzte'] == 0)
            row = {'fall': 'ht_tafel', 'ok': ok, 'kacheln': [], 'tafel': tafel}
            self.speichern('P-Ausfall', 'ht_tafel.json', row)
            return row
        finally:
            self.ce.json_schreiben(pfad, original)

    def ausfall_wiedervorlagen(self, page, *, haengt=False):
        """f7/f8: echte Leser/Sammler; externe Park-CLI scheitert/hängt."""
        fall = 'f8' if haengt else 'f7'
        # V9: Kindprozesse schreiben ausschließlich in diesen Probe-Ausgabeort;
        # KS_ABLAGE_ORDNER bleibt ungesetzt, Worker und gh lesen echte Quellen.
        code = f'''import os, sys, subprocess
sys.path.insert(0, {str(ROOT / 'scripts')!r})
os.environ['KS_COCKPIT_ORDNER'] = {str(self.ziel)!r}
os.environ['KS_COCKPIT_PORT'] = '8081'
os.environ.pop('KS_ABLAGE_ORDNER', None)
os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
import cockpit_quellen as cq
original = cq.aufruf
def lesen(args, **kwargs):
    if sys.argv[2] == 'haengt' and any(str(a).endswith('park_wiedervorlage.py') for a in args):
        import threading
        threading.Event().wait()  # V2: real vom äußeren Sammler beenden lassen.
    if sys.argv[2] == 'ausfall' and any(str(a).endswith('park_wiedervorlage.py') for a in args):
        raise subprocess.CalledProcessError(1, args, stderr='E15 f7: Wiedervorlagen-Quelle ausgefallen')
    return original(args, **kwargs)
cq.aufruf = lesen
raise SystemExit(cq.main([sys.argv[1], *sys.argv[3:]]))
'''
        def sammeln(modus):
            self.ce.sammeln(self.ziel, {q: [sys.executable, '-c', code, q, modus]
                for q in ('wiedervorlagen', 'vergessen')})
            h = self.huellen()
            for q in ('wiedervorlagen', 'vergessen'):
                self.speichern('P-Ausfall', fall + '-' + q + '-' + modus + '.json', h[q])
            return h['wiedervorlagen'], h['vergessen']
        _, vorher = sammeln('gut')
        w, v = sammeln('haengt' if haengt else 'ausfall')
        ende = time.monotonic() + V2  # V2: technische Bereitschaft, kein stilles Limit.
        while True:
            self.laden(page)
            gesehen = page.locator('.teil[data-quelle="wiedervorlagen"],.teil[data-quelle="vergessen"]').evaluate_all(
                '(ns)=>ns.map(n=>({q:n.dataset.quelle,z:n.dataset.zustand,t:n.dataset.erzeugt}))')
            if (gesehen and {n['q'] for n in gesehen} == {'wiedervorlagen', 'vergessen'}
                    and all(n['z'] == {'wiedervorlagen': w, 'vergessen': v}[n['q']]['zustand']
                        and n.get('t') == {'wiedervorlagen': w, 'vergessen': v}[n['q']]['erzeugt_um'] for n in gesehen)):
                break
            if time.monotonic() >= ende:
                raise ValueError('V8: Wiedervorlagen-Ausfall nicht übernommen')
        snap = page.locator('.teil').evaluate_all('''ns=>ns.map(n=>({id:n.dataset.id,q:n.dataset.quelle,
            rot:n.classList.contains('ks-rot'),gelb:n.classList.contains('ks-alt')}))''')
        target = [n for n in snap if n['q'] == 'wiedervorlagen']
        others = [n for n in snap if n['q'] != 'wiedervorlagen' and (n['rot'] or n['gelb'])]
        # §4: alle unabhängigen Werte bleiben exakt erhalten, nur dieses Feld null.
        unveraendert = (vorher['zustand'] == v['zustand'] == 'ok'
            and unabhaengige_werte(vorher['daten']) == unabhaengige_werte(v['daten']))
        # Bereich kann zugeklappt sein; der gerenderte Inhalt zählt, nicht Sichtbarkeit.
        hinweis = page.locator('#p-vg_liste').text_content()
        ok = (w['zustand'] == 'ausgefallen' and {n['id'] for n in target} == {'wv_kpi', 'wv_tab', 'wv_art'}
            and all(n['rot'] for n in target)
            and not others and unveraendert and v['daten']['faellige_wiedervorlagen'] is None
            and 'Quelle Wiedervorlagen ausgefallen' in hinweis
            and w['fehler']['art'] == ('zeitgrenze' if haengt else 'exit'))
        row = {'fall': fall, 'ok': ok, 'kacheln': snap, 'andere_verfaerbt': others,
               'vergessen_zustand': v['zustand'], 'unabhaengige_werte_gleich': unveraendert,
               'hinweis_dom': hinweis}
        self.speichern('P-Ausfall', fall + '.json', row)
        return row

    def sammler_mit_raten(self):
        """Sammler unverändert, parallel nur lesende Rate-Limit-Abtastung."""
        messungen = []

        def lesen():
            rates = json.loads(self.aufruf(['gh', 'api', 'rate_limit'],
                'P-gh-Last', 'rate-' + str(len(messungen))))['resources']
            messungen.append((time.time(), rates))

        lesen()
        # Ein Sammler, keine Parallelisierung seiner Quellen. wait begrenzt
        # nur den Leseabstand, niemals die Laufzeit des Sammlers (V2 bleibt).
        with ThreadPoolExecutor(max_workers=1) as pool:
            lauf = pool.submit(self.sammler, 'sammler1')
            while True:
                fertig, _ = wait({lauf}, timeout=RATE_TAKT_S)
                lesen()
                if fertig:
                    huellen = lauf.result()
                    break
        self.speichern('P-gh-Last', 'rate-verlauf.json', {
            'messungen': messungen,
            'hinweis': 'GET /rate_limit zählt nicht gegen search; '
                       'sekundäre API-Limits gelten weiterhin.'})
        return huellen, messungen

    # Quellen, die nachweislich kein gh aufrufen (Quelltext von cockpit_quellen.py gelesen); jede andere, auch eine neue,
    # zählt als gh-Quelle: ein Lauf ohne ihre Hülle ist unvollständig (Audit R3, vorher feste Liste ohne herzschlag, mutation_trend).
    KEIN_GH = ('realkosten', 'limits', 'routinen', 'tests_quarantaene', 'system', 'leistung', 'graph', 'modelle', 'hooks_skripte', 'modell_hinweise')

    @classmethod
    def gh_quellen(cls):
        import cockpit_erzeuger
        return tuple(q for q in cockpit_erzeuger.QUELLEN if q not in cls.KEIN_GH)

    def gh_last(self, messungen, huellen, index):
        # §8/V13: nur ein vollständiger Lauf ist auswertbar, keine letzte gute
        # Zahl als Beweis. Handgriffe kommen aus der Quelle halte (§4).
        # graph liest ausschließlich lokale Quittungen/Prozesszustände, kein gh.
        quellen = self.gh_quellen()
        fehler = [q for q in quellen if q not in huellen or huellen[q]['zustand'] != 'ok'
                  or q in index.get('schreibfehler', {})]
        if fehler:
            self.offen('P-gh-Last', 'Unvollständiger Sammler-Lauf; gh-Quellen nicht ok: ' + ', '.join(fehler))
            return
        try:
            delta = rate_verlauf(messungen)
            self.ergebnis('P-gh-Last', delta['search'] == 0, delta,
                [f'§8 BAUCH {k}: {delta[k]} > 125' for k in ('core', 'graphql') if delta[k] > 125])
        except ValueError as exc:
            self.offen('P-gh-Last', str(exc))

    def run(self,glance,browser,nur=None):
        sys.path.insert(0,str(ROOT/'scripts'))
        import cockpit_erzeuger
        import cockpit_quellen
        from playwright.sync_api import sync_playwright, Error
        self.ce,self.cq,self.pw_error = cockpit_erzeuger,cockpit_quellen,Error
        if (self.ziel/'assets/daten/index.json').exists():
            raise ValueError('Frischer Probe-Unterordner erforderlich')
        ausgewaehlt = set(nur or KENNUNGEN)
        if 'P-Ampel' in ausgewaehlt:
            self.ampel_kollisionsprobe()
        vergleich_noetig = bool(ausgewaehlt & {'P-Z2', 'P-Ampel', 'P-Test'})
        a = self.direkt('A1') if vergleich_noetig else None
        h, messungen = self.sammler_mit_raten()
        index = json.loads((self.ziel/'assets/daten/index.json').read_text(encoding='utf-8'))
        self.gh_last(messungen, h, index)
        b = self.direkt('B1') if vergleich_noetig else None
        self.speichern('infrastruktur','huellen.json',h)
        cfg = (self.ziel/'glance/glance.yml').read_text(encoding='utf-8')
        if any(s in cfg for s in ('8080','@@PORT@@','@@ASSETS@@')) or (self.ziel/'assets').as_posix() not in cfg:
            raise ValueError('V9 Probe-Konfiguration nicht isoliert')
        funde = z5_funde(ROOT)
        self.ergebnis('P-Z5', not any(funde[k] for k in
            ('browser_konfiguration', 'python', 'schaltflaechen_mit_wirkung')), funde)
        with self.glance(glance):
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path=str(browser),headless=True)
                try:
                    context = br.new_context(); page = context.new_page()
                    self.laden(page)
                    if vergleich_noetig:
                        self.vergleich(page,a,b,h)
                        for n in range(2,V13+1):
                            if all(k in self.ergebnisse for k in ('P-Z2','P-Ampel','P-Test')):
                                break
                            a = self.direkt('A'+str(n)); h = self.sammler('sammler'+str(n)); b = self.direkt('B'+str(n))
                            self.laden(page); self.vergleich(page,a,b,h)
                        for k in ('P-Z2','P-Ampel','P-Test'):
                            if k not in self.ergebnisse:
                                self.offen(k,'V13: nach drei Klammern kein stabiles A=B')
                    page.screenshot(path=str(self.belege/'infrastruktur/uebersicht.png'),full_page=True)
                    self.speichern('infrastruktur','dom.html',page.content())
                    # Unabhängige Ausfallprüfung nie durch fehlende Fensterdaten sperren.
                    if 'P-Ausfall' in ausgewaehlt:
                        self.ausfall(page)
                    if 'P-Treue' in ausgewaehlt:
                        self.treue(page)
                    if 'P-Herzschlag' in ausgewaehlt:
                        self.herzschlag(page, h)
                    if 'P-Mutation' in ausgewaehlt:
                        self.mutation(page, h)
                    if 'P-Hinweise' in ausgewaehlt:
                        self.hinweise(page)
                    if 'P-LB' in ausgewaehlt:
                        self.bereich1(page)
                    if 'P-Routinen' in ausgewaehlt:
                        self.routinen(page)
                    if ausgewaehlt & {'P-145','P-Esc','P-Chip','P-Reload','P-Browser'}:
                        try:
                            chip = self.fenster_chips(page,h)
                            if ausgewaehlt & {'P-Chip','P-Reload','P-Browser'}:
                                self.zeitproben(context,page,chip)
                        except ValueError as exc:
                            for k in ausgewaehlt & {'P-145','P-Esc','P-Chip','P-Reload','P-Browser'}:
                                if k not in self.ergebnisse:
                                    self.offen(k,str(exc))
                finally:
                    br.close()

    def bereich1(self, page):
        """11.15.9: eigene stabile Klammer, niemals fehlende Messung als Gruen."""
        from collections import Counter
        k = 'P-LB'
        try:
            for n in range(1, V13 + 1):
                a = self.direkt(f'LB-A{n}')
                h = self.sammler(f'LB-sammler{n}')
                b = self.direkt(f'LB-B{n}')
                quellen = ('halte', 'halte_tickets', 'wartende', 'wiedervorlagen')
                if any(isinstance(d[q], dict) for d in (a, b) for q in quellen):
                    raise ValueError('Messweg fehlt: direkte Quelle/Ticket-Zustaende nicht lesbar')
                if all(a[q] == b[q] for q in quellen):
                    break
            else:
                raise ValueError('Messweg fehlt: V13 nach drei Klammern kein stabiles A=B')
            for q in ('halte', 'wartende', 'wiedervorlagen'):
                if h[q]['zustand'] != 'ok' or h[q]['daten'] is None:
                    raise ValueError('Messweg fehlt: Quelle ' + q + ' nicht ok')
            d = h['halte']['daten']
            offen = halte_nicht_geschlossen(self.cq.halte_parse(a['halte']), a['halte_tickets'])
            zeilen = offen['handgriffe'] + offen['protokolle']
            zahlen = {'w_kpi': len(json.loads(a['wartende'])),
                      'h_kpi': len(offen['handgriffe']), 'hp_kpi': len(offen['protokolle']),
                      'wv_kpi': sum(e['art'] == 'review_faellig' for e in json.loads(a['wiedervorlagen'])['eintraege'])}
            page.set_viewport_size({'width': 1600, 'height': 3400})
            self.laden(page)
            page.evaluate("document.querySelectorAll('.ber').forEach(n=>n.open=true)")
            ist = page.evaluate('''() => {
              const text=n=>n.textContent.trim().replace(/\\s+/g,' ');
              const r=n=>n.getBoundingClientRect();
              const sichtbar=n=>r(n).width>0 && r(n).height>0 && getComputedStyle(n).visibility==='visible';
              const out={};
              for(const id of ['w_kpi','h_kpi','hp_kpi','wv_kpi','w_tab','hg_tab','hz_prot','wv_tab','hz_halt','hz_alter','wv_art']) {
                const p=document.querySelector('#p-'+id), pr=r(p);
                const cells=[...p.querySelectorAll('.b1-zelle')];
                const bars=[...p.querySelectorAll('.balken')];
                const num=p.querySelector('.big.num');
                out[id]={zahl:num?text(num):null, text:text(p),
                  kaesten:[...p.querySelectorAll('.facts .num')].map(text),
                  rows:[...p.querySelectorAll('tbody tr')].map(n=>[...n.cells].map(c=>c.querySelectorAll('.pill').length?[...c.querySelectorAll('.pill')].map(text).join(' '):text(c))),
                  tickets:[...p.querySelectorAll('tbody tr td:first-child a')].map(n=>Number(text(n).match(/\\d+/)[0])),
                  alter_hinweise:[...p.querySelectorAll('p.b1-dim')].filter(sichtbar).map(text),
                  balken:bars.filter(sichtbar).map(n=>[text(n.querySelector('.balken-label')),Number(text(n.querySelector('.num')))]),
                  geometrie:{hoehe:pr.height,breite:pr.width,x:pr.x,y:pr.y,span:getComputedStyle(p.closest('.ks-widget')).gridColumnStart},
                  zellen:cells.length, verlaeufe:cells.filter(n=>n.scrollHeight>n.clientHeight).length,
                  // #6597: gültige Kurzzeilen dürfen höher sein; alle anderen Prüfungen bleiben.
                  fehler:cells.filter(n=>(!n.classList.contains('b1-voll-kurz') && r(n).height>36.01) || getComputedStyle(n).textOverflow==='ellipsis' || getComputedStyle(n.parentElement).textOverflow==='ellipsis' || r(n).right>pr.right+1 || r(n).left<pr.left-1).map(text),
                  fenster:p.querySelectorAll('.mdl,a.mo').length,
                  mechanik:bars.map(n=>{const f=n.querySelector('.spur .fuellung');
                    return {klassen:!!n.closest('.verteilung') && !!n.querySelector('.balken-label') && !!f,
                      farbe:f&&getComputedStyle(f).backgroundColor,schrift:getComputedStyle(n).fontSize,
                      hoehe:r(n).height-parseFloat(getComputedStyle(n).paddingTop)-parseFloat(getComputedStyle(n).paddingBottom)-parseFloat(getComputedStyle(n).borderTopWidth)-parseFloat(getComputedStyle(n).borderBottomWidth),spur:r(n.querySelector('.spur')).height};})};
              }
              const t=document.querySelector('#p-te_ci .balken'),f=t&&t.querySelector('.fuellung');
              return {kacheln:out,fenster:document.querySelectorAll('.mdl').length,
                bereich:r(document.querySelector('#g1')).height,
                referenz:t?{farbe:getComputedStyle(f).backgroundColor,schrift:getComputedStyle(t).fontSize,
                  hoehe:r(t).height-parseFloat(getComputedStyle(t).paddingTop)-parseFloat(getComputedStyle(t).paddingBottom)-parseFloat(getComputedStyle(t).borderTopWidth)-parseFloat(getComputedStyle(t).borderBottomWidth),spur:r(t.querySelector('.spur')).height}:null,
                info:getComputedStyle(document.documentElement).getPropertyValue('--info').trim()};
            }''')
            dom = ist['kacheln']
            checks = {f'zahl-{i}': dom[i]['zahl'] == str(v) for i, v in zahlen.items()}
            checks['offene-zeilen'] = dom['hz_halt']['kaesten'] == [str(len(zeilen))]
            alter = [z['alter_tage'] for z in zeilen if z['alter_tage'] is not None]
            checks['aelteste'] = dom['hz_alter']['kaesten'] == ([f'{max(alter)} Tage'] if alter else ['Alter unbekannt'])
            for liste, ident, juengste in [('handgriffe', 'hg_tab', False), ('protokolle', 'hz_prot', True)]:
                def rang(z, juengste=juengste):
                    tage = z['alter_tage']
                    return (tage is None, (tage if juengste else -tage) if tage is not None else 0, z['nr'])
                soll = [z['nr'] for z in sorted(offen[liste], key=rang)[:5]]
                checks[ident] = dom[ident]['tickets'] == soll
            halt = Counter(z['halt'] for z in offen['protokolle'])
            halt_ist = {wort.split(' · ')[0]: zahl for wort, zahl in dom['hz_halt']['balken']}
            checks['halt'] = halt_ist == dict(halt, Handgriffe=len(offen['handgriffe']))
            checks['halt-summe'] = sum(halt_ist.values()) == len(zeilen)
            baender = [('heute', 0, 0), ('1 Tag', 1, 1), ('2–3 Tage', 2, 3), ('4–7 Tage', 4, 7),
                       ('8–14 Tage', 8, 14), ('15–21 Tage', 15, 21), ('22 Tage und älter', 22, float('inf'))]
            stufen = [[name, sum(lo <= t <= hi for t in alter)] for name, lo, hi in baender]
            checks['stufen'] = dom['hz_alter']['balken'] == stufen
            # P-LB(c) prueft die Anzeige gegen sich UND die unabhaengige Quelle:
            # kein Soll+Soll-Vergleich, der einen verschwundenen Hinweis verschweigt.
            hinweise = dom['hz_alter']['alter_hinweise']
            unbekannt = (re.fullmatch(r'(\d+) Zeilen mit unbekanntem Alter', hinweise[0])
                         if len(hinweise) == 1 else None)
            unbekannt_ist = int(unbekannt[1]) if unbekannt else (0 if not hinweise else None)
            gesamt = dom['hz_halt']['kaesten']
            gesamt_ist = int(gesamt[0]) if len(gesamt) == 1 and re.fullmatch(r'\d+', gesamt[0]) else None
            stufen_summe = sum(v for _, v in dom['hz_alter']['balken'])
            checks['stufen-summe'] = (len(dom['hz_alter']['balken']) == 7
                and unbekannt_ist is not None and gesamt_ist is not None
                and unbekannt_ist == len(zeilen) - len(alter)
                and stufen_summe + unbekannt_ist == gesamt_ist)
            gruende = {}
            if not checks['stufen-summe']:
                gruende['stufen-summe'] = (f'Anzeige widerspruechlich: Stufen {stufen_summe}, '
                    f'angezeigtes unbekanntes Alter {unbekannt_ist} (Hinweise: {hinweise!r}), '
                    f'angezeigte offene Zeilen {gesamt_ist}; '
                    f'Quelle: {len(zeilen) - len(alter)} unbekannt, {len(zeilen)} offen.')
            w, wv = h['wartende']['daten'], h['wiedervorlagen']['daten']
            w_rows = sorted(w['eintraege'], key=lambda z: -(z['alter_tage'] or 0))[:5]
            checks['wartende'] = dom['w_tab']['tickets'] == [z['nr'] for z in w_rows]
            def lesetext(text):
                text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', str(text))
                text = re.sub(r'(^|\s)#{2,6}\s*', r'\1', text.replace('**', '').replace('`', ''))
                return dom_text(text)
            w_soll = [[f"#{z['nr']} ↗", lesetext(z['titel']), lesetext(z['frage']),
                       ' '.join(m for m in z['marken'] if m != 'wartet-auf-hans'),
                       f"{z['alter_tage']} Tage" if z['alter_tage'] is not None else 'Alter unbekannt'] for z in w_rows]
            checks['wartende-zeilen'] = dom['w_tab']['rows'] == w_soll if w_soll else 'Keine Einträge im Schnappschuss.' in dom['w_tab']['text']
            wv_alter = wv['laengste_ueberfaelligkeit_tage']
            wv_alter_text = f'längste {wv_alter} Tage fällig' if wv_alter is not None else 'kein Alter bekannt'
            checks['wv-kpi-unterzeile'] = f"von {wv['gesamt']} geparkten Einträgen · {wv_alter_text}" in dom['wv_kpi']['text']
            wv_rows = sorted(wv['eintraege'], key=lambda z: -z['tage_ueber'])[:5]
            def datum(z):
                return datetime.strptime(z['review'], '%Y-%m-%d').strftime('%d.%m.%Y') if z['review'] else 'Quelle fehlt: Review-Datum'
            erwartet = [[z['id'], datum(z), f"{z['tage_ueber']} Tage", re.split(r'[/\\\\]', z['datei'])[-1],
                          'Zeile ' + (str(z['zeile']) if z['zeile'] is not None else ''),
                          z['ausloeser'].removeprefix('⏸ Auslöser: ') if z['ausloeser'] else 'Quelle fehlt: Auslöser'] for z in wv_rows]
            erwartet = [[lesetext(wert) for wert in row] for row in erwartet]
            checks['wiedervorlagen-zeilen'] = (dom['wv_tab']['rows'] == erwartet if erwartet else 'Keine Einträge im Schnappschuss.' in dom['wv_tab']['text'])
            checks['herkunft'] = dom['wv_art']['kaesten'] == [str(wv['nach_quelle'][q]) for q in ('bauplan', 'ticket', 'register')]
            woerter = {'review_faellig': 'Review-Datum erreicht', 'review_fehlt': 'Review-Datum fehlt',
                       'ausloeser_fehlt': 'Auslöser fehlt', 'review_unlesbar': 'Review-Datum unlesbar',
                       'messweg_fehlt': 'Messweg fehlt', 'messweg_unlesbar': 'Messweg unlesbar', 'messweg_ungemessen': 'Messweg ungemessen'}
            checks['befunde'] = dom['wv_art']['balken'] == [[woerter[q], v] for q, v in wv['nach_art'].items()]
            checks['befund-kopf'] = f"Befund-Art ({sum(wv['nach_art'].values())} Befunde bei {wv['gesamt']} geparkten Einträgen)" in dom['wv_art']['text']
            checks['tabellen-geometrie'] = all(not dom[i]['fehler'] for i in ('w_tab', 'hg_tab', 'hz_prot', 'wv_tab'))
            checks['spannen'] = all(dom[i]['geometrie']['span'] == 'span 6' for i in ('w_tab', 'hg_tab', 'hz_prot'))
            checks['balken-spannen'] = all(dom[i]['geometrie']['span'] == 'span 3' for i in ('hz_halt', 'hz_alter'))
            checks['wv-verhaeltnis'] = abs(dom['wv_tab']['geometrie']['breite'] - 2 * dom['wv_art']['geometrie']['breite']) <= 1
            for links, rechts in [('hz_halt', 'hz_alter'), ('wv_tab', 'wv_art')]:
                l, r = dom[links]['geometrie'], dom[rechts]['geometrie']
                checks['paar-' + links] = abs(l['hoehe'] - r['hoehe']) <= 1 and abs(l['y'] - r['y']) <= 1 and l['x'] < r['x']
            alter_s = {q: (datetime.now(UTC) - datetime.fromisoformat(h[q]['erzeugt_um'])).total_seconds() for q in ('halte', 'wartende', 'wiedervorlagen')}
            checks['frische'] = all(0 <= v <= 28 * 60 for v in alter_s.values()) and d['ticketzustand_fehler'] is None
            checks['fenster'] = ist['fenster'] == fenster_erwartet(h) and all(dom[i]['fenster'] == 0 for i in ('hg_tab', 'hz_prot', 'wv_tab'))
            # Farbe gegen berechnetes --info (nicht gegen te_ci-Nth-child-Farbe).
            info = page.evaluate('''() => {const n=document.createElement('span');n.style.color='var(--info)';document.body.append(n);const c=getComputedStyle(n).color;n.remove();return c;}''')
            ref = ist['referenz']
            if ref is None:
                self.speichern(k, 'teilmessung.json', ist)
                raise ValueError('Referenz-Balken te_ci fehlt fuer die Gestaltungs-Messung')
            checks['mechanik'] = all(m['klassen'] and m['farbe'] == info and all(abs(m[z] - ref[z]) <= 1 for z in ('hoehe', 'spur')) and m['schrift'] == ref['schrift'] for i in ('hz_halt', 'hz_alter', 'wv_art') for m in dom[i]['mechanik'])
            css = (ROOT / 'tools/cockpit/assets/cockpit.css').read_text(encoding='utf-8')
            neu = css.split('/* E22', 1)[-1]
            checks['namensraum'] = not re.search(r'\.(?:c2|mono|num|k)(?![\w-])|mo_hinweis', neu)
            self.ergebnis(k, all(checks.values()), {'ok': all(checks.values()),
                'gruende': gruende, 'checks': checks, 'dom': ist, 'alter_s': alter_s,
                'zahlen_soll': zahlen, 'stufen_soll': stufen, 'w_zeilen_soll': w_soll, 'wv_zeilen_soll': erwartet,
                'hoehenanker': {'entwurf': 2273, 'ist_vorher': 2072, 'abweichung_entwurf': ist['bereich'] / 2273 - 1,
                                'mehr_als_15_prozent': abs(ist['bereich'] / 2273 - 1) > .15}})
        except (OSError, ValueError, KeyError, TypeError, self.pw_error) as exc:
            self.offen(k, 'Messweg fehlt: ' + str(exc))

    def hinweise_dom(self, page, huelle):
        """E19: erst die vom echten Sammler publizierte Huelle im Browser lesen."""
        ende = time.monotonic() + V2
        while True:
            self.laden(page)
            page.locator('#p-mo_hinweis').evaluate("n=>{n.closest('.ber').open=true}")
            kompakt = page.locator('#p-mo_hinweis').evaluate(r'''n=>({
              erzeugt:n.dataset.erzeugt||null,hoehe:n.getBoundingClientRect().height,
              zeilen:[...n.querySelectorAll('.balken.mh-zeile')].map(r=>({
                name:r.querySelector('.balken-label').textContent.trim(),
                farbe:[...r.querySelector('.fuellung').classList].find(c=>c.startsWith('mh-')),
                zahl:r.querySelector('.num').textContent.trim(),tipp:r.title})),
              gruppen:[...n.querySelectorAll('.mh-titel')].map(r=>r.textContent.trim()),
              kennzahlen:[...n.querySelectorAll('.facts.kennzahlen .k b')].map(r=>r.textContent.trim()),
              legende:[...n.querySelectorAll('.mh-farben>span,.mh-achse,.mh-zaehlzeile')].map(r=>r.textContent.replace(/\s+/g,' ').trim()).join(' · ')||null})''')
            with self.detailseite(page, 'mo_hinweis') as detail:
                wert = detail.locator('#p-mo_hinweis').evaluate(r'''n=>({
                  zustand:n.dataset.zustand, erzeugt:n.dataset.erzeugt||null,
                  rot:n.classList.contains('ks-rot'), text:n.textContent.replace(/\s+/g,' ').trim(),
                  zeilen:[...n.querySelectorAll('.ks-modell-paare>li')].map(r=>({
                    kopf:r.querySelector('span').textContent.replace(/\s+/g,' ').trim(),
                    fach:r.querySelector('small').textContent.replace(/\s+/g,' ').trim()})),
                  alter:n.querySelector('.ks-laufalter')?.textContent||null,
                  lauf:n.querySelector('[data-laufzeit]')?.dataset.laufzeit||null,
                  warn:!!n.querySelector('.warn>.ks-laufalter'),
                  anzahl:n.querySelector('.facts b.num')?.textContent.trim()||null,
                  links:[...n.querySelectorAll('a[href]')].map(a=>a.href).filter(h=>!h.startsWith(location.origin))})''')
            if (wert['zustand'] == huelle['zustand'] and wert['erzeugt'] == huelle['erzeugt_um']
                    and kompakt['erzeugt'] == huelle['erzeugt_um']
                    and (huelle['daten'] is None or wert['lauf'] == huelle['daten']['lauf_um'])):
                wert['kompakt'] = kompakt
                return wert
            if time.monotonic() >= ende:
                raise ValueError('V8: Hinweis-Huelle nicht im Probe-DOM uebernommen')
            time.sleep(POLL)

    def hinweise(self, page):
        """P-Hinweise 11.12(a)-(i); (j) erst nach Landung, (k) Router nach 24 h.

        Ausschliesslich die Probe-Ablage veraendern. Dauer/Bytes sind Messwerte,
        keine neuen Abbruchgrenzen (5 s / 64 KB sind Messbefund-Soll aus (h)).
        """
        import ast

        import ablage_zustand
        import modell_hinweise as mh

        k = 'P-Hinweise'
        original = self.ziel / 'assets/daten/modell_hinweise.json'
        gesichert = original.read_bytes() if original.exists() else None
        echte_datei = Path(ablage_zustand.pfad(mh.DATEI))
        if not echte_datei.is_file():
            self.offen(k, '11.12(a): echte Hinweis-Datei fehlt; keine Attrappe als Gleichheitsbeleg')
            return
        roh = echte_datei.read_bytes()
        eintraege = json.loads(roh)['eintraege']
        probe_ablage = self.ziel / 'hinweise-ablage'
        probe_ablage.mkdir(parents=True, exist_ok=True)
        datei = probe_ablage / mh.DATEI
        datei.write_bytes(roh)
        alt = self.env.get('KS_ABLAGE_ORDNER')
        messung = {'j': 'offen: gruener Workflow-Lauf nach Landung',
                   'k': 'offen: Router misst mindestens 24 h echten Takt nach Landung'}

        def sammeln(name):
            self.aufruf([sys.executable, 'scripts/cockpit_erzeuger.py', 'modell_hinweise'], k, name)
            return json.loads(original.read_text(encoding='utf-8'))

        def nachbarn():
            return page.locator('.teil:not(#p-mo_hinweis)').evaluate_all(
                'ns=>Object.fromEntries(ns.map(n=>[n.dataset.id,n.classList.contains("ks-rot")]))')

        def sollzeilen(daten):
            # (l) Unabhängige Nachrechnung aus Ablage-Rohdaten, nicht aus Quell-Sätzen.
            auswahl, paare, namen, arten = [], {}, {}, {}
            woerter = {'pruefer-audit': 'Audit-Prüfung', 'pruefer-plan': 'Plan-Prüfung',
                       'kontra': 'Kontra-Prüfung', 'treue': 'Treue-Prüfung', 'pruefer': 'Prüfung'}
            # Auch graue und zu kleine Zellen bestimmen Eindeutigkeit und Art-Suffix.
            for z in daten['zellen']:
                namen.setdefault(z['rolle'], {})[z['modell']] = z['modell'].rsplit('/', 1)[-1]
                arten.setdefault(z['rolle'], set()).add(z['aufgabenart'])
            for h in daten['hinweise']:
                auswahl.extend(mh._zeilen(dict(daten, hinweise=[h]), {h['modell']}, h['engine_rolle'], ''))
                rolle, art = h['rolle'], h['aufgabenart']
                for g in h['gegen']:
                    selbst = dict(h, quote=h['k'] / h['n'])
                    s, w = (g, selbst) if h['art'] == 'abfall' else (selbst, g)
                    paare.setdefault((rolle, art, s['modell'], w['modell']), (s, w))
            zeilen = []
            for r in dict.fromkeys(h['rolle'] for h in daten['hinweise']):
                ns = namen[r]
                for (rolle, art, _, _), (s, w) in paare.items():
                    if rolle != r:
                        continue
                    # Eigener Code: Endteil -> Anbieter/Endteil -> voller Pfad.
                    kandidat = {n: '/'.join((n.split('/')[0], ende)) if '/' in n else n
                                for n, ende in ns.items()}
                    anzeige = {}
                    for n, ende in ns.items():
                        if sum(v == ende for v in ns.values()) == 1:
                            anzeige[n] = ende
                        elif sum(v == kandidat[n] for v in kandidat.values()) == 1:
                            anzeige[n] = kandidat[n]
                        else:
                            anzeige[n] = n
                    sn, wn = [anzeige[m['modell']] for m in (s, w)]
                    p, q = s['quote'] * 100, w['quote'] * 100
                    stellen = 1 if f'{p:.0f}' == f'{q:.0f}' else 0
                    wort = woerter.get(r, r) + (f' ({art})' if len(arten[r]) > 1 else '')
                    zeilen.append({'kopf': f'{wort}: {sn} wurde öfter bestätigt als {wn} '
                        f'({p:.{stellen}f} % gegen {q:.{stellen}f} % bestätigte Funde).',
                        'fach': f'schwächer: {mh._quote(w)} · stärker: {mh._quote(s)}'})
            return zeilen, auswahl

        try:
            # (g)/(h): echte Datei lesen, nicht die Probe-Kopie als Echtheitsbeleg.
            self.env.pop('KS_ABLAGE_ORDNER', None)
            laeufe = [sammeln('echt-' + str(n)) for n in range(5)]  # 11.12(h): genau 5.
            messung['g'] = {'ok': echte_datei.read_bytes() == roh,
                            'lauf_um': eintraege['lauf_um']}
            gut = laeufe[-1]
            messung['h'] = {'ok': all(h['zustand'] == 'ok' for h in laeufe),
                            'dauer_s': [h['dauer_s'] for h in laeufe],
                            'max_dauer_s': max(h['dauer_s'] for h in laeufe),
                            'bytes': original.stat().st_size}
            if not messung['h']['ok']:
                self.speichern(k, 'teilmessungen.json', messung)
                self.offen(k, 'Echte Hinweis-Quelle nicht ok, siehe teilmessungen.json')
                return
            dom = self.hinweise_dom(page, gut)
            zeilen, auswahl = sollzeilen(eintraege)
            vorbehalt = ('Fassungen und Aufgaben nicht herausgerechnet. Auswahl-Verzerrung: '
                        'nur beanstandete Fälle, verschiedene Aufgaben; Vorschlag zum Hinsehen, kein Urteil.')
            messung['a'] = {'ok': (dom['zeilen'] == zeilen and dom['lauf'] == eintraege['lauf_um']
                and gut['daten']['anzahl'] == len(eintraege['hinweise'])
                and gut['daten']['anzahl_paare'] == len(zeilen)
                and dom['anzahl'] == str(len(zeilen))
                and f'Fenster {eintraege["von"]} bis {eintraege["bis"]}' in dom['text']
                and all(vorbehalt in z for z in auswahl) and vorbehalt in dom['text']),
                'dom': dom, 'soll': zeilen, 'auswahl_zeilen': auswahl}
            # A3: kompakte Modellzeilen unabhängig aus Datei-Zellen vergleichen.
            import math
            from fractions import Fraction
            gezeigt = [z for z in eintraege['zellen'] if z['n'] >= eintraege['min_faelle']]
            gezeigt.sort(key=lambda z: (z['rolle'], z['aufgabenart'], -Fraction(z['k'], z['n']), z['modell']))
            soll_zahlen = [f"{z['k']/z['n']*100:.0f} % · {z['k']}/{z['n']}" for z in gezeigt]
            kompakt = dom['kompakt']
            def farbe(z):
                ps = [p for p in gut['daten']['paare'] if (p['rolle'], p['aufgabenart']) == (z['rolle'], z['aufgabenart'])]
                s = any(p['staerker']['modell'] == z['modell'] for p in ps)
                w = any(p['schwaecher']['modell'] == z['modell'] for p in ps)
                return 'mh-je' if s and w else 'mh-st' if s else 'mh-sc' if w else 'mh-gr'

            modellgleich = ([z['zahl'] for z in kompakt['zeilen']] == soll_zahlen
                and all(z['modell'] in r['tipp'] and r['farbe'] == farbe(z)
                        for z, r in zip(gezeigt, kompakt['zeilen'], strict=True)))
            quoten = [z['k']/z['n']*100 for z in gezeigt] or [0]
            lo, hi = min(quoten), max(quoten)
            spanne = f'{lo:.0f}' + (f'–{hi:.0f}' if lo != hi else '') + ' %'
            soll_kaesten = [str(len(zeilen)), str(len({(z['rolle'], z['aufgabenart']) for z in gezeigt})), spanne]
            # 11.14.4: gemeinsame Achse exakt aus gezeigten Zellen, nie Quell-Kennzahl.
            q = min((Fraction(z['k'] * 100, z['n']) for z in gezeigt), default=Fraction(0))
            achse = max(0, min(90, 10 * math.ceil(q / 10) - 10))
            soll_legende = ('nur stärker · nur schwächer · je nach Paar · kein deutlicher Unterschied · '
                f'Balken: {achse} % bis 100 % bestätigt · '
                f'{len(eintraege["zellen"]) - len(gezeigt)} weitere Modelle '
                f'mit unter {eintraege["min_faelle"]} Fällen → Detail-Seite')
            legendegleich = kompakt['legende'] == soll_legende
            messung['a'].update(achse_ab_soll=achse, legende_soll=soll_legende,
                                legende_ok=legendegleich)
            if not legendegleich:
                messung['a']['grund'] = ('11.14.4: Legende/gemeinsame Achse weicht von Zellen ab; '
                    f'erwartet {soll_legende!r}, gelesen {kompakt["legende"]!r}')
            messung['a']['ok'] = (messung['a']['ok'] and modellgleich
                and kompakt['kennzahlen'] == soll_kaesten and legendegleich)
            messung['l'] = {'ok': dom['zeilen'] == zeilen and modellgleich,
                            'paare': len(zeilen), 'modellzeilen_soll': soll_zahlen,
                            'kompakt': kompakt, 'quelle': 'unabhängig aus Hinweis-Datei, §11.14.4/5'}
            messung['m'] = {'ok': len(kompakt['zeilen']) == len(gezeigt) and kompakt['hoehe'] > 0,
                            'zeilen': len(kompakt['zeilen']), 'hoehe_px': kompakt['hoehe'],
                            'quelle': '11.14.4: 705 px bei 19 Zeilen/3 Gruppen, BAUCH; keine Höhengrenze'}
            # (b)/(i): nur in der Probe-Ablage umbenennen, vorher guten Lauf setzen.
            self.env['KS_ABLAGE_ORDNER'] = str(probe_ablage)
            gut = sammeln('probe-gut')
            self.hinweise_dom(page, gut)
            vorher = nachbarn()
            weg = datei.with_suffix('.weg')
            datei.rename(weg)
            try:
                fehler = sammeln('probe-fehlt')
                ausfall = self.hinweise_dom(page, fehler)
                nachher = nachbarn()
            finally:
                weg.rename(datei)
            wieder = sammeln('probe-zurueck')
            gesund = self.hinweise_dom(page, wieder)
            messung['b'] = {'ok': (fehler['zustand'] == 'ausgefallen' and ausfall['rot']
                and 'Quelle ausgefallen: exit' in ausfall['text']
                and 'modell_hinweise.json fehlt' in ausfall['text'] and bool(ausfall['alter'])
                and fehler['daten'] == gut['daten'] and fehler['erzeugt_um'] == gut['erzeugt_um']
                and ausfall['zeilen'] == zeilen and wieder['zustand'] == 'ok' and not gesund['rot']),
                'ausfall': ausfall, 'wieder': gesund}
            messung['i'] = {'ok': vorher == nachher, 'vorher': vorher, 'nachher': nachher}
            # (c): echte Browser-Uhr, keine Test-Uhr; 47/49 h gemaess 11.12(c).
            farben = []
            for stunden in (47, 49):
                d = dict(eintraege, lauf_um=(datetime.now(UTC) - timedelta(hours=stunden)).isoformat())
                datei.write_text(json.dumps({'schema': 1, 'eintraege': d}), encoding='utf-8')
                h = sammeln('alter-' + str(stunden))
                wert = self.hinweise_dom(page, h)
                farben.append({'stunden': stunden, 'dom': wert,
                               'ok': wert['warn'] == (stunden == 49)
                                     and wert['alter'] == f'vor {stunden} h 0 min'})
            messung['c'] = {'ok': all(f['ok'] for f in farben), 'faelle': farben}
            self.laden(page)
            zahlen = {'bereiche': page.locator('.ber').count(), 'teile': page.locator('.teil').count()}
            self.laden(page, 'mein-dashboard')
            page.wait_for_function(f"document.querySelectorAll('.chip').length==={TEILZAHL}", timeout=V2 * 1000)
            zahlen['chips'] = page.locator('.chip').count()
            self.laden(page)
            messung['d'] = {'ok': zahlen == {'bereiche': 12, 'teile': TEILZAHL, 'chips': TEILZAHL}, **zahlen}
            links = []
            for url in dom['links']:
                try:
                    with urlopen(url, timeout=V2) as antwort:  # noqa: S310 - Links des eigenen Cockpits in der lokalen Browser-Probe
                        links.append({'url': url, 'status': antwort.status, 'ok': 200 <= antwort.status < 400})
                except (URLError, OSError) as exc:
                    links.append({'url': url, 'ok': False, 'nicht_messbar': str(exc)})
            messung['e'] = {'ok': len(links) == 3 and all(l['ok'] for l in links), 'links': links}
            quelle = (ROOT / 'scripts/cockpit_quellen.py').read_text(encoding='utf-8')
            funktion = next(n for n in ast.parse(quelle).body if isinstance(n, ast.FunctionDef) and n.name == 'modell_hinweise')
            code = ast.get_source_segment(quelle, funktion)
            yml = (ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
            start = yml.index('{{ if eq $id "mo_hinweis" }}', yml.index('{{ if eq $id "mo_hinweis" }}') + 1)
            block = yml[start:yml.index('{{/* E20:', start)]
            muster = r'fetch\s*\(|\bPOST\b|\bDELETE\b|<button\b|<form\b|\.write_|\bschreibe\b|\baendere\b'
            funde = re.findall(muster, code + '\n' + block, re.IGNORECASE)
            messung['f'] = {'ok': not funde, 'funde': funde,
                            'quelle_zeile': funktion.lineno, 'kachel_zeile': yml[:start].count('\n') + 1}
            self.speichern(k, 'teilmessungen.json', messung)
            befunde = []
            if messung['h']['max_dauer_s'] >= 5 or messung['h']['bytes'] >= 64 * 1024:
                befunde.append('11.12(h) BAUCH: Dauer >= 5 s oder Huelle >= 64 KB')
            # Fehlender Dienst ist keine erfolgreiche Linkpruefung.
            if not messung['e']['ok']:
                self.offen(k, '11.12(e) Links nicht vollstaendig messbar/erreichbar; Einzelmessungen in teilmessungen.json')
            else:
                self.ergebnis(k, all(messung[b]['ok'] for b in 'abcdefghilm'), messung, befunde)
        finally:
            if alt is None:
                self.env.pop('KS_ABLAGE_ORDNER', None)
            else:
                self.env['KS_ABLAGE_ORDNER'] = alt
            if gesichert is not None:
                self.ce.atomar(original, gesichert.decode('utf-8'))
            self.laden(page)

    @staticmethod
    def routinen_statisch(yml_text=None, quelle_text=None):
        """P-Routinen (k): 0 Schreibmuster/Zahlenvergleiche, alle Routinen-Helfer.

        AST statt fester Zeilenausschnitt: auch spaeter angehaengte Helfer
        zaehlen mit. Zahlenvergleiche werden konservativ vollstaendig gemeldet;
        V6-Abholalter liegt ausserhalb dieser zwei Daten-Bausteine.
        """
        import ast
        quelle = quelle_text if quelle_text is not None else (ROOT / 'scripts/cockpit_quellen.py').read_text(encoding='utf-8')
        yml = yml_text if yml_text is not None else (ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
        funktionen = [n for n in ast.parse(quelle).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and (n.name == 'routinen' or n.name.startswith('_routinen_'))]
        if not any(n.name == 'routinen' for n in funktionen) or not any(n.name.startswith('_routinen_') for n in funktionen):
            raise ValueError('Routinen-Quelltext nicht vollstaendig ausgeschnitten')
        bausteine = {}
        for ident in ('ro_alle', 'ro_nachholen'):
            start = yml.index('{{ if eq $id "' + ident + '" }}')
            # Die naechste id-Bedingung beendet den jeweiligen Daten-Baustein,
            # nicht ein inneres end einer Schleife oder Farb-Bedingung.
            ende = yml.index('{{ if eq $id "', start + len('{{ if eq $id "'))
            bausteine[ident] = yml[start:ende]
            if 'daten.' not in bausteine[ident]:
                raise ValueError('Routinen-Baustein ohne Daten: ' + ident)
        schreib, schwellen = [], []
        muster = (r'\bStart-ScheduledTask\b', r'\bRegister-ScheduledTask\b',
                  r'\bgh\s+workflow\s+run\b', r'\borca\s+automations\s+(?:create|update|run|delete)\b',
                  r'\.(?:write_text|write_bytes|unlink|remove|rmdir)\s*\(')
        for node in funktionen:
            # Kommentare fallen im AST weg; konstante Texte werden konservativ
            # mitgezaehlt, auch argv-Listen statt einem Shell-String.
            texte = [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            code = ast.unparse(node)
            inhalt = code + '\n' + ' '.join(texte)
            for pattern in muster:
                schreib.extend(node.name + ': ' + m.group() for m in re.finditer(pattern, inhalt, re.I))
            for n in ast.walk(node):
                if isinstance(n, ast.Compare) and any(isinstance(c, ast.Constant) and type(c.value) in (int, float)
                                                     for c in ast.walk(n)):
                    schwellen.append(node.name + ': ' + ast.unparse(n))
        for ident, text in bausteine.items():
            for pattern in muster:
                schreib.extend(ident + ': ' + m.group() for m in re.finditer(pattern, text, re.I))
            for action in re.findall(r'{{(.*?)}}', text, re.S):
                # Zahlen in Feldnamen/String-Literalen sind keine Schwellen.
                code = re.sub(r'"[^"\\]*(?:\\.[^"\\]*)*"', '""', action)
                if re.search(r'\b(?:eq|ne|gt|ge|lt|le)\b', code) and re.search(r'(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])', code):
                    schwellen.append(ident + ': ' + action.strip())
        # Hart-Kriterium 0 aus §8(k); jeder Treffer verfehlt, kein BAUCH-Limit.
        treffer = len(schreib) + len(schwellen)
        return dict(ok=treffer == 0, treffer=treffer, schreibmuster=schreib,
                    schwellen=schwellen, funktionen=[n.name for n in funktionen],
                    bausteine={k: len(v) for k, v in bausteine.items()})

    def routinen(self, page):
        """P-Routinen: echter Karten-/Sammler-/DOM-Pfad, fehlende Betriebsbelege laut."""
        k = 'P-Routinen'
        karte_cmd = [sys.executable, 'scripts/routinen_karte.py']
        tafel_cmd = [sys.executable, 'scripts/worker_tafel.py', 'lage', '--json']
        try:
            a = json.loads(self.aufruf(karte_cmd, k, 'karte-A'))
            tafel_a = json.loads(self.aufruf(tafel_cmd, k, 'tafel-A'))
            # V31: erster Lauf darf Alt-Huelle verwerfen, zweiter muss lesbar sein.
            cmd = [sys.executable, 'scripts/cockpit_erzeuger.py', 'routinen']
            self.aufruf(cmd, k, 'sammler-1')
            self.aufruf(cmd, k, 'sammler-2')
            b = json.loads(self.aufruf(karte_cmd, k, 'karte-B'))
            tafel_b = json.loads(self.aufruf(tafel_cmd, k, 'tafel-B'))
            def stabil(karte):
                # P-Routinen (a): nur diese zwei wandernden Angaben ausblenden.
                return {**karte, 'routinen': None if karte['routinen'] is None else [
                    {name: wert for name, wert in r.items() if name not in (
                        'nächster_lauf', 'kosten_usd_7d')} for r in karte['routinen']]}
            # seit wandert im Kartenprozess ebenfalls; die Termine bleiben erhalten.
            aa, bb = stabil(a), stabil(b)
            aa.pop('seit', None); bb.pop('seit', None)
            if aa != bb or tafel_a != tafel_b:
                self.offen(k, 'V13: Karte/Tafel zwischen A und B geaendert; erneut messen')
                return
            huelle = json.loads((self.ziel / 'assets/daten/routinen.json').read_text(encoding='utf-8'))
            self.ce.schema_pruefen('routinen', huelle['daten'])
            d = huelle['daten']
            self.laden(page)
            daten_rows = d['alle_routinen']
            dom_rows = self.ro_alle_zeilen(page, '''ns=>ns.map(n=>['Welt','Name','Takt','Bot','Zustand','Ergebnis','Nächster Lauf','Letzter Lauf','Dauer','Grund'].map(t=>{
              const h=[...n.querySelectorAll('.dl-volltext h3')].find(h=>h.textContent===t);
              return h?.nextElementSibling?.textContent.trim().replace(/\\s+/g,' ') || '';}))''')
            nachholen = page.locator('#p-ro_nachholen').text_content().strip()
            ids = [r['id'] for r in daten_rows]
            messung = dict(huelle=huelle, dom=dom_rows, nachholen=nachholen,
                           grenzen='Attrappen pruefen keinen echten geschlossenen Orca-Status und keine echte gh-Last')
            ok = huelle['zustand'] == 'ok' and len(ids) == len(set(ids)) and len(dom_rows) == len(daten_rows)
            # Jede sichtbare Spalte direkt mit der Huelle vergleichen (kein Ersatz-DOM).
            # W14 E7: alle zehn Felder unverändert prüfen, nur Wort/Zeit/Lückensatz folgen dem neuen Vertrag.
            for row, dom in zip(daten_rows, dom_rows):
                try:
                    erwartet = e7_zeilen_soll('ro_alle', {'alle_routinen': [row]})[0]
                except ValueError:
                    # Ungültige Quellzeit ist ein fachlicher Fehlbefund, kein ausgefallener Browser.
                    ok = False
                    continue
                ok = ok and dom == erwartet
            if a['routinen'] is None:
                ok = ok and d['nachholen_7d'] is None and '7 Tage: nicht messbar' in nachholen
            else:
                counts = {z: sum(t['zustand'] == z for r in a['routinen'] if 'termine' in r
                                 for t in r['termine']) for z in (
                                 'puenktlich', 'nachgeholt', 'uebersprungen', 'fehlgeschlagen', 'nicht_messbar')}
                unbewertbar = [f'{r["name"]}: {r["grund"]}' for r in a['routinen'] if 'termine' not in r]
                if unbewertbar:
                    # M15/M12: bekannte Termine separat nachzaehlen; unbekannte
                    # Termin-Anzahl bleibt null, niemals eine vermeintliche 0.
                    ok = ok and d['nachholen_7d'] is None and d['orca_grund'] == (
                        '7-Tage-Zählung unvollständig: ' + '; '.join(unbewertbar))
                    ok = ok and '7 Tage: nicht messbar' in nachholen
                else:
                    ok = ok and d['nachholen_7d'] == counts
                messung['zaehlung_unabhaengig'] = counts
            from worker_tafel import zeitplan_lesen
            plan = zeitplan_lesen()
            weg2 = self.routinen_weg2(page, a, d, plan)
            messung['weg2_karte'] = weg2
            ok = ok and weg2['ok']
            soll = self.routinen_soll(a, plan)
            # M16 / P-Routinen (c): die Karte selbst kann Wecker/Inventar
            # unterschlagen. Deshalb den Rohbestand unabhaengig davon lesen.
            bestand = self.routinen_bestand()
            orca_rows = [r for r in daten_rows if r['welt'] == 'orca']
            aussen_ids = [r['id'] for r in daten_rows if r['welt'] != 'orca'
                          and r['zustand'] != 'unbekannte Aufgabe']
            unbekannt = sum(r['zustand'] == 'unbekannte Aufgabe' for r in daten_rows if r['welt'] != 'orca')
            anzahl_soll = bestand['orca'] + len(bestand['ausserhalb']) + unbekannt
            ok = ok and len(orca_rows) == bestand['orca'] and sorted(aussen_ids) == sorted(bestand['ausserhalb'])
            ok = ok and len(dom_rows) == anzahl_soll
            messung['vollstaendigkeit'] = dict(karte=len(soll), daten=len(daten_rows), dom=len(dom_rows),
                bestand=bestand, unbekannte_aufgaben=unbekannt, soll=anzahl_soll)
            vergleichsfelder = ('welt', 'name', 'takt', 'zustand', 'ergebnis',
                                'naechster_lauf', 'letzter_lauf', 'dauer_ms', 'grund')
            ist = [{f: row[f] for f in vergleichsfelder} for row in daten_rows]
            messung['quellen_soll'] = soll
            ok = ok and len(dom_rows) == len(soll) and ist == soll
            messung['A'] = a
            messung['faelle'] = self.routinen_faelle(page, tafel_a)
            messung['haenger'] = self.routinen_haenger(page, tafel_a)
            ok = ok and messung['haenger']['ok'] and set(messung['faelle']) == ROUTINEN_FAELLE and all(
                fall['ok'] for fall in messung['faelle'].values())
            messung['statisch'] = self.routinen_statisch()
            ok = ok and messung['statisch']['ok']
            # Keine schein-gruene Gesamtabnahme: diese Betriebswege sind separat zu messen.
            self.ergebnis(k, ok, messung, [
                'Offen: P-Routinen (h/i) dreifache Quell-Dauer und getrennte gh-Last unter Ruhe',
                'Offen: P-Routinen (j/m) echter Takt-PATH und Konfigurations-Neulesen ohne Neustart',
                'Messweg fehlt: P-Routinen (n) echtes orca status --json bei von Hans geschlossener App'])
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            self.offen(k, 'Konsumenten-Pfad nicht auswertbar: ' + str(exc))

    @staticmethod
    def ro_meld_detail_warten(detail, soll):
        """Eigener Detail-Cache: erst die Huelle der gelesenen Startkachel lesen."""
        ende = time.monotonic() + V2
        while detail.locator('#p-ro_meld').get_attribute('data-erzeugt') != soll:
            if time.monotonic() >= ende:
                raise ValueError('Meldungs-Hülle nicht auf der Detail-Seite angekommen')
            time.sleep(POLL)
            detail.reload(wait_until='load', timeout=V2 * 1000)
            detail.locator('#p-ro_meld').wait_for(state='attached', timeout=V2 * 1000)

    @staticmethod
    def ro_meld_nachgeholt(page):
        """E21 an W8: die Nachgeholt-Liste teilt auf der Startseite das Top-5-Budget; vollständig steht sie auf der Detail-Seite.

        W14 E7: dieselben vollständigen Texte jetzt im benannten nativen Termin-Abschnitt.
        """
        soll = page.locator('#p-ro_meld').get_attribute('data-erzeugt')
        detail = page.context.browser.new_page()
        try:
            basis = urlsplit(page.url)
            detail.goto(basis.scheme + '://' + basis.netloc + '/ro_meld-detail', wait_until='load', timeout=V2 * 1000)
            detail.locator('#p-ro_meld').wait_for(state='attached', timeout=V2 * 1000)
            Probe.ro_meld_detail_warten(detail, soll)
            return detail.locator('#p-ro_meld .rm-termin[data-liste="nachgeholt"] > p').evaluate_all(
                'ns=>ns.map(n=>n.textContent.trim())')
        finally:
            detail.close()

    @staticmethod
    def routinen_weg2(page, karte, daten, plan):
        """P-Routinen (e/f): ganze Nachholliste und jede sichtbare 7-Tage-Zahl.

        Unabhaengig vom Quellen-Parser: Termine der Karte sind bereits ueber
        scheduledFor zugeordnet und auf V29 (7 Tage) begrenzt. Kein zweites
        Zeitfenster und keine Naeherung ueber Start-/Abschlusszeiten einfuehren.
        """
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(plan['zeitzone'])
        def lokal(iso):
            return datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(zone).strftime('%Y-%m-%d %H:%M')
        liste, schluessel, unbewertbar = [], [], []
        counts = dict.fromkeys(('puenktlich', 'nachgeholt', 'uebersprungen',
                                'fehlgeschlagen', 'nicht_messbar'), 0)
        for r in karte['routinen'] or []:
            if 'termine' not in r:
                unbewertbar.append(f'{r["name"]}: {r["grund"]}')
                continue
            for t in r['termine']:
                if t['zustand'] in counts:
                    counts[t['zustand']] += 1
                if t['zustand'] == 'nachgeholt':
                    schluessel.append([r['name'], t['termin']])
                    liste.append(f'{r["name"]} · Termin {lokal(t["termin"])} · gestartet '
                                 f'{lokal(t["start"])} · nachgeholt, Erfolg belegt')
        dom_liste = Probe.ro_meld_nachgeholt(page)
        # Leere Liste hat im echten Widget genau diesen Platzhalter.
        erwartet_dom = liste if liste else ['Keine Einträge.']
        messbar = karte['routinen'] is not None and not unbewertbar
        if messbar:
            zeile = (f'7 Tage: {counts["puenktlich"]} pünktlich · {counts["nachgeholt"]} nachgeholt · '
                     f'{counts["uebersprungen"]} übersprungen · {counts["fehlgeschlagen"]} fehlgeschlagen '
                     f'(ohne ausstehende, laufende, ausgebliebene und {counts["nicht_messbar"]} nicht messbare Termine)')
        else:
            zeile = '7 Tage: nicht messbar'
        dom_zeilen = page.locator('#p-ro_nachholen p').evaluate_all('''ns=>ns
            .map(n=>n.textContent.trim()).filter(t=>t.startsWith('7 Tage:'))''')
        grund_ok = not unbewertbar or daten['orca_grund'] == (
            '7-Tage-Zählung unvollständig: ' + '; '.join(unbewertbar))
        ok = (sorted(daten['nachgeholt']) == sorted(liste)
              and sorted(dom_liste) == sorted(erwartet_dom)
              and daten['nachholen_7d'] == (counts if messbar else None)
              and [dom_text(t) for t in dom_zeilen] == [zeile] and grund_ok)
        return dict(ok=ok, schluessel=schluessel, nachgeholt_soll=liste,
                    nachgeholt_daten=daten['nachgeholt'], nachgeholt_dom=dom_liste,
                    zaehlung=counts, zeile_soll=zeile, zeilen_dom=dom_zeilen)

    def routinen_bestand(self):
        """P-Routinen (c): echte lesende Orca-Liste + versioniertes Inventar."""
        from worker_automationen import orca_lauf, wecker_lesen
        from worker_ablage import WorkerFehler
        from worker_werte import lesen
        try:
            wecker = wecker_lesen(orca_lauf)
            from worker_tafel import werkstatt_wurzel
            inventar = json.loads(lesen('routinen_ausserhalb.json', wurzel=werkstatt_wurzel()))
        except (WorkerFehler, ValueError) as exc:
            raise ValueError('Vollstaendigkeit nicht messbar: ' + str(exc)) from exc
        if not isinstance(inventar, list) or not all(isinstance(r, dict) and isinstance(r.get('id'), str) for r in inventar):
            raise ValueError('Vollstaendigkeit nicht messbar: Außerhalb-Inventar unlesbar')
        return dict(orca=len(wecker), ausserhalb=[r['id'] for r in inventar])

    def routinen_faelle(self, page, tafel):
        """P-Routinen d1-d5/d7: feste Karten durch echte Prozessnaht und Glance."""
        from worker_tafel import zeitplan_lesen
        plan = zeitplan_lesen()
        name = plan['routinen'][0]['routine']
        zeit = '2026-12-10T10:00:00+00:00'
        termin = dict(termin=zeit, start=zeit, zustand='nachgeholt',
                      ergebnis='gelungen', grund=None, dauer_ms=4100)
        aussen = [dict(id=w+':probe', welt=w, name=w+'-probe', takt_text='täglich',
                      zustand='gelungen', grund=None) for w in ('windows', 'github', 'dienst')]
        basis = dict(zustand='gelesen', grund=None, erreichbar=True,
            routinen=[dict(name=name, nächster_lauf=None, kosten_usd_7d=None, termine=[termin])],
            ausserhalb=dict(routinen=aussen))
        def kopie(obj):
            return json.loads(json.dumps(obj))
        faelle = {}
        for kennung, erreichbar in (('d1', False), ('d1a', True), ('d1c', None)):
            karte = kopie(basis)
            karte.update(zustand='nicht_messbar', erreichbar=erreichbar, routinen=None,
                         grund='Orca nicht erreichbar: automations ist keine Objektliste')
            faelle[kennung] = karte
        faelle['d2'] = kopie(basis)
        karte = kopie(basis)
        karte['routinen'][0]['termine'][0].update(zustand='uebersprungen', ergebnis='unbekannt',
            grund='Hauptordner steht nicht auf origin/main')
        karte['routinen'][0]['termine'].append(dict(termin, termin='2026-12-10T11:00:00+00:00',
            zustand='puenktlich'))
        faelle['d3'] = karte
        for kennung, ergebnis in (('d4-fehler', 'gescheitert'), ('d4-unbekannt', 'unbekannt')):
            karte = kopie(basis)
            karte['routinen'][0]['termine'][0].update(ergebnis=ergebnis,
                zustand='fehlgeschlagen' if ergebnis == 'gescheitert' else 'nicht_messbar')
            faelle[kennung] = karte
        karte = kopie(basis)
        karte['ausserhalb']['routinen'][0].update(zustand='unbekannte Aufgabe')
        faelle['d5'] = karte
        karte = kopie(basis)
        karte['ausserhalb']['routinen'][0].update(zustand='nicht_messbar', grund='Windows unlesbar')
        faelle['d7'] = karte
        # K1: keine Uhr abwarten, wenn Exit/Form allein der Ausloeser ist.
        skripte = {k: 'print('+repr(json.dumps(v))+')\n' for k, v in faelle.items()}
        skripte.update({'d1b-exit': 'raise SystemExit(1)\n', 'd1b-muell': 'print("muell")\n',
            'd1b-leer': '', 'd1b-form': 'print("[]")\n', 'd1b-typ': 'print("null")\n'})
        karte = kopie(basis)
        karte.pop('erreichbar')
        skripte['d1b-fehlend'] = 'print('+repr(json.dumps(karte))+')\n'
        # P-Routinen (e), Weg 2: Rohlaeufe statt vorbewerteter Termine.
        # Die festen Zeiten bilden zwei ueberlappende Laeufe derselben Routine;
        # nur scheduledFor des zweiten Laufs traegt einen Erfolgsnachweis.
        t = datetime.fromisoformat(zeit)
        termine = [t, t + timedelta(hours=1)]
        laeufe = [dict(scheduledFor=s.timestamp() * 1000,
            startedAt=(t + timedelta(hours=1, minutes=20+n)).timestamp() * 1000,
            completedAt=(t + timedelta(hours=2, minutes=n)).timestamp() * 1000,
            status='completed', outputSnapshot=dict(content=
                f'ERGEBNIS · {name} · Exit {1-n} · ' + ('FEHLER' if n == 0 else 'OK')))
            for n, s in enumerate(termine)]
        karte = kopie(basis)
        karte['routinen'][0]['termine'] = [dict(termin,
            termin=s.isoformat(), start=(t + timedelta(hours=1, minutes=20+n)).isoformat(),
            zustand='fehlgeschlagen' if n == 0 else 'nachgeholt',
            ergebnis='gescheitert' if n == 0 else 'gelungen', dauer_ms=None,
            grund=f'ERGEBNIS · {name} · Exit {1-n} · ' + ('FEHLER' if n == 0 else 'OK'))
            for n, s in enumerate(termine)]
        faelle['d2-ueberlappung'] = karte
        skripte['d2-ueberlappung'] = (
            'import sys, json\nfrom datetime import datetime\n'
            f'sys.path.insert(0, {str(ROOT / "scripts")!r})\n'
            'from routinen_karte import termine_bewerten\n'
            f'karte=json.loads({json.dumps(karte)!r})\n'
            f'laeufe=json.loads({json.dumps(laeufe)!r})\n'
            f'termine=[datetime.fromisoformat(s) for s in {[s.isoformat() for s in termine]!r}]\n'
            f'karte["routinen"][0]["termine"]=termine_bewerten({{"name": {name!r}}}, '
            f'termine, laeufe, [], datetime.fromisoformat({(t + timedelta(hours=3)).isoformat()!r}))\n'
            'print(json.dumps(karte, default=lambda d:d.isoformat()))\n')
        ueberlapp_tafel = dict(tafel, gesamt_ampel='gelb', handlung=[], ausgeblieben=[],
            verspaetet_offen=[name+' · frueher verspaetet', name+' · spaeter verspaetet'],
            verspaetet_offen_termine=[dict(routine=name, faellig=s.isoformat()) for s in termine])
        pfad = self.ziel / 'assets/daten/routinen.json'
        vorher = pfad.read_bytes()
        resultate = {}
        try:
            for kennung, code in skripte.items():
                fall_tafel = ueberlapp_tafel if kennung == 'd2-ueberlappung' else tafel
                ordner = self.ziel / 'e21-faelle' / kennung
                ordner.mkdir(parents=True, exist_ok=True)
                ersatz = ordner / 'karte.py'
                ersatz.write_text(code, encoding='utf-8')
                quelle = ordner / 'quelle.py'
                quelle.write_text('import sys, os, json\n'
                    f'sys.path.insert(0, {str(ROOT / "scripts")!r})\nimport cockpit_quellen as cq\n'
                    f'os.environ["KS_KARTE_SKRIPT"]={str(ersatz)!r}\n'
                    'echt=cq.aufruf\n'
                    f'tafel=json.loads({json.dumps(fall_tafel)!r})\n'
                    'def aufruf(args, **kw):\n'
                    ' if "worker_tafel.py" in args[1]: return json.dumps(tafel)\n'
                    ' return echt(args, **kw)\n'
                    'cq.aufruf=aufruf\nprint(json.dumps(cq.routinen(), ensure_ascii=True))\n', encoding='utf-8')
                h = self.ce.sammeln_quelle('routinen', [sys.executable, str(quelle)], ordner)
                pfad.write_text(json.dumps(h), encoding='utf-8')
                self.routinen_laden(page, h)
                d = h['daten']
                text = page.locator('#p-ro_nachholen').text_content()
                rows = self.ro_alle_zeilen(page, 'ns=>ns.map(n=>({text:n.textContent, rot:n.classList.contains("ks-fehler"), '
                                                 'grau:n.classList.contains("nolese")}))')
                ok = h['zustand'] == 'ok' and d['gesamt_ampel'] == fall_tafel['gesamt_ampel']
                ok = ok and all(d[f] == fall_tafel[f] for f in ('ausgeblieben', 'laeuft', 'routinen'))
                ok = ok and d['handlungsbedarf'] == fall_tafel['handlung']
                if kennung == 'd2-ueberlappung':
                    # Genau der belegte Termin faellt aus der Ampel; der fruehere
                    # Fehlversuch bleibt gelb. Soll unabhaengig vom Karten-Kern.
                    ok = ok and d['verspaetet_offen'] == [name+' · frueher verspaetet']
                    ok = ok and d['nachholen_7d'] == dict(puenktlich=0, nachgeholt=1,
                        uebersprungen=0, fehlgeschlagen=1, nicht_messbar=0)
                else:
                    ok = ok and d['verspaetet_offen'] == fall_tafel['verspaetet_offen']
                orca = [r for r in d['alle_routinen'] if r['welt'] == 'orca']
                if kennung.startswith('d1'):
                    erreichbar = faelle[kennung]['erreichbar'] if kennung in faelle else None
                    erwartet = 'wartet_auf_orca' if erreichbar is False else 'nicht_messbar'
                    ok = ok and d['orca_erreichbar'] is erreichbar and d['nachholen_7d'] is None
                    ok = ok and all(r['zustand'] == erwartet for r in orca)
                    ok = ok and '7 Tage: nicht messbar' in text and all(r['grau'] for r in rows[:len(orca)])
                    ok = ok and (('Orca: nicht erreichbar' in text) if erreichbar is False else
                                 ('Karte nicht lesbar' in text and 'Orca: nicht erreichbar' not in text))
                    if kennung in faelle:
                        ok = ok and [r['zustand'] for r in d['alle_routinen'][-3:]] == ['gelungen'] * 3
                    else:
                        ok = ok and d['orca_grund'].startswith('Karte:') and d['nachgeholt'] == []
                        ok = ok and all(r['zustand'] == 'nicht_messbar' and r['grund']
                                        for r in d['alle_routinen'])
                elif kennung == 'd2':
                    ok = ok and len(d['nachgeholt']) == 1 and '2026-12-10' in d['nachgeholt'][0]
                    ok = ok and '1 nachgeholt' in text and 'nachgeholt' in rows[0]['text']
                elif kennung == 'd3':
                    ok = ok and 'Hauptordner steht nicht auf origin/main' in orca[0]['grund']
                    ok = ok and '4 s' in orca[0]['grund'] and orca[0]['dauer_ms'] == 4100
                    ok = ok and 'Hauptordner steht nicht auf origin/main' in rows[0]['text']
                elif kennung.startswith('d4'):
                    erwartet = 'gescheitert' if kennung == 'd4-fehler' else 'unbekannt'
                    ok = ok and orca[0]['ergebnis'] == erwartet and rows[0]['rot'] == (erwartet == 'gescheitert')
                elif kennung == 'd5':
                    ok = ok and d['drift'] == ['windows-probe · unbekannte Aufgabe']
                    ok = ok and any('windows-probe' in r['text'] and r['rot'] for r in rows)
                elif kennung == 'd7':
                    ok = ok and [r['zustand'] for r in d['alle_routinen'][-3:]] == ['nicht_messbar', 'gelungen', 'gelungen']
                    ok = ok and rows[-3]['grau'] and not any(r['grau'] for r in rows[-2:])
                weg2 = self.routinen_weg2(page, faelle[kennung], d, plan) if kennung in faelle else None
                if weg2 is not None:
                    ok = ok and weg2['ok']
                resultate[kennung] = dict(ok=ok, huelle=h, dom=text, zeilen=rows, weg2=weg2)
                self.speichern('P-Routinen', kennung+'.json', resultate[kennung])
            return resultate
        finally:
            pfad.write_bytes(vorher)
            self.routinen_laden(page, json.loads(vorher))

    def routinen_laden(self, page, huelle):
        # V2: Bestandsbudget fuer die konkrete Huelle, kein blindes Cache-Warten.
        ende = time.monotonic() + V2
        self.laden(page)
        while True:
            fehlen = [ident for ident in ('ro_alle', 'ro_meld', 'ro_nachholen')
                      if page.locator('#p-' + ident).get_attribute('data-erzeugt') != huelle['erzeugt_um']]
            if not fehlen:
                return
            if time.monotonic() >= ende:
                raise ValueError('Routinen-Huelle nicht im DOM angekommen: ' + ', '.join(fehlen))
            time.sleep(POLL)
            self.laden(page)

    @staticmethod
    def routinen_soll(karte, plan):
        """P-Routinen a-c: eigene Rechnung aus Rohkarte, nie Quellen-Helfer aufrufen."""
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(plan['zeitzone'])
        def zeit(iso):
            return datetime.fromisoformat(iso.replace('Z', '+00:00'))
        def lokal(iso):
            return zeit(iso).astimezone(zone).strftime('%Y-%m-%d %H:%M')
        plaene = {r['routine']: r for r in plan['routinen']}
        plaene.update({r['wache']: r for r in plan['wachen']})
        rows = []
        orca = karte['routinen']
        for r in orca if orca is not None else [dict(name=n) for n in plaene]:
            p = plaene.get(r['name'])
            row = dict(welt='orca', name=r['name'], takt=p['cron'] if p else None,
                zustand='nicht_messbar', ergebnis='unbekannt', naechster_lauf=None,
                letzter_lauf=None, dauer_ms=None, grund=None)
            if orca is None:
                row.update(grund=karte['grund'], zustand='wartet_auf_orca'
                           if karte['erreichbar'] is False else 'nicht_messbar')
            elif 'termine' not in r:
                row['grund'] = r['grund']
            else:
                termine = sorted(r['termine'], key=lambda t: zeit(t['termin']))
                starts = [t['start'] for t in termine if t['start'] is not None]
                row.update(naechster_lauf=r['nächster_lauf'],
                           letzter_lauf=max(starts, key=zeit) if starts else None)
                if termine:
                    t = termine[-1]
                    row.update(zustand=t['zustand'], ergebnis=t['ergebnis'] or 'unbekannt',
                               dauer_ms=t['dauer_ms'], grund=t['grund'])
                    alt = [v for v in termine[:-1] if v['zustand'] in
                           ('uebersprungen', 'fehlgeschlagen', 'nachgeholt', 'ausgeblieben')]
                    if t['zustand'] == 'puenktlich' and alt:
                        v = alt[-1]
                        dauer = 'Dauer nicht messbar' if v['dauer_ms'] is None else f'{v["dauer_ms"] // 1000} s'
                        row['grund'] = (f'zuletzt pünktlich; {lokal(v["termin"])} {v["zustand"]} '
                                        f'nach {dauer}: {v["grund"] or v["zustand"]}')
                else:
                    row['zustand'] = 'ausgeschaltet' if p and p.get('aktiv') is False else 'kein_termin_im_fenster'
            rows.append(row)
        aussen = karte['ausserhalb']
        if aussen['routinen'] is None:
            rows.append(dict(welt='karte', name='Außerhalb-Karte', takt=None,
                zustand='nicht_messbar', ergebnis=None, naechster_lauf=None,
                letzter_lauf=None, dauer_ms=None, grund=aussen['grund']))
        else:
            for r in aussen['routinen']:
                rows.append(dict(welt=r['welt'], name=r['name'], takt=r.get('takt_text'),
                    zustand=r['zustand'], ergebnis=None, naechster_lauf=r.get('naechster_lauf'),
                    letzter_lauf=r.get('letzter_lauf'), dauer_ms=None,
                    grund=r['grund'] or f'Außerhalb Orca: {r["zustand"]}; kein Orca-ERGEBNIS-Vertrag'))
        return rows

    def routinen_haenger(self, page, tafel):
        """P-Routinen d6: echte Naht, echtes Timeout, Enkel am gehaltenen Griff beobachten."""
        # M14: jeder Lauf hat eigene Bereitschafts-/Stoppdateien; alte
        # PID oder gesetztes Stoppsignal duerfen den Folgelauf nicht beeinflussen.
        ordner = self.ziel / 'e21-haenger' / uuid4().hex
        ordner.mkdir(parents=True)
        piddatei, stopp = ordner / 'enkel.pid', ordner / 'enkel.stopp'
        # V27: im Messlauf echte 90 s; nur pytest setzt die Modul-Konstante kurz.
        # 2*V27 Schlaf prueft Ueberschreiten; Enkel endet nach 2*V2 auch bei Probe-Abbruch.
        enkel = ("import time\nfrom pathlib import Path\n"
                 f"ende=time.monotonic()+{2 * V2!r}\n"
                 f"while not Path({str(stopp)!r}).exists() and time.monotonic()<ende:\n"
                 f" time.sleep({POLL!r})\n")  # Bereitschaftspollen, bestehende Probe-Konstante.
        karte = ordner / 'karte.py'
        karte.write_text('import sys, subprocess, time\nfrom pathlib import Path\n'
            f'sys.path.insert(0, {str(ROOT / "scripts")!r})\n'
            'from start_hilfe import verborgen_kwargs\n'
            f'p=subprocess.Popen([sys.executable,"-c",{enkel!r}], stdin=subprocess.DEVNULL, '
            'stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **verborgen_kwargs())\n'
            f'Path({str(piddatei)!r}).write_text(str(p.pid) + "\\n", encoding="ascii")\n'
            f'time.sleep({2 * KARTE_ZEIT_S!r})\n', encoding='utf-8')
        quelle = ordner / 'quelle.py'
        # Nur Tafel-Systemgrenze einfrieren: d6 muss exakt deren alte Felder erhalten.
        quelle.write_text('import sys, os, json\n'
            f'sys.path.insert(0, {str(ROOT / "scripts")!r})\nimport cockpit_quellen as cq\n'
            f'os.environ["KS_KARTE_SKRIPT"]={str(karte)!r}\n'
            f'cq.KARTE_ZEIT_S={KARTE_ZEIT_S!r}\n'
            'echt=cq.aufruf\n'
            f'tafel=json.loads({json.dumps(tafel)!r})\n'
            'def aufruf(args, **kw):\n'
            ' if "worker_tafel.py" in args[1]: return json.dumps(tafel)\n'
            ' return echt(args, **kw)\n'
            'cq.aufruf=aufruf\nprint(json.dumps(cq.routinen(), ensure_ascii=True))\n', encoding='utf-8')
        sammler = ordner / 'sammler.py'
        sammler.write_text('import sys, json\n'
            f'sys.path.insert(0, {str(ROOT / "scripts")!r})\nimport cockpit_erzeuger as ce\n'
            f'h=ce.sammeln_quelle("routinen", [sys.executable,{str(quelle)!r}], {str(self.ziel)!r})\n'
            'print(json.dumps(h, ensure_ascii=True))\n', encoding='utf-8')
        # M6: Probe-Huelle nur voruebergehend zeigen; P-145/P-Esc lesen danach
        # wieder exakt den Stand, aus dem ihre Erwartung berechnet wurde.
        huellenpfad = self.ziel / 'assets/daten/routinen.json'
        vorher = huellenpfad.read_bytes() if huellenpfad.exists() else None
        handle = None
        def zustand():
            if os.name == 'nt':
                import _winapi
                wert = _winapi.WaitForSingleObject(handle, 0)
                return 'tot' if wert == _winapi.WAIT_OBJECT_0 else 'lebt' if wert == _winapi.WAIT_TIMEOUT else 'unbestimmbar'
            import select
            return 'tot' if select.select([handle], [], [], 0)[0] else 'lebt'
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                lauf = pool.submit(self.aufruf, [sys.executable, str(sammler)], 'P-Routinen', 'haenger', V2)
                # Ereignis statt Blindschlaf; V2 ist Bestandsgrenze fuer fehlende Bereitschaft.
                ende = time.monotonic() + V2
                pid = pid_bereit(piddatei)
                while pid is None and not lauf.done() and time.monotonic() < ende:
                    time.sleep(POLL)
                    pid = pid_bereit(piddatei)
                if pid is None:
                    raise ValueError('Enkel-PID nicht vollstaendig und parsebar publiziert')
                if os.name == 'nt':
                    import _winapi
                    handle = _winapi.OpenProcess(_winapi.SYNCHRONIZE, False, pid)
                else:
                    handle = os.pidfd_open(pid)
                huelle = json.loads(lauf.result())
                beobachtung = zustand()  # Messwert ohne Soll: Enkel darf leben oder beendet sein.
            d = huelle['daten']
            self.routinen_laden(page, huelle)
            # Bereich 3 darf zugeklappt sein: textContent liest den gerenderten
            # Vertrag auch dann, innerText waere leer und kein Quellenbefund.
            text = page.locator('#p-ro_nachholen').text_content().strip()
            alt_gleich = (d['gesamt_ampel'] == tafel['gesamt_ampel']
                and d['handlungsbedarf'] == tafel['handlung']
                and all(d[f] == tafel[f] for f in ('ausgeblieben', 'verspaetet_offen', 'laeuft', 'routinen'))
                and d['anzahl_routinen'] == len(tafel['routinen'])
                and d['faelle'] == [dict(routine=f['routine'], seit=f['seit'],
                    text=' · '.join(f'{k}: {v}' for k, v in f['text'].items())) for f in tafel['faelle']])
            ok = (huelle['zustand'] == 'ok' and alt_gleich and d['orca_erreichbar'] is None
                and d['nachholen_7d'] is None and d['nachgeholt'] == []
                and all(r['zustand'] == 'nicht_messbar' for r in d['alle_routinen'])
                and f'timed out after {KARTE_ZEIT_S} seconds' in d['orca_grund']
                and KARTE_ZEIT_S <= huelle['dauer_s'] < V2
                and 'Karte nicht lesbar' in text and d['orca_grund'] in text
                and 'Orca: nicht erreichbar' not in text and beobachtung != 'unbestimmbar')
            messung = dict(ok=ok, grenze_s=KARTE_ZEIT_S, dauer_s=huelle['dauer_s'],
                enkel_nach_abbruch=beobachtung, alte_felder_gleich=alt_gleich, huelle=huelle, dom=text)
            self.speichern('P-Routinen', 'haenger-messung.json', messung)
            return messung
        finally:
            # Erst Attrappe beenden, auch wenn der DOM-Rueckbau spaeter scheitert.
            stopp.touch()
            try:
                if handle is not None:
                    try:
                        ende = time.monotonic() + V2
                        while zustand() == 'lebt' and time.monotonic() < ende:
                            time.sleep(POLL)
                        if zustand() != 'tot':
                            raise ValueError('Haenger-Enkel nach Aufraeumen nicht nachweislich beendet')
                    finally:
                        if os.name == 'nt':
                            import _winapi
                            _winapi.CloseHandle(handle)
                        else:
                            os.close(handle)
            finally:
                if vorher is not None:
                    huellenpfad.write_bytes(vorher)
                    self.routinen_laden(page, json.loads(vorher))

    def dienstluecke(self,page,prozess,glance):
        """Nicht bindender Audit-Hinweis: echter Serverausfall beim V5-Neuladen."""
        self.laden(page)
        origin = page.evaluate('performance.timeOrigin')
        prozess.terminate(); prozess.wait(timeout=V2)
        bis = time.monotonic()+2*V5
        fehlerseite = False
        while time.monotonic() < bis:
            try:
                if page.evaluate('performance.timeOrigin') != origin:
                    fehlerseite = page.locator('.teil').count() == 0
                    break
            except self.pw_error as exc:
                self.speichern('Audit-Dienstausfall','navigation.txt',str(exc))
            page.wait_for_timeout(1000)  # V5-Ereignis beobachten, kein Blind-Schlaf
        self.speichern('Audit-Dienstausfall','ausfall.json',{'fehlerseite':fehlerseite,'url':page.url,'teile':page.locator('.teil').count()})
        with self.glance(glance):
            # Server wieder oben; ohne Benutzereingriff bleibt eine Browser-Fehlerseite
            # ohne cockpit.js (also ohne V5-Intervall). Kein neuer Fallback gebaut.
            self.speichern('Audit-Dienstausfall','wieder_oben.json',{
                'url':page.url,'teile':page.locator('.teil').count(),
                'cockpit_skript':page.locator(COCKPIT_SKRIPT_SELEKTOR).count(),
                'befund':'C: Browser-Fehlerseite ohne eigenen Neuversuch' if fehlerseite else 'Ausfall nicht eingetreten'})

    def offen(self,k,grund):
        obj = {'kennung':k,'status':'nicht auswertbar','komplett':False,'grund':grund}
        self.ergebnisse[k] = obj; self.speichern(k,'ergebnis.json',obj)
        print(json.dumps(obj,ensure_ascii=True),flush=True)


def main(argv=None):
    # E219: ArgumentParser druckt schon bei -h Unicode aus __doc__/Hilfetext.
    # Ausgabegrenze vor parse_args setzen, nicht PYTHONUTF8 vom Aufrufer verlangen.
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, 'reconfigure'):
            strom.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--glance',type=Path)
    parser.add_argument('--browser',type=Path)
    parser.add_argument('--beleg-verdichten', type=Path, action='append',
                        help='nur bestehenden Beleg unter docs/belege/cockpit_w3 verdichten; kein Messlauf')
    parser.add_argument('--probe',type=Path,default=ROOT/'_runtime/w3/probe'/datetime.now().strftime('e15-%Y%m%d-%H%M%S'))
    parser.add_argument('--belege',type=Path,default=ROOT/'_runtime/w3/belege/e15')
    parser.add_argument('--stand',action='store_true',help='vorhandene Ergebnisse knapp ausgeben, kein Messlauf')
    parser.add_argument('--nur', choices=KENNUNGEN, action='append', help='nur benannte Prüfung(en); technische gemeinsame Vorbereitung bleibt')
    args = parser.parse_args(argv)
    if args.beleg_verdichten:
        for pfad in args.beleg_verdichten:
            beleg_verdichten(pfad)
        return 0
    if not args.stand and (args.glance is None or args.browser is None):
        parser.error('--glance und --browser sind für einen Messlauf erforderlich')
    probe = Probe(args.probe,args.belege)
    if args.stand:
        obj = json.loads((args.belege/'ergebnis.json').read_text(encoding='utf-8'))
        for r in obj['pruefungen']:
            print(r['kennung'],r['status'],r['komplett'])
            if r['kennung'] in ('P-Ampel', 'P-Test'):
                print(r['messung'])
        return 0
    if (args.belege/'ergebnis.json').exists():
        archiv = args.belege/'archiv'/datetime.now().strftime('%Y%m%d-%H%M%S')
        archiv.mkdir(parents=True)
        for name in (*KENNUNGEN,'infrastruktur','Audit-Dienstausfall','ergebnis.json','bericht.md'):
            p = args.belege/name
            if p.exists():
                p.rename(archiv/name)
    try:
        probe.run(args.glance,args.browser,args.nur)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        for k in (args.nur or KENNUNGEN):
            if k not in probe.ergebnisse:
                probe.offen(k,f'{type(exc).__name__}: {exc}')
    finally:
        for k in (args.nur or KENNUNGEN):
            if k not in probe.ergebnisse:
                probe.offen(k,'Messlauf abgebrochen; siehe Prozess-stderr')
        if hasattr(probe,'ce'):
            stand = probe.stand
            kennungen = args.nur or KENNUNGEN
            if stand != code_stand():
                raise RuntimeError('Code während Messlauf verändert; kein Abschlussbeleg zulässig')
            obj = {'cwd':str(ROOT),'probe':str(args.probe),
                'code_sha256': stand,
                'pruefungen':[dict(probe.ergebnisse[k], **probe.meta()) for k in kennungen],
                'komplett':all(probe.ergebnisse[k]['komplett'] for k in kennungen)}
            probe.speichern('', 'ergebnis.json', obj)
            zeilen = ['# E15 Messbericht', '', 'CWD: '+str(ROOT), '',
                'Code-Stand (SHA256): `'+json.dumps(stand)+'`', '',
                'Versioniert werden Urteil, Soll, Messwerte, code_sha256, Probe-Pfad und Rohdatei-Verweis. '
                'Rohausgaben bleiben ausschließlich unter `_runtime/` (vor Nachbesserung rund 426 MB); '
                'sie sind nicht versioniert und nach dem Räumen dieses Worktrees nicht aus Git rekonstruierbar. '
                'Alle folgenden Rohpfade sind lokal und relativ zum CWD, keine Repo-Beleg-Links. '
                'Die Großdatei-Grenze beträgt 500 KB; Rohdaten werden nicht abgeschnitten.', '',
                'Diese Tabelle nennt nur die tatsächlich in diesem Lauf gemessenen Prüfungen. '
                'Ältere GO-Ergebnisse ersetzen kein verfehltes oder nicht auswertbares Urteil dieses Laufs. '
                'Code-Hashes früherer Belege bleiben unverändert; Verdichtung/Fensterschutz im vorherigen '
                'Commit waren Änderungen am Prüfer nach den alten Messungen, keine Neumessung.', '',
                'Historie: frühere Hauptläufe unter archiv/; Wiedervorlagen-Nachläufe unter '
                'wiedervorlagen-fix* bleiben erhalten. Der erste f7-Nachlauf verfehlte den DOM-Hinweis '
                '(innerText statt textContent bei zugeklapptem Bereich); Nachläufe 2/3 bestanden. '
                'P-Ausfall misst f7 (Exit) und f8 (echter V2-Hänger). '
                'loadEventEnd misst nur das HTML-Skelett; P-145 nennt zusätzlich die Zeit bis zum dynamischen DOM.', '',
                '| Kennung | Soll | Messweg | Ergebnis |', '|---|---|---|---|']
            for k in kennungen:
                soll,weg = PRUEFPLAN[k]
                zeilen.append(f"| {k} | {soll} | {weg} | {probe.ergebnisse[k]['status']} |")
            zeilen += ['', '## Endtabelle (dieser Code-Stand)', '',
                '| Kennung | Ergebnis | code_sha256 |', '|---|---|---|']
            for k in kennungen:
                zeilen.append(f"| {k} | {probe.ergebnisse[k]['status']} | `{json.dumps(stand, sort_keys=True)}` |")
            zeilen += ['', 'Gesamt komplett: ' + str(obj['komplett']),
                '', 'Quellzustände und Ursachen (lokale Rohdaten, nicht versioniert): `'
                    +(args.belege/'infrastruktur/huellen.json').resolve().relative_to(ROOT).as_posix()+'`.',
                '', 'Historische Prüferkorrekturen: 104131: Ampel-Textabgrenzung/DOM-Leerwerte und f1/f2-null-Abgleich korrigiert; '
                '104251: direkter wartet_liste-Abbruch, kein fachlich auswertbarer Vergleich. '
                '115636: UTF-8-Probewrapper für f7/f8 korrigiert. '
                '115947 und nachfolgender Hauptlauf: Halte- UND Wartende-Quellenfehler (u.a. HTTP 504), '
                'keine nachträgliche Umwertung als bestanden. '
                'Aktuell: exakte DOM-Listen/CI-Felder, Browserwert gegen aktuelle Probe-Datei, '
                 'kein sofortiger Voll-Retry bei HTTP 5xx; nur betroffene Prüfungen mit --nur, '
                 'höchstens 3 Wiederholungen im Abstand ≥5 min (Auftrag 3e, BAUCH). '
                 'Metadaten in jedem Einzel-Ergebnis.', '']
            zeilen += ['## Quellen dieses Laufs', '', '| Quelle | Zustand | Ursache |', '|---|---|---|']
            huellenpfad = args.belege/'infrastruktur/huellen.json'
            if huellenpfad.exists():
                for q, h in json.loads(huellenpfad.read_text(encoding='utf-8')).items():
                    zeilen.append(f"| {q} | {h['zustand']} | {json.dumps(h['fehler'],ensure_ascii=False)} |")
            for k in kennungen:
                r = probe.ergebnisse[k]
                if 'grund' in r or r.get('messbefunde'):
                    zeilen += ['', k + ': ' + r.get('grund', '') + ' ' + str(r.get('messbefunde', []))]
            zeilen += ['']
            zeilen += historie(args.belege)
            probe.ce.atomar(args.belege/'bericht.md','\n'.join(zeilen)+'\n')
            print(json.dumps({k:r['status'] for k,r in probe.ergebnisse.items()},ensure_ascii=True))
    return 0 if all(probe.ergebnisse[k]['komplett'] for k in (args.nur or KENNUNGEN)) else 1


if __name__ == '__main__':
    raise SystemExit(main())
