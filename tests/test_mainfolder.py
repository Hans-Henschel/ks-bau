#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer W-PE6-MAIN-1 (Initiative SYS-BAUSYSTEM-01, PE6, Umbiege-Welle 2).

Der Hauptordner-Riegel-Kern `checks.mainfolder.is_main_path` erkennt die
Hauptordner-Segmente `01_agent` und `bau_system` - segment-basiert. Der
Der frühere App-main (zweites Fremd-Segment) ist mit W-ABBAU-8 entfallen.

Deckung (SPEC §4 Test-Plan):
  - Positiv Bau-System-main: `.../Bau_System`, `.../Bau_System/scripts/x`,
    lower/Backslash.
  - Traversal (R1-c): `.../Bau_System_set-a/../Bau_System/x` roh -> True.
  - Negativ: Set-Worktree `.../Bau_System_set-a/...`, Container `.../01_Bau_System/x`.
  - Bestandstreue: alle heutigen `01_agent`-Faelle inkl. Praefix-Falle.
  - #12-Beleg: bench_live_record.is_hauptordner (guarded, ohne Seiteneffekt).

Lauffaehig ohne pytest:  python3 tests/test_mainfolder.py
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))
sys.path.insert(0, os.path.join(_REPO, "scripts", "hooks"))

import pytest  # noqa: E402

import wurzeln  # noqa: E402
from checks.mainfolder import is_main_path, is_main_target  # noqa: E402
from _ort_hilfe import PROBE_DACH, PROBE_HAUPT, PROBE_LAUFWERK, PROBE_ORT  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

# Fester Schutzpfad (Wurzel-Vertrag 7.3, K4) und sein Sperr-Eintrag, je einmal woertlich
# (Restzeilen 7.2); die uebrigen Schreibweisen der Faelle leiten sich daraus ab.
SCHLUESSEL_ORT = "G:/config.txt"
SCHLUESSEL_DENY = "Read(//g/config.txt)"
SCHLUESSEL_LW = SCHLUESSEL_ORT.rsplit("/", 1)[0]
SCHLUESSEL_UNC = SCHLUESSEL_DENY[len("Read("):-1]

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft die Wächter als eigenen Prozess wie im Betrieb",
    zustaendig="SYS-DELEGATOR-START-01",
)


# --- is_main_path: Bau-System-main (Segment 'bau_system') GREIFT ---
# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("path", [
    pytest.param(PROBE_HAUPT, id="haupt"),
    pytest.param(PROBE_HAUPT + "/scripts/x.py", id="haupt-skript"),
    pytest.param(PROBE_HAUPT.lower() + "/foo", id="haupt-klein"),         # lowercase
    pytest.param((PROBE_HAUPT + "/scripts/x.py").replace("/", "\\"),
                 id="haupt-backslash"),                              # Windows-Backslash
])
def test_bau_system_main_erkannt(path):
    assert is_main_path(path) is True


def test_ks_bau_klon_ist_hauptordner_segmentpaar_papier_und_ticket_nicht():
    """B′6 Test 41: Klon gesperrt, Ticket/Papier und fremde Grundkopien frei."""
    for path in ("ks-bau/_haupt", "ks-bau/_haupt/scripts/x.py", "KS-Bau/_haupt/x",
                 "Bau_System/x", "01_Agent/x"):
        assert is_main_path("X:/ablage/" + path), path
    for path in ("Bau_System.worktrees/9102/x", "kalter-stern/9102/x",
                 "ks-bau/9102/x", "hmdi/_haupt/x", "ks-fremd-probe/_haupt/x",
                 "X.worktrees/Bau_System/9102"):
        assert not is_main_path("X:/ablage/" + path), path


def test_grundkopie_paar_nachbarschaft_nur_direkte_folge():
    """B′6 Test 49: keine Teilstrings, Luecken oder umgekehrten Paare."""
    for path in ("ks-bau/_haupt2/x", "ks-bau-x/_haupt/x", "x-ks-bau/_haupt/x",
                 "ks-bau/sub/_haupt/x", "_haupt/ks-bau/x", "ks-bau/x"):
        assert not is_main_path("X:/ablage/" + path), path
    for path in ("KS-BAU/_HAUPT/x/y/z", "ks-bau/x/../_haupt/y", "ks-bau/_haupt/../x"):
        assert is_main_path("X:/ablage/" + path), path


