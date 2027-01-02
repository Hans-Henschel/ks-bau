#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Die Zugangslisten BEIDER Werkzeuge als EINE Quelle fuer Modellnamen + Hersteller.

W-ADAPTER-ESK-W3 (Bauplan `W-NEU-ADAPTER-ESKALATION-1` Fassung 16, Hans-Bau-Go
2026-08-06). Bis hierher fielen alle Modell-Entscheidungen gegen VIER von Hand
getippte Tabellen im Code (B17): die damalige Gegencheck-Paarliste /
die fruehere Gegencheck-Praefixliste / die damalige Eskalations-Aufrufliste /
`model_scores.MODEL_META`. Gemessen am 2026-08-06 waren
davon nur noch 10 von 22 kuratierten Namen im Konto vorhanden, 9 zeigten ins Leere
und 19 erreichbare Modelle waren unbekannt — darunter alle vier Kimi-Modelle.

LEITSATZ (Hans-Entscheid 2026-08-06, Bauplan-Sektion "Leitsatz"):
**Alle Modelle werden einbezogen. Es gibt keinen Ausschluss.** Der Hersteller ist
eine RECHERCHE-Aufgabe, keine Sperre — er wird gebraucht, weil die Fremdheits-Regel
zwei verschiedene Haeuser verlangt (sonst prueft ein Modell sich selbst), aber wo er
fehlt, wird er nachgeschlagen und mit Quelle eingetragen; ein unbekannter Name
erzeugt eine LAUTE Recherche-Meldung statt eines stillen Rausfalls.
Zwei belegte Governance-Ausnahmen: (1) W2 (SYS-MODELLWAHL-01, 2026-09-18), die DATEN-Sperrliste
`GESPERRT` haelt zwei Modelle mit belegten Ausfallbildern hart draussen — Grund
je Zeile dort, der Ausschluss wird laut gemeldet, nicht still vollzogen; (2) W8
(2026-09-22), die von Hans kuratierte, abschliessende `FAMILIEN_ALLOWLIST`.

Dieses Modul kennt KEINE Wertung und KEINE Reihenfolge — es liefert nur Namen und
Herkunft. Sortiert wird anderswo (W5/W6).

WICHTIG — kein Import von `gegencheck`/`eskalation` hier. Die Richtung ist
einseitig: die beiden importieren dieses Modul, nicht umgekehrt.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys

# Direkter Modulname: kein Konflikt mit fremden Paketen namens scripts.
_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.insert(0, _HIER)
import modellkarte_tabellen as _kartentabellen

#: S3.5 — die Registry wird je Lauf EINMAL abgefragt, nicht je Pruefer.
#: Wert + Konsequenz (kein stilles Limit): ein Zusatz-Prozessstart pro Lauf;
#: gemessen 2026-08-06 antwortet `opencode models` in unter zwei Sekunden.
_CACHE = {}
_ABLAGE_UEBERSPRUNGEN = False   # W8-E2: gesetzt, wenn cache_leeren die Ablage nicht leeren konnte
_KATALOG_NICHT_GELADEN = object()

#: Zeitgrenze fuer den Registry-Aufruf. Laeuft sie ab, gilt S3.4 (lauter
#: Rueckfall), NICHT ein stiller Abbruch.
REGISTRY_TIMEOUT_S = 20

# --------------------------------------------------------------------------- #
# Hersteller — belegt, nicht geraten
# --------------------------------------------------------------------------- #
#
# ZWEI VERSCHIEDENE DINGE, die man leicht verwechselt (und der Bauplan hat es in
# Fassung 12 auch verwechselt — S3.3, von beiden Kontra-Pruefern kassiert):
#
#   * Bei `openai/`, `zai-coding-plan/`, `kimi-code-plan-cn/` (bzw.
#     `kimi-code-plan-global/`) und `kimi-for-coding/` ist das Praefix ein
#     ANBIETER-KONTO — dort ist der Anbieter zugleich der Hersteller.
#     Kimi-Abo beendet (Hans 2026-10-01, KADER): die Kimi-Konten stehen nicht
#     mehr in FAMILIEN_ALLOWLIST; die Hersteller-Zuordnung hier bleibt als
#     Herkunftsbeleg (ohne Wahl-Effekt — gewaehlt wird nur aus den Positivlisten).
#   * Bei `opencode/` ist das Praefix ein DURCHREICHER (OpenCode Zen). Es sagt
#     ueber den Hersteller NICHTS. Sichtbar am Gegenbeispiel:
#     `opencode/deepseek-v4-flash-free` kommt heute nur deshalb durch die
#     Fremdheits-Pruefung, weil zufaellig "deepseek" im Modellnamen steht.
#
#: Praefix -> Hersteller-Familie, NUR fuer echte Anbieter-Konten.
#:
#: deepseek (W1, SYS-MODELLWAHL-01, 2026-09-18): `deepseek/` ist ein ECHTES
#: Konto-Praefix (NICHT nur `opencode/`-Durchreicher). Am 2026-09-25 waren
#: `deepseek/deepseek-flash` (Katalog: DeepSeek V4.1 Flash) und
#: `deepseek/deepseek-v4-pro` live. Seit #3360 ist das Direkt-Konto ueber
#: CLI_KONTO_AUSSCHLUSS ausgeschlossen; die Herkunftszuordnung bleibt. Quelle fuer
#: "Anbietername = Hersteller": interne Symmetrie zu openai/zai-coding-plan/
#: anthropic — eine externe Doku-Quelle ist nicht auffindbar und wird NICHT
#: erfunden (P0 "nie raten"). Der Konto-Eintrag wirkt praefixweit; die
#: FAMILIEN_ALLOWLIST waehlt darunter nur die gewollten Basisnamen aus.
ANBIETER_IST_HERSTELLER = {
    "openai": "openai",
    "zai-coding-plan": "zai",
    "kimi-for-coding": "moonshot",
    "kimi-code-plan-cn": "moonshot",
    "kimi-code-plan-global": "moonshot",
    "anthropic": "anthropic",
    "deepseek": "deepseek",
}

#: Durchreicher — das Praefix sagt hier nichts ueber den Hersteller.
#: `commandcode` (Command-Code-Abo, in pi und opencode als Provider sichtbar,
#: Ticket #867): Aggregator mit rund 70 Modellen je CLI (Stand 2026-11-16) unter `commandcode/<lieferant>/<modell>`.
DURCHREICHER = ("opencode", "opencode-go", "agy", "commandcode")


#: Katalog-`family` -> Hersteller-Familie. Der Vergleich ist case-insensitiv
#: und laeuft per Praefix, weil der Katalog z. B. `deepseek-flash` und
#: `deepseek-thinking` getrennt fuehrt, die Fremdheits-Pruefung aber das Haus
#: braucht.
#: gpt -> openai: `openai/gpt-5.6-luna`, `-sol` und `-terra` stehen bereits in
#: der Zugangsliste unter dem OpenAI-Konto; Luna/Sol/Terra sind Groessenklassen
#: derselben Reihe (Hans 2026-08-17). `opencode-go/gpt-5.6-luna` ist dasselbe
#: Modell ueber einen anderen Weg.
#: hy -> tencent: Katalog-Anzeigename `Hy3`, family `Hy` - Tencent Hunyuan.
KATALOG_FAMILY_HERSTELLER = (
    ("deepseek", "deepseek"),
    ("glm", "zai"),
    ("kimi", "moonshot"),
    ("qwen", "alibaba"),
    ("minimax", "minimax"),
    ("mimo", "xiaomi"),
    ("grok", "xai"),
    ("gpt", "openai"),
    ("hy", "tencent"),
    ("claude", "anthropic"),
    ("gemini", "google"),
    # SYS-MODELLWAHL-01 E4 — Familien-Heilung (belegt, nicht geraten). Der
    # E4-Melder `familien_drift` benennt genau die live vorkommenden Katalog-
    # `family`-Strings, die hier fehlen; jede Zeile heilt ALLE Modelle ihrer
    # Familie auf einmal (datengetrieben, per-Praefix `startswith`).
    # nemotron -> NVIDIA: family 'nemotron'/'nemotron-free' (nemotron-3.5-lightning-
    #   free). Beleg: docs/referenz/REFERENZ_Modell-Kategorien-v0.md:83
    #   (developer.nvidia.com nemotron-3-5-lightning); deckungsgleich mit dem
    #   belegten HERSTELLER_BELEGT-Einzeleintrag opencode/nemotron-3-ultra-free.
    ("nemotron", "nvidia"),
    # ling -> Ant Group / inclusionAI: family 'ling' (ling-3.0-flash-fin-free).
    #   Beleg: HERSTELLER_BELEGT['opencode/ling-3.0-flash-free'] (businesswire.com
    #   2026-07-26 'Ant Group Unveils Ling-3.0-Flash').
    ("ling", "ant-group"),
    # muse -> Meta (Superintelligence Labs) Muse Spark: family 'muse'/'muse-free'
    #   (muse-spark-1.2/1.3 [+contributor-free]). Beleg: techcrunch.com 2026-07-09
    #   'Meta enters the crowded AI coding battle with Muse Spark 1.1', cnbc.com
    #   2026-08-05, openrouter.ai/meta/muse-spark-1.3-contributor.
    ("muse", "meta"),
)

