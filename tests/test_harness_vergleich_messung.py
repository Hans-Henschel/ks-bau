"""E0: provided/unknown nicht aus totalCost erraten; USD, keine Mio-Verwechslung."""
import pytest


@pytest.mark.parametrize("kindname", ["cli_adapter.verbrauch", "opencode.llm"])
def test_huellen_mit_kosten_zaehlt_kinder_je_trace(kindname):
    # Naechster: test_e0_main_offline_beleg_und_kontrollierte_probe;
    # nur hier traegt das Kind positive Kosten, nicht die Adapter-Huelle.
    from datetime import datetime
    from scripts import harness_vergleich_messung as m
    zeit = "2026-12-03T00:00:00+00:00"
    daten = [
        {"id": "huelle-" + spur, "traceId": spur, "name": "cli_adapter.run",
         "startTime": zeit, "metadata": {"cli": "pi"}}
        for spur in ("bezahlt", "null", "fehlt")]
    daten.extend([
        {"id": "kind", "traceId": "bezahlt", "name": kindname,
         "startTime": zeit, "totalCost": .25, "costDetails": {"total": .25}},
        {"id": "kind-null", "traceId": "null", "name": kindname,
         "startTime": zeit, "costDetails": {"total": 0}},
        {"id": "fremd", "traceId": "andere-spur", "name": kindname,
         "startTime": zeit, "totalCost": 5},
        {"id": "ohne-trace", "name": "cli_adapter.run", "startTime": zeit,
         "metadata": {"cli": "pi"}},
        {"id": "kind-ohne-trace", "name": kindname, "startTime": zeit, "totalCost": 5}])
    r = m.messen(daten, {}, datetime.fromisoformat("2026-12-04T00:00:00+00:00"))
    # E2 R3 ergaenzt die Preis-/Token-Luecken, die bisherige Kostenzusicherung bleibt exakt.
    assert r["stichprobe_huellen"]["pi"] == {
        "n": 4, "mit_kosten": 1, "ohne_trace_id": 1,
        "mit_tokens": 0, "preis_fehlt": 0, "messluecke": 0, "kostenluecken": []}
    assert "Kind-Beobachtungen" in r["huellen_kosten_zaehlung"]


@pytest.mark.parametrize("harness", ["pi", "opencode", "claude", "agy"])
def test_laeufe_mit_tokens_weisen_preis_fehlt_und_messluecke_aus(harness, capsys):
    # Naechster: test_huellen_mit_kosten_zaehlt_kinder_je_trace prueft nur Kosten > 0.
    # Nur hier: echter Messpfad nennt fehlende Preise am Lauf statt stiller Nullkosten.
    from datetime import datetime
    from scripts import harness_vergleich_messung as m
    zeit = "2026-12-03T00:00:00+00:00"
    daten = []
    for spur, modell, kosten in [
            ("ohne-preis", "unbekannt/modell", None),
            ("mit-preis", "bekannt/modell", None),
            ("nullkosten", "bekannt/modell", 0),
            ("bezahlt", "bekannt/modell", .25)]:
        daten.extend([
            {"id": "huelle-" + spur, "traceId": spur, "name": "cli_adapter.run",
             "startTime": zeit, "metadata": {"cli": harness}},
            {"id": "kind-" + spur, "traceId": spur, "name": "cli_adapter.verbrauch",
             "startTime": zeit, "model": modell, "usageDetails": {"input": 100},
             "totalCost": kosten}])
    preis = {"stufen": [{"bedingung": None, "preise": {"eingabe": 2, "ausgabe": 10}}]}
    r = m.messen(daten, {"bekannt/modell": preis},
                 datetime.fromisoformat("2026-12-04T00:00:00+00:00"))
    s = r["stichprobe_huellen"][harness]
    assert s["mit_kosten"] == 1
    assert s["mit_tokens"] == 4
    assert s["preis_fehlt"] == 1
    assert s["messluecke"] == 2  # Auch gemeldete 0 ist bei Tokens und Preis keine Entwarnung.
    luecken = {z["lauf_id"]: z for z in s["kostenluecken"]}
    assert set(luecken) == {"huelle-ohne-preis", "huelle-mit-preis", "huelle-nullkosten"}
    fehlend = luecken["huelle-ohne-preis"]
    assert fehlend["status"] == "Preis fehlt"
    assert fehlend["modelle"] == ["unbekannt/modell"]
    assert fehlend["kosten_usd"] is None  # Kein erfundener Nullbetrag.
    assert luecken["huelle-mit-preis"]["status"] == "Messluecke: Kosten fehlen trotz Preis"
    assert luecken["huelle-nullkosten"]["status"] == "Messluecke: Kosten fehlen trotz Preis"
    ausgabe = capsys.readouterr().out
    assert "Preis fehlt" in ausgabe and "unbekannt/modell" in ausgabe
    assert "huelle-ohne-preis" in ausgabe and "Messluecke" in ausgabe


