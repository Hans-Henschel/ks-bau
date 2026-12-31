"""#3299: echte Datei-/Auswahl-Kette, nur tmp_path, keine Modelle/Registry.

Laufzeit wird beim Verifikationslauf gemessen; kein Zeitlimit fuer den Leser.
"""
import functools
import hashlib
import importlib
import json
from pathlib import Path

import pytest

from _ort_hilfe import ohne_orte


def ziffer(daten):
    text = json.dumps({k: v for k, v in daten.items() if k != "pruefziffer"},
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:12]


@pytest.mark.parametrize("erlaubt", [True, False])
@pytest.mark.parametrize("override", [True, False])
def test_beleg_quelle_durch_wahl_override_und_paarschloss(tmp_path, erlaubt, override):
    """Explizite Karten-/Beleg-Injektion bleibt durch die ganze Wahl gekoppelt.

    #3299 CI-Wurzel-Fix: eingespeiste Karte OHNE Beleg-Quelle ist die
    Systemgrenze (kein Filter); die Gegenprobe des scharfen Standard-Pfads
    steht in `test_standard_pfad_filtert_eingespeiste_karte_ohne_beleg_quelle_nicht`.
    """
    import gegencheck as gc

    slot = ("opencode", "openai/gpt-6.1-sol")
    basis = "Fixture ohne produktiven Beleg"
    karte = {slot: {"basismodell": basis, "freigabe": {"pruefung"}}}
    gelesen = []

    def beleg(name, art):
        gelesen.append((name, art))
        return erlaubt, "" if erlaubt else "Fixture-Beleg ungueltig"

    paar, _, _ = gc.waehle_pairing(
        "claude", pruefer_override={0: slot} if override else None,
        kandidaten_fn=lambda: [{"cli": slot[0], "model": slot[1]}],
        karte_fn=lambda: karte, freigabe_fn=beleg,
        pruef_art="plan", pruef_stufe="leicht",
        sortier_fn=lambda k: k, reserve_fn=list,
        rotation_pfad=str(tmp_path / "rotation.json"), melder=lambda _: None)
    assert paar == ([slot] if erlaubt else [])
    # Kandidaten, Override (falls gesetzt) und finales Schloss lesen dieselbe Quelle.
    if erlaubt:
        assert len(gelesen) == (3 if override else 2)
    assert gelesen and set(gelesen) == {(basis, "plan")}
    assert gc.assert_pairing_fremd(
        "claude", [slot], karte_fn=lambda: karte, freigabe_fn=beleg,
        pruef_art="plan", pruef_stufe="leicht")[0] is erlaubt
    # Eingespeiste Karte ohne Beleg-Quelle: die Karte ist die Systemgrenze (#3299).
    assert gc.assert_pairing_fremd(
        "claude", [slot], karte_fn=lambda: karte,
        pruef_art="plan", pruef_stufe="leicht")[0] is True


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    pf = importlib.import_module("pruef_freigabe")
    gc = importlib.import_module("gegencheck")
    es = importlib.import_module("eskalation")
    pr = importlib.import_module("pruefer_rotation")
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    # Karte und Belege sind Werkzeug-Daten (Quelle: modellkarte): die Test-Welt als Werkzeug-Ort einhaengen.
    mk = importlib.import_module("modellkarte")
    monkeypatch.setattr(mk, "_REPO_ROOT", str(tmp_path))
    monkeypatch.setattr(mk, "_REFERENZ_PFAD", str(tmp_path / pf.KARTE))

    class Welt:
        basis = "GPT-6 Luna"
        modell = "openai/gpt-6-luna"

        def bestand(self, modelle):
            daten = {"stichtag": "2026-12-02", "basismodelle": sorted(modelle)}
            daten["pruefziffer"] = ziffer(daten)
            self.bestand_daten = daten
            pfad = tmp_path / pf.BESTAND
            pfad.parent.mkdir(parents=True, exist_ok=True)
            pfad.write_text("## Bestand am Stichtag\n\n```json\n" + json.dumps(daten)
                            + "\n```\n", encoding="utf-8")
            return pfad

        def karte(self, verweis, *, basis=None):
            self.basis = basis or self.basis
            text = "historische Ableitung"
            if verweis is not None:
                text += " Freigabe-Verweis: " + verweis
            pfad = tmp_path / pf.KARTE
            pfad.parent.mkdir(parents=True, exist_ok=True)
            pfad.write_text("| basismodell | hersteller | beleg/ableitung | freigabe |\n"
                            "|---|---|---|---|\n"
                            f"| {self.basis} | openai | {text} | pruefung |\n\n"
                            "| cli | model | basismodell |\n|---|---|---|\n"
                            f"| opencode | {self.modell} | {self.basis} |\n"
                            "| opencode | fremdes-modell | Anderes Basismodell |\n", encoding="utf-8")
            self.auswahlkarte = {("opencode", self.modell): {
                "basismodell": self.basis, "freigabe": {"pruefung"}}}
            return pfad

        def mess(self, arten=None, urteil="freigabereif", modell=None):
            daten = {"modell": modell if modell is not None else self.modell,
                     "pruef_arten": arten if arten is not None else ["plan", "audit"],
                     "urteil": urteil}
            daten["pruefziffer"] = ziffer(daten)
            pfad = tmp_path / "mess.json"
            pfad.write_text(json.dumps(daten), encoding="utf-8")
            return pfad

        def wahl(self, art="plan"):
            meldungen = []
            kandidaten = gc.kandidaten_pruefer(
                "claude", kandidaten_fn=lambda: [{"cli": "opencode", "model": self.modell}],
                karte_fn=lambda: self.auswahlkarte, sortier_fn=lambda k: k,
                rotation_pfad=str(tmp_path / "rotation.json"),
                melder=meldungen.append, pruef_art=art, freigabe_fn=pf.freigabe_gueltig)
            return kandidaten, "\n".join(meldungen)

    w = Welt()
    w.pf, w.gc, w.es = pf, gc, es
    w.root = tmp_path
    w.bestand([w.basis])
    return w


