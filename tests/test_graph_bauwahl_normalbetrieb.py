"""W-KONT-GRAPH-S2-BAU-1 — der Bau-Wechsel laeuft ueber den Normalbetrieb.

Deckt die Graph-Seite der Abnahme K2/K3/K4/K5/K8/R3 aus
BAUPLAN_SYS-KONTINGENT-ROBUST-01 (h)/(i) ab:
- der ERSTE Bau bleibt fest (argv byte-gleich, kein --wahl-bericht);
- ein Bau-Wechsel geht als `build.py --modellwahl bauer --bau-ausschluss
  ART=CLI:MODELL --wahl-bericht PFAD` an build.py — Art "modell" fuer
  BAU_FEHLER/TEST_ROT/PRUEF_NO_GO (Stufe 2), Art "konto" fuer BAU_KONTINGENT;
- das gezogene Paar reist (Override + pruefen_node --bau-modell) und der
  ZWEITE Ausfall schliesst das GEZOGENE Paar aus, nicht das Start-Modell;
- zwei Wechsel sind zwei --modellwahl-Aufrufe (der feste Erstbau ist kein
  Zug) und ein Wechsel wegen leeren Kontos erhoeh modell_wechsel NICHT;
- "kein_modell_frei" endet terminal (BAU_KEIN_MODELL), ohne weiteren Bau,
  ohne Zaehler, mit GENAU EINEM proposals-Eintrag und eigenem Text;
- leere Konten zaehlen NICHT gegen die Gesamt-Notbremse
  (max_versuche_gesamt=6, Ruecknahme von Entscheidung 6 A): der Lauf endet
  nur durch echte Pannen; nach Kontingent-Wechseln fuehrt ein erster roter
  Test NICHT zum Abbruch (Gegencheck R3);
- Fassung F4 (W-KONT-BAUSCHLEIFE-1): ein fester Erstbau mit Exit 7 ->
  BAU_KONTINGENT und genau EIN --modellwahl-Aufruf, auch wenn der Erstbau
  schon Dateien geschrieben hat (kein Sonderweg); ein --modellwahl-Aufruf
  mit Exit 7 ist ein Vertragsbruch (RuntimeError) — build.py zieht bei
  leerem Konto selbst weiter;
- der Wahl-Bericht ist ein Wegwerf-Artefakt je Lauf: Karten-Drift bleibt
  BAU_FEHLER, ein Vertragsbruch (Exit 0 ohne Bericht, unlesbar) ist LAUT; die
  Wahl-Lage reist nur, wenn der Lauf sie anfasst — fester Bau ohne alte Lage
  gibt `bau_wahl_lage` NICHT zurueck (byte-gleich, Bestands-Vertrag), mit
  alter Lage im Zustand setzt er sie auf None (sonst liese classify den
  alten Wert).

Muster/Helfer aus tests/test_graph_prototype_w_graph2.py; Wegwerf-main_root
und _append_proposal-Naht — nie die echte Sperrliste, kein echter
Unterprozess, kein Modell-Lauf.
"""
import json
import os
import subprocess
import sys
from unittest.mock import patch

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import build  # noqa: E402  (nur der Test importiert build — der Graph nicht)
import eskalation  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402


# ---------------------------------------------------------------------------
# Helfer (Muster: tests/test_graph_prototype_w_graph2.py)
# ---------------------------------------------------------------------------

class _Fertig:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr



def _lauf_mit_bindet(**state_over):
    """gp.run bis zum Ende; jeder Audit-Halt (E2 #2221) wird mit `bindet`
    beantwortet — das heutige Verhalten "NO-GO geht zurueck an den Bauer"."""
    final = gp.run(_state(**state_over))
    for _ in range(12):
        if not final.get("__interrupt__"):
            break
        final = gp.run(_state(**state_over), fortsetzen="bindet")
    return final

def _gezogen(cli="opencode", model="rotation-modell"):
    """Der Bericht, den build.py nach einer erfolgreichen Wahl schreibt."""
    return {gp.WAHL_BERICHT_FELD_WAHL: gp.WAHL_GEZOGEN,
            gp.WAHL_BERICHT_FELD_CLI: cli,
            gp.WAHL_BERICHT_FELD_MODEL: model}


def _kein_modell_frei():
    return {gp.WAHL_BERICHT_FELD_WAHL:
            eskalation.BAU_WAHL_KEIN_MODELL_FREI}


def _state(**over):
    st = {
        "welle_id": "TEST-bauwahl-normal",
        "set_id": "ticket-9001",
        "build_cli": "opencode",
        "build_model": "start-modell",
        "build_task_file": "task.md",
        "build_out_dir": "out",
        "build_returncode": None,
        "test_path": "tests/some_test.py",
        "test_returncode": None,
        "test_commit_sha": None,
        "native": "claude",
        "prompt_file": "prompt.md",
        "pruefen_returncode": None,
        "pruefen_verdict": None,
        "stufe": 0,
        "versuche_inhalt": 0,
        "versuche_infra": 0,
        "versuche_stale": 0,
        "versuche_kontingent": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": [],
        "pruefer_override": [],
        "wechsel_vermerk": [],
        "effort_override": [],
        "bau_modell_override": None,
        "bau_cli_override": None,
        "bau_wahl_lage": None,
        "bau_wechsel_ausschluss": None,
        "pruefen_report": None,
        "eskalation_log": [],
        "abbruch_grund": None,
        "lauf_start_ts": None,
        "eskalation_aktiv": True,
        "letzte_quelle": "",
        "naechstes_ziel": "",
        "test_gate_ok": None,
        "test_output_tail": [],
        "main_root": None,
    }
    st.update(over)
    return st


@pytest.fixture(autouse=True)
def _lauf_umgebung(monkeypatch, tmp_path_factory):
    """Wegwerf-Hauptordner + Determinismus: kein echter Unterprozess-Inhalt
    zaehlt, keine echte Policy-Datei, kein git, keine echte Sperrliste."""
    root = tmp_path_factory.mktemp("wegwurf-hauptordner-bauwahl")
    monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(root))
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd=None: "deadbeef")
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    return str(root)


