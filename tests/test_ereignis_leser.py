"""KO-2: SQLite selbst gebaut, keine fremden Chat-Inhalte, keine echten Orca-Aufrufe."""
import json
import sqlite3
from time import perf_counter

import pytest
import ereignis as e


def datenbank(tmp_path, nachrichten, *, version=2):
    p = tmp_path / 'journal.db'
    with sqlite3.connect(p) as c:
        c.execute('PRAGMA user_version = %d' % version)
        c.execute('CREATE TABLE journal_items (session_id TEXT, epoch TEXT, item_id TEXT, '
                  'sequence INTEGER, sequence_index INTEGER, message_role TEXT, hidden INTEGER, payload_json TEXT)')
        for i, (item, text, zusatz) in enumerate(nachrichten):
            body = {'role': 'user', 'kind': 'message', 'blocks': [{'type': 'text', 'text': text}], **zusatz}
            c.execute('INSERT INTO journal_items VALUES (?,?,?,?,?,?,?,?)',
                      ('s1', 'epoch-1', item, i, 0, 'user', 0, json.dumps({
                          'itemId': item, 'observedAt': 1798192800000 + i, 'body': body})))
    return p


@pytest.mark.parametrize('epoch', ['epoch-1', '', '   '])
def test_echte_spaltentypen_des_journals_sind_pruefbar(tmp_path, epoch):
    """RED: Orcas Text-epoch wird trotz belegter Zeilenform abgelehnt."""
    p = datenbank(tmp_path, [('i1', 'Erfundene Probe', {})])
    with sqlite3.connect(p) as c:
        typen = {r[1]: r[2] for r in c.execute('PRAGMA table_info(journal_items)')}
        assert typen == {'session_id': 'TEXT', 'epoch': 'TEXT', 'item_id': 'TEXT',
                         'sequence': 'INTEGER', 'sequence_index': 'INTEGER',
                         'message_role': 'TEXT', 'hidden': 'INTEGER', 'payload_json': 'TEXT'}
        c.execute('UPDATE journal_items SET epoch = ?', (epoch,))
    vorher = p.read_bytes()
    r = e.journal_lesen(p, 's1')
    assert r.pruefbar is bool(epoch.strip()), r.grund
    if epoch.strip():
        assert len(r.nachrichten) == 1 and r.nachrichten[0].hans
        assert r.nachrichten[0].item_id == 'i1'
    else:
        assert not r.nachrichten and 'Zeilen-Form' in r.grund
    assert p.read_bytes() == vorher


@pytest.mark.parametrize('shortened', ['fehlt', False, True, None, 0, 'false'])
def test_rueckfall_echte_form_ohne_shortened_und_from_kopf_mit_linie(monkeypatch, shortened):
    """RED: Optionales shortened fehlt; eingerahmtes From wird als Hans gezaehlt."""
    texte = ['Erfundene Probe', '\n  ──── From: TERM_probe ────\nErfundene Probe',
             '\n -- From: TERM_probe --\nErfundene Probe',
             ' \n From: TERM_probe\nErfundene Probe',
             e.mit_absender_marke('Erfundene Probe'),
             'Erfundene Erwaehnung From: TERM_probe']
    entries = [{'kind': 'message', 'role': 'user', 'text': t} for t in texte]
    if shortened != 'fehlt':
        for entry in entries:
            entry['shortened'] = shortened
    aufrufe = []
    def orca(args):
        aufrufe.append(args)
        return 0, json.dumps({'ok': True, 'result': {'entries': entries}}), ''
    monkeypatch.setattr(e, 'orca_lauf', orca)
    r = e.zitat_rueckfall('s1')
    assert not r.pruefbar
    if shortened == 'fehlt' or shortened is False:
        assert [n.hans for n in r.nachrichten] == [True, False, False, False, False, True]
        assert len(e.zitat_suchen(r, 'Erfundene Probe')) == 1
        assert all(len(n.item_id) == 12 and n.beleg == 'eingeschränkt prüfbar'
                   for n in r.nachrichten)
    elif shortened is True:
        assert not r.nachrichten and 'eingeschränkt prüfbar' in r.grund
    else:
        assert not r.nachrichten and 'unlesbar' in r.grund
    assert aufrufe == [['agent', 'read', 's1', '--limit', '100', '--json']]


