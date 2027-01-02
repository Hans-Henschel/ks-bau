"""W11.3.2: wirklicher Parser und isolierte Ablage, kein Versand.

RED-Erwartung (1)-(12): Adapter fehlt; (13 Rekursion): werkzeug fehlt.
Naechster Bestand: test_absender_vormerkung_hook.py prueft Claude, nicht
Adapter-Schema, Werkzeug-Vorgaben oder Herkunft anderer Werkzeuge.
"""
import importlib
import io
import json
import shlex
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BEFEHL = 'gh issue comment 3119 --body "ä x"'


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'scripts'))
    monkeypatch.syspath_prepend(str(REPO / 'scripts/hooks'))
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.delenv('ORCA_AGENT_SESSION_ID', raising=False)
    monkeypatch.delenv('GH_REPO', raising=False)
    hook = importlib.import_module('absender_vormerker')
    monkeypatch.setattr(hook.tempfile, 'tempdir', str(tmp_path))
    return tmp_path, hook


def lauf(welt, monkeypatch, werkzeug='pi', befehl=BEFEHL, **felder):
    cwd, _hook = welt
    pfad = REPO / 'scripts/hooks/absender_marke_adapter.py'
    assert pfad.is_file(), 'RED: gemeinsamer Adapter fehlt'
    adapter = importlib.import_module('absender_marke_adapter')
    daten = dict(tool_name='Bash', tool_input={'command': befehl, 'extra': 42},
                 cwd=str(cwd), sitzung='test-adapter', **felder)
    return roh_lauf(adapter, monkeypatch, werkzeug, json.dumps(daten).encode())


def roh_lauf(adapter, monkeypatch, werkzeug, roh):
    aus = io.BytesIO()
    with monkeypatch.context() as m:
        m.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(roh), encoding='utf-8'))
        m.setattr(sys, 'stdout', io.TextIOWrapper(aus, encoding='utf-8'))
        assert adapter.main(['--werkzeug', werkzeug]) == 0
        return aus.getvalue()


def neu(roh, werkzeug='pi'):
    daten = json.loads(roh)
    return (daten['hookSpecificOutput']['updatedInput']['command']
            if werkzeug == 'codex' else daten['command'])


@pytest.mark.parametrize('form', ['literal', 'heredoc', 'datei'])
def test_01_03_formen(welt, monkeypatch, form):
    cwd, hook = welt
    (cwd / 'body.md').write_text('ä x', encoding='utf-8')
    befehl = {'literal': BEFEHL,
              'heredoc': 'gh issue comment 3119 --body "$(cat <<\'EOF\'\nä x\nEOF\n)"',
              'datei': 'gh issue comment 3119 --body-file body.md'}[form]
    result = neu(lauf(welt, monkeypatch, befehl=befehl))
    assert list(hook.kommentare(result, str(cwd))) == [
        ('3119', 'ä x' + hook.absender_vormerkung.sitzungsmarke('test-adapter'))]
    assert (cwd / 'body.md').read_text(encoding='utf-8') == 'ä x'


@pytest.mark.parametrize('werkzeug,ps', [('codex', True), ('opencode', False), ('pi', False)])
def test_04_shell_vorgabe(welt, monkeypatch, werkzeug, ps):
    result = neu(lauf(welt, monkeypatch, werkzeug), werkzeug)
    assert ('--body-file' in result) is ps
    assert next(iter(welt[1].kommentare(result, str(welt[0]))))[1].endswith(
        welt[1].absender_vormerkung.sitzungsmarke('test-adapter'))


@pytest.mark.parametrize('kennung', [None, 'ungueltig\nkennung', '', 0, False])
def test_05_sitzung(welt, monkeypatch, capsys, kennung):
    # Erst lauf() fuer den expliziten RED-Nachweis des fehlenden Adapters.
    lauf(welt, monkeypatch, befehl='echo x')
    adapter = importlib.import_module('absender_marke_adapter')
    daten = {'tool_name': 'Bash', 'tool_input': {'command': BEFEHL}, 'cwd': str(welt[0])}
    if kennung is not None:
        daten['sitzung'] = kennung
    assert roh_lauf(adapter, monkeypatch, 'pi', json.dumps(daten).encode()) == b''
    err = capsys.readouterr().err
    assert ('sitzungskennung_unlesbar' in err) is (kennung is not None)
    assert err.count('\n') == (1 if kennung is not None else 0)