def test_a3_ohne_verweis_waechter_und_echte_wahl(welt):
    welt.karte(None)
    assert welt.wahl()[0] == []
    assert "Prüf-Freigabe ohne Beleg" in welt.wahl()[1]
    assert any(b["severity"] == "🔴" and "ohne Beleg" in b["text"] for b in welt.pf.waechter())


@pytest.mark.parametrize("form", ["Hans-Wort: 2026-12-02", "Bestand Hans 2026-12-02"])
def test_neuaufnahme_falsche_verweisform_abgelehnt(welt, form):
    welt.bestand([])
    welt.karte("plan,audit: " + form)
    ok, grund = welt.pf.freigabe_gueltig(welt.basis, "plan")
    assert not ok and "Neuaufnahme ohne Mess-Beleg" in grund
    assert not welt.wahl()[0]
    assert "Neuaufnahme ohne Mess-Beleg" in welt.pf.waechter()[0]["text"]


def test_neuaufnahme_hans_wort_wahl_und_hygiene_gelb(welt):
    welt.bestand([])
    welt.karte("plan,audit: Hans-Wort 2026-12-03")
    for art in ("plan", "audit"):
        ok, grund = welt.pf.freigabe_gueltig(welt.basis, art)
        assert ok and "Neuaufnahme per Hans-Wort, ohne Messung" in grund
        kandidaten, meldung = welt.wahl(art)
        assert len(kandidaten) == 1
        assert "Neuaufnahme per Hans-Wort, ohne Messung" in meldung
    assert not welt.wahl("treue")[0]
    befunde = welt.pf.waechter()
    assert len(befunde) == 1 and befunde[0]["severity"] == "🟡"
    assert welt.basis in befunde[0]["text"]
    assert "audit,plan" in befunde[0]["text"]
    hc = importlib.import_module("hygiene_checks")
    lines, befunde, fehler = hc._run_hygiene(str(welt.root), check_ids=[27])
    assert not fehler
    assert befunde and all(b["severity"] == "🟡" for b in befunde)
    assert "🟡" in lines[0] and all("🔴" not in line for line in lines)
    assert any("Neuaufnahme per Hans-Wort, ohne Messung" in line for line in lines)
    welt.mess()
    welt.karte("plan,audit: Mess-Beleg mess.json")
    assert welt.pf.waechter() == []
    assert len(welt.wahl("plan")[0]) == 1


