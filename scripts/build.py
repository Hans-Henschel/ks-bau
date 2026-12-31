#!/usr/bin/env python3
"""build — das BAU-PRINZIP (SYS-NEUTRAL, W-NEU-ADAPTER-SLIM-1). Reine Stdlib.

Spiegelbild zu gegencheck.py: gegencheck ist das REVIEW-Prinzip obendrauf auf dem
Mechanismus (cli_adapter.py), build ist das BAU-Prinzip obendrauf. build laesst EIN
fremdes Modell Datei(en) SELBST erzeugen (SYS-BUILD-ENVELOPE-01): das Modell bekommt
den Zielordner genannt, schreibt selbst und meldet nur noch die Liste der angefassten
Pfade — build wertet diese Quittung aus und schreibt selbst NICHTS mehr.

Kern-Trennung (wie gegencheck): cli_adapter = Mechanismus (headless, sicher, Secret-
Riegel, Timeout, Prompt via stdin). build = Politik: baut den Bau-Prompt (Aufgabe +
strikte Format-Anweisung mit --out-dir), ruft den Adapter, extrahiert die Pfad-Quittung
zwischen den Markern und prueft die gemeldeten Pfade.

BEWUSST MINIMAL bei der HAERTUNG — kein package_sha256, kein Journal, kein
Rollback. Und KEIN Wiederaufsetzen: es gibt keinen Job-Status, der einen Lauf
ueberlebt (keine Job-Registry, keine Warteschlange, keine Adoption fremder
Laeufe) — ein Abbruch heisst neuer Lauf. Ablauf: Prompt bauen -> Modell rufen ->
Quittung parsen -> gemeldete Pfade pruefen -> Bericht. Das ist der schlanke
Gegenpart zum harten backend_adapter.py.

PRAEZISIERUNG (W-NEU-ADAPTER-ZUSTAND-1, 2026-07-27): "minimal" heisst NICHT
"blind". Waehrend des Laufs fuehrt der Adapter sehr wohl Zustand — lauf-lokal:
build ruft cli_adapter.py ueber adapter_puls.warte_beobachtet() mit einer
eigenen Puls-Datei, liest sie im Takt mit und meldet `arbeitet`/`steht`/
`blockiert` auf stderr; drei ZUSTANDS-Riegel (Signal · Wiederholung · Stille)
brechen mit benanntem Grund ab, der als `meta.abbruch_grund` in der
Fehlermeldung landet. Kein Riegel misst die Gesamt-Laufzeit, und `--timeout` ist
ab Werk 0 (aus) — der Einsatzbereich dieses Wegs ist derselbe wie bei den
CLI-eigenen Subs, SCHWERES UND LANGES BAUEN EINGESCHLOSSEN (Hans 2026-07-24).
Wer diesen Docstring als Beleg zitiert (z. B.
Archiv:vorhaben/BAUPLAN_Bausystem_Zustandsmaschine_LangGraph.md,
W-GRAPH-1-Zeile), zitiert genau diese Trennung: Haertung + Wiederaufsetzen sind
draussen, Beobachtbarkeit ist drin.

Geheimnis: build verlaesst sich auf cli_adapters beidseitigen Secret-Riegel (dessen
Exit 3 => KEIN Output). KEINE eigenen Secret-Scans.

Ablauf (fail-closed an jeder Stufe):
  0. Faehigkeits-Riegel: --cli muss schreibfaehig sein (SCHREIBFAEHIGE_CLIS =
      opencode, claude, agy UND pi). Ein Zweig AUSSERHALB dieser Menge bricht VOR
      dem Modell-Lauf ab (Exit 6, EX_UNFAEHIG).
  1. --task-file lesen (Bau-Aufgabe in Prosa).
  2. Bau-Prompt = Aufgabe + strikte Format-Anweisung (mit --out-dir) -> temp-Datei.
  3. cli_adapter.py run rufen (via run_adapter-Seam) — BEOBACHTET, mit
     lauf-lokaler Puls-Datei (adapter_puls.warte_beobachtet): waehrend des
     Laufs meldet eine Fortschrittszeile auf stderr `arbeitet`/`steht`/
     `blockiert`. Adapter-Exit auswerten:
       Exit 3 (Secret) => klar melden, Exit 4 (EX_SECRET hier).
       Exit != 0       => Lauf-Fehler, Exit 1 — die Quittung wird trotzdem
                          gelesen (falls stdout JSON traegt) und der benannte
                          Grund (meta.abbruch_grund, z.B. `kontingent_erschoepft`)
                          steht in der Fehlermeldung.
  4. raw_output -> Quittung zwischen <<<KS_BUILD_BEGIN>>> und <<<KS_BUILD_END>>>
     extrahieren, json.loads, files-Liste (nur Pfade; ein geliefertes 'content'
     wird ignoriert und NICHT geschrieben). Keine Marker / kaputt / leer => Exit 3.
  5. --out-dir muss gesetzt und nicht-leer sein (leer/nur Leerraum/None => Exit 5,
     VOR dem Modell-Aufruf; Path("") waere sonst still das Arbeitsverzeichnis).
     ZUSAETZLICH als echtes Tor gesperrt (VOR dem Modell-Aufruf): --out-dir darf
     NICHT im Hauptordner (Bau-System-`main`) liegen — geprueft mit
     dem GETEILTEN Kern scripts/hooks/checks/mainfolder.py (is_main_target); Treffer => Exit 5
     (EX_PATH). Kern nicht ladbar => fail-closed (Exit 5).
  6. Pfad-Sicherheit je GEMELDETEM path: relativ, kein absoluter Pfad, keine
     '..'-Traversal, muss real unter --out-dir landen. Da build.py selbst nicht
     mehr schreibt, ist das KEIN Tor mehr, sondern ein BEFUND nach dem Schreiben
     des Modells — ein Verstoss bleibt Exit 5, aendert aber nichts auf der Platte
     (build.py schreibt in keinem Pfad).
  7. Bericht: gemeldete Pfade auf stderr; JSON auf stdout
     {"gemeldet":[...],"cli","model"}.

Exit-Vertrag (eindeutig, argparse-Usage-2 frei gelassen wie im cli_adapter):
  0 = der Arbeiter meldet mindestens eine gebaute Datei
  1 = Lauf-/IO-Fehler (task-file weg, Adapter-Lauf-Fehler); mit --modellwahl
      auch das Ende "kein Konto mehr frei" nach vergeblichem Weiterziehen
      (W-KONT-BAUSCHLEIFE-1: dann nennt die Meldung die leer gefundenen
      Konten und die Zahl der Laeufe dieses Aufrufs)
  2 = Aufruf-/Usage-Fehler (argparse — reserviert, nicht selbst benutzt)
  3 = keine verwertbare Quittung (Marker/JSON/leere Liste); ist es eine gueltige
      Quittung `files: []` MIT Bericht, ist das eine Bauer-Meldung (stdout-Feld
      `meldung`, stderr `BAUER-MELDUNG`) — gleicher Exit, kein neuer Code (#1528)
  4 = Geheimnis-Riegel (cli_adapter Exit 3)
  5 = Pfad-Verstoss: Befund nach dem Schreiben (build.py schreibt selbst nichts);
       plus echte Tore davor (leeres --out-dir, --out-dir im Hauptordner)
  6 = gewaehlter CLI-Zweig darf nicht schreiben (EX_UNFAEHIG)
  7 = belegtes Kontingent-Ende (EX_KONTINGENT, W-KONT-4-INTEG): der Adapter
      meldet ein leeres Konto (geurteilt von gegencheck.ist_wechsel_fall) —
      eine Infra-Lage, kein Bau-Fehler. Auch eine belegte Gleichzeitigkeits-
      Bremse traegt Exit 7, ohne ein leeres Konto zu bedeuten; sie wird kurz
      gemerkt und bleibt letzter Ausweg. Denselben Code traegt eine belegte
      voruebergehende Anbieter-Stoerung (#5871; Meldung "ANBIETER-STOERUNG",
      keine Konto-Sperre, mit --modellwahl zieht sie ebenfalls weiter).
      Ein leerer Kandidaten-Pool bleibt
      bewusst Exit 1. Mit --modellwahl wird IMMER im selben Aufruf das
      naechste freie Konto gezogen (W-KONT-BAUSCHLEIFE-1, Fassung F4;
      hoechstens so viele Modell-Laeufe je Aufruf wie Bau-Konten, heute 5,
      Quelle: 6 Abrufnamen / 5 Basismodelle der Freigabe-Karte; Konsequenz:
      bis zu 5 bezahlte Laeufe und 5-fache Laufzeit je Aufruf, --timeout gilt
      je Lauf) — laut statt still: der Folge-Auftrag traegt den Hinweis-Block
      an den Folge-Bauer, das Ende des Aufrufs den Vermerk "nach leerem Konto
      weitergezogen, n Vorgaenger". Exit 7 kommt damit nur noch vom festen Weg.

--welle-id/--set-id/--main-root sind OPTIONAL und werden an cli_adapter.py
durchgereicht (dort nur Kennung der Mitschrift). Der Absturz-Merker in
der Sperrtafel (W-GRAPH-1b) ist mit W-ABBAU-3 E5 gestrichen, in build.py wie
im Adapter: auf dem Ticket-Weg gibt es keinen Lock-Eintrag.
"""
import argparse
import copy
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_CLI_ADAPTER = _HERE / "cli_adapter.py"

# --- Hauptordner-Kern wiederverwenden (single-source, keine zweite Regel) -----
# Import-Muster 1:1 wie backend_adapter.py:57-65 bzw. ks_gate.py:32-33: das checks/-
# Paket liegt unter scripts/hooks/, also diesen Pfad auf sys.path legen und
# `from checks.mainfolder import is_main_target` ziehen. GUARDED, weil build.py ein
# schreibendes Werkzeug ist: laesst sich der Kern nicht laden, blockt cmd_build
# JEDEN Lauf (fail-closed) statt still ungeschuetzt zu bauen.
sys.path.insert(0, str(_HERE))
from lauf_kosten import BAU_LAUF_GESTARTET  # noqa: E402
import adapter_puls  # noqa: E402  (Puls-Kern: EINE Warte-/Anzeige-Funktion fuer alle Aufrufer)
import wurzeln  # noqa: E402  (der EINE Wegwerf-Ort: `_runtime/` am Wurzel-Ordner)
import cli_adapter  # noqa: E402 -- CLI choices have ONE source, no import back to build.
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot)
import lastsicht  # noqa: E402  (W-TESTGATE-LASTSICHT-1: Prozessstart-Zaehlstelle + Vorstart-Befund)
import startkoordination  # noqa: E402  (SYS-PCLAST-01 W7 E3: Einlass je Bauauftrag)

sys.path.insert(0, str(_HERE / "hooks"))
try:
    from checks.mainfolder import is_main_target  # noqa: E402
    _MAINFOLDER_ERR = None
except Exception as _mf_exc:  # noqa: BLE001
    is_main_target = None
    _MAINFOLDER_ERR = _mf_exc

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

DEFAULT_TIMEOUT = 0
"""Aeusserste Zeit-NOTBREMSE fuer den Adapter-Lauf in Sekunden. 0 = AUS.

Wert: 0 · Quelle: **Hans-Entscheid D1 (2026-07-25)**, hier nachgezogen
(W-NEU-ADAPTER-ZUSTAND-1 Etappe 3). Vorher 600 s.
Warum build.py mitzieht statt seine 600 zu behalten: build.py ist GENAU der
Fall, fuer den D1 gefallen ist — "es gibt Bauten, die 2 h und mehr brauchen"
(Hans woertlich). Ein eigener 600er hier haette den Entscheid an der
wichtigsten Stelle wirkungslos gemacht: der Adapter haette keine Zeitgrenze
mehr, build.py haette ihm aber weiter eine 600er von aussen aufgezwungen
(`--timeout 600`).
Konsequenz: ein Bau-Lauf endet nur ueber die drei ZUSTANDS-Riegel des
Puls-Kerns (Signal · Wiederholung · Stille) oder von selbst. Pro Aufruf
einschaltbar mit `--timeout N` (N > 0).
Rechen-Stellen, die diesen Wert anfassen (alle geprueft, keine 0-Falle wie in
panel_plan_dispatch:275): der Wert wird ausschliesslich als `--timeout`-String
an cli_adapter durchgereicht (`run_adapter`), der 0 selbst als "aus" kennt.
build.py rechnet NIRGENDS mit ihm (kein `timeout + N`, kein `wait(timeout)`).
"""

EX_OK = 0
EX_RUN_ERROR = 1
# 2 bleibt fuer argparse-Usage reserviert (analog cli_adapter/gegencheck).
EX_ENVELOPE = 3
EX_SECRET = 4
EX_PATH = 5
EX_UNFAEHIG = 6
# W-KONT-4-INTEG: NUR ein belegtes Kontingent-Ende (Konto leer) endet hier —
# geurteilt von der geteilten Konto-Klassifikation (gegencheck.ist_wechsel_fall).
# Alles andere behaelt die bestehenden Codes; ein leerer Kandidaten-Pool bleibt
# bewusst EX_RUN_ERROR (kein Pseudo-Kontingent).
EX_KONTINGENT = 7

# Schreibfaehige CLI-Zweige fuer den Bau (SYS-BUILD-ENVELOPE-01 / EX_UNFAEHIG).
# Der Schalter fuer den Claude-Zweig ist da (SYS-CLAUDE-SCHREIB-01 /
# W-CLAUDE-SCHREIB-1): cli_adapter._claude_argv haengt bei bau_modus=True
# --permission-mode acceptEdits + --allowedTools Write Edit plus die benannte
# Befehls-Liste (cli_adapter.CLAUDE_BAU_BEFEHLS_REGELN) an — bau-pfad-lokal,
# denn den Einzweck-Schalter --erlaube-datei-schreiben setzt ausschliesslich
# run_adapter unten (neben --anlass bau). agy ist seit W-KONT-4-INTEG dabei
# (Erprobung K1-K3: kein Permission-Flag — der Konfigurationssatz ist
# permissions.allow am dokumentierten Settings-Pfad, geprueft im Adapter, plus
# AGY_CLI_DISABLE_AUTO_UPDATE=true am Kindprozess). Ein Bau-Auftrag an einen
# Zweig ausserhalb dieser Menge bricht VOR dem (bezahlten) Modell-Lauf ab
# (Exit 6, EX_UNFAEHIG).
# Pi 1.4.0 E0 M3: native read,bash,edit,write, no permission flag required.
SCHREIBFAEHIGE_CLIS = ("opencode", "claude", "agy", "pi")

BUILD_BEGIN = "<<<KS_BUILD_BEGIN>>>"
BUILD_END = "<<<KS_BUILD_END>>>"

# Wahl-Bericht (--wahl-bericht): kleine JSON-Datei, die build.py direkt nach der
# Bau-Modell-Wahl und VOR jedem Modell-Lauf schreibt. Leser (Bau-Graph) nehmen
# diese Namen, keine frei getippten Doppel.
WAHL_BERICHT_FELD_WAHL = "wahl"
WAHL_BERICHT_FELD_CLI = "cli"
WAHL_BERICHT_FELD_MODEL = "model"
WAHL_GEZOGEN = "gezogen"
WAHL_KEIN_MODELL_FREI = "kein_modell_frei"

# Ausschluss-Art (--bau-ausschluss ART=CLI:MODELL): "modell" = ganzes Basismodell
# fiel durch, "konto" = nur dieser eine Zugang war leer.
AUSSCHLUSS_ART_MODELL = "modell"
AUSSCHLUSS_ART_KONTO = "konto"
AUSSCHLUSS_ARTEN = (AUSSCHLUSS_ART_MODELL, AUSSCHLUSS_ART_KONTO)


def _parse_bau_ausschluss(text):
    """`ART=CLI:MODELL` -> (art, cli, modell); fail-closed ValueError bei Fehlform.

    Am ERSTEN `=` in ART + Rest, den Rest am ERSTEN `:` in CLI + MODELL — Modell-
    namen duerfen selbst `:` und `/` enthalten (z.B. `ollama-lokal/qwen3:8b`).
    Kein Trimmen, kein Raten."""
    if not isinstance(text, str) or "=" not in text:
        raise ValueError("--bau-ausschluss %r: Form ART=CLI:MODELL erwartet "
                         "(Zeichen '=' fehlt)" % (text,))
    art, rest = text.split("=", 1)
    if art not in AUSSCHLUSS_ARTEN:
        raise ValueError("--bau-ausschluss %r: unbekannte ART %r (erlaubt: %s)"
                         % (text, art, " | ".join(AUSSCHLUSS_ARTEN)))
    if ":" not in rest:
        raise ValueError("--bau-ausschluss %r: Form ART=CLI:MODELL erwartet "
                         "(Zeichen ':' fehlt)" % (text,))
    cli, modell = rest.split(":", 1)
    if not cli or not modell:
        raise ValueError("--bau-ausschluss %r: CLI und MODELL duerfen nicht leer sein"
                         % (text,))
    return art, cli, modell


def _wahl_bericht_oder_fehler(pfad, inhalt):
    """Schreibt den Wahl-Bericht; None bei Erfolg, sonst die FEHLER-Zeile (mit \\n)."""
    try:
        _schreibe_wahl_bericht(pfad, inhalt)
    except OSError as exc:
        return ("FEHLER: --wahl-bericht %s nicht schreibbar (%s: %s) -> kein "
                "Modell-Lauf (Bericht war verlangt).\n"
                % (pfad, type(exc).__name__, exc))
    return None