@pytest.mark.parametrize('roh', [b'{kaputt', b'{}', b'[]', b'{"tool_input":{}}'])
def test_06_kaputte_eingabe(welt, monkeypatch, capsys, roh):
    lauf(welt, monkeypatch, befehl='echo x')
    adapter = importlib.import_module('absender_marke_adapter')
    assert roh_lauf(adapter, monkeypatch, 'pi', roh) == b''
    assert capsys.readouterr().err.count('\n') == 1


@pytest.mark.parametrize('werkzeug', ['codex', 'opencode', 'pi'])
def test_07_ausgabeform(welt, monkeypatch, werkzeug):
    roh = lauf(welt, monkeypatch, werkzeug)
    command = neu(roh, werkzeug)
    erwartet = ({'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                 'permissionDecision': 'allow', 'updatedInput': {'command': command, 'extra': 42}}}
                if werkzeug == 'codex' else {'command': command})
    assert json.loads(roh) == erwartet
    assert command != BEFEHL
    assert lauf(welt, monkeypatch, werkzeug, befehl='echo x') == b''


def test_08_keine_doppelte_marke(welt, monkeypatch):
    markiert = BEFEHL[:-1] + welt[1].absender_vormerkung.sitzungsmarke('test-adapter') + '"'
    assert lauf(welt, monkeypatch, befehl=markiert) == b''


@pytest.mark.parametrize('werkzeug', ['codex', 'opencode', 'pi'])
def test_09_shell_hat_vorrang(welt, monkeypatch, werkzeug):
    ps = neu(lauf(welt, monkeypatch, werkzeug, shell='powershell'), werkzeug)
    bash = neu(lauf(welt, monkeypatch, werkzeug, shell='bash'), werkzeug)
    assert ps != bash
    assert '--body-file' in ps and '--body-file' not in bash
    assert list(welt[1].kommentare(ps, str(welt[0]))) == list(
        welt[1].kommentare(bash, str(welt[0])))


@pytest.mark.parametrize('werkzeug', ['codex', 'opencode', 'pi'])
def test_10_12_herkunft(welt, monkeypatch, werkzeug):
    lauf(welt, monkeypatch, werkzeug)
    hook = welt[1]
    zeilen = Path(hook.ablage_zustand.pfad(hook.PROTOKOLL_NAME)).read_text(encoding='utf-8')
    assert [json.loads(z)['werkzeug'] for z in zeilen.splitlines()] == [werkzeug]


def test_13_claude_bytes_und_rekursion(welt, monkeypatch):
    cwd, hook = welt
    monkeypatch.setenv('ORCA_AGENT_SESSION_ID', 'test-adapter')
    daten = {'tool_name': 'Bash', 'tool_input': {'command': BEFEHL}, 'cwd': str(cwd)}
    aus = io.BytesIO()
    with monkeypatch.context() as m:
        m.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(json.dumps(daten).encode())))
        m.setattr(sys, 'stdout', io.TextIOWrapper(aus, encoding='utf-8'))
        assert hook.main() == 0
        erwartet = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'updatedInput': {
            'command': 'gh issue comment 3119 --body ' + shlex.quote(
                'ä x' + hook.absender_vormerkung.sitzungsmarke('test-adapter'))}}}
        assert aus.getvalue() == json.dumps(erwartet, ensure_ascii=False).encode('utf-8')
    wrapper = 'pwsh -Command \'gh issue comment 3119 --body "x"\''
    assert hook.marke_befehl(wrapper, str(cwd), 'test-adapter', werkzeug='pi') != wrapper
    zeilen = Path(hook.ablage_zustand.pfad(hook.PROTOKOLL_NAME)).read_text(encoding='utf-8')
    assert [json.loads(z)['werkzeug'] for z in zeilen.splitlines()] == ['claude', 'pi']


