"""W9.6: ausgehender Befehl, nicht nur der Vormerk-Zettel; kein Netz."""
import ast
import io
import json
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts' / 'hooks'))
sys.path.insert(0, str(ROOT / 'scripts'))
import absender_vormerker as hook  # noqa: E402
import absender_vormerkung as av  # noqa: E402
from herzschlag import marke_abtrennen  # noqa: E402

MARKE = '\n\n<!-- ks-sitzung test-marke -->'
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv(av.SESSION_ENV, 'test-marke')
    monkeypatch.delenv('GH_REPO', raising=False)
    # Kopien bleiben auch im Unit-Test im Benutzer-Temp, aber pytest raeumt sie auf.
    monkeypatch.setattr(hook.tempfile, 'tempdir', str(tmp_path))
    return tmp_path


def lauf(monkeypatch, cwd, befehl):
    daten = {'tool_name': 'Bash', 'tool_input': {'command': befehl}, 'cwd': str(cwd)}
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(
        io.BytesIO(json.dumps(daten, ensure_ascii=False).encode('utf-8')),
        encoding='cp1252'))
    assert hook.main() == 0


def ausgehend(welt, monkeypatch, capsys, befehl, *, werkzeug='Bash'):
    daten = {'tool_name': werkzeug, 'cwd': str(welt), 'tool_input': {
        'command': befehl, 'description': 'unveraendert', 'timeout': 1234}}
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(
        json.dumps(daten, ensure_ascii=False).encode('utf-8')), encoding='cp1252'))
    assert hook.main() == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.err == ''
    objekt = json.loads(ausgabe.out)  # genau ein Objekt, keine weiteren stdout-Zeilen
    assert set(objekt) == {'hookSpecificOutput'}
    spezifisch = objekt['hookSpecificOutput']
    assert set(spezifisch) == {'hookEventName', 'updatedInput'}
    assert spezifisch['hookEventName'] == 'PreToolUse'
    neu = spezifisch['updatedInput']
    assert {k: v for k, v in neu.items() if k != 'command'} == {
        'description': 'unveraendert', 'timeout': 1234}
    return neu['command']


def texte(befehl, welt):
    return list(hook.kommentare(befehl, str(welt)))


@pytest.mark.parametrize('argument,text', [
    ('--body "Prüfung grün"', 'Prüfung grün'),
    ('--body="x"', 'x'), ('-b ""', ''),
    ('--body "it\'s $NO"', None),
    ("--body 'it\"s\n\n'", 'it"s\n\n'),
    ("--body \"$(cat <<'EOF'\nä x\nEOF\n)\"", 'ä x'),
])
def test_marke_body_literal(welt, monkeypatch, capsys, argument, text):
    # Gefangener Fehler: bislang kein updatedInput; Zettel allein prueft das nicht.
    befehl = 'gh issue comment 3119 ' + argument
    if text is None:
        lauf(monkeypatch, welt, befehl)
        assert capsys.readouterr().out == ''  # Expansion bleibt unbekannt.
        assert not list(welt.rglob('absender.json'))
    else:
        neu = ausgehend(welt, monkeypatch, capsys, befehl)
        assert texte(neu, welt) == [('3119', text + MARKE)]


def test_marke_body_datei(welt, monkeypatch, capsys):
    datei = welt / 'mit leerzeichen.md'
    roh = 'ä\r\nx\n'.encode('utf-8')
    datei.write_bytes(roh)
    neu = ausgehend(welt, monkeypatch, capsys,
                    f'gh issue comment 3119 --body-file "{datei}"')
    assert texte(neu, welt) == [('3119', roh.decode('utf-8') + MARKE)]
    assert datei.read_bytes() == roh
    assert str(datei) not in neu  # Pfadtausch, kein Edit am Original


def test_marke_heredoc_pipe(welt, monkeypatch, capsys):
    neu = ausgehend(welt, monkeypatch, capsys,
                    "cat <<'EOF' | gh issue comment 3119 --body-file -\nä x\nEOF\n")
    assert texte(neu, welt) == [('3119', 'ä x\n' + MARKE)]


def test_marke_api_feld_body(welt, monkeypatch, capsys):
    neu = ausgehend(welt, monkeypatch, capsys,
                    'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -f body="ä x"')
    assert texte(neu, welt) == [('3119', 'ä x' + MARKE)]


def test_marke_api_datei_feld(welt, monkeypatch, capsys):
    datei = welt / 'body.md'
    datei.write_bytes(b'original\n')
    neu = ausgehend(welt, monkeypatch, capsys,
                    f'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -F body=@"{datei}"')
    assert texte(neu, welt) == [('3119', 'original\n' + MARKE)]
    assert datei.read_bytes() == b'original\n'