def _lauf(bau, test=None, pruef=None):
    """Attrappen-Lauf: `bau`/`test`/`pruef` je Unterprozess-Aufruf einer.

    bau-Eintrag: dict(rc=..., bericht=dict|None, stdout=""). Ist "bericht"
    gesetzt, schreibt die Attrappe ihn in die Datei, die der Aufruf per
    --wahl-bericht nennt — genau der build.py-Vertrag (Bericht nach der Wahl,
    VOR dem Modell-Lauf). test-Eintrag: pytest-Exitcode (int) oder dict
    (rc=..., stdout=...) — der stdout landet im test_output_tail (Zutat des
    TEST_ROT-Fingerabdrucks, um Runden unterscheidbar zu halten). pruef-
    Eintrag: (exitcode, stdout) des Gegenchecks. Erschoepfte Listen liefern
    Gruen/leer.
    """
    aufrufe = {"bau": [], "pruef": []}
    bau_schritte = list(bau)
    test_schritte = list(test or [])
    pruef_schritte = list(pruef or [])

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        if str(gp.BUILD_SCRIPT) in cmd:
            aufrufe["bau"].append(list(cmd))
            schritt = bau_schritte.pop(0) if bau_schritte else {"rc": 0}
            bericht = schritt.get("bericht")
            if bericht is not None:
                pfad = cmd[cmd.index("--wahl-bericht") + 1]
                with open(pfad, "w", encoding="utf-8") as datei:
                    json.dump(bericht, datei)
            return _Fertig(schritt.get("rc", 0), schritt.get("stdout", ""))
        if str(gp.GEGENCHECK_SCRIPT) in cmd:
            aufrufe["pruef"].append(list(cmd))
            rc, stdout = (pruef_schritte.pop(0) if pruef_schritte else (0, ""))
            return _Fertig(rc, stdout)
        schritt = test_schritte.pop(0) if test_schritte else 0
        if isinstance(schritt, dict):
            return _Fertig(schritt.get("rc", 0), schritt.get("stdout", ""))
        return _Fertig(schritt)

    return aufrufe, fake_run


_GO_STDOUT = json.dumps({"native": "claude", "findings": [],
                         "exit_verdict": "GO"})


def _no_go_stdout(blocker="1. immer derselbe Blocker"):
    return json.dumps({"native": "claude", "findings": [
        {"cli": "opencode", "model": "m", "verdict": "NO-GO",
         "blockers": [blocker]}],
        "exit_verdict": "NO-GO"})


# ---------------------------------------------------------------------------
# Keine frei getippten Doppel: jeder Name ist per Gleichheit an build.py
# gebunden (der Graph importiert build bewusst nicht — nur dieser Test tut es).
# ---------------------------------------------------------------------------

def test_wahl_bericht_namen_sind_die_build_konstanten():
    assert gp.WAHL_GEZOGEN == build.WAHL_GEZOGEN
    assert gp.WAHL_BERICHT_FELD_WAHL == build.WAHL_BERICHT_FELD_WAHL
    assert gp.WAHL_BERICHT_FELD_CLI == build.WAHL_BERICHT_FELD_CLI
    assert gp.WAHL_BERICHT_FELD_MODEL == build.WAHL_BERICHT_FELD_MODEL
    assert eskalation.BAU_WAHL_KEIN_MODELL_FREI == build.WAHL_KEIN_MODELL_FREI
    assert eskalation.BAU_AUSSCHLUSS_ART_MODELL == build.AUSSCHLUSS_ART_MODELL
    assert eskalation.BAU_AUSSCHLUSS_ART_KONTO == build.AUSSCHLUSS_ART_KONTO
    assert eskalation.BAU_EX_RUN_ERROR == build.EX_RUN_ERROR
    # W-KONT-BAUSCHLEIFE-1: der Graph vergleicht den Bau-Exit 7 gegen diesen
    # Namen statt gegen build.EX_KONTINGENT (er importiert build nicht).
    assert eskalation.BAU_EX_KONTINGENT == build.EX_KONTINGENT


def test_recursion_limit_bleibt_97():
    """Der neue Zaehler aendert NICHTS an der Bibliotheks-Notbremse (Bauplan (h)
    „Was weiter zaehlt"). W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: `commit_node` macht aus
    dem Faktor 5 eine 6, aus 85 wird 97."""
    assert gp.recursion_limit() == 97


# ---------------------------------------------------------------------------
# K4 — der erste Bau bleibt fest; der Wechsel-Bau laeuft ueber den
# Normalbetrieb, je Lage mit ihrer Ausschluss-Art.
# ---------------------------------------------------------------------------

_FESTE_ARGV = [
    sys.executable,
    str(gp.BUILD_SCRIPT),
    "--cli",
    "opencode",
    "--model",
    "start-modell",
    "--task-file",
    "task.md",
    "--out-dir",
    "out",
    "--welle-id",
    "TEST-bauwahl-normal",
    "--set-id",
    "ticket-9001",
]


def test_erster_bau_ist_fest_byte_gleich_ohne_wahl_bericht():
    aufrufe, fake_run = _lauf([{"rc": 0}])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())
    assert final["abbruch_grund"] is None
    assert len(aufrufe["bau"]) == 1
    assert aufrufe["bau"][0] == _FESTE_ARGV          # byte-gleich
    assert "--wahl-bericht" not in aufrufe["bau"][0]
    assert "--modellwahl" not in aufrufe["bau"][0]
    # ... und die Wahl-Lage bleibt None (kein Wechsel, keine alte Lage).
    assert final["bau_wahl_lage"] is None


