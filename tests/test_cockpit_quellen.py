"""E3/E5: echte Parser, ausschließlich Attrappen an der Prozess-/GitHub-Grenze."""
from datetime import date, datetime, timezone
import itertools
import json
import os
import re
import time
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse

import pytest
import cockpit_erzeuger as ce
import cockpit_quellen as cq
import halte_tafel as ht
import start_hilfe
from model_registry import alle_kandidaten as _echte_modell_kandidaten


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="_e13_hinweis_sichtbar nutzt den echten Seitenbau aus test_cockpit_seite; "
                        "dessen Modul startet Kindprozesse. Eine Seitenbau-Attrappe prueft "
                        "die Sichtbarkeit des Hinweises nicht.",
    zustaendig="Ticket #5201 / SYS-COCKPIT-01 W14",
)


@pytest.fixture(autouse=True)
def e16_papier_und_prozess_umgebung(tmp_path, monkeypatch):
    # E16: Papier ist jetzt Pflicht-Eingabe, nicht mehr Teil eines ks-bau-Checkouts.
    # Echte Verzeichnisse statt Ersatz des geprueften Papier-Schutzes; E16-Faelle
    # setzen ihren eigenen Ort. Auch main()-Aenderungen bleiben nicht im Testprozess.
    for name in ('GH_REPO', 'KS_PAPIER_ROOT'):
        monkeypatch.setenv(name, os.environ.get(name, ''))
    papier = tmp_path / 'papier'
    for rel in ('docs/vorhaben', 'docs/worker'):
        (papier / rel).mkdir(parents=True)
    monkeypatch.setenv('KS_PAPIER_ROOT', str(papier))
    import worker_tafel
    monkeypatch.setattr(worker_tafel, 'werkstatt_wurzel', lambda: papier)


# W12 E1: Quellen bleiben Rohdaten; nur zusaetzliche numerische Reihen.
# Naechste Tests: test_prometheus_schemafehler_laut (nur Instant),
# test_ke_merge_erstlauf_je_ticket (keine Tagesgruppen),
# test_langfuse_zahlen_aus_antwort (keine taeglichen Scores).
# Faengt API-Form/Rechnung/Ausfall auf Attrappen, nicht Live-API/Browser.
@pytest.mark.parametrize('typ,werte', [('matrix', [[1, '12.5']]), ('vector', []),
    ('matrix', [[1, 'NaN']]), ('matrix', [[1, 'Inf']]),
    ('matrix', [['NaN', '1']]), ('matrix', [[1]]), ('matrix', [[1, True]])])
def test_prom_query_range_matrix_und_fehlerfaelle(monkeypatch, typ, werte):
    # Plan E1: "prueft resultType == matrix und endliche Werte".
    def get(url):
        p = parse_qs(urlparse(url).query)
        assert urlparse(url).path == '/api/v1/query_range'
        assert p == dict(query=['probe'], start=['start'], end=['ende'], step=['86400'])
        return 200, json.dumps(dict(status='success', data=dict(resultType=typ,
            result=[dict(metric={}, values=werte)]))).encode()
    monkeypatch.setattr(cq, 'http_get', get)
    if typ == 'matrix' and werte == [[1, '12.5']]:
        assert cq.prom_query_range('probe', 'start', 'ende', 86400) == [dict(metric={}, values=werte)]
    else:
        with pytest.raises(ValueError):
            cq.prom_query_range('probe', 'start', 'ende', 86400)


def test_merge_tagesreihe_aus_vorhandenen_zeilen(ke):
    # Plan E1: "Merge-Tagesreihe ... aus den Zeilen von _lf_merge_scores()".
    # Faengt taegliche Laufquote statt Ticket-Erstlaufquote und UTC-Grenzen.
    ke.scores = [_ke_score(1, 1, False, '2026-12-11T12:00:00Z'),
                 _ke_score(1, 2, True, '2026-12-11T13:00:00Z'),
                 _ke_score(2, 3, True, '2026-12-12T00:30:00+02:00'),
                 _ke_score(3, 4, True, '2026-11-28T00:00:00Z')]
    k = ke.kacheln()['ke_merge']
    assert k['verlauf'] == dict(fehler='', punkte=[dict(tag='2026-12-11', wert=100 * 2 / 3)])
    assert 'prozent_je_lauf' not in k
    assert any(z['name'] == 'Je Lauf gerechnet' for z in k['zeilen'])


def test_pruefer_reihe_nur_fund_bestaetigt(lf_g, monkeypatch):
    # Plan E1: "Pruefer-Tagesreihe nur fuer fund_bestaetigt".
    def get(*args):
        q = json.loads(args[2]['query'])
        if q.get('timeDimension') == {'granularity': 'day'} and q['view'] == 'scores-numeric':
            assert q['filters'][0]['value'] == 'fund_bestaetigt'
            assert q['fromTimestamp'] == '2026-11-29T00:00:00+00:00'
            assert q['toTimestamp'] == lf_g.jetzt.isoformat()
            return {'data': [dict(time_dimension='2026-12-12T00:00:00Z', avg_value=0.75, count_count=4)]}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', get)
    d = cq.langfuse(jetzt=lf_g.jetzt)
    assert d['kacheln']['lf3']['verlauf'] == dict(fehler='', punkte=[dict(tag='2026-12-12', wert=75.0)])
    assert not any('zweitpruefer' in k and '14d' in k for k in d['zahlen'])
    assert len(lf_g.queries) + 1 == 10  # vorher neun Metrics-GETs inkl. Frische, jetzt genau einer mehr


def test_kosten_verlauf_rohwerte_ohne_erfundene_nulltage(ke):
    # W12-A2: "stimmen mit ihren Quellen ueberein". Naechster
    # test_ke_woche_fenster_deutsche_kosten_ohne_lf0_aenderung prueft Anzeige,
    # nicht fehlende Messpunkte der neuen Reihe. Absicherung ohne neues RED.
    ke.tage = [dict(time_dimension='2026-12-11T00:00:00Z', sum_totalCost=1.234567,
                    sum_totalTokens=3, count_count=2),
               dict(time_dimension='2026-12-12T00:00:00Z', sum_totalCost=0,
                    sum_totalTokens=0, count_count=0)]
    k = ke.kacheln()['ke_woche']
    assert k['verlauf'] == dict(fehler='', punkte=[dict(tag='2026-12-11', wert=ke.tage[0]['sum_totalCost'])])


@pytest.mark.parametrize('zeit,fehler', [
    ('2026-12-12', False),
    ('2026-12-12T00:00:00Z', False),
    ('2026-12-13T00:30:00+02:00', False),
    ('2026-12-12T00:00:00', True),
])
def test_w12_kosten_verlauf_datumsbucket_und_zeitzonen(ke, zeit, fehler):
    # Lauf 26: "nimmt reine Datumswerte ... und Zeitstempel mit Zone ... an".
    # Naechster: test_kosten_verlauf_rohwerte_ohne_erfundene_nulltage;
    # dort nur Z-Zeitstempel, kein echtes Langfuse-Datumsbucket (Probe W9).
    # Faengt Datums-/UTC-Zuordnung und naive Zeitstempel, nicht Live-API-Drift.
    ke.tage = [dict(time_dimension=zeit, sum_totalCost=1.234567,
                    sum_totalTokens=3, count_count=2)]
    d = cq.langfuse(jetzt=ke.lf.jetzt)
    ce.schema_pruefen('langfuse', d)
    r = d['kacheln']['ke_woche']['verlauf']
    assert bool(r['fehler']) == fehler
    assert r['punkte'] == ([] if fehler else [dict(tag='2026-12-12', wert=ke.tage[0]['sum_totalCost'])])
    assert d['zahlen']['kosten_je_tag_14d']['daten'] == ke.tage


@pytest.mark.parametrize('zeit,fehler', [
    ('2026-12-12', False),
    ('2026-12-12T00:00:00Z', False),
    ('2026-12-13T00:30:00+02:00', False),
    ('2026-12-12T00:00:00', True),
])
def test_w12_fund_verlauf_datumsbucket_und_zeitzonen(lf_g, monkeypatch, zeit, fehler):
    # Lauf 26: "ein Zeitstempel ohne Zone und ohne reines Datumsformat bleibt ein Fehler".
    # Naechster: test_pruefer_reihe_nur_fund_bestaetigt; nur Z-Zeitstempel.
    # Faengt Datum/UTC/Fehler im echten Sammlerweg, nicht Live-API-Drift.
    row = dict(time_dimension=zeit, avg_value=0.75, count_count=4)
    def get(*args):
        q = json.loads(args[2]['query'])
        if q.get('timeDimension') == {'granularity': 'day'} and q['view'] == 'scores-numeric':
            assert q['filters'][0]['value'] == 'fund_bestaetigt'
            return {'data': [dict(row)]}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', get)
    d = cq.langfuse(jetzt=lf_g.jetzt)
    ce.schema_pruefen('langfuse', d)
    r = d['kacheln']['lf3']['verlauf']
    assert bool(r['fehler']) == fehler
    assert r['punkte'] == ([] if fehler else [dict(tag='2026-12-12', wert=100 * row['avg_value'])])
    assert d['zahlen']['fund_bestaetigt_je_tag_14d']['daten'] == [row]


@pytest.mark.parametrize('wert,n,fehler', [(None, 0, False), (0.0, 2, False),
    (float('nan'), 2, True), (1.1, 2, True)])
def test_fund_verlauf_null_und_ungueltiger_wert(lf_g, monkeypatch, wert, n, fehler):
    # E1: "kein Verlauf, nie 0" bei Fehler; nur eine gemessene Null ist Null.
    # Naechster test_pruefer_reihe_nur_fund_bestaetigt hat nur positive Werte.
    # Absicherung: echte API-Grenze bis zur Kachel, kein Test der Hilfsfunktion allein.
    def get(*args):
        q = json.loads(args[2]['query'])
        if q.get('timeDimension') == {'granularity': 'day'} and q['view'] == 'scores-numeric':
            return {'data': [dict(time_dimension='2026-12-12T00:00:00Z', avg_value=wert, count_count=n)]}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', get)
    r = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['lf3']['verlauf']
    assert bool(r['fehler']) == fehler
    assert r['punkte'] == ([dict(tag='2026-12-12', wert=0.0)] if n and not fehler else [])


@pytest.mark.parametrize('zustand', ['leer', 'fehler', 'ungueltig', 'alt'])
def test_verlaufsreihen_langfuse_je_quelle(lf_g, monkeypatch, zustand):
    # Plan E1: "Quellausfall (je Quelle, vorhandenes Muster der Seite)".
    # Naechster test_block_fehler_sichtbar prueft nicht alle drei Reihen.
    def get(*args):
        q = json.loads(args[2]['query'])
        if q.get('timeDimension') == {'granularity': 'day'}:
            if zustand == 'fehler':
                raise lf_g.sb.SpurenBackendFehler('Attrappe')
            if zustand == 'ungueltig':
                return {'data': [{'time_dimension': 'kaputt'}]}
            return {'data': []}
        if zustand == 'alt' and q.get('timeDimension') == {'granularity': 'minute'}:
            return {'data': [dict(time_dimension='2026-12-13T10:00:00Z', count_count=1)]}
        return lf_g.anfrage(*args)
    import langfuse_bewertung as lb
    if zustand in ('fehler', 'ungueltig'):
        def scores(name):
            raise ValueError('Scorequelle ausgefallen')
        monkeypatch.setattr(lb, 'go_scores_lesen', scores)
    monkeypatch.setattr(lf_g.sb, '_anfrage', get)
    d = cq.langfuse(jetzt=lf_g.jetzt)
    ce.schema_pruefen('langfuse', d)
    for ident in ('ke_woche', 'ke_merge', 'lf3'):
        r = d['kacheln'][ident]['verlauf']
        assert r['punkte'] == []
        assert bool(r['fehler']) == (zustand in ('fehler', 'ungueltig'))
    assert d['veraltet'] == (zustand == 'alt')


@pytest.mark.parametrize('zustand', ['gut', 'leer', 'fehler', 'typ', 'mehrere'])
def test_cpu_tagesmittel_reihe_und_ausfall(prometheus, monkeypatch, zustand):
    # Plan E1: "CPU-Tagesmittel ... SYSTEM_QUERIES bleibt Instant".
    # Naechster test_system_und_leistung_fehlende_reihe_kein_nullwert hat keine Matrix.
    original = cq.http_get
    def get(url, **kwargs):
        if '/query_range?' not in url:
            return original(url, **kwargs)
        p = parse_qs(urlparse(url).query)
        assert p['query'] == ['avg_over_time(ks:host_cpu_prozent[1d])']
        assert p['step'] == ['86400']
        start, ende = (datetime.fromisoformat(p[k][0]) for k in ('start', 'end'))
        assert (ende - start).days == 13
        assert ende.hour == start.hour == 0
        if zustand == 'fehler':
            raise URLError('Attrappe')
        rows = [] if zustand == 'leer' else [dict(metric={}, values=[[ende.timestamp(), '23.5']])]
        if zustand == 'mehrere':
            rows *= 2
        return 200, json.dumps(dict(status='success', data=dict(
            resultType='vector' if zustand == 'typ' else 'matrix', result=rows))).encode()
    monkeypatch.setattr(cq, 'http_get', get)
    d = cq.system(zeit=ZEIT)
    ce.schema_pruefen('system', d)
    r = d['cpu_je_tag_14d']
    assert bool(r['fehler']) == (zustand in ('fehler', 'typ', 'mehrere'))
    assert r['punkte'] == ([dict(tag='2026-11-28', wert=23.5)] if zustand == 'gut' else [])
    assert d['cpu_prozent'] == 12.5


@pytest.mark.parametrize('quelle,daten,feld,erwartet', [
    ('wartende', {'eintraege': [{'alter_tage': 3}, {'alter_tage': 3}, {'alter_tage': None}]},
     'mini_balken', {'w_kpi': {'3 Tage': 2, 'Alter unbekannt': 1}}),
    ('halte', {'protokolle': [{'halt': 'h4', 'alter_tage': 1}, {'halt': 'h7', 'alter_tage': 2}],
               'handgriffe': [{'alter_tage': 9}]}, 'anteil',
     {'hz_halt': {'h4': 1, 'h7': 1, 'Handgriffe': 1}}),
    ('wiedervorlagen', {'nach_art': {'review_faellig': 2, 'messweg_fehlt': 1}},
     'anteil', {'wv_art': {'review_faellig': 2, 'messweg_fehlt': 1}}),
    ('graph', {'laeufe': [{'stand': 'fehler'}, {'stand': 'beendet'}, {'stand': 'beendet'}]},
     'anteil', {'gl_aus': {'fehler': 1, 'beendet': 2}}),
    ('tickets', {'marken_zaehlung': {'notwendigkeit:muss': 3, 'notwendigkeit:soll': 1,
                'dringlichkeit:d1': 2, 'dringlichkeit:d2': 1, 'laeuft': 999}}, 'anteil',
     {'ti_notw': {'notwendigkeit:muss': 3, 'notwendigkeit:soll': 1},
      'ti_dring': {'dringlichkeit:d1': 2, 'dringlichkeit:d2': 1}}),
])
def test_d2_sammler_anteile_aus_rohquellen(monkeypatch, capsys, quelle, daten, feld, erwartet):
    """D2(3)/(5): 'anteil ... liefern (heute fehlt es, darum kein Kreis)'.

    Naechster Test test_kreis_anteile_summe_100 faehrt nur Modell-CLI.
    Neuer Fehler: Rohquelle ohne anteil bleibt am echten CLI-Einstieg ohne
    Diagramm; oder Einordnungs-Kreise teilen faelschlich den Marken-Nenner.
    Grenze: faengt Quellzahl/Anteil/CLI-Anbindung, nicht das reale Seitenbild.
    """
    monkeypatch.setitem(cq.LESER, quelle, lambda: daten)
    assert cq.main([quelle]) == 0
    ausgabe = json.loads(capsys.readouterr().out)
    for ident, zahlen in erwartet.items():
        segmente = ausgabe[feld][ident]
        assert {s['name']: s['anzahl'] for s in segmente} == zahlen
        assert sum(s['anteil'] for s in segmente) == 100
        for s in segmente:
            exakt = 100 * zahlen[s['name']] / sum(zahlen.values())
            assert abs(s['anteil'] - exakt) < 1
    if quelle == 'halte':
        assert sum(s['anzahl'] for s in ausgabe['mini_balken']['h_kpi']) == len(daten['handgriffe'])
    if quelle == 'wiedervorlagen':
        assert ausgabe['mini_balken']['wv_kpi'] == ausgabe['anteil']['wv_art']


# W9-A: Prozess-/gh-Grenze ersetzt, echte Parser/Filter; keine Netzaufrufe.
def _w9_zeigen(stellung="aus"):
    # B2/S1: echte neue CLI-Form statt einer erfundenen Halt-Zeile fuer vertretung.
    return "\n".join(f"{s}: {stellung if s != 'abschluss' else 'an'} "
                     + ("(Anzeige, nicht wirksam)" if s == 'vertretung' else "(Ticket)")
                     for s in ht.SCHLUESSEL)


def test_bezeichnung_gleich_schluessel():
    # Neu gegen Grundstellungs-Test: Drift der Wofuer-Beschriftung wird laut.
    assert set(getattr(cq, 'HALT_BEZEICHNUNG', {})) == set(ht.SCHLUESSEL)


def test_tafel_stellungen_aus_zeigen(monkeypatch):
    def run(args, **kw):
        assert args[-2:] == ['zeigen', ht.TAFEL_TICKET]
        assert kw['stdin'] == subprocess.DEVNULL
        return subprocess.CompletedProcess(args, 0, _w9_zeigen(), '')
    monkeypatch.setattr(cq.subprocess, 'run', run)
    d = cq.LESER['tafel']()
    ce.schema_pruefen('tafel', d)
    assert [r['schluessel'] for r in d['stellungen']] == list(ht.SCHLUESSEL)
    assert all(r['herkunft'] == 'Tafel' for r in d['stellungen'])
    assert d['fest_an'] == list(ht.FESTE_SCHLUESSEL)


@pytest.mark.parametrize('art', ['Tafel', 'Ticket'])
def test_tafel_lesefehler_quelle_laut(monkeypatch, capsys, art):
    monkeypatch.setattr(cq.subprocess, 'run', lambda args, **kw: subprocess.CompletedProcess(
        args, 0, _w9_zeigen('an'), f'{art} nicht lesbar, alle an (X)'))
    assert cq.main(['tafel']) == 1
    aus = capsys.readouterr()
    assert json.loads(aus.out) == {'art': art.lower(), 'text': 'X'}


def test_tafel_zeigen_form_des_echten_skripts():
    # Absicherung: CLI-Form aendert sich nicht unbemerkt unter dem Parser.
    text = (cq.ROOT / 'scripts/halte_tafel.py').read_text(encoding='utf-8')
    assert 'print("%s: %s (%s)" % (s, erg[s][0], erg[s][1]))' in text


@pytest.mark.parametrize('anzahl', [0, 3, 5, 12])
def test_offen_nach_ticketzustand(monkeypatch, anzahl):
    hand = [f'- #{i} · Handgriff: H{i} · Befehl: `x` · Warum nur Hans: Konto · {i} Tage alt · [Link](https://example.test/{i})'
            for i in range(anzahl + 2)]
    text = f'Offen in der Abhak-Ansicht: {len(hand)}\n' + '\n'.join(hand)
    states = [{'number': i, 'state': 'OPEN'} for i in range(max(0, anzahl - 1))]
    states += [{'number': i, 'state': 'CLOSED'} for i in range(anzahl, anzahl + 2)]
    monkeypatch.setattr(cq, 'aufruf', lambda args: json.dumps(states) if args[0] == 'gh' else text)
    d = cq.halte()
    assert d['geschlossen_tickets'] == {'handgriffe': 2, 'protokolle': 0}
    assert d['offen_tickets']['handgriffe'] == max(0, anzahl - 1)
    assert len(d['kurzliste']) == min(5, anzahl)
    assert d['weitere'] == max(0, anzahl - 5)
    assert all(r['ticket_offen'] is not False for r in d['kurzliste'])
    if anzahl:
        assert any(r['ticket_offen'] is None for r in d['kurzliste'])
        assert [r['nr'] for r in d['kurzliste']] == list(range(anzahl - 1, max(-1, anzahl - 6), -1))


def test_offen_protokolle_prioritaet_und_zaehlung(monkeypatch):
    # Naechster Test test_offen_nach_ticketzustand deckt nur Handgriffe ab.
    # Fehler: Protokoll-aus vor semi oder 414 geschlossene als offene anzeigen.
    hand = [f'- #{i} · Handgriff: H{i} · Befehl: `x` · Warum nur Hans: Konto · {i} Tage alt · [Link](https://example.test/{i})'
            for i in range(113)]
    prot = [f'- #{200 if i < 414 else 201} · Halt h4 · Stellung {"semi" if i == 629 else "aus"} · {i} Tage alt · Frage: Q{i} · Wahl: W · Rückholweg: R · [Link](https://example.test/{i+200})'
            for i in range(630)]
    text = 'Offen in der Abhak-Ansicht: 743\n' + '\n'.join(hand + prot)
    states = [{'number': i, 'state': 'CLOSED' if i < 69 else 'OPEN'} for i in range(113)]
    states += [{'number': 200, 'state': 'CLOSED'}, {'number': 201, 'state': 'OPEN'}]
    monkeypatch.setattr(cq, 'aufruf', lambda a: json.dumps(states) if a[0] == 'gh' else text)
    d = cq.halte()
    assert d['geschlossen_tickets'] == dict(handgriffe=69, protokolle=414)
    assert d['offen_tickets'] == dict(handgriffe=44, protokolle=216)
    assert len(d['kurzliste']) == 5 and d['weitere'] == 255
    assert [r['nr'] for r in d['kurzliste']] == [112, 111, 110, 109, 108]
    for r in d['handgriffe']:
        r['ticket_offen'] = False
    cq.halte_auswahl(d)
    assert [r['kurztext'] for r in d['kurzliste']] == ['Q629', 'Q414', 'Q415', 'Q416', 'Q417']
    # W14 E5: Wortzuordnung gilt auch jenseits der fünf Startzeilen,
    # einschließlich der geschlossenen Tickets; keine zweite Wortliste.
    for r in d['protokolle']:
        assert (r['halt_wort'], r['halt_tipp']) == cq.HALT_KURZ[r['halt']]
        assert r['stellung_wort'] == ('vorläufig vom Set' if r['stellung'] == 'semi' else 'vom Set')


