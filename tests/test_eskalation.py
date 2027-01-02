#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/eskalation.py + die W-GRAPH-5-Zusaetze in gegencheck.py.

Alle Tests laufen OHNE echten Modell-Aufruf und ohne Subprozess: das
Eskalations-Modul ist eine reine Abbildung Zustand -> Entscheidung, und die
Kandidatenliste und Hand-Kategorie werden ueber `kandidaten_fn=` bzw. einen
Patch von `_kategorie_quelle` injiziert, wo synthetische Daten gebraucht werden.
"""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402
import model_registry as mr  # noqa: E402


def test_nogo_belegt_pruefblockade_schlaegt_einwand_zeile():
    """E2 #2221 Runde 3: Werkzeug-Ausfall bleibt Ausfall, auch mit EINWAND-Zeile."""
    assert es._nogo_belegt({"einwaende": ["EINWAND: x"], "pruefblockade": True}) is False
    assert es._nogo_belegt({"einwaende": ["EINWAND: x"]}) is True

#: Nur der explizite Registry-Durchstich unten braucht die Originalfunktion;
#: er injiziert runner und Katalog, sodass auch dort kein Prozess startet.
_ECHTE_ALLE_KANDIDATEN = mr.alle_kandidaten


@pytest.fixture(autouse=True)
def _pruef_freigaben_kunstmodelle(monkeypatch):
    # Ordnung/Registry-Tests benutzen historische Kunst-Zugaenge: Erlaubnis
    # explizit setzen, statt von der echten Handliste abzuhaengen (t3291 E1).
    paare = [("opencode", m) for m in (
        "openai/gpt-5.6-sol", "openai/gpt-5.6-terra",
        "zai-coding-plan/glm-5.2", "zai-coding-plan/gpt-5.6-sol")]
    paare.append(("claude", "sonnet"))
    from modellkarte import kategorie_quelle
    karte = {k: v["freigabe"] for k, v in kategorie_quelle().items()}
    karte.update({p: {"pruefung"} for p in paare})
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: karte)
    # Kunstkarten testen Ordnung/Token, nicht den neuen Beleg-Dateizugang.
    # Die echte Auswahl mit Datei-Belegen steht in test_pruef_freigabe.py.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))


# 80-t1365 / 80-t1366: Blockade und Vorab-Fehler haben getrennte Wege.
@pytest.mark.parametrize("blockade,expected", [([], es.Situation.PRUEF_UNPARSBAR),
    (["PRUEFBLOCKADE: Grund"], es.Situation.PRUEF_NO_GO_UNBELEGT)])
def test_pflege01_unparsed_blockade(blockade, expected):
    f = dict(_finding(verdict=None), pruefblockade=blockade)
    assert es.classify(_state(), _report(4, [f, _finding()])) is expected


@pytest.mark.parametrize("zeilen", [[], ["FEHLER: eins", "FEHLER: zwei"]])
def test_pflege01_terminal_grund_mit_stderr(zeilen):
    report = _report(1, parse_fehler="leer", stderr_fehler=zeilen)
    ent = _ent(_state(), report)
    assert ent.abbruch and ent.situation is es.Situation.UNBEKANNT
    suffix = " Ursache aus gegencheck.py: " + " | ".join(zeilen)
    assert ent.grund.endswith(suffix) if zeilen else "Ursache aus gegencheck.py" not in ent.grund


def test_pi_thinking_ladder_and_start():
    assert es.EFFORT_LEITER["pi"] == ("off", "minimal", "low", "medium", "high", "xhigh", "max")
    # #5536: Regel medium statt programmweitem Billig-Start low.
    assert es.regel_denkstufe("pi", "openai/gpt-6-luna") == "medium"
    for level in es.EFFORT_LEITER["pi"]:
        assert es.pruefe_effort("pi", level) == level
    assert es.effort_wert("pi", 1, "hoch") == "high"
    assert es.effort_wert("pi", 1, "runter") == "low"


def _freigegebene_testkandidaten():
    """Fester Pool mit echten Karten-Freigaben, ohne Live-Registry-Abruf."""
    from modellkarte import kategorie_quelle
    karte = kategorie_quelle()
    kandidaten = [{"cli": cli, "model": model} for cli, model in (
        ("claude", "claude-sonnet-5-6"),
        ("opencode", "openai/gpt-6.1-sol"),
        ("opencode", "opencode-go/deepseek-v4.1-flash"),
    )]
    assert all("pruefung" in karte[(k["cli"], k["model"])]["freigabe"]
               for k in kandidaten)
    return kandidaten, karte


def _bau_frei(monkeypatch, freigaben):
    """Bau-Freigabe-Naht der Eskalation deterministisch setzen
    (W-MODELLEINSATZ-BAUENTZUG-1): `freigaben` = {(cli, model): Tokens}. Ohne das
    laese `es.kandidaten("bauer")` die ECHTE Handliste — Kunst-Modelle der Tests
    stehen dort nicht und waeren (richtig) kein Bau-Ziel."""
    karte = {k: frozenset(v) for k, v in freigaben.items()}
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: dict(karte))


S = es.Situation


# W-FIX-2: Meldung nach TEST_ROT darf den bereits gelaufenen Test nicht verdecken.
@pytest.mark.parametrize("vorrunde", [None, "GRUEN", "PRUEF_NO_GO", "BAU_FEHLER", "TEST_STALE", "TEST_ROT"])
def test_wfix2_vorrunde_ist_pflicht_nur_nach_test_rot_wird_nachbau_leer(vorrunde):
    st = _state(build_returncode=3, bau_meldung="nichts zu ändern",
                versuche_inhalt=1, bau_commits=1, bau_commits_vor_runde=1,
                eskalation_log=[] if vorrunde is None else [{"situation": vorrunde}])
    expected = "NACHBAU_LEER" if vorrunde == "TEST_ROT" else "BAU_MELDUNG"
    assert es.classify(st, None, "test").value == expected
    assert es.classify(st, None, "bau") is S.BAU_MELDUNG
    for aenderung in ({"versuche_inhalt": 0}, {"bau_commits": 2},
                      {"build_returncode": 0}, {"bau_meldung": ""}):
        assert es.classify(dict(st, **aenderung), None, "test").value != "NACHBAU_LEER"


@pytest.mark.parametrize("aenderung", [
    {"test_returncode": None},
    *({"test_returncode": rc} for rc in es.TEST_INFRA_CODES),
    {"test_gate_ok": False},
])
def test_wfix2_wiederholungstest_nicht_aussagekraeftig_bleibt_bau_meldung(aenderung):
    st = _state(build_returncode=3, bau_meldung="nichts zu ändern",
                versuche_inhalt=1, eskalation_log=[{"situation": "TEST_ROT"}])
    st.update(aenderung)
    ent = es.entscheide(st, None, "test")
    assert ent.situation is S.BAU_MELDUNG and ent.abbruch


@pytest.mark.parametrize("rc", [0, 1])
def test_wfix2_hoechstens_ein_wiederholungstest_keine_schleife(rc):
    st = _state(build_returncode=3, bau_meldung="nichts zu ändern",
                versuche_inhalt=1, eskalation_log=[{"situation": "TEST_ROT"}],
                test_returncode=rc, test_rot_namen=["tests/x.py::test_rot"], stufe=2)
    ent = es.entscheide(st, None, "test")
    assert ent.situation.value == "NACHBAU_LEER"
    assert ent.ziel == "ende" and ent.abbruch is (rc != 0)
    assert not ent.ruecksetzen and ent.neue_stufe == 2
    assert ent.zaehler == ""
    assert "Bauer-Meldung (wörtlich): nichts zu ändern" in ent.grund
    if rc == 0:
        assert "grün" in ent.grund and "Prüfung" in ent.grund
    st["eskalation_log"].append({"situation": ent.situation.value})
    naechste = es.entscheide(st, None, "test")
    assert naechste.situation is S.BAU_MELDUNG
    assert naechste.ziel == "ende" and naechste.abbruch


@pytest.mark.parametrize("namen", [None, []])
def test_wfix2_abbruch_grund_ohne_namensfeld_sagt_es_laut(namen):
    st = _state(build_returncode=3, bau_meldung="nichts zu ändern",
                versuche_inhalt=1, eskalation_log=[{"situation": "TEST_ROT"}],
                test_returncode=1, test_output_tail=["vorher", "Fehler im Fremdbefehl"])
    if namen is not None:
        st["test_rot_namen"] = namen
    ent = es.entscheide(st, None, "test")
    assert ent.abbruch and ent.situation.value == "NACHBAU_LEER"
    assert "Testname nicht ermittelbar (letzte Ausgabezeile: Fehler im Fremdbefehl)" in ent.grund
    assert "Bauer-Meldung (wörtlich): nichts zu ändern" in ent.grund


@pytest.mark.parametrize("meldung", [
    "Beispiel 2 nicht erfüllbar",
    "nichts zu ändern; Beispiel 2 nicht erfüllbar",
    "Nicht nichts zu ändern",
    "Keine Änderung möglich: Zugang fehlt",
])
@pytest.mark.parametrize("rc", [0, 1])
def test_wfix2_blockade_meldung_nach_test_rot_bleibt_terminal(meldung, rc):
    st = _state(build_returncode=3, bau_meldung=meldung,
                bau_meldung_art="blockiert",
                versuche_inhalt=1, eskalation_log=[{"situation": "TEST_ROT"}],
                test_returncode=rc)
    ent = es.entscheide(st, None, "test")
    assert ent.situation is S.BAU_MELDUNG and ent.abbruch
    assert meldung in ent.grund


@pytest.mark.parametrize("meldung", [
    "nichts zu ändern", "Nichts zu ändern.", " nichts zu aendern! ",
    "Nichts zu ändern: Der Auftrag ist bereits im Commit abc erfüllt",
    "Ich habe in dieser Runde nichts geändert, der Auftrag ist erfüllt",
])
@pytest.mark.parametrize("rc", [0, 1])
def test_wfix2_leer_wird_am_feld_erkannt_nicht_am_wortlaut(meldung, rc):
    # Korrektur 2: strukturierte Art ersetzt den bisherigen Textvergleich.
    st = _state(build_returncode=3, bau_meldung=meldung, bau_meldung_art="leer",
                versuche_inhalt=1, eskalation_log=[{"situation": "TEST_ROT"}],
                test_returncode=rc, test_rot_namen=["tests/x.py::test_rot"])
    ent = es.entscheide(st, None, "test")
    assert ent.situation is S.NACHBAU_LEER and ent.abbruch is (rc != 0)


@pytest.mark.parametrize("meldung", ["nichts zu ändern", "BLOCKIERT: Beispiel nicht erfüllbar"])
@pytest.mark.parametrize("rc", [0, 1])
def test_wfix2_blockiert_mit_leer_aehnlichem_text_bleibt_bau_meldung(meldung, rc):
    st = _state(build_returncode=3, bau_meldung=meldung, bau_meldung_art="blockiert",
                versuche_inhalt=1, eskalation_log=[{"situation": "TEST_ROT"}],
                test_returncode=rc)
    ent = es.entscheide(st, None, "test")
    assert ent.situation is S.BAU_MELDUNG and ent.abbruch


@pytest.mark.parametrize("art", ["", None, "Leer", 1])
def test_wfix2_alt_umschlag_leerer_art_string_bleibt_bau_meldung(art):
    st = _state(build_returncode=3, bau_meldung="nichts zu ändern", bau_meldung_art=art,
                versuche_inhalt=1, eskalation_log=[{"situation": "TEST_ROT"}])
    ent = es.entscheide(st, None, "test")
    assert ent.situation is S.BAU_MELDUNG and ent.abbruch


@pytest.mark.parametrize("quelle", ["test", "bau", None])
@pytest.mark.parametrize("rc", [0, 1])
def test_wfix2_vorrunde_bau_fehler_quelle_test_wird_nachbau_leer(quelle, rc):
    eintrag = {"situation": "BAU_FEHLER"}
    if quelle is not None:
        eintrag["quelle"] = quelle
    st = _state(build_returncode=3, bau_meldung="Schon erfüllt", bau_meldung_art="leer",
                versuche_inhalt=1, eskalation_log=[eintrag], test_returncode=rc)
    ent = es.entscheide(st, None, "test")
    assert ent.situation is (S.NACHBAU_LEER if quelle == "test" else S.BAU_MELDUNG)
    assert ent.abbruch is (quelle != "test" or rc != 0)


def test_wfix2_nachbau_leer_hat_zeile_in_reaktions_tabelle():
    tabelle = es._baue_reaktionen(es.DEFAULT_REAKTIONEN)
    assert {s.value for s in tabelle} == {s.value for s in S}
    assert "NACHBAU_LEER" in {s.value for s in tabelle}
    reihe = tabelle[S("NACHBAU_LEER")]
    assert len(reihe) == 1
    assert reihe[0].ziel == "ende" and reihe[0].achse == "keine"
    assert reihe[0].zaehler == "" and reihe[0].slot == ""
    assert not reihe[0].terminal and reihe[0].richtung == ""


def _state(**kw):
    st = {
        "welle_id": "TEST-eskalation",
        "set_id": "ticket-9001",
        "native": "claude",
        "build_returncode": 0,
        "test_returncode": 0,
        "test_commit_sha": "abc123",
        "test_gate_ok": True,
        "test_output_tail": [],
        "pruefen_returncode": None,
        "stufe": 0,
        "versuche_inhalt": 0,
        "versuche_infra": 0,
        "versuche_stale": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": [],
        "pruefer_override": [],
        "effort_override": [],
        "lauf_start_ts": 1000.0,
        "eskalation_aktiv": True,
    }
    st.update(kw)
    return st


def _report(exit_code, findings=None, **kw):
    rep = {"exit_code": exit_code, "findings": findings or []}
    rep.update(kw)
    return rep


def _finding(adapter_exit=0, returncode=0, verdict="GO", blockers=None,
             stderr_tail="", raw_output="", cli="opencode",
             model="openai/gpt-5.6-sol"):
    # `stderr_tail` + `raw_output` seit W1/W2 (2026-08-06): der Befund traegt
    # den Fehlergrund, `classify` teilt danach den Sammeltopf auf.
    # `cli`/`model` seit W7 einstellbar: der Vermerk muss belegen koennen, wer
    # TATSAECHLICH lief (Audit-Blocker W7-R3).
    return {
        "cli": cli, "model": model,
        "adapter_exit": adapter_exit, "returncode": returncode,
        "verdict": verdict, "blockers": blockers or [],
        "stderr_tail": stderr_tail, "raw_output": raw_output,
    }


def _report_paar(exit_code, erstes=None, zweites=None):
    """Report mit zwei belegten Slots; Effort darf nie auf erfundene Namen mappen."""
    return _report(exit_code, [
        erstes or _finding(verdict=None),
        zweites or _finding(verdict=None, cli="opencode",
                            model="zai-coding-plan/glm-5.2"),
    ])


def _ent(state, report=None, quelle="pruefung", **kw):
    # Uhr an den Lauf-Start koppeln, sonst risse in JEDEM Test die
    # Laufzeit-Grenze (die Wanduhr steht bei ~1.8e9, der Lauf-Start bei 1000).
    kw.setdefault("jetzt", float(state.get("lauf_start_ts") or 0.0) + 1.0)
    return es.entscheide(state, report, quelle, **kw)


# =========================================================================== #
# 1 — Klassifikation je Situations-Art (alle elf)
# =========================================================================== #
def test_classify_gruen():
    assert es.classify(_state(), _report(0), "pruefung") is S.GRUEN


def test_classify_pruef_no_go():
    rep = _report(2, [_finding(verdict="NO-GO", blockers=["begruendeter Fund"])])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_NO_GO


@pytest.mark.parametrize("finding", [
    dict(verdict="NO-GO", blockers=[], note="",
         raw_output="Prüfblockade, keinen nachgewiesenen Codefehler"),
    dict(verdict="NO-GO", blockers=["Prüfblockade: keine Ausführungswerkzeuge"]),
    dict(verdict="NO-GO"),
    dict(verdict="NO-GO", blockers=[None, 42, "  "], note=False),
    dict(verdict="NO-GO", blockers=42, note=None),
])
def test_classify_pruef_no_go_unbelegt(finding):
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO_UNBELEGT


@pytest.mark.parametrize("text", [
    "Prüfblockade", "Pruefblockade", "kein Ausführungswerkzeug",
    "keine Ausführungswerkzeuge", "kein Ausfuehrungswerkzeug",
    "Werkzeugausfall", "Werkzeug-Ausfall", "Werkzeug Ausfall",
])
@pytest.mark.parametrize("feld", ["blockers", "note"])
def test_classify_pruef_no_go_pruefblockade(text, feld):
    finding = {"verdict": "NO-GO", feld: [text] if feld == "blockers" else text}
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO_UNBELEGT


@pytest.mark.parametrize("finding", [
    dict(verdict="NO-GO", einwaende=["scripts/x.py:12 — gibt None statt Liste"]),
    dict(verdict="NO-GO", blockers=["scripts/x.py:12 gibt None statt Liste zurück"],
         raw_output="Prüfblockade: no tools"),
    dict(verdict="NO-GO", note="scripts/x.py:12 gibt None statt Liste zurück"),
    dict(verdict="NO-GO", blockers=["Prüfblockade", "scripts/x.py:12 ist falsch"]),
    dict(verdict="NO-GO", blockers=["nicht die geforderte Liste zurückgegeben"]),
])
def test_classify_pruef_no_go_belegt(finding):
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO


@pytest.mark.parametrize("feld", ["blockers", "note"])
@pytest.mark.parametrize("text", [
    "scripts/x.py:12: users cannot access their records",
    "scripts/x.py:12: users are unable to run the export",
])
def test_classify_pruef_no_go_englischer_codefehler(feld, text):
    finding = {"verdict": "NO-GO", feld: [text] if feld == "blockers" else text}
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO


