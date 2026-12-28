"""W-MW-1a: erfundene Metadaten, kein Gespraech und kein Netz.

V5-Abweichung: expliziter Router-Auftrag verlangt gemeinsamen seriellen Lauf
mit Trace-/Bericht-Tests; hier keine Prozesse oder zeitabhaengige Assertions.
"""
import contextlib
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest
import yaml

import cli_adapter as ca
import sitzungs_verbrauch as sv
import spuren_backend as sb


@pytest.fixture
def welt(tmp_path):
    ziel = tmp_path / "worktrees" / "5533"
    projects = tmp_path / "projects"
    projekt = projects / re.sub(r"[^a-zA-Z0-9-]", "-", str(ziel).replace("\\", "/"))
    projekt.mkdir(parents=True)
    return ziel, projects, projekt


def zeile(ziel, ident="m1", sek=1, output=7, model="claude-sonnet-5-6"):
    return {"cwd": str(ziel), "entrypoint": "orca", "type": "assistant",
            "timestamp": "2026-12-25T10:00:%02dZ" % sek,
            "message": {"id": ident, "model": model, "usage": {
                "input_tokens": 3, "output_tokens": output,
                "cache_read_input_tokens": 11, "cache_creation_input_tokens": 18,
                "cache_creation": {"ephemeral_5m_input_tokens": 5,
                                   "ephemeral_1h_input_tokens": 13}}}}


def spur(pfad, *zeilen):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")


@pytest.fixture
def sender(monkeypatch):
    """Nur SDK/Netzgrenze ersetzt, echte _mit_trace/_verbrauch_in_spur laufen."""
    import lauf_kosten
    huellen, generationen, vorhanden = [], [], []
    aktuell = {}
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    monkeypatch.setattr(ca, "_trace_versand_nutzbar", lambda: True)
    import otel_collector
    monkeypatch.setattr(otel_collector, "ensure_dienst", lambda **kw: {"zustand": "antwortet"})
    monkeypatch.setattr(ca, "_traceparent", lambda: None)
    monkeypatch.setattr(ca, "_faden_als_otel_kontext", lambda *a: False)
    for name in ("_LETZTER_LAUF", "_TRACEPARENT", "_HUELLE_FADEN"):
        monkeypatch.setattr(ca, name, {})
    monkeypatch.setattr(lauf_kosten, "kontingent_stand", lambda *a, **k: "")
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: (vorhanden[:], False))

    def traceable(**kw):
        assert kw == {"name": ca.TRACE_NAME, "run_type": "chain"}

        def dekorieren(fn):
            def run(**felder):
                extra = felder.pop("langsmith_extra")
                meta = dict(extra["metadata"])
                huellen.append(meta)
                aktuell["lauf"] = SimpleNamespace(add_metadata=meta.update)
                output = fn(**felder)
                vorhanden.append({"extra": {"metadata": dict(meta)}, "output": output})
            return run
        return dekorieren

    @contextlib.contextmanager
    def trace(**kw):
        assert kw["run_type"] == "llm"
        g = dict(kw)
        generationen.append(g)
        yield SimpleNamespace(end=lambda **out: g.update(out))

    sdk = SimpleNamespace(traceable=traceable, trace=trace,
                          get_current_run_tree=lambda: aktuell["lauf"])
    monkeypatch.setitem(sys.modules, "langsmith", sdk)
    return huellen, generationen, vorhanden


