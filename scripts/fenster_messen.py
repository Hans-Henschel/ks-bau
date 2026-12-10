#!/usr/bin/env python3
"""SYS-FENSTER-01 E1 - Fenster-Zaehler: zaehlt neue sichtbare Konsolenfenster und ordnet sie einem Prozess zu.

Nur Windows. Faenger: `SetWinEventHook` (ctypes, Vorlage win32-window-monitor 0.3.3, Methode A2 aus
Bauplan `SYS-GRAPH-PLANPHASE-01_W-FENSTER` (#2022)) auf EVENT_OBJECT_CREATE/SHOW, gefiltert
auf die Klassen ConsoleWindowClass, CASCADIA_HOSTING_WINDOW_CLASS, PseudoConsoleWindow. Ahnenkette und
Befehlszeile ueber psutil, Fensterklasse ueber win32gui.GetClassName. Ergaenzung: `Get-Process ...` vor und nach.

Modi (genau einer):
  Ziel          --test <datei::test> | --probe kind|enkel | --synth [--schutz-aus]    --wurzel ohne|versteckt
                Nimmt als Ziel nur EINEN pytest-Node oder ein kleines python-c-Probekommando. Eine ganze Datei
                nur, wenn `_runtime/2270_fenster/einzel_ok.json` fuer genau diese Datei einen Einzel-Lauf mit
                0 Fenstern der Klassen repo/unzugeordnet fuehrt. Ab SCHWELLE (3) solcher Fenster endet der Zielbaum
                (taskkill /T /F) und der Lauf meldet "abgebrochen: Schwelle".
  mitlaufen     --mitlaufen --dauer-min N   kein Ziel, keine Schwelle, nur zaehlen und berichten.

Klassen je Fenster (Prozess-Kette, sofort beim Ereignis gelesen): hook (Claude Code, nicht unser Code) · repo ·
unzugeordnet (zaehlt gegen uns). Ausgabe: JSON unter _runtime/2270_fenster/ (nicht in Git). Exit 0 = 0 Fenster
der Klassen repo/unzugeordnet, 1 = mehr oder abgebrochen, 2 = Aufruf/Sperre.
Eigene Starts des Treibers tragen CREATE_NO_WINDOW; die Wurzel `ohne` traegt DETACHED_PROCESS (Absicht: keine
Konsole, wie ein Aufrufer ohne Fenster) - Commit-Ausnahme `Fenster-sichtbar` noetig, die Zeile oeffnet kein Fenster.
"""
import argparse
import ctypes
import hashlib
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from start_hilfe import verborgen_kwargs  # noqa: E402
import wurzeln  # noqa: E402  (der EINE Wegwerf-Ort: `_runtime/` am Wurzel-Ordner)

REPO = Path(__file__).resolve().parent.parent
AUSGABE = wurzeln.runtime_pfad(REPO, "2270_fenster")
EINZEL_OK = AUSGABE / "einzel_ok.json"

# Fang-Klassen · Quelle Ziel-Karte SYS-FENSTER-01 "Woran gemessen"
FANG_KLASSEN = ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow")
# Abbruch-Schwelle ab 3 Fenstern (>= 3) · Quelle ⚠ BAUCH, Schadensbeleg Hans' Halt nach ~92 Fenstern
# (Issue #2270) · Konsequenz: ein Lauf kann bis zu 3 Fenster zeigen, bevor er endet; gilt nur im Modus Ziel.
SCHWELLE = 3
# Nachlauf nach Prozessende: 5 s · Quelle ⚠ BAUCH · Konsequenz: spaete Fenster koennten verpasst werden
# (die Negativ-Kontrolle K1 belegt die Faengerwirkung).
NACHLAUF_S = 5.0
# Abfrage-Takt der Warteschleife (kein Zeitlimit des Ziels: Treiber wartet auf Prozessende, Regel
# "Lebenszeichen vor Stoppuhr"; Abbruch nur ueber SCHWELLE). Wert 0,2 s: ⚠ BAUCH, eigene Wahl, keine Messung;
# Konsequenz: Prozessende und die Nachfahren-Liste (nur Bericht) werden bis zu 0,2 s spaeter gesehen;
# die Schwelle haengt NICHT daran (sie greift im Ereignis-Pfad).
TAKT_S = 0.2

EVENT_OBJECT_CREATE = 0x8000
EVENT_OBJECT_DESTROY = 0x8001
EVENT_OBJECT_SHOW = 0x8002
WINEVENT_OUTOFCONTEXT = 0x0000
OBJID_WINDOW = 0
CHILDID_SELF = 0
WM_QUIT = 0x0012

KLASSEN = ("hook", "repo", "unzugeordnet")

# Zeitfenster der Job-Prozess-Zuordnung: 2 s VOR dem Fenster-Ereignis · Wert ⚠ BAUCH · Quelle K1-Lauf 2026-11-17
# (Probe-Fenster gehoerte WindowsTerminal.exe, Besitzer nicht im Job; conhost/cmd des Jobs lagen davor) · Konsequenz:
# zu eng -> Fenster bleibt unzugeordnet (zaehlt gegen uns), zu weit -> Fremdfenster als repo; die K-Proben messen das.
ZUORDNUNG_FENSTER_S = 2.0
# Konsolen-Programme, deren Start im Job ein Fenster der Fang-Klassen erklaert (kleingeschrieben).
KONSOLEN_NAMEN = ("conhost.exe", "openconsole.exe", "cmd.exe", "powershell.exe", "pwsh.exe")


# ------------------------------------------------------------------ reine Auswerte-Logik (ohne Prozessstart)

def _norm(text):
    return str(text).replace("\\", "/").lower()


def repo_marker(repo=REPO):
    """Marker der Klasse `repo`: Repo-Pfade (Worktree und Hauptordner) und feste Stichworte."""
    pfade = [_norm(repo)]
    eltern = repo.parent
    if eltern.name.endswith(".worktrees"):
        pfade.append(_norm(eltern))
        pfade.append(_norm(eltern.with_name(eltern.name[: -len(".worktrees")])))
    return tuple(pfade) + ("pytest", "graph_starter", wurzeln.RUNTIME_ORDNER + "/")


# Zeichen, die einen Pfad in einer Befehlszeile beenden (Trenner, Shell-Operatoren, Anfuehrung, Klammer, Zeilenumbruch).
PFADENDE = "/ \t\r\n\"';&|,):<>"


