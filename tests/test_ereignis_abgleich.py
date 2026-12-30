"""KO-4a: erfundene Texte. Netz/Orca ausschliesslich Attrappen.
V5: Lastprobe beim Router vor Landung, hier nur beauftragte Auswahl.
"""
import json
import pytest
import ereignis as e
import orca_ticket as ot
import test_ereignis_form as form
from test_ereignis_form import argv, kommentar
from test_orca_ticket import FakeAuf

welt = form.welt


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
