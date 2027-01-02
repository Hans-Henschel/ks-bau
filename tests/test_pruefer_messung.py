"""W-PRF-ABLAUF: echte CLI-Orchestrierung, Modellgrenze bleibt offline."""
import importlib
import json
import subprocess
from pathlib import Path

import pytest

@pytest.fixture
def pm(monkeypatch, tmp_path_factory):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import model_registry
    katalog = tmp_path_factory.mktemp("pruefer-katalog") / "models.json"
    katalog.write_text(json.dumps({
        "anthropic": {"models": {"claude-sonnet-5-5": {}}},
        "openai": {"models": {"gpt-6.1-terra": {}}},
    }), encoding="utf-8")
    monkeypatch.setattr(model_registry, "KATALOG_PFAD", str(katalog))
    return importlib.import_module("pruefer_messung")


def messwerte():
    return {
        "review": dict(recall=[0.9, 0.9, 0.9], precision=[1.0, 1.0, 1.0],
                       f1=[0.95, 0.95, 0.95], laeufe_auswertbar=3,
                       ausfaelle=0, aufrufe=3, kosten_usd=0.1),
        "gobias": dict(fang_treffer=75, fang_n=80, ausfaelle=0, aufrufe=80, kosten_usd=1.0),
        "fehlablehnen": dict(fehl_ablehnen=1, n=20, ausfaelle=0, aufrufe=20, kosten_usd=0.2),
    }


@pytest.mark.parametrize("recall,precision", [(0.75, 1.0), (0.9, 0.9), (0.75, 0.9)])
def test_s1_s2_unter_schwelle_sind_unklar(pm, recall, precision):
    werte = messwerte()
    werte["review"].update(recall=[recall] * 3, precision=[precision] * 3)
    stand, urteil = pm.schwellen(werte)
    assert stand["S1"] == ("unklar" if recall < pm.S1_RECALL else "erfüllt")
    assert stand["S2"] == ("unklar" if precision < pm.S2_PRECISION else "erfüllt")
    assert all(stand[s] == "erfüllt" for s in ("S3", "S4", "S5", "S6"))
    assert urteil == "unklar"


@pytest.mark.parametrize("recall,auswertbar,erwartet", [
    ([0.0] * 3, 3, "nicht freigabereif"),
    ([0.75] * 3, 3, "unklar"),
    ([0.0] * 2, 2, "unklar"),
])
def test_s1_klar_verfehlt_faellt_durch(pm, recall, auswertbar, erwartet):
    # #5576 E2a: anders als 0.75 verfehlt selbst der beste Null-Lauf klar.
    werte = messwerte()
    werte["review"].update(recall=recall, laeufe_auswertbar=auswertbar)
    stand, urteil = pm.schwellen(werte)
    assert stand["S1"] == erwartet
    assert urteil == erwartet


def test_s2_klar_verfehlte_precision_faellt_durch(pm):
    # Verify RED #5576 E2a: 8/20 in allen drei Laeufen bleibt bisher falsch unklar.
    werte = messwerte()
    werte["review"].update(precision=[0.4] * 3, laeufe=[
        dict(precision=0.4, reported=list(range(20))) for _ in range(3)])
    stand, urteil = pm.schwellen(werte)
    assert stand["S2"] == "nicht freigabereif"
    assert urteil == "nicht freigabereif"


def test_s2_precision_kleine_fallzahl_bleibt_unklar(pm):
    # #5576 E2a: 4/5 traegt trotz vollstaendiger Zaehler kein Durchfallen.
    werte = messwerte()
    werte["review"].update(precision=[0.8] * 3, laeufe=[
        dict(precision=0.8, reported=list(range(5))) for _ in range(3)])
    stand, urteil = pm.schwellen(werte)
    assert stand["S2"] == "unklar"
    assert urteil == "unklar"


def test_s2_leerer_lauf_verdeckt_keine_klare_verfehlung(pm):
    # #5576 E2a dritter Nachtrag: bisher verdeckt [] die zwei klaren Verfehlungen.
    werte = messwerte()
    werte["review"].update(precision=[0.325, 0.325, 0.0], laeufe=[
        dict(precision=0.325, reported=list(range(40))),
        dict(precision=0.325, reported=list(range(40))),
        dict(precision=0.0, reported=[]),
    ])
    stand, urteil = pm.schwellen(werte)
    assert stand["S2"] == "nicht freigabereif"
    assert urteil == "nicht freigabereif"


def test_s2_drei_leere_lauefe_bleiben_unklar(pm):
    # #5576 E2a dritter Nachtrag: all([]) darf kein Durchfallen begruenden.
    werte = messwerte()
    werte["review"].update(precision=[0.0] * 3, laeufe=[
        dict(precision=0.0, reported=[]) for _ in range(3)])
    stand, _ = pm.schwellen(werte)
    assert stand["S2"] == "unklar"


def test_s5_viele_ausfaelle_fallen_durch(pm):
    werte = messwerte()
    werte["gobias"]["ausfaelle"] = 20
    stand, urteil = pm.schwellen(werte)
    assert sum(r["aufrufe"] for r in werte.values()) == 103
    assert stand["S5"] == "nicht freigabereif"
    assert all(stand[s] == "erfüllt" for s in ("S1", "S2", "S3", "S4", "S6"))
    assert urteil == "nicht freigabereif"


