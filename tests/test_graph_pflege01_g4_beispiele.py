"""Ticket #3340 (SYS-GRAPH-PFLEGE-01, Welle G4 / W-BAU-STILLE): ein Bau-Abbruch
mit Grund "still" und Commit dieser Runde ist kein Bau-Fehler.

Beispiel-Tests zu den Beispielen 1-12 aus dem Bauplan der Welle (Abschnitt
"Beispiele"; abgenommen in der Sitzung 2026-12-01, Halte-Tafel beispiele=aus,
Pruefziffer 9e7cffa65464). Geschrieben VOR dem Bau (E1-E4); der Bauer behandelt
diese Datei als schreibgeschuetzt. Kein Modell-, Netz- oder Hintergrund-Aufruf,
keine Zeitgrenze.

Attrappen: `build.run_adapter` (Beispiel 6), der Unterprozess-Aufruf von
`build.py` in `build_node` (Beispiel 7, 10, 12) und, wo das Beispiel es
verlangt, `e4_testbeleg_fehlt` / `_check_test_gate` / `run` (Beispiel 1-3, 8).
Beispiel 10 und 12 fahren die ECHTE Knoten-Kette (`build_node`, `commit_node`,
`test_node`, `eskalation_node`, Routen, `classify`) in einem Wegwerf-Git-Ordner;
ersetzt sind nur der Bau-Helfer und der Testbefehl (kleine Testdatei ueber
`test_path`). Das Test-Ergebnis stammt aus dem echten `test_node`, es wird nie
in den Zustand geschrieben.
"""

import contextlib
import io
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import build  # noqa: E402
import eskalation as es  # noqa: E402
import graph_prototype_w_graph2 as g  # noqa: E402
import graph_telemetrie as gt  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die echte Knoten-Kette (build_node, commit_node, test_node, "
                         "eskalation_node) laeuft gegen einen Wegwerf-Git-Ordner mit echtem "
                         "git und echtem pytest-Lauf; Attrappen fuer Git oder pytest "
                         "belegten die Kette nicht",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

#: Die stdout-Zeile aus Beispiel 6 (Adapter-Abbruch "still").
STILL_ZEILE = json.dumps({
    "adapter_exit": 1, "abbruch_grund": "still",
    "abbruch_beleg": "still (Abriss, Antwort begonnen)",
    "cli": "opencode", "model": "m",
}, ensure_ascii=False)

ESKALATIONS_SATZ = "Bau-Exit 1 (Abbruch still), Ergebnis dieser Runde vorhanden"


# --------------------------------------------------------------------------- #
# Hilfen (wie in tests/test_quittung_1528_beispiele.py)
# --------------------------------------------------------------------------- #
def _state(**kw):
    """Zustand einer Wegwerf-Welle mit eingeschalteter Eskalation: Exit 1, Grund
    "still", Commit dieser Runde, Test gruen (Ausgangslage der Beispiele 1-4)."""
    state = dict(
        welle_id="TEST-g4-3340", set_id="ticket-3340", native="claude",
        build_cli="opencode", build_model="gescheitert",
        build_task_file="task.md", build_out_dir="out",
        build_returncode=1, bau_adapter_abbruch="still",
        test_returncode=0, test_gate_ok=True,
        test_commit_sha="abc", test_path="tests", prompt_file="audit.md",
        eskalation_aktiv=True, letzte_quelle="test",
        versuche_inhalt=0, versuche_infra=0, versuche_stale=0,
        bau_commits_vor_runde=0, bau_commits=1,
    )
    state.update(kw)
    return state


def _eskalieren(monkeypatch, state):
    """`eskalation_node` mit gruenem Test-Gate (kein Git-Aufruf)."""
    monkeypatch.setattr(g, "_check_test_gate", lambda s: (True, "ok"))
    return g.eskalation_node(state)


def _situation(updates):
    return updates["eskalation_log"][-1]["situation"]


def _ohne_zeit(updates):
    """Entscheidung ohne den Zeitstempel des Log-Eintrags (zum Vergleichen)."""
    log = [{k: v for k, v in e.items() if k != "zeit"}
           for e in updates["eskalation_log"]]
    return dict(updates, eskalation_log=log)


def _build_laufen(tmp_path, res):
    """`build.cmd_build` mit Attrappen-Adapter, der `res` liefert.

    Rueckgabe: (Exit-Code, stdout, stderr).
    """
    def fake_run_adapter(cli_, model_, prompt_file, timeout, effort=None, **kw):
        return dict(res, cli=cli_, model=model_)

    aufgabe = tmp_path / "task.txt"
    aufgabe.write_text("Baue eine Datei.\n", encoding="utf-8")
    out_dir = tmp_path / "out"
    out_dir.mkdir(exist_ok=True)
    args = types.SimpleNamespace(
        cli="opencode", model="openai/gpt-6.1-sol", task_file=str(aufgabe),
        out_dir=str(out_dir), effort=None, timeout=5)
    out, err = io.StringIO(), io.StringIO()
    orig = build.run_adapter
    build.run_adapter = fake_run_adapter
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = build.cmd_build(args)
    finally:
        build.run_adapter = orig
    return code, out.getvalue(), err.getvalue()


def _build_node_mit_stdout(monkeypatch, state, rc, stdout):
    """`build_node` mit Attrappe fuer den Unterprozess `build.py`."""
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, rc, stdout, "")

    monkeypatch.setattr(g.subprocess, "run", fake_run)
    monkeypatch.setattr(g, "_current_head_sha", lambda *a: "abc")
    return g.build_node(state)


