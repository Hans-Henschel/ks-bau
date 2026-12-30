"""W-MW-4a: Freigabe und lesende Wahl, ohne Netz oder Modellstart.

Verify RED: fehlende Rollen-Zuordnung laesst go_sichtung ohne Pruef-Regel.
V5: Parallelprobe mit hoechstens vier unabhaengigen Dateien statt xdist;
der Auftrag begrenzt Rechnerlast und verlangt diese Versandform.
"""
from datetime import datetime, timezone
import json
import re

import pytest
import cli_adapter
import eskalation as es
import gegencheck as gc
import kontingent_stand as ks
import modellkarte as mk
import model_registry as mr
import pruefer_rotation as pr


@pytest.fixture
def welt(monkeypatch, tmp_path):
    paare = [("pi", "openai/a"), ("opencode", "deepseek/b"),
             ("claude", "claude-test-c"), ("opencode", "openai/ohne")]
    karte = {p: dict(freigabe=frozenset({"bau", "pruefung", "routing", "recon"}),
                     basismodell=p[1], rang=1, einsatz=None, abgestellt=False)
             for p in paare}
    karte[paare[-1]]["freigabe"] = frozenset()
    # Absichtlich verschiedene Kategorien, damit die freie Ordnung feststeht.
    for paar, rang in zip(paare, (2, 1, 0, 2)):
        karte[paar]["rang"] = rang
    familie = {p[1]: f for p, f in zip(paare, ("openai", "deepseek", "anthropic", "openai"))}
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {p: u["freigabe"] for p, u in karte.items()})
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    monkeypatch.setattr(gc, "familie", lambda m: familie.get(m))
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: "konto-" + cli)
    monkeypatch.setattr(gc, "treue_faehig", lambda *a: (True, "gemessen"))
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: karte)
    pfad = tmp_path / "rotation.json"
    monkeypatch.setattr(pr, "speicher_pfad", lambda: str(pfad))
    monkeypatch.setattr(mr, "alle_kandidaten",
                        lambda: [dict(cli=c, model=m) for c, m in paare])
    monkeypatch.setattr(mr, "hersteller", lambda m: (familie.get(m), "Testkarte"))
    monkeypatch.setattr(ks, "lies", lambda **kw: pytest.fail("Kein externer Leser in waehle"))
    return paare, karte, pfad


def test_rollen_tabelle_vollstaendig():
    # getattr macht die fehlende Regel zum fachlichen Assert, nicht Importfehler.
    regeln = getattr(mk, "LAUF_ROLLEN_FREIGABEN", {})
    assert set(regeln) == set(cli_adapter.TRACE_LAUF_ROLLEN)
    assert regeln["go_sichtung"] == frozenset({"pruefung"})
    assert es.ROLLEN_FREIGABEN == regeln


@pytest.mark.parametrize("rolle", cli_adapter.TRACE_LAUF_ROLLEN)
def test_rolle_ohne_freigabe_abgelehnt(welt, rolle):
    paare, karte, _ = welt
    c, m = paare[-1]
    urteil = mk.darf_starten(rolle, c, m)
    assert urteil.erlaubt is False
    assert rolle in urteil.meldung and m in urteil.meldung
    assert "freigegebene Modelle:" in urteil.meldung
    assert all(karte[p]["freigabe"] & mk.LAUF_ROLLEN_FREIGABEN[rolle]
               for p in urteil.freigegebene)
    assert (c, m) not in urteil.freigegebene


def test_go_sichtung_braucht_pruefung(welt):
    paare, karte, _ = welt
    c, m = paare[0]
    karte[(c, m)]["freigabe"] = {"routing"}
    assert not mk.darf_starten("go_sichtung", c, m).erlaubt
    karte[(c, m)]["freigabe"] = {"pruefung"}
    assert mk.darf_starten("go_sichtung", c, m).erlaubt


def test_code_review_nur_mit_merkmal(welt):
    paare, karte, _ = welt
    c, m = paare[2]
    karte[(c, m)]["freigabe"] = {"code-review"}
    assert not mk.darf_starten("pruefer-audit", c, m).erlaubt
    assert mk.darf_starten("pruefer-audit", c, m, claude_code_review=True).erlaubt
    assert not mk.darf_starten("pruefer-plan", c, m, claude_code_review=True).erlaubt
    assert not mk.darf_starten("pruefer-audit", *paare[0], claude_code_review=True).erlaubt


def test_ausnahme_nie_in_pruef_rolle(welt):
    paare, _, _ = welt
    c, m = paare[-1]
    for grund in ("", " ", "Messung ohne Lauf-Freigabe"):
        for rolle, tokens in mk.LAUF_ROLLEN_FREIGABEN.items():
            urteil = mk.darf_starten(rolle, c, m, freigabe_ausnahme=grund)
            if tokens == frozenset({"pruefung"}) or not grund.strip():
                assert not urteil.erlaubt, (rolle, grund)
    urteil = mk.darf_starten("messung", c, m, freigabe_ausnahme="Vergleich fuer Messung")
    assert urteil.erlaubt and "FREIGABE-AUSNAHME: Vergleich fuer Messung" in urteil.meldung
    assert m in urteil.meldung


def test_kurzname_wird_vor_erlaubnis_aufgeloest(welt):
    paare, karte, _ = welt
    c, m = paare[2]
    karte[("claude", "haiku")] = dict(karte[(c, m)], freigabe=frozenset())
    urteil = mk.darf_starten("worker", "claude", "haiku")
    assert urteil.erlaubt and urteil.model == m