def test_pruefe_shell_schreiben_im_klon_blockt_git_transport_nicht():
    """B′6 Test 43: Schreiben sperren, Transport nicht."""
    from checks.mainfolder import pruefe_shell
    klon = "X:/ablage/ks-bau/_haupt"
    for cmd in ("echo x > " + klon + "/a", "rm " + klon + "/a"):
        assert pruefe_shell(cmd).blockiert, cmd
    for cmd in ("git -C " + klon + " fetch origin",
                "git -C " + klon + " merge --ff-only origin/main"):
        assert not pruefe_shell(cmd).blockiert, cmd


def test_kalter_stern_grundkopie_gesperrt_ticket_und_papier_frei():
    """B′8.1: die kuenftige Grundkopie kalter-stern/_haupt ist gesperrt, Ticket/Papier und Nachbarn frei."""
    from checks.mainfolder import pruefe_edit
    for path in ("kalter-stern/_haupt", "kalter-stern/_haupt/x.py", "Kalter-Stern/_HAUPT/x",
                 "kalter-stern/x/../_haupt/y", "kalter-stern/_haupt/../x"):
        assert is_main_path("X:/ablage/" + path), path
        assert is_main_path("X:\\ablage\\" + path.replace("/", "\\")), path
    assert pruefe_edit("X:/ablage/kalter-stern/_haupt/x.py").blockiert
    for path in ("kalter-stern/9102/x", "Bau_System.fremd/kalter-stern/9102/x",
                 "kalter-stern/_haupt2/x", "hmdi/_haupt/x"):
        assert not is_main_path("X:/ablage/" + path), path


def test_kalter_stern_grundkopie_shell_loeschen_gesperrt():
    """B′8.1: Loeschbefehle auf die neue Grundkopie sperren, Git-Transport nicht."""
    from checks.mainfolder import pruefe_shell
    klon = "X:/ablage/kalter-stern/_haupt"
    for cmd in ("rm -rf " + klon, "rm -rf " + klon + "/", "Remove-Item -Recurse -Force " + klon):
        assert pruefe_shell(cmd).blockiert, cmd
    assert not pruefe_shell("git -C " + klon + " fetch origin").blockiert


def test_grundkopie_sperren_in_policy_settings_und_opencode():
    """B′8.1: Quelle und beide erzeugten Dateien kennen die neue Sperre und behalten die alte."""
    policy = json.loads((ROOT / "scripts" / "hooks" / "deny_policy.json").read_text(encoding="utf-8"))
    res = next(r for r in policy["resources"] if r["id"] == "mainfolder-write")
    claude = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    opencode = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
    for regel in ("Edit(//**/01_Bau_System/Bau_System/**)", "Edit(//**/kalter-stern/_haupt/**)"):
        assert regel in res["claude_deny"], regel
        assert regel in claude["permissions"]["deny"], regel
    for muster in ("*/Bau_System/*", "*/kalter-stern/_haupt/*"):
        assert muster in res["opencode_edit_deny"], muster
        assert opencode["permission"]["edit"].get(muster) == "deny", muster


def test_werkzeug_kopie_sperren_in_policy_settings_und_opencode():
    """P-B′8-5: Quelle und beide erzeugten Dateien sperren auch die Werkzeug-Kopie ks-bau/_haupt."""
    policy = json.loads((ROOT / "scripts" / "hooks" / "deny_policy.json").read_text(encoding="utf-8"))
    res = next(r for r in policy["resources"] if r["id"] == "mainfolder-write")
    claude = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    opencode = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
    regel, muster = "Edit(//**/ks-bau/_haupt/**)", "*/ks-bau/_haupt/*"
    assert regel in res["claude_deny"]
    assert regel in claude["permissions"]["deny"]
    assert muster in res["opencode_edit_deny"]
    assert opencode["permission"]["edit"].get(muster) == "deny"


def test_bau_system_main_traversal_roh():
    """R1-c: is_main_path verarbeitet rohe Pfade ohne resolve; das Segment 'bau_system'
    steht trotz `..` in segs -> True (der Shell-Riegel reicht rohe Tokens herein)."""
    assert is_main_path(
        PROBE_HAUPT + "_set-a/../Bau_System/x") is True


# --- is_main_path: Set-Worktree + Container muessen DURCH (False) ---
@pytest.mark.parametrize("path", [
    pytest.param(PROBE_HAUPT + "_set-a/scripts/x.py", id="worktree-a"),  # Worktree
    pytest.param(PROBE_HAUPT + "_set-f/x", id="worktree-f"),
    pytest.param(PROBE_ORT + "/01_Bau_System/x", id="behaelter"),        # Container
    pytest.param(PROBE_ORT + "/01_Bau_System/Bau_Systemfoo/x",
                 id="ohne-segmentgrenze"),                           # kein Segment-Boundary
])
def test_set_worktree_und_container_frei(path):
    assert is_main_path(path) is False