def test_langfuse_quelle_ohne_zugang_kein_zugriff(monkeypatch):
    """W8 E: bei jedem fehlenden Namen kein Leser-/Netzzugriff."""
    from datetime import UTC

    import spuren_backend as sb
    namen = ('LANGFUSE_BASE_URL', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY')
    monkeypatch.setattr(sb, '_anfrage', lambda *a, **k: pytest.fail('Netz ohne vollständigen Zugang'))
    monkeypatch.setattr(sb, '_zugang', lambda: pytest.fail('Echte Werte dürfen hier nicht gelesen werden'))
    for fehlt in namen:
        for name in namen:
            monkeypatch.setenv(name, 'DUMMY-NICHT-ECHT')
        monkeypatch.delenv(fehlt)
        d = cq.langfuse(jetzt=datetime(2026, 12, 10, 12, tzinfo=UTC))
        ce.schema_pruefen('langfuse', d)
        assert not d['angeschlossen'] and d['datenstand'] is None and d['alter_s'] is None
        assert 'Zugangsdaten fehlen (Handgriff bei Hans)' in d['hinweis']


def test_langfuse_quelle_mit_attrappe_liest_metrics(monkeypatch):
    """W8 E: bestehender HTTP-Leser, exakter GET-Endpunkt, Daten- statt Abrufalter."""
    from datetime import UTC
    from io import BytesIO

    import spuren_backend as sb
    for name in ('LANGFUSE_BASE_URL', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY'):
        monkeypatch.setenv(name, 'DUMMY-NICHT-ECHT')
    monkeypatch.setenv('LANGFUSE_BASE_URL', 'http://langfuse.invalid')
    aufrufe = []
    def netz(req, **kwargs):
        assert req.get_method() == 'GET' and req.data is None
        assert urlparse(req.full_url).path == '/api/public/v2/metrics'
        query = json.loads(parse_qs(urlparse(req.full_url).query)['query'][0])
        # V7-Begruendung W9-G: 11 neue GETs sind nicht die W8-Frischeprobe.
        # Deren Inhalt prueft test_langfuse_zahlen_aus_antwort; saemtliche
        # bestehenden Frische-Assertions und GET-Sicherungen bleiben stehen.
        if query.get('timeDimension') != {'granularity': 'minute'}:
            return BytesIO(b'{"data": []}')
        # Öffentlicher API-Vertrag, Abruf 2026-12-11: W8-Beleg Etappe E.
        assert query['view'] == 'observations'
        assert query['dimensions'] == []
        assert query['metrics'] == [{'measure': 'count', 'aggregation': 'count'}]
        assert query['config'] == {'row_limit': 1}
        assert (datetime.fromisoformat(query['toTimestamp']) -
                datetime.fromisoformat(query['fromTimestamp'])).total_seconds() == 86400
        assert query['timeDimension'] == {'granularity': 'minute'}
        assert query['orderBy'] == [{'field': 'time_dimension', 'direction': 'desc'}]
        aufrufe.append(query)
        return BytesIO(json.dumps({'data': [{'time_dimension': '2026-12-10T11:45:00Z', 'count_count': 7}]}).encode())
    monkeypatch.setattr(sb.urllib.request, 'urlopen', netz)
    for minute, alter, gelb in [(59, 840, False), (0, 900, True)]:
        jetzt = datetime(2026, 12, 10, 11 if minute else 12, minute, tzinfo=UTC)
        d = cq.langfuse(jetzt=jetzt)
        ce.schema_pruefen('langfuse', d)
        assert d['angeschlossen'] and d['alter_s'] == alter and d['veraltet'] is gelb
        assert d['datenstand'] == '2026-12-10T11:45:00+00:00'
    assert len(aufrufe) == 2


@pytest.fixture(autouse=True)
def w10_quellgrenzen(tmp_path, monkeypatch):
    # W10 H2: echtes Fixture-Buch statt gemeinsamer Buchlast; kein Score-Netz.
    import pruef_runden as pr
    import langfuse_bewertung as lb
    buch = tmp_path / 'w10-buch'
    buch.mkdir()
    git_echt = pr.git_orte
    monkeypatch.setattr(pr, 'git_orte', lambda: (tmp_path, buch))
    monkeypatch.setattr(lb, 'go_scores_lesen', lambda name: [])
    # Bestehende Langfuse-Rechentests bleiben bei ihrem isolierten Buch.
    # E16-Mehrprojekt-Test setzt diese Systemgrenze explizit auf den echten Leser zurueck.
    echt = cq.pruef_runden_lesen
    monkeypatch.setattr(cq, 'pruef_runden_lesen', lambda **kw: pr.runden_je_plan(**kw))
    return echt, git_echt


@pytest.fixture
def ke(lf_g, monkeypatch):
    from datetime import timedelta
    from copy import deepcopy
    import langfuse_bewertung as lb
    rows = [dict(time_dimension=(lf_g.jetzt - timedelta(days=i)).isoformat(),
                 sum_totalCost=float(16-i), sum_totalTokens=100+i, count_count=1)
            for i in range(14, -1, -1)]
    state = SimpleNamespace(tage=rows, modelle=[], scores=[], urteile=[], gesamt=None)
    def anfrage(*args):
        q = json.loads(args[2]['query'])
        lf_g.queries.append(q)
        if q.get('timeDimension') == {'granularity': 'day'} and q['view'] == 'scores-numeric':
            return {'data': []}  # W12 E1: keine Score-Tagespunkte in dieser Kosten-Attrappe
        if q.get('timeDimension') == {'granularity': 'day'}:
            return {'data': deepcopy(state.tage)}
        if q['view'] == 'observations' and not q['dimensions'] and 'timeDimension' not in q:
            total = sum(r['sum_totalCost'] for r in state.tage
                        if lf_g.jetzt.date() > datetime.fromisoformat(r['time_dimension']).date()
                        >= (lf_g.jetzt - timedelta(days=7)).date())
            return {'data': [{'sum_totalCost': total if state.gesamt is None else state.gesamt}]}
        if q['dimensions'] == [{'field': 'providedModelName'}]:
            return {'data': deepcopy(state.modelle)}
        if q['view'] == 'scores-categorical':
            return {'data': deepcopy(state.urteile)}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', anfrage)
    monkeypatch.setattr(lb, 'go_scores_lesen', lambda name: deepcopy(state.scores))
    state.kacheln = lambda: cq.langfuse(jetzt=lf_g.jetzt)['kacheln']
    state.lf = lf_g
    return state


def _ke_text(k):
    return ' '.join([k['text'], *(str(z['name']) + ': ' + str(z['wert']) for z in k['zeilen'])])


# Rückverfolgung aller folgenden Tests: W10 Etappe H2, Tests (Plan Z. 212).
# Nächste Bestandstests: test_zeitfenster_15_zeilen (Tage, kein Wochentrend),
# test_nogo_quote_rechnung (Nenner, keine fehlenden Urteile), test_abfrage_budget
# (GET-Frist, keine Listen-Vollständigkeit). Neue Fehler jeweils im Testnamen.
# Rückverfolgung: Foto-Sichtung W10 Runde 5, Punkt 1: „deutsch formatiert
# wie die Kachel“, auch der offene Tag. Nächster Test: der folgende Wochen-
# Test prüft die Wochensumme, nicht die Anzeige einzelner Tageskosten.
def test_ke_woche_fenster_deutsche_kosten_ohne_lf0_aenderung(ke):
    ke.tage[0]['sum_totalCost'] = 1788.275423902149
    ke.tage[-1]['sum_totalCost'] = 1234.567
    k = ke.kacheln()
    tage = k['ke_woche']['fenster_tage']
    assert tage[0]['name'] == '29.11.'
    assert tage[0]['wert'] == '1.788 $'
    assert tage[-1]['name'] == '13.12. · heute (angebrochen)'
    assert tage[-1]['wert'] == '1.235 $'
    assert k['lf0']['zeilen'][0]['wert'] == ke.tage[0]['sum_totalCost']
    assert k['lf0']['zeilen'][0]['name'] == '2026-11-29'


# Rückverfolgung: Foto-Sichtung W10 Runde 5, Punkt 4: Hauptzahl einmal,
# Runden kurz; der bestehende Runden-Test prüft nur das Vorhandensein im Text.
def test_ke_hauptzahlen_ohne_doppelte_erste_zeile(ke, monkeypatch):
    import pruef_runden as pr
    # W13 E8a Runde 3: Buchleser erhaelt das verbleibende Zeitbudget als Keyword.
    monkeypatch.setattr(pr, 'runden_je_plan', lambda **kw: dict(mittel=2.5, median=2.5,
        freigegeben=2, offen=1, beginn='2026-11-19', runden=[3, 2]))
    ke.urteile = [dict(stringValue='GO', count_count=3), dict(stringValue='NO-GO', count_count=2)]
    ke.scores = [_ke_score(1, 1, True, '2026-12-12T12:00:00Z'),
                 _ke_score(2, 2, False, '2026-12-12T12:00:00Z')]
    k = ke.kacheln()
    assert k['ke_nein']['text'] == '40 %'
    assert k['ke_nein']['zeilen'][0]['name'] == 'Urteile'
    assert k['ke_merge']['text'] == '50 %'
    assert k['ke_merge']['zeilen'][0]['name'] == 'Tickets'
    assert k['ke_runden']['text'] == '2,5'
    assert k['ke_runden']['zeilen'][0] == dict(name='Runden', wert='Runden bis zur Freigabe laut Buch (Plan-Prüfung)')


def test_ke_woche_vorwoche_und_trend(ke):
    k = ke.kacheln()['ke_woche']
    woche = sum(r['sum_totalCost'] for r in ke.tage[7:14])
    vor = sum(r['sum_totalCost'] for r in ke.tage[:7])
    assert k['sieben_tage'] == woche and k['vorwoche'] == vor
    assert k['trend'] == pytest.approx((woche / vor - 1) * 100)
    assert cq._zahl_de(woche) in k['zeilen'][0]['wert']


def test_ke_woche_fenster_tage_15_tage_wie_lf0(ke):
    k = ke.kacheln()
    # Runde 5: Fenster deutsch, lf0 bleibt roh; dieselben Kosten/Anteile.
    for tag, roh in zip(k['ke_woche']['fenster_tage'], k['lf0']['zeilen'], strict=True):
        assert tag['kosten'] == roh['wert']
        assert tag['wert'] == cq._zahl_de(roh['wert']) + ' $'
        assert tag['anteil'] == roh['anteil']
        assert tag['fenster_anteil'] == roh['fenster_anteil']
    assert len(k['ke_woche']['fenster_tage']) == 15
    assert 'heute (angebrochen)' in k['ke_woche']['fenster_tage'][-1]['name']
    assert len(k['ke_woche']['zeilen']) == 3


def test_ke_woche_ohne_vollstaendige_vorwoche_keine_trendzahl(ke):
    ke.tage = ke.tage[5:]
    k = ke.kacheln()['ke_woche']
    assert 'Vorwoche unvollständig' in _ke_text(k) and 'trend' not in k


def test_ke_woche_mit_luecke_markiert(ke):
    del ke.tage[8]
    k = ke.kacheln()['ke_woche']
    assert 'Woche mit Lücke: 1 von 7 Tagen ohne Beobachtung' in _ke_text(k)
    assert 'trend' not in k
    ke.gesamt = 9999
    assert 'Tages- und Wochensumme verschieden' in ke.kacheln()['ke_woche']['fehler']


# Rückverfolgung: Audit Runde 3, „heute ohne Bucket → ... noch keine Beobachtung“.
# Nächster Test test_ke_woche_mit_luecke_markiert prüft nur volle Tage;
# nur dieser unterscheidet den fehlenden offenen Tag von gemessenen Nullkosten.
@pytest.mark.parametrize('bucket_vorhanden', [False, True])
def test_ke_woche_heute_ohne_bucket_keine_gemessene_null(ke, bucket_vorhanden):
    if bucket_vorhanden:
        ke.tage[-1]['sum_totalCost'] = 0.0
    else:
        ke.tage.pop()
    k = ke.kacheln()['ke_woche']
    assert not k['fehler']
    if bucket_vorhanden:
        assert k['zeilen'][2] == {'name': 'heute bisher', 'wert': '0,00 $ (Tag noch offen)'}
    else:
        assert k['zeilen'][2] == {'name': 'heute', 'wert': 'noch keine Beobachtung'}


def _ke_modell(name, token, kosten=0):
    return dict(providedModelName=name, sum_totalTokens=token, sum_totalCost=float(kosten))


def test_ke_modelle_fenster_modelle_alle_ungepreisten_namen(ke):
    ke.modelle = [_ke_modell(f'p/m{i}', (i+1)*1000000) for i in range(7)]
    k = ke.kacheln()['ke_modelle']
    assert [r['name'] for r in k['fenster_modelle']] == [f'm{i}' for i in reversed(range(7))]
    assert '+6 weitere' in _ke_text(k) and 'm6' in _ke_text(k)
    assert len(k['zeilen']) <= 5


def test_ke_modelle_cent_segmente_keine_riesen_zahl(ke):
    ke.modelle = [_ke_modell('a', 100, 19.23), _ke_modell('b', 200, 3.17)]
    # Audit Runde 3: der echte Kachelpfad muss die Cent-Segmente liefern,
    # nicht nur die isolierte Hilfsfunktion; keine exakten internen Gewichte.
    segmente = ke.kacheln()['ke_modelle']['segmente']
    assert {s['name'] for s in segmente} == {'a', 'b'}
    assert sum(s['anteil'] for s in segmente) == 100
    assert max(s['anzahl'] for s in segmente) <= 10**9


# Rückverfolgung: Audit Runde 3, „Alle Tageskosten ... unter 0,005 $“.
# Nächster Test: test_ke_woche_fenster_tage_15_tage_wie_lf0 benutzt ganze
# Dollar; nur dieser fängt den Verlust der Liste durch Cent-Rundung.
@pytest.mark.parametrize('kosten', [0.0, 0.001, 0.0049])
def test_ke_woche_subcent_tagesliste_bleibt_vollstaendig(ke, kosten):
    for r in ke.tage:
        r['sum_totalCost'] = kosten
    k = ke.kacheln()
    tage = k['ke_woche']['fenster_tage']
    assert len(tage) == 15
    # Runde 5: formatierter Fensterwert, unveränderte Rohkosten/lf0.
    assert [r['kosten'] for r in tage] == [r['wert'] for r in k['lf0']['zeilen']] == [kosten] * 15
    assert [r['wert'] for r in tage] == [cq._zahl_de(kosten) + ' $'] * 15
    assert 'heute (angebrochen)' in tage[-1]['name']
    assert all(r['fenster_anteil'] == (100 if kosten else 0) for r in tage)
    assert all(r['anteil'] == 0 for r in tage)


# Rückverfolgung: Audit Runde 3, „ke_modelle bekommt ... keine Kreissegmente“.
# Nächster Test: test_ke_modelle_cent_segmente_keine_riesen_zahl hat zwei
# Namen; hier werden Anbieterpfade addiert und ungepreiste Namen ausgeschlossen.
def test_ke_modelle_kreis_aggregiert_pfade(ke):
    ke.modelle = [_ke_modell('p/a', 10, 3), _ke_modell('q/a', 20, 2),
                  _ke_modell('p/b', 30, 5), _ke_modell('p/c', 40)]
    k = ke.kacheln()['ke_modelle']
    assert [(s['name'], s['wert'], s['anteil']) for s in k['segmente']] == [
        ('a', 5.0, 50), ('b', 5.0, 50)]
    assert len(k['zeilen']) <= 5


def test_ke_modelle_markiert_verbrauch_ohne_preis(ke):
    ke.modelle = [_ke_modell(f'm{i}', 1, 100-i) for i in range(10)]
    ke.modelle += [_ke_modell('p/ungepreist', 2000000), _ke_modell('q/ungepreist', 3000000)]
    k = ke.kacheln()['ke_modelle']
    assert 'Verbrauch ohne Preis' in _ke_text(k) and '5,0 Mio Token' in _ke_text(k)
    q = next(q for q in ke.lf.queries if q['dimensions'] == [{'field': 'providedModelName'}])
    assert q['config']['row_limit'] == 1000


def test_ke_modelle_z5_summe_je_anzeigename(ke):
    ke.modelle = [_ke_modell('p/a', 2000000), _ke_modell('q/a', 2000000),
                  _ke_modell('r/a', 2000000), _ke_modell('b', 5000000), _ke_modell('c', 1)]
    k = ke.kacheln()['ke_modelle']
    assert k['fenster_modelle'][0] == {'name': 'a', 'wert': '6,0 Mio Token'}
    assert '+2 weitere' in _ke_text(k) and '+4' not in _ke_text(k)


def test_ke_modelle_gleicher_name_ein_pfad_ohne_preis(ke):
    ke.modelle = [_ke_modell('p/a', 7000000, 10), _ke_modell('q/a', 2000000)]
    k = ke.kacheln()['ke_modelle']
    assert k['fenster_modelle'] == [{'name': 'a', 'wert': '2,0 Mio Token'}]
    assert 'Verbrauch ohne Preis' in _ke_text(k) and 'weitere' not in _ke_text(k)


def test_ke_modelle_abschneiden_bei_1000_zeilen_ohne_z4(ke):
    ke.modelle = [_ke_modell(f'p{i}/a', 1, 1) for i in range(1000)]
    text = _ke_text(ke.kacheln()['ke_modelle'])
    assert 'Liste bei 1.000 abgeschnitten' in text and 'weitere Modelle' not in text


@pytest.mark.parametrize('go,nein,fehler,unlesbar', [(13, 7, 3, 2), (4, 19, 8, 1)])
def test_ke_nein_zeigt_laeufe_ohne_urteil(ke, go, nein, fehler, unlesbar):
    # Audit Runde 3: selbst gewählte Attrappen, keine übernommenen Live-Zahlen.
    ke.urteile = [dict(stringValue=n, count_count=v) for n, v in
                  [('GO', go), ('NO-GO', nein), ('LAUF-FEHLER', fehler), ('UNPARSBAR', unlesbar)]]
    k = ke.kacheln()['ke_nein']
    ohne = fehler + unlesbar
    prozent_ohne = round(100 * ohne / (go + nein + ohne))
    assert k['nenner'] == go + nein
    assert k['prozent'] == pytest.approx(100 * nein / (go + nein))
    assert f'Prüfläufe ohne Urteil: {ohne} ({prozent_ohne} %)' in _ke_text(k)


def _ke_score(ticket, run, wert, timestamp):
    return dict(id=f'ticket-{ticket}-merge-{run}-1', value=wert, timestamp=timestamp)


# Rückverfolgung: Audit Runde 3, „echten ... Werte ... sind JSON-Booleans“.
# Nächster Test test_ke_merge_erstlauf_je_ticket hat nur int 0/1;
# dieser fährt den Sammler samt Score-Leser mit der echten JSON-Wertform.
def test_ke_merge_json_booleans_werden_gezaehlt(ke):
    ke.scores = json.loads('''[
        {"id":"ticket-71-merge-100-1","value":false,"timestamp":"2026-12-10T00:00:00Z"},
        {"id":"ticket-71-merge-101-1","value":true,"timestamp":"2026-12-11T00:00:00Z"},
        {"id":"ticket-72-merge-200-1","value":true,"timestamp":"2026-12-11T00:00:00Z"}
    ]''')
    k = ke.kacheln()['ke_merge']
    assert not k['fehler']
    assert k['tickets'] == 2 and k['prozent'] == 50
    assert k['laeufe'] == 3 and '67 % (3 Läufe)' in _ke_text(k)


def test_ke_merge_erstlauf_je_ticket(ke):
    ke.scores = [_ke_score(1, 10, 0, '2026-12-10T00:00:00Z'),
                 _ke_score(1, 11, 1, '2026-12-11T00:00:00Z'),
                 _ke_score(2, 20, 1, '2026-12-11T00:00:00Z')]
    k = ke.kacheln()['ke_merge']
    assert k['tickets'] == 2 and k['prozent'] == 50
    assert '67 % (3 Läufe)' in _ke_text(k)
    ke.scores = []
    k = ke.kacheln()['ke_merge']
    assert 'keine Beobachtung' in _ke_text(k) and 'prozent' not in k


def test_ke_merge_fenster_30_volle_tage_haupt_und_neben(ke):
    ke.scores = [_ke_score(1, 10, 0, '2026-11-12T23:59:59Z'),
                 _ke_score(1, 11, 1, '2026-11-13T00:00:00Z'),
                 _ke_score(2, 20, 0, '2026-11-14T00:00:00Z'),
                 _ke_score(2, 21, 1, '2026-11-13T00:00:00Z'),
                 _ke_score(3, 30, 1, '2026-12-13T00:00:00Z')]
    k = ke.kacheln()['ke_merge']
    assert k['tickets'] == 1 and k['prozent'] == 0 and k['laeufe'] == 3
    assert '67 % (3 Läufe)' in _ke_text(k)


def test_ke_runden_bis_freigabe_aus_buch(ke, monkeypatch):
    import pruef_runden as pr
    # W13 E8a Runde 3: Buchleser erhaelt das verbleibende Zeitbudget als Keyword.
    monkeypatch.setattr(pr, 'runden_je_plan', lambda **kw: dict(mittel=2.5, median=2.5,
        freigegeben=2, offen=1, beginn='2026-11-19', runden=[3, 2]))
    k = ke.kacheln()['ke_runden']
    # Runde 5: Zahl und Erklärung getrennt, kein langer/doppelter Haupttext.
    assert k['text'] == '2,5'
    assert 'Runden bis zur Freigabe laut Buch (Plan-Prüfung)' in _ke_text(k)
    assert 'Audit-Runden: heute nicht lieferbar' in _ke_text(k)


def test_e8a_kachel_zeigt_aufbau_text(ke, monkeypatch):
    # W13 E8a Runde 3: Buchleser erhaelt das verbleibende Zeitbudget als Keyword.
    # W13 E8a: echter Buchleser -> _lf_lesen-Thread -> Kachel, keine Teilzahl.
    import pruef_runden as pr
    def lesen(**kw):
        raise pr.BuchWirdEingelesen(7, 42)
    monkeypatch.setattr(pr, 'runden_je_plan', lesen)
    k = ke.kacheln()['ke_runden']
    assert k['fehler'] == 'Buch wird eingelesen: 7 von 42'
    assert '7 von 42' in str(k)
    assert 'mittel' not in k and 'freigegeben' not in k


@pytest.mark.parametrize('warm', [False, True])
def test_e8a_knappes_restbudget_zeigt_aufbau_text(ke, tmp_path, monkeypatch, warm):
    # RED: knapper Rest wird nicht an den Buchleser gegeben; warme Stat-Schleife
    # prueft gar keine Frist. Echt: langfuse -> _lf_lesen -> Buch -> Kachel.
    import pruef_runden as pr
    from types import SimpleNamespace
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage'))
    ordner = tmp_path / 'buch'
    ordner.mkdir()
    papier = tmp_path / 'PLAN.md'
    papier.write_text('# Plan', encoding='utf-8')
    monkeypatch.setattr(pr, 'git_orte', lambda: (tmp_path, ordner))
    for i in range(3):
        b = pr.Buch('plan', [papier], papier, f'budget-{i}', '', ticket='ticket-42',
                    stufe='leicht', uhr=lambda: '2026-11-19T00:00:00+00:00')
        b.eintrag['plan_doc'] = 'PLAN.md'
        b.beenden(0, [{'adapter_exit': 0, 'returncode': 0, 'verdict': 'GO', 'model': 'fixture'}])
    if warm:
        pr.runden_je_plan()
    uhr = [0.0]
    buch_uhr = [0.0]
    monkeypatch.setattr(cq, '_lf_uhr', lambda: uhr[0])
    def scores():
        # Fixture-Rest 1,5 s: deutlich kleiner als die normale Buch-Lesezeit.
        uhr[0] = cq.LF_BUDGET_S - 1.5
        return []
    monkeypatch.setattr(cq, '_lf_merge_scores', scores)
    monkeypatch.setattr(pr, 'time', SimpleNamespace(monotonic=lambda: buch_uhr[0]))
    echt = Path.stat
    def stat(p, *a, **kw):
        if p.parent == ordner and p.suffix == '.json':
            buch_uhr[0] += 0.75  # Uhr statt Schlafen: auch warme Eintraege kosten Zeit.
        return echt(p, *a, **kw)
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'stat', stat)
        k = ke.kacheln()['ke_runden']
    assert k['fehler'].startswith('Buch wird eingelesen: ')
    assert 'von 3' in k['fehler']
    assert 'mittel' not in k and 'freigegeben' not in k
    assert pr.runden_je_plan()['freigegeben'] == 1


def test_ke_zeilenbudget_je_kachel(ke):
    ke.modelle = [_ke_modell(f'm{i}', 1, 10) for i in range(4)]
    ke.modelle += [_ke_modell(f'p{i}/ungepreist', 1) for i in range(996)]
    k = ke.kacheln()
    assert len(k['ke_modelle']['zeilen']) == 5
    # Runde 5 entfernt die doppelte Merge-Hauptzahl-Zeile, nicht die Inhalte.
    assert len(k['ke_merge']['zeilen']) == 4
    assert len(k['ke_runden']['zeilen']) == 5
    assert all(len(k[i]['zeilen']) <= 5 for i in k if i.startswith('ke_'))


def test_zahl_de_tausenderpunkt_und_komma():
    assert cq._zahl_de(55493613769, token=True) == '55,5 Mrd'
    assert cq._zahl_de(9328.68) == '9.329'
    assert cq._zahl_de(12.5) == '12,50'


# W9-G notwendigkeit: muss. Plan G Testliste; naechster Bestand fuer alle
# Zahlen-Tests: test_langfuse_quelle_mit_attrappe_liest_metrics (nur Frische).
# Gefangene neue Fehler: fehlende Zahlen, falsche Nenner/Fenster, stumme
# Teilfehler, Kosten- statt Anzahl-Ranking und unbeschraenkte Netzwartezeit.
# Attrappen fangen Rechnung/Form/Fristen, nicht API-Drift oder echte Preise.
@pytest.fixture
def lf_g(monkeypatch):
    import spuren_backend as sb
    from datetime import UTC
    from copy import deepcopy
    # V7 (Nachtrag Luecke 6 U1 #5029): Eingabe-Daten aus tests/fixtures statt docs/belege (Papier, fehlt im Export).
    probe = json.loads((Path(__file__).parent / 'fixtures/cockpit_w9/langfuse_probe.json').read_text(encoding='utf-8'))['abfragen']
    jetzt = datetime(2026, 12, 13, 13, 32, tzinfo=UTC)
    queries = []
    for name in ('LANGFUSE_BASE_URL', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY'):
        monkeypatch.setenv(name, 'DUMMY-NICHT-ECHT')
    def anfrage(methode, pfad, params):
        assert methode == 'GET' and pfad == '/api/public/v2/metrics'
        q = json.loads(params['query'])
        queries.append(q)
        if q.get('timeDimension') == {'granularity': 'minute'}:
            return {'data': [{'time_dimension': '2026-12-13T13:31:00Z', 'count_count': 7}]}
        if q.get('timeDimension') == {'granularity': 'day'} and q['view'] == 'scores-numeric':
            return {'data': []}  # W12: Probe enthaelt nur die bisherigen 30d-Scores
        if q.get('timeDimension') == {'granularity': 'day'}:
            key = 'kosten_je_tag_14d'
        elif q['view'] == 'scores-categorical':
            key = 'pruef_urteil_30d'
        elif q['view'] == 'scores-numeric':
            key = q['filters'][0]['value'] + '_30d'
        elif q['dimensions'] == [{'field': 'tags'}]:
            key = 'kosten_je_tagkombination_7d'
        elif not q['dimensions']:
            return {'data': [{'sum_totalCost': 10000}]}
        elif q['orderBy'][0]['field'] == 'count_count':
            key = 'lf5_beobachtungen_je_modell'
        else:
            key = 'kosten_je_modell_7d'
        return {'data': deepcopy(probe[key]['daten'])}
    monkeypatch.setattr(sb, '_anfrage', anfrage)
    return SimpleNamespace(jetzt=jetzt, queries=queries, anfrage=anfrage, sb=sb, probe=probe)


def test_langfuse_zahlen_aus_antwort(lf_g):
    d = cq.langfuse(jetzt=lf_g.jetzt)
    ce.schema_pruefen('langfuse', d)
    for key in ('kosten_je_tag_14d', 'kosten_je_modell_7d', 'pruef_urteil_30d', 'fund_bestaetigt_30d'):
        assert d['zahlen'][key]['daten'] == lf_g.probe[key]['daten']


def test_kostenkacheln_lassen_sitzungs_pakete_aus(lf_g, monkeypatch):
    """Faengt springende Kosten-Kacheln durch nachgetragene Sitzungs-Pakete.
    Nachbar test_langfuse_zahlen_aus_antwort prueft nur Antworten ohne Pakete.
    Grenze: echter Quellen-/Kachelpfad, nicht die Langfuse-Filter-Schnittstelle.
    Rueckverfolgung: BAUPLAN_SYS-MODELLWAHL-NEU-01.md, Messen (W-MW-1),
    Ebene B: „nichts Altes wird umgedeutet“.
    """
    vorher = cq.langfuse(jetzt=lf_g.jetzt)
    lf_g.queries.clear()
    ausschluss = dict(column='name', operator='does not contain',
                      value='cli_adapter.sitzung', type='string')
    kostenabfragen = []

    def mit_paket(methode, pfad, params):
        q = json.loads(params['query'])
        antwort = lf_g.anfrage(methode, pfad, params)
        if q['view'] == 'observations' and any(m['measure'] == 'totalCost' for m in q['metrics']):
            kostenabfragen.append(q)
            if ausschluss not in q['filters']:
                for zeile in antwort['data']:
                    zeile['sum_totalCost'] += 123.45  # erfundener Sitzungs-Verbrauch
        return antwort

    monkeypatch.setattr(lf_g.sb, '_anfrage', mit_paket)
    nachher = cq.langfuse(jetzt=lf_g.jetzt)
    for key in ('kosten_je_tag_14d', 'kosten_je_modell_7d', 'gesamtkosten_7d',
                'kosten_je_tagkombination_7d'):
        assert nachher['zahlen'][key] == vorher['zahlen'][key]
    for key in ('ke_woche', 'lf0', 'ke_modelle', 'lf1'):
        assert nachher['kacheln'][key] == vorher['kacheln'][key]
    assert len(kostenabfragen) == 4
    assert all(q['filters'] == [ausschluss] for q in kostenabfragen)
    urteile = next(q for q in lf_g.queries if q['view'] == 'scores-categorical')
    assert urteile['filters'] == [dict(column='name', operator='=',
                                      value='pruef_urteil', type='string')]
    assert len(lf_g.queries) == 10  # keine zusaetzliche Abfrage


def test_nogo_quote_rechnung(lf_g):
    # W10: Kennung verschoben; Nenner unverändert, Ausfälle nun eigene Zeile.
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['ke_nein']
    assert k['nenner'] == 9814 and k['prozent'] == pytest.approx(47.48318728)
    werte = {r['stringValue']: r['count_count'] for r in lf_g.probe['pruef_urteil_30d']['daten']}
    # Auch die Fixture-Kategorie ohne GO/NO-GO ist ein Lauf ohne Urteil.
    ohne = sum(v for n, v in werte.items() if n not in ('GO', 'NO-GO'))
    # Runde 5: doppelte Hauptzahl entfällt; Quellbezug statt alter Zeilenposition.
    zeile = next(z for z in k['zeilen'] if z['name'] == 'Prüfläufe ohne Urteil')
    assert cq._zahl_de(ohne, stellen=0) in zeile['wert']


def test_block_fehler_sichtbar(lf_g, monkeypatch):
    def fehler(*args):
        q = json.loads(args[2]['query'])
        if q.get('timeDimension') == {'granularity': 'day'}:
            raise lf_g.sb.SpurenBackendFehler('Attrappe HTTP 503')
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', fehler)
    d = cq.langfuse(jetzt=lf_g.jetzt)
    assert d['zahlen']['kosten_je_tag_14d']['fehler']
    assert d['kacheln']['ke_woche']['fehler']
    assert d['zahlen']['pruef_urteil_30d']['daten']
    assert 'sieben_tage' not in d['kacheln']['ke_woche']


# Rückverfolgung: Plan G Fehlerfall sichtbar (3): „Alle Abfragen scheitern
# oder die Frische-Abfrage scheitert: der heutige Ausfall-Pfad der Quelle“.
# Nächster Test test_block_fehler_sichtbar prüft nur einen Teilfehler;
# nur dieser Test fängt einen fälschlich erfolgreichen Gesamt-Zahlen-Ausfall.
def test_langfuse_alle_zahlen_fehlgeschlagen(lf_g, monkeypatch, capsys):
    def fehler(*args):
        q = json.loads(args[2]['query'])
        if q.get('timeDimension') == {'granularity': 'minute'}:
            return lf_g.anfrage(*args)
        raise lf_g.sb.SpurenBackendFehler('Attrappe HTTP 503')
    monkeypatch.setattr(lf_g.sb, '_anfrage', fehler)
    # Echter CLI-Einstieg: Exit 1 wird vom Sammler als ausgefallen gewertet.
    monkeypatch.setitem(cq.LESER, 'langfuse', lambda: cq.langfuse(jetzt=lf_g.jetzt))
    assert cq.main(['langfuse']) == 1
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert 'alle Zahlenabfragen fehlgeschlagen' in ausgabe.err
    assert len(lf_g.queries) == 1  # nur die erfolgreiche Frische-Attrappe


# Rückverfolgung: Plan G Darstellung: „Tagesreihe 15 Zeilen = 14 volle
# UTC-Tage + heute angebrochen“; Audit Runde 4: Nulltage mit Grund sichtbar.
# Nächster Test test_zeitfenster_15_zeilen hat positive Werte, fängt den
# ausschließlich bei Nullsummen leeren Diagrammpfad nicht.
@pytest.mark.parametrize('leere_antwort', [False, True])
def test_langfuse_nulltage_bleiben_sichtbar(lf_g, monkeypatch, leere_antwort):
    def nulltage(*args):
        antwort = lf_g.anfrage(*args)
        if json.loads(args[2]['query']).get('timeDimension') == {'granularity': 'day'}:
            if leere_antwort:
                antwort['data'] = []
            else:
                for row in antwort['data']:
                    row.update(sum_totalTokens=0, sum_totalCost=0, count_count=0)
        return antwort
    monkeypatch.setattr(lf_g.sb, '_anfrage', nulltage)
    kacheln = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']
    # W10: Tokenkachel entfällt, die Tagesreihe lebt im Wochenfenster weiter.
    # Runde 5: Fenster zeigt formatierte Dollar; Rechenprobe auf Rohkosten.
    for ident, feld in [('ke_woche', 'kosten'), ('lf0', 'wert')]:
        zeilen = kacheln[ident]['fenster_tage'] if ident == 'ke_woche' else kacheln[ident]['zeilen']
        assert len(zeilen) == 15
        assert all(z[feld] == 0 and z['anteil'] == 0 for z in zeilen)
        assert all('keine Beobachtung' in z['name'] for z in zeilen)
        assert 'heute (angebrochen)' in zeilen[-1]['name']
    assert kacheln['ke_woche']['sieben_tage'] == 0
    assert kacheln['lf0']['heute'] == kacheln['lf0']['sieben_tage'] == 0


def test_kosten_je_set_nolese(lf_g):
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['lf1']
    assert k['nicht_lieferbar'] and 'welle:' in k['text'] and '0 USD' in k['text']
    assert k['zeilen'] == []


# Rückverfolgung: Audit terra Runde 2, cockpit_quellen.py:1773:
# „Sind die beiden Antworten trotz weniger als 1.000 Zeilen widersprüchlich,
# ist diese Aussage nicht belegt.“
# Nächster Test: test_kosten_je_set_nolese prüft nur den Grund bei null
# Welle-Kosten; neu: unabhängige Gesamtkosten nie unbelegt als ungetaggt.
# Fängt den echten Quellen-/Kachelpfad, nicht API-Konsistenz im Echtbetrieb.
@pytest.mark.parametrize('tagkosten', [0, 250, 10000, None])
def test_set_nullkosten_widerspruch_sichtbar(lf_g, monkeypatch, tagkosten):
    def tags(*args):
        if json.loads(args[2]['query'])['dimensions'] == [{'field': 'tags'}]:
            return {'data': [] if tagkosten is None else [
                {'tags': ['welle:ticket-4052'], 'sum_totalCost': 0},
                {'tags': [], 'sum_totalCost': tagkosten}]}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', tags)
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['lf1']
    assert k['nicht_lieferbar'] and k['zeilen'] == []
    assert k['getaggt'] == 0 and k['gesamt'] == 10000
    assert 'prozent' not in k and '%' not in k['text']
    if tagkosten == 10000:
        assert '10000.00 USD ohne Welle-Tag' in k['text']
        assert 'widersprechen' not in k['text']
    else:
        assert '10000.00 USD ohne Welle-Tag' not in k['text']
        assert 'widersprechen' in k['text'] and 'Zuordnung unbelegt' in k['text']
    assert 'Prüfstand' in k['text'] and 'im Takt neu geprüft' in k['text']


def test_set_ranking_nur_mit_anteil(lf_g, monkeypatch):
    def tags(*args):
        q = json.loads(args[2]['query'])
        if q['dimensions'] == [{'field': 'tags'}]:
            return {'data': [{'tags': ['welle:ticket-4052'], 'sum_totalCost': 2500},
                             {'tags': [], 'sum_totalCost': 7500}]}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', tags)
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['lf1']
    assert k['getaggt'] == 2500 and k['gesamt'] == 10000 and k['prozent'] == 25
    assert 'unvollständige getaggte Teilmenge' in k['text'] and 'getaggt' in k['text']
    assert len(k['zeilen']) == 1


def test_set_anteil_nenner_und_abschneiden(lf_g, monkeypatch):
    rows = [{'tags': ['welle:ticket-4052'], 'sum_totalCost': 2500}]
    def tags(*args):
        if json.loads(args[2]['query'])['dimensions'] == [{'field': 'tags'}]:
            return {'data': rows}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', tags)
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['lf1']
    assert k['gesamt'] == 10000 and k['prozent'] == 25
    rows[:] = [{'tags': [f'welle:ticket-{i}'], 'sum_totalCost': 1} for i in range(1000)]
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['lf1']
    assert 'abgeschnitten, Anteil unbelegt' in k['text'] and 'prozent' not in k
    assert '%' not in k['text']


def test_ohne_zugang_unveraendert(monkeypatch):
    test_langfuse_quelle_ohne_zugang_kein_zugriff(monkeypatch)


def test_zeitfenster_15_zeilen(lf_g):
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']
    # W10 ersetzt Token durch Kosten; dieselbe 15-Tage-Zeitreihe bleibt geprüft.
    reihe = k['ke_woche']['fenster_tage']
    assert len(reihe) == 15
    assert 'heute (angebrochen)' in reihe[-1]['name']
    rows = lf_g.probe['kosten_je_tag_14d']['daten']
    # Runde 5: gerundete Anzeige nicht als Rechengrundlage verwenden.
    assert sum(r['kosten'] for r in reihe) == pytest.approx(sum(r['sum_totalCost'] for r in rows))
    assert sum(r['anteil'] for r in reihe) == 100


def test_heute_ohne_bucket(lf_g, monkeypatch):
    def ohne(*args):
        result = lf_g.anfrage(*args)
        if json.loads(args[2]['query']).get('timeDimension') == {'granularity': 'day'}:
            result['data'] = result['data'][:-1]
        return result
    monkeypatch.setattr(lf_g.sb, '_anfrage', ohne)
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['lf0']
    assert k['heute'] == 0 and 'heute: noch keine Beobachtung' in k['text']


def test_from_mitternacht_utc(lf_g):
    cq.langfuse(jetzt=lf_g.jetzt)
    q = next(q for q in lf_g.queries if q.get('timeDimension') == {'granularity': 'day'})
    assert datetime.fromisoformat(q['fromTimestamp']) == datetime(2026, 11, 29, tzinfo=timezone.utc)
    assert datetime.fromisoformat(q['toTimestamp']) == lf_g.jetzt
    for q in lf_g.queries:
        if not q.get('timeDimension'):
            assert datetime.fromisoformat(q['toTimestamp']) == lf_g.jetzt.replace(hour=0, minute=0)


def test_abfrage_budget(lf_g, monkeypatch):
    cq.langfuse(jetzt=lf_g.jetzt)
    # W12 E1 verlangt exakt einen neuen Metrics-GET fuer fund_bestaetigt.
    # V7: fachliche Erweiterung, keine Budget-/Fristlockerung (unten weiter <=9).
    assert len(lf_g.queries) == 10
    tick = [0.0]
    monkeypatch.setattr(cq, '_lf_uhr', lambda: tick[0])
    def langsam(*args):
        r = lf_g.anfrage(*args)
        tick[0] += 10
        return r
    monkeypatch.setattr(lf_g.sb, '_anfrage', langsam)
    lf_g.queries.clear()
    d = cq.langfuse(jetzt=lf_g.jetzt)
    assert len(lf_g.queries) <= 9
    assert d['zahlen']['kosten_je_tag_14d']['daten']
    assert 'Budget 90 s' in d['zahlen']['merge_scores']['fehler']
    assert 'Budget 90 s' in d['zahlen']['pruef_runden']['fehler']


def test_haengende_abfrage(lf_g, monkeypatch):
    import threading
    freigabe = threading.Event()
    fertig = threading.Event()
    # 0.02 s ist nur die Testnaht, Produktfrist 10 s unveraendert (G).
    monkeypatch.setattr(cq, 'LF_FRIST_S', 0.02)
    def haengt(*args):
        if json.loads(args[2]['query']).get('timeDimension') == {'granularity': 'day'}:
            try:
                freigabe.wait()
                return {'data': []}
            finally:
                fertig.set()
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', haengt)
    try:
        d = cq.langfuse(jetzt=lf_g.jetzt)
        assert 'nicht abgerufen (Frist' in d['zahlen']['kosten_je_tag_14d']['fehler']
        assert d['zahlen']['pruef_urteil_30d']['daten']
    finally:
        freigabe.set()
        assert fertig.wait(5), 'Haengende Test-Attrappe nicht beendet'

# W10: alte Kachel-IDs (to_*, lf2/lf4/lf5) durch ke_* ersetzt; Abmeldung im Commit-Trailer.
def test_ke_modelle_eigene_abfrage(lf_g):
    # W10: Beobachtungszählung entfällt; vollständige Kosten/Token-Projektion.
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['ke_modelle']
    q = next(q for q in lf_g.queries if q['dimensions'] == [{'field': 'providedModelName'}])
    assert q['config']['row_limit'] == 1000
    assert q['metrics'] == [{'measure': 'totalCost', 'aggregation': 'sum'}, {'measure': 'totalTokens', 'aggregation': 'sum'}]
    assert len(k['zeilen']) <= 5 and not k['fehler']
    assert not any(q.get('orderBy') == [{'field': 'count_count', 'direction': 'desc'}] for q in lf_g.queries)


# Rückverfolgung: Audit-Einwand terra Lauf 20261213T170559, Klasse Kern:
# „Die Top-Modell-Kachel bleibt ohne Modelle und ohne Erklärung, obwohl die
# Abfrage Daten geliefert hat.“ Nächster Test: test_langfuse_nulltage_bleiben_sichtbar
# prüft Tagesbalken, nicht Modellnamen bei Nullkosten oder eine leere Modellantwort.
@pytest.mark.parametrize('leere_antwort', [False, True])
def test_ke_modelle_nullkosten_modelle_sichtbar(lf_g, monkeypatch, leere_antwort):
    rows = [] if leere_antwort else [
        {'providedModelName': 'modell-a', 'sum_totalCost': 0.0, 'sum_totalTokens': 100},
        {'providedModelName': 'modell-b', 'sum_totalCost': 0.0, 'sum_totalTokens': 200},
    ]

    def modelle(*args):
        q = json.loads(args[2]['query'])
        if (q['dimensions'] == [{'field': 'providedModelName'}]
                and q.get('orderBy') == [{'field': 'sum_totalCost', 'direction': 'desc'}]):
            return {'data': rows}
        return lf_g.anfrage(*args)

    monkeypatch.setattr(lf_g.sb, '_anfrage', modelle)
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['ke_modelle']
    assert not k['fehler']
    if leere_antwort:
        assert k['zeilen'] == [] and k['fenster_modelle'] == []
        assert 'keine Modelle im Fenster' in k['text']
    else:
        # W10: Nullkosten nicht als Kostenanteile, sondern alle im Fenster.
        assert k['fenster_modelle'] == [{'name': 'modell-b', 'wert': '200 Token'}, {'name': 'modell-a', 'wert': '100 Token'}]
        assert 'Verbrauch ohne Preis' in k['zeilen'][0]['name']
        assert 'alle Kosten 0 USD im Fenster, keine Verteilung' in k['text']


def test_ke_modelle_ohne_modellname_und_limit(lf_g, monkeypatch):
    # W10: derselbe API-Grenzfall wird jetzt als Token ohne Preis ausgewiesen.
    def viele(*args):
        q = json.loads(args[2]['query'])
        if q['dimensions'] == [{'field': 'providedModelName'}]:
            return {'data': [_ke_modell(None, 3000), _ke_modell('', 2000)] +
                    [_ke_modell(f'm{i}', 1) for i in range(998)]}
        return lf_g.anfrage(*args)
    monkeypatch.setattr(lf_g.sb, '_anfrage', viele)
    k = cq.langfuse(jetzt=lf_g.jetzt)['kacheln']['ke_modelle']
    assert k['fenster_modelle'][0] == {'name': 'ohne Modellnamen', 'wert': '5.000 Token'}
    assert len(k['fenster_modelle']) == 999
    assert 'Liste bei 1.000 abgeschnitten' in _ke_text(k)


@pytest.mark.parametrize("nachweis,zusatz", [
    ("Fester Halt: Zugangsdaten/Anmeldung", "fester Halt Zugangsdaten/Anmeldung"),
    ("Versuch: x\nFehlermeldung: Zugriff verweigert", "Versuch, Befehl und Meldung am Link"),
])
def test_offen_zeile_mit_nachweis(monkeypatch, nachweis, zusatz):
    # Naechster test_halte_beide_echten_zeilenformen hat keinen Nachweis.
    monkeypatch.setattr(ht, "_alter", lambda zeit: "3 Tage alt")
    zeile = ht._eintrag(2818, {"art": "handgriff", "k": {
        "createdAt": "2026-11-26T12:00:00Z", "url": "https://example.test/1",
        "body": "Handgriff: Anmelden\nVorbereitet: x\nWarum nur Hans: Konto\n" + nachweis}})
    assert "Warum nur Hans: Konto (Nachweis: " + zusatz + ") · " in zeile
    d = cq.halte_parse("Offen in der Abhak-Ansicht: 1\n" + zeile)
    ce.schema_pruefen("halte", d)
    assert d["nicht_lesbar"] == [] and len(d["handgriffe"]) == 1
    assert d["handgriffe"][0]["befehl"] == "x"
    assert d["handgriffe"][0]["text"] == "Anmelden"
    assert d["handgriffe"][0]["alter_tage"] == 3


def test_halte_beide_echten_zeilenformen(monkeypatch):
    # Echte Zeilen aus dem produktiven _eintrag, der auch `offen` formatiert.
    # _alter ist eine Uhr-Grenze; wir setzen keinen echten GitHub-Aufruf ab.
    monkeypatch.setattr(ht, "_alter", lambda zeit: "3 Tage alt")
    hand = ht._eintrag(2818, {"art": "handgriff", "k": {
        "createdAt": "2026-11-26T12:00:00Z", "url": "https://example.test/1",
        "body": "## Handgriff\nHandgriff: Start · Dienst\nVorbereitet: python x · y\nWarum nur Hans: Konto · Rechte"}})
    prot = ht._eintrag(2818, {"art": "protokoll", "schluessel": "h4", "stellung": "an", "k": {
        "createdAt": "2026-11-26T12:00:00Z", "url": "https://example.test/2",
        "body": "Frage: A · B\nWahl: C · D\nRückholweg: E · F"}})
    d = cq.halte_parse("Offen in der Abhak-Ansicht: 2\n" + hand + "\n" + prot)
    ce.schema_pruefen("halte", d)
    assert d["nicht_lesbar"] == [] and d["offen_gesamt"] == 2
    assert d["handgriffe"][0]["alter_tage"] == 3
    assert d["handgriffe"][0]["text"] == "Start · Dienst"
    assert d["handgriffe"][0]["befehl"] == "python x · y"
    assert d["protokolle"][0]["frage"] == "A · B"
    assert d["protokolle"][0]["wahl"] == "C · D"


def test_halte_unbekanntes_alter_und_formaenderung(monkeypatch):
    text = ("Offen in der Abhak-Ansicht: 1\n"
        "- #7 · Handgriff: Start · Befehl: `x` · Warum nur Hans: Konto · Alter unbekannt · [Link](https://example.test)")
    monkeypatch.setattr(cq, "aufruf", lambda args: text)
    d = cq.halte()
    assert d["handgriffe"][0]["alter_tage"] is None
    ce.schema_pruefen("halte", d)
    d = cq.halte_parse(text + "\nneue Form")
    assert d["nicht_lesbar"] == ["neue Form"]
    with pytest.raises(ValueError):
        ce.schema_pruefen("halte", d)
    with pytest.raises(ValueError):
        cq.halte_parse("anderer Kopf")


def test_wartende_naeherung(monkeypatch):
    aufrufe = []

    def run(args):
        aufrufe.append(args)
        if Path(args[1]).name == "wartet_liste.py":
            return json.dumps([{"nr": 7, "titel": "Titel", "frage": "Frage", "stand_notiz": None}])
        assert args[args.index("--limit") + 1] == "1000"
        return json.dumps([{"number": 7, "updatedAt": "2026-11-26T12:00:00Z",
                            "labels": [{"name": "wartet-auf-hans"}], "url": "https://example.test/7"}])

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.wartende(jetzt=datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    ce.schema_pruefen("wartende", d)
    assert len(aufrufe) == 2 and d["anzahl"] == 1 and d["aelteste_tage"] == 3
    assert d["eintraege"][0]["alter_tage"] == 3
    assert d["eintraege"][0]["stand_notiz"] is None


def test_wartende_limit_laut(monkeypatch):
    def run(args):
        if Path(args[1]).name == "wartet_liste.py":
            return "[]"
        return json.dumps([{}] * cq.TICKET_LIMIT)

    monkeypatch.setattr(cq, "aufruf", run)
    with pytest.raises(ValueError, match="V17"):
        cq.wartende()


def test_wiedervorlagen_art_und_alle_parks(monkeypatch):
    roh = {"stichtag": "2026-11-29", "quellen": [{"status": "gelesen"}],
        "parks": [{"quelle": "github_ticket"}, {"quelle": "bauplan"}, {"quelle": "park_register"}], "eintraege": [
            {"art": "review_faellig", "quelle": "github_ticket", "id": "#7", "review": "2026-11-25",
              "tage_ueber": 4, "ausloeser": "prüfen", "datei": "ticket/7", "zeile": 0},
            {"art": "review_faellig", "quelle": "bauplan", "id": "E1", "review": "2026-11-29",
              "tage_ueber": 0, "ausloeser": "bauen", "datei": "plan.md", "zeile": 15},
            {"art": "messweg_fehlt"}]}

    def run(args):
        # E16: expliziter Papier-Ort und GitHub gehoeren jetzt zum Quellen-Vertrag.
        assert args[2:] == ["--json", "--alle", "--root", os.environ['KS_PAPIER_ROOT'], "--github"]
        return json.dumps(roh)

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.wiedervorlagen()
    ce.schema_pruefen("wiedervorlagen", d)
    assert d["faellig"] == 2 and d["gesamt"] == 3 and d["messweg_fehlt"] == 1
    assert d["nach_quelle"] == {"bauplan": 1, "ticket": 1, "register": 0}
    assert d["parks_nach_quelle"] == {"bauplan": 1, "ticket": 1, "register": 1}
    assert d["eintraege"][1]["datei"] == "plan.md" and d["eintraege"][1]["zeile"] == 15
    assert d["nach_art"]["review_faellig"] == 2 and d["quellen_gelesen"] == 1
    assert d["laengste_ueberfaelligkeit_tage"] == 4
    roh["quellen"][0]["status"] = "unlesbar"
    with pytest.raises(ValueError, match="nicht lesbar"):
        cq.wiedervorlagen()


def test_wiedervorlagen_faellig_ohne_ausloeser_bleibt_gueltig(monkeypatch):
    """Echter Fremdskript-Fachpfad: fehlender Abschnitt liefert null, nicht str."""
    import park_wiedervorlage as pw
    quellen, parks = [], []
    eintraege = pw._github_tickets(lambda: [{"number": 7, "url": "https://example.test/7",
        "body": "## Review-Datum\n2026-11-25\n"}], date(2026, 11, 29), quellen, parks)
    assert any(e["art"] == "review_faellig" and e["ausloeser"] is None for e in eintraege)
    roh = {"stichtag": "2026-11-29", "quellen": quellen, "parks": parks, "eintraege": eintraege}
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(roh))
    daten = cq.wiedervorlagen()
    ce.schema_pruefen("wiedervorlagen", daten)
    assert daten["faellig"] == 1 and daten["gesamt"] == 1
    assert daten["eintraege"][0]["ausloeser"] == "Quelle fehlt: Auslöser"
    assert daten["nach_art"]["ausloeser_fehlt"] == 1


def test_quarantaene_datei_test_und_git(tmp_path, monkeypatch):
    pfad = tmp_path / "liste.txt"
    pfad.write_text("# Kopf\n\na.py | Grund | nach Fix\nb.py::Klasse::test_a | wackelt | nach Messung | Hans | 2026-12-01\n", encoding="utf-8")

    def run(args):
        assert args == ["git", "log", "-1", "--format=%cI", "--", "scripts/testgate_ausnahmen.txt"]
        return "2026-11-29T12:00:00+01:00\n"

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tests_quarantaene(pfad=pfad)
    ce.schema_pruefen("tests_quarantaene", d)
    assert len(d["datei_zeilen"]) + len(d["test_zeilen"]) == 2
    assert d["test_zeilen"][0]["test"] == "Klasse::test_a"
    assert d["test_zeilen"][0]["pfad"] == "b.py"
    assert cq.quarantaene_parse("", None)["liste_geaendert"] is None


@pytest.mark.parametrize("frist", ["2026-12-06", "bis 2026-12-06"])
def test_quarantaene_frist_wie_besitzer(frist):
    d = cq.quarantaene_parse(
        f"b.py::Klasse::test_a | wackelt | nach Messung | Hans | {frist}", None)
    ce.schema_pruefen("tests_quarantaene", d)
    assert d["datei_zeilen"] == []
    assert d["test_zeilen"] == [{"pfad": "b.py", "test": "Klasse::test_a",
        "grund": "wackelt", "wieder_rein_wenn": "nach Messung",
        "zustaendig": "Hans", "bis": "2026-12-06"}]


@pytest.mark.parametrize("defekt", [
    "x | unvollständig", "x::test | Grund | Ausweg | Hans",
    "x::test | Grund | Ausweg | Hans | irgendwann",
    "x::test | Grund | Ausweg | | bis 2026-12-06",
    "x | Grund | Ausweg | unbekannt",
])
def test_quarantaene_defekte_zeile_nur_hinweis(defekt, capsys):
    d = cq.quarantaene_parse(
        "a.py|Grund|nach Fix\n" + defekt
        + "\nb.py::test_b|wackelt|nach Messung|Hans|bis 2026-12-06", None)
    ce.schema_pruefen("tests_quarantaene", d)
    assert d["datei_zeilen"] == [
        {"pfad": "a.py", "grund": "Grund", "wieder_rein_wenn": "nach Fix"}]
    assert len(d["test_zeilen"]) == 1
    assert d["test_zeilen"][0]["pfad"] == "b.py"
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ""
    assert ausgabe.err.count("Quarantäne Hinweis:") == 1
    assert defekt in ausgabe.err
    assert d["defekte_anzahl"] == 1
    assert d["defekte_zeilen"] == [2]
    assert len(d["hinweise"]) == 1
    assert d["hinweise"][0].startswith("Quarantäne Zeile 2:")


def test_quarantaene_defekte_zeilennummern_inklusive_doppelter_eintraege():
    d = cq.quarantaene_parse(
        "# Kopf\n\na.py|Grund|Ausweg\na.py|Grund|Ausweg\n"
        "b.py::test|Grund|Ausweg|Hans|2026-12-06\n"
        "b.py::test|Grund|Ausweg|Hans|2026-12-06\nkaputt", None)
    ce.schema_pruefen("tests_quarantaene", d)
    assert d["defekte_anzahl"] == 3
    assert d["defekte_zeilen"] == [4, 6, 7]
    assert len(d["hinweise"]) == 3
    assert len(d["datei_zeilen"]) == len(d["test_zeilen"]) == 1


@pytest.mark.parametrize("text", ["kaputt", "# Kopf\nkaputt\nx::test|Grund|Ausweg|Hans|irgendwann"])
def test_quarantaene_nur_defekt_ungueltig(text):
    d = cq.quarantaene_parse(text, None)
    with pytest.raises(ValueError, match="keine lesbare Zeile"):
        ce.schema_pruefen("tests_quarantaene", d)


def test_quarantaene_diagnose_in_huelle(tmp_path, monkeypatch):
    d = cq.quarantaene_parse("# Kopf\na.py|Grund|Ausweg\nkaputt", None)

    def run(args, **kwargs):
        kwargs["stdout"].write(json.dumps(d).encode("utf-8"))
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", run)
    h = ce.sammeln_quelle("tests_quarantaene", ["attrappe"], tmp_path)
    assert h["zustand"] == "ok"
    assert h["defekte_anzahl"] == 1 and h["defekte_zeilen"] == [3]
    assert h["hinweise"] == d["hinweise"]
    d = cq.quarantaene_parse("# Kopf\nkaputt", None)
    h = ce.sammeln_quelle("tests_quarantaene", ["attrappe"], tmp_path)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig"
    assert h["defekte_zeilen"] == [2]
    assert h["daten"]["datei_zeilen"][0]["pfad"] == "a.py"


def test_quarantaene_bestand_zeilenzahl(monkeypatch):
    pfad = cq.ROOT / "scripts/testgate_ausnahmen.txt"
    monkeypatch.setattr(cq, "aufruf", lambda args: "")
    d = cq.tests_quarantaene(pfad=pfad)
    anzahl = sum(bool(z.strip()) and not z.lstrip().startswith("#") for z in pfad.read_text(encoding="utf-8").splitlines())
    assert len(d["datei_zeilen"]) + len(d["test_zeilen"]) == anzahl
    ce.schema_pruefen("tests_quarantaene", d)
    from testgate_klassen import _parse_ausnahmen
    besitzer = _parse_ausnahmen(pfad.read_text(encoding="utf-8"))
    assert not besitzer.defekt
    assert {e["pfad"] for e in d["datei_zeilen"]} == set(besitzer.gueltig)
    assert {e["pfad"] + "::" + e["test"]: e["bis"] for e in d["test_zeilen"]} == {
        k: e.bis.isoformat() for k, e in besitzer.tests.items()}


def test_ci_zaehlung_und_aussagekraeftiger_lauf(monkeypatch):
    def run(args):
        # E16: Werkzeug-Pruefung statt des alten PC-Workflows, unabhaengig von GH_REPO.
        assert args[:7] == ["gh", "run", "list", "-R", "Hans-Henschel/ks-bau",
                           "--workflow", "ks-bau-pruefung.yml"]
        # E16: 100 holen, skipped entfernen, dann zehn fuer die Anzeige.
        assert args[args.index("--limit") + 1] == "100"
        return json.dumps([{"createdAt": f"2026-11-{tag}T12:00:00Z", "conclusion": ergebnis,
            "status": status, "displayTitle": str(tag), "url": f"https://example.test/{tag}"}
            for tag, ergebnis, status in [(29, "", "in_progress"), (28, "skipped", "completed"),
                (27, "failure", "completed"), (26, "success", "completed")]])

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tests_ci()
    ce.schema_pruefen("tests_ci", d)
    # E16: uebersprungene Antrag-Laeufe zaehlen nicht; Schemafeld bleibt vorhanden.
    assert d["zaehlung"] == {"success": 1, "failure": 1, "skipped": 0, "sonstige": 1}
    assert d["letzter_aussagekraeftiger"]["titel"] == "27"
    assert cq.ci_parse([])["letzter_aussagekraeftiger"] is None


@pytest.mark.parametrize('orca_pfad', ['datei', 'fehlt', 'nicht_gesetzt', 'ordner'])
def test_routinen_karte_bekommt_orca_aus_ks_orca_bin(tmp_path, monkeypatch, orca_pfad):
    """Fehler: Karten-Kind erbt KS_ORCA_BIN, findet Orca aber nicht im PATH.

    Naechster Test: test_leseprozess_ohne_fenster prueft den Prozessstart,
    nicht die Umgebung im echten Routinen-Aufruf.
    """
    import worker_tafel
    orca = tmp_path / 'orca.exe'
    if orca_pfad == 'datei':
        orca.write_bytes(b'')  # Nur Existenzbeleg; niemals ausfuehren.
    elif orca_pfad == 'ordner':
        orca.mkdir()
    monkeypatch.delenv('KS_ORCA_BIN', raising=False)
    if orca_pfad != 'nicht_gesetzt':
        monkeypatch.setenv('KS_ORCA_BIN', str(orca))
    path = str(tmp_path / 'ohne_orca')
    monkeypatch.setenv('PATH', path)
    # H3: which uebernimmt die PATHEXT-Schreibweise; selbst gesetzter Wert
    # statt vom Rechner geerbtem .EXE fuer den exakten Pfadvergleich.
    monkeypatch.setenv('PATHEXT', '.exe')
    monkeypatch.delenv('KS_KARTE_SKRIPT', raising=False)
    monkeypatch.setattr(worker_tafel, 'zeitplan_lesen', lambda: dict(
        zeitzone='Europe/Berlin', routinen=[], wachen=[]))
    aufrufe = []

    def run(args, **kw):
        env = kw.get('env')
        aufrufe.append((Path(args[1]).name, dict(os.environ if env is None else env)))
        if Path(args[1]).name == 'worker_tafel.py':
            daten = dict(handlung=[], ausgeblieben=[], verspaetet_offen=[],
                         verspaetet_offen_termine=[], laeuft=[], routinen=[], faelle=[])
        else:
            assert Path(args[1]).name == 'routinen_karte.py'
            daten = dict(zustand='gelesen', grund=None, erreichbar=True, routinen=[],
                         ausserhalb=dict(routinen=[], grund=None))
        return subprocess.CompletedProcess(args, 0, json.dumps(daten), '')

    monkeypatch.setattr(cq.subprocess, 'run', run)
    daten = cq.routinen()
    assert daten['orca_erreichbar'] is True
    assert [name for name, _ in aufrufe] == ['worker_tafel.py', 'routinen_karte.py']
    assert aufrufe[0][1]['PATH'] == path
    erwartet = str(tmp_path) + os.pathsep + path if orca_pfad == 'datei' else path
    assert aufrufe[1][1]['PATH'] == erwartet
    if orca_pfad == 'datei':
        import shutil
        assert shutil.which('orca', path=aufrufe[1][1]['PATH']) == str(orca)
    assert os.environ['PATH'] == path  # Nur das Karten-Kind bekommt den Zusatz.


# E21: Systemgrenzen sind feste Karten-/Tafel-JSON, keine echten Fremdprogramme.
@pytest.fixture
def e21(monkeypatch):
    import worker_tafel
    t = '2026-12-11T10:00:00+00:00'
    termin = dict(termin=t, start='2026-12-11T10:20:00+00:00',
                  zustand='nachgeholt', ergebnis='gelungen', grund=None, dauer_ms=4100)
    karte = dict(zustand='gelesen', grund=None, erreichbar=True,
                 routinen=[dict(name='probe', nächster_lauf=None, kosten_usd_7d=None,
                                termine=[termin])],
                 ausserhalb=dict(zustand='gelesen', grund=None, routinen=[dict(
                     id='windows:probe', welt='windows', name='KS_probe', takt_text='täglich',
                     zustand='gelungen', letzter_lauf=t, naechster_lauf=None, ticket='1839',
                     ergebnis=0, grund=None)]))
    tafel = dict(gesamt_ampel='gelb', handlung=[], ausgeblieben=[],
                 verspaetet_offen=['probe · verspätet'],
                 verspaetet_offen_termine=[dict(routine='probe', faellig=t)],
                 laeuft=[], routinen=[], faelle=[])
    plan = dict(zeitzone='Europe/Berlin', routinen=[dict(
        routine='probe', cron='0 11 * * *', bot='chef', aktiv=True)], wachen=[])
    monkeypatch.setattr(worker_tafel, 'zeitplan_lesen', lambda: plan)
    def run(args, **kw):
        if 'worker_tafel.py' in str(args[1]):
            return json.dumps(tafel)
        assert kw['timeout'] == cq.KARTE_ZEIT_S
        return json.dumps(karte, default=lambda d: d.isoformat())
    monkeypatch.setattr(cq, 'aufruf', run)
    return tafel, karte, termin


@pytest.mark.parametrize('feld,wert', [
    *[(f, v) for f in ('termin', 'zustand', 'aussen') for v in (None, 42, [], {}, True)],
    *[('start', v) for v in (42, [], {}, True)],
    *[('dauer_ms', v) for v in ([], {}, True)],
])
def test_routinen_falsche_kartentypen_k1_isoliert(e21, wert, feld):
    """M5: falsche JSON-Typen duerfen weder Quelle noch Ampel verlieren."""
    if feld == 'aussen':
        e21[1]['ausserhalb']['routinen'] = [wert]
    else:
        e21[2][feld] = wert
    d = cq.routinen()
    assert d['gesamt_ampel'] == 'gelb'
    assert d['verspaetet_offen'] == e21[0]['verspaetet_offen']
    assert d['orca_erreichbar'] is None
    assert d['nachholen_7d'] is None
    assert d['orca_grund'].startswith('Karte:')
    assert all(r['zustand'] == 'nicht_messbar' for r in d['alle_routinen'])


@pytest.mark.parametrize('teil,feld', [
    *[('zeile', f) for f in ce.SCHEMATA['routinen']['alle_routinen'][0]],
    *[('kopf', f) for f in ('orca_erreichbar', 'orca_grund', 'alle_routinen',
                           'nachholen_7d', 'drift')],
    *[('zaehler', f) for f in ('puenktlich', 'nachgeholt', 'uebersprungen',
                             'fehlgeschlagen', 'nicht_messbar')],
])
@pytest.mark.parametrize('zeilen_nr', [0, 1], ids=['orca', 'ausserhalb'])
def test_routinen_jedes_kartenschemafeld_k1_isoliert(e21, monkeypatch, teil, feld, zeilen_nr):
    """M11: jeder projizierte Kartenwert muss vor Verlassen der K1-Grenze bestehen."""
    original = cq._routinen_karte
    def defekte_projektion(karte, plan):
        neu, nachgeholt, belegt = original(karte, plan)
        if karte['zustand'] == 'gelesen':
            if teil == 'zeile':
                neu['alle_routinen'][zeilen_nr][feld] = {}
            elif teil == 'zaehler':
                neu['nachholen_7d'][feld] = {}
            else:
                neu[feld] = [] if feld in ('nachholen_7d', 'orca_grund') else {}
        return neu, nachgeholt, belegt
    # Die Naht liefert fehlerhafte Projektion; Schema/K1/Ampel bleiben echt.
    monkeypatch.setattr(cq, '_routinen_karte', defekte_projektion)
    d = cq.routinen()
    ce.schema_pruefen('routinen', d)
    assert d['gesamt_ampel'] == 'gelb'
    assert d['verspaetet_offen'] == e21[0]['verspaetet_offen']
    assert d['nachholen_7d'] is None
    assert d['orca_grund'].startswith('Karte:')


@pytest.mark.parametrize('teil,feld,wert', [
    ('aussen', 'welt', 'unbekannte-welt'), ('aussen', 'id', 42),
    ('aussen', 'name', []), ('aussen', 'takt_text', 42),
    ('aussen', 'zustand', {}), ('aussen', 'ticket', 1839),
    ('aussen', 'naechster_lauf', 'keine-zeit'),
    ('aussen', 'letzter_lauf', '2026-12-11T10:00:00'),
    ('aussen', 'grund', []), ('orca', 'nächster_lauf', 'keine-zeit'),
    ('orca', 'kosten_usd_7d', True), ('orca', 'kosten_usd_7d', float('inf')),
    ('termin', 'zustand', 42), ('termin', 'dauer_ms', True),
    ('termin', 'ergebnis', 'success'), ('termin', 'grund', []),
    ('kopf', 'erreichbar', 'yes'), ('kopf', 'zustand', 'unbekannt'),
])
def test_routinen_ungueltige_rohwerte_k1_isoliert(e21, teil, feld, wert):
    karte = e21[1]
    ziel = {'aussen': karte['ausserhalb']['routinen'][0],
            'orca': karte['routinen'][0], 'termin': e21[2], 'kopf': karte}[teil]
    ziel[feld] = wert
    d = cq.routinen()
    ce.schema_pruefen('routinen', d)
    assert d['gesamt_ampel'] == 'gelb'
    assert d['verspaetet_offen'] == e21[0]['verspaetet_offen']
    assert d['nachholen_7d'] is None
    assert d['orca_grund'].startswith('Karte:')


def test_routinen_orca_ohne_termine_zaehlung_unvollstaendig_mit_grund(e21):
    e21[1]['routinen'].append(dict(name='defekt', grund='Termin nicht bewertbar'))
    d = cq.routinen()
    ce.schema_pruefen('routinen', d)
    assert d['nachholen_7d'] is None
    assert '7-Tage-Zählung unvollständig' in d['orca_grund']
    assert 'defekt: Termin nicht bewertbar' in d['orca_grund']
    assert d['orca_erreichbar'] is True
    assert d['alle_routinen'][1]['zustand'] == 'nicht_messbar'
    assert d['alle_routinen'][1]['grund'] == 'Termin nicht bewertbar'
    assert d['alle_routinen'][0]['zustand'] == 'nachgeholt'


def test_routinen_7d_schema_verlangt_nicht_messbar(e21):
    d = cq.routinen()
    ce.schema_pruefen('routinen', d)
    d['nachholen_7d'].pop('nicht_messbar')
    # nullable meldet den umschliessenden Objektpfad, nicht das fehlende Unterfeld.
    with pytest.raises(ValueError, match=r'daten\.nachholen_7d'):
        ce.schema_pruefen('routinen', d)


def test_routinen_vertrag_neu_besteht_alter_vertrag_faellt():
    neu = dict(gesamt_ampel='gruen', anzahl_routinen=0, handlungsbedarf=[],
               ausgeblieben=[], verspaetet_offen=[], nachgeholt=[], laeuft=[], routinen=[],
               faelle=[], orca_erreichbar=None, orca_grund='Karte: Probe',
               alle_routinen=[], nachholen_7d=None, drift=[])
    ce.schema_pruefen('routinen', neu)
    alt = dict(neu, verspaetet=[], offen_chats=[])
    for key in ('verspaetet_offen', 'nachgeholt', 'orca_erreichbar', 'orca_grund',
                'alle_routinen', 'nachholen_7d', 'drift'):
        alt.pop(key)
    with pytest.raises(ValueError):
        ce.schema_pruefen('routinen', alt)


@pytest.mark.parametrize('feld', ['ausgeblieben', 'verspaetet_offen', 'nachgeholt'])
def test_routinen_ampel_gelb_bei_ausgeblieben_und_verspaetet_offen_nicht_bei_nachgeholt(e21, feld):
    tafel, karte, termin = e21
    tafel['verspaetet_offen'] = []
    tafel['verspaetet_offen_termine'] = []
    if feld != 'nachgeholt':
        tafel[feld] = ['probe']
        if feld == 'verspaetet_offen':
            tafel['verspaetet_offen_termine'] = [dict(routine='probe', faellig='2026-12-10T10:00:00Z')]
    d = cq.routinen()
    assert d['gesamt_ampel'] == ('gruen' if feld == 'nachgeholt' else 'gelb')
    ce.schema_pruefen('routinen', d)


def test_routinen_verspaetet_offen_faellt_aus_der_ampel_wenn_die_karte_denselben_termin_nachgeholt_belegt(e21):
    d = cq.routinen()
    assert d['verspaetet_offen'] == [] and d['gesamt_ampel'] == 'gruen'
    assert e21[0]['verspaetet_offen'] == ['probe · verspätet']


def test_routinen_anderer_termin_derselben_routine_nachgeholt_bleibt_gelb(e21):
    e21[2]['termin'] = '2026-12-10T10:00:00Z'
    d = cq.routinen()
    assert d['verspaetet_offen'] == ['probe · verspätet'] and d['gesamt_ampel'] == 'gelb'


def test_routinen_ohne_lesbare_karte_kein_abgleich_und_ampel_bleibt_gelb(e21):
    e21[1].update(zustand='nicht_messbar', routinen=None, erreichbar=None,
                  grund='Orca nicht erreichbar: Daten unlesbar')
    d = cq.routinen()
    assert d['verspaetet_offen'] == ['probe · verspätet'] and d['gesamt_ampel'] == 'gelb'


def test_routinen_nachgeholt_kommt_aus_den_termine_der_karte_und_faerbt_nie_die_ampel(e21):
    e21[0].update(verspaetet_offen=[], verspaetet_offen_termine=[])
    d = cq.routinen()
    assert len(d['nachgeholt']) == 1 and d['nachgeholt'][0].startswith('probe · Termin ')
    assert 'nachgeholt, Erfolg belegt' in d['nachgeholt'][0]
    assert d['gesamt_ampel'] == 'gruen' and d['nachholen_7d']['nachgeholt'] == 1


def test_routinen_nachgeholt_ordnet_ueber_scheduledfor_bei_ueberlappenden_laeufen(e21):
    import routinen_karte as rk
    from datetime import UTC, timedelta
    t = datetime(2026, 12, 11, 10, tzinfo=UTC)
    # Zwei echte, zeitlich ueberlappende Laeufe derselben Routine:
    # frueher Termin gescheitert, spaeter Termin erfolgreich nachgeholt.
    laeufe = [dict(id=str(n), scheduledFor=(t + timedelta(hours=n)).timestamp() * 1000,
                   startedAt=(t + timedelta(hours=1, minutes=20+n)).timestamp() * 1000,
                   completedAt=(t + timedelta(hours=2, minutes=n)).timestamp() * 1000,
                   status='completed', outputSnapshot={'content':
                       f'ERGEBNIS · probe · Exit {1-n} · ' + ('FEHLER' if n == 0 else 'OK')})
              for n in (0, 1)]
    tafel = e21[0]
    tafel['verspaetet_offen'] = ['probe · früher verspätet', 'probe · später verspätet']
    tafel['verspaetet_offen_termine'] = [dict(routine='probe', faellig=s.isoformat())
                                       for s in (t, t + timedelta(hours=1))]
    e21[1]['routinen'][0]['termine'] = rk.termine_bewerten(
        {'name': 'probe', 'historie_seit': t - timedelta(days=1)},
        [t, t + timedelta(hours=1)], laeufe, [], t + timedelta(hours=3))
    termine = e21[1]['routinen'][0]['termine']
    assert [(a['termin'], a['zustand'], a['ergebnis']) for a in termine] == [
        (t, 'fehlgeschlagen', 'gescheitert'),
        (t + timedelta(hours=1), 'nachgeholt', 'gelungen')]
    d = cq.routinen()
    assert d['nachgeholt'] == [
        'probe · Termin 2026-12-11 12:00 · gestartet 2026-12-11 12:21 · nachgeholt, Erfolg belegt']
    assert d['verspaetet_offen'] == ['probe · früher verspätet']
    assert d['gesamt_ampel'] == 'gelb'
    # Isoliert nur der belegte Termin: er faellt aus der Ampel, der
    # konkurrierende Erfolgs-Lauf hat den frueheren Termin nicht bestaetigt.
    tafel['verspaetet_offen'] = tafel['verspaetet_offen'][1:]
    tafel['verspaetet_offen_termine'] = tafel['verspaetet_offen_termine'][1:]
    assert cq.routinen()['gesamt_ampel'] == 'gruen'


@pytest.mark.parametrize('erreichbar', [False, True, None])
def test_alle_routinen_orca_geschlossen_zeigt_wartet_auf_orca_und_datenabfrage_scheitert_zeigt_karte_nicht_lesbar(e21, erreichbar):
    e21[1].update(erreichbar=erreichbar, routinen=None, zustand='nicht_messbar',
                  grund='Orca nicht erreichbar: automations ist keine Objektliste')
    d = cq.routinen()
    assert d['orca_erreichbar'] is erreichbar
    assert d['orca_grund'] == e21[1]['grund']
    assert d['alle_routinen'][0]['zustand'] == ('wartet_auf_orca' if erreichbar is False else 'nicht_messbar')
    assert d['nachholen_7d'] is None
    ce.schema_pruefen('routinen', d)


def test_alle_routinen_orca_nicht_erreichbar_ist_grau_ohne_alarm_und_aussen_bleibt(e21):
    e21[1].update(erreichbar=False, routinen=None, zustand='nicht_messbar', grund='Orca nicht erreichbar: zu')
    d = cq.routinen()
    assert d['alle_routinen'][0]['zustand'] == 'wartet_auf_orca'
    assert d['alle_routinen'][1]['zustand'] == 'gelungen'
    assert d['gesamt_ampel'] == 'gelb'  # nur der unverändert offene Tafel-Termin


@pytest.mark.parametrize('name,nr,ergebnis', [('wackler', 6, 'gescheitert'), ('go-nachpruefung', 13, 'unbekannt')])
def test_alle_routinen_ergebnis_gescheitert_rot_unbekannt_nie_gelungen(e21, name, nr, ergebnis):
    import routinen_karte as rk
    from datetime import UTC, timedelta
    # V7 (Nachtrag Luecke 6 U1 #5029): die zwei benutzten Orca-Laeufe aus tests/fixtures statt docs/belege (Papier).
    fixture = json.loads((Path(__file__).parent / 'fixtures/ein_dach_e0/L0_orca_runs_auszug.json').read_text(encoding='utf-8'))
    lauf = next(r for r in fixture['result']['runs'] if r['title'] == f'KS-Worker-{name} run {nr}')
    termin = datetime.fromtimestamp(lauf['scheduledFor'] / 1000, UTC)
    bewertung = rk.termine_bewerten({'name': name}, [termin], [lauf], [], termin + timedelta(hours=5))
    e21[1]['routinen'][0].update(name=name, termine=bewertung)
    d = cq.routinen()
    assert d['alle_routinen'][0]['ergebnis'] == ergebnis
    assert d['alle_routinen'][0]['ergebnis'] != 'gelungen'


def test_alle_routinen_drift_unbekannte_aufgabe_mit_namen_und_in_drift(e21):
    e21[1]['ausserhalb']['routinen'] = [dict(welt='windows', name='KS_neu', zustand='unbekannte Aufgabe', grund='fehlt in Karte')]
    d = cq.routinen()
    assert d['drift'] == ['KS_neu · unbekannte Aufgabe']
    assert d['alle_routinen'][-1]['id'] == 'windows:KS_neu'


def test_alle_routinen_auffaelliger_termin_bleibt_im_grund_nach_sauberem_lauf(e21):
    e21[2].update(zustand='uebersprungen', grund='Hauptordner steht nicht auf origin/main', dauer_ms=4100)
    e21[1]['routinen'][0]['termine'].append(dict(e21[2], termin='2026-12-11T11:00:00Z',
        zustand='puenktlich', grund=None, dauer_ms=None))
    d = cq.routinen()
    assert 'Hauptordner steht nicht auf origin/main' in d['alle_routinen'][0]['grund']
    assert 'uebersprungen' in d['alle_routinen'][0]['grund']
    assert '4 s' in d['alle_routinen'][0]['grund']


@pytest.mark.parametrize('fehler', ['exit', 'muell', 'leer', 'zeit', 'form', 'start', 'tafel'])
def test_alle_routinen_karten_prozess_fehler_isoliert_alte_felder_bleiben(e21, monkeypatch, fehler):
    alt = cq.aufruf
    def run(args, **kw):
        if 'worker_tafel.py' in str(args[1]):
            if fehler == 'tafel':
                raise subprocess.CalledProcessError(1, args)
            return alt(args, **kw)
        if fehler == 'exit':
            raise subprocess.CalledProcessError(1, args)
        if fehler == 'zeit':
            raise subprocess.TimeoutExpired(args, kw['timeout'])
        if fehler == 'start':
            raise FileNotFoundError('Probe fehlt')
        return {'muell': 'Müll', 'leer': '', 'form': '[]'}[fehler]
    monkeypatch.setattr(cq, 'aufruf', run)
    if fehler == 'tafel':
        with pytest.raises(subprocess.CalledProcessError):
            cq.routinen()  # K6 bleibt Ausfall der ganzen Quelle.
        return
    d = cq.routinen()
    assert d['gesamt_ampel'] == 'gelb' and d['verspaetet_offen'] == ['probe · verspätet']
    assert d['orca_erreichbar'] is None and d['nachholen_7d'] is None
    assert d['orca_grund'].startswith('Karte: ')
    assert all(r['zustand'] == 'nicht_messbar' for r in d['alle_routinen'])
    ce.schema_pruefen('routinen', d)


@pytest.mark.parametrize('fall', ['windows', 'ausserhalb', 'orca_zeile'])
def test_alle_routinen_eine_welt_nicht_messbar_nur_diese_zeilen(e21, fall):
    if fall == 'windows':
        e21[1]['ausserhalb']['routinen'][0].update(zustand='nicht_messbar', grund='Windows: unlesbar')
    elif fall == 'ausserhalb':
        e21[1]['ausserhalb'].update(routinen=None, grund='Außerhalb-Karte unlesbar')
    else:
        e21[1]['routinen'][0] = dict(name='probe', zustand='nicht_messbar', grund='Termin unlesbar')
    d = cq.routinen()
    assert d['alle_routinen'][0]['zustand'] == ('nicht_messbar' if fall == 'orca_zeile' else 'nachgeholt')
    assert d['alle_routinen'][1]['zustand'] == ('gelungen' if fall == 'orca_zeile' else 'nicht_messbar')
    assert d['gesamt_ampel'] == ('gelb' if fall == 'orca_zeile' else 'gruen')
    ce.schema_pruefen('routinen', d)


def test_alle_routinen_dauer_ms_aus_dem_termin_und_null_ohne_messung(e21):
    assert cq.routinen()['alle_routinen'][0]['dauer_ms'] == 4100
    e21[2]['dauer_ms'] = None
    assert cq.routinen()['alle_routinen'][0]['dauer_ms'] is None
    assert cq.routinen()['alle_routinen'][1]['dauer_ms'] is None


@pytest.mark.parametrize('defekt', ['id', 'ergebnis', 'drift', 'grund', 'zaehlung'])
def test_alle_routinen_invarianten_id_eindeutig_ergebnis_nur_orca_drift_gleich_zeilen(e21, defekt):
    d = cq.routinen()
    ce.schema_pruefen('routinen', d)
    if defekt == 'id':
        d['alle_routinen'][1]['id'] = d['alle_routinen'][0]['id']
    elif defekt == 'ergebnis':
        d['alle_routinen'][1]['ergebnis'] = 'gelungen'
    elif defekt == 'drift':
        d['drift'] = ['erfunden']
    elif defekt == 'grund':
        d['orca_grund'] = 'erfunden'
    else:
        d['nachholen_7d'] = None
    with pytest.raises(ValueError):
        ce.schema_pruefen('routinen', d)


def test_lage_daten_fuehrt_verspaetet_offen_termine_parallel_zur_liste(monkeypatch):
    import worker_tafel as wt
    from zoneinfo import ZoneInfo
    plan = dict(zeitzone='Europe/Berlin', toleranz_min=120, routinen=[dict(
        routine='probe', gruppe='system', cron='0 5 * * *', seit='2026-11-16')])
    monkeypatch.setattr(wt.ablage, 'lage_lesen', lambda: dict(laeufe=[], faelle=[],
        starts=[dict(routine='probe', gestartet='2026-11-16T07:00:00Z')], starts_tabelle=True))
    monkeypatch.setattr(wt.ablage, 'vorschlaege_lesen', lambda status: [])
    d = wt.lage_daten(plan, jetzt=datetime(2026, 11, 16, 9, tzinfo=ZoneInfo('Europe/Berlin')))
    assert len(d['verspaetet_offen']) == len(d['verspaetet_offen_termine']) == 1
    assert d['verspaetet_offen_termine'] == [dict(routine='probe', faellig='2026-11-16T04:00:00+00:00')]


def test_routinen_quelle_kein_schreibweg_im_quelltext():
    import inspect
    # E21 M3: alle Routinen-Helfer einschliesslich verschachtelter Funktionen.
    funktionen = [cq.routinen] + [funktion for name, funktion in vars(cq).items()
        if name.startswith('_routinen_') and inspect.isfunction(funktion)]
    assert cq._routinen_karte in funktionen
    text = '\n'.join(inspect.getsource(funktion) for funktion in funktionen)
    for name in ('Start-ScheduledTask', 'Register-ScheduledTask', 'gh workflow run',
                 'orca automations create', 'orca automations update', 'orca automations run',
                 'orca automations delete'):
        assert name not in text


def test_routinen_ablage_json_nicht_textzerlegung(monkeypatch, e21):
    d = {"gesamt_ampel": "gelb", "handlung": [{"art": "fall", "text": "Fall"}],
         "ausgeblieben": [], "verspaetet_offen": [], "verspaetet_offen_termine": [], "laeuft": [], "routinen": [],
         "faelle": [{"routine": "aufraeumen", "text": {"grund": "A · B", "detail": "C: D"}, "seit": "2026-11-29"}]}

    alt = cq.aufruf
    def run(args, **kw):
        if 'worker_tafel.py' in str(args[1]):
            assert args[-2:] == ["lage", "--json"]
            return json.dumps(d)
        return alt(args, **kw)

    monkeypatch.setattr(cq, "aufruf", run)
    daten = cq.routinen()
    ce.schema_pruefen("routinen", daten)
    assert daten["faelle"][0]["text"] == "grund: A · B · detail: C: D"


def test_quellen_main_attrappen(capsys):
    assert cq.main(["test"]) == 0
    assert json.loads(capsys.readouterr().out) == {"anzahl": 1}
    assert cq.main(["test", "--fall", "muell"]) == 0
    assert capsys.readouterr().out == "kein JSON\n"
    assert cq.main(["test", "--fall", "fehlt"]) == 2
    assert "fehlt" in capsys.readouterr().err


def test_lesegrenze_fehler_und_stderr(monkeypatch, capsys):
    def run(args, **kwargs):
        assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["timeout"] == cq.ZEITGRENZE_S
        return subprocess.CompletedProcess(args, 1, "", "Quelle nicht lesbar\n")

    monkeypatch.setattr(cq.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        cq.aufruf(["attrappe"])
    assert "Quelle nicht lesbar" in capsys.readouterr().err


def test_invalid_daten_werden_ungueltig_nicht_exit(monkeypatch, capsys):
    def kaputt():
        raise ValueError("V17: Limit erreicht")

    monkeypatch.setitem(cq.LESER, "wartende", kaputt)
    assert cq.main(["wartende"]) == 0
    ausgabe = capsys.readouterr()
    assert "V17" in ausgabe.err
    with pytest.raises(ValueError):
        ce.schema_pruefen("wartende", json.loads(ausgabe.out))


@pytest.mark.parametrize("windows", [True, False])
def test_leseprozess_ohne_fenster(monkeypatch, windows):
    monkeypatch.setattr(start_hilfe, "_NT", windows)
    aufrufe = []

    def starten(args, **kwargs):
        aufrufe.append(kwargs)
        return subprocess.CompletedProcess(args, 0, "Daten", "")

    monkeypatch.setattr(cq.subprocess, "run", starten)
    assert cq.aufruf(["attrappe"]) == "Daten"
    assert aufrufe[0]["timeout"] == cq.ZEITGRENZE_S
    assert aufrufe[0]["stdin"] == subprocess.DEVNULL
    if windows:
        assert aufrufe[0]["creationflags"] == start_hilfe.CREATE_NO_WINDOW
    else:
        assert "creationflags" not in aufrufe[0]


ZEIT = "2026-11-29T12:00:00+00:00"
NEUE_QUELLEN = ("system", "leistung", "graph", "tickets", "vergessen", "modelle", "hooks_skripte")


@pytest.fixture(autouse=True)
def cockpit_ausgabeort(tmp_path, monkeypatch):
    # H5: auch Mess-Merkzettel und Rotations-Kopie nur im Wegwerf-Ort.
    monkeypatch.setattr(ce, "ausgabeort", lambda: tmp_path)


@pytest.fixture
def prometheus(monkeypatch):
    aufrufe = []

    def get(url, **kwargs):
        aufrufe.append(url)
        if "/api/v1/targets?" in url:
            return 200, json.dumps({"status": "success", "data": {"activeTargets": [{
                "labels": {"job": "windows"}, "health": "up", "scrapeInterval": "15s",
                "lastScrapeDuration": 0.93, "lastError": ""}]}}).encode()
        if "/api/v1/query?" not in url:
            if ":3100/" in url:
                raise URLError("Dienst unten")
            return 200, b"healthy"
        params = parse_qs(urlparse(url).query)
        assert params["time"] == [ZEIT]
        query = params["query"][0]
        reihen = []
        if query == "ks:host_cpu_prozent":
            reihen = [{"metric": {}, "value": [0, "12.5"]}]
        elif query == "ks:gruppe_cpu_kerne":
            reihen = [{"metric": {"gruppe": "python"}, "value": [0, "2"]}]
        elif query == "ks:gruppe_ram_bytes":
            reihen = [{"metric": {"gruppe": "python"}, "value": [0, str(2 * 1024**3)]}]
        elif query == cq.LEISTUNG_QUERIES["wartende_starts"]:
            reihen = [{"metric": {}, "value": [0, "0"]}]
        elif query.startswith("max by (stelle)"):
            reihen = [{"metric": {"stelle": "bau"}, "value": [0, "15"]}]
        return 200, json.dumps({"status": "success", "data": {"resultType": "vector", "result": reihen}}).encode()

    monkeypatch.setattr(cq, "http_get", get)
    return aufrufe


def test_system_und_leistung_fehlende_reihe_kein_nullwert(prometheus):
    s, l = cq.system(zeit=ZEIT), cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("system", s)
    ce.schema_pruefen("leistung", l)
    assert s["cpu_prozent"] == 12.5 and s["speicher_commit_prozent"] is None
    assert s["top_cpu"] == [{"gruppe": "python", "kerne": 2.0}]
    assert s["top_ram"] == [{"gruppe": "python", "gb": 2.0}]
    assert s["dienste"][-1]["lage"] == "unten"
    assert l["wartende_starts"] == 0 and l["testlaeufe_aktiv"] is None
    assert l["aeltester_wartender_s"] == 15 and l["stelle"] is None
    assert l["ziele"][-1] == {"dienst": "Langfuse", "oben": False}
    assert l["tor"]["liefert"] is False


@pytest.mark.parametrize("quelle", ["system", "leistung"])
def test_prometheus_tot_nur_eigene_quelle_letzte_gute_zahl(tmp_path, monkeypatch, prometheus, quelle):
    # Echter Leser -> main -> Sammler -> Dateihülle, nur die Prozessgrenze ersetzt.
    def run(args, **kwargs):
        assert args[-2:] == ["--zeit", ZEIT]
        with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
            rc = cq.main([quelle, "--zeit", ZEIT])
        kwargs["stdout"].write(aus.getvalue().encode())
        return subprocess.CompletedProcess(args, rc)

    monkeypatch.setattr(ce, "quellprozess", run)
    uhr = iter([ZEIT, "2026-11-29T12:01:00+00:00"]).__next__
    gut = ce.sammeln_quelle(quelle, ["attrappe"], tmp_path, uhr=uhr)
    assert gut["zustand"] == "ok" and gut["erzeugt_um"] == ZEIT

    def kaputt(url, **kwargs):
        raise URLError("Prometheus antwortet nicht")

    monkeypatch.setattr(cq, "http_get", kaputt)
    schlecht = ce.sammeln_quelle(quelle, ["attrappe"], tmp_path, uhr=lambda: ZEIT)
    assert schlecht["zustand"] == "ausgefallen" and schlecht["fehler"]["art"] == "exit"
    assert schlecht["daten"] == gut["daten"] and schlecht["erzeugt_um"] == gut["erzeugt_um"]


@pytest.mark.parametrize("body", [
    {"status": "error", "data": {}},
    {"status": "success", "data": {"resultType": "scalar", "result": [0, "1"]}},
    {"status": "success", "data": {"resultType": "vector", "result": [{"metric": {}, "value": [0, "NaN"]}]}},
])
def test_prometheus_schemafehler_laut(monkeypatch, body):
    monkeypatch.setattr(cq, "http_get", lambda url: (200, json.dumps(body).encode()))
    with pytest.raises(ValueError):
        cq.system(zeit=ZEIT)


def quittung(root, name, **extra):
    ordner = root / "_runtime/graph_laeufe"
    ordner.mkdir(parents=True, exist_ok=True)
    d = {"welle_id": "ticket-7", "run_id": name, "started_at": ZEIT,
         "angelegt_at": ZEIT, "pid": 123, "log": None, **extra}
    (ordner / (name + ".json")).write_text(json.dumps(d), encoding="utf-8")


def test_graph_alle_ordner_und_eigene_endmarke(tmp_path, monkeypatch):
    import prozess_kennung as pk
    main, trees = tmp_path / "Main", tmp_path / "trees"
    quittung(main, "a")
    quittung(trees / "1", "b", welle_id="fremd", ende={"run_id": "b", "exit_code": 1})
    quittung(trees / "2", "c", welle_id="anderer", ende={"run_id": "falsch", "exit_code": 0})
    monkeypatch.setattr(pk, "_marker_target_status", lambda pid, start, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["worktrees"] == 2 and d["quittungen"] == 3
    nach_welle = {r["welle"]: r for r in d["laeufe"]}
    assert nach_welle["ticket-7"]["stand"] == "ohne_ende_ungeprueft"
    assert nach_welle["ticket-7"]["ticket"] == 7
    assert nach_welle["fremd"]["stand"] == "fehler"
    assert nach_welle["anderer"]["stand"] == "ohne_ende_ungeprueft"
    monkeypatch.setattr(pk, "_marker_target_status", lambda pid, start, **kw: "confirmed_same")
    assert all(r["stand"] == "laeuft" for r in cq.graph(hauptordner=main, arbeitsordner=trees)["laeufe"])


def test_graph_pid_erbe_kein_lauf_und_kaputte_quittung(tmp_path, monkeypatch):
    import prozess_kennung as pk
    main, trees = tmp_path / "Main", tmp_path / "trees"
    quittung(trees / "1", "a")
    monkeypatch.setattr(pk, "_marker_target_status", lambda *args, **kw: "unsafe")
    assert cq.graph(hauptordner=main, arbeitsordner=trees)["laeufe"][0]["stand"] == "ohne_ende_ungeprueft"
    (trees / "1/_runtime/graph_laeufe/a.json").write_text("kaputt", encoding="utf-8")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"] == [] and d["quittungen"] == 1
    assert "a.json" in d["nicht_lesbar"][0]


def kommentar(n):
    return {"id": f"IC_{n}", "createdAt": f"2026-11-29T12:{n // 60:02}:{n % 60:02}Z",
            "author": {"login": "Hans"}, "body": "K" * 600}


def ticket(n, kommentare):
    return {"number": n, "title": "Titel", "labels": [{"name": "laeuft"}, {"name": "geparkt"}],
            "updatedAt": ZEIT, "url": f"https://example.test/{n}", "body": "T" * 1600, "comments": kommentare}


def rest_ticket(t):
    return {"number": t["number"], "title": t["title"], "labels": t["labels"],
             "updated_at": t["updatedAt"], "html_url": t["url"], "body": t["body"]}


def graphql_seiten(tickets, *, total=None):
    """Echte GraphQL-Connection-Form; Gesamtzahl vor gekürzten Kommentar-Nodes."""
    nodes = []
    for t in tickets:
        nodes.append({**t, 'labels': {'totalCount': len(t['labels']), 'nodes': t['labels']},
                      'comments': {'totalCount': len(t['comments']), 'nodes': t['comments'][-3:]}})
    gesamt = len(nodes) if total is None else total
    gruppen = [nodes[i:i + cq.TICKET_SEITE] for i in range(0, len(nodes), cq.TICKET_SEITE)] or [[]]
    return [{'data': {'repository': {'issues': {'totalCount': gesamt, 'nodes': ns,
             'pageInfo': {'hasNextPage': i < len(gruppen) - 1, 'endCursor': str(i)}}}}}
            for i, ns in enumerate(gruppen)]


def test_tickets_graphql_276_liefert_drei_juengste_ohne_nachlese(monkeypatch):
    aufrufe = []

    def run(args):
        aufrufe.append(args)
        assert args[:5] == ['gh', 'api', 'graphql', '--paginate', '--slurp']
        assert 'comments(last: 3)' in args[-1] and 'totalCount' in args[-1]
        return json.dumps(graphql_seiten([ticket(7, [kommentar(n) for n in range(276)])]))

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tickets()
    ce.schema_pruefen("tickets", d)
    assert len(aufrufe) == 1 and d["offen"] == d["laeuft"] == d["geparkt"] == 1
    t = d["zuletzt"][0]
    assert len(t["text"]) == 1500
    assert [k["id"] for k in t["kommentare"]] == ["IC_275", "IC_274", "IC_273"]
    assert all(len(k["text"]) == 500 for k in t["kommentare"])


@pytest.mark.parametrize('fall', ['labels', 'ticket_fehlt', 'seite_fehlt', 'kommentare'])
def test_tickets_graphql_unvollstaendig_laut(monkeypatch, fall):
    seiten = graphql_seiten([ticket(7, [kommentar(1)])])
    connection = seiten[0]['data']['repository']['issues']
    if fall == 'labels':
        connection['nodes'][0]['labels']['totalCount'] = 51
    elif fall == 'ticket_fehlt':
        connection['totalCount'] = 2
    elif fall == 'seite_fehlt':
        connection['pageInfo']['hasNextPage'] = True
    else:
        connection['nodes'][0]['comments']['totalCount'] = 276
    def run(args):
        return json.dumps(seiten)
    monkeypatch.setattr(cq, "aufruf", run)
    with pytest.raises(ValueError, match='E210'):
        cq.ticket_liste()


def test_tickets_graphql_mehrere_seiten_und_geloeschter_autor(monkeypatch):
    daten = [ticket(n, []) for n in range(51)]
    k = dict(kommentar(1), author=None)
    daten[-1]['comments'] = [k]
    roh = json.dumps(graphql_seiten(daten))
    aufrufe = []
    def gh(args):
        aufrufe.append(args)
        return roh
    monkeypatch.setattr(cq, 'aufruf', gh)
    result = cq.tickets()
    assert result['offen'] == 51 and len(aufrufe) == 1
    assert result['zuletzt'][-1]['kommentare'][0]['autor'] == '[gelöscht]'
    assert len(graphql_seiten(daten)) == 2
    ce.schema_pruefen('tickets', result)


def test_tickets_limit_und_reissleine(monkeypatch, capsys):
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([], total=cq.TICKET_LIMIT)))
    with pytest.raises(ValueError, match="V17"):
        cq.tickets()
    # Produktwert bleibt 5 MB: gezielte echte große Antwort, kein neuer Grenzwert.
    t = ticket(7, [kommentar(1)])
    t["labels"] = []
    t["body"] = "X" * (cq.TICKET_BYTES + 1)
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([t])))
    d = cq.tickets()
    assert d["zuletzt"][0]["kommentare"][0]["id"] == "IC_1"
    assert "Reißleine" not in capsys.readouterr().err


