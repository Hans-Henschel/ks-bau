"""E19 §11.9: Ablage, echte Sammlerhülle und Glance-Rendering; kein Fremdnetz.

Alle IDs beziehen sich auf §11.9 des W3-Plans, nicht auf Quellen-Beispiele als
Ersatz für den Konsumenten. Fängt nicht: echten Takt, Edge oder Actions-Lauf.
Nächste Bestandstests: Quellen-Beispiele 1–4 prüfen nur den Produzenten;
Seiten-Muster te_mut prüfen eine andere Quelle, nicht diese Feldzuordnung.
T-MH-14: test_index_laufende_und_parallele_grenze prüft den Pool, nicht die
600-s-Reserve. T-MH-S4 treibt die echte JS-Uhr mit festem DOM/Uhr, keinen Browser.
E19c (§11.14.8, Tabelle „Bestandstests gegen A3“): T-MH-21 rollen-Fälle → T-MH-31,
T-MH-S6 → T-MH-S15, T-MH-S7 gestrichen (Text-Fassung abgelöst), T-MH-S11 (Bestand) → T-MH-S17.
"""
import ast
import inspect
import io
import json
import math
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import ablage_zustand as az
import cockpit_erzeuger as ce
import cockpit_quellen as cq
import modell_hinweise as mh
import pytest
import yaml
from start_hilfe import verborgen_kwargs
from test_cockpit_seite import (
    ERWARTETE_FELDER,
    IDS,
    NACH_ENTWURF,
    Seite,
    config_lesen,
    http,
    kachel_html,
    teile,
    warte_auf,
)
from test_cockpit_seite import (
    glance as _glance,
)

# Bestehende te_mut/ro_herz-Glance-Fixture, gleicher isolierter Ausgabeort.
glance = _glance

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="T-MH-S4 prüft die echte JS-Uhrfunktion aus cockpit.js mit node, T-MH-13 nutzt echte Quellprozesse (cockpit_quellen.py als Kindprozess), S2/S3/S6 rendern mit der echten Glance-Instanz; eine Attrappe fängt diese Fehler nicht.",
    zustaendig="#2818",
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'tools/cockpit/glance.yml'
VORBEHALT = ('Fassungen und Aufgaben nicht herausgerechnet. Auswahl-Verzerrung: '
             'nur beanstandete Fälle, verschiedene Aufgaben; Vorschlag zum Hinsehen, kein Urteil.')


def beispiel():
    a = {'art': 'abfall', 'modell': 'modell-a', 'rolle': 'pruefer-audit',
         'engine_rolle': 'pruefer', 'aufgabenart': 'audit', 'k': 12, 'n': 40, 'von': .18, 'bis': .45,
         'gegen': [{'modell': 'modell-b', 'quote': .75, 'von': .60, 'bis': .86, 'n': 40}]}
    b = {'art': 'heraus', 'modell': 'modell-b', 'rolle': 'pruefer-audit',
         'engine_rolle': 'pruefer', 'aufgabenart': 'audit', 'k': 30, 'n': 40, 'von': .60, 'bis': .86,
         'gegen': [{'modell': 'modell-a', 'quote': .30, 'von': .18, 'bis': .45, 'n': 40}]}
    return {'lauf_um': '2026-12-04T05:30:12+00:00', 'stand': '2026-12-04',
            'von': '2026-11-07', 'bis': '2026-12-04', 'min_faelle': 30, 'hinweise': [a, b]}


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    p = Path(az.pfad(mh.DATEI))
    p.parent.mkdir(exist_ok=True)
    return p


def zellen_aus_hinweisen(e):
    zellen = {}
    for h in e['hinweise']:
        basis = {k: h[k] for k in ('rolle', 'aufgabenart')}
        basis['engine_rolle'] = h.get('engine_rolle', 'pruefer')
        for m in [h, *h['gegen']]:
            if 'modell' not in m:
                continue  # Defekt-Fixture T-MH-06 muss bis zur echten Schema-Prüfung gelangen.
            k = m.get('k', round(m.get('quote', 0) * m['n']))
            key = h['rolle'], h['aufgabenart'], m['modell']
            zellen.setdefault(key, {**basis, **{f: m[f] for f in ('modell', 'n', 'von', 'bis')}, 'k': k})
    return [zellen[key] for key in sorted(zellen)]


def ablegen(p, e):
    if 'zellen' not in e:
        e = {**e, 'zellen': zellen_aus_hinweisen(e)}
    p.write_text(json.dumps({'schema': 1, 'eintraege': e}), encoding='utf-8')


def lesen():
    aus, err = io.StringIO(), io.StringIO()
    with redirect_stdout(aus), redirect_stderr(err):
        code = cq.main(['modell_hinweise'])
    if code:
        return code, 'exit', err.getvalue()
    try:
        daten = json.loads(aus.getvalue())
        ce.schema_pruefen('modell_hinweise', daten)
    except (ValueError, KeyError, TypeError) as exc:
        return code, 'ungueltig', str(exc) + err.getvalue()
    return code, 'ok', daten


def test_T_MH_25_a3(ablage):
    ablegen(ablage, beispiel())
    d = cq.modell_hinweise()
    assert 'gruppen' in d, 'A3: Quelle liefert noch keine Modell-Gruppen'
    assert len(d['gruppen']) == 1
    ms = d['gruppen'][0]['modelle']
    assert [(m['modell'], m['prozent'], m['farbe'], m['stark_in'], m['schwach_in']) for m in ms] == [
        ('modell-b', 75, 'staerker', 1, 0), ('modell-a', 30, 'schwaecher', 0, 1)]


def test_T_MH_26_a3(ablage):
    e = beispiel()
    e['zellen'] = zellen_aus_hinweisen(e)
    for name, k, n in [('klein', 0, 12), ('einzel', 1, 1)]:
        e['zellen'].append({**e['zellen'][0], 'modell': name, 'k': k, 'n': n, 'von': 0, 'bis': 1})
    ablegen(ablage, e)
    d = cq.modell_hinweise()
    assert 'gruppen' in d
    ms = d['gruppen'][0]['modelle']
    assert [(m['zu_wenig'], m['farbe']) for m in ms if m['modell'] in {'klein', 'einzel'}] == [(True, 'ohne')] * 2
    assert d['anzahl_modelle'] == 4 and d['anzahl_paare'] == 1
    assert d['kennzahlen'] == {'rollen': 1, 'spanne_von': 30, 'spanne_bis': 75,
                              'achse_ab': 20, 'achse_ab_detail': 0, 'zu_wenig': 2}


def test_T_MH_27_a3(ablage):
    e = beispiel()
    h = deepcopy(e['hinweise'][1])
    h.update(modell='mitte', k=20, von=.4, bis=.6)
    e['hinweise'].append(h)
    e['hinweise'][0]['gegen'].append({'modell': 'mitte', 'quote': .5, 'n': 40, 'von': .4, 'bis': .6})
    h['art'] = 'abfall'
    h['gegen'] = [deepcopy(e['hinweise'][0]['gegen'][0])]
    # Mitte ist gegen B schwächer; gegen A stärker.
    e['hinweise'].append({**deepcopy(h), 'art': 'heraus', 'gegen': deepcopy(e['hinweise'][1]['gegen'])})
    e['zellen'] = zellen_aus_hinweisen(e)
    e['zellen'].append({**e['zellen'][0], 'modell': 'grau', 'k': 20, 'von': .4, 'bis': .6})
    ablegen(ablage, e)
    d = cq.modell_hinweise()
    assert 'gruppen' in d
    assert {m['modell']: m['farbe'] for m in d['gruppen'][0]['modelle']} == {
        'modell-a': 'schwaecher', 'modell-b': 'staerker', 'mitte': 'je_paar', 'grau': 'ohne'}