def test_fortgesetzte_nachricht_zaehlt_beim_zweiten_landen_nicht_erneut(welt, sender):
    """Zwei Landungen mit wachsender ID; keine Zusage fuer deren spaeten Rest."""
    ziel, projects, projekt = welt
    pfad = projekt / "s.jsonl"
    spur(pfad, zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    spur(pfad, zeile(ziel), zeile(ziel, sek=2, output=19),
         zeile(ziel, ident="m2", sek=3, output=23))
    sv.schreiben(5533, ziel, projects=projects)
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [7, 23]
    assert [h["verbrauch_bis"] for h in sender[0]] == [
        "2026-12-25T10:00:01+00:00", "2026-12-25T10:00:03+00:00"]


@pytest.mark.parametrize("tief", [False, True])
@pytest.mark.parametrize("sdk", [False, True])
def test_helfer_mit_anderem_startordner_folgt_der_elternsitzung(welt, tief, sdk):
    """Eltern bestimmen Ticket/sdk-cli auch bei tiefer Ablage; keine Fremdharnesses."""
    ziel, projects, projekt = welt
    eltern = zeile(ziel, ident="eltern")
    if sdk:
        eltern["entrypoint"] = "sdk-cli"
    spur(projekt / "s.jsonl", eltern)
    kind = zeile(ziel / "scripts", ident="kind")
    kind["entrypoint"] = "sdk-cli"  # Bekanntes Elternteil entscheidet allein.
    ort = projekt / "s" / "subagents"
    if tief:
        ort = ort / "workflows" / "erfunden"
    spur(ort / "agent-x.jsonl", kind)
    e = sv.lesen(ziel, projects=projects)
    assert [(g["rolle"], g["nachrichten"]) for g in e["gruppen"]] == (
        [] if sdk else [("hauptsitzung", 1), ("helfer", 1)])


@pytest.mark.parametrize("defekt", [None, "rolle", "model", "verbrauch_bis"])
def test_alter_sammel_dienst_fuehrt_nicht_zu_doppeltem_schreiben(welt, sender, monkeypatch, capsys, defekt):
    """Alte Collector-Metadaten oder Identitaetsluecke; keine Ingest-Latenz."""
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    import otel_collector
    monkeypatch.setattr(otel_collector, "ensure_dienst", lambda **kw: {
        "zustand": "laeuft_fremd", "konfiguration": "erfundene-alte-config"})
    meta = sender[2][0]["extra"]["metadata"]
    for key in ("rolle", "model", "verbrauch_bis"):
        wert = meta.pop(key)
        if key != defekt:
            meta["attributes.langsmith.metadata." + key] = wert
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[1]) == (2 if defekt == "verbrauch_bis" else 1)
    if defekt in ("rolle", "model"):
        assert "NICHTS geschrieben" in capsys.readouterr().err


@pytest.mark.parametrize("feld", ["cache_creation", "cache_read_input_tokens",
                                 "cache_creation_input_tokens", "ephemeral_5m_input_tokens",
                                 "ephemeral_1h_input_tokens"])
def test_optionale_cache_nullwerte_bleiben_lesbar(welt, feld):
    """Nullable Cache-Felder sind keine kaputten Zeilen; keine Serverpreise."""
    ziel, projects, projekt = welt
    z = zeile(ziel)
    usage = z["message"]["usage"]
    if feld.startswith("ephemeral_"):
        usage["cache_creation"][feld] = None
    else:
        usage[feld] = None
    spur(projekt / "s.jsonl", z)
    e = sv.lesen(ziel, projects=projects)
    assert e["unlesbar"] == 0
    assert e["gruppen"][0]["usage"]["output"] == 7


def test_jede_nachricht_zaehlt_genau_einmal(welt):
    """Faengt Stream-Mehrfachzeilen; nicht Kostenrechnung des Servers.
    Naechster: test_kosten_je_spur_mittel summiert bereits fertige Spuren.
    """
    ziel, projects, projekt = welt
    a, b = zeile(ziel), zeile(ziel, output=19)
    spur(projekt / "s1.jsonl", *([a] * 8), b, zeile(ziel, ident="fake", model="<synthetic>"))
    e = sv.lesen(ziel, projects=projects)
    assert e["unlesbar"] == 0
    assert e["gruppen"][0]["nachrichten"] == 1
    assert e["gruppen"][0]["usage"] == {"input": 3, "output": 19,
        "cache_read_input_tokens": 11, "cache_creation_input_tokens": 5, "input_cache_creation_1h": 13}


def test_adapter_kindlaeufe_zaehlen_nicht_doppelt(welt):
    """Faengt Adapter-Sitzung und deren eingebauten Helfer, nicht Provider-Telemetrie.
    Naechster: test_jede_nachricht_zaehlt_genau_einmal prueft keine Herkunft.
    """
    ziel, projects, projekt = welt
    a = zeile(ziel, ident="adapter")
    a["entrypoint"] = "sdk-cli"
    spur(projekt / "sdk.jsonl", a)
    spur(projekt / "sdk" / "subagents" / "agent-a.jsonl", zeile(ziel, ident="child"))
    spur(projekt / "orca.jsonl", zeile(ziel, ident="main"))
    spur(projekt / "orca" / "subagents" / "agent-b.jsonl", zeile(ziel, ident="native"))
    e = sv.lesen(ziel, projects=projects)
    assert [(g["rolle"], g["nachrichten"]) for g in e["gruppen"]] == [
        ("hauptsitzung", 1), ("helfer", 1)]