def test_tickets_dateigroesse_reissleine_bleibt_bis_kleine_vollprobe(tmp_path, monkeypatch, capsys):
    # Echte Produktgrenze, keine neue Testzahl als Schwellwert: V17 bleibt frei.
    gross = [ticket(n, []) for n in range(900)]
    for t in gross:
        t["body"] = "😀" * cq.TEXT_ZEICHEN
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten(gross)))
    cq.tickets(epoch=lambda: 1000)
    messung = json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))
    assert messung["datei_bytes"] > cq.TICKET_BYTES and messung["reissleine"]
    assert "Reißleine" in capsys.readouterr().err
    t = ticket(7, [])
    t["labels"] = []
    aufrufe = []

    def reduziert(args, **kwargs):
        aufrufe.append(args)
        if args[1] == "api":
            assert args[2:6] == ["--method", "GET", "--paginate", "--slurp"]
            aktiv = ticket(8, [])
            return json.dumps([[rest_ticket(t)], [rest_ticket(aktiv)]])
        assert args == ["gh", "issue", "view", "8", "--json", "number,comments"]
        assert 0 < kwargs["timeout"] <= cq.ZEITGRENZE_S
        return json.dumps({"number": 8, "comments": [kommentar(2)]})

    monkeypatch.setattr(cq, "aufruf", reduziert)
    d = cq.tickets(epoch=lambda: 1001)
    assert len(aufrufe) == 2
    assert d["zuletzt"][0]["kommentare"] == []
    assert "nicht abgefragt" in d["zuletzt"][0]["kommentare_hinweis"]
    assert d["kommentare_eingeschraenkt"] is True
    ce.schema_pruefen("tickets", d)
    assert d["zuletzt"][1]["kommentare"][0]["id"] == "IC_2"
    assert "kommentare_hinweis" not in d["zuletzt"][1]
    assert json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))["reissleine"]
    # Selbst der ausdrückliche Schalter unterläuft den 24-h-Abstand nicht.
    cq.tickets(epoch=lambda: 1002, vollprobe=True)
    assert len(aufrufe) == 4
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([ticket(7, [kommentar(1)])])))
    d = cq.tickets(epoch=lambda: 1000 + cq.VOLLPROBE_ABSTAND_S)
    assert d["zuletzt"][0]["kommentare"][0]["id"] == "IC_1"
    assert "kommentare_eingeschraenkt" not in d
    assert not json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))["reissleine"]


