# -*- coding: utf-8 -*-
"""SYS-OPENHANDS-01 E7.12d - Antigravity-Haken: hooks.json, drei Adapter, vier Erweiterungen.

Kein echter Versand, kein Netz, kein echtes Home: `KS_ORCA_BIN`/`KS_GH_BIN` zeigen auf kleine
Python-Attrappen, Merker und Transkripte liegen in `tmp_path`.
Nicht belegt wird hier, dass Antigravity selbst die Datei laedt (Vor-Messung M29).
"""
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
HOOKS = REPO / "scripts" / "hooks"
HOOKS_JSON = REPO / ".agents" / "hooks.json"
for _ordner in (str(REPO / "scripts"), str(HOOKS)):
    if _ordner not in sys.path:
        sys.path.insert(0, _ordner)

import agy_gate_adapter  # noqa: E402
import agy_lifecycle_adapter  # noqa: E402
import agy_stop_adapter  # noqa: E402
import kontext_fuellstand  # noqa: E402
import orca_ticket  # noqa: E402
import wieder_melder  # noqa: E402
from _ort_hilfe import PROBE_DACH, PROBE_HAUPT  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from test_orca_ticket import FakeAuf, orca_calls  # noqa: E402
from test_orca_ticket import ot as start_ot  # noqa: E402  (Modulobjekt, zu dem FakeAuf passt)
from test_opencode_e712b_bericht import _leerer_ks_bau  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "startet die Hook-Skripte als Kindprozesse (Adapter und die echten Kerne nachzug und "
        "Selbstanklage) - die Prozessgrenze mit stdin/stdout ist der Antigravity-Vertrag"
    ),
    zustaendig="SYS-OPENHANDS-01 E7.12d #2984",
)

HAUPT = PROBE_HAUPT
TICKET = PROBE_DACH + "/2984"
# Fester Schluessel-Ort (Wurzel-Vertrag 7.3, K4): die Eingabe nennt ihn bewusst woertlich; aus
# deny_policy.json abgeleitet, bliebe der Test gruen, wenn der Eintrag sich dort verschoebe.
SCHLUESSEL_ORT = "G:/config.txt"
BELEG = "https://github.com/Hans-Henschel/kalter-stern/pull/1"
FERTIG = "FERTIG: gebaut\nErgebnis: alles gruen\nBefunde: keine\nBelege: " + BELEG + "\nAnhang: " + "x" * 500
NEUE_SCHREIB_WERKZEUGE = ("write_to_file", "replace_file_content", "multi_replace_file_content", "sed_file")


@pytest.fixture(autouse=True)
def _ohne_still_marke(monkeypatch):
    """Laeuft die Suite selbst in einem Fremd-CLI-Kindlauf, schwiegen sonst die In-Prozess-Adapter."""
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    monkeypatch.delenv("KS_AGY_PRUEFER", raising=False)


def _lauf(skript, argv, eingabe, cwd, env_extra=None):
    """Hook wie Antigravity: Prozess-cwd beliebig, Nutzlast auf stdin. Rueckgabe (JSON, stderr)."""
    env = dict(os.environ)
    for name in ("KS_SELBSTLAUF_STILL", "KS_HELFER_ERINNERUNG_AUS"):
        env.pop(name, None)
    env.update(env_extra or {})
    roh = eingabe if isinstance(eingabe, bytes) else json.dumps(eingabe).encode("utf-8")
    p = subprocess.run([sys.executable, str(skript), *argv], input=roh, capture_output=True,
                       cwd=str(cwd), env=env, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert p.stdout.isascii()
    return json.loads(p.stdout), p.stderr.decode("utf-8", errors="replace")


def _stdin(monkeypatch, daten):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(
        io.BytesIO(json.dumps(daten).encode("utf-8")), encoding="utf-8"))


# --- 1. hooks.json ------------------------------------------------------------------------------------------

def test_hooks_json_struktur_und_pfade():
    daten = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
    assert list(daten) == ["ks-steuer-sitzung"], "Top-Level sind benannte Gruppen, kein 'hooks'"
    gruppe = daten["ks-steuer-sitzung"]
    assert sorted(gruppe) == ["PreInvocation", "PreToolUse", "SessionStart", "Stop"]
    eintraege = [h for name in ("SessionStart", "PreInvocation", "Stop") for h in gruppe[name]]
    matcher = [g["matcher"] for g in gruppe["PreToolUse"]]
    assert matcher == [
        "run_command|write_file|edit_file|read_file|write_to_file|replace_file_content|"
        "multi_replace_file_content|sed_file|view_file|notebook_edit", "invoke_subagent"]
    assert sorted(matcher[0].split("|")) == sorted(
        [agy_gate_adapter.SHELL_WERKZEUG, *agy_gate_adapter.EDIT_WERKZEUGE,
         *agy_gate_adapter.LESE_WERKZEUGE]), "Matcher und Adapter fuehren dieselben Werkzeuge"
    eintraege += [h for g in gruppe["PreToolUse"] for h in g["hooks"]]
    # #6530: die Waechter-Zeitgrenze prueft nur test_6530_* (Untergrenze statt Festwert, Z5: nicht doppelt).
    assert [h["timeout"] for h in eintraege if "agy_gate_adapter.py" not in h["command"]] == [15, 20, 30, 600]
    assert agy_lifecycle_adapter.NACHZUG_SEKUNDEN == 16
    for h in eintraege:
        assert h["type"] == "command"
        teile = h["command"].split()
        assert teile[0] == "python" and teile[1].startswith("../scripts/hooks/")
        assert (HOOKS_JSON.parent / teile[1]).is_file(), teile[1]


def test_6530_zeitgrenze_ueber_laengstem_haenger():
    """#6530: die Zeitgrenze des Waechters liegt ueber dem laengsten gemessenen Rechner-Haenger (28,0 s)."""
    gruppe = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))["ks-steuer-sitzung"]
    waechter = [h for g in gruppe["PreToolUse"] for h in g["hooks"]
                if "agy_gate_adapter.py" in h["command"]]
    assert len(waechter) == 1
    assert waechter[0]["timeout"] > 28