def test_teilbepreister_lauf_verdeckt_fehlenden_preis_nicht():
    # Naechster: test_laeufe_mit_tokens_weisen_preis_fehlt_und_messluecke_aus;
    # nur hier hat derselbe Lauf bereits positive Kosten an einem anderen Kind.
    from datetime import datetime
    from scripts import harness_vergleich_messung as m
    zeit = "2026-12-03T00:00:00+00:00"
    daten = [{"id": "huelle", "traceId": "spur", "name": "cli_adapter.run",
              "startTime": zeit, "metadata": {"cli": "pi"}}]
    for ident, modell, kosten in [("bezahlt", "bekannt", .25),
                                  ("offen", "unbekannt", None),
                                  ("auch-offen", "unbekannt", None),
                                  ("messluecke", "bekannt", None)]:
        daten.append({"id": ident, "traceId": "spur", "name": "cli_adapter.verbrauch",
                      "startTime": zeit, "model": modell, "usageDetails": {"total": 100},
                      "totalCost": kosten})
    s = m.messen(daten, {"bekannt": {"stufen": []}},
                 datetime.fromisoformat("2026-12-04T00:00:00+00:00"))["stichprobe_huellen"]["pi"]
    assert (s["mit_kosten"], s["mit_tokens"], s["preis_fehlt"], s["messluecke"]) == (1, 1, 1, 1)
    assert len(s["kostenluecken"]) == 2
    assert {z["status"] for z in s["kostenluecken"]} == {
        "Preis fehlt", "Messluecke: Kosten fehlen trotz Preis"}
    assert all(z["kosten_usd"] is None for z in s["kostenluecken"])


def test_opencode_kinder_ohne_huellen_trace_werden_gezaehlt():
    # Naechster: test_e0_main_offline_beleg_und_kontrollierte_probe;
    # nur hier liegt das Plugin-Kind NICHT im Trace der Adapter-Huelle.
    from datetime import datetime
    from scripts import harness_vergleich_messung as m
    daten = [
        {"id": "huelle", "traceId": "adapter", "name": "cli_adapter.run",
         "startTime": "2026-12-03T00:00:00+00:00", "metadata": {"cli": "opencode"}},
        {"id": "plugin", "traceId": "plugin-spur", "name": "opencode.llm",
         "startTime": "2026-12-03T01:00:00+00:00", "costDetails": {"total": 0},
         "metadata": {"ks_set": "3583", "ks_welle": "E0", "ks_rolle": "bauer"}}]
    r = m.messen(daten, {}, datetime.fromisoformat("2026-12-04T00:00:00+00:00"))
    assert r["opencode"]["n"] == 1
    assert r["opencode"]["plugin_0"] == 1
    assert r["rollen_je_quelle"]["opencode"]["n"] == 2


