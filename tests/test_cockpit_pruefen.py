"""E15-Auswertungen und opt-in Edge-DOM-Regressionen; keine echten Ablagen."""
import importlib.util
from contextlib import nullcontext
from html import escape
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE

# Importiert test_cockpit_seite (Glance-Start, echte Kindprozesse) und legt den
# echten DOM-Vertrag an Glance und Browser an; Attrappen prüfen das nicht.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Importiert test_cockpit_seite und startet Glance samt Browser-CDP für echte Seiten-Verträge; echte Glance-Instanz, Edge headless und echte Karten-Kindprozesse inkl. 1-s-Haenger (P-Routinen); Attrappen prüfen weder Glance-Rendering noch Browser-Verhalten.",
    zustaendig="Ticket #4052 / SYS-COCKPIT-01 und #2818 (SYS-COCKPIT-01 W3)",
)


@pytest.fixture
def pruefer():
    spec = importlib.util.spec_from_file_location('cockpit_pruefen_e15',
        Path(__file__).resolve().parents[1] / 'tools/cockpit/pruefen_e15.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_w16_rolle_planer_im_soll(pruefer):
    # W13/51: Nachbar test_e16_ci_links_zeigen_auf_baupruefung prueft nur Links.
    # Der echte Detail-Pruefpfad muss dieselbe sichtbare Marke erwarten wie die Seite.
    daten = {'zuletzt': [{'nr': 7, 'titel': 'Probe', 'marken': ['rolle:planer']}]}
    widget = {'options': {'teil': 'ti_zuletzt'}, 'url': 'tickets.json'}
    soll, _ = pruefer.w8_zeilen_soll(widget, {'tickets': {'daten': daten}}, alle=True)
    assert 'Rolle: Planer' in str(soll)
    assert 'rolle:planer' not in str(soll)
    assert pruefer.e13_markenwort_soll('unbekannt') == 'unbekannt'


def test_e16_direkt_bindet_projekt_ablauf_und_papier(pruefer, tmp_path, monkeypatch):
    import cockpit_quellen as cq
    for rel in ('scripts', 'papier/docs/worker', 'papier/docs/vorhaben'):
        (tmp_path / rel).mkdir(parents=True)
    (tmp_path / 'scripts/testgate_ausnahmen.txt').write_text('', encoding='utf-8')
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path)
    monkeypatch.setenv('KS_PAPIER_ROOT', str(tmp_path / 'papier'))
    monkeypatch.setenv('GH_REPO', 'fremd/projekt')
    monkeypatch.setattr(pruefer, 'routine_namen', lambda: set())
    monkeypatch.setattr(pruefer, 'ampel_mehrdeutig', lambda *a: [])
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.cq = cq
    p.env = dict(os.environ)  # Probe.aufruf uebergibt diesen Snapshot, nicht os.environ.
    gesehen = []
    def aufruf(cmd, *a, **kw):
        gesehen.append((cmd, p.env.get('GH_REPO')))
        return '{}'
    p.aufruf = aufruf
    p.speichern = lambda *a: None
    p.direkt('probe')
    ci = next(cmd for cmd, _ in gesehen if cmd[:3] == ['gh', 'run', 'list'])
    assert '-R' in ci and ci[ci.index('-R') + 1] == 'Hans-Henschel/ks-bau'
    assert ci[ci.index('--workflow') + 1] == 'ks-bau-pruefung.yml'
    assert ci[ci.index('--limit') + 1] == '100'
    park = next(cmd for cmd, _ in gesehen if len(cmd) > 1 and Path(cmd[1]).name == 'park_wiedervorlage.py')
    assert '--github' in park and Path(park[park.index('--root') + 1]) == tmp_path / 'papier'
    assert all(repo == 'Hans-Henschel/kalter-stern' for cmd, repo in gesehen)


def test_e16_ci_links_zeigen_auf_baupruefung(pruefer):
    text = (pruefer.ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
    assert 'kalter-stern/actions/workflows/ks-tests-pc.yml' not in text
    assert text.count('https://github.com/Hans-Henschel/ks-bau/actions/workflows/ks-bau-pruefung.yml') == 3
    assert 'ks-mutation-trend.yml' in text


@pytest.mark.parametrize('status', ['online', 'veraltet', 'fehlt', 'unlesbar'])
def test_w12_e4_herz_konsument_liest_wort_und_original(pruefer, tmp_path, monkeypatch, status):
    """Plan E4/Beispiel5: Wörter statt Rohtext, Original im Tooltip.

    Nächster: Seiten-Test test_ro_herz_dauerprozess_anzeige_und_ausfall
    liest nicht den echten Prüferpfad herz_dom. Fängt dessen veraltete
    Rohtext-Erwartung; nicht Live-Herzschlag oder Empfangs-Zustellung.
    """
    from playwright.sync_api import sync_playwright
    import cockpit_erzeuger as ce
    from test_cockpit_seite import glance_starten, herz_daten
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    # H8 / Lauf27: CI ohne Browser prueft weiter die reinen Sollrechnungen;
    # dieser Konsumenten-Vertrag braucht echtes Glance und Browser.
    if not (browser and os.environ.get('KS_COCKPIT_GLANCE_EXE')):
        pytest.skip('bewusst: Herz-Konsument braucht KS_COCKPIT_BROWSER und KS_COCKPIT_GLANCE_EXE')
    with glance_starten(tmp_path / 'herz-konsument', True) as (url, ziel):
        probe = pruefer.Probe.__new__(pruefer.Probe)
        probe.ziel, probe.ce = ziel, ce
        # Nur die feste Portgrenze von laden umlenken; herz_dom bleibt echt.
        monkeypatch.setattr(probe, 'laden', lambda page: page.goto(url + '/uebersicht', wait_until='networkidle'))
        h = json.loads((ziel / 'assets/daten/herzschlag.json').read_text(encoding='utf-8'))
        h['daten'] = herz_daten(dauer__status=status)
        with sync_playwright() as pw:
            with pw.chromium.launch(executable_path=browser, headless=True) as br:
                page = br.new_page()
                d = probe.herz_dom(page, h)
                # E4: JS ergänzt kennzahlen/k; auch danach keine schmalen
                # Zahlkästchen für Protokoll- und Empfangstext (echter Konsument).
                page.eval_on_selector('#g3', 'n=>n.open=true')
                layout = page.locator('#p-ro_herz .herz-fakten').evaluate('''n=>({
                    display:getComputedStyle(n).display, richtung:getComputedStyle(n).flexDirection,
                    begrenzt:[...n.children].some(c=>getComputedStyle(c).maxWidth!=='none')})''')
                assert layout == {'display': 'flex', 'richtung': 'column', 'begrenzt': False}
        assert d['dauer_original'] == 'Original: ' + status
        assert 'Dauerprozess: ' + ('läuft' if status == 'online' else status) in d['text']
        assert d['ausfall'] == str(status != 'online').lower()


@pytest.mark.parametrize('exit_code', ['-1', 'None'])
def test_w12_pruefer_routine_exit_negativ_oder_none(pruefer, exit_code):
    """Lauf 5(c): Prüfer und Template kürzen auch negative/fehlende Exits.

    Nächster Test: Seiten-Test test_w12_routine_status_negativer_oder_fehlender_exit
    prüft das Rendering, nicht die unabhängige Sollrechnung des Prüfers.
    """
    assert pruefer.w12_wort_soll(
        'runner · letzter Lauf 2026-12-18 · fehler · Exit ' + exit_code
    ) == '● Fehler · Exit ' + exit_code


@pytest.mark.parametrize('ident', ['ht_tafel', 'ro_alle'])
def test_w12_pruefer_spaltenfolge_bereich2_3_echter_dom(pruefer, tmp_path, ident):
    """Lauf 5(b), Cross-Cut: Prüfer darf die neue Rangfolge nicht verwerfen.

    Nächster Test test_w8_startseite_zeilen_gleich_top5_der_quelle nutzt ro_tab,
    nicht die eigens gerenderten Tafel-/Alle-Routinen-Zweige.
    """
    from bs4 import BeautifulSoup
    from test_cockpit_seite import glance_starten, http, config_lesen, teile
    with glance_starten(tmp_path / 'glance', True) as (url, ziel):
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        dom = BeautifulSoup(http(url + '/api/pages/uebersicht/content/'), 'html.parser')
        widget = next(w for w in teile(config_lesen()) if w['options']['teil'] == ident)
        erwartet, _ = pruefer.w8_zeilen_soll(widget, huellen)
        zeilen = [[c.get_text(' ', strip=True) for c in r.select('td')]
                  for r in dom.select('#p-' + ident + ' table tbody tr')]
        assert zeilen == erwartet[:len(zeilen)], ident


@pytest.mark.parametrize('kompakt', [False, True], ids=['template', 'browser'])
def test_w12_konsument_bereiche2_bis11_template_und_browser(pruefer, tmp_path, kompakt):
    """W12 Lauf14: Quell-Soll folgt den gebauten Tabellen, nicht umgekehrt.

    Rückverfolgung: Plan E3 | „Spaltenreihenfolge“; Lauf14(a) |
    „Prüfe dabei alle Bereiche 2 bis 11 auf weitere solche Abweichungen“.
    Nächster Test: test_w8_startseite_zeilen_gleich_top5_der_quelle prüft
    alle Kacheln, mutiert aber nur ro_tab. Hier werden die fünf betroffenen
    Tabellen in beiden echten Konsumentenphasen auf Zellverlust geprüft.
    Fängt falsche Spaltenfolge, falschen Zelltext und Zeilenverlust;
    fängt nicht Live-Quellformen, Lesbarkeit oder die Erreichbarkeit von Links.
    """
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten, http
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Konsumentenpfad braucht KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'konsument', True) as (url, ziel):
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        # W14 E13 Runde 2 c: die Startseiten-Kachel gl_tab zeigt das Rohwort, nur das Detail-Soll übersetzt.
        graph = huellen['graph']
        graph['daten']['laeufe'][0]['stand'] = 'ohne_ende_ungeprueft'
        (ziel / 'assets/daten/graph.json').write_text(json.dumps(graph), encoding='utf-8')
        assert pruefer.e7_zeilen_soll('gl_tab', graph['daten'])[0][2] == 'ohne Ende, ungeprüft'
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            with pw.chromium.launch(executable_path=browser, headless=True) as br:
                page = br.new_page()
                if kompakt:
                    page.goto(url + '/uebersicht')
                    page.wait_for_selector('.ber .ks-kompakt')
                else:
                    page.set_content(http(url + '/api/pages/uebersicht/content/'))
                befunde = probe.startseite_top5(page, huellen)
                assert befunde and all(b['ok'] for b in befunde.values()), {
                    k: b for k, b in befunde.items() if not b['ok']}
                for ident in ('sy_top5', 'sy_kenn', 'sy_dienste', 'ti_zuletzt', 'vg_ideen'):
                    kachel = page.locator('#p-' + ident)
                    original = kachel.inner_html()
                    for mutation in (
                        "n=>n.querySelector('tbody td').textContent='Fremder Wert'",
                        "n=>n.querySelector('tbody tr').remove()",
                    ):
                        kachel.evaluate(mutation)
                        assert not probe.startseite_top5(page, huellen)[ident]['ok'], (ident, mutation)
                        kachel.evaluate('(n,html)=>n.innerHTML=html', original)
                    assert probe.startseite_top5(page, huellen)[ident]['ok'], ident


@pytest.mark.parametrize('kompakt', [False, True], ids=['template', 'browser'])
def test_w12_pruefer_ticket_marken_uebersetzt_echter_dom(pruefer, tmp_path, kompakt):
    """Lauf15(c): „Soll über dieselbe Wort-Tabelle wie `w12_wort_soll()`“.

    Naechster Test konsument_bereiche2_bis11 verwendet unveraenderte Marken.
    Faengt falsch-positive Meldung bei laeuft und Verlust einer echten Marke;
    faengt nicht Live-Tickets oder unbekannte zukuenftige Uebersetzungen.
    """
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten, http, warte_auf, ce
    from bs4 import BeautifulSoup
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Ticket-Marken-Konsumentenpfad braucht KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'marken', True) as (url, ziel):
        pfad = ziel / 'assets/daten/tickets.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        h['daten']['zuletzt'][0]['marken'] = ['laeuft', 'notwendigkeit:muss', 'fehler']
        h['erzeugt_um'] = '2026-12-19T12:00:00+00:00'
        ce.json_schreiben(pfad, h)
        def bereit():
            v = http(url + '/api/pages/uebersicht/content/')
            panel = BeautifulSoup(v, 'html.parser').select_one('#p-ti_zuletzt')
            return v if panel['data-erzeugt'] == h['erzeugt_um'] else None
        content = warte_auf(bereit, 'Ticket-Fixture nicht uebernommen')
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            with pw.chromium.launch(executable_path=browser, headless=True) as br:
                page = br.new_page()
                if kompakt:
                    page.goto(url + '/uebersicht')
                    page.wait_for_selector('#p-ti_zuletzt.ks-kompakt', state='attached')
                    page.locator('#g10').evaluate('n=>n.open=true')
                else:
                    page.set_content(content)
                befund = probe.startseite_top5(page, huellen)['ti_zuletzt']
                assert befund['ok'], befund
                pill = page.locator('#p-ti_zuletzt .pill').filter(has_text='läuft').first
                assert pill.get_attribute('title') == 'Original: laeuft'
                pill.evaluate("n=>n.textContent='falsch'")
                assert not probe.startseite_top5(page, huellen)['ti_zuletzt']['ok']


def test_t_mh_p1_detailvertrag_zaehlt_hinweise_und_gegenmodelle(pruefer):
    """T-MH-P1: 11.12(a): fehlende/umgeordnete Hinweis-Detailzeilen.

    Faengt nicht Browserdarstellung oder echte Ablage; diese misst P-Hinweise.
    Naechster Test: T-MH-S2 rendert Glance, prueft nicht den Pruefer-Sollvertrag.
    """
    widget = {'options': {'teil': 'mo_hinweis'}, 'url': '/modell_hinweise.json'}
    # §11.13.6/V7: dieselben Fachwerte im neuen Paar-Detailvertrag, keine Kürzung.
    satz = 'Audit-Prüfung: b wurde öfter bestätigt als a (75 % gegen 30 % bestätigte Funde).'
    # E10: derselbe Paarvertrag plus bisher ungezählte Modellbalken; kein Ersatz der Paarprüfung.
    h = {'modell_hinweise': {'daten': {'gruppen': [{'modelle': [
        {'modell': 'vendor/a', 'prozent': 30, 'k': 12, 'n': 40, 'von': .18, 'bis': .45},
        {'modell': 'vendor/b', 'prozent': 75, 'k': 30, 'n': 40, 'von': .60, 'bis': .86}]}], 'paare': [
        {'satz': satz, 'schwaecher': {'treffer': '30 % [18–45] n=40'},
         'staerker': {'treffer': '75 % [60–86] n=40'}}]}}}
    rows, _ = pruefer.w8_zeilen_soll(widget, h, alle=True)
    assert rows == [['vendor/a', '30 % · 12/40 · [18–45]'],
                    ['vendor/b', '75 % · 30/40 · [60–86]'],
                    [satz + ' schwächer: 30 % [18–45] n=40 · stärker: 75 % [60–86] n=40']]


@pytest.fixture
def p_hinweise_messung(pruefer, tmp_path, monkeypatch):
    """Echter hinweise()-Ablauf; nur Datei-/Sammler-/DOM-/Netz-Grenzen ersetzt.

    Betroffen: Probe.hinweise -> (a)/(l), Rohzellen -> Paar-Namen/Achse.
    Quelle und Kachel nur Konsumenten-Vertrag; neue Schreib-/Netzwege: leer.
    """
    import ablage_zustand
    import modell_hinweise as mh

    def messen(extras=(), legende=None):
        def zelle(modell, k, n, art='code'):
            return {'modell': modell, 'rolle': 'pruefer-audit', 'engine_rolle': 'audit',
                    'aufgabenart': art, 'k': k, 'n': n, 'von': 0, 'bis': 1}

        # K3: drei Pfadteile machen die Kürzung in der unabhängigen Rechnung messbar.
        stark = zelle('anbieter1/vendor/deepseek-x', 30, 40)
        schwach = zelle('anbieter2/model-y', 24, 40)
        zellen = [stark, schwach] + [zelle(*z) for z in extras]
        e = {'lauf_um': '2026-12-15T00:00:00+00:00', 'stand': '2026-12-15',
             'von': '2026-12-01', 'bis': '2026-12-15', 'min_faelle': 30, 'zellen': zellen,
             'hinweise': [dict(stark, art='heraus', gegen=[{
                 'modell': schwach['modell'], 'quote': 0.6, 'n': 40, 'von': 0, 'bis': 1}])]}
        echte_datei = tmp_path / 'echt.json'
        echte_datei.write_text(json.dumps({'eintraege': e}), encoding='utf-8')
        monkeypatch.setattr(ablage_zustand, 'pfad', lambda _: str(echte_datei))
        probe = pruefer.Probe.__new__(pruefer.Probe)
        probe.ziel = tmp_path / 'probe'
        original = probe.ziel / 'assets/daten/modell_hinweise.json'
        original.parent.mkdir(parents=True, exist_ok=True)
        probe.env = {}
        messungen = {}
        probe.laden = lambda *a: None
        probe.offen = lambda *a: None
        probe.speichern = lambda k, name, daten: messungen.update(daten)
        probe.ce = SimpleNamespace(atomar=lambda p, s: p.write_text(s, encoding='utf-8'))
        paar = {'staerker': stark, 'schwaecher': schwach,
                'rolle': stark['rolle'], 'aufgabenart': 'code'}

        def sammeln(argv, k, name):
            original.write_text(json.dumps({'zustand': 'ok', 'erzeugt_um': e['lauf_um'],
                'dauer_s': 0.001, 'daten': {'anzahl': 1, 'anzahl_paare': 1, 'paare': [paar]}}),
                encoding='utf-8')

        probe.aufruf = sammeln
        # Erwartete Darstellung bewusst nicht aus cockpit_quellen importiert.
        kollidiert = any(z['modell'].endswith('/deepseek-x') and
                         z['modell'] != stark['modell'] for z in zellen)
        # K3: bei Endteil-Kollision reicht Anbieter/Modell; Mittelteile entfallen.
        sn = 'anbieter1/deepseek-x' if kollidiert else 'deepseek-x'
        if any(z['modell'] == 'anbieter1/andere/deepseek-x' for z in zellen):
            sn = stark['modell']
        wort = 'Audit-Prüfung' + (' (code)' if any(z['aufgabenart'] != 'code' for z in zellen) else '')
        zeilen = [{'kopf': (f'{wort}: {sn} wurde öfter bestätigt als model-y '
                           '(75 % gegen 60 % bestätigte Funde).'),
                   'fach': 'schwächer: 60 % [0–100] n=40 · stärker: 75 % [0–100] n=40'}]
        gezeigt = sorted([z for z in zellen if z['n'] >= 30],
                         key=lambda z: (z['rolle'], z['aufgabenart'], -z['k']/z['n'], z['modell']))
        # K2: Zählzeile separat; die Nachrechnung verbindet ihre Texte kanonisch.
        kompakt = {'hoehe': 200, 'zeilen': [{
            'zahl': f"{z['k']/z['n']*100:.0f} % · {z['k']}/{z['n']}", 'tipp': z['modell'],
            'farbe': 'mh-st' if z == stark else 'mh-sc' if z == schwach else 'mh-gr'} for z in gezeigt],
            'kennzahlen': ['1', str(len({z['aufgabenart'] for z in gezeigt})),
                          '60–98 %' if any(z['k'] == 39 for z in gezeigt) else '60–75 %'],
            'legende': legende if legende is not None else (
                'nur stärker · nur schwächer · je nach Paar · kein deutlicher Unterschied · '
                f'Balken: 50 % bis 100 % bestätigt · {len(zellen)-len(gezeigt)} weitere Modelle '
                'mit unter 30 Fällen → Detail-Seite')}
        vorbehalt = ('Fassungen und Aufgaben nicht herausgerechnet. Auswahl-Verzerrung: '
                     'nur beanstandete Fälle, verschiedene Aufgaben; Vorschlag zum Hinsehen, kein Urteil.')

        def dom(page, huelle):
            datei = probe.ziel / 'hinweise-ablage' / mh.DATEI
            fehlt = not datei.exists()
            stunden = 47 if huelle.get('alter') == 47 else 49
            return {'zeilen': zeilen, 'lauf': e['lauf_um'], 'anzahl': '1', 'kompakt': kompakt,
                'text': f'Fenster {e["von"]} bis {e["bis"]} {vorbehalt} '
                     + ('Quelle ausgefallen: exit modell_hinweise.json fehlt' if fehlt else ''),
                'rot': fehlt, 'alter': f'vor {stunden} h 0 min', 'warn': stunden == 49, 'links': []}

        probe.hinweise_dom = dom
        locator = SimpleNamespace(count=lambda: 12, evaluate_all=lambda _: {})
        page = SimpleNamespace(locator=lambda selector: SimpleNamespace(count=lambda: 60)
                               if selector == '.teil' else locator,
                               wait_for_function=lambda *a, **kw: None)
        probe.hinweise(page)
        return messungen

    return messen


def test_p_hinweise_kurzname_aus_zellen(p_hinweise_messung):
    """Fängt falsche Namens-/Aufgabenart-Grundmenge; fängt nicht Browserfehler.

    Nächster: test_t_mh_p1_detailvertrag_zaehlt_hinweise_und_gegenmodelle
    prüft w8_zeilen_soll, nicht die Nachrechnung in Probe.hinweise.
    """
    for extras in [(('anbieter3/deepseek-x', 0, 12),),
                   (('anbieter3/deepseek-x', 39, 40, 'papier'),),
                   (('anbieter1/andere/deepseek-x', 0, 12),)]:
        # K3: zusätzlich Kollision von Anbieter/Endteil -> voller Name.
        messung = p_hinweise_messung(extras)
        assert messung['a']['ok'], messung['a']
        assert messung['l']['ok'], messung['l']