def _marker_in(marker, zeile):
    """Marker in normalisierter Zeile. Pfad-Marker (enthalten `/`, enden nicht auf `/`) brauchen eine Pfadgrenze:
    danach ein Zeichen aus PFADENDE oder Zeilenende - sonst traefe `.../bau_system` auch `.../Bau_System.fremd`."""
    if "/" not in marker or marker.endswith("/"):
        return marker in zeile
    start = zeile.find(marker)
    while start >= 0:
        ende = start + len(marker)
        if ende == len(zeile) or zeile[ende] in PFADENDE:
            return True
        start = zeile.find(marker, start + 1)
    return False


def ordne_zu(kette, marker):
    """Klasse eines Fensters aus seiner Kette (Besitzer zuerst, dann Vorfahren; je Eintrag `name`, `cmdline`).

    hook: ein Vorfahr ist claude.exe UND eine Befehlszeile der Kette enthaelt `scripts/hooks` oder `.claude/`;
    repo: eine Befehlszeile der Kette enthaelt einen Repo-Marker; sonst (auch leere/abgerissene Kette): unzugeordnet.
    """
    if not kette:
        return "unzugeordnet"
    zeilen = [_norm(" ".join(e.get("cmdline") or [])) for e in kette]
    ist_claude = any(_norm(e.get("name") or "").startswith("claude") for e in kette)
    if ist_claude and any("scripts/hooks" in z or ".claude/" in z for z in zeilen):
        return "hook"
    if any(_marker_in(m, z) for z in zeilen for m in marker):
        return "repo"
    return "unzugeordnet"


def zaehlt_ereignis(ereignis):
    """Nur CREATE und SHOW zaehlen; der Hook-Bereich CREATE..SHOW enthaelt auch DESTROY (0x8001), das ein
    schliessendes Fremdfenster als 'neu' erscheinen liesse."""
    return ereignis in (EVENT_OBJECT_CREATE, EVENT_OBJECT_SHOW)


def ist_fensterereignis(hwnd, objekt, kind):
    """Nur Ereignisse des Fensters selbst: hwnd != 0, idObject == OBJID_WINDOW, idChild == CHILDID_SELF.
    Alles andere (Caret, Cursor, Client-Objekte, Kind-Elemente) ist kein Fenster-Ereignis und wird verworfen."""
    return bool(hwnd) and objekt == OBJID_WINDOW and kind == CHILDID_SELF


class Startbuch:
    """Starts von Job-Prozessen (pid, name, create_time in Epochensekunden); thread-sicher."""

    def __init__(self):
        self._lock = threading.Lock()
        self._eintraege = {}

    def erfassen(self, pid, name, create_time, cmdline="?"):
        with self._lock:
            self._eintraege[(pid, create_time)] = ((name or "").lower(), cmdline)

    def start_vor(self, zeit, fenster_s=ZUORDNUNG_FENSTER_S, nur_konsolen=False):
        """Gibt es einen Job-Prozess-Start in [zeit - fenster_s, zeit]? (`nur_konsolen`: nur Konsolen-Programme)"""
        with self._lock:
            return any(zeit - fenster_s <= ct <= zeit and (not nur_konsolen or n in KONSOLEN_NAMEN)
                       for (_pid, ct), (n, _cmd) in self._eintraege.items())

    def kuerzlich(self, zeit, anzahl=5):
        """Die juengsten `anzahl` Job-Prozesse mit Start <= `zeit` (Diagnose, zum Ereigniszeitpunkt bestimmt),
        je {pid, name, cmdline, start}; neuester zuerst."""
        with self._lock:
            liste = [{"pid": pid, "name": n, "cmdline": cmd, "start": ct}
                     for (pid, ct), (n, cmd) in self._eintraege.items() if ct <= zeit]
        liste.sort(key=lambda x: x["start"], reverse=True)
        return liste[:anzahl]


def job_zuordnung(zuordnung, klasse, zeit, startbuch):
    """Besitzer nicht im Job (WindowsTerminal bei defterm): Fenster der Fang-Klassen mit unzugeordneter Kette gelten
    als `repo`, wenn ein Job-Konsolenprozess innerhalb ZUORDNUNG_FENSTER_S vor dem Ereignis gestartet ist.
    Sonst bleibt die bisherige Klassifizierung (hook und repo werden nie veraendert)."""
    if (zuordnung == "unzugeordnet" and klasse in FANG_KLASSEN and startbuch is not None
            and startbuch.start_vor(zeit, nur_konsolen=True)):
        return "repo"
    return zuordnung


def beachtet_ereignis(ereignis):
    """Der Rueckruf wertet CREATE/SHOW (zaehlen) und DESTROY (nur: hwnd vergessen, zaehlt selbst nie)."""
    return zaehlt_ereignis(ereignis) or ereignis == EVENT_OBJECT_DESTROY


def schwelle_zaehlt(klasse, im_job):
    """Ist das Fenster ein Kandidat fuer die Schwelle? Klasse der Fang-Klassen: ja (gezaehlt wird es erst, wenn es
    sichtbar ist, siehe `Ereignisfilter.verarbeite`; Plan Z. 125/201 "ab 3 neuen sichtbaren Fenstern"). Klasse nicht lesbar (Fenster schon
    weg, `klasse is None`): nur wenn der Besitzer-Prozess zu unserem Job gehoert (fail-closed, sichere Richtung)."""
    if klasse is None:
        return bool(im_job)
    return klasse in FANG_KLASSEN


def ketten_stufe(q_ein, q_aus, kette_von):
    """Eine Stufe der Pipeline: nimmt Eintraege aus `q_ein`, ergaenzt `kette = kette_von(pid)` (leer bei pid 0)
    und legt sie in `q_aus`; `None` beendet die Stufe und wird weitergereicht. Lesefehler gehoeren in `kette_von`
    (dort -> leere Kette -> unzugeordnet)."""
    while True:
        e = q_ein.get()
        if e is None:
            q_aus.put(None)
            return
        e["kette"] = kette_von(e["pid"]) if e["pid"] else []
        q_aus.put(e)


