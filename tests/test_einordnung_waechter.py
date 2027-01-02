"""W-RG-4 Abnahme 1-6,9: echte sh, ausschliesslich umgelenkte Mitschrift.

V1-Abweichung: der Auftrag verlangt echte sh-Aufrufe auch fuer Fehler und Messung.
RB-E11 (#2916): die Hook-Laeufe nutzen als cwd ein Wegwerf-Repo ohne Ticket-Zweig (Halte-Tafel gilt dann `an`,
kein Netz); die Tafel-Faelle laufen in Prozess mit Attrappen der zwei Lese-Funktionen.
"""
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV_ORDNER = _ort_wurzeln.ARCHIV_ORDNER

HOOK = ROOT / "scripts/hooks/einordnung_waechter.sh"
SH = shutil.which("sh")
# 120 s | tests/test_mainfolder.py H6-Vorbild | haengender Test rot, kein Betriebs-Limit.
TEST_TIMEOUT = 120
pytestmark = pytest.mark.schwer(warum_nicht_leichter="Auftrag: echte sh inkl. Absturz-Schichten",
                              zustaendig="ticket-1308")


def _git_still(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", timeout=TEST_TIMEOUT, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr


def _repo(tmp_path, zweig="arbeit"):
    """Wegwerf-Repo `tmp_path/repo` mit der einen gefuehrten Datei `scripts/einordnung.py` auf Zweig `zweig`."""
    repo = tmp_path / "repo"
    if not repo.exists():
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts/einordnung.py").write_text("x = 1\n", encoding="utf-8")
        _git_still(repo, "init", "-q")
        _git_still(repo, "symbolic-ref", "HEAD", "refs/heads/" + zweig)
        _git_still(repo, "add", "scripts/einordnung.py")
        _git_still(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                   "commit", "-q", "--no-verify", "-m", "stand")
    return repo


def _deny(stdout):
    """Die eine erlaubte Ausgabe: genau eine JSON-Zeile mit `permissionDecision: "deny"`."""
    assert len(stdout.splitlines()) == 1, stdout
    daten = json.loads(stdout)
    assert set(daten) == {"hookSpecificOutput"}
    aus = daten["hookSpecificOutput"]
    assert set(aus) == {"hookEventName", "permissionDecision", "permissionDecisionReason"}
    assert aus["hookEventName"] == "PreToolUse" and aus["permissionDecision"] == "deny"
    return aus


def _laut(stdout):
    # #5640: Ausfall-Durchlass muss genau eine laute stdout-JSON-Zeile liefern.
    assert len(stdout.splitlines()) == 1, stdout
    daten = json.loads(stdout)
    assert set(daten) == {"systemMessage", "hookSpecificOutput"}
    specific = daten["hookSpecificOutput"]
    assert set(specific) == {"hookEventName", "additionalContext"}
    assert specific["hookEventName"] == "PreToolUse"
    assert daten["systemMessage"] == specific["additionalContext"]
    text = daten["systemMessage"]
    assert "einordnung_waechter" in text and "ausgefallen" in text and "ungeprueft" in text
    assert "GEHEIM" not in stdout
    return text


def _lauf(tmp_path, werkzeug="Bash", eingabe=None, *, hook=HOOK, env_extra=None, payload=None):
    log = tmp_path / "waechter.jsonl"
    env = dict(os.environ, KS_EINORDNUNG_WAECHTER_PROTOKOLL=str(log),
               KS_EINORDNUNG_REGELN=str(ROOT / "scripts/einordnung_regeln.json"))
    if env_extra:
        env.update(env_extra)
    repo = _repo(tmp_path)
    if payload is None:
        payload = {"tool_name": werkzeug, "tool_input": eingabe, "cwd": str(repo)}
    vorher = len(_log_zeilen(log))
    start = time.perf_counter()
    # #5640: POSIX-Pfad fuer ${0%/*} der Huelle, auch auf Windows; sonst
    # prueft jeder Fall nur einen fehlenden Python-Teil statt den echten Hook.
    p = subprocess.run([SH, hook.as_posix()], input=json.dumps(payload), cwd=repo, env=env,
                       text=True, encoding="utf-8", capture_output=True, timeout=TEST_TIMEOUT,
                       **verborgen_kwargs())
    dauer = time.perf_counter() - start
    assert p.returncode == 0, p.stderr
    zeilen = _log_zeilen(log)
    if len(zeilen) == vorher:  # RB #2916: weiter und reine unklar-Treffer schreiben keine Zeile.
        assert p.stdout == ""
        return None, dauer, None
    eintrag = json.loads(zeilen[-1])
    if p.stdout:
        # #5640: eigener Absturz hat keine lage; erlaubt sind Sperre ODER
        # exakt lautes Durchlassen, niemals stilles Fail-open.
        if eintrag["urteil"] == "absturz" and "systemMessage" in json.loads(p.stdout):
            eintrag["ausfall"] = _laut(p.stdout)
        else:
            eintrag["ausgabe"] = _deny(p.stdout)
            if eintrag["urteil"] != "absturz":
                assert eintrag["lage"]["sperre"] == "gesperrt"
    return eintrag, dauer, zeilen[-1]


def _log_zeilen(log):
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def _kern(waechter, werkzeug, eingabe):
    """Lage und Urteil ueber `baue_lage` + `urteile` (volle Regel-Datei) fuer Faelle ohne Protokoll-Zeile."""
    import einordnung
    regeln = einordnung.lade_regeln()
    lage = waechter.baue_lage({"tool_name": werkzeug, "tool_input": eingabe, "cwd": str(ROOT)}, regeln)
    e = {"lage": lage, **einordnung.urteile(lage, regeln)}
    return e, json.dumps(e["lage"], ensure_ascii=False)


@pytest.mark.parametrize("command,urteil,treffer", [
    ("rm scripts/einordnung.py", "hans_jetzt", ["loeschen"]),
    ("git rm scripts/einordnung.py", "hans_jetzt", ["loeschen"]),
    ("sudo rm scripts/einordnung.py", "hans_jetzt", ["loeschen"]),
    ("bash -c 'rm scripts/einordnung.py'", "hans_jetzt", ["loeschen"]),
    ("Remove-Item -Path scripts/einordnung.py", "hans_jetzt", ["loeschen"]),
    ("rm nicht-gefuehrt-1308.tmp", "weiter", []),
    ("mv scripts/einordnung.py woanders.py", "weiter", []),
    ("git commit -m 'rm scripts/einordnung.py'", "weiter", []),
    ("cat <<EOF\nrm scripts/einordnung.py\nEOF", "weiter", []),
    ('cat <<EOF\nGEHEIM "offen\nEOF', "weiter", []),
    ("cat <<EOF\nrm unwichtig\nEOF\ngit rm scripts/einordnung.py", "hans_jetzt", ["loeschen"]),
])
def test_loeschbefehle(tmp_path, waechter, command, urteil, treffer):
    e, _, _ = _lauf(tmp_path, eingabe={"command": command})
    if urteil == "weiter":
        assert e is None
        e, _ = _kern(waechter, "Bash", {"command": command})
    assert e["urteil"] == urteil
    assert e["treffer"] == treffer
    assert ("ausgabe" in e) is (urteil == "hans_jetzt")


@pytest.mark.parametrize("command", ["rm $ziel", 'rm "offen', "rm ~/x", "rm `ziel`",
                                     "cd x && rm y", "pushd x; rm y", "sl x; ri y"])
def test_loeschen_unklar(waechter, command):
    e, _ = _kern(waechter, "Bash", {"command": command})
    assert e["lage"]["loescht"] is None
    assert e["urteil"] == "hans_jetzt"
    assert "loeschen" in e["unklar_regeln"]


def test_loeschen_ausserhalb(tmp_path, waechter):
    # Fremdordner ausserhalb von tmp_path und ohne "$" (Runner-Benutzer wie HANS02$ macht tmp_path "unklar").
    with tempfile.TemporaryDirectory(prefix="ks-fremd-") as fremd:
        fremd = Path(fremd).as_posix()
        assert "$" not in fremd
        eingabe = {"command": f'rm "{fremd}/fremd.tmp"'}
        assert _lauf(tmp_path, eingabe=eingabe)[0] is None
        e, _ = _kern(waechter, "Bash", eingabe)
    assert e["lage"]["loescht"] == []
    assert e["urteil"] == "weiter"


@pytest.mark.parametrize("pfad", ["AGENTS.md", ".claude/x.txt", ".claude/x", "scripts/hooks/x"])
def test_kern_edit(tmp_path, pfad):
    e, _, _ = _lauf(tmp_path, "Edit", {"file_path": pfad, "old_string": "GEHEIM", "new_string": "NEU"})
    assert e["urteil"] == "hans_jetzt"
    assert e["treffer"] == ["kern_regel_pfad"]
    assert "Halt (4)" in e["ausgabe"]["permissionDecisionReason"]


@pytest.mark.parametrize("werkzeug,command,pfade", [
    ("Bash", "sed -i 's|GEHEIM|NEU|' AGENTS.md", ["AGENTS.md"]),
    ("Bash", "echo GEHEIM > AGENTS.md; echo NEU > .claude/x", ["AGENTS.md", ".claude/x"]),
    ("PowerShell", "Set-Content -Path AGENTS.md -Value GEHEIM", ["AGENTS.md"]),
    # Runde 3: -Value ist Dateiinhalt, nie ein Ziel (auch nicht mit Kern-Praefix).
    ("PowerShell", "New-Item -ItemType File -Path note.txt -Value '.claude/GEHEIM'", []),
    ("PowerShell", "New-Item -Path .claude/neu.txt -Value 'GEHEIM'", [".claude/neu.txt"]),
    ("PowerShell", "New-Item -Value '.claude/GEHEIM' note.txt", []),
    ("PowerShell", "ni -ItemType File -Path note.txt -Value .claude/GEHEIM", []),
])
def test_shell_pfade_kein_befehlstext(tmp_path, waechter, werkzeug, command, pfade):
    e, _, roh = _lauf(tmp_path, werkzeug, {"command": command})
    if not pfade:
        assert e is None
        e, roh = _kern(waechter, werkzeug, {"command": command})
    assert e["lage"]["pfade"] == pfade
    assert "GEHEIM" not in roh and "NEU" not in roh
    assert "command" not in e["lage"]


@pytest.mark.parametrize("command,pfade", [
    ("sed -i .claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed -i '.claude/TOKEN=GEHEIM extra' note.txt", []),
    ("perl -pi -e '.claude/x =~ s/x/GEHEIM/' .claude/foo.md", [".claude/foo.md"]),
    ("sed -i -e .claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed -i -e.claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed --in-place --expression=.claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed -ni.bak -f .claude/GEHEIM AGENTS.md .claude/foo.md", ["AGENTS.md", ".claude/foo.md"]),
    ("sed -i --file .claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed -i --file=.claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed -i -l .claude/GEHEIM -e s/x/y/ AGENTS.md", ["AGENTS.md"]),
    ("sed -i -- .claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed -i AGENTS.md -e .claude/GEHEIM", ["AGENTS.md"]),
    ("perl -pi -E .claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("perl -p -i.bak -e.claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("perl -pi .claude/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("perl -0777 -pi -I .claude/GEHEIM -e s/x/y/ AGENTS.md", ["AGENTS.md"]),
    ("perl -pi -e .claude/GEHEIM -e scripts/hooks/GEHEIM AGENTS.md", ["AGENTS.md"]),
    ("sed -e .claude/GEHEIM AGENTS.md", []),
    ("perl -pe .claude/GEHEIM AGENTS.md", []),
    ("bash -c 'sed -i .claude/GEHEIM AGENTS.md'", ["AGENTS.md"]),
    ("sed -i .claude/GEHEIM note.txt > AGENTS.md", ["AGENTS.md"]),
])
def test_editor_programme_sind_keine_logpfade(tmp_path, waechter, command, pfade):
    # Absichtlich auch ungueltige Programme: PreToolUse laeuft vor dem Werkzeug.
    e, _, roh = _lauf(tmp_path, eingabe={"command": command})
    if not pfade:
        assert e is None
        e, roh = _kern(waechter, "Bash", {"command": command})
    assert e["lage"]["pfade"] == pfade
    assert e["lage"]["loescht"] == []
    assert e["urteil"] == ("hans_jetzt" if pfade else "weiter")
    assert "GEHEIM" not in roh
    assert "command" not in e["lage"]


@pytest.mark.parametrize("command", [
    "sed -i --unbekannt .claude/GEHEIM AGENTS.md",
    "perl -pi -Z .claude/GEHEIM AGENTS.md",
    "sed -i -e", "perl -pi -e", "sed --version", "perl -v",
])
def test_editor_unklare_option_ohne_nutzlast_im_absturz(tmp_path, command):
    e, _, roh = _lauf(tmp_path, eingabe={"command": command})
    # #5640 Runde 4: unbekannte Optionen sind eine protokollierte Luecke,
    # kein eigener Ausfall; der gesunde Durchlass bleibt ohne Meldung.
    assert e["urteil"] == "weiter"
    assert e["lage"]["lesefehler"] == "Editor-Option unbekannt"
    assert e["lage"]["pfade"] == [] and e["lage"]["loescht"] == []
    assert "ausgabe" not in e and "ausfall" not in e
    assert "GEHEIM" not in roh


@pytest.mark.parametrize("werkzeug", ["Edit", "Write", "MultiEdit"])
def test_ziel_karte(tmp_path, werkzeug):
    ziel = tmp_path / "karte.md"
    alt = "# Test\n## Ziel-Karte\nGEHEIM\n### Unterpunkt\nbleibt\n## Andere\nalt\n"
    ziel.write_text(alt, encoding="utf-8")
    eingabe = {"file_path": str(ziel)}
    if werkzeug == "Write":
        eingabe["content"] = alt.replace("GEHEIM", "NEU")
    elif werkzeug == "MultiEdit":
        eingabe["edits"] = [{"old_string": "GEHEIM", "new_string": "zwischen"},
                            {"old_string": "zwischen", "new_string": "NEU"}]
    else:
        eingabe.update(old_string="GEHEIM", new_string="NEU")
    e, _, roh = _lauf(tmp_path, werkzeug, eingabe)
    assert e["urteil"] == "hans_jetzt"
    assert e["treffer"] == ["ziel_karte_feld"]
    assert "Ziel-Karten-Feld" in e["ausgabe"]["permissionDecisionReason"]
    assert "GEHEIM" not in roh and "NEU" not in roh
    assert ziel.read_text(encoding="utf-8") == alt  # Hook fuehrt Werkzeug nie aus.


@pytest.mark.parametrize("alt,vorher,nachher,erwartet", [
    ("## Ziel-Karte\ninnen\n## Andere\naussen", "aussen", "neu", False),
    ("## Ziel-Karte\ninnen", "innen", "innen", False),
    ("# Erstentwurf\nalt", "alt", "## Ziel-Karte\nneu", False),
    ("## Ziel-Karte\ninnen", "nicht gefunden", "neu", None),
    ("## Ziel-Karte\n```\ncode\n```\n", "code", "neu", False),
])
def test_ziel_karte_grenzen(tmp_path, waechter, alt, vorher, nachher, erwartet):
    ziel = tmp_path / "grenzen.md"
    ziel.write_text(alt, encoding="utf-8")
    eingabe = {"file_path": str(ziel), "old_string": vorher, "new_string": nachher}
    assert _lauf(tmp_path, "Edit", eingabe)[0] is None  # kein sicherer Treffer
    e, _ = _kern(waechter, "Edit", eingabe)
    assert e["lage"]["ziel_karte_aenderung"] is erwartet


def test_neues_papier_und_unlesbare_datei(tmp_path, waechter):
    ziel = tmp_path / "neu.md"
    eingabe = {"file_path": str(ziel), "content": "## Ziel-Karte\nGEHEIM"}
    assert _lauf(tmp_path, "Write", eingabe)[0] is None
    e, _ = _kern(waechter, "Write", eingabe)
    assert e["urteil"] == "weiter"
    ziel.write_bytes(b"\xff")  # reproduzierbar unlesbar, nicht Windows-ACL-abhaengig.
    eingabe = {"file_path": str(ziel), "content": "GEHEIM"}
    assert _lauf(tmp_path, "Write", eingabe)[0] is None
    e, _ = _kern(waechter, "Write", eingabe)
    assert e["lage"]["ziel_karte_aenderung"] is None
    assert e["urteil"] == "hans_jetzt"


def test_harmlos_unbekannt_und_schemalaecke(tmp_path, waechter):
    eingabe = {"file_path": "harmlos.txt", "old_string": "x", "new_string": "y"}
    assert _lauf(tmp_path, "Edit", eingabe)[0] is None
    e, _ = _kern(waechter, "Edit", eingabe)
    assert e["urteil"] == "weiter"
    e, _, _ = _lauf(tmp_path, "Read", {"file_path": "harmlos.txt"})
    assert e["urteil"] == "anhalten"
    e, _, _ = _lauf(tmp_path, "Edit", None)
    assert e["urteil"] == "weiter"  # lage_lueckenhaft laeuft im Waechter nicht; zu lesen ist lesefehler.
    assert e["treffer"] == []
    assert e["lage"]["lesefehler"]


def test_cwd_vorrang_und_repo_lesefehler(tmp_path):
    e, _, _ = _lauf(tmp_path, payload={"tool_name": "Edit", "cwd": str(tmp_path),
                                     "tool_input": {"file_path": "x", "cwd": str(ROOT)}})
    assert e["urteil"] == "weiter"
    assert e["lage"]["lesefehler"] == "Repo-Wurzel nicht bestimmbar"


def test_kaputte_regeln(tmp_path):
    regel = tmp_path / "kaputt.json"
    regel.write_text("GEHEIM kein JSON", encoding="utf-8")
    e, _, roh = _lauf(tmp_path, eingabe={"command": "echo GEHEIM"},
                      env_extra={"KS_EINORDNUNG_REGELN": str(regel)})
    assert e["urteil"] == "absturz"
    assert "JSONDecodeError @ " in e["grund"]
    assert "GEHEIM" not in roh
    # #5640: kaputte Regeln ohne Loeschbefehl muessen laut durchlassen.
    assert "Aktion laeuft durch" in e["ausfall"]
    assert set(e) == {"zeit", "urteil", "grund", "werkzeug", "ausfall"}


def test_a5_syntaxfehler_in_kopie(tmp_path):
    kopie = tmp_path / "einordnung_waechter.sh"
    shutil.copy2(HOOK, kopie)
    # #5640: auch die echte Ausfall-Entscheidung neben die Wegwerf-Huelle kopieren.
    shutil.copy2(HOOK.with_name("ausfall_melden.sh"), tmp_path / "ausfall_melden.sh")
    kopie.with_suffix(".py").write_text("def kaputt(:\nGEHEIM\n", encoding="utf-8")
    e, _, roh = _lauf(tmp_path, hook=kopie, eingabe={"command": "echo GEHEIM"})
    assert e["urteil"] == "absturz"
    assert e["grund"] == "python-exit-1"
    # #5640: Syntaxfehler im Python-Teil meldet ungeprueften Durchlass laut.
    assert "Aktion laeuft durch" in e["ausfall"]
    assert "GEHEIM" not in roh


@pytest.mark.parametrize("wurzel_kaputt", [False, True])
def test_import_schichten(tmp_path, wurzel_kaputt):
    hooks = tmp_path / "scripts/hooks"
    hooks.mkdir(parents=True)
    shutil.copy2(HOOK, hooks / HOOK.name)
    # #5640: Import-Ausfall ueber echten Melder statt Ersatzmeldung pruefen.
    shutil.copy2(HOOK.with_name("ausfall_melden.sh"), hooks / "ausfall_melden.sh")
    shutil.copy2(HOOK.with_suffix(".py"), hooks / "einordnung_waechter.py")
    wurzel = hooks.parent / "wurzeln.py"
    wurzel.write_text("raise RuntimeError('GEHEIM')\n" if wurzel_kaputt else "DEFAULT_MAIN_ROOT = '.'\n", encoding="utf-8")
    e, _, roh = _lauf(tmp_path, hook=hooks / HOOK.name, eingabe={"command": "echo GEHEIM"})
    assert e["urteil"] == "absturz"
    if wurzel_kaputt:
        assert e["grund"] == "python-exit-3"
    else:
        assert "ModuleNotFoundError @ " in e["grund"]
    # #5640: beide Import-Schichten lassen harmlose Befehle nur laut durch.
    assert "Aktion laeuft durch" in e["ausfall"]
    assert "GEHEIM" not in roh


def test_python_fehlt(tmp_path):
    # #5640: PATH leer statt /usr/bin (dort kann auf POSIX Python liegen).
    # $0 ist die echte Huelle, damit auch der echte Melder gefunden wird.
    log = tmp_path / "waechter.jsonl"
    env = dict(os.environ, KS_EINORDNUNG_WAECHTER_PROTOKOLL=str(log))
    p = subprocess.run([SH, "-c", 'PATH=; export PATH; . "$0"', HOOK.as_posix()],
                       input="{}", capture_output=True, text=True, env=env, cwd=tmp_path, timeout=TEST_TIMEOUT,
                       **verborgen_kwargs())
    assert p.returncode == 0
    assert "Aktion laeuft durch" in _laut(p.stdout)
    assert json.loads(log.read_text(encoding="utf-8"))["grund"] == "python-fehlt"


def _sh_ohne_werkzeuge(tmp_path, *, common="", env_extra=None):
    """Quellt die echte .sh ohne Python/git; dirname/basename/date sind Shell-Funktionen, git ist ein
    Schein-Programm (die Huelle startet git ueber das Zeitprogramm, das keine Funktionen startet).
    So ist der Rueckfall-Pfad der .sh ohne Systemdateien pruefbar."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("KS_EINORDNUNG_WAECHTER_PROTOKOLL", "CLAUDE_PROJECT_DIR")}
    env["FAKE_COMMON"] = common
    schein = tmp_path / "schein_bin"
    schein.mkdir(exist_ok=True)
    (schein / "git").write_text('#!/bin/sh\n[ -n "$FAKE_COMMON" ] || exit 1\nprintf "%s\\n" "$FAKE_COMMON"\n',
                                encoding="utf-8", newline="\n")
    (schein / "git").chmod(0o755)
    env["PATH"] = str(schein)  # kein python, kein echtes git.
    env.update(env_extra or {})
    skript = (
        'dirname() { [ "$1" = "--" ] && shift; printf "%s\\n" "${1%/*}"; }; '
        'basename() { [ "$1" = "--" ] && shift; printf "%s\\n" "${1##*/}"; }; '
        'tr() { while IFS= read -r z; do printf "%s\\n" "$z"; done; }; '
        'date() { printf "2026-01-01T00:00:00Z\\n"; }; '
        '. "$0"'
    )
    return subprocess.run([SH, "-c", skript, HOOK.as_posix()], cwd=tmp_path, env=env,
                          input="", capture_output=True, text=True, timeout=TEST_TIMEOUT,
                          **verborgen_kwargs())


def test_sh_ohne_git_und_ohne_naht_kein_streufile(tmp_path):
    """Runde 2: kein `./einordnung...` im cwd, wenn der Hauptordner unbekannt ist."""
    p = _sh_ohne_werkzeuge(tmp_path)
    assert p.returncode == 0, p.stderr
    # #5640: kein Streufile, aber fehlendes Python muss laut gemeldet werden.
    assert "Aktion laeuft durch" in _laut(p.stdout)
    assert not (tmp_path / "einordnung_waechter_protokoll.jsonl").exists()


def test_sh_relatives_git_ergebnis_kein_streufile(tmp_path):
    """Altes Git ohne --path-format=absolute liefert ".git": nie ins cwd schreiben."""
    p = _sh_ohne_werkzeuge(tmp_path, common=".git")
    assert p.returncode == 0, p.stderr
    # #5640: relativer Log-Ort aendert nichts an der Pflicht zur lauten Meldung.
    assert "Aktion laeuft durch" in _laut(p.stdout)
    assert not (tmp_path / "einordnung_waechter_protokoll.jsonl").exists()


def test_sh_rueckfall_nutzt_git_common_dir(tmp_path):
    """Runde 2: Scheitert Python, schreibt die .sh in den Hauptordner aus
    `git rev-parse --git-common-dir` (hier durch ein Schein-Programm im PATH nachgestellt)."""
    main = tmp_path / "main"
    (main / ".git").mkdir(parents=True)
    p = _sh_ohne_werkzeuge(tmp_path, common=(main / ".git").as_posix())
    assert p.returncode == 0, p.stderr
    # #5640: Protokoll allein reicht nicht; stdout muss den Ausfall melden.
    assert "Aktion laeuft durch" in _laut(p.stdout)
    zeilen = (main / "einordnung_waechter_protokoll.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(zeilen[-1]) == {"zeit": "2026-01-01T00:00:00Z",
                                      "urteil": "absturz", "grund": "python-fehlt"}


def test_sh_rueckfall_projektordner(tmp_path):
    """Runde 2: ohne Git ist der Projektordner der naechste belegte Ort, nie cwd."""
    projekt = tmp_path / "projekt"
    projekt.mkdir()
    p = _sh_ohne_werkzeuge(tmp_path, env_extra={"CLAUDE_PROJECT_DIR": str(projekt)})
    assert p.returncode == 0, p.stderr
    # #5640: auch mit Projekt-Log bleibt lauter Durchlass verpflichtend.
    assert "Aktion laeuft durch" in _laut(p.stdout)
    assert (projekt / "einordnung_waechter_protokoll.jsonl").is_file()
    assert not (tmp_path / "einordnung_waechter_protokoll.jsonl").exists()


@pytest.mark.parametrize("name", ["sh", "bash"])
def test_anlasser_ist_syntaxgueltig(name):
    exe = shutil.which(name)
    if name == "bash" and SH:
        # Nicht die WSL-bash aus system32 (sie sieht G: nicht), sondern die
        # bash neben dem sh, mit dem die echten Hook-Laeufe oben laufen.
        git_bash = Path(SH).with_name("bash.exe")
        exe = str(git_bash) if git_bash.exists() else exe
    if exe is None:
        pytest.skip("%s fehlt" % name)
    p = subprocess.run([exe, "-n", HOOK.as_posix()], capture_output=True, text=True, timeout=TEST_TIMEOUT)
    assert p.returncode == 0, p.stderr


def test_settings_haelt_den_waechter_nicht_blockierend():
    """Runde 2: bash endet bei einem Syntaxfehler der .sh mit 2; Claude wertet 2
    als Block. Der Settings-Aufruf faengt genau diesen Fall mit `|| exit 0` ab."""
    with open(ROOT / ".claude" / "settings.json", encoding="utf-8") as fh:
        settings = json.load(fh)
    befehle = [h.get("command", "")
               for eintrag in settings["hooks"]["PreToolUse"]
               for h in eintrag.get("hooks", [])]
    waechter = [b for b in befehle if "einordnung_waechter.sh" in b]
    assert len(waechter) == 2, waechter
    for befehl in waechter:
        assert befehl.rstrip().endswith("|| exit 0"), befehl


def test_laufzeiten_je_werkzeug(tmp_path):
    ziel = tmp_path / "messung.md"
    ziel.write_text("## Ziel-Karte\nalt\n", encoding="utf-8")
    faelle = [("Bash", {"command": "echo harmlos"}),
              ("Bash", {"command": "rm scripts/einordnung.py"}),
              ("PowerShell", {"command": "Write-Output harmlos"}),
              ("Edit", {"file_path": "messung.txt", "old_string": "alt", "new_string": "neu"}),
              ("Edit", {"file_path": str(ziel), "old_string": "alt", "new_string": "neu"}),
              ("Write", {"file_path": str(tmp_path / "neu.md"), "content": "neu"}),
              ("MultiEdit", {"file_path": "messung.txt", "edits": []})]
    for werkzeug, eingabe in faelle:
        e, dauer, _ = _lauf(tmp_path, werkzeug, eingabe)
        assert e is None or e["urteil"] != "absturz"
        print(f"LAUFZEIT {werkzeug} {list(eingabe)[0]} {dauer:.6f} s (n=1; Vergleich Settings 10 s)")


@pytest.fixture
def waechter(monkeypatch):
    # Modul-Eintritt veraendert sys.path wie bei allen CLI-Hooks; Fixture baut zurueck.
    monkeypatch.syspath_prepend(str(ROOT / "scripts/hooks"))
    spec = importlib.util.spec_from_file_location("waechter_test", HOOK.with_suffix(".py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_git_fehler_wird_unklar(waechter, monkeypatch):
    def git_fehler(*args):
        return subprocess.CompletedProcess(args, 128, "", "anderer Git-Fehler GEHEIM")
    monkeypatch.setattr(waechter, "_git", git_fehler)  # echte Prozess-Grenze, nicht Scanner/Kern.
    import einordnung
    pfade, loescht = waechter._shell_lage("rm scripts/einordnung.py", ROOT, ROOT, einordnung.lade_regeln())
    assert pfade == []
    assert loescht is None


def test_praefixe_aus_regeln_keine_zweite_liste(waechter):
    import einordnung
    regeln = einordnung.lade_regeln()
    next(r for r in regeln if r["id"] == "kern_regel_pfad")["bedingung"]["praefixe"] = ["anders/"]
    pfade, loescht = waechter._shell_lage("echo GEHEIM > anders/neu; echo NEU > AGENTS.md", ROOT, ROOT, regeln)
    assert pfade == ["anders/neu"]
    assert loescht == []


def test_replace_all_und_cwd_quellen(waechter, tmp_path, monkeypatch):
    ziel = tmp_path / "mehr.md"
    ziel.write_text("vorher\n## Ziel-Karte\nvorher\n", encoding="utf-8")
    eingabe = {"old_string": "vorher", "new_string": "nachher"}
    assert waechter._ziel_karte("Edit", eingabe, ziel) is False
    eingabe["replace_all"] = True
    assert waechter._ziel_karte("Edit", eingabe, ziel) is True
    import einordnung
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(ROOT))
    payload = {"tool_name": "Edit", "tool_input": {"file_path": "AGENTS.md", "cwd": str(tmp_path)}}
    assert waechter.baue_lage(payload, einordnung.lade_regeln())["pfade"] == ["AGENTS.md"]
    monkeypatch.delenv("CLAUDE_PROJECT_DIR")
    monkeypatch.chdir(ROOT)
    assert waechter.baue_lage(payload, einordnung.lade_regeln())["pfade"] == ["AGENTS.md"]


def test_python_und_shell_selber_protokollpfad(tmp_path):
    log = tmp_path / "waechter.jsonl"
    befehl = {"command": "rm scripts/einordnung.py"}  # nur Hook-Eingabe, wird nie ausgefuehrt.
    e, _, _ = _lauf(tmp_path, eingabe=befehl)
    assert e["urteil"] == "hans_jetzt"
    repo = _repo(tmp_path)
    env = dict(os.environ, KS_EINORDNUNG_WAECHTER_PROTOKOLL=str(log))
    p = subprocess.run([sys.executable, str(HOOK.with_suffix(".py"))], cwd=repo, env=env,
                       input=json.dumps({"tool_name": "Bash", "cwd": str(repo), "tool_input": befehl}),
                       capture_output=True, text=True, encoding="utf-8", timeout=TEST_TIMEOUT,
                       **verborgen_kwargs())
    assert p.returncode == 0
    assert _deny(p.stdout) == e["ausgabe"]
    zeilen = log.read_text(encoding="utf-8").splitlines()
    assert len(zeilen) == 2
    assert json.loads(zeilen[1])["lage"] == e["lage"]


# ---- RB #2916 (RB-E5): nur drei Muster, nur sichere Treffer, Luecken und Abstuerze ----

def test_rb_e5_unklarer_treffer_schreibt_nicht_sicherer_schreibt(tmp_path):
    assert _lauf(tmp_path, eingabe={"command": "rm $ziel"})[0] is None
    assert not (tmp_path / "waechter.jsonl").exists()
    e, _, _ = _lauf(tmp_path, eingabe={"command": "rm scripts/einordnung.py"})
    assert e["urteil"] == "hans_jetzt" and e["treffer"] == ["loeschen"]
    assert "ausgabe" in e
    assert len(_log_zeilen(tmp_path / "waechter.jsonl")) == 1


def test_rb_e5_luecke_und_feld_stoerung_schreiben(tmp_path):
    e, _, _ = _lauf(tmp_path, eingabe={})
    assert e["lage"]["lesefehler"] == "command fehlt oder ist kein Text"
    assert e["fehler"] == []
    e, _, _ = _lauf(tmp_path, "Read", {"file_path": "harmlos.txt"})
    assert e["lage"]["lesefehler"] is None
    assert [f["feld"] for f in e["fehler"]] == ["werkzeug"]
    assert len(_log_zeilen(tmp_path / "waechter.jsonl")) == 2


def _regel_kopie(tmp_path, regeln):
    datei = tmp_path / "regeln.json"
    datei.write_text(json.dumps(regeln, ensure_ascii=False), encoding="utf-8")
    return {"KS_EINORDNUNG_REGELN": str(datei)}


def test_rb_e5_fremde_werkzeug_regel_laeuft_nicht(tmp_path):
    import einordnung
    fremd = {"id": "fremd_2916", "aktionsarten": ["werkzeug"],
             "bedingung": {"art": "feld_gleich", "feld": "werkzeug", "wert": "Bash"},
             "urteil": "hans_jetzt", "bei_unklar": "hans_jetzt"}
    env = _regel_kopie(tmp_path, einordnung.lade_regeln() + [fremd])
    assert _lauf(tmp_path, eingabe={"command": "echo harmlos"}, env_extra=env)[0] is None
    e, _, _ = _lauf(tmp_path, eingabe={"command": "rm scripts/einordnung.py"}, env_extra=env)
    assert e["treffer"] == ["loeschen"]
    assert "ausgabe" in e


@pytest.mark.parametrize("fehlt", ["loeschen", "kern_regel_pfad", "ziel_karte_feld"])
def test_rb_e5_regel_datei_ohne_muster_ist_absturz(tmp_path, fehlt):
    import einordnung
    env = _regel_kopie(tmp_path, [r for r in einordnung.lade_regeln() if r["id"] != fehlt])
    e, _, _ = _lauf(tmp_path, eingabe={"command": "echo harmlos"}, env_extra=env)
    assert e["urteil"] == "absturz"
    assert e["grund"].startswith("RuntimeError @ ")


# ---- RB-E11 (#2916): harte Sperre ----

def test_rb_e11_sicheres_loeschen_sperrt_mit_handgriff_weg(tmp_path):
    e, _, roh = _lauf(tmp_path, eingabe={"command": "rm scripts/einordnung.py"})
    grund = e["ausgabe"]["permissionDecisionReason"]
    assert "Wächter sperrt" in grund and "Halt (2) Loeschung: scripts/einordnung.py" in grund
    assert "python scripts/halte_tafel.py handgriff --ticket <nr>" in grund
    # R4-E2: `loeschen` hat keinen Beleg-Weg; der Grund nennt das Loeschungs-Tor, keinen Beleg-Satz.
    assert "in seinem eigenen Terminal" not in grund
    assert "Löschung sperrt der Wächter immer" in grund and "verschieben statt löschen" in grund
    assert "ist echtes Löschen nötig" in grund and "python scripts/halte_tafel.py handgriff" in grund
    # R5-Nachlauf: ein Go oeffnet die Loeschsperre nicht; der Text nennt kein "ausdrückliches Go".
    assert "ausdrückliches Go" not in grund
    assert "Hans' Entscheid dafür belegt" not in grund
    assert e["lage"]["sperre"] == "gesperrt" and e["lage"]["ticket"] is None
    assert json.loads(roh)["lage"]["sperre"] == "gesperrt"


@pytest.mark.parametrize("command", ["rm $ziel", "cd x && rm scripts/einordnung.py"])
def test_rb_e11_unklarer_loeschbefehl_sperrt_nie(tmp_path, command):
    assert _lauf(tmp_path, eingabe={"command": command})[0] is None


@pytest.mark.parametrize("command", [
    "git mv scripts/einordnung.py b.py",
    "git mv -f scripts/einordnung.py scripts/" + _ARCHIV_ORDNER + "/x/",
    "mv scripts/einordnung.py b.py",
    "Move-Item scripts/einordnung.py b.py",
])
def test_rb_e11_verschieben_ist_keine_loeschung(tmp_path, command):
    assert _lauf(tmp_path, eingabe={"command": command})[0] is None


@pytest.mark.parametrize("werkzeug,command", [
    ("Bash", "git rm scripts/einordnung.py"),
    # Dokumentierte Fehlsperre (Zerleger-Grenze): `--cached` laesst die Datei liegen, trifft trotzdem.
    ("Bash", "git rm --cached scripts/einordnung.py"),
    ("Bash", "rm scripts/einordnung.py"),
    ("PowerShell", "Remove-Item scripts/einordnung.py"),
])
def test_rb_e11_loeschwoerter_sperren(tmp_path, werkzeug, command):
    e, _, _ = _lauf(tmp_path, werkzeug, {"command": command})
    assert e["treffer"] == ["loeschen"]
    assert "ausgabe" in e


def test_rb_e11_zerleger_fehler_laesst_durch(tmp_path):
    # #5640 Runde 4: Editor-Luecke darf das sichere Loesch-Urteil des
    # gesunden Weges nicht aufheben; kein Ersatz durch den Ausfall-Notfilter.
    e, _, _ = _lauf(tmp_path, eingabe={"command": "sed -n --foo 1p x; rm scripts/einordnung.py"})
    assert e["urteil"] == "hans_jetzt" and e["treffer"] == ["loeschen"]
    assert e["lage"]["lesefehler"] == "Editor-Option unbekannt"
    assert e["lage"]["sperre"] == "gesperrt"
    assert "ausgefallen" not in e["ausgabe"]["permissionDecisionReason"]
    assert "Löschen" in e["ausgabe"]["permissionDecisionReason"]


def test_rb_e11_absturz_und_luecke_sperren_nie(tmp_path):
    regel = tmp_path / "kaputt.json"
    regel.write_text("kein JSON", encoding="utf-8")
    e, _, _ = _lauf(tmp_path, eingabe={"command": "rm scripts/einordnung.py"},
                    env_extra={"KS_EINORDNUNG_REGELN": str(regel)})
    # #5640: Absturz mit Loeschwort sperrt jetzt; gesunde Schema-Luecke bleibt offen.
    assert e["urteil"] == "absturz"
    assert "ausgefallen" in e["ausgabe"]["permissionDecisionReason"]
    assert "gesperrt" in e["ausgabe"]["permissionDecisionReason"]
    e, _, _ = _lauf(tmp_path, eingabe={})
    assert e["lage"]["lesefehler"] and e["lage"]["sperre"] is None and "ausgabe" not in e


def test_rb_e11_grund_zeigt_hoechstens_zwanzig_pfade(waechter):
    lage = {"loescht": ["datei%02d" % i for i in range(23)], "pfade": [], "ticket": None, "sperre": None}
    grund = waechter._sperre(lage, {"treffer": ["loeschen"], "unklar_regeln": []})
    assert "datei19" in grund and "datei20" not in grund and "und 3 weitere" in grund


def _in_prozess(waechter, monkeypatch, tmp_path, zweig, eingabe, werkzeug="Bash"):
    """`main()` in Prozess: (stdout der Sperre, Protokollzeile oder None)."""
    repo = _repo(tmp_path, zweig)
    log = tmp_path / "prozess.jsonl"
    monkeypatch.setenv("KS_EINORDNUNG_WAECHTER_PROTOKOLL", str(log))
    monkeypatch.delenv("KS_EINORDNUNG_REGELN", raising=False)
    roh = json.dumps({"tool_name": werkzeug, "tool_input": eingabe, "cwd": str(repo)}).encode("utf-8")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(roh), encoding="utf-8"))
    aus = io.StringIO()
    monkeypatch.setattr(sys, "__stdout__", aus)
    assert waechter.main() == 0
    zeilen = _log_zeilen(log)
    return aus.getvalue(), json.loads(zeilen[-1]) if zeilen else None


def _tafel_attrappe(monkeypatch, ticket_antwort):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import halte_tafel
    gerufen = []

    def tafel_lesen(zeit):
        gerufen.append(("tafel", zeit))
        return {"comments": []}, None

    def ticket_lesen(nr, zeit):
        gerufen.append(("ticket", nr, zeit))
        return ticket_antwort

    monkeypatch.setattr(halte_tafel, "tafel_lesen", tafel_lesen)
    monkeypatch.setattr(halte_tafel, "ticket_lesen", ticket_lesen)
    return gerufen


def _stellung(wert):
    komm = [{"body": "Halte-Tafel: h4=%s" % wert, "createdAt": "2026-11-27T00:00:00Z"}]
    return {"body": "", "comments": komm}, None


KERN_EDIT = {"file_path": "AGENTS.md", "old_string": "x", "new_string": "y"}


@pytest.mark.parametrize("antwort,gesperrt", [
    (_stellung("an"), True),
    (_stellung("aus"), False),
    (_stellung("semi"), False),
    ((None, "gh ohne Antwort nach 4 s"), True),  # unlesbare Tafel gilt `an`
])
def test_rb_e11_kern_pfad_folgt_der_halte_tafel(waechter, monkeypatch, tmp_path, antwort, gesperrt):
    gerufen = _tafel_attrappe(monkeypatch, antwort)
    monkeypatch.setattr(waechter.time, "monotonic", lambda: 1000.0)  # feste Uhr: unabhaengig von der Rechnerlast
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", KERN_EDIT, "Edit")
    assert gerufen == [("tafel", 4), ("ticket", "4711", 4)]
    assert zeile["treffer"] == ["kern_regel_pfad"] and zeile["lage"]["ticket"] == "4711"
    assert zeile["lage"]["sperre"] == ("gesperrt" if gesperrt else "nur_protokoll")
    if gesperrt:
        assert "Halt (4)" in _deny(aus)["permissionDecisionReason"]
    else:
        assert aus == ""


@pytest.mark.parametrize("dauer,ticket_zeit", [(5.0, 1.5), (7.5, None)])
def test_tafel_lesungen_teilen_ein_zeitbudget(waechter, monkeypatch, tmp_path, dauer, ticket_zeit):
    # Die Tafel-Lesung braucht `dauer`; die Ticket-Lesung bekommt nur den Rest, unter 1 s wird nicht gelesen (= `an`).
    _tafel_attrappe(monkeypatch, _stellung("aus"))
    import halte_tafel
    uhr, zeiten = [1000.0], []

    def tafel_lesen(zeit):
        uhr[0] += dauer
        return {"comments": []}, None

    def ticket_lesen(nr, zeit):
        zeiten.append(zeit)
        return _stellung("aus")

    monkeypatch.setattr(halte_tafel, "tafel_lesen", tafel_lesen)
    monkeypatch.setattr(halte_tafel, "ticket_lesen", ticket_lesen)
    monkeypatch.setattr(waechter.time, "monotonic", lambda: uhr[0])
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", KERN_EDIT, "Edit")
    assert zeiten == ([] if ticket_zeit is None else [ticket_zeit])
    assert zeile["lage"]["sperre"] == ("gesperrt" if ticket_zeit is None else "nur_protokoll")
    assert (aus == "") is (ticket_zeit is not None)


def test_rb_e11_feste_halte_sperren_trotz_tafel_aus(waechter, monkeypatch, tmp_path):
    _tafel_attrappe(monkeypatch, _stellung("aus"))
    befehl = {"command": "rm scripts/einordnung.py; echo x > AGENTS.md"}
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", befehl)
    grund = _deny(aus)["permissionDecisionReason"]
    assert "Halt (2)" in grund and "Halt (4)" not in grund
    assert zeile["lage"]["sperre"] == "gesperrt"


@pytest.mark.parametrize("befehl", ["echo hallo", "rm scripts/einordnung.py"])
def test_rb_e11_halte_tafel_nur_beim_kern_pfad_geladen(waechter, monkeypatch, tmp_path, befehl):
    # Ein Import von halte_tafel wuerfe hier (Eintrag None) und endete als Absturz-Zeile.
    monkeypatch.setitem(sys.modules, "halte_tafel", None)
    _, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", {"command": befehl})
    assert zeile is None or zeile["urteil"] == "hans_jetzt"



# ---- #1729: Ziel-Karten-Aenderung mit belegtem Hans-Entscheid ----

GO_ZWEIG = "ticket/915-probe"
LINK = "https://github.com/Hans-Henschel/kalter-stern/issues/915#issuecomment-7249263562"
WORT = "Prüftermin und die vier Felder sind abgenommen"
NEU_PAPIER = "# Plan\n## Ziel-Karte\nneu\n## Andere\nx\n"


def _kommentar_text(waechter, papier=NEU_PAPIER, wort=WORT):
    return "Hans: „%s“, bitte so. sha:%s\n" % (wort, waechter.ziel_karte_abdruck(papier))


def _go_zeile(waechter, wort=WORT, sha=None, link=LINK):
    sha = sha or waechter.ziel_karte_abdruck(NEU_PAPIER)
    return 'Ziel-Karten-Go: 2026-11-29 sha:%s „%s“ %s' % (sha, wort, link)


def _karte(tmp_path, go=None):
    ziel = tmp_path / "plan.md"
    ziel.write_text("# Plan\n## Ziel-Karte\nalt\n## Andere\nx\n", encoding="utf-8")
    neu = "neu" + ("\n\n" + go if go else "")
    return {"file_path": str(ziel), "old_string": "alt", "new_string": neu}


ISSUE_URL = "https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/915"


def _kommentar(monkeypatch, antwort, issue_url=ISSUE_URL, konto="MEMBER"):
    """`antwort` = (Kommentar-Text, Grund); die Attrappe stellt wie
    `--jq .issue_url,.author_association,.body` die URL- und die Konto-Zeile voran."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import halte_tafel
    gerufen = []

    def gh(args, zeit, eingabe=None):
        gerufen.append((args, zeit))
        text, grund = antwort
        return (None if text is None else issue_url + "\n" + konto + "\n" + text + "\n"), grund

    monkeypatch.setattr(halte_tafel, "_gh", gh)
    return gerufen


def test_abdruck_ignoriert_go_zeile_und_leerraum(waechter):
    a = waechter.ziel_karte_abdruck(NEU_PAPIER)
    assert a == waechter.ziel_karte_abdruck(NEU_PAPIER.replace("neu\n", "neu  \r\n\n" + _go_zeile(waechter) + "\n"))
    assert a != waechter.ziel_karte_abdruck(NEU_PAPIER.replace("neu", "anderes Kernziel"))


def test_ziel_karte_mit_belegtem_go_geht_durch(waechter, monkeypatch, tmp_path):
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == ""
    assert zeile["treffer"] == ["ziel_karte_feld"]  # Mitschrift bleibt
    assert zeile["lage"]["ziel_karte_go"] is True and zeile["lage"]["sperre"] == "nur_protokoll"
    assert gerufen == [(["api", "repos/Hans-Henschel/kalter-stern/issues/comments/7249263562", "--jq", ".issue_url,.author_association,.body"], 3)]
    assert WORT not in json.dumps(zeile)  # nie Inhalt im Log


def _bot_go_welt(waechter, monkeypatch, tmp_path, *, stand="an", mit_beleg=True):
    import vertretung_schalter as vs
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path))
    (tmp_path / "vertretung.json").write_text(json.dumps({"version": 1, "verlauf": [
        {"zeit": "2026-12-20T09:00:00Z", "stand": stand},
        {"zeit": "2026-12-20T11:00:00Z", "stand": "aus" if stand == "an" else "an"}]}), encoding="utf-8")
    (tmp_path / "abnahmen").mkdir()
    sha = waechter.ziel_karte_abdruck(NEU_PAPIER)
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    # S4: voller gate_vorflug-Schnitt, NICHT der historische Hans-Go-Abdruck.
    import gate_vorflug as gate
    papier = (tmp_path / "plan.md").read_text(encoding="utf-8").replace(eingabe["old_string"], eingabe["new_string"])
    block = gate._ziel_karte_block(gate._HTML_KOMMENTAR_RE.sub("", gate._text_ohne_code_fences(papier)))
    beleg_sha = vs.karte_sha12(block)
    if mit_beleg:
        (tmp_path / "abnahmen/915-test.json").write_text(json.dumps({"version": 1,
            "antrag_id": "915-test", "ticket": 915, "zeit": "2026-12-20T10:00:00Z",
            "kommentar_url": LINK, "karte_sha12": beleg_sha}), encoding="utf-8")
    monkeypatch.setattr(vs, "oeffne_standard", lambda p: vs.OffeneDatei(p.read_bytes(), vs.BOT_KONTO, False, 1))
    body = ("**Vom Review-Bot abgenommen am 2026-12-20** · Beleg " + LINK
            + "\n„" + WORT + "“ sha:" + sha)
    gerufen = _kommentar(monkeypatch, (body, None))
    return gerufen, eingabe


def test_go_bot_abnahme_mit_beleg_und_an_gilt(waechter, monkeypatch, tmp_path):
    gerufen, eingabe = _bot_go_welt(waechter, monkeypatch, tmp_path)
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == "" and zeile["lage"]["ziel_karte_go"] is True
    assert len(gerufen) == 1


@pytest.mark.parametrize("stand,mit_beleg", [("aus", True), ("an", False)])
def test_go_bot_abnahme_ohne_beleg_oder_bei_aus_gilt_nicht(waechter, monkeypatch, tmp_path, stand, mit_beleg):
    gerufen, eingabe = _bot_go_welt(waechter, monkeypatch, tmp_path, stand=stand, mit_beleg=mit_beleg)
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False and len(gerufen) == 1


@pytest.mark.parametrize("erwaehnung", [
    "Die Formel Vom Review-Bot abgenommen ist hier nur erwaehnt.",
    "> **Vom Review-Bot abgenommen am 2026-12-20** · Beleg " + LINK,
])
def test_hans_go_mit_bot_zitat_bleibt_gueltig(waechter, monkeypatch, erwaehnung):
    # Hans-Go darf durch Erwaehnung/Zitat der Bot-Formel nicht ungueltig werden.
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter) + erwaehnung, None))
    papier = NEU_PAPIER.replace("neu\n", "neu\n" + _go_zeile(waechter) + "\n")
    assert waechter._go_pruefen("", papier, {"915"})[0] is True
    assert len(gerufen) == 1