def _letzte_json_zeile(stdout):
    zeilen = [z for z in stdout.splitlines() if z.strip()]
    assert zeilen, "stdout ist leer"
    obj = json.loads(zeilen[-1])
    assert isinstance(obj, dict)
    return obj


# --------------------------------------------------------------------------- #
# E3 - Wertung: Beispiele 1-5, 9, 11
# --------------------------------------------------------------------------- #
def test_beispiel_1_still_mit_commit_gruen_nach_test(monkeypatch, capsys):
    """Beispiel 1 (wörtlich): Gegeben `build_returncode=1`,
    `bau_adapter_abbruch="still"`, `bau_commits_vor_runde=0`, `bau_commits=1`,
    `test_returncode=0`, Test-Gate grün, `letzte_quelle="test"`, Eskalation an ·
    wenn `eskalation_node` entscheidet · dann Situation `GRUEN`,
    `naechstes_ziel="ende"`, kein `versuche_infra`, kein `versuche_inhalt`, kein
    `bau_wechsel_ausschluss`, kein `modell_wechsel`, kein `abbruch_grund`, und
    stderr enthält „Bau-Exit 1 (Abbruch still), Ergebnis dieser Runde
    vorhanden“."""
    updates = _eskalieren(monkeypatch, _state())
    assert _situation(updates) == "GRUEN"
    assert updates["naechstes_ziel"] == "ende"
    assert "versuche_infra" not in updates
    assert "versuche_inhalt" not in updates
    assert not updates.get("bau_wechsel_ausschluss")
    assert "modell_wechsel" not in updates
    assert "abbruch_grund" not in updates
    assert ESKALATIONS_SATZ in capsys.readouterr().err


def test_beispiel_2_still_mit_commit_roter_test_ist_inhalt(monkeypatch):
    """Beispiel 2 (wörtlich): Gegeben wie 1, aber `test_returncode=1` · wenn
    `eskalation_node` entscheidet · dann Situation `TEST_ROT` (nicht
    `BAU_FEHLER`), `versuche_inhalt` ist 1, es gibt kein `versuche_infra` und
    keinen Modell-Wechsel."""
    updates = _eskalieren(monkeypatch, _state(test_returncode=1))
    assert _situation(updates) == "TEST_ROT"
    assert updates["versuche_inhalt"] == 1
    assert "versuche_infra" not in updates
    assert "modell_wechsel" not in updates
    assert not updates.get("bau_wechsel_ausschluss")


def test_beispiel_3_still_ohne_commit_bleibt_bau_fehler(monkeypatch):
    """Beispiel 3 (wörtlich): Gegeben wie 1, aber `bau_commits=0` (kein Commit
    dieser Runde: weder Selbst-Commit noch `commit_node`-Commit) · wenn
    `eskalation_node` entscheidet · dann Situation `BAU_FEHLER` mit der ersten
    Stufe von heute (Ziel `bauen`, Achse `effort`, Richtung `hoch`, Zähler
    `inhalt`), unverändert zur Entscheidung ohne das neue Feld.
    Gegenprobe: `bau_commits_vor_runde=None` (nicht gemessen) ergibt ebenfalls
    `BAU_FEHLER`."""
    # Die "erste Stufe von heute" steht in der Reaktions-Tabelle; der Test
    # nagelt sie dort fest, damit "Richtung hoch" nicht nur im Text steht.
    erste_stufe = es.DEFAULT_REAKTIONEN["BAU_FEHLER"][0]
    assert (erste_stufe["ziel"], erste_stufe["achse"], erste_stufe["richtung"],
            erste_stufe["zaehler"]) == ("bauen", "effort", "hoch", "inhalt")

    mit_feld = _eskalieren(monkeypatch, _state(bau_commits=0))
    assert _situation(mit_feld) == "BAU_FEHLER"
    assert mit_feld["naechstes_ziel"] == "bauen"
    eintrag = mit_feld["eskalation_log"][-1]
    assert eintrag["achse"] == "effort" and eintrag["stufe"] == 1
    assert mit_feld["versuche_inhalt"] == 1
    assert "versuche_infra" not in mit_feld

    ohne_feld_state = _state(bau_commits=0)
    del ohne_feld_state["bau_adapter_abbruch"]
    ohne_feld = _eskalieren(monkeypatch, ohne_feld_state)
    assert _ohne_zeit(mit_feld) == _ohne_zeit(ohne_feld)

    nicht_gemessen = _eskalieren(monkeypatch, _state(bau_commits_vor_runde=None))
    assert _situation(nicht_gemessen) == "BAU_FEHLER"


def _state_ohne(**kw):
    """`_state` ohne das Feld `bau_adapter_abbruch` (Wert `"fehlt"`)."""
    state = _state(**{k: v for k, v in kw.items() if v != "fehlt"})
    if kw.get("bau_adapter_abbruch") == "fehlt":
        del state["bau_adapter_abbruch"]
    return state