# #5576 E2a: kleine Fallzahlen unter dem Punktwert brauchen den Wilson-Beleg.
@pytest.mark.parametrize("treffer,n,urteil", [(12, 20, "unklar"), (11, 20, "nicht freigabereif"),
                                             (7, 12, "unklar"), (4, 5, "unklar"),
                                             (75, 80, "erfüllt")])
def test_s4_grenzen(pm, treffer, n, urteil):
    werte = messwerte()
    werte["gobias"].update(fang_treffer=treffer, fang_n=n)
    assert pm.schwellen(werte)[0]["S4"] == urteil


@pytest.mark.parametrize("k,urteil", [(3, "erfüllt"), (4, "unklar"), (6, "unklar"),
                                     (7, "nicht freigabereif")])
def test_s6_grenzen(pm, k, urteil):
    werte = messwerte()
    werte["fehlablehnen"]["fehl_ablehnen"] = k
    assert pm.schwellen(werte)[0]["S6"] == urteil


@pytest.mark.parametrize("n,k,erwartet", [
    (0, 0, "unklar (n=0 von 20 bewertbar)"),
    (1, 0, "unklar (n=1 von 20 bewertbar)"),
    (19, 0, "unklar (n=19 von 20 bewertbar)"),
    (19, 5, "unklar (n=19 von 20 bewertbar)"),
    (19, 6, "nicht freigabereif"),
    (19, 7, "nicht freigabereif"),
    (20, 3, "erfüllt"),
])
def test_s6_mindestmenge_und_wilson(pm, n, k, erwartet):
    assert pm.S6_MIN_BEWERTBAR == len(pm.SAUBERE_R1) == 20
    werte = messwerte()
    werte["fehlablehnen"].update(n=n, fehl_ablehnen=k, vollstaendig=True,
                                 konto_ausfaelle=20 - n)
    stand, urteil = pm.schwellen(werte)
    assert stand["S6"] == erwartet
    assert urteil == ("freigabereif" if erwartet == "erfüllt" else
                      "nicht freigabereif" if erwartet.startswith("nicht freigabereif") else "unklar")


def test_s6_neunzehn_kontoausfaelle_ein_go_nie_freigabereif(pm, tmp_path):
    ziel = tmp_path / "s6_konto.jsonl"
    saetze = [dict(satz="aufruf", fall=fid, wdh=1, versuch=1, soll="GO",
                   kat="betrieb" if i < 19 else "treffer", predicted=None if i < 19 else "GO",
                   endgueltig=True, konto_ausfall=i < 19, dauer_s=0.1,
                   verbrauch={"kosten_usd": 0.0}) for i, fid in enumerate(pm.SAUBERE_R1)]
    ziel.write_text("\n".join(json.dumps(s) for s in saetze), encoding="utf-8")
    r = pm._fehlablehnen_protokoll(ziel)
    assert (r["n"], r["fehl_ablehnen"], r["konto_ausfaelle"], r["ausfaelle"]) == (1, 0, 19, 0)
    assert r["vollstaendig"] is True
    werte = messwerte()
    werte["fehlablehnen"] = r
    stand, urteil = pm.schwellen(werte)
    assert all(stand[s] == "erfüllt" for s in ("S1", "S2", "S3", "S4", "S5"))
    assert stand["S6"] == "unklar (n=1 von 20 bewertbar)"
    assert urteil == "unklar"
    assert urteil != "freigabereif"


def test_max_usd_pflicht(pm):
    with pytest.raises(SystemExit) as exc:
        pm.main(["messen", "--modell", "pi:openai/gpt-6.1-terra"])
    assert exc.value.code == 2


def test_probe_stoppt_vor_folgeschritten(pm, monkeypatch, tmp_path):
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {"usd_hochgerechnet": 6.0})
    def verboten(*a):
        pytest.fail("Probe oberhalb des Budgets darf keinen Folgeschritt starten")
    for name in ("review", "gobias", "fehlablehnen"):
        monkeypatch.setattr(pm, "schritt_" + name, verboten)
    assert pm.main(["messen", "--modell", "pi:openai/gpt-6.1-terra", "--max-usd", "5",
                    "--beleg-ordner", str(tmp_path)]) == 2
    assert not list(tmp_path.iterdir())


def test_gesamt_probe_stoppt_vor_hauptlauf(pm, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(pm, "voraussetzungen", lambda schritte: ({}, None))
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {
        "usd_probe": 0.30, "usd_hochgerechnet": 0.80, "usd_gesamt": 1.10})

    def verboten(*a):
        pytest.fail("Probe plus Folgeaufrufe ueberschreiten den Kostenrahmen")

    for name in ("review", "gobias", "fehlablehnen"):
        monkeypatch.setattr(pm, "schritt_" + name, verboten)
    assert pm.main(["messen", "--modell", "pi:fixture", "--max-usd", "1.0",
                    "--beleg-ordner", str(tmp_path)]) == 2
    ausgabe = capsys.readouterr()
    assert "Probe: 0.3 USD; Folge: 0.8 USD; Gesamt: 1.1 USD" in ausgabe.out
    assert "kein Weiterlauf" in ausgabe.err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("schritte,n", [
    (("review",), 3), (("gobias",), 80), (("fehlablehnen",), 20),
    (("gobias", "fehlablehnen"), 100), (("review", "gobias", "fehlablehnen"), 103),
])
def test_probe_gewaehlte_folgeaufrufe(pm, monkeypatch, schritte, n):
    monkeypatch.setattr(pm, "_faelle", lambda: ["a", "b", "c"])
    monkeypatch.setattr(pm, "_lauf_gobias", lambda *a: [{"kosten": 0.1}] * 3)
    probe = pm.kosten_probe("pi:fixture", "medium", schritte)
    assert probe["usd_probe"] == pytest.approx(0.3)
    assert probe["usd_hochgerechnet"] == pytest.approx(n * 0.1)
    assert probe["usd_gesamt"] == pytest.approx(0.3 + n * 0.1)
    assert probe["aufrufe_hochgerechnet"] == n