@pytest.mark.parametrize("feld", ["blockers", "note", "raw_output"])
def test_classify_pruef_no_go_blockade_mit_begleitprosa(feld):
    text = "Prüfblockade: Repository nicht lesbar\nDie Datei fehlt."
    finding = {"verdict": "NO-GO", feld: [text] if feld == "blockers" else text}
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO_UNBELEGT


@pytest.mark.parametrize("raw", [
    "Prüfblockade, keinen nachgewiesenen Codefehler",
    "VERDIKT: NO-GO",                      # reines Parser-NO-GO ohne Text
    "",
])
def test_classify_pruef_no_go_rohtext_ohne_begruendung_bleibt_unbelegt(raw):
    finding = _finding(verdict="NO-GO", raw_output=raw)
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO_UNBELEGT


# Loest den frueheren Test test_classify_pruef_no_go_rohtext_wird_nicht_gelesen ab
# (Ticket #2221, E2 Beispiel 1: eine Rohtext-Begruendung zaehlt als Beleg).
# SYS-GRAPH-PFLEGE-01 E2 (#2221): Begruendungstext im Rohtext ist ein Beleg
# (vorher `..._rohtext_wird_nicht_gelesen`: dieselben zwei Rohtexte ->
# PRUEF_NO_GO_UNBELEGT).
@pytest.mark.parametrize("raw", [
    "scripts/x.py:12 gibt None statt Liste. " * 100,
    "EINWAND: scripts/x.py:12 — gibt None statt Liste\nVERDIKT: NO-GO",
])
def test_classify_pruef_no_go_rohtext_begruendung_ist_beleg(raw):
    finding = _finding(verdict="NO-GO", raw_output=raw)
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO


def test_6047_nacktes_urteil_no_go_ist_unbelegt():
    """#6047: die `URTEIL:`-Zeile allein ist wie `VERDIKT:` kein Einwand."""
    for nackt in ["URTEIL: NO-GO", "**URTEIL:** NO GO", "__URTEIL: NO-GO__",
                  "URTEIL: NO-GO.", "URTEIL: NO\u2011GO", "VERDIKT: NO-GO.",
                  "Gate: NO\u2011GO"]:
        assert es.einwand_belegt({"raw_output": nackt}) is False, nackt
    for begruendet in ["Der Test ist rot.", "scripts/x.py:12 gibt None."]:
        assert es.einwand_belegt(
            {"raw_output": begruendet + "\nURTEIL: NO-GO"}) is True, begruendet


def test_classify_pruef_no_go_rohtext_mit_pruefblockade_feld_unbelegt():
    finding = _finding(verdict="NO-GO", raw_output="Text, der aussieht wie Einwand")
    finding["pruefblockade"] = ["PRUEFBLOCKADE: kein Lesezugriff"]
    assert es.classify(_state(), _report(2, [finding])) is S.PRUEF_NO_GO_UNBELEGT


def test_rohtext_saeuberung_hat_eine_stelle():
    assert es.nogo_begruendung_aus_rohtext(
        {"raw_output": "Grund A\n**VERDIKT: NO-GO**\n"}) == "Grund A"
    assert es.nogo_begruendung_aus_rohtext({"raw_output": 5}) == ""
    assert es.nogo_begruendung_aus_rohtext(None) == ""


@pytest.mark.parametrize("finding", [None, 42, "Text", [],
    {"einwaende": "kein Listenfeld", "blockers": [None, 42], "note": False}])
def test_nogo_belegt_ungueltige_felder(finding):
    assert es._nogo_belegt(finding) is False


def test_classify_pruef_no_go_gemischte_findings():
    unbelegt = _finding(verdict="NO-GO")
    assert es.classify(_state(), _report(2, [_finding(), unbelegt])) is S.PRUEF_NO_GO_UNBELEGT
    belegt = _finding(verdict="NO-GO")
    belegt["einwaende"] = ["scripts/x.py:12 — gibt None statt Liste"]
    blockade = _finding(verdict="NO-GO", blockers=["Prüfblockade"])
    for findings in ([belegt, blockade], [blockade, belegt]):
        assert es.classify(_state(), _report(2, findings)) is S.PRUEF_NO_GO
    # Ein GO-Beleg begruendet nicht das unbelegte Veto des anderen Pruefers.
    assert es.classify(_state(), _report(2, [
        _finding(blockers=["anderer Text"]), unbelegt,
    ])) is S.PRUEF_NO_GO_UNBELEGT


@pytest.mark.parametrize("stufe", [1, 2])
def test_unbelegtes_no_go_tauscht_pruefer(stufe):
    reaktion = es.REAKTIONEN[S.PRUEF_NO_GO_UNBELEGT][stufe - 1]
    assert reaktion == es.Reaktion("pruefen", "modell", "pruefer", "infra", False, "")
    entscheid = _ent(_state(stufe=stufe - 1),
                    _report(2, [_finding(verdict="NO-GO")]))
    assert entscheid.ziel == "pruefen"
    assert entscheid.slot == "pruefer"


def test_classify_pruef_unparsbar():
    assert es.classify(_state(), _report(4), "pruefung") is S.PRUEF_UNPARSBAR


def test_classify_infra_timeout():
    rep = _report(1, [_finding(adapter_exit=4, verdict=None)])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_TIMEOUT


def test_classify_infra_fehlt():
    rep = _report(1, [_finding(adapter_exit=5, verdict=None)])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_FEHLT


def test_classify_infra_sonst():
    # S2.3: was in KEINE benannte Lage faellt, bleibt exakt hier — Adapter-Panne
    # ohne Fehlertext, ohne Modell-rc.
    rep = _report(1, [_finding(adapter_exit=1, verdict=None)])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_SONST


# --------------------------------------------------------------------------- #
# W2/S2.1+S2.2 (2026-08-06) — der Sammeltopf wird nach dem Grund aufgeteilt.
# Die REAKTION bleibt bei allen vier identisch (Hans-Entscheid, Bauplan Frage 1);
# geprueft wird sie in ERWARTETE_REAKTIONEN weiter unten.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("text", [
    "usage limit reached", "level=ERROR error.error=usage limit reached",
    "Internal Server Error", "connection reset by peer",
])
def test_leerlauf_vor_limit_muster(text):
    f = dict(_finding(adapter_exit=1, verdict=None, stderr_tail=text), run_status="empty")
    assert es.classify(_state(), _report(1, [f]), "pruefung") is S.PRUEF_LEERLAUF


def test_kontingent_befund_bleibt_limit():
    leer = dict(_finding(adapter_exit=1, verdict=None, stderr_tail="usage limit reached"),
                run_status="empty")
    konto = dict(_finding(adapter_exit=1, returncode=1, verdict=None),
                 run_status="abgebrochen", abbruch_grund="kontingent_erschoepft")
    for befunde in ([leer, konto], [konto, leer]):
        assert es.classify(_state(), _report(1, befunde), "pruefung") is S.PRUEF_INFRA_LIMIT


def test_run_error_limit_bleibt_limit():
    f = dict(_finding(adapter_exit=1, returncode=1, verdict=None,
                      stderr_tail="usage limit reached"), run_status="run_error")
    assert es.classify(_state(), _report(1, [f]), "pruefung") is S.PRUEF_INFRA_LIMIT
    # Derselbe leere run_error ohne Limit-Spur muss in der Bilanz sichtbar bleiben.
    f["stderr_tail"] = ""
    assert es.pruef_urteile(_report(1, [f]), [])["anzeigen"] is True


def test_classify_limit_aus_stderr():
    for text in ("Weekly/Monthly usage limit reached", "HTTP 429 too many requests",
                 "insufficient quota", "billing cycle exhausted"):
        rep = _report(1, [_finding(adapter_exit=0, returncode=1, verdict=None,
                                   stderr_tail=text)])
        assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_LIMIT, text


def test_classify_server_aus_stderr():
    # Der real gemessene Kimi-Fall (MEMO_Adapter-Fehlergrund-Eskalation §1).
    rep = _report(1, [_finding(
        adapter_exit=0, returncode=1, verdict=None,
        stderr_tail='Error: {"name":"UnknownError","ref":"err_0a8ce813"}')])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_SERVER


def test_classify_leerlauf_ist_eigene_lage():
    """S2.2 — bezahlt, Rueckgabewert != 0, keine Ausgabe, keine Spur."""
    rep = _report(1, [_finding(adapter_exit=0, returncode=1, verdict=None,
                               stderr_tail="", raw_output="")])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_LEERLAUF


def test_classify_leerlauf_nur_wenn_alle_drei_bedingungen():
    """Eine Ausgabe ODER ein Fehlertext macht es zu etwas anderem."""
    mit_text = _report(1, [_finding(adapter_exit=0, returncode=1, verdict=None,
                                    raw_output="drei Ankuendigungssaetze")])
    assert es.classify(_state(), mit_text, "pruefung") is S.PRUEF_INFRA_SONST
    mit_stderr = _report(1, [_finding(adapter_exit=0, returncode=1, verdict=None,
                                      stderr_tail="irgendein Hinweis")])
    assert es.classify(_state(), mit_stderr, "pruefung") is S.PRUEF_INFRA_TRANSIENT


def test_classify_transient_ist_der_rest_mit_text():
    rep = _report(1, [_finding(adapter_exit=1, verdict=None,
                               stderr_tail="connection reset by peer")])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_TRANSIENT


@pytest.mark.parametrize('returncode,stderr_tail,raw_output', [
    (0, '', ''),
    (1, '', ''),
    (0, '', 'Partial answer'),
    (0, 'provider retry diagnostic', ''),
])
@pytest.mark.parametrize('infra_budget', ['frisch', 'angebrochen', 'erschoepft'])
@pytest.mark.parametrize('modell_budget_erschoepft', [False, True])
def test_wfix12_pi_antwort_zu_lang_fuehrt_zu_pruefer_wechsel(
        monkeypatch, returncode, stderr_tail, raw_output, infra_budget,
        modell_budget_erschoepft):
    # Nearest: classify_transient_ist_der_rest_mit_text never drives replacement.
    # Adapter cmd_run prints its own diagnostic to process stderr, but envelope
    # stderr_tail contains only CHILD stderr and may be empty (cli_adapter.py).
    # abbruch_beleg contains the oversized JSONL prefix, not that diagnostic.
    monkeypatch.setattr(gc, 'kandidaten_pruefer', lambda *a, **kw: [
        {'cli': 'opencode', 'model': 'openai/gpt-6.1-sol', 'familie': 'openai'},
    ])
    failed = _finding(adapter_exit=1, returncode=returncode, verdict=None, cli='pi',
                      model='anthropic/claude-sonnet-5-6',
                      stderr_tail=stderr_tail, raw_output=raw_output)
    failed.update(abbruch_grund='pi_antwort_zu_lang', run_status='run_error',
                  abbruch_beleg='unauswertbare Zeile: art=pi_antwort_zu_lang '
                                'type=message_end subtype=- bytes=1049600 '
                                'anfang={"type":"message_end","message":{')
    # The child can exit normally; adapter_exit still makes this a failed slot.
    rep = _report(1, [failed, _finding(
        cli='opencode', model='zai-coding-plan/glm-5.2')])
    # Nearest budget tests cover generic infra exhaustion / content NO-GO,
    # not a model's oversized answer with an already consumed infra budget.
    infra_max = es.DEFAULT_POLICY['max_infra_versuche']
    infra = {'frisch': 0, 'angebrochen': infra_max - 1,
             'erschoepft': infra_max}[infra_budget]
    state = _state(versuche_infra=infra, modell_wechsel=(
        es.DEFAULT_POLICY['max_modell_wechsel'] if modell_budget_erschoepft else 0))
    decision = _ent(state, rep)  # Drives classify() and the real decision path.
    if modell_budget_erschoepft:
        assert decision.ziel == 'ende' and decision.abbruch, decision
        assert 'max_modell_wechsel' in decision.grund
    else:
        assert decision.ziel == 'pruefen' and not decision.abbruch, decision
        assert decision.achse == 'modell' and decision.slot == 'pruefer', decision
        assert decision.zaehler != 'infra'  # The graph must not charge infra.


def test_classify_muster_schlaegt_leerlauf():
    """Reihenfolge-Zusicherung: erkannter Grund vor der spurlosen Lage."""
    rep = _report(1, [
        _finding(adapter_exit=0, returncode=1, verdict=None),
        _finding(adapter_exit=0, returncode=1, verdict=None,
                 stderr_tail="usage limit reached"),
    ])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_LIMIT


def test_leerlauf_verdeckt_keinen_vorhandenen_fehlertext():
    """Audit-Befund 2 (2026-08-06): zwei Pruefer, einer spurlos, einer mit Text.
    Der BERICHT traegt dann eine Spur — 'spurlos' waere das falsche Etikett."""
    rep = _report(1, [
        _finding(adapter_exit=0, returncode=1, verdict=None),
        _finding(adapter_exit=0, returncode=1, verdict=None,
                 stderr_tail="connection reset by peer"),
    ])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_TRANSIENT


def test_grund_gehoert_nur_dem_gescheiterten_lauf():
    """Audit-Befund 2: eine harmlose Warnung im Fehler-Kanal eines SAUBEREN
    Pruefers darf den ganzen Bericht nicht als 'Kontingent leer' etikettieren."""
    rep = _report(1, [
        _finding(adapter_exit=0, returncode=0, verdict="GO",
                 stderr_tail="Hinweis: usage limit docs gelesen"),
        _finding(adapter_exit=0, returncode=1, verdict=None),
    ])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_LEERLAUF


def test_classify_stuerzt_nicht_an_kaputten_feldern():
    """Fail-closed statt Absturz: Nicht-Text in den Diagnose-Feldern."""
    rep = _report(1, [_finding(adapter_exit=1, verdict=None,
                               stderr_tail=123, raw_output=456)])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_SONST


def test_timeout_bleibt_am_adapter_exit_nicht_am_text():
    """Der Timeout behaelt seinen eigenen Weg (Denkstufe runter statt gleich)."""
    rep = _report(1, [_finding(adapter_exit=4, verdict=None,
                               stderr_tail="usage limit reached")])
    assert es.classify(_state(), rep, "pruefung") is S.PRUEF_INFRA_TIMEOUT


def test_classify_secret_schlaegt_alles():
    # Secret gewinnt auch gegen einen roten Bau und einen roten Test.
    st = _state(build_returncode=1, test_returncode=1)
    rep = _report(3, [_finding(adapter_exit=3, verdict=None)])
    assert es.classify(st, rep, "pruefung") is S.PRUEF_SECRET
    assert es.classify(st, rep, "test") is S.PRUEF_SECRET


def test_classify_test_rot():
    st = _state(test_returncode=1)
    assert es.classify(st, None, "test") is S.TEST_ROT


def test_classify_test_stale():
    st = _state(test_returncode=0, test_gate_ok=False)
    assert es.classify(st, None, "test") is S.TEST_STALE


def test_classify_bau_fehler():
    st = _state(build_returncode=2)
    assert es.classify(st, None, "test") is S.BAU_FEHLER


def test_classify_unbekannt_bei_unlesbarem_json():
    rep = {"parse_fehler": "kaputt", "exit_code": 1}
    assert es.classify(_state(), rep, "pruefung") is S.UNBEKANNT
    # Unbekannter Exit-Code ebenfalls fail-closed.
    assert es.classify(_state(), _report(99), "pruefung") is S.UNBEKANNT


def test_classify_quelle_wird_validiert():
    with pytest.raises(ValueError):
        es.classify(_state(), None, "irgendwas")


def test_alle_situationen_haben_eine_reaktion():
    """Fertig-Kriterium 3: fuer JEDE Art liegt eine Reaktion vor.

    11 -> 15 mit W2/S2.1+S2.2 (2026-08-06): vier neue Lagen im vormaligen
    Sammeltopf. 16 -> 17 mit W-KONT-GRAPH-B1-SECRET-1 (2026-10-05): der
    Bau-Geheimnis-Riegel (Exit 4) als eigene terminale Lage. Die Zahl steht hier
    absichtlich fest — eine neue Art ohne Reaktion soll den Test reissen, nicht
    durchrutschen. 20 -> 21 mit #1528: `BAU_MELDUNG`.
    21 -> 22 mit #3236 E22: `TEST_INFRA` (Befund 140).
    22 -> 23 mit #3388: nicht pruefbares Rot-Tor (`PRUEF_INFRA_ROT_TOR`) ist terminale Infrastruktur.
    """
    assert set(es.REAKTIONEN) == set(S)
    # #4822: 24 = zusaetzlich Modell-Antwort zu lang, ohne Infra-Anrechnung.
    # #4779: Schema erweitert, nicht abgeschwaecht: NACHBAU_LEER kommt hinzu (24 -> 25).
    # #6048: neue Art explizit mitzaehlen (25 -> 26), keine alte Art entfernt.
    assert len(es.REAKTIONEN) == 26