def test_go_bot_gemeinsamer_schnitt_mit_html_und_abnahme(waechter, monkeypatch, tmp_path):
    import vertretung_schalter as vs
    # Beleg unabhaengig vom Produktions-Hash/Schnitt bauen (S4 + #4980).
    import hashlib
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path))
    (tmp_path / "vertretung.json").write_text(json.dumps({"version": 1, "verlauf": [
        {"zeit": "2026-12-20T09:00:00Z", "stand": "an"},
        {"zeit": "2026-12-20T11:00:00Z", "stand": "aus"}]}), encoding="utf-8")
    abnahme = "**Vom Review-Bot abgenommen am 2026-12-20** · Beleg " + LINK
    inhalt = "\n- **Z1** Ziel  <!-- unsichtbar -->\n\n" + abnahme + "\n"
    papier = "## Ziel-Karte" + inhalt + "## Andere\nx\n"
    sha = waechter.ziel_karte_abdruck(papier)
    go = _go_zeile(waechter, sha=sha)
    papier = papier.replace("## Andere", go + "\n## Andere")
    # Abnahme und HTML-Kommentar fallen weg; Go-Zeile/Leerraum bleiben in S4; das Blockende zählt nicht (R4).
    kanonisch = "\n- **Z1** Ziel  \n\n" + go + "\n"
    beleg_sha = hashlib.sha256(kanonisch.rstrip("\n").encode("utf-8")).hexdigest()[:12]
    (tmp_path / "abnahmen").mkdir()
    (tmp_path / "abnahmen/915-schnitt.json").write_text(json.dumps({"version": 1,
        "antrag_id": "915-schnitt", "ticket": 915, "zeit": "2026-12-20T10:00:00Z",
        "kommentar_url": LINK, "karte_sha12": beleg_sha}), encoding="utf-8")
    monkeypatch.setattr(vs, "oeffne_standard", lambda p: vs.OffeneDatei(p.read_bytes(), vs.BOT_KONTO, False, 1))
    gerufen = _kommentar(monkeypatch, (abnahme + "\n„" + WORT + "“ sha:" + sha, None))
    assert waechter._go_pruefen("", papier, {"915"})[0] is True
    assert len(gerufen) == 1
    import kontra
    assert "**Z1** Ziel" in kontra.treue_ersatzgrundlage(papier)


