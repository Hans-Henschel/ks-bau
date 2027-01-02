# ruff: noqa: F811  (Fixtures/Helfer kommen per Import, Tests nennen sie als Argument)
"""SYS-GRAPH-PFLEGE-01 E7 (Ticket #2226): reines Parser-NO-GO zum Router-Urteil.

Beispiel 1: ein Plan-Gegencheck mit einem NO-GO ohne jede Begründung hält am
  Antwort-Halt; der Lauf geht nicht ohne Antwort in den Bau.
Beispiel 2: der Halt-Text nennt den Prüfer und „NO-GO ohne Begründung im
  Befund".
Beispiel 3: „Bau-Go-Knoten"/„Bau-Go-Frage"/„am Bau-Go" kommt in
  `scripts/graph_*.py` nicht mehr als bestehender Weg vor; jeder verbleibende
  Treffer nennt den Wegfall oder steht auf der benannten Ausnahmeliste.

Dazu die Leser-Pruefungen (Plan-Pflicht 3): kein Leser von
`plan_gc_router_urteil` wertet das Parser-NO-GO als bindend; Regel 6
(Wiederholung) und der Vermerk „geprüft von N von 2" bleiben unveraendert.
Echte Graph-Laeufe ueber das Rig aus test_graph_prototype_w_graph2 (Muster
`nogo_leser_lauf`); keine Modellaufrufe, kein Netz.
"""
import json
import re
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt den echten Graph mit Checkpoint-DB bis zum Antwort-Halt; genau diese Prozessgrenze (kein Router-Antwort -> kein Bau) ist das Pruefziel",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graph_prototype_w_graph2 as gp  # noqa: E402
from test_graph_prototype_w_graph2 import (  # noqa: E402
    FakeCompletedProcess, _e2_state, _nogo_leser_finding,
    _nogo_leser_runner, _wb3_finding, _wb3_gc_stdout, _wb3_state,
)
import test_graph_beispiel_kette as bk  # noqa: E402
import subprocess  # noqa: E402
from unittest.mock import patch  # noqa: E402

# Eindeutige Parser-NO-GO-Form: nur die Verdikt-Zeile, sonst nichts.
_PARSER_ROH = "VERDIKT: NO-GO"
_PARSER_EINTRAG = "opencode/m2 — NO-GO ohne Begründung im Befund"


# --------------------------------------------------------------------------- #
# Rig (Muster `nogo_leser_lauf` in test_graph_prototype_w_graph2)
# --------------------------------------------------------------------------- #
@pytest.fixture
def parser_nogo_lauf(tmp_path, monkeypatch):
    """Echter Graph + Checkpoint im tmp-Ordner; nur Modell-/Prozessgrenzen
    ersetzt. Vorfeld an, Profil `test` (kein statischer Halt)."""
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fixture-head")
    (tmp_path / "plan.md").write_text("# Plan-Fassung\n", encoding="utf-8")
    state = _e2_state(tmp_path)
    state.update({"vorfeld_tor_scharf": True, "worktree_root": str(tmp_path),
                  "plan_docs": ["plan.md"], "konzept_doc": "plan.md",
                  "hauptplan_doc": "plan.md", "steuer_profil_name": "test"})
    return state


def _bauspur(monkeypatch):
    """Zaehlt die echten build_node-Besuche im laufenden Graphen."""
    spur = []
    echt = gp.build_node

    def gezaehlt(state):
        spur.append(1)
        return echt(state)
    monkeypatch.setattr(gp, "build_node", gezaehlt)
    return spur


def _parser_findings():
    """m1 GO, m2 NO-GO ohne jeden Text (reines Parser-NO-GO)."""
    return [_wb3_finding("m1", "GO"),
            _nogo_leser_finding("m2", _PARSER_ROH)]