def test_rueckfall_liest_gemischte_echte_eintraege(monkeypatch):
    """RED: Werkzeug-Eintraege ohne role brechen die ganze Rueckfall-Lesung ab."""
    # Schemaquelle: Auftrag #5614, Feldmessung der Orca-Ausgabe vom 2026-12-25.
    entries = [
        {'kind': 'tool', 'name': 'probe', 'state': 'done'},
        {'kind': 'message', 'role': 'user', 'text': 'Erfundene Nutzerprobe'},
        {'kind': 'tool', 'name': 'probe', 'state': 'done', 'shortened': True},
        {'kind': 'message', 'role': 'user',
         'text': '\u2500\u2500\u2500\u2500 From: TERM_probe\nErfundene Maschinenprobe'},
        {'kind': 'message', 'role': 'system', 'text': 'Erfundene Systemprobe'},
        {'kind': 'message', 'role': 'assistant', 'text': 'Erfundene Modellprobe'},
    ]
    monkeypatch.setattr(e, 'orca_lauf', lambda args: (
        0, json.dumps({'ok': True, 'result': {'entries': entries}}), ''))
    r = e.zitat_rueckfall('s1')
    assert [n.hans for n in r.nachrichten] == [True, False]
    assert [n.text for n in r.nachrichten] == [entries[1]['text'], entries[3]['text']]
    assert not r.pruefbar and 'eingeschr\u00e4nkt pr\u00fcfbar' in r.grund
    assert all(len(n.item_id) == 12 and n.zeitpunkt
               and n.beleg == 'eingeschr\u00e4nkt pr\u00fcfbar' for n in r.nachrichten)
    # Bewusst ungueltige Formen: Pflicht-kind bzw. message-role fehlt.
    for ungueltig in ({'role': 'user', 'text': 'Erfundene Probe'},
                      {'kind': 'message', 'text': 'Erfundene Probe'}):
        entries.append(ungueltig)
        r = e.zitat_rueckfall('s1')
        assert not r.pruefbar and not r.nachrichten and 'unlesbar' in r.grund
        entries.pop()


def test_unbekannte_nachrichten_art_ist_nicht_pruefbar(tmp_path):
    """RED: Unbekanntes body.kind wird als zitierbare Hans-Nachricht akzeptiert."""
    p = datenbank(tmp_path, [('i1', 'Erfundene Probe', {}),
                            ('i2', 'Andere erfundene Probe', {'kind': 'unbekannt'})])
    r = e.journal_lesen(p, 's1')
    assert not r.pruefbar and 'Chat nicht prüfbar' in r.grund
    assert not r.nachrichten


def test_from_und_marke_sind_maschine_unmarkiert_ist_hans(tmp_path):
    """RED: Start-Auftrag oder from unter body gilt faelschlich als Hans."""
    p = datenbank(tmp_path, [('i1', 'Probe eins', {'from': {}}),
        ('i2', e.mit_absender_marke('Probe zwei'), {}),
        ('i3', 'Erwaehnung ' + e.ABSENDER_MARKE, {}),
        ('i4', 'Probe vier', {'typedBy': {'kind': 'chat'}}), ('i5', 'Probe fuenf', {})])
    start = perf_counter()
    result = e.journal_lesen(p, 's1')
    print('Journal-Abfrage (SQLite-Test): %.6f s' % (perf_counter() - start))
    assert result.pruefbar and [n.hans for n in result.nachrichten] == [False, False, True, True, True]
    assert 'typedBy' in result.nachrichten[3].beleg
    assert e.hat_absender_marke('a\n' + e.ABSENDER_MARKE + '\n\n')
    assert not e.hat_absender_marke(e.ABSENDER_MARKE + '\na')