#: Recherchierte Hersteller der Durchreicher-Modelle: Durchreicher/Modell-ID ->
#: (Familie, Quelle). JEDE Zeile traegt ihre Quelle. Wer hier etwas ergaenzt,
#: ergaenzt auch den konkreten Durchreicher und die Quelle — geraten wird nicht
#: (P0: "nie eine Ursache raten").
HERSTELLER_BELEGT = {
    # #3360: Die freigegebenen Go-Wege muessen auch ohne lokalen Live-Katalog
    # dieselbe belegte Familie liefern (z.B. im frischen CI-Runner).
    # Quelle: REFERENZ_Modell-Kategorien-v0.md, Tabelle B, Stand 2026-12-02;
    # Join auf die Basismodelle DeepSeek V4.1 Flash und GLM-5.3 Flash.
    "opencode-go/deepseek-v4.1-flash": (
        "deepseek",
        "docs/referenz/REFERENZ_Modell-Kategorien-v0.md, Tabelle B: "
        "opencode-go/deepseek-v4.1-flash = DeepSeek V4.1 Flash (2026-12-02)",
    ),
    "opencode-go/glm-5.3-flash": (
        "zai",
        "docs/referenz/REFERENZ_Modell-Kategorien-v0.md, Tabelle B: "
        "opencode-go/glm-5.3-flash = GLM-5.3 Flash (2026-12-02)",
    ),
    # Ticket #867 (Hans 2026-11-16): vom Command-Code-Abo genau diese zwei Modelle.
    # Der Lieferanten-Unterpfad (`deepseek/`, `z-ai/`) ist der Namensraum des
    # Herstellers in der Command-Code-Modellliste (`pi --list-models`, Abrufstand
    # 2026-11-16); die Auswahl steht in KONTO_ALLOWLIST["commandcode"].
    "commandcode/deepseek/deepseek-v4.1-flash": (
        "deepseek",
        "pi --list-models, Provider commandcode, Unterpfad deepseek/ (Abrufstand 2026-11-16)",
    ),
    "commandcode/z-ai/glm-5.3-flash": (
        "zai",
        "pi --list-models, Provider commandcode, Unterpfad z-ai/ = Z.ai/Zhipu "
        "(Abrufstand 2026-11-16)",
    ),
    "opencode/laguna-s-2.1-free": (
        "poolside",
        "Katalog-Beschreibung woertlich: 'Agentic coding model from Poolside "
        "in the XS size class for local deployment' (~/.cache/opencode/models.json)",
    ),
    "opencode/longcat-2.0-free": (
        "meituan",
        "Katalog-Beschreibung woertlich: 'Meituan LongCat-2.0, a reasoning model "
        "with tool calling and a 1M-token context window'",
    ),
    "opencode/north-mini-code-free": (
        "cohere",
        "Katalog-Beschreibung woertlich: 'Cohere coding model for practical "
        "software engineering and agentic edits'",
    ),
    "opencode/nemotron-3-ultra-free": (
        "nvidia",
        "opencode.ai/docs/zen, Datenschutz-Abschnitt: 'NVIDIA free endpoints' "
        "(abgerufen 2026-08-06)",
    ),
    "opencode/ling-3.0-flash-free": (
        "ant-group",
        "Ant Group / inclusionAI, Ankuendigung 2026-07-26 (businesswire.com): "
        "'Ant Group Unveils Ling-3.0-Flash' (abgerufen 2026-08-06)",
    ),
    "opencode/mimo-v2.5-free": (
        "xiaomi",
        "Xiaomi MiMo, mimo.mi.com/models/mimo-v2.5 + huggingface.co/XiaomiMiMo "
        "(abgerufen 2026-08-06)",
    ),
    "opencode/deepseek-v4-flash-free": (
        "deepseek",
        "Modellname traegt den Hersteller; deckungsgleich mit der bisherigen "
        "Historischer Beleg: Gegencheck-Praefix-Erkennung (heute hier zentral)",
    ),
    # Ticket #3126 E2-B/E5: Gemini 4 Neon ueber agy (Hans 2026-12-03); Gemini 3.8
    # Flash ausgetragen (Hans 2026-12-04, agy 1.5.22 fuehrt es nicht mehr).
    "agy/gemini-4-neon-low": (
        "google",
        "agy models 2026-12-03 (agy 1.5.22): 'gemini-4-neon-low', Gemini-Reihe von Google",
    ),
    "agy/gemini-4-neon-medium": (
        "google",
        "agy models 2026-12-03 (agy 1.5.22): 'gemini-4-neon-medium', Gemini-Reihe von Google",
    ),
    "agy/gemini-4-neon-high": (
        "google",
        "agy models 2026-12-03 (agy 1.5.22): 'gemini-4-neon-high', Gemini-Reihe von Google",
    ),
    "agy/gemini-4-neon-xhigh": (
        "google",
        "agy models 2026-12-03 (agy 1.5.22): 'gemini-4-neon-xhigh', Gemini-Reihe von Google",
    ),
    "agy/gemini-3.7-flash-high": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.7 Flash (High)' nennt den Hersteller",
    ),
    "agy/gemini-3.7-flash-medium": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.7 Flash (Medium)' nennt den Hersteller",
    ),
    "agy/gemini-3.7-flash-low": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.7 Flash (Low)' nennt den Hersteller",
    ),
    "agy/gemini-3.6-flash-high": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.6 Flash (High)' nennt den Hersteller",
    ),
    "agy/gemini-3.6-flash-medium": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.6 Flash (Medium)' nennt den Hersteller",
    ),
    "agy/gemini-3.6-flash-low": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.6 Flash (Low)' nennt den Hersteller",
    ),
    "agy/gemini-3.5-flash-high": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.5 Flash (High)' nennt den Hersteller",
    ),
    "agy/gemini-3.5-flash-medium": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.5 Flash (Medium)' nennt den Hersteller",
    ),
    "agy/gemini-3.5-flash-low": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.5 Flash (Low)' nennt den Hersteller",
    ),
    "agy/gemini-3.1-pro-high": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.1 Pro (High)' nennt den Hersteller",
    ),
    "agy/gemini-3.1-pro-low": (
        "google",
        "agy models (2026-08-15): Anzeigename 'Gemini 3.1 Pro (Low)' nennt den Hersteller",
    ),
    "agy/claude-sonnet-4-6": (
        "anthropic",
        "agy models (2026-08-15): Anzeigename 'Claude Sonnet 4.6 (Thinking)' nennt den Hersteller",
    ),
    "agy/claude-opus-4-6-thinking": (
        "anthropic",
        "agy models (2026-08-15): Anzeigename 'Claude Opus 4.6 (Thinking)' nennt den Hersteller",
    ),
    "agy/gpt-oss-120b-medium": (
        "openai",
        "agy models (2026-08-15): Anzeigename 'GPT-OSS 120B (Medium)' nennt die GPT-OSS-Marke",
    ),
}

#: Modelle, deren Hersteller der ANBIETER BEWUSST NICHT OFFENLEGT.
#: Das ist ein eigener Zustand — NICHT "noch nicht recherchiert". Eine
#: Recherche-Meldung waere hier eine Dauer-Meldung ohne moegliche Abhilfe.
#: Folge: das Modell kann die Zwei-Richtungen-Zusicherung nicht bedienen,
#: solange der Anbieter schweigt. Kein Rauswurf aus Qualitaetsgruenden.
HERSTELLER_NICHT_OFFENGELEGT = {
    "opencode/big-pickle": (
        "OpenCode Zen fuehrt das Modell ausdruecklich als 'stealth model'; "
        "opencode.ai/docs/zen nennt keinen Hersteller (abgerufen 2026-08-06). "
        "Kursierende Zuschreibungen sind unbelegt und werden hier NICHT gefuehrt."
    ),
}

#: W2 (SYS-MODELLWAHL-01, 2026-09-18) — DATEN-Sperrliste: voll-qualifizierte
#: Modell-ID (MIT Praefix, damit ein gleichnamiges Modell hinter einem anderen
#: Konto nicht mitgesperrt wird) -> Grund mit Beleg. Gesperrte IDs fehlen in
#: `alle_kandidaten()` und damit im Pruefer-Weg (gegencheck) UND Bauer-Weg
#: (eskalation) — dem gemeinsamen Auswahl-Punkt. KEIN `if model == ...`-
#: Hardcode (Regel `feedback_modellkarte_einzige_faehigkeits_quelle`): die
#: Sperre ist eine Datenzeile, die man genauso wieder streicht; der Ausschluss
#: wird beim Filtern LAUT gemeldet (P0 "keine stillen Limits").
GESPERRT = {
    "opencode/mimo-v2.5-free": (
        "Wiederholt leere Antworten (Erzaehl-Narration statt Befund, Kontra-"
        "Laufe 3+4) und Kreis bis zur Zeit-Notbremse (3600 s, Zustand "
        "'arbeitet') — belegt in der Akte MEMO_Pruefer-Ausfaelle.md:979/:1138"
    ),
    "opencode/nemotron-3-ultra-free": (
        "n=5 Ausfaelle in zwei Tagen mit vier Bildern: blankes GO ohne "
        "Begruendung, Rohtext 0 Zeichen bei rc=1, Doppelausfall, Anbieter-"
        "Fehler — belegt in der Akte MEMO_Pruefer-Ausfaelle.md:417/:449/:450"
    ),
    "openai/gpt-6-sol-fast": "Hans 2026-09-24: -fast zu teuer",
    "openai/gpt-6-luna-fast": "Hans 2026-09-24: -fast zu teuer",
    "openai/gpt-6.1-sol-fast": "Hans 2026-10-03: -fast zu teuer (wie gpt-6-sol-fast)",
    "openai/gpt-6.1-terra-fast": "Router-Wahl 2026-11-04 (Ticket #1195): -fast nicht freigegeben, analog gpt-6.1-sol-fast (Hans 2026-10-03: -fast zu teuer); fuer terra-fast kein eigener Preisbeleg, rueckholbar",
    "zai-coding-plan/glm-5.3": "Hans 2026-10-16: GLM-5.3 nicht über Zai; nur über opencode-go.",
    "zai-coding-plan/glm-5.3-flash": "Hans 2026-10-16: GLM-5.3 Flash nicht über Zai; nur über opencode-go.",
}

_NEON_NUR_MEDIUM = (
    "agy/gemini-4-neon-medium",
    "#5420: Neon laeuft ohne Aufgaben-Ausnahme aus Tabelle E auf medium "
    "(Hans 2026-12-24; Pruef-Ausnahme Hans 2026-12-30); die Freigabe-Messung "
    "liegt nur dort vor (E4-Messung Gemini 4 Neon, Ticket #3126)",
)
#: Platz-Name oder angeforderte Schreibweise -> (gestarteter Name, Grund mit Beleg).
#: Grundzuordnung; beim Pruefen hat die optionale Aufgaben-Zeile in Tabelle E Vorrang.
#: Kein Ausschluss: der Platz bleibt in Registry, Karte und Rotation, nur der Start
#: nutzt den anderen Namen (bei agy steckt die Denkstufe im Modellnamen).
STARTNAMEN = {
    "agy/gemini-4-neon-low": _NEON_NUR_MEDIUM,
    "agy/gemini-4-neon-high": _NEON_NUR_MEDIUM,
    "agy/gemini-4-neon-xhigh": _NEON_NUR_MEDIUM,
    "agy/gemini-4-neon": _NEON_NUR_MEDIUM,
    "gemini-4-neon-low": _NEON_NUR_MEDIUM,
    "gemini-4-neon-high": _NEON_NUR_MEDIUM,
    "gemini-4-neon-xhigh": _NEON_NUR_MEDIUM,
    "gemini-4-neon": _NEON_NUR_MEDIUM,
    # Auch medium selbst: ohne Konto-Praefix oder in Grossschreibung wird daraus
    # dieselbe eine Schreibweise.
    "gemini-4-neon-medium": _NEON_NUR_MEDIUM,
    "agy/gemini-4-neon-medium": _NEON_NUR_MEDIUM,
}


def _startzeile(model):
    """Zeile aus `STARTNAMEN`, Gross-/Kleinschreibung egal; sonst None."""
    if not isinstance(model, str):
        return None
    return STARTNAMEN.get(model.casefold())


def _aufgaben_startzeile(model, aufgabe):
    """Validierte Aufgaben-Zuordnung aus dem gemeinsamen Karten-Zwischenspeicher."""
    if aufgabe is None:
        return None
    if aufgabe != "pruefung":
        raise ValueError(f"Unbekannte Aufgabe: {aufgabe!r}")
    zuordnung = _kartenbestand()[5]
    if not isinstance(model, str):
        return None
    grundzeile = _startzeile(model)
    name = model if grundzeile is None else grundzeile[0]
    return zuordnung.get((name.casefold(), aufgabe))


def startname(model, aufgabe=None):
    """Startname nach optionaler Karten-Aufgabe, sonst bisherige Grundzuordnung."""
    ausnahme = _aufgaben_startzeile(model, aufgabe)
    if ausnahme is not None:
        return ausnahme[0]
    zeile: tuple[str, str] | None = _startzeile(model)
    return model if zeile is None else zeile[0]


def startgrund(model, aufgabe=None):
    """Beleg-Text zur Umschreibung von `model`; None = keine Zeile."""
    ausnahme = _aufgaben_startzeile(model, aufgabe)
    if ausnahme is not None:
        return ausnahme[1]
    zeile: tuple[str, str] | None = _startzeile(model)
    return None if zeile is None else zeile[1]


def startspec(spec):
    """`cli:modell` (Messskripte) unter dem Startnamen; die Schreibart mit oder
    ohne Konto-Praefix bleibt. Ohne Zeile unveraendert."""
    cli: str
    trenner: str
    name: str
    cli, trenner, name = spec.partition(":")
    if not trenner or _startzeile(name) is None:
        return spec
    start: str = startname(name)
    if "/" not in name:
        start = start.partition("/")[2]
    return cli + trenner + start


#: W5/W6 (SYS-MODELLWAHL-01 E1/E2) — DATEN-Positivliste je Konto: Konto-Praefix
#: -> Menge der ALLEIN erlaubten BASISNAMEN (der Teil NACH dem Praefix, weil das
#: Praefix schon der Schluessel ist). Gegenstueck zu `GESPERRT` (Negativliste):
#:   * Konto MIT Eintrag  -> nur Modelle, deren Basisname in der Menge steht,
#:     bleiben Kandidat; alles andere faellt LAUT (P0 "keine stillen Limits").
#:   * Konto OHNE Eintrag -> unveraendert (voller Bestand, nur `GESPERRT` greift).
#: Reine Governance-Entscheidung (kein Qualitaetsurteil, kein `if model == ...`-
#: Hardcode). Die Basisnamen stammen aus Hans-Entscheid 2026-09-21 (Bauplan
#: SYS-MODELLWAHL-W5W6 Abschnitt K); die exakten live-Formen von `opencode-go/`
#: werden zu Baubeginn aus `opencode models` gegengeprueft. Eine Ziel-ID, die
#: opencode-go live NICHT fuehrt, matcht schlicht nichts (die Positivliste
#: FILTERT, sie speist nichts ein) — kein stiller Effekt, aber im Bau laut belegt.
KONTO_ALLOWLIST = {
    "opencode-go": {
        "deepseek-v4.1-flash", "glm-5.3-flash",
        "qwen3.8-flash",
    },                            # E2/W6; Muse raus: Hans 2026-10-01 (KADER); MiniMax M3 raus: Hans 2026-10-04
    # Ticket #867 (Hans 2026-11-16): Command Code fuehrt rund 70 Modelle je CLI (Stand 2026-11-16); nur diese
    # zwei sind erlaubt. Der Basisname enthaelt den Lieferanten-Unterpfad.
    "commandcode": {"deepseek/deepseek-v4.1-flash", "z-ai/glm-5.3-flash"},
}

