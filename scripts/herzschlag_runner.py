#!/usr/bin/env python3
"""SYS-WORKER-01 #3119 - Startskript des Herzschlag-Runners (Wahl A aus W0 plus Wiederanlauf).

Zwei Modi:

  anmelden  Die Windows-Anmelde-Aufgabe (docs/worker/herzschlag_anmeldung.task.xml) ruft dies nach
            der Anmeldung: `orca open`, warten bis `orca status --json` die Runtime als erreichbar
            meldet, dann per `orca terminal create` das Orca-Terminal `KS-Herzschlag-Runner` mit
            Modus `schleife` anlegen. Steht das Terminal schon, wird nichts getan (Doppelstart).
  schleife Laeuft IM Orca-Terminal: Schleife um run.cmd. Endet der Runner, wartet es kurz, startet
            ihn neu und schreibt je Lauf eine Zeile ins Protokoll (Wiederanlauf nach dem in W0
            beobachteten stillen Ende).

Warum Python und nicht PowerShell: gleiche Sprache und Pruefwerkzeuge wie die uebrigen Skripte
(py_compile, ruff), die Naht zu `orca` bleibt eine gewoehnliche Prozessgrenze, und der Weg laesst
sich im Test ohne echtes Orca fahren. Das Terminal oeffnet im Hauptordner (Plan W1) - nur als
Ort; die Schleife schreibt nichts dorthin.

Protokoll: %LOCALAPPDATA%/ks-bau/herzschlag_runner.jsonl (ueber scripts/ablage_zustand.py, ausserhalb
jedes Arbeitsbaums). Orca-Hilfsprozesse verborgen; run.cmd erbt das sichtbare Orca-Terminal. Kein Fallback
innerhalb der Pipeline: orca/status/terminal-Fehler enden laut mit Exit 1 und Grund.

Seit W7a (Bruecke) loest die Anmelde-Aufgabe zusaetzlich alle 5 Minuten aus und ruft `anmelden`
unsichtbar unter pythonw.exe: dort ist sys.stderr None, `_fehlerzeile()` schreibt dann nichts und
das Protokoll bleibt die verlaessliche Spur. Die Schleife im Terminal startet ausdruecklich
python.exe (geerbte Konsole; Plan W7a.1 (0), Gegencheck W7a R1).

Test-Naehte: `--orca-bin` (Programmpfad oder JSON-Liste, wie scripts/nachzug.py), KS_ABLAGE_ORDNER
(Ort des Protokolls), _jetzt/_warte (Zeit als Abhaengigkeit).
"""
import argparse
import ctypes
import datetime
import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ablage_zustand                      # noqa: E402
from start_hilfe import verborgen_kwargs   # noqa: E402