def test_p_hinweise_legende_achse_verglichen(p_hinweise_messung):
    """Fängt falsche Achse/Legende; fängt nicht Balkenfarben (T-MH-S12).

    Nächster: test_T_MH_29_a3 prüft die Quell-Achse, nicht P-Hinweise.
    Exakt 60 % muss A=50 ergeben; eine Zelle 0/12 gehört nicht zur Achse.
    """
    extras = (('anbieter3/klein', 0, 12),)
    assert p_hinweise_messung(extras)['a']['ok']
    richtig = ('nur stärker · nur schwächer · je nach Paar · kein deutlicher Unterschied · '
               'Balken: 50 % bis 100 % bestätigt · 1 weitere Modelle '
               'mit unter 30 Fällen → Detail-Seite')
    for legende in ['', richtig.replace('50 %', '60 %'), richtig.replace('50 %', '0 %'),
                    richtig.replace('kein deutlicher Unterschied', 'gut'),
                    richtig.replace('1 weitere', '0 weitere')]:
        messung = p_hinweise_messung(extras, legende)
        assert not messung['a']['ok'], messung['a']
        assert 'Legende' in messung['a']['grund'], messung['a']


def test_t_mh_p2_pid_bereitschaft_erfordert_vollstaendigen_inhalt(pruefer, tmp_path):
    """T-MH-P2: E21 P-Routinen(d6), eigener PID-Publikationswettlauf.

    Faengt fehlende/leere/teilgeschriebene PID; nicht Prozessende (Bestandstest).
    Naechster Test: test_p_routinen_haenger_echter_kindprozess_mit_enkel;
    dieser erzwingt kein leeres Zeitfenster zwischen Anlegen und Schreiben.
    """
    datei = tmp_path / 'enkel.pid'
    assert pruefer.pid_bereit(datei) is None
    for text in ('', '12', '12x\n', '\n', '0\n', '-1\n'):
        datei.write_text(text, encoding='ascii')
        assert pruefer.pid_bereit(datei) is None
    datei.write_text('123\n', encoding='ascii')
    assert pruefer.pid_bereit(datei) == 123


def test_ampel_fall_ist_nie_gruen_und_minuten_driften_nicht(pruefer, monkeypatch):
    monkeypatch.setattr(pruefer, 'routine_namen', lambda: {'aufraeumen', 'suche', 'foo'})
    text = 'HANDLUNGSBEDARF\naufraeumen · kennung: A · seit gestern\nFall bearbeitet? Schließen mit `python scripts/worker_tafel.py fall-erledigt ROUTINE\nAUSGEBLIEBEN\nsuche · letzter Lauf gestern · fällig heute\naufraeumen · letzter Lauf gestern · bericht · Exit 0\nRest-Risiko: Ende'
    a = pruefer.ampel_text(text)
    assert a == {'ampel':'gelb','listen':{'handlungsbedarf':['aufraeumen · kennung: A · seit gestern'],
        'ausgeblieben':['suche · letzter Lauf gestern · fällig heute'],'verspaetet_offen':[],'laeuft':[]}}
    assert pruefer.ampel_text('HANDLUNGSBEDARF\nfoo · FEHLER · defekt')['ampel'] == 'rot'
    assert pruefer.ampel_text('HANDLUNGSBEDARF\nfoo · gestartet, kein Ergebnis · seit 10 min ohne Ablage-Zeile') == pruefer.ampel_text('HANDLUNGSBEDARF\nfoo · gestartet, kein Ergebnis · seit 11 min ohne Ablage-Zeile')
    assert pruefer.ampel_text('Kein Handlungsbedarf, nichts ausgeblieben.\nLÄUFT\nfoo · läuft · Start jetzt')['ampel'] == 'gruen'


def test_fensterzahl_folgt_daten_ohne_145er_limit(pruefer):
    h = {}
    for q,k in pruefer.LISTEN:
        h.setdefault(q,{'daten':{}})['daten'][k] = list(range(30))
    # W13 E5e: 6 Kacheln * 5 + 11 Hinweisfenster (8 Bestand + 3 rk_*).
    # W13 E6: die acht Fenster in Bereich 7 sind Seiten; 30 + 3 Hinweisfenster (lf0, lf1, lf3).
    # Quarantaene teilt weiter eine Grenze; mehr Quellzeilen erhoehen sie nicht.
    assert pruefer.fenster_erwartet(h) == 33
    h['tickets']['daten']['zuletzt'].append({})
    assert pruefer.fenster_erwartet(h) == 33
    h['tickets']['daten']['zuletzt'] = [{}, {}]
    assert pruefer.fenster_erwartet(h) == 30
    h['tests_quarantaene']['daten']['datei_zeilen'] = [{}]
    h['tests_quarantaene']['daten']['test_zeilen'] = [{}]
    assert pruefer.fenster_erwartet(h) == 27
    del h['tickets']['daten']['zuletzt']
    with pytest.raises(KeyError):
        pruefer.fenster_erwartet(h)
    h['tickets']['daten'] = None
    with pytest.raises(ValueError, match='nicht auswertbar: tickets'):
        pruefer.fenster_erwartet(h)


def test_w8_startseite_zeilen_gleich_top5_der_quelle(pruefer, tmp_path):
    """K2: gleich viele Fenster sind kein Inhalts-/Reihenfolgen-Beleg."""
    h = {'warte': {'daten': {'eintraege': [
        {'nr': i, 'titel': f'Ticket {i}', 'alter_tage': i} for i in range(8)]}}}
    widget = {'url': '/warte.json', 'options': {'teil': 'w_tab', 'art': 'tabelle',
        'reihe': 'daten.eintraege', 'felder': [{'pfad': 'nr'}, {'pfad': 'titel'}]}}
    soll = [['#7', 'Ticket 7'], ['#6', 'Ticket 6'], ['#5', 'Ticket 5'],
            ['#4', 'Ticket 4'], ['#3', 'Ticket 3']]
    assert pruefer.w8_zeilen_soll(widget, h) == (soll, 3)
    assert pruefer.w8_zeilen_gleich(widget, h, soll, 3)
    for falsch in [soll[::-1], soll[:-1], [['#99', 'veraltet']] + soll[1:]]:
        assert not pruefer.w8_zeilen_gleich(widget, h, falsch, 3)
    assert not pruefer.w8_zeilen_gleich(widget, h, soll, 2)
    # Echter Konsumentenpfad einschließlich YAML, DOM-Projektion und Mutationen;
    # der reine Listenvergleich würde einen nicht verdrahteten Prüfer übersehen.
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten, http, warte_auf
    import cockpit_erzeuger as ce
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'glance', True) as (url, ziel):
        # E22 Router-Entscheid B3 / V7: Bereich 1 hat mit P-LB einen eigenen
        # Vertrag. Den Top5-Konsumenten weiter echt und mit denselben vier
        # Fehlermutationen prüfen, jetzt an ro_tab außerhalb von Bereich 1.
        pfad = ziel / 'assets/daten/routinen.json'
        huelle = json.loads(pfad.read_text(encoding='utf-8'))
        muster = huelle['daten']['routinen'][0]
        # 32 Zeilen / vier Gleichstandsgruppen provozieren Glances instabile
        # sort.Slice-Permutation; innerhalb gleichen Datums gilt Quellrang.
        huelle['daten']['routinen'] = [dict(muster, routine=f'Routine {i}',
            letzter_lauf=f'2026-11-{20 + i % 4:02d}T12:00:00Z') for i in range(32)]
        ce.json_schreiben(pfad, huelle)
        content = warte_auf(lambda: (s if 'Routine 19' in (s := http(url + '/api/pages/uebersicht/content/')) else None), 'Top5-Probe nicht übernommen')
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.set_content(content)
                befunde = probe.startseite_top5(page, huellen)
                assert befunde and all(b['ok'] for b in befunde.values()), {k: b for k, b in befunde.items() if not b['ok']}
                assert not (pruefer.BEREICH1 & befunde.keys())
                assert befunde['ro_tab']['ok']
                for mutation in [
                    "const b=document.querySelector('#p-ro_tab tbody'); b.prepend(b.lastElementChild)",
                    "document.querySelector('#p-ro_tab tbody td').textContent='Fremde Routine'",
                    # W12 E2: Original-Tooltip allein darf falschen Sichttext
                    # nicht verdecken; der Prüfer rechnet aus Quell-JSON.
                    "document.querySelector('#p-ro_tab .ks-wort').textContent='falsch'",
                    "document.querySelector('#p-ro_tab tbody tr').remove()",
                    "document.querySelector('#p-ro_tab .mehr').textContent='weitere 999 · mehr'",
                ]:
                    page.set_content(content)
                    page.evaluate('() => {' + mutation + '}')
                    assert not probe.startseite_top5(page, huellen)['ro_tab']['ok']
                # G1: set_content fuehrt weder Cockpit-JS noch CSS aus. Deshalb
                # zusaetzlich den echten Konsumenten nach der Anzeige-Umformung
                # pruefen; gleich strenger Inhalts-/Reihenfolgenvertrag.
                page.goto(url + '/uebersicht')
                page.wait_for_selector('.ber .ks-kompakt')
                page.evaluate("document.querySelectorAll('.ber').forEach(n=>n.open=true)")
                befunde = probe.startseite_top5(page, huellen)
                assert all(b['ok'] for b in befunde.values()), {k: b for k, b in befunde.items() if not b['ok']}
                assert not (pruefer.BEREICH1 & befunde.keys())
                page.locator('#p-ro_tab tbody td').first.evaluate("n=>n.textContent='Fremde Routine'")
                assert not probe.startseite_top5(page, huellen)['ro_tab']['ok']
            finally:
                br.close()


