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


def lauf(monkeypatch, cwd, befehl, *, heredoc=False):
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
            assert text == original + av.sitzungsmarke(sitzung) + ('\n' if heredoc else '')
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
    # Gemischte Kette: beide Kommentare im selben Aufruf pruefen; lauf() bleibt
    # fuer reine Heredoc-/Bestandspfade jeweils bytegenau, ohne entweder/oder.
    befehl = ("cat > neu.md <<'EOF'\nnoch nicht vorhanden\nEOF\n"
              'gh issue comment 1 --body-file neu.md; gh issue comment 1 --body zwei')
    neu = hook.marke_befehl(befehl, str(welt), 'test-hook-sitzung')
    assert list(hook.kommentare(neu, str(welt))) == [
        ('1', 'noch nicht vorhanden\n' + av.sitzungsmarke('test-hook-sitzung') + '\n'),
        ('1', 'zwei' + av.sitzungsmarke('test-hook-sitzung'))]
    assert 'datei_im_aufruf_geschrieben' not in capsys.readouterr().err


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
    # Nur die Hook-Phase beobachten: lauf() liest den neuen Befehl danach
    # erneut. Diese zweite Phase darf die bisherige Zwei-Ziele-Pruefung nicht
    # vermischen; geprueft wird unveraendert der Schreib- und der Lese-Pfad.
    with monkeypatch.context() as m:
        m.setattr(hook, '_dateiziel', merken)
        neu = hook.marke_befehl(befehl, str(welt), 'test-hook-sitzung')
    erwartet = (ziel / '_runtime/antwort_mini.md').resolve()
    assert gesehen == [erwartet, erwartet]
    assert neu != befehl
    assert lauf(monkeypatch, welt, befehl, heredoc=True) == [('3119', 'Text\n')]
    err = capsys.readouterr().err
    assert 'datei_relativ_nach_cd' not in err
    assert 'datei_im_aufruf_geschrieben' not in err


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


# W11.4: Fehler/RED und naechster Bestand stehen jeweils im Plan-Testeintrag.
def _w114(trenner='&&', tag="'EOF'", text='Text\n', ziel='f', prefix='', zwischen=''):
    endwort = tag.lstrip('-').strip("\"'")
    gh = f'{zwischen}gh issue comment 3119 --body-file {ziel}'
    if trenner == '\n':
        return f'{prefix}cat > {ziel} <<{tag}\n{text}{endwort}\n{gh}'
    return f'{prefix}cat > {ziel} <<{tag} {trenner} {gh}\n{text}{endwort}\n'


def _w114_gesperrt(welt, befehl):
    assert hook.marke_befehl(befehl, str(welt), 'test-hook-sitzung') == befehl
    assert list(hook.kommentare(befehl, str(welt))) == []


# T1 | Plan W11.4 Testliste „T1“ | neu zusätzlich: Marke im Heredoc, `--body-file f` unverändert (Vergleich des umgeschriebenen Befehls).
def test_w114_zitiertes_heredoc_und_kette_neue_datei_bekommt_marke(welt, monkeypatch, capsys):
    befehl = _w114()
    assert lauf(monkeypatch, welt, befehl, heredoc=True) == [('3119', 'Text\n')]
    neu = json.loads(capsys.readouterr().out)['hookSpecificOutput']['updatedInput']['command']
    assert neu == befehl.replace('Text\nEOF', 'Text\n' + av.sitzungsmarke('test-hook-sitzung') + '\nEOF')
    assert '--body-file f' in neu


# T2 | Plan W11.4 Testliste „T2“ | RED alt: `[]`.
@pytest.mark.parametrize('tag', ['"EOF"', "-'EOF'"])
def test_w114_doppelt_zitiertes_heredoc_bekommt_marke(welt, monkeypatch, tag):
    befehl = _w114(tag=tag)
    if tag.startswith('-'):
        befehl = befehl.replace('\nEOF\n', '\n\tEOF\n')
    assert lauf(monkeypatch, welt, befehl, heredoc=True) == [('3119', 'Text\n')]