# --- Orca nestWorkspaces (#3202): `<X>.worktrees/<Repo>/<nr>` ist Ticket-Ordner, kein Hauptordner ---
@pytest.mark.parametrize("exp,path", [
    (False, r"C:\ks\Bau_System.worktrees\Bau_System\3589\scripts\x.py"),   # Razer, verschachtelt
    (False, "C:/ks/Bau_System.worktrees/Bau_System/3589/x"),
    (False, "C:/ks/Bau_System.worktrees/Bau_System"),                          # Behaelter selbst
    pytest.param(False, PROBE_DACH + "/3202/x", id="ticket-flach"),       # flach (Bestand)
    (True,  r"C:\ks\Bau_System\scripts\x.py"),                             # Razer-main
    pytest.param(True, PROBE_HAUPT + "/x", id="haupt-flach"),
    # `..`-Umwege, die genau die Ausnahme treffen: nach Normalisierung ist das Ziel der echte main
    (True,  "C:/ks/Bau_System.worktrees/../Bau_System/x.md"),
    (True,  "C:/ks/Bau_System.worktrees/Bau_System/../../Bau_System/x"),
    (True,  "C:/ks/Bau_System.worktrees/Bau_System/3589/../../../Bau_System/x"),
    (True,  r"C:\ks\Bau_System.worktrees\..\Bau_System\x.md"),
    (True,  "../Bau_System.worktrees/Bau_System/x"),          # relativ, `..` bleibt: konservativ main
    pytest.param(True, PROBE_LAUFWERK + "/X/Bau_System/../foo",
                 id="haupt-mit-umweg"),                    # Altverhalten: Segment roh vorhanden
    (False, "C:/ks/Bau_System.worktrees/Bau_System/3589/sub/../x"),   # aufloesbares `..` im Ticket: frei
])
def test_verschachtelter_ticket_ordner_nest_workspaces(exp, path):
    assert is_main_path(path) is exp


# --- Bestandstreue: die `01_agent`-Semantik bleibt byte-identisch ---
@pytest.mark.parametrize("exp,path", [
    pytest.param(True, "X:/01_Agent/x", id="alt-haupt"),
    pytest.param(True, "X:/01_Agent/scripts/x.py", id="alt-haupt-skript"),
    (True,  "../01_Agent/foo"),                # positions-agnostisch
    pytest.param(True, "x:/01_agent/x", id="alt-klein"),                 # lowercase
    pytest.param(True, "X:\\01_Agent\\scripts\\x.py", id="alt-backslash"),  # Backslash
    pytest.param(False, "X:/01_Agent_set-r/x", id="alt-praefix-falle"),  # KRITISCH: Praefix-Falle
    pytest.param(False, "X:/01_Agent_set-a/x", id="alt-praefix-a"),
    pytest.param(False, "X:/01_Agentfoo/x", id="alt-ohne-grenze"),
    (False, "scripts/x.py"),
    (False, ""),
])
def test_bestandstreue_01_agent(exp, path):
    assert is_main_path(path) is exp


# --- is_main_target: aufgeloest (main absolut + relativ gegen base) ---
@pytest.mark.parametrize("exp,file_path,base", [
    pytest.param(True, PROBE_HAUPT + "/x.py", None, id="absolut-haupt"),            # absolut main
    pytest.param(True, "scripts/x.py", PROBE_HAUPT, id="relativ-basis-haupt"),      # relativ, base=main
    pytest.param(False, "scripts/x.py", PROBE_HAUPT + "_set-a",
                 id="relativ-basis-worktree"),                                      # base=Worktree
    pytest.param(False, PROBE_HAUPT + "_set-a/x.py", None, id="absolut-worktree"),
    pytest.param(True, "X:/01_Agent/x", "X:/01_Agent_set-r",
                 id="alt-absolut-haupt"),                                  # Bestand: absolut main
    pytest.param(False, "X:/01_Agent_set-r/x", None, id="alt-absolut-worktree"),  # Bestand: Worktree
])
def test_is_main_target(exp, file_path, base):
    assert is_main_target(file_path, base) is exp