# =========================================================================== #
# 2 — Beide Wiederhol-Ziele belegt erreichbar
# =========================================================================== #
#: Fertig-Kriterium 3 woertlich: fuer JEDE der siebzehn Arten die vorgesehene
#: Reaktion je Stufe (ziel, achse, slot, zaehler, terminal).
ERWARTETE_REAKTIONEN = {
    S.GRUEN: [("ende", "keine", "", "", False)],
    S.PRUEF_NO_GO: [("bauen", "keine", "", "inhalt", False),
                    ("bauen", "modell", "bauer", "inhalt", False)],
    S.PRUEF_NO_GO_UNBELEGT: [("pruefen", "modell", "pruefer", "infra", False),
                            ("pruefen", "modell", "pruefer", "infra", False)],
    S.PRUEF_UNPARSBAR: [("pruefen", "effort", "pruefer", "inhalt", False),
                        ("pruefen", "modell", "pruefer", "inhalt", False)],
    S.PRUEF_ANTWORT_ZU_LANG: [("pruefen", "modell", "pruefer", "", False)],
    S.PRUEF_INFRA_TIMEOUT: [("pruefen", "effort", "pruefer", "infra", False),
                            ("pruefen", "modell", "pruefer", "infra", False)],
    S.PRUEF_INFRA_FEHLT: [("ende", "keine", "", "infra", True)],
    S.PRUEF_INFRA_ROT_TOR: [("ende", "keine", "", "infra", True)],
    S.PRUEF_INFRA_SONST: [("pruefen", "keine", "", "infra", False),
                          ("pruefen", "modell", "pruefer", "infra", False)],
    # W2 (2026-08-06): DREI der vier neuen Lagen tragen WORTGLEICH die Reaktion
    # von PRUEF_INFRA_SONST — W2 sortiert, es aendert kein Verhalten.
    #
    # Nach der inneren Ersatz-Kette kein weiterer Graph-Tausch.
    S.PRUEF_INFRA_LIMIT: [("ende", "keine", "", "", True)],
    S.PRUEF_INFRA_SERVER: [("pruefen", "keine", "", "infra", False),
                           ("pruefen", "modell", "pruefer", "infra", False)],
    S.PRUEF_LEERLAUF: [("pruefen", "keine", "", "infra", False),
                       ("pruefen", "modell", "pruefer", "infra", False)],
    S.PRUEF_INFRA_TRANSIENT: [("pruefen", "keine", "", "infra", False),
                              ("pruefen", "modell", "pruefer", "infra", False)],
    S.PRUEF_SECRET: [("ende", "keine", "", "", True)],
    S.TEST_INFRA: [("testen", "keine", "", "infra", False)],
    S.TEST_ROT: [("bauen", "keine", "", "inhalt", False),
                 ("bauen", "modell", "bauer", "inhalt", False)],
    S.TEST_STALE: [("testen", "keine", "", "stale", False),
                   ("testen", "keine", "", "stale", False)],
    S.BAU_FEHLER: [("bauen", "effort", "bauer", "inhalt", False),
                   ("bauen", "modell", "bauer", "inhalt", False)],
    S.BAU_ENVELOPE: [("bauen", "modell", "bauer", "infra", False),
                     ("bauen", "modell", "bauer", "infra", False)],
    S.BAU_KONTINGENT: [("bauen", "modell", "bauer", "kontingent", False)],
    S.BAU_SECRET: [("ende", "keine", "", "", True)],
    S.BAU_MELDUNG: [("ende", "keine", "", "", True)],
    S.BAU_WERKZEUG_AUSFALL: [("bauen", "keine", "", "infra", False)],
    # #4779: neue Art explizit pruefen; bestehende Reaktionen unveraendert.
    S.NACHBAU_LEER: [("ende", "keine", "", "", False)],
    S.BAU_KEIN_MODELL: [("ende", "keine", "", "", True)],
    S.UNBEKANNT: [("ende", "keine", "", "", True)],
}


@pytest.mark.parametrize("sit", list(S))
def test_reaktion_je_situationsart_ist_die_vorgesehene(sit):
    ist = [(r.ziel, r.achse, r.slot, r.zaehler, r.terminal)
           for r in es.REAKTIONEN[sit]]
    assert ist == ERWARTETE_REAKTIONEN[sit]


def test_beide_achsen_sind_in_der_tabelle_vertreten():
    achsen = {r.achse for reihe in es.REAKTIONEN.values() for r in reihe}
    assert {"effort", "modell", "keine"} <= achsen
    ziele = {r.ziel for reihe in es.REAKTIONEN.values() for r in reihe}
    assert {"bauen", "testen", "pruefen", "ende"} <= ziele


def test_unparsbar_geht_zur_pruefung_no_go_zum_bauen():
    e_unp = _ent(_state(), _report_paar(4))
    assert e_unp.ziel == "pruefen" and e_unp.achse == "effort"
    # #5536: wirklich HOCH ab Modell-Regel: Sol low -> high, GLM high -> max.
    assert dict(e_unp.effort_override) == {0: "high", 1: "max"}

    e_nogo = _ent(_state(), _report(2, [_finding(verdict="NO-GO", blockers=["- x"])]))
    assert e_nogo.ziel == "bauen"


def test_test_stale_wiederholt_nur_den_testlauf():
    st = _state(test_gate_ok=False)
    e = _ent(st, None, quelle="test")
    assert e.situation is S.TEST_STALE
    assert e.ziel == "testen"
    assert e.zaehler == "stale"
    # verbraucht KEIN Eskalations-Kontingent
    assert e.neue_stufe == 0


# =========================================================================== #
# 3 — Timeout senkt die Denkstufe und zaehlt auf infra
# =========================================================================== #
def test_timeout_senkt_denkstufe_und_zaehlt_infra():
    rep = _report_paar(1, _finding(adapter_exit=4, verdict=None))
    e = _ent(_state(), rep)
    assert e.situation is S.PRUEF_INFRA_TIMEOUT
    assert e.achse == "effort" and e.slot == "pruefer"
    assert e.zaehler == "infra"
    assert e.abbruch is False           # ein Infra-Fehler allein reisst nichts
    # #5536: ABWAERTS ab Modell-Regel: Sol low -> minimal, GLM high -> low.
    assert dict(e.effort_override) == {0: "minimal", 1: "low"}


def test_infra_verbraucht_nicht_den_inhalt_topf():
    rep = _report(1, [_finding(adapter_exit=1, verdict=None)])
    st = _state(versuche_inhalt=5)      # inhalt fast voll
    e = _ent(st, rep)
    assert e.abbruch is False
    assert e.zaehler == "infra"


# =========================================================================== #
# 4 — Fehler-Fingerabdruck
# =========================================================================== #
def _no_go_report():
    return _report(2, [_finding(verdict="NO-GO", blockers=["1. Zeile A", "- Zeile B"])])


def test_gleicher_fingerprint_hebt_die_stufe():
    rep = _no_go_report()
    e1 = _ent(_state(), rep)
    assert e1.neue_stufe == 1
    st2 = _state(stufe=1, fingerprint_historie=[e1.fingerprint], versuche_inhalt=1)
    e2 = _ent(st2, rep)
    assert e2.fingerprint == e1.fingerprint
    assert e2.neue_stufe == 2
    assert e2.achse == "modell"          # Stufe 2 zieht die andere Reaktion


def test_neuer_fingerprint_laesst_die_stufe_stehen():
    rep_a = _no_go_report()
    rep_b = _report(2, [_finding(verdict="NO-GO", blockers=["1. ganz andere Zeile"])])
    e1 = _ent(_state(), rep_a)
    st2 = _state(stufe=1, fingerprint_historie=[e1.fingerprint], versuche_inhalt=1)
    e2 = _ent(st2, rep_b)
    assert e2.fingerprint != e1.fingerprint
    assert e2.neue_stufe == 1


def test_fingerprint_normiert_aufzaehlungszeichen_und_whitespace():
    a = es.fingerprint(S.PRUEF_NO_GO, _state(),
                       _report(2, [_finding(verdict="NO-GO", blockers=["1. Fehler  X"])]))
    b = es.fingerprint(S.PRUEF_NO_GO, _state(),
                       _report(2, [_finding(verdict="NO-GO", blockers=["- fehler x"])]))
    assert a == b


def test_fingerprint_test_rot_nimmt_pytest_ausgabe_mit():
    st1 = _state(test_returncode=1, test_output_tail=["FAILED test_a"])
    st2 = _state(test_returncode=1, test_output_tail=["FAILED test_b"])
    assert es.fingerprint(S.TEST_ROT, st1, None) != es.fingerprint(S.TEST_ROT, st2, None)


# =========================================================================== #
# 5 — Rueckstufung nach Erfolg
# =========================================================================== #
def test_gruen_setzt_alles_zurueck():
    st = _state(stufe=2, fingerprint_historie=["aaa", "bbb"],
                pruefer_override=[(0, "claude", "sonnet")],
                effort_override=[(0, "max")])
    e = _ent(st, _report(0))
    assert e.situation is S.GRUEN
    assert e.neue_stufe == 0
    assert e.ruecksetzen is True
    assert e.pruefer_override == [] and e.effort_override == []
    assert e.bau_ausschluss_art is None
    assert e.abbruch is False


# =========================================================================== #
# 6 — Namens-Resolver
# =========================================================================== #
def test_fantasiename_wird_kein_kandidat():
    """Ein Name, den die Zugangsliste nicht kennt, wird nicht dadurch zum Ziel,
    dass es irgendwo einen Eintrag dafuer gibt. (Seit W6 ist die Zugangsliste die
    Quelle der Adressen — vorher war es eine feste Handliste.)"""
    namen = [k["model"] for k in es.kandidaten("pruefer", ())]
    assert "phantasie-modell-9000" not in namen, namen


# =========================================================================== #
# 7 — Kategorie ordnet, nichts wird wegen einer Messung ausgeschlossen
# =========================================================================== #
def test_hoechste_kategorie_steht_vorn_ungelistete_bleiben(monkeypatch):
    """Seit W6/S6.3 sortiert die Wertung statt auszuschliessen — und seit
    SYS-MODELLKARTE-01 ordnet die KATEGORIE, nicht die Mess-Note. Der frueher
    'einzige gemessene' Kandidat steht nur noch vorn, wenn seine Kategorie ihn
    vornstellt; die lebende Zusage bleibt: ALLE DREI bleiben, keiner verschwindet
    (kein Ausschluss — auch die beiden ungelisteten Rang -1 sind namentlich noch
    da).

    Frueher hing dieser Test zufaellig an der handgepflegten Referenz-Ordnung der
    realen Modellnamen (`es.kandidaten` gibt `scores=` seit W3 gar nicht an
    `sortiere` weiter — naked call). Jetzt deterministisch: Kategorie gepatcht,
    Kandidaten kontrolliert.
    """
    import pruefer_rotation as pr
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"},
             {"cli": "claude", "model": "sonnet"}]
    # Nur sol traegt eine Kategorie (frontier); glm + sonnet fehlen absichtlich
    # -> Default-Rang -1 (ungelistet), stehen dahinter, sind aber NICHT weg.
    kat = {("opencode", "openai/gpt-5.6-sol"): {"rang": 2, "einsatz": None,
                                                "abgestellt": False}}
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: kat)
    kand = es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))
    assert kand[0]["model"] == "openai/gpt-5.6-sol", [k["model"] for k in kand]
    # Keiner verschwindet: alle drei sind namentlich noch da (nicht bloss len>1,
    # das bliebe bei 3->2 gruen).
    assert len(kand) == 3, [k["model"] for k in kand]
    assert {k["model"] for k in kand} == {
        "openai/gpt-5.6-sol", "zai-coding-plan/glm-5.2", "sonnet"}, [k["model"] for k in kand]
    # Die Mess-Beleg-Felder gibt es seit W-LANGFUSE-WERTUNG-ABBAU-1 E1 nicht mehr.
    for feld in ("rang_stufe", "rang_wert", "meta_key", "tier", "warnung", "wert"):
        assert feld not in kand[0], (feld, kand[0])


def test_kategorie_ordnet_gegen_namens_ordnung_und_schliesst_niemanden_aus():
    """W6/S6.3 + SYS-MODELLKARTE-01, Hans-Leitsatz 2026-08-06 („Alle Modelle
    werden einbezogen"). Die Kategorie ordnet; eine Wertung gibt es nicht mehr
    (W-LANGFUSE-WERTUNG-ABBAU-1 E1, vorher: `test_gift_wertung_ordnet_nicht_aber_
    belegt_ihren_zustand` mit Gift-Note und Beleg-Feldern).

    Auf der `pr.sortiere`-EBENE, KOLLISIONS-FEST: der niedrige Kategorie-Zugang
    steht per NAME sogar VORN (`aa-schwach` < `zz-stark`), die erwartete Ordnung
    ist die Umkehrung. Niemand wird ausgeschlossen, und es entstehen keine
    Mess-Beleg-Felder.
    """
    import pruefer_rotation as pr
    schwach = ("opencode", "openai/aa-schwach")   # niedrige Kategorie, per NAME vorn
    stark = ("opencode", "openai/zz-stark")       # hohe Kategorie, per NAME hinten
    kat = {schwach: {"rang": 0, "einsatz": None, "abgestellt": False},
           stark: {"rang": 2, "einsatz": None, "abgestellt": False}}
    kandidaten = [{"cli": schwach[0], "model": schwach[1]},
                  {"cli": stark[0], "model": stark[1]}]
    out = pr.sortiere(kandidaten, kategorie=kat)
    assert [e["model"] for e in out] == ["openai/zz-stark", "openai/aa-schwach"], out
    assert len(out) == 2, "sortiere schliesst niemanden aus"
    for e in out:
        for feld in ("rang_stufe", "rang_wert", "meta_key"):
            assert feld not in e, (feld, e)


def test_rangfolge_ist_deterministisch(monkeypatch):
    """Zwei Laeufe liefern dieselbe Ordnung. Der Diskriminator ist die
    Hand-Kategorie (frontier>stark>leicht-schnell), Gleichstand bricht der Name â€”
    nicht mehr die gemessene Note oder das tier. Kategorie deterministisch
    gepatcht (unabhaengig von der echten Referenz-Datei).

    KOLLISIONS-FEST: die Rang-Vergabe ist so gewaehlt, dass die erwartete Ordnung
    die exakte UMKEHRUNG der Namens-Ordnung (`claude/sonnet` < `opencode/openai/*`
    < `opencode/zai-*`) ist. Faellt der Kategorie-Pfad aus, kippt die Reihenfolge
    und der Test bricht."""
    import pruefer_rotation as pr
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"},
             {"cli": "claude", "model": "sonnet"}]
    kat = {("opencode", "zai-coding-plan/glm-5.2"): {"rang": 2, "einsatz": None,
                                                      "abgestellt": False},
           ("opencode", "openai/gpt-5.6-sol"):    {"rang": 1, "einsatz": None,
                                                    "abgestellt": False},
           ("claude", "sonnet"):                  {"rang": 0, "einsatz": None,
                                                    "abgestellt": False}}
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: kat)
    lauf = lambda: [k["model"] for k in
                    es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))]
    erst = lauf()
    assert erst == ["zai-coding-plan/glm-5.2", "openai/gpt-5.6-sol", "sonnet"], erst
    assert erst == lauf(), "zwei Laeufe bleiben vergleichbar"


# =========================================================================== #
# 8 — Leere Kandidatenliste (+ ROUTER-NACHTRAG N4/N5)
# =========================================================================== #
# --------------------------------------------------------------------------- #
# W6/S6.3 (2026-08-09): Die drei Tests unten prüfen die REAKTION auf eine leere
# Kandidatenliste. Bis W6 wurde sie mit `scores={}` erzeugt — die Liste entstand
# damals AUS den Wertungsdaten, also hiess "keine Wertung" auch "keine
# Kandidaten". Seit W6 kommen die Adressen aus der Zugangsliste und die Wertung
# sortiert nur noch; eine fehlende oder vergiftete Wertung LEERT die Liste
# deshalb NICHT mehr — sie sortiert alles nach hinten.
#
# Das ist eine echte Verhaltens-Änderung und ausdrücklich gewollt (Hans-Leitsatz).
# Die leere Liste bleibt möglich (alle Familien ausgeschlossen, kein belegter
# Hersteller) — deshalb wird sie hier direkt an der Naht injiziert statt über
# eine leere Wertung simuliert.
# --------------------------------------------------------------------------- #
def _keine_kandidaten(monkeypatch):
    monkeypatch.setattr(es, "kandidaten", lambda *a, **k: [])
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda *a, **k: [])


def test_leere_kandidatenliste_endet_ehrlich_ohne_ersatz(monkeypatch):
    """Leerer Pool wird nicht mehr hier entschieden, sondern von build.py."""
    _keine_kandidaten(monkeypatch)
    rep = _no_go_report()
    st = _state(stufe=1, fingerprint_historie=[es.fingerprint(S.PRUEF_NO_GO,
                                                              _state(), rep)])
    e = _ent(st, rep)
    assert e.abbruch is False
    assert e.bau_ausschluss_art == "modell"
    assert not hasattr(e, "bau_modell") and not hasattr(e, "bau_cli")
    assert "build.py --modellwahl bauer" in e.grund


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 E3 — Zen-Notfall-Reserve im Bau-Pfad
# --------------------------------------------------------------------------- #
def test_e3_kandidaten_zieht_reserve_bei_antwortender_registry(monkeypatch):
    """E3: `zen_reserve=True` zieht die Reserve mit ein, WENN der Normal-Topf
    antwortet (nicht leer). Die Reserve durchlaeuft die Fremdheits-/Unbelegt-
    Pruefung (Familie ueber gegencheck.familie); ein account-aufloesbares
    Reserve-Modell (sonnet->anthropic) kommt regulaer durch."""
    normal = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"}]
    reserve = [{"cli": "claude", "model": "sonnet",
                "hersteller": "anthropic", "quelle": "reserve"}]
    # W-MODELLEINSATZ-BAUENTZUG-1: der Bauer-Weg filtert auf Bau-Freigabe — beide
    # Kunst-Zugaenge sind hier ausdruecklich freigegeben, die Aussage des Tests
    # (Reserve wird zugezogen) bleibt unveraendert.
    _bau_frei(monkeypatch, {("opencode", "openai/gpt-5.6-sol"): {"bau"},
                            ("claude", "sonnet"): {"bau-aufsicht"}})
    kand = es.kandidaten("bauer", (), kandidaten_fn=lambda: list(normal),
                         zen_reserve=True, reserve_fn=lambda: list(reserve),
                         melder=lambda _t: None)
    modelle = {k["model"] for k in kand}
    assert "openai/gpt-5.6-sol" in modelle
    assert "sonnet" in modelle, modelle  # Reserve zugezogen