# T3 | Plan W11.4 Testliste „T3“ | aufgelöst wird gegen das `cd`-Ziel (`gesehen == [erwartet, erwartet]` wie `:492`).
@pytest.mark.parametrize('trenner', ['&&', ';', '\n'])
def test_w114_cd_vorspann_relativer_pfad_bekommt_marke(welt, monkeypatch, trenner):
    ziel = welt / 'neu'
    ziel.mkdir()
    assert lauf(monkeypatch, welt, _w114(trenner, prefix=f'cd "{ziel.as_posix()}" && '),
                heredoc=True) == [('3119', 'Text\n')]
    _w114_gesperrt(welt, _w114(trenner, prefix=f'cd "{ziel.as_posix()}"; '))


# T4 | Plan W11.4 Testliste „T4“ | Grün auf altem Stand (Schutz-Test, kein RED).
@pytest.mark.parametrize('text', ['Text\n', '$X\n'])
def test_w114_unquotiertes_heredoc_bleibt_gesperrt(welt, text):
    _w114_gesperrt(welt, _w114(tag='EOF', text=text))


# T6 | Plan W11.4 Testliste „T6“ | Gegenprobe: Befehl bleibt unverändert.
@pytest.mark.parametrize('trenner', [';', '||', '|', '&'])
def test_w114_trenner_ausser_und_sperrt(welt, trenner):
    if trenner == ';':
        (welt / 'f').write_text('ALT', encoding='utf-8')
    _w114_gesperrt(welt, _w114(trenner))


# T7 | Plan W11.4 Testliste „T7“ | ebenso `false && cat > f <<'EOF' && gh …`.
@pytest.mark.parametrize('vorhanden', [False, True])
@pytest.mark.parametrize('trenner', ['&&', ';', '\n'])
def test_w114_vorangestelltes_false_sperrt(welt, vorhanden, trenner):
    if vorhanden:
        (welt / 'f').write_text('ALT', encoding='utf-8')
    _w114_gesperrt(welt, _w114(trenner, prefix='false && '))


# T8 | Plan W11.4 Testliste „T8“ | Grün auf altem Stand (Schutz-Test).
@pytest.mark.parametrize('zwischen', ['printf X >> f && ', 'tee -a f && ', 'sed -i s/a/b/ f && ',
                                     'gh issue view 1 > f && ', 'gh issue view 1 > "$ZIEL" && '])
def test_w114_zwischenschreibung_oder_zwischenbefehl_sperrt(welt, zwischen):
    _w114_gesperrt(welt, _w114(zwischen=zwischen))


# T9 | Plan W11.4 Testliste „T9“ | RED alt: stderr enthält `datei_im_aufruf_geschrieben` statt `datei_zu_gross` (`AssertionError`).
def test_w114_heredoc_ueber_grenze_datei_zu_gross(welt, monkeypatch, capsys):
    monkeypatch.setattr(hook, 'DATEI_MAX_BYTES', 2)
    _w114_gesperrt(welt, _w114(text='ä\n'))
    assert 'datei_zu_gross' in capsys.readouterr().err


# T10 | Plan W11.4 Testliste „T10“ | Grün auf altem Stand (Schutz-Test).
def test_w114_zwei_schreiber_in_kette_sperrt(welt):
    befehl = "cat > f <<'A' && cat > f <<'B' && gh issue comment 3119 --body-file f\nEins\nA\nZwei\nB\n"
    _w114_gesperrt(welt, befehl)


# T13 | Plan W11.4 Testliste „T13“ | **kein** Zeit-Grenzwert im Test (keine neue Stoppuhr; V7/V8).
def test_w114_laufzeit_heredoc_pfad(welt, monkeypatch):
    import time
    # Systemgrenze Log-I/O isolieren: gemessen wird der Parser, kein Ablage-Lauf.
    monkeypatch.setattr(hook, '_protokoll', lambda *a, **kw: None)
    befehle = ['gh issue comment 3119 --body Text', _w114(), _w114(';')]
    zeiten = []
    for befehl in befehle:
        start = time.perf_counter()
        for _ in range(1000):
            hook.marke_befehl(befehl, str(welt), 'test-hook-sitzung')
        zeiten.append((time.perf_counter() - start) * 1000 / 1000)
    print('T13 ms/Aufruf ohne, &&, ;:', zeiten,
          'Delta &&, ;:', [zeit - zeiten[0] for zeit in zeiten[1:]])


