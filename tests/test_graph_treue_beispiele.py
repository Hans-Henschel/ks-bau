#!/usr/bin/env python3
"""Beispiel-Tests der Welle W-GRAPH-TREUE-KNOTEN-1 (F6) — Treue-Pruefung als
Schritt der Maschine.

Diese Datei ist der unabhaengige Test-Vertrag VOR dem Bau. Sie gehoert nach
`WFB-BEISPIELE-01` (regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md) zum Ablauf
Claim der Bau-Welle -> Test-Schreiber -> Test-Zeilen -> Vorlage -> Hans-Abnahme
-> Bauer. Sie ist selbst KEIN Bau: sie aendert keine Produktiv-Datei und keine
der fuenf Beispiel-Zeilen; sie schreibt auch keine Abnahme.

Die Tests rufen den ECHTEN Graph- und Starter-Einstieg (`graph_prototype_w_graph2`
bzw. `graph_starter`). Attrappiert ist ausschliesslich die Prozess-/Anbieter-
Grenze (`subprocess.run`) — damit laufen keine echte CLI-Pruefung und keine
Mutation am Hauptordner. Keine echten Modell-Laeufe. Die Attrappe antwortet
fuer `kontra.py treue` NUR auf den vollstaendig erwarteten Befehl (Python,
Werkzeug, Verb, Native, beide `--plan-doc`); jeder andere Treue-Befehl liefert
einen Fehler (Exit 99), so dass ein falscher Aufruf den Test rot macht.

Befund-Form: die Fixtures folgen der ECHTEN Ausgabe von `kontra.py treue`
(`scripts/kontra.py` Z. 758-801) und dem gemessenen Ausfallbefund
`_runtime/W-GRAPH-TREUE-KNOTEN-PLAN-1_treue.json`: ein ausgefallener
Prueferplatz traegt `run_status="run_error"`, `adapter_status="Lauf-/IO-Fehler"`,
`auswertbar=False`, einen Kuerzel-`abbruch_grund` (z. B. `claude_result_is_error`,
`opencode_strukturierter_fehler`) und den angebotenen Fehler-Rohtext in
`raw_output` (z. B. `Prompt is too long`).

Schnittstellenvertrag (was die spaetere Bau-Welle erfuellen muss)
-----------------------------------------------------------------
Graph (scripts/graph_prototype_w_graph2.py):
  * Neuer Knoten `treue_node(state) -> dict` zwischen `kontra_node` und
    `gegencheck_node`: Kette `kontra_node -> treue_node -> gegencheck_node`.
  * `route_nach_kontra` fuehrt im Erfolgsfall auf `"treue_node"` (vorher
    `"gegencheck_node"`); bei `vorfeld_block_grund` weiterhin END.
  * Neue reine Route `route_nach_treue(state) -> str`: END bei
    `vorfeld_block_grund`, sonst `"gegencheck_node"`.
  * Neue State-Felder:
      - `konzept_doc` / `hauptplan_doc` — die zwei ausdruecklichen Papier-Angaben
        aus E5 Weg A (`str | None`; repo-relativ oder absolut, entsprechend dem
        bestehenden Eingabevertrag von `kontra.py treue` und
        `_vorfeld_plan_doc_pfade`: relative Pfade ab Arbeits-Wurzel, absolute
        bleiben unangetastet).
      - `treue_returncode: int | None` — Exit von `kontra.py treue`.
      - `treue_report: dict | None` — der volle JSON-Befund des Werkzeugs.
      - `treue_geprueft_von: str | None` — z. B. `"2 von 2"` (aus dem Befund).
      - `treue_vermerk: str | None` — die LAUTE Zeile. Bei 1/2 EXAKT
        `"Treue-Prüfung: geprüft von 1 von 2 — es gibt keinen Haupt-Befund, die
        eine Antwort ist ein ungeprüfter Einzelhinweis"` (Beispiel 3), bei 0/2
        EXAKT `"Treue-Prüfung: geprüft von 0 von 2 — keine Treue-Prüfung
        erfolgt"`; dazu je ausgefallenem Platz der Ausfallgrund im Wortlaut
        (`abbruch_grund` UND angebotener Fehler-Rohtext).
      - `treue_berichte: str | None` — Ablageort der zwei vollstaendigen
        Antworten: eine NEUE Datei unter `_runtime/` (nie eine bestehende
        ueberschreiben), die sie enthaelt. Der Dateiname ist nicht vorgegeben.
      - `treue_platz0_modell: str | None` — Modell auf Platz 0.
      - `treue_ausfall_vermerk: str | None` — Ausfallgrund/-gruende im Wortlaut.
  * `treue_node` ruft als das vorhandene Werkzeug den EINEN Pruefmotor:
        [sys.executable, KONTRA_SCRIPT, "treue", "--native", <native>,
         "--plan-doc", <konzept>, "--plan-doc", <hauptplan>]
    Das Werkzeug bleibt die eine Quelle fuer Eingabe-Pruefung und Rueckgabe;
    der Knoten bewertet keine Antwort, erkennt keine Luecken im Antworttext und
    wechselt keinen Pruefer (E6/T3 F6: Buendeln und Bewerten bleibt beim
    Helfer bzw. bei Hans). Die Beispiel-2-Zusage „Hinweis mit Ablageort" wird
    durch die generische Treue-Zeile plus den KONKRETEN Berichtepfad in der
    Go-Frage erfuellt — keine Klassifikation, keine Sonderwarnung.
  * Verhalten je Rueckgabewert (T4):
      - Exit 0 (2 von 2)                              -> melden, weiter.
      - Exit 2 (1 von 2) und Exit 1 MIT JSON (0 von 2) -> EINMAL unveraendert
        wiederholen (identische argv), danach laut weiter mit Vermerk.
      - Exit 1 OHNE JSON (Abbruch vor dem Lauf)       -> benannter
        Klaerungsausgang (END), GENAU EIN Aufruf, kein Claim/Bau/Halt.
      - Exit 3 und undokumentierter Exit (z. B. 4)    -> fail-closed END,
        GENAU EIN Aufruf (der Grund nennt bei undokumentiertem Exit die Zahl).
  * `_bau_go_frage` liest `treue_geprueft_von`, `treue_vermerk`,
    `treue_berichte`, `treue_platz0_modell` NUR LESEND und zeigt die Zeile
    `"Treue-Prüfung: geprüft von N von 2"` samt dem zurueckgegebenen
    Berichtepfad; kein zweiter Halt.
  * `WFB_STATION_KNOTEN` traegt `"WFB-TREUE-01": "treue_node"`.

Starter (scripts/graph_starter.py):
  * Zwei neue Start-Angaben fuer Konzept- und Hauptplan-Papier (Optionsnamen mit
    `konzept` bzw. `hauptplan`). Fehlen sie bei `--vorfeld-tor scharf`, startet
    der Lauf nicht und nennt, was ihm fehlt — vor jeder externen Wirkung.
  * Beide Angaben gehen an den Graphen durch. Ohne Vorfeld-Tor ist die
    Kommandozeile unveraendert (Alt-Verhalten).

Aufraeumen: jeder Test, der einen Treue-Bericht erzeugt, nutzt die Fixture
`berichte`. Sie merkt sich den Zustand von `_runtime/` vor dem Test und
loescht danach NUR Eintraege, die (a) innerhalb `_runtime/` liegen, (b) vor
dem Test nicht existierten und (c) vom Test gemerkt wurden oder die eindeutige
Test-Kennung der Welle im Namen tragen. Ein beliebig zurueckgegebener Pfad wird
nie ungeprueft geloescht. Checkpoint-Datenbanken folgen dem Bestandsmuster
(`tests/test_graph_prototype_w_graph2.py` `wt_tmp`): `rmtree(ignore_errors=True)`;
auf Windows bleiben dort offene Bibliotheks-Verbindungen als Altlast liegen
(Beobachtung, keine Reparatur dieser Welle).
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Treue-Knoten ruft kontra.py treue als Kindprozess; geprueft wird, was der Graph vom echten Prozess (Exit-Code, stderr) sieht",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import graph_prototype_w_graph2 as gp  # noqa: E402
from _prozess import schreibe_bau_auftrag  # noqa: E402
import graph_starter as gs  # noqa: E402
import kontra  # noqa: E402,F401  (ruft beim ersten Import git; vor dem Patch von subprocess.run laden, sonst zählt der Test diesen Aufruf mit)
import wurzeln  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

_RUNTIME = wurzeln.runtime_pfad(REPO_ROOT)

KONZEPT_REL = _REL_VORHABEN + "/konzepte/KONZEPT_X.md"
HAUPTPLAN_REL = _REL_VORHABEN + "/bauplaene/BAUPLAN_X.md"


@pytest.fixture(autouse=True)
def _vorhandene_plan_papiere(tmp_path, monkeypatch):
    """#1659: echte lesbare Fixture statt nicht vorhandener Plan-Angaben."""
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    runtime = tmp_path / "_runtime"
    runtime.mkdir()
    monkeypatch.setitem(globals(), "_RUNTIME", runtime)
    konzept = tmp_path / "KONZEPT_X.md"
    haupt = tmp_path / "BAUPLAN_X.md"
    konzept.write_text("# KONZEPT — X\n", encoding="utf-8")
    haupt.write_text("# BAUPLAN — X\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "KONZEPT_REL", str(konzept))
    monkeypatch.setitem(globals(), "HAUPTPLAN_REL", str(haupt))

# Beispiel 3, wortgleich (Em-Dash U+2014).
SATZ_1_VON_2 = ("Treue-Prüfung: geprüft von 1 von 2 — es gibt keinen "
                "Haupt-Befund, die eine Antwort ist ein ungeprüfter Einzelhinweis")
SATZ_0_VON_2 = ("Treue-Prüfung: geprüft von 0 von 2 — keine Treue-Prüfung "
                "erfolgt")


class FakeCompletedProcess:
    """Ersatz fuer subprocess.CompletedProcess (nur die gelesenen Felder)."""

    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


# --------------------------------------------------------------------------- #
# Berichtbereich je Test (Aufraeumen ohne willkuerliche Loeschungen)
# --------------------------------------------------------------------------- #


class _Berichtbereich:
    def __init__(self):
        self.token = uuid.uuid4().hex[:8]
        self.welle_id = "TEST-treue-%s" % self.token
        self.vorher = {p.name for p in _RUNTIME.iterdir()}
        self.gemerkt = []

    def aufloesen(self, pfad):
        p = Path(str(pfad))
        return p if p.is_absolute() else REPO_ROOT / p

    def merke(self, pfad):
        if pfad:
            self.gemerkt.append(self.aufloesen(pfad))

    def _sicher(self, p):
        """Nur Eintraege DIREKT unter _runtime, die es vorher nicht gab."""
        try:
            aufgeloest = p.resolve()
        except OSError:
            return False
        return (aufgeloest.parent == _RUNTIME.resolve()
                and aufgeloest.name not in self.vorher)

    def aufraeumen(self):
        kandidaten = list(self.gemerkt)
        kandidaten += [p for p in _RUNTIME.iterdir()
                       if p.name not in self.vorher and self.token in p.name]
        for p in kandidaten:
            if not self._sicher(p):
                continue
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            elif p.exists():
                p.unlink(missing_ok=True)


@pytest.fixture
def berichte():
    bereich = _Berichtbereich()
    try:
        yield bereich
    finally:
        bereich.aufraeumen()


def _runtime_dir():
    """Wegwerf-Ordner INNERHALB des Worktrees (Checkpoint-Schranke)."""
    basis = _RUNTIME / "_pytest"
    basis.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=str(basis)))