def test_T_MH_28_a3(ablage):
    test_T_MH_24_quote_nicht_paarzahl(ablage)
    test_T_MH_23_rollen_extrema(ablage)
    e = {**beispiel(), 'hinweise': []}
    e['zellen'] = [{**zellen_aus_hinweisen(beispiel())[0], 'modell': name,
                    'k': k, 'n': n, 'von': 0, 'bis': 1}
                   for name, k, n in [('z', 944, 1000), ('a', 942, 1000), ('b', 944, 1000)]]
    ablegen(ablage, e)
    assert [m['modell'] for m in cq.modell_hinweise()['gruppen'][0]['modelle']] == ['b', 'z', 'a']


@pytest.mark.parametrize('k,n,anfang', [(60,100,50), (63,100,60), (619,1000,60),
    (90,100,80), (100,100,90), (0,100,0)])
def test_T_MH_29_a3(ablage, k, n, anfang):
    z = zellen_aus_hinweisen(beispiel())[0]
    e = {**beispiel(), 'hinweise': [], 'zellen': [
        {**z, 'k': k, 'n': n, 'von': 0, 'bis': 1},
        {**z, 'rolle': 'treue', 'k': 100, 'n': 100, 'von': .9, 'bis': 1}]}
    ablegen(ablage, e)
    d = cq.modell_hinweise()
    assert 'kennzahlen' in d
    assert d['kennzahlen']['achse_ab'] == anfang
    assert (k/n*100-anfang)/(100-anfang) > 0 if k else anfang == 0


@pytest.mark.parametrize('fall', ['ohne', 'fehlt', 'k', 'n'])
def test_T_MH_30_a3(ablage, fall):
    e = beispiel()
    if fall != 'ohne':
        e['zellen'] = zellen_aus_hinweisen(e)
        if fall == 'fehlt':
            e['zellen'].pop()
        else:
            e['zellen'][0][fall] += 1
    ablage.write_text(json.dumps({'schema': 1, 'eintraege': e}), encoding='utf-8')
    assert lesen()[1] == 'ungueltig'
    if fall == 'ohne':
        assert 'keine zellen' in lesen()[2]


@pytest.mark.parametrize('fall', ['anzahl', 'summe', 'k', 'von', 'bis', 'wenig', 'farbe',
    'doppelt', 'achse', 'achse_falsch', 'tipp', 'stark', 'schwach'])
def test_T_MH_31_a3(ablage, fall):
    ablegen(ablage, beispiel())
    d = cq.modell_hinweise()
    assert 'gruppen' in d
    g, m = d['gruppen'][0], d['gruppen'][0]['modelle'][0]
    if fall == 'anzahl': d['anzahl_modelle'] += 1
    elif fall == 'summe': g['anzahl_paare'] += 1
    elif fall == 'k': m['k'] = m['n'] + 1
    elif fall == 'von': m['von'] = .99
    elif fall == 'bis': m['bis'] = .01
    elif fall == 'wenig': m['zu_wenig'] = True
    elif fall == 'farbe':
        # Unter 30: grau ist Pflicht, auch bei sonst plausiblen Zahlen.
        e = {**beispiel(), 'hinweise': [], 'zellen': [
            {**zellen_aus_hinweisen(beispiel())[0], 'n': 12, 'k': 6, 'von': 0, 'bis': 1}]}
        ablegen(ablage, e)
        d = cq.modell_hinweise()
        d['gruppen'][0]['modelle'][0]['farbe'] = 'staerker'
    elif fall == 'doppelt': g['modelle'].append(deepcopy(m)); d['anzahl_modelle'] += 1
    elif fall == 'achse': d['kennzahlen']['achse_ab'] = 23
    elif fall == 'achse_falsch': d['kennzahlen']['achse_ab'] = 0
    elif fall == 'tipp': m['tipp'] = ' '
    elif fall == 'stark': m['stark_in'] += 1
    else: m['schwach_in'] += 1
    with pytest.raises(ValueError):
        ce.schema_pruefen('modell_hinweise', d)


def test_T_MH_32_a3(ablage, tmp_path):
    test_T_MH_22_zwei_takte(ablage, tmp_path)


def test_T_MH_01_zuordnung(ablage):
    ablegen(ablage, beispiel())
    code, art, d = lesen()
    assert (code, art, d['anzahl'], d['lauf_um']) == (0, 'ok', 2, beispiel()['lauf_um'])
    assert [(h['richtung'], h['modell'], h['treffer'], h['gegen']) for h in d['hinweise']] == [
        ('faellt_ab', 'modell-a', '30 % [18–45] n=40', [{'modell': 'modell-b', 'treffer': '75 % [60–86] n=40', 'n': 40}]),
        ('ragt_heraus', 'modell-b', '75 % [60–86] n=40', [{'modell': 'modell-a', 'treffer': '30 % [18–45] n=40', 'n': 40}])]


def test_T_MH_02_leer(ablage):
    ablegen(ablage, {**beispiel(), 'hinweise': []})
    code, art, d = lesen()
    assert (code, art, d['anzahl'], d['hinweise']) == (0, 'ok', 0, [])


def test_meldung_fehlende_datei_nennt_aufgabe(ablage):
    code, art, text = lesen()
    assert (code, art) == (1, 'exit')
    assert 'modell_hinweise.json fehlt' in text
    assert 'die tägliche Aufgabe KS-Modell-Hinweise' in text
    assert 'ks-modell-hinweise' not in text


def test_T_MH_03_fehlt(ablage):
    code, art, text = lesen()
    assert (code, art) == (1, 'exit')
    assert 'modell_hinweise.json fehlt' in text


@pytest.mark.parametrize('roh', ['kein JSON', '{"schema":1,', '{"schema":2,"eintraege":{}}'])
def test_T_MH_04_kaputt(ablage, roh):
    ablage.write_text(roh, encoding='utf-8')
    assert lesen()[1] == 'ungueltig'
    assert 'modell_hinweise.json' in lesen()[2]


@pytest.mark.parametrize('zeit', [None, '2026-12-04T05:30:12'])
def test_T_MH_05_laufzeit(ablage, zeit):
    e = beispiel()
    if zeit is None:
        e.pop('lauf_um')
    else:
        e['lauf_um'] = zeit
    ablegen(ablage, e)
    assert lesen()[1] == 'ungueltig'


@pytest.mark.parametrize('fall', ['art', 'pflicht', 'k', 'n', 'gegen', 'typ'])
def test_T_MH_06_unglaubwuerdig(ablage, fall):
    e = beispiel()
    h = e['hinweise'][0]
    if fall == 'art':
        h['art'] = 'unbekannt'
    elif fall == 'pflicht':
        h.pop('modell')
    elif fall == 'k':
        h['k'] = h['n'] + 1
    elif fall == 'n':
        h['n'] = e['min_faelle'] - 1
    elif fall == 'typ':
        h['k'] = True
    else:
        h['gegen'] = []
    ablegen(ablage, e)
    assert lesen()[1] == 'ungueltig'


def test_T_MH_07_reihenfolge_nur_lesen(ablage):
    e = beispiel()
    e['hinweise'].reverse()
    e['hinweise'][0]['gegen'] *= 2
    e['hinweise'][0]['gegen'][0] = {**e['hinweise'][0]['gegen'][0], 'modell': 'zuerst'}
    ablegen(ablage, e)
    vorher = ablage.read_bytes(), ablage.stat().st_mtime_ns
    d = cq.modell_hinweise()
    assert [h['modell'] for h in d['hinweise']] == [h['modell'] for h in e['hinweise']]
    assert [[g['modell'] for g in h['gegen']] for h in d['hinweise']] == [[g['modell'] for g in h['gegen']] for h in e['hinweise']]
    assert (ablage.read_bytes(), ablage.stat().st_mtime_ns) == vorher