@pytest.mark.parametrize("situation,bau,test,pruef", [
    ("BAU_FEHLER",
     [{"rc": 1}, {"rc": 1}, {"rc": 0, "bericht": _gezogen()}],
     [0, 0, 0],
     [(0, _GO_STDOUT)]),
    ("TEST_ROT",
     [{"rc": 0}, {"rc": 0}, {"rc": 0, "bericht": _gezogen()}],
     [1, 1, 0],
     [(0, _GO_STDOUT)]),
    ("PRUEF_NO_GO",
     [{"rc": 0}, {"rc": 0}, {"rc": 0, "bericht": _gezogen()}],
     [0, 0, 0],
     [(2, _no_go_stdout()), (2, _no_go_stdout()), (0, _GO_STDOUT)]),
])
def test_k4_wechsel_bau_traegt_modellwahl_und_ausschluss_art_modell(
        situation, bau, test, pruef):
    aufrufe, fake_run = _lauf(bau, test=test, pruef=pruef)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = _lauf_mit_bindet()

    assert final["abbruch_grund"] is None
    wechsel_bau = aufrufe["bau"][2]
    assert "--modellwahl" in wechsel_bau
    assert wechsel_bau[wechsel_bau.index("--modellwahl") + 1] == "bauer"
    assert "--cli" not in wechsel_bau and "--model" not in wechsel_bau
    assert wechsel_bau[wechsel_bau.index("--bau-ausschluss") + 1] == \
        "modell=opencode:start-modell"
    assert "--wahl-bericht" in wechsel_bau
    # Das gezogene Paar reist: pruefen_node reicht --bau-modell mit dem
    # GEZOGENEN Modell (die Overrides selbst leer der Gruen-Abschluss —
    # deren node-level Vertrag steht im Test darunter).
    assert final["bau_wahl_lage"] == "gezogen"
    assert final["bau_wechsel_ausschluss"] is None     # verbraucht
    assert aufrufe["pruef"][-1][
        aufrufe["pruef"][-1].index("--bau-modell") + 1] == "rotation-modell"


def test_gezogenes_paar_landet_im_override_auch_bei_scheitern():
    """build_node-Vertrag: `gezogen` setzt bau_cli_override/bau_modell_override
    auf das gezogene Paar — AUCH wenn der Bau-Lauf danach scheiterte (der
    Bericht entsteht vor dem Modell-Lauf)."""
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(list(cmd))
        if "--wahl-bericht" in cmd:
            pfad = cmd[cmd.index("--wahl-bericht") + 1]
            with open(pfad, "w", encoding="utf-8") as datei:
                json.dump(_gezogen(), datei)
        return _Fertig(1)          # der Modell-Lauf scheitert NACH der Wahl

    with patch.object(subprocess, "run", side_effect=fake_run):
        updates = gp.build_node(_state(bau_wechsel_ausschluss={
            "art": "modell", "cli": "opencode", "model": "start-modell"}))
    assert updates["bau_cli_override"] == "opencode"
    assert updates["bau_modell_override"] == "rotation-modell"
    assert updates["bau_wahl_lage"] == "gezogen"
    assert updates["bau_wechsel_ausschluss"] is None
    assert calls[0][calls[0].index("--bau-ausschluss") + 1] == \
        "modell=opencode:start-modell"


def test_k4_bau_kontingent_wechselt_mit_art_konto_ohne_modell_wechsel():
    aufrufe, fake_run = _lauf(
        [{"rc": 7}, {"rc": 0, "bericht": _gezogen()}],
        test=[0, 0], pruef=[(0, _GO_STDOUT)])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())

    assert final["abbruch_grund"] is None
    wechsel_bau = aufrufe["bau"][1]
    assert wechsel_bau[wechsel_bau.index("--bau-ausschluss") + 1] == \
        "konto=opencode:start-modell"
    assert "--modellwahl" in wechsel_bau
    assert "--cli" not in wechsel_bau and "--model" not in wechsel_bau
    # Grenze B3: ein Wechsel wegen LEEREM Konto ist kein Inhalts-Wechsel.
    assert final["versuche_kontingent"] == 1
    assert final["modell_wechsel"] == 0
    assert final["stufe"] == 0


def test_zweiter_ausfall_schliesst_das_gezogene_paar_aus():
    """K4-Fortsetzung: nach gezogenem rotation-modell schliesst der NEUE
    Ausschluss das GEZOGENE Paar aus, nicht mehr das Start-Modell. Der
    Wechsel-Bau selbst faellt danach mit einem ANDEREN Fehler (neuer
    Fingerabdruck, Stufe bleibt 2) — der zweite Wechsel greift."""
    aufrufe, fake_run = _lauf(
        [{"rc": 1, "stdout": "FEHLER: A\n"},
         {"rc": 1, "stdout": "FEHLER: A\n"},
         {"rc": 1, "stdout": "FEHLER: B\n", "bericht": _gezogen()},
         # E11: ein echter Wechsel zieht ein ANDERES Paar (dasselbe Paar
         # wieder ist kein Wechsel, sondern BAU_KEIN_MODELL).
         {"rc": 1, "stdout": "FEHLER: B\n",
          "bericht": _gezogen(model="rotation-modell-2")}],
        test=[0] * 4, pruef=[(0, _GO_STDOUT)] * 4)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state(e1_bau_ausgabe_scharf=True))

    assert final["abbruch_grund"]      # dritter identischer B-Fehler -> Stufe 3
    assert "max_stufen=2" in final["abbruch_grund"]
    zweiter_wechsel = aufrufe["bau"][3]
    assert "--modellwahl" in zweiter_wechsel
    assert zweiter_wechsel[zweiter_wechsel.index("--bau-ausschluss") + 1] == \
        "modell=opencode:rotation-modell"