ORCA_BIN_ENV = "KS_ORCA_BIN"
# Wert: KS-Herzschlag-Runner · Quelle: Plan W0/W1 (Titel fuer die Doppelstart-Pruefung) ·
# Folge: die Anmelde-Aufgabe findet genau dieses Terminal und legt kein zweites an.
TITEL = "KS-Herzschlag-Runner"
# Wert: C:\\ks-runner\\herzschlag\\run.cmd · Quelle: Plan W0/W1 (eingerichteter Runner vom
# 2026-11-30) · Folge: ein anderer Ort braucht --run-cmd; fehlt die Datei, endet die Schleife laut.
RUN_CMD_VORGABE = r"C:\ks-runner\herzschlag\run.cmd"
# Terminal-Ort ohne --worktree: der Hauptordner aus wurzeln.systemorte() (Plan W1: nicht ein
# Ticket-Ordner; dort wird nichts geschrieben); bei fehlendem Ordner endet `orca terminal create`
# laut.
# Wert: 10 s · Quelle: eigene Wahl, ⚠ BAUCH (Plan verlangt Pausenwert mit Quelle) · Folge: ein
# sofort sterbender Runner wird hoechstens alle 10 s neu gestartet (bis 12 Protokollzeilen je Minute);
# laengere Pause verzoegert die Zustellung nach einem Absturz weiter.
PAUSE_VORGABE_S = 10
# Wert: 180 s · Quelle: Plan W0/W1 "⚠ BAUCH 3 Minuten"; W0 gemessen 11 s bis online ·
# Folge: meldet orca nach 3 Minuten keine erreichbare Runtime, endet die Anmeldung laut (Exit 1),
# die Aufgabe bleibt rot sichtbar statt still zu warten.
WARTE_VORGABE_S = 180
# Wert: 2 s · Quelle: eigene Wahl fuer die Warteschleife · Folge: hoechstens 2 s Verzug nach dem
# Start, ohne Busy-Loop.
TAKT_VORGABE_S = 2
# Wert: 60 s je orca-Aufruf · Quelle: Plan EBENE B "Aufrufgrenze orca 60 s" · Folge: ein haengendes
# `orca` endet laut (Exit 1).
ORCA_SEKUNDEN = 60
# Wert: 20 s je Prozess-Abfrage · Quelle: Plan W7a.3, ⚠ BAUCH (rund das 40-fache der gemessenen
# 0,5 s, weit unter ORCA_SEKUNDEN 60 und unter dem ExecutionTimeLimit PT10M der Aufgabe) ·
# Folge: ein haengendes PowerShell endet laut (keine Neuanlage, naechste 5-min-Wiederholung
# fragt neu), kein stilles Weiterlaufen.
PROZESS_SEKUNDEN = 20
# Wert: PowerShell `Get-Process … Path` · Quelle: Plan W7a.3, gemessen 2026-12-08 0,44 s/0,46 s
# (`tasklist` ohne Pfad, `Get-CimInstance` 1,19 s, `wmic` fehlt) · Folge: Prozesse in Session 0
# (Dienste der anderen Runner) liefern keinen Pfad und zaehlen nicht; der Herzschlag-Runner
# startet im Terminal des Benutzers und ist lesbar.
PROZESS_FRAGE = ("powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "Get-Process -Name Runner.Listener -ErrorAction SilentlyContinue | "
                 "ForEach-Object { 'PFAD:' + $_.Path }; 'ENDE'")

# Wert: 300 s · Quelle: GL-27, Messung 09.12. Lastbeginn nach 162 s, Rundung ⚠ BAUCH ·
# Folge: kein Orca-Start vor 5 min; Lauf endet sofort, naechster 5-min-Takt versucht neu.
MINDEST_LAUFZEIT_S = 300
# Wert: 1200 s · Quelle: GL-27, G: ruhig nach rund 11,5 min, Aufschlag ⚠ BAUCH ·
# Folge: Dauerlast sperrt ab 20 min nicht mehr; erster Lauf ab U startet (bis rund 25 min).
MAX_LAUFZEIT_S = 1200
# Wert: 0,8 (Anteil 0-1) · Quelle: GL-27 Messung 09.12., Lastberg 0,99-1,0,
# Alltag 22,4 % ueber 0,8 · Folge: nur strikt darunter Start, sonst bis U zurueckstellen.
LAST_SCHWELLE = 0.8
# Wert: 2 s · Quelle: lastsicht.HTTP_TIMEOUT_SEKUNDEN / GL-27 ·
# Folge: Prometheus-Ausfall verzoegert hoechstens 2 s, dann unbekannt und Start.
HTTP_TIMEOUT_SEKUNDEN = 2.0
# Wert: Loopback:9090 · Quelle: lastsicht.PROMETHEUS_URL · Folge: nur lokaler Dienst,
# keine Zugangsdaten oder Schluesseldateien.
PROMETHEUS_URL = "http://127.0.0.1:9090"
# Wert: Laufwerk des Hauptordners (zur Laufzeit, Path(hauptordner).drive), 1-min-Rate,
# 1-min-Maximum in 15-s-Schritten · Quelle: GL-27 / Scrape 15 s / wurzeln.systemorte() ·
# Folge: kurze Ruhe reicht nicht; das Systemlaufwerk (gemessen konstant 1,0) sperrt nicht mit;
# kein festes Laufwerk im Code, ist es nicht bestimmbar, gilt die Last als unbekannt.
LAST_ABFRAGE = ('max_over_time((1 - rate(windows_logical_disk_idle_seconds_total'
                '{{volume="{laufwerk}"}}[1m]))[1m:15s])')

