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


@pytest.fixture
def pruefer():
    spec = importlib.util.spec_from_file_location('cockpit_pruefen_e15',
        Path(__file__).resolve().parents[1] / 'tools/cockpit/pruefen_e15.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ampel_fall_ist_nie_gruen_und_minuten_driften_nicht(pruefer, monkeypatch):
    monkeypatch.setattr(pruefer, 'routine_namen', lambda: {'aufraeumen', 'suche', 'foo'})
    text = 'HANDLUNGSBEDARF\naufraeumen · kennung: A · seit gestern\nFall bearbeitet? Schließen mit `python scripts/worker_tafel.py fall-erledigt ROUTINE\nAUSGEBLIEBEN\nsuche · letzter Lauf gestern · fällig heute\naufraeumen · letzter Lauf gestern · bericht · Exit 0\nRest-Risiko: Ende'
    a = pruefer.ampel_text(text)
    assert a == {'ampel':'gelb','listen':{'handlungsbedarf':['aufraeumen · kennung: A · seit gestern'],
        'ausgeblieben':['suche · letzter Lauf gestern · fällig heute'],'verspaetet':[],'laeuft':[]}}
    assert pruefer.ampel_text('HANDLUNGSBEDARF\nfoo · FEHLER · defekt')['ampel'] == 'rot'
    assert pruefer.ampel_text('HANDLUNGSBEDARF\nfoo · gestartet, kein Ergebnis · seit 10 min ohne Ablage-Zeile') == pruefer.ampel_text('HANDLUNGSBEDARF\nfoo · gestartet, kein Ergebnis · seit 11 min ohne Ablage-Zeile')
    assert pruefer.ampel_text('Kein Handlungsbedarf, nichts ausgeblieben.\nLÄUFT\nfoo · läuft · Start jetzt')['ampel'] == 'gruen'


def test_fensterzahl_folgt_daten_ohne_145er_limit(pruefer):
    h = {}
    for q,k in pruefer.LISTEN:
        h.setdefault(q,{'daten':{}})['daten'][k] = list(range(30))
    assert pruefer.fenster_erwartet(h) == 306
    h['tickets']['daten']['zuletzt'].append({})
    assert pruefer.fenster_erwartet(h) == 307
    del h['tickets']['daten']['zuletzt']
    with pytest.raises(KeyError):
        pruefer.fenster_erwartet(h)
    h['tickets']['daten'] = None
    with pytest.raises(ValueError, match='nicht auswertbar: tickets'):
        pruefer.fenster_erwartet(h)


def test_bauch_nicht_hart_rot_aber_nicht_komplett(pruefer):
    assert pruefer.wertung(True,[]) == {'status':'bestanden','komplett':True,'messbefunde':[]}
    assert pruefer.wertung(True,['6 s']) == {'status':'bestanden','komplett':False,'messbefunde':['6 s']}
    assert pruefer.wertung(False,[])['status'] == 'verfehlt'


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
    a = {'halte': '', 'wartende': '[]', 'wiedervorlagen': json.dumps({'eintraege': []}),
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
    teile = [{'id': str(i), 'bereich': str(i % 12), 'fehlt': platzhalter and i == 0} for i in range(57)]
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
          'ausgeblieben': [], 'verspaetet': [], 'laeuft': []}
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
    html += '<div id="ks-ampel">Gesamt-Ampel: ROT</div><section id="p-ro_meld"><div class="facts">'
    html += feld('Handlungsbedarf', '<ul><li>'+dl(ro['handlungsbedarf'][0])+'</li></ul>')
    html += ''.join(feld(t, '<ul><li>Keine Einträge.</li></ul>') for t in ['Ausgeblieben','Verspätet','Läuft'])
    html += '</div></section><section id="p-te_ci"><div class="facts">'
    html += feld('Zehn Läufe (V12)', dl(ci['zaehlung']))
    html += feld('Jüngster abgeschlossener nicht übersprungener Lauf', dl(ci['letzter_aussagekraeftiger']))
    html += feld('Läufe und Links', '<ul><li>'+dl(ci['laeufe'][0])+'</li></ul>')
    html += '</div></section><section id="p-te_quar"></section>'
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            page = br.new_page()
            page.set_content(html)
            page.locator('#p-te_ci,#p-te_quar').evaluate_all('ns=>ns.forEach(n=>n.dataset.erzeugt=new Date().toISOString())')
            if mutation == 'zusatz':
                page.evaluate('document.querySelector("#p-ro_meld .facts > div:last-child ul").innerHTML="<li>fremder Eintrag</li>"')
            elif mutation == 'falsche_liste':
                page.evaluate('''() => {const fs=document.querySelectorAll('#p-ro_meld .facts > div');
                    fs[1].querySelector('ul').innerHTML='<li>job · FEHLER · kaputt</li>';
                    fs[0].querySelector('ul').innerHTML='<li>Keine Einträge.</li>';}''')
            elif mutation == 'fehlt':
                page.evaluate('document.querySelector("#p-ro_meld dl dd:last-child").textContent="anderer Text"')
            elif mutation.startswith('ci_'):
                key = {'ci_ergebnis':'ergebnis','ci_zeit':'zeit','ci_url':'url','ci_letzter':'titel'}[mutation]
                feld_index = 1 if mutation == 'ci_letzter' else 2
                page.locator('#p-te_ci .facts > div').nth(feld_index).evaluate('''(n,key)=>{
                    const dt=[...n.querySelectorAll('dt')].find(t=>t.textContent===key);
                    dt.nextElementSibling.textContent='FALSCH';}''', key)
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
    p.ziel, p.belege = tmp_path / 'probe', tmp_path / 'belege'
    p.ergebnisse = {'P-Z2': {}, 'P-Ampel': {}}
    def verboten(*args):
        raise AssertionError('P-Test darf sein Zähl-Soll nicht aus dem Produkt-Parser bilden')
    monkeypatch.setattr(cq, 'quarantaene_parse', verboten)
    zeilen = [{'pfad': 'a.py', 'grund': 'kaputt', 'wieder_rein_wenn': 'repariert'}]
    quar = {'liste_geaendert': None, 'datei_zeilen': zeilen, 'test_zeilen': []}
    ci = cq.ci_parse([])
    a = {'tests_ci': '[]', 'quarantaene':
         '  # Kommentar\n\n a.py | kaputt | repariert\n  ' + extra + '\n'}
    h = {'tests_ci': {'zustand': 'ok', 'daten': ci}, 'tests_quarantaene': {
        'zustand': 'ok', 'daten': quar, 'defekte_anzahl': defekte}}
    fakten = {'Zehn Läufe (V12)': {'objekt': {k: str(v) for k, v in ci['zaehlung'].items()}},
              'Jüngster abgeschlossener nicht übersprungener Lauf': {'wert': 'Quelle liefert dazu nichts'},
              'Läufe und Links': {'texte': [], 'zeilen': []}}
    monkeypatch.setattr(p, 'fakten', lambda *args: fakten)
    def locator(selector):
        if selector == '#p-te_ci,#p-te_quar':
            return SimpleNamespace(evaluate_all=lambda _: [1, 1])
        if selector == '#p-te_quar .ks-fehler':
            return SimpleNamespace(all_text_contents=lambda: [
                f'Quarantäne unvollständig: {defekte} defekte Zeilen.'] if sichtbar else [])
        assert selector == '.mdl[id^="m-q-"] .mdl-body > dl.kv'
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
    assert len(aufrufe) == 1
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
              'ausgeblieben': [], 'verspaetet': [], 'laeuft': []}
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