# T15 | Plan W11.4 Testliste „T15“ | neu: Marke im Heredoc, `--body-file f` unverändert.
def test_w114_form_b_neue_datei_zeilenumbruch_bekommt_marke(welt, monkeypatch, capsys):
    befehl = _w114('\n')
    assert lauf(monkeypatch, welt, befehl, heredoc=True) == [('3119', 'Text\n')]
    neu = json.loads(capsys.readouterr().out)['hookSpecificOutput']['updatedInput']['command']
    assert neu == befehl.replace('Text\nEOF', 'Text\n' + av.sitzungsmarke('test-hook-sitzung') + '\nEOF')


# T16 | Plan W11.4 Testliste „T16“ | RED alt: `[]`.
def test_w114_form_b_semikolon_bekommt_marke(welt, monkeypatch, capsys):
    befehl = _w114(';')
    assert lauf(monkeypatch, welt, befehl, heredoc=True) == [('3119', 'Text\n')]
    neu = json.loads(capsys.readouterr().out)['hookSpecificOutput']['updatedInput']['command']
    assert neu == befehl.replace('Text\nEOF', 'Text\n' + av.sitzungsmarke('test-hook-sitzung') + '\nEOF')


# T17 | Plan W11.4 Testliste „T17“ | Sperre bleibt (Schutz); den neuen Grund prüft T21.
@pytest.mark.parametrize('trenner', [';', '\n'])
def test_w114_form_b_vorhandene_datei_bleibt_gesperrt(welt, trenner):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    _w114_gesperrt(welt, _w114(trenner))


# T18 | Plan W11.4 Testliste „T18“ | Grün auf altem Stand (Schutz-Test).
@pytest.mark.parametrize('art', ['verzeichnis', 'symlink'])
def test_w114_form_b_verzeichnis_oder_haengende_verknuepfung_zaehlt_als_vorhanden(welt, monkeypatch, art):
    ziel = welt / 'f'
    if art == 'verzeichnis':
        ziel.mkdir()
    else:
        try:
            ziel.symlink_to(welt / 'fehlt')
        except OSError as exc:
            if getattr(exc, 'winerror', None) != 1314:
                raise
            original = os.path.lexists
            monkeypatch.setattr(os.path, 'lexists', lambda p: Path(p) == ziel or original(p))
    _w114_gesperrt(welt, _w114(';'))


# T19 | Plan W11.4 Testliste „T19“ | Grün auf altem Stand (Schutz-Test).
@pytest.mark.parametrize('prefix,zwischen', [('', 'echo x; '), ('mkdir -p d; ', ''), ('export X=1; ', '')])
def test_w114_form_b_zwischenbefehl_oder_fremder_vorspann_sperrt(welt, prefix, zwischen):
    _w114_gesperrt(welt, _w114(';', prefix=prefix, zwischen=zwischen))
    # Subshell-Klammern sind kein erlaubter cd-Vorspann/Zwischenbefehl.
    if not prefix:
        _w114_gesperrt(welt, '( ' + _w114('\n').replace('EOF\n', 'EOF\n); '))


# T20 | Plan W11.4 Testliste „T20“ | Grün auf altem Stand (Beleg für das Rest-Risiko, kein RED).
def test_w114_form_b_datei_entsteht_nach_hook_ohne_falschmarke(welt):
    from test_absender_vormerkung_schwer import _w114_bash_lauf
    befehl = _w114(';')
    neu = hook.marke_befehl(befehl, str(welt), 'test-hook-sitzung')
    (welt / 'f').write_bytes(b'fremder Inhalt')
    # Ein unbeschreibbarer Ordner verhindert auf POSIX NICHT das Ueberschreiben
    # einer vorhandenen Datei. noclobber erzwingt denselben cat-Fehler ohne
    # Plattform-/Administratorrechte und ist eine ausdrueckliche Plan-Grenze.
    p = _w114_bash_lauf(welt, neu, vorspann='set -C\n')
    assert p.returncode == 0
    assert p.stderr
    assert (welt / 'gesendet').read_bytes() == b'fremder Inhalt'
    assert av.marke_abtrennen((welt / 'gesendet').read_text(encoding='utf-8')) == (
        'fremder Inhalt', None)