def test_hans_wort_bei_bestand_ist_rot_und_nicht_waehlbar(welt):
    welt.karte("plan: Hans-Wort 2026-12-03")
    assert not welt.pf.freigabe_gueltig(welt.basis, "plan")[0]
    assert not welt.wahl()[0]
    befund = welt.pf.waechter()[0]
    assert befund["severity"] == "🔴"
    assert "Bestand nutzt Bestand Hans" in befund["text"]


def test_hans_wort_und_messbeleg_gleiche_art_ist_doppelt(welt):
    welt.bestand([])
    welt.mess()
    welt.karte("plan: Hans-Wort 2026-12-03 · plan,audit: Mess-Beleg mess.json")
    assert not welt.wahl()[0]
    befund = welt.pf.waechter()[0]
    assert befund["severity"] == "🔴" and "doppelt" in befund["text"]


@pytest.mark.parametrize("datum", ["2026-02-30", "2026-13-01", "2026-1-01"])
def test_hans_wort_ungueltiges_datum_fail_closed(welt, datum):
    welt.bestand([])
    welt.karte("plan: Hans-Wort " + datum)
    assert not welt.wahl()[0]
    assert welt.pf.waechter()[0]["severity"] == "🔴"


def test_manipulierte_zahl_pruefziffer_und_wahl_fail_closed(welt):
    pfad = welt.mess()
    welt.karte("plan,audit: Mess-Beleg mess.json")
    assert welt.pf.waechter() == []
    daten = json.loads(pfad.read_text())
    daten["zahl"] = 0.99
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    assert "Prüfziffer" in welt.pf.waechter()[0]["text"]
    assert not welt.wahl()[0]


@pytest.mark.parametrize("behalten", [False, True])
def test_bestand_unter_schwelle_nur_waechter_rot(welt, behalten):
    welt.mess(urteil="nicht freigabereif")
    welt.karte("plan,audit: Mess-Beleg mess.json" +
               (" Behalten Hans 2026-12-02" if behalten else ""))
    kandidaten, meldung = welt.wahl()
    assert len(kandidaten) == 1
    if behalten:
        assert welt.pf.waechter() == []
    else:
        assert "ohne Behalten" in meldung
        assert welt.basis in welt.pf.waechter()[0]["text"]
        assert "ohne Behalten" in welt.pf.waechter()[0]["text"]


def test_minimaler_neuer_beleg_plan_audit_ohne_treue(welt):
    welt.bestand([])
    welt.mess()
    welt.karte("plan,audit: Mess-Beleg mess.json")
    assert welt.pf.waechter() == []
    assert len(welt.wahl("plan")[0]) == len(welt.wahl("audit")[0]) == 1
    assert welt.wahl("treue")[0] == []
    assert "Prüf-Freigabe ohne Beleg für Treue" in welt.wahl("treue")[1]


def test_a6_gemischte_verweise_und_doppelte_art(welt):
    welt.mess()
    welt.karte("plan,audit: Mess-Beleg mess.json · treue: Bestand Hans 2026-12-02")
    assert welt.pf.waechter() == []
    assert len(welt.wahl("treue")[0]) == 1
    welt.karte("plan,audit: Mess-Beleg mess.json · audit: Bestand Hans 2026-12-02")
    assert "doppelt" in welt.pf.waechter()[0]["text"]
    assert welt.wahl()[0] == []


@pytest.mark.parametrize("inhalt", [None, "unlesbares JSON", "[]", '{"pruefziffer": "falsch"}'])
def test_defekter_oder_fehlender_messbeleg_ist_laut(welt, inhalt):
    welt.karte("plan,audit: Mess-Beleg mess.json")
    if inhalt is not None:
        (welt.root / "mess.json").write_text(inhalt, encoding="utf-8")
    assert welt.wahl()[0] == []
    assert welt.wahl()[1]
    assert welt.pf.waechter()[0]["severity"] == "🔴"


