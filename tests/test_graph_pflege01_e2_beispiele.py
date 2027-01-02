"""SYS-GRAPH-PFLEGE-01 E2: die fuenf abgenommenen Beispiele als Tests, VOR dem Bau.

Beispiel 1 (101-t1508): ein Pruefer begruendet sein NO-GO nur im Freitext
  (`raw_output`) -> belegt, kein Pruefer-Tausch, der Lauf haelt zum Urteil.
Beispiel 2: belegtes Audit-NO-GO haelt vor dem naechsten Bau, Wortlaut ungekuerzt.
Beispiel 3: reines Parser-NO-GO ohne Text -> Pruefer-Tausch (unveraendert).
Beispiel 4: nach zwei Ueberarbeitungs-Runden endet der Lauf am Rundendeckel.
Beispiel 5: am Halt bedeutet `go` "bindet nicht", `bindet` "zurueck an den
  Bauer", jede andere Antwort beendet den Lauf mit Grund.

Keine Modellaufrufe, kein Netz, kein echter build.py-Lauf: nur die
Prozessgrenze (subprocess.run) ist ersetzt. Die Tests legen sich nicht auf
Namen neuer Konstanten oder Zustandsfelder fest — nur auf das Verhalten und
die Antwortwoerter `go` / `bindet`.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eskalation as es  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402

S = es.Situation

# Eindeutige Zeichenketten, die im Wortlaut ungekuerzt wiederzufinden sein muessen.
_EINWAND_ANFANG = "EINWAND-ANFANG-7f3a: scripts/x.py:12 behauptet A, der Code tut B."
_EINWAND_ENDE = "EINWAND-ENDE-9c1d: deshalb muss die Pruefung die Bindung nachziehen."
_LANGER_TEXT = (_EINWAND_ANFANG + "\n" + ("Fuelltext zur Laenge, Absatz. " * 120)
                + "\n" + _EINWAND_ENDE)


# --------------------------------------------------------------------------- #
# Bausteine
# --------------------------------------------------------------------------- #
class _Prozess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _finding(verdict="NO-GO", **kw):
    f = {"cli": "opencode", "model": "openai/gpt-5.6-sol", "adapter_exit": 0,
         "returncode": 0, "run_status": "ok", "verdict": verdict,
         "blockers": [], "note": "", "pruefblockade": []}
    f.update(kw)
    return f


def _bericht_stdout(findings, exit_verdict="NO-GO"):
    return json.dumps({"native": "claude", "native_key": "claude",
                       "findings": findings, "exit_verdict": exit_verdict},
                      ensure_ascii=False)


def _report(findings, exit_code=2):
    return {"exit_code": exit_code, "findings": findings}


def _es_state(**kw):
    st = {"welle_id": "TEST-e2-beispiele", "set_id": "ticket-9001",
          "native": "claude", "build_returncode": 0, "test_returncode": 0,
          "test_commit_sha": "abc123", "test_gate_ok": True,
          "test_output_tail": [], "pruefen_returncode": None, "stufe": 0,
          "versuche_inhalt": 0, "versuche_infra": 0, "versuche_stale": 0,
          "modell_wechsel": 0, "fingerprint_historie": [],
          "pruefer_override": [], "effort_override": [],
          "lauf_start_ts": 1000.0, "eskalation_aktiv": True}
    st.update(kw)
    return st


def _roh_nur_text(einwand_text):
    """Freitext einer Pruefer-Antwort: Begruendung + Verdikt-Zeile, sonst nichts
    Strukturiertes (kein `einwaende`, keine `blockers`, keine `note`)."""
    return "Pruefung der Fragen.\n\nEINWAND: " + einwand_text + "\n\nVERDIKT: NO-GO"


@pytest.fixture(autouse=True)
def _wegwurf_hauptordner(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("wegwurf-hauptordner")
    monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(root))
    return str(root)


@pytest.fixture
def audit_lauf(tmp_path, monkeypatch):
    """Echter Graph mit Checkpoint im tmp-Ordner (Muster `nogo_leser_lauf`);
    Eskalation an, Profil `test` ohne statischen Halt."""
    (tmp_path / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fixture-head")
    state = {
        "welle_id": "TEST-e2-beispiele", "set_id": "ticket-9002",
        "build_cli": "opencode", "build_model": "some-model",
        "build_task_file": "task.md", "build_out_dir": "out",
        "build_returncode": None, "test_path": "tests/some_test.py",
        "test_returncode": None, "test_commit_sha": None, "native": "claude",
        "prompt_file": "prompt.md", "pruefen_returncode": None,
        "pruefen_verdict": None,
        "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0,
        "versuche_stale": 0, "modell_wechsel": 0, "fingerprint_historie": [],
        "pruefer_override": [], "wechsel_vermerk": [], "effort_override": [],
        "bau_modell_override": None, "bau_cli_override": None,
        "pruefen_report": None, "eskalation_log": [], "abbruch_grund": None,
        "lauf_start_ts": None, "eskalation_aktiv": True, "letzte_quelle": "",
        "naechstes_ziel": "", "test_gate_ok": None, "test_output_tail": [],
        "main_root": None,
        "bau_go_block_grund": None,
        "checkpoint_db": str(tmp_path / "cp.sqlite"),
        "plan_tor_scharf": False, "plan_block_grund": None,
        "vorfeld_tor_scharf": False, "steuer_profil_name": "test",
        "steuer_profil_halt_vor": [], "steuer_profil_halt_nach": [],
        "teil": None, "antwort_halt_antwort": None, "antwort_halt_grund": None,
        "freigegebener_plan_fp": None, "freigabe_block_grund": None,
    }
    return state


def _runner(spur, findings, exit_verdict="NO-GO", exit_code=2):
    """subprocess.run-Ersatz: Bau/pytest gruen, Pruefer liefert das NO-GO."""
    def fake(cmd, *a, **k):
        teile = [str(c) for c in cmd]
        if str(gp.GEGENCHECK_SCRIPT) in teile:
            spur.append("pruefen")
            return _Prozess(exit_code, _bericht_stdout(findings, exit_verdict))
        if str(gp.BUILD_SCRIPT) in teile:
            spur.append("bau")
            if "--wahl-bericht" in teile:
                pfad = teile[teile.index("--wahl-bericht") + 1]
                with open(pfad, "w", encoding="utf-8") as datei:
                    json.dump({"wahl": gp.WAHL_GEZOGEN,
                               gp.WAHL_BERICHT_FELD_CLI: "opencode",
                               gp.WAHL_BERICHT_FELD_MODEL: "rotation-modell"},
                              datei)
        return _Prozess(0, "")
    return fake


def _frage_text(frage):
    """Die ganze Halt-Frage als Text (Dict oder String) — ohne Feldnamen-Wissen."""
    return frage if isinstance(frage, str) else json.dumps(frage, ensure_ascii=False)


def _interrupt_frage(ergebnis):
    unterbrechungen = ergebnis.get("__interrupt__")
    assert unterbrechungen, (
        "kein Halt: der Graph lief nach dem Audit-NO-GO ohne Router-Urteil "
        "weiter (build_returncode=%r, eskalation_log=%r)"
        % (ergebnis.get("build_returncode"),
           [(e.get("situation"), e.get("ziel")) for e in
            ergebnis.get("eskalation_log") or []]))
    assert len(unterbrechungen) == 1, "genau EIN interrupt erwartet"
    return unterbrechungen[0].value


# --------------------------------------------------------------------------- #
# Beispiel 1 — Nachstellung 101-t1508
# --------------------------------------------------------------------------- #
def test_beispiel_1_einordnung_text_nogo_im_rohtext_ist_belegt():
    """Ebene Einordnung: NO-GO, Begruendung nur im raw_output, keine
    strukturierten Felder -> PRUEF_NO_GO (heute: PRUEF_NO_GO_UNBELEGT)."""
    f = _finding(raw_output=_roh_nur_text(_EINWAND_ANFANG))
    assert es.classify(_es_state(), _report([f])) is S.PRUEF_NO_GO


def test_beispiel_1_einordnung_kein_pruefer_tausch():
    """Die Entscheidung geht zurueck an den Bauer, nicht an einen anderen
    Pruefer (Achse/Slot des Tauschs: modell/pruefer)."""
    f = _finding(raw_output=_roh_nur_text(_EINWAND_ANFANG))
    ent = es.entscheide(_es_state(), _report([f]), "pruefung", jetzt=1001.0)
    assert ent.situation is S.PRUEF_NO_GO
    assert ent.ziel == "bauen"
    assert not (ent.achse == "modell" and ent.slot == "pruefer"), \
        "Pruefer-Tausch statt Rueckweg zum Bauer"


def test_beispiel_1_graph_haelt_mit_dem_einwand_im_wortlaut(
        audit_lauf, monkeypatch):
    """Ebene Graph: der Lauf haelt (ein interrupt), kein zweiter Bau-Lauf,
    der Einwand steht in der Frage."""
    spur = []
    f = _finding(raw_output=_roh_nur_text(_LANGER_TEXT))
    monkeypatch.setattr(gp.subprocess, "run", _runner(spur, [f]))
    erster = gp.run(audit_lauf, steuer_profil="test")
    frage = _interrupt_frage(erster)
    assert spur.count("bau") == 1, "vor dem Halt darf nur der erste Bau liefen"
    assert _EINWAND_ANFANG in _frage_text(frage)
    assert not any(e.get("achse") == "modell" and e.get("slot") == "pruefer"
                   for e in erster.get("eskalation_log") or []), \
        "es gab einen Pruefer-Tausch"


# --------------------------------------------------------------------------- #
# Beispiel 2 — belegtes Audit-NO-GO haelt vor dem naechsten Bau
# --------------------------------------------------------------------------- #
def test_beispiel_2_belegtes_nogo_haelt_vor_dem_naechsten_bau(
        audit_lauf, monkeypatch):
    spur = []
    f = _finding(einwaende=[_LANGER_TEXT])
    monkeypatch.setattr(gp.subprocess, "run", _runner(spur, [f]))
    erster = gp.run(audit_lauf, steuer_profil="test")
    _interrupt_frage(erster)
    assert spur == ["bau", "pruefen"], \
        "Reihenfolge vor dem Halt: genau ein Bau, ein Audit, dann Halt (%r)" % spur
    stand = gp.faden_steuere_stand(audit_lauf["checkpoint_db"],
                                   audit_lauf["welle_id"])
    assert stand["halt_art"] == "dynamisch"
    assert stand["next"] == ["antwort_halt_node"]


def test_beispiel_2_wortlaut_ungekuerzt_und_antworten_genannt(
        audit_lauf, monkeypatch):
    spur = []
    f = _finding(einwaende=[_LANGER_TEXT])
    monkeypatch.setattr(gp.subprocess, "run", _runner(spur, [f]))
    frage = _frage_text(_interrupt_frage(gp.run(audit_lauf, steuer_profil="test")))
    assert _EINWAND_ANFANG in frage and _EINWAND_ENDE in frage
    assert _LANGER_TEXT in frage, "Wortlaut gekuerzt oder verfaelscht"
    assert "go" in frage and "bindet" in frage


# --------------------------------------------------------------------------- #
# Beispiel 3 — reines Parser-NO-GO ohne Text: Pruefer-Tausch (unveraendert)
# --------------------------------------------------------------------------- #
def test_beispiel_3_parser_nogo_ohne_text_ist_unbelegt_und_tauscht_pruefer():
    f = _finding(raw_output="VERDIKT: NO-GO")
    rep = _report([f])
    assert es.classify(_es_state(), rep) is S.PRUEF_NO_GO_UNBELEGT
    ent = es.entscheide(_es_state(), rep, "pruefung", jetzt=1001.0)
    assert ent.situation is S.PRUEF_NO_GO_UNBELEGT
    assert ent.ziel == "pruefen" and ent.achse == "modell" and ent.slot == "pruefer"


def test_beispiel_3_pruefblockade_text_zaehlt_nicht_als_beleg():
    f = _finding(raw_output="PRUEFBLOCKADE: kein Lesezugriff auf docs/x.md\n"
                            "VERDIKT: NO-GO",
                 pruefblockade=["PRUEFBLOCKADE: kein Lesezugriff auf docs/x.md"])
    assert es.classify(_es_state(), _report([f])) is S.PRUEF_NO_GO_UNBELEGT


def test_beispiel_3_graph_ohne_text_kein_halt_sondern_pruefer_tausch(
        audit_lauf, monkeypatch):
    spur = []
    f = _finding(raw_output="VERDIKT: NO-GO")
    monkeypatch.setattr(gp.subprocess, "run", _runner(spur, [f]))
    ergebnis = gp.run(audit_lauf, steuer_profil="test")
    assert not ergebnis.get("__interrupt__"), "reines Parser-NO-GO darf nicht halten"
    log = [e for e in ergebnis.get("eskalation_log") or []
           if e.get("quelle") == "pruefung"]
    assert log and log[0]["situation"] == "PRUEF_NO_GO_UNBELEGT"
    assert log[0]["achse"] == "modell" and log[0]["slot"] == "pruefer"


# --------------------------------------------------------------------------- #
# Beispiel 4 — Rundendeckel nach zwei Ueberarbeitungs-Runden
# --------------------------------------------------------------------------- #
def _no_go_variante(n):
    return _report([_finding(blockers=["%d. Blocker Nr. %d, jedes Mal neu" % (n, n)])])


def _bucht_wie_knoten(state, ent):
    neu = dict(state)
    neu["stufe"] = ent.neue_stufe
    neu["versuche_inhalt"] = int(state.get("versuche_inhalt") or 0) + 1
    neu["fingerprint_historie"] = list(state.get("fingerprint_historie") or []) + \
        [ent.fingerprint]
    if ent.situation is S.PRUEF_NO_GO:
        neu["audit_nogo_runden"] = int(state.get("audit_nogo_runden") or 0) + 1
    return neu


def test_beispiel_4_einordnung_dritter_nogo_bricht_am_rundendeckel_ab():
    st = _es_state()
    for n in (1, 2):
        ent = es.entscheide(st, _no_go_variante(n), "pruefung", jetzt=1001.0)
        assert ent.abbruch is False, ent.grund
        st = _bucht_wie_knoten(st, ent)
    assert st["audit_nogo_runden"] == 2
    ent3 = es.entscheide(st, _no_go_variante(3), "pruefung", jetzt=1001.0)
    assert ent3.abbruch is True
    assert "max_audit_runden=2" in ent3.grund


def test_beispiel_4_graph_zwei_runden_dann_ende_kein_dritter_bau(
        audit_lauf, monkeypatch):
    """Mit Halt je NO-GO: Runde 1 -> Halt -> `bindet` -> Bau 2 -> Runde 2 ->
    Halt -> `bindet` -> Bau 3 -> Audit 3 -> Ende am Rundendeckel. (Heute ohne
    Halt: die Schleife laeuft durch; dann gilt dieselbe Bau-Zahl 3, ohne
    interrupt.) Entscheidend: nie ein vierter Bau, am Ende ein Abbruch-Grund."""
    spur = []
    stdout_findings = [_finding(blockers=["1. immer derselbe Blocker"])]
    monkeypatch.setattr(gp.subprocess, "run", _runner(spur, stdout_findings))
    ergebnis = gp.run(audit_lauf, steuer_profil="test")
    antworten = 0
    while ergebnis.get("__interrupt__") and antworten < 6:
        ergebnis = gp.run(audit_lauf, fortsetzen="bindet", steuer_profil="test")
        antworten += 1
    assert not ergebnis.get("__interrupt__"), "Lauf endete nicht"
    assert spur.count("bau") == 3, "Bau-Laeufe: %r" % spur
    assert spur.count("pruefen") == 3
    assert "max_audit_runden=2" in (ergebnis.get("abbruch_grund") or "")
    assert antworten == 2, \
        "je belegtem NO-GO vor einem weiteren Bau genau ein Halt (war: %d)" % antworten


# --------------------------------------------------------------------------- #
# Beispiel 5 — Antworten am Halt
# --------------------------------------------------------------------------- #
def _am_halt(audit_lauf, monkeypatch):
    spur = []
    f = _finding(einwaende=[_LANGER_TEXT])
    monkeypatch.setattr(gp.subprocess, "run", _runner(spur, [f]))
    erster = gp.run(audit_lauf, steuer_profil="test")
    _interrupt_frage(erster)
    return audit_lauf, spur


def test_beispiel_5_bindet_geht_zurueck_an_den_bauer_mit_einwand_im_auftrag(audit_lauf, monkeypatch):
    state, spur = _am_halt(audit_lauf, monkeypatch)
    assert spur.count("bau") == 1
    zweiter = gp.run(state, fortsetzen="bindet", steuer_profil="test")
    assert spur.count("bau") == 2, "bindet muss den Bauer erneut starten (%r)" % spur
    # der Einwand steckt im neuen Auftrag: irgendwo im Zustand oder im Auftragstext
    auftrag = json.dumps({k: v for k, v in zweiter.items()
                          if k not in ("__interrupt__",)}, default=str,
                         ensure_ascii=False)
    task = zweiter.get("build_task_file")
    if task and Path(str(task)).is_file():
        auftrag += Path(str(task)).read_text(encoding="utf-8", errors="replace")
    assert _EINWAND_ANFANG in auftrag, "Einwand fehlt im Auftrag an den Bauer"


@pytest.mark.parametrize("go_wort", ["go", "GO", "Go"])
def test_beispiel_5_go_bindet_nicht_kein_weiterer_bau(audit_lauf, monkeypatch, go_wort):
    state, spur = _am_halt(audit_lauf, monkeypatch)
    zweiter = gp.run(state, fortsetzen=go_wort, steuer_profil="test")
    assert not zweiter.get("__interrupt__")
    assert spur.count("bau") == 1, \
        "go darf keinen weiteren Bau-Lauf ausloesen (%r)" % spur
    assert not zweiter.get("abbruch_grund"), \
        "go ist kein Abbruch: weiter wie nach einem Ja"


@pytest.mark.parametrize("antwort", ["nein", "vielleicht", "go:abc", "bindet nicht"])
def test_beispiel_5_andere_antwort_beendet_den_lauf_mit_grund(audit_lauf, monkeypatch, antwort):
    state, spur = _am_halt(audit_lauf, monkeypatch)
    zweiter = gp.run(state, fortsetzen=antwort, steuer_profil="test")
    assert not zweiter.get("__interrupt__")
    assert spur.count("bau") == 1, "andere Antwort darf nicht bauen (%r)" % spur
    grund = (zweiter.get("antwort_halt_grund") or zweiter.get("abbruch_grund") or "")
    assert grund, "Lauf endete ohne benannten Grund"
    assert repr(antwort) in grund or antwort in grund, \
        "der Grund nennt die Antwort nicht: %r" % grund