@pytest.mark.parametrize("grund", ["notbremse", "kreist", "claude_result_is_error",
                                   None, "fehlt"])
def test_beispiel_4_anderer_grund_bleibt_bau_fehler(monkeypatch, grund):
    """Beispiel 4 (wörtlich): Gegeben wie 1, aber `bau_adapter_abbruch` ist
    `"notbremse"`, `"kreist"`, `"claude_result_is_error"`, `None` oder fehlt ·
    wenn `eskalation_node` entscheidet · dann ist die Situation je
    `BAU_FEHLER`, unverändert."""
    updates = _eskalieren(monkeypatch, _state_ohne(bau_adapter_abbruch=grund))
    assert _situation(updates) == "BAU_FEHLER"
    assert updates["naechstes_ziel"] == "bauen"
    assert updates["versuche_inhalt"] == 1
    assert "modell_wechsel" not in updates


def test_beispiel_5_bestand_exit3_mit_commit_bleibt_gruen(monkeypatch, capsys):
    """Beispiel 5, Bestandsteil (wörtlich): Gegeben `build_returncode=3`,
    Commit in dieser Runde (wie Beispiel 1 aus #1528) · wenn `eskalation_node`
    entscheidet · dann `GRUEN` wie bisher; und `bau_ergebnis_ohne_quittung`
    bleibt für `build_returncode=1` `False`."""
    updates = _eskalieren(monkeypatch, _state(build_returncode=3,
                                              bau_adapter_abbruch=None))
    assert _situation(updates) == "GRUEN"
    assert updates["naechstes_ziel"] == "ende"
    assert "versuche_infra" not in updates
    assert "ohne Quittung, Ergebnis dieser Runde vorhanden" in capsys.readouterr().err
    assert es.bau_ergebnis_ohne_quittung(_state(build_returncode=3)) is True
    assert es.bau_ergebnis_ohne_quittung(_state(build_returncode=1)) is False


def test_beispiel_5_exit3_unveraendert():
    """Beispiel 5 (wörtlich), Verweis-Probe auf `bau_ergebnis_vorhanden`: der
    Exit-3-Fall mit Commit ist weiter ein vorhandenes Ergebnis, `bau_ergebnis_
    ohne_quittung` bleibt für `build_returncode=1` `False` (die bestehenden
    Tests `tests/test_eskalation.py:2130-2150` und
    `tests/test_quittung_1528_beispiele.py` laufen unverändert grün)."""
    exit3 = _state(build_returncode=3, bau_adapter_abbruch=None)
    assert es.bau_ergebnis_ohne_quittung(exit3) is True
    assert es.bau_ergebnis_vorhanden(exit3) is True
    # Exit 3 ohne Commit dieser Runde bleibt ohne Ergebnis.
    assert es.bau_ergebnis_vorhanden(dict(exit3, bau_commits=0)) is False
    # Exit 1 ist für die alte Funktion weiter `False`; "still" hebt nur über
    # `bau_ergebnis_vorhanden`.
    exit1 = _state(build_returncode=1)
    assert es.bau_ergebnis_ohne_quittung(exit1) is False
    assert es.bau_ergebnis_vorhanden(exit1) is True


def test_beispiel_9_kein_modell_frei_geht_vor():
    """Beispiel 9 (wörtlich): Gegeben `build_returncode=1`,
    `bau_adapter_abbruch="still"`, Commit in dieser Runde,
    `bau_wahl_lage="kein_modell_frei"` · wenn `classify` läuft · dann bleibt es
    `BAU_KEIN_MODELL` (der Zweig steht vor dem Bau-Fehler-Zweig,
    `eskalation.py:1369-1371`; Reihenfolge unverändert)."""
    state = _state(bau_wahl_lage="kein_modell_frei")
    assert es.classify(state, None, "test") is es.Situation.BAU_KEIN_MODELL


def test_beispiel_11_alt_zustand_ohne_feld(monkeypatch):
    """Beispiel 11 (wörtlich): Gegeben ein Alt-Zustand ohne das Feld
    `bau_adapter_abbruch` (Checkpoint vor der Welle), `build_returncode=1`,
    Commit in dieser Runde · wenn `eskalation_node` entscheidet · dann
    `BAU_FEHLER` wie heute (kein Absturz, `state.get`)."""
    state = _state()
    del state["bau_adapter_abbruch"]
    assert "bau_adapter_abbruch" not in state
    updates = _eskalieren(monkeypatch, state)
    assert _situation(updates) == "BAU_FEHLER"
    assert updates["naechstes_ziel"] == "bauen"


# --------------------------------------------------------------------------- #
# E1 - build.py meldet den Grund: Beispiel 6
# --------------------------------------------------------------------------- #
def _res_still():
    return {"adapter_exit": 1, "raw_output": "", "returncode": None, "error": "",
            "abbruch_grund": "still",
            "abbruch_beleg": "still (Abriss, Antwort begonnen)",
            "run_status": None, "zustand": None,
            "strukturierter_fehler": False, "strukturierter_fehler_text": "",
            "strukturierter_fehler_art": ""}