def test_k5_zwei_wechsel_sind_zwei_modellwahl_aufrufe():
    """Der feste Erstbau ist kein Zug: jeder Kontingent-Wechsel ist EIN
    eigener --modellwahl-Aufruf. Seit W-KONT-BAUSCHLEIFE-1 kehrt ein
    Wechsel-Aufruf nicht mehr mit Exit 7 zurueck (das Werkzeug zieht selbst)
    — eine Kontingent-Runde ist daher fester Bau (Exit 7, unveraendert) plus
    genau EIN Aufruf mit Erfolg; der Ausschluss folgt dem GEZOGENEN Paar
    (die Reihum-Wirkung selbst belegt tests/test_build.py)."""
    aufrufe, fake_run = _lauf(
        [{"rc": 7},
         {"rc": 0, "bericht": _gezogen(model="rotation-modell")},
         {"rc": 7},
         {"rc": 0, "bericht": _gezogen(model="rotation-modell-2")},
         {"rc": 7},
         {"rc": 0, "bericht": _gezogen(model="rotation-modell-3")}],
        test=[{"rc": 1, "stdout": "Runde-Eins\n"},
              {"rc": 1, "stdout": "Runde-Eins\n"},
              {"rc": 0, "stdout": ""},
              {"rc": 1, "stdout": "Runde-Zwei\n"},
              {"rc": 1, "stdout": "Runde-Zwei\n"},
              {"rc": 0, "stdout": ""},
              {"rc": 0, "stdout": ""}],
        pruef=[(0, _GO_STDOUT)] * 6)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())

    assert final["abbruch_grund"] is None
    feste = [c for c in aufrufe["bau"] if "--modellwahl" not in c]
    wechsel = [c for c in aufrufe["bau"] if "--modellwahl" in c]
    assert len(feste) == 3
    assert feste[0] == _FESTE_ARGV                       # Erstbau fest
    assert feste[1][feste[1].index("--model") + 1] == "rotation-modell"
    assert feste[2][feste[2].index("--model") + 1] == "rotation-modell-2"
    assert len(wechsel) == 3
    assert wechsel[0][wechsel[0].index("--bau-ausschluss") + 1] == \
        "konto=opencode:start-modell"
    assert wechsel[1][wechsel[1].index("--bau-ausschluss") + 1] == \
        "konto=opencode:rotation-modell"
    assert wechsel[2][wechsel[2].index("--bau-ausschluss") + 1] == \
        "konto=opencode:rotation-modell-2"


# ---------------------------------------------------------------------------
# K8/K3 — "kein Modell frei" endet terminal: kein weiterer Bau, kein Zaehler,
# genau EIN proposals-Eintrag, eigener Text.
# ---------------------------------------------------------------------------

def test_k8_kein_modell_frei_endet_terminal_ohne_weiteren_bau(capsys):
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: kein Board-Vorschlag mehr; der Substanz-
    # Text steht EINMAL als [ESKALATION-ABBRUCH]-Zeile auf stderr.
    aufrufe, fake_run = _lauf(
        [{"rc": 1}, {"rc": 1}, {"rc": 1, "bericht": _kein_modell_frei()}],
        test=[0] * 3, pruef=[(0, _GO_STDOUT)] * 3)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())

    # Genau DREI Bau-Aufrufe: nach "kein_modell_frei" kommt KEINER mehr.
    assert len(aufrufe["bau"]) == 3
    assert final["eskalation_log"][-1]["situation"] == "BAU_KEIN_MODELL"
    assert "BAU_KEIN_MODELL ist terminal" in final["abbruch_grund"]
    # Kein Zaehler laeuft fuer die terminale Lage.
    assert final["versuche_kontingent"] == 0
    # Genau EINE Abbruch-Meldung mit dem EIGENEN Text.
    err = capsys.readouterr().err
    assert err.count("[ESKALATION-ABBRUCH]") == 1
    assert "Kein Bau-Modell frei — nichts gebaut, kein Modell-Lauf." in err
    assert "Obergrenze erreicht" not in err
    assert "mehrfach und mit wechselnder Strategie" not in err


# ---------------------------------------------------------------------------
# K2/R3 — die Kontingent-Schleife bricht NICHT am dritten Ereignis, sondern
# an der Gesamt-Notbremse; nach Kontingent-Wechseln ist fuer einen ersten
# roten Test / Inhalts-Wechsel noch alles frei.
# ---------------------------------------------------------------------------

def _audit_grenze_aus(monkeypatch):
    """SYS-GRAPH-PFLEGE-01: Diese Tests pruefen die Gesamt-Notbremse
    (max_versuche_gesamt) mit sechs Pruef-NO-GOs. Die neue, spezifischere
    Audit-Runden-Grenze (max_audit_runden=2) risse davor ab — sie wird hier per
    Policy angehoben, damit der Test weiter genau die Notbremse prueft."""
    monkeypatch.setattr(
        gp.eskalation, "lade_policy",
        lambda: dict(eskalation.DEFAULT_POLICY, max_audit_runden=99))


def test_k2_leere_konten_zaehlen_nicht_gesamt_notbremse_endet_durch_pannen(
        monkeypatch):
    """Abnahme 6 (W-KONT-BAUSCHLEIFE-1, Ruecknahme von Entscheidung 6 A):
    viele leere Konten — je Runde fester Bau Exit 7 (unveraendert), genau
    EIN --modellwahl-Aufruf mit Erfolg, danach echte Panne (Pruef-NO-GO) —
    enden NICHT an der Gesamt-Notbremse. Der Lauf endet an
    max_versuche_gesamt=6 durch SECHS echte Pannen; versuche_kontingent ist
    > 0 und zaehlt nicht mit (steht als Anzeige im Abbruch-Grund).
    FRUEHER test_k2_kontingent_schleife_endet_an_der_gesamt_notbremse:
    dort zaehlte jedes leere Konto IN die 6 — genau das ist zurueckgenommen
    (und ein Wechsel-Aufruf kommt nicht mehr mit Exit 7 zurueck)."""
    _audit_grenze_aus(monkeypatch)
    runde = [{"rc": 7}, {"rc": 0, "bericht": _gezogen()}]
    bau = runde * 7
    test = [0, 0] * 7
    pruef = [(2, _no_go_stdout("Blocker Runde %d" % n)) for n in range(1, 8)]
    aufrufe, fake_run = _lauf(bau, test=test, pruef=pruef)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = _lauf_mit_bindet()

    # Dreizehn Bau-Aufrufe statt vierzehn: die siebte Runde bricht an der
    # Kontingent-Entscheidung ab, denn dort (und nicht erst bei einer siebten
    # Panne) ist die Summe der echten Pannen bei 6 — der Budget-Check laeuft
    # VOR der Zaehlung. Sieben Kontingent-Runden sind damit sieben feste
    # Leer-Baeute, aber nur sechs --modellwahl-Zuege.
    feste = [c for c in aufrufe["bau"] if "--modellwahl" not in c]
    wechsel = [c for c in aufrufe["bau"] if "--modellwahl" in c]
    assert len(aufrufe["bau"]) == 13
    assert len(feste) == 7 and len(wechsel) == 6
    assert final["eskalation_log"][-1]["situation"] == "BAU_KONTINGENT"
    assert "max_versuche_gesamt=6" in final["abbruch_grund"]
    # Die Anzeige nennt die leeren Konten — als NICHT mitgezaehlt. Sechs echte
    # Pannen tragen die 6; das siebte leere Konto ist nicht mitgezaehlt.
    assert "kontingent=6 nicht mitgezaehlt" in final["abbruch_grund"]
    assert final["versuche_inhalt"] == 6
    assert final["versuche_kontingent"] == 6
    assert final["versuche_infra"] == 0
    assert final["stufe"] == 1
    assert final["modell_wechsel"] == 0
    # Der Ausschluss folgt dem GEZOGENEN Paar, nicht dem Start-Modell.
    assert wechsel[0][wechsel[0].index("--bau-ausschluss") + 1] \
        == "konto=opencode:start-modell"
    assert wechsel[1][wechsel[1].index("--bau-ausschluss") + 1] \
        == "konto=opencode:rotation-modell"