# --------------------------------------------------------------------------- #
# State-Vorlagen
# --------------------------------------------------------------------------- #


def _treue_state(welle_id="TEST-treue-knoten", **over):
    """Minimaler State fuer `treue_node`: Vorfeld-Tor scharf, die zwei
    Papier-Angaben gesetzt, ein Plan-Dokument fuer den Kontra-Knoten."""
    st = {
        "welle_id": welle_id,
        "set_id": "ticket-9001",
        "native": "claude",
        "vorfeld_tor_scharf": True,
        "vorfeld_block_grund": None,
        "plan_docs": [KONZEPT_REL],
        "konzept_doc": KONZEPT_REL,
        "hauptplan_doc": HAUPTPLAN_REL,
        "bau_go_tor_scharf": True,
    }
    st.update(over)
    return st


@pytest.mark.parametrize("adapter_exit", [2, 5, 1])
@pytest.mark.parametrize("anzahl_abbruch", [1, 2])
def test_3120_startabbruch_keine_wiederholung(monkeypatch, berichte, adapter_exit, anzahl_abbruch, capsys):
    pruefer = [_pruefer(0, "claude-sonnet-5-5", False, "Startgrund claude", "start"),
               _pruefer(1, "deepseek", anzahl_abbruch == 1, "Startgrund pi", "start")]
    for i, p in enumerate(pruefer):
        p.update(adapter_exit=adapter_exit if i < anzahl_abbruch else 0,
                 returncode=None if i < anzahl_abbruch else 0, note="Konkrete Versionssperre")
    rc = 1 if anzahl_abbruch == 2 else 2
    report = json.loads(_treue_report("0 von 2" if rc == 1 else "1 von 2", pruefer, gegencheck_exit=rc))
    if adapter_exit in (2, 5) and anzahl_abbruch == 2:
        report["konstruktionsfehler"] = True
    aufrufe = []

    def run(cmd, **kw):
        aufrufe.append(cmd)
        return FakeCompletedProcess(rc, json.dumps(report), "")

    monkeypatch.setattr(gp.subprocess, "run", run)
    ergebnis = gp.treue_node(_treue_state(welle_id=berichte.welle_id))
    berichte.merke(ergebnis.get("treue_berichte"))
    if adapter_exit in (2, 5):
        assert len(aufrufe) == 1
        grund = ergebnis["vorfeld_block_grund"]
        assert "Platz 0" in grund and "claude-sonnet-5-5" in grund and "Startgrund claude" in grund
        assert "Konkrete Versionssperre" in grund
        assert ("KONSTRUKTIONSFEHLER" in grund) is (anzahl_abbruch == 2)
        assert ("KONSTRUKTIONSFEHLER" in capsys.readouterr().err) is (anzahl_abbruch == 2)
    else:
        assert len(aufrufe) == 2
        assert not ergebnis.get("vorfeld_block_grund")


@pytest.mark.parametrize("adapter_exit", [2, 5])
def test_3120_startabbruch_legt_bericht_ab(monkeypatch, berichte, adapter_exit):
    """Audit #3120 Einwand 1: 1 von 2 bricht beim Start ab, der andere
    antwortet — der Halt bleibt (kein zweiter Aufruf), aber der bezahlte Lauf
    steht in einer Berichtsdatei wie im Normalweg, und Pfad, Prueferzahl und
    Vermerk kommen zurueck.

    Der abgebrochene Platz hat keinen Rohtext (nichts gesendet), die Antwort
    von Platz 1 steht vollstaendig in der Datei.
    """
    pruefer = [_pruefer(0, "deepseek", False, "", "start"),
               _pruefer(1, "openai/gpt-6.1-sol", True, _ANTWORT_B)]
    pruefer[0].update(adapter_exit=adapter_exit, returncode=None,
                      note="Konkrete Versionssperre")
    pruefer[1].update(adapter_exit=0, returncode=0)
    report = json.loads(_treue_report("1 von 2", pruefer, gegencheck_exit=2))
    aufrufe = []

    def run(cmd, **kw):
        aufrufe.append(cmd)
        return FakeCompletedProcess(2, json.dumps(report), "")

    monkeypatch.setattr(gp.subprocess, "run", run)
    ergebnis = gp.treue_node(_treue_state(welle_id=berichte.welle_id))
    berichte.merke(ergebnis.get("treue_berichte"))

    assert len(aufrufe) == 1, "Start-Abbruch wird nicht wiederholt: %s" % aufrufe
    assert ergebnis.get("vorfeld_block_grund"), "der Halt muss stehen bleiben"
    assert "KONSTRUKTIONSFEHLER" not in ergebnis["vorfeld_block_grund"]

    ablage = ergebnis.get("treue_berichte")
    assert ablage, "kein Bericht auf dem Start-Abbruch-Weg — die Antwort ist verloren"
    datei = berichte.aufloesen(ablage)
    assert datei.parent.resolve() == _RUNTIME.resolve(), \
        "dieselbe Ablage wie der Normalweg (_runtime)"
    assert datei.name not in berichte.vorher, "bestehender Laufbeleg mitbenutzt"
    gespeichert = json.loads(datei.read_text(encoding="utf-8"))
    assert gespeichert["versuche"][0]["returncode"] == 2
    antworten = [p["raw_output"] for p in gespeichert["versuche"][0]["report"]["pruefer"]]
    assert _ANTWORT_B in antworten, \
        "die Antwort des erfolgreichen Pruefers steht nicht in der Datei"

    assert ergebnis.get("treue_geprueft_von") == "1 von 2"
    assert SATZ_1_VON_2 in (ergebnis.get("treue_vermerk") or "")
    assert ergebnis.get("treue_platz0_modell") == "deepseek"


