"""#5640: echte Huellen in tmp_path, keine beschaedigten Live-Hooks.

V1/V4-Abweichung #5640: Ausfall und Python-Suche sind Prozessgrenzen; nur
Kopien werden gestoert. #5640 Runde 2: 20 s lassen Haenger schnell rot werden
(H6, kein Hook-Timer); die Grosslast muss wegen 10 s Harness unter 5 s bleiben.
"""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte sh-Huellen: Python-Ausfall, Interpreter-Suche und Eingabepuffer sind Prozessgrenzen",
    zustaendig="ticket-5640",
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402

HOOKS = ROOT / "scripts/hooks"
SH = shutil.which("sh")
WAECHTER = ("einordnung_waechter", "mainfolder_protect_block", "stash_block")
FEHLER = ("absturz", "import", "eingabe", "skript", "python")


@pytest.fixture(autouse=True)
def _helfer_isolation(tmp_path, monkeypatch):
    for key, name in (("KS_START_DIR", "start"), ("KS_TOR_TEXTFILE_DIR", "prom")):
        folder = tmp_path / name
        folder.mkdir()
        monkeypatch.setenv(key, str(folder))


def _lauf(tmp_path, name, command="ls", *, tool="Bash", fehler=None, kandidat=None,
          ohne_pfad=False, no_pathconv=False, raw_command=None,
          description=None, cwd=None, file_path="notiz.md", helfer_args="--werkzeug claude",
          grenze=None, zeitprog=None, git_haengt=False):
    hooks = tmp_path / "scripts/hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    for suffix in (".sh", ".py"):
        if suffix == ".py" and fehler == "skript":
            continue
        shutil.copy2(HOOKS / (name + suffix), hooks / (name + suffix))
    helper = HOOKS / "ausfall_melden.sh"
    if helper.exists():  # Verify RED laeuft absichtlich auch vor Einfuehrung des Helfers.
        shutil.copy2(helper, hooks / helper.name)
    script = hooks / (name + ".py")
    if fehler == "melder_fehlt":
        (hooks / helper.name).unlink()  # eigene, nie versionierte Testkopie
    if fehler == "melder_syntax":
        (hooks / helper.name).write_text('if then\n', encoding="utf-8")
    # Nur die Kopie bekommt eine kurze Grenze bzw. einen anderen Programm-Pfad.
    for variable, wert in (("GRENZE", grenze), ("ZEITPROG", zeitprog)):
        if wert is not None:
            huelle = hooks / (name + ".sh")
            huelle.write_bytes(re.sub(rb"(?m)^%s=[^\r\n]*" % variable.encode(),
                                      f"{variable}={shlex.quote(str(wert))}".encode(), huelle.read_bytes()))
    if fehler == "haenger":
        script.write_text("import time\ntime.sleep(15)\n", encoding="utf-8")
    if fehler == "hinweis":
        script.write_text("""print('{"hookSpecificOutput":{"additionalContext":"Hinweis"}}')\n""",
                          encoding="utf-8")
    if fehler == "exit2":
        script.write_text("print('UNVOLLSTAENDIG GEHEIM')\nraise SystemExit(2)\n", encoding="utf-8")
    if fehler == "absturz":
        script.write_text("print('UNVOLLSTAENDIG GEHEIM')\nraise RuntimeError('GEHEIM')\n", encoding="utf-8")
    elif fehler == "import":
        script.write_text("import nicht_vorhanden_5640\n", encoding="utf-8")
    elif fehler == "edit_ziel":
        # #5640 Runde 4: echter Kern faengt seinen Ziel-Fehler selbst; nur
        # Prozesszustand der Hook-Kopie stoeren, nie die Live-Dateien.
        text = script.read_text(encoding="utf-8")
        text = text.replace('if __name__ == "__main__":',
                            'def _ziel_fehler(*args):\n'
                            '    raise RuntimeError("GEHEIM")\n'
                            'import checks.mainfolder as _kern\n'
                            '_kern.is_main_target = _ziel_fehler\n'
                            'if __name__ == "__main__":')
        script.write_text(text, encoding="utf-8")
    # #5640: echte Werkzeugschemas trennen: kein fingiertes Loeschwort im
    # Bash-Objekt; nur Edit/Write tragen Datei-Inhalt (auch bei Grosslast).
    tool_input = ({"command": command} if tool in ("Bash", "PowerShell") else
                  {"file_path": file_path, "old_string": "rm GEHEIM",
                   "new_string": command, "content": command})
    if description is not None:
        tool_input["description"] = description
    payload = {"tool_name": tool, "cwd": str(tmp_path if cwd is None else cwd), "tool_input": tool_input}
    raw = json.dumps(payload, indent=2) if fehler == "cat_teil" else json.dumps(payload)
    if raw_command is not None:
        raw = raw.replace(json.dumps(command), '"' + raw_command + '"')
    if name == "helferstart_erinnerung" and fehler in ("gesund", "durchlass"):
        raw = json.dumps({"tool_name": "Agent", "tool_input": {"model": "haiku", "prompt": "GEHEIM"},
                          **({"agent_id": "unteragent"} if fehler == "durchlass" else {})})
    if command is None:
        raw = ""  # Wirklich leere Eingabe ist bei erfolgreichem cat gesund.
    if fehler == "eingabe":
        raw = raw[:-1] + " KAPUTT"
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp_path),
               KS_EINORDNUNG_WAECHTER_PROTOKOLL=str(tmp_path / "log.jsonl"),
               KS_EINORDNUNG_REGELN=str(ROOT / "scripts/einordnung_regeln.json"),
               PYTHONPATH=os.pathsep.join((str(ROOT / "scripts"), str(HOOKS))))
    if name == "helferstart_erinnerung":
        # Gesunde Abweisungen enthalten Umlaute auf stderr; Kind und Reader
        # verwenden dasselbe Encoding statt verlorener Readerthread-Ausgabe.
        # cp1252-Ausfaelle prueft test_eigener_ausfall_ist_laut_und_laesst_durch.
        env["PYTHONIOENCODING"] = "utf-8"
    # Auch ein echtes wurzeln-Importieren darf nur in diesem Wegwerf-Ort loggen.
    if fehler == "python":
        env["PATH"] = ""
    setup = 'python3() { "$REAL_PY" "$@"; }; python() { "$REAL_PY" "$@"; }; py() { "$REAL_PY" "$@"; }; '
    if fehler == "python":
        setup = ""
    if kandidat is not None:
        setup = f'python3() {{ return {kandidat}; }}; python() {{ "$REAL_PY" "$@"; }}; '
    if fehler == "python_exit2":
        # #5640 Runde 10: Python selbst kann vor Skriptstart Exit 2 liefern.
        setup = 'python3() { return 2; }; python() { return 2; }; py() { return 2; }; '
    if fehler == "puffer":
        # Runde 6: wirklich konsumierte/verlorene Nutzlast bleibt unlesbar;
        # V7: kein fingierter rm-Text ohne Lesen, da er nun beurteilt werden muss.
        # Jede Python-Ausfuehrung waere ein Fehler, selbst wenn sie 0 liefert.
        setup = ('cat() { while IFS= read -r ZEILE || [ -n "$ZEILE" ]; do :; done; return 1; }; '
                 'python3() { printf PYTHON_UNERLAUBT >&2; return 0; }; '
                 'python() { python3; }; py() { python3; }; ')
    if fehler in ("cat_ungelesen", "cat_verworfen", "cat_teil"):
        # Systemgrenze cat: nie Python starten, auch nach lesbarem Rest nicht.
        lesen = ('while IFS= read -r ZEILE || [ -n "$ZEILE" ]; do :; done; '
                 if fehler == "cat_verworfen" else "")
        if fehler == "cat_teil":
            lesen = 'IFS= read -r ZEILE; printf \'%s\\n\' "$ZEILE"; '
        setup = ('cat() { ' + lesen + 'return 1; }; '
                 'python3() { printf PYTHON_UNERLAUBT >&2; return 0; }; '
                 'python() { python3; }; py() { python3; }; ')
    env["REAL_PY"] = sys.executable
    if name in WAECHTER and fehler != "python":
        # Die drei Huellen starten Python als Programm: Schein-Programme im PATH
        # statt Shell-Funktionen; nur die cat-Attrappe bleibt eine Funktion.
        koerper = dict.fromkeys(("python3", "python", "py"), 'exec "$REAL_PY" "$@"')
        if kandidat is not None:
            koerper["python3"] = f"exit {kandidat}"
        if fehler == "python_exit2":
            koerper = dict.fromkeys(koerper, "exit 2")
        if fehler in ("puffer", "cat_ungelesen", "cat_verworfen", "cat_teil"):
            koerper = dict.fromkeys(koerper, "printf PYTHON_UNERLAUBT >&2; exit 0")
        if git_haengt:
            # Ohne Protokoll-Variable sucht die Huelle den Ort selbst; exec: kein Enkel haelt die Ausgabe.
            koerper["git"] = "exec sleep 15"
            del env["KS_EINORDNUNG_WAECHTER_PROTOKOLL"]
        schein = tmp_path / "bin"
        schein.mkdir(exist_ok=True)
        for programm, zeile in koerper.items():
            (schein / programm).write_text(f"#!/bin/sh\n{zeile}\n", encoding="utf-8", newline="\n")
            (schein / programm).chmod(0o755)
        env["PATH"] = str(schein) + os.pathsep + env["PATH"]
        setup = setup.partition("python3() {")[0] if setup.startswith("cat() {") else ""
    if no_pathconv:
        env["MSYS_NO_PATHCONV"] = "1"
    aufruf = name + ".sh" if ohne_pfad else (hooks / (name + ".sh")).as_posix()
    quelle = '. "./$0"' if ohne_pfad else '. "$0"'
    if name == "helferstart_erinnerung":
        quelle += ' ' + helfer_args
    p = subprocess.run([SH, "-c", setup + quelle, aufruf],
                       input=raw, text=True, encoding="utf-8", capture_output=True,
                       cwd=hooks if ohne_pfad else tmp_path, env=env, timeout=20,
                       **verborgen_kwargs())
    return p


