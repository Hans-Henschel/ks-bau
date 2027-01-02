"""SYS-GRAPH-PFLEGE-01 E13 - Beispiel-Tests: Rundenbriefe laufen durch `brief_preflight`.

Geprüft wird das Verhalten von `build_node` (zweite Bau-Runde), nicht ein
Hilfsname. Festgelegte Schnittstelle (Mindestvertrag, der Bauer ist sonst frei):
  * der Self-Check wird über `subprocess.run` (also `graph.subprocess.run`)
    aufgerufen, mit einem argv, das `brief_preflight` und `self-check` nennt,
    `--brief-file <abgeleitete Rundenbrief-Datei>`, `--welle-id <state.welle_id>`
    und `--set-id <state.set_id>`;
  * seine Ausgabe landet im Lauf-Log (stdout oder stderr des Prozesses);
  * bei Exit 2 (und 3) des Self-Checks wirft `build_node` eine `RuntimeError`,
    deren Text den Wortlaut der Prüfung trägt (mindestens „Harte Regeln“,
    „Bericht-Format“); keine normale Rückkehr, `build.py` wird nicht gestartet,
    und der Wortlaut steht zusätzlich im Lauf-Log.
Der Self-Check selbst läuft in Beispiel 2 und 3 echt (kein Netz, kein Modell),
und zwar ortsunabhängig: als Kindprozess in einem Wegwerf-Ticket-Ordner
(`<tmp>/haupt.worktrees/2231/`, echtes Git, Plan-Papier und
diese Testdatei als Kopie), den die Weg-Weiche (Punkt 19) als Ticket-Ordner
erkennt. Damit hängt der Test weder vom Ort des Repos noch von der CI ab.
Setzt der Graph selbst `--repo-root`/`--plan-papier`, überschreibt die Test-Hülle
beide Werte für den echten Kindprozess mit dem Wegwerf-Ticket-Ordner; der Graph
darf `--repo-root` also nicht auf das echte Repo zwingen wollen, ohne dass der
Test das ersetzt, und der Test bleibt ortsunabhängig.
"""
import os
import shutil
import subprocess
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import gate_vorflug as gv  # noqa: E402
import graph_prototype_w_graph2 as g  # noqa: E402
import set_schalter  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Self-Check laeuft echt als Kindprozess (brief_preflight.py) in einem "
                         "Wegwerf-Ticket-Ordner mit echtem Git, das Beispiel misst genau dessen Exit-Code",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

_REAL_RUN = subprocess.run
# Testdaten statt echtem Plan-Papier: eigener Plan in der Ablage des Wegwerf-Ticket-Ordners.
_PLAN = _REL_VORHABEN + "/bau-system/9013-e13-probe/BAUPLAN_E13_PROBE.md"
# Die drei abgenommenen E13-Beispiele woertlich (Eingabe des Tests, nicht aus einem Lauf gewonnen).
_BEISPIELE = (
    "1. **Gegeben** ein Graph-Lauf in der zweiten Bau-Runde, **wenn** der Graph den Rundenbrief abgeleitet hat und bevor er baut, **dann** ruft er `brief_preflight.py self-check` auf diesem Rundenbrief auf, und die Ausgabe der Prüfung steht im Lauf-Log.",
    "2. **Gegeben** ein Rundenbrief ohne die Abschnitte `Harte Regeln` und `Bericht-Format`, **wenn** der Graph ihn prüft, **dann** endet der Lauf an diesem Schritt mit einem benannten Block (Exit 2 der Prüfung, Wortlaut im Log) und `build.py` wird nicht gestartet.",
    "3. **Gegeben** ein normaler Rundenbrief mit allen Pflicht-Abschnitten (auch mit nummerierten Mängelzeilen), **wenn** der Self-Check ihn prüft, **dann** besteht er (Exit 0), und der Graph baut weiter.",
)
_TEST_REL = "tests/test_graph_e13_rundenbrief_preflight.py"
_WELLE = "TEST-E13"
_SET = "ticket-9013"
# Zeitgrenze je echtem Kindprozess (H6): Self-Check und git brauchen je wenige
# Sekunden; 120 s ist der großzügige Deckel gegen einen hängenden Prozess.
_ZEITGRENZE_S = 120

