"""Beispiel-Tests #2171 (SYS-WORKER-01-ADAPTER): Schalter `--ohne-werkzeuge`.

Je Beispiel 1-9 des Bauplans (Abschnitt „Beispiele zur Abnahme“) mindestens ein
Test `test_beispiel_<n>_...`. Schwarzkastig ueber den Befehl
`python scripts/cli_adapter.py run ...` (Subprozess) mit der Test-Naht
`KS_FAKE_CLI` und der Attrappe `tests/fake_claude_stream.py`. Kein echter
Modell-Lauf; das Modell ist ein beliebiger Attrappen-Wert.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Adapter wird schwarzkastig als Subprozess mit "
    "Attrappe getestet, weil die Beispiele das Verhalten ueber "
    "Prozessgrenzen pruefen (Start, stdin-Strom, Beenden des Kindprozesses).",
    zustaendig="ticket-2171 / SYS-WORKER-01")

_REPO = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO / "scripts"
_ADAPTER = _SCRIPTS / "cli_adapter.py"
_FAKE = Path(__file__).resolve().parent / "fake_claude_stream.py"
_MODELL = "attrappe-modell"
_ECHTE_FRAGE = "ECHTE-FRAGE-4711"

if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


# --------------------------------------------------------------------------- #
# Helfer
# --------------------------------------------------------------------------- #
def _adapter(extra_args, tmp_path, modus="leer", cli="claude", mit_fake=True,
             modell=_MODELL, env_zusatz=None):
    """Ruft `cli_adapter.py run` im Subprozess; gibt (proc, protokoll, hülle)."""
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(_ECHTE_FRAGE, encoding="utf-8")
    protokoll = tmp_path / "protokoll.jsonl"
    env = dict(os.environ)
    if mit_fake:
        env["KS_FAKE_CLI"] = str(_FAKE)
        env["KS_FAKE_CLI_ARGS"] = "--modus %s --protokoll %s" % (
            modus, str(protokoll).replace("\\", "/"))
    env.update(env_zusatz or {})
    cmd = [sys.executable, str(_ADAPTER), "run", "--cli", cli,
           "--model", modell, "--prompt-file", str(prompt),
           "--lauf-rolle", "worker"] + list(extra_args)
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env,
                          cwd=str(_REPO), timeout=120, encoding="utf-8",
                          errors="replace")
    alle = _protokoll_alle(tmp_path)
    eintraege = _nachrichten(alle)
    return proc, eintraege, _huelle(proc.stdout)


def _nachrichten(alle):
    """Nachrichten aus der Eingangsspur der Attrappe (jede stdin-Zeile wird
    dort sofort geschrieben): JSON-Nutzer-Nachrichten je eine, Klartext-Zeilen
    zu EINEM Roh-Eintrag zusammengefasst."""
    ergebnis, roh = [], []
    for e in alle:
        if e["art"] != "eingang":
            continue
        try:
            msg = json.loads(e["inhalt"])
        except ValueError:
            msg = None
        if isinstance(msg, dict) and msg.get("type") == "user":
            inhalt = (msg.get("message") or {}).get("content", "")
            if isinstance(inhalt, list):
                inhalt = "".join(str(b.get("text", "")) for b in inhalt
                                 if isinstance(b, dict))
            ergebnis.append({"art": "json", "pid": e["pid"], "t": e["t"],
                             "seq": e["seq"],
                             "inhalt": str(inhalt)})
        else:
            roh.append(e)
    if roh:
        ergebnis.append({"art": "roh", "pid": roh[0]["pid"], "t": roh[0]["t"],
                         "inhalt": "\n".join(r["inhalt"] for r in roh)})
    return ergebnis


def _protokoll_alle(tmp_path):
    """Alle Protokoll-Zeilen der Attrappe (start, json, roh, init, result)."""
    protokoll = tmp_path / "protokoll.jsonl"
    alle = []
    if protokoll.exists():
        for z in protokoll.read_text(encoding="utf-8").splitlines():
            if z.strip():
                alle.append(json.loads(z))
    return alle


def _starts(tmp_path):
    return [e for e in _protokoll_alle(tmp_path) if e["art"] == "start"]


def _huelle(stdout):
    for zeile in reversed((stdout or "").splitlines()):
        zeile = zeile.strip()
        if zeile.startswith("{"):
            try:
                return json.loads(zeile)
            except ValueError:
                continue
    return None


def _lebt(pid):
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


# Gnadenfrist der Tot-Pruefung: 15 s. Der Adapter ist schon zurueckgekehrt;
# nach `_kill_tree` ist der Prozess normal in Millisekunden weg. Gemessen
# schlug 5 s unter hoher Last dreimal fehl (Lastschwankung unter Windows beim
# Aufraeumen); 15 s faengt das ab. Der Fehlerfall "Prozess lebt weiter" bleibt
# erkannt, weil die Attrappe sich erst nach 300 s selbst beendet - ein "tot"
# kommt also nie von ihrer Selbstabschaltung.
_GNADE_S = 15.0


def _warte_bis_tot(pid, sekunden=_GNADE_S):
    import time
    ende = time.time() + sekunden
    while time.time() < ende:
        if not _lebt(pid):
            return True
        time.sleep(0.2)
    return not _lebt(pid)


def _text_und_fehler(proc, huelle):
    teile = [proc.stdout or "", proc.stderr or ""]
    if huelle:
        teile.append(json.dumps(huelle, ensure_ascii=False))
    return "\n".join(teile)


# --------------------------------------------------------------------------- #
# Beispiel 1 - Hilfe nennt den Schalter
# --------------------------------------------------------------------------- #
def test_beispiel_1_hilfe_nennt_schalter_und_keine_geparkten():
    proc = subprocess.run([sys.executable, str(_ADAPTER), "run", "--help"],
                          capture_output=True, text=True, cwd=str(_REPO),
                          timeout=60, encoding="utf-8", errors="replace")
    assert proc.returncode == 0
    assert "--ohne-werkzeuge" in proc.stdout
    # #2395: die zwei Profile stehen jetzt in der Hilfe.
    assert "--nur-web" in proc.stdout
    assert "--nur-notion-lesen" in proc.stdout


# --------------------------------------------------------------------------- #
# Beispiel 2 - ohne Schalter nichts anders
# --------------------------------------------------------------------------- #
def test_beispiel_2_claude_argv_ohne_schalter_zeichengleich():
    import cli_adapter as ca
    erwartet = ["fake-claude", "-p", "--model", "m", "--output-format",
                "stream-json", "--verbose", "--strict-mcp-config",
                "--mcp-config", str(ca._REPO_ROOT / ".mcp.json")]
    assert ca._claude_argv("fake-claude", "m") == erwartet


def test_beispiel_2_pi_argv_ohne_schalter_zeichengleich():
    import cli_adapter as ca
    argv = ca._pi_argv("fake-pi", "prov/m", None)
    wurzel = ca._REPO_ROOT
    # Das temporaere Rollen-Blatt (vor `--tools`) ist je Lauf neu; alles
    # andere steht fest.
    assert argv[:-3] == [
        "fake-pi", "--print", "--mode", "json", "--no-session",
        "--no-context-files", "--no-extensions", "--no-mcp",
        "--provider", "prov", "--model", "prov/m",
        "--extension", str(wurzel / ".pi" / "extensions" / "ks_gate.js"),
        "--append-system-prompt", str(wurzel / "AGENTS.md"),
        "--append-system-prompt"]
    assert argv[-2:] == ["--tools", "read,grep,find,ls"]


def test_beispiel_2_lauf_ohne_schalter_sendet_klartext_wie_bisher(tmp_path):
    """Ohne Schalter kein Probe-Ablauf: ein einziger Klartext-Prompt."""
    proc, eintraege, huelle = _adapter([], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert len(eintraege) == 1
    assert eintraege[0]["art"] == "roh"
    assert _ECHTE_FRAGE in eintraege[0]["inhalt"]
    assert "Antworte nur mit OK" not in eintraege[0]["inhalt"]


# --------------------------------------------------------------------------- #
# Beispiel 3 - claude ohne Werkzeuge, Werkzeugliste leer
# --------------------------------------------------------------------------- #
def test_beispiel_3_probe_zuerst_dann_echte_nachricht_antwort_nur_echte(tmp_path):
    proc, eintraege, huelle = _adapter(["--ohne-werkzeuge"], tmp_path, "leer")
    assert proc.returncode == 0, "Exit %s, stderr: %s" % (
        proc.returncode, (proc.stderr or "")[-400:])
    assert len(eintraege) == 2, eintraege
    probe, echt = eintraege
    assert "Antworte nur mit OK" in probe["inhalt"]
    assert _ECHTE_FRAGE not in probe["inhalt"], "Probe darf keine Daten tragen"
    assert _ECHTE_FRAGE in echt["inhalt"]
    assert probe["pid"] == echt["pid"], "beide Nachrichten in derselben Sitzung"
    # Reihenfolge: Die Attrappe schreibt das init erst nach INIT_WARTE_S (1,0 s,
    # siehe fake_claude_stream.py). Ein Adapter, der Probe und echte Nachricht
    # sofort hintereinander sendet, liefert die echte VOR dem init ab.
    alle = _protokoll_alle(tmp_path)
    init = [e for e in alle if e["art"] == "init"]
    result = [e for e in alle if e["art"] == "result"]
    assert init and result, alle
    assert echt["seq"] > init[0]["seq"], "echte Nachricht kam vor der Liste"
    assert echt["seq"] > result[0]["seq"], "echte Nachricht kam vor dem 1. result"
    assert huelle is not None
    assert huelle["raw_output"].strip() == "ECHTE-ANTWORT-ABC", (
        huelle["raw_output"])
    assert "PROBE-ANTWORT-XYZ" not in (proc.stdout or "")


# --------------------------------------------------------------------------- #
# Beispiel 4 - eine Werkzeug-Meldung in der Probe stoppt alles
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("modus", ["werkzeug", "dienst"])
def test_beispiel_4_werkzeug_oder_dienst_in_probe_bricht_ab(tmp_path, modus):
    proc, eintraege, huelle = _adapter(["--ohne-werkzeuge"], tmp_path, modus)
    assert proc.returncode == 1, "Exit %s, stderr: %s" % (
        proc.returncode, (proc.stderr or "")[-400:])
    assert "werkzeuge_abweichung:" in _text_und_fehler(proc, huelle)
    assert len(eintraege) == 1, "nur die Probe darf angekommen sein"
    assert _ECHTE_FRAGE not in eintraege[0]["inhalt"]
    assert _warte_bis_tot(eintraege[0]["pid"]), "Prozess wurde nicht beendet"


# --------------------------------------------------------------------------- #
# Beispiel 5 - keine Liste, kein Lauf
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("modus", ["keine_liste", "keine_liste_result",
                                   "init_ohne_felder"])
def test_beispiel_5_keine_liste_ist_abweichung(tmp_path, modus):
    proc, eintraege, huelle = _adapter(["--ohne-werkzeuge"], tmp_path, modus)
    assert proc.returncode == 1, "Exit %s, stderr: %s" % (
        proc.returncode, (proc.stderr or "")[-400:])
    assert "werkzeuge_abweichung:" in _text_und_fehler(proc, huelle)
    for e in eintraege:
        assert _ECHTE_FRAGE not in e["inhalt"], "echte Nachricht darf nie ankommen"
    assert len(eintraege) <= 1
    if eintraege:
        assert _warte_bis_tot(eintraege[0]["pid"])


# --------------------------------------------------------------------------- #
# Beispiel 6 - opencode und agy lehnen laut ab
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("cli", ["opencode", "agy"])
def test_beispiel_6_opencode_agy_lehnen_ab(tmp_path, cli):
    proc, eintraege, huelle = _adapter(["--ohne-werkzeuge"], tmp_path,
                                       cli=cli)
    assert proc.returncode == 2, (proc.returncode, (proc.stderr or "")[-400:])
    assert "werkzeuge_ablehnung:" in (proc.stderr or "")
    zeilen = [z for z in proc.stderr.splitlines() if "werkzeuge_ablehnung:" in z]
    assert any(cli in z for z in zeilen), (
        "Ablehnungszeile nennt das abgelehnte Programm nicht: %r" % zeilen)
    # Grund: hinter der Marke steht ausser dem Programmnamen ein Begruendungs-
    # text von mindestens einem weiteren Wort (Wortlaut frei).
    grund = zeilen[0].split("werkzeuge_ablehnung:", 1)[1]
    woerter = re.findall(r"\w+", re.sub(re.escape(cli), "", grund,
                                         count=1, flags=re.IGNORECASE))
    assert len(woerter) >= 1, "Ablehnung nur mit Marke und Name: %r" % zeilen[0]
    assert _starts(tmp_path) == [], "Programm wurde gestartet"
    assert eintraege == [], "kein Programm darf gestartet worden sein"
    assert (proc.stdout or "").strip() == ""


@pytest.mark.parametrize("cli", ["opencode", "agy", "pi"])
def test_ablehnung_nennt_grund_und_ausweg(tmp_path, cli):
    proc, eintraege, huelle = _adapter(["--ohne-werkzeuge"], tmp_path, cli=cli)
    assert proc.returncode == 2, proc.stderr
    assert ("werkzeuge_ablehnung: %s: kein Nachweis der wirksamen Werkzeugliste für %s"
            % (cli, cli)) in proc.stderr
    assert "im Adapter ist für %s kein Nachweis implementiert" % cli in proc.stderr
    assert "PROFILE nur claude" in proc.stderr
    assert "--cli claude" in proc.stderr
    assert "nichts gesendet" in proc.stderr
    if cli == "agy":
        assert "permission:" not in proc.stderr
        assert "--rolle" not in proc.stderr
    else:
        assert "Rollendatei mit `permission:`" in proc.stderr
    assert _starts(tmp_path) == []
    assert eintraege == []
    assert proc.stdout.strip() == ""


# --------------------------------------------------------------------------- #
# Beispiel 7 - pi nur mit Nachweis (E0: kein Nachweis -> Ablehnung)
# --------------------------------------------------------------------------- #
def test_beispiel_7_pi_ohne_nachweis_lehnt_ab(tmp_path):
    proc, eintraege, huelle = _adapter(["--ohne-werkzeuge"], tmp_path,
                                       cli="pi")
    assert proc.returncode == 2, (proc.returncode, (proc.stderr or "")[-400:])
    assert "werkzeuge_ablehnung:" in (proc.stderr or "")
    assert "kein Nachweis der wirksamen Werkzeugliste für pi" in proc.stderr
    assert _starts(tmp_path) == [], "Programm wurde gestartet"
    assert eintraege == []


# --------------------------------------------------------------------------- #
# Beispiel 8 - kein anderer Werkzeug-Schalter daneben
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("zusatz", [
    ["--claude-werkzeuge", "Read"],
    ["--claude-freigabe", "Bash(echo *)"],
    ["--erlaube-datei-schreiben"],
    ["--rolle", "irgendeine-rolle"],
])
def test_beispiel_8_kombination_mit_anderem_schalter_exit_2(tmp_path, zusatz):
    proc, eintraege, huelle = _adapter(["--ohne-werkzeuge"] + zusatz, tmp_path)
    assert proc.returncode == 2, (proc.returncode, (proc.stderr or "")[-400:])
    assert "werkzeuge_ablehnung:" in (proc.stderr or "")
    assert _starts(tmp_path) == [], "Programm wurde gestartet"
    assert eintraege == [], "nichts darf gesendet worden sein"


# --------------------------------------------------------------------------- #
# Beispiel 9 - kein Modellname im Adapter
# --------------------------------------------------------------------------- #
_MODELLNAMEN = re.compile(
    r"claude-(?:\d|opus|sonnet|haiku|instant)|gpt-|gemini|deepseek|\bglm\b|glm-"
    r"|qwen|\bhaiku\b|\bsonnet\b|\bopus\b"
    r"|grok|kimi|mistral|llama|gemma|minimax|\bo[1-9]\b", re.IGNORECASE)


def _modellname_treffer(text):
    """Zeilen des Textes, die einen Modellnamen tragen."""
    return [z for z in text.splitlines()
            if _MODELLNAMEN.search(z)]


# Heute legitime Treffer der Token-Suche: exakter Token-Text -> Begruendung.
# Gemessen per Lauf ueber scripts/cli_adapter.py (Stand der Welle #2171).
_AUSNAHMEN_BEISPIEL_9 = {
    '".gemini"': "Ordnername der agy-Einstellungen (Dateipfad), kein Modell",
    '"%s fehlt \u2014 `permissions.allow` in '
    '`~/.gemini/antigravity-cli/settings.json` "':
        "Fehlertext mit Pfad der agy-Einstellungen, kein Modell",
}


def _code_token(quelltext_bytes):
    """Liste der STRING- und NAME-Token ohne
    Kommentare und ohne Docstring-artige Strings (alleinstehende Ausdrucks-
    Anweisung)."""
    import io
    import tokenize
    sig = [t for t in tokenize.tokenize(io.BytesIO(quelltext_bytes).readline)
           if t.type not in (tokenize.COMMENT, tokenize.NL, tokenize.ENCODING)]
    ende = (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
    zeilen, aktuell = [], []
    for t in sig:
        if t.type in ende:
            if t.type == tokenize.NEWLINE and aktuell:
                zeilen.append(aktuell)
            if t.type == tokenize.NEWLINE:
                aktuell = []
            continue
        aktuell.append(t)
    if aktuell:
        zeilen.append(aktuell)
    aus = []
    for zeile in zeilen:
        if len(zeile) == 1 and zeile[0].type == tokenize.STRING:
            continue  # Docstring-artig
        for t in zeile:
            if t.type in (tokenize.STRING, tokenize.NAME):
                aus.append(t.string)
    return aus


def _treffer_beispiel_9(quelltext_bytes, mcp_text):
    token = _code_token(quelltext_bytes)
    treffer = [t for t in token
               if _MODELLNAMEN.search(t)
               and t not in _AUSNAHMEN_BEISPIEL_9]
    treffer += _modellname_treffer(mcp_text)
    return token, treffer


def test_beispiel_9_kein_modellname_im_adapter_code():
    quelle = (_SCRIPTS / "cli_adapter.py").read_bytes()
    mcp = (_SCRIPTS / "mcp_leer.json").read_text(encoding="utf-8")
    assert mcp.strip(), "mcp_leer.json leer"
    token, treffer = _treffer_beispiel_9(quelle, mcp)
    # Beleg, dass nicht leer geprueft wird: der neue Schalter steckt in den Token.
    assert any("ohne-werkzeuge" in t for t in token), "Literal ohne-werkzeuge nicht in den Code-Token"
    assert treffer == [], "Modellname im Adapter-Code: %r" % treffer[:5]


# Verhaltenspruefung ohne Namensliste: das Modell kommt allein vom Aufrufer.
# Ein Shim `claude` auf dem PATH ruft die Attrappe; sie protokolliert die ECHTE
# Start-argv des Adapters (die Test-Naht KS_FAKE_CLI reicht sie nicht durch).
def _shim_dir(tmp_path):
    # Der Protokoll-Pfad steht fest im Shim: der Adapter reicht dem Kind nur eine
    # bereinigte Umgebung (clean_child_env), eine eigene Variable kaeme nicht an.
    protokoll = str(tmp_path / "protokoll.jsonl").replace("\\", "/")
    ordner = tmp_path / "shim"
    ordner.mkdir()
    fake = str(_FAKE)
    py = sys.executable
    # Die Attrappen-Argumente (--modus/--protokoll) setzt der Shim vor die
    # echte argv des Adapters.
    if os.name == "nt":
        (ordner / "claude.cmd").write_text(
            '@"%s" "%s" --modus leer --protokoll "%s" %%*\r\n'
            % (py, fake, protokoll), encoding="utf-8")
    else:
        sh = ordner / "claude"
        sh.write_text('#!/bin/sh\nexec "%s" "%s" --modus leer --protokoll '
                      '"%s" "$@"\n' % (py, fake, protokoll),
                      encoding="utf-8")
        sh.chmod(0o755)
    return ordner


@pytest.mark.parametrize("wert", ["aufrufer-modell-alpha-7",
                                  "aufrufer-modell-beta-3"])
def test_beispiel_9_modell_kommt_allein_vom_aufrufer(tmp_path, wert):
    shim = _shim_dir(tmp_path)
    proc, eintraege, huelle = _adapter(
        # Absichtlich erfundene Namen am echten argv-Weg zum lokalen Shim:
        # Mess-Rolle und Pflicht-Grund, keine Abschwaechung der Namens-Zusage.
        ["--ohne-werkzeuge", "--lauf-rolle", "messung", "--freigabe-ausnahme",
         "Offline-Shim: unveraenderte Modellweitergabe pruefen"], tmp_path, mit_fake=False, modell=wert,
        env_zusatz={"PATH": str(shim) + os.pathsep + os.environ.get("PATH", "")})
    assert proc.returncode == 0, (proc.returncode, (proc.stderr or "")[-400:])
    starts = _starts(tmp_path)
    assert len(starts) == 1, starts
    argv = starts[0]["argv"]
    assert "--tools" in argv, "keine echte Adapter-argv gesehen: %r" % argv
    assert argv.count("--model") == 1, argv
    assert argv[argv.index("--model") + 1] == wert
    for verboten in ("--fallback-model", "-m"):
        assert verboten not in argv, argv
