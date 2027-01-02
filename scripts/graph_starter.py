#!/usr/bin/env python3
"""graph_starter — Vorflug-Kontrolle fuer einen produktiven Bau-Graph-Lauf.

SYS-GRAPH-INBETRIEBNAHME-01 W2 (Frage 3, der Starter); Startknopf-Rueckbau
SYS-GRAPH-PLANPHASE-01 W-b5; Umbau auf den Ticket-Ordner
W-GRAPH-ABSCHLUSS-KNOTEN-1 E2. Kapselt die Vorflug-Kontrolle der Aufruf-Vorlage
(Archiv-Memo MEMO_Graph-Lauf_Aufruf-Vorlage.md) und die lange,
mehrarmige Kommandozeile aus deren Abschnitt 2 in ein Start-Werkzeug. Ruft
`scripts/graph_prototype_w_graph2.py` als UNTERPROZESS auf — kein Import-Umbau
am Graphen, keine zweite Kopie seiner Logik.

==========================================================================
DER HARTE ZUSCHNITT — der Starter PRUEFT Werte und REICHT sie durch, er
ERZEUGT sie nicht:

  1. Er laeuft nur im Ticket-Ordner (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2). Die
     Kennung folgt aus dem Zweig `ticket/<nr>-<kurz>` des Ordners `REPO_ROOT`
     (`_ticket_identitaet`): Welle-ID und Set-ID sind beide `ticket-<nr>`.
     Ausserhalb eines Ticket-Ordners bricht er laut ab, bevor irgendetwas
     geschrieben oder gestartet wird.

  2. Er berechnet/holt KEINEN Plan-Fingerabdruck. Der bestaetigte Plan-FP
     gehoert zum menschlichen Go am Halt des Graphen (`--fortsetzen go:<fp>`)
     und zum gespeicherten Halt — NICHT zu einer eigenen Rechnung des Starters.

  3. Er faehrt genau EINEN Graph-Lauf. Ein Aufruf = eine Welle-Vorbereitung.
     `--kern-budget-go`/`--vorfeld-tor`/`--plan-auftrag`/`--fortsetzen`/
     `--checkpoint-db` werden NUR durchgereicht, wenn gesetzt; ohne sie gilt
     der Graph-Default. Der Starter setzt hier KEINE feste Stellung und erzeugt
     keinen Go-Wert und keinen Auftragstext (W-b7, K5).

  4. Er unterscheidet HALT von FEHLSCHLAG (W-b6, SYS-GRAPH-PLANPHASE-01):
     Graph-Exit 2 ist der geplante Halt (Antwort-Halt oder statischer Profil-
     Halt) — der Starter meldet
     "wartet auf Go" samt dem vom Graphen gezeigten Plan-Fingerabdruck und
     dem Fortsetz-Befehl, nicht "endete mit Exit 2". Den Fingerabdruck LIEST
     er aus der Halt-Ausgabe des Graphen; berechnen tut er ihn nie (Zuschnitt 2).

  5. Starter-Wache gegen Doppelstart: Vor dem Start liest er die juengste
     Lauf-Quittung der Kennung; lebt deren Prozess mit passender Startzeit,
     bricht er ab und schreibt nichts (der laufende Faden bleibt unberuehrt).
     Nicht atomar: zwei Starts im selben Augenblick sieht die Wache nicht;
     ein Ticket-Ordner hat eine Sitzung (Bauplan, Abschnitt "Starter-Wache").

Was er ausserdem NICHT tut: die zwei Texte (Auftrag + Pruefung) schreiben —
das ist "die eigentliche Arbeit" (Vorlage §1 Schritt 4). Beide werden als
Eingabe-Pfade verlangt und nie erzeugt.
==========================================================================

Zustands-Vertrag: Vorflug-Kontrolle -> genau EIN Graph-Start. Die
Vorflug-Kontrolle weist benannt ab, BEVOR der Graph laeuft:
  - Ticket-Ordner (Zweig und Ordnername passen zur Ticket-Nummer).
  - Plan-Dokument-Quelle vorhanden und eindeutig (--plan-doc XOR --plan-docs-from);
    die Bau-Freigabe des Graphen bindet den Pruefwert genau dieser Dokumente.
  - --build-cli ist ein schreibfaehiger Zweig (LIVE aus build.py).
  - Auftrags- und Prueftext existieren (werden nie erzeugt).
  - Bau-Auftrag fuehrt kein mit --plan-doc gebundenes Plan-Papier als
    Schreib-Ziel im Block `Beruehrte Dateien` (#1863, #4379; lesende Nennung frei).
  - Test-Pfad liegt im Bau-Ordner (Aufruf-Vorlage §4).
  - Test-Pfade existieren, sobald die Station `test` laeuft; fehlend nur
    erlaubt, wenn der Bau laeuft und der Bau-Auftrag oder --beispiel-test die
    neue Testdatei nennt (#5342).
  - --plan-auftrag (W-b7): Datei existiert (gelesen/veraendert wird sie nicht).
  - kein lebender Lauf derselben Kennung (Starter-Wache).
Danach faehrt `_graph_kommando` den Graphen mit der Kennung, den Plan-Dokumenten
und den Halt-/Fortsetz-/Checkpoint-Parametern.

Nachbesserung 1 (W-GRAPH-LAUF-UEBERLEBT-1, Code-Audit Runde 1):
  M1 — Der Lauf haelt seinen EIGENEN Ausgang fest: `_lauf_intern` schreibt beim
  Ende eine Endmarke (run_id, Exit-Code, Zeitpunkt) atomar in die Lauf-Quittung.
  `status` wertet den Checkpoint-Faden der Welle nur, wenn dessen neuester
  Zeitstempel innerhalb Start/Ende DIESES Laufs liegt; sonst gilt allein die Endmarke
  (Exit != 0 ohne eigenen Halt = Fehlerende). Endmarke fehlt + Prozess tot =
  "tot". Die Log-Endzeile bleibt keine Zustandsquelle.
  M2 — Die gelesenen Steuer-Variablen (`_STEUER_ENV`, feste Zulassungsliste,
  nie Geheimnis-Namen) gibt der Starter als Parameter-JSON an das Kind; das Kind
  setzt sie vor dem Graph-Import. Fehlende gelesene Namen stehen laut in Log und
  Quittung (nur Namen) und `status` zeigt sie. Werte von Geheimnissen werden nie
  gelesen, geschrieben oder weitergereicht.
"""
import argparse
import contextlib
import io
import json
import os
import re
import runpy
import shlex
import signal
import subprocess
import sys
import tempfile
import shutil
import time
import traceback
import uuid
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
_GRAPH = os.path.join(_SCRIPTS_DIR, "graph_prototype_w_graph2.py")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import wurzeln as _wurzeln  # noqa: E402  (der EINE Wegwerf-Ort: `_runtime/` am Wurzel-Ordner)
import pruef_stufe as _pruef_stufe  # noqa: E402  (SYS-PRUEF-MASS-01 W1: EINE Quelle der Stufen-Werte)
import halte_tafel

#: W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Ordner, in dem der Starter liegt (eine
#: Ebene ueber `scripts/`) — im Betrieb der Ticket-Ordner. Alle Ordner-
#: Bestimmungen laufen ueber diese Konstante; die Pruef-Umgebung setzt sie um.
REPO_ROOT = os.path.dirname(_SCRIPTS_DIR)

_REIBUNG_STATUS = (
    "Testphase Graph: Was war umständlich, was fehlte, was kann weg? Ein Eintrag in "
    "die Graph-Akte MEMO_Graph-Betriebsbefunde.md (Typ R; Einträge liegen im Ordner "
    f"{_wurzeln.REL_BEFUNDE}/graph/), eingetragen mit "
    "`python scripts/befunde.py add-befund --typ R --reibung \"<Zeile>\"` "
    "(dazu --datum, --set, --welle, --titel) — auch wenn alles lief."
)
_REIBUNG_START = (
    "Testphase Graph: Fällt im Lauf etwas Umständliches auf, fehlt etwas oder kann "
    "etwas weg? Danach ein Eintrag in die Graph-Akte MEMO_Graph-Betriebsbefunde.md "
    f"(Typ R; Einträge liegen im Ordner {_wurzeln.REL_BEFUNDE}/graph/), "
    "eingetragen mit `python scripts/befunde.py add-befund --typ R "
    "--reibung \"<Zeile>\"` (dazu --datum, --set, --welle, --titel)."
)

#: W-GRAPH-LAUF-UEBERLEBT-1 E2: Ablage von Meldungsdatei (.log) und
#: Lauf-Quittung (.json) je Lauf — im Worktree, git-ignoriert (`_runtime/`).
#: Der Wegwerf-Ort kommt aus der EINEN Quelle (`wurzeln.runtime_pfad`); das
#: Attribut bleibt, damit Tests es umlenken koennen.
_LAUF_DIR = str(_wurzeln.runtime_pfad(REPO_ROOT, "graph_laeufe"))

#: Wert: 20 s · Quelle: Sicherheitskappe, keine Messung (Python-Start bis zur
#: ersten Log-Zeile dauert Sekundenbruchteile) · Konsequenz: bleibt der Startbeleg
#: (Meldungsdatei nichtleer) aus, beendet er nur den identifizierten eigenen
#: Startprozess und weist dessen Tod nach. Ohne Todesnachweis bleiben Quittung
#: und Uebergabe erhalten, Meldung LAUT "nicht sicher bestimmbar", Exit != 0.
_START_BELEG_KAPPE_S = 20.0
# W-GRAPH-STATUS-PID-1 E2: Toleranz NUR fuer den Startzeit-Vergleich in `status`.
# Wert 0,5 s · Quelle: Quittung (nach E1) und Vergleichswert kommen beide aus
# `prozess_kennung._pid_start_time_iso` (Windows 1 µs, POSIX ~10 ms Klock-Tick), der
# erwartete Unterschied des echten Laufs ist ~0; ein Nummer-Erbe startet erst nach
# dem Tod des Laufs, also > 1 s nach dessen Start (Interpreter-Anlauf, Messung
# W-GRAPH-1b). · Folge: ein Fremder mit geerbter Nummer faellt auf `unsafe`
# ("nicht sicher bestimmbar", keine Aktion); eine Alt-Quittung mit Python-Uhr
# (1-2 s daneben) ebenso (fail-safe, nie falsch "laeuft"). Die 30 s der sieben
# anderen Aufrufer im früheren Alt-Modul blieben unveraendert.
_STATUS_STARTZEIT_TOLERANZ_S = 0.5

#: Interner Lauf-Modus: der vom Starter losgeloeste Prozess ruft sich selbst mit
#: diesem ersten Argument auf (`python graph_starter.py --lauf-intern LOG GRAPH ...`,
#: mit unsichtbarer Konsole — W-GRAPH-FENSTER-1).
_LAUF_INTERN = "--lauf-intern"

#: W-GRAPH-LAUF-UEBERLEBT-1 Nachbesserung 1 (M2): Steuer-Variablen, die der
#: Graph-Lauf liest. FESTE Zulassungsliste — genau diese Namen gibt der Starter
#: an das Kind weiter (Werte nur ueber die Parameter-JSON, nie ueber die
#: Kommandozeile); Schluessel-/Token-/Passwort-Namen stehen hier absichtlich
#: nicht und werden nie gelesen, geschrieben oder weitergereicht.
#: Belegte Lesestellen:
#:   KS_TEST_TOR       graph_prototype_w_graph2.py _test_tor_scharf_aktiv
#:   KS_PLAN_TOR       graph_prototype_w_graph2.py _plan_tor_scharf_aktiv
#:   KS_ESKALATION     eskalation.py:1425 (vom Graphen geladen, :581)
#:   KS_MAIN_ROOT      wurzeln.py:96 (vom Graphen geladen, :588)
#:   MAIN_ROOT         wurzeln.py:96
#:   REPO_ROOT         wurzeln.py:99
#:   KS_TEST_ROOT      wurzeln.py:112
#:   KS_FAKE_CLI       build.py:1724 (Unterprozess des Graphen; cli_adapter.py:3426)
#:   KS_FAKE_CLI_ARGS  cli_adapter.py:3429 (Unterprozess von build.py)
#:   KS_COCKPIT_BROWSER tests/test_cockpit_seite.py:329
#:   KS_COCKPIT_GLANCE_EXE tests/test_cockpit_seite.py:1055
#:
#: Nachbesserung 2 (Audit R2, Hinweis beider Pruefer) ergaenzt die Telemetrie-
#: Lesestellen von cli_adapter.py — nicht-geheime Schalter, deren Wert sonst nur
#: sitzungsgesetzt den Unterprozess-Laeufen entginge:
#:   KS_OTEL_COLLECTOR_ENDPOINT  cli_adapter.py:426,495,709
#:   KS_SPUREN_AN                cli_adapter._trace_an (E6a: das neutrale Tor)
#: Und PATH — die Verzeichnisliste des Aufrufers (kein Geheimnis): der WMI-
#: Kindprozess erbt die Umfeld-Umgebung, nicht die Sitzungs-Umgebung; CLIs, die
#: nur über den Sitzungs-PATH erreichbar sind, waeren im Lauf sonst nicht
#: auffindbar. Start- und Log-Meldung nennen die Grenze laut (kein stilles Limit).
#: Orts-Lesestelle: wurzeln.py; nur System-Ort und Papier-Wurzel uebernehmen,
#: keine weiteren Orts-Variablen (deren Ordner muessen hier nicht existieren).
#: PYTHONPATH fehlt bewusst: wirkt auf jeden Python-Unterprozess und kann
#: gleichnamige Module der ausgewaehlten Code-Fassung verdecken.
_STEUER_ENV = (
    *_wurzeln.ENV_SYSTEM_ORT, *_wurzeln.ENV_PAPIER_ROOT,
    "KS_TEST_TOR", "KS_PLAN_TOR", "KS_ESKALATION",
    "KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT", "KS_TEST_ROOT",
    "KS_FAKE_CLI", "KS_FAKE_CLI_ARGS",
    "KS_OTEL_COLLECTOR_ENDPOINT", "KS_SPUREN_AN",
    "KS_COCKPIT_BROWSER", "KS_COCKPIT_GLANCE_EXE",
    "PATH",
)

#: W-LANGFUSE-UMSTIEG-1 E6a: SDK-Schalter, die der Graph-Prozess aus der
#: geerbten Umgebung ENTFERNT (nur Namen, nie Werte). Der Graph-Prozess erbt
#: Hans' Benutzer-Umgebung; ein LangGraph-Prozess mit `LANGSMITH_TRACING` an und
#: ohne Modus schickt seine Laeufe direkt per REST an `LANGSMITH_ENDPOINT` — am
#: Sammel-Dienst vorbei (Stub-Messung E2: 1 Anfrage). Deshalb sieht der Graph
#: diese sechs Namen nie. Wert: die vier Tracing-Namen aus `tests/conftest.py:
#: 137-140` (am SDK abgelesen) plus `LANGSMITH_TRACING_MODE` und
#: `LANGSMITH_ENDPOINT` · Quelle: dieselbe Stub-Messung und der SDK-Vertrag (der
#: Graph zeichnet ueber den Langfuse-Handler `graph_telemetrie.py` auf, nicht
#: ueber dieses SDK) · Konsequenz: keine Spur geht am Sammel-Dienst vorbei;
#: Schluessel-Namen (`*_API_KEY`, `*_PROJECT`) bleiben unberuehrt
#: (`_VERBOTENE_ENV_TEILE`).
_SDK_TRACING_SCHALTER = (
    "LANGSMITH_TRACING", "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2",
    "LANGSMITH_TRACING_MODE", "LANGSMITH_ENDPOINT",
)

#: Guertel und Hosentraeger zur Zulassungsliste: kein Name mit diesen Teilen
#: darf je weitergegeben werden (Programmierfehler -> lauter StartFehler).
_VERBOTENE_ENV_TEILE = ("KEY", "TOKEN", "PASSWORT", "PASSWORD", "SECRET",
                        "CREDENTIAL")

# Ergebnis des nicht blockierenden Starts — EINE Naht, die die Tests ersetzen
# (monkeypatch `graph_starter._starte_lauf`), damit kein echter Lauf startet.
# Nachbesserung 2 (Audit R2, opus): `gestorben` — der Prozess starb nachweislich
# IN der Start-Schonfrist; die Startmeldung sagt das laut statt "🟢". Default
# False, damit Alt-Aufrufer (`LaufStart(pid, started_at)`) unverändert bleiben.
LaufStart = namedtuple("LaufStart", ["pid", "started_at", "gestorben"],
                       defaults=[False])


class StartFehler(Exception):
    """Der Lauf konnte nicht nachweislich gestartet werden."""

    def __init__(self, text, *, aufraeumen=True):
        super().__init__(text)
        self.aufraeumen = aufraeumen


def _fail(msg: str) -> int:
    print(f"[graph-starter] 🔴 STOP: {msg}", file=sys.stderr)
    return 2


#: W-b6 (Bauteil 2): der vom Graphen am Halt GEZEIGTE Plan-Fingerabdruck —
#: eigene Zeile in dessen Halt-Ausgabe (graph_prototype_w_graph2 main(),
#: Halt-Zweig). Nur LESEN, nie selbst berechnen (W-b5-Zuschnitt).
_HALT_FP_RE = re.compile(r"^\s*Plan-Fingerabdruck: ([0-9a-f]{64})\s*$", re.M)


def _plan_fp_aus_halt(stdout: str) -> str:
    """Den vom Graphen gezeigten Plan-Fingerabdruck aus dessen Halt-Ausgabe
    (Meldungsdatei) lesen (W-b6, Bauteil 2). Leer, wenn der Graph keinen gezeigt
    hat (TEST-Welle) — das ist ein benannter Fall, kein stiller Ersatz."""
    treffer = _HALT_FP_RE.search(stdout or "")
    return treffer.group(1) if treffer else ""


def _go_halt_fortsetz_zeilen(log, halt_art=None, werte=None, angaben=None) -> list:
    """Die Fortsetz-Angaben eines Halts nach seiner Art — EINE Quelle fuer
    `status` und die Schonfrist-Meldung des Starters (Nachbesserung 3).
    `halt_art` kommt aus `faden_steuere_stand` (Zustand des Fadens, nie aus dem
    Log): "dynamisch" = Antwort-Halt nach der Treue (`--fortsetzen go`, ohne
    Fingerabdruck); "statisch" = geplante Pause (`go:<fp>`); sonst nicht
    bestimmbar — dann stehen beide Wege laut da, kein stiller Standard.
    `werte` (Faden-Werte): am statischen Halt entscheidet der Faden wie im
    Graphen (graph_prototype_w_graph2, Halt-Ausgabe und Fortsetz-Pruefung):
    traegt er keinen erwarteten Fingerabdruck (`erwarteter_plan_fp` fehlt oder
    leer) oder ist es eine TEST-Welle, lehnt der Graph `go:<fp>` ab und
    verlangt nacktes `go`. Sind die Werte gar nicht lesbar (None), ist die
    Lage nicht bestimmbar — dann stehen beide Wege laut da, keine Ratelogik."""
    def fortsetzen(ende):
        return (_fortsetz_befehl(angaben, ende) if angaben is not None
                else "--fortsetzen " + ende)

    zeilen = []
    if angaben is not None and os.name == "nt":
        zeilen.append("Kopierbefehle fuer PowerShell (nicht cmd.exe).")
    if angaben is None:
        zeilen.append("Start-Angaben der Quittung fehlen - Papier-/Lauf-Angaben "
                      "selbst mitgeben.")
    if isinstance(werte, dict) and werte.get("plan_gc_router_urteil"):
        neulauf = (_neulauf_befehl(angaben) if angaben is not None else
                   "--halt-verwerfen --von gegencheck --bis gegencheck")
        # SYS-GRAPH-PFLEGE-01 E7: ueber denselben Anlass haelt auch ein reines
        # Parser-NO-GO ohne jede Begruendung — der Text nennt beide Faelle.
        zeilen.append("Plan-Gegencheck-NO-GO mit Begruendungstext oder ohne "
                      "Begruendung im Befund: der Router urteilt am "
                      "Antwort-Halt; go, wenn er nicht bindet.")
        zeilen.append("Neulauf bei bindendem Einwand: " + neulauf)
        zeilen.append("Bei Detailtiefe-Wunsch ohne falsche Aussage gilt die Fortsetz-Zeile.")
    if halt_art == "dynamisch":
        if isinstance(werte, dict) and werte.get("audit_halt_anlass"):
            # SYS-GRAPH-PFLEGE-01 E2: Halt nach einem belegten Audit-NO-GO
            # (fester Vorrang vor dem Regel-Halt — jüngstes Ereignis).
            return ["Fortsetzen mit " + fortsetzen("bindet")
                    + "  (Einwand bindet: zurueck an den Bauer; nach Gewicht, Halt 5)",
                    "Fortsetzen mit " + fortsetzen("go")
                    + "  (Einwand wird nicht behoben: Gegenposition in die Bilanz; "
                    "nach Gewicht, Halt 5)",
                     "Jede andere Antwort beendet den Lauf benannt."] + zeilen
        if isinstance(werte, dict) and werte.get("beispiel_abnahme_offen"):
            return (["Fortsetzen mit " + fortsetzen("go")]
                    + (["Zurueck mit " + fortsetzen("zurueck")]
                       if werte.get("beispiel_auftrag") else []) + zeilen)
        regel_halt = False
        try:
            marke = _gp().REGEL_HALT_ANLASS
        except Exception:  # noqa: BLE001 — ohne Graph-Datei keine Heuristik
            marke = None
        if marke and log:
            try:
                with open(log, encoding="utf-8", errors="replace") as f:
                    regel_halt = marke in f.read()
            except OSError:
                regel_halt = False
        if regel_halt:
            # SYS-GRAPH-PFLEGE-01 E1 (Runde 4, Hinweis): die Kopierzeile traegt
            # --regel-go bereits als Platzhalter — die erste Fortsetz-Zeile mit
            # nacktem go wuerde den Halt verbrauchen (er endet benannt,
            # 'Hans' Go fehlt').
            return ["Fortsetzen mit " + fortsetzen(
                        "go --regel-go '<JJJJ-MM-TT Hans-Wortlaut>'"),
                    "Platzhalter <JJJJ-MM-TT Hans-Wortlaut> durch Hans' "
                    "echtes Wort ersetzen — nacktes go oeffnet NICHT (ohne "
                    "gueltige Angabe endet der Lauf benannt: 'Halt (4): "
                    "Hans' Go fehlt').",
                    "Bei Loeschung/Schnitt muss der Wortlaut 'Loeschung "
                    "<pfad>' bzw. 'Schnitt <pfad>' enthalten."] + zeilen
        return ["Fortsetzen mit " + fortsetzen("go")] + zeilen
    fp = ""
    if log:
        try:
            with open(log, encoding="utf-8", errors="replace") as f:
                fp = _plan_fp_aus_halt(f.read())
        except OSError:
            fp = ""
    if halt_art == "statisch" and isinstance(werte, dict):
        if _gp()._ist_test_welle(werte.get("welle_id")):
            return ["Fortsetzen mit " + fortsetzen("go"),
                    "An diesem Halt (TEST-Welle) wird kein Fingerabdruck erwartet."] + zeilen
        if not str(werte.get("erwarteter_plan_fp") or "").strip():
            return ["Fortsetzen mit " + fortsetzen("go"),
                    "Der Faden traegt keinen erwarteten Plan-Fingerabdruck; "
                    "`go:<fp>` wuerde abgewiesen."] + zeilen
        if fp:
            return [f"Plan-Fingerabdruck: {fp}", "Fortsetzen mit " + fortsetzen("go:" + fp)] + zeilen
        return ["Fortsetzen mit " + fortsetzen("go:PLAN_FP"),
                "PLAN_FP durch den 64-stelligen Plan-Fingerabdruck aus der Halt-Ausgabe ersetzen.",
                "Der Fingerabdruck steht in der Meldungsdatei des Laufs."] + zeilen
    unbestimmt = ["Halt-Art nicht bestimmbar - Antwort-Halt nach der Treue:",
                  fortsetzen("go"),
                  "Geplante Pause vor dem Bau:",
                  fortsetzen("go:PLAN_FP"),
                  "PLAN_FP durch den 64-stelligen Plan-Fingerabdruck aus der Halt-Ausgabe ersetzen."]
    if fp:
        unbestimmt.append(f"Plan-Fingerabdruck: {fp}")
    return unbestimmt + zeilen


# ---------------------------------------------------------------------------
# Nachbesserung 1: Lauf-Ausgang (M1) und Umgebungs-Abgleich (M2)
# ---------------------------------------------------------------------------
def _ist_steuer_name(name: str) -> bool:
    """Nur Namen der Zulassungsliste UND ohne Geheimnis-Teil. Alles andere wird
    nie weitergegeben (fail-closed, laut beim Aufrufer)."""
    return (name in _STEUER_ENV
            and not any(t in str(name).upper() for t in _VERBOTENE_ENV_TEILE))


def _env_datei_pfad(log_pfad: str) -> str:
    """Parameter-JSON mit den Steuer-Variablen des Laufs — neben dem Log, nicht
    auf der Kommandozeile (dort stehen nie Werte)."""
    return os.path.splitext(log_pfad)[0] + ".env.json"


def _quittung_pfad_zu_log(log_pfad: str) -> str:
    """Die Lauf-Quittung zu einer Meldungsdatei: gleicher Stamm, Endung .json
    (beide entstehen in `_lauf_dateiname`)."""
    return os.path.splitext(log_pfad)[0] + ".json"


_ERSETZ_PAUSE_S = 0.02
"""Pause zwischen zwei Versuchen von `os.replace` bei belegtem Dateischloss.
Wert: 0,02 s fest · Quelle: ⚠ BAUCH (ein Leser haelt eine kleine JSON-Datei
Millisekunden lang; der Warte-Takt der Schonfrist oeffnet die Quittung alle
0,1 s). Konsequenz zu klein: viele wirkungslose Versuche, mehr Log-Zeilen; zu
gross: der Schreiber wartet laenger als noetig."""

_ERSETZ_KAPPE_S = 10.0
"""Gesamtdauer, ueber die `os.replace` bei `PermissionError` wiederholt wird.
Wert: 10 s · Quelle: ⚠ BAUCH, Anlehnung an die 10-s-Sicherheitskappe der
Schonfrist (`_schonfrist_warten_auf_erste_meldung`). Die Schleife endet ueber
das Lebenszeichen „Ersetzen gelang“; die Kappe ist nur die Reissleine gegen
einen dauerhaft offenen Leser (sonst haengt der Starter endlos). Konsequenz:
nach der Kappe kommt derselbe `PermissionError` wie ohne Wiederholung heraus
(laut beim Aufrufer); zu klein: Wackler bleibt bei sehr langsamen Lesern; zu
gross: der Starter haengt laenger an einem festgehaltenen Leser."""


def _schreibe_json_atomar(pfad: str, daten: dict, log=None) -> None:
    """JSON persistent und atomar schreiben (Temp-Datei + `os.replace`): ein
    Leser sieht entweder den alten oder den neuen Stand, nie einen halben.

    Unter Windows scheitert `os.replace` mit `PermissionError` (WinError 5/32),
    solange ein Leser die Zieldatei offen hat. Dann wird nach `_ERSETZ_PAUSE_S`
    erneut versucht, bis es gelingt oder `_ERSETZ_KAPPE_S` erreicht ist; jeder
    Fehlversuch und die Kappe stehen laut in `log` (falls gesetzt). Nach der
    Kappe wird der urspruengliche `PermissionError` weitergereicht. Andere
    `OSError`-Arten werden nicht wiederholt."""
    ordner = os.path.dirname(os.path.abspath(pfad))
    os.makedirs(ordner, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(pfad) + ".", suffix=".tmp",
                               dir=ordner)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        beginn = time.monotonic()
        versuch = 0
        while True:
            versuch += 1
            try:
                os.replace(tmp, pfad)
                break
            except PermissionError as exc:
                if time.monotonic() - beginn >= _ERSETZ_KAPPE_S:
                    if log is not None:
                        print(f"[graph-starter] ⚠ Quittung {pfad}: Kappe "
                              f"{_ERSETZ_KAPPE_S} s erreicht nach {versuch} "
                              f"Versuchen — gebe auf", file=log)
                    raise
                if log is not None:
                    print(f"[graph-starter] ⚠ Quittung {pfad}: Ersetzen gescheitert "
                          f"(Versuch {versuch}, {exc}) — neuer Versuch in "
                          f"{_ERSETZ_PAUSE_S} s", file=log)
                time.sleep(_ERSETZ_PAUSE_S)
        if versuch > 1 and log is not None:
            print(f"[graph-starter] Quittung {pfad}: Ersetzen gelang nach {versuch} "
                  f"Versuch(en), {time.monotonic() - beginn:.2f} s", file=log)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _schreibe_kind_umgebung(log_pfad: str) -> list:
    """M2: die zugelassenen Steuer-Variablen des Aufrufers als Parameter-JSON
    ablegen, damit das Kind sie VOR dem Graph-Import setzen kann. Nur Namen der
    Zulassungsliste; Werte stehen ausschliesslich in dieser Datei (nie in der
    Kommandozeile, nie im Log). Rueckgabe: die uebergebenen Namen."""
    werte = {}
    for name in _STEUER_ENV:
        if not _ist_steuer_name(name):
            raise StartFehler(f"Zulassungsliste nennt {name!r}, das ist ein "
                              f"Geheimnis-Name — solche Werte werden nie "
                              f"weitergereicht (fail-closed).")
        if name in os.environ:
            werte[name] = os.environ[name]
    try:
        _schreibe_json_atomar(_env_datei_pfad(log_pfad), {"env": werte})
    except OSError as exc:
        raise StartFehler(f"Parameter-JSON der Steuer-Variablen nicht schreibbar "
                          f"({_env_datei_pfad(log_pfad)}: {exc}) — der Lauf "
                          f"startet nicht mit stumm fehlender Umgebung.")
    return sorted(werte)