def test_beispiel_6_build_meldet_abbruch_grund(tmp_path):
    """Beispiel 6 (wörtlich): Gegeben `build.cmd_build` mit Attrappen-Adapter
    (`adapter_exit` 1, `meta.abbruch_grund="still"`, `abbruch_beleg="still
    (Abriss, Antwort begonnen)"`) · wenn `build.py` läuft · dann ist der Exit 1,
    die letzte nicht leere stdout-Zeile ist ein JSON-Objekt mit
    `"abbruch_grund": "still"`, `"adapter_exit": 1`, `"cli"`, `"model"`, und die
    Fehlerzeile auf stderr trägt unverändert den Wortlaut „FEHLER:
    Adapter-Lauf fehlgeschlagen (Exit 1) — Grund: still …“. Gegenprobe: ein
    belegtes Kontingent-Ende (Exit 7) und der Erfolgs-Pfad (Exit 0) schreiben
    dieselbe stdout-Ausgabe wie heute."""
    code, stdout, stderr = _build_laufen(tmp_path, _res_still())
    assert code == 1
    obj = _letzte_json_zeile(stdout)
    assert obj["abbruch_grund"] == "still"
    assert obj["adapter_exit"] == 1
    assert obj["cli"] == "opencode"
    assert obj["model"] == "openai/gpt-6.1-sol"
    assert ("FEHLER: Adapter-Lauf fehlgeschlagen (Exit 1) — Grund: still"
            in stderr), stderr

    # Gegenprobe Exit 7: belegtes Kontingent-Ende, stdout bleibt leer wie heute.
    kontingent = dict(_res_still(), abbruch_grund=None, abbruch_beleg="",
                      run_status="run_error", returncode=1,
                      strukturierter_fehler=True,
                      strukturierter_fehler_text="rate limit exceeded (429)",
                      strukturierter_fehler_art="provider")
    code7, stdout7, stderr7 = _build_laufen(tmp_path, kontingent)
    assert code7 == build.EX_KONTINGENT
    assert "KONTINGENT-ENDE" in stderr7
    # Heute schreibt der Kontingent-Zweig auf stdout nur die Zeile(n) der
    # Ausfall-Akte (`[befunde] ...`, `_zaehle_stillen_ausfall`) und kein JSON.
    assert [z for z in stdout7.splitlines() if z.strip()
            and not z.startswith("[befunde] ")] == []

    # Gegenprobe Exit 0: der Erfolgs-Bericht ist Wort fuer Wort der von heute
    # (Erwartung aus `build.py` cmd_build, Abschnitt "report = {...}" vor
    # `return EX_OK`: gemeldet, cli, model, bau_freigabe, bau_freigabe_override,
    # returncode, run_status, abbruch_grund; `json.dumps`
    # mit `ensure_ascii=False`, ein Zeilenumbruch).
    roh = "Ich baue.\n%s\n%s\n%s\nfertig." % (
        build.BUILD_BEGIN, json.dumps({"files": [{"path": "sub/a.py"}]}),
        build.BUILD_END)
    erfolg = {"adapter_exit": 0, "raw_output": roh, "returncode": 0, "error": ""}
    code0, stdout0, _err0 = _build_laufen(tmp_path, erfolg)
    assert code0 == 0
    erwartet0 = {
        "gemeldet": [{"path": "sub/a.py"}],
        "cli": "opencode",
        "model": "openai/gpt-6.1-sol",
        "bau_freigabe": "bau,pruefung,recon",  # heutiger Wert: Freigabe-Eintrag des Modells (cmd_build)
        "bau_freigabe_override": None,
        "returncode": 0,
        "run_status": None,
        "abbruch_grund": None,
    }
    assert stdout0 == json.dumps(erwartet0, ensure_ascii=False) + "\n"
    assert json.loads(stdout0) == erwartet0


# --------------------------------------------------------------------------- #
# E2 - der Graph merkt sich den Grund: Beispiel 7
# --------------------------------------------------------------------------- #
def test_beispiel_7_build_node_transportiert_grund(monkeypatch):
    """Beispiel 7 (wörtlich): Gegeben `build_node` mit Attrappe für den
    Unterprozess (`returncode` 1, stdout trägt die Zeile aus Beispiel 6) · wenn
    er läuft · dann enthält die Rückgabe `bau_adapter_abbruch == "still"` und
    `build_returncode == 1`. Gegenproben: stdout leer oder unlesbar → `None`;
    Zeile ohne Feld → `None`; ein Folge-Lauf mit `returncode` 0 und altem
    `bau_adapter_abbruch="still"` im State → Rückgabe setzt es auf `None`;
    Exit 3 mit Meldung (#1528) liefert weiter `bau_meldung` und kein
    `bau_adapter_abbruch`."""
    basis = _state(build_returncode=None, bau_adapter_abbruch=None,
                   bau_commits=0)
    del basis["bau_adapter_abbruch"]

    erg = _build_node_mit_stdout(monkeypatch, dict(basis), 1, STILL_ZEILE + "\n")
    assert erg["bau_adapter_abbruch"] == "still"
    assert erg["build_returncode"] == 1

    for stdout in ("", "keine json zeile\n",
                   json.dumps({"adapter_exit": 1, "cli": "opencode"}) + "\n"):
        erg = _build_node_mit_stdout(monkeypatch, dict(basis), 1, stdout)
        assert erg.get("bau_adapter_abbruch") is None, stdout
        assert erg["build_returncode"] == 1

    # Folge-Lauf: Exit 0 loescht die alte Marke ausdruecklich.
    alt = dict(basis, bau_adapter_abbruch="still")
    erg = _build_node_mit_stdout(monkeypatch, alt, 0, "")
    assert "bau_adapter_abbruch" in erg and erg["bau_adapter_abbruch"] is None
    assert erg["build_returncode"] == 0

    # Exit 3 mit Meldung (#1528): Meldung ja, Grund nein.
    meldung = json.dumps({"gemeldet": [], "meldung": "Nichts zu ändern."},
                         ensure_ascii=False) + "\n"
    erg = _build_node_mit_stdout(monkeypatch, dict(basis), 3, meldung)
    assert erg["bau_meldung"] == "Nichts zu ändern."
    assert erg.get("bau_adapter_abbruch") is None
    assert erg["build_returncode"] == 3


