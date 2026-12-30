"""E1: echte Quellen-Fixtures; nur Netz und Langfuse werden ersetzt."""
import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from scripts import langfuse_modelle as m

BELEGE = Path(__file__).resolve().parents[1] / "tests/fixtures/langfuse_3583"
JETZT = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)


def quellen(url):
    if url == m.OPENCODE_URL:
        return json.loads((BELEGE / "oc_models.json").read_text(encoding="utf-8"))
    if url == m.MODELSDEV_URL:
        return json.loads((BELEGE / "modelsdev_auszug.json").read_text(encoding="utf-8"))
    if url == m.MOAT_URL:
        return (BELEGE / "moat_auszug.md").read_text(encoding="utf-8")
    raise AssertionError(url)


def preise():
    return m.preise_abrufen(holen=quellen, jetzt=JETZT)


@pytest.mark.parametrize("url", [m.OPENCODE_URL, m.MODELSDEV_URL, m.MOAT_URL])
def test_preisabruf_setzt_user_agent(monkeypatch, url):
    # Naechster: test_oeffentlicher_abruf_nutzt_socket_inaktivitaetsgrenze;
    # nur hier wird der Kopf im echten Request fuer jede Preisquelle geprueft.
    from io import BytesIO
    anfragen = []
    text = "<html>Preise</html>" if url == m.MOAT_URL else '{"data": []}'

    def oeffnen(anfrage, **kwargs):
        anfragen.append(anfrage)
        assert isinstance(anfrage, m.urllib.request.Request)
        assert anfrage.full_url == url
        assert anfrage.get_header("User-agent") == "ks-preisabruf/1.0"
        assert kwargs == {"timeout": m.HTTP_ZEITGRENZE_S}
        return BytesIO(text.encode("utf-8"))

    monkeypatch.setattr(m.urllib.request, "urlopen", oeffnen)
    assert m._oeffentlich_holen(url) == (text if url == m.MOAT_URL else {"data": []})
    assert len(anfragen) == 1


def test_gpt_6_1_sol_preis_aus_opencode_json():
    # Vor dem Bau fehlt der Parser; kein Test im Bestand prueft cost.text.
    p = preise()["opencode/gpt-6.1-sol"]
    assert p["stufen"][0]["preise"]["eingabe"] == 2
    assert p["stufen"][0]["preise"]["ausgabe"] == 10
    assert p["preis_quelle"] == "liste"
    assert p["abruf_datum"] == "2026-12-08"
    assert preise()["opencode-go/deepseek-v4.1-flash"]["stufen"][0]["preise"]["ausgabe"] == .6


def test_claude_tabelle_bleibt_quelle_auch_im_vollkatalog(monkeypatch, capsys):
    # Fehler: der volle models.dev-Katalog ueberschreibt den Claude-Alias.
    # Naechster Test: test_gpt_6_1_sol_preis_aus_opencode_json deckt nur Zen ab.
    name = "claude-sonnet-5-5"
    def holen(url):
        daten = quellen(url)
        if url == m.MODELSDEV_URL:
            # Gleiche cost-Form wie die belegten Anbieter; abweichender Preis
            # ist bewusst negativ: fuer Claude gilt ausschliesslich MODELLE.
            daten["anthropic"] = {"models": {name: {"cost": {"input": 99, "output": 199}}}}
        return daten
    katalog = m.preise_abrufen(holen=holen, jetzt=JETZT)
    for alias in (name, "claude/" + name, "anthropic/" + name):
        assert katalog[alias]["stufen"] == m.MODELLE[name]["stufen"]
        assert katalog[alias]["quelle"] == m.PREISQUELLE
        assert katalog[alias]["abruf_datum"] == m.MODELLE[name]["abruf"]
    # W13 E8a-5: die ergaenzten Altpreise dienen nur dem Orca-Leser;
    # keine neue Registerrolle, keine Langfuse-Definition, eine Kopfzeile je Modell.
    assert set(m.NUR_BELEGT).isdisjoint(m.MODELLE)
    assert set(m.NUR_BELEGT).isdisjoint(m._register_modelle())
    for alt in m.NUR_BELEGT:
        assert all(alias not in katalog for alias in
                   (alt, "claude/" + alt, "anthropic/" + alt))
    assert m.NUR_BELEGT["claude-fable-5-1"] == {
        "eingabe": 10.0, "ausgabe": 50.0, "cache_lesen": 0.25,
        "cache_schreiben_5m": 12.50, "cache_schreiben_1h": 20.0}
    capsys.readouterr()
    monkeypatch.setattr(m, "_zugang_zeile", lambda: "Fixture: kein Zugang")
    m._kopf()
    zeilen = capsys.readouterr().out.splitlines()
    for alt in m.NUR_BELEGT:
        assert sum(alt + ": Preise belegt" in z for z in zeilen) == 1