@pytest.mark.parametrize('feld,wert', [('anzahl', 3), ('von', '2026-12-05')])
def test_T_MH_08_teilzahlen(ablage, feld, wert):
    ablegen(ablage, beispiel())
    d = cq.modell_hinweise()
    d[feld] = wert
    with pytest.raises(ValueError):
        ce.schema_pruefen('modell_hinweise', d)


def test_T_MH_09_wortlaut(ablage):
    e = beispiel()
    ablegen(ablage, e)
    d = cq.modell_hinweise()
    for h, roh in zip(d['hinweise'], e['hinweise'], strict=True):
        assert h['treffer'] == mh._quote({**roh, 'quote': roh['k'] / roh['n']})
    assert VORBEHALT in CONFIG.read_text(encoding='utf-8')
    assert VORBEHALT in mh._zeilen(e, {'modell-a', 'modell-b'}, 'pruefer', '[gegencheck]')[0]


def test_T_MH_10_keine_schreib_netznamen():
    baum = ast.parse(inspect.getsource(cq.modell_hinweise))
    namen = {n.id for n in ast.walk(baum) if isinstance(n, ast.Name)}
    namen |= {n.attr for n in ast.walk(baum) if isinstance(n, ast.Attribute)}
    assert not {'schreibe', 'aendere', 'open', 'subprocess', 'gh', 'urllib', 'requests'} & namen
    assert not any(n.startswith('write_') for n in namen)


def test_T_MH_11_registrierung():
    assert ce.QUELLEN.count('modell_hinweise') == 1
    assert list(ce.SCHEMATA).count('modell_hinweise') == 1
    assert list(cq.LESER).count('modell_hinweise') == 1
    # AST statt Import des ausführlichen Browser-Prüfers: keine sys.path-Nebenwirkung.
    baum = ast.parse((ROOT / 'tools/cockpit/pruefen_e15.py').read_text(encoding='utf-8'))
    kein_gh = next(ast.literal_eval(n.value) for n in ast.walk(baum) if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'KEIN_GH' for t in n.targets))
    assert kein_gh.count('modell_hinweise') == 1
    assert set(ce.QUELLEN) == set(ce.SCHEMATA) - {'test', 'tafel'}


def grosse_form():
    # 45 Zellen, vier Rollen, 21 mit n >= 30 (D3); 21 Hinweise / 40 Gegen-Einträge.
    # Synthetische Inhalte, keine Behauptung einer echten Daten-/Browser-Abnahme.
    e = beispiel()
    vorlage = e['hinweise'][0]
    e['hinweise'] = []
    for i in range(5):
        gegen = [{**vorlage['gegen'][0], 'modell': f'oben-{j}'} for j in range(8)]
        stuecke = [gegen[:1], gegen[1:2], gegen[2:4], gegen[4:6], gegen[6:]] if i == 0 else [gegen[j:j+2] for j in range(0, 8, 2)]
        for stueck in stuecke:
            e['hinweise'].append({**deepcopy(vorlage), 'modell': f'unten-{i}', 'gegen': stueck})
    e['zellen'] = zellen_aus_hinweisen(e)
    z = e['zellen'][0]
    for rolle, zahl in [('pruefer-plan', 3), ('kontra', 3), ('treue', 2)]:
        e['zellen'] += [{**z, 'rolle': rolle, 'modell': f'{rolle}-{i}'} for i in range(zahl)]
    for rolle in ('pruefer-audit', 'pruefer-plan', 'kontra', 'treue'):
        e['zellen'] += [{**z, 'rolle': rolle, 'modell': f'klein-{i}', 'n': 12, 'k': 6,
                         'von': .2, 'bis': .8} for i in range(6)]
    return e


def test_T_MH_12_groesse(ablage, capsys):
    ablegen(ablage, grosse_form())
    d = cq.modell_hinweise()
    ce.schema_pruefen('modell_hinweise', d)
    assert d['anzahl'] == 21
    assert sum(len(h['gegen']) for h in d['hinweise']) == 40
    groesse = len(json.dumps(d, ensure_ascii=False).encode('utf-8'))
    assert groesse < 64 * 1024  # §11.9, BAUCH-Messbefund, kein Produkt-Limit.
    print('T-MH-12 daten:', groesse, 'Byte')


def test_T_MH_13_letzte_gute_huelle(ablage, tmp_path):
    ziel = tmp_path / 'ausgabe'
    befehl = [sys.executable, str(ROOT / 'scripts/cockpit_quellen.py'), 'modell_hinweise']
    zeit = '2026-12-04T05:30:12+00:00'
    def takt(ort):
        return ce.sammeln_quelle('modell_hinweise', befehl, ort, uhr=lambda: zeit)
    erst = takt(tmp_path / 'erstlauf')
    assert erst['zustand'] == 'ausgefallen' and erst['fehler']['art'] == 'exit'
    assert erst['daten'] is None and erst['erzeugt_um'] is None
    ablegen(ablage, beispiel())
    gut = takt(ziel)
    assert gut['zustand'] == 'ok'
    ablage.rename(ablage.with_suffix('.weg'))
    for kaputt in (False, True):
        if kaputt:
            ablage.write_text('{', encoding='utf-8')
        h = takt(ziel)
        assert h['zustand'] == 'ausgefallen'
        assert h['fehler']['art'] == ('ungueltig' if kaputt else 'exit')
        assert (h['daten'], h['erzeugt_um']) == (gut['daten'], gut['erzeugt_um'])


def live_form():
    """§11.13 Beispiel 9/10: nachgebaute Form, 23 Hinweise / 44 Gegen-Einträge."""
    e = beispiel()
    e['hinweise'] = []
    gruppen = [
        ('pruefer-audit', ['claude-sonnet-5-5', 'gpt-6.1-sol', 'a/zwei', 'a/drei',
                          'a/vier', 'gpt-6-luna', 'a/sechs', 'a/sieben', 'a/acht'],
         [(106,106),(95,100),(94,100),(93,100),(92,100),(33,53),(80,100),(79,100),(78,100)],
         [(0,1),(1,2),(2,3),(3,4),(0,5),(0,6),(0,7),(0,8),(1,6),(2,7),(3,8),(1,5)]),
        ('pruefer-plan', ['claude-sonnet-5-5', 'commandcode/deepseek/deepseek-v4.1-flash',
                         'glm-5.3-flash', 'opencode-go/deepseek-v4.1-flash',
                         'gpt-6-luna', 'gpt-6.1-sol', 'gpt-6.1-terra', 'plan/acht'],
         [(40,40)]*4 + [(28,39),(90,100),(94,100),(93,100)],
         [(0,4),(1,4),(2,4),(3,4),(0,5),(1,5),(2,6),(3,7),(5,4)]),
        ('kontra', ['gpt-6.1-sol','gpt-6.1-terra'], [(40,40),(90,100)], [(0,1)])]
    for rolle, namen, zahlen, kanten in gruppen:
        for i, name in enumerate(namen):
            k, n = zahlen[i]
            for art in ('abfall', 'heraus'):
                andere = [a if art == 'abfall' else b for a,b in kanten
                          if (b if art == 'abfall' else a) == i]
                if andere:
                    e['hinweise'].append({'art': art, 'modell': name, 'rolle': rolle,
                        'engine_rolle': 'pruefer', 'aufgabenart': 'pruefung', 'k': k, 'n': n,
                        'von': k/n, 'bis': k/n, 'gegen': [{'modell': namen[j], 'quote': zahlen[j][0]/zahlen[j][1],
                        'n': zahlen[j][1], 'von': zahlen[j][0]/zahlen[j][1], 'bis': zahlen[j][0]/zahlen[j][1]} for j in andere]})
    return e


