"""W9.2/W9s7: Katalog "jeder Schreibweg setzt die Marke" (Ticket #3119).

EIN Katalog, EIN Pruefkern je Art:
- Hook-Wege (`HOOK_WEGE`): der ausgehende Befehl liefert Text, aus dem `marke_abtrennen()` die
  Sitzungs-ID und den Originaltext byte-gleich zurueckgibt.
- Direktschreiber (`DIREKT_LEICHT` hier, `DIREKT_SCHWER` in test_marke_katalog_schwer.py):
  gesendet wird Original + Marke; keine Vormerkung seit W10.3.
Kein Netz, kein Prozess: `gh` ist an der Grenze durch Attrappen ersetzt, die Schreiber laufen echt.
Die Marke wird hier nie erzeugt, nur erwartet (Form steht nur in scripts/absender_vormerkung.py).
Die Aussage "richtige Sitzungs-ID" gilt nur fuer ORCA_AGENT_SESSION_ID (av.SESSION_ENV).
"""
import ast
import importlib.util
import io
import itertools
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKRIPTE = ROOT / 'scripts'
sys.path.insert(0, str(SKRIPTE / 'hooks'))
sys.path.insert(0, str(SKRIPTE))
import absender_vormerker as hook  # noqa: E402
import absender_vormerkung as av  # noqa: E402
from herzschlag import marke_abtrennen  # noqa: E402

# W10.3: der gemeinsame Nichtanlege-Test umfasst auch die drei schweren
# Katalog-Treiber. Der Klassen-Pruefer folgt Test-Imports auf Dateiebene.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Alle Katalog-Stellen einschliesslich der schweren Orca-Testwelt; '
                         'deren Kindprozess-Nähte sind noetig, Netz bleibt ersetzt',
    zustaendig='ticket-3119 W10.3',
)

KENNWORT = 'ks-sitzung'
MARKE_KOPF = '<!-- ' + KENNWORT + ' '   # einzige Stelle der erwarteten Markenform in diesen Tests


# --------------------------------------------------------------------------- Hook-Wege

class Weg:
    """Ein Hook-Schreibweg. `befehl` darf `<tmp>` enthalten; `dateien`: Name -> Bytes (vor dem Hook da)."""

    def __init__(self, name, befehl, erwartet, *, werkzeug='Bash', dateien=None, fehler=''):
        self.name, self.befehl, self.erwartet = name, befehl, erwartet
        self.werkzeug, self.dateien, self.fehler = werkzeug, dateien or {}, fehler

    def __repr__(self):
        return self.name


_PS = 'gh issue comment 3119 --body @"\nä x\n"@'

HOOK_WEGE = [
    # Fehler: Literal-Text bekommt keine/falsche Marke (Umlaut-Rundlauf).
    Weg('body_literal', 'gh issue comment 3119 --body "Prüfung grün"', [('3119', 'Prüfung grün')]),
    # Fehler: Schreibweise --body=… wird nicht erkannt.
    Weg('body_gleichheitszeichen', 'gh issue comment 3119 --body="x"', [('3119', 'x')]),
    # Fehler: Datei-Weg veraendert die Datei oder verliert CRLF/Umlaut beim Abtrennen.
    Weg('body_datei', 'gh issue comment 3119 --body-file "<tmp>/mit leerzeichen.md"',
        [('3119', 'ä\r\nx\n')], dateien={'mit leerzeichen.md': 'ä\r\nx\n'.encode('utf-8')}),
    # Fehler: Heredoc-Zeilenende geht beim Abtrennen verloren oder wird doppelt entfernt.
    Weg('heredoc_pipe', "cat <<'EOF' | gh issue comment 3119 --body-file -\nä x\nEOF\n",
        [('3119', 'ä x\n')]),
    # Fehler: gh-api-Weg setzt keine Marke.
    Weg('api_f_body', 'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -f body="ä x"',
        [('3119', 'ä x')]),
    # Fehler: -F body=@datei setzt keine Marke oder schreibt die Originaldatei um.
    Weg('api_F_datei',
        'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -F body=@"<tmp>/body.md"',
        [('3119', 'original\n')], dateien={'body.md': b'original\n'}),
    # Fehler: zweiter gh-Aufruf bekommt keine/doppelte Marke; Text mit "; gh ..." wird als Aufruf gelesen.
    Weg('zwei_aufrufe',
        "gh issue comment 3119 --body 'x; gh issue comment 99 --body y'; gh issue comment 3120 --body z",
        [('3119', 'x; gh issue comment 99 --body y'), ('3120', 'z')]),
    # Fehler: PowerShell-Werkzeug-Here-String bekommt keine Marke.
    Weg('powershell_werkzeug', _PS, [('3119', 'ä x')], werkzeug='PowerShell'),
    # Fehler: PowerShell-Huelle im Bash-Werkzeug wird nicht erkannt.
    Weg('powershell_huelle_in_bash', "powershell -NoProfile -Command '" + _PS + "'", [('3119', 'ä x')]),
    # Fehler: Datei-Pipe mit vorhandener Datei (statischer Pfad) bleibt ohne Marke.
    Weg('datei_pipe_statisch_1', 'cat ./body.md | gh issue comment 3119 --body-file -',
        [('3119', 'original\n')], dateien={'body.md': b'original\n'}),
    # Fehler: zweite Datei-Pipe im selben Befehl verliert die Marke.
    Weg('datei_pipe_statisch_2',
        '; '.join(['cat ./body.md | gh issue comment 3119 --body-file -'] * 2),
        [('3119', 'original\n')] * 2, dateien={'body.md': b'original\n'}),
    # Fehler: Abtrennen entfernt mehr als EINE Marke samt EINEM Absatztrenner (Text endet selbst mit Umbruechen).
    Weg('text_endet_mit_umbruch', "gh issue comment 3119 --body 'it\"s\n\n'", [('3119', 'it"s\n\n')]),
]