def test_moat_zeile_glm_5_3_flash():
    p = preise()["commandcode/z-ai/glm-5.3-flash"]
    assert p["stufen"][0]["preise"] == {"eingabe": .045, "ausgabe": .15, "cache_lesen": .009}
    assert p["preis_quelle"] == "moat"


def test_fehlendes_modell_preis_fehlt_nie_null(capsys):
    r = m.preise_fuer_namen({"agy/unbekannt": {"huellen": 4}}, preise())
    assert r["preis_fehlt"] == [{"modell": "agy/unbekannt", "huellen": 4, "quelle": m.MODELSDEV_URL + " (Anbieter agy)", "preis_quelle": "fehlt"}]
    assert r["preise"] == {}
    assert "preis_fehlt agy/unbekannt" in capsys.readouterr().out


def test_kontext_stufe_als_zweites_tier():
    p = preise()["opencode/gpt-6.1-sol"]
    b = m.preis_koerper("opencode/gpt-6.1-sol", p, JETZT.isoformat())
    assert len(b["pricingTiers"]) == 2
    assert b["pricingTiers"][0]["isDefault"] is True
    assert b["pricingTiers"][0]["prices"]["input"] == pytest.approx(2e-6)
    t = b["pricingTiers"][1]
    assert t["isDefault"] is False
    assert t["conditions"][0]["value"] == 272000
    assert t["prices"]["input"] == pytest.approx(4e-6)
    assert t["prices"]["output"] == pytest.approx(15e-6)
    terra = preise()["openai/gpt-6.1-terra"]
    assert terra["stufen"][0]["preise"]["eingabe"] == 1
    assert terra["stufen"][1]["preise"]["ausgabe"] == 7.5


def test_aenderung_neue_definition_mit_start_date(monkeypatch):
    name = "opencode/gpt-6.1-sol"
    p = preise()[name]
    alt = m.preis_koerper(name, p, "2026-12-01T00:00:00+00:00")
    alt.update(id="alt", isLangfuseManaged=False)
    alt["pricingTiers"][0]["prices"]["input"] = 1e-6
    kopie = copy.deepcopy(alt)
    anfragen = []
    def api(verb, pfad, umg, koerper=None):
        anfragen.append((verb, pfad, koerper))
        return 201, dict(koerper, id="neu", isLangfuseManaged=False)
    monkeypatch.setattr(m, "_anfrage", api)
    assert m.preise_abgleichen({}, {name: p}, [alt], JETZT.isoformat()) == 1
    assert alt == kopie
    assert anfragen[0][0:2] == ("POST", "/api/public/models")
    # Schema-Beleg: CreateModelRequest SDK start_date -> HTTP startDate (kein Abschwaechen).
    assert anfragen[0][2]["startDate"] == JETZT.isoformat()
    neu = dict(anfragen[0][2], id="neu", isLangfuseManaged=False)
    assert m.preise_abgleichen({}, {name: p}, [neu, alt], JETZT.isoformat()) == 0
    assert len(anfragen) == 1


def test_moat_fehler_faellt_laut_auf_liste_zurueck(capsys):
    def holen(url):
        return "keine Tabelle" if url == m.MOAT_URL else quellen(url)
    p = m.preise_abrufen(holen=holen, jetzt=JETZT)
    assert p["commandcode/z-ai/glm-5.3-flash"]["preis_quelle"] == "liste"
    assert "Zeile nicht gefunden" in capsys.readouterr().out


def test_netzfehler_kein_nullpreis(capsys):
    def holen(url):
        raise OSError("offline")
    p = m.preise_abrufen(holen=holen, jetzt=JETZT)
    r = m.preise_fuer_namen({"opencode/gpt-6.1-sol": {"huellen": 2}}, p)
    assert not r["preise"]
    assert "preis_fehlt" in capsys.readouterr().out