def _graph_state(cp_dir, **over):
    """Vollstaendiger State fuer den ECHTEN `gp.run` (TEST-Welle, eskalation
    aus). Vorfeld/Go werden je Test ueberschrieben."""
    st = {
        "welle_id": "TEST-graph-t1",
        "set_id": "ticket-9001",
        "build_cli": "opencode",
        "build_model": "m",
        "build_task_file": "t.md",
        "build_out_dir": "out",
        "build_returncode": None,
        "test_path": "tests/some_test.py",
        "test_returncode": None,
        "test_commit_sha": None,
        "native": "claude",
        "prompt_file": "p.md",
        "pruefen_returncode": None,
        "pruefen_verdict": None,
        "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0,
        "versuche_stale": 0, "versuche_kontingent": 0, "modell_wechsel": 0,
        "fingerprint_historie": [], "pruefer_override": [],
        "wechsel_vermerk": [], "effort_override": [],
        "bau_modell_override": None, "bau_cli_override": None,
        "bau_wahl_lage": None, "bau_wechsel_ausschluss": None,
        "pruefen_report": None, "eskalation_log": [], "abbruch_grund": None,
        "lauf_start_ts": None, "eskalation_aktiv": False,
        "letzte_quelle": "", "naechstes_ziel": "", "test_gate_ok": None,
        "test_output_tail": [],
        "plan_tor_scharf": False, "plan_block_grund": None,
        "test_tor_scharf": False,
        "bau_go_tor_scharf": False, "bau_go_antwort": None,
        "bau_go_block_grund": None,
        "checkpoint_db": str(cp_dir / "cp.sqlite"),
        "vorfeld_tor_scharf": False, "vorfeld_block_grund": None,
        "plan_docs": [],
        "produktiv": False,
    }
    st.update(over)
    return st


def _norm(token):
    return os.path.normcase(os.path.normpath(str(token)))


def _erwartete_treue_argv(state):
    """Der vollstaendige Befehl, den `treue_node` an der Prozessnaht absetzen
    muss — unabhaengig von der spaeteren Implementierung aufgebaut."""
    basis = Path(gp.arbeits_wurzel(state))

    def absolut(pfad):
        p = Path(pfad)
        return str(p if p.is_absolute() else basis / p)

    return [sys.executable, str(gp.KONTRA_SCRIPT), "treue",
            "--native", state["native"],
            "--plan-doc", absolut(state["konzept_doc"]),
            "--plan-doc", absolut(state["hauptplan_doc"]),
            "--set-id", state["set_id"]]  # #6085: Ticket-Kennung (`familien`)


def _argv_gleich(cmd, erwartet):
    return [_norm(t) for t in cmd] == [_norm(t) for t in erwartet]


def _ist_treue_aufruf(cmd):
    cmd = [str(c) for c in cmd]
    return str(gp.KONTRA_SCRIPT) in cmd and "treue" in cmd


# --------------------------------------------------------------------------- #
# kontra.py-treue-Befund (die echte Werkzeug-Ausgabe)
# --------------------------------------------------------------------------- #

# Echter Wortlaut aus scripts/kontra.py Z. 784-787 (nur Fixture-Treue; die
# Go-Frage muss unabhaengig davon den Beispiel-3-Satz zeigen).
_WERKZEUG_VERMERK_1_VON_2 = (
    "geprüft von 1 von 2 — kein Haupt-Befund aus einem Einzelurteil; "
    "die Antwort geht vollständig in den Anhang, Hinweis an Hans."
)


def _pruefer(platz, model, auswertbar, roh="", grund=None):
    """Ein Eintrag aus `pruefer[]` des echten `kontra.py treue`-JSON. Ein
    Ausfallplatz hat dieselbe Form wie im gemessenen Befund: Kuerzel-Grund in
    `abbruch_grund`, angebotener Fehlertext in `raw_output`."""
    return {
        "platz": platz,
        "cli": "claude" if platz == 0 else "opencode",
        "model": model,
        "run_status": "ok" if auswertbar else "run_error",
        "adapter_status": "ok" if auswertbar else "Lauf-/IO-Fehler",
        "abbruch_grund": None if auswertbar else grund,
        "verdikt_motor_nur_anzeige": None,
        "auswertbar": auswertbar,
        "adapter_ende_mit_antwort": False,
        "rohtext_zeichen": len(roh),
        "raw_output_truncated": False,
        "raw_output": roh,
    }


def _treue_report(geprueft_von, pruefer, gegencheck_exit=0, vermerk=None):
    return json.dumps({
        "verb": "treue",
        "prompt_datei": "C:/tmp/ks_treue_x.md",
        "bauplan": str(REPO_ROOT / HAUPTPLAN_REL),
        "konzept": str(REPO_ROOT / KONZEPT_REL),
        "versuchsobjekt": "keins",
        "versuchsobjekt_konzept": None,
        "geprueft_von": geprueft_von,
        "vermerk": vermerk,
        "pruefer": pruefer,
        "eingesprungen": [],
        "blind_arbeitsordner": "C:/tmp/ks_treue_blind_x",
        "gegencheck_exit": gegencheck_exit,
    }, ensure_ascii=False)


def _gc_finding(cli, model, verdict="GO"):
    """Ein Eintrag aus `findings[]` des echten `gegencheck.py`-JSON (Feldnamen
    wie im gemessenen Lauf _runtime/W-GRAPH-TREUE-KNOTEN-1_test_audit.json;
    gelesen von `gp._plan_gc_werte`): sauber gelaufen = `adapter_exit` UND
    `returncode` 0, dazu ein `verdict`."""
    return {
        "cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
        "run_status": "ok", "adapter_status": "ok", "verdict": verdict,
        "blockers": [], "note": "", "raw_output": "",
        "raw_output_truncated": False, "abbruch_grund": None,
    }


def _zwei_von_zwei(text0="ANTWORT-EINS-2VON2", text1="ANTWORT-ZWEI-2VON2"):
    return _treue_report("2 von 2", [
        _pruefer(0, "claude-sonnet-5-5", True, text0),
        _pruefer(1, "openai/gpt-6.1-sol", True, text1),
    ])


def _eins_von_zwei(ausfall_platz=1, grund="opencode_strukturierter_fehler",
                   roh=""):
    """Genau ein Platz antwortet (Exit 2 des Werkzeugs, Motor-Exit 0)."""
    plaetze = []
    for platz, modell in ((0, "claude-sonnet-5-5"), (1, "openai/gpt-6.1-sol")):
        if platz == ausfall_platz:
            plaetze.append(_pruefer(platz, modell, False, roh, grund=grund))
        else:
            plaetze.append(_pruefer(platz, modell, True, "ANTWORT-EINS-1VON2"))
    return _treue_report("1 von 2", plaetze, gegencheck_exit=0,
                         vermerk=_WERKZEUG_VERMERK_1_VON_2)


def _null_von_zwei():
    """Der gemessene Doppel-Ausfall aus dem echten Treue-Lauf."""
    return _treue_report("0 von 2", [
        _pruefer(0, "claude-sonnet-5-5", False, "Prompt is too long",
                 grund="claude_result_is_error"),
        _pruefer(1, "openai/gpt-6.1-sol", False, "",
                 grund="opencode_strukturierter_fehler"),
    ], gegencheck_exit=1)


# --------------------------------------------------------------------------- #
# Prozessnaht-Attrappe und Hilfen
# --------------------------------------------------------------------------- #


def _strings(wert):
    if isinstance(wert, str):
        yield wert
    elif isinstance(wert, dict):
        for v in wert.values():
            yield from _strings(v)
    elif isinstance(wert, (list, tuple)):
        for v in wert:
            yield from _strings(v)


def _artefakt_enthaelt_vollstaendig(datei, *texte):
    """Jeder Text steht UNVERAENDERT und vollstaendig im Artefakt. Das Format ist
    frei: Klartext (Textblock als Ganzes enthalten) oder JSON (ein
    String-Wert enthaelt den Text — JSON-Escapes zaehlen nicht als Aenderung)."""
    inhalt = datei.read_text(encoding="utf-8")
    try:
        werte = list(_strings(json.loads(inhalt)))
    except ValueError:
        werte = []
    for text in texte:
        assert text in inhalt or any(text in w for w in werte), \
            "Antwort nicht vollstaendig/unveraendert im Artefakt: %r" % text


_ANTWORT_A = ("Zeile eins: Prüfung der Zusagen\nMitte: Größe, Übergänge, "
              "Maßnahmen — alles gedeckt\n\nEnde: Schlußsatz A")
_ANTWORT_B = ("Anfang B: Öffnung\nMitte B: für die Länge äußerst knapp\n"
              "Ende B: Fazit — ohne Lücke ✓")