# Plan W9.2: nur mit Nachweis im Test, kein skip.
NICHT_HERSTELLBAR = Weg(
    'datei_im_aufruf_erzeugt',
    'echo NEU > body.md; cat body.md | gh issue comment 3119 --body-file -', [],
    dateien={'body.md': b'ALT'},
    fehler='nicht herstellbar: bleibt unbekannt und weckt (Plan W9.2)')


@pytest.fixture
def katalog_welt(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.delenv('GH_REPO', raising=False)
    # Hook-Kopien bleiben im Test-Ordner, pytest raeumt auf.
    monkeypatch.setattr(hook.tempfile, 'tempdir', str(tmp_path))
    return tmp_path


def _hook_starten(welt, werkzeug, befehl, monkeypatch):
    # Runde 2 Einwand 1: stdin nur ueber monkeypatch ersetzen (garantierter Rueckbau, auch mit `pytest -s`).
    daten = {'tool_name': werkzeug, 'cwd': str(welt), 'tool_input': {
        'command': befehl, 'description': 'unveraendert', 'timeout': 1234}}
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(
        io.BytesIO(json.dumps(daten, ensure_ascii=False).encode('utf-8')), encoding='cp1252'))
    return hook.main()


def pruefe_hook_weg(weg, welt, monkeypatch, capsys):
    """Prueft einen Hook-Weg bis zum Rundlauf ueber `marke_abtrennen()`."""
    kennung = 'katalog-' + weg.name
    monkeypatch.setenv(av.SESSION_ENV, kennung)
    for name, roh in weg.dateien.items():
        (welt / name).write_bytes(roh)
    assert _hook_starten(welt, weg.werkzeug, weg.befehl.replace('<tmp>', str(welt)), monkeypatch) == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.err == '', f'{weg.name}: stderr nicht leer: {ausgabe.err!r}'
    assert ausgabe.out.strip(), f'{weg.name}: Hook lieferte kein updatedInput (Marke fehlt)'
    neu = json.loads(ausgabe.out)['hookSpecificOutput']['updatedInput']
    assert {k: v for k, v in neu.items() if k != 'command'} == {
        'description': 'unveraendert', 'timeout': 1234}, f'{weg.name}: fremde Felder veraendert'
    paare = list(hook.kommentare(neu['command'], str(welt)))
    assert [nr for nr, _ in paare] == [nr for nr, _ in weg.erwartet], f'{weg.name}: Ticketnummern {paare!r}'
    for (nr, text), (_, original) in zip(paare, weg.erwartet):
        assert text.count(MARKE_KOPF) == 1, f'{weg.name}: nicht genau eine Marke in {text!r}'
        assert marke_abtrennen(text) == (original, kennung), f'{weg.name}: Rundlauf falsch: {text!r}'
    for name, roh in weg.dateien.items():
        assert (welt / name).read_bytes() == roh, f'{weg.name}: Originaldatei {name} veraendert'
    assert not list(welt.rglob('absender.json')), f'{weg.name}: Vormerkung angelegt'


@pytest.mark.parametrize('weg', HOOK_WEGE, ids=[w.name for w in HOOK_WEGE])
def test_katalog_hook_weg_marke_rundlauf(weg, katalog_welt, monkeypatch, capsys):
    """Gefangen: ein Hook-Weg setzt keine Marke, eine feste/falsche ID oder verfaelscht den Originaltext."""
    pruefe_hook_weg(weg, katalog_welt, monkeypatch, capsys)


def test_katalog_hook_datei_im_aufruf_nicht_herstellbar(katalog_welt, monkeypatch, capsys):
    """Gefangen: der nicht herstellbare Fall wird still zu "setzt Marke" oder "Vormerkung ohne Marke"."""
    weg = NICHT_HERSTELLBAR
    assert 'nicht herstellbar' in weg.fehler
    monkeypatch.setenv(av.SESSION_ENV, 'katalog-' + weg.name)
    (katalog_welt / 'body.md').write_bytes(weg.dateien['body.md'])
    original_stdin = sys.stdin
    assert _hook_starten(katalog_welt, weg.werkzeug, weg.befehl, monkeypatch) == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert 'datei_im_aufruf_geschrieben' in ausgabe.err
    assert not list(katalog_welt.rglob('absender.json'))
    monkeypatch.undo()  # Runde 2 Einwand 1 (a): nach dem Hook-Lauf ist stdin wieder das Original
    assert sys.stdin is original_stdin


# --------------------------------------------------------------------------- Direktschreiber

_LAUF_ZAEHLER = itertools.count()
GESENDET = []   # Sammelstelle (nr, text); der Pruefkern leert sie mit .clear() vor jedem Lauf