def test_historie_gesamt_dann_inkrementell(tmp_path):
    zustand = tmp_path / "namen.json"
    aufrufe = []
    def lesen(von, bis):
        aufrufe.append((von, bis))
        return iter([
            {"id": "a", "name": "cli_adapter.run", "model": "claude/claude-sonnet-5-5"},
            {"id": "b", "name": "cli_adapter.verbrauch", "model": "openai/gpt-6.1-terra"},
            {"id": "c", "name": "cli_adapter.run", "metadata": {"modell": "agy/unbekannt"}}])
    a = m.namensliste_aktualisieren(zustand, JETZT.isoformat(), lesen)
    b = m.namensliste_aktualisieren(zustand, JETZT.isoformat(), lesen)
    assert aufrufe[0][0] is None
    assert aufrufe[1][0] == JETZT.isoformat()
    assert a["namen"] == b["namen"]
    assert b["namen"]["claude/claude-sonnet-5-5"]["huellen"] == 1
    assert b["namen"]["agy/unbekannt"]["huellen"] == 1


def test_woechentlicher_gesamtlauf_erfasst_spaeten_altimport(tmp_path):
    # Naechster: test_historie_gesamt_dann_inkrementell; nur hier liegt
    # ein erstmals importiertes Modell vor dem Startzeit-Wasserstand.
    pfad = tmp_path / "namen.json"
    aufrufe = []
    alt = {"id": "alt", "name": "cli_adapter.run", "model": "claude/alt"}
    spaet = {"id": "spaet", "name": "cli_adapter.run", "model": "agy/altimport"}
    def lesen(von, bis):
        aufrufe.append(von)
        return [alt, spaet] if von is None and len(aufrufe) > 1 else [alt]
    m.namensliste_aktualisieren(pfad, "2026-12-01T00:00:00+00:00", lesen)
    m.namensliste_aktualisieren(pfad, "2026-12-07T00:00:00+00:00", lesen)
    r = m.namensliste_aktualisieren(pfad, "2026-12-08T00:00:00+00:00", lesen)
    assert aufrufe == [None, "2026-12-01T00:00:00+00:00", None]
    assert r["namen"]["agy/altimport"]["huellen"] == 1
    assert r["namen"]["claude/alt"]["huellen"] == 1
    assert r["vollstaendig_bis"] == "2026-12-08T00:00:00+00:00"


def test_langfuse_schreibfehler_stoppt_sofort(monkeypatch):
    aufrufe = []
    def api(*args):
        aufrufe.append(args)
        return 500, None
    monkeypatch.setattr(m, "_anfrage", api)
    with pytest.raises(m.PreisAbgleichFehler):
        m.preise_abgleichen({}, preise(), [], JETZT.isoformat())
    assert len(aufrufe) == 1


def test_taeglich_echter_ablauf_alle_namen_und_zweite_runde(tmp_path, monkeypatch):
    from scripts import spuren_backend as sb
    definitionen = []
    posts = []
    beob = [{"id": "eins", "name": "cli_adapter.run", "model": "opencode/gpt-6.1-sol"},
            {"id": "zwei", "name": "cli_adapter.verbrauch", "model": "commandcode/z-ai/glm-5.3-flash"},
            {"id": "drei", "name": "cli_adapter.run", "model": "agy/unbekannt"},
            {"id": "vier", "name": "cli_adapter.run", "model": "claude/claude-sonnet-5-5"}]
    def api(verb, pfad, umg, koerper=None):
        if verb == "GET":
            return 200, {"data": definitionen, "meta": {"totalPages": 1}}
        assert verb == "POST"
        posts.append(koerper)
        neu = dict(koerper, id=str(len(posts)), isLangfuseManaged=False)
        definitionen.append(neu)
        return 201, neu
    monkeypatch.setattr(m, "_umgebung", lambda: {})
    monkeypatch.setattr(m, "_anfrage", api)
    monkeypatch.setattr(m, "_oeffentlich_holen", quellen)
    monkeypatch.setattr(sb, "_anfrage", lambda *a: {"data": beob, "meta": {}})
    namen, bericht = tmp_path / "namen.json", tmp_path / "bericht.json"
    assert m.taeglich(namen, bericht) == 0  # #3583: preis_fehlt ohne Verlust ist kein Fehler.
    r = json.loads(bericht.read_text(encoding="utf-8"))
    assert len(posts) == 4
    assert r["preis_fehlt"][0]["modell"] == "agy/unbekannt"
    assert r["zaehlung"]["agy/unbekannt"]["huellen"] == 1
    assert r["zaehlung"]["claude/claude-sonnet-5-5"]["huellen"] == 1
    assert all("startDate" in p for p in posts)
    assert m.taeglich(namen, bericht) == 0
    assert len(posts) == 4
    assert json.loads(namen.read_text(encoding="utf-8"))["namen"]["agy/unbekannt"]["huellen"] == 1


