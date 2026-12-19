"""Hook: echte Parser-/Marken-Pfade, kein gh/orca, kein Netz.

W10.3, Hans-Go G2: Vormerk-Effekte entfallen. Die bisherigen Parser-Faelle
pruefen jetzt den wirklich ausgegebenen Versandtext statt des Merkzettels.
"""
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
from herzschlag import marke_abtrennen  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='startet den echten Hook als Kindprozess fuer stdin-/UTF-8',
    zustaendig='ticket-3119',
)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv(av.SESSION_ENV, 'test-hook-sitzung')
    monkeypatch.delenv('GH_REPO', raising=False)
    monkeypatch.setattr(hook.tempfile, 'tempdir', str(tmp_path))
    return tmp_path


def lauf(monkeypatch, cwd, befehl):
    """Fuehrt den Hook aus; Rueckgabe sind nur tatsaechlich markierte Kommentare."""
    daten = {'tool_name': 'Bash', 'tool_input': {'command': befehl}, 'cwd': str(cwd)}
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(
        io.BytesIO(json.dumps(daten, ensure_ascii=False).encode('utf-8')), encoding='cp1252'))
    aus = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
    with monkeypatch.context() as m:
        m.setattr(sys, 'stdout', aus)
        assert hook.main() == 0
    roh = aus.buffer.getvalue().decode('utf-8')
    sys.stdout.write(roh)  # capsys-Vertraege der Parser-Tests bleiben erhalten.
    assert not list(Path(cwd).rglob('absender.json'))
    if not roh:
        return []
    neu = json.loads(roh)['hookSpecificOutput']['updatedInput']['command']
    paare = []
    for nr, text in hook.kommentare(neu, str(cwd)):
        original, sitzung = marke_abtrennen(text)
        if sitzung is not None:
            assert sitzung == os.environ[av.SESSION_ENV]
            assert text == original + av.sitzungsmarke(sitzung)
            paare.append((nr, original))
    return paare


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
    assert lauf(monkeypatch, welt, befehl) == [('3119', text)]
    assert capsys.readouterr().err == ''


@pytest.mark.parametrize('form', ['--body-file "{pfad}"', '--body-file="{pfad}"',
                                  '-F body=@"{pfad}"', '--field=body=@"{pfad}"'])
def test_datei_formen(welt, monkeypatch, form):
    datei = welt / 'mit leerzeichen.txt'
    datei.write_bytes('ä\r\nx\n'.encode())
    prefix = ('gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments '
              if form.startswith(('-F', '--field')) else 'gh issue comment 3119 ')
    assert lauf(monkeypatch, welt, prefix + form.format(pfad=datei.name)) == [('3119', 'ä\r\nx\n')]
    assert datei.read_bytes() == 'ä\r\nx\n'.encode()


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
    erwartet = [('3119', 'gh issue comment 99 --body x')] if befehl.startswith(
        "gh issue comment 3119 --body 'gh") else []
    assert lauf(monkeypatch, welt, befehl) == erwartet


def test_alle_gh_befehle_und_keine_im_text(welt, monkeypatch):
    assert lauf(monkeypatch, welt, 'gh issue comment 3119 --body "x; gh issue comment 99 --body y"; '
                'sleep 60 && gh api repos/Hans-Henschel/kalter-stern/issues/3120/comments -f body=z') == [
                    ('3119', 'x; gh issue comment 99 --body y'), ('3120', 'z')]


def test_kaputtes_json_exit_null_ohne_stdout(welt, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(b'{kaputt')))
    assert hook.main() == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.out == '' and ausgabe.err.count('\n') == 1


@pytest.mark.parametrize('prefix', ['echo ${#a}; ', 'echo a#b; '])
def test_r4_hash_im_wort_versteckt_kein_heredoc(welt, monkeypatch, prefix):
    assert lauf(monkeypatch, welt, prefix + "cat > x.md <<'EOF'\n"
                'gh issue comment 1 --body fremd\nEOF\n'
                'gh issue comment 1 --body echt') == [('1', 'echt')]


@pytest.mark.parametrize('prefix', ['', 'echo x; ', 'echo x & ', 'echo x | ', '('])
def test_r4_hash_am_wortanfang_ist_kommentar(welt, monkeypatch, prefix):
    assert lauf(monkeypatch, welt, prefix + "# <<'NICHT_OFFEN'\n"
                'gh issue comment 1 --body echt') == [('1', 'echt')]