# T21 | Plan W11.4 Testliste „T21“ | RED alt: stderr (und Protokollzeile `grund`) enthält `datei_im_aufruf_geschrieben` statt `heredoc_form_b_datei_vorhanden`.
def test_w114_form_b_vorhandene_datei_meldet_zaehlbaren_grund(welt, capsys):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    befehl = _w114(';')
    assert hook.marke_befehl(befehl, str(welt), 'test-hook-sitzung') == befehl
    assert 'heredoc_form_b_datei_vorhanden' in capsys.readouterr().err
    zeilen = Path(hook.ablage_zustand.pfad(hook.PROTOKOLL_NAME)).read_text(encoding='utf-8').splitlines()
    assert json.loads(zeilen[-1])['grund'] == 'heredoc_form_b_datei_vorhanden'


# T22 | Plan W11.4 Testliste „T22“ | RED alt: Befehl unverändert (keine Marke im Heredoc).
@pytest.mark.parametrize('trenner', ['&&', ';'])
@pytest.mark.parametrize('ze', ['\n', '\r\n'])
def test_w114_marke_ist_letzte_zeile_vor_endwort_und_im_kernformat(welt, trenner, ze):
    befehl = _w114(trenner).replace('\n', ze)
    neu = hook.marke_befehl(befehl, str(welt), 'test-hook-sitzung')
    erwartet = 'Text' + ze + av.sitzungsmarke('test-hook-sitzung') + ze
    assert neu == befehl.replace('Text' + ze, erwartet)
    assert list(hook._literale(neu)[1].values()) == [erwartet]
    assert av.marke_abtrennen(erwartet) == ('Text' + ze, 'test-hook-sitzung')
    assert av.marke_abtrennen('Text' + ze) == ('Text' + ze, None)
    # Mehrere gh-Gruppen: eine Einfuegung je Heredoc, keine doppelte Marke.
    doppelt = _w114(zwischen='gh issue comment 3119 --body-file f && ')
    assert hook.marke_befehl(doppelt, str(welt), 'test-hook-sitzung').count('<!-- ks-sitzung') == 1


# T23 | Plan W11.4 Testliste „T23“ | schlägt rot, wenn die Einfügung einen leeren Text markiert.
def test_w114_leerer_heredoc_bleibt_unmarkiert(welt, capsys):
    _w114_gesperrt(welt, _w114(text=''))
    assert 'datei_im_aufruf_geschrieben' in capsys.readouterr().err


# T25 | Plan W11.4 Testliste „T25“ | Schutz-Test, grün auf altem Stand (Sperre bleibt).
@pytest.mark.parametrize('secret', [False, True])
def test_w114_heredoc_ziel_ausserhalb_repo_temp_und_secret_bleibt_gesperrt(welt, monkeypatch, capsys, secret):
    if secret:
        ziel, grund = '.env', 'datei_deny_policy'
    else:
        monkeypatch.setattr(hook, 'REPO_ORDNER', welt / 'repo')
        monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(welt / 'temp'))
        ziel, grund = 'f', 'datei_ausserhalb_repo_temp'
    _w114_gesperrt(welt, _w114(ziel=ziel))
    assert grund in capsys.readouterr().err


# T26 | Plan W11.4 Testliste „T26“ | RED nur für den Grund, nicht fürs Verhalten.
def test_w114_und_kette_vorhandene_datei_bleibt_gesperrt(welt, capsys):
    (welt / 'f').write_text('ALT', encoding='utf-8')
    _w114_gesperrt(welt, _w114())
    assert 'heredoc_form_b_datei_vorhanden' in capsys.readouterr().err