def test_e3_kandidaten_kein_reserve_griff_bei_totem_read():
    """E3-Invariante: bei totem Registry-Read (Normal-Topf leer) wird die Reserve
    NICHT gegriffen — fail-closed bleibt fail-closed (kein Reserve aus toter
    Registry). reserve_fn wird nie aufgerufen."""
    reserve_aufrufe = []

    def reserve_fn():
        reserve_aufrufe.append(1)
        return [{"cli": "claude", "model": "sonnet",
                 "hersteller": "anthropic", "quelle": "reserve"}]

    kand = es.kandidaten("bauer", (), kandidaten_fn=lambda: [],
                         zen_reserve=True, reserve_fn=reserve_fn,
                         melder=lambda _t: None)
    assert kand == []
    assert reserve_aufrufe == [], "Reserve darf bei totem Read NIE gegriffen werden"


def test_e3_ent_bauer_slot_waehlt_auch_keine_reserve(monkeypatch):
    """Bauer-Wahl und Bau-Reserve liegen nicht mehr im Entscheidungs-Kern."""
    gesehen = []

    def fake_kandidaten(rolle, ausschluss=(), *, zen_reserve=False, **kw):
        gesehen.append(zen_reserve)
        if zen_reserve:
            return [{"cli": "claude", "model": "sonnet", "familie": "anthropic",
                     "konto": "claude:anthropic"}]
        return []  # Normal-Topf erschoepft

    monkeypatch.setattr(es, "kandidaten", fake_kandidaten)
    rep = _no_go_report()
    st = _state(stufe=1, fingerprint_historie=[es.fingerprint(S.PRUEF_NO_GO,
                                                              _state(), rep)])
    e = _ent(st, rep)
    assert e.abbruch is False, e.grund
    assert e.bau_ausschluss_art == "modell"
    assert not hasattr(e, "bau_modell")
    assert gesehen == [], "kein Kandidaten- oder Reserve-Zug im Bauer-Zweig"


def test_leere_pruefer_kandidaten_enden_im_abbruch_weg(monkeypatch):
    """Pruefer-Seite: leere Kandidatenliste -> Abbruch-Weg mit proposals-Eintrag.
    Der fruehere Rueckfall 'globale Vergiftung' auf die Denkstufen-Achse
    (`test_n4_globale_vergiftung_faellt_pruefer_seitig_auf_denkstufe_zurueck`)
    entfaellt mit der Wertung (W-LANGFUSE-WERTUNG-ABBAU-1 E1)."""
    _keine_kandidaten(monkeypatch)
    rep = _report_paar(1, _finding(adapter_exit=1, verdict=None))
    fp = es.fingerprint(S.PRUEF_INFRA_SONST, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    # Stufe 2 von PRUEF_INFRA_SONST = Modellwechsel auf den Pruefer.
    e = _ent(st, rep)
    assert e.abbruch is True, e.grund
    assert e.ziel == "ende" and e.achse == "keine" and e.slot == "pruefer"
    assert "Keine Modellwahl moeglich" in e.grund
    assert "GLOBALE VERGIFTUNG" not in e.grund


def test_w6_adressen_kommen_aus_der_zugangsliste():
    """S6.1/S6.2: die Kandidatenmenge kommt aus der Live-Registry.

    Belegter Anlass (W5): mit drei Handeintraegen gibt es je Familie genau EIN
    Modell — nimmt man das ausgefallene heraus, bleibt keines uebrig.
    """
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "opencode", "model": "openai/gpt-5.6-terra"},
             {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"},
             {"cli": "claude", "model": "sonnet"}]
    kand = es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))
    namen = [k["model"] for k in kand]
    assert "openai/gpt-5.6-terra" in namen, namen
    # Und der Fall aus W5 ist damit loesbar: nimmt man ein openai-Modell heraus,
    # bleibt ein zweites derselben Familie uebrig.
    openai = [k for k in kand if k["familie"] == "openai"]
    assert len(openai) >= 2, openai


def test_w6_registry_ausfall_liefert_leere_kandidaten_und_meldet_laut():
    gesagt = []
    aufrufe = []

    def _leer():
        aufrufe.append(1)
        return []

    kand = es.kandidaten("pruefer", (), kandidaten_fn=_leer, melder=gesagt.append)
    assert kand == []
    # W4'-Nachzug: genau EIN Retry — der Abruf laeuft zweimal, erst dann
    # fail-closed (Policy symmetrisch zum Pruefer-Pfad gegencheck.waehle_pairing).
    assert len(aufrufe) == 2, aufrufe
    assert any("fail-closed" in t and "ohne Kandidaten" in t for t in gesagt), gesagt
    assert any("nach Wiederholung" in t for t in gesagt), gesagt


def test_w4n_registry_aussetzer_heilt_im_retry():
    """Erster Abruf wirft, zweiter liefert Kandidaten: der eine Retry heilt
    den transienten Aussetzer — die Kandidaten kommen normal zurueck."""
    gesagt = []
    aufrufe = []
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "claude", "model": "sonnet"}]

    def _flaky():
        aufrufe.append(1)
        if len(aufrufe) == 1:
            raise RuntimeError("Registry kurz weg")
        return list(liste)

    kand = es.kandidaten("pruefer", (), kandidaten_fn=_flaky, melder=gesagt.append)
    assert len(aufrufe) == 2, aufrufe
    assert {k["model"] for k in kand} == {"openai/gpt-5.6-sol", "sonnet"}, kand
    assert any("Retry" in t for t in gesagt), gesagt
    assert not any("fail-closed" in t for t in gesagt), gesagt


def test_w4n_registry_doppelausfall_zaehlt_zwei_aufrufe_und_stoppt():
    """Erster UND zweiter Abruf scheitern (Ausnahme, dann leer): Ergebnis []
    + laute Meldung — und es gab genau ZWEI Abrufe, keinen dritten."""
    gesagt = []
    aufrufe = []

    def _kaputt():
        aufrufe.append(1)
        if len(aufrufe) == 1:
            raise RuntimeError("Registry weg")
        return []

    kand = es.kandidaten("pruefer", (), kandidaten_fn=_kaputt, melder=gesagt.append)
    assert kand == []
    assert len(aufrufe) == 2, aufrufe
    assert any("fail-closed" in t and "ohne Kandidaten" in t for t in gesagt), gesagt


def test_w6_unbekannter_hersteller_bleibt_der_eine_ausschluss():
    kand = es.kandidaten(
        "pruefer", (), kandidaten_fn=lambda: [{"cli": "opencode", "model": "opencode/big-pickle"},
                               {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"}])
    assert [k["model"] for k in kand] == ["zai-coding-plan/glm-5.2"]


def test_w6_tarnname_unter_fremdem_konto_bleibt_kandidat_mit_eigener_familie():
    """Audit-Blocker 2 (gpt-5.6-terra 2026-08-09, angenommen), Rest nach dem Abbau
    der Wertung (W-LANGFUSE-WERTUNG-ABBAU-1 E1).

    `zai-coding-plan/` ist ein BELEGTES Anbieter-Konto, der Eintrag wird also
    nicht ausgeschlossen — aber der Name dahinter gehoert zu OpenAI. Die Gefahr,
    dass er die OpenAI-WERTUNG erbt, gibt es nicht mehr (keine Wertung, kein
    `meta_key`; frueher `test_w6_fremde_wertung_wird_nicht_geerbt`). Es bleibt
    die Aussage, die ohne Wertung noch tragen kann: der Eintrag bleibt Kandidat
    und traegt die Familie seines Kontos (`zai`), nicht die des Namens.
    """
    kand = es.kandidaten(
        "pruefer", (),
        kandidaten_fn=lambda: [{"cli": "opencode", "model": "zai-coding-plan/gpt-5.6-sol"},
                               {"cli": "opencode", "model": "openai/gpt-5.6-sol"}])
    getarnt = [k for k in kand if k["model"] == "zai-coding-plan/gpt-5.6-sol"][0]
    assert getarnt["familie"] == "zai", getarnt
    assert len(kand) == 2, "die Tarnung wird nicht ausgeschlossen (belegtes Konto)"


def test_w6_unbelegter_hersteller_wird_laut_gemeldet():
    """Audit-Blocker 1: der Ausschluss war still — die Registry verlangt laut."""
    gesagt = []
    es.kandidaten("pruefer", (), melder=gesagt.append,
                  kandidaten_fn=lambda: [
                      {"cli": "opencode", "model": "opencode/big-pickle"},
                      {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"}])
    assert any("ohne belegten Hersteller" in t for t in gesagt), gesagt
    assert any("big-pickle" in t for t in gesagt), gesagt


def test_bauer_und_pruefer_teilen_die_kategorie_nur_einsatz_vorzug_trennt(monkeypatch):
    """Â§3a: die Kategorie ordnet BEIDE Rollen gleich (rollen-unabhaengig). Der
    EINZIGE Rollen-Unterschied ist der weiche Einsatz-Vorzug â€” er greift nur beim
    Pruefen (`rolle=='pruefer'`); beim Bauen bleibt der Einsatz voellig
    unbeachtet. Frueher hing die Rollen-Achse an der bau/review-Note; die ist aus
    dem Schluessel raus. Kategorie deterministisch gepatcht.

    DREI Zugaenge, ALLE mit derselben Kategorie (Rang 1), damit die Ordnung allein
    am Einsatz-Vorzug bzw. am Namen haengt. Die Namen sind DISKRIMINATIV gewaehlt:
      - Der Pruef-Einsatz-Zugang steht per NAME in der Mitte (`mm-pruef`). Pruefer
        zieht ihn GEGEN die Namens-Ordnung nach VORN â€” faellt der Vorzug aus,
        kippt die Pruefer-Reihenfolge.
      - Der Bau-Einsatz-Zugang steht per NAME HINTEN (`zz-bau`). Bauer laesst ihn
        dort; ein versehentlicher bau-seitiger Vorzug zoege ihn nach vorn und
        wuerde hier auffallen (der Bau-Zugang widerspricht so der Namens-Ordnung).
    """
    import pruefer_rotation as pr
    liste = [{"cli": "opencode", "model": "openai/aa-neutral"},
             {"cli": "opencode", "model": "openai/mm-pruef"},
             {"cli": "opencode", "model": "openai/zz-bau"}]
    kat = {("opencode", "openai/aa-neutral"): {"rang": 1, "einsatz": None,
                                               "abgestellt": False},
           ("opencode", "openai/mm-pruef"):   {"rang": 1, "einsatz": "pruefung",
                                               "abgestellt": False},
           ("opencode", "openai/zz-bau"):     {"rang": 1, "einsatz": "bau",
                                               "abgestellt": False}}
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: kat)
    # W-MODELLEINSATZ-BAUENTZUG-1: alle drei Kunst-Zugaenge tragen Bau-Freigabe —
    # geprueft wird weiter NUR die Ordnung (kein Einsatz-Vorzug beim Bauen).
    _bau_frei(monkeypatch, {(k["cli"], k["model"]): {"bau", "pruefung"} for k in liste})
    bauer = [k["model"] for k in es.kandidaten("bauer", (), kandidaten_fn=lambda: list(liste))]
    pruefer = [k["model"] for k in es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))]
    # Pruefer: der Pruef-Einsatz wird aus der Namens-MITTE nach VORN gezogen.
    assert pruefer == ["openai/mm-pruef", "openai/aa-neutral", "openai/zz-bau"], pruefer
    # Bauer: kein Einsatz-Vorzug -> reine Namens-Ordnung; der Bau-Zugang bleibt
    # trotz einsatz='bau' HINTEN.
    assert bauer == ["openai/aa-neutral", "openai/mm-pruef", "openai/zz-bau"], bauer


def test_fehlende_kategorie_leert_die_liste_nicht_und_schliesst_niemanden_aus(monkeypatch):
    """Faellt die KATEGORIE ganz aus (`_kategorie_quelle -> {}`, jeder Rang -1),
    bleibt die Liste voll: niemand fliegt raus, der einzige Ausschluss bleibt
    Hersteller/Familie. Fail-soft der Kategorie ist kein Ausschlussgrund.

    (Namens-Korrektur: der Test prueft den KATEGORIE-Ausfall, nicht eine
    vergiftete Wertung. Die Score-/Gift-Resilienz der ORDNUNG deckt jetzt
    `test_gift_wertung_ordnet_nicht_aber_belegt_ihren_zustand`.)

    Die alte Zusicherung `all(rang_stufe >= 1)` gehoerte zur toten Mess-Achse; die
    heute gueltige Zusage ist: Liste nicht leer, niemand ausgeschlossen."""
    import pruefer_rotation as pr
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"}]
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: {})
    kand = es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))
    assert kand, "leer waere der alte Zustand — und der Freibrief-Vorwurf"
    assert len(kand) == 2, "kein Ausschluss durch (fehlende) Wertung"


# =========================================================================== #
# 9 — Freigabe und zwei verschiedene Familien (Native-Familie ist erlaubt)
# =========================================================================== #
@pytest.mark.parametrize("native_key", sorted(gc.NATIVE_FAMILIE))
def test_kandidaten_mit_prueffreigabe_und_verschiedenen_familien(native_key, tmp_path):
    # Bewusst explizit statt aus dem Schluessel geraten: hier werden echte
    # Native-Aliase fuer _normalize_native() geprueft. Neue Native-Eintraege
    # sollen mit klarer Meldung brechen, nicht als KeyError. `opencode:kimi` ist
    # seit KADER H2 (Hans 2026-10-01) entfernt und taucht hier nicht mehr auf.
    native_by_key = {
        "claude": "claude",
        "codex": "codex",
        "opencode:glm": "opencode:glm-5.2",
        "opencode:gpt": "opencode:gpt-5.6-sol",
        "opencode:deepseek": "opencode:deepseek-flash",
        "agy:gemini": "agy:gemini-3.6-flash-low",
    }
    fehlende = sorted(set(gc.NATIVE_FAMILIE) - set(native_by_key))
    assert not fehlende, "Schluessel %s fehlt in der Native-Zuordnung" % fehlende
    native = native_by_key[native_key]
    kandidaten, karte = _freigegebene_testkandidaten()
    slots, quelle, _reserve = gc.waehle_pairing(
        native_key, kandidaten_fn=lambda: list(kandidaten), karte_fn=lambda: karte,
        reserve_fn=lambda: pytest.fail("Reserve im Normalfall aufgerufen"),
        rotation_pfad=str(tmp_path / (native_key.replace(":", "_") + ".json")))
    assert quelle == "registry-rotation"
    ok, grund = gc.assert_pairing_fremd(native_key, slots)
    assert ok, grund
    assert len({gc.familie(model) for _cli, model in slots}) == 2
    assert native  # der Native-String ist auf einen Schluessel abbildbar
    assert gc._normalize_native(native) == native_key