def test_ziel_karte_ohne_go_sperrt_weiter_und_nennt_fingerabdruck(waechter, monkeypatch, tmp_path):
    gerufen = _kommentar(monkeypatch, ("egal", None))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", _karte(tmp_path), "Edit")
    grund = _deny(aus)["permissionDecisionReason"]
    assert "Ziel-Karten-Feld" in grund and "Ziel-Karten-Go:" in grund and "Terminal" not in grund
    assert "sha:" + waechter.ziel_karte_abdruck(NEU_PAPIER) in grund
    assert zeile["lage"]["sperre"] == "gesperrt" and gerufen == []


def test_kommentar_traegt_alten_sha_sperrt(waechter, monkeypatch, tmp_path):
    # Altes Zitat + alter Link; die Go-Zeile traegt den neu berechneten sha der geaenderten Karte,
    # der Kommentar aber den sha der alten Fassung -> Sperre (ein gh-Aufruf, Kommentar bindet die Fassung nicht).
    _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    neu_papier = NEU_PAPIER.replace("neu", "ganz anderes Kernziel")
    go = _go_zeile(waechter, sha=waechter.ziel_karte_abdruck(neu_papier))
    eingabe = _karte(tmp_path, go)
    eingabe["new_string"] = eingabe["new_string"].replace("neu", "ganz anderes Kernziel", 1)
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False


