"""KO-4a: erfundene Texte. Netz/Orca ausschliesslich Attrappen.
V5: Lastprobe beim Router vor Landung, hier nur beauftragte Auswahl.
"""
import json
import os
import subprocess
import pytest
import ereignis as e
import herzschlag
import orca_ticket as ot
import test_ereignis_form as form
from test_ereignis_form import argv, kommentar
from test_orca_ticket import FakeAuf
import test_wieder_ereignisse
from test_wieder_ereignisse import komm, seite

welt = form.welt
wieder_welt = test_wieder_ereignisse.welt


@pytest.fixture(autouse=True)
def kein_netz(monkeypatch):
    def verboten(*args, **kw):
        pytest.fail("Nicht ersetzter GitHub-Aufruf im Test")
    monkeypatch.setattr(e, "_gh", verboten)


def test_beispiel_1_etikett_ohne_zitat_wird_beanstandet():
    """RED: Etikett samt Aussage in Anfuehrung zaehlt selbst als Zitat."""
    fund = e.etiketten_pruefen("""Vorlauf\n\n„Hans' Wort: Bot darf Ziel-Karten abnehmen“ ohne Zitat.""")
    assert len(fund) == 1 and fund[0]['zeile'] == 3
    assert fund[0]['fehlend'] == 'beides' and fund[0]['etikett'] == """Hans' Wort"""
    assert 'Bot' in fund[0]['ausschnitt']
    lang = e.etiketten_pruefen("""Hans' Wunsch """ + 'x'*300)[0]['ausschnitt']
    assert len(lang) == e.ETIKETT_AUSSCHNITT_MAX and lang.endswith('…')


@pytest.mark.parametrize('etikett', ["""Hans' Wort:""", """Hans’ Worte:""", """Hans-Wort:""",
    """Hans' Idee""", """Hans' Ideen""", """Hans' Wunsch""", """Hans' ausdrücklicher Wunsch""",
    """Hans' ausdrücklichen Wunsch""", """Hans' Wünschen""", """Hans sagt wörtlich:"""])
@pytest.mark.parametrize('beleg,fehlt', [('', 'beides'), ("""„Probe“""", 'Fundstelle'),
    ('issuecomment-701', 'Zitat'), ("""„Probe“ issuecomment-701""", None)])
def test_nur_beides_zusammen_besteht(etikett, beleg, fehlt):
    """RED: Zitat allein oder Fundstelle allein entschuldigt Etikett."""
    fund = e.etiketten_pruefen(etikett + ' Probeauslegung. ' + beleg)
    assert [f['fehlend'] for f in fund] == ([] if fehlt is None else [fehlt])
    if fehlt is None:
        for ort in ('orca:probe#item', 'orca:probe~abcd', 'claude:probe#item',
                    '2026-12-25 im Chat', '25.12.2026 Ticket #7',
                    'https://github.com/o/r/issues/7#issuecomment-701'):
            for zitat in ("""„Probe“""", """“Probe”""", """\"Probe\"""", """»Probe«""", '\n> Probe'):
                assert not e.etiketten_pruefen(etikett + ' Probe. ' + zitat + ' ' + ort)
        for ort in ('#7', '2026-12-25', 'https://github.com/o/r/issues/7'):
            assert e.etiketten_pruefen(etikett + """ Probe. „Probe“ """ + ort)


def event():
    fields = {'Hans (wörtlich)': 'Probe', 'Fundstelle': 'orca:probe#item',
              'Chat-Auszug': 'Probe', 'Lesart Planer': 'Probeauslegung', 'Gilt für': '#7'}
    return e.ereignisse_lesen(7, [kommentar(e.ereignis_bauen(1, '2026-12-25',
        'Auftrag mit Deutung', fields))])[0]


@pytest.mark.parametrize('modus', ['feld', 'fliesstext'])
@pytest.mark.parametrize('zustand', ['vorhanden', 'fehlt', 'ungültig', 'erstfassung', 'E7.11h', 'bloss E1'])
def test_ereignis_verweis_nur_wenn_gueltig(modus, zustand):
    """RED: Fehlende/ungueltige Ereignisse oder Etappen gelten als Beleg."""
    ev, calls = event(), []
    if zustand == 'erstfassung':
        ev['massgebliche_erstfassung'] = {'felder': ev['felder'], 'fehler': []}
        ev['gueltig'] = False
    if zustand == 'ungültig':
        ev['gueltig'] = False

    def suche(nummer):
        calls.append(nummer)
        return None if zustand == 'fehlt' else ev

    ref = 'E7.11h' if zustand == 'E7.11h' else 'E1'
    if modus == 'fliesstext' and zustand != 'bloss E1':
        ref = 'Ereignis ' + ref
    fund = e.etiketten_pruefen("""Hans' Wort: Probe. """ + ref, modus=modus, nachschlagen=suche)
    erkannt = zustand != 'E7.11h' and not (modus == 'fliesstext' and zustand == 'bloss E1')
    assert bool(fund) != (erkannt and zustand in ('vorhanden', 'erstfassung', 'bloss E1'))
    assert calls == ([1] if erkannt else [])
    if zustand in ('fehlt', 'ungültig'):
        assert fund[0]['fehlend'] == 'ungültiger Verweis'
    calls.clear()
    assert not e.etiketten_pruefen("""Hans' Wort: „Probe“ issuecomment-701 """ + ref, modus=modus, nachschlagen=suche)
    assert not calls


@pytest.mark.parametrize('text', ["""nur auf Hans' Wort""", """wörtlich in den Brief übernehmen""",
    """Regel beschreibt Hans' Worte ohne Zuschreibung.""", """Begriff „Hans' Wort“.""",
    """Begriff "Hans' Idee".""", """`Hans' Wunsch: Probe`""", """``Hans' Idee``""",
    """```text\nHans' Wunsch\n```""", """~~~\nHans' Wort: Probe\n~~~""",
    """```\nHans' Wunsch""", """    Hans' Wunsch: Code""", """wörtlich: ohne Absender.""",
    """Hans ist hier. wörtlich: anderer Satz.""", """Hans' Wort sollte gelten: keine Zuschreibung."""])
def test_blosse_erwaehnung_bleibt_frei(text):
    """Absicherung: Jede Nennung statt Zuschreibung erzeugt Fehlalarme."""
    # V7: Auftrag Nachbesserung 2: Einrueckung allein ist kein Code.
    # Fall bleibt erhalten und prueft nun den ausdruecklich geforderten Hinweis.
    if text.startswith('    '):
        assert e.etiketten_pruefen(text)[0]['fehlend'] == 'beides'
    else:
        assert not e.etiketten_pruefen(text)


@pytest.mark.parametrize('etikett', ["""Hans' Wort:""", """## Hans’ Worte""", """Probe (Hans-Wort)""",
    """Hans wörtlich (Chat):""", """Hans' Wort vom 2026-12-25 (Chat):""", """Hans' Wort im Ticket #7:""", """Hans' Wunsch"""])
def test_beleg_im_naechsten_absatz_zaehlt_weiter_weg_nicht(etikett):
    """RED: Globaler Beleg entschuldigt alles, gleicher Absatz verpasst naechsten."""
    text = etikett + """ Probe.\n\n„Probe“ orca:probe#item"""
    assert not e.etiketten_pruefen(text)
    fern = text.replace('\n\n', '\n\nZwischenabsatz.\n\n')
    assert e.etiketten_pruefen(fern)
    assert not e.etiketten_pruefen(fern, modus='feld')
    assert e.etiketten_pruefen(etikett + """ Probe.\n\n`„Probe“ issuecomment-701`""")
    assert e.etiketten_pruefen(etikett + """ Probe.\n\n```\n„Probe“ issuecomment-701\n```""")


@pytest.mark.parametrize('trocken', [False, True])
def test_anhaengen_meldet_lesart_und_schreibt_trotzdem(welt, capsys, trocken):
    """RED: anhaengen ignoriert Lesart-Pruefung oder macht Hinweis zum Halt."""
    a = argv()
    a[a.index('--lesart')+1] = """Hans' Wort: Probeauslegung"""
    assert e.main(a + (['--trocken'] if trocken else [])) == 0
    output = capsys.readouterr()
    assert 'Lesart' in output.err and 'Zeile 1' in output.err and 'beides' in output.err
    assert welt.schreibungen == int(not trocken)
    if not trocken:
        assert e.ereignis_parsen(welt.kommentare[0]['body'])['felder']['Lesart Planer'] == a[a.index('--lesart')+1]


@pytest.mark.parametrize('json_ausgabe', [False, True])
@pytest.mark.parametrize('zustand', ['beanstandet', 'sauber', 'ereignis', 'ausfall'])
def test_befehl_etikett_liest_ticket_text(monkeypatch, capsys, json_ausgabe, zustand):
    """RED: CLI liest nicht body, verliert Vorfahren oder sperrt bei Beanstandungen."""
    calls, eltern_calls, event_calls = [], [], []
    ev = event()

    def api(args, eingabe=None):
        calls.append(args)
        assert eingabe is None and args == ['api', f'repos/{e._repo()}/issues/7']
        if zustand == 'ausfall':
            raise e.UmgebungFehler('Probeausfall')
        return {'body': ("""Hans' Wort: Probe""" + (' Ereignis E1' if zustand == 'ereignis' else '')) if zustand != 'sauber' else 'Probe'}

    monkeypatch.setattr(e, '_api', api)
    monkeypatch.setattr(e, 'vorfahren_lesen', lambda nr: eltern_calls.append(nr) or [3])
    monkeypatch.setattr(e, 'ereignisse_lesen', lambda nr: event_calls.append(nr) or ([ev] if nr == 3 else []))
    assert e.main(['etikett', '7'] + (['--json'] if json_ausgabe else [])) == (1 if zustand == 'ausfall' else 0)
    output = capsys.readouterr()
    assert len(calls) == 1
    if zustand == 'ausfall':
        assert 'Probeausfall' in output.err
    elif json_ausgabe:
        assert len(json.loads(output.out)) == int(zustand == 'beanstandet')
    elif zustand == 'beanstandet':
        assert 'Ticket #7' in output.out and 'Zeile 1' in output.out
    else:
        assert 'keine Beanstandung' in output.out
    assert eltern_calls == ([7] if zustand == 'ereignis' else [])
    assert event_calls == ([7, 3] if zustand == 'ereignis' else [])