def test_modellwechsel_waehlt_nie_das_ausgefallene_modell_erneut():
    """W5/S5.6b, Audit-Blocker 2 (gpt-5.6-terra 2026-08-09, angenommen).

    Frueher hiess dieser Test *"der Modell-Wechsel ist kein toter Code"* und
    liess sich damit zufriedengeben, DASS ein Modell gesetzt wurde. Die Pruefung
    deckte auf, dass genau dieses Modell das gerade ausgefallene sein konnte —
    ein Wechsel auf sich selbst.

    Zugesichert wird deshalb das Ehrliche: entweder ein ECHTER Ersatz (ein
    anderes Modell als das ausgefallene) oder ein benannter Abbruch — niemals
    eine Wiederholung im Gewand eines Wechsels.
    """
    rep = _report(1, [_finding(adapter_exit=1, verdict=None)])
    fp = es.fingerprint(S.PRUEF_INFRA_SONST, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    e = _ent(st, rep)   # echte Wertung
    slots = es._pairing_slots(st, pruef_report=rep)
    if e.achse == "modell":
        assert e.slot == "pruefer" and len(e.pruefer_override) == 1
        slot, cli, model = e.pruefer_override[0]
        assert slot in (0, 1)
        assert (cli, model) != tuple(slots[slot]), \
            "der Ersatz darf nicht das ausgefallene Modell sein"
    else:
        assert e.abbruch is True and e.achse == "keine", e
        assert "waere eine Wiederholung" in e.grund, e.grund
        assert "nach dem Familien-Ausschluss" in e.grund, \
            "der Grund muss die Ursache benennen"


def test_eskalations_ersatzwahl_schliesst_nur_die_gegenslot_familie_aus(monkeypatch):
    # Neue Regel (SYS-MODELLEINSATZ-01): die Ersatzwahl sperrt nur die Familie
    # des noch laufenden Gegen-Slots. Die Router-/Native-Familie ist kein
    # Ausschluss mehr und bleibt als Ersatz waehlbar.
    gesehen = []

    def fake_kandidaten(native, **kw):
        gesehen.append(native)
        return [{"cli": "opencode", "model": "openai/gpt-6.1-sol",
                 "familie": "openai"},
                {"cli": "opencode", "model": "opencode-go/deepseek-v4.1-flash",
                  "familie": "deepseek"}]

    monkeypatch.setattr(gc, "kandidaten_pruefer", fake_kandidaten)
    rep = _report(1, [
        _finding(adapter_exit=1, verdict=None, cli="claude", model="claude-sonnet-5-6"),
        _finding(cli="opencode", model="openai/gpt-6.1-sol"),
    ])
    fp = es.fingerprint(S.PRUEF_INFRA_SONST, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    e = _ent(st, rep)
    assert gesehen == ["claude"]
    assert e.pruefer_override == [(0, "opencode", "opencode-go/deepseek-v4.1-flash")]


# =========================================================================== #
# 10 — Effort-Leiter je CLI
# =========================================================================== #
def test_effort_leiter_lehnt_fremden_wert_ab():
    assert es.pruefe_effort("opencode", "minimal") == "minimal"
    assert es.pruefe_effort("claude", "xhigh") == "xhigh"
    with pytest.raises(ValueError):
        es.pruefe_effort("claude", "minimal")     # OpenCode-Wert am Claude-Slot
    with pytest.raises(ValueError):
        es.pruefe_effort("opencode", "phantasie")  # unbekannt -> Ablehnung
    assert es.pruefe_effort("agy", "high") == "high"
    with pytest.raises(ValueError):
        es.pruefe_effort("agy", "max")             # W-AGY-3: agy kennt eigene Leiter
    with pytest.raises(ValueError):
        es.pruefe_effort("phantasie-cli", "high")  # unbekannte CLI bleibt abgelehnt


def test_effort_wert_je_cli_und_richtung():
    # #5536: ohne medium ist die Regel-Startstufe high, nicht low.
    assert es.effort_wert("opencode", 1, "hoch") == "max"
    assert es.effort_wert("opencode", 1, "runter") == "low"
    assert es.effort_wert("claude", 1, "hoch") == "xhigh"
    # An den Enden wird geklemmt (sichtbar, kein stiller Sprung ins Nichts).
    assert es.effort_wert("opencode", 9, "hoch") == "max"
    assert es.effort_wert("opencode", 9, "runter") == "minimal"


def test_effort_pro_slot_nutzt_die_leiter_der_jeweiligen_cli():
    # Native opencode:glm -> Slot 0 = claude/sonnet, Slot 1 = opencode/gpt.
    st = _state(native="opencode:glm-5.2")
    rep = _report(4, [
        _finding(verdict=None, cli="claude", model="sonnet"),
        _finding(verdict=None, cli="opencode", model="openai/gpt-5.6-sol"),
    ])
    e = _ent(st, rep)
    werte = dict(e.effort_override)
    assert werte[0] in es.EFFORT_LEITER["claude"]
    assert werte[1] in es.EFFORT_LEITER["opencode"]
    assert werte[0] not in ("minimal", "low")   # kein OpenCode-Wort am Claude-Slot


def test_pairing_slots_nimmt_report_als_basis_und_override_gewinnt():
    rep = _report(1, [
        _finding(cli="agy", model="agy/gemini-3.6-flash-low"),
        _finding(cli="opencode", model="zai-coding-plan/glm-5.3"),
    ])
    st = _state(pruefen_report=rep,
                pruefer_override=[(1, "claude", "sonnet")])
    assert es._pairing_slots(st) == [
        ("agy", "agy/gemini-3.6-flash-low"),
        ("claude", "sonnet"),
    ]


def test_effort_pinnt_beide_report_slots_fuer_den_naechsten_lauf():
    rep = _report_paar(4)
    e = _ent(_state(), rep)
    assert e.pruefer_override == [
        (0, "opencode", "openai/gpt-5.6-sol"),
        (1, "opencode", "zai-coding-plan/glm-5.2"),
    ]
    # #5536: Sol startet low, GLM ohne medium high; jeweils eine Sprosse hoch.
    assert dict(e.effort_override) == {0: "high", 1: "max"}


def test_effort_ohne_zwei_report_slots_faellt_laut_statt_noop():
    with pytest.raises(ValueError, match="kein stilles Effort-No-Op"):
        es._effort_fuer_alle_slots(_state(), 1, "hoch", es.DEFAULT_POLICY,
                                   _report(4, []))


# =========================================================================== #
# 11 — Reissleine
# =========================================================================== #
def test_reissleine_policy_aktiv_false():
    policy = dict(es.DEFAULT_POLICY)
    policy["aktiv"] = False
    e = es.entscheide(_state(), _no_go_report(), "pruefung", policy)
    assert e.ziel == "ende" and e.achse == "keine"
    assert e.abbruch is False
    assert "abgeschaltet" in e.grund


def test_reissleine_env_und_cli():
    assert es.eskalation_aktiv(es.DEFAULT_POLICY, None, env={}) is True
    assert es.eskalation_aktiv(es.DEFAULT_POLICY, "off", env={}) is False
    assert es.eskalation_aktiv(es.DEFAULT_POLICY, None,
                               env={"KS_ESKALATION": "off"}) is False


# =========================================================================== #
# 12 — Budgets: jede Grenze loest den Abbruch-Weg aus und nennt sich im Grund
# =========================================================================== #
def _5812_bau_grund(runde, art="pi_antwort_zu_lang", typ="tool_execution_end",
                    subtype="-"):
    import adapter_puls
    import cli_adapter
    import graph_prototype_w_graph2 as graph

    roh = json.dumps({"type": typ, "subtype": subtype,
                      "toolCallId": "read-runde-%d" % runde,
                      "result": "x" * (cli_adapter.PI_ZEILE_MAX + runde)})
    beleg = cli_adapter._unauswertbar_beleg(roh, fall_art=art)
    grund = adapter_puls.grund_text({"abbruch_grund": "pi_antwort_zu_lang",
                                    "run_status": "run_error", "abbruch_beleg": beleg})
    stderr = "FEHLER: Adapter-Lauf fehlgeschlagen (Exit 1) — " + grund
    return graph.e1_fehlergrund("", stderr), graph.e1_ausgabe_schwanz("", stderr)


def test_5812_gleiche_ursache_mit_wechselndem_rohtext_endet_beim_dritten_bau():
    # test_budget_max_stufen seeds a fingerprint; here real adapter evidence
    # must converge despite changing IDs/byte counts and a green test result.
    st = _state(build_returncode=1, test_returncode=0, e1_bau_ausgabe_scharf=True)
    fingerprints = []
    belege = []
    for runde in (1, 2, 3):
        grund, tail = _5812_bau_grund(runde)
        belege.append(grund)
        st.update(build_fehlergrund=list(grund), build_output_tail=list(tail))
        ent = es.entscheide(st, None, "bau", jetzt=1001.0)
        fingerprints.append(ent.fingerprint)
        assert ent.situation is S.BAU_FEHLER
        assert st["build_fehlergrund"] == grund
        assert st["build_output_tail"] == tail
        assert ent.abbruch is (runde == 3), ent.grund
        if runde == 3:
            assert "max_stufen=2" in ent.grund
        else:
            st = _bucht_wie_knoten(st, ent)
    assert len(set(fingerprints)) == 1
    assert len({tuple(grund) for grund in belege}) == 3


@pytest.mark.parametrize("abweichung", [
    {"art": "zeile_zu_lang"}, {"typ": "message_end"}, {"subtype": "anderer"},
])
def test_5812_andere_art_oder_typ_bleibt_anderer_fingerabdruck(abweichung):
    basis, _ = _5812_bau_grund(1)
    anders, _ = _5812_bau_grund(1, **abweichung)
    st = _state(build_returncode=1, e1_bau_ausgabe_scharf=True)
    a = es.fingerprint(S.BAU_FEHLER, dict(st, build_fehlergrund=basis), None)
    b = es.fingerprint(S.BAU_FEHLER, dict(st, build_fehlergrund=anders), None)
    assert a != b


def test_5812_andere_arten_behalten_den_rohtext_im_fingerabdruck():
    import adapter_puls
    import cli_adapter
    import graph_prototype_w_graph2 as graph

    # Unlike the oversized-line equivalence test, broken JSON has no stable
    # type/subtype: its distinct raw causes must survive the real evidence path.
    st = _state(build_returncode=1, e1_bau_ausgabe_scharf=True)
    fingerprints = []
    for roh in ('{"kaputt": erster', '{"kaputt": zweiter'):
        beleg = cli_adapter._unauswertbar_beleg(roh, fall_art="json_unlesbar")
        grund = adapter_puls.grund_text({"abbruch_grund": "ereignis_unlesbar",
                                        "run_status": "run_error", "abbruch_beleg": beleg})
        zeilen = graph.e1_fehlergrund("", "FEHLER: Adapter-Lauf fehlgeschlagen (Exit 1) — " + grund)
        assert zeilen
        fingerprints.append(es.fingerprint(
            S.BAU_FEHLER, dict(st, build_fehlergrund=zeilen), None))
    assert fingerprints[0] != fingerprints[1]


def test_budget_max_stufen():
    rep = _no_go_report()
    fp = es.fingerprint(S.PRUEF_NO_GO, _state(), rep)
    st = _state(stufe=2, fingerprint_historie=[fp], versuche_inhalt=2)
    e = _ent(st, rep)
    assert e.abbruch is True
    assert "max_stufen=2" in e.grund


def test_budget_max_versuche_gesamt():
    st = _state(versuche_inhalt=4, versuche_infra=1, versuche_stale=1)
    e = _ent(st, _no_go_report())
    assert e.abbruch is True
    assert "max_versuche_gesamt=6" in e.grund


def _no_go_variante(n):
    """Belegtes NO-GO mit je eigenem Einwand -> je neuer Fingerabdruck."""
    return _report(2, [_finding(verdict="NO-GO", blockers=["1. Einwand Nr. %d" % n])])


def _bucht_wie_knoten(st, ent):
    """Spiegelt die Buchung des Graph-Knotens fuer den Testlauf."""
    st = dict(st)
    st["stufe"] = ent.neue_stufe
    st["versuche_inhalt"] = int(st.get("versuche_inhalt") or 0) + 1
    if ent.situation is S.PRUEF_NO_GO:
        st["audit_nogo_runden"] = int(st.get("audit_nogo_runden") or 0) + 1
    st["fingerprint_historie"] = list(st["fingerprint_historie"]) + [ent.fingerprint]
    return st


def test_audit_runden_dritter_no_go_mit_neuem_fingerprint_bricht_ab():
    st = _state()
    for n in (1, 2):
        e = _ent(st, _no_go_variante(n))
        assert e.abbruch is False, e.grund
        st = _bucht_wie_knoten(st, e)
    assert st["audit_nogo_runden"] == 2
    e3 = _ent(st, _no_go_variante(3))
    assert e3.abbruch is True
    assert e3.grund.startswith("Grenze max_audit_runden=2 gerissen: 2 Ueberarbeitungs-Runden")
    # K1 (#1981): die Grenze bleibt Schleifen-Schutz, der Ausgang ist kein Hans-Halt mehr, sondern der Router nach Gewicht.
    assert "Router entscheidet nach Gewicht (Halt 5)" in e3.grund and "Hans entscheidet" not in e3.grund


def test_audit_runden_unbelegt_und_unparsbar_zaehlen_nicht():
    st = _state(audit_nogo_runden=2, versuche_inhalt=1)
    unbelegt = _report(2, [_finding(verdict="NO-GO", blockers=[])])
    assert es.classify(st, unbelegt) is S.PRUEF_NO_GO_UNBELEGT
    e = _ent(st, unbelegt)
    assert "max_audit_runden" not in e.grund
    e = _ent(st, _report(4))
    assert e.situation is S.PRUEF_UNPARSBAR
    assert "max_audit_runden" not in e.grund
    # Knoten-Buchung: nur PRUEF_NO_GO erhoeht den Audit-Zaehler.
    assert _bucht_wie_knoten(_state(), e).get("audit_nogo_runden") is None


def test_audit_runden_ungueltiger_zaehler_wirft_statt_still_null():
    for kaputt in (None, ""):
        with pytest.raises((TypeError, ValueError)):
            _ent(_state(audit_nogo_runden=kaputt), _no_go_variante(1))
    # fehlendes Feld (Alt-Zustand) = 0, kein Fehler
    st = _state()
    st.pop("audit_nogo_runden", None)
    assert "max_audit_runden" not in _ent(st, _no_go_variante(1)).grund


def test_audit_runden_policy_override_verschiebt_den_abbruch():
    pol = dict(es.DEFAULT_POLICY, max_audit_runden=3)
    e = _ent(_state(audit_nogo_runden=2, versuche_inhalt=2), _no_go_variante(7),
             policy=pol)
    assert e.abbruch is False, e.grund
    e = _ent(_state(audit_nogo_runden=3, versuche_inhalt=3), _no_go_variante(8),
             policy=pol)
    assert e.abbruch is True
    assert "max_audit_runden=3" in e.grund


def test_audit_runden_grenze_greift_vor_max_versuche_gesamt():
    st = _state(audit_nogo_runden=2, versuche_inhalt=6)
    e = _ent(st, _no_go_variante(9))
    assert e.abbruch is True
    assert "max_audit_runden=2" in e.grund
    assert "max_versuche_gesamt" not in e.grund


def test_audit_runden_policy_schluessel_geladen(tmp_path):
    assert es.DEFAULT_POLICY["max_audit_runden"] == 2
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"max_audit_runden": 4}), encoding="utf-8")
    assert es.lade_policy(f)["max_audit_runden"] == 4
    f.write_text(json.dumps({"max_audit_runden": -1}), encoding="utf-8")
    with pytest.raises(ValueError):
        es.lade_policy(f)


def test_budget_max_infra_versuche():
    rep = _report(1, [_finding(adapter_exit=1, verdict=None)])
    st = _state(versuche_infra=2)
    e = _ent(st, rep)
    assert e.abbruch is True
    assert "max_infra_versuche=2" in e.grund


def test_budget_max_stale():
    st = _state(test_gate_ok=False, versuche_stale=2)
    e = _ent(st, None, quelle="test")
    assert e.abbruch is True
    assert "max_stale=2" in e.grund


def test_budget_max_laufzeit():
    st = _state(lauf_start_ts=0.0)
    e = _ent(st, _no_go_report(), jetzt=99999.0)
    assert e.abbruch is True
    assert "max_laufzeit_s=3600" in e.grund


def test_budget_max_modell_wechsel():
    rep = _no_go_report()
    fp = es.fingerprint(S.PRUEF_NO_GO, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_inhalt=1,
                modell_wechsel=2)
    e = _ent(st, rep)
    assert e.abbruch is True
    assert "max_modell_wechsel=2" in e.grund


def test_terminale_arten_brechen_sofort_ab():
    for rep, sit in (
        (_report(3, [_finding(adapter_exit=3, verdict=None)]), S.PRUEF_SECRET),
        (_report(1, [_finding(adapter_exit=5, verdict=None)]), S.PRUEF_INFRA_FEHLT),
        ({"parse_fehler": "kaputt", "exit_code": 1}, S.UNBEKANNT),
    ):
        e = _ent(_state(), rep)
        assert e.situation is sit
        assert e.abbruch is True
        assert e.ziel == "ende"


def test_jede_entscheidung_traegt_einen_grund():
    for rep in (_report(0), _report(2), _report_paar(4),
                _report_paar(1, _finding(adapter_exit=4, verdict=None)),
                _report_paar(1, _finding(adapter_exit=5, verdict=None)),
                _report(3, [_finding(adapter_exit=3, verdict=None)])):
        assert _ent(_state(), rep).grund.strip()


# =========================================================================== #
# 13 — Kaputte Policy-Datei -> ValueError, nicht stilles Ignorieren
# =========================================================================== #
def test_policy_datei_abwesend_ist_gueltig(tmp_path):
    p = es.lade_policy(tmp_path / "gibtsnicht.json")
    assert p["max_stufen"] == 2


def test_policy_unbekannter_ziel_wert_wirft(tmp_path):
    kaputt = {k: v for k, v in es.DEFAULT_REAKTIONEN.items()}
    kaputt["PRUEF_NO_GO"] = [dict(ziel="fliegen", achse="keine", slot="",
                                  zaehler="inhalt", terminal=False, richtung="")]
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"reaktionen": kaputt}), encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        es.lade_policy(f)
    assert "ziel='fliegen'" in str(exc.value) or "fliegen" in str(exc.value)


def test_policy_unbekannter_schluessel_wirft(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"max_tempo": 3}), encoding="utf-8")
    with pytest.raises(ValueError):
        es.lade_policy(f)


def test_policy_ueberschreibt_budget(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"max_stufen": 1}), encoding="utf-8")
    assert es.lade_policy(f)["max_stufen"] == 1


def test_policy_negativer_wert_wirft(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"max_stufen": -1}), encoding="utf-8")
    with pytest.raises(ValueError):
        es.lade_policy(f)


# =========================================================================== #
# 21-25 — gegencheck.py: Karten-Freigabe + Paar-Sperre
# =========================================================================== #
@pytest.mark.parametrize("key", sorted(gc.NATIVE_FAMILIE))
def test_21_ohne_flags_zieht_normalpool_paar_mit_freigabe(key, tmp_path):
    kandidaten, karte = _freigegebene_testkandidaten()
    pairing, quelle, _reserve = gc.waehle_pairing(
        key, None, kandidaten_fn=lambda: list(kandidaten), karte_fn=lambda: karte,
        reserve_fn=lambda: pytest.fail("Reserve im Normalfall aufgerufen"),
        rotation_pfad=str(tmp_path / (key.replace(":", "_") + ".json")))
    assert quelle == "registry-rotation"
    assert len(pairing) == 2
    ok, grund = gc.assert_pairing_fremd(key, pairing)
    assert ok, grund


class _Args:
    def __init__(self, **kw):
        self.native = "claude"
        self.prompt_file = ""
        self.effort = None
        self.timeout = 5
        self.pruefer_override = None
        self.effort_slot = None
        self.__dict__.update(kw)