class Ereignisfilter:
    """Zaehlregel je Fenster-Handle (Audit 13/14): Ein Fenster zaehlt einmal (gemeinsame Menge `gezaehlt` fuer lesbare
    und unlesbare Fenster), wenn es bei CREATE schon sichtbar ist oder ein SHOW-Ereignis bekommt (SHOW gilt als
    sichtbar). Ein nur per CREATE gesehenes, unsichtbares Fenster zaehlt nicht, steht aber mit `gezaehlt: false` in
    `schwelle_ereignisse`. Bericht (`gemeldet`): bei sichtbarem CREATE oder bei SHOW, je Handle einmal. Nicht lesbare
    Fenster ausserhalb des Jobs (auch mit bekannter Fremd-PID): ohne SHOW `unlesbar_nie_gezeigt`, mit SHOW
    `unklassifizierbar` (zaehlt); nichts wird still verworfen."""

    def __init__(self):
        self.gesehen = set()
        self.gemeldet = set()
        self.unlesbar_offen = set()         # unlesbare CREATE-Handles, auf deren SHOW noch gewartet wird
        self.unlesbar_nie_gezeigt = 0       # unlesbares CREATE ohne SHOW: nur Bericht, kein Schwellen-Beitrag
        self.gezaehlt = set()               # Handles, die schon gegen die Schwelle zaehlen (lesbar UND unlesbar, hoechstens einmal je Fenster)
        self.unklassifizierbar = 0          # Zaehler je CREATE/SHOW-Ereignis (keine Handle-Menge: Handles werden wiederverwendet)
        self.anzahl = 0
        self.schwelle_ereignisse = []       # jedes Ereignis, das die Schwellenzahl erhoeht hat (Bericht, Wurzel-Fix E1-Nachbesserung)
        self.letzter_eintrag = None         # Eintrag des letzten verarbeite()-Aufrufs, sonst None (Faenger ergaenzt Kette/Klasse)

    def _gezaehlt(self, art, hwnd, klasse, pid, ereignis, zeit, gezaehlt=True):
        e = {"gezaehlt": gezaehlt, "zeit": zeit, "ereignis": "CREATE" if ereignis == EVENT_OBJECT_CREATE else "SHOW", "hwnd": int(hwnd),
             "fensterklasse": klasse or "unlesbar", "pid": pid, "art": art}
        self.schwelle_ereignisse.append(e)
        self.letzter_eintrag = e

    def verarbeite(self, hwnd, klasse, im_job, sichtbar, pid, ereignis, job_start_kuerzlich=None, zeit=None):
        """-> (Zahl gezaehlter Fenster fuer die Schwelle, ob jetzt zu berichten ist)

        Zaehlregel (Plan Z. 125/201 "ab 3 neuen sichtbaren Fenstern"; Audit 13): Ein Fenster zaehlt, wenn es ein
        SHOW-Ereignis bekommt (SHOW gilt als "war sichtbar", unabhaengig von der Sichtbarkeit beim Rueckruf, denn der
        Rueckruf laeuft asynchron) oder bei CREATE schon sichtbar ist. Ein nur per CREATE gesehenes, unsichtbares
        Fenster (typisch: Konsole eines CREATE_NO_WINDOW-Prozesses) zaehlt nicht, bleibt aber mit `gezaehlt: false`
        in `schwelle_ereignisse`. Eine gemeinsame Menge `gezaehlt` fuer lesbare und unlesbare Fenster: jedes hwnd
        zaehlt hoechstens einmal, bis DESTROY oder ein neues CREATE desselben hwnd.

        `unklassifizierbar`: Klasse unlesbar UND Besitzer-PID 0 (das Fenster war beim Rueckruf schon zerstoert) UND
        SHOW-Ereignis. Solche Fenster zaehlen immer gegen die Schwelle und machen das Ergebnis 'nicht entscheidbar'
        (`gesamt_exit` != 0, keine Freigabe): ein gezeigtes, nicht zuordenbares Fenster darf nie gruen machen.
        Ein unlesbares CREATE ohne SHOW zaehlt nicht, sondern nur in `unlesbar_nie_gezeigt` (nie still verworfen).
        Grund (Microsoft-Doku SetWinEventHook, Abruf 2026-11-16): WinEvent-Hooks liefern Ereignisse out-of-context
        asynchron, ein zerstoertes Fenster ist nicht mehr klassifizierbar; ein 100-%-Fang ist so nicht erreichbar.

        Klasse unlesbar, Besitzer-PID bekannt und im Job: zaehlt fail-closed bei CREATE und SHOW (einmal je Handle).
        Klasse unlesbar, Besitzer-PID bekannt, aber ausserhalb des Jobs (Audit 14): wie PID 0 behandelt (ohne SHOW
        `unlesbar_nie_gezeigt`, mit SHOW `unklassifizierbar`).

        `job_start_kuerzlich` ist ohne Wirkung (nur Aufruf-Kompatibilitaet; die fruehere Kategorie
        `unklassifizierbar_fremd` entfaellt, Audit 13)."""
        self.letzter_eintrag = None
        zeit = time.time() if zeit is None else zeit
        if ereignis == EVENT_OBJECT_DESTROY:
            self.gesehen.discard(hwnd)
            self.gemeldet.discard(hwnd)
            self.gezaehlt.discard(hwnd)
            self.unlesbar_offen.discard(hwnd)       # ohne SHOW zerstoert: bleibt in `unlesbar_nie_gezeigt`
            return self.anzahl + self.unklassifizierbar, False
        if ereignis == EVENT_OBJECT_CREATE:
            self.gezaehlt.discard(hwnd)             # Handle-Wiederverwendung: ein neues Fenster
        if klasse is None and not (pid and im_job):     # unlesbar, Besitzer unbekannt oder nicht im Job: nie still verwerfen
            if ereignis == EVENT_OBJECT_CREATE:
                self.unlesbar_offen.add(hwnd)
                self.unlesbar_nie_gezeigt += 1
                self._gezaehlt("unklassifizierbar", hwnd, klasse, pid, ereignis, zeit, gezaehlt=False)
            elif hwnd not in self.gezaehlt:
                self._offen_schliessen(hwnd)
                self.gezaehlt.add(hwnd)
                self._gezaehlt("unklassifizierbar", hwnd, klasse, pid, ereignis, zeit)
                self.unklassifizierbar += 1
            return self.anzahl + self.unklassifizierbar, False
        if not schwelle_zaehlt(klasse, im_job):
            return self.anzahl + self.unklassifizierbar, False
        neu = ereignis == EVENT_OBJECT_CREATE or hwnd not in self.gesehen
        zaehlt = (sichtbar or klasse is None or ereignis == EVENT_OBJECT_SHOW) and hwnd not in self.gezaehlt
        if zaehlt:
            self._offen_schliessen(hwnd)
            self.gezaehlt.add(hwnd)
            self.anzahl += 1
        if neu or zaehlt:                   # unsichtbar gebliebene Fenster: Eintrag mit gezaehlt=False
            self._gezaehlt("fenster", hwnd, klasse, pid, ereignis, zeit, gezaehlt=zaehlt)
        self.gesehen.add(hwnd)
        if ereignis == EVENT_OBJECT_CREATE:
            self.gemeldet.discard(hwnd)
        berichten = (sichtbar or klasse is None or ereignis == EVENT_OBJECT_SHOW) and hwnd not in self.gemeldet
        if berichten:
            self.gemeldet.add(hwnd)
        return self.anzahl + self.unklassifizierbar, berichten

    def _offen_schliessen(self, hwnd):
        """Ein unlesbares CREATE-Handle hat jetzt sein SHOW (oder wurde sonst gezaehlt): nicht mehr 'nie gezeigt'."""
        if hwnd in self.unlesbar_offen:
            self.unlesbar_offen.discard(hwnd)
            self.unlesbar_nie_gezeigt -= 1