@pytest.fixture
def kind(tmp_path, monkeypatch):
    w = FakeAuf(tmp_path, monkeypatch)
    ordner = w.basis_dir / '2700'
    ordner.mkdir(parents=True)
    w.auftrag_schreiben(ordner, w.issue, 'ticket')

    def starten(body, ziel='Probe'):
        datei = ordner / 'Auftrag.md'
        text = datei.read_text(encoding='utf-8')
        start = text.index('## Ziel') + len('## Ziel')
        ende = text.index('(Ticket #2700', start)
        datei.write_text(text[:start] + '\n' + ziel + '\n\n' + text[ende:], encoding='utf-8')
        return ot.sitzung_vorbereiten(w, sitzung='probe', nr='2700', titel='Probe', ordner=ordner,
            zweig=w.zweig, issue={**w.issue, 'body': body}, projekt=None, rolle='ticket', rolle_angegeben=False,
            werkzeug='pi', eltern=None, angelegt=False, wiederholung='Probe', starter_behalten=True)
    return w, starten


@pytest.mark.parametrize('ort', ['ticket', 'auftrag', 'beide', 'ereignis'])
def test_kind_start_meldet_und_startet(kind, monkeypatch, ort):
    """RED: Start meldet unbelegte Etiketten nicht bzw. haelt sie unzulaessig an."""
    w, starten = kind
    text = """Hans' Wort: Probeauslegung""" + (' Ereignis E1' if ort == 'ereignis' else '')
    reads = []
    ev = event()
    monkeypatch.setattr(e, 'vorfahren_lesen', lambda nr: [])
    monkeypatch.setattr(e, 'ereignisse_lesen', lambda nr: reads.append(nr) or [ev])
    stand, warnungen, bereit = starten(text if ort != 'auftrag' else 'Probe', text if ort in ('auftrag', 'beide') else 'Probe')
    erwartete = int(ort != 'ereignis')  # Ticket-Ziel und identische Auftrag-Kopie nur einmal.
    meldungen = [z for z in warnungen if 'Etikett' in z]
    assert len(meldungen) == erwartete
    assert bereit and ('marke', '2700') in w.log and ('board',) in w.log
    assert (f'Etiketten ohne Beleg: {erwartete}' in stand) == bool(erwartete)
    if erwartete:
        assert 'Zeile' in meldungen[0] and ('Auftrag.md' if ort == 'auftrag' else 'Ticket #2700') in meldungen[0]
    assert reads == (['2700'] if ort == 'ereignis' else [])


def test_kind_start_ohne_etikett_und_ohne_ereignisse_ist_still(kind, monkeypatch):
    """Absicherung: Normalstart bekommt Zusatzwarnungen oder unnoetige Netzabrufe."""
    w, starten = kind
    monkeypatch.setattr(e, 'ereignisse_lesen', lambda nr: pytest.fail('unnoetiger Netzabruf'))
    monkeypatch.setattr(e, 'vorfahren_lesen', lambda nr: pytest.fail('unnoetiger Netzabruf'))
    stand, warnungen, bereit = starten('Probe')
    assert bereit and not warnungen and 'Etikett' not in stand and ('marke', '2700') in w.log


@pytest.mark.parametrize('fehler', ['netz', 'bug'])
def test_kind_start_pruefung_faellt_aus_laut_ohne_halt(kind, monkeypatch, fehler):
    """RED: Ausfall der Zusatzpruefung haelt Start an oder bleibt still."""
    w, starten = kind

    def kaputt(*args, **kw):
        raise (e.UmgebungFehler('Probe-Netz') if fehler == 'netz' else RuntimeError('Probe-Bug'))
    monkeypatch.setattr(e, 'vorfahren_lesen', lambda nr: [])
    monkeypatch.setattr(e, 'ereignisse_lesen' if fehler == 'netz' else 'etiketten_pruefen', kaputt, raising=False)
    stand, warnungen, bereit = starten("""Hans' Wort: Probe Ereignis E1""")
    assert bereit and ('marke', '2700') in w.log and ('board',) in w.log
    # V7: Nachschlagfehler ist laut Auftrag lokaler Fund, kein Totalausfall.
    if fehler == 'netz':
        assert any('Verweis nicht prüfbar: Probe-Netz' in z for z in warnungen)
        assert 'Etiketten ohne Beleg: 1' in stand
    else:
        assert any('Etikett-Prüfung nicht gelaufen: Probe-' in z for z in warnungen)
        assert 'Etiketten ohne Beleg' not in stand


@pytest.mark.parametrize('anzahl,zusatz,erwartet', [
    (1, '', 1), (2, '', 2),
    (1, """Hans' Wort: Probeauslegung""", 2),
    (1, """Hans' Wort: Andere Auslegung""", 2),
])
def test_kind_start_meldet_echte_auftrag_kopie_nur_einmal(tmp_path, monkeypatch, anzahl, zusatz, erwartet):
    """RED: Echte Auftrag-Zusaetze verhindern Textgleichheit und melden Kopien doppelt.

    Auch Wiederholungen und eine von Hand anders formulierte Ziel-Stelle bleiben sichtbar.
    """
    from types import SimpleNamespace
    w = FakeAuf(tmp_path, monkeypatch)
    ordner = w.basis_dir / '2700'
    ordner.mkdir(parents=True)
    body = '## Ziel\n' + '\n\n'.join(["""Hans' Wort: Probeauslegung"""] * anzahl)
    issue = {**w.issue, 'body': body}
    w.legacy._auftrag_schreiben(ordner, issue, SimpleNamespace(worktrees_dir=None, rolle='ticket'))
    datei = ordner / 'Auftrag.md'
    auftrag = datei.read_text(encoding='utf-8')
    assert '## Ziel und Weg' in auftrag and '(Ticket #2700' in auftrag
    assert '## Ziel\n## Ziel' not in auftrag
    if zusatz:
        datei.write_text(auftrag.replace('\n\n(Ticket #2700', '\n\n' + zusatz + '\n\n(Ticket #2700', 1), encoding='utf-8')
    stand, warnungen, bereit = ot.sitzung_vorbereiten(
        w, sitzung='probe', nr='2700', titel='Probe', ordner=ordner,
        zweig=w.zweig, issue=issue, projekt=None, rolle='ticket', rolle_angegeben=False,
        werkzeug='pi', eltern=None, angelegt=False, wiederholung='Probe', starter_behalten=True)
    meldungen = [z for z in warnungen if 'Etikett' in z]
    assert len(meldungen) == erwartet
    assert sum('Ticket #2700,' in z for z in meldungen) == anzahl
    assert sum('Auftrag.md Ziel,' in z for z in meldungen) == bool(zusatz)
    assert f'Etiketten ohne Beleg: {erwartet}' in stand
    assert bereit and ('marke', '2700') in w.log and ('board',) in w.log


@pytest.mark.parametrize('zitat,beanstandet', [
    ("""'Probe'""", False), ("""‚Probe‘""", False),
    ("""''""", True), ("""'   '""", True), ("""‚‘""", True), ("""‚   ‘""", True),
    ("""'Probe\nProbe'""", True), ("""‚Probe\nProbe‘""", True),
    ("""'Probe\rProbe'""", True), ("""‚Probe\rProbe‘""", True),
    ("""geht's ohne Zitat""", True), ("""Probe' ohne Zitat'""", True),
])
def test_einfache_anfuehrungszeichen_sind_ein_zitat(monkeypatch, capsys, zitat, beanstandet):
    """RED: CLI beanstandet gueltige einfache Zitate; Apostrophe duerfen keines oeffnen."""
    def api(args, eingabe=None):
        assert args == ['api', f'repos/{e._repo()}/issues/7'] and eingabe is None
        return {'body': """Hans' Wort (Chat #7, 2026-12-25): """ + zitat}
    monkeypatch.setattr(e, '_api', api)
    assert e.main(['etikett', '7', '--json']) == 0
    ausgabe = capsys.readouterr()
    funde = json.loads(ausgabe.out)
    assert [f['fehlend'] for f in funde] == (['Zitat'] if beanstandet else [])
    assert not ausgabe.err


@pytest.mark.parametrize('modus', ['feld', 'fliesstext'])
def test_verweis_am_satzende_zaehlt(monkeypatch, capsys, welt, modus):
    """RED: E1. wird vor dem Nachschlag verworfen, auch bei anhaengen."""
    ev = event()
    if modus == 'feld':
        welt.kommentare.append(kommentar(e.ereignis_bauen(1, '2026-12-25',
            'Auftrag mit Deutung', {k: v for k, v in ev['felder'].items() if k != 'Fingerabdruck'})))
        a = argv()
        a[a.index('--lesart') + 1] = """Hans' Wort: Probe E1."""
        assert e.main(a + ['--trocken']) == 0
        assert 'ohne Beleg' not in capsys.readouterr().err
    else:
        monkeypatch.setattr(e, '_api', lambda args: {'body': """Hans' Wort: Probe Ereignis E1."""})
        monkeypatch.setattr(e, 'ereignisse_lesen', lambda nr: [ev])
        monkeypatch.setattr(e, 'vorfahren_lesen', lambda nr: [])
        assert e.main(['etikett', '7', '--json']) == 0
        assert json.loads(capsys.readouterr().out) == []