# W13-B3 Popup V1/V4: echte kopierte Huelle; nur Prozess-/Dateigrenzen stoeren.
# Verify RED HF18: bisher still, Teil-stdout oder unbelegter Exit 2.
@pytest.mark.parametrize("fehler", ["skript", "python", "absturz", "import", "exit2",
                                    "python_exit2", "puffer", "cat_teil", "melder_fehlt",
                                    "melder_syntax", "eingabe"])
@pytest.mark.parametrize("tool", ["", "RemoteTrigger"])
def test_popup_huelle_ausfall_ist_laut_und_sperrt_nie(tmp_path, fehler, tool):
    p = _lauf(tmp_path, "popup_block", "rm GEHEIM; git stash", tool=tool,
              fehler=fehler, kandidat=3 if fehler.startswith("melder_") else None)
    assert p.returncode == 0
    assert len(p.stdout.splitlines()) == 1 and p.stdout.isascii()
    obj = json.loads(p.stdout)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and "permissionDecision" not in h
    assert obj["systemMessage"] == h["additionalContext"]
    text = obj["systemMessage"]
    for wort in ("popup_block ausgefallen", "Pop-up", "RemoteTrigger", "ungeprueft",
                 "laeuft durch", "reparieren"):
        assert wort in text
    assert "GEHEIM" not in p.stdout and "UNVOLLSTAENDIG" not in p.stdout
    assert "PYTHON_UNERLAUBT" not in p.stderr and p.stderr
    if fehler != "eingabe":
        assert len([z for z in p.stderr.splitlines() if z.startswith("[popup_block.sh]")]) == 1