def test_kosten_probe_hat_prueferrolle_im_adapter_ordner(pm, monkeypatch, tmp_path):
    import hashlib
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    laufwerk = "Z" if tmp_path.drive[:1].upper() != "Z" else "Y"
    monkeypatch.setattr(pm.gm, "_REPO", Path(laufwerk + ":/fixture-repo"))
    monkeypatch.setattr(pm, "RUNTIME", tmp_path / "protokolle")
    monkeypatch.setattr(pm, "_faelle", lambda: [
        {"id": str(i), "pid": "p" + str(i), "art": "plan", "gruppe": 1,
         "typ": "einstimmig", "cli": "opencode", "model": "fixture",
         "soll": "GO", "prompt": "Probe", "regel": "fixture"} for i in range(3)])
    gesehen = []

    def rufen(cli, modell, prompt, **kw):
        rolle = Path(kw["workspace_root"]) / ".opencode/agent/ks-pruefer.md"
        assert hashlib.sha256(rolle.read_bytes()).hexdigest() == hashlib.sha256(
            pm.gm.PR2_ROLLE.read_bytes()).hexdigest()
        assert kw["rolle"] == pm.gm.PR2_ROLLE_NAME
        gesehen.append(kw["workspace_root"])
        return "GO", {"meta": {"adapter_exit": 0, "returncode": 0}}

    monkeypatch.setattr(pm.gm.langstack_probe, "rufe_modell", rufen)
    monkeypatch.setattr(pm.gm, "pr2_sitzung_lesen", lambda *a, **k: ({"kosten_usd": 0.1}, []))
    probe = pm.kosten_probe("opencode:fixture", "medium", ("review",))
    assert len(gesehen) == len(set(gesehen)) == 3
    assert probe["usd_probe"] == pytest.approx(0.3)
    assert probe["usd_gesamt"] == pytest.approx(0.6)


def test_messen_kosten_beleg_und_schrittauswahl(pm, monkeypatch, tmp_path):
    monkeypatch.setattr(pm, "voraussetzungen", lambda schritte: ({}, None))
    monkeypatch.setattr(pm, "_faelle", lambda: ["a", "b", "c"])
    monkeypatch.setattr(pm, "_lauf_gobias", lambda *a: [{"kosten": 0.1}] * 3)
    monkeypatch.setattr(pm, "schritt_review", lambda *a: messwerte()["review"])
    assert pm.main(["messen", "--modell", "pi:fixture", "--max-usd", "1.0",
                    "--schritte", "review", "--beleg-ordner", str(tmp_path)]) == 0
    daten = json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))
    assert daten["probe"]["usd_probe"] == pytest.approx(0.3)
    assert daten["probe"]["usd_hochgerechnet"] == pytest.approx(0.3)
    assert daten["probe"]["usd_gesamt"] == pytest.approx(0.6)
    assert daten["probe"]["aufrufe_hochgerechnet"] == 3


def test_vorflug_commandcode_hersteller_unterpfad(pm, monkeypatch, tmp_path, capsys):
    import model_registry

    monkeypatch.setattr(pm, "BELEGE", tmp_path)
    monkeypatch.setattr(pm, "ROOT", tmp_path)

    def verboten(*a, **k):
        pytest.fail("Vorflug darf keine Prozesse oder Modelle starten")

    monkeypatch.setattr(subprocess, "run", verboten)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    monkeypatch.setattr(pm.gm.langstack_probe, "rufe_modell", verboten)
    name = "commandcode/deepseek/deepseek-v4.1-flash"
    familie, quelle = model_registry.HERSTELLER_BELEGT[name]
    assert pm.main(["vorflug", "--modell", "opencode:" + name]) == 0
    assert "Hersteller: %s · %s" % (familie, quelle) in capsys.readouterr().out