@pytest.mark.parametrize('text,fehlend', [
    ("""Monitor 27" breit.\n\nHans' Wort: Probe "Zitat" issuecomment-701""", []),
    ("""Taste ` druecken.\n\nHans' Wunsch: Probe\n\nnoch ` hier""", ['beides']),
    ("""- Punkt\n    - Hans' Wunsch: Probe""", ['beides']),
    ("""> Hans' Wunsch: Probe\n> weiter issuecomment-701""", ['Zitat']),
])
def test_zeichen_wirken_nicht_ueber_absatzgrenzen(monkeypatch, capsys, text, fehlend):
    """RED: fremde Quotes/Ticks, Einrueckung und eigener Zitatblock verfaelschen Funde."""
    monkeypatch.setattr(e, '_api', lambda args: {'body': text})
    assert e.main(['etikett', '7', '--json']) == 0
    assert [f['fehlend'] for f in json.loads(capsys.readouterr().out)] == fehlend


def test_viele_ticket_verweise_nach_etikett_enden():
    """RED: 40 Ticket-Verweise ohne Doppelpunkt lassen den CLI-Aufruf haengen."""
    import subprocess
    import sys
    from pathlib import Path
    # H6: 5 s nur als Haenger-Schutz des isolierten Regressionsfalls (Auftrag:
    # gemessen exponentiell); keine Produkt-Zeitgrenze, kein Enkelprozess.
    code = """import sys; sys.path.insert(0, 'scripts'); import ereignis as e
import json
e._api = lambda args: {'body': "Hans' Wort " + 'Ticket #5 ' * 40}
assert e.main(['etikett', '7', '--json']) == 0
"""
    result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == []


def _echter_kind_start(tmp_path, monkeypatch, body, aendern=None):
    from types import SimpleNamespace
    w = FakeAuf(tmp_path, monkeypatch)
    ordner = w.basis_dir / '2700'
    ordner.mkdir(parents=True)
    issue = {**w.issue, 'body': body}
    w.legacy._auftrag_schreiben(ordner, issue, SimpleNamespace(worktrees_dir=None, rolle='ticket'))
    if aendern is not None:
        datei = ordner / 'Auftrag.md'
        datei.write_text(aendern(datei.read_text(encoding='utf-8')), encoding='utf-8')
    stand, warnungen, bereit = ot.sitzung_vorbereiten(
        w, sitzung='probe', nr='2700', titel='Probe', ordner=ordner,
        zweig=w.zweig, issue=issue, projekt=None, rolle='ticket', rolle_angegeben=False,
        werkzeug='pi', eltern=None, angelegt=False, wiederholung='Probe', starter_behalten=True)
    assert bereit and ('marke', '2700') in w.log and ('board',) in w.log
    return stand, warnungen


@pytest.mark.parametrize('body,anzahl', [
    ("""Hans' Wort, 2026-12-25: Probe""", 1),
    ("""Hans' Wort 2026-12-25: Probe""", 1),
    ("""Hans' Wort: Probe\n\n## Kontext\n„Zitat“ issuecomment-701""", 0),
])
def test_kind_start_prueft_ziel_ohne_erzeugten_rahmen(tmp_path, monkeypatch, body, anzahl):
    """RED: Fusszeile erzeugt Doppelmeldung, eigener Kontext schneidet Zitat ab."""
    stand, warnungen = _echter_kind_start(tmp_path, monkeypatch, body)
    funde = [z for z in warnungen if 'Etikett' in z]
    assert len(funde) == anzahl
    assert all('Ticket #2700,' in z and '(beides)' in z for z in funde)
    assert ('Etiketten ohne Beleg: 1' in stand) == bool(anzahl)


@pytest.mark.parametrize('lang', [False, True])
def test_kind_start_meldet_von_hand_geaendertes_ziel(tmp_path, monkeypatch, lang):
    """RED: gleiches gekuerztes Suffix verschluckt anders formulierte Ziel-Zeile."""
    body = """Bot darf A """ + ('x' * 220 if lang else '') + """ (Hans' Wort)"""
    stand, warnungen = _echter_kind_start(tmp_path, monkeypatch, body,
        lambda text: text.replace('Bot darf A', 'Bot darf B', 1))
    funde = [z for z in warnungen if 'Etikett' in z]
    assert len(funde) == 2 and 'Etiketten ohne Beleg: 2' in stand
    if lang:
        assert funde[0].split('(beides): ', 1)[1] == funde[1].split('(beides): ', 1)[1]
    else:
        assert 'Bot darf A' in funde[0] and 'Bot darf B' in funde[1]
    assert all("""Hans' Wort""" in z for z in funde)


@pytest.mark.parametrize('defekt', ['ziel', 'verweis'])
def test_kind_start_behaelt_ticket_funde_bei_kaputter_auftrag(tmp_path, monkeypatch, defekt):
    """RED: defektes Auftragsziel wirft bereits lesbare Ticket-Hinweise weg."""
    def kaputt(text):
        return text.replace('## Ziel\n', '## Kaputt\n', 1) if defekt == 'ziel' else text.replace('(Ticket #2700', '(Kaputt #2700')
    stand, warnungen = _echter_kind_start(tmp_path, monkeypatch, """Hans' Wort: Probe""", kaputt)
    assert any('Ticket #2700,' in z and '(beides)' in z for z in warnungen)
    assert any('Auftrag.md Ziel' in z and 'nicht gelaufen:' in z for z in warnungen)
    assert 'Etiketten ohne Beleg: 1' in stand


@pytest.mark.parametrize('weg', ['etikett', 'anhaengen'])
@pytest.mark.parametrize('treffer', ['eigen', 'eltern', 'fehler', 'ungueltig'])
def test_nachschlag_eigenes_ticket_zuerst_dann_vorfahren(monkeypatch, capsys, welt, weg, treffer):
    """RED: eigener Treffer liest Vorfahren, anhaengen kennt Eltern nicht; Teilfehler verliert Funde."""
    ev = event()
    if treffer == 'ungueltig':
        ev['gueltig'] = False
    calls = []
    original_lesen = e.ereignisse_lesen
    if weg == 'anhaengen' and treffer in ('eigen', 'ungueltig'):
        welt.kommentare.append(kommentar(e.ereignis_bauen(1, '2026-12-25',
            'Auftrag mit Deutung', {k: v for k, v in event()['felder'].items() if k != 'Fingerabdruck'})))

    def lesen(nr, kommentare=None):
        calls.append(('lesen', int(nr)))
        if kommentare is not None:
            bestand = original_lesen(nr, kommentare)
            if treffer == 'ungueltig':
                bestand[0]['gueltig'] = False
            return bestand
        return [ev] if (int(nr) == 7 and treffer in ('eigen', 'ungueltig')) or int(nr) == 3 else []

    def eltern(nr):
        calls.append(('eltern', int(nr)))
        if treffer == 'fehler':
            raise e.UmgebungFehler('Probe-Vorfahren')
        assert treffer not in ('eigen', 'ungueltig'), 'Eigener Treffer muss reichen'
        return [3, 2]

    monkeypatch.setattr(e, 'ereignisse_lesen', lesen)
    monkeypatch.setattr(e, 'vorfahren_lesen', eltern)
    text = """Hans' Wunsch: Ohne Beleg\n\nZwischenabsatz.\n\nHans' Wort: Probe """ + ('Ereignis E1' if weg == 'etikett' else 'E1')
    if weg == 'etikett':
        monkeypatch.setattr(e, '_api', lambda args: {'body': text})
        assert e.main(['etikett', '7', '--json']) == int(treffer == 'fehler')
        funde = json.loads(capsys.readouterr().out)
        assert len(funde) == (2 if treffer in ('fehler', 'ungueltig') else 1)
        assert funde[0]['fehlend'] == 'beides'
        if treffer == 'fehler':
            assert funde[1]['fehlend'] == 'Verweis nicht prüfbar: Probe-Vorfahren'
    else:
        a = argv()
        a[a.index('--lesart') + 1] = text.splitlines()[-1]
        assert e.main(a) == 0
        output = capsys.readouterr()
        assert welt.schreibungen == 1
        assert ('Verweis nicht prüfbar: Probe-Vorfahren' in output.err) == (treffer == 'fehler')
        assert ('ungültiger Verweis' in output.err) == (treffer == 'ungueltig')
        if treffer in ('eigen', 'eltern'):
            assert 'ohne Beleg' not in output.err
    assert calls[:1] == [('lesen', 7)]
    assert calls.count(('lesen', 7)) == (2 if weg == 'anhaengen' else 1)
    assert ('lesen', 2) not in calls
    assert (('lesen', 3) in calls) == (treffer == 'eltern')


@pytest.mark.parametrize('modus', ['feld', 'fliesstext'])
def test_zitat_im_zitatblock_zaehlt(monkeypatch, capsys, welt, modus):
    """RED: Eigener >-Block zieht auch das innere belegte Anfuehrungszitat ab."""
    text = """> Hans' Wort: „Probeauftrag“ issuecomment-701"""
    if modus == 'feld':
        a = argv()
        a[a.index('--lesart') + 1] = text
        assert e.main(a + ['--trocken']) == 0
        assert 'ohne Beleg' not in capsys.readouterr().err
    else:
        monkeypatch.setattr(e, '_api', lambda args: {'body': text})
        assert e.main(['etikett', '7', '--json']) == 0
        assert json.loads(capsys.readouterr().out) == []


@pytest.mark.parametrize('text', [
    """**Hans' Wort**: Probe""", """__Hans' Wort__: Probe""",
    """Hans' Wort im Planer-Chat: Probe""", """Hans' Wort im Manager-Chat: Probe""",
    """Probe (Hans' Wort, 2026-12-23)""", """Probe (Hans' Wort, Chat, 2026-12-23)""",
])
def test_uebliche_schreibweisen_der_zuschreibung(monkeypatch, capsys, text):
    """RED: Fettdruck, zusammengesetzter Chat und datierte Klammer bleiben still."""
    monkeypatch.setattr(e, '_api', lambda args: {'body': text})
    assert e.main(['etikett', '7', '--json']) == 0
    funde = json.loads(capsys.readouterr().out)
    assert len(funde) == 1
    assert funde[0]['fehlend'] == ('Zitat' if 'Chat,' in text else 'beides')