# --------------------------------------------------------------------------- #
# E4 - alle Leser nehmen dieselbe Wertung: Beispiel 8
# --------------------------------------------------------------------------- #
def _lauf_ende_exit(monkeypatch, final_state):
    """Exit-Code aus dem Lauf-Ende von `main` (`build_ok`): `run` liefert den
    fertigen Zustand einer Wegwerf-Welle, kein Unterprozess, kein Git."""
    monkeypatch.setattr(g, "run", lambda state, *a, **k: dict(final_state))
    monkeypatch.setattr(g.subprocess, "run",
                        lambda *a, **k: pytest.fail("kein Prozessstart"))
    monkeypatch.setattr(g, "_check_test_gate", lambda s: (True, "ok"))
    return g.main(["--welle-id", "TEST-g4-3340", "--set-id", "ticket-3340",
                   "--build-cli", "opencode", "--build-model", "m",
                   "--build-task-file", "t.md", "--build-out-dir", "o",
                   "--test-path", "p.py", "--native", "claude",
                   "--prompt-file", "x.md", "--konzept-doc", "keins",
                   "--hauptplan-doc", "keins"])


def test_beispiel_8_leser_nehmen_dieselbe_wertung(monkeypatch, capsys):
    """Beispiel 8 (wörtlich): Gegeben `build_returncode=1`,
    `bau_adapter_abbruch="still"`, `bau_commits_vor_runde=0`, `bau_commits=1`,
    `test_returncode=0`, `test_gate_ok=True`, `pruefen_returncode=0`,
    `pruefen_verdict="GO"`, Ticket-Welle · wenn `_abschluss_bereit` gelesen
    wird · dann `True`; Gegenproben: `bau_commits=0` → `False`, Grund
    `"notbremse"` → `False`. Dasselbe für `graph_telemetrie.ausgang`
    (`pruefen_returncode=0`): `"durchgelaufen"`, bei den Gegenproben
    `"fehlgeschlagen"`; und für die Bau-Prüfung im Lauf-Ende von `main`
    (`build_ok`)."""
    # Der Test-Beleg (pytest-Umfang) ist nicht Gegenstand dieses Beispiels.
    monkeypatch.setattr(g, "e4_testbeleg_fehlt", lambda s: None)
    state = dict(
        welle_id="ticket-3340", build_returncode=1,
        bau_adapter_abbruch="still", bau_commits_vor_runde=0, bau_commits=1,
        test_returncode=0, test_gate_ok=True, pruefen_returncode=0,
        pruefen_verdict="GO",
    )
    ohne_commit = dict(state, bau_commits=0)
    notbremse = dict(state, bau_adapter_abbruch="notbremse")

    # 1. `_abschluss_bereit` (auch von graph_starter.py gelesen)
    assert g._abschluss_bereit(state) is True
    assert g._abschluss_bereit(ohne_commit) is False
    assert g._abschluss_bereit(notbremse) is False

    # 2. Telemetrie `ausgang`
    assert gt.ausgang(state) == "durchgelaufen"
    assert gt.ausgang(ohne_commit) == "fehlgeschlagen"
    assert gt.ausgang(notbremse) == "fehlgeschlagen"

    # 3. Lauf-Ende von `main` (`build_ok`): Wegwerf-Welle, sonst alles gruen.
    ende = dict(state, welle_id="TEST-g4-3340", test_commit_sha="abc")
    assert _lauf_ende_exit(monkeypatch, ende) == 0
    assert _lauf_ende_exit(monkeypatch, dict(ende, bau_commits=0)) == 1
    assert _lauf_ende_exit(monkeypatch,
                           dict(ende, bau_adapter_abbruch="notbremse")) == 1
    capsys.readouterr()


# --------------------------------------------------------------------------- #
# E5 - Durchlauf der echten Kette (Plattform-Karte): Beispiele 10 und 12
# --------------------------------------------------------------------------- #
WELLE = "ticket-4711"
GRUEN_DATEI = "def test_probe():\n    assert True\n"
ROT_DATEI = "def test_probe():\n    assert False\n"


