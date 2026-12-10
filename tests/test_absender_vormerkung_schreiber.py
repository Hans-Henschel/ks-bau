"""W4.2: reale Schreiber, Ersatz nur an gh/Prozessgrenzen.

Die gh-Attrappe liest die echte Ablage VOR dem Senden. Damit fallen fehlende,
verspaetete, doppelte Vormerkungen und Vormerkungen des falschen Textes auf.
"""
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import absender_vormerkung as av  # noqa: E402
import ablage_zustand as az  # noqa: E402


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

    def beleg(nr, text):
        daten = az.lies(av.DATEI)
        if request.param:
            assert list(daten) == [f'{nr}:test-schreiber-sitzung:{av.fingerabdruck(text)}']
            assert len(next(iter(daten.values()))) == 1
        else:
            assert daten == {}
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
        if args[1:3] == ['repo', 'view']:
            return SimpleNamespace(returncode=0,
                                   stdout='{"nameWithOwner":"Hans-Henschel/kalter-stern"}', stderr='')
        assert args[1:3] == ['issue', 'comment']
        assert args[args.index('--repo') + 1] == av.HERZSCHLAG_REPO
        pruefe(args[3], args[args.index('--body') + 1])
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
    gesendet = []

    def prozess(args, **kwargs):
        if args[1:3] == ['repo', 'view']:
            return SimpleNamespace(returncode=0, stdout='{"nameWithOwner":"other/repo"}', stderr='')
        assert args[1:3] == ['issue', 'comment']
        assert args[args.index('--repo') + 1] == 'other/repo'
        assert az.lies(av.DATEI) == {}
        gesendet.append(args)
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    ordner = tmp_path / '3119'
    ordner.mkdir()
    monkeypatch.setattr(wm, '_gh_befehl', lambda: ['fake-gh'])
    monkeypatch.setattr(nz.subprocess, 'run', prozess)
    assert nz._ticket_kommentar(ordner, ordner, 'Betreff', 'Text', kopf='Kopf') == 'geschrieben'
    assert len(gesendet) == 1
    assert az.lies(av.DATEI) == {}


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


def test_orca_ticket(pruefe, monkeypatch, tmp_path):
    from test_orca_ticket import Fake, run
    w = Fake(tmp_path, monkeypatch)
    w.st = 'semi'
    original = w.gh

    def gh(*args):
        if args[:2] == ('issue', 'comment'):
            pruefe(args[2], args[4])
        return original(*args)

    monkeypatch.setattr(w, 'gh', gh)
    assert run(w) == 0