def _schreibe_wahl_bericht(pfad, inhalt):
    """Wahl-Bericht atomar (Tempdatei im Zielordner + os.replace). OSError nach oben.

    Bewusst NICHT utils.atomic_write_json: das druckt eine Log-Zeile auf stdout
    (stoert den maschinenlesbaren JSON-Report von build.py), legt einen
    `.prev`-Nachbarn an und erzeugt den Zielordner still — ein nicht schreibbarer
    Bericht-Pfad soll aber laut scheitern."""
    ziel = Path(pfad)
    fd, tmp = tempfile.mkstemp(prefix=ziel.name + ".", suffix=".tmp", dir=str(ziel.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as datei:
            json.dump(inhalt, datei, ensure_ascii=False)
        os.replace(tmp, ziel)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# Strikte Format-Anweisung, an die Bau-Aufgabe angehaengt. Marker + Schema exakt,
# damit die Extraktion (Schritt 4) deterministisch fail-closed parsen kann.
# SYS-BUILD-ENVELOPE-01: das Modell schreibt SELBST nach <out_dir> und meldet nur
# noch die Liste der angefassten Pfade — keine Inhalte im Umschlag mehr. Der echte
# <out_dir> wird zur Laufzeit eingesetzt (vorher stand er nie im Prompt).
def format_instruction(out_dir):
    """Bau-Format-Anweisung mit dem echten Zielordner (Pfade statt Inhalte).

    Handgriff 1 (W-ENVELOPE-BERICHT-1): der Umschlag DARF neben `files` einen
    optionalen Prosa-Bericht im Feld `bericht` tragen — die Anweisung erlaubt ihn
    jetzt AUSDRUECKLICH. Vorher schloss sie mit „Keine Erklaerung ausserhalb der
    Marker." und liess damit gar keinen Bericht zu; ein Modell, das nebenher einen
    Bericht liefern wollte, brach am Vertrag (MEMO_Bau-Fehlerbilder.md:1378-1393).
    `files` bleibt Pflicht und formgleich (additiv: ein Alt-Umschlag ohne
    `bericht` bleibt gueltig). Datei-Inhalte gehoeren weiterhin NICHT hinein.

    C5 (W-PAPIERLAST-REST-3-C5): als erste vollstaendige Form steht die kleinste
    gueltige Quittung OHNE Bericht; der optionale Bericht wird getrennt danach
    gezeigt. Ein unmaskiertes Anfuehrungszeichen im Bericht hatte eine sonst
    gueltige Quittung unparsbar gemacht (B3) — die gueltigen JSON-Escapes werden
    deshalb sichtbar erklaert. Kein Berichtverbot, kein Laengenlimit, keine
    Reparatur durch build.py.
    """
    return (
        "\n\nSchreibe die Dateien selbst nach: %s\n"
        "Gib am Ende AUSSCHLIESSLICH einen JSON-Block zwischen den Markern aus. "
        "Pflicht ist die Liste der von dir angelegten oder geaenderten Dateien "
        "(nur Pfade, OHNE Datei-Inhalte):\n"
        '%s{"files":[{"path":"relativer/pfad.py"}]}%s\n'
        "Zusaetzlich ERLAUBT (optional) ist ein Prosa-Bericht im Feld "
        "\"bericht\": was du gebaut hast, aufgetretene Probleme, offene Punkte. "
        "Ein solcher Bericht muss gueltiges JSON sein — ein Anfuehrungszeichen "
        "im Text als \\\" und einen Zeilenumbruch als \\n maskieren, z. B. so:\n"
        "{\"files\":[{\"path\":\"relativer/pfad.py\"}],\"bericht\":"
        "\"Zeile 1\\nZeile 2 mit \\\"Zitat\\\"\"}\n"
        "Ist nichts zu aendern, der Auftrag erfuellt und nichts offen, gib "
        "\"files\": [], \"meldung_art\": \"leer\" aus und begruende das "
        "im Feld \"bericht\" (Pflicht).\n"
        "Ist der Auftrag nicht erfuellbar, etwas blockiert oder bestehen Zweifel, gib "
        "\"files\": [], \"meldung_art\": \"blockiert\" aus und begruende das "
        "im Feld \"bericht\" (Pflicht). Im Zweifel \"blockiert\".\n"
        "Pfade IMMER relativ zu %s. Eine Erklaerung gehoert in das Feld "
        "\"bericht\" INNERHALB der Marker — nicht davor und nicht danach."
        % (out_dir, BUILD_BEGIN, BUILD_END, out_dir)
    )


# --------------------------------------------------------------------------- #
# Adapter-Aufruf (Seam fuer Tests — gemockt, kein echter Modell-Call).
# Muster: gegencheck.run_adapter (:144-176).
# --------------------------------------------------------------------------- #

def _bau_job():
    """#3236 E22, Befund 140: Job-Kern wiederverwenden, nur Zaehlung ergaenzen."""
    import ctypes
    from ctypes import wintypes
    from fenster_messen import Job

    # Microsoft JOBOBJECT_BASIC_ACCOUNTING_INFORMATION / JobObjectBasicAccountingInformation=1.
    class Abrechnung(ctypes.Structure):
        _fields_ = [(name, ctypes.c_int64) for name in (
            "TotalUserTime", "TotalKernelTime", "ThisPeriodTotalUserTime",
            "ThisPeriodTotalKernelTime")] + [(name, wintypes.DWORD) for name in (
                "TotalPageFaultCount", "TotalProcesses", "ActiveProcesses",
                "TotalTerminatedProcesses")]

    job = Job()
    query = job._k.QueryInformationJobObject
    query.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID,
                      wintypes.DWORD, wintypes.LPVOID]
    query.restype = wintypes.BOOL

    def aktive():
        info = Abrechnung()
        if not query(job._h, 1, ctypes.byref(info), ctypes.sizeof(info), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return info.ActiveProcesses

    job.aktive = aktive
    return job


def _bau_aufraeumen(proc, job):
    """Nur eigener Job/eigene Session; nie Prozessnamen oder fremde PIDs.

    True nur, wenn der Job nach dem Beenden belegt leer ist.
    """
    belegt = False
    if job is not None:
        try:
            try:
                anzahl = job.aktive()
            except OSError as exc:
                anzahl = None
                sys.stderr.write("[build:cleanup] INFRA: Job-Zaehlung fehlgeschlagen: %s\n" % exc)
            job.beenden()
            if anzahl is not None:
                # TerminateJobObject ist asynchron (Win32). Befund 140:
                # erst ohne Restprozesse darf der naechste npm-ci-Lauf starten.
                # Kein Zeitlimit; Takt 0.05 s aus adapter_puls.KILL_NACHPRUEF_TAKT_S,
                # Folge: Ende wird bis zu einen vorhandenen Prueftakt spaeter erkannt.
                while job.aktive():
                    time.sleep(adapter_puls.KILL_NACHPRUEF_TAKT_S)
                belegt = True
            if anzahl:
                sys.stderr.write("[build:cleanup] Eigener Job: %d Restprozesse beendet.\n" % anzahl)
            elif anzahl is None:
                sys.stderr.write("[build:cleanup] Eigener Job beendet; Anzahl unbestimmbar.\n")
        except OSError as exc:
            sys.stderr.write("[build:cleanup] INFRA: Job-Beenden fehlgeschlagen: %s\n" % exc)
        finally:
            job.schliessen()  # KILL_ON_JOB_CLOSE, auch bei Abbruch/Query-Fehler.
    elif os.name != "nt" and proc is not None:
        import signal
        try:
            # #3236 E22, Befund 140: PGID der selbst gestarteten Session bleibt
            # fuer deren Enkel bestehen, auch wenn der Adapter bereits tot ist.
            os.killpg(proc.pid, signal.SIGKILL)
            sys.stderr.write("[build:cleanup] Restprozesse der eigenen Prozessgruppe beendet.\n")
        except ProcessLookupError:
            pass  # Eigene Gruppe ist bereits leer.
        except OSError as exc:
            sys.stderr.write("[build:cleanup] INFRA: Prozessgruppe nicht beendet: %s\n" % exc)
    return belegt


def run_adapter(cli, model, prompt_file, timeout, effort=None,
                welle_id=None, set_id=None, main_root=None, rolle=None,
                workspace_root=None, control_root=None, lauf_rolle="bauer",
                bau_versuch=None, bau_stufe=None, bau_wechsel=None, bau_weiterzug=None, out_dir=None):
    """Ruft cli_adapter.py als Subprozess und liefert ein Ergebnis-Dict.

    Returns:
      {"cli","model","adapter_exit","raw_output","returncode","error",
       "abbruch_grund","abbruch_beleg","run_status","zustand",
       "strukturierter_fehler","strukturierter_fehler_text",
       "strukturierter_fehler_art"}
      adapter_exit = Exit-Code von cli_adapter (0=ok · 1=Lauf · 2=Aufruf/Usage
      · 3=Secret · 4=Timeout · 5=nicht gefunden). Die drei strukturierten
      Fehlerfelder (W-KONT-4-INTEG) sind typgeprueft: kein Bool/kein Text im
      Meta wird zu False/"" und nie zu einem Absturz.

    W-NEU-ADAPTER-ZUSTAND-1 Etappe 3 (Bau-Auflage A2) — ZWEI Aenderungen:

    (1) Die Envelope wird AUCH BEI Exit != 0 gelesen, solange auf stdout
        parsbares JSON steht. Vorher stand hier `if cp.returncode == 0:` und
        sonst nur `res["error"] = cp.stderr` — ein Zustands-Abbruch liefert
        aber genau den anderen Fall (Exit 1 MIT gefuellter Envelope, D5: kein
        neuer Exit-Code, der Grund reist im Beipack). Der Adapter ermittelte
        den Grund seit Etappe 2 korrekt — und dieser Aufrufer warf ihn weg.
        Faellt kein JSON an (Adapter starb vor jeder Ausgabe), bleibt es beim
        bisherigen Verhalten mit stderr-Auszug.
    (2) Statt `subprocess.run` (blind bis zum Lauf-Ende) laeuft der Adapter
        unter `adapter_puls.warte_beobachtet` mit einer lauf-lokalen
        Puls-Datei: der aufrufende Prozess unterscheidet WAEHREND des Laufs
        maschinell `arbeitet` von `steht`/`blockiert` (Massstab §2.4/§6.3) und
        meldet das als Fortschrittszeile auf **stderr** (stdout traegt den
        JSON-Report). Nachgebaut wird dafuer nichts — es ist dieselbe
        Warte-Funktion, die alle Aufrufer benutzen (Ein-Werkzeug-Prinzip).

    Die Puls-Datei ist lauf-lokal und wird am Ende geloescht: kein Zustand,
    der einen Lauf ueberlebt (Massstab §5.2).

    welle_id/set_id/main_root (optional): werden 1:1 an cli_adapter.py
    durchgereicht (dort Kennung der Mitschrift; der Absturz-Merker ist seit
    W-ABBAU-3 E5 gestrichen).

    rolle (SYS-NEUTRAL-REST A4, optional): der ZWEITE Eingang zum Rollen-Start.
    Bau-Auftraege laufen ueber build.py — ein Schalter nur im Adapter waere fuer
    sie nicht erreichbar. Hier wird der Name AUSSCHLIESSLICH durchgereicht; die
    Pruefung (Muster + Nachweis der Rollendatei) lebt an genau EINER Stelle in
    cli_adapter._resolve_rolle (Ein-Werkzeug-Prinzip). Ein unbekannter Name kommt
    von dort als Exit 2 (Aufruf-Fehler) zurueck, nicht als stiller Rueckfall.

    lauf_rolle (W1c-E1, #1502): Mitschrift-Etikett (`cli_adapter --lauf-rolle`,
    Wertemenge `cli_adapter.TRACE_LAUF_ROLLEN`). Default `bauer` — der Bau-Weg;
    der Plan-Schreib-Knoten des Graphen setzt `planer`. Geht an kein CLI-argv.
    """
    argv = [sys.executable, str(_CLI_ADAPTER), "run",
            "--cli", cli, "--model", model,
            "--prompt-file", str(prompt_file), "--timeout", str(timeout),
            # S1c (SYS-SICHTBARKEIT-01): WOFUER dieser Lauf war. UNBEDINGT —
            # nicht an `welle_id and set_id` gehaengt wie die Kennung unten:
            # der Anlass steht auch dann fest, wenn keine Welle-Identitaet
            # mitkommt. Sonst faellt genau der haeufigste Lauf auf `unbekannt`.
            "--anlass", "bau",
            # W1c-E1 (#1502): in welcher Rolle der Lauf arbeitet (nur Mitschrift).
            "--lauf-rolle", lauf_rolle,
            # W-CLAUDE-SCHREIB-1 (SYS-CLAUDE-SCHREIB-01): EINZIGER Setzer des
            # Schreib-Schalters. run_adapter laeuft nur auf dem Bau-Weg, damit
            # ist --erlaube-datei-schreiben bau-pfad-lokal; kein Pruef-/
            # Audit-/Panel-/smoke-/langstack-Pfad setzt ihn (fail-closed).
            "--erlaube-datei-schreiben"]
    for name, wert in (("bau-versuch", bau_versuch), ("bau-stufe", bau_stufe),
                       ("bau-wechsel", bau_wechsel), ("bau-weiterzug", bau_weiterzug)):
        if wert is not None:
            argv += ["--" + name, str(wert)]
    if effort:
        argv += ["--effort", effort]
    if rolle is not None:
        # auch der leere Name reist mit — er soll im Adapter mit Exit 2 abprallen
        # (Gegencheck-Fund 2), nicht hier still verschwinden.
        argv += ["--rolle", rolle]
    if welle_id and set_id:
        argv += ["--welle-id", welle_id, "--set-id", set_id]
        if main_root:
            argv += ["--main-root", main_root]
    # S1-2 (SYS-BAUSYSTEM-01): WO der Bau arbeitet. Bisher stand das Ziel NUR
    # im Prompt (`format_instruction(out_dir)`) — das Modell wurde gebeten,
    # dorthin zu schreiben, aber sein Prozess stand woanders. Jetzt reist die
    # Wurzel als Parameter mit. Beide Werte sind OPTIONAL und werden nur
    # angehaengt, wenn sie gesetzt sind: ohne sie ist das argv byte-gleich zu
    # vor dieser Welle.
    if workspace_root:
        argv += ["--workspace-root", workspace_root]
    if control_root:
        argv += ["--control-root", control_root]
    # Nur der Verteiler braucht das Schreibziel fuer seinen E4-Ortsentscheid.
    # Ausgeschaltet bleibt der bisherige Adapter-Aufruf unveraendert.
    import verteiler
    if out_dir is not None and verteiler.aktiv():
        argv += ["--out-dir", str(Path(out_dir).resolve())]

    fd, puls_datei = tempfile.mkstemp(suffix="_build_puls.json")
    os.close(fd)
    argv += ["--puls-datei", puls_datei]
    # W-KONT-4-INTEG B4: der Waisen-Schutz trifft jetzt den GANZEN Baum. Ohne
    # eigene Prozessgruppe wuerde der Standard-Kill nur das direkte Kind
    # (cli_adapter) treffen und das Fremd-CLI verwaisen; build startet das Kind
    # deshalb ueber popen_fn MIT Prozessgruppe/creationflags und reicht
    # adapter_puls.kill_baum als kill_fn durch. Das KillErgebnis wird
    # ausgewertet: ein NICHT bestaetigter Kill wird LAUT benannt (kein stiller
    # Ersatzlauf) — die Ausnahme selbst reist unveraendert weiter.
    halter = {"proc": None, "kill_erg": None, "job": None, "kennung": None,
              "im_job": False}
    import verteiler

    def _popen(popen_argv, **kw):
        if os.name == "nt":
            from fenster_messen import CREATE_SUSPENDED
            import psutil
            try:
                halter["job"] = _bau_job()
            except OSError as exc:
                # Erlaubter Rueckfall an der OS-Grenze, niemals still.
                sys.stderr.write("[build:cleanup] INFRA: Job-Anlegen fehlgeschlagen; "
                                 "Bau ohne Job-Schutz: %s\n" % exc)
            kw["creationflags"] = (subprocess.CREATE_NEW_PROCESS_GROUP |
                                   getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
            if halter["job"] is not None:
                kw["creationflags"] |= CREATE_SUSPENDED
        else:
            kw["start_new_session"] = True
        angehalten = halter["job"] is not None

        def fabrik(args, **kwargs):
            # Sofort merken: lastsicht bucht zwischen Start und Rueckkehr.
            halter["proc"] = subprocess.Popen(args, **kwargs)
            return halter["proc"]

        try:
            # W-TESTGATE-LASTSICHT-1: eigener OS-Start (Adapter-Python); der innere
            # Modell-Start zaehlt cli_adapter selbst — zwei echte Starts, keine Doppelung.
            proc = lastsicht.starte(fabrik, popen_argv, **kw)
            halter["proc"] = proc
            if angehalten:
                try:
                    halter["job"].zuweisen(proc.pid)
                    halter["im_job"] = True
                except OSError as exc:
                    sys.stderr.write("[build:cleanup] INFRA: Job-Zuweisen fehlgeschlagen; "
                                     "Bau ohne Job-Schutz: %s\n" % exc)
                    halter["job"].schliessen()
                    halter["job"] = None
            halter["kennung"] = verteiler.kennung_falls_aktiv(proc)
            if angehalten:
                # Wie fenster_messen.im_job_starten: suspendiert zuweisen,
                # erst dann fortsetzen. proc haelt den eigenen Prozessgriff.
                psutil.Process(proc.pid).resume()
        except BaseException as ursache:
            # Das noch angehaltene Kind endet ueber seinen eigenen Griff. Es lief
            # nie und hat daher keine Nachkommen. Scheitert das, reist trotzdem
            # die Ursache; `halter["proc"]` bleibt fuer das Aufraeumen stehen.
            if angehalten and halter["proc"] is not None:
                try:
                    halter["proc"].kill()
                    halter["proc"].wait()
                    halter["proc"] = None
                except BaseException as exc:
                    try:
                        sys.stderr.write("[build:cleanup] Angehaltenes Kind nicht beendet: "
                                         "%s: %s\n" % (type(exc).__name__, exc))
                    except (OSError, ValueError):
                        pass  # Kaputter Kanal darf die Ursache nicht verdraengen.
                    # Ein OSError wird unten zum Ergebnis-Dict: dann reist nichts
                    # weiter, ein Strg-C darf darin nicht untergehen.
                    if (isinstance(exc, (KeyboardInterrupt, SystemExit))
                            and isinstance(ursache, OSError)):
                        raise
            raise
        # Systemgrenze stderr: ein geschlossener/defekter Ausgabekanal darf
        # weder Start noch Lauf abbrechen. Prozessgriff, Job und Resume stehen
        # vorher fest, damit die Startmeldung keinen Adapter verwaisen laesst.
        try:
            sys.stderr.write(BAU_LAUF_GESTARTET + "\n")
            sys.stderr.flush()
        except (OSError, ValueError):
            pass  # Derselbe kaputte Kanal taugt auch nicht fuer eine Fehlermeldung.
        return proc

    def _baum_kill():
        erg = adapter_puls.kill_baum(halter["proc"])
        halter["kill_erg"] = erg
        return erg

    irregulaer = False  # Vertreter nicht regulaer beendet -> Fern-Auftrag abbrechen.
    try:
        rc, stdout, stderr = adapter_puls.warte_beobachtet(
            argv, puls_datei,
            on_tick=adapter_puls.fortschritt_melder(praefix="[build:puls]"),
            popen_fn=_popen, kill_fn=_baum_kill)
    except OSError as exc:
        irregulaer = True
        return {"cli": cli, "model": model, "adapter_exit": 1,
                "raw_output": "", "returncode": None, "error": str(exc),
                "abbruch_grund": None, "abbruch_beleg": "",
                "run_status": None, "zustand": None,
                "strukturierter_fehler": False,
                "strukturierter_fehler_text": "",
                "strukturierter_fehler_art": ""}
    except BaseException:
        irregulaer = True
        erg = halter.get("kill_erg")
        if erg is not None and not getattr(erg, "bestaetigt", False):
            # B4: unbestaetigtes Prozessende ist ein LAUTER STOP — kein stiller
            # Ersatzlauf auf unsicherem Fundament (K2-Bedingung).
            try:
                sys.stderr.write(
                    "STOP: Abbruch-Kill NICHT bestaetigt (%s) — kein stiller "
                    "Ersatzlauf.\n" % erg.text())
            except Exception:  # noqa: BLE001 — Melden, nie das Raise verdraengen
                pass
        raise
    finally:
        def aufraeumen():
            job_leer = _bau_aufraeumen(halter["proc"], halter["job"])
            adapter_puls.loesche_puls(puls_datei)
            # Ein beendetes direktes Kind belegt nichts ueber seine Nachkommen;
            # ein leerer Job nur, wenn das Kind ihm zugewiesen war. Lief schon
            # ein Baum-Kill (`kill_erg`), hat der Beobachter dessen Lage gemeldet.
            if (irregulaer and verteiler.aktiv() and halter["proc"] is not None
                    and halter["kill_erg"] is None
                    and not (job_leer and halter["im_job"])):
                verteiler.baum_beenden(halter["proc"])

        if irregulaer:  # Erst oertlich, dann genau den eigenen Fern-Auftrag.
            verteiler.oertlich_dann_fern(aufraeumen, [halter["kennung"]])
        else:
            aufraeumen()

    res = {"cli": cli, "model": model, "adapter_exit": rc,
           "raw_output": "", "returncode": None, "error": "",
           "abbruch_grund": None, "abbruch_beleg": "",
           "run_status": None, "zustand": None,
           "strukturierter_fehler": False,
           "strukturierter_fehler_text": "",
           "strukturierter_fehler_art": ""}
    res["stderr_tail"] = stderr or ""
    # SYS-FIXDIENST-01 E2 (a): eigener Kanal fuer die Marken-Zeilen des Kern-Schalter-Wächters aus dem
    # VOLLEN Adapter-stderr. `res["stderr_tail"]` taugt nicht (unten durch den Kind-CLI-Auszug
    # `meta["stderr_tail"]` ueberschrieben), `res["error"]` ist auf 500 Zeichen gekappt (Beleg K16).
    res["kern_schalter_befund"] = _kern_befund_zeilen(stderr)
    envelope = None
    if stdout and stdout.strip():
        try:
            geparst = json.loads(stdout)
        except ValueError:
            geparst = None
        if isinstance(geparst, dict):
            envelope = geparst
    if envelope is not None:
        meta = envelope.get("meta")
        if not isinstance(meta, dict):
            meta = {}
        res["raw_output"] = envelope.get("raw_output") or ""
        res["returncode"] = meta.get("returncode")
        res["abbruch_grund"] = meta.get("abbruch_grund")
        res["abbruch_beleg"] = meta.get("abbruch_beleg") or ""
        res["run_status"] = meta.get("run_status")
        res["zustand"] = meta.get("zustand")
        for key in ("thinking_verlangt", "thinking_gemessen", "thinking_abweichung",
                    "werkzeug_aufrufe", "geaenderte_dateien", "ende", "werkzeug_fakten_luecke"):
            if key in meta:
                res[key] = meta[key]
        ausfall = meta.get("werkzeug_ausfall")
        if isinstance(ausfall, str) and ausfall.startswith("KS-GATE-AUSFALL"):
            res["werkzeug_ausfall"] = ausfall
        # Adapter-owned metadata, never parsed from the model's raw_output.
        res["adapter_dateien"] = meta.get("adapter_dateien", {})
        # W-KONT-4-INTEG B1: die strukturierten Fehlerfelder des Adapters
        # (herkunftsgesicherter Wortlaut + Art des getypten Anbieter-/Lokal-
        # Fehlers) werden nicht mehr verworfen, sondern typgeprueft
        # durchgereicht — die Kontingent-Entscheidung unten urteilt darueber.
        sf = meta.get("strukturierter_fehler")
        res["strukturierter_fehler"] = sf if isinstance(sf, bool) else False
        sft = meta.get("strukturierter_fehler_text")
        res["strukturierter_fehler_text"] = sft if isinstance(sft, str) else ""
        sfa = meta.get("strukturierter_fehler_art")
        res["strukturierter_fehler_art"] = sfa if isinstance(sfa, str) else ""
        st = meta.get("stderr_tail")
        if isinstance(st, str) and st:
            res["stderr_tail"] = st
    if rc == 0 and envelope is None:
        res["adapter_exit"] = 1
        res["error"] = "Adapter-Ausgabe nicht als JSON lesbar."
    elif rc != 0:
        res["error"] = (stderr or "").strip()[:500]
    return res


def _ist_kontingent_ende(res):
    """(ja, grund) — belegtes Kontingent-Ende, GEURTEILT von der geteilten
    Konto-Klassifikation (`gegencheck.ist_wechsel_fall`): herkunftsgesicherter
    Provider-Fehlertext (art=="provider", `_MUSTER_LIMIT`) ODER Adapter-Grund
    mit Praefix "kontingent". Kein zweites Muster hier (Ein-Werkzeug-Prinzip).

    Klassifikations-Quelle nicht ladbar => (False, "") mit lauter Warnung —
    fail-closed Richtung heutiges Verhalten (Exit 1), nie ein Pseudo-Kontingent.
    """
    try:
        import gegencheck                                     # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001 — ohne Klassifikator kein Code 7
        sys.stderr.write(
            "WARNUNG: Konto-Klassifikation (gegencheck) nicht ladbar (%s: %s) — "
            "Kontingent-Erkennung aus, das Ende bleibt ein Lauf-Fehler.\n"
            % (type(exc).__name__, exc))
        return False, ""
    return gegencheck.ist_wechsel_fall(res)


def _ist_stoerungs_ende(res, cli):
    """(ja, grund) - belegte voruebergehende Anbieter-Stoerung (#5871), geurteilt
    von `gegencheck.ist_anbieter_stoerung`. Nicht ladbar => (False, "")."""
    try:
        import gegencheck                                     # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("WARNUNG: Stoerungs-Klassifikation nicht ladbar (%s: %s).\n"
                         % (type(exc).__name__, exc))
        return False, ""
    return gegencheck.ist_anbieter_stoerung(dict(res, cli=cli))


def _merke_bau_kontingent(res):
    """W7b §G: reuse the reviewer's two-stage provider-evidence gate."""
    import gegencheck  # noqa: PLC0415
    res["limit_meldungen"] = gegencheck._merke_kontingent_sperren([res])


# --------------------------------------------------------------------------- #
# Envelope-Extraktion (fail-closed).
# --------------------------------------------------------------------------- #

def _envelope_dict(raw_output):
    """(obj, err): das geparste JSON zwischen den Markern, sonst (None, err).

    GETEILTER Kern (Ein-Werkzeug-Prinzip) fuer extract_files (Pflicht-Pfadliste)
    und extract_bericht (optionaler Prosa-Bericht, Handgriff 1) — EINE Marker-/
    JSON-Auswertung, damit die beiden Felder nicht zwei divergierende Parser
    bekommen. Gibt den ROHEN JSON-Wert zurueck; die Typpruefung macht der jeweilige
    Aufrufer, damit dessen Fehlermeldungen unveraendert bleiben. Fail-closed: im
    Zweifel (None, Meldung).
    """
    if not raw_output:
        return None, "leere Modell-Ausgabe"
    # Nicht still den ersten nehmen (da33fa7cd1): ungleiche oder defekte
    # Envelopes bleiben fail-closed; nur ganz gleiche JSON-Werte sind eindeutig.
    anzahl = raw_output.count(BUILD_BEGIN)
    if anzahl > 1:
        mehrdeutig = "mehrdeutig: mehrere Envelopes (%s mehrfach)" % BUILD_BEGIN
        objekte = []
        position = 0
        for _ in range(anzahl):
            start = raw_output.find(BUILD_BEGIN, position)
            if start == -1:
                return None, mehrdeutig
            end = raw_output.find(BUILD_END, start + len(BUILD_BEGIN))
            if end == -1:
                return None, mehrdeutig
            inner = raw_output[start + len(BUILD_BEGIN):end].strip()
            try:
                obj = json.loads(inner)
            except ValueError:
                return None, mehrdeutig
            if objekte and obj != objekte[0]:
                return None, mehrdeutig
            objekte.append(obj)
            position = end + len(BUILD_END)
        return objekte[0], ""
    start = raw_output.find(BUILD_BEGIN)
    if start == -1:
        return None, "Marker %s fehlt in der Ausgabe" % BUILD_BEGIN
    end = raw_output.find(BUILD_END, start + len(BUILD_BEGIN))
    if end == -1:
        return None, "Marker %s fehlt in der Ausgabe" % BUILD_END
    inner = raw_output[start + len(BUILD_BEGIN):end].strip()
    if not inner:
        return None, "leerer Envelope zwischen den Markern"
    try:
        obj = json.loads(inner)
    except ValueError as exc:
        return None, "Envelope-JSON nicht parsbar: %s" % exc
    return obj, ""


def extract_files(raw_output):
    """(files, error) aus dem Modell-Output.

    files = Liste von {"path"}-Dicts bei Erfolg, sonst None. error = kurze
    Meldung bei Fehlschlag (kein Marker / kaputtes JSON / leere/ungueltige Liste),
    sonst "". Fail-closed: im Zweifel None + Meldung (nie "halb").

    SYS-BUILD-ENVELOPE-01: das Modell schreibt selbst; gemeldet wird nur die
    Pfadliste. Ein eventuell mitgeliefertes 'content' wird IGNORIERT und von
    build.py NIEMALS geschrieben. Ein optionales 'bericht'-Feld (Handgriff 1)
    beruehrt diese Funktion NICHT — es wird getrennt in extract_bericht gelesen.
    """
    obj, err = _envelope_dict(raw_output)
    if obj is None:
        return None, err
    if not isinstance(obj, dict) or "files" not in obj:
        return None, "Envelope hat kein 'files'-Feld"
    files = obj["files"]
    if not isinstance(files, list) or not files:
        return None, "'files' ist leer oder keine Liste"
    for i, f in enumerate(files):
        if not isinstance(f, dict) or "path" not in f:
            return None, "files[%d] fehlt 'path'" % i
        if not isinstance(f["path"], str):
            return None, "files[%d]: 'path' muss ein String sein" % i
        if not f["path"].strip():
            return None, "files[%d]: leerer Pfad" % i
    return files, ""


def extract_meldung(raw_output):
    """Bauer-Meldung (#1528): getrimmter `bericht`, wenn `files` eine leere Liste ist.

    Nur bei Envelope-Objekt, `files == []` und nicht leerem String-`bericht`;
    sonst "". Wirft nie (eine Meldung ist kein Tor, `extract_files` bleibt
    unveraendert und fail-closed).
    """
    try:
        obj, _err = _envelope_dict(raw_output)
        if not isinstance(obj, dict):
            return ""
        files = obj.get("files")
        if not isinstance(files, list) or files:
            return ""
        b = obj.get("bericht")
        return b.strip() if isinstance(b, str) and b.strip() else ""
    except Exception:  # noqa: BLE001 — Beigabe, nie ein Tor
        return ""


def extract_meldung_art(raw_output):
    """#4779: optionale Meldungs-Art aus dem Umschlag; unbekannt bleibt leer.

    Beigabe wie extract_meldung: Alt-Umschlaege bleiben gueltig, aber ohne
    explizites 'leer' gibt es im Graphen keinen Nachbau-leer-Sonderweg.
    """
    try:
        obj, _err = _envelope_dict(raw_output)
        if not isinstance(obj, dict):
            return ""
        art = obj.get("meldung_art")
        return art if isinstance(art, str) and art in ("leer", "blockiert") else ""
    except Exception:  # noqa: BLE001 — Beigabe, nie ein Tor
        return ""


def extract_bericht(raw_output):
    """Optionaler Prosa-/Bericht-Teil des Envelope (Handgriff 1) oder "".

    Additiv zu extract_files: ein Umschlag OHNE 'bericht' liefert "" (Alt-Verhalten
    unveraendert). Fail-soft: diese Funktion wirft NIE — der Bericht ist eine
    Beigabe, kein Tor. Ein nicht-String- oder Leer-'bericht' gilt als "kein
    Bericht".
    """
    try:
        obj, _err = _envelope_dict(raw_output)
        if not isinstance(obj, dict):
            return ""
        b = obj.get("bericht")
        return b.strip() if isinstance(b, str) and b.strip() else ""
    except Exception:  # noqa: BLE001 — Beigabe, nie ein Tor
        return ""


# --------------------------------------------------------------------------- #
# Rohausgabe-Sicherung (SYS-BUILD-ENVELOPE-01 / W-ENVELOPE-ROHAUSGABE-1)
#
# WARUM: Scheitert ein Lauf, war die Modell-Antwort bisher weg — `extract_files`
# verwirft sie, und nur der Kurzfehler bleibt. Belegt: 62 kB / ~6 min Arbeit
# spurlos verloren (2026-08-04). Ohne den Text laesst sich hinterher
# NICHT unterscheiden, ob (a) das Modell direkt geschrieben hat, (b) der Auftrag
# dem Umschlag-Vertrag widersprach, (c) gar nichts geliefert wurde.
#
# GRENZE, HART: auf dem Geheimnis-Pfad (EX_SECRET) wird NICHTS gesichert —
# sonst schriebe genau diese Reparatur moegliche Geheimnisse auf Platte.
# Gesichert wird nur, was den Riegel des Adapters passiert hat.
#
# ABLAGE: <repo>/_runtime/build_<stempel>_out.txt. Der Ordner `_runtime/`
# ist als Ganzes ignoriert (`_runtime/.gitignore`) — die Datei landet also
# NICHT im Versionsstand. Der Suffix `_out.txt` traegt die Ignorierung nicht mehr,
# er bleibt nur als sprechender Name stehen (SYS-REPO-RUNTIME-01 hat den Wegwerf-
# Ort umgezogen; der alte Ignore-Suffix wurde dabei ueberfluessig).
#
# NIE TOR: Ein Fehlschlag beim Sichern aendert WEDER den Exit-Code NOCH den
# Ablauf. Er wird gemeldet, mehr nicht — die Sicherung ist eine Beigabe, kein
# Vertrag (fail-soft, bewusst asymmetrisch zum sonst fail-closed-Rest).
# --------------------------------------------------------------------------- #

def _rohausgabe_pfad(stempel=None):
    """Zielpfad fuer die Sicherung. An __file__ verankert (CWD-unabhaengig)."""
    from datetime import datetime, timezone
    if stempel is None:
        stempel = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    repo = Path(__file__).resolve().parent.parent
    return wurzeln.runtime_pfad(repo, "build_%s_out.txt" % stempel)


def sichere_rohausgabe(raw_output, grund, cli=None, model=None, stempel=None,
                       lauf_rolle="bauer"):
    """Schreibt die Modell-Rohausgabe weg. Gibt den Pfad zurueck, sonst None.

    None heisst: nichts zu sichern (leere Ausgabe) ODER Schreiben scheiterte.
    Beides ist KEIN Fehler des Bau-Laufs — der Aufrufer meldet nur.
    """
    # Typ-Riegel (Gegencheck-Befund B): `raw_output` kommt aus einer FREMDEN
    # Huelle (cli_adapter-JSON). Ist es kein str, wuerde fh.write() einen
    # TypeError werfen — und der faellt NICHT unter OSError/UnicodeError, wuerde
    # also den Exit-Vertrag brechen. Muster: gegencheck.py Typ-Riegel.
    if not isinstance(raw_output, str) or not raw_output:
        return None
    kopf = ("# build.py — gesicherte Modell-Rohausgabe\n"
            "# Grund: %s\n# CLI: %s\n# Modell: %s\n# Lauf-Rolle: %s\n"
            "# Diese Datei ist NICHT versioniert (_runtime ist ignoriert).\n"
            "# ---------------------------------------------------------\n"
            % (grund, cli or "?", model or "?", lauf_rolle))
    tmp = None
    try:
        # _rohausgabe_pfad MUSS mit im try stehen (Gegencheck-Befund B):
        # Path.resolve() kann OSError werfen.
        ziel = _rohausgabe_pfad(stempel)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".bau_roh_", suffix=".tmp", dir=str(ziel.parent))
        with io.open(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(kopf)
            fh.write(raw_output)
        # Windows-Sperren: vorhandener Backoff aus adapter_puls, keine Stoppuhr.
        for versuch in range(adapter_puls.ERSETZ_VERSUCHE):
            try:
                os.replace(tmp, ziel)
                break
            except PermissionError:
                if versuch < adapter_puls.ERSETZ_VERSUCHE - 1:
                    time.sleep(adapter_puls.ERSETZ_PAUSE_S * (2 ** versuch))
                    continue
                # Dateisystemgrenze: bei dauerhaft gesperrtem Rename direkt
                # schreiben. Scheitert auch das, die vollstaendige Kopie behalten.
                try:
                    with io.open(ziel, "w", encoding="utf-8", newline="") as fh:
                        fh.write(kopf)
                        fh.write(raw_output)
                except OSError:
                    rest = tmp
                    tmp = None
                    print("[BUILD] Volltext-Zwischendatei erhalten: %s" % rest,
                          file=sys.stderr)
                    # Kein Bericht-Kopf mit abgebrochenem Text im Bericht-Muster.
                    # Die vollstaendige Zwischenkopie bleibt auch bei Sperren.
                    try:
                        os.unlink(ziel)
                    except FileNotFoundError:
                        pass
                    except OSError:
                        os.truncate(ziel, 0)
                    raise
    except Exception:  # noqa: BLE001 — fail-soft ist hier die Zusicherung
        return None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)  # eigene, nie versionierte Schreib-Zwischendatei
            except FileNotFoundError:
                pass
            except OSError:
                print("[BUILD] Volltext-Zwischendatei erhalten: %s" % tmp,
                      file=sys.stderr)
    return ziel


def _melde_sicherung(raw_output, grund, args):
    """Sichert und schreibt EINE Hinweiszeile auf stderr. Ohne Rueckwirkung.

    VOLLSTAENDIG gekapselt (Gegencheck-Befund B): Diese Funktion darf unter
    KEINEN Umstaenden eine Ausnahme nach oben lassen — sonst wuerde die
    Beigabe den Exit-Vertrag brechen, den sie nur begleiten soll.
    """
    try:
        pfad = sichere_rohausgabe(raw_output, grund,
                                  getattr(args, "cli", None),
                                  getattr(args, "model", None),
                                  lauf_rolle=getattr(args, "lauf_rolle", "bauer"))
        args._bericht_ausgabe = pfad
        if pfad is not None:
            sys.stderr.write("  Rohausgabe gesichert: %s (%d Zeichen)\n"
                             % (pfad, len(raw_output)))
        elif isinstance(raw_output, str) and raw_output:
            sys.stderr.write("  ⚠ Rohausgabe konnte NICHT gesichert werden "
                             "(%d Zeichen gehen verloren).\n" % len(raw_output))
    except Exception:  # noqa: BLE001 — nie ein Tor, auch nicht beim Melden
        pass


# --------------------------------------------------------------------------- #
# W-KONT-5 (SYS-KONTINGENT-ROBUST-01): Automatik-Zaehlung still endender Laeufe
#
# WOZU (Hans-Ebene): Ein still an "Konto leer"/Runner-Panne endender Bau-Lauf
# war bisher nur eine stderr-Zeile ohne Zaehler — niemand wusste, WIE OFT das
# passiert (P0 "keine stillen Limits"). Diese Funktion traegt jeden solchen
# Ausgang ADDITIV in die bestehende Ausfall-Akte ein, ueber den bestehenden
# `befunde`-Traeger (kein zweiter Kanal, Ein-Werkzeug-Prinzip). Die Hand-
# Disziplin (A-F-Einordnung) bleibt daneben unberuehrt; die Maschine schreibt
# nur die ROH-Zeile mit Fehlerbild '?'.
# --------------------------------------------------------------------------- #

def _auto_ausfall_grund(res, fallback):
    """Woertlicher Grund fuer die Automatik-Zeile (B3): der vom Adapter benannte
    Abbruch-Grund (adapter_puls.grund_text: abbruch_grund/run_status/zustand),
    sonst der strukturierte Fehlertext, sonst der Roh-`error`, sonst `fallback`.
    Nie leer — `befunde` verlangt einen Grund in der Zeile."""
    g = (adapter_puls.grund_text(res) or "").strip()
    if not g:
        g = (res.get("strukturierter_fehler_text") or "").strip()
    if not g:
        g = (res.get("error") or "").strip()
    return g or fallback


def _git_stand(out_dir):
    """Voller git-Status fuer Vorher/Nachher (None bei nicht lesbarer Grenze)."""
    import git_lesen
    od = os.path.realpath(str(out_dir))
    if not os.path.isdir(od):
        return None
    import verteiler
    pfade = [od]
    if verteiler.aktiv():
        pfade.append(':(exclude)' + Path(od, '_runtime/verteiler').as_posix())
    try:
        cp = lastsicht.run(subprocess.Popen, ["git", "-C", od, "status", "--porcelain", "--ignored", "--", *pfade],
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=30, env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    except (OSError, subprocess.TimeoutExpired):
        return None
    return cp.stdout if cp.returncode == 0 else None


def _zaehle_stillen_ausfall(res, args, set_id, grund, vorher=None, out_dir=None):
    """Traegt EINEN still endenden Bau-Lauf als Roh-Zeile in die Ausfall-Akte ein.

    Fehlerbild IMMER '?' (kein maschinelles A-F-Urteil; Hans-Entscheid 2026-08-06,
    Akte ist Form-Werkzeug). Grund/Modell werden von `befunde.fuege_ausfall`
    maskiert (B5). Herkunfts-/Idempotenz-Marke `auto:<lauf-id>` im Beleg (B4).

    Set-ID (Q-A): build.py kennt die Kennung am Ausgangspunkt NICHT sicher —
    `cmd_build` reicht `set_id` nur weiter, wenn `--welle-id`/`--set-id` gesetzt
    sind (sonst None). Deshalb der Reihe nach: (1) der Lauf-`set_id`, wenn er die
    Kennungs-Pruefung besteht (`ticket-<nr>`); (2) die aus dem Arbeitsverzeichnis
    abgeleitete Ticket-Kennung (`set_schalter.ticket_kennung_aus_cwd`, wie
    `_auto_welle_id` daneben); (3) der klar erkennbare Platzhalter
    'set-?'. NIE eine plausible, aber falsche Kennung raten — ein ungueltiger
    Wert erzeugt in `befunde check` nur einen HINWEIS, nie einen Formfehler.

    FAIL-SOFT (Q-B, einzige erlaubte Fallback-Stelle = Systemgrenze): schlaegt das
    Eintragen fehl (Akte fehlt/nicht schreibbar o. ae.), bleibt der Lauf-Exit
    UNVERAENDERT — die Zaehlung ist Beigabe, kein Tor (bewusst asymmetrisch zum
    sonst fail-closed-Rest, wie `_melde_sicherung`). Kein `return` mit Exit-Wirkung.
    """
    # Selbst erzeugte Transport-/Listenfehler sagen nichts ueber das Modell.
    from verteiler import ist_transportstoerung
    if ist_transportstoerung(res.get('abbruch_grund'), _auto_ausfall_grund(res, grund)):
        return
    try:
        from datetime import datetime, timezone
        import befunde                                          # noqa: PLC0415

        modell = getattr(args, "model", None) or "?"
        set_wert = set_id if befunde._ist_set_id(set_id) else None
        if set_wert is None:
            # W-ABBAU-11: die Kennung kommt aus dem Ticket-Ordner des
            # Arbeitsverzeichnisses (`ticket-<nr>`, wie `_auto_welle_id`):
            import set_schalter                                  # noqa: PLC0415
            set_wert = set_schalter.ticket_kennung_aus_cwd(os.getcwd())
        if not set_wert:
            set_wert = "set-?"  # klar erkennbarer Platzhalter, KEIN geratenes Set

        now = datetime.now(timezone.utc)
        datum = now.strftime("%Y-%m-%d")
        # Lauf-id deterministisch aus Zeit+Set+Modell; nur Zeichen, die weder die
        # Tabellen-Pipe noch den Beleg-Trenner ' · ' stoeren.
        roh_id = "%s-%s-%s" % (now.strftime("%Y%m%dT%H%M%SZ"), set_wert, modell)
        beleg = "auto:" + re.sub(r"[\s|·]+", "_", roh_id)
        import gegencheck
        from ausfall_beleg import akten_text

        roh = gegencheck.ausfall_rohtext(res) or grund
        klasse, treffer = gegencheck.ausfall_einordnung(res)

        # PowerShell-kompatible Literale; alle Felder identisch zum Schreib-Kern.
        def quote(wert):
            return "'" + str(wert).replace("'", "''") + "'"

        sicher, kuerzung = akten_text(roh)
        werte = ("--datum", datum, "--set", set_wert, "--modell", modell,
                 "--bild", "?", "--grund", sicher, "--beleg", beleg + " " + kuerzung)
        befehl = "python scripts/befunde.py add-ausfall " + " ".join(
            quote(w) for w in werte)
        if out_dir is not None and vorher is not None:
            nachher = _git_stand(out_dir)
            if nachher is not None and nachher != vorher:
                sys.stderr.write("  Ausfall nicht eingetragen: git-Stand unter --out-dir "
                                 "hat sich geaendert. Ergebnis sichten; ist es "
                                 "unbrauchbar, Befehl ausfuehren: %s\n" % befehl)
                return
        befunde.fuege_ausfall(datum=datum, set_id=set_wert, modell=modell,
                              bild="?", grund=grund, beleg=beleg, rohtext=roh,
                              klasse=klasse, treffer=treffer,
                              konto=res.get("limit_konto") or gegencheck.konto(
                                  res.get("model"), cli=res.get("cli")),
                              fenster_ende=res.get("fenster_ende", "unbekannt"))
    except Exception as exc:  # noqa: BLE001 — Zaehler NIE ein Tor (Q-B, Systemgrenze)
        sys.stderr.write(
            "  ⚠ Automatik-Ausfallzaehlung uebersprungen (%s: %s) — Lauf-Exit "
            "unveraendert.\n" % (type(exc).__name__, exc))


# --------------------------------------------------------------------------- #
# W-KONT-BAUSCHLEIFE-1 — Helfer der Weiterzieh-Schleife (Fassung F4)
#
# Bei belegtem Kontingent-Ende zieht die Schleife (B1) IMMER zum naechsten
# Konto — auch wenn der Vorgaenger schon etwas geschrieben hat (Hans-Entscheid
# 2026-10-07: der Halbstand-Waechter ist zurueckgebaut). Laut statt still: der
# Folge-Bauer bekommt den Hinweis-Block (`_hinweis_vorgaenger`), Ende des
# Aufrufs und Ausfall-Akte den Vermerk (`_vermerk_weitergezogen`).
# --------------------------------------------------------------------------- #

HINWEIS_VORGAENGER_UEBERSCHRIFT = "## HINWEIS — Vorgaenger am leeren Konto abgebrochen"


class _Vorgaenger(list):
    """Vorgaenger-Paare; Ursachen-Merkmale nur fuer den Meldungs-Wortlaut.

    `gebremst`, `stoerung` und `leer` kennzeichnen auch gemischte Folgen.
    """

    stoerung = False
    gebremst = False
    leer = False


def _bau_konto(cli, model):
    """Konto-Schluessel des Paars (gegencheck.konto — derselbe Schluessel wie
    `kandidaten['konto']` und die Kontingent-Sperre) oder "".

    "" heisst: Klassifikator nicht ladbar oder Konto unbelegt — das Paar landet
    dann nur in der `benutzt`-Menge der Schleife (deren Sicherung genau dafuer
    da ist); es wird nie ein leeres Konto in die Menge genommen."""
    try:
        import gegencheck                                       # noqa: PLC0415
    except ImportError as exc:
        sys.stderr.write("WARNUNG: Konto-Auskunft nicht ladbar (%s: %s) — das "
                         "Paar wird nur als benutzt vermerkt.\n"
                         % (type(exc).__name__, exc))
        return ""
    return gegencheck.konto(model, cli=cli) or ""


def _git_pfade(out_dir):
    """Laut git veraenderte Pfade im Bau-Ordner -> Liste (auch leer) oder None.

    `git status --porcelain -- <out_dir>` OHNE `--ignored`; die Pfade stehen,
    wie git sie meldet (relativ zur Repo-Wurzel, Umbenennung als `ALT -> NEU`).
    None = nicht bestimmbar: kein Ordner, kein Repo, git fehlt, git-Fehler
    oder Zeitueberlauf (30 s, dieselbe Grenze wie `_git_stand`). Nur Hilfe fuer
    den Hinweis-Block — an der Liste haengt kein Urteil, kein Halt, kein
    Exit-Wechsel."""
    od = os.path.realpath(str(out_dir))
    if not os.path.isdir(od):
        return None
    try:
        import git_lesen
        cp = lastsicht.run(subprocess.Popen, ["git", "-C", od, "status", "--porcelain", "--", od],
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=30, env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    except (OSError, subprocess.TimeoutExpired):
        return None
    if cp.returncode != 0:
        return None
    return [zeile[3:] for zeile in cp.stdout.splitlines() if zeile]


def _hinweis_vorgaenger(vorgaenger, out_dir):
    """Fester Hinweis-Block an den Folge-Bauer (Bauplan SYS-KONTINGENT-ROBUST-01,
    Korrektur F4 Punkt 2) — "\\n\\n" + Block, ohne Schluss-Umbruch; er steht
    zwischen Auftrag und Format-Anweisung.

    `vorgaenger`: die (cli, model)-Paare, die fuer diesen Auftrag an Bremse,
    Stoerung oder leerem Konto endeten, in Lauf-Reihenfolge (vorne ggf. das per `--bau-ausschluss
    konto=...` uebergebene Paar). Die Pfadliste wird je Zug frisch bestimmt
    (`_git_pfade`), ungekuerzt; nicht bestimmbar -> Zeile "(Pfadliste nicht
    bestimmbar)", leer -> "(git meldet keine veraenderten Pfade)".

    BENANNTE GRENZE (Wert · Quelle · Konsequenz): zwei Modelle koennen
    nacheinander an derselben halben Arbeit bauen · Bauplan Korrektur F4
    Punkt 7 (Hans-Entscheid 2026-10-07) · das zweite ist ueber diesen Block
    informiert, das Audit nach dem Bau prueft das Ergebnis; die Pfadliste ist
    Hilfe ohne Gewaehr (sie kann unvollstaendig sein oder fehlen, z. B. fuer
    ignorierte Orte oder ausserhalb eines Repos)."""
    pfade = _git_pfade(out_dir)
    if getattr(vorgaenger, "gebremst", False):
        ueberschrift = "## HINWEIS — Vorgaenger abgebrochen (Gleichzeitigkeits-Bremse)"
        anlass = "an " + _anlass_weitergezogen(vorgaenger)
    elif getattr(vorgaenger, "stoerung", False):
        ueberschrift = "## HINWEIS — Vorgaenger abgebrochen (Anbieter-Stoerung)"
        anlass = "an Anbieter-Stoerung oder leerem Konto"
    else:
        ueberschrift, anlass = HINWEIS_VORGAENGER_UEBERSCHRIFT, "am leeren Konto"
    zeilen = [
        ueberschrift,
        "Vor dir lief(en) fuer diesen Auftrag %d Bau-Modell(e), die %s "
        "endeten: %s." % (len(vorgaenger), anlass,
                          ", ".join("%s/%s" % paar for paar in vorgaenger)),
        "Pruefe den vorgefundenen Stand, bevor du weiterbaust.",
        "Laut git veraenderte Pfade im Bau-Ordner (nur als Hilfe, ohne Gewaehr "
        "— die Liste kann unvollstaendig sein oder fehlen, obwohl etwas "
        "angefasst wurde):",
    ]
    if pfade is None:
        zeilen.append("(Pfadliste nicht bestimmbar)")
    elif not pfade:
        zeilen.append("(git meldet keine veraenderten Pfade)")
    else:
        zeilen.extend("- " + pfad for pfad in pfade)
    return "\n\n" + "\n".join(zeilen)


def _anlass_weitergezogen(vorgaenger):
    """Nur belegte Ursachen nennen; alte Listen bleiben Leer-Vorgaenger."""
    if getattr(vorgaenger, "gebremst", False):
        anlaesse = ["Gleichzeitigkeits-Bremse"]
        if vorgaenger.stoerung:
            anlaesse.append("Anbieter-Stoerung")
        if vorgaenger.leer:
            anlaesse.append("leerem Konto")
        return " oder ".join(anlaesse)
    return ("Anbieter-Stoerung" if getattr(vorgaenger, "stoerung", False)
            else "leerem Konto")


def _vermerk_weitergezogen(vorgaenger):
    """Der eine Vermerk-Wortlaut fuer Abschluss-Zeile und Ausfall-Akte."""
    return "nach %s weitergezogen, %d Vorgaenger" % (
        _anlass_weitergezogen(vorgaenger), len(vorgaenger))


def _mit_vermerk(grund, vorgaenger):
    """Grund-Text der Ausfall-Akten-Zeile: unveraendert ohne Vorgaenger (fester
    Weg, erster Zug ohne Ausschluss-Konto), sonst mit angehaengtem Vermerk."""
    if not vorgaenger:
        return grund
    return "%s — %s" % (grund, _vermerk_weitergezogen(vorgaenger))


# --------------------------------------------------------------------------- #
# Bericht sichtbar machen + git-gestuetzte Meldung (W-ENVELOPE-BERICHT-1)
# --------------------------------------------------------------------------- #

BERICHT_MAX_ZEICHEN = 4000
"""Deckel NUR fuer den auf stderr GEZEIGTEN Bericht-Auszug (Handgriff 1/2).

Wert: 4000 · Quelle: ⚠ BAUCH (keine Messung) — ein Vielfaches eines Terminal-
Schirms, genug fuer einen Ankuendigungs-/Fehler-Absatz eines Modells.
Konsequenz: laengere Berichte werden fuer die stderr-ANZEIGE gekappt (sichtbare
Marke); der VOLLTEXT bleibt ungekappt in der gesicherten Datei
(sichere_rohausgabe), auf die die Meldung zeigt. KEIN Datenverlust — nur die
Bildschirm-Anzeige ist begrenzt, damit ein 60-kB-Modelltext das Log nicht flutet.
"""


def _zeige_bericht(text, quelle, args=None, volltext_pfad=None, *, sicherungsversuch=True):
    """Zeigt einen (ggf. gekappten) Bericht-Auszug auf stderr. Ohne Rueckwirkung.

    Handgriff 1/2 (W-ENVELOPE-BERICHT-1): der Bericht wird dem AUFRUFER sichtbar
    gemacht (stderr), nicht nur weggelegt. VOLLSTAENDIG gekapselt — wirft NIE
    (Beigabe, kein Tor, wie _melde_sicherung).

    Blocker 2 (Audit-Fix-Runde): ueberschreitet der Bericht den Anzeige-Deckel,
    geht der VOLLTEXT NICHT verloren — auf BEIDEN Pfaden (Erfolg wie Fehler).
    Erfolgs-Berichte werden unabhaengig von der Laenge vorab gesichert und
    ihr Pfad hereingereicht (`volltext_pfad`), ohne `args`: kein zweiter Versuch
    bei einem Schreibfehler. Kurze Anzeigen nennen keinen zusaetzlichen Pfad
    (wortgleiche Graph-Berichte bleiben gleich). Sonst sichert die Funktion ueber
    `sichere_rohausgabe` (braucht `args` fuer cli/model). Gelingt keine Sicherung,
    wird der Verlust EHRLICH beziffert statt still zugesagt.

    Blocker 3 (Audit-Fix-Runde): JEDE Inhaltszeile wird mit "  | " eingerueckt.
    So beginnt KEINE ausgegebene Zeile mit einem Fingerabdruck-Praefix
    ("FEHLER:"/"WARNUNG:"/"GEHEIMNIS-RIEGEL") — auch dann nicht, wenn der
    Modelltext selbst eine solche Zeile enthaelt. Vorher schuetzte nur der
    prefix-freie Block-Rahmen die Rahmenzeilen, nicht den Inhalt
    (graph_prototype e1_fehlergrund, :1408-1416). Die Rahmen-/Schwanzzeilen
    beginnen ebenfalls nicht mit einem Praefix.
    """
    try:
        if not isinstance(text, str) or not text.strip():
            return
        voll = text.strip()
        schwanz = None
        if len(voll) > BERICHT_MAX_ZEICHEN:
            auszug = voll[:BERICHT_MAX_ZEICHEN]
            # Volltext sichern (Blocker 2): erst ein bereits gesicherter Pfad,
            # sonst selbst sichern, sonst den Verlust ehrlich benennen.
            pfad = volltext_pfad
            if pfad is None and args is not None and sicherungsversuch:
                pfad = sichere_rohausgabe(voll, "Bericht-Volltext (%s)" % quelle,
                                          getattr(args, "cli", None),
                                          getattr(args, "model", None),
                                          lauf_rolle=getattr(args, "lauf_rolle", "bauer"))
            if pfad is not None:
                schwanz = ("  …[Anzeige gekappt bei %d von %d Zeichen — "
                           "Volltext: %s]" % (BERICHT_MAX_ZEICHEN, len(voll), pfad))
            else:
                schwanz = ("  …[Anzeige gekappt bei %d von %d Zeichen — Volltext "
                           "NICHT gesichert, %d Zeichen gehen verloren]"
                           % (BERICHT_MAX_ZEICHEN, len(voll),
                              len(voll) - BERICHT_MAX_ZEICHEN))
        else:
            auszug = voll
        # Blocker 3: jede Inhaltszeile entschaerfen (kein Grund-Praefix am Anfang).
        auszug = auszug.replace("\r\n", "\n").replace("\r", "\n")
        sicher = "\n".join("  | " + z for z in auszug.split("\n"))
        rolle = getattr(args, "lauf_rolle", "bauer") if args is not None else "bauer"
        rollen_text = "" if rolle == "bauer" else "; lauf_rolle=" + rolle
        sys.stderr.write("\n--- Modell-Bericht (%s%s) ---\n%s\n" % (quelle, rollen_text, sicher))
        if schwanz:
            sys.stderr.write("%s\n" % schwanz)
        sys.stderr.write("--- Ende Modell-Bericht ---\n")
    except Exception:  # noqa: BLE001 — nie ein Tor, auch nicht beim Zeigen
        pass


def _arbeitsbaum_hat_geschrieben(out_dir):
    """(status, detail) — belegt per git, ob unter out_dir Dateien geschrieben wurden.

    Handgriff 3 (W-ENVELOPE-BERICHT-1). status ist EINE von drei Aussagen:
      "dateien"   — git meldet neue/geaenderte Eintraege unter out_dir
      "leer"      — git zeigt KEINE Aenderung unter out_dir (auch keine
                    ignorierte). GRENZE: ein identisches Ueberschreiben einer
                    getrackten Datei bliebe fuer git unsichtbar — "leer" heisst
                    also "keine sichtbare Aenderung", nicht absolut "nichts".
      "unbekannt" — nicht entscheidbar (kein git / kein Repo / out_dir fehlt)

    WARUM fail-soft Richtung "unbekannt" und NICHT Richtung "leer": die Meldung
    „build.py hat NICHTS geschrieben" darf nur fallen, wenn der Arbeitsbaum das
    BESTAETIGT. Kann git das nicht (kein Repo, git fehlt), waere ein „leer"
    geraten — genau die Falschaussage, die Handgriff 3 abstellt. Also lieber
    „unbekannt" melden als ein „nichts" behaupten, das wir nicht belegen koennen.

    GRENZE, ehrlich (kein stilles Limit): der Pathspec ist out_dir. Ist out_dir
    die Repo-Wurzel, faengt der Status auch UNRELATED offene Aenderungen ein —
    dann kann „dateien" auch ohne diesen Bau-Lauf wahr sein. Das ist die beste
    verfuegbare Naeherung fuer „hat das Modell hierher geschrieben?"; die
    gesicherte Rohausgabe bleibt der Beleg fuer den Menschen, kein Automat
    urteilt daraus. timeout=30 s (Buchhaltungs-Subprozess).
    """
    try:
        od = os.path.realpath(str(out_dir))
    except OSError as exc:
        return "unbekannt", "out_dir nicht aufloesbar: %s" % exc
    if not os.path.isdir(od):
        return "unbekannt", "out_dir existiert nicht: %s" % od
    try:
        # --ignored ist zwingend (Blocker 1): ein --out-dir kann in einem
        # .gitignore'ten Pfad liegen (belegt: _runtime/* und output/ sind
        # ganz ignoriert). Ohne --ignored listet git dort GESCHRIEBENE Dateien
        # NICHT -> die Funktion saehe faelschlich "leer". Blindfleck, der bleibt:
        # ein identisches Ueberschreiben einer getrackten Datei zeigt git nicht
        # (darum sagt die "leer"-Meldung "keine Aenderung", nicht absolut "nichts").
        import git_lesen
        cp = lastsicht.run(subprocess.Popen,
            ["git", "-C", od, "status", "--porcelain", "--ignored", "--", od],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30, env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    except Exception as exc:  # noqa: BLE001 — git fehlt/kaputt => nicht entscheidbar
        return "unbekannt", "git nicht ausfuehrbar: %s" % exc
    if cp.returncode != 0:
        return "unbekannt", ("git status rc=%s: %s"
                             % (cp.returncode, (cp.stderr or "").strip()[:200]))
    if cp.stdout.strip():
        return "dateien", cp.stdout.strip()[:400]
    return "leer", ""


# --------------------------------------------------------------------------- #
# Pfad-Sicherheit (minimal, kein 1000-Layer). realpath-Vergleich gegen --out-dir.
# --------------------------------------------------------------------------- #

def safe_target(rel_path, out_dir):
    """(abs_target, error). error != "" => Verletzung (nichts schreiben).

    Regeln: relativ (kein absoluter Pfad), keine '..'-Bestandteile (Traversal),
    Ziel muss real unter out_dir landen (os.path.realpath-Praefix-Vergleich).
    """
    p = str(rel_path)
    # Absoluter Pfad (POSIX / oder Windows-Laufwerk/UNC) => raus.
    if os.path.isabs(p) or (os.name == "nt" and Path(p).drive):
        return None, "absoluter Pfad verboten: %r" % p
    # '..'-Bestandteil in irgendeiner Komponente (Slash ODER Backslash) => raus.
    parts = p.replace("\\", "/").split("/")
    if ".." in parts:
        return None, "'..'-Traversal verboten: %r" % p
    out_real = os.path.realpath(str(out_dir))
    target_real = os.path.realpath(os.path.join(out_real, p))
    # Praefix-Vergleich mit Separator, damit /out-dir-evil nicht als Kind von
    # /out-dir durchrutscht.
    if target_real != out_real and not target_real.startswith(out_real + os.sep):
        return None, "Ziel landet ausserhalb von --out-dir: %r" % p
    return target_real, ""


# --------------------------------------------------------------------------- #
# Materialisierung (W-KONT-4-INTEG B3): den verifizierten merge-tree-Baum in
# den Ziel-Arbeitsbaum uebernehmen. Erste echte Zielschreibung — der M3-Vertrag
# (Konflikt = STOP, nichts anfassen) gilt auf jedem Ausgang vor "ok".
# --------------------------------------------------------------------------- #

GIT_TIMEOUT_S = 120
"""Einzelauftrag-Grenze fuer die git-Aufrufe der Materialisierung in s.

Wert: 120 · Quelle: ⚠ BAUCH (keine Messung) — ein Vielfaches der 30-s-
Buchhaltungsgrenze (Subprozess-Aufrufe oben), weil worktree add/remove Plattenarbeit
leisten. Konsequenz bei Riss: subprocess.TimeoutExpired fliegt als "fehler"
mit Grund, der Ziel-Arbeitsbaum bleibt unangetastet (merge-tree/ls-tree/hash-
object lesen nur; geschrieben wird erst danach).
"""


def _git_run(args, cwd, timeout=GIT_TIMEOUT_S):
    """Ein git-Einzelaufruf mit fester Zeitgrenze; gibt subprocess.CompletedProcess zurueck."""
    import git_lesen
    return lastsicht.run(subprocess.Popen, ["git"] + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          cwd=str(cwd), env=git_lesen.lese_umgebung(), **verborgen_kwargs())


def _ls_tree(repo, commitish):
    """{pfad: (mode, oid)} aus `git ls-tree -r -z`, oder None bei Ausfall."""
    cp = _git_run(["ls-tree", "-r", "-z", str(commitish)], cwd=repo)
    if cp.returncode != 0:
        return None
    out = {}
    for eintrag in cp.stdout.split("\0"):
        if not eintrag:
            continue
        meta, pfad = eintrag.split("\t", 1)
        mode, _typ, oid = meta.split()
        out[pfad] = (mode, oid)
    return out


def _pfad_unter(ziel, pfad):
    return os.path.join(str(ziel), *pfad.split("/"))


def materialisiere_baum(base, result, target, ziel_dir, melder=None):
    """Einen verifizierten merge-tree-Baum in den Ziel-Arbeitsbaum uebernehmen.

    Eingaben: `base`/`result`/`target` sind Git-Objekt-Hashes (Commits) aus dem
    SELBEN Repo wie `ziel_dir` (gemeinsamer Objektspeicher, kein Objekt-Transfer).
    Ablauf (Muster der Uebernahme-Probe plan/_runtime/W-KONT-4_takeover_probe_20260914_a7b3d9):
      1. Ziel muss ein sauberer Arbeitsbaum sein — uncommittete Aenderungen an
         getrackten Dateien => STOP ("dirty"), nichts angefasst. Ungetrackte
         FREMDE Dateien bleiben unangetastet; eine KOLLIDIERENDE ungetrackte
         Datei (gleicher Pfad wie ein Ergebnis-Pfad) wird VOR dem ersten
         Schreiben benannt => STOP ("kollision").
      2. `git merge-tree --write-tree --merge-base=<base> <result> <target>` —
         reines Plumbing, fasst nichts an. Konflikt (Exit 1) => STOP ("konflikt")
         mit benannter Datei; Ziel-Ref und Bytes bleiben identisch (M3, gemessen).
      3. Verifikation per ls-tree gegen die Quell-Commits: je Pfad muss der
         zusammengeführte Baum die Ergebnis-Aenderung tragen (Ergebnis geändert),
         sonst die Ziel-Aenderung (nur Ziel geändert), sonst den Base-Stand;
         Loeschungen nur, wo result geloescht hat. Jede Abweichung => STOP
         ("verify"), kein Zielschreibvorgang.
      4. Materialisierung per Wegwerf-Worktree-Checkout (Design-Entscheidung
         dieser Welle, gegen Index/apply): der verifizierte Baum wird in einem
         Wegwerf-Worktree echt ausgecheckt (Checkout-Faehigkeit wird bewiesen),
         die Datei-Bytes von dort in den Ziel-Arbeitsbaum uebertragen und
         afterwards per `git hash-object --no-filters` gegen die Baum-OIDs
         nachgeprueft. BEWUSST NICHT: `git reset --hard` auf den Ziel-HEAD, kein
         Index-/Ref-Eingriff — das Ergebnis liegt als uncommitteter Stand im
         Ziel; der Aufrufer committet (Router). `-c core.autocrlf=false` beim
         Checkout haelt die Bytes filter-frei, damit die Hash-Nachpruefung
         deterministisch ist.
      5. Nachpruefung: Ziel-Ref vorher == nachher (niemand committet hier);
         je geschriebenem Pfad Blob-Hash == Baum-OID, je geloeschtem Pfad
         Abwesenheit. Abweichung => STOP ("verify") mit Grund.

    Rueckgabe: (status, meldung, pfade) — status in
      "ok"        uebernommen; pfade = geaenderte/geloeschte relative Pfade
      "konflikt"  Merge-Konflikt, NICHTS angefasst (benannte Datei in meldung)
      "kollision" ungetrackte Fremddatei auf Ergebnis-Pfad, NICHTS angefasst
      "dirty"     uncommittete Aenderungen am Ziel, NICHTS angefasst
      "verify"    Baum-/Nach-Verifikation fehlgeschlagen, NICHTS/Nur pruefbar
      "fehler"    git-/IO-Ausfall, NICHTS angefasst
    Der Melder (Default stderr) bekommt jede Lage als Zeile.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    ziel = str(ziel_dir)
    if not os.path.isdir(ziel):
        return "fehler", "Ziel-Verzeichnis existiert nicht: %s" % ziel, []
    cp = _git_run(["rev-parse", "--is-inside-work-tree"], cwd=ziel)
    if cp.returncode != 0 or cp.stdout.strip() != "true":
        return "fehler", ("Ziel ist kein Git-Arbeitsbaum: %s (%s)"
                          % (ziel, cp.stderr.strip()[:200])), []
    cp = _git_run(["status", "--porcelain"], cwd=ziel)
    if cp.returncode != 0:
        return "fehler", "git status scheiterte: %s" % cp.stderr.strip()[:200], []
    verschmutzt = [z for z in cp.stdout.splitlines() if z and not z.startswith("??")]
    if verschmutzt:
        meldung = ("Ziel hat uncommittete Aenderungen an getrackten Dateien -> "
                   "STOP, nichts angefasst: %s" % "; ".join(verschmutzt[:10]))
        melder("[materialisiere] %s\n" % meldung)
        return "dirty", meldung, []
    ref_cp = _git_run(["rev-parse", "HEAD"], cwd=ziel)
    if ref_cp.returncode != 0:
        return "fehler", "Ziel-HEAD nicht lesbar: %s" % ref_cp.stderr.strip()[:200], []
    ref_vorher = ref_cp.stdout.strip()

    # 1) Dreiweg nur messen (Plumbing — mergt in den Objektspeicher, beruehrt
    #    weder Refs noch Arbeitsbaum; deshalb ist "unangetastet" hier belegbar).
    mt = _git_run(["merge-tree", "--write-tree",
                   "--merge-base=%s" % base, str(result), str(target)], cwd=ziel)
    if mt.returncode != 0:
        if mt.returncode != 1:
            # git-Vertrag: 1 = Konflikt, ALLES andere ist ein Ausfall (z.B.
            # 128 unbekanntes Objekt) — kein Konflikt, aber derselbe STOP.
            return ("fehler", "merge-tree scheiterte (rc %s): %s"
                    % (mt.returncode, mt.stderr.strip()[:200]), [])
        konflikte = [z.rsplit(" in ", 1)[-1].strip()
                     for z in mt.stdout.splitlines() if z.startswith("CONFLICT")]
        meldung = ("Merge-Konflikt -> STOP, Ziel und Ergebnis unangetastet "
                   "(Ziel-Ref %s bleibt): %s"
                   % (ref_vorher[:12], ", ".join(konflikte) or mt.stdout.strip()[:200]))
        melder("[materialisiere] %s\n" % meldung)
        return "konflikt", meldung, []
    zeilen = mt.stdout.strip().splitlines()
    baum = zeilen[0].strip() if zeilen else ""
    if not baum:
        return "fehler", "merge-tree lieferte keinen Baum", []

    # 2) Verifikation: ls-tree des zusammengeführten Baums gegen die Quell-Commits.
    merged = _ls_tree(ziel, baum)
    base_t = _ls_tree(ziel, base)
    result_t = _ls_tree(ziel, result)
    target_t = _ls_tree(ziel, target)
    if merged is None or base_t is None or result_t is None or target_t is None:
        return "fehler", "ls-tree gegen Quell-Commits nicht lesbar", []
    for pfad, (_mode, oid) in merged.items():
        r = result_t.get(pfad)
        b = base_t.get(pfad)
        t = target_t.get(pfad)
        result_geaendert = r is not None and r != b
        ziel_geaendert = t is not None and t != b
        if result_geaendert:
            if oid != r[1]:
                meldung = ("Verifikation fehlgeschlagen: %s traegt nicht das "
                           "Ergebnis-Blob -> kein Zielschreibvorgang." % pfad)
                melder("[materialisiere] %s\n" % meldung)
                return "verify", meldung, []
        elif ziel_geaendert:
            if oid != t[1]:
                meldung = ("Verifikation fehlgeschlagen: %s verliert die "
                           "Ziel-Aenderung -> kein Zielschreibvorgang." % pfad)
                melder("[materialisiere] %s\n" % meldung)
                return "verify", meldung, []
        elif oid != (b[1] if b is not None else None):
            meldung = ("Verifikation fehlgeschlagen: %s aus dem Nichts im "
                       "Merge-Baum -> kein Zielschreibvorgang." % pfad)
            melder("[materialisiere] %s\n" % meldung)
            return "verify", meldung, []
    for pfad in set(base_t) | set(result_t) | set(target_t):
        if pfad in merged:
            continue
        if pfad not in base_t or pfad in result_t:
            meldung = ("Verifikation fehlgeschlagen: %s fehlt im Merge-Baum, "
                       "ohne dass das Ergebnis es loeschte -> kein "
                       "Zielschreibvorgang." % pfad)
            melder("[materialisiere] %s\n" % meldung)
            return "verify", meldung, []

    # 3) Materialisierung per Wegwerf-Worktree-Checkout.
    tmp = tempfile.mkdtemp(prefix="ks_materialisiere_")
    worktree_da = False
    try:
        ct = _git_run(["-c", "user.name=KS-Bau-Wegwerf", "-c", "user.email=ks@wegwerf.local",
                       "commit-tree", baum,
                       "-m", "W-KONT-4 Materialisierung (Wegwerf-Commit, niemals Ref)"],
                      cwd=ziel)
        if ct.returncode != 0:
            return "fehler", "commit-tree scheiterte: %s" % ct.stderr.strip()[:200], []
        wegwerf_commit = ct.stdout.strip()
        wa = _git_run(["-c", "core.autocrlf=false", "worktree", "add", "--detach",
                       tmp, wegwerf_commit], cwd=ziel)
        if wa.returncode != 0:
            return "fehler", ("Wegwerf-Worktree-Checkout scheiterte: %s"
                              % wa.stderr.strip()[:200]), []
        worktree_da = True
        # Kollisions-Guard VOR dem ersten Schreiben: eine ungetrackte Fremd-
        # datei auf einem Ergebnis-Pfad wird nie still ueberschrieben.
        for pfad in sorted(merged):
            if pfad not in target_t and os.path.lexists(_pfad_unter(ziel, pfad)):
                meldung = ("Ungetrackte Datei auf Ergebnis-Pfad -> STOP, nichts "
                           "angefasst: %s" % pfad)
                melder("[materialisiere] %s\n" % meldung)
                return "kollision", meldung, []
        geschrieben = []
        for pfad, (mode, _oid) in sorted(merged.items()):
            if pfad in target_t and target_t[pfad][1] == merged[pfad][1]:
                # Im Ziel bereits EXAKT dieser Stand — kein Schreibvorgang
                # (der Rueckgabe-Vertrag zaehlt nur geaenderte/geloeschte).
                continue
            with open(os.path.join(tmp, *pfad.split("/")), "rb") as fh:
                daten = fh.read()
            zielpfad = _pfad_unter(ziel, pfad)
            eltern = os.path.dirname(zielpfad)
            if eltern:
                os.makedirs(eltern, exist_ok=True)
            with open(zielpfad, "wb") as fh:
                fh.write(daten)
            if os.name != "nt" and mode == "100755":
                os.chmod(zielpfad, 0o755)  # noqa: S103 - Git-Modus 100755 des exportierten Baums wiederherstellen
            geschrieben.append(pfad)
        for pfad in sorted(set(target_t) - set(merged)):
            zielpfad = _pfad_unter(ziel, pfad)
            if os.path.isfile(zielpfad):
                os.remove(zielpfad)
                geschrieben.append(pfad)
        # 4) Nachpruefung: je Pfad Blob-Hash == Baum-OID / Loeschung belegt;
        #    dazu Ziel-Ref unveraendert (niemand committet hier).
        for pfad in geschrieben:
            zielpfad = _pfad_unter(ziel, pfad)
            if pfad in merged:
                hv = _git_run(["hash-object", "--no-filters", zielpfad], cwd=ziel)
                if hv.returncode != 0 or hv.stdout.strip() != merged[pfad][1]:
                    meldung = ("Nachpruefung fehlgeschlagen: %s traegt nicht den "
                               "verifizierten Blob -> laut benannt, kein stiller "
                               "Stand." % pfad)
                    melder("[materialisiere] %s\n" % meldung)
                    return "verify", meldung, geschrieben
            elif os.path.lexists(zielpfad):
                meldung = ("Nachpruefung fehlgeschlagen: %s wurde nicht geloescht."
                           % pfad)
                melder("[materialisiere] %s\n" % meldung)
                return "verify", meldung, geschrieben
        ref_cp = _git_run(["rev-parse", "HEAD"], cwd=ziel)
        if ref_cp.returncode != 0 or ref_cp.stdout.strip() != ref_vorher:
            return ("fehler", "Ziel-Ref hat sich waehrend der Uebernahme veraendert "
                    "(vorher %s, nachher %s)" % (ref_vorher[:12],
                                                 ref_cp.stdout.strip()[:12]), geschrieben)
        meldung = ("Uebernommen: %d Pfad(e) geaendert/geloescht aus verifiziertem "
                   "Baum %s (Ziel-Ref %s unveraendert, uncommittet — committet "
                   "der Aufrufer)."
                   % (len(geschrieben), baum[:12], ref_vorher[:12]))
        melder("[materialisiere] %s\n" % meldung)
        return "ok", meldung, geschrieben
    finally:
        if worktree_da:
            rm = _git_run(["worktree", "remove", "--force", tmp], cwd=ziel)
            if rm.returncode != 0:
                # Laut statt still: ein stehen gebliebener Wegwerf-Worktree
                # verdraengt keine Arbeit, aber er wird benannt.
                melder("[materialisiere] WARNUNG: Wegwerf-Worktree %s konnte nicht "
                       "entfernt werden (%s)\n" % (tmp, rm.stderr.strip()[:200]))
            _git_run(["worktree", "prune"], cwd=ziel)


def mainfolder_error(path, label):
    """"" wenn 'path' unbedenklich ist, sonst die fertige stderr-Meldung (=> EX_PATH).

    Nutzt AUSSCHLIESSLICH den geteilten Kern checks/mainfolder.py (Ein-Werkzeug-
    Prinzip: keine eigene 01_Agent-Regel hier). `base` = os.getcwd(), weil --out-dir
    ein CLI-Argument ist und relative CLI-Pfade gegen das aktuelle Arbeitsverzeichnis
    gemeint sind (der Kern raet per Vertrag NICHT selbst ueber getcwd — der Aufrufer
    liefert die base). Kern nicht ladbar => fail-closed (blocken + laute Meldung).
    """
    if is_main_target is None:
        return ("FEHLER: Hauptordner-Kern (scripts/hooks/checks/mainfolder.py) nicht "
                "ladbar -> fail-closed, nichts gebaut, nichts geschrieben.\n%s\n"
                % (_MAINFOLDER_ERR,))
    try:
        hit = is_main_target(str(path), base=os.getcwd())
    except Exception as exc:  # noqa: BLE001  fail-closed auch bei Kern-Fehler
        return ("FEHLER: Hauptordner-Pruefung fehlgeschlagen -> fail-closed, nichts "
                "gebaut, nichts geschrieben.\n%s\n" % (exc,))
    if hit:
        return ("FEHLER: %s liegt im Hauptordner -> nichts gebaut, "
                "nichts geschrieben.\n" % label)
    return ""


from modellkarte import hat_bau_freigabe


def _bau_karte(melder=None):
    """Seam: liefert je Abrufname die Freigaben + das Basismodell aus der
    Hand-Kategorisierung (modellkarte.py -> REFERENZ_Modell-Kategorien-v0.md).

    Rueckgabe: {(cli, model): {"freigabe": frozenset[str], "basismodell": str}}.
    Root-Fix: KEIN Hardcode der bau-geeigneten Namen hier — die Wahrheit steht in
    der Handliste, build.py liest sie nur. Eigene Funktion (nicht inline), damit
    Tests sie ohne die echte REFERENZ mocken koennen (Muster: run_adapter-Seam).

    LAZY-Import: fester und automatischer Weg lesen dieselbe Karte.
    """
    if str(_HERE) not in sys.path:
        sys.path.insert(0, str(_HERE))
    import modellkarte                                         # noqa: PLC0415
    quelle = modellkarte.kategorie_quelle()
    return {
        schluessel: {"freigabe": urteil["freigabe"],
                     "basismodell": urteil["basismodell"]}
        for schluessel, urteil in quelle.items()
    }


def _waehle_bau_modell(melder=None, ausschluss=None, leere_konten=None,
                       benutzt=None, wahl_info=None, gebremste_konten=None):
    """Bau-Modell ueber die GETEILTE Rotations-Engine ziehen (opt-in --modellwahl).

    `ausschluss` (optional, nur aus --bau-ausschluss): (art, cli, modell) aus
    `_parse_bau_ausschluss`. Wirkt zwischen Freigabe-Filter und Basismodell-Dedupe:
    Art "modell" nimmt alle Zugaenge desselben Basismodells (Karten-Feld
    `basismodell`) aus dem Zug, Art "konto" nur den einen Abrufnamen. Ohne Angabe
    ist die Kette unveraendert.

    `leere_konten`/`benutzt` (optional, W-KONT-BAUSCHLEIFE-1, Vertrag Punkt 3):
    das GEDAechtnis EINES Aufrufs — die Konten, die in DIESEM Aufruf leer
    gemeldet wurden (Schluessel `gegencheck.konto`, derselbe wie
    `kandidaten['konto']`), und die schon benutzten (cli, model)-Paare (Sicherung
    fuer fehlenden/leeren Konto-Schluessel). Beides wirkt an derselben Stelle wie
    `--bau-ausschluss` (danach, vor dem Basismodell-Dedupe), weiter unter dem
    `zieh`-Schloss. Ohne die Angaben gilt nur der persistierte Kontostand;
    #6187: `gebremste_konten` fuehrt kurze Bremsen dieses Aufrufs auch ohne
    schreibbaren Merker weich weiter: freie zuerst, Bremse als letzter Ausweg.
    Kein Zaehler: das Ende kommt aus dem endlichen Kandidaten-Pool.

    SYS-BAUMODELLWAHL-01 Welle A: build.py wird der erste Bau-Knoten AUF der
    Auswahl-Engine. Dieselbe Kette wie der Pruefer (gegencheck.py:576-580 + zieh
    :700), nur mit BAU-Filter (SCHREIBFAEHIGE_CLIS), Freigabe-Filter + Basis-
    Dedupe und dem eigenen Rotations-Schluessel "bauer":

      kandidaten("bauer")            -> sortiere+gesperrt schon angewandt
                                        (rang_gesperrt-Markierung inklusive)
      Filter cli in SCHREIBFAEHIGE_CLIS -> Bau-Filter, KEIN cli-Vorzug
      Filter bau/bau-aufsicht         -> nur von Hand als Bau freigegebene
                                        Modelle (Handliste, KEIN Hardcode hier);
                                        unbekannter/fehlender Eintrag => raus
                                        (fail-closed Richtung "nicht bauen")
      Basismodell-Dedupe             -> pro echtem Modell nur EIN Abrufname, damit
                                        ein Modell mit drei Zugaengen die Rotation
                                        nicht dreifach belegt
      reihum(pool, zuletzt)          -> wer zuletzt baute, ans ENDE
                                        (Modellflexibilitaet: nicht immer dasselbe)
      erstes rang_gesperrt == 0      -> freie zuerst; kurze Bremse als letzter Ausweg
      kontingent_hinten              -> voll+alt bleibt waehlbar, stabil hinten
      alles unter EINEM Schloss ueber zieh("bauer", waehle_fn) (Wahl + Vermerk).

    E3 (SYS-MODELLWAHL-NEU-01 W-MW-2): der Kontingent-Stand wird EINMAL je Zug,
    VOR `zieh("bauer")` gelesen (`kontingent_stand.lies`) und an
    `eskalation.kandidaten` hineingereicht; leere Konten ueberspringt die Wahl.

    KEIN cli-Vorzug, KEIN Claude-Sonder-Rueckfall, kein Modell bevorzugt/
    benachteiligt (Claude gleichberechtigt IN der freigegebenen Menge) — Hans-Entscheid
    2026-08-28. Ausdruecklich NICHT versprochen: exakte Pro-Konto-Gleichverteilung;
    `reihum` merkt sich Modellnamen bis VERMERK_MAX=8, nicht Wallets — Ziel ist
    Modellflexibilitaet UEBER die geeignete Menge (nicht mehr nur der Claude-Kopf
    der langen Kandidatenliste, der Audit-NO-GO von Welle A).

    `wahl_info` (optional): erhaelt `kontingent_bis` nur, wenn kein Modell
    frei ist, mindestens ein geeignetes Bau-Konto wegen `leer` fehlt und
    kein geeignetes Konto ausschliesslich durch das Aufruf-Gedaechtnis fehlt.

    Rueckgabe: (cli, model) — oder None, wenn NICHTS geeignet+frei ist (Pool leer,
    nichts fuer Bau freigegeben oder alle geeigneten Konten hart gesperrt).
    Nur kurz gebremste Konten bleiben als letzter Ausweg waehlbar. None fuehrt in
    cmd_build zum fail-closed-Abbruch (EX_RUN_ERROR); KEIN Griff auf ein
    hart gesperrtes, ungeeignetes oder festes Modell.

    LAZY-Import der Engine (nur hier, nicht auf Modulebene): der Alt-Weg
    (fester --model) zieht die Import-Kette build->eskalation->gegencheck/
    model_scores/pruefer_rotation/model_registry/modellkarte NICHT. Verifiziert
    (Welle A): kein Zirkel-Import (kein Modul importiert `build` auf Modulebene
    ausser graph_starter.py, das es selbst lazy tut). Ein-Werkzeug-Prinzip:
    build.py baut KEINE zweite Rotations-Mechanik, es benutzt pruefer_rotation.
    reihum/zieh wie der Pruefer.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    if str(_HERE) not in sys.path:
        sys.path.insert(0, str(_HERE))
    import eskalation                                          # noqa: PLC0415
    import model_registry                                      # noqa: PLC0415
    import pruefer_rotation                                    # noqa: PLC0415
    import kontingent_stand                                    # noqa: PLC0415

    karte = _bau_karte(melder=melder)
    # E3: EIN Leser-Aufruf je Zug der Weiterzieh-Schleife, VOR dem zieh-Schloss;
    # die Wahl unter dem Schloss bekommt den fertigen Stand hineingereicht.
    stand = kontingent_stand.lies()

    def bau_filter(kand, melder, *, rueckkehr=False):
        # Dieselben Bau-Bedingungen fuer freie und kontingent-leere Eintraege.
        pool = [k for k in kand if k.get("cli") in SCHREIBFAEHIGE_CLIS]  # Bau-Filter, KEIN cli-Vorzug
        # Freigabe-Filter: ohne Karten-Eintrag keine Bau-Erlaubnis.
        geeignet = [k for k in pool
                    if hat_bau_freigabe(karte.get((k.get("cli"), k.get("model")), {}).get("freigabe"))]
        if ausschluss is not None and (not rueckkehr or ausschluss[0] == AUSSCHLUSS_ART_MODELL):
            art, a_cli, a_modell = ausschluss
            # #5420: beide Seiten ueber den Startnamen, sonst kaeme Neon unter einem
            # anderen Platz-Namen zurueck.
            a_start: str = model_registry.startname(a_modell)
            a_basis = karte.get((a_cli, a_start), {}).get("basismodell")
            if art == AUSSCHLUSS_ART_MODELL and a_basis is not None:
                rest = [k for k in geeignet
                        if karte.get((k.get("cli"), k.get("model")), {}).get("basismodell") != a_basis]
                umfang = "Basismodell %s" % a_basis
            else:
                rest = [k for k in geeignet
                        if (k.get("cli"), model_registry.startname(k.get("model")))
                        != (a_cli, a_start)]
                umfang = ("nur dieser Abrufname" if art == AUSSCHLUSS_ART_KONTO
                          else "Basismodell der Karte unbekannt, nur dieser Abrufname")
            melder("[build:modellwahl] Ausschluss Art=%s %s / %s (%s): %d Kandidat(en) fallen weg"
                   % (art, a_cli, a_modell, umfang, len(geeignet) - len(rest)))
            geeignet = rest
        # W-KONT-BAUSCHLEIFE-1 (Vertrag Punkt 3): das Gedaechnis DIESES Aufrufs —
        # an derselben Stelle wie --bau-ausschluss (danach), vor dem Dedupe,
        # weiter unter dem zieh-Schloss. Laut, nicht still (P0).
        if leere_konten and not rueckkehr:
            rest = [k for k in geeignet if k.get("konto") not in leere_konten]
            if len(rest) != len(geeignet):
                melder("[build:modellwahl] %d Kandidat(en) fallen weg: Konto in diesem "
                       "Aufruf leer gemeldet (%s)"
                       % (len(geeignet) - len(rest), ", ".join(sorted(leere_konten))))
            geeignet = rest
        if benutzt and not rueckkehr:
            benutzt_start: set[tuple[str, str]] = {(c, model_registry.startname(m)) for c, m in benutzt}
            rest = [k for k in geeignet
                    if (k.get("cli"), model_registry.startname(k.get("model")))
                    not in benutzt_start]
            if len(rest) != len(geeignet):
                melder("[build:modellwahl] %d Kandidat(en) fallen weg: Paar in diesem "
                       "Aufruf bereits gebaut" % (len(geeignet) - len(rest)))
            geeignet = rest
        return geeignet

    def waehle_fn(zuletzt):
        # laeuft UNTER dem zieh-Schloss (Wahl + Vermerk atomar).
        statistik = {}
        kand = eskalation.kandidaten("bauer", melder=melder,
                                     kontingent=stand, statistik=statistik)
        sperren = None
        if gebremste_konten:
            sperren = pruefer_rotation.lies_sperren()
            for kg in gebremste_konten:
                # Eine gespeicherte Leer-Sperre hat weiterhin Vorrang.
                sperren.setdefault(kg, {"grund": pruefer_rotation.GRUND_BREMSE})
            kand = pruefer_rotation.sortiere(kand, rolle="bauer", gesperrt=sperren)
        geeignet = bau_filter(kand, melder)
        # BASISMODELL-DEDUPE: pro echtem Modell nur EIN Abrufname. Stabile Wahl =
        # der ERSTE in der bestehenden Kandidaten-Ordnung (eskalation.kandidaten
        # ist deterministisch sortiert) — kein Zufall, reproduzierbar. Die Dedupe
        # laeuft VOR reihum, damit die Rotation ueber echte Modelle verteilt, nicht
        # ueber Zugaenge desselben Modells.
        gesehen = set()
        dedup = []
        for k in geeignet:
            basis = karte.get((k.get("cli"), k.get("model")), {}).get("basismodell")
            if basis in gesehen:
                continue
            gesehen.add(basis)
            dedup.append(k)
        geordnet = pruefer_rotation.reihum(dedup, zuletzt)             # zuletzt-gebautes ans Ende
        frei = [k for k in geordnet if k.get("rang_gesperrt", 0) == 0]
        if not frei:
            if sperren is None:
                sperren = pruefer_rotation.lies_sperren()
            gebremst = pruefer_rotation.nur_gebremste_konten(sperren)
            frei = [k for k in geordnet if k.get("konto") in gebremst]
            if frei:
                melder("[build:modellwahl] Konto gebremst; kein freies Konto, "
                       "letzter Ausweg: %s" % ", ".join(sorted({k["konto"] for k in frei})))
        if not frei:
            # E3: kein freies Modell, mindestens eines wegen leer -> bestehende
            # Meldung kein_modell_frei, ergaenzt um die frueheste Rueckkehr.
            leere = [{"cli": cli, "model": model,
                      "konto": _bau_konto(cli, model), "bis": bis}
                     for cli, model, _familie, bis
                     in (statistik.get("kontingent_leer") or [])]
            sperren = pruefer_rotation.lies_sperren()
            gebremst = pruefer_rotation.nur_gebremste_konten(sperren)
            # Brems-Merker sind weder Leer-Beleg noch Kontingent-Zeitquelle,
            # auch nicht fuer ein unabhaengig davon laut Stand leeres Modell.
            sperren = {kg: merker for kg, merker in sperren.items()
                       if kg not in gebremst}
            bis_liste = []
            # Aufruf-Gedaechtnis und Konto-Ausschluss verhindern die Wahl,
            # nicht die Prognose eines laut Stand leeren geeigneten Bau-Kontos.
            # Ein Merker ist dafuer nicht erforderlich; Art modell bleibt draussen.
            leere_rueckkehr = bau_filter(leere, lambda text: None, rueckkehr=True)
            for k in leere_rueckkehr:
                if k["bis"]:
                    merker = sperren.get(k["konto"], {}).get("bis")
                    bis = k["bis"]
                    if merker is not None:
                        bis = kontingent_stand.zeit_wahl(
                            [bis, kontingent_stand.merker_zeit(merker)], spaeteste=True)
                    bis_liste.append(bis)
            rueckkehr_pool = bau_filter(kand + leere, lambda text: None, rueckkehr=True)
            # Der Stand kann nur fuer ein Modell auf dem Konto gelten (Agy:
            # Gemini leer, andere Modelle ungewiss). Merker bleiben konto-weit.
            laut_stand_leer = {(k["cli"], model_registry.startname(k["model"]))
                               for k in leere_rueckkehr}
            # Ein ungesperrtes Konto, das nur benutzt/Art konto ausschliesst,
            # ist kein Kontingent-Ausfall. Dann waere "alle leer" falsch.
            alle_kontingent = all(
                (k.get("cli"), model_registry.startname(k.get("model"))) in laut_stand_leer
                or sperren.get(k.get("konto"), {}).get("bis") is not None
                or k.get("konto") in (leere_konten or set())
                for k in rueckkehr_pool)
            if bis_liste and alle_kontingent:
                # Ein in DIESEM Aufruf geleertes Konto verschwindet aus der
                # Wahl, nicht aus der Rueckkehr-Prognose. Ohne kontingent-leeres
                # Bau-Konto bleibt die bisherige reine Merker-Meldung erhalten.
                for k in rueckkehr_pool:
                    merker = sperren.get(k.get("konto"), {}).get("bis")
                    if merker is not None:
                        bis = kontingent_stand.zeit_wahl(
                            [kontingent_stand.merker_zeit(merker), k.get("bis")],
                            spaeteste=True)
                        bis_liste.append(bis)
                bis = kontingent_stand.bis_kurz(kontingent_stand.zeit_wahl(bis_liste))
                if wahl_info is not None:
                    wahl_info["kontingent_bis"] = bis
                melder("[build:modellwahl] kein_modell_frei: früheste Rückkehr "
                       "am %s" % bis)
            return None, []                                            # nichts geeignet/frei -> fail-closed
        # E3: `kontingent_hinten` (voll+alt) bleibt waehlbar, steht aber innerhalb
        # der freien stabil hinten.
        frei = sorted(frei, key=lambda k: bool(k.get("kontingent_hinten")))
        wahl = frei[0]                                                  # erstes freies nach reihum
        paar = (wahl["cli"], wahl["model"])
        return paar, [paar]                                            # als neuen 'zuletzt'-Stand vermerken

    ergebnis, _reserviert = pruefer_rotation.zieh("bauer", waehle_fn, melder=melder)
    if ergebnis is None:
        return None
    # #5420: Startname erst NACH `zieh` — der Vermerk "bauer" behaelt den Platz.
    cli, model = ergebnis
    return cli, model_registry.startname(model)


def cmd_build(args):
    """SYS-BILANZ-BAUER-01: genau eine Quittung je gekennzeichnetem Aufruf."""
    args = argparse.Namespace(**vars(args))
    args._bericht_pfade = []
    args._bericht_quittung = False
    args._bericht_ausgabe = None
    # W-TESTGATE-LASTSICHT-1 / GL-18: Set-Zuordnung VOR jedem Vorlauf/git-Start (die
    # Messung laeuft seit main()-Beginn; spaeter gesetzt, stuende CPU unter dem
    # abgeleiteten Set und wird nicht umgebucht). Vorrang: --set-id > KS_SET_ID >
    # Ticket-Ordner; ohne --set-id bleibt die Ableitung. Idempotent zu main().
    lastsicht.setze_kontext(getattr(args, "set_id", None), quelle="build.py --set-id")
    # SYS-PCLAST-01 W7 E3 (#1670): ein Einlass je Bauauftrag (Stelle build); der
    # cli_adapter als Kind erkennt den haltenden Eltern-Prozess und fragt nicht erneut.
    # Wartet ab 80 % Gesamt-CPU (GL-2d); Beobachtung nur Rueckfall SCHWELLE = None. Die Set-Kennung
    # (git) bestimmt der Einlass selbst, erst nach dem Ausschalter.
    try:
        with startkoordination.einlass("build", getattr(args, "set_id", None),
                                       set_ordner=os.getcwd()):
            result = _cmd_build_impl(args)
    except Exception:
        _schreibe_bau_bericht(args, EX_RUN_ERROR)
        raise
    _schreibe_bau_bericht(args, result)
    return result


def _schreibe_bau_bericht(args, exit_code):
    """Bestmoeglich an der Dateisystemgrenze; aendert den Bau-Exit nie."""
    if not (getattr(args, "welle_id", None) and getattr(args, "set_id", None)):
        return
    try:
        # SYS-BILANZ-BAUER-01 §3.3: eine JSONL-Datei je Welle im ignorierten
        # _runtime/bau_berichte des Worktrees. Repo aus dem Ausgabeordner
        # bestimmen, nicht aus dem Steuerbaum oder main.
        target = Path(args.out_dir).resolve()
        parent = target
        while not parent.exists():
            if parent.parent == parent:
                raise FileNotFoundError("Wurzel des Bericht-Zielpfads existiert nicht: %s" % parent)
            parent = parent.parent
        root_result = lastsicht.run(subprocess.Popen,
            ["git", "-C", str(parent), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True)
        root = Path(root_result.stdout.strip()).resolve()
        welle = args.welle_id
        if not re.fullmatch(r"[A-Za-z0-9_-]+", welle):
            raise ValueError("ungueltige welle_id fuer Bericht-Dateiname")
        # SYS-BILANZ-BAUER-01 §3.3 / Plan-Gegencheck R2: Pfade sind repo-relativ,
        # nicht relativ zum Ausgabeordner. Nur gepruefte Erfolgsquittungen
        # duerfen Pfade melden (Modell-Selbstauskunft ist keine Dateimessung).
        paths = [(target / rel).relative_to(root).as_posix()
                 for rel in args._bericht_pfade]
        receipt = bool(args._bericht_quittung)
        # Optional bei direkten Quittungs-Aufrufern; cmd_build und jeder
        # Modell-Zug initialisieren den Wert vor dem Lauf, auch bei Fehlern.
        ausgabe = getattr(args, "_bericht_ausgabe", None)
        record = {"ts": datetime.now(timezone.utc).isoformat(),
                  "welle_id": welle, "set_id": args.set_id,
                  "cli": getattr(args, "cli", None),
                  "lauf_rolle": getattr(args, "lauf_rolle", "bauer"),
                  "model": getattr(args, "model", None), "exit": exit_code,
                  "quittung": receipt, "gemeldet": paths,
                  "erfolg": receipt and bool(paths),
                  "ausgabe": str(Path(ausgabe).resolve()) if ausgabe is not None else None}
        directory = wurzeln.runtime_pfad(root, "bau_berichte")
        directory.mkdir(parents=True, exist_ok=True)
        from bau_umfang import bericht_sperre
        with bericht_sperre(directory):
            with (directory / (welle + ".jsonl")).open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as exc:
        sys.stderr.write("WARNUNG: Bau-Bericht nicht geschrieben (%s: %s)\n"
                         % (type(exc).__name__, exc))


def _cmd_build_impl(args):
    # --- MODELLWAHL (SYS-BAUMODELLWAHL-01 Welle A, opt-in) ---------------------
    # Ohne --modellwahl ist alles ab hier byte-gleich zu vorher (Default-Weg,
    # fester --cli/--model). MIT --modellwahl zieht build.py sein Bau-Modell ueber
    # die geteilte Rotation (Modellflexibilitaet). getattr, weil bestehende
    # Aufrufer (u.a. Tests) `args` ohne dieses OPTIONALE Feld bauen.
    override = getattr(args, "bau_freigabe_override", None)
    if override is not None and not str(override).strip():
        sys.stderr.write("FEHLER: --bau-freigabe-override braucht einen nicht-leeren Grund -> kein Modell-Lauf.\n")
        return EX_RUN_ERROR
    if getattr(args, "modellwahl", None) and override is not None:
        sys.stderr.write("FEHLER: --bau-freigabe-override nur mit festem --model, nicht --modellwahl.\n")
        return EX_RUN_ERROR
    ausschluss_roh = getattr(args, "bau_ausschluss", None)
    wahl_bericht = getattr(args, "wahl_bericht", None)
    ausschluss = None
    if ausschluss_roh is not None:
        try:
            ausschluss = _parse_bau_ausschluss(ausschluss_roh)
        except ValueError as exc:
            sys.stderr.write("FEHLER: %s -> kein Modell-Lauf.\n" % exc)
            return EX_RUN_ERROR
    if getattr(args, "modellwahl", None):
        return _bau_mit_weiterziehen(args, ausschluss, wahl_bericht)
    if ausschluss_roh is not None:
        sys.stderr.write("[build] HINWEIS: --bau-ausschluss wirkt nur mit "
                         "--modellwahl bauer; beim festen Weg ohne Wirkung.\n")
    if wahl_bericht is not None:
        sys.stderr.write("[build] HINWEIS: --wahl-bericht wirkt nur mit "
                         "--modellwahl bauer; beim festen Weg wird keine "
                         "Datei geschrieben.\n")
    # Fester Weg: --cli UND --model sind Pflicht. Die Pflicht ist aus dem
    # Argparse verlagert (damit --modellwahl sie optional machen kann) und
    # wird hier fail-closed + benannt geprueft, statt still in einen
    # TypeError/None-Griff zu laufen.
    if not getattr(args, "cli", None) or not getattr(args, "model", None):
        sys.stderr.write(
            "FEHLER: Ohne --modellwahl sind --cli UND --model Pflicht "
            "(fester Bau-Weg) -> nichts gebaut.\n")
        return EX_RUN_ERROR

    code, task_text, out_dir = _bau_vorlauf(args)
    if code is not None:
        return code

    # Weiterreichen der Identitaet an _cmd_build_inner (Kennung der Mitschrift
    # im Adapter; kein Absturz-Merker mehr, W-ABBAU-3 E5).
    welle_id = getattr(args, "welle_id", None)
    set_id = getattr(args, "set_id", None)
    main_root = getattr(args, "main_root", None)
    return _cmd_build_inner(args, task_text, out_dir, welle_id, set_id, main_root)


def _bau_vorlauf(args):
    """(None, task_text, out_dir) bei Erfolg, sonst (exit_code, None, None).

    Die Riegel/Pruefungen zwischen Wahl und Lauf — Faehigkeit, out-dir,
    Modellname, Bau-Freigabe, Hauptordner, Task-Datei. EINE Stelle: der feste
    Weg und JEDER Zug der Weiterzieh-Schleife durchlaeuft sie (W-KONT-
    BAUSCHLEIFE-1, Vertrag Punkt 4: sie gelten fuer JEDES gezogene Paar).
    Reihenfolge und Meldungen byte-gleich zur bisherigen Folge in
    _cmd_build_impl."""
    # --- FAEHIGKEITS-RIEGEL (SYS-BUILD-ENVELOPE-01): nur schreibfaehige Zweige ---
    # Ein Bau-Auftrag an einen nicht-schreibfaehigen Zweig bricht VOR dem
    # (bezahlten) Modell-Lauf ab. Betroffen ist jeder Zweig AUSSERHALB
    # SCHREIBFAEHIGE_CLIS (opencode, claude, agy — agy seit W-KONT-4-INTEG,
    # sein Bau-Konfigurationssatz wird im Adapter vor dem Senden geprueft).
    # Bewusst Exit 6 (EX_UNFAEHIG),
    # nicht 1 (voruebergehender Lauf-Fehler) und nicht 2 (argparse-Usage): der
    # Auswerter prueft nur == 0 bzw. != 0; 6 traegt die Faehigkeits-Aussage.
    if args.cli not in SCHREIBFAEHIGE_CLIS:
        sys.stderr.write(
            "FEHLER: CLI-Zweig %r ist fuer den Bau nicht schreibfaehig (nicht in "
            "SCHREIBFAEHIGE_CLIS) — headless wird hier keine Datei angelegt. "
            "Nichts gebaut.\n"
            % args.cli)
        return EX_UNFAEHIG, None, None

    # #5420: Startname VOR Namens- und Freigabe-Pruefung, damit Lauf, Bericht und
    # Quittung dasselbe Modell nennen.
    if str(_HERE) not in sys.path:
        sys.path.insert(0, str(_HERE))
    import model_registry                                      # noqa: PLC0415
    start: str = model_registry.startname(args.model)
    if start != args.model:
        sys.stderr.write("[build] HINWEIS: %s startet als %s — %s\n"
                         % (args.model, start, model_registry.startgrund(args.model)))
        args.model = start

    # --- LEERES/FEHLENDES --out-dir ZUERST ABLEHNEN ---
    # Vor der Hauptordner-Pruefung und vor dem (teuren) Modell-Aufruf: ein leeres
    # oder nur aus Leerraum bestehendes --out-dir ist KEIN gueltiges Ziel. Path("")
    # bedeutet spaeter stillschweigend das aktuelle Arbeitsverzeichnis — und der
    # Hauptordner-Kern haelt "" fuer unbedenklich. Ebenso endet ein direkter
    # cmd_build-Aufruf mit out_dir=None sonst in einem rohen TypeError statt im
    # Exit-Vertrag. Beides hier fail-closed: nichts gebaut, nichts geschrieben.
    out_dir_raw = getattr(args, "out_dir", None)
    if out_dir_raw is None or not str(out_dir_raw).strip():
        sys.stderr.write("FEHLER: --out-dir ist leer -> nichts gebaut, "
                         "nichts geschrieben.\n")
        return EX_PATH, None, None

    # --- W3/S3.2: MODELLNAME GEGEN DIE ECHTE ZUGANGSLISTE, vor dem Lauf ------
    #
    # DAS IST DER BELEGFALL B13 (2026-08-04): `build.py --model kimi-k3` wurde
    # ANGENOMMEN, der Lauf startete und starb erst beim Anbieter als
    # "0,0 kB + Rueckgabewert 1" — nicht unterscheidbar von einem echten
    # Anbieter-Ausfall. Der richtige Name stand die ganze Zeit in der
    # Zugangsliste: `kimi-for-coding/k3`.
    #
    # Hier ist der Name IMMER vom Aufrufer gesetzt (--model ist Pflicht), also
    # gilt die harte Ablehnung ohne Ausnahme. Ist die Zugangsliste selbst nicht
    # lesbar, laesst die Pruefung durch (S3.4, lauter Rueckfall) — ein kaputter
    # Registry-Aufruf darf den Bau nicht stilllegen.
    # NICHT geprueft wird, wenn das WERKZEUG SELBST ersetzt ist (`KS_FAKE_CLI`,
    # gelesen in cli_adapter.py:820): Die Zugangsliste gehoert zum echten
    # OpenCode/Claude-Aufruf — laeuft der Bau gegen eine Attrappe, ist sie fuer
    # deren Modellnamen schlicht nicht zustaendig. Ohne diese Zeile haette die
    # Pruefung die End-zu-End-Attrappen-Tests abgewiesen, bevor sie ihren
    # eigentlichen Nachweis fuehren konnten (beim Bau aufgefallen,
    # tests/test_build.py::test_r_...).
    if not os.environ.get("KS_FAKE_CLI"):
        try:
            _hier = os.path.dirname(os.path.abspath(__file__))
            if _hier not in sys.path:
                sys.path.insert(0, _hier)
            import model_registry                             # noqa: PLC0415
            _ok, _meldung = model_registry.pruefe_modellname(args.cli, args.model)
            if not _ok:
                sys.stderr.write("FEHLER: %s\n" % _meldung)
                return EX_RUN_ERROR, None, None
        except Exception as _exc:                             # noqa: BLE001
            sys.stderr.write(
                "WARNUNG: Eingangspruefung des Modellnamens uebersprungen (%s)\n" % _exc)

    # Gleicher (cli, model)-Schluessel wie beim Pruefer. Eine kaputte/fehlende
    # Karte ist KEINE Erlaubnis. Nur ein expliziter fester Override darf oeffnen.
    override = getattr(args, "bau_freigabe_override", None)
    args.bau_freigabe = None
    if not os.environ.get("KS_FAKE_CLI") or getattr(args, "modellwahl", None):
        try:
            eintrag = _bau_karte().get((args.cli, args.model), {})
            freigabe = eintrag.get("freigabe", frozenset())
            args.bau_freigabe = ",".join(sorted(freigabe)) if freigabe else "—"
            erlaubt = hat_bau_freigabe(eintrag.get("freigabe"))
        except Exception as exc:  # noqa: BLE001 — defekte Karte nie als erlaubt deuten
            sys.stderr.write("FEHLER: Bau-Freigabe nicht lesbar (%s: %s) -> kein Modell-Lauf.\n"
                             % (type(exc).__name__, exc))
            return EX_RUN_ERROR, None, None
        if not erlaubt:
            if override is None:
                sys.stderr.write("FEHLER: Modell %s/%s traegt keine Bau-Freigabe (Karte: %r). "
                                 "Nur fest mit --bau-freigabe-override '<GRUND>' moeglich -> kein Modell-Lauf.\n"
                                 % (args.cli, args.model, args.bau_freigabe))
                return EX_RUN_ERROR, None, None
            sys.stderr.write("[build:modellwahl] BAU-FREIGABE-OVERRIDE: Modell %s/%s "
                             "traegt keine Bau-Freigabe (Karte: %r) — Bau laeuft NUR "
                             "wegen Override: %r\n" % (args.cli, args.model,
                                                           args.bau_freigabe, override))

    # --- HAUPTORDNER-SPERRE: vor jedem Schreiben UND vor dem (teuren)
    # Modell-Aufruf. --out-dir im Hauptordner => gar nicht erst starten. ---
    mf_err = mainfolder_error(args.out_dir, "--out-dir %r" % str(args.out_dir))
    if mf_err:
        sys.stderr.write(mf_err)
        return EX_PATH, None, None

    task_path = Path(args.task_file)
    if not task_path.is_file():
        sys.stderr.write("FEHLER: Task-Datei nicht gefunden: %s\n" % task_path)
        return EX_RUN_ERROR, None, None
    try:
        task_text = task_path.read_text(encoding="utf-8")
    except OSError as exc:
        sys.stderr.write("FEHLER: Task nicht lesbar: %s\n" % exc)
        return EX_RUN_ERROR, None, None
    return None, task_text, Path(args.out_dir)


def _ende_bei_stoerung(res, args, set_id, grund, vorgaenger, kontext,
                       vorher=None, out_dir=None):
    """#5871: Ende eines Zugs an einer Anbieter-Stoerung -> EX_KONTINGENT (kein
    neuer Code), ohne Konto-Sperre; `kontext["stoerung"]` steuert die Schleife."""
    sys.stderr.write(
        "ANBIETER-STOERUNG (Exit %d): %s -> build.py hat nichts geschrieben; "
        "kein Bau-Fehler, das Konto bleibt frei.\n" % (EX_KONTINGENT, grund))
    _melde_sicherung(res.get("raw_output"), "Anbieter-Stoerung", args)
    _zaehle_stillen_ausfall(res, args, set_id, _mit_vermerk(grund, vorgaenger),
                            vorher, out_dir)
    if kontext is not None:
        kontext["stoerung"] = True
    return EX_KONTINGENT


def _bau_mit_weiterziehen(args, ausschluss, wahl_bericht):
    """W-KONT-BAUSCHLEIFE-1 B1: Weiterzieh-Schleife im --modellwahl-Zweig.

    Vertrag (Bauplan SYS-KONTINGENT-ROBUST-01, "Vertrag der Schleife"):
    1. Geltung nur hier; der feste Weg laeuft unveraendert durch
       _cmd_build_impl (ein Lauf, Exit 7 bei leerem Konto oder Bremse).
    2. Ausloesser ist das belegte Kontingent-Ende oder die Gleichzeitigkeits-
       Bremse (_ist_kontingent_ende, beide Exit-7-Wege) — IMMER, auch wenn der Vorgaenger schon etwas
       geschrieben hat (Korrektur F4, Hans-Entscheid 2026-10-07); kein Halt
       wegen Arbeitsstand, keine Zahl-Grenze.
    3. Eigenes Gedaechnis je Aufruf: `leere_konten` (Schluessel
       `gegencheck.konto`) und `benutzt` (Paare, Sicherung fuer fehlenden
       Konto-Schluessel) — gefuellt vom weiten Signal, UNABHAENGIG davon, ob
       die Konto-Sperre geschrieben werden konnte; keine Zahl-Grenze, das Ende
       kommt aus dem endlichen Pool. Eine Bremse fuellt nur `benutzt` und
       `gebremste_konten`, nicht `leere_konten`; andere Modelle desselben
       Kontos bleiben als letzter Ausweg waehlbar.
    4. Je Zug: Konto-Sperre und Ausfall-Zeile wie heute (in _cmd_build_inner),
       EINE Wechsel-Zeile hier, Wahl-Bericht mit dem jeweils NEU gezogenen Paar
       atomar ueberschrieben, alle Riegel/Pruefungen fuer JEDES Paar
       (_bau_vorlauf), stdout-JSON und Bau-Quittung tragen das zuletzt
       gezogene Paar (eine Quittung je Aufruf, wie heute).
    5. Ende "kein Konto mehr frei": Exit 1, Wahl-Bericht kein_modell_frei,
       die bestehende Meldung plus (nach mindestens einem leeren Lauf) die
       leer gefundenen Konten und die Zahl der Laeufe.
    6. Laut statt still (Korrektur F4): `vorgaenger` = das per
       `--bau-ausschluss konto=CLI:MODELL` uebergebene Paar (der Aufrufer sagt
       damit: dieser Zugang lief eben leer oder ist laut Merker nur gebremst;
       Art `modell` zaehlt NICHT) und
       danach die in DIESEM Aufruf leer gelaufenen Paare, in Lauf-Reihenfolge.
       Jeder Zug mit mindestens einem Vorgaenger bekommt den Hinweis-Block
       (_hinweis_vorgaenger) in den Auftrag und den Vermerk in seine
       Ausfall-Akten-Zeilen; bei JEDEM Ausgang dieser Funktion steht, wenn es
       Vorgaenger gibt, die Zeile "nach leerem Konto weitergezogen, n
       Vorgaenger" auf stderr; bei einer Bremse nennen Hinweis, Abschluss und
       Akten-Vermerk stattdessen die Gleichzeitigkeits-Bremse.
    """
    leere_konten = set()
    benutzt = set()
    vorgaenger = _Vorgaenger()
    if ausschluss is not None and ausschluss[0] == AUSSCHLUSS_ART_KONTO:
        import pruefer_rotation
        import gegencheck
        vorgaenger.append((ausschluss[1], ausschluss[2]))
        konto = gegencheck.konto(ausschluss[2], cli=ausschluss[1])
        if konto in pruefer_rotation.nur_gebremste_konten(pruefer_rotation.lies_sperren()):
            vorgaenger.gebremst = True
        else:
            vorgaenger.leer = True
    try:
        return _weiterzieh_zuege(args, ausschluss, wahl_bericht, leere_konten,
                                 benutzt, vorgaenger, bericht_args=args)
    finally:
        if vorgaenger:
            sys.stderr.write("[build:modellwahl] %s.\n"
                             % _vermerk_weitergezogen(vorgaenger))


def _weiterzieh_zuege(args, ausschluss, wahl_bericht, leere_konten, benutzt,
                      vorgaenger, bericht_args=None):
    """Die Zuege der Weiterzieh-Schleife (Vertrag: `_bau_mit_weiterziehen`).

    `leere_konten`, `benutzt`, `vorgaenger` sind die Listen DIESES Aufrufs und
    werden hier fortgeschrieben (der Aufrufer liest `vorgaenger` fuer die
    Abschluss-Zeile)."""
    # Modell und Mitschrift gelten nur fuer diesen Aufruf, nicht den Aufrufer.
    args = argparse.Namespace(**vars(args))
    laeufe = 0
    leer_gemeldet = False
    gestoert = []
    gebremste_konten = set()
    stoerung_zuletzt = False
    while True:
        wahl_info = {}
        try:
            gewaehlt = _waehle_bau_modell(
                ausschluss=ausschluss,
                leere_konten=leere_konten or None,
                benutzt=benutzt or None, wahl_info=wahl_info,
                gebremste_konten=gebremste_konten or None)
        except Exception as exc:  # noqa: BLE001 — fail-closed statt roher Traceback
            # Daten-Drift Handliste<->Registry (modellkarte.ModellkarteError) oder
            # ein anderer Ausfall beim Aufloesen des Bau-Modells schlug bisher als
            # UNBENANNTER Traceback aus cmd_build durch. Jetzt benannt + fail-closed:
            # kein Modell-Lauf, klare Meldung, Exit-Vertrag gewahrt (EX_RUN_ERROR).
            sys.stderr.write(
                "FEHLER: --modellwahl %s — Bau-Modell nicht aufloesbar "
                "(%s: %s); Modellkarte/Registry driftet (z.B. Handliste<->Tabelle) "
                "-> nichts gebaut, kein Modell-Lauf (fail-closed).\n"
                % (args.modellwahl, type(exc).__name__, exc))
            return EX_RUN_ERROR
        if gewaehlt is None:
            # fail-closed: KEIN Griff auf ein gesperrtes/festes Modell.
            if wahl_bericht is not None:
                fehler = _wahl_bericht_oder_fehler(
                    wahl_bericht, {WAHL_BERICHT_FELD_WAHL: WAHL_KEIN_MODELL_FREI,
                                   **wahl_info})
                if fehler:
                    sys.stderr.write(fehler)
            sys.stderr.write(
                "FEHLER: --modellwahl %s — kein bau-faehiges Modell frei (Pool "
                "leer, alle Paare bereits benutzt, nichts mit Bau-Freigabe oder "
                "alle geeigneten Konten kontingent-gesperrt) -> nichts gebaut, kein Modell-Lauf "
                "(fail-closed).\n" % args.modellwahl)
            if leer_gemeldet:
                sys.stderr.write(
                    "  In diesem Aufruf leer gemeldete Konten: %s — nach %d "
                    "Modell-Lauf/Laeufen.\n"
                    % (", ".join(sorted(leere_konten)), laeufe))
            if gestoert:
                sys.stderr.write(
                    "  Anbieter-Stoerung in diesem Aufruf bei: %s - nach %d "
                    "Modell-Lauf/Laeufen.\n" % (", ".join(gestoert), laeufe))
            return EX_RUN_ERROR
        args.cli, args.model = gewaehlt
        # Nur die lokale Abschluss-Quittung braucht das zuletzt gezogene Paar.
        # Folgezug-Merkmale bleiben ausschliesslich in dieser Argument-Kopie.
        if bericht_args is not None:
            bericht_args.cli, bericht_args.model = gewaehlt
        sys.stderr.write("[build:modellwahl] Rotation gezogen: %s / %s\n"
                         % (args.cli, args.model))
        if wahl_bericht is not None:
            fehler = _wahl_bericht_oder_fehler(
                wahl_bericht, {WAHL_BERICHT_FELD_WAHL: WAHL_GEZOGEN,
                               WAHL_BERICHT_FELD_CLI: args.cli,
                               WAHL_BERICHT_FELD_MODEL: args.model})
            if fehler:
                sys.stderr.write(fehler)
                return EX_RUN_ERROR
        # Alle Riegel/Pruefungen gelten fuer JEDES gezogene Paar.
        code, task_text, out_dir = _bau_vorlauf(args)
        if code is not None:
            return code
        welle_id = getattr(args, "welle_id", None)
        set_id = getattr(args, "set_id", None)
        main_root = getattr(args, "main_root", None)
        if laeufe > 0:
            args.bau_weiterzug = laeufe
            args.bau_wechsel = "modell" if stoerung_zuletzt else "konto"
        laeufe += 1
        kontext = {}
        try:
            ergebnis = _cmd_build_inner(
                args, task_text, out_dir, welle_id, set_id, main_root,
                vorgaenger=copy.copy(vorgaenger), kontext=kontext)
        finally:
            if bericht_args is not None:
                for name in ("_bericht_pfade", "_bericht_quittung", "_bericht_ausgabe"):
                    if hasattr(args, name):
                        setattr(bericht_args, name, getattr(args, name))
        if ergebnis != EX_KONTINGENT:
            return ergebnis
        # Belegtes Kontingent-Ende/Bremse -> IMMER weiterziehen (F4): Paar in
        # benutzt und als Vorgaenger vermerkt. Nur echte Leer-Meldungen sperren
        # das Konto hart; Bremsen bleiben weich, auch ohne schreibbaren Merker.
        paar = (args.cli, args.model)
        benutzt.add(paar)
        vorgaenger.append(paar)
        stoerung_zuletzt = bool(kontext.get("stoerung"))
        if stoerung_zuletzt:
            # #5871: naechstes Modell; das Konto bleibt frei, keine Sperre.
            vorgaenger.stoerung = True
            gestoert.append("%s/%s" % paar)
            sys.stderr.write(
                "[build:modellwahl] WECHSEL: %s/%s faellt aus (Anbieter-Stoerung) "
                "-> im selben Aufruf neu ziehen.\n" % paar)
            continue
        kg = kontext["konto"]
        if kontext.get("gebremst"):
            vorgaenger.gebremst = True
            if kg:
                gebremste_konten.add(kg)
            sys.stderr.write(
                "[build:modellwahl] WECHSEL: %s/%s faellt aus (Konto %s gleichzeitig "
                "gebremst) -> im selben Aufruf neu ziehen.\n"
                % (paar[0], paar[1], kg or "?"))
            continue
        if kg:
            leere_konten.add(kg)
        vorgaenger.leer = True
        leer_gemeldet = True
        sys.stderr.write(
            "[build:modellwahl] WECHSEL: %s/%s faellt aus (Konto %s leer: %s) "
            "-> im selben Aufruf neu ziehen.\n"
            % (paar[0], paar[1], kg or "?",
               kontext.get("kontingent_grund") or "Adapter meldet leeres Konto"))


def _brief_zuweisung(task_text, out_dir):
    """Optional explicit assignment, CLI-neutral (Ed).

    Machine format: <<<KS_ASSIGNED_FILES_BEGIN>>>["rel/path"]<<<KS_ASSIGNED_FILES_END>>>.
    Also accepts the prewritten PI-A8 sentence: Dir ist genau eine Datei zugewiesen: x.
    Without an explicit assignment legacy build briefs retain their contract.
    Malformed/unsafe assignments fail BEFORE dispatch, never become unrestricted.
    """
    begin, end = "<<<KS_ASSIGNED_FILES_BEGIN>>>", "<<<KS_ASSIGNED_FILES_END>>>"
    if begin in task_text or end in task_text:
        if task_text.count(begin) != 1 or task_text.count(end) != 1:
            raise ValueError("Zuweisung: genau ein vollstaendiger KS_ASSIGNED_FILES-Block erforderlich")
        roh = task_text.split(begin, 1)[1].split(end, 1)[0]
        pfade = json.loads(roh)
        if not isinstance(pfade, list) or not pfade or not all(isinstance(p, str) for p in pfade):
            raise ValueError("Zuweisung: JSON-Liste mit relativen Dateipfaden erforderlich")
    else:
        muster = r"Dir ist genau eine Datei zugewiesen:\s*([^\r\n]+)\.\s*(?:\n|$)"
        treffer = re.findall(muster, task_text)
        if not treffer:
            if "Dir ist genau eine Datei zugewiesen:" in task_text:
                raise ValueError("Zuweisung unlesbar; KS_ASSIGNED_FILES-Block verwenden")
            return None
        pfade = treffer
    normal = set()
    for pfad in pfade:
        target, fehler = safe_target(pfad, out_dir)
        if fehler:
            raise ValueError("Zuweisung: %s" % fehler)
        normal.add(Path(target).relative_to(Path(out_dir).resolve()).as_posix())
    return normal


def _nachvergleich_nebenprodukt(pfad, signatur, adapter_dateien):
    """Single exception list for assignment comparison (R2).

    Asked ONLY for files that are NEW after the run (the caller checks that;
    R3: the snapshot itself filters nothing, so a change to or deletion of a
    pre-existing *.pyc is a reported deviation like any other file). A new
    regular *.pyc directly in __pycache__ is a Python import byproduct only if
    its source <stem>.py exists next to that __pycache__ as a regular file;
    a .pyc without a source remains checked. Adapter files are exempt ONLY at
    the exact absolute path and creation metadata recorded before model
    dispatch (_agy_argv's AGY_PROMPT_DIR/auftrag_<uuid>.txt), not by
    directory/glob. Symlinks and subsequently modified adapter prompts are
    never exempt.
    """
    if not stat.S_ISREG(signatur[3]):
        return False
    if pfad.suffix == ".pyc" and pfad.parent.name == "__pycache__":
        quelle = pfad.parent.parent / (pfad.name.split(".", 1)[0] + ".py")
        try:
            return stat.S_ISREG(quelle.lstat().st_mode)
        except FileNotFoundError:
            return False
    return adapter_dateien.get(str(pfad.absolute())) == list(signatur)


def _dateistand(out_dir):
    """Metadata-only before/after measurement: no secrets or file contents read.

    Ed is a post-run observation, NOT a sandbox. mtime+ctime ns, size, mode,
    inode detect new/deleted/changed files incl. pre-dirty/untracked files.
    .git internals excluded (version-control bookkeeping, not assigned source).
    Exactly _runtime/verteiler/ is transport bookkeeping, not builder output.
    No depth/count/time cap. A stat/walk error fails closed, not a partial snapshot.
    Boundary: adversarial restoration of all filesystem timestamps is not detected.
    """
    import verteiler
    transport = verteiler.aktiv()
    root = Path(out_dir)
    stand = {}
    def fehler(exc):
        raise exc
    for hier, ordner, dateien in os.walk(root, followlinks=False, onerror=fehler):
        ordner[:] = [d for d in ordner if d != ".git"
                     and not (transport and
                              (Path(hier) / d).relative_to(root).as_posix() == "_runtime/verteiler")]
        for name in dateien + [d for d in ordner if (Path(hier) / d).is_symlink()]:
            pfad = Path(hier) / name
            if name == ".git":
                continue
            stat = pfad.lstat()
            signatur = (
                stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_mode, stat.st_ino)
            # R3: record EVERY file (incl. *.pyc); exemptions apply only to
            # files that are new after the run (_nachvergleich_nebenprodukt).
            stand[pfad.relative_to(root).as_posix()] = signatur
    return stand


def _kern_waechter_modul():
    """Das Wächter-Modul `ks_ort_git` (SYS-FIXDIENST-01): mit Paketpfad, sonst flach (scripts/ auf sys.path)."""
    try:
        from scripts import ks_ort_git
    except ImportError:
        import ks_ort_git
    return ks_ort_git


def _kern_befund_zeilen(stderr):
    """Zeilen mit der Marke `KERN-SCHALTER-BEFUND:` am Zeilenanfang (Meldungsvertrag M1)."""
    try:
        marke = _kern_waechter_modul().KERN_SCHALTER_MARKE
    except Exception as exc:  # noqa: BLE001 — Systemgrenze: Wächter-Modul nicht ladbar, laut
        sys.stderr.write("WARNUNG (Kern-Wächter): Marke nicht ladbar — %s: %s\n"
                         % (type(exc).__name__, exc))
        return []
    # Befund-Marke UND Warnzeilen des Wächters im Adapter-Ziel (Auflösungs-/Lesefehler): letztere
    # ändern den Exit nicht, werden aber sichtbar gemeldet (Router-Festlegung Runde 2).
    return [z.strip() for z in (stderr or "").splitlines()
            if z.startswith(marke) or z.startswith("WARNUNG (Kern-Wächter)")]


def _kern_waechter_anlegen(ziel):
    """Wächter fuer `ziel` anlegen; ein Ausfall des Wächters verdraengt nie den Lauf (laut, nicht still)."""
    try:
        return _kern_waechter_modul().kern_waechter(ziel)
    except Exception as exc:  # noqa: BLE001 — Systemgrenze: der Wächter ist Beigabe, kein Tor
        sys.stderr.write("WARNUNG (Kern-Wächter): nicht angelegt — %s: %s\n"
                         % (type(exc).__name__, exc))
        return None


def _kern_waechter_nachher(waechter):
    """Nachher-Vergleich im eigenen try/except: eine Ausnahme des Laufs wird nie verdraengt."""
    if waechter is None:
        return
    try:
        waechter.nachher_vergleich()
    except Exception as exc:  # noqa: BLE001 — Melden, nie das Raise des Laufs verdraengen
        try:
            sys.stderr.write("WARNUNG (Kern-Wächter): Nachher-Vergleich ausgefallen — %s: %s\n"
                             % (type(exc).__name__, exc))
        except Exception:  # noqa: BLE001
            pass


def _cmd_build_inner(args, task_text, out_dir, welle_id, set_id, main_root,
                     vorgaenger=None, kontext=None):
    """Kern-Schalter-Wächter um einen Modell-Lauf (SYS-FIXDIENST-01 E2 (a), Ticket #4768).

    Liest `core.worktree`/`core.bare` der gemeinsamen Git-Config des Ziels `out_dir` vor dem Lauf und
    vergleicht danach (Plan: Abschnitt E2). Ein Befund (Meldung M1 auf stderr, Marke
    `KERN-SCHALTER-BEFUND:`) kehrt NICHT vorzeitig zurueck: der innere Lauf wertet unveraendert aus; nur
    ein sonst gruener Exit 0 oder `EX_KONTINGENT` wird `EX_RUN_ERROR` (kein Weiterziehen); jeder andere
    Nicht-0-Exit (`EX_PATH`, `EX_SECRET`, ...) bleibt stehen. Kein Selbst-Heilen."""
    args._bericht_ausgabe = None
    waechter = _kern_waechter_anlegen(out_dir)
    rc = _cmd_build_inner_lauf(args, task_text, out_dir, welle_id, set_id, main_root,
                               vorgaenger, kontext, waechter)
    if waechter is not None and (waechter.befund_zeilen or waechter.warn_zeilen):
        for zeile in list(waechter.befund_zeilen) + list(waechter.warn_zeilen):
            sys.stderr.write(zeile + "\n")          # Wiederholung in der Abschlussmeldung
        if waechter.befund_zeilen and rc in (EX_OK, EX_KONTINGENT):
            rc = EX_RUN_ERROR
    return rc


def _cmd_build_inner_lauf(args, task_text, out_dir, welle_id, set_id, main_root,
                          vorgaenger=None, kontext=None, waechter=None):
    """Ein Modell-Lauf (W-KONT-BAUSCHLEIFE-1: optionaler Schleifen-Anschluss;
    der feste Weg gibt beides nicht mit und bleibt unveraendert).

    `vorgaenger`: die Paare, die fuer diesen Auftrag schon am leeren Konto
    endeten (nur die Weiterzieh-Schleife gibt sie mit). Nicht leer -> der
    Hinweis-Block (_hinweis_vorgaenger) steht zwischen Auftrag und
    Format-Anweisung, und jede Ausfall-Akten-Zeile dieses Laufs traegt den
    Vermerk (_mit_vermerk). `kontext`: optionales Dict, das auf den
    Exit-7-Wegen gefuellt wird — "kontingent_grund" (Weiterziehen-Signal an
    die Schleife) und "konto" (des gelaufenen Paars)."""
    try:
        zugewiesen = _brief_zuweisung(task_text, out_dir)
        dateistand_vorher = _dateistand(out_dir) if zugewiesen is not None else None
    except (ValueError, OSError) as exc:
        sys.stderr.write("FEHLER: Zuweisungs-Nachvergleich nicht vorbereitet: %s — kein Lauf.\n" % exc)
        return EX_PATH
    # --- Bau-Prompt zusammensetzen -> temp-Datei (cli_adapter --prompt-file) ---
    # SYS-BUILD-ENVELOPE-01: die Format-Anweisung nennt erstmals den echten
    # --out-dir, damit das Modell selbst dorthin schreibt.
    if vorgaenger:
        prompt_text = (task_text + _hinweis_vorgaenger(vorgaenger, out_dir)
                       + format_instruction(out_dir))
    else:
        prompt_text = task_text + format_instruction(out_dir)
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(suffix="_build_prompt.txt")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(prompt_text)

        # W-GRAPH-1b-Nachbesserung: welle_id/set_id/main_root NUR als Keywords
        # durchreichen, wenn sie tatsaechlich gesetzt sind (nicht None) — sonst
        # brechen bestehende run_adapter-Fakes/Fixtures (Vertrag: Tests bleiben
        # unveraendert), die diese optionalen Keywords nicht kennen.
        marker_kwargs = {}
        if welle_id and set_id:
            marker_kwargs["welle_id"] = welle_id
            marker_kwargs["set_id"] = set_id
            if main_root:
                marker_kwargs["main_root"] = main_root
        # getattr statt args.rolle: Aufrufer (u. a. die Tests) bauen `args` als
        # minimales Namensobjekt ohne dieses OPTIONALE Feld — ein harter Zugriff
        # waere ein Bruch fuer jeden bestehenden Aufrufer.
        # `is not None` (Gegencheck-Fund 2): ein ANGEGEBENER leerer Name muss den
        # Adapter erreichen und dort mit Exit 2 abprallen, statt hier still zu
        # verschwinden und den Bau in der Standard-Rolle laufen zu lassen.
        if getattr(args, "rolle", None) is not None:
            marker_kwargs["rolle"] = args.rolle
        # W1c-E1: nur mitgeben, wenn gesetzt (gleiche Haltung wie oben, alte
        # run_adapter-Attrappen kennen das Keyword nicht); sonst gilt der
        # run_adapter-Default `bauer`.
        if getattr(args, "lauf_rolle", None) is not None:
            marker_kwargs["lauf_rolle"] = args.lauf_rolle
        for name in ("bau_versuch", "bau_stufe", "bau_wechsel", "bau_weiterzug"):
            wert = getattr(args, name, None)
            if wert is not None:
                marker_kwargs[name] = wert
        # S1-2: dieselbe Haltung wie oben — nur mitgeben, was gesetzt ist,
        # damit bestehende `run_adapter`-Attrappen ohne diese Keywords weiter
        # funktionieren (WFB-NAHT-01: neue Parameter immer freiwillig).
        for feld in ("workspace_root", "control_root"):
            wert = getattr(args, feld, None)
            if wert is None:
                continue
            if not str(wert).strip():
                # Audit-Runde 2 (angenommen): still verschlucken hiesse, den
                # Bau im Steuerbaum laufen zu lassen, obwohl der Aufrufer
                # ausdruecklich etwas anderes wollte. Der Adapter lehnt
                # denselben Wert laut ab — hier gilt dieselbe Regel.
                sys.stderr.write(
                    "FEHLER: --%s ist angegeben, aber leer — aus 'nichts' "
                    "wird keine Wurzel. Schalter weglassen oder einen Pfad "
                    "angeben.\n" % feld.replace("_", "-"))
                return EX_PATH
            marker_kwargs[feld] = wert
        import verteiler
        if verteiler.aktiv():
            marker_kwargs["out_dir"] = out_dir
        stand_vorher = _git_stand(out_dir)
        res = run_adapter(args.cli, args.model, tmp, args.timeout, args.effort,
                          **marker_kwargs)
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
        # SYS-FIXDIENST-01 E2 (a): Nachher-Vergleich des Ziels `out_dir` — auch bei Ausnahme des Laufs.
        _kern_waechter_nachher(waechter)

    # SYS-FIXDIENST-01 E2 (a): Befund aus dem ADAPTER-Ziel (Kanal `res["kern_schalter_befund"]`,
    # gefuellt aus dem vollen Adapter-stderr) SOFORT melden und im Wächter merken — vor dem
    # Nachvergleich, damit er auch nach einem fruehen EX_PATH-Ruecksprung bekannt ist.
    if waechter is not None and isinstance(res, dict):
        waechter.eintragen(res.get("kern_schalter_befund"))

    # Ed: ALWAYS compare after dispatch, including error/empty-output paths;
    # claimed receipts cannot hide additional writes. Same seam for EVERY CLI.
    if zugewiesen is not None:
        try:
            nachher = _dateistand(out_dir)
            geaendert = {p for p in dateistand_vorher.keys() | nachher.keys()
                         if dateistand_vorher.get(p) != nachher.get(p)}
            adapter_dateien = res.get("adapter_dateien", {})
            if not isinstance(adapter_dateien, dict):
                raise ValueError("Adapter-Dateinachweis ist kein Objekt")
            # Only newly created files can be exempt (unchanged adapter files,
            # sourced *.pyc); changed/deleted pre-existing files never are.
            geaendert = {p for p in geaendert if p in dateistand_vorher
                         or p not in nachher or not _nachvergleich_nebenprodukt(
                             Path(out_dir) / p, nachher[p], adapter_dateien)}
            abweichung = sorted(geaendert - zugewiesen)
        except (OSError, ValueError) as exc:
            sys.stderr.write("FEHLER: Zuweisungs-Nachvergleich ausgefallen: %s (Modell kann geschrieben haben).\n" % exc)
            return EX_PATH
        if abweichung:
            sys.stderr.write("FEHLER: Zuweisungs-Nachvergleich: nicht zugewiesene Datei(en): %s. "
                             "Befund NACH dem Schreiben, kein Rollback.\n" % ", ".join(abweichung))
            return EX_PATH

    # --- Adapter-Exit auswerten ---
    # Bau-Auflage A2: der vom Adapter benannte Grund (meta.abbruch_grund /
    # run_status / zustand / abbruch_beleg) wird NICHT nur transportiert,
    # sondern in der Meldung GENANNT — ein Mensch soll im Log
    # "kontingent_erschoepft" lesen, nicht "Lauf-Fehler". Formuliert wird das
    # EINMAL in adapter_puls.grund_text (derselbe Wortlaut in jedem Aufrufer).
    # Verhalten nach aussen unveraendert: Abbruch bleibt Fehlschlag, der
    # Exit-Vertrag WFB-DISPATCH-01 bleibt gueltig. build.py selbst schreibt
    # nichts; der Datei-Zustand im --out-dir ist hier nicht geprueft (ein
    # direkt schreibendes Modell kann bereits Dateien hinterlegt haben).
    adapter_exit = res["adapter_exit"]
    grund = adapter_puls.grund_text(res)
    if adapter_exit == 3:  # cli_adapter EX_SECRET
        sys.stderr.write("GEHEIMNIS-RIEGEL (cli_adapter): moegliches Secret -> build.py "
                         "schreibt nichts (Riegel vor dem Senden ODER auf der Modell-Ausgabe; "
                         "im zweiten Fall kann das Modell bereits geschrieben haben).\n%s\n"
                         % (res.get("error") or ""))
        return EX_SECRET
    from verteiler import ist_transportstoerung
    if adapter_exit != 0 and ist_transportstoerung(res.get("abbruch_grund")):
        # Verteiler-/Listen-Stoerung: kein Modell-, Kontingent- oder Bauer-
        # Ausfall. Die Zeile traegt den Grund zum Graphen (kein Neubau).
        sys.stderr.write("FEHLER: Verteiler-Stoerung (%s) -> build.py hat nichts "
                         "geschrieben; kein Ausfall des Bauers.\n%s\n"
                         % (res.get("abbruch_grund"), res.get("abbruch_beleg") or ""))
        print(json.dumps({
            "adapter_exit": adapter_exit,
            "abbruch_grund": res.get("abbruch_grund"),
            "abbruch_beleg": res.get("abbruch_beleg"),
            "cli": args.cli, "model": args.model,
        }, ensure_ascii=False))
        return EX_RUN_ERROR
    if adapter_exit in (1, 4):
        # W-KONT-4-INTEG B1: ein belegtes Kontingent-Ende ist eine Infra-Lage
        # und bekommt den eigenen Code 7 — VOR dem Lauf-Fehler-Ausgang.
        # W7b §C: Auch Exit 4 (Zeitgrenze) kann eine zuvor erkannte Konto-Absage
        # tragen; nur die gemeinsame Klassifizierung entscheidet, ob das
        # Kontingent erschoepft ist.
        ja, kgrund = _ist_kontingent_ende(res)
        if ja:
            _merke_bau_kontingent(res)
            import gegencheck                                # noqa: PLC0415
            gebremst = gegencheck.ist_gleichzeitig_bremse(res)
            ende = "Bremse-Ende" if gebremst else "Kontingent-Ende"
            konto_text = ("das Konto ist gleichzeitig gebremst"
                          if gebremst else "das Konto ist leer")
            sys.stderr.write(
                "%s (Exit %d): %s -> build.py hat nichts "
                "geschrieben; %s, kein Bau-Fehler.\n"
                % (ende.upper(), EX_KONTINGENT,
                   kgrund or "Adapter meldet leeres Konto", konto_text))
            _melde_sicherung(res.get("raw_output"), ende, args)
            # W-KONT-5 B2: Code-7-Ende additiv zaehlen — Grund woertlich aus kgrund.
            _zaehle_stillen_ausfall(
                res, args, set_id,
                _mit_vermerk(kgrund or "Kontingent-Ende: Konto leer (Adapter ohne Grundtext)",
                             vorgaenger))
            if kontext is not None:
                kontext["kontingent_grund"] = kgrund
                kontext["konto"] = _bau_konto(args.cli, args.model)
                kontext["gebremst"] = gegencheck.ist_gleichzeitig_bremse(res)
            return EX_KONTINGENT
        ja, sgrund = _ist_stoerungs_ende(res, args.cli)
        if ja:
            return _ende_bei_stoerung(res, args, set_id, sgrund, vorgaenger,
                                      kontext, stand_vorher, out_dir)
    if adapter_exit != 0:
        sys.stderr.write("FEHLER: Adapter-Lauf fehlgeschlagen (Exit %s)%s -> build.py hat "
                         "nichts geschrieben (das Modell kann teilweise gelaufen sein und "
                         "Dateien hinterlassen haben).\n%s\n"
                         % (adapter_exit, (" — " + grund) if grund else "",
                            res.get("error") or ""))
        # Der Adapter kann trotz Fehl-Exit Teil-Ausgabe geliefert haben (der
        # Envelope wird oben ausdruecklich auch bei Exit != 0 gelesen).
        _melde_sicherung(res.get("raw_output"), "Adapter-Exit %s" % adapter_exit, args)
        # W-KONT-5 B3: stiller Runner-Fehler additiv zaehlen, Fehlerbild '?'.
        if adapter_exit in (2, 5):
            sys.stderr.write("  kein Modell gestartet (Adapter-Exit %s, vor dem Senden) "
                             "— keine Ausfall-Zeile.\n" % adapter_exit)
        else:
            _zaehle_stillen_ausfall(
                res, args, set_id,
                _mit_vermerk(_auto_ausfall_grund(
                    res, "Adapter-Exit %s (ohne Grundtext)" % adapter_exit), vorgaenger),
                stand_vorher, out_dir)
        # Abbruch-Zeile nur beim Grund "still" (adapter_puls.GRUND_STILL; gleicher
        # Wert wie eskalation.BAU_ABBRUCH_MIT_ERGEBNIS, kein Import: eskalation
        # zieht gegencheck nach). Konsequenz: alle anderen Fehlerwege behalten
        # leeres stdout (Vertrag tests/test_build_pi_a6_beispiele.py Beispiel 2:
        # "Fehlerwege bleiben Fehler, keine Erfolgs-JSON-Zeile").
        if res.get("abbruch_grund") == adapter_puls.GRUND_STILL:
            print(json.dumps({
                "adapter_exit": adapter_exit,
                "abbruch_grund": res.get("abbruch_grund"),
                "abbruch_beleg": res.get("abbruch_beleg"),
                "cli": args.cli, "model": args.model,
            }, ensure_ascii=False))
        return EX_RUN_ERROR

    # cli_adapter-Exit 0 heisst nur: der Adapter lief. Der INNERE Modell-Prozess
    # kann trotzdem fehlgeschlagen sein (meta.returncode != 0) und dabei Teil-Output
    # liefern. Fail-open-Riegel: nur bei returncode == 0 wird ueberhaupt gebaut.
    # None (angeblich-ok-Lauf ohne returncode) ist anomal => ebenfalls Lauf-Fehler.
    returncode = res.get("returncode")
    if returncode != 0:
        ja, kgrund = _ist_kontingent_ende(res)
        if ja:
            _merke_bau_kontingent(res)
            import gegencheck                                # noqa: PLC0415
            gebremst = gegencheck.ist_gleichzeitig_bremse(res)
            ende = "Bremse-Ende" if gebremst else "Kontingent-Ende"
            konto_text = ("das Konto ist gleichzeitig gebremst"
                          if gebremst else "das Konto ist leer")
            sys.stderr.write(
                "%s (Exit %d): %s -> build.py hat nichts "
                "geschrieben; %s, kein Bau-Fehler.\n"
                % (ende.upper(), EX_KONTINGENT,
                   kgrund or "Adapter meldet leeres Konto", konto_text))
            _melde_sicherung(res.get("raw_output"), ende, args)
            # W-KONT-5 B2: Code-7-Ende additiv zaehlen — Grund woertlich aus kgrund.
            _zaehle_stillen_ausfall(
                res, args, set_id,
                _mit_vermerk(kgrund or "Kontingent-Ende: Konto leer (Adapter ohne Grundtext)",
                             vorgaenger),
                stand_vorher, out_dir)
            if kontext is not None:
                kontext["kontingent_grund"] = kgrund
                kontext["konto"] = _bau_konto(args.cli, args.model)
                kontext["gebremst"] = gegencheck.ist_gleichzeitig_bremse(res)
            return EX_KONTINGENT
        ja, sgrund = _ist_stoerungs_ende(res, args.cli)
        if ja:
            return _ende_bei_stoerung(res, args, set_id, sgrund, vorgaenger,
                                      kontext, stand_vorher, out_dir)
        sys.stderr.write("FEHLER: Modell-Lauf fehlgeschlagen (returncode %s)%s -> build.py "
                         "hat nichts geschrieben (das Modell lief und kann Dateien "
                         "hinterlassen haben).\n"
                         % (returncode, (" — " + grund) if grund else ""))
        _melde_sicherung(res.get("raw_output"), "Modell-returncode %s" % returncode, args)
        # W-KONT-5 B3: stiller Runner-Fehler additiv zaehlen, Fehlerbild '?'.
        _zaehle_stillen_ausfall(
            res, args, set_id,
            _mit_vermerk(_auto_ausfall_grund(
                res, "Modell-returncode %s (ohne Grundtext)" % returncode), vorgaenger),
            stand_vorher, out_dir)
        return EX_RUN_ERROR

    # --- Envelope extrahieren (fail-closed) ---
    files, err = extract_files(res["raw_output"])
    if files is None:
        roh = res.get("raw_output")
        meldung = extract_meldung(roh)
        if meldung:
            # #1528: regelgerechte Bauer-Meldung (files [] + Bericht). Gleicher
            # Exit 3 (kein neuer Code), aber eigene Zeile und stdout-Feld.
            pfad = sichere_rohausgabe(roh, "Bauer-Meldung ohne Dateien",
                                      getattr(args, "cli", None),
                                      getattr(args, "model", None),
                                      lauf_rolle=getattr(args, "lauf_rolle", "bauer"))
            args._bericht_ausgabe = pfad
            pfad_txt = str(pfad) if pfad is not None else "<nicht gesichert>"
            rolle = getattr(args, "lauf_rolle", "bauer")
            rollen_text = "" if rolle == "bauer" else "; lauf_rolle=" + rolle
            # Nur der Rahmen darf am Zeilenanfang stehen; Modell-Folgezeilen
            # wie _zeige_bericht einruecken (auch zitierte Volltext-Verweise).
            anzeige_meldung = meldung.replace("\r\n", "\n").replace("\r", "\n")
            sichere_meldung = "\n  | ".join(anzeige_meldung.split("\n"))
            sys.stderr.write("BAUER-MELDUNG (Exit 3, keine Dateien gemeldet%s): %s\n"
                             % (rollen_text, sichere_meldung))
            status, detail = _arbeitsbaum_hat_geschrieben(out_dir)
            sys.stderr.write("  Arbeitsbaum: %s (%s)\n  Rohausgabe unter %s\n"
                             % (status, detail, pfad_txt))
            args._bericht_quittung = True
            ausgabe = {"gemeldet": [], "meldung": meldung,
                       "meldung_art": extract_meldung_art(roh),
                       "cli": args.cli, "model": args.model}
            if "werkzeug_ausfall" in res:
                ausgabe["werkzeug_ausfall"] = res["werkzeug_ausfall"]
            print(json.dumps(ausgabe, ensure_ascii=False))
            return EX_ENVELOPE
        # Handgriff 2 (W-ENVELOPE-BERICHT-1): die Rohausgabe wird nicht nur
        # WEGGELEGT (Datei), sondern dem Aufrufer als BERICHT gezeigt — bei
        # fehlendem Umschlag ist dieser Text die einzige Spur der Modell-Arbeit.
        pfad = sichere_rohausgabe(roh, "Envelope nicht verwertbar: %s" % err,
                                  getattr(args, "cli", None),
                                  getattr(args, "model", None),
                                  lauf_rolle=getattr(args, "lauf_rolle", "bauer"))
        args._bericht_ausgabe = pfad
        # Blocker 2: den bereits gesicherten Pfad hereinreichen, damit
        # _zeige_bericht bei >Deckel darauf verweist statt doppelt zu sichern.
        _zeige_bericht(roh, "Rohausgabe ohne verwertbaren Umschlag",
                       volltext_pfad=pfad)
        pfad_txt = str(pfad) if pfad is not None else "<nicht gesichert>"
        # Handgriff 3 (W-ENVELOPE-BERICHT-1): die Meldung wird an den git-
        # Arbeitsbaum gekoppelt. Das harte "NICHTS geschrieben" faellt NUR, wenn
        # git das bestaetigt; liegen Dateien, wird das benannt statt faelschlich
        # verneint (belegt: Set-C 2026-07-31, MEMO_Bau-Fehlerbilder.md:1378-1393).
        # EXIT bleibt in ALLEN drei Faellen EX_ENVELOPE=3 — bewusst: der Vertrag
        # bedeutet "keine verwertbare Quittung", und die fehlt in jedem Fall (auch
        # wenn das Modell direkt schrieb, kann build.py sie ohne Umschlag nicht als
        # Quittung fuehren). Ein NEUER Exit-Code waere NICHT additiv: jeder
        # Konsument (graph_prototype, adapter_smoke, abnahme_router_matrix,
        # graph_starter) muesste ihn kennen. Die Wahrheit ueber die Platte
        # transportiert die Meldung + die gesicherte Rohausgabe, kein zweiter Code.
        # FINGERABDRUCK (graph_prototype e1_fehlergrund, Positiv-Liste "FEHLER:"):
        # die zeitgestempelte Rohausgabe-Datei und der git-Beleg stehen auf
        # EIGENEN, NICHT grund-praefixierten Zeilen — sonst zoege der Zeitstempel
        # in den Fingerabdruck (build.py:619-626). Die "FEHLER:"-Zeile bleibt
        # stabil (nur `err`, das ist ein fester Grund-Wortlaut).
        status, detail = _arbeitsbaum_hat_geschrieben(out_dir)
        if status == "dateien":
            sys.stderr.write(
                "FEHLER: keine verwertbare Quittung — der git-Arbeitsbaum zeigt "
                "Dateien unter --out-dir; diese Dateilage ist ein Befund des "
                "Arbeitsbaums, keine Zuordnung zu diesem Lauf. build.py hat "
                "selbst nichts geschrieben (%s).\n" % err)
            sys.stderr.write("  Rohausgabe unter %s\n  git-Beleg: %s\n"
                             % (pfad_txt, detail))
        elif status == "leer":
            # Blocker 1: NICHT absolut "hat NICHTS geschrieben" — git bestaetigt
            # nur "keine sichtbare Aenderung" (identisches Ueberschreiben einer
            # getrackten Datei bliebe unsichtbar). Ehrlich formuliert.
            sys.stderr.write(
                "FEHLER: keine verwertbare Quittung — build.py schrieb selbst "
                "nichts; git zeigt KEINE Aenderung unter --out-dir (Grenze: ein "
                "identisches Ueberschreiben einer getrackten Datei bliebe fuer git "
                "unsichtbar) (%s).\n" % err)
            sys.stderr.write("  Rohausgabe unter %s\n" % pfad_txt)
        else:  # unbekannt
            sys.stderr.write(
                "FEHLER: keine verwertbare Quittung — der git-Arbeitsbaum ist "
                "NICHT pruefbar, daher UNBESTAETIGT, ob Dateien geschrieben "
                "wurden (NICHT behauptet: 'nichts') (%s).\n" % err)
            sys.stderr.write("  git: %s\n  Rohausgabe unter %s\n"
                             % (detail, pfad_txt))
        if "werkzeug_ausfall" in res:
            print(json.dumps({"werkzeug_ausfall": res["werkzeug_ausfall"]},
                             ensure_ascii=False))
        return EX_ENVELOPE

    args._bericht_quittung = True

    # Handgriff 1 (W-ENVELOPE-BERICHT-1): optionaler Prosa-Bericht aus dem
    # Umschlag — dem Aufrufer nach erfolgreichem Bau auf stderr sichtbar machen.
    bericht = extract_bericht(res["raw_output"])
    if bericht:
        # Auch kurze Erfolgs-Berichte ablegen; genau ein Sicherungsversuch.
        # Rolle bleibt in der Anzeige; sicherungsversuch=False verhindert Neuversuche.
        pfad = sichere_rohausgabe(bericht, "Bericht-Volltext (%s/%s)" %
                                  (args.cli, args.model), args.cli, args.model,
                                  lauf_rolle=getattr(args, "lauf_rolle", "bauer"))
        args._bericht_ausgabe = pfad
        if pfad is None:
            sys.stderr.write("  Bericht konnte NICHT gesichert werden.\n")
        _zeige_bericht(bericht, "%s/%s" % (args.cli, args.model), args=args,
                       volltext_pfad=pfad, sicherungsversuch=False)

    # --- Gemeldete Pfade pruefen + Quittung (SYS-BUILD-ENVELOPE-01) ---
    # build.py schreibt SELBST keine Datei mehr — das Modell hat den Zielordner
    # bekommen und Pfade gemeldet; hier liegt nur die Quittung (Liste der
    # angefassten Pfade). safe_target prueft weiterhin jeden GEMELDETEN Pfad
    # (relativ, kein absoluter Pfad, keine '..'-Traversal, muss real unter
    # --out-dir landen). Ein Verstoss ist KEIN Tor mehr — build.py kann das
    # Schreiben des Modells nicht verhindern —, sondern ein BEFUND nach dem
    # Schreiben: klar benannter Regelverstoß, Exit 5, keine Platten-Aenderung
    # durch build.py (das schreibt in keinem Pfad). Der Bau-Merker (W-GRAPH-1b,
    # stage=build) entfaellt mit: sein Geltungsbereich WAR die Schreib-Phase.
    gemeldet = []
    path_verstoss = None
    for f in files:
        rel = f["path"]
        gemeldet.append(rel)
        if path_verstoss is None:
            _t, perr = safe_target(rel, out_dir)
            if perr:
                path_verstoss = perr

    # --- Bericht (Modell-Angabe, keine eigene Messung) ---
    sys.stderr.write("\n=== build: %d Datei(en) gemeldet (%s/%s) ===\n"
                     % (len(gemeldet), args.cli, args.model))
    for rel in gemeldet:
        sys.stderr.write("  - %s\n" % rel.replace("\r", "\\r").replace("\n", "\\n"))

    if path_verstoss is not None:
        sys.stderr.write("FEHLER: gemeldeter Pfad verstoesst gegen die Pfad-Regeln "
                         "(Befund nach dem Schreiben des Modells; build.py hat selbst "
                         "nichts geschrieben): %s\n" % path_verstoss)
        return EX_PATH

    # Erst nach erfolgreicher Envelope- und Pfadpruefung einmal je Bau-Lauf
    # melden. Der geteilte Parser bleibt rein: mehrere Aufrufer loggen nicht
    # mehrfach (Audit #4778, Korrektur 1).
    anzahl = res["raw_output"].count(BUILD_BEGIN)
    if anzahl > 1:
        sys.stderr.write("[build] %d gleiche Berichte — einer gilt\n" % anzahl)

    args._bericht_pfade = gemeldet

    report = {
        "gemeldet": [{"path": rel} for rel in gemeldet],
        "cli": args.cli,
        "model": args.model,
        "bau_freigabe": getattr(args, "bau_freigabe", None),
        "bau_freigabe_override": getattr(args, "bau_freigabe_override", None),
        "returncode": res.get("returncode"),
        "run_status": res.get("run_status"),
        "abbruch_grund": res.get("abbruch_grund"),
    }
    for key in ("thinking_verlangt", "thinking_gemessen", "thinking_abweichung"):
        if key in res:
            report[key] = res[key]
    sys.stdout.write(json.dumps(report, ensure_ascii=False) + "\n")
    return EX_OK


def main(argv=None):
    lastsicht.messe_prozessbaum("build")  # GL-18: erste Anweisung, misst den ganzen Baum
    parser = argparse.ArgumentParser(
        description="build — ein fremdes Modell Datei(en) bauen lassen + schreiben (Bau-Prinzip).")
    # --cli/--model sind OHNE --modellwahl Pflicht — die Pflicht ist aber aus dem
    # Argparse in cmd_build verlagert (fail-closed + benannt), damit --modellwahl
    # sie optional machen kann (SYS-BAUMODELLWAHL-01 Welle A). --model und
    # --modellwahl schliessen sich aus (argparse-Usage-Fehler Exit 2).
    parser.add_argument("--cli", required=False, choices=sorted(cli_adapter.CLIS),
                        help="%s. Pflicht OHNE --modellwahl (mit "
                             "--modellwahl liefert die Rotation den Zweig)."
                             % " | ".join(sorted(cli_adapter.CLIS)))
    modell_gruppe = parser.add_mutually_exclusive_group()
    modell_gruppe.add_argument("--model", default=None,
                               help="Modellname (CLI-eigenes Format). Pflicht OHNE "
                                    "--modellwahl; schliesst --modellwahl aus.")
    modell_gruppe.add_argument("--modellwahl", choices=("bauer",), default=None,
                               help="OPTIONAL (SYS-BAUMODELLWAHL-01): Bau-Modell "
                                    "ueber die Rotation der Engine ziehen "
                                    "(bauer-Filter, freies Konto reihum) statt fest "
                                    "--model. Schliesst --model aus. Bei leerem "
                                    "Konto wird im selben Aufruf immer das "
                                    "naechste freie Konto gezogen "
                                    "(W-KONT-BAUSCHLEIFE-1) — hoechstens so "
                                    "viele Modell-Laeufe je Aufruf wie "
                                    "Bau-Konten (heute 5); der Folge-Auftrag "
                                    "traegt einen Hinweis auf die Vorgaenger; "
                                    "--timeout gilt je Lauf. "
                                    "Ohne diesen Schalter unveraendert.")
    parser.add_argument("--bau-freigabe-override", default=None,
                        help="Nur mit festem --model: fehlende Bau-Freigabe je Lauf mit Grund uebergehen.")
    parser.add_argument("--bau-ausschluss", dest="bau_ausschluss", default=None,
                        metavar="ART=CLI:MODELL",
                        help="OPTIONAL, nur mit --modellwahl bauer: das gerade "
                             "ausgefallene Modell fuer diesen einen Zug ausschliessen. "
                             "ART=modell nimmt alle Zugaenge desselben Basismodells "
                             "heraus, ART=konto nur den einen Abrufnamen CLI:MODELL "
                             "(MODELL darf ':' und '/' enthalten). Ohne die Angabe "
                             "unveraendert; ohne --modellwahl wirkungslos.")
    parser.add_argument("--wahl-bericht", dest="wahl_bericht", default=None,
                        metavar="PFAD",
                        help="OPTIONAL, nur mit --modellwahl bauer: schreibt direkt "
                             "nach der Wahl und je Zug vor jedem Modell-Lauf eine "
                             "kleine JSON-Datei (gezogenes Paar oder "
                             "kein_modell_frei) und ueberschreibt sie atomar. "
                             "Nicht schreibbar = Exit 1, kein Modell-Lauf. Ohne die "
                             "Angabe unveraendert; ohne --modellwahl wirkungslos.")
    parser.add_argument("--task-file", required=True, help="Pfad zur Bau-Aufgabe (Prosa).")
    parser.add_argument("--out-dir", required=True, help="Zielordner fuer die gebauten Dateien.")
    parser.add_argument("--effort", default=None, help="Denkstufe (CLI-abhaengig).")
    # S1-2 (SYS-BAUSYSTEM-01): WO der Bau steht — bisher stand das Ziel nur im
    # Prompt. Beide OPTIONAL und additiv: ohne sie laeuft der Bau wie bisher.
    # `--out-dir` und `--workspace-root` sind NICHT dasselbe: der eine sagt,
    # wohin die gebauten Dateien gehoeren, der andere, wo der Prozess steht.
    # Sie duerfen auseinanderfallen; das scharfe Uebernahme-Tor des Graphen
    # verlangt allerdings, dass sie derselbe Baum sind.
    parser.add_argument("--workspace-root", default=None,
                        help="OPTIONAL (S1-2): Verzeichnis, in dem der Bau "
                             "ARBEITEN soll. Wird an cli_adapter durchgereicht "
                             "(dort `cwd` + `--dir`). Ohne Angabe unveraendert.")
    parser.add_argument("--control-root", default=None,
                        help="OPTIONAL (S1-2): Fassung des Bau-Systems, die "
                             "erreichbar bleiben soll (Rollen/Regeln). Wird an "
                             "cli_adapter durchgereicht. Wirkt dort nur "
                             "zusammen mit --workspace-root.")
    parser.add_argument("--rolle", default=None,
                        help="OPTIONAL (SYS-NEUTRAL-REST A4): Rollen-Name aus "
                             ".opencode/agent/<name>.md — der Bau laeuft IN dieser "
                             "Rolle. Wird unveraendert an cli_adapter durchgereicht, "
                             "das ihn prueft (unbekannt = Exit 2). NUR --cli opencode.")
    parser.add_argument("--lauf-rolle", default="bauer",
                        choices=cli_adapter.TRACE_LAUF_ROLLEN,
                        help="OPTIONAL (W1c-E1): Mitschrift-Etikett der Rolle, an "
                             "cli_adapter --lauf-rolle durchgereicht. Ohne Angabe "
                             "'bauer'; der Plan-Schreib-Knoten setzt 'planer'.")
    parser.add_argument("--bau-versuch", type=int, default=None,
                        help="Bau-Versuch ab 1, nur Mitschrift.")
    parser.add_argument("--bau-weiterzug", type=int, default=None,
                        help="Weiterer Zug im selben Bau-Aufruf ab 1, nur Mitschrift.")
    parser.add_argument("--bau-stufe", type=int, default=None,
                        help="Bau-Stufe ab 0, nur Mitschrift.")
    parser.add_argument("--bau-wechsel", choices=("modell", "konto"), default=None,
                        help="Art des Bau-Wechsels, nur Mitschrift.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                        help="Zeit-Notbremse in s (Default %d; 0 = aus, dann endet "
                             "ein Lauf nur ueber die Zustands-Riegel des Adapters "
                             "oder von selbst)." % DEFAULT_TIMEOUT)
    # OPTIONAL: Kennung fuer die Mitschrift, an cli_adapter durchgereicht (der
    # Absturz-Merker ist seit W-ABBAU-3 E5 gestrichen).
    parser.add_argument("--welle-id", default=None,
                        help="OPTIONAL: Welle-ID fuer die Mitschrift (an cli_adapter).")
    parser.add_argument("--set-id", default=None,
                        help="OPTIONAL: Set-ID fuer die Mitschrift (an cli_adapter).")
    parser.add_argument("--main-root", default=None,
                        help="WIRKUNGSLOS seit W-ABBAU-3 E5 (frueher Test-Seam der "
                             "Sperrtafel); wird nur an cli_adapter durchgereicht.")
    args = parser.parse_args(argv)
    for name, minimum in (("bau_versuch", 1), ("bau_stufe", 0), ("bau_weiterzug", 1)):
        wert = getattr(args, name)
        if wert is not None and wert < minimum:
            parser.error("--%s muss mindestens %d sein" % (name.replace("_", "-"), minimum))
    # GL-18: Set sofort nach Messbeginn (vor Pruefungen/Vorlauf/git), s. cmd_build.
    lastsicht.setze_kontext(args.set_id, quelle="build.py --set-id")
    if args.modellwahl and args.bau_freigabe_override is not None:
        parser.error("--bau-freigabe-override ist nur mit festem --model erlaubt")
    # EXIT-2-VERTRAG (docs/tech/scripts/9_build.md, Abschnitt 9): Fehlen im festen Weg die Pflicht-Args
    # --cli/--model, ist das ein Aufruf-/Usage-Fehler (argparse, VOR dem Lauf) =>
    # Exit 2, NICHT Exit 1. Weil die Pflicht nur BEDINGT gilt (mit --modellwahl
    # liefert die Rotation den Zweig), laesst argparse sie nicht selbst erzwingen;
    # `parser.error` zieht den Usage-Exit 2 nach. cmd_build behaelt seine eigene
    # fail-closed-Pruefung fuer DIREKTE (nicht-argparse) Aufrufer (EX_RUN_ERROR).
    if not args.modellwahl and (not args.cli or not args.model):
        parser.error("--cli und --model sind ohne --modellwahl Pflicht "
                     "(fester Bau-Weg).")
    if args.bau_ausschluss is not None:
        try:
            _parse_bau_ausschluss(args.bau_ausschluss)
        except ValueError as exc:
            parser.error(str(exc))
    return cmd_build(args)


if __name__ == "__main__":
    # W-TESTGATE-LASTSICHT-1 (M4): einmal je Top-Level-Bauauftrag dieselbe
    # lesende Startauskunft (Halter-Puls + Ressourcen, HTTP-Timeout 2.0 s) auf
    # stderr — kooperativ, keine Sperre, keine Freigabe, aendert den Lauf nicht.
    _argv = sys.argv[1:]
    # --set-id ist optionale CLI-Eingabe von aussen; fehlt sie, gilt jeder
    # Halter in der Auskunft als fremd (nichts wird daraus gesperrt).
    _eigenes_set = _argv[_argv.index("--set-id") + 1] if "--set-id" in _argv[:-1] else None
    lastsicht.vorstart_befund(str(_HERE.parent), eigene_set_id=_eigenes_set,
                              wofuer="build.py (Bauauftrag)")
    sys.exit(main())