# Verify RED H8/H9: H8 war gesperrt; H9 braucht ein belegtes Sperr-JSON.
@pytest.mark.parametrize("tool", ["AskUserQuestion", "TaskCreate", "TaskUpdate", "RemoteTrigger",
                                  "TaskGet", "CronCreate"])
@pytest.mark.parametrize("kandidat", [None, 49, 126, 127])
def test_popup_huelle_reicht_sperre_und_hinweis_durch(tmp_path, tool, kandidat):
    p = _lauf(tmp_path, "popup_block", tool=tool, kandidat=kandidat)
    if tool in ("TaskGet", "CronCreate"):
        assert (p.returncode, p.stdout, p.stderr) == (0, "", "")
        return
    assert p.returncode == (2 if tool == "RemoteTrigger" else 0)
    assert p.stdout.isascii() and len(p.stdout.splitlines()) == 1
    obj = json.loads(p.stdout)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse"
    if tool == "RemoteTrigger":
        assert h["permissionDecision"] == "deny"
        assert h["permissionDecisionReason"] == p.stderr
        assert "RemoteTrigger" in p.stderr and "AskUserQuestion" not in p.stderr
    else:
        assert "permissionDecision" not in h and p.stderr == ""
        assert obj["systemMessage"] == h["additionalContext"] and tool in obj["systemMessage"]


def test_popup_huelle_findet_melder_bei_windows_pfad(tmp_path):
    # V1/V4: echter nativer bash-Aufruf, Windows str(Path) traegt Backslashes.
    # Verify RED HF18: alte Huelle bleibt ohne Pruefkern still.
    hooks = tmp_path / "scripts/hooks"
    hooks.mkdir(parents=True)
    for name in ("popup_block.sh", "ausfall_melden.sh"):
        shutil.copy2(HOOKS / name, hooks / name)
    bash = shutil.which("bash", path=str(Path(SH).parent))
    assert bash is not None
    p = subprocess.run([bash, str(hooks / "popup_block.sh")], input='{"tool_name":null}',
                       text=True, encoding="utf-8", capture_output=True, cwd=tmp_path,
                       env=dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp_path), PATH="", MSYS_NO_PATHCONV="1"),
                       timeout=20, **verborgen_kwargs())
    assert p.returncode == 0 and len(p.stdout.splitlines()) == 1 and p.stdout.isascii()
    obj = json.loads(p.stdout)
    h = obj["hookSpecificOutput"]
    assert obj["systemMessage"] == h["additionalContext"] and "permissionDecision" not in h
    assert "Pop-up-Hinweis" in obj["systemMessage"]
    assert "RemoteTrigger" in p.stdout and "Ausfall-Melder fehlt" not in p.stdout
    assert "Pruefkern nicht gefunden" in p.stderr


# W13-B3 V1/V4: echte kopierte Huelle, Fehler nur an Prozess-/Dateigrenzen.
# Verify RED: alte Huelle bleibt still, gibt Teil-stdout aus oder endet mit 2/1.
@pytest.mark.parametrize("fehler", ["skript", "python", "absturz", "import", "exit2",
                                    "puffer", "cat_teil", "melder_fehlt"])
