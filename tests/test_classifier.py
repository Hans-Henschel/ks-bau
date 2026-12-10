#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/classifier.py -- gemeinsamer Classifier (Ticket #1417, W-RG-6, Etappe E1).

Vom Nicht-Bauer VOR dem Bau gegen die Schnittstelle geschrieben
(plan/_runtime/1417/e1_schnittstelle.md; Beispiele 15, 16, 17 der Abnahme-Liste).
Geprueft wird Verhalten laut Schnittstelle. Backends werden nur per monkeypatch auf
classifier._jev_aufruf / classifier._cli_aufruf ersetzt: kein Netz, kein CLI-Lauf.

Lauffaehig:  python -m pytest tests/test_classifier.py -q
"""
from __future__ import annotations

import ast
import json
import os
import sys
import types

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "scripts"))

import jev_client  # noqa: E402

JEV = jev_client.DEFAULT_MODEL
CLI_MODELL = "agy/gemini-4-neon-high"


@pytest.fixture
def classifier():
    import classifier as modul
    return modul


def _frage(modul, abnehmer="zu_hans", frage_id="f1", werte=None, lage="Lage-Text"):
    if werte is None:
        werte = {"weiter": "kann ohne Hans weitergehen", "hans": "Hans muss entscheiden"}
    return modul.Frage(abnehmer=abnehmer, frage_id=frage_id, werte=werte, lage=lage)


def _wirft(exc):
    def _aufruf(frage, modell):
        raise exc
    return _aufruf


def _liefert(wert, sicherheit=0.9, version="v1"):
    def _aufruf(frage, modell):
        return (wert, sicherheit, version)
    return _aufruf


def _zeilen(pfad):
    text = pfad.read_text(encoding="utf-8")
    return [json.loads(z) for z in text.splitlines() if z.strip()]


# --- Beispiel 15: zwei Abnehmer, verschiedene Fragen, gleiche Form -----------------------------

def test_b15_zwei_abnehmer_gleiche_form_erlaubter_wert(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("weiter"))
    a1 = classifier.frage_stellen(_frage(classifier), JEV)
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("kleines_modell"))
    f2 = _frage(classifier, abnehmer="modellwahl", frage_id="m1",
                werte={"kleines_modell": "einfache Aufgabe", "grosses_modell": "schwere Aufgabe"})
    a2 = classifier.frage_stellen(f2, JEV)
    assert isinstance(a1, classifier.Antwort) and isinstance(a2, classifier.Antwort)
    assert (a1.abnehmer, a1.frage_id, a1.wert, a1.fehler) == ("zu_hans", "f1", "weiter", None)
    assert (a2.abnehmer, a2.frage_id, a2.wert, a2.fehler) == ("modellwahl", "m1", "kleines_modell", None)
    assert a1.modell == JEV and a2.modell == JEV


def test_b15_wert_ausserhalb_ist_ausfall_mit_abnehmer_und_modell_im_protokoll(classifier, monkeypatch, tmp_path):
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("irgendwas_anderes"))
    prot = tmp_path / "zu_hans.jsonl"
    a = classifier.frage_stellen(_frage(classifier), JEV, protokoll=prot)
    assert a.wert is None
    assert a.sicherheit is None
    assert a.fehler is not None and a.fehler.startswith("ausfall:")
    zeilen = _zeilen(prot)
    assert len(zeilen) == 1
    assert zeilen[0]["abnehmer"] == "zu_hans"
    assert zeilen[0]["modell"] == JEV
    assert zeilen[0]["wert"] is None
    assert zeilen[0]["fehler"].startswith("ausfall:")


def test_b15_wert_ausserhalb_gilt_auch_fuer_zweiten_abnehmer(classifier, monkeypatch, tmp_path):
    monkeypatch.setattr(classifier, "_cli_aufruf", _liefert("weiter"))  # fuer diese Frage nicht erlaubt
    f2 = _frage(classifier, abnehmer="modellwahl", frage_id="m1",
                werte={"kleines_modell": "einfach", "grosses_modell": "schwer"})
    prot = tmp_path / "modellwahl.jsonl"
    a = classifier.frage_stellen(f2, CLI_MODELL, protokoll=prot)
    assert a.wert is None and a.fehler.startswith("ausfall:")
    z = _zeilen(prot)[0]
    assert z["abnehmer"] == "modellwahl" and z["modell"] == CLI_MODELL


# --- Beispiel 16: Modell faellt aus -> Ausfall, keine Entscheidung, keine Ausnahme -------------

@pytest.mark.parametrize("exc", [
    RuntimeError("netz weg"),
    TimeoutError("zeitgrenze"),
    ValueError("keine JSON-Antwort"),
    KeyError("wert"),
])
def test_b16_backend_wirft_ist_ausfall_ohne_ausnahme(classifier, monkeypatch, exc):
    monkeypatch.setattr(classifier, "_jev_aufruf", _wirft(exc))
    a = classifier.frage_stellen(_frage(classifier), JEV)
    assert a.wert is None
    assert a.sicherheit is None
    assert a.fehler is not None and a.fehler.startswith("ausfall:")


def test_b16_jev_schluessel_fehlt_ist_ausfall(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_jev_aufruf", _wirft(jev_client.JevSchluesselFehlt("kein Schluessel")))
    a = classifier.frage_stellen(_frage(classifier), JEV)
    assert a.wert is None and a.fehler.startswith("ausfall:")


def test_b16_cli_backend_wirft_ist_ausfall(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_cli_aufruf", _wirft(RuntimeError("adapter run_status=fehler")))
    a = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    assert a.wert is None and a.sicherheit is None and a.fehler.startswith("ausfall:")
    assert a.modell == CLI_MODELL


def test_b16_ausfall_nennt_abnehmer_frage_modell(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_jev_aufruf", _wirft(RuntimeError("x")))
    a = classifier.frage_stellen(_frage(classifier, abnehmer="modellwahl", frage_id="m7"), JEV)
    assert (a.abnehmer, a.frage_id, a.modell) == ("modellwahl", "m7", JEV)
    assert a.latenz_s >= 0


def test_b16_jev_import_fehler_ist_ausfall_mit_protokoll(classifier, monkeypatch, tmp_path):
    # `import jev_client` scheitert (None in sys.modules -> ImportError): kein Wurf nach aussen.
    monkeypatch.setitem(sys.modules, "jev_client", None)
    prot = tmp_path / "p.jsonl"
    a = classifier.frage_stellen(_frage(classifier), "jev-1.13-free", protokoll=prot)
    assert a.wert is None
    assert a.fehler is not None and a.fehler.startswith("ausfall:")
    assert len(_zeilen(prot)) == 1


def test_cli_weg_haengt_nicht_am_jev_import(classifier, monkeypatch):
    # Der CLI-Weg braucht kein jev_client: ein fehlender Jev-Import darf ihn nicht treffen.
    monkeypatch.setitem(sys.modules, "jev_client", None)
    monkeypatch.setattr(classifier, "_cli_aufruf", _liefert("ja", 0.9, "v"))
    f = _frage(classifier, werte={"ja": "Ja-Fall", "nein": "Nein-Fall"})
    a = classifier.frage_stellen(f, CLI_MODELL)
    assert a.wert == "ja"
    assert a.fehler is None


def test_fehler_genau_dann_gesetzt_wenn_wert_none(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("hans", 0.7, "v9"))
    ok = classifier.frage_stellen(_frage(classifier), JEV)
    assert ok.wert == "hans" and ok.fehler is None and ok.version == "v9" and ok.sicherheit == 0.7
    monkeypatch.setattr(classifier, "_jev_aufruf", _wirft(RuntimeError("x")))
    aus = classifier.frage_stellen(_frage(classifier), JEV)
    assert aus.wert is None and aus.fehler is not None


# --- Backend-Zeile -----------------------------------------------------------------------------

def test_backend_zeile_jev_modell_ruft_nur_jev(classifier, monkeypatch):
    aufrufe = []

    def jev(frage, modell):
        aufrufe.append(("jev", modell))
        return ("weiter", 0.8, "v")

    def cli(frage, modell):
        aufrufe.append(("cli", modell))
        return ("weiter", 0.8, "v")

    monkeypatch.setattr(classifier, "_jev_aufruf", jev)
    monkeypatch.setattr(classifier, "_cli_aufruf", cli)
    classifier.frage_stellen(_frage(classifier), JEV)
    assert aufrufe == [("jev", JEV)]


def test_backend_zeile_agy_praefix_ruft_nur_cli(classifier, monkeypatch):
    aufrufe = []

    def jev(frage, modell):
        aufrufe.append(("jev", modell))
        return ("weiter", 0.8, "v")

    def cli(frage, modell):
        aufrufe.append(("cli", modell))
        return ("weiter", 0.8, "v")

    monkeypatch.setattr(classifier, "_jev_aufruf", jev)
    monkeypatch.setattr(classifier, "_cli_aufruf", cli)
    classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    assert aufrufe == [("cli", CLI_MODELL)]


def test_unbekanntes_modell_ist_ausfall_ohne_backend_aufruf(classifier, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(classifier, "_jev_aufruf", lambda f, m: aufrufe.append("jev") or ("weiter", 0.5, "v"))
    monkeypatch.setattr(classifier, "_cli_aufruf", lambda f, m: aufrufe.append("cli") or ("weiter", 0.5, "v"))
    a = classifier.frage_stellen(_frage(classifier), "gibt-es-nicht-1.0")
    assert a.wert is None and a.sicherheit is None
    assert a.fehler == "ausfall: unbekanntes modell"
    assert a.modell == "gibt-es-nicht-1.0"
    assert aufrufe == []


# --- Datenweg: Riegel --------------------------------------------------------------------------

@pytest.mark.parametrize("modell,backend", [(JEV, "_jev_aufruf"), (CLI_MODELL, "_cli_aufruf")])
def test_riegel_inhalt_treffer_sendet_nichts(classifier, monkeypatch, modell, backend):
    aufrufe = []
    monkeypatch.setattr(classifier, backend, lambda f, m: aufrufe.append(1) or ("weiter", 0.9, "v"))
    lage = "Bitte pruefen. " + "api" + "_key = " + "abcdef1234567890abcdef"
    a = classifier.frage_stellen(_frage(classifier, lage=lage), modell)
    assert aufrufe == []
    assert a.wert is None and a.sicherheit is None
    assert a.fehler == "ausfall: riegel_inhalt"


def test_riegel_inhalt_treffer_steht_im_protokoll(classifier, monkeypatch, tmp_path):
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("weiter"))
    prot = tmp_path / "p.jsonl"
    classifier.frage_stellen(_frage(classifier, lage="sk" + "-abcdefghijklmnop12345678"), JEV, protokoll=prot)
    z = _zeilen(prot)
    assert len(z) == 1 and z[0]["fehler"] == "ausfall: riegel_inhalt"


def test_riegel_greift_auch_im_kriterium_text(classifier, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(classifier, "_jev_aufruf", lambda f, m: aufrufe.append(1) or ("weiter", 0.9, "v"))
    werte = {"weiter": "ohne Hans", "hans": "Token " + "gh" + "p_abcdefghijklmnopqrstuvwxyz0123"}
    a = classifier.frage_stellen(_frage(classifier, werte=werte), JEV)
    assert aufrufe == [] and a.fehler == "ausfall: riegel_inhalt"


# --- Protokoll ---------------------------------------------------------------------------------

def test_protokoll_eine_zeile_je_aufruf_auch_bei_ausfall(classifier, monkeypatch, tmp_path):
    prot = tmp_path / "unter" / "x.jsonl"
    prot.parent.mkdir()
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("weiter", 0.6, "v2"))
    classifier.frage_stellen(_frage(classifier), JEV, protokoll=prot)
    monkeypatch.setattr(classifier, "_jev_aufruf", _wirft(RuntimeError("x")))
    classifier.frage_stellen(_frage(classifier, frage_id="f2"), JEV, protokoll=prot)
    classifier.frage_stellen(_frage(classifier, frage_id="f3"), "unbekannt", protokoll=prot)
    z = _zeilen(prot)
    assert len(z) == 3
    assert [x["frage_id"] for x in z] == ["f1", "f2", "f3"]
    assert z[0]["wert"] == "weiter" and z[0]["fehler"] is None and z[0]["version"] == "v2"
    assert z[1]["wert"] is None and z[2]["wert"] is None
    for x in z:
        assert set(x) >= {"abnehmer", "frage_id", "wert", "sicherheit", "modell", "version", "latenz_s", "fehler"}


def test_protokoll_zeile_entspricht_model_dump(classifier, monkeypatch, tmp_path):
    prot = tmp_path / "p.jsonl"
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("hans", 0.4, "vX"))
    a = classifier.frage_stellen(_frage(classifier), JEV, protokoll=prot)
    assert _zeilen(prot) == [json.loads(json.dumps(a.model_dump()))]


def test_protokoll_utf8_und_eine_zeile(classifier, monkeypatch, tmp_path):
    prot = tmp_path / "p.jsonl"
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("grün", 0.5, "v"))
    f = _frage(classifier, werte={"grün": "alles gut", "rot": "nicht gut"})
    classifier.frage_stellen(f, JEV, protokoll=prot)
    roh = prot.read_bytes().decode("utf-8")
    assert roh.endswith("\n") and roh.count("\n") == 1
    assert json.loads(roh)["wert"] == "grün"


def test_ohne_protokoll_wird_keine_datei_angelegt(classifier, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("weiter"))
    classifier.frage_stellen(_frage(classifier), JEV)
    assert list(tmp_path.iterdir()) == []


# --- Sicherheit --------------------------------------------------------------------------------

@pytest.mark.parametrize("roh", [1.5, -0.1, "hoch", None, float("nan")])
def test_sicherheit_ungueltig_wird_none_wert_bleibt(classifier, monkeypatch, roh):
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("weiter", roh))
    a = classifier.frage_stellen(_frage(classifier), JEV)
    assert a.sicherheit is None
    assert a.wert == "weiter" and a.fehler is None


@pytest.mark.parametrize("roh", [0, 0.0, 0.5, 1, 1.0])
def test_sicherheit_im_bereich_bleibt(classifier, monkeypatch, roh):
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("weiter", roh))
    a = classifier.frage_stellen(_frage(classifier), JEV)
    assert a.sicherheit == pytest.approx(float(roh))


# --- Frage-Validierung -------------------------------------------------------------------------

@pytest.mark.parametrize("werte", [{}, {"nur": "einer"}])
def test_frage_mit_weniger_als_zwei_werten_wirft_validation_error(classifier, werte):
    import pydantic
    with pytest.raises(pydantic.ValidationError):
        classifier.Frage(abnehmer="zu_hans", frage_id="f", werte=werte, lage="l")


# --- Beispiel 17: Kern kennt den Classifier nicht ----------------------------------------------

def _importierte_namen(pfad):
    with open(pfad, encoding="utf-8") as fh:
        baum = ast.parse(fh.read())
    namen = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            for a in knoten.names:
                namen.add(a.name.split(".")[0])
        elif isinstance(knoten, ast.ImportFrom):
            if knoten.module:
                namen.add(knoten.module.split(".")[0])
            for a in knoten.names:  # "from scripts import classifier"
                namen.add(a.name.split(".")[0])
    return namen


def test_b17_einordnung_importiert_weder_classifier_noch_modell_wege():
    pfad = os.path.join(_REPO_ROOT, "scripts", "einordnung.py")
    namen = _importierte_namen(pfad)
    for verboten in ("classifier", "jev_client", "cli_adapter", "subprocess"):
        assert verboten not in namen, "scripts/einordnung.py importiert %s" % verboten


# --- SYS-WORKER-01 W2-E2b (#1845): Pruefpunkt + Beleg, CLI-Oeffnung, robustes Auslesen ---------
# Beispiel 41: (a) 3- und 4-Element-Rueckgabe, (b) Felder kommen an / fehlen = None, (c) Jev-Weg
# liefert beide None, (d) geschweifte Klammern im Beleg, (d2) Vorsatz bestimmt --cli, (e) Bestand
# bleibt gruen, keine Modul-Variable fuer die Durchreichung.

class _Lauf:
    def __init__(self, raw, rc=0, status="ok"):
        self.stdout = json.dumps({"raw_output": raw, "meta": {"run_status": status}})
        self.returncode = rc
        self.stderr = ""


def _adapter_faelschen(monkeypatch, classifier, raw, rc=0, status="ok"):
    """Ersetzt nur den Prozess-Start des Adapters; gibt die Liste der argv-Aufrufe zurueck."""
    aufrufe = []

    def run(argv, **kw):
        aufrufe.append(list(argv))
        return _Lauf(raw, rc, status)

    # Nur der Name `subprocess` im Classifier wird ersetzt (nicht das echte Modul: cli_adapter braucht es).
    monkeypatch.setattr(classifier, "subprocess", types.SimpleNamespace(run=run))
    return aufrufe


def test_b41a_rueckgabe_mit_drei_und_vier_elementen_wird_angenommen(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_cli_aufruf", lambda f, m: ("weiter", 0.8, "v"))
    a3 = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    monkeypatch.setattr(classifier, "_cli_aufruf",
                        lambda f, m: ("weiter", 0.8, "v", {"pruefpunkt": "S1", "beleg": "Text"}))
    a4 = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    assert a3.wert == a4.wert == "weiter" and a3.fehler is None and a4.fehler is None
    assert (a3.pruefpunkt, a3.beleg) == (None, None)
    assert (a4.pruefpunkt, a4.beleg) == ("S1", "Text")


def test_b41b_felder_fehlen_im_json_dann_none(classifier, monkeypatch):
    _adapter_faelschen(monkeypatch, classifier, '{"wert": "weiter", "sicherheit": 0.9}')
    a = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    assert a.wert == "weiter" and a.fehler is None
    assert a.pruefpunkt is None and a.beleg is None
    assert a.version == "agy-cli"


def test_b41b_felder_kommen_an(classifier, monkeypatch):
    _adapter_faelschen(monkeypatch, classifier,
                       '{"wert": "hans", "sicherheit": 0.7, "pruefpunkt": "S2", "beleg": "Wartet auf Hans: X"}')
    a = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    assert (a.wert, a.pruefpunkt, a.beleg) == ("hans", "S2", "Wartet auf Hans: X")


def test_b41b_nicht_text_felder_werden_none(classifier, monkeypatch):
    _adapter_faelschen(monkeypatch, classifier,
                       '{"wert": "hans", "sicherheit": 0.7, "pruefpunkt": 3, "beleg": ["x"]}')
    a = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    assert a.wert == "hans" and a.pruefpunkt is None and a.beleg is None


def test_b41c_jev_weg_liefert_beide_felder_none(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_jev_aufruf", _liefert("weiter", 0.9, "v"))
    a = classifier.frage_stellen(_frage(classifier), JEV)
    assert a.wert == "weiter" and a.pruefpunkt is None and a.beleg is None


def test_b41d_geschweifte_klammern_im_beleg_brechen_das_auslesen_nicht(classifier, monkeypatch):
    raw = 'Hier die Antwort:\n```json\n{"wert": "hans", "sicherheit": 0.8, "pruefpunkt": "S3", "beleg": "Als Naechstes: {a} und {b}"}\n```'
    _adapter_faelschen(monkeypatch, classifier, raw)
    a = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    assert a.fehler is None and a.wert == "hans" and a.beleg == "Als Naechstes: {a} und {b}"


def test_b41d_kaputtes_json_ist_ausfall_nie_falsches_urteil(classifier, monkeypatch):
    for roh in ('{"wert": "hans", "beleg": "offen', "kein json", '{"sicherheit": 0.5}', ""):
        _adapter_faelschen(monkeypatch, classifier, roh)
        a = classifier.frage_stellen(_frage(classifier), CLI_MODELL)
        assert a.wert is None and a.fehler and a.fehler.startswith("ausfall:")


def test_b41d2_vorsatz_agy_ruft_cli_agy_mit_vollem_modellnamen(classifier, monkeypatch):
    aufrufe = _adapter_faelschen(monkeypatch, classifier, '{"wert": "weiter", "sicherheit": 1}')
    classifier.frage_stellen(_frage(classifier), CLI_MODELL)
    argv = aufrufe[0]
    assert argv[argv.index("--cli") + 1] == "agy"
    assert argv[argv.index("--model") + 1] == CLI_MODELL      # agy: der Adapter schneidet `agy/` selbst ab


@pytest.mark.parametrize("cli,modell,adapter_modell", [
    ("agy", "agy/modell-a", "agy/modell-a"),
    ("claude", "claude/modell-b", "modell-b"),
    ("opencode", "opencode/provider/modell-c", "provider/modell-c"),
    ("pi", "pi/provider/modell-d", "provider/modell-d"),
])
def test_b41d2_jede_adapter_cli_geht_durch(classifier, monkeypatch, cli, modell, adapter_modell):
    import cli_adapter
    assert cli in cli_adapter.CLIS
    aufrufe = _adapter_faelschen(monkeypatch, classifier, '{"wert": "weiter", "sicherheit": 1}')
    a = classifier.frage_stellen(_frage(classifier), modell)
    assert a.fehler is None and a.wert == "weiter" and a.version == "%s-cli" % cli
    argv = aufrufe[0]
    assert argv[argv.index("--cli") + 1] == cli and argv[argv.index("--model") + 1] == adapter_modell
    # Werkzeug-Sperre wie im Starter: nur claude bekommt `--claude-werkzeuge ""`
    assert ("--claude-werkzeuge" in argv) == (cli == "claude")
    if cli == "claude":
        assert argv[argv.index("--claude-werkzeuge") + 1] == ""


def test_b41d2_cli_antwortet_nicht_im_json_format_ist_ausfall(classifier, monkeypatch):
    _adapter_faelschen(monkeypatch, classifier, "Ich antworte frei ohne JSON.")
    a = classifier.frage_stellen(_frage(classifier), "opencode/provider/modell-c")
    assert a.wert is None and a.fehler.startswith("ausfall:")


@pytest.mark.parametrize("modell", ["fremd/x", "gibt-es-nicht"])
def test_b41d2_vorsatz_ausserhalb_des_adapters_ist_unbekanntes_modell(classifier, monkeypatch, modell):
    aufrufe = _adapter_faelschen(monkeypatch, classifier, '{"wert": "weiter", "sicherheit": 1}')
    a = classifier.frage_stellen(_frage(classifier), modell)
    assert a.wert is None and a.fehler == "ausfall: unbekanntes modell"
    assert aufrufe == []


def test_b41e_prompt_fordert_die_zusatzfelder_an(classifier):
    p = classifier._cli_prompt(_frage(classifier))
    assert '"pruefpunkt"' in p and '"beleg"' in p and "Keine Werkzeuge" in p


def test_b41e_keine_modul_variable_fuer_die_durchreichung(classifier):
    assert not hasattr(classifier, "_EXTRA")


def test_adapter_umschlag_ganze_stdout(classifier):
    umschlag = {"cli": "opencode", "model": "m", "raw_output": "x", "meta": {"run_status": "ok"}}
    text = json.dumps(umschlag, ensure_ascii=False)
    assert classifier._adapter_umschlag(text, 0, "") == umschlag


def test_adapter_umschlag_vertraegt_rauschen_vor_dem_umschlag(classifier):
    """Toleranz wie worker_start._adapter_json: die letzte {`-Zeile gewinnt."""
    umschlag = {"cli": "opencode", "model": "m", "raw_output": "x", "meta": {"run_status": "ok"}}
    text = "[eskalation] Hinweis\n" + json.dumps(umschlag, ensure_ascii=False)
    assert classifier._adapter_umschlag(text, 0, "") == umschlag


def test_adapter_umschlag_ohne_json_nennt_beleg(classifier, monkeypatch):
    monkeypatch.setattr(classifier, "_text_schwaerzen", lambda text: text)
    with pytest.raises(ValueError) as exc:
        classifier._adapter_umschlag("", 1, "FEHLER: alles kaputt")
    meldung = str(exc.value)
    assert "keine JSON-Antwort des Adapters" in meldung
    assert "Exit 1" in meldung and "FEHLER: alles kaputt" in meldung


def test_adapter_umschlag_kein_dict_oder_ohne_meta_gilt_nicht(classifier):
    with pytest.raises(ValueError, match="keine JSON-Antwort des Adapters"):
        classifier._adapter_umschlag(json.dumps([1, 2]), 0, "")
    with pytest.raises(ValueError, match="keine JSON-Antwort des Adapters"):
        classifier._adapter_umschlag(json.dumps({"wert": 1}), 0, "")


def test_cli_aufruf_laeuft_in_der_repo_wurzel(classifier, monkeypatch):
    """#3028 Runde 2: der Classifier ist nicht mehr der einzige Aufrufer aus
    einem Fremd-Ordner; gemessen ging der Umschlag aus der Repo-Wurzel verloren."""
    from pathlib import Path
    gesehen = {}

    class Ergebnis:
        returncode, stdout, stderr = 0, json.dumps(
            {"cli": "opencode", "model": "m", "raw_output":
             '{"wert": "weiter", "sicherheit": 0.9}', "meta": {"run_status": "ok"}}), ""

    def run(argv, capture_output, text, encoding, cwd, errors, **_kw):
        gesehen["cwd"] = cwd
        gesehen["errors"] = errors
        return Ergebnis()

    monkeypatch.setattr(classifier.subprocess, "run", run)
    monkeypatch.setattr("cli_adapter.papier_stoff", lambda pfad: None)
    frage = _frage(classifier, abnehmer="worker", frage_id="vorschlag_1_oeffnen",
                   werte={"weiter": "k", "hans": "h"})
    wert, sicherheit, version, extra = classifier._cli_aufruf(
        frage, CLI_MODELL.replace("agy", "opencode"))
    assert wert == "weiter" and version == "opencode-cli"
    assert gesehen["cwd"] == str(Path(classifier.__file__).resolve().parent.parent)
    assert gesehen["errors"] == "replace"


def test_adapter_fehler_schwaerzt_vor_kuerzung(classifier):
    geheimnis = "sk-" + "ant-" + "abcdEFGH1234abcdEFGH1234"
    text = "x" * 190 + " " + geheimnis
    with pytest.raises(ValueError) as exc:
        classifier._adapter_umschlag(text, 1, text)
    assert geheimnis[:9] not in str(exc.value)


def test_cli_fehler_schwaerzt_stderr_vor_kuerzung(classifier, monkeypatch):
    geheimnis = "sk-" + "ant-" + "abcdEFGH1234abcdEFGH1234"
    class Ergebnis:
        returncode = 1
        stdout = json.dumps({"meta": {"run_status": "fehler"}})
        stderr = "x" * 150 + " " + geheimnis
    monkeypatch.setattr(classifier.subprocess, "run", lambda *a, **kw: Ergebnis())
    monkeypatch.setattr("cli_adapter.papier_stoff", lambda pfad: None)
    with pytest.raises(RuntimeError) as exc:
        classifier._cli_aufruf(_frage(classifier), CLI_MODELL)
    assert geheimnis[:9] not in str(exc.value)

# Ticket #3126 E5: die agy-Parametrisierungen von Gemini 3.8 Flash sind entfernt (Gemini 3.8 Flash ausgetragen, Hans 2026-12-04).