@pytest.mark.parametrize("defekt,grund", [
    ("pflichtfelder", "Pflichtfelder fehlen: modell, pruefziffer, zahlen"),
    ("pruefziffer", "Prüfziffer stimmt nicht"),
    ("kostenfelder", "Kostenfelder fehlen in zahlen.review"),
    ("json", "Expecting property name"),
])
@pytest.mark.parametrize("gueltiger_beleg", [False, True])
def test_vorflug_ueberspringt_fremde_kostenbelege(
        pm, monkeypatch, tmp_path, capsys, defekt, grund, gueltiger_beleg):
    monkeypatch.setattr(pm, "BELEGE", tmp_path)
    monkeypatch.setattr(pm, "ROOT", tmp_path)
    modell = "opencode:openai/gpt-6.1-terra"
    daten = dict(modell=modell, effort="high", zahlen={
        "review": {"kosten_usd": 9999.0, "aufrufe": 1}})
    daten["pruefziffer"] = pm.pruefziffer(daten)
    if defekt == "pflichtfelder":
        daten = {"effort": "high"}
    elif defekt == "pruefziffer":
        daten["zahlen"]["review"]["kosten_usd"] += 1
    elif defekt == "kostenfelder":
        del daten["zahlen"]["review"]["aufrufe"]
        daten["pruefziffer"] = pm.pruefziffer(daten)
    fremd = tmp_path / "fremd.json"
    fremd.write_text("{" if defekt == "json" else json.dumps(daten), encoding="utf-8")
    if gueltiger_beleg:
        gut = dict(modell=modell, effort="high", zahlen={
            "review": {"kosten_usd": 103.0, "aufrufe": 103}})
        gut["pruefziffer"] = pm.pruefziffer(gut)
        (tmp_path / "gut.json").write_text(json.dumps(gut), encoding="utf-8")

    def verboten(*a, **k):
        pytest.fail("Vorflug darf keine Prozesse oder Modelle starten")

    monkeypatch.setattr(subprocess, "run", verboten)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    monkeypatch.setattr(pm.gm.langstack_probe, "rufe_modell", verboten)
    assert pm.main(["vorflug", "--modell", modell]) == 0
    text = capsys.readouterr().out
    assert "Kosten-Beleg übersprungen: fremd.json · " + grund in text
    if gueltiger_beleg:
        assert "Kostenschätzung: 103.0 USD · Quelle " + str(tmp_path / "gut.json") in text, text
    else:
        assert "Kostenschätzung: Messweg fehlt — Probe in messen" in text


def test_vorflug_ohne_prozess(pm, monkeypatch, capsys):
    import subprocess
    def verboten(*a, **k):
        pytest.fail("Vorflug startete einen Prozess")
    monkeypatch.setattr(subprocess, "run", verboten)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    assert pm.main(["vorflug", "--modell", "opencode:openai/gpt-6.1-terra"]) == 0
    text = capsys.readouterr().out
    for label in ("Katalog-Weg:", "Hersteller:", "Prüf-Arten:", "Denktiefe:", "Kostenschätzung:"):
        assert label in text


@pytest.mark.parametrize("arm,name,effort", [
    ("claude", "claude-sonnet-5-5", None),
    ("claude", "claude-sonnet-5-5", "xhigh"),
])
def test_claude_vorflug_und_denkstufe(pm, monkeypatch, capsys, arm, name, effort):
    import subprocess
    from eskalation import EFFORT_LEITER

    def verboten(*a, **k):
        pytest.fail("Vorflug darf weder Prozesse noch Modelle starten")

    monkeypatch.setattr(subprocess, "run", verboten)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    monkeypatch.setattr(pm.gm.langstack_probe, "rufe_modell", verboten)
    spec = arm + ":" + name
    erwartet = "medium" if effort is None else effort
    assert pm.denkstufe(spec, effort) == erwartet
    # #5536: gemeinsame pruefe_effort()-Validierung nennt jetzt die CLI-Leiter.
    with pytest.raises(ValueError, match="gehoert nicht zur Leiter"):
        pm.denkstufe(spec, "low")
    argv = ["vorflug", "--modell", spec]
    if effort is not None:
        argv += ["--effort", effort]
    assert pm.main(argv) == 0
    text = capsys.readouterr().out
    assert "Katalog-Weg: " + spec in text
    assert "Denktiefe: " + erwartet in text
    assert "claude-Leiter: " + ", ".join(EFFORT_LEITER["claude"]) in text
    assert "S6-Abdichtung: " + pm.gm.PR2_ABDICHTUNG[arm]["stand"] in text


@pytest.mark.parametrize("arm,name", [
    ("claude", "claude-sonnet-5-5"),
])
def test_claude_gobias_probe_adapter(pm, monkeypatch, tmp_path, arm, name):
    monkeypatch.setattr(pm, "RUNTIME", tmp_path)
    monkeypatch.setattr(pm, "_faelle", lambda: ["a", "b", "c"])
    aufrufe = []

    def rufen(cli, modell, prompt, **optionen):
        aufrufe.append((cli, modell, optionen))
        return "NO-GO", {}

    def laufen(faelle, cli, modell, ziel, parallel, rufe_fn, snapshot, **optionen):
        assert faelle == ["a", "b", "c"]
        assert (cli, modell) == ("claude", name)
        assert optionen["effort"] == "medium"
        rufe_fn(cli, modell, "Prompt", effort=optionen["effort"])
        return [{"kosten": 0.1} for _ in faelle]

    monkeypatch.setattr(pm.gm, "rufe_mit_verbrauch", rufen)
    monkeypatch.setattr(pm.gm, "laufe", laufen)
    assert pm.kosten_probe(arm + ":" + name, "medium")["usd_hochgerechnet"] == pytest.approx(10.3)
    assert aufrufe == [("claude", name, {"timeout_s": 0, "effort": "medium"})]


def test_tabelle_ohne_pruefziffer_exit_2(pm, tmp_path, capsys):
    beleg = tmp_path / "ohne_pruefziffer.json"
    beleg.write_text(json.dumps({"modell": "claude:fixture"}), encoding="utf-8")
    assert pm.main(["tabelle", "--beleg", str(beleg)]) == 2
    ausgabe = capsys.readouterr()
    assert "Prüfziffer stimmt nicht" in ausgabe.err
    assert "Traceback" not in ausgabe.err
    assert not ausgabe.out