def neue_fenster(ereignisse, bekannt=()):
    """Ereignisse -> eindeutige neue sichtbare Fenster der Fang-Klassen (je Fenster-Handle einmal)."""
    gesehen = set(bekannt)
    erg = []
    for e in ereignisse:
        if e.get("klasse") not in FANG_KLASSEN or not e.get("sichtbar"):
            continue
        if e["hwnd"] in gesehen:
            continue
        gesehen.add(e["hwnd"])
        erg.append(e)
    return erg


def zaehle(fenster):
    """Zahlen je Klasse."""
    z = {k: 0 for k in KLASSEN}
    for f in fenster:
        z[f["zuordnung"]] += 1
    return z


def gegen_uns(zahlen):
    """Fenster, die gegen uns zaehlen: repo + unzugeordnet (hook wird nur berichtet)."""
    return zahlen["repo"] + zahlen["unzugeordnet"]


def schwelle_erreicht(zahlen, schwelle=SCHWELLE):
    return gegen_uns(zahlen) >= schwelle


def ziel_art(test=None, probe=None, synth=False):
    """Art des Ziels: 'knoten' (ein pytest-Node), 'probe' (python -c), 'synth', 'datei' (Datei/mehrere)."""
    if sum(bool(x) for x in (test, probe, synth)) != 1:
        raise ValueError("genau ein Ziel: --test, --probe oder --synth")
    if probe:
        return "probe"
    if synth:
        return "synth"
    teile = test if isinstance(test, list) else [test]
    if len(teile) == 1 and teile[0].count("::") >= 1 and " " not in teile[0].strip():
        return "knoten"
    return "datei"


def gesammelte_items(ausgabe):
    """Zahl der Test-Items aus `pytest --collect-only -q` (Zeilen `pfad::name`)."""
    return sum(1 for z in ausgabe.splitlines() if "::" in z and not z.startswith((" ", "=", "-")))


def einzeltest_pruefen(auswahl, laufen):
    """(ok, meldung): die Auswahl muss genau EINEN Testfall bezeichnen. `laufen(argv) -> (exitcode, text)`
    startet den Sammellauf `pytest --collect-only -q <auswahl>` (im Treiber: im Job-Objekt, unter dem Faenger).
    `datei::Klasse` oder ein parametrisierter Test sammelt mehrere Items und wird abgewiesen."""
    rc, text = laufen([sys.executable, "-m", "pytest", "--collect-only", "-q", auswahl])
    n = gesammelte_items(text)
    if n != 1:
        return False, f"{auswahl} bezeichnet {n} Testfaelle, nicht genau einen (collect-only Exit {rc})"
    return True, ""


def datei_von(ziel):
    return _norm(ziel.split("::", 1)[0])


def datei_hash(datei, wurzel=None):
    """sha256 der Testdatei zum Laufzeitpunkt (Freigabe gilt nur fuer genau diesen Stand)."""
    return hashlib.sha256(((wurzel or REPO) / datei).read_bytes()).hexdigest()


def sperre_pruefen(test, einzel_ok, hash_von):
    """Sperre des Modus Ziel: (ok, meldung). Ganze Datei/mehrere nur mit Einzel-Freigabe je Datei, und nur
    solange der sha256 der Datei (`hash_von(datei)`) dem bei der Freigabe gespeicherten entspricht."""
    teile = test if isinstance(test, list) else [test]
    if ziel_art(test=teile) == "knoten":
        return True, ""
    for t in teile:
        d = datei_von(t)
        eintrag = einzel_ok.get(d)
        if not eintrag or eintrag.get("repo", 1) != 0 or eintrag.get("unzugeordnet", 1) != 0:
            return False, f"Freigabe für {d} fehlt: erst ein Einzeltest aus dieser Datei"
        if eintrag.get("sha256") != hash_von(d):
            return False, f"Freigabe für {d} veraltet: Datei hat sich seit dem Einzeltest geaendert"
    return True, ""


def einzel_ok_lesen(pfad=EINZEL_OK):
    if not Path(pfad).exists():
        return {}
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


def gesamt_exit(zahlen, abgebrochen, ziel_exit, unklassifizierbar):
    """Gesamtergebnis: 0 nur bei 0 Fenstern repo/unzugeordnet, ohne Schwellen-Abbruch, Ziel-Exit 0 UND
    `unklassifizierbar == 0` (sonst 'nicht entscheidbar', Exit != 0)."""
    ok = gegen_uns(zahlen) == 0 and not abgebrochen and ziel_exit == 0 and unklassifizierbar == 0
    return 0 if ok else 1


def freigabe_entfernen(ziel, pfad=EINZEL_OK):
    """Zu Beginn jedes Einzeltest-Laufs: die alte Freigabe dieser Datei weg; nur ein gruener Lauf schreibt neu."""
    daten = einzel_ok_lesen(pfad)
    if daten.pop(datei_von(ziel), None) is not None:
        Path(pfad).write_text(json.dumps(daten, indent=1, ensure_ascii=False), encoding="utf-8")


def einzel_ok_vermerken(ziel, zahlen, ziel_exit, unklassifizierbar, sha256, pfad=EINZEL_OK):
    """Schreibt die Freigabe fuer die Datei des Einzeltests (nur bei Ziel-Exit 0, 0 Fenstern repo/unzugeordnet
    UND 0 unklassifizierbaren Ereignissen)."""
    if ziel_exit != 0 or gegen_uns(zahlen) != 0 or unklassifizierbar != 0:
        return False
    daten = einzel_ok_lesen(pfad)
    daten[datei_von(ziel)] = {"repo": zahlen["repo"], "unzugeordnet": zahlen["unzugeordnet"],
                              "test": ziel, "sha256": sha256, "zeit": time.strftime("%Y-%m-%dT%H:%M:%S")}
    Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    Path(pfad).write_text(json.dumps(daten, indent=1, ensure_ascii=False), encoding="utf-8")
    return True


# ------------------------------------------------------------------ Faenger (Windows)