@pytest.mark.parametrize('folge', ['go-nachpruefung · FEHLER · Beispiel',
                                  'AUSGEBLIEBEN', 'VERSPÄTET', 'LÄUFT', 'HANDLUNGSBEDARF'])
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


def test_z5_liste_aller_gelesenen_knopfe_und_unbekannter_laut(pruefer, tmp_path):
    f = pruefer.z5_funde(pruefer.ROOT)
    assert len(f['schaltflaechen']) == 6
    assert not f['schaltflaechen_mit_wirkung']
    assert all(r['handler'] and ':' in r['fundstelle'] and r['einordnung'] for r in f['schaltflaechen'])
    d = tmp_path / 'tools/cockpit'; d.mkdir(parents=True)
    s = tmp_path / 'scripts'; s.mkdir()
    for name in ('cockpit_erzeuger.py', 'cockpit_quellen.py'):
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
    snap = {'rot': True, 'text': 'Grundstellung nicht lesbar', 'hinweis': 'Grundstellung nicht lesbar',
            'alter': 0, 'letzte': 0}
    if mutation == 'alt':
        snap['text'] += ' Grundstellung: an'
    elif mutation == 'alter':
        snap['alter'] = 1
    elif mutation == 'nicht_rot':
        snap['rot'] = False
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
    snap = {'rot': True, 'text': 'Grundstellung nicht lesbar', 'hinweis': 'Grundstellung nicht lesbar',
            'alter': 0, 'letzte': 0}
    def tafel(_):
        if timeout or len(aufrufe) == 1:
            return dict(snap, rot=False, text='Grundstellung: an', hinweis=None)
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
             'ausgeblieben': [], 'verspaetet': [], 'laeuft': []}
    fakten = {titel: {'texte': [], 'zeilen': []} for titel in
              ('Handlungsbedarf', 'Ausgeblieben', 'Verspätet', 'Läuft')}
    fakten['Handlungsbedarf']['zeilen'] = [{'art': 'bericht', 'text': text}]
    monkeypatch.setattr(p, 'fakten', lambda *args: fakten)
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
    """Probe-Hülle ohne echtes gh: Runner-Lesung und `herzschlag.py lage` sind Attrappen."""
    import herzschlag as hz
    import worker_runner as wr
    monkeypatch.setattr(hz, '_protokoll_pfad', lambda: tmp_path / 'herzschlag.jsonl')
    monkeypatch.setattr(wr.Leser, 'liste', lambda self, pfad, feld, **kw: [
        {'name': 'ks-herzschlag', 'status': 'online', 'busy': True, 'labels': [{'name': 'ks-herzschlag'}]}])
    monkeypatch.setattr(pruefer.subprocess, 'run', lambda *a, **k: lage)
    return pruefer.Probe.__new__(pruefer.Probe)