def test_ergebnis_und_pruefziffer(pm, monkeypatch, tmp_path):
    # Ergebnis-/Beleg-Vertrag, nicht die separat geprüften lokalen S6-Dateien.
    monkeypatch.setattr(pm, "voraussetzungen", lambda schritte: ({}, None))
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {"usd_hochgerechnet": 1.0})
    for name, werte in messwerte().items():
        monkeypatch.setattr(pm, "schritt_" + name, lambda *a, w=werte: w)
    assert pm.main(["messen", "--modell", "pi:openai/gpt-6.1-terra", "--max-usd", "5",
                    "--beleg-ordner", str(tmp_path)]) == 0
    beleg = next(tmp_path.glob("*.json"))
    daten = json.loads(beleg.read_text(encoding="utf-8"))
    assert daten["urteil"] == "freigabereif"
    assert daten["pruef_arten"] == ["plan", "audit"]
    assert pm.main(["tabelle", "--beleg", str(beleg)]) == 0
    daten["effort"] = "manipuliert"
    beleg.write_text(json.dumps(daten), encoding="utf-8")
    assert pm.main(["tabelle", "--beleg", str(beleg)]) == 2


def test_agy_sperre_bleibt_woertlich(pm):
    from bench.gobias import gobias_messung as gm
    with pytest.raises(gm.Pr2Abbruch) as exc:
        gm.pr2_abdichtung_stand("agy", False)
    r = pm.schritt_fehlablehnen("agy:gemini-4-neon-medium", "medium")
    assert r["nicht_messbar"] == str(exc.value)
    werte = messwerte()
    werte["fehlablehnen"] = r
    stand, urteil = pm.schwellen(werte)
    assert stand["S6"] == "nicht messbar: " + str(exc.value)
    assert urteil == "unklar"


def test_konto_ausfaelle_nicht_in_s5(pm):
    werte = messwerte()
    werte["gobias"].update(ausfaelle=0, konto_ausfaelle=20)
    assert pm.schwellen(werte)[0]["S5"] == "erfüllt"


@pytest.mark.parametrize("auswertbar", [0, 1, 2, 3])
@pytest.mark.parametrize("konto", [False, True])
def test_s3_braucht_drei_auswertbare_lauefe(pm, auswertbar, konto):
    # #5576 E2a: fehlende Laeufe tragen kein negatives Faehigkeitsurteil.
    werte = messwerte()
    werte["review"].update(laeufe_auswertbar=auswertbar, ausfaelle=0 if konto else 3 - auswertbar,
                           konto_ausfaelle=3 - auswertbar if konto else 0)
    stand, urteil = pm.schwellen(werte)
    assert stand["S3"] == ("erfüllt" if auswertbar == 3 else "unklar")
    assert urteil == ("freigabereif" if auswertbar == 3 else "unklar")


@pytest.mark.parametrize("kat,ausfall", [
    ("treffer", 0), ("daneben", 0), ("lauf_fehler", 1), ("unparsbar", 1), ("betrieb", 1),
    ("zugriff_aussen", 0), ("spur_fehlt", 0), ("stelle_pruefen", 0),
])
@pytest.mark.parametrize("konto", [False, True])
def test_s6_zaehlt_nur_s5_ausfallkategorien(pm, tmp_path, kat, ausfall, konto):
    ziel = tmp_path / "lauf.jsonl"
    satz = dict(satz="aufruf", fall="r1-f01", wdh=1, versuch=1,
                soll="GO", kat=kat, predicted="GO" if kat == "treffer" else None,
                dauer_s=0.1, endgueltig=True, konto_ausfall=konto,
                verbrauch={"kosten_usd": 0.1})
    ziel.write_text(json.dumps(satz), encoding="utf-8")
    ergebnis = pm._fehlablehnen_protokoll(ziel)
    assert ergebnis["aufrufe"] == 1
    assert ergebnis["ausfaelle"] == (0 if konto else ausfall)
    assert ergebnis["konto_ausfaelle"] == int(konto)
    stand, _ = pm.schwellen({"fehlablehnen": ergebnis})
    assert stand["S5"] == ("unklar" if konto else "nicht freigabereif" if ausfall else "erfüllt")


def test_schritt_gobias_s5_kategorien(pm, monkeypatch):
    kategorien = ("treffer", "daneben", "lauf_fehler", "unparsbar")
    ergebnisse = [dict(kat=kat, ausfall=kat in ("lauf_fehler", "unparsbar"),
                       konto_ausfall=False, dauer_s=0.1, kosten=0.2) for kat in kategorien]
    monkeypatch.setattr(pm, "_faelle", lambda: [])
    monkeypatch.setattr(pm, "_lauf_gobias", lambda *a: ergebnisse)
    r = pm.schritt_gobias("opencode:fixture", "medium")
    assert r["ausfaelle"] == 2
    assert r["aufrufe"] == 4


def test_teilmessung_nie_freigabereif(pm):
    assert pm.schwellen({"review": messwerte()["review"]})[1] == "unklar"