@pytest.mark.parametrize("feld", ["modell", "pruef_arten", "urteil", "pruefziffer"])
def test_vier_pflichtfelder(welt, feld):
    pfad = welt.mess()
    welt.karte("plan: Mess-Beleg mess.json")
    assert welt.pf.waechter() == []
    daten = json.loads(pfad.read_text())
    del daten[feld]
    if feld != "pruefziffer":
        daten["pruefziffer"] = ziffer(daten)
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    assert welt.pf.waechter()
    assert not welt.wahl()[0]


def test_art_muss_im_beleg_stehen(welt):
    welt.mess(arten=["plan"])
    welt.karte("plan,audit: Mess-Beleg mess.json")
    assert "Prüf-Arten" in welt.pf.waechter()[0]["text"]
    assert not welt.wahl("audit")[0]


@pytest.mark.parametrize("urteil", ["nicht freigabereif", "unklar"])
def test_neuaufnahme_nur_freigabereif_auch_mit_behalten(welt, urteil):
    welt.bestand([])
    welt.mess(urteil=urteil)
    welt.karte("plan,audit: Mess-Beleg mess.json Behalten Hans 2026-12-02")
    assert not welt.wahl()[0]
    assert "Neuaufnahme ohne Mess-Beleg" in welt.pf.waechter()[0]["text"]


def test_bestandsliste_manipuliert_ist_rot(welt):
    pfad = welt.bestand([welt.basis])
    welt.karte("plan,audit,treue: Bestand Hans 2026-12-02")
    pfad.write_text(pfad.read_text().replace("2026-12-02", "2026-12-03"), encoding="utf-8")
    assert "Prüfziffer" in welt.pf.waechter()[0]["text"]
    assert not welt.wahl()[0]


@pytest.mark.parametrize("art", ["kontra", "go_nachpruefung", "go_sichtung", "beispiel"])
def test_plan_verwandte_arten_nutzen_plan(welt, art):
    welt.bestand([])
    welt.mess(arten=["plan"])
    welt.karte("plan: Mess-Beleg mess.json")
    assert len(welt.wahl(art)[0]) == 1
    assert not welt.wahl("audit")[0]


def test_smoke_kein_guetefilter(welt):
    welt.karte(None)
    assert len(welt.wahl("smoke")[0]) == 1
    assert not welt.wahl(None)[0]  # R3: ohne Art ist Audit Pflicht.


def test_pairing_reicht_pruef_art_an_belegfilter_durch(welt):
    welt.bestand([])
    welt.mess(arten=["plan"])
    welt.karte("plan: Mess-Beleg mess.json")
    paar, _quelle, _rest = welt.gc.waehle_pairing(
        "claude", pruef_art="plan", pruef_stufe="leicht",
        kandidaten_fn=lambda: [{"cli": "opencode", "model": welt.modell}],
        karte_fn=lambda: welt.auswahlkarte, reserve_fn=lambda: [],
        rotation_pfad=str(welt.root / "pairing.json"), sortier_fn=lambda k: k,
        freigabe_fn=welt.pf.freigabe_gueltig)
    assert paar == [("opencode", welt.modell)]


def test_eskalation_faehrt_echten_belegfilter_nur_fuer_pruefer(welt, monkeypatch):
    welt.bestand([])
    welt.mess(arten=["plan"])
    welt.karte("plan: Mess-Beleg mess.json")
    monkeypatch.setattr(welt.gc, "_pruefkarte", lambda: welt.auswahlkarte)
    monkeypatch.setattr(welt.es, "_bau_freigabe_quelle", lambda: {
        ("opencode", welt.modell): {"pruefung", "bau"}})
    kandidaten_fn = lambda: [{"cli": "opencode", "model": welt.modell}]
    # Eingespeiste Karte: der echte Belegleser wird ausdrücklich übergeben (#3299).
    kw = dict(kandidaten_fn=kandidaten_fn, rotation_pfad=str(welt.root / "r.json"),
              freigabe_fn=welt.pf.freigabe_gueltig)
    assert len(welt.es.kandidaten("pruefer", pruef_art="plan", **kw)) == 1
    assert welt.es.kandidaten("pruefer", **kw) == []  # unbekannt => Audit
    welt.karte(None)
    assert welt.es.kandidaten("pruefer", pruef_art="plan", **kw) == []
    assert len(welt.es.kandidaten("bauer", **kw)) == 1
    assert len(welt.es.kandidaten("prozess", **kw)) == 1