def test_r3_nach_kontingent_wechseln_bricht_erster_roter_test_nicht():
    """Gegencheck R3 im Graph-Zustand: drei leere Konten hinterlassen weder
    Stufe noch Inhalts-Zaehler — ein erster roter Test faehrt die normale
    Leiter (kein Abbruch), und der erste Inhalts-Wechsel scheitert nicht an
    max_modell_wechsel."""
    st = _state(versuche_kontingent=3, build_returncode=0,
                test_returncode=1, letzte_quelle="test")
    erster = gp.eskalation_node(st)
    assert erster["naechstes_ziel"] == "bauen"
    assert not erster.get("abbruch_grund")

    st.update(erster)
    st["versuche_inhalt"] = 1
    st["stufe"] = 1
    st["fingerprint_historie"] = [eskalation.fingerprint(
        eskalation.Situation.TEST_ROT, st, None)]
    wechsel = gp.eskalation_node(st)
    assert not wechsel.get("abbruch_grund")
    assert wechsel["bau_wechsel_ausschluss"]["art"] == \
        eskalation.BAU_AUSSCHLUSS_ART_MODELL
    # E11: der Zaehler steigt erst in build_node nach der Wahl, nicht hier.
    assert "modell_wechsel" not in wechsel


# ---------------------------------------------------------------------------
# Wahl-Bericht-Vertrag: je Lauf neu gesetzt, Karten-Drift bleibt Lauf-Fehler,
# Vertragsbruch ist LAUT.
# ---------------------------------------------------------------------------

def test_fester_bau_ohne_alte_lage_rueckgabe_ohne_wahlfelder():
    """(i) Fester Bau ohne alte Wahl-Lage: der Schluessel `bau_wahl_lage`
    steht NICHT in der Rueckgabe, auch bei Alt-Aufrufern ohne dieses Feld.
    #3473 fuegt unabhaengig von E1/E2 und Bau-Wahl `plan_fp_bau` hinzu."""
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(list(cmd))
        return _Fertig(0)

    with patch.object(subprocess, "run", side_effect=fake_run):
        # #5533: neuer Bau-Zaehler, volle Rueckgabe weiterhin ohne Wahlfelder.
        assert gp.build_node(_state()) == {
            "build_returncode": 0, "plan_fp_bau": None, "bau_bericht": "\n",
            "bau_laeufe": 1}

    st_ohne_feld = _state()
    st_ohne_feld.pop("bau_wahl_lage")
    with patch.object(subprocess, "run", side_effect=fake_run):
        assert gp.build_node(st_ohne_feld) == {
            "build_returncode": 0, "plan_fp_bau": None, "bau_bericht": "\n",
            "bau_laeufe": 1}
    # Der feste Bau bleibt fest: kein --modellwahl/--wahl-bericht in der argv.
    assert "--modellwahl" not in calls[0]
    assert "--wahl-bericht" not in calls[0]


def test_fester_bau_nach_wechsel_setzt_alte_lage_zurueck():
    """(ii) Fester Bau, der Zustand traegt noch "gezogen" von einem
    Wechsel-Lauf: die Rueckgabe setzt `bau_wahl_lage` auf None — sonst liese
    `classify` beim naechsten Lauf den alten Wert."""
    st = _state(bau_wahl_lage="gezogen")
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(list(cmd))
        return _Fertig(0)

    with patch.object(subprocess, "run", side_effect=fake_run):
        updates = gp.build_node(st)
    assert updates["bau_wahl_lage"] is None
    # Fester Bau (kein anstehender Wechsel): Override-Paar per --cli/--model.
    assert calls[0] == [
        sys.executable, str(gp.BUILD_SCRIPT),
        "--cli", "opencode", "--model", "start-modell",
        "--task-file", "task.md", "--out-dir", "out",
        "--welle-id", "TEST-bauwahl-normal", "--set-id", "ticket-9001",
    ]


def test_fester_bau_stellt_alte_lage_kein_modell_frei_zurueck():
    """(iii) Fester Bau mit alter Wahl-Lage "kein_modell_frei" im Zustand und
    Bau-Exit 1: nach dem Lauf steht None — `classify` liest den naechsten
    Baufehler als BAU_FEHLER, nicht als das terminale BAU_KEIN_MODELL.
    Gegenprobe MISST den Leseweg: derselbe Zustand OHNE Zuruecksetzen ist
    BAU_KEIN_MODELL."""
    st = _state(bau_wahl_lage=eskalation.BAU_WAHL_KEIN_MODELL_FREI,
                build_returncode=1)

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        return _Fertig(1)

    with patch.object(subprocess, "run", side_effect=fake_run):
        updates = gp.build_node(st)
    assert updates["bau_wahl_lage"] is None
    st.update(updates)
    assert gp.eskalation.classify(st, quelle="bau") \
        == eskalation.Situation.BAU_FEHLER
    st_alt = _state(bau_wahl_lage=eskalation.BAU_WAHL_KEIN_MODELL_FREI,
                    build_returncode=1)
    assert gp.eskalation.classify(st_alt, quelle="bau") \
        == eskalation.Situation.BAU_KEIN_MODELL