def test_T_MH_15_ein_paar(ablage):
    # Nächster T-MH-01 prüft Rohhinweise, nicht Entdoppelung/Z1.
    ablegen(ablage, beispiel())
    d = cq.modell_hinweise()
    assert d['anzahl_paare'] == 1
    p = d['paare'][0]
    assert (p['staerker']['modell'], p['schwaecher']['modell']) == ('modell-b','modell-a')
    assert p['satz'] == 'Audit-Prüfung: modell-b wurde öfter bestätigt als modell-a (75 % gegen 30 % bestätigte Funde).'


def test_T_MH_16_live_paare(ablage):
    # Nächster T-MH-12 misst Rohform-Größe, nicht rollenspezifische Paaridentität.
    e = live_form()
    assert len(e['hinweise']) == 23 and sum(len(h['gegen']) for h in e['hinweise']) == 44
    ablegen(ablage, e)
    d = cq.modell_hinweise()
    assert d['anzahl_paare'] == 22
    assert [sum(p['rolle'] == r for p in d['paare']) for r in ('pruefer-audit','pruefer-plan','kontra')] == [12,9,1]
    assert sum({p['staerker']['modell'],p['schwaecher']['modell']} == {'gpt-6-luna','gpt-6.1-sol'} for p in d['paare']) == 2


@pytest.mark.parametrize('fall', ['n', 'quote', 'doppelt'])
def test_T_MH_17_widerspruch(ablage, fall):
    # Nächster T-MH-06 prüft einzelne Zeilen, nicht zellübergreifende Konsistenz.
    e = beispiel()
    if fall == 'n':
        e['hinweise'][0]['gegen'][0]['n'] = 80
    elif fall == 'quote':
        e['hinweise'][0]['gegen'][0]['quote'] = .751
    else:
        e['hinweise'].append(dict(deepcopy(e['hinweise'][0]), k=13))
    ablegen(ablage, e)
    assert lesen()[1] == 'ungueltig'
    assert lesen()[2]


def test_T_MH_18_namen_rundung(ablage):
    # Nächster T-MH-09 prüft _quote, nicht Kollisionen oder gleiche Rundung.
    e = beispiel()
    a,b = e['hinweise']
    for h, name, k in [(a,'commandcode/deepseek/deepseek-v4.1-flash',941),
                       (b,'opencode-go/deepseek-v4.1-flash',944)]:
        h.update(modell=name,k=k,n=1000,von=.9,bis=.99)
    for h,g in [(a,b),(b,a)]:
        h['gegen'] = [{'modell': g['modell'], 'quote': g['k']/g['n'], 'n': g['n'], 'von': .9, 'bis': .99}]
    ablegen(ablage,e)
    d = cq.modell_hinweise()
    p = d['paare'][0]
    # K3: eindeutiger Anbieter/Endteil ersetzt den unnötigen mittleren Pfadteil.
    assert p['staerker']['kurz'] == b['modell'] and p['schwaecher']['kurz'] == 'commandcode/deepseek-v4.1-flash'
    assert '94.4 % gegen 94.1 %' in p['satz']
    assert [m['prozent'] for m in d['gruppen'][0]['modelle']] == [94.4, 94.1]
    a['modell'], b['modell'] = 'weg/eindeutig-a', 'weg/eindeutig-b'
    a['gegen'][0]['modell'], b['gegen'][0]['modell'] = b['modell'], a['modell']
    ablegen(ablage,e)
    p = cq.modell_hinweise()['paare'][0]
    assert p['staerker']['kurz'] == 'eindeutig-b' and p['schwaecher']['kurz'] == 'eindeutig-a'


@pytest.mark.parametrize('roh,wort', [('pruefer-audit','Audit-Prüfung'),('pruefer-plan','Plan-Prüfung'),
    ('kontra','Kontra-Prüfung'),('treue','Treue-Prüfung'),('pruefer','Prüfung'),('neu','neu')])
def test_T_MH_19_rollenwort(ablage, roh, wort):
    # Nächster T-MH-01 lässt Rollen unverändert, prüft keine Alltagswörter.
    e = beispiel()
    for h in e['hinweise']:
        h['rolle'] = roh
    ablegen(ablage,e)
    assert cq.modell_hinweise()['paare'][0]['satz'].startswith(wort + ': ')


def test_T_MH_20_dateireihenfolge(ablage):
    # Nächster T-MH-07 schützt Rohlisten, nicht Paarreihenfolge/Prozent.
    e = live_form()
    ablegen(ablage,e)
    vorher = ablage.read_bytes(), ablage.stat().st_mtime_ns
    d = cq.modell_hinweise()
    erwartet = dict.fromkeys((h['rolle'],h['aufgabenart'],
        g['modell'] if h['art']=='abfall' else h['modell'],
        h['modell'] if h['art']=='abfall' else g['modell']) for h in e['hinweise'] for g in h['gegen'])
    assert [(p['rolle'],p['aufgabenart'],p['staerker']['modell'],p['schwaecher']['modell']) for p in d['paare']] == list(erwartet)
    for p in d['paare']:
        for s in ('staerker','schwaecher'):
            assert p[s]['prozent'] == float(p[s]['treffer'].split(' %')[0])
    assert (ablage.read_bytes(), ablage.stat().st_mtime_ns) == vorher


@pytest.mark.parametrize('fall', ['anzahl','richtung','n','satz','leer'])
def test_T_MH_21_schema(ablage, fall):
    # Nächster T-MH-08 schützt nur Anzahl der Rohhinweise und Fenster.
    ablegen(ablage,beispiel())
    d = cq.modell_hinweise()
    assert 'paare' in d  # RED: fehlendes Verhalten, kein Aufbaufehler.
    p = d['paare'][0]
    if fall == 'anzahl': d['anzahl_paare'] += 1
    elif fall == 'richtung': p['staerker'],p['schwaecher'] = p['schwaecher'],p['staerker']
    elif fall == 'n': p['schwaecher']['n'] = 29
    elif fall == 'satz': p['satz'] = ''
    elif fall == 'leer': d.update(paare=[],anzahl_paare=0)
    with pytest.raises(ValueError): ce.schema_pruefen('modell_hinweise',d)


def test_T_MH_22_zwei_takte(ablage,tmp_path):
    # Nächster T-MH-13 schützt Ausfall, nicht Schema-Wechsel vor Prozessstart.
    ablegen(ablage,beispiel())
    d = cq.modell_hinweise()
    for f in ('gruppen', 'anzahl_modelle', 'kennzahlen'): d.pop(f)
    d.update(rollen=[{'rolle': 'pruefer-audit'}], anzahl_rollen=1)
    ziel = tmp_path/'ausgabe'
    zeit = beispiel()['lauf_um']
    ce.json_schreiben(ziel/'assets/daten/modell_hinweise.json', {'schema': 1, 'quelle': 'modell_hinweise',
        'daten': d, 'erzeugt_um': zeit, 'versuch_um': zeit, 'zustand': 'ok', 'fehler': None, 'dauer_s': 0})
    # Ungültiger Befehl beweist, dass der erste Takt die Quelle NICHT startet.
    h = ce.sammeln_quelle('modell_hinweise',['nicht-starten'],ziel,uhr=lambda:zeit)
    assert h['zustand']=='ausgefallen' and h['fehler']['art']=='ungueltig'
    assert h['fehler']['text'].startswith('Alte Hülle nicht lesbar')
    assert h['daten'] is None and h['erzeugt_um'] is None
    h = ce.sammeln_quelle('modell_hinweise',[sys.executable,str(ROOT/'scripts/cockpit_quellen.py'),'modell_hinweise'],ziel,uhr=lambda:zeit)
    assert h['zustand']=='ok' and h['daten']['paare'] and h['daten']['gruppen']