@pytest.mark.parametrize("command", ["rm -rf x", "git stash"])
def test_helferstart_huelle_ausfall_ist_laut_und_sperrt_nie(tmp_path, fehler, command):
    p = _lauf(tmp_path, "helferstart_erinnerung", command, tool="", fehler=fehler,
              kandidat=3 if fehler == "melder_fehlt" else None)
    assert p.returncode == 0
    assert len(p.stdout.splitlines()) == 1 and p.stdout.isascii()
    obj = json.loads(p.stdout)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and "permissionDecision" not in h
    assert obj["systemMessage"] == h["additionalContext"]
    assert "ungeprueft" in obj["systemMessage"] and "Helfer startet" in obj["systemMessage"]
    assert "GEHEIM" not in p.stdout and "UNVOLLSTAENDIG" not in p.stdout
    assert command not in p.stdout
    assert "PYTHON_UNERLAUBT" not in p.stderr


def test_helferstart_huelle_findet_melder_bei_windows_pfad(tmp_path):
    # V1/V4: Codex startet bash mit str(Path), auf Windows also Backslashes.
    # Verify RED: trotz vorhandenem Melder faelschlich "Ausfall-Melder fehlt".
    # POSIX faehrt denselben echten Start mit seinem vorhandenen nativen Pfad.
    hooks = tmp_path / "scripts/hooks"
    hooks.mkdir(parents=True)
    for name in ("helferstart_erinnerung.sh", "ausfall_melden.sh"):
        shutil.copy2(HOOKS / name, hooks / name)
    # Kein PATH: Ordner-Aufloesung und gemeinsamer Melder brauchen nur Bordmittel.
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp_path), PATH="",
               MSYS_NO_PATHCONV="1")
    bash = shutil.which("bash", path=str(Path(SH).parent))
    assert bash is not None, "bash neben der Test-Shell erforderlich"
    p = subprocess.run([bash, str(hooks / "helferstart_erinnerung.sh"),
                        "--werkzeug", "codex"],
                       input='{"tool_name":"spawn_agent","tool_input":{"prompt":"GEHEIM"}}',
                       text=True, encoding="utf-8", capture_output=True,
                       cwd=tmp_path, env=env, timeout=20, **verborgen_kwargs())
    assert p.returncode == 0
    assert len(p.stdout.splitlines()) == 1 and p.stdout.isascii()
    obj = json.loads(p.stdout)
    text = ("helferstart_erinnerung ausgefallen: Modellwahl, Weg-Zeile, Bau-Freigabe "
            "und Einlass blieben ungeprueft. Helfer startet; Waechter reparieren "
            "und erneut pruefen.")
    assert obj == {"systemMessage": text, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "additionalContext": text}}
    assert "Ausfall-Melder fehlt" not in p.stdout and "GEHEIM" not in p.stdout
    assert "Pruefkern nicht gefunden" in p.stderr


# Runde 3 Verify RED: Ausfall-JSON war laut, aber die Huelle verschwieg ihre Ursache.
# V1/V4: echte kopierte Huelle; nur die Eingabe-/Interpreter-/Dateigrenze stoeren.
@pytest.mark.parametrize("fehler,ursache", [
    ("puffer", "Eingabe nicht lesbar"),
    ("skript", "Pruefkern nicht gefunden"),
    ("python", "kein Python gefunden"),
    ("python_exit2", "Python-Code 2"),
    ("absturz", "Python-Code 1"),
    ("import", "Python-Code 1"),
])
def test_helferstart_huelle_nennt_die_ursache_auf_stderr(tmp_path, fehler, ursache):
    p = _lauf(tmp_path, "helferstart_erinnerung", tool="", fehler=fehler)
    assert p.returncode == 0
    assert len(p.stdout.splitlines()) == 1 and p.stdout.isascii()
    obj = json.loads(p.stdout)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and "permissionDecision" not in h
    assert obj["systemMessage"] == h["additionalContext"]
    zeilen = [z for z in p.stderr.splitlines() if z.startswith("[helferstart_erinnerung.sh]")]
    assert len(zeilen) == 1, p.stderr
    assert zeilen[0].startswith("[helferstart_erinnerung.sh] " + ursache)
    assert zeilen[0].isascii() and "GEHEIM" not in zeilen[0]
    if fehler == "skript":
        # V7: Pfadwert unveraendert pruefen, nur Windows-/POSIX-Trenner normalisieren.
        assert Path(zeilen[0].split(": ", 1)[1]) == tmp_path / "scripts/hooks/helferstart_erinnerung.py"


