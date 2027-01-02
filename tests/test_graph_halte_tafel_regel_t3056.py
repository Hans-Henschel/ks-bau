# ruff: noqa: F811  (importierte pytest-Fixtures werden als Argumente gebunden)
"""T3056: Regel-Halt/Draft-Go, echte Knoten und Routen, gh/landen als Systemnaht."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graph_prototype_w_graph2 as gp
import graph_starter as gs
from _gh_kommentar_seiten import seiten_gh  # #5423: vorhandene gh-Fixtures als REST-Seiten.
import halte_tafel as ht
from start_hilfe import verborgen_kwargs
from test_graph_starter import _steuer_ordner_mit_testpapieren  # noqa: E402,F401  (autouse: Plan-Probe statt Werkstatt-Plan-Doc, Etappe 5.1b #3547)
from test_graph_pflege01_e1_beispiele import _regel_datei_im_zweig
from test_graph_starter import _basis_args, _modell_ok
from _prozess import schreibe_bau_auftrag
from test_graph_steuer_profil import PLAN_DOC, lauf  # noqa: F401

# Echte Checkpoints brauchen das bestehende Graph-Rig; keine eigene Parallelwelt.
from test_graph_teile_beispiele import _argv, _rig, spur  # noqa: F401

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Landungs-Neustart-Test laesst den echten git-Prozess "
                         "des Graphen laufen (nur ticket_sitzung.py ist gefaelscht); "
                         "genau diese Prozess-Grenze samt Protokoll-Erhalt ist das Pruefziel",
    zustaendig="ticket-3056",
)


@pytest.fixture(autouse=True)
def _orca_lookup_isoliert(monkeypatch):
    # Reale Orca-Runner duerfen in diesen Regressionen keine Fremd-CLI abfragen.
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)


def befund(art="aenderung"):
    return {"fehler": "git defekt" if art == "fehler" else None,
            "treffer": [] if art in ("leer", "fehler") else [
                {"pfad": "regeln/probe.md", "status": "A" if art == "neu" else "M",
                 "loeschung": art == "loeschung", "schnitt": art == "schnitt"}], "diff": "diff"}


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
@pytest.mark.parametrize("art", ["aenderung", "neu", "loeschung", "schnitt", "fehler", "leer"])
def test_wahrheitstabelle(stellung, art):
    assert gp._regel_halt_noetig({"halte_h4": stellung}, befund(art)) is (
        art in ("loeschung", "schnitt", "fehler") or (stellung == "an" and art != "leer"))


@pytest.fixture
def rand(monkeypatch, tmp_path):
    kommentare, landungen = [], []
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a: None)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(tmp_path))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("3056", None))
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda s: None)
    monkeypatch.setattr(gp, "_lauf_log_griff", lambda: None)
    def gh(args, zeit, eingabe=None):
        if args[:2] == ["issue", "comment"]:
            kommentare.append(eingabe)
        return "https://github.com/o/r/issues/3056#issuecomment-123", None
    monkeypatch.setattr(ht, "_gh", gh)
    def landen(*a, **k):
        landungen.append(a)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(gp.subprocess, "run", landen)
    monkeypatch.setattr(gp, "_regel_diff_befund", lambda w: befund())
    # Teil-Einstieg Landung: keine erfundenen Bau-/Audit-Ergebnisse noetig.
    state = {"welle_id": "ticket-3056", "set_id": "ticket-3056", "halte_h4": "aus",
             "halte_h4_herkunft": "Ticket", "teil": {"laeuft": ["landung"], "einstieg": "abschluss_node"}}
    return state, kommentare, landungen


@pytest.mark.parametrize("stellung", ["aus", "semi"])
def test_abschluss_genau_ein_protokoll(rand, stellung):
    state, kommentare, landungen = rand
    state["halte_h4"] = stellung
    assert gp.route_nach_plan(state) == "abschluss_node"
    assert gp.route_nach_antwort_halt(state) == "abschluss_node"
    result = gp.abschluss_node(state)
    assert result["regel_protokoll_geschrieben"] is True
    assert result["abschluss_ergebnis"] == "gelandet"
    assert len(kommentare) == 1 and "h4 · " + stellung in kommentare[0]
    assert "Hans' Auslegung 2026-11-28" in kommentare[0]
    assert "regeln/probe.md (M)" in kommentare[0]
    gp.abschluss_node({**state, **result})
    assert len(kommentare) == 1
    assert len(landungen) == 2


def test_abschluss_schreibfehler_blockt(rand, monkeypatch):
    state, _kommentare, landungen = rand
    monkeypatch.setattr(ht, "_gh", lambda *a, **k: (None, "Netz defekt"))
    result = gp.abschluss_node(state)
    assert "Protokoll" in result["abschluss_block_grund"]
    assert landungen == []
    assert not result["regel_protokoll_geschrieben"]


def test_abschluss_altes_merkfeld_ohne_passenden_diff_schreibt_neu(rand):
    state, kommentare, landungen = rand
    state.update(regel_protokoll_geschrieben=True, regel_protokoll_fp="anderer-diff")
    result = gp.abschluss_node(state)
    assert len(kommentare) == len(landungen) == 1
    assert result["regel_protokoll_fp"] == gp._regel_halt_fingerabdruck(befund())


@pytest.mark.parametrize("altbestand", [{}, {"regel_protokoll_fp": None}])
def test_abschluss_altes_merkfeld_ohne_fingerabdruck_bleibt_geschrieben(rand, altbestand):
    state, kommentare, landungen = rand
    state.update(regel_protokoll_geschrieben=True, **altbestand)
    result = gp.abschluss_node(state)
    assert result["abschluss_ergebnis"] == "gelandet"
    assert not kommentare
    assert len(landungen) == 1


def test_wartezustand_auf_aus_loest_sich(rand):
    state, kommentare, landungen = rand
    state["regel_halt_fp"] = "alter-fp"
    state["antwort_halt_anlass"] = gp.BEISPIEL_HALT_ANLASS
    state["audit_halt_weg"] = "bindet"
    state.update(gp.antwort_halt_node(state))
    assert state["regel_halt_fp"] is None
    assert state["antwort_halt_anlass"] is None
    assert state["audit_halt_weg"] is None
    assert gp.route_nach_antwort_halt(state) == "abschluss_node"
    state.update(gp.abschluss_node(state))
    assert len(kommentare) == len(landungen) == 1
    assert state["regel_protokoll_geschrieben"]


@pytest.mark.parametrize("stellung", ["aus", "semi"])
@pytest.mark.parametrize("art", ["loeschung", "schnitt", "fehler"])
@pytest.mark.parametrize("schon_protokolliert", [False, True])
def test_abschluss_tor_blockt_auch_nach_protokoll(rand, monkeypatch, stellung, art, schon_protokolliert):
    state, kommentare, landungen = rand
    state.update(halte_h4=stellung, regel_protokoll_geschrieben=schon_protokolliert)
    monkeypatch.setattr(gp, "_regel_diff_befund", lambda w: befund(art))
    assert gp.abschluss_node(state)["abschluss_block_grund"]
    assert not landungen and not kommentare


@pytest.mark.parametrize("art,wort", [("loeschung", "Löschung"), ("schnitt", "Schnitt")])
@pytest.mark.parametrize("antwort", ["go", "Go", "GO"])
def test_abschluss_tor_mit_beantwortetem_regel_go(rand, monkeypatch, art, wort, antwort):
    state, kommentare, landungen = rand
    monkeypatch.setattr(gp, "_regel_diff_befund", lambda w: befund(art))
    state["regel_go"] = f"2026-11-28 {wort} regeln/probe.md freigegeben"
    state.update(gp._regel_halt_antwort(state, antwort, befund(art)))
    assert gp.abschluss_node(state)["abschluss_ergebnis"] == "gelandet"
    assert len(landungen) == 1 and not kommentare


def test_abschluss_marke_fehlt_kommentar_nicht_doppeln(rand, monkeypatch):
    state, kommentare, landungen = rand
    gh = ht._gh
    def ohne_marke(args, *a, **k):
        if args[:2] == ["issue", "edit"]:
            return None, "Marke fehlt"
        return gh(args, *a, **k)
    monkeypatch.setattr(ht, "_gh", ohne_marke)
    result = gp.abschluss_node(state)
    assert result["regel_protokoll_geschrieben"] is True
    assert result["regel_protokoll_marke_offen"] is True
    assert len(kommentare) == 1 and not landungen
    state.update(result)
    assert gp.abschluss_node(state)["abschluss_block_grund"]
    assert len(kommentare) == 1 and not landungen
    monkeypatch.setattr(ht, "_gh", gh)
    result = gp.abschluss_node(state)
    assert result["abschluss_ergebnis"] == "gelandet"
    assert result["regel_protokoll_marke_offen"] is False
    assert len(kommentare) == len(landungen) == 1


@pytest.mark.parametrize("art", ["loeschung", "schnitt", "fehler"])
def test_wartezustand_tor_bleibt(rand, monkeypatch, art):
    state, kommentare, landungen = rand
    state["regel_halt_fp"] = "alt"
    frage = gp._halt_frage_je_anlass(state, befund(art))
    assert frage["anlass"] == gp.REGEL_HALT_ANLASS
    assert gp._regel_halt_antwort(state, "go", befund(art))["antwort_halt_grund"]
    assert not kommentare and not landungen


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_route_pruefung(rand, stellung):
    state, _, _ = rand
    state.update(halte_h4=stellung, naechstes_ziel="ende", pruefen_returncode=0)
    assert gp.route_nach_pruefung(state) == (gp.ANTWORT_HALT_KNOTEN if stellung == "an" else "abschluss_node")


def starter_args(tmp_path, marker="", quelle="plan"):
    papier = tmp_path / "auftrag.md"
    papier.write_text(f"<!-- reno:dateien -->\n`regeln/probe.md` {marker}\n<!-- /reno:dateien -->", encoding="utf-8")
    return SimpleNamespace(fortsetzen=None, steuer_profil=None,
                           plan_doc=[str(papier)] if quelle == "plan" else [],
                           plan_docs_from=None, regel_go=None,
                            build_task_file=str(papier) if quelle == "auftrag" else None)


def _mit_geltung(args):
    """Direktprobe: dieselbe explizite Entscheidung wie im echten Starter."""
    args._tafel_gilt = ht.tafel_gilt()
    return args


@pytest.fixture
def starter(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("3056", "ticket-3056"))
    kommentare = []
    def gh(args, zeit, eingabe=None):
        if args[:2] == ["issue", "view"]:
            return json.dumps({"body": "", "comments": [{"body": "Halte-Tafel: h4=aus"}]}), None
        if args[:2] == ["issue", "comment"]:
            kommentare.append(eingabe)
        return "https://github.com/o/r/issues/3056#issuecomment-123", None
    monkeypatch.setattr(ht, "_gh", seiten_gh(gh))  # #5423
    return kommentare


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_starter_draft(starter, tmp_path, monkeypatch, stellung):
    args = starter_args(tmp_path)
    monkeypatch.setattr(ht, "stellung", lambda *a: (stellung, "Ticket", []))
    result = gs._vorflug_regel_draft(_mit_geltung(args), None)
    assert (result is None) == (stellung != "an")
    assert len(starter) == (0 if stellung == "an" else 1)


@pytest.mark.parametrize("marker,wort", [("(löschen)", "Löschung"), ("(loeschen)", "Loeschung"), ("(schnitt)", "Schnitt")])
@pytest.mark.parametrize("quelle", ["plan", "auftrag"])
def test_starter_loeschungs_tor(starter, tmp_path, monkeypatch, marker, wort, quelle):
    args = starter_args(tmp_path, marker, quelle)
    monkeypatch.setattr(ht, "stellung", lambda *a: ("an", "Grundstellung", []))
    bisher = gs._vorflug_regel_draft(_mit_geltung(args), None)
    assert bisher and "Draft-Go" in bisher
    monkeypatch.setattr(ht, "stellung", lambda *a: ("aus", "Ticket", []))
    assert gs._vorflug_regel_draft(_mit_geltung(args), None) == bisher
    args.regel_go = "2026-11-28 Freigabe"
    assert "Löschungs-Tor" in gs._vorflug_regel_draft(_mit_geltung(args), None)
    args.regel_go = f"2026-11-28 {wort} regeln/probe.md freigegeben"
    assert gs._vorflug_regel_draft(_mit_geltung(args), None) is None
    assert starter == []


def test_starter_fortsetzen_unveraendert(starter, tmp_path):
    args = starter_args(tmp_path)
    args.fortsetzen = "go"
    assert gs._vorflug_regel_draft(_mit_geltung(args), None) is None
    assert not starter


def test_starter_gemischt_loeschungs_go_protokolliert_aenderung(starter, tmp_path):
    args = starter_args(tmp_path)
    Path(args.plan_doc[0]).write_text(
        "<!-- reno:dateien -->\n`regeln/weg.md` (löschen)\n`regeln/probe.md`\n<!-- /reno:dateien -->",
        encoding="utf-8")
    args.regel_go = "2026-11-28 Löschung regeln/weg.md freigegeben"
    assert gs._vorflug_regel_draft(_mit_geltung(args), None) is None
    assert len(starter) == 1 and "Draft-Go vor dem Bau?" in starter[0]


def test_draft_tor_alle_pfade_je_zeile():
    result = gs._regel_draft_loeschung(gp.REGEL_PFADE,
        "`regeln/eins.md`, `regeln/zwei.md` (löschen)")
    assert {t["pfad"] for t in result} == {"regeln/eins.md", "regeln/zwei.md"}
    assert all(t["loeschung"] for t in result)


@pytest.mark.parametrize("marker,wort", [("(löschen)", "Löschung"), ("(schnitt)", "Schnitt")])
@pytest.mark.parametrize("stellung", ["aus", "semi"])
def test_vor_bau_umgeht_nicht_loeschungs_tor(starter, tmp_path, monkeypatch, marker, wort, stellung):
    args = starter_args(tmp_path, marker)
    args.steuer_profil = "vor_bau"
    monkeypatch.setattr(ht, "stellung", lambda *a: (stellung, "Ticket", []))
    abbruch = gs._vorflug_regel_draft(_mit_geltung(args), None)
    assert "--regel-go" in abbruch
    assert ("Loeschung" if wort == "Löschung" else wort) + " regeln/probe.md" in abbruch
    assert "--steuer-profil vor_bau" not in abbruch
    args.regel_go = "2026-11-28 Freigabe"
    assert "Löschungs-Tor" in gs._vorflug_regel_draft(_mit_geltung(args), None)
    args.regel_go = f"2026-11-28 {wort} regeln/probe.md freigegeben"
    assert gs._vorflug_regel_draft(_mit_geltung(args), None) is None
    assert starter == []


@pytest.mark.parametrize("marker", ["(löschen)", "(schnitt)"])
@pytest.mark.parametrize("profil", [None, "vor_bau"])
@pytest.mark.parametrize("randfall", ["an", "ohne_tafel", "unlesbar", "ohne_ticket"])
def test_starter_bisheriges_verhalten_ausserhalb_h4_ausnahme(
        starter, tmp_path, monkeypatch, marker, profil, randfall):
    args = starter_args(tmp_path, marker)
    args.steuer_profil = profil
    if randfall == "ohne_tafel":
        monkeypatch.delenv("CLAUDECODE")
    elif randfall == "ohne_ticket":
        monkeypatch.setattr(gs, "_ticket_identitaet", lambda: (None, None))
    else:
        monkeypatch.setattr(ht, "stellung", lambda *a: (
            "an", "Grundstellung", ["nicht lesbar"] if randfall == "unlesbar" else []))
    for wortlaut in (None, "2026-11-28 Löschung regeln/probe.md freigegeben"):
        args.regel_go = wortlaut
        result = gs._vorflug_regel_draft(_mit_geltung(args), None)
        if profil == "vor_bau":
            assert result is None
        else:
            assert "Draft-Go" in result
    assert starter == []


def test_draft_tor_scharfes_s_vor_pfad(starter, tmp_path):
    args = starter_args(tmp_path)
    Path(args.plan_doc[0]).write_text(
        "<!-- reno:dateien -->\nStraße `regeln/probe.md` (löschen)\n<!-- /reno:dateien -->",
        encoding="utf-8")
    args.regel_go = "2026-11-28 Löschung regeln/probe.md freigegeben"
    assert gs._vorflug_regel_draft(_mit_geltung(args), None) is None
    assert not starter


def test_beispiel_13_detail_regel_auslegung():
    pfad = (Path(__file__).resolve().parents[1] / "regeln/vor-jedem-bau-schritt-ueberhaupt/"
            "regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md")
    text = pfad.read_text(encoding="utf-8")
    abschnitt = text.split("## Halte-Tafel (Ticket-Sitzung im Chat)", 1)[1].split("\n## ", 1)[0]
    assert "**`h4` und Erst-Entwurf:**" in abschnitt
    assert "Entwurf mit sichtbarem Diff ausgewiesen (Bilanz/Pull-Request), ohne Hans-Go" in abschnitt
    assert "Löschung statt Verschiebung und Schnitt über 50 % bleiben in jeder Stellung Halt" in abschnitt
    # B1 (#4395): die feste Löschungsausnahme hängt nicht an der Tafel-Stellung.
    assert ("ausgenommen von der Löschung sind die Fälle der Halte-Liste (2): "
            "eigene, nie versionierte Wegwerf-Dateien im eigenen Ticket-Ordner "
            "und die Räum-Orte laut `regel_raeum_orte`") in abschnitt


def test_starter_marke_fehlt_meldet_geschriebenen_kommentar(starter, tmp_path, monkeypatch):
    gh = ht._gh
    def ohne_marke(args, *a, **k):
        return (None, "Marke fehlt") if args[:2] == ["issue", "edit"] else gh(args, *a, **k)
    monkeypatch.setattr(ht, "_gh", ohne_marke)
    result = gs._vorflug_regel_draft(_mit_geltung(starter_args(tmp_path)), None)
    assert "Kommentar geschrieben, Marke fehlt" in result
    assert "nicht geschrieben" not in result
    assert len(starter) == 1


def test_starter_hat_kein_wirkungsloses_tafel_flag():
    assert "--tafel-gilt" not in gs.build_parser()._option_string_actions


@pytest.mark.parametrize("abbruch", ["vorflug", "doppelstart"])
def test_starter_abbruch_vor_start_schreibt_kein_protokoll(starter, tmp_path, monkeypatch, capsys, abbruch):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    schreibe_bau_auftrag(Path(argv[argv.index("--build-task-file") + 1]),
        "<!-- reno:dateien -->\n`regeln/probe.md`\n<!-- /reno:dateien -->")
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "laeufe"))
    if abbruch == "vorflug":
        monkeypatch.setattr(gs, "_vorflug_beispiel_auftrag_plan", lambda *a: "Abbruch Probe vor Wache")
    else:
        monkeypatch.setattr(gs, "_lebender_lauf", lambda *a: (
            {"run_id": "testlauf", "pid": 123}, "confirmed_same"))
    def kein_start(*a, **k):
        pytest.fail("kein Start nach Abbruch")
    monkeypatch.setattr(gs, "_starte_lauf", kein_start)
    assert gs.main(argv) == 2
    err = capsys.readouterr().err
    assert ("Abbruch Probe vor Wache" if abbruch == "vorflug" else "kein zweiter Start") in err
    assert starter == []


def test_testumgebung_sperrt_gh_und_entfernt_claudecode(monkeypatch):
    import os
    assert "CLAUDECODE" not in os.environ
    def kein_prozess(*a, **k):
        pytest.fail("echtes gh darf nicht gestartet werden")
    monkeypatch.setattr(ht.subprocess, "run", kein_prozess)
    antwort, fehler = ht._gh(["issue", "view", "3056"], ht.LESE_ZEIT)
    assert antwort is None and "kein echtes halte_tafel._gh" in fehler


def test_starter_ohne_claude_oder_unlesbar(starter, tmp_path, monkeypatch):
    args = starter_args(tmp_path)
    monkeypatch.delenv("CLAUDECODE")
    assert "Draft-Go" in gs._vorflug_regel_draft(_mit_geltung(args), None)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(ht, "_gh", lambda *a, **k: (None, "unlesbar"))
    assert "Draft-Go" in gs._vorflug_regel_draft(_mit_geltung(args), None)
    assert not starter


def test_starter_schreibfehler(starter, tmp_path, monkeypatch):
    monkeypatch.setattr(ht, "stellung", lambda *a: ("aus", "Ticket", []))
    monkeypatch.setattr(ht, "_gh", lambda *a, **k: (None, "unlesbar"))
    assert "Abbruch vor dem Graph-Start" in gs._vorflug_regel_draft(
        _mit_geltung(starter_args(tmp_path)), None)


@pytest.mark.parametrize("fortsetzen", [None, "go"])
def test_starter_reicht_geltung_weiter(monkeypatch, tmp_path, fortsetzen):
    args = gs.build_parser().parse_args(_basis_args(tmp_path))
    args.fortsetzen = fortsetzen
    args.welle_id = args.set_id = "ticket-3056"
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("3056", "ticket-3056"))
    monkeypatch.delenv("CLAUDECODE", raising=False)
    assert "--tafel-gilt" not in gs._graph_kommando(_mit_geltung(args))
    monkeypatch.setenv("CLAUDECODE", "")
    assert gs._graph_kommando(_mit_geltung(args)).count("--tafel-gilt") == 1


@pytest.mark.schwer(warum_nicht_leichter="Prueft echte Halt/Fortsetzen-Checkpoints mit bestehendem Git-Rig", zustaendig="T3056")
@pytest.mark.parametrize("stellung", ["aus", "semi"])
def test_echter_faden_h4_wechsel(lauf, tmp_path, monkeypatch, spur, stellung):
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    aktuell = {"h4": "an"}
    kommentare = []
    def gh(args, zeit, eingabe=None):
        if args[:2] == ["issue", "view"]:
            return json.dumps({"body": "", "comments": [{"body": "Halte-Tafel: h4=" + aktuell["h4"]}]}), None
        if args[:2] == ["issue", "comment"]:
            kommentare.append(eingabe)
        return "https://github.com/o/r/issues/3056#issuecomment-123", None
    monkeypatch.setattr(ht, "_gh", seiten_gh(gh))  # #5423
    run = gp.run
    def mit_altem_beispiel_anlass(state, *a, **k):
        return run({**state, "antwort_halt_anlass": gp.BEISPIEL_HALT_ANLASS,
                    "audit_halt_weg": "bindet"}, *a, **k)
    monkeypatch.setattr(gp, "run", mit_altem_beispiel_anlass)
    assert gp.main(_argv(rig, "--von", "landung", "--tafel-gilt")) == 2
    assert rig.final[-1]["regel_halt_fp"]
    assert not spur.von("landen")
    aktuell["h4"] = stellung
    assert gp.main(_argv(rig, "--fortsetzen", "go", "--tafel-gilt")) == 0
    assert rig.final[-1]["halte_h4"] == stellung
    assert rig.final[-1]["regel_halt_fp"] is None
    assert rig.final[-1]["antwort_halt_anlass"] is None
    assert rig.final[-1]["regel_protokoll_geschrieben"] is True
    assert len(kommentare) == 1
    assert len(spur.von("landen")) == 1
    assert "gegencheck_node" not in spur.knoten


@pytest.mark.schwer(warum_nicht_leichter="Beispiel 15 braucht den Voll-Lauf mit beantworteter Kontra und echten Checkpoints", zustaendig="T3056")
@pytest.mark.parametrize("stellung", ["aus", "semi"])
def test_voll_faden_h4_wechsel_mit_kontra(lauf, tmp_path, monkeypatch, spur, stellung):
    def modell_antwort(etikett, cmd):
        if etikett == "kontra":
            return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({
                "auswertbar": 2, "gegencheck": {"findings": [{
                    "run_status": "ok", "pruefung_id": "kontra000003", "raw_output":
                    "## KONTRA-BEFUND\nBauteil A -> streichen - Beleg: fixture.py:1"}]}}))
        return None
    rig = _rig(tmp_path, monkeypatch, spur, antwort=modell_antwort)
    _regel_datei_im_zweig(rig)
    aktuell = {"h4": "an"}
    kommentare = []
    def gh(args, zeit, eingabe=None):
        if args[:2] == ["issue", "view"]:
            return json.dumps({"body": "", "comments": [{
                "body": "Halte-Tafel: h4=" + aktuell["h4"]}]}), None
        if args[:2] == ["issue", "comment"]:
            kommentare.append(eingabe)
        return "https://github.com/o/r/issues/4711#issuecomment-123", None
    monkeypatch.setattr(ht, "_gh", seiten_gh(gh))  # #5423
    argv = _argv(rig, "--tafel-gilt", "--konzept-doc", PLAN_DOC,
                 "--hauptplan-doc", PLAN_DOC)
    assert gp.main(argv) == 2
    assert rig.final[-1]["kontra_angriffe"]
    assert not rig.final[-1].get("regel_halt_fp")
    assert not spur.von("bau")  # Beweislast zuerst, vor dem Bau.
    assert gp.main(argv + ["--fortsetzen", "go"]) == 2
    assert rig.final[-1]["regel_halt_fp"]
    assert rig.final[-1]["kontra_angriffe"]
    assert rig.final[-1]["pruefen_returncode"] == 0
    assert not spur.von("landen")
    vorher = list(spur.knoten)
    aktuell["h4"] = stellung
    assert gp.main(argv + ["--fortsetzen", "go"]) == 0
    final = rig.final[-1]
    assert final["regel_halt_fp"] is None
    assert final["antwort_halt_anlass"] is None
    assert final["regel_protokoll_geschrieben"] is True
    assert final["abschluss_ergebnis"] == "gelandet"
    assert len(kommentare) == len(spur.von("landen")) == 1
    assert "h4 · " + stellung in kommentare[0]
    assert spur.knoten[len(vorher):] == ["antwort_halt_node", "abschluss_node"]
    assert len(spur.von("kontra")) == len(spur.von("bau")) == 1


@pytest.mark.schwer(warum_nicht_leichter="Neustart nach Lande-/Markenfehler braucht echte Checkpoints", zustaendig="T3056")
@pytest.mark.parametrize("fehler", ["landen", "marke"])
@pytest.mark.parametrize("diff_geaendert", [False, True])
def test_landung_neustart_behaelt_protokoll(lauf, tmp_path, monkeypatch, spur, fehler, diff_geaendert):
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    kommentare = []
    erster_lauf = {"aktiv": True}
    def gh(args, zeit, eingabe=None):
        if args[:2] == ["issue", "view"]:
            return json.dumps({"body": "", "comments": [{"body": "Halte-Tafel: h4=aus"}]}), None
        if args[:2] == ["issue", "comment"]:
            kommentare.append(eingabe)
        if args[:2] == ["issue", "edit"] and fehler == "marke" and erster_lauf["aktiv"]:
            return None, "Marke fehlt"
        return "https://github.com/o/r/issues/3056#issuecomment-123", None
    monkeypatch.setattr(ht, "_gh", seiten_gh(gh))  # #5423
    rig_modul = gp.subprocess  # sein `run` ist der Stand des Rigs (git echt, Rest Attrappe)
    landungen = []
    def prozess(cmd, *a, **k):
        if any(str(c).endswith("ticket_sitzung.py") for c in cmd):
            landungen.append(cmd)
            if fehler == "landen" and erster_lauf["aktiv"]:
                return SimpleNamespace(returncode=2)
        zusatz = k.pop("creationflags", 0)
        return rig_modul.run(cmd, *a, **k, **verborgen_kwargs(zusatz))
    class _Prozess:
        run = staticmethod(prozess)
        DEVNULL = subprocess.DEVNULL  # mehr greift der Graph an `subprocess` nicht ab
    monkeypatch.setattr(gp, "subprocess", _Prozess())
    assert gp.main(_argv(rig, "--von", "landung", "--tafel-gilt")) == 1
    assert rig.final[-1]["regel_protokoll_geschrieben"] is True
    assert rig.final[-1].get("regel_protokoll_marke_offen", False) == (fehler == "marke")
    alter_fp = rig.final[-1]["regel_protokoll_fp"]
    if diff_geaendert:
        original = gp._regel_diff_befund
        def neuer_diff(wurzel):
            fund = original(wurzel)
            return {**fund, "diff": fund["diff"] + "\n+weitere Regel-Aenderung"}
        monkeypatch.setattr(gp, "_regel_diff_befund", neuer_diff)
    erster_lauf["aktiv"] = False
    assert gp.main(_argv(rig, "--von", "landung", "--tafel-gilt")) == 0
    assert rig.final[-1]["regel_protokoll_geschrieben"] is True
    assert not rig.final[-1].get("regel_protokoll_marke_offen")
    assert len(kommentare) == (2 if diff_geaendert else 1)
    assert (rig.final[-1]["regel_protokoll_fp"] != alter_fp) == diff_geaendert
    assert len(landungen) == (2 if fehler == "landen" else 1)


@pytest.mark.schwer(warum_nicht_leichter="Gespeichertes aus darf beim Fortsetzen ohne Flag nicht gelten", zustaendig="T3056")
def test_echter_faden_ohne_flag_setzt_an(lauf, tmp_path, monkeypatch, spur):
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    aktuell = {"h4": "an"}
    def gh(*a, **k):
        return json.dumps({"body": "", "comments": [{"body": "Halte-Tafel: h4=" + aktuell["h4"]}]}), None
    monkeypatch.setattr(ht, "_gh", seiten_gh(gh))  # #5423
    assert gp.main(_argv(rig, "--von", "landung", "--tafel-gilt")) == 2
    # Einen gespeicherten aus-Wert simulieren, ohne den wartenden Halt zu verlassen.
    graph = gp.build_graph(checkpoint_db=str(tmp_path / "cp.sqlite"))
    try:
        graph.update_state({"configurable": {"thread_id": "ticket-4711"}}, {"halte_h4": "aus"})
    finally:
        graph.checkpointer.conn.close()
    assert gp.main(_argv(rig, "--fortsetzen", "go")) == 1
    assert rig.final[-1]["halte_h4"] == "an"
    assert not spur.von("landen")