def test_T_MH_23_rollen_extrema(ablage):
    # Nächster T-MH-S2 prüft Text, nicht exakte Gleichstände und Zellen.
    e = live_form()
    ablegen(ablage,e)
    d = cq.modell_hinweise()
    assert len(d['gruppen']) == 3
    audit, plan, kontra = (next(g for g in d['gruppen'] if g['rolle'] == r)
                           for r in ('pruefer-audit', 'pruefer-plan', 'kontra'))
    assert audit['rolle_wort'] == 'Audit-Prüfung' and audit['anzahl_paare'] == 12
    assert audit['modelle'][0]['modell'] == 'claude-sonnet-5-5'
    assert audit['modelle'][-1]['modell'] == 'gpt-6-luna'
    assert [m['modell'] for m in plan['modelle'] if m['prozent'] == 100] == [
        'claude-sonnet-5-5','commandcode/deepseek/deepseek-v4.1-flash','glm-5.3-flash','opencode-go/deepseek-v4.1-flash']
    assert plan['anzahl_paare'] == 9 and kontra['anzahl_paare'] == 1
    zweite = deepcopy(e['hinweise'])
    for h in zweite: h['aufgabenart'] = 'andere'
    e['hinweise'] += zweite
    ablegen(ablage,e)
    d = cq.modell_hinweise()
    assert len(d['gruppen']) == 6
    assert all('(' + r['aufgabenart'] + ')' in r['rolle_wort'] for r in d['gruppen'])


def test_T_MH_24_quote_nicht_paarzahl(ablage):
    # Nächster T-MH-23: gewöhnliche Extrema, nicht das explizite Gegenbeispiel Z6.
    from scipy.stats import binomtest
    zellen=[]
    for modell,k,n in [('A',30,30),('B',9000,10000),('C',8850,10000),('D',15,30)]:
        ci=binomtest(k,n).proportion_ci(confidence_level=.95,method='wilson')
        zellen.append({'modell': modell, 'rolle': 'pruefer-audit', 'aufgabenart': 'audit',
            'trefferquote': {'k': k, 'n': n, 'quote': k/n, 'von': ci.low, 'bis': ci.high}})
    e = dict(beispiel(),hinweise=mh.berechne(zellen,30))
    ablegen(ablage,e)
    d=cq.modell_hinweise()
    assert d['anzahl_paare']==4
    assert [p['staerker']['modell'] for p in d['paare']].count('B')==2
    assert [m['modell'] for m in d['gruppen'][0]['modelle']] == ['A', 'B', 'C', 'D']


def test_T_MH_14_wellenreserve():
    assert ce.PARALLEL == 5
    # 21 Quellen, fünf Wellen zu 120 s, der Takt von 900 s lässt 300 s Reserve (Bauplan B6, „Werte“).
    assert math.ceil(len(ce.QUELLEN) / ce.PARALLEL) * ce.ZEITGRENZE_S <= 600


def test_T_MH_S1_identitaeten():
    widgets = teile(config_lesen())
    ids = [w['options']['teil'] for w in widgets]
    # W13 E5e: drei rk_*-Kacheln; SYS-REVIEWBOT-01 B6: Kachel rb_bot erweitert die IDs auf 61.
    assert len(ids) == len(set(ids)) == 61
    assert {w['options']['bereich'] for w in widgets} == set(range(1, 13))
    assert ids == [i for gruppe in IDS for i in gruppe.split()]
    assert 'mo_hinweis' in NACH_ENTWURF and ERWARTETE_FELDER['mo_hinweis'] == 'daten.anzahl_paare'
    w = widgets[ids.index('mo_hinweis')]
    assert w['options']['bereich'] == 4 and ids[ids.index('mo_hinweis') - 1] == 'mo_kz'
    js = (ROOT / 'tools/cockpit/assets/cockpit.js').read_text(encoding='utf-8')
    assert 'mo_kenn mo_matrix mo_prog mo_konto mo_kz mo_hinweis' in js
    # W13 E5e: Katalogtext folgt derselben Vorlage, keine feste Altzahl.
    assert "'Katalog · ' + TEILE.join(' ').split(' ').length + ' Teile'" in js


def kachel(instanz, d, *, art=None, erst=False, seite='mo_hinweis-detail', mit_kopf=False):
    url, ziel = instanz
    zeit = None if erst else datetime.now(UTC).isoformat()
    h = {'schema': 1, 'quelle': 'modell_hinweise', 'erzeugt_um': zeit, 'versuch_um': datetime.now(UTC).isoformat(),
         'zustand': 'ausgefallen' if art else 'ok', 'fehler': {'art': art, 'text': 'E19-Probe', 'seit': zeit} if art else None,
         'dauer_s': 0, 'daten': None if erst else d}
    ce.json_schreiben(ziel / 'assets/daten/modell_hinweise.json', h)
    def aktuell():
        inhalt = http(url + '/api/pages/' + seite + '/content/')
        html = unescape(kachel_html(inhalt, 'mo_hinweis'))
        if mit_kopf and seite == 'mo_hinweis-detail':
            # W14 E2b: Stand/Alter sind gewollt im Kopf, nicht mehr im Panel.
            # Den echten Kopf mitprüfen, keine Ersatzanzeige im Test erzeugen.
            from bs4 import BeautifulSoup
            kopf = BeautifulSoup(inhalt, 'html.parser').select_one('.detail-kopf')
            assert kopf
            html = unescape(str(kopf)) + html
        if erst:
            return html if 'noch keine Daten' in html and 'data-erzeugt=' not in html else None
        # Gleicher Datei-Zeitstempel in mehreren Fällen: auf konkrete Hülle warten,
        # sonst kann Glances Cache die vorherige Liste statt des Leerfalls liefern.
        if d['lauf_um'] not in html or zeit not in html:
            return None
        if art and 'Quelle ausgefallen: ' + art not in html:
            return None
        if not art and 'Quelle ausgefallen:' in html:
            return None
        return html
    return warte_auf(aktuell, 'E19-Hülle nicht gerendert')


def test_T_MH_S2_detail(glance, ablage):
    ablegen(ablage, grosse_form())
    d = cq.modell_hinweise()
    html = kachel(glance, d)
    assert VORBEHALT in html
    # §11.13.6: Prüfung verlagert auf Paar-Details, nicht entfernt (V7).
    assert 'wurde öfter bestätigt als' in html and 'Audit-Prüfung' in html
    assert '30 % [18–45] n=40' in html and '75 % [60–86] n=40' in html
    assert d['anzahl'] == 21 and sum(len(h['gegen']) for h in d['hinweise']) == 40
    assert html.count('class="ks-modell-paar"') == d['anzahl_paare'] == 40
    assert [html.index(p['satz']) for p in d['paare']] == sorted(html.index(p['satz']) for p in d['paare'])
    for p in d['paare']:
        assert p['staerker']['treffer'] in html and p['schwaecher']['treffer'] in html
    kompakt = kachel(glance, d, seite='uebersicht')
    assert '40 Modell-Vergleiche' in kompakt and all(g['rolle_wort'].replace('-Prüfung', '') in kompakt for g in d['gruppen'])


@pytest.mark.parametrize('fall,art', [('A1','exit'), ('A2','exit'), ('B','ungueltig'), ('C','ungueltig'), ('D','ungueltig')])
def test_T_MH_S3_ausfall(glance, ablage, fall, art):
    ablegen(ablage, beispiel())
    # W14 E2b: Ausfalltext/Inhalt bleiben im Panel; Alter nun im Detailkopf.
    html = kachel(glance, cq.modell_hinweise(), art=art, erst=fall == 'A1', mit_kopf=True)
    assert 'class="ks-fehler"' in html and 'Quelle ausgefallen: ' + art in html and 'E19-Probe' in html
    if fall == 'A1':
        assert 'noch keine Daten' in html
        assert 'Modell-Hinweise</span>' not in html and 'ks-laufalter' not in html
    else:
        assert 'modell-b wurde öfter bestätigt als modell-a' in html and 'ks-alter' in html and 'data-laufzeit=' in html
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, 'html.parser')
        assert soup.select_one('.detail-kopf .ds .ks-alter')
        assert not soup.select('#p-mo_hinweis .ds')
    assert 'Keine Hinweise im Fenster' not in html