def test_alter_beleg_fuer_geaenderte_karte_sperrt(waechter, monkeypatch, tmp_path):
    # Go-Zeile gehoert zur Fassung "neu"; die Aenderung setzt aber ein anderes Kernziel -> kein gh, Sperre.
    gerufen = _kommentar(monkeypatch, ("Hans: " + WORT, None))
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    eingabe["new_string"] = eingabe["new_string"].replace("neu", "ganz anderes Kernziel", 1)
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False and gerufen == []


@pytest.mark.parametrize("antwort,wort", [
    (("Ein ganz anderer Kommentar\n", None), WORT),      # erfundenes Zitat: steht nicht im Kommentar
    ((None, "gh ohne Antwort nach 3 s"), WORT),           # Kommentar nicht lesbar
    (("x", None), "x"),                                   # Wortlaut unter Mindestlaenge (1 < GO_WORT_MIN = 2)
])
def test_ziel_karte_unbelegtes_go_sperrt(waechter, monkeypatch, tmp_path, antwort, wort):
    _kommentar(monkeypatch, antwort)
    eingabe = _karte(tmp_path, _go_zeile(waechter, wort=wort))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False and zeile["lage"]["sperre"] == "gesperrt"


# ---- Runde 5: Einwaende R4-E2/E3/E4a/gpt-1 ----