def test_cursor_wiederholung_verliert_keinen_wasserstand(tmp_path, monkeypatch):
    from scripts import spuren_backend as sb
    monkeypatch.setattr(sb, "_anfrage", lambda *a: {"data": [], "meta": {"cursor": "gleich"}})
    pfad = tmp_path / "namen.json"
    with pytest.raises(m.PreisAbgleichFehler, match="Cursor wiederholt"):
        m.namensliste_aktualisieren(pfad, JETZT.isoformat())
    assert not pfad.exists()


def test_historische_version_ist_keine_dublette(monkeypatch):
    class Uhr:
        @staticmethod
        def now(tz):
            return JETZT
    monkeypatch.setattr(m, "datetime", Uhr, raising=False)
    definitionen = [{"modelName": "sol", "id": "builtin", "isLangfuseManaged": True},
                    {"modelName": "sol", "id": "alt", "startDate": "2026-12-01T00:00:00+00:00"},
                    {"modelName": "sol", "id": "neu", "startDate": "2026-12-08T00:00:00+00:00"}]
    assert [d["id"] for d in m._definitionen("sol", definitionen)] == ["neu"]


def test_http_startdate_entspricht_sdk_schema():
    from langfuse.api.models.types.create_model_request import CreateModelRequest
    from langfuse.api.core.jsonable_encoder import jsonable_encoder
    name = "opencode/gpt-6.1-sol"
    b = m.preis_koerper(name, preise()[name], JETZT.isoformat())
    from langfuse.api.commons.types.pricing_tier_input import PricingTierInput
    from langfuse.api.commons.types.pricing_tier_usage_condition_input import PricingTierUsageConditionInput
    # SDK-Konstruktoren nehmen snake_case; erst jsonable_encoder bildet HTTP-Aliase.
    tiers = [PricingTierInput(name=t["name"], is_default=t["isDefault"], priority=t["priority"],
                             prices=t["prices"], conditions=[PricingTierUsageConditionInput(
                                 usage_detail_pattern=c["usageDetailPattern"], operator=c["operator"],
                                 value=c["value"], case_sensitive=c["caseSensitive"])
                                 for c in t["conditions"]]) for t in b["pricingTiers"]]
    sdk = CreateModelRequest(model_name=b["modelName"], match_pattern=b["matchPattern"],
                             unit="TOKENS", start_date=JETZT, pricing_tiers=tiers)
    roh = jsonable_encoder(sdk)
    assert "startDate" in b and "start_date" not in b
    assert datetime.fromisoformat(roh["startDate"].replace("Z", "+00:00")) == JETZT
    assert roh["pricingTiers"] == b["pricingTiers"]


def test_beispielnamen_ohne_historie_im_tagesbericht(tmp_path, monkeypatch):
    # Naechster: test_taeglich_echter_ablauf_alle_namen_und_zweite_runde;
    # nur hier ist die Historie leer (Beispiel 1 muss trotzdem gelten).
    class Uhr:
        @staticmethod
        def now(tz):
            return JETZT

        fromisoformat = staticmethod(datetime.fromisoformat)
    monkeypatch.setattr(m, "datetime", Uhr)
    monkeypatch.setattr(m, "_umgebung", lambda: {})
    monkeypatch.setattr(m, "beobachtungen_holen", lambda *a: iter([]))
    monkeypatch.setattr(m, "_oeffentlich_holen", quellen)
    monkeypatch.setattr(m, "_alle_definitionen", lambda *a: [])
    monkeypatch.setattr(m, "_anfrage", lambda *a: (201, {"id": "neu"}))
    bericht = tmp_path / "bericht.json"
    assert m.taeglich(tmp_path / "namen.json", bericht) == 0
    r = json.loads(bericht.read_text(encoding="utf-8"))
    for name in ("opencode/gpt-6.1-sol", "opencode-go/deepseek-v4.1-flash",
                 "commandcode/z-ai/glm-5.3-flash"):
        assert name in r["preise"]
    assert r["frische_hinweise"]
    assert all(z["art"] == "statische_claude_tabelle" for z in r["frische_hinweise"])