def test_T_MH_S20_b1_anker_einmalig():
    # W3 §11.14.8 B1: zweiter Anker bleibt der Kachel-Block bis vor E20.
    # S4/S5 prüfen Inhalte, nicht Ankerzahl oder fremde Kacheln im Ausschnitt.
    import re
    text = CONFIG.read_text(encoding='utf-8')
    anker = '{{ if eq $id "mo_hinweis" }}'
    assert text.count(anker) == 2, 'B1: genau zwei mo_hinweis-Anker erforderlich'
    erster = text.index(anker)
    zweiter = text.index(anker, erster + len(anker))
    baustein = text.index('{{/* E19 §11.6:')
    ende = text.index('{{/* E20:')
    assert erster < baustein < zweiter < ende, 'B1: zweiter Anker muss im Kachel-Baustein liegen'
    block = text[zweiter:ende]
    assert re.findall(r'eq \$id "([^"]+)"', block) == ['mo_hinweis'], 'B1: fremde Kachel im Ausschnitt'


def test_T_MH_S4_faerbung(tmp_path):
    text = CONFIG.read_text(encoding='utf-8')
    block = text.split('{{ if eq $id "mo_hinweis" }}', 2)[2].split('{{/* E20:', 1)[0]
    assert 'data-warn-ab-s="172800"' in block
    js = (ROOT / 'tools/cockpit/assets/cockpit.js').read_text(encoding='utf-8')
    # Echte uhr()/alterText(), nur ihre DOM-/Uhr-Grenze ersetzt; keine Kopie
    # der Schwellenformel. V2 ist auch das Budget für den Node-Kindprozess.
    uhr = js[js.index('  function alterText('):js.index('    d.querySelectorAll(\'[data-erzeugt]\')')]
    script = uhr + '''
}
const assert = require('node:assert/strict');
let now=Date.parse('2026-12-04T05:30:12+00:00'), warn=false;
const n={dataset:{laufzeit:new Date(now).toISOString(),warnAbS:'172800'},textContent:'',
 hasAttribute:()=>true,parentElement:{classList:{toggle:(k,v)=>{warn=v;}}}};
const d={querySelectorAll:s=>s==='[data-laufzeit]'?[n]:[]};
Date.now=()=>now;
for(const [min,expected] of [[47*60+59,false],[48*60+1,true],[49*60,true]]){
 now=Date.parse(n.dataset.laufzeit)+min*60000;uhr();assert.equal(warn,expected);
}
assert.equal(n.textContent,'vor 49 h 0 min');
'''
    p = subprocess.run(['node', '-e', script], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=ce.ZEITGRENZE_S, check=False, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr


def test_T_MH_S5_links_nur_anzeige():
    cfg = yaml.safe_load(CONFIG.read_text(encoding='utf-8').replace('@@PORT@@', '8081'))
    w = next(w for w in teile(cfg) if w['options']['teil'] == 'mo_hinweis')
    block = w['template'].split('{{ if eq $id "mo_hinweis" }}', 2)[2].split('{{/* E20:', 1)[0]
    for ziel in ['http://localhost:3100', 'http://localhost:3000/d/ks-langfuse-laeufe',
                 '/ro_alle-detail']:
        assert 'href="' + ziel + '"' in block
    assert not any(s in block for s in ('<form', '<button', 'fetch(', 'POST', 'DELETE'))
    detail = next(p for p in cfg['pages'] if p['slug'] == 'mo_hinweis-detail')
    assert detail['columns'][0]['widgets'][0]['options']['alle'] is True


def test_T_MH_S11_a3(request, ablage):
    # S7/S10 ziehen hierher: A3 statt sichtbarer Erklärsätze (11.14.8).
    assert 'Spanne Bestätigungsquote' in CONFIG.read_text(encoding='utf-8'), 'A3-Kennzahl fehlt'
    glance = request.getfixturevalue('glance')
    ablegen(ablage, live_form())
    d = cq.modell_hinweise()
    html = kachel(glance, d, seite='uebersicht')
    import re
    assert html.count('class="k"') == 3
    kz = d['kennzahlen']
    spanne = f'{kz["spanne_von"]:.0f}' + (f'–{kz["spanne_bis"]:.0f}' if kz['spanne_von'] != kz['spanne_bis'] else '') + ' %'
    for wert in (str(d['anzahl_paare']), str(kz['rollen']), spanne):
        assert '<b class="num">' + wert + '</b>' in html
    assert f'Balken: {kz["achse_ab"]} % bis 100 % bestätigt' in html
    for g in d['gruppen']:
        anzahl = g['anzahl_paare']
        titel = g['rolle_wort'].removesuffix('-Prüfung') + ' · ' + (
            'KEIN UNTERSCHIED' if not anzahl else f'{anzahl} Unterschied' + ('e' if anzahl != 1 else ''))
        assert titel in html
    for wort in ('Deutliche Unterschiede', 'Prüf-Rollen', 'Spanne Bestätigungsquote',
                 'nur stärker', 'nur schwächer', 'je nach Paar', 'kein deutlicher Unterschied',
                 'Balken:', 'Für Dich: nichts zu tun', 'mehr → Detail-Seite'):
        assert wort in html
    assert html.count('class="balken mh-zeile"') == sum(not m['zu_wenig'] for g in d['gruppen'] for m in g['modelle'])
    assert all(p['satz'] not in html for p in d['paare'])
    text = re.sub('<[^>]+>', ' ', html)
    assert not re.search(r'Treffer|Wilson|n=|Router|Engine|\[[^]]*\]', text)
    for g in d['gruppen']:
        for m in g['modelle']:
            if not m['zu_wenig']:
                assert f'{m["k"]}/{m["n"]}' in text and m['kurz'] in text


def test_T_MH_S8_paare_detail(glance,ablage):
    # Nächster S2: migrierte Detailprüfung; S8 deckt zusätzlich Live-Gruppen ab.
    ablegen(ablage,live_form())
    d=cq.modell_hinweise()
    html=kachel(glance,d)
    assert html.count('class="ks-modell-paar"')==22
    assert [html.index(p['satz']) for p in d['paare']]==sorted(html.index(p['satz']) for p in d['paare'])
    for p in d['paare']:
        assert p['satz'] in html
        # D5: gleiche Fachwerte inline statt Kasten; Gruppentitel als Kurzform.
        assert '<small class="mh-fach nolese">schwächer: '+p['schwaecher']['treffer']+' · stärker: '+p['staerker']['treffer']+'</small>' in html
        assert html.index('<h3 class="mh-titel">'+p['rolle_wort'].replace('-Prüfung', '')+' · ') < html.index(p['satz'])
    assert 'UTC' in html


def test_T_MH_S9_neutral(glance,ablage):
    # Nächster S4: Altersgrenze, nicht neutrale Paar-/Rollen-Zeilen.
    import re
    ablegen(ablage,live_form())
    d=cq.modell_hinweise()
    for seite in ('uebersicht', 'mo_hinweis-detail'):
        html = kachel(glance, d, seite=seite)
        zeilen = re.findall(r'<div class="balken mh-zeile".*?</div>', html, re.DOTALL)
        assert zeilen
        if seite != 'uebersicht':
            zeilen += re.findall(r'<li class="ks-modell-paar".*?</li>', html, re.DOTALL)
        for z in zeilen:
            assert not re.search(r'class="[^"]*\b(?:warn|bad)\b', z)
            styles = re.findall(r'style="([^"]*)"', z)
            assert all(re.fullmatch(r'width:[0-9.]+%', s) for s in styles)
    assert 'Für Dich: nichts zu tun' in html


def test_T_MH_S10_kein_jargon(glance,ablage):
    # Nächster S7: Pflichtsätze, nicht Ausschluss sichtbaren Fachjargons.
    import re
    ablegen(ablage,live_form())
    d=cq.modell_hinweise()
    html=kachel(glance,d,seite='uebersicht')
    text=re.sub('<[^>]+>',' ',html)
    assert not re.search(r'Treffer|Wilson|n=|Router|Engine|\[[^]]*\]',text)
    detail=kachel(glance,d)
    assert 'n=' in detail and '[' in detail


def test_T_MH_S15_a3(request, ablage):
    # S6 zieht hierher: leere Zellen sind nicht dasselbe wie leere Paare.
    assert 'Keine bewerteten Modelle im Fenster' in CONFIG.read_text(encoding='utf-8')
    glance = request.getfixturevalue('glance')
    for mit_zellen in (False, True):
        e = beispiel()
        e['zellen'] = zellen_aus_hinweisen(e) if mit_zellen else []
        e['hinweise'] = []
        ablegen(ablage, e)
        d = cq.modell_hinweise()
        html = kachel(glance, d, seite='uebersicht')
        assert 'Quelle ausgefallen:' not in html and 'data-laufzeit=' in html
        assert Seite(html).teile[0]['data-zustand'] == 'ok'
        if mit_zellen:
            assert '0 Unterschiede' in html and 'mh-gr' in html
        else:
            assert '<p class="nolese">Keine bewerteten Modelle im Fenster' in html


def zelle(modell, k, n, rolle='pruefer-audit'):
    from scipy.stats import binomtest
    ci = binomtest(k, n).proportion_ci(confidence_level=.95, method='wilson')
    return {'modell': modell, 'rolle': rolle, 'aufgabenart': 'audit',
            'trefferquote': {'k': k, 'n': n, 'quote': k/n, 'von': ci.low, 'bis': ci.high}}


def aus_zellen(zs):
    return dict(beispiel(), hinweise=mh.berechne(zs, 30), zellen=mh.zellen_fuer_datei(zs))


@pytest.fixture
def a3_browser():
    import os

    from playwright.sync_api import sync_playwright
    browser = os.environ.get('KS_COCKPIT_BROWSER')
    assert browser, 'Berechnete A3-Stile verlangen KS_COCKPIT_BROWSER'
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=browser, headless=True)
        try:
            yield b.new_page(viewport={'width': 1600, 'height': 1100})
        finally:
            b.close()


