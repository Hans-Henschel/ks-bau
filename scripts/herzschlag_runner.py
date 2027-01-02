#!/usr/bin/env python3
"""SYS-WORKER-01 #3119 - Anmeldestart des Herzschlag-Dauerprozesses.

`anmelden` wird von docs/worker/herzschlag_anmeldung.task.xml bei Anmeldung und alle
5 Minuten unter pythonw.exe aufgerufen. Nach der Lastsperre: Orca oeffnen, auf die
Runtime warten, Terminal-Liste einmal lesen und den freigegebenen Dauerprozess
bei Bedarf im Terminal starten. Titel allein beweist keinen lebenden Prozess.

Protokoll: %LOCALAPPDATA%/ks-bau/herzschlag_runner.jsonl (ablage_zustand.py,
ausserhalb jedes Arbeitsbaums). Unter pythonw.exe kann stderr None sein; das
Protokoll bleibt die verlaessliche Fehlerspur. Orca-Hilfsprozesse sind verborgen,
der Dauerprozess erbt das Terminal mit python.exe statt pythonw.exe.

Test-Naehte: --orca-bin (Programmpfad oder JSON-Liste), KS_ABLAGE_ORDNER,
_jetzt/_warte (Zeit als Abhaengigkeit). Dateiname bleibt als Konsumentenvertrag.
"""
import argparse
import ctypes
import datetime
import json
import math
import ntpath
import re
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
# Wert: KS-Herzschlag-Dauer; Quelle: W9 Pipeline Dauer-Terminal-Titel;
# Folge: eigener Wiederanlauf des Dauerprozesses.
TITEL_DAUER = "KS-Herzschlag-Dauer"
# W9.8 (2): nur Python-Prozesse, lesbare Befehlszeile als Prozessbeleg.
# ENDE beweist die vollstaendige Antwort; Grenze bleibt PROZESS_SEKUNDEN (20 s).
PROZESS_FRAGE_DAUER = ("powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
    "$ErrorActionPreference='Stop'; Get-CimInstance Win32_Process | "
    "Where-Object { $_.Name -like 'python*' } | "
    "ForEach-Object { if ($null -eq $_.CommandLine) { 'UNLESBAR:' + $_.ProcessId } "
    "else { 'BEFEHL64:' + [Convert]::ToBase64String("
    "[Text.Encoding]::UTF8.GetBytes($_.CommandLine)) } }; 'ENDE'")
# Terminal-Ort ohne --worktree: der Hauptordner aus wurzeln.systemorte() (Plan W1: nicht ein
# Ticket-Ordner; dort wird nichts geschrieben); bei fehlendem Ordner endet `orca terminal create`
# laut.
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
# 0,5 s, weit unter ORCA_SEKUNDEN 60 und unter dem ExecutionTimeLimit der Aufgabe, PT10M alt, PT20M neu) ·
# Folge: ein haengendes PowerShell endet laut (keine Neuanlage, naechste 5-min-Wiederholung
# fragt neu), kein stilles Weiterlaufen.
PROZESS_SEKUNDEN = 20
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