# --- 2. Gate-Adapter ----------------------------------------------------------------------------------------

def _gate(name, args, cwd=TICKET):
    return agy_gate_adapter.pruefe({"toolCall": {"name": name, "args": args}, "cwd": cwd})


@pytest.mark.parametrize("befehl", ["git stash", "git stash push", "git stash pop"])
def test_gate_blockt_stash(befehl):
    assert "git stash" in _gate("run_command", {"CommandLine": befehl})
    assert _gate("run_command", {"command": befehl}), "Kleinschreibung als zweite Form"


@pytest.mark.parametrize("befehl", ["git stash list", "git status"])
def test_gate_erlaubt_lesende_befehle(befehl):
    assert _gate("run_command", {"CommandLine": befehl}) is None


def test_gate_blockt_shell_schreiben_im_hauptordner():
    assert "Hauptordner" in _gate("run_command", {"CommandLine": "echo x > %s/AGENTS.md" % HAUPT})


@pytest.mark.parametrize("werkzeug", ["write_file", "edit_file"])
def test_gate_datei_kanal(werkzeug):
    assert "Hauptordner" in _gate(werkzeug, {"Path": HAUPT + "/AGENTS.md", "Content": "x"})
    assert _gate(werkzeug, {"Path": TICKET + "/neu.txt", "Content": "x"}) is None
    assert _gate(werkzeug, {"path": "neu.txt"}) is None
    assert "Hauptordner" in _gate(werkzeug, {"Path": "AGENTS.md"}, cwd=HAUPT), "relativ gegen cwd"


@pytest.mark.parametrize("werkzeug", ["write_file", "edit_file", "read_file", "view_file",
                                      *NEUE_SCHREIB_WERKZEUGE, "notebook_edit"])
@pytest.mark.parametrize("args", [{}, {"Path": ""}, {"Path": 7}, {"TargetFile": " "}, {"AbsolutePath": None},
                                  {"NotebookPath": ""}])
def test_gate_ohne_pfad_blockt(werkzeug, args):
    assert "fail-closed" in _gate(werkzeug, args)


@pytest.mark.parametrize("werkzeug", NEUE_SCHREIB_WERKZEUGE)
@pytest.mark.parametrize("feld", ["TargetFile", "targetFile", "AbsolutePath", "absolutePath"])
def test_gate_zweiter_schreib_werkzeugsatz(werkzeug, feld):
    assert "Hauptordner" in _gate(werkzeug, {feld: HAUPT + "/AGENTS.md"})
    assert _gate(werkzeug, {feld: TICKET + "/neu.txt"}) is None


@pytest.mark.parametrize("feld", ["NotebookPath", "notebook_path", "FilePath", "file_path", "Path"])
def test_gate_notebook_edit(feld):
    assert "Hauptordner" in _gate("notebook_edit", {feld: HAUPT + "/x.ipynb"})
    assert _gate("notebook_edit", {feld: TICKET + "/x.ipynb"}) is None


def test_gate_notebook_edit_harmloses_pfadfeld_verdeckt_kein_gesperrtes():
    assert "Hauptordner" in _gate("notebook_edit", {"Path": TICKET + "/a.ipynb",
                                                    "NotebookPath": HAUPT + "/x.ipynb"})


@pytest.mark.parametrize("feld", ["AbsolutePath", "absolutePath", "TargetFile", "targetFile"])
def test_gate_view_file(feld):
    assert "Geheimnisschutz" in _gate("view_file", {feld: SCHLUESSEL_ORT})
    assert _gate("view_file", {feld: TICKET + "/AGENTS.md"}) is None


def test_gate_harmloses_pfadfeld_verdeckt_kein_gesperrtes():
    harmlos = TICKET + "/a.txt"
    assert "Hauptordner" in _gate("write_to_file", {"Path": harmlos, "TargetFile": HAUPT + "/AGENTS.md"})
    assert "Geheimnisschutz" in _gate("view_file", {"Path": harmlos, "AbsolutePath": SCHLUESSEL_ORT})


@pytest.mark.parametrize("pfad", [SCHLUESSEL_ORT, "~/.pi/agent/auth.json", ".env", "x/server.key"])  # benutzerpfad-ok: synthetischer Sperrpfad ohne Dateizugriff
def test_gate_blockt_schluessel_lesen(pfad):
    assert "Geheimnisschutz" in _gate("read_file", {"Path": pfad})


@pytest.mark.xfail(strict=True, reason="Luecke im Kern: deny_policy.json fuehrt SSH-Schluessel nicht "
                                       "(AGENTS.md: 'sperrt davon nur einen Teil'); Brief E7.12d Test 2 "
                                       "erwartet deny - SSH bewusst nicht gesperrt, Entscheid 2027-01-01")
def test_gate_blockt_ssh_schluessel():
    assert _gate("read_file", {"Path": "~/.ssh/id_rsa"})  # benutzerpfad-ok: synthetischer Sperrpfad ohne Dateizugriff


# W12-D3 (#6038): feste Anmelde-Orte, woertlich im Test (nicht aus deny_policy.json gelesen);
# `*` der Policy steht hier als Beispielname.
ANMELDE_ORTE = [
    "~/.codex/auth.json",  # benutzerpfad-ok: synthetischer Sperrpfad ohne Dateizugriff
    "~/.claude/.credentials.json",  # benutzerpfad-ok: synthetischer Sperrpfad ohne Dateizugriff
    "~/AppData/Roaming/orca/claude-profiles/beispiel/home/.credentials.json",  # benutzerpfad-ok: synthetischer Sperrpfad ohne Dateizugriff
    "~/AppData/Roaming/GitHub CLI/hosts.yml",  # benutzerpfad-ok: synthetischer Sperrpfad ohne Dateizugriff
]