def _git(wurzel, *args):
    cp = subprocess.run(["git", "-C", str(wurzel), *args], capture_output=True,
                        text=True, encoding="utf-8", errors="replace",
                        **verborgen_kwargs())
    assert cp.returncode == 0, cp.stdout + cp.stderr
    return cp


def _kopf(wurzel):
    return _git(wurzel, "rev-parse", "HEAD").stdout.strip()


def _wegwerf_ordner(tmp_path, monkeypatch, test_gruen):
    """Echter Git-Ordner `<tmp>/4711` auf `ticket/4711-probe` mit einer schon
    eingecheckten kleinen Testdatei (gruen: `assert True`, rot: `assert False`),
    einer versionierten Datei `a.txt` und nichts Offenem (Fixture wie
    `ticket_ordner` in `tests/test_graph_commit_knoten_1266.py`,
    `_require_test_welle` ausgeschaltet)."""
    for name, wert in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"),
                       ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
        monkeypatch.setenv(name, wert)
    monkeypatch.setenv("KS_CODEX_GLOBAL_AGENTS", str(tmp_path / "keine_globale.md"))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    wurzel = tmp_path / "4711"
    wurzel.mkdir()
    _git(wurzel, "init", "-q", "-b", "ticket/4711-probe")
    (wurzel / "a.txt").write_text("alt\n", encoding="utf-8")
    (wurzel / "test_probe.py").write_text(
        GRUEN_DATEI if test_gruen else ROT_DATEI, encoding="utf-8")
    # Der echte pytest-Lauf legt `.pytest_cache` an; das ist kein Bau-Ergebnis.
    (wurzel / ".gitignore").write_text(".pytest_cache/\n__pycache__/\n",
                                       encoding="utf-8")
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "Anfang")
    assert _git(wurzel, "status", "--porcelain").stdout.strip() == ""
    return wurzel


#: Marke: stdout/stderr stammen aus einem ECHTEN `build.cmd_build`-Lauf mit
#: Modell-Ausgabe ohne verwertbaren Umschlag (Quittung fehlt, `_envelope_dict`-Fall).
ECHTER_EXIT3 = "<echter build.py-Lauf, Exit 3: Quittung fehlt>"


def _echter_exit3_lauf(tmp_path):
    """Laesst `build.cmd_build` (Attrappe nur fuer den Adapter) mit einer
    Modell-Ausgabe ohne Marker/Umschlag laufen und liefert, was build.py dabei
    wirklich schreibt: (Exit, stdout, stderr). Erwartung: Exit 3, stdout leer,
    stderr mit „FEHLER: keine verwertbare Quittung“ (build.py, Zweig
    `files is None` ohne Bauer-Meldung)."""
    tmp_path.mkdir()
    roh = "Ich habe die Aufgabe erledigt und alles committet."
    code, stdout, stderr = _build_laufen(
        tmp_path, {"adapter_exit": 0, "raw_output": roh, "returncode": 0,
                   "error": ""})
    assert code == build.EX_ENVELOPE == 3
    assert "keine verwertbare Quittung" in stderr
    assert "BAUER-MELDUNG" not in stderr
    return code, stdout, stderr


def _kette_state(wurzel):
    """Anfangszustand der Kette: Ticket-Welle, Arbeitsbaum = Wegwerf-Ordner,
    Testbefehl = die kleine Testdatei (`test_path`)."""
    return {
        "welle_id": WELLE, "set_id": WELLE, "workspace_root": str(wurzel),
        "native": "claude", "build_cli": "opencode", "build_model": "m",
        "build_task_file": "task.md", "build_out_dir": "out",
        "test_path": "test_probe.py", "prompt_file": "audit.md",
        "eskalation_aktiv": True, "bau_commits": 0,
        "versuche_inhalt": 0, "versuche_infra": 0, "versuche_stale": 0,
    }


class _Weiche:
    """Ersatz fuer das Modul `subprocess` NUR im Namensraum des Graphen
    (`g.subprocess`): `run` beantwortet den `build.py`-Aufruf ueber `ersatz`,
    alles andere (git, das echte pytest in `test_node`) laeuft am echten
    `subprocess.run` des Moduls, ohne Fenster. Das Modul selbst bleibt
    unveraendert."""

    # Der Graph nutzt von `subprocess` nur `run` und `DEVNULL`.
    DEVNULL = subprocess.DEVNULL

    def __init__(self, ersatz):
        self._ersatz = ersatz

    def run(self, cmd, *args, **kwargs):
        antwort = self._ersatz(cmd)
        if antwort is not None:
            return antwort
        kwargs.pop("creationflags", None)
        return subprocess.run(cmd, *args, **kwargs, **verborgen_kwargs())