# T27 | dieser Auftrag, F1 | T27: `2>&1`, `| tail -1`, `|| true`, `2>&1 | tail -1`, `&` hinter gh → markiert.
@pytest.mark.parametrize('nachlauf', ['2>&1', '| tail -1', '|| true', '2>&1 | tail -1', '&'])
def test_w114_t27_nachlauf_gh(welt, nachlauf):
    # Naechster: T1; nur neu: ausgehender unsicherer Trenner entwertet gh nicht.
    befehl = _w114('\n') + ' ' + nachlauf
    assert list(hook.kommentare(befehl, str(welt))) == [('3119', 'Text\n')]
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    assert neu == befehl.replace('Text\nEOF', 'Text\n' + av.sitzungsmarke('B') + '\nEOF')


# T28 | dieser Auftrag, F1 | T28: danach folgendes zweites gh mit derselben Datei → gesperrt.
@pytest.mark.parametrize('nachlauf', ['2>&1', '| tail -1', '|| true', '2>&1 | tail -1', '&'])
def test_w114_t28_nachlauf_sperrt_folgendes_gh(welt, nachlauf):
    # Naechster: T22; nur neu: Lesbarkeit endet NACH dem ersten gh.
    befehl = _w114('\n') + ' ' + nachlauf + '\ngh issue comment 3120 --body-file f'
    assert list(hook.kommentare(befehl, str(welt), mit_unlesbar=True)) == [
        ('3119', 'Text\n'), ('3120', None)]
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    assert neu == befehl.replace('Text\nEOF', 'Text\n' + av.sitzungsmarke('B') + '\nEOF')


# T29 | dieser Auftrag, F2 | Sonst bleibt der Befehl unverändert, mit dem zählbaren Grund `heredoc_ziel_bleibende_datei`.
@pytest.mark.parametrize('ziel,erlaubt', [('docs/x.md', False), ('x.md', False),
                                        ('_runtime/x.md', True), ('TEMP', True)])
def test_w114_t29_nur_wegwerf_ziel(welt, monkeypatch, capsys, ziel, erlaubt):
    # Naechster: T25; nur neu: erlaubter Repo-Ort ist nicht zwingend Wegwerf-Ort.
    repo, temp = welt / 'repo', welt / 'temp'
    repo.mkdir()
    temp.mkdir()
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(temp))
    if ziel == 'TEMP':
        ziel = (temp / 'x.md').as_posix()
    befehl = _w114(ziel=ziel)
    neu = hook.marke_befehl(befehl, str(repo), 'B')
    assert (neu != befehl) is erlaubt
    assert list(hook.kommentare(befehl, str(repo))) == [('3119', 'Text\n')]
    if not erlaubt:
        assert 'heredoc_ziel_bleibende_datei' in capsys.readouterr().err
        log = Path(hook.ablage_zustand.pfad(hook.PROTOKOLL_NAME)).read_text(encoding='utf-8')
        assert json.loads(log.splitlines()[-1])['grund'] == 'heredoc_ziel_bleibende_datei'


# T30 | dieser Auftrag, F3 | T30: zweites Senden derselben markierten Datei → genau eine Marke.
def test_w114_t30_markierte_datei_erneut_senden(welt):
    # Naechster: T22; nur neu: erneutes Senden ohne Heredoc-Schreiber, im Claude-Kern.
    datei = welt / 'f'
    datei.write_text('Text' + av.sitzungsmarke('B'), encoding='utf-8')
    befehl = 'gh issue comment 3119 --body-file f'
    assert hook.marke_befehl(befehl, str(welt), 'B') == befehl
    datei.write_text('Text' + av.sitzungsmarke('B') * 2, encoding='utf-8')
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    assert list(hook.kommentare(neu, str(welt))) == [('3119', 'Text' + av.sitzungsmarke('B'))]