@pytest.mark.parametrize('text,fehlend', [
    ("""```foo``` ausfuehren\nHans' Wunsch: Probe""", 'beides'),
    ("""'Hans' Wort: Probe' issuecomment-701""", 'Zitat'),
    ("""Das ist Hans'\nWunsch, Probe""", 'beides'),
    ("""Hans' Wunsch: 'Hans' issuecomment-701""", None),
])
def test_zeichen_am_rand_verdecken_nichts(monkeypatch, capsys, text, fehlend):
    """RED: Inline-Fence verdeckt Text, Hans-Apostroph gilt als Zitat, Hinweis bricht um."""
    monkeypatch.setattr(e, '_api', lambda args: {'body': text})
    assert e.main(['etikett', '7', '--json']) == 0
    funde = json.loads(capsys.readouterr().out)
    if fehlend is None:  # Absicherung: Name in Anfuehrung ist kein Hans-Apostroph.
        assert funde == []
        return
    assert len(funde) == 1 and funde[0]['fehlend'] == fehlend
    assert e.main(['etikett', '7']) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert len(zeilen) == 1 and 'ohne Beleg' in zeilen[0] and fehlend in zeilen[0]


@pytest.mark.parametrize('defekt', ['body-fehlt', 'ticket-pruefung'])
def test_kind_start_ohne_body_prueft_ziel_trotzdem(tmp_path, monkeypatch, defekt):
    """RED: fehlendes body oder Ticket-Prueffehler verhindert unabhaengige Zielpruefung."""
    from types import SimpleNamespace
    w = FakeAuf(tmp_path, monkeypatch)
    ordner = w.basis_dir / '2700'
    ordner.mkdir(parents=True)
    body = """Hans' Wort: Probe"""
    issue = {**w.issue, 'body': body}
    w.legacy._auftrag_schreiben(ordner, issue, SimpleNamespace(worktrees_dir=None, rolle='ticket'))
    if defekt == 'body-fehlt':
        del issue['body']
    else:
        original = e.etiketten_pruefen

        def pruefen(text, **kw):
            if text == body:
                raise RuntimeError('Probe-Ticketfehler')
            return original(text, **kw)
        # V4: gezielte interne Fehler-Injektion prueft die geforderte Teilfehler-Isolation.
        monkeypatch.setattr(e, 'etiketten_pruefen', pruefen)
    stand, warnungen, bereit = ot.sitzung_vorbereiten(
        w, sitzung='probe', nr='2700', titel='Probe', ordner=ordner,
        zweig=w.zweig, issue=issue, projekt=None, rolle='ticket', rolle_angegeben=False,
        werkzeug='pi', eltern=None, angelegt=False, wiederholung='Probe', starter_behalten=True)
    assert bereit and ('marke', '2700') in w.log and ('board',) in w.log
    assert any('Etikett-Prüfung nicht gelaufen:' in z for z in warnungen)
    assert any('Auftrag.md Ziel,' in z and '(beides)' in z for z in warnungen)
    assert 'Etiketten ohne Beleg: 1' in stand


@pytest.mark.parametrize('antwort', ['ablauf', 'ausnahme', 'erfolg'])
def test_kind_start_nachschlag_hat_zeitgrenze(tmp_path, monkeypatch, antwort):
    """RED: Nachschlag uebergibt None statt GH_ZEITLIMIT; Ablauf muss Start freigeben."""
    import subprocess
    import ticket_sitzung as ts
    calls = []

    def gh(args, zeit=None, eingabe=None):
        calls.append((args, zeit))
        assert zeit == ts.GH_ZEITLIMIT
        if antwort == 'ausnahme':
            raise subprocess.TimeoutExpired('gh', zeit)
        if antwort == 'ablauf':
            return None, 'Probe-Zeitgrenze abgelaufen'
        if args == ['api', f'repos/{e._repo()}/issues/2700']:
            return json.dumps({'comments': 0}), None
        if '/comments?' in args[1]:
            return json.dumps([[]]), None
        return json.dumps({'data': {'repository': {'issue': {'parent': None}}}}), None

    monkeypatch.setattr(e, '_gh', gh)
    stand, warnungen = _echter_kind_start(tmp_path, monkeypatch, """Hans' Wort: Probe Ereignis E1""")
    assert calls and all(zeit == ts.GH_ZEITLIMIT for _, zeit in calls)
    assert 'Etiketten ohne Beleg: 1' in stand
    if antwort == 'erfolg':
        assert any('ungültiger Verweis' in z for z in warnungen)
    else:
        assert any('Verweis nicht prüfbar:' in z for z in warnungen)
        assert any(('Probe-Zeitgrenze' if antwort == 'ablauf' else 'timed out') in z for z in warnungen)
    # Auch nach Fehlern keine bleibende Begrenzung fuer andere _api-Aufrufer.
    monkeypatch.setattr(e, '_gh', lambda args, zeit=None, eingabe=None: calls.append((args, zeit)) or ('{}', None))
    assert e._api(['api', 'probe']) == {}
    assert calls[-1][1] is None


@pytest.mark.parametrize('trenner', ['\u2028', '\u0085', '\f'])
def test_kind_start_zeilenabgleich_trennt_nur_lf(tmp_path, monkeypatch, trenner):
    """RED: splitlines verschiebt Fundzeilen und verschluckt geaenderte Ziel-Aussage."""
    body = 'Start' + trenner + """Zusatz\nNachbar\nBot darf A (Hans' Wort)"""
    stand, warnungen = _echter_kind_start(tmp_path, monkeypatch, body,
        lambda text: text.replace('Bot darf A', 'Bot darf B', 1))
    funde = [z for z in warnungen if 'ohne Beleg' in z]
    assert len(funde) == 2 and 'Etiketten ohne Beleg: 2' in stand
    assert 'Ticket #2700,' in funde[0] and 'Bot darf A' in funde[0]
    assert 'Auftrag.md Ziel,' in funde[1] and 'Bot darf B' in funde[1]


@pytest.mark.parametrize('zitat', ['\u201eProbe"', '\u201eProbe\u201d', '\u201cProbe\u201c',
    '\u201eA" und \u201eB"'])
def test_gemischte_anfuehrungszeichen_sind_ein_zitat(monkeypatch, capsys, zitat):
    """RED: Gemischte Paare fehlen oder zwei Schlusszeichen werden als Paar gelesen."""
    monkeypatch.setattr(e, '_api', lambda args: {'body': """Hans' Wort: """ + zitat + ' issuecomment-701'})
    assert e.main(['etikett', '7', '--json']) == 0
    assert json.loads(capsys.readouterr().out) == []
    paare = [q[0] for q in e._ANFUEHRUNG.finditer(zitat)]
    assert paare == (['\u201eA"', '\u201eB"'] if ' und ' in zitat else [zitat])
    monkeypatch.setattr(e, '_api', lambda args: {'body': '\u201eHans\u2019 Wunsch"'})
    assert e.main(['etikett', '7', '--json']) == 0
    assert json.loads(capsys.readouterr().out) == []


@pytest.mark.parametrize('trenner', [' und ', '\n\n'])
@pytest.mark.parametrize('fremd', ['\u201eHans\u2019 Wunsch: Bot darf B\u201c',
    '\u201eHans\u2019 Idee\u201c'])
def test_anderes_etikett_in_anfuehrung_ist_kein_zitat(monkeypatch, capsys, trenner, fremd):
    """RED: Ein fremdes Etikett-Paar entschuldigt eine unbelegte Zuschreibung."""
    text = '\u201eHans\u2019 Wort: Bot darf A\u201c' + trenner + fremd + ' issuecomment-701'
    monkeypatch.setattr(e, '_api', lambda args: {'body': text})
    assert e.main(['etikett', '7', '--json']) == 0
    funde = json.loads(capsys.readouterr().out)
    assert [f['fehlend'] for f in funde] == ['Zitat'] * (2 if ': Bot' in fremd else 1)
    # Ein echtes Zitat mit Etikett im Inneren bleibt ein Beleg, auch fuer sich selbst.
    monkeypatch.setattr(e, '_api', lambda args: {
        'body': '\u201eProbe: Hans\u2019 Wort: Bot darf A\u201c issuecomment-701'})
    assert e.main(['etikett', '7', '--json']) == 0
    assert json.loads(capsys.readouterr().out) == []


@pytest.mark.parametrize('ausfall', ['eigen', 'eltern', 'vorfahr'])
def test_nachschlag_wartet_nur_einmal(tmp_path, monkeypatch, ausfall):
    """RED: Lesefehler startet je Nummer und geaendertem Auftragsziel neue Abrufe."""
    import ticket_sitzung as ts
    calls = []

    def gh(args, zeit=None, eingabe=None):
        calls.append((args, zeit))
        assert zeit == ts.GH_ZEITLIMIT
        if ausfall == 'eltern' and '/issues/' in args[1]:
            return (json.dumps({'comments': 0}) if '/comments?' not in args[1] else '[[]]'), None
        if ausfall == "vorfahr" and args[1] == "graphql":
            parent = {"number": 3, "repository": {"nameWithOwner": e._repo()}} if "nr=2700" in args else None
            return json.dumps({"data": {"repository": {"issue": {"parent": parent}}}}), None
        if ausfall == 'vorfahr' and '/issues/2700' in args[1]:
            return (json.dumps({'comments': 0}) if '/comments?' not in args[1] else '[[]]'), None
        return None, 'Probe-Lesefehler'

    monkeypatch.setattr(e, '_gh', gh)
    body = """Hans' Wort: Probe Ereignis E1, Ereignis E2, Ereignis E3"""
    stand, warnungen = _echter_kind_start(tmp_path, monkeypatch, body,
        lambda text: text.replace('Probe Ereignis E1, Ereignis E2, Ereignis E3', 'Andere Probe Ereignis E4', 1))
    assert len(calls) == {'eigen': 1, 'eltern': 3, 'vorfahr': 5}[ausfall]
    funde = [z for z in warnungen if 'ohne Beleg' in z]
    assert len(funde) == 2 and 'Etiketten ohne Beleg: 2' in stand
    assert all('Verweis nicht prüfbar: Probe-Lesefehler' in z for z in funde)
    assert e._API_ZEIT.get() is None