def _quittung_aktualisieren(pfad: str, log, **felder) -> None:
    """Die Lauf-Quittung lesen-erweitern-atomar schreiben. Fehler werden LAUT in
    die Meldungsdatei geschrieben, nie still verschluckt."""
    daten = {}
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
        if not isinstance(daten, dict):
            raise ValueError("kein JSON-Objekt")
    except FileNotFoundError:
        print(f"[graph-starter] ⚠ Lauf-Quittung fehlt ({pfad}) — wird neu "
              f"geschrieben; der Startvermerk ging verloren.", file=log)
    except (OSError, ValueError) as exc:
        print(f"[graph-starter] ⚠ Lauf-Quittung nicht lesbar ({pfad}: {exc}) — "
              f"wird neu geschrieben; frueherer Stand geht verloren.", file=log)
        daten = {}
    daten.update(felder)
    try:
        _schreibe_json_atomar(pfad, daten, log)
    except OSError as exc:
        print(f"[graph-starter] ⚠ Lauf-Quittung nicht schreibbar ({pfad}: {exc}) "
              f"— der Zustand ist dann nur ueber Meldungsdatei/PID pruefbar.",
              file=log)


def _umgebungs_grenze_text(im_log: bool) -> str:
    """Die Umgebungs-Meldung (Log-Zeile bzw. Startmeldung), wahrheitsgemaess je
    Plattform. Windows: WMI-Kind, nur dauerhafte Variablen + Zulassungsliste +
    PATH. POSIX: `Popen` ohne `env` — der Lauf erbt die ganze Umgebung des
    Aufrufers (Verhalten unveraendert, nur der Text stimmt jetzt)."""
    steuer = ", ".join(_STEUER_ENV)
    if os.name != "nt":
        return ("[graph-starter] Umgebungs-Grenze: dieser Lauf erbt die "
                "Umgebung des Aufrufers (POSIX, Start ohne eigene Umgebungs-"
                "Auswahl); die Zulassungsliste (" + steuer + ") wird "
                "zusaetzlich aus der Parameter-Datei gesetzt.")
    if im_log:
        return ("[graph-starter] Umgebungs-Grenze: dieser Lauf erbt nicht die "
                "Sitzungs-Umgebung des Aufrufers — ankommen nur dauerhaft gesetzte "
                "Variablen (Maschinen-/Dienst-Umgebung des WMI-Kindes, nicht die "
                "Sitzungs-Variablen des Aufrufers), die Zulassungsliste ("
                + steuer + ") und der PATH der aufrufenden Sitzung.")
    return ("[graph-starter] Umgebungs-Grenze: ankommen nur dauerhaft gesetzte "
            "Variablen (Maschinen-/Dienst-Umgebung des WMI-Kindes, NICHT die "
            "Sitzungs-Variablen des Aufrufers), die Zulassungsliste ("
            + steuer + ", via Parameter-JSON) und der PATH dieser "
            "Sitzung.")


def _kind_umgebung_uebernehmen(log_pfad: str, log) -> tuple:
    """M2 im Kind: Parameter-JSON lesen, zugelassene Werte VOR dem Graph-Import
    in `os.environ` setzen, die fehlenden gelesenen Namen LAUT nennen (nur
    Namen, nie Werte) und die sechs SDK-Tracing-Schalter entfernen (E6a).
    Rueckgabe: (uebernommen, fehlend)."""
    pfad = _env_datei_pfad(log_pfad)
    uebernommen = []
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
    except FileNotFoundError:
        print(f"[graph-starter] ⚠ Umgebungs-Hinweis: Parameter-JSON fehlt "
              f"({pfad}) — es wurde keine Steuer-Variable uebergeben. Der Lauf "
              f"nutzt nur die geerbte Umgebung.", file=log)
    except (OSError, ValueError) as exc:
        print(f"[graph-starter] ⚠ Umgebungs-Hinweis: Parameter-JSON nicht lesbar "
              f"({pfad}: {exc}) — es wurde keine Steuer-Variable uebernommen.",
              file=log)
    else:
        for name, wert in (daten.get("env") or {}).items():
            if _ist_steuer_name(name):
                os.environ[name] = str(wert)
                uebernommen.append(name)
            else:
                print(f"[graph-starter] ⚠ Umgebungs-Hinweis: Parameter-JSON "
                      f"nennt die nicht zugelassene Variable {name!r} — "
                      f"ignoriert (Werte werden nie uebernommen).", file=log)
        try:
            os.unlink(pfad)
        except OSError as exc:
            print(f"[graph-starter] ⚠ Parameter-JSON {pfad} nicht aufraeumbar "
                  f"({exc}).", file=log)
    if uebernommen:
        print("[graph-starter] Steuer-Variablen aus Parameter-JSON uebernommen "
              f"(nur Namen): {', '.join(sorted(uebernommen))}", file=log)
    # W-LANGFUSE-UMSTIEG-1 E6a: die SDK-Tracing-Schalter aus der geerbten
    # Umgebung entfernen — der Graph soll (mit Hans' Benutzer-Umgebung) seine
    # Laeufe nie direkt an den Anbieter senden, sondern nur ueber den
    # Sammel-Dienst (Stub-Messung E2: 1 Anfrage). Im Log stehen nur NAMEN, nie
    # Werte. Schluessel-Namen bleiben unberuehrt (Sache von `clean_child_env`).
    entfernt = [n for n in _SDK_TRACING_SCHALTER if n in os.environ]
    for name in entfernt:
        os.environ.pop(name, None)
    if entfernt:
        print("[graph-starter] SDK-Tracing-Schalter aus der Umgebung entfernt "
              f"(nur Namen): {', '.join(entfernt)}", file=log)
    fehlt = [n for n in _STEUER_ENV if n not in os.environ]
    if fehlt:
        print("[graph-starter] ⚠ Umgebungs-Hinweis: gelesene Steuer-Variable(n) "
              f"fehlen in der Umgebung dieses Laufs: {', '.join(sorted(fehlt))} "
              f"— es gilt der jeweilige Vorgabewert (nur Namen, keine Werte).",
              file=log)
    return sorted(uebernommen), sorted(fehlt)


def _zeitpunkt_iso(wert):
    """ISO-Zeitstempel robust in ein vergleichbares datetime wandeln (None bei
    fehlendem/unlesbarem Wert)."""
    if not wert:
        return None
    try:
        dt = datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _stand_gehoert_zum_lauf(stand: dict, started_at, obergrenze=None) -> bool:
    """Nur Checkpoints innerhalb der Lebenszeit dieses Laufs werten.

    Der Graph-thread gehoert der Welle, nicht dem Lauf; er traegt keine
    Starter-run_id. Deshalb hier Zeitgrenzen.
    Obere Grenze ist entweder die eigene Endmarke (Nachbesserung 4, Audit R5 A1)
    oder — ohne Endmarke — der Start der naechsten Lauf-Quittung derselben Welle
    (Nachbesserung 5, Audit R6): ein spaeterer Lauf B schreibt in DENSELBEN
    Wellen-Faden, sein Checkpoint gehoert nie zu Lauf A.
    Ohne Endmarke wird nur der Todes-/Abbruchpfad verwendet, nie Go/fertig.
    """
    ts = _zeitpunkt_iso((stand or {}).get("ts"))
    start = _zeitpunkt_iso(started_at)
    if ts is None or start is None:
        return False
    if obergrenze is not None:
        ende = _zeitpunkt_iso(obergrenze)
        return ende is not None and start <= ts <= ende
    return ts >= start


def _schreibfaehige_clis():
    """Die EINE Wahrheit ueber schreibfaehige Bau-CLIs — LIVE aus build.py
    gelesen, nicht hier hartkodiert. Die Aufruf-Vorlage §2.1 nennt
    `SCHREIBFAEHIGE_CLIS` (build.py:181) ausdruecklich als Quelle; so waechst der
    Riegel mit, wenn `SYS-CLAUDE-SCHREIB-01` einen zweiten Zweig freischaltet —
    kein zweites hartkodiertes 'opencode' im Starter."""
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import build  # noqa: E402  (lazy: nur zum Auslesen der einen Konstante)
    return tuple(build.SCHREIBFAEHIGE_CLIS)


def _pk():
    """prozess_kennung lazy laden (nur Start-Beleg und Status brauchen es).
    W-ABBAU-3 E2: vorher `_wl()` auf das frühere Alt-Modul; der Starter ruft das Alt-Modul
    nicht mehr."""
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import prozess_kennung  # noqa: E402
    return prozess_kennung


def _gp():
    """graph_prototype_w_graph2 lazy laden (nur der Status liest den Checkpoint)."""
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import graph_prototype_w_graph2  # noqa: E402
    return graph_prototype_w_graph2


def _tafel():
    """Stations-Tafel (`graph_teile`, SYS-GRAPH-PFLEGE-01): reine Daten, importiert
    nichts — der Starter rechnet den Teil damit, ohne den Graphen zu laden."""
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import graph_teile  # noqa: E402
    return graph_teile


def _modellkarte():
    """Modell-Karte lazy laden (SYS-HELFER-FREIGABE-01 E2: nur die Bau-Freigabe
    braucht sie; der uebrige Starter bleibt ohne diesen Import)."""
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import modellkarte  # noqa: E402
    return modellkarte


class TicketOrdnerFehler(Exception):
    """Der Starter steht nicht in einem Ticket-Ordner (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2)."""


def _ticket_identitaet():
    """(nr, Kennung `ticket-<nr>`) aus dem Zweig des Ordners `REPO_ROOT`.

    Die Regel (Zweig `ticket/<nr>-<kurz>`, Ordnername `<nr>`) steht EINMAL im
    Graphen (`ticket_nr_aus_ordner`), damit Starter und Sicherung (iv) dasselbe
    pruefen. Passt der Ordner nicht: `TicketOrdnerFehler` mit einer Zeile, die
    den Weg in einen Ticket-Ordner nennt."""
    wurzel = os.fspath(REPO_ROOT)
    nr, grund = _gp().ticket_nr_aus_ordner(wurzel)
    if nr is None:
        raise TicketOrdnerFehler(
            f"kein Ticket-Ordner ({grund}). Der Graph laeuft nur im Ticket-Ordner: "
            f"erst `python scripts/orca_ticket.py auf <nr>` (aus einer Manager- oder "
            f"Planer-Sitzung in Orca; der alte Weg ticket_sitzung auf <nr> ist seit E7.11d archiviert), "
            f"dann den Starter dort aufrufen. Nichts gestartet.")
    return nr, f"ticket-{nr}"


def _lebender_lauf(welle_id: str, set_id: str):
    """Starter-Wache: (Quittung, Prozess-Zustand) der juengsten Quittung der
    Kennung, solange ihr Lauf nicht nachweislich vorbei ist; sonst None.

    Dieselbe Einordnung wie `status` (dieselbe Toleranz): `confirmed_same` laeuft,
    `unsafe` ist "nicht sicher" und zaehlt nur mit eigener Endmarke als beendet;
    `dead` gibt den Start frei. Eine eigene Stopp-Marke (`stopp`, vom Befehl
    `stopp` nach nachgewiesenem Tod geschrieben) gibt ebenfalls frei,
    auch bei wiederverwendeter PID. Eine Quittung ohne Prozess-Nummer ist kein
    Beleg fuer einen Lauf."""
    quittung = _lade_quittung(welle_id, set_id, None)
    if not quittung or not quittung.get("pid"):
        return None
    if _eigene_stopp_marke(quittung):
        return None
    ziel = _pk()._marker_target_status(
        quittung.get("pid"), quittung.get("started_at"),
        tolerance_seconds=_STATUS_STARTZEIT_TOLERANZ_S)
    if ziel == "dead" or (ziel == "unsafe" and _eigene_endmarke(quittung)):
        return None
    return quittung, ziel


def _lauf_python(python: str) -> str:
    """Windows: python.exe daneben; POSIX: der angegebene Interpreter selbst.

    W-GRAPH-FENSTER-1 E1: der Lauf ist ein Konsolen-Programm, das mit
    versteckter Konsole startet (`_WMI_SHOW_WINDOW`); seine
    Kinder (`git`, Python, Fremd-CLI) erben diese Konsole und oeffnen kein
    eigenes Fenster. Vorher war es ein Interpreter ganz ohne Konsole — dann
    legte Windows fuer jedes Konsolen-Kind ein eigenes, sichtbares Fenster an.
    Fehlt python.exe: LAUTER Fehler, kein stiller Rueckfall auf pythonw."""
    if os.name != "nt":
        lauf = os.path.abspath(python)
        if not os.path.isfile(lauf):
            raise StartFehler(f"Python-Interpreter fehlt ({lauf})")
        return lauf
    ordner = os.path.dirname(os.path.abspath(python))
    lauf = os.path.join(ordner, "python.exe")
    if not os.path.isfile(lauf):
        raise StartFehler(f"python.exe fehlt ({lauf}) — ohne Konsolen-Interpreter "
                          f"ist kein fensterloser, vom Terminal geloester Start "
                          f"moeglich (kein Rueckfall auf pythonw).")
    return lauf


def _bilder_menge(bild) -> set:
    """Bild-Menge normalisieren: ein Pfad ODER eine uebergebene Menge.

    `_StartProzess` bekommt seit dem Paar-Modell (W-GRAPH-RUNNER-ROT-1 E1) eine
    ausdrueckliche Menge statt eines einzelnen Pfads; ein einzelner Pfad bleibt
    fuer Alt-Aufrufer gueltig."""
    if isinstance(bild, (str, bytes, os.PathLike)):
        return {os.path.normcase(os.path.realpath(os.fspath(bild)))}
    return {os.path.normcase(os.path.realpath(b)) for b in bild}


def _start_bilder(python: str, lauf: str | None = None):
    """Bild-Menge des eigenen Starts: ({Vorbote, Basis-Bild}, ist_paar).

    Ohne `pyvenv.cfg` im venv-Wurzelordner ist der Python ein normaler
    Einzel-Prozess (lokal) — das Paar faellt auf EINE Nummer zusammen. Mit
    Konfiguration kommt das Basis-Bild aus `home` (sonst `executable`) dazu:
    genau zwei Pfade, nie ein fremdes Programm (W-GRAPH-RUNNER-ROT-1 E1)."""
    lauf = lauf or _lauf_python(python)
    menge = {os.path.normcase(os.path.realpath(lauf))}
    cfg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(python))),
                       "pyvenv.cfg")
    if not os.path.isfile(cfg):
        return menge, False
    werte = {}
    try:
        with open(cfg, encoding="utf-8") as f:
            for zeile in f:
                schluessel, trenner, wert = zeile.partition("=")
                if trenner:
                    werte[schluessel.strip().lower()] = wert.strip()
    except OSError as exc:
        raise StartFehler(f"venv-Konfiguration {cfg!r} nicht lesbar ({exc}) — ohne "
                          f"sie ist der echte Lauf-Prozess nicht bestimmbar.")
    basis = None
    if werte.get("home"):
        basis = os.path.join(werte["home"], "python.exe")
    elif werte.get("executable"):
        basis = os.path.join(os.path.dirname(werte["executable"]), "python.exe")
    if not basis or not os.path.isfile(basis):
        raise StartFehler(f"venv-Konfiguration {cfg!r} nennt kein nutzbares "
                          f"Basis-Bild ({basis!r}) — der echte Lauf-Prozess ist "
                          f"damit nicht bestimmbar (kein stiller Einzel-Prozess).")
    menge.add(os.path.normcase(os.path.realpath(basis)))
    return menge, True


def _lauf_kind_finden(pk, vorbote_pid: int, bilder: set, vorbote_filetime: int,
                      ende: float, log_pfad: str = None):
    """(PID, FILETIME-Rohwert der Startzeit) des echten Lauf-Prozesses (Kind des
    Vorboten) innerhalb der vorhandenen Startbeleg-Kappe; None, wenn keins
    erscheint.

    Die Eltern-Beziehung ist der Beleg (kein zweites Zeitfenster); das Kind muss
    eines der zwei erlaubten Bilder tragen und auf dem FILETIME-Rohwert ECHT
    nach dem Vorboten starten. Der Rohwert geht MIT zurueck — das endgueltige
    Handle verlangt ihn gleich (A1, PID-Wiederverwendung). Belegt das Log den
    Start schon, endet die Suche sofort statt die volle Kappe abzufragen. Kein
    Fund -> None (der Aufrufer meldet laut und raet keine Nummer)."""
    while True:
        kind = pk._win_kind_pid(vorbote_pid, bilder, vorbote_filetime)
        if kind is not None:
            return kind
        if log_pfad and os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0:
            return None
        if time.monotonic() > ende:
            return None
        time.sleep(0.1)


#: Die erste eigene Zeile des Laufs nennt die Nummer, die das Kind selbst fuehrt
#: (`os.getpid()`). Nur LESEN, nie als Beleg fuer einen fremden Prozess deuten.
_LAUF_PID_RE = re.compile(r"^\[graph-starter\] Lauf gestartet \(PID (\d+)\)", re.M)


def _lauf_nummer_aus_lauf(log_pfad: str):
    """Die Lauf-Nummer aus dem, was der Lauf SELBST schreibt: `pid` der
    Lauf-Quittung (dort setzt das Kind `os.getpid()`) oder die Startzeile des
    Logs. None, wenn beides sie nicht nennt — dann raet der Aufrufer nicht."""
    nummer = None
    try:
        with open(_quittung_pfad_zu_log(log_pfad), encoding="utf-8") as f:
            daten = json.load(f)
        if isinstance(daten, dict):
            wert = daten.get("pid")
            if isinstance(wert, int) and wert > 0:
                nummer = wert
    except (OSError, ValueError):
        nummer = None
    if nummer is not None:
        return nummer
    try:
        with open(log_pfad, encoding="utf-8", errors="replace") as f:
            treffer = _LAUF_PID_RE.search(f.read())
    except OSError:
        return None
    return int(treffer.group(1)) if treffer else None


def _lauf_nummer_statt_vorbote(log_pfad: str, vorbote_pid: int,
                               befund: str = "") -> int:
    """A2: Belegt das Log den Start, ist die Lauf-Nummer die, die der Lauf selbst
    schreibt — NIE die Vorboten-Nummer. Ist sie dort nicht lesbar, wird LAUT
    abgelehnt statt mit einer geratenen Nummer weiterzulaufen."""
    nummer = _lauf_nummer_aus_lauf(log_pfad)
    if nummer is not None:
        return nummer
    zusatz = f"; {befund}" if befund else ""
    raise StartFehler(
        f"nicht sicher bestimmbar (Vorbote PID {vorbote_pid}: das Log belegt den "
        f"Start, aber weder Quittung noch Log nennen die Nummer des Laufs — kein "
        f"Rueckfall auf die Vorboten-Nummer{zusatz}); Quittung und "
        f"Umgebungsuebergabe bleiben erhalten", aufraeumen=False)


#: Windows-Start ueber WMI `Win32_Process.Create`: der Prozess haengt dann nicht
#: am Terminal, an der Sitzung und an deren Prozessverbund (E1-Ergebnis, Variante B).
#: Parameter kommen aus einer UTF-8-JSON-Datei, nie ueber die Kommandozeile.
#:
#: W-GRAPH-FENSTER-1 E1: Startmarke fuer `Win32_ProcessStartup` — der Lauf
#: (python.exe) bekommt eine versteckte Konsole, die seine Kinder erben.
#: `_WMI_SHOW_WINDOW` = 0 (SW_HIDE) · Quelle: Microsoft Learn
#:   "Win32_ProcessStartup" (ShowWindow = nCmdShow-Wert, STARTUPINFO.wShowWindow).
#: `CreateFlags` wird ABSICHTLICH NICHT gesetzt · Quelle: Messung
#:   2026-10-28 (W-GRAPH-FENSTER-1 Sub-Bericht): CreateFlags = 0x08000000
#:   (CREATE_NO_WINDOW) und auch = 0 -> ReturnValue 21 (ungueltiger Parameter,
#:   kein Start); nur ShowWindow = 0 -> ReturnValue 0. Die WMI-Liste der
#:   CreateFlags fuehrt CREATE_NO_WINDOW nicht auf. Echtprobe E2 bestanden
#:   (2026-10-28): 0 Fenster fuer Lauf und Kinder; der powershell.exe-Start
#:   selbst lag nicht im Messumfang und wird seit #2039 mit CREATE_NO_WINDOW
#:   gestartet (Messung 2026-11-14).
_WMI_SHOW_WINDOW = 0
_WMI_START_PS1 = """\
param([string]$ParamFile)
$ErrorActionPreference = 'Stop'
try {
    $p = Get-Content -LiteralPath $ParamFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $si = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]$p.show_window }
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = [string]$p.commandline; CurrentDirectory = [string]$p.cwd; ProcessStartupInformation = $si }
    Write-Output ('ReturnValue={0} ProcessId={1}' -f $r.ReturnValue, $r.ProcessId)
} catch {
    Write-Output ('FEHLER: ' + $_.Exception.Message)
    exit 1
}
"""
_WMI_ANTWORT_RE = re.compile(r"ReturnValue=(\d+) ProcessId=(\d+)")