def test_opencode_stichprobe_juengste_im_fenster_ohne_huelle():
    # Naechster: test_opencode_kinder_ohne_huellen_trace_werden_gezaehlt;
    # nur hier sind Reihenfolge, N-Grenze und Fenster-Ausschluss sichtbar.
    from datetime import datetime, timedelta
    from scripts import harness_vergleich_messung as m
    jetzt = datetime.fromisoformat("2026-12-04T00:00:00+00:00")
    daten = [{"id": str(i), "traceId": str(i), "name": "opencode.llm",
              "startTime": (jetzt - timedelta(minutes=i + 1)).isoformat(),
              "costDetails": {"total": 0}} for i in range(51)]
    for ident, zeit in [("alt", jetzt - timedelta(days=15)), ("zukunft", jetzt)]:
        daten.append({"id": ident, "name": "opencode.llm", "startTime": zeit.isoformat()})
    r = m.messen(list(reversed(daten)), {}, jetzt)
    assert r["opencode"]["n"] == 50
    assert [b["id"] for b in r["opencode"]["kinder"]] == [str(i) for i in range(50)]


def test_plugin_spur_quelle_rolle_und_unbekannte_top_namen():
    # Naechster: test_rolle_je_quelle_zaehlt_spuren_einmal;
    # nur hier teilen unbenannte Kinder die Plugin-Quelle und unbekannte Namen werden ausgewiesen.
    from scripts import harness_vergleich_messung as m
    daten = [
        {"id": "kind", "traceId": "plugin", "name": "werkzeug"},
        {"id": "llm", "traceId": "plugin", "name": "opencode.llm",
         "metadata": {"attributes.langsmith.metadata.ks_rolle": "bauer"}}]
    for i in range(12):
        daten.extend({"id": f"{i}-{j}", "traceId": f"{i}-{j}", "name": f"fremd-{i}"}
                     for j in range(i + 1))
    r = m.rollen_anteile(daten)
    assert r["opencode"] == {"n": 1, "ohne_rolle": 0, "anteil": 0}
    assert r["unbekannt"]["n"] == 78
    assert r["unbekannt"]["haeufigste_namen"] == [
        {"name": f"fremd-{i}", "n": i + 1} for i in range(11, 1, -1)]


def test_opencode_kind_kosten_gegen_listenpreis_abgleich():
    from scripts import harness_vergleich_messung as m
    preis = {"stufen": [{"bedingung": None, "preise": {"eingabe": 2, "ausgabe": 10}}]}
    kinder = [{"id": "eins", "name": "opencode.llm", "model": "opencode/gpt-6.1-sol",
               "usageDetails": {"input": 1000000, "output": 1000000},
               "costDetails": {"total": 9}, "internalModelId": None},
              {"id": "null", "name": "opencode.llm", "model": "opencode/gpt-6.1-sol",
               "usageDetails": {"input": 1000000, "output": 1000000},
               "costDetails": {"total": 0}, "internalModelId": None},
              {"id": "unbekannt", "name": "opencode.llm", "totalCost": 0, "internalModelId": "builtin"}]
    r = m.opencode_abgleich(kinder, {"opencode/gpt-6.1-sol": preis})
    assert r["plugin_0"] == 1
    assert r["herkunft"] == {"provided": 2, "calculated": 0, "unbekannt": 1}
    assert r["kinder"][0]["listenpreis_usd"] == pytest.approx(12)
    assert r["kinder"][0]["abweichung_usd"] == pytest.approx(-3)
    assert r["kinder"][1]["abweichung_usd"] == pytest.approx(-12)
    assert r["kinder"][2]["listenpreis_usd"] is None


