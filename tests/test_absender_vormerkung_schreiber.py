"""W4.2: reale Schreiber, Ersatz nur an gh/Prozessgrenzen.

W10.3: Die gh-Attrappe prueft die Marke und das Fehlen der abgebauten Vormerkung.
"""
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import absender_vormerkung as av  # noqa: E402


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='importiert tests/test_orca_ticket.py, die Kindprozesse startet; die echten '
                         'Schreiber werden ohne Attrappe an der gh-/Prozessgrenze gefahren',
    zustaendig='ticket-3119',
)


@pytest.fixture(params=[True, False], ids=['mit_sitzung', 'ohne_sitzung'])
def pruefe(request, tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    if request.param:
        monkeypatch.setenv(av.SESSION_ENV, 'test-schreiber-sitzung')
    else:
        monkeypatch.delenv(av.SESSION_ENV, raising=False)
    gesehen = []

    # #5586: die Endmarken-Ausnahme gilt nur fuer den expliziten Beenden-Weg, nie fuer andere Schreiber.
    def beleg(nr, text, *, weg=None):
        # W10.3 / Hans-Go G2: Marke bleibt, Vormerk-Effekt entfaellt.
        assert not list(tmp_path.rglob('absender.json'))
        from herzschlag import marke_abtrennen
        rest, sitzung = marke_abtrennen(text)
        # #5586: ende sendet mit/ohne Aufrufer genau eine feste Endmarke samt unveraendertem Urtext.
        if weg == 'orca_ticket':
            assert str(nr) == '2118'
            assert sitzung == 'ende-2118'
            assert text.count('<!-- ks-sitzung ') == 1
            assert text == rest + '\n\n<!-- ks-sitzung ende-2118 -->'
            assert rest
        elif request.param:
            assert sitzung == 'test-schreiber-sitzung'
            assert text.endswith('\n\n<!-- ks-sitzung test-schreiber-sitzung -->')
            assert rest
        else:
            assert 'ks-sitzung' not in text
            assert sitzung is None
        gesehen.append((str(nr), text))

    yield beleg
    assert len(gesehen) == 1, 'genau ein Kommentar muss an gh gehen'


def test_ticket_sitzung(pruefe, monkeypatch):
    import ticket_sitzung as ts

    def gh(*args):
        pruefe(args[2], args[4])
        return ''

    monkeypatch.setattr(ts, '_gh', gh)
    assert ts._issue_kommentar('3119', 'Text', kopf='Kopf: ')


def test_pruef_stufe(pruefe, monkeypatch):
    import pruef_stufe as ps

    def gh(args, zeit, eingabe=None):
        pruefe(args[2], eingabe)
        return '', None

    monkeypatch.setattr(ps.ht, '_gh', gh)
    assert ps._schreiben('3119', 'Text') == (True, None)


def test_docwacht(pruefe, monkeypatch):
    import docwacht_bauplan_waechter as dw
    import ticket_sitzung as ts

    def gh(*args):
        pruefe(args[2], args[4])
        return ''

    monkeypatch.setattr(ts, '_gh', gh)
    assert dw._notiz_schreiben(None, 'ticket-3119', 'W4', ['a.md'], 'Test')


def test_nachzug(pruefe, monkeypatch, tmp_path):
    import nachzug as nz
    import welle_merge as wm

    def prozess(args, **kwargs):
        assert args[1:3] == ['issue', 'comment']
        # B'3 E15: Ticket-Repo ist fest, nicht mehr aus repo view abgeleitet.
        assert args[args.index('--repo') + 1] == wm.TICKET_REPO
        pruefe(args[3], kwargs['input'].decode('utf-8'))
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    ordner = tmp_path / '3119'
    ordner.mkdir()
    monkeypatch.setattr(wm, '_gh_befehl', lambda: ['fake-gh'])
    monkeypatch.setattr(nz.subprocess, 'run', prozess)
    assert nz._ticket_kommentar(ordner, ordner, 'Betreff', 'Text', kopf='Kopf') == 'geschrieben'


def test_nachzug_fremdrepo_sendet_ohne_vormerkung(monkeypatch, tmp_path):
    import nachzug as nz
    import welle_merge as wm

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv(av.SESSION_ENV, 'test-schreiber-sitzung')
    # B'3 E15: Fremdrepo gezielt aufbauen; die Negativpruefung bleibt erhalten.
    monkeypatch.setattr(nz, '_bau_repo', lambda gh, cwd: 'other/repo')
    gesendet = []

    def prozess(args, **kwargs):
        assert args[1:3] == ['issue', 'comment']
        assert args[args.index('--repo') + 1] == 'other/repo'
        assert not list(tmp_path.rglob('absender.json'))
        # Neuer Vertrag W9.7, Plan-Gegencheck W9 R5 E4, keine Abschwaechung.
        assert 'ks-sitzung' not in kwargs['input'].decode('utf-8')
        gesendet.append(args)
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    ordner = tmp_path / '3119'
    ordner.mkdir()
    monkeypatch.setattr(wm, '_gh_befehl', lambda: ['fake-gh'])
    monkeypatch.setattr(nz.subprocess, 'run', prozess)
    assert nz._ticket_kommentar(ordner, ordner, 'Betreff', 'Text', kopf='Kopf') == 'geschrieben'
    assert len(gesendet) == 1
    assert not list(tmp_path.rglob('absender.json'))


def test_halte_tafel_setzen(pruefe, monkeypatch):
    from test_halte_tafel import _modul
    ht = _modul()

    def gh(args, zeit, eingabe=None):
        assert args[:2] == ['issue', 'comment']
        pruefe(args[2], eingabe)
        return '', None

    monkeypatch.setattr(ht, '_gh', gh)
    assert ht.main(['setzen', '--ticket', '3119', 'h5=aus', '--wortlaut', 'Test', '--fundort', 'Chat']) == 0


def test_halte_tafel_mit_marke(pruefe, monkeypatch):
    from test_halte_tafel_protokoll import _modul
    ht = _modul()

    def gh(args, zeit, eingabe=None):
        if args[:2] == ['issue', 'comment']:
            pruefe(args[2], eingabe)
        return '', None

    monkeypatch.setattr(ht, '_gh', gh)
    assert ht._schreiben_mit_marke('3119', 'Text', 'Test') == 0


def test_halte_tafel_abhaken(pruefe, monkeypatch):
    from test_halte_tafel_protokoll import _modul, Welt
    ht = _modul()
    w = Welt(ht)
    w.tickets['1844']['labels'].append(ht.MARKE)
    nr = w.kommentar('1844', '## Halt-Protokoll 2026-11-12 (ticket-1844) — h5 · semi\n'
                     'Frage: F\nWahl: W\nGrund: G\nRückholweg: R\nGegencheck: entfällt, weil Test\nZustand: offen')

    def gh(args, zeit, eingabe=None):
        if args[:2] == ['issue', 'comment']:
            pruefe(args[2], eingabe)
        return w.gh(args, zeit, eingabe)

    monkeypatch.setattr(ht, '_gh', gh)
    assert ht.main(['abhaken', '--ticket', '1844', '--zeile', nr, '--wortlaut', 'Test']) == 0


def test_lastwaechter(pruefe, monkeypatch):
    import lastwaechter as lw
    import ticket_sitzung as ts

    def gh(*args):
        pruefe(args[2], args[4])
        return ''

    monkeypatch.setattr(ts, '_gh', gh)
    assert lw._kommentar_senden('3119', 'Text')


def test_halte_tafel_lesen_mit_marke_unveraendert(monkeypatch):
    import halte_tafel as ht
    import pruef_stufe as ps

    monkeypatch.setenv(av.SESSION_ENV, 'test-leser')
    texte = [
        'Halte-Tafel: h4=aus h5=semi',
        '## Halt-Protokoll 2026-11-12 (ticket-3119) — h5 · semi\nFrage: F\nZustand: offen',
        '## Halt-Abhaken 2026-11-12 (ticket-3119) — Zeile 2 · abgehakt\nWortlaut: Test',
        'Prüf-Stufe: mittel · Grund: Test',
    ]
    kommentare = [{'id': str(i), 'body': t, 'createdAt': str(i)}
                  for i, t in enumerate(texte, 1)]
    markiert = [dict(k, body=av.mit_sitzungsmarke(k['body'])) for k in kommentare]
    assert ht.journal_lesen(kommentare)[0] == {'h4': 'aus', 'h5': 'semi'}
    assert ht.journal_lesen(markiert) == ht.journal_lesen(kommentare)
    zeilen, geschlossen = ht._zeilen_aus(kommentare)
    mz, mg = ht._zeilen_aus(markiert)
    assert len(zeilen) == len(mz) == 1
    assert geschlossen == mg == {'2'}
    assert [{k: v for k, v in z.items() if k != 'k'} for z in mz] == [
        {k: v for k, v in z.items() if k != 'k'} for z in zeilen]
    assert ps.journal_lesen(kommentare)[0] == 'mittel'
    assert ps.journal_lesen(markiert) == ps.journal_lesen(kommentare)


# #5586: stderr liefert den echten Urtext als unabhaengigen, unveraenderten Vergleich fuer den Versand.
def test_orca_ticket(pruefe, monkeypatch, tmp_path, capsys):
    from test_orca_ticket import Fake, run
    w = Fake(tmp_path, monkeypatch)
    w.st = 'semi'
    original = w.gh

    def gh(*args):
        if args[:2] == ('issue', 'comment'):
            # #5586: nur dieser Aufruf ist ende, nicht wegwerf oder halte_tafel abhaken.
            pruefe(args[2], args[4], weg='orca_ticket')
        return original(*args)

    monkeypatch.setattr(w, 'gh', gh)
    assert run(w) == 0
    # #5586: kein Normalisieren/Teilstringvergleich; nur die feste Endmarke kommt zum Urtext dazu.
    kommentar = next(e[-1] for e in w.effects if e[:3] == ('gh', 'issue', 'comment'))
    assert kommentar == capsys.readouterr().err + '\n<!-- ks-sitzung ende-2118 -->'