def test_opencode_ausfall_keine_modelsdev_ersatzquelle(capsys):
    # Naechster: test_netzfehler_kein_nullpreis; hier nur opencode offline,
    # models.dev erreichbar: der Ersatzpreis darf den Ausfall nicht verdecken.
    def holen(url):
        if url == m.OPENCODE_URL:
            raise OSError("offline")
        return quellen(url)
    r = m.preise_fuer_namen({"opencode/gpt-6.1-sol": {"huellen": 2}},
                           m.preise_abrufen(holen=holen, jetzt=JETZT))
    assert "opencode/gpt-6.1-sol" not in r["preise"]
    assert any(z["modell"] == "opencode/gpt-6.1-sol" and z["quelle"] == m.OPENCODE_URL
               for z in r["preis_fehlt"])
    assert m.OPENCODE_URL in capsys.readouterr().out


def test_opencode_kind_alias_trifft_definition(monkeypatch):
    # Naechster: test_aenderung_neue_definition_mit_start_date prueft nur Zen-ID.
    katalog = preise()
    namen = {n: {"huellen": 0} for n in ("z-ai/glm-5.3-flash", "deepseek/deepseek-v4.1-flash")}
    r = m.preise_fuer_namen(namen, katalog)
    assert not r["preis_fehlt"]
    posts = []
    def api(verb, pfad, umg, koerper):
        posts.append(koerper)
        return 201, {"id": str(len(posts))}
    monkeypatch.setattr(m, "_anfrage", api)
    m.preise_abgleichen({}, r["preise"], [], JETZT.isoformat())
    for name in namen:
        assert m.passende_definition(name, posts, JETZT.isoformat()) is not None
        assert r["preise"][name] == katalog["opencode/" + name.split("/")[-1]]


def test_oeffentlicher_abruf_nutzt_socket_inaktivitaetsgrenze(monkeypatch):
    # Naechster: test_netzfehler_kein_nullpreis prueft nicht den echten urlopen-Weg.
    aufrufe = []
    def oeffnen(url, **kwargs):
        aufrufe.append(kwargs)
        raise TimeoutError("kein Lebenszeichen")
    monkeypatch.setattr(m.urllib.request, "urlopen", oeffnen)
    with pytest.raises(TimeoutError):
        m._oeffentlich_holen(m.OPENCODE_URL)
    assert aufrufe == [{"timeout": m.HTTP_ZEITGRENZE_S}]


def test_fremde_stufe_traegt_dieselben_preis_schluessel_wie_default(monkeypatch):
    # Naechster: test_aenderung_neue_definition_mit_start_date; nur hier
    # fremder Schluesselsatz und Alias-Ergaenzung aus derselben Flex-Stufe.
    name = "gpt-5.4-nano"
    info = {"stufen": [{"name": "Standard", "bedingung": None,
                       "preise": {"eingabe": .2, "ausgabe": 1.25, "cache_lesen": .02}}]}
    alt = m.preis_koerper(name, info, "2026-12-01T00:00:00Z")
    flex = {"name": "Flex", "isDefault": False, "priority": 1,
            "conditions": [{"usageDetailPattern": "service_tier", "operator": "eq", "value": "flex"}],
            # Synthetischer Shape-Fall, keine Live-Preisbehauptung.
            "prices": {"input": .1e-6, "output": .625e-6,
                       "input_cache_read": .01e-6,
                       **{f"extra_{i}": 9e-6 for i in range(8)}}}
    alt["pricingTiers"].append(flex)
    alt["pricingTiers"][0]["prices"]["input"] = 99e-6
    kopie = copy.deepcopy(alt)
    posts = []
    def api(verb, pfad, umg, koerper):
        posts.append(koerper)
        return 201, {"id": "neu"}
    monkeypatch.setattr(m, "_anfrage", api)
    assert m.preise_abgleichen({}, {name: info}, [alt], JETZT.isoformat()) == 1
    default, fremd = posts[0]["pricingTiers"]
    assert set(fremd["prices"]) == set(default["prices"])
    assert fremd["prices"]["input_tokens"] == flex["prices"]["input"]
    assert fremd["prices"]["cache_read_input_tokens"] == flex["prices"]["input_cache_read"]
    assert fremd["conditions"] == flex["conditions"]
    assert fremd["priority"] == flex["priority"]
    assert alt == kopie
    # Wiederholung bleibt idempotent auch mit projizierter fremder Stufe.
    assert m.preise_abgleichen({}, {name: info}, posts, JETZT.isoformat()) == 0