def test_w8_ideen_soll_prueft_link(pruefer, tmp_path):
    """K10: Linkverlust darf im echten Startseiten-Abgleich nicht grün sein.

    Nächster Bestand test_w8_startseite_zeilen_gleich_top5_der_quelle
    mutiert nur Text/Reihenfolge/Menge; hier bleibt beim Entlinken der Text
    gleich. Fängt fehlende Links, nicht falsche URL-Inhalte.
    """
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'ideen', True) as (url, ziel):
        h = {p.stem: json.loads(p.read_text(encoding='utf-8'))
             for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.goto(url + '/uebersicht')
                page.wait_for_selector('#p-vg_ideen.ks-kompakt', state='attached')
                assert probe.startseite_top5(page, h)['vg_ideen']['ok']
                page.locator('#p-vg_ideen tbody').evaluate('''n=>{
                    n.querySelectorAll('a').forEach(a=>a.replaceWith(...a.childNodes));
                }''')
                assert not probe.startseite_top5(page, h)['vg_ideen']['ok'], 'Ideen ohne Link bleiben grün'
            finally:
                br.close()


def test_w8_ideen_soll_linkziel_und_detaillink(pruefer, tmp_path):
    """K11/K12: falsche nichtleere URL und verlorener Detailweg.

    Nächster Bestand test_w8_ideen_soll_prueft_link entfernt Original-Anker;
    nur hier bleiben beim falschen Ziel alle Texte und Anker vorhanden.
    Fängt nicht die Erreichbarkeit der GitHub-Seite.
    """
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten, http, warte_auf
    import cockpit_erzeuger as ce
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    uebersehen = []
    with glance_starten(tmp_path / 'ideen-ziele', True) as (url, ziel):
        pfad = ziel / 'assets/daten/vergessen.json'
        h = {p.stem: json.loads(p.read_text(encoding='utf-8'))
             for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        muster = h['vergessen']['daten']['ideen'][0]
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                for anzahl in (0, 1, 5, 8):
                    h['vergessen']['daten'].update(
                        ideen=[dict(muster, nr=8800+i, titel=f'K11-{anzahl}-{i}',
                                    url=f'https://github.com/probe/ideen/issues/{8800+i}')
                               for i in range(anzahl)], ideen_offen=anzahl,
                        aelteste_idee_tage=muster['alter_tage'] if anzahl else None)
                    ce.json_schreiben(pfad, h['vergessen'])
                    erwartet = f'{anzahl} Ideen offen' if anzahl else 'keine offenen Ideen'
                    warte_auf(lambda: (s if erwartet in
                              (s := http(url + '/api/pages/uebersicht/content/')) else None),
                              'Ideen-Probe nicht übernommen')
                    page.goto(url + '/uebersicht')
                    page.wait_for_selector('#p-vg_ideen.ks-kompakt', state='attached')
                    assert probe.startseite_top5(page, h)['vg_ideen']['ok'], anzahl
                    kachel = page.locator('#p-vg_ideen')
                    original = kachel.inner_html()
                    mutationen = [
                        ('Detail fehlt', 'n=>n.querySelectorAll(\'a[href="/vg_ideen-detail"]\').forEach(a=>a.remove())'),
                        ('Detail falsch', 'n=>n.querySelectorAll(\'a[href="/vg_ideen-detail"]\').forEach(a=>a.setAttribute("href","/falsch-detail"))'),
                    ]
                    if anzahl:
                        mutationen.append(('Original falsch', '''n=>n.querySelector('tbody td:first-child a').setAttribute('href','https://github.com/probe/falsch/issues/999')'''))
                    for name, mutation in mutationen:
                        kachel.evaluate('(n,html)=>n.innerHTML=html', original)
                        kachel.evaluate(mutation)
                        if probe.startseite_top5(page, h)['vg_ideen']['ok']:
                            uebersehen.append((anzahl, name))
                    kachel.evaluate('(n,html)=>n.innerHTML=html', original)
                    assert probe.startseite_top5(page, h)['vg_ideen']['ok'], anzahl
            finally:
                br.close()
    assert not uebersehen, f'Falsche Ideen-Navigation bleibt grün: {uebersehen}'


def test_w8_detailseiten_vollstaendig_generisch(pruefer, tmp_path):
    """K3: jeder konfigurierte Detail-Konsument, Verlust UND falsche Kennung."""
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'glance', True) as (url, ziel):
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        # W14 E2b: echte Quell-/DOM-Prüfung auch für heute, Einzahl und
        # unbekanntes Alter; vorher enthielt die Fixture nur Mehrzahl-Alter.
        from copy import deepcopy
        import cockpit_erzeuger as ce
        muster = huellen['halte']['daten']['handgriffe'][0]
        zeilen = []
        for i, alter in enumerate((0, 1, None, 'fehlend')):
            r = deepcopy(muster)
            r.update(nr=9300 + i, text=f'Altersprobe {i}', alter_tage=alter)
            if alter == 'fehlend':
                del r['alter_tage']
            zeilen.append(r)
        # Ursprüngliche Mehrzahl-/Feld-Fixture vollständig behalten.
        huellen['halte']['daten']['handgriffe'].extend(zeilen)
        # W14 E3: Rohzeilen-Mutation braucht neue Sammler-Gruppen. Das absichtlich
        # fehlende Alter bleibt im getesteten JSON fehlend, nur die Ableitung normalisiert.
        import cockpit_quellen as cq
        ableitung = dict(huellen['halte']['daten'], handgriffe=[dict(r, alter_tage=r.get('alter_tage'))
            for r in huellen['halte']['daten']['handgriffe']])
        cq.halte_auswahl(ableitung)
        huellen['halte']['daten']['gruppen'] = ableitung['gruppen']
        ce.json_schreiben(ziel / 'assets/daten/halte.json', huellen['halte'])
        # E4 Audit 1024c429018b: bestehender echter Soll/DOM-Vergleich jetzt
        # ausdrücklich mit UTC-Tageswechsel im Winter UND Sommer; gleiche
        # Vollständigkeit, kein fixer aktueller Ortszeit-Versatz im Prüfer.
        for row, iso in zip(huellen['wartende']['daten']['eintraege'],
                            ('2026-12-22T23:30:00Z', '2026-07-01T22:30:00Z'), strict=False):
            row['zuletzt_aktiv'] = iso
        ce.json_schreiben(ziel / 'assets/daten/wartende.json', huellen['wartende'])
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.goto(url + '/uebersicht')
                # E13: die vollständige Handgriff-Prüfung bleibt auf hg_tab.
                for ident in ('hg_tab',):
                    with probe.detailseite(page, ident) as detail:
                        for i, wort in enumerate(('heute', '1 Tag', 'Alter unbekannt', 'Alter unbekannt')):
                            assert detail.locator(
                                f'.dl-eintrag[data-nr="{9300 + i}"] .dl-tage').all_text_contents() == [wort]
                assert hasattr(probe, 'detailseiten_vollstaendig'), 'Generischer Detail-Vertrag fehlt'
                befunde = probe.detailseiten_vollstaendig(page, huellen)
                import yaml
                cfg = yaml.safe_load((pruefer.ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
                assert set(befunde) == {p['slug'] for p in cfg['pages'] if p['slug'].endswith('-detail')}
                assert all(b['ok'] for b in befunde.values()), json.dumps({k: v for k, v in befunde.items() if not v['ok']}, ensure_ascii=False, indent=2)
                # E2d: echten mut_dom-Konsumenten durchspielen; Alter wurde in den Kopf verschoben.
                # Vorher wartete dieser Leser trotz übernommener Daten vergeblich auf Alter in der Kachel.
                probe.ziel, probe.ce = ziel, ce
                probe.laden = lambda p: p.goto(url + '/uebersicht', wait_until='networkidle')
                mut = probe.mut_dom(page, huellen['mutation_trend'])
                assert mut['erzeugt'] and mut['alter']
                assert mut['zustand'] == huellen['mutation_trend']['zustand']
                with probe.detailseite(page, 'te_mut') as detail:
                    assert detail.locator('#p-te_mut .ks-alter').count() == 0
                    assert detail.locator('.detail-kopf .ks-alter').count() == 1
                # Mutationen am echten DOM nach Navigation: nicht am Soll oder an der Quelle.
                original = probe.detailseite
                from contextlib import contextmanager
                for mutation in ('n.remove()', "n.textContent='VERAENDERTE-KENNUNG'"):
                    @contextmanager
                    def manipuliert(start, ident, mutation=mutation):
                        with original(start, ident) as detail:
                            detail.locator('#p-' + ident).evaluate('''(p,mutation)=>{
                              // W14 E10: derselbe Verlust-/Kennungsangriff auch auf Balkenzeilen
                              // und Modellnamen; Datenumfang/Assertion bleiben unverändert streng.
                              const n=p.querySelector('.zb-zeile,.mh-zeile,.dl-eintrag') || p.querySelector('.w8-quellzeilen>li') || p.querySelector('tbody tr:not(.detail-zusatz),li,dl.kv.top5>dt');
                              if(n) { if(mutation==='n.remove()') n.remove(); else n.textContent='VERAENDERTE-KENNUNG'; }
                            }''', mutation)
                            yield detail
                    probe.detailseite = manipuliert
                    falsch = probe.detailseiten_vollstaendig(page, huellen)
                    assert all(not b['ok'] for b in falsch.values()), falsch
            finally:
                br.close()


def test_w8_detailvergleich_zusatz_und_alle_zellen(pruefer, tmp_path):
    """K6: nächster Bestand verändert nur Hauptzeilen, keine Zusatzinhalte.

    Echter Glance -> DOM -> generischer Prüfer; Sortierung nicht geprüft.
    """
    from contextlib import contextmanager
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'glance', True) as (url, ziel):
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        # Eigenen Hinweis in Quelle setzen, damit auch dieser Zusatzvertrag
        # nicht von zufälliger Fixture-Belegung abhängt.
        import cockpit_erzeuger as ce
        huellen['tickets']['daten']['zuletzt'][0]['kommentare_hinweis'] = 'K6: Kommentare eingeschränkt'
        ce.json_schreiben(ziel / 'assets/daten/tickets.json', huellen['tickets'])
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.goto(url + '/uebersicht')
                gut = probe.detailseiten_vollstaendig(page, huellen)
                assert all(b['ok'] for b in gut.values()), gut
                original = probe.detailseite
                # Tickettext, Kommentare, Hinweis, Handgriff-Befehl und jede
                # Mutationszelle nach Datum/Commit/Status müssen wirksam sein.
                # W14 E6: gleiche Verlustangriffe auf Text, Kommentare und Hinweis am neuen Ort.
                faelle = [('ti_zuletzt', '.dl-roh'),
                          ('ti_zuletzt', '.dl-kommentare'),
                          ('ti_zuletzt', '.dl-volltext .nolese'),
                          # W14 E2: Vorgeschichte ist jetzt ein Volltext-Feld, kein Tabellenzusatz.
                          ('hg_tab', '.dl-befehl')]  # E13: eine Handgriffe-Seite.
                # Bestehender Zellverlust-Test deckt auch die übrigen Pflichtfelder beider Listen ab.
                # E13: alle Verlustangriffe bleiben für jede bleibende Seite erhalten.
                faelle += [(ident, feld) for ident in ('hg_tab',)
                           for feld in ('.dl-roh', '.dl-grund', '.dl-feld-ticket', '.dl-tage',
                                        '.dl-status', 'a.dl-original')]
                # W14 E4: derselbe Zellverlust-Vertrag am neuen Volltext-Ort;
                # Quelle und Kennung dürfen nicht durch Suchmetadaten ersetzt werden.
                faelle += [(ident, feld) for ident in ('w_tab', 'wv_tab')  # E13: je Seitenpaar eine Seite.
                           for feld in ('.dl-roh', '.dl-alter', '.dl-volltext section:nth-child(2) p:last-child')]
                # W14 E5: derselbe Zellverlust-Vertrag am neuen Protokoll-/Tafel-Ort,
                # einschließlich Rückholweg und Lesebefehl; keine neue Test-ID.
                # Audit E5: Kurzzeile und Marke sind eigenständige sichtbare Pflichtwerte;
                # ihr Verlust muss auch bei intaktem Volltext rot werden.
                faelle += [(ident, feld) for ident in ('hz_prot', 'ht_tafel')  # E13: Protokoll-Dublette entfällt.
                           for feld in ('.dl-roh', '.dl-tage', '.dl-feld-ticket', '.dl-status', 'a.dl-original',
                                        '.dl-kurz', '.dl-marke')]
                faelle += [(ident, '.dl-volltext section:nth-child(2) p:nth-of-type(2)')
                           for ident in ('hz_prot',)]  # E13: Rückholweg weiter vollständig prüfen.
                faelle += [('ht_tafel', 'code')]
                # W14 E8: dieselben Mutationszellen nach Datum/Commit/Status (Quote + alle acht Volltext-Felder) am neuen Listen-Ort.
                faelle += [('te_mut', '.dl-quote')] + [('te_mut', f'.dl-volltext section:nth-child({i}) p') for i in range(1, 9)]
                fehler = []
                for ident, selector, mutation in [(i, s, m) for i, s in faelle
                                                  for m in ('aendern', 'entfernen')]:
                    @contextmanager
                    def manipuliert(start, kennung):
                        with original(start, kennung) as detail:
                            if kennung == ident:
                                loc = detail.locator('#p-' + ident + ' ' + selector).first
                                assert loc.count(), (ident, selector)
                                if mutation == 'entfernen':
                                    loc.evaluate('n=>n.remove()')
                                else:
                                    loc.evaluate("n=>n.textContent='VERAENDERT-K6'")
                            yield detail
                    probe.detailseite = manipuliert
                    # G2: Baseline prüft alle Seiten; pro Mutation derselbe
                    # Ziel-/Zellvergleich ohne unveränderte Seiten neu zu laden.
                    falsch = probe.detailseiten_vollstaendig(page, huellen, kennungen={ident})
                    if falsch[ident + '-detail']['ok']:
                        fehler.append((ident, selector, mutation))
                assert not fehler, f'Datenverlust bleibt gruen: {fehler}'
            finally:
                br.close()


def test_w8_detailvergleich_zusatz_zuordnung(pruefer, tmp_path):
    """K7: unveränderte Zusatztexte beim falschen Ticket/Handgriff sind rot.

    Nächster Test: test_w8_detailvergleich_zusatz_und_alle_zellen ändert oder
    entfernt Text; nur dieser vertauscht vollständige Zusätze bei gleicher Menge.
    Fängt Zuordnung, nicht Sortierung. V2: eigener Glance-Aufbau ist nötig,
    weil dieser Test gezielt unterscheidbare Quelldatensätze einsetzt.
    """
    from contextlib import contextmanager
    from playwright.sync_api import sync_playwright
    from test_cockpit_seite import glance_starten
    import cockpit_erzeuger as ce
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    with glance_starten(tmp_path / 'glance', True) as (url, ziel):
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        # Zwei absichtlich verschiedene Kennungen und Zusätze; keine zufällige
        # Gleichheit der Fixture darf den Vertauschungsfehler verdecken.
        for quelle, feld in [('tickets', 'zuletzt'), ('halte', 'handgriffe')]:
            muster = huellen[quelle]['daten'][feld][0]
            huellen[quelle]['daten'][feld] = [dict(muster,
                **({'nr': 8700 + i, 'text': f'K7 Tickettext {i}',
                    'kommentare_hinweis': f'K7 Hinweis {i}',
                    'kommentare': [dict(muster['kommentare'][0], text=f'K7 Kommentar {i}')]}
                   if quelle == 'tickets' else
                   {'nr': 8800 + i, 'befehl': f'K7 Befehl {i}'})) for i in range(2)]
            # W14 E3: geänderte Ticket-Nummern müssen auch in den gelieferten
            # Gruppen stehen; die Vertauschungsprüfung darunter bleibt unverändert.
            if quelle == 'halte':
                import cockpit_quellen as cq
                cq.halte_auswahl(huellen[quelle]['daten'])
            ce.json_schreiben(ziel / f'assets/daten/{quelle}.json', huellen[quelle])
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.goto(url + '/uebersicht')
                gut = probe.detailseiten_vollstaendig(page, huellen)
                assert all(b['ok'] for b in gut.values()), gut
                original = probe.detailseite
                uebersehen = []
                # W14 E2: beide Handgriff-Seiten teilen den Zuordnungsvertrag.
                # E13: Zuordnungsangriff bleibt für Tickets und Handgriffe.
                for ident in ('ti_zuletzt', 'hg_tab'):
                    @contextmanager
                    def manipuliert(start, kennung):
                        with original(start, kennung) as detail:
                            if kennung == ident:
                                detail.locator('#p-' + ident).evaluate('''p=>{
                                  // W14 E2: vollständige Vorgeschichte zwischen den Einträgen
                                  // vertauschen, die Ticket-Kennung bleibt am ursprünglichen Eintrag.
                                  // E6: vollständiger Ticket-Volltext samt Kommentaren; Kennung bleibt in summary.
                                  const z=[...p.querySelectorAll('.dl-befehl, .dl-e6 .dl-volltext')];
                                  if(z.length!==2 || z[0].textContent===z[1].textContent)
                                    throw new Error('K7 braucht zwei verschiedene Zusätze');
                                  const a=z[0].innerHTML;
                                  z[0].innerHTML=z[1].innerHTML;
                                  z[1].innerHTML=a;
                                }''')
                            yield detail
                    probe.detailseite = manipuliert
                    # G2: vollständige Baseline oben, danach das mutierte Ziel.
                    falsch = probe.detailseiten_vollstaendig(page, huellen, kennungen={ident})
                    if falsch[ident + '-detail']['ok']:
                        uebersehen.append(ident)
                assert not uebersehen, f'Vertauschte Zusatzzuordnung bleibt gruen: {uebersehen}'
            finally:
                br.close()


def test_bauch_nicht_hart_rot_aber_nicht_komplett(pruefer):
    assert pruefer.wertung(True,[]) == {'status':'bestanden','komplett':True,'messbefunde':[]}
    assert pruefer.wertung(True,['6 s']) == {'status':'bestanden','komplett':False,'messbefunde':['6 s']}
    assert pruefer.wertung(False,[])['status'] == 'verfehlt'


@pytest.mark.parametrize('hart,status', [(True, 'unvollständig'), (False, 'verfehlt')])
def test_wertung_offene_routinen_pflichtprobe_nie_bestanden(pruefer, hart, status):
    befunde = ['Offen: P-Routinen (d6): Hänger-Probe fehlt']
    assert pruefer.wertung(hart, befunde) == dict(
        status=status, komplett=False, messbefunde=befunde)


def test_dom_whitespace_ist_keine_fachabweichung(pruefer):
    assert pruefer.dom_text('foo · seit 12 min ohne Ablage-Zeile\nText') == 'foo · seit N min ohne Ablage-Zeile Text'
    assert set(pruefer.PRUEFPLAN) == set(pruefer.KENNUNGEN)


def test_rate_eimer_getrennt_und_reset_laut(pruefer):
    a = {k:{'used':10,'reset':1000} for k in ('core','graphql','search')}
    b = {k:{'used':v,'reset':1000} for k,v in (('core',11),('graphql',144),('search',10))}
    assert pruefer.rate_delta(a,b) == {'core':1,'graphql':134,'search':0}
    b['core']['reset'] = 2000
    with pytest.raises(ValueError,match='zurückgesetzt'):
        pruefer.rate_delta(a,b)


@pytest.mark.parametrize('quelle', ['wartende', 'tickets', 'wiedervorlagen', 'halte', 'tests_ci', 'vergessen', 'herzschlag', 'mutation_trend'])
@pytest.mark.parametrize('art', ['ausgefallen', 'fehlt', 'schreibfehler'])
def test_gh_last_unvollstaendige_quelle_ist_nicht_auswertbar(pruefer, monkeypatch, quelle, art):
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ergebnisse = {}
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    h = {q: {'zustand': 'ok'} for q in pruefer.Probe.gh_quellen()}
    index = {}
    if art == 'fehlt':
        del h[quelle]
    elif art == 'schreibfehler':
        index['schreibfehler'] = {quelle: {'art': 'exit'}}
    else:
        h[quelle]['zustand'] = 'ausgefallen'
    # Echte Urteilsfunktion; nur Dateiausgabe an der Systemgrenze ersetzt.
    p.gh_last([], h, index)
    r = p.ergebnisse['P-gh-Last']
    assert r['status'] == 'nicht auswertbar' and not r['komplett']
    assert quelle in r['grund']


@pytest.mark.parametrize('search,graphql,status,komplett', [(0, 1, 'bestanden', True),
    (1, 1, 'verfehlt', False), (0, 126, 'bestanden', False)])
def test_gh_last_vollstaendige_quellen_werten_eimer(pruefer, monkeypatch, search, graphql, status, komplett):
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ergebnisse = {}
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    h = {q: {'zustand': 'ok'} for q in pruefer.Probe.gh_quellen()}
    a = {k: {'used': 0, 'reset': 1000} for k in ('core', 'graphql', 'search')}
    b = {k: {'used': v, 'reset': 1000} for k, v in [('core', 1), ('graphql', graphql), ('search', search)]}
    p.gh_last([(950, a), (960, b)], h, {})
    r = p.ergebnisse['P-gh-Last']
    assert (r['status'], r['komplett']) == (status, komplett)


def test_unbenutzter_search_reset_wandert_nur_vor_altem_reset(pruefer):
    a = {k:{'used':0,'reset':1000} for k in ('core','graphql','search')}
    b = {k:dict(v) for k,v in a.items()}
    b['search']['reset'] = 1030
    assert pruefer.rate_delta(a,b,970)['search'] == 0
    assert pruefer.rate_delta(a,b,1001)['search'] == 0


def test_keine_daten_hat_kein_alter_auch_bei_json_null(pruefer):
    assert pruefer.ohne_alter([{'keine':True,'alter':None,'alter_anzahl':0}])
    assert not pruefer.ohne_alter([{'keine':True,'alter':'','alter_anzahl':1}])
    assert not pruefer.ohne_alter([])
    assert pruefer.minuten('vor 1 h 5 min') == 65
    with pytest.raises(ValueError):
        pruefer.minuten('vor unbekannt')


def test_ausfall_isolation_ignoriert_nur_abgeleitete_zeitwerte(pruefer):
    a = {'ideen_offen': 1, 'aelteste_idee_tage': 9,
         'ideen': [{'nr': 7, 'titel': 'Idee', 'alter_tage': 9, 'angelegt': 'gleich'}],
         'faellige_wiedervorlagen': 2, 'hinweise': []}
    b = json.loads(json.dumps(a))
    b.update(aelteste_idee_tage=10, faellige_wiedervorlagen=None, hinweise=['Ausfall'])
    b['ideen'][0]['alter_tage'] = 10
    assert pruefer.unabhaengige_werte(a) == pruefer.unabhaengige_werte(b)
    for feld in ('nr', 'titel', 'angelegt'):
        falsch = json.loads(json.dumps(b))
        falsch['ideen'][0][feld] = 'anders'
        assert pruefer.unabhaengige_werte(a) != pruefer.unabhaengige_werte(falsch)
    b['ideen_offen'] = 2
    assert pruefer.unabhaengige_werte(a) != pruefer.unabhaengige_werte(b)


def test_z5_dateiarten_und_fundstellen(pruefer,tmp_path):
    d = tmp_path/'tools/cockpit'; d.mkdir(parents=True)
    s = tmp_path/'scripts'; s.mkdir()
    (d/'pruefen.py').write_text("fetch('Messmuster')",encoding='utf-8')
    (s/'cockpit_erzeuger.py').write_text('# POST Kommentar',encoding='utf-8')
    (s/'cockpit_quellen.py').write_text('fetch_name = 1',encoding='utf-8')
    (s/'cockpit_leitstand.py').write_text('',encoding='utf-8')
    (s/'cockpit_review_bot.py').write_text('',encoding='utf-8')
    assert pruefer.z5_funde(tmp_path) == {'browser_konfiguration':[],'python':[],
        'schaltflaechen': [], 'schaltflaechen_mit_wirkung': []}
    (d/'cockpit.js').write_text("fetch('/write')",encoding='utf-8')
    (s/'cockpit_quellen.py').write_text("args = ['gh', 'issue', 'close']",encoding='utf-8')
    f = pruefer.z5_funde(tmp_path)
    assert len(f['browser_konfiguration']) == len(f['python']) == 1
    assert ':1:' in f['python'][0]


def test_probe_verweigert_fremde_ablage(pruefer,monkeypatch,tmp_path):
    monkeypatch.setenv('KS_ABLAGE_ORDNER',str(tmp_path))
    with pytest.raises(ValueError):
        pruefer.Probe(pruefer.ROOT/'_runtime/w3/probe/test',pruefer.ROOT/'_runtime/w3/belege/e15')
    monkeypatch.delenv('KS_ABLAGE_ORDNER')
    with pytest.raises(ValueError,match='V9'):
        pruefer.Probe(tmp_path,pruefer.ROOT/'_runtime/w3/belege/e15')


def test_v13_stabiler_fehlschlag_wird_nicht_ueberschrieben(pruefer, monkeypatch):
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ergebnisse = {'P-Ampel': {}, 'P-Test': {}}
    p.cq = SimpleNamespace(halte_parse=lambda _: {'handgriffe': [], 'protokolle': []})
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    zahlen = ['falsch']
    page = SimpleNamespace(locator=lambda _: SimpleNamespace(all_text_contents=lambda: zahlen))
    a = {'halte': '', 'halte_tickets': '[]', 'wartende': '[]', 'wiedervorlagen': json.dumps({'eintraege': []}),
         'routinen': '', 'tests_ci': '[]', 'quarantaene': ''}
    p.vergleich(page, a, a, {})
    assert p.ergebnisse['P-Z2']['status'] == 'verfehlt'
    zahlen[:] = ['0'] * 4
    p.vergleich(page, a, a, {})
    assert p.ergebnisse['P-Z2']['status'] == 'verfehlt'


@pytest.mark.parametrize('platzhalter', [False, True])
def test_treue_zaehlt_keine_platzhalter(pruefer, monkeypatch, platzhalter):
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ergebnisse = {}
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    # W13 E5e: echte Vorlage hat drei neue rk_*-Kacheln, keine 57er-Fixture mehr.
    teile = [{'id': w['options']['teil'], 'bereich': str(w['options']['bereich']),
              'fehlt': platzhalter and i == 0} for i, w in enumerate(pruefer._TEILE)]
    page = SimpleNamespace(locator=lambda sel: SimpleNamespace(
        evaluate_all=lambda _: teile, count=lambda: 12))
    p.treue(page)
    assert p.ergebnisse['P-Treue']['status'] == ('verfehlt' if platzhalter else 'bestanden')


def test_quarantaene_alle_felder_und_anzahl_statt_nur_pfad(pruefer):
    quar = {'datei_zeilen': [{'pfad': 'a.py', 'grund': 'kaputt', 'wieder_rein_wenn': 'repariert'}],
            'test_zeilen': [{'pfad': 'b.py', 'test': 'test_x', 'grund': 'Fehler',
                'wieder_rein_wenn': 'OK', 'zustaendig': 'Set', 'bis': '2026-12-01'}]}
    rows = quar['datei_zeilen'] + quar['test_zeilen']
    assert pruefer.quar_dom_gleich(quar, rows)
    for i, row in enumerate(rows):
        for key in row:
            falsch = [dict(r) for r in rows]
            falsch[i][key] = 'anderer Wert'
            assert not pruefer.quar_dom_gleich(quar, falsch), key
    assert not pruefer.quar_dom_gleich(quar, rows + rows[:1])
    assert not pruefer.quar_dom_gleich(quar, rows[:1])


def test_reload_immer_nie_und_verzoegertes_eintreten(pruefer):
    starts = dict.fromkeys(('a', 'c1', 'c2'), 1000000)
    mess = {'navigationen': {'c1': [1330.1], 'c2': [1300.1]},
            'c1_close_epoch': 1330, 'c1_vor_close_origin': 1000000,
            'a': {'seit_load_s': 301}, 'c2': {'seit_load_s': 301},
            'c1': {'epoch': 1331}}
    assert pruefer.reload_hart(starts, mess, True)
    mess['navigationen']['c2'] = [1180.1]  # immer reload bei Esc, asynchron
    assert not pruefer.reload_hart(starts, mess, True)
    mess['navigationen']['c2'] = [1300.1]
    mess['navigationen']['c1'] = [1600.1]  # nie bei Esc, erst Folgetakt
    assert not pruefer.reload_hart(starts, mess, True)
    mess['navigationen']['c1'] = [1330.1]
    mess['c1']['epoch'] = 1929  # 599 s nach Schließen: nicht nach 600 s global abbrechen
    assert pruefer.reload_hart(starts, mess, True)
    mess['c1']['epoch'] = 1931
    assert not pruefer.reload_hart(starts, mess, True)


@pytest.mark.parametrize('mutation', ['keine', 'zusatz', 'falsche_liste', 'fehlt', 'ci_ergebnis', 'ci_zeit', 'ci_url', 'ci_letzter'])
def test_vergleich_misst_exakte_gerenderte_listen_und_ci(pruefer, monkeypatch, tmp_path, mutation):
    """Echter Browser-DOM → Probe.vergleich, nicht nur den Vergleichsausdruck testen."""
    from playwright.sync_api import sync_playwright
    import cockpit_quellen as cq
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.cq = cq
    p.ziel = tmp_path
    index = tmp_path / 'assets/daten/index.json'
    index.parent.mkdir(parents=True)
    stand = '2026-12-03T10:01:00+00:00'
    index.write_text(json.dumps({'sammler_lauf_um': stand}), encoding='utf-8')
    monkeypatch.setattr(pruefer, 'routine_namen', lambda: {'job'})
    # Dieser ältere Test mutiert CI-Fakten, nicht die separat getestete Laufuhr.
    monkeypatch.setattr(p, 'ci_alter', lambda *args: {'ok': True})
    p.ergebnisse = {'P-Z2': {}}
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    meldung = 'job · FEHLER · kaputt'
    a = {'routinen': 'HANDLUNGSBEDARF\n' + meldung,
         'beginn_epoch': pruefer.datetime.fromisoformat('2026-12-03T10:00:00+00:00').timestamp(),
         'tests_ci': json.dumps([{'createdAt': '2026-11-29T10:00:00Z', 'conclusion': 'failure',
             'status': 'completed', 'displayTitle': 'Titel', 'url': 'https://example.test/run/1'}]),
         'quarantaene': ''}
    ci = cq.ci_parse(json.loads(a['tests_ci']))
    quar = cq.quarantaene_parse('', None)
    ro = {'gesamt_ampel': 'rot', 'handlungsbedarf': [{'art': 'fehler', 'text': meldung}],
          'ausgeblieben': [], 'verspaetet_offen': [], 'laeuft': []}
    h = {k: {'zustand': 'ok', 'daten': v} for k,v in
          [('routinen', ro), ('tests_ci', ci), ('tests_quarantaene', quar)]}
    h['tests_quarantaene']['defekte_anzahl'] = 0
    def dl(obj):
        return '<dl>' + ''.join('<dt>'+escape(k)+'</dt><dd>' +
            ('<a href="'+escape(str(v), quote=True)+'">Original öffnen</a>' if k == 'url' else escape(str(v)))
            + '</dd>' for k,v in obj.items()) + '</dl>'
    def feld(titel, inhalt):
        return '<div><span>'+titel+'</span>'+inhalt+'</div>'
    html = '<div class="ks-sammler" data-sammler="'+stand+'"></div>'
    # W14 E7: dieselben Meldungs-/Termin-Daten und Mutationen, jetzt am nativen Listen-Ort.
    html += '<div id="ks-ampel">Gesamt-Ampel: ROT</div><section id="p-ro_meld">'
    html += '<section class="rm-meldungen"><details class="rm-meldung"><summary>Fehler</summary><p>'+escape(meldung)+'</p></details></section><p class="rm-hinweis">Beide Listen</p><section class="rm-handlung"></section>'
    html += ''.join('<section class="rm-termin" data-liste="'+k+'"><h3>'+t+'</h3><p>Keine Einträge.</p></section>' for k,t in [('ausgeblieben','Ausgeblieben'),('verspaetet_offen','Verspätet, nicht bestätigt'),('laeuft','Läuft')])
    # W14 E8: dieselben CI-Daten und Mutationen am neuen Listen- und Kopfkarten-Ort.
    zeit_ort = pruefer.e8_zeit(ci['laeufe'][0]['zeit'])
    l0 = ci['laeufe'][0]
    lk = ci['letzter_aussagekraeftiger']
    html += '</section><header class="detail-kopf">'
    html += ''.join(f'<div class="dk-kennzahl" data-feld="daten.zaehlung.{k}"><span>{k}</span><b>{v}</b></div>' for k, v in ci['zaehlung'].items())
    # E8 Nachtrag: Zustandspille wie in der echten Detailseite; Rohwert bleibt im Original-Tooltip.
    def zustand(roh):
        wort = {'success': 'bestanden', 'failure': 'fehlgeschlagen'}.get(roh, roh)
        return f'<span title="Original: {escape(roh, quote=True)}">{escape(wort)}</span>'

    html += f'<div class="dk-kennzahl" data-feld="daten.letzter_aussagekraeftiger"><b><span class="ci-zeit">{escape(pruefer.e8_zeit(lk["zeit"]))}</span> · <span class="ci-ergebnis">{zustand(lk["ergebnis"])}</span> · <span class="ci-titel">{escape(lk["titel"])}</span></b><a href="{escape(lk["url"], quote=True)}">Original öffnen ↗</a></div></header>'
    html += '<section id="p-te_ci"><div class="detail-liste">'
    html += f'<details class="dl-eintrag" data-pos="0"><summary><span class="dl-zeit">{escape(zeit_ort)}</span><span class="dl-status">{zustand(l0["ergebnis"])}</span><span class="dl-titel">{escape(l0["titel"])}</span></summary><div class="dl-volltext"><p><a href="{escape(l0["url"], quote=True)}">Original öffnen ↗</a></p></div></details>'
    html += '</div></section><section id="p-te_quar"><div class="detail-liste"></div></section>'
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.set_content(html)
            page.locator('#p-te_ci,#p-te_quar').evaluate_all('ns=>ns.forEach(n=>n.dataset.erzeugt=new Date().toISOString())')
            if mutation == 'zusatz':
                page.evaluate('document.querySelector(\'#p-ro_meld .rm-termin[data-liste="laeuft"] p\').textContent="fremder Eintrag"')
            elif mutation == 'falsche_liste':
                page.evaluate('''() => {
                    document.querySelector('#p-ro_meld .rm-termin[data-liste="ausgeblieben"] p').textContent='job · FEHLER · kaputt';
                    document.querySelector('#p-ro_meld .rm-meldungen').innerHTML='';}''')
            elif mutation == 'fehlt':
                page.evaluate('document.querySelector("#p-ro_meld .rm-meldung p").textContent="anderer Text"')
            elif mutation == 'ci_ergebnis':
                page.evaluate('document.querySelector("#p-te_ci .dl-status").textContent="FALSCH"')
            elif mutation == 'ci_zeit':
                page.evaluate('document.querySelector("#p-te_ci .dl-zeit").textContent="FALSCH"')
            elif mutation == 'ci_url':
                page.evaluate('document.querySelector("#p-te_ci .dl-volltext a").setAttribute("href","https://example.test/falsch")')
            elif mutation == 'ci_letzter':
                page.evaluate('document.querySelector(".detail-kopf .ci-titel").textContent="FALSCH"')
            # W8: vollständige Detail-DOMs sind hier bewusst gesetzte
            # Eingaben; Navigation wird separat gegen echte Endpunkte geprüft.
            monkeypatch.setattr(p, 'detailseite', lambda page, kennung: nullcontext(page))
            p.vergleich(page, a, a, h)
            assert p.ergebnisse['P-Ampel']['status'] == ('verfehlt' if mutation in ('zusatz','falsche_liste','fehlt') else 'bestanden')
            assert p.ergebnisse['P-Test']['status'] == ('verfehlt' if mutation.startswith('ci_') else 'bestanden')
        finally:
            br.close()


@pytest.mark.parametrize('extra,defekte,sichtbar,status', [
    ('', 0, False, 'bestanden'),
    ('kaputte Zeile', 0, False, 'verfehlt'),
    ('a.py | kaputt | repariert', 0, False, 'verfehlt'),
    ('kaputte Zeile', 1, False, 'verfehlt'),
    ('kaputte Zeile', 1, True, 'bestanden'),
    ('a.py | kaputt | repariert', 1, True, 'bestanden'),
])
def test_p_test_rohzaehlung_unabhaengig_vom_produkt_parser(
        pruefer, monkeypatch, tmp_path, extra, defekte, sichtbar, status):
    """Probe.vergleich fährt echt; nur die Browser-/Dateigrenze ist ersetzt."""
    import cockpit_quellen as cq
    import cockpit_erzeuger as ce
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path)
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.cq = cq
    p.ce, p.stand = ce, {'pruefer.py': 'selbst-gesetzt'}
    monkeypatch.setattr(p, 'ci_alter', lambda *args: {'ok': True})
    # W8: dieser Test misst den Vergleich, nicht den HTTP-Seitenwechsel.
    monkeypatch.setattr(p, 'detailseite', lambda page, kennung: nullcontext(page))
    p.ziel, p.belege = tmp_path / 'probe', tmp_path / 'belege'
    p.ergebnisse = {'P-Z2': {}, 'P-Ampel': {}}
    def verboten(*args):
        raise AssertionError('P-Test darf sein Zähl-Soll nicht aus dem Produkt-Parser bilden')
    monkeypatch.setattr(cq, 'quarantaene_parse', verboten)
    zeilen = [{'pfad': 'a.py', 'grund': 'kaputt', 'wieder_rein_wenn': 'repariert'}]
    quar = {'liste_geaendert': None, 'datei_zeilen': zeilen, 'test_zeilen': []}
    # E16: eine leere CI-Antwort ist jetzt ein Quellenfehler, kein gueltiges
    # Fixture fuer die unabhaengige Quarantaene-Zaehlung. Echter laufender Run.
    roh_ci = [dict(createdAt='2026-12-28T10:00:00Z', conclusion='', status='in_progress',
                   displayTitle='Probe', url='https://example.test/run/1')]
    ci = cq.ci_parse(roh_ci)
    a = {'tests_ci': json.dumps(roh_ci), 'quarantaene':
         '  # Kommentar\n\n a.py | kaputt | repariert\n  ' + extra + '\n'}
    h = {'tests_ci': {'zustand': 'ok', 'daten': ci}, 'tests_quarantaene': {
        'zustand': 'ok', 'daten': quar, 'defekte_anzahl': defekte}}
    fakten = {'Zehn Läufe (V12)': {'objekt': {k: str(v) for k, v in ci['zaehlung'].items()}},
              'Jüngster abgeschlossener nicht übersprungener Lauf': {'wert': 'Quelle liefert dazu nichts'},
              'Läufe und Links': {'texte': [], 'zeilen': ci['laeufe']}}
    monkeypatch.setattr(p, 'vollstaendige_fakten', lambda *args: fakten)
    def locator(selector):
        if selector == '#p-te_ci,#p-te_quar':
            return SimpleNamespace(evaluate_all=lambda _: [1, 1])
        if selector == '#p-te_quar .ks-fehler':
            return SimpleNamespace(all_text_contents=lambda: [
                f'Quarantäne unvollständig: {defekte} defekte Zeilen.'] if sichtbar else [])
        # W14 E8: te_quar-detail liest die Einträge aus der gemeinsamen Liste statt dl.kv.
        assert selector == '#p-te_quar .detail-liste details.dl-eintrag'
        return SimpleNamespace(evaluate_all=lambda _: zeilen)
    p.vergleich(SimpleNamespace(locator=locator), a, a, h)
    r = p.ergebnisse['P-Test']
    assert r['status'] == status
    assert r['messung']['quarantaene_roh_anzahl'] == 1 + bool(extra)
    assert r['messung']['quarantaene_defekte_sichtbar'] == (defekte == 0 or sichtbar)
    beleg = json.loads((p.belege / 'P-Test/ergebnis.json').read_text(encoding='utf-8'))
    assert beleg['status'] == status
    assert beleg['messung']['quarantaene_roh_anzahl'] == 1 + bool(extra)
    assert beleg['messung']['quarantaene_defekte_anzahl'] == defekte


def test_sammler_wiederholt_5xx_nicht_still_sofort(pruefer, monkeypatch):
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ce = SimpleNamespace(QUELLEN=('wartende',))
    h = {'wartende': {'zustand':'ausgefallen', 'fehler':{'text':'HTTP 504: Gateway Timeout'}}}
    aufrufe, belege = [], []
    monkeypatch.setattr(p, 'aufruf', lambda *args: aufrufe.append(args))
    monkeypatch.setattr(p, 'huellen', lambda: h)
    monkeypatch.setattr(p, 'speichern', lambda *args: belege.append(args))
    assert p.sammler('probe') == h
    # V7/W9-A: ein Gesamtlauf plus der getrennte Tafel-Lauf, kein Retry.
    assert len(aufrufe) == 2
    assert aufrufe[0][0] == [pruefer.sys.executable, 'scripts/cockpit_erzeuger.py', 'wartende']
    assert aufrufe[1][0] == [pruefer.sys.executable, 'scripts/cockpit_erzeuger.py', '--tafel']
    assert belege == []


def test_einzel_ergebnis_bindet_code_und_probe(pruefer, tmp_path, monkeypatch):
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path)
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.stand = {'selbst.py':'abc'}
    p.ziel, p.belege = tmp_path/'probe', tmp_path/'belege'
    p.ergebnisse = {}
    import cockpit_erzeuger as ce
    p.ce = ce
    p.ergebnis('P-Z5', True, {})
    obj = json.loads((p.belege/'P-Z5/ergebnis.json').read_text(encoding='utf-8'))
    assert obj['code_sha256'] == p.stand
    assert obj['probe'] == str(p.ziel)
    p.offen('P-Z2', 'HTTP 504')
    obj = json.loads((p.belege/'P-Z2/ergebnis.json').read_text(encoding='utf-8'))
    assert obj['code_sha256'] == p.stand and obj['probe'] == str(p.ziel)