@pytest.mark.parametrize('schreiben', [
    'printf NEU > f && ', 'cat > f <<EOF\nNEU\nEOF\n', 'printf NEU >>f; ',
    'printf NEU >./f; ', 'printf NEU >"f"; ', 'printf NEU | tee f; ',
    'printf NEU | tee -a f; ', 'cp quelle f; ', 'mv quelle ./f; ', 'printf NEU > "$ZIEL"; ',
])
@pytest.mark.parametrize('gh', ['gh issue comment 1 --body-file f',
                              'gh api repos/Hans-Henschel/kalter-stern/issues/1/comments -F body=@f'])
def test_r4_vorher_geschriebene_body_datei_nicht_vormerken(welt, monkeypatch, capsys, schreiben, gh):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    assert lauf(monkeypatch, welt, schreiben + gh + '; gh issue comment 1 --body echt') == [('1', 'echt')]
    assert 'datei_im_aufruf_geschrieben' in capsys.readouterr().err


def test_r4_andere_datei_oder_schreiben_nach_gh_bleibt_lesbar(welt, monkeypatch):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    assert lauf(monkeypatch, welt, 'printf NEU > andere; '
                'gh issue comment 1 --body-file f; printf NEU > f') == [('1', 'ALT')]


def test_r5_utf8_bytes_im_echten_prozess_ohne_utf8_modus(welt):
    # V1/H6: echter stdin-Dekodierungspfad, 120 s grosszuegiger Haenger-Schutz.
    texte = ['Prüfung grün', 'Stand ✅ fertig — gut', 'Er sagt „ja”']
    daten = {'tool_name': 'Bash', 'cwd': str(welt), 'tool_input': {
        'command': '; '.join(f"gh issue comment 3119 --body '{text}'" for text in texte)}}
    ergebnis = subprocess.run(
        [sys.executable, '-X', 'utf8=0', str(Path(hook.__file__).resolve())],
        input=json.dumps(daten, ensure_ascii=False).encode('utf-8'), capture_output=True,
        env=dict(os.environ, PYTHONIOENCODING='cp1252', PYTHONUTF8='0'), cwd=welt,
        timeout=120, **verborgen_kwargs())
    assert ergebnis.returncode == 0 and ergebnis.stderr == b''
    neu = json.loads(ergebnis.stdout.decode('utf-8'))['hookSpecificOutput']['updatedInput']['command']
    assert list(hook.kommentare(neu, str(welt))) == [
        ('3119', text + av.sitzungsmarke('test-hook-sitzung')) for text in texte]
    for text in texte:
        assert text.encode('utf-8') in ergebnis.stdout
    assert not list(welt.rglob('absender.json'))


def test_r5_ungueltige_utf8_bytes_kein_zettel_mit_grund(welt, monkeypatch, capsys):
    daten = b'{"tool_name":"Bash","tool_input":{"command":"gh issue comment 3119 --body \'\xff\'"}}'
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(daten), encoding='cp1252'))
    assert hook.main() == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ''
    assert ausgabe.err == ('vormerkung_fehler: stdin_nicht_utf8; '
                           'Hook ohne Vormerkung; weckt wie bisher\n')
    assert not list(welt.rglob('absender.json'))


@pytest.mark.parametrize('ziel', ['/dev/null', 'NUL', 'nul'])
@pytest.mark.parametrize('befehl', [
    'gh issue comment 3119 --body-file f >{ziel}',
    'ls x 2>{ziel}; gh issue comment 3119 --body-file f',
    'gh issue comment 3119 --body-file f 2>{ziel}',
])
def test_r5_null_umleitung_sperrt_body_datei_nicht(welt, monkeypatch, capsys, ziel, befehl):
    (welt / 'f').write_text('Prüfung grün', encoding='utf-8')
    assert lauf(monkeypatch, welt, befehl.format(ziel=ziel)) == [('3119', 'Prüfung grün')]
    assert capsys.readouterr().err == ''


