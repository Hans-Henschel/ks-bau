"""Beispiele zur Abnahme, Ticket #2304 (Welle W3: Wackel-Fehler an der Wurzel, eigener Temp-Ordner je Lauf).

Quelle: `BAUPLAN_SYS-MERGE-RUND-01_W3-Neu-Einreihen.md`,
Abschnitt "Beispiele zur Abnahme" (1-4); Etappen E3 (eindeutiger `--basetemp`) und E4 (Tests).
Geschrieben vor dem Bau; Tests fuer neues Verhalten duerfen heute rot sein.

Wie geprueft wird (Verhalten, nicht Form):
  - Der Pfad wird NICHT festgeschrieben, sondern aus dem Workflow `ks-tests-pc.yml` gelesen
    (die `--basetemp="..."`-Zeile beider Aufrufe, hosted und lokal) und mit Wegwerf-Werten fuer
    `RUNNER_TEMP`, `GITHUB_RUN_ID`, `GITHUB_RUN_ATTEMPT`, `TEIL` aufgeloest. Jeder andere
    PowerShell-Ausdruck im Wert ist ein Fehler (nichts wird geraten).
  - Beispiel 1 laeuft echt (nur Windows): ein Kindprozess haelt eine Datei im alten Ordner offen
    (Windows verweigert dann das Loeschen, WinError 32), danach faehrt ein echter Mini-pytest mit
    dem aufgeloesten Pfad. Gegenprobe im selben Test: mit dem festen alten Pfad bricht derselbe
    Lauf ab - so ist belegt, dass der Test den Fehler wirklich sieht. Mechanismus (gemessen):
    pytest loescht einen vorhandenen `--basetemp` beim ersten `tmp_path` (`_pytest/tmpdir.py`,
    `if basetemp.exists(): rm_rf(basetemp)`); Messung `_runtime/t2304/messung_w3.md`, Laeufe
    43792568559 und 43793933421.
  - Beispiel 2: zwei Teile bzw. zwei Versuche ergeben verschiedene Pfade; zwei echte Laeufe
    hintereinander auf demselben `RUNNER_TEMP` lassen den Ordner des ersten unberuehrt.
  - Beispiel 3: beide Aufrufe haben dieselbe Form; der feste Pfad ohne Lauf-Nummer steht in keinem.
  - Beispiel 4 (Verhalten): `_warteschlange_abwarten` laeuft mit nachgestelltem rotem
    Mergify-Check-Run (`conclusion: failure`), `gh`/`git` per monkeypatch auf Fixtures, kein Netz;
    erwartet: 'raus', `_pr_einreihen` nie aufgerufen, kein Kommentar, kein Rebase. Gegenprobe:
    der erlaubte Abbruch durch den eigenen Push loest genau ein Einreihen aus (der Aufbau sieht es).
    Zusaetzlich statisch: im Workflow keine Wiederholung (`--reruns`, `--only-rerun`, `rerunfailures`,
    Retry-Schritt; Kommentare zaehlen nicht - die Festlegung "keine Wiederholungen" steht dort);
    in `scripts/welle_merge.py` keine NEUE Neu-Einreihung. Das Bestehende bleibt erlaubt: das
    erste Einreihen in `pr_landen` und das einmalige Neu-Einreihen nach Abbruch durch den eigenen
    Push in `_warteschlange_abwarten` (`:694-711`, `MERGIFY_NEU_EINREIHEN_MAX = 1`). Die Pruefung
    erkennt nur Neues: genau diese zwei Aufrufstellen von `_pr_einreihen` und keine Merkmale des
    geparkten E2-Entwurfs (Log-Lesen auf INTERNALERROR/WinError, `WACKEL_NEU_EINREIHEN_MAX`).
    Eine dritte Aufrufstelle, die bei roten Tests neu einreihte, laesse die Zahl steigen.

Zeitgrenze: je Kind-pytest 120 s. Quelle: gemessen bei der Abfassung - ein Mini-pytest mit
`tmp_path` laeuft auf diesem PC in rund 1-3 s. Folge: ein Haenger endet als roter Test statt den
Lauf zu blockieren; der Deckel ist ein Vielfaches des gemessenen Werts.

Grenze von Beispiel 1: der Workflow selbst wird nicht ausgefuehrt (kein GitHub-Runner hier). Belegt
ist der Mechanismus: der aus `ks-tests-pc.yml` gelesene und aufgeloeste Pfad plus ein echter
pytest-Lauf gegen eine echte Sperre. Ob die Schritte auf dem Runner genau so laufen, zeigt erst
der echte Lauf.

Pruefung gegen eine andere Workflow-Datei (z. B. Kopie mit dem neuen Schema):
Umgebungsvariable `KS_T2304_WORKFLOW` auf deren Pfad setzen; Standard = der echte Workflow.
"""
from __future__ import annotations