@pytest.mark.parametrize("ort", ANMELDE_ORTE)
def test_gate_blockt_anmelde_orte(ort):
    grund = _gate("read_file", {"Path": ort})
    assert grund and "Geheimnisschutz" in grund, "Anmelde-Ort %s ist lesbar (Urteil: %r)" % (ort, grund)
    # aufgeloester Benutzerordner und Backslash-Schreibweise sind dasselbe Ziel (E2b).
    heim = os.path.expanduser("~").replace("\\", "/")  # benutzerpfad-ok: nur Vergleichswert, kein Dateizugriff
    for form in (heim + ort[1:], (heim + ort[1:]).replace("/", chr(92))):  # benutzerpfad-ok: synthetischer Sperrpfad ohne Dateizugriff
        urteil = _gate("read_file", {"Path": form})
        assert urteil and "Geheimnisschutz" in urteil, "Anmelde-Ort %s ist lesbar (Urteil: %r)" % (form, urteil)


@pytest.mark.parametrize("pfad", [
    "~/.codex/config.toml",  # benutzerpfad-ok: synthetischer Nachbarpfad ohne Dateizugriff
    "~/.claude/settings.json",  # benutzerpfad-ok: synthetischer Nachbarpfad ohne Dateizugriff
    "~/AppData/Roaming/GitHub CLI/config.yml",  # benutzerpfad-ok: synthetischer Nachbarpfad ohne Dateizugriff
    "~/.local/share/opencode/opencode.db",  # benutzerpfad-ok: synthetischer Nachbarpfad ohne Dateizugriff
    "~/.ssh/config",  # benutzerpfad-ok: synthetischer Nachbarpfad ohne Dateizugriff
])
def test_gate_laesst_nachbarn_der_anmelde_orte_frei(pfad):
    assert _gate("read_file", {"Path": pfad}) is None


def test_gate_erlaubt_projektdatei_und_unbekanntes_werkzeug():
    assert _gate("read_file", {"Path": TICKET + "/AGENTS.md"}) is None
    assert _gate("grep_search", {}) is None


@pytest.mark.parametrize("kern", ["mainfolder", "secret"])
def test_gate_kern_ausfall_im_datei_und_lese_kanal_blockt(monkeypatch, kern):
    import checks
    monkeypatch.delattr(checks, kern, raising=False)
    monkeypatch.setitem(sys.modules, "checks." + kern, None)
    werkzeug = "write_file" if kern == "mainfolder" else "read_file"
    assert "fail-closed" in _gate(werkzeug, {"Path": TICKET + "/a.txt"})


@pytest.mark.parametrize("eingabe,urteil", [
    ({"toolCall": {"name": "run_command", "args": {"CommandLine": "git stash"}}}, "deny"),
    ({"toolCall": {"name": "run_command", "args": {"CommandLine": "git status"}}}, "allow"),
    ({}, "deny"),
    (b"{kaputt", "deny"),
], ids=["deny", "allow", "ohne-toolCall", "kaputt"])
def test_gate_prozess_vertrag(tmp_path, eingabe, urteil):
    """Echter Prozess aus fremdem cwd: immer Exit 0, ein ASCII-JSON mit Urteil."""
    aus, _ = _lauf(HOOKS / "agy_gate_adapter.py", [], eingabe, tmp_path)
    assert aus["decision"] == urteil
    assert bool(aus.get("reason")) is (urteil == "deny")


# W12-D1b: V1-Abweichung: echte Prozesse belegen die Host-Uebersetzung und JSON-Ausgabe.
def test_verwerfen_rot_und_gruen(tmp_path):
    from test_codex_hooks_e712a import _verwerfen_git, _verwerfen_repo
    repo = _verwerfen_repo(tmp_path)

    def urteil(command, base, **args):
        return _lauf(HOOKS / "agy_gate_adapter.py", [], {
            "cwd": str(base), "toolCall": {"name": "run_command", "args": {
                "CommandLine": command, **args}}}, tmp_path)[0]

    assert urteil("git reset --hard", repo)["decision"] == "allow"
    (repo / "f").write_text("zwei\n", encoding="utf-8")
    _verwerfen_git(repo, "add", "f")  # echte Vormerkung fuer restore --staged
    obj = urteil("git reset --hard", repo)
    assert obj["decision"] == "deny"
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    shell = "powershell" if sys.platform == "win32" else "bash"
    assert obj["reason"] == verwerfen_grund("git reset --hard", str(repo), shell)
    for command in ("git restore --staged f", "git switch other"):
        assert urteil(command, repo)["decision"] == "allow"
    # Saubere Sitzungs-Basis / schmutziges Cwd und umgekehrt, auch relativ.
    clean_parent = tmp_path / "clean"
    clean_parent.mkdir()
    clean = _verwerfen_repo(clean_parent)
    assert urteil("git reset --hard", clean, Cwd="../../" + repo.name)["decision"] == "deny"
    assert urteil("git reset --hard", repo, Cwd="../clean/" + clean.name)["decision"] == "allow"
    assert urteil("git reset --hard", clean, Cwd=str(repo))["decision"] == "deny"
    # Kleingeschriebenes Host-Feld darf die schmutzige Ziel-Arbeitskopie nicht verlieren.
    assert urteil("git reset --hard", clean, cwd=str(repo))["decision"] == "deny"
    assert urteil("git reset --hard", repo, cwd="../clean/" + clean.name)["decision"] == "allow"
    cd = "Set-Location" if sys.platform == "win32" else "cd"
    assert urteil(f'{cd} "{repo.as_posix()}"; git reset --hard', clean)["decision"] == "deny"
    wt = tmp_path / "wt"
    _verwerfen_git(repo, "worktree", "add", "-qb", "wt", str(wt))
    command = f'git worktree remove -f "{wt.as_posix()}"'
    assert urteil(command, repo)["decision"] == "allow"
    (wt / "f").write_text("ungesichert\n", encoding="utf-8")
    assert urteil(command, repo)["decision"] == "deny"
    assert (repo / "f").read_text(encoding="utf-8") == "zwei\n"
    assert _verwerfen_git(repo, "diff", "--cached", "--name-only").stdout.strip() == b"f"