# T31 | dieser Auftrag, F3 | T31: Datei mit Endmarke der Sitzung A, gesendet von B (Claude, Codex, pi) → genau die Marke von B.
@pytest.mark.parametrize('werkzeug', ['codex', 'pi'])
@pytest.mark.parametrize('anzahl', [1, 2])
def test_w114_t31_adapter_fremde_dateimarke(welt, monkeypatch, werkzeug, anzahl):
    # Naechster: 08; nur neu: fremde statt eigene Endmarke im Dateitransport.
    cwd, hook = welt
    av = hook.absender_vormerkung
    (cwd / 'f').write_text('Text' + av.sitzungsmarke('A') * anzahl, encoding='utf-8')
    roh = lauf(welt, monkeypatch, werkzeug, befehl='gh issue comment 3119 --body-file f')
    assert roh
    result = neu(roh, werkzeug)
    assert list(hook.kommentare(result, str(cwd))) == [
        ('3119', 'Text' + av.sitzungsmarke('test-adapter'))]
    assert lauf(welt, monkeypatch, werkzeug, befehl=result) == b''


# T32 | dieser Auftrag, F3 | T32: Marke mitten im Text zitiert → bleibt, eigene kommt ans Ende.
@pytest.mark.parametrize('werkzeug', ['codex', 'pi'])
def test_w114_t32_adapter_zitat(welt, monkeypatch, werkzeug):
    # Naechster: 08; nur neu: zitierte Marke darf den Adapter nicht kurzschliessen.
    cwd, hook = welt
    av = hook.absender_vormerkung
    text = 'Zitat:' + av.sitzungsmarke('A') + '\nweiter'
    roh = lauf(welt, monkeypatch, werkzeug, befehl='gh issue comment 3119 --body ' + shlex.quote(text))
    assert roh
    assert list(hook.kommentare(neu(roh, werkzeug), str(cwd))) == [
        ('3119', text + av.sitzungsmarke('test-adapter'))]


# T14 | Plan W11.4 Testliste „T14“ | RED alt: `[]`.
@pytest.mark.parametrize('shell', ['bash', 'powershell'])
def test_w114_adapter_codex_und_kette(welt, monkeypatch, shell):
    cwd, hook = welt
    befehl = "cat > f <<'EOF' && gh issue comment 3119 --body-file f\nText\nEOF\n"
    roh = lauf(welt, monkeypatch, werkzeug='codex', befehl=befehl, shell=shell)
    if shell == 'powershell':
        assert roh == b''
    else:
        result = neu(roh, 'codex')
        assert result == befehl.replace('Text\nEOF', 'Text\n' + hook.absender_vormerkung.sitzungsmarke('test-adapter') + '\nEOF')
        assert list(hook.kommentare(result, str(cwd))) == [
            ('3119', 'Text\n' + hook.absender_vormerkung.sitzungsmarke('test-adapter') + '\n')]
        assert lauf(welt, monkeypatch, werkzeug='codex', befehl=result, shell=shell) == b''


# T37 | dieser Auftrag, G3 | Eine Marke am Ende einer Textzeile und ein Text, der nur aus einer Marke besteht, bleiben vollständig erhalten; die eigene Marke kommt dahinter.
@pytest.mark.parametrize('werkzeug', ['codex', 'pi'])
@pytest.mark.parametrize('form', ['inline', 'datei', 'stdin'])
def test_w114_t37_adapter_zitierte_endmarke(welt, monkeypatch, werkzeug, form):
    # Naechster Adapter T32: nur neu: zitierte Marke steht am Ende der Textzeile.
    cwd, hook = welt
    text = 'Falsche Marke im Kommentar: <!-- ks-sitzung A -->'
    (cwd / 'f').write_text(text, encoding='utf-8')
    befehl = {
        'inline': 'gh issue comment 3119 --body ' + shlex.quote(text),
        'datei': 'gh issue comment 3119 --body-file f',
        'stdin': "gh issue comment 3119 --body-file - <<'EOF'\n" + text + '\nEOF\n',
    }[form]
    result = neu(lauf(welt, monkeypatch, werkzeug, befehl=befehl, shell='bash'), werkzeug)
    original = text + ('\n' if form == 'stdin' else '')
    assert list(hook.kommentare(result, str(cwd))) == [
        ('3119', original + hook.absender_vormerkung.sitzungsmarke('test-adapter'))]
    assert lauf(welt, monkeypatch, werkzeug, befehl=result, shell='bash') == b''