class Faenger:
    """SetWinEventHook-Faenger im eigenen Thread mit Nachrichtenschleife (out-of-context-Ereignisse)."""

    def __init__(self, marker, bei_schwelle=None, im_job=None, startbuch=None):
        import ctypes
        import psutil
        import pywintypes
        import win32gui
        from ctypes import wintypes
        self._ct, self._ps, self._wg, self._wt = ctypes, psutil, win32gui, wintypes
        self._fenster_fehler = pywintypes.error
        self._im_job = im_job
        self._startbuch = startbuch
        self._filter = Ereignisfilter()
        self._queue_a = queue.Queue()      # Rueckruf -> Ketten-Thread
        self._queue_b = queue.Queue()      # Ketten-Thread -> Arbeiter (Klassifizierung)
        self._ketten_thread = None
        self._worker = None
        self.marker = marker
        self._bei_schwelle = bei_schwelle
        self._schwelle_gemeldet = False
        self.fenster = []
        self._lock = threading.Lock()
        self._thread = None
        self._tid = None
        self._bereit = threading.Event()
        self._fehler = None

    def _kette(self, pid):
        ps = self._ps
        try:
            proc = ps.Process(pid)
            prozesse = [proc] + proc.parents()
        except ps.Error:
            return []                       # Prozess schon weg: Kette abgerissen -> unzugeordnet (zaehlt gegen uns)
        kette = []
        for p in prozesse:
            try:
                kette.append({"pid": p.pid, "name": p.name(), "cmdline": p.cmdline()})
            except ps.Error:
                kette.append({"pid": p.pid, "name": "?", "cmdline": []})
        return kette

    def _kuerzlich(self):
        """Die fuenf juengsten Prozesse (Diagnose fuer E4(c); geht NICHT in die Klasse ein)."""
        ps = self._ps
        liste = []
        for p in ps.process_iter(["pid", "name", "cmdline", "create_time"]):
            i = p.info
            liste.append({"pid": i["pid"], "name": i["name"], "cmdline": i["cmdline"] or [],
                          "start": i["create_time"] or 0})
        liste.sort(key=lambda x: x["start"], reverse=True)
        return liste[:5]

    def _ereignis(self, hwnd, ereignis):
        """Rueckruf im Hook-Thread: NUR billige Schritte (Besitzer-PID, Klasse, Job-Zugehoerigkeit, Sichtbarkeit,
        Schwellen-Zaehlung, ggf. Abbruch), dann Eintrag in die Queue. Jedes passende neue Fenster zaehlt fuer die
        Schwelle, bevor es klassifiziert ist, auch sofort wieder geschlossene und Fenster der Klasse hook (sichere
        Richtung: lieber zu frueh abbrechen). Grenze: Reaktionszeit Rueckruf -> TerminateJobObject (⚠ BAUCH,
        Messschritt K-Probe); Fenster, die in dieser Zeit entstehen, entkommen."""
        if ereignis == EVENT_OBJECT_DESTROY:    # Fenster ist weg: nur das Handle vergessen, keine Abfragen
            with self._lock:
                self._filter.verarbeite(hwnd, None, False, False, 0, ereignis, False)
            return
        ct = self._ct
        pid = self._wt.DWORD(0)
        ct.windll.user32.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        try:
            klasse = self._wg.GetClassName(hwnd)
        except self._fenster_fehler:
            klasse = None                   # Fenster schon weg; zaehlt nur, wenn der Besitzer in unserem Job war
        im_job = bool(self._im_job and pid.value and self._im_job(pid.value)) if klasse is None else False
        sichtbar = bool(ct.windll.user32.IsWindowVisible(hwnd))
        lebte = klasse is not None          # GetClassName gelang: das Fenster existierte beim Rueckruf
        jetzt = time.time()
        with self._lock:
            roh, berichten = self._filter.verarbeite(
                hwnd, klasse, im_job, sichtbar, pid.value, ereignis,
                None, jetzt)
            eintrag = self._filter.letzter_eintrag
            if eintrag is not None:
                eintrag["lebte_beim_rueckruf"] = lebte
                eintrag["sichtbar"] = sichtbar
        if self._bei_schwelle and not self._schwelle_gemeldet and roh >= SCHWELLE:
            self._schwelle_gemeldet = True
            self._bei_schwelle()
        if berichten or eintrag is not None:
            # Keine psutil-Abfrage im Rueckruf: die Schwelle wartet nie auf psutil. Der Ketten-Thread liest
            # Queue A sofort und sichert die Kette UNMITTELBAR nach dem Ereignis (nicht im selben Atemzug;
            # ein Elternprozess, der in dieser kurzen Zeit stirbt, fehlt -> leere Kette -> unzugeordnet).
            self._queue_a.put({"zeit": time.time(), "hwnd": int(hwnd), "pid": pid.value, "klasse": klasse,
                               "ereignis": ereignis, "sichtbar": sichtbar, "berichten": berichten,
                               "schwelle_eintrag": eintrag,
                               "kuerzlich": self._startbuch.kuerzlich(jetzt) if self._startbuch else None,
                               "kuerzlich_quelle": "ereignis" if self._startbuch else None})

    def _ketten(self):
        """Eigener Thread: liest Queue A sofort (ohne auf die Klassifizierung zu warten), sichert die psutil-Kette
        und reicht an Queue B weiter."""
        ketten_stufe(self._queue_a, self._queue_b, self._kette)

    def _arbeiter(self):
        """Eigener Thread: Klassifizierung und Bericht aus Queue B (Kette liegt schon bei); Ende bei None."""
        while True:
            e = self._queue_b.get()
            if e is None:
                return
            try:
                e["zuordnung"] = job_zuordnung(ordne_zu(e["kette"], self.marker), e["klasse"], e["zeit"],
                                               self._startbuch)    # nicht zuordenbar -> unzugeordnet
                eintrag = e.pop("schwelle_eintrag", None)
                if e.get("berichten") and e.get("kuerzlich") is None:
                    e["kuerzlich"] = self._kuerzlich()  # ohne Startbuch (Modus mitlaufen): alle Prozesse, beim Abarbeiten
                    e["kuerzlich_quelle"] = "arbeiter"  # Zeitpunkt der Abarbeitung, nicht des Ereignisses
                if eintrag is not None:         # Schwellen-Ereignis: Kette, Name, Klasse wie bei Fenstern bestimmt
                    kette = e["kette"]
                    eintrag["kette"] = kette
                    eintrag["prozessname"] = kette[0]["name"] if kette else None
                    eintrag["kuerzlich"] = e.get("kuerzlich")
                    eintrag["kuerzlich_quelle"] = e.get("kuerzlich_quelle")
                    eintrag["klasse"] = ("unklassifizierbar" if eintrag["art"] == "unklassifizierbar"
                                         else e["zuordnung"])
                if e.pop("berichten", False):
                    with self._lock:
                        self.fenster.append(e)
            except Exception as exc:        # Arbeiter darf nicht enden, Fehler wird bei stop() gemeldet
                self._fehler = self._fehler or exc

    def _lauf(self):
        ct, wt = self._ct, self._wt
        user32 = ct.windll.user32
        proc_typ = ct.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
        user32.SetWinEventHook.argtypes = [wt.DWORD, wt.DWORD, wt.HMODULE, proc_typ, wt.DWORD, wt.DWORD, wt.DWORD]
        user32.SetWinEventHook.restype = wt.HANDLE
        user32.UnhookWinEvent.argtypes = [wt.HANDLE]

        def rueck(_hook, ereignis, hwnd, objekt, kind, _thread, _zeit):
            if ist_fensterereignis(hwnd, objekt, kind) and beachtet_ereignis(ereignis):
                try:
                    self._ereignis(hwnd, ereignis)
                except Exception as exc:    # Rueckruf darf den Hook-Thread nie beenden; Fehler wird gemeldet
                    self._fehler = exc

        self._rueck = proc_typ(rueck)       # Referenz halten (sonst sammelt der GC den Rueckruf ein)
        hook = user32.SetWinEventHook(EVENT_OBJECT_CREATE, EVENT_OBJECT_SHOW, None, self._rueck, 0, 0,
                                      WINEVENT_OUTOFCONTEXT)
        self._tid = ct.windll.kernel32.GetCurrentThreadId()
        if not hook:
            self._fehler = RuntimeError("SetWinEventHook lieferte 0")
            self._bereit.set()
            return
        self._bereit.set()
        msg = wt.MSG()
        while user32.GetMessageW(ct.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ct.byref(msg))
            user32.DispatchMessageW(ct.byref(msg))
        user32.UnhookWinEvent(hook)

    def start(self):
        self._thread = threading.Thread(target=self._lauf, daemon=True)
        self._thread.start()
        self._ketten_thread = threading.Thread(target=self._ketten, daemon=True)
        self._ketten_thread.start()
        self._worker = threading.Thread(target=self._arbeiter, daemon=True)
        self._worker.start()
        self._bereit.wait()
        if self._fehler:
            raise self._fehler

    def stop(self):
        if self._tid:
            self._ct.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join()
        self._queue_a.put(None)             # beide Queues leerarbeiten, dann beenden (danach ist zahlen() vollstaendig)
        if self._ketten_thread:
            self._ketten_thread.join()
        if self._worker:
            self._worker.join()
        if self._fehler:
            raise self._fehler

    def zahlen(self):
        with self._lock:
            return zaehle(self.fenster)

    def schwelle_ereignisse(self):
        """Alle Ereignisse, die zur Schwellenzahl zaehlten (Kopie; Kette/Klasse nach stop() vollstaendig)."""
        with self._lock:
            return [dict(e) for e in self._filter.schwelle_ereignisse]

    def unlesbar_nie_gezeigt(self):
        with self._lock:
            return self._filter.unlesbar_nie_gezeigt

    def unklassifizierbar(self):
        with self._lock:
            return self._filter.unklassifizierbar