def _treue_runner(aufrufe, state, rc, stdout):
    """Attrappe der Prozessnaht NUR fuer den erwarteten Treue-Befehl; jeder
    andere Befehl (auch ein Treue-Befehl mit falschen Argumenten) -> Exit 99."""
    erwartet = _erwartete_treue_argv(state)

    def runner(cmd, *a, **k):
        cmd = [str(c) for c in cmd]
        aufrufe.append(cmd)
        if _argv_gleich(cmd, erwartet):
            return FakeCompletedProcess(rc, stdout)
        return FakeCompletedProcess(
            99, "", "Stub: unerwarteter Befehl %r (erwartet %r)" % (cmd, erwartet))

    return runner


def _node(state, berichte, rc, stdout):
    """`treue_node` am echten Einstieg; liefert (out, aufrufe)."""
    aufrufe = []
    with patch.object(subprocess, "run",
                      side_effect=_treue_runner(aufrufe, state, rc, stdout)):
        out = gp.treue_node(state)
    berichte.merke(out.get("treue_berichte"))
    return out, aufrufe


def _texte(wert):
    """Alle Strings einer (verschachtelten) Go-Frage, zeilenweise — ohne
    JSON-Maskierung der Pfade."""
    if isinstance(wert, str):
        return [wert]
    if isinstance(wert, dict):
        return [t for v in wert.values() for t in _texte(v)]
    if isinstance(wert, (list, tuple)):
        return [t for v in wert for t in _texte(v)]
    return []


def _frage_text(frage):
    return "\n".join(_texte(frage))


def _gestellte_frage(final):
    """Die Frage, wie sie Hans am Halt wirklich gezeigt wird."""
    irq = final["__interrupt__"]
    assert irq, "kein offener Halt"
    return irq[0].value


def _voller_lauf(berichte, cp_dir, rc, stdout, **over):
    """Echter `gp.run` mit scharfem Vorfeld-Tor bis zum Halt. Attrappiert ist
    nur die Prozessnaht; der Treue-Befehl wird exakt geprueft."""
    state = _graph_state(
        cp_dir,
        welle_id=berichte.welle_id,
        bau_go_tor_scharf=True,
        steuer_profil_name="vor_bau",
        vorfeld_tor_scharf=True,
        plan_docs=[KONZEPT_REL],
        konzept_doc=KONZEPT_REL,
        hauptplan_doc=HAUPTPLAN_REL,
        **over,
    )
    erwartet = _erwartete_treue_argv(state)
    aufrufe = []

    def runner(cmd, *a, **k):
        cmd = [str(c) for c in cmd]
        aufrufe.append(cmd)
        if _ist_treue_aufruf(cmd):
            if _argv_gleich(cmd, erwartet):
                return FakeCompletedProcess(rc, stdout)
            return FakeCompletedProcess(99, "", "Stub: falscher Treue-Befehl")
        if str(gp.KONTRA_SCRIPT) in cmd:
            return FakeCompletedProcess(0, json.dumps({
                "angriffs_datei": "C:/tmp/ks_kontra_x.md", "auswertbar": 1,
                "gegencheck": {"findings": []}}))
        if str(gp.GEGENCHECK_SCRIPT) in cmd:
            return FakeCompletedProcess(0, json.dumps({
                "native": "claude", "native_key": "claude",
                "findings": [_gc_finding("claude", "claude-sonnet-5-5"),
                             _gc_finding("opencode", "openai/gpt-6.1-sol")],
                "exit_verdict": "GO"}))
        return FakeCompletedProcess(0, "")

    with patch.object(gp, "_current_head_sha", lambda cwd: "deadbeef"), \
            patch.object(subprocess, "run", side_effect=runner):
        final = gp.run(state)
    berichte.merke(final.get("treue_berichte"))
    return state, final, aufrufe, runner


def _fortsetzen_nein(state, runner):
    with patch.object(gp, "_current_head_sha", lambda cwd: "deadbeef"), \
            patch.object(subprocess, "run", side_effect=runner):
        return gp.run(state, fortsetzen="nein")


def _fortsetzen_go(state, runner):
    """T1268: 1 von 2 / 0 von 2 halten jetzt am Antwort-Halt; `go` laeuft weiter."""
    with patch.object(gp, "_current_head_sha", lambda cwd: "deadbeef"),             patch.object(subprocess, "run", side_effect=runner):
        return gp.run(state, fortsetzen="go")


def _treue_aufrufe(aufrufe):
    return [c for c in aufrufe if _ist_treue_aufruf(c)]


@pytest.mark.parametrize("folge", ["unveraendert", "kontra_ausfall", "plan_geaendert"])
def test_e8_beispiel_3_neustart_von_treue_erhaelt_16_kontra_angriffe(tmp_path, monkeypatch, capsys, folge):
    """82-t1325: zwei echte Graph-Laeufe, neuer Faden, Datei als einzige Bruecke."""
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    runtime = tmp_path / "_runtime"
    runtime.mkdir(exist_ok=True)
    state = _graph_state(runtime, welle_id="TEST-e8-neustart",
                         plan_docs=[KONZEPT_REL], konzept_doc=KONZEPT_REL,
                         hauptplan_doc=HAUPTPLAN_REL, vorfeld_tor_scharf=True)
    angriffe = ["Bauteil %d -> streichen - Beleg: a.py:%d doppelt" % (i, i)
                for i in range(1, 17)]
    aufrufe = []
    treue_rc = [1, 0]

    def runner(cmd, **kw):
        aufrufe.append(list(cmd))
        if cmd[:3] == ["git", "rev-parse", "HEAD"]:
            return FakeCompletedProcess(0, "deadbeef")
        if str(gp.KONTRA_SCRIPT) in cmd and "run" in cmd:
            return FakeCompletedProcess(0, json.dumps({
                "auswertbar": 1, "gegencheck": {"findings": [{
                    "run_status": "ok", "model": "kontra-pruefer",
                    "raw_output": "## KONTRA-BEFUND\n" + "\n".join(angriffe)}]}}))
        if str(gp.KONTRA_SCRIPT) in cmd and "treue" in cmd:
            rc = treue_rc.pop(0)
            return FakeCompletedProcess(rc, "kein JSON" if rc else _zwei_von_zwei())
        return FakeCompletedProcess(0, "")

    monkeypatch.setattr(subprocess, "run", runner)
    erster = gp.run(state, von="kontra", bis="treue")
    assert erster["vorfeld_block_grund"] and erster["kontra_angriffe"] == angriffe
    gespeichert = json.loads(gp._kontra_angriffe_pfad(state).read_text(encoding="utf-8"))
    assert gespeichert["kontra_report"] == erster["kontra_report"]
    assert gespeichert["plan_papiere"] == [KONZEPT_REL]
    assert "lauf_kennung" in gespeichert and gespeichert["zeit"]
    assert gespeichert["plan_pruefwert"] == gp._kontra_plan_pruefwert(state)[0]
    assert "kontra_angriffe" not in state  # Kein State aus Lauf 1 uebergeben.
    if folge == "kontra_ausfall":
        def ausfall(cmd, **kw):
            # Die alte Datei ist schon VOR dem ersten Werkzeug-Aufruf weg.
            assert not gp._kontra_angriffe_pfad(state).exists()
            return FakeCompletedProcess(1, "Werkzeug kaputt")
        with patch.object(subprocess, "run", side_effect=ausfall) as wiederholung:
            fehlgeschlagen = gp.kontra_node(state)
        assert wiederholung.call_count == 2
        assert fehlgeschlagen["kontra_returncode"] == 1
        assert "nach einer Wiederholung" in fehlgeschlagen["vorfeld_block_grund"]
        assert not gp._kontra_angriffe_pfad(state).exists()
    elif folge == "plan_geaendert":
        Path(KONZEPT_REL).write_text("# KONZEPT — Bauteil gestrichen\n", encoding="utf-8")
        assert gespeichert["plan_pruefwert"] != gp._kontra_plan_pruefwert(state)[0]
    capsys.readouterr()
    zweiter = gp.run(state, von="treue", bis="treue")
    log = capsys.readouterr().err
    if folge == "kontra_ausfall":
        assert zweiter["kontra_angriffe"] == [] and zweiter["kontra_report"] is None
        assert "keine Kontra-Angriffe vorhanden" in log
        assert "keine Kontra-Angriffe vorhanden" in _frage_text(gp._antwort_halt_frage(zweiter))
    else:
        frage = _gestellte_frage(zweiter)
        assert frage["kontra_angriffe"] == angriffe
        assert "Kontra-Angriffe geladen" in frage["kontra_angriffe_vermerk"]
        assert zweiter["kontra_report"] == erster["kontra_report"]
        if folge == "plan_geaendert":
            warnung = "Kontra-Angriffe aus älterer Plan-Fassung %s, Plan seither geändert" % gespeichert["plan_pruefwert"][:12]
            assert warnung in log
            assert warnung in _frage_text(frage)
    assert len([c for c in aufrufe if str(gp.KONTRA_SCRIPT) in c and "run" in c]) == 1
    fremde_kennung = {**state, "welle_id": "TEST-e8-andere-welle"}
    assert gp._kontra_angriffe_pfad(state) != gp._kontra_angriffe_pfad(fremde_kennung)
    assert gp._kontra_angriffe_laden(fremde_kennung)["kontra_angriffe"] == []