_VOLLER_AUFTRAG = (
    "Helfer-Lauf: Bevor du antwortest, lies regeln/_wegweiser/gilt-immer.md und den "
    "Wegweiser deiner Lage in regeln/_wegweiser/ (Kern-Abschnitt Gedaechtnis) und "
    "daraus die Regel-Datei.\n\n"
    "## Auftrag\nBau bitte X.\n\n"
    "Rechnerlast/Zeit: entfällt, weil synthetischer Brief ohne Rechenlauf\n"
    "Testliste: entfällt, weil synthetischer Brief fuer den Graph-Test\n"
    "Testgrenzen: fängt Brief-Weitergabe / fängt nicht Produktverhalten\n"
    "## CWD-Konvention\nCWD = Ticket-Ordner.\n\n"
    "## Konzept-Zitate\nkeine\n\n"
    "## Harte Regeln\n- nichts sonst aendern\n\n"
    "## Bericht-Format\nKurz.\n\n"
    "Nicht belegt: keine neuen fachlichen Belege im Testbrief\n"
    "Nächstliegender vorhandener Test: entfällt, weil kein neuer Test im Brief\n"
    "Beispiele: entfällt, weil dieser Auftrag die Beispiele erst schreibt; "
    "ihre Abnahme folgt danach.\n")

_OHNE_PFLICHT = "## Auftrag\nBau bitte X.\n\n## CWD-Konvention\nCWD = Ticket-Ordner.\n"

_MAENGEL = ("1. Zeile 41: Zaehler laeuft rueckwaerts.\n"
            "2. Zeile 77: Test fehlt.\n3. Zeile 90: Name falsch.")


def _plan_papier(ordner):
    """Minimales Plan-Papier mit abgenommenem Beispiel-Block; die Pruefziffern werden gegen die
    Testdatei im Wegwerf-Ordner gerechnet (Eingabe-Aufbau)."""
    datei_ziffer, abweichung = gv._beispiel_test_datei_ziffer(_TEST_REL, str(ordner))
    assert abweichung is None, abweichung
    block = "\n".join(("**Beispiele zur Abnahme:**", *_BEISPIELE,
                       "**Test:** %s · Prüfziffer %s" % (_TEST_REL, datei_ziffer)))
    kopf = "# BAUPLAN — E13-Probe\n\n**E13 · Rundenbriefe pruefen** (Ticket #2231).\n"
    [gelesen] = gv.beispiel_bloecke(kopf + block + "\n", str(ordner))
    return (kopf + block + "\n**Abnahme:** Sitzung 2026-12-03 · Halte-Tafel beispiele=aus · "
            "Zeile 1 · Prüfziffer %s\n" % gelesen["abnahme_ziffer"])


def _normaler_auftrag():
    """Ein „normaler“ Brief dieser Welle: alle Pflicht-Abschnitte plus der echte
    Beispiel-Block (statt der Ausnahmezeile „Beispiele: entfällt“)."""
    kopf = _VOLLER_AUFTRAG.split("Beispiele: entfällt")[0]
    return (kopf + "### Beispiele (schreibgeschützt)\n" + "\n".join(_BEISPIELE)
            + "\nDiese Beispiele: nicht ändern; nicht erfüllbar → abbrechen und melden.\n")