# ------------------------------------------------------------------ Treiber

PROBE_KIND = "import subprocess; subprocess.run(['cmd', '/c', 'exit'])"
PROBE_ENKEL = ("import subprocess, sys; subprocess.run([sys.executable, '-c', "
               "\"import subprocess; subprocess.run(['cmd', '/c', 'exit'])\"])")
SYNTH_TEST = "import subprocess\n\n\ndef test_synth():\n    subprocess.run(['cmd', '/c', 'exit'])\n"


def fenster_prozesse():
    """`Get-Process WindowsTerminal,conhost,cmd,powershell | Where MainWindowHandle -ne 0` (Ergaenzung (b))."""
    # Kein Treffer ist KEIN Fehler (PowerShell liefert sonst Exit 1 ohne Meldung): echter Fehler -> stderr + Exit 2.
    befehl = ("try { Get-Process WindowsTerminal,conhost,cmd,powershell -ErrorAction SilentlyContinue | "
              "Where-Object MainWindowHandle -ne 0 | Select-Object Id,ProcessName | ConvertTo-Json -Compress } "
              "catch { [Console]::Error.WriteLine($_.Exception.Message); exit 2 }; exit 0")
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", befehl],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", **verborgen_kwargs())
    fehler = f"Get-Process Exit {r.returncode}: {r.stderr.strip()}" if r.returncode != 0 else None
    return r.stdout.strip(), fehler


# Job-Objekt (ctypes). Quellen: Microsoft "Job Objects" und "Nested Jobs"
# (https://learn.microsoft.com/en-us/windows/win32/procthread/nested-jobs: verschachtelte Jobs ab Windows 8,
# der Treiber darf selbst schon in einem Job liegen), JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
# JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000, JobObjectExtendedLimitInformation = 9, CREATE_SUSPENDED = 0x4.
# KEIN Breakaway-Recht (kein BREAKAWAY_OK): Nachfahren erben den Job und koennen ihn nicht verlassen.
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JOB_OBJECT_EXTENDED_LIMIT_INFO = 9
CREATE_SUSPENDED = 0x00000004
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class _JobBasis(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD)]


class _JobIo(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount",
                                                "OtherOperationCount", "ReadTransferCount",
                                                "WriteTransferCount", "OtherTransferCount")]