def test_historie_verliert_keinen_frueheren_haupt_oder_teillauf(pruefer, tmp_path):
    for rel, status in [('archiv/104131/ergebnis.json','verfehlt'),
                        ('archiv/104251/ergebnis.json','nicht auswertbar'),
                        ('wiedervorlagen-fix/P-Ausfall/ergebnis.json','verfehlt'),
                        ('ausfall-nachpruefung/P-Ausfall/ergebnis.json','bestanden')]:
        path = tmp_path/rel
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'kennung':'P-Ausfall','status':status}), encoding='utf-8')
    text = '\n'.join(pruefer.historie(tmp_path))
    assert all(s in text for s in ['104131','104251','wiedervorlagen-fix','ausfall-nachpruefung'])
    assert all(s in text for s in ['verfehlt','nicht auswertbar','bestanden'])


def test_browserwert_verwirft_frueheren_wert_trotz_navigation(pruefer, tmp_path):
    p = pruefer.Probe.__new__(pruefer.Probe)
    datei = tmp_path/'wartende.json'
    datei.write_text(json.dumps({'daten': {'anzahl':150027}}), encoding='utf-8')
    wert = {'origin':2000, 'wert':'150015'}
    page = SimpleNamespace(evaluate=lambda _: dict(wert))
    assert p.browserwert(page, 1000, datei) is None
    wert['wert'] = '150027'
    assert p.browserwert(page, 1000, datei) == wert
    assert p.browserwert(page, 2000, datei) is None


@pytest.mark.parametrize('browserwert', [False, True])
def test_navigation_liest_nach_laden_erneut_und_meldet_versuch(
        pruefer, tmp_path, capsys, browserwert):
    """Echter Leser-Ablauf; nur Playwrights Prozessgrenze ist eine Attrappe."""
    from playwright.sync_api import Error
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.pw_error = Error
    aufrufe = []
    wert = {'origin': 2000, 'wert': '7'} if browserwert else 2000
    def evaluate(ausdruck):
        aufrufe.append(('lesen', ausdruck))
        if len(aufrufe) == 1:
            raise Error('Execution context was destroyed, most likely because of a navigation')
        return wert
    def warten(zustand, timeout):
        assert zustand == 'load' and 0 < timeout <= pruefer.V2 * 1000
        aufrufe.append(('geladen', zustand))
    page = SimpleNamespace(evaluate=evaluate, wait_for_load_state=warten)
    if browserwert:
        pfad = tmp_path / 'wartende.json'
        pfad.write_text(json.dumps({'daten': {'anzahl': 7}}), encoding='utf-8')
        assert p.browserwert(page, 1000, pfad) == wert
    else:
        assert p.lesen_nach_navigation(page, 'performance.timeOrigin') == wert
    assert [a[0] for a in aufrufe] == ['lesen', 'geladen', 'lesen']
    assert aufrufe[0][1] == aufrufe[-1][1]
    meldung = json.loads(capsys.readouterr().out)
    assert meldung['messfall'] == 'V5 Navigation' and meldung['ladegrenze'] == 'V2'
    assert 'Execution context was destroyed' in meldung['grund']


@pytest.mark.parametrize('fehler', ['anderer Fehler', 'Execution context was destroyed'])
def test_navigation_verschluckt_weder_fachfehler_noch_endlose_navigation(
        pruefer, monkeypatch, capsys, fehler):
    from playwright.sync_api import Error
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.pw_error = Error
    uhr = iter([0, pruefer.V2 + 1])  # V2: bestehende Ladegrenze, keine Echtzeit-Wartezeit.
    monkeypatch.setattr(pruefer.time, 'monotonic', lambda: next(uhr))
    def evaluate(_):
        raise Error(fehler)
    def verboten(*args, **kwargs):
        raise AssertionError('Kein Warten bei Fachfehler oder abgelaufener V2-Grenze')
    page = SimpleNamespace(evaluate=evaluate, wait_for_load_state=verboten)
    with pytest.raises(Error, match=fehler):
        p.lesen_nach_navigation(page, 'performance.timeOrigin')
    assert capsys.readouterr().out == ''


def test_navigation_restzeit_ueberschreitet_v2_nie(pruefer, monkeypatch):
    """Gleitkomma-Rest: (a + V2) - a ist hier 120.00000000000001, nie mehr als V2 erlaubt."""
    from playwright.sync_api import Error
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.pw_error = Error
    jetzt = 9.385958677423488  # belegt: (jetzt + V2) - jetzt > V2 in Gleitkomma
    assert (jetzt + pruefer.V2) - jetzt > pruefer.V2
    uhr = iter([jetzt, jetzt])
    monkeypatch.setattr(pruefer.time, 'monotonic', lambda: next(uhr))
    aufrufe = []
    def evaluate(_):
        aufrufe.append('lesen')
        if len(aufrufe) == 1:
            raise Error('Execution context was destroyed, most likely because of a navigation')
        return 1
    zeiten = []
    page = SimpleNamespace(evaluate=evaluate,
        wait_for_load_state=lambda zustand, timeout: zeiten.append((zustand, timeout)))
    assert p.lesen_nach_navigation(page, 'x') == 1
    assert zeiten and all(z == 'load' and 0 < t <= pruefer.V2 * 1000 for z, t in zeiten)


@pytest.mark.parametrize('relativ', [False, True])
def test_nur_option_schreibt_reproduzierbares_einzel_ergebnis(pruefer, tmp_path, monkeypatch, relativ):
    import cockpit_erzeuger as ce
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path)
    monkeypatch.setattr(pruefer, 'code_stand', lambda: {'code.py':'selbst-gesetzt'})
    monkeypatch.delenv('KS_ABLAGE_ORDNER', raising=False)
    monkeypatch.chdir(tmp_path)
    def run(p, glance, browser, nur):
        assert nur == ['P-Ausfall']
        p.ce = ce
        p.ergebnis('P-Ausfall', True, [
            {'fall': f, 'ok': True, 'kacheln': []} for f in ('f7', 'f8')])
    monkeypatch.setattr(pruefer.Probe, 'run', run)
    belege = tmp_path/'_runtime/w3/belege/e15'
    ziel = tmp_path/'_runtime/w3/probe/einzeln'
    assert pruefer.main(['--glance','explizit.exe','--browser','explizit.exe', '--nur','P-Ausfall',
                          '--probe',str(ziel),'--belege',str(belege.relative_to(tmp_path) if relativ else belege)]) == 0
    obj = json.loads((belege/'ergebnis.json').read_text(encoding='utf-8'))
    assert [r['kennung'] for r in obj['pruefungen']] == ['P-Ausfall']
    assert obj['probe'] == str(ziel)
    assert obj['pruefungen'][0]['code_sha256'] == {'code.py':'selbst-gesetzt'}
    raw = json.loads((tmp_path / obj['rohdatei']).read_text(encoding='utf-8'))
    assert raw['pruefungen'][0]['messung'][1]['fall'] == 'f8'
    assert obj['pruefungen'][0]['messung'][1]['kacheln'] == 0


@pytest.mark.parametrize('hart,befunde', [(True, []), (False, []), (True, ['Messbefund'])])
def test_beleg_bleibt_klein_rohdaten_vollstaendig_urteil_unveraendert(
        pruefer, tmp_path, monkeypatch, hart, befunde):
    import cockpit_erzeuger as ce
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path)
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ce, p.stand, p.ergebnisse = ce, {'code.py': 'selbst-gesetzt'}, {}
    p.ziel, p.belege = tmp_path / 'probe', tmp_path / '_runtime/belege'
    # Quellen-/DOM-Text wächst unbegrenzt; keine feste Abschneide-Grenze im Code.
    listen = {'handlungsbedarf': ['Rohtext' * 10000] * 5,
              'ausgeblieben': [], 'verspaetet_offen': [], 'laeuft': []}
    messung = {'A': {'ampel': 'gelb', 'listen': listen},
              'B': {'ampel': 'gelb', 'listen': listen}, 'datei_listen': listen,
              'dom_ist': listen, 'dom_listen': True, 'kopf': 'GELB'}
    p.ergebnis('P-Ampel', hart, messung, befunde)
    p.speichern('', 'ergebnis.json', {'pruefungen': list(p.ergebnisse.values()),
        'komplett': p.ergebnisse['P-Ampel']['komplett']})
    for rel in ('P-Ampel/ergebnis.json', 'ergebnis.json'):
        pfad = p.belege / rel
        obj = json.loads(pfad.read_text(encoding='utf-8'))
        roh = json.loads((tmp_path / obj['rohdatei']).read_text(encoding='utf-8'))
        assert pfad.stat().st_size < 500 * 1024
        assert 'Rohtext' not in pfad.read_text(encoding='utf-8')
        r = obj['pruefungen'][0] if 'pruefungen' in obj else obj
        rr = roh['pruefungen'][0] if 'pruefungen' in roh else roh
        assert rr['messung'] == messung
        assert {f: r[f] for f in ('status', 'komplett', 'messbefunde')} == pruefer.wertung(hart, befunde)
        assert r['soll'] == pruefer.PRUEFPLAN['P-Ampel'][0]
        assert r['messung']['listen']['handlungsbedarf']['A'] == 5
        assert obj['code_sha256'] == p.stand and obj['probe'] == str(p.ziel)


def test_esc_fehlerzeile_bleibt_auswertbar(pruefer):
    assert pruefer.messwerte('P-Esc', {'N_F': 1, 'fenster': [{'id': 'm-x', 'fehler': 'Anker fehlt'}]}) == {
        'N_F': 1, 'fenster_gemessen': 1,
        'erfuellt': dict.fromkeys(('fokus', 'tab', 'ruecktab', 'zu', 'zurueck'), 0)}


def test_verdichten_bewahrt_alten_lauf_ohne_neumessung(pruefer, tmp_path, monkeypatch):
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path)
    pfad = tmp_path / (_REL_BELEGE + '/cockpit_w3/e15/P-Z2/ergebnis.json')
    pfad.parent.mkdir(parents=True)
    alt = {'kennung': 'P-Z2', 'status': 'verfehlt', 'komplett': False,
           'messbefunde': [], 'messung': {'A': [1], 'B': [1], 'kopf': ['2']},
           'code_sha256': {'alt.py': 'alter-hash'}, 'probe': 'alte-probe', 'zeit': 'alte-zeit'}
    pfad.write_text(json.dumps(alt), encoding='utf-8')
    assert pruefer.main(['--beleg-verdichten', str(pfad)]) == 0
    kurz = json.loads(pfad.read_text(encoding='utf-8'))
    assert json.loads((tmp_path / kurz['rohdatei']).read_text(encoding='utf-8')) == alt
    assert all(kurz[k] == v for k, v in alt.items())
    with pytest.raises(ValueError, match='bereits verdichtet'):
        pruefer.beleg_verdichten(pfad)
    with pytest.raises(ValueError):
        pruefer.beleg_verdichten(tmp_path / 'fremd.json')


def test_rohbeleg_verweis_bleibt_nach_folgelauf_gueltig(pruefer, tmp_path, monkeypatch):
    import cockpit_erzeuger as ce
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path)
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ce, p.stand, p.ergebnisse = ce, {'code.py': 'gesetzt'}, {}
    p.ziel, p.belege = tmp_path / 'probe', tmp_path / '_runtime/belege'
    p.ergebnis('P-Z2', True, {'A': [1]})
    pfad = p.belege / 'P-Z2/ergebnis.json'
    erster = json.loads(pfad.read_text(encoding='utf-8'))
    p.ergebnis('P-Z2', False, {'A': [2]})
    zweiter = json.loads(pfad.read_text(encoding='utf-8'))
    assert erster['rohdatei'] != zweiter['rohdatei']
    assert json.loads((tmp_path / erster['rohdatei']).read_text(encoding='utf-8'))['messung'] == {'A': [1]}


def test_pruefer_startet_leser_und_glance_verborgen_mit_rueckbau(pruefer, tmp_path, monkeypatch):
    import cockpit_erzeuger as ce
    from start_hilfe import verborgen_kwargs
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ce, p.ziel, p.belege, p.env = ce, tmp_path, tmp_path / 'belege', {}
    aufrufe, beendet = [], []
    def run(args, **kwargs):
        aufrufe.append(kwargs)
        return pruefer.subprocess.CompletedProcess(args, 0, stdout='gelesen', stderr='')
    monkeypatch.setattr(pruefer.subprocess, 'run', run)
    assert p.aufruf(['leser'], 'P-Z2', 'A') == 'gelesen'
    prozess = SimpleNamespace(poll=lambda: None, terminate=lambda: beendet.append('terminate'),
        wait=lambda **kw: beendet.append('wait'), pid=123, returncode=0)
    def popen(args, **kwargs):
        aufrufe.append(kwargs)
        return prozess
    monkeypatch.setattr(pruefer.subprocess, 'Popen', popen)
    monkeypatch.setattr(pruefer.socket, 'socket', lambda: nullcontext(SimpleNamespace(bind=lambda addr: None)))
    monkeypatch.setattr(pruefer, 'urlopen', lambda *a, **kw: nullcontext(SimpleNamespace(status=200)))
    with p.glance(tmp_path / 'explizit.exe') as gestartet:
        assert gestartet is prozess
    assert beendet == ['terminate', 'wait']
    assert len(aufrufe) == 2
    for kwargs in aufrufe:
        assert all(kwargs[k] == v for k, v in verborgen_kwargs().items())
        assert kwargs['stdin'] == pruefer.subprocess.DEVNULL


@pytest.mark.parametrize('art,ampel', [('FEHLER', 'rot'), ('Bericht', 'gelb')])
def test_ampel_zaehlt_mehrzeilige_eintraege_statt_zeilen(pruefer, art, ampel):
    text = f'go-nachpruefung · {art} · Kopf\n\n' + '\n'.join(f'Folge {i}' for i in range(20))
    r = pruefer.ampel_text('HANDLUNGSBEDARF\n' + text, {'go-nachpruefung'})
    assert r['ampel'] == ampel
    assert r['listen']['handlungsbedarf'] == [text]


# E21 (#2818): ersetzt tests/test_cockpit_pruefen.py::test_ampel_kollision_json_nur_zur_erkennung_einmal[VERSP\xc4TET]
@pytest.mark.parametrize('folge', ['go-nachpruefung · FEHLER · Beispiel',
                                  'AUSGEBLIEBEN', 'VERSPÄTET (NICHT BESTÄTIGT)', 'LÄUFT', 'HANDLUNGSBEDARF'])
def test_ampel_kollision_json_nur_zur_erkennung_einmal(pruefer, monkeypatch, folge):
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ergebnisse = {}
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    monkeypatch.setattr(pruefer, 'routine_namen', lambda: {'aufraeumen', 'go-nachpruefung'})
    aufrufe = []
    def lesen(args, *rest):
        aufrufe.append(args)
        return json.dumps({'handlung': [{'art': 'bericht', 'text':
            'aufraeumen · Bericht\n' + folge}]})
    monkeypatch.setattr(p, 'aufruf', lesen)
    p.ampel_kollisionsprobe()
    assert len(aufrufe) == 1 and aufrufe[0][-2:] == ['lage', '--json']
    r = p.ergebnisse['P-Ampel']
    assert r['status'] == 'nicht auswertbar'
    assert 'Eintrag 1, Zeile 2: ' + folge in r['grund']
    assert not pruefer.ampel_mehrdeutig({'handlung': [{'text': 'go-nachpruefung · Bericht\nBeispiel'}]},
                                      {'go-nachpruefung'})