@pytest.mark.parametrize("defekt", ["fehlt", "JSON", "lauf_kennung", "plan_papiere"])
def test_e8_beispiel_3_fehlende_unlesbare_angriffe_sind_laut(tmp_path, monkeypatch, capsys, defekt):
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    state = _treue_state("TEST-e8-defekt")
    pfad = gp._kontra_angriffe_pfad(state)
    pfad.parent.mkdir(exist_ok=True)
    if defekt != "fehlt":
        daten = {"welle_id": state["welle_id"], "plan_papiere": [KONZEPT_REL],
                 "kontra_angriffe": ["Angriff"], "kontra_report": {},
                 "plan_pruefwert": "test-pruefwert",
                 "zeit": "2026-11-20", "lauf_kennung": "lauf-eins"}
        if defekt in daten:
            del daten[defekt]
        pfad.write_text("kaputt" if defekt == "JSON" else json.dumps(daten), encoding="utf-8")
    out = gp._kontra_angriffe_laden(state)
    assert out["kontra_angriffe"] == [] and out["kontra_report"] is None
    assert "keine Kontra-Angriffe vorhanden" in capsys.readouterr().err
    assert "keine Kontra-Angriffe vorhanden" in _frage_text(gp._antwort_halt_frage({**state, **out}))


def test_e8_beispiel_6_keins_grund_vom_graph_bis_ticket(tmp_path, monkeypatch, capsys):
    """Echter Marker-Erzeuger und -Leser, nur Anbieter und gh sind ersetzt."""
    import ticket_sitzung
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    runtime = tmp_path / "_runtime"
    runtime.mkdir(exist_ok=True)
    grund = 'Autor unbekannt: "Altplan"\nZweite Zeile — unverändert'
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: FakeCompletedProcess(0, _zwei_von_zwei()))
    rc = gp.main(["--welle-id", "TEST-e8-keins", "--set-id", "ticket-42",
                  "--von", "treue", "--bis", "treue", "--native", "claude",
                  "--konzept-doc", KONZEPT_REL, "--hauptplan-doc", HAUPTPLAN_REL,
                  "--plan-modell", "keins", "--plan-modell-grund", grund,
                  "--checkpoint-db", str(runtime / "cp.sqlite")])
    ausgabe = capsys.readouterr()
    assert rc == 0, ausgabe.out + ausgabe.err
    log = tmp_path / "lauf.log"
    log.write_text(ausgabe.out + ausgabe.err, encoding="utf-8")
    zusatz = gs._lauf_zusatz_im_log(log)
    assert zusatz["plan_modell_keins"] == grund
    kommentare = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ticket_sitzung, "_gh", lambda *a: kommentare.append(a))
    import io
    gs._lauf_zeile_schreiben("42", "lauf-test", 0, io.StringIO(), zusatz=zusatz)
    assert len(kommentare) == 1
    assert "plan-modell keins: " + grund in kommentare[0][-1]


# =========================================================================== #
# Beispiel 1 — 2 von 2, Zeile in der Go-Frage, kein zweites Anhalten
# =========================================================================== #


def test_bsp1_treue_node_geprueft_von_2_von_2_exakter_aufruf(berichte):
    state = _treue_state(berichte.welle_id)
    out, aufrufe = _node(state, berichte, 0, _zwei_von_zwei())

    assert len(aufrufe) == 1, "2 von 2 braucht genau einen Aufruf: %s" % aufrufe
    assert _argv_gleich(aufrufe[0], _erwartete_treue_argv(state))
    assert out.get("vorfeld_block_grund") is None
    assert out.get("treue_geprueft_von") == "2 von 2"
    assert out.get("treue_returncode") == 0
    assert out.get("treue_report", {}).get("geprueft_von") == "2 von 2"
    assert out.get("treue_platz0_modell") == "claude-sonnet-5-5"

    frage = gp._antwort_halt_frage({**state, **out})
    assert "Treue-Prüfung: geprüft von 2 von 2" in _frage_text(frage)


def test_bsp1_go_frage_nennt_konkreten_ablageort_der_zwei_berichte(berichte):
    state = _treue_state(berichte.welle_id)
    out, _ = _node(state, berichte, 0, _zwei_von_zwei())

    ablage = out.get("treue_berichte")
    assert ablage, "kein Ablageort der zwei Berichte im Zustand"
    datei = berichte.aufloesen(ablage)
    assert datei.parent.resolve() == _RUNTIME.resolve(), \
        "Berichte gehoeren direkt unter _runtime"
    assert datei.name not in berichte.vorher, \
        "ein bestehender Laufbeleg wurde ueberschrieben/mitbenutzt"
    assert datei.is_file(), "der Ablageort ist keine Datei"
    inhalt = datei.read_text(encoding="utf-8")
    assert "ANTWORT-EINS-2VON2" in inhalt
    assert "ANTWORT-ZWEI-2VON2" in inhalt
    out2, _ = _node(state, berichte, 0, _zwei_von_zwei(_ANTWORT_A, _ANTWORT_B))
    _artefakt_enthaelt_vollstaendig(
        berichte.aufloesen(out2["treue_berichte"]), _ANTWORT_A, _ANTWORT_B)

    text = _frage_text(gp._antwort_halt_frage({**state, **out}))
    assert str(ablage) in text, "Go-Frage zeigt nicht den zurueckgegebenen Pfad"


def test_bsp1_graph_kette_kontra_treue_gegencheck():
    from langgraph.graph import END

    # Route: Erfolg fuehrt auf den Treue-Knoten, Block auf END.
    assert gp.route_nach_kontra({"vorfeld_block_grund": None}) == "treue_node"
    assert gp.route_nach_kontra({"vorfeld_block_grund": "x"}) == END

    cp_dir = _runtime_dir()
    try:
        compiled = gp.build_graph(str(cp_dir / "g.sqlite"))
        g = compiled.get_graph()
        nodes = set(g.nodes.keys())
        assert "treue_node" in nodes, "treue_node fehlt im Graphen"
        edges = {(e.source, e.target) for e in g.edges}
        assert ("kontra_node", "treue_node") in edges
        assert ("treue_node", "antwort_halt_node") in edges
        assert ("antwort_halt_node", "gegencheck_node") in edges
        assert ("treue_node", "gegencheck_node") not in edges
        assert ("kontra_node", "gegencheck_node") not in edges, \
            "die alte direkte Kante umgeht den Treue-Schritt"
    finally:
        shutil.rmtree(cp_dir, ignore_errors=True)


def test_plan_gc_leser_wertet_echtes_befundschema_ohne_ausfall():
    """Der vorhandene Leser `_plan_gc_werte` liest die Gegencheck-Fixture als
    reale Verdikte — kein Ausfall, kein bindender Einwand."""
    bericht = {"findings": [_gc_finding("claude", "claude-sonnet-5-5"),
                            _gc_finding("opencode", "openai/gpt-6.1-sol")],
               "exit_verdict": "GO"}
    werte = gp._plan_gc_werte(bericht, 0)
    assert werte["ausgefallen"] == []
    assert werte["bindend"] is None
    assert werte["verdikt_zeilen"] == [
        "claude/claude-sonnet-5-5: GO", "opencode/openai/gpt-6.1-sol: GO"]