# T6109 E1: Die Marke laeuft aus dem Werkzeug-Klon und gilt in denselben Repos wie der Codex-Einstieg.
def _repo(pfad):
    (pfad / '.git').mkdir(parents=True)
    return pfad


def _adapter_im_klon(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'scripts'))
    monkeypatch.syspath_prepend(str(REPO / 'scripts/hooks'))
    adapter = importlib.import_module('absender_marke_adapter')
    for name in ('KS_MAIN_ROOT', 'MAIN_ROOT', 'KS_FREMD_ABLAGE'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('KS_SYSTEM_ORT', str(tmp_path))
    klon = _repo(tmp_path / 'Bau_System.fremd' / 'ks-bau' / '_haupt')
    monkeypatch.setattr(adapter, '__file__', str(klon / 'scripts/hooks/absender_marke_adapter.py'))
    return adapter, klon


def test_marke_gilt_in_code_und_papier_ordner(tmp_path, monkeypatch):
    adapter, klon = _adapter_im_klon(tmp_path, monkeypatch)
    papier = _repo(tmp_path / 'Bau_System')
    arbeit = tmp_path / 'Bau_System.worktrees' / '7'
    zuordnung = papier / '.git' / 'worktrees' / '7'
    zuordnung.mkdir(parents=True)
    (zuordnung / 'commondir').write_text('../..', encoding='utf-8')
    (arbeit / 'unter').mkdir(parents=True)
    (arbeit / '.git').write_text('gitdir: ' + str(zuordnung), encoding='utf-8')
    for cwd in (klon, papier, arbeit / 'unter'):
        assert adapter._bau_system(str(cwd)), cwd
    # Aus dem Papier-Repo gestartet gilt sie ebenso im Werkzeug-Klon.
    monkeypatch.setattr(adapter, '__file__', str(papier / 'scripts/hooks/absender_marke_adapter.py'))
    assert adapter._bau_system(str(klon))


def test_marke_still_in_fremdem_repo(tmp_path, monkeypatch):
    adapter, _klon = _adapter_im_klon(tmp_path, monkeypatch)
    fremd = _repo(tmp_path / 'anderes')
    nebenan = _repo(tmp_path / 'Bau_System.fremd' / 'projekt' / '_haupt')
    (tmp_path / 'ohne_git').mkdir()
    for cwd in (fremd, nebenan, tmp_path / 'ohne_git'):
        assert not adapter._bau_system(str(cwd)), cwd
    # Ein Hauptordner ohne eigene Repo-Wurzel erlaubt das umgebende fremde Repo nicht.
    (tmp_path / '.git').mkdir()
    (tmp_path / 'Bau_System').mkdir()
    assert not adapter._bau_system(str(tmp_path / 'Bau_System'))


def test_marke_im_papier_ordner_ohne_ortsvariable(tmp_path, monkeypatch):
    adapter, klon = _adapter_im_klon(tmp_path, monkeypatch)
    monkeypatch.delenv('KS_SYSTEM_ORT')
    papier = _repo(tmp_path / 'Bau_System')
    assert adapter._bau_system(str(papier))
    assert adapter._bau_system(str(klon))
    # Ein anderes Repo daneben bleibt abgelehnt.
    assert not adapter._bau_system(str(_repo(tmp_path / 'anderes')))


# T6109 E1b: Kommentar-Dateien aus den Repos des Bau-Systems, Haken aus dem Werkzeug-Klon.
def _welt_mit_datei(tmp_path, monkeypatch):
    adapter, klon = _adapter_im_klon(tmp_path, monkeypatch)
    hook = adapter.kern
    temp = tmp_path / 'temp'  # Unterordner: sonst zaehlt alles unter tmp_path als Temp.
    temp.mkdir()
    monkeypatch.setattr(hook.tempfile, 'tempdir', str(temp))
    monkeypatch.setattr(hook, 'REPO_ORDNER', klon)
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.delenv('GH_REPO', raising=False)
    return adapter, hook


def _lauf_mit_datei(adapter, monkeypatch, cwd, ordner):
    datei = ordner / 'body.md'
    datei.write_text('ä x', encoding='utf-8')
    befehl = 'gh issue comment 3119 --body-file ' + shlex.quote(datei.as_posix())
    daten = dict(tool_name='Bash', tool_input={'command': befehl}, cwd=str(cwd),
                 sitzung='test-adapter', shell='bash')
    aus = io.BytesIO()
    with monkeypatch.context() as m:
        m.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(json.dumps(daten).encode()),
                                                 encoding='utf-8'))
        m.setattr(sys, 'stdout', io.TextIOWrapper(aus, encoding='utf-8'))
        assert adapter.main(['--werkzeug', 'codex', '--bau-system']) == 0
        return aus.getvalue()