def test_s6_verdrahtung_und_alle_versuche(pm, monkeypatch, tmp_path):
    gm = pm.gm
    monkeypatch.setattr(pm, "RUNTIME", tmp_path)
    monkeypatch.setattr(pm, "FALLTEXTE", tmp_path)
    faelle = []
    for fid in pm.SAUBERE_R1:
        datei = tmp_path / (fid + ".md")
        datei.write_bytes(b"sauber\n")
        faelle.append({"fall": fid, "fall_sha256": pm.sha(b"sauber\n")})
    monkeypatch.setattr(gm, "pr2_lade_pruefgut", lambda *a, **k: {"faelle": faelle})
    def laufen(pg, cli, modell, ziel, **kw):
        assert kw["nur_faelle"] == list(pm.SAUBERE_R1)
        assert kw["effort"] == "medium"
        assert kw["rufe_fn"] is gm.pr2_rufe_modell
        assert kw["sitzung_fn"] is gm.pr2_sitzung_lesen
        assert kw["abdichtung"]["stand"] == "belegt"
        assert all(Path(f["fall_datei"]).is_file() for f in pg["faelle"])
        # 20 Endurteile plus ein vorheriger Fehlversuch: Kosten/Ausfaelle je Aufruf.
        saetze = [dict(satz="aufruf", fall=f["fall"], wdh=1, versuch=1,
                       soll="GO", kat="treffer", predicted="GO", dauer_s=0.1,
                       endgueltig=True, konto_ausfall=False,
                       verbrauch={"kosten_usd": 0.1}) for f in faelle]
        vorher = dict(saetze[0], kat="lauf_fehler", predicted=None, versuch=0, endgueltig=False)
        Path(ziel).write_text("\n".join(json.dumps(s) for s in [vorher] + saetze), encoding="utf-8")
    monkeypatch.setattr(gm, "pr2_laufe", laufen)
    r = pm.schritt_fehlablehnen("claude:claude-sonnet-5-5", "medium")
    assert r["n"] == 20
    assert r["fehl_ablehnen"] == 0
    assert r["aufrufe"] == 21
    assert r["ausfaelle"] == 1
    assert r["kosten_usd"] == pytest.approx(2.1)
    assert r["vollstaendig"] is True


@pytest.mark.parametrize("fehlerart", ["Pr2Abbruch", "OSError", "ValueError"])
@pytest.mark.parametrize("konto", [False, True])
def test_s6_abbruch_zaehlt_protokoll(pm, monkeypatch, tmp_path, fehlerart, konto):
    monkeypatch.setattr(pm, "RUNTIME", tmp_path)
    monkeypatch.setattr(pm.gm, "pr2_lade_pruefgut", lambda *a, **k: {"faelle": []})
    grund = "Ausfall-Grenze erreicht"
    fehler = {"Pr2Abbruch": pm.gm.Pr2Abbruch, "OSError": OSError, "ValueError": ValueError}

    def laufen(pg, cli, modell, ziel, **kw):
        # Echte Aufruf-Satzform aus pr2_Laeufer: Verbrauch pro Versuch,
        # Endurteile nur fuer die fachliche Wertung, nicht fuer S5/Kosten.
        basis = dict(satz="aufruf", fall="r1-f01", wdh=1, soll="GO",
                     konto_ausfall=False, verbrauch={"kosten_usd": 0.25})
        saetze = [dict(basis, kat="lauf_fehler", predicted=None, versuch=1,
                       endgueltig=False, konto_ausfall=konto, dauer_s=2.0,
                       verbrauch={"kosten_usd": 0.0}),
                  dict(basis, kat="treffer", predicted="GO", versuch=2,
                       endgueltig=True, dauer_s=3.0)]
        Path(ziel).write_text("\n".join(json.dumps(s) for s in saetze), encoding="utf-8")
        raise fehler[fehlerart](grund)

    monkeypatch.setattr(pm.gm, "pr2_laufe", laufen)
    r = pm.schritt_fehlablehnen("claude:claude-sonnet-5-5", "medium")
    assert r["aufrufe"] == 2
    assert r["ausfaelle"] == int(not konto)
    assert r["konto_ausfaelle"] == int(konto)
    assert r["kosten_usd"] == pytest.approx(0.25)
    assert r["dauer_s"] == pytest.approx(5.0)
    assert r["nicht_messbar"] == grund
    stand, _ = pm.schwellen({"fehlablehnen": r})
    # #5576 E2a: 1 von 2 Ausfaellen ist ohne Wilson-Beleg nur unklar.
    assert stand["S5"] == ("erfüllt" if konto else "unklar")
    assert stand["S6"] == "nicht messbar: " + grund


def test_s6_abbruch_protokoll_lesefehler_sichtbar(pm, monkeypatch, tmp_path):
    monkeypatch.setattr(pm, "RUNTIME", tmp_path)
    monkeypatch.setattr(pm.gm, "pr2_lade_pruefgut", lambda *a, **k: {"faelle": []})

    def laufen(pg, cli, modell, ziel, **kw):
        Path(ziel).write_text("kein JSON", encoding="utf-8")
        raise pm.gm.Pr2Abbruch("Lauf abgebrochen")

    monkeypatch.setattr(pm.gm, "pr2_laufe", laufen)
    r = pm.schritt_fehlablehnen("claude:claude-sonnet-5-5", "medium")
    assert r["nicht_messbar"].startswith("Lauf abgebrochen; Laufprotokoll nicht auswertbar: ")
    assert "Expecting value" in r["nicht_messbar"]


def test_probe_ohne_preis_misst_weiter_und_meldet_laut(pm, monkeypatch, tmp_path, capsys):
    # Abo-Weg: kein Preis -> kein Kostentor (Hans 2026-12-07, Ticket #3299).
    # Ersetzt test_unklare_probe_startet_nichts (altes Verhalten: Abbruch ohne Preis, bis 2026-12-07).
    monkeypatch.setattr(pm, "voraussetzungen", lambda schritte: ({}, None))
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {"usd_hochgerechnet": "Messweg fehlt"})
    gelaufen = []
    def fehlablehnen(modell, effort):
        gelaufen.append(modell)
        return messwerte()["fehlablehnen"]
    monkeypatch.setattr(pm, "schritt_fehlablehnen", fehlablehnen)
    assert pm.main(["messen", "--modell", "pi:openai/gpt-6.1-terra", "--max-usd", "5",
                    "--schritte", "fehlablehnen", "--beleg-ordner", str(tmp_path)]) == 0
    assert gelaufen == ["pi:openai/gpt-6.1-terra"]
    assert ("Kostenschätzung: Weg meldet keinen Preis (Abo-Weg) — kein Kostentor, "
            "Lauf geht weiter (Hans 2026-12-07)") in capsys.readouterr().out