# T31 | dieser Auftrag, F3 | Trägt der Text am Ende schon Marken, werden sie vor dem Markieren abgetrennt (`marke_abtrennen()` wiederholt anwenden) und durch genau die eigene ersetzt;
@pytest.mark.parametrize('form', ['inline', 'datei', 'stdin', 'pipe', 'heredoc'])
@pytest.mark.parametrize('anzahl', [1, 2])
def test_w114_t31_fremde_endmarke_im_kern(welt, form, anzahl):
    # Naechster: T30; nur neu: fremde Kennung in allen Kern-Transportformen.
    import shlex
    text = 'Text' + av.sitzungsmarke('A') * anzahl
    (welt / 'f').write_text(text, encoding='utf-8')
    befehl = {
        'inline': 'gh issue comment 3119 --body ' + shlex.quote(text),
        'datei': 'gh issue comment 3119 --body-file f',
        'stdin': "gh issue comment 3119 --body-file - <<'EOF'\n" + text + '\nEOF\n',
        'pipe': "cat <<'EOF' | gh issue comment 3119 --body-file -\n" + text + '\nEOF\n',
        'heredoc': _w114(text=text + '\n', ziel='neu'),
    }[form]
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    if form == 'heredoc':
        assert neu == befehl
    else:
        assert list(hook.kommentare(neu, str(welt))) == [('3119', 'Text' + av.sitzungsmarke('B'))]
        assert hook.marke_befehl(neu, str(welt), 'B') == neu


# T32 | dieser Auftrag, F3 | T32: Marke mitten im Text zitiert → bleibt, eigene kommt ans Ende.
def test_w114_t32_zitierte_marke_bleibt(welt):
    # Naechster: Adapter 08; nur neu: zitierte Marke darf Markieren nicht verhindern.
    import shlex
    text = 'Zitat:' + av.sitzungsmarke('A') + '\nweiter'
    befehl = 'gh issue comment 3119 --body ' + shlex.quote(text)
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    assert list(hook.kommentare(neu, str(welt))) == [('3119', text + av.sitzungsmarke('B'))]
    assert hook.marke_befehl(neu, str(welt), 'B') == neu


# T33 | dieser Auftrag, F4 | T33: PermissionError im Existenz-Test → der zweite Inline-Kommentar behält seine Marke.
@pytest.mark.parametrize('fehler', [PermissionError, ValueError])
@pytest.mark.parametrize('naht', ['lexists', 'exists'])
def test_w114_t33_existenzfehler_isoliert(welt, monkeypatch, fehler, naht):
    # Naechster: test_dateifehler_stoppt_nicht_folgebefehl; nur neu: Fehler VOR _kommentar.
    original = os.path.lexists if naht == 'lexists' else Path.exists

    def kaputt(p, *a, **kw):
        if Path(p) == welt / 'f':
            raise fehler('test')
        return original(p, *a, **kw)

    if naht == 'lexists':
        monkeypatch.setattr(os.path, 'lexists', kaputt)
    else:
        monkeypatch.setattr(Path, 'exists', kaputt)
    befehl = _w114() + '\ngh issue comment 3120 --body Zwei'
    assert list(hook.kommentare(befehl, str(welt), mit_unlesbar=True)) == [
        ('3119', None), ('3120', 'Zwei')]
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    assert list(hook.kommentare(neu, str(welt), mit_unlesbar=True)) == [
        ('3119', None), ('3120', 'Zwei' + av.sitzungsmarke('B'))]


# T34 | dieser Auftrag, F5 | T34: fehlender Ordner, altes `f` im Ausgangsordner, `gh` nach Zeilenumbruch → gesperrt, auch für den Wächter.
def test_w114_t34_fehlgeschlagenes_cd(welt):
    # Naechster: T3; nur neu: absolutes cd-Ziel existiert NICHT.
    (welt / 'f').write_text('ALT', encoding='utf-8')
    befehl = _w114('\n', prefix=f'cd "{(welt / "fehlt").as_posix()}" && ')
    assert list(hook.kommentare(befehl, str(welt), mit_unlesbar=True)) == [('3119', None)]
    assert hook.marke_befehl(befehl, str(welt), 'B') == befehl