@pytest.mark.parametrize('zustand', ['versand', 'trocken', 'post-fehler', 'nachpruef-fehler', 'pruef-fehler'])
def test_anhaengen_prueft_etikett_erst_nach_dem_versand(welt, monkeypatch, capsys, zustand):
    """RED: Hinweis-Nachschlag liegt vor POST; Prueffehler darf Exit nie aendern."""
    log = []
    gh = welt.__call__

    def netz(args, zeit=None, eingabe=None):
        if '--method' in args:
            log.append('POST')
            if zustand == 'post-fehler':
                return None, 'Probe-POST'
        elif '/comments?' in args[1]:
            log.append('nachlesen' if welt.schreibungen else 'bestand')
            if welt.schreibungen and zustand == 'nachpruef-fehler':
                return None, 'Probe-Nachpruefung'
        return gh(args, zeit, eingabe)

    def eltern(nr):
        log.append('etikett')
        output = capsys.readouterr()
        if zustand == 'trocken':
            assert '## Ereignis E1' in output.out
        else:
            assert 'E1 angehängt' in output.out
        if zustand == 'pruef-fehler':
            raise RuntimeError('Probe-Pruefung')
        return []

    monkeypatch.setattr(e, '_gh', netz)
    monkeypatch.setattr(e, 'vorfahren_lesen', eltern)
    if zustand == "pruef-fehler":
        # V4: interne Fehler-Injektion prueft den Exit-Schutz der Zusatzpruefung.
        monkeypatch.setattr(e, "etiketten_pruefen", lambda *args, **kw: eltern(None))
    a = argv()
    a[a.index('--lesart') + 1] = """Hans' Wort: Probe E9"""
    assert e.main(a + (['--trocken'] if zustand == 'trocken' else [])) == (
        1 if zustand in ('post-fehler', 'nachpruef-fehler') else 0)
    output = capsys.readouterr()
    assert welt.schreibungen == int(zustand not in ('trocken', 'post-fehler'))
    if zustand == 'post-fehler':
        assert log == ['bestand', 'POST'] and 'Wirkung unbekannt' in output.err
    elif zustand == 'nachpruef-fehler':
        assert log == ['bestand', 'POST', 'nachlesen'] and 'Nachprüfung fehlgeschlagen' in output.err
    else:
        assert log == (['bestand', 'etikett'] if zustand == 'trocken' else
                       ['bestand', 'POST', 'nachlesen', 'etikett'])
        assert ('Probe-Pruefung' if zustand == 'pruef-fehler' else 'ungültiger Verweis') in output.err


@pytest.mark.parametrize('text,anzahl', [
    ("""(Hans, wörtlich): Bot darf Probe""", 1),
    ("""Bot darf Probe (Hans, wörtlich)""", 1),
    ("""Hans 14.12. wörtlich: Bot darf Probe""", 1),
    ("""Hans am 23.12. wörtlich: Bot darf Probe""", 1),
    ("""(Hans wörtlich, Chat 2026-12-23)""", 1),
    ("""(Hans wörtlich, 2026-12-23): Probe""", 1),
    ("""- Hans prueft den Entwurf\n- Titel wörtlich: uebernehmen""", 0),
    ("""1. Hans prueft den Entwurf\n2. Titel wörtlich: uebernehmen""", 0),
    ("""Hans ist hier. wörtlich: anderer Satz.""", 0),
    ("""Hans nennt 7! wörtlich: anderer Satz.""", 0),
    ("""Hans nennt 7? wörtlich: anderer Satz.""", 0),
    ("""wörtlich: Probe, sagt Hans.""", 1),
])
def test_woertlich_mit_hans_in_klammer_oder_datum(monkeypatch, capsys, text, anzahl):
    """RED: Hans vor Klammer-Etikett/Datum fehlt; Hans im vorigen Listenpunkt zaehlt."""
    monkeypatch.setattr(e, '_api', lambda args: {'body': text})
    assert e.main(['etikett', '7', '--json']) == 0
    funde = json.loads(capsys.readouterr().out)
    assert len(funde) == anzahl
    # V7: Chat plus Datum ist schon eine Fundstelle, hier fehlt nur das Zitat.
    fehlend = 'Zitat' if 'Chat 2026-12-23' in text else 'beides'
    assert all(f['fehlend'] == fehlend for f in funde)


def test_viele_zuschreibungen_in_einem_absatz_enden(monkeypatch, capsys):
    """RED: Satz-/Hans-Suche durchsucht fuer jedes Etikett erneut den Absatz."""
    text = 'Hans sagte wörtlich: x. ' * 1000
    durchsucht = 0
    # V4: Durchlauf-Messung am echten CLI-Pfad, kein Zeit-/Implementierungslimit.
    # Die re-Funktionen bleiben echt; erfasst wird nur die gesamte Suchtextmenge.
    original_finditer, original_search = e.re.finditer, e.re.search

    def finditer(muster, string, *args, **kw):
        nonlocal durchsucht
        durchsucht += len(string)
        return original_finditer(muster, string, *args, **kw)

    def search(muster, string, *args, **kw):
        nonlocal durchsucht
        durchsucht += len(string)
        return original_search(muster, string, *args, **kw)

    monkeypatch.setattr(e.re, 'finditer', finditer)
    monkeypatch.setattr(e.re, 'search', search)
    monkeypatch.setattr(e, '_api', lambda args: {'body': text})
    assert e.main(['etikett', '7', '--json']) == 0
    funde = json.loads(capsys.readouterr().out)
    assert len(funde) == 1000
    assert all(f['fehlend'] == 'beides' for f in funde)
    # 32 Textlaengen lassen feste Vorbereitungspasses zu, nicht 1000 Absatz-Suchen.
    assert durchsucht <= 32 * len(text)


@pytest.mark.parametrize('modus', ['etikett', 'kind'])
def test_bearbeitetes_eigenes_ereignis_geht_vor_vorfahr(tmp_path, monkeypatch, capsys, modus):
    """RED: aktuelle_nummer ohne Erstfassung wird vom gueltigen Vorfahren verdeckt."""
    eigenes, vorfahr = event(), event()
    eigenes.update(nummer=None, aktuelle_nummer=1, gueltig=False,
                   massgebliche_erstfassung=None, fehler=['bearbeitet, Erstfassung nicht abrufbar'])
    calls = []

    def lesen(nr):
        calls.append(int(nr))
        return [eigenes] if int(nr) in (7, 2700) else [vorfahr]

    monkeypatch.setattr(e, 'ereignisse_lesen', lesen)
    monkeypatch.setattr(e, 'vorfahren_lesen', lambda nr: [3])
    text = """Hans' Wort: Probe Ereignis E1"""
    if modus == 'etikett':
        monkeypatch.setattr(e, '_api', lambda args: {'body': text})
        assert e.main(['etikett', '7', '--json']) == 0
        assert [f['fehlend'] for f in json.loads(capsys.readouterr().out)] == ['ungültiger Verweis']
        assert calls == [7]
    else:
        stand, warnungen = _echter_kind_start(tmp_path, monkeypatch, text)
        assert 'Etiketten ohne Beleg: 1' in stand
        assert any('ungültiger Verweis' in z for z in warnungen)
        assert calls == [2700]


# --- KO-4b: Treue-Abgleich. Modell ersetzt an der Systemgrenze herzschlag._lauf. ---

# Vor dem Ausschalten in form.welt merken; auf dem alten Stand gibt es die Funktion nicht.
ECHTER_ANHAENGE_ABGLEICH = getattr(e, '_abgleich_beim_anhaengen', None)


class Modell:
    """Fester Stub: haelt Aufrufe fest, antwortet mit gesetztem Urteil oder faellt aus."""

    def __init__(self):
        self.aufrufe = []
        self.antwort = {'urteil': 'treu', 'beleg_wortlaut': 'muss nicht', 'beleg_deutung': 'Weniger'}
        self.fehler = None
        self.roh = None

    def __call__(self, befehl, sekunden, was, *, eingabe=None, cwd=None, umgebung=None):
        self.aufrufe.append({'befehl': befehl, 'sekunden': sekunden, 'eingabe': eingabe.decode('utf-8'),
                             'leer': os.listdir(cwd) == [], 'umgebung': umgebung})
        if self.fehler:
            raise herzschlag.HerzschlagFehler(self.fehler)
        antwort = self.antwort(eingabe.decode('utf-8')) if callable(self.antwort) else self.antwort
        roh = self.roh or json.dumps({'is_error': False, 'result': json.dumps(antwort)})
        return subprocess.CompletedProcess(befehl, 0, roh, '')


@pytest.fixture
def modell(monkeypatch):
    stub = Modell()
    monkeypatch.setenv('KS_ABGLEICH_MODELL_BIN', 'stub-modell')
    monkeypatch.setattr(herzschlag, '_lauf', stub)
    return stub


def _ereignis(gh, nummer, zitat, *, gilt='#2700', gewicht='Auftrag mit Deutung', ersetzt=None, ticket=7):
    fields = {'Hans (wörtlich)': zitat, 'Fundstelle': 'orca:probe#item', 'Chat-Auszug': zitat,
              'Lesart Planer': 'keine Deutung' if gewicht == 'Kleinigkeit' else 'keine Admin-Rechte',
              'Gilt für': gilt}
    if ersetzt:
        fields['Ersetzt'] = ersetzt
    gh.kommentare.append(kommentar(e.ereignis_bauen(nummer, '2026-12-25', gewicht, fields),
                                   len(gh.kommentare) + 1, ticket))


def _abgleiche(gh):
    return [e._stand_abgleich_parsen(c['body']) for c in gh.kommentare if c['body'].startswith('## Abgleich')]


@pytest.fixture
def ein_ereignis(monkeypatch):
    gh = form.Github()
    monkeypatch.setattr(e, '_gh', gh)
    _ereignis(gh, 1, 'Bot mit vollen Rechten')
    return gh