def _prompt(tmp_path):
    p = tmp_path / "probe.md"
    p.write_text("nur ein Aufruf-Test\n", encoding="utf-8")
    return str(p)


def test_22_nativ_eigener_freigegebener_pruefer_darf_laufen(tmp_path, monkeypatch):
    kandidaten, karte = _freigegebene_testkandidaten()
    gerufen = []
    def fake_adapter(cli, model, prompt_file, timeout, effort=None, **kwargs):
        gerufen.append((cli, model))
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "Verdikt: GO", "returncode": 0, "error": ""}
    monkeypatch.setattr(gc, "run_adapter", fake_adapter)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda _cli, _model: (True, ""))
    code = gc.cmd_check(_Args(prompt_file=_prompt(tmp_path),
                               _kandidaten_fn=lambda: list(kandidaten),
                               _karte_fn=lambda: karte,
                               _rotation_pfad=str(tmp_path / "rotation.json"),
                               pruefer_override=["0=claude:claude-sonnet-5-6"]))
    assert code == gc.EX_GO
    # Beide Pruefer laufen parallel (ThreadPoolExecutor): Aufruf-Reihenfolge ist offen.
    assert len(gerufen) == 2
    assert ("claude", "claude-sonnet-5-6") in gerufen
    fremd = [m for c, m in gerufen if (c, m) != ("claude", "claude-sonnet-5-6")]
    assert gc.familie(fremd[0]) != "anthropic"


def test_22_unvollstaendiger_adapter_umschlag_bricht_laut_ab(tmp_path, monkeypatch, capsys):
    kandidaten, karte = _freigegebene_testkandidaten()
    monkeypatch.setattr(gc, "run_adapter", lambda *a, **k: {})
    monkeypatch.setattr(mr, "pruefe_modellname", lambda _cli, _model: (True, ""))
    code = gc.cmd_check(_Args(prompt_file=_prompt(tmp_path),
                               _kandidaten_fn=lambda: list(kandidaten),
                               _karte_fn=lambda: karte,
                               _rotation_pfad=str(tmp_path / "rotation.json")))
    assert code == gc.EX_RUN_ERROR
    assert "unvollstaendiger Adapter-Umschlag" in capsys.readouterr().out


def test_normalpool_karte_zwei_familien_ohne_reserve(tmp_path):
    kandidaten, karte = _freigegebene_testkandidaten()
    paar, quelle, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: kandidaten,
        karte_fn=lambda: karte,
        reserve_fn=lambda: pytest.fail("Reserve im Normalfall aufgerufen"),
        rotation_pfad=str(tmp_path / "normal.json"))
    assert quelle == "registry-rotation"
    assert gc.assert_pairing_fremd("claude", paar)[0]
    assert len({gc.familie(m) for _c, m in paar}) == 2


def test_23_zwei_gleiche_familien_scheitern(tmp_path, monkeypatch):
    import model_registry  # noqa: PLC0415
    # (b) Namensquelle deterministisch VOR der Familien-Sperre vorbelegen:
    # cmd_check ruft pruefe_modellname ohne runner= (gegencheck.py:2719), der
    # runner=-Einstieg ist ueber diesen Pfad nicht erreichbar. Naht sitzt also
    # an model_registry._CACHE["opencode"] (model_registry.py:502-503,520-521)
    # -> kein realer `opencode models`-Subprozess, und die gesetzten zai-Namen
    # bestehen die Namenspruefung (gegencheck.py:2718-2728), statt abgelehnt zu
    # werden oder am Netz/Prozess zu haengen. Produktivweg bleibt intakt.
    monkeypatch.setitem(model_registry._CACHE, "opencode",
                        (["zai-coding-plan/glm-5.2"], "registry"))
    gerufen = []
    monkeypatch.setattr(gc, "run_adapter",
                        lambda *a, **k: gerufen.append(a) or {})
    # (a) BEIDE Slots explizit derselben Familie (zai) setzen. Ein Ein-Slot-
    # Override wuerde von _fuelle_paar mit einer ANDEREN Familie aufgefuellt
    # (gegencheck.py:601-615), sodass die Familien-Sperre nie greift.
    code = gc.cmd_check(_Args(
        prompt_file=_prompt(tmp_path),
        pruefer_override=["0=opencode:zai-coding-plan/glm-5.2",
                          "1=opencode:zai-coding-plan/glm-5.2"]))
    # Beide Familien sind "zai" -> assert_pairing_fremd lehnt VOR jedem
    # Adapter-Aufruf ab (gegencheck.py:396-397), traegt also das Urteil.
    assert code == gc.EX_RUN_ERROR
    assert gerufen == []


def test_24_unbekannte_familie_wird_abgelehnt(tmp_path, monkeypatch):
    gerufen = []
    monkeypatch.setattr(gc, "run_adapter",
                        lambda *a, **k: gerufen.append(a) or {})
    code = gc.cmd_check(_Args(prompt_file=_prompt(tmp_path),
                              pruefer_override=["0=opencode:phantasie-9000"]))
    assert code == gc.EX_RUN_ERROR
    assert gerufen == []
    assert gc.familie("phantasie-9000") is None


# =========================================================================== #
# 12 — SYS-KONTINGENT-ROUTE-01 Welle B-a: der Merkzettel wirkt im Graph-Pfad
# =========================================================================== #
def _limit_report():
    """Ein Pruef-Bericht, der als PRUEF_INFRA_LIMIT klassifiziert (usage limit)."""
    return _report(1, [_finding(adapter_exit=0, returncode=1, verdict=None,
                                stderr_tail="usage limit reached")])


def test_bA_graph_reicht_sperre_durch_rang_gesperrt_nicht_konstant_0(monkeypatch):
    """Schritt 1 (Abnahme a): `kandidaten` liest die Kontingent-Sperre und reicht
    sie an `sortiere` weiter — `rang_gesperrt` ist im Graph-Pfad nicht mehr
    konstant 0. Belegter Anlass (B-a): der Graph rief `sortiere` OHNE `gesperrt=`.
    """
    import pruefer_rotation as pr
    # Das KONTO "openai" (Route/Wallet) ist gesperrt, NICHT die Familie.
    monkeypatch.setattr(pr, "lies_sperren",
                        lambda pfad=None: {"openai": {"bis": 9e18}})
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"}]
    kand = es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))
    von_konto = {k["konto"]: k for k in kand}
    assert von_konto["openai"]["rang_gesperrt"] == 1, kand
    assert von_konto["zai-coding-plan"]["rang_gesperrt"] == 0, kand
    # NICHT draussen, nur HINTEN: das gesperrte Konto steht letztes.
    assert kand[-1]["konto"] == "openai", [k["model"] for k in kand]


def test_bA_ohne_sperre_ist_rang_gesperrt_ueberall_0(monkeypatch):
    """Fail-soft: ohne Vermerk bleibt alles wie vorher (kein Rang-Merkmal)."""
    import pruefer_rotation as pr
    monkeypatch.setattr(pr, "lies_sperren", lambda pfad=None: {})
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"}]
    kand = es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))
    assert all(k["rang_gesperrt"] == 0 for k in kand), kand


def test_bA_graph_kandidaten_tragen_konto_auch_praefixlos():
    """Schritt 2 (Abnahme b): jeder Graph-Kandidat traegt ein nicht-leeres
    `konto`. Ein praefixloser claude-Name (`sonnet`) bekommt via cli-Label
    `claude:anthropic`, NICHT den leeren Praefix (sonst regressierte das
    heute ueber Familie `anthropic` sperrbare Router-Konto).
    """
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "claude", "model": "sonnet"}]
    kand = es.kandidaten("pruefer", (), kandidaten_fn=lambda: list(liste))
    von_model = {k["model"]: k for k in kand}
    assert von_model["openai/gpt-5.6-sol"]["konto"] == "openai"
    assert von_model["sonnet"]["konto"] == "claude:anthropic", von_model["sonnet"]
    assert all(k["konto"] for k in kand), "kein Graph-Kandidat ohne Konto"


def test_bA_kontingent_reisst_nicht_ueber_max_infra_versuche(monkeypatch):
    """Schritt 3 (Abnahme c, Variante A): ein kontingent-erschoepftes Konto
    reisst den Lauf NICHT ueber `max_infra_versuche` ab, sondern wird
    uebersprungen (Modell-Achse). Gegenprobe: eine ECHTE Infra-Panne bei gleichem
    Zaehlerstand bricht weiterhin ab.
    """
    ersatz = [{"cli": "opencode", "model": "zai-coding-plan/glm-5.2",
               "familie": "zai", "konto": "zai-coding-plan"},
              {"cli": "opencode", "model": "moonshot/kimi-k2",
               "familie": "moonshot", "konto": "moonshot"}]
    monkeypatch.setattr(es, "kandidaten",
                        lambda *a, **k: [dict(x) for x in ersatz])

    st = _state(build_returncode=7, versuche_kontingent=2, versuche_infra=2)
    e = _ent(st, quelle="bau")
    assert e.situation is S.BAU_KONTINGENT
    assert e.abbruch is False, e.grund     # NICHT gerissen -> uebersprungen
    assert e.achse == "modell" and e.slot == "bauer"
    assert "max_infra_versuche" not in (e.grund or "")

    # Gegenprobe: gleiche Zaehlung, aber eine ECHTE Panne (kein Limit) bleibt
    # bei max_infra_versuche gedeckelt — die Ausnahme ist chirurgisch.
    rep_panne = _report(1, [_finding(adapter_exit=1, verdict=None)])
    e2 = _ent(_state(versuche_infra=2), rep_panne)
    assert e2.abbruch is True
    assert "max_infra_versuche=2" in e2.grund


def test_bA_kontingent_zaehlt_nicht_in_gesamt_notbremse(monkeypatch):
    """W-KONT-BAUSCHLEIFE-1 (B3, Entscheidung 6 A): leere Konten reissen die
    Gesamt-Notbremse NICHT — der Kontingent-Topf (`zaehler='kontingent'`)
    fliesst nicht mehr in `gesamt` ein und ist reine Anzeige. Echte Pannen
    reissen die Notbremse weiter bei 6, AUCH mit vielen Kontingent-Ereignissen
    im Zustand.
    """
    monkeypatch.setattr(es, "kandidaten",
                        lambda *a, **k: [{"cli": "opencode",
                                          "model": "zai-coding-plan/glm-5.2",
                                          "familie": "zai",
                                          "konto": "zai-coding-plan"}])
    # 50 Kontingent-Ereignisse allein: gesamt = 0 -> kein Abbruch.
    st = _state(build_returncode=7, versuche_kontingent=50)
    e = _ent(st, quelle="bau")
    assert e.abbruch is False, e.grund
    assert e.zaehler == "kontingent"

    # Auch 50 Kontingent-Ereignisse + fuenf echte Pannen (inhalt=5) reissen
    # NICHT (gesamt = 5).
    st2 = _state(build_returncode=7, versuche_kontingent=50, versuche_inhalt=5)
    e2 = _ent(st2, quelle="bau")
    assert e2.abbruch is False, e2.grund

    # Gegenprobe: die SECHSTE echte Panne (inhalt=6 im Zustand) reisst die
    # Notbremse bei 6 — und der Grund weist kontingent getrennt als NICHT
    # mitgezaehlt aus (kein stilles Verschwinden der Zahl).
    st3 = _state(versuche_kontingent=50, versuche_inhalt=6)
    e3 = _ent(st3, _no_go_report(), "pruefung")
    assert e3.abbruch is True
    assert "max_versuche_gesamt=6" in e3.grund
    assert "kontingent=50 nicht mitgezaehlt" in e3.grund


def test_effort_slot_ausserhalb_der_leiter_wird_abgelehnt(tmp_path, monkeypatch):
    kandidaten, karte = _freigegebene_testkandidaten()
    gerufen = []
    monkeypatch.setattr(gc, "run_adapter",
                        lambda *a, **k: gerufen.append(a) or {})
    monkeypatch.setattr(mr, "pruefe_modellname", lambda _cli, _model: (True, ""))
    # Slot 0 ist explizit OpenCode: die Rotation darf Claude sonst zuerst ziehen.
    # "xhigh" ist nur fuer Claude gueltig, nicht fuer die OpenCode-Leiter.
    code = gc.cmd_check(_Args(prompt_file=_prompt(tmp_path),
                              effort_slot=["0=xhigh"],
                              pruefer_override=["0=opencode:openai/gpt-6.1-sol"],
                              _kandidaten_fn=lambda: list(kandidaten),
                              _karte_fn=lambda: karte,
                              _rotation_pfad=str(tmp_path / "effort_rotation.json")))
    assert code == gc.EX_RUN_ERROR
    assert gerufen == []


def test_gueltiger_override_laeuft_und_meldet_pairing_quelle(tmp_path, monkeypatch, capsys):
    kandidaten, karte = _freigegebene_testkandidaten()
    # popen_fn: optionale Naht von run_adapter (W-NEU-ADAPTER-ZUSTAND-1b,
    # Abbruch-Festigkeit) — cmd_check reicht sie als Keyword durch.
    # `pid_melder`: zweite optionale Naht von run_adapter (Fix-Runde 4) — ueber
    # sie meldet der Puls-Takt die PID des Fremd-CLI (des ENKELS) an das
    # Prozess-Register; cmd_check reicht sie wie popen_fn als Keyword durch.
    def fake_adapter(cli, model, prompt_file, timeout, effort=None,
                     popen_fn=None, pid_melder=None, papier_datei=None,
                     papier_ordner=None, vorlage_fassung=None):
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "Verdikt: GO", "returncode": 0, "error": ""}

    monkeypatch.setattr(gc, "run_adapter", fake_adapter)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda _cli, _model: (True, ""))
    # Ein Karten-freigegebener Claude-CLI-Name statt des historischen
    # MODEL_META-Schluessels `sonnet-4-6` (kein Anbieter-Modellname).
    code = gc.cmd_check(_Args(prompt_file=_prompt(tmp_path),
                               pruefer_override=["0=claude:claude-sonnet-5-6"],
                               _kandidaten_fn=lambda: list(kandidaten),
                               _karte_fn=lambda: karte,
                              _rotation_pfad=str(tmp_path / "override.json"),
                              native="opencode:gpt-5.6-sol"))
    assert code == gc.EX_GO
    report = json.loads(capsys.readouterr().out)
    # W5/S5.1 (2026-08-09): Die Quellen-Angabe nennt jetzt BEIDE Anteile — das
    # Grundpaar kommt aus der abgeleiteten Zugangsliste, der eine Slot aus dem
    # Override. Der gesetzte Slot bleibt unangetastet; abgeleitet wird nur die
    # Gegenseite — und zwar aus einer ANDEREN Familie, sonst haette der Override
    # sich selbst verdoppelt und die Fremdheits-Sperre haette (zu Recht)
    # abgebrochen.
    assert report["pairing_quelle"] == "registry-rotation+override"
    assert "anthropic" in report["pruefer_familien"]
    assert len(set(report["pruefer_familien"])) == 2


def test_25_exit_vertrag_unveraendert():
    """Der geerbte Exit-Vertrag (gegencheck.py:305-322) bleibt unangetastet."""
    ok = _finding(adapter_exit=0, returncode=0, verdict="GO")
    assert gc.exit_verdict([ok, ok]) == gc.EX_GO
    assert gc.exit_verdict([ok, _finding(verdict="NO-GO")]) == gc.EX_NO_GO
    assert gc.exit_verdict([ok, _finding(verdict=None)]) == gc.EX_UNPARSED
    assert gc.exit_verdict([ok, _finding(adapter_exit=1, verdict=None)]) == gc.EX_RUN_ERROR
    assert gc.exit_verdict([ok, _finding(adapter_exit=3, verdict=None)]) == gc.EX_SECRET
    # SECRET schlaegt LAUF-FEHLER schlaegt NO-GO schlaegt UNPARSBAR.
    assert gc.exit_verdict([_finding(adapter_exit=3, verdict="NO-GO"),
                            _finding(adapter_exit=1, verdict=None)]) == gc.EX_SECRET


def test_slot_parser_lehnt_muell_ab():
    for roh in (["2=a:b"], ["kaputt"], ["0="], ["0=ohnedoppelpunkt"]):
        with pytest.raises(ValueError):
            gc._parse_pruefer_override(roh)