def test_koerper_mit_ungleichen_stufen_schluesseln_wird_vor_post_laut_abgelehnt(monkeypatch):
    # Naechster: test_langfuse_schreibfehler_stoppt_sofort; hier darf selbst
    # der erste POST nicht passieren (eigene Stufen ungleich).
    info = copy.deepcopy(preise()["opencode/gpt-6.1-sol"])
    info["stufen"][1]["preise"]["input_cache_creation_neu"] = 3
    posts = []
    monkeypatch.setattr(m, "_anfrage", lambda *a: (posts.append(a) or (201, {"id": "neu"})))
    with pytest.raises(m.PreisAbgleichFehler, match="Preis-Schluessel"):
        m.preise_abgleichen({}, {"opencode/gpt-6.1-sol": info}, [], JETZT.isoformat())
    assert posts == []


def test_fremde_stufen_bekommen_eindeutige_prioritaet_hinter_eigenen(monkeypatch):
    # F3 / Plan E1: fehlende/abweichende Preisversionen mit startDate anlegen.
    # Naechster: test_fremde_stufe_traegt_dieselben_preis_schluessel_wie_default;
    # dort nur eine eigene Stufe, daher keine Prioritaetskollision.
    info = preise()["opencode/gpt-6.1-sol"]
    alt = m.preis_koerper("m", info, "2026-12-01T00:00:00Z")
    eigene = len(alt["pricingTiers"])
    for name in ("Fast mode - Large context", "Flex"):
        fremd = copy.deepcopy(alt["pricingTiers"][1])
        fremd.update(name=name, priority=1,
                     conditions=[{"usageDetailPattern": "service_tier", "operator": "eq", "value": name}])
        alt["pricingTiers"].append(fremd)
    alt["pricingTiers"][0]["prices"]["input"] = 99
    vorher = copy.deepcopy(alt)
    posts = []
    monkeypatch.setattr(m, "_anfrage", lambda *a: (posts.append(a[-1]) or (201, {"id": "neu"})))
    assert m.preise_abgleichen({}, {"m": info}, [alt], JETZT.isoformat()) == 1
    stufen = posts[0]["pricingTiers"]
    assert [t["priority"] for t in stufen] == list(range(len(stufen)))
    for erzeugt, original in zip(stufen[eigene:], vorher["pricingTiers"][eigene:]):
        assert erzeugt == dict(original, priority=erzeugt["priority"])
    assert alt == vorher
    assert m.preise_abgleichen({}, {"m": info}, posts, JETZT.isoformat()) == 0


@pytest.mark.parametrize("weg", ["taeglich", "anlegen_neu", "anlegen_version"])
@pytest.mark.parametrize("fehler", ["priority", "name", "bedingung", "default_fehlt",
                                    "default_doppelt", "default_priority",
                                    "default_bedingung", "nicht_default_null"])