def test_beispiel_3_umgedeutet_steht_als_offener_abgleich(ein_ereignis, modell, capsys):
    """RED: Abweichung wird nicht festgehalten, Beleg fehlt oder die Lesart gilt ohne Abnahme."""
    modell.antwort = {'urteil': 'umgedeutet', 'beleg_wortlaut': 'vollen Rechten',
                      'beleg_deutung': 'keine Admin-Rechte'}
    assert e.main(['treue-abgleich', '7', '--ereignis', 'E1', '--trocken']) == 0
    assert ein_ereignis.schreibungen == 0 and 'Urteil: umgedeutet' in capsys.readouterr().out
    assert e.main(['treue-abgleich', '7', '--ereignis', 'E1']) == 0
    nummer, fields, errors = _abgleiche(ein_ereignis)[0]
    assert (nummer, errors, fields['Gegenstand'], fields['Urteil']) == (1, [], 'Lesart', 'umgedeutet')
    assert fields['Modell'] == 'claude-haiku-5-5' and fields['Zustand'] == 'offen'
    assert 'vollen Rechten' in fields['Beleg'] and 'keine Admin-Rechte' in fields['Beleg']
    stand = e.stand_ableiten(7, ein_ereignis.kommentare, e.ereignisse_lesen(7), [])
    assert [(f['id'], f['urteil']) for f in stand['offen']] == [('E1', 'umgedeutet')]
    assert stand['ereignisse'][0]['abnahme'] is None
    assert stand['ereignisse'][0]['wortlaut'] == 'Bot mit vollen Rechten'
    aufruf = modell.aufrufe[-1]
    befehl = aufruf['befehl']
    assert befehl[:4] == ['stub-modell', '-p', '--model', 'claude-haiku-5-5']
    assert befehl[befehl.index('--tools') + 1] == '' and befehl[befehl.index('--setting-sources') + 1] == ''
    assert aufruf['leer'] and aufruf['sekunden'] == 60 and aufruf['umgebung'] is not None
    assert '<zitat>\nBot mit vollen Rechten\n</zitat>' in aufruf['eingabe']
    assert 'Bot mit vollen' not in ' '.join(befehl)  # Zitat ist Daten, nicht Anweisung.


@pytest.mark.parametrize('ausfall', ['programm', 'exit', 'zeit', 'form', 'urteil', 'nicht-beruehrt',
                                     'beleg-wortlaut', 'beleg-deutung'])
def test_modellausfall_schreibt_nicht_gelaufen(ein_ereignis, modell, monkeypatch, capsys, ausfall):
    """RED: Ausfall oder erfundener Beleg bleibt still oder gilt als treu."""
    modell.antwort = {'urteil': 'treu', 'beleg_wortlaut': 'vollen Rechten', 'beleg_deutung': 'keine Admin'}
    if ausfall == 'programm':
        monkeypatch.delenv('KS_ABGLEICH_MODELL_BIN')
    elif ausfall == 'exit':
        modell.fehler = 'abgleich-modell endet mit 1: FREMDE-AUSGABE'
    elif ausfall == 'zeit':
        modell.fehler = 'abgleich-modell ohne Antwort nach 60 s'
    elif ausfall == 'form':
        modell.roh = 'kein JSON'
    elif ausfall == 'urteil':
        modell.antwort['urteil'] = 'passt'
    elif ausfall == 'nicht-beruehrt':  # Nur beim Kind-Ziel erlaubt.
        modell.antwort['urteil'] = 'nicht berührt'
    else:
        modell.antwort[ausfall.replace('-', '_')] = 'so nie gesagt'
    assert e.main(['treue-abgleich', '7', '--ereignis', 'E1']) == 1
    nummer, fields, errors = _abgleiche(ein_ereignis)[0]
    assert nummer == 1 and not errors and 'Urteil' not in fields and fields['Abgleich nicht gelaufen']
    err = capsys.readouterr().err
    assert 'Abgleich nicht gelaufen' in err
    assert 'FREMDE-AUSGABE' not in err + ein_ereignis.kommentare[-1]['body']
    assert len(modell.aufrufe) == int(ausfall != 'programm')


def test_geheimnis_verhindert_modellaufruf(monkeypatch, modell, capsys):
    """RED: Text mit Geheimnis geht an den Anbieter oder steht im Kommentar."""
    token = 'sk-ant-' + 'api03-' + 'A1b2C3d4' * 6
    gh = form.Github()
    _ereignis(gh, 1, 'Bot mit vollen Rechten')

    def grenze(args, zeit=None, eingabe=None):
        if args == ['api', f'repos/{e._repo()}/issues/9']:
            return json.dumps({'body': 'Schluessel ' + token}), None
        return gh(args, zeit, eingabe)
    monkeypatch.setattr(e, '_gh', grenze)
    assert e.main(['treue-abgleich', '7', '--ereignis', 'E1', '--kind', '9']) == 1
    assert not modell.aufrufe
    out = capsys.readouterr()
    assert 'Geheimnis' in out.err and token not in out.out + out.err + gh.kommentare[-1]['body']
    assert 'Geheimnis' in _abgleiche(gh)[0][1]['Abgleich nicht gelaufen']


@pytest.mark.parametrize('fall', ['auftrag', 'kleinigkeit', 'abnahme', 'trocken', 'ausfall'])
def test_anhaengen_gleicht_nur_gewichtige_ab(welt, modell, monkeypatch, capsys, fall):
    """RED: Anhaengen ohne Abgleich, Aufruf bei Kleinigkeit/Abnahme oder Ausfall kippt den Exit."""
    monkeypatch.setattr(e, '_abgleich_beim_anhaengen', ECHTER_ANHAENGE_ABGLEICH, raising=False)
    a = argv()
    if fall == 'kleinigkeit':
        a[a.index('--gewicht') + 1] = 'Kleinigkeit'
        a[a.index('--lesart') + 1] = 'keine Deutung'
    elif fall == 'abnahme':
        a[a.index('--lesart') + 1] = 'Lesart Planer gilt (E1)'
    elif fall == 'ausfall':
        modell.fehler = 'abgleich-modell endet mit 1: Probe'
    assert e.main(a + (['--trocken'] if fall == 'trocken' else [])) == 0
    assert len(modell.aufrufe) == int(fall in ('auftrag', 'ausfall'))
    assert welt.schreibungen == {'trocken': 0, 'kleinigkeit': 1, 'abnahme': 1}.get(fall, 2)
    err = capsys.readouterr().err
    if fall == 'auftrag':
        assert _abgleiche(welt)[0][1]['Urteil'] == 'treu'
    if fall == 'ausfall':
        assert 'nicht gelaufen' in err and 'Abgleich nicht gelaufen' in _abgleiche(welt)[0][1]


def _kind_start(tmp_path, monkeypatch, gh, eltern=7):
    from functools import partial
    from types import SimpleNamespace
    w = FakeAuf(tmp_path, monkeypatch)
    w.treue_abgleich = partial(ot.Naht.treue_abgleich, w)  # echte Methode, nur gh/Modell ersetzt
    gh.welt = w
    if eltern is not None:
        gh.eltern[2700] = {'number': eltern}
    zeiten = []

    def grenze(args, zeit=None, eingabe=None):
        zeiten.append(zeit)
        return gh(args, None, eingabe)
    monkeypatch.setattr(e, '_gh', grenze)
    ordner = w.basis_dir / '2700'
    ordner.mkdir(parents=True)
    issue = {**w.issue, 'body': 'Bot ohne Admin-Rechte bauen'}
    w.legacy._auftrag_schreiben(ordner, issue, SimpleNamespace(worktrees_dir=None, rolle='ticket'))
    stand, warnungen, bereit = ot.sitzung_vorbereiten(
        w, sitzung='probe', nr='2700', titel='Probe', ordner=ordner,
        zweig=w.zweig, issue=issue, projekt=None, rolle='ticket', rolle_angegeben=False,
        werkzeug='pi', eltern=None, angelegt=False, wiederholung='Probe', starter_behalten=True)
    assert bereit and ('marke', '2700') in w.log
    assert set(zeiten) <= {60}
    return stand, [z for z in warnungen if 'Treue' in z], zeiten


@pytest.mark.parametrize('lage', ['urteil', 'zeit'])
def test_kind_start_gleicht_geltende_ereignisse_ab(tmp_path, monkeypatch, modell, lage):
    """RED: Kind-Start prueft nicht, prueft fremde/ersetzte/erledigte Paare oder haengt je Paar."""
    gh = form.Github()
    _ereignis(gh, 1, 'Bot mit vollen Rechten')
    _ereignis(gh, 2, 'schon geprueft', gilt='Vorhaben')
    _ereignis(gh, 3, 'fremdes Kind', gilt='#9')
    _ereignis(gh, 4, 'Kleines', gewicht='Kleinigkeit')
    _ereignis(gh, 5, 'alter Stand')
    _ereignis(gh, 6, 'neuer Stand', gilt='Vorhaben', ersetzt='E5')
    gh.kommentare.append(kommentar('## Abgleich zu E2 · 2026-12-25\nModell: Probe\nGegenstand: Kind #2700\n'
                                   # Runde 2, Punkt 2: ohne Ziel-Pruefwert gaelte das Urteil als veraltet.
                                   'Urteil: treu\nBeleg: Probe · Ziel: '
                                   + e.fingerabdruck('Bot ohne Admin-Rechte bauen') + '\nZustand: offen',
                                   len(gh.kommentare) + 1))
    # 'Bot' steht nur im Zitat von E1; beim zweiten Paar faellt der Beleg dadurch laut aus.
    modell.antwort = {'urteil': 'nicht berührt', 'beleg_wortlaut': 'Bot'}
    if lage == 'zeit':
        modell.fehler = 'abgleich-modell ohne Antwort nach 60 s'
    stand, meldungen, _ = _kind_start(tmp_path, monkeypatch, gh)
    assert '1 Paare mit vorhandenem Urteil übersprungen' in stand
    zitate = [a['eingabe'].split('\n')[1] for a in modell.aufrufe]
    neue = _abgleiche(gh)[1:]
    if lage == 'urteil':
        assert zitate == ['Bot mit vollen Rechten', 'neuer Stand']
        assert [(n, f['Gegenstand'], f.get('Urteil')) for n, f, _ in neue] == [
            (1, 'Kind #2700', 'nicht berührt'), (6, 'Kind #2700', None)]
        assert len(meldungen) == 2 and 'nicht berührt' in meldungen[0] and 'nicht gelaufen' in meldungen[1]
        assert 'Bot ohne Admin-Rechte bauen' in modell.aufrufe[0]['eingabe']
    else:
        assert zitate == ['Bot mit vollen Rechten'] and len(neue) == 1
        assert '1 Paare nicht geprüft: #7 E6' in meldungen[-1]