@pytest.mark.parametrize("fehler", ["laden", "lauf"])
def test_verwerfen_ausfall_laut(tmp_path, fehler):
    import builtins
    from unittest.mock import patch

    original = builtins.__import__

    def kaputt(*a, **kw):
        raise RuntimeError("synthetischer Ausfall")

    def laden(name, *a, **kw):
        if name == "checks.git_verwerfen":
            if fehler == "laden":
                raise ImportError("synthetischer Ausfall")
            from types import SimpleNamespace
            return SimpleNamespace(verwerfen_grund=kaputt)
        return original(name, *a, **kw)

    # Nur die Fehler-Grenze ersetzen; Urteil ueber echtes main() und genau ein JSON.
    from contextlib import redirect_stderr, redirect_stdout
    for command in ("git reset --hard", "git status", "git stash"):
        out, err = io.StringIO(), io.StringIO()
        payload = {"cwd": str(tmp_path), "toolCall": {
            "name": "run_command", "args": {"CommandLine": command}}}
        with patch.object(builtins, "__import__", laden), patch.object(sys, "stdin", io.TextIOWrapper(
                io.BytesIO(json.dumps(payload).encode()))), redirect_stdout(out), redirect_stderr(err):
            assert agy_gate_adapter.main() == 0
        assert json.loads(out.getvalue())["decision"] == ("deny" if command == "git stash" else "allow")
        assert ("Verwerfen-Pruefung ausgefallen" in err.getvalue()) is (command == "git reset --hard")


# --- 3. Lifecycle-Adapter und Wieder-Melder -----------------------------------------------------------------

def _titel():
    zeilen = (REPO / "regeln" / "disziplin_kern_titel.txt").read_text(encoding="utf-8").splitlines()
    return [z for z in zeilen if re.match(r"^\d+\.\s+", z)]