# =========================================================================== #
# W7/S7.1 — Der Entscheid sagt strukturiert, wer weichen musste
#
# Bis W7 stand das nur im langen `grund`-Text und im Graph-Zustand. Fuer das
# Befundpaket braucht es die Angabe MASCHINENLESBAR, sonst muesste der
# Empfaenger einen Fliesstext auseinandernehmen.
# =========================================================================== #
def test_w7_modellwechsel_traegt_einen_vermerk_mit_alt_neu_grund(monkeypatch):
    _ein_kandidat(monkeypatch)
    rep = _report(1, [_finding(adapter_exit=1, verdict=None)])
    fp = es.fingerprint(S.PRUEF_INFRA_SONST, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    e = _ent(st, rep)
    slots = es._pairing_slots(st, pruef_report=rep)
    assert e.achse == "modell" and e.slot == "pruefer", e
    v = e.wechsel_vermerk
    assert v is not None, "ein Modellwechsel ohne Vermerk ist im Befund unsichtbar"
    slot, cli, model = e.pruefer_override[0]
    assert v["slot"] == slot
    # Das ERSETZTE Modell ist das, was vor dem Wechsel im Slot stand — nur hier
    # ist es noch bekannt; weiter unten im Graph waere es schon ueberschrieben.
    assert (v["ersetzt"]["cli"], v["ersetzt"]["model"]) == tuple(slots[slot])
    assert (v["ersatz"]["cli"], v["ersatz"]["model"]) == (cli, model)
    assert v["grund"].strip(), "ein Vermerk ohne Grund waere ein halber Vermerk"
    assert e.situation.value in v["grund"], v["grund"]


def test_w7_ohne_modellwechsel_gibt_es_keinen_vermerk():
    """Kein Wechsel, kein Vermerk — sonst meldete der Befund einen Tausch,
    den es nie gab. Geprueft an drei Entscheidungen ohne Modell-Achse."""
    # (a) abgeschaltete Eskalation
    e = es.entscheide(_state(), _report(1, [_finding(adapter_exit=1)]),
                      policy=dict(es.DEFAULT_POLICY, aktiv=False))
    assert e.wechsel_vermerk is None
    # (b) gruener Pruef-Lauf
    e = es.entscheide(_state(), _report(0, [_finding()]), quelle="pruefung")
    assert e.wechsel_vermerk is None
    # (c) Bauer-Achse: S7.1 spricht vom PRUEFER — der Bau-Slot bekommt bewusst
    #     keinen Vermerk (benannt, nicht vergessen). PRUEF_NO_GO Stufe 2 ist
    #     der Modellwechsel auf den BAUER.
    rep = _no_go_report()
    fp = es.fingerprint(S.PRUEF_NO_GO, _state(), rep)
    e = _ent(_state(stufe=1, fingerprint_historie=[fp], versuche_inhalt=1), rep)
    assert e.slot == "bauer" and e.achse == "modell", e
    assert e.bau_ausschluss_art == "modell", e
    assert e.wechsel_vermerk is None, "der Bau-Slot traegt bewusst keinen Vermerk"


def _ein_kandidat(monkeypatch, cli="claude", model="sonnet", familie="anthropic"):
    """Die Kandidatenwahl deterministisch machen.

    Ohne das nimmt die echte Wertung je nach Datenlage den Abbruch-Zweig, und
    der Test ueberspringt sich selbst — ein Test, der sich immer ueberspringt,
    prueft nichts.
    """
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda *a, **k: [
        {"cli": cli, "model": model, "familie": familie}])


def test_w7_vermerk_nennt_wer_wirklich_lief_und_slots_kommen_aus_report(monkeypatch):
    """AUDIT-BLOCKER W7-R3 (openai/gpt-5.6-sol, 2026-08-10, angenommen).

    Seit W5 waehlt `waehle_pairing` das Paar dynamisch. Wahrheitsquelle fuer
    Slots und Vermerk ist deshalb derselbe Befund.
    """
    _ein_kandidat(monkeypatch)
    echt = "opencode", "zai-coding-plan/glm-5.9-experimentell"
    rep = _report(1, [_finding(adapter_exit=1, verdict=None,
                               cli=echt[0], model=echt[1])])
    fp = es.fingerprint(S.PRUEF_INFRA_SONST, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    e = _ent(st, rep)
    assert e.achse == "modell" and e.slot == "pruefer", e
    v = e.wechsel_vermerk
    assert (v["ersetzt"]["cli"], v["ersetzt"]["model"]) == echt, v
    assert tuple(es._pairing_slots(st, pruef_report=rep)[v["slot"]]) == echt


def test_w7_unbelegbarer_vorgaenger_wird_benannt_nicht_verschwiegen(monkeypatch):
    """AUDIT-BLOCKER W7-R6 + W7-R9 zusammen (gpt-5.6-sol, Runden 5 und 6).

    R6: der Rueckfall auf die HANDLISTE ist weg — eine erfundene Angabe ist
    keine Angabe.

    R9 (Hans-Entscheid 2026-08-10, "Auflösung C"): R6 riss dabei ein neues
    Loch. Ohne belegbare Identitaet entstand GAR KEIN Vermerk, das Modell wurde
    aber trotzdem getauscht — ein unsichtbarer Wechsel, also genau das, was
    S7.1 abschafft. Jetzt: `UNBEKANNT` statt Schweigen UND statt Raten.

    Dieser Test hiess vorher `..._entsteht_gar_kein_vermerk` und schrieb das
    Loch als erwartetes Verhalten fest — das war die schaerfste Stelle des
    Einwands aus Runde 6.
    """
    U = es.UNBEKANNT
    assert es._wer_lief(None, 0) == (U, U)
    assert es._wer_lief({"findings": []}, 1) == (U, U)
    assert es._wer_lief({"findings": [{"cli": "opencode"}]}, 0) == (U, U)
    assert es._wer_lief({"findings": [{"cli": "a", "model": "b"}]}, 0) == ("a", "b")

    # ... und die Entscheidung traegt den Vermerk TROTZDEM — mit ehrlicher
    # Angabe statt geratenem Namen und statt gar nichts.
    _ein_kandidat(monkeypatch)
    # Ein Befund-Eintrag OHNE `cli`/`model` — gemessen einer der zwei
    # erreichbaren Wege in den Pruefer-Modellwechsel (der andere ist `rc=4` mit
    # leerer Liste). Eine LEERE Liste bei `rc=1` ergibt dagegen die terminale
    # Lage UNBEKANNT und taugt als Aufbau nicht (beim Bau aufgefallen).
    rep_ohne = _report(1, [{"adapter_exit": 1, "returncode": None,
                            "verdict": None, "blockers": [],
                            "stderr_tail": "", "raw_output": ""}])
    fp = es.fingerprint(S.PRUEF_INFRA_SONST, _state(), rep_ohne)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    e = _ent(st, rep_ohne)
    assert e.achse == "modell" and e.pruefer_override, e
    v = e.wechsel_vermerk
    assert v is not None, "ein Wechsel ohne Vermerk ist ein unsichtbarer Wechsel"
    assert v["ersetzt"] == {"cli": U, "model": U}, v
    assert (v["ersatz"]["cli"], v["ersatz"]["model"]) == ("claude", "sonnet"), v
    # LAUT: der Leser muss die fehlende Belegbarkeit im Grund sehen.
    assert "nicht belegbar" in v["grund"], v["grund"]


def test_w7_unbekannt_ist_ein_gueltiger_vermerk_fuer_gegencheck():
    """Die Empfangsseite muss `UNBEKANNT` annehmen — sonst waere die
    Auflösung C wirkungslos, weil der Vermerk am Eingangsschutz scheiterte."""
    U = es.UNBEKANNT
    roh = json.dumps({"slot": 0,
                      "ersetzt": {"cli": U, "model": U},
                      "ersatz": {"cli": "claude", "model": "sonnet"},
                      "grund": "PRUEF_UNPARSBAR (inhalt) — Vorgaenger nicht belegbar"})
    out = gc._parse_wechsel_vermerke([roh])
    assert out[0]["ersetzt"] == {"cli": U, "model": U}
    assert out[0]["herkunft"] == "eskalation"


def test_w7_default_haelt_alle_bestehenden_entscheidungen_gueltig():
    """Rein additiv: jede `_ent()`-Stelle ohne das neue Feld bleibt baubar."""
    e = es._ent(ziel="ende", achse="keine", neue_stufe=0, fingerprint="x",
                situation=S.GRUEN, grund="Testfall")
    assert e.wechsel_vermerk is None


# =========================================================================== #
# SYS-BAUMODELLWAHL-01 Welle B — E1 (Prozess-Slot)
# =========================================================================== #
def test_e1_prozess_slot_in_slots_und_kandidaten(monkeypatch):
    """E1: der dritte "prozess"-Slot ist in SLOTS und `kandidaten` akzeptiert ihn.
    Er bringt KEINE eigene Rotations-Mechanik mit (nutzt dieselbe `sortiere`),
    liefert aber eine nicht-leere Auswahl. Unbekannte Rollen brechen weiter."""
    assert "prozess" in es.SLOTS
    liste = [{"cli": "opencode", "model": "openai/gpt-5.6-sol"},
             {"cli": "opencode", "model": "zai-coding-plan/glm-5.2"}]
    kand = es.kandidaten("prozess", (), kandidaten_fn=lambda: list(liste))
    assert kand and len(kand) == 2, "prozess-Slot muss die volle Auswahl liefern"
    with pytest.raises(ValueError):
        es.kandidaten("quatsch", ())


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 W2 (2026-09-18) — der Bauer-Weg erbt die Daten-Sperre
# --------------------------------------------------------------------------- #
def test_bauer_weg_erbt_die_daten_sperrliste(tmp_path):
    """`es.kandidaten` (Bauer-/Prozess-Weg) zieht seine Adressen aus
    `model_registry.alle_kandidaten` — gesperrte IDs erbt der Weg ohne eigene
    Filterschleife. Der Test faehrt die ECHTE Kette: der injizierte
    kandidaten_fn ruft die ECHTE `mr.alle_kandidaten` (Import-Zeit-Referenz,
    siehe `_ECHTE_ALLE_KANDIDATEN` oben — die Conftest stubbt das Modul-Attribut
    sonst suite-weit) mit Registry-Rohliste + Katalog-Datei — ohne Prozess,
    ohne Netz."""
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({
        "anthropic": {"models": {"claude-opus-5-5": {}}},
    }), encoding="utf-8")
    roh = "\n".join([
        "opencode/mimo-v2.5-free",
        "opencode/nemotron-3-ultra-free",
        "opencode/ling-3.0-flash-free",
        "kimi-for-coding/k3",
        "openai/gpt-6.1-sol",
    ])

    # Cache VOR dem Aufruf leeren: fruehere Tests der Datei fuellen ihn per
    # echter `pruefe_modellname`-Kette mit der REAL-Liste — sonst laese dieser
    # Test den Cache statt der Fixture.
    mr.cache_leeren()

    def kandidaten_fn():
        return _ECHTE_ALLE_KANDIDATEN(
            runner=lambda: roh, katalog_pfad=str(katalog),
            melder=lambda _t: None)

    try:
        kand = es.kandidaten("bauer", (), kandidaten_fn=kandidaten_fn,
                             melder=lambda _t: None)
        modelle = {k["model"] for k in kand}
        assert "opencode/mimo-v2.5-free" not in modelle, modelle
        assert "opencode/nemotron-3-ultra-free" not in modelle, modelle
        # W8: Konto ohne KONTO_ALLOWLIST ist nicht mehr pauschal frei; der
        # nicht kuratierte Moonshot-Basisname faellt ueber die Familien-Achse.
        assert "kimi-for-coding/k3" not in modelle, modelle
        # Gegenprobe (GESPERRT datengetrieben): ein NICHT gesperrtes Modell eines
        # Kontos ohne Allowlist bleibt waehlbar.
        assert "openai/gpt-6.1-sol" in modelle, modelle
        # E2 (SYS-MODELLWAHL-01) Zen-Ausschluss: der opencode/-Durchreicher steht
        # nur noch als Reserve bereit, nicht im Normal-Topf.
        assert "opencode/ling-3.0-flash-free" not in modelle, modelle
    finally:
        mr.cache_leeren()


def test_w8_bauer_weg_erbt_familienfilter_auch_in_reserve(tmp_path, monkeypatch):
    """Bauer-Durchstich: der Verbraucher bekommt nur die gefilterte Zen-Reserve."""
    erlaubt = "opencode/glm-5.3-flash"
    verworfen = "opencode/gpt-5.6-other"
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({"opencode": {"models": {
        "glm-5.3-flash": {"family": "glm"},
        "gpt-5.6-other": {"family": "gpt"},
    }}}), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(katalog))
    monkeypatch.setattr(mr, "ZEN_RESERVE", {erlaubt, verworfen})

    reserve_fn = lambda: mr.zen_reserve_kandidaten(
        namen={"opencode": [erlaubt, verworfen]}, melder=lambda _t: None)
    normal = [{"cli": "opencode", "model": "openai/gpt-5.6-sol",
               "hersteller": "openai", "quelle": "test"}]
    kand = es.kandidaten("prozess", (), kandidaten_fn=lambda: normal,
                         zen_reserve=True, reserve_fn=reserve_fn,
                         melder=lambda _t: None)
    modelle = {k["model"] for k in kand}
    assert erlaubt in modelle
    assert verworfen not in modelle


# --------------------------------------------------------------------------- #
# W-MODELLEINSATZ-BAUENTZUG-1 (2026-10-04) — Bau-Freigabe im Bauer-Weg der
# Eskalation. Anlass: Audit-NO-GO gpt-6.1-sol — `kandidaten("bauer")` uebernahm
# die Registry-Kandidaten ohne Freigabe-Pruefung; Ersatzbauer-Pfad und Graph-
# Erstwahl nahmen `[0]` als Bau-Modell, also auch ein Modell OHNE Bau-Freigabe.
# --------------------------------------------------------------------------- #
_BAU_LISTE = [{"cli": "opencode", "model": "openai/aa-ohne"},
              {"cli": "opencode", "model": "openai/bb-bau"},
              {"cli": "opencode", "model": "zai-coding-plan/cc-aufsicht"},
              {"cli": "opencode", "model": "openai/dd-bau"}]
_BAU_KAT = {(k["cli"], k["model"]): {"rang": 1, "einsatz": None, "abgestellt": False}
            for k in _BAU_LISTE}


def _bau_kunstwelt(monkeypatch, freigaben):
    """Vier Kunst-Zugaenge gleicher Kategorie: die Ordnung haengt allein am Namen
    (aa < bb < dd < zai/cc). `aa-ohne` steht damit VORN — genau die NO-GO-Lage."""
    import pruefer_rotation as pr
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: dict(_BAU_KAT))
    _bau_frei(monkeypatch, freigaben)


def test_bau_freigabe_modell_ohne_freigabe_vorn_naechster_mit_freigabe_wird_bauer(monkeypatch):
    """(a) Das Modell OHNE Bau-Freigabe steht in der Rang-Ordnung vorn. Bauer wird
    der naechste MIT Freigabe — in `kandidaten` selbst UND im Ersatzbauer-Pfad
    (`entscheide`, PRUEF_NO_GO Stufe 2 = Modellwechsel auf den Bauer)."""
    _bau_kunstwelt(monkeypatch, {
        ("opencode", "openai/aa-ohne"): {"pruefung", "recon", "routing"},
        ("opencode", "openai/bb-bau"): {"bau"},
        ("opencode", "zai-coding-plan/cc-aufsicht"): {"bau-aufsicht"},
        ("opencode", "openai/dd-bau"): {"pruefung", "bau"}})
    gesagt = []
    kand = es.kandidaten("bauer", (), melder=gesagt.append,
                         kandidaten_fn=lambda: [dict(k) for k in _BAU_LISTE])
    modelle = [k["model"] for k in kand]
    assert "openai/aa-ohne" not in modelle, modelle
    assert modelle[0] == "openai/bb-bau", modelle
    # bau-aufsicht zaehlt wie bau (dieselbe Definition wie build.py).
    assert "zai-coding-plan/cc-aufsicht" in modelle, modelle
    # LAUT, nicht still: der Ausschluss nennt das Modell.
    laut = [t for t in gesagt if t.startswith(es.BAU_FREIGABE_MARKE)]
    assert laut and "openai/aa-ohne" in laut[0], gesagt

    # Gegenprobe ohne Filter-Wirkung: waere aa-ohne freigegeben, staende es vorn —
    # der Test oben ist also wirklich die "vorn"-Lage und nicht zufaellig gruen.
    _bau_frei(monkeypatch, {(k["cli"], k["model"]): {"bau"} for k in _BAU_LISTE})
    voll = es.kandidaten("bauer", (), melder=lambda _t: None,
                         kandidaten_fn=lambda: [dict(k) for k in _BAU_LISTE])
    assert voll[0]["model"] == "openai/aa-ohne", voll

    # Ersatzbauer-Pfad: dieselbe Lage ueber die ECHTE `kandidaten` (Registry-Naht
    # der Conftest ersetzt), Bau-Modell ist der erste MIT Freigabe.
    _bau_kunstwelt(monkeypatch, {
        ("opencode", "openai/aa-ohne"): {"pruefung", "recon", "routing"},
        ("opencode", "openai/bb-bau"): {"bau"}})
    monkeypatch.setattr(mr, "alle_kandidaten",
                        lambda *a, **k: [dict(e) for e in _BAU_LISTE])
    rep = _no_go_report()
    fp = es.fingerprint(S.PRUEF_NO_GO, _state(), rep)
    e = _ent(_state(stufe=1, fingerprint_historie=[fp], versuche_inhalt=1), rep)
    assert e.slot == "bauer" and e.achse == "modell", e
    assert e.abbruch is False, e.grund
    assert e.bau_ausschluss_art == "modell", e
    assert not hasattr(e, "bau_cli") and not hasattr(e, "bau_modell")


def test_bau_freigabe_kein_kandidat_mit_freigabe_ist_fail_closed_und_laut(monkeypatch):
    """(b) Niemand traegt Bau-Freigabe: leere Bauer-Menge + laute Meldung; der
    Ersatzbauer-Pfad bricht ab und nennt die WAHRE Ursache — kein Modell ohne
    Freigabe, kein Ersatzname aus dem Code. Auch die Zen-Reserve oeffnet nicht."""
    _bau_kunstwelt(monkeypatch, {
        (k["cli"], k["model"]): {"pruefung", "recon"} for k in _BAU_LISTE})
    gesagt = []
    kand = es.kandidaten("bauer", (), melder=gesagt.append,
                         kandidaten_fn=lambda: [dict(k) for k in _BAU_LISTE])
    assert kand == []
    laut = [t for t in gesagt if t.startswith(es.BAU_FREIGABE_MARKE)]
    assert laut and "fail-closed" in laut[0], gesagt

    # Reserve ohne Freigabe (hier: gar kein Karten-Eintrag) rettet NICHT.
    kand_r = es.kandidaten(
        "bauer", (), melder=lambda _t: None, zen_reserve=True,
        kandidaten_fn=lambda: [dict(k) for k in _BAU_LISTE],
        reserve_fn=lambda: [{"cli": "claude", "model": "sonnet"}])
    assert kand_r == []

    monkeypatch.setattr(mr, "alle_kandidaten",
                        lambda *a, **k: [dict(e) for e in _BAU_LISTE])
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    rep = _no_go_report()
    fp = es.fingerprint(S.PRUEF_NO_GO, _state(), rep)
    e = _ent(_state(stufe=1, fingerprint_historie=[fp], versuche_inhalt=1), rep)
    assert e.abbruch is False, e
    assert not hasattr(e, "bau_modell") and not hasattr(e, "bau_cli"), e
    assert e.bau_ausschluss_art == "modell", e
    assert e.slot == "bauer", e
    assert "build.py --modellwahl bauer" in e.grund, e.grund
    assert "BELEGT untauglich" not in e.grund, "die Ursache ist die Freigabe, nicht die Wertung"


