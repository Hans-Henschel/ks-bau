"""W3-E2: reine Paarregel und echte Auswahlwege, Netzgrenzen ersetzt."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import ablage_zustand as az
import eskalation as es
import gegencheck as gc
import modell_hinweise as mh
import pytest


def zelle(modell, von, bis, n=30, rolle="pruefer-audit", art="audit/pruefung"):
    return {"modell": modell, "rolle": rolle, "aufgabenart": art,
            "trefferquote": {"k": n // 2, "n": n, "quote": 0.5, "von": von, "bis": bis}}


@pytest.mark.parametrize("a,b,anzahl", [
    (zelle("a", 0, .2), zelle("b", .3, .7), 2),
    (zelle("a", 0, .3), zelle("b", .3, .7), 0),
    (zelle("a", 0, .4), zelle("b", .3, .7), 0),
    (zelle("a", 0, .2, n=29), zelle("b", .3, .7), 0),
    (zelle("a", 0, .2), zelle("b", .3, .7, n=29), 0),
    (zelle("a", 0, .2), zelle("b", .3, .7, art="plan/pruefung"), 0),
    (zelle("a", 0, .2, rolle="bauer"), zelle("b", .3, .7, rolle="bauer"), 0),
    (zelle("a", 0, .2, rolle="ks-pruefer"), zelle("b", .3, .7, rolle="ks-pruefer"), 0),
])
def test_paarregel(a, b, anzahl):
    hs = mh.berechne([b, a], 30)
    assert len(hs) == anzahl
    if anzahl:
        assert [(h["modell"], h["art"], h["gegen"][0]["modell"]) for h in hs] == [
            ("a", "abfall", "b"), ("b", "heraus", "a")]


def test_mittleres_modell_kann_beide_hinweise_tragen():
    hs = mh.berechne([zelle("c", .8, 1), zelle("a", 0, .2), zelle("b", .4, .6)], 30)
    assert [(h["modell"], h["art"]) for h in hs] == [
        ("a", "abfall"), ("b", "abfall"), ("b", "heraus"), ("c", "heraus")]
    assert [g["modell"] for g in hs[0]["gegen"]] == ["b", "c"]


LAUF_UM = "2026-12-02T05:30:00+00:00"


def ablegen(modelle=("a", "b")):
    hs = mh.berechne([zelle(modelle[0], 0, .2), zelle(modelle[1], .8, 1)], 30)
    assert mh.schreibe(hs, "2026-12-02", "2026-10-13", "2026-12-02", 30, lauf_um=LAUF_UM)
    return hs


def test_schreiben_rundlauf_ersetzt():
    hs = ablegen()
    assert az.lies(mh.DATEI) == {"stand": "2026-12-02", "lauf_um": LAUF_UM, "von": "2026-10-13",
                                "bis": "2026-12-02", "min_faelle": 30, "hinweise": hs}
    assert mh.schreibe([], "2026-12-03", "2026-11-01", "2026-12-03", 30)
    daten = az.lies(mh.DATEI)
    assert daten["hinweise"] == []
    assert datetime.fromisoformat(daten["lauf_um"]).tzinfo is not None


def test_schreiben_ohne_lauf_um_setzt_jetzt_mit_zone():
    vor = datetime.now(timezone.utc).replace(microsecond=0)
    assert mh.schreibe([], "2026-12-03", "2026-11-01", "2026-12-03", 30)
    daten = az.lies(mh.DATEI)
    lauf = datetime.fromisoformat(daten["lauf_um"])
    assert lauf.tzinfo is not None and 0 <= (lauf - vor).total_seconds() < 121
    assert daten["stand"] == "2026-12-03" and daten["hinweise"] == []


def test_zeilen_ohne_datei_und_kaputte_datei(capsys):
    assert mh.zeilen([], "pruefer", "[test]") == []
    assert capsys.readouterr().err == ""
    pfad = Path(az.pfad(mh.DATEI))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("{kaputt", encoding="utf-8")
    assert mh.zeilen([], "pruefer", "[test]") == []
    assert "[ablage] WARNUNG" in capsys.readouterr().err


def test_zeilen_filtern_exakt_und_mutieren_nicht():
    ablegen()
    geordnet = [{"model": "b"}, {"model": "a"}]
    vorher = deepcopy(geordnet)
    zeilen = mh.zeilen(geordnet, "pruefer", "[test]")
    assert geordnet == vorher and len(zeilen) == 2
    for teil in ("a fällt", "50 % [0–20] n=30", "b 50 % [80–100] n=30", "2026-12-02",
                 "2026-10-13", "Reihenfolge unverändert", "Auswahl-Verzerrung", "Fassungen und Aufgaben"):
        assert teil in zeilen[0]
    assert mh.zeilen([{"model": "alias-a"}], "pruefer", "[test]") == []
    assert mh.zeilen(geordnet, "bauer", "[test]") == []
    gemeldet = []
    assert mh.melde(geordnet, "pruefer", "[test]", gemeldet.append) is None
    assert gemeldet == zeilen


@pytest.mark.parametrize("hinweise", [None, [{}], ["kaputt"], [{"engine_rolle": "pruefer", "modell": "a",
                                                             "art": "unbekannt"}]])
def test_lesbares_json_mit_kaputtem_inhalt_bleibt_fail_open(hinweise):
    assert az.aendere(mh.DATEI, lambda _alt: {"hinweise": hinweise})
    meldungen = []
    assert mh.zeilen([{"model": "a"}], "pruefer", "[test]", meldungen.append) == []
    assert len(meldungen) == 1 and "WARNUNG" in meldungen[0]


@pytest.mark.parametrize("weg", ["gegencheck", "eskalation"])
def test_echte_auswahl_reihenfolge_unveraendert(monkeypatch, tmp_path, weg):
    # Registry und Karten sind Systemgrenzen; Sortierung/Rotation laufen echt.
    roh = [{"cli": "opencode", "model": m} for m in
           ("openai/gpt-6.1-sol", "openai/gpt-6.1-terra")]
    karte = {(k["cli"], k["model"]): {"freigabe": ("pruefung", "bau"), "basismodell": k["model"]}
             for k in roh}
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {k: v["freigabe"] for k, v in karte.items()})
    # Beleg-Quelle und Prüfkarte sind ebenfalls Systemgrenzen (#3299): gültige Freigabe je Modell.
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a, **k: karte)
    beleg = lambda basis, art: (True, "")  # noqa: E731
    meldungen = []

    def lauf(rolle="pruefer", reserve=False):
        if weg == "gegencheck":
            return gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: deepcopy(roh),
                                        karte_fn=lambda: karte, rotation_pfad=str(tmp_path / "rotation.json"),
                                        melder=meldungen.append, freigabe_fn=beleg)
        return es.kandidaten(rolle, kandidaten_fn=lambda: deepcopy(roh), melder=meldungen.append,
                             rotation_pfad=str(tmp_path / "rotation.json"),
                             zen_reserve=reserve, reserve_fn=list, freigabe_fn=beleg)

    ohne = lauf()
    assert len(ohne) == 2
    assert not any("Modell-Bericht" in m for m in meldungen)
    ablegen((ohne[0]["model"], ohne[-1]["model"]))
    meldungen.clear()
    mit = lauf()
    assert [k["model"] for k in ohne] == [k["model"] for k in mit]
    assert len([m for m in meldungen if "Modell-Bericht" in m]) == 2
    if weg == "eskalation":
        for rolle, reserve in (("pruefer", True), ("bauer", False), ("prozess", False)):
            meldungen.clear()
            assert len(lauf(rolle, reserve)) == 2
            assert not any("Modell-Bericht" in m for m in meldungen)