def test_bsp1_voller_lauf_haelt_einmal_und_zeigt_die_treue_zeile(berichte):
    cp_dir = _runtime_dir()
    try:
        state, final, aufrufe, _ = _voller_lauf(
            berichte, cp_dir, 0, _zwei_von_zwei())
    finally:
        shutil.rmtree(cp_dir, ignore_errors=True)

    assert final["statisch_halt_vor"] == ["build_node"], "Halt vor dem Bau fehlt"
    assert not gp.bau_go_wartet(final), "ohne offene Punkte kein dynamischer Antwort-Halt"
    assert final.get("build_returncode") is None, "vor dem Halt wurde gebaut"
    treue = _treue_aufrufe(aufrufe)
    assert len(treue) == 1, "Treue-Schritt lief nicht genau einmal"
    assert _argv_gleich(treue[0], _erwartete_treue_argv(state))
    assert final["steuer_profil_halt_vor"] == ["build_node"]
    text = _frage_text(gp._antwort_halt_frage(final))
    assert "Treue-Prüfung: geprüft von 2 von 2" in text
    assert str(final["treue_berichte"]) in text

    # Der Plan-Gegencheck lief mit dem echten Befund-Schema erfolgreich: reale
    # Verdikte, kein Ausfallvermerk, keine Wiederholung.
    gc = [c for c in aufrufe if str(gp.GEGENCHECK_SCRIPT) in c]
    assert len(gc) == 1, "unerwartete Plan-GC-Wiederholung: %s" % gc
    assert final.get("plan_gc_ausfall_vermerk") is None
    assert final.get("plan_gc_bindend") is None
    assert final.get("plan_gc_verdikte") == [
        "claude/claude-sonnet-5-5: GO", "opencode/openai/gpt-6.1-sol: GO"]


# =========================================================================== #
# Beispiel 2 — Luecke wird NICHT bewertet, Bau erst nach Go
# =========================================================================== #

_LUECKE = "Tabelle\nLückenliste: der Plan traegt Zusage Z7 nicht"


def test_bsp2_antworttext_aendert_das_maschinenurteil_nicht(berichte):
    """Die Rohmeldung (Zusage Z7) steht UNVERAENDERT in der Berichtsdatei; die
    Go-Frage traegt nur die generische Treue-Zeile plus den konkreten
    Berichtepfad. Die Maschine liest den Antworttext nicht: dieselben Felder wie
    bei einer Antwort ohne Luecke."""
    state = _treue_state(berichte.welle_id)
    mit, _ = _node(state, berichte, 0, _zwei_von_zwei(_LUECKE, "Lückenliste: keine"))
    ohne, _ = _node(_treue_state(berichte.welle_id + "-b"), berichte, 0,
                    _zwei_von_zwei("alles gedeckt", "alles gedeckt"))

    assert mit.get("vorfeld_block_grund") is None, \
        "die Maschine darf eine Luecke nicht selbst bewerten/blocken"
    for feld in ("vorfeld_block_grund", "treue_geprueft_von", "treue_vermerk",
                 "treue_returncode", "treue_platz0_modell"):
        assert mit.get(feld) == ohne.get(feld), \
            "Feld %s haengt vom Antworttext ab" % feld
    assert gp.route_nach_treue({**state, **mit}) == "antwort_halt_node"

    datei = berichte.aufloesen(mit["treue_berichte"])
    _artefakt_enthaelt_vollstaendig(datei, _LUECKE, "Lückenliste: keine")

    text = _frage_text(gp._antwort_halt_frage({**state, **mit}))
    assert "Treue-Prüfung: geprüft von 2 von 2" in text
    assert str(mit["treue_berichte"]) in text, \
        "Go-Frage nennt nicht den konkret zurueckgegebenen Berichtepfad"


def test_bsp2_ohne_go_wird_nicht_gebaut(berichte):
    state = _treue_state(berichte.welle_id)
    out, _ = _node(state, berichte, 0, _zwei_von_zwei(_LUECKE, _LUECKE))
    # R11: ausdruecklich offener Kontra-Angriff statt unbedingtem Bau-Go-Halt.
    st = {**state, **out, "kontra_angriffe": ["Angriff: Zusage Z7 klaeren"]}

    with patch.object(gp, "interrupt", return_value="nein"):
        ohne_go = gp.antwort_halt_node(st)
    assert ohne_go.get("antwort_halt_grund"), "ohne Antwort darf der Plan-GC nicht laufen"
    assert gp.route_nach_antwort_halt({**st, **ohne_go}) == "__end__"

    with patch.object(gp, "interrupt", return_value="go"):
        mit_go = gp.antwort_halt_node(st)
    assert mit_go.get("antwort_halt_grund") is None
    assert gp.route_nach_antwort_halt({**st, **mit_go}) == "gegencheck_node"


# =========================================================================== #
# Beispiel 3 — 1 von 2 / 0 von 2, gleiche argv, kein Prueferwechsel
# =========================================================================== #


def _pruefe_wiederholung(state, aufrufe):
    erwartet = _erwartete_treue_argv(state)
    assert len(aufrufe) == 2, "genau eine Wiederholung erwartet: %s" % aufrufe
    assert _argv_gleich(aufrufe[0], erwartet)
    assert aufrufe[0] == aufrufe[1], "die Wiederholung aendert die argv"
    assert "--pruefer-override" not in aufrufe[0], "Prueferwechsel"


def test_bsp3_node_1_von_2_eine_wiederholung_gleiche_argv(berichte):
    state = _treue_state(berichte.welle_id)
    out, aufrufe = _node(state, berichte, 2, _eins_von_zwei())

    assert out.get("vorfeld_block_grund") is None
    assert out.get("treue_geprueft_von") == "1 von 2"
    _pruefe_wiederholung(state, aufrufe)
    assert SATZ_1_VON_2 in (out.get("treue_vermerk") or "")
    assert "opencode_strukturierter_fehler" in (out.get("treue_ausfall_vermerk") or "")


def test_bsp3_go_frage_1_von_2_traegt_ganzen_satz_und_ausfallgrund(berichte):
    cp_dir = _runtime_dir()
    try:
        state, final, aufrufe, runner = _voller_lauf(
            berichte, cp_dir, 2, _eins_von_zwei())
        assert gp._halt_frage_je_anlass(final) is not None, "Antwort-Halt fehlt"
        final = _fortsetzen_go(state, runner)
        assert final["statisch_halt_vor"] == ["build_node"]
        _pruefe_wiederholung(state, _treue_aufrufe(aufrufe))
        text = _frage_text(gp._antwort_halt_frage(final))
        assert SATZ_1_VON_2 in text
        assert "opencode_strukturierter_fehler" in text, "Ausfallgrund fehlt"
        assert "ANTWORT-EINS-1VON2" in berichte.aufloesen(
            final["treue_berichte"]).read_text(encoding="utf-8")

        # Ohne Dein "go" wird nicht gebaut: "nein" endet ohne jeden Bau-Aufruf.
        vorher = len(aufrufe)
        ende = _fortsetzen_nein(state, runner)
        assert not gp.bau_go_wartet(ende)
        assert ende.get("build_returncode") is None
        assert len(aufrufe) == vorher, \
            "nach 'nein' lief noch ein Prozess: %s" % aufrufe[vorher:]
    finally:
        shutil.rmtree(cp_dir, ignore_errors=True)


def test_bsp3_prompt_is_too_long_ist_ausfallgrund_ohne_prueferwechsel(berichte):
    """Der gemessene Fall: Platz 0 faellt mit `claude_result_is_error` aus, der
    angebotene Fehlertext ist `Prompt is too long`. Der Pruefer wird nicht
    gewechselt; Kuerzel UND Rohtext stehen in der Go-Frage."""
    cp_dir = _runtime_dir()
    try:
        state, final, aufrufe, runner = _voller_lauf(
            berichte, cp_dir, 2,
            _eins_von_zwei(ausfall_platz=0, grund="claude_result_is_error",
                           roh="Prompt is too long"))
        assert gp._halt_frage_je_anlass(final) is not None, "Antwort-Halt fehlt"
        final = _fortsetzen_go(state, runner)
        assert final["statisch_halt_vor"] == ["build_node"]
        _pruefe_wiederholung(state, _treue_aufrufe(aufrufe))
        text = _frage_text(gp._antwort_halt_frage(final))
        assert SATZ_1_VON_2 in text
        assert "claude_result_is_error" in text
        assert "Prompt is too long" in text, "Ausfallgrund fehlt im Wortlaut"
        assert "Prompt is too long" in (final.get("treue_ausfall_vermerk") or "")

        vorher = len(aufrufe)
        ende = _fortsetzen_nein(state, runner)
        assert ende.get("build_returncode") is None
        assert len(aufrufe) == vorher
    finally:
        shutil.rmtree(cp_dir, ignore_errors=True)