def test_vergessen_ablage_und_nullable_werte(monkeypatch):
    monkeypatch.setattr(cq, "worker_faelle", lambda: [
        {"routine": "vorschlaege"}, {"routine": "aufraeumen"}, {"routine": "aufraeumen"}])
    monkeypatch.setattr(cq, "wiedervorlagen", lambda: {"faellig": 4})
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps([{"number": 7, "title": "Idee", "createdAt": "2026-11-19T12:00:00Z", "url": "https://example.test/7"}]))
    d = cq.vergessen(jetzt=datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    ce.schema_pruefen("vergessen", d)
    assert (d["worker_vorschlaege"], d["aufraeum_faelle"], d["geparkte_tickets"], d["faellige_wiedervorlagen"]) == (1, 2, 1, 4)
    assert d["alte_handgriffe"] is None and d["ideen_offen"] == 1
    assert d["aelteste_idee_tage"] == 10 and d["ideen"][0]["alter_tage"] == 10
    assert d["ideen"][0]["titel"] == "Idee"
    monkeypatch.setattr(cq, "worker_faelle", lambda: None)
    d = cq.vergessen()
    assert d["worker_vorschlaege"] is None and d["aufraeum_faelle"] is None
    assert any("Worker-Ablage fehlt" in h for h in d["hinweise"])


@pytest.mark.parametrize("fehler", [
    subprocess.CalledProcessError(1, ["park_wiedervorlage.py"]),
    subprocess.TimeoutExpired(["park_wiedervorlage.py"], cq.ZEITGRENZE_S),  # V2
    OSError("Quelle nicht startbar"), ValueError("Quell-Datei nicht lesbar"),
    KeyError("quellen"), TypeError("Quellenliste ungültig"),
])
def test_vergessen_wiedervorlagen_ausfall_isoliert(monkeypatch, fehler):
    monkeypatch.setattr(cq, "worker_faelle", lambda: [
        {"routine": "vorschlaege"}, {"routine": "aufraeumen"}])
    ticket = {"number": 7, "title": "Idee", "createdAt": "2026-11-19T12:00:00Z",
              "url": "https://example.test/7"}
    def lesen(args):
        if any(str(a).endswith("park_wiedervorlage.py") for a in args):
            raise fehler
        return json.dumps([ticket])
    monkeypatch.setattr(cq, "aufruf", lesen)
    d = cq.vergessen(jetzt=datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    ce.schema_pruefen("vergessen", d)
    assert d["faellige_wiedervorlagen"] is None
    assert (d["worker_vorschlaege"], d["aufraeum_faelle"], d["geparkte_tickets"], d["ideen_offen"]) == (1, 1, 1, 1)
    # E5-Vertragserweiterung: strikte Ganzzeilenpruefung bleibt; die beiden
    # neuen Pflichtfelder sind bei gesperrter Sorte null (keine Abschwaechung).
    assert d["ideen"] == [{"nr": 7, "titel": "Idee", "angelegt": ticket["createdAt"],
                           "alter_tage": 10, "url": ticket["url"],
                           "kurz_text": None, "kurz_aktuell": None}]
    assert d["aelteste_idee_tage"] == 10
    assert any(h.startswith("Quelle Wiedervorlagen ausgefallen:") for h in d["hinweise"])


@pytest.mark.parametrize("haengt", [False, True])
def test_sammler_wiedervorlagen_abgeschlossen_vor_vergessen(tmp_path, haengt):
    # V1-Abweichung: echter Prozess-/Timeout-Pfad ist das Prüfziel. V2 im
    # Test auf 2 s injiziert; kein sofort geworfener Timeout statt Hänger.
    code = f'''import sys, json, threading
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.path.insert(0, {str(cq.ROOT / 'scripts')!r})
import cockpit_quellen as q
q.worker_faelle = lambda: [{{"routine":"vorschlaege"}},{{"routine":"aufraeumen"}}]
q.ticket_liste = lambda **kw: ([{{"number":7,"title":"Idee","createdAt":"2026-11-19T12:00:00Z","url":"https://example.test/7"}}], 0)
def park():
    raise AssertionError('Sammler darf Wiedervorlagen nicht doppelt abfragen')
q.wiedervorlagen = park
if sys.argv[1] == 'wiedervorlagen':
    if {haengt!r}:
        threading.Event().wait()
    raise SystemExit(1)
raise SystemExit(q.main(sys.argv[1:]))
'''
    ce.sammeln(tmp_path, {q: [sys.executable, '-c', code, q]
        for q in ('vergessen', 'wiedervorlagen')}, zeitgrenze=2)
    pfad = tmp_path / 'assets/daten'
    w = json.loads((pfad / 'wiedervorlagen.json').read_text(encoding='utf-8'))
    v = json.loads((pfad / 'vergessen.json').read_text(encoding='utf-8'))
    assert w['zustand'] == 'ausgefallen'
    assert w['fehler']['art'] == ('zeitgrenze' if haengt else 'exit')
    assert v['zustand'] == 'ok'
    assert v['daten']['faellige_wiedervorlagen'] is None
    assert [v['daten'][k] for k in ('worker_vorschlaege', 'aufraeum_faelle', 'geparkte_tickets', 'ideen_offen')] == [1, 1, 1, 1]
    assert any('Quelle Wiedervorlagen ausgefallen' in h for h in v['daten']['hinweise'])
    assert datetime.fromisoformat(v['versuch_um']) >= datetime.fromisoformat(w['erzeugt_um'] or w['versuch_um'])


def test_vergessen_abgeschlossene_gute_huelle(monkeypatch, tmp_path):
    monkeypatch.setattr(cq, 'worker_faelle', lambda: [])
    monkeypatch.setattr(cq, 'ticket_liste', lambda **kw: ([], 0))
    def keine_doppelte_abfrage():
        pytest.fail('Abgeschlossene Hülle muss ohne neue Park-Abfrage gelesen werden')
    monkeypatch.setattr(cq, 'wiedervorlagen', keine_doppelte_abfrage)
    pfad = tmp_path / 'wiedervorlagen.json'
    pfad.write_text(json.dumps({'schema': 1, 'quelle': 'wiedervorlagen', 'zustand': 'ok',
                               'daten': {'faellig': 17}}), encoding='utf-8')
    assert cq.vergessen(wiedervorlagen_datei=pfad)['faellige_wiedervorlagen'] == 17


def test_jedes_freigabe_zeichen_hat_eine_cockpit_spalte():
    """#5536: Jede Karten-Erlaubnis braucht Anzeige UND unabhaengigen Abgleich.

    Naechster: test_modelle_echte_referenz_mit_kandidaten_attrappe prueft
    Quelldaten, nicht die festen Spalten. Faengt fehlende Rollen, nicht Browser-CSS.
    """
    import ast
    import modellkarte
    import yaml

    root = Path(__file__).resolve().parents[1]
    yml = (root / "tools/cockpit/glance.yml").read_text(encoding="utf-8")
    # Die echte, geankerte Options-Zeile statt einer nachgebauten Rollenliste.
    optionen = next(z.strip() for z in yml.splitlines()
                    if "options: &o_mo_matrix " in z)
    rollen = yaml.safe_load(re.search(r"rollen_satz: (\[.*?\])", optionen).group(1))
    assert modellkarte._FREIGABEN <= {r["name"] for r in rollen}
    baum = ast.parse((root / "tools/cockpit/pruefen_e15.py").read_text(encoding="utf-8"))
    projektionen = [ast.literal_eval(knoten) for knoten in ast.walk(baum)
                   if isinstance(knoten, ast.Tuple)
                   and all(isinstance(e, ast.Constant) and isinstance(e.value, str)
                           for e in knoten.elts)
                   and any(e.value == "bau-aufsicht" for e in knoten.elts)]
    assert len(projektionen) == 1
    assert modellkarte._FREIGABEN <= set(projektionen[0])


def test_modelle_echte_referenz_mit_kandidaten_attrappe(monkeypatch):
    monkeypatch.setattr(cq, "modell_kandidaten", lambda: ([{}], [{}, {}]))
    d = cq.modelle()
    ce.schema_pruefen("modelle", d)
    a, _ = cq.modell_tabellen((cq.ROOT / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md").read_text(encoding="utf-8"))
    assert d["basismodelle"] == len(a)
    freigaben = {r["basismodell"]: r["freigabe"].split(",") for r in a if r["freigabe"] not in ("", "—")}
    assert d["mit_freigabe"] == len(d["matrix"]) == len(freigaben)
    assert {r["modell"]: r["rollen"] for r in d["matrix"]} == freigaben
    # #5536: feste Review-Erlaubnis sichtbar, beendete Sonnet-5.5-Ausnahme nicht.
    assert freigaben["Claude Opus 5.6"] == ["code-review"]
    assert "Claude Sonnet 5.5" not in freigaben
    neon = next(r for r in d["matrix"] if r["modell"] == "Gemini 4 Neon")
    # Ticket #3126 (V7): Neon traegt nach Hans-Wort 2026-12-04/07 bau,pruefung,recon,routing.
    assert neon["rollen"] == ["bau", "pruefung", "recon", "routing"]
    assert d["abrufnamen"] == sum(d["je_programm"].values()) == sum(d["je_zugang"].values())
    assert d["bauer_kandidaten"] == 1 and d["pruefer_kandidaten"] == 2
    assert any(r["modell"] == "GPT-6.1 Sol" for r in d["matrix"])
    with pytest.raises(ValueError):
        cq.modell_tabellen("keine Tabellen")


def test_modelle_meldet_kartenfehler_als_ungueltige_daten(tmp_path, monkeypatch, capsys):
    """#5536 / Entscheide-Papier 3a, Nr. 7: Kartenfehler bleiben lesbare Quelldaten.

    Naechster: test_modelle_echte_referenz_mit_kandidaten_attrappe ersetzt
    die Kandidatensuche; nur hier erreicht ein semantischer Kartenfehler main().
    Faengt Traceback statt JSON/Exit 0, nicht die Darstellung im Browser.
    """
    import model_registry
    import modellkarte_tabellen
    import pruefer_rotation

    karte = tmp_path / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md"
    karte.parent.mkdir(parents=True)
    karte.write_text(
        "| basismodell | hersteller | stärke | klein | freigabe |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| Testmodell | Testhersteller | frontier | — | pruefng |\n\n"
        "| cli | model | basismodell | abstellgleis |\n"
        "| --- | --- | --- | --- |\n"
        "| claude | testmodell | Testmodell | — |\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    monkeypatch.setattr(modellkarte_tabellen, "_REFERENZ_PFAD", str(karte))
    monkeypatch.setattr(model_registry, "_KARTENLISTEN", None)
    # Die autouse-Fixture ersetzt alle_kandidaten; hier den echten Kartenweg pruefen.
    monkeypatch.setattr(model_registry, "alle_kandidaten", _echte_modell_kandidaten)
    monkeypatch.setattr(pruefer_rotation, "speicher_pfad", lambda: str(tmp_path / "rotation.json"))
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path / "cockpit"))
    monkeypatch.setenv("KS_MODELLE_OHNE_ABLAGE", "vorher")

    assert cq.main(["modelle"]) == 0
    ausgabe = capsys.readouterr()
    fehler = json.loads(ausgabe.out)
    assert isinstance(fehler, str)
    assert fehler.startswith("Modell-Referenz ungueltig: ")
    assert "Unbekanntes Freigabe-Token ['pruefng']" in fehler
    assert ausgabe.err == f"FEHLER: {fehler}\n"
    assert "Traceback" not in ausgabe.out + ausgabe.err
    assert os.environ["KS_MODELLE_OHNE_ABLAGE"] == "vorher"


def test_modell_kandidaten_keine_echte_rotationsmigration(tmp_path, monkeypatch):
    original = tmp_path / "original.json"
    original.write_bytes(b'{"achse":"alt"}')
    aufrufe = []

    def kandidaten(rolle, *, kandidaten_fn, melder, rotation_pfad):
        assert cq.os.environ["KS_MODELLE_OHNE_ABLAGE"] == "1"
        assert Path(rotation_pfad) != original
        assert Path(rotation_pfad).read_bytes() == original.read_bytes()
        aufrufe.append(rolle)
        return [{}]

    monkeypatch.setitem(sys.modules, "eskalation", SimpleNamespace(kandidaten=kandidaten))
    monkeypatch.setitem(sys.modules, "model_registry", SimpleNamespace(alle_kandidaten=lambda **kw: [{}]))
    monkeypatch.setitem(sys.modules, "pruefer_rotation", SimpleNamespace(speicher_pfad=lambda: str(original)))
    monkeypatch.setattr(ce, "ausgabeort", lambda: tmp_path)
    monkeypatch.setenv("KS_MODELLE_OHNE_ABLAGE", "vorher")
    assert cq.modell_kandidaten() == ([{}], [{}])
    assert aufrufe == ["bauer", "pruefer"]
    assert original.read_bytes() == b'{"achse":"alt"}'
    assert cq.os.environ["KS_MODELLE_OHNE_ABLAGE"] == "vorher"

    def kaputte_registry(*, melder):
        melder("REGISTRY-AUSFALL: keine Antwort; Bestands-Rueckfall")
        return [{}]

    monkeypatch.setitem(sys.modules, "model_registry", SimpleNamespace(alle_kandidaten=kaputte_registry))
    with pytest.raises(ValueError, match="keine Ersatzliste"):
        cq.modell_kandidaten()
    assert cq.os.environ["KS_MODELLE_OHNE_ABLAGE"] == "vorher"


def test_hooks_und_skriptindex_zaehlung_und_fehlende_huelle(tmp_path, monkeypatch):
    for ordner in (".claude", "scripts/hooks", "docs/tech/scripts"):
        (tmp_path / ordner).mkdir(parents=True, exist_ok=True)
    (tmp_path / ".claude/settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"command": 'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/eins.sh"'}]}]}}), encoding="utf-8")
    (tmp_path / "scripts/hooks/eins.sh").write_text("#!/bin/sh", encoding="utf-8")
    (tmp_path / "scripts/eins.py").write_text("", encoding="utf-8")
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Eins — `scripts/eins.py`\nText: `docs/tech/scripts/eins.md`\nSchema: `docs/tech/scripts/<nr>_<skript>.md`\n", encoding="utf-8")
    (tmp_path / "docs/tech/scripts/eins.md").write_text("# Zweck\n`python scripts/eins.py`\n`eins.py`", encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    d = cq.hooks_skripte()
    ce.schema_pruefen("hooks_skripte", d)
    assert d["hook_eintraege"] == d["huellen"] == d["skripte_gesamt"] == 1
    assert d["skripte"] == [{"name": "eins.py", "zweck": "Zweck"}]
    assert d["hooks"][0]["zweck"] == "Zweck nicht dokumentiert"
    (tmp_path / "scripts/ohne_katalog.py").write_text("", encoding="utf-8")
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Eins — `scripts/eins.py`\nText: `docs/tech/scripts/eins.md`\n", encoding="utf-8")
    d = cq.hooks_skripte()
    assert d["skripte_gesamt"] == 2
    assert d["skripte"] == [{"name": "eins.py", "zweck": "Zweck"},
                            {"name": "ohne_katalog.py", "zweck": "Zweck nicht dokumentiert"}]
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Cockpit\n- `python scripts/eins.py lage`: beiläufige neue Erwähnung\n"
        "Text: `docs/tech/scripts/eins.md`\n", encoding="utf-8")
    (tmp_path / "docs/tech/scripts/eins.md").write_text(
        "# Standard-Checks\n- `python scripts/eins.py lage`: eigentlicher Zweck\n", encoding="utf-8")
    assert cq.hooks_skripte()["skripte"][0]["zweck"] == "eigentlicher Zweck"
    (tmp_path / "scripts/hooks/eins.sh").rename(tmp_path / "scripts/hooks/anderer.sh")
    with pytest.raises(ValueError, match="Hülle fehlt"):
        cq.hooks_skripte()


@pytest.mark.parametrize("quelle", NEUE_QUELLEN)
def test_neue_leser_ausfall_ist_laut(monkeypatch, capsys, quelle):
    def kaputt():
        raise OSError("Quelle nicht erreichbar")

    monkeypatch.setitem(cq.LESER, quelle, kaputt)
    assert cq.main([quelle]) == 1
    assert "Quelle nicht erreichbar" in capsys.readouterr().err


def test_alle_dreizehn_quellen_haben_leser():
    assert set(ce.QUELLEN) <= cq.LESER.keys()
    assert "herzschlag" in ce.QUELLEN and ce.QUELLEN.count("herzschlag") == 1


def test_ticket_timeout_merkt_reissleine_im_eigenen_ausgabeort(tmp_path, monkeypatch):
    def haengt(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(ce, "quellprozess", haengt)
    h = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "zeitgrenze"
    messung = json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))
    assert messung["reissleine"] is True and isinstance(messung["vollprobe_um"], float)
    assert h["kommentare_eingeschraenkt"] is True


def test_leistung_lokale_tests_und_historische_tor_endmarke(monkeypatch):
    queries = []

    def prom(query, zeit):
        queries.append(query)
        if query == 'count(windows_process_info{ks_rolle="tests"})':
            return [{"metric": {}, "value": [0, "3"]}]
        if query == "min by (job) (up)":
            return [{"metric": {"job": job}, "value": [0, wert]}
                    for job, wert in (("otelcol", "0"), ("prometheus", "1"), ("windows", "1"))]
        if query == "ks_tor_ende_zeitpunkt_sekunden":
            return [{"metric": {}, "value": [0, "1"]}]
        return []

    monkeypatch.setattr(cq, "prom_query", prom)
    monkeypatch.setattr(cq, "dienste", lambda: [{"name": name, "lage": "oben"}
                                             for name in ("Prometheus", "Grafana", "Langfuse")])
    d = cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("leistung", d)
    assert d["testlaeufe_aktiv"] == 3
    assert "ks:testlauf_aktiv" not in queries
    assert d["ziele"] == [{"dienst": name, "oben": oben} for name, oben in (
        ("otelcol", False), ("prometheus", True), ("windows", True), ("Grafana", True), ("Langfuse", True))]
    assert "sum(ks_testbaum_aktiv)" not in queries
    assert d["tor"]["liefert"] is False and "historische" in d["tor"]["hinweis"]


def test_health_timeout_unter_quellbudget(monkeypatch):
    grenzen = []

    def haengt(url, *, timeout):
        grenzen.append(timeout)
        raise TimeoutError("hängt")

    monkeypatch.setattr(cq, "http_get", haengt)
    d = cq.dienste()
    assert all(e["lage"] == "unten" for e in d)
    assert sum(grenzen) < cq.ZEITGRENZE_S


@pytest.mark.parametrize("checkpoint_zeit,next_knoten,fehler,erwartet", [
    ("2026-11-29T12:00:01+00:00", ["bau"], None, "wartet_am_halt"),
    ("2026-11-29T11:59:59+00:00", ["bau"], None, "fehler"),
    ("2026-11-29T12:00:03+00:00", ["bau"], None, "fehler"),
    ("2026-11-29T12:00:01+00:00", [], None, "fehler"),
    ("2026-11-29T12:00:01+00:00", ["bau"], "nicht lesbar", "ohne_ende_ungeprueft"),
])
def test_graph_exit_2_checkpoint_zuordnung_nur_auf_kopie(
        tmp_path, monkeypatch, checkpoint_zeit, next_knoten, fehler, erwartet):
    import graph_starter
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "halt", ende={"run_id": "halt", "exit_code": 2,
                               "finished_at": "2026-11-29T12:00:02+00:00"})
    db = main / "_runtime/graph_checkpoints.sqlite"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE beweis (wert TEXT)")
    vorher = db.read_bytes()
    compiled = []

    def build(pfad):
        assert Path(pfad).is_relative_to(tmp_path) and Path(pfad) != db
        conn = sqlite3.connect(pfad)
        conn.execute("INSERT INTO beweis VALUES ('nur Kopie')")
        conn.commit()
        g = SimpleNamespace(checkpointer=SimpleNamespace(conn=conn))
        compiled.append(g)
        return g

    gp = SimpleNamespace(REPO_ROOT=main, build_graph=build)
    gp.checkpoint_stand = lambda *args: {"fehler": None, "vorhanden": True, "ts": checkpoint_zeit}

    def steuere(pfad, welle):
        gp.build_graph(pfad)
        return {"fehler": fehler, "next": next_knoten}

    gp.faden_steuere_stand = steuere
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == erwartet
    assert db.read_bytes() == vorher
    assert gp.REPO_ROOT == main and gp.build_graph is build
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        compiled[0].checkpointer.conn.execute("SELECT 1")


def test_graph_exit_2_ohne_checkpoint_bleibt_ungeprueft(tmp_path, monkeypatch):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "halt", ende={"run_id": "halt", "exit_code": 2,
                               "finished_at": "2026-11-29T12:00:02+00:00"})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == "ohne_ende_ungeprueft"
    assert "Checkpoint-Datei fehlt" in d["laeufe"][0]["text"]


@pytest.mark.parametrize("exit_code", [0, 2])
def test_graph_kaputte_sqlite_nur_dieser_lauf_ungeprueft(tmp_path, monkeypatch, exit_code):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "kaputt", ende={"run_id": "kaputt", "exit_code": exit_code,
                                  "finished_at": "2026-11-29T12:00:02+00:00"})
    (main / "_runtime/graph_checkpoints.sqlite").write_bytes(b"not a database")
    quittung(trees / "1", "anderer", welle_id="anderer",
             ende={"run_id": "anderer", "exit_code": 1})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    nach_welle = {e["welle"]: e for e in d["laeufe"]}
    assert nach_welle["ticket-7"]["stand"] == "ohne_ende_ungeprueft"
    assert "not a database" in nach_welle["ticket-7"]["text"]
    assert nach_welle["anderer"]["stand"] == "fehler"


@pytest.mark.parametrize("eigen,ende,next_knoten,werte,erwartet", [
    (True, False, ["bau"], {}, "fehler"),
    (True, True, [], {}, "beendet"),
    (True, False, ["audit"], {"teil": {"ende_vor": "audit"}}, "beendet"),
    (True, False, ["bau"], {"teil": {"ende_vor": "audit"}}, "fehler"),
    (False, False, ["bau"], {}, "beendet"),
])
def test_graph_exit_0_echter_checkpointpfad(tmp_path, monkeypatch, eigen, ende, next_knoten, werte, erwartet):
    import graph_starter
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "ok", ende={"run_id": "ok", "exit_code": 0,
                              "finished_at": "2026-11-29T12:00:02+00:00"})
    with sqlite3.connect(main / "_runtime/graph_checkpoints.sqlite") as conn:
        conn.execute("CREATE TABLE beweis (wert TEXT)")
    gp = SimpleNamespace(REPO_ROOT=main, build_graph=lambda pfad: None,
        checkpoint_stand=lambda *args: {"fehler": None, "vorhanden": eigen,
            "ts": "2026-11-29T12:00:01+00:00", "ende": ende},
        faden_steuere_stand=lambda *args: {"fehler": None, "next": next_knoten, "werte": werte})
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == erwartet


def test_ticket_reissleine_aktive_kommentare_seriell_in_huelle(tmp_path, monkeypatch):
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True})
    liste = [ticket(n, []) for n in range(60)]
    liste.append({**ticket(99, []), "labels": []})
    aufrufe = []

    def run(args, **kwargs):
        aufrufe.append(args)
        if args[1] == "api":
            assert args[2:6] == ["--method", "GET", "--paginate", "--slurp"]
            return json.dumps([[rest_ticket(t) for t in liste], [{"pull_request": {}}]])
        assert args[:3] == ["gh", "issue", "view"]
        assert 0 < kwargs["timeout"] <= cq.ZEITGRENZE_S
        return json.dumps({"number": int(args[3]), "comments": [kommentar(1)]})

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tickets()
    assert len(aufrufe) == 61
    assert [a[3] for a in aufrufe[1:]] == [str(n) for n in range(60)]
    assert all(t["kommentare"][0]["id"] == "IC_1" and "kommentare_hinweis" not in t
               for t in d["zuletzt"][:-1])
    assert d["zuletzt"][-1]["kommentare"] == [] and d["zuletzt"][-1]["kommentare_hinweis"]
    ce.schema_pruefen("tickets", d)
    # Warnung überlebt die Prozessgrenze und steht in der echten Quellenhülle.
    def quellprozess(args, **kwargs):
        kwargs["stdout"].write(json.dumps(d).encode())
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", quellprozess)
    huelle = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    gespeichert = json.loads((tmp_path / "assets/daten/tickets.json").read_text(encoding="utf-8"))
    assert gespeichert == huelle and huelle["zustand"] == "ok"
    assert huelle["kommentare_eingeschraenkt"] is True
    assert huelle["daten"]["zuletzt"][-1]["kommentare_hinweis"]
    del d["zuletzt"][-1]["kommentare_hinweis"]
    with pytest.raises(ValueError, match="sichtbaren Hinweis"):
        ce.schema_pruefen("tickets", d)


@pytest.mark.parametrize("alt", ["kein JSON", "[]", '{"schema":1}', json.dumps({
    "schema": 1, "quelle": "test", "erzeugt_um": ZEIT, "versuch_um": ZEIT,
    "zustand": "ok", "fehler": None, "dauer_s": 1.0, "daten": {"anzahl": "falsch"}})])