class _StartProzess:
    """Eigenen WMI-Prozess am Handle festhalten: kein Kill per wiederverwendeter PID.

    Identitaet = PID + exakte FILETIME + Bild-Menge; Startzeit muss im Zeitfenster
    des WMI-Aufrufs liegen (Vorbote/Einzel-Prozess) oder — beim Paar-Modell
    (W-GRAPH-RUNNER-ROT-1 E1) — ECHT nach der Startzeit des Vorboten (Kind).
    Fuer den gefundenen Kind-Prozess verlangt A1 zusaetzlich den GLEICHEN
    FILETIME-Rohwert wie im Schnappschuss und (soweit die Windows-API ihn beim
    Wieder-Oeffnen hergibt) dieselbe Eltern-Nummer: sonst ist die Nummer
    zwischenzeitlich neu vergeben und wird NICHT anerkannt.
    Vor dem Kill erneut am SELBEN Handle pruefen.
    """

    def __init__(self, pid, bilder, vor_start=None, nach_start=None, *,
                 startzeit_nach=None, startzeit_gleich=None, eltern_pid=None):
        import ctypes
        from ctypes import wintypes as w

        self.c = ctypes
        self.w = w
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, args, result in (
            ("OpenProcess", [w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
            ("CloseHandle", [w.HANDLE], w.BOOL),
            ("WaitForSingleObject", [w.HANDLE, w.DWORD], w.DWORD),
            ("TerminateProcess", [w.HANDLE, w.UINT], w.BOOL),
        ):
            fn = getattr(self.k, name)
            fn.argtypes, fn.restype = args, result
        # E1: ausdrueckliche Bild-MENGE (Vorbote + Basis-Bild) statt eines Pfads.
        self.bilder = _bilder_menge(bilder)
        # PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE
        self.handle = self.k.OpenProcess(0x0001 | 0x1000 | 0x100000, False, pid)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ident = _pk()._win_prozess_identitaet(self.handle)
            if ident is None:
                raise OSError("Prozess-Identitaet nicht lesbar")
            ticks, image = ident
            self.filetime = ticks
            if image not in self.bilder:
                raise OSError("PID/Bild passen nicht zum eigenen WMI-Start")
            if startzeit_gleich is not None:
                # A1: die im Schnappschuss gemessene Startzeit muss AM HANDLE
                # gleich sein — sonst wurde die Nummer zwischenzeitlich neu
                # vergeben (fremder Prozess mit erlaubtem Bild).
                if ticks != startzeit_gleich:
                    raise OSError("Startzeit am Handle weicht von der im "
                                  "Schnappschuss gemessenen ab — PID neu vergeben")
            elif startzeit_nach is not None:
                # Paar-Modell: das Kind muss nach dem Vorboten gestartet sein —
                # Vergleich auf dem FILETIME-Rohwert, Gleichstand zaehlt NICHT.
                if not ticks > startzeit_nach:
                    raise OSError("Startzeit des Lauf-Prozesses liegt nicht nach "
                                  "der Startzeit des Vorboten")
            elif vor_start is not None and nach_start is not None:
                epoch = ticks / 10000000 - 11644473600
                if not (vor_start <= epoch <= nach_start):
                    raise OSError("PID/Startzeit/Bild passen nicht zum eigenen WMI-Start")
            if eltern_pid is not None:
                # A1: Eltern-Nummer beim Wieder-Oeffnen bestaetigen (Windows-API:
                # Prozessliste; das Feld bleibt auch nach dem Eltern-Ende stehen).
                eltern = _pk()._win_eltern_pid(pid)
                if eltern is None:
                    raise OSError("Eltern-Nummer am wieder geoeffneten Prozess "
                                  "nicht bestimmbar")
                if eltern != eltern_pid:
                    raise OSError(f"Eltern-Nummer passt nicht (erwartet "
                                  f"{eltern_pid}, gelesen {eltern})")
            self.identitaet = (ticks, image)
        except BaseException:
            self.close()
            raise

    def _identitaet(self):
        """Identitaet am offenen Handle — EINE ctypes-Umsetzung (prozess_kennung)."""
        ident = _pk()._win_prozess_identitaet(self.handle)
        if ident is None:
            raise OSError("Prozess-Identitaet nicht lesbar")
        return ident

    def beendet(self, warte_ms=0):
        ergebnis = self.k.WaitForSingleObject(self.handle, warte_ms)
        if ergebnis == 0:                 # WAIT_OBJECT_0: Tod am eigenen Handle
            return True
        if ergebnis == 258:               # WAIT_TIMEOUT: noch nicht beendet
            return False
        raise self.c.WinError(self.c.get_last_error())

    def beenden(self):
        if self.beendet():
            return
        if self._identitaet() != self.identitaet:
            raise OSError("Prozessidentitaet vor Beenden veraendert")
        if not self.k.TerminateProcess(self.handle, 1):
            if not self.beendet():
                raise self.c.WinError(self.c.get_last_error())
        # Wert: 5000 ms · Quelle: Sicherheitskappe fuer asynchrones Windows-
        # TerminateProcess, keine Messung · Konsequenz: ohne signalisiertes
        # Prozesshandle danach KEIN Raeumen, sondern laut unbestimmbar.
        if not self.beendet(5000):
            raise OSError("Tod nach 5000 ms nicht nachweisbar")

    def close(self):
        self.k.CloseHandle(self.handle)


def _beende_gruppe(prozess):
    """POSIX (W5 L8): den ganzen Prozess-Baum beenden. Das Kind laeuft in eigener Sitzung
    (`start_new_session`, Gruppe == PID); `prozess.kill()` liesse seine Unterprozesse stehen.
    Nur solange das Kind nicht eingesammelt ist (sonst koennte die PID neu vergeben sein)."""
    if prozess.poll() is None:
        try:
            os.killpg(prozess.pid, getattr(signal, "SIGKILL", 9))
        except ProcessLookupError:
            pass                    # Gruppe schon weg: nichts zu beenden
    prozess.wait()


def _starte_lauf_posix(cmd, python: str, log_pfad: str) -> LaufStart:
    """Eigene POSIX-Sitzung; Startbeleg und Schonfrist wie beim Windows-Start.

    Startbeleg-Kappe: bestehende _START_BELEG_KAPPE_S des Windows-Zweigs
    (20 s, Sicherheitskappe, keine Messung); ohne Beleg wird das eigene Kind
    beendet und eingesammelt. Danach die bestehende Schonfrist-Logik.
    """
    lauf_exe = _lauf_python(python)
    os.makedirs(os.path.dirname(log_pfad), exist_ok=True)
    _schreibe_kind_umgebung(log_pfad)
    try:
        prozess = subprocess.Popen(
            [lauf_exe, os.path.abspath(__file__), _LAUF_INTERN, log_pfad]
            + [str(c) for c in cmd],
            cwd=os.path.dirname(_SCRIPTS_DIR), start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise StartFehler(f"POSIX-Start fehlgeschlagen ({type(exc).__name__}: {exc})") from exc
    try:
        ende = time.monotonic() + _START_BELEG_KAPPE_S
        while not (os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0):
            if prozess.poll() is not None:
                if os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0:
                    raise StartFehler(
                        f"nicht sicher bestimmbar (PID {prozess.pid}: Startbeleg kam im "
                        "Wettlauf nach dem Todesnachweis); Quittung und "
                        "Umgebungsuebergabe bleiben erhalten", aufraeumen=False)
                raise StartFehler(f"Startprozess beendet: PID {prozess.pid}, Tod am eigenen "
                                  f"Popen-Kind nachgewiesen; Log {log_pfad} leer")
            if time.monotonic() > ende:
                _beende_gruppe(prozess)
                if os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0:
                    raise StartFehler(
                        f"nicht sicher bestimmbar (PID {prozess.pid}: Startbeleg kam im "
                        "Wettlauf nach dem Todesnachweis); Quittung und "
                        "Umgebungsuebergabe bleiben erhalten", aufraeumen=False)
                raise StartFehler(f"Startprozess beendet: PID {prozess.pid}, Tod am eigenen "
                                  f"Popen-Kind nachgewiesen; Startbeleg blieb "
                                  f"{_START_BELEG_KAPPE_S:g} s aus")
            time.sleep(0.1)
        gestorben = _schonfrist_warten_auf_erste_meldung(log_pfad, prozess.pid, prozess)
        echte_startzeit = _pk()._pid_start_time_iso(prozess.pid)
        if echte_startzeit is None:
            print("[graph-starter] ⚠ OS-Startzeit nicht ermittelbar — Startmeldung trägt "
                  "die Python-Uhr; status kann dann „nicht sicher bestimmbar“ melden.",
                  file=sys.stderr, flush=True)
        return LaufStart(prozess.pid,
                         echte_startzeit or datetime.now(timezone.utc).isoformat(),
                         gestorben)
    except OSError as exc:
        try:
            _beende_gruppe(prozess)
        except OSError as ende_exc:
            raise StartFehler(f"nicht sicher bestimmbar (PID {prozess.pid}: {exc}; "
                              f"Beenden/Einsammeln fehlgeschlagen: {ende_exc}); "
                              "Quittung bleibt erhalten", aufraeumen=False) from exc
        # Trotz Todesnachweis bleiben Belege bei einem Lesefehler erhalten:
        # ihr Inhalt (und damit ein moeglicher Start) ist nicht sicher lesbar.
        raise StartFehler(f"POSIX-Startpruefung fehlgeschlagen (PID {prozess.pid}: {exc}); "
                          "Kind beendet und eingesammelt; Quittung bleibt erhalten",
                          aufraeumen=False) from exc


def _starte_lauf(cmd, python: str, log_pfad: str) -> LaufStart:
    """Den Graph-Lauf VOM TERMINAL GELOEST starten und den Startbeleg abwarten.
    EINZIGE Prozess-Naht des Starters. `cmd[0]` ist der Graph-Skriptpfad. Rueckgabe
    erst, wenn der Lauf nachweislich laeuft (Meldungsdatei nichtleer); sonst
    `StartFehler` mit ausdruecklicher Raeum-Erlaubnis nur vor Start oder nach
    Todesnachweis — nie ein stilles "gestartet". Arbeitsordner ist das Repo
    dieses Starters, unabhaengig vom Aufrufer-CWD (Fund A)."""
    if os.name != "nt":
        return _starte_lauf_posix(cmd, python, log_pfad)
    lauf_exe = _lauf_python(python)
    # E1: Bild-Menge und Paar-Erkennung VOR dem Start (eine venv-Konfiguration
    # ist die Weiche; ohne sie ist das Paar ein Prozess — lokal unveraendert).
    bilder, ist_paar = _start_bilder(python, lauf_exe)
    os.makedirs(os.path.dirname(log_pfad), exist_ok=True)
    # M2: Steuer-Variablen VOR dem Start als Parameter-JSON ablegen; das Kind
    # setzt sie vor dem Graph-Import. Kein Wert auf der Kommandozeile.
    _schreibe_kind_umgebung(log_pfad)
    kommandozeile = subprocess.list2cmdline(
        [lauf_exe, os.path.abspath(__file__), _LAUF_INTERN, log_pfad] + [str(c) for c in cmd])
    with tempfile.TemporaryDirectory(prefix="ks_start_") as tmp:
        ps1 = os.path.join(tmp, "start.ps1")
        param = os.path.join(tmp, "param.json")
        with open(ps1, "w", encoding="utf-8-sig") as f:
            f.write(_WMI_START_PS1)
        with open(param, "w", encoding="utf-8") as f:
            json.dump({"commandline": kommandozeile,
                       "cwd": os.path.dirname(_SCRIPTS_DIR),
                       "show_window": _WMI_SHOW_WINDOW}, f)
        vor_start = time.time()
        try:
            # Nur unter os.name == "nt" erreichbar (posix kehrt oben zurueck).
            # creationflags = CREATE_NO_WINDOW (0x08000000) · Quelle: Messung #2039
            # 2026-11-14, plan/_runtime/2039_fenster_messung.md · Konsequenz: kein
            # Konsolenfenster fuer den Start-Helfer, auch wenn der Aufrufer keine
            # Konsole hat; die Ausgabe kommt weiter per capture_output.
            r = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                 "Bypass", "-File", ps1, param],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise StartFehler(f"WMI-Start nicht sicher bestimmbar ({type(exc).__name__}: {exc}); "
                              "Quittung bleibt erhalten", aufraeumen=False)
        nach_start = time.time()
    treffer = _WMI_ANTWORT_RE.search(r.stdout or "")
    if r.returncode != 0 or not treffer or treffer.group(1) != "0":
        raise StartFehler("WMI-Start fehlgeschlagen (Exit %s): %s %s" % (
            r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()),
            aufraeumen=bool(treffer and treffer.group(1) != "0"))
    pid = int(treffer.group(2))          # WMI-Nummer: Vorbote ODER Einzel-Prozess
    pk = _pk()
    prozess = None                       # Handle des festgehaltenen LAUFS
    vorbote = None                       # beim Paar: Handle des Vorboten
    lauf_pid = pid
    ende = time.monotonic() + _START_BELEG_KAPPE_S
    try:
        try:
            vorbote = _StartProzess(pid, bilder, vor_start, nach_start)
        except OSError as exc:
            # Ein sehr kurzer Lauf kann bereits fertig sein. Bei vorhandenem
            # Log bleibt der normale Schonfrist-/Statuspfad zustaendig — die
            # Lauf-Nummer kommt dann aus dem Lauf selbst (A2), nie aus der
            # Vorboten-Nummer.
            if not (os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0):
                raise StartFehler(f"nicht sicher bestimmbar (PID {pid}: {exc}); "
                                  "Quittung und Umgebungsuebergabe bleiben erhalten",
                                  aufraeumen=False)
            if ist_paar:
                lauf_pid = _lauf_nummer_statt_vorbote(log_pfad, pid, f"PID {pid}: {exc}")
        if vorbote is not None:
            if ist_paar:
                # E1 Paar-Modell: der echte Lauf ist das Kind des Vorboten.
                # Festgehalten wird DESSEN Nummer (die auch Quittung und
                # Reservierung tragen) — nie die des Vorboten. Die im
                # Schnappschuss gemessene Startzeit geht mit (A1).
                vorbote_ft = vorbote.filetime
                gefunden = _lauf_kind_finden(pk, pid, bilder, vorbote_ft, ende,
                                             log_pfad)
                if gefunden is None:
                    if not (os.path.isfile(log_pfad)
                            and os.path.getsize(log_pfad) > 0):
                        raise StartFehler(
                            f"nicht sicher bestimmbar (Vorbote PID {pid}: kein "
                            f"Lauf-Prozess mit eigenem Bild innerhalb der "
                            f"Startbeleg-Kappe von {_START_BELEG_KAPPE_S:g} s "
                            f"gefunden — kein Rueckfall auf die Vorboten-Nummer); "
                            f"Quittung und Umgebungsuebergabe bleiben erhalten",
                            aufraeumen=False)
                    # Kurzer Lauf: das Kind ist schon weg, das Log belegt den
                    # Start -> Nummer aus dem, was der Lauf selbst schrieb
                    # (Plan E1.5; A2: nie die Vorboten-Nummer).
                    lauf_pid = _lauf_nummer_statt_vorbote(log_pfad, pid)
                else:
                    kind_pid, kind_ft = gefunden
                    lauf_pid = kind_pid
                    try:
                        prozess = _StartProzess(kind_pid, bilder,
                                                startzeit_nach=vorbote_ft,
                                                startzeit_gleich=kind_ft,
                                                eltern_pid=pid)
                    except OSError as exc:
                        # A1: weicht die Identitaet am endgueltigen Handle ab,
                        # wird NICHTS anerkannt und NICHTS beendet. Belegt das
                        # Log den Start, traegt die Lauf-Nummer das Kind selbst.
                        if not (os.path.isfile(log_pfad)
                                and os.path.getsize(log_pfad) > 0):
                            raise StartFehler(
                                f"nicht sicher bestimmbar (PID {kind_pid}: {exc}); "
                                f"Quittung und Umgebungsuebergabe bleiben erhalten",
                                aufraeumen=False)
                        lauf_pid = _lauf_nummer_statt_vorbote(
                            log_pfad, kind_pid, f"PID {kind_pid}: {exc}")
            else:
                # Ohne venv-Konfiguration faellt das Paar auf EINE Nummer
                # zusammen: der WMI-Prozess ist der Lauf selbst.
                prozess = vorbote
                vorbote = None
        while True:
            if os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0:
                break
            if prozess is not None and prozess.beendet():
                # Nachbesserung 5 (Audit R6 opus, Wettlauf): zwischen dem
                # Log-Blick oben und dem Todesnachweis kann das Kind seine erste
                # Meldung geschrieben haben. Ein nichtleeres Log ist echter
                # Startbeleg — dann NICHT raeumen, sondern laut unbestimmbar.
                if os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0:
                    raise StartFehler(
                        f"nicht sicher bestimmbar (PID {lauf_pid}: Prozess beendet, aber "
                        f"das Log {log_pfad} hat inzwischen Inhalt — der Startbeleg "
                        f"kam im Wettlauf nach dem Todesnachweis); Quittung und "
                        f"Umgebungsuebergabe bleiben erhalten", aufraeumen=False)
                raise StartFehler(f"Startprozess beendet: PID {lauf_pid}, Tod am eigenen "
                                  f"Prozesshandle nachgewiesen; Log {log_pfad} leer")
            if time.monotonic() > ende:
                if prozess is None:
                    raise StartFehler(
                        f"nicht sicher bestimmbar (PID {lauf_pid}: kein Prozesshandle "
                        f"fuer den Lauf; Startbeleg blieb {_START_BELEG_KAPPE_S:g} s "
                        f"aus); Quittung und Umgebungsuebergabe bleiben erhalten",
                        aufraeumen=False)
                try:
                    prozess.beenden()
                except OSError as exc:
                    raise StartFehler(f"nicht sicher bestimmbar (PID {lauf_pid}: {exc}); "
                                      "Quittung und Umgebungsuebergabe bleiben erhalten",
                                      aufraeumen=False)
                if os.path.isfile(log_pfad) and os.path.getsize(log_pfad) > 0:
                    raise StartFehler(
                        f"nicht sicher bestimmbar (PID {lauf_pid}: Prozess beendet, aber "
                        f"das Log {log_pfad} hat inzwischen Inhalt — der Startbeleg "
                        f"kam im Wettlauf nach dem Todesnachweis); Quittung und "
                        f"Umgebungsuebergabe bleiben erhalten", aufraeumen=False)
                raise StartFehler(f"Startprozess beendet: PID {lauf_pid}, Identitaet "
                                  f"geprueft und Tod am Prozesshandle nachgewiesen; "
                                  f"Startbeleg blieb {_START_BELEG_KAPPE_S:g} s aus")
            time.sleep(0.1)
    except OSError as exc:
        raise StartFehler(f"nicht sicher bestimmbar (PID {lauf_pid}: {exc}); Quittung bleibt",
                          aufraeumen=False)
    finally:
        if prozess is not None:
            prozess.close()
        if vorbote is not None:
            vorbote.close()
    # Schonfrist (kein Fehlerfall): die erste Meldung des Graphen soll beim Rueckgabe-
    # Zeitpunkt schon lesbar sein. Bleibt sie aus, belegt die Startzeile den Start
    # trotzdem. Wert: 10 s · Quelle: Sicherheitskappe, keine Messung · Konsequenz:
    # Rueckgabe spaetestens dann, auch ohne erste Graph-Meldung.
    # Nachbesserung 2/3 (Audit R2/R3, opus): endet der Prozess IN DIESER Schonfrist
    # — auch nach seiner ersten Log-Zeile —, meldet der Starter das LAUT statt
    # "🟢 Lauf gestartet" — Log-Pfad und Endmarke (aus der Quittung des Laufs).
    gestorben = _schonfrist_warten_auf_erste_meldung(log_pfad, lauf_pid)
    echte_startzeit = pk._pid_start_time_iso(lauf_pid)
    return LaufStart(lauf_pid,
                     echte_startzeit or datetime.now(timezone.utc).isoformat(),
                     gestorben)


def _schonfrist_warten_auf_erste_meldung(log_pfad: str, pid: int, prozess=None) -> bool:
    """Die 10-s-Schonfrist (Wert am Loop oben kommentiert): der Prozess gilt als
    erreichbar, wenn die Meldungsdatei über ihren Stand beim Eintritt
    HINAUS wächst (erste Graph-Meldung). Rueckgabe True, wenn der Lauf in der
    Schonfrist nachweislich ENDETE: eigene Endmarke in der Quittung ODER
    `_pid_alive` == False. Ein nicht ermittelbarer Lebend-Check ist ehrlich kein
    Tod (fail-safe).

    Nachbesserung 3 (Audit R3, opus): Das Log-Wachstum beendet nur das WARTEN,
    nicht die Pruefung. Nach der Schleife — gleich aus welchem Grund sie endete —
    werden Endmarke und Prozess noch einmal geprueft. Sonst schreibt ein Graph
    seine argparse-/Vorflug-Fehlerzeile, stirbt danach und der Starter meldet
    "🟢 gestartet". Grenze (laut, kein Versprechen): stirbt der Graph erst NACH
    dieser letzten Pruefung, sieht das nur `status`."""
    pk = _pk()

    def _lebt():
        # POSIX (W5 L8): am eigenen Popen-Kind `poll()` -- ein Zombie ist fuer
        # `_pid_alive` lebend, `poll()` sammelt ihn ein und sagt "tot".
        if prozess is not None:
            return prozess.poll() is None
        return pk._pid_alive(pid)

    quittung_pfad = _quittung_pfad_zu_log(log_pfad)
    kopf = os.path.getsize(log_pfad)
    ende = time.time() + 10.0
    while os.path.getsize(log_pfad) <= kopf and time.time() < ende:
        if _endmarke_lesen(quittung_pfad) is not None:
            return True
        lebend = _lebt()
        if lebend is False:
            return True
        if lebend is None:
            break                       # unsicher: nur noch die Endmarke zaehlt
        time.sleep(0.1)
    if _endmarke_lesen(quittung_pfad) is not None:
        return True
    return _lebt() is False


def _endmarke_lesen(quittung_pfad: str):
    """Die Endmarke einer beendeten Quittung lesen — fuer die laute Schonfrist-/
    Meldung (Nachbesserung 2). None, wenn die Quittung fehlt/unlesbar/ohne End-
    marke ist: dann war es kein reguläres Ende und die Meldung sagt genau das."""
    try:
        with open(quittung_pfad, encoding="utf-8") as f:
            q = json.load(f)
    except (OSError, ValueError):
        return None
    return q.get("ende") if isinstance(q, dict) else None


def _eigene_startzeit() -> str:
    """Startzeit des eigenen Prozesses fuer die Quittung (W-GRAPH-STATUS-PID-1 E1).

    Die echte OS-Startzeit (`prozess_kennung._pid_start_time_iso`), damit `status`
    sie eng mit demselben Wert vergleichen kann. Nur wenn das Betriebssystem sie
    nicht liefert: Python-Uhr, LAUT im Log (Vorbild `cmd_set_run_marker`, Fix 8) —
    `status` meldet dann "nicht sicher bestimmbar" statt "laeuft" (fail-safe)."""
    echt = _pk()._pid_start_time_iso(os.getpid())
    if echt is not None:
        return echt
    print("[graph-starter] ⚠ OS-Startzeit nicht ermittelbar — Quittung trägt die "
          "Python-Uhr; status kann dann „nicht sicher bestimmbar“ melden.", flush=True)
    return datetime.now(timezone.utc).isoformat()


def _ticket_nr_des_laufs(graph_argumente, quittung_kennung):
    """`<nr>` einer Kennung `ticket-<nr>`, sonst None. Quelle: `--welle-id` in den
    Graph-Argumenten, ersatzweise die Quittung."""
    kennung = quittung_kennung
    if "--welle-id" in graph_argumente:
        stelle = graph_argumente.index("--welle-id") + 1
        if stelle < len(graph_argumente):
            kennung = graph_argumente[stelle]
    treffer = re.fullmatch(r"ticket-(\d+)", str(kennung or ""))
    return treffer.group(1) if treffer else None


def _wert_nach_schalter(graph_argumente, schalter):
    """Wert hinter `schalter` in den Graph-Argumenten oder None."""
    if schalter in graph_argumente:
        stelle = graph_argumente.index(schalter) + 1
        if stelle < len(graph_argumente):
            return graph_argumente[stelle]
    return None


def _teil_angaben_aus_argumenten(graph_argumente) -> dict:
    """Mitgaben-Felder der Tafel -> Schalter-Name, wenn der Schalter in den
    Graph-Argumenten steht (sonst None). Die Plan-Dokumente heissen im Graphen
    `--plan-docs` bzw. `--plan-docs-from`."""
    angaben = {}
    for felder in _tafel().MITGABE.values():
        for feld, schalter in felder:
            if feld == "plan_doc":
                da = ("--plan-docs" in graph_argumente
                      or "--plan-docs-from" in graph_argumente)
            else:
                da = schalter in graph_argumente
            angaben[feld] = schalter if da else None
    for feld, schalter in _tafel().PLAN_MODELL_MITGABE:
        angaben[feld] = _wert_nach_schalter(graph_argumente, schalter)
    angaben["build_model"] = _wert_nach_schalter(graph_argumente, "--build-model")
    return angaben


def _teil_aus_faden(db, welle):
    """Der Teil aus dem Faden (Feld `teil`) ueber denselben Leseweg wie `status`
    (`faden_steuere_stand`), oder None: kein Faden, nicht lesbar, kein Teil
    (dann gilt der Voll-Lauf wie heute)."""
    try:
        steuere = _gp().faden_steuere_stand(db, welle)
    except Exception:  # noqa: BLE001 — nicht lesbar = kein Teil, nie raten
        return None
    if steuere.get("fehler") or not steuere.get("vorhanden"):
        return None
    teil = (steuere.get("werte") or {}).get("teil")
    if isinstance(teil, dict) and teil.get("von") and teil.get("bis"):
        return teil
    return None


def _teil_aufloesen(teil_faden, angaben=None, *, bauwahl_ausstehend=False):
    """Tafel-Aufloesung des Teils aus dem Faden. Ob `plan` lief, steht im Faden
    (`laeuft`); ohne `angaben` sind die Mitgaben als gegeben angenommen (nur
    Form fuer die Lauf-Zeile), die Pflicht prueft der Starter vor dem Lauf."""
    tafel = _tafel()
    if angaben is None:
        angaben = {feld: "faden" for felder in tafel.MITGABE.values()
                   for feld, _s in felder}
    angaben = dict(angaben)
    angaben["plan_auftrag"] = "faden" if "plan" in (teil_faden.get("laeuft") or ()) else None
    return tafel.teil_pruefen(teil_faden["von"], teil_faden["bis"], angaben,
                              bauwahl_ausstehend=bauwahl_ausstehend)


def _teil_des_laufs(graph_argumente, quittung=None):
    """Der gewaehlte Teil laut Tafel (`teil_pruefen`) aus den Graph-Argumenten
    oder None im Voll-Lauf. `--vorfeld-tor aus` ist Kurzform fuer `--von bau`.
    Der Starter laedt den Graphen dafuer nicht. Nicht aufloesbar -> None."""
    von = _wert_nach_schalter(graph_argumente, "--von")
    bis = _wert_nach_schalter(graph_argumente, "--bis")
    if "--fortsetzen" in graph_argumente:
        # Der Teil steht im Faden (das Fortsetzen nimmt kein --von/--bis).
        welle = _wert_nach_schalter(graph_argumente, "--welle-id")
        db = (_wert_nach_schalter(graph_argumente, "--checkpoint-db")
              or (quittung or {}).get("checkpoint_db"))
        faden = _teil_aus_faden(db, welle) if welle else None
        if faden is None:
            return None
        try:
            return _teil_aufloesen(faden)
        except _tafel().TeilFehler:
            return None
    if (von is None and bis is None
            and _wert_nach_schalter(graph_argumente, "--vorfeld-tor") == "aus"):
        von = "bau"
    if von is None and bis is None:
        return None
    tafel = _tafel()
    try:
        return tafel.teil_pruefen(
            von, bis, _teil_angaben_aus_argumenten(graph_argumente))
    except tafel.TeilFehler:
        return None


#: Zeile, die der Graph bei einem Hinweis-Teil-Ende (SYS-EINWAND-TRIAGE-01 W2-1)
#: ins Lauf-Log druckt (graph_prototype_w_graph2.py, main()); der Starter liest sie.
_HINWEIS_TEILENDE_MARKE = "✅ Teil fertig — Ende vor abschluss_node"


def _hinweis_teilende_im_log(log_pfad) -> bool:
    """True, wenn das Lauf-Log die Marke des Hinweis-Teil-Endes trägt."""
    try:
        with open(log_pfad, encoding="utf-8", errors="replace") as f:
            return _HINWEIS_TEILENDE_MARKE in f.read()
    except OSError:
        return False


#: Zeilen, die der Graph (graph_prototype_w_graph2.py, `LAUF_ZUSATZ_MARKE`) ins
#: Lauf-Log druckt: `[LAUF-ZUSATZ] halt=<Nummer|Anlass>` und
#: `[LAUF-ZUSATZ] lande_exit=<N>`. Log-Marker wie `_HINWEIS_TEILENDE_MARKE`: der
#: Graph laeuft im selben Prozess, das Log ist der vorhandene Weg (SYS-GRAPH-PFLEGE-01 E6).
_LAUF_ZUSATZ = re.compile(r"^\[LAUF-ZUSATZ\] (halt|lande_exit|unter_schwelle|plan_modell_keins)=(.*?)\s*$", re.M)


def _lauf_zusatz_im_log(log_pfad, log=None) -> dict:
    """{'halt': Nummer|Anlass, 'lande_exit': int} aus dem Lauf-Log; jeweils der
    letzte Marker. Fehlt ein Feld, fehlt der Schluessel. Ist das Log nicht lesbar,
    steht das laut in `log` (stderr, wenn keins gegeben): Halt-Grund und Lande-Exit
    fehlen dann am Ticket, und das ist sichtbar."""
    try:
        with open(log_pfad, encoding="utf-8", errors="replace") as f:
            gefunden = _LAUF_ZUSATZ.findall(f.read())
    except OSError as exc:
        print(f"[graph-starter] Lauf-Zusatz (Halt-Grund, Lande-Exit) fehlt: Lauf-Log "
              f"{log_pfad} nicht lesbar: {exc}", file=log or sys.stderr, flush=True)
        return {}
    zusatz = {}
    for name, wert in gefunden:
        if name == "plan_modell_keins":
            try:
                grund = json.loads(wert)
                if not isinstance(grund, str) or not grund.strip():
                    raise ValueError("Grund im Wortlaut fehlt")
                zusatz[name] = grund
            except (ValueError, TypeError) as exc:
                print(f"[graph-starter] Plan-Modell-Grund nicht lesbar: {exc}",
                      file=log or sys.stderr, flush=True)
        elif name == "unter_schwelle":
            try:
                eintraege = json.loads(wert)
                if not isinstance(eintraege, list) or not all(
                        isinstance(e, dict) and all(isinstance(e.get(k), str)
                                                  for k in ("einwand", "klasse", "grund"))
                        for e in eintraege):
                    raise ValueError("erwartet Einwand/Klasse/Grund-Liste")
                zusatz[name] = eintraege
            except (ValueError, TypeError) as exc:
                print(f"[graph-starter] Unter-Schwelle-Bilanz nicht lesbar: {exc}",
                      file=log or sys.stderr, flush=True)
        elif name == "lande_exit":
            try:
                zusatz[name] = int(wert)
            except ValueError:
                print(f"[graph-starter] Lauf-Zusatz lande_exit={wert!r} nicht als "
                      f"Ganzzahl lesbar: Lande-Exit fehlt in der Lauf-Zeile.",
                      file=log or sys.stderr, flush=True)
        elif wert:
            zusatz[name] = wert
    return zusatz


def _lauf_zeile_schreiben(nr, lauf_id, code, log, teil=None,
                          hinweis_teilende=False, zusatz=None) -> None:
    """Lauf-Zeile am Ticket: `Graph-Lauf <Lauf-ID>: gelandet | Halt | Fehlerende`.

    Bei gewaehltem Teil (`teil`, Rueckgabe von `_teil_des_laufs`) haengt sie
    ` · von <a> bis <b> · ausgelassen: …` an; Exit 0 ohne Landung (`bis` vor
    `landung`) heisst `Teil fertig`.

    Fall `hinweis_teilende` (Exit 0, Graph endete nach der Pruefung vor
    `abschluss_node`, WFB-AUDIT-00): `Teil fertig` und der Zusatz
    ` · Ende vor abschluss_node (Prüf-Bericht nicht lesbar)`, auch hinter dem
    Teil-Text bei `--von` ohne `--bis`.

    E6 (#2225, `zusatz` aus `_lauf_zusatz_im_log`): Lande-Exit 4 bei Exit 0 heisst
    `gelandet, Nachzug offen`; Lande-Exit 3 `sonstiger Halt`; Exit 1 bleibt
    `Fehlerende` (der Halt-Anlass ist nur Zusatz). Angehaengt: ` · Halt (N)` bzw. ` · Halt: <Anlass>` und
    ` · landen Exit N` (auch bei 0). Ohne Zusatz bleibt die Zeile unveraendert.

    Sie ist die Zaehlquelle, weil die Faeden mit dem Ticket-Ordner verschwinden.
    Geschrieben wird nur aus dem Ordner dieses Tickets: `gh` waehlt das Repository
    nach dem Arbeitsordner, und ein Kommentar an ein fremdes Ticket ist eine
    Nachricht nach aussen. Jedes Scheitern steht im Log, der Exit des Laufs bleibt."""
    wort = {0: "gelandet", 2: "Halt"}.get(code, "Fehlerende")
    zusatz = zusatz or {}
    lande_exit = zusatz.get("lande_exit")
    halt = zusatz.get("halt")
    if code == 0 and lande_exit == 4:
        wort = "gelandet, Nachzug offen"
    elif code != 0 and lande_exit == 3:
        wort = "sonstiger Halt"
    felder = ""
    if halt:
        felder += f" · Halt ({halt})" if halt.isdigit() else f" · Halt: {halt}"
    if lande_exit is not None:
        felder += f" · landen Exit {lande_exit}"
    if "plan_modell_keins" in zusatz:
        felder += " · plan-modell keins: " + zusatz["plan_modell_keins"]
    try:
        if code == 0 and hinweis_teilende:
            wort = "Teil fertig"
        text = f"Graph-Lauf {lauf_id}: {wort}"
        if teil:
            if code == 0 and teil["bis"] != _tafel().VORGABE_BIS:
                wort = "Teil fertig"
            text = (f"Graph-Lauf {lauf_id}: {wort} · von {teil['von']} bis "
                    f"{teil['bis']} · ausgelassen: {teil['ausgelassen_text']}")
        if hinweis_teilende and code == 0:
            text += " · Ende vor abschluss_node (Prüf-Bericht nicht lesbar)"
        text += felder
        for eintrag in zusatz.get("unter_schwelle", []):
            text += "\nEinwand · {einwand} · {klasse} · {grund}".format(**eintrag)
        try:
            ordner_nr, _kennung = _ticket_identitaet()
        except TicketOrdnerFehler:
            ordner_nr = None
        if ordner_nr != nr:
            print(f"[graph-starter] keine Lauf-Zeile: Kennung ticket-{nr} passt nicht "
                  f"zum Ordner {REPO_ROOT}.", file=log, flush=True)
            return
        if _SCRIPTS_DIR not in sys.path:
            sys.path.insert(0, _SCRIPTS_DIR)
        import absender_vormerkung
        import ticket_sitzung  # noqa: E402  (nur Aufruf; Datei unveraendert)
        ticket_sitzung._gh("issue", "comment", nr, "--body", absender_vormerkung.mit_sitzungsmarke(text))
    except (SystemExit, Exception) as exc:  # noqa: BLE001 — darf den Exit nie aendern
        print(f"[graph-starter] ⚠ gh: Lauf-Zeile an Ticket {nr} fehlgeschlagen: {exc}",
              file=log, flush=True)


def _lauf_intern(argv) -> int:
    """Interner Lauf-Modus (vom Starter per WMI losgeloest gestartet): oeffnet als
    Allererstes die Meldungsdatei fuer stdout/stderr, setzt dann die vom Starter
    uebergebene Steuer-Umgebung (M2: Parameter-JSON, vor dem Graph-Import),
    vermerkt PID + Startzeit in der Lauf-Quittung und fuehrt den Graphen im
    SELBEN Prozess aus (damit die Prozess-Nummer des Graphen = Quittungs-PID ist).
    Beim Ende — auch bei Ausnahme — schreibt er die Endmarke (run_id, Exit-Code,
    Zeitpunkt) atomar in die Quittung (M1: der Lauf haelt seinen eigenen Ausgang
    fest, damit `status` keinen fremden Checkpoint als eigenen Ausgang wertet).
    Direkt danach steht bei einem Ticket-Lauf die Lauf-Zeile am Ticket; das ist
    die einzige Stelle, die alle geordneten Enden sieht."""
    log_pfad, graph, *rest = argv
    quittung_pfad = _quittung_pfad_zu_log(log_pfad)
    log = open(log_pfad, "a", encoding="utf-8", buffering=1)
    sys.stdout = log
    sys.stderr = log
    sys.stdin = open(os.devnull, "r", encoding="utf-8")
    gestartet = _eigene_startzeit()
    print(f"[graph-starter] Lauf gestartet (PID {os.getpid()}) — Meldungen in dieser Datei.",
          flush=True)
    # Nachbesserung 2 (Audit R2, Hinweis beider Pruefer): die Grenze der
    # Umgebung steht als erste eigene Zeile im laufenden Log — wer hier eine
    # CLI nicht findet, sieht warum.
    print(_umgebungs_grenze_text(im_log=True), flush=True)
    uebernommen, fehlt = _kind_umgebung_uebernehmen(log_pfad, log)
    # GL-18: erst jetzt (Steuer-Umgebung uebernommen, stderr im Lauf-Log, noch kein
    # Kind gestartet: out_graph_vorlauf.txt) den Prozessbaum messen. Das Set steht
    # erst mit der Quittung fest.
    import lastsicht  # noqa: PLC0415  (Ordner steht ueber _SCRIPTS_DIR auf sys.path)
    lastsicht.messe_prozessbaum("graph", set_offen=True)
    run_id = None
    quittung_kennung = None
    quittung_set = None
    quittung_roh = None
    try:
        with open(quittung_pfad, encoding="utf-8") as f:
            quittung = json.load(f) or {}
        quittung_roh = quittung
        run_id = quittung.get("run_id")
        quittung_kennung = quittung.get("welle_id")
        quittung_set = quittung.get("set_id")
    except (OSError, ValueError):
        run_id = None
    # CPU/RAM gehoeren dem Set (Ticket) der Quittung, nicht der Wellenkennung.
    lastsicht.setze_kontext(quittung_set, quelle="graph_starter quittung")
    _quittung_aktualisieren(quittung_pfad, log, pid=os.getpid(),
                            started_at=gestartet, env_uebernommen=uebernommen,
                            env_fehlt=fehlt)
    sys.argv = [graph] + list(rest)
    sys.path.insert(0, os.path.dirname(os.path.abspath(graph)))
    code = 0
    try:
        runpy.run_path(graph, run_name="__main__")
    except SystemExit as exc:
        if exc.code is None:
            code = 0
        elif isinstance(exc.code, int):
            code = exc.code
        else:
            print(exc.code, file=log, flush=True)
            code = 1
    except BaseException:  # noqa: BLE001 — jede Ursache gehoert in die Meldungsdatei
        traceback.print_exc(file=log)
        code = 1
    log.flush()
    # M1: Endmarke — auch nach einem Fehler; `os._exit` im Kind umgeht sie
    # absichtlich (dann ist "tot" die ehrliche Antwort).
    _quittung_aktualisieren(
        quittung_pfad, log,
        ende={"run_id": run_id, "exit_code": code,
              "finished_at": datetime.now(timezone.utc).isoformat()})
    ticket_nr = _ticket_nr_des_laufs(rest, quittung_kennung)
    if ticket_nr is not None:
        _lauf_zeile_schreiben(ticket_nr, run_id, code, log,
                              teil=_teil_des_laufs(rest, quittung_roh),
                              hinweis_teilende=(code == 0
                                                and _hinweis_teilende_im_log(log_pfad)),
                              zusatz=_lauf_zusatz_im_log(log_pfad, log))
    return code


def _lauf_dateiname(welle_id: str, lauf_id: str, endung: str) -> str:
    sicher = re.sub(r"[^A-Za-z0-9._-]", "_", welle_id)
    return os.path.join(_LAUF_DIR, f"{sicher}__{lauf_id}.{endung}")


def _test_pfad_im_bau_ordner(build_out_dir: str, test_path: str):
    """(ok, grund) — liegt `test_path` INNERHALB `build_out_dir`? Aufsteigend
    ueber realpath/commonpath geprueft, KEIN Zeichenketten-Vergleich (Aufruf-
    Vorlage §4: der Graph prueft das von sich aus NICHT; auseinander = er testet
    ungeaenderten Code und meldet gruen). Reine Vorpruefung, kein Datei-Zugriff-
    Erzeugnis."""
    if not os.path.isabs(build_out_dir) or not os.path.isabs(test_path):
        return False, (f"--build-out-dir und --test-path muessen ABSOLUT sein "
                       f"(Aufruf-Vorlage §2.1) — ein relativer Pfad wird von "
                       f"realpath STILL gegen das cwd aufgeloest und rutscht sonst "
                       f"durch (build={build_out_dir!r} · test={test_path!r})")
    try:
        bo = os.path.realpath(build_out_dir)
        tp = os.path.realpath(test_path)
        gemein = os.path.commonpath([bo, tp])
    except (ValueError, OSError) as exc:
        return False, (f"--test-path und --build-out-dir nicht vergleichbar "
                       f"({type(exc).__name__}: {exc})")
    if gemein != bo:
        return False, (f"--test-path liegt NICHT innerhalb --build-out-dir "
                       f"(build={bo} · test={tp}) — der Graph wuerde ungeaenderten "
                       f"Code testen und gruen melden (Aufruf-Vorlage §4, Loch L1)")
    return True, ""


def _fortsetz_angaben(args) -> list[str]:
    """Start-Eingaben in fester Reihenfolge, ohne Teil-, Halt- und Go-Schalter.

    Der Teil steht im Faden; Hans' Wortlaut wird nie vorausgefuellt.
    """
    angaben = []
    for flag in (
            "--konzept-doc", "--hauptplan-doc", "--plan-doc", "--plan-docs-from",
            "--build-model", "--build-task-file", "--prompt-file", "--build-out-dir",
            "--test-path", "--state-out", "--workspace-root", "--build-cli",
            "--pruefer-override", "--native", "--steuer-profil", "--pruef-stufe", "--plan-auftrag",
            "--plan-modell", "--plan-modell-grund",
            "--beispiel-auftrag", "--beispiel-test", "--beispiel-cli", "--beispiel-model",
            "--checkpoint-db", "--python"):
        wert = getattr(args, flag[2:].replace("-", "_"), None)
        if wert is not None:
            for einzeln in wert if isinstance(wert, list) else [wert]:
                angaben.extend([flag, einzeln])
    return angaben


def _shell_angaben(angaben):
    """Kopierzeile fuer PowerShell unter Windows, sonst POSIX-Shell.

    PowerShell-Literale verdoppeln Apostrophe; POSIX-Quoting ist dort falsch.
    Die Windows-Zeile ist ausdruecklich fuer PowerShell, nicht cmd.exe.
    """
    if os.name == "nt":
        return " ".join("'" + wert.replace("'", "''") + "'" for wert in angaben)
    return shlex.join(angaben)


def _fortsetz_befehl(angaben, ende):
    return "python scripts/graph_starter.py " + _shell_angaben(angaben) + " --fortsetzen " + ende


def _plan_modell_aus_angaben(angaben):
    """Autor des Vorlauf-Plans, auch wenn nur das Schreibmodell gespeichert ist."""
    modell = _wert_nach_schalter(angaben, "--plan-modell")
    if modell is None and "--plan-auftrag" in angaben:
        modell = _wert_nach_schalter(angaben, "--build-model")
    return modell


def _stationen_des_laufs(args):
    """Stationsauswahl ohne Mitgabe-Pruefung; None bezeichnet den Voll-Lauf."""
    tafel = _tafel()
    if args.fortsetzen is not None:
        teil = _teil_aus_faden(args.checkpoint_db, args.welle_id)
        return tuple(teil["laeuft"]) if teil else None
    von = "bau" if args.vorfeld_tor == "aus" else args.von
    if von is None and args.bis is None:
        return None
    return tafel.STATIONEN[tafel.STATIONEN.index(von or "plan"):
                           tafel.STATIONEN.index(args.bis or "landung") + 1]


def _angaben_aus_quittung(args, teil_stationen=None):
    """Fehlende Start-Angaben gruppenweise uebernehmen, vor allen Wertpruefungen.

    Rueckgabe ist nur ein Pflichtpaar-Fehler; fehlende Altdaten lassen die
    bestehenden Mitgabe-Pruefungen entscheiden. Hans-Worte sind nie Kandidaten.
    """
    if not (args.fortsetzen is not None or args.von or args.bis or args.vorfeld_tor == "aus"):
        return None
    q = _lade_quittung(args.welle_id, args.set_id, None)
    if not q:
        print("[graph-starter] Keine Quittung: keine Start-Angaben uebernommen.")
        return None
    angaben = q.get("start_angaben")
    if angaben is None:
        print("[graph-starter] Quittung ohne start_angaben: nichts uebernommen.")
        return None
    parser = build_parser()
    aktionen = {a.option_strings[0]: a for a in parser._actions if a.option_strings}
    erlaubt = {f for f in _fortsetz_angaben(parser.parse_args([]))[::2]}
    # Auch momentan leere Felder gehoeren zur Speichertafel, nicht zur Parser-
    # Gesamtheit (diese enthaelt insbesondere Go- und Halt-Schalter).
    erlaubt.update("--" + name.replace("_", "-") for name in (
        "konzept_doc", "hauptplan_doc", "plan_doc", "plan_docs_from", "build_model",
        "build_task_file", "prompt_file", "build_out_dir", "test_path", "state_out",
        "workspace_root", "build_cli", "wahl_grund", "pruefer_override", "native", "steuer_profil",
        "pruef_stufe", "plan_auftrag", "plan_modell", "plan_modell_grund",
        "beispiel_auftrag", "beispiel_test", "beispiel_cli", "beispiel_model",
        "checkpoint_db", "python"))
    if (not isinstance(angaben, list) or len(angaben) % 2
            or not all(isinstance(w, str) for w in angaben)
            or any(f not in erlaubt for f in angaben[::2])):
        print("[graph-starter] start_angaben unlesbar: nichts uebernommen.")
        return None
    gespeichert = {}
    for flag, wert in zip(angaben[::2], angaben[1::2]):
        if flag == "--wahl-grund":  # Altes Quittungsformat, kein Aufrufer-Schalter.
            gespeichert[flag] = wert
        elif isinstance(aktionen[flag], argparse._AppendAction):
            gespeichert.setdefault(flag, []).append(wert)
        else:
            gespeichert[flag] = wert
    explizit = getattr(args, "ausdruecklich", None)
    if explizit is None:
        explizit = {f for f in aktionen if f in erlaubt
                    and getattr(args, aktionen[f].dest, None)}
    gruppen = (
        {"--plan-doc", "--plan-docs-from"}, {"--plan-modell", "--plan-modell-grund"},
        {"--build-cli", "--build-model"}, {"--build-out-dir", "--test-path"},
        {"--beispiel-auftrag", "--beispiel-test", "--beispiel-cli", "--beispiel-model"})
    gesperrt = set(explizit)
    for gruppe in gruppen:
        if gruppe.intersection(explizit):
            gesperrt.update(gruppe)
    uebernommen = []

    def setze(flag, wert, zusatz=""):
        setattr(args, aktionen[flag].dest, wert)
        for einzeln in wert if isinstance(wert, list) else [wert]:
            uebernommen.append("%s %s%s" % (flag, einzeln, zusatz))

    # Die Datenbank muss vor dem Lesen des Fortsetz-Teils feststehen.
    if "--checkpoint-db" in gespeichert and "--checkpoint-db" not in gesperrt:
        setze("--checkpoint-db", gespeichert["--checkpoint-db"])
    stationen = _stationen_des_laufs(args) if teil_stationen is None else teil_stationen
    stationen = _tafel().STATIONEN if stationen is None else stationen
    # Reine Pruef-Herkunft: identisches Modell darf seine gespeicherte CLI
    # mitnehmen; ein alter Grund reist nur mit einem vollstaendig geerbten Paar.
    if (not {"plan", "bau"}.intersection(stationen)
            and "--build-model" in explizit and "--build-cli" not in explizit
            and args.build_model == gespeichert.get("--build-model")
            and "--build-cli" in gespeichert):
        gesperrt.discard("--build-cli")
    bau_flags = {"--build-cli", "--build-model"}
    braucht_bauer = ("bau" in stationen or ("plan" in stationen and bool(
        args.plan_auftrag or ("--plan-auftrag" in gespeichert
                              and "--plan-auftrag" not in gesperrt))))
    if (braucht_bauer and not bau_flags.intersection(explizit)
            and bool(gespeichert.get("--build-cli")) != bool(gespeichert.get("--build-model"))):
        print("[graph-starter] Bau-Paar aus Lauf %s unvollstaendig: %s" % (
            q.get("run_id"), "Fortsetzen liest das Paar aus dem Faden."
            if args.fortsetzen is not None else
            "zaehlt als fehlend; einmalige Bau-Wahl."))
        gesperrt.update(bau_flags)
    # Der Grund ist kein eigenstaendiger Wunsch: nur ein vollstaendig
    # uebernommenes Paar darf seinen Grund aus der Quittung mitnehmen.
    if (args.fortsetzen is None and not bau_flags.intersection(gesperrt)
            and all(gespeichert.get(f) for f in bau_flags)):
        args.wahl_grund = (gespeichert.get("--wahl-grund")
                           if "--wahl-grund" in gespeichert else q.get("wahl_grund"))
    for flag, wert in gespeichert.items():
        if flag in gesperrt or flag in {"--checkpoint-db", "--plan-modell", "--plan-modell-grund", "--wahl-grund"}:
            continue
        if flag == "--plan-auftrag" and (not stationen or stationen[0] != "plan"):
            continue
        setze(flag, wert)
    if not args.plan_auftrag and {"kontra", "treue", "gegencheck"}.intersection(stationen):
        if "--plan-modell" not in gesperrt:
            modell = _plan_modell_aus_angaben(angaben)
            if modell is not None:
                setze("--plan-modell", modell,
                      " (abgeleitet aus --build-model)" if "--plan-modell" not in gespeichert else "")
            if "--plan-modell-grund" in gespeichert:
                setze("--plan-modell-grund", gespeichert["--plan-modell-grund"])
    if uebernommen:
        print("[graph-starter] übernommen aus Lauf %s: %s" %
              (q.get("run_id"), ", ".join(uebernommen)))
    for flag in ("--build-model", "--build-out-dir", "--test-path"):
        if flag == "--build-model" and (
                not braucht_bauer
                or not all(gespeichert.get(f) for f in bau_flags)):
            continue
        if (flag in gespeichert and flag in gesperrt and flag not in explizit
                and not getattr(args, aktionen[flag].dest, None)):
            text = "Paar unvollständig: %s fehlt" % flag
            if flag == "--build-model":
                text += "; --build-cli und --build-model beide angeben oder beide weglassen."
            return text
    return None


def _neulauf_befehl(angaben):
    # Der Plan-Schreib-Knoten liegt VOR gegencheck. Sein Auftrag darf bei
    # diesem reinen Pruef-Neulauf nicht mit; die Plan-Papiere bleiben erhalten.
    pruef_angaben = []
    for flag, wert in zip(angaben[::2], angaben[1::2]):
        if flag != "--plan-auftrag":
            pruef_angaben.extend([flag, wert])
    # Der Neulauf laesst das Schreiben aus, nicht die Autor-Identitaet. Sein
    # Plan stammt bei einem vorherigen Plan-Auftrag vom genannten Schreibmodell.
    if "--plan-auftrag" in angaben and "--plan-modell" not in angaben:
        modell = _plan_modell_aus_angaben(angaben)
        if modell is not None:
            pruef_angaben.extend(["--plan-modell", modell])
    return ("python scripts/graph_starter.py " + _shell_angaben(pruef_angaben)
            + " --halt-verwerfen --von gegencheck --bis gegencheck")


def _abs(pfad):
    """Pfad-Angabe fuer den geloesten Graph-Prozess absolut machen: er startet
    mit anderem Arbeitsordner (`os.path.dirname(_SCRIPTS_DIR)`) und fand einen
    relativen Pfad dort nicht (Befund 159-t3399). None bleibt None."""
    return None if pfad is None else os.path.abspath(pfad)


def _graph_kommando(args) -> list:
    """Die gekapselte Kommandozeile aus Aufruf-Vorlage §2 — Schalter-Stellungen
    fest auf `scharf`/`on`. `args.build_cli` ist zu diesem Zeitpunkt bereits
    vorab gegen `build.py:SCHREIBFAEHIGE_CLIS` geprueft (nur ein schreibfaehiger
    Zweig kommt hierher; ein anderer braeche in build.py mit Exit 6 ab, §2.1).

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Kennung `ticket-<nr>` (aus dem Zweig, in
    `starte` gesetzt) als Welle- und Set-ID, dazu die Plan-Dokumente und die
    Halt-/Fortsetz-/Checkpoint-Parameter (nur, wenn gesetzt)."""
    # Ohne explizite Starter-Entscheidung keine Freigabe; hier kein Identitaetsabruf.
    cmd = [
        _GRAPH,
        "--welle-id", args.welle_id,
        "--set-id", args.set_id,
    ]
    if args.build_cli is not None:
        cmd += ["--build-cli", args.build_cli]
    if getattr(args, "wahl_grund", None) is not None:
        cmd += ["--wahl-grund", args.wahl_grund]
    # Die Mitgaben, die der gewaehlte Teil nicht braucht, fehlen (Tafel
    # `graph_teile`); im Voll-Lauf sind alle da, die Reihenfolge bleibt.
    for flag, wert in (("--build-model", args.build_model),
                       ("--build-task-file", _abs(args.build_task_file)),
                       ("--build-out-dir", _abs(args.build_out_dir))):
        if wert is not None:
            cmd += [flag, wert]
    if args.test_path is not None:
        for pfad in args.test_path:
            cmd += ["--test-path", _abs(pfad)]
    cmd += ["--native", args.native]
    # 65-t1124 / 65-t1136: ausdrueckliches Paar unveraendert weiterreichen.
    for wert in getattr(args, "pruefer_override", None) or []:
        cmd += ["--pruefer-override", wert]
    if args.prompt_file is not None:
        cmd += ["--prompt-file", _abs(args.prompt_file)]
    cmd += [
        "--produktiv",
        "--plan-tor", "scharf",
        "--test-tor", "scharf",
        "--eskalation", "on",
        "--e2-rueckkanal", "scharf",
        "--e1-bau-ausgabe", "scharf",
        "--e3-laufzeit-melder", "scharf",
    ]
    # Plan-Doc-Liste (genau EINE Quelle — die Vorflug-Kontrolle hat XOR
    # erzwungen). Wiederholbares `--plan-doc` wird zur Graph-Planliste
    # (`--plan-docs`); die Listendatei geht als `--plan-docs-from` durch.
    # Bewusst RELATIV (T4209-B3): der Graph loest Plan-Dokumente gegen die
    # Plan-Wurzel auf (`plan_wurzel(state)`, graph_prototype_w_graph2.py:2761;
    # `_vorfeld_plan_doc_pfade` :5912, `treue_node` :6509-6517) und
    # plan_fingerprint nimmt nur repo-relative Pfade — nicht gegen den cwd.
    if args.plan_doc:
        cmd += ["--plan-docs"] + list(args.plan_doc)
    if args.plan_docs_from:
        cmd += ["--plan-docs-from", _abs(args.plan_docs_from)]
    if args.state_out:
        cmd += ["--state-out", _abs(args.state_out)]
    # Halt-/Fortsetz-/Checkpoint-Parameter NUR durchreichen, wenn gesetzt — sonst
    # gilt R4 im Graphen: Vorfeld an und ausdrueckliche Papier-Angaben Pflicht.
    # Der Starter erzeugt keinen Go-Wert und keinen impliziten Alias.
    if args.steuer_profil is not None:
        cmd += ["--steuer-profil", args.steuer_profil]
    # SYS-PRUEF-MASS-01 W1: die Pruef-Stufe ebenso NUR durchreichen, wenn gesetzt —
    # der Starter erzeugt keine Stufe und waehlt keine aus.
    if getattr(args, "pruef_stufe", None) is not None:
        cmd += ["--pruef-stufe", args.pruef_stufe]
    # Ticket #1266: Hans' Kern-Budget-Go NUR durchreichen, wenn gesetzt; der
    # Starter erzeugt keins (Formpruefung im Graphen).
    if getattr(args, "kern_budget_go", None) is not None:
        cmd += ["--kern-budget-go", args.kern_budget_go]
    # SYS-GRAPH-PFLEGE-01 E1 (b2): Hans' Regel-Go am Halt (4) ebenso NUR
    # durchreichen, wenn gesetzt — der Starter erzeugt keins, der Graph prueft
    # Form und Abdeckung gegen den echten Diff.
    if getattr(args, "regel_go", None) is not None:
        cmd += ["--regel-go", args.regel_go]
    if getattr(args, "_tafel_gilt", False):
        cmd += ["--tafel-gilt"]
    if getattr(args, "hans_go", None) is not None:
        cmd += ["--hans-go", args.hans_go]
    # E5 (#2224): gemessener Fuellstand "<Wert . Quelle>" nur durchreichen, wenn gesetzt;
    # der Starter erzeugt nie selbst einen Wert.
    if getattr(args, "fuellstand", None) is not None:
        cmd += ["--fuellstand", args.fuellstand]
    # W-b7 auslaufend (Knoten-STEUERUNG): Vorfeld-Tor und Plan-Auftrag ebenso
    # NUR, wenn gesetzt — aber R4 gilt IMMER: ohne Angabe startet der Starter
    # mit scharfem Vorfeld (die Plan-Prüfungen laufen für jeden Nicht-TEST-
    # Bau-Lauf unanfechtbar; `aus` bricht im Graphen laut ab, wenn er bauen kann).
    if args.vorfeld_tor is not None:
        cmd += ["--vorfeld-tor", args.vorfeld_tor]
    # Bewusst RELATIV (T4209-B3): beide gegen `plan_wurzel(state)` aufgeloest
    # (graph_prototype_w_graph2.py:6509-6517, `basis / p`); "keins" ist kein Pfad.
    for flag, wert in (("--konzept-doc", args.konzept_doc),
                       ("--hauptplan-doc", args.hauptplan_doc)):
        if wert is not None:
            cmd += [flag, wert]
    if args.plan_auftrag is not None:
        cmd += ["--plan-auftrag", _abs(args.plan_auftrag)]
    for feld, flag in _tafel().PLAN_MODELL_MITGABE:
        wert = getattr(args, feld, None)
        if wert is not None:
            cmd += [flag, wert]
    for flag in ("--beispiel-auftrag", "--beispiel-test", "--beispiel-cli", "--beispiel-model"):
        wert = getattr(args, flag[2:].replace("-", "_"), None)
        if wert is not None:
            for einzeln in wert if isinstance(wert, list) else [wert]:
                # Der Auftrag wird vom Starter relativ zum Aufrufer geprueft,
                # der Graph liest ihn aus anderem Arbeitsordner (T4209-B2).
                # `--beispiel-test` bleibt bewusst RELATIV (T4209-B3): der Graph
                # lehnt absolute Werte ab und verlangt `tests/test_*.py` unter
                # REPO_ROOT (graph_prototype_w_graph2.py:6925-6930).
                cmd += [flag, _abs(einzeln) if flag == "--beispiel-auftrag" else einzeln]
    # SYS-GRAPH-PFLEGE-01 E3: der Teil und der Halt-Wurf nur, wenn gesetzt —
    # die Voll-Lauf-Kommandozeile bleibt byte-gleich.
    if args.von is not None:
        cmd += ["--von", args.von]
    if args.bis is not None:
        cmd += ["--bis", args.bis]
    if args.halt_verwerfen:
        cmd += ["--halt-verwerfen"]
    if args.fortsetzen is not None:
        cmd += ["--fortsetzen", args.fortsetzen]
    if args.checkpoint_db is not None:
        cmd += ["--checkpoint-db", _abs(args.checkpoint_db)]
    # W-FREMDKOPIE-2: Werkstueck ausserhalb des Ticket-Ordners. Der Graph baut
    # und prueft dort, liest die Plan-Papiere aber weiter aus dem Steuer-Ordner
    # — darum reist der Wahrheitswert mit. Ohne Schalter byte-gleich.
    if getattr(args, "workspace_root", None) is not None:
        # Leerer Wert bleibt leer: der Graph meldet ihn laut (WurzelAngabeFehler,
        # graph_prototype_w_graph2.py:2738); _abs("") waere der cwd (T4209-B3).
        wurzel = args.workspace_root
        cmd += ["--workspace-root", _abs(wurzel) if str(wurzel).strip() else wurzel,
                "--plan-im-steuerordner"]
    # E5 (#2224): nur der Starter schaltet das Schreiben der Uebergabe ein (immer, Start und
    # Fortsetzen); der Graph schreibt ohne diese Angabe nie.
    cmd += ["--uebergabe-schreiben"]
    return cmd


def _voll_lauf_pflicht(parser, args):
    """Die vier Auftrags-/Test-Angaben; das Bau-Paar klaert `starte`.
    Fehlende meldet argparse wie bisher
    (Exit 2). Beim Fortsetzen ruft `starte` sie auf, wenn kein Teil im Faden
    steht (dann gilt der Voll-Lauf)."""
    fehlt = [flag for flag, wert in (
        ("--build-task-file", args.build_task_file),
        ("--prompt-file", args.prompt_file),
        ("--build-out-dir", args.build_out_dir),
        ("--test-path", args.test_path)) if wert is None]
    if fehlt:
        parser.error("the following arguments are required: " + ", ".join(fehlt))


def _teil_pruefen_vor_dem_lauf(args):
    """SYS-GRAPH-PFLEGE-01 E3: der gewaehlte Teil und seine Pflicht-Angaben nach
    der Tafel (`graph_teile.teil_pruefen`, dieselbe Funktion wie im Graphen).
    Rueckgabe `(teil, fehler)`: `teil` None im Voll-Lauf; `fehler` ein Klartext,
    der Schalter und Station nennt, sonst None. `--vorfeld-tor aus` ist Kurzform
    fuer `--von bau` und geht nicht zusammen mit `--von`/`--bis`."""
    von, bis = args.von, args.bis
    faden_teil = None
    if args.fortsetzen is not None:
        if von is not None or bis is not None:
            return None, ("--von/--bis beim Fortsetzen nicht möglich — der Teil steht "
                          "im Faden. Neuer Lauf ohne --fortsetzen: "
                          "python scripts/graph_starter.py --von <station> "
                          "(Start-Angaben kommen aus der Quittung).")
        # Der Teil steht im Faden; ohne lesbaren Teil gilt der Voll-Lauf.
        try:
            _nr, kennung = _ticket_identitaet()
        except TicketOrdnerFehler:
            return None, None
        faden_teil = _teil_aus_faden(args.checkpoint_db, kennung)
        if faden_teil is None:
            return None, None
        von, bis = faden_teil["von"], faden_teil["bis"]
    elif args.vorfeld_tor == "aus":
        if von is not None or bis is not None:
            return None, ("--vorfeld-tor aus ist Kurzform für --von bau und geht "
                          "nicht zusammen mit --von/--bis.")
        von = "bau"
    if von is None and bis is None:
        return None, None
    angaben = {
        "plan_auftrag": args.plan_auftrag,
        "plan_doc": list(args.plan_doc) or args.plan_docs_from,
        "native": args.native, "konzept_doc": args.konzept_doc,
        "hauptplan_doc": args.hauptplan_doc, "build_cli": args.build_cli,
        "build_model": args.build_model, "build_task_file": args.build_task_file,
        "build_out_dir": args.build_out_dir, "test_path": args.test_path,
        "prompt_file": args.prompt_file,
        "plan_modell": getattr(args, "plan_modell", None),
        "plan_modell_grund": getattr(args, "plan_modell_grund", None),
    }
    tafel = _tafel()
    # Fehlende Bau-Mitgaben bis zur Wahl aufschieben, nie Ersatzmodelle
    # vergleichen. Die Herkunft beim reinen Pruef-Teil bleibt Pflicht.
    try:
        ausstehend = (args.build_cli is None and args.build_model is None
                      and args.fortsetzen is None)
        if faden_teil is not None:
            return _teil_aufloesen(faden_teil, angaben,
                                   bauwahl_ausstehend=ausstehend), None
        return tafel.teil_pruefen(von, bis, angaben,
                                 bauwahl_ausstehend=ausstehend), None
    except tafel.TeilFehler as exc:
        return None, "Teil nicht fahrbar: %s" % exc


def _gegencheck():
    """gegencheck lazy laden (die EINE Wahrheit fuer --native / --pruefer-override)."""
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import gegencheck  # noqa: E402
    return gegencheck


def _vorflug_native(native):
    """Fehlertext oder None: `--native` muss auf einen Native-Schluessel
    abbildbar sein (`gegencheck._normalize_native`, dieselbe Pruefung wie im
    Gegencheck, nur VOR dem Graph-Start). Erlaubt-Liste aus `NATIVE_FAMILIE`."""
    gc = _gegencheck()
    if gc._normalize_native(native) is not None:
        return None
    return (f"--native {native!r} unbekannt (erlaubt: "
            + ", ".join(k if k in ("claude", "codex") else f"{k}..."
                        for k in gc.NATIVE_FAMILIE)
            + "; Quelle gegencheck.py:_normalize_native/NATIVE_FAMILIE). "
              "Abbruch vor dem Graph-Start.")


def _plan_doc_liste(args):
    """Die Plan-Doc-Zeilen, wie der Graph sie liest: `--plan-doc` oder je
    nicht-leere, gestrippte Zeile aus `--plan-docs-from`. Wirft OSError oder
    UnicodeDecodeError."""
    if args.plan_doc:
        return list(args.plan_doc)
    if args.plan_docs_from:
        with open(args.plan_docs_from) as f:
            return [z.strip() for z in f.readlines() if z.strip()]
    return []


def _plan_wurzel():
    """Plan-Papiere wie im Graphen aufloesen; Code und Papier koennen getrennt sein."""
    try:
        return _gp().plan_wurzel({"workspace_root": str(REPO_ROOT)})
    except (OSError, UnicodeDecodeError) as exc:
        raise _wurzeln.WurzelFehler(
            f"Plan-Wurzel fuer {REPO_ROOT} nicht lesbar: {exc}") from exc


def _vorflug_plan_kopien(wurzel, docs):
    """Fehlertext oder None (#6051): liegt ein Plan-Papier auch unter
    `REPO_ROOT`, muss es dieselbe Fassung sein wie in der Plan-Wurzel, sonst
    prueft der Graph still eine andere als die, die jemand dort pflegt."""
    if os.path.samefile(wurzel, REPO_ROOT):
        return None
    for roh in docs:
        rel = roh.replace("\\", "/").strip()
        kopie = os.path.normpath(os.path.join(str(REPO_ROOT), rel))
        if not os.path.isfile(kopie):
            continue
        gelesen = os.path.normpath(os.path.join(str(wurzel), rel))
        try:
            with open(gelesen, encoding="utf-8", newline=None) as original, \
                    open(kopie, encoding="utf-8", newline=None) as zweite:
                if original.read() == zweite.read():
                    continue
            befund = "der Inhalt ist verschieden"
        except (OSError, UnicodeDecodeError) as exc:
            befund = str(exc)
        return (f"Plan-Doc {roh!r} liegt in zwei Fassungen vor ({befund}): "
                f"{gelesen} (diese liest der Graph) und {kopie}. Ausweg: "
                f"beide Fassungen angleichen oder die ungueltige umbenennen. "
                f"Abbruch vor dem Graph-Start.")
    return None


def _vorflug_plan_docs(args, ticket_nr=None):
    """Fehlertext oder None: dieselbe Pruefung wie der Graph spaeter
    (`plan_fingerprint`), gegen dessen Plan-Wurzel (ggf. Papier-Ordner),
    dazu keine abweichende Kopie unter `REPO_ROOT` (`_vorflug_plan_kopien`).
    Mit `--plan-auftrag` schreibt der Plan-Knoten das Ziel-Dokument erst:
    dann nur die Form, nicht die Existenz und kein Kopien-Vergleich."""
    try:
        docs = _plan_doc_liste(args)
    except (OSError, UnicodeDecodeError) as exc:
        return (f"--plan-docs-from {args.plan_docs_from!r} nicht lesbar ({exc}). "
                f"Abbruch vor dem Graph-Start.")
    if not docs:
        if args.plan_docs_from:
            return (f"--plan-docs-from {args.plan_docs_from!r} enthaelt keine "
                    f"Plan-Doc-Zeile — eine leere Liste ist keine Plan-Fassung "
                    f"(plan_fingerprint, fail-closed). Abbruch vor dem Graph-Start.")
        return None
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import plan_fingerprint  # noqa: E402
    try:
        wurzel = _plan_wurzel()
    except _wurzeln.WurzelFehler as exc:
        return f"{exc}. Abbruch vor dem Graph-Start."
    if any(os.environ.get(name, "").strip() for name in _wurzeln.ENV_PAPIER_ROOT):
        try:
            # Ein zusaetzlicher Git-Leseaufruf nur bei gesetzter Papier-Wurzel;
            # die eigene Nummer liefert starte() aus seiner vorhandenen Pruefung.
            zweig = _wurzeln._ticket_git(wurzel, "rev-parse", "--abbrev-ref", "HEAD")
            fremd = re.fullmatch(r"ticket/(\d+)-.+", zweig) if zweig else None
            if fremd is not None:
                eigene_nr = ticket_nr if ticket_nr is not None else _ticket_identitaet()[0]
                if fremd.group(1) != eigene_nr:
                    return (f"KS_PAPIER_ROOT: Plan-Wurzel {wurzel} gehoert zu Ticket "
                            f"#{fremd.group(1)} statt zum eigenen Ticket #{eigene_nr}. "
                            "Abbruch vor dem Graph-Start.")
        except (_wurzeln.WurzelFehler, TicketOrdnerFehler) as exc:
            return f"{exc}. Abbruch vor dem Graph-Start."
    if args.plan_auftrag is not None:
        gesehen = {}
        for roh in docs:
            schluessel, _voll, grund = plan_fingerprint._plan_doc_kanonisch(
                wurzel, roh)
            if schluessel is None:
                return f"Plan-Doc ungueltig: {grund}. Abbruch vor dem Graph-Start."
            if schluessel in gesehen:
                return (f"Plan-Doc ungueltig: {roh!r} doppelt beansprucht "
                        f"(normalisiert {schluessel!r}, zuerst als "
                        f"{gesehen[schluessel]!r}). Abbruch vor dem Graph-Start.")
            gesehen[schluessel] = roh
    else:
        fp, grund, _anzeige = plan_fingerprint.plan_fingerprint(wurzel, docs)
        if fp is None:
            return (f"Plan-Doc ungueltig: {grund} (Wurzel {wurzel}). "
                    f"Abbruch vor dem Graph-Start.")
        fehler = _vorflug_plan_kopien(wurzel, docs)
        if fehler:
            return fehler
    for name in _wurzeln.ENV_PAPIER_ROOT:
        if os.environ.get(name, "").strip():
            print(f"[graph-starter] Plan-Wurzel: {wurzel} "
                  f"(aus {name}, Vorrang vor dem Papier-Ordner des Tickets)",
                  file=sys.stderr)
            break
    return None


def _vorflug_beispiel_auftrag_plan(args, teil):
    """Derselbe Schutz gebundener Plan-Papiere auch beim Test-Schreiber."""
    if getattr(args, "beispiel_auftrag", None) is None:
        return None
    from copy import copy
    beispiel_args = copy(args)
    beispiel_args.build_task_file = args.beispiel_auftrag
    fehler = _vorflug_bau_auftrag_plan(beispiel_args, teil)
    return fehler.replace("--build-task-file", "--beispiel-auftrag") if fehler else None


def _vorflug_bau_auftrag_plan(args, teil):
    """Fehlertext oder None (Ticket #1863, #4379): der Bau-Auftrag
    (`--build-task-file`) darf ein gebundenes Plan-Papier nicht als Schreib-Ziel
    fuehren — der Bau koennte es aendern, dann reisst die Bau-Freigabe (v) nach
    dem Bau, vor Commit und Test. Eine lesende Nennung im Fliesstext ist frei.
    Geprueft wird nur, wenn die Station `bau` laeuft, ein Auftrag und
    Plan-Papiere gebunden sind. Das Urteil kommt aus `plan_bindung.urteil()`
    (dieselbe Funktion wie Self-Check Punkt 24): Block `Beruehrte Dateien` da:
    nur ein Block-Eintrag sperrt; ohne Block sperrt jede Nennung."""
    if not (teil is None or "bau" in teil["laeuft"]):
        return None
    if args.build_task_file is None:
        return None
    try:
        docs = _plan_doc_liste(args)
    except (OSError, UnicodeDecodeError):
        return None  # den Lesefehler meldet _vorflug_plan_docs schon vorher
    if not docs:
        return None
    try:
        with open(args.build_task_file, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as exc:
        return (f"--build-task-file {args.build_task_file!r} nicht lesbar "
                f"({exc}). Abbruch vor dem Graph-Start.")
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import plan_bindung  # noqa: E402
    try:
        wurzel = _plan_wurzel()
    except _wurzeln.WurzelFehler as exc:
        return f"{exc}. Abbruch vor dem Graph-Start."
    treffer = plan_bindung.urteil(wurzel, text, docs)
    if not treffer:
        return None
    return (plan_bindung.meldung(
        treffer, f"--build-task-file {args.build_task_file!r}")
        + " Abbruch vor dem Graph-Start.")


def _test_pfad_datei(roh: str) -> str:
    """Der Dateipfad eines --test-path-Werts; ein angehaengter `::`-Teil
    (pytest-Knoten) zaehlt nicht zum Dateipfad (#5342)."""
    return str(roh).split("::", 1)[0]


def _pfad_relativ_zu(basis: str, pfad: str):
    """`pfad` relativ zu `basis`, Schraegstriche vereinheitlicht; None, wenn
    nicht vergleichbar oder ausserhalb von `basis` (#5342)."""
    try:
        rel = os.path.relpath(os.path.realpath(pfad), os.path.realpath(basis))
    except (ValueError, OSError):
        return None
    rel = rel.replace("\\", "/")
    if rel == ".." or rel.startswith("../"):
        return None
    return rel


def _beispiel_test_nennt(args, roh, datei):
    """True, wenn ein --beispiel-test den Pfad nennt (#5342)."""
    for eintrag in (getattr(args, "beispiel_test", None) or []):
        kandidat = _test_pfad_datei(str(eintrag).strip()).replace("\\", "/")
        if not kandidat:
            continue
        if kandidat in (str(roh).replace("\\", "/"), datei.replace("\\", "/")):
            return True
        if args.build_out_dir is not None:
            rel = _pfad_relativ_zu(args.build_out_dir, datei)
            if rel is not None and kandidat == rel:
                return True
        try:
            if os.path.realpath(os.path.join(REPO_ROOT, kandidat)) == os.path.realpath(datei):
                return True
        except (ValueError, OSError):
            continue
    return False


def _nennt_test_pfad_ganz(auftrag_text, rel, build_out_dir):
    """True, wenn `auftrag_text` den Pfad `rel` als ganzen Pfad nennt
    (#5342). Rechts darf der Pfad nicht weitergehen (kein Wortzeichen, kein
    `-`, kein `/`, kein Punkt mit folgendem Wortzeichen); links darf kein
    Pfadzeichen stehen (Wortzeichen, `.`, `/`, `~`, `-`) und kein einzeln
    stehender Laufwerksbuchstabe mit Doppelpunkt, ausser `./` oder dem
    Bau-Ordner selbst (Schraegstriche vereinheitlicht, Laufwerksbuchstabe
    des Bau-Ordners ohne Ruecksicht auf Gross-/Kleinschreibung)."""
    rel = str(rel).replace("\\", "/")
    # Links darf kein Pfadzeichen stehen (Wortzeichen, `.`, `/`, `~`, `-`)
    # und kein Laufwerksbuchstabe mit Doppelpunkt direkt davor, ausser dem
    # optionalen `./` oder dem Bau-Ordner samt `/` davor; der
    # Laufwerksbuchstabe des Bau-Ordners zaehlt ohne Ruecksicht auf Gross-/
    # Kleinschreibung. Rechts gilt die bisherige Grenze.
    kandidaten = [r"(?<![\w./~\-])(?<!\b[A-Za-z]:)(?:\./)?" + re.escape(rel)]
    if build_out_dir is not None:
        basis = str(build_out_dir).replace("\\", "/").rstrip("/") + "/"
        if len(basis) >= 2 and basis[1] == ":" and basis[0].isalpha():
            basis_muster = ("[%s%s]" % (basis[0].lower(), basis[0].upper())
                            + re.escape(basis[1:]))
        else:
            basis_muster = re.escape(basis)
        kandidaten.append(r"(?<![\w./~\-])" + basis_muster + re.escape(rel))
    muster = re.compile("(?:" + "|".join(kandidaten) + r")(?![\w\-/]|\.\w)")
    return muster.search(auftrag_text) is not None


def _vorflug_test_pfade(args, teil):
    """Fehlertext oder None (#5342): jeder `--test-path` muss existieren, sobald
    die Station `test` im Teil liegt (Voll-Lauf: immer). Ein fehlender Pfad ist
    nur erlaubt, wenn die Station `bau` laeuft und der Bau-Auftrag die neue
    Testdatei nennt (relativ zu --build-out-dir), oder wenn --beispiel-test sie
    nennt. Ein angehaengter `::`-Teil zaehlt nicht zum Dateipfad."""
    if not (teil is None or "test" in teil["laeuft"]):
        return None
    if not args.test_path:
        return None
    bau_laeuft = teil is None or "bau" in teil["laeuft"]
    auftrag_text = None
    if bau_laeuft and args.build_out_dir is not None and args.build_task_file is not None:
        try:
            with open(args.build_task_file, encoding="utf-8") as f:
                # #5342: Schraegstriche auf beiden Seiten vereinheitlichen, damit
                # eine Nennung mit Windows-Trennzeichen nicht abgewiesen wird.
                auftrag_text = f.read().replace("\\", "/")
        except (OSError, UnicodeDecodeError):
            auftrag_text = None  # den Lesefehler meldet _vorflug_bau_auftrag_plan
    for roh in args.test_path:
        datei = _test_pfad_datei(roh)
        if os.path.exists(datei):
            continue
        if _beispiel_test_nennt(args, str(roh), datei):
            continue
        if auftrag_text is not None:
            rel = _pfad_relativ_zu(args.build_out_dir, datei)
            if rel is not None and _nennt_test_pfad_ganz(
                    auftrag_text, rel, args.build_out_dir):
                continue
        return (f"--test-path {roh!r} existiert nicht ({datei}) — Grund: die "
                f"Testdatei fehlt und weder der Bau-Auftrag (--build-task-file, "
                f"relativ zu --build-out-dir) noch --beispiel-test nennt sie. "
                f"Ausweg: Pfad berichtigen oder die neue Testdatei im "
                f"Bau-Auftrag nennen. Abbruch vor dem Graph-Start.")
    return None


def _hinweis_auftrag_self_check(args, teil):
    """W12-C4: urspruenglichen Bau-Brief einmal melden, nie den Start sperren."""
    if (args.fortsetzen is not None or not args.build_task_file
            or (teil is not None and "bau" not in teil["laeuft"])):
        return
    puffer = io.StringIO()
    noch_nicht_pruefbar = []
    try:
        import brief_preflight
        cmd = ["self-check", "--brief-file", args.build_task_file,
               "--welle-id", args.welle_id, "--set-id", args.set_id,
               "--repo-root", str(REPO_ROOT), "--main-root", str(REPO_ROOT)]
        docs = _plan_doc_liste(args)
        if docs:
            wurzel = _plan_wurzel()
        for doc in docs:
            pfad = Path(doc)
            absolut = pfad if pfad.is_absolute() else Path(wurzel) / pfad
            if args.plan_auftrag is not None and not absolut.exists():
                noch_nicht_pruefbar.append(
                    f"[graph-starter] Plan-Papier {doc}: noch nicht pruefbar "
                    "(wird erst mit --plan-auftrag erzeugt).")
                continue
            if absolut.name.startswith("BAUPLAN_") and absolut.name.endswith(".md"):
                cmd += ["--plan-papier", str(absolut)]
            # build_node(): jedes gebundene Papier, plan-wurzel-relativ, fuer Punkt 24.
            relativ = os.path.relpath(absolut, wurzel).replace("\\", "/")
            cmd += ["--plan-doc", relativ]
        with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(puffer):
            rc = brief_preflight.main(cmd)
        if rc == 0:
            zeilen = ["[graph-starter] Auftrag: self-check OK."]
        else:
            zeilen = [z for z in puffer.getvalue().splitlines() if "🔴" in z]
            zeilen.append(f"[graph-starter] Auftrag: self-check Exit {rc}; "
                          "der Lauf startet trotzdem.")
    except (Exception, SystemExit) as exc:
        ursache = type(exc).__name__
        try:
            ursache += ": " + " ".join(str(exc).splitlines())
        except Exception:
            pass  # Fehlermeldung bleibt auch bei defekter Exception-Darstellung laut.
        zeilen = [z for z in puffer.getvalue().splitlines() if "🔴" in z]
        zeilen.append("[graph-starter] Auftrags-Pruefung ausgefallen "
                      f"({ursache}); der Lauf startet trotzdem.")
    zeilen += [z for z in puffer.getvalue().splitlines()
               if "Plan-Papier lesbar" in z and "Hinweis:" in z]
    for zeile in noch_nicht_pruefbar + zeilen:
        # Wortlaut auf Unicode-Ausgaben; auf cp1252 unkodierbare Zeichen escapen,
        # statt nach bestandenen Vorfluegen den Graph-Start abzubrechen.
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(zeile.encode(encoding, errors="backslashreplace").decode(encoding))


def _vorflug_rechnerlast_zeit(args, teil):
    """Fehlertext oder None (GL-37 #4261): jeder Bau-Auftrag (`--build-task-file`)
    traegt die Pflichtzeile `Rechnerlast/Zeit` (Wert/Quelle/Konsequenz oder
    `entfällt, weil <Grund>`). Geprueft wird nur, wenn die Station `bau` laeuft
    und ein Auftrag da ist; kein Filter auf Brief-Sektionen. Die Pruefung ist
    die vorhandene Feldpruefung von `brief_preflight` (Praesenz, kein Platzhalter),
    nicht die Guete des Werts. Kein Starter-Override."""
    if not (teil is None or "bau" in teil["laeuft"]):
        return None
    if args.build_task_file is None:
        return None
    try:
        with open(args.build_task_file, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as exc:
        return (f"--build-task-file {args.build_task_file!r} nicht lesbar "
                f"({exc}). Abbruch vor dem Graph-Start.")
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    import brief_preflight  # noqa: E402
    feld = "Rechnerlast/Zeit"
    fehler = brief_preflight._test_feld_fehler(
        {feld: brief_preflight._test_felder(text)[feld]})
    if fehler:
        return (f"--build-task-file {args.build_task_file!r}: {'; '.join(fehler)}. "
                f"Der Bau-Auftrag traegt je Etappe die Zeile `{feld}: <Wert + "
                f"Quelle + Konsequenz> | entfällt, weil <Grund>` (Regel "
                f"regel_rechnerlast_zeit_pflichtfrage). Abbruch vor dem Graph-Start.")
    return None


_DATEIEN_BLOCK_MUSTER = re.compile(
    r"<!--\s*reno:dateien\s*-->(.*?)<!--\s*/reno:dateien\s*-->",
    re.IGNORECASE | re.DOTALL)


def _dateien_block_text(text):
    """Der Inhalt aller `reno:dateien`-Bloecke („Berührte Dateien") — die
    Beruehr-/Kollisions-Liste, die der Plan selbst fuer die Dateien vorschreibt,
    die eine Etappe aendert (Beleg: die Tafel in BAUPLAN_SYS-GRAPH-PLANPHASE-
    01.md; gelesen vom vorhandenen Leser der Dateiliste). Ein fehlender Block
    nennt nichts."""
    return "\n".join(m.group(1)
                     for m in _DATEIEN_BLOCK_MUSTER.finditer(text))


def _regel_draft_treffer(pfade, quelle, norm):
    """Der gemeinsame Treffer-Text (Vorgabe (f)); None = kein Treffer."""
    for eintrag in pfade:
        if eintrag.casefold() in norm:
            return (f"Regel-Datei im Plan/Auftrag: Draft-Go vor dem Bau "
                    f"nötig — {quelle!r} nennt den Regel-Pfad {eintrag!r} "
                    f"(Liste: {', '.join(pfade)}; Quelle Halte-Liste (4) "
                    f"in AGENTS.md). Start ohne --steuer-profil vor_bau "
                    f"abgewiesen: mit --steuer-profil vor_bau hält der "
                    f"Graph vor build_node auf dem Draft (Fortsetzen "
                    f"--fortsetzen go:<plan_fp>). Abbruch vor dem "
                    f"Graph-Start.")
    return None


def _regel_draft_loeschung(pfade, block_text):
    """Angekuendigtes Loeschungs-Tor: Markierung und Regel-Pfad auf derselben Zeile."""
    treffer = []
    for zeile in block_text.replace("\\", "/").splitlines():
        norm = zeile.casefold()
        loeschung = re.search(r"\((?:löschen|loeschen)\)", norm) is not None
        schnitt = "(schnitt)" in norm
        if not (loeschung or schnitt):
            continue
        for pfad in pfade:
            # REGEL_PFADE enthaelt auch Verzeichnis-Praefixe: fuer das Go
            # benoetigen wir den vollstaendigen angekuendigten Dateipfad.
            for fund in re.finditer(re.escape(pfad), zeile, re.IGNORECASE):
                start = fund.start()
                ende = re.search(r"[\s`|<>\"',;]", zeile[start:])
                voll = zeile[start:start + ende.start()] if ende else zeile[start:]
                treffer.append({"pfad": voll, "loeschung": loeschung, "schnitt": schnitt})
    return treffer


def _vorflug_regel_draft(args, teil):
    """Fehlertext oder None (SYS-GRAPH-PFLEGE-01 E1, (f) Draft-first): ein
    gebundenes Plan-Dokument oder ein Bau-Auftrag, das im Block „Berührte
    Dateien" (`<!-- reno:dateien -->` … `<!-- /reno:dateien -->`) einen Pfad
    der Regel-Pfadliste (`gp.REGEL_PFADE`) nennt, weist den Start OHNE
    `--steuer-profil vor_bau` ab — der Regel-Draft braucht Hans' Go VOR dem
    Bau; mit `vor_bau` haelt der Graph vor `build_node` auf dem Draft
    (Fortsetzen `--fortsetzen go:<plan_fp>`). Geprueft wird, wenn die
    Station `bau` laeuft.

    Nur der BLOCK (Router-Entscheid Runde 4, gegen den Rohtext-Scan der
    Runde 3): gemessen 2026-11-16 wies der Rohtext-Scan schon den Start
    dieses Tickets ab, weil der gebundene Hauptplan „AGENTS.md" als Quelle
    zitiert — fast jedes Plan-Papier zitiert Regel-Pfade, also haette fast
    jeder Lauf ein Hans-Go vor dem Bau gebraucht; das widerspricht dem
    sauberen GO, das ohne Pause landet. Der Block ist die Nennungs-Struktur
    des Plans fuer die Dateien, die er aendert; Pfade in Code-Markierung
    zaehlen dort mit. Grenze (Heuristik, ungemessen): ein Vorhaben, das eine
    Regel-Datei aendert, ohne sie im Block zu nennen, sieht der Vorflug
    nicht — dafuer steht das Netz, der Halt (4) vor der Landung (b2). Ein
    Plan oder Auftrag ohne solchen Block nennt nichts und startet.

    Beim FORTSETZEN (`--fortsetzen`) prueft der Vorflug nicht: die
    Bau-Einstiegs-Entscheidung fiel beim Erst-Start; sonst wuerde der
    Fortsetz-Befehl (`--fortsetzen go:<plan_fp>` nach dem Draft-Go bzw.
    `--fortsetzen go --regel-go '<Wortlaut>'` am Regel-Halt) von einem
    Pfad im Block des gebundenen Papiers totlaufen."""
    # Ohne explizite Starter-Entscheidung keine Freigabe; hier kein Identitaetsabruf.
    if args.fortsetzen is not None:
        return None
    if not (teil is None or "bau" in teil["laeuft"]):
        return None
    try:
        pfade = _gp().REGEL_PFADE
    except (AttributeError, SyntaxError, ImportError, OSError):
        return None  # Graph-Datei nicht ladbar: keine Heuristik erzwungen
    try:
        docs = _plan_doc_liste(args)
    except (OSError, UnicodeDecodeError):
        docs = []  # den Lesefehler meldet _vorflug_plan_docs schon vorher
    if docs:
        try:
            wurzel = _plan_wurzel()
        except _wurzeln.WurzelFehler as exc:
            return f"{exc}. Abbruch vor dem Graph-Start."
    quellen = []
    for doc in docs:
        pfad = Path(doc)
        if not pfad.is_absolute():
            pfad = Path(wurzel) / doc
        try:
            text = pfad.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue  # z. B. Plan-Doc, das der Plan-Knoten erst schreibt
        quellen.append((str(doc), _dateien_block_text(text)))
    if args.build_task_file is not None:
        try:
            text = Path(args.build_task_file).read_text(
                encoding="utf-8", errors="replace")
        except OSError as exc:
            return (f"--build-task-file {args.build_task_file!r} nicht lesbar "
                    f"({exc}). Abbruch vor dem Graph-Start.")
        quellen.append((str(args.build_task_file), _dateien_block_text(text)))
    funde = [(quelle, block, _regel_draft_treffer(pfade, quelle, block.replace("\\", "/").casefold()))
             for quelle, block in quellen]
    funde = [(quelle, block, meldung) for quelle, block, meldung in funde if meldung]
    if not funde:
        return None
    bisher = funde[0][2]
    # Ausserhalb der wirksamen h4-Ausnahme bleibt auch vor_bau unveraendert.
    rueckfall = None if str(args.steuer_profil or "standard") == "vor_bau" else bisher
    if not getattr(args, "_tafel_gilt", False):
        return rueckfall
    try:
        nr, _ = _ticket_identitaet()
    except TicketOrdnerFehler:
        return rueckfall
    if nr is None:
        return rueckfall
    try:
        stellung, herkunft, meldungen = halte_tafel.stellung(nr, "h4")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print("Halte-Tafel nicht lesbar, h4=an: %s" % exc, file=sys.stderr)
        return rueckfall
    if meldungen:
        print("Halte-Tafel h4=an: " + "; ".join(meldungen), file=sys.stderr)
        return rueckfall
    if stellung not in ("semi", "aus"):
        return rueckfall
    # Bei aus/semi prueft der Starter angekuendigte Loeschung/Schnitt auch
    # mit vor_bau. Unmarkierte Regelaenderungen werden in beiden Profilen
    # ohne Draft-Go gebaut und unten protokolliert.
    tor = [t for _, block, _ in funde for t in _regel_draft_loeschung(pfade, block)]
    if tor:
        gp = _gp()
        wortlaut = getattr(args, "regel_go", None)
        tor_text = (
            "Löschungs-Tor: Draft-Go-Ausnahme gilt nicht für angekündigte "
            "Löschung/Schnitt. Nötig: --regel-go '<JJJJ-MM-TT "
            + "; ".join(("Loeschung" if t.get("loeschung") else "Schnitt")
                        + " " + t["pfad"] for t in tor)
            + " Hans-Wortlaut>'. Abbruch vor dem Graph-Start.")
        if str(args.steuer_profil or "standard") != "vor_bau":
            tor_text = bisher  # Abbruchtext ausserhalb vor_bau unveraendert.
        if not wortlaut:
            return tor_text
        fehler = (gp.regel_go_form_fehler(wortlaut)
                  or gp.regel_go_abdeckung_fehler(wortlaut, {"treffer": tor}))
        if fehler:
            return tor_text + " Löschungs-Tor: " + fehler
    if tor:
        unmarkiert = "\n".join(
            zeile for _, block, _ in funde for zeile in block.splitlines()
            if not _regel_draft_loeschung(pfade, zeile))
        if not _regel_draft_treffer(pfade, "Auftrag", unmarkiert.replace("\\", "/").casefold()):
            return None
    rc = halte_tafel.protokoll_schreiben(
        nr, "h4", stellung,
        frage="Plan nennt Regel-Pfade: Draft-Go vor dem Bau?",
        wahl="Bau ohne Draft-Go; Entwurf ist der Diff im Pull-Request",
        grund="h4=%s (%s); Pfad: %s; Hans' Auslegung 2026-11-28"
              % (stellung, herkunft, "; ".join("%s: %s" % (q, b.strip()) for q, b, _ in funde)),
        rueckholweg="Revert des Zweigs; Löschung und Schnitt über 50 % halten vor der Landung immer",
        gegencheck=halte_tafel.GEGENCHECK_ENTFAELLT)
    if rc != 0:
        if rc == halte_tafel.MARKE_FEHLT:
            return "Halte-Tafel-Kommentar geschrieben, Marke fehlt (Exit %s). Marke am Ticket nachtragen; Abbruch vor dem Graph-Start." % rc
        return "Halte-Tafel-Protokoll nicht geschrieben (Exit %s). Abbruch vor dem Graph-Start." % rc
    print("Halte-Tafel h4=%s: Draft-Go entfällt, Entwurf ist der Diff im Pull-Request" % stellung)
    return None


def _vorflug_pruefer_override(args, teil):
    """Fehlertext oder None: `--pruefer-override` wie der Gegencheck es spaeter
    pruefen wuerde — Form, Modellname, Familie, Karten-Freigabe je Slot. Sind
    beide Slots 0 und 1 angegeben, prueft er auch die Verschiedenheit der
    Familien. Fuer einen einzelnen Slot gilt das NICHT (das zweite Glied waehlt
    gegencheck bzw. stammt beim Fortsetzen aus dem Faden)."""
    if not args.pruefer_override:
        return None
    gc = _gegencheck()
    try:
        override = gc._parse_pruefer_override(args.pruefer_override)
    except ValueError as exc:
        return (f"--pruefer-override erwartet SLOT=CLI:MODEL: {exc}. "
                f"Abbruch vor dem Graph-Start.")
    laeuft = (teil["laeuft"] if teil is not None
              else ("kontra", "treue", "gegencheck", "pruefung"))
    arten = [art for station, art in (("kontra", "kontra"), ("treue", "treue"),
                                      ("gegencheck", "plan"), ("pruefung", "audit"))
             if station in laeuft]
    ausweg = "Ausweg: freigegebene Pruefer nennt eskalation.kandidaten('pruefer')."
    try:
        import model_registry
        namen_pruefen = model_registry.pruefe_modellname
    except Exception as exc:  # noqa: BLE001 — Registry-Systemgrenze
        namen_pruefen = None
        print(f"[graph-starter] ⚠ Zugangsliste nicht ladbar "
              f"({type(exc).__name__}: {exc}) — Start ohne Namenspruefung der "
              f"Pruefer.", file=sys.stderr)
    for slot, (cli, model) in sorted(override.items()):
        if namen_pruefen is not None:
            try:
                ok, meldung = namen_pruefen(cli, model)
                if ok and meldung:
                    print(f"[graph-starter] ⚠ {meldung}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 — Registry-Systemgrenze
                ok, meldung = True, ""
                print(f"[graph-starter] ⚠ Zugangsliste fuer {cli!r}, Modell "
                      f"{model!r} nicht lesbar ({type(exc).__name__}: {exc}) — "
                      f"Start ohne Namenspruefung.", file=sys.stderr)
            if not ok:
                return (f"--pruefer-override Slot {slot}: {cli}/{model}: "
                        f"{meldung}. {ausweg} Abbruch vor dem Graph-Start.")
        if gc.familie(model) is None:
            return (f"--pruefer-override Slot {slot}: Modell {model!r} ({cli}) "
                    f"gehoert zu KEINER bekannten Familie (model_registry.hersteller). "
                    f"{ausweg} Abbruch vor dem Graph-Start.")
        if not arten:
            continue
        try:
            karte = gc._pruefkarte()
        except Exception as exc:  # noqa: BLE001 — Karten-Systemgrenze
            return (f"Modell-Karte nicht lesbar ({type(exc).__name__}: {exc}) — "
                    f"die Pruef-Freigabe fuer {cli}/{model} ist nicht pruefbar, "
                    f"fail-closed. Abbruch vor dem Graph-Start.")
        frei = tuple(karte.get((cli, model), {}).get("freigabe", ()))
        for art in arten:
            wort = gc.PRUEF_ART_VERHALTEN[art]["freigabe"]
            if wort not in frei:
                return (f"--pruefer-override Slot {slot}: {cli}/{model} hat keine "
                        f"Freigabe {wort!r} (Pruef-Art {art}) in der Modellkarte; "
                        f"Karten-Freigaben des Modells: "
                        f"{', '.join(sorted(frei)) or 'keine'}. {ausweg} "
                        f"Abbruch vor dem Graph-Start.")
    if 0 in override and 1 in override:
        f0, f1 = gc.familie(override[0][1]), gc.familie(override[1][1])
        # #6085: nur bei `familien=an`; die Tafel wird erst jetzt (Mangel) gelesen.
        if f0 == f1 and not gc.familien_frei(argparse.Namespace(
                welle_id=getattr(args, "welle_id", None),
                set_id=getattr(args, "set_id", None))):
            return (f"--pruefer-override: Slot 0 ({override[0][1]}) und Slot 1 "
                    f"({override[1][1]}) gehoeren beide zur Familie {f0!r} — es "
                    f"braucht ZWEI verschiedene Familien. {ausweg} "
                    f"Abbruch vor dem Graph-Start.")
    # SYS-GRAPH-PFLEGE-01 E9: beim Fortsetzen wird der Override je Slot in den
    # Faden uebernommen (nicht genannte Slots behalten den gespeicherten Wert).
    # Die Meldung sagt "sobald der Graph startet": spaetere Vorflug-Pruefungen
    # koennen den Start noch abbrechen.
    if getattr(args, "fortsetzen", None) is not None:
        slots = ", ".join(f"{slot}={cli}:{model}"
                          for slot, (cli, model) in sorted(override.items()))
        print(f"[graph-starter] --pruefer-override wird beim Fortsetzen "
              f"uebernommen, sobald der Graph startet (je Slot, gilt fuer die "
              f"folgenden Pruefer-Stationen): {slots}", file=sys.stderr)
    return None


def _startnamen_setzen(args):
    """#5420: alle Modell-Angaben des Starts EINMAL auf den Startnamen setzen (laut),
    bevor Namens-, Freigabe- und Widerspruchs-Pruefung sie vergleichen."""
    import model_registry
    felder = (("beispiel_model",) if getattr(args, "fortsetzen", None) is not None
              else ("build_model", "beispiel_model", "plan_modell"))
    # Beim Fortsetzen bleiben Start-Paar und Plan-Autor historische Herkunft;
    # das wirksame Bau-Modell wird separat fuer die Vorfluege aufgeloest.
    for feld in felder:
        wert: str | None = getattr(args, feld, None)
        start: str | None = model_registry.startname(wert)
        if start != wert:
            print(f"[graph-starter] HINWEIS (Startname): --{feld.replace('_', '-')} "
                  f"{wert} startet als {start} — {model_registry.startgrund(wert)}",
                  file=sys.stderr)
            setattr(args, feld, start)
    if getattr(args, "fortsetzen", None) is not None:
        plan = getattr(args, "plan_modell", None)
        autor = getattr(args, "plandoc_schreibmodell", None) or getattr(args, "build_model", None)
        if plan is not None and autor is not None and plan != autor:
            if model_registry.startname(plan) == model_registry.startname(autor):
                print(f"[graph-starter] Fortsetzen: --plan-modell {plan} und "
                      f"Plan-Autor {autor} haben denselben heutigen Startnamen; "
                      "historische Herkunft bleibt unveraendert.", file=sys.stderr)
                args.plan_modell = autor


def starte(args) -> int:
    # Nur die eigene Kennung darf die Quelle der geerbten Angaben sein.
    try:
        _nr, kennung = _ticket_identitaet()
    except TicketOrdnerFehler as exc:
        return _fail(str(exc))
    args.welle_id = kennung
    args.set_id = kennung
    args.wahl_grund = None  # Nur Wahl oder vollstaendig gespeichertes Paar.
    angaben_fehler = _angaben_aus_quittung(args)
    if angaben_fehler:
        return _fail(angaben_fehler)
    _startnamen_setzen(args)  # nach der Quittung: auch geerbte Angaben
    stationen = _stationen_des_laufs(args)
    braucht_bauer = (stationen is None or "bau" in stationen
                      or ("plan" in stationen and bool(args.plan_auftrag)))
    if braucht_bauer and bool(args.build_cli) != bool(args.build_model):
        return _fail("Bau-Paar unvollstaendig: --build-cli und --build-model "
                     "beide angeben oder beide weglassen.")
    if ((stationen is None or "plan" in stationen) and args.fortsetzen is None
            and args.plan_auftrag and args.plan_modell is not None
            and args.build_cli is None and args.build_model is None):
        return _fail("Das Schreib-Modell steht erst nach der Wahl fest und wird "
                     "dann von selbst als Plan-Autor eingetragen; "
                     "--plan-modell weglassen oder das Bau-Paar angeben.")
    bau_neuwahl = False
    if args.fortsetzen is not None:
        stand = _gp().faden_steuere_stand(args.checkpoint_db, args.welle_id)
        if stand.get("fehler") or not stand.get("vorhanden"):
            return _fail("Fortsetzen: Faden nicht lesbar oder nicht vorhanden; "
                         "keine neue Wahl. " + str(stand.get("fehler") or "Kein gespeicherter Zustand."))
        werte = stand["werte"]
        # Dieselbe Wahrheitspruefung wie build_node(): ein nichtleerer
        # Ausschluss startet --modellwahl bauer, niemals das alte Paar.
        bau_neuwahl = bool(werte.get("bau_wechsel_ausschluss"))
        faden_paar = (werte.get("build_cli"), werte.get("build_model"))
        wirksame_cli, wirksames_modell, wirksamer_grund = _gp().wirksames_bau_paar(werte)
        wirksames_paar = (wirksame_cli, wirksames_modell)
        if braucht_bauer and not all(faden_paar):
            return _fail("Fortsetzen: vollstaendiges Bau-Paar im Faden nicht lesbar; "
                         "keine neue Wahl.")
        if (all((args.build_cli, args.build_model)) and all(faden_paar)
                and (args.build_cli, args.build_model) != faden_paar):
            print("[graph-starter] Fortsetzen: Aufrufer-/Quittungs-Paar wird nicht "
                  "angewendet; massgeblich ist das Paar im Faden.")
        args.build_cli, args.build_model = faden_paar
        _startnamen_setzen(args)  # Plan-Angabe gegen die historische Herkunft, nicht den Aufrufer.
        args.wahl_grund = werte.get("wahl_grund") if all(faden_paar) else None
        if all(faden_paar):
            if bau_neuwahl:
                print("[graph-starter] Fortsetzen: Graph waehlt neu; "
                      "das bisherige Bau-Paar wird nicht gestartet.")
            elif wirksames_paar != faden_paar:
                print("[graph-starter] Fortsetzen: baut weiter mit %s/%s, gestartet mit %s/%s%s" % (
                    *wirksames_paar, *faden_paar,
                    ": " + wirksamer_grund if wirksamer_grund is not None else ""))
            else:
                print("[graph-starter] Fortsetzen mit Bau-Paar aus dem Faden: %s/%s%s" % (
                    *wirksames_paar,
                    ": " + wirksamer_grund if wirksamer_grund is not None else ""))
    python = args.python or sys.executable

    # SYS-GRAPH-PFLEGE-01 E3: ein gewaehlter Teil verlangt nur, was seine
    # Stationen brauchen (Tafel); Abbruch vor dem Lauf, ohne Quittung.
    teil, teil_fehler = _teil_pruefen_vor_dem_lauf(args)
    if teil_fehler:
        return _fail(teil_fehler)
    if teil is None and args.fortsetzen is not None and args.vorfeld_tor != "aus":
        _voll_lauf_pflicht(build_parser(), args)

    # Papier-Pflicht gilt (R4) im Voll-Lauf: das Vorfeld laeuft dort immer. Im
    # Teil gilt die Tafel (Treue braucht Konzept- und Hauptplan-Papier, ein
    # Teil ohne Treue nicht).
    if teil is None:
        fehlt = [flag for flag, wert in (("--konzept-doc", args.konzept_doc),
                                        ("--hauptplan-doc", args.hauptplan_doc))
                 if not wert or not wert.strip()]
        if fehlt:
            return _fail("Vorfeld braucht ausdrueckliche Papier-Angaben: "
                         + ", ".join(fehlt) + " fehlt; kein Konzept = keins.")

    modell_fehler = _tafel().plan_modell_fehler(
        vars(args), pruefung_laeuft=(teil is None or bool(
            {"kontra", "treue", "gegencheck"}.intersection(teil["laeuft"]))))
    if modell_fehler:
        return _fail(modell_fehler)

    # --- Vorflug-Kontrolle: benannte Abbrueche VOR dem Graph-Lauf ----------
    # Kennung aus dem Ticket-Ordner (main() hat den Ordner schon geprueft; hier
    # wird die Kennung fuer Quittung und Kommandozeile gesetzt).
    # Plan-Dokument-Quelle: Pflicht + eindeutig. Die Bau-Freigabe des Graphen
    # bindet den Pruefwert genau dieser Dokumente; ohne sie gibt es keine
    # Freigabe. Genau EINE Quelle.
    if args.plan_doc and args.plan_docs_from:
        return _fail("--plan-doc und --plan-docs-from gleichzeitig — genau eine "
                     "Plan-Doc-Quelle angeben.")
    if teil is None and not args.plan_doc and not args.plan_docs_from:
        return _fail("weder --plan-doc noch --plan-docs-from — die Bau-Freigabe "
                     "im Graphen bindet den Pruefwert der Plan-Dokumente; ohne "
                     "sie gibt es keine Freigabe.")

    # --build-cli muss ein schreibfaehiger Zweig sein — sonst braeche build.py
    # erst tief im Lauf mit Exit 6 (EX_UNFAEHIG) ab. Vorflug-Kontrolle: hier
    # vorab benannt abweisen, gegen die LIVE-Wahrheit aus build.py.
    try:
        schreibfaehig = _schreibfaehige_clis()
    except Exception as exc:  # noqa: BLE001
        return _fail(f"Bau-CLI-Wahrheit (SCHREIBFAEHIGE_CLIS in build.py) nicht "
                     f"ladbar ({type(exc).__name__}: {exc}) — ohne sie ist die "
                     f"Schreibfaehigkeit nicht pruefbar, fail-closed.")
    pruef_cli, pruef_modell = args.build_cli, args.build_model
    if bau_neuwahl:
        pruef_cli, pruef_modell = None, None
    elif args.fortsetzen is not None:
        import model_registry
        pruef_cli, pruef_modell = wirksame_cli, model_registry.startname(wirksames_modell)
        if pruef_modell != wirksames_modell:
            print(f"[graph-starter] HINWEIS (Startname): {wirksames_modell} startet als {pruef_modell}")
    if braucht_bauer and pruef_cli is not None and pruef_cli not in schreibfaehig:
        return _fail(f"--build-cli {pruef_cli!r} ist kein schreibfaehiger "
                     f"Zweig (erlaubt: {', '.join(schreibfaehig)}; Quelle "
                     f"build.py:SCHREIBFAEHIGE_CLIS). Ein anderer Zweig braeche in "
                     f"build.py mit Exit 6 (EX_UNFAEHIG) ab, bevor gebaut wird "
                     f"(Aufruf-Vorlage §2.1). Vorab abgewiesen.")

    # Dieselbe Zugangsliste wie beim Bau, aber vor dem Start. Ein Ausfall der
    # Liste ist fail-open und laut; keine eigene Zeitgrenze fuer den Abruf.
    if braucht_bauer and pruef_modell is not None:
        try:
            from model_registry import pruefe_modellname
            modell_ok, meldung = pruefe_modellname(pruef_cli, pruef_modell)
        except Exception as exc:  # noqa: BLE001 — Registry-Systemgrenze
            print(f"[graph-starter] ⚠ Zugangsliste fuer {pruef_cli!r}, "
                  f"Modell {pruef_modell!r} nicht lesbar "
                  f"({type(exc).__name__}: {exc}) — Start ohne Namenspruefung.",
                  file=sys.stderr)
        else:
            if not modell_ok:
                return _fail(meldung)
            if meldung:
                print(f"[graph-starter] ⚠ {meldung}", file=sys.stderr)

    # SYS-HELFER-FREIGABE-01 E2 (Plan B.5): `--build-model` muss fuer den Bau
    # freigegeben sein, bevor der Graph startet. Dieselbe Bedingung wie die
    # Namenspruefung — der Plan-Knoten schreibt ueber build.py und trifft dessen
    # Freigabe-Schranke ebenso. Kein Starter-Override (Gleichwert zu
    # `--bau-freigabe-override`): wer bewusst ohne Freigabe bauen will, ruft
    # build.py mit Override direkt. Fehlt `--build-model` (None), ueberspringt
    # diese Pruefung; die bestehende Namenspruefung und die Voll-Lauf-Pflicht
    # bleiben unveraendert.
    if braucht_bauer and pruef_modell is not None:
        try:
            karte = _modellkarte()
            freigegeben = karte.bau_freigegeben(pruef_cli, pruef_modell)
        except Exception as exc:  # noqa: BLE001 — Karten-Systemgrenze
            # Anders als die Namenspruefung (dort nur ein Tippfehler-Schutz,
            # bei Registry-Ausfall fail-open) steht hier eine Erlaubnis: eine
            # unlesbare Karte darf nicht als "niemand freigegeben" oder als
            # stilles Weiterlaufen erscheinen (B.1/B.5).
            return _fail(
                f"Modell-Karte nicht lesbar ({type(exc).__name__}: {exc}) — die "
                f"Bau-Freigabe fuer {pruef_cli}/{pruef_modell} ist nicht "
                f"pruefbar, fail-closed (Plan B.5).")
        if not freigegeben:
            try:
                urteil = karte.kategorie_quelle().get(
                    (pruef_cli, pruef_modell))
                alle_bauer = karte.bau_freigegebene()
            except Exception as exc:  # noqa: BLE001 — Karten-Systemgrenze
                return _fail(
                    f"Modell-Karte nicht lesbar ({type(exc).__name__}: {exc}) — die "
                    f"Liste der Bauer fuer {pruef_cli!r} ist nicht ermittelbar, "
                    f"fail-closed (Plan B.5).")
            tokens = ("keine"
                      if urteil is None or not urteil["freigabe"]
                      else ", ".join(sorted(urteil["freigabe"])))
            je_cli = [f"{cli}/{model}" for cli, model in alle_bauer
                      if cli == pruef_cli]
            gesamt = [f"{cli}/{model}" for cli, model in alle_bauer]
            return _fail(
                f"--build-model {pruef_modell!r} (CLI {pruef_cli!r}) ist "
                f"nicht zur Bau-Freigabe zugelassen; Karten-Freigaben des Modells: "
                f"{tokens}. Freigegeben fuer diese CLI: "
                f"{', '.join(je_cli) or 'keine'}. Gesamtliste: "
                f"{', '.join(gesamt)}. Abbruch vor dem Graph-Start (Plan B.5); "
                f"kein Starter-Override — wer ohne Freigabe bauen will, ruft "
                f"build.py mit --bau-freigabe-override direkt.")

    # Weitere Vorflug-Abbrueche (SYS-GRAPH-PFLEGE-01 #1807): dieselben Pruefungen,
    # die sonst erst mitten im Lauf oder nach dem Start in der Schonfrist
    # fehlschluegen — hier vor dem Graph-Start, aus den bestehenden Quellen.
    laeuft_teil = teil["laeuft"] if teil is not None else None
    if laeuft_teil is None or {"kontra", "treue", "gegencheck",
                               "pruefung"}.intersection(laeuft_teil):
        fehler = _vorflug_native(args.native)
        if fehler:
            return _fail(fehler)
    fehler = _vorflug_plan_docs(args, ticket_nr=_nr)
    if fehler:
        return _fail(fehler)
    fehler = _vorflug_pruefer_override(args, teil)
    if fehler:
        return _fail(fehler)

    # Eingabe-Texte: der Starter ERZEUGT sie nicht, er verlangt sie.
    for flag, pfad in (("--build-task-file", args.build_task_file),
                       ("--prompt-file", args.prompt_file)):
        if pfad is not None and not os.path.isfile(pfad):
            return _fail(f"{flag} {pfad!r} existiert nicht — der Starter schreibt "
                         f"weder Auftrags- noch Prueftext, er verlangt beide als "
                         f"Eingabe (Aufruf-Vorlage §1 Schritt 4).")
    fehler = _vorflug_bau_auftrag_plan(args, teil)
    if fehler:
        return _fail(fehler)
    fehler = _vorflug_rechnerlast_zeit(args, teil)
    if fehler:
        return _fail(fehler)
    fehler = _vorflug_beispiel_auftrag_plan(args, teil)
    if fehler:
        return _fail(fehler)

    # §4-Falle: Test-Pfad muss im Bau-Ordner liegen.
    if args.build_out_dir is not None and args.test_path is not None:
        for pfad in args.test_path:
            ok, grund = _test_pfad_im_bau_ordner(args.build_out_dir, pfad)
            if not ok:
                return _fail(grund)

    # Test-Pfade muessen existieren, ausser der Bau legt sie neu an (#5342).
    fehler = _vorflug_test_pfade(args, teil)
    if fehler:
        return _fail(fehler)

    # W-b7 (K5): Plan-Auftrag. Der Starter liest und veraendert die Datei nicht;
    # er prueft nur, dass sie da ist — die Tor-Kopplung (beide scharf) ist mit
    # der KNOTEN-STEUERUNG entfallen; er wartet unaufdringlich darauf, dass der
    # Graph-Knoten eben mit dem Auftrag erreichbar ist. Keine Tor-Stellung
    # wird ersatzweise gesetzt.
    if getattr(args, "beispiel_auftrag", None) is not None:
        if not os.path.isfile(args.beispiel_auftrag):
            return _fail(f"--beispiel-auftrag {args.beispiel_auftrag!r} existiert nicht")
    if args.plan_auftrag is not None:
        if not os.path.isfile(args.plan_auftrag):
            return _fail(f"--plan-auftrag {args.plan_auftrag!r} existiert nicht — "
                         f"der Starter schreibt keinen Auftragstext, er verlangt "
                         f"ihn als Eingabe.")

    # Dieselben Form-Vertraege wie main() des Graphen, kein zweiter Parser.
    gp = _gp()
    for wert, pruefen in ((args.kern_budget_go, gp.kern_budget_go_form_fehler),
                          (args.regel_go, gp.regel_go_form_fehler)):
        if wert is not None:
            fehler = pruefen(wert)
            if fehler:
                return _fail(fehler)
    fehler = gp._beispiel_start_fehler(args, _plan_doc_liste(args))
    if fehler:
        return _fail(fehler)
    # Wie run(): Elternordner vor dem Lauf anlegen; keine Zustandsdatei schreiben.
    if args.state_out:
        try:
            Path(_abs(args.state_out)).parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return _fail(f"--state-out Elternordner nicht anlegbar: {exc}")

    # W12-C4: lesender Self-Check vor Wache und allen schreibenden Vorfluegen;
    # keine zusaetzliche Arbeit im Fenster zwischen Quittung und Prozessstart.
    _hinweis_auftrag_self_check(args, teil)

    # Starter-Wache gegen Doppelstart (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2): lebt der
    # Prozess der juengsten Quittung dieser Kennung oder ist das nicht sicher
    # ausgeschlossen, wird NICHTS geschrieben und nichts gestartet — ein Zweitstart
    # wuerde sonst den Faden des womoeglich laufenden Laufs raeumen.
    fund = _lebender_lauf(args.welle_id, args.set_id)
    if fund is not None:
        laufend, ziel = fund
        lage = ("laeuft noch (PID %s, Startzeit passt)" % laufend.get("pid")
                if ziel == "confirmed_same" else
                "ist nicht sicher beendet (PID %s lebt, aber Startzeit weicht ab "
                "oder ist nicht ermittelbar; keine eigene Endmarke)"
                % laufend.get("pid"))
        return _fail(f"Lauf {laufend.get('run_id')} der Kennung {args.welle_id} "
                     f"{lage} — kein zweiter Start, nichts geschrieben. Stand "
                     f"abfragen: graph_starter.py status --run-id "
                     f"{laufend.get('run_id')}")

    # Erst nach allen rein lesenden Vorfluegen und der Doppelstart-Wache:
    # dieser Vorflug kann eine Halte-Tafel-Protokoll-Zeile schreiben.
    # Je Start/Resume genau eine Identitaetsentscheidung vor dem Abkoppeln;
    # beide Konsumenten erhalten denselben Wert, auch bei fehlender Geltung.
    args._tafel_gilt = halte_tafel.tafel_gilt(wurzel=REPO_ROOT)
    fehler = _vorflug_regel_draft(args, teil)
    if fehler:
        return _fail(fehler)
    if args.fortsetzen is None and not args.halt_verwerfen:
        stand = _gp().faden_steuere_stand(args.checkpoint_db, args.welle_id)
        if stand.get("fehler"):
            return _fail("Faden vor dem Start nicht lesbar: " + stand["fehler"])
        if stand.get("wartender_halt_grund"):
            return _fail(stand["wartender_halt_grund"])

    lauf_id = "%s-%s" % (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S"),
                         uuid.uuid4().hex[:8])
    log_pfad = os.path.abspath(_lauf_dateiname(args.welle_id, lauf_id, "log"))
    quittung_pfad = os.path.abspath(_lauf_dateiname(args.welle_id, lauf_id, "json"))
    fehler = _vorflug_laufstart(python, log_pfad, quittung_pfad)
    if fehler:
        return _fail(fehler)

    # Erst hier darf die Rotation weiterdrehen: die Starter-Vorfluege sind
    # bestanden. Graph-eigene Tore bleiben dort; Fortsetzen zieht nie.
    if (braucht_bauer and args.fortsetzen is None
            and args.build_cli is None and args.build_model is None):
        from build import _waehle_bau_modell
        wahl_info = {}
        try:
            ausschluss = (("konto", None, args.beispiel_model)
                          if args.beispiel_model is not None else None)
            paar = (_waehle_bau_modell(wahl_info=wahl_info, ausschluss=ausschluss)
                    if ausschluss is not None else _waehle_bau_modell(wahl_info=wahl_info))
        except Exception as exc:  # noqa: BLE001 — Wahl-/Karten-Systemgrenze
            return _fail(f"Bau-Wahl nicht lesbar ({type(exc).__name__}: {exc}); "
                         "kein Graph-Start, kein Ersatzmodell.")
        if paar is None:
            from eskalation import kontingent_rueckkehr_text
            rueckkehr = ""
            if "kontingent_bis" in wahl_info:
                rueckkehr = " Kontingent-Rueckkehr: " + kontingent_rueckkehr_text(
                    wahl_info["kontingent_bis"],
                    wahl_info.get("kontingent_frueher_moeglich", False))
            return _fail("kein_modell_frei: kein bau-faehiges Modell frei; "
                         "kein Graph-Start." + rueckkehr)
        args.build_cli, args.build_model = paar
        args.wahl_grund = wahl_info["wahl_grund"]
        print(f"[graph-starter] {args.build_cli}/{args.build_model}: {args.wahl_grund}")

    # --- Genau EIN Graph-Lauf. ---
    print("[graph-starter] Graph-Lauf (gekapselte Kommandozeile) — Kennung "
          f"{args.welle_id} aus dem Ticket-Zweig.")
    # W-GRAPH-LAUF-UEBERLEBT-1 E2: nicht blockierender Start. Der Lauf haengt nicht
    # am Terminal; Zustand (läuft/tot/fertig/Halt/Fehlerende/nicht sicher bestimmbar)
    # liefert `status`.
    # M1: Die Quittung steht VOR dem Start (run_id, Ziel, Log, DB). Das Kind
    # ergaenzt PID/Startzeit und am Ende die Endmarke; der Starter schreibt nach
    # dem Start NICHT mehr hinein (kein Wettlauf zweier Schreiber).
    quittung = {
        "run_id": lauf_id, "welle_id": args.welle_id, "set_id": args.set_id,
        "pid": None, "started_at": None, "log": log_pfad,
        "checkpoint_db": (os.path.abspath(args.checkpoint_db)
                          if args.checkpoint_db else None),
        "angelegt_at": datetime.now(timezone.utc).isoformat(),
        "start_angaben": _fortsetz_angaben(args),
        "wahl_grund": args.wahl_grund,
    }
    try:
        _schreibe_json_atomar(quittung_pfad, quittung)
    except OSError as exc:
        return _fail(f"Lauf-Quittung {quittung_pfad!r} nicht schreibbar ({exc}) — "
                     f"ohne sie ist der Lauf spaeter nicht zuzuordnen; es wird "
                     f"nichts gestartet.")
    try:
        start = _starte_lauf(_graph_kommando(args), python, log_pfad)
    except StartFehler as exc:
        if not exc.aufraeumen:
            return _fail(f"Start nicht sicher bestimmbar: {exc}. Quittung: {quittung_pfad}")
        # Nur vor sicher abgewiesenem Start oder NACH nachgewiesenem Tod.
        for pfad in (quittung_pfad, _env_datei_pfad(log_pfad)):
            try:
                os.unlink(pfad)
            except FileNotFoundError:
                pass
            except OSError as fehler:
                return _fail(f"Lauf NICHT gestartet ({exc}); Aufraeumen fehlgeschlagen: {fehler}")
        return _fail(f"Lauf NICHT gestartet ({exc})")
    print(f"Lauf-ID: {lauf_id}")
    print(f"PID: {start.pid}")
    print(f"Log: {log_pfad}")
    print(f"Quittung: {quittung_pfad}")
    # Nachbesserung 2 (Audit R2, Hinweis beider Pruefer): die Umgebungs-Grenze
    # steht in der Startmeldung, nicht nur in der Doku — ohne die Angabe wüsste
    # der Aufrufer nicht, warum eine CLI im Lauf nicht gefunden wurde.
    print(_umgebungs_grenze_text(im_log=False))
    if start.gestorben:
        return _schonfrist_tod_melden(args, lauf_id, start, log_pfad,
                                      quittung_pfad)
    print("[graph-starter] 🟢 Lauf gestartet, vom Terminal geloest. Stand abfragen: "
          f"graph_starter.py status --welle-id {args.welle_id} --set-id {args.set_id} "
          f"--run-id {lauf_id}")
    _status_zeile(_REIBUNG_START)
    return 0


def _vorflug_laufstart(python, log_pfad, quittung_pfad):
    """Interpreter und Schreibwege vor der Wahl, ohne Lauf-Quittung pruefen."""
    if shutil.which(python) is None:
        return f"Interpreter {python!r} nicht vorhanden oder nicht ausfuehrbar."
    for ziel in (log_pfad, quittung_pfad):
        try:
            if os.path.exists(ziel):
                raise OSError("Lauf-Ziel ist bereits belegt")
            ordner = os.path.dirname(ziel)
            os.makedirs(ordner, exist_ok=True)
            with tempfile.TemporaryFile(dir=ordner) as probe:
                probe.write(b"Lauf-Schreibprobe")
                probe.flush()
        except OSError as exc:
            return f"Lauf-Ordner/Quittung {ziel!r} nicht schreibbar ({exc}); vor der Bau-Wahl abgewiesen."
    return None


def _schonfrist_tod_melden(args, lauf_id: str, start, log_pfad: str,
                           quittung_pfad: str) -> int:
    """Der Graph starb nachweislich IN der Start-Schonfrist (Audit R2, opus):
    laut melden statt "🟢 gestartet" — mit Log-Pfad und der Endmarke des Laufs
    (lesen kann sie nur `status`; hier wird sie zitiert, nicht geurteilt). Die
    Quittung BLEIBT: sie traegt die Endmarke; `status` macht daraus den echten
    Zustand. Exit bleibt 0 (Soll-Vertrag/Abnahme A2: die Start-Quittung liefert
    Lauf-ID/PID/Log und endet mit 0 — das Ende des Laufs ist nicht Sache des
    Starters, sondern der `status`-Abfrage)."""
    ende = _endmarke_lesen(quittung_pfad)
    # Nachbesserung 3 (Audit R3, Hinweis opus): ein Go-Halt in der Schonfrist ist
    # die geplante Pause, kein 🔴. Gleiche Regel wie `status`: Endmarke da UND
    # eigener Checkpoint (nach dem Start dieses Laufs) mit offenem Interrupt —
    # nie die Log-Endzeile als Zustandsquelle (Beispiel 6).
    if isinstance(ende, dict):
        try:
            with open(quittung_pfad, encoding="utf-8") as f:
                quittung = json.load(f)
                kind_start = (quittung or {}).get("started_at")
        except (OSError, ValueError):
            quittung = None
            kind_start = None
        db = getattr(args, "checkpoint_db", None)
        db = os.path.abspath(db) if db else None
        stand = _gp().checkpoint_stand(db, args.welle_id)
        steuere = _gp().faden_steuere_stand(db, args.welle_id)
        if (ende.get("exit_code") == 2 and not steuere["fehler"]
                and steuere["vorhanden"] and steuere["next"]
                and _stand_gehoert_zum_lauf(stand, kind_start, ende.get("finished_at"))):
            print(f"[graph-starter] ⏸ Halt noch während der Start-Schonfrist "
                  f"(PID {start.pid}; eigene Endmarke: Exit {ende.get('exit_code')}) "
                  f"— der Lauf wartet am Halt (nächster Knoten aus dem Faden: "
                  f"{', '.join(steuere['next'])}). Meldungen: {log_pfad}")
            for zeile in _go_halt_fortsetz_zeilen(
                    log_pfad, steuere.get("halt_art"), steuere.get("werte"),
                    angaben=(quittung or {}).get("start_angaben")):
                print(f"[graph-starter] {zeile}")
            return 0
    if isinstance(ende, dict):
        kenner = (f"eigene Endmarke: Exit {ende.get('exit_code')} um "
                  f"{ende.get('finished_at')}")
        marke = "🟡" if ende.get("exit_code") == 0 else "🔴"
    else:
        kenner = ("KEINE eigene Endmarke — unregelmäßig beendet (os._exit oder "
                  "Absturz, bevor der Lauf sein Ende vermerken konnte)")
        marke = "🔴"
    print(f"[graph-starter] {marke} Der Graph-Lauf endete noch während der "
          f"Start-Schonfrist (PID {start.pid}; {kenner}). "
          f"Meldungen: {log_pfad}. Stand abfragen: graph_starter.py status "
          f"--welle-id {args.welle_id} --set-id {args.set_id} "
          f"--run-id {lauf_id}")
    return 0


# ---------------------------------------------------------------------------
# status — Zustand eines Laufs: Prozess (lebt?) + Graph-Endzustand im Checkpoint
# ---------------------------------------------------------------------------
def _quittungen_laden(welle_id: str, set_id: str) -> list:
    """Alle lesbaren Lauf-Quittungen dieser Welle/dieses Sets, je mit `_pfad`.
    Eine unlesbare Datei wird uebersprungen — `status` meldet das ueber seine
    eigenen Pfade laut, hier wird nichts erfunden."""
    if not os.path.isdir(_LAUF_DIR):
        return []
    praefix = re.sub(r"[^A-Za-z0-9._-]", "_", welle_id) + "__"
    quittungen = []
    for name in os.listdir(_LAUF_DIR):
        if not (name.startswith(praefix) and name.endswith(".json")):
            continue
        if name.endswith(".env.json"):        # Parameter-JSON, keine Quittung
            continue
        pfad = os.path.join(_LAUF_DIR, name)
        try:
            with open(pfad, encoding="utf-8") as f:
                q = json.load(f)
            if q.get("welle_id") != welle_id or q.get("set_id") != set_id:
                continue
        except (OSError, ValueError, AttributeError):
            continue
        q["_pfad"] = pfad
        quittungen.append((os.path.getmtime(pfad), q))
    return quittungen


def _lade_quittung(welle_id: str, set_id: str, run_id):
    """Die Lauf-Quittung zu run_id — ohne run_id die juengste dieser Welle/dieses
    Sets. None, wenn keine (lesbare) vorhanden ist."""
    kandidaten = [(mtime, q) for mtime, q in _quittungen_laden(welle_id, set_id)
                  if not run_id or q.get("run_id") == run_id]
    if not kandidaten:
        return None
    return max(kandidaten, key=lambda k: k[0])[1]


def _naechster_lauf_start(welle_id: str, set_id: str, lauf_id, started_at,
                          eigener_pfad=None, unlesbar=None):
    """Startzeit der NAECHSTEN Lauf-Quittung derselben Welle nach diesem Lauf
    (Nachbesserung 5, Audit R6 deepseek) — obere Zuordnungsgrenze fuer einen
    Checkpoint, wenn die eigene Endmarke fehlt.

    Rueckgabe: ISO-Startzeit oder `None`, wenn keine spaetere Quittung existiert
    (dann bleibt das bisherige Verhalten: `ts >= start`). Eine spaetere Quittung
    ohne lesbare Startzeit ist kein Beleg und wird NICHT als Grenze verwendet —
    ein geratener Zeitpunkt waere schlimmer als die gemeldete Unschaerfe.

    Welle Wiederanlauf nach Tod (Bauplan W-GRAPH-R-N-T-1, E4a): die Unschaerfe wird GEMELDET statt
    verschwiegen — jede spaetere Quittung (Datei-Aenderungszeit nicht vor der
    eigenen) ohne lesbare Startzeit wird mit Dateinamen in die uebergebene Liste
    `unlesbar` eingetragen; der Aufrufer meldet sie und wertet die obere Grenze
    als unbestimmt. Die Auswertung bricht nicht ab.
    """
    eigen = _zeitpunkt_iso(started_at)
    if eigen is None:
        return None
    eigene_mtime = None
    if eigener_pfad:
        try:
            eigene_mtime = os.path.getmtime(eigener_pfad)
        except OSError:
            eigene_mtime = None
    spaeter = []
    for mtime, q in _quittungen_laden(welle_id, set_id):
        if eigener_pfad and q.get("_pfad") == eigener_pfad:
            continue
        if lauf_id and q.get("run_id") == lauf_id:
            continue
        ts = _zeitpunkt_iso(q.get("started_at"))
        if ts is not None and ts > eigen:
            spaeter.append(ts)
        elif (ts is None and unlesbar is not None
              and (eigene_mtime is None or mtime >= eigene_mtime)):
            unlesbar.append(os.path.basename(q.get("_pfad") or "?"))
    return min(spaeter).isoformat() if spaeter else None



def _status_zeile(text: str) -> None:
    print(f"[graph-starter] {text}")


def _reibung_zeile() -> None:
    _status_zeile(_REIBUNG_STATUS)


def _steuer_stand_melden(gp, steuere) -> bool:
    """Öffentlicher Faden-Stand plus frisch gelesenes Stellrad, ohne Interna."""
    if steuere["fehler"]:
        _status_zeile("Steuer-Stand nicht bestimmbar: " + steuere["fehler"])
        return False
    if not steuere["vorhanden"]:
        _status_zeile("Noch kein Faden-Stand vorhanden.")
        return True
    _status_zeile("Nächster Knoten aus dem Faden: " + ", ".join(steuere["next"]))
    name = steuere["werte"].get("steuer_profil_name")
    if name is None:
        _status_zeile("Aktives Profil fehlt im Faden — kein Profil erraten.")
        return False
    try:
        profil = gp.lade_steuer_profil(name)
    except ValueError as exc:
        _status_zeile("Aktives Profil nicht verwendbar: " + str(exc))
        return False
    vor = list(profil["halte_vor"])
    _status_zeile("Aktives Profil: %s (Haltepunkte vor: %s; nach: %s; "
                  "Datei-Stand für nächstes Fortsetzen, Aliase je Aufruf)"
                  % (name, vor, profil["halte_nach"]))
    teil = steuere["werte"].get("teil")
    if teil:
        _status_zeile("Gewählter Teil aus dem Faden: von %s bis %s%s."
                      % (teil.get("von"), teil.get("bis"),
                         (", Ende vor %s (kein Halt)" % teil["ende_vor"])
                         if teil.get("ende_vor") else ""))
    return True


def _eigene_endmarke(quittung):
    """Endmarke des eigenen Laufs oder None (W-GRAPH-STATUS-PID-1 E4).

    Nur wenn eine Quittung vorliegt, `ende` ein Dict ist und `ende.run_id` nicht
    leer und gleich `quittung.run_id` ist. Sonst None — dann gilt der Lauf nie als
    beendet (fail-safe, nie "Fehlerende" aus Zweifel)."""
    if not isinstance(quittung, dict):
        return None
    ende = quittung.get("ende")
    if not isinstance(ende, dict):
        return None
    run_id = ende.get("run_id")
    if not run_id or run_id != quittung.get("run_id"):
        return None
    return ende


_STOPP_POSIX_MELDUNG = "Stopp unter POSIX nicht unterstützt (Park #2023); nichts beendet"


def _eigene_stopp_marke(quittung):
    """Nur die Marke dieses Laufs belegt den bewussten Stopp."""
    if not isinstance(quittung, dict):
        return None
    marke = quittung.get("stopp")
    if (not isinstance(marke, dict) or not marke.get("run_id")
            or marke["run_id"] != quittung.get("run_id")):
        return None
    return marke


def _fern_fehler(grund) -> list:
    return [{"auftrag": "-", "rechner": "unbekannt", "bestaetigt": False,
             "grund": grund}]


def _fern_ziel(args, q):
    """(Ticket-Nummer oder None, Grund dafuer, Ordner mit den Akten)."""
    treffer = re.match(r"ticket-(\d+)", str(args.welle_id or ""))
    nr, nr_grund = (treffer.group(1), "") if treffer else (None, "")
    if nr is None:
        try:
            nr = _ticket_identitaet()[0]
        except (TicketOrdnerFehler, SyntaxError, ImportError, OSError) as exc:
            nr_grund = type(exc).__name__ + ": " + str(exc)
    ordner = [Path(REPO_ROOT).resolve()]
    angaben = q.get("start_angaben") if q else None
    if isinstance(angaben, list):
        wurzel = _wert_nach_schalter(angaben, "--workspace-root")
        if wurzel and Path(wurzel).resolve() not in ordner:
            ordner.append(Path(wurzel).resolve())
    return nr, nr_grund, ordner


def _fern_abbrechen(args, q, **optionen) -> list:
    """Verteilte Auftraege des Tickets abbrechen -> [ergebnis, ...].

    Eine Liste: mehrere Ergebnisse duerfen dieselbe Kennung tragen (etwa "-").

    Braucht keine Lauf-Quittung (nach einem Neustart ist der Graph tot, der
    Auftrag lebt). Nichts verteilt und Verteiler aus: leer, ohne Netz-Aufruf.
    Sagt die Stopp-Marke `fern_bestaetigt: false`, wird die Liste immer gefragt.
    """
    nr, nr_grund, ordner = _fern_ziel(args, q)
    marke = _eigene_stopp_marke(q) if q else None
    if marke and marke.get("fern_bestaetigt") is False:
        optionen["immer_fragen"] = True
    try:
        import verteiler
        if nr is None:
            if not (optionen.get("immer_fragen") or verteiler.aktiv()
                    or verteiler.offene_akten(ordner)):
                return []
            return _fern_fehler("Ticket-Nummer nicht bestimmbar (" + nr_grund + ")")
        return list(verteiler.abbrechen_ticket(nr, ordner, **optionen))
    except Exception as exc:  # Grenze: der oertliche Stopp muss trotzdem laufen
        return _fern_fehler("Abbruch-Fehler: " + type(exc).__name__)


def _fern_offen(fern) -> bool:
    return any(not e["bestaetigt"] for e in fern)


def _lauf_lebt(q) -> bool:
    """Lebte der Graph dieses Laufs, bevor der Stopp etwas angefasst hat?"""
    if (os.name != "nt" or not q or not q.get("pid") or _eigene_stopp_marke(q)
            or _eigene_endmarke(q)):
        return False
    try:
        return _pk()._marker_target_status(
            q["pid"], q.get("started_at"),
            tolerance_seconds=_STATUS_STARTZEIT_TOLERANZ_S) == "confirmed_same"
    except (SyntaxError, ImportError, OSError):
        return False


def stopp(args) -> int:
    """Bewusster harter Abbruch; kein Datei-Rückbau.

    Verteilte Auftraege zuerst (vor jedem frueheren Ruecksprung) nur abbrechen,
    ohne zu warten; dann der oertliche Teil; dann auf jedem Weg der zweite
    Durchgang, der auf das gemeldete Ende wartet. Nur sein Ergebnis zaehlt:
    bleibt darin etwas unbestaetigt, immer Exit 3.

    Nur Windows: Der Graph läuft nur dort; der POSIX-Stopp (Prozessgruppe,
    PID-Rennen zwischen Prüfung und `killpg`) ist geparkt in Ticket #2023.
    Darum verweigert `stopp` unter POSIX laut, vor Quittung, Identitätsprüfung
    und Kill. Exit 3 = „nicht sicher bestimmbar / nichts beendet“, wie die
    übrigen Nicht-Stopp-Fälle dieses Befehls.
    """
    q = _lade_quittung(args.welle_id, args.set_id, args.run_id)
    lief = _lauf_lebt(q)
    try:
        erste = _fern_abbrechen(args, q, warten=False)
    except KeyboardInterrupt:
        # Strg-C im Netz-Teil darf den oertlichen Stopp nicht verhindern.
        erste = _fern_fehler("Strg-C im ersten Durchgang")
        _status_zeile("Strg-C im Fern-Abbruch; der örtliche Stopp folgt sofort")
    zweite = []

    def nachfassen() -> list:
        if not zweite:
            zweite.append(_fern_abbrechen(args, q, melden=_status_zeile))
        return zweite[0]

    if os.name != "nt":
        _status_zeile(_STOPP_POSIX_MELDUNG)
        code = 3
    else:
        gesendet = any(e.get("gesendet") for e in erste)
        code = _stopp_oertlich(args, q, nachfassen, lief and gesendet)
    fern = nachfassen()
    _fern_stand_vermerken(args, q, not _fern_offen(fern))
    if fern:
        import verteiler
        for zeile in verteiler.abbruch_zeilen(fern):
            _status_zeile(zeile)
    if _fern_offen(fern):
        _status_zeile("nicht sicher bestimmbar — Fern-Auftrag unbestätigt; "
                      "stopp erneut aufrufen")
        return 3
    return code


def _ohne_fern_teil(args, q) -> bool:
    """Ohne Verteiler und ohne offene Akten gibt es nichts zu bestaetigen."""
    try:
        import verteiler
        return not (verteiler.aktiv()
                    or verteiler.offene_akten(_fern_ziel(args, q)[2]))
    except Exception:  # Grenze wie in _fern_abbrechen: im Zweifel unbestaetigt
        return False


def _fern_stand_vermerken(args, q, bestaetigt) -> None:
    """Ja/Nein in der Stopp-Marke: ist der Fern-Teil des Stopps bestaetigt?

    Eine alte Marke ohne das Feld bleibt bei Ja unveraendert.
    """
    if not q or not q.get("run_id"):
        return
    frisch = _lade_quittung(args.welle_id, args.set_id, q["run_id"])
    marke = _eigene_stopp_marke(frisch)
    if (not marke or marke.get("fern_bestaetigt") is bestaetigt
            or (bestaetigt and "fern_bestaetigt" not in marke)):
        return
    try:
        with open(frisch["log"], "a", encoding="utf-8") as log:
            _quittung_aktualisieren(frisch["_pfad"], log,
                                    stopp=dict(marke, fern_bestaetigt=bestaetigt))
    except (OSError, KeyError) as exc:
        _status_zeile(f"Fern-Stand nicht in der Stopp-Marke vermerkt: {exc}")


def _stopp_marke_schreiben(args, q, marke, meldung) -> bool:
    marke["fern_bestaetigt"] = _ohne_fern_teil(args, q)
    try:
        with open(q["log"], "a", encoding="utf-8") as log:
            _quittung_aktualisieren(q["_pfad"], log, stopp=marke)
            kontrolle = _lade_quittung(args.welle_id, args.set_id, q["run_id"])
            if not kontrolle or _eigene_stopp_marke(kontrolle) != marke:
                _status_zeile("Stopp-Marke nicht geschrieben; Meldungsdatei ansehen")
                return False
            print(f"[graph-starter] {meldung}", file=log, flush=True)
    except (OSError, KeyError) as exc:
        _status_zeile(f"Stopp nicht vollständig protokolliert: {exc}")
        return False
    return True


def _neue_stopp_marke(q, befund) -> dict:
    return {"run_id": q["run_id"],
            "stopped_at": datetime.now(timezone.utc).isoformat(),
            "root_pid": q["pid"], "beendet": befund["beendet"],
            "ueberlebt": befund["ueberlebt"], "verworfen": befund["verworfen"],
            "grenze": befund["grenze"]}


def _stopp_selbst_beendet(args, q, nachfassen) -> int:
    """Der Graph lebte und endete selbst wegen des ersten Abbruchs: gestoppt."""
    frisch = _lade_quittung(args.welle_id, args.set_id, q["run_id"])
    if not frisch or frisch.get("_pfad") != q.get("_pfad"):
        _status_zeile("Quittung nach dem Stopp nicht sicher lesbar; keine Stopp-Marke")
        return 3
    ende = _eigene_endmarke(frisch)
    if ende and ende.get("exit_code") == 0:
        _status_zeile("nichts zu beenden — Lauf endete regulär (Exit 0); Zustand: status")
        return 1
    grenze = ("Der Graph endete selbst nach dem Abbruch seiner Fern-Aufträge; "
              "örtlich nichts beendet")
    marke = _neue_stopp_marke(q, {"beendet": [], "ueberlebt": [], "verworfen": [],
                                  "grenze": grenze})
    marke["graph_selbst_beendet"] = True
    if not _stopp_marke_schreiben(args, q, marke, "Stopp: " + grenze):
        return 3
    if _fern_offen(nachfassen()):
        _status_zeile("örtlich beendet — " + grenze)
        return 3
    _status_zeile("gestoppt — " + grenze)
    return 0


def _stopp_oertlich(args, q, nachfassen, selbst) -> int:
    """Der oertliche Teil von `stopp`.

    `nachfassen()` ist der zweite Fern-Durchgang (nach dem oertlichen Ende); die
    Stopp-Marke steht, bevor er wartet. `selbst`: der Graph lebte und bekam im
    ersten Durchgang einen Abbruch.
    """
    if not q:
        _status_zeile("nicht sicher bestimmbar — keine Lauf-Quittung gefunden")
        return 3
    pid = q.get("pid")
    if not pid:
        _status_zeile("nicht sicher bestimmbar — Quittung nennt keine Prozess-Nummer")
        return 3
    marke = _eigene_stopp_marke(q)
    if marke:
        if "fern_bestaetigt" in marke and not _ohne_fern_teil(args, q):
            # Vor dem Warten: Strg-C dort laesst kein altes Ja stehen.
            _fern_stand_vermerken(args, q, False)
        _status_zeile(f"örtlicher Lauf seit {marke.get('stopped_at')} beendet"
                      if _fern_offen(nachfassen())
                      else f"bereits gestoppt am {marke.get('stopped_at')}")
        return 1
    ende = _eigene_endmarke(q)
    if ende:
        _status_zeile("nichts zu beenden — Lauf endete regulär "
                      f"(Exit {ende.get('exit_code')}); Zustand: status")
        return 1
    pk = _pk()
    # Erst "tot" (Beispiel B11): ein toter Lauf braucht keine exakte Startzeit.
    # Die exakte Identitätsprüfung gilt weiter für jeden lebenden Lauf.
    ziel = pk._marker_target_status(
        pid, q.get("started_at"), tolerance_seconds=_STATUS_STARTZEIT_TOLERANZ_S)
    if ziel == "dead":
        if selbst:
            return _stopp_selbst_beendet(args, q, nachfassen)
        _status_zeile("Prozess nicht mehr vorhanden — nichts zu beenden")
        return 1
    if pk._exakte_stopp_startzeit(q.get("started_at")) is None:
        _status_zeile("nicht sicher bestimmbar — Quittung trägt keine exakte Startzeit")
        return 3
    if ziel != "confirmed_same":
        _status_zeile("nicht sicher bestimmbar — Startzeit weicht ab oder "
                      "Prozess-Identität nicht lesbar")
        return 3
    befund = pk._stoppe_baum(pid, q["started_at"])
    if befund.get("hinweis"):
        _status_zeile(befund["hinweis"])
    for name in ("ueberlebt", "verworfen"):
        for prozess in befund[name]:
            _status_zeile(f"{name}: PID {prozess['pid']} — {prozess['grund']}")
    if befund["ergebnis"] != "gestoppt":
        # Nie ein Erfolg, solange ein Prozess ueberlebt oder verworfen ist.
        if (selbst and not befund["ueberlebt"] and not befund["verworfen"]
                and pk._marker_target_status(
                    pid, q["started_at"],
                    tolerance_seconds=_STATUS_STARTZEIT_TOLERANZ_S) == "dead"):
            return _stopp_selbst_beendet(args, q, nachfassen)
        _status_zeile(f"nicht sicher bestimmbar — {befund['grund']}; "
                      f"beendet: {befund['beendet']}; keine Stopp-Marke")
        return 3
    # Kind ist nachweislich tot: Quittung erneut lesen, bevor wir ihr einziger
    # Schreiber werden. Eine im Kill-Fenster geschriebene Endmarke hat Vorrang.
    frisch = _lade_quittung(args.welle_id, args.set_id, q["run_id"])
    if not frisch or frisch.get("_pfad") != q.get("_pfad"):
        _status_zeile("Quittung nach dem Stopp nicht sicher lesbar; keine Stopp-Marke")
        return 3
    ende = _eigene_endmarke(frisch)
    if ende and (not selbst or ende.get("exit_code") == 0):
        _status_zeile("Lauf endete im selben Moment regulär; keine Stopp-Marke")
        return 1
    if _eigene_stopp_marke(frisch):
        _status_zeile("bereits gestoppt am " + str(frisch["stopp"].get("stopped_at")))
        return 1
    if frisch.get("pid") != pid or frisch.get("started_at") != q["started_at"]:
        _status_zeile("Quittungs-Identität änderte sich; keine Stopp-Marke")
        return 3
    marke = _neue_stopp_marke(q, befund)
    if _eigene_endmarke(frisch):
        marke["graph_selbst_beendet"] = True
    if not _stopp_marke_schreiben(
            args, q, marke, f"Stopp: {len(befund['beendet'])} gefundene "
                            f"Prozesse beendet; {befund['grenze']}"):
        return 3
    if _fern_offen(nachfassen()):
        _status_zeile(f"örtlich beendet: {befund['beendet']}; {befund['grenze']}")
        return 3
    _status_zeile(f"{len(befund['beendet'])} gefundene Prozesse beendet und als tot "
                  f"belegt: {befund['beendet']}")
    _status_zeile(befund["grenze"])
    _status_zeile("Prozesse, die nur über einen vor oder während der Suche beendeten "
                  "Zwischenprozess am Lauf hingen, findet der Stopp nicht; "
                  "bei Zweifel Prozessliste ansehen.")
    angaben = frisch.get("start_angaben")
    bau_ordner = (_wert_nach_schalter(angaben, "--build-out-dir")
                  if isinstance(angaben, list) else None)
    if bau_ordner:
        _status_zeile("Bau-Ordner: " + bau_ordner + "; prüfen: git -C "
                      + _shell_angaben([bau_ordner]) + " status")
    else:
        _status_zeile("Bau-Ordner nicht in start_angaben vermerkt; dort git status prüfen.")
    try:
        stand = _gp().checkpoint_stand(
            args.checkpoint_db or frisch.get("checkpoint_db"), args.welle_id)
        eigener_stand = (not stand["fehler"] and stand["vorhanden"]
                         and _stand_gehoert_zum_lauf(
                             stand, q["started_at"], marke["stopped_at"]))
        if stand["fehler"]:
            _status_zeile("Checkpoint nicht lesbar: " + str(stand["fehler"]))
        _status_zeile("Letzter abgeschlossener Knoten: "
                      + (str(stand["letzter_knoten"]) if eigener_stand
                         else "kein eigener Checkpoint nachgewiesen"))
    except (SyntaxError, ImportError, OSError) as exc:
        _status_zeile(f"Letzter abgeschlossener Knoten nicht lesbar: {exc}")
    _status_zeile("Neustart im selben Ordner; unfertige Dateien im Bau-Ordner zuerst "
                  "sichten. Nichts aufgeräumt oder zurückgeschrieben; "
                  "Fortsetzen nach hartem Stopp ist ungemessen.")
    return 0


def _hinweis_teilende_im_faden(gp, werte) -> bool:
    """Endete der Faden mit unlesbarem Bericht/ungesichteten Hinweisen vor Abschluss?
    Auch ein Router-`go` nach NO-GO kann dieses Teil-Ende erreichen. Wie in
    `graph_prototype_w_graph2.main()`, nur aus den Faden-Werten gelesen —
    bis auf `not _naechste` (kein Knoten mehr offen): das muss der Aufrufer
    selbst sichern, heute durch den Guard `stand["ende"]` in `status`."""
    w = werte or {}
    return bool(
        not w.get("abbruch_grund") and not w.get("abschluss_ergebnis")
        and ((w.get("pruefen_verdict") == "GO"
              and w.get("pruefen_returncode") == 0)
             or gp._router_urteil_bindet_nicht(w))
        and gp._teile.station_lief(w.get("teil"), "pruefung")
        and gp._abschluss_bereit(w)
        and (gp._hinweise_unlesbar(w)
             or w["pruefen_report"].get("router_lektuere_noetig") is True))


def status(args) -> int:
    """Zustand eines Laufs aus Quittung, Prozess und Faden (W-GRAPH-ABSCHLUSS-
    KNOTEN-1 E2: ohne die frühere Tafel-Datei). `args` traegt welle_id, set_id, run_id und
    checkpoint_db; weitere Felder (z. B. aus aelteren Aufrufern) bleiben unbeachtet."""
    pk = _pk()
    quittung = _lade_quittung(args.welle_id, args.set_id, args.run_id)
    if not quittung:
        _status_zeile(f"Lauf {args.run_id or '(juengster)'} der Welle {args.welle_id}: "
                      f"Zustand nicht sicher bestimmbar — keine Lauf-Quittung gefunden.")
        return 3
    pid, started_at, log = quittung.get("pid"), quittung.get("started_at"), quittung.get("log")
    lauf_id = quittung.get("run_id")
    _status_zeile(f"Lauf-ID: {lauf_id} · PID: {pid}" + (f" · Log: {log}" if log else ""))
    fehlende_env = (quittung or {}).get("env_fehlt") or []
    if fehlende_env:
        _status_zeile("Hinweis: gelesene Steuer-Variable(n) fehlten in der Umgebung "
                      "dieses Laufs: " + ", ".join(fehlende_env)
                      + " (nur Namen, keine Werte).")

    if not pid:
        _status_zeile("Zustand: nicht sicher bestimmbar — die Quittung nennt keine "
                      "Prozess-Nummer (das Kind hat den Start noch nicht quittiert). "
                      "Es wird nichts geändert.")
        return 3

    ziel = pk._marker_target_status(
        pid, started_at, tolerance_seconds=_STATUS_STARTZEIT_TOLERANZ_S)
    stopp_marke = _eigene_stopp_marke(quittung)
    if (ziel in ("dead", "unsafe") and stopp_marke
            and (stopp_marke.get("graph_selbst_beendet")
                 or not _eigene_endmarke(quittung))):
        import verteiler
        nr, _, ordner = _fern_ziel(args, quittung)
        offen = list(verteiler.gemerkt(ordner, nr))
        # Marken ohne das Feld (vor dieser Aenderung) zaehlen nur die Dateien.
        if offen or stopp_marke.get("fern_bestaetigt") is False:
            _status_zeile("Zustand: nicht sicher bestimmbar — örtlich beendet, ein Fern-Auftrag "
                          "ist unbestätigt (stopp erneut aufrufen)"
                          + (": " + ", ".join(str(p) for p in offen) if offen else ""))
            return 3
        _status_zeile("Zustand: gestoppt "
                      f"({len(stopp_marke['beendet'])} gefundene Prozesse beendet; "
                      "nicht gefundene Waisen möglich)")
        return 1
    if ziel == "confirmed_same":
        _status_zeile("Zustand: läuft (Prozess lebt, Startzeit passt).")
        try:
            gp = _gp()
        except (SyntaxError, ImportError) as exc:
            _status_zeile(f"Faden nicht lesbar: Graph-Datei nicht ladbar "
                          f"({type(exc).__name__}: {exc})")
            return 3
        steuere = gp.faden_steuere_stand(
            args.checkpoint_db or (quittung or {}).get("checkpoint_db"), args.welle_id)
        return 0 if _steuer_stand_melden(gp, steuere) else 3
    # W-GRAPH-STATUS-PID-1 E4: bei lebender, nicht passender Nummer (`unsafe`)
    # zaehlt die eigene Endmarke des Laufs; ohne sie bleibt es "nicht sicher".
    if ziel != "dead" and not (ziel == "unsafe" and _eigene_endmarke(quittung)):
        _status_zeile("Zustand: nicht sicher bestimmbar — der Prozess-Check ist nicht "
                      "eindeutig (PID lebt, aber Startzeit weicht ab oder ist nicht "
                      "ermittelbar). Es wird nichts geändert.")
        return 3

    try:
        gp = _gp()
    except (SyntaxError, ImportError) as exc:
        ende = _eigene_endmarke(quittung)
        _status_zeile("Prozess beendet"
                      + (f"; eigene Endmarke mit Exit {ende.get('exit_code')}"
                         if ende else "; ohne eigene Endmarke") + ".")
        _status_zeile(f"Faden nicht lesbar: Graph-Datei nicht ladbar "
                      f"({type(exc).__name__}: {exc})")
        return 3
    db = args.checkpoint_db or (quittung or {}).get("checkpoint_db")
    stand = gp.checkpoint_stand(db, args.welle_id)
    if stand["fehler"]:
        _status_zeile("Zustand: nicht sicher bestimmbar (Checkpoint nicht lesbar: "
                      f"{stand['fehler']}) — es wird nichts geändert.")
        return 3
    ende = (quittung or {}).get("ende")
    if ziel == "unsafe":
        ende = _eigene_endmarke(quittung)
    # Thread = Welle, NICHT Lauf. Beide Zeitgrenzen beachten, insbesondere
    # einen spaeteren Nachfolger nicht als Ausgang dieses Laufs werten.
    # Nachbesserung 5 (Audit R6 deepseek bindend): fehlt die eigene Endmarke,
    # tritt der Start der naechsten Lauf-Quittung derselben Welle an ihre Stelle.
    spaeterer_start = None
    startzeit_unlesbar = []
    if ende is None and started_at:
        spaeterer_start = _naechster_lauf_start(
            args.welle_id, args.set_id, lauf_id, started_at,
            (quittung or {}).get("_pfad"), unlesbar=startzeit_unlesbar)
    # Welle Wiederanlauf nach Tod (Bauplan W-GRAPH-R-N-T-1, E4a): laut melden, nicht verwenden, nicht abbrechen.
    for name in startzeit_unlesbar:
        _status_zeile(f"Hinweis: spätere Lauf-Quittung {name}: Startzeit nicht "
                      f"lesbar — nicht als Grenze verwendet.")
    grenze_unbestimmt = bool(startzeit_unlesbar)
    obergrenze = (ende.get("finished_at") if isinstance(ende, dict)
                  else spaeterer_start)
    eigener_stand = (not stand["fehler"] and stand["vorhanden"]
                     and _stand_gehoert_zum_lauf(stand, started_at, obergrenze))
    # "Fremder Nachfolger": der neueste Checkpoint entstand erst NACH dem Start
    # des naechsten Laufs derselben Welle — er ist diesem Lauf nicht zuordenbar.
    stand_ts = _zeitpunkt_iso(stand.get("ts"))
    fremd_nachfolger = bool(
        not eigener_stand and spaeterer_start and not stand["fehler"]
        and stand["vorhanden"] and stand_ts is not None
        and stand_ts > _zeitpunkt_iso(spaeterer_start))
    if (quittung and started_at and not stand["fehler"] and stand["vorhanden"]
            and not eigener_stand):
        _status_zeile("Hinweis: der Checkpoint-Stand der Welle stammt aus einem "
                       "anderen Lauf (ausserhalb der Lebenszeit dieses Laufs"
                      + (f"; naechster Lauf dieser Welle ab {spaeterer_start}"
                         if spaeterer_start else "")
                      + ") — er wird nicht als dessen Ausgang gewertet.")

    if ende is not None:
        rc = ende.get("exit_code")
        steuere = gp.faden_steuere_stand(
            args.checkpoint_db or (quittung or {}).get("checkpoint_db"),
            args.welle_id)
        if rc == 2 and eigener_stand and not steuere["fehler"] and steuere["next"]:
            _halt_name = ("Antwort-Halt" if steuere.get("halt_art") == "dynamisch"
                          else "geplante Pause")
            _status_zeile("Zustand: Halt — der Lauf wartet am Halt (nächster Knoten "
                          "aus dem Faden: %s; %s)."
                          % (", ".join(steuere["next"]), _halt_name))
            _reibung_zeile()
            if not _steuer_stand_melden(gp, steuere):
                return 3
            for zeile in _go_halt_fortsetz_zeilen(
                    log, steuere.get("halt_art"), steuere.get("werte"),
                    angaben=(quittung or {}).get("start_angaben")):
                _status_zeile(zeile)
            return 2
        if rc != 0:
            grund = stand["abbruch_grund"] if eigener_stand else None
            text = (f"Zustand: Fehlerende — der Lauf endete mit Fehlercode {rc}"
                    + (f", Abbruchgrund: {grund}" if grund else "")
                    + (f". Meldungen: {log}" if log else ""))
            _status_zeile(text)
            maengelstand_bekannt = bool(
                eigener_stand and not steuere["fehler"] and steuere["vorhanden"])
            werte = (steuere.get("werte") or {}) if maengelstand_bekannt else {}
            station = _tafel().station_knoten(stand.get("letzter_knoten")) if eigener_stand else None
            maengel = werte.get("e2_maengel") or []
            if station is None and maengel:
                station = "bau"
            if station in gp.ERBE_AB_STATIONEN:
                zusatz = ("Start-Angaben aus der Quittung, bei gleichem Plan-Stand "
                          "offene Mängel aus dem Vorlauf übernommen")
            else:
                zusatz = ("Start-Angaben aus der Quittung; offene Mängel werden nicht "
                          "übernommen (erbt nur ab bau); im Faden: "
                          + ("nicht bestimmbar (Stand nicht lesbar oder nicht diesem Lauf zuordenbar)"
                             if not maengelstand_bekannt else
                             "%d Mängelblöcke" % len(maengel) if maengel else "keine"))
                if station is None:
                    zusatz += "; Station selbst waehlen"
            _status_zeile("Neustart: python scripts/graph_starter.py --von %s (%s)" %
                          (station or "<station>", zusatz))
            _reibung_zeile()
            return 1
        if eigener_stand and stand["ende"]:
            if not steuere["fehler"] and _hinweis_teilende_im_faden(
                    gp, steuere.get("werte")):
                # Fail-closed (WFB-AUDIT-00): offene Lektuere, kein Abschluss.
                grund = ("Prüf-Bericht nicht lesbar"
                         if gp._hinweise_unlesbar(steuere["werte"])
                         else "Prüf-Funde vor der Landung einordnen")
                _status_zeile("Zustand: fertig — Teil-Ende vor abschluss_node "
                              "(%s); nach Lesen des Rohbefunds `--von landung`." % grund)
                _reibung_zeile()
                return 0
            _status_zeile("Zustand: fertig — der Graph hat sein Ende erreicht.")
            _reibung_zeile()
            return 0
        # SYS-GRAPH-PFLEGE-01 E3: Exit 0 mit offenem `next` genau am Ende des
        # gewaehlten Teils (Faden-Feld `teil`) ist ein geordnetes Ende, kein
        # Fehlerende und kein Halt.
        teil = (steuere.get("werte") or {}).get("teil") or {}
        if (eigener_stand and not steuere["fehler"] and teil.get("ende_vor")
                and list(steuere["next"]) == [teil["ende_vor"]]):
            _status_zeile("Zustand: fertig — Teil-Ende vor %s (von %s bis %s)."
                          % (teil["ende_vor"], teil.get("von"), teil.get("bis")))
            _reibung_zeile()
            return 0
        if eigener_stand:
            _status_zeile("Zustand: Fehlerende — der Lauf meldete Erfolg, aber der "
                          f"Graph hat sein Ende nicht erreicht (zuletzt abgeschlossener "
                          f"Knoten: {stand['letzter_knoten'] or 'keiner'})."
                          + (f" Meldungen: {log}" if log else ""))
            _reibung_zeile()
            return 1
        _status_zeile("Zustand: fertig — eigener Abschluss des Laufs (Endmarke); ein "
                      "eigener Graph-Checkpoint dieses Laufs liegt nicht vor.")
        _reibung_zeile()
        return 0

    if grenze_unbestimmt:
        _status_zeile("Zustand: tot — Prozess nachweislich beendet, ohne eigene Endmarke "
                      "(letzter Schritt: nicht sicher zuordenbar — die obere Grenze "
                      "ist unbestimmt, weil eine spätere Quittung ohne lesbare "
                      "Startzeit vorliegt; ein womöglich fremder Knoten wird nicht "
                      "eingetragen).")
    elif fremd_nachfolger:
        _status_zeile("Zustand: tot — Prozess nachweislich beendet, ohne eigene Endmarke "
                      "(letzter Knoten: nicht sicher zuordenbar — der neueste Checkpoint "
                      "stammt aus einem spaeteren Lauf derselben Welle).")
    else:
        _status_zeile("Zustand: tot — Prozess nachweislich beendet, ohne eigene Endmarke "
                      + (f"(zuletzt abgeschlossener Knoten: {stand['letzter_knoten']})."
                         if eigener_stand and stand["letzter_knoten"]
                         else "(kein eigener Checkpoint dieses Laufs)."))
    _reibung_zeile()
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="graph_starter",
        description="Vorflug-Kontrolle + gekapselte Kommandozeile fuer einen "
                    "produktiven Bau-Graph-Lauf (prueft Werte + reicht sie durch, "
                    "erzeugt sie nicht). Laeuft nur im Ticket-Ordner; die Kennung "
                    "ticket-<nr> folgt aus dem Zweig.")
    p.add_argument("--konzept-doc", default=None,
                   help="Konzept-Papier; ausdruecklich 'keins' ohne Konzept. Pflicht, wenn die Station `treue` im Teil liegt (Voll-Lauf: immer).")
    p.add_argument("--hauptplan-doc", default=None,
                   help="Hauptplan-Papier. Pflicht, wenn die Station `treue` im Teil liegt (Voll-Lauf: immer).")
    # Plan-Dokument-Quelle (genau eine): direkt wiederholbar oder als Listendatei.
    p.add_argument("--plan-doc", action="append", default=[],
                   help="Plan-Dokument (wiederholbar) — wird zur Graph-Planliste "
                        "(--plan-docs). Pflicht im Voll-Lauf und fuer die "
                        "Stationen des Teils, die sie in der Tafel "
                        "`scripts/graph_teile.py` fuehren — plan (nur mit "
                        "--plan-auftrag), kontra, gegencheck und pruefung; "
                        "XOR --plan-docs-from; optional nur, wenn keine dieser "
                        "Stationen im Teil liegt (z. B. --von bau --bis test); ein "
                        "angegebenes Papier bindet den Pruefwert gegen Aenderung im Lauf. "
                        "Der Bau-Auftrag "
                        "(--build-task-file) darf ein gebundenes Plan-Papier als "
                        "Schreib-Ziel nicht fuehren: steht es im Block "
                        "'Beruehrte Dateien', weist der Starter ihn vorab ab; "
                        "ohne Block weist jede Nennung ab (ein leerer Block "
                        "genuegt); eine lesende Nennung im Fliesstext ist frei "
                        "(#5342).")
    p.add_argument("--plan-docs-from", dest="plan_docs_from", default=None,
                   help="Datei mit einem Plan-Doc-Pfad je Zeile (Alternative zu "
                        "--plan-doc) — an den Graphen als --plan-docs-from.")
    # Graph-Lauf-Eingaben.
    # Pflicht (SYS-GRAPH-PFLEGE-01 E3): im Voll-Lauf die fuenf Angaben unten
    # (`main` meldet fehlende wie argparse), im Teil nur was die Stationen
    # brauchen (Tafel `graph_teile`).
    p.add_argument("--von", default=None, choices=_tafel().STATIONEN,
                   metavar="STATION",
                    help="Neuer Lauf ohne --fortsetzen: --von <station> "
                         "(Start-Angaben kommen aus der Quittung). Erste Station "
                         "des Teils (%s; Vorgabe plan) — an den "
                        "Graphen durchgereicht, wenn gesetzt. Nach einem "
                        "Teil-Ende (Pruef-Bericht nicht lesbar, Ende vor "
                        "abschluss_node) startet der Router nach Lesen des Rohbefunds "
                        "mit `--von landung`."
                        % " ".join(_tafel().STATIONEN))
    p.add_argument("--bis", default=None, choices=_tafel().STATIONEN,
                   metavar="STATION",
                   help="Letzte Station des Teils (Vorgabe landung) — an den "
                        "Graphen durchgereicht, wenn gesetzt; das Teil-Ende ist "
                        "kein Halt (Exit 0). Auch ein Voll-Lauf endet bei "
                        "fehlendem/unlesbarem Pruef-Bericht als Teil-Ende "
                        "vor abschluss_node (Station "
                        "landung); dann `--von landung`.")
    p.add_argument("--halt-verwerfen", dest="halt_verwerfen", action="store_true",
                   help="Einen wartenden Halt derselben Kennung ausdruecklich "
                        "verwerfen und neu anfangen — an den Graphen "
                        "durchgereicht, wenn gesetzt.")
    p.add_argument("--build-model", default=None,
                   help="Bau-Modell (aus model_registry; build.py prueft den Namen).")
    p.add_argument("--build-task-file", default=None,
                   help="Auftragstext-Pfad (Eingabe — wird NICHT erzeugt).")
    p.add_argument("--prompt-file", default=None,
                   help="Audit-Prüftext (nicht der Plan-Prüftext), Pfad "
                        "(Eingabe — wird NICHT erzeugt).")
    p.add_argument("--build-out-dir", default=None,
                   help="Absoluter Bau-Ordner (--test-path muss darin liegen, §4).")
    p.add_argument("--test-path", action="append", default=None,
                   help="Ein oder mehrere Test-Pfade; je Pfad --test-path wiederholen. Jeder muss INNERHALB --build-out-dir liegen (§4) und existieren, sobald die Station `test` im Teil liegt; ein fehlender Pfad ist nur erlaubt, wenn der Bau laeuft und ihn der Bau-Auftrag (relativ zu --build-out-dir, nur als ganzer Pfad) oder --beispiel-test nennt (#5342).")
    p.add_argument("--state-out", default=None, help="Zustandsdatei (empfohlen).")
    p.add_argument("--workspace-root", dest="workspace_root", default=None,
                   help="OPTIONAL (W-FREMDKOPIE-2): Werkstueck-Baum, der gebaut "
                        "und geprueft wird; die Plan-Papiere bleiben im "
                        "Steuer-Ordner (setzt --plan-im-steuerordner mit).")
    p.add_argument("--build-cli", default=None,
                   help="Bau-CLI und --build-model gemeinsam angeben oder beide weglassen "
                        "(dann einmalige gemeinsame Bau-Wahl); erlaubt sind die schreibfaehigen "
                        "Zweige aus build.py:SCHREIBFAEHIGE_CLIS.")
    p.add_argument("--pruefer-override", action="append", metavar="SLOT=CLI:MODEL",
                   help="65-t1124 / 65-t1136: ausdruecklicher Pruefer je Slot.")
    p.add_argument("--native", default="claude",
                   help="Eigene Familie; gegencheck.py waehlt zwei Pruefer aus zwei verschiedenen Familien (Default claude).")
    # Halt-/Fortsetz-/Checkpoint — NUR durchgereicht, wenn gesetzt (sonst
    # Graph-Default).
    p.add_argument("--steuer-profil", dest="steuer_profil", default=None, metavar="NAME",
                   help="Profil-Name aus config/steuer_profil.json — an den "
                        "Graphen durchgereicht, wenn gesetzt; ohne Angabe gilt "
                        "`standard`. Das Stellrad je Lauf (Z8); beim Fortsetzen "
                        "wird es neu gelesen.")
    p.add_argument("--pruef-stufe", dest="pruef_stufe", default=None,
                   choices=_pruef_stufe.STUFEN, metavar="STUFE",
                   help="Pruef-Stufe dieses Laufs (%s, SYS-PRUEF-MASS-01 W1) — "
                        "an den Graphen durchgereicht, wenn gesetzt; ohne Angabe "
                        "wird nichts durchgereicht (der Graph erzeugt keine Stufe)."
                        % "/".join(_pruef_stufe.STUFEN))
    p.add_argument("--fuellstand", dest="fuellstand", default=None, metavar="WERT_QUELLE",
                   help="Gemessener Kontext-Fuellstand \"<Wert · Quelle>\" fuer die Uebergabe; "
                        "an den Graphen durchgereicht, wenn gesetzt, sonst steht die Marke offen.")
    p.add_argument("--hans-go", default=None,
                   help="Hans-Go für weitere neue Prüffassungen; unverändert an den Graphen.")
    p.add_argument("--kern-budget-go", dest="kern_budget_go", default=None,
                   metavar="'JJJJ-MM-TT WORTLAUT'",
                   help="Hans' Kern-Budget-Go im Wortlaut — an den Graphen "
                        "durchgereicht, wenn gesetzt (Commit-Zeile "
                        "'Kern-Budget-Go: <Wert>'); der Starter erzeugt keins.")
    p.add_argument("--regel-go", dest="regel_go", default=None,
                   metavar="'JJJJ-MM-TT WORTLAUT'",
                   help="Hans' Go am Regel-Halt (4) vor der Landung (SYS-"
                        "GRAPH-PFLEGE-01 E1) — an den Graphen durchgereicht, "
                        "wenn gesetzt (Form '<JJJJ-MM-TT> <Hans-Wortlaut>', "
                        "geprueft im Graphen; je Loeschung/Schnitt muss der "
                        "Wortlaut 'Loeschung <pfad>' bzw. 'Schnitt <pfad>' "
                        "enthalten); der Starter erzeugt keins.")
    p.add_argument("--vorfeld-tor", dest="vorfeld_tor", choices=("scharf", "aus"),
                   default=None,
                   help="ALIAS (R4/R13) an den Graphen durchgereicht, wenn "
                        "gesetzt. 'aus' ist Kurzform fuer `--von bau` (jede "
                        "Welle, laut); zusammen mit `--von`/`--bis` ein Abbruch; "
                        "'scharf' aendert nichts.")
    p.add_argument("--plan-auftrag", dest="plan_auftrag", default=None,
                   metavar="PFAD",
                   help="Auftrags-Datei fuer den Plan-Schreib-Knoten (W-b7) — an "
                        "den Graphen durchgereicht, wenn gesetzt; Eingabe, wird "
                        "nicht gelesen und nicht erzeugt. --plan-doc nennt das "
                         "Ziel des Entwurfs.")
    p.add_argument("--plan-modell", default=None, metavar="MODELL|keins",
                   help="Plan-Autor: Pflicht ohne --plan-auftrag bei Kontra/Treue/Plan-Gegencheck (auch Voll-Lauf).")
    p.add_argument("--plan-modell-grund", default=None, metavar="WORTLAUT",
                   help="Pflicht genau bei --plan-modell keins; steht im Wortlaut in der Lauf-Zeile.")
    p.add_argument("--fortsetzen", default=None, metavar="ANTWORT",
                    help="Anderer Teil: neuer Lauf ohne --fortsetzen mit --von <station> "
                         "(Start-Angaben kommen aus der Quittung). "
                         "An den Graphen durchgereicht, wenn gesetzt. Der Wert "
                        "(z.B. go / go:<plan_fp>) kommt vom Menschen; der Starter "
                         "erzeugt keinen Go-Wert.")
    p.add_argument("--beispiel-auftrag", default=None, metavar="PFAD")
    p.add_argument("--beispiel-test", action="append", default=None, metavar="PFAD")
    p.add_argument("--beispiel-cli", default=None)
    p.add_argument("--beispiel-model", default=None)
    p.add_argument("--checkpoint-db", dest="checkpoint_db", default=None,
                   help="Ablageort der Checkpoint-Datenbank — an den Graphen "
                        "durchgereicht, wenn gesetzt (sonst Graph-Default).")
    p.add_argument("--python", default=None,
                   help="Python-Interpreter fuer die Unterprozesse (Default sys.executable).")
    p.set_defaults(func=starte)
    return p


def build_status_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="graph_starter status",
        description="Zustand eines gestarteten Graph-Laufs: läuft / tot / gestoppt / fertig / "
                    "Halt / Fehlerende / nicht sicher bestimmbar — aus "
                    "Lauf-Quittung, Prozess und Faden.")
    p.add_argument("--welle-id", default=None,
                   help="Kennung; ohne Angabe ticket-<nr> aus dem Zweig des Ordners.")
    p.add_argument("--set-id", default=None,
                   help="Kennung; ohne Angabe ticket-<nr> aus dem Zweig des Ordners.")
    p.add_argument("--run-id", default=None,
                   help="Lauf-ID aus der Start-Rückgabe; ohne Angabe der jüngste Lauf.")
    p.add_argument("--checkpoint-db", dest="checkpoint_db", default=None,
                   help="Checkpoint-Datenbank des Laufs (Default: Wert der Quittung).")
    p.set_defaults(func=status)
    return p


def build_stopp_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="graph_starter stopp",
        description="Bewusster harter Stopp gefundener Lauf-Prozesse nach "
                    "Identitätsprüfung. Kein Rückbau von Dateien. Nur unter "
                    "Windows; unter POSIX verweigert der Befehl laut und "
                    "beendet nichts (Park #2023).")
    p.add_argument("--run-id", default=None, help="Lauf-ID; sonst jüngster Lauf.")
    p.add_argument("--checkpoint-db", default=None,
                   help="Checkpoint-Datenbank; sonst aus der Quittung.")
    p.set_defaults(func=stopp, welle_id=None, set_id=None)
    return p


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv in (["--help"], ["-h"]):
        build_parser().print_help()
        return 0
    if argv and argv[0] == _LAUF_INTERN:
        return _lauf_intern(argv[1:])
    if argv and argv[0] in ("status", "stopp"):
        parser = build_status_parser() if argv[0] == "status" else build_stopp_parser()
        args = parser.parse_args(argv[1:])
        if args.welle_id is None or args.set_id is None:
            try:
                _nr, kennung = _ticket_identitaet()
            except TicketOrdnerFehler as exc:
                return _fail(str(exc))
            args.welle_id = args.welle_id or kennung
            args.set_id = args.set_id or kennung
        return args.func(args)
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Ticket-Ordner wird VOR dem Lesen der
    # Kommandozeile geprueft — auch ein Aufruf im alten Stil (mit Kennung und
    # Datei-Liste) bekommt so die Meldung zum Ticket-Ordner, keinen
    # argparse-Fehler.
    try:
        _ticket_identitaet()
    except TicketOrdnerFehler as exc:
        return _fail(str(exc))
    parser = build_parser()
    args = parser.parse_args(argv)
    # Ohne Vorgaben enthaelt der zweite Parser-Durchgang nur ausdrueckliche
    # Angaben. argparse selbst loest auch --flag=wert und Abkuerzungen auf;
    # ein Wertvergleich koennte ausdruecklich genannte Vorgaben nicht erkennen.
    for action in parser._actions:
        action.default = argparse.SUPPRESS
    ausdruecklich = vars(parser.parse_args(argv))
    args.ausdruecklich = {action.option_strings[0] for action in parser._actions
                         if action.option_strings and action.dest in ausdruecklich}
    # Voll-Lauf (kein --von/--bis, kein `--vorfeld-tor aus`): die vier
    # Auftrags-/Test-Angaben sind Pflicht, die Meldung kommt von argparse. Im Teil prueft
    # `starte` nach der Tafel.
    if (args.von is None and args.bis is None and args.vorfeld_tor != "aus"
            and args.fortsetzen is None):
        _voll_lauf_pflicht(parser, args)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
