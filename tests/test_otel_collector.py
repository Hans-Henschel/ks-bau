#!/usr/bin/env python3
"""Tests fuer den Uebersetzer-Dienst (W-LANGSTACK-E1A-2 / E1B-1 / E1B-2).

Deckt:
  1. config/otel_collector.yaml ist gueltiges YAML, genau EINE traces-Strecke
     (traces/langfuse; seit W-LANGFUSE-UMSTIEG-1 E2 ohne LangSmith-Strecke und
     -Exporter), KEINE metrics/logs-Strecke.
  2. Alle Umbenennungen vorhanden (Token + Cache-Paare B1 + ks.*-Merkmale +
      tool_name/agent_id); Empfaenger horcht auf 127.0.0.1.
  3. Kein Geheimnis in der Datei — nur ${env:LF_BASIC}-Verweis; kein
     LangSmith-Schluessel-Verweis mehr.
  4. cli_adapter liefert das Telemetrie-Env je CLI: claude bekommt sein
     E1a-2-Schalter samt B2-Resource-Merkmalen, opencode das Plugin-Env — NUR bei
     eingeschalteter Mitschrift.
  5. Kein Schluessel in der Kind-Umgebung (clean_child_env + Telemetrie-Dict).
  6. otelcol-contrib validate akzeptiert die Konfiguration (skip ohne Programm).
  7. E1B-2/E1B-3: `ensure` startet nichts bei laufendem Dienst · die
     Erreichbarkeits-Pruefung misst die Adresse, nicht die PID-Datei · die
     Ensure-Funktion liefert Ergebnis-Dicts und wirft NIE · der Adapter sorgt
     bei fehlendem Dienst EINMAL selbst nach (Start-Erfolg: knappe Zeile;
     Fehlschlag: laute Zeile mit Grund) — und der Lauf scheitert trotzdem
      nicht (fail-open).     Mitschrift aus: nichts passiert.
  8. Mini-Fix W-LANGSTACK-E1B-3: die Gesamtfrist von `ensure_dienst`
      (pruef_timeout + warte_s) SCHLIESST den Start-Aufruf ein — eine
      haengende Start-Attrappe haelt den Aufrufer nicht laenger fest als
      die Grenze; der ueberzaehlige Start-Faden ist Daemon und blockiert
      weder den Aufrufer noch das Programm-Ende.
  9. W-OTELCOLLECTOR-MAIN-1: EIN Dienst fuer alle Sets — Hauptordner-Suche
      (KS_MAIN_ROOT, git-Worktree-Liste, lauter Rueckfall), Erkennung der
      LAUFENDEN Konfiguration ueber die CIM-Kommandozeile, "laeuft_fremd"
      in `ensure` (nichts wird angefasst) und die Zeile in `status`.

Keine Netz-Aufrufe nach aussen, kein echter Modell-Lauf (Test 6 ist lokal,
ohne Dienst; die Adapter-Tests laufen gegen die Attrappen-CLI).
"""
import json
import gzip
import os
import socket
import subprocess
import sys
import threading
import time
import types
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Tests oeffnen echte Sockets und Threads auf lokalen Ports und starten den Mitschrift-Dienst otelcol-contrib als Kindprozess (validate); Port- und Prozessverhalten belegt keine Attrappe",
    zustaendig="ticket-1301",
)
import yaml

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess.run); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Kennungs-Werte und Texte anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import cli_adapter as ca  # noqa: E402
import otel_collector as oc  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402
import spuren_backend  # noqa: E402
from clean_child_env import clean_child_env  # noqa: E402
from _ort_hilfe import PROBE_DACH, PROBE_HAUPT  # noqa: E402

CONFIG = _REPO / "config" / "otel_collector.yaml"
TEXT = CONFIG.read_text(encoding="utf-8")
DOC = yaml.safe_load(TEXT)

# W-LANGFUSE-UMSTIEG-1 E2: nur noch die Langfuse-Strecke.
STRECKEN = ("traces/langfuse",)

# Windows wie bisher; unter POSIX loest das Produkt den Pfad selbst auf
# (KS_OTELCOL_EXE, PATH, ~/tools/otelcol/otelcol-contrib).
@pytest.fixture
def collector_exe():
    from _werkzeug_probe import skip_ohne_werkzeug
    if os.name == "nt":
        pfad = Path(os.environ.get("KS_OTELCOL_EXE", "").strip()
                    or Path.home() / "tools/otelcol/otelcol-contrib.exe")  # benutzerpfad-ok: lazy Helfer nur fuer nur_lokal-Test
    else:
        pfad = Path(oc._exe())
    skip_ohne_werkzeug(pfad)
    return pfad


# (alter Name, neuer Name) — Beleg: Bauplan SYS-LANGSTACK-01, Abschnitt
# "Wie klein die Zuordnung wirklich ist". B1 (W-LANGSTACK-ZAEHLEN-1): die
# zwei Cache-Paare unter den von E0 am echten Empfaenger belegten Namen
# (Hans-Entscheid K3, 2026-10-01).
UMBENENNUNGEN = (
    ("input_tokens", "gen_ai.usage.input_tokens"),
    ("output_tokens", "gen_ai.usage.output_tokens"),
    ("user_prompt", "gen_ai.prompt.0.content"),
    ("cache_read_tokens", "gen_ai.usage.cache_read_input_tokens"),
    ("cache_creation_tokens", "gen_ai.usage.cache_creation_input_tokens"),
)

# E1b-1: die drei ks.*-Merkmale des opencode-Plugins -> langsmith.metadata.*.
# Unterstriche auf der Zielseite: Punkte in Metadaten-Namen sind riskant.
# E1d: ks.rolle dazu — das Rollen-Merkmal der Regie-Sitzung (ks.rolle=router).
KS_UMBENENNUNGEN = (
    ("ks.set", "langsmith.metadata.ks_set"),
    ("ks.welle", "langsmith.metadata.ks_welle"),
    ("ks.anlass", "langsmith.metadata.ks_anlass"),
    ("ks.rolle", "langsmith.metadata.ks_rolle"),
)

# S2a/S2c: Claude-Code-Span-Merkmale (claude_code.tool / claude_code.llm_request)
# kommen unpraefixiert an (gemessen 2026-09-03) und brauchen den Metadaten-
# Praefix, damit der Empfaenger sie auswertbar anzeigt. Keine Punkte auf der
# Zielseite — wie bei den ks.*-Paaren. Bewusst NICHT umbenannt: query_source
# und parent_agent_id (kommen gar nicht an, Messung 2026-09-03), subagent_type
# (geparkt), file_path/full_command/skill_name (Datenschutz-Entscheid).
CC_METADATA_UMBENENNUNGEN = (
    ("tool_name", "langsmith.metadata.tool_name"),
    ("agent_id", "langsmith.metadata.agent_id"),
)


@pytest.fixture(autouse=True)
def _keine_prozess_abfrage(monkeypatch):
    """W-OTELCOLLECTOR-MAIN-1: die Prozess-Abfrage (PowerShell/CIM) ist in
    Tests standardmaessig stumm — sonst haengt jeder Test an dem Dienst, der
    auf DIESER Maschine gerade laeuft (am 22.10. war das ein fremder).
    Tests, die eine Aussage brauchen, setzen
    `oc._laufende_konfiguration` selbst; ihr Setzen kommt nach diesem
    Fixture und gewinnt."""
    monkeypatch.setattr(oc, "_laufende_konfiguration", lambda: None)


_ECHTE_PROZESS_ABFRAGE = oc._laufende_konfiguration
"""Die unverfaelschte Funktion fuer die zwei Tests, die IHREN Ablauf mit
eingespielter PowerShell-Ausgabe pruefen (das Fixture oben ersetzt sie)."""


def _config():
    return yaml.safe_load(TEXT)


# --- 1: YAML gueltig, genau zwei traces-Strecken, keine metrics/logs ------- #

def test_yaml_gueltig_und_nur_traces_pipeline():
    doc = _config()
    pipelines = doc["service"]["pipelines"]
    assert set(pipelines) == set(STRECKEN), (
        "nur die Langfuse-Strecke erlaubt (E2: LangSmith-Strecke entfernt, "
        "keine metrics/logs): %s" % sorted(pipelines))
    assert "traces/langsmith" not in pipelines
    assert "otlphttp/langsmith" not in doc["exporters"]
    erwartet = {
        "traces/langfuse": [
            "filter/auto_freigabe",
            "attributes/gen_ai", "attributes/ks", "transform/ks_resource",
            "transform/huelle", "transform/baum", "transform/waise",
            "attributes/langfuse_ks", "transform/opencode_kosten",
            "transform/pi_cache", "transform/opencode_cache",
            "transform/sitzungs_usage", "transform/cache_input",
            "resource_detection/rechner", "batch"],
    }
    for name in STRECKEN:
        strecke = pipelines[name]
        assert strecke["receivers"] == ["otlp"], (
            "%s muss denselben Empfaenger otlp nutzen: %s"
            % (name, strecke["receivers"]))
        assert strecke["processors"] == erwartet[name], (
            "%s: Prozessor-Reihenfolge weicht ab: %s"
            % (name, strecke["processors"]))
    assert pipelines["traces/langfuse"]["exporters"] == ["otlphttp/langfuse"]


def test_opencode_plugin_kosten_vor_langfuse_entfernt_und_als_plugin_kosten_erhalten():
    """Belegte Plugin-Attribute und Reihenfolge, nicht Live-Langfuse-Rechnung."""
    doc = _config()
    name = "transform/opencode_kosten"
    strecke = doc["service"]["pipelines"]["traces/langfuse"]["processors"]
    assert strecke.index(name) < strecke.index("batch")
    assert all(name not in p["processors"] for n, p in doc["service"]["pipelines"].items()
               if n != "traces/langfuse")
    block = doc["processors"][name]
    assert block["error_mode"] == "ignore"
    statements = block["trace_statements"]
    kopie = 'set(span.attributes["langfuse.observation.metadata.plugin_kosten"], span.attributes["llm.cost.total"])'
    loeschen = 'delete_key(span.attributes, "llm.cost.total")'
    assert statements[0].startswith(kopie)
    assert any(s.startswith(loeschen) for s in statements[1:])
    assert any('span.attributes["session.total_cost_usd"]' in s and
               'span.attributes["llm.cost.total"] == nil' in s for s in statements)
    for key in ("llm.cost.total", "cost_usd", "session.total_cost_usd"):
        assert any(s.startswith('delete_key(span.attributes, "%s")' % key)
                   for s in statements)


def test_kostenregel_trifft_nur_opencode_spuren():
    """Jede einzelne Aktion ist namensgebunden, auch bei Kosten=0."""
    import re
    statements = _config()["processors"]["transform/opencode_kosten"]["trace_statements"]
    for statement in statements:
        # Der echte OTTL-Text muss alle Aktionen unter dieselbe Namensbedingung
        # stellen. Collector-Ausfuehrung ist gesonderte Runtime-Probe.
        guard = statement.split(" where ", 1)[1]
        prefix = 'IsMatch(span.name, "^opencode\\\\.")'
        assert guard.startswith(prefix)
        regex = re.search(r'IsMatch\(span.name, "(.+?)"\)', guard).group(1).replace('\\\\', '\\')
        for name in ("opencode.llm", "opencode.session"):
            assert re.search(regex, name)
        for name in ("claude_code.llm_request", "cli_adapter.verbrauch", "other", "opencodex.llm"):
            assert re.search(regex, name) is None


def test_opencode_cache_eingabe_ist_basis_plus_cache_ohne_doppelzaehlung():
    """Wertet den konfigurierten arithmetischen OTTL-Griff aus, kein Langfuse.

    Naechster Test: test_kostenregel_trifft_nur_opencode_spuren prueft nur
    die Namensgrenze; hier wird erstmals die Eingabe mit Cache geprueft.
    Der echte Collector-Lauf bleibt die zusaetzliche Runtime-Probe.
    """
    import re

    statements = _config()["processors"]["transform/opencode_kosten"]["trace_statements"]
    additions = [s for s in statements if s.startswith(
        'set(span.attributes["llm.token_count.prompt"],')]
    assert len(additions) == 1, "opencode-Eingabe ohne Cache-Aufschlag"
    statement = additions[0]
    action, guard = statement.split(" where ", 1)
    expression = action.split(", ", 1)[1][:-1]

    def apply(name, attributes):
        attrs = dict(attributes)
        # Nur die hier benoetigte OTTL-Teilmenge: numerische Addition,
        # nil- und Namensbedingungen. Kein Nachbau der Cache-Formel.
        def translate(text):
            text = re.sub(r'span.attributes\["([^"]+)"\]',
                          lambda m: 'attrs.get(%r)' % m.group(1), text)
            return text.replace("span.name", "name").replace("nil", "None")

        scope = {"attrs": attrs, "name": name, "IsMatch":
                 lambda value, pattern: re.search(pattern, value) is not None}
        if eval(translate(guard), {"__builtins__": {}}, scope):
            attrs["llm.token_count.prompt"] = eval(
                translate(expression), {"__builtins__": {}}, scope)
        return attrs

    base = {"llm.token_count.prompt": 100,
            "llm.token_count.prompt_details.cache_read": 600,
            "llm.token_count.prompt_details.cache_write": 200}
    for name in ("opencode.llm", "opencode.session"):
        result = apply(name, base)
        assert result["llm.token_count.prompt"] == 900
        # Langfuse normalisiert die volle Eingabe durch Abzug beider Arten.
        assert (result["llm.token_count.prompt"]
                - result["llm.token_count.prompt_details.cache_read"]
                - result["llm.token_count.prompt_details.cache_write"]) == 100
    for name in ("claude_code.llm_request", "cli_adapter.verbrauch", "other"):
        assert apply(name, base) == base
    for missing in base:
        incomplete = {k: v for k, v in base.items() if k != missing}
        assert apply("opencode.llm", incomplete) == incomplete
    zeros = dict.fromkeys(base, 0)
    assert apply("opencode.llm", zeros) == zeros