# Sitzungstitel-Modell fuer opencode-Kind-Laeufe. Quelle: Ticket #3452;
# erlaubt laut KONTO_ALLOWLIST["commandcode"].
OPENCODE_TITEL_MODELL = "commandcode/deepseek/deepseek-v4.1-flash"

#: Hans 2026-12-01, #3360: diese sechs Direkt-Konten sind unter opencode und pi
#: bewusst ausgeschlossen: kein Kandidat, auch ausdrueckliche Namen abgelehnt.
#: Quelle: Hans' Wort plus live Praefixe deepseek/zai und Anbieter-Tabelle.
#: Rueckholweg: Konto aus dieser Menge nehmen (Kontodaten bleiben unberuehrt).
ABGESCHALTETE_KONTEN = frozenset({
    "deepseek", "zai", "zai-coding-plan", "kimi-for-coding",
    "kimi-code-plan-cn", "kimi-code-plan-global",
})
CLI_KONTO_AUSSCHLUSS = {
    "opencode": ABGESCHALTETE_KONTEN, "pi": ABGESCHALTETE_KONTEN,
}

#: Anbieter, deren Modellname einen Lieferanten-Unterpfad traegt
#: (`commandcode/deepseek/<modell>`); nur dort wird er fuer die Familien-Regel
#: abgeschnitten, fremde Anbieter mit Unterpfad bleiben draussen.
UNTERPFAD_ANBIETER = frozenset({"commandcode"})

#: W8 (SYS-MODELLWAHL-01 E1/E2, Hans-Entscheid 2026-09-22) — abschliessende
#: Positivliste je HERSTELLER-FAMILIE, quer zu den konto-scopierten Regeln oben.
#: Werte sind normalisierte Basisnamen; Varianten-Suffixe werden ausschliesslich
#: durch `_basisname_fuer_familie` entfernt. Familie ohne Eintrag faellt LAUT
#: heraus. Konsequenz: dieselbe Kuratierung gilt fuer Normal-Topf UND Zen-Reserve.
#: `claude --help` beschreibt Aliasse als Verweis auf das neueste Modell der Reihe.
#: Messung 2026-12-25, Claude Code 2.1.356 (#5536): sonnet/opus -> 5.6,
#: haiku -> 5.5; zwei gleiche Ergebnisse (Helfer-Laufprotokoll und CLI-modelUsage).
#: Die Ziele stehen in Tabelle B der Modellkarte, `fable` bleibt ungemessen.
#: Die Kurznamen bleiben aus der Wahl, weil ihr Ziel bei einer neuen Version
#: wandern kann; gewaehlt werden die vollen Kennungen.
# W-MW-3 (#5536): Ableitung nach _basisname_fuer_familie().
# Datierte Hans-Entscheide der frueheren Liste stehen in der Karte.

#: Nur diese belegten Laufvarianten werden auf ihr Basismodell gezogen. Unbekannte
#: Suffixe bleiben stehen und fallen dadurch sicher aus der Positivliste, statt
#: versehentlich ein anderes Modell freizuschalten. Laengstes zuerst ist der
#: deterministische Vertrag, auch wenn kuenftig ueberlappende Suffixe hinzukommen.
FAMILIEN_VARIANTEN_SUFFIXE = (
    "-highspeed", "-medium", "-xhigh", "-high", "-fast", "-low",
)

#: W6/E3 — Zen-Notfall-Reserve: voll-qualifizierte `opencode/` (OpenCode Zen)
#: IDs, die BEWUSST NICHT im Normal-Topf stehen (der Zen-Ausschluss in
#: `alle_kandidaten` haelt jeden `opencode/`-Durchreicher heraus). Sie werden NUR
#: im Notfall zugezogen (gegencheck.waehle_pairing / eskalation.kandidaten), wenn
#: der Normal-Topf erschoepft ist — NIE bei totem Registry-Read (dann fail-closed).
#: Dieselben drei Modelle wie die opencode-go-Positivliste, nur die Rolle
#: unterscheidet sich (go = normaler Kandidat, Zen = Reserve). Live verifiziert
#: unter `opencode/` (Messung 2026-09-21, Bauplan Abschnitt K); Muse raus:
#: Hans 2026-10-01 (KADER); MiniMax M3 raus: Hans 2026-10-04.
ZEN_RESERVE = {
    "opencode/deepseek-v4.1-flash", "opencode/glm-5.3-flash",
    "opencode/qwen3.8-flash",
}

#: Das CLI der Zen-Notfall-Reserve. Die `opencode/`-Durchreicher-IDs kommen ueber
#: die opencode-CLI; ist die bewusst gesperrt (#575), gibt es keine Reserve.
RESERVE_CLI = "opencode"

#: Die Claude-CLI nimmt NEBEN den vollen Namen auch Aliase entgegen. Quelle:
#: `claude --help` woertlich — "Provide an alias for the latest model (e.g.
#: 'fable', 'opus', or 'sonnet') or a model's full name (e.g. 'claude-fable-5')"
#: (gemessen 2026-08-06).
#:
#: Die Eingangspruefung erkennt damit Claude-Kurznamen als Anthropic-Namen.
#: Das erlaubt nicht automatisch ihre Wahl: trotz Messung 2026-12-25
#: (Claude Code 2.1.356: sonnet/opus -> 5.6, haiku -> 5.5, #5536) bleiben die
#: Kurznamen aus FAMILIEN_ALLOWLIST, weil ihr Ziel mit neuen Versionen wandert.
CLAUDE_ALIASE = ("fable", "opus", "sonnet", "haiku")

#: Namens-Anfaenge — NUR fuer Namen GANZ OHNE Anbieter-Praefix.
#:
#: Solche Namen gibt es genau an einer Stelle: die Claude-CLI verlangt einen
#: Alias oder einen vollen Anthropic-Namen (`claude --help`: "an alias for the
#: latest model (e.g. 'fable', 'opus', or 'sonnet') or a model's full name").
#: Alles andere kommt praefixiert aus einer Zugangsliste.
#:
#: AUDIT-RUNDE 3 (2026-08-06, A-Blocker, angenommen): Vorher standen hier auch
#: `gpt`/`glm`/`kimi`/`gemini`/`deepseek` — uebernommen aus der alten
#: Gegencheck-Praefixliste, wo sie noetig waren, weil dort das Praefix ABGESCHNITTEN
#: wurde. Dieses Modul schneidet nichts ab; die Eintraege konnten deshalb nur
#: noch einen praefixlosen Namen wie `gpt-unbelegt` allein ueber seinen Namen zu
#: "OpenAI" machen. Genau die Ableitung, die dieses Modul nicht macht.
#: Die Anbieter-Konten bleiben davon unberuehrt — `openai/gpt-...` wird ueber
#: das Praefix beantwortet, nicht ueber den Namen.
#: AUDIT-BESTAETIGUNGSRUNDE (2026-08-07, A-Blocker, angenommen): Vorher war das
#: ein ANFANGS-Vergleich — damit galt `sonnet-junk` und `opus-junk` als
#: Anthropic, weil der Name nur so ANFING. Jetzt zaehlen exakte Aliase; volle
#: Namen werden getrennt und mit vollstaendigem Praefix `claude-` erkannt.
NAMENS_EXAKT = {alias: "anthropic" for alias in CLAUDE_ALIASE}

#: Volle Anthropic-Namen ohne Anbieter-Praefix (`claude-opus-5`). Das Praefix
#: `claude-` ist herstellergebunden und damit selbst der Beleg — anders als
#: `sonnet`, das als blosser Wortanfang alles Moegliche einleiten kann.
VOLLER_NAME_PRAEFIX = (("claude-", "anthropic"),)


#: Sentinel fuer eine kaputte Modell-ID. Unterscheidet "gar kein Praefix"
#: (zulaessig, Claude-CLI) von "Praefix-Trenner da, aber leer" (kaputt).
KAPUTT = "<kaputte-modell-id>"


def _teile(model_id):
    """'openai/gpt-5.6-sol' -> ('openai', 'gpt-5.6-sol'); 'sonnet' -> ('', 'sonnet').

    AUDIT-BESTAETIGUNGSRUNDE (2026-08-07, A-Blocker, angenommen): `/sonnet`
    ergab vorher einen LEEREN Anbieter und sah damit aus wie ein praefixloser
    Claude-Alias — die Praefix-Sperre lief ins Leere. Ein vorhandener, aber
    leerer Anbieter ist jetzt ein eigener Zustand (`KAPUTT`) und nie eine
    Auskunft.
    """
    roh = str(model_id or "").strip().lower()
    if "/" in roh:
        anbieter, rest = roh.split("/", 1)
        anbieter, rest = anbieter.strip(), rest.strip()
        if not anbieter or not rest:
            return KAPUTT, rest
        return anbieter, rest
    return "", roh


def _basisname_fuer_familie(model_id):
    """Basisname fuer `FAMILIEN_ALLOWLIST`, mit abschliessender Suffix-Liste.

    `-flash`, `-lite`, `-contributor-free`, `-thinking` und Datums-Suffixe sind
    Modellsubstanz und werden bewusst NICHT entfernt. Unbekannte Varianten
    bleiben unveraendert und werden von der abschliessenden Positivliste sicher
    abgelehnt (P0: kein stilles Aufweiten).
    """
    _anbieter, basisname = _teile(model_id)
    # Lieferanten-Unterpfad (`commandcode/deepseek/<modell>`) zaehlt nicht zum
    # Modellnamen; die Hersteller-Zuordnung traegt HERSTELLER_BELEGT.
    if _anbieter in UNTERPFAD_ANBIETER:
        basisname = basisname.rsplit("/", 1)[-1]
    for suffix in FAMILIEN_VARIANTEN_SUFFIXE:
        if basisname.endswith(suffix) and len(basisname) > len(suffix):
            return basisname[:-len(suffix)]
    return basisname


def _kartenlisten():
    """Erlaubte Basisnamen und Claude-Zugaenge beim ersten Bedarf ableiten.

    Jede Freigabe aus A zaehlt; B liefert die normalisierten Abrufnamen. Kein
    Katalog, kein Registry-Rueckimport und kein stiller Ersatz bei Lesefehlern.
    """
    zeilen = _kartentabellen.lese_zeilen()
    tabelle_a, tabelle_b = _kartentabellen.pruefe_tabellen(zeilen)
    basis = {s["basismodell"]: s for s in tabelle_a}
    familien = {}
    herkunft = {}
    claude = set(CLAUDE_ALIASE)
    for satz in tabelle_b:
        urteil = basis[satz["basismodell"]]
        name = satz["model"]
        herkunft.setdefault(name.lower(), set()).add(urteil["hersteller"])
        if satz["cli"] == "claude" and name not in CLAUDE_ALIASE:
            claude.add(name)
        if name in CLAUDE_ALIASE:
            continue  # wandernde Ziele sind keine erlaubten Basisnamen
        if _kartentabellen.freigaben(urteil["freigabe"]):
            familien.setdefault(urteil["hersteller"], set()).add(
                _basisname_fuer_familie(name))
    if not familien:
        raise _kartentabellen.ModellkarteError(
            f"{_kartentabellen._REFERENZ_PFAD}: Abgeleitete Familienliste ist leer; Karte reparieren")
    gemessen = _kartentabellen.gemessene_claude_namen(zeilen, tabelle_b)
    freigegeben = frozenset(s["model"] for s in tabelle_b
                           if s["cli"] == "claude" and s["model"] not in CLAUDE_ALIASE
                           and _kartentabellen.freigaben(basis[s["basismodell"]]["freigabe"]))
    aufgaben = _kartentabellen.aufgaben_startnamen(zeilen, tabelle_a, tabelle_b)
    return familien, tuple(sorted(claude)), gemessen, freigegeben, herkunft, aufgaben


# Kein Karten-I/O beim Import. Lesbare Karte einmal je Prozess (bis cache_leeren),
# Fehler werden nicht gemerkt: der naechste Zugriff liest neu, niemals als {}.
# Notschalter FAMILIEN_ALLOWLIST = {} nur ausdruecklich per Zuweisung setzen:
# schaltet nur den Familien-Filter ab, ersetzt keine lesbare Karte. Die Wahl
# braucht weiterhin deren Freigaben; eine kaputte Karte ist zu reparieren.
_KARTENLISTEN = None


def _kartenbestand():
    global _KARTENLISTEN
    if _KARTENLISTEN is None:
        _KARTENLISTEN = _kartenlisten()
    return _KARTENLISTEN


def __getattr__(name):
    if name == "FAMILIEN_ALLOWLIST":
        return _kartenbestand()[0]
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def _familien_allowlist():
    # Modul-interne globale Zugriffe rufen PEP 562 nicht auf. Eine explizite
    # Setzung (auch {}) hat Vorrang, damit monkeypatch/Notschalter wirken.
    if "FAMILIEN_ALLOWLIST" in globals():
        return globals()["FAMILIEN_ALLOWLIST"]
    return __getattr__("FAMILIEN_ALLOWLIST")