# Verify RED: leere stdin wurde bisher still durchgereicht.
# Hans 2026-12-29, m: gesunde Form-Funde sind jetzt Hinweise statt Abweisungen.
@pytest.mark.parametrize("fall", ["gesund", "durchlass", "leer", "kandidat49", "kandidat126", "kandidat127"])
@pytest.mark.parametrize("helfer_args", ["--werkzeug claude", "claude --weiteres-argument", "codex --weiteres-argument"])
def test_helferstart_huelle_gesund_reicht_durch(tmp_path, fall, helfer_args):
    kandidat = int(fall.removeprefix("kandidat")) if fall.startswith("kandidat") else None
    p = _lauf(tmp_path, "helferstart_erinnerung", command=None if fall == "leer" else "ls",
              fehler=("durchlass" if fall == "durchlass" else "gesund") if fall != "leer" else None,
              kandidat=kandidat, helfer_args=helfer_args)
    assert p.returncode == 0
    if fall == "durchlass":
        assert p.stdout == "" and p.stderr == ""
        return
    obj = json.loads(p.stdout)
    if fall == "leer":
        assert "[helferstart_erinnerung]" in p.stderr
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in h and "decision" not in obj
    assert obj["systemMessage"] == h["additionalContext"]
    if fall != "leer":
        assert "Begr" in h["additionalContext"]
        assert "startet trotzdem" in h["additionalContext"]
    assert "GEHEIM" not in p.stdout


def _ausfall(p, name, deny):
    assert p.returncode == 0, (p.returncode, p.stderr)
    assert len(p.stdout.splitlines()) == 1, p.stdout
    assert p.stdout.isascii()
    # #5640 Runde 4 / V7: stdout bleibt nutzlastfrei. Die ausdruecklich
    # verlangte direkte stderr-Weitergabe bewahrt auch ungefangene Tracebacks
    # einer absichtlich zerstoerten Kopie; dort ist Stille kein Vertrag mehr.
    assert "GEHEIM" not in p.stdout and "UNVOLLSTAENDIG" not in p.stdout
    if name == "einordnung_waechter":
        assert p.stderr == ""
    elif p.stderr:
        assert "Traceback" in p.stderr
    out = json.loads(p.stdout)
    specific = out["hookSpecificOutput"]
    assert specific["hookEventName"] == "PreToolUse"
    if deny:
        assert specific["permissionDecision"] == "deny"
        text = specific["permissionDecisionReason"]
        # Stash braucht keine Loesch-Alternative; Audit #5640: kein mv-Handgriff-Zwang.
        if name != "stash_block":
            assert "mv" in text and "Handgriff" in text
    else:
        assert "permissionDecision" not in specific
        assert out["systemMessage"] == specific["additionalContext"]
        text = out["systemMessage"]
    assert name in text and "ausgefallen" in text and "ungeprueft" in text
    return text


@pytest.mark.parametrize("fall", [
    "melder_einordnung", "melder_mainfolder", "melder_stash",
    "cat_rm_einordnung", "cat_rm_mainfolder", "cat_stash", "cat_durchlass",
    "python2_mainfolder_ls", "python2_mainfolder_rm", "python2_stash_ls", "python2_stash_stash",
], ids=["melder-einordnung", "melder-mainfolder", "melder-stash",
        "cat-rm-einordnung", "cat-rm-mainfolder", "cat-stash", "cat-durchlass",
        "python-exit2-mainfolder-ls", "python-exit2-mainfolder-rm",
        "python-exit2-stash-ls", "python-exit2-stash-stash"])
def test_ausfall_systemgrenzen_runde6(tmp_path, fall):
    # #5640 Runde 10: vorhandener Test um Python-Exit-2 ohne Urteil erweitern.
    # Nur Kopien, keine defekten Live-Hooks.
    if fall.startswith("python2_"):
        _, waechter, befehl = fall.split("_")
        name = "mainfolder_protect_block" if waechter == "mainfolder" else "stash_block"
        command = {"ls": "ls", "rm": "rm alt", "stash": "git stash"}[befehl]
        p = _lauf(tmp_path, name, command, fehler="python_exit2")
        _ausfall(p, name, befehl != "ls")
        assert p.stderr == ""
    elif fall.startswith("melder_"):
        name = {"melder_einordnung": WAECHTER[0],
                "melder_mainfolder": WAECHTER[1], "melder_stash": WAECHTER[2]}[fall]
        p = _lauf(tmp_path, name, fehler="melder_syntax", kandidat=3)
        assert p.returncode == 0 and p.stderr == ""
        assert len(p.stdout.splitlines()) == 1
        out = json.loads(p.stdout)
        specific = out["hookSpecificOutput"]
        assert name in out["systemMessage"] and "ungeprueft" in out["systemMessage"]
        assert specific["additionalContext"] and "permissionDecision" not in specific
    elif fall == "cat_durchlass":
        for name in WAECHTER:
            for fehler, command in (("cat_ungelesen", "ls"),
                                    ("cat_verworfen", "git stash" if name == "stash_block" else "rm alt.txt")):
                _ausfall(_lauf(tmp_path, name, command, fehler=fehler), name, False)
    else:
        name = {"cat_rm_einordnung": WAECHTER[0],
                "cat_rm_mainfolder": WAECHTER[1], "cat_stash": WAECHTER[2]}[fall]
        command = "git stash" if name == "stash_block" else "rm alt.txt"
        for fehler in ("cat_ungelesen", "cat_teil"):
            _ausfall(_lauf(tmp_path, name, command, fehler=fehler), name, True)