# --------------------------------------------------------------------------- #
# Beispiel 1 — Halt am Antwort-Halt, kein Weg in den Bau ohne Antwort
# --------------------------------------------------------------------------- #
def test_beispiel_1_parser_nogo_haelt_am_antwort_halt_ohne_bau(
        parser_nogo_lauf, monkeypatch):
    state = parser_nogo_lauf
    spur = []
    bau = _bauspur(monkeypatch)
    monkeypatch.setattr(gp.subprocess, "run",
                        _nogo_leser_runner(spur, _parser_findings()))
    erster = gp.run(state, steuer_profil="test")
    assert erster.get("__interrupt__"), \
        "reines Parser-NO-GO muss zum Router-Urteil halten (E7)"
    frage = erster["__interrupt__"][0].value
    assert frage["anlass"] == gp.URTEIL_HALT_ANLASS
    assert erster.get("build_returncode") is None, "vor dem Halt wurde gebaut"
    assert bau == [], "ohne Router-Antwort kein Bau"
    assert not erster.get("abbruch_grund")
    stand = gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])
    assert stand["halt_art"] == "dynamisch"
    assert stand["next"] == ["antwort_halt_node"]
    # der Parser-NO-GO-Pruefer zaehlt als sauber gelaufen (kein Ausfall, Regel 6)
    assert spur.count("plan-gc") == 1, "kein Pruefer-Tausch, keine Wiederholung"

    # jede Antwort ausser `go` beendet den Lauf benannt; `go` gibt frei (B2)
    zweiter = gp.run(state, fortsetzen="nein", steuer_profil="test")
    assert not zweiter.get("__interrupt__")
    assert (zweiter.get("antwort_halt_grund") or zweiter.get("abbruch_grund")), \
        "andere Antwort endet ohne benannten Grund"
    assert bau == [], "auch nach abgelehntem Urteil kein Bau"


def test_beispiel_1_nacktes_go_bindet_nicht_und_baut(parser_nogo_lauf,
                                                     monkeypatch):
    """B2 (3): nacktes `go` am Urteil-Halt heisst „bindet nicht, weiter" —
    der Lauf betritt den Plan-GC ein zweites Mal ohne neuen Pruefer-Lauf und
    erreicht den Bau."""
    state = parser_nogo_lauf
    spur = []
    bau = _bauspur(monkeypatch)
    monkeypatch.setattr(gp.subprocess, "run",
                        _nogo_leser_runner(spur, _parser_findings()))
    erster = gp.run(state, steuer_profil="test")
    assert erster.get("__interrupt__")
    zweiter = gp.run(state, fortsetzen="go", steuer_profil="test")
    assert not zweiter.get("__interrupt__")
    assert zweiter["build_returncode"] == 0, "nach `go` wird gebaut"
    assert bau == [1], "genau ein Bau nach der Router-Antwort"
    assert spur.count("plan-gc") == 1, "kein zweiter Plan-Gegencheck"
    stand = gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])
    werte = stand["werte"]
    assert werte["plan_gc_router_urteil"] == [], "Feld nach `go` geleert"
    assert werte.get("plan_gc_bindend") is None, "Parser-NO-GO bleibt nicht bindend"


# --------------------------------------------------------------------------- #
# Beispiel 2 — Halt-Text nennt Pruefer und „NO-GO ohne Begründung im Befund"
# --------------------------------------------------------------------------- #
def test_beispiel_2_halt_text_nennt_pruefer_und_wendung(parser_nogo_lauf,
                                                        monkeypatch):
    state = parser_nogo_lauf
    spur = []
    monkeypatch.setattr(gp.subprocess, "run",
                        _nogo_leser_runner(spur, _parser_findings()))
    erster = gp.run(state, steuer_profil="test")
    frage = erster["__interrupt__"][0].value
    assert frage["nogo_wortlaut"] == [_PARSER_EINTRAG]
    text = json.dumps(frage, ensure_ascii=False)
    assert _PARSER_EINTRAG in text, "Pruefer + Wendung fehlen im Halt-Text"
    # die Frage deckt beide Faelle (mit Text und ohne jede Begründung)
    assert "ohne Begründung im Befund" in frage["frage"]
    assert "reines Parser-NO-GO" in frage["frage"]
    # der alte Bau-Go-Wortlaut ist aus der Frage gefallen
    assert "Bau-Go" not in text