def test_karten_drift_exit_1_ohne_bericht_bleibt_bau_fehler():
    aufrufe, fake_run = _lauf(
        [{"rc": 1}, {"rc": 1}, {"rc": 1}],       # dritter Lauf: kein Bericht
        test=[0] * 3, pruef=[(0, _GO_STDOUT)] * 3)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())

    assert final["abbruch_grund"]
    assert "max_stufen=2" in final["abbruch_grund"]
    assert final["eskalation_log"][-1]["situation"] == "BAU_FEHLER"
    assert final["bau_wahl_lage"] is None
    # Kein Bericht -> kein geratenes Modell: der Override bleibt unveraendert.
    assert final["bau_modell_override"] is None


def test_vertragsbruch_exit_0_ohne_bericht_ist_laut():
    aufrufe, fake_run = _lauf([{"rc": 1}, {"rc": 1}, {"rc": 0}])
    with patch.object(subprocess, "run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="Vertragsbruch"):
            gp.run(_state())


def test_vertragsbruch_unlesbarer_bericht_ist_laut(tmp_path):
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(list(cmd))
        if str(gp.BUILD_SCRIPT) in cmd and "--wahl-bericht" in cmd:
            pfad = cmd[cmd.index("--wahl-bericht") + 1]
            with open(pfad, "w", encoding="utf-8") as datei:
                datei.write("kein json")
            return _Fertig(0)
        return _Fertig(0)

    with patch.object(subprocess, "run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="Vertragsbruch"):
            gp.build_node(_state(bau_wechsel_ausschluss={
                "art": "modell", "cli": "opencode",
                "model": "start-modell"}))
    assert "--wahl-bericht" in calls[0]


def test_alt_zustaende_ohne_neue_felder_verhalten_sich_wie_0_none():
    """Checkpoint/Alt-Aufrufer ohne `versuche_kontingent`/`bau_wahl_lage`/
    `bau_wechsel_ausschluss` zaehlen bzw. gelten als 0/None."""
    st = _state(build_returncode=7, test_returncode=0,
                letzte_quelle="test")
    for feld in ("versuche_kontingent", "bau_wahl_lage",
                 "bau_wechsel_ausschluss"):
        st.pop(feld)
    updates = gp.eskalation_node(st)
    assert updates["versuche_kontingent"] == 1
    assert updates["bau_wechsel_ausschluss"] == {
        "art": "konto", "cli": "opencode", "model": "start-modell"}


# ---------------------------------------------------------------------------
# abbruch_node: die zwei neuen Text-Zweige; BAU_SECRET und der
# Obergrenzen-Text bleiben; die Zaehler-Zeile nennt den neuen Topf.
# ---------------------------------------------------------------------------

def _abbruch_state(situation, **over):
    st = _state(abbruch_grund="Grund fuer den Test",
                eskalation_log=[{"situation": situation,
                                 "fingerprint": "abc123abc123",
                                 "stufe": 1}])
    st.update(over)
    return st


def _abbruch_text(capsys):
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Substanz-Text steht auf stderr."""
    return capsys.readouterr().err


def test_abbruchtext_bau_kein_modell(capsys):
    out = gp.abbruch_node(_abbruch_state("BAU_KEIN_MODELL"))
    text = _abbruch_text(capsys)
    assert "Kein Bau-Modell frei — nichts gebaut, kein Modell-Lauf." in text
    assert "Pool leer, nichts freigegeben oder alle geeigneten Konten gesperrt" in text
    assert "ausdruecklich kein Kontingent und kein inhaltlicher Baufehler" in text
    assert "ein Mensch" in text
    assert "Obergrenze erreicht" not in text
    assert "mehrfach und mit wechselnder Strategie" not in text
    assert out["abbruch_grund"] == "Grund fuer den Test"


def test_abbruchtext_pruef_konto_leer(capsys):
    gp.abbruch_node(_abbruch_state("PRUEF_INFRA_LIMIT"))
    text = _abbruch_text(capsys)
    assert "Pruef-Konto leer — das Pruef-Werkzeug hat keinen Ersatz mehr." in text
    assert "kein NO-GO" in text and "kein Inhalts-Fehler" in text
    assert "ein Mensch" in text
    # Ehrlich statt rhetorisch: der Text behauptet NICHT "alle Konten leer".
    assert "alle Konten leer" not in text
    assert "Obergrenze erreicht" not in text


def test_abbruchtext_bau_secret_und_obergrenze_bleiben(capsys):
    gp.abbruch_node(_abbruch_state("BAU_SECRET"))
    geheimnis = _abbruch_text(capsys)
    assert "Geheimnis-Riegel beim Bau — kein weiterer Bau-Lauf." in geheimnis

    gp.abbruch_node(_abbruch_state("PRUEF_NO_GO"))
    obergrenze = _abbruch_text(capsys)
    assert "Eskalations-Obergrenze erreicht." in obergrenze
    assert "mehrfach und mit wechselnder Strategie" in obergrenze


def test_abbruch_zaehler_zeile_nennt_kontingent(capsys):
    gp.abbruch_node(_abbruch_state("BAU_SECRET", versuche_kontingent=2))
    assert "stale=0 kontingent=2" in _abbruch_text(capsys)


# ---------------------------------------------------------------------------
# W-KONT-BAUSCHLEIFE-1 (Fassung F4) — leerer fester Erstbau (Exit 7) ->
# BAU_KONTINGENT -> genau EIN Wechsel-Aufruf; der Graph liest nur im
# Wechsel-Zweig einen Bericht. Dazu der Vertragsbruch bei Wechsel-Exit 7 und
# der Schrittgrenzen-Nachweis.
# ---------------------------------------------------------------------------

def _wechsel_state(**over):
    return _state(bau_wechsel_ausschluss={
        "art": "konto", "cli": "opencode", "model": "start-modell"}, **over)


def test_f4_leerer_fester_erstbau_genau_ein_wechsel_aufruf_mit_festem_paar():
    """Fester Erstbau Exit 7 -> BAU_KONTINGENT und genau EIN --modellwahl-
    Aufruf mit `--bau-ausschluss konto=<festes Paar>` und --wahl-bericht; der
    folgt mit Erfolg. Der feste Aufruf bleibt byte-gleich (kein Bericht)."""
    aufrufe, fake_run = _lauf(
        [{"rc": 7}, {"rc": 0, "bericht": _gezogen()}],
        test=[0, 0], pruef=[(0, _GO_STDOUT)])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())

    assert final["abbruch_grund"] is None
    feste = [c for c in aufrufe["bau"] if "--modellwahl" not in c]
    wechsel = [c for c in aufrufe["bau"] if "--modellwahl" in c]
    assert len(feste) == 1 and feste[0] == _FESTE_ARGV
    assert len(wechsel) == 1
    w = wechsel[0]
    assert w[w.index("--modellwahl") + 1] == "bauer"
    assert w[w.index("--bau-ausschluss") + 1] == "konto=opencode:start-modell"
    assert "--wahl-bericht" in w
    assert any(e["situation"] == "BAU_KONTINGENT"
               for e in final["eskalation_log"])


def test_f4_leerer_erstbau_mit_geschriebener_datei_ist_derselbe_weg(tmp_path):
    """Hat der leere Erstbau schon eine Datei geschrieben, gibt es keinen
    Sonderweg: gleiche Lage BAU_KONTINGENT, genau ein Wechsel-Aufruf, die
    Datei bleibt unangetastet (der Graph loescht und setzt nichts zurueck)."""
    out = tmp_path / "out"
    out.mkdir()
    datei = out / "halb.txt"
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        if str(gp.BUILD_SCRIPT) in cmd:
            calls.append(list(cmd))
            if "--modellwahl" not in cmd:
                datei.write_text("halb fertiger Stand", encoding="utf-8")
                return _Fertig(7)
            with open(cmd[cmd.index("--wahl-bericht") + 1], "w",
                      encoding="utf-8") as bericht:
                json.dump(_gezogen(), bericht)
            return _Fertig(0)
        return _Fertig(0, _GO_STDOUT if str(gp.GEGENCHECK_SCRIPT) in cmd
                       else "")

    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state(build_out_dir=str(out)))

    assert final["abbruch_grund"] is None
    assert [("--modellwahl" in c) for c in calls] == [False, True]
    assert calls[0][calls[0].index("--out-dir") + 1] == str(out)
    assert "--wahl-bericht" not in calls[0]
    assert datei.read_text(encoding="utf-8") == "halb fertiger Stand"
    assert any(e["situation"] == "BAU_KONTINGENT"
               for e in final["eskalation_log"])


def test_f4_fester_bau_legt_keinen_bericht_an_und_liest_keinen():
    """Der feste Aufruf traegt kein --wahl-bericht; build_node liefert
    Exit und Bau-Plan-Stand, aber keine Wahlfelder oder Wahl-Bericht-Lektuere."""
    for rc in (0, 1, 7):
        calls = []

        def fake_run(cmd, capture_output=True, text=True, _c=calls, _rc=rc,
                     **_kw):
            _c.append(list(cmd))
            return _Fertig(_rc)

        with patch.object(subprocess, "run", side_effect=fake_run):
            updates = gp.build_node(_state())
        # #5533: jeder beendete Bau zaehlt, auch Fehler und Kontingent-Ende.
        assert updates == {
            "build_returncode": rc, "plan_fp_bau": None, "bau_bericht": "\n",
            "bau_laeufe": 1}, updates
        assert "--wahl-bericht" not in calls[0]

    with patch.object(subprocess, "run", side_effect=fake_run):
        updates = gp.build_node(_state(
            bau_wahl_lage=eskalation.BAU_WAHL_KEIN_MODELL_FREI))
    assert updates["bau_wahl_lage"] is None, updates
    st = _state(build_returncode=1, bau_wahl_lage=None)
    assert gp.eskalation.classify(st, quelle="bau") \
        == eskalation.Situation.BAU_FEHLER


def test_f4_graph_importiert_build_nicht(monkeypatch):
    """Ist `build` nicht importierbar, laufen fester Bau (Exit 7 / 0) und
    Wechsel-Bau trotzdem — der Graph zieht seine Lage allein aus Exit-Code
    und Wahl-Bericht."""
    monkeypatch.setitem(sys.modules, "build", None)   # jeder Import scheitert

    def _node(rc, bericht, **state_over):
        def fake_run(cmd, capture_output=True, text=True, **_kw):
            if bericht is not None:
                with open(cmd[cmd.index("--wahl-bericht") + 1], "w",
                          encoding="utf-8") as datei:
                    json.dump(bericht, datei)
            return _Fertig(rc)

        with patch.object(subprocess, "run", side_effect=fake_run):
            return gp.build_node(_state(**state_over))

    # #5533: Berichtstransport und Bau-Zaehler importieren build weiterhin nicht.
    assert _node(7, None) == {
        "build_returncode": 7, "plan_fp_bau": None, "bau_bericht": "\n",
        "bau_laeufe": 1}
    assert _node(0, None) == {
        "build_returncode": 0, "plan_fp_bau": None, "bau_bericht": "\n",
        "bau_laeufe": 1}
    wechsel = _node(0, _gezogen(), bau_wechsel_ausschluss={
        "art": "konto", "cli": "opencode", "model": "start-modell"})
    assert wechsel["bau_wahl_lage"] == "gezogen"


def test_f4_wechsel_exit_7_ist_vertragsbruch_und_raeumt_auf():
    """Wechsel-Aufruf mit Exit 7 ist ein Vertragsbruch des Werkzeugs
    (build.py zieht bei leerem Konto selbst weiter) — RuntimeError mit
    Klartext, gleich ob kein Bericht oder ein Bericht `gezogen` vorliegt;
    der Bericht-Ordner ist trotzdem aufgeraeumt; die Meldung kennt das Wort
    'Halbstand' nicht."""
    for bericht in (None, _gezogen()):
        gesehen = []

        def fake_run(cmd, capture_output=True, text=True, _b=bericht,
                     _g=gesehen, **_kw):
            pfad = cmd[cmd.index("--wahl-bericht") + 1]
            _g.append(pfad)
            if _b is not None:
                with open(pfad, "w", encoding="utf-8") as datei:
                    json.dump(_b, datei)
            return _Fertig(7)

        with patch.object(subprocess, "run", side_effect=fake_run):
            with pytest.raises(RuntimeError, match="Vertragsbruch") as info:
                gp.build_node(_wechsel_state())
        assert "halbstand" not in str(info.value).lower()
        assert not os.path.exists(os.path.dirname(gesehen[0]))   # aufgeraeumt


def test_f4_kein_modell_frei_endet_als_bau_kein_modell():
    """Erstbau leer -> Wechsel-Aufruf meldet `kein_modell_frei` (Exit 1) ->
    BAU_KEIN_MODELL, terminal, kein weiterer Bau-Aufruf."""
    aufrufe, fake_run = _lauf(
        [{"rc": 7}, {"rc": 1, "bericht": _kein_modell_frei()}])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())

    assert final["abbruch_grund"]
    assert final["eskalation_log"][-1]["situation"] == "BAU_KEIN_MODELL"
    assert len(aufrufe["bau"]) == 2


def test_schrittgrenze_worst_case_endet_am_eigenen_abbruch(monkeypatch):
    """(f) Schrittgrenzen-Nachweis am vollen Graph-Weg (`gp.run`): der
    schlechteste Fall — je gezaehltem Ereignis ein vorgeschalteter fester
    Bau auf leerem Konto (je Runde fester Leer-Bau + genau ein
    --modellwahl-Aufruf mit Erfolg + Pruef-NO-GO als Panne) — endet am
    EIGENEN Abbruch-Weg (max_versuche_gesamt=6) und NICHT mit
    GraphRecursionError. Altstand 66, ohne claim_node (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2) nun 66 Knoten; gerechnet (Bauplan) 69 — zwei
    Saetze erklaeren die Differenz: der gemessene Weg laesst test_node auch
    nach dem Leer-Bau laufen (Runde = 10 statt 9 Knoten), und der Lauf bricht
    schon an der Kontingent-Entscheidung der 7. Runde ab (Budget-Check vor
    der Zaehlung), statt die Runde voll zu fahren. W-GRAPH-ABSCHLUSS-KNOTEN-1
    E3: `commit_node` zaehlt je Bau-Lauf mit; der Wert unten ist gemessen und
    liegt unter recursion_limit=97. Reisst eine kuenftige Messung die 97: STOP,
    Formel nicht still aendern."""
    knoten = {"n": 0}
    for name in ("plan_node", "antwort_halt_node", "treue_node", "kontra_node",
                 "gegencheck_node", "build_node", "uebernahme_node",
                 "commit_node", "test_node", "pruefen_node", "eskalation_node",
                 "abbruch_node"):
        original = getattr(gp, name)

        def wrapper(state, _fn=original):
            knoten["n"] += 1
            return _fn(state)

        monkeypatch.setattr(gp, name, wrapper)

    _audit_grenze_aus(monkeypatch)
    runde = [{"rc": 7}, {"rc": 0, "bericht": _gezogen()}]
    aufrufe, fake_run = _lauf(
        runde * 7, test=[0, 0] * 7,
        pruef=[(2, _no_go_stdout("Blocker Runde %d" % n))
               for n in range(1, 8)])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = _lauf_mit_bindet()

    assert final["abbruch_grund"]
    assert "max_versuche_gesamt=6" in final["abbruch_grund"]
    # Nicht die Bibliotheks-Notbremse: gp.run haette den GraphRecursionError
    # mit genau diesem Praefix auf den Abbruch-Weg geschrieben.
    assert "LangGraph-recursion_limit" not in final["abbruch_grund"]
    assert final["eskalation_log"][-1]["situation"] == "BAU_KONTINGENT"
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: ohne claim_node fuehrt plan direkt zum
    # Bau (66). E3: 13 Bau-Laeufe gehen je durch commit_node, 66 + 13 = 79.
    # E2 #2221: sechs Audit-Halte, je zwei Knoten-Aufrufe (Halt + Fortsetzen)
    # = +12 -> 91 ueber alle Fortsetz-Segmente; jedes `gp.run`-Segment zaehlt
    # fuer die Notbremse einzeln, 91 liegt ohnehin unter recursion_limit=97.
    assert knoten["n"] == 91
    assert knoten["n"] < gp.recursion_limit()
    assert len(aufrufe["bau"]) == 13   # 7 Leer-Baeute, 6 davon mit 1 Zug


def test_reissleine_aktiv_false_verhaelt_sich_unveraendert(monkeypatch):
    """(g) policy['aktiv']=False (Reissleine) unveraendert: der Leer-Bau
    (Exit 7, unveraendert) loest KEINE Kontingent-Schleife aus — der Lauf
    laeuft wie ohne Eskalation geradeaus (Test, Pruefung, Ende), ohne
    --modellwahl-Aufruf, ohne Zaehler."""
    monkeypatch.setattr(
        gp.eskalation, "lade_policy",
        lambda: dict(gp.eskalation.DEFAULT_POLICY, aktiv=False))
    aufrufe, fake_run = _lauf([{"rc": 7}], test=[0], pruef=[(0, _GO_STDOUT)])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())

    assert final["abbruch_grund"] is None
    assert len(aufrufe["bau"]) == 1
    assert not any("--modellwahl" in c for c in aufrufe["bau"])
    assert final["eskalation_log"][-1]["grund"].startswith(
        "Eskalation abgeschaltet (Reissleine")
    assert final["versuche_kontingent"] == 0
    assert final["pruefen_returncode"] == 0

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.