def test_T_MH_S12_a3(request, ablage):
    # Nächster S9: Klassenverbot, nicht tatsächliche CSS-Farbe und Geometrie.
    assert 'mh-zeile' in CONFIG.read_text(encoding='utf-8'), 'A3-Balken fehlen'
    glance = request.getfixturevalue('glance')
    page = request.getfixturevalue('a3_browser')
    zs = [zelle('oben', 90, 100), zelle('mitte', 55, 100),
          zelle('unten', 10, 100), zelle('grau', 55, 100, 'treue')]
    ablegen(ablage, aus_zellen(zs))
    d = cq.modell_hinweise()
    assert {m['farbe'] for g in d['gruppen'] for m in g['modelle']} == {'staerker', 'schwaecher', 'je_paar', 'ohne'}
    kachel(glance, d, seite='uebersicht')
    page.goto(glance[0] + '/uebersicht')
    page.wait_for_selector('#p-mo_hinweis .mh-zeile', state='attached')
    page.evaluate("document.querySelectorAll('.ber').forEach(n=>n.open=true)")
    werte = page.locator('#p-mo_hinweis .mh-zeile').evaluate_all('''ns=>ns.map(n=>{
      const f=n.querySelector('.fuellung'),s=n.querySelector('.spur');
      const probe=document.createElement('span');n.append(probe);
      const key={'mh-st':'--ok','mh-sc':'--warn','mh-je':'--info','mh-gr':'--muted'};
      probe.style.color='var('+key[[...f.classList].find(c=>key[c])]+')';
      const out={farbe:getComputedStyle(f).backgroundColor,soll:getComputedStyle(probe).color,
        anteil:f.getBoundingClientRect().width/s.getBoundingClientRect().width};probe.remove();return out;
    })''')
    for m, v in zip([m for g in d['gruppen'] for m in g['modelle']], werte, strict=True):
        assert v['farbe'] == v['soll']
        a = d['kennzahlen']['achse_ab']
        assert v['anteil'] == pytest.approx((m['k'] / m['n'] * 100 - a) / (100 - a), abs=0.005)


def test_T_MH_S13_a3(request, ablage):
    # Nächster S8: Paare bleiben, ergänzt wird die kleine Zelle samt Bereich.
    assert 'achse_ab_detail' in CONFIG.read_text(encoding='utf-8')
    glance = request.getfixturevalue('glance')
    e = aus_zellen([zelle('gross', 30, 40), zelle('klein', 0, 12)])
    ablegen(ablage, e)
    d = cq.modell_hinweise()
    html = kachel(glance, d)
    assert html.count('class="balken mh-zeile"') == 2
    # D2: n bleibt als Nenner sichtbar, Bereich steht inline statt in separatem n=-Kasten.
    assert 'zu wenig Fälle' in html and '0/12' in html and '· [0–24]' in html and 'fuellung mh-gr' in html
    assert 'Balken: 0 % bis 100 % bestätigt' in html
    assert VORBEHALT in html and 'UTC' in html
    assert html.index('zu wenig Fälle') < html.index('>klein<')
    kompakt = kachel(glance, d, seite='uebersicht')
    assert '>klein<' not in kompakt and '1 weitere Modelle' in kompakt
    test_T_MH_S8_paare_detail(glance, ablage)


def test_T_MH_S14_a3(request, ablage):
    # Nächster S10: zusätzlich title-Vertrag und unsichtbare Erläuterungen.
    assert '.String "tipp"' in CONFIG.read_text(encoding='utf-8')
    glance = request.getfixturevalue('glance')
    ablegen(ablage, live_form())
    d = cq.modell_hinweise()
    html = kachel(glance, d, seite='uebersicht')
    import re
    for g in d['gruppen']:
        for m in g['modelle']:
            assert 'title="' + m['tipp'] + '"' in html
    assert 'class="mh-titel" title="Gemessen wird:' in html
    text = re.sub('<[^>]+>', ' ', html)
    assert 'Gemessen wird:' not in text and 'Für Dich heißt das:' not in text
    assert VORBEHALT not in text and VORBEHALT in html


def test_T_MH_S16_a3(request, ablage):
    # Nächster S12: vergleicht den echten Balkenträger te_ci statt Farbwerte.
    assert 'balken mh-zeile' in CONFIG.read_text(encoding='utf-8')
    glance = request.getfixturevalue('glance')
    page = request.getfixturevalue('a3_browser')
    ablegen(ablage, beispiel())
    kachel(glance, cq.modell_hinweise(), seite='uebersicht')
    page.goto(glance[0] + '/uebersicht')
    page.wait_for_selector('#p-mo_hinweis .balken', state='attached')
    page.evaluate("document.querySelectorAll('.ber').forEach(n=>n.open=true)")
    def stil(ident):
        return page.locator('#p-' + ident + ' .balken').first.evaluate('''n=>{
          const s=getComputedStyle(n),p=getComputedStyle(n.querySelector('.spur'));
          return {schrift:s.fontSize,zeile:s.lineHeight,hoehe:n.getBoundingClientRect().height,
            spur:p.height,rahmen:s.borderWidth,klassen:['.balken-label','.spur','.fuellung'].every(x=>n.querySelector(x)),
            traeger:n.parentElement.classList.contains('verteilung')};}''')
    assert stil('mo_hinweis') == stil('te_ci')