@pytest.mark.parametrize('ziel', ['ausgabe', 'f', '"$ZIEL"'])
def test_r5_gh_umleitung_nur_echtes_oder_unbekanntes_body_ziel_sperrt(welt, monkeypatch, capsys, ziel):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    assert lauf(monkeypatch, welt, f'gh issue comment 3119 --body-file f >{ziel}') == (
        [('3119', 'ALT')] if ziel == 'ausgabe' else [])
    assert ('datei_im_aufruf_geschrieben' in capsys.readouterr().err) is (ziel != 'ausgabe')


@pytest.mark.parametrize('quote', ['"', '', "'"])
def test_r5_backslash_zeilenumbruch_nach_bash_quoting(welt, monkeypatch, quote):
    text = 'a' + '\\' + '\n' + 'b'
    assert lauf(monkeypatch, welt, f'gh issue comment 3119 --body {quote}{text}{quote}') == [
        ('3119', text if quote == "'" else 'ab')]


def test_fehlende_variable_ist_still(welt, monkeypatch, capsys):
    monkeypatch.delenv(av.SESSION_ENV)
    assert lauf(monkeypatch, welt, 'gh issue comment 3119 --body x') == []
    assert capsys.readouterr().out == ''


def test_nicht_schreibbare_ablage_exit_null(welt, monkeypatch, capsys):
    datei = welt / 'ablage_zustand' / 'kein_ordner'
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text('x', encoding='utf-8')
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(datei))
    assert lauf(monkeypatch, welt, 'gh issue comment 3119 --body x') == [('3119', 'x')]
    # W11.3.4: nur das neue Metadaten-Protokoll scheitert, Versand bleibt markiert.
    assert 'vormerkung_fehler: protokoll_schreibfehler' in capsys.readouterr().err


@pytest.mark.parametrize('form', ['-f body=@"{pfad}"', '--raw-field=body=@"{pfad}"'])
def test_raw_field_at_ist_woertlich(welt, monkeypatch, form):
    ziel = welt / 'lesbar.txt'
    ziel.write_text('nicht der gesendete Text', encoding='utf-8')
    assert lauf(monkeypatch, welt, 'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments '
                + form.format(pfad=ziel)) == [('3119', '@' + str(ziel))]


@pytest.mark.parametrize('repo_option', ['--repo other/repo', '-R other/repo',
                                        '--repo=other/repo', '-Rother/repo'])
def test_anderes_issue_repo_keine_vormerkung(welt, monkeypatch, repo_option):
    assert lauf(monkeypatch, welt, f'gh issue comment 3119 {repo_option} --body x') == []


@pytest.mark.parametrize('repo_option', ['--repo Hans-Henschel/kalter-stern',
                                        '-R Hans-Henschel/kalter-stern',
                                        '--repo=hans-henschel/KALTER-STERN', '-RHans-Henschel/kalter-stern'])
def test_eigenes_issue_repo(welt, monkeypatch, repo_option):
    assert lauf(monkeypatch, welt, f'gh issue comment 3119 {repo_option} --body x') == [('3119', 'x')]


def test_anderes_api_repo_keine_vormerkung(welt, monkeypatch):
    assert lauf(monkeypatch, welt, 'gh api repos/other/repo/issues/3119/comments -f body=x') == []


@pytest.mark.parametrize('prefix', ['gh issue comment 3119 --body-file ',
                                   'gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments -F body=@'])
def test_schluesselpfad_ausserhalb_wird_nicht_geoeffnet(welt, monkeypatch, capsys, prefix):
    repo, temp = welt / 'repo', welt / 'temp'
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(temp))
    ziel = welt / 'privat' / 'config.txt'  # nur gestellter, nicht existierender Pfad
    original_open = Path.open

    def bewacht(self, *args, **kwargs):
        assert self != ziel, 'verbotener Pfad wurde geoeffnet'
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', bewacht)
    assert lauf(monkeypatch, repo, prefix + f'"{ziel}"') == []
    err = capsys.readouterr().err
    assert 'datei_ausserhalb_repo_temp' in err and str(ziel) not in err