# T35 | dieser Auftrag, G1 | Mehrere bestätigte eigene Kommentare mit derselben Datei bleiben erlaubt.
@pytest.mark.parametrize('nachlauf,erlaubt', [
    ('; gh issue comment 3120 --repo fremd/repo --body-file f', False),
    ('; gh pr create --body-file f', False),
    ('; git commit -F f', False),
    ('; cat f', False),
    ('; cp f kopie', False),
    ('; git add f', False),
    # H1 ersetzt G1 ausdruecklich: Variable ohne Dateinamen ist Rest-Risiko,
    # keine V7-Gruen-Reparatur (Router-Entscheid 2026-12-21).
    ('; cat "$DATEI"', True),
    ('; cp "$(printf f)" kopie', False),
    ('; gh issue comment 3120 --body-file f', True),
    (' && echo ok', True),
    (' | tail -1', True),
    (' && echo "$TEXT"', True),
    (' | tail "$ANZAHL"', True),
    ('; gh pr create --title "$TITEL" --body-file anders', True),
    ('; cat anders', True),
])
def test_w114_t35_datei_mehrfach_verwendet(welt, nachlauf, erlaubt, capsys):
    # Naechster T22/T27: nur neu: andere Verwendung derselben Datei NACH gh.
    befehl = _w114('\n') + nachlauf
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    if erlaubt:
        assert neu == befehl.replace('Text\nEOF', 'Text\n' + av.sitzungsmarke('B') + '\nEOF')
        assert neu.count('<!-- ks-sitzung B -->') == 1
    else:
        assert neu == befehl
        assert 'heredoc_datei_mehrfach_verwendet' in capsys.readouterr().err
        log = Path(hook.ablage_zustand.pfad(hook.PROTOKOLL_NAME)).read_text(encoding='utf-8')
        assert json.loads(log.splitlines()[0])['grund'] == 'heredoc_datei_mehrfach_verwendet'


# T38 | dieser Auftrag, H1 | T38 markiert: `2>/dev/null` hinter gh; `| grep -o '/issues/.*'`; danach `gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments --jq '.[-1].id'`; danach neue Zeile `cd scripts && ls`; danach `rm -f` auf die Datei.
@pytest.mark.parametrize('nachlauf', [
    ' 2>/dev/null',
    " | grep -o '/issues/.*'",
    "; gh api repos/Hans-Henschel/kalter-stern/issues/3119/comments --jq '.[-1].id'",
    '\ncd scripts && ls',
    '; rm -f _runtime/a.md',
])
def test_w114_t38_harmloser_nachlauf(welt, nachlauf):
    # Naechster T27: nur neu: fremde Pfade/API/cd und erlaubte rm-Gruppe.
    (welt / '_runtime').mkdir()
    befehl = _w114(ziel='_runtime/a.md') + nachlauf
    assert hook.marke_befehl(befehl, str(welt), 'B') == befehl.replace(
        'Text\nEOF', 'Text\n' + av.sitzungsmarke('B') + '\nEOF')


# T39 | dieser Auftrag, H1 | Auch Vorkommen innerhalb von Anführungszeichen und `$( … )` zählen.
@pytest.mark.parametrize('nachlauf', [
    '; gh pr create --title T --body "$(cat _runtime/a.md)"',
    '; echo "$(cat _runtime/a.md)" >> docs/log.md',
    "; bash -c 'git commit -F _runtime/a.md'",
    '; cat "_runtime/A.MD"',
    '; cat "_runtime/"a.md',
])
def test_w114_t39_dateiname_in_zitaten(welt, nachlauf, capsys):
    # Naechster T35: nur neu: Name innerhalb Textoption/Zitat und ohne Pfadgleichheit.
    (welt / '_runtime').mkdir()
    befehl = _w114(ziel='_runtime/a.md') + nachlauf
    assert hook.marke_befehl(befehl, str(welt), 'B') == befehl
    assert 'heredoc_datei_mehrfach_verwendet' in capsys.readouterr().err