def test_opencode_verbrauch_cache_regel_ist_begrenzt_und_ohne_aufschlag():
    """Naechster: test_opencode_cache_eingabe_ist_basis_plus_cache_ohne_doppelzaehlung.
    Faengt neue Generation ohne numerische Cache-Arten / Eingabe doppelt;
    faengt nicht echte Langfuse-Rechnung. Konfigurierten OTTL-Griff auswerten.
    """
    import re
    doc = _config()
    name = "transform/opencode_cache"
    pipelines = doc["service"]["pipelines"]
    assert name in pipelines["traces/langfuse"]["processors"]
    assert all(name not in p["processors"] for n, p in pipelines.items() if n != "traces/langfuse")
    block = doc["processors"][name]
    assert block["error_mode"] == "ignore"
    statements = block["trace_statements"]
    assert len(statements) == 2

    def apply(span_name, cli):
        attrs = {"langsmith.metadata.ks_verbrauch_cli": cli,
                 "langsmith.metadata.ks_cache_read": 30,
                 "langsmith.metadata.ks_cache_creation": 20,
                 "gen_ai.usage.input_tokens": 100}
        before = dict(attrs)
        for statement in statements:
            action, guard = statement.split(" where ", 1)
            translated = re.sub(r'span.attributes\["([^"]+)"\]',
                                lambda m: 'attrs.get(%r)' % m.group(1), guard)
            translated = translated.replace("span.name", "span_name").replace("nil", "None")
            match = re.fullmatch(r'set\(span.attributes\["([^"]+)"\], span.attributes\["([^"]+)"\]\)', action)
            assert match, action
            if eval(translated, {"__builtins__": {}}, {"attrs": attrs, "span_name": span_name}):
                attrs[match[1]] = attrs[match[2]]
        return before, attrs

    _, result = apply("cli_adapter.verbrauch", "opencode")
    assert result["gen_ai.usage.cache_read_input_tokens"] == 30
    assert result["gen_ai.usage.cache_creation_input_tokens"] == 20
    assert result["gen_ai.usage.input_tokens"] == 100
    for span_name, cli in (("cli_adapter.verbrauch", "pi"), ("claude_code.llm_request", "opencode"),
                           ("opencode.llm", "opencode"), ("cli_adapter.verbrauch", "claude")):
        before, after = apply(span_name, cli)
        assert before == after


def test_telemetry_log_level_info():
    assert _config()["service"]["telemetry"]["logs"]["level"] == "info"


# --- 2: drei Umbenennungen + Empfaenger nur lokal --------------------------- #

def test_alle_drei_umbenennungen_vorhanden():
    actions = _config()["processors"]["attributes/gen_ai"]["actions"]
    for alt, neu in UMBENENNUNGEN:
        kopie = [a for a in actions
                 if a.get("key") == neu and a.get("from_attribute") == alt
                 and a.get("action") in ("upsert", "insert")]
        loesch = [a for a in actions
                  if a.get("key") == alt and a.get("action") == "delete"]
        assert kopie, "Kopier-Aktion fehlt: %s -> %s" % (alt, neu)
        assert loesch, "Loesch-Aktion fehlt fuer alten Namen: %s" % alt
        # Kopieren vor Loeschen (Kommentar config/otel_collector.yaml:
        # "Reihenfolge zaehlt: erst kopieren, dann loeschen").
        assert actions.index(kopie[0]) < actions.index(loesch[0]), (
            "Kopieren muss VOR dem Loeschen stehen: %s -> %s" % (alt, neu))


def test_input_tokens_bleibt_roh_ohne_cache_aufschlag():
    """B1: `gen_ai.usage.input_tokens` kommt GANZ GENAU aus `input_tokens` —
    die Cache-Zahlen laufen daneben unter ihren eigenen Zielen, es gibt keine
    Rechnung/Aufschlag. B1-Abnahme (2026-10-01): die rohen Eingabe-Token
    fehlen dadurch in LangSmiths Kosten-Anzeige; die Gesamt-Token-Anzeige
    zaehlt sie mit (`total_tokens=150` = 100 Eingabe + 50 Ausgabe), zeigt
    aber den Cache nicht."""
    actions = _config()["processors"]["attributes/gen_ai"]["actions"]
    quellen = [a.get("from_attribute") for a in actions
               if a.get("key") == "gen_ai.usage.input_tokens"]
    assert quellen == ["input_tokens"], (
        "gen_ai.usage.input_tokens muss genau EINE Quelle haben (rohe Zahl "
        "ohne Cache): %s" % quellen)
    output_quellen = [a.get("from_attribute") for a in actions
                      if a.get("key") == "gen_ai.usage.output_tokens"]
    assert output_quellen == ["output_tokens"], (
        "gen_ai.usage.output_tokens bleibt unveraendert gemappt: %s"
        % output_quellen)


def test_empfaenger_nur_lokal():
    protokolle = _config()["receivers"]["otlp"]["protocols"]
    for name in ("http", "grpc"):
        endpoint = protokolle[name]["endpoint"]
        assert endpoint.startswith("127.0.0.1:"), (
            "%s-Empfaenger muss lokal horchen, nie 0.0.0.0: %s" % (name, endpoint))


# --- 2b: Waisen-Griff (transform/waise) ------------------------------------- #

def test_strecke_enthaelt_waisen_griff_vor_batch():
    """BAUM-1: die Langfuse-Strecke faehrt den bedingten `transform/waise`
    VOR batch — der einzige Waisen-Griff der Datei."""
    pipelines = _config()["service"]["pipelines"]
    faelle = {
        "traces/langfuse": "transform/waise",
    }
    for name, teil in faelle.items():
        prozessoren = pipelines[name]["processors"]
        assert teil in prozessoren, (
            "%s fehlt in %s — Claude-Spuren ohne Faden haengen sonst an einer "
            "Eltern-Kennung ohne Span" % (teil, name))
        assert prozessoren.index(teil) \
            < prozessoren.index("batch"), (
                "%s muss in %s VOR batch laufen: %s"
                % (teil, name, prozessoren))


def test_waisen_griff_langsmith_ist_in_keiner_strecke_mehr_benutzt():
    """UMSTIEG-1 E6b: der LangSmith-Waisen-Griff ist entfernt — weder in einer
    Strecke noch unter `processors` definiert."""
    doc = _config()
    for name, strecke in doc["service"]["pipelines"].items():
        assert "transform/waise_langsmith" not in strecke["processors"], name
    assert "transform/waise_langsmith" not in doc["processors"], (
        "transform/waise_langsmith ist mit E6b entfernt")


def test_waisen_griff_langfuse_nur_ohne_faden():
    """BAUM-1: der alte Claude-Griff dreht um auf fehlendes `ks.traceparent` —
    traegt die Spur den Faden, haengt `transform/baum` sie an die Huelle."""
    text = _config()["processors"]["transform/waise"]["trace_statements"][0]
    assert 'span.name == "claude_code.interaction"' in text
    assert 'resource.attributes["ks.traceparent"] == nil' in text, (
        "der Griff muss auf fehlendem Faden bedingt sein: %s" % text)
    assert "claude_code.llm_request" not in text, (
        "llm_request behaelt seine Eltern-Kennung — es haengt korrekt unter "
        "der interaction und wuerde sonst seine Verschachtelung verlieren")


# --- 2c: ks.*-Merkmale -> langsmith.metadata.* (E1b-1) ----------------------- #

def test_ks_merkmale_umbenannt_und_alte_geloescht():
    actions = _config()["processors"]["attributes/ks"]["actions"]
    for alt, neu in KS_UMBENENNUNGEN:
        kopie = [a for a in actions
                 if a.get("key") == neu and a.get("from_attribute") == alt
                 and a.get("action") in ("upsert", "insert")]
        loesch = [a for a in actions
                  if a.get("key") == alt and a.get("action") == "delete"]
        assert kopie, "Kopier-Aktion fehlt: %s -> %s" % (alt, neu)
        assert loesch, "Loesch-Aktion fehlt fuer alten Namen: %s" % alt
        assert "." not in neu.split("langsmith.metadata.", 1)[1], (
            "Punkte in Metadaten-Namen sind riskant — Ziel mit Unterstrichen: %s"
            % neu)


# --- 2d: Claude-Code-Merkmale -> langsmith.metadata.* (S2a/S2c) ------------- #

def test_claude_merkmale_umbenannt_und_alte_geloescht():
    actions = _config()["processors"]["attributes/ks"]["actions"]
    for alt, neu in CC_METADATA_UMBENENNUNGEN:
        kopie = [a for a in actions
                 if a.get("key") == neu and a.get("from_attribute") == alt
                 and a.get("action") in ("upsert", "insert")]
        loesch = [a for a in actions
                  if a.get("key") == alt and a.get("action") == "delete"]
        assert kopie, "Kopier-Aktion fehlt: %s -> %s" % (alt, neu)
        assert loesch, "Loesch-Aktion fehlt fuer alten Namen: %s" % alt
        assert "." not in neu.split("langsmith.metadata.", 1)[1], (
            "Punkte in Metadaten-Namen sind riskant — Ziel mit Unterstrichen: %s"
            % neu)


def test_ks_prozessor_laeuft_vor_waise_und_batch():
    pipelines = _config()["service"]["pipelines"]
    for name in STRECKEN:
        prozessoren = pipelines[name]["processors"]
        assert prozessoren.index("attributes/ks") \
            > prozessoren.index("attributes/gen_ai"), (
                "%s: attributes/ks muss NACH attributes/gen_ai laufen: %s"
                % (name, prozessoren))
        assert prozessoren.index("attributes/ks") \
            < prozessoren.index("batch"), (
                "%s: attributes/ks muss VOR batch laufen: %s"
                % (name, prozessoren))


# --- 2e: Doppel-Ausgang (W-LANGFUSE-DOPPEL-1 E2/E3/E4) --------------------- #

def test_langfuse_bauteile_nur_in_der_langfuse_strecke():
    """E3/E4: attributes/langfuse_ks und transform/cache_input laufen im
    Langfuse-Zweig, dort beide VOR batch; dasselbe gilt fuer transform/huelle,
    transform/baum und den bedingten transform/waise (BAUM-1)."""
    pipelines = _config()["service"]["pipelines"]
    prozessoren = pipelines["traces/langfuse"]["processors"]
    for teil in ("attributes/langfuse_ks", "transform/cache_input",
                 "transform/opencode_kosten", "transform/pi_cache", "transform/opencode_cache",
                 "transform/huelle", "transform/baum", "transform/waise"):
        assert teil in prozessoren, "fehlt in traces/langfuse: %s" % teil
        assert prozessoren.index(teil) < prozessoren.index("batch"), (
            "%s muss in traces/langfuse VOR batch laufen: %s"
            % (teil, prozessoren))
    assert prozessoren.index("transform/pi_cache") < prozessoren.index("transform/cache_input")
    # BAUM-1 Vertrags-Reihenfolge: Huellen-Umschreiben VOR attributes/langfuse_ks.
    assert prozessoren.index("transform/huelle") \
        < prozessoren.index("attributes/langfuse_ks"), (
            "transform/huelle muss VOR attributes/langfuse_ks laufen: %s"
            % prozessoren)


# --- 2f: BAUM-1 (W-LANGFUSE-BAUM-1, E0) — der gemeinsame Baum --------------- #

def test_hueller_griff_trifft_der_gesamte_faden():
    """E0 (a)+(b): die Huellen-Spur `cli_adapter.run` bekommt trace_id UND
    span_id aus dem Faden-Merkmal `langsmith.metadata.ks_tp` — genau wie der
    E0-Lauf 2 es zeigt (Huelle als Wurzel, Kinder unter ihr)."""
    statements = _config()["processors"]["transform/huelle"]["trace_statements"]
    assert len(statements) == 2, statements
    for text in statements:
        assert 'span.name == "cli_adapter.run"' in text, text
        assert 'span.attributes["langsmith.metadata.ks_tp"] != nil' in text, (
            "ohne ks_tp (Altlauf, Fehler) greift nichts — Altzustand: %s" % text)
    assert any('ks_tp"], 3, 32)' in t for t in statements), statements
    span_st = [t for t in statements
               if "span_id.string" in t and "parent_span_id" not in t]
    assert span_st and 'ks_tp"], 36, 16)' in span_st[0], statements