@pytest.mark.parametrize('ort', ['repo', 'temp'])
def test_erlaubte_wurzeln_lesen(welt, monkeypatch, ort):
    repo, temp = welt / 'repo', welt / 'temp'
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(temp))
    # Die echte Markenkopie braucht den gestellten Temp-Ordner ebenfalls.
    repo.mkdir()
    temp.mkdir()
    ziel = welt / ort / 'body.txt'
    ziel.write_text('erlaubter text', encoding='utf-8')
    assert lauf(monkeypatch, repo, f'gh issue comment 3119 --body-file "{ziel}"') == [
        ('3119', 'erlaubter text')]


@pytest.mark.parametrize('name', ['.env', 'test.key'])
def test_deny_policy_basename_auch_im_temp(welt, monkeypatch, capsys, name):
    assert lauf(monkeypatch, welt, f'gh issue comment 3119 --body-file "{welt / name}"') == []
    assert 'datei_deny_policy' in capsys.readouterr().err


def test_deny_policy_pfad_auch_im_temp(welt, monkeypatch, capsys):
    policy, ziel = welt / 'policy.json', welt / 'anmeldung.json'
    policy.write_text(json.dumps({'resources': [{
        'category': 'secret-location', 'opencode_read_deny': [str(ziel)]}]}), encoding='utf-8')
    monkeypatch.setattr(hook, 'DENY_POLICY', policy)
    assert lauf(monkeypatch, welt, f'gh issue comment 3119 --body-file "{ziel}"') == []
    assert 'datei_deny_policy' in capsys.readouterr().err


def test_symlink_aus_repo_nach_aussen(welt, monkeypatch, capsys):
    repo = welt / 'repo'
    repo.mkdir()
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt / 'temp'))
    ziel, link = welt / 'privat.txt', repo / 'body.txt'
    ziel.write_text('gestellter Inhalt', encoding='utf-8')
    try:
        link.symlink_to(ziel)
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 1314:
            pytest.skip('bewusst: Windows-Konto ohne Symlink-Recht')
        raise
    assert lauf(monkeypatch, repo, f'gh issue comment 3119 --body-file "{link}"') == []
    assert 'datei_ausserhalb_repo_temp' in capsys.readouterr().err


def test_realpath_ausserhalb_wird_nicht_gelesen(welt, monkeypatch, capsys):
    repo = welt / 'repo'
    repo.mkdir()
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt / 'temp'))
    ziel = repo / '..' / 'privat' / 'config.txt'
    assert lauf(monkeypatch, repo, f'gh issue comment 3119 --body-file "{ziel}"') == []
    assert 'datei_ausserhalb_repo_temp' in capsys.readouterr().err


def test_dateifehler_und_groessenlimit_laut(welt, monkeypatch, capsys):
    assert lauf(monkeypatch, welt, 'gh issue comment 3119 --body-file fehlt') == []
    assert 'vormerkung_fehler' in capsys.readouterr().err
    monkeypatch.setattr(hook, 'DATEI_MAX_BYTES', 2)
    (welt / 'text').write_text('123', encoding='utf-8')
    assert lauf(monkeypatch, welt, 'gh issue comment 3119 --body-file text') == []
    assert 'vormerkung_fehler' in capsys.readouterr().err


@pytest.mark.parametrize('bezeichner,inhalt', [
    ("'EOF'", 'gh issue comment 1 --body nur-doku'),
    ('EOF', 'gh issue comment 1 --body nur-doku'),
    ('-EOF', '\tgh issue comment 1 --body nur-doku'),
    ('"BELIEBIG-42!"', "it's\ngh issue comment 1 --body nur-doku"), ('ANDERER_TAG', "it's"),
])
def test_heredoc_daten_sind_keine_befehle_und_apostroph_stoppt_nicht(
        welt, monkeypatch, bezeichner, inhalt):
    tag = bezeichner.lstrip('-').strip("'\"")
    assert lauf(monkeypatch, welt, f'cat > x.md <<{bezeichner}\n{inhalt}\n{tag}\n'
                'gh issue comment 1 --body echt') == [('1', 'echt')]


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
    # W10.3: vorher normalisierte der Fingerabdruck rstrip(); jetzt bytegenau.
    # Command substitution entfernt das letzte LF, direktes stdin behaelt es.
    assert lauf(monkeypatch, welt, befehl) == [('1', text if form == 'cat' else text + '\n')]