def test_beispiel_2_werte_form_nicht_bindend_mit_verdikt_zeile():
    """Einheit (`_plan_gc_werte`): Eintrag im Router-Urteil, NICHT in
    `bindend`; Verdikt-Zeile kennzeichnet weiter „reines Parser-NO-GO,
    nicht bindend"; kein Ausfall (Regel 6 greift nicht)."""
    werte = gp._plan_gc_werte({"findings": _parser_findings(),
                               "exit_verdict": "NO-GO"}, 2)
    assert werte["bindend"] is None
    assert werte["router_urteil"] == [_PARSER_EINTRAG]
    assert werte["ausgefallen"] == []
    assert any("reines Parser-NO-GO" in z and "nicht bindend" in z
               for z in werte["verdikt_zeilen"])
    assert not any("Bau-Go" in z for z in werte["verdikt_zeilen"])


# --------------------------------------------------------------------------- #
# Beispiel 3 — „Bau-Go" nicht mehr als bestehender Weg im Code
# --------------------------------------------------------------------------- #

#: Benannte Ausnahmen: (Datei, Zeilen-Inhalt-Teil) — Treffer, die den Wegfall
#: des festen Bau-Go-Knotens nennen und bleiben duerfen. Leer: alle
#: verbleibenden Treffer muessen den Wegfall selbst nennen.
_AUSNAHMEN = []


def test_beispiel_3_bau_go_nicht_mehr_als_bestehender_weg():
    muster = re.compile(r"Bau-Go-Knoten|Bau-Go-Frage|am Bau-Go")
    ordner = Path(gp.__file__).resolve().parent
    treffer = []
    for datei in sorted(ordner.glob("graph_*.py")):
        for nr, zeile in enumerate(
                datei.read_text(encoding="utf-8").splitlines(), 1):
            if muster.search(zeile):
                treffer.append((datei.name, nr, zeile.strip()))
    uebrig = [t for t in treffer
              if "abgeschafft" not in t[2]
              and not any(t[0] == d and teil in t[2] for d, teil in _AUSNAHMEN)]
    assert not uebrig, \
        "Bau-Go als bestehender Weg im Code: %r" % (uebrig,)


# --------------------------------------------------------------------------- #
# Leser-Pruefungen — Freigabe, Route, Wiederholung (Regel 6), zweiter Eintritt
# --------------------------------------------------------------------------- #
def test_leser_freigabe_und_route_halt_statt_bau(monkeypatch):
    """Der Plan-GC bindet die Freigabe wie beim NO-GO mit Text und fuehrt zum
    Antwort-Halt; kein Leser wertet das Parser-NO-GO als bindend."""
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(1)
        return FakeCompletedProcess(
            2, _wb3_gc_stdout(_parser_findings(), "NO-GO"))

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_wb3_state())
    assert calls == [1], "genau ein Plan-GC-Lauf (kein Pruefer-Tausch)"
    assert out.get("vorfeld_block_grund") is None
    assert out.get("plan_gc_bindend") is None
    assert out.get("plan_gc_router_urteil") == [_PARSER_EINTRAG]
    st = {**_wb3_state(), **out}
    assert gp.route_nach_gegencheck(st) == "antwort_halt_node"
    frage = gp._halt_frage_je_anlass(st)
    assert frage["anlass"] == gp.URTEIL_HALT_ANLASS
    assert _PARSER_EINTRAG in frage["nogo_wortlaut"]


def test_leser_zweiter_eintritt_nach_go_leert_ohne_neuen_lauf(monkeypatch):
    """Nach `go` am Antwort-Halt startet der zweite Eintritt keinen Pruefer
    (dasselbe Feld-Wegraeumen wie beim NO-GO mit Text)."""
    def kein_lauf(*a, **k):
        raise AssertionError("zweiter Eintritt startete einen Pruefer-Lauf")

    with patch.object(subprocess, "run", side_effect=kein_lauf):
        out = gp.gegencheck_node(_wb3_state(
            plan_gc_router_urteil=[_PARSER_EINTRAG],
            antwort_halt_antwort="go", antwort_halt_grund=None))
    assert out == {"plan_gc_router_urteil": []}