@pytest.mark.parametrize('lage', [
    SimpleNamespace(returncode=1, stdout='', stderr='FEHLER: gh run list endet mit 1'),
    SimpleNamespace(returncode=0, stdout='Protokoll: x (noch keine Zeilen)\n', stderr=''),
])
def test_herz_vergleich_ohne_auswertbare_lage_zeile_ist_nie_null_und_nie_uebereinstimmung(pruefer, tmp_path, monkeypatch, lage):
    p = _herz_probe(pruefer, tmp_path, monkeypatch, lage)
    wert = p.herz_unabhaengig()
    assert wert['wartend'] is None and wert['lage_grund'] and 'lage' in wert['lage_grund']
    assert wert['runner'] == [('ks-herzschlag', 'online', True)]


def test_herz_lage_keine_ist_null_und_mit_zeile_wird_das_aelteste_createdat_gelesen(pruefer, tmp_path, monkeypatch):
    p = _herz_probe(pruefer, tmp_path, monkeypatch, SimpleNamespace(returncode=0, stderr='', stdout='Wartende Laeufe: keine\n'))
    assert p.herz_unabhaengig()['wartend'] == 0
    lage = SimpleNamespace(returncode=0, stderr='', stdout=(
        'Wartende Laeufe: 2 (hoechstens 100 je Abruf angezeigt)\n'
        '  5.0 h | 2000-01-01T00:00:00Z | u\n  1.0 h | 2000-01-01T04:00:00Z | u\n'))
    wert = _herz_probe(pruefer, tmp_path, monkeypatch, lage).herz_unabhaengig()
    assert wert['wartend'] == 2 and wert['aeltester_s'] > 20 * 365 * 24 * 3600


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
    assert w['zaehlung'] == {'gesendet': 2, 'eigen': 1, 'gefiltert': 1, 'keine_sitzung': 0, 'unzugestellt': 0, 'fehler': 0, 'sonstige': 1}
    assert w['versand'] == (jetzt - timedelta(hours=1)).timestamp() and w['verzug'] == 10 and w['letzter'] == (jetzt - timedelta(hours=0.5)).timestamp()