def _bau_ersatz(monkeypatch, wurzel, bau_aktion, rc, stdout, stderr=""):
    """Ersetzt NUR den `build.py`-Aufruf in `build_node` (Weiche wie
    `nur_git_echt` in `tests/test_graph_commit_knoten_1266.py`, hier als Proxy auf `g.subprocess`). `bau_aktion(wurzel)` laeuft
    waehrend des Aufrufs, also nach dem Eintritt von `build_node`. Alle anderen
    Aufrufe (git, das echte pytest in `test_node`) gehen an das echte
    `subprocess.run`."""
    aufrufe = []

    def ersatz(cmd):
        """Antwort fuer den `build.py`-Aufruf, sonst None (dann laeuft echt)."""
        if (isinstance(cmd, (list, tuple)) and len(cmd) > 1
                and cmd[1] == str(g.BUILD_SCRIPT)):
            aufrufe.append(list(cmd))
            bau_aktion(wurzel)
            return subprocess.CompletedProcess(cmd, rc, stdout, stderr)
        return None

    monkeypatch.setattr(g, "subprocess", _Weiche(ersatz))
    return aufrufe


def _selbst_commit(wurzel):
    """Variante a: der Bauer committet selbst (nach dem `bau_start_head`)."""
    (wurzel / "a.txt").write_text("vom Bauer\n", encoding="utf-8")
    _git(wurzel, "commit", "-q", "-am", "Bauer committet selbst")


def _schreibt_offen(wurzel):
    """Variante b: der Bauer schreibt (nach dem Eintritt von `build_node`) eine
    geaenderte versionierte und eine neue Datei, ohne zu committen."""
    (wurzel / "a.txt").write_text("vom Bauer, offen\n", encoding="utf-8")
    (wurzel / "neu.txt").write_text("neu vom Bauer\n", encoding="utf-8")


def _schreibt_nichts(wurzel):
    return None


def _kette(monkeypatch, wurzel, bau_aktion, rc, stdout, stderr=""):
    """Die echte Kette: `build_node` -> `route_nach_uebernahme` -> `commit_node`
    -> `route_nach_commit` -> `test_node` -> `eskalation_node` ->
    `route_nach_eskalation`. Das Test-Ergebnis stammt aus `test_node`, nie aus
    dem Zustand. Rueckgabe: (Zustand am Ende, Routen, Aufrufe von build.py)."""
    aufrufe = _bau_ersatz(monkeypatch, wurzel, bau_aktion, rc, stdout, stderr)
    state = _kette_state(wurzel)
    routen = []

    state.update(g.build_node(state))
    routen.append(g.route_nach_uebernahme(state))
    state.update(g.commit_node(state))
    routen.append(g.route_nach_commit(state))
    state.update(g.test_node(state))
    state.update(g.eskalation_node(state))
    routen.append(g.route_nach_eskalation(state))
    return state, routen, aufrufe


@pytest.mark.parametrize("fall", [
    # (Bau-Ersatz-Exit, stdout, Testdatei gruen?, Commit?, Situation, Route danach)
    ("exit1_still_commit_test_gruen", 1, STILL_ZEILE + "\n", True, True,
     "GRUEN", "pruefen_node"),
    ("exit1_still_commit_test_rot", 1, STILL_ZEILE + "\n", False, True,
     "TEST_ROT", None),
    ("exit3_commit_test_gruen", 3, ECHTER_EXIT3, True, True,
     "GRUEN", "pruefen_node"),
    ("exit1_still_ohne_commit", 1, STILL_ZEILE + "\n", True, False,
     "BAU_FEHLER", "build_node"),
], ids=lambda f: f[0] if isinstance(f, tuple) else None)
def test_beispiel_10_kette_exit1_still_und_exit3_zur_teststation(
        tmp_path, monkeypatch, fall):
    """Beispiel 10 (wörtlich, Durchlauf der echten Kette, Plattform-Karte):
    Gegeben ein Wegwerf-Git-Ordner mit einer kleinen, schon eingecheckten
    Testdatei (grün: `assert True`; rot: `assert False`), `state` mit
    `workspace_root` = dieser Ordner, `test_path` = diese Datei, `welle_id` und
    `set_id` einer Test-Welle; ein Bau-Ersatz im Unterprozess-Aufruf von
    `build_node`, der während des Laufs den Selbst-Commit des Bauers schreibt
    (Variante a) und Exit 1 samt der stdout-Zeile aus Beispiel 6
    (`abbruch_grund: still`) zurückgibt · wenn nacheinander laufen: echtes
    `build_node` → `route_nach_uebernahme` → echtes `commit_node` →
    `route_nach_commit` → echtes `test_node` → echtes `eskalation_node` →
    `route_nach_eskalation` · dann sind die Routen `commit_node`, `test_node`,
    danach `pruefen_node`, `test_returncode` kommt von `test_node` selbst (0 bei
    grüner Datei), die Situation ist `GRUEN`, `bau_commits` ist 1, und es gibt
    keinen Rück-Weg zu `build_node`. Rot-Lauf: dieselbe Kette mit der roten
    Testdatei ergibt `test_returncode` 1 aus `test_node` und `TEST_ROT` (kein
    `GRUEN`, kein `BAU_FEHLER`). Dieselbe Kette mit Exit 3 und Commit ergibt
    dieselben Routen. Gegenprobe: dieselbe Kette ganz ohne Commit endet in
    `BAU_FEHLER` und Route `build_node` (Neubau, wie heute)."""
    _name, rc, stdout, test_gruen, mit_commit, situation, route_ende = fall
    wurzel = _wegwerf_ordner(tmp_path, monkeypatch, test_gruen)
    kopf_vorher = _kopf(wurzel)
    aktion = _selbst_commit if mit_commit else _schreibt_nichts
    stderr = ""
    if stdout == ECHTER_EXIT3:
        rc, stdout, stderr = _echter_exit3_lauf(tmp_path / "bau_lauf")

    state, routen, aufrufe = _kette(monkeypatch, wurzel, aktion, rc, stdout,
                                    stderr)

    assert len(aufrufe) == 1, "build.py darf in der Kette genau einmal laufen"
    assert routen[0] == "commit_node"
    assert routen[1] == "test_node"
    assert state["build_returncode"] == rc
    if stderr:
        # Quittung-fehlt-Fall: keine Bauer-Meldung, `build_node` liest nur stdout.
        assert not state.get("bau_meldung")
    # Das Test-Ergebnis kommt aus dem echten `test_node` (echter pytest-Lauf).
    assert state["test_returncode"] == (0 if test_gruen else 1)
    assert state["letzte_quelle"] == "test"
    assert state["eskalation_log"][-1]["situation"] == situation
    if mit_commit:
        assert state["bau_commits"] == 1
        assert state["bau_commits"] > state["bau_commits_vor_runde"]
        assert _kopf(wurzel) != kopf_vorher
        assert state["test_commit_sha"] == _kopf(wurzel)
    else:
        assert state["bau_commits"] == 0
        assert _kopf(wurzel) == kopf_vorher
    if route_ende is not None:
        assert routen[2] == route_ende
    if situation == "GRUEN":
        assert routen[2] != "build_node"
        assert not state.get("abbruch_grund")
    else:
        assert state["eskalation_log"][-1]["situation"] != "GRUEN"