def test_w16_z5_regel_ohne_fingerabdruck(pruefer, tmp_path):
    # Nachbar: test_w16_z5_ausnahme_nur_dieses_feld. Kommentar darf bestehen,
    # dynamische Knopferzeugung und alternative Netzwege weiterhin nicht.
    pfade = ('tools/cockpit/assets/abo_eingabe.js', 'tools/cockpit/glance.yml',
             'scripts/cockpit_abo_dienst.py')
    for rel in pfade:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((pruefer.ROOT / rel).read_text(encoding='utf-8'), encoding='utf-8')
    js = tmp_path / pfade[0]
    dienst = tmp_path / pfade[2]
    dienst.write_text(dienst.read_text(encoding='utf-8') + '\n# Kommentar ohne Wirkung\n', encoding='utf-8')
    original = js.read_text(encoding='utf-8')
    assert pruefer.z5_abo_ausnahme(tmp_path)
    for zusatz in ('document.createElement("button");',
                   'const tag = "button"; document.createElement(tag);',
                   'x.setAttribute("data-act", "sichern");',
                   'const attr = "data-act"; x.setAttribute(attr, "sichern");',
                   'new WebSocket("ws://fremd.invalid");',
                   'new EventSource("http://fremd.invalid");',
                   'eval("x");', 'new Function("x");', 'import("x");',
                   'location.href = "http://fremd.invalid";',
                   # Jede Schreibweise eines neuen Knopfs.
                   "const a = `<button data-act='fremd'>`;", 'const a = `<button data-act=fremd>`;',
                   'const a = `<button DATA-ACT = "Fremd-2">`;',
                   # „//“ im Vorlagen-Text ist kein Kommentar und verdeckt nichts.
                   'const u = `http://x`; fetch(u);',
                   'const u = `a ${"b" + `c`} //`; fetch(u);'):
        js.write_text(original + '\n' + zusatz, encoding='utf-8')
        assert not pruefer.z5_abo_ausnahme(tmp_path), zusatz
    # Kommentare nach Vorlagen-Text und Regex bleiben Kommentare.
    for zusatz in ('const u = `x ${1 + 1}`; // fetch(u) data-act="fremd"',
                   'const r = /["\'`]/g; /* fetch(u) */'):
        js.write_text(original + '\n' + zusatz, encoding='utf-8')
        assert pruefer.z5_abo_ausnahme(tmp_path), zusatz


def test_w16_z5_ausnahme_nur_dieses_feld(pruefer, tmp_path):
    """W13 E8c-3 / Beispiel 50. Nachbar test_z5_dateiarten_und_fundstellen
    prueft nur allgemeine Muster, nicht die Grenze einer lokalen Ausnahme.
    Faengt auch neue Knopferzeugung ohne bereits bekanntes Schreibmuster.
    """
    pfade = ('tools/cockpit/assets/abo_eingabe.js', 'tools/cockpit/assets/cockpit.js',
             'tools/cockpit/glance.yml', 'scripts/cockpit_abo_dienst.py',
             'scripts/cockpit_erzeuger.py', 'scripts/cockpit_quellen.py', 'scripts/cockpit_leitstand.py',
             'scripts/cockpit_review_bot.py')
    faelle = {
        'original': None,
        'zweites_fetch': ('tools/cockpit/assets/abo_eingabe.js', '\nfetch(DIENST + pfad);'),
        'beacon': ('tools/cockpit/assets/abo_eingabe.js', '\nnavigator.sendBeacon(DIENST, "x");'),
        'formular': ('tools/cockpit/assets/abo_eingabe.js', '\nconst form = `<form></form>`;'),
        'adresse': ('tools/cockpit/glance.yml', 'adresse'),
        'aktion': ('scripts/cockpit_abo_dienst.py', '\nAKTIONEN["fremd"] = None\n'),
        'knopf': ('tools/cockpit/assets/abo_eingabe.js', '\nconst neu = `<button data-act="fremd">Neu</button>`;'),
        'dynamischer_knopf': ('tools/cockpit/assets/abo_eingabe.js', '\ndocument.createElement("button");'),
        'andere_datei': ('tools/cockpit/assets/cockpit.js', '\nfetch(DIENST + pfad);'),
    }
    for fall, mutation in faelle.items():
        root = tmp_path / fall
        for rel in pfade:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text((pruefer.ROOT / rel).read_text(encoding='utf-8'), encoding='utf-8')
        if mutation:
            rel, zusatz = mutation
            p = root / rel
            t = p.read_text(encoding='utf-8')
            t = t.replace('http://127.0.0.1:@@ABO_PORT@@', 'http://fremd.invalid') if fall == 'adresse' else t + zusatz
            p.write_text(t, encoding='utf-8')
        funde = pruefer.z5_funde(root)
        if fall == 'original':
            assert pruefer.z5_abo_ausnahme(root), fall
            assert not funde['browser_konfiguration'] and not funde['schaltflaechen_mit_wirkung'], funde
        else:
            assert funde['browser_konfiguration'] or funde['schaltflaechen_mit_wirkung'], fall
            if fall != 'andere_datei':
                assert not pruefer.z5_abo_ausnahme(root), fall


def test_w16_z5_pfade_fest(pruefer, tmp_path):
    # Nachbar: test_w16_z5_regel_ohne_fingerabdruck prueft Netzwege, nicht Pfade.
    pfade = ('tools/cockpit/assets/abo_eingabe.js', 'tools/cockpit/glance.yml',
             'scripts/cockpit_abo_dienst.py')
    for rel in pfade:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((pruefer.ROOT / rel).read_text(encoding='utf-8'), encoding='utf-8')
    js = tmp_path / pfade[0]
    original = js.read_text(encoding='utf-8')
    assert pruefer.z5_abo_ausnahme(tmp_path)
    for zusatz in ("ruf('@fremd.example/x', koerper);", "ruf('@fremd.example/x');",
                   "ruf('/stand' + x);", "ruf(ziel);", "const r = ruf; r('@x');",
                   "pfad = '@fremd.example';", "pfad += '@fremd.example';"):
        js.write_text(original + '\n' + zusatz, encoding='utf-8')
        assert not pruefer.z5_abo_ausnahme(tmp_path), zusatz


def test_w16_z5_weitere_netzwege_fallen_auf(pruefer, tmp_path):
    # Nachbar: test_w16_z5_regel_ohne_fingerabdruck prueft Skript-Netzwege, nicht
    # Adressen, die der Browser beim Laden oder Oeffnen selbst abruft.
    pfade = ('tools/cockpit/assets/abo_eingabe.js', 'tools/cockpit/glance.yml',
             'scripts/cockpit_abo_dienst.py')
    for rel in pfade:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((pruefer.ROOT / rel).read_text(encoding='utf-8'), encoding='utf-8')
    js = tmp_path / pfade[0]
    original = js.read_text(encoding='utf-8')
    assert pruefer.z5_abo_ausnahme(tmp_path)
    ziel = "'http://fremd.invalid/?' + st.summe"
    for zusatz in ('new Image();', f'bild.src = {ziel};', f'bild.src += {ziel};',
                   f'verweis.href = {ziel};', f"bild['src'] = {ziel};",
                   f"bild.setAttribute('src', {ziel});", f"v.setAttribute('href', {ziel});",
                   f'window.open({ziel});', f'open({ziel});',
                   'const v = `<img src="http://fremd.invalid/">`;',
                   'const v = `<a HREF = http://fremd.invalid/>x</a>`;',
                   'const v = `<i style="background:url(http://fremd.invalid/)"></i>`;'):
        js.write_text(original + '\n' + zusatz, encoding='utf-8')
        assert not pruefer.z5_abo_ausnahme(tmp_path), zusatz


def test_z5_liste_aller_gelesenen_knopfe_und_unbekannter_laut(pruefer, tmp_path):
    f = pruefer.z5_funde(pruefer.ROOT)
    # W14 E6: zwölf bisherige Fundzeilen + eigene Zähler-Bedienzeile (Alle auf/zu).
    # Beide Knöpfe teilen die Quellzeile und den vorhandenen rein lokalen Handler.
    # W13 E6b: eigene zwei Fundzeilen der Bereich-7-Liste, gleicher lokaler Handler.
    # E8c: genau ein zusaetzlicher, artefaktgebundener Ausnahme-Nachweis.
    # W18 E2: dazu acht Ansichts-Knöpfe und ein Klick-Handler der Leitstand-Seite.
    # W18 E4: dazu Ordnung, Zustand-Filter und Nur-Filter der Abnahme-Seite.
    assert len(f['schaltflaechen']) == 16 + 12
    assert sum('leitstand.js' in r['fundstelle'] for r in f['schaltflaechen']) == 12
    assert sum(r['einordnung'].startswith('Einzige freigegebene') for r in f['schaltflaechen']) == 1
    neue = [r for r in f['schaltflaechen'] if 'class="dl-alle"' in r['zeile']]
    assert any('Alle aufklappen' in r['zeile'] for r in neue)
    assert any('Alle zuklappen' in r['zeile'] for r in neue)
    assert all(r['einordnung'] == 'Detail-Volltexte auf-/zuklappen' for r in neue)
    assert not f['schaltflaechen_mit_wirkung']
    assert all(r['handler'] and ':' in r['fundstelle'] and r['einordnung'] for r in f['schaltflaechen'])
    d = tmp_path / 'tools/cockpit'; d.mkdir(parents=True)
    s = tmp_path / 'scripts'; s.mkdir()
    for name in ('cockpit_erzeuger.py', 'cockpit_quellen.py', 'cockpit_leitstand.py', 'cockpit_review_bot.py'):
        (s / name).write_text('', encoding='utf-8')
    (d / 'neu.html').write_text('<button onclick="schreiben()">Go</button>', encoding='utf-8')
    f = pruefer.z5_funde(tmp_path)
    assert len(f['schaltflaechen_mit_wirkung']) == 1
    assert f['schaltflaechen'][0]['einordnung'].startswith('ungeprüft')


@pytest.mark.parametrize('mutation', ['keine', 'zeit', 'steht', 'falsches_alter', 'timeout'])
def test_ci_laufalter_liest_zweimal_und_prueft_wachstum(pruefer, mutation):
    p = pruefer.Probe.__new__(pruefer.Probe)
    zeit = '2026-12-03T10:00:00Z'
    epoch = pruefer.datetime.fromisoformat(zeit.replace('Z', '+00:00')).timestamp() * 1000
    a = {'zeit': zeit, 'text': 'vor 2 min', 'jetzt': epoch + 120000}
    b = {'zeit': zeit, 'text': 'vor 3 min', 'jetzt': epoch + 181000}
    if mutation == 'zeit':
        b['zeit'] = '2026-12-03T09:00:00Z'
    elif mutation in ('steht', 'timeout'):
        b['text'] = a['text']
    elif mutation == 'falsches_alter':
        b['text'] = 'vor 12 min'
    werte = iter([a, b])
    warte = []
    def warten(*args, **kwargs):
        warte.append(kwargs)
        if mutation == 'timeout':
            from playwright.sync_api import TimeoutError as BrowserTimeout
            raise BrowserTimeout('Uhr steht')
    page = SimpleNamespace(locator=lambda _: SimpleNamespace(evaluate=lambda _: next(werte)), wait_for_function=warten)
    r = p.ci_alter(page, {'letzter_aussagekraeftiger': {'zeit': zeit}})
    assert r['ok'] == (mutation == 'keine')
    assert warte == [{'arg': a['text'], 'timeout': pruefer.V2 * 1000}]
    assert r['vorher'] == a and r['nachher'] == b


@pytest.mark.parametrize('mutation', ['keine', 'alt', 'alter', 'nicht_rot', 'kein_hinweis'])
def test_ausfall_halte_prueft_roten_hinweis_ohne_altwert_und_stellt_zurueck(
        pruefer, tmp_path, monkeypatch, mutation):
    import cockpit_erzeuger as ce
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel, p.ce = tmp_path, ce
    pfad = tmp_path / 'assets/daten/halte.json'
    original = {'zustand': 'ok', 'daten': {'grundstellung': {'stellung': 'an'}}, 'erzeugt_um': 'alt'}
    ce.json_schreiben(pfad, original)
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    def laden(page):
        assert json.loads(pfad.read_text(encoding='utf-8'))['zustand'] == 'ausgefallen'
    monkeypatch.setattr(p, 'laden', laden)
    # W9-A/R3: nur die halte-Zahlen fallen aus, nicht die getrennte Tafel.
    # Naechster Bestand: derselbe Test band bisher den alten Hinweis-Vertrag.
    snap = {'hinweis': 'Zum Abhaken nicht lesbar · Quelle halte ausgefallen · Stand alt',
            'zaehler': 0, 'zeilen': 0, 'alter': 0, 'letzte': 0, 'nolese': True,
            'rot': False, 'text': 'h4 aus · Zum Abhaken nicht lesbar'}
    if mutation == 'alt':
        snap['zaehler'] = 1
        snap['zeilen'] = 5
    elif mutation == 'alter':
        snap['alter'] = 1
        snap['letzte'] = 1
    elif mutation == 'nicht_rot':
        snap['nolese'] = False
    elif mutation == 'kein_hinweis':
        snap['hinweis'] = None
    uhr = iter([0, pruefer.V2 + 1])
    monkeypatch.setattr(pruefer.time, 'monotonic', lambda: next(uhr))
    def locator(selector):
        assert selector == '#p-ht_tafel'
        return SimpleNamespace(evaluate=lambda _: snap)
    page = SimpleNamespace(locator=locator)
    if mutation in ('nicht_rot', 'kein_hinweis'):
        with pytest.raises(ValueError, match='V8: Halte-Ausfall nicht übernommen'):
            p.ausfall_halte(page)
    else:
        r = p.ausfall_halte(page)
        assert r['ok'] == (mutation == 'keine')
    assert json.loads(pfad.read_text(encoding='utf-8')) == original


@pytest.mark.parametrize('timeout', [False, True])
def test_e16_halte_wartet_auf_tatsaechliche_uebernahme(pruefer, tmp_path, monkeypatch, timeout):
    import cockpit_erzeuger as ce
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel, p.ce = tmp_path, ce
    pfad = tmp_path / 'assets/daten/halte.json'
    original = {'zustand': 'ok', 'erzeugt_um': 'alt'}
    ce.json_schreiben(pfad, original)
    aufrufe = []
    monkeypatch.setattr(p, 'laden', lambda page: aufrufe.append('laden'))
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    uhr = iter([0, pruefer.V2 + 1] if timeout else [0, 1])
    monkeypatch.setattr(pruefer.time, 'monotonic', lambda: next(uhr))
    snap = {'hinweis': 'Zum Abhaken nicht lesbar · Quelle halte ausgefallen · Stand alt',
            'zaehler': 0, 'zeilen': 0, 'alter': 0, 'letzte': 0, 'nolese': True,
            'rot': False, 'text': 'h4 aus · Zum Abhaken nicht lesbar'}
    def tafel(_):
        if timeout or len(aufrufe) == 1:
            return dict(snap, nolese=False, hinweis=None, zaehler=1)
        return snap
    def locator(selector):
        if selector == '.teil[data-quelle="halte"]':
            # Andere Widgets haben den Ausfall bereits beim ersten Laden übernommen.
            return SimpleNamespace(evaluate_all=lambda _: ['ausgefallen'])
        assert selector == '#p-ht_tafel'
        return SimpleNamespace(evaluate=tafel)
    page = SimpleNamespace(locator=locator)
    if timeout:
        with pytest.raises(ValueError, match='V8: Halte-Ausfall nicht übernommen'):
            p.ausfall_halte(page)
    else:
        assert p.ausfall_halte(page)['ok']
        assert len(aufrufe) == 2
    assert json.loads(pfad.read_text(encoding='utf-8')) == original


@pytest.mark.parametrize('verbrauch,abstand,status', [
    (0, 10, 'bestanden'), (3, 10, 'verfehlt'), (0, 61, 'nicht auswertbar')])
def test_e16_search_reset_keine_erfundene_null_kein_abbruch(pruefer, monkeypatch, verbrauch, abstand, status):
    a = {k: {'used': 0, 'reset': 1000} for k in ('core', 'graphql', 'search')}
    b = {k: dict(v) for k, v in a.items()}
    b['core']['used'], b['graphql']['used'] = 5, 6
    b['search'] = {'used': verbrauch, 'reset': 1061}
    assert pruefer.rate_delta(a, b, 1001) == {'core': 5, 'graphql': 6, 'search': verbrauch}
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ergebnisse = {}
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    h = {q: {'zustand': 'ok'} for q in pruefer.Probe.gh_quellen()}
    p.gh_last([(1001 - abstand, a), (1001, b)], h, {})
    r = p.ergebnisse['P-gh-Last']
    assert r['status'] == status
    if status == 'nicht auswertbar':
        assert 'Messlücke' in r['grund']
    else:
        assert r['messung']['search'] == verbrauch


def test_rate_verlauf_addiert_vor_und_nach_reset(pruefer):
    def rates(used, reset):
        return {k: {'used': used if k == 'search' else 0,
                    'reset': reset if k == 'search' else 2000}
                for k in ('core', 'graphql', 'search')}
    assert pruefer.rate_verlauf([(980, rates(4, 1000)), (990, rates(6, 1000)),
        (1001, rates(3, 1060)), (1010, rates(5, 1060))])['search'] == 7


def test_rate_verlauf_ohne_messpaar_nie_gruen(pruefer):
    with pytest.raises(ValueError, match='Anfangs-/Endmessung fehlt'):
        pruefer.rate_verlauf([])


def test_sammler_mit_raten_liest_waehrend_lauf(pruefer, monkeypatch):
    p = pruefer.Probe.__new__(pruefer.Probe)
    snapshots = []
    daten = {k: {'used': 0, 'reset': 2000} for k in ('core', 'graphql', 'search')}
    monkeypatch.setattr(p, 'aufruf', lambda argv, *args:
        json.dumps({'resources': daten}) if argv == ['gh', 'api', 'rate_limit'] else pytest.fail(str(argv)))
    monkeypatch.setattr(p, 'speichern', lambda *args: snapshots.append(args))
    monkeypatch.setattr(p, 'sammler', lambda name: {'lauf': name})
    echt_wait = pruefer.wait
    aufrufe = []

    def warten(futures, timeout):
        aufrufe.append(timeout)
        if len(aufrufe) == 1:
            return set(), futures
        return echt_wait(futures)

    monkeypatch.setattr(pruefer, 'wait', warten)
    zeiten = iter([980, 990, 1001])
    monkeypatch.setattr(pruefer.time, 'time', lambda: next(zeiten))
    h, messungen = p.sammler_mit_raten()
    assert h == {'lauf': 'sammler1'}
    assert [t for t, _ in messungen] == [980, 990, 1001]
    assert aufrufe == [pruefer.RATE_TAKT_S] * 2
    assert snapshots[0][:2] == ('P-gh-Last', 'rate-verlauf.json')
    assert 'search' in snapshots[0][2]['hinweis']


@pytest.mark.parametrize('trenner', ['\n', '\r\n', '\u2028', '\u0085'])
@pytest.mark.parametrize('versatz,abgekoppelt,status', [
    (-2400, False, 'nicht auswertbar'), (0, False, 'nicht auswertbar'),
    (60, False, 'bestanden'), (60, True, 'nicht auswertbar')])
def test_ampel_vergleich_verlangt_frischen_gekoppelten_stand_und_normiert_eintraege(
        pruefer, tmp_path, monkeypatch, trenner, versatz, abgekoppelt, status):
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel, p.ergebnisse = tmp_path, {'P-Z2': {}, 'P-Test': {}}
    # HTTP-Grenze ersetzt, vollständiger Fachvergleich unverändert.
    monkeypatch.setattr(p, 'detailseite', lambda page, kennung: nullcontext(page))
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    monkeypatch.setattr(pruefer, 'routine_namen', lambda: {'job'})
    zeit_a = pruefer.datetime.fromisoformat('2026-12-03T10:00:00+00:00')
    stand = (zeit_a + pruefer.timedelta(seconds=versatz)).isoformat()
    index = tmp_path / 'assets/daten/index.json'
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({'sammler_lauf_um': stand}), encoding='utf-8')
    text = 'job · Bericht · Kopf' + trenner + 'Folgezeile' + trenner + 'noch eine' + trenner
    # lage_text trennt jeden Eintrag zusätzlich mit einer eigenen Zeilengrenze.
    a = {'routinen': 'HANDLUNGSBEDARF' + trenner + text + trenner + 'LÄUFT',
         'beginn_epoch': zeit_a.timestamp()}
    daten = {'gesamt_ampel': 'gelb', 'handlungsbedarf': [{'art': 'bericht', 'text': text}],
             'ausgeblieben': [], 'verspaetet_offen': [], 'laeuft': []}
    fakten = {titel: {'texte': [], 'zeilen': []} for titel in
              ('Handlungsbedarf', 'Ausgeblieben', 'Verspätet, nicht bestätigt', 'Läuft')}
    fakten['Handlungsbedarf']['zeilen'] = [{'art': 'bericht', 'text': text}]
    # W14 E7: Frischetest ersetzt die vollständige Lesegrenze, nicht den alten Facts-Unterleser.
    monkeypatch.setattr(p, 'vollstaendige_fakten', lambda *args: fakten)
    def locator(selector):
        if selector == '.ks-sammler':
            return SimpleNamespace(get_attribute=lambda _: zeit_a.isoformat() if abgekoppelt else stand)
        assert selector == '#ks-ampel'
        return SimpleNamespace(inner_text=lambda: 'Gesamt-Ampel: GELB')
    p.vergleich(SimpleNamespace(locator=locator), a, a, {'routinen': {'zustand': 'ok', 'daten': daten}})
    r = p.ergebnisse['P-Ampel']
    assert r['status'] == status
    if status == 'bestanden':
        assert r['messung']['A']['listen']['handlungsbedarf'] == [pruefer.norm(text)]
        assert r['messung']['datei_listen'] == r['messung']['A']['listen']
        assert r['messung']['frische']['sammler_lauf_um'] == stand
    else:
        assert not r['komplett'] and 'E207' in r['grund']


# ---------------------------------------------------------------- E18: Gegenprobe P-Herzschlag

def _herz_probe(pruefer, tmp_path, monkeypatch, lage):
    """Probe-Hülle mit hermetischer `herzschlag.py lage`-Lesung und Test-Protokoll."""
    import herzschlag as hz
    monkeypatch.setattr(hz, '_protokoll_pfad', lambda: tmp_path / 'herzschlag.jsonl')
    monkeypatch.setattr(pruefer.subprocess, 'run', lambda *a, **k: lage)
    return pruefer.Probe.__new__(pruefer.Probe)


@pytest.mark.parametrize('lage', [
    # W10.1: fehlende Wartende-Zeile ist erlaubt, echte lage-Fehler bleiben rot.
    SimpleNamespace(returncode=1, stdout='', stderr='FEHLER: Protokoll nicht lesbar'),
])
def test_herz_vergleich_ohne_auswertbare_lage_zeile_ist_nie_null_und_nie_uebereinstimmung(pruefer, tmp_path, monkeypatch, lage):
    p = _herz_probe(pruefer, tmp_path, monkeypatch, lage)
    wert = p.herz_unabhaengig()
    assert wert['lage_grund'] and 'lage' in wert['lage_grund']
    assert 'runner' not in wert