def test_hygiene_dispatch_27_echter_dateipfad(welt):
    hc = importlib.import_module("hygiene_checks")
    welt.karte(None)
    lines, befunde, fehler = hc._run_hygiene(str(welt.root), check_ids=[27])
    assert not fehler
    assert any("🔴" in line for line in lines)
    assert befunde and befunde[0]["severity"] == "🔴"
    welt.karte("plan,audit,treue: Bestand Hans 2026-12-02")
    lines, befunde, fehler = hc._run_hygiene(str(welt.root), check_ids=[27])
    assert not fehler
    assert befunde == [] and "🟢" in lines[0]


@pytest.mark.parametrize("art", ["go_nachpruefung", "go_sichtung"])
@pytest.mark.parametrize("beleg_art", ["plan", "audit"])
def test_go_modellwahl_nutzt_plan_statt_audit_default(welt, monkeypatch, art, beleg_art):
    """Echte GO-Wahl -> Eskalation -> Datei-Leser; keine Registry-/Modellaufrufe."""
    gn = importlib.import_module("go_nachpruefung")
    welt.bestand([])
    welt.mess(arten=[beleg_art])
    welt.karte(beleg_art + ": Mess-Beleg mess.json")
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: welt.auswahlkarte)
    monkeypatch.setattr(welt.gc, "_pruefkarte", lambda: welt.auswahlkarte)
    monkeypatch.setattr(welt.es, "_bau_freigabe_quelle", lambda: {
        ("opencode", welt.modell): {"pruefung"}})
    # Nur die externe Registry ersetzen; Auswahl und Belegfilter bleiben echt.
    monkeypatch.setattr(welt.es, "_rufbare_modelle", lambda *a: [
        ("opencode", welt.modell)])
    # Eingespeiste Karte: den echten Belegleser ausdrücklich an die Wahl binden (#3299).
    monkeypatch.setattr(welt.es, "kandidaten", functools.partial(
        welt.es.kandidaten, freigabe_fn=welt.pf.freigabe_gueltig))
    if beleg_art == "plan":
        assert gn.modell_waehlen("claude-sonnet-5-5", pruef_art=art)["model"] == welt.modell
    else:
        with pytest.raises(ValueError, match="kein opencode-Nachpruefer"):
            gn.modell_waehlen("claude-sonnet-5-5", pruef_art=art)


@pytest.mark.parametrize("basis", ["Claude Sonnet 5.5", "GPT-6.1 Sol", "GPT-6.1 Terra",
                                  "GPT-6 Luna", "GLM-5.3 Flash", "DeepSeek V4.1 Flash"])
def test_reissleine_alle_sechs_bestandspruefer_fuer_drei_arten(welt, basis):
    welt.bestand([basis])
    welt.karte("plan,audit,treue: Bestand Hans 2026-12-02", basis=basis)
    for art in ("plan", "audit", "treue"):
        assert welt.pf.freigabe_gueltig(basis, art) == (True, "")
        assert len(welt.wahl(art)[0]) == 1


@pytest.mark.parametrize("modell", ["fremdes-modell", "unbekanntes-modell"])
def test_fremder_beleg_trotz_gueltiger_pruefziffer_abgelehnt(welt, modell):
    welt.mess(modell=modell)
    welt.karte("plan,audit: Mess-Beleg mess.json")
    ok, grund = welt.pf.freigabe_gueltig(welt.basis, "plan")
    assert not ok and "Mess-Beleg gehört zu anderem Modell" in grund
    assert not welt.wahl()[0]
    assert "Mess-Beleg gehört zu anderem Modell" in welt.pf.waechter()[0]["text"]


