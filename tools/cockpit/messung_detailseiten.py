"""W14 E3: übernommen aus _runtime/w14/messung_e2.py, ohne feste Wartezeiten.

Aufruf: python tools/cockpit/messung_detailseiten.py [--e4 | --e5 | --e6 | --e7 | --e8 | --e9] [ausgabe.md]
KS_COCKPIT_GLANCE_EXE benennt Glance. Nur eigene Instanzen auf freien Ports,
nie 8080; die Live-Daten werden ausschließlich gelesen, nichts zurückgeschrieben.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

try:
    import psutil
except ImportError:
    psutil = None

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import cockpit_erzeuger as ce
import cockpit_quellen as cq
from start_hilfe import verborgen_kwargs
import wurzeln

# Pfade aus Messung E2 / Auftrag E3; Repo relativ zum Skript, Live nur Lesequelle.
LIVE = Path(os.environ['LOCALAPPDATA']) / 'ks-bau/cockpit'
EXE = Path(os.environ.get('KS_COCKPIT_GLANCE_EXE') or LIVE / 'glance/glance.exe')
# E3b: Ohne ausdrücklichen Ausgabepfad keine vorhandenen Handergänzungen
# ersetzen. Automatische Ausgabe erhält per mkstemp einen eigenen Namen.
# E4-Code-Review: Schalter dürfen vor oder nach dem optionalen Pfad stehen;
# ohne Pfad bleibt die kollisionsfreie mkstemp-Ausgabe erhalten.
_parser = argparse.ArgumentParser(description=__doc__)
_reihe = _parser.add_mutually_exclusive_group()
_reihe.add_argument('--e4', action='store_true')
_reihe.add_argument('--e5', action='store_true')
_reihe.add_argument('--e6', action='store_true')
_reihe.add_argument('--e7', action='store_true')
_reihe.add_argument('--e8', action='store_true')
_reihe.add_argument('--e9', action='store_true')
_parser.add_argument('ausgabe', nargs='?', type=Path)
_args = _parser.parse_args()
AUS = _args.ausgabe
# Drei Stichproben und Bestandsgrößen aus messung_e2.md: vergleichbare Last,
# keine Begrenzung der echten Seite. 1500 ist die zusätzliche Belastungsprobe.
LAEUFE = 3
STAENDE = [('live', None, None), ('247', 247, 39), ('322', 322, 60), ('1500', 1500, 150)]
SEITEN = ('hg_tab-detail',)  # E13: zusammengeführte Handgriffe-Seite.
# E4-Auftrag: ausdrücklich vier weitere Seiten und rund 500 Zeilen;
# --e4 wählt diese Messreihe, E3-Aufrufe bleiben unverändert reproduzierbar.
E4 = _args.e4
if E4:
    STAENDE = [('live', None, None), ('500', 500, None)]
    SEITEN = ('w_tab-detail', 'wv_tab-detail')  # E13: je Seitenpaar eine Seite.
E5 = _args.e5
if E5:
    # E5-Auftrag: Live-Kopie und rund 1000 Protokolle an 100 Tickets.
    # Nur Belastungsdaten, keine Produktivgrenze; Handgriffe bleiben vollständig.
    STAENDE = [('live', None, None), ('1000', 1000, 100)]
    SEITEN = ('hz_prot-detail', 'ht_tafel-detail')  # E13: Protokoll-Dublette entfällt.
E6 = _args.e6
if E6:
    # E6-Auftrag: alle drei Seiten live, zusätzlich nur Tickets mit rund 500 Zeilen.
    # 500 ist Messlast, keine Produktivgrenze; drei Wiederholungen wie E2.
    STAENDE = [('live', None, None), ('500', 500, None)]
    SEITEN = ('ti_zuletzt-detail', 'vg_liste-detail', 'vg_ideen-detail')
E7 = _args.e7
if E7:
    # E7-Auftrag: vier Live-Seiten, nur Meldungen zusätzlich 1500 Fälle; reine Messlast.
    STAENDE = [('live', None, None), ('1500', 1500, None)]
    SEITEN = ('ro_tab-detail', 'ro_meld-detail', 'ro_alle-detail', 'gl_tab-detail')
E8 = _args.e8
if E8:
    # E8-Auftrag: fünf neue Seiten und gl_tab-detail, nur Live-Kopie; reine Messlast,
    # Grenzwerte unverändert (Antwort 2000 ms, Suche 500 ms).
    STAENDE = [('live', None, None)]
    SEITEN = ('te_mut-detail', 'te_quar-detail', 'te_ci-detail', 'sy_kenn-detail', 'sy_dienste-detail',
              'gl_tab-detail')
E9 = _args.e9
if E9:
    # E9-Auftrag: vier neue Detailseiten plus Wartende; nur ungekürzte Live-Kopie.
    # Drei Läufe wie E2; Antwort 2000 ms / Suche 500 ms bleiben unverändert.
    STAENDE = [('live', None, None)]
    SEITEN = ('ho_tab-detail', 'sk_tab-detail', 'mo_matrix-detail', 'le_dienste-detail', 'w_tab-detail')
# W14-Plan: >2000 ms Öffnen / >500 ms Suche lösen Bibliotheksvergleich aus.
ANTWORT_ZIEL_MS, SUCHE_ZIEL_MS = 2000, 500
# Aus E2 unverändert: 15 s ohne verwertbare Antwort => Diagnose, kein grünes Resultat.
# Schutz vor hängendem HTTP/Browser; keine Erhöhung bei langsamen Ergebnissen.
FEHLER_MS = 15000
SUCHE = 'git'  # identischer Suchtext wie Messung E2.


def frei():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        if port == 8080:
            return frei()
        return port


def daten_schreiben(roh, n, tickets, pfad):
    huelle = copy.deepcopy(roh)
    daten = huelle['daten']
    if n:
        key = 'protokolle' if E5 else 'handgriffe'
        basis = [h for h in daten[key] if h.get('ticket_offen')]
        if not basis:
            raise ValueError(f'Keine offenen Live-{key} als Messgrundlage')
        neu = []
        for i in range(n):
            h = copy.deepcopy(basis[i % len(basis)])
            # Unveränderte E2-Lastverteilung: 7 verteilt Tickets, 40 Alterswerte;
            # keine Produktivgrenzen. Null bleibt unbekannt, statt Daten zu erfinden.
            h['nr'] = 9000 + (i * 7) % tickets
            if h.get('alter_tage') is not None:
                h['alter_tage'] = (h['alter_tage'] + i // len(basis)) % 40
            textfeld = 'frage' if E5 else 'text'
            h[textfeld] = f"{h[textfeld]} [{i}]"
            neu.append(h)
        daten[key] = neu
        daten['offen_gesamt'] = len(daten['handgriffe']) + len(daten['protokolle'])
    for key in ('handgriffe', 'protokolle'):
        for r in daten[key]:
            for feld in ('ticket_titel', 'kurz_text', 'kurz_aktuell'):
                r.setdefault(feld, None)
    cq.halte_auswahl(daten)
    pfad.write_text(json.dumps(huelle, ensure_ascii=False), encoding='utf-8')
    if E5:
        return len(daten['protokolle']), len(daten['gruppen']['protokolle'])
    return len(daten['handgriffe']), len(daten['gruppen']['handgriffe'])


def e4_daten_schreiben(roh, n, pfad):
    huelle = copy.deepcopy(roh)
    daten = huelle['daten']
    if n:
        basis = daten['eintraege']
        if not basis:
            raise ValueError(f'Keine Live-Einträge für {pfad.name}')
        daten['eintraege'] = [dict(basis[i % len(basis)]) for i in range(n)]
        for i, row in enumerate(daten['eintraege']):
            # Audit 1024c429018b: n verschiedene Tage (bei E4 n=500),
            # statt nur Live-Alter zu kopieren. Prüft auch die Kopf-Auswertung
            # je eindeutigem Alter; reine Messlast, keine Produktivgrenze.
            alterfeld = 'alter_tage' if 'nr' in row else 'tage_ueber'
            row[alterfeld] = i
            if 'nr' in row:
                row['nr'] = 9000 + i  # E4-Messdaten, keine Produktivgrenze.
            if 'id' in row:
                row['id'] = f"{row['id']} [{i}]"
        if 'anzahl' in daten:
            daten['anzahl'] = n
        if 'faellig' in daten:
            daten['faellig'] = n
    pfad.write_text(json.dumps(huelle, ensure_ascii=False), encoding='utf-8')
    return len(daten['eintraege']), 0


def e6_daten_schreiben(original, n, pfad, slug):
    huelle = copy.deepcopy(original)
    daten = huelle['daten']
    if n:
        basis = daten['zuletzt']
        if not basis:
            raise ValueError('Keine Live-Tickets als Messgrundlage')
        daten['zuletzt'] = [dict(copy.deepcopy(basis[i % len(basis)]), nr=9000 + i) for i in range(n)]
    pfad.write_text(json.dumps(huelle, ensure_ascii=False), encoding='utf-8')
    if slug == 'ti_zuletzt-detail':
        return len(daten['zuletzt']), 0
    if slug == 'vg_ideen-detail':
        return len(daten['ideen']), 0
    # E6-Vertrag: jeder Nicht-Listen-Eintrag der Optionen ist ein Zähler,
    # auch bei null. Keine handgepflegte zweite Zählerzahl im Messskript.
    import yaml
    cfg = yaml.safe_load((ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
    optionen = next(p['columns'][0]['widgets'][0]['options'] for p in cfg['pages'] if p.get('slug') == slug)
    return sum(f.get('typ') != 'liste' for f in optionen['felder']), 0


def e7_daten_schreiben(original, n, pfad, slug):
    huelle = copy.deepcopy(original)
    daten = huelle['daten']
    if slug == 'gl_tab-detail':
        anzahl, gruppenzahl = len(daten['laeufe']), 0
    else:
        if n:
            basis = daten['faelle']
            if not basis:
                raise ValueError('Keine Live-Fälle als Messgrundlage')
            daten['faelle'] = [dict(copy.deepcopy(basis[i % len(basis)]),
                                   text=f'{basis[i % len(basis)]["text"]} [{i}]') for i in range(n)]
            from zoneinfo import ZoneInfo
            zone = ZoneInfo('Europe/Berlin')
            from datetime import datetime
            daten['handlungsbedarf'] = [r for r in daten['handlungsbedarf'] if r['art'] != 'fall'] + [
                {'art': 'fall', 'text': f'{r["routine"]} · {r["text"]} · seit '
                 + datetime.fromisoformat(r['seit']).astimezone(zone).strftime('%Y-%m-%d %H:%M')}
                for r in daten['faelle']]
        # Kopie erhält genau die additiven E7-Sammlerwerte; kein Schreiben in die Live-Quelle.
        daten['faelle_gleich'] = cq._faelle_gleich(daten['handlungsbedarf'], daten['faelle'])
        gruppen = {}
        for i, r in enumerate(daten['faelle']):
            g = gruppen.setdefault(r['routine'], dict(nr=r['routine'], titel=r['routine'], anzahl=0, pos=i, eintraege=[]))
            g['anzahl'] += 1
            g['eintraege'].append(i)
        daten['gruppen'] = {'faelle': list(gruppen.values())}
        key = {'ro_tab-detail': 'routinen', 'ro_meld-detail': 'faelle', 'ro_alle-detail': 'alle_routinen'}[slug]
        anzahl = len(daten[key])
        gruppenzahl = len(gruppen) if slug == 'ro_meld-detail' and daten['faelle_gleich'] is True else 0
    pfad.write_text(json.dumps(huelle, ensure_ascii=False), encoding='utf-8')
    return anzahl, gruppenzahl


def e8_daten_schreiben(original, n, pfad, slug):
    """E8: Live-Kopie; nur der additive Sammler-Anteil wird abgeleitet (verlauf/gruppen), nichts gekürzt."""
    huelle = copy.deepcopy(original)
    daten = huelle['daten']
    if slug == 'te_mut-detail':
        daten['verlauf'], daten['gruppen'] = cq.mutation_verlauf(daten['ziele'])
        anzahl, gruppenzahl = len(daten['verlauf']), len(daten['gruppen']['verlauf'])
    elif slug == 'te_quar-detail':
        anzahl, gruppenzahl = len(daten['datei_zeilen']) + len(daten['test_zeilen']), 0
    elif slug == 'te_ci-detail':
        anzahl, gruppenzahl = len(daten['laeufe']), 0
    elif slug == 'sy_kenn-detail':
        anzahl, gruppenzahl = len(daten['laufwerke']), 0
    elif slug == 'gl_tab-detail':
        anzahl, gruppenzahl = len(daten['laeufe']), 0
    else:
        anzahl, gruppenzahl = len(daten['dienste']) + len(daten['prometheus_jobs']), 0
    pfad.write_text(json.dumps(huelle, ensure_ascii=False), encoding='utf-8')
    return anzahl, gruppenzahl


def bereit(port, prozess):
    ende = time.monotonic() + FEHLER_MS / 1000
    while True:
        if prozess.poll() is not None:
            raise RuntimeError(f'Glance beendet: {prozess.returncode}')
        rest = ende - time.monotonic()
        if rest <= 0:
            raise TimeoutError('Glance ohne HTTP-Bereitschaft')
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=rest) as antwort:
                if antwort.status == 200:
                    return
        except OSError:
            # Zustand abfragen, nicht einen festen Start-/Cache-Schlaf annehmen.
            continue


def messen(pw, port, slug):
    cpu = psutil.cpu_percent(interval=None) if psutil else None
    t = time.perf_counter()
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/pages/{slug}/content/', timeout=FEHLER_MS / 1000) as antwort:
        html = antwort.read()
    api = (time.perf_counter() - t) * 1000
    # W14 E8: leere Live-Liste (z. B. Quarantäne mit 0 Einträgen) trägt .detail-liste mit Leertext statt .dl-eintrag.
    if b'dl-eintrag' not in html and not (b'detail-liste' in html and b'Keine Eintr' in html):
        raise ValueError('Keine Listeneinträge im Glance-Inhalt')
    browser = pw.chromium.launch(channel='msedge')
    try:
        pg = browser.new_page(viewport={'width': 1600, 'height': 1000})  # E2-Vergleichsfenster.
        pg.set_default_timeout(FEHLER_MS)
        t = time.perf_counter()
        pg.goto(f'http://127.0.0.1:{port}/{slug}', wait_until='commit')
        pg.wait_for_selector('.dl-bedienung:not([hidden])', state='visible')
        if E6 or E7 or E8 or E9:
            # E6 bis E9: sichtbare Bedienung ist noch kein gezeichnetes erstes Bild.
            # Zwei Bild-Takte wie die E2-Reaktionsmessung; initiales Zeichnen
            # gehört zu Liste ms, nicht zur späteren Suchreaktion. Keine Stoppuhr.
            pg.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        stehen = (time.perf_counter() - t) * 1000
        anzahl = pg.locator('.dl-eintrag').count()
        gruppen = pg.locator('.dl-gruppe').count()
        # Zwei Bild-Takte aus E2: Eingabe bis sichtbarer Browser-Reaktion, keine feste Wartezeit.
        js = '''async (aktion) => {const t=performance.now();
          const i=document.querySelector('.dl-bedienung input[type=search]');
          const s=document.querySelector('.dl-reihenfolge');
          if(aktion==='suche'){i.value='git';i.dispatchEvent(new Event('input'));}
          else {i.value='';i.dispatchEvent(new Event('input'));s.selectedIndex=1;s.dispatchEvent(new Event('change'));}
          const funktion=performance.now()-t;
          // E5/Nachmessung E4: Layout getrennt erzwingen; danach dieselben
          // zwei Bild-Takte wie E2. Bildwartezeit ist nicht reine Paint-CPU.
          const layoutStart=performance.now();
          document.querySelector('.detail-liste').getBoundingClientRect();
          const layout=performance.now()-layoutStart;
          await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          return {gesamt:performance.now()-t,funktion,layout};}'''
        suche_zeit = pg.evaluate(js, 'suche')
        suche = suche_zeit['gesamt']
        treffer = pg.locator('output.dl-zaehler').inner_text()
        umsortieren = pg.evaluate(js, 'sortieren')['gesamt']
        return dict(api=api, stehen=stehen, suche=suche, suchfunktion=suche_zeit['funktion'],
                    neuzeichnen=suche_zeit['layout'], bildwartezeit=suche-suche_zeit['funktion']-suche_zeit['layout'],
                    umsortieren=umsortieren,
                    eintraege=anzahl, gruppen=gruppen, cpu=cpu, treffer=treffer)
    finally:
        browser.close()


def main():
    import shutil
    try:
        ordner = (Path(wurzeln.papier_basis()) / wurzeln.REL_BELEGE / 'cockpit_w14'
                  if AUS is None else AUS.parent)
        ordner.mkdir(parents=True, exist_ok=True)
    except (OSError, wurzeln.WurzelFehler) as exc:
        print(f'Messung-Beleg nicht schreibbar: {type(exc).__name__}', file=sys.stderr)
        return 1
    t0 = time.perf_counter()
    live_json = next(LIVE.rglob('halte.json'))
    roh = json.loads(live_json.read_text(encoding='utf-8'))
    erg = []
    with tempfile.TemporaryDirectory(prefix='ks-w14-e3-') as tmp, sync_playwright() as pw:
        ziel = Path(tmp)
        assets = ziel / 'assets'
        shutil.copytree(ROOT / 'tools/cockpit/assets', assets)
        shutil.copytree(live_json.parent, assets / 'daten', dirs_exist_ok=True)
        for name, n, tickets in STAENDE:
            if not E4 and not E6 and not E7 and not E8 and not E9:
                ist_n, ist_t = daten_schreiben(roh, n, tickets, assets / 'daten/halte.json')
            for slug in SEITEN:
                if E9:
                    # Quelle unverändert kopieren; keine GJSON-Ausdrücke als Python-Pfade.
                    quelle, feld = {'ho_tab-detail': ('hooks_skripte', 'hooks'),
                                    'sk_tab-detail': ('hooks_skripte', 'skripte'),
                                    'mo_matrix-detail': ('modelle', 'matrix'),
                                    'le_dienste-detail': ('leistung', 'ziele'),
                                    'w_tab-detail': ('wartende', 'eintraege')}[slug]
                    original = json.loads((live_json.parent / f'{quelle}.json').read_text(encoding='utf-8'))
                    ist_n, ist_t = len(original['daten'][feld]), 0
                if E8:
                    quelle = {'te_mut-detail': 'mutation_trend', 'te_quar-detail': 'tests_quarantaene',
                              'te_ci-detail': 'tests_ci', 'gl_tab-detail': 'graph'}.get(slug, 'system')
                    original = json.loads((live_json.parent / f'{quelle}.json').read_text(encoding='utf-8'))
                    ist_n, ist_t = e8_daten_schreiben(original, n, assets / f'daten/{quelle}.json', slug)
                if E7:
                    if n and slug != 'ro_meld-detail':
                        continue  # E7-Auftrag: Belastungsprobe nur Fälle, alle vier Seiten live.
                    quelle = 'graph' if slug == 'gl_tab-detail' else 'routinen'
                    original = json.loads((live_json.parent / f'{quelle}.json').read_text(encoding='utf-8'))
                    ist_n, ist_t = e7_daten_schreiben(original, n, assets / f'daten/{quelle}.json', slug)
                if E6:
                    if n and slug != 'ti_zuletzt-detail':
                        continue  # Auftrag: Belastungsprobe nur Tickets; alle drei Seiten live.
                    quelle = 'tickets' if slug == 'ti_zuletzt-detail' else 'vergessen'
                    original = json.loads((live_json.parent / f'{quelle}.json').read_text(encoding='utf-8'))
                    ist_n, ist_t = e6_daten_schreiben(original, n, assets / f'daten/{quelle}.json', slug)
                if E4:
                    quelle = 'wiedervorlagen' if slug.startswith('wv_') else 'wartende'
                    original = json.loads((live_json.parent / f'{quelle}.json').read_text(encoding='utf-8'))
                    ist_n, ist_t = e4_daten_schreiben(original, n, assets / f'daten/{quelle}.json')
                for lauf in range(1, LAEUFE + 1):
                    # Neue Instanz je Messung: API garantiert kalt, kein Cache-Schlaf.
                    port = frei()
                    # Platzhalter ersetzt allein der Erzeuger; die Messdaten in
                    # assets/daten bleiben dabei unberührt.
                    fehler = ce.vorlagen_kopieren(ziel, ROOT / 'tools/cockpit', port)
                    if fehler:
                        raise RuntimeError(f'Seitenvorlage unvollständig: {fehler}')
                    config = ziel / 'glance/glance.yml'
                    erwartet_n = ist_n
                    erwartet_t = ist_t
                    if E5 and slug == 'ht_tafel-detail':
                        erwartet_n += len(roh['daten']['handgriffe'])
                        erwartet_t = 0
                    r = dict(stand=name, slug=slug, lauf=lauf, port=port,
                             eintraege=erwartet_n, gruppen=erwartet_t)
                    with (ziel / 'glance.log').open('w', encoding='utf-8') as log:
                        p = subprocess.Popen([str(EXE), '--config', str(config)], cwd=ziel,
                                             stdout=log, stderr=subprocess.STDOUT, **verborgen_kwargs())
                        try:
                            bereit(port, p)
                            r.update(messen(pw, port, slug))
                            assert (r['eintraege'], r['gruppen']) == (erwartet_n, erwartet_t), 'Datenverlust'
                        except Exception as exc:
                            r['fehler'] = f'{type(exc).__name__}: {exc}'
                        finally:
                            p.terminate()
                            p.wait()  # eigenes Glance, kein fremder Dienst/Port.
                    erg.append(r)
                    print(json.dumps(r, ensure_ascii=True), flush=True)
    z = ['# Messung E9: Hooks, Skripte, Modelle, Leichtbau und Wartende' if E9 else '# Messung E8: Tests und System' if E8 else '# Messung E7: Routinen und Graph-Läufe' if E7 else '# Messung E6: Tickets und Ideen' if E6 else '# Messung E5: Protokolle und Halte-Tafel' if E5 else '# Messung E4: Wartende und Wiedervorlagen' if E4 else '# Messung E3: Handgriffe-Detailseiten', '',
         f'Skript `tools/cockpit/messung_detailseiten.py`, Glance `{EXE}`; Dauer {time.perf_counter()-t0:.1f} s.',
         (f'Live-Kopie: `{live_json.parent}` (nur gelesen); vier E9-Seiten und w_tab-detail, alle Felder unverändert kopiert, keine synthetischen Daten. Port 8080 unberührt.' if E9 else f'Live-Kopie: `{live_json.parent}` (nur gelesen); die fünf E8-Seiten und gl_tab-detail live; der additive Sammler-Anteil (verlauf/gruppen) ist in der Kopie wie im Sammler abgeleitet, kein Feld gekürzt. Port 8080 unberührt.' if E8 else f'Live-Kopie: `{live_json.parent}` (nur gelesen); vier E7-Seiten live, Meldungen zusätzlich mit 1500 vollständigen Fällen; E7-Vergleich und Gruppen in der Kopie wie im Sammler abgeleitet. Port 8080 unberührt.' if E7 else f'Live-Kopie: `{live_json.parent}` (nur gelesen); alle drei E6-Seiten live, Tickets zusätzlich durch vollständige Zeilenkopien auf 500 erweitert (Nummern 9000 bis 9499). Kein Feld wird gekürzt; Port 8080 unberührt.' if E6 else f'Live-Kopie: `{live_json.parent}` (nur gelesen); E4 erweitert jede Quelle durch Kopien ihrer vollständigen Zeilen auf 500 Einträge. Messkennungen werden unterschieden und alter_tage/tage_ueber auf 0 bis 499 gesetzt (500 verschiedene Tage je Quelle, Audit 1024c429018b); alle anderen Felder bleiben kopiert. Gruppenzahl 0 bedeutet flache Liste. Port 8080 unberührt.' if E4 else
          f'Live-Kopie: `{live_json}` (nur gelesen); synthetische Erweiterungen wie E2, bei E5 1000 Protokolle an 100 Tickets, 40 Alterswerte. Halte-Tafel zusätzlich mit allen Live-Handgriffen. Port 8080 unberührt.'),
         'API: erste Inhaltsanfrage einer neuen Glance-Instanz je Lauf (kalt). Browser: danach, API-Cache gegebenenfalls warm; deshalb Browserzeiten nicht als kalter E2-Vergleich ausgeben.',
         'E6 bis E9: Liste ms schließt das erste Zeichnen (zwei Bild-Takte nach sichtbarer Bedienung) ein. Erst danach wird gesucht; keine Vermischung von initialem Zeichnen und Suchreaktion.' if E6 or E7 or E8 or E9 else '',
         'Edge headless, 1600 × 1000. Suche git, Umsortieren auf die zweite konfigurierte Reihenfolge-Option der jeweiligen Seite, jeweils bis zwei Bild-Takte später. Keine festen Wartezeiten.',
         f'Auslöser laut W14: API {ANTWORT_ZIEL_MS} ms / Suche {SUCHE_ZIEL_MS} ms. Fehlerdiagnose unverändert {FEHLER_MS} ms. Drei Läufe je Stand und Seite aus E2.',
         'CPU: psutil.cpu_percent(interval=None), nichtblockierende Stichprobe seit letzter Abfrage; erste Stichprobe nicht belastbar. Keine Behauptung über fremde laufende Prozesse.', '',
         '| Stand | Seite | Lauf | Einträge / Gruppen | API ms | Liste ms | Suche ms | Sortieren ms | CPU % | Port |',
         '|---|---|---|---|---|---|---|---|---|---|']
    for r in erg:
        if 'fehler' in r:
            z.append(f"| {r['stand']} | {r['slug']} | {r['lauf']} | {r['eintraege']} / {r['gruppen']} | {r['fehler']} | | | | | {r['port']} |")
        else:
            vals = ' | '.join(f'{r[k]:.0f}' for k in ('api', 'stehen', 'suche', 'umsortieren'))
            cpu = '' if r['cpu'] is None else str(r['cpu'])
            z.append(f"| {r['stand']} | {r['slug']} | {r['lauf']} | {r['eintraege']} / {r['gruppen']} | {vals} | {cpu} | {r['port']} |")
    # E3b (a): auch Live-/Belastungsfehler verhindern ein grünes Gesamturteil.
    ziel_ok = bool(erg) and all('fehler' not in r for r in erg) and all(
        r['api'] < ANTWORT_ZIEL_MS for r in erg if E4 or E5 or E6 or E7 or E8 or E9 or r['stand'] in ('247', '322'))
    if (E4 or E5 or E6 or E7 or E8 or E9) and ziel_ok:
        ziel_ok = all(statistics.median(r['suche'] for r in erg if r['stand'] == name and r['slug'] == slug) < SUCHE_ZIEL_MS
                      for name, slug in dict.fromkeys((r['stand'], r['slug']) for r in erg))
    urteil = f'live: API unter 2000 ms, Suche im Median unter 500 ms' if E8 or E9 else f'Live und {1500 if E7 else 1000 if E5 else 500}: API unter 2000 ms, Suche im Median unter 500 ms' if E4 or E5 or E6 or E7 else '247 und 322 jeweils unter 2000 ms Glance-Antwort'
    z += ['', f'**{urteil}: {"ja" if ziel_ok else "nein"}.**', '',
          '## Median je Stand / Seite (ms)', '', '| Stand | Seite | API | Liste | Suche | Sortieren |', '|---|---|---|---|---|---|']
    for name, _, _ in STAENDE:
        for slug in SEITEN:
            rows = [r for r in erg if r['stand'] == name and r['slug'] == slug and 'fehler' not in r]
            if rows:
                vals = ' | '.join(f'{statistics.median(r[k] for r in rows):.0f}' for k in ('api', 'stehen', 'suche', 'umsortieren'))
                z.append(f'| {name} | {slug} | {vals} |')
    einzelmessungen = [r for r in erg if 'fehler' not in r and 'suchfunktion' in r]
    if einzelmessungen:
        z += ['', '## Suchfunktion und anschließendes Neuzeichnen einzeln (ms)', '',
              'Die Such-Gesamtzeit enthält Browser-Wartezeit nach dem Laden (Nachmessung E4). '
              'Funktion = synchroner input-Handler inklusive Filtern/Zähler; Neuzeichnen = synchron erzwungenes '
              'Style/Layout über getBoundingClientRect. Bildwartezeit = verbleibender Rest bis zum zweiten '
              'requestAnimationFrame einschließlich Paint und Browser-Wartezeit, nicht reine Paint-CPU.', '',
              '| Stand | Seite | Lauf | Funktion | Neuzeichnen (Layout) | Bildwartezeit | Gesamt |',
              '|---|---|---|---|---|---|---|']
        for r in einzelmessungen:
            z.append(f"| {r['stand']} | {r['slug']} | {r['lauf']} | {r['suchfunktion']:.1f} | {r['neuzeichnen']:.1f} | {r['bildwartezeit']:.1f} | {r['suche']:.1f} |")
    ausgabe = AUS
    if ausgabe is None:
        fd, name = tempfile.mkstemp(prefix='messung_detailseiten-', suffix='.md', dir=ordner)
        os.close(fd)
        ausgabe = Path(name)
    ausgabe.parent.mkdir(parents=True, exist_ok=True)
    print(f'Messung schreibt nach: {ausgabe} (explizites Ziel)' if AUS is not None else
          f'Messung schreibt nach: {ausgabe} (eigene neue Datei; vorhandene Messdateien bleiben unverändert)', flush=True)
    ausgabe.write_text('\n'.join(z) + '\n', encoding='utf-8')
    return 0 if ziel_ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