@pytest.mark.parametrize("achse", ("konto", "alte-familie"))
def test_waehle_nur_lesend(welt, achse):
    paare, _, pfad = welt
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=achse,
        zuletzt={"bauer": [pr.schluessel(*paare[0])]},
        gesperrt={"konto-pi": dict(bis=4102444800, grund="Test", beleg="Test")})), encoding="utf-8")
    vorher = pfad.read_bytes()
    dateien = set(pfad.parent.iterdir())
    wahl = es.waehle("bauer", rotation_pfad=pfad,
                      zuletzt=pr.lies(pfad)["bauer"])
    assert wahl.model is not None
    assert pfad.read_bytes() == vorher
    assert set(pfad.parent.iterdir()) == dateien


@pytest.mark.parametrize("lage", ("registry-leer", "karte-unlesbar"))
def test_leere_menge_ohne_ersatz(welt, monkeypatch, capsys, lage):
    if lage == "registry-leer":
        monkeypatch.setattr(mr, "alle_kandidaten", lambda: [])
    else:
        def kaputt():
            raise mk.ModellkarteError("defekte Testkarte")
        monkeypatch.setattr(mk, "kategorie_quelle", kaputt)
    wahl = es.waehle("worker")
    assert wahl.cli is wahl.model is wahl.startname is None
    assert wahl.grund and wahl.kontingent_bis is None
    assert ("unlesbar" if lage == "karte-unlesbar" else "Zugangsliste") in capsys.readouterr().err


def test_grund_hat_eine_feste_form(welt):
    wahl = es.waehle("worker")
    erwartet = (r"Wahl worker: .+/.+ · Konto .+ · Denkstufe Vorgabe · weil routing, "
                r"Platz 1 von \d+, \d+ übersprungen \(.+\)")
    assert re.fullmatch(erwartet, wahl.grund)
    assert wahl.grund == mk.wahl_grund("worker", wahl.cli, wahl.model, wahl.konto,
        wahl.denkstufe, freigabe="routing", platz=1, gesamt=3,
        ausgeschlossen=wahl.ausgeschlossen)


def test_dauerhaft_ignoriert_stand_und_merker(welt, monkeypatch):
    paare, _, pfad = welt
    normal = es.waehle("worker", dauerhaft=True)
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=pr.ACHSE_KONTO,
        zuletzt={}, gesperrt={"konto-pi": dict(bis=4102444800)})), encoding="utf-8")
    monkeypatch.setattr(ks, "bewerte", lambda *a: pytest.fail("dauerhaft liest keinen Stand"))
    jetzt = es.waehle("worker", dauerhaft=True, kontingent={"lesbar": True},
                       rotation_pfad=pfad)
    assert jetzt == normal
    assert (jetzt.cli, jetzt.model) == paare[0]


def test_kandidaten_genau_einmal(welt, monkeypatch):
    original = es.kandidaten
    aufrufe = []
    def zaehlen(*a, **kw):
        aufrufe.append(a)
        return original(*a, **kw)
    monkeypatch.setattr(es, "kandidaten", zaehlen)
    assert es.waehle("bauer").model
    assert len(aufrufe) == 1


def test_wunsch_ohne_erlaubnis_wird_nicht_ersetzt(welt):
    paare, _, _ = welt
    wahl = es.waehle("bauer", wunsch=paare[-1])
    assert wahl.model is None and "wird nicht ersetzt" in wahl.grund
    assert any("Freigabe" in grund for _, _, grund in wahl.ausgeschlossen)


def test_filter_familie_basis_konto_und_benutzt(welt):
    paare, karte, _ = welt
    karte[paare[1]]["basismodell"] = karte[paare[0]]["basismodell"]
    wahl = es.waehle("pruefer", bau_modell=paare[0][1])
    assert (wahl.cli, wahl.model) == paare[2]
    assert es.waehle("worker", ausschluss_familien=("anthropic",),
        gesperrte_konten=("konto-pi",), konten_hart=True,
        benutzt=(paare[1],)).model is None
    assert es.waehle("worker", gesperrte_konten=("konto-pi",)).cli == "opencode"
    assert es.waehle("worker", bevorzugte_cli_nicht="pi").cli == "opencode"
    assert es.waehle("worker", erlaubte_programme=("claude",),
                      zusaetzliche_freigabe="code-review").model is None


def test_kontingent_bis_nur_fuer_zulaessige(welt, monkeypatch):
    bis = datetime(2030, 1, 1, tzinfo=timezone.utc)
    def bewerten(stand, cli, model, kto):
        return dict(status="leer", bis=bis.isoformat(), konto=kto, quelle="Test",
                    stand=bis.isoformat(), hinten=False)
    monkeypatch.setattr(ks, "bewerte", bewerten)
    wahl = es.waehle("worker", kontingent={"lesbar": True})
    assert wahl.model is None and wahl.kontingent_bis == bis
    assert es.waehle("worker", kontingent={"lesbar": True},
                      erlaubte_programme=()).kontingent_bis is None


def test_pruef_denkstufe_und_beleg(welt):
    wahl = es.waehle("go_nachpruefung", pruef_art="go_nachpruefung")
    assert wahl.denkstufe == es.regel_denkstufe(wahl.cli, wahl.model)
    assert es.waehle("bauer").denkstufe is None
    wahl = es.waehle("pruefer", pruef_art="plan", freigabe_fn=lambda *a: (False, "Beleg fehlt"))
    assert wahl.model is None
    assert any(grund == "Beleg fehlt" for _, _, grund in wahl.ausgeschlossen)