PROTOKOLL_NAME = "herzschlag_runner.jsonl"


class RunnerFehler(RuntimeError):
    """Lauter Lauf-Fehler: Grund als ein Satz, Exit 1."""


def _jetzt():
    return datetime.datetime.now(datetime.timezone.utc)


def _warte(sekunden):
    """Wartezeit; Naht fuer Tests (kein echtes Schlafen)."""
    time.sleep(sekunden)


def _systemorte():
    """Abgeleitete Orte (KS_SYSTEM_ORT, sonst Lage des Hauptordners); ein unbrauchbarer Wert
    ist ein lauter Runner-Fehler (unter pythonw.exe sonst ohne Spur)."""
    try:
        import wurzeln
        return wurzeln.systemorte()
    except RuntimeError as exc:
        raise RunnerFehler("Ort nicht bestimmbar: %s" % exc) from None


def _runner_umgebung():
    """Umgebung fuer run.cmd; die Jobs erben sie. Die Teil-Kopie im Job kann die Lage des
    Hauptordners nicht ableiten, deshalb gibt der Start das Arbeitsordner-Dach mit, wenn weder
    KS_WORKTREES_ROOT noch KS_SYSTEM_ORT gesetzt ist."""
    env = dict(os.environ)
    if not any((env.get(n) or "").strip() for n in ("KS_WORKTREES_ROOT", "KS_SYSTEM_ORT")):
        env["KS_WORKTREES_ROOT"] = _systemorte().arbeitsordner_dach
    return env


def _protokoll_schreiben(zeile):
    pfad = Path(ablage_zustand.pfad(PROTOKOLL_NAME))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open("a", encoding="utf-8") as f:
        f.write(json.dumps(zeile, ensure_ascii=True) + "\n")


def _log(ereignis, **felder):
    _protokoll_schreiben({"zeit": _jetzt().isoformat(), "ereignis": ereignis, **felder})


def _fehlerzeile(text):
    """Fehlerzeile auf stderr; unter pythonw.exe (Anmelde-Aufgabe, W7a) ist sys.stderr None,
    dann tut der Helfer nichts - das Protokoll (_log) bleibt die verlaessliche Spur."""
    if sys.stderr is None:
        return
    sys.stderr.write(text)


def _orca_befehl(roh):
    """Programm-Liste fuer `orca`: Naht (Pfad oder JSON-Liste) oder Fehler (kein PATH-Fallback,
    denn die Anmelde-Aufgabe laeuft ausserhalb eines Orca-Terminals)."""
    if not (roh or "").strip():
        raise RunnerFehler("--orca-bin fehlt (Pfad zum orca-Programm)")
    if roh.startswith("["):
        liste = json.loads(roh)
        if not isinstance(liste, list) or not liste or not all(isinstance(x, str) and x for x in liste):
            raise RunnerFehler("%s ist keine nicht-leere JSON-Liste aus Texten" % ORCA_BIN_ENV)
        return liste
    return [roh]