@pytest.mark.parametrize("name", WAECHTER[:2], ids=WAECHTER[:2])
@pytest.mark.parametrize("fehler", FEHLER, ids=FEHLER)
@pytest.mark.parametrize("command", ["rm alt.txt", "echo ok\nRm alt.txt", 'echo ok; \"rmdir\" alt',
                                     "Remove-Item alt", "git clean -fd", "git rm alt",
                                     r"\rm alt", r"C:\bin\rm.exe alt", r"C:\x\rmdir alt",
                                     r"x \u0026rm alt", r"\u0072\u006d alt"],
                         ids=["rm", "mehrzeilig-rm", "zitiert-rmdir", "remove-item",
                              "git-clean", "git-rm", "maskiert-rm", "pfad-rm-exe",
                              "pfad-rmdir", "unicode-trenner-rm", "unicode-rm"])
def test_ausfall_loeschbefehl_sperrt(tmp_path, name, fehler, command):
    # #5640: auch JSON-escapte Trenner und Import-/Eingabefehler muessen sperren.
    # Unicode-Escape roh einsetzen: json.dumps wuerde den Backslash verdoppeln.
    raw_command = command if command in (r"x \u0026rm alt", r"\u0072\u006d alt") else None
    _ausfall(_lauf(tmp_path, name, command, fehler=fehler, raw_command=raw_command), name, True)


@pytest.mark.parametrize("name", WAECHTER, ids=WAECHTER)
@pytest.mark.parametrize("fehler", (*FEHLER, "puffer"), ids=(*FEHLER, "puffer"))
@pytest.mark.parametrize("command", ["ls", "docker run --rm model npm format", "echo git stashable"],
                         ids=["ls", "docker-rm-option", "stash-teilwort"])
def test_ausfall_harmloser_befehl_laeuft_laut_durch(tmp_path, name, fehler, command):
    # #5640: kein stilles Fail-open und keine Teilwort-Fehlsperre im Notfilter.
    _ausfall(_lauf(tmp_path, name, command, fehler=fehler,
                   description='rm alt.txt; echo "rd"', cwd=tmp_path / "del"), name, False)
    if fehler == "puffer":
        log = tmp_path / "log.jsonl"
        assert log.exists() == (name == "einordnung_waechter")
        if log.exists():
            zeilen = log.read_text(encoding="utf-8").splitlines()
            assert len(zeilen) == 1
            assert json.loads(zeilen[0])["grund"] == "eingabe-lesefehler"


@pytest.mark.parametrize("name", WAECHTER[:2], ids=WAECHTER[:2])
@pytest.mark.parametrize("fehler", FEHLER, ids=FEHLER)
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"], ids=["Edit", "Write", "MultiEdit"])
def test_ausfall_edit_laeuft_laut_durch(tmp_path, name, fehler, tool):
    # #5640: Loeschwort im Dateiinhalt ist kein Shell-Befehl.
    text = _ausfall(_lauf(tmp_path, name, tool=tool, fehler=fehler), name, False)
    if name == "einordnung_waechter":
        assert "Ziel-Karten-Abnahme ungeprueft: nicht landen, bevor die Go-Zeile belegt ist" in text
    if name == "mainfolder_protect_block":
        # #5640: auch ein im Kern gefangener is_main_target-Fehler ist
        # Adapter-Ausfall, keine positiv erkannte Hauptordner-Sperre.
        p = _lauf(tmp_path, name, tool=tool, fehler="edit_ziel")
        _ausfall(p, name, False)
        assert p.stderr == ""  # gefangener Fehlertext GEHEIM darf nicht austreten


@pytest.mark.parametrize("fehler", FEHLER, ids=FEHLER)
@pytest.mark.parametrize("command", ["git stash", "git stash list", "GIT\tSTASH show", r"\u0067it stash"],
                         ids=["stash", "stash-list", "stash-tab-show", "unicode-stash"])
def test_ausfall_stash_sperrt(tmp_path, fehler, command):
    # #5640: im Ausfall auch lesende Stash-Aufrufe; gesund unveraendert erlaubt.
    _ausfall(_lauf(tmp_path, "stash_block", command, fehler=fehler,
                   raw_command=command if command.startswith(r"\u") else None), "stash_block", True)


@pytest.mark.parametrize("name", WAECHTER, ids=WAECHTER)
@pytest.mark.parametrize("tool,laenge,endung,fehler", [("Edit", 200_000, "", "absturz"),
                                                     ("Bash", 20_000, " rm alt", "absturz"),
                                                     ("Edit", 1_000_000, "", None)],
                         ids=["Edit-200000-absturz", "Bash-20000-rm-absturz", "Edit-1000000-gesund"])