# T40 | dieser Auftrag, H2 | T40: `mkdir -p "<abs>/neu" && cd "<abs>/neu" && echo x > log.txt && gh issue comment 3119 --body-file "<abs>/a.md"` mit vorhandener `a.md` → markiert wie vor W11.4 (auf Commit cde9766fb4 grün), und der Übergabe-Wächter liest den Text.
def test_w114_t40_mkdir_cd_vorhandene_body_datei(welt):
    # Naechster T34: nur neu: normale Bestandsdatei trotz erst spaeter angelegtem cwd.
    datei = welt / 'a.md'
    datei.write_text('Text', encoding='utf-8')
    befehl = (f'mkdir -p "{(welt / "neu").as_posix()}" && '
              f'cd "{(welt / "neu").as_posix()}" && echo x > log.txt && '
              f'gh issue comment 3119 --body-file "{datei.as_posix()}"')
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    assert neu != befehl
    assert list(hook.kommentare(neu, str(welt))) == [('3119', 'Text' + av.sitzungsmarke('B'))]
    assert datei.read_text(encoding='utf-8') == 'Text'


# T36 | dieser Auftrag, G2 | Für Ziele im Repo zählt `_runtime` nur als erste Komponente relativ zur Repo-Wurzel des Ziels bzw. des cwd, nicht irgendwo im absoluten Pfad.
@pytest.mark.parametrize('ziel,erlaubt', [('docs/neu.md', False),
                                        ('docs/_runtime/neu.md', False),
                                        ('_runtime/neu.md', True)])
def test_w114_t36_klon_unter_runtime(welt, monkeypatch, capsys, ziel, erlaubt):
    # Naechster T29: nur neu: Repo-Wurzel selbst liegt unter fremdem _runtime.
    repo = welt / '_runtime' / 'praxis_lauf' / 'x' / '3119'
    repo.mkdir(parents=True)
    (repo / 'docs').mkdir()
    (repo / '_runtime').mkdir()
    temp = welt / 'nur_temp'
    temp.mkdir()
    monkeypatch.setattr(hook, 'REPO_ORDNER', repo)
    monkeypatch.setattr(hook.tempfile, 'gettempdir', lambda: str(temp))
    assert not repo.is_relative_to(temp)
    befehl = _w114(ziel=ziel)
    neu = hook.marke_befehl(befehl, str(repo), 'B')
    if erlaubt:
        assert neu == befehl.replace('Text\nEOF', 'Text\n' + av.sitzungsmarke('B') + '\nEOF')
    else:
        assert neu == befehl
        assert 'heredoc_ziel_bleibende_datei' in capsys.readouterr().err


# T37 | dieser Auftrag, G3 | Eine Marke am Ende einer Textzeile und ein Text, der nur aus einer Marke besteht, bleiben vollständig erhalten; die eigene Marke kommt dahinter.
@pytest.mark.parametrize('form', ['inline', 'datei', 'stdin'])
@pytest.mark.parametrize('text', ['Falsche Marke im Kommentar: <!-- ks-sitzung A -->',
                                 '<!-- ks-sitzung A -->'])
def test_w114_t37_zitierte_endmarke(welt, form, text):
    # Naechster T31/T32: nur neu: Zitat am Textende ohne eigenen Markenabsatz.
    import shlex
    (welt / 'f').write_text(text, encoding='utf-8')
    befehl = {
        'inline': 'gh issue comment 3119 --body ' + shlex.quote(text),
        'datei': 'gh issue comment 3119 --body-file f',
        'stdin': "gh issue comment 3119 --body-file - <<'EOF'\n" + text + '\nEOF\n',
    }[form]
    original = text + ('\n' if form == 'stdin' else '')
    neu = hook.marke_befehl(befehl, str(welt), 'B')
    assert list(hook.kommentare(neu, str(welt))) == [('3119', original + av.sitzungsmarke('B'))]
    assert (welt / 'f').read_text(encoding='utf-8') == text
    assert hook.marke_befehl(neu, str(welt), 'B') == neu