def test_T_MH_S18_gestaltung_wie_entwurf(glance, ablage):
    """Fängt doppelte Kästen, Textlegende und freistehende Fachwert-Kästen.

    Nächster S13 prüft Werte/alle Zeilen, nicht deren Einbettung (K1/K2, D1–D5).
    Rückverfolgung: W3 11.14.11 Schritt 5: Ein Nein wird vor der Vorlage behoben.
    """
    from bs4 import BeautifulSoup

    ablegen(ablage, aus_zellen([zelle('oben', 100, 100), zelle('unten', 40, 100),
                               zelle('klein', 1, 12)]))
    d = cq.modell_hinweise()
    css = (ROOT / 'tools/cockpit/assets/cockpit.css').read_text(encoding='utf-8')
    for seite in ('uebersicht', 'mo_hinweis-detail'):
        # W14 E2b: derselbe Standvertrag am neuen Ort, Startseite unverändert.
        soup = BeautifulSoup(kachel(glance, d, seite=seite, mit_kopf=True), 'html.parser')
        assert len(soup.select('.facts > div')) == 3, 'K1/D4: genau drei Kästen'
        assert [n.get_text(strip=True) for n in soup.select('.facts .k > span')] == [
            'Deutliche Unterschiede', 'Prüf-Rollen', 'Spanne Bestätigungsquote']
        assert [n.get_text(strip=True) for n in soup.select('.facts .k > b')] == ['1', '1', '40–100 %']
        assert [n.get_text(strip=True) for n in soup.select('.mh-farben > span')] == [
            'nur stärker', 'nur schwächer', 'je nach Paar', 'kein deutlicher Unterschied']
        for farbe in ('mh-st', 'mh-sc', 'mh-je', 'mh-gr'):
            assert soup.select_one('.mh-legende .mh-sw.' + farbe)
        achse = d['kennzahlen']['achse_ab' if seite == 'uebersicht' else 'achse_ab_detail']
        assert soup.select_one('.mh-legende .mh-achse').get_text(strip=True) == f'Balken: {achse} % bis 100 % bestätigt'
        stand = soup.select_one('.ds')
        assert 'T' not in stand.get_text() and stand.select_one('.ks-alter')
        assert not soup.select('.verteilung > small, .verteilung > .nolese')
        fuss = soup.select_one('.mh-fuss')
        assert len(fuss.select('.pill')) == 2 and len(fuss.select('.mh-links a')) >= 2
        if seite == 'uebersicht':
            assert soup.select_one('.mh-zaehlzeile').find('a')['href'] == '/mo_hinweis-detail'
        else:
            for row in soup.select('.mh-zeile'):
                assert row.select_one('.num > small.mh-fach'), 'D2: Bereich in der Zahlenzeile'
            assert soup.select_one('.mh-wenig').get_text(strip=True) == 'zu wenig Fälle (unter 30) · 1 Modelle'
            datei = soup.select_one('.mh-datei')
            assert d['lauf_um'] not in datei.get_text() and datei.select_one('[data-laufzeit]')
            assert datetime.fromisoformat(d['lauf_um']).astimezone(UTC).strftime('%d.%m. %H:%M') in datei.get_text()
            assert all(n.select_one('small.mh-fach.nolese') for n in soup.select('.ks-modell-paar'))
            assert all(' · ' in n.get_text() and '-Prüfung' not in n.get_text()
                       for n in soup.select('h3.mh-titel'))
    # D5: Einzug und Inline-Override sichern den Ursachen-Fix, nicht das Browserbild.
    assert '[data-id="mo_hinweis"] .ks-modell-paare{padding-left:3.5em;' in css
    assert '[data-id="mo_hinweis"] .mh-fach.nolese{display:inline;padding:0;border:0;' in css


def test_T_MH_S19_kurzname_anbieter_modell(glance, ablage):
    """Fängt unnötige Mittelteile und Kollisionen; fängt nicht Pixelbreite.

    Nächster T-MH-18 prüft eindeutige Endteile, nicht drei Pfadstufen.
    Rückverfolgung: W3 11.14.11 Schritt 5 (ii): nichts abgeschnitten, kein Umbruch im Namen.
    """
    from bs4 import BeautifulSoup

    css = (ROOT / 'tools/cockpit/assets/cockpit.css').read_text(encoding='utf-8')
    namen = ['commandcode/deepseek/deepseek-v4.1-flash', 'opencode-go/deepseek-v4.1-flash',
             'anbieter/a/doppelt', 'anbieter/b/doppelt', 'solo/allein', 'allein',
             'andere/unique', 'commandcode/x/deepseek-v4.1-flash']
    ablegen(ablage, aus_zellen([zelle(n, 30, 40) for n in namen]))
    d = cq.modell_hinweise()
    ms = {m['modell']: m for g in d['gruppen'] for m in g['modelle']}
    erwartet = dict(zip(namen, [namen[0], namen[1], namen[2], namen[3], 'solo/allein',
                               'allein', 'unique', namen[7]], strict=True))
    assert {n: m['kurz'] for n, m in ms.items()} == erwartet
    assert len({m['kurz'] for m in ms.values()}) == len(namen)
    # Ohne zweiten commandcode-Pfad muss erster/letzter reichen, nicht voller Name.
    ablegen(ablage, aus_zellen([zelle(n, 30, 40) for n in namen[:2]]))
    d = cq.modell_hinweise()
    assert {m['kurz'] for g in d['gruppen'] for m in g['modelle']} == {
        'commandcode/deepseek-v4.1-flash', 'opencode-go/deepseek-v4.1-flash'}
    for seite in ('uebersicht', 'mo_hinweis-detail'):
        soup = BeautifulSoup(kachel(glance, d, seite=seite), 'html.parser')
        for row in soup.select('.mh-zeile'):
            label = row.select_one('.balken-label')
            assert label['title'] in namen and label.get_text() in set(erwartet.values()) | {
                'commandcode/deepseek-v4.1-flash'}
            assert '…' not in label.get_text()
    assert '[data-id="mo_hinweis"] .balken-label{overflow:visible;text-overflow:clip}' in css


def test_T_MH_S17_umbrechen_keine_losen_trenner(glance, ablage):
    # E19b: Texte der Kachel brechen um (kein Abschneiden mit "..."), Links stehen in einem Absatz.
    import re
    css = (ROOT / 'tools/cockpit/assets/cockpit.css').read_text(encoding='utf-8')
    regeln = [r for r in re.findall(r'([^{}]+)\{([^{}]*)\}', css) if 'mo_hinweis' in r[0]]
    gesamt = '\n'.join(sel for sel, _ in regeln)
    for teil in ('.pb p', '.pb li', '.erklaerung'):
        assert teil in gesamt, teil
    # A3: auch neue Textträger dürfen nicht abschneiden; Modellnamen behalten
    # dagegen den übernommenen Balkenträger (S16).
    for klasse in ('.mh-legende', '.mh-titel', '.mh-fuss'):
        regs = [k for s, k in re.findall(r'([^{}]+)\{([^{}]*)\}', css) if klasse in s]
        assert any('white-space:normal' in k and 'overflow:visible' in k and 'text-overflow:clip' in k for k in regs)
    assert all('nowrap' not in k and 'ellipsis' not in k for _, k in regeln)
    assert any('white-space:normal' in k.replace(' ', '') and 'text-overflow:clip' in k.replace(' ', '')
               and 'overflow:visible' in k.replace(' ', '') for _, k in regeln)
    ablegen(ablage, live_form())
    d = cq.modell_hinweise()
    for seite in ('uebersicht', 'mo_hinweis-detail'):
        html = kachel(glance, d, seite=seite)
        pb = html[html.index('<div class="pb">'):]
        links = re.search(r'(<a href="http://localhost:3100">.*?</a>(?:\s*·\s*<a [^>]*>.*?</a>)+)', pb, re.DOTALL)
        assert links, seite
        # K4: Links bleiben zusammen in einem Absatz, jetzt rechts neben den Pillen.
        assert re.search(r'<p[^>]*>(?:(?!</p>).)*' + re.escape(links.group(1)), pb, re.DOTALL), seite