@pytest.mark.parametrize('fehler', ['version', 'tabelle', 'spalte', 'datei', 'zeile', 'sitzung', 'leer'])
def test_unbekanntes_schema_ist_nicht_pruefbar(tmp_path, fehler, monkeypatch):
    """RED: Schemawechsel oder unlesbare Quelle wird als leerer pruefbarer Chat geliefert."""
    p = datenbank(tmp_path, [('i1', 'Probe', {})], version=3 if fehler == 'version' else 2)
    if fehler in ('tabelle', 'spalte', 'zeile', 'leer'):
        with sqlite3.connect(p) as c:
            c.execute({'tabelle': 'DROP TABLE journal_items',
                       'spalte': 'ALTER TABLE journal_items RENAME COLUMN payload_json TO fremd',
                       'zeile': "UPDATE journal_items SET payload_json = '{}'",
                       'leer': 'DELETE FROM journal_items'}[fehler])
    if fehler == 'datei':
        p = tmp_path / 'fehlt.db'
    monkeypatch.delenv('ORCA_AGENT_SESSION_ID', raising=False)
    r = e.journal_lesen(p, None if fehler == 'sitzung' else 's1')
    assert not r.pruefbar and 'Chat nicht prüfbar' in r.grund
    assert r.nachrichten == []
    assert not (tmp_path / 'fehlt.db').exists()


def test_nur_eigene_sitzung_und_nur_lesend(tmp_path, monkeypatch):
    """RED: Journal wird schreibend oder ohne SQL-Sitzungs-/Rollenfilter geoeffnet."""
    p = datenbank(tmp_path, [('i1', 'Probe', {})])
    with sqlite3.connect(p) as c:
        c.execute("INSERT INTO journal_items SELECT 'fremd', epoch, 'fremd', sequence, sequence_index, message_role, hidden, 'kaputt' FROM journal_items")
        c.execute("INSERT INTO journal_items SELECT session_id, epoch, 'assi', sequence, sequence_index, 'assistant', hidden, 'kaputt' FROM journal_items WHERE item_id='i1'")
    vorher = p.read_bytes()
    echt = sqlite3.connect
    statements = []
    def connect(database, **kwargs):
        # V7: SQLite nennt den ersten Parameter database; uri ist ein separates Keyword.
        assert 'mode=ro' in database and kwargs['uri'] is True
        c = echt(database, **kwargs)
        c.set_trace_callback(statements.append)
        return c
    monkeypatch.setattr(e.sqlite3, 'connect', connect)
    r = e.journal_lesen(p, 's1')
    assert r.pruefbar and [n.item_id for n in r.nachrichten] == ['i1']
    assert p.read_bytes() == vorher
    select = next(s for s in statements if 'payload_json FROM journal_items' in s)
    assert "session_id = 's1'" in select and "message_role = 'user'" in select


def test_rueckfall_ist_beschriftet(monkeypatch, capsys):
    """RED: CLI-Rueckfall wird als voll pruefbares Journal ausgegeben oder fuer KO-5 genutzt."""
    monkeypatch.setenv('ORCA_AGENT_SESSION_ID', 's1')
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(False, 'Chat nicht prüfbar: Probe', [], 's1'))
    aufrufe = []
    def orca(args):
        aufrufe.append(args)
        return 0, json.dumps({'ok': True, 'result': {'entries': [
            {'kind': 'message', 'role': 'user', 'text': 'From: Planer\nProbe', 'shortened': False},
            {'kind': 'message', 'role': 'user', 'text': 'Probe', 'shortened': False}]}}), ''
    monkeypatch.setattr(e, 'orca_lauf', orca)
    from test_ereignis_form import Github, argv
    monkeypatch.setattr(e, '_gh', Github())
    a = argv('--trocken')
    a[a.index('--zitat') + 1] = 'Probe'
    assert e.main(a) == 0
    out = capsys.readouterr()
    assert '(eingeschränkt prüfbar)' in out.out and 'orca:s1~' in out.out
    assert ' · abgerufen ' in e.ereignis_parsen(out.out.strip())['felder']['Fundstelle']
    assert 'Chat nicht prüfbar' in out.err
    assert aufrufe == [['agent', 'read', 's1', '--limit', '100', '--json']]