def test_grosse_eingabe_wird_zuegig_beurteilt(tmp_path, name, tool, laenge, endung, fehler):
    # #5640 Runde 8: nur kurze Parameter/IDs; aelteres pytest kuerzt Nutzlast-IDs nicht.
    # #5640: echte Huelle mit grosser Nutzlast; Zeichen-Schleifen haengen/laufen quadratisch.
    # V3: echte Laufzeit ist hier das Ziel; 5 s Abstand zum 10-s-Harness, kein Schlafen.
    command = "x" * laenge + endung
    start = time.perf_counter()
    p = _lauf(tmp_path, name, command, tool=tool, fehler=fehler)
    dauer = time.perf_counter() - start
    if fehler is None:
        stderr = p.stderr
        if name == "mainfolder_protect_block":
            # #5640 / #5428: Ohne Rechner-Liste ist genau ein Orts-Hinweis erlaubt.
            zeilen = stderr.splitlines(keepends=True)
            for index, zeile in enumerate(zeilen):
                if zeile.startswith("ACHTUNG Orts-Liste: Rechner-Liste fehlt"):
                    del zeilen[index]
                    break
            stderr = "".join(zeilen)
        assert (p.returncode, p.stdout, stderr) == (0, "", "")
    else:
        _ausfall(p, name, tool == "Bash" and name != "stash_block")
    assert dauer < 5, f"{name}/{tool}: {dauer:.3f} s (Harness: 10 s)"


@pytest.mark.parametrize("name", WAECHTER, ids=WAECHTER)
@pytest.mark.parametrize("kandidat", [49, 126, 127], ids=["exit-49", "exit-126", "exit-127"])
def test_platzhalter_python_naechster_kandidat(tmp_path, name, kandidat):
    # #5640: command -v allein belegt keinen lauffaehigen Interpreter.
    p = _lauf(tmp_path, name, kandidat=kandidat)
    assert (p.returncode, p.stdout, p.stderr) == (0, "", "")


@pytest.mark.parametrize("name,tool,command,blockiert", [
    *((name, "Bash", command, False) for name in WAECHTER for command in ("ls", None)),
    ("mainfolder_protect_block", "Edit", "neu", True),
    ("stash_block", "Bash", "git stash", True),
], ids=[*(name + "-" + fall for name in WAECHTER for fall in ("ls", "leer")),
        "mainfolder-edit-sperre", "stash-sperre"])
@pytest.mark.parametrize("ohne_pfad,no_pathconv", [(False, False), (True, False), (False, True), (True, True)],
                         ids=["pfad-konvertiert", "ohne-pfad-konvertiert", "pfad-nativ", "ohne-pfad-nativ"])
def test_gesunder_waechter_unveraendert_still(tmp_path, name, tool, command, blockiert,
                                           ohne_pfad, no_pathconv):
    # #5640: echter Python-Adapter, auch ohne Slash in $0 und ohne MSYS-Pfadwandlung.
    # Runde 4: gesunde Sperren behalten Exit 2 UND den Grund auf stderr.
    p = _lauf(tmp_path, name, command, tool=tool,
              file_path=(tmp_path / "Bau_System/notiz.md").as_posix(),
              ohne_pfad=ohne_pfad, no_pathconv=no_pathconv)
    if blockiert:
        assert p.returncode == 2
        assert "Hauptordner-Sperre" in p.stderr if name == "mainfolder_protect_block" else "stash" in p.stderr
        # #5640 Runde 10 / V7: echte Stash-Sperre hat nun ebenfalls deny-JSON,
        # damit die Huelle Python-Exit-2 ohne Skripturteil als Ausfall erkennt.
        assert len(p.stdout.splitlines()) == 1
        specific = json.loads(p.stdout)["hookSpecificOutput"]
        assert specific["hookEventName"] == "PreToolUse"
        assert specific["permissionDecision"] == "deny"
        assert specific["permissionDecisionReason"] in p.stderr
        if name == "stash_block":
            assert p.stdout.isascii()
            assert specific["permissionDecisionReason"] == p.stderr
    else:
        assert (p.returncode, p.stdout, p.stderr) == (0, "", "")


def _werkzeug_grenze(name):
    settings = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    grenzen = [haken["timeout"] for gruppe in settings["hooks"]["PreToolUse"]
               for haken in gruppe["hooks"] if f"/{name}.sh" in haken["command"]]
    assert grenzen, name
    return min(grenzen)


def _haenger(tmp_path, name, command, *, tool="Bash", git_haengt=False):
    start = time.perf_counter()
    p = _lauf(tmp_path, name, command, tool=tool, fehler="haenger", grenze=1, git_haengt=git_haengt)
    dauer = time.perf_counter() - start
    # Die Huelle endet erst, wenn auch die Ausgabe des Python-Teils geschlossen ist.
    # Hoechstens 10 s fuer alle Huellen: der Schein-Haenger endet erst nach 15 s.
    assert dauer < min(_werkzeug_grenze(name), 10), f"{name}: {dauer:.3f} s"
    return p


def test_haenger_sperrt_loeschen_und_stash_rechtzeitig(tmp_path):
    for name, command in ((WAECHTER[0], "rm -rf build/alt docs/alt.md"),
                          (WAECHTER[1], "rm -rf build/alt docs/alt.md"),
                          (WAECHTER[2], "git stash push -u")):
        _ausfall(_haenger(tmp_path, name, command), name, True)