def _orca(orca_bin, argumente):
    """Ein orca-Aufruf ohne Fenster; Startfehler und Zeitablauf sind laute Runner-Fehler."""
    try:
        p = subprocess.run([*_orca_befehl(orca_bin), *argumente], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                           timeout=ORCA_SEKUNDEN, **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        raise RunnerFehler("orca %s ohne Antwort nach %d s"
                           % (argumente[0] if argumente else "?", ORCA_SEKUNDEN)) from None
    except OSError as exc:
        raise RunnerFehler("orca %s scheitert: %s: %s"
                           % (argumente[0] if argumente else "?", type(exc).__name__, exc)) from None
    if p.returncode != 0:
        zeilen = (p.stderr or p.stdout or "").strip().splitlines()
        raise RunnerFehler("orca %s endet mit %d: %s"
                           % (argumente[0] if argumente else "?", p.returncode,
                              zeilen[0][:300] if zeilen else "(keine Ausgabe)"))
    return p


def _orca_json(orca_bin, argumente, was):
    p = _orca(orca_bin, argumente)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        raise RunnerFehler("%s: Ausgabe unlesbar (%s)" % (was, exc)) from None


def _innen(daten, was):
    """JSON-Koerper: die Messungen zeigen `result` als Huelle, ein flaches Objekt wird auch
    gelesen; alles andere ist ein lauter Fehler."""
    if isinstance(daten, dict):
        innen = daten.get("result")
        return innen if isinstance(innen, dict) else daten
    raise RunnerFehler("%s: unerwartete JSON-Form (kein Objekt)" % was)


def _status_bereit(daten):
    """True, wenn Orca-App und Runtime erreichbar sind (`orca status --json`; Form gemessen:
    `result.app.running` und `result.runtime.reachable`, beide bool - Beleg
    Papiere:belege/3119-praxistest/orca_status.json)."""
    innen = _innen(daten, "orca status")
    app = innen.get("app")
    runtime = innen.get("runtime")
    laeuft = app.get("running") if isinstance(app, dict) else None
    erreichbar = runtime.get("reachable") if isinstance(runtime, dict) else None
    if not isinstance(laeuft, bool) or not isinstance(erreichbar, bool):
        raise RunnerFehler("orca status: unerwartete JSON-Form (app.running/runtime.reachable "
                           "fehlen oder sind kein bool; Felder: %s)" % ", ".join(sorted(innen)))
    return laeuft and erreichbar


def _terminale(daten):
    """Terminal-Liste aus `orca terminal list --json` (Form gemessen: `result.terminals[]` mit
    `title`, `connected`, `orphaned`, `handle` - Beleg
    Papiere:belege/3119-praxistest/orca_terminal_list.json); auch Top-Liste und `terminals` werden
    gelesen, alles andere ist laut."""
    if isinstance(daten, list):
        liste = daten
    else:
        innen = _innen(daten, "orca terminal list")
        if innen.get("truncated") is True:
            raise RunnerFehler("orca terminal list: Liste gekuerzt (truncated); Doppelstart nicht pruefbar")
        liste = innen.get("terminals")
        if not isinstance(liste, list):
            raise RunnerFehler("orca terminal list: unerwartete JSON-Form (keine Terminal-Liste)")
    if not all(isinstance(x, dict) for x in liste):
        raise RunnerFehler("orca terminal list: Terminal-Liste enthaelt keine Objekte")
    if liste and not any("title" in x for x in liste):
        raise RunnerFehler("orca terminal list: kein Feld title in den Eintraegen")
    return liste


def _titel_vorhanden(terminale, titel):
    """(vorhanden, unbrauchbar): vorhanden, wenn ein Terminal mit dem Titel verbunden und nicht
    verwaist ist; unbrauchbar, wenn es mindestens einen Treffer mit dem Titel gibt, der getrennt
    oder verwaist ist (W7a.3: dann fragt `cmd_anmelden` den Runner-Prozess, bevor es anlegt). Ein
    unbrauchbarer Treffer steht laut in Protokoll und stderr; fehlen `connected`/`orphaned` als
    bool, ist das ein Fehler."""
    # Grenze: Ein verbundenes Terminal mit passendem Titel beweist nicht, dass die
    # Schleife darin laeuft; Neustart/Doppelstart ist in W2, Beispiel 6, offen.
    vorhanden = False
    unbrauchbar = False
    for t in terminale:
        if (t.get("title") or "").strip() != titel:
            continue
        verbunden = t.get("connected")
        verwaist = t.get("orphaned")
        if not isinstance(verbunden, bool) or not isinstance(verwaist, bool):
            raise RunnerFehler("orca terminal list: Terminal %r ohne bool-Felder connected/orphaned"
                               % titel)
        if verbunden and not verwaist:
            vorhanden = True
            continue
        unbrauchbar = True
        _log("anmelden_terminal_unbrauchbar", titel=titel, handle=t.get("handle"),
             connected=verbunden, orphaned=verwaist)
        _fehlerzeile("WARNUNG: Terminal %r (%s) zaehlt nicht: connected=%s orphaned=%s\n"
                     % (titel, t.get("handle"), verbunden, verwaist))
    return vorhanden, unbrauchbar


def _pfad_unter_ordner(pfad_zeile, runner_ordner):
    """Reine Pfad-Pruefung (W7a.3): wahr, wenn pfad_zeile ein Pfad UNTER runner_ordner ist -
    Vergleich mit normcase/normpath und Trennzeichen am Ende, damit ein gleichanfangender
    Nachbar-Ordner (`...herzschlag2`) nicht zaehlt; leere Zeilen sind kein Treffer."""
    text = (pfad_zeile or "").strip()
    if not text:
        return False
    ordner = os.path.normpath(str(runner_ordner))
    if not ordner.endswith(os.sep):
        ordner += os.sep
    return os.path.normcase(os.path.normpath(text)).startswith(os.path.normcase(ordner))


def _runner_prozess_laeuft(runner_ordner):
    """W7a.3: True, wenn ein Runner.Listener-Prozess aus dem Runner-Ordner laeuft. PowerShell
    `Get-Process … Path` (PROZESS_FRAGE, verborgen wie `_orca`, Timeout PROZESS_SEKUNDEN);
    wahr bei einem Pfad unter `runner_ordner`. Scheitert die Abfrage (Exit != 0, Zeitablauf,
    powershell.exe fehlt, unlesbare Ausgabe oder Formatfehler), ist das ein lauter Runner-Fehler - keine Neuanlage,
    die naechste 5-min-Wiederholung fragt neu (Plan W7a.3, Fallback)."""
    try:
        p = subprocess.run([*PROZESS_FRAGE], capture_output=True, text=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, timeout=PROZESS_SEKUNDEN,
                           **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        raise RunnerFehler("Prozess-Abfrage (powershell.exe) ohne Antwort nach %d s"
                           % PROZESS_SEKUNDEN) from None
    except (OSError, UnicodeDecodeError) as exc:
        raise RunnerFehler("Prozess-Abfrage scheitert: %s: %s"
                           % (type(exc).__name__, exc)) from None
    if p.returncode != 0:
        zeilen = (p.stderr or p.stdout or "").strip().splitlines()
        raise RunnerFehler("Prozess-Abfrage endet mit %d: %s"
                           % (p.returncode, zeilen[0][:300] if zeilen else "(keine Ausgabe)"))
    # Erst die gesamte Antwort pruefen: ein Treffer vor Muell/Abbruch ist kein Beweis
    # fuer eine erfolgreiche Abfrage. ENDE muss genau einmal und am Schluss stehen.
    zeilen = [z for z in (p.stdout or "").splitlines() if z.strip()]
    if not zeilen or zeilen[-1] != "ENDE":
        raise RunnerFehler("Prozess-Abfrage: Ausgabe unbrauchbar (ENDE fehlt am Schluss)")
    if any(not z.startswith("PFAD:") for z in zeilen[:-1]):
        raise RunnerFehler("Prozess-Abfrage: Ausgabe unbrauchbar (erwartet PFAD: und genau ein ENDE)")
    return any(_pfad_unter_ordner(z[len("PFAD:"):], runner_ordner) for z in zeilen[:-1])


def _schleifen_interpreter():
    """Interpreter der Schleife, ausdruecklich python.exe: nur der unsichtbare Anmelde-Aufruf
    der Aufgabe laeuft unter pythonw.exe (Plan W7a.1 (0), Gegencheck W7a R1). Heisst
    sys.executable pythonw.exe (Groß-/Kleinschreibung egal), wird python.exe im selben Ordner
    genommen; fehlt sie, ist das ein lauter Fehler - kein stiller Start ohne Konsole."""
    exe = Path(sys.executable)
    if exe.name.lower() != "pythonw.exe":
        return exe
    kandidat = exe.with_name("python.exe")
    if not kandidat.is_file():
        raise RunnerFehler("python.exe fehlt neben %s; die Schleife braucht die geerbte "
                           "Konsole, Start verweigert" % exe)
    return kandidat


def _schleifen_befehl(run_cmd, pause):
    """Terminal-Befehl fuer Modus `schleife` (Pfade in Anfuehrungszeichen)."""
    def quote(wert):
        return "'" + str(wert).replace("'", "''") + "'"
    return "& %s -B %s schleife --run-cmd %s --pause %d" % (
        quote(_schleifen_interpreter()), quote(Path(__file__).resolve()), quote(run_cmd), pause)


def _laufzeit_seit_boot_s():
    """Windows-Laufzeit; Betriebssystemgrenze: nicht lesbar heisst unbekannt."""
    if sys.platform != "win32":
        return None
    try:
        tick = ctypes.windll.kernel32.GetTickCount64
        tick.argtypes = []
        tick.restype = ctypes.c_ulonglong
        return tick() / 1000.0
    except (AttributeError, OSError):
        return None


def _messung_auslastung_g():
    """Eine Prometheus-Abfrage; Ausfall/Fehlform an der Systemgrenze -> unbekannt.
    Gemessen wird die Platte der Werkstatt (Laufwerk des Hauptordners); ist es nicht
    bestimmbar, gibt es keine Abfrage und das Ergebnis ist unbekannt (None)."""
    try:
        laufwerk = Path(_systemorte().hauptordner).drive
    except RunnerFehler:
        return None
    if not laufwerk:
        return None
    abfrage = LAST_ABFRAGE.format(laufwerk=laufwerk)
    adresse = PROMETHEUS_URL + "/api/v1/query?" + urllib.parse.urlencode({"query": abfrage})
    try:
        with urllib.request.urlopen(adresse, timeout=HTTP_TIMEOUT_SEKUNDEN) as antwort:
            daten = json.loads(antwort.read().decode("utf-8"))
        if not isinstance(daten, dict) or daten.get("status") != "success":
            return None
        reihe = daten["data"]["result"][0]
        wert = reihe["value"]
        if not isinstance(wert, list) or len(wert) != 2 or isinstance(wert[1], bool):
            return None
        zahl = float(wert[1])
        return zahl if math.isfinite(zahl) else None
    except (urllib.error.URLError, OSError, ValueError, TypeError, KeyError, IndexError):
        return None


def _orca_status_json(orca_bin):
    """`orca status --json` (Herzschlag-Status von Orca, kein Git); gemeinsame Stelle fuer
    Sperre und Anmeldung."""
    return _orca_json(orca_bin, ["status", "--json"], "orca status")


def _lastsperre(args):
    """True: weiter; False: sofort zurueckgestellt. Kein Warten, keine Mess-Schleife."""
    try:
        bereit = _status_bereit(_orca_status_json(args.orca_bin))
    except RunnerFehler as exc:
        _log("anmelden_status_fehler", grund=str(exc))
        bereit = False
    if bereit:
        _log("anmelden_sperre_ende", grund="bereit")
        return True
    laufzeit = _laufzeit_seit_boot_s()
    if laufzeit is None:
        _log("anmelden_sperre_ende", grund="unbekannt")
        return True
    if laufzeit < MINDEST_LAUFZEIT_S:
        _log("anmelden_zurueckgestellt", grund="mindestwartezeit", laufzeit_s=laufzeit)
        print("anmelden: zurueckgestellt (mindestwartezeit)")
        return False
    if laufzeit >= MAX_LAUFZEIT_S:
        _log("anmelden_sperre_ende", grund="laufzeit", laufzeit_s=laufzeit)
        return True
    messwert = _messung_auslastung_g()
    if messwert is None:
        _log("anmelden_sperre_ende", grund="unbekannt")
        return True
    if messwert < LAST_SCHWELLE:
        _log("anmelden_sperre_ende", grund="ruhig", messwert=messwert)
        return True
    _log("anmelden_zurueckgestellt", grund="last", messwert=messwert)
    print("anmelden: zurueckgestellt (last, messwert=%s)" % messwert)
    return False


def cmd_anmelden(args):
    """orca open, warten bis bereit, Terminal mit der Schleife anlegen (kein Doppelstart)."""
    _log("anmelden_start", orca_bin=args.orca_bin, titel=args.titel)
    worktree = args.worktree or _systemorte().hauptordner
    if not _lastsperre(args):
        return 0
    _orca(args.orca_bin, ["open"])
    frist = time.monotonic() + args.wartezeit
    while True:
        if _status_bereit(_orca_status_json(args.orca_bin)):
            break
        if time.monotonic() >= frist:
            raise RunnerFehler("orca meldet nach %d s keine erreichbare Runtime" % args.wartezeit)
        _warte(args.takt)
    terminale = _terminale(_orca_json(args.orca_bin, ["terminal", "list", "--json"],
                                      "orca terminal list"))
    vorhandener, unbrauchbar = _titel_vorhanden(terminale, args.titel)
    if vorhandener:
        _log("anmelden_vorhanden", titel=args.titel)
        print("anmelden: Terminal %r steht schon; nichts angelegt" % args.titel)
        return 0
    if unbrauchbar and _runner_prozess_laeuft(Path(args.run_cmd).parent):
        # W7a.3: Verwaist/getrennt heisst nicht "Runner tot"; laeuft der Prozess aus dem
        # Runner-Ordner, wird nichts angelegt (sonst Doppel-Fenster und Verdraengen, Beleg
        # 12-06: 5 Doppelte, 72 Verdraenge-Neustarts). Kein Titel-Treffer: keine Abfrage.
        _log("anmelden_vorhanden", titel=args.titel, grund="prozess")
        print("anmelden: Runner laeuft, Terminal gilt als verwaist; nichts angelegt")
        return 0
    befehl = _schleifen_befehl(args.run_cmd, args.pause)
    _orca_json(args.orca_bin, ["terminal", "create", "--worktree", "path:" + worktree,
                               "--title", args.titel, "--shell", "powershell.exe",
                               "--command", befehl, "--keep-open",
                               "--json"], "orca terminal create")
    _log("anmelden_angelegt", titel=args.titel, worktree=worktree)
    print("anmelden: Terminal %r angelegt (run.cmd %s)" % (args.titel, args.run_cmd))
    return 0


def cmd_schleife(args):
    """Schleife um run.cmd: endet der Runner, Pause, Protokollzeile, Neustart."""
    if not Path(args.run_cmd).is_file():
        grund = "Runner-Startdatei fehlt oder ist keine Datei: %s" % args.run_cmd
        _log("schleife_fehler", grund=grund, run_cmd=args.run_cmd)
        _fehlerzeile("FEHLER: %s\n" % grund)
        return 1
    try:
        umgebung = _runner_umgebung()
    except RunnerFehler as exc:
        _log("schleife_fehler", grund=str(exc), run_cmd=args.run_cmd)
        raise
    _log("schleife_start", run_cmd=args.run_cmd, pause_s=args.pause)
    print("Herzschlag-Runner-Schleife: %s (Pause %d s)" % (args.run_cmd, args.pause))
    comspec = (os.environ.get("COMSPEC") or "").strip() or "cmd.exe"
    try:
        while True:
            _log("lauf_start")
            try:
                # Der Runner muss dieselbe Konsole wie das Orca-Terminal erben: Ausgabe und
                # Terminalbindung waeren mit CREATE_NO_WINDOW unsichtbar bzw. getrennt.
                rc = subprocess.run([comspec, "/c", args.run_cmd], env=umgebung).returncode
            except OSError as exc:
                rc = "%s: %s" % (type(exc).__name__, exc)
            _log("lauf_ende", exit=rc)
            print("Runner endete (%s); Neustart in %d s" % (rc, args.pause))
            _warte(args.pause)
    except KeyboardInterrupt:
        _log("schleife_ende", grund="KeyboardInterrupt")
        print("Herzschlag-Runner-Schleife beendet")
        return 0


class _ArgumentParser(argparse.ArgumentParser):
    """Auch Parse-Fehler unter pythonw.exe vor dem Exit nachvollziehbar machen."""

    def error(self, message):
        _log("aufruf_fehler", grund=message)
        _fehlerzeile(self.format_usage())
        _fehlerzeile("%s: error: %s\n" % (self.prog, message))
        self.exit(2)


def _parser():
    # Unterparser erben diese Parser-Klasse und damit denselben Fehlerpfad.
    parser = _ArgumentParser(
        prog="herzschlag_runner.py",
        description="Startskript des Herzschlag-Runners #3119 (Anmeldung und Wiederanlauf-Schleife).")
    sub = parser.add_subparsers(dest="befehl", required=True)
    p_an = sub.add_parser("anmelden", help="orca open, auf Bereitschaft warten, Terminal anlegen")
    p_an.add_argument("--orca-bin", required=True,
                      help="Pfad zum orca-Programm (die Anmelde-Aufgabe laeuft ausserhalb Orcas)")
    p_an.add_argument("--titel", default=TITEL, help="Terminal-Titel fuer den Doppelstart-Schutz")
    p_an.add_argument("--worktree", default=None, help="Ort des Terminals (Vorgabe: Hauptordner)")
    p_an.add_argument("--run-cmd", default=RUN_CMD_VORGABE, help="Runner-Startdatei")
    p_an.add_argument("--pause", type=int, default=PAUSE_VORGABE_S, help="Pause der Schleife in s")
    p_an.add_argument("--wartezeit", type=int, default=WARTE_VORGABE_S,
                      help="Sekunden bis orca bereit sein muss (Vorgabe %d)" % WARTE_VORGABE_S)
    p_an.add_argument("--takt", type=int, default=TAKT_VORGABE_S, help="Sekunden je Statusabfrage")
    p_sch = sub.add_parser("schleife", help="Schleife um run.cmd (laeuft im Orca-Terminal)")
    p_sch.add_argument("--run-cmd", default=RUN_CMD_VORGABE, help="Runner-Startdatei")
    p_sch.add_argument("--pause", type=int, default=PAUSE_VORGABE_S, help="Pause zwischen Laeufen in s")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    # Ungueltige Werte sind ein Aufruf-Fehler: die Protokollzeile ist Pflicht, weil unter
    # pythonw.exe sys.stderr None ist und `_fehlerzeile()` dort nichts schreibt (W7a R1).
    if getattr(args, "pause", PAUSE_VORGABE_S) < 1:
        grund = "--pause muss mindestens 1 sein"
        _log("aufruf_fehler", befehl=args.befehl, grund=grund,
             wert="--pause=%s" % getattr(args, "pause", None))
        _fehlerzeile("FEHLER: %s\n" % grund)
        return 2
    if getattr(args, "wartezeit", WARTE_VORGABE_S) < 1 or getattr(args, "takt", TAKT_VORGABE_S) < 1:
        grund = "--wartezeit und --takt muessen mindestens 1 sein"
        _log("aufruf_fehler", befehl=args.befehl, grund=grund,
             wert="--wartezeit=%s, --takt=%s" % (getattr(args, "wartezeit", None),
                                                getattr(args, "takt", None)))
        _fehlerzeile("FEHLER: %s\n" % grund)
        return 2
    try:
        return {"anmelden": cmd_anmelden, "schleife": cmd_schleife}[args.befehl](args)
    except RunnerFehler as exc:
        if args.befehl == "anmelden":
            _log("anmelden_fehler", grund=str(exc))
        _fehlerzeile("FEHLER: %s\n" % exc)
        return 1
    except ValueError as exc:
        if args.befehl == "anmelden":
            _log("anmelden_fehler", grund=str(exc))
        _fehlerzeile("FEHLER: %s\n" % exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