@pytest.mark.parametrize("cli", ["opencode", "pi"])
@pytest.mark.parametrize("fremd", [False, True])
def test_produzenten_beleg_durch_leser_waechter_und_wahl(welt, monkeypatch, cli, fremd):
    """Echter Mess-Schreiber/Hash/Schwellen, nur Modell- und Messgrenze offline.

    Kein Messlauf: die drei externen Pruefstaende liefern feste Ergebnisse.
    Der Zugang wird nach R2 nicht auf den Auswahlweg opencode eingeschraenkt.
    """
    pm = importlib.import_module("pruefer_messung")
    werte = {
        "review": {"recall": [0.9] * 3, "precision": [1.0] * 3, "f1": [0.95] * 3,
                   "laeufe_auswertbar": 3, "ausfaelle": 0, "aufrufe": 3, "kosten_usd": 0.1},
        "gobias": {"fang_treffer": 75, "fang_n": 80, "ausfaelle": 0, "aufrufe": 80,
                   "kosten_usd": 1.0},
        "fehlablehnen": {"fehl_ablehnen": 1, "n": 20, "ausfaelle": 0, "aufrufe": 20,
                         "kosten_usd": 0.2},
    }
    monkeypatch.setattr(pm, "denkstufe", lambda *a: "medium")
    monkeypatch.setattr(pm, "voraussetzungen", lambda *a: ({}, None))
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {"usd_hochgerechnet": 1.3})
    for schritt, zahlen in werte.items():
        monkeypatch.setattr(pm, "schritt_" + schritt, lambda *a, z=zahlen: z)
    modell = "fremdes-modell" if fremd else welt.modell
    spec = cli + ":" + modell
    ziel = welt.root / "produzent"
    assert pm.main(["messen", "--modell", spec, "--max-usd", "5",
                    "--beleg-ordner", str(ziel)]) == 0
    belege = list(ziel.glob("*.json"))
    assert len(belege) == 1
    daten = json.loads(belege[0].read_text(encoding="utf-8"))
    assert daten["modell"] == spec
    assert daten["urteil"] == "freigabereif"
    assert daten["pruefziffer"] == pm.pruefziffer(daten)
    welt.bestand([])  # Neuaufnahme: keine Bestands-Ausnahme kann den Fehler verdecken.
    welt.karte("plan,audit: Mess-Beleg " + belege[0].relative_to(welt.root).as_posix())
    for art in ("plan", "audit"):
        ok, grund = welt.pf.freigabe_gueltig(welt.basis, art)
        assert ok is (not fremd), grund
        assert len(welt.wahl(art)[0]) == (0 if fremd else 1)
        if fremd:
            assert "Mess-Beleg gehört zu anderem Modell" in grund
    befunde = welt.pf.waechter()
    if fremd:
        assert any(b["severity"] == "🔴" and "anderem Modell" in b["text"] for b in befunde)
    else:
        assert befunde == []


@pytest.mark.parametrize("praefix", ["", "opencode:"])
def test_modell_id_suffix_bleibt_bei_cli_abtrennung_erhalten(welt, praefix):
    welt.modell = "openai/gpt-6-luna:free"
    welt.bestand([])
    welt.mess(modell=praefix + welt.modell)
    welt.karte("plan,audit: Mess-Beleg mess.json")
    assert welt.pf.freigabe_gueltig(welt.basis, "audit") == (True, "")
    assert welt.pf.waechter() == []
    assert len(welt.wahl("audit")[0]) == 1


def test_fehlende_tabelle_b_ist_laut_ungueltig(welt):
    welt.mess()
    pfad = welt.karte("plan,audit: Mess-Beleg mess.json")
    pfad.write_text(pfad.read_text(encoding="utf-8").split("\n\n")[0] + "\n",
                    encoding="utf-8")
    ok, grund = welt.pf.freigabe_gueltig(welt.basis, "plan")
    assert not ok and "Modell-Zuordnung nicht lesbar" in grund
    assert not welt.wahl()[0]
    assert "Modell-Zuordnung nicht lesbar" in welt.pf.waechter()[0]["text"]