def melden(nr, text):
    GESENDET.append((str(nr), text))


def _halte_tafel():
    spec = importlib.util.spec_from_file_location('halte_tafel_katalog', SKRIPTE / 'halte_tafel.py')
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def treiber_ticket_sitzung(monkeypatch, tmp_path):
    import ticket_sitzung as ts
    monkeypatch.setattr(ts, '_gh', lambda *a: melden(a[2], a[4]) or '')
    assert ts._issue_kommentar('3119', 'Text', kopf='Kopf: ')


def treiber_ticket_sitzung_pr_text_begrenzen(monkeypatch, tmp_path):
    """#5344: echte PR-Auslagerung bis zur gh-Naht, ohne Git-Welt oder Netz."""
    import ticket_sitzung as ts

    def gh(*args):
        assert args[:2] == ('issue', 'comment')
        assert args[3] == '--body-file'
        text = Path(args[4]).read_text(encoding='utf-8')
        assert ts._github_text_laenge(text) <= ts.GITHUB_TEXT_GRENZE
        melden(args[2], text)
        return 'https://example.invalid/issues/3119#issuecomment-99'

    monkeypatch.setattr(ts, '_gh', gh)
    # Rest + Abschnitt ueberschreiten die PR-Grenze; der Abschnitt allein
    # laesst 1024 Einheiten fuer Kopf, Zitat, CRLF und die 512er-Markenreserve.
    text = 'Rest\n' + 'r' * 2048 + '\n\n## Beleg\n' + 'x' * (ts.GITHUB_TEXT_GRENZE - 1024)
    assert ts._github_text_laenge(text) > ts.GITHUB_TEXT_GRENZE
    ergebnis = ts._pr_text_begrenzen(text, '3119', {'kommentare': []})
    assert ts._github_text_laenge(ergebnis) <= ts.GITHUB_TEXT_GRENZE
    assert '[Teil 1](https://example.invalid/issues/3119#issuecomment-99)' in ergebnis


def treiber_halte_tafel_setzen(monkeypatch, tmp_path):
    ht = _halte_tafel()

    def gh(args, zeit, eingabe=None):
        assert args[:2] == ['issue', 'comment']
        melden(args[2], eingabe)
        return '', None

    monkeypatch.setattr(ht, '_gh', gh)
    assert ht.main(['setzen', '--ticket', '3119', 'h5=aus', '--wortlaut', 'Test', '--fundort', 'Chat']) == 0


def treiber_halte_tafel_mit_marke(monkeypatch, tmp_path):
    ht = _halte_tafel()

    def gh(args, zeit, eingabe=None):
        if args[:2] == ['issue', 'comment']:
            melden(args[2], eingabe)
        return '', None

    monkeypatch.setattr(ht, '_gh', gh)
    assert ht._schreiben_mit_marke('3119', 'Text', 'Test') == 0


def treiber_halte_tafel_zeile_erledigen(monkeypatch, tmp_path):
    """#4632: der echte Schreibweg `zeile_erledigen` (Abhak-Kommentar) mit gh-Attrappe; der Tag ist festgenagelt,
    weil der Kommentar `date.today()` traegt und beide Pruefkern-Laeufe bytegleich sein muessen."""
    import datetime
    ht = _halte_tafel()

    class FesterTag(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 16)

    def gh(args, zeit, eingabe=None):
        assert args[:2] == ['issue', 'comment']
        melden(args[2], eingabe)
        return '', None

    monkeypatch.setattr(datetime, 'date', FesterTag)
    monkeypatch.setattr(ht, '_gh', gh)
    assert ht.zeile_erledigen('3119', {'id': '77'}, 'mit', 'Test') == 'mitgeschlossen'


def treiber_orca_ticket_ruhe_vermerk(monkeypatch, tmp_path):
    """#4649: der echte Schreibweg `_ruhe_vermerk` (Ruhe-Kommentar) mit gh-Attrappe an der Naht."""
    import orca_ticket as ot

    class Naht:
        def gh(self, *args):
            assert args[:2] == ('issue', 'comment')
            melden(args[2], args[4])
            return ''

    lage = SimpleNamespace(kommentare=[], notiz={'url': 'https://example.invalid/notiz'})
    assert ot._ruhe_vermerk(Naht(), '3119', lage, [('x', 'ticket/3119-a', 'abc123')], 'Test') is False


def treiber_orca_ticket_praxis_ausfall(monkeypatch, tmp_path):
    """#5826: echter Ausfall-Vermerk samt Gegenlesen; feste UUID fuer bytegleiche Laeufe."""
    import orca_ticket as ot

    class Naht:
        def __init__(self):
            self.kommentare = []

        def gh(self, *args):
            if args[:2] == ('issue', 'comment'):
                assert args[2:4] == ('3119', '--body')
                melden(args[2], args[4])
                self.kommentare.append({'body': args[4]})
                return ''
            assert args == ('issue', 'view', '3119', '--json', 'comments')
            return json.dumps({'comments': self.kommentare})

    monkeypatch.setattr(ot.uuid, 'uuid4', lambda: SimpleNamespace(hex='0123456789abcdef' * 2))
    assert ot._praxis_ausfall_ablegen(Naht(), '3119', 'Test') is None