def test_bau_freigabe_unlesbare_handliste_ist_keine_erlaubnis(monkeypatch):
    """(b') Defekte Karte: leere Bauer-Menge + laute FEHLER-Meldung (fail-closed),
    nie die ungefilterte Liste."""
    def _kaputt():
        raise RuntimeError("Handliste defekt")
    monkeypatch.setattr(es, "_bau_freigabe_quelle", _kaputt)
    gesagt = []
    kand = es.kandidaten("bauer", (), melder=gesagt.append,
                         kandidaten_fn=lambda: [dict(k) for k in _BAU_LISTE])
    assert kand == []
    assert any(t.startswith(es.BAU_FREIGABE_MARKE) and "nicht lesbar" in t
               for t in gesagt), gesagt


def test_bau_freigabe_filter_beruehrt_prozess_nicht(monkeypatch):
    """(c) Nur Prozessarbeit bleibt ohne Karten-Lesung; Pruefer brauchen Freigabe.

    Loest den frueheren Test `test_bau_freigabe_filter_beruehrt_pruefer_und_prozess_nicht`
    ab: seit #3291 filtert `kandidaten('pruefer')` nach der Freigabe `pruefung`,
    die Pruefer-Liste bleibt also nicht mehr unberuehrt; der Test prueft nur noch,
    dass der Prozess-Filter unberuehrt bleibt.
    """
    import pruefer_rotation as pr
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: dict(_BAU_KAT))
    gelesen = []

    def _zaehl():
        gelesen.append(1)
        return {}                                   # niemand hat Bau-Freigabe

    monkeypatch.setattr(es, "_bau_freigabe_quelle", _zaehl)
    for rolle in ("prozess",):
        gesagt = []
        kand = es.kandidaten(rolle, (), melder=gesagt.append,
                             kandidaten_fn=lambda: [dict(k) for k in _BAU_LISTE])
        assert {k["model"] for k in kand} == {k["model"] for k in _BAU_LISTE}, (rolle, kand)
        assert not any(t.startswith(es.BAU_FREIGABE_MARKE) for t in gesagt), gesagt
    assert gelesen == [], "andere Rollen duerfen die Bau-Freigabe nicht einmal lesen"
    # Gegenprobe: dieselbe Naht leert den Bauer-Weg.
    assert es.kandidaten("bauer", (), melder=lambda _t: None,
                         kandidaten_fn=lambda: [dict(k) for k in _BAU_LISTE]) == []
    assert gelesen == [1]


def test_bau_freigabe_filter_laesst_reihenfolge_der_freigegebenen_unveraendert(monkeypatch):
    """(d) KEIN Vorzug (Hans-Entscheid 2026-08-28): die Reihenfolge unter den
    freigegebenen Modellen ist exakt die der ungefilterten Rang-Ordnung, nur ohne
    die Modelle ohne Freigabe — auch mit Kontingent-Sperre (`rang_gesperrt`
    bleibt am Eintrag, die Rotation `reihum` in build.py sieht dieselben Felder)."""
    alle_frei = {(k["cli"], k["model"]): {"bau"} for k in _BAU_LISTE}
    _bau_kunstwelt(monkeypatch, alle_frei)
    lauf = lambda: es.kandidaten(
        "bauer", (), melder=lambda _t: None,
        kandidaten_fn=lambda: [dict(k) for k in reversed(_BAU_LISTE)])
    voll = lauf()
    assert len(voll) == 4, voll

    teil = dict(alle_frei)
    teil[("opencode", "openai/bb-bau")] = {"pruefung"}          # mitten heraus
    _bau_frei(monkeypatch, teil)
    gefiltert = lauf()
    erwartet = [k for k in voll if k["model"] != "openai/bb-bau"]
    assert [k["model"] for k in gefiltert] == [k["model"] for k in erwartet]
    # Nicht nur die Namen: die Eintraege selbst sind feld-gleich (Rang-Felder,
    # Konto, Familie) — der Filter fasst die Ueberlebenden nicht an.
    assert gefiltert == erwartet


def test_bau_freigabe_praedikat_deckt_sich_mit_build():
    """#5536: ein Praedikat statt Gleichlauf zweier Definitionen.
    Alle Tokens einzeln/zusammen und leer/fehlend bleiben geprueft."""
    import build
    import modellkarte
    faelle = [frozenset()] + [frozenset({t}) for t in modellkarte._FREIGABEN]
    faelle.append(frozenset(modellkarte._FREIGABEN))
    for freigabe in faelle:
        assert es.hat_bau_freigabe(freigabe) == build.hat_bau_freigabe(freigabe), freigabe
    assert es.hat_bau_freigabe is build.hat_bau_freigabe is modellkarte.hat_bau_freigabe
    assert es.hat_bau_freigabe(None) is False
    assert build.hat_bau_freigabe([]) is False
    assert es.BAU_FREIGABEN <= modellkarte._FREIGABEN


def test_bau_freigabe_echte_handliste_luna_ist_kein_bau_ziel():
    """Nachstellung des NO-GO-Falls gegen die ECHTE Handliste (kein Mock der
    Karte): `openai/gpt-6-luna` steht in der Zugangsliste, traegt aber seit dem
    Hans-Entscheid 2026-12-01 nur `recon,routing` -> weder Bau-Ziel noch
    Pruefer. `openai/gpt-6.1-sol` (bau) bleibt Bau-Ziel."""
    liste = [{"cli": "opencode", "model": "openai/gpt-6-luna"},
             {"cli": "opencode", "model": "openai/gpt-6.1-sol"},
             {"cli": "claude", "model": "claude-sonnet-5-6"}]
    gesagt = []
    bauer = [k["model"] for k in es.kandidaten(
        "bauer", (), melder=gesagt.append,
        kandidaten_fn=lambda: [dict(k) for k in liste])]
    assert "openai/gpt-6-luna" not in bauer, bauer
    assert "openai/gpt-6.1-sol" in bauer, bauer
    assert any(t.startswith(es.BAU_FREIGABE_MARKE) and "gpt-6-luna" in t
               for t in gesagt), gesagt
    pruefer = [k["model"] for k in es.kandidaten(
        "pruefer", (), melder=gesagt.append,
        kandidaten_fn=lambda: [dict(k) for k in liste])]
    assert "openai/gpt-6-luna" not in pruefer, pruefer
    assert any(t.startswith(es.PRUEF_FREIGABE_MARKE) and "gpt-6-luna" in t
               for t in gesagt), gesagt


def test_bau_ex_envelope_ist_an_build_genagelt():
    import build
    assert es.BAU_EX_ENVELOPE == build.EX_ENVELOPE


def test_bau_ex_secret_ist_an_build_genagelt():
    """Ersatz-Pin (W-SPERRABRISS-E1B-C): die Exit-Zahl ist eine Wahrheit."""
    import build  # noqa: PLC0415 — Import hat Seiteneffekte, darum nur hier
    assert es.BAU_EX_SECRET == build.EX_SECRET


# --- #1528: Bau ohne Quittung / Bauer-Meldung --------------------------------
def test_bau_ergebnis_ohne_quittung_fehlende_felder_sind_false():
    assert es.bau_ergebnis_ohne_quittung({}) is False
    assert es.bau_ergebnis_ohne_quittung({"build_returncode": 3}) is False
    assert es.bau_ergebnis_ohne_quittung(
        {"build_returncode": 3, "bau_commits": 1}) is False
    assert es.bau_ergebnis_ohne_quittung(
        {"build_returncode": 3, "bau_commits_vor_runde": None, "bau_commits": 1}) is False


def test_bau_ergebnis_ohne_quittung_nur_bei_exit3_und_neuem_commit():
    basis = {"build_returncode": 3, "bau_commits_vor_runde": 0, "bau_commits": 1}
    assert es.bau_ergebnis_ohne_quittung(basis) is True
    assert es.bau_ergebnis_ohne_quittung(dict(basis, bau_commits=0)) is False
    assert es.bau_ergebnis_ohne_quittung(dict(basis, build_returncode=1)) is False


def test_classify_exit3_reihenfolge_meldung_dann_commit_dann_envelope():
    basis = _state(build_returncode=3, bau_commits_vor_runde=0, bau_commits=1)
    assert es.classify(basis, None, "test") is S.GRUEN
    assert es.classify(dict(basis, test_returncode=1), None, "test") is S.TEST_ROT
    assert es.classify(dict(basis, bau_meldung="x"), None, "test") is S.BAU_MELDUNG
    assert es.classify(dict(basis, bau_commits=0), None, "test") is S.BAU_ENVELOPE


def test_bau_abbruch_mit_ergebnis_ist_an_puls_genagelt():
    import adapter_puls
    assert es.BAU_ABBRUCH_MIT_ERGEBNIS == (adapter_puls.GRUND_STILL,)


@pytest.mark.parametrize("vor,jetzt,erwartet", [
    (0, 1, True), (2, 3, True), (2, 2, False), (2, 1, False),
    (None, 1, False), (True, 2, False), ("0", 1, False), (0, None, False),
])
def test_bau_ergebnis_trotz_stille_braucht_gemessenen_runden_commit(vor, jetzt, erwartet):
    state = dict(build_returncode=1, bau_adapter_abbruch="still",
                 bau_commits_vor_runde=vor, bau_commits=jetzt)
    assert es.bau_ergebnis_trotz_stille(state) is erwartet
    assert es.bau_ergebnis_vorhanden(state) is erwartet
    assert es.bau_ergebnis_ohne_quittung(state) is False


@pytest.mark.parametrize("grund", [None, "notbremse", "kreist", "claude_result_is_error"])
def test_bau_ergebnis_andere_abbrueche_zaehlen_nicht(grund):
    state = dict(build_returncode=1, bau_adapter_abbruch=grund,
                 bau_commits_vor_runde=0, bau_commits=1)
    assert es.bau_ergebnis_trotz_stille(state) is False
    assert es.bau_ergebnis_vorhanden(state) is False


def _verteiler_gestoert(finding):
    finding.update(adapter_exit=1, returncode=None, verdict=None,
                   abbruch_grund="auftragsliste_nicht_erreichbar")
    return finding


@pytest.mark.parametrize("station", ["gegencheck", "beispiel"])
def test_stoerung_im_zweiten_lauf_zaehlt_vorhandene_urteile(tmp_path, monkeypatch, station):
    """Fund 8: beide Urteile liegen ueber zwei Laeufe vor; die Stoerung blockt nicht."""
    monkeypatch.setattr(sys, "path", [str(Path(__file__).resolve().parent), *sys.path])
    import graph_prototype_w_graph2 as gp
    import test_graph_beispiel_kette as bk
    from test_graph_prototype_w_graph2 import (FakeCompletedProcess, _wb3_finding,
                                               _wb3_gc_stdout, _wb3_state)
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    if station == "beispiel":
        erster = {"rc": 1, "findings": [bk._finding("m1"),
                                        bk._finding("m2", ausgefallen=True)]}
        zweiter = {"rc": 1, "findings": [_verteiler_gestoert(bk._finding("m1")),
                                         bk._finding("m2")]}
        stubs = bk.Stubs(tmp_path, reports=[erster, zweiter])
        st, erg = bk._lauf(monkeypatch, tmp_path, stubs)
        assert stubs.arten.count("pruefer") == 2
        assert not erg.get("beispiel_block_grund"), erg.get("beispiel_block_grund")
        assert erg["beispiel_geprueft_von"] == 2
        return
    laeufe = [[_wb3_finding("m1", "GO"), _wb3_finding("m2", sauber=False)],
              [_verteiler_gestoert(_wb3_finding("m1")), _wb3_finding("m2", "GO")]]
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(cmd)
        return FakeCompletedProcess(1, _wb3_gc_stdout(laeufe[len(calls) - 1], "LAUF-FEHLER"))

    monkeypatch.setattr(gp.subprocess, "run", fake_run)
    out = gp.gegencheck_node(_wb3_state())
    assert len(calls) == 2
    assert not out.get("vorfeld_block_grund"), out.get("vorfeld_block_grund")
    assert not out.get("plan_gc_ausfall_vermerk"), json.dumps(out, default=str)[:600]


def test_no_go_bleibt_trotz_stoerung_wirksam(tmp_path, monkeypatch):
    """Machbarkeits-Pruefung: ein begruendetes NO-GO geht vor der Stoerung des Zweiten."""
    monkeypatch.setattr(sys, "path", [str(Path(__file__).resolve().parent), *sys.path])
    import graph_prototype_w_graph2 as gp
    import test_graph_beispiel_kette as bk
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    nogo = bk.NOGO_BLOCKER["findings"][0]
    report = {"rc": 1, "findings": [dict(nogo), _verteiler_gestoert(bk._finding("m2"))]}
    stubs = bk.Stubs(tmp_path, reports=[report])
    st, erg = bk._lauf(monkeypatch, tmp_path, stubs)
    grund = str(erg.get("beispiel_block_grund") or "")
    assert "Verteiler-Störung" not in grund, grund
    assert "Test prueft nichts" in json.dumps(erg, default=str, ensure_ascii=False)


@pytest.mark.parametrize("produktiv", [False, True])
def test_text_no_go_bleibt_im_plan_gegencheck_trotz_stoerung(tmp_path, monkeypatch, produktiv):
    """NO-GO nur im Rohtext geht vor der Stoerung, ohne als vollstaendig zu gelten."""
    monkeypatch.setattr(sys, "path", [str(Path(__file__).resolve().parent), *sys.path])
    import graph_prototype_w_graph2 as gp
    from test_graph_prototype_w_graph2 import (FakeCompletedProcess, _wb3_finding,
                                               _wb3_gc_stdout, _wb3_state)
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    erster = dict(_wb3_finding("m1", "NO-GO"), raw_output="Die Zusage in Satz 2 ist falsch.\nNO-GO")
    findings = [erster, _verteiler_gestoert(_wb3_finding("m2"))]
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: FakeCompletedProcess(
        1, _wb3_gc_stdout(findings, "LAUF-FEHLER")))
    state = _wb3_state()
    if produktiv:
        state = _wb3_state(produktiv=True, welle_id="ticket-9010")
        monkeypatch.setattr(gp, "_plan_pruefwert", lambda *a: ("fp", "", ""))
        monkeypatch.setattr(gp, "_pruef_kommentar_pflicht", lambda _s: False)
    out = gp.gegencheck_node(state)
    assert "Die Zusage in Satz 2 ist falsch." in str(out.get("plan_gc_router_urteil"))
    assert out["plan_gc_verdikte"] and not out.get("freigegebener_plan_fp")
    assert es.VERTEILER_STOERUNG_ANFANG in str(out.get("plan_gc_ausfall_vermerk"))
    assert "auftragsliste_nicht_erreichbar" in out["plan_gc_ausfall_vermerk"]
    state.update(out)
    if produktiv:
        meldung = out["freigabe_block_grund"]
        assert gp.route_nach_gegencheck(state) == gp.END
    else:
        assert gp.route_nach_gegencheck(state) == gp.ANTWORT_HALT_KNOTEN
        frage = gp._urteil_halt_frage(state)
        meldung = frage["frage"] + " ".join(frage["nogo_wortlaut"])
    assert es.VERTEILER_STOERUNG_ANFANG in meldung, meldung
    assert "Die Zusage in Satz 2 ist falsch." in meldung, meldung


@pytest.mark.parametrize("fall", ["findings", "durchsicht", "unbelegt", "echter_ausfall"])
def test_no_go_neben_stoerung_erreicht_den_nachbau(fall):
    """Exit 1 wegen Stoerung des Zweiten: das begruendete NO-GO des Ersten baut nach."""
    nogo = dict(cli="claude", model="m1", adapter_exit=0, returncode=0, verdict="NO-GO",
                einwaende=["Test prueft nichts"], bindend=True, raw_output="")
    zweiter = dict(cli="claude", model="m2", adapter_exit=1, returncode=None, verdict=None,
                   abbruch_grund="auftragsliste_nicht_erreichbar")
    report = {"exit_code": es.gegencheck.EX_RUN_ERROR, "findings": [nogo, zweiter]}
    if fall == "durchsicht":
        report.update(findings=[nogo], abbruch_grund="verteiler_abgebrochen")
    elif fall == "unbelegt":
        nogo.update(einwaende=[])
    elif fall == "echter_ausfall":
        report["findings"].append(dict(zweiter, abbruch_grund=None))
    ent = es.entscheide({"pruefen_returncode": report["exit_code"]}, report, "pruefung")
    if fall in ("findings", "durchsicht"):
        assert ent.situation == es.Situation.PRUEF_NO_GO, ent.grund
        assert not ent.abbruch and ent.ziel != "ende", ent.grund
    else:
        assert ent.situation != es.Situation.PRUEF_NO_GO, ent.grund
        assert ent.grund.startswith(es.VERTEILER_STOERUNG_ANFANG), ent.grund