def test_baum_griff_schreibt_kennungen_aus_dem_ressource_faden():
    """E2: trace_id fuer ALLE claude_code.*-Spans (IsMatch-Praefix — ein Lauf
    = ein Baum), Eltern-Kennung nur fuer interaction (tiefe Spans haengen
    schon richtig). Quelle: resource.attributes ks.traceparent."""
    statements = _config()["processors"]["transform/baum"]["trace_statements"]
    assert len(statements) == 2, statements
    trace_a = next(s for s in statements if "trace_id.string" in s)
    assert 'IsMatch(span.name, "^claude_code")' in trace_a, trace_a
    assert 'Substring(resource.attributes["ks.traceparent"], 3, 32)' in trace_a
    eltern = next(s for s in statements if "parent_span_id" in s)
    assert 'span.name == "claude_code.interaction"' in eltern, eltern
    assert 'Substring(resource.attributes["ks.traceparent"], 36, 16)' in eltern


def test_ks_resource_kopiert_auch_welle_und_anlass():
    """F3 (W-LANGFUSE-DOPPEL-1): `scripts/cli_adapter.py` setzt `ks.welle` und
    `ks.anlass` im Claude-Zweig nur als Resource-Attribut (gemessen am
    Kind-Env: OTEL_RESOURCE_ATTRIBUTES). `transform/ks_resource` muss sie wie
    `ks.set`/`ks.rolle` auf die Span-Seite kopieren — sonst bleiben die
    E3-Aktionen fuer `ks_welle`/`ks_anlass` im Langfuse-Zweig leer."""
    statements = _config()["processors"]["transform/ks_resource"]["trace_statements"]
    for feld in ("ks.set", "ks.rolle", "ks.welle", "ks.anlass"):
        ziel = "langsmith.metadata." + feld.replace(".", "_")
        span_ziel = 'span.attributes["%s"]' % ziel
        resource_quelle = 'resource.attributes["%s"]' % feld
        treffer = [s for s in statements
                   if span_ziel in s and resource_quelle in s
                   and (span_ziel + " == nil") in s]
        assert treffer, (
            "Kopie fehlt: %s -> %s (gleiche where-Form wie ks.set/ks.rolle)"
            % (feld, ziel))


def test_langfuse_ks_mappt_anlass_an_die_spur():
    """F7 (W-LANGFUSE-DOPPEL-1): BAUM-1 E4 leitet die Rolle aus `anlass` +
    `pruef_art` ab; ohne diese Zeile fehlt `anlass` an der Langfuse-Huelle."""
    actions = _config()["processors"]["attributes/langfuse_ks"]["actions"]
    treffer = [a for a in actions
               if a.get("key") == "langfuse.trace.metadata.anlass"
               and a.get("from_attribute") == "langsmith.metadata.anlass"
               and a.get("action") == "upsert"]
    assert treffer, ("Mapping fehlt: langsmith.metadata.anlass -> "
                     "langfuse.trace.metadata.anlass")


def test_langfuse_ks_bildet_die_zuordnungs_merkmale_an_die_spur():
    """Vertrag Lese-Seite <-> Sammel-Dienst (Fix 1 W-LANGFUSE-LESER-1): die
    Lese-Seite ordnet Huellen ueber die Merkmale in
    `spuren_backend.ZUORDNUNGS_MERKMALE` zu und liest sie DIREKT aus
    `metadata`. Langfuse legt einen direkten Schluessel nur an, wenn
    `attributes/langfuse_ks` das Roh-Merkmal nach
    `langfuse.trace.metadata.<name>` kopiert — sonst landet es unter
    `metadata.attributes.*` (E0 F2) und die Zuordnung findet nichts. Die Liste
    wird NICHT hier getippt, sondern aus dem Code abgeleitet (eine Quelle)."""
    actions = _config()["processors"]["attributes/langfuse_ks"]["actions"]
    assert spuren_backend.ZUORDNUNGS_MERKMALE, "leere Merkmal-Liste ist kein Vertrag"
    for name in (*spuren_backend.ZUORDNUNGS_MERKMALE, "wahl_grund", "freigabe_ausnahme"):
        ziel = "langfuse.trace.metadata." + name
        quelle = "langsmith.metadata." + name
        treffer = [a for a in actions
                   if a.get("key") == ziel and a.get("from_attribute") == quelle
                   and a.get("action") in ("upsert", "insert")]
        assert treffer, (
            "Abbildung fehlt: %s -> %s — ohne sie landet das Merkmal unter "
            "metadata.attributes.* und die Zuordnung findet keine Huelle: %s"
            % (quelle, ziel, spuren_backend.ZUORDNUNGS_MERKMALE))


def test_beide_ausgaenge_tragen_die_zwei_ausdruecklichen_queue_schalter():
    """F4 (W-LANGFUSE-DOPPEL-1): der Empfaenger verteilt synchron an beide
    Strecken — die Trennung haengt daran, dass keine Warteschlange blockiert
    (block_on_overflow=false) und nicht auf das Sende-Ergebnis gewartet wird
    (wait_for_result=false). Beide Werte sind Standard v0.158.0 und stehen
    hier AUSDRUECKLICH in der Datei."""
    exporters = _config()["exporters"]
    for name in ("otlphttp/langfuse",):
        queue = exporters[name]["sending_queue"]
        assert queue.get("block_on_overflow") is False, (
            "%s: block_on_overflow muss ausdruecklich false sein — sonst "
            "zieht eine volle Warteschlange den anderen Ausgang mit" % name)
        assert queue.get("wait_for_result") is False, (
            "%s: wait_for_result muss ausdruecklich false sein — sonst "
            "wartet der Empfaenger synchron aufs Sende-Ergebnis" % name)


# Fehlende Storage-Verknuepfung verliert Spuren beim Neustart; der vorhandene
# Schalter-Test oben prueft lediglich das nichtblockierende Verhalten.
def test_platten_warteschlange_ist_eingetragen():
    doc = _config()
    name = "file_storage/spur_puffer"
    assert name in doc.get("extensions", {})
    assert name in doc["service"].get("extensions", [])
    queue = doc["exporters"]["otlphttp/langfuse"]["sending_queue"]
    assert queue.get("enabled") is True
    assert queue.get("storage") == name
    assert queue.get("queue_size") == 1000


def test_wiederholung_ohne_ende():
    retry = _config()["exporters"]["otlphttp/langfuse"]["retry_on_failure"]
    assert retry.get("enabled") is True
    assert retry.get("max_elapsed_time") in (0, "0s")


def test_puffer_ordner_standard_mit_anlage():
    storage = _config().get("extensions", {}).get("file_storage/spur_puffer", {})
    assert storage.get("create_directory") is True
    assert "directory" not in storage


def test_beide_ausgaenge_haben_eigene_warteschlange_und_wiederholung():
    """E2: je Ausgang eigene sending_queue + retry_on_failure; der
    Langfuse-Ausgang zeigt auf /api/public/otel und traegt nur den
    env-Verweis ${env:LF_BASIC} — keinen Klartext-Schluessel."""
    exporters = _config()["exporters"]
    for name in ("otlphttp/langfuse",):
        assert "sending_queue" in exporters[name], (
            "%s braucht eine eigene sending_queue" % name)
        assert "retry_on_failure" in exporters[name], (
            "%s braucht eine eigene retry_on_failure" % name)
    langfuse = exporters["otlphttp/langfuse"]
    assert langfuse["endpoint"].endswith("/api/public/otel"), (
        "Langfuse-Endpunkt muss auf /api/public/otel enden: %s"
        % langfuse["endpoint"])
    auth = langfuse["headers"]["Authorization"]
    assert auth == "Basic ${env:LF_BASIC}", (
        "Authorization besteht nur aus Schema + Umgebungs-Verweis: %r" % auth)
    assert auth.replace("${env:LF_BASIC}", "").strip() == "Basic", (
        "kein Klartext-Schluessel neben dem Verweis: %r" % auth)


# --- 3: kein Geheimnis in der Datei ----------------------------------------- #

def test_kein_geheimnis_in_der_konfiguration():
    assert "${env:LF_BASIC}" in TEXT, "Schluessel-Verweis fehlt"
    for muster in ("lsv2_", "sk-"):
        assert muster not in TEXT, "schluessel-artige Zeichenkette in der Datei: %s" % muster
    # UMSTIEG-1 E2: kein LangSmith-Schluessel-/Projekt-Verweis und kein
    # Endpunkt mehr in der Datei — der Dienst braucht den Schluessel nicht.
    assert "${env:LANGSMITH_" not in TEXT, "LangSmith-Umgebungsverweis steht noch"
    assert "api.smith.langchain.com" not in TEXT
    # Der Exporter bekommt Kopfzeilen nur als env-Verweis.
    headers = _config()["exporters"]["otlphttp/langfuse"]["headers"]
    assert headers["Authorization"] == "Basic ${env:LF_BASIC}"


# --- 4: Telemetrie-Variablen je CLI, nur bei Mitschrift an ------------------ #

def _telemetrie_faelle(monkeypatch, cli, tracing, args=None):
    monkeypatch.setenv("KS_SPUREN_AN", tracing)
    return ca._kind_telemetrie(cli, args)


def _args(**felder):
    # Minimaler Argument-Stellvertreter — beide Kind-Zweige lesen
    # set_id/welle_id/anlass ueber `_trace_felder` (getattr).
    basis = {"cli": "opencode", "model": "m",
             "set_id": None, "welle_id": None, "anlass": None}
    basis.update(felder)
    return types.SimpleNamespace(**basis)