def treiber_docwacht(monkeypatch, tmp_path):
    import docwacht_bauplan_waechter as dw
    import ticket_sitzung as ts
    monkeypatch.setattr(ts, '_gh', lambda *a: melden(a[2], a[4]) or '')
    assert dw._notiz_schreiben(None, 'ticket-3119', 'W4', ['a.md'], 'Test')


def treiber_lastwaechter(monkeypatch, tmp_path):
    import lastwaechter as lw
    import ticket_sitzung as ts
    monkeypatch.setattr(ts, '_gh', lambda *a: melden(a[2], a[4]) or '')
    assert lw._kommentar_senden('3119', 'Text')


def treiber_bauplatz(monkeypatch, tmp_path):
    # #4833: der echte Schreibweg `_kommentar_senden` (Zeile an #1358) mit gh-Attrappe an der Naht.
    import bauplatz as bp
    import ticket_sitzung as ts
    monkeypatch.setattr(ts, '_gh', lambda *a: melden(a[2], a[4]) or '')
    bp._kommentar_senden('1358', 'Text')


def _nachzug_prozess(repo):
    def prozess(args, **kwargs):
        assert args[1:3] == ['issue', 'comment']
        assert args[args.index('--repo') + 1] == repo
        assert args[args.index('--body-file') + 1] == '-'
        melden(args[3], kwargs['input'].decode('utf-8'))
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    return prozess


def _nachzug_lauf(monkeypatch, tmp_path, repo):
    import nachzug as nz
    import welle_merge as wm
    ordner = tmp_path / '3119'
    ordner.mkdir()
    monkeypatch.setattr(wm, '_gh_befehl', lambda: ['fake-gh'])
    monkeypatch.setattr(nz.subprocess, 'run', _nachzug_prozess(repo))
    assert nz._ticket_kommentar(ordner, ordner, 'Betreff', 'Text', kopf='Kopf') == 'geschrieben'


def treiber_nachzug(monkeypatch, tmp_path):
    import welle_merge as wm
    # B'3 E15: Ticket-Repo ist fest, nicht mehr aus repo view abgeleitet.
    _nachzug_lauf(monkeypatch, tmp_path, wm.TICKET_REPO)


def treiber_pruef_stufe(monkeypatch, tmp_path):
    import pruef_stufe as ps

    def gh(args, zeit, eingabe=None):
        melden(args[2], eingabe)
        return '', None

    monkeypatch.setattr(ps.ht, '_gh', gh)
    assert ps._schreiben('3119', 'Text') == (True, None)


# (Name, (Datei, Funktion), Treiber); je Zeile: Fehler, den sie faengt = Schreiber sendet ohne/mit falscher Marke
DIREKT_LEICHT = [
    ('ticket_sitzung', ('scripts/ticket_sitzung.py', '_issue_kommentar'), treiber_ticket_sitzung),
    ('ticket_sitzung_pr_text_begrenzen', ('scripts/ticket_sitzung.py', '_pr_text_begrenzen'),
     treiber_ticket_sitzung_pr_text_begrenzen),
    ('halte_tafel_setzen', ('scripts/halte_tafel.py', 'cmd_setzen'), treiber_halte_tafel_setzen),
    ('halte_tafel_mit_marke', ('scripts/halte_tafel.py', '_schreiben_mit_marke'), treiber_halte_tafel_mit_marke),
    ('halte_tafel_zeile_erledigen', ('scripts/halte_tafel.py', 'zeile_erledigen'),
     treiber_halte_tafel_zeile_erledigen),
    ('orca_ticket_ruhe_vermerk', ('scripts/orca_ticket.py', '_ruhe_vermerk'), treiber_orca_ticket_ruhe_vermerk),
    ('orca_ticket_praxis_ausfall', ('scripts/orca_ticket.py', '_praxis_ausfall_ablegen'),
     treiber_orca_ticket_praxis_ausfall),
    ('docwacht', ('scripts/docwacht_bauplan_waechter.py', '_notiz_schreiben'), treiber_docwacht),
    ('lastwaechter', ('scripts/lastwaechter.py', '_kommentar_senden'), treiber_lastwaechter),
    # #4833: +_kommentar_senden (scripts/bauplatz.py): Katalog 20 -> 21, Aufrufe 21 -> 22.
    ('bauplatz', ('scripts/bauplatz.py', '_kommentar_senden'), treiber_bauplatz),
    ('nachzug', ('scripts/nachzug.py', '_ticket_kommentar'), treiber_nachzug),
    ('pruef_stufe', ('scripts/pruef_stufe.py', '_schreiben'), treiber_pruef_stufe),
]
# Treiber stehen in test_marke_katalog_schwer.py (Attrappen aus prozessstartenden Testdateien).
DIREKT_SCHWER = [
    ('halte_tafel_abhaken', ('scripts/halte_tafel.py', 'cmd_abhaken')),
    ('orca_ticket', ('scripts/orca_ticket.py', '_beenden')),
    ('orca_ticket_wegwerf', ('scripts/orca_ticket.py', '_wegwerf')),
]