import ast
import json
import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Das Fehlerbild (WinError 32 auf dem Temp-Ordner) entsteht nur im "
                         "Session-Start eines echten Kind-pytest gegen einen echten Sperr-Prozess; "
                         "eine Attrappe belegte diese Grenze nicht",
    zustaendig="ticket-2304",
)

ROOT = Path(__file__).resolve().parents[1]
SKRIPTE = ROOT / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

from start_hilfe import verborgen_kwargs  # noqa: E402

WORKFLOW = Path(os.environ.get("KS_T2304_WORKFLOW") or ROOT / ".github" / "workflows" / "ks-tests-pc.yml")
WELLE_MERGE = ROOT / "scripts" / "welle_merge.py"

PYTEST_S = 120
# Halte-Prozess: Bereit-Signal. WERT: 30 s. QUELLE: Python-Start plus ein `open()` dauert auf diesem
# PC unter 1 s (Messung beim Bau, siehe Bericht); 30 s ist ein Vielfaches. FOLGE: kommt kein Signal,
# wird der Kindprozess beendet und der Test faellt mit klarer Meldung durch - er haengt nie.
HALTER_BEREIT_S = 30
# Halte-Prozess: Ende nach dem Freigabe-Zeichen. WERT: 10 s. QUELLE: Prozessende nach `close()`
# braucht Millisekunden; 10 s Vielfaches. FOLGE: danach `kill()`, nie ein liegengebliebener Prozess.
HALTER_ENDE_S = 10

BEKANNT = ("RUNNER_TEMP", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "TEIL")
_BASETEMP = re.compile(r'--basetemp="([^"]*)"')
_VARIABLE = re.compile(r"\$\{env:(\w+)\}|\$env:(\w+)")


# ===========================================================================
# Werkzeuge
# ===========================================================================

def _testlauf_aufrufe() -> tuple:
    """(hosted, lokal): die zwei Teile des Schritts 'Testlauf (Bau-Auswahl)' - wie
    `tests/test_testlast_erfassung.py::test_workflow_nur_selfhosted_unveraenderter_hosted_aufruf`."""
    import yaml
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    schritt = next(s for s in workflow["jobs"]["ks-tests-teil"]["steps"]
                   if s.get("name") == "Testlauf (Bau-Auswahl)")
    run = schritt["run"]
    hosted, lokal = run[run.index("if ($env:WEG -ceq 'github')", run.index("$uhr =")):].split(
        "} else {")
    return hosted, lokal


def _basetemp_werte() -> dict:
    """Die rohe `--basetemp`-Zeichenkette je Aufruf; genau eine je Aufruf wird verlangt."""
    werte = {}
    for name, text in zip(("hosted", "lokal"), _testlauf_aufrufe()):
        treffer = _BASETEMP.findall(text)
        assert len(treffer) == 1, (
            "der %s-Aufruf muss genau einen --basetemp=\"...\" tragen, gefunden: %r"
            % (name, treffer))
        werte[name] = treffer[0]
    return werte


def _aufloesen(roh: str, umgebung: dict) -> str:
    """PowerShell-Pfad mit `$env:NAME` / `${env:NAME}` aufloesen; alles andere ist ein Fehler."""
    def ersetze(m):
        name = m.group(1) or m.group(2)
        assert name in BEKANNT, "unbekannte Variable %r in %r (bekannt: %r)" % (name, roh, BEKANNT)
        return umgebung[name]
    pfad = _VARIABLE.sub(ersetze, roh)
    assert "$" not in pfad, "nicht aufloesbarer PowerShell-Ausdruck in %r -> %r" % (roh, pfad)
    return pfad