def test_pruefen_e15_lage_ohne_wartende_zeile(pruefer, tmp_path, monkeypatch):
    lage = SimpleNamespace(returncode=0, stderr='', stdout=(
        'Protokoll: x (noch keine Zeilen)\n'
        'Eigen (letzte 24 h, ausserhalb des Messgroessen-Nenners): 0\n'
        'Ohne Sitzung (letzte 24 h): keine\n'))
    wert = _herz_probe(pruefer, tmp_path, monkeypatch, lage).herz_unabhaengig()
    assert wert['lage_grund'] is None
    assert 'wartend' not in wert and 'aeltester_s' not in wert
    assert 'wartende_pruefung' not in wert
    assert 'runner' not in wert
    assert wert['protokoll']['zeilen'] == 0


@pytest.mark.parametrize('abweichung', [None, 'zeilen', 'zaehlung'])
def test_herz_echt_stabil_ohne_wartend(pruefer, tmp_path, monkeypatch, abweichung):
    # W11.2b Neu (6): echte Stabilitaetspruefung ohne entfernte Pflichtfelder.
    # W11.1 Neu (5): faehrt herz_echt, nicht nur den unabhaengigen Leser.
    from copy import deepcopy
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel = tmp_path
    zeit = '2026-12-01T12:00:00+00:00'
    epoch = pruefer.datetime.fromisoformat(zeit).timestamp()
    namen = ('gesendet', 'eigen', 'gefiltert', 'keine_sitzung', 'unzugestellt', 'fehler', 'abgelegt', 'sonstige')
    zaehlung = dict.fromkeys(namen, 0)
    a = {'lage_grund': None, 'protokoll': {
        'zeilen': 1, 'unlesbar': 0, 'letzter': epoch, 'versand': epoch,
        'verzug': 10, 'zaehlung': zaehlung, 'verspaetet': 0}}
    b = deepcopy(a)
    if abweichung == 'zeilen':
        b['protokoll']['zeilen'] = 2
    elif abweichung == 'zaehlung':
        b['protokoll']['zaehlung']['gesendet'] = 1
    lesungen = iter([a, b] * pruefer.V13)
    monkeypatch.setattr(p, 'herz_unabhaengig', lambda: next(lesungen))
    h = {'zustand': 'ok', 'daten': {
        'protokoll': {'zeilen': 1, 'unlesbar': 0, 'letzter_eintrag': zeit,
            'letzte_zustellung': {'zeit': zeit, 'verzug_s': 10},
            'zaehlung_24h': zaehlung, 'verspaetet_24h': 0}}}
    pfad = tmp_path / 'assets/daten/herzschlag.json'
    pfad.parent.mkdir(parents=True)
    # Sammler-Prozess und DOM sind Systemgrenzen; Stabilitaetslogik bleibt echt.
    p.ce = SimpleNamespace(sammeln=lambda *args: pfad.write_text(json.dumps(h), encoding='utf-8'))
    alter = (pruefer.datetime.now(pruefer.timezone.utc).timestamp() - epoch) / 60
    monkeypatch.setattr(p, 'herz_dom', lambda *args, **kw: {
        'text': '0 versendet · 0 eigen · 0 gefiltert · 0 ohne Sitzung · 0 unzugestellt · 0 Fehler · 0 abgelegt · 0 sonstige · davon verspätet: 0',
        'laufzeiten': [{'zeit': zeit, 'text': f'vor {int(alter)} min'}] * 2})
    ergebnis = p.herz_echt(None, {})
    assert ergebnis['ok'] is (abweichung is None)
    assert ergebnis['versuche'] == (1 if abweichung is None else pruefer.V13)
    if abweichung is not None:
        assert ergebnis['letzter_versuch']['instabil'] is True
    else:
        assert all(ergebnis['felder'].values())


def test_herz_protokoll_unabhaengig_zaehlt_eigen_nicht_mit_der_funktion_der_quelle(pruefer, tmp_path):
    from datetime import datetime, timedelta, timezone
    jetzt = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)

    pfad = tmp_path / 'p.jsonl'
    zeilen = [json.dumps({'zeit': (jetzt - timedelta(hours=vor_h)).isoformat(), 'ergebnis': erg, 'verzug_s': verzug})
              for erg, vor_h, verzug in (('gesendet', 30, 500), ('gesendet', 2, 130), ('gesendet', 1, 10),
                                         ('eigen', 1, None), ('neu', 1, None))]
    letzte = json.dumps({'zeit': (jetzt - timedelta(hours=0.5)).isoformat(), 'ergebnis': 'gefiltert', 'verzug_s': None})
    pfad.write_text(chr(10).join([*zeilen, '{kaputt', letzte]) + chr(10) + '{"zeit": "halb', encoding='utf-8')
    w = pruefer.Probe.herz_protokoll_unabhaengig(pfad, jetzt.timestamp())
    assert (w['zeilen'], w['unlesbar'], w['verspaetet']) == (6, 1, 1)
    assert w['zaehlung'] == {'gesendet': 2, 'eigen': 1, 'gefiltert': 1, 'keine_sitzung': 0, 'unzugestellt': 0, 'fehler': 0, 'abgelegt': 0, 'sonstige': 1}
    assert w['versand'] == (jetzt - timedelta(hours=1)).timestamp() and w['verzug'] == 10 and w['letzter'] == (jetzt - timedelta(hours=0.5)).timestamp()


def test_herz_fallliste_deckt_jeden_planfall_und_jeder_name_steht_im_werkzeug(pruefer):
    """Plan §8 P-Herzschlag: d, d2, d4a/b/c, d5, d7, d8 mit allen Unterfällen, e; jeder Fallname existiert als Quelltext."""
    # W11.2b: reine Rechnerlisten-/gh-Ausfallfaelle entfallen, Dauerfaelle treten hinzu.
    plan = {'d2', 'd4a', 'd4b', 'd4c', 'dauer', 'd8-1', 'd8-2', 'd8-2b', 'd8-2c', 'd8-2c2', 'd8-2c3',
            'd8-2d', 'd8-2e', 'd8-2f', 'd8-2g', 'd8-2h', 'd8-2i', 'd8-2j', 'd8-2k', 'd8-4', 'e', 'a-c'}
    assert set(pruefer.Probe.PLANFAELLE) == plan
    quelle = (Path(__file__).resolve().parents[1] / 'tools/cockpit/pruefen_e15.py').read_text(encoding='utf-8')
    for namen in pruefer.Probe.PLANFAELLE.values():
        for name in (n.strip().split(' ')[0] for n in namen.split(',')):
            assert f"'{name}'" in quelle, name


# ---------------------------------------------------------------- E20: Gegenprobe P-Mutation
# Gefangener Fehler: das Prüfwerkzeug kennt P-Mutation nicht, lässt einen Planfall aus oder vergleicht Tabellen nicht Text für Text.

def test_mutation_ist_kennung_mit_plan_soll_und_messweg(pruefer):
    assert 'P-Mutation' in pruefer.KENNUNGEN and 'P-Mutation' in pruefer.PRUEFPLAN
    soll, weg = pruefer.PRUEFPLAN['P-Mutation']
    assert 'core <= 4' in soll and 'zeigen' in weg