def test_direkter_kostenexport_erkennt_calculated_und_plugin_null_mit_definition(tmp_path):
    # Naechster: test_e0_main_offline_beleg_und_kontrollierte_probe;
    # nur hier liefert der belegte ClickHouse-Export provided_cost_details.
    import json
    from pathlib import Path
    from scripts import harness_vergleich_messung as m
    daten = [{"id": "huelle", "traceId": "spur", "name": "cli_adapter.run",
              "startTime": "2026-12-03T00:00:00+00:00", "metadata": {"cli": "opencode"}}]
    for ident, kosten in [("plugin", 0), ("gerechnet", 19)]:
        daten.append({"id": ident, "traceId": "spur", "name": "opencode.llm",
                      "startTime": "2026-12-03T00:00:00+00:00",
                      "model": "opencode/gpt-6.1-sol", "internalModelId": "builtin",
                      "usageDetails": {"input": 1000000, "output": 1000000},
                      "costDetails": {"total": kosten}})
    export = [{"id": "plugin", "trace_id": "spur", "provided_cost_details": {"total": "0"},
               "cost_details": {"total": "0"}, "total_cost": "0"},
              {"id": "gerechnet", "trace_id": "spur", "provided_cost_details": {},
               "cost_details": {"input": "4", "output": "15"}, "total_cost": "19"}]
    eingabe, roh, ausgabe = [tmp_path / n for n in ("daten.json", "kosten.json", "beleg.md")]
    eingabe.write_text(json.dumps(daten), encoding="utf-8")
    roh.write_text(json.dumps(export), encoding="utf-8")
    assert m.main(["--eingabe", str(eingabe), "--kostenexport", str(roh),
                   "--ausgabe", str(ausgabe), "--jetzt", "2026-12-04T00:00:00+00:00",
                   "--quellen", str(Path(__file__).resolve().parents[1] / "tests/fixtures/langfuse_3583")]) == 0
    r = json.loads(ausgabe.read_text(encoding="utf-8").split("```json\n")[1].split("\n```")[0])
    assert r["opencode"]["herkunft"] == {"provided": 1, "calculated": 1, "unbekannt": 0}
    assert r["opencode"]["plugin_0"] == 1
    assert r["opencode"]["kinder"][0]["abweichung_usd"] == -19
    assert r["opencode"]["kinder"][1]["plugin_usd"] is None


def test_rolle_je_quelle_zaehlt_spuren_einmal():
    from scripts import harness_vergleich_messung as m
    r = m.rollen_anteile([
        {"traceId": "a", "name": "cli_adapter.run", "metadata": {"cli": "pi", "rolle": "bauer"}},
        {"traceId": "a", "name": "cli_adapter.verbrauch", "metadata": {"cli": "pi"}},
        {"traceId": "b", "name": "opencode.llm", "metadata": {}}])
    assert r["pi"] == {"n": 1, "ohne_rolle": 0, "anteil": 0}
    assert r["opencode"]["anteil"] == 1


def test_e0_main_offline_beleg_und_kontrollierte_probe(tmp_path):
    import json
    from pathlib import Path
    from scripts import harness_vergleich_messung as m
    daten = [{"id": "huelle", "traceId": "spur", "name": "cli_adapter.run",
              "startTime": "2026-12-03T00:00:00+00:00", "metadata": {"cli": "opencode", "rolle": "bauer"}},
             {"id": "kind", "traceId": "spur", "name": "opencode.llm",
              "startTime": "2026-12-03T00:00:00+00:00", "model": "opencode/gpt-6.1-sol",
              "usageDetails": {"input": 1000000, "output": 1000000},
              "costDetails": {"total": 0}, "internalModelId": None}]
    eingabe = tmp_path / "eingabe.json"
    eingabe.write_text(json.dumps(daten), encoding="utf-8")
    probe = tmp_path / "probe.json"
    probe.write_text(json.dumps({"observation": {"id": "kontrolliert", "internalModelId": "eigene", "totalCost": 12},
                                 "eigene_definition_id": "eigene", "erwartete_kosten_usd": 12}), encoding="utf-8")
    ausgabe = tmp_path / "beleg.md"
    assert m.main(["--eingabe", str(eingabe), "--probe", str(probe), "--ausgabe", str(ausgabe),
                   "--quellen", str(Path(__file__).resolve().parents[1] / "tests/fixtures/langfuse_3583"),
                   "--jetzt", "2026-12-04T00:00:00+00:00"]) == 0
    text = ausgabe.read_text(encoding="utf-8")
    assert "kein Live-Beleg" in text
    r = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert r["opencode"]["plugin_0"] == 1
    # V7: Keine Lockerung: 1 Mio Eingabe > 272000; Fixture liefert 4/15,
    # also exakt 19 USD statt der bisher faelschlich erwarteten Basis-12.
    assert r["opencode"]["kinder"][0]["listenpreis_usd"] == 19
    assert r["opencode"]["kinder"][0]["abweichung_usd"] == -19
    assert r["vorrang"]["status"] == "eigen gewinnt"
    assert r["rollen_je_quelle"]["opencode"]["n"] == 1