def _umgebung(runner_temp: Path, lauf: str = "43800000001", versuch: str = "1",
              teil: str = "1") -> dict:
    return {"RUNNER_TEMP": str(runner_temp), "GITHUB_RUN_ID": lauf,
            "GITHUB_RUN_ATTEMPT": versuch, "TEIL": teil}


def _mini_pytest(arbeit: Path, basetemp: str, test_text: str) -> subprocess.CompletedProcess:
    """Ein echter pytest-Lauf auf einer Wegwerf-Testdatei mit dem gegebenen `--basetemp`."""
    arbeit.mkdir(parents=True, exist_ok=True)
    (arbeit / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    datei = arbeit / "test_mini.py"
    datei.write_text(test_text, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "pytest", str(datei), "-c", str(arbeit / "pytest.ini"),
         "--rootdir", str(arbeit), "-p", "no:cacheprovider", "--basetemp=" + basetemp, "-q"],
        cwd=str(arbeit), check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=PYTEST_S, env=env, **verborgen_kwargs())


MINI_GRUEN = "def test_mini(tmp_path):\n    assert tmp_path.is_dir()\n"

_HALTER_CODE = (
    "import sys\n"
    "f = open(sys.argv[1], 'w')\n"
    "print('bereit', flush=True)\n"
    "sys.stdin.readline()\n"
    "f.close()\n"
)


