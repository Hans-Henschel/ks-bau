"""SYS-GRAPH-PFLEGE-01 E6 (Ticket #2225): Halte des Graphen am Ticket.

Beispiel 1: Rundendeckel -> Halt-Zeile mit (5), `halte_tafel._halte_in` liest 5.
Beispiel 2: Halt wegen Hinweisen -> keine Nummer, Anlass im Wortlaut.
Beispiel 3: `landen` Exit 3 -> „sonstiger Halt“ statt Block-Text.
Beispiel 4: `landen` Exit 4 -> Lauf-Zeile „gelandet, Nachzug offen“.
Kein echtes `gh`, kein echter `landen`-Lauf, kein Netz.
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graph_prototype_w_graph2 as gp  # noqa: E402
import graph_starter as gs  # noqa: E402
import halte_tafel  # noqa: E402
import ticket_sitzung as ts  # noqa: E402

GRUND = "Grenze max_audit_runden=2 gerissen — Hans entscheidet"


class FakeTicket:
    """Ersetzt `ts._gh`: Ticket-Text und Kommentare im Speicher."""

    def __init__(self):
        self.body = "# Ticket\n\n## Wartet auf Hans\nNichts\n"
        self.kommentare = []

    def __call__(self, *args, **kwargs):
        if args[:2] == ("issue", "view"):
            return json.dumps({"body": self.body, "comments": self.kommentare})
        text = Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
        if args[:2] == ("issue", "comment"):
            self.kommentare.append({"createdAt": "2026-11-17T10:00:00Z", "body": text})
        else:
            raise AssertionError(args)
        return ""


@pytest.fixture
def ticket(monkeypatch):
    fake = FakeTicket()
    monkeypatch.setattr(ts, "_gh", fake)
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("2225", None))
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda state: ".")
    return fake


def test_tabelle_nummern_aus_der_halte_liste():
    assert gp.halt_stopp_grund("pruefer_einwand_runden")[0] == "5"
    assert gp.halt_stopp_grund("werkzeug_ausfall")[0] == "5"
    assert gp.halt_stopp_grund("regel_dateien_diff")[0] == "4"


def test_unbekannter_anlass_ist_unnummeriert_im_wortlaut():
    assert gp.halt_stopp_grund("Parser NO-GO (Plan)") == (None, "Parser NO-GO Plan")
    assert gp.halt_stopp_grund(None)[0] is None


def test_abbruch_anlass_zuordnung():
    sit = gp.eskalation.Situation
    assert gp._abbruch_anlass(None, "Grenze max_audit_runden=2 erreicht") == "pruefer_einwand_runden"
    assert gp._abbruch_anlass(sit.PRUEF_INFRA_LIMIT.value, "x") == "werkzeug_ausfall"
    assert gp._abbruch_anlass(sit.BAU_KEIN_MODELL.value, "x") == "werkzeug_ausfall"
    assert gp._abbruch_anlass(sit.BAU_SECRET.value, "x") == "geheimnis_riegel"
    assert gp._abbruch_anlass(None, "Grenze max_versuche_gesamt=5 gerissen") == "eskalation_obergrenze"


# ---------------------------------------------------------------- Beispiel 1
def test_beispiel_1_rundendeckel_halt_zeile_nummer_5(ticket, capsys):
    gp._halt_spur_schreiben({}, GRUND, "Substanz Einwaende", anlass="pruefer_einwand_runden")
    assert "Graph-Abbruch" not in ticket.body
    assert ts._wartet_fund(ticket.body, ticket.kommentare)
    halte = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
    assert [h[1] for h in halte] == ["Stopp (5)"]
    assert "[LAUF-ZUSATZ] halt=5" in capsys.readouterr().err


def test_beispiel_1_abbruch_node_uebergibt_anlass(monkeypatch):
    spuren = []
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a, **k: False)
    monkeypatch.setattr(gp, "_halt_spur_schreiben",
                        lambda state, grund, substanz, anlass=None: spuren.append(anlass))
    gp.abbruch_node({"welle_id": "W-X", "abbruch_grund": GRUND})
    assert spuren == ["pruefer_einwand_runden"]


# ---------------------------------------------------------------- Beispiel 2
def test_beispiel_2_hinweis_halt_ohne_nummer_mit_anlass(monkeypatch, tmp_path):
    """Beispiel 2 ueber den echten Weg: Hinweis-Teilende (E1) -> Lauf-Zeile mit Anlass, ohne Nummer."""
    text = _zeile_hinweis(monkeypatch, tmp_path)
    # E1: Teil-Ende gilt nur noch fuer unlesbaren Bericht, nicht offene Hinweise.
    assert text == ("Graph-Lauf lauf-1: Teil fertig · Ende vor abschluss_node "
                    "(Prüf-Bericht nicht lesbar)")
    assert "Halt (" not in text


def test_audit_hinweise_hat_keinen_tabelleneintrag():
    assert "audit_hinweise" not in gp.HALT_ANLASS_TABELLE


# ---------------------------------------------------------------- Beispiel 3
def _abschluss(monkeypatch, returncode, ist_test=False):
    spuren = []
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a, **k: ist_test)
    monkeypatch.setattr(gp, "_abschluss_bereit", lambda state: True)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda state: ".")
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("2225", None))
    monkeypatch.setattr(gp, "_lauf_log_griff", lambda: None)
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: SimpleNamespace(returncode=returncode))
    monkeypatch.setattr(gp, "_halt_spur_schreiben",
                        lambda state, grund, substanz, anlass=None, abschnitt=True:
                        spuren.append(anlass))
    return gp.abschluss_node({"welle_id": "W-X"}), spuren


def test_runde5_punkt1_exit_0_meldet_lande_exit(monkeypatch, capsys):
    """Beispiel 4 (Runde 5, Punkt 1): auch Exit 0 steht als Marker im Log."""
    res, spuren = _abschluss(monkeypatch, 0)
    assert res["abschluss_ergebnis"] == "gelandet"
    assert "[LAUF-ZUSATZ] lande_exit=0" in capsys.readouterr().err


def test_runde5_punkt2_exit_3_laesst_ticket_text_unveraendert(monkeypatch, ticket):
    """Beispiel 3 (Runde 5, Punkt 2): nur Kommentar, keine Zeile in `## Wartet auf Hans`."""
    vorher = ticket.body
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a, **k: False)
    monkeypatch.setattr(gp, "_abschluss_bereit", lambda state: True)
    monkeypatch.setattr(gp, "_lauf_log_griff", lambda: None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=3))
    res = gp.abschluss_node({"welle_id": "W-X"})
    assert res["abschluss_exit"] == 3
    assert ticket.body == vorher
    assert len(ticket.kommentare) == 1
    assert "Wartet auf Hans:" not in ticket.kommentare[0]["body"]
    assert ts._wartet_fund(ticket.body, ticket.kommentare) is None
    halte = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
    assert len(halte) == 1 and "unnummeriert" in halte[0][1]


def test_beispiel_3_landen_exit_3_sonstiger_halt(monkeypatch, capsys):
    res, spuren = _abschluss(monkeypatch, 3)
    assert "sonstiger Halt" in res["abschluss_block_grund"]
    assert res["abschluss_exit"] == 3
    assert spuren == ["landen_sonstiger_halt"]
    assert "[LAUF-ZUSATZ] lande_exit=3" in capsys.readouterr().err


def test_beispiel_3_exit_2_behaelt_block_text(monkeypatch):
    res, spuren = _abschluss(monkeypatch, 2)
    assert "sonstiger Halt" not in res["abschluss_block_grund"]
    assert "landen endete mit Exit 2" in res["abschluss_block_grund"]
    assert spuren == []


def test_beispiel_3_testwelle_schreibt_keine_spur(monkeypatch):
    _res, spuren = _abschluss(monkeypatch, 3, ist_test=True)
    assert spuren == []


# ---------------------------------------------------------------- Beispiel 4
def _zeile(monkeypatch, tmp_path, code, log_text):
    log_pfad = tmp_path / "lauf.log"
    log_pfad.write_text(log_text, encoding="utf-8")
    gesendet = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ts, "_gh", lambda *a: gesendet.append(a) or "")
    with open(tmp_path / "aus.log", "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", code, log,
                                 zusatz=gs._lauf_zusatz_im_log(log_pfad))
    return gesendet[0][-1]


def _zeile_hinweis(monkeypatch, tmp_path):
    gesendet = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ts, "_gh", lambda *a: gesendet.append(a) or "")
    with open(tmp_path / "aus.log", "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", 0, log, hinweis_teilende=True)
    return gesendet[0][-1]


def test_runde6_punkt1_exit_0_nennt_lande_exit(monkeypatch, tmp_path):
    text = _zeile(monkeypatch, tmp_path, 0, "x\n[LAUF-ZUSATZ] lande_exit=0\n")
    assert text == "Graph-Lauf lauf-1: gelandet · landen Exit 0"


def test_beispiel_4_exit_4_gelandet_nachzug_offen(monkeypatch, tmp_path):
    text = _zeile(monkeypatch, tmp_path, 0, "x\n[LAUF-ZUSATZ] lande_exit=4\n")
    assert text == "Graph-Lauf lauf-1: gelandet, Nachzug offen · landen Exit 4"


def test_lauf_zeile_exit_3_sonstiger_halt_mit_anlass(monkeypatch, tmp_path):
    text = _zeile(monkeypatch, tmp_path, 1,
                  "[LAUF-ZUSATZ] lande_exit=3\n"
                  "[LAUF-ZUSATZ] halt=landen: sonstiger Halt, Exit 3\n")
    assert text == ("Graph-Lauf lauf-1: sonstiger Halt · Halt: landen: sonstiger Halt, "
                    "Exit 3 · landen Exit 3")


def test_lauf_zeile_rundendeckel_nummer(monkeypatch, tmp_path):
    text = _zeile(monkeypatch, tmp_path, 1, "[LAUF-ZUSATZ] halt=5\n")
    assert text == "Graph-Lauf lauf-1: Fehlerende · Halt (5)"


def test_lauf_zeile_ohne_zusatz_unveraendert(monkeypatch, tmp_path):
    assert _zeile(monkeypatch, tmp_path, 0, "nichts\n") == "Graph-Lauf lauf-1: gelandet"
    assert _zeile(monkeypatch, tmp_path, 2, "nichts\n") == "Graph-Lauf lauf-1: Halt"
    assert _zeile(monkeypatch, tmp_path, 1, "nichts\n") == "Graph-Lauf lauf-1: Fehlerende"


def test_beispiel_1_regel_halt_4_nur_kommentar_nummer_4(ticket, capsys):
    """Beispiel 1 (Nachbesserung R1): Regel-Halt (4) schreibt `Stopp (4)` als
    Kommentar, aber keine Zeile in `## Wartet auf Hans` (sonst sperrt sie `landen`)."""
    vorher = ticket.body
    gp._halt_spur_schreiben({}, "Regel-Halt (4) vor der Landung", "Regel-Dateien im Diff",
                            anlass="regel_dateien_diff", abschnitt=False)
    assert ticket.body == vorher
    assert len(ticket.kommentare) == 1
    assert ticket.kommentare[0]["body"].startswith("Stopp (4): ")
    assert "[LAUF-ZUSATZ] halt=4" in capsys.readouterr().err
    halte = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
    assert [h[1] for h in halte] == ["Stopp (4)"]


def test_lauf_zusatz_log_nicht_lesbar_ist_laut(tmp_path, capsys):
    """Nachbesserung R1: nicht lesbares Lauf-Log wird gemeldet, nicht still leer."""
    assert gs._lauf_zusatz_im_log(tmp_path / "gibt_es_nicht.log") == {}
    assert "Lauf-Zusatz" in capsys.readouterr().err


# ------------------------------------------------- Runde 3 (Einwaende 1-4)
def test_runde3_punkt1_jeder_werkzeug_ausfall_ist_5():
    """Einwand 1: alle Infra-/Werkzeug-Situationen aus `eskalation.Situation` = (5)."""
    sit = gp.eskalation.Situation
    ausfall = ["PRUEF_INFRA_TIMEOUT", "PRUEF_INFRA_FEHLT", "PRUEF_INFRA_LIMIT",
               "PRUEF_INFRA_SERVER", "PRUEF_LEERLAUF", "PRUEF_INFRA_TRANSIENT",
               "PRUEF_INFRA_SONST", "PRUEF_INFRA_ROT_TOR", "PRUEF_ANTWORT_ZU_LANG",
               "TEST_INFRA", "BAU_KONTINGENT", "BAU_KEIN_MODELL", "BAU_WERKZEUG_AUSFALL"]
    for name in ausfall:
        anlass = gp._abbruch_anlass(getattr(sit, name).value, "Grenze max_infra_versuche=3 gerissen")
        assert gp.halt_stopp_grund(anlass)[0] == "5", name
    for name in ("PRUEF_NO_GO", "PRUEF_UNPARSBAR", "TEST_ROT", "BAU_FEHLER", "UNBEKANNT"):
        anlass = gp._abbruch_anlass(getattr(sit, name).value, "Grenze max_stale=2 gerissen")
        assert gp.halt_stopp_grund(anlass)[0] is None, name
    # keine Situation unklassifiziert vergessen: jede ist hier oder ausdruecklich nicht
    assert gp._WERKZEUG_AUSFALL_SITUATIONEN == {getattr(sit, n).value for n in ausfall}


def test_runde3_punkt2_teil_ende_traegt_nicht_das_obergrenze_etikett(ticket):
    """Einwand 2: „Bau liegt außerhalb des Teils“ -> unnummeriert, Grund im Wortlaut."""
    grund = ("Bau liegt außerhalb des Teils (von test bis pruefung) — die Eskalation "
             "will dorthin zurück (PRUEF_NO_GO (x)). Neuer Lauf mit passendem --von.")
    anlass = gp._abbruch_anlass(gp.eskalation.Situation.PRUEF_NO_GO.value, grund)
    nummer, wortlaut = gp.halt_stopp_grund(anlass)
    assert nummer is None and "Eskalations-Obergrenze" not in wortlaut
    assert wortlaut.startswith("Bau liegt außerhalb des Teils")
    gp._halt_spur_schreiben({}, grund, grund, anlass=anlass)
    assert ticket.kommentare[0]["body"].startswith("Stopp (Bau liegt außerhalb des Teils")
    assert "Eskalations-Obergrenze" not in ticket.kommentare[0]["body"]
    assert "unnummeriert" in halte_tafel._halte_in(ticket.kommentare, "2026-11-01")[0][1]


def _main_mit_halt(monkeypatch, tmp_path, interrupt_wert, audit_halt, test_welle=False):
    """Echter Ausgangspfad `gp.main()` bis zum Antwort-Halt (Exit 2); `run` liefert
    den gehaltenen Endzustand, gh ist durch `FakeTicket` ersetzt."""
    task = tmp_path / "t.md"
    task.write_text("x", encoding="utf-8")
    final = {"welle_id": "ticket-2225", "__interrupt__": [SimpleNamespace(value=interrupt_wert)]}
    if audit_halt:
        final["audit_halt_anlass"] = gp.AUDIT_HALT_ANLASS
    monkeypatch.setattr(gp, "run", lambda *a, **k: final)
    monkeypatch.setattr(gp, "bau_go_wartet", lambda s: True)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a, **k: test_welle)
    monkeypatch.setattr(gp, "_drucke_regel_halt", lambda frage: None)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_checkpoint_db_pfad", lambda pfad: str(pfad))
    return _main_aufruf(tmp_path)


def _main_aufruf(tmp_path):
    task = tmp_path / "t.md"
    return gp.main(["--welle-id", "ticket-2225", "--set-id", "ticket-2225",
                    "--build-cli", "opencode", "--build-model", "m",
                    "--build-task-file", str(task), "--build-out-dir", str(tmp_path),
                    "--test-path", str(tmp_path), "--native", "claude",
                    "--prompt-file", str(task), "--workspace-root", str(tmp_path),
                    "--checkpoint-db", str(tmp_path / "cp.sqlite"),
                    "--fortsetzen", gp.BAU_GO_JA])


def test_runde3_punkt3_4_antwort_halt_router_urteil_durch_main(ticket, monkeypatch, tmp_path, capsys):
    """Einwand 3+4: Router-Urteil-Halt geht durch `main()`: Kommentar `Stopp (...)`,
    Marker, KEINE Zeile in `## Wartet auf Hans`; `halte_tafel._halte_in` liest ihn."""
    vorher = ticket.body
    assert _main_mit_halt(monkeypatch, tmp_path, "Frage?", True) == 2
    assert ticket.body == vorher
    assert ticket.kommentare[0]["body"].startswith("Stopp (Router-Urteil nach Audit-NO-GO offen): ")
    assert "Wartet auf Hans:" not in ticket.kommentare[0]["body"]
    assert ts._wartet_fund(ticket.body, ticket.kommentare) is None
    halte = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
    assert len(halte) == 1 and "unnummeriert" in halte[0][1]
    assert "[LAUF-ZUSATZ] halt=Router-Urteil nach Audit-NO-GO offen" in capsys.readouterr().err


def test_runde3_punkt3_4_regel_halt_4_durch_main(ticket, monkeypatch, tmp_path, capsys):
    assert _main_mit_halt(monkeypatch, tmp_path, {"anlass": gp.REGEL_HALT_ANLASS}, False) == 2
    assert [h[1] for h in halte_tafel._halte_in(ticket.kommentare, "2026-11-01")] == ["Stopp (4)"]
    assert "[LAUF-ZUSATZ] halt=4" in capsys.readouterr().err


def test_runde3_punkt3_sonstiger_interrupt_halt_hat_anlass(ticket, monkeypatch, tmp_path, capsys):
    assert _main_mit_halt(monkeypatch, tmp_path, "Beweislast?", False) == 2
    assert ticket.kommentare[0]["body"].startswith("Stopp (Beweislast nach der Treue offen): ")


def test_runde4_punkt1_plan_gc_urteils_halt_schreibt_eigenen_anlass(ticket, monkeypatch, tmp_path, capsys):
    """Runde 4 Punkt 1: Plan-GC-Router-Urteil-Halt durch `main()` -> eigener Anlass,
    nicht `Beweislast nach der Treue offen`."""
    frage = {"anlass": gp.URTEIL_HALT_ANLASS, "frage": "x"}
    assert _main_mit_halt(monkeypatch, tmp_path, frage, False) == 2
    body = ticket.kommentare[0]["body"]
    # E7-Nachbesserung: die Halt-Marke deckt beide Faelle ueber denselben
    # Anlass (mit Begruendungstext ODER ohne Begruendung im Befund).
    assert body.startswith("Stopp (Plan-Gegencheck NO-GO mit Begruendungstext "
                           "oder ohne Begruendung im Befund, Router-Urteil "
                           "offen): ")
    assert "Beweislast" not in body
    assert "Router-Urteil offen" in capsys.readouterr().err


def test_runde4_punkt1_unbekannter_dict_anlass_im_wortlaut(ticket, monkeypatch, tmp_path):
    assert _main_mit_halt(monkeypatch, tmp_path, {"anlass": "Neuer Halt X"}, False) == 2
    assert ticket.kommentare[0]["body"].startswith("Stopp (Neuer Halt X): ")


def test_runde4_punkt2_gerissener_infra_deckel_ist_5_jede_situation():
    """Runde 4 Punkt 2: `Grenze max_infra_versuche=…` = Werkzeug-Ausfall (5), auch
    BAU_ENVELOPE / PRUEF_NO_GO_UNBELEGT (fixtures/zaehlung_tickets.json:1296)."""
    sit = gp.eskalation.Situation
    for name in ("BAU_ENVELOPE", "PRUEF_NO_GO_UNBELEGT", "PRUEF_NO_GO", "BAU_FEHLER"):
        anlass = gp._abbruch_anlass(
            getattr(sit, name).value,
            "Grenze max_infra_versuche=2 gerissen (2 Infrastruktur-Pannen) bei Situation X")
        assert gp.halt_stopp_grund(anlass)[0] == "5", name


def test_runde4_punkt3_jeder_tabellen_eintrag_wird_ganz_gelesen(ticket):
    """Runde 4 Punkt 3: kein Eintrag mit runder Klammer; `_halte_in` liest den ganzen Anlass."""
    for schluessel, (nummer, wortlaut) in gp.HALT_ANLASS_TABELLE.items():
        assert "(" not in wortlaut and ")" not in wortlaut, schluessel
        ticket.kommentare[:] = [{"body": "Stopp (%s): x" % gp.halt_stopp_marke(schluessel),
                                 "createdAt": "2026-11-02T10:00:00Z"}]
        gelesen = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
        assert len(gelesen) == 1, schluessel
        assert gelesen[0][1].startswith("Stopp (%s)" % nummer if nummer else "Stopp (unnummeriert)"), schluessel
        # `_STOPP` liest die ganze Klammer = den ganzen Anlass (keine Abschneidung)
        assert halte_tafel._STOPP.search(ticket.kommentare[0]["body"]).group(1) ==             "(%s)" % (nummer or wortlaut), schluessel


def test_runde4_punkt4_exit_1_bleibt_fehlerende_mit_halt_zusatz(monkeypatch, tmp_path):
    text = _zeile(monkeypatch, tmp_path, 1, "[LAUF-ZUSATZ] halt=5\n")
    assert text == "Graph-Lauf lauf-1: Fehlerende · Halt (5)"


def test_runde4_punkt5_lande_exit_negativ_gilt_unlesbar_ist_laut(tmp_path, capsys):
    log = tmp_path / "x.log"
    log.write_text("[LAUF-ZUSATZ] lande_exit=-9\n", encoding="utf-8")
    assert gs._lauf_zusatz_im_log(log) == {"lande_exit": -9}
    log.write_text("[LAUF-ZUSATZ] lande_exit=abc\n", encoding="utf-8")
    assert gs._lauf_zusatz_im_log(log) == {}
    assert "nicht als Ganzzahl lesbar" in capsys.readouterr().err


def test_runde3_punkt3_test_welle_schreibt_nichts_am_ticket(ticket, monkeypatch, tmp_path, capsys):
    assert _main_mit_halt(monkeypatch, tmp_path, "Frage?", True, test_welle=True) == 2
    assert ticket.kommentare == []
    assert "[LAUF-ZUSATZ] halt=" in capsys.readouterr().err


def test_beispiel_2_unnummerierter_halt_anlass_im_wortlaut_durch_main(ticket, monkeypatch, tmp_path, capsys):
    """Beispiel 2 (Runde 7 Hinweis): echter unnummerierter Router-Urteil-Halt durch `main()`:
    keine Nummer, Anlass im Wortlaut, `halte_tafel._halte_in` liest ihn als unnummeriert."""
    assert _main_mit_halt(monkeypatch, tmp_path, "Frage?", True) == 2
    halt = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
    assert len(halt) == 1
    assert "unnummeriert" in halt[0][1] and not re.search(r"Stopp \(\d", halt[0][1])
    assert ticket.kommentare[0]["body"].startswith("Stopp (Router-Urteil nach Audit-NO-GO offen): ")


def test_runde7_punkt1_statischer_profil_halt_durch_main(ticket, monkeypatch, tmp_path, capsys):
    """Runde 7 Punkt 1: statischer Profil-Halt (`statisch_halt_vor`) schreibt Kommentar
    `Stopp (<Anlass>)` (ohne Abschnitt) und den Marker `[LAUF-ZUSATZ] halt=`."""
    task = tmp_path / "t.md"
    task.write_text("x", encoding="utf-8")
    final = {"welle_id": "ticket-2225", "statisch_halt_vor": ["build_node"],
             "steuer_profil_name": "vor_bau"}
    monkeypatch.setattr(gp, "run", lambda *a, **k: final)
    monkeypatch.setattr(gp, "bau_go_wartet", lambda s: False)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a, **k: False)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_checkpoint_db_pfad", lambda pfad: str(pfad))
    vorher = ticket.body
    assert _main_aufruf(tmp_path) == 2
    assert ticket.body == vorher
    assert ticket.kommentare[0]["body"].startswith("Stopp (Profil-Haltepunkt vor dem Knoten, geplante Pause): ")
    assert "build_node" in ticket.kommentare[0]["body"]
    halt = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
    assert len(halt) == 1 and "unnummeriert" in halt[0][1]
    assert "[LAUF-ZUSATZ] halt=Profil-Haltepunkt" in capsys.readouterr().err


@pytest.mark.parametrize("wert,audit", [
    ("Frage mit graph_starter.py und Start-Angaben?", True),
    ({"anlass": gp.URTEIL_HALT_ANLASS, "frage": "graph_starter.py Start-Angaben"}, False),
    ("Beweislast: graph_starter.py Start-Angaben?", False),
])
def test_runde8_punkt1_antwort_halte_landen_nicht_beim_schalter_start(
        ticket, monkeypatch, tmp_path, wert, audit):
    """Runde 8: die `Stopp (...)`-Zeile traegt nur Anlass + kurzen Satz, der volle
    Fragetext steht ab der naechsten Zeile; `halte_tafel._halte_in` ordnet
    Router-Urteil-, Plan-GC- und Treue-Halt NICHT dem Schalter `start` zu."""
    assert _main_mit_halt(monkeypatch, tmp_path, wert, audit) == 2
    body = ticket.kommentare[0]["body"]
    erste, _, rest = body.partition("\n")
    assert erste.startswith("Stopp (") and "graph_starter" not in erste
    assert "graph_starter.py" in rest
    halte = halte_tafel._halte_in(ticket.kommentare, "2026-11-01")
    assert len(halte) == 1
    assert "start" not in halte[0][1] and "(Näherung: start)" not in halte[0][1]


def test_runde7_punkt2_graph_tests_rufen_kein_echtes_gh(request):
    """Runde 7 Punkt 2: die zentrale Sperre (conftest) ersetzt `ticket_sitzung._gh` fuer test_graph_*."""
    import ticket_sitzung as ts
    with pytest.raises(RuntimeError, match="Test-Sperre"):
        ts._gh("issue", "view", "1")


def test_runde9_punkt1_eigener_popen_fake_hat_vorrang(monkeypatch):
    """Runde 9 Punkt 1: ersetzt ein Test `subprocess.Popen` (fake gh), laeuft `_gh` durch statt zu sperren."""
    import subprocess
    import ticket_sitzung as ts

    class FakePopen(subprocess.Popen):
        def __init__(self, *a, **k):
            raise OSError("fake-popen erreicht")

    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    with pytest.raises(Exception) as ei:
        ts._gh("issue", "view", "1")
    assert "Test-Sperre" not in str(ei.value)


def test_e4_abbruch_ein_kommentar_eine_kennung_ein_grund(ticket, monkeypatch):
    """Der echte Abbruch schreibt nicht mehr in den Ticket-Text (auch nicht CRLF)."""
    ticket.body = "# Ticket\r\n<!-- bleibt -->\r\n## Wartet auf Hans\r\nNichts\r\n"
    vorher = ticket.body
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a, **k: False)
    assert gp.abbruch_node({"welle_id": "W-X", "abbruch_grund": GRUND}) == {"abbruch_grund": GRUND}
    assert ticket.body == vorher
    assert len(ticket.kommentare) == 1
    text = ticket.kommentare[0]["body"]
    assert text.startswith("Stopp (5): ")
    assert len(re.findall(r"^Wartet auf Hans: \[halt-\d{8}T\d{6}_\d{6}Z\] ", text, re.M)) == 1
    assert (ticket.body + text).count(GRUND) == 1
    assert "Was das heisst:" in text
    assert ts._wartet_fund(ticket.body, ticket.kommentare)[1] == GRUND


def test_e4_antwort_halt_ohne_wartegrund(ticket):
    vorher = ticket.body
    gp._antwort_halt_spur({"welle_id": "W-X"}, "audit_router_urteil", "Urteil offen", "Urteil offen Frage?")
    assert ticket.body == vorher
    assert len(ticket.kommentare) == 1
    text = ticket.kommentare[0]["body"]
    assert text.count("Urteil offen") == 1
    assert "Frage?" in text
    assert "Wartet auf Hans:" not in text
    assert ts._wartet_fund(ticket.body, ticket.kommentare) is None


@pytest.mark.parametrize("marke", [False, True])
def test_e4_schreiber_bis_landen_und_wieder(ticket, monkeypatch, tmp_path, capsys, marke):
    """E3-Leser konsumiert den echten E4-Kommentar; nur Netz und Git sind ersetzt."""
    gp._halt_spur_schreiben({}, GRUND, GRUND + " Wirkung: Lauf steht. Wie weiter?",
                            anlass="pruefer_einwand_runden")
    assert len(ticket.kommentare) == 1
    kennung = re.search(r"\[(halt-[A-Za-z0-9_]+)\]", ticket.kommentare[0]["body"]).group(1)
    daten = {"body": ticket.body, "comments": ticket.kommentare,
             "labels": [{"name": ts.LABEL_HALT}] if marke else [],
             "state": "OPEN", "subIssues": {"nodes": []}}

    def gh_lage(args, cwd):
        assert args[:3] == ["issue", "view", "2225"]
        return subprocess.CompletedProcess(args, 0, json.dumps(daten), "")

    wm = SimpleNamespace(_gh=gh_lage)
    assert ts._ticket_lage(wm, tmp_path, "2225") == ((False, 0) if marke else (None, 2))
    ausgabe = capsys.readouterr()
    if marke:
        assert "Refs #2225" in ausgabe.out and "bleibt" in ausgabe.out
    else:
        assert "wartet laut Text auf Hans" in ausgabe.err

    # #5423: wieder liest an halte_tafel._gh, nicht mehr an ts._gh.
    from _gh_kommentar_seiten import seiten_gh
    monkeypatch.setattr(ts.halte_tafel, "_gh", seiten_gh(
        lambda args, zeit, eingabe=None: (ticket(*args, zeit=zeit), None)))
    monkeypatch.setattr(ts, "_ticket_nr_aus_ordner", lambda cwd: "2225")
    monkeypatch.setattr(ts, "_wieder_git", lambda cwd, *args: str(tmp_path) if args[0] == "rev-parse" else "")
    monkeypatch.setattr(ts.halte_tafel, "tafel_lesen", lambda zeit=None: ({"body": "", "comments": []}, None))
    text = ts._wieder_text(SimpleNamespace(kurz=True), tmp_path)
    assert "Wartet auf Hans:" in text and GRUND in text

    # Ein spaeteres Nichts erledigt den benannten Halt nicht.
    ticket.kommentare.append({"body": "## Stand\nWartet auf Hans: Nichts", "createdAt": "2026-11-18T10:00:00Z"})
    assert ts._wartet_fund(ticket.body, ticket.kommentare)[1] == GRUND
    ticket.kommentare.append({"body": "## Stand\nWartet auf Hans: Nichts\nErledigt: " + kennung,
                              "createdAt": "2026-11-18T11:00:00Z"})
    assert ts._wartet_fund(ticket.body, ticket.kommentare) is None
    if not marke:
        assert ts._ticket_lage(wm, tmp_path, "2225") == (True, 0)
    ticket.kommentare.append({"body": "Unabhaengiger spaeterer Kommentar", "createdAt": "2026-11-18T12:00:00Z"})
    assert ts._wartet_fund(ticket.body, ticket.kommentare) is None