def _familie_erlaubt(model_id, familie):
    """Eine gemeinsame Familien-Regel fuer Normal-Topf und Zen-Reserve."""
    if not _familien_allowlist():
        return True  # Reissleine: nur der Familien-Filter ist ausgeschaltet.
    erlaubt = _familien_allowlist().get(familie)
    return erlaubt is not None and _basisname_fuer_familie(model_id) in erlaubt


def _melde_familien_reissleine(melder, ort):
    """Die leere Familien-Tabelle ist ein lauter, bewusst breiter Notbetrieb."""
    if _familien_allowlist():
        return
    melder("[model_registry] HINWEIS: FAMILIEN_ALLOWLIST ist leer (%s) — "
           "Familien-Filter AUS, Kandidatenmenge breiter als kuratiert, "
           "zai-Konto-Beschraenkung entfaellt." % ort)


def _melde_familien_verworfen(verworfen, melder, ort):
    """Familien-Ausschluesse an beiden Einhaeng-Stellen gleich und laut melden."""
    if not verworfen:
        return
    details = []
    for familie in sorted(verworfen, key=lambda wert: str(wert or "")):
        label = familie or "<hersteller-unbelegt>"
        details.append("%s: %s" % (label, ", ".join(sorted(verworfen[familie]))))
    melder("[model_registry] HINWEIS: %d Modell(e) per FAMILIEN_ALLOWLIST "
           "(abschliessende Positivliste je Hersteller-Familie, %s) nicht "
           "Kandidat — Familie ohne Eintrag oder Basisname nicht gewollt: %s"
           % (sum(len(v) for v in verworfen.values()), ort, "; ".join(details)))


def _katalog_family_feld(daten, anbieter, name):
    """Roh-`family`-String eines Modells aus dem Katalog-dict, oder '' (fehlt/leer).

    Reine dict-Navigation (kein Datei-Read) — der Aufrufer liest den Katalog EINMAL
    und reicht `daten` durch. Gemeinsame Naht von `_katalog_family_hersteller`
    (uebersetzt) und `familien_drift` (misst die UNuebersetzten Strings, E4).
    """
    abschnitt = daten.get(anbieter) if isinstance(daten, dict) else None
    eintraege = abschnitt.get("models") if isinstance(abschnitt, dict) else None
    modell = eintraege.get(name) if isinstance(eintraege, dict) else None
    if not isinstance(modell, dict):
        return ""
    return str(modell.get("family") or "").strip()


def _katalog_family_hersteller(
        anbieter, name, katalog_pfad=None,
        katalog_daten=_KATALOG_NICHT_GELADEN):
    """(familie, quelle) aus dem Katalog-`family`, oder (None, None).

    Der Katalog ist eine Anbieter-Angabe, keine unabhaengige Messung. Fuer die
    Fremdheits-Pruefung reicht das: ein Durchreicher hat kein Interesse zu
    verschleiern, dass zwei Modelle aus demselben Haus stammen. Fuer Aussagen
    ueber Faehigkeiten taugt das Feld NICHT.
    """
    daten = (katalog(pfad=katalog_pfad, melder=lambda _text: None)
             if katalog_daten is _KATALOG_NICHT_GELADEN else katalog_daten)
    family = _katalog_family_feld(daten, anbieter, name)
    if not family:
        return None, None
    family_norm = family.lower()
    for praefix, hersteller_familie in KATALOG_FAMILY_HERSTELLER:
        if family_norm.startswith(praefix):
            return hersteller_familie, (
                "Katalog-Feld family=%r (%s), abgebildet auf %s"
                % (family, KATALOG_PFAD, hersteller_familie)
            )
    return None, None


def hersteller(
        model_id, katalog_pfad=None, katalog_daten=_KATALOG_NICHT_GELADEN):
    """(familie, quelle) — oder (None, grund), wenn der Hersteller nicht belegt ist.

    NIE raten. Der Reihe nach:
      1. **Anbieter-Konto = Hersteller** (`openai/` · `zai-coding-plan/` ·
          `kimi-for-coding/` · `kimi-code-plan-cn/` · `kimi-code-plan-global/`
          · `anthropic` · `deepseek`, W1 SYS-MODELLWAHL-01)
         -> Familie.
      2. **Unbekanntes Praefix** (weder Konto noch Durchreicher) -> `None`.
         Die Herkunft haengt am Anbieter UND am Modell.
      3. **Recherchierter Eintrag mit Quelle** (`HERSTELLER_BELEGT`) -> Familie;
         der Eintrag ist an Durchreicher UND Modell-ID gebunden.
      4. **Bewusst nicht offengelegt** (`HERSTELLER_NICHT_OFFENGELEGT`) -> `None`
         mit dem Grund, ebenfalls nur hinter dem belegten Durchreicher.
      5. **Modellkarte**: exakter Abrufname in Tabelle B, Hersteller aus A.
         Unlesbare Karte -> `None` mit Grund, kein Raten.
      6. **Katalog-`family`** -> Familie, wenn das Feld ueber die belegte
         Abbildungstabelle auf ein Hersteller-Haus zeigt.
      7. **Durchreicher-Praefix ohne belegten Eintrag** -> `None`; der
         Modellname ist dort kein Beleg.
      8. **Kein Praefix** -> Namens-Anfang (nur die Anthropic-Aliase der
         Claude-CLI).
      9. Nichts davon -> `(None, Grund)`. Der Aufrufer meldet laut
         (`recherche_meldung`), statt still auszusortieren.

    (Schritte 2, 4 und 6 sind in den Audit-Runden 1-3 dazugekommen; der
    Docstring fuehrt sie seit Runde 3 vollstaendig — glm-5.2 C-Befund.)
    """
    anbieter, name = _teile(model_id)
    if anbieter in ANBIETER_IST_HERSTELLER:
        return ANBIETER_IST_HERSTELLER[anbieter], "Anbieter-Konto %r ist der Hersteller" % anbieter
    # UNBEKANNTES PRAEFIX = KEINE AUSKUNFT (Audit-Runde 2, A-Blocker, angenommen).
    #
    # Die recherchierte Tabelle und die Namens-Anfaenge greifen auf den BASENAME
    # zu. Ohne diese Sperre erbte jedes fremde Praefix die Auskunft des
    # Basenamens: `evil/laguna-s-2.1-free` waere Poolside geworden,
    # `evil/gpt-unbelegt` OpenAI. Recherchiert wurde aber ein Modell BEI EINEM
    # BESTIMMTEN ANBIETER — die Herkunft haengt an beidem.
    #
    # Heute kann das keinen echten Aufruf treffen (Namen stammen aus der
    # Zugangsliste, und Overrides laufen vorher durch `pruefe_modellname`).
    # Es steht hier als zweite Schranke: die Fremdheits-Sperre soll auch dann
    # halten, wenn ein kuenftiger Aufrufweg an der Eingangspruefung vorbeigeht.
    if anbieter == KAPUTT:
        return None, ("Kaputte Modell-ID %r — ein Schraegstrich mit leerem "
                      "Anbieter oder leerem Modellnamen ist keine Auskunft." % (model_id,))
    if anbieter and anbieter not in DURCHREICHER:
        return None, (
            "Unbekanntes Anbieter-Praefix %r — weder ein bekanntes Konto noch "
            "ein bekannter Durchreicher. Die Herkunft haengt am Anbieter UND am "
            "Modell; der Modellname allein ist kein Beleg." % anbieter
        )
    # Die recherchierten Eintraege gelten NUR hinter ihrem konkreten Durchreicher.
    # W-AGY-2-Nachbesserung (2026-08-15): `agy/laguna-s-2.1-free` darf den
    # OpenCode-Beleg nicht erben; spiegelbildlich darf `opencode/gemini-...`
    # keinen AGY-Beleg erben. Recherchiert wurde ein Modell bei einem Anbieter;
    # die Herkunft haengt an beidem.
    if anbieter in DURCHREICHER:
        voll = "%s/%s" % (anbieter, name)
        if voll in HERSTELLER_BELEGT:
            fam, quelle = HERSTELLER_BELEGT[voll]
            return fam, quelle
        if voll in HERSTELLER_NICHT_OFFENGELEGT:
            return None, HERSTELLER_NICHT_OFFENGELEGT[voll]
        try:
            herkunft = _kartenbestand()[4]
        except (OSError, ValueError, _kartentabellen.ModellkarteError) as exc:
            return None, "Modellkarte unlesbar: %s" % exc
        if voll in herkunft:
            werte = herkunft[voll]
            if len(werte) != 1:
                return None, "Modellkarte: widerspruechliche Hersteller fuer %r: %s" % (
                    voll, ", ".join(sorted(werte)))
            familie = next(iter(werte))
            if not _kartentabellen.hersteller_belegt(familie):
                return None, "Modellkarte: Hersteller %r fuer %r nicht belegt" % (familie, voll)
            return familie, (
                "Modellkarte %s: exakter Abrufname %r in Tabelle B, Hersteller aus Tabelle A"
                % (_kartentabellen._REFERENZ_PFAD, voll))
        fam, quelle = _katalog_family_hersteller(
            anbieter, name, katalog_pfad, katalog_daten=katalog_daten)
        if fam:
            return fam, quelle
    # HINTER EINEM DURCHREICHER ZAEHLT NUR DIE RECHERCHE — kein Namens-Raten.
    #
    # Audit-Befund 2026-08-06 (`gpt-5.6-sol`, A-Blocker, angenommen): Stand der
    # Namens-Anfang VOR dieser Pruefung, galt `opencode/gpt-irgendwas` als
    # OpenAI und `opencode/claude-irgendwas` als Anthropic — allein wegen des
    # Namens. Das ist genau die Ableitung, die dieses Modul im Kopf als
    # unzulaessig bezeichnet, und sie kann eine FALSCHE Verschiedenheit
    # vortaeuschen: zwei Modelle aus demselben Haus, die sich hinter zwei
    # Namen als zwei Richtungen ausgeben. Der Durchreicher darf Namen frei
    # vergeben; deshalb ist hier nur die belegte Tabelle zulaessig.
    #
    # (Das Verhalten war schon vor dieser Welle so — `gegencheck.familie()`
    # schnitt das Praefix ab und riet am Namen. Es wird hier zugezogen, nicht
    # neu eingefuehrt.)
    if anbieter in DURCHREICHER:
        return None, (
            "Durchreicher-Praefix %r sagt nichts ueber den Hersteller, und der "
            "Modellname ist kein Beleg — Recherche noetig (Quellen der Reihe "
            "nach: Zugangsliste/Beschreibung, Anbieter-Doku, Hersteller-Seite)"
            % anbieter
        )
    if name in NAMENS_EXAKT:
        return NAMENS_EXAKT[name], "exakter CLI-Alias %r (claude --help)" % name
    for praefix, fam in VOLLER_NAME_PRAEFIX:
        if name.startswith(praefix) and len(name) > len(praefix):
            return fam, "herstellergebundenes Namens-Praefix %r" % praefix
    return None, ("kein Anbieter-Konto, kein recherchierter Eintrag, kein exakter "
                  "CLI-Alias und kein herstellergebundenes Namens-Praefix")


def konto(model_id, cli=None):
    """Modell -> Konto/Route (die Sperr-Einheit), oder "" wenn nicht ableitbar.

    SYS-KONTINGENT-ROUTE-01: Die Kontingent-Sperre schluesselt auf das **Konto**
    (ein Login = eine Wallet = ein Wochenlimit), NICHT auf die Hersteller-Familie.
    Ein leerer Geldbeutel darf keinen vollen derselben Marke mitreissen.

    Der `providerID` IST der Praefix des qualifizierten Modellnamens (gemessen
    2026-08-23: Praefix == `opencode models --verbose`-providerID, 51 Modelle,
    0 Abweichungen) — also `_teile(model_id)[0]`. Das deckt jede opencode-Route
    (`openai`, `opencode-go`, `zai-coding-plan`, ...) UND `agy` ab: agy-Modelle
    tragen im Register das `agy/`-Praefix (`agy_modelle`, :543), also EIN Login.

    SONDERFALL prefixlose Namen (Design-Frage 1): die claude-CLI bekommt das
    Modell praefixlos (`--model sonnet` / `claude-opus-5`, cli_adapter.py:992);
    `_teile` liefert dort einen LEEREN Anbieter, und `merke_sperre("")` verpufft
    am Leerstring-Waechter (pruefer_rotation.py:389-391). Ohne saubere Definition
    REGRESSIERT das Konto-Modell das heute ueber Familie `anthropic` sperrbare
    Router-Konto. Diese Namen laufen ueber GENAU EIN Login je CLI (die claude-CLI
    ueber das Router-eigene Anthropic-Abo). Sie tragen daher ein pro-CLI-Label
    `<cli>:<hersteller|cli>` — ein stabiles, nicht-leeres Konto je Login.

    `cli=None` und kein Praefix -> "" (der Aufrufer entscheidet, wie `_teile`).
    """
    anbieter, _name = _teile(model_id)
    if anbieter and anbieter != KAPUTT:
        return anbieter
    # Kein verwertbares Praefix (praefixloser claude-Name oder kaputte ID).
    cli = str(cli or "").strip()
    if cli:
        fam, _quelle = hersteller(model_id)
        return "%s:%s" % (cli, fam or cli)
    return ""