def pruefe_direktschreiber(name, treiber, monkeypatch, tmp_path):
    """W10.3: zwei Laeufe ohne/mit Kennung, beide ohne Vormerkung."""
    kennung = 'katalog-' + name

    def lauf(unter, sitzung):
        # Die Test-Sperre erlaubt die Ablage nur unter <tmp>/ablage_zustand: dieselbe, je Lauf geleert.
        ordner = tmp_path / ('%s_%s_%d' % (name, unter, next(_LAUF_ZAEHLER)))
        ordner.mkdir(parents=True)
        shutil.rmtree(tmp_path / 'ablage_zustand', ignore_errors=True)
        monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
        if sitzung is None:
            monkeypatch.delenv(av.SESSION_ENV, raising=False)
        else:
            monkeypatch.setenv(av.SESSION_ENV, sitzung)
        GESENDET.clear()
        treiber(monkeypatch, ordner)
        assert len(GESENDET) == 1, f'{name}: genau ein Kommentar erwartet, gesendet {GESENDET!r}'
        assert not list(tmp_path.rglob('absender.json')), f'{name}: Vormerkung angelegt'
        return GESENDET[0]

    nr_a, original = lauf('lauf_ohne', None)
    # #5586: nur ende markiert auch ohne Aufrufer-Kennung; Text-Rundlauf und Markenanzahl bleiben exakt.
    if name == 'orca_ticket':
        assert nr_a == '2118'
        assert original.count(MARKE_KOPF) == 1, f'{name}: nicht genau eine Marke in {original!r}'
        urtext, endekennung = marke_abtrennen(original)
        assert endekennung == 'ende-2118'
        assert original == urtext + '\n\n' + MARKE_KOPF + 'ende-2118 -->'
        original = urtext
    else:
        assert KENNWORT not in original, f'{name}: ohne Kennung trotzdem Marke: {original!r}'
    nr_b, gesendet = lauf('lauf_mit', kennung)
    assert nr_b == nr_a, f'{name}: andere Ticketnummer {nr_a} / {nr_b}'
    assert gesendet.count(MARKE_KOPF) == 1, f'{name}: nicht genau eine Marke in {gesendet!r}'
    # #5586: nur ende ignoriert die Aufrufer-ID; der Urtext bleibt in beiden Laeufen bytegleich.
    assert marke_abtrennen(gesendet) == (original, 'ende-2118' if name == 'orca_ticket' else kennung), \
        f'{name}: Rundlauf falsch: {gesendet!r}'


@pytest.mark.parametrize('name,treiber', [(n, t) for n, _, t in DIREKT_LEICHT],
                         ids=[n for n, _, _ in DIREKT_LEICHT])
def test_katalog_direktschreiber_marke_rundlauf(name, treiber, monkeypatch, tmp_path):
    """Gefangen: ein Direktschreiber sendet ohne Marke, mit falscher ID oder veraendertem Text; Vormerkung auf Marken-Text."""
    pruefe_direktschreiber(name, treiber, monkeypatch, tmp_path)


def test_katalog_nachzug_fremdrepo_ohne_marke(monkeypatch, tmp_path):
    """Gefangen: die Sitzungskennung geht an ein fremdes Repo (Marke oder Vormerkung dort)."""
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv(av.SESSION_ENV, 'katalog-nachzug')
    GESENDET.clear()
    import nachzug as nz
    # B'3 E15: Fremdrepo gezielt aufbauen; die Negativpruefung bleibt erhalten.
    monkeypatch.setattr(nz, '_bau_repo', lambda gh, cwd: 'other/repo')
    _nachzug_lauf(monkeypatch, tmp_path, 'other/repo')
    assert len(GESENDET) == 1
    assert KENNWORT not in GESENDET[0][1]
    assert not list(tmp_path.rglob('absender.json'))


# --------------------------------------------------------------------------- Skript-Schreiber (W10.2a)

# Neun Sendestellen aus W10.2a, seit W10.3 im gemeinsamen Marken-Katalog.
SKRIPT_SCHREIBER = [
    ('graph_halt', ('scripts/graph_prototype_w_graph2.py', '_halt_spur_schreiben')),
    ('graph_hinweis', ('scripts/graph_prototype_w_graph2.py', '_hinweis_kommentar_schreiben')),
    ('graph_starter', ('scripts/graph_starter.py', '_lauf_zeile_schreiben')),
    ('orca_eigen', ('scripts/orca_ticket.py', 'selbst_melden')),
    ('orca_starter', ('scripts/orca_ticket.py', 'selbst_melden')),
    ('praxis', ('scripts/praxis_lauf.py', '_kommentar')),
    ('pruefung', ('scripts/ticket_sitzung.py', 'pruefung_senden')),
    ('audit_inventar', ('scripts/ticket_sitzung.py', 'audit_inventar_sichern')),
    ('worker', ('scripts/worker_start.py', 'ticket_kommentieren')),
    ('park', ('scripts/park_neutaktung.py', 'lauf')),
]