class _JobErweitert(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _JobBasis), ("IoInfo", _JobIo),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class Job:
    """Windows-Job-Objekt fuer den Zielbaum. Abbruch = `TerminateJobObject` (erreicht auch Waisen, deren Eltern
    schon tot sind). Schliessen beendet verbliebene Prozesse (KILL_ON_JOB_CLOSE): nach dem Lauf werden auch
    absichtlich ueberlebende Waisen des Tests beendet (Messhygiene, die Pruefung des Ueberlebens ist Sache des
    Tests selbst, nicht des Treibers).
    Rest-Risiko (benannt): zwischen `CreateProcess` und `AssignProcessToJobObject` ist der Prozess per
    CREATE_SUSPENDED angehalten, er startet in dieser Zeit kein Kind; das Anhalten per `NtResumeProcess`
    (psutil `resume`) auf einen mit CREATE_SUSPENDED erzeugten Prozess ist auf diesem Rechner UNGEMESSEN."""

    def __init__(self):
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        k.SetInformationJobObject.restype = wintypes.BOOL
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.AssignProcessToJobObject.restype = wintypes.BOOL
        k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.TerminateJobObject.restype = wintypes.BOOL
        k.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        k.IsProcessInJob.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self._k = k
        self._sperre = threading.Lock()
        self._h = k.CreateJobObjectW(None, None)
        if not self._h:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _JobErweitert()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(self._h, JOB_OBJECT_EXTENDED_LIMIT_INFO, ctypes.byref(info),
                                         ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())

    def zuweisen(self, pid):
        k = self._k
        ph = k.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not ph:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not k.AssignProcessToJobObject(self._h, ph):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            k.CloseHandle(ph)

    def enthaelt(self, pid):
        """Gehoert der Prozess zu diesem Job? (billig; nicht oeffenbarer/beendeter Prozess -> False)"""
        k = self._k
        ph = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not ph:
            return False
        try:
            drin = wintypes.BOOL(0)
            with self._sperre:
                if not self._h or not k.IsProcessInJob(ph, self._h, ctypes.byref(drin)):
                    return False
            return bool(drin.value)
        finally:
            k.CloseHandle(ph)

    def beenden(self):
        with self._sperre:                  # Hook-Thread und Haupt-Thread: kein Zugriff auf geschlossenen Handle
            if self._h and not self._k.TerminateJobObject(self._h, 1):
                raise ctypes.WinError(ctypes.get_last_error())

    def schliessen(self):
        with self._sperre:                  # danach ist beenden() ein No-op
            if self._h:
                self._k.CloseHandle(self._h)
                self._h = None


def im_job_starten(argv, wurzel, cwd, env, log, job):
    """Startet das Ziel ANGEHALTEN (CREATE_SUSPENDED), weist es dem Job zu und setzt es erst dann fort.
    Wurzel `versteckt` = CREATE_NO_WINDOW (unsichtbare Konsole), `ohne` = DETACHED_PROCESS (keine Konsole).
    `subprocess` erlaubt CREATE_SUSPENDED als creationflags; den Hauptthread-Handle liefert es nicht, deshalb
    das Fortsetzen ueber psutil (`Process.resume`, NtResumeProcess)."""
    import psutil
    if wurzel == "versteckt":
        flags = verborgen_kwargs(CREATE_SUSPENDED)["creationflags"]
    else:
        flags = subprocess.DETACHED_PROCESS | CREATE_SUSPENDED
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log,
                            stderr=subprocess.STDOUT, creationflags=flags)
    try:
        job.zuweisen(proc.pid)
        psutil.Process(proc.pid).resume()
    except BaseException:
        proc.kill()                         # angehaltenen, nicht erfassten Prozess nie liegen lassen
        raise
    return proc


class Nachfahren:
    """psutil-Liste der Nachkommen mit create_time: Bericht und Speisung des Startbuchs (Job-Prozess-Starts, im
    TAKT erfasst; sehr kurzlebige Prozesse zwischen zwei Takten fehlen -> Fenster bleibt dann unzugeordnet).
    Der Abbruch laeuft ueber das Job-Objekt."""

    def __init__(self, wurzel_pid, startbuch):
        import psutil
        self._ps = psutil
        self.wurzel = wurzel_pid
        self.bekannt = {}
        self._startbuch = startbuch

    def erfassen(self):
        ps = self._ps
        try:
            wurzel = ps.Process(self.wurzel)
            kinder = [wurzel] + wurzel.children(recursive=True)
        except ps.Error:
            return                          # Wurzel schon weg: die bisherige Liste bleibt
        for k in kinder:
            try:
                ct = k.create_time()
                alt = self.bekannt.get(k.pid)
                if alt is not None and alt["create_time"] == ct:
                    continue                # schon gesehen: Befehlszeile nur beim ersten Sehen lesen
                try:
                    cmd = " ".join(k.cmdline())
                except ps.Error:
                    cmd = "?"
                eintrag = {"create_time": ct, "name": k.name(), "cmdline": cmd}
                self.bekannt[k.pid] = eintrag
                self._startbuch.erfassen(k.pid, eintrag["name"], ct, cmd)
            except ps.Error:
                continue                    # Kind zwischen Auflisten und Lesen gestorben


def ziel_vorbereiten(args, tmp):
    """(argv, env, beschreibung, ziel_text) des Ziels."""
    env = dict(os.environ)
    if args.probe:
        code = PROBE_KIND if args.probe == "kind" else PROBE_ENKEL
        return [sys.executable, "-c", code], env, f"probe:{args.probe}", args.probe
    if args.synth:
        (Path(tmp) / "test_synth.py").write_text(SYNTH_TEST, encoding="utf-8")
        env["PYTHONPATH"] = str(REPO / "tests")
        if args.schutz_aus:
            env["KS_FENSTER_SCHUTZ"] = "aus"
        argv = [sys.executable, "-m", "pytest", str(Path(tmp) / "test_synth.py"), "-p", "conftest",
                "--rootdir", str(tmp), "-q"]
        return argv, env, "synth:" + ("aus" if args.schutz_aus else "mit"), "synth"
    return ([sys.executable, "-m", "pytest", *args.test, "-q"], env, "test", " ".join(args.test))


def bericht_schreiben(daten, name):
    AUSGABE.mkdir(parents=True, exist_ok=True)
    pfad = AUSGABE / f"{time.strftime('%Y%m%d_%H%M%S')}_{name}.json"
    pfad.write_text(json.dumps(daten, indent=1, ensure_ascii=False), encoding="utf-8")
    return pfad