def test_bsp3_keiner_antwortet_0_von_2_keine_treue_pruefung(berichte):
    cp_dir = _runtime_dir()
    try:
        state, final, aufrufe, runner = _voller_lauf(
            berichte, cp_dir, 1, _null_von_zwei())
        assert gp._halt_frage_je_anlass(final) is not None, "Antwort-Halt fehlt"
        final = _fortsetzen_go(state, runner)
        assert final["statisch_halt_vor"] == ["build_node"], "0 von 2 darf nicht still weiterbauen"
        assert final.get("build_returncode") is None
        assert final.get("vorfeld_block_grund") is None
        assert final.get("treue_geprueft_von") == "0 von 2"
        _pruefe_wiederholung(state, _treue_aufrufe(aufrufe))

        text = _frage_text(gp._antwort_halt_frage(final))
        assert SATZ_0_VON_2 in text
        assert "claude_result_is_error" in text
        assert "opencode_strukturierter_fehler" in text
        assert "Prompt is too long" in text, "angebotener Fehlertext fehlt"

        vorher = len(aufrufe)
        ende = _fortsetzen_nein(state, runner)
        assert not gp.bau_go_wartet(ende)
        assert ende.get("build_returncode") is None
        assert len(aufrufe) == vorher, \
            "nach 'nein' lief noch ein Prozess: %s" % aufrufe[vorher:]
    finally:
        shutil.rmtree(cp_dir, ignore_errors=True)


def test_bsp3_node_0_von_2_vermerk_und_ausfallgruende(berichte):
    state = _treue_state(berichte.welle_id)
    out, aufrufe = _node(state, berichte, 1, _null_von_zwei())

    assert out.get("vorfeld_block_grund") is None
    assert out.get("treue_geprueft_von") == "0 von 2"
    _pruefe_wiederholung(state, aufrufe)
    assert SATZ_0_VON_2 in (out.get("treue_vermerk") or "")
    ausfall = out.get("treue_ausfall_vermerk") or ""
    for stueck in ("claude_result_is_error", "opencode_strukturierter_fehler",
                   "Prompt is too long"):
        assert stueck in ausfall, "%s fehlt im Ausfall-Vermerk" % stueck


def test_bsp3_abbruch_vor_dem_lauf_ohne_json_endet_benannt(berichte):
    """Exit 1 OHNE JSON = Abbruch vor dem Lauf: benannter Klaerungsausgang,
    kein Halt (END) — und KEINE Wiederholung (die Lage aendert sich nicht)."""
    from langgraph.graph import END
    state = _treue_state(berichte.welle_id)
    out, aufrufe = _node(state, berichte, 1, "kein json")

    assert len(aufrufe) == 1, "Abbruch vor dem Lauf wird nicht wiederholt"
    assert out.get("vorfeld_block_grund"), "Abbruch vor dem Lauf muss benannt enden"
    assert gp.route_nach_treue({**state, **out}) == END


def test_bsp3_geheimnis_exit3_sperrt_die_weitergabe(berichte):
    from langgraph.graph import END
    state = _treue_state(berichte.welle_id)
    out, aufrufe = _node(state, berichte, 3, "")

    assert len(aufrufe) == 1
    assert "Geheimnis" in (out.get("vorfeld_block_grund") or "")
    assert gp.route_nach_treue({**state, **out}) == END


def test_bsp3_undokumentierter_exit4_endet_fail_closed(berichte):
    from langgraph.graph import END
    state = _treue_state(berichte.welle_id)
    out, aufrufe = _node(state, berichte, 4, "")

    assert len(aufrufe) == 1, "undokumentierter Exit wird nicht wiederholt"
    assert "4" in (out.get("vorfeld_block_grund") or ""), \
        "der Grund nennt den undokumentierten Exit"
    assert gp.route_nach_treue({**state, **out}) == END


# =========================================================================== #
# Beispiel 4 — Startknopf, fehlende Papiere, vor jeder externen Wirkung
# =========================================================================== #


class _StarterRecorder:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, python, log_pfad):
        self.calls.append(list(argv))
        return gs.LaufStart(4242, None)


def _ticket_ordner(basis, nr="4711"):
    """Wegwerf-Ticket-Ordner `<basis>/tickets/<nr>`, Zweig `ticket/<nr>-probe`."""
    from pathlib import Path
    ordner = Path(basis) / "tickets" / nr
    ordner.mkdir(parents=True, exist_ok=True)
    plan = ordner / _ort_wurzeln.REL_VORHABEN / "bau-system" / "2022-sys-schlank-01-e4-rest" / "BAUPLAN_SYS-GRAPH-PLANPHASE-01.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# Plan\n", encoding="utf-8")  # #1807: Vorflug verlangt das Plan-Doc
    for befehl in (["init", "-q", "-b", "ticket/%s-probe" % nr],
                   ["add", "-A"],
                   ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "probe"]):
        subprocess.run(["git", "-C", str(ordner)] + befehl, check=True,
                       capture_output=True)
    return ordner