def _skript_senden(name, monkeypatch, tmp_path, *, gh_fehler=False):
    """Echte Schreiber; nur Netz/Prozess und lokale Zustandsquellen ersetzen."""
    import ticket_sitzung as ts
    gesendet = []

    def gh(*args):
        if args[:2] == ('issue', 'view'):
            return json.dumps({'comments': [{'body': t, 'url': '#issuecomment-99'}
                                            for t in gesendet]})
        assert args[:2] == ('issue', 'comment')
        text = (Path(args[-1]).read_text(encoding='utf-8')
                if args[-2] == '--body-file' else args[-1])
        gesendet.append(text)
        if gh_fehler:
            raise OSError('Test: Versand nicht erreichbar')
        return 'https://github.com/t/r/issues/3119#issuecomment-99'

    monkeypatch.setattr(ts, '_gh', gh)
    if name.startswith('graph_') and name != 'graph_starter':
        import datetime

        import graph_prototype_w_graph2 as gp
        monkeypatch.setattr(gp, 'datetime', SimpleNamespace(
            now=lambda tz: datetime.datetime(2026, 12, 15, tzinfo=tz)))
        monkeypatch.setattr(gp, 'ticket_nr_aus_ordner', lambda w: ('3119', ''))
        state = {'welle_id': 'ticket-3119', 'workspace_root': str(tmp_path)}
        if name == 'graph_halt':
            # Auch die Nachpruefung muss den markierten Kommentar wiederfinden.
            gp._halt_spur_schreiben(state, 'Regel-Halt (4)', 'Regel-Halt (4)',
                                    anlass='regel_dateien_diff', abschnitt=True)
        else:
            monkeypatch.setattr(gp._pruef_zeilen, 'lauf_aus_stdout', lambda s: ('lauf-test', None))
            state.update(pruefen_verdict='GO', pruefen_returncode=0, uebergabe_lauf=True,
                         pruefen_report={'router_lektuere_noetig': True, 'findings': [
                             {'cli': 'test', 'model': 'test', 'hinweise': ['Prüfung grün']}]})
            status, grund = gp._hinweis_kommentar_schreiben(state)
            if gh_fehler:
                assert status == 'fehler', grund
                assert (tmp_path / '_runtime' / 'hinweise_lauf-test.md').read_text(
                    encoding='utf-8') == gesendet[0]
            else:
                assert (status, grund) == ('bestaetigt', None)
    elif name == 'graph_starter':
        import graph_starter as gs
        monkeypatch.setattr(gs, '_ticket_identitaet', lambda: ('3119', 'ticket-3119'))
        log = io.StringIO()
        gs._lauf_zeile_schreiben('3119', 'lauf-test', 0, log)
        assert not log.getvalue()
    elif name.startswith('orca_'):
        import nachzug
        import orca_ticket as ot
        monkeypatch.setattr(ot, 'selbst_wechsel', lambda *a, **k: {
            'nr': '3119', 'ordner': str(tmp_path), 'alt': 'alt'})
        monkeypatch.setattr(nachzug, '_meldeweg', lambda p: 'kommentar')
        monkeypatch.setattr(nachzug, '_starter_ticket', lambda p: '42')
        monkeypatch.setattr(nachzug, '_kommentar_meldeweg', lambda *a: True)
        ot.selbst_melden(SimpleNamespace(gh=gh), tmp_path / 'merker', 'test', 'fehler', 'Grund')
        assert len(gesendet) == 2
        gesendet = [gesendet[0 if name == 'orca_eigen' else 1]]
    elif name == 'praxis':
        from scripts import praxis_lauf
        from scripts import ticket_sitzung as paket_ts
        monkeypatch.setattr(paket_ts, '_gh', gh)
        praxis_lauf._kommentar('3119', 'Prüfung grün')
    elif name == 'pruefung':
        text = ts.pruef_zeilen.baue_kommentar(
            station='audit', pruef_kennung='test', fingerabdruck='a' * 64,
            plan_paare=[('plan.md', 'b' * 64)], urteile=[('test', 'GO')],
            fundstelle='test', einwaende=[])
        assert ts.pruefung_senden('3119', text) == ('gesendet', '99')
    elif name == 'audit_inventar':
        # #3236 E9.4: eigener Erstversand, nicht pruefung_senden als Stellvertreter.
        daten = dict(
            schema=1, ticket='3119', lauf='testinventar', basis='a' * 40,
            kopf='b' * 40, bereich=['.'], baum='c' * 64,
            baum_vertrag=ts.pruef_zeilen.AUDIT_BAUM_VERTRAG,
            abgeschlossen=True, fingerabdruck='a' * 64,
            plan_paare=[('plan.md', 'b' * 64)],
            quellen={'code-review': dict(
                status='erfolgreich', bericht='test.md', fund_ids=[])})
        monkeypatch.setattr(ts, '_audit_kommentare_lesen', lambda nr: [])
        assert ts.audit_inventar_sichern('3119', daten, [('test', 'GO')]) == '99'
    elif name == 'worker':
        import worker_start as ws

        def run(args, **kw):
            gesendet.append(kw['input'])
            return SimpleNamespace(returncode=0, stdout='URL', stderr='')

        monkeypatch.setattr(ws, '_gh_befehl', lambda: ['fake-gh'])
        monkeypatch.setattr(ws.subprocess, 'run', run)
        assert ws.Aussen(tmp_path).ticket_kommentieren('3119', 'Prüfung grün') == 'URL'
    elif name == 'park':
        import datetime

        import park_neutaktung as pn
        monkeypatch.setattr(pn.tempo_ableitung, '_tickets_holen', lambda d: [])
        monkeypatch.setattr(pn.tempo_ableitung, 'Messung', lambda *a: SimpleNamespace(
            tage=7, roh=7, median=7, herkunft=lambda: 'Test'))
        monkeypatch.setattr(pn, '_abruf_parks', lambda: [{'number': 3119}])
        monkeypatch.setattr(pn, 'planen', lambda *a: {
            'nummer': 3119, 'fall': 'a', 'alt': None, 'neu': '2026-12-22',
            'kommentar': 'Prüfung grün', 'body': None})
        monkeypatch.setattr(pn, '_gh_schreiben', lambda args, text: gesendet.append(text))
        assert pn.lauf(datetime.date(2026, 12, 15), schreiben=True, ausgabe=lambda t: None) == 0
    assert len(gesendet) == 1, (name, gesendet)
    return gesendet[0]