def test_kaputte_alte_huelle_begrenzt_ausfall_und_index_wird_erneuert(tmp_path, monkeypatch, alt):
    daten = tmp_path / "assets/daten"
    daten.mkdir(parents=True)
    (daten / "test.json").write_text(alt, encoding="utf-8")

    def quellprozess(args, **kwargs):
        kwargs["stdout"].write(b'{"liste_geaendert":null,"datei_zeilen":[],"test_zeilen":[]}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", quellprozess)
    index = ce.sammeln(tmp_path, {"test": ["kaputt"], "tests_quarantaene": ["gut"]}, uhr=lambda: ZEIT)
    kaputt = json.loads((daten / "test.json").read_text(encoding="utf-8"))
    gut = json.loads((daten / "tests_quarantaene.json").read_text(encoding="utf-8"))
    assert kaputt["zustand"] == "ausgefallen" and kaputt["fehler"]["art"] == "ungueltig"
    assert "Alte Hülle" in kaputt["fehler"]["text"]
    assert kaputt["daten"] is None and kaputt["erzeugt_um"] is None
    assert gut["zustand"] == "ok"
    assert json.loads((daten / "index.json").read_text(encoding="utf-8")) == index
    assert index["sammler_lauf_um"] == ZEIT
    # Nach lautem Ausfall ist die neue Hülle lesbar; der nächste Lauf erholt sich.
    monkeypatch.setattr(ce, "quellprozess", lambda args, **kw: (
        kw["stdout"].write(b'{"anzahl":1}'), subprocess.CompletedProcess(args, 0))[1])
    assert ce.sammeln_quelle("test", ["gut"], tmp_path)["zustand"] == "ok"


def test_zweck_aus_index_eigentuemer_und_zweck_zeile_nie_beilaeufig(tmp_path, monkeypatch):
    for ordner in (".claude", "scripts/hooks", "docs/tech/scripts"):
        (tmp_path / ordner).mkdir(parents=True, exist_ok=True)
    (tmp_path / ".claude/settings.json").write_text('{"hooks":{}}', encoding="utf-8")
    for name in ("gegencheck", "build", "halte_tafel", "ticket_sitzung", "ohne_zweck"):
        (tmp_path / f"scripts/{name}.py").touch()
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Gegencheck — `scripts/gegencheck.py`\nText: `docs/tech/scripts/8_gegencheck.md`\n"
        "## Bau — `scripts/build.py`\nText: `docs/tech/scripts/9_build.md`\n"
        "## Tafel — `scripts/halte_tafel.py`\nText: `docs/tech/scripts/tafel.md`\n"
        "## Sitzung — `scripts/ticket_sitzung.py`\nText: `docs/tech/scripts/sitzung.md`\n"
        "## Ohne — `scripts/ohne_zweck.py`\nText: `docs/tech/scripts/ohne.md`\n", encoding="utf-8")
    for blatt, text in {
        "8_gegencheck": "\n- **Zweck:** prüft den Bau\n- **Aufruf:** `python scripts/gegencheck.py`\n",
        "9_build": "\n- **Zweck:** baut\nBeiläufig `halte_tafel.py` und `ticket_sitzung.py`\n"
                   "### Teilfunktion — `scripts/ticket_sitzung.py landen`\n- **Zweck:** nur Messung\n",
        "tafel": "- **Zweck:** zeigt Halte\n",
        "sitzung": "- **Zweck:** verwaltet Ticket-Ordner\n",
        "ohne": "Nur beiläufig `gegencheck.py`\n",
    }.items():
        (tmp_path / f"docs/tech/scripts/{blatt}.md").write_text(text, encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    d = cq.hooks_skripte()
    ce.schema_pruefen("hooks_skripte", d)
    zwecke = {s["name"]: s["zweck"] for s in d["skripte"]}
    assert zwecke == {"gegencheck.py": "prüft den Bau", "build.py": "baut",
                      "halte_tafel.py": "zeigt Halte", "ticket_sitzung.py": "verwaltet Ticket-Ordner",
                      "ohne_zweck.py": "Zweck nicht dokumentiert"}
    ohne = next(s for s in d["skripte"] if s["name"] == "ohne_zweck.py")
    ohne["zweck"] = None
    with pytest.raises(ValueError, match="str erwartet"):
        ce.schema_pruefen("hooks_skripte", d)


def test_eingeschraenkter_fehler_letzte_gute_zahl_und_automatischer_ausweg(tmp_path, monkeypatch):
    # Wirklicher Leser -> main -> Sammler; nur Fremd-CLI-/Prozessgrenze ersetzt.
    def erfolgreich(args, **kwargs):
        if args[:3] == ['gh', 'api', 'graphql']:
            return json.dumps(graphql_seiten([ticket(7, [kommentar(1)])]))
        if args[1] == "api":
            return json.dumps([[rest_ticket(ticket(7, []))]])
        if args[2] == "view":
            return json.dumps({"number": 7, "comments": [kommentar(1)]})
        return json.dumps([ticket(7, [kommentar(1)])])

    monkeypatch.setattr(cq, "aufruf", erfolgreich)

    def prozess(args, **kwargs):
        with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
            rc = cq.main(["tickets"])
        kwargs["stdout"].write(aus.getvalue().encode())
        return subprocess.CompletedProcess(args, rc)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    gut = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True, "vollprobe_um": 1000})
    monkeypatch.setattr(cq, "tickets", __import__("functools").partial(cq.tickets, epoch=lambda: 1001))

    def kaputt(args):
        raise subprocess.CalledProcessError(1, args, stderr="HTTP 502")

    monkeypatch.setattr(cq, "aufruf", kaputt)
    # main ruft den registrierten Leser: gleiche kontrollierte Uhr auch dort.
    monkeypatch.setitem(cq.LESER, "tickets", cq.tickets)
    schlecht = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert schlecht["zustand"] == "ausgefallen" and schlecht["fehler"]["art"] == "exit"
    assert schlecht["daten"] == gut["daten"] and schlecht["erzeugt_um"] == gut["erzeugt_um"]
    assert schlecht["kommentare_eingeschraenkt"] is True
    assert json.loads((tmp_path / "tickets_messung.json").read_text())["vollprobe_um"] == 1000
    monkeypatch.setattr(cq, "aufruf", erfolgreich)
    repariert = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert repariert["zustand"] == "ok" and repariert["daten"]["offen"] == 1
    assert repariert["kommentare_eingeschraenkt"] is True
    # Nach 24 h echte neue Vollmessung, ohne Handarbeit am Merkzettel.
    d = cq.tickets(epoch=lambda: 1000 + cq.VOLLPROBE_ABSTAND_S)
    assert "kommentare_eingeschraenkt" not in d
    assert not json.loads((tmp_path / "tickets_messung.json").read_text())["reissleine"]


def test_vollprobe_weiter_zu_lang_und_timeout_verzoegert_nicht_erneut(tmp_path, monkeypatch):
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True, "vollprobe_um": 1000})
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([ticket(7, [])])))
    zeiten = iter([0, 0, cq.ZEITGRENZE_S + 1, cq.ZEITGRENZE_S + 1, cq.ZEITGRENZE_S + 1])
    jetzt = 1000 + cq.VOLLPROBE_ABSTAND_S
    cq.tickets(epoch=lambda: jetzt, uhr=lambda: next(zeiten))
    assert json.loads((tmp_path / "tickets_messung.json").read_text())["reissleine"]

    def timeout(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(ce, "quellprozess", timeout)
    ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    messung = json.loads((tmp_path / "tickets_messung.json").read_text())
    assert messung["vollprobe_um"] == jetzt  # kein Verschieben nach eingeschränktem Fehler


@pytest.mark.parametrize("marke", ["wartet-auf-hans", "halte-offen", "laeuft"])
def test_reissleine_jede_aktive_marke_und_restbudget(tmp_path, monkeypatch, marke):
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True, "vollprobe_um": 1000})
    t = {**ticket(7, []), "labels": [{"name": marke}]}
    aufrufe = []

    def run(args, **kwargs):
        aufrufe.append(args)
        if args[1] == "api":
            return json.dumps([[rest_ticket(t)]])
        assert args == ["gh", "issue", "view", "7", "--json", "number,comments"]
        # W14 E13 (Restbudget): Frist ist der Rest der 60 s Nachlesen, nicht mehr der Rest der 120 s Quellgrenze.
        assert kwargs["timeout"] == 50  # 60 s Nachlesen minus gemessene zehn Sekunden
        return json.dumps({"number": 7, "comments": [kommentar(n) for n in range(101)]})

    monkeypatch.setattr(cq, "aufruf", run)
    zeiten = itertools.chain([0, 0, 10], itertools.repeat(15))  # W14 E13: Zahl der Uhr-Ablesungen frei.
    d = cq.tickets(epoch=lambda: 1001, uhr=zeiten.__next__)
    ce.schema_pruefen("tickets", d)
    assert len(aufrufe) == 2
    assert [k["id"] for k in d["zuletzt"][0]["kommentare"]] == ["IC_100", "IC_99", "IC_98"]


def test_reissleine_aktive_ansicht_fehler_letzte_gute_zahl(tmp_path, monkeypatch):
    t = ticket(7, [kommentar(1)])

    def run(args, **kwargs):
        if args[:3] == ['gh', 'api', 'graphql']:
            return json.dumps(graphql_seiten([t]))
        if args[1] == "api":
            return json.dumps([[rest_ticket(t)]])
        if args[2] == "view":
            raise subprocess.CalledProcessError(1, args, stderr="HTTP 502")
        return json.dumps([t])

    def prozess(args, **kwargs):
        with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
            rc = cq.main(["tickets"])
        kwargs["stdout"].write(aus.getvalue().encode())
        return subprocess.CompletedProcess(args, rc)

    monkeypatch.setattr(cq, "aufruf", run)
    monkeypatch.setattr(ce, "quellprozess", prozess)
    gut = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True})
    schlecht = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert schlecht["zustand"] == "ausgefallen" and schlecht["fehler"]["art"] == "exit"
    assert schlecht["daten"] == gut["daten"] and schlecht["erzeugt_um"] == gut["erzeugt_um"]
    assert schlecht["kommentare_eingeschraenkt"] is True


@pytest.mark.parametrize("inhalt", ["{", "{}", "[]", '{"reissleine":1}',
    '{"reissleine":true,"vollprobe_um":"falsch"}'])
def test_kaputter_ticket_merkzettel_nur_tickets_und_index(tmp_path, monkeypatch, inhalt):
    (tmp_path / "tickets_messung.json").write_text(inhalt, encoding="utf-8")
    aufrufe = []

    def prozess(args, **kwargs):
        aufrufe.append(args)
        if args == ["tickets"]:
            kwargs["stdout"].write(json.dumps({"offen": 0, "wartend": 0, "laeuft": 0,
                "geparkt": 0, "zuletzt": [], "marken_zaehlung": {},
                "kommentare_eingeschraenkt": True}).encode())
        else:
            assert args == ["andere"]
            kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    index = ce.sammeln(tmp_path, {"tickets": ["tickets"], "test": ["andere"]}, uhr=lambda: ZEIT)
    daten = tmp_path / "assets/daten"
    assert json.loads((daten / "tickets.json").read_text())["zustand"] == "ausgefallen"
    assert json.loads((daten / "tickets.json").read_text())["fehler"]["art"] == "ungueltig"
    assert json.loads((daten / "test.json").read_text())["zustand"] == "ok"
    assert json.loads((daten / "index.json").read_text()) == index
    assert aufrufe == [["andere"]]  # noch kein Abruf mit beschädigtem Steuerzustand
    h = json.loads((daten / "tickets.json").read_text())
    assert "neu angelegt" in h["fehler"]["text"]
    assert h["kommentare_eingeschraenkt"] is True
    messung = ce.ticket_messung_lesen(tmp_path / "tickets_messung.json")
    assert messung["reissleine"] is True and isinstance(messung["vollprobe_um"], float)
    assert ce.sammeln_quelle("tickets", ["tickets"], tmp_path)["zustand"] == "ok"


def test_merkzettel_waehrend_timeout_beschaedigt_bleibt_lokal(tmp_path, monkeypatch):
    def prozess(args, **kwargs):
        (tmp_path / "tickets_messung.json").write_text("{}", encoding="utf-8")
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(ce, "quellprozess", prozess)
    h = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig"
    assert "Merkzettel" in h["fehler"]["text"]


def test_zweck_je_unterabschnitt_und_hook_kopf(tmp_path, monkeypatch):
    for ordner in (".claude", "scripts/hooks", "docs/tech/scripts"):
        (tmp_path / ordner).mkdir(parents=True, exist_ok=True)
    (tmp_path / ".claude/settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"command": "python scripts/hooks/eins.py"},
        {"command": "bash scripts/hooks/zwei.sh"},
        {"command": "bash scripts/hooks/zwei.sh", "statusMessage": "Helfer wartet auf Einlass"}]}]}}), encoding="utf-8")
    (tmp_path / "scripts/hooks/eins.py").write_text('"""Prüft den Ausgang."""\nprint(1)', encoding="utf-8")
    (tmp_path / "scripts/hooks/zwei.sh").write_text('#!/bin/sh\n# Meldet den Stand.\nexec true', encoding="utf-8")
    namen = ["ci_teststufe", "ci_nur_docs", "ci_testliste_vergleich", "ci_tests_vergessen", "park_wiedervorlage"]
    for name in namen:
        (tmp_path / f"scripts/{name}.py").touch()
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## CI — " + " + ".join(f"`scripts/{n}.py`" for n in namen[:4])
        + "\nText: `docs/tech/scripts/ci.md`\n", encoding="utf-8")
    (tmp_path / "docs/tech/scripts/ci.md").write_text("\n".join(
        f"### Teil — `scripts/{name}.py`\n- **Zweck:** Eigener Zweck {name}\nBeiläufig `fremd.py`."
        for name in namen), encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    d = cq.hooks_skripte()
    ce.schema_pruefen("hooks_skripte", d)
    assert {s["name"]: s["zweck"] for s in d["skripte"]} == {
        f"{name}.py": f"Eigener Zweck {name}" for name in namen}
    assert [h["zweck"] for h in d["hooks"]] == ["Prüft den Ausgang.", "Meldet den Stand.", "Meldet den Stand."]


def test_ideen_echter_listenweg_und_limit(monkeypatch):
    aufrufe = []

    def run(args):
        aufrufe.append(args)
        assert args[:3] == ["gh", "issue", "list"]
        assert args[args.index("--limit") + 1] == "1000"
        assert args[args.index("--state") + 1] == "open"
        return json.dumps([{"number": n, "title": f"Idee {n}", "createdAt": "2026-11-19T12:00:00Z", "url": f"https://example.test/{n}"} for n in (1, 2)] if args[-1] == "idee" else [])

    monkeypatch.setattr(cq, "worker_faelle", lambda: [])
    monkeypatch.setattr(cq, "wiedervorlagen", lambda: {"faellig": 0})
    monkeypatch.setattr(cq, "aufruf", run)
    assert cq.vergessen()["ideen_offen"] == 2
    assert [a[-1] for a in aufrufe] == ["geparkt", "idee"]
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps([{}] * cq.TICKET_LIMIT))
    with pytest.raises(ValueError, match="V17"):
        cq.vergessen()


@pytest.mark.parametrize("exporter,erwartet", [(1, 0), (0, None), (None, None)])
def test_keine_testprozesse_null_nur_bei_fehlendem_exporter(monkeypatch, exporter, erwartet):
    queries = []

    def prom(query, zeit):
        assert zeit == ZEIT
        queries.append(query)
        if query == 'min(up{job="windows"})' and exporter is not None:
            return [{"metric": {}, "value": [0, str(exporter)]}]
        return []

    monkeypatch.setattr(cq, "prom_query", prom)
    monkeypatch.setattr(cq, "dienste", lambda: [])
    d = cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("leistung", d)
    assert d["testlaeufe_aktiv"] == erwartet
    assert 'count(windows_process_info{ks_rolle="tests"})' in queries
    assert 'min(up{job="windows"})' in queries


@pytest.mark.parametrize("eingeschraenkt", [False, True])
def test_ticket_body_null_ist_leerer_text(tmp_path, monkeypatch, eingeschraenkt):
    t = {**ticket(7, []), "body": None}
    if eingeschraenkt:
        ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True})

    def run(args, **kwargs):
        if args[:3] == ['gh', 'api', 'graphql']:
            return json.dumps(graphql_seiten([t]))
        if args[1] == "api":
            return json.dumps([[rest_ticket(t)]])
        if args[2] == "view":
            return json.dumps({"number": 7, "comments": [kommentar(1)]})
        return json.dumps([t])

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tickets()
    ce.schema_pruefen("tickets", d)
    assert d["zuletzt"][0]["text"] == ""
    if eingeschraenkt:
        assert d["zuletzt"][0]["kommentare"][0]["id"] == "IC_1"


@pytest.mark.parametrize("historisches_ende", [
    {"run_id": "historisch", "exit_code": 0},
    {"run_id": "historisch"},
    "Formfehler in überholter Endmarke",
])
def test_graph_alle_lebenden_laeufe_und_nur_juengster_checkpoint(tmp_path, monkeypatch, historisches_ende):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    # Dieselbe Welle: ein älterer lebender Lauf im Hauptordner und im
    # Arbeitsordner, daneben überholte fehlerhafte Endmarke und neues Ende.
    quittung(main, "lebt_main", pid=10)
    root = trees / "1"
    quittung(root, "historisch", ende=historisches_ende)
    quittung(root, "lebt_alt", pid=11, started_at="2026-11-29T12:01:00+00:00")
    quittung(root, "neu", started_at="2026-11-29T12:02:00+00:00",
             ende={"run_id": "neu", "exit_code": 0,
                   "finished_at": "2026-11-29T12:03:00+00:00"})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status",
                        lambda pid, *a, **kw: "confirmed_same" if pid in (10, 11) else "dead")
    geprueft = []

    def checkpoint(q, ordner):
        geprueft.append((q["run_id"], ordner))
        assert q["ende"]["finished_at"]  # historisch fehlt dieses Feld absichtlich
        return "beendet", "Graph-Ende"

    monkeypatch.setattr(cq, "graph_halt", checkpoint)
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["quittungen"] == 4 and d["worktrees"] == 1
    assert sorted(e["stand"] for e in d["laeufe"]) == ["beendet", "laeuft", "laeuft"]
    assert all(e["welle"] == "ticket-7" for e in d["laeufe"])
    assert all(e["juengster_start"] == "2026-11-29T12:02:00+00:00" for e in d["laeufe"])
    assert geprueft == [("neu", root)]


def test_katalog_listeneintrag_ohne_python_praefix(tmp_path, monkeypatch):
    katalog = tmp_path / "SCRIPTS.md"
    katalog.write_text("# Bibliotheken\n- `scripts/worker_ablage.py`: Bibliothek, kein CLI\n"
                       "- `python scripts/anderer.py lage`: zeigt Lage\n", encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    assert cq.katalog_zwecke(katalog) == {
        "worker_ablage.py": "Bibliothek, kein CLI", "anderer.py": "zeigt Lage"}


def test_katalog_unverlinkte_blaetter_und_zweck_absatz(tmp_path, monkeypatch):
    katalog = tmp_path / "docs/tech/SCRIPTS.md"
    blaetter = katalog.parent / "scripts"
    blaetter.mkdir(parents=True)
    katalog.write_text("# Index\n", encoding="utf-8")
    (blaetter / "burst.md").write_text(
        "### Burst — `scripts/ks_burst.py`\n- **Zweck:** Schaltet Burst\n", encoding="utf-8")
    (blaetter / "koordination.md").write_text(
        "# Start — `scripts/startkoordination.py`\n## Zweck und Verbraucher\n\n"
        "Gemeinsame Reihe für `helfer`.\nKinder fragen nicht erneut.\n\n"
        "## Befehle\nNur beiläufig `fremd.py`\n", encoding="utf-8")
    (blaetter / "bibliotheken.md").write_text(
        "# Bibliotheken\n- `scripts/worker_ablage.py`: Liest die Ablage\n", encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    assert cq.katalog_zwecke(katalog) == {
        "ks_burst.py": "Schaltet Burst",
        "startkoordination.py": "Gemeinsame Reihe für `helfer`. Kinder fragen nicht erneut.",
        "worker_ablage.py": "Liest die Ablage"}


@pytest.mark.parametrize("fehler", [RuntimeError("Faden defekt"), KeyError("next"), TypeError("Formfehler")])
def test_graph_checkpoint_laufzeitfehler_nur_betroffener_lauf(tmp_path, monkeypatch, fehler):
    import graph_starter
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    quittung(main, "defekt", ende={"run_id": "defekt", "exit_code": 0,
                                   "finished_at": "2026-11-29T12:00:02+00:00"})
    quittung(trees / "1", "gut", welle_id="andere", ende={"run_id": "gut", "exit_code": 1})
    with sqlite3.connect(main / "_runtime/graph_checkpoints.sqlite") as conn:
        conn.execute("CREATE TABLE beweis (wert TEXT)")

    def kaputt(*args):
        raise fehler

    gp = SimpleNamespace(REPO_ROOT=main, build_graph=lambda pfad: None, checkpoint_stand=kaputt)
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    stand = {r["welle"]: r for r in d["laeufe"]}
    assert stand["ticket-7"]["stand"] == "ohne_ende_ungeprueft"
    assert type(fehler).__name__ in stand["ticket-7"]["text"]
    assert stand["andere"]["stand"] == "fehler"
    assert gp.REPO_ROOT == main


@pytest.mark.parametrize("inhalt", ["kaputt", "{}", '[]', json.dumps({"welle_id": "x", "started_at": "kaputt"})])
def test_graph_unzuordenbare_datei_behaelt_andere_laeufe(tmp_path, monkeypatch, capsys, inhalt):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    quittung(main, "gut")
    quittung(trees / "1", "defekt")
    (trees / "1/_runtime/graph_laeufe/defekt.json").write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "confirmed_same")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert len(d["laeufe"]) == 1 and d["laeufe"][0]["stand"] == "laeuft"
    assert d["quittungen"] == 2
    assert len(d["nicht_lesbar"]) == 1 and "defekt.json" in d["nicht_lesbar"][0]
    assert "defekt.json" in capsys.readouterr().err


def test_graph_unlesbarer_ordner_behaelt_andere_laeufe(tmp_path, monkeypatch):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    quittung(main, "gut")
    quittung(trees / "1", "defekt")
    original = Path.iterdir

    def lesen(pfad):
        if pfad == trees / "1/_runtime/graph_laeufe":
            raise PermissionError("Ordner gesperrt")
        return original(pfad)

    monkeypatch.setattr(Path, "iterdir", lesen)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "confirmed_same")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert len(d["laeufe"]) == 1 and d["laeufe"][0]["stand"] == "laeuft"
    assert "Ordner gesperrt" in d["nicht_lesbar"][0]
    # Auch ein nicht lesbares Arbeitsordner-Verzeichnis verdeckt Main nicht.
    def basis_kaputt(pfad):
        if pfad == trees:
            raise FileNotFoundError("Arbeitsordner verschwunden")
        return original(pfad)

    monkeypatch.setattr(Path, "iterdir", basis_kaputt)
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    assert len(d["laeufe"]) == 1 and "verschwunden" in d["nicht_lesbar"][0]


def test_graph_zuordenbare_formfehler_werden_ungeprueft(tmp_path, monkeypatch):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "kaputt", ende={"run_id": "kaputt"})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == "ohne_ende_ungeprueft"
    assert "exit_code" in d["laeufe"][0]["text"]


@pytest.mark.parametrize("wartend,stelle", [(0, None), (2, "bau")])
def test_leistung_stelle_nur_mit_wartendem_start(monkeypatch, wartend, stelle):
    def prom(query, zeit):
        if query == cq.LEISTUNG_QUERIES["wartende_starts"]:
            return [{"metric": {}, "value": [0, str(wartend)]}]
        if query.startswith("max by (stelle)"):
            return [{"metric": {"stelle": "bau"}, "value": [0, "0"]}]
        return []

    monkeypatch.setattr(cq, "prom_query", prom)
    monkeypatch.setattr(cq, "dienste", lambda: [])
    d = cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("leistung", d)
    assert d["stelle"] == stelle and d["wartende_starts"] == wartend


@pytest.mark.parametrize("fehler,art", [(ValueError("JSON defekt"), "ungueltig"),
    (subprocess.CalledProcessError(1, ["gh"], stderr="HTTP 502"), "exit")])
def test_ticket_vollabruf_fehler_nur_eigene_huelle(tmp_path, monkeypatch, fehler, art):
    # Audit-Randpunkt: kein Wegfangen als Erfolg; vorhandene Prozessgrenze
    # schreibt die Fehlerhülle, unabhängige Quellen und Index bleiben nutzbar.
    def kaputt(*args, **kwargs):
        raise fehler

    monkeypatch.setattr(cq, "aufruf", kaputt)

    def prozess(args, **kwargs):
        if args == ["tickets"]:
            with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
                rc = cq.main(["tickets"])
            kwargs["stdout"].write(aus.getvalue().encode())
            return subprocess.CompletedProcess(args, rc)
        kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    ce.sammeln(tmp_path, {"tickets": ["tickets"], "test": ["gut"]})
    daten = tmp_path / "assets/daten"
    h = json.loads((daten / "tickets.json").read_text(encoding="utf-8"))
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == art
    assert json.loads((daten / "test.json").read_text(encoding="utf-8"))["zustand"] == "ok"
    assert json.loads((daten / "index.json").read_text(encoding="utf-8"))["quellen"] == ["tickets", "test"]


def _graph_fassade(tmp_path, monkeypatch, beim_stand=None):
    """graph_checkpoint_ende gegen Attrappen des Graph-Lesers; liefert (q, ziel)."""
    import graph_starter
    ziel = tmp_path / "ziel"
    db = tmp_path / "cp.sqlite"
    with closing(sqlite3.connect(db)) as con:
        con.execute("create table t(x)")
    monkeypatch.setattr(ce, "ausgabeort", lambda: ziel)

    def stand(kopie, welle):
        if beim_stand:
            beim_stand(Path(kopie))
        return {"fehler": None, "vorhanden": False, "ende": True}

    gp = SimpleNamespace(REPO_ROOT=None, build_graph=lambda p: None, checkpoint_stand=stand,
                         faden_steuere_stand=lambda k, w: {"fehler": None, "next": [], "werte": None})
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    return {"checkpoint_db": str(db), "welle_id": "w", "started_at": 0,
            "ende": {"finished_at": 1, "exit_code": 0}}, ziel


def test_arbeitsordner_ueberlappender_lauf_raeumt_lebenden_nicht(tmp_path, monkeypatch):
    # Fehler (Audit): geteilter fester Ordner - der zweite Lauf loeschte die aktive Kopie des ersten.
    spaeter = {}

    def zweiter_lauf(kopie):
        spaeter["kopie_vor"] = kopie.is_file()
        # zweiter Lauf startet, waehrend der erste (PID lebt = dieser Prozess) seinen Ordner haelt, auch bei hohem Alter
        alt = time.time() - 10 * cq.VERWAIST_ALTER_S
        os.utime(kopie.parent, (alt, alt))
        with cq.arbeitsordner(ziel, "graph") as zweiter:
            spaeter["zweiter"] = zweiter
        spaeter["kopie_nach"] = kopie.is_file()

    q, ziel = _graph_fassade(tmp_path, monkeypatch, zweiter_lauf)
    assert cq.graph_checkpoint_ende(q, tmp_path)[0] == "beendet"
    assert spaeter["kopie_vor"] and spaeter["kopie_nach"]
    assert not list((ziel / cq.ARBEIT_WURZEL).iterdir())


def _toter_ordner(ziel, alter_s, name="graph-999999-abc123"):
    ordner = ziel / cq.ARBEIT_WURZEL / name
    ordner.mkdir(parents=True)
    (ordner / "checkpoint.sqlite").write_bytes(b"rest")
    zeit = time.time() - alter_s
    os.utime(ordner, (zeit, zeit))
    return ordner


def test_arbeitsordner_verwaister_alter_ordner_toter_pid_wird_geraeumt(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: False)
    alt = _toter_ordner(tmp_path, 2 * cq.VERWAIST_ALTER_S)
    fremd = tmp_path / cq.ARBEIT_WURZEL / "kein-muster"
    fremd.mkdir()
    with cq.arbeitsordner(tmp_path, "graph"):
        assert not alt.exists()
        assert fremd.is_dir()


def test_arbeitsordner_junger_ordner_toter_pid_bleibt(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: False)
    jung = _toter_ordner(tmp_path, 5)
    with cq.arbeitsordner(tmp_path, "graph"):
        assert jung.is_dir()


def test_arbeitsordner_alter_ordner_lebender_pid_bleibt(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: True)
    alt = _toter_ordner(tmp_path, 10 * cq.VERWAIST_ALTER_S)
    with cq.arbeitsordner(tmp_path, "graph"):
        assert alt.is_dir()


def test_pid_lebt_eigener_prozess_lebt_unbenutzte_pid_nicht():
    assert cq._pid_lebt(os.getpid())
    assert not cq._pid_lebt(4194000)


class _Kern:
    """Attrappe der kernel32-Aufrufe: handle (0 = OpenProcess scheitert), Exit-Code, GetExitCodeProcess-Erfolg."""

    def __init__(self, handle=1, code=259, ok=True):
        self.handle, self.code, self.ok = handle, code, ok

    def OpenProcess(self, *args):  # noqa: N802 - Win32-Name
        return self.handle

    def GetExitCodeProcess(self, handle, ref):  # noqa: N802
        ref._obj.value = self.code
        return self.ok

    def CloseHandle(self, handle):  # noqa: N802
        return 1


@pytest.mark.parametrize("kern, fehler, lebt", [
    (_Kern(handle=0), 87, False),               # ERROR_INVALID_PARAMETER: Prozess existiert nicht
    (_Kern(handle=0), 5, True),                 # Zugriff verweigert: existiert
    (_Kern(handle=0), 1234, True),              # anderer Fehler: unbekannt -> lebend
    (_Kern(code=0), 0, False),                  # nachgewiesen beendet
    (_Kern(code=259), 0, True),                 # STILL_ACTIVE
    (_Kern(ok=False), 0, True),                 # GetExitCodeProcess scheitert: unbekannt -> lebend
])
def test_pid_lebt_windows_nur_nachgewiesenes_ende_ist_tot(kern, fehler, lebt):
    assert cq._pid_lebt_windows(4242, kern, lambda: fehler) is lebt


def test_arbeitsordner_ordner_verschwindet_vor_stat_kein_abbruch(tmp_path, monkeypatch):
    # Fehler (Audit R2): paralleler Raeumer entfernt den Ordner zwischen Pruefung und stat -> FileNotFoundError
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: False)
    weg = _toter_ordner(tmp_path, 2 * cq.VERWAIST_ALTER_S)
    echt = Path.stat
    aufrufe = []

    def stat(self, *a, **k):
        if self == weg:
            aufrufe.append(1)
            if len(aufrufe) > 1:  # 1. Aufruf = is_dir (Ordner noch da), danach verschwunden
                raise FileNotFoundError(2, "weg", str(self))
        return echt(self, *a, **k)

    monkeypatch.setattr(Path, "stat", stat)
    with cq.arbeitsordner(tmp_path, "graph") as eigen:
        assert eigen.is_dir()


# ---------------------------------------------------------------- E18: Quelle `herzschlag`
#
# Attrappen nur an der Prozessgrenze: `herzschlag._lauf` (gh und orca) und die Protokolldatei im
# Wegwerf-Ordner (KS_ABLAGE_ORDNER). Kein Schreibaufruf, kein echtes gh/orca.
import herzschlag as hz  # noqa: E402

HERZ_JETZT = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)
HERZ_URL = "https://github.com/Hans-Henschel/kalter-stern/issues/{t}#issuecomment-{k}"


def _iso(sekunden_vorher, jetzt=HERZ_JETZT):
    return datetime.fromtimestamp(jetzt.timestamp() - sekunden_vorher, timezone.utc).isoformat()


def herz_zeile(ergebnis="gesendet", *, vor_s=60, ticket="2818", kommentar="7000", sitzung="S-1", verzug=10.0):
    zeit = _iso(vor_s)
    return {"zeit": zeit, "empfangen": zeit, "zugestellt": zeit if ergebnis == "gesendet" else None,
            "ticket": ticket, "kommentar_id": kommentar, "erstellt": zeit, "autor": "x", "orca_bin": "orca",
            "orca_quelle": "PATH", "ergebnis": ergebnis, "grund": None,
            "sitzung": sitzung if ergebnis in ("gesendet", "eigen", "unzugestellt") else None,
            "verzug_s": verzug if ergebnis == "gesendet" else None}


def herz_nachricht(zeile, *, an=None, vor_s=50, delivered=True, read=1, url=None):
    erstellt = _iso(vor_s)
    url = url or HERZ_URL.format(t=zeile["ticket"], k=zeile["kommentar_id"])
    return {"id": "m", "to_handle": an or "orca_session_id:" + zeile["sitzung"], "created_at": erstellt,
            "delivered_at": erstellt if delivered else None, "read": read,
            "body": "Neuer Kommentar an ticket-%s: Vorschau - %s\nAutomatisch vom Herzschlag" % (zeile["ticket"], url)}


class HerzWelt:
    """gh-/orca-Attrappe an `herzschlag._lauf`; zählt jeden Aufruf (0 Schreibaufrufe)."""

    def __init__(self, tmp_path, monkeypatch):
        self.aufrufe = []
        self.postfach = []
        self.orca_fehler = None
        ablage = tmp_path / "ablage_zustand"  # nur dieser Ordner ist für Tests erlaubt (conftest)
        ablage.mkdir()
        self.protokoll = ablage / "herzschlag.jsonl"
        monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ablage))
        monkeypatch.setenv("KS_GH_BIN", "gh-attrappe")
        monkeypatch.setenv("KS_ORCA_BIN", "orca-attrappe")
        monkeypatch.setattr(hz, "_jetzt", lambda: HERZ_JETZT)
        monkeypatch.setattr(hz, "_lauf", self.lauf)

    def zeilen(self, *zeilen, ende="\n"):
        text = "".join(json.dumps(z) + "\n" for z in zeilen)
        self.protokoll.write_text(text.rstrip("\n") + ende if zeilen else "", encoding="utf-8", newline="")

    def lauf(self, befehl, sekunden, was):
        self.aufrufe.append((list(befehl), sekunden, was))
        assert befehl[0] == "orca-attrappe" and befehl[1:3] == ["orchestration", "inbox"], befehl
        if self.orca_fehler:
            raise hz.HerzschlagFehler(self.orca_fehler)
        return SimpleNamespace(stdout=json.dumps({"id": "x", "ok": True, "result": {"messages": self.postfach}}))

    def schreibend(self):
        """Alle Aufrufe, die etwas senden oder schreiben würden (muss immer leer sein)."""
        funde = []
        for b, _, _ in self.aufrufe:
            api_nicht_get = b[1:2] == ["api"] and "--method" in b and b[b.index("--method") + 1] != "GET"
            if api_nicht_get or {"send", "reply", "comment", "issue", "check"} & set(b):
                funde.append(b)
        return funde


@pytest.fixture
def herz(tmp_path, monkeypatch):
    return HerzWelt(tmp_path, monkeypatch)


def herz_lesen(herz):
    daten = cq.herzschlag()
    ce.schema_pruefen("herzschlag", daten)
    assert herz.schreibend() == []
    return daten


# Gefangene Fehler: fehlende Dauerquelle, falsche inklusive 60-s-Grenze,
# unlesbare Stempel als Entwarnung und weitere Abfrage des abgeschalteten Workflows.
@pytest.mark.parametrize("alter_s", [0, 10, 60])
def test_herzschlag_dauer_online_bei_frischem_stempel(herz, alter_s):
    import herzschlag_dauer as hd
    stempel = herz.protokoll.parent / hd.STEMPEL_NAME
    stempel.write_text(json.dumps({"schema": 1, "eintraege": {
        "zeit": _iso(alter_s), "pid": 4711, "letzter_kommentar_id": 9876}}), encoding="utf-8")
    assert herz_lesen(herz)["dauer"] == {
        "status": "online", "alter_s": alter_s, "pid": 4711, "letzter_kommentar_id": 9876}


@pytest.mark.parametrize("inhalt,status,alter", [
    (None, "fehlt", None),
    (json.dumps({"schema": 1, "eintraege": {"zeit": _iso(60.01), "pid": 4711,
                                          "letzter_kommentar_id": None}}), "veraltet", 60.01),
    ("kaputt", "unlesbar", None),
    (json.dumps({"schema": 1, "eintraege": {"zeit": "kaputt"}}), "unlesbar", None),
    (json.dumps({"schema": 1, "eintraege": {}}), "unlesbar", None),
])
def test_herzschlag_dauer_veraltet_und_fehlt(herz, inhalt, status, alter):
    import herzschlag_dauer as hd
    if inhalt is not None:
        (herz.protokoll.parent / hd.STEMPEL_NAME).write_text(inhalt, encoding="utf-8")
    d = herz_lesen(herz)["dauer"]
    assert d["status"] == status
    assert d["alter_s"] == (pytest.approx(alter) if alter is not None else None)
    if status in ("fehlt", "unlesbar"):
        assert d["pid"] is None and d["letzter_kommentar_id"] is None


def test_herzschlag_d2_datei_fehlt_laesst_protokollwerte_weg_und_runner_bleiben(herz):
    d = herz_lesen(herz)
    p = d["protokoll"]
    assert p["vorhanden"] is False and p["pfad"] == str(herz.protokoll)
    for feld in ("zeilen", "unlesbar", "letzter_eintrag", "letzte_zustellung", "zaehlung_24h",
                 "verspaetet_24h", "endzeile_unvollstaendig_seit_s"):
        assert p[feld] is None, feld
    assert d["empfang"] is None
    assert not [b for b, _, _ in herz.aufrufe if b[0] == "orca-attrappe"]


def test_herzschlag_d2_vorhandene_leere_datei_ist_noch_keine_zeilen_nicht_fehlt(herz):
    herz.zeilen()
    p = herz_lesen(herz)["protokoll"]
    assert p["vorhanden"] is True and p["zeilen"] == 0 and p["unlesbar"] == 0
    assert p["letzter_eintrag"] is None and p["letzte_zustellung"] is None
    assert p["zaehlung_24h"] == {k: 0 for k in ("gesendet", "eigen", "gefiltert", "keine_sitzung",
                                                "unzugestellt", "fehler", "sonstige")}