def test_telemetrie_claude_an_nicht_leer(monkeypatch):
    out = _telemetrie_faelle(monkeypatch, "claude", "true")
    assert out["CLAUDE_CODE_ENABLE_TELEMETRY"] == "1"
    assert out["CLAUDE_CODE_ENHANCED_TELEMETRY_BETA"] == "1"
    assert out["OTEL_TRACES_EXPORTER"] == "otlp"
    assert out["OTEL_METRICS_EXPORTER"] == "none"
    assert out["OTEL_LOGS_EXPORTER"] == "none"
    assert out["OTEL_EXPORTER_OTLP_PROTOCOL"] == "http/protobuf"
    assert out["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] == \
        "http://127.0.0.1:4318/v1/traces"
    assert "OTEL_EXPORTER_OTLP_HEADERS" not in out


def test_telemetrie_claude_aus_leer(monkeypatch):
    assert _telemetrie_faelle(monkeypatch, "claude", "") == {}
    assert _telemetrie_faelle(monkeypatch, "claude", "false") == {}


def test_claude_resource_attributes_alle_angaben(monkeypatch):
    out = _telemetrie_faelle(monkeypatch, "claude", "true",
                             args=_args(cli="claude", set_id="ticket-9001",
                                        welle_id="W-X-1", anlass="bau",
                                        rolle="router"))
    assert out["OTEL_RESOURCE_ATTRIBUTES"] == \
        "ks.set=ticket-9001,ks.welle=W-X-1,ks.anlass=bau"


def test_claude_resource_attributes_teilmenge(monkeypatch):
    out = _telemetrie_faelle(monkeypatch, "claude", "true",
                             args=_args(cli="claude", set_id="ticket-9001",
                                        welle_id="", anlass=ca.TRACE_UNBEKANNT))
    assert out["OTEL_RESOURCE_ATTRIBUTES"] == "ks.set=ticket-9001"


@pytest.mark.parametrize("args", [None, _args(cli="claude"),
    _args(cli="claude", set_id="", welle_id=ca.TRACE_UNBEKANNT, anlass=""),
    _args(cli="claude", set_id="  ", welle_id=",=", anlass=" ")])
def test_claude_resource_attributes_ohne_angaben(monkeypatch, args):
    out = _telemetrie_faelle(monkeypatch, "claude", "true", args=args)
    assert "OTEL_RESOURCE_ATTRIBUTES" not in out
    assert out == {**ca.KIND_TELEMETRIE_SCHALTER,
                   "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT":
                   "http://127.0.0.1:4318/v1/traces"}


def test_claude_resource_attributes_sonderzeichen(monkeypatch):
    out = _telemetrie_faelle(monkeypatch, "claude", "true",
                             args=_args(cli="claude", set_id=" set,r=3 ",
                                        welle_id=" W=X, Y ", anlass=" bau "))
    # Derselbe Helfer wie bei opencode: Trenner weg, Rand-Leerzeichen weg;
    # Leerzeichen innerhalb des Wertes bleiben erhalten.
    assert out["OTEL_RESOURCE_ATTRIBUTES"] == \
        "ks.set=setr3,ks.welle=WX Y,ks.anlass=bau"


@pytest.mark.parametrize("tracing", ["", "false"])
def test_claude_resource_attributes_mitschrift_aus(monkeypatch, tracing):
    assert _telemetrie_faelle(monkeypatch, "claude", tracing,
                              args=_args(cli="claude", set_id="ticket-9001",
                                         welle_id="W-X-1", anlass="bau")) == {}


def test_claude_resource_attributes_mit_faden(monkeypatch):
    """BAUM-1 E2: der Resource-Merkmale auch der Faden `ks.traceparent` —
    Format ohne Komma und ohne Leerzeichen (der Faden kann die Liste nicht
    zerlegen: nur Hex + Bindestrich)."""
    args = _args(cli="claude", set_id="ticket-9001", welle_id="W-X-1", anlass="bau")
    faden = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    monkeypatch.setitem(ca._TRACEPARENT, ca.TRACEPARENT_VAR, faden)
    out = _telemetrie_faelle(monkeypatch, "claude", "true", args=args)
    erwartet = ("ks.set=ticket-9001,ks.welle=W-X-1,ks.anlass=bau"
                ",ks.traceparent=" + faden)
    ganz = out["OTEL_RESOURCE_ATTRIBUTES"]
    assert ganz == erwartet, ganz
    # Kein Komma und keine ganzen Leerzeichen im Faden selbst:
    zeichen = ganz.split("ks.traceparent=", 1)[1]
    assert "," not in zeichen and " " not in zeichen, zeichen


def test_claude_resource_attributes_ohne_faden_unveraendert(monkeypatch):
    """BAUM-1: ohne Faden (Altlauf, Fehler) exakt der Altzustand."""
    monkeypatch.setitem(ca._TRACEPARENT, "__leer__", None)
    monkeypatch.delitem(ca._TRACEPARENT, "__leer__")
    assert not ca._TRACEPARENT, "Vorbedingung leerer Faden-Slot: %r" % ca._TRACEPARENT
    args = _args(cli="claude", set_id="ticket-9001", welle_id="W-X-1", anlass="bau")
    out = _telemetrie_faelle(monkeypatch, "claude", "true", args=args)
    assert out["OTEL_RESOURCE_ATTRIBUTES"] == \
        "ks.set=ticket-9001,ks.welle=W-X-1,ks.anlass=bau"
    assert not any("traceparent" in name.lower() for name in out)


def test_telemetrie_opencode_an_plugin_env(monkeypatch):
    # E1b-1: opencode bekommt das Plugin-Env — NUR bei Mitschrift an.
    out = _telemetrie_faelle(monkeypatch, "opencode", "true",
                             args=_args(set_id="ticket-9001", welle_id="W-X-1",
                                        anlass="bau"))
    assert out["OPENCODE_ENABLE_TELEMETRY"] == "1"
    assert out["OPENCODE_OTLP_PROTOCOL"] == "http/protobuf"
    # BASIS ohne /v1/traces — das Plugin haengt den Pfad selbst an (README);
    # im Claude-Zweig dagegen endet die Adresse auf /v1/traces.
    assert out["OPENCODE_OTLP_ENDPOINT"] == "http://127.0.0.1:4318"
    assert "OPENCODE_OTLP_HEADERS" not in out


def test_telemetrie_opencode_aus_leer(monkeypatch):
    assert _telemetrie_faelle(monkeypatch, "opencode", "",
                              args=_args(set_id="ticket-9001")) == {}
    assert _telemetrie_faelle(monkeypatch, "opencode", "false",
                              args=_args(set_id="ticket-9001")) == {}


def test_span_attributes_form_und_weglassen(monkeypatch):
    out = _telemetrie_faelle(monkeypatch, "opencode", "true",
                             args=_args(set_id="ticket-9001",
                                        welle_id="W-LANGSTACK-E1B-1",
                                        anlass="bau"))
    teile = out["OPENCODE_SPAN_ATTRIBUTES"].split(",")
    assert teile == ["ks.set=ticket-9001", "ks.welle=W-LANGSTACK-E1B-1",
                     "ks.anlass=bau"]
    # Fehlende Angaben fehlen — sie heissen NICHT "unbekannt".
    out2 = _telemetrie_faelle(monkeypatch, "opencode", "true",
                              args=_args(set_id="ticket-9001"))
    assert out2["OPENCODE_SPAN_ATTRIBUTES"] == "ks.set=ticket-9001"
    # Ganz ohne Angaben faellt der Schluessel weg (statt leerem Wert).
    out3 = _telemetrie_faelle(monkeypatch, "opencode", "true", args=_args())
    assert "OPENCODE_SPAN_ATTRIBUTES" not in out3


def test_span_attributes_trennzeichen_zerlegen_liste_nicht(monkeypatch):
    out = _telemetrie_faelle(monkeypatch, "opencode", "true",
                             args=_args(set_id="set,r=3", welle_id="W=X,Y",
                                        anlass="bau"))
    teile = out["OPENCODE_SPAN_ATTRIBUTES"].split(",")
    # Komma und `=` im Wert werden entfernt, bevor die Liste gebaut wird —
    # es entstehen weder Schein-Eintraege noch abgeschnittene Namen.
    assert teile == ["ks.set=setr3", "ks.welle=WXY", "ks.anlass=bau"]


def test_span_attributes_nur_trennzeichen_faellt_weg(monkeypatch):
    # Seit B2 (gemeinsamer Helfer `_kind_merkmale`): ein Wert, der nach dem
    # Entfernen von Komma/`=`/Rand-Leerzeichen leer ist, erzeugt KEINEN
    # Eintrag — vorher entstand im opencode-Zweig ein leerer `ks.set=`.
    out = _telemetrie_faelle(monkeypatch, "opencode", "true",
                             args=_args(set_id=",", welle_id="W-X-1",
                                        anlass=" = "))
    assert out["OPENCODE_SPAN_ATTRIBUTES"] == "ks.welle=W-X-1"
    # Bleibt nach dem Entfernen gar nichts uebrig, faellt der Schluessel weg.
    out2 = _telemetrie_faelle(monkeypatch, "opencode", "true",
                              args=_args(set_id=",", welle_id="  ",
                                         anlass=",="))
    assert "OPENCODE_SPAN_ATTRIBUTES" not in out2


def test_opencode_traceparent_wird_gesetzt_wenn_ein_faden_offen_ist(monkeypatch):
    """BAUM-1 (W-LANGFUSE-BAUM-1; ersetzt den alten Verzicht
    W-LANGSTACK-E1B-1): ein offener Faden geht als OPENCODE_TRACEPARENT
    WOERTLICH ins Kind-Env — der Sammel-Dienst haengt die Huelle an denselben
    Faden (transform/huelle) und Langfuse ordnet Kinder vor dem Elternteil ein
    (E0 gemessen)."""
    args = _args(set_id="ticket-9001")
    faden = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    monkeypatch.setitem(ca._TRACEPARENT, ca.TRACEPARENT_VAR, faden)
    out = _telemetrie_faelle(monkeypatch, "opencode", "true", args=args)
    assert out["OPENCODE_TRACEPARENT"] == faden
    # Ohne Faden (Altlauf, Fehler): Schluessel ganz weg — Altzustand.
    monkeypatch.delitem(ca._TRACEPARENT, ca.TRACEPARENT_VAR)
    out2 = _telemetrie_faelle(monkeypatch, "opencode", "true", args=args)
    assert "OPENCODE_TRACEPARENT" not in out2


def test_kein_schluessel_im_opencode_kind_env(monkeypatch):
    attrappe = "lsv2-pt_ATTRAPPE_KEIN_ECHTER_SCHLUESSEL_0000000000"
    monkeypatch.setenv("LANGSMITH_API_KEY", attrappe)
    extra = _telemetrie_faelle(monkeypatch, "opencode", "true",
                               args=_args(set_id="ticket-9001", welle_id="W-X-1",
                                          anlass="bau"))
    assert extra, "Vorbedingung: opencode-Telemetrie-Dict muss gefuellt sein"
    kind_env = clean_child_env(extra=extra)
    for name, wert in kind_env.items():
        assert attrappe not in wert, (
            "Schluessel-Attrappe in der Kind-Umgebung gelandet: %s" % name)
    assert not any("LANGSMITH" in name for name in kind_env), (
        "das opencode-Kind braucht keinen LangSmith-Bezeichner — der "
        "Collector haengt Schluessel und Projekt selbst an")


def test_telemetrie_endpoint_ueberschreibbar(monkeypatch):
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    monkeypatch.setenv("KS_OTEL_COLLECTOR_ENDPOINT", "http://127.0.0.1:9999/")
    out = ca._kind_telemetrie("claude")
    assert out["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] == \
        "http://127.0.0.1:9999/v1/traces"


# --- 5: kein Schluessel in der Kind-Umgebung --------------------------------- #

def test_kein_schluessel_in_der_kind_umgebung(monkeypatch):
    attrappe = "lsv2-pt_ATTRAPPE_KEIN_ECHTER_SCHLUESSEL_0000000000"
    monkeypatch.setenv("LANGSMITH_API_KEY", attrappe)
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    extra = ca._kind_telemetrie("claude")
    assert extra, "Vorbedingung: Telemetrie-Dict muss gefuellt sein"
    kind_env = clean_child_env(extra=extra)
    for name, wert in kind_env.items():
        assert attrappe not in wert, (
            "Schluessel-Attrappe in der Kind-Umgebung gelandet: %s" % name)
    assert not any("LANGSMITH" in name for name in kind_env), (
        "das Kind braucht keinen LangSmith-Bezeichner — der Collector haengt "
        "Schluessel und Projekt selbst an")


# --- 6: das Programm selbst akzeptiert die Konfiguration --------------------- #

@pytest.mark.nur_lokal("Collector im Benutzerprofil; KS_OTELCOL_EXE bleibt Ausweg")
def test_otelcol_validate_akzeptiert_konfiguration(collector_exe):
    # Lokal, ohne Netz, ohne Dienst-Start — das Programm prueft nur die Datei.
    # UMSTIEG-1 E2: ohne jede LANGSMITH_*-Umgebung (die Datei braucht keine);
    # der Langfuse-Verweis bleibt fuer die Pruefung eine Attrappe.
    env = {k: v for k, v in os.environ.items() if not k.startswith("LANGSMITH_")}
    env.setdefault("LF_BASIC", "ATTRAPPE_VALIDATE")
    res = subprocess.run(
        [str(collector_exe), "validate", "--config", "file:%s" % CONFIG],
        capture_output=True, text=True, timeout=60, env=env, **verborgen_kwargs())
    assert res.returncode == 0, (
        "otelcol-contrib validate abgelehnt:\n%s\n%s" % (res.stdout, res.stderr))


@pytest.mark.nur_lokal("Collector im Benutzerprofil; KS_OTELCOL_EXE bleibt Ausweg")
def test_platten_puffer_uebersteht_neustart(collector_exe, tmp_path):
    """Echter Prozess und Plattenpuffer: Ziel aus, hart stoppen, wieder senden."""
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
        ExportTraceServiceRequest,
    )

    # Alle Ports zunaechst gleichzeitig reservieren, damit sie verschieden sind.
    reserviert = [socket.socket() for _ in range(3)]
    try:
        for sock in reserviert:
            sock.bind(("127.0.0.1", 0))
        grpc, http, ziel = [s.getsockname()[1] for s in reserviert]
    finally:
        for sock in reserviert:
            sock.close()

    doc = _config()
    doc["extensions"]["file_storage/spur_puffer"]["directory"] = str(tmp_path / "puffer")
    proto = doc["receivers"]["otlp"]["protocols"]
    proto["grpc"]["endpoint"] = "127.0.0.1:%d" % grpc
    proto["http"]["endpoint"] = "127.0.0.1:%d" % http
    doc["service"]["telemetry"]["metrics"] = {"level": "none"}
    doc["processors"]["batch"] = {"send_batch_size": 1}
    doc["exporters"]["otlphttp/langfuse"]["endpoint"] = "http://127.0.0.1:%d/api/public/otel" % ziel
    config = tmp_path / "collector.yaml"
    config.write_text(yaml.safe_dump(doc), encoding="utf-8")
    env = os.environ.copy()
    env["LF_BASIC"] = "ATTRAPPE"
    log = tmp_path / "collector.log"
    erhalten = set()

    class Empfaenger(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/api/public/otel/v1/traces"
            data = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            request = ExportTraceServiceRequest.FromString(data)
            for resource in request.resource_spans:
                for scope in resource.scope_spans:
                    erhalten.update(span.name for span in scope.spans)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            pass

    def warte(predicate, meldung, prozess=None):
        # 60 s decken Start und das produktive Wiederholintervall von 30 s ab.
        ende = time.monotonic() + 60
        while time.monotonic() < ende:
            if predicate():
                return
            if prozess is not None and prozess.poll() is not None:
                break
            time.sleep(0.1)
        pytest.fail(meldung + "\n" + log.read_text(encoding="utf-8", errors="replace"))

    def starten(ausgabe):
        return subprocess.Popen([str(collector_exe), "--config", str(config)],
                                stdin=subprocess.DEVNULL, stdout=ausgabe,
                                stderr=subprocess.STDOUT, env=env, **verborgen_kwargs())

    server = None
    prozess = None
    with log.open("w", encoding="utf-8") as ausgabe:
        try:
            prozess = starten(ausgabe)
            warte(lambda: oc.erreichbar("127.0.0.1", http, timeout=0.1),
                  "Collector startete nicht", prozess)
            for i in range(5):
                body = {"resourceSpans": [{"scopeSpans": [{"spans": [{
                    "traceId": "%032x" % (i + 1), "spanId": "%016x" % (i + 1),
                    "name": "probe-%d" % i, "startTimeUnixNano": "1700000000000000000",
                    "endTimeUnixNano": "1700000000000000001"}]}]}]}
                req = urllib.request.Request("http://127.0.0.1:%d/v1/traces" % http,
                    json.dumps(body).encode(), {"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=5) as response:
                    assert response.status == 200
            warte(lambda: log.read_text(encoding="utf-8", errors="replace").count(
                "Exporting failed. Will retry") >= 5,
                "Nicht alle fuenf Sendebloecke erreichten die Wiederholung", prozess)
            prozess.kill()
            prozess.wait(timeout=10)
            prozess = starten(ausgabe)
            warte(lambda: oc.erreichbar("127.0.0.1", http, timeout=0.1),
                  "Collector startete nicht erneut", prozess)
            server = ThreadingHTTPServer(("127.0.0.1", ziel), Empfaenger)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            warte(lambda: erhalten == {"probe-%d" % i for i in range(5)},
                  "Nicht alle fuenf Spuren nach Neustart angekommen", prozess)
        finally:
            if server is not None:
                server.shutdown()
                server.server_close()
                thread.join(timeout=10)
            if prozess is not None and prozess.poll() is None:
                prozess.kill()
                prozess.wait(timeout=10)


# --- 6b: GL-21 W2 — Rechner-Kennung (`host.name`) in jeder Spur ------------- #

def test_rechner_kennung_vor_batch():
    """Test 10: `resource_detection/rechner` steht in der Langfuse-Strecke vor `batch`."""
    prozessoren = DOC["service"]["pipelines"]["traces/langfuse"]["processors"]
    assert "resource_detection/rechner" in prozessoren, (
        "Prozessor fehlt in der Strecke: %r" % prozessoren)
    assert prozessoren.index("resource_detection/rechner") < prozessoren.index("batch"), (
        "Prozessor steht nicht vor batch: %r" % prozessoren)
    block = DOC["processors"]["resource_detection/rechner"]
    assert block["detectors"] == ["system"]


@pytest.mark.nur_lokal("Collector im Benutzerprofil; KS_OTELCOL_EXE bleibt Ausweg")
def test_rechner_kennung_kommt_an(collector_exe, tmp_path):
    """Test 11: echter Sammler, Attrappen-Empfaenger: `host.name` = Rechner-Name,
    auch wenn der Sender einen eigenen Wert setzt."""
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
        ExportTraceServiceRequest,
    )

    reserviert = [socket.socket() for _ in range(3)]
    try:
        for sock in reserviert:
            sock.bind(("127.0.0.1", 0))
        grpc, http, ziel = [s.getsockname()[1] for s in reserviert]
    finally:
        for sock in reserviert:
            sock.close()

    doc = _config()
    doc["extensions"]["file_storage/spur_puffer"]["directory"] = str(tmp_path / "puffer")
    proto = doc["receivers"]["otlp"]["protocols"]
    proto["grpc"]["endpoint"] = "127.0.0.1:%d" % grpc
    proto["http"]["endpoint"] = "127.0.0.1:%d" % http
    doc["service"]["telemetry"]["metrics"] = {"level": "none"}
    doc["exporters"]["otlphttp/langfuse"]["endpoint"] = "http://127.0.0.1:%d/api/public/otel" % ziel
    config = tmp_path / "collector.yaml"
    config.write_text(yaml.safe_dump(doc), encoding="utf-8")
    env = os.environ.copy()
    env["LF_BASIC"] = "ATTRAPPE"
    log = tmp_path / "collector.log"
    ressourcen = {}  # Spur-Name -> Resource-Merkmale

    class Empfaenger(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            request = ExportTraceServiceRequest.FromString(data)
            for resource in request.resource_spans:
                merkmale = {a.key: a.value.string_value for a in resource.resource.attributes}
                for scope in resource.scope_spans:
                    for span in scope.spans:
                        ressourcen[span.name] = merkmale
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            pass

    def warte(predicate, meldung, prozess):
        ende = time.monotonic() + 60
        while time.monotonic() < ende:
            if predicate():
                return
            if prozess.poll() is not None:
                break
            time.sleep(0.1)
        pytest.fail(meldung + "\n" + log.read_text(encoding="utf-8", errors="replace"))

    def senden(name, nummer, resource_attribute):
        resource = {"attributes": resource_attribute} if resource_attribute else {}
        body = {"resourceSpans": [{"resource": resource, "scopeSpans": [{"spans": [{
            "traceId": "%032x" % nummer, "spanId": "%016x" % nummer,
            "name": name, "startTimeUnixNano": "1700000000000000000",
            "endTimeUnixNano": "1700000000000000001"}]}]}]}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/traces" % http,
            json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as response:
            assert response.status == 200

    server = ThreadingHTTPServer(("127.0.0.1", ziel), Empfaenger)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    prozess = None
    with log.open("w", encoding="utf-8") as ausgabe:
        try:
            prozess = subprocess.Popen([str(collector_exe), "--config", str(config)],
                                       stdin=subprocess.DEVNULL, stdout=ausgabe,
                                       stderr=subprocess.STDOUT, env=env,
                                       **verborgen_kwargs())
            warte(lambda: oc.erreichbar("127.0.0.1", http, timeout=0.1),
                  "Sammler startete nicht", prozess)
            senden("ohne-host", 1, None)
            senden("mit-sender-host", 2, [
                {"key": "host.name", "value": {"stringValue": "SENDER-WERT"}}])
            warte(lambda: len(ressourcen) == 2,
                  "Nicht beide Spuren am Attrappen-Empfaenger angekommen", prozess)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
            if prozess is not None and prozess.poll() is None:
                prozess.kill()
                prozess.wait(timeout=10)

    rechner = ressourcen["ohne-host"].get("host.name", "")
    assert rechner, "host.name fehlt in der Nutzlast: %r" % ressourcen["ohne-host"]
    assert ressourcen["mit-sender-host"].get("host.name") == rechner, (
        "Sender-Wert nicht durch den Rechner-Namen ersetzt: %r" % ressourcen["mit-sender-host"])
    assert ressourcen["mit-sender-host"]["host.name"] != "SENDER-WERT"


# --- 6c: E8 (#3583) — automatische Freigaben nicht nach Langfuse ------------ #

def test_auto_freigabe_filter_hat_genau_die_eine_bedingung():
    """Faengt eine verbreiterte Bedingung (etwa ohne `source`) oder eine zweite;
    ob der Sammler sie so auswertet, prueft der Test darunter."""
    block = DOC["processors"]["filter/auto_freigabe"]
    assert block == {
        "error_mode": "ignore",
        "trace_conditions": [
            ('span.name == "claude_code.tool.blocked_on_user" and '
             'span.attributes["decision"] == "accept" and '
             'span.attributes["source"] == "config"')],
    }


@pytest.mark.nur_lokal("Collector im Benutzerprofil; KS_OTELCOL_EXE bleibt Ausweg")
def test_auto_freigabe_wird_verworfen_alles_andere_kommt_an(collector_exe, tmp_path):
    """Echter Sammler, Attrappen-Empfaenger: genau der automatisch erlaubte
    Eintrag fehlt am Ziel, alle anderen kommen mit ihrer Eltern-Kennung an.
    Alle Eintraege gehen in EINER Anfrage raus: sind die erwarteten da, kann der
    verworfene nicht mehr nachkommen."""
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
        ExportTraceServiceRequest,
    )

    reserviert = [socket.socket() for _ in range(3)]
    try:
        for sock in reserviert:
            sock.bind(("127.0.0.1", 0))
        grpc, http, ziel = [s.getsockname()[1] for s in reserviert]
    finally:
        for sock in reserviert:
            sock.close()

    doc = _config()
    doc["extensions"]["file_storage/spur_puffer"]["directory"] = str(tmp_path / "puffer")
    proto = doc["receivers"]["otlp"]["protocols"]
    proto["grpc"]["endpoint"] = "127.0.0.1:%d" % grpc
    proto["http"]["endpoint"] = "127.0.0.1:%d" % http
    doc["service"]["telemetry"]["metrics"] = {"level": "none"}
    doc["exporters"]["otlphttp/langfuse"]["endpoint"] = "http://127.0.0.1:%d/api/public/otel" % ziel
    config = tmp_path / "collector.yaml"
    config.write_text(yaml.safe_dump(doc), encoding="utf-8")
    env = os.environ.copy()
    env["LF_BASIC"] = "ATTRAPPE"
    log = tmp_path / "collector.log"

    warten = "claude_code.tool.blocked_on_user"
    wurzel, werkzeug = "%016x" % 99, "%016x" % 1
    # (Kennung, Name, Merkmale, Eltern-Kennung)
    verworfen = ("%016x" % 2, warten, {"decision": "accept", "source": "config"}, werkzeug)
    bleibt = [
        (werkzeug, "claude_code.tool", {}, wurzel),
        ("%016x" % 3, warten, {"decision": "accept", "source": "hook"}, werkzeug),
        ("%016x" % 4, warten, {"decision": "accept", "source": "user_temporary"}, werkzeug),
        ("%016x" % 5, warten, {"decision": "reject", "source": "config"}, werkzeug),
        ("%016x" % 6, warten, {"source": "config"}, werkzeug),
        ("%016x" % 7, "claude_code.tool.execution", {}, werkzeug),
        ("%016x" % 8, "fremd.name", {"decision": "accept", "source": "config"}, werkzeug),
    ]
    erhalten = {}  # Kennung -> (Name, Eltern-Kennung)

    class Empfaenger(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            request = ExportTraceServiceRequest.FromString(data)
            for resource in request.resource_spans:
                for scope in resource.scope_spans:
                    for span in scope.spans:
                        erhalten[span.span_id.hex()] = (span.name, span.parent_span_id.hex())
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            pass

    def warte(predicate, meldung, prozess):
        ende = time.monotonic() + 60
        while time.monotonic() < ende:
            if predicate():
                return
            if prozess.poll() is not None:
                break
            time.sleep(0.1)
        pytest.fail(meldung + "\n" + log.read_text(encoding="utf-8", errors="replace"))

    server = ThreadingHTTPServer(("127.0.0.1", ziel), Empfaenger)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    prozess = None
    with log.open("w", encoding="utf-8") as ausgabe:
        try:
            prozess = subprocess.Popen([str(collector_exe), "--config", str(config)],
                                       stdin=subprocess.DEVNULL, stdout=ausgabe,
                                       stderr=subprocess.STDOUT, env=env,
                                       **verborgen_kwargs())
            warte(lambda: oc.erreichbar("127.0.0.1", http, timeout=0.1),
                  "Sammler startete nicht", prozess)
            spans = [{
                "traceId": "%032x" % 1, "spanId": kennung, "parentSpanId": eltern,
                "name": name, "startTimeUnixNano": "1700000000000000000",
                "endTimeUnixNano": "1700000000000000001",
                "attributes": [{"key": k, "value": {"stringValue": v}}
                               for k, v in merkmale.items()],
            } for kennung, name, merkmale, eltern in [verworfen] + bleibt]
            body = {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
            req = urllib.request.Request("http://127.0.0.1:%d/v1/traces" % http,
                json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as response:
                assert response.status == 200
            warte(lambda: {e[0] for e in bleibt} <= set(erhalten),
                  "Nicht alle bleibenden Eintraege angekommen: %r" % erhalten, prozess)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
            if prozess is not None and prozess.poll() is None:
                prozess.kill()
                prozess.wait(timeout=10)

    assert erhalten == {kennung: (name, eltern) for kennung, name, _, eltern in bleibt}


# --- 7: E1B-2 — ensure, Erreichbarkeits-Pruefung, Adapter-Warnung ----------- #
#
# Anlass (gemessen, nicht vermutet): der Dienst lief ueber zwei Stunden nicht,
# die Laeufe liefen normal durch, die Mitschrift blieb leer — und niemand
# merkte es. Stille Ausfaelle sind verboten. Diese Tests nageln die
# Gegenmassnahme fest.

def _freier_port():
    """Ein freier Port auf 127.0.0.1 — lokal, kein Netz nach aussen."""
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


def test_ensure_startet_nicht_wenn_der_dienst_laeuft(monkeypatch, capsys):
    """Antwortet der Dienst, tut ensure NICHTS — ein Start-Versuch waere ein
    Fehler (kein Neustart-Automatismus). Start-Attrappe bewacht das."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)

    def _verboten(_args):
        raise AssertionError("cmd_start darf bei antwortendem Dienst nicht laufen")

    monkeypatch.setattr(oc, "cmd_start", _verboten)
    assert oc.main(["ensure"]) == 0
    assert "nichts zu tun" in capsys.readouterr().out


def test_erreichbar_meldet_nicht_erreichbar_wenn_niemand_horcht():
    """Auf dem freien Port horcht niemand -> False. Lokal, kein Netz."""
    assert oc.erreichbar("127.0.0.1", _freier_port(), timeout=0.5) is False


def test_erreichbar_meldet_erreichbar_wenn_jemand_horcht():
    """Gegenprobe zum Test darueber: ein lauschender localhost-Socket -> True.
    Ohne diese Probe koennte `False` auch aus einem kaputten Griff kommen."""
    horcher = socket.socket()
    try:
        horcher.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        horcher.bind(("127.0.0.1", 0))
        horcher.listen(1)
        assert oc.erreichbar("127.0.0.1", horcher.getsockname()[1],
                             timeout=0.5) is True
    finally:
        horcher.close()


# -- Adapter-Seite: der Lauf sorgt selbst fuer den Uebersetzer (E1B-3) ------ #

WARN_MARKE = "Uebersetzer-Dienst antwortet nicht"


def _adapter_lauf(monkeypatch, capsys, tmp_path, tracing, starte=None,
                  fake_cli="fake_cli_ruhig.py"):
    """cmd_run gegen die Attrappen-CLI (KS_FAKE_CLI), bei fehlendem Dienst.

    `KS_OTEL_COLLECTOR_ENDPOINT` zeigt auf einen freien localhost-Port — die
    Pruefung muss 'nicht erreichbar' messen, ohne Netz nach aussen. `starte`
    ist die Start-Attrappe fuer `oc.starte_dienst`; Vorgabe ist eine
    Fehlschlag-Attrappe, damit NIE ein echter Dienst gestartet wird.

    `fake_cli` waehlt die Attrappe: Vorgabe ist der roh-Byte-Langlaeufer
    `fake_cli_ruhig.py` (fuer die Warn-/Schweig-Tests). Die Tests, die einen
    regulaeren EX_OK-Erfolg gegen die opencode-Auswerter-Achse (SYS-HERKUNFT-01)
    verlangen, reichen `fake_cli_ruhig_struct.py` — die nackten Punkte des
    ruhigen Laeufers waeren strukturiert `KIND_UNKNOWN` -> fail-closed.
    """
    prompt = tmp_path / "prompt.md"
    prompt.write_text("sag OK\n", encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI",
                       str(_REPO / "tests" / "fixtures" / fake_cli))
    monkeypatch.setenv("KS_FAKE_CLI_ARGS", "--dauer 0.1 --takt 0.05")
    monkeypatch.setenv("KS_OTEL_COLLECTOR_ENDPOINT",
                       "http://127.0.0.1:%d" % _freier_port())
    if starte is None:
        starte = lambda: {"zustand": "fehlschlag", "pid": None,
                          "grund": "Start-Attrappe (Test): kein echter Start"}
    monkeypatch.setattr(oc, "starte_dienst", starte)
    if tracing:
        monkeypatch.setenv("KS_SPUREN_AN", "true")
    else:
        monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    args = types.SimpleNamespace(
        cli="opencode", model="fake/x", prompt_file=str(prompt),
        effort=None, rolle=None, timeout=0,
        welle_id=None, set_id=None, main_root=None, kein_run_marker=True,
        puls_datei=None)
    rc = ca.cmd_run(args)
    fang = capsys.readouterr()
    return rc, fang.out, fang.err


def test_adapter_warnt_genau_einmal_bei_fehlendem_dienst(
        monkeypatch, capsys, tmp_path):
    """Mitschrift AN + Dienst weg + Start scheitert -> EINE deutliche Zeile:
    was fehlt, welche Folge, welcher GRUND, welcher Befehl hilft (E1B-3)."""
    rc, out, err = _adapter_lauf(monkeypatch, capsys, tmp_path, tracing=True)
    assert err.count(WARN_MARKE) == 1, "erwartet genau eine Warn-Zeile: %r" % err
    assert "4318" in err or "127.0.0.1" in err, "die Adresse muss genannt sein"
    assert "geht verloren" in err, "die Folge muss genannt sein"
    assert "Grund:" in err, "der Grund des Fehlschlags muss genannt sein"
    assert "Start-Attrappe" in err, "der Grund-Text muss aus dem Ergebnis kommen"
    assert "otel_collector.py ensure" in err, "der helfende Befehl muss genannt sein"


def test_adapter_schweigt_wenn_die_mitschrift_aus_ist(
        monkeypatch, capsys, tmp_path):
    """Mitschrift AUS -> keine Warnung, auch wenn der Dienst fehlt."""
    rc, out, err = _adapter_lauf(monkeypatch, capsys, tmp_path, tracing=False)
    assert WARN_MARKE not in err


def test_fehlender_dienst_laesst_den_lauf_nicht_scheitern(
        monkeypatch, capsys, tmp_path):
    """FAIL-OPEN: die Warnung ist eine Zeile, kein Riegel. Der Lauf endet mit
    Exit 0 und normaler Envelope, als waere der Dienst da."""
    rc, out, err = _adapter_lauf(monkeypatch, capsys, tmp_path, tracing=True,
                                 fake_cli="fake_cli_ruhig_struct.py")
    assert rc == ca.EX_OK, (rc, err[-500:])
    envelope = json.loads(out.strip().splitlines()[-1])
    assert envelope["meta"]["run_status"] == "ok"
    assert envelope["meta"]["abbruch_grund"] is None


# -- E1B-3: die fuenf neuen Pfaeden, alle mit Attrappen --------------------- #

def test_adapter_startet_nichts_und_schweigt_wenn_der_dienst_da_ist(
        monkeypatch, capsys, tmp_path):
    """Punkt 1: Dienst erreichbar -> KEIN Start-Versuch, KEINE Meldung. Der
    Normalfall kostet nur den kurzen Verbindungs-Versuch."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)

    def _verboten():
        raise AssertionError(
            "starte_dienst darf bei antwortendem Dienst nicht laufen")

    rc, out, err = _adapter_lauf(monkeypatch, capsys, tmp_path, tracing=True,
                                 starte=_verboten,
                                 fake_cli="fake_cli_ruhig_struct.py")
    assert "Uebersetzer" not in err, "keine Meldung im Normalfall: %r" % err
    assert rc == ca.EX_OK


def test_adapter_startet_genau_einmal_und_meldet_erfolg(
        monkeypatch, capsys, tmp_path):
    """Punkt 2-Erfolg: Dienst weg, Start gelingt -> genau EIN Start-Versuch
    und EINE knappe 'gestartet'-Zeile auf stderr (kein Schweigen)."""
    zustand = {"horcht": False}
    starts = []

    def _erreichbar_attrappe(*a, **kw):
        return zustand["horcht"]

    def _start_attrappe():
        starts.append(1)
        zustand["horcht"] = True  # nach dem Start antwortet der Empfaenger
        return {"zustand": "gestartet", "pid": 4321, "grund": None}

    monkeypatch.setattr(oc, "erreichbar", _erreichbar_attrappe)
    rc, out, err = _adapter_lauf(monkeypatch, capsys, tmp_path, tracing=True,
                                 starte=_start_attrappe,
                                 fake_cli="fake_cli_ruhig_struct.py")
    assert len(starts) == 1, "erwartet genau EINEN Start-Versuch: %r" % starts
    assert "wurde gestartet" in err, "Start muss gemeldet werden: %r" % err
    assert WARN_MARKE not in err
    assert rc == ca.EX_OK


def test_adapter_ruehrt_nichts_an_wenn_die_mitschrift_aus_ist(
        monkeypatch, capsys, tmp_path):
    """Punkt 5: Mitschrift AUS -> NICHTS passiert, insbesondere kein
    Verbindungs-Versuch (beide Attrappen wuerden sofort platzen)."""
    def _verboten(*a, **kw):
        raise AssertionError(
            "bei ausgeschalteter Mitschrift darf nichts geprueft/gestartet "
            "werden")

    monkeypatch.setattr(oc, "erreichbar", _verboten)
    rc, out, err = _adapter_lauf(monkeypatch, capsys, tmp_path, tracing=False,
                                 starte=lambda: _verboten())
    assert "Uebersetzer" not in err


# -- E1B-3: die Ensure-Funktion selbst (Rueckgabewerte, nie Ausnahmen) ------- #

def test_ensure_funktion_startet_nicht_wenn_der_dienst_antwortet(monkeypatch):
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)

    def _verboten():
        raise AssertionError("Start bei antwortendem Dienst verboten")

    monkeypatch.setattr(oc, "starte_dienst", _verboten)
    assert oc.ensure_dienst() == {"zustand": "antwortet", "gestartet": False,
                                  "grund": None}


def test_ensure_funktion_startet_genau_einmal_bis_der_dienst_horcht(
        monkeypatch):
    zustand = {"horcht": False}
    starts = []
    monkeypatch.setattr(oc, "erreichbar",
                        lambda *a, **kw: zustand["horcht"])

    def _start():
        starts.append(1)
        zustand["horcht"] = True
        return {"zustand": "gestartet", "pid": 123, "grund": None}

    monkeypatch.setattr(oc, "starte_dienst", _start)
    erg = oc.ensure_dienst(warte_s=2.0)
    assert starts == [1], "genau EIN Start-Versuch: %r" % starts
    assert erg == {"zustand": "gestartet", "gestartet": True, "grund": None}


def test_ensure_funktion_meldet_fehlschlag_mit_grund(monkeypatch):
    """Punkt 3 (Funktions-Seite): Start scheitert -> Fehlschlag mit Grund,
    als WERT — nicht als Ausnahme, nicht als Programm-Ende."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: False)
    monkeypatch.setattr(oc, "starte_dienst", lambda: {
        "zustand": "fehlschlag", "pid": None,
        "grund": "Programm fehlt (Attrappe)"})
    erg = oc.ensure_dienst(warte_s=0.3)
    assert erg["zustand"] == "fehlschlag"
    assert erg["gestartet"] is False
    assert "Programm fehlt" in erg["grund"]


def test_ensure_funktion_wirft_nie_auch_nicht_wenn_alles_knallt(monkeypatch):
    """Punkt 5: die Ensure-Funktion wirft NIE — auch nicht, wenn der Start
    selbst eine Ausnahme wirft."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: False)

    def _knall():
        raise OSError("Attrappe: Start knallt")

    monkeypatch.setattr(oc, "starte_dienst", _knall)
    erg = oc.ensure_dienst(warte_s=0.3)
    assert erg["zustand"] == "fehlschlag"
    assert erg["gestartet"] is False
    assert "Attrappe" in erg["grund"]


def test_starte_dienst_meldet_fehlendes_programm_statt_zu_werfen(
        monkeypatch, tmp_path):
    """Punkt 5 (zweite Haelfte): Programm fehlt -> Fehlschlag-Wert mit Grund,
    keine Ausnahme, kein Prozess-Versuch."""
    monkeypatch.setenv("KS_OTELCOL_EXE", str(tmp_path / "gibts-nicht.exe"))
    erg = oc.starte_dienst()
    assert erg["zustand"] == "fehlschlag"
    assert erg["pid"] is None
    assert "Programm nicht gefunden" in erg["grund"]


def test_starte_dienst_erbt_nicht_den_ordner_des_aufrufers(monkeypatch, tmp_path):
    """#5245: Der Sammler ist ein Dauerprozess und bekommt den Zustandsordner
    als Arbeitsordner, nicht den Ticket-Ordner des Aufrufers (Windows sperrt
    das Loeschen eines Ordners, solange er Arbeitsverzeichnis eines Prozesses
    ist). Programm und Konfiguration darum absolut."""
    aufrufer = tmp_path / "aufrufer"
    aufrufer.mkdir()
    zustand = tmp_path / "runtime" / "temp_reports"
    config = tmp_path / "config" / "otel_collector.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("receivers: {}\n", encoding="ascii")
    exe = tmp_path / "bin" / "otelcol-contrib.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("dummy", encoding="ascii")
    monkeypatch.setenv("KS_OTELCOL_EXE", str(exe))
    monkeypatch.setattr(oc, "STATE_DIR", zustand)
    monkeypatch.setattr(oc, "PID_PATH", zustand / "otelcol.pid")
    monkeypatch.setattr(oc, "LOG_PATH", zustand / "otelcol.log")
    monkeypatch.setattr(oc, "CONFIG_PATH", config)
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **k: False)
    monkeypatch.chdir(aufrufer)
    aufrufe = []

    class Kind:
        pid = 4242

    def popen(*args, **kwargs):
        aufrufe.append((args, kwargs))
        return Kind()
    monkeypatch.setattr(oc.subprocess, "Popen", popen)

    erg = oc.starte_dienst()

    assert erg["zustand"] == "gestartet", erg
    assert len(aufrufe) == 1
    (argv,), kwargs = aufrufe[0]
    cwd = kwargs.get("cwd")
    assert cwd, "cwd muss gesetzt sein"
    assert Path(cwd).is_dir()
    assert Path(cwd).resolve() != aufrufer.resolve()
    assert Path(cwd).resolve() == zustand.resolve()
    assert Path(argv[0]).is_absolute()
    cfg = argv[argv.index("--config") + 1]
    assert Path(cfg).is_absolute()


# -- Mini-Fix W-LANGSTACK-E1B-3: die Frist schliesst den Start-Aufruf ein --- #
#
# Belegte Skizze des Pruef-Tors: eine Start-Attrappe, die laenger braucht als
# die Gesamtgrenze, hielt den Aufrufer doch bis zum Ende der Attrappe fest
# (damals ~6 s statt < 4 s) — die Grenze galt nur fuer das Warten NACH dem
# Start. Der Start-Aufruf steht jetzt mit in der Frist. Beide Tests kommen
# ohne echten Prozess-Start und ohne Netz aus (reine Attrappen).

def test_ensure_haelt_die_gesamtfrist_auch_wenn_der_start_haengt(monkeypatch):
    """Eine Start-Attrappe, die laenger braucht als die Gesamtgrenze
    (pruef_timeout + warte_s), darf den Aufrufer nicht laenger festhalten
    als die Grenze (plus kleine Toleranz) — und das Ergebnis ist Fehlschlag
    mit benanntem Grund."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: False)

    def _haengender_start():
        time.sleep(6.0)  # deutlich ueber der Grenze von 1,0 s
        return {"zustand": "gestartet", "pid": 1, "grund": None}

    monkeypatch.setattr(oc, "starte_dienst", _haengender_start)
    beginn = time.monotonic()
    erg = oc.ensure_dienst(pruef_timeout=0.3, warte_s=0.7)
    dauer = time.monotonic() - beginn
    assert erg["zustand"] == "fehlschlag", erg
    assert erg["gestartet"] is False
    assert "ueberschritt die Frist" in erg["grund"], erg["grund"]
    assert dauer < 0.3 + 0.7 + 0.5, (
        "ensure_dienst kehrte erst nach %.2f s zurueck — die Frist muss den "
        "Start-Aufruf einschliessen" % dauer)


def test_ensure_wartet_nicht_auf_den_ueberzaehligen_start_faden(monkeypatch):
    """Der ueberzaehlige Start-Faden haelt den Aufrufer NICHT auf: der Aufruf
    kehrt zurueck, waehrend der Fade noch haengt, und der Faden ist Daemon
    (blockiert auch das Programm-Ende nicht)."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: False)
    kasten = {}
    freigabe = threading.Event()

    def _haengender_start():
        kasten["faden"] = threading.current_thread()
        freigabe.wait(6.0)  # haengt, bis der Test freigibt
        kasten["fertig"] = True
        return {"zustand": "gestartet", "pid": 1, "grund": None}

    monkeypatch.setattr(oc, "starte_dienst", _haengender_start)
    beginn = time.monotonic()
    erg = oc.ensure_dienst(pruef_timeout=0.2, warte_s=0.3)
    dauer = time.monotonic() - beginn
    assert erg["zustand"] == "fehlschlag", erg
    assert dauer < 0.2 + 0.3 + 0.5, (
        "der Aufrufer wartete %.2f s — er darf nicht auf den Faden warten"
        % dauer)
    faden = kasten.get("faden")
    assert faden is not None, "Vorbedingung: die Attrappe muss gelaufen sein"
    assert faden.is_alive(), (
        "der Start-Faden haengt noch — der Aufrufer ist trotzdem zurueck "
        "(genau das ist der Beweis, dass niemand auf ihn wartet)")
    assert faden.daemon, (
        "der ueberzaehlige Faden muss Daemon sein, sonst blockiert er das "
        "Programm-Ende")
    freigabe.set()
    faden.join(timeout=5.0)  # Test-Aufraeumen, nicht Produktions-Pfad
    assert kasten.get("fertig") is True, "Aufraeumen: Attrappe muss enden"


# --- 9: W-OTELCOLLECTOR-MAIN-1 — ein Dienst, eine Konfiguration, ein Zustand #
#
# Belegter Fehler (2026-10-22): Konfiguration/PID/Log hingen an __file__, also
# am Arbeitsordner des startenden Sets. Jedes Set startete "seinen" Dienst mit
# "seinem" (alten) Stand; die auf main veroeffentlichte Fassung lief im
# Betrieb nicht, weil der Port vom fremd gestarteten Dienst belegt war.
# Diese Tests nageln die Wurzel fest: Bezugsort ist der Hauptordner, und
# "antwortet jemand" genuegt nicht — es muss UNSERE Konfiguration sein.

FREMD_PFAD = (PROBE_HAUPT.replace("/", "\\") + "_set-r-6\\"
              "config\\otel_collector.yaml")
FREMD_ZEILE = ("C:/Users/user/tools/otelcol/otelcol-contrib.exe --config "  # benutzerpfad-ok: synthetische Prozesszeile
               + FREMD_PFAD)


def _ps_attrappe(stdout, returncode=0):
    return subprocess.CompletedProcess(args=[], returncode=returncode,
                                       stdout=stdout, stderr="")


def _fixture_hauptordner(tmp_path):
    """Ein Ordner, der als Hauptordner durchgeht (Konfiguration liegt drin)."""
    (tmp_path / "config").mkdir(parents=True)
    (tmp_path / "config" / "otel_collector.yaml").write_text(
        "receivers: {}\n", encoding="utf-8")
    return tmp_path


def test_hauptordner_nimmt_ks_main_root_wenn_die_konfiguration_dort_liegt(
        monkeypatch, tmp_path):
    haupt = _fixture_hauptordner(tmp_path)
    monkeypatch.setenv("KS_MAIN_ROOT", str(haupt))
    assert oc._haupt_ordner() == haupt


def test_hauptordner_ignoriert_ks_main_root_ohne_konfiguration(
        monkeypatch, tmp_path):
    """Eine Ansage ohne Konfiguration ist keine Ansage — dann entscheidet die
    naechste Stufe (hier: kein git -> lauter Rueckfall)."""
    leer = tmp_path / "leer"
    leer.mkdir()
    monkeypatch.setenv("KS_MAIN_ROOT", str(leer))
    monkeypatch.setattr(oc, "_haupt_ordner_gemeldet", False)

    def _kein_git(*_a, **_kw):
        raise FileNotFoundError("git fehlt (Attrappe)")

    monkeypatch.setattr(oc.subprocess, "run", _kein_git)
    assert oc._haupt_ordner() == oc.REPO_ROOT


def test_hauptordner_nimmt_den_ersten_worktree_eintrag(monkeypatch):
    """Stufe (b): `git worktree list --porcelain` — der ERSTE Eintrag ist der
    Haupt-Arbeitsbaum (gemessen 2026-10-22 in diesem Repo)."""
    monkeypatch.setenv("KS_MAIN_ROOT", str(_REPO / "gibt-es-nicht"))
    monkeypatch.setattr(oc.subprocess, "run", lambda *_a, **_kw: _ps_attrappe(
        "worktree " + PROBE_HAUPT + "\n"
        "HEAD abc\nbranch refs/heads/main\n\n"
        "worktree " + PROBE_DACH + "/9001\n"
        "HEAD def\nbranch refs/heads/ticket/9001-x\n"))
    assert oc._haupt_ordner() == Path(PROBE_HAUPT)


def test_hauptordner_fallback_meldet_laut_und_nur_einmal(
        monkeypatch, capsys):
    """Stufe (c): kein KS_MAIN_ROOT, kein git -> eigener Ordner, EINE laute
    Meldung je Prozess (nicht bei jedem Aufruf), keine Ausnahme."""
    monkeypatch.delenv("KS_MAIN_ROOT", raising=False)
    monkeypatch.setattr(oc, "_haupt_ordner_gemeldet", False)

    def _kein_git(*_a, **_kw):
        raise FileNotFoundError("git fehlt (Attrappe)")

    monkeypatch.setattr(oc.subprocess, "run", _kein_git)
    assert oc._haupt_ordner() == oc.REPO_ROOT
    assert oc._haupt_ordner() == oc.REPO_ROOT
    err = capsys.readouterr().err
    assert err.count("Hauptordner nicht ermittelbar") == 1, (
        "erwartet genau EINE Meldung: %r" % err)
    assert "Hauptordner nicht ermittelbar (git): FileNotFoundError" in err, (
        "ohne KS_MAIN_ROOT muss die git-Fehlerart der genannte Grund sein: %r"
        % err)
    assert str(oc.REPO_ROOT) in err, "der benutzte Ordner muss genannt sein"


def test_hauptordner_fallback_nennt_gesetztes_aber_unbrauchbares_main_root(
        monkeypatch, capsys, tmp_path):
    """Audit-Befund 2026-10-22: stand KS_MAIN_ROOT und lag dort keine
    Konfiguration, behauptete die Meldung 'kein KS_MAIN_ROOT'. Falsch — die
    Variable ist gesetzt, nur der Pfad ist unbrauchbar. Der Rueckfall bleibt
    derselbe, der genannte Grund muss stimmen (eine Zeile, kein Geheimnis)."""
    leer = tmp_path / "leer"
    leer.mkdir()
    monkeypatch.setenv("KS_MAIN_ROOT", str(leer))
    monkeypatch.setattr(oc, "_haupt_ordner_gemeldet", False)

    def _kein_git(*_a, **_kw):
        raise FileNotFoundError("git fehlt (Attrappe)")

    monkeypatch.setattr(oc.subprocess, "run", _kein_git)
    assert oc._haupt_ordner() == oc.REPO_ROOT
    err = capsys.readouterr().err
    assert "gesetzt, aber dort keine config/otel_collector.yaml" in err, err
    assert "kein KS_MAIN_ROOT" not in err, (
        "KS_MAIN_ROOT IST gesetzt — diese Behauptung waere falsch: %r" % err)
    assert str(leer) in err, "der unbrauchbare Pfad muss genannt sein: %r" % err
    assert err.count("\n") == 1, "die Meldung bleibt EINE Zeile: %r" % err


def test_config_pid_und_log_liegen_im_hauptordner():
    """Die drei Pfade haengen am ermittelten Hauptordner — nicht an __file__."""
    assert oc.CONFIG_PATH == oc.HAUPT_ORDNER / "config" / "otel_collector.yaml"
    assert oc.PID_PATH == oc.HAUPT_ORDNER / "_runtime" / "temp_reports" / \
        "otelcol.pid"
    assert oc.LOG_PATH == oc.HAUPT_ORDNER / "_runtime" / "temp_reports" / \
        "otelcol.log"


def test_kommandozeile_wird_nur_um_das_config_argument_gelesen():
    assert oc._config_aus_kommandozeile(FREMD_ZEILE) == FREMD_PFAD
    # Anfuehrungszeichen und Leerzeichen im Programm-Pfad stoeren nicht.
    assert oc._config_aus_kommandozeile(
        '"C:/Program Files/otelcol/otelcol-contrib.exe" --config '
        '"D:/x y/otel.yaml"') == "D:/x y/otel.yaml"
    # Gleichungs-Form und Zeilen ohne --config.
    assert oc._config_aus_kommandozeile("otelcol --config=D:/a/b.yaml") == \
        "D:/a/b.yaml"
    assert oc._config_aus_kommandozeile("otelcol --other D:/a.yaml") is None


@pytest.mark.skipif(os.name != "nt", reason="CIM-Abfrage gibt es nur auf Windows")
def test_laufende_konfiguration_liest_den_config_pfad(monkeypatch):
    monkeypatch.setattr(oc, "_laufende_konfiguration", _ECHTE_PROZESS_ABFRAGE)
    monkeypatch.setattr(oc.subprocess, "run",
                        lambda *_a, **_kw: _ps_attrappe(FREMD_ZEILE + "\n"))
    assert oc._laufende_konfiguration() == FREMD_PFAD


@pytest.mark.skipif(os.name != "nt", reason="CIM-Abfrage gibt es nur auf Windows")
def test_laufende_konfiguration_sagt_nichts_bei_fehler(monkeypatch):
    """Fail-open: Abfrage scheitert -> None (keine Aussage), keine Ausnahme."""
    monkeypatch.setattr(oc, "_laufende_konfiguration", _ECHTE_PROZESS_ABFRAGE)

    def _knall(*_a, **_kw):
        raise OSError("powershell fehlt (Attrappe)")

    monkeypatch.setattr(oc.subprocess, "run", _knall)
    assert oc._laufende_konfiguration() is None
    monkeypatch.setattr(oc.subprocess, "run",
                        lambda *_a, **_kw: _ps_attrappe("", returncode=1))
    assert oc._laufende_konfiguration() is None


def test_ensure_meldet_fremde_konfiguration_und_startet_nichts(monkeypatch):
    """Punkt 3: antwortet der Dienst mit fremder Konfiguration, ist das
    Ergebnis `laeuft_fremd` — und es wird NICHTS gestartet."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)
    monkeypatch.setattr(oc, "_laufende_konfiguration", lambda: FREMD_PFAD)

    def _verboten():
        raise AssertionError(
            "bei fremder Konfiguration darf nichts gestartet werden")

    monkeypatch.setattr(oc, "starte_dienst", _verboten)
    erg = oc.ensure_dienst()
    assert erg["zustand"] == "laeuft_fremd", erg
    assert erg["gestartet"] is False
    assert erg["grund"] == oc.FREMD_GRUND
    assert erg["konfiguration"] == FREMD_PFAD


def test_ensure_bleibt_bei_eigener_konfiguration_still(monkeypatch):
    """Gegenprobe: laeuft der Dienst mit UNSERER Konfiguration, bleibt es beim
    bisherigen 'antwortet' (kein Fehlalarm)."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)
    monkeypatch.setattr(oc, "_laufende_konfiguration",
                        lambda: str(oc.CONFIG_PATH))

    def _verboten():
        raise AssertionError("Start bei antwortendem Dienst verboten")

    monkeypatch.setattr(oc, "starte_dienst", _verboten)
    assert oc.ensure_dienst() == {"zustand": "antwortet",
                                 "gestartet": False, "grund": None}


def test_ensure_bleibt_bei_unbekannter_konfiguration_fail_open(monkeypatch):
    """Nicht ermittelbar ist NICHT fremd: es gilt weiter 'antwortet'."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)
    monkeypatch.setattr(oc, "_laufende_konfiguration", lambda: None)
    assert oc.ensure_dienst()["zustand"] == "antwortet"


def test_ensure_cli_meldet_fremde_konfiguration_laut(monkeypatch, capsys):
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)
    monkeypatch.setattr(oc, "_laufende_konfiguration", lambda: FREMD_PFAD)
    assert oc.main(["ensure"]) == 1
    err = capsys.readouterr().err
    assert "FREMDER KONFIGURATION" in err
    assert oc.FREMD_GRUND in err
    assert str(oc.CONFIG_PATH) in err


def test_status_nennt_die_laufende_fremde_konfiguration(monkeypatch, capsys):
    """Punkt 3: `status` sagt, WESSEN Konfiguration laeuft — mit dem Zusatz,
    dass dieser Dienst nicht neu gestartet wird."""
    monkeypatch.setattr(oc, "_laeuft", lambda: (None, False))
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)
    monkeypatch.setattr(oc, "_laufende_konfiguration", lambda: FREMD_PFAD)
    assert oc.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Laufende Konfiguration: fremd: %s" % FREMD_PFAD in out, out
    assert "weicht ab" in out and "nicht neu gestartet" in out
    assert "Konfiguration: %s" % oc.CONFIG_PATH in out


def test_status_ohne_aussage_sagt_das(monkeypatch, capsys):
    monkeypatch.setattr(oc, "_laeuft", lambda: (None, False))
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: False)
    monkeypatch.setattr(oc, "_laufende_konfiguration", lambda: None)
    assert oc.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Laufende Konfiguration: nicht ermittelbar" in out, out


def test_adapter_meldet_fremde_konfiguration_mit_grund(
        monkeypatch, capsys, tmp_path):
    """Punkt 3 (Adapter-Seite): laeuft der Sammel-Dienst mit fremder
    Konfiguration, schreibt `cli_adapter._collector_sicherstellen` genau eine
    `[TELEMETRIE]`-Zeile mit `FREMDER Konfiguration` und dem Fremd-Pfad; die
    Warn-Marke fuer 'antwortet nicht' kommt in diesem Fall nicht. Der Lauf
    bleibt fail-open (Exit 0)."""
    monkeypatch.setattr(oc, "erreichbar", lambda *a, **kw: True)
    monkeypatch.setattr(oc, "_laufende_konfiguration", lambda: FREMD_PFAD)
    rc, out, err = _adapter_lauf(monkeypatch, capsys, tmp_path, tracing=True,
                                 fake_cli="fake_cli_ruhig_struct.py")
    fremd_zeilen = [z for z in err.splitlines()
                    if "[TELEMETRIE]" in z and "FREMDER Konfiguration" in z]
    assert len(fremd_zeilen) == 1, err
    assert FREMD_PFAD in fremd_zeilen[0], fremd_zeilen[0]
    assert WARN_MARKE not in err, err
    assert rc == ca.EX_OK



# --- W5 L7: Programm-Vorgabe unter POSIX (Linux-Programm, kein Download) ---

def test_exe_posix_vorgabe_und_pfad(monkeypatch, tmp_path):
    import shutil
    from types import SimpleNamespace
    monkeypatch.setattr(oc, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.delenv("KS_OTELCOL_EXE", raising=False)
    monkeypatch.setattr(shutil, "which", lambda n: None)
    assert oc._exe() == os.path.expanduser(oc.DEFAULT_EXE_POSIX)  # benutzerpfad-ok: nur Pfadvergleich, kein Lesen
    monkeypatch.setattr(shutil, "which", lambda n: "/mnt/c/x/otelcol-contrib")
    assert oc._exe() == os.path.expanduser(oc.DEFAULT_EXE_POSIX)  # benutzerpfad-ok: nur Pfadvergleich, kein Lesen
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/local/bin/otelcol-contrib")
    assert oc._exe() == "/usr/local/bin/otelcol-contrib"
    monkeypatch.setenv("KS_OTELCOL_EXE", "/x/y")
    assert oc._exe() == "/x/y"


def test_exe_windows_vorgabe_unveraendert(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(oc, "os", SimpleNamespace(**{**vars(os), "name": "nt"}))
    monkeypatch.delenv("KS_OTELCOL_EXE", raising=False)
    assert oc._exe() == oc.DEFAULT_EXE


def test_pid_alter_plan_ort_wird_nicht_mehr_gelesen(tmp_path, monkeypatch, capsys):
    """E5e #1399: der Uebergang vom alten Ort (plan/temp_reports) ist entfallen."""
    haupt = tmp_path / "haupt"
    alt = haupt / "plan" / "temp_reports" / "otelcol.pid"
    alt.parent.mkdir(parents=True)
    alt.write_text("4242", encoding="ascii")
    neu = haupt / "_runtime" / "temp_reports" / "otelcol.pid"
    monkeypatch.setattr(oc, "HAUPT_ORDNER", haupt)
    monkeypatch.setattr(oc, "PID_PATH", neu)
    assert oc._pid_lesen() is None
    assert alt.is_file() and not neu.exists()
    assert capsys.readouterr().err == ""


def test_pid_uebergang_beide_fehlen_gibt_none(tmp_path, monkeypatch):
    haupt = tmp_path / "haupt"
    monkeypatch.setattr(oc, "HAUPT_ORDNER", haupt)
    monkeypatch.setattr(oc, "PID_PATH", haupt / "_runtime" / "temp_reports" / "otelcol.pid")
    assert oc._pid_lesen() is None


@pytest.mark.parametrize('zustand,pids', [('passt', '123'), ('fremd', '123'),
    ('nicht_erreichbar', ''), ('nicht_ermittelbar', ''), ('nicht_ermittelbar', '123\n456')])
def test_pruefe_dienst_liest_nur(tmp_path, monkeypatch, zustand, pids):
    """B2 E7c: faengt falschen Listener und Schreibwirkung; nicht alte Konfigurationsbytes.

    Naechster: test_fremde_konfiguration prueft keine Port-Zuordnung.
    Rueckverfolgung B2 E7c: Kosten/Tokens aus vollstaendig zugeordneten Generationen.
    """
    from types import SimpleNamespace
    calls = []
    config = tmp_path / 'collector.yaml'
    monkeypatch.setattr(oc, 'CONFIG_PATH', config)
    monkeypatch.setenv('KS_OTEL_COLLECTOR_ENDPOINT', 'http://localhost:54321')
    monkeypatch.setattr(oc, 'os', SimpleNamespace(**{**vars(os), 'name': 'nt'}))
    monkeypatch.setattr(oc, 'erreichbar', lambda *a, **k: zustand != 'nicht_erreichbar')
    monkeypatch.setattr(oc, 'starte_dienst', lambda: pytest.fail('Start in read-only proof'))
    def run(argv, **kwargs):
        calls.append(argv[-1])
        if 'Get-NetTCPConnection' in argv[-1]:
            assert '-LocalPort 54321 -State Listen' in argv[-1]
            return SimpleNamespace(returncode=0, stdout=pids)
        assert 'ProcessId=123' in argv[-1]
        path = tmp_path / 'fremd.yaml' if zustand == 'fremd' else config
        return SimpleNamespace(returncode=0, stdout=f'otelcol-contrib.exe --config "{path}"')
    monkeypatch.setattr(oc.subprocess, 'run', run)
    before = list(tmp_path.iterdir())
    result = oc.pruefe_dienst()
    assert result['zustand'] == zustand
    assert result['adresse'] == 'http://localhost:54321'
    assert list(tmp_path.iterdir()) == before
    assert len(calls) <= 2


def test_langsame_dienst_abfrage_sperrt_nicht(tmp_path, monkeypatch):
    """Fehler: 2-s-CIM-Grenze sperrt einen korrekt eingestellten Dienst.

    Nachbar test_pruefe_dienst_laesst_langsame_abfrage_durch prueft pruefe_dienst,
    nicht den Schreibschutz schritt_aktiv. Keine echte CIM-/Langfuse-API-Probe.
    V8: Produktaenderung laut Auftrag, bestehendes 30-s-Budget; keine Testfrist
    wird erhoeht. V3/H2: nur die Prozessgrenze simuliert Dauer, kein Schlafen.
    """
    import json
    from datetime import datetime, timezone
    config = tmp_path / 'collector.yaml'
    config.write_text('processors:\n  transform/sitzungs_usage: {}\nservice:\n'
                      '  pipelines:\n    traces/langfuse:\n'
                      '      processors: [transform/sitzungs_usage]\n', encoding='utf-8')
    start = datetime.fromtimestamp(config.stat().st_mtime + 1, timezone.utc).isoformat()
    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append(kwargs)
        # Deterministische Fremdprozess-Grenze: drei Sekunden bis zur Antwort.
        if kwargs['timeout'] < 3.0:
            raise subprocess.TimeoutExpired(argv, kwargs['timeout'])
        return types.SimpleNamespace(returncode=0, stdout=json.dumps({
            'CommandLine': f'otelcol-contrib.exe --config "{config}"', 'Start': start}))

    monkeypatch.setattr(oc, 'os', types.SimpleNamespace(**{**vars(os), 'name': 'nt'}))
    monkeypatch.setattr(oc.subprocess, 'run', run)
    assert oc.schritt_aktiv('transform/sitzungs_usage') is True
    assert len(aufrufe) == 1
    assert aufrufe[0]['timeout'] == oc.DIENST_PRUEF_TIMEOUT_S == 30.0
    assert oc.PS_TIMEOUT == 2.0


def test_pruefe_dienst_laesst_langsame_abfrage_durch(tmp_path, monkeypatch):
    """Faengt echten Prozess-Timeout; nicht Abfragen ueber 30 s unter Last.

    Naechster: test_pruefe_dienst_liest_nur ersetzt run ohne echtes Zeitlimit.
    V7/V8-Abweichung: Messung 2026-12-24: Port-Abfrage 4,7-5,9 s,
    mit 60-s-Grenze passt nach 5,5 s; deshalb eigene 30-s-Grenze.
    Schwere Probe: zwei Python-Kinder warten je 2,5 s; der echte Timeout
    ist das Pruefgut (H2/V1/V3), keine Synchronisation per Schlafen.
    Verify RED: 2-s-Grenze liefert nicht_ermittelbar statt passt.
    """
    config = tmp_path / 'collector.yaml'
    monkeypatch.setattr(oc, 'CONFIG_PATH', config)
    monkeypatch.setenv('KS_OTEL_COLLECTOR_ENDPOINT', 'http://localhost:54321')
    monkeypatch.setattr(oc, 'os', types.SimpleNamespace(**{**vars(os), 'name': 'nt'}))
    monkeypatch.setattr(oc, 'erreichbar', lambda *a, **k: True)
    calls = []

    def run(argv, **kwargs):
        calls.append(argv[-1])
        output = ('123' if 'Get-NetTCPConnection' in argv[-1]
                  else f'otelcol-contrib.exe --config "{config}"')
        # Only the foreign executable is replaced; timeout and hidden flags stay real.
        child = 'import time; time.sleep(2.5); print(' + repr(output) + ')'
        kwargs.pop('creationflags', None)
        return subprocess.run([sys.executable, '-c', child], check=kwargs.pop('check', False),
                              **kwargs, **verborgen_kwargs())

    monkeypatch.setattr(oc, 'subprocess', types.SimpleNamespace(**{**vars(subprocess), 'run': run}))
    assert oc.pruefe_dienst()['zustand'] == 'passt'
    assert len(calls) == 2
    assert oc.DIENST_PRUEF_TIMEOUT_S >= 30.0
    assert oc.PS_TIMEOUT == 2.0