def test_fremdes_ticket_zaehlt_nicht_mit(welt):
    """Faengt 55330 und spaeteren cwd-Wechsel; nicht andere Harnesses.
    Naechster: test_adapter_kindlaeufe_zaehlen_nicht_doppelt variiert keinen Ort.
    """
    ziel, projects, projekt = welt
    fremd = ziel.with_name("55330")
    spur(projekt / "fremd.jsonl", zeile(fremd), zeile(ziel, ident="spaeter"))
    spur(projekt / "eigen.jsonl", zeile(ziel, ident="hier"), zeile(fremd, ident="wechsel"))
    g = sv.lesen(ziel, projects=projects)["gruppen"]
    assert len(g) == 1 and g[0]["nachrichten"] == 2


def test_zweites_landen_schreibt_nur_den_zuwachs(welt, sender):
    """Faengt wiederholte Landung und paarweise Wasserstaende, nicht Ingest-Latenz.
    Naechster: test_kosten_je_spur_mittel liest nur fertige Daten.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == len(sender[1]) == 1
    spur(projekt / "s.jsonl", zeile(ziel), zeile(ziel, ident="m2", sek=2, output=17))
    spur(projekt / "s" / "subagents" / "agent-x.jsonl", zeile(ziel, ident="h1"))
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == 3
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [7, 17, 7]
    assert [h["verbrauch_nachrichten"] for h in sender[0]] == ["1", "1", "1"]


@pytest.mark.parametrize("fehler", ["gestoert", "abgeschnitten"])
def test_unlesbare_spur_schreibt_nichts_und_landen_laeuft_weiter(welt, sender, lande_sender, monkeypatch, capsys, fehler):
    """Faengt unbekannten Wasserstand fail-soft am Lande-Einstieg; nicht echten Merge.
    Naechster: test_zweites_landen_schreibt_nur_den_zuwachs hat volle Backend-Antwort.
    """
    import ticket_sitzung as ts
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))

    def lesen(*a, **kw):
        if fehler == "gestoert":
            raise sb.SpurenBackendFehler("erfundener Ausfall")
        return [], True

    monkeypatch.setattr(sb, "laeufe_der_welle", lesen)
    assert ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel)) is None
    assert sender[0] == [] and sender[1] == []
    assert "NICHTS geschrieben" in capsys.readouterr().err


def test_huelle_traegt_rolle_ticket_und_nutzung_mit_1h_cache(welt, sender):
    """Faengt Huellen-/Generationsvertrag bis Collector-Konfiguration, nicht Serverpreise.
    Naechster: Test-Verbrauchsfaelle in test_cli_adapter_trace pruefen nur kombinierten Cache.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    h, g = sender[0][0], sender[1][0]
    assert h["rolle"] == "hauptsitzung" and h["anlass"] == "sitzung"
    assert h["set_id"] == h["welle_id"] == "ticket-5533"
    assert h["konto"] == "claude:anthropic" and h["kostenart"] == "abo"
    assert h["cli"] == "claude" and h["model"] == "claude-sonnet-5-6"
    assert h["verbrauch_von"] == h["verbrauch_bis"] == "2026-12-25T10:00:01+00:00"
    assert "verbrauch_unlesbar" not in h
    assert "hauptsitzung" in ca.TRACE_LAUF_ROLLEN and "helfer" in ca.TRACE_LAUF_ROLLEN
    assert "sitzung" in ca.TRACE_ANLAESSE
    usage = json.loads(g["metadata"]["ks_sitzungs_usage"])
    assert usage == {"input": 3, "output": 7, "cache_read_input_tokens": 11,
                     "cache_creation_input_tokens": 5, "input_cache_creation_1h": 13}
    config = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/otel_collector.yaml").read_text(encoding="utf-8"))
    regel = config["processors"]["transform/sitzungs_usage"]["trace_statements"][0]
    assert 'span.name == "cli_adapter.verbrauch"' in regel
    assert '== "sitzung"' in regel and 'langfuse.observation.usage_details' in regel
    assert "transform/sitzungs_usage" in config["service"]["pipelines"]["traces/langfuse"]["processors"]