def test_leser_regel_6_wiederholung_unveraendert(monkeypatch):
    """Ausfall + Parser-NO-GO: die Wiederholung (Regel 6) laeuft wie bisher
    genau EINMAL; das Parser-NO-GO selbst ist kein Ausfall."""
    aufrufe = {"n": 0}

    def fake_run(cmd, *a, **k):
        aufrufe["n"] += 1
        if aufrufe["n"] == 1:
            findings = [_nogo_leser_finding("m1", _PARSER_ROH),
                        _wb3_finding("m2", sauber=False)]
            rc = 1
        else:
            findings = _parser_findings()
            rc = 2
        return FakeCompletedProcess(rc, _wb3_gc_stdout(findings, "NO-GO"))

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_wb3_state())
    assert aufrufe["n"] == 2, "genau EINE Wiederholung (Regel 6)"
    assert out.get("vorfeld_block_grund") is None
    assert out.get("plan_gc_bindend") is None
    # die Urteile beider Versuche zaehlen zusammen (Regel 6): der Parser-NO-GO
    # von Versuch 1 und der von Versuch 2, in Pruefer-Reihenfolge
    assert out.get("plan_gc_router_urteil") == [
        "opencode/m1 — NO-GO ohne Begründung im Befund",
        "opencode/m2 — NO-GO ohne Begründung im Befund"]
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == "antwort_halt_node"


# --------------------------------------------------------------------------- #
# Beispiel-Machbarkeit — reines Parser-NO-GO blockiert die Wiederholung nicht
# (Audit Runde 1, bindender Einwand gpt-6.1-terra)
# --------------------------------------------------------------------------- #
def _bk_parser_finding(model):
    """Reines Parser-NO-GO im Report-Format der Beispiel-Kette-Stubs."""
    return dict(_wb3_finding(model, "NO-GO"), raw_output=_PARSER_ROH)


@pytest.fixture
def beispiel_lage(tmp_path, monkeypatch):
    """Wegwerf-Arbeitsbaum wie in test_graph_beispiel_kette (`lage`)."""
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    return tmp_path


def test_machbarkeit_parser_nogo_blockiert_die_wiederholung_nicht(
        beispiel_lage, monkeypatch):
    """Ein reines Parser-NO-GO bei einem Prüfer, der andere fällt aus — die
    Wiederholung zur Gewinnung des zweiten Urteils findet statt. Vor dem Fix
    brach die Abbruch-Bedingung `router_urteil` den Versuch nach Versuch 1 ab
    (der Parser-NO-GO-Eintrag befüllt das Feld seit E7): es blieb
    „geprüft von 1 von 2" ohne heilende zweite Messung."""
    versuch_1 = {"rc": 1, "findings": [_bk_parser_finding("m1"),
                                       _wb3_finding("m2", sauber=False)]}
    versuch_2 = {"rc": 0, "findings": [_bk_parser_finding("m1"),
                                       _wb3_finding("m2", "GO")]}
    stubs = bk.Stubs(beispiel_lage, reports=[versuch_1, versuch_2])
    st, ergebnis = bk._lauf(monkeypatch, beispiel_lage, stubs)
    assert ergebnis.get("beispiel_block_grund") is None
    assert stubs.arten.count("pruefer") == 2, \
        "reines Parser-NO-GO darf die Wiederholung nicht verhindern"
    assert st["beispiel_geprueft_von"] == 2, \
        "die Urteile beider Versuche zählen zusammen (geprüft von 2 von 2)"
    assert st["beispiel_abnahme_offen"] is True, \
        "das Parser-NO-GO bleibt als NO-GO in der Abnahme stehen (nicht bindend)"
    assert any("opencode/m1" in z for z in st["beispiel_nogo_wortlaut"])


def test_werte_parser_nogo_getrennt_markiert():
    """`_plan_gc_werte` trägt den reinen Parser-NO-GO-Eintrag zusätzlich in
    `parser_nogo`; ein NO-GO mit Text steht dort NICHT — genau diese Trennung
    liest die Abbruch-Bedingung der Beispiel-Machbarkeit."""
    werte = gp._plan_gc_werte({"findings": _parser_findings(),
                               "exit_verdict": "NO-GO"}, 2)
    assert werte["parser_nogo"] == [_PARSER_EINTRAG]
    assert werte["router_urteil"] == [_PARSER_EINTRAG]
    text = gp._plan_gc_werte({"findings": [
        _wb3_finding("m1", "GO"),
        _nogo_leser_finding("m2", "Der Test prueft nichts.\nVERDIKT: NO-GO")],
        "exit_verdict": "NO-GO"}, 2)
    assert text["parser_nogo"] == [], "Text-NO-GO ist kein Parser-NO-GO"
    assert len(text["router_urteil"]) == 1