def test_herzschlag_d4a_letzte_zeile_ohne_zeilenende_still_jung_nicht_gezaehlt(herz):
    herz.zeilen(herz_zeile(vor_s=300), herz_zeile(vor_s=30, kommentar="7001"), ende="")
    jetzt = HERZ_JETZT.timestamp()
    os.utime(herz.protokoll, (jetzt - 10, jetzt - 10))
    # Die echte Uhr des Dateisystems ist nicht HERZ_JETZT: die Endzeilen-Grenze rechnet mit hz._jetzt().
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 1 and p["unlesbar"] == 0 and p["endzeile_unvollstaendig_seit_s"] is None
    # Beim nächsten Lauf ist die Zeile mit \n abgeschlossen und normal lesbar.
    herz.protokoll.write_bytes(herz.protokoll.read_bytes() + b"\n")
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 2 and p["unlesbar"] == 0


def test_herzschlag_d4c_liegengebliebene_endzeile_wird_sichtbar_ohne_unlesbar_zu_zaehlen(herz):
    herz.protokoll.write_bytes(json.dumps(herz_zeile(vor_s=300)).encode("utf-8") + b'\n{"zeit": "halb')
    jetzt = HERZ_JETZT.timestamp()
    os.utime(herz.protokoll, (jetzt - 300, jetzt - 300))
    p = herz_lesen(herz)["protokoll"]
    assert p["endzeile_unvollstaendig_seit_s"] == pytest.approx(300, abs=0.5)
    assert p["unlesbar"] == 0 and p["zeilen"] == 1
    os.utime(herz.protokoll, (jetzt - 119, jetzt - 119))  # jünger als 120 s: still wie d4a
    assert herz_lesen(herz)["protokoll"]["endzeile_unvollstaendig_seit_s"] is None
    os.utime(herz.protokoll, (jetzt - 121, jetzt - 121))  # gerade älter als 120 s: sichtbar
    assert herz_lesen(herz)["protokoll"]["endzeile_unvollstaendig_seit_s"] == pytest.approx(121, abs=0.5)


def test_herzschlag_d4b_beschaedigte_zeile_mit_zeilenende_zaehlt_eins_zustand_ok_zahlen_gueltig(herz):
    herz.protokoll.write_text(
        json.dumps(herz_zeile(vor_s=500)) + "\n" + '{"zeit": "kaputt\n' + json.dumps(herz_zeile(vor_s=100, kommentar="7001")) + "\n"
        + json.dumps(herz_zeile("eigen", vor_s=50)) + "\n", encoding="utf-8", newline="")
    for _ in range(2):  # im ersten und im zweiten Lauf (dauerhafte Beschädigung)
        p = herz_lesen(herz)["protokoll"]
        assert p["unlesbar"] == 1 and p["zeilen"] == 3 and p["endzeile_unvollstaendig_seit_s"] is None
        assert p["zaehlung_24h"]["gesendet"] == 2 and p["zaehlung_24h"]["eigen"] == 1
        assert p["letzter_eintrag"] == _iso(50)
    # W9.4(b), #3119: auch der Bestandsleser ueberspringt die kaputte Zeile;
    # die unabhaengige Kachel-Zaehlung oben bleibt unveraendert geprueft.
    assert hz._protokoll_lesen() == [herz_zeile(vor_s=500),
                                     herz_zeile(vor_s=100, kommentar="7001"),
                                     herz_zeile("eigen", vor_s=50)]


def test_herzschlag_beschaedigung_arten_nichtobjekt_und_zeile_ohne_lesbare_zeit(herz):
    herz.protokoll.write_text("[1, 2]\n" + json.dumps({"ergebnis": "gesendet"}) + "\n"
                              + json.dumps({"zeit": "gestern", "ergebnis": "gesendet"}) + "\n\n"
                              + json.dumps(herz_zeile()) + "\n", encoding="utf-8", newline="")
    p = herz_lesen(herz)["protokoll"]
    assert p["unlesbar"] == 3 and p["zeilen"] == 1


def test_herzschlag_protokoll_nur_aus_beschaedigten_zeilen_zaehlt_sie_und_hat_null_lesbare(herz):
    herz.protokoll.write_bytes(b"{kaputt\n[1]\n")
    p = herz_lesen(herz)["protokoll"]
    assert p["vorhanden"] is True and p["zeilen"] == 0 and p["unlesbar"] == 2 and p["letzter_eintrag"] is None


def test_herzschlag_protokoll_nur_aus_alter_unvollstaendiger_endzeile_wird_sichtbar(herz):
    herz.protokoll.write_bytes(b'{"zeit": "halb')
    jetzt = HERZ_JETZT.timestamp()
    os.utime(herz.protokoll, (jetzt - 400, jetzt - 400))
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 0 and p["unlesbar"] == 0 and p["endzeile_unvollstaendig_seit_s"] == pytest.approx(400, abs=0.5)


def test_herzschlag_zeilenende_crlf_wie_windows_schreibt_ist_normal_lesbar(herz):
    herz.protokoll.write_bytes((json.dumps(herz_zeile()) + "\r\n").encode("utf-8"))
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 1 and p["unlesbar"] == 0 and p["endzeile_unvollstaendig_seit_s"] is None


def test_herzschlag_zaehlung_24h_je_ergebnis_verspaetet_letzte_zustellung_und_fenstergrenze(herz):
    zeilen = [herz_zeile("gesendet", vor_s=25 * 3600), herz_zeile("eigen", vor_s=24 * 3600 + 1),
              herz_zeile("gesendet", vor_s=3600, verzug=121.0, ticket="11"),
              herz_zeile("gesendet", vor_s=1800, verzug=120.0, ticket="12"),
              herz_zeile("eigen", vor_s=1700), herz_zeile("gefiltert", vor_s=1600),
              herz_zeile("keine_sitzung", vor_s=1500), herz_zeile("unzugestellt", vor_s=1400),
              herz_zeile("fehler", vor_s=1300), herz_zeile("vormerkung_fehler", vor_s=1200),
              herz_zeile("neu_erfunden", vor_s=1100)]
    herz.zeilen(*zeilen)
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 11
    assert p["zaehlung_24h"] == {"gesendet": 2, "eigen": 1, "gefiltert": 1, "keine_sitzung": 1,
                                 "unzugestellt": 1, "fehler": 1, "sonstige": 2}
    assert p["verspaetet_24h"] == 1  # nur verzug_s > 120; 120,0 zählt nicht
    assert p["letzte_zustellung"] == {"zeit": _iso(1800), "ticket": "12", "verzug_s": 120.0}
    assert p["letzter_eintrag"] == _iso(1100)


def test_herzschlag_letzter_eintrag_30_h_alt_bleibt_ohne_urteil_im_datenwert(herz):
    herz.zeilen(herz_zeile(vor_s=30 * 3600))
    p = herz_lesen(herz)["protokoll"]
    assert p["letzter_eintrag"] == _iso(30 * 3600) and p["zaehlung_24h"]["gesendet"] == 0


def test_herzschlag_keine_zahl_ausser_den_drei_zeitfenstern_im_quelltext():
    quelle = (cq.ROOT / "scripts/cockpit_quellen.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index("ZAEHL_FENSTER_S = "):quelle.index("LESER = {")]
    assert cq.ZAEHL_FENSTER_S == 24 * 3600 and cq.FEHLER_FENSTER_S == 3 * 3600
    # W9.13: Queue-Grenzen entfallen mit der Workflow-Abfrage; Dauer-Frische ist jetzt 60 s.
    assert "hz.VERSPAETUNG_S" in teil and cq.DAUER_STEMPEL_FRISCH_S == 60
    assert not re.search(r"\b(120|43200|12 \* 3600)\b", teil)


def empfang_lage(herz, anzahl=5, **kw):
    zeilen = [herz_zeile(vor_s=3000 - 100 * i, ticket=str(100 + i), kommentar=str(9000 + i), sitzung="S-%d" % i, **kw)
              for i in range(anzahl)]
    herz.zeilen(*zeilen)
    return zeilen


def test_herzschlag_d8_1_alle_fuenf_angekommen_gelesen_nicht_rot(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert (e["geprueft"], e["angekommen"], e["gelesen"], e["ungelesen"]) == (5, 5, 5, 0)
    assert e["nicht_zugestellt_im_postfach"] == [] and e["nicht_im_postfach"] == 0
    orca = [b for b, _, _ in herz.aufrufe if b[0] == "orca-attrappe"]
    assert len(orca) == 1 and orca[0][1:] == ["orchestration", "inbox", "--limit", "1000", "--full", "--json"]
    assert [s for b, s, _ in herz.aufrufe if b[0] == "orca-attrappe"] == [8]


def test_herzschlag_d8_stichprobe_sind_die_juengsten_fuenf_gesendet_zeilen_der_24_h(herz):
    zeilen = empfang_lage(herz, anzahl=8)
    herz.postfach = [herz_nachricht(z) for z in zeilen[3:]]
    e = herz_lesen(herz)["empfang"]
    assert e["geprueft"] == 5 and e["angekommen"] == 5  # die drei ältesten werden nicht gefragt
    herz.zeilen(herz_zeile(vor_s=25 * 3600), herz_zeile("eigen", vor_s=60))
    e = herz_lesen(herz)["empfang"]
    assert e["geprueft"] == 0 and e["nicht_pruefbar"] == {"anzahl": 0, "grund": None}
    assert len([b for b, _, _ in herz.aufrufe if b[0] == "orca-attrappe"]) == 1  # kein zweiter Aufruf (d2d)


def test_herzschlag_d8_2g_aehnliche_id_praefix_ist_kein_treffer(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]]
    z = zeilen[4]
    herz.postfach.append(herz_nachricht(z, url=HERZ_URL.format(t=z["ticket"], k=z["kommentar_id"]) + "9"))
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["nicht_im_postfach"]) == (4, 1)


def test_herzschlag_d8_2h_id_nur_im_vorschautext_ist_kein_treffer(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]]
    z = zeilen[4]
    fremd = herz_nachricht(z, url=HERZ_URL.format(t="999", k="1"))
    fremd["body"] = fremd["body"].replace("Vorschau", "Vorschau #issuecomment-" + z["kommentar_id"] + " " + HERZ_URL.format(t=z["ticket"], k=z["kommentar_id"]))
    fremd["body"] += "\n" + HERZ_URL.format(t=z["ticket"], k=z["kommentar_id"])  # auch eine spätere Zeile zählt nicht
    herz.postfach.append(fremd)
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["nicht_im_postfach"]) == (4, 1)


def test_herzschlag_d8_2i_zwei_treffer_die_fruehere_nicht_vor_empfangen_gilt(herz):
    zeilen = empfang_lage(herz, anzahl=1)
    z = zeilen[0]
    alt = herz_nachricht(z, vor_s=5000, delivered=True)          # vor `empfangen`: zählt nicht
    spaet = herz_nachricht(z, vor_s=300, delivered=False)        # früheste gültige, ohne Zustellmarke, alt genug
    spaeter = herz_nachricht(z, vor_s=10, delivered=True)
    herz.postfach = [spaeter, alt, spaet]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 0 and e["nicht_zugestellt_im_postfach"] == [{"ticket": "100", "kommentar_id": "9000"}]


def test_herzschlag_d8_2j_gleiche_url_andere_sitzung_ist_nie_angekommen(herz):
    zeilen = empfang_lage(herz, anzahl=1)
    herz.postfach = [herz_nachricht(zeilen[0], an="orca_session_id:ANDERE")]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 0 and e["nicht_im_postfach"] == 1 and e["nicht_zugestellt_im_postfach"] == []


def test_herzschlag_d8_2j_neue_sendung_an_richtige_sitzung_fehlt_alte_ist_vor_empfangen(herz):
    zeilen = empfang_lage(herz, anzahl=1)
    herz.postfach = [herz_nachricht(zeilen[0], vor_s=9000)]  # an die richtige Sitzung, aber vor `empfangen`
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 0 and e["nicht_im_postfach"] == 1


def test_herzschlag_d8_2k_nur_run_adresse_ist_grau_an_lauf_adressiert(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]] + [herz_nachricht(zeilen[4], an="run:abc")]
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["an_lauf_adressiert"], e["nicht_im_postfach"]) == (4, 1, 0)


def test_herzschlag_d8_2_und_2b_nicht_im_postfach_ist_grau_mit_zahl_egal_ob_fenster_deckt(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]]
    e = herz_lesen(herz)["empfang"]
    assert (e["geprueft"], e["angekommen"], e["nicht_im_postfach"]) == (5, 4, 1)
    assert e["nicht_zugestellt_im_postfach"] == [] and e["nicht_zugestellt"]["anzahl"] == 0
    # 2b: das Fenster deckt die Sendung nicht (genau --limit fremde, jüngere Zeilen); gleiche Anzeige.
    fremd = herz_nachricht(dict(zeilen[0], ticket="1", kommentar_id="1"), vor_s=5)
    herz.postfach = [fremd] * cq.EMPFANG_LIMIT
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["nicht_im_postfach"]) == (0, 5)


def test_herzschlag_d8_2e_im_postfach_ohne_zustellmarke_alt_rot_jung_neutral(herz):
    zeilen = empfang_lage(herz, anzahl=2)
    herz.postfach = [herz_nachricht(zeilen[0], vor_s=300, delivered=False), herz_nachricht(zeilen[1], vor_s=30, delivered=False)]
    e = herz_lesen(herz)["empfang"]
    assert e["nicht_zugestellt_im_postfach"] == [{"ticket": "100", "kommentar_id": "9000"}]
    assert e["offen_jung"] == 1 and e["angekommen"] == 0
    herz.postfach = [herz_nachricht(zeilen[0], vor_s=120, delivered=False), herz_nachricht(zeilen[1], vor_s=121, delivered=False)]
    e = herz_lesen(herz)["empfang"]
    assert [x["ticket"] for x in e["nicht_zugestellt_im_postfach"]] == ["101"] and e["offen_jung"] == 1  # 120 s ist noch jung


def test_herzschlag_d8_2f_ungelesen_ist_grau_und_zaehlt_als_angekommen(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z, read=0 if i == 4 else 1) for i, z in enumerate(zeilen)]
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["gelesen"], e["ungelesen"]) == (5, 4, 1)


@pytest.mark.parametrize("ergebnis", ["unzugestellt", "fehler"])
def test_herzschlag_d8_2c_nicht_zugestellt_in_3_h_ist_rot_unabhaengig_von_der_stichprobe(herz, ergebnis):
    zeilen = empfang_lage(herz)
    herz.zeilen(*zeilen, herz_zeile(ergebnis, vor_s=3 * 3600 - 60, ticket="555"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 5
    assert e["nicht_zugestellt"] == {"anzahl": 1, "arten": {ergebnis: 1}, "juengstes_ticket": "555"}


def test_herzschlag_d8_2c_aelter_als_3_h_ist_nicht_mehr_rot_die_24_h_zaehlung_zeigt_es_weiter(herz):
    zeilen = empfang_lage(herz)
    herz.zeilen(*zeilen, herz_zeile("unzugestellt", vor_s=3 * 3600 + 60, ticket="555"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    d = herz_lesen(herz)
    assert d["empfang"]["nicht_zugestellt"]["anzahl"] == 0 and d["protokoll"]["zaehlung_24h"]["unzugestellt"] == 1


def test_herzschlag_d8_2c2_mischfall_fuenf_angekommen_dazu_jungere_fehler_zeile_rot_mit_art_und_ticket(herz):
    zeilen = [herz_zeile(vor_s=7200 - 10 * i, ticket=str(100 + i), kommentar=str(9000 + i), sitzung="S-%d" % i) for i in range(5)]
    herz.zeilen(*zeilen, herz_zeile("fehler", vor_s=600, ticket="321"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 5 and e["nicht_zugestellt"] == {"anzahl": 1, "arten": {"fehler": 1}, "juengstes_ticket": "321"}


def test_herzschlag_d8_2c3_und_2c4_keine_sitzung_und_vormerkung_fehler_sind_neutral_mit_zaehlung(herz):
    zeilen = empfang_lage(herz)
    herz.zeilen(*zeilen, herz_zeile("keine_sitzung", vor_s=500), herz_zeile("vormerkung_fehler", vor_s=400),
                herz_zeile("gesendet", vor_s=399, ticket="100", kommentar="9000", sitzung="S-0"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert e["nicht_zugestellt"]["anzahl"] == 0 and e["ohne_sitzung_3h"] == 1


def test_herzschlag_d8_4_orca_fehlt_ist_nicht_pruefbar_grau_quelle_ok_protokollzahlen_bleiben(herz):
    empfang_lage(herz)
    herz.orca_fehler = "orca orchestration inbox scheitert: FileNotFoundError: nicht vorhanden"
    d = herz_lesen(herz)
    assert d["empfang"]["geprueft"] == 0 and d["empfang"]["angekommen"] == 0
    assert d["empfang"]["nicht_pruefbar"] == {"anzahl": 5, "grund": herz.orca_fehler}
    assert d["protokoll"]["zeilen"] == 5 and d["protokoll"]["zaehlung_24h"]["gesendet"] == 5


@pytest.mark.parametrize("ausgabe", ["kein json", json.dumps({"ok": False}), json.dumps({"ok": True, "result": {}}),
                                     json.dumps({"ok": True, "result": {"messages": "x"}}), json.dumps([1])])
def test_herzschlag_d8_orca_ausgabe_unlesbar_ist_nicht_pruefbar_nie_ein_urteil(herz, monkeypatch, ausgabe):
    empfang_lage(herz)
    alt = hz._lauf
    monkeypatch.setattr(hz, "_lauf", lambda b, s, w: SimpleNamespace(stdout=ausgabe) if b[0] == "orca-attrappe" else alt(b, s, w))
    e = herz_lesen(herz)["empfang"]
    assert e["nicht_pruefbar"]["anzahl"] == 5 and "unlesbar" in e["nicht_pruefbar"]["grund"] and e["angekommen"] == 0


def test_herzschlag_main_gibt_gueltiges_json_nach_schema_aus(herz, capsys):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    assert cq.main(["herzschlag"]) == 0
    ce.schema_pruefen("herzschlag", json.loads(capsys.readouterr().out))


def test_herzschlag_ohne_wartende_und_ohne_vormerkzaehler(herz):
    # W11.1 Neu (1): Bestand prueft Schreibfreiheit, nicht die entfallenden Lesefelder.
    herz.zeilen(herz_zeile())
    daten = cq.herzschlag()
    assert "wartende" not in daten
    assert "vormerkung_" + "gescheitert_3h" not in daten["empfang"]
    assert "_herzschlag_" + "wartende" not in Path(cq.__file__).read_text(encoding="utf-8")
    assert not any(b[1:3] == ["run", "list"] for b, _, _ in herz.aufrufe)


def test_w112b_herzschlag_ohne_gh_im_quelltext_und_lauf(herz):
    import inspect
    quelle = Path(cq.__file__).read_text(encoding="utf-8")
    teil = quelle[quelle.index("ZAEHL_FENSTER_S = "):quelle.index("# E20: Mutations-Trend")]
    assert "GH_BIN_ENV" not in teil and "worker_runner" not in inspect.getsource(cq.herzschlag)
    herz.zeilen(herz_zeile())
    herz_lesen(herz)
    assert not any(b[0] == "gh-attrappe" for b, _, _ in herz.aufrufe)


def test_herzschlag_hat_keinen_schreibweg_im_quelltext():
    quelle = (cq.ROOT / "scripts/cockpit_quellen.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index("ZAEHL_FENSTER_S = "):quelle.index("LESER = {")]
    code = " ".join(z for z in teil.splitlines() if not z.lstrip().startswith("#"))
    for verboten in ('"send"', '"reply"', '"POST"', '"issue"', '"comment"', ".write_text", ".write_bytes", "open("):
        assert verboten not in code, verboten


def test_herzschlag_importiert_die_unterstrich_funktionen_des_bestands_und_bricht_laut_wenn_eine_fehlt():
    # W10.1: nur noch produktiv genutzte Namen; Wartende-Workflow seit 2026-12-13 aus.
    for name in ("_protokoll_pfad", "_orca_weg", "_epoch",
                 "_lauf", "_jetzt", "VERSPAETUNG_S", "HerzschlagFehler"):
        assert hasattr(hz, name), name
    assert hz.VERSPAETUNG_S == 120



# ---------------------------------------------------------------- E20: Quelle `mutation_trend`
#
# Gefangener Fehler: die Quelle fehlt (kein Eintrag in LESER/QUELLEN/SCHEMATA), oder ein Holweg-/Verlaufsfehler
# wird still zu einer Zahl, statt als Ausfall mit Grund zu enden. Attrappen nur an `cq.aufruf` (gh) und am
# Verlauf als Artefakt-Datei; keine echten gh-Aufrufe, kein Schreibaufruf.
import mutation_trend as mt  # noqa: E402

MUT_ARTEFAKT = {"id": 15984807794, "name": "mutation-trend", "expired": False,
                "created_at": "2026-12-06T11:25:57Z", "expires_at": "2027-03-06T09:26:36Z",
                "workflow_run": {"id": 47633136908}}


def mut_zeile(ziel="z1", datum="2026-12-01T00:00:00Z", status="ok", quote=0.5, mutanten=100, dauer=60.0, commit="a" * 40):
    ok = status == "ok"
    getoetet = round(quote * mutanten) if ok else None
    return {"datum": datum, "commit": commit, "ziel": ziel, "mutanten": mutanten if ok else None,
            "getoetet": getoetet, "ueberlebt": mutanten - getoetet if ok else None,
            "zeitueberschreitung": 0 if ok else None, "fehler": 0 if ok else None,
            "quote": quote if ok else None, "dauer_s": dauer, "status": status}


class MutWelt:
    """gh-Attrappe an `cq.aufruf`; `verlauf` ist der Text der Datei im Artefakt (None = Datei fehlt)."""

    def __init__(self, monkeypatch):
        self.aufrufe = []
        self.artefakte = [dict(MUT_ARTEFAKT)]
        self.total = None
        self.liste_text = None
        self.fehler = None
        self.download_fehler = None
        self.verlauf = ""
        self.ordner = []
        monkeypatch.setenv("KS_GH_BIN", "gh-attrappe")
        monkeypatch.setattr(cq, "aufruf", self.aufruf)

    def zeilen(self, *zeilen, ende="\n"):
        self.verlauf = "".join(json.dumps(z) + ende for z in zeilen)

    def aufruf(self, args, *, timeout=cq.ZEITGRENZE_S):
        self.aufrufe.append((list(args), timeout))
        assert args[0] == "gh-attrappe", args
        if self.fehler:
            raise self.fehler
        if args[1] == "api":
            if self.liste_text is not None:
                return self.liste_text
            total = len(self.artefakte) if self.total is None else self.total
            return json.dumps({"total_count": total, "artefakte": None, "artifacts": self.artefakte})
        assert args[1:3] == ["run", "download"], args
        if self.download_fehler:
            raise self.download_fehler
        ziel = Path(args[args.index("-D") + 1])
        self.ordner.append(ziel)
        if self.verlauf is not None:
            (ziel / "verlauf.jsonl").write_text(self.verlauf, encoding="utf-8")
        return ""

    def schreibend(self):
        return [a for a, _ in self.aufrufe if a[1:2] == ["api"] and ("--method" in a or "-X" in a)
                or {"workflow", "delete", "comment", "issue"} & set(a)]


@pytest.fixture
def mut(monkeypatch):
    return MutWelt(monkeypatch)


def mut_lesen(mut):
    daten = cq.mutation_trend()
    ce.schema_pruefen("mutation_trend", daten)
    assert mut.schreibend() == []
    return daten


def test_mutation_trend_ist_quelle_mit_schema_und_leser():
    assert "mutation_trend" in ce.QUELLEN and "mutation_trend" in ce.SCHEMATA and "mutation_trend" in cq.LESER


def test_mutation_trend_gesund_struktur_felder_und_gh_aufrufe_nur_lesend_mit_30_s(mut):
    mut.zeilen(mut_zeile(datum="2026-12-01T00:00:00Z"), mut_zeile(datum="2026-12-08T00:00:00Z", quote=0.55, commit="b" * 40))
    d = mut_lesen(mut)
    assert d["artefakt"] == {"lauf": 47633136908, "id": 15984807794, "erstellt": "2026-12-06T11:25:57Z",
                             "laeuft_ab": "2027-03-06T09:26:36Z"}
    assert d["zeilen_gesamt"] == 2 and d["juengste_zeile"] == "2026-12-08T00:00:00Z"
    z = d["ziele"][0]
    assert (z["ziel"], z["im_fenster"], z["aelter"]) == ("z1", 2, 0)
    assert z["eintraege"][1]["commit"] == "b" * 10 and z["eintraege"][1]["delta_text"] == "+5.00 pp"
    assert z["eintraege"][0]["delta_text"] == "–" and z["eintraege"][0]["quote_text"] == "50.00 %"
    liste, laden = (a for a, _ in mut.aufrufe)
    assert "name=mutation-trend" in liste[2] and "per_page=100" in liste[2] and "actions/artifacts" in liste[2]
    assert laden[:5] == ["gh-attrappe", "run", "download", "47633136908", "-n"] and laden[5] == "mutation-trend"
    assert all(t == 30 for _, t in mut.aufrufe)


def test_mutation_trend_waehlt_juengstes_nicht_abgelaufenes_artefakt(mut):
    alt = dict(MUT_ARTEFAKT, id=1, created_at="2026-11-01T00:00:00Z", workflow_run={"id": 11})
    neu_abgelaufen = dict(MUT_ARTEFAKT, id=2, created_at="2026-12-07T00:00:00Z", expired=True, workflow_run={"id": 22})
    mut.artefakte = [alt, neu_abgelaufen, dict(MUT_ARTEFAKT)]
    mut.zeilen(mut_zeile())
    assert mut_lesen(mut)["artefakt"]["lauf"] == 47633136908


def test_mutation_trend_arbeitsordner_ist_nach_dem_lauf_geloescht(mut, tmp_path):
    mut.zeilen(mut_zeile())
    mut_lesen(mut)
    assert mut.ordner and not mut.ordner[0].exists()
    assert list((tmp_path / cq.ARBEIT_WURZEL).iterdir()) == []
    assert ".cockpit_arbeit" in str(mut.ordner[0]) and mut.ordner[0].name.startswith("mutation_trend-")


def md_zeilen(text):
    """Parst die Markdown-Tabellen von `tabelle` (nur im Test, nie in der Quelle): {ziel: ([zeilen], aelter)}."""
    erg, ziel = {}, None
    for z in text.splitlines():
        if z.startswith("## "):
            ziel = z[3:]
            erg[ziel] = ([], 0)
        elif z.startswith("| 2") and ziel:
            erg[ziel][0].append([c.strip() for c in z.strip("|").split("|")])
        elif " ältere Einträge im Verlauf" in z:
            erg[ziel] = (erg[ziel][0], int(z.split()[0]))
    return erg


def mut_zeilen_gemischt():
    z = []
    for i in range(33):
        z.append(mut_zeile("a_ziel", "2026-10-%02dT00:00:00Z" % (i % 28 + 1) if i < 28 else "2026-11-%02dT00:00:00Z" % (i - 27),
                           quote=0.2 + i / 100, mutanten=100 + i, dauer=60.4 + i))
    z.append(mut_zeile("b_ziel", "2026-12-01T00:00:00Z", "kein_bericht", dauer=None))
    z.append(mut_zeile("b_ziel", "2026-12-02T00:00:00Z", quote=0.1234))
    z.append(mut_zeile("b_ziel", "2026-12-03T00:00:00Z", quote=0.1534, dauer=3968.0))
    return z


def test_mutation_trend_struktur_gleich_der_ausgabe_von_tabelle_zeile_fuer_zeile(mut):
    zeilen = mut_zeilen_gemischt()
    mut.zeilen(*zeilen)
    d = mut_lesen(mut)
    erwartet = md_zeilen(mt.tabelle(mt.verlauf_lesen(_schreibe(mut))))
    assert [z["ziel"] for z in d["ziele"]] == sorted(erwartet)
    for z in d["ziele"]:
        tz, aelter = erwartet[z["ziel"]]
        assert z["aelter"] == aelter and z["im_fenster"] == len(z["eintraege"]) == len(tz) <= mt.FENSTER
        for e, t in zip(z["eintraege"], tz):
            zahlen = ["–" if e[k] is None else str(e[k]) for k in ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler")]
            dauer = "–" if e["dauer_s"] is None else "%.0f" % e["dauer_s"]
            assert [e["datum"], "`%s`" % e["commit"], e["status"], *zahlen, e["quote_text"], e["delta_text"], dauer] == t


def _schreibe(mut):
    pfad = mut.ordner[0].parent.parent / "vergleich.jsonl"
    pfad.write_text(mut.verlauf, encoding="utf-8")
    return pfad


def test_mutation_trend_fenster_31_zeilen_zeigt_30_und_sagt_eine_aeltere(mut):
    mut.zeilen(*[mut_zeile(datum="2026-11-%02dT00:00:00Z" % (i + 1) if i < 30 else "2026-12-01T00:00:00Z") for i in range(31)])
    d = mut_lesen(mut)
    z = d["ziele"][0]
    assert (z["im_fenster"], z["aelter"], d["zeilen_gesamt"]) == (30, 1, 31) and mt.FENSTER == 30
    assert z["eintraege"][0]["datum"] == "2026-11-02T00:00:00Z"


def test_mutation_trend_delta_drei_ok_zeilen_und_verschachtelte_ziele(mut):
    mut.zeilen(mut_zeile("a", "2026-12-01T00:00:00Z", quote=0.5), mut_zeile("b", "2026-12-01T12:00:00Z", quote=0.9),
               mut_zeile("a", "2026-12-02T00:00:00Z", quote=0.55), mut_zeile("b", "2026-12-02T12:00:00Z", quote=0.8),
               mut_zeile("a", "2026-12-03T00:00:00Z", quote=0.54))
    ziele = {z["ziel"]: [e["delta_text"] for e in z["eintraege"]] for z in mut_lesen(mut)["ziele"]}
    assert ziele == {"a": ["–", "+5.00 pp", "-1.00 pp"], "b": ["–", "-10.00 pp"]}


def test_mutation_trend_fuenf_status_werte_nicht_ok_ist_strich_nie_null_und_delta_danach_strich(mut):
    z = [mut_zeile("a", "2026-12-0%dT00:00:00Z" % (i + 1), s, quote=0.5 + i / 100)
         for i, s in enumerate(("ok", "kein_bericht", "ok", "unlesbar", "budget_gesperrt", "job_ausgefallen"))]
    mut.zeilen(*z, mut_zeile("b", "2026-12-01T00:00:00Z"))
    d = mut_lesen(mut)
    a = d["ziele"][0]["eintraege"]
    assert [e["status"] for e in a] == ["ok", "kein_bericht", "ok", "unlesbar", "budget_gesperrt", "job_ausgefallen"]
    for e in a:
        if e["status"] != "ok":
            assert e["quote_text"] == "–" and e["delta_text"] == "–"
            assert [e[k] for k in ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler")] == [None] * 5
    assert a[2]["delta_text"] == "–"  # Delta nach einer Nicht-ok-Zeile
    assert d["ziele"][1]["eintraege"][0]["quote_text"] == "50.00 %"


@pytest.mark.parametrize("inhalt", ["", "\n\n  \n"])
def test_mutation_trend_c1_c2_leerer_verlauf_ist_kein_ausfall(mut, inhalt):
    mut.verlauf = inhalt
    d = mut_lesen(mut)
    assert d["zeilen_gesamt"] == 0 and d["ziele"] == [] and d["juengste_zeile"] is None


def test_mutation_trend_c3_beschaedigte_zeile_2_nennt_die_zeilennummer(mut):
    mut.verlauf = json.dumps(mut_zeile()) + "\n{kaputt\n"
    with pytest.raises(OSError, match=r":2:"):
        cq.mutation_trend()


@pytest.mark.parametrize("zeile", [{"datum": "x"}, dict(mut_zeile(), status="neu")])
def test_mutation_trend_c4_falsche_felder_oder_unbekannter_status_ist_exit(mut, zeile, capsys):
    mut.verlauf = json.dumps(zeile) + "\n"
    with pytest.raises(OSError):
        cq.mutation_trend()
    assert cq.main(["mutation_trend"]) == 1 and "FEHLER" in capsys.readouterr().err


def test_mutation_trend_c5b_ungueltiges_datum_in_der_aeltesten_zeile_ausserhalb_des_fensters_ist_ungueltig(mut, capsys, tmp_path):
    """Audit R2: das Datum wird je Verlaufszeile vor dem Zuschnitt aufs Fenster geprüft, nicht nur in den 30 gezeigten."""
    mut.zeilen(mut_zeile(datum="gestern"), *[mut_zeile(datum="2026-11-%02dT00:00:00Z" % (i + 1)) for i in range(30)])
    with pytest.raises(ValueError):
        cq.mutation_trend()
    assert cq.main(["mutation_trend"]) == 0
    h = sammeln_mut(tmp_path, stdout=capsys.readouterr().out)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig"


def test_mutation_trend_c5_datum_kein_iso_text_wird_vom_schema_abgewiesen(mut, capsys, tmp_path):
    mut.zeilen(mut_zeile(datum="gestern"))
    with pytest.raises(ValueError):  # seit Audit R2 schon in der Quelle (jede Zeile), nicht erst im Schema
        cq.mutation_trend()
    assert cq.main(["mutation_trend"]) == 0
    h = sammeln_mut(tmp_path, stdout=capsys.readouterr().out)  # der Sammler weist die Struktur als ungueltig ab
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig" and h["daten"] is None


def sammeln_mut(tmp_path, stdout=None, exit_code=0, stderr=""):
    code = "import sys\n"
    if stdout is not None:
        code += "sys.stdout.buffer.write(%r)\n" % stdout.encode("utf-8")  # ASCII-sicherer Bytes-Literal, unabhaengig von der Konsolen-Codepage
    if stderr:
        code += "sys.stderr.buffer.write(%r)\n" % stderr.encode("utf-8")
    code += "sys.exit(%d)\n" % exit_code
    return ce.sammeln_quelle("mutation_trend", [sys.executable, "-c", code], tmp_path / "aus")


FALL_B = [
    ("b1_leere_liste", dict(artefakte=[], total=0), "exit", "kein Artefakt mutation-trend vorhanden"),
    ("b2_alle_abgelaufen", dict(artefakte=[dict(MUT_ARTEFAKT, expired=True), dict(MUT_ARTEFAKT, expired=True, id=3)]),
     "exit", "alle 2 Artefakte mutation-trend abgelaufen (jüngstes created_at 2026-12-06T11:25:57Z)"),
    ("b3_gh_exit_1", dict(fehler=subprocess.CalledProcessError(1, "gh")), "exit", "gh"),
    ("b4_kein_json", dict(liste_text="kein json"), "ungueltig", None),
    ("b5_zeitgrenze", dict(fehler=subprocess.TimeoutExpired("gh", 30)), "exit", "30"),
    ("b6_unvollstaendig", dict(total=5), "exit", "Liste unvollständig"),
    ("b7_abruf_exit_1", dict(download_fehler=subprocess.CalledProcessError(1, "gh run download")), "exit", "gh run download"),
    ("b8_ohne_verlauf", dict(verlauf=None), "exit", "verlauf.jsonl"),
]


@pytest.mark.parametrize("name,lage,art,text", FALL_B, ids=[f[0] for f in FALL_B])
def test_mutation_trend_b_fehlerfaelle_enden_als_ausfall_mit_grund_ohne_erfundene_zahl(mut, capsys, name, lage, art, text):
    mut.zeilen(mut_zeile())
    for k, v in lage.items():
        setattr(mut, k, v)
    erg = cq.main(["mutation_trend"])
    aus = capsys.readouterr()
    assert aus.out == "" or aus.out.strip().startswith('"')
    if art == "exit":
        assert erg == 1 and text in aus.err, (name, aus.err)
    else:
        assert erg == 0 and aus.out.strip().startswith('"')
    assert mut.schreibend() == []
    for ordner in mut.ordner:
        assert not ordner.exists()


def test_mutation_trend_b_ausfall_haelt_die_letzte_gute_zahl_und_b9_ohne_guten_lauf_keine_daten(mut, tmp_path):
    mut.zeilen(mut_zeile())
    gut = json.dumps(cq.mutation_trend())
    h = sammeln_mut(tmp_path, stdout=gut)
    assert h["zustand"] == "ok" and h["daten"]["zeilen_gesamt"] == 1
    h = sammeln_mut(tmp_path, exit_code=1, stderr="FEHLER: Liste unvollständig")
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "exit" and "Liste unvollständig" in h["fehler"]["text"]
    assert h["daten"]["zeilen_gesamt"] == 1 and h["erzeugt_um"] is not None
    h = sammeln_mut(tmp_path / "neu", exit_code=1, stderr="FEHLER: kein Artefakt mutation-trend vorhanden")
    assert h["zustand"] == "ausgefallen" and h["daten"] is None and h["erzeugt_um"] is None


@pytest.mark.schwer(warum_nicht_leichter="Startet eine echte schlafende gh-Attrappe als Kindprozess, damit die Zeitgrenze von aufruf() wirklich auslöst; eine Attrappe an aufruf prüft diese Grenze nicht.",
                    zustaendig="SYS-COCKPIT-01 #2818")
def test_mutation_trend_b5_echter_haengender_gh_kindprozess_loest_die_zeitgrenze_aus(tmp_path, monkeypatch, capsys):
    attrappe = tmp_path / "gh_haengt.py"
    attrappe.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(attrappe)]))
    monkeypatch.setattr(cq, "MUTATION_GH_SEKUNDEN", 1)  # nur für diesen Test verkürzt (Beweis der Auslösung, kein Wert der Quelle)
    beginn = time.monotonic()
    assert cq.main(["mutation_trend"]) == 1
    assert time.monotonic() - beginn < 30 and "FEHLER" in capsys.readouterr().err


def test_mutation_trend_zeitgrenze_je_gh_aufruf_ist_30_s_und_unter_v2():
    assert cq.MUTATION_GH_SEKUNDEN == 30 and 2 * cq.MUTATION_GH_SEKUNDEN < cq.ZEITGRENZE_S


def test_mutation_trend_main_gibt_gueltiges_json_nach_schema_aus(mut, capsys):
    mut.zeilen(mut_zeile())
    assert cq.main(["mutation_trend"]) == 0
    ce.schema_pruefen("mutation_trend", json.loads(capsys.readouterr().out))


def test_mutation_trend_schema_zusatzpruefung_weist_widerspruechliche_zahlen_ab(mut):
    mut.zeilen(mut_zeile(), mut_zeile(datum="2026-12-02T00:00:00Z"))
    d = mut_lesen(mut)
    kaputt = json.loads(json.dumps(d))
    kaputt["zeilen_gesamt"] = 5
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)
    kaputt = json.loads(json.dumps(d))
    kaputt["juengste_zeile"] = "2020-01-01T00:00:00Z"
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)
    kaputt = json.loads(json.dumps(d))
    kaputt["ziele"][0]["im_fenster"] = 1
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)
    kaputt = json.loads(json.dumps(d))
    kaputt["ziele"][0]["eintraege"][0].update(status="kein_bericht")
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)


def mut_quelltext():
    quelle = (cq.ROOT / "scripts/cockpit_quellen.py").read_text(encoding="utf-8")
    # W8 E: die nachfolgende Langfuse-Quelle hat berechtigt eine Altersschwelle;
    # Mutations-Konstanten und kompletter Mutations-Leser bleiben Prüfbereich.
    import ast
    funktion = next(n for n in ast.parse(quelle).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'mutation_trend')
    teil = '\n'.join(quelle.splitlines()[:funktion.end_lineno])
    teil = teil[teil.index('MUTATION_GH_SEKUNDEN = '):]
    return " ".join(z for z in teil.splitlines() if not z.lstrip().startswith("#"))


def test_mutation_trend_hat_keinen_schreibweg_und_keine_schwelle_im_quelltext():
    code = mut_quelltext()
    for verboten in ('"send"', '"reply"', '"POST"', '"issue"', '"comment"', '"workflow"', '"delete"', ".write_text",
                     ".write_bytes", "open(", "--method", "-X"):
        assert verboten not in code, verboten
    assert not re.search(r"(quote|alter|delta)\w*\s*(<|>|<=|>=)\s*\d", code, re.I)


def test_mutation_trend_importiert_die_unterstrich_funktionen_des_bestands_und_bricht_laut_wenn_eine_fehlt():
    for name in ("verlauf_lesen", "_prozent", "_delta", "tabelle", "FENSTER", "VerlaufFehler"):
        assert hasattr(mt, name), name
    assert mt.FENSTER == 30
    import herzschlag as hz2
    assert hasattr(hz2, "_bin_naht") and hz2.GH_BIN_ENV == "KS_GH_BIN"


# ---------------------------------------------------------------- #3028 W3-E12: mutation_trend(lauf_id=...)
#
# Gefangener Fehler: mit `lauf_id` fragt der Leser die Repo-Artefaktliste (Abbruch "Liste unvollständig" bei mehr als
# 100 Einträgen) statt gezielt die Artefakte des einen Laufs, oder er nimmt ein Artefakt eines anderen Laufs.
# Attrappe nur an `cq.aufruf` (gh); kein echter gh-Aufruf.
class MutLaufWelt(MutWelt):
    """Wie MutWelt, dazu `actions/runs/<Id>/artifacts`; die Repo-Liste meldet 150 bei einem gelieferten Eintrag."""

    def __init__(self, monkeypatch):
        super().__init__(monkeypatch)
        self.total = 150
        self.lauf_artefakte = {}

    def aufruf(self, args, *, timeout=cq.ZEITGRENZE_S):
        if args[1] == "api" and "/actions/runs/" in args[2]:
            self.aufrufe.append((list(args), timeout))
            lauf = args[2].split("/actions/runs/")[1].split("/")[0]
            arts = self.lauf_artefakte.get(lauf, [])
            return json.dumps({"total_count": len(arts), "artifacts": arts})
        return super().aufruf(args, timeout=timeout)


@pytest.fixture
def mutlauf(monkeypatch):
    return MutLaufWelt(monkeypatch)


def test_mutation_trend_mit_lauf_id_ueber_100_artefakte_ohne_abbruch(mutlauf):
    mutlauf.lauf_artefakte["47633136908"] = [dict(MUT_ARTEFAKT)]
    mutlauf.zeilen(mut_zeile())
    d = cq.mutation_trend(lauf_id=47633136908)
    assert d["artefakt"]["lauf"] == 47633136908
    pfade = [a[2] for a, _ in mutlauf.aufrufe if a[1] == "api"]
    assert len(pfade) == 1 and "actions/runs/47633136908/artifacts" in pfade[0] and "name=mutation-trend" in pfade[0]
    assert "actions/artifacts" not in pfade[0]
    lade = [a for a, _ in mutlauf.aufrufe if a[1] == "run"]
    assert lade[0][3] == "47633136908"
    assert mutlauf.schreibend() == []


def test_mutation_trend_ohne_lauf_id_bleibt_liste_unvollstaendig(mutlauf):
    mutlauf.zeilen(mut_zeile())
    with pytest.raises(OSError, match="Liste unvollständig"):
        cq.mutation_trend()


def test_mutation_trend_lauf_ohne_frisches_artefakt_oserror(mutlauf):
    mutlauf.lauf_artefakte["47633136908"] = [dict(MUT_ARTEFAKT, expired=True)]
    mutlauf.lauf_artefakte["99"] = []
    with pytest.raises(OSError, match="kein frisches Artefakt für Lauf 47633136908"):
        cq.mutation_trend(lauf_id=47633136908)
    with pytest.raises(OSError, match="kein frisches Artefakt für Lauf 99"):
        cq.mutation_trend(lauf_id=99)
    # Ein Artefakt eines anderen Laufs wird nie herangezogen.
    mutlauf.lauf_artefakte["7"] = [dict(MUT_ARTEFAKT, workflow_run={"id": 8})]
    with pytest.raises(OSError, match="kein frisches Artefakt für Lauf 7"):
        cq.mutation_trend(lauf_id=7)
    assert not [a for a, _ in mutlauf.aufrufe if a[1] == "run"]


def test_routinen_quelle_nimmt_externe_zeile_in_schema_und_anzahl_auf(monkeypatch, tmp_path):
    import worker_ablage as wa
    import worker_tafel as wt
    # V7 (Nachtrag Luecke 6 U1 #5029): cq.routinen() liest zeitplan_lesen() der Werkstatt-Wurzel; die ist hier Eingabe.
    # E16: vollstaendige Papier-Wurzel im Wegwerf-Ort, echter Zeitplan-Leser bleibt erhalten.
    import shutil
    papier = tmp_path / 'werkstatt'
    shutil.copytree(Path(__file__).resolve().parent / 'fixtures' / 'worker_vorlagen', papier)
    (papier / 'docs/vorhaben').mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv('REPO_ROOT', str(papier))
    monkeypatch.setattr(wt, 'werkstatt_wurzel', lambda: papier)
    monkeypatch.setattr(wa.ablage_zustand, "pfad", lambda name: tmp_path / name)
    with wa._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO runner_workflow_pruefung VALUES (?,?,?,?,?,?)",
                   ("ks-mutation-trend.yml", 20261206, "ok", 47633136908, "ok", "2026-12-07T10:00:00+00:00"))
    plan = {"chats": {"system": {"ticket": None}, "newsfeed": {"ticket": None}}, "toleranz_min": 120,
            "erneuern": "0 8 * * 1,3,5", "routinen": [],
            "externe": [{"name": "mutation-trend", "workflow": "ks-mutation-trend.yml", "cron": "41 1 * * 0",
                         "zone": "UTC", "toleranz_min": 720, "seit": "2026-12-06", "aktiv": True}]}
    daten = wt.lage_daten(plan, None, datetime(2026, 12, 8, 12, tzinfo=wt.ZoneInfo("Europe/Berlin")))

    def run(args):
        assert args[-2:] == ["lage", "--json"]
        return json.dumps(daten)

    monkeypatch.setattr(cq, "aufruf", run)
    ergebnis = cq.routinen()
    ce.schema_pruefen("routinen", ergebnis)
    assert ergebnis["anzahl_routinen"] == 1 and ergebnis["routinen"][0]["art"] == "extern"
    assert ergebnis["gesamt_ampel"] == "gruen"


# ---------------------------------------------------------------------------
# W14 E3: Datenvertrag (ausführlich im Kommentar „W14 E3: Datenvertrag“ in tests/test_cockpit_detail_w14.py).
# Je Handgriff und Protokoll: ticket_titel (Text oder null), kurz_text (null), kurz_aktuell (null).
# ---------------------------------------------------------------------------
@pytest.mark.parametrize('gh_ausfall', [False, True])
def test_halte_liefert_titel_und_kurzfelder(monkeypatch, gh_ausfall):
    """Beispiel 7: jeder Handgriff und jedes Protokoll trägt Titel und die zwei Kurzzeilen-Felder.

    Nächster: test_offen_nach_ticketzustand (gleiches gefälschtes gh, prüft nur Zustand und Auswahl);
    nur neu: `title` fehlt im gh-Aufruf, ein Feld fehlt bei Handgriff oder Protokoll, ein Titel geht an das
    falsche Ticket, ein fehlender Titel lässt Zeilen verschwinden, die Gruppen entstehen vor den Titeln.
    Grenze: gefälschtes gh, das wie gh nur die verlangten Felder liefert; nicht die echte Antwort von gh.
    """
    hand = [f'- #{nr} · Handgriff: H{i} · Befehl: `x` · Warum nur Hans: Konto · {i} Tage alt · [Link](https://example.test/{i})'
            for i, nr in enumerate((11, 12, 13, 11))]
    prot = [f'- #{nr} · Halt h4 · Stellung aus · 1 Tage alt · Frage: Q · Wahl: W · Rückholweg: R · [Link](https://example.test/p{nr})'
            for nr in (11, 13)]
    text = f'Offen in der Abhak-Ansicht: {len(hand) + len(prot)}\n' + '\n'.join(hand + prot)
    tickets = [{'number': 11, 'state': 'OPEN', 'title': 'Titel elf'},
               {'number': 12, 'state': 'CLOSED', 'title': 'Titel zwölf'}]  # 13 fehlt in der Antwort
    gh_aufrufe = []

    def aufruf(args):
        if args[0] != 'gh':
            return text
        gh_aufrufe.append(args)
        if gh_ausfall:
            raise subprocess.SubprocessError('gh nicht erreichbar')
        felder = args[args.index('--json') + 1].split(',')
        return json.dumps([{f: t[f] for f in felder} for t in tickets])

    monkeypatch.setattr(cq, 'aufruf', aufruf)
    d = cq.halte()
    assert len(gh_aufrufe) == 1, 'kein zusätzlicher Abruf für die Titel'
    assert 'title' in gh_aufrufe[0][gh_aufrufe[0].index('--json') + 1].split(','), 'gh wird nicht nach title gefragt'
    assert (len(d['handgriffe']), len(d['protokolle'])) == (4, 2), 'Zeilen gingen verloren'
    soll = {} if gh_ausfall else {11: 'Titel elf', 12: 'Titel zwölf'}
    for name, zeilen in (('handgriffe', d['handgriffe']), ('protokolle', d['protokolle']),
                         ('sicht.handgriffe.kurz', d['sicht']['handgriffe']['kurz'])):
        assert zeilen, name
        for r in zeilen:
            for feld in ('ticket_titel', 'kurz_text', 'kurz_aktuell'):
                assert feld in r, f'{name}: Feld {feld} fehlt bei #{r["nr"]}'
            assert r['ticket_titel'] == soll.get(r['nr']), f'{name}: Titel von #{r["nr"]}'
            assert r['kurz_text'] is None and r['kurz_aktuell'] is None, f'{name}: #{r["nr"]}'
    for name in ('handgriffe', 'protokolle'):
        for g in d['gruppen'][name]:
            assert g['titel'] == soll.get(g['nr']), f'Gruppe {name} #{g["nr"]}: Titel nicht übernommen'


def test_halte_parse_kurzfelder_vorbelegt():
    # W15 E2 (Testliste 13): halte_parse() allein liefert beide Felder mit null.
    d = cq.halte_parse("Offen in der Abhak-Ansicht: 2\n"
        "- #7 · Handgriff: Start · Befehl: `x` · Warum nur Hans: Konto · Alter unbekannt · [Link](https://example.test/1)\n"
        "- #8 · Halt h4 · Stellung aus · 1 Tage alt · Frage: F · Wahl: W · Rückholweg: R · [Link](https://example.test/2)")
    for key in ('handgriffe', 'protokolle'):
        assert len(d[key]) == 1
        assert 'kurz_text' in d[key][0] and 'kurz_aktuell' in d[key][0]
        assert d[key][0]['kurz_text'] is None and d[key][0]['kurz_aktuell'] is None
    ce.schema_pruefen('halte', dict(d, grundstellung={}))


# ---------------------------------------------------------------------------
# RV-6-W3 E1: Zeile „Mini-Job“ in der System-Kachel. Abfrage und Health sind
# Attrappen; die erwartete Listener-Zahl m = 22 stammt aus der echten
# config/rechner.json. Faengt Regel/Schwelle/Zaehlung/Verdrahtung, nicht den
# echten Mini oder Rechte.
# ---------------------------------------------------------------------------
MINI_JOB_QUERY_TEXT = (
    r'windows_mini_process_start_time_seconds_timestamp'
    r'{job="windows_mini",process=~"Runner\\.(Worker|Listener)"}'
)


def _mini_reihe(prozess, alter_s, pid):
    jetzt = datetime.fromisoformat(ZEIT).timestamp()
    return {"metric": {"process": prozess, "process_id": str(pid)},
            "value": [0, str(jetzt - alter_s)]}


def _mini_worker(alter_s, pid):
    return _mini_reihe("Runner.Worker", alter_s, pid)


def _mini_listener(anzahl, alter_s=86400):
    return [_mini_reihe("Runner.Listener", alter_s, 1000 + i) for i in range(anzahl)]


def _mini_prom(monkeypatch, reihen):
    gesehen = []

    def prom(query, zeit):
        gesehen.append((query, zeit))
        assert query == MINI_JOB_QUERY_TEXT, query
        assert zeit == ZEIT, zeit
        return reihen

    monkeypatch.setattr(cq, "prom_query", prom)
    return gesehen


@pytest.mark.parametrize("worker,listener_anzahl,listener_alter_s,lage,info", [
    pytest.param([(121 * 60, 4242)], 22, 86400, "unten",
                 "Verdacht: Worker läuft seit 121 min (PID 4242); 22 von 22 Listenern sichtbar",
                 id="A"),
    pytest.param([(85 * 60, 4242)], 22, 86400, "oben",
                 "ok, 22 von 22; ältester Worker 85 min", id="B"),
    pytest.param([(9 * 60, 4242)], 22, 86400, "oben",
                 "ok, 22 von 22; ältester Worker 9 min", id="C"),
    pytest.param([(121 * 60, 4343)], 22, 86400, "unten",
                 "Verdacht: Worker läuft seit 121 min (PID 4343); 22 von 22 Listenern sichtbar",
                 id="D"),
    pytest.param([(121 * 60, 4444)], 22, 300, "unten",
                 "Verdacht: Worker läuft seit 121 min (PID 4444); 22 von 22 Listenern sichtbar",
                 id="E_listener_neu"),
    pytest.param([(121 * 60, 4545)], 0, 86400, "unten",
                 "Verdacht: Worker läuft seit 121 min (PID 4545); 0 von 22 Listenern sichtbar",
                 id="alter_worker_0_listener"),
    pytest.param([(121 * 60, 4646)], 21, 86400, "unten",
                 "Verdacht: Worker läuft seit 121 min (PID 4646); 21 von 22 Listenern sichtbar",
                 id="alter_worker_21_listener"),
])
def test_mini_job_verdacht_ab_100_min(monkeypatch, worker, listener_anzahl,
                                      listener_alter_s, lage, info):
    # Naechster vorhandener Test fuer die System-Kachel: test_system_und_leistung_fehlende_reihe_kein_nullwert
    # (dort nur leere Mini-Reihe aus der Attrappe, kein Worker/Listener-Fall).
    # Neu: Schwelle fuer Worker statt Listener, Verdacht vor Zaehlungspruefung.
    reihen = ([_mini_worker(alter, pid) for alter, pid in worker]
              + _mini_listener(listener_anzahl, listener_alter_s))
    _mini_prom(monkeypatch, reihen)
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": lage, "info": info}


def test_mini_job_genau_100_min_kein_verdacht(monkeypatch):
    # Naechster: test_mini_job_verdacht_ab_100_min; dort nur 121/85/9 min, keine Grenze.
    # Neu: >= statt > und falsches Runden (6001 s muss 100 min zeigen).
    _mini_prom(monkeypatch, [_mini_worker(6000, 5151), *_mini_listener(22)])
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "oben",
                                       "info": "ok, 22 von 22; ältester Worker 100 min"}
    _mini_prom(monkeypatch, [_mini_worker(6001, 5151), *_mini_listener(22)])
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "unten",
                                       "info": "Verdacht: Worker läuft seit 100 min (PID 5151); 22 von 22 Listenern sichtbar"}


def test_mini_job_mehrere_worker_aeltester_zaehlt(monkeypatch):
    # Naechster: test_mini_job_verdacht_ab_100_min; dort je Lage nur ein Worker.
    # Neu: erste oder letzte Reihe statt die aelteste.
    _mini_prom(monkeypatch, [_mini_worker(10 * 60, 7001), _mini_worker(200 * 60, 7002),
                             _mini_worker(130 * 60, 7003), *_mini_listener(22)])
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "unten",
                                       "info": "Verdacht: Worker läuft seit 200 min (PID 7002); 22 von 22 Listenern sichtbar"}
    _mini_prom(monkeypatch, [_mini_worker(10 * 60, 7001), _mini_worker(85 * 60, 7002),
                             *_mini_listener(22)])
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "oben",
                                       "info": "ok, 22 von 22; ältester Worker 85 min"}