@pytest.mark.parametrize("kaputt", [b"{\n", b"\x00\n", b"\xff\n"])
def test_kaputte_zeile_sperrt_nicht_und_steht_an_der_huelle(welt, sender, capsys, kaputt):
    """Faengt Dauersperre, verschwiegenes Loch und UTF-8-Abbruch vor dem Rest.
    Faengt nicht die Tokenzahl der kaputten Zeile.
    Naechster: test_unlesbare_mitschrift_sperrt_wasserstand prueft Dateiausfall.
    """
    ziel, projects, projekt = welt
    pfad = projekt / "s.jsonl"
    pfad.write_bytes(json.dumps(zeile(ziel)).encode("utf-8") + b"\n" + kaputt
                     + json.dumps(zeile(ziel, ident="m2", sek=2, output=17)).encode("utf-8") + b"\n")
    spur(projekt / "s" / "subagents" / "agent-x.jsonl", zeile(ziel, ident="h1"))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e["unlesbar"] == 1
    assert len(sender[0]) == len(sender[1]) == 2
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [24, 7]
    assert all(h["verbrauch_unlesbar"] == "1" for h in sender[0])
    assert all("verbrauch_bis" in h for h in sender[0])
    assert "1 unlesbare Zeilen" in capsys.readouterr().err
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == 2
    assert "verbrauch_unlesbar" in ca.TRACE_METADATA_FELDER
    config = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/otel_collector.yaml").read_text(encoding="utf-8"))
    assert {"key": "langfuse.trace.metadata.verbrauch_unlesbar",
            "from_attribute": "langsmith.metadata.verbrauch_unlesbar",
            "action": "upsert"} in config["processors"]["attributes/langfuse_ks"]["actions"]


def test_unlesbare_mitschrift_sperrt_wasserstand(welt, sender, monkeypatch, capsys):
    """Dateiausfall sperrt weiter, auch wenn andere Dateien lesbar sind.
    Naechster: test_unlesbare_spur_schreibt_nichts_und_landen_laeuft_weiter prueft Netz.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    kaputt = projekt / "kaputt.jsonl"
    spur(kaputt, zeile(ziel, ident="m2"))
    original = Path.open

    def oeffnen(pfad, *args, **kwargs):
        if pfad == kaputt:
            raise OSError("erfundener Dateiausfall")
        return original(pfad, *args, **kwargs)

    monkeypatch.setattr(Path, "open", oeffnen)
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e["dateien_unlesbar"] == 1 and e["unlesbar"] == 0
    assert sender[0] == sender[1] == []
    assert "Schreiben gesperrt" in capsys.readouterr().err


def test_exportfehler_bestaetigt_keinen_wasserstand(welt, sender, monkeypatch, capsys):
    """Faengt stillen Verlust nach Generation-Exportfehler, nicht HTTP-Bestaetigung.
    Naechster: test_zweites_landen_schreibt_nur_den_zuwachs nimmt erfolgreichen Export an.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    sdk = sys.modules["langsmith"]

    def kaputt(**kw):
        raise OSError("erfundener Ausfall")

    monkeypatch.setattr(sdk, "trace", kaputt)
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == 1 and "verbrauch_bis" not in sender[0][0]
    assert "keine Endmarke" in capsys.readouterr().err
    assert sv.wasserstaende(5533) == {}


def test_papier_landung_liest_steuer_ticket_und_nur_zuwachs(welt, sender, lande_sender, monkeypatch):
    """Faengt Lesen im Papier- statt Sitzungsordner bei zweiter Seite.
    Naechster: test_w2e1_landen_ruft_nachlese_nach_der_landung
    prueft den Anschluss, nicht die Herkunft der Sitzungs-Mitschrift.
    Grenze: echte Zielaufloesung und Verbrauch; kein Git-Merge/Backend-Ingest.
    """
    import ticket_sitzung as ts
    ziel, projects, projekt = welt
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))
    papier = ziel.parent.parent / "papier" / "5533"
    monkeypatch.setattr(ts, "papier_ordner_von", lambda ort: papier)
    code_ziel = ts._landeziel(SimpleNamespace(papier=False), "5533", ziel,
                             {"projekt": None}, ks_bau=True)
    papier_ziel = ts._landeziel(SimpleNamespace(papier=True), "5533", ziel,
                               {"projekt": None}, ks_bau=True)
    assert papier_ziel.ordner == papier and papier_ziel.steuer == ziel
    spur(projekt / "s.jsonl", zeile(ziel))
    ts._sitzungs_verbrauch(5533, code_ziel)
    spur(projekt / "s.jsonl", zeile(ziel), zeile(ziel, ident="m2", sek=2, output=17))
    ts._sitzungs_verbrauch(5533, papier_ziel)
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [7, 17]