@pytest.mark.parametrize('form', ['cat', 'stdin'])
def test_unquoted_heredoc_expansion_bleibt_unlesbar(welt, monkeypatch, form):
    befehl = ('gh issue comment 1 --body "$(cat <<EOF\n$VAR\nEOF\n)"' if form == 'cat'
              else 'gh issue comment 1 --body-file - <<EOF\n$VAR\nEOF\n')
    assert lauf(monkeypatch, welt, befehl + '; gh issue comment 1 --body echt') == [('1', 'echt')]


def test_mehrere_heredocs_alle_inhalte_sind_daten(welt, monkeypatch):
    assert lauf(monkeypatch, welt,
                "cat <<'A' <<-B\ngh issue comment 1 --body nur-doku\nA\n"
                "\tit's\n\tB\ngh issue comment 1 --body echt") == [('1', 'echt')]


def test_heredoc_tab_entfernung_fuer_stdin_text(welt, monkeypatch):
    assert lauf(monkeypatch, welt,
                "gh issue comment 1 --body-file - <<-'TEXT'\n\tit's\n\t\tzwei\n\tTEXT\n") == [('1', "it's\nzwei\n")]
    # W10.3: stdin behaelt sein letztes LF; kein rstrip()-Fingerabdruck mehr.


def test_heredoc_beginnt_nicht_in_mehrzeiligem_header_zitat(welt, monkeypatch):
    assert lauf(monkeypatch, welt,
                "cat <<EOF 'mehr\nzeilig'\ngh issue comment 1 --body nur-doku\nEOF\n"
                'gh issue comment 1 --body echt') == [('1', 'echt')]


@pytest.mark.parametrize('pfadform', ['tmp', 'laufwerk'])
def test_git_bash_dateipfade_werden_vor_wurzelpruefung_uebersetzt(welt, monkeypatch, capsys, pfadform):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt))
    datei = welt / '…' / 'b.md'
    datei.parent.mkdir()
    datei.write_text('lesbar', encoding='utf-8')
    pfad = '/tmp/…/b.md' if pfadform == 'tmp' else '/' + datei.drive[0].lower() + datei.as_posix()[2:]
    assert lauf(monkeypatch, welt, f'gh issue comment 1 --body-file "{pfad}"') == [('1', 'lesbar')]
    assert capsys.readouterr().err == ''


def test_git_bash_temp_uebersetzung_umgeht_deny_policy_nicht(welt, monkeypatch, capsys):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt))
    assert lauf(monkeypatch, welt, 'gh issue comment 1 --body-file /tmp/test.key') == []
    assert 'datei_deny_policy' in capsys.readouterr().err


def test_git_bash_laufwerk_uebersetzung_prueft_wurzel(welt, monkeypatch, capsys):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    monkeypatch.setattr(hook, 'REPO_ORDNER', welt / 'repo')
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt / 'temp'))
    datei = welt / 'ausserhalb.md'
    pfad = '/' + datei.drive[0].lower() + datei.as_posix()[2:]
    assert lauf(monkeypatch, welt, f'gh issue comment 1 --body-file "{pfad}"') == []
    assert 'datei_ausserhalb_repo_temp' in capsys.readouterr().err


def test_git_bash_unbekannter_mount_hat_eigenen_fehlergrund(welt, monkeypatch, capsys):
    if hook.os.name != 'nt':
        pytest.skip('bewusst: Git-Bash-Laufwerksabbildung ist Windows-spezifisch')
    assert lauf(monkeypatch, welt, 'gh issue comment 1 --body-file /unbekannt/b.md') == []
    assert 'datei_git_bash_pfad_unbekannt' in capsys.readouterr().err


@pytest.mark.parametrize('fehler', ['fehlt', 'gross', 'utf8'])
def test_dateifehler_stoppt_nicht_folgebefehl(welt, monkeypatch, capsys, fehler):
    if fehler == 'gross':
        monkeypatch.setattr(hook, 'DATEI_MAX_BYTES', 2)
        (welt / 'fehlt.md').write_bytes(b'123')
    elif fehler == 'utf8':
        (welt / 'fehlt.md').write_bytes(b'\xff')
    assert lauf(monkeypatch, welt,
                'gh issue comment 1 --body-file fehlt.md; gh issue comment 1 --body zwei') == [('1', 'zwei')]
    ausgabe = capsys.readouterr()
    neu = json.loads(ausgabe.out)['hookSpecificOutput']['updatedInput']['command']
    assert list(hook.kommentare(neu, str(welt)))[-1] == ('1', 'zwei' + av.sitzungsmarke('test-hook-sitzung'))
    grund = {'fehlt': 'datei_fehlt', 'gross': 'datei_zu_gross', 'utf8': 'datei_nicht_utf8'}[fehler]
    assert grund in ausgabe.err and 'fehlt.md' not in ausgabe.err