# --- #12-Beleg: bench_live_record.is_hauptordner erbt den erweiterten Kern ---
def test_bench_live_record_is_hauptordner_erbt_main_erkennung(monkeypatch):
    """#12 (SPEC §1): is_hauptordner() ruft is_main_target(_REPO_ROOT) und erbt damit
    automatisch die main-Erkennung. Guarded importiert - bringt das Modul
    Backend-Abhaengigkeiten nicht mit, wird der Beleg uebersprungen (SPEC §4:
    'falls ohne Seiteneffekt testbar; sonst weglassen')."""
    bench = pytest.importorskip("bench_live_record")
    if getattr(bench, "_is_main_target", None) is None:
        pytest.skip("checks.mainfolder im Modul nicht geladen (fail-closed-Zweig)")
    monkeypatch.setattr(bench, "_REPO_ROOT", PROBE_HAUPT)
    assert bench.is_hauptordner() is True
    monkeypatch.setattr(bench, "_REPO_ROOT", PROBE_HAUPT + "_set-a")
    assert bench.is_hauptordner() is False


# ---------------------------------------------------------------- W-SPERRABRISS-E4: Hauptordner-Kern (umgezogen aus test_sperrabriss_e4.py)

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "scripts" / "hooks"
SCRIPTS = ROOT / "scripts"
for _p in (str(ROOT), str(SCRIPTS), str(HOOKS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

WINDOWS_PFAD = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows-Pfadform (Laufwerksbuchstabe, Gross/Klein); POSIX deckt test_posix_hauptordner")

MAIN = PROBE_HAUPT
TICKET = PROBE_DACH + "/1009"

_spec = importlib.util.spec_from_file_location("ks_mainfolder_e4", HOOKS / "checks" / "mainfolder.py")
mainfolder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mainfolder)


# ---------------------------------------------------------------- Hilfen

def _hook_roh(skript, payload, env_zusatz=None):
    env = dict(os.environ)
    env["KS_EINORDNUNG_WAECHTER_PROTOKOLL"] = os.devnull
    env.update(env_zusatz or {})
    return subprocess.run(
        [sys.executable, str(HOOKS / skript)],
        input=json.dumps(payload), capture_output=True, text=True, timeout=120, env=env,
    )


def _hook(skript, payload, env_zusatz=None):
    r = _hook_roh(skript, payload, env_zusatz)
    return r.returncode, (r.stderr or "") + (r.stdout or "")


def _edit_payload(ziel, cwd):
    return {"tool_name": "Edit", "tool_input": {"file_path": ziel}, "cwd": cwd}


def _shell_payload(befehl, cwd):
    return {"tool_name": "Bash", "tool_input": {"command": befehl}, "cwd": cwd}


# ---------------------------------------------------------------- Kern: Edit + Shell, ein Kern

def test_hauptordner_edit_blockt():
    rc, out = _hook("mainfolder_protect_block.py", _edit_payload(MAIN + "/x.md", TICKET))
    assert rc == 2, out
    assert "Hauptordner eines Projekts" in out


def test_hauptordner_shell_schreiben_blockt_selber_kern():
    rc, out = _hook("mainfolder_protect_block.py",
                    _shell_payload("echo x > " + MAIN + "/x.md", TICKET))
    assert rc == 2, out
    assert "Hauptordner eines Projekts" in out
    # Derselbe Kern, beide Einstiege: dieselbe Art (kein zweiter Scanner, keine zweite Regel).
    assert mainfolder.pruefe_edit(MAIN + "/x.md", TICKET).art == "hauptordner"
    assert mainfolder.pruefe_shell("echo x > " + MAIN + "/x.md", TICKET).art == "hauptordner"


def test_hauptordner_shell_git_transport_bleibt_frei():
    # git ist der legitime Transportweg nach main (Codex-Auflage 2026-06-30, unveraendert).
    rc, out = _hook("mainfolder_protect_block.py", _shell_payload("git -C " + MAIN + " pull", TICKET))
    assert rc == 0, out


def test_eigener_ticket_ordner_bleibt_frei():
    rc, out = _hook("mainfolder_protect_block.py", _edit_payload(TICKET + "/x.md", TICKET))
    assert rc == 0, out


NEST_TICKET = "C:/ks/Bau_System.worktrees/Bau_System/3589"


def test_verschachtelter_ticket_ordner_edit_und_shell_frei():
    assert mainfolder.pruefe_edit(NEST_TICKET + "/scripts/x.py", NEST_TICKET).blockiert is False
    assert mainfolder.pruefe_shell("echo x > " + NEST_TICKET + "/x.md", NEST_TICKET).blockiert is False
    assert mainfolder.pruefe_shell("echo x > C:/ks/Bau_System/x.md", NEST_TICKET).blockiert is True
    umweg = "C:/ks/Bau_System.worktrees/../Bau_System/x.md"
    assert mainfolder.pruefe_shell("echo x > " + umweg, NEST_TICKET).blockiert is True
    assert mainfolder.pruefe_edit(umweg, NEST_TICKET).blockiert is True


# ---------------------------------------------------------------- alle Kanaele: derselbe Hauptordner-Kern

@WINDOWS_PFAD
def test_alle_kanaele_rufen_denselben_kern():
    # OpenCode, Codex und pi: derselbe Hauptordner-Block wie am Claude-Kanal.
    oc = {"tool": "edit", "args": {"filePath": MAIN + "/x.md",
                                   "oldString": "a", "newString": "b"}, "cwd": TICKET}
    pi = {"tool": "edit", "args": {"path": MAIN + "/x.md",
                                   "edits": [{"oldText": "a", "newText": "b"}]}, "cwd": TICKET}
    assert _hook("opencode_gate_adapter.py", oc)[0] == 2
    # Codex meldet einen Block als Exit 0 + {"decision": "block"} (Adapter-Kopf, gemessen).
    cx = _hook_roh("codex_gate_adapter.py", _shell_payload("echo x > " + MAIN + "/x.md", TICKET))
    assert cx.returncode == 0 and json.loads(cx.stdout)["decision"] == "block", cx.stdout
    r = _hook_roh("pi_gate_adapter.py", pi)
    urteil = json.loads(r.stdout)
    assert r.returncode == 2 and urteil["erlaubt"] is False, r.stderr


def test_ein_skript_bedient_edit_und_shell():
    """Teil d: `mainfolder_protect_block.py` ist der eine Hook-Einstieg fuer BEIDE Gruppen."""
    rc, out = _hook("mainfolder_protect_block.py",
                    _shell_payload("echo x > " + MAIN + "/x.md", TICKET))
    assert rc == 2, out
    rc, out = _hook("mainfolder_protect_block.py", _shell_payload("echo hallo", TICKET))
    assert rc == 0, out


# ---------------------------------------------------------------- A-HOOKS: Verdrahtung

def test_hauptordner_hooks_sind_verdrahtet():
    """Ersatz fuer die Verdrahtungspruefung des geloeschten check_mainfolder_block.sh:
    ohne Eintrag in .claude/settings.json feuert der Kern nie (stille Luecke)."""
    with open(ROOT / ".claude" / "settings.json", encoding="utf-8") as fh:
        settings = json.load(fh)
    eintraege = {}
    for entry in settings.get("hooks", {}).get("PreToolUse", []):
        for hook in entry.get("hooks", []):
            eintraege.setdefault(hook.get("command", ""), set()).add(entry.get("matcher"))
    kern = [c for c in eintraege if "mainfolder_protect_block.sh" in c]
    assert kern, "Hauptordner-Hook fehlt in .claude/settings.json"
    matcher = eintraege[kern[0]]
    assert any("Edit" in (m or "") for m in matcher)
    assert any("Bash" in (m or "") for m in matcher)
    assert not [c for c in eintraege if "mainfolder_write_block" in c or "persona_" in c]


@pytest.mark.parametrize("werkzeug,im_hauptordner", [
    pytest.param("Bash", True, id="bash-haupt"),
    pytest.param("Write", True, id="write-haupt"),
    pytest.param("Bash", False, id="bash-fremd"),
    pytest.param("Write", False, id="write-fremd"),
])
def test_huelle_schuetzt_hauptordner_aus_fremdem_git_ordner(tmp_path, werkzeug, im_hauptordner):
    """#6037: der Befehl aus settings.json sperrt auch, wenn der Arbeitsordner ein fremdes
    Git-Repo ist; im fremden Repo selbst bleibt Schreiben frei. Der Hook wird nur gefragt,
    der Schreibbefehl laeuft nie."""
    # Git-Bash zuerst: unter Windows kann `which` das WSL-bash aus System32 liefern.
    git_bash = Path("C:/Program Files/Git/bin/bash.exe")
    bash = str(git_bash) if git_bash.exists() else shutil.which("bash")
    assert bash, "bash fehlt: die Huelle ist nicht pruefbar"
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    # Ohne GIT_DIR & Co.: sonst trifft `git init` das geerbte Repo statt `fremd`.
    env = {k: v for k, v in os.environ.items() if k not in wurzeln._GIT_LEAK_VARS}
    subprocess.run(["git", "init", "-q"], cwd=fremd, env=env, stdin=subprocess.DEVNULL,
                   capture_output=True, check=True, timeout=60, **verborgen_kwargs())
    assert (fremd / ".git").exists(), "fremdes Git-Repo wurde nicht angelegt"
    with open(ROOT / ".claude" / "settings.json", encoding="utf-8") as fh:
        settings = json.load(fh)
    befehle = {hook.get("command", "")
               for entry in settings["hooks"]["PreToolUse"]
               if werkzeug in (entry.get("matcher") or "").split("|")
               for hook in entry.get("hooks", [])
               if "mainfolder_protect_block.sh" in hook.get("command", "")}
    assert len(befehle) == 1, (werkzeug, befehle)
    ziel = (PROBE_HAUPT if im_hauptordner else fremd.as_posix()) + "/x.md"
    if werkzeug == "Bash":
        payload = _shell_payload("echo x > " + ziel, fremd.as_posix())
    else:
        payload = {"tool_name": "Write", "tool_input": {"file_path": ziel, "content": "x"},
                   "cwd": fremd.as_posix()}
    env["KS_EINORDNUNG_WAECHTER_PROTOKOLL"] = os.devnull
    env["CLAUDE_PROJECT_DIR"] = ROOT.as_posix()
    r = subprocess.run([bash, "-c", befehle.pop()], input=json.dumps(payload), cwd=fremd,
                       env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
                       **verborgen_kwargs())
    if im_hauptordner:
        assert r.returncode == 2, (r.stdout, r.stderr)
        assert json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    else:
        assert r.returncode == 0, (r.stdout, r.stderr)
        assert "deny" not in r.stdout, r.stdout
        # Ein Waechter-Ausfall endet auch mit 0, meldet sich aber per systemMessage.
        assert "systemMessage" not in r.stdout, r.stdout


# ---------------------------------------------------------------- W-SPERRABRISS-E1A: Suchen sind frei

_SUCH_BEFEHLE = ("grep -rn x .", "grep x scripts/*.py", 'grep x "$f"')


def _bash_hook_skripte():
    """Alle PreToolUse-Hook-Skripte der Bash-Matcher aus settings.json, als .py-Pfad."""
    with open(ROOT / ".claude" / "settings.json", encoding="utf-8") as fh:
        settings = json.load(fh)
    skripte = set()
    for entry in settings.get("hooks", {}).get("PreToolUse", []):
        if "Bash" not in (entry.get("matcher") or ""):
            continue
        for hook in entry.get("hooks", []):
            name = hook.get("command", "").split("/")[-1].split(" ")[0].strip('"')
            assert name.endswith(".sh"), name
            skripte.add(name[:-3] + ".py")
    return sorted(skripte)


def test_suche_ist_frei_an_jedem_bash_hook():
    skripte = _bash_hook_skripte()
    assert skripte, "keine Bash-Hooks in settings.json gefunden"
    for skript in skripte:
        assert (HOOKS / skript).is_file(), skript
        for befehl in _SUCH_BEFEHLE:
            rc, out = _hook(skript, _shell_payload(befehl, TICKET))
            assert rc == 0, (skript, befehl, out)


def test_suche_ist_frei_an_den_fremd_adaptern():
    for befehl in _SUCH_BEFEHLE:
        assert _hook("opencode_gate_adapter.py",
                     {"tool": "bash", "args": {"command": befehl}, "cwd": TICKET})[0] == 0, befehl
        assert _hook("codex_gate_adapter.py", _shell_payload(befehl, TICKET))[0] == 0, befehl
    pi = _hook_roh("pi_gate_adapter.py",
                   {"tool": "bash", "args": {"command": "grep -rn x ."}, "cwd": TICKET})
    assert pi.returncode == 0 and json.loads(pi.stdout)["erlaubt"] is True, pi.stderr


def test_geheimnis_such_hook_ist_abgebaut_und_deny_bleibt():
    with open(ROOT / ".claude" / "settings.json", encoding="utf-8") as fh:
        settings = json.load(fh)
    befehle = [h.get("command", "")
               for entry in settings.get("hooks", {}).get("PreToolUse", [])
               for h in entry.get("hooks", [])]
    assert not [c for c in befehle if "secret_read_block" in c]
    deny = settings["permissions"]["deny"]
    for muster in ("Read(.env)", "Read(*.key)", SCHLUESSEL_DENY):
        assert muster in deny, muster


def _secret_modul():
    sys.path.insert(0, str(ROOT / "scripts" / "hooks"))
    from checks import secret
    return secret


def test_schluessel_orte_sind_secret():
    """E2b: `_is_secret` prueft zusaetzlich die Pfade der Ressource `schluessel-orte`."""
    secret = _secret_modul()
    for pfad in (SCHLUESSEL_ORT, SCHLUESSEL_ORT.lower(), SCHLUESSEL_ORT.replace("/", "\\"),
                 "/g/config.txt"):
        assert secret._is_secret(pfad), pfad


def test_normale_dateien_und_cacert_bleiben_frei():
    secret = _secret_modul()
    for pfad in ("x/cacert.pem", "scripts/config.txt",
                 SCHLUESSEL_LW + "/andere/config.txt", ".env.example"):
        assert not secret._is_secret(pfad), pfad
    assert secret._is_secret(".env") and secret._is_secret("a/b/x.key")


@WINDOWS_PFAD
def test_pi_auth_json_ist_secret_andere_pi_dateien_bleiben_frei():
    """#971: genau die Datei ~/.pi/agent/auth.json (schluessel-orte, kontoneutral), nicht der Ordner."""
    import os
    secret = _secret_modul()
    heim = os.path.expanduser("~").replace("\\", "/")  # benutzerpfad-ok: nur Vergleichswert, kein Dateizugriff
    laufwerk = heim[0].lower()
    rueck = "~/.pi/agent/auth.json".replace("/", chr(92))  # benutzerpfad-ok: reine Pfad-Pruefdaten
    for pfad in ("~/.pi/agent/auth.json", rueck, heim + "/.pi/agent/auth.json",  # benutzerpfad-ok: reine Pfad-Pruefdaten
                 "/" + laufwerk + heim[2:] + "/.pi/agent/auth.json"):
        assert secret._is_secret(pfad), pfad
    for pfad in ("~/.pi/agent/models.json", "~/.pi/agent/settings.json", heim + "/.pi/agent/models.json",  # benutzerpfad-ok: reine Pfad-Pruefdaten
                 heim + "/.pi/agent/sessions/x.jsonl", "~/.pi/auth.json", "~x/.pi/agent/auth.json"):  # benutzerpfad-ok: reine Pfad-Pruefdaten
        assert not secret._is_secret(pfad), pfad


def test_pi_read_riegel_blockt_auth_json_mit_tilde_und_absolut():
    pi = _lade_pi_adapter()
    import os
    heim = os.path.expanduser("~").replace("\\", "/")  # benutzerpfad-ok: nur Vergleichswert, kein Dateizugriff
    assert pi._secret_treffer("~/.pi/agent/auth.json") == "auth.json"  # benutzerpfad-ok: reine Pfad-Pruefdaten
    assert pi._secret_treffer(heim + "/.pi/agent/auth.json") == "auth.json"
    assert pi._secret_treffer("~/.pi/agent/models.json") is None  # benutzerpfad-ok: reine Pfad-Pruefdaten


def test_pi_read_riegel_nutzt_die_orte():
    pi = _lade_pi_adapter()
    assert pi._secret_treffer(SCHLUESSEL_ORT) == "config.txt"
    assert pi._secret_treffer(SCHLUESSEL_LW + "/andere/config.txt") is None


def _lade_pi_adapter():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "pi_gate_adapter_t", ROOT / "scripts" / "hooks" / "pi_gate_adapter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pfad_umwege_werden_bereinigt():
    """E2b Runde 1: `.`/`..`, Endschraegstrich, `//<lw>/`, `/<lw>/`, Backslash, Gross/Klein."""
    secret = _secret_modul()
    for pfad in (SCHLUESSEL_LW + "/./config.txt", SCHLUESSEL_LW + "/anders/../config.txt",
                 SCHLUESSEL_ORT + "/", SCHLUESSEL_UNC, SCHLUESSEL_LW.lower() + "/CONFIG.TXT",
                 SCHLUESSEL_LW + r"\.\config.txt"):
        assert secret._is_secret(pfad), pfad
    for pfad in (SCHLUESSEL_LW + "/anders/config.txt", SCHLUESSEL_ORT + ".bak"):
        assert not secret._is_secret(pfad), pfad


def test_relativer_pfad_gegen_werkzeug_cwd():
    secret = _secret_modul()
    assert secret._is_secret("config.txt", SCHLUESSEL_LW + "/")
    assert secret._is_secret("../config.txt", SCHLUESSEL_LW + "/sub")
    assert not secret._is_secret("config.txt", SCHLUESSEL_LW + "/anders")
    pi = _lade_pi_adapter()
    erlaubt, grund = pi.pruefe("read", {"path": "config.txt"}, SCHLUESSEL_LW + "/")
    assert erlaubt is False and grund
    assert pi.pruefe("read", {"path": "config.txt"}, SCHLUESSEL_LW + "/anders")[0] is True


def test_leere_orte_scheitern_laut(tmp_path, monkeypatch):
    secret = _secret_modul()
    kaputt = tmp_path / "deny_policy.json"
    kaputt.write_text(json.dumps({"version": 1, "resources": [
        {"id": "env-file", "category": "secret-read", "basename_regex": "x"}]}), encoding="utf-8")
    monkeypatch.setattr(secret, "_POLICY_PATH", kaputt)
    with pytest.raises(RuntimeError):
        secret._load_secret_locations()


def test_laufwerkswurzel_und_extended_praefix():
    """E2b Runde 2: `..` ueber die Laufwerkswurzel bleibt an der Wurzel (ntpath); Extended-Length-Praefix."""
    secret = _secret_modul()
    bs = chr(92)
    lw = SCHLUESSEL_LW
    unc_wurzel = SCHLUESSEL_UNC.rsplit("/", 1)[0]
    for pfad in (lw + "/../config.txt", lw + "/x/../../config.txt", unc_wurzel + "/../config.txt",
                 "/g/../config.txt", "//?/" + SCHLUESSEL_ORT, "//?/" + lw + "/../config.txt",
                 bs * 2 + "?" + bs + lw + bs + "config.txt",
                 bs * 2 + "?" + bs + lw + bs + ".." + bs + "config.txt"):
        assert secret._is_secret(pfad), pfad
    assert secret._is_secret("../config.txt", lw + "/")
    assert secret._is_secret("../../config.txt", lw + "/a")
    assert secret._norm_path(lw + "/../config.txt") == SCHLUESSEL_ORT
    for pfad in (lw + "/../anders/config.txt", "H:/../config.txt", lw + "/x/../cacert.pem",
                 bs * 2 + "?" + bs + lw + bs + "anders" + bs + "config.txt"):
        assert not secret._is_secret(pfad), pfad
    assert not secret._is_secret("../config.txt", lw + "/a/b")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))