def test_mutation_fallliste_deckt_jeden_planfall_und_jeder_name_steht_im_werkzeug(pruefer):
    """Plan §8 P-Mutation: (a), (b1)-(b9), (c1)-(c5), (d), (e), (f), (g), (h); jeder Fallname existiert als Quelltext."""
    plan = {'a', 'b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'b7', 'b8', 'b9', 'c1', 'c2', 'c3', 'c4', 'c5', 'd', 'e', 'f', 'g', 'h', 'i'}
    assert set(pruefer.Probe.PLANFAELLE_MUT) == plan
    quelle = (Path(__file__).resolve().parents[1] / 'tools/cockpit/pruefen_e15.py').read_text(encoding='utf-8')
    for namen in pruefer.Probe.PLANFAELLE_MUT.values():
        for name in (n.strip().split(' ')[0] for n in namen.split(',')):
            assert f"'{name}'" in quelle, name


def test_mutation_md_parser_liest_zeilen_und_aeltere_saetze_aus_zeigen_ausgabe(pruefer):
    import mutation_trend as mt
    zeilen = [pruefer.Probe.mut_zeile(datum=f'2026-11-{i + 1:02d}T00:00:00Z', quote=0.5 + i / 1000) for i in range(31)]
    md = pruefer.Probe.mut_md(mt.tabelle(zeilen))
    assert list(md) == ['z1'] and len(md['z1'][0]) == 30 and md['z1'][1] == 1
    assert md['z1'][0][0][:3] == ['2026-11-02T00:00:00Z', 'a' * 10, 'ok'] and md['z1'][0][1][9] == '+0.10 pp'


def test_mutation_vergleich_zaehlt_jede_abweichung_text_fuer_text(pruefer):
    md = {'z1': ([['2026-12-01T00:00:00Z', 'aaaaaaaaaa', 'ok', '100', '50', '50', '0', '0', '50.00 %', '–', '60']], 0)}
    zeile = {'klasse': '', 'zellen': list(md['z1'][0][0])}
    dom = {'tabellen': [{'ziel': 'z1', 'zeilen': [zeile]}], 'aelter': []}
    p = pruefer.Probe.__new__(pruefer.Probe)
    assert p.mut_vergleich(md, dom)['ok'] is True
    falsch = {'tabellen': [{'ziel': 'z1', 'zeilen': [dict(zeile, zellen=zeile['zellen'][:8] + ['50.01 %'] + zeile['zellen'][9:])]}], 'aelter': []}
    assert p.mut_vergleich(md, falsch) == {'ok': False, 'abweichungen': 1, 'aelter_saetze': []}
    assert p.mut_vergleich(md, dict(dom, aelter=['2 ältere Einträge im Verlauf, hier nicht gezeigt.']))['ok'] is False
    assert p.mut_vergleich(md, {'tabellen': [], 'aelter': []})['ok'] is False


def test_mutation_statische_pruefung_meldet_schwelle_faerbung_und_schreibmuster_nicht_im_bestand(pruefer):
    r = pruefer.Probe.mut_statisch()
    assert r['ok'] is True and r['schwellen'] == [] and r['faerbung'] == [] and r['schreibmuster'] == []
    # Audit R2: der Baustein-Ausschnitt ist nicht leer und trägt ein bekanntes Merkmal
    assert r['baustein_laenge'] > 500 and r['baustein_merkmal'] is True
    assert r['p_z5_python_funde'] == []  # P-Z5 (b) wiederholt, dieselbe Funktion z5_funde


def test_mutation_statische_pruefung_wird_rot_bei_eingebauter_faerbung_schwelle_und_schreibmuster(pruefer):
    # W14 E8: dieselben Mutationen auf dem neuen te_mut-Baustein (detail-e8-zahlen + &o_te_mut_d).
    yml = (pruefer.ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
    quelle = (pruefer.ROOT / 'scripts/cockpit_quellen.py').read_text(encoding='utf-8')
    gefaerbt = yml.replace('<div class="dk-zahlen dk-e8 dk-e8-mut">', '<div class="dk-zahlen dk-e8 dk-e8-mut ks-fehler">', 1)
    assert gefaerbt != yml and pruefer.Probe.mut_statisch(yml_text=gefaerbt)['faerbung'] == ['ks-fehler']
    schwelle = yml.replace('data-feld="daten.zeilen_gesamt">', 'data-feld="daten.zeilen_gesamt">{{ if gt (.JSON.Float "daten.quote") 1 }}{{ end }}', 1)
    assert pruefer.Probe.mut_statisch(yml_text=schwelle)['schwellen']
    schreib = quelle.replace('MUTATION_ARTEFAKT = "mutation-trend"', 'MUTATION_ARTEFAKT = "mutation-trend"\nX = "--method"', 1)
    assert pruefer.Probe.mut_statisch(quelle_text=schreib)['schreibmuster'] == ['--method']
    with pytest.raises(ValueError, match='Baustein'):
        pruefer.Probe.mut_statisch(yml_text=yml.replace('x-options: &o_te_mut_d', 'x-options: &o_te_xyz_d'))


def test_ampel_text_verspaetet_nicht_bestaetigt_ist_gelb_und_kopf_neu(pruefer):
    d = pruefer.ampel_text('VERSPÄTET (NICHT BESTÄTIGT)\nprobe · gestartet spät', {'probe'})
    assert d['ampel'] == 'gelb'
    assert d['listen']['verspaetet_offen'] == ['probe · gestartet spät']
    tafel = {'verspaetet_offen_termine': [{'routine': 'probe', 'faellig': '2026-12-11T10:00:00Z'}]}
    karte = {'zustand': 'gelesen', 'routinen': [{'name': 'probe', 'termine': [
        {'termin': '2026-12-11T11:00:00+01:00', 'zustand': 'nachgeholt'}]}]}
    assert pruefer.ampel_abgleich(d, tafel, karte)['ampel'] == 'gruen'
    karte['routinen'][0]['termine'][0]['termin'] = '2026-12-10T10:00:00Z'
    assert pruefer.ampel_abgleich(d, tafel, karte)['ampel'] == 'gelb'
    karte.update(zustand='nicht_messbar', routinen=None)
    assert pruefer.ampel_abgleich(d, tafel, karte)['ampel'] == 'gelb'


# W10: 60-Teile-Test durch test_treue_zaehlt_57_teile_nach_w10 ersetzt; Abmeldung im Commit-Trailer.
# E21 (#2818): ersetzt tests/test_cockpit_pruefen.py::test_treue_zaehlt_57_teile_nach_e20
# E19 (#2818): Stand-Nachzug E19 2026-12-13, vorher test_treue_zaehlt_59_teile_nach_e21 (prüft 60)
def test_treue_zaehlt_57_teile_nach_w10(pruefer):
    # W13 E5e: Pruefplan beschreibt den dynamischen Vorlagenvertrag statt Altzahl.
    assert len(pruefer._TEILE) == 61
    assert '12 Bereiche, Teile aus glance.yml' == pruefer.PRUEFPLAN['P-Treue'][0]
    assert pruefer.PRUEFPLAN['P-Chip'][0].startswith('Chips laut glance.yml')


def test_mutation_arbeit_rest_wertet_nur_eigene_reste_fremde_werden_gemeldet(pruefer, tmp_path):
    """Audit-Lauf: ein Rest der Quelle `graph` im selben Probe-Ordner darf E20 nicht verfehlen lassen, ein eigener Rest muss es."""
    assert pruefer.Probe.mut_arbeit_rest(tmp_path / 'fehlt') == ([], [])
    (tmp_path / 'graph-1-abc').mkdir()
    assert pruefer.Probe.mut_arbeit_rest(tmp_path) == ([], ['graph-1-abc'])
    (tmp_path / 'mutation_trend-2-xyz').mkdir()
    assert pruefer.Probe.mut_arbeit_rest(tmp_path) == (['mutation_trend-2-xyz'], ['graph-1-abc'])


def test_e5e_pruefer_nicht_angeschlossen(pruefer, tmp_path):
    # RED: Gueltiger Nicht-Anschluss ohne Kacheln wird als Quellfehler gewertet.
    # Naechster: test_e5d_pruefer_meldet_quellausfall (nur ausgefallen/gesunde Kacheln).
    from playwright.sync_api import sync_playwright
    import cockpit_erzeuger as ce
    from test_cockpit_seite import glance_starten, http
    lf = dict(schema=1, quelle='langfuse', zustand='ok', fehler=None,
              erzeugt_um='2026-12-21T12:00:00+00:00', daten=dict(angeschlossen=False))
    with glance_starten(tmp_path / 'e5e-pruefer', True) as (url, ziel):
        ce.json_schreiben(ziel / 'assets/daten/langfuse.json', lf)
        rk = json.loads((ziel / 'assets/daten/realkosten.json').read_text(encoding='utf-8'))
        with sync_playwright() as pw:
            with pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'], headless=True) as br:
                page = br.new_page()
                page.set_content(http(url + '/api/pages/uebersicht/content/'))
                befunde = pruefer.langfuse_zahlen_vergleich(page, lf, rk)
                lf_ids = set(befunde) - pruefer.REAL_IDS
                assert lf_ids and all(befunde[i]['ok'] for i in lf_ids), befunde
                for ident in lf_ids:
                    panel = page.locator('#p-' + ident)
                    original = panel.inner_html()
                    panel.evaluate("n=>n.textContent='Quelle verloren'")
                    assert not pruefer.langfuse_zahlen_vergleich(page, lf, rk)[ident]['ok']
                    panel.evaluate('(n,s)=>n.innerHTML=s', original)


def test_e5d_pruefer_meldet_quellausfall(pruefer):
    # RED: realkosten daten=None wirft; Langfuse-Ausfall verdeckt RK-Pruefung.
    # Naechster: test_gh_last_ohne_huelle_von_mutation_trend_oder_herzschlag_ist_nicht_auswertbar
    # prueft andere Quellen, nicht die Zahlen-/Fenster-Konsumenten.
    class Seite:
        def locator(self, selector):
            raise AssertionError('Ausgefallene Quelle darf keinen DOM-Vergleich starten')
    lf = dict(schema=1, quelle='langfuse', zustand='ausgefallen', daten=None,
              fehler=dict(art='exit', text='Fixture Langfuse'))
    rk = dict(schema=1, quelle='realkosten', zustand='ausgefallen', daten=None,
              fehler=dict(art='exit', text='Fixture Realkosten'))
    for h in (rk, None, dict(rk, zustand='ok')):
        for befunde in (pruefer.langfuse_zahlen_vergleich(Seite(), lf, h),
                        pruefer.fenster_werte_vergleich(Seite(), lf, h)):
            assert {'ke_woche', 'ke_modelle', 'lf0'} <= set(befunde)
            assert all(not befunde[k]['ok'] and befunde[k]['grund'] for k in ('ke_woche', 'ke_modelle', 'lf0'))
    class Gelesen:
        def locator(self, selector):
            return self
        def text_content(self):
            return 'Fixture-Wert'
        def evaluate_all(self, ausdruck):
            return []
        def all_text_contents(self):
            return []
    k = dict(text='Fixture-Wert', fehler='', zeilen=[], fenster_tage=[], fenster_modelle=[])
    gesund_rk = dict(schema=1, zustand='ok', daten=dict(kacheln={i: dict(k) for i in pruefer.REAL_IDS}))
    gesund_lf = dict(schema=1, zustand='ok', daten=dict(kacheln={'lf1': dict(k)}))
    befunde = pruefer.langfuse_zahlen_vergleich(Gelesen(), lf, gesund_rk)
    assert all(befunde[i]['ok'] for i in pruefer.REAL_IDS)
    assert not befunde['lf1']['ok']
    befunde = pruefer.fenster_werte_vergleich(Gelesen(), lf, gesund_rk)
    assert befunde['ke_woche']['ok'] and befunde['ke_modelle']['ok']
    befunde = pruefer.langfuse_zahlen_vergleich(Gelesen(), gesund_lf, rk)
    assert befunde['lf1']['ok'] and all(not befunde[i]['ok'] for i in pruefer.REAL_IDS)


# ---------------------------------------------------------------- E20 Audit R3

def test_gh_quellen_kommen_aus_ce_quellen_und_kennen_herzschlag_und_mutation_trend(pruefer):
    import cockpit_erzeuger
    q = pruefer.Probe.gh_quellen()
    assert {'herzschlag', 'mutation_trend', 'wartende', 'tickets', 'halte'} <= set(q)
    assert set(q) | set(pruefer.Probe.KEIN_GH) == set(cockpit_erzeuger.QUELLEN)  # keine Quelle fällt durch die Liste


def test_gh_last_ohne_huelle_von_mutation_trend_oder_herzschlag_ist_nicht_auswertbar(pruefer, monkeypatch):
    """Vorher rot: die feste Liste kannte beide Quellen nicht und wertete den Lauf trotzdem."""
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ergebnisse = {}
    monkeypatch.setattr(p, 'speichern', lambda *args: None)
    h = {q: {'zustand': 'ok'} for q in ('wartende', 'tickets', 'wiedervorlagen', 'halte', 'tests_ci', 'vergessen')}
    a = {k: {'used': 0, 'reset': 1000} for k in ('core', 'graphql', 'search')}
    p.gh_last([(950, a), (960, a)], h, {})
    r = p.ergebnisse['P-gh-Last']
    assert r['status'] == 'nicht auswertbar' and 'herzschlag' in r['grund'] and 'mutation_trend' in r['grund']


@pytest.mark.parametrize('text,art,erwartet', [
    ('Mutations-Trend Quelle ausgefallen: ungueltig · Expecting value: line 1 column 1 (char 0) Artefakt vom x', 'ungueltig',
     'Expecting value: line 1 column 1 (char 0) Artefakt vom x'),
    ('Quelle ausgefallen: ungueltig ·', 'ungueltig', ''),
    ('Quelle ausgefallen: exit ·   ', 'exit', ''),
    ('keine Meldung', 'exit', '')])
def test_mutation_grund_hinter_quelle_ausgefallen_ist_nie_leer_wenn_er_gelten_soll(pruefer, text, art, erwartet):
    assert pruefer.Probe.mut_grund(text, art) == erwartet


def test_mutation_last_nicht_auswertbar_steht_mit_grund_da_nie_als_bestanden(pruefer):
    p = pruefer.Probe.__new__(pruefer.Probe)
    echt = {'messung': {'rate_delta': {'core': 3, 'graphql': 0, 'search': 0}}}
    p.ergebnisse = {}
    r = p.mut_last(echt)
    assert r['ok'] is False and 'nicht gelaufen' in r['nicht_auswertbar'] and r['anteil_e20'] == {'core': 3, 'graphql': 0, 'search': 0}
    p.ergebnisse = {'P-gh-Last': {'status': 'nicht auswertbar', 'grund': 'gh-Quellen nicht ok: halte'}}
    assert 'halte' in p.mut_last(echt)['nicht_auswertbar']
    p.ergebnisse = {'P-gh-Last': {'status': 'bestanden', 'messung': {'core': 9, 'graphql': 1, 'search': 0}}}
    r = p.mut_last(echt)
    assert r['ok'] is True and 'nicht_auswertbar' not in r and r['gesamtlauf'] == {'core': 9, 'graphql': 1, 'search': 0}


def test_w21_ro_meld_nachgeholt_wartet_auf_detail_stempel(pruefer):
    """W21-A2: M2 ersetzt ro_meld_nachgeholt; hier laeuft die echte Methode."""
    class Detail:
        def __init__(self):
            self.neuladungen = 0
            self.geschlossen = False

        def goto(self, url, **kwargs):
            assert url == 'http://attrappe/ro_meld-detail'
            assert kwargs == {'wait_until': 'load', 'timeout': pruefer.V2 * 1000}

        def reload(self, **kwargs):
            assert kwargs == {'wait_until': 'load', 'timeout': pruefer.V2 * 1000}
            self.neuladungen += 1

        def locator(self, sel):
            # W14 E7: derselbe Nachgeholt-Bestand am neuen nativen Termin-Ort.
            assert sel in ('#p-ro_meld', '#p-ro_meld .rm-termin[data-liste="nachgeholt"] > p')
            return self

        def wait_for(self, **kwargs):
            assert kwargs == {'state': 'attached', 'timeout': pruefer.V2 * 1000}

        def get_attribute(self, name):
            assert name == 'data-erzeugt'
            return 'neu' if self.neuladungen >= 2 else 'alt'

        def evaluate_all(self, js):
            assert 'textContent.trim()' in js
            return ['neuer Fall'] if self.neuladungen >= 2 else ['voriger Fall']

        def close(self):
            self.geschlossen = True

    detail = Detail()

    def locator(sel):
        assert sel == '#p-ro_meld'
        def stempel(name):
            assert name == 'data-erzeugt'
            return 'neu'
        return SimpleNamespace(get_attribute=stempel)

    page = SimpleNamespace(url='http://attrappe/uebersicht', locator=locator,
                           context=SimpleNamespace(browser=SimpleNamespace(new_page=lambda: detail)))
    assert pruefer.Probe.ro_meld_nachgeholt(page) == ['neuer Fall']
    assert detail.neuladungen == 2
    assert detail.geschlossen


def test_w21_routinen_laden_wartet_auf_alle_stempel(pruefer, monkeypatch):
    """W21-A2: M2-Attrappe unten ersetzt den Waiter, erzwingt keinen Versatz."""
    ladungen = []
    gelesen = []

    def locator(sel):
        def stempel(name):
            assert name == 'data-erzeugt'
            gelesen.append(sel)
            return 'neu' if sel == '#p-ro_alle' or len(ladungen) >= 3 else 'alt'
        return SimpleNamespace(get_attribute=stempel)

    p = pruefer.Probe.__new__(pruefer.Probe)
    page = SimpleNamespace(locator=locator)
    monkeypatch.setattr(p, 'laden', lambda seite: ladungen.append(seite))
    p.routinen_laden(page, {'erzeugt_um': 'neu'})
    assert len(ladungen) == 3
    assert set(gelesen) == {'#p-ro_alle', '#p-ro_meld', '#p-ro_nachholen'}
    assert all(page.locator(sel).get_attribute('data-erzeugt') == 'neu'
               for sel in ('#p-ro_alle', '#p-ro_meld', '#p-ro_nachholen'))


@pytest.mark.parametrize('defekt', ['keiner', 'zeit', 'grund', 'fehlt', 'aussen_zeit', 'aussen_grund', 'takt', 'haenger_falsch', 'fall_fehlt', 'fall_falsch',
    'unbewertbar', 'unbewertbar_ohne_grund', 'unbewertbar_mit_zahl',
    'orca_bestand_fehlend', 'aussen_bestand_fehlend', 'orca_nicht_aufrufbar',
    'liste_daten_falsch', 'liste_dom_falsch', 'liste_daten_fehlt', 'liste_dom_doppelt',
    *['dom_' + z for z in ('puenktlich', 'nachgeholt', 'uebersprungen', 'fehlgeschlagen', 'nicht_messbar')],
    'dom_unvollstaendig_falsche_zahl', 'statisch_schreib', 'statisch_schwelle'])
def test_p_routinen_vergleicht_zeiten_grund_und_vollstaendigkeit(pruefer, monkeypatch, tmp_path, defekt):
    """M2: Ein intern stimmiger DOM darf eine falsche Quellen-Uebersetzung nicht bestaetigen."""
    p = _routinen_vergleich_messen(pruefer, monkeypatch, tmp_path, defekt)
    erwartet = ('nicht auswertbar' if defekt == 'orca_nicht_aufrufbar' else
                # P10: Harte Proben bestanden, Betriebsnachweise bleiben offen.
                'unvollständig' if defekt in ('keiner', 'unbewertbar') else 'verfehlt')
    assert p.ergebnisse['P-Routinen']['status'] == erwartet
    if defekt == 'unbewertbar':
        assert p.ergebnisse['P-Routinen']['messung']['zaehlung_unabhaengig']['puenktlich'] == 1


def test_wertung_routinen_echte_offen_meldungen_unvollstaendig(pruefer, monkeypatch, tmp_path):
    """P10: Echte routinen()-Befunde statt des alten synthetischen (d)-Praefixes.

    Faengt Praefix-Drift fuer (h/i), (j/m), (n), nicht kuenftige andere Pruefungen.
    """
    p = _routinen_vergleich_messen(pruefer, monkeypatch, tmp_path, 'keiner')
    r = p.ergebnisse['P-Routinen']
    befunde = r['messbefunde']
    assert len(befunde) == 3
    for kennung, befund in zip(('(h/i)', '(j/m)', '(n)'), befunde):
        assert kennung in befund
        assert pruefer.wertung(True, [befund]) == dict(
            status='unvollständig', komplett=False, messbefunde=[befund])
        assert pruefer.wertung(False, [befund])['status'] == 'verfehlt'
    assert pruefer.wertung(True, befunde)['status'] == 'unvollständig'
    assert r['status'] == 'unvollständig'
    # Andere Pruefungen ohne explizite P-Routinen-Zuordnung bleiben unveraendert.
    for befund in ('Offen: andere Pruefung', 'Messweg fehlt: andere Pruefung'):
        assert pruefer.wertung(True, [befund])['status'] == 'bestanden'


def _routinen_vergleich_messen(pruefer, monkeypatch, tmp_path, defekt):
    """Gemeinsamer echter routinen()-Pfad; Systemgrenzen bleiben lokal ersetzt."""
    import cockpit_quellen as cq
    import worker_tafel
    t = '2026-12-11T10:00:00+00:00'
    plan = dict(zeitzone='Europe/Berlin', routinen=[dict(
        routine='probe', cron='0 11 * * *', bot='chef', aktiv=True)], wachen=[])
    karte = dict(zustand='gelesen', grund=None, erreichbar=True,
        routinen=[dict(name='probe', nächster_lauf=t, kosten_usd_7d=None, termine=[dict(
            termin=t, start=t, zustand='puenktlich', ergebnis='gelungen', grund='gut', dauer_ms=1000)])],
        ausserhalb=dict(routinen=[dict(id='windows:x', welt='windows', name='x',
            takt_text='täglich', naechster_lauf=t, letzter_lauf=t, grund='gut', zustand='gelungen')]))
    # Weg 2 braucht mehr als einen Nachholtermin und jeden Zaehler:
    # auch ein einzelner falscher Eintrag hinter einem richtigen muss auffallen.
    for i, z in enumerate(('nachgeholt', 'nachgeholt', 'uebersprungen', 'fehlgeschlagen', 'nicht_messbar')):
        karte['routinen'][0]['termine'].insert(i, dict(
            termin=f'2026-12-10T0{i}:00:00+00:00', start=f'2026-12-10T0{i}:20:00+00:00',
            zustand=z, ergebnis='gelungen' if z == 'nachgeholt' else 'unbekannt',
            grund=None, dauer_ms=1000))
    unvollstaendig = defekt.startswith('unbewertbar') or defekt == 'dom_unvollstaendig_falsche_zahl'
    if unvollstaendig:
        karte['routinen'].append(dict(name='unlesbar', grund='Historie fehlt'))
    d, nachgeholt, _ = cq._routinen_karte(karte, plan)
    d['nachgeholt'] = list(nachgeholt)
    dom_liste = list(nachgeholt)
    if defekt == 'liste_daten_falsch':
        d['nachgeholt'][1] = d['nachgeholt'][1].replace('02:00', '03:00')
    elif defekt == 'liste_daten_fehlt':
        d['nachgeholt'].pop()
    elif defekt == 'liste_dom_falsch':
        dom_liste[1] = dom_liste[1].replace('02:00', '03:00')
    elif defekt == 'liste_dom_doppelt':
        dom_liste.append(dom_liste[0])
    if defekt == 'unbewertbar_ohne_grund':
        d['orca_grund'] = None
    elif defekt == 'unbewertbar_mit_zahl':
        d['nachholen_7d'] = dict(puenktlich=1, nachgeholt=0, uebersprungen=0,
                                fehlgeschlagen=0, nicht_messbar=0)
    if defekt == 'fehlt':
        d['alle_routinen'].pop(0)
        karte['routinen'].append(dict(karte['routinen'][0], name='zweite'))
    elif defekt in ('zeit', 'grund', 'aussen_zeit', 'aussen_grund', 'takt'):
        row = d['alle_routinen'][int(defekt.startswith('aussen'))]
        row[{'zeit': 'letzter_lauf', 'grund': 'grund', 'aussen_zeit': 'naechster_lauf',
             'aussen_grund': 'grund', 'takt': 'takt'}[defekt]] = 'falsch'
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel = tmp_path
    p.ergebnisse = {}
    p.ce = SimpleNamespace(schema_pruefen=lambda *a: None)
    monkeypatch.setattr(worker_tafel, 'zeitplan_lesen', lambda: plan)
    monkeypatch.setattr(p, 'aufruf', lambda args, *a: json.dumps(karte if 'routinen_karte' in args[1] else {}))
    def bestand():
        if defekt == 'orca_nicht_aufrufbar':
            raise OSError('orca nicht im PATH')
        return dict(orca=len(karte['routinen']) + (defekt == 'orca_bestand_fehlend'),
                    ausserhalb=['windows:x'] + (['windows:fehlt'] if defekt == 'aussen_bestand_fehlend' else []))
    monkeypatch.setattr(p, 'routinen_bestand', bestand, raising=False)
    monkeypatch.setattr(p, 'laden', lambda page: None)
    # Attrappen-Seite hat keinen Browser-Kontext: ro_alle-Zeilen direkt aus der Attrappe lesen.
    monkeypatch.setattr(p, 'ro_alle_zeilen', lambda page, js: page.locator('#p-ro_alle .detail-liste .dl-eintrag').evaluate_all(js), raising=False)
    monkeypatch.setattr(pruefer.Probe, 'ro_meld_nachgeholt', staticmethod(lambda page: page.locator('#p-ro_meld .rm-termin[data-liste="nachgeholt"] > p').evaluate_all('js')))
    monkeypatch.setattr(p, 'speichern', lambda *a: None)
    # M2 isoliert; M1/M4 haben eigene echte Prozess-/DOM-Tests.
    faelle = {k: {'ok': True} for k in pruefer.ROUTINEN_FAELLE}
    if defekt == 'fall_fehlt':
        faelle.pop('d7')
    elif defekt == 'fall_falsch':
        faelle['d7']['ok'] = False
    monkeypatch.setattr(p, 'routinen_faelle', lambda *a: faelle)
    monkeypatch.setattr(p, 'routinen_haenger', lambda *a: {'ok': defekt != 'haenger_falsch'}, raising=False)
    ziel = tmp_path / 'assets/daten/routinen.json'
    ziel.parent.mkdir(parents=True)
    ziel.write_text(json.dumps(dict(zustand='ok', daten=d)), encoding='utf-8')
    # W14 E7: gleiche zehn Datenfelder und sämtliche Defekte, neue Anzeige mit Wort/Ortszeit/Lückensatz.
    # Unabhängige Attrappenprojektion, nicht die geprüfte e7_zeilen_soll-Funktion aufrufen.
    from datetime import datetime
    def anzeigen(feld, wert):
        if wert is None:
            return 'Quelle liefert dazu nichts'
        if feld in ('naechster_lauf', 'letzter_lauf'):
            try:
                return datetime.fromisoformat(wert).astimezone().strftime('%d.%m.%Y %H:%M')
            except ValueError:
                return wert  # absichtlich ungültige Mutationsdaten unverändert, niemals als Erfolg ausgeben
        if feld == 'dauer_ms':
            return f'{wert // 1000} s'
        return {'nicht_messbar': 'nicht messbar'}.get(str(wert), str(wert)) if feld in ('zustand', 'ergebnis') else str(wert)
    felder = ('welt', 'name', 'takt', 'bot', 'zustand', 'ergebnis',
              'naechster_lauf', 'letzter_lauf', 'dauer_ms', 'grund')
    dom = [[anzeigen(f, r[f]) for f in felder] for r in d['alle_routinen']]
    counts = dict(puenktlich=1, nachgeholt=2, uebersprungen=1, fehlgeschlagen=1, nicht_messbar=1)
    if defekt.startswith('dom_') and defekt[4:] in counts:
        counts[defekt[4:]] += 1
    nachholen_text = ('Orca: offen 7 Tage: nicht messbar' if unvollstaendig else
        f'Orca: offen 7 Tage: {counts["puenktlich"]} pünktlich · {counts["nachgeholt"]} nachgeholt · '
        f'{counts["uebersprungen"]} übersprungen · {counts["fehlgeschlagen"]} fehlgeschlagen '
        f'(ohne ausstehende, laufende, ausgebliebene und {counts["nicht_messbar"]} nicht messbare Termine)')
    if defekt == 'dom_unvollstaendig_falsche_zahl':
        nachholen_text += ' · 0 nachgeholt'
    page = SimpleNamespace(locator=lambda selector: SimpleNamespace(
        evaluate_all=lambda js: (dom_liste if selector == '#p-ro_meld .rm-termin[data-liste="nachgeholt"] > p' else
            ['7 Tage:' + nachholen_text.split('7 Tage:', 1)[1]] if selector == '#p-ro_nachholen p' else dom),
        text_content=lambda: nachholen_text, inner_text=lambda: nachholen_text))
    if defekt.startswith('statisch_'):
        yml = (pruefer.ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
        zusatz = ('gh workflow run probe' if defekt == 'statisch_schreib' else
                  '{{ if gt (.JSON.Int "daten.nachholen_7d.fehlgeschlagen") 3 }}ks-fehler{{ end }}')
        yml = yml.replace('{{ if eq $id "ro_nachholen" }}',
                          '{{ if eq $id "ro_nachholen" }}' + zusatz)
        monkeypatch.setattr(p, 'routinen_statisch', lambda: pruefer.Probe.routinen_statisch(yml_text=yml), raising=False)
    p.routinen(page)
    return p


@pytest.mark.parametrize('mutation', ['keine', 'helfer_schreibt', 'quelle_faerbt', 'ro_alle_schreibt', 'ro_nachholen_faerbt'])
def test_p_routinen_statisch_zaehlt_schreibwege_und_zahlenschwellen(pruefer, mutation):
    quelle = (pruefer.ROOT / 'scripts/cockpit_quellen.py').read_text(encoding='utf-8')
    yml = (pruefer.ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
    if mutation == 'helfer_schreibt':
        quelle += '\n\ndef _routinen_mutation():\n    aufruf(["orca", "automations", "update", "probe"])\n'
    elif mutation == 'quelle_faerbt':
        quelle += '\n\ndef _routinen_mutation(zustand):\n    return "rot" if zustand > 3 else "gruen"\n'
    elif mutation == 'ro_alle_schreibt':
        yml = yml.replace('{{ if eq $id "ro_alle" }}', '{{ if eq $id "ro_alle" }}Start-ScheduledTask')
    elif mutation == 'ro_nachholen_faerbt':
        yml = yml.replace('{{ if eq $id "ro_nachholen" }}', '{{ if eq $id "ro_nachholen" }}{{ if gt (.JSON.Int "daten.nachholen_7d.fehlgeschlagen") 3 }}ks-fehler{{ end }}')
    r = pruefer.Probe.routinen_statisch(yml_text=yml, quelle_text=quelle)
    assert r['ok'] is (mutation == 'keine')
    assert r['treffer'] == len(r['schreibmuster']) + len(r['schwellen'])
    assert (r['treffer'] == 0) is (mutation == 'keine')
    assert set(r['bausteine']) == {'ro_alle', 'ro_nachholen'}
    assert '_routinen_karte' in r['funktionen']


def _e16_worker_ort(tmp_path, monkeypatch):
    import shutil
    papier = tmp_path / 'papier'
    shutil.copytree(Path(__file__).resolve().parent / 'fixtures/worker_vorlagen', papier)
    monkeypatch.setenv('REPO_ROOT', str(papier))
    monkeypatch.setenv('KS_PAPIER_ROOT', str(papier))
    return papier


def test_p_routinen_ersatzskripte_und_folgefenster_echter_dom(pruefer, monkeypatch, tmp_path):
    """M4/M6: echte Naht und Glance/Edge; danach P-145/P-Esc im selben Lauf.

    V1: Kindprozesse sind hier das Pruefziel; nur Tafel/Orca-Systemgrenzen
    werden eingefroren. V3: Timeout-Mechanik kurz, 90-s-Messung separat.
    """
    # E16: eigener Papier-Ort auch fuer Karten-Kinder; niemals echte Werkstatt lesen.
    _e16_worker_ort(tmp_path, monkeypatch)
    from playwright.sync_api import sync_playwright
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import worker_tafel
    from test_cockpit_seite import glance_starten
    karte = dict(zustand='gelesen', grund=None, erreichbar=True,
        routinen=[dict(name=worker_tafel.zeitplan_lesen()['routinen'][0]['routine'],
            nächster_lauf=None, kosten_usd_7d=None, termine=[dict(
                termin='2026-12-10T10:00:00Z', start='2026-12-10T10:00:00Z',
                zustand='puenktlich', ergebnis='gelungen', grund=None, dauer_ms=1000)])],
        ausserhalb=dict(routinen=[]))
    tafel = dict(gesamt_ampel='gruen', handlung=[], ausgeblieben=[], verspaetet_offen=[],
                 verspaetet_offen_termine=[], laeuft=[], routinen=[], faelle=[])
    d = dict(cq._routinen_karte(karte, worker_tafel.zeitplan_lesen())[0],
             gesamt_ampel='gruen', handlungsbedarf=[], anzahl_routinen=0,
             ausgeblieben=[], verspaetet_offen=[], nachgeholt=[], laeuft=[], routinen=[], faelle=[])
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel = tmp_path
    p.ce = ce
    p.env = dict(os.environ, KS_COCKPIT_ORDNER=str(tmp_path), PYTHONIOENCODING='utf-8')
    p.ergebnisse = {}
    monkeypatch.setattr(p, 'speichern', lambda *a: None)
    monkeypatch.setattr(pruefer, 'KARTE_ZEIT_S', 1)
    echt = p.aufruf
    def aufruf(args, *a):
        if args[1] == 'scripts/routinen_karte.py':
            return json.dumps(karte)
        if args[1] == 'scripts/worker_tafel.py':
            return json.dumps(tafel)
        if args[1] == 'scripts/cockpit_erzeuger.py':
            return ''  # Huelle der festen Karte liegt schon im Probe-Ort.
        return echt(args, *a)
    monkeypatch.setattr(p, 'aufruf', aufruf)
    monkeypatch.setattr(p, 'routinen_bestand', lambda: dict(orca=1, ausserhalb=[]), raising=False)
    with glance_starten(tmp_path, True, port=8081):
        pfad = tmp_path / 'assets/daten/routinen.json'
        h = json.loads(pfad.read_text(encoding='utf-8'))
        h['daten'] = d
        ce.json_schreiben(pfad, h)
        original = pfad.read_bytes()
        with sync_playwright() as pw:
            with pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'], headless=True) as browser:
                page = browser.new_page()
                p.routinen_laden(page, h)
                p.routinen(page)
                r = p.ergebnisse['P-Routinen']
                assert r['status'] == 'bestanden', {
                    'faelle': {k: v for k, v in r['messung']['faelle'].items() if not v['ok']},
                    'haenger': r['messung']['haenger'], 'voll': r['messung']['vollstaendigkeit']}
                assert len(r['messung']['faelle']) == 16
                assert all(f['ok'] for f in r['messung']['faelle'].values())
                assert pfad.read_bytes() == original
                p.fenster_chips(page, p.huellen())
                assert p.ergebnisse['P-145']['status'] == 'bestanden'
                assert p.ergebnisse['P-Esc']['status'] == 'bestanden'


@pytest.mark.parametrize('falsche_zuordnung', [False, True])
def test_p_routinen_ueberlappende_laeufe_durch_kartenprozess_erkennt_falsche_zuordnung(
        pruefer, monkeypatch, tmp_path, falsche_zuordnung):
    """M21: vorhandene Quellenprobe faehrt nicht die P-Routinen-Prozessnaht.

    V1: Kartenprozess und echtes Glance-Rendering sind hier das Pruefziel.
    Fehler: die Probe bestaetigt einen fremden Termin derselben Routine.
    """
    from playwright.sync_api import sync_playwright
    import cockpit_erzeuger as ce
    from test_cockpit_seite import glance_starten
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel = tmp_path
    monkeypatch.setattr(p, 'speichern', lambda *a: None)
    def sammeln(quelle, cmd, ordner):
        h = ce.sammeln_quelle(quelle, cmd, ordner)
        if ordner.name == 'd2-ueberlappung' and falsche_zuordnung:
            # Mutant nach echtem Karten-/Quellenprozess: Daten und DOM stimmen
            # intern ueberein, aber der Erfolg ist dem falschen Termin zugeordnet.
            d = h['daten']
            d['nachgeholt'] = [s.replace('12-10 12:00', '12-10 11:00') for s in d['nachgeholt']]
            d['verspaetet_offen'] = [s.replace('frueher', 'spaeter') for s in d['verspaetet_offen']]
        return h
    p.ce = SimpleNamespace(sammeln_quelle=sammeln)
    tafel = dict(gesamt_ampel='gruen', handlung=[], ausgeblieben=[], verspaetet_offen=[],
                 verspaetet_offen_termine=[], laeuft=[], routinen=[], faelle=[])
    with glance_starten(tmp_path, True, port=8081):
        with sync_playwright() as pw:
            with pw.chromium.launch(executable_path=os.environ['KS_COCKPIT_BROWSER'], headless=True) as browser:
                r = p.routinen_faelle(browser.new_page(), tafel)
    assert 'd2-ueberlappung' in r, 'P-Routinen muss den Karten-Ueberlappungsfall selbst fahren'
    fall = r['d2-ueberlappung']
    assert fall['ok'] is (not falsche_zuordnung), fall
    if not falsche_zuordnung:
        d = fall['huelle']['daten']
        assert len(d['nachgeholt']) == 1 and '12-10 12:00' in d['nachgeholt'][0]
        assert d['verspaetet_offen'] == ['' + d['alle_routinen'][0]['name'] + ' · frueher verspaetet']
        assert d['gesamt_ampel'] == 'gelb'
        assert fall['weg2']['ok']
    script = (tmp_path / 'e21-faelle/d2-ueberlappung/karte.py').read_text(encoding='utf-8')
    assert 'termine_bewerten' in script and 'scheduledFor' in script


@pytest.mark.parametrize('modus', ['ok', 'orca_fehlt', 'orca_exit', 'inventar_defekt'])
def test_p_routinen_bestand_liest_orca_und_ausseninventar_unabhaengig(pruefer, monkeypatch, tmp_path, modus):
    """M16: Rohbestand statt der moeglicherweise schon unvollstaendigen Karte."""
    import worker_automationen
    inventar = tmp_path / 'docs/worker/routinen_ausserhalb.json'
    inventar.parent.mkdir(parents=True)
    inventar.write_text(json.dumps(None if modus == 'inventar_defekt' else
        [dict(id='windows:x'), dict(id='github:y')]), encoding='utf-8')
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(tmp_path))
    neben = tmp_path / 'neben'
    (neben / 'docs/worker').mkdir(parents=True)
    (neben / 'docs/worker/routinen_ausserhalb.json').write_text('[{"id":"falsch"}]', encoding='utf-8')
    monkeypatch.setattr(pruefer, 'ROOT', neben)
    aufrufe = []
    def orca(args):
        aufrufe.append(args)
        if modus == 'orca_fehlt':
            from worker_ablage import WorkerFehler
            raise WorkerFehler('`orca` nicht im PATH gefunden')
        if modus == 'orca_exit':
            return 1, '', 'Orca nicht aufrufbar'
        return 0, json.dumps(dict(ok=True, result=dict(automations=[dict(name='eins'), dict(name='zwei')]))), ''
    monkeypatch.setattr(worker_automationen, 'orca_lauf', orca)
    p = pruefer.Probe.__new__(pruefer.Probe)
    if modus == 'ok':
        assert p.routinen_bestand() == dict(orca=2, ausserhalb=['windows:x', 'github:y'])
    else:
        with pytest.raises(ValueError, match='Vollstaendigkeit nicht messbar'):
            p.routinen_bestand()
    assert aufrufe == [['automations', 'list', '--json']]


# Naechster: test_p_routinen_bestand_liest_orca_und_ausseninventar_unabhaengig,
# dort Bestandsinventar, hier Zeitplan-Namen. Plan U1 Beispiel 3:
# „benutzt jedes der vier die Fassung aus der Werkstatt“.
def test_routine_namen_liest_am_auftragsort(pruefer, tmp_path, monkeypatch):
    for name in ('werkstatt', 'neben'):
        p = tmp_path / name / 'docs/worker/zeitplan.json'
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({'routinen': [{'routine': name}]}), encoding='utf-8')
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(tmp_path / 'werkstatt'))
    monkeypatch.setattr(pruefer, 'ROOT', tmp_path / 'neben')
    assert pruefer.routine_namen() == {'werkstatt'}


# Naechster: test_routine_namen_liest_am_auftragsort hat eine lesbare Werkstatt.
# Plan U1 Leser | „WorkerFehler wird im Bestand zu „Vollstaendigkeit nicht messbar““.
def test_routine_namen_meldet_fehlende_werkstatt_als_nicht_messbar(pruefer, tmp_path, monkeypatch):
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(tmp_path / 'fehlt'))
    with pytest.raises(ValueError, match='Vollstaendigkeit nicht messbar'):
        pruefer.routine_namen()
    # Auch ein echter Aufrufer darf keinen WorkerFehler nach aussen lassen.
    with pytest.raises(ValueError, match='Vollstaendigkeit nicht messbar'):
        pruefer.ampel_text('HANDLUNGSBEDARF\n')