def test_e0_blocker_schreibt_beleg_ohne_erfundene_messwerte(tmp_path, monkeypatch):
    # Fehler: fehlender Zugang beendet main bisher ohne den zugesagten Beleg.
    # Naechster Test: test_e0_main_offline_beleg_und_kontrollierte_probe
    # prueft nur den erfolgreichen Offline-Lauf, nicht den echten GET-Ausfall.
    from scripts import harness_vergleich_messung as m
    from scripts import spuren_backend as sb
    import json
    def api(*args):
        raise sb.SpurenBackendFehler("Langfuse-Zugang unvollstaendig")
    monkeypatch.setattr(sb, "_anfrage", api)
    ausgabe = tmp_path / "blocker.md"
    assert m.main(["--ausgabe", str(ausgabe)]) == 3
    text = ausgabe.read_text(encoding="utf-8")
    r = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert r["status"] == "blockiert"
    assert "Langfuse-Zugang unvollstaendig" in r["grund"]
    assert "opencode" not in r  # Keine erfundenen n=0 oder Erfolgsquoten.
    assert "nicht gemessen" in text


def test_teilaufschluesselung_gibt_keinen_gegenwert(capsys):
    # Naechster: test_unmessbare_plugin_abweichung_zaehlt_laut;
    # nur hier sind Einzelwerte vorhanden, aber ihre Summe liegt unter total.
    from scripts import harness_vergleich_messung as m
    preis = {"stufen": [{"bedingung": None, "preise": {"eingabe": 2, "ausgabe": 10}}]}
    usage = {"total": 1000, "input": 200, "output": 100}
    assert m.listenpreis_kosten(usage, preis) is None
    kinder = [{"id": "teilweise", "name": "opencode.llm", "model": "zen",
               "usageDetails": usage, "costDetails": {"total": .01}}]
    r = m.opencode_abgleich(kinder, {"zen": preis})
    assert r["abweichung_messbar"] == 0
    assert r["abweichung_nicht_messbar"] == 1
    assert r["kinder"][0]["listenpreis_usd"] is None
    assert r["kinder"][0]["abweichung_usd"] is None
    assert r["kinder"][0]["messluecke"] == "Usage nicht vollstaendig bepreisbar"
    assert "Usage nicht vollstaendig bepreisbar" in capsys.readouterr().out


def test_unmessbare_plugin_abweichung_zaehlt_laut(capsys):
    # Naechster: test_opencode_kind_kosten_gegen_listenpreis_abgleich;
    # nur hier fehlt die Aufschluesselung wie im belegten Live-Kind.
    from scripts import harness_vergleich_messung as m
    preis = {"stufen": [{"bedingung": None, "preise": {"eingabe": 2, "ausgabe": 10}}]}
    kinder = [{"id": "nur-total", "name": "opencode.llm", "model": "zen",
               "usageDetails": {"input": 0, "output": 0, "total": 156483},
               "costDetails": {"total": .03998061}}]
    r = m.opencode_abgleich(kinder, {"zen": preis})
    assert r["abweichung_messbar"] == 0
    assert r["abweichung_nicht_messbar"] == 1
    assert r["kinder"][0]["messluecke"] == "Usage nicht vollstaendig bepreisbar"
    assert "nicht messbar" in capsys.readouterr().out