def test_marke_bei_kommentar_datei_aus_papier_repo(tmp_path, monkeypatch):
    adapter, hook = _welt_mit_datei(tmp_path, monkeypatch)
    papier = _repo(tmp_path / 'Bau_System')
    arbeit = tmp_path / 'Bau_System.worktrees' / '7'
    zuordnung = papier / '.git' / 'worktrees' / '7'
    zuordnung.mkdir(parents=True)
    (zuordnung / 'commondir').write_text('../..', encoding='utf-8')
    arbeit.mkdir(parents=True)
    (arbeit / '.git').write_text('gitdir: ' + str(zuordnung), encoding='utf-8')
    erwartet = [('3119', 'ä x' + hook.absender_vormerkung.sitzungsmarke('test-adapter'))]
    for ordner in (papier, arbeit):
        roh = _lauf_mit_datei(adapter, monkeypatch, papier, ordner)
        assert roh, ordner
        assert list(hook.kommentare(neu(roh, 'codex'), str(papier))) == erwartet


def test_kommentar_datei_aus_fremdem_repo_bleibt_abgelehnt(tmp_path, monkeypatch, capsys):
    adapter, _hook = _welt_mit_datei(tmp_path, monkeypatch)
    papier = _repo(tmp_path / 'Bau_System')
    fremd = _repo(tmp_path / 'anderes')
    ohne_git = tmp_path / 'ohne_git'
    ohne_git.mkdir()
    for ordner in (fremd, ohne_git):
        assert _lauf_mit_datei(adapter, monkeypatch, papier, ordner) == b'', ordner
        assert 'datei_ausserhalb_repo_temp' in capsys.readouterr().err, ordner


@pytest.mark.parametrize('wert', ['', 'rel'])
def test_leere_oder_relative_ortsangabe_bleibt_still(tmp_path, monkeypatch, wert):
    adapter, klon = _adapter_im_klon(tmp_path, monkeypatch)
    (klon / '.git' / 'ks_hauptordner').write_text(wert, encoding='utf-8')
    for name in ('KS_SYSTEM_ORT', 'KS_MAIN_ROOT', 'MAIN_ROOT', 'KS_FREMD_ABLAGE'):
        monkeypatch.setenv(name, wert)
    fremd = _repo(tmp_path / 'arbeit' / 'rel' / 'Bau_System')
    monkeypatch.chdir(tmp_path / 'arbeit' if wert else fremd)
    assert all(ort.is_absolute() for ort in adapter._system_wurzeln())
    assert not adapter._bau_system(str(fremd))
