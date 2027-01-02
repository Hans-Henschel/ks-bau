"""Abnahmebeispiele 24–27 für W-SCHLANK-W6-DOPPELPR.

Die Gleichzeitigkeit wird mit eigenen Python-Prozessen geprüft: ein Thread
würde den Betriebssystem-Handle des Zweig-Schlosses nicht nachbilden.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import welle_merge  # noqa: E402
from test_schlank_w2_landung import FAKE_GH, _git, _rc, welt_aufbauen  # noqa: E402

pytestmark = pytest.mark.schwer(warum_nicht_leichter="prüft Zweig-Schloss und Abbruch über echte Python-Kindprozesse; ein Thread bildet den Betriebssystem-Handle nicht nach", zustaendig="SYS-SCHLANK (W6-DOPPELPR)")


# Testgrenzen, keine Produktiv-Fristen: 45 s je Worker/Ereignis, 10 s Cleanup,
# Poll 50 ms. Überschreitung wird rot statt endlos zu warten. Beispiel 25
# wartet per Barriere auf beide PR-Eintritte statt auf eine feste Pause;
# Eintritts-/Austrittszeiten prüfen die Überlappung zusätzlich. Die anderen
# Beispiele behalten ihre 6-s-Pause für Schloss-/Abbruch-Prüfungen.
GRENZE = 45
PAUSE = 6
WARTEZEILE = "wird gerade von einem anderen Lauf gelandet"

# Nur diese Testfamilie erweitert die bestehende Attrappe. Die Pause liegt
# VOR dem Zustandsschloss: verschiedene PR-Anlagen dürfen sich überlappen.
# Das Schloss schützt das komplette read/modify/write einschließlich der
# simulierten GitHub-Merges. Ein Prozessende gibt das OS-Schloss frei.
ATTRAPPE = r'''
import contextlib, json, os, sys, time
from pathlib import Path

@contextlib.contextmanager
def schutz(name):
    with open(name, "a+b") as f:
        f.seek(0, 2)
        if f.tell() == 0:
            f.write(b"0"); f.flush()
        ende = time.monotonic() + 45
        while True:
            try:
                f.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= ende:
                    raise RuntimeError("Attrappen-Dateischutz hängt: " + name)
                time.sleep(.05)
        try:
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)

log = os.environ["W6_GH_LOG"]
args = sys.argv[1:]
def ereignis(art):
    with schutz(log + ".lock"):
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"art": art, "args": args, "pid": os.getpid(),
                                "zeit": time.monotonic()}) + "\n")

ereignis("aufruf")
pause = (args[:2] == ["pr", "create"] or
         args[:2] == ["pr", "comment"] and os.environ["W6_KOMMENTAR_PAUSE"] == "1")
if pause:
    ereignis("pause_start")
    barriere = int(os.environ.get("W6_BARRIERE", "0"))
    if args[:2] == ["pr", "create"] and barriere:
        # 50 ms Poll wie oben; Deckel aus GRENZE (45 s), via Test-Umgebung.
        # Ablauf ist ein Fehler ohne pause_ende, kein vorgetäuschter Eintritt.
        ende = time.monotonic() + float(os.environ["W6_BARRIERE_GRENZE"])
        while True:
            with schutz(log + ".lock"):
                eintraege = [json.loads(z) for z in
                             Path(log).read_text(encoding="utf-8").splitlines()]
            starts = [e for e in eintraege if e["art"] == "pause_start"
                      and e["args"][:2] == ["pr", "create"]]
            # Windows kann mehrere Ereignisse im selben Uhr-Tick stempeln.
            # Erst ein späterer Tick erlaubt die strikte Zeit-Gegenprobe.
            if (len(starts) >= barriere
                    and time.monotonic() > max(e["zeit"] for e in starts)):
                break
            if time.monotonic() >= ende:
                print("zweiter Worker erreichte pr-create nicht", file=sys.stderr)
                sys.exit(1)
            time.sleep(.05)
    else:
        time.sleep(float(os.environ["W6_PAUSE"]))
    ereignis("pause_ende")
with schutz(os.environ["KS_FAKE_GH_STATE"] + ".lock"):
    exec(compile(Path(__file__).with_name("original_gh.py").read_text(encoding="utf-8"),
                 "original_gh.py", "exec"))
'''


def _welt(tmp_path, monkeypatch, request, *, kommentar_pause=False):
    welt = welt_aufbauen(tmp_path, monkeypatch, request)
    (welt.base / "original_gh.py").write_text(FAKE_GH, encoding="utf-8")
    (welt.base / "fake_gh.py").write_text(ATTRAPPE, encoding="utf-8")
    monkeypatch.setenv("W6_GH_LOG", str(welt.base / "gh.jsonl"))
    monkeypatch.setenv("W6_PAUSE", str(PAUSE))
    monkeypatch.setenv("W6_KOMMENTAR_PAUSE", "1" if kommentar_pause else "0")
    monkeypatch.delenv("W6_BARRIERE", raising=False)
    return welt


def _protokoll(welt):
    pfad = welt.base / "gh.jsonl"
    # append-only; ein eventuell gerade angefangener letzter Satz wird erst
    # beim nächsten Poll gelesen. Nach Worker-Ende ist jeder Satz vollständig.
    if not pfad.exists():
        return []
    zeilen = pfad.read_text(encoding="utf-8").splitlines(keepends=True)
    return [json.loads(z) for z in zeilen if z.endswith("\n")]


def _creates(welt):
    return [e for e in _protokoll(welt)
            if e["art"] == "aufruf" and e["args"][:2] == ["pr", "create"]]


def _pause_erreicht(welt, prozess):
    ende = time.monotonic() + GRENZE
    while time.monotonic() < ende:
        if any(e["art"] == "pause_start" and e["args"][:2] == ["pr", "create"]
               for e in _protokoll(welt)):
            return
        if prozess.poll() is not None:
            out, err = prozess.communicate(timeout=10)
            raise AssertionError(("Worker endete vor pr-create-Pause", out, err))
        time.sleep(.05)
    raise AssertionError("pr-create-Pause nach 45 s nicht erreicht")


def _beenden(prozess):
    if prozess.poll() is None:
        if os.name == "nt":
            # kill() allein ließe den schlafenden gh-Enkel weiterlaufen.
            subprocess.run(["taskkill", "/PID", str(prozess.pid), "/T", "/F"],
                           capture_output=True, timeout=10)
        else:
            import signal
            os.killpg(prozess.pid, signal.SIGKILL)
        # taskkill kann trotz beendetem Prozess 255/128 liefern; das echte Ende zählt.
        prozess.wait(timeout=10)
    prozess.communicate(timeout=10)


def _start(wt: Path, main: Path, branch: str, commit: str) -> subprocess.Popen:
    # Modul als importierbares Worker-Script; alle GitHub- und Git-Zustände
    # liegen in der Testwelt unter tmp_path.
    code = (
        "import sys; from pathlib import Path; "
        "sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2]); "
        "import welle_merge; "
        "r=welle_merge.pr_landen(sys.argv[3],sys.argv[4],sys.argv[5],sys.argv[6],titel='W6'); "
        "print(r); print(r.status)"
    )
    return subprocess.Popen(
        [sys.executable, "-c", code, str(SCRIPTS), str(ROOT / "tests"),
         str(wt), str(main), branch, commit],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        stdin=subprocess.DEVNULL,
        start_new_session=os.name != "nt",
    )


def _fertig(prozesse: list[subprocess.Popen]) -> list[str]:
    ergebnisse = []
    try:
        for prozess in prozesse:
            out, err = prozess.communicate(timeout=GRENZE)
            assert prozess.returncode == 0, (out, err)
            assert out.strip().splitlines()[-1] == "LANDED", (out, err)
            ergebnisse.append(out)
    finally:
        for prozess in prozesse:
            _beenden(prozess)
    return ergebnisse


def _parallel(welt, a, b, branch_a, branch_b):
    prozesse = []
    try:
        prozesse.append(_start(a, welt.haupt, branch_a, _git(a, "rev-parse", "HEAD")))
        # Beide beginnen fast gleichzeitig am PR-Schritt. Kein künstlicher
        # gleichzeitiger fetch/Lease-Push vor dem eigentlich geprüften Rennen.
        _pause_erreicht(welt, prozesse[0])
        prozesse.append(_start(b, welt.haupt, branch_b, _git(b, "rev-parse", "HEAD")))
        return _fertig(prozesse)
    finally:
        for p in prozesse:
            _beenden(p)


def _ueberlappung(welt):
    starts = [e for e in _protokoll(welt)
              if e["art"] == "pause_start" and e["args"][:2] == ["pr", "create"]]
    enden = [e for e in _protokoll(welt)
             if e["art"] == "pause_ende" and e["args"][:2] == ["pr", "create"]]
    assert len(starts) == len(enden) == 2, (starts, enden)
    assert max(e["zeit"] for e in starts) < min(e["zeit"] for e in enden), (
        "pr-create-Pausen überlappten sich nicht", starts, enden)


def _einzelaufruf(welt, wt: Path, branch: str):
    return welle_merge.pr_landen(
        str(wt), str(welt.haupt), branch, _git(wt, "rev-parse", "HEAD"), titel=branch
    )


def test_beispiel_24_zwei_gleichzeitige_laeufe_nutzen_einen_pr(tmp_path, monkeypatch,
                                                               request):
    """Gleichzeitige Landungen desselben Stands erzeugen einen PR; der zweite wartet."""
    welt = _welt(tmp_path, monkeypatch, request, kommentar_pause=True)
    wt = welt.set_ordner("W24", {"akte.txt": "W24\n"})
    branch = "ticket/9001-W24"
    resultate = _parallel(welt, wt, wt, branch, branch)
    creates = _creates(welt)
    if len(creates) == 2:
        _ueberlappung(welt)
    assert len(creates) == 1, f"{len(creates)} pr create statt genau einem: {creates}"
    assert len(welt.gh_state()["prs"]) == 1
    assert WARTEZEILE not in resultate[0], resultate
    wartezeilen = [z for z in resultate[1].splitlines() if WARTEZEILE in z]
    assert len(wartezeilen) == 1, resultate


def test_beispiel_25_verschiedene_zweige_blockieren_einander_nicht(tmp_path,
                                                                    monkeypatch,
                                                                    request):
    """Verschiedene Zweige landen parallel und erhalten je einen eigenen PR."""
    welt = _welt(tmp_path, monkeypatch, request)
    # Zwei Worker müssen pr create erreichen; 45-s-Deckel aus GRENZE macht
    # eine blockierende Zweig-Sperre rot statt die Barriere endlos zu halten.
    monkeypatch.setenv("W6_BARRIERE", "2")
    monkeypatch.setenv("W6_BARRIERE_GRENZE", str(GRENZE))
    a = welt.set_ordner("W25-A", {"a.txt": "A\n"})
    b = welt.set_ordner("W25-B", {"b.txt": "B\n"})
    branches = ["ticket/9001-W25-A", "ticket/9001-W25-B"]
    resultate = _parallel(welt, a, b, *branches)
    _ueberlappung(welt)
    assert len(_creates(welt)) == 2
    assert sorted(e["args"][e["args"].index("--head") + 1]
                  for e in _creates(welt)) == branches
    assert all(WARTEZEILE not in out for out in resultate), resultate
    assert len(welt.gh_state()["prs"]) == 2


def test_beispiel_26_abbruch_beim_pr_anlegen_hinterlaesst_keine_sperre(tmp_path,
                                                                        monkeypatch,
                                                                        request):
    """Ein hart abgeschossener Erzeuger hinterlässt keine hängende Sperre."""
    welt = _welt(tmp_path, monkeypatch, request)
    wt = welt.set_ordner("W26", {"akte.txt": "W26\n"})
    commit = _git(wt, "rev-parse", "HEAD")
    branch = "ticket/9001-W26"
    erster = _start(wt, welt.haupt, branch, commit)
    try:
        _pause_erreicht(welt, erster)
        assert erster.poll() is None, "Erzeuger endete vor dem Abschießen"
        _beenden(erster)
        assert erster.returncode != 0
        assert not welt.gh_state()["prs"], "PR schon vor dem Abschießen angelegt"
    finally:
        _beenden(erster)
    zweiter = _start(wt, welt.haupt, branch, commit)
    _fertig([zweiter])
    assert len(welt.gh_state()["prs"]) == 1


def test_beispiel_27_gelanderter_stand_wird_nicht_erneut_hochgeladen(tmp_path,
                                                                      monkeypatch,
                                                                      request):
    """Nach gelöschtem Remote-Zweig erkennt der Folgelauf den bereits gelandeten Stand."""
    welt = _welt(tmp_path, monkeypatch, request)
    wt = welt.set_ordner("W27", {"akte.txt": "W27\n"})
    # Git führt pre-push auch beim erneuten Hochladen eines gelöschten
    # Zweiges aus. Positivkontrolle im ersten Lauf verhindert leeres Scheinlog.
    push_log = welt.base / "push.log"
    hook = welt.haupt / ".git" / "hooks" / "pre-push"
    hook.write_text("#!/bin/sh\nprintf 'push\\n' >> '" + push_log.as_posix()
                    + "'\n", encoding="utf-8")
    hook.chmod(0o755)
    branch = "ticket/9001-W27"
    erster = _einzelaufruf(welt, wt, branch)
    assert erster.status == "LANDED", erster
    assert push_log.read_text(encoding="utf-8").splitlines() == ["push"]
    _git(welt.bare, "branch", "-D", branch)
    assert _rc(welt.bare, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}") == 1
    vorher = len(_protokoll(welt))
    # Positivkontrolle: die protokollierende W6-Attrappe sieht den ersten Lauf (ein leeres
    # Protokoll hiesse: gh lief gegen eine andere Attrappe, "kein erneutes pr create" waere leer).
    assert any(e["art"] == "aufruf" and e["args"][:2] == ["pr", "create"]
               for e in _protokoll(welt)), "gh-Protokoll leer: W6-Attrappe nicht im Einsatz"
    pushes_vorher = push_log.read_text(encoding="utf-8")
    # Nachzug tatsächlich nötig machen, statt nur einen bereits aktuellen
    # Hauptordner zu prüfen. Ausschließlich die wegwerfbare Git-Welt ändern.
    _git(welt.haupt, "reset", "--hard", "HEAD^1")
    result = _einzelaufruf(welt, wt, branch)
    neue_aufrufe = [e["args"] for e in _protokoll(welt)[vorher:] if e["art"] == "aufruf"]
    verletzt = []
    if push_log.read_text(encoding="utf-8") != pushes_vorher:
        verletzt.append("erneuter Git-Push (pre-push-Hook)")
    for befehl in ("create", "comment"):
        if any(c[:2] == ["pr", befehl] for c in neue_aufrufe):
            verletzt.append("erneutes pr " + befehl)
    if result.status != "LANDED":
        verletzt.append(repr(result))
    if _rc(welt.bare, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}") != 1:
        verletzt.append("Zweig auf origin wieder angelegt")
    if _git(welt.haupt, "rev-parse", "HEAD") != _git(welt.bare, "rev-parse", "main"):
        verletzt.append("Hauptordner nicht nachgezogen")
    assert not verletzt, "; ".join(verletzt)
