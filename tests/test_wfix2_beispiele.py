"""Ticket #4779 (SYS-FIXDIENST-01, Welle W-FIX-2): ein Nachbau, der nach rotem Test
"nichts zu aendern" meldet, beendet den Lauf nicht mehr, wenn der Test danach gruen ist.

Beispiel-Tests zu den Beispielen 1-3 aus dem Bauplan der Welle
(`docs/vorhaben/bau-system/4759-sys-fixdienst-01/BAUPLAN_SYS-FIXDIENST-01.md`,
Abschnitt "### W-FIX-2", "Beispiele zur Abnahme"). Geschrieben VOR dem Bau; der
Bauer behandelt diese Datei als schreibgeschuetzt. Kein Modell-, Netz- oder
Prozess-Aufruf, keine Zeitgrenze: reine Abbildung Zustand -> Entscheidung.

Lage am Code (Stand e2f1a0264c): Nach einer Bauer-Meldung (`build.py` Exit 3,
`bau_meldung` gesetzt) laeuft die Kette trotzdem build_node -> uebernahme_node ->
commit_node -> test_node -> eskalation_node; der Test ist also bereits erneut
gelaufen, wenn `classify(..., quelle="test")` entscheidet. Heute steht
`BAU_MELDUNG` in `classify()` VOR der Test-Wertung und beendet den Lauf terminal,
auch wenn der erneute Test gruen ist.

Zustandsfelder, die diese Tests setzen:
* `eskalation_log`: Eintraege des Knotens `eskalation_node` (Feld `situation`);
  der letzte Eintrag der Vorrunde ist `TEST_ROT` (= die Runde, deren Nachbau leer ist).
* `test_rot_namen`: NEUES Feld (Liste von pytest-Knoten-IDs des roten Laufs);
  `test_node` fuellt es, damit der Abbruch-Grund den Testnamen nennen kann.
"""

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import eskalation as es  # noqa: E402

S = es.Situation
# NACHBAU_LEER ist neu (Bau); die Tests vergleichen den Wert, damit sie auf dem
# alten Stand an der Lage (BAU_MELDUNG statt NACHBAU_LEER) scheitern, nicht an einem Attribut.

#: Wortlaut der Meldung des Nachbauers (Abnahme-Beispiel 1: "nichts zu aendern").
MELDUNG = "nichts zu ändern"

#: Der rote Test aus Runde 1 und aus dem Wiederholungs-Test (Beispiel 2).
ROTER_TEST = "tests/test_beispiel_fachlich.py::test_wackler"


def _vorrunde_test_rot():
    """Log-Eintrag der Vorrunde: Test rot, Eskalation schickte zurueck zum Bau."""
    return {
        "quelle": "test", "situation": "TEST_ROT", "ziel": "bauen",
        "achse": "keine", "slot": "", "stufe": 1, "abbruch": False,
    }


def _state(**kw):
    """Zustand nach einem Nachbau (Runde 2), der als Bauer-Meldung endete."""
    st = {
        "welle_id": "TEST-wfix2",
        "set_id": "ticket-9001",
        "native": "claude",
        "build_returncode": 3,            # build.py Exit 3: regelgerechte Meldung
        "bau_meldung": MELDUNG,
        "bau_commits": 1,
        "bau_commits_vor_runde": 1,       # kein neuer Commit in dieser Runde
        "test_returncode": 0,             # Wiederholungs-Test dieser Runde
        "test_commit_sha": "abc123",
        "test_gate_ok": True,
        "test_output_tail": [],
        "pruefen_returncode": None,
        "stufe": 1,
        "versuche_inhalt": 1,             # Runde 1 hat einen Nachbau ausgeloest
        "versuche_infra": 0,
        "versuche_stale": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": ["f0"],
        "pruefer_override": [],
        "effort_override": [],
        "lauf_start_ts": None,
        "eskalation_aktiv": True,
        "eskalation_log": [_vorrunde_test_rot()],
    }
    st.update(kw)
    return st


def test_beispiel_1_nachbau_leer_wiederholung_gruen_geht_zur_pruefung():
    """Beispiel 1: Runde 1 rot, Runde 2 Nachbau meldet "nichts zu aendern",
    Wiederholungs-Test gruen -> der Lauf geht zur Pruefung (kein Abbruch)."""
    st = _state(test_returncode=0)
    assert es.classify(st, None, "test").value == "NACHBAU_LEER"
    ent = es.entscheide(st, None, "test")
    assert ent.situation.value == "NACHBAU_LEER"
    assert ent.abbruch is False
    # ziel "ende" heisst im Graphen: kein Wiederhol-Sprung -> `route_nach_test`
    # fuehrt zum natuerlichen Vorwaerts-Schritt `pruefen_node`.
    assert ent.ziel == "ende"


def test_beispiel_2_nachbau_leer_wiederholung_rot_endet_mit_testname():
    """Beispiel 2: dieselbe Lage, Wiederholungs-Test wieder rot -> der Lauf endet
    mit Grund "Nachbau ohne Änderung, Test weiter rot: <Testname>"."""
    st = _state(test_returncode=1, test_rot_namen=[ROTER_TEST])
    ent = es.entscheide(st, None, "test")
    assert ent.situation.value == "NACHBAU_LEER"
    assert ent.abbruch is True
    assert ent.ziel == "ende"
    assert ("Nachbau ohne Änderung, Test weiter rot: %s" % ROTER_TEST) in ent.grund


def test_beispiel_3_erst_meldung_bleibt_terminal():
    """Beispiel 3: der allererste Bau meldet "nichts zu aendern" (kein Nachbau,
    kein Log, kein Inhalts-Versuch) -> der Lauf endet wie heute (Vertrag #1528):
    BAU_MELDUNG, terminal, mit der Meldung im Wortlaut."""
    st = _state(versuche_inhalt=0, eskalation_log=[], stufe=0,
                fingerprint_historie=[], bau_commits=0, bau_commits_vor_runde=0)
    # Auch bei gruenem Test (er laeuft in der Kette trotzdem) bleibt es terminal.
    assert es.classify(st, None, "test") is S.BAU_MELDUNG
    ent = es.entscheide(st, None, "test")
    assert ent.situation is S.BAU_MELDUNG
    assert ent.abbruch is True
    assert ent.ziel == "ende"
    assert MELDUNG in ent.grund