def test_mini_job_ohne_eintrag_unbekannt_ohne_abruf(monkeypatch):
    # RV-5a E2 notwendigkeit: muss. Naechster: test_mini_job_ohne_reihe_nicht_messbar;
    # neu: fehlender Rechner-Eintrag, kein Netzaufruf und Lesefehler weiter laut.
    import runner_namen
    monkeypatch.setattr(runner_namen, 'lade_rechner', lambda: {'mein-rechner': {}})
    monkeypatch.setattr(cq, 'prom_query', lambda *a: pytest.fail('Abruf ohne Mini-Eintrag'))
    assert cq.mini_job_zeile(ZEIT) == {'name': 'Mini-Job', 'lage': 'unbekannt',
                                    'info': 'kein Eintrag in config/rechner.json'}

    def defekt():
        raise ValueError('Rechner-Daten nicht lesbar')

    monkeypatch.setattr(runner_namen, 'lade_rechner', defekt)
    with pytest.raises(ValueError, match='Rechner-Daten nicht lesbar'):
        cq.mini_job_zeile(ZEIT)


def test_mini_job_ohne_reihe_nicht_messbar(monkeypatch):
    # Naechster: test_system_und_leistung_fehlende_reihe_kein_nullwert; dort nur fehlende
    # Messreihe fuer Einzelwerte, nicht die Mini-Job-Zeile.
    # Neu: leere Antwort wird „ok“ oder „unvollstaendig, 0 von 22“.
    _mini_prom(monkeypatch, [])
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "unbekannt",
                                       "info": "nicht messbar"}
    _mini_prom(monkeypatch, [_mini_worker(9 * 60, 6101)])
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "unbekannt",
                                       "info": "nicht messbar"}


def test_mini_job_ok_nur_bei_passender_zahl(monkeypatch):
    # Naechster: test_mini_job_ohne_reihe_nicht_messbar; dort keine Listener.
    # Neu: ein sichtbarer Listener reicht fuer „ok“; Runner-Namen in config fehlen.
    _mini_prom(monkeypatch, _mini_listener(22))
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "oben",
                                       "info": "ok, 22 von 22; kein Worker"}
    _mini_prom(monkeypatch, _mini_listener(21))
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "unbekannt",
                                       "info": "unvollständig, 21 von 22 sichtbar"}


def test_mini_job_zu_viele_listener_liste_passt_nicht(monkeypatch):
    # Naechster: test_mini_job_ok_nur_bei_passender_zahl; dort 21 und 22 Listener.
    # Neu: n > m gilt faelschlich als „ok“.
    _mini_prom(monkeypatch, _mini_listener(23))
    assert cq.mini_job_zeile(ZEIT) == {"name": "Mini-Job", "lage": "unbekannt",
                                       "info": "Runner-Liste passt nicht, 23 von 22 sichtbar"}


def test_mini_job_prometheus_weg_kein_ok(monkeypatch, prometheus):
    # Naechster: test_prometheus_tot_nur_eigene_quelle_letzte_gute_zahl; dort Quellprozess,
    # nicht die Mini-Job-Zeile allein.
    # Neu: ein Fang macht aus dem Ausfall „nicht messbar“ oder laesst die Quelle gruen.
    original = cq.http_get

    def weg(url, **kwargs):
        raise URLError("Attrappe: Prometheus weg")

    monkeypatch.setattr(cq, "http_get", weg)
    with pytest.raises(URLError):
        cq.mini_job_zeile(ZEIT)

    def nur_mini_weg(url, **kwargs):
        if "/api/v1/query?" in url:
            p = parse_qs(urlparse(url).query)
            if p.get("query") == [MINI_JOB_QUERY_TEXT]:
                raise URLError("Attrappe: Mini-Abfrage weg")
        return original(url, **kwargs)

    monkeypatch.setattr(cq, "http_get", nur_mini_weg)
    with pytest.raises(URLError):
        cq.system(zeit=ZEIT)


def test_system_zeigt_mini_job_vor_health(monkeypatch, prometheus):
    # Naechster: test_system_und_leistung_fehlende_reihe_kein_nullwert; dort nur leere
    # Mini-Reihe und keine Reihenfolge-/Abfrage-Pruefung.
    # Neu: Funktion nicht verdrahtet, falsche Stelle in dienste() oder falsche Abfrage.
    original = cq.http_get
    reihen = _mini_listener(22)

    def mit_mini(url, **kwargs):
        if "/api/v1/query?" in url:
            p = parse_qs(urlparse(url).query)
            if p.get("query") == [MINI_JOB_QUERY_TEXT]:
                assert p.get("time") == [ZEIT], p
                return 200, json.dumps({"status": "success", "data": {
                    "resultType": "vector", "result": reihen}}).encode()
        return original(url, **kwargs)

    monkeypatch.setattr(cq, "http_get", mit_mini)
    s = cq.system(zeit=ZEIT)
    ce.schema_pruefen("system", s)
    assert [d["name"] for d in s["dienste"]] == ["Mini-Job", "Prometheus", "Grafana", "Langfuse"]
    assert s["dienste"][0] == {"name": "Mini-Job", "lage": "oben",
                               "info": "ok, 22 von 22; kein Worker"}
    l = cq.leistung(zeit=ZEIT)
    assert all(z["dienst"] != "Mini-Job" for z in l["ziele"])


# W14 E7: faelle_gleich (Bauplan W14 E7, Vergleichsregel Routine, Text, Zeit auf die Minute in Europe/Berlin).
# W14 E7: faelle_gleich (Bauplan W14 E7, Vergleichsregel Routine, Text, Zeit auf die Minute in der Zeitzone des Plans).
def _e7_fall(routine, text, seit_utc):
    return {'routine': routine, 'text': text, 'seit': seit_utc}


def _e7_zeile(routine, text, ortszeit):
    """handlungsbedarf-Zeile wie worker_tafel: „<routine> · <k: v · …> · seit <JJJJ-MM-TT hh:mm>“ (Europe/Berlin)."""
    fest = ' · '.join(f'{k}: {v}' for k, v in text.items())
    return {'art': 'fall', 'text': f'{routine} · {fest} · seit {ortszeit}'}


def _e7_listen():
    """Sommer- und Winterzeit, Tageswechsel, „ · seit “ im Text, ein doppelter Fall; Listen verschieden sortiert."""
    roh = [  # routine, text, seit (UTC), Ortszeit Berlin
        ('deadcode', {'nr': 0, 'detail': 'a.py::f'}, '2026-11-18T23:00:00+00:00', '2026-11-19 00:00'),
        ('pakete', {'paket': 'x', 'hinweis': 'offen · seit gestern unverändert'}, '2026-07-01T22:30:00+00:00',
         '2026-07-02 00:30'),
        ('wackler', {'kennung': 't::a'}, '2026-12-01T08:15:00+00:00', '2026-12-01 09:15'),
        ('wackler', {'kennung': 't::a'}, '2026-12-01T08:15:00+00:00', '2026-12-01 09:15'),
    ]
    faelle = [_e7_fall(r, t, s) for r, t, s, _ in roh]
    zeilen = [_e7_zeile(r, t, o) for r, t, _, o in reversed(roh)]
    fremd = {'art': 'eingeschraenkt', 'text': 'vorschlaege · EINGESCHRÄNKT · ohne Fall-Form'}
    return [fremd, *zeilen], faelle


def _e7_routinen(e21, handlung, faelle):
    e21[0].update(handlung=handlung, faelle=faelle, verspaetet_offen=[], verspaetet_offen_termine=[])
    return cq.routinen()


def test_faelle_gleich_true_bei_gleichen_listen(e21):
    """Beispiel 10: gleiche Listen in anderer Reihenfolge melden true; die Seite bekommt die Gruppen je Routine.

    Nächster: test_routinen_ablage_json_nicht_textzerlegung (Form der Fälle, kein Vergleich);
    nur neu: Feld fehlt oder ist nie true, Vergleich hängt an der Reihenfolge, eine Meldung ohne Fall zählt mit,
    daten.gruppen.faelle fehlt oder verliert einen Fall.
    """
    handlung, faelle = _e7_listen()
    d = _e7_routinen(e21, handlung, faelle)
    assert d.get('faelle_gleich') is True, d.get('faelle_gleich', 'Feld fehlt')
    ce.schema_pruefen('routinen', d)
    gruppen = {g['nr']: (g['titel'], g['anzahl'], g['pos'], g['eintraege']) for g in d['gruppen']['faelle']}
    assert gruppen == {'deadcode': ('deadcode', 1, 0, [0]), 'pakete': ('pakete', 1, 1, [1]),
                       'wackler': ('wackler', 2, 2, [2, 3])}
    assert len(d['gruppen']['faelle']) == 3


def test_faelle_gleich_false_nach_aktualisierung_mit_abweichung(e21):
    """Beispiel 10: die nächste Aktualisierung mit abweichenden Listen meldet false, nie das alte true.

    Nächster: test_faelle_gleich_true_bei_gleichen_listen (Gegenfall);
    nur neu: Ergebnis wird gemerkt oder ist fest true; fehlender, zusätzlicher oder geänderter Fall, anderer
    Zählstand (Mengen- statt Mehrfachmengen-Vergleich) bleibt unbemerkt.
    """
    handlung, faelle = _e7_listen()
    assert _e7_routinen(e21, handlung, faelle).get('faelle_gleich') is True
    fremd, *zeilen = handlung
    zusatz = _e7_zeile('neuerungen', {'w': 1}, '2026-12-02 10:00')
    varianten = {
        'Fall fehlt in faelle': (handlung, faelle[:-2]),
        'Fall fehlt in handlungsbedarf': ([fremd, *zeilen[:-1]], faelle),
        'Fall zusätzlich': ([*handlung, zusatz], faelle),
        'anderer Text': (handlung, [dict(faelle[0], text={'nr': 1, 'detail': 'a.py::f'}), *faelle[1:]]),
        'andere Routine': (handlung, [dict(faelle[0], routine='pakete'), *faelle[1:]]),
        'eine Minute später': (handlung, [dict(faelle[0], seit='2026-11-18T23:01:00+00:00'), *faelle[1:]]),
        # gleiche Menge, anderer Zählstand: A A B gegen A B B
        'Zählstand': (handlung, [faelle[0], faelle[0], faelle[1], faelle[2]]),
    }
    for fall, (h, f) in varianten.items():
        assert _e7_routinen(e21, h, f).get('faelle_gleich') is False, fall


def test_faelle_gleich_null_wenn_nicht_zerlegbar(e21):
    """Beispiel 10: ein art=fall-Eintrag ohne Routine- oder Zeit-Teil macht die Prüfung unmöglich (null, nicht false).

    Nächster: test_faelle_gleich_false_nach_aktualisierung_mit_abweichung;
    nur neu: unzerlegbare Zeile gilt als gleich oder wird still übersprungen, Sammler bricht daran ab.
    """
    handlung, faelle = _e7_listen()
    kaputt = ['deadcode · 3 offene Fälle · Liste: worker_tafel.py lage',  # echte Kurzform, ohne „ · seit “
              'nur ein Satz ohne Trennzeichen', 'deadcode ohne Trenner · seit 2026-11-19 00:00']
    for text in kaputt:
        for h in ([*handlung, {'art': 'fall', 'text': text}],  # zusätzlich zu sonst gleichen Listen
                  [{'art': 'fall', 'text': text}]):  # auch bei sonst abweichenden Listen
            d = _e7_routinen(e21, h, faelle)
            assert 'faelle_gleich' in d and d['faelle_gleich'] is None, (text, d.get('faelle_gleich', 'Feld fehlt'))
            ce.schema_pruefen('routinen', d)


def test_faelle_gleich_nutzt_zeitzone_des_plans(e21):
    """Beispiel 10: die Minute der Meldung steht in der Zeitzone des Zeitplans, nicht fest in Europe/Berlin.

    Nächster: test_faelle_gleich_true_bei_gleichen_listen (Plan mit Berlin);
    nur neu: Berlin fest verdrahtet, bei anderer Zone „weichen ab“; oder beide Zonen werden angenommen.
    Grenze: eine Winterzeit-Minute je Zone.
    """
    import worker_tafel
    plan = worker_tafel.zeitplan_lesen()  # e21: dasselbe Objekt, das routinen() liest
    fall = _e7_fall('wackler', {'kennung': 't::a'}, '2026-12-01T08:15:00+00:00')
    ist = {}
    for zone, minute in (('Europe/Berlin', '09:15'), ('UTC', '08:15'), ('America/New_York', '03:15')):
        plan['zeitzone'] = zone
        zeile = _e7_zeile('wackler', {'kennung': 't::a'}, f'2026-12-01 {minute}')
        ist[zone] = _e7_routinen(e21, [zeile], [fall]).get('faelle_gleich')
    assert ist == dict.fromkeys(ist, True), f'faelle_gleich je Zone des Plans: {ist}'
    # Gegenfall: Plan in New York (zuletzt gesetzt), Meldung mit Berliner Minute ist nicht gleich.
    zeile = _e7_zeile('wackler', {'kennung': 't::a'}, '2026-12-01 09:15')
    assert _e7_routinen(e21, [zeile], [fall]).get('faelle_gleich') is False


def test_ro_meld_normalisierung_gleicht_text_und_zeit(e21):
    """Beispiel 10: Zeit nach Europe/Berlin, auf die Minute gekürzt; Text zwischen erstem „ · “ und letztem „ · seit “.

    Nächster: test_faelle_gleich_true_bei_gleichen_listen (volle Minuten);
    nur neu: Sekunden gerundet statt gekürzt, Versatz der Quelle nicht umgerechnet, UTC als Ortszeit verglichen,
    fester Versatz statt Sommerzeit, Text an der falschen Stelle getrennt.
    """
    text = {'a': 'x · y', 'b': 'z · seit je'}
    for seit, ort in [('2026-07-01T22:30:59.999999+00:00', '2026-07-02 00:30'),
                      ('2026-12-31T23:59:30Z', '2027-01-01 00:59'),
                      ('2026-12-01T10:15:45+02:00', '2026-12-01 09:15')]:
        h = [_e7_zeile('wackler', text, ort)]
        assert _e7_routinen(e21, h, [_e7_fall('wackler', text, seit)]).get('faelle_gleich') is True, seit
    falsch = [_e7_zeile('wackler', text, '2026-07-01 22:30')]  # UTC-Wanduhr als Ortszeit
    d = _e7_routinen(e21, falsch, [_e7_fall('wackler', text, '2026-07-01T22:30:00+00:00')])
    assert d.get('faelle_gleich') is False


# ---------------------------------------------------------------- W14 E8: flache Verlaufsliste und feste Lauf-Kennung
# Vertrag „W14 E8: Tests und System“ in tests/test_cockpit_detail_w14.py.

def test_mutation_trend_liefert_flache_verlaufsliste_mit_gruppen(mut):
    """W14 E8 (E3b): der Sammler liefert `verlauf` flach und `gruppen.verlauf` fertig; beides im Schema optional.

    Nächster: test_mutation_trend_fenster_31_zeilen_zeigt_30_und_sagt_eine_aeltere (nur `ziele`);
    nur neu: flache Liste oder Gruppen fehlen, nehmen Zeilen außerhalb des Fensters mit, verlieren `ziel`, zählen oder
    zeigen auf falsche Plätze (auch bei | # im Namen), oder das Schema lehnt alte Hüllen ab.
    Grenze: Attrappe für gh; die Vorlage prüfen die Seiten-Tests.
    """
    mut.zeilen(*mut_zeilen_gemischt(), mut_zeile("c|d#e", "2026-11-20T00:00:00Z", "unlesbar", dauer=None))
    d = mut_lesen(mut)
    flach = [dict(e, ziel=z["ziel"]) for z in d["ziele"] for e in z["eintraege"]]
    assert d.get("verlauf") == flach, "flache Verlaufsliste fehlt oder weicht von den Zielen ab"
    assert len(flach) == 34 and d["zeilen_gesamt"] == 37, "Testaufbau: 3 Zeilen liegen außerhalb des Fensters"
    soll, pos = [], 0
    for z in d["ziele"]:
        n = len(z["eintraege"])
        soll.append({"nr": z["ziel"], "titel": z["ziel"], "anzahl": n, "pos": pos, "eintraege": list(range(pos, pos + n))})
        pos += n
    assert d.get("gruppen", {}).get("verlauf") == soll
    ohne = {k: v for k, v in d.items() if k not in ("verlauf", "gruppen")}
    ce.schema_pruefen("mutation_trend", ohne)  # alte Hülle bleibt gültig
    for falsch in (dict(d, verlauf=[{k: v for k, v in flach[0].items() if k != "ziel"}]),
                   dict(d, gruppen={"verlauf": [dict(soll[0], anzahl="zwei")]})):
        with pytest.raises(ValueError):
            ce.schema_pruefen("mutation_trend", falsch)
    mut.verlauf, mut.ordner = "", []
    leer = mut_lesen(mut)
    assert leer["verlauf"] == [] and leer["gruppen"]["verlauf"] == []


def test_graph_liefert_feste_lauf_kennung(tmp_path, monkeypatch):
    """W14 E8 Punkt 1.2: je Lauf `lauf_id` = `run_id` der Quittung, ersatzweise ihr Dateiname ohne Endung.

    Nächster: test_graph_alle_lebenden_laeufe_und_nur_juengster_checkpoint (ohne Kennung);
    nur neu: Kennung fehlt, ist der Dateiname trotz `run_id`, bleibt bei fehlendem/leerem `run_id` leer, ist bei zwei
    Läufen derselben Welle gleich oder wandert, wenn der ältere Lauf endet.
    Grenze: Prozessprüfung ersetzt; keine echten Prozesse.
    """
    import prozess_kennung as pk
    main, trees = tmp_path / "Main", tmp_path / "trees"
    frueher, spaeter = "2026-11-29T10:00:00+00:00", "2026-11-29T11:00:00+00:00"
    quittung(main, "datei-alt", run_id="lauf-alt", started_at=frueher, pid=1)
    quittung(main, "datei-neu", run_id="lauf-neu", started_at=spaeter, pid=2)
    for n, wert in (("ohne-feld", ...), ("run-null", None), ("run-leer", "")):
        quittung(main, n, welle_id="w-" + n, run_id=wert if wert is not ... else "weg")
        if wert is ...:
            pfad = main / "_runtime/graph_laeufe" / (n + ".json")
            q = json.loads(pfad.read_text(encoding="utf-8"))
            del q["run_id"]
            pfad.write_text(json.dumps(q), encoding="utf-8")
    lebt = {1, 2}
    monkeypatch.setattr(pk, "_marker_target_status", lambda pid, start, **kw: "confirmed_same" if pid in lebt else "dead")

    def kennungen():
        d = cq.graph(hauptordner=main, arbeitsordner=trees)
        ce.schema_pruefen("graph", d)
        return [(r["welle"], r.get("lauf_id")) for r in d["laeufe"]]

    soll = [("ticket-7", "lauf-alt"), ("ticket-7", "lauf-neu"), ("w-ohne-feld", "ohne-feld"),
            ("w-run-leer", "run-leer"), ("w-run-null", "run-null")]
    assert sorted(kennungen(), key=str) == sorted(soll, key=str)
    lebt.discard(1)  # der ältere Lauf endet und fällt aus der Liste
    assert sorted(kennungen(), key=str) == sorted(soll[1:], key=str)


# W14 E11 (Vertrag: Kommentar "W14 E11: Fensterarten" in tests/test_cockpit_detail_w14.py).
E11_MD_TEXTE = [
    ('## Ausgangslage mit **Fett** und `code ## **bleibt**`\n\nAbsatz a|b p#q x*y c\\d Ende.\n\n'
     '- erster Punkt\n- zweiter *Punkt*\n\n1. Nummer\n2. Noch eine\n\n> Zitat mit **Gewicht**\n\n'
     '```\n## kein Titel **kein Fett**\n```\n\n| Kopf | Spalte |\n|---|---|\n| Zelle | Inhalt |'),
    ('[Beschriftung](https://example.test/pfad) ![Bildname](https://example.test/bild.png)\n\n'
     '<script>unerlaubt</script>\n\n<img src=x onerror="boese">\n\n[klick](javascript:alert)\n\n'
     'Text <b>roh</b> dahinter'),
    # E11b: `##`/`**` mitten im Satz bleiben jetzt; hier nur noch Marken am Zeilen- oder Wortanfang.
    'Ein **offenes Fett ohne Ende\n\nMitten **im Satz',
    '```\noffener Zaun ohne Ende\n## bleibt drin',
    '- Liste\n  - verschachtelt\n    > tief zitiert\n\n###### Sechste Ebene\n\nZeile eins\nZeile zwei  \nZeile drei',
    'Titel darunter\n===\n\n---\n\n__unterstrichen fett__ und ***beides***',
]
E11_ARTEN = {'titel', 'absatz', 'punkt', 'nummer', 'zitat', 'code', 'tabellenzeile'}