@pytest.mark.parametrize('name', [n for n, _ in SKRIPT_SCHREIBER])
def test_skript_schreiber_rundlauf(name, monkeypatch, tmp_path, capsys):
    """Faengt: eine der neun echten Sendestellen ohne, mit doppelter oder falscher Marke."""
    with monkeypatch.context() as m:
        m.delenv(av.SESSION_ENV, raising=False)
        original = _skript_senden(name, m, tmp_path)
    monkeypatch.setenv(av.SESSION_ENV, 'katalog-skript')
    text = _skript_senden(name, monkeypatch, tmp_path)
    assert text.count(MARKE_KOPF) == 1
    assert marke_abtrennen(text) == (original, 'katalog-skript')
    assert '[HALT-SPUR]' not in capsys.readouterr().err


@pytest.mark.parametrize('name', [n for n, _ in SKRIPT_SCHREIBER])
def test_skript_schreiber_ohne_sitzung_ohne_marke(name, monkeypatch, tmp_path):
    """Faengt: Marke trotz fehlender Sitzungskennung an einer der neun Sendestellen."""
    monkeypatch.delenv(av.SESSION_ENV, raising=False)
    text = _skript_senden(name, monkeypatch, tmp_path)
    assert MARKE_KOPF not in text
    assert marke_abtrennen(text) == (text, None)


def test_worker_start_laenge_misst_markierten_text(monkeypatch, tmp_path):
    """Faengt: Urtext passt genau, aber die Marke ueberschreitet unbemerkt die Grenze."""
    import worker_start as ws
    monkeypatch.setenv(av.SESSION_ENV, 'katalog-worker')
    gesendet = []

    def run(*a, **kw):
        gesendet.append(kw['input'])
        return SimpleNamespace(returncode=0, stdout='URL', stderr='')

    monkeypatch.setattr(ws, '_gh_befehl', lambda: ['fake-gh'])
    monkeypatch.setattr(ws.subprocess, 'run', run)
    text = 'ä' * ws.KOMMENTAR_ZEICHEN
    with pytest.raises(ws.WorkerFehler, match='nichts gekürzt'):
        ws.Aussen(tmp_path).ticket_kommentieren('3119', text)
    assert gesendet == []
    passend = text[:ws.KOMMENTAR_ZEICHEN - len(av.sitzungsmarke())]
    assert ws.Aussen(tmp_path).ticket_kommentieren('3119', passend) == 'URL'
    assert len(gesendet[0]) == ws.KOMMENTAR_ZEICHEN
    assert marke_abtrennen(gesendet[0]) == (passend, 'katalog-worker')


def test_skript_hinweis_handnachtrag_markiert(monkeypatch, tmp_path):
    """Faengt: nach gh-Ausfall wird die Hand-Nachtrag-Datei ohne Marke gesichert."""
    monkeypatch.setenv(av.SESSION_ENV, 'katalog-hand')
    text = _skript_senden('graph_hinweis', monkeypatch, tmp_path, gh_fehler=True)
    assert text.count(MARKE_KOPF) == 1
    assert marke_abtrennen(text)[1] == 'katalog-hand'


# --------------------------------------------------------------------------- Vollstaendigkeit

def _marken_stellen():
    """Alle Funktionen unter scripts/ mit absender_vormerkung.mit_sitzungsmarke()."""
    ausser = {SKRIPTE / 'hooks' / 'absender_vormerker.py', SKRIPTE / 'absender_vormerkung.py'}
    gefunden = {}
    for pfad in sorted(SKRIPTE.rglob('*.py')):
        if pfad in ausser or '__pycache__' in pfad.parts:
            continue
        quelle = pfad.read_text(encoding='utf-8')
        if 'mit_sitzungsmarke(' not in quelle:
            continue
        baum = ast.parse(quelle)

        def besuche(knoten, funktion):
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funktion = knoten
            if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)
                    and knoten.func.attr == 'mit_sitzungsmarke' and isinstance(knoten.func.value, ast.Name)
                    and knoten.func.value.id == 'absender_vormerkung' and funktion is not None):
                gefunden[(pfad.relative_to(ROOT).as_posix(), funktion.name)] = \
                    ast.get_source_segment(quelle, funktion)
            for kind in ast.iter_child_nodes(knoten):
                besuche(kind, funktion)

        besuche(baum, None)
    return gefunden