def test_datei_entsteht_erst_im_befehl_folgender_kommentar_bleibt_lesbar(welt, monkeypatch, capsys):
    assert lauf(monkeypatch, welt,
                "cat > neu.md <<'EOF'\nnoch nicht vorhanden\nEOF\n"
                'gh issue comment 1 --body-file neu.md; gh issue comment 1 --body zwei') == [('1', 'zwei')]
    assert 'datei_im_aufruf_geschrieben' in capsys.readouterr().err


@pytest.mark.parametrize('cd', ['cd anders', 'pushd anders', 'Set-Location anders'])
def test_relative_datei_nach_cd_nicht_gegen_altes_cwd_lesen(welt, monkeypatch, capsys, cd):
    (welt / 'b.md').write_text('falscher alter Text', encoding='utf-8')
    assert lauf(monkeypatch, welt,
                f'{cd}; gh issue comment 1 --body-file b.md; gh issue comment 1 --body zwei') == [('1', 'zwei')]
    assert 'datei_relativ_nach_cd' in capsys.readouterr().err


# W11.3.4: (1), (3), (4), (5), (9); Rueckverfolgung im Bau-Bericht.
def test_w11_cd_absolut_liest_neues_ziel(welt, monkeypatch):
    ziel = welt / 'neu mit leerzeichen'
    ziel.mkdir()
    (welt / 'b.md').write_text('falsch', encoding='utf-8')
    (ziel / 'b.md').write_text('richtig', encoding='utf-8')
    assert lauf(monkeypatch, welt, f'cd "{ziel.as_posix()}" && gh issue comment 1 --body-file b.md') == [('1', 'richtig')]


@pytest.mark.parametrize('cd', ['cd "$x"', 'cd', 'cd anders', 'popd'])
def test_w11_cd_unsicher_bleibt_abgelehnt(welt, monkeypatch, capsys, cd):
    (welt / 'b.md').write_text('alt', encoding='utf-8')
    assert lauf(monkeypatch, welt, f'{cd} && gh issue comment 1 --body-file b.md') == []
    assert 'datei_relativ_nach_cd' in capsys.readouterr().err


def test_w11_protokoll_je_kommentar(welt, monkeypatch):
    assert lauf(monkeypatch, welt, 'echo x; gh issue comment 1 --body ja; cd anders; '
                'gh issue comment 2 --body-file b.md') == [('1', 'ja')]
    import ablage_zustand
    pfad = Path(ablage_zustand.pfad('absender_hook.jsonl'))
    zeilen = [json.loads(z) for z in pfad.read_text(encoding='utf-8').splitlines()]
    assert [(z['ticket'], z['ergebnis'], z.get('grund')) for z in zeilen] == [
        ('1', 'marke', None), ('2', 'ohne_marke', 'datei_relativ_nach_cd')]
    assert all(z['werkzeug'] == 'claude' and z['zeit'] for z in zeilen)
    assert all(set(z) <= {'zeit', 'werkzeug', 'ticket', 'ergebnis', 'grund'} for z in zeilen)
    print('W11 Hook-Zeilenbytes:', [len(z) for z in pfad.read_bytes().splitlines(keepends=True)])


def test_w11_protokollfehler_fail_open(welt, monkeypatch, capsys):
    def kaputt(*args, **kwargs):
        raise OSError('nur Test')
    monkeypatch.setattr(hook.ablage_zustand, 'anhaengen', kaputt)
    assert lauf(monkeypatch, welt, 'gh issue comment 1 --body ja') == [('1', 'ja')]
    assert 'vormerkung_fehler:' in capsys.readouterr().err