def _spur_skript(tmp_path, name, ausgabe):
    """Attrappe eines Kern-Skripts: haengt argv + stdin an eine Spur und gibt `ausgabe` aus."""
    spur = tmp_path / (name + ".jsonl")
    skript = tmp_path / (name + ".py")
    skript.write_text(
        "import json, sys\n"
        "daten = json.loads(sys.stdin.read())\n"
        "with open(%r, 'a', encoding='utf-8') as fh:\n"
        "    fh.write(json.dumps({'argv': sys.argv[1:], 'daten': daten}) + '\\n')\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        "sys.stdout.write(%r)\n" % (str(spur), ausgabe), encoding="utf-8")

    def rufe():
        if not spur.exists():
            return []
        return [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]

    return skript, rufe


def _ereignis(monkeypatch, capsys, event, daten):
    _stdin(monkeypatch, daten)
    assert agy_lifecycle_adapter.main(["--event", event]) == 0
    return json.loads(capsys.readouterr().out)


def _nachricht(aus):
    return aus["injectSteps"][0]["systemMessage"]["systemMessage"]


def test_session_start_injiziert_wieder_und_zwoelf_titel(tmp_path, monkeypatch, capsys):
    wieder, wieder_rufe = _spur_skript(tmp_path, "wieder", "Wieder: ticket-9 \u00b7 \u00c4nderung\n")
    nachzug, nachzug_rufe = _spur_skript(tmp_path, "nachzug", "")
    monkeypatch.setattr(agy_lifecycle_adapter, "WIEDER_SKRIPT", wieder)
    monkeypatch.setattr(agy_lifecycle_adapter, "NACHZUG_SKRIPT", nachzug)
    text = _nachricht(_ereignis(monkeypatch, capsys, "session-start",
                                {"cwd": str(tmp_path), "conversationId": "k1"}))
    assert text.startswith("Wieder: ticket-9 \u00b7 \u00c4nderung")
    assert len(_titel()) == 6 and all(t in text for t in _titel())
    assert wieder_rufe() == [{"argv": ["--werkzeug", "antigravity"], "daten": {"cwd": str(tmp_path)}}]
    assert nachzug_rufe() == [{"argv": ["--start"], "daten": {
        "cwd": str(tmp_path), "source": "startup", "session_id": "k1"}}]


def test_session_start_prozess_ohne_ticket_liefert_titel(tmp_path):
    aus, _ = _lauf(HOOKS / "agy_lifecycle_adapter.py", ["--event", "session-start"],
                   {"cwd": str(tmp_path), "conversationId": "k1"}, tmp_path,
                   {"KS_NACHZUG_MERK_ORDNER": str(tmp_path / "merk")})
    text = _nachricht(aus)
    assert "Wieder:" not in text and all(t in text for t in _titel())


def test_defekte_titel_datei_ist_sichtbar_und_kein_absturz(tmp_path, monkeypatch, capsys):
    datei = tmp_path / "titel.txt"
    datei.write_text("1. NUR EINER\n", encoding="utf-8")
    monkeypatch.setattr(agy_lifecycle_adapter, "TITEL_DATEI", datei)
    assert agy_lifecycle_adapter.disziplin_block() is None
    assert "Disziplin-Kern uebersprungen" in capsys.readouterr().err


@pytest.mark.parametrize("event", ["session-start", "pre-invocation"])
def test_lifecycle_unter_agent_bleibt_stumm(tmp_path, monkeypatch, capsys, event):
    monkeypatch.setattr(agy_lifecycle_adapter, "_lauf", lambda *a: pytest.fail("darf nicht laufen"))
    daten = {"cwd": str(tmp_path), "parentConversationId": "eltern", "invocationNum": 1}
    assert _ereignis(monkeypatch, capsys, event, daten) == {}


def test_pre_invocation_nur_beim_ersten_aufruf(tmp_path, monkeypatch, capsys):
    ausgabe = json.dumps({"hookSpecificOutput": {"additionalContext": "3 Commits hinter main"}})
    nachzug, rufe = _spur_skript(tmp_path, "nachzug", ausgabe)
    monkeypatch.setattr(agy_lifecycle_adapter, "NACHZUG_SKRIPT", nachzug)
    daten = {"cwd": str(tmp_path), "conversationId": "k1", "invocationNum": 2, "lastUserInput": "hallo"}
    assert _ereignis(monkeypatch, capsys, "pre-invocation", daten) == {}
    assert rufe() == []
    daten["invocationNum"] = 1
    assert _nachricht(_ereignis(monkeypatch, capsys, "pre-invocation", daten)) == "3 Commits hinter main"
    assert rufe() == [{"argv": [], "daten": {"cwd": str(tmp_path), "prompt": "hallo", "session_id": "k1"}}]


@pytest.mark.parametrize("event", ["session-start", "pre-invocation"])
def test_lifecycle_fremd_cli_lauf_bleibt_stumm(tmp_path, monkeypatch, capsys, event):
    monkeypatch.setenv("KS_SELBSTLAUF_STILL", "1")
    monkeypatch.setattr(agy_lifecycle_adapter, "_lauf", lambda *a: pytest.fail("darf nicht laufen"))
    monkeypatch.setattr(agy_lifecycle_adapter, "disziplin_block", lambda: pytest.fail("darf nicht laufen"))
    daten = {"cwd": str(tmp_path), "conversationId": "k1", "invocationNum": 1}
    assert _ereignis(monkeypatch, capsys, event, daten) == {}


@pytest.mark.parametrize("extra,erwartet", [
    ({}, "Wieder: ticket-9\n"),
    ({"parentConversationId": ""}, "Wieder: ticket-9\n"),
    ({"parentConversationId": "eltern"}, ""),
], ids=["ohne", "leer", "unter-agent"])
def test_wieder_melder_antigravity(monkeypatch, capsys, extra, erwartet):
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    monkeypatch.setattr(wieder_melder, "ticket_kennung_aus_cwd", lambda cwd: "ticket-9")
    monkeypatch.setattr(wieder_melder, "hole_text", lambda cwd: "Wieder: ticket-9")
    _stdin(monkeypatch, {"cwd": "/x/9", **extra})
    assert wieder_melder.main(["--werkzeug", "antigravity"]) == 0
    assert capsys.readouterr().out == erwartet


# --- 4. Stop-Adapter gegen die echten Kerne -----------------------------------------------------------------

FAKE_ORCA = (
    "import json, os, sys\n"
    "with open(os.environ['KS_FAKE_ORCA_SPUR'], 'a', encoding='utf-8') as fh:\n"
    "    fh.write(json.dumps(sys.argv[1:]) + '\\n')\n"
)
FAKE_GH = f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n" + '''import json, os
from _spur_datei import zeile_anhaengen
if sys.argv[1:3] == ["repo", "view"]:
    print(json.dumps({"nameWithOwner": "test/repo"}))
    sys.exit(0)
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "number,title,body,comments,labels,state":
    print(json.dumps({"number": int(sys.argv[3]), "title": "", "body": "", "comments": [], "labels": [], "state": "OPEN"}))
    sys.exit(0)
# V-1: fehlende oertliche Planer-Zeile am Issue nachlesen.
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "body":
    print(json.dumps({"body": ""}))
    sys.exit(0)
if sys.argv[1:3] == ["issue", "comment"]:   # #5107 E1: Auto-Stand bei FERTIG; Spur fuer die Tests
    # AB-1: Kommentar kommt ueber die Standard-Eingabe; die Spur haelt ihn wie bisher hinter `--body`.
    spur = sys.argv[1:]
    if spur[-2:] == ["--body-file", "-"]:
        spur[-2:] = ["--body", sys.stdin.buffer.read().decode("utf-8")]
    zeile_anhaengen(os.environ["KS_FAKE_GH_SPUR"], json.dumps(spur, ensure_ascii=False))
    print("https://github.com/test/repo/issues/2984#issuecomment-1")
    sys.exit(0)
if sys.argv[1] == "api" and sys.argv[2].endswith("/parent"):
    print(json.dumps({"message": "No parent issue found", "status": "404"}))
sys.exit(1)
'''


class Stop:
    """Ticket-Ordner mit Starter-Zeile; Orca und gh sind Attrappen, alle Merker liegen im Temp-Ordner."""

    def __init__(self, basis):
        self.ordner = basis / "2984"
        self.ordner.mkdir()
        (self.ordner / "Auftrag.md").write_text(
            "## Rolle\nTicket-Sitzung: x\n\nStarter: orca_session_id:mini-1\n", encoding="utf-8")
        orca, gh = basis / "fake_orca.py", basis / "fake_gh.py"
        orca.write_text(FAKE_ORCA, encoding="utf-8")
        gh.write_text(FAKE_GH, encoding="utf-8")
        self.spur = basis / "orca.jsonl"
        self.env = {
            "KS_ORCA_BIN": json.dumps([sys.executable, str(orca)]),
            "KS_GH_BIN": json.dumps([sys.executable, str(gh)]),
            "KS_FAKE_ORCA_SPUR": str(self.spur),
            "KS_FAKE_GH_SPUR": str(basis / "gh.jsonl"),
            "KS_NACHZUG_MERK_ORDNER": str(basis / "merk"),
            "KS_SELBSTANKLAGE_LOG": str(basis / "waechter.log"),
            "KS_AGY_STOP_STATE_DIR": str(basis / "stop_state"),
        }

    def zug(self, text=None, **extra):
        daten = {"cwd": str(self.ordner), "conversationId": "gespraech-1", "fullyIdle": True,
                 "terminationReason": "NO_TOOL_CALL", "continuationActive": False}
        if text is not None:
            daten["finalModelOutput"] = text
        daten.update(extra)
        return _lauf(HOOKS / "agy_stop_adapter.py", [], daten, self.ordner, self.env)[0]

    def sendungen(self):
        if not self.spur.exists():
            return []
        return [json.loads(z) for z in self.spur.read_text(encoding="utf-8").splitlines()]

    def auto_staende(self):
        """#5107 E1: Auto-Stand-Kommentare am eigenen Ticket; Kopf und Quellzeile werden woertlich geprueft."""
        spur = Path(self.env["KS_FAKE_GH_SPUR"])
        aufrufe = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()] if spur.exists() else []
        for a in aufrufe:
            assert a[2] == "2984"
            zeilen = a[a.index("--body") + 1].split("\n")
            assert zeilen[0].startswith("## Stand ") and zeilen[0].endswith("(ticket-2984) — fertig gemeldet")
            assert "Quelle: FERTIG-Meldung (nachzug)" in zeilen
        return aufrufe


@pytest.fixture
def stop(tmp_path):
    return Stop(tmp_path)


def test_stop_fehlende_marke_haelt_offen(stop):
    aus = stop.zug("Alles gebaut.")
    assert aus["decision"] == "continue" and "nur die Marke fehlt" in aus["reason"]     # #5594 L3
    assert stop.sendungen() == []
    # zweiter Durchlauf: der Bericht-Waechter blockt nicht noch einmal
    assert stop.zug("Alles gebaut.", continuationActive=True) == {"decision": ""}
    # neuer Nutzer-Zug: Merker zurueck
    assert stop.zug("Alles gebaut.")["decision"] == "continue"


def test_stop_selbstanklage_zuerst_dann_marke_mit_eigenem_merker(stop):
    erst = stop.zug("Das war mein Fehler.")
    # W13-B2 H17/H19: Selbstanklage meldet nur; die fehlende Marke sperrt schon im ersten Lauf.
    assert erst["decision"] == "continue" and "FERTIG:" in erst["reason"]
    assert stop.sendungen() == []
    zweit = stop.zug("Ohne Marke.", continuationActive=True)
    assert zweit == {"decision": ""}
    assert stop.zug("Ohne Marke.", continuationActive=True) == {"decision": ""}
    assert stop.sendungen() == []


def test_stop_selbstanklage_mit_marke_meldet_erst_im_folgelauf(stop):
    text = FERTIG + "\nDas war mein Fehler."
    # W13-B2 H17: Selbstanklage verhindert weder Stopp noch sofortigen Bericht-Versand.
    assert stop.zug(text) == {"decision": ""}
    assert len(stop.sendungen()) == 1
    assert stop.zug(FERTIG, continuationActive=True) == {"decision": ""}
    assert len(stop.sendungen()) == 1
    # #6418 AB-1: geaenderter FERTIG-Text = geaenderte Bilanz, sie wird neu abgelegt (Plan: es gilt der juengste Stand).
    alt, neu = stop.auto_staende()
    assert "mein Fehler" in alt[-1] and "mein Fehler" not in neu[-1]


def test_stop_fertig_sendet_genau_einmal(stop, tmp_path):
    stop.env["KS_FREMD_ABLAGE"] = str(_leerer_ks_bau(tmp_path / "ablage"))     # W17-1: keine sichtbare Landung
    assert stop.zug(FERTIG) == {"decision": ""}
    assert stop.zug(FERTIG, continuationActive=True) == {"decision": ""}
    assert len(stop.sendungen()) == 1
    assert len(stop.auto_staende()) == 1                           # genau ein Auto-Stand, nicht doppelt (E1)
    ruf = stop.sendungen()[0]
    assert ruf[:2] == ["orchestration", "send"]
    assert ruf[ruf.index("--subject") + 1].startswith("FERTIG ticket-2984")
    koerper = ruf[ruf.index("--body") + 1]
    # FERTIG-Meldung: Ergebnis/Belege/Befunde, kein Rohtext (nachzug._bericht)
    assert koerper == "Ergebnis: alles gruen\nBelege: %s\nBefunde: keine" % BELEG


@pytest.mark.parametrize("extra", [
    {"terminationReason": "ERROR"},
    {"terminationReason": "USER_CANCELED"},
    {"parentConversationId": "eltern"},
], ids=["ERROR", "USER_CANCELED", "unter-agent"])
def test_stop_ohne_regulaeres_ende_kein_aufruf(stop, extra):
    assert stop.zug(FERTIG, **extra) == {"decision": ""}
    assert stop.zug("Das war mein Fehler.", **extra) == {"decision": ""}
    assert stop.sendungen() == []


@pytest.mark.parametrize("text", ["Alles gebaut.", "Das war mein Fehler.", FERTIG],
                         ids=["ohne-Marke", "Selbstanklage", "FERTIG"])
def test_stop_fremd_cli_lauf_bleibt_stumm(stop, tmp_path, text):
    stop.env["KS_SELBSTLAUF_STILL"] = "1"
    assert stop.zug(text) == {"decision": ""}
    assert stop.sendungen() == []
    assert not (tmp_path / "stop_state").exists(), "kein Waechter-Lauf, also kein Merker"
    assert not (tmp_path / "waechter.log").exists()


def test_agy_pruefer_lauf_geht_als_feld_an_den_kern(stop, tmp_path):
    stop.env["APPDATA"] = str(tmp_path / "ohne_orca")              # unlesbare Datenbank: nur das Feld macht still
    assert stop.zug(FERTIG) == {"decision": ""}
    assert len(stop.sendungen()) == 1                              # Gegenprobe ohne Pruefer-Marke
    stop.env["KS_AGY_PRUEFER"] = "1"
    assert stop.zug("BLOCKER: Der Shell-Befehl wurde gesperrt.") == {"decision": ""}
    assert stop.zug("Die Pruefung ist durch.") == {"decision": ""}
    assert len(stop.sendungen()) == 1


def test_agy_pruefer_bekommt_keinen_stillen_hinweis(stop, tmp_path):
    stop.env["APPDATA"] = str(tmp_path / "ohne_orca")              # unlesbare Datenbank: nur das Feld macht still

    def hinweis():
        daten = {"cwd": str(stop.ordner), "conversationId": "gespraech-1", "invocationNum": 1,
                 "lastUserInput": "los"}
        return _lauf(HOOKS / "agy_lifecycle_adapter.py", ["--event", "pre-invocation"], daten, stop.ordner,
                     stop.env)[0]

    assert "Marke zuerst." in _nachricht(hinweis())                # Gegenprobe ohne Pruefer-Marke
    stop.env["KS_AGY_PRUEFER"] = "1"
    assert "Marke zuerst." not in json.dumps(hinweis())


def test_stop_zwischenstand_sendet_nichts(stop):
    assert stop.zug("ZWISCHENSTAND: laeuft") == {"decision": ""}
    assert stop.sendungen() == []


def _transkript(pfad, *eintraege):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("".join(json.dumps(e) + "\n" for e in eintraege), encoding="utf-8")
    return pfad


def test_stop_text_aus_transkript(stop, tmp_path):
    pfad = _transkript(
        tmp_path / "t.jsonl",
        {"type": "USER_INPUT", "content": "los"},
        {"type": "PLANNER_RESPONSE", "content": FERTIG},
        {"type": "PLANNER_RESPONSE", "tool_calls": []},
    )
    assert stop.zug(transcriptPath=str(pfad)) == {"decision": ""}
    assert len(stop.sendungen()) == 1
    assert len(stop.auto_staende()) == 1                           # genau ein Auto-Stand (E1)


def test_transkript_ignoriert_aeltere_zuege_und_final_output_gewinnt(tmp_path):
    pfad = _transkript(
        tmp_path / "t.jsonl",
        {"type": "PLANNER_RESPONSE", "content": "alter Zug"},
        {"type": "USER_INPUT", "content": "neu"},
        {"type": "PLANNER_RESPONSE", "content": ""},
    )
    assert agy_stop_adapter._letzte_antwort({"transcriptPath": str(pfad)}) == ""
    assert agy_stop_adapter._letzte_antwort(
        {"transcriptPath": str(pfad), "finalModelOutput": "direkt"}) == "direkt"


@pytest.mark.parametrize("stoerung", ["lesen", "schreiben"])
def test_stop_merker_ausfall_fuehrt_nie_in_eine_schleife(tmp_path, monkeypatch, capsys, stoerung):
    monkeypatch.setenv("KS_AGY_STOP_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(agy_stop_adapter, "_lauf",
                        lambda *a: json.dumps({"decision": "block", "reason": "r"}))
    daten = {"conversationId": "g", "cwd": str(tmp_path), "finalModelOutput": "t",
             "terminationReason": "NO_TOOL_CALL", "continuationActive": stoerung == "lesen"}
    if stoerung == "lesen":
        pfad = agy_stop_adapter._merker_pfad("g")
        pfad.parent.mkdir(parents=True)
        pfad.write_text("{kaputt", encoding="ascii")
        monkeypatch.setattr(agy_stop_adapter, "_lauf", lambda skript, argv, d, s: (
            None if d.get("stop_hook_active", True) else json.dumps({"decision": "block", "reason": "r"})))
    else:
        monkeypatch.setattr(agy_stop_adapter, "_merker_schreiben", lambda *a: False)
    assert agy_stop_adapter.entscheide(daten) is None
    assert "Merker" in capsys.readouterr().err


# --- 5. Helfer-Start ----------------------------------------------------------------------------------------

ZEILE = "Weg: nativ, weil kurz \u00b7 Auftrag: lesen \u00b7 Modell: flash, weil klein genug"


def _helfer(tmp_path, args, **extra):
    daten = {"toolCall": {"name": "invoke_subagent", "args": args}, "cwd": str(tmp_path), **extra}
    return _lauf(HOOKS / "helferstart_erinnerung.py", ["--werkzeug", "antigravity"], daten, tmp_path,
                 {"KS_START_DIR": str(tmp_path / "start"), "KS_TOR_TEXTFILE_DIR": str(tmp_path),
                  "KS_START_KOORDINATION": "aus"})


@pytest.mark.parametrize("args,grund", [
    ({"Prompt": ZEILE}, "Parameter 'model' fehlt"),
    ({"Prompt": ZEILE, "Model": "inherit"}, "Parameter 'model' fehlt"),
    ({"Prompt": "ohne Zeile", "Model": "flash"}, "Begr\u00fcndungszeile fehlt"),
], ids=["ohne-Model", "inherit", "ohne-Zeile"])
def test_helferstart_hinweis(tmp_path, args, grund):
    # Hans 2026-12-29, m: Fund auf stderr, kein deny mehr auf stdout.
    aus, err = _helfer(tmp_path, args)
    assert aus == {"decision": "allow"}
    # AGY-Diagnose ist ASCII-sicher, Umlaute stehen als Escape auf stderr.
    assert grund.encode("ascii", errors="backslashreplace").decode("ascii") in err
    assert "startet trotzdem" in err


@pytest.mark.parametrize("args", [
    {"Prompt": ZEILE, "Model": "flash", "Role": "Leser"},
    {"prompt": ZEILE, "model": "flash"},
], ids=["PascalCase", "klein"])
def test_helferstart_allow(tmp_path, args):
    assert _helfer(tmp_path, args)[0] == {"decision": "allow"}


def test_helferstart_unter_agent_allow(tmp_path):
    assert _helfer(tmp_path, {}, parentConversationId="eltern") == ({"decision": "allow"}, "")


# --- 6. Fuellstand ------------------------------------------------------------------------------------------

@pytest.fixture
def fuellstand(tmp_path, monkeypatch, capsys):
    for name in ("CLAUDECODE", "CODEX_THREAD_ID", "AGY_CLI_AUTO_COMPACT_OVERRIDE",
                 "CLAUDE_CODE_AUTO_COMPACT_WINDOW"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "konv-1")
    _transkript(
        tmp_path / "brain" / "konv-1" / ".system_generated" / "logs" / "transcript.jsonl",
        {"type": "PLANNER_RESPONSE", "model": "m-alt", "input_tokens": 5, "cache_read_tokens": 5},
        {"type": "USER_INPUT", "content": "GEHEIM"},
        {"type": "PLANNER_RESPONSE", "model": "gemini-x", "input_tokens": 1200,
         "cache_read_tokens": 300000, "output_tokens": 9, "content": "GEHEIM",
         "created_at": "2026-11-30T10:00:00Z"},
        {"type": "PLANNER_RESPONSE", "model": "gemini-x", "input_tokens": 0, "cache_read_tokens": 0},
    )

    def lauf(*args):
        code = kontext_fuellstand.main(["--agy-root", str(tmp_path), "--json", *args])
        roh = capsys.readouterr().out
        assert "GEHEIM" not in roh
        return code, json.loads(roh)

    return lauf


def test_fuellstand_mit_schalter(fuellstand):
    code, daten = fuellstand("--window", "1000000")
    assert code == 0 and daten["harness"] == "antigravity"
    assert (daten["tokens"], daten["bezug"], daten["bezug_quelle"]) == (301200, 1000000, "eingetippt")
    assert daten["timestamp"] == "2026-11-30T10:00:00Z"


def test_fuellstand_aus_umgebung(fuellstand, monkeypatch):
    monkeypatch.setenv("AGY_CLI_AUTO_COMPACT_OVERRIDE", "800k")
    code, daten = fuellstand()
    assert code == 0 and (daten["bezug"], daten["bezug_quelle"]) == (800000, "aus der Umgebung")


def test_fuellstand_ohne_schwelle_nicht_messbar(fuellstand):
    code, daten = fuellstand()
    assert code == 2 and daten["percent"] is None
    assert "Modell gemini-x" in daten["grund"] and "gemessen 301200 Tokens" in daten["grund"]


@pytest.mark.parametrize("wert", ["80%", "abc", "2M"])
def test_fuellstand_ungueltige_umgebung(fuellstand, monkeypatch, wert):
    monkeypatch.setenv("AGY_CLI_AUTO_COMPACT_OVERRIDE", wert)
    code, daten = fuellstand()
    assert code == 2 and "nicht messbar" in daten["grund"]


def test_fuellstand_ueberlauf(fuellstand):
    code, daten = fuellstand("--window", "200k")
    assert code == 2 and "301200 > 200000" in daten["grund"]


def test_fuellstand_nur_agy_root_und_kennung(fuellstand, monkeypatch):
    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID")
    assert fuellstand("--session-id", "konv-1", "--window", "1M")[0] == 0
    code, daten = fuellstand("--session-id", "fehlt", "--window", "1M")
    assert code == 2 and "Sitzungsdatei fehlt" in daten["grund"]


# --- 7. --model-Alias ---------------------------------------------------------------------------------------

# Geaendert (Hans 2026-12-24, #5420 "neon soll ueberall auf medium"): Karte und Erwartung
# fuehren medium; die Eingaben unten fordern auch high und die stufenlose Schreibweise an.
ROH = "gemini-4-neon-medium"
ANGEFORDERT = [ROH, f"agy/{ROH}", "gemini-4-neon-high", "agy/gemini-4-neon-high", "gemini-4-neon"]


@pytest.fixture
def agy_karte(monkeypatch):
    """Attrappe an der Karten-Grenze: die Karte fuehrt agy-Modelle mit synthetischem `agy/`."""
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene",
                        lambda: [("agy", f"agy/{ROH}"), ("opencode", "fremd/modell")])


@pytest.mark.parametrize("eingabe", ANGEFORDERT)
def test_modell_aufloesen_antigravity_liefert_rohe_cli_id(agy_karte, eingabe):
    assert orca_ticket.modell_aufloesen("antigravity", eingabe) == ROH


def test_modell_aufloesen_antigravity_ohne_modell(agy_karte):
    assert orca_ticket.modell_aufloesen("antigravity", None) is None


@pytest.mark.parametrize("eingabe", ["fremd/modell", "modell-x", "agy/modell-x", f"agy/agy/{ROH}"])
def test_modell_aufloesen_antigravity_ablehnung_nennt_rohe_id(agy_karte, eingabe):
    with pytest.raises(orca_ticket.Abbruch, match="Werkzeug 'antigravity' nicht freigegeben") as fehler:
        orca_ticket.modell_aufloesen("antigravity", eingabe)
    assert f"freigegeben: {ROH}; nichts geaendert" in str(fehler.value)


@pytest.mark.parametrize("eingabe", ANGEFORDERT)
def test_auf_antigravity_gibt_orca_die_rohe_cli_id(agy_karte, tmp_path, monkeypatch, eingabe):
    """Konsumentenpfad `auf`: echter Ablauf, nur die Effektnaht ist ersetzt."""
    welt = FakeAuf(tmp_path, monkeypatch)
    argv = ["auf", "2700", "--agent", "antigravity", "--model", eingabe]
    assert start_ot.main(argv, naht=welt) == 0
    launch = orca_calls(welt, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "antigravity"
    assert launch[launch.index("--model") + 1] == ROH


def test_modell_aufloesen_antigravity_echte_karte():
    import modellkarte
    agy = [m for cli, m in modellkarte.routing_freigegebene() if cli == "agy"]
    assert agy, "die Karte fuehrt kein routing-freigegebenes agy-Modell"
    roh = agy[0].removeprefix("agy/")
    # Geaendert (Hans 2026-12-24, #5420): jede Neon-Zeile der Karte startet auf medium.
    assert orca_ticket.modell_aufloesen("antigravity", agy[0]) == "gemini-4-neon-medium"
    assert orca_ticket.modell_aufloesen("antigravity", roh) == "gemini-4-neon-medium"

# Ticket #3126 E5: die agy-Parametrisierungen von Gemini 3.8 Flash sind entfernt (Gemini 3.8 Flash ausgetragen, Hans 2026-12-04).