def test_kurzes_ja_ist_belegt_und_geht_durch(waechter, monkeypatch, tmp_path):
    """R4-gpt-1: ein kurzes echtes 'Ja' mit sha im Kommentar ist ein Beleg (GO_WORT_MIN = 2)."""
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter, wort="Ja"), None))
    eingabe = _karte(tmp_path, _go_zeile(waechter, wort="Ja"))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == "" and zeile["lage"]["ziel_karte_go"] is True
    assert zeile["lage"]["sperre"] == "nur_protokoll" and len(gerufen) == 1


def test_sperr_text_je_muster_loeschen_kern_zielkarte(waechter, monkeypatch, tmp_path):
    """R4-E2: jeder Sperr-Grund nennt nur den Weg, der sein Muster oeffnet; kein gemeinsamer Beleg-Satz."""
    aus, _ = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe",
                         {"command": "rm scripts/einordnung.py"})
    grund = _deny(aus)["permissionDecisionReason"]
    assert "Löschung sperrt der Wächter immer" in grund and "Halte-Tafel" not in grund
    assert "ausdrückliches Go" not in grund
    assert "Ziel-Karten-Go:" not in grund and "eigenen Terminal" not in grund

    _tafel_attrappe(monkeypatch, _stellung("an"))
    aus, _ = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", KERN_EDIT, "Edit")
    grund = _deny(aus)["permissionDecisionReason"]
    assert "Halte-Tafel" in grund and "h4" in grund
    assert "sofern kein anderes Muster sie sperrt" in grund  # A3-R2
    assert "Löschung sperrt der Wächter immer" not in grund and "Ziel-Karten-Go:" not in grund

    _kommentar(monkeypatch, ("egal", None))
    aus, _ = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", _karte(tmp_path), "Edit")
    grund = _deny(aus)["permissionDecisionReason"]
    assert "Ziel-Karten-Go:" in grund and "Löschung sperrt der Wächter immer" not in grund
    assert "Halte-Tafel" not in grund