def _git(cwd, *args):
    """git nie interaktiv (conftest setzt die Umgebung), mit Zeitgrenze (H6)."""
    return _REAL_RUN(
        ["git", "-c", "user.name=E13 Test", "-c", "user.email=e13@test.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, timeout=_ZEITGRENZE_S, check=True)


@pytest.fixture
def ticket_ordner(tmp_path, monkeypatch):
    """Wegwerf-Ticket-Ordner mit echtem Git: Plan-Papier und diese Testdatei als Kopie
    (die Prüfziffer des Plans rechnet die Datei im Repo-Ordner). Das Ticket-Dach
    wird auf den Wegwerf-Ort gesetzt, egal wo das echte Repo liegt."""
    dach = tmp_path / "haupt.worktrees"
    ordner = dach / "2231"
    monkeypatch.setattr(set_schalter, "TICKET_DACH", dach.as_posix().lower() + "/")
    # Der Self-Check läuft als echter Kindprozess und kennt das Wegwerf-Dach sonst nicht.
    monkeypatch.setenv("E13_DACH", dach.as_posix().lower() + "/")
    (ordner / os.path.dirname(_PLAN)).mkdir(parents=True)
    (ordner / "tests").mkdir()
    shutil.copyfile(os.path.abspath(__file__), str(ordner / _TEST_REL))
    (ordner / _PLAN).write_text(_plan_papier(ordner), encoding="utf-8", newline="\n")
    _git(ordner, "init", "-q", "-b", "main")
    _git(ordner, "add", "-A")
    _git(ordner, "commit", "-q", "-m", "basis")
    _git(ordner, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(ordner, "checkout", "-q", "-b", "ticket/2231-e13-test")
    (ordner / "arbeit.txt").write_text("ticket\n", encoding="utf-8")
    _git(ordner, "add", "-A")
    _git(ordner, "commit", "-q", "-m", "ticket")
    return str(ordner).replace("\\", "/")


def _state(tmp_path, auftrag_text):
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text(auftrag_text, encoding="utf-8")
    return {
        "welle_id": _WELLE, "set_id": _SET,
        "build_cli": "opencode", "build_model": "m",
        "build_task_file": str(auftrag), "build_out_dir": str(tmp_path / "out"),
        "letzte_quelle": "pruefung",
        "pruefen_report": {"exit_code": 2, "findings": [{
            "cli": "opencode", "model": "m", "verdict": "NO-GO", "blockers": [],
            "raw_output": _MAENGEL}]},
        "e2_rueckkanal_scharf": True, "e2_maengel": [], "e2_task_file": None,
    }


def _ist_preflight(cmd):
    teile = [str(t) for t in cmd]
    return any("brief_preflight" in t for t in teile) and "self-check" in teile


def _wert(cmd, flag):
    teile = [str(t) for t in cmd]
    return teile[teile.index(flag) + 1] if flag in teile else None


def _setze_flag(argv, flag, wert):
    """Flag mit Wert setzen; ein vom Graphen gesetzter Wert wird ersetzt (Ortsunabhängigkeit)."""
    if flag in argv:
        argv = list(argv)
        argv[argv.index(flag) + 1] = wert
        return argv
    return argv + [flag, wert]


_KIND_VORSPANN = (
    "import os, runpy, sys; "
    "sys.argv = sys.argv[1:]; "
    "sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0]))); "
    "import set_schalter; "
    "set_schalter.TICKET_DACH = os.environ['E13_DACH']; "
    "runpy.run_path(sys.argv[0], run_name='__main__')"
)


class _Lauf:
    """Ersetzt `subprocess.run`: build.py wird nur aufgezeichnet, der Self-Check
    entweder durch eine Attrappe (stub) oder echt (ordner=Ticket-Ordner) beantwortet.
    Der echte Self-Check läuft als Kindprozess im Wegwerf-Ticket-Ordner (cwd,
    `--repo-root`, `--plan-papier` ergänzt), mit Zeitgrenze (H6); der aufgezeichnete
    argv bleibt der des Graphen."""

    def __init__(self, stub=None, ordner=None):
        self.cmds = []
        self.stub = stub
        self.ordner = ordner
        self.echt = []          # echte Ergebnisse des Self-Check-Kindprozesses

    def __call__(self, cmd, **kw):
        self.cmds.append([str(t) for t in cmd])
        if _ist_preflight(cmd):
            if self.stub is not None:
                return self.stub
            argv = [str(t) for t in cmd]
            argv = _setze_flag(argv, "--repo-root", self.ordner)
            argv = _setze_flag(argv, "--plan-papier", _PLAN)
            idx = next(i for i, t in enumerate(argv) if "brief_preflight" in t)
            argv = argv[:idx] + ["-c", _KIND_VORSPANN] + argv[idx:]
            kw = dict(kw, cwd=self.ordner)
            kw.setdefault("timeout", _ZEITGRENZE_S)
            kw.setdefault("stdin", subprocess.DEVNULL)
            res = _REAL_RUN(argv, **kw)
            self.echt.append(res)
            return res

        class R:
            returncode = 0
            stdout = ""
            stderr = ""
        return R()

    @property
    def preflight(self):
        return [c for c in self.cmds if _ist_preflight(c)]

    @property
    def build(self):
        return [c for c in self.cmds
                if not _ist_preflight(c) and any(t.endswith("build.py") for t in c)]


class _Stub:
    returncode = 0
    stdout = "[self-check] E13-STUB-AUSGABE ⇒ exit 0\n"
    stderr = ""


def _build(monkeypatch, state, lauf):
    monkeypatch.setattr(g.subprocess, "run", lauf)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    return g.build_node(state)


# --- Beispiel 1 -------------------------------------------------------------
def test_beispiel_1_zweite_runde_ruft_self_check_auf_dem_rundenbrief(
        tmp_path, monkeypatch, capfd):
    state = _state(tmp_path, _VOLLER_AUFTRAG)
    lauf = _Lauf(stub=_Stub())
    updates = _build(monkeypatch, state, lauf)

    rundenbrief = updates.get("e2_task_file")
    assert rundenbrief and rundenbrief != state["build_task_file"]
    assert len(lauf.preflight) == 1, lauf.cmds
    cmd = lauf.preflight[0]
    assert _wert(cmd, "--brief-file") == rundenbrief
    assert _wert(cmd, "--welle-id") == _WELLE
    assert _wert(cmd, "--set-id") == _SET
    # Reihenfolge: erst Self-Check, dann der Bau.
    assert lauf.build, "Bei Exit 0 muss gebaut werden"
    assert lauf.cmds.index(cmd) < lauf.cmds.index(lauf.build[0])
    # Die Ausgabe des Self-Checks steht im Lauf-Log.
    log = capfd.readouterr()
    assert "E13-STUB-AUSGABE" in log.out + log.err


# --- Beispiel 2 -------------------------------------------------------------
def test_beispiel_2_rundenbrief_ohne_pflicht_sektionen_blockiert_benannt(
        tmp_path, monkeypatch, capfd, ticket_ordner):
    state = _state(tmp_path, _OHNE_PFLICHT)
    lauf = _Lauf(ordner=ticket_ordner)          # Self-Check echt, ortsunabhängig
    with pytest.raises(RuntimeError) as ei:     # der Lauf endet an diesem Schritt
        _build(monkeypatch, state, lauf)
    log = capfd.readouterr()

    assert lauf.preflight, "Der Self-Check wurde nicht aufgerufen: %r" % lauf.cmds
    # Der echte Prüfprozess endete mit Exit 2 (nicht 3 = Brief nicht lesbar, nicht 0).
    assert [r.returncode for r in lauf.echt] == [2], [
        (r.returncode, r.stdout, r.stderr) for r in lauf.echt]
    assert not lauf.build, "build.py darf bei Exit 2 nicht starten: %r" % lauf.build
    # Der Wortlaut der Prüfung steht im Lauf-Log (nicht nur in Ausnahme/Rückgabe).
    lauf_log = log.out + log.err
    assert "Harte Regeln" in lauf_log and "Bericht-Format" in lauf_log, (lauf_log, ei.value)
    # ... und im Text der Ausnahme (benannter Block).
    meldung = str(ei.value)
    assert "Harte Regeln" in meldung and "Bericht-Format" in meldung, meldung
    assert "self-check" in lauf_log or "brief_preflight" in lauf_log, lauf_log


# --- Beispiel 3 -------------------------------------------------------------
def test_beispiel_3_normaler_rundenbrief_besteht_den_self_check_und_baut(
        tmp_path, monkeypatch, capfd, ticket_ordner):
    """Normaler Brief dieser Welle (Pflicht-Abschnitte, echter Beispiel-Block, dazu die
    nummerierten Mängelzeilen des Rundenbriefs): der echte Self-Check (mit
    `--plan-papier` auf den Plan) besteht mit Exit 0, danach startet build.py."""
    state = _state(tmp_path, _normaler_auftrag())
    lauf = _Lauf(ordner=ticket_ordner)
    updates = _build(monkeypatch, state, lauf)
    log = capfd.readouterr()

    rundenbrief = updates.get("e2_task_file")
    assert rundenbrief and rundenbrief != state["build_task_file"]
    text = open(rundenbrief, encoding="utf-8").read()
    assert "Zeile 41: Zaehler laeuft rueckwaerts." in text, text
    assert "### Beispiele (schreibgeschützt)" in text, text
    assert len(lauf.echt) == 1, lauf.cmds
    res = lauf.echt[0]
    assert res.returncode == 0, (res.stdout, res.stderr, log.out, log.err)
    assert _wert(lauf.preflight[0], "--brief-file") == rundenbrief
    # Der Graph baut weiter: build.py nach dem Self-Check.
    assert lauf.build, "Nach bestandenem Self-Check muss gebaut werden: %r" % lauf.cmds
    assert lauf.cmds.index(lauf.preflight[0]) < lauf.cmds.index(lauf.build[0])
    ausgabe = (res.stdout or "") + (res.stderr or "") + log.out + log.err
    assert "0 Block" in ausgabe, ausgabe