def recherche_meldung(model_id):
    """Laute Meldung statt stillem Rausfall (Leitsatz Punkt 1).

    Bewusst KEIN Abbruch und KEIN Logger — der Aufrufer entscheidet, wohin er sie
    schreibt. Sie nennt das Modell, den Grund und wo nachzusehen ist.
    """
    _fam, grund = hersteller(model_id)
    return (
        "RECHERCHE NOETIG: Hersteller von %r ist nicht belegt (%s). "
        "Solange er fehlt, kann das Modell die Zwei-Richtungen-Zusicherung nicht "
        "bedienen. Eintragen in model_registry.HERSTELLER_BELEGT — mit Quelle."
        % (model_id, grund)
    )


# --------------------------------------------------------------------------- #
# S3.1 — die Zugangsliste von OpenCode
# --------------------------------------------------------------------------- #
def _cli_adapter():
    """CLI-Registry aus der Adapter-Schicht holen, statt hier Namen zu duplizieren."""
    hier = os.path.dirname(os.path.abspath(__file__))
    if hier not in sys.path:
        sys.path.insert(0, hier)
    import cli_adapter                                        # noqa: PLC0415
    return cli_adapter


def _cli_namen():
    """Zulaessige CLIs aus der einen Registry-Quelle."""
    return tuple(sorted(_cli_adapter().CLIS))


def _runner_fuer(runner, cli):
    """Tests koennen je CLI eine eigene Attrappe liefern; Alt-Runner bleiben nullarg."""
    if isinstance(runner, dict):
        return runner.get(cli)
    return runner


def _opencode_bin():
    """Den OpenCode-Aufruf DORT holen, wo er schon aufgeloest wird.

    Ein-Werkzeug-Prinzip: `cli_adapter._resolve_bin` kennt die Windows-Varianten
    (`.cmd`/`.exe`/`.bat`) und ist der gemessene Weg des Bau-Systems. Ein
    zweiter, eigener Aufloeser hier waere genau die Doppel-Pflege, die dieser
    Bauschritt abschafft. (Ohne ihn schlaegt der nackte Name `opencode` unter
    Windows mit `WinError 2` fehl — gemessen 2026-08-06 beim Bau.)
    """
    return _cli_adapter()._resolve_bin("opencode")