def test_sperr_text_frage_statt_handgriff(waechter, monkeypatch, tmp_path):
    """RV-9: kein gemeinsamer Handgriff-Satz fuer Kern/Abnahme, Loeschen bleibt Handgriff."""
    _tafel_attrappe(monkeypatch, _stellung("an"))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", KERN_EDIT, "Edit")
    kern = _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["sperre"] == "gesperrt"
    assert "Kein Handgriff" in kern and "Hans im Chat" in kern
    assert "zuerst" in kern and "zeigen <nr>" in kern
    assert "Tafel gerade nicht lesbar" in kern and "später wiederholen" in kern
    # RV-9 Runde 5: ein ersatzweises `an` bei Lesefehler ist keine Frage an Hans.
    assert ('Meldet `zeigen` dabei „nicht lesbar“, gilt das angezeigte `an` nur ersatzweise: '
            'nicht Hans fragen, sondern die Aktion später wiederholen. '
            'Steht sie auf `semi` oder `aus` und die Sperre kommt trotzdem, war die Tafel gerade nicht lesbar '
            '(später wiederholen), oder der Ordner hat keinen Ticket-Zweig (im Ticket-Ordner arbeiten). '
            'Kein Handgriff: Steht sie wirklich auf `an`, Hans im Chat fragen,') in kern
    assert "keinen Ticket-Zweig" in kern and "im Ticket-Ordner arbeiten" in kern
    assert "Bis dahin mit allem anderen weiterarbeiten." in kern
    assert "halte_tafel.py handgriff" not in kern
    assert "genau diese Stellung" in kern and "ein allgemeines Ja zur Änderung genügt nicht" in kern
    assert "--wortlaut '<Hans-Wortlaut>' --fundort Chat" in kern
    assert kern.index("protokoll --ticket") < kern.index("erst dann die Aktion wiederholen")
    for feld in ("schluessel", "stellung", "frage", "wahl", "grund", "rueckholweg", "gegencheck"):
        assert "--" + feld in kern

    _kommentar(monkeypatch, ("egal", None))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", _karte(tmp_path), "Edit")
    ziel = _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["sperre"] == "gesperrt"
    assert "Kein Handgriff" in ziel and "Hans im Chat" in ziel
    assert "halte_tafel.py handgriff" not in ziel and "in derselben Änderung" in ziel
    assert "die Zeile allein vorab einzutragen sperrt erneut" in ziel

    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe",
                            {"command": "rm scripts/einordnung.py"})
    loeschen = _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["sperre"] == "gesperrt"
    assert "auch nach einem Ja" in loeschen and "ohne Frage und ohne Handgriff" in loeschen
    assert "halte_tafel.py handgriff --ticket <nr>" in loeschen
    assert "--fester-halt loeschung" in loeschen
    assert "--warum '<Halt (2) und Pfad>'" in loeschen
    assert ", außer bei Kern-, Regel- und Hook-Pfaden: dort gilt auch fürs Verschieben `h4`" in loeschen

    # Gemischte Muster: eine Loeschung oeffnet weder h4 noch die Ziel-Karten-Abnahme.
    loesch_zusatz = (
        "`h4` und Ziel-Karten-Abnahme öffnen eine Löschung nicht; Hans dafür nicht danach fragen. "
        "Enthält der Befehl auch eine Änderung an einem Kern-, Regel-, Hook- oder Ziel-Karten-Pfad: "
        "diese in einem eigenen Befehl ausführen, dann nennt der Wächter den Weg dafür.")
    for muster in (["loeschen", "kern_regel_pfad"], ["loeschen", "ziel_karte_feld"],
                   ["loeschen", "kern_regel_pfad", "ziel_karte_feld"]):
        lage = {"ticket": "4711", "pfade": ["AGENTS.md"], "loescht": ["AGENTS.md"], "sperre": None}
        grund = waechter._sperre(lage, {"treffer": muster, "unklar_regeln": []})
        assert lage["sperre"] == "gesperrt"
        assert "halte_tafel.py handgriff --ticket <nr>" in grund
        assert grund.count(loesch_zusatz) == 1
        assert "Kein Handgriff" not in grund and "setzen h4=" not in grund

    # RV-9 Runde 4: Loeschen mit Kern-Pfad nennt nur den getrennten Aenderungsbefehl.
    repo = _repo(tmp_path, "ticket/4711-probe")
    (repo / ".claude/unterordner").mkdir(parents=True)
    (repo / ".claude/unterordner/x.txt").write_text("Probe\n", encoding="utf-8")
    _git_still(repo, "add", ".claude/unterordner/x.txt")
    for befehl in ("rm .claude/unterordner/x.txt", "rm -r .claude/unterordner"):
        aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe",
                                {"command": befehl})
        grund = _deny(aus)["permissionDecisionReason"]
        assert zeile["lage"]["sperre"] == "gesperrt"
        assert set(zeile["treffer"]) == {"loeschen", "kern_regel_pfad"}
        assert "halte_tafel.py handgriff --ticket <nr>" in grund
        assert grund.count(loesch_zusatz) == 1
        assert "Kein Handgriff" not in grund and "setzen h4=" not in grund

    # Loeschen und Aendern verschiedener Pfade: ebenfalls nur der Trenn-Hinweis.
    repo = _repo(tmp_path, "ticket/4711-probe")
    (repo / "docs").mkdir()
    (repo / "docs/alt.md").write_text("Probe\n", encoding="utf-8")
    _git_still(repo, "add", "docs/alt.md")
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe",
                            {"command": "rm docs/alt.md && echo x >> AGENTS.md"})
    grund = _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["sperre"] == "gesperrt"
    assert set(zeile["treffer"]) == {"loeschen", "kern_regel_pfad"}
    assert grund.count(loesch_zusatz) == 1
    assert "halte_tafel.py handgriff --ticket <nr>" in grund
    assert "Kein Handgriff" not in grund and "setzen h4=" not in grund

    # Ebenso fuer Ziel-Karten und fuer teilweise geloeschte Kern-Pfade (nur Text-Zusammenbau).
    for muster in (["loeschen", "kern_regel_pfad"], ["loeschen", "ziel_karte_feld"]):
        lage = {"ticket": "4711", "pfade": ["AGENTS.md", "plan.md"],
                "loescht": ["AGENTS.md"], "sperre": None}
        grund = waechter._sperre(lage, {"treffer": muster, "unklar_regeln": []})
        assert lage["sperre"] == "gesperrt"
        assert grund.count(loesch_zusatz) == 1
        assert "Kein Handgriff" not in grund and "setzen h4=" not in grund
        assert "halte_tafel.py handgriff --ticket <nr>" in grund