def _dauer_prozess_laeuft():
    """W9.8: vollstaendige CIM-Antwort; kein PowerShell-Selbsttreffer."""
    import base64
    import binascii

    try:
        p = subprocess.run([*PROZESS_FRAGE_DAUER], capture_output=True, text=True,
                           encoding="ascii", errors="strict", stdin=subprocess.DEVNULL,
                           timeout=PROZESS_SEKUNDEN, **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        raise RunnerFehler("Dauer-Prozess-Abfrage ohne Antwort nach %d s"
                           % PROZESS_SEKUNDEN) from None
    except (OSError, UnicodeDecodeError) as exc:
        raise RunnerFehler("Dauer-Prozess-Abfrage scheitert: %s: %s"
                           % (type(exc).__name__, exc)) from None
    if p.returncode != 0:
        raise RunnerFehler("Dauer-Prozess-Abfrage endet mit %d: %s"
                           % (p.returncode, (p.stderr or p.stdout or "(keine Ausgabe)").strip()))
    zeilen = [z for z in (p.stdout or "").splitlines() if z.strip()]
    if (not zeilen or zeilen[-1] != "ENDE"
            or any(not (z.startswith("BEFEHL64:") or re.fullmatch(r"UNLESBAR:[0-9]+", z))
                   for z in zeilen[:-1])):
        raise RunnerFehler("Dauer-Prozess-Abfrage: Ausgabe unbrauchbar "
                           "(BEFEHL64:/UNLESBAR:<pid>/ENDE erwartet)")
    gefunden = False
    unlesbare_pids = []
    for zeile in zeilen[:-1]:
        if zeile.startswith("UNLESBAR:"):
            unlesbare_pids.append(int(zeile[len("UNLESBAR:"):]))
            continue
        try:
            befehl = base64.b64decode(zeile[len("BEFEHL64:"):], validate=True).decode(
                "utf-8", errors="replace").strip()
        except (binascii.Error, ValueError):
            raise RunnerFehler("Dauer-Prozess-Abfrage: kaputtes Base64") from None
        if not befehl:
            raise RunnerFehler("Dauer-Prozess-Abfrage: leere Befehlszeile")
        teile = [t.strip('"') for t in re.findall(r'"[^"\r\n]*"|\S+', befehl)]
        if not teile or not ntpath.basename(teile[0]).lower().startswith("python"):
            continue
        # Nur Interpreter-Schalter ohne Folgewert ueberspringen. -c/-m sind
        # kein Skript-Start und duerfen einen erwaehnten Dateinamen nicht zaehlen.
        index = 1
        while index < len(teile) and teile[index] in ("-B", "-u", "-O", "-OO", "-I", "-E", "-s", "-S"):
            index += 1
        if (index + 1 < len(teile)
                and ntpath.basename(teile[index]).lower() == "herzschlag_dauer.py"
                and teile[index + 1] in ("schleife", "lauf")):
            gefunden = True
    if unlesbare_pids:
        _log("anmelden_dauer_unlesbar", pids=unlesbare_pids)
    return gefunden


def _dauer_befehl(orca_bin, wurzel=None):
    """W9.8/W9.10: PowerShell-Literale fuer den Dauerprozess."""
    def quote(wert):
        return "'" + str(wert).replace("'", "''") + "'"
    env = "$env:KS_ORCA_BIN=%s; " % quote(orca_bin)
    if wurzel is not None:
        env += "$env:KS_WORKTREES_ROOT=%s; " % quote(wurzel)
    return env + "& %s -B %s schleife" % (
        quote(_schleifen_interpreter()), quote(Path(__file__).resolve().with_name("herzschlag_dauer.py")))


def _tote_terminals_schliessen(orca_bin, terminale, titel, nach_anlage=False):
    """Schliesst Terminals mit exakt diesem Titel, die getrennt sind (`connected` false).
    Ohne `nach_anlage` nur, wenn in `terminale` ein Terminal mit exakt diesem Titel verbunden
    und nicht verwaist ist; nach erfolgreicher Neuanlage (`nach_anlage=True`) genuegt diese.
    Ein verbundenes Terminal bleibt unangetastet, auch wenn es verwaist ist (W7a.3).
    Fehlende/nicht-boolesche Felder sind ein lauter Fehler wie in `_titel_vorhanden`. Ein
    gescheiterter Close und ein fehlendes/leeres Handle werden laut protokolliert und die
    Schleife geht weiter; Erfolg steht gesammelt als `anmelden_tote_terminals_geschlossen`
    (Titel, Anzahl, Handles) im Protokoll."""
    lebendes = False
    tot = []
    for t in terminale:
        if t.get("title") != titel:
            continue
        verbunden = t.get("connected")
        verwaist = t.get("orphaned")
        if not isinstance(verbunden, bool) or not isinstance(verwaist, bool):
            raise RunnerFehler("orca terminal list: Terminal %r ohne bool-Felder connected/orphaned"
                               % titel)
        if verbunden is True and verwaist is False:
            lebendes = True
        elif verbunden is False:
            tot.append(t)
    if not (nach_anlage or lebendes):
        return
    geschlossen = []
    for t in tot:
        handle = t.get("handle")
        if not isinstance(handle, str) or not handle:
            _log("anmelden_tote_terminals_schliessen_fehler", titel=titel, handle=handle,
                 grund="handle fehlt")
            _fehlerzeile("WARNUNG: Terminal %r (%r) nicht geschlossen: handle fehlt\n"
                         % (titel, handle))
            continue
        try:
            _orca(orca_bin, ["terminal", "close", "--terminal", handle])
        except RunnerFehler as exc:
            _log("anmelden_tote_terminals_schliessen_fehler", titel=titel, handle=handle,
                 grund=str(exc))
            _fehlerzeile("WARNUNG: Terminal %r (%s) nicht geschlossen: %s\n"
                         % (titel, handle, exc))
            continue
        geschlossen.append(handle)
    if geschlossen:
        _log("anmelden_tote_terminals_geschlossen", titel=titel, anzahl=len(geschlossen),
             handles=geschlossen)



def _dauer_zweig(args, terminale):
    """Freigabe zuerst; Titel allein beweist keinen laufenden Dauerprozess."""
    def melden(text):
        _log("anmelden_dauer_sperre_fehler", grund=text)
        _fehlerzeile("FEHLER: %s\n" % text)
    try:
        import herzschlag_dauer
    except ImportError as exc:
        melden("Dauer-Modul nicht importierbar; gesperrt: %s" % exc)
        gesperrt = True
    else:
        gesperrt = herzschlag_dauer.ist_gesperrt(melder=melden)
    if gesperrt:
        _log("anmelden_dauer_gesperrt")
        return
    treffer = [t for t in terminale if (t.get("title") or "").strip() == TITEL_DAUER]
    vorhanden = bool(treffer)
    lebendes = False
    for t in treffer:
        verbunden = t.get("connected")
        verwaist = t.get("orphaned")
        if not isinstance(verbunden, bool) or not isinstance(verwaist, bool):
            raise RunnerFehler("orca terminal list: Terminal %r ohne bool-Felder connected/orphaned"
                               % TITEL_DAUER)
        if verbunden and not verwaist:
            lebendes = True
    if vorhanden:
        if _dauer_prozess_laeuft():
            _log("anmelden_dauer_vorhanden", titel=TITEL_DAUER)
            if lebendes:
                _tote_terminals_schliessen(args.orca_bin, terminale, TITEL_DAUER)
            return
        _log("anmelden_dauer_verwaist", titel=TITEL_DAUER)
        _fehlerzeile("WARNUNG: anmelden_dauer_verwaist: %s ohne Dauerprozess; neues Terminal\n"
                     % TITEL_DAUER)
    worktree = args.worktree or _systemorte().hauptordner
    _orca_json(args.orca_bin, ["terminal", "create", "--worktree", "path:" + worktree,
                               "--title", TITEL_DAUER, "--shell", "powershell.exe",
                               "--command", _dauer_befehl(args.orca_bin, args.worktrees_wurzel),
                               "--keep-open", "--json"], "orca terminal create")
    _log("anmelden_dauer_angelegt", titel=TITEL_DAUER, worktree=worktree)
    _tote_terminals_schliessen(args.orca_bin, terminale, TITEL_DAUER, nach_anlage=True)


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
        with urllib.request.urlopen(adresse, timeout=HTTP_TIMEOUT_SEKUNDEN) as antwort:  # noqa: S310 - Fester lokaler Prometheus-Endpunkt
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
    """orca open, warten bis bereit, freigegebenen Dauerprozess wiederanlaufen lassen."""
    _log("anmelden_start", orca_bin=args.orca_bin)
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
    _dauer_zweig(args, terminale)
    return 0


class _ArgumentParser(argparse.ArgumentParser):
    """Auch Parse-Fehler unter pythonw.exe vor dem Exit nachvollziehbar machen."""

    def error(self, message):
        _log("aufruf_fehler", grund=message)
        _fehlerzeile(self.format_usage())
        _fehlerzeile("%s: error: %s\n" % (self.prog, message))
        self.exit(2)


def _nicht_leere_wurzel(wert):
    if not wert.strip():
        raise argparse.ArgumentTypeError("--worktrees-wurzel darf nicht leer sein")
    return wert


def _parser():
    # Unterparser erben diese Parser-Klasse und damit denselben Fehlerpfad.
    parser = _ArgumentParser(
        prog="herzschlag_runner.py",
        description="Anmeldestart des Herzschlag-Dauerprozesses #3119.")
    sub = parser.add_subparsers(dest="befehl", required=True)
    p_an = sub.add_parser("anmelden", help="orca open, auf Bereitschaft warten, Terminal anlegen")
    p_an.add_argument("--orca-bin", required=True,
                      help="Pfad zum orca-Programm (die Anmelde-Aufgabe laeuft ausserhalb Orcas)")
    p_an.add_argument("--worktree", default=None, help="Ort des Terminals (Vorgabe: Hauptordner)")
    p_an.add_argument("--worktrees-wurzel", default=None, type=_nicht_leere_wurzel,
                      help="KS_WORKTREES_ROOT im Dauer-Terminal (Pfad auf dessen Rechner)")
    p_an.add_argument("--wartezeit", type=int, default=WARTE_VORGABE_S,
                      help="Sekunden bis orca bereit sein muss (Vorgabe %d)" % WARTE_VORGABE_S)
    p_an.add_argument("--takt", type=int, default=TAKT_VORGABE_S, help="Sekunden je Statusabfrage")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    # Ungueltige Werte sind ein Aufruf-Fehler: die Protokollzeile ist Pflicht, weil unter
    # pythonw.exe sys.stderr None ist und `_fehlerzeile()` dort nichts schreibt (W7a R1).
    if getattr(args, "wartezeit", WARTE_VORGABE_S) < 1 or getattr(args, "takt", TAKT_VORGABE_S) < 1:
        grund = "--wartezeit und --takt muessen mindestens 1 sein"
        _log("aufruf_fehler", befehl=args.befehl, grund=grund,
             wert="--wartezeit=%s, --takt=%s" % (getattr(args, "wartezeit", None),
                                                getattr(args, "takt", None)))
        _fehlerzeile("FEHLER: %s\n" % grund)
        return 2
    try:
        return cmd_anmelden(args)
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