def _starter_basis(tmp_path, **over):
    bau = tmp_path / "baum"
    (bau / "tests").mkdir(parents=True, exist_ok=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    argv = [
        "--plan-doc", _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01.md",
        "--plan-modell", "claude-sonnet-5-5",
        # SYS-HELFER-FREIGABE-01 B.5 (E2): freigegebenes Bau-Modell (CLI opencode).
        "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--build-task-file", str(task),
        "--prompt-file", str(prompt),
        "--build-out-dir", str(bau),
        "--test-path", str(bau / "tests"),
    ]
    for flag, wert in over.items():
        argv += ["--" + flag.replace("_", "-"), str(wert)]
    return argv


def _paper_flags():
    """Die zwei neuen Optionsnamen (Konzept/Hauptplan) aus dem ECHTEN Parser."""
    p = gs.build_parser()
    optionen = [o for a in p._actions for o in a.option_strings]  # noqa: SLF001
    konzept = next((o for o in optionen if "konzept" in o.lower()), None)
    hauptplan = next((o for o in optionen if "hauptplan" in o.lower()), None)
    return konzept, hauptplan


def _starter_run(monkeypatch, argv, rec=None, ticket=True):
    rec = rec or _StarterRecorder()
    monkeypatch.setattr(gs, "_starte_lauf", rec)
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Start braucht einen Ticket-Ordner.
    if ticket:
        monkeypatch.setattr(gs, "REPO_ROOT", _ticket_ordner(
            os.path.dirname(argv[argv.index("--build-out-dir") + 1])))
    # Quittungen bleiben unter tmp_path: kein Vorlauf aus einem anderen Test.
    monkeypatch.setattr(gs, "_LAUF_DIR", os.path.join(
        os.path.dirname(argv[argv.index("--build-out-dir") + 1]),
        "graph_laeufe"))
    return gs.main(argv), rec


def test_bsp4_startparser_kennt_konzept_und_hauptplan_angaben():
    konzept, hauptplan = _paper_flags()
    assert konzept, "keine Start-Angabe fuer das Konzept-Papier am Parser"
    assert hauptplan, "keine Start-Angabe fuer das Hauptplan-Papier am Parser"


def test_bsp4_fehlende_papiere_starten_nicht_und_nennen_was_fehlt(
        tmp_path, monkeypatch, capsys):
    argv = _starter_basis(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf")
    rc, rec = _starter_run(monkeypatch, argv)
    assert rc == 2, "ohne Konzept/Hauptplan darf der Lauf nicht starten"
    assert rec.calls == [], "es lief eine externe Wirkung trotz fehlender Papiere"
    err = capsys.readouterr().err.lower()
    assert "konzept" in err, err
    assert "hauptplan" in err, err


def test_bsp4_nur_ein_papier_fehlt_wird_genannt(tmp_path, monkeypatch, capsys):
    konzept, _ = _paper_flags()
    assert konzept
    k_datei = tmp_path / "konzept.md"
    k_datei.write_text("Konzept", encoding="utf-8")
    argv = _starter_basis(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf")
    argv += [konzept, str(k_datei)]
    rc, rec = _starter_run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []
    assert "hauptplan" in capsys.readouterr().err.lower()


def test_bsp4_mit_papieren_gehen_sie_an_den_graphen(tmp_path, monkeypatch):
    konzept, hauptplan = _paper_flags()
    assert konzept and hauptplan
    k_datei = tmp_path / "konzept.md"
    k_datei.write_text("Konzept", encoding="utf-8")
    h_datei = tmp_path / "hauptplan.md"
    h_datei.write_text("Hauptplan", encoding="utf-8")
    argv = _starter_basis(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf")
    argv += [konzept, str(k_datei), hauptplan, str(h_datei)]
    rc, rec = _starter_run(monkeypatch, argv)
    assert rc == 0
    graph = rec.calls[0]
    assert graph[graph.index(konzept) + 1] == str(k_datei)
    assert graph[graph.index(hauptplan) + 1] == str(h_datei)


def test_bsp4_ohne_vorfeldtor_kein_papier_zwang(tmp_path, monkeypatch):
    """R4: ohne ausdruecklichen Alias bleiben die Papier-Angaben Pflicht."""
    argv = _starter_basis(tmp_path)                     # kein Vorfeld-Tor
    rc, rec = _starter_run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []


# =========================================================================== #
# Beispiel 5 — Start ohne Vorfeld-Tor: Knotenfolge unveraendert
# =========================================================================== #


def test_bsp5_route_nach_plan_ohne_vorfeldtor_unveraendert():
    from langgraph.graph import END
    assert gp.route_nach_plan({"plan_block_grund": "unsauber"}) == END
    assert gp.route_nach_plan({"bau_go_tor_scharf": True,
                               "vorfeld_tor_scharf": False}) == "build_node"
    assert gp.route_nach_plan({"bau_go_tor_scharf": False}) == "build_node"


def test_bsp5_altpfad_ohne_vorfeld_ruft_kein_treue():
    """Ohne scharfes Vorfeld-Tor laeuft exakt der Altpfad: build/test/pruefen,
    kein kontra.py und kein treue-Aufruf."""
    cp_dir = _runtime_dir()
    aufrufe = []

    def runner(cmd, *a, **k):
        aufrufe.append([str(c) for c in cmd])
        if str(gp.GEGENCHECK_SCRIPT) in [str(c) for c in cmd]:
            return FakeCompletedProcess(0, json.dumps({
                "native": "claude", "native_key": "claude",
                "findings": [_pruefer(0, "m1", True)],
                "exit_verdict": "GO"}))
        return FakeCompletedProcess(0, "")

    state = _graph_state(cp_dir)                        # vorfeld/baugo aus
    # #5342: die Station pruefung verlangt laut Tafel ein Plan-Papier; der Test
    # prueft den Altpfad (build/test/pruefen), darum ein Wegwerf-Plan mitgeben.
    plan = cp_dir / "plan.md"
    plan.write_text("# Plan\n", encoding="utf-8")
    state["plan_docs"] = [str(plan)]
    try:
        with patch.object(gp, "_current_head_sha", lambda cwd: "deadbeef"), \
                patch.object(subprocess, "run", side_effect=runner):
            gp.run(state, vorfeld_alias="aus")  # ausdrueckliche TEST-Ausnahme R13
    finally:
        shutil.rmtree(cp_dir, ignore_errors=True)

    assert len(aufrufe) == 3, "build/test/pruefen — kein vierter Aufruf"
    for cmd in aufrufe:
        assert "treue" not in cmd, "Treue-Schritt lief ohne Vorfeld-Tor"
        assert str(gp.KONTRA_SCRIPT) not in cmd, "Kontra lief ohne Vorfeld-Tor"


def test_bsp5_start_ohne_vorfeld_reicht_kein_vorfeld_und_kein_treue_durch(
        tmp_path, monkeypatch):
    argv = _starter_basis(tmp_path)
    argv += ["--vorfeld-tor", "aus"]
    rc, rec = _starter_run(monkeypatch, argv)
    assert rc == 0
    graph = rec.calls[0]
    optionen = [str(t) for t in graph if str(t).startswith("--")]
    assert graph[graph.index("--vorfeld-tor") + 1] == "aus"
    assert not any(w in o.lower() for o in optionen
                   for w in ("treue", "konzept", "hauptplan")), \
        "ohne Vorfeld-Tor wird kein Treue-/Papier-Schalter durchgereicht: %s" % optionen


# =========================================================================== #
# Go-Frage bleibt rein
# =========================================================================== #


def test_bau_go_frage_ist_rein_und_liest_die_treue_felder():
    state = _treue_state()
    state.update({
        "treue_geprueft_von": "2 von 2",
        "treue_vermerk": "Treue-Prüfung: geprüft von 2 von 2",
        "treue_berichte": "plan/_runtime/W-GRAPH-TREUE-KNOTEN-1_treue.json",
        "treue_platz0_modell": "claude-sonnet-5-5",
    })
    vorher = copy.deepcopy(state)
    erst = gp._antwort_halt_frage(state)
    zweit = gp._antwort_halt_frage(state)
    assert state == vorher, "_antwort_halt_frage hat den State veraendert"
    assert erst == zweit
    assert erst.get("treue_geprueft_von") == "2 von 2"
    assert "Treue-Prüfung: geprüft von 2 von 2" in erst.get("treue_vermerk", "")
    assert erst.get("treue_berichte") == \
        "plan/_runtime/W-GRAPH-TREUE-KNOTEN-1_treue.json"
    assert erst.get("treue_platz0_modell") == "claude-sonnet-5-5"


# --------------------------------------------------------------------------- #
# E4 (Ticket #1035, Akte 47, Fall 56-t970): `keins` ohne Ziel-Karte
# --------------------------------------------------------------------------- #

_KARTE_NICHT_ABGENOMMEN = (
    "# BAUPLAN — X\n\n## Ziel-Karte\n\n| **Versuchsobjekt** | keins |\n\n"
    "- **Z1** Etwas im Wortlaut.\n")


def _keins_state(tmp_path, text, welle_id="TEST-treue-keins"):
    plan = tmp_path / "BAUPLAN_X.md"
    plan.write_text(text, encoding="utf-8")
    return _treue_state(welle_id, konzept_doc="keins", hauptplan_doc=str(plan),
                        plan_docs=[str(plan)])


def test_bsp9_keins_ohne_ziel_karte_bricht_laut_ab_ohne_kontra_treue(tmp_path, capsys):
    state = _keins_state(tmp_path, "# BAUPLAN — X\n\nEinzel-Welle, keine Karte.\n")
    aufrufe = []
    with patch.object(subprocess, "run",
                      side_effect=lambda cmd, *a, **k: aufrufe.append(cmd)):
        out = gp.treue_node(state)
    assert aufrufe == [], "kontra.py treue darf nicht laufen: %s" % aufrufe
    grund = out.get("vorfeld_block_grund")
    assert grund and grund.startswith(
        "Ziel-Karte fehlt — für eine Einzel-Welle ohne Konzept die Zeile "
        "„entfällt, Stufe klein, weil …“ eintragen")
    assert state["hauptplan_doc"] in grund
    assert out.get("treue_entfaellt_grund") is None
    assert "[VORFELD-TREUE] " + grund in capsys.readouterr().err


def test_bsp9_keins_mit_stufe_klein_treue_entfaellt_laut(tmp_path, capsys):
    state = _keins_state(
        tmp_path, "# BAUPLAN — X\n\n## Ziel-Karte\n\n"
        "entfällt, Stufe klein, weil Einzel-Welle ohne Konzept\n")
    aufrufe = []
    with patch.object(subprocess, "run",
                      side_effect=lambda cmd, *a, **k: aufrufe.append(cmd)):
        out = gp.treue_node(state)
    assert aufrufe == []
    assert out.get("vorfeld_block_grund") is None
    grund = out.get("treue_entfaellt_grund")
    assert grund and "Stufe klein" in grund
    assert "[VORFELD-TREUE] " + grund in capsys.readouterr().err


def test_bsp9_freigabe_verweigert_bei_entfallener_treue_nicht():
    # Lesart: treue_stand None + gesetzter treue_entfaellt_grund => kein
    # Freigabe-Verweigerungsgrund (siehe plan_gegencheck_node, `treue_entfaellt`).
    quelle = Path(gp.__file__).read_text(encoding="utf-8")
    assert ("treue_entfaellt = (treue_stand is None\n"
            "                      and isinstance(treue_entfaellt_grund, str)") in quelle
    assert "and not treue_entfaellt" in quelle


def test_e4_karte_da_nicht_abgenommen_endet_mit_kontra_wortlaut(tmp_path, berichte):
    state = _keins_state(tmp_path, _KARTE_NICHT_ABGENOMMEN, berichte.welle_id)
    wortlaut = ("FEHLER: Kein Konzept: Ziel-Karte nicht von Hans abgenommen — "
                "keine Prüfung (braucht genau ein Konzept oder abgenommene Ziel-Karte).")
    aufrufe = []

    def runner(cmd, *a, **k):
        aufrufe.append([str(c) for c in cmd])
        return FakeCompletedProcess(1, "", wortlaut + "\n")

    with patch.object(subprocess, "run", side_effect=runner):
        out = gp.treue_node(state)
    assert len(aufrufe) == 1 and "treue" in aufrufe[0]
    grund = out.get("vorfeld_block_grund")
    assert grund and "Ziel-Karte nicht von Hans abgenommen" in grund.split("\n")[0]
    assert "treue_entfaellt_grund" not in out


def test_e4_lauf_mit_konzept_behaelt_die_treue(berichte):
    state = _treue_state(berichte.welle_id)
    out, aufrufe = _node(state, berichte, 0, _zwei_von_zwei())
    assert len(aufrufe) == 1
    assert out.get("treue_geprueft_von") == "2 von 2"
    assert out.get("treue_entfaellt_grund") is None