def test_go_pruefen_importfehler_sperrt_statt_durchzulassen(waechter, monkeypatch, tmp_path):
    """R4-E3: blockierter `halte_tafel`-Import im Pruefpfad = nicht belegt = Sperre, kein Durchlass."""
    monkeypatch.setitem(sys.modules, "halte_tafel", None)  # `import halte_tafel` wirft ImportError
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert _deny(aus)["permissionDecisionReason"].startswith("Wächter sperrt")
    assert zeile["lage"]["ziel_karte_go"] is False and zeile["lage"]["sperre"] == "gesperrt"


@pytest.mark.parametrize("fehler", [RuntimeError("kaputt"), SystemExit(3)])
def test_go_pruefen_importfehler_oder_wurf_beim_lesen_sperrt(waechter, monkeypatch, tmp_path, fehler):
    """R4-E3: auch ein beliebiger Wurf in der `gh`-Lesung (nicht nur ImportError) sperrt."""
    _kommentar(monkeypatch, None)  # Antwort wird gleich ersetzt
    import halte_tafel

    def gh(args, zeit, eingabe=None):
        raise fehler

    monkeypatch.setattr(halte_tafel, "_gh", gh)
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert _deny(aus)["permissionDecisionReason"].startswith("Wächter sperrt")
    assert zeile["lage"]["ziel_karte_go"] is False and zeile["lage"]["sperre"] == "gesperrt"


def test_go_pruefen_ohne_go_zeile_importiert_halte_tafel_nicht(waechter, monkeypatch, tmp_path):
    """R4-E3: ohne Go-Zeile wird `halte_tafel` gar nicht geladen; die Sperre steht trotzdem."""
    monkeypatch.setitem(sys.modules, "halte_tafel", None)
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, "ticket/4711-probe", _karte(tmp_path), "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False and zeile["lage"]["sperre"] == "gesperrt"


def test_unfoermige_go_zeile_aendert_den_abdruck(waechter):
    """R4-E4a: nur eine voll formgueltige Go-Zeile faellt aus dem Abdruck; jede andere Praefix-Zeile zaehlt mit."""
    basis = waechter.ziel_karte_abdruck(NEU_PAPIER)
    assert waechter.ziel_karte_abdruck(
        NEU_PAPIER.replace("neu\n", "neu\n" + _go_zeile(waechter) + "\n")) == basis
    assert waechter.ziel_karte_abdruck(
        NEU_PAPIER.replace("neu\n", "neu\nZiel-Karten-Go: Kernziel: B ersetzt A\n")) != basis
    assert waechter.ziel_karte_abdruck(
        NEU_PAPIER.replace("neu\n", "neu\nZiel-Karten-Go: 2026-11-29 sha:000000000000\n")) != basis


def test_hoechstens_ein_gh_aufruf_bei_mehreren_go_zeilen(waechter, monkeypatch, tmp_path):
    """Alte Go-Zeilen werden nicht gelesen: bei zwei alten und einer neuen Zeile genau ein `gh`-Aufruf."""
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    alte = "\n".join([_go_zeile(waechter, sha="0" * 12), _go_zeile(waechter, sha="1" * 12)])
    eingabe = _karte_mit_alt(tmp_path, alte, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == "" and zeile["lage"]["ziel_karte_go"] is True
    assert len(gerufen) == 1


def _karte_mit_alt(tmp_path, alte_zeilen, neue_zeilen):
    """Wie `_karte`, aber die Datei traegt `alte_zeilen` schon im Karten-Block; der Edit haengt `neue_zeilen` an."""
    ziel = tmp_path / "plan.md"
    ziel.write_text("# Plan\n## Ziel-Karte\nalt\n\n%s\n## Andere\nx\n" % alte_zeilen, encoding="utf-8")
    return {"file_path": str(ziel), "old_string": "alt\n\n" + alte_zeilen,
            "new_string": "neu\n\n%s\n%s" % (alte_zeilen, neue_zeilen)}


# ---- Audit R1 (0b598a6ffafc): A-K1, A-K2, A-R1, A-R2, A-H1 ----

FREMDE_ZEILE = 'Ziel-Karten-Go: 2026-12-01 sha:000000000000 "Kernziel A entfaellt, neu gilt B" ' + LINK


@pytest.mark.parametrize("reihenfolge", [1, -1])
def test_audit_k1_belegte_plus_unbelegte_zweite_neue_zeile_sperrt(waechter, monkeypatch, tmp_path, reihenfolge):
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    eingabe = _karte(tmp_path, "\n".join([_go_zeile(waechter), FREMDE_ZEILE][::reihenfolge]))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    grund = _deny(aus)["permissionDecisionReason"]
    assert "2 neue Go-Zeilen, je Änderung ist genau eine erlaubt" in grund
    assert zeile["lage"]["ziel_karte_go"] is False and gerufen == []


@pytest.mark.parametrize("dazu,grundteil", [
    ([FREMDE_ZEILE], "Fingerabdruck passt nicht"),   # eine neue Zeile, sha passt nicht
    (["BELEGT", FREMDE_ZEILE], "2 neue Go-Zeilen"),                    # verdoppelte alte Zeile zaehlt als neu
])
def test_audit_k1_alte_belegte_zeile_deckt_neue_unbelegte_nicht(waechter, monkeypatch, tmp_path, dazu, grundteil):
    """Der nachgestellte Weg: die belegte Zeile steht schon da, ein Edit haengt weitere an."""
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    go = _go_zeile(waechter)
    ziel = tmp_path / "plan.md"
    ziel.write_text(NEU_PAPIER.replace("neu\n", "neu\n%s\n" % go), encoding="utf-8")
    angehaengt = [go if z == "BELEGT" else z for z in dazu]
    eingabe = {"file_path": str(ziel), "old_string": go, "new_string": "\n".join([go, *angehaengt])}
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert grundteil in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False and gerufen == []


def test_audit_r1_alte_unlesbare_plus_neue_belegte_zeile_geht_durch(waechter, monkeypatch, tmp_path):
    """Die alte Zeile traegt den passenden sha, aber einen toten Link; gelesen wird nur die neue."""
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    alt = _go_zeile(waechter, wort="steht nirgends", link=LINK.replace("7249263562", "1"))
    eingabe = _karte_mit_alt(tmp_path, alt, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == "" and zeile["lage"]["ziel_karte_go"] is True
    assert len(gerufen) == 1 and gerufen[0][0][1].endswith("/comments/7249263562")


@pytest.mark.parametrize("block", [
    "~~~\n%s\n~~~",
    "~~~~text\n~~~\n%s\n~~~~",  # ein kuerzerer Zaun schliesst den laengeren nicht
    "  ~~~\n%s",                # eingerueckt und nicht geschlossen
])
def test_audit_k2_go_zeile_im_tilde_block_sperrt(waechter, monkeypatch, tmp_path, block):
    # Zeile und Kommentar tragen den sha der Karte ohne die Go-Zeile: ohne ~~~-Behandlung waere das ein Beleg.
    sha = waechter.ziel_karte_abdruck(NEU_PAPIER.replace("neu\n", "neu\n\n%s\n" % block.replace("\n%s", "")))
    eingabe = _karte(tmp_path, block % _go_zeile(waechter, sha=sha))
    gerufen = _kommentar(monkeypatch, ("Hans: „%s“. sha:%s" % (WORT, sha), None))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False and gerufen == []


def test_audit_k2_zeile_nach_geschlossenem_tilde_block_zaehlt(waechter, monkeypatch, tmp_path):
    beispiel = "~~~\nBeispiel\n~~~\n"
    sha = waechter.ziel_karte_abdruck(NEU_PAPIER.replace("neu\n", "neu\n\n" + beispiel))
    _kommentar(monkeypatch, ("„%s“ sha:%s" % (WORT, sha), None))
    eingabe = _karte(tmp_path, beispiel + _go_zeile(waechter, sha=sha))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == "" and zeile["lage"]["ziel_karte_go"] is True


@pytest.mark.parametrize("issue_url", [ISSUE_URL.replace("/915", "/916"), ISSUE_URL.replace("/915", "/1915"), ""])
def test_audit_r2_kommentar_aus_anderem_issue_sperrt(waechter, monkeypatch, tmp_path, issue_url):
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter), None), issue_url=issue_url)
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert zeile["lage"]["ziel_karte_go"] is False and len(gerufen) == 1


def test_audit_r2_pr_link_mit_issues_url_geht_durch(waechter, monkeypatch, tmp_path):
    _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    eingabe = _karte(tmp_path, _go_zeile(waechter, link=LINK.replace("/issues/", "/pull/")))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == "" and zeile["lage"]["ziel_karte_go"] is True