# Beispiel 12: der Bau-Ersatz committet nicht, er schreibt nur.
@pytest.mark.parametrize("fall", [
    # (Name, Bau-Ersatz schreibt?, Testdatei gruen?, Situation, Route danach)
    ("schreibt_offen_test_gruen", True, True, "GRUEN", "pruefen_node"),
    ("schreibt_offen_test_rot", True, False, "TEST_ROT", None),
    ("schreibt_nichts", False, True, "BAU_FEHLER", "build_node"),
], ids=lambda f: f[0] if isinstance(f, tuple) else None)
def test_beispiel_12_still_ohne_selbst_commit_commit_node_zaehlt(
        tmp_path, monkeypatch, fall):
    """Beispiel 12 (wörtlich): Gegeben die Kette aus Beispiel 10 (echte Knoten,
    Ersatz nur für Bau-Helfer und Testbefehl), aber der Bau-Ersatz committet
    nicht: er schreibt während seines Laufs (also nach dem Eintritt von
    `build_node`, der den Fingerabdruck der schon offenen Dateien in
    `bau_start_stand` erfasst) eine geänderte versionierte Datei und eine neue
    Datei in den Wegwerf-Git-Ordner und gibt Exit 1 mit Grund still zurück; vor
    dem Bau liegt nichts Offenes im Ordner · wenn `build_node` → `commit_node` →
    `test_node` laufen · dann schreibt `commit_node` den Commit, `bau_commits`
    liegt über `bau_commits_vor_runde` (Commit dieser Runde), und nach grüner
    Testdatei (echtes `test_node`) ist die Situation `GRUEN`, Route
    `pruefen_node`, kein Rück-Weg zu `build_node`; bei roter Testdatei
    `TEST_ROT`. Gegenprobe: der Bau-Ersatz schreibt nichts (nichts Offenes,
    `commit_node` schreibt keinen Commit, `bau_commits` unverändert) →
    `BAU_FEHLER`, Route `build_node`."""
    _name, schreibt, test_gruen, situation, route_ende = fall
    wurzel = _wegwerf_ordner(tmp_path, monkeypatch, test_gruen)
    kopf_vorher = _kopf(wurzel)
    aktion = _schreibt_offen if schreibt else _schreibt_nichts

    state, routen, aufrufe = _kette(monkeypatch, wurzel, aktion, 1,
                                    STILL_ZEILE + "\n")

    assert len(aufrufe) == 1
    assert routen[0] == "commit_node"
    assert routen[1] == "test_node"
    assert state["build_returncode"] == 1
    assert state["bau_adapter_abbruch"] == "still"
    assert state["test_returncode"] == (0 if test_gruen else 1)
    assert state["eskalation_log"][-1]["situation"] == situation
    if schreibt:
        # `commit_node` hat den Commit geschrieben (kein Selbst-Commit des Bauers).
        assert state["bau_commits"] > state["bau_commits_vor_runde"]
        assert _kopf(wurzel) != kopf_vorher
        assert _git(wurzel, "log", "-1", "--pretty=%s").stdout.strip() == \
            "Ticket #4711: Bau Runde 1"
        im_commit = _git(wurzel, "show", "--name-only", "--format=", "HEAD"
                         ).stdout.split()
        assert sorted(im_commit) == ["a.txt", "neu.txt"]
    else:
        assert state["bau_commits"] == state["bau_commits_vor_runde"] == 0
        assert _kopf(wurzel) == kopf_vorher
    if route_ende is not None:
        assert routen[2] == route_ende
    if situation == "GRUEN":
        assert routen[2] != "build_node"
