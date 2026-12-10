"""Hook: echte Parser-/Ablage-Pfade, kein gh/orca, kein Netz."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts' / 'hooks'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from start_hilfe import verborgen_kwargs  # noqa: E402
import absender_vormerker as hook  # noqa: E402
import absender_vormerkung as av  # noqa: E402
import ablage_zustand as az  # noqa: E402


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='startet den echten Hook als Kindprozess (subprocess.run) fuer den stdin-/UTF-8-Pfad; '
                         'ein StringIO-Ersatz prueft genau diesen Prozessweg nicht',
    zustaendig='ticket-3119',
)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv(av.SESSION_ENV, 'test-hook-sitzung')
    monkeypatch.delenv('GH_REPO', raising=False)
    return tmp_path


def lauf(monkeypatch, cwd, befehl):
    daten = {'tool_name': 'Bash', 'tool_input': {'command': befehl}, 'cwd': str(cwd)}
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(
        io.BytesIO(json.dumps(daten, ensure_ascii=False).encode('utf-8')),
        encoding='cp1252'))
    assert hook.main() == 0


@pytest.mark.parametrize('befehl,text', [
    ('gh issue comment 3119 --body "ä x"', 'ä x'),
    ("gh issue comment 3119 -b 'x $VAR'", 'x $VAR'),
    ('gh issue comment 3119 --body="x"', 'x'),
    ('gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -f body="x"', 'x'),
    ('gh api /repos/Hans-Henschel/kalter-stern/issues/3119/comments -X POST -F body=x', 'x'),
    ('gh issue comment 3119 --body "$(cat <<\'X\'\nä x\n2\nX\n)"', 'ä x\n2'),
    ("gh issue comment 3119 --body @'\nä x\n2\n'@", 'ä x\n2'),
    ('powershell -NoProfile -Command \'gh issue comment 3119 --body @"\nx\n"@\'', 'x'),
])
def test_lesbare_formen_erzeugen_echten_zettel(welt, monkeypatch, capsys, befehl, text):
    lauf(monkeypatch, welt, befehl)
    assert capsys.readouterr().out == ''
    assert av.verbrauche('3119', text, 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('form', ['--body-file "{pfad}"', '--body-file="{pfad}"',
                                  '-F body=@"{pfad}"', '--field=body=@"{pfad}"'])
def test_datei_formen(welt, monkeypatch, form):
    datei = welt / 'mit leerzeichen.txt'
    datei.write_bytes('ä\r\nx\n'.encode('utf-8'))
    prefix = ('gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments '
              if form.startswith(('-F', '--field')) else 'gh issue comment 3119 ')
    lauf(monkeypatch, welt, prefix + form.format(pfad=datei.name))
    assert av.verbrauche('3119', 'ä\nx', 'test-hook-sitzung', av.time.time())


@pytest.mark.parametrize('befehl', [
    'gh issue view 3119', 'gh issue comment 3119 --body-file -',
    'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -F body=@-',
    'gh issue comment 3119 --body "$VAR"',
    'gh issue comment 3119 --body "$(cat datei)"',
    'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -X PATCH -f body=x',
    'echo "gh issue comment 3119 --body x"',
    "gh issue comment 3119 --body 'gh issue comment 99 --body x'",
])
def test_unlesbar_oder_kein_kommentar(welt, monkeypatch, befehl):
    lauf(monkeypatch, welt, befehl)
    daten = az.lies(av.DATEI)
    # Ein gh-Befehl INNERHALB eines literalen Kommentartexts ist nur Text.
    if befehl.startswith("gh issue comment 3119 --body 'gh"):
        assert len(daten) == 1
        assert next(iter(daten)).startswith('3119:')
    else:
        assert daten == {}


def test_alle_gh_befehle_und_keine_im_text(welt, monkeypatch):
    lauf(monkeypatch, welt, 'gh issue comment 3119 --body "x; gh issue comment 99 --body y"; '
         'sleep 60 && gh api repos/Hans-Henschel/kalter-stern/issues/3120/comments -f body=z')
    assert len(az.lies(av.DATEI)) == 2
    assert av.verbrauche('3119', 'x; gh issue comment 99 --body y', 'test-hook-sitzung', av.time.time())
    assert av.verbrauche('3120', 'z', 'test-hook-sitzung', av.time.time())


def test_kaputtes_json_exit_null_ohne_stdout(welt, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(b'{kaputt')))
    assert hook.main() == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert ausgabe.err.count('\n') == 1


@pytest.mark.parametrize('prefix', ['echo ${#a}; ', 'echo a#b; '])
def test_r4_hash_im_wort_versteckt_kein_heredoc(welt, monkeypatch, prefix):
    lauf(monkeypatch, welt, prefix + "cat > x.md <<'EOF'\n"
         'gh issue comment 1 --body fremd\nEOF\n'
         'gh issue comment 1 --body echt')
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('prefix', ['', 'echo x; ', 'echo x & ', 'echo x | ', '('])
def test_r4_hash_am_wortanfang_ist_kommentar(welt, monkeypatch, prefix):
    lauf(monkeypatch, welt, prefix + "# <<'NICHT_OFFEN'\n"
         'gh issue comment 1 --body echt')
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('schreiben', [
    'printf NEU > f && ',  # Audit-Nachstellung 1
    'cat > f <<EOF\nNEU\nEOF\n',  # Audit-Nachstellung 2
    'printf NEU >>f; ',
    'printf NEU >./f; ',
    'printf NEU >"f"; ',
    'printf NEU | tee f; ',
    'printf NEU | tee -a f; ',
    'cp quelle f; ',
    'mv quelle ./f; ',
    'printf NEU > "$ZIEL"; ',  # unbestimmtes Ziel: keine Datei vormerken
])
@pytest.mark.parametrize('gh', ['gh issue comment 1 --body-file f',
                              'gh api repos/Hans-Henschel/kalter-stern/issues/1/comments -F body=@f'])
def test_r4_vorher_geschriebene_body_datei_nicht_vormerken(
        welt, monkeypatch, capsys, schreiben, gh):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    lauf(monkeypatch, welt, schreiben + gh + '; gh issue comment 1 --body echt')
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}  # insbesondere kein Zettel fuer ALT
    assert 'datei_im_aufruf_geschrieben' in capsys.readouterr().err


def test_r4_andere_datei_oder_schreiben_nach_gh_bleibt_lesbar(welt, monkeypatch):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    lauf(monkeypatch, welt, 'printf NEU > andere; '
         'gh issue comment 1 --body-file f; printf NEU > f')
    assert av.verbrauche('1', 'ALT', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


def test_r5_utf8_bytes_im_echten_prozess_ohne_utf8_modus(welt):
    # V1: Die stdin-Dekodierung muss am echten Prozess statt StringIO laufen.
    # 120 s gemaess H6: grosszuegiger Haenger-Schutz, kein Produkt-Limit.
    texte = ['Prüfung grün', 'Stand ✅ fertig — gut', 'Er sagt „ja”']
    daten = {'tool_name': 'Bash', 'cwd': str(welt), 'tool_input': {
        'command': '; '.join(f"gh issue comment 3119 --body '{text}'" for text in texte)}}
    env = dict(os.environ, PYTHONIOENCODING='cp1252', PYTHONUTF8='0')
    ergebnis = subprocess.run(
        [sys.executable, '-X', 'utf8=0', str(Path(hook.__file__).resolve())],
        input=json.dumps(daten, ensure_ascii=False).encode('utf-8'),
        capture_output=True, env=env, cwd=welt, timeout=120, **verborgen_kwargs())
    assert ergebnis.returncode == 0
    assert ergebnis.stdout == b''
    assert ergebnis.stderr == b''
    assert set(az.lies(av.DATEI)) == {
        f'3119:test-hook-sitzung:{av.fingerabdruck(text)}' for text in texte}
    for text in texte:
        assert av.verbrauche('3119', text, 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


def test_r5_ungueltige_utf8_bytes_kein_zettel_mit_grund(welt, monkeypatch, capsys):
    daten = b'{"tool_name":"Bash","tool_input":{"command":"gh issue comment 3119 --body \'\xff\'"}}'
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(daten), encoding='cp1252'))
    assert hook.main() == 0
    assert az.lies(av.DATEI) == {}
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert ausgabe.err == ('vormerkung_fehler: stdin_nicht_utf8; '
                           'Hook ohne Vormerkung; weckt wie bisher\n')


@pytest.mark.parametrize('ziel', ['/dev/null', 'NUL', 'nul'])
@pytest.mark.parametrize('befehl', [
    'gh issue comment 3119 --body-file f >{ziel}',
    'ls x 2>{ziel}; gh issue comment 3119 --body-file f',
    'gh issue comment 3119 --body-file f 2>{ziel}',
])
def test_r5_null_umleitung_sperrt_body_datei_nicht(welt, monkeypatch, capsys, ziel, befehl):
    (welt / 'f').write_text('Prüfung grün', encoding='utf-8')
    lauf(monkeypatch, welt, befehl.format(ziel=ziel))
    assert av.verbrauche('3119', 'Prüfung grün', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}
    assert capsys.readouterr().err == ''


@pytest.mark.parametrize('ziel', ['ausgabe', 'f', '"$ZIEL"'])
def test_r5_gh_umleitung_nur_echtes_oder_unbekanntes_body_ziel_sperrt(
        welt, monkeypatch, capsys, ziel):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    lauf(monkeypatch, welt, f'gh issue comment 3119 --body-file f >{ziel}')
    assert av.verbrauche('3119', 'ALT', 'test-hook-sitzung', av.time.time()) is (ziel == 'ausgabe')
    assert az.lies(av.DATEI) == {}
    assert ('datei_im_aufruf_geschrieben' in capsys.readouterr().err) is (ziel != 'ausgabe')


@pytest.mark.parametrize('quote', ['"', '', "'"])
def test_r5_backslash_zeilenumbruch_nach_bash_quoting(welt, monkeypatch, quote):
    text = 'a' + '\\' + '\n' + 'b'
    lauf(monkeypatch, welt, f'gh issue comment 3119 --body {quote}{text}{quote}')
    erwartet = text if quote == "'" else 'ab'
    assert set(az.lies(av.DATEI)) == {f'3119:test-hook-sitzung:{av.fingerabdruck(erwartet)}'}
    assert av.verbrauche('3119', erwartet, 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


def test_fehlende_variable_ist_still(welt, monkeypatch, capsys):
    monkeypatch.delenv(av.SESSION_ENV)
    lauf(monkeypatch, welt, 'gh issue comment 3119 --body x')
    assert az.lies(av.DATEI) == {}
    assert capsys.readouterr().out == ''


def test_nicht_schreibbare_ablage_exit_null(welt, monkeypatch, capsys):
    datei = welt / 'ablage_zustand' / 'kein_ordner'
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text('x', encoding='utf-8')
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(datei))
    lauf(monkeypatch, welt, 'gh issue comment 3119 --body x')
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert ausgabe.err.count('\n') == 1


@pytest.mark.parametrize('form', ['-f body=@"{pfad}"',
                                  '--raw-field=body=@"{pfad}"'])
def test_raw_field_at_ist_woertlich(welt, monkeypatch, form):
    ziel = welt / 'lesbar.txt'
    ziel.write_text('nicht der gesendete Text', encoding='utf-8')
    lauf(monkeypatch, welt,
         'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments '
         + form.format(pfad=ziel))
    assert av.verbrauche('3119', '@' + str(ziel), 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('repo_option', ['--repo other/repo', '-R other/repo',
                                        '--repo=other/repo', '-Rother/repo'])
def test_anderes_issue_repo_keine_vormerkung(welt, monkeypatch, repo_option):
    lauf(monkeypatch, welt, f'gh issue comment 3119 {repo_option} --body x')
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('repo_option', ['--repo Hans-Henschel/kalter-stern',
                                        '-R Hans-Henschel/kalter-stern',
                                        '--repo=hans-henschel/KALTER-STERN',
                                        '-RHans-Henschel/kalter-stern'])
def test_eigenes_issue_repo(welt, monkeypatch, repo_option):
    lauf(monkeypatch, welt, f'gh issue comment 3119 {repo_option} --body x')
    assert av.verbrauche('3119', 'x', 'test-hook-sitzung', av.time.time())


def test_anderes_api_repo_keine_vormerkung(welt, monkeypatch):
    lauf(monkeypatch, welt, 'gh api repos/other/repo/issues/3119/comments -f body=x')
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('prefix', ['gh issue comment 3119 --body-file ',
                                   'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -F body=@'])
def test_schluesselpfad_ausserhalb_wird_nicht_geoeffnet(welt, monkeypatch, capsys, prefix):
    # Nur gestellter, nicht existierender Pfad; niemals echte Zugangsdaten lesen.
    repo = welt / 'repo'
    temp = welt / 'temp'
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(temp))
    ziel = welt / 'privat' / 'config.txt'
    original_open = Path.open

    def bewacht(self, *args, **kwargs):
        assert self != ziel, 'verbotener Pfad wurde geoeffnet'
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', bewacht)
    lauf(monkeypatch, repo, prefix + f'"{ziel}"')
    assert az.lies(av.DATEI) == {}
    err = capsys.readouterr().err
    assert 'datei_ausserhalb_repo_temp' in err
    assert str(ziel) not in err


@pytest.mark.parametrize('ort', ['repo', 'temp'])
def test_erlaubte_wurzeln_lesen(welt, monkeypatch, ort):
    repo, temp = welt / 'repo', welt / 'temp'
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(temp))
    ziel = welt / ort / 'body.txt'
    ziel.parent.mkdir()
    ziel.write_text('erlaubter text', encoding='utf-8')
    lauf(monkeypatch, repo, f'gh issue comment 3119 --body-file "{ziel}"')
    assert av.verbrauche('3119', 'erlaubter text', 'test-hook-sitzung', av.time.time())


@pytest.mark.parametrize('name', ['.env', 'test.key'])
def test_deny_policy_basename_auch_im_temp(welt, monkeypatch, capsys, name):
    # Nicht anlegen: der Guard muss vor open greifen.
    lauf(monkeypatch, welt, f'gh issue comment 3119 --body-file "{welt / name}"')
    assert az.lies(av.DATEI) == {}
    assert 'datei_deny_policy' in capsys.readouterr().err


def test_deny_policy_pfad_auch_im_temp(welt, monkeypatch, capsys):
    policy = welt / 'policy.json'
    ziel = welt / 'anmeldung.json'
    policy.write_text(json.dumps({'resources': [{
        'category': 'secret-location', 'opencode_read_deny': [str(ziel)]
    }]}), encoding='utf-8')
    monkeypatch.setattr(hook, 'DENY_POLICY', policy)
    lauf(monkeypatch, welt, f'gh issue comment 3119 --body-file "{ziel}"')
    assert az.lies(av.DATEI) == {}
    assert 'datei_deny_policy' in capsys.readouterr().err


def test_symlink_aus_repo_nach_aussen(welt, monkeypatch, capsys):
    repo = welt / 'repo'
    repo.mkdir()
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt / 'temp'))
    ziel = welt / 'privat.txt'
    ziel.write_text('gestellter Inhalt', encoding='utf-8')
    link = repo / 'body.txt'
    try:
        link.symlink_to(ziel)
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 1314:
            pytest.skip('bewusst: Windows-Konto ohne Symlink-Recht')
        raise
    lauf(monkeypatch, repo, f'gh issue comment 3119 --body-file "{link}"')
    assert az.lies(av.DATEI) == {}
    assert 'datei_ausserhalb_repo_temp' in capsys.readouterr().err


def test_realpath_ausserhalb_wird_nicht_gelesen(welt, monkeypatch, capsys):
    repo = welt / 'repo'
    repo.mkdir()
    temp = welt / 'temp'
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(temp))
    # .. muss ebenso wie ein Link-Ziel vor dem Oeffnen aufgeloest werden.
    ziel = repo / '..' / 'privat' / 'config.txt'
    lauf(monkeypatch, repo, f'gh issue comment 3119 --body-file "{ziel}"')
    assert az.lies(av.DATEI) == {}
    assert 'datei_ausserhalb_repo_temp' in capsys.readouterr().err


def test_dateifehler_und_groessenlimit_laut(welt, monkeypatch, capsys):
    lauf(monkeypatch, welt, 'gh issue comment 3119 --body-file fehlt')
    assert 'vormerkung_fehler' in capsys.readouterr().err
    monkeypatch.setattr(hook, 'DATEI_MAX_BYTES', 2)
    (welt / 'text').write_text('123', encoding='utf-8')
    lauf(monkeypatch, welt, 'gh issue comment 3119 --body-file text')
    assert 'vormerkung_fehler' in capsys.readouterr().err
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('bezeichner,inhalt', [
    ("'EOF'", 'gh issue comment 1 --body nur-doku'),  # Audit R2-A woertlich
    ('EOF', 'gh issue comment 1 --body nur-doku'),
    ('-EOF', '\tgh issue comment 1 --body nur-doku'),
    ('"BELIEBIG-42!"', "it's\ngh issue comment 1 --body nur-doku"),
    ('ANDERER_TAG', "it's"),
])
def test_heredoc_daten_sind_keine_befehle_und_apostroph_stoppt_nicht(
        welt, monkeypatch, bezeichner, inhalt):
    tag = bezeichner.lstrip('-').strip("'\"")
    # Audit-Beispiel: cat > x.md <<'EOF' / gh ... nur-doku / EOF.
    befehl = (f'cat > x.md <<{bezeichner}\n{inhalt}\n{tag}\n'
              'gh issue comment 1 --body echt')
    lauf(monkeypatch, welt, befehl)
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}  # insbesondere kein Zettel fuer nur-doku


@pytest.mark.parametrize('bezeichner', ["'X'", 'EOF', '-EOF', '"TEXT-42!"'])
@pytest.mark.parametrize('form', ['cat', 'stdin', 'api-stdin'])
def test_heredoc_nur_als_kommentartext(welt, monkeypatch, bezeichner, form):
    tag = bezeichner.lstrip('-').strip("'\"")
    text = "it's\ngh issue comment 99 --body nur-doku"
    if form == 'cat':
        befehl = f'gh issue comment 1 --body "$(cat <<{bezeichner}\n{text}\n{tag}\n)"'
    elif form == 'stdin':
        befehl = f'gh issue comment 1 --body-file - <<{bezeichner}\n{text}\n{tag}\n'
    else:
        befehl = ('gh api repos/Hans-Henschel/kalter-stern/issues/1/comments '
                  f'-F body=@- <<{bezeichner}\n{text}\n{tag}\n')
    lauf(monkeypatch, welt, befehl)
    assert av.verbrauche('1', text, 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('form', ['cat', 'stdin'])
def test_unquoted_heredoc_expansion_bleibt_unlesbar(welt, monkeypatch, form):
    if form == 'cat':
        befehl = 'gh issue comment 1 --body "$(cat <<EOF\n$VAR\nEOF\n)"'
    else:
        befehl = 'gh issue comment 1 --body-file - <<EOF\n$VAR\nEOF\n'
    lauf(monkeypatch, welt, befehl + '; gh issue comment 1 --body echt')
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


def test_mehrere_heredocs_alle_inhalte_sind_daten(welt, monkeypatch):
    lauf(monkeypatch, welt,
         "cat <<'A' <<-B\ngh issue comment 1 --body nur-doku\nA\n"
         "\tit's\n\tB\ngh issue comment 1 --body echt")
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


def test_heredoc_tab_entfernung_fuer_stdin_text(welt, monkeypatch):
    lauf(monkeypatch, welt,
         "gh issue comment 1 --body-file - <<-'TEXT'\n\tit's\n\t\tzwei\n\tTEXT\n")
    assert av.verbrauche('1', "it's\nzwei", 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


def test_heredoc_beginnt_nicht_in_mehrzeiligem_header_zitat(welt, monkeypatch):
    lauf(monkeypatch, welt,
         "cat <<EOF 'mehr\nzeilig'\ngh issue comment 1 --body nur-doku\nEOF\n"
         'gh issue comment 1 --body echt')
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}


@pytest.mark.parametrize('pfadform', ['tmp', 'laufwerk'])
def test_git_bash_dateipfade_werden_vor_wurzelpruefung_uebersetzt(
        welt, monkeypatch, capsys, pfadform):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt))
    datei = welt / '…' / 'b.md'
    datei.parent.mkdir()
    datei.write_text('lesbar', encoding='utf-8')
    if pfadform == 'tmp':
        pfad = '/tmp/…/b.md'  # Audit R2-B woertlich
    else:
        pfad = '/' + datei.drive[0].lower() + datei.as_posix()[2:]
    lauf(monkeypatch, welt, f'gh issue comment 1 --body-file "{pfad}"')
    assert av.verbrauche('1', 'lesbar', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}
    assert capsys.readouterr().err == ''


def test_git_bash_temp_uebersetzung_umgeht_deny_policy_nicht(welt, monkeypatch, capsys):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt))
    # Nicht anlegen oder lesen: Guard muss vor dem Oeffnen greifen.
    lauf(monkeypatch, welt, 'gh issue comment 1 --body-file /tmp/test.key')
    assert az.lies(av.DATEI) == {}
    assert 'datei_deny_policy' in capsys.readouterr().err


def test_git_bash_laufwerk_uebersetzung_prueft_wurzel(welt, monkeypatch, capsys):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    monkeypatch.setattr(hook, 'REPO_ORDNER', welt / 'repo')
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt / 'temp'))
    datei = welt / 'ausserhalb.md'  # absichtlich nicht anlegen
    pfad = '/' + datei.drive[0].lower() + datei.as_posix()[2:]
    lauf(monkeypatch, welt, f'gh issue comment 1 --body-file "{pfad}"')
    assert az.lies(av.DATEI) == {}
    assert 'datei_ausserhalb_repo_temp' in capsys.readouterr().err


def test_git_bash_unbekannter_mount_hat_eigenen_fehlergrund(welt, monkeypatch, capsys):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    lauf(monkeypatch, welt, 'gh issue comment 1 --body-file /unbekannt/b.md')
    assert az.lies(av.DATEI) == {}
    assert 'datei_git_bash_pfad_unbekannt' in capsys.readouterr().err


@pytest.mark.parametrize('fehler', ['fehlt', 'gross', 'utf8'])
def test_dateifehler_stoppt_nicht_folgebefehl(welt, monkeypatch, capsys, fehler):
    if fehler == 'gross':
        monkeypatch.setattr(hook, 'DATEI_MAX_BYTES', 2)
        (welt / 'fehlt.md').write_bytes(b'123')
    elif fehler == 'utf8':
        (welt / 'fehlt.md').write_bytes(b'\xff')
    # Audit R2-C woertlich.
    lauf(monkeypatch, welt,
         'gh issue comment 1 --body-file fehlt.md; gh issue comment 1 --body zwei')
    assert av.verbrauche('1', 'zwei', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    grund = {'fehlt': 'datei_fehlt', 'gross': 'datei_zu_gross', 'utf8': 'datei_nicht_utf8'}[fehler]
    assert grund in ausgabe.err
    assert 'fehlt.md' not in ausgabe.err


def test_datei_entsteht_erst_im_befehl_folgender_kommentar_bleibt_lesbar(
        welt, monkeypatch, capsys):
    lauf(monkeypatch, welt,
         "cat > neu.md <<'EOF'\nnoch nicht vorhanden\nEOF\n"
         'gh issue comment 1 --body-file neu.md; gh issue comment 1 --body zwei')
    assert av.verbrauche('1', 'zwei', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}
    assert 'datei_im_aufruf_geschrieben' in capsys.readouterr().err


@pytest.mark.parametrize('cd', ['cd anders', 'pushd anders', 'Set-Location anders'])
def test_relative_datei_nach_cd_nicht_gegen_altes_cwd_lesen(welt, monkeypatch, capsys, cd):
    (welt / 'b.md').write_text('falscher alter Text', encoding='utf-8')
    lauf(monkeypatch, welt,
         f'{cd}; gh issue comment 1 --body-file b.md; gh issue comment 1 --body zwei')
    assert av.verbrauche('1', 'zwei', 'test-hook-sitzung', av.time.time())
    assert az.lies(av.DATEI) == {}
    assert 'datei_relativ_nach_cd' in capsys.readouterr().err


def test_absolute_datei_nach_cd_bleibt_lesbar(welt, monkeypatch):
    datei = welt / 'b.md'
    datei.write_text('absolut', encoding='utf-8')
    lauf(monkeypatch, welt, f'cd anders; gh issue comment 1 --body-file "{datei}"')
    assert av.verbrauche('1', 'absolut', 'test-hook-sitzung', av.time.time())


@pytest.mark.parametrize('repo,flag,erwartet', [
    ('other/repo', '', False),
    ('other/repo', '--repo Hans-Henschel/kalter-stern', True),
    ('HANS-HENSCHEL/KALTER-STERN', '', True),
    ('Hans-Henschel/kalter-stern', '--repo other/repo', False),
])
def test_gh_repo_ohne_flag_nur_vergleichen_nicht_ausgeben(
        welt, monkeypatch, capsys, repo, flag, erwartet):
    monkeypatch.setenv('GH_REPO', repo)
    lauf(monkeypatch, welt, f'gh issue comment 1 {flag} --body echt')
    assert av.verbrauche('1', 'echt', 'test-hook-sitzung', av.time.time()) is erwartet
    assert az.lies(av.DATEI) == {}
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert repo not in ausgabe.err