@pytest.mark.parametrize("wort,kommentar,durch", [
    ("Ja", "Im „Jahr“ danach.", False),
    ("Ja", "„Ja“, so", True),
    ("sha:abc123", "„sha:abc123“ steht hier.", False),    # ein `sha:`-Token zaehlt auch zitiert nicht mit
    ("sha:abc123 gut", "„sha:abc123 gut“", False),
    ("vier Felder", "„vier\nFelder“ sind gut", True),
    ("vier Feld", "„vier Felder“ sind gut", False),
    ("ier Felder", "„vier Felder“ sind gut", False),
    ("die gut", "„die sha:abc123 gut“", False),   # das entfernte Token fuegt keine Wortfolge zusammen
])
def test_audit_h1_wortlaut_nur_als_vollstaendiges_zitat(waechter, monkeypatch, tmp_path, wort, kommentar, durch):
    _kommentar(monkeypatch, ("%s\nsha:%s" % (kommentar, waechter.ziel_karte_abdruck(NEU_PAPIER)), None))
    eingabe = _karte(tmp_path, _go_zeile(waechter, wort=wort))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert zeile["lage"]["ziel_karte_go"] is durch
    assert (aus == "") is durch


@pytest.mark.parametrize("nachsatz,durch", [
    ("abcd", False),     # laengerer Hex-Wert mit passendem 12er-Anfang
    ("A", False),
    (".", True),
    ("", True),          # Zeilenende
    (" und mehr", True),
])
def test_audit_a3_r1_sha_nur_als_abgegrenzter_wert(waechter, monkeypatch, tmp_path, nachsatz, durch):
    sha = waechter.ziel_karte_abdruck(NEU_PAPIER)
    _kommentar(monkeypatch, ("Hans: „%s“, bitte so. sha:%s%s" % (WORT, sha, nachsatz), None))
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert zeile["lage"]["ziel_karte_go"] is durch
    assert (aus == "") is durch


def test_audit_a3_r2_sperrtext_kern_regel_pfad_nennt_andere_muster(waechter):
    assert "sofern kein anderes Muster sie sperrt" in waechter.SPERR_WEG["kern_regel_pfad"]


def test_ziel_karte_go_im_codeblock_zaehlt_nicht(waechter, monkeypatch, tmp_path):
    gerufen = _kommentar(monkeypatch, ("Hans: " + WORT, None))
    go = "```\n%s\n```" % _go_zeile(waechter)
    aus, _ = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, _karte(tmp_path, go), "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"] and gerufen == []


def test_restzeit_aufgebraucht_liest_nicht_und_sperrt(waechter, monkeypatch, tmp_path):
    # Gemeinsamer Pfad: nach der Tafel-Lesung bleibt unter 1 s des Gesamtbudgets -> keine Kommentar-Lesung.
    gerufen = _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    eingabe = _karte(tmp_path, _go_zeile(waechter))
    # Der erste Aufruf (main-Start) liefert t0, alle weiteren t0 + GESAMT_ZEIT - 0.5 (Tafel-Lesung hat fast alles verbraucht).
    t0 = time.monotonic()
    werte = iter([t0])
    monkeypatch.setattr(waechter.time, "monotonic", lambda: next(werte, t0 + waechter.GESAMT_ZEIT - 0.5))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert gerufen == [] and zeile["lage"]["ziel_karte_go"] is False


# ---- Freigabe nur am Ticket der Arbeit, von berechtigtem Konto, mit vollstaendigem Zitat ----

def _go_lauf(waechter, monkeypatch, tmp_path, *, zweig=GO_ZWEIG, body=None, konto="MEMBER", link=LINK,
             issue="915", wort=WORT):
    gerufen = _kommentar(monkeypatch, (body or _kommentar_text(waechter, wort=wort), None),
                         issue_url=ISSUE_URL.replace("/915", "/" + issue), konto=konto)
    eingabe = _karte(tmp_path, _go_zeile(waechter, wort=wort, link=link))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, zweig, eingabe, "Edit")
    return aus, zeile["lage"]["ziel_karte_go"], gerufen


@pytest.mark.parametrize("zweig,link,issue", [
    (GO_ZWEIG, LINK.replace("kalter-stern", "anderes-repo"), "915"),
    (GO_ZWEIG, LINK.replace("Hans-Henschel", "Jemand"), "915"),
    ("ticket/4711-probe", LINK, "915"),
    ("arbeit", LINK, "915"),
])
def test_go_nur_am_richtigen_ort(waechter, monkeypatch, tmp_path, zweig, link, issue):
    aus, belegt, gerufen = _go_lauf(waechter, monkeypatch, tmp_path, zweig=zweig, link=link, issue=issue)
    assert belegt is False and "Ziel-Karten-Feld" in _deny(aus)["permissionDecisionReason"]
    assert gerufen == []


@pytest.mark.parametrize("konto,durch", [("OWNER", True), ("MEMBER", True), ("COLLABORATOR", True),
                                         ("CONTRIBUTOR", False), ("NONE", False), ("", False)])
def test_go_braucht_berechtigtes_konto(waechter, monkeypatch, tmp_path, konto, durch):
    aus, belegt, _ = _go_lauf(waechter, monkeypatch, tmp_path, konto=konto)
    assert belegt is durch and (aus == "") is durch


@pytest.mark.parametrize("wort,kommentar,durch", [
    ("Ja", "Nein, NICHT Ja", False),
    ("passt soweit", "„passt soweit, aber …“", False),
    ("passt soweit", "passt soweit", False),
    ("passt soweit", "„passt“ sha:abc123 „soweit“", False),
    ("passt soweit", "„passt sha:abc123 soweit“", False),
    ("passt soweit", "Hans: „passt soweit“", True),
    ("passt soweit", 'Hans: "passt soweit"', True),
    ("passt soweit", "Hans: “passt soweit”", True),
    ("passt soweit", "Hans: «passt\n soweit»", True),
])
def test_go_braucht_vollstaendiges_zitat(waechter, monkeypatch, tmp_path, wort, kommentar, durch):
    body = "%s\nsha:%s" % (kommentar, waechter.ziel_karte_abdruck(NEU_PAPIER))
    aus, belegt, _ = _go_lauf(waechter, monkeypatch, tmp_path, wort=wort, body=body)
    assert belegt is durch and (aus == "") is durch


@pytest.mark.parametrize("zweig,datei,mit_sha,durch", [
    (GO_ZWEIG, "plan.md", True, True),
    ("arbeit", "docs/vorhaben/sys/915-probe/plan.md", True, True),
    ("ticket/4711-probe", "docs/vorhaben/sys/915-probe.md", True, True),     # Eltern-Ticket am Plan-Ordner
    ("ticket/4711-probe", "docs/vorhaben/sys/915-probe.md", False, False),
    ("ticket/4711-probe", "docs/vorhaben/sys/916-probe.md", True, False),    # Kommentar an einem dritten Ticket
    ("arbeit", "docs/plan.md", True, False),                                 # kein Ticket bekannt
])
def test_go_ticket_aus_zweig_oder_plan_ordner(waechter, monkeypatch, tmp_path, zweig, datei, mit_sha, durch):
    _kommentar(monkeypatch, (_kommentar_text(waechter) if mit_sha else "„%s“" % WORT, None))
    ablage = tmp_path / "ablage"
    ablage.mkdir()
    eingabe = _karte(ablage, _go_zeile(waechter))
    repo = _repo(tmp_path, zweig)
    ziel = repo / datei
    ziel.parent.mkdir(parents=True, exist_ok=True)
    Path(eingabe["file_path"]).replace(ziel)
    eingabe["file_path"] = str(ziel)
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, zweig, eingabe, "Edit")
    assert zeile["lage"]["ziel_karte_go"] is durch and (aus == "") is durch


def test_ticket_repo_gleich_welle_merge(waechter):
    import welle_merge
    assert waechter.GO_REPO == welle_merge.TICKET_REPO


@pytest.mark.parametrize("aenderung,nennt", [
    ({"link": LINK.replace("kalter-stern", "anderes-repo")}, "Link zeigt nicht ins Ticket-Repo"),
    ({"zweig": "ticket/4711-probe"}, "nicht am Ticket der Arbeit"),
    ({"konto": "NONE"}, "Konto nicht berechtigt"),
    ({"body": "egal"}, "nicht vollständig in Anführungszeichen"),
])
def test_sperr_text_nennt_fehlende_bedingung(waechter, monkeypatch, tmp_path, aenderung, nennt):
    aus, belegt, _ = _go_lauf(waechter, monkeypatch, tmp_path, **aenderung)
    grund = _deny(aus)["permissionDecisionReason"]
    assert belegt is False and "fehlt: " in grund and nennt in grund
    assert "sha:" + waechter.ziel_karte_abdruck(NEU_PAPIER) in grund and "„<Hans-Wortlaut>“ sha:<12 hex>" in grund
    assert WORT not in grund and "ursprünglichen Kommentar" in grund


@pytest.mark.parametrize("weise", ["--merge", "--apply"])
def test_go_ticket_waehrend_eines_rebase(waechter, monkeypatch, tmp_path, weise):
    repo = _repo(tmp_path, GO_ZWEIG)
    wer = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")

    def stand(zahl):
        (repo / "scripts/einordnung.py").write_text("x = %d\n" % zahl, encoding="utf-8")
        _git_still(repo, *wer, "commit", "-q", "--no-verify", "-a", "-m", "stand")

    _git_still(repo, "branch", "basis")
    stand(2)
    _git_still(repo, "checkout", "-q", "basis")
    stand(3)
    _git_still(repo, "checkout", "-q", GO_ZWEIG)
    halt = subprocess.run(["git", "-C", str(repo), *wer, "rebase", weise, "basis"], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", timeout=TEST_TIMEOUT,
                          **verborgen_kwargs())
    assert halt.returncode != 0, halt.stdout + halt.stderr
    _kommentar(monkeypatch, (_kommentar_text(waechter), None))
    ablage = repo / "docs"  # Unterordner ohne Ticket-Nummer im Pfad
    ablage.mkdir()
    eingabe = _karte(ablage, _go_zeile(waechter))
    aus, zeile = _in_prozess(waechter, monkeypatch, tmp_path, GO_ZWEIG, eingabe, "Edit")
    assert aus == "" and zeile["lage"]["ziel_karte_go"] is True

    # Auch in einem zweiten Arbeitsordner desselben Repos.
    _git_still(repo, "rebase", "--abort")
    _git_still(repo, "checkout", "-q", "basis")
    baum = tmp_path / "baum"
    _git_still(repo, "worktree", "add", "-q", str(baum), GO_ZWEIG)
    halt = subprocess.run(["git", "-C", str(baum), *wer, "rebase", weise, "basis"], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", timeout=TEST_TIMEOUT,
                          **verborgen_kwargs())
    assert halt.returncode != 0, halt.stdout + halt.stderr
    assert waechter._ticket_aus_zweig(baum) == "915"