def test_marke_zwei_aufrufe_je_eine_marke(welt, monkeypatch, capsys):
    neu = ausgehend(welt, monkeypatch, capsys,
                    "gh issue comment 3119 --body 'x; gh issue comment 99 --body y'; "
                    "gh issue comment 3120 --body z")
    assert texte(neu, welt) == [('3119', 'x; gh issue comment 99 --body y' + MARKE),
                                ('3120', 'z' + MARKE)]
    assert neu.count('<!-- ks-sitzung test-marke -->') == 2


@pytest.mark.parametrize('werkzeug,huelle', [('PowerShell', False), ('Bash', True)])
def test_marke_powershell_here_string(welt, monkeypatch, capsys, werkzeug, huelle):
    befehl = 'gh issue comment 3119 --body @"\nä x\n"@'
    if huelle:
        befehl = "powershell -NoProfile -Command '" + befehl + "'"
    neu = ausgehend(welt, monkeypatch, capsys, befehl, werkzeug=werkzeug)
    assert texte(neu, welt) == [('3119', 'ä x' + MARKE)]


@pytest.mark.parametrize('anzahl', [1, 2])
def test_marke_datei_pipe_statischer_pfad(welt, monkeypatch, capsys, anzahl):
    datei = welt / 'body.md'
    datei.write_bytes(b'original\n')
    neu = ausgehend(welt, monkeypatch, capsys,
                    '; '.join(['cat ./body.md | gh issue comment 3119 --body-file -'] * anzahl))
    assert texte(neu, welt) == [('3119', 'original\n' + MARKE)] * anzahl
    assert datei.read_bytes() == b'original\n'


def test_marke_datei_im_aufruf_erzeugt_nicht_herstellbar(welt, monkeypatch, capsys):
    # Nicht herstellbar: Inhalt entsteht erst NACH PreToolUse; kein skip/xfail.
    (welt / 'body.md').write_bytes(b'ALT')
    lauf(monkeypatch, welt,
         'echo NEU > body.md; cat body.md | gh issue comment 3119 --body-file -')
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert 'datei_im_aufruf_geschrieben' in ausgabe.err
    assert not list(welt.rglob('absender.json'))


def test_marke_passt_zum_muster_der_abtrennung(welt, monkeypatch, capsys):
    text = 'ä x'
    neu = ausgehend(welt, monkeypatch, capsys, f"gh issue comment 3119 --body '{text}'")
    gesendet = texte(neu, welt)[0][1]
    assert gesendet == text + MARKE
    assert marke_abtrennen(gesendet) == (text, 'test-marke')


def test_marke_ohne_sitzungskennung_keine_marke_stdout_leer(welt, monkeypatch, capsys):
    monkeypatch.delenv(av.SESSION_ENV)
    lauf(monkeypatch, welt, 'gh issue comment 3119 --body x')
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ausgabe.err == ''
    assert not list(welt.rglob('absender.json'))


def test_nur_ein_registrierter_hook_liefert_updated_input():
    settings = json.loads((ROOT / '.claude/settings.json').read_text(encoding='utf-8'))
    gefundene = set()
    # Folge den Skript-Verweisen jeder registrierten Huelle rekursiv.
    def verfolgen(pfad, gesehen):
        if pfad in gesehen:
            return False
        gesehen.add(pfad)
        text = pfad.read_text(encoding='utf-8')
        if pfad.suffix == '.py':
            # Imports sind kein Aufruf von main(): der Waechter importiert
            # kommentare(), liefert deshalb aber NICHT dessen Hook-Ausgabe.
            return any(isinstance(knoten, ast.Constant) and knoten.value == 'updatedInput'
                       for knoten in ast.walk(ast.parse(text)))
        code = '\n'.join(zeile for zeile in text.splitlines()
                         if not zeile.lstrip().startswith('#'))
        trifft = 'updatedInput' in code
        for name in re.findall(r'(?:scripts/(?:hooks/)?)?[\w-]+\.(?:py|sh)', code):
            kandidat = ROOT / name if name.startswith('scripts/') else pfad.parent / name
            if kandidat.is_file():
                trifft |= verfolgen(kandidat, gesehen)
        return trifft
    for block in settings['hooks']['PreToolUse']:
        for eintrag in block['hooks']:
            for name in re.findall(r'scripts/hooks/[\w-]+\.(?:py|sh)', eintrag['command']):
                if verfolgen(ROOT / name, set()):
                    gefundene.add(name)
    assert gefundene == {'scripts/hooks/absender_vormerker.sh'}


def test_vormerkung_bleibt_mit_text_ohne_marke(welt, monkeypatch, capsys):
    neu = ausgehend(welt, monkeypatch, capsys, 'gh issue comment 3119 --body "ä x"')
    assert texte(neu, welt) == [('3119', 'ä x' + MARKE)]
    # W10.3: Rundlauf bleibt; Vormerk-Effekt nach Hans-Go G2 entfernt.
    assert not list(welt.rglob('absender.json'))
