"""GL26b-E2/E3: echte Haken schreiben nie HEAD/Index; nur --zug zieht.

V1-Abweichung: Adapter und Haken muessen mit stdin/stdout und GIT_TRACE als
Prozesse laufen; ein direkter Funktionsaufruf beweist diese Grenzen nicht.
Zeitgrenze 120 s: bestehender Test-Helfer test_nachzug.lauf; ein haengender
Testprozess wird rot, keine Produkt-Grenze fuer den Merge.
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from start_hilfe import verborgen_kwargs
from test_nachzug import Welt, git, lauf, nachzug, zeile

REPO = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="HEAD, Index und Git-Trace aller Haken samt echten Adapter-Kindprozessen brauchen lokale Git-Repos",
    zustaendig="ticket-3812",
)


def test_kein_haken_pfad_ruft_ziehe_statisch():
    # Fehler: Eingabe und Stop konnten _ziehe aufrufen; bisherige Rollen-Tests
    # pruefen nur einzelne gesperrte Faelle, nicht die gesamte Aufruf-Menge.
    baum = ast.parse((REPO / "scripts/nachzug.py").read_text(encoding="utf-8"))
    rufer = []
    for funktion in (n for n in baum.body if isinstance(n, ast.FunctionDef)):
        for n in ast.walk(funktion):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_ziehe":
                rufer.append(funktion.name)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_git":
                argumente = [a.value for a in n.args[1:] if isinstance(a, ast.Constant)]
                if any(a in ("merge", "checkout", "reset", "pull", "read-tree", "update-ref") for a in argumente):
                    assert funktion.name == "_ziehe", (funktion.name, argumente)
    assert rufer == ["_zug"], rufer
    # Literale Git-Argumente auch in den Anlaessern pruefen, nicht Kommentare/Meldetexte.
    for pfad in [*(REPO / "scripts/hooks").glob("*.py"), REPO / "scripts/codex_haken_einrichten.py"]:
        for n in ast.walk(ast.parse(pfad.read_text(encoding="utf-8-sig"))):
            if isinstance(n, (ast.List, ast.Tuple)):
                werte = [a.value for a in n.elts if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                if "git" in werte:
                    assert not set(werte) & {"merge", "checkout", "reset", "pull"}, (pfad, werte)
    for pfad in (REPO / "scripts/hooks").glob("*.sh"):
        for ze in pfad.read_text(encoding="utf-8-sig").splitlines():
            if not ze.lstrip().startswith("#"):
                assert not re.search(r"\bgit\s+(?:(?:-C|-c)\s+\S+\s+)*(?:merge|checkout|reset|pull)\b", ze), (pfad, ze)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv(nachzug.MERK_ORDNER_ENV, str(tmp_path / "merk"))
    monkeypatch.delenv(nachzug.STILL_ENV, raising=False)
    return Welt(tmp_path)


# Das Alter wirkt nur im Zustand "zug" (nachzug._war_ruhig: ein Zug aelter als AKTIV_ALTER_SEKUNDEN
# zaehlt als ruhig): die Grenzwerte laufen nur dort; ruhig und helfer je einmal mit Alter 0.
EINGABEN = [("eingabe", "zug", alter) for alter in (0, 3599, 3600, 3601, 3 * 86400)]     + [("eingabe", z, 0) for z in ("ruhig", "helfer")]
STOPPS = [("stop-" + form, "ruhig", liste) for form in ("claude", "codex", "agy")
          for liste in (False, True)]
ANDERE = [(name, "ruhig", 0) for name in ("start", "werkzeug", "bericht", "fuellstand", "abruf",
           "agy-eingabe", "agy-stop-leer", "agy-stop-helfer", "codex-eingabe", "codex-stop")]


@pytest.fixture(scope="module")
def modul_welt(tmp_path_factory):
    # Ein Wegwerf-Repo je Modul statt je Fall (Setup war der Hauptteil der Laufzeit); jeder Fall
    # prueft HEAD und Index selbst vorher/nachher und setzt eigene Ruhe-Zustaende je Sitzung.
    mp = pytest.MonkeyPatch()
    basis = tmp_path_factory.mktemp("haken")
    mp.setenv(nachzug.MERK_ORDNER_ENV, str(basis / "merk"))
    mp.delenv(nachzug.STILL_ENV, raising=False)
    w = Welt(basis)
    w.main_neu("regeln/probe.md")
    w.abrufen()
    skripte = w.mini / "scripts"
    shutil.copytree(REPO / "scripts/hooks", skripte / "hooks")
    for name in ("nachzug.py", "git_lesen.py", "ruhe.py", "start_hilfe.py", "sitzung_rolle.py", "oc_sitzung_art.py"):
        shutil.copy2(REPO / "scripts" / name, skripte / name)
    w.ausgang = w.head()
    yield w
    mp.undo()


@pytest.mark.parametrize("pfad,zustand,wert", EINGABEN + STOPPS + ANDERE)
def test_haken_pfade_lassen_head_und_index_unveraendert(modul_welt, tmp_path, pfad, zustand, wert):
    # Fehler: ruhige/alte Eingabe und leerer Stop ziehen trotz Hook-Frist.
    welt = modul_welt
    # Zurueck auf den Ausgangsstand: ein Fall, der (auf kaputtem Code) zoege, darf den naechsten nicht
    # vorab auf origin/main heben und damit still gruen machen.
    git(welt.mini, "reset", "-q", "--hard", welt.ausgang)
    kopf = welt.head()
    assert kopf == welt.ausgang
    index = (welt.mini / ".git/index").read_bytes()
    sid = "s-" + re.sub(r"\W", "_", "%s-%s-%s" % (pfad, zustand, wert))
    ruhe = Path(nachzug._ruhe_pfad(nachzug.merk_ordner(), sid))
    ruhe.parent.mkdir(parents=True, exist_ok=True)
    ruhe.write_text(json.dumps({"zustand": zustand, "zeit": time.time() - (wert if pfad == "eingabe" else 0)}))
    daten = {"cwd": str(welt.mini), "session_id": sid}
    spur = tmp_path / "git.trace"
    env = dict(os.environ, GIT_TRACE=str(spur), CLAUDE_PROJECT_DIR=str(welt.mini))
    if pfad.startswith("agy-") or pfad.startswith("codex-"):
        # Kopie liegt im Modul-Repo: Codex prueft absichtlich die gemeinsame Git-Wurzel.
        skripte = welt.mini / "scripts"
        daten.update(conversationId=sid, invocationNum=1, fullyIdle=pfad != "agy-stop-helfer")
        if pfad == "agy-eingabe":
            befehl = [sys.executable, str(skripte / "hooks/agy_lifecycle_adapter.py"), "--event", "pre-invocation"]
        elif pfad.startswith("agy-stop"):
            befehl = [sys.executable, str(skripte / "hooks/agy_stop_adapter.py")]
        else:
            daten["hook_event_name"] = "UserPromptSubmit" if pfad == "codex-eingabe" else "Stop"
            daten["background_tasks"] = []
            befehl = [sys.executable, str(skripte / "hooks/codex_user_einstieg.py"),
                      "nachzug" if pfad == "codex-eingabe" else "nachzug-stop"]
    else:
        schalter = [] if pfad == "eingabe" else ["--" + ("stop" if pfad.startswith("stop-") else pfad)]
        if pfad.startswith("stop-"):
            daten["background_tasks"] = ["running"] if wert else []
            if pfad != "stop-agy":
                daten["hook_event_name"] = "Stop"
        elif pfad == "eingabe":
            daten["hook_event_name"] = "UserPromptSubmit"
        daten["source"] = "startup"
        befehl = [sys.executable, str(REPO / "scripts/nachzug.py"), *schalter]
    p = subprocess.run(befehl, input=json.dumps(daten).encode(), cwd=str(welt.mini), env=env,
                       capture_output=True, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert welt.head() == kopf, (pfad, p.stdout, p.stderr)
    assert (welt.mini / ".git/index").read_bytes() == index, (pfad, p.stderr)
    text = spur.read_text(encoding="utf-8", errors="replace") if spur.exists() else ""
    assert not re.search(r"(?:built-in: git|\bgit)\s+(?:merge|checkout|reset|read-tree|update-ref)\b", text), text
    if pfad in ("eingabe", "agy-eingabe", "codex-eingabe"):
        assert b"--zug" in p.stdout, (pfad, p.stdout, p.stderr)  # Adapter darf nicht still vorbeigehen
    if pfad in ("stop-claude", "stop-codex", "stop-agy", "agy-stop-leer", "codex-stop") and not wert:
        assert nachzug._ruhe_lesen(sid)[0] == "ruhig"


def test_zug_meldet_geaenderte_dateien(welt):
    # Fehler: --zug nutzte einen alten Ref und verschwieg die gezogenen Dateien.
    # test_zug_handbefehl_ohne_helferpruefung ruft vorher selbst fetch auf.
    nachzug._ruhe_schreiben("s1", "ruhig")
    welt.main_neu("regeln/erste.md")
    welt.abrufen()
    kopf = welt.head()
    daten = {"cwd": str(welt.mini), "session_id": "s1", "hook_event_name": "UserPromptSubmit"}
    meldung = zeile(lauf([], daten))
    assert "python scripts/nachzug.py --zug" in meldung and "regeln/erste.md" in meldung
    assert welt.head() == kopf
    welt.main_neu("regeln/frisch.md")  # noch nicht im origin/main des Minis
    aus = lauf(["--zug"], {}, cwd=welt.mini).stdout.decode("utf-8")
    assert aus.startswith("Ordner nachgezogen")
    assert "regeln/erste.md" in aus and "regeln/frisch.md" in aus
    assert welt.head() == git(welt.pusher, "rev-parse", "HEAD")
    assert zeile(lauf([], daten)) is None
    # Ein fremder Zug nach neuem Origin wird weiterhin beim naechsten Haken gemeldet.
    welt.main_neu("regeln/fremd.md")
    welt.abrufen()
    git(welt.mini, "merge", "--ff-only", "origin/main")
    fremd = zeile(lauf([], daten))
    assert fremd.startswith("Ordner nachgezogen") and "regeln/fremd.md" in fremd