# --- POSIX-Gegenfall: derselbe Kern ohne Laufwerksbuchstaben ----------------- #

@pytest.mark.skipif(os.name == "nt", reason="bewusst: POSIX-Gegenfall; Windows decken die markierten Tests")
def test_posix_hauptordner(tmp_path):
    main = tmp_path / "Bau_System"
    ticket = tmp_path / "Bau_System.worktrees" / "1009"
    assert is_main_path(str(main / "x.md")) is True
    assert is_main_path(str(ticket / "x.md")) is False
    assert mainfolder.pruefe_edit(str(main / "x.md"), str(ticket)).blockiert is True
    assert mainfolder.pruefe_edit(str(ticket / "x.md"), str(ticket)).blockiert is False

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.


def test_pruef_stufe_herabsetzen_sperre_muster():
    """SYS-PRUEF-MASS-01 W2: der Sperr-Eintrag fuer `pruef_stufe.py herabsetzen` steht in
    der Quelle und in beiden erzeugten Dateien und trifft die Aufrufformen (Pfad-Praefix,
    Modul-Form), nicht aber andere Unterbefehle. Das Leerzeichen-vor-`*`-Gebot gilt der
    Bauer-Allow-Liste (cli_adapter), nicht dieser Deny-Liste: ein fuehrendes `* ` verfehlte
    `scripts/pruef_stufe.py`."""
    import fnmatch
    import json
    from pathlib import Path
    wurzel = Path(__file__).resolve().parent.parent
    policy = json.loads((wurzel / "scripts/hooks/deny_policy.json").read_text(encoding="utf-8"))
    res = next(r for r in policy["resources"] if r["id"] == "pruef-stufe-herabsetzen")
    claude = json.loads((wurzel / ".claude/settings.json").read_text(encoding="utf-8"))
    opencode = json.loads((wurzel / "opencode.json").read_text(encoding="utf-8"))
    for regel in res["claude_deny"]:
        assert regel in claude["permissions"]["deny"]
    for muster in res["opencode_bash_deny"]:
        assert opencode["permission"]["bash"][muster] == "deny"
    muster = res["opencode_bash_deny"]
    for befehl in ("python scripts/pruef_stufe.py herabsetzen --grund x",
                   "python3 ./scripts/pruef_stufe.py herabsetzen",
                   r"py scripts\pruef_stufe.py herabsetzen --grund x",
                   "python -m scripts.pruef_stufe herabsetzen --grund x"):
        assert any(fnmatch.fnmatchcase(befehl, m) for m in muster), befehl
    for befehl in ("python scripts/pruef_stufe.py zeigen", "python scripts/pruef_stufe.py setzen --grund x"):
        assert not any(fnmatch.fnmatchcase(befehl, m) for m in muster), befehl