def test_e11_markdown_bloecke_ohne_verlust(tmp_path, monkeypatch):
    """Beispiel 14: „kein rohes `##` oder `**`“, und kein Wort geht beim Gliedern verloren.

    Nächster: test_tickets_graphql_276_liefert_drei_juengste_ohne_nachlese (nur Kürzung);
    nur neu: der Sammler verliert oder vertauscht Wörter, lässt Markdown-Reste stehen, kennzeichnet falsch
    gekürzt, gliedert die falschen Tickets oder verändert den Originaltext. Grenze: Fixture-Texte.
    """
    lang_1500, lang_1501 = ('wort ' * 400)[:1500], ('wort ' * 400)[:1501]
    lang_500, lang_501 = ('satz ' * 200)[:500], ('satz ' * 200)[:501]

    def anmerkung(n, text):
        return dict(kommentar(n), body=text)

    def ticket_zeile(nr, stunde, body, kommentare):
        return dict(ticket(nr, kommentare), body=body, updatedAt=f'2026-11-29T{stunde:02}:00:00Z')

    liste = [
        ticket_zeile(1, 20, E11_MD_TEXTE[0], [anmerkung(1, E11_MD_TEXTE[1]), anmerkung(2, E11_MD_TEXTE[2]),
                                       anmerkung(3, E11_MD_TEXTE[3])]),
        ticket_zeile(2, 19, E11_MD_TEXTE[4], [anmerkung(4, lang_500), anmerkung(5, lang_501), anmerkung(6, E11_MD_TEXTE[5])]),
        ticket_zeile(3, 18, lang_1500, []),
        ticket_zeile(4, 17, lang_1501, []),
        ticket_zeile(5, 16, None, []),
        ticket_zeile(6, 16, E11_MD_TEXTE[5], []),  # gleich alt wie das fünftjüngste: auch gegliedert
        ticket_zeile(7, 3, '## alt **fett**', [anmerkung(7, '## alt')]),
    ]
    monkeypatch.setattr(cq, 'aufruf', lambda args, **kw: json.dumps(graphql_seiten(liste)))
    monkeypatch.setattr(ce, 'ausgabeort', lambda: tmp_path)
    d = cq.tickets()
    ce.schema_pruefen('tickets', d)
    je = {t['nr']: t for t in d['zuletzt']}
    assert sorted(je) == list(range(1, 8))

    def worte(text):
        return re.findall(r'[A-Za-zÄÖÜäöüß]+', text)

    maengel = []
    for eingabe in liste[:6]:
        t = je[eingabe['number']]
        paare = [(f'Ticket {t["nr"]}', t, eingabe['body'] or '', 1500)]
        roh = {k['id']: k['body'] for k in eingabe['comments']}
        paare += [(f'Ticket {t["nr"]} {k["id"]}', k, roh[k['id']], 500) for k in t['kommentare']]
        assert len(t['kommentare']) == len(roh)
        for name, eintrag, voll, grenze in paare:
            assert eintrag['text'] == voll[:grenze], f'{name}: text verändert'
            bloecke = eintrag.get('text_bloecke')
            assert isinstance(bloecke, list), f'{name}: text_bloecke fehlt'
            assert eintrag.get('text_gekuerzt') is (len(voll) > grenze), f'{name}: text_gekuerzt'
            for block in bloecke:
                # E11b: genau das Zusatzfeld `nummer` (Listenpunkt) ist neu erlaubt.
                assert set(block) - {'nummer'} == {'art', 'teile'} and block['art'] in E11_ARTEN, f'{name}: {block}'
                for teil in block['teile']:
                    assert set(teil) == {'art', 'text'} and teil['art'] in {'text', 'fett', 'code'}, f'{name}: {teil}'
                    assert isinstance(teil['text'], str)
            ist = worte('\n'.join(''.join(x['text'] for x in b['teile']) for b in bloecke))
            if ist != worte(eintrag['text']):
                soll = worte(eintrag['text'])
                stelle = next((i for i, (a, b) in enumerate(zip(ist, soll)) if a != b), min(len(ist), len(soll)))
                maengel.append(f'{name}: Wörter ab {stelle}: {ist[stelle:stelle + 5]} statt {soll[stelle:stelle + 5]}')
            frei = '\n'.join(''.join(x['text'] for x in b['teile'] if x['art'] != 'code')
                             for b in bloecke if b['art'] != 'code')
            maengel += [f'{name}: {z} außerhalb code' for z in ('##', '**') if z in frei]
    assert not maengel, '\n'.join(maengel)

    def inhalt(nr, art, teil_art=None):
        return [''.join(x['text'] for x in b['teile'] if teil_art in (None, x['art']))
                for b in je[nr]['text_bloecke'] if b['art'] == art]

    for art, wort in (('titel', 'Ausgangslage'), ('absatz', 'a|b p#q x*y c\\d'), ('punkt', 'erster Punkt'),
                      ('nummer', 'Noch eine'), ('zitat', 'Zitat mit Gewicht'),
                      ('code', '## kein Titel **kein Fett**'), ('tabellenzeile', 'Zelle')):
        assert any(wort in x for x in inhalt(1, art)), (art, wort, je[1]['text_bloecke'])
    alle = [x for b in je[1]['text_bloecke'] for x in b['teile']]
    assert any(x['art'] == 'fett' and x['text'] == 'Fett' for x in alle)
    assert any(x['art'] == 'code' and x['text'] == 'code ## **bleibt**' for x in alle)
    fremd = '\n'.join(''.join(x['text'] for x in b['teile'])
                      for k in je[1]['kommentare'] for b in k['text_bloecke'])
    for wort in ('Beschriftung (https://example.test/pfad)', 'Bildname (https://example.test/bild.png)',
                 '<script>unerlaubt</script>', '<img src=x onerror="boese">', '<b>roh</b>'):
        assert wort in fremd, (wort, fremd)
    assert not je[5]['text_bloecke'] and je[5]['text'] == ''
    assert not je[7].get('text_bloecke') and not any(k.get('text_bloecke') for k in je[7]['kommentare']), (
        'Blöcke auch für Tickets ohne Fenster')


def test_e11d_tabelle_mit_leeren_zellen(tmp_path, monkeypatch):
    """Beispiel 14: „dann ist es gegliedert“: keine Tabellenzelle rutscht unter eine fremde Überschrift (E11d).

    Nächster: test_e11_markdown_bloecke_ohne_verlust (nur volle Zellen);
    nur neu: leere führende Zellen verlieren ihren Trenner. Grenze: Fixture-Tabelle.
    """
    zeilen = [['Kopf A', 'Kopf B', 'Kopf C', 'Kopf D'], ['', 'b1', 'c1', 'd1'], ['', '', '', 'd2'],
              ['', '', 'c3', 'd3'], ['a4', '', '', 'd4'], ['a5', 'b5', 'c5', '']]
    tabelle = ['| ' + ' | '.join(z) + ' |' for z in zeilen]
    tabelle.insert(1, '|---|---|---|---|')
    text = '\n'.join(tabelle)
    eintrag = dict(ticket(1, [dict(kommentar(1), body=text)]), body=text)
    monkeypatch.setattr(cq, 'aufruf', lambda args, **kw: json.dumps(graphql_seiten([eintrag])))
    monkeypatch.setattr(ce, 'ausgabeort', lambda: tmp_path)
    t = cq.tickets()['zuletzt'][0]
    maengel = []
    for name, quelle in (('Ticket', t), ('Kommentar', t['kommentare'][0])):
        ist = [''.join(x['text'] for x in b['teile']) for b in quelle['text_bloecke'] if b['art'] == 'tabellenzeile']
        assert len(ist) == len(zeilen), f'{name}: {ist}'
        maengel += [f'{name} Zeile {i}: {a!r} statt {" | ".join(z)!r}'
                    for i, (a, z) in enumerate(zip(ist, zeilen, strict=True)) if a != ' | '.join(z)]
    assert not maengel, f'{len(maengel)} Mängel:\n' + '\n'.join(maengel)


def test_e11b_zeichen_im_text_und_in_adressen_bleiben(tmp_path, monkeypatch):
    """Beispiel 14: „kein rohes `##` oder `**`“, ohne Zeichen aus Text und Adressen zu löschen (E11b).

    Nächster: test_e11_markdown_bloecke_ohne_verlust (nur Wörter, keine Zeichen);
    nur neu: `##`/`**` mitten im Satz oder in Adressen verschwinden aus der Anzeige. Grenze: Fixture-Texte.
    """
    text = ('a ### b C##\n\nSuche unter scripts/**/x.py weiter\n\n'
            '[Doku](https://x.test/a**b##c) und ![Bild](https://x.test/d**e##f.png)\n\n'
            '- Punkt mit docs/**/y.md\n\n'
            'Text davor\n## Titel ohne Leerzeile\n##Angeklebt am Zeilenanfang\n\n'
            '**offen am Zeilenanfang\n\nSatz mit **halb am Wortanfang')
    eintrag = dict(ticket(1, [dict(kommentar(1), body=text)]), body=text)
    monkeypatch.setattr(cq, 'aufruf', lambda args, **kw: json.dumps(graphql_seiten([eintrag])))
    monkeypatch.setattr(ce, 'ausgabeort', lambda: tmp_path)
    t = cq.tickets()['zuletzt'][0]
    maengel = []
    for name, quelle in (('Ticket', t), ('Kommentar', t['kommentare'][0])):
        ist = '\n'.join(''.join(x['text'] for x in b['teile']) for b in quelle['text_bloecke'])
        for soll in ('a ### b C##', 'scripts/**/x.py', 'docs/**/y.md', '(https://x.test/a**b##c)',
                     '(https://x.test/d**e##f.png)'):
            if soll not in ist:
                maengel.append(f'{name}: {soll!r} nicht vollständig')
        for soll in ('Titel ohne Leerzeile', 'Angeklebt am Zeilenanfang', 'offen am Zeilenanfang',
                     'halb am Wortanfang'):
            if soll not in ist:
                maengel.append(f'{name}: {soll!r} fehlt')
        for roh in ('## Titel', '##Angeklebt', '**offen', '**halb'):
            if roh in ist:
                maengel.append(f'{name}: ungeschlossene Marke roh {roh!r}')
    assert not maengel, '\n'.join(maengel)


def _e13_hinweis_sichtbar(ziel, daten):
    """W14 E13 Runde 2 b: der sichtbare Hinweis nennt die Zahl; ohne Zahl oder bei 0 bleibt der alte Satz."""
    if not os.environ.get("KS_COCKPIT_GLANCE_EXE"):
        return  # Prüfrechner ohne Glance: Sammler-Erwartungen oben gelten trotzdem.
    from bs4 import BeautifulSoup
    from test_cockpit_seite import glance_starten, http, warte_auf

    alt = "Kommentare eingeschränkt: nur aktive Tickets vollständig nachgelesen (E8-Reißleine)."
    ohne = {k: v for k, v in daten.items() if k != "kommentare_nicht_nachgelesen"}
    faelle = [({**ohne, "kommentare_nicht_nachgelesen": 20},
               "Kommentare eingeschränkt: bei 20 aktiven Tickets nicht nachgelesen."),
              (ohne, alt), ({**ohne, "kommentare_nicht_nachgelesen": 0}, alt)]
    with glance_starten(ziel, True) as (url, ordner):
        pfad = ordner / "assets/daten/tickets.json"
        huelle = json.loads(pfad.read_text(encoding="utf-8"))
        for i, (stand, satz) in enumerate(faelle):
            zeit = datetime.now(timezone.utc).isoformat()
            huelle.update(daten=stand, erzeugt_um=zeit, zustand="ok", fehler=None, kommentare_eingeschraenkt=True)
            ce.schema_pruefen("tickets", stand)
            ce.json_schreiben(pfad, huelle)
            for slug in ("uebersicht", "ti_zuletzt-detail"):
                def lesen():
                    dom = BeautifulSoup(http(f"{url}/api/pages/{slug}/content/"), "html.parser")
                    kachel = dom.select_one("#p-ti_zuletzt")
                    frisch = kachel is not None and zeit.replace("+00:00", "") in str(dom)
                    return kachel if frisch else None
                kachel = warte_auf(lesen, f"E13: {slug} zeigt Stand {i} nicht")
                ist = [" ".join(p.get_text().split()) for p in kachel.select("p.nolese")
                       if p.get_text().strip().startswith("Kommentare eingeschränkt")]
                assert ist == [satz], f"{slug}, Stand {i}: {ist}"


@pytest.mark.parametrize("dauer_s, liste_s, gelesen", [(6, 20, 10), (7, 20, 8), (25, 20, 2), (6, 70, 5), (6, 110, 0)],
                         ids=["ablauf-zwischen-abrufen", "ablauf-im-abruf", "fenster-teils-ohne",
                              "liste-70s", "liste-110s"])
def test_e13_schonmodus_endet_vor_der_zeitgrenze(tmp_path, monkeypatch, capsys, dauer_s, liste_s, gelesen):
    """W14 E13 Punkt 7, Beispiel 5: „die Zahl der Handgriffe gleicht der Quelle“; der Schonmodus liefert wieder.

    Naechster: test_reissleine_jede_aktive_marke_und_restbudget (ein Ticket, Zeit reicht);
    nur neu: viele aktive Tickets brechen den Lauf an der Quellgrenze ab, statt nach 60 s Nachlesen oder 15 s vor
    der Quellgrenze (ab Lauf-Beginn) zu enden, die falschen Tickets bleiben ohne Kommentare oder der Hinweis
    verschweigt ihre Zahl. Gestellte Uhr, keine echte Wartezeit; der sichtbare Hinweis braucht Glance.
    """
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True, "vollprobe_um": 1000})
    # 25 aktive Tickets; die Liste kommt absichtlich nicht in Bewegungs-Reihenfolge.
    liste = [{**ticket(n, []), "updatedAt": f"2026-11-{1 + n:02}T12:00:00+00:00"}
             for n in [(i * 7) % 25 for i in range(25)]]
    liste.append({**ticket(99, []), "labels": [], "updatedAt": "2026-10-01T12:00:00+00:00"})
    uhr, abrufe = [500.0], []

    def run(args, **kwargs):
        if args[1] == "api":
            uhr[0] += liste_s  # Liste zählt nicht zu den 60 s Nachlesen, aber zum ganzen Lauf.
            return json.dumps([[rest_ticket(t) for t in liste]])
        assert args[:3] == ["gh", "issue", "view"]
        nr, frist = int(args[3]), kwargs["timeout"]
        rest = min(60 - (uhr[0] - 500 - liste_s), 105 - (uhr[0] - 500))  # 120 s Quellgrenze minus 15 s
        assert 0 < frist <= rest + 1e-6, f"Abruf #{nr}: Frist {frist} bei {rest} s Rest"
        abrufe.append(nr)
        if dauer_s > frist:
            uhr[0] += frist
            raise subprocess.TimeoutExpired(args, frist)
        uhr[0] += dauer_s
        return json.dumps({"number": nr, "comments": [kommentar(1)]})

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tickets(epoch=lambda: 1001, uhr=lambda: uhr[0])
    ce.schema_pruefen("tickets", d)
    nach_bewegung = list(range(24, -1, -1))
    assert abrufe[:gelesen] == nach_bewegung[:gelesen] and len(abrufe) <= gelesen + 1, abrufe
    assert uhr[0] - 500 <= max(105, liste_s) and uhr[0] - 500 - liste_s <= 60
    zuletzt = {t["nr"]: t for t in d["zuletzt"]}
    assert len(zuletzt) == 26 and d["offen"] == 26
    for nr in nach_bewegung[:gelesen]:
        assert [k["id"] for k in zuletzt[nr]["kommentare"]] == ["IC_1"], nr
        assert "kommentare_hinweis" not in zuletzt[nr], nr
    for nr in [*nach_bewegung[gelesen:], 99]:
        assert zuletzt[nr]["kommentare"] == [], nr
        assert zuletzt[nr]["kommentare_hinweis"] == "E8 Reißleine: Kommentare nicht abgefragt", nr
    for nr in nach_bewegung[:5]:  # Fenster-Tickets sind gegliedert, mit und ohne Kommentare.
        assert zuletzt[nr]["text_bloecke"] and zuletzt[nr]["text_gekuerzt"] is True, nr
        assert all(k["text_bloecke"] for k in zuletzt[nr]["kommentare"]), nr
    assert d["kommentare_eingeschraenkt"] is True
    assert d["kommentare_nicht_nachgelesen"] == 25 - gelesen
    ce.schema_pruefen("tickets", {k: v for k, v in d.items() if k != "kommentare_nicht_nachgelesen"})  # alte Hüllen
    if liste_s == 70:
        _e13_hinweis_sichtbar(tmp_path / "glance", d)
    diagnose = [json.loads(z) for z in capsys.readouterr().err.splitlines() if z.startswith("{")]
    assert diagnose[-1]["nicht_nachgelesen"] == 25 - gelesen
    assert json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))["reissleine"]

    # Ein Exit-Fehler eines Abrufs bleibt ein lauter Ausfall, auch innerhalb der 60 s.
    def kaputt(args, **kwargs):
        if args[1] == "api":
            return json.dumps([[rest_ticket(t) for t in liste]])
        raise subprocess.CalledProcessError(1, args, stderr="HTTP 502")

    monkeypatch.setattr(cq, "aufruf", kaputt)
    with pytest.raises(subprocess.CalledProcessError):
        cq.tickets(epoch=lambda: 1001, uhr=lambda: uhr[0])


# W14 E16: Cockpit laeuft aus ks-bau, Tickets und Papiere bleiben bei kalter-stern.
# Naechste Tests: test_ci_zaehlung_und_aussagekraeftiger_lauf, test_wiedervorlagen_art_und_alle_parks,
# test_graph_alle_ordner_und_eigene_endmarke; keiner prueft Ticket-Repo, Papier-Ort oder ks-bau.
def _e16_umgebung(monkeypatch, tmp_path):
    """Eigener System-Ort mit Papier; main() setzt Variablen, monkeypatch raeumt sie wieder ab."""
    for name in ('GH_REPO', 'KS_PAPIER_ROOT', 'KS_STATE_ROOT', 'REPO_ROOT', 'KS_KARTE_SKRIPT'):
        monkeypatch.setenv(name, 'x')
        monkeypatch.delenv(name)
    ort = tmp_path / 'ort'
    for ordner in ('docs/vorhaben', 'docs/worker'):
        (ort / 'Bau_System' / ordner).mkdir(parents=True)
    monkeypatch.setenv('KS_SYSTEM_ORT', str(ort))
    monkeypatch.setenv('KS_COCKPIT_ORDNER', str(tmp_path / 'ausgabe'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    return ort


def _e16_repo_lauf(monkeypatch, capsys):
    """Echter Einstieg `wartende`; aufgezeichnet wird GH_REPO, das jedes Kind saehe."""
    import cockpit_kurz  # noqa: F401  (Import ruft git; vor der Prozess-Attrappe laden)
    gesehen = []

    def run(args, **kw):
        env = kw.get('env')
        env = os.environ if env is None else env
        gesehen.append(('gh' if args[0] == 'gh' else Path(args[1]).name, env.get('GH_REPO')))
        return subprocess.CompletedProcess(args, 0, '[]', '')

    monkeypatch.setattr(cq.subprocess, 'run', run)
    assert cq.main(['wartende']) == 0
    assert json.loads(capsys.readouterr().out)['anzahl'] == 0
    return gesehen


@pytest.mark.parametrize('wert', ['', '   '])
def test_e16_leerer_papier_ort_gilt_als_nicht_gesetzt(tmp_path, monkeypatch, capsys, wert):
    ort = _e16_umgebung(monkeypatch, tmp_path)
    _e16_leere_quellen(monkeypatch)
    monkeypatch.setenv('KS_PAPIER_ROOT', wert)
    assert cq.main(['wiedervorlagen']) == 0
    aus = capsys.readouterr()
    assert isinstance(json.loads(aus.out), dict), aus.err
    assert cq.papier_ort() == ort / 'Bau_System'


def test_e16_kaputte_ortsangabe_trifft_nur_papier_quellen(tmp_path, monkeypatch, capsys):
    _e16_umgebung(monkeypatch, tmp_path)
    monkeypatch.setenv('KS_SYSTEM_ORT', 'relativ/ungueltig')
    assert cq.main(['test']) == 0
    assert json.loads(capsys.readouterr().out) == {'anzahl': 1}
    assert cq.main(['wiedervorlagen']) == 0  # normaler Datenfehler, kein Traceback
    aus = capsys.readouterr()
    assert isinstance(json.loads(aus.out), str) and 'FEHLER' in aus.err
    assert 'Traceback' not in aus.err


def test_e16_routinen_braucht_nur_worker(tmp_path, monkeypatch, capsys):
    import worker_tafel
    _e16_umgebung(monkeypatch, tmp_path)
    _e16_leere_quellen(monkeypatch)
    papier = tmp_path / 'nur_worker'
    (papier / 'docs/worker').mkdir(parents=True)
    monkeypatch.setattr(worker_tafel, 'werkstatt_wurzel', lambda: papier)
    assert cq.main(['routinen']) == 0
    aus = capsys.readouterr()
    assert isinstance(json.loads(aus.out), dict), aus.err
    monkeypatch.setenv('KS_PAPIER_ROOT', str(papier))
    assert cq.main(['wiedervorlagen']) != 0
    assert str(papier).replace(chr(92), '/') in capsys.readouterr().err.replace(chr(92), '/')


def _e16_ci_lauf(i, ergebnis='success'):
    return dict(createdAt=f'2026-12-28T10:{i:02d}:00Z', conclusion=ergebnis,
                status='completed', displayTitle=str(i), url=f'https://example.test/{i}')


@pytest.mark.parametrize('nur_skips', [False, True])
def test_e16_tests_ci_ohne_uebersprungene_laeufe(tmp_path, monkeypatch, capsys, nur_skips):
    _e16_umgebung(monkeypatch, tmp_path)
    roh = [_e16_ci_lauf(i, 'skipped' if nur_skips or i >= 12 else 'success') for i in range(50)]
    befehle = []
    monkeypatch.setattr(cq, 'aufruf', lambda args, **kw: befehle.append(args) or json.dumps(roh))
    rc = cq.main(['tests_ci'])
    aus = capsys.readouterr()
    daten = json.loads(aus.out)
    if nur_skips:
        assert not isinstance(daten, dict) and 'FEHLER' in aus.err
    else:
        assert rc == 0
        assert [r['titel'] for r in daten['laeufe']] == [str(i) for i in range(11, 1, -1)]
        assert daten['zaehlung']['skipped'] == 0  # bestehendes Schemafeld bleibt
    [args] = befehle
    assert args[:3] == ['gh', 'run', 'list']
    assert args[args.index('-R') + 1] == 'Hans-Henschel/ks-bau'
    assert args[args.index('--workflow') + 1] == 'ks-bau-pruefung.yml'
    assert args[args.index('--limit') + 1] == str(cq.TEST_ABRUF_LIMIT) == '100'


def test_e16_pruef_runden_beider_projekte(tmp_path, monkeypatch, ke, w10_quellgrenzen):
    import pruef_runden as pr
    ort = _e16_umgebung(monkeypatch, tmp_path)
    haupt = ort / 'Bau_System'
    bau = ort / 'Bau_System.fremd/ks-bau/_haupt'
    papier = tmp_path / 'PLAN.md'
    papier.write_text('# Plan', encoding='utf-8')
    buecher = []
    for i, root in enumerate((haupt, bau)):
        ordner = root / '.git/ks_pruef_runden'
        ordner.mkdir(parents=True)
        b = pr.Buch('plan', [papier], papier, f'p{i}', '',
                    orte=(root, ordner), ticket='ticket-42', stufe='leicht',
                    uhr=lambda: '2026-12-28T00:00:00+00:00')
        b.eintrag['plan_doc'] = 'PLAN.md'
        b.beenden(0, [dict(adapter_exit=0, returncode=0, verdict='GO', model='fixture')])
        buecher.append(ordner)
    monkeypatch.setattr(cq, 'pruef_runden_lesen', w10_quellgrenzen[0])
    monkeypatch.setattr(pr, 'git_orte', w10_quellgrenzen[1])
    monkeypatch.chdir(bau)  # bisher irrtuemlich nur Buch der Kopie
    # Echter Quellenpfad einschliesslich Budget und Kachelprojektion.
    def lesen():
        return cq.langfuse(jetzt=ke.lf.jetzt)['zahlen']['pruef_runden']
    d = lesen()['daten'][0]
    assert d['freigegeben'] == 2 and d['runden'] == [1, 1]
    for p in buecher[1].glob('*.json'):
        p.rename(p.with_suffix('.weg'))
    buecher[1].rename(buecher[1].with_name('buch_weg'))
    assert lesen()['daten'][0]['freigegeben'] == 1
    buecher[0].rename(buecher[0].with_name('buch_weg'))
    fehler = lesen()
    assert 'fehler' in fehler and 'daten' not in fehler
    with pytest.raises(FileNotFoundError, match='Buch fehlt'):
        cq.pruef_runden_lesen()


def test_e16_ticket_repo_gebunden(tmp_path, monkeypatch, capsys):
    _e16_umgebung(monkeypatch, tmp_path)
    ziel = 'Hans-Henschel/kalter-stern'
    assert _e16_repo_lauf(monkeypatch, capsys) == [('wartet_liste.py', ziel), ('gh', ziel)]


def test_e16_geerbtes_gh_repo_ueberschrieben(tmp_path, monkeypatch, capsys):
    _e16_umgebung(monkeypatch, tmp_path)
    monkeypatch.setenv('GH_REPO', 'fremd/projekt')
    ziel = 'Hans-Henschel/kalter-stern'
    assert _e16_repo_lauf(monkeypatch, capsys) == [('wartet_liste.py', ziel), ('gh', ziel)]


def _e16_leere_quellen(monkeypatch):
    """Jede Kind-Antwort ist gueltig und LEER: ohne Papier-Pruefung entstuende eine leere Liste."""
    import worker_tafel
    monkeypatch.setattr(worker_tafel, 'zeitplan_lesen', lambda *a, **k: dict(
        zeitzone='Europe/Berlin', routinen=[], wachen=[]))

    def aufruf(args, **kw):
        name = Path(args[1]).name
        if name == 'park_wiedervorlage.py':
            return json.dumps(dict(stichtag='2026-12-28', quellen=[], parks=[], eintraege=[]))
        if name == 'worker_tafel.py':
            return json.dumps(dict(handlung=[], ausgeblieben=[], verspaetet_offen=[],
                                   verspaetet_offen_termine=[], laeuft=[], routinen=[], faelle=[]))
        assert name == 'routinen_karte.py'
        return json.dumps(dict(zustand='gelesen', grund=None, erreichbar=True, routinen=[],
                               ausserhalb=dict(routinen=[], grund=None)))

    monkeypatch.setattr(cq, 'aufruf', aufruf)


def test_e16_papier_ort_fehlt_ist_fehler(tmp_path, monkeypatch, capsys):
    _e16_umgebung(monkeypatch, tmp_path)
    _e16_leere_quellen(monkeypatch)
    for fall, vorhanden in [('ohne_vorhaben', 'docs/worker'), ('ohne_worker', 'docs/vorhaben'),
                            ('ohne_beides', None)]:
        papier = tmp_path / fall
        papier.mkdir()
        if vorhanden:
            (papier / vorhanden).mkdir(parents=True)
        # Beide Leser bekommen ihren tatsaechlichen Quell-Ort; alle Fehler-Assertions bleiben.
        import worker_tafel
        monkeypatch.setattr(worker_tafel, 'werkstatt_wurzel', lambda: papier)
        # E16 A8: fehlendes vorhaben ist fuer routinen kein Fehler mehr;
        # dafuer eigener positiver Test test_e16_routinen_braucht_nur_worker.
        quellen = ('wiedervorlagen',) if vorhanden == 'docs/worker' else ('wiedervorlagen', 'routinen')
        for quelle in quellen:
            monkeypatch.setenv('KS_PAPIER_ROOT', str(papier))
            rc = cq.main([quelle])
            aus = capsys.readouterr()
            ergebnis = json.loads(aus.out) if aus.out.strip() else None
            # Fehler heisst: Exit != 0 oder die Fehler-Huelle (JSON-Text), nie ein Datensatz.
            assert not isinstance(ergebnis, (dict, list)), (fall, quelle, 'stille Leere')
            assert rc != 0 or isinstance(ergebnis, str), (fall, quelle)
            assert papier.as_posix() in aus.err.replace('\\\\', '/').replace('\\', '/'), (fall, quelle)


def test_e16_wiedervorlagen_mit_papier_ort(tmp_path, monkeypatch, capsys):
    ort = _e16_umgebung(monkeypatch, tmp_path)
    gesetzt = tmp_path / 'anderes_papier'
    for ordner in ('docs/vorhaben', 'docs/worker'):
        (gesetzt / ordner).mkdir(parents=True)
    aufrufe = []
    leer = json.dumps(dict(stichtag='2026-12-28', quellen=[], parks=[], eintraege=[]))
    monkeypatch.setattr(cq, 'aufruf', lambda args, **kw: aufrufe.append(args) or leer)
    # Erst die Vorgabe (Hauptordner aus systemorte), dann ein gesetzter Wert, der gilt.
    for papier in (ort / 'Bau_System', gesetzt):
        if papier == gesetzt:
            monkeypatch.setenv('KS_PAPIER_ROOT', str(gesetzt))
        aufrufe.clear()
        assert cq.main(['wiedervorlagen']) == 0
        [args] = aufrufe
        assert '--root' in args, args
        assert Path(args[args.index('--root') + 1]) == papier
        assert {'--github', '--json', '--alle'} <= set(args)
        # E16: kein eager Export mehr; der Leser loest Papier erst bei Bedarf auf.
        assert cq.papier_ort() == papier
    capsys.readouterr()


def test_e16_graph_beide_projekte(tmp_path, monkeypatch):
    import prozess_kennung as pk
    import wurzeln
    ort = _e16_umgebung(monkeypatch, tmp_path)
    kopie = ort / 'Bau_System.fremd/ks-bau/_haupt'
    quittung(ort / 'Bau_System', 'a', welle_id='ticket-1')
    quittung(ort / 'Bau_System.worktrees/2', 'b', welle_id='ticket-2')
    quittung(kopie, 'c', welle_id='ticket-3')
    quittung(ort / 'Bau_System.fremd/ks-bau/4', 'd', welle_id='ticket-4')
    quittung(ort / 'Bau_System.fremd/anderes/_haupt', 'e', welle_id='ticket-5')  # anderes Projekt
    # Produktionslage: der Code liegt in der Kopie, nicht im Hauptordner.
    monkeypatch.setattr(wurzeln, 'DEFAULT_MAIN_ROOT', str(kopie))
    monkeypatch.setattr(pk, '_marker_target_status', lambda pid, start, **kw: 'dead')
    d = cq.graph()
    ce.schema_pruefen('graph', d)
    assert d['quittungen'] == 4
    assert sorted(r['ticket'] for r in d['laeufe']) == [1, 2, 3, 4]
    assert 'nicht_lesbar' not in d


@pytest.mark.parametrize('papier_variable', [None, '', '   ', 'gesetzt'])
def test_e16_freigabe_findet_beleg_ohne_variable(tmp_path, monkeypatch, capsys, papier_variable):
    import cockpit_kurz as kurz
    from test_cockpit_uebersetzer import freigabe_eintrag
    _e16_umgebung(monkeypatch, tmp_path)
    haupt = cq.papier_ort()
    papier = haupt
    if papier_variable == 'gesetzt':
        papier = tmp_path / 'anderes_papier'
        papier.mkdir()
        monkeypatch.setenv('KS_PAPIER_ROOT', str(papier))
    elif papier_variable is None:
        monkeypatch.delenv('KS_PAPIER_ROOT', raising=False)
    else:
        monkeypatch.setenv('KS_PAPIER_ROOT', papier_variable)
    code = tmp_path / 'code'
    code.mkdir()
    monkeypatch.setattr(kurz, 'ROOT', code)
    freigabe = code / 'freigabe.json'
    monkeypatch.setattr(kurz, 'FREIGABE_DATEI', freigabe)
    freigabe.write_text(json.dumps({'handgriff': freigabe_eintrag('beleg.json')}), encoding='utf-8')
    beleg = papier / 'beleg.json'
    beleg.write_text('{}', encoding='utf-8')
    assert kurz.freigegeben('handgriff')
    beleg.rename(papier / 'beleg.weg')
    code_beleg = code / 'beleg.json'
    code_beleg.write_text('{}', encoding='utf-8')
    # Auftrag bau_m: main-Vertrag gilt auch in E16 — ohne Variable ROOT zuerst.
    if papier_variable == 'gesetzt':
        haupt_beleg = haupt / 'beleg.json'
        haupt_beleg.write_text('{}', encoding='utf-8')
        assert not kurz.freigegeben('handgriff')  # Weder ROOT noch Hauptordner zaehlen.
        meldung = capsys.readouterr().err
        assert str(beleg) in meldung and 'KS_PAPIER_ROOT' in meldung
        assert str(code_beleg) not in meldung and str(haupt_beleg) not in meldung
        haupt_beleg.rename(haupt / 'beleg.weg')
    else:
        def hauptordner_verboten():
            pytest.fail('ROOT-Beleg muss vor der Hauptordner-Aufloesung genuegen')

        with monkeypatch.context() as mp:
            mp.setattr(kurz.wurzeln, 'systemorte', hauptordner_verboten)
            assert kurz.freigegeben('handgriff')
    code_beleg.rename(code / 'beleg.weg')
    assert not kurz.freigegeben('handgriff')
    meldung = capsys.readouterr().err
    assert str(beleg) in meldung and 'KS_PAPIER_ROOT' in meldung
    if papier_variable != 'gesetzt':
        assert str(code_beleg) in meldung  # Fehlender Beleg nennt beide Suchpfade.
    assert len(meldung.splitlines()) == 1


def test_e16_vergessen_ueberlebt_kaputten_ort(tmp_path, monkeypatch):
    _e16_umgebung(monkeypatch, tmp_path)
    monkeypatch.setenv('KS_SYSTEM_ORT', 'relativ/ungueltig')
    monkeypatch.setattr(cq, 'worker_faelle', lambda: [])
    monkeypatch.setattr(cq, 'ticket_liste', lambda **kw: ([], None))
    daten = cq.vergessen()
    assert daten['faellige_wiedervorlagen'] is None
    assert daten['ideen_offen'] == daten['geparkte_tickets'] == 0
    assert any('Wiedervorlagen ausgefallen' in h and 'KS_SYSTEM_ORT' in h for h in daten['hinweise'])


@pytest.mark.parametrize('buch', [False, True])
def test_e16_lf_lesen_ueberlebt_kaputten_ort(buch):
    import wurzeln
    def kaputt(**kw):
        raise wurzeln.WurzelFehler('KS_SYSTEM_ORT: relativ/ungueltig')
    ergebnis = cq._lf_lesen(kaputt, cq._lf_uhr() + 10, 5, buch=buch)
    assert 'fehler' in ergebnis and 'daten' not in ergebnis
    assert 'ungültig oder ausgefallen' in ergebnis['fehler']


@pytest.mark.parametrize('nur_abgebrochen', [False, True])
def test_e16_abgebrochener_lauf_ist_kein_ausfall(tmp_path, monkeypatch, capsys, nur_abgebrochen):
    _e16_umgebung(monkeypatch, tmp_path)
    roh = [_e16_ci_lauf(i, 'cancelled' if nur_abgebrochen or i >= 12 else 'success') for i in range(50)]
    monkeypatch.setattr(cq, 'aufruf', lambda *a, **k: json.dumps(roh))
    assert cq.main(['tests_ci']) == 0
    aus = capsys.readouterr()
    daten = json.loads(aus.out)
    if nur_abgebrochen:
        assert not isinstance(daten, dict) and 'FEHLER' in aus.err
    else:
        assert [r['titel'] for r in daten['laeufe']] == [str(i) for i in range(11, 1, -1)]
        assert daten['zaehlung'] == dict(success=10, failure=0, skipped=0, sonstige=0)


def test_e16_routinen_prueft_gelesenen_ort(tmp_path, monkeypatch, capsys):
    import worker_tafel
    ort = _e16_umgebung(monkeypatch, tmp_path)
    _e16_leere_quellen(monkeypatch)
    fehlt = ort / 'nicht_lesbar'
    monkeypatch.setattr(worker_tafel, 'werkstatt_wurzel', lambda: fehlt)
    assert cq.main(['routinen']) != 0
    aus = capsys.readouterr()
    assert fehlt.as_posix() in aus.err.replace(chr(92), '/')
    assert not isinstance(json.loads(aus.out), (dict, list)) if aus.out.strip() else True
    monkeypatch.setattr(worker_tafel, 'werkstatt_wurzel', lambda: ort / 'Bau_System')
    monkeypatch.setenv('KS_PAPIER_ROOT', str(fehlt))
    assert cq.main(['routinen']) == 0
    capsys.readouterr()
    assert cq.main(['wiedervorlagen']) != 0
    assert fehlt.as_posix() in capsys.readouterr().err.replace(chr(92), '/')