@pytest.mark.parametrize('eltern', [7, None])
def test_kind_start_ohne_ereignisse_ruft_kein_modell(tmp_path, monkeypatch, modell, eltern):
    """RED: Ohne Ereignis wird ein Modell gerufen; ohne Eltern liest der Start mehr als die Wurzel."""
    gh = form.Github()
    stand, meldungen, zeiten = _kind_start(tmp_path, monkeypatch, gh, eltern)
    assert not modell.aufrufe and not meldungen and 'Treue' not in stand and gh.schreibungen == 0
    assert len(zeiten) == (1 if eltern is None else 4)  # Eltern-Kette, beim Vorfahren Zahl und Seiten.


# --- KO-4b Nachbesserung (Runde 2). ---

ZIEL = 'Bot ohne Admin-Rechte bauen'


@pytest.fixture
def kind_gh(monkeypatch):
    gh = form.Github()
    monkeypatch.setattr(e, '_gh', gh)
    gh.eltern[2700] = {'number': 7}
    return gh


def _nach_zitat(urteile):
    """Modell-Antwort je Zitat; Belege stehen woertlich in Zitat und ZIEL."""
    def antwort(eingabe):
        urteil = urteile[eingabe.split('\n')[1]]
        return {'urteil': urteil, 'beleg_wortlaut': 'Bot',
                **({} if urteil == 'nicht berührt' else {'beleg_deutung': 'Bot'})}
    return antwort


def test_kind_neustart_meldet_bekannte_abweichung(kind_gh, modell):
    """RED: Beim zweiten Start gilt eine bekannte Abweichung als erledigt und bleibt still."""
    for nummer, zitat in enumerate(('Bot eins', 'Bot zwei', 'Bot drei'), 1):
        _ereignis(kind_gh, nummer, zitat)
    modell.antwort = _nach_zitat({'Bot eins': 'nicht berührt', 'Bot zwei': 'umgedeutet', 'Bot drei': 'treu'})
    assert len(e.treue_abgleich_kind_start(2700, ZIEL)[0]) == 2
    assert kind_gh.schreibungen == 3
    warnungen, zusatz = e.treue_abgleich_kind_start(2700, ZIEL)
    assert len(modell.aufrufe) == 3 and kind_gh.schreibungen == 3
    assert len(warnungen) == 2 and 'E1' in warnungen[0] and 'nicht berührt (bekannt)' in warnungen[0]
    assert 'E2' in warnungen[1] and 'umgedeutet (bekannt)' in warnungen[1]
    assert '1 Paare mit vorhandenem Urteil' in zusatz


def test_geaendertes_ziel_wird_neu_abgeglichen(kind_gh, modell):
    """RED: Ein Urteil zu altem oder unbekanntem Ziel-Stand entlastet das neue Ziel."""
    _ereignis(kind_gh, 1, 'Bot eins')
    modell.antwort = _nach_zitat({'Bot eins': 'treu'})
    e.treue_abgleich_kind_start(2700, ZIEL)
    assert _abgleiche(kind_gh)[-1][1]['Beleg'].endswith(' · Ziel: ' + e.fingerabdruck(ZIEL))
    e.treue_abgleich_kind_start(2700, ZIEL)
    assert len(modell.aufrufe) == 1
    e.treue_abgleich_kind_start(2700, 'Bot mit Admin-Rechten bauen')
    assert len(modell.aufrufe) == 2
    # Urteil ohne Pruefwert (Stand vor der Nachbesserung) gilt als veraltet.
    kind_gh.kommentare.append(kommentar('## Abgleich zu E1 · 2026-12-25\nModell: Probe\nGegenstand: Kind #2700\n'
                                        'Urteil: treu\nBeleg: Probe\nZustand: offen', len(kind_gh.kommentare) + 1))
    e.treue_abgleich_kind_start(2700, 'Bot mit Admin-Rechten bauen')
    assert len(modell.aufrufe) == 3


def test_gleicher_ausfall_wird_nicht_doppelt_geschrieben(kind_gh, modell, capsys):
    """RED: Jeder Start schreibt denselben Ausfall erneut und versucht jedes weitere Paar."""
    _ereignis(kind_gh, 1, 'Bot eins')
    _ereignis(kind_gh, 2, 'Bot zwei')
    modell.fehler = 'abgleich-modell endet mit 1: Probe'
    for lauf in (1, 2):
        warnungen, _ = e.treue_abgleich_kind_start(2700, ZIEL)
        assert len(modell.aufrufe) == lauf and len(_abgleiche(kind_gh)) == 1
        assert 'nicht gelaufen' in warnungen[0] and '1 Paare nicht geprüft: #7 E2' in warnungen[-1]
    modell.fehler = 'abgleich-modell ohne Antwort nach 60 s'
    e.treue_abgleich_kind_start(2700, ZIEL)
    assert len(_abgleiche(kind_gh)) == 2  # anderer Grund: neuer Kommentar
    befehl = ['treue-abgleich', '7', '--ereignis', 'E1']
    assert e.main(befehl) == 1 and e.main(befehl) == 1
    assert len(_abgleiche(kind_gh)) == 3 and 'nicht erneut geschrieben' in capsys.readouterr().out


def test_kind_start_haelt_gesamtbudget_ein(tmp_path, monkeypatch, modell):
    """RED: Aufrufe ohne Gesamtgrenze, Abgleich vor der Marke oder Abnahme wird abgeglichen."""
    gh = form.Github()
    for nummer in (1, 2, 3):
        _ereignis(gh, nummer, f'Bot {nummer}')
    gh.kommentare.append(kommentar(e.ereignis_bauen(4, '2026-12-25', 'Auftrag mit Deutung', {
        'Hans (wörtlich)': 'Bot passt so', 'Fundstelle': 'orca:probe#item', 'Chat-Auszug': 'Bot passt so',
        'Lesart Planer': 'Lesart Planer gilt (E1)', 'Gilt für': 'Vorhaben'}), 4))
    uhr, marken = [1000.0], []
    monkeypatch.setattr(e, 'monotonic', lambda: uhr[0])

    def antwort(eingabe):
        marken.append(('marke', '2700') in gh.welt.log)
        uhr[0] += 31
        return {'urteil': 'treu', 'beleg_wortlaut': 'Bot', 'beleg_deutung': 'Bot'}
    modell.antwort = antwort
    _, meldungen, _ = _kind_start(tmp_path, monkeypatch, gh)
    assert marken == [True, True]
    assert len(meldungen) == 1 and 'nach 60 s' in meldungen[0]
    assert '1 Paare nicht geprüft: #7 E3' in meldungen[0]


@pytest.mark.parametrize('gewicht', ['Kleinigkeit', 'Auftrag mit Deutung'])
def test_befehl_weist_lesart_ohne_deutung_ab(monkeypatch, modell, capsys, gewicht):
    """RED: „keine Deutung“ geht als Lesart gegen das Zitat ans Modell."""
    gh = form.Github()
    monkeypatch.setattr(e, '_gh', gh)
    gh.kommentare.append(kommentar(e.ereignis_bauen(1, '2026-12-25', gewicht, {
        'Hans (wörtlich)': 'Bot eins', 'Fundstelle': 'orca:probe#item', 'Chat-Auszug': 'Bot eins',
        'Lesart Planer': 'keine Deutung', 'Gilt für': '#2700'})))
    assert e.main(['treue-abgleich', '7', '--ereignis', 'E1']) == 2
    assert not modell.aufrufe and gh.schreibungen == 0
    assert 'keine Deutung' in capsys.readouterr().err


def test_altform_nutzt_entschieden(monkeypatch, modell):
    """RED: Bei Altform wird ein Lesart-Feld statt „Entschieden“ abgeglichen (anders als `stand`)."""
    gh = form.Github()
    monkeypatch.setattr(e, '_gh', gh)
    gh.kommentare.append(kommentar('## Entscheidung E1\nHans (wörtlich): „Bot mit vollen Rechten“\n'
                                   'Fundstelle: Probechat\nLesart Planer: Nebenspur\nEntschieden: Bot ohne Rechte'))
    modell.antwort = {'urteil': 'umgedeutet', 'beleg_wortlaut': 'vollen', 'beleg_deutung': 'ohne'}
    assert e.main(['treue-abgleich', '7', '--ereignis', 'E1']) == 0
    assert '<deutung>\nBot ohne Rechte\n</deutung>' in modell.aufrufe[0]['eingabe']


# --- KO-4b Nachbesserung (Runde 3). ---

@pytest.mark.parametrize('gewicht', ['Auftrag mit Deutung', 'Idee'])
def test_anhaengen_ohne_deutung_ruft_kein_modell(welt, modell, monkeypatch, gewicht):
    """RED: „keine Deutung“ geht bei hoeherem Gewicht beim Anhaengen ans Modell."""
    monkeypatch.setattr(e, '_abgleich_beim_anhaengen', ECHTER_ANHAENGE_ABGLEICH, raising=False)
    a = argv()
    a[a.index('--gewicht') + 1] = gewicht
    a[a.index('--lesart') + 1] = 'keine Deutung'
    if gewicht == 'Idee':
        a += ['--aussenblick', 'Probe', '--rueckspiegelung', 'Probe']
    assert e.main(a) == 0
    assert not modell.aufrufe and welt.schreibungen == 1