class _Halter:
    """Ein Kindprozess, der eine Datei offen haelt (Rest-Prozess wie auf dem Pruefrechner)."""

    def __init__(self, datei: Path):
        self.datei = datei

    def __enter__(self):
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            [sys.executable, "-c", _HALTER_CODE, str(self.datei)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, **verborgen_kwargs())
        antwort = queue.Queue()
        threading.Thread(target=lambda: antwort.put(self.proc.stdout.readline().strip()),
                         daemon=True).start()
        try:
            zeile = antwort.get(timeout=HALTER_BEREIT_S)
        except queue.Empty:
            self._beenden()
            pytest.fail("der Halte-Prozess meldete sich nicht innerhalb %d s" % HALTER_BEREIT_S)
        if zeile != "bereit":
            self._beenden()
            pytest.fail("der Halte-Prozess hat die Datei nicht geoeffnet: %r" % zeile)
        return self

    def _beenden(self):
        """Sicher beenden: kill + wait, Ströme schliessen; nie ein liegengebliebener Kindprozess."""
        try:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait(timeout=HALTER_ENDE_S)
        finally:
            for strom in (self.proc.stdin, self.proc.stdout):
                try:
                    strom.close()
                except OSError:
                    pass

    def __exit__(self, *exc):
        try:
            self.proc.stdin.write("\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=HALTER_ENDE_S)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            self._beenden()


def _ohne_kommentar(text: str) -> list:
    """Zeilen ohne reine Kommentarzeilen (YAML und PowerShell: Zeile beginnt mit `#`)."""
    return [z for z in text.splitlines() if not z.lstrip().startswith("#")]


# ===========================================================================
# Beispiel 1 - alter Ordner mit Rest-Prozess, neuer Lauf nimmt einen eigenen
# ===========================================================================


# ===========================================================================
# Beispiel 2 - Teile und Versuche stoeren sich nicht
# ===========================================================================


# Gleichzeitig-Test: Wartegrenze auf das Signal des anderen Teils. WERT: 60 s. QUELLE: ein
# Kind-pytest-Start dauert auf diesem PC wenige Sekunden; 60 s ist ein Vielfaches (unter PYTEST_S).
# FOLGE: kommt das Signal des anderen Teils nicht, scheitert der Kind-Test mit klarer Meldung -
# es gibt nie einen Lauf, der nur scheinbar gleichzeitig war, und nie einen Hänger.
UEBERLAPP_WARTE_S = 60

MINI_MARKE_UND_WARTEN = (
    "import time\n"
    "from pathlib import Path\n"
    "SIGNAL = Path({signal!r})\n"
    "def test_mini(tmp_path):\n"
    "    (tmp_path / 'marke.txt').write_text('da')\n"
    "    (SIGNAL / 'da_{teil}').write_text('da')\n"
    "    ende = time.monotonic() + {warte}\n"
    "    while not ((SIGNAL / 'da_1').exists() and (SIGNAL / 'da_2').exists()):\n"
    "        assert time.monotonic() < ende, 'der andere Teil war nie gleichzeitig da'\n"
    "        time.sleep(0.05)\n"
    "    assert (tmp_path / 'marke.txt').is_file()\n"
)


# ===========================================================================
# Beispiel 3 - beide Aufrufe, eine eindeutige Form
# ===========================================================================


# ===========================================================================
# Beispiel 4 - echte Assertion: nichts wird wiederholt, nichts neu eingereiht
# ===========================================================================


_KOPF = "a" * 40
_EIGENES_EINREIHEN = {"author": {"login": "hans"}, "body": "@mergifyio queue",
                      "createdAt": "2026-11-19T10:00:00Z"}


class _Ende(Exception):
    """Der nachgestellte Lauf wollte weiter warten (schlafen) statt zu enden."""


def _warteschlange_mit_fixtures(monkeypatch, kommentare, check_run) -> tuple:
    """`_warteschlange_abwarten` mit `gh`-Fixtures statt Netz; liefert (Ergebnis, einreihen, gh, git).

    `schlafen` wirft `_Ende`: ein Lauf, der nach dem Lesen weiter warten wuerde, faellt auf.
    """
    import welle_merge as wm

    gh_aufrufe, git_aufrufe, einreihen = [], [], []

    def gh_json(args, cwd, gh=None):
        # SYS-FIXDIENST-01 W2: nimmt den wartenden gh-Aufrufer als zusaetzliches
        # Positions-Argument an, ignoriert ihn; Pruefung unveraendert.
        gh_aufrufe.append(list(args))
        if args[:2] == ["pr", "view"]:
            return {"state": "OPEN", "mergeable": "MERGEABLE", "headRefOid": _KOPF,
                    "labels": [], "comments": kommentare}, ""
        if args[0] == "api" and "check-runs" in args[1]:
            return {"check_runs": [check_run]}, ""
        raise AssertionError("unerwarteter gh-Lesezugriff: %r" % (args,))

    def gh(args, cwd):
        gh_aufrufe.append(list(args))
        return subprocess.CompletedProcess(args, 0, json.dumps({}), "")

    def git(args, cwd=None):
        git_aufrufe.append(list(args))
        return subprocess.CompletedProcess(args, 0, "", "")

    def schlafen(sekunden):
        raise _Ende()

    def gh_bedingt(url, merker, gh=None, **kw):
        daten, grund = gh_json(["api", url], kw.get("cwd", "."), gh)
        return daten, True, grund

    monkeypatch.setattr(wm, "_gh_json", gh_json)
    monkeypatch.setattr(wm, "_gh_bedingt", gh_bedingt)
    monkeypatch.setattr(wm, "_gh", gh)
    monkeypatch.setattr(wm, "_git", git)
    # SYS-FIXDIENST-01 W2: nimmt den wartenden gh-Aufrufer als zusaetzliche
    # Positions-Argumente an, ignoriert sie; Pruefung unveraendert.
    monkeypatch.setattr(wm, "_pr_einreihen",
                        lambda repo, nummer, commit, *_: einreihen.append((nummer, commit)) or "")
    monkeypatch.setattr(wm, "_ls_remote_begrenzt",
                        lambda repo, zweig: pytest.fail("ls-remote darf hier nicht gelesen werden"))
    try:
        ergebnis = wm._warteschlange_abwarten(".", "7", _KOPF, takt=0.0, schlafen=schlafen,
                                              uhr=lambda: 0.0)
    except _Ende:
        ergebnis = ("wartet", "der Lauf wollte weiter warten")
    return ergebnis, einreihen, gh_aufrufe, git_aufrufe


@pytest.mark.parametrize("titel", ["Dequeued: required checks failed", "Merge queue: checks failed"])
def test_beispiel_4_roter_test_in_der_warteschlange_fliegt_raus_ohne_neu_einreihen(monkeypatch, titel):
    """Beispiel 4 (Verhalten): Mergify-Check-Run `failure` (roter Test) -> 'raus', kein Einreihen, kein Rebase."""
    rot = {"id": 1, "name": "Mergify Merge Queue", "status": "completed", "conclusion": "failure",
           "started_at": "2026-11-19T10:00:05Z", "completed_at": "2026-11-19T10:09:00Z",
           "output": {"title": titel, "summary": "The merge conditions failed: `ks-tests` fails"}}
    ergebnis, einreihen, gh_aufrufe, git_aufrufe = _warteschlange_mit_fixtures(
        monkeypatch, [_EIGENES_EINREIHEN], rot)
    assert ergebnis[0] == "raus", "roter Test muss den PR hinauswerfen, war: %r" % (ergebnis,)
    assert "ks-tests" in ergebnis[1], ergebnis
    assert einreihen == [], "bei rotem Test wurde neu eingereiht: %r" % (einreihen,)
    kommentare = [a for a in gh_aufrufe if a[:2] == ["pr", "comment"]]
    assert kommentare == [], "bei rotem Test wurde am PR kommentiert (Neu-Einreihen?): %r" % (kommentare,)
    wiederholt = [a for a in gh_aufrufe + git_aufrufe
                  if any(w in " ".join(a) for w in ("rebase", "update-branch", "rerun", "run rerun"))]
    assert wiederholt == [], "Rebase/Wiederholung bei rotem Test: %r" % (wiederholt,)


def test_beispiel_4_gegenprobe_abbruch_durch_eigenen_push_reiht_einmal_neu_ein(monkeypatch):
    """Gegenprobe: der Fixture-Weg SIEHT ein Einreihen - der erlaubte Fall (Abbruch durch eigenen Push)."""
    abbruch = {"author": {"login": "mergify[bot]"},
               "body": "The queue request has been cancelled: new commits were pushed",
               "createdAt": "2026-11-19T10:01:00Z"}
    neu = {"id": 2, "name": "Mergify Merge Queue", "status": "in_progress", "conclusion": None,
           "started_at": "2026-11-19T10:01:02Z", "output": {"title": "Queued", "summary": ""}}
    ergebnis, einreihen, _gh, _git = _warteschlange_mit_fixtures(
        monkeypatch, [_EIGENES_EINREIHEN, abbruch], neu)
    assert einreihen == [("7", _KOPF)], (
        "der erlaubte Fall muss genau einmal neu einreihen (sonst sieht der Test nichts): %r"
        % (einreihen,))


def test_beispiel_4_welle_merge_reiht_bei_roten_tests_nicht_neu_ein():
    """Beispiel 4: nur die zwei bestehenden Einreih-Stellen; kein E2-Entwurf (Log-Lesen, Wackel-Zaehler).

    Erlaubt bleibt, was heute da ist: erstes Einreihen in `pr_landen` und das einmalige
    Neu-Einreihen nach Abbruch durch den eigenen Push in `_warteschlange_abwarten`. Eine neue
    Aufrufstelle (etwa bei rotem Job) erhoeht die Zahl und macht den Test rot.
    """
    text = WELLE_MERGE.read_text(encoding="utf-8")
    baum = ast.parse(text)
    eltern = {}
    for knoten in ast.walk(baum):
        for kind in ast.iter_child_nodes(knoten):
            eltern[kind] = knoten

    def umschliessende_funktion(knoten):
        while knoten in eltern:
            knoten = eltern[knoten]
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return knoten.name
        return "<modul>"

    aufrufe = {}
    for knoten in ast.walk(baum):
        if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name)
                and knoten.func.id == "_pr_einreihen"):
            name = umschliessende_funktion(knoten)
            aufrufe[name] = aufrufe.get(name, 0) + 1
    assert aufrufe == {"_warteschlange_abwarten": 1, "pr_landen": 1}, (
        "neue Einreih-Stelle in welle_merge.py (erlaubt: erstes Einreihen und einmal nach "
        "Abbruch durch eigenen Push): %r" % (aufrufe,))
    assert re.search(r"^MERGIFY_NEU_EINREIHEN_MAX = 1$", text, re.M), (
        "das Neu-Einreihen nach Abbruch bleibt bei hoechstens 1")

    for merkmal in ("WACKEL_NEU_EINREIHEN_MAX", "WinError", "INTERNALERROR", "--log-failed"):
        assert merkmal not in text, (
            "Merkmal des geparkten E2-Entwurfs (Neu-Einreihen bei Aufraeumfehler) in "
            "welle_merge.py: %r" % merkmal)