@pytest.mark.parametrize("art,erlaubt", [("plan", True), ("audit", False)])
def test_override_und_finales_schloss_pruefen_beleg_art(welt, art, erlaubt):
    welt.bestand([])
    welt.mess(arten=["plan"])
    welt.karte("plan: Mess-Beleg mess.json")
    slot = ("opencode", welt.modell)
    meldungen = []
    paar, _, _ = welt.gc.waehle_pairing(
        "claude", pruefer_override={0: slot}, pruef_art=art, pruef_stufe="leicht",
        kandidaten_fn=lambda: [{"cli": slot[0], "model": slot[1]}],
        karte_fn=lambda: welt.auswahlkarte, reserve_fn=list,
        rotation_pfad=str(welt.root / "override.json"), sortier_fn=lambda k: k,
        melder=meldungen.append, freigabe_fn=welt.pf.freigabe_gueltig)
    assert (slot in paar) is erlaubt
    ok, grund = welt.gc.assert_pairing_fremd(
        "claude", [slot], karte_fn=lambda: welt.auswahlkarte,
        pruef_art=art, pruef_stufe="leicht", freigabe_fn=welt.pf.freigabe_gueltig)
    assert ok is erlaubt
    if not erlaubt:
        assert "Prüf-Freigabe ohne Beleg für" in grund
        assert any("Override" in m and "ohne Beleg" in m for m in meldungen)


def test_override_ohne_verweis_und_bestand_unter_schwelle(welt, capsys):
    slot = ("opencode", welt.modell)
    welt.karte(None)
    kw = {"pruef_art": "audit", "pruef_stufe": "leicht",
          "karte_fn": lambda: welt.auswahlkarte, "freigabe_fn": welt.pf.freigabe_gueltig}
    assert not welt.gc.assert_pairing_fremd("claude", [slot], **kw)[0]
    welt.mess(urteil="nicht freigabereif")
    welt.karte("plan,audit: Mess-Beleg mess.json")
    paar, _, _ = welt.gc.waehle_pairing(
        "claude", pruefer_override={0: slot},
        kandidaten_fn=lambda: [{"cli": slot[0], "model": slot[1]}],
        reserve_fn=list, rotation_pfad=str(welt.root / "override.json"),
        sortier_fn=lambda k: k, **kw)
    assert paar == [slot]
    assert welt.gc.assert_pairing_fremd("claude", paar, **kw)[0]
    assert "ohne Behalten" in capsys.readouterr().err