def test_koerper_mit_doppelter_prioritaet_oder_name_stoppt_vor_post(monkeypatch, weg, fehler):
    # F3 / Plan E1: Ein Schreibfehler stoppt den Abgleich vor dem naechsten POST.
    # Naechster: test_koerper_mit_ungleichen_stufen_schluesseln_wird_vor_post_laut_abgelehnt;
    # gleiche Schluessel genuegen nicht: Langfuse prueft auch Stufen-Metadaten.
    info = preise()["opencode/gpt-6.1-sol"]
    koerper = m.preis_koerper("m", info, JETZT.isoformat())
    standard, kontext = koerper["pricingTiers"]
    if fehler == "priority":
        duplikat = copy.deepcopy(kontext)
        duplikat["name"] = "Fast"
        koerper["pricingTiers"].append(duplikat)
    elif fehler == "name":
        kontext["name"] = standard["name"]
    elif fehler == "bedingung":
        kontext["conditions"] = []
    elif fehler == "default_fehlt":
        standard["isDefault"] = False
    elif fehler == "default_doppelt":
        kontext["isDefault"] = True
    elif fehler == "default_priority":
        standard["priority"] = 3
    elif fehler == "default_bedingung":
        standard["conditions"] = copy.deepcopy(kontext["conditions"])
    else:
        kontext["priority"] = 0
    posts = []
    monkeypatch.setattr(m, "_anfrage", lambda *a: (posts.append(a) or (201, {"id": "neu"})))
    if weg == "taeglich":
        monkeypatch.setattr(m, "preis_koerper", lambda *a: koerper)
        aufruf = lambda: m.preise_abgleichen({}, {"m": info}, [], JETZT.isoformat())
    else:
        monkeypatch.setattr(m, "_koerper", lambda *a: koerper)
        monkeypatch.setattr(m, "_alle_definitionen", lambda *a: [] if weg == "anlegen_neu" else [{}])
        monkeypatch.setattr(m, "_definitionen", lambda *a: [] if weg == "anlegen_neu" else [{}])
        monkeypatch.setattr(m, "_vergleich", lambda *a: (False, []))
        aufruf = lambda: m._anlegen({}, ["m"])
    with pytest.raises(m.PreisAbgleichFehler):
        aufruf()
    assert posts == []


def test_fremde_stufe_ohne_preis_alias_stoppt_vor_post(monkeypatch):
    # Naechster: test_fremde_stufe_traegt_dieselben_preis_schluessel_wie_default;
    # fehlender Alias darf keinen Default-Preis als Flex-Preis erfinden.
    info = preise()["opencode/gpt-6.1-sol"]
    alt = m.preis_koerper("m", info, "2026-12-01T00:00:00Z")
    alt["pricingTiers"][0]["prices"]["input"] = 99
    alt["pricingTiers"].append({"name": "Flex", "isDefault": False, "priority": 9,
                                "conditions": [], "prices": {"output": 1e-6}})
    posts = []
    monkeypatch.setattr(m, "_anfrage", lambda *a: (posts.append(a) or (201, {"id": "neu"})))
    with pytest.raises(m.PreisAbgleichFehler, match="Preis-Schluessel"):
        m.preise_abgleichen({}, {"m": info}, [alt], JETZT.isoformat())
    assert posts == []


def lauf(tmp_path, monkeypatch, capsys, modelle, holen=quellen):
    """taeglich mit Attrappen fuer Netz und Langfuse; (Exit, Bericht, Ausgabezeilen)."""
    monkeypatch.setattr(m, "_umgebung", lambda: {})
    monkeypatch.setattr(m, "beobachtungen_holen", lambda *a: iter(
        [{"id": n, "name": "cli_adapter.run", "model": n} for n in modelle]))
    monkeypatch.setattr(m, "_oeffentlich_holen", holen)
    monkeypatch.setattr(m, "_alle_definitionen", lambda *a: [])
    monkeypatch.setattr(m, "_anfrage", lambda *a: (201, {"id": "neu"}))
    capsys.readouterr()
    bericht = tmp_path / "bericht.json"
    rc = m.taeglich(tmp_path / "namen.json", bericht)
    return rc, json.loads(bericht.read_text(encoding="utf-8")), capsys.readouterr().out.splitlines()


def test_unbekannter_name_ohne_vorbericht_exit_0(tmp_path, monkeypatch, capsys):
    rc, r, zeilen = lauf(tmp_path, monkeypatch, capsys, ["agy/unbekannt"])
    assert rc == 0
    assert [z["modell"] for z in r["preis_fehlt"]] == ["agy/unbekannt"]
    assert r["preis_verloren"] == [] and r["preis_fehlt_neu"] == []
    assert zeilen[-1] == (
        "Preise: %d vorhanden, 1 ohne Listenpreis, neu ohne Preis: 0 (keine), verloren: 0 (keine)"
        " - kein Vergleich moeglich: letzter Bericht fehlt" % len(r["preise"]))