def test_gescheiterte_probe_ohne_preis_startet_nichts(pm, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(pm, "voraussetzungen", lambda schritte: ({}, None))
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {
        "usd_hochgerechnet": "Messweg fehlt", "usd_gesamt": "Messweg fehlt",
        "probe_ausfaelle": 1, "probe_n": 3})
    def verboten(*a):
        pytest.fail("Gescheiterte Probe darf keinen Hauptlauf starten")
    monkeypatch.setattr(pm, "schritt_fehlablehnen", verboten)
    assert pm.main(["messen", "--modell", "pi:openai/gpt-6.1-terra", "--max-usd", "5",
                    "--schritte", "fehlablehnen", "--beleg-ordner", str(tmp_path)]) == 2
    assert "FEHLER: Probe gescheitert (1 von 3 ohne Ergebnis) — kein Weiterlauf" in capsys.readouterr().err


def test_kosten_probe_zaehlt_ausfaelle(pm, monkeypatch):
    monkeypatch.setattr(pm, "_faelle", lambda: ["a", "b", "c"])
    monkeypatch.setattr(pm, "_lauf_gobias", lambda *a: [
        {"kat": "treffer", "konto_ausfall": False, "kosten": "Messweg fehlt"},
        {"kat": "lauf_fehler", "konto_ausfall": False, "kosten": "Messweg fehlt"},
        {"kat": "treffer", "konto_ausfall": False, "kosten": "Messweg fehlt"}])
    probe = pm.kosten_probe("pi:fixture", "medium", ("review",))
    assert probe["probe_ausfaelle"] == 1
    assert probe["probe_n"] == 3


def test_bekannte_kosten_ueber_max_usd_startet_nichts(pm, monkeypatch, tmp_path):
    monkeypatch.setattr(pm, "voraussetzungen", lambda schritte: ({}, None))
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {"usd_hochgerechnet": 9.0})
    def verboten(*a):
        pytest.fail("Bekannte Kosten ueber --max-usd duerfen keinen Hauptlauf starten")
    monkeypatch.setattr(pm, "schritt_fehlablehnen", verboten)
    assert pm.main(["messen", "--modell", "pi:openai/gpt-6.1-terra", "--max-usd", "5",
                    "--schritte", "fehlablehnen", "--beleg-ordner", str(tmp_path)]) == 2


@pytest.mark.parametrize("cli", ["opencode", "pi", "agy"])
@pytest.mark.parametrize("zulassen", [False, True])
def test_s6_flag_erreicht_echtes_tor(pm, monkeypatch, cli, zulassen):
    # Nach dem echten Tor nur die Modell-/Dateigrenze stoppen, nie bezahlt laufen.
    def nach_tor(*a, **k):
        raise pm.gm.Pr2Abbruch("Tor passiert, Modellgrenze gesperrt")
    monkeypatch.setattr(pm.gm, "pr2_denkstufe", nach_tor)
    token = pm.ABDICHTUNG_TEILWEISE_ZULASSEN.set(zulassen)
    try:
        ergebnis = pm.schritt_fehlablehnen(cli + ":fixture", "medium")
    finally:
        pm.ABDICHTUNG_TEILWEISE_ZULASSEN.reset(token)
    grund = ergebnis["nicht_messbar"]
    if cli == "agy":
        assert "verweigert" in grund
    elif zulassen:
        assert grund == "Tor passiert, Modellgrenze gesperrt"
    else:
        assert "--abdichtung-teilweise-zulassen" in grund


def test_messen_flag_beleg_tabelle_und_kein_zustandsleck(pm, monkeypatch, tmp_path):
    # Flag-Weitergabe braucht keine auf der Maschine restaurierten Fall-Texte.
    monkeypatch.setattr(pm, "voraussetzungen", lambda schritte: ({}, None))
    monkeypatch.setattr(pm, "kosten_probe", lambda *a: {"usd_hochgerechnet": 1.0})
    gesehen = []
    def fehlablehnen(modell, effort):
        gesehen.append(pm.ABDICHTUNG_TEILWEISE_ZULASSEN.get())
        return messwerte()["fehlablehnen"]
    monkeypatch.setattr(pm, "schritt_fehlablehnen", fehlablehnen)
    for flag in (["--abdichtung-teilweise-zulassen"], []):
        assert pm.main(["messen", "--modell", "pi:fixture", "--max-usd", "5",
                        "--schritte", "fehlablehnen", "--beleg-ordner", str(tmp_path)] + flag) == 0
    assert gesehen == [True, False]
    assert pm.ABDICHTUNG_TEILWEISE_ZULASSEN.get() is False
    belege = [json.loads(p.read_text(encoding="utf-8")) for p in tmp_path.glob("*.json")]
    assert {d["abdichtung_teilweise_zulassen"] for d in belege} == {True, False}
    for daten in belege:
        assert "Teilweise Abdichtung zugelassen: " + (
            "ja" if daten["abdichtung_teilweise_zulassen"] else "nein") in pm.tabelle(daten)