def test_haenger_laesst_harmloses_laut_durch(tmp_path):
    for name, tool in (*((name, "Bash") for name in WAECHTER),
                       *((name, "Edit") for name in WAECHTER[:2])):
        _ausfall(_haenger(tmp_path, name, "ls", tool=tool), name, False)


def test_zeitgrenze_kleiner_als_werkzeug_grenze():
    # Nur die Zahlenwerte; dass die Grenze wirkt, zeigen die Haenger-Tests am Verhalten.
    grenzen = {}
    for name in WAECHTER:
        text = (HOOKS / (name + ".sh")).read_text(encoding="utf-8")
        treffer = re.search(r"(?m)^GRENZE=([0-9.]+)", text)
        assert treffer, f"{name}: keine innere Grenze"
        grenzen[name] = float(treffer.group(1))
        assert 0 < grenzen[name] < _werkzeug_grenze(name), name
    # Das eigene Zeitbudget des Einordnungs-Waechters passt unter seine Grenze.
    quelle = (HOOKS / "einordnung_waechter.py").read_text(encoding="utf-8")
    budget = float(re.search(r"(?m)^GESAMT_ZEIT = ([0-9.]+)", quelle).group(1))
    assert grenzen["einordnung_waechter"] > budget
    # Vorhanden sein muss das Programm nur unter Windows (Git-Installation bringt es mit). Anderswo darf
    # der feste Pfad fehlen; dann meldet die Huelle das (test_ohne_timeout_programm_meldet_die_huelle).
    if sys.platform == "win32":
        assert subprocess.run([SH, "-c", "[ -x /usr/bin/timeout ]"], check=False,
                              stdin=subprocess.DEVNULL, timeout=20,
                              **verborgen_kwargs()).returncode == 0


def test_ohne_timeout_programm_meldet_die_huelle(tmp_path):
    fehlt = (tmp_path / "fehlt/timeout").as_posix()
    for name in WAECHTER:
        p = _lauf(tmp_path, name, "ls", zeitprog=fehlt)
        assert (p.returncode, p.stderr) == (0, ""), name
        assert len(p.stdout.splitlines()) == 1 and p.stdout.isascii(), p.stdout
        obj = json.loads(p.stdout)
        h = obj["hookSpecificOutput"]
        assert h["hookEventName"] == "PreToolUse" and "permissionDecision" not in h
        assert obj["systemMessage"] == h["additionalContext"]
        assert name in obj["systemMessage"] and fehlt in obj["systemMessage"]


def test_ohne_timeout_programm_bleiben_urteile(tmp_path):
    fehlt = (tmp_path / "fehlt/timeout").as_posix()
    (tmp_path / "alt.txt").write_text("alt", encoding="utf-8")
    for git in (["init", "-q"], ["add", "alt.txt"]):
        subprocess.run(["git", *git], cwd=tmp_path, check=True, stdin=subprocess.DEVNULL,
                       timeout=20, **verborgen_kwargs())
    haupt = (tmp_path / "Bau_System/notiz.md").as_posix()
    faelle = [(WAECHTER[0], "Bash", "rm alt.txt", None, 0),
              (WAECHTER[1], "Edit", "neu", None, 2),
              (WAECHTER[2], "Bash", "git stash", None, 2),
              *((name, "Bash", "ls", "hinweis", 0) for name in WAECHTER)]
    for name, tool, command, fehler, code in faelle:
        mit, ohne = (_lauf(tmp_path, name, command, tool=tool, fehler=fehler,
                           file_path=haupt, zeitprog=prog) for prog in (None, fehlt))
        assert (ohne.returncode, ohne.stdout, ohne.stderr) == (mit.returncode, mit.stdout, mit.stderr)
        assert ohne.returncode == code and len(ohne.stdout.splitlines()) == 1, (name, ohne.stdout)
        specific = json.loads(ohne.stdout)["hookSpecificOutput"]
        if fehler == "hinweis":
            assert specific["additionalContext"] == "Hinweis"
        else:
            assert specific["permissionDecision"] == "deny", name
    for name in WAECHTER:
        command = "git stash" if name == "stash_block" else "rm alt.txt"
        _ausfall(_lauf(tmp_path, name, command, fehler="absturz", zeitprog=fehlt), name, True)
        _ausfall(_lauf(tmp_path, name, "ls", fehler="absturz", zeitprog=fehlt), name, False)


def test_haenger_steht_im_protokoll(tmp_path):
    _haenger(tmp_path, "einordnung_waechter", "ls")
    zeilen = (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(z)["grund"] for z in zeilen] == ["python-exit-137"]


def test_haengendes_git_haelt_das_urteil_nicht_auf(tmp_path):
    name = "einordnung_waechter"
    _ausfall(_haenger(tmp_path, name, "rm -rf build/alt docs/alt.md", git_haengt=True), name, True)
    # Die Mitschrift nimmt ohne Antwort von git den Ersatzort aus CLAUDE_PROJECT_DIR.
    zeilen = (tmp_path / "einordnung_waechter_protokoll.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(z)["grund"] for z in zeilen] == ["python-exit-137"]