def test_wertung_offene_harte_routinenfaelle_nie_bestanden(pruefer):
    assert pruefer.wertung(True, ['Offen: P-Routinen (d1-d5/d7)'])['status'] != 'bestanden'


def test_p_routinen_haenger_echter_kindprozess_mit_enkel(pruefer, monkeypatch, tmp_path):
    """V1-Abweichung: die Prozessgrenze ist das Pruefziel, nicht als Timeout-Exception fingieren."""
    # E16: eigener Papier-Ort auch fuer Karten-Kinder; niemals echte Werkstatt lesen.
    _e16_worker_ort(tmp_path, monkeypatch)
    import cockpit_erzeuger as ce
    p = pruefer.Probe.__new__(pruefer.Probe)
    p.ziel = tmp_path
    p.env = dict(os.environ, KS_COCKPIT_ORDNER=str(tmp_path), PYTHONIOENCODING='utf-8')
    p.ce = ce
    monkeypatch.setattr(p, 'speichern', lambda *a: None)
    # V3: nur der pytest setzt kurz; P-Routinen verwendet unveraendert V27 = 90 s.
    monkeypatch.setattr(pruefer, 'KARTE_ZEIT_S', 1, raising=False)
    tafel = dict(gesamt_ampel='gelb', handlung=[], ausgeblieben=['fehlt'],
        verspaetet_offen=[], verspaetet_offen_termine=[], laeuft=[], routinen=[], faelle=[])
    page = SimpleNamespace(locator=lambda s: SimpleNamespace(
        get_attribute=lambda attr: json.loads((tmp_path / 'assets/daten/routinen.json').read_text(
            encoding='utf-8'))['erzeugt_um'], text_content=lambda:
        'Karte nicht lesbar · ' + json.loads((tmp_path / 'assets/daten/routinen.json').read_text(
            encoding='utf-8'))['daten']['orca_grund']))
    monkeypatch.setattr(p, 'laden', lambda page: None)
    ziel = tmp_path / 'assets/daten/routinen.json'
    ziel.parent.mkdir(parents=True)
    import cockpit_quellen as cq
    import worker_tafel
    neu = cq._routinen_karte(dict(zustand='gelesen', grund=None, erreichbar=True,
        routinen=[], ausserhalb=dict(routinen=[])), worker_tafel.zeitplan_lesen())[0]
    original_daten = dict(neu, gesamt_ampel='gelb', handlungsbedarf=[], anzahl_routinen=0,
        ausgeblieben=['fehlt'], verspaetet_offen=[], nachgeholt=[], laeuft=[], routinen=[], faelle=[])
    original = json.dumps(dict(schema=1, quelle='routinen', erzeugt_um='2026-12-10T10:00:00Z',
        versuch_um='2026-12-10T10:00:00Z', zustand='ok', dauer_s=0.1, fehler=None,
        daten=original_daten)).encode('utf-8')
    ziel.write_bytes(original)
    for _ in range(2):  # M14: derselbe Probe-Ort, Alt-PID/Stoppsignal duerfen nicht wirken.
        result = p.routinen_haenger(page, tafel)
        assert ziel.read_bytes() == original, 'M6: Folgepruefungen muessen dieselbe Huelle sehen'
        assert result['ok'], result
        assert result['grenze_s'] == 1 and result['dauer_s'] >= 1
        assert result['enkel_nach_abbruch'] in ('lebt', 'tot')
        assert result['huelle']['zustand'] == 'ok'
        assert result['huelle']['daten']['ausgeblieben'] == ['fehlt']
    assert len(list(tmp_path.glob('e21-haenger/*/enkel.pid'))) == 2


def test_cockpit_skript_selektor_trifft_versioniertes_skript(pruefer):
    """Audit-Einwand #2818: Belegwert cockpit_skript darf nach ?v=<hash> nicht still 0 werden."""
    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    html = '<html><head><script src="/assets/cockpit.js?v=abc123def456" defer></script></head><body></body></html>'
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.set_content(html)
            assert page.locator(pruefer.COCKPIT_SKRIPT_SELEKTOR).count() == 1
        finally:
            br.close()


# W10.1 (Ticket #3119, Hans-Go G1 2026-12-15, Kommentar 7718144775): Tests zu Wartenden Laeufen
# und herzschlag-stau entfielen mit dem abgeschalteten Workflow ks-herzschlag; Abmeldung im Commit-Trailer.


def test_e15_prueft_wiedervorlagen_mit_herkunftszahlen(pruefer, tmp_path):
    """Code-Review cr-2fb4ec16057a-1ca29ae-1: Herkunftszahlen stehen im Kopf und werden dort geprüft.

    Nächster: test_w8_detailseiten_vollstaendig_generisch (parks_nach_quelle leer);
    nur neu: der Prüfer erwartet die Zahlen als Listenzeilen und meldet die richtige Seite als falsch, oder er lässt
    sie ganz aus und eine fehlende Kopfzahl bleibt unbemerkt. Grenze: Fixture-Daten, echte Seiten wv_tab und wv_kpi.
    """
    from contextlib import contextmanager
    from playwright.sync_api import sync_playwright
    import cockpit_erzeuger as ce
    from test_cockpit_seite import glance_starten
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    if not browser:
        pytest.skip('bewusst: Echter Browser nur mit explizitem KS_COCKPIT_BROWSER')
    herkunft = {'bauplan': 31, 'ticket': 33, 'register': 35}
    with glance_starten(tmp_path / 'glance', True) as (url, ziel):
        huellen = {p.stem: json.loads(p.read_text(encoding='utf-8'))
                   for p in (ziel / 'assets/daten').glob('*.json') if p.stem != 'index'}
        huellen['wiedervorlagen']['daten']['parks_nach_quelle'] = dict(herkunft)
        ce.json_schreiben(ziel / 'assets/daten/wiedervorlagen.json', huellen['wiedervorlagen'])
        probe = pruefer.Probe.__new__(pruefer.Probe)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                page = br.new_page()
                page.goto(url + '/uebersicht')
                seiten = {'wv_tab'}  # E13: Kopfzahlen der bleibenden Seite, keine Dublette.
                gut = probe.detailseiten_vollstaendig(page, huellen, kennungen=seiten)
                # E13: nur wv_tab bleibt, alle Herkunftszahlen und Mutationen bleiben geprüft.
                assert len(gut) == 1 and all(b['ok'] for b in gut.values()), gut
                original = probe.detailseite
                unbemerkt = []
                for quelle in herkunft:
                    @contextmanager
                    def ohne_zahl(start, ident, quelle=quelle):
                        with original(start, ident) as detail:
                            feld = detail.locator(f'.detail-kopf [data-feld="daten.parks_nach_quelle.{quelle}"]')
                            assert feld.count() == 1, f'Testaufbau: Kopfzahl {quelle} auf {ident}'
                            feld.evaluate('n => n.remove()')
                            yield detail
                    probe.detailseite = ohne_zahl
                    befunde = probe.detailseiten_vollstaendig(page, huellen, kennungen=seiten)
                    unbemerkt += [f'{slug}: {quelle}' for slug, b in befunde.items() if b['ok']]
                assert not unbemerkt, f'fehlende Kopfzahl nicht gemeldet: {unbemerkt}'
            finally:
                br.close()


def test_pruefer_meldet_ausfall_statt_abzubrechen(pruefer, tmp_path):
    """Beispiel 8, „die Zahl der Einträge gleicht der Quelle“: Ausfall auf nur einer Seite heißt „ungleich“.

    Nächster: test_e5d_pruefer_meldet_quellausfall (andere Quelle) und in test_cockpit_detail_w14
    test_e8_/test_e9_pruefer_liest_neue_seiten (fehlender oder veränderter Eintrag);
    nur neu: der Prüfer bricht mit KeyError, TypeError o. Ä. ab oder meldet „gleich“, wenn die Seite „Bestand nicht
    ermittelt“ zeigt und die Quelle Daten hat oder umgekehrt.
    Grenze: E7-, E8- und E9-Seiten; K3 (detailseiten_vollstaendig), P-Test, P-Ampel-Seitenvergleich, Mutations-Trend.
    """
    import re

    import cockpit_quellen as cq
    import test_cockpit_detail_w14 as w14
    import test_cockpit_seite as bestand

    pe = pruefer
    seiten = (*w14.E7_SEITEN, *w14.E8_SEITEN, *w14.E9_SEITEN)
    maengel = []

    def probieren(fall, vergleich, gleich=False):
        """Führt einen Vergleich aus; eine Ausnahme oder das falsche Urteil wird gesammelt, nie abgebrochen."""
        try:
            urteil = vergleich()
        except Exception as exc:  # genau das ist der gesuchte Fehler; Art und Text gehören in die Meldung
            maengel.append(f'{fall}: Ausnahme {type(exc).__name__}: {str(exc)[:90]}')
            return
        if urteil is not gleich:
            maengel.append(f'{fall}: Urteil {urteil!r} statt {"gleich" if gleich else "ungleich"}')

    with w14._vorlage(w14.ECHTE_VORLAGE), bestand.glance_starten(tmp_path / 'lauf', True) as (url, ziel):
        lesen = {s: ziel / f'assets/daten/{s}.json' for s in
                 ('routinen', 'graph', 'mutation_trend', 'tests_quarantaene', 'tests_ci', 'system', 'hooks_skripte',
                  'modelle', 'leistung')}
        leistung = json.loads(lesen['leistung'].read_bytes())['daten']
        voll = {'routinen': w14._e7_routinen(), 'graph': w14._e7_graph(), **w14._e8_alle_daten(),
                'hooks_skripte': w14._e9_hs(), 'modelle': w14._e9_modelle(),
                'leistung': dict(leistung, ziele=w14._e9_ziele())}
        quelle_je = {p['slug']: p['columns'][0]['widgets'][0]['url'].rsplit('/', 1)[-1].removesuffix('.json')
                     for p in bestand.config_lesen()['pages'] if p['slug'].endswith('-detail')}
        felder = {s: f for s, (_, f) in w14._w14_quellen().items()}

        def schreiben(daten_null):
            """Alle Quellen mit Daten oder mit `daten: null`; gibt die Hüllen zurück, wenn die Seiten sie zeigen."""
            erzeugt = bestand.datetime.now(bestand.timezone.utc).isoformat()
            huellen = {}
            for quelle, daten in voll.items():
                huelle = json.loads(lesen[quelle].read_bytes())
                huelle.update(erzeugt_um=erzeugt, zustand='ausgefallen' if daten_null else 'ok',
                              fehler='Abruf gescheitert' if daten_null else None,
                              daten=None if daten_null else daten)
                if quelle == 'tests_quarantaene':
                    for k in ('defekte_anzahl', 'defekte_zeilen', 'hinweise'):
                        huelle.pop(k, None)
                    w14._e8_huellenfelder(huelle, None if daten_null else daten)
                bestand.ce.json_schreiben(lesen[quelle], huelle)
                huellen[quelle] = huelle
            for slug in seiten:
                bestand.warte_auf(w14._mit_stand(url, slug, erzeugt), f'{slug}: Stand nicht übernommen')
            return huellen

        def ohne_daten(huellen, slug, art):
            """Quelle ohne Bestand, wie ihn ein alter oder fremder Datenstand mit Zustand „ok“ liefern kann."""
            quelle = quelle_je[slug]
            h = dict(huellen[quelle])
            h['daten'] = None if art == 'daten null' else {
                k: v for k, v in h['daten'].items() if k not in felder[slug]}
            return {**huellen, quelle: h}

        probe = object.__new__(pe.Probe)
        probe.ziel, probe.ce, probe.cq = ziel, bestand.ce, cq
        probe.laden = lambda p: p.goto(url + '/uebersicht', wait_until='networkidle')
        probe.ci_alter = lambda page, erwartet: {'ok': True}  # wartet sonst bis zu zwei Minuten auf die Uhr
        urteile = {}
        # Nur das Urteil wird gelesen; der echte Weg schriebe eine Belegdatei in den Prüfer-Ausgabeort.
        probe.ergebnis = lambda k, hart, messung, *rest: urteile.__setitem__(k, bool(hart))
        # „nicht auswertbar“ (Quelle ausgefallen) ist kein „gleich“; wie oben ohne Belegdatei.
        probe.offen = lambda k, grund: probe.ergebnisse.__setitem__(k, {'status': 'nicht auswertbar'})

        def k3(page, huellen, slug):
            ident = slug.removesuffix('-detail')
            return probe.detailseiten_vollstaendig(page, huellen, kennungen={ident})[slug]['ok']

        def mut(page, huelle):
            zeilen = {}
            for z in voll['mutation_trend']['ziele']:
                alt = z['aelter']
                zeilen[z['ziel']] = ([[r['datum'], r['commit'], r['status'],
                    *['–' if r[k] is None else str(r[k]) for k in
                      ('mutanten', 'getoetet', 'ueberlebt', 'zeitueberschreitung', 'fehler')],
                    r['quote_text'], r['delta_text'], f'{r["dauer_s"]:.0f}'] for r in z['eintraege']], alt)
            return probe.mut_vergleich(zeilen, probe.mut_dom(page, huelle, schreiben=False))['ok']

        def p_test(page, huellen, ci, anzahl):
            urteile.clear()
            probe.ergebnisse = {'P-Z2': {}, 'P-Ampel': {}}
            # Ein Rohlauf, weil ci_auswahl eine leere Liste ablehnt; gezählt wird weiter `ci` (ci_parse ersetzt).
            roh = {'beginn_epoch': 0, 'tests_ci': '[{"conclusion": "success", "createdAt": "2026-01-01T00:00:00Z"}]',
                   'quarantaene': ''.join(f'zeile {i}\n' for i in range(anzahl))}
            original = cq.ci_parse
            cq.ci_parse = lambda _: ci
            try:
                probe.vergleich(page, roh, dict(roh), huellen)
            finally:
                cq.ci_parse = original
            return urteile['P-Test'] if 'P-Test' in urteile else probe.ergebnisse['P-Test']['status'] == 'gleich'

        listen = {k: [pe.norm(e['text'] if k == 'handlungsbedarf' else e) for e in voll['routinen'][k]]
                  for k in ('handlungsbedarf', 'ausgeblieben', 'verspaetet_offen', 'laeuft')}

        def ampel(page):
            return pe.ampel_dom_gleich(listen, probe.vollstaendige_fakten(page, 'ro_meld'))[0]

        ci = voll['tests_ci']
        anzahl = len(voll['tests_quarantaene']['datei_zeilen']) + len(voll['tests_quarantaene']['test_zeilen'])
        ci_leer = {'zaehlung': dict.fromkeys(ci['zaehlung'], 0), 'laeufe': [], 'letzter_aussagekraeftiger': None}
        with w14._browser() as page:
            page.set_default_timeout(pe.V2 * 1000)

            def start():
                page.goto(url + '/uebersicht', wait_until='networkidle')

            # 1. Seite mit Daten: Kontrolle (gleich), dann dieselbe Seite gegen eine Quelle ohne Bestand.
            huellen = schreiben(False)
            start()
            for slug in seiten:
                probieren(f'K3 {slug} Kontrolle', lambda s=slug: k3(page, huellen, s), gleich=True)
                for art in ('daten null', 'Listenfeld fehlt'):
                    probieren(f'K3 {slug} Seite mit Daten, Quelle {art}',
                              lambda s=slug, a=art: k3(page, ohne_daten(huellen, s, a), s))
            probieren('P-Test Kontrolle', lambda: p_test(page, huellen, ci, anzahl), gleich=True)
            probieren('P-Ampel ro_meld Kontrolle', lambda: ampel(page), gleich=True)
            probieren('Mutations-Trend Kontrolle', lambda: mut(page, huellen['mutation_trend']), gleich=True)
            probieren('P-Test CI-Seite mit Daten, Quelle ohne Läufe', lambda: p_test(page, huellen, ci_leer, anzahl))
            probieren('P-Test CI-Seite mit letztem Lauf, Quelle ohne',
                      lambda: p_test(page, huellen, dict(ci, letzter_aussagekraeftiger=None), anzahl))
            aus = dict(huellen['tests_quarantaene'], zustand='ausgefallen', daten=None)
            probieren('P-Test Seite mit Daten, Quarantäne-Quelle ausgefallen',
                      lambda: p_test(page, {**huellen, 'tests_quarantaene': aus}, ci, anzahl))

            # 2. CI-Seite ohne letzten Lauf, Quelle mit: die zweite Kreuzung.
            voll['tests_ci'] = dict(ci, letzter_aussagekraeftiger=None)
            huellen = schreiben(False)
            start()
            mit = dict(huellen['tests_ci'], daten=ci)
            probieren('P-Test CI-Seite ohne letzten Lauf, Quelle mit',
                      lambda: p_test(page, {**huellen, 'tests_ci': mit}, ci, anzahl))
            voll['tests_ci'] = ci

            # 3. Seite „Bestand nicht ermittelt“, Quelle mit Daten.
            voll_huellen = schreiben(False)
            schreiben(True)
            start()
            for slug in seiten:
                dom = w14._e4_dom(type('Ort', (), {'url': url}), slug)
                assert 'Bestand nicht ermittelt' in w14._glatt(dom), f'Testaufbau: {slug} ohne den Ausfall-Satz'
                probieren(f'K3 {slug} Seite ohne Bestand, Quelle mit Daten',
                          lambda s=slug: k3(page, voll_huellen, s))
            probieren('P-Test Seiten ohne Bestand, Quellen mit Daten',
                      lambda: p_test(page, voll_huellen, ci, anzahl))
            probieren('P-Ampel ro_meld Seite ohne Bestand', lambda: ampel(page))
            aus = json.loads(lesen['mutation_trend'].read_bytes())
            probieren('Mutations-Trend Seite ohne Bestand', lambda: mut(page, aus))
    maengel = [re.sub(r'\s+', ' ', m) for m in maengel]
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


def test_z5_leitstand_schreibaufruf(pruefer, tmp_path):
    """W18: ohne die dritte Datei in der Python-Prüfung bliebe ein Schreibaufruf der Quelle unsichtbar."""
    (tmp_path / 'tools/cockpit').mkdir(parents=True)
    s = tmp_path / 'scripts'; s.mkdir()
    for name in ('cockpit_erzeuger.py', 'cockpit_quellen.py', 'cockpit_review_bot.py'):
        (s / name).write_text('', encoding='utf-8')
    (s / 'cockpit_leitstand.py').write_text("args = ['gh', 'api', '-X', 'PUT', pfad]", encoding='utf-8')
    funde = pruefer.z5_funde(tmp_path)['python']
    assert len(funde) == 1 and 'cockpit_leitstand.py:1:' in funde[0]