@pytest.mark.parametrize("weg", ["gegencheck", "eskalation"])
def test_standard_pfad_filtert_eingespeiste_karte_ohne_beleg_quelle_nicht(welt, monkeypatch, weg):
    """#3299 CI-Wurzel-Fix: Karten-Quelle entscheidet über den impliziten Belegfilter.

    Standard-Pfad (Karte aus `modellkarte.kategorie_quelle`, keine eingespeiste
    Karte, kein `freigabe_fn`) filtert scharf über den echten Belegleser. Eine
    eingespeiste Karte (`karte_fn` bzw. `_bau_freigabe_quelle`) ohne `freigabe_fn`
    ist die Systemgrenze: kein Filter. Eine ausdrückliche `freigabe_fn` wirkt immer.
    """
    mk = importlib.import_module("modellkarte")
    welt.karte(None)  # Karten-Freigabe ohne Freigabe-Verweis: der Belegleser lehnt ab.
    slot = ("opencode", welt.modell)
    # Systemgrenzen: die Standard-Quelle liest die Test-Karte, Hersteller fest zugeordnet.
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: welt.auswahlkarte)
    monkeypatch.setattr(welt.gc, "familie",
                        lambda m: str(m).split("/", 1)[0] if "/" in str(m) else None)

    def wahl(eingespeist=False, **kw):
        meldungen = []
        roh = lambda: [{"cli": slot[0], "model": slot[1]}]  # noqa: E731
        if weg == "gegencheck":
            if eingespeist:
                kw["karte_fn"] = lambda: dict(welt.auswahlkarte)
            res = welt.gc.kandidaten_pruefer(
                "claude", kandidaten_fn=roh, sortier_fn=lambda k: k,
                rotation_pfad=str(welt.root / "r.json"), melder=meldungen.append,
                pruef_art="plan", **kw)
        else:
            with monkeypatch.context() as m:
                if eingespeist:
                    m.setattr(welt.es, "_bau_freigabe_quelle", lambda: {slot: {"pruefung"}})
                res = welt.es.kandidaten("pruefer", kandidaten_fn=roh, melder=meldungen.append,
                                         rotation_pfad=str(welt.root / "r.json"),
                                         pruef_art="plan", **kw)
        return [(k["cli"], k["model"]) for k in res], "\n".join(meldungen)

    # Gegenprobe: Standard-Pfad bleibt scharf.
    gezogen, meldung = wahl()
    assert gezogen == [] and "Prüf-Freigabe ohne Beleg" in meldung, meldung
    # Eingespeiste Karte ohne freigabe_fn: kein Belegfilter.
    assert wahl(eingespeist=True)[0] == [slot]
    # Ausdrückliche freigabe_fn wirkt auch bei eingespeister Karte.
    assert wahl(eingespeist=True, freigabe_fn=welt.pf.freigabe_gueltig)[0] == []
    if weg == "gegencheck":
        # Paarschloss: Standard scharf, eingespeist ohne Beleg-Quelle offen.
        kw = {"pruef_art": "plan", "pruef_stufe": "leicht"}
        assert not welt.gc.assert_pairing_fremd("claude", [slot], **kw)[0]
        assert welt.gc.assert_pairing_fremd(
            "claude", [slot], karte_fn=lambda: welt.auswahlkarte, **kw)[0]


def test_ort_karte_und_belege_aus_werkzeug_trotz_orts_variablen(welt, tmp_path, monkeypatch):
    """Faengt: Karte oder Belege folgen KS_PAPIER_ROOT/KS_SYSTEM_ORT und weichen von der Auswahl ab.

    V7-Begruendung: ersetzt die Erwartung "Belege aus KS_PAPIER_ROOT bzw. Arbeitsort" (Router-Urteil
    Audit 2.2-B2 Runde 4: die Belege gehoeren zur Karte, also zum Werkzeug)."""
    ohne_orte(monkeypatch)
    welt.karte("plan,audit: Mess-Beleg mess.json")
    welt.mess()
    fremd = tmp_path / "fremd"
    (fremd / "Bau_System").mkdir(parents=True)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(fremd))
    monkeypatch.setenv("KS_SYSTEM_ORT", str(fremd))
    monkeypatch.chdir(fremd)
    ok, grund = welt.pf.freigabe_gueltig(welt.basis, "plan")
    assert ok, grund
    assert not [b for b in welt.pf.waechter() if b["severity"] == "🔴"]


def test_ort_ausserhalb_jedes_git_baums_gleiche_freigabe_wie_im_ticket_ordner(tmp_path, monkeypatch):
    """Faengt: die echten Aufrufer (ohne Wurzel-Parameter) lehnen von ausserhalb des Arbeitsbaums
    freigegebene Pruefer ab, weil Karte oder Belege am Arbeitsverzeichnis haengen."""
    repo = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(repo / "scripts"))
    pf = importlib.import_module("pruef_freigabe")
    ohne_orte(monkeypatch)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))

    def lage(ordner):
        monkeypatch.chdir(ordner)
        karte = pf._karte(repo / pf.KARTE)
        freigaben = {(basis, art): pf.freigabe_gueltig(basis, art)
                     for basis in karte for art in sorted(pf.ARTEN)}
        return freigaben, pf.waechter()

    drinnen = lage(repo)
    assert any(ok for ok, _grund in drinnen[0].values())
    assert lage(tmp_path) == drinnen