def _lauf_opencode_models(runner=None):
    """Roh-Aufruf. `runner` ist der Test-Einstieg (kein Netz, kein Prozess)."""
    if runner is not None:
        return runner()
    exe = _opencode_bin()
    if not exe:
        raise RuntimeError("opencode-Aufruf nicht auf dem PATH gefunden")
    proc = subprocess.run(
        [exe, "models"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=REGISTRY_TIMEOUT_S, env=_kind_env(),
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "opencode models -> Rueckgabewert %d; stderr: %s"
            % (proc.returncode, (proc.stderr or b"").decode("utf-8", "replace")[-400:])
        )
    return (proc.stdout or b"").decode("utf-8", "replace")


#: W8-E2: Haltedauer des Datei-Zwischenspeichers der Modell-Liste ueber Prozessgrenzen.
#: WERT 3600 s (1 Stunde) · QUELLE: Plan SYS-PCLAST-01 W8 „Werte und Grenzen“ — ⚠ BAUCH, kein
#: Messwert zur Aenderungsrate der Zugangsliste · KONSEQUENZ: ein neu freigeschaltetes oder
#: entzogenes Modell wird bis zu einer Stunde nicht gesehen; ein Lauf auf ein entzogenes
#: Modell scheitert laut. Umgehung: `cache_leeren()` oder `KS_MODELLE_OHNE_ABLAGE=1`.
MODELLE_HALTEDAUER_S = 3600
MODELLE_ABLAGE_DATEI = "opencode_modelle.json"
MODELLE_ABLAGE_AUS_ENV = "KS_MODELLE_OHNE_ABLAGE"
_MODELLE_SCHLUESSEL = "opencode"


def _ablage_modul():
    hier = os.path.dirname(os.path.abspath(__file__))
    if hier not in sys.path:
        sys.path.insert(0, hier)
    import ablage_zustand                                      # noqa: PLC0415
    return ablage_zustand


def _modelle_aus_ablage(jetzt=None):
    """Gueltige, nicht leere, frische Liste aus der Datei, sonst None."""
    import time
    e = _ablage_modul().lies(MODELLE_ABLAGE_DATEI).get(_MODELLE_SCHLUESSEL)
    if not isinstance(e, dict):
        return None
    liste, t = e.get("liste"), e.get("t")
    if (not isinstance(liste, list) or not liste
            or not all(isinstance(z, str) and z.strip() for z in liste)):
        return None
    if isinstance(t, bool) or not isinstance(t, (int, float)):
        return None
    alter = (time.time() if jetzt is None else jetzt) - t
    if alter < 0 or alter >= MODELLE_HALTEDAUER_S:
        return None
    return list(liste)


def _modelle_in_ablage(liste, melder):
    import time
    global _ABLAGE_UEBERSPRUNGEN
    if not liste:
        return
    if _ablage_modul().aendere(
            MODELLE_ABLAGE_DATEI,
            lambda alt: {**alt, _MODELLE_SCHLUESSEL: {"liste": list(liste), "t": time.time()}},
            melder=melder):
        _ABLAGE_UEBERSPRUNGEN = False      # frische Liste gespeichert -> Ablage wieder gueltig


def opencode_modelle(runner=None, cache=True, melder=None):
    """(liste, quelle) — quelle ist 'registry' oder None bei Ausfall.

    W8-E2: Mit `cache=True` (und ohne `KS_MODELLE_OHNE_ABLAGE`) liest sie zuerst eine gueltige,
    nicht leere Liste aus der Datei-Ablage (frischer als `MODELLE_HALTEDAUER_S`); nur eine
    gueltige, nicht leere Liste wird gespeichert (Ausfall: nichts speichern).

    S3.4 — VERHALTEN BEI REGISTRY-AUSFALL: Antwortet `opencode models` nicht oder
    unlesbar, gibt diese Funktion (None, None) zurueck UND meldet laut. Der
    Aufrufer faellt dann auf seine fest verdrahteten Tabellen zurueck. Kein
    stiller Abbruch, keine stille Weiterfahrt — ohne diesen Weg waere S3.1 ein
    neuer Ausfallpunkt fuer JEDE Pflichtpruefung.
    """
    datei_an = cache and not os.environ.get(MODELLE_ABLAGE_AUS_ENV)
    if datei_an and "opencode" in _CACHE:
        return _CACHE["opencode"]          # Umgehungs-Schalter wird VOR dem Prozessspeicher geprueft
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    if datei_an and not _ABLAGE_UEBERSPRUNGEN:
        gespeichert = _modelle_aus_ablage()
        if gespeichert is not None:
            ergebnis = (gespeichert, "registry")
            _CACHE["opencode"] = ergebnis
            return ergebnis
    try:
        roh = _lauf_opencode_models(runner)
    except Exception as exc:                                  # noqa: BLE001
        melder(
            "REGISTRY-AUSFALL: die Zugangsliste ist nicht lesbar (%s). "
            "Rueckfall auf die fest verdrahteten Tabellen — die koennen veraltet "
            "sein (gemessen 2026-08-06: 9 von 22 kuratierten Namen zeigten ins Leere)."
            % exc
        )
        ergebnis = (None, None)
    else:
        liste = [z.strip() for z in roh.splitlines() if z.strip()]
        ergebnis = (liste, "registry") if liste else (None, None)
        if not liste:
            melder("REGISTRY-AUSFALL: `opencode models` lieferte eine LEERE Liste.")
        elif datei_an:
            _modelle_in_ablage(liste, melder)
    if cache:
        _CACHE["opencode"] = ergebnis
    return ergebnis


# --------------------------------------------------------------------------- #
# W-AGY-2 — die Zugangsliste von Antigravity
# --------------------------------------------------------------------------- #
def _agy_bin():
    """Den `agy`-Aufruf ueber denselben Resolver holen wie der Adapter."""
    return _cli_adapter()._resolve_bin("agy")


def _lauf_agy_models(runner=None):
    """Roh-Aufruf. `runner` ist der Test-Einstieg (kein Netz, kein Prozess)."""
    if runner is not None:
        return runner()
    exe = _agy_bin()
    if not exe:
        raise RuntimeError("agy-Aufruf nicht auf dem PATH gefunden")
    proc = subprocess.run(
        [exe, "models"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=REGISTRY_TIMEOUT_S, env=_kind_env(),
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "agy models -> Rueckgabewert %d; stderr: %s"
            % (proc.returncode, (proc.stderr or b"").decode("utf-8", "replace")[-400:])
        )
    return (proc.stdout or b"").decode("utf-8", "replace")


def agy_modelle(runner=None, cache=True, melder=None):
    """(liste, quelle) — `agy models` gelesen und fuer das Register qualifiziert.

    `agy models` liefert rohe IDs. Im Register brauchen sie `agy/`, weil `agy`
    ein Durchreicher ist und praefixlose IDs keine Herkunft belegen.
    """
    if cache and "agy" in _CACHE:
        return _CACHE["agy"]
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    try:
        roh = _lauf_agy_models(runner)
    except Exception as exc:                                  # noqa: BLE001
        melder(
            "REGISTRY-AUSFALL: die agy-Zugangsliste ist nicht lesbar (%s). "
            "Rueckfall auf die fest verdrahteten Tabellen — die koennen veraltet sein."
            % exc
        )
        ergebnis = (None, None)
    else:
        liste = []
        for zeile in roh.splitlines():
            if "\t" not in zeile:
                continue
            model_id = zeile.split("\t", 1)[0].strip()
            if _sieht_wie_model_id_aus(model_id):
                liste.append("agy/%s" % model_id)
        ergebnis = (liste, "registry") if liste else (None, None)
        if not liste:
            melder("REGISTRY-AUSFALL: `agy models` lieferte keine Modell-Zeilen.")
    if cache:
        _CACHE["agy"] = ergebnis
    return ergebnis


# W-PI-FREI-1 F1 (Hans 2026-10-22 "Pi komplett freizuschalten, gleichwertig zu
# den anderen CLIs"): die Pilot-Liste ist leer; der Mechanismus bleibt — jedes
# kuenftige Pilot-CLI wird hier eingetragen und an derselben Stelle laut
# gesperrt. Keine Qualitaets-Rangliste, nur Sperrliste.
PILOT_CLIS = ()


def _lauf_pi_models(runner=None):
    """E0 M2: Pi's own local table, never a sister CLI's model inventory."""
    if runner is not None:
        return runner()
    adapter = _cli_adapter()
    exe = adapter._resolve_bin("pi")
    if not exe:
        raise RuntimeError("pi-Aufruf nicht auf dem PATH gefunden")
    proc = subprocess.run(adapter._pi_start(exe) + ["--list-models"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=REGISTRY_TIMEOUT_S,
        env=_kind_env())
    if proc.returncode != 0:
        raise RuntimeError("pi --list-models -> Rueckgabewert %d" % proc.returncode)
    return proc.stdout.decode("utf-8", "replace")


def pi_modelle(runner=None, cache=True, melder=None):
    """(list, registry) or loud (None, None). E0 M2's six-column table.

    No new limit: existing REGISTRY_TIMEOUT_S bounds only the inventory read.
    All rows retained, even without a classification in model card table A.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    if cache and "pi" in _CACHE:
        ergebnis = _CACHE["pi"]
        if ergebnis[0] is None:
            melder("REGISTRY-AUSFALL: pi-Zugangsliste (gecachter Ausfall) nicht lesbar.")
        return ergebnis
    try:
        zeilen = [z.split() for z in _lauf_pi_models(runner).splitlines() if z.strip()]
        if not zeilen or zeilen[0] != ["provider", "model", "context", "max-out", "thinking", "images"]:
            raise ValueError("Pi-Spaltenkopf fehlt oder ist unbekannt (E0 M2)")
        liste = []
        for felder in zeilen[1:]:
            if len(felder) != 6 or felder[4] not in ("yes", "no") or felder[5] not in ("yes", "no"):
                raise ValueError("Pi-Modellzeile entspricht nicht dem E0-M2-Vertrag")
            liste.append(felder[0] + "/" + felder[1])
        if not liste:
            raise ValueError("pi --list-models lieferte keine Modell-Zeilen")
        ergebnis = (liste, "registry")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        melder("REGISTRY-AUSFALL: pi-Zugangsliste nicht lesbar (%s); kein stiller Ersatz durch eine andere CLI." % exc)
        ergebnis = (None, None)
    if cache:
        _CACHE["pi"] = ergebnis
    return ergebnis


def _sieht_wie_model_id_aus(text):
    """AGY-Tabellenzeile: erstes Feld muss wie eine Modell-ID aussehen."""
    if not text:
        return False
    # Wert: erlaubte Zeichen sind `a-z0-9-._`, zusaetzlich muss mindestens
    # ein Modell-ID-Trenner `-` oder `.` vorkommen. Quelle: B7/M9, alle 14
    # am 2026-08-15 gemessenen AGY-IDs waren klein und enthielten `-` oder
    # `.`. Konsequenz: eine kuenftige ID mit Grossbuchstaben oder nur
    # Unterstrich als Trenner faellt hinter den Filter und erzeugt eine laut
    # falsche Ablehnung, kein falsches GO.
    erlaubt = set("abcdefghijklmnopqrstuvwxyz0123456789-._")
    return (
        all(ch in erlaubt for ch in text)
        and any(ch.isalnum() for ch in text)
        and any(ch in "-." for ch in text)
    )


# --------------------------------------------------------------------------- #
# S3.6 — die Claude-Seite
# --------------------------------------------------------------------------- #
#
# Die Claude-CLI kennt KEINEN Befehl, der Modelle auflistet (gemessen 2026-08-06:
# kein `claude models`, kein lokaler Katalog unter ~/.claude/, und ein unbekannter
# Name wird abgelehnt OHNE die gueltigen zu nennen). Die Namen kommen deshalb aus
# dem herstellerneutralen Katalog, der ohnehin lokal liegt.
#
# Was der Katalog NICHT ist: eine Zusicherung, dass ein Modell im Konto antwortet.
# Genau das wird bewusst NICHT vorab gemessen — die Datengrundlage entsteht im
# Betrieb (Leitsatz Punkt 3, Hans-Entscheid 2026-08-06).
KATALOG_PFAD = os.path.join("~", ".cache", "opencode", "models.json")




def _clean_env_modul():
    """`clean_child_env` liegt neben uns in scripts/ (wie `_cli_adapter`)."""
    hier = os.path.dirname(os.path.abspath(__file__))
    if hier not in sys.path:
        sys.path.insert(0, hier)
    import clean_child_env                                    # noqa: PLC0415
    return clean_child_env


def _heim_aufloesen(pfad):
    """`~`/`~/…` gegen das echte Heim (`clean_child_env.echtes_home`) aufloesen, nicht
    gegen `$HOME` (kann auf einen Wegwerf-Ordner zeigen, #1301 PA-2). Windows:
    gleiches Ergebnis wie `os.path.expanduser`. Andere Pfade bleiben unveraendert."""
    pfad = str(pfad)
    if pfad == "~" or pfad.startswith(("~/", "~\\", "~" + os.sep)):
        heim = str(_clean_env_modul().echtes_home())
        return os.path.join(heim, pfad[2:]) if len(pfad) > 1 else heim
    return os.path.expanduser(pfad)


def _kind_env():
    """Umgebung der Zugangslisten-Abfragen (`opencode models`, `agy models`, `pi
    --list-models`): wie bisher die volle Umgebung, unter POSIX aber mit `HOME` =
    Konto-Heim, damit die Programme ihre echte Anmeldung finden (#1301 PA-2)."""
    return _clean_env_modul().env_mit_echtem_home()


def katalog(pfad=None, melder=None):
    """Der herstellerneutrale Modell-Katalog als dict, oder None bei Ausfall."""
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    ziel = _heim_aufloesen(pfad or KATALOG_PFAD)
    try:
        with open(ziel, "r", encoding="utf-8") as fh:
            daten = json.load(fh)
        if not isinstance(daten, dict) or not daten:
            melder("KATALOG-AUSFALL: %r ist leer oder kein Objekt (%s)."
                   % (ziel, type(daten).__name__))
            return None
        return daten
    except Exception as exc:                                  # noqa: BLE001
        melder(
            "KATALOG-AUSFALL: %r nicht lesbar (%s) — Hersteller-Zuordnung der "
            "Durchreicher eingeschraenkt." % (ziel, exc)
        )
        return None


def claude_katalog_modelle(pfad=None, melder=None, *,
                          katalog_daten=_KATALOG_NICHT_GELADEN):
    """Unabhaengiges Anthropic-Inventar, nicht die Auswahl aus der Karte.

    None heisst nicht pruefbar (laut), [] ist kein gueltiges Inventar.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    daten = (katalog(pfad, melder)
             if katalog_daten is _KATALOG_NICHT_GELADEN else katalog_daten)
    if daten is None:
        melder("KATALOG-AUSFALL: Claude nicht pruefbar; Katalog fehlt.")
        return None
    abschnitt = daten.get("anthropic")
    modelle = abschnitt.get("models") if isinstance(abschnitt, dict) else None
    if not isinstance(abschnitt, dict):
        grund = "Anthropic-Abschnitt fehlt" if abschnitt is None else "Anthropic-Abschnitt ist kein Objekt"
    elif not isinstance(modelle, dict):
        grund = "anthropic.models fehlt oder ist kein Objekt"
    else:
        grund = "anthropic.models ist leer" if not modelle else ""
    if grund:
        melder("KATALOG-AUSFALL: Claude nicht pruefbar; %s." % grund)
        return None
    return sorted(modelle)


def _melde_claude_kartenluecken(namen, inventar, melder):
    """Karten-Namen bleiben waehlbar; unbelegtes Fehlen wird gebuendelt laut."""
    if inventar is None:
        return ""  # Ausfall ist schon gemeldet, kein behaupteter Tippfehler.
    fehlend = sorted(set(namen) - set(inventar) - _kartenbestand()[2] - set(CLAUDE_ALIASE))
    if not fehlend:
        return ""
    meldung = ("[model_registry] HINWEIS: Claude-Kartenname(n) im lesbaren Katalog "
               "nicht gefuehrt und ohne Messbeleg in Tabelle D: %s. "
               "Tippfehler oder weggefallen; bleiben durch die Modellkarte waehlbar."
               % ", ".join(fehlend))
    melder(meldung)
    return meldung


def claude_modelle(
        pfad=None, melder=None, cache=True,
        katalog_daten=_KATALOG_NICHT_GELADEN):
    """(liste, 'modellkarte') — volle Claude-Namen aus Tabelle B plus Aliasse.

    pfad/katalog_daten bleiben als Aufrufer-Parameter akzeptiert, sind aber
    ausdruecklich KEINE Namensquelle mehr. melder/cache loesen keinen I/O aus:
    die Karte wird beim ersten Bedarf einmal gelesen. Eine neue Liste schuetzt den
    Prozessbestand vor Aenderungen durch Aufrufer.
    """
    return list(_kartenbestand()[1]), "modellkarte"


# --------------------------------------------------------------------------- #
# S3.2 — Eingangspruefung
# --------------------------------------------------------------------------- #
def _namen_fuer_cli(
        cli, runner=None, katalog_pfad=None, melder=None,
        katalog_daten=_KATALOG_NICHT_GELADEN):
    """Zugangsliste einer einzelnen CLI lesen; keine fremden CLIs anstossen."""
    if cli == "opencode":
        liste, _quelle = opencode_modelle(runner=_runner_fuer(runner, cli), melder=melder)
    elif cli == "claude":
        liste, _quelle = claude_modelle(
            pfad=katalog_pfad, melder=melder, katalog_daten=katalog_daten)
    elif cli == "agy":
        liste, _quelle = agy_modelle(runner=_runner_fuer(runner, cli), melder=melder)
    elif cli == "pi":
        liste, _quelle = pi_modelle(runner=_runner_fuer(runner, cli), melder=melder)
    else:
        liste = None
    return list(liste or [])


# --------------------------------------------------------------------------- #
# Bewusste CLI-Sperre (#575) — EINE Quelle fuer alle Waehler
# --------------------------------------------------------------------------- #
# Startdatei-Endungen, die eine bewusst gesperrte CLI im PATH hinterlaesst (#575).
GESPERRT_ENDUNGEN = ("cmd", "ps1", "exe", "bat")


def _gesperrt_grund(name):
    """Nummer aus `<name>[.<ext>].gesperrt-<nr>` in einem PATH-Ordner, sonst None.

    #575: eine bewusst gesperrte CLI liegt als umbenannte Startdatei im PATH
    (z. B. `opencode.cmd.gesperrt-575`). Fuer die Smoke-Pruefung D1 ist das kein
    fehlendes Binary, sondern ein gemeldeter Zustand — die Nummer nennt den Grund
    der Sperre.
    Nur `<nr>` aus Ziffern zaehlt; Pfad-Reihenfolge wie bei `which`, innerhalb
    eines Ordners sortiert (deterministisch).

    HIER, weil die Wahl-Menge der Modelle hier entsteht (`alle_kandidaten`,
    `zen_reserve_kandidaten`) und jeder Waehler dieselbe Erkennung braucht
    (#3839, Fehler 1 aus dem Praxis-Lauf nach #3483: ein gesperrtes CLI wurde als
    Pruefer gezogen und der Lauf endete mit LAUF-FEHLER). Bis #3839 lag die
    Erkennung nur in `adapter_smoke`; `gegencheck` importierte sie quer von dort.
    Aufrufer greifen per Modulzugriff zu (`model_registry._gesperrt_grund(...)`),
    NICHT per `from ... import`, damit ein einziger Test-Patch alle Stellen trifft.
    """
    muster = re.compile(
        r"^%s(\.(?:%s))?\.gesperrt-(\d+)$"
        % (re.escape(name), "|".join(GESPERRT_ENDUNGEN)),
        re.IGNORECASE)
    for ordner in os.environ.get("PATH", "").split(os.pathsep):
        if not ordner:
            continue
        try:
            eintraege = os.listdir(ordner)
        except OSError:          # unlesbarer PATH-Ordner: nicht zustaendig
            continue
        for eintrag in sorted(eintraege):
            treffer = muster.match(eintrag)
            if treffer and os.path.isfile(os.path.join(ordner, eintrag)):
                return treffer.group(2)
    return None


def gesperrte_clis(melder=None):
    """{cli: sperr-nr} aller CLIs, deren Startdatei bewusst gesperrt ist (#575).

    Technische Sperre, KEIN Qualitaets-Ausschluss (Abgrenzung #3129 / Hans'
    Wort 2026-11-30 „opencode nicht ausschliessen, alle Modelle waehlbar"):
    steht das Binary wieder im PATH (Sperrdateien zurueckbenannt), ist das CLI
    automatisch wieder waehlbar — hier wird nichts eingefroren. Die Sperre wird
    LAUT ueber `melder` genannt (P0 „keine stillen Limits").

    Der Text ist bewusst frei von den Woertern `AUSFALL` und `FEHLER`: genau
    diese beiden Woerter lassen `cockpit_quellen.modell_kandidaten()`
    (`scripts/cockpit_quellen.py:855`) mit `ValueError` abbrechen, und die
    Meldung feuert im Normalbetrieb (opencode ist heute gesperrt).
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    out = {}
    for cli in _cli_namen():
        nr = _gesperrt_grund(cli)
        if nr:
            out[cli] = nr
            melder("[model_registry] uebersprungen: %s gesperrt (#%s) -- nicht waehlbar"
                   % (cli, nr))
    return out


def bekannte_namen(
        runner=None, katalog_pfad=None, melder=None,
        katalog_daten=_KATALOG_NICHT_GELADEN, ohne_clis=()):
    """{cli: [modellname, ...]} aus den registrierten Zugangslisten. Leere Liste = Ausfall."""
    out = {}
    for cli in _cli_namen():
        if cli in ohne_clis:
            continue
        out[cli] = _namen_fuer_cli(
            cli, runner=runner, katalog_pfad=katalog_pfad, melder=melder,
            katalog_daten=katalog_daten)
    return out


def pruefe_konto(cli, model):
    """(ok, meldung) — statische Konto-Sperren, ohne Zugangsliste oder Prozess."""
    if model in GESPERRT:
        return False, (
            "Modellname %r ist in GESPERRT eingetragen: %s Abgelehnt VOR dem "
            "Lauf (keine stillen Limits)." % (model, GESPERRT[model]))
    if _teile(model)[0] in CLI_KONTO_AUSSCHLUSS.get(cli, ()):
        return False, (
            "Modell %r ist unter CLI %r ausgeschlossen (CLI_KONTO_AUSSCHLUSS): "
            "Konto bewusst ausgeschlossen (Hans 2026-12-01, #3360). "
            "Abgelehnt VOR dem Lauf." % (model, cli))
    konto_key, basisname = _teile(model)
    erlaubt = KONTO_ALLOWLIST.get(konto_key)
    if erlaubt is not None and basisname not in erlaubt:
        return False, (
            "Modellname %r ist laut KONTO_ALLOWLIST fuer Konto %r nicht erlaubt "
            "(erlaubt: %s). Abgelehnt VOR dem Lauf (keine stillen Limits)."
            % (model, konto_key, ", ".join(sorted(erlaubt))))
    return True, ""


def pruefe_modellname(cli, model, runner=None, katalog_pfad=None, melder=None):
    """(ok, meldung) — kennt die Zugangsliste diesen Namen?

    S3.2, Belegfall B13 (2026-08-04): `--model kimi-k3` wurde ANGENOMMEN, der Lauf
    startete und starb erst beim Anbieter als '0,0 kB + Rueckgabewert 1' — von
    einem echten Anbieter-Ausfall nicht unterscheidbar. Der richtige Name stand die
    ganze Zeit in der Zugangsliste: `kimi-for-coding/k3`.

    FAIL-OPEN IST HIER ABSICHT — aber nur bei Ausfall: Ist die Zugangsliste nicht
    lesbar (S3.4), wird NICHT abgelehnt, sondern durchgelassen; sonst legte ein
    kaputter Registry-Aufruf jede Pflichtpruefung stumm. Die Meldung sagt das.
    """
    # Audit-Befund 2026-08-06 (B-Punkt, angenommen): eine UNBEKANNTE CLI wurde
    # vorher wie eine ausgefallene Zugangsliste behandelt und still
    # durchgelassen. Das ist ein Aufrufer-Fehler, kein Ausfall — und der einzige
    # Weg, auf dem er sonst sichtbar wuerde, ist ein spaeterer Absturz im
    # Adapter. Fail-closed, mit Nennung der zulaessigen Werte.
    clis = _cli_namen()
    if cli not in clis:
        return False, (
            "Unbekannte CLI %r — zulaessig sind %s "
            "(cli_adapter.CLIS). Abgelehnt VOR dem Lauf." % (cli, ", ".join(clis)))
    # GESPERRT (Negativliste, gleiche voll-qualifizierte ID wie in
    # `alle_kandidaten()`): eine gesperrte ID wird auch bei ausdruecklicher
    # Nennung (z. B. --bau-freigabe-override) laut abgelehnt. Statische Daten,
    # darum VOR der Zugangsliste und unabhaengig von deren Ausfall.
    ok, meldung = pruefe_konto(cli, model)
    if not ok:
        return False, meldung
    liste = _namen_fuer_cli(cli, runner=runner, katalog_pfad=katalog_pfad, melder=melder)
    if cli == "claude":
        melden = melder or (lambda text: sys.stderr.write(text + "\n"))
        inventar = claude_katalog_modelle(katalog_pfad, melden)
        if model in liste:
            return True, _melde_claude_kartenluecken([model], inventar, melden)
        if inventar is None:
            meldung = ("Claude-Katalog nicht lesbar — Name %r wird NICHT geprueft; "
                       "nicht in der Modellkarte %s eingetragen."
                       % (model, _kartentabellen._REFERENZ_PFAD))
            (melder or (lambda text: sys.stderr.write(text + "\n")))(meldung)
            return True, meldung
        liste = sorted(set(liste) | set(inventar))
    if not liste:
        return True, (
            "Zugangsliste fuer CLI %r nicht lesbar — Name %r wird NICHT geprueft "
            "(Rueckfall, siehe S3.4)." % (cli, model)
        )
    if model in liste:
        return True, ""
    nah = difflib.get_close_matches(str(model), liste, n=3, cutoff=0.4)
    hinweis = (" Naechstliegende gueltige Schreibweise: %s." % ", ".join(nah)) if nah else ""
    if cli == "claude":
        hinweis += " Eintragsstelle fuer die Auswahl: %s." % _kartentabellen._REFERENZ_PFAD
    return False, (
        "Modellname %r ist in der Zugangsliste von %r nicht enthalten (%d Eintraege)."
        "%s Abgelehnt VOR dem Lauf — ein Tippfehler soll nicht als Anbieter-Ausfall "
        "zurueckkommen (B13)." % (model, cli, len(liste), hinweis)
    )


# --------------------------------------------------------------------------- #
# Zusammenschau
# --------------------------------------------------------------------------- #
def alle_kandidaten(runner=None, katalog_pfad=None, melder=None):
    """[{cli, model, hersteller, quelle}] ueber alle registrierten Werkzeuge.

    Kein Ausschluss aus QUALITAETS-Gruenden (Leitsatz). FUENF belegte
    Governance-Filter, alle am EINEN Auswahl-Punkt und alle LAUT (P0 "keine
    stillen Limits", je eigener Satz), in dieser Reihenfolge:
      1. `GESPERRT` (Negativliste, W2) — belegte Ausfallbilder, je Zeile ein Grund.
      1b. `CLI_KONTO_AUSSCHLUSS` (#867) — Konto unter einer CLI nicht lauffaehig.
      2. `KONTO_ALLOWLIST` (Positivliste je Konto, E1/E2) — traegt ein Konto einen
         Eintrag, bleibt NUR der erlaubte Basisname; Konto ohne Eintrag unveraendert.
      3. Zen-Ausschluss (E2/E3) — der Durchreicher `opencode/` (OpenCode Zen) steht
         NICHT im Normal-Topf; er lebt nur als E3-Notfall-Reserve (`ZEN_RESERVE`).
      4. `FAMILIEN_ALLOWLIST` (W8) — abschliessende Positivliste je Hersteller-
         Familie, nach der Hersteller-Aufloesung; dieselbe Regel gilt in der Reserve.
      0. davor: ein bewusst gesperrtes CLI (`gesperrte_clis`, #575) wird gar nicht
         erst abgefragt — technische Sperre, kein Qualitaets-Ausschluss.

    Modelle ohne belegten Hersteller koennen keiner erlaubten Familie zugeordnet
    werden und fallen seit W8 laut heraus. `FAMILIEN_ALLOWLIST = {}` schaltet als
    laute Reissleine nur den Familien-Filter aus. Sie stellt NICHT den Vor-W8-
    Zustand her: die gefaltete zai-Konto-Beschraenkung greift dann nicht mehr und
    die Kandidatenmenge wird breiter als vor W8.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    _melde_familien_reissleine(melder, "Normal-Topf")
    # #575 (#3839): gesperrte CLIs werden GAR NICHT erst abgefragt (ueber
    # `ohne_clis` bis in `bekannte_namen`), nicht erst nachtraeglich weggefiltert.
    # Sonst liefe `opencode_modelle()` bei kaltem Cache in `REGISTRY-AUSFALL`,
    # woran `cockpit_quellen.modell_kandidaten()` mit ValueError abbricht.
    gesperrt = gesperrte_clis(melder)
    out = []
    katalog_daten = katalog(
        pfad=katalog_pfad,
        melder=melder)
    namen = bekannte_namen(
        runner=runner, katalog_pfad=katalog_pfad, melder=melder,
        katalog_daten=katalog_daten,
        ohne_clis=tuple(PILOT_CLIS) + tuple(gesperrt))
    # Karten-Namen allein beweisen keine antwortende Zugangsliste. Das leere
    # Ergebnis bleibt das Ausfall-Signal fuer gegencheck und eskalation.
    inventar = (claude_katalog_modelle(melder=melder, katalog_daten=katalog_daten)
                if "claude" not in gesperrt and katalog_daten is not None else None)
    if inventar is None and not any(
            modelle for cli, modelle in namen.items() if cli != "claude"):
        melder("REGISTRY-AUSFALL: weder Zugangsliste noch Katalog antwortet; keine Kandidaten.")
        return []
    if "claude" in namen:
        _melde_claude_kartenluecken(
            set(namen["claude"]) & _kartenbestand()[3], inventar, melder)
    gesperrt_gefunden = []
    cli_ausgeschlossen = []
    allowlist_verworfen = []
    zen_reserve_zurueck = []
    familien_verworfen = {}
    #: E1/E2 Abschnitt K: welche Basisnamen ein Konto live UEBERHAUPT liefert —
    #: aus DERSELBEN `namen`-Iteration gesammelt (keine zweite Registry-Abfrage),
    #: unabhaengig vom spaeteren Filter-Ausgang (auch GESPERRT/verworfen zaehlt als
    #: "live gesehen"). Grundlage der Nach-Schleifen-Meldung fuer erlaubte, aber
    #: live GAR NICHT vorhandene Ziel-IDs (P0 "keine stillen Limits").
    live_basisnamen_je_konto = {}
    normal_basisnamen_je_familie = {}
    reserve_basisnamen_je_familie = {}
    for cli in _cli_namen():
        if cli in PILOT_CLIS:
            melder("[model_registry] PILOT-SPERRE: %s steht in PILOT_CLIS; nicht Kandidat der Auswahl-Engine." % cli)
            continue
        for model in namen.get(cli, []):
            konto_key, basisname = _teile(model)
            live_basisnamen_je_konto.setdefault(konto_key, set()).add(basisname)
            fam, quelle = hersteller(
                model, katalog_pfad=katalog_pfad, katalog_daten=katalog_daten)
            if (fam and model in ZEN_RESERVE
                    and _familie_erlaubt(model, fam)):
                reserve_basisnamen_je_familie.setdefault(fam, set()).add(
                    _basisname_fuer_familie(model))
            # 1. GESPERRT (Negativliste) — voll-qualifizierte ID.
            if model in GESPERRT:
                gesperrt_gefunden.append(model)
                continue
            if konto_key in CLI_KONTO_AUSSCHLUSS.get(cli, ()):
                cli_ausgeschlossen.append("%s:%s" % (cli, model))
                continue  # Konto unter dieser CLI nicht lauffaehig (Ticket #867)
            # 2. KONTO_ALLOWLIST (Positivliste je Konto). Nur Konten MIT Eintrag
            #    werden verengt; ein Basisname ausserhalb der Menge faellt raus.
            erlaubt = KONTO_ALLOWLIST.get(konto_key)
            if erlaubt is not None and basisname not in erlaubt:
                allowlist_verworfen.append(model)
                continue
            # 3. Zen-Ausschluss: EXAKT das Praefix `opencode` (nicht `opencode-go`,
            #    das ein eigenes Konto ist) — der Zen-Durchreicher gehoert nur in
            #    die E3-Reserve, nie in den Normal-Topf.
            if konto_key == "opencode":
                zen_reserve_zurueck.append(model)
                continue
            if fam:
                normal_basisnamen_je_familie.setdefault(fam, set()).add(
                    _basisname_fuer_familie(model))
            # 4. FAMILIEN_ALLOWLIST (abschliessende Positivliste). Die Familie
            #    wurde oben aus derselben live ID aufgeloest; angewendet wird die
            #    breite Familien-Regel bewusst NACH Konto- und Zen-Regel.
            if not _familie_erlaubt(model, fam):
                familien_verworfen.setdefault(fam, []).append(model)
                continue
            out.append({"cli": cli, "model": model, "hersteller": fam, "quelle": quelle})
    if gesperrt_gefunden:
        melder("[model_registry] HINWEIS: %d Modell(e) per Daten-Sperrliste "
               "GESPERRT und nicht Kandidat — Grund je Zeile in GESPERRT "
               "(Beleg: Akte MEMO_Pruefer-Ausfaelle.md): %s"
               % (len(gesperrt_gefunden), ", ".join(sorted(gesperrt_gefunden))))
    if cli_ausgeschlossen:
        melder("[model_registry] HINWEIS: %d Modell(e) per CLI_KONTO_AUSSCHLUSS "
               "unter dieser CLI nicht Kandidat (Konto bewusst ausgeschlossen, "
               "Hans 2026-12-01, #3360): %s"
               % (len(cli_ausgeschlossen), ", ".join(sorted(cli_ausgeschlossen))))
    if allowlist_verworfen:
        melder("[model_registry] HINWEIS: %d Modell(e) per KONTO_ALLOWLIST "
               "(Positivliste je Konto, SYS-MODELLWAHL-01 E1/E2) nicht Kandidat — "
               "das Konto laesst nur die gelisteten Basisnamen zu: %s"
               % (len(allowlist_verworfen), ", ".join(sorted(allowlist_verworfen))))
    if zen_reserve_zurueck:
        melder("[model_registry] HINWEIS: %d Modell(e) des Durchreichers "
               "'opencode/' (OpenCode Zen) NICHT im Normal-Topf — nur E3-Notfall-"
               "Reserve (SYS-MODELLWAHL-01 E2/E3, ZEN_RESERVE): %s"
               % (len(zen_reserve_zurueck), ", ".join(sorted(zen_reserve_zurueck))))
    _melde_familien_verworfen(familien_verworfen, melder, "Normal-Topf")
    # E1/E2 Abschnitt K (Audit 2026-09-21): ein in KONTO_ALLOWLIST konfiguriert
    # ERLAUBTER Basisname, der live GAR NICHT auftaucht, verschwaende sonst still
    # (P0 "keine stillen Limits"). Eine LAUTE Zeile pro betroffenem Konto, in der
    # Form der HINWEIS-Zeilen oben, deterministisch (sortiert). Nur Konten MIT
    # Allowlist-Eintrag; keine Aenderung an der Kandidatenmenge.
    for konto_key in sorted(KONTO_ALLOWLIST):
        gesehen = live_basisnamen_je_konto.get(konto_key, set())
        fehlend = sorted(set(KONTO_ALLOWLIST[konto_key]) - gesehen)
        if fehlend:
            melder("[model_registry] HINWEIS: Konto %r — %d in KONTO_ALLOWLIST "
                   "konfiguriert erlaubte(r) Basisname(n) live NICHT vorhanden: %s. "
                   "Konsequenz: dieses Konto liefert sie aktuell nicht "
                   "(SYS-MODELLWAHL-01 E1/E2 Abschnitt K, keine stillen Limits)."
                   % (konto_key, len(fehlend), ", ".join(fehlend)))
    # W8/E2: Wirkung je Ziel ehrlich nach Auswahlbereich ausweisen. Der Normal-
    # Topf zaehlt nur Modelle, die GESPERRT/KONTO/Zen ueberlebt haben; die Reserve
    # nur live vorhandene ZEN_RESERVE-IDs, die auch den Familien-Filter bestehen.
    for fam in sorted(_familien_allowlist()):
        normal = normal_basisnamen_je_familie.get(fam, set())
        reserve = reserve_basisnamen_je_familie.get(fam, set())
        for basisname in sorted(_familien_allowlist()[fam]):
            wirkt_normal = basisname in normal
            wirkt_reserve = basisname in reserve
            if not wirkt_normal and not wirkt_reserve:
                wirkung = "vollstaendig unwirksam"
            elif wirkt_reserve and not wirkt_normal:
                wirkung = "nur in der Reserve wirksam"
            else:
                continue
            melder("[model_registry] HINWEIS: FAMILIEN_ALLOWLIST-Ziel "
                   "%s/%s ist %s (SYS-MODELLWAHL-01 W8/E2, keine stillen "
                   "Limits)." % (fam, basisname, wirkung))
    return out


def zen_reserve_kandidaten(namen=None, runner=None, katalog_pfad=None, melder=None):
    """[{cli, model, hersteller, quelle}] fuer die Zen-Notfall-Reserve (E3).

    LIVE-READ (Audit 2026-09-21, Befund E3): es werden NUR jene `ZEN_RESERVE`-IDs
    zurueckgegeben, die AKTUELL in der Live-Zugangsliste vorkommen — derselbe
    Mechanismus wie E0/`alle_kandidaten` (`bekannte_namen`, opencode-Konto,
    ungefiltert). KEIN eingefrorenes Raten aus dem statischen `frozenset` (die
    frueher hier behauptete "Messung 2026-09-21"-Statik widersprach der Plan-Zusage
    "live aus derselben Registry, aktuell und erreichbar", BAUPLAN_SYS-MODELLWAHL-
    W5W6:151/:203, W4'-Philosophie). Verschwaende eine der IDs live, wurde sie sonst
    trotzdem eingespeist.

    `cli` ist immer 'opencode' — die `opencode/`-Durchreicher-IDs kommen ueber die
    opencode-CLI (dieselbe Zugangsliste, aus der `alle_kandidaten` sie per
    Zen-Ausschluss heraushaelt). Ist opencode technisch gesperrt (#575), ist die
    Reserve leer (#3839). Der Hersteller wird ueber `hersteller()`
    aufgeloest; ein Reserve-Modell ohne belegte Familie (z.B. unuebersetzte
    Katalog-`family`) traegt `hersteller=None` und wird hier durch den
    Familien-Filter aussortiert und ueber `melder` LAUT gemeldet.

    Eine `ZEN_RESERVE`-ID, die live GAR NICHT auftaucht, wird NICHT eingespeist und
    LAUT ueber `melder` gemeldet (P0 "keine stillen Limits": Wert=ID,
    Quelle=ZEN_RESERVE-Konfig, Konsequenz=live nicht verfuegbar -> nicht in
    Reserve). `namen`/`runner`/`katalog_pfad`/`melder` sind Test-Nahten (wie bei
    `familien_drift`), damit Tests deterministisch faken koennen — der Default
    liest live.

    D3 (Audit R1): der Live-Read liest die Pilot-CLIs mit (`ohne_clis=PILOT_CLIS`,
    wie `alle_kandidaten`). Seit W-PI-FREI-1 F1 ist `PILOT_CLIS` leer, d. h. auch
    `pi --list-models` ist Teil dieses Inventar-Lesewegs (bis REGISTRY_TIMEOUT_S
    = 20 s oder eine laute REGISTRY-AUSFALL-Zeile; AUSFALL -> keine Reserve-Zuwachs,
    die Reserve-Menge bleibt an `ZEN_RESERVE` + Familien-Regel haengen).
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    _melde_familien_reissleine(melder, "Zen-Notfall-Reserve")
    # #575 (#3839): die Reserve traegt fest `cli="opencode"` — ist opencode
    # bewusst gesperrt (Startdatei `*.gesperrt-<nr>` im PATH), gibt es keine
    # Reserve. Der Zweig steht VOR jedem Registry-Zugriff (auch vor einer
    # uebergebenen `namen`-Karte), damit ein gesperrtes CLI nie als
    # Notfall-Pruefer gezogen wird (LAUF-FEHLER im Praxis-Lauf #3483).
    gesperrt = gesperrte_clis(melder)
    if RESERVE_CLI in gesperrt:
        return []
    katalog_daten = katalog(
        pfad=katalog_pfad,
        melder=melder)
    if namen is None:
        namen = bekannte_namen(
            runner=runner, katalog_pfad=katalog_pfad, melder=melder,
            katalog_daten=katalog_daten,
            ohne_clis=tuple(PILOT_CLIS) + tuple(gesperrt))
    # E4 #575: the reserve is dispatched via OpenCode, not via Pi. A Pi
    # inventory containing Zen IDs cannot prove the OpenCode route reachable.
    live = set((namen or {}).get("opencode") or [])
    if not live:
        melder("REGISTRY-AUSFALL: OpenCode-Zugangsliste fuer Zen-Reserve nicht "
               "erreichbar oder leer; keine Reserve eingespeist.")
    out, fehlend = [], []
    familien_verworfen = {}
    for model in sorted(ZEN_RESERVE):
        if model not in live:
            fehlend.append(model)
            continue
        fam, quelle = hersteller(
            model, katalog_pfad=katalog_pfad, katalog_daten=katalog_daten)
        if not _familie_erlaubt(model, fam):
            familien_verworfen.setdefault(fam, []).append(model)
            continue
        out.append({"cli": RESERVE_CLI, "model": model,
                    "hersteller": fam, "quelle": quelle})
    if fehlend:
        melder("[model_registry] HINWEIS: %d ZEN_RESERVE-ID(s) live NICHT in der "
               "Zugangsliste vorhanden -> NICHT in die E3-Reserve eingespeist "
               "(Quelle: ZEN_RESERVE-Konfig; Konsequenz: aktuell nicht verfuegbar; "
               "P0 keine stillen Limits): %s"
               % (len(fehlend), ", ".join(fehlend)))
    _melde_familien_verworfen(familien_verworfen, melder, "Zen-Notfall-Reserve")
    return out


def familien_drift(namen=None, runner=None, katalog_pfad=None, melder=None):
    """{family_string: [model_id, ...]} — live vorhandene, aber UNuebersetzte
    Katalog-`family`-Strings (SYS-MODELLWAHL-01 E4).

    Praezise (Befund 3, kein Rauschen): gemeldet wird NUR ein Durchreicher-Modell
    mit GESETZTEM Katalog-`family`-Feld, dessen String in `KATALOG_FAMILY_HERSTELLER`
    NICHT abgebildet ist (uebersetzbar-aber-unuebersetzt). AUSDRUECKLICH NICHT das
    pauschale `hersteller()==None`:
      * praefixlose native `claude-*` loesen ueber das Namens-Praefix als anthropic
        auf — sie sind KEIN Durchreicher und tragen kein Katalog-`family`, also nie
        Drift-Ziel;
      * Stealth (`HERSTELLER_NICHT_OFFENGELEGT`, z.B. opencode/big-pickle) ist
        bewusst offen und wird uebersprungen;
      * ein bereits per `HERSTELLER_BELEGT` aufgeloestes Modell ebenso.

    Der `family_string` ist die HEILUNGS-ADRESSE: EIN Eintrag in
    `KATALOG_FAMILY_HERSTELLER` (Hersteller belegt) heilt alle Modelle der Familie.
    Leeres dict = kein Drift. `namen` injizierbar (Tests); sonst live gelesen.
    """
    if namen is None:
        namen = bekannte_namen(runner=runner, katalog_pfad=katalog_pfad, melder=melder)
    daten = katalog(pfad=katalog_pfad, melder=lambda _t: None)
    daten = daten if isinstance(daten, dict) else {}
    drift = {}
    for _cli, modelle in (namen or {}).items():
        for model in (modelle or []):
            anbieter, name = _teile(model)
            if anbieter not in DURCHREICHER:
                continue  # nur Durchreicher tragen ein Katalog-`family`
            voll = "%s/%s" % (anbieter, name)
            if voll in HERSTELLER_BELEGT or voll in HERSTELLER_NICHT_OFFENGELEGT:
                continue  # schon aufgeloest bzw. bewusst nicht offengelegt
            family = _katalog_family_feld(daten, anbieter, name)
            if not family:
                continue  # kein family-Feld -> nicht uebersetzbar, kein E4-Ziel
            family_norm = family.lower()
            if any(family_norm.startswith(praefix)
                   for praefix, _h in KATALOG_FAMILY_HERSTELLER):
                continue  # uebersetzt -> kein Drift
            drift.setdefault(family, []).append(model)
    return {k: sorted(set(v)) for k, v in drift.items()}


def cache_leeren():
    """Nur fuer Tests und lange laufende Prozesse. W8-E2: leert auch die Datei-Ablage der
    Modell-Liste (nur wenn dort ein Eintrag steht - sonst kein Schreibvorgang). Gelingt das Leeren
    nicht (aendere liefert False oder wirft), ueberspringt dieser Prozess die Ablage beim Lesen
    (frischer Abruf) bis zum naechsten erfolgreichen Speichern."""
    global _ABLAGE_UEBERSPRUNGEN, _KARTENLISTEN
    _KARTENLISTEN = None
    _CACHE.clear()
    try:
        ablage = _ablage_modul()
        if _MODELLE_SCHLUESSEL in ablage.lies(MODELLE_ABLAGE_DATEI):
            if not ablage.aendere(MODELLE_ABLAGE_DATEI,
                                  lambda alt: {k: v for k, v in alt.items()
                                               if k != _MODELLE_SCHLUESSEL}):
                _ABLAGE_UEBERSPRUNGEN = True
                sys.stderr.write("[ablage] WARNUNG: Modell-Zwischenspeicher nicht geleert - "
                                 "dieser Prozess ruft frisch ab\n")
    except Exception as exc:                                  # noqa: BLE001
        _ABLAGE_UEBERSPRUNGEN = True
        sys.stderr.write("[ablage] WARNUNG: Modell-Zwischenspeicher nicht geleert (%s)\n" % exc)
