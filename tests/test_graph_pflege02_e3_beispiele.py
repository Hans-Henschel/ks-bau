"""E3: echte Wächter-Schwelle und Meldungen; nur der Bau-Prozess ist ersetzt."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graph_prototype_w_graph2 as gp
import test_graph_plandoc_node as plandoc_tests
from test_graph_plandoc_node import (
    BAUPLAN_REL, BAUPLAN_R4, VOLLES_KONZEPT, _bauplan_fake, _build_fake,
    _lauf, _state,
)

form_nur_marker = plandoc_tests.form_nur_marker

# Testdaten: ein Haupt-Bauplan ohne Formfehler (Kopf, Wellen-Tabelle, Legende, Kurzfelder,
# Ziel-Karte, Zuordnung, Vision-Anker, Fremdloesung).
BAUPLAN_GUT = (
    "# BAUPLAN — Probe\n\n**Stand:** 2026-10-13 · **Bearbeiter:** ticket-9001 · "
    "**Konzept:** keins\n\n## Hans-Übersicht\n\n**Was die Initiative tut:** Probe.\n\n"
    "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n|---|---|---|---|\n"
    "| Probe (W1) | tut etwas | muss | 📋 |\n\n"
    "**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · "
    "⭕ Lauf beendet, Ziel nicht erreicht\n\n"
    "**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
    "**Zuletzt geändert:** 2026-10-13: Probe.\n\n"
    "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n"
    "## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
    "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
    "| **Woran gemessen (eine Messgröße)** | Probezahl |\n"
    "| **Ausgangswert** | 0 |\n| **Prüftermin** | 2026-12-15 |\n"
    "| **Versuchsobjekt** | keins |\n| **Kernziele** | Z1 unten |\n\n"
    "- **Z1 — Probe:** „Die Probe trägt.“\n\n"
    "## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n|---|---|---|\n"
    "| **Z1** Probe | W1 | trägt |\n\n**Lücken:** keine\n\n"
    "## Vision-Anker\n\nIn einem Satz: Die Probe trägt.\n\n1. Schritt eins\n2. Schritt zwei\n\n"
    "**Visuelle Karte:**\n```\nA → B\n```\n\n## Fremdlösung\nEntfällt, weil Fehlerbehebung.\n")

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echter Graph-Knoten und Bauplan-Wächter an der Prozessnaht",
    zustaendig="SYS-GRAPH-PFLEGE-02",
)


def _report(text, auswertbar=True):
    return {"geprueft_von": "2 von 2" if auswertbar else "1 von 2",
            "pruefer": [{"platz": 0, "model": "m0", "abbruch_grund": None,
                         "auswertbar": auswertbar, "raw_output": text},
                        {"platz": 1, "model": "m1", "abbruch_grund": None,
                         "auswertbar": True, "raw_output": "| B1 | Zitat | getragen |"}]}


def test_beispiel_6_formfehler_haelt_am_planschreibknoten(
        tmp_path, form_nur_marker, capsys):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL])
    calls, fake = _bauplan_fake(tmp_path, BAUPLAN_R4)
    out = _lauf(state, fake)
    ergebnis, zeilen = gp._plandoc_waechter_modul().docwacht_tor(
        [str(tmp_path / BAUPLAN_REL)], "plan_pruefung", root=str(tmp_path))
    # W13-C2 E3: gleiche Funde voll sichtbar; Weg zu Kontra bleibt frei.
    assert ergebnis == "weiter"
    assert not out.get("plandoc_block_grund")
    assert gp.route_nach_plandoc({**state, **out}) == "kontra_node"
    text = capsys.readouterr().err
    assert all(z in text for z in zeilen)
    assert "⚠ Formfunde gemeldet, hält nicht an — weiter zu Kontra (kein Fertig-Urteil)" in text
    assert "Form der Plan-Dokumente ok" not in text
    assert len(calls) == 1


@pytest.mark.parametrize("form", ["Lücke", "**Lücke**", "Lücke.", "Lücke (Detail)",
                                  "**LÜCKE (Detail).**", "liste", "gesonderte_liste"])
def test_beispiel_7_lueckenformen_zaehlen_und_erscheinen_am_halt(form):
    text = ("## Gesonderte Lückenliste\n1. Zusage fehlt\n"
            if form == "gesonderte_liste" else
            "## Lückenliste\n- A1: Zusage fehlt\n" if form == "liste" else
            "| A1 | Zitat | %s |" % form)
    state = {"treue_report": _report(text)}
    with patch.object(gp, "interrupt", return_value="nein") as halt:
        out = gp.antwort_halt_node(state)
    assert len(halt.call_args.args[0]["treue_luecken"]) == 1
    assert out["antwort_halt_grund"]


def test_beispiel_8_antwort_halt_nennt_antwort_weg_ohne_commit(capsys):
    state = {"kontra_angriffe": ["Angriff"]}
    erwartet = ("Antwort als Nachtrag: `python scripts/ticket_sitzung.py pruefung <nr> "
                "--kommentar <id> --antwort-datei <datei>`")
    frage = gp._antwort_halt_frage(state)["frage"]
    assert erwartet in frage
    assert "danach committen" not in frage
    with patch.object(gp, "interrupt", return_value="nein"):
        out = gp.antwort_halt_node(state)
    assert erwartet in out["antwort_halt_grund"]
    assert "danach committen" not in out["antwort_halt_grund"]
    text = capsys.readouterr().err
    assert erwartet in text
    assert "danach committen" not in text


def test_beispiel_8_main_meldet_antwort_weg_ohne_commit(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gp, "run", lambda state, **kw: {
        **state, "__interrupt__": ["offene Beweislast"]})
    assert gp.main(plandoc_tests._main_argv(
        tmp_path, "--konzept-doc", "keins", "--hauptplan-doc", BAUPLAN_REL)) == 2
    text = capsys.readouterr().out
    assert ("Antwort als Nachtrag: `python scripts/ticket_sitzung.py pruefung <nr> "
            "--kommentar <id> --antwort-datei <datei>`") in text
    assert "danach committen" not in text


def test_gegenprobe_plan_ohne_formfehler_laueft_durch(tmp_path, form_nur_marker):
    state = _state(tmp_path)
    calls, fake = _build_fake(tmp_path, inhalt=VOLLES_KONZEPT)
    out = _lauf(state, fake)
    ergebnis, _ = gp._plandoc_waechter_modul().docwacht_tor(
        gp._vorfeld_plan_doc_pfade(state), "plan_pruefung", root=str(tmp_path))
    assert ergebnis == "weiter"
    assert not out.get("plandoc_block_grund"), "Reißleine: Vorfeld lässt Plan durch"
    assert gp.route_nach_plandoc({**state, **out}) == "kontra_node"
    assert len(calls) == 1


def test_gegenprobe_bauplan_mit_vorfeld_weiter_haelt_nicht(
        tmp_path, form_nur_marker):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL])
    calls, fake = _bauplan_fake(tmp_path, BAUPLAN_GUT)
    out = _lauf(state, fake)
    ergebnis, _ = gp._plandoc_waechter_modul().docwacht_tor(
        gp._vorfeld_plan_doc_pfade(state), "plan_pruefung", root=str(tmp_path))
    assert ergebnis == "weiter"
    assert not out.get("plandoc_block_grund"), "Reißleine: Vorfeld lässt Plan durch"
    assert gp.route_nach_plandoc({**state, **out}) == "kontra_node"
    assert len(calls) == 1


@pytest.mark.parametrize("liste", ["A1", "**A1**: Zusage fehlt", "A1 — Zusage fehlt"])
def test_gegenprobe_tabelle_und_liste_zaehlen_einmal(liste):
    text = "| A1 | Zitat | **Lücke** |\n\n## Lückenliste\n- " + liste
    assert len(gp._treue_luecken_zeilen(_report(text))) == 1


def test_gegenprobe_liste_ergaenzt_nur_neue_luecken():
    text = ("| A1 | Zitat | Lücke |\n\nLückenliste\n- A1\n- A2\n"
            "\n## Bestätigung fehlt\n- B1\n")
    assert len(gp._treue_luecken_zeilen(_report(text))) == 2


def test_gegenprobe_tabellenaussage_mit_detail_und_listenreferenz_zaehlen_einmal():
    text = ("| A1: Zusage fehlt | Zitat | Lücke |\nLückenliste\n"
            "1. **A1**\n2. A10: andere Zusage\n")
    assert len(gp._treue_luecken_zeilen(_report(text))) == 2


@pytest.mark.parametrize("text", ["Lückenliste: keine", "## Lückenliste\n- keine",
                                  "| A1 | Zitat | getragen |", "keine Lücke"])
def test_gegenprobe_ohne_luecken_keine_zaehlung(text):
    assert gp._treue_luecken_zeilen(_report(text)) == []


def test_gegenprobe_nicht_auswertbare_antwort_zaehlt_nicht():
    assert gp._treue_luecken_zeilen(_report("Lückenliste\n- A1", False)) == []


def test_beispiel_6_notausgang_wie_vorfeld_notiz_nur_einmal(
        tmp_path, form_nur_marker, capsys):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL], set_id="ticket-1036",
                   docwacht_notausgang="Bewusst zur Sichtung weitergeben")
    calls, fake = _bauplan_fake(tmp_path, BAUPLAN_R4)
    wd = gp._plandoc_waechter_modul()
    with patch.object(wd, "_notiz_schreiben", return_value=True) as notiz:
        out = _lauf(state, fake)
        notiz.assert_not_called()
        entscheid, _ = wd.docwacht_tor(
            gp._vorfeld_plan_doc_pfade(state), "plan_pruefung",
            notausgang=state["docwacht_notausgang"], set_id=state["set_id"],
            welle_id=state["welle_id"])
        # W13-C2 E3: Formfund gibt weiter, auch mit Notausgang nie eine Notiz.
        assert entscheid == "weiter"
        notiz.assert_not_called()
    assert not out.get("plandoc_block_grund")
    assert gp.route_nach_plandoc({**state, **out}) == "kontra_node"
    assert len(calls) == 1
    text = capsys.readouterr().err
    assert wd.MELDE_PRAEFIX in text and "R4" in text
    assert "NOTAUSGANG" not in text and "HALT" not in text
    assert "Form der Plan-Dokumente ok" not in text


@pytest.mark.parametrize("im_steuerordner", [False, True])
def test_gegenprobe_waechter_repo_wurzel_wie_vorfeld(
        tmp_path, im_steuerordner):
    state = _state(tmp_path, plan_im_steuerordner=im_steuerordner,
                   docwacht_notausgang="Begründeter Notausgang")
    wd = gp._plandoc_waechter_modul()
    with patch.object(wd, "docwacht_tor", return_value=("weiter", [])) as tor:
        gp._plandoc_docwacht_entscheid(state)
    tor.assert_called_once_with(
        gp._vorfeld_plan_doc_pfade(state), "plan_pruefung",
        notausgang=state["docwacht_notausgang"], set_id=state["set_id"],
        welle_id=state["welle_id"], schreiben=False)


@pytest.mark.parametrize("urteil", ["**LÜCKE (Detail).**", "Lücke (Detail).",
                                    "**Lücke.** (Detail)", "Lücke (Detail):"])
def test_beispiel_7_klammer_und_satzzeichen_in_beliebiger_folge(urteil):
    # Befund Runde 2: Klammer-Zusatz und Schluss-Satzzeichen zählen in jeder Folge.
    zeilen = gp._treue_luecken_zeilen(_report("| A1 | Zitat | %s |" % urteil))
    assert len(zeilen) == 1


def test_gegenprobe_gesonderte_liste_und_tabelle_zaehlen_einmal():
    text = ("| A1 | Zitat | **Lücke** |\n\n## Gesonderte Lückenliste\n"
            "1. A1: Zusage fehlt\n2. A2: weitere Zusage fehlt\n")
    assert len(gp._treue_luecken_zeilen(_report(text))) == 2


# --- T1268: NO-GO ohne Lücke und Teil-Prüfung sind offene Punkte ------------


def _pruefer(platz, auswertbar=True, verdikt=None, grund=None, roh="Text"):
    return {"platz": platz, "model": "m%d" % platz, "auswertbar": auswertbar,
            "abbruch_grund": grund, "raw_output": roh,
            "verdikt_motor_nur_anzeige": verdikt}


def _bericht(anzahl, p0, p1):
    return {"geprueft_von": anzahl, "pruefer": [p0, p1]}


def _halt_punkte(state):
    with patch.object(gp, "interrupt", return_value="nein") as halt:
        gp.antwort_halt_node(state)
    return halt.call_args.args[0]["treue_luecken"]


def test_t1268_nogo_ohne_luecken_ist_offener_punkt():
    bericht = _bericht("2 von 2", _pruefer(0, verdikt="NO-GO", roh="Ziel verfehlt"),
                       _pruefer(1, verdikt="GO"))
    punkte = _halt_punkte({"treue_report": bericht})
    assert len(punkte) == 1
    assert "NO-GO ohne benannte Lücke" in punkte[0] and "Ziel verfehlt" in punkte[0]


def test_t1268_nogo_mit_luecken_kein_doppel_eintrag():
    bericht = _bericht("2 von 2",
                       _pruefer(0, verdikt="NO-GO", roh="| A1 | Zitat | Lücke |"),
                       _pruefer(1, verdikt="GO"))
    assert gp._treue_offene_punkte(bericht) == ["| A1 | Zitat | Lücke |"]


def test_t1268_eins_von_zwei_ist_offener_punkt_mit_ausfallgrund():
    bericht = _bericht("1 von 2", _pruefer(0),
                       _pruefer(1, auswertbar=False, grund="Wochenlimit", roh=None))
    punkte = _halt_punkte({"treue_report": bericht})
    assert len(punkte) == 1
    assert "geprüft von 1 von 2" in punkte[0] and "Wochenlimit" in punkte[0]


def test_t1268_null_von_zwei_ist_offener_punkt():
    bericht = _bericht("0 von 2", _pruefer(0, auswertbar=False, grund="a", roh=None),
                       _pruefer(1, auswertbar=False, grund="b", roh=None))
    punkte = _halt_punkte({"treue_report": bericht})
    assert len(punkte) == 1 and "geprüft von 0 von 2" in punkte[0]


def test_t1268_fehlende_pruefer_zahl_gilt_als_nicht_geprueft():
    punkte = gp._treue_offene_punkte({"pruefer": [_pruefer(0), _pruefer(1)]})
    assert len(punkte) == 1 and "nicht geprüft" in punkte[0]


def test_t1268_gegenprobe_zwei_von_zwei_ohne_luecken_keine_offenen_punkte(capsys):
    bericht = _bericht("2 von 2", _pruefer(0, verdikt="GO"), _pruefer(1, verdikt=None))
    assert gp._treue_offene_punkte(bericht) == []
    assert gp.antwort_halt_node({"treue_report": bericht}) == {"antwort_halt_grund": None}
    assert "keine offenen Punkte" in capsys.readouterr().err


def test_t1268_treue_nicht_gelaufen_bleibt_ohne_punkt():
    assert gp._treue_offene_punkte(None) == []


def test_t1268_mischfall_nogo_ohne_luecke_neben_luecke_des_anderen_pruefers():
    bericht = _bericht("2 von 2",
                       _pruefer(0, verdikt="NO-GO", roh="Ziel verfehlt"),
                       _pruefer(1, verdikt="GO", roh="| A1 | Zitat | Lücke |"))
    punkte = gp._treue_offene_punkte(bericht)
    assert len(punkte) == 2
    assert any("NO-GO ohne benannte Lücke" in p and "Ziel verfehlt" in p for p in punkte)
    assert "| A1 | Zitat | Lücke |" in punkte
