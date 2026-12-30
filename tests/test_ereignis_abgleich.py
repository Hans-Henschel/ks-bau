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
        ende = text.index('## Kontext', start)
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