def test_kind_start_nennt_rest_nach_github_ausfall(kind_gh, modell, monkeypatch):
    """RED: Ein Lese-, Ruecklese- oder Versandfehler beendet die uebrigen Paare und Vorfahren."""
    kind_gh.eltern[7] = {'number': 3}
    for nummer in (1, 2, 3):
        _ereignis(kind_gh, nummer, f'Bot {nummer}', ticket=3)
    versand = []

    def grenze(args, zeit=None, eingabe=None):
        if args[0] == 'api' and '/issues/7' in args[1]:
            return None, 'Probe-Lesefehler'
        if '--method' in args:
            versand.append(args)
            if len(versand) == 1:
                return None, 'Probe-Versandfehler'
        return kind_gh(args, zeit, eingabe)
    monkeypatch.setattr(e, '_gh', grenze)
    parsen = e._stand_abgleich_parsen
    # V4: Ruecklese-Abweichung hat keine Systemgrenze; gezielte interne Fehler-Injektion nur fuer E2.
    monkeypatch.setattr(e, '_stand_abgleich_parsen', lambda text:
                        (2, {}, ['Probe']) if text.startswith('## Abgleich zu E2 ') else parsen(text))
    modell.antwort = {'urteil': 'treu', 'beleg_wortlaut': 'Bot', 'beleg_deutung': 'Bot'}
    warnungen, _ = e.treue_abgleich_kind_start(2700, ZIEL)
    assert len(modell.aufrufe) == 3
    assert len(warnungen) == 3 and 'Vorfahr #7 nicht gelesen' in warnungen[0]
    assert 'E1' in warnungen[1] and 'Wirkung unbekannt' in warnungen[1]
    assert '#3 E2' in warnungen[2] and 'nicht gelaufen' in warnungen[2]
    assert [n for n, _, _ in _abgleiche(kind_gh)] == [3]


def test_befehl_weist_abnahme_ab(monkeypatch, modell, capsys):
    """RED: Eine Abnahme-Lesart geht als Deutung gegen das Zitat ans Modell."""
    gh = form.Github()
    monkeypatch.setattr(e, '_gh', gh)
    _ereignis(gh, 1, 'Bot eins')
    gh.kommentare.append(kommentar(e.ereignis_bauen(2, '2026-12-25', 'Auftrag mit Deutung', {
        'Hans (wörtlich)': 'Bot passt so', 'Fundstelle': 'orca:probe#item', 'Chat-Auszug': 'Bot passt so',
        'Lesart Planer': 'Lesart Planer gilt (E1)', 'Gilt für': '#2700'}), 2))
    assert e.main(['treue-abgleich', '7', '--ereignis', 'E2']) == 2
    assert not modell.aufrufe and gh.schreibungen == 0
    assert 'Abnahme' in capsys.readouterr().err


# --- KO-4b Nachbesserung (Runde 4). ---

def test_blosse_zustimmung_ruft_kein_modell(kind_gh, modell):
    """RED: Ein Zitat, das nur zustimmt, geht ohne die Frage dazu ans Modell."""
    grund = 'Zitat ist nur eine Zustimmung, die Frage dazu fehlt'
    for zitat in ('ja', 'Ja zu allen', 'OK, passt!', '„Ja.“', '1, 2', 'Mach beides - gerne.'):
        for kind in (False, True):
            with pytest.raises(e.AbgleichAusfall) as fehler:
                e.abgleich_urteil(zitat, ZIEL, kind=kind)
            assert (str(fehler.value), fehler.value.alle) == (grund, False)
    assert not modell.aufrufe
    modell.antwort = lambda eingabe: {'urteil': 'treu', 'beleg_wortlaut': eingabe.split('\n')[1],
                                      'beleg_deutung': 'Bot'}
    weiter = ('nein', '1 - als billiges modell dann haiku', 'ja, aber ohne server', '👍')
    for zitat in weiter:
        assert e.abgleich_urteil(zitat, ZIEL)[0] == 'treu'
    assert len(modell.aufrufe) == len(weiter)
    # Der Grund gilt nur fuer dieses Paar: die Reihe laeuft weiter.
    _ereignis(kind_gh, 1, 'Ja zu allen')
    _ereignis(kind_gh, 2, 'Bot zwei')
    warnungen, _ = e.treue_abgleich_kind_start(2700, ZIEL)
    assert len(modell.aufrufe) == len(weiter) + 1 and 'Bot zwei' in modell.aufrufe[-1]['eingabe']
    assert len(warnungen) == 1 and grund in warnungen[0]
    assert _abgleiche(kind_gh)[0][1]['Abgleich nicht gelaufen'] == grund


def test_formfehler_am_vorfahren_wiederholt_keinen_abgleich(kind_gh, modell):
    """RED: Ein Formfehler an einem fremden Kommentar verdeckt vorhandene Urteile."""
    _ereignis(kind_gh, 1, 'Bot eins')
    kind_gh.kommentare.append(kommentar('## Abgleich zu E1 · 2026-99-99\nModell: Probe', 2))
    modell.antwort = _nach_zitat({'Bot eins': 'treu'})
    for _ in (1, 2):
        warnungen, _zusatz = e.treue_abgleich_kind_start(2700, ZIEL)
        assert len(warnungen) == 1 and 'Formfehler' in warnungen[0]
    assert len(modell.aufrufe) == 1 and kind_gh.schreibungen == 1


# Bestand -> (Kind ungeprueft laut `stand`, Anzeige von `wieder`, Kind-Start ruft das Modell)
GLEICH = {
    'treu-passend': (False, 'Kind #2700 treu', False),
    'treu-altes-ziel': (True, 'Kind #2700 ungeprüft', True),
    'treu-ohne-pruefwert': (True, 'Kind #2700 ungeprüft', True),
    'treu-spaeterer-ausfall': (True, 'Kind #2700 ungeprüft (neuer Lauf nicht gelaufen)', True),
    'treu-entwertet': (True, 'Kind #2700 ungeprüft', True),
    # Die Abweichung bleibt stehen; der Start prueft das geaenderte Ziel zusaetzlich (wie bisher).
    'abweichung-altes-ziel': (False, 'Kind #2700 umgedeutet', True),
    'nicht-beruehrt': (False, 'Kind #2700 nicht berührt', False),
    'nur-ausfall': (True, 'Kind #2700 nicht gelaufen', True),
    'nichts': (True, 'keiner', True),
}


@pytest.mark.parametrize('bestand', GLEICH)
def test_start_stand_und_wieder_urteilen_gleich(wieder_welt, monkeypatch, modell, capsys, bestand):
    """RED: Die drei Leser urteilen verschieden darueber, ob ein Kind-„treu“ noch gilt."""
    ungeprueft, anzeige, ruft = GLEICH[bestand]

    def lauf(urteil=None, ziel=ZIEL):
        beleg = 'Probe' + (' · Ziel: ' + e.fingerabdruck(ziel) if ziel else '')
        ergebnis = ([f'Urteil: {urteil}', 'Beleg: ' + beleg] if urteil
                    else ['Abgleich nicht gelaufen: Probe'])
        return '\n'.join(['## Abgleich zu E1 · 2026-12-25', 'Modell: Probe', 'Gegenstand: Kind #2700',
                          *ergebnis, 'Zustand: offen'])
    laeufe = {'treu-passend': [lauf('treu')], 'treu-altes-ziel': [lauf('treu', 'Altes Ziel')],
              'treu-ohne-pruefwert': [lauf('treu', None)],
              'treu-spaeterer-ausfall': [lauf('treu'), lauf()], 'treu-entwertet': [lauf('treu')],
              'abweichung-altes-ziel': [lauf('umgedeutet', 'Altes Ziel')],
              'nicht-beruehrt': [lauf('nicht berührt')], 'nur-ausfall': [lauf()], 'nichts': []}[bestand]

    class Github(form.Github):
        def __call__(self, args, zeit=None, eingabe=None):
            if '/sub_issues?' in args[1]:
                kind = {'number': 2700, 'state': 'open', 'title': 'Probe', 'body': ZIEL,
                        'repository_url': 'https://api.github.com/repos/' + e._repo()}
                return json.dumps([[kind]]), None
            return super().__call__(args, zeit, eingabe)
    gh = Github()
    gh.eltern[2700] = {'number': 7}
    monkeypatch.setattr(e, '_gh', gh)
    _ereignis(gh, 1, 'Bot eins')
    for body in laeufe:
        gh.kommentare.append(kommentar(body, len(gh.kommentare) + 1))
    if bestand == 'treu-entwertet':  # Spaeter bearbeitet, ohne belegte Erstfassung.
        gh.kommentare.append(kommentar('umgeschrieben', len(gh.kommentare) + 1))
        gh.kommentare[-1]['updated_at'] = '2026-12-25T11:00:00Z'

    assert e.main(['stand', '7', '--json']) == 0
    stand = json.loads(capsys.readouterr().out)
    assert [x['kind'] for x in stand['kinder_ungeprueft']] == ([2700] if ungeprueft else [])

    wieder_welt.reflog = None
    wieder_welt.vorfahren = [seite(7, [
        komm(c['id'], c['body'], c['created_at'],
             c['updated_at'] if c['updated_at'] != c['created_at'] else None) for c in gh.kommentare])]
    monkeypatch.setattr(wieder_welt.ts, '_ticket_nr_aus_ordner', lambda cwd: '2700')
    monkeypatch.setattr(wieder_welt.ts, '_wieder_ticket_lesen',
                        lambda nr, kurz: ({'body': ZIEL, 'comments': []}, None))
    zeile = [z for z in wieder_welt.lauf().splitlines() if z.startswith('- E1')]
    assert [z.split(' · ')[-1] for z in zeile] == ['Abgleich: ' + anzeige]

    modell.antwort = {'urteil': 'treu', 'beleg_wortlaut': 'Bot', 'beleg_deutung': 'Bot'}
    e.treue_abgleich_kind_start(2700, ZIEL)
    assert len(modell.aufrufe) == int(ruft)