@pytest.fixture
def lande_sender(sender, monkeypatch):
    """Prozess-/Netzgrenze ersetzt, echter CLI-Parser und Steuer-Pfad laufen."""
    import ticket_sitzung as ts

    def starten(befehl, **kwargs):
        assert befehl[1].endswith("sitzungs_verbrauch.py")
        assert "--steuer-ordner" in befehl
        return SimpleNamespace(returncode=sv.main(befehl[2:]))

    monkeypatch.setattr(ts.subprocess, "run", starten)


def test_landen_vererbt_keine_spur_umgebung_an_folgebefehle(welt, monkeypatch, capfd):
    """Echter Kindprozess veraendert Spur-Schalter, Eltern bleiben unveraendert.
    V1/H6: einzige echte Prozessprobe; Produktaufruf hat bewusst keine neue Stoppuhr.
    Naechster Papier-Landetest prueft Zuordnung, nicht Prozess-Isolation.
    """
    import os
    import ticket_sitzung as ts
    ziel, _, _ = welt
    skripte = ziel / "scripts"
    skripte.mkdir(parents=True)
    # Wegwerf-Programm an der Prozessgrenze, kein SDK oder echtes Backend.
    (skripte / "sitzungs_verbrauch.py").write_text(
        'import os, sys\nos.environ["LANGSMITH_TRACING"] = "true"\n'
        'assert "--steuer-ordner" in sys.argv\n'
        'print("erfundener-kindprozess")\n', encoding="utf-8")
    monkeypatch.setattr(ts, "SKRIPTE", skripte)
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
    vorher = dict(os.environ)
    ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel / "steuer"))
    assert dict(os.environ) == vorher
    assert "erfundener-kindprozess" in capfd.readouterr().out


@pytest.mark.parametrize("zustand", ["fehlt", "prueffehler"])
def test_ohne_sammel_dienst_laut_und_ohne_endmarke(welt, sender, monkeypatch, capsys, zustand):
    """Echte Ensure-Sicherung, Netzgrenze ausgefallen; kein spaeter Exportabbruch."""
    import otel_collector
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    aufrufe = []

    def ensure(**kw):
        aufrufe.append(kw)
        if zustand == "prueffehler":
            raise OSError("erfunden")
        return {"zustand": "fehlt", "grund": "erfunden"}

    monkeypatch.setattr(otel_collector, "ensure_dienst", ensure)
    assert sv.schreiben(5533, ziel, projects=projects) is None
    assert len(aufrufe) == 1
    assert sender[0] == sender[1] == sender[2] == []
    assert "keine Endmarke" in capsys.readouterr().err


@pytest.mark.parametrize("exportfehler", [False, True])
def test_sitzungs_huelle_gilt_im_modell_bericht_als_lesbar(welt, sender, monkeypatch, exportfehler):
    """Echte Sender-Ausgabe bis Bericht/Reissleine; keine Langfuse-Kostenrechnung."""
    from datetime import date
    import langfuse_modell_bericht as mb
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    if exportfehler:
        def kaputt(**kw):
            raise OSError("erfunden")
        monkeypatch.setattr(sys.modules["langsmith"], "trace", kaputt)
    sv.schreiben(5533, ziel, projects=projects)
    h = dict(id="erfunden", traceId="t", startTime="2026-12-25T10:00:00Z",
             metadata=sender[0][0], output=sender[2][0]["output"])
    assert mb.ausgabe_von(h)["run_status"] == ("run_error" if exportfehler else "ok")
    tag = date(2026, 12, 25)
    b = mb.rechne([h], {h["id"]}, {}, {}, {}, tag, tag, tag)
    assert b["warnungen"]["nicht_lesbar"] == 0
    assert not b["reissleine"]["nicht_lesbar"]


def test_spuren_aus_und_cli_zeigt_nur(welt, sender, monkeypatch, capsys):
    """Faengt versehentlichen Versand ohne Schalter und beim Nur-Zeigen.
    Naechster: TestRiegel1AusWeiche prueft nicht den neuen CLI-Einstieg.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))
    monkeypatch.setattr(sv, "__file__", str(ziel / "scripts" / "sitzungs_verbrauch.py"))
    assert sv.main(["5533"]) == 0
    assert json.loads(capsys.readouterr().out)["gruppen"][0]["nachrichten"] == 1
    monkeypatch.delenv("KS_SPUREN_AN")
    assert sv.schreiben(5533, ziel, projects=projects) is None
    assert sender[0] == [] and sender[1] == []