def modus_ziel(args):
    try:
        art = ziel_art(test=args.test, probe=args.probe, synth=args.synth)
    except ValueError as exc:
        print(f"Aufruf: {exc}")
        return 2
    if art in ("knoten", "datei"):
        ok, meldung = sperre_pruefen(args.test, einzel_ok_lesen(), datei_hash)
        if not ok:
            print(meldung)
            return 2
    sha_start = None
    if art == "knoten":
        freigabe_entfernen(args.test[0])            # alte Freigabe dieser Datei gilt ab jetzt nicht mehr
        sha_start = datei_hash(datei_von(args.test[0]))
    ergaenzung_fehler = []
    halter = {"job": None, "abbruch": False}

    def bei_schwelle():
        # Im Ereignis-Pfad des Hooks. Grenze: SCHWELLE + gleichzeitig startende Fenster innerhalb der
        # Reaktionszeit (Rueckruf + TerminateJobObject); nicht "hoechstens SCHWELLE". Ungemessen.
        halter["abbruch"] = True
        if halter["job"] is not None:
            halter["job"].beenden()

    def im_job(pid):
        job = halter["job"]
        return job is not None and job.enthaelt(pid)

    startbuch = Startbuch()
    faenger = Faenger(repo_marker(), bei_schwelle, im_job, startbuch)
    nachfahren_bericht = {}
    with tempfile.TemporaryDirectory(prefix="ks_fenster_") as tmp:
        argv, env, beschreibung, ziel_text = ziel_vorbereiten(args, tmp)

        def laufen(a):
            """Ein Lauf im eigenen Job unter dem Faenger: (Exitcode, Ausgabe-Ende). Nach dem Prozessende
            NACHLAUF_S Wartezeit (spaete Fenster, Waisen noch im Job), dann Job beenden."""
            job = Job()
            halter["job"] = job
            log_pfad = Path(tmp) / "lauf.log"
            try:
                with open(log_pfad, "wb") as log:
                    proc = im_job_starten(a, args.wurzel, str(REPO), env, log, job)
                    if halter["abbruch"]:
                        job.beenden()
                    nf = Nachfahren(proc.pid, startbuch)
                    while proc.poll() is None:
                        nf.erfassen()
                        time.sleep(TAKT_S)
                    ende = time.time() + NACHLAUF_S
                    while time.time() < ende:   # Nachlauf mit weiterer Erfassung (Waisen, spaete Starts)
                        nf.erfassen()
                        time.sleep(TAKT_S)
                    nachfahren_bericht.update(nf.bekannt)
                    job.beenden()           # Waisen, die noch laufen (auch bei Schwelle bereits geschehen)
                    proc.wait()
            finally:
                halter["job"] = None
                job.schliessen()
            return proc.returncode, log_pfad.read_text(encoding="utf-8", errors="replace")

        vorher, f1 = fenster_prozesse()
        faenger.start()
        try:
            if art == "knoten":
                ok, meldung = einzeltest_pruefen(args.test[0], laufen)
                if halter["abbruch"]:           # Schwelle im Sammellauf: Meldung und Bericht mit Ketten
                    ziel_exit, ausgang = 1, "abgebrochen im Sammellauf"
                elif not ok:
                    print(meldung)
                    return 2
            if art != "knoten" or not halter["abbruch"]:
                ziel_exit, ausgang = laufen(argv)
        finally:
            faenger.stop()
        nachher, f2 = fenster_prozesse()
        ergaenzung_fehler = [f for f in (f1, f2) if f]
        zahlen = faenger.zahlen()
        abgebrochen = halter["abbruch"]
        unklass = faenger.unklassifizierbar()
        ausgang = ausgang[-2000:]
    daten = {"modus": "ziel", "ziel": ziel_text, "beschreibung": beschreibung, "wurzel": args.wurzel,
             "art": art, "zahlen": zahlen, "unklassifizierbar": unklass, "unlesbar_nie_gezeigt": faenger.unlesbar_nie_gezeigt(), "abgebrochen_schwelle": abgebrochen, "exitcode": ziel_exit,
             "get_process_vorher": vorher, "get_process_nachher": nachher, "ergaenzung_fehler": ergaenzung_fehler,
             "fenster": faenger.fenster, "schwelle_ereignisse": faenger.schwelle_ereignisse(), "nachfahren_bericht": {str(k): v for k, v in nachfahren_bericht.items()}, "ausgang_ende": ausgang}
    if art == "knoten" and not abgebrochen and datei_hash(datei_von(args.test[0])) == sha_start:
        einzel_ok_vermerken(args.test[0], zahlen, ziel_exit, unklass, sha_start)
    pfad = bericht_schreiben(daten, "ziel_" + beschreibung.replace(":", "_"))
    if abgebrochen:
        print("abgebrochen: Schwelle")
    if unklass:
        print(f"nicht entscheidbar: {unklass} unklassifizierbare Fenster-Ereignisse")
    print(f"zahlen={zahlen} unklassifizierbar={unklass} unlesbar_nie_gezeigt={daten['unlesbar_nie_gezeigt']} bericht={pfad}")
    return gesamt_exit(zahlen, abgebrochen, ziel_exit, unklass)


def modus_mitlaufen(args):
    faenger = Faenger(repo_marker())
    ende = time.time() + args.dauer_min * 60
    vorher, f1 = fenster_prozesse()
    faenger.start()
    try:
        while time.time() < ende:
            time.sleep(TAKT_S)
    except KeyboardInterrupt:
        print("vorzeitig beendet")
    finally:
        faenger.stop()
    zahlen = faenger.zahlen()
    unklass = faenger.unklassifizierbar()
    nie_gezeigt = faenger.unlesbar_nie_gezeigt()
    nachher, f2 = fenster_prozesse()
    daten = {"modus": "mitlaufen", "dauer_min": args.dauer_min, "zahlen": zahlen, "unklassifizierbar": unklass,
             "unlesbar_nie_gezeigt": nie_gezeigt, "get_process_vorher": vorher, "get_process_nachher": nachher,
             "ergaenzung_fehler": [f for f in (f1, f2) if f], "fenster": faenger.fenster,
             "schwelle_ereignisse": faenger.schwelle_ereignisse()}
    pfad = bericht_schreiben(daten, "mitlaufen")
    print(f"repo={zahlen['repo']} unzugeordnet={zahlen['unzugeordnet']} hook={zahlen['hook']} unklassifizierbar={unklass} unlesbar_nie_gezeigt={nie_gezeigt} bericht={pfad}")
    return 0 if gegen_uns(zahlen) == 0 and unklass == 0 else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--mitlaufen", action="store_true")
    p.add_argument("--dauer-min", type=float)
    p.add_argument("--test", nargs="+", help="pytest-Node (datei::test); ganze Datei nur mit Einzel-Freigabe")
    p.add_argument("--probe", choices=("kind", "enkel"), help="python-c-Probe: flagloses cmd-Kind bzw. Python-Kind mit flaglosem Enkel")
    p.add_argument("--synth", action="store_true", help="synthetischer Test (Paar-Messung)")
    p.add_argument("--schutz-aus", action="store_true", help="nur mit --synth: KS_FENSTER_SCHUTZ=aus")
    p.add_argument("--wurzel", choices=("ohne", "versteckt"), default="versteckt")
    args = p.parse_args(argv)
    if os.name != "nt":
        print("nur Windows")
        return 2
    if args.mitlaufen:
        if args.dauer_min is None or args.test or args.probe or args.synth:
            print("Aufruf: --mitlaufen braucht --dauer-min und kein Ziel")
            return 2
        return modus_mitlaufen(args)
    return modus_ziel(args)


if __name__ == "__main__":
    sys.exit(main())