def test_herz_fallliste_deckt_jeden_planfall_und_jeder_name_steht_im_werkzeug(pruefer):
    """Plan §8 P-Herzschlag: d, d2, d3, d4a/b/c, d5, d7, d8 mit allen Unterfällen, e; jeder Fallname existiert als Quelltext."""
    plan = {'d', 'd2', 'd3', 'd4a', 'd4b', 'd4c', 'd5', 'd7', 'd8-1', 'd8-2', 'd8-2b', 'd8-2c', 'd8-2c2', 'd8-2c3', 'd8-2c4',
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
    yml = (pruefer.ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
    quelle = (pruefer.ROOT / 'scripts/cockpit_quellen.py').read_text(encoding='utf-8')
    gefaerbt = yml.replace('<p>Kein Tor, kein Zielwert; ein', '<p class="ks-fehler">Kein Tor, kein Zielwert; ein', 1)
    assert gefaerbt != yml and pruefer.Probe.mut_statisch(yml_text=gefaerbt)['faerbung'] == ['ks-fehler']
    schwelle = yml.replace('{{ if gt (.Int "aelter") 0 }}', '{{ if gt (.JSON.Float "daten.quote") 1 }}{{ end }}{{ if gt (.Int "aelter") 0 }}', 1)
    assert pruefer.Probe.mut_statisch(yml_text=schwelle)['schwellen']
    schreib = quelle.replace('MUTATION_ARTEFAKT = "mutation-trend"', 'MUTATION_ARTEFAKT = "mutation-trend"\nX = "--method"', 1)
    assert pruefer.Probe.mut_statisch(quelle_text=schreib)['schreibmuster'] == ['--method']
    with pytest.raises(ValueError, match='Baustein'):
        pruefer.Probe.mut_statisch(yml_text=yml.replace('eq $id "te_mut"', 'eq $id "te_xyz"'))


def test_treue_zaehlt_57_teile_nach_e20(pruefer):
    assert "12 Bereiche, 57 Teile" == pruefer.PRUEFPLAN['P-Treue'][0]
    assert pruefer.PRUEFPLAN['P-Chip'][0].startswith('57 Chips')


def test_mutation_arbeit_rest_wertet_nur_eigene_reste_fremde_werden_gemeldet(pruefer, tmp_path):
    """Audit-Lauf: ein Rest der Quelle `graph` im selben Probe-Ordner darf E20 nicht verfehlen lassen, ein eigener Rest muss es."""
    assert pruefer.Probe.mut_arbeit_rest(tmp_path / 'fehlt') == ([], [])
    (tmp_path / 'graph-1-abc').mkdir()
    assert pruefer.Probe.mut_arbeit_rest(tmp_path) == ([], ['graph-1-abc'])
    (tmp_path / 'mutation_trend-2-xyz').mkdir()
    assert pruefer.Probe.mut_arbeit_rest(tmp_path) == (['mutation_trend-2-xyz'], ['graph-1-abc'])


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