def test_w11_heredoc_nach_cd_gleiches_schreibziel(welt, monkeypatch, capsys):
    ziel = welt / 'neu'
    ziel.mkdir()
    befehl = (f'cd "{ziel.as_posix()}" && cat > _runtime/antwort_mini.md <<\'EOF\'\n'
              'Text\nEOF\ngh issue comment 3119 --body-file _runtime/antwort_mini.md')
    gesehen = []
    original = hook._dateiziel
    def merken(*args, **kwargs):
        wert = original(*args, **kwargs)
        gesehen.append(wert)
        return wert
    monkeypatch.setattr(hook, '_dateiziel', merken)
    assert lauf(monkeypatch, welt, befehl) == []
    erwartet = (ziel / '_runtime/antwort_mini.md').resolve()
    assert gesehen == [erwartet, erwartet]
    err = capsys.readouterr().err
    assert 'datei_relativ_nach_cd' not in err
    assert 'datei_im_aufruf_geschrieben' in err


def test_absolute_datei_nach_cd_bleibt_lesbar(welt, monkeypatch):
    datei = welt / 'b.md'
    datei.write_text('absolut', encoding='utf-8')
    assert lauf(monkeypatch, welt, f'cd anders; gh issue comment 1 --body-file "{datei}"') == [('1', 'absolut')]


@pytest.mark.parametrize('repo,flag,erwartet', [
    ('other/repo', '', False), ('other/repo', '--repo Hans-Henschel/kalter-stern', True),
    ('HANS-HENSCHEL/KALTER-STERN', '', True), ('Hans-Henschel/kalter-stern', '--repo other/repo', False),
])
def test_gh_repo_ohne_flag_nur_vergleichen_nicht_ausgeben(welt, monkeypatch, capsys, repo, flag, erwartet):
    monkeypatch.setenv('GH_REPO', repo)
    assert lauf(monkeypatch, welt, f'gh issue comment 1 {flag} --body echt') == ([('1', 'echt')] if erwartet else [])
    ausgabe = capsys.readouterr()
    if erwartet:
        neu = json.loads(ausgabe.out)['hookSpecificOutput']['updatedInput']['command']
        assert list(hook.kommentare(neu, str(welt))) == [('1', 'echt' + av.sitzungsmarke('test-hook-sitzung'))]
    else:
        assert ausgabe.out == ''
    assert repo not in ausgabe.err


def test_marke_befehl_liefert_denselben_befehl_wie_privater_kern(welt, monkeypatch):
    # Nur die Temp-Datei-Systemgrenze deterministisch machen: Parser und
    # _marken_kopie schreiben/lesen echt, ohne zufaellige Namen zu vergleichen.
    kopie = welt / 'markierte kopie.md'
    monkeypatch.setattr(hook.tempfile, 'NamedTemporaryFile',
                        lambda **kwargs: kopie.open('wb'))
    sitzung = 'oeffentlicher-kern-test'
    cwd = welt / 'arbeitsordner'
    cwd.mkdir()
    (cwd / 'body.md').write_text('aus cwd', encoding='utf-8')
    inline = 'gh issue comment 3119 --body "x"'
    ohne_treffer = 'gh issue view 3119'
    datei = 'gh issue comment 3119 --body-file body.md'

    for befehl, powershell in [(inline, False), (ohne_treffer, False),
                              (inline, True), (datei, False)]:
        erwartet = hook._markierter_befehl(befehl, str(cwd), sitzung,
                                          powershell=powershell)
        if befehl == datei or powershell:
            assert kopie.read_text(encoding='utf-8') == (
                ('aus cwd' if befehl == datei else 'x') + av.sitzungsmarke(sitzung))
        # Den oeffentlichen Default ebenfalls pruefen, nicht immer explizit False.
        neu = (hook.marke_befehl(befehl, str(cwd), sitzung, powershell=True)
               if powershell else hook.marke_befehl(befehl, str(cwd), sitzung))
        assert neu == erwartet
        if befehl == ohne_treffer:
            assert neu == befehl
        else:
            assert neu != befehl
            assert list(hook.kommentare(neu, str(cwd))) == [
                ('3119', ('aus cwd' if befehl == datei else 'x') + av.sitzungsmarke(sitzung))]

    assert hook.marke_befehl(inline, str(cwd), sitzung, powershell=True) != (
        hook.marke_befehl(inline, str(cwd), sitzung, powershell=False))