@pytest.mark.parametrize('grenze', ['import', 'aufruf', 'wurzeln', 'wurzeln-fehlt'])
def test_rueckfall_ohne_hauptordner_ist_nicht_pruefbar(monkeypatch, grenze):
    """RED: Fehler beim Wurzeln-/Adapter-Import oder Aufruf entkommt dem Rueckfall."""
    import builtins
    from wurzeln import WurzelFehler
    echter_import = builtins.__import__
    def importieren(name, *args, **kwargs):
        if name == 'wurzeln' and grenze == 'wurzeln-fehlt':
            raise ModuleNotFoundError('Erfundener fehlender Import')
        if name == ('wurzeln' if grenze == 'wurzeln' else 'worker_ablage'):
            raise WurzelFehler('Erfundener nicht bestimmbarer Hauptordner')
        return echter_import(name, *args, **kwargs)
    def orca(args):
        raise WurzelFehler('Erfundener nicht bestimmbarer Hauptordner')
    if grenze in ('import', 'wurzeln', 'wurzeln-fehlt'):
        monkeypatch.setattr(builtins, '__import__', importieren)
    else:
        monkeypatch.setattr(e, 'orca_lauf', orca)
    r = e.zitat_rueckfall('s1')
    assert not r.pruefbar and not r.nachrichten and 'nicht prüfbar' in r.grund


def test_start_auftrag_und_wecker_tragen_die_marke(monkeypatch):
    """RED: Alle drei Prompt-Wege und beide Start-Rollen liefern unmarkierte Maschinen-Texte."""
    import orca_ticket as ot
    import worker_automationen as w
    for rolle in ('ticket', 'mini'):
        assert e.hat_absender_marke(ot.sitzungs_prompt(rolle, 7, 'Probe', 'X:/probe'))
    plan = {'zeitzone': 'Europe/Berlin'}
    basis = {'routine': 'probe', 'bot': 'probe', 'cron': '* * * * *'}
    for r in ({**basis, 'befehl': 'python probe.py'},
              {**basis, 'befehl': 'python worker_start.py start probe --abgekoppelt'},
              {**basis, 'wache': 'probe', 'auftrag': 'Probe', 'modell': 'claude-haiku-5-5'}):
        s = w.soll_wecker(plan, r, 'claude', 'claude-haiku-5-5')
        assert e.hat_absender_marke(s['prompt'])
        a = w.create_argv(s)
        assert e.hat_absender_marke(a[a.index('--prompt') + 1])
    assert e.mit_absender_marke(e.mit_absender_marke('Probe')) == e.mit_absender_marke('Probe')


def test_bestehender_wecker_ohne_marke_ist_keine_abweichung(monkeypatch):
    """RED: Fehlende neue Marke wird bei unveraendertem Alt-Wecker als Drift gemeldet."""
    import worker_automationen as w
    from test_worker_automationen import als_orca_wecker, Orca
    r = {'routine': 'probe', 'bot': 'ks-waechter', 'cron': '* * * * *', 'befehl': 'python probe.py'}
    plan = {'zeitzone': 'Europe/Berlin', 'routinen': [r], 'wachen': []}
    s = w.soll_wecker(plan, r, 'claude', 'probe')
    ist = als_orca_wecker(s)
    ist['prompt'] = e.ohne_absender_marke(s['prompt'])
    assert w.vergleichen(s, ist, 'bot-1') == []
    def wahl(routing, *, wahl_info):
        wahl_info['wahl_grund'] = 'Test-Grund'
        return 'claude', 'probe'
    monkeypatch.setattr(w, 'modell_waehlen', wahl)
    zeilen = []
    assert w.zeigen(plan, 'ks-waechter', orca=Orca([ist]), ausgabe=zeilen.append) == 0
    assert any('Info' in z and 'Marke' in z for z in zeilen)
    r['aktiv'] = False
    zeilen.clear()
    assert w.zeigen(plan, 'ks-waechter', orca=Orca([ist]), ausgabe=zeilen.append) == 0
    assert any('Info' in z and 'Marke' in z for z in zeilen)
    ist['prompt'] += ' anders'
    assert any('Prompt' in z for z in w.vergleichen(s, ist, 'bot-1'))