@pytest.mark.bestand
def test_katalog_deckt_jede_marken_stelle():
    """W10.3: keine markierende Funktion ohne Katalog, kein verwaister Eintrag."""
    stellen = _marken_stellen()
    katalog = ({e[1] for e in DIREKT_LEICHT} | {e[1] for e in DIREKT_SCHWER}
               | {e[1] for e in SKRIPT_SCHREIBER})
    # Gemessen W10.3: zehn alte + neun neue Aufrufe; selbst_melden hat zwei
    # Aufrufe in EINER Funktion. Der Hook ruft sitzungsmarke(), nicht mit_sitzungsmarke().
    # #4632: +zeile_erledigen (scripts/halte_tafel.py): Katalog 18 -> 19, Aufrufe 19 -> 20.
    # #4649: +_ruhe_vermerk (scripts/orca_ticket.py): Katalog 19 -> 20, Aufrufe 20 -> 21.
    # #4833: +_kommentar_senden (scripts/bauplatz.py): Katalog 20 -> 21, Aufrufe 21 -> 22.
    # #3236 E9.4: ein zusaetzlicher echter Inventar-Erstversand.
    # #5344: +_pr_text_begrenzen (scripts/ticket_sitzung.py): Katalog 22 -> 23, Aufrufe 23 -> 24.
    # #5826: +_praxis_ausfall_ablegen (scripts/orca_ticket.py): Katalog 23 -> 24, Aufrufe 24 -> 25.
    assert len(katalog) == 24
    assert set(stellen) == katalog, f'fehlend: {set(stellen) - katalog}; verwaist: {katalog - set(stellen)}'
    aufrufe = sum(sum(isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute)
                      and isinstance(k.func.value, ast.Name)
                      and k.func.value.id == 'absender_vormerkung'
                      and k.func.attr == 'mit_sitzungsmarke'
                      for k in ast.walk(ast.parse(q))) for q in stellen.values())
    assert aufrufe == 25


# --------------------------------------------------------------------------- W10.3: keine Vormerkung

@pytest.mark.parametrize('name', [n for n, _, _ in DIREKT_LEICHT]
                         + [n for n, _ in DIREKT_SCHWER]
                         + [n for n, _ in SKRIPT_SCHREIBER]
                         + ['hook_' + w.name for w in HOOK_WEGE])
def test_schreiber_legen_keine_vormerkung_an(name, katalog_welt, monkeypatch, capsys):
    """Fehler: ein echter Katalog-Schreiber erzeugt trotz W10.3 noch absender.json."""
    monkeypatch.setenv('LOCALAPPDATA', str(katalog_welt))
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(katalog_welt / 'ablage_zustand'))
    monkeypatch.setenv(av.SESSION_ENV, 'katalog-ohne-vormerkung')
    GESENDET.clear()
    if name.startswith('hook_'):
        pruefe_hook_weg(_weg(name[5:]), katalog_welt, monkeypatch, capsys)
    elif name in {n for n, _, _ in DIREKT_LEICHT}:
        _treiber(name)(monkeypatch, katalog_welt)
        assert len(GESENDET) == 1
    elif name in {n for n, _ in DIREKT_SCHWER}:
        from test_marke_katalog_schwer import TREIBER_SCHWER
        TREIBER_SCHWER[name](monkeypatch, katalog_welt)
        assert len(GESENDET) == 1
    else:
        text = _skript_senden(name, monkeypatch, katalog_welt)
        assert marke_abtrennen(text)[1] == 'katalog-ohne-vormerkung'
    assert not list(katalog_welt.rglob('absender.json')), name


# --------------------------------------------------------------------------- Selbsttest

def _treiber(name):
    return next(t for n, _, t in DIREKT_LEICHT if n == name)


def _weg(name):
    return next(w for w in HOOK_WEGE if w.name == name)


def test_katalog_faengt_fehlende_marke(katalog_welt, monkeypatch, capsys):
    """Gefangen: ein zu weicher/leerer Katalog. Jede Mutation (keine Marke, falsche ID) muss rot werden."""
    # (1) Direktschreiber haengt keine Marke an.
    with monkeypatch.context() as m:
        m.setattr(av, 'mit_sitzungsmarke', lambda t: t)
        with pytest.raises(AssertionError):
            pruefe_direktschreiber('lastwaechter', _treiber('lastwaechter'), m, katalog_welt)
    # (2) Hook liefert keine Marke.
    with monkeypatch.context() as m:
        m.setattr(av, 'sitzungsmarke', lambda s=None: '')
        with pytest.raises(AssertionError):
            pruefe_hook_weg(_weg('body_literal'), katalog_welt, m, capsys)
    # (3) feste, falsche Kennung in der Marke: der ID-Vergleich schlaegt an (Hook und Direktschreiber).
    falsch = '\n\n' + MARKE_KOPF + 'falsche-id -->'
    with monkeypatch.context() as m:
        m.setattr(av, 'sitzungsmarke', lambda s=None: falsch)
        with pytest.raises(AssertionError):
            pruefe_hook_weg(_weg('body_literal'), katalog_welt, m, capsys)
    with monkeypatch.context() as m:
        m.setattr(av, 'mit_sitzungsmarke', lambda t: t + falsch)
        with pytest.raises(AssertionError):
            pruefe_direktschreiber('lastwaechter', _treiber('lastwaechter'), m, katalog_welt)