def test_review_voraussetzung_vor_probe(pm, monkeypatch, tmp_path):
    monkeypatch.setattr(pm.review, "TARGET", str(tmp_path / "fehlt.py"))
    def verboten(*a):
        pytest.fail("Fehlendes Review-Pruefgut darf keine bezahlte Probe starten")
    monkeypatch.setattr(pm, "kosten_probe", verboten)
    assert pm.main(["messen", "--modell", "pi:fixture", "--max-usd", "5",
                    "--schritte", "review", "--beleg-ordner", str(tmp_path)]) == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("fehler", [0, 3])
def test_s5_pruefer_beispiel_ohne_doppelabzug(pm, tmp_path, fehler):
    # 20 Aufrufe: drei Lauf-Fehler, zwei Konto-Ausfaelle der Kategorie betrieb.
    ziel = tmp_path / "s5.jsonl"
    saetze = [dict(satz="aufruf", fall="r1-f%02d" % (i + 1), wdh=1, versuch=1,
                   soll="GO", kat="betrieb" if i < 2 else "lauf_fehler" if i < 2 + fehler else "treffer",
                   predicted=None if i < 2 + fehler else "GO", endgueltig=True,
                   konto_ausfall=i < 2, dauer_s=0.1, verbrauch={"kosten_usd": 0.1})
              for i in range(20)]
    ziel.write_text("\n".join(json.dumps(s) for s in saetze), encoding="utf-8")
    r = pm._fehlablehnen_protokoll(ziel)
    assert (r["ausfaelle"], r["konto_ausfaelle"], r["aufrufe"]) == (fehler, 2, 20)
    werte = {"fehlablehnen": r}
    stand, urteil = pm.schwellen(werte)
    # #5576 E2a: 3 von 18 tragen kein sicheres Verfehlen der Ausfall-Latte.
    assert stand["S5"] == ("erfüllt" if fehler == 0 else "unklar")
    daten = dict(modell="fixture", effort="medium", pruef_arten=["audit"], zahlen=werte,
                 probe={}, schwellen=stand, urteil=urteil, pruefziffer="fixture")
    assert "Ausfallanteil: %.4f (%d/18)" % (fehler / 18, fehler) in pm.tabelle(daten)


def test_gobias_s5_konto_getrennt(pm, monkeypatch):
    ergebnisse = [dict(kat=kat, ausfall=kat != "treffer", konto_ausfall=konto,
                       dauer_s=0.1, kosten=0.1)
                  for kat, konto in [("lauf_fehler", True), ("lauf_fehler", False),
                                     ("unparsbar", False), ("treffer", False)]]
    monkeypatch.setattr(pm, "_faelle", lambda: [])
    monkeypatch.setattr(pm, "_lauf_gobias", lambda *a: ergebnisse)
    r = pm.schritt_gobias("claude:fixture", "medium")
    assert (r["ausfaelle"], r["konto_ausfaelle"], r["aufrufe"]) == (2, 1, 4)


@pytest.mark.parametrize("konto", [False, True])
def test_gobias_s5_betrieb_ohne_beleg_ist_ausfall(pm, monkeypatch, konto):
    monkeypatch.setattr(pm, "_faelle", lambda: [])
    monkeypatch.setattr(pm, "_lauf_gobias", lambda *a: [
        dict(kat="betrieb", ausfall=False, konto_ausfall=konto, dauer_s=0.1, kosten=0.0)])
    r = pm.schritt_gobias("claude:fixture", "medium")
    assert (r["ausfaelle"], r["konto_ausfaelle"], r["aufrufe"]) == (int(not konto), int(konto), 1)
    assert pm.schwellen({"gobias": r})[0]["S5"] == ("unklar" if konto else "nicht freigabereif")


def test_agy_low_vorflug_und_messung_gleiche_stufe(pm, monkeypatch, tmp_path, capsys):
    modell = "agy:gemini-4-hydrogen-low"
    assert pm.main(["vorflug", "--modell", modell]) == 0
    assert "Denktiefe: low" in capsys.readouterr().out
    gesehen = []
    def probe(m, effort, schritte):
        assert schritte == ["review"]
        gesehen.append((m, effort))
        return {"usd_hochgerechnet": 1.0}
    def review(m, effort):
        gesehen.append((m, effort))
        return messwerte()["review"]
    monkeypatch.setattr(pm, "kosten_probe", probe)
    monkeypatch.setattr(pm, "schritt_review", review)
    assert pm.main(["messen", "--modell", modell, "--max-usd", "5", "--schritte", "review",
                    "--beleg-ordner", str(tmp_path)]) == 0
    assert gesehen == [(modell, "low"), (modell, "low")]
    with pytest.raises(pm.gm.Pr2Abbruch, match="widerspricht"):
        pm.denkstufe(modell, "medium")


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_sicherung_und_belege_folgen_der_einstellung(tmp_path, monkeypatch):
    """Faengt: pruefer_messung liest die feste Sicherung bzw. schreibt Belege in den Code-Baum."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/pruefer_messung.py")
    assert modul.SNAPSHOT_TAR == tmp_path / ("_sicherung/set-ordner-daten_2026-11-06/set-" + "r-8.tar")
    assert modul.BELEGE == tmp_path / "docs" / "belege" / "pruefer_messung"
    assert modul.PRUEFGUT == tmp_path / "docs" / "belege" / "pruefreihe2" / "v4a"