def test_zweiter_lauf_gleicher_name_nicht_neu(tmp_path, monkeypatch, capsys):
    lauf(tmp_path, monkeypatch, capsys, ["agy/unbekannt"])
    rc, r, zeilen = lauf(tmp_path, monkeypatch, capsys, ["agy/unbekannt"])
    assert rc == 0
    assert r["preis_fehlt_neu"] == [] and r["preis_verloren"] == []
    assert zeilen[-1].endswith("neu ohne Preis: 0 (keine), verloren: 0 (keine)")


def test_neue_namen_hoechstens_zehn_in_schlusszeile(tmp_path, monkeypatch, capsys):
    lauf(tmp_path, monkeypatch, capsys, [])
    modelle = ["agy/neu-%02d" % i for i in range(12)]
    rc, r, zeilen = lauf(tmp_path, monkeypatch, capsys, modelle)
    assert rc == 0
    assert r["preis_fehlt_neu"] == modelle
    assert zeilen[-1].endswith(
        "neu ohne Preis: 12 (%s, und 2 weitere), verloren: 0 (keine)" % ", ".join(modelle[:10]))


def test_preis_im_vorbericht_jetzt_ohne_exit_1(tmp_path, monkeypatch, capsys):
    name = "openai/gpt-6.1-terra"

    def ohne_openai(url):
        daten = quellen(url)
        if url == m.MODELSDEV_URL:
            del daten["openai"]
        return daten

    rc, r, _ = lauf(tmp_path, monkeypatch, capsys, [name])
    assert rc == 0 and name in r["preise"]
    rc, r, zeilen = lauf(tmp_path, monkeypatch, capsys, [name], ohne_openai)
    assert rc == 1
    assert r["preis_verloren"] == [name]
    assert r["preis_fehlt_neu"] == []
    assert zeilen[-1].endswith("verloren: 1 (%s)" % name)


def test_beispielname_ohne_preis_exit_1(tmp_path, monkeypatch, capsys):
    def ohne_zen(url):
        if url == m.OPENCODE_URL:
            raise OSError("offline")
        return quellen(url)

    rc, r, zeilen = lauf(tmp_path, monkeypatch, capsys, [], ohne_zen)
    assert rc == 1
    assert "opencode/gpt-6.1-sol" in r["preis_verloren"]
    assert zeilen[-1].startswith("Preise: ")
    assert "opencode/gpt-6.1-sol" in zeilen[-1].split("verloren: ")[1]


@pytest.mark.parametrize("inhalt", [b"{kaputt", b"\xff\xfe", b"[]", b'{"preise": {}}',
                                    b'{"preise": {}, "preis_fehlt": [1]}'])
def test_unlesbarer_vorbericht_kein_absturz(tmp_path, monkeypatch, capsys, inhalt):
    (tmp_path / "bericht.json").write_bytes(inhalt)
    rc, r, zeilen = lauf(tmp_path, monkeypatch, capsys, ["agy/unbekannt"])
    assert rc == 0
    assert r["preis_fehlt_neu"] == []
    assert zeilen[-1].startswith("Preise: ")
    assert zeilen[-1].endswith("kein Vergleich moeglich: letzter Bericht unlesbar")


def test_moat_ausfall_steht_in_schlusszeile(tmp_path, monkeypatch, capsys):
    """Der Rueckfall auf den Listenpreis verliert keinen Namen, der Ausfall muss trotzdem sichtbar sein.

    Naechster: test_netzfehler_kein_nullpreis prueft nur den Abruf, nicht die Schlusszeile.
    """
    lauf(tmp_path, monkeypatch, capsys, [])

    def ohne_moat(url):
        if url == m.MOAT_URL:
            raise OSError("offline")
        return quellen(url)
    rc, _r, zeilen = lauf(tmp_path, monkeypatch, capsys, [], holen=ohne_moat)
    assert rc == 0
    assert zeilen[-1].endswith("Preisquelle nicht lesbar: " + m.MOAT_URL)
