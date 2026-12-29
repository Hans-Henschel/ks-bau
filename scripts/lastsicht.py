#!/usr/bin/env python3
"""KS Lastsicht (W-TESTGATE-LASTSICHT-1, M1-M4): Prozessstart-Ereignisse,
Ressourcen-Lesebefund und die gemeinsame lesende Startauskunft.

Beim Import nur Standardbibliothek, keine Datei-, Netz- oder Prozessarbeit.
Die Host-CPU-Lesung importiert psutil erst beim Aufruf.

Prozessstarts (M2/M3, Hans-Punkt 7)
-----------------------------------
Genau EINE Zaehlstelle je echter OS-Startoperation. Beide Formen erhalten die
Popen-Fabrik des Aufrufers AUSDRUECKLICH als erstes Argument, zur Aufrufzeit
aufgeloest (``lastsicht.run(subprocess.Popen, ...)``) -- kein Vorgabewert,
kein Zwischenspeicher einer Funktionsidentitaet, keine Erkennung von
Test-Attrappen und kein globaler Patch:

* ``starte(popen, args, art=..., **kw)`` -- fuer vorhandene ``Popen``-Stellen.
  Monotone Uhr unmittelbar vor dem Aufruf der Fabrik, Ende bei ihrer Rueckkehr
  mit Handle (Erfolg) oder ihrer Ausnahme (Startfehler). Diese **Startspanne**
  ist weder Prozesslaufzeit noch Arbeitsbereitschaft.
* ``run(popen, args, art=..., input=, capture_output=, timeout=, check=, **kw)``
  -- fuer vorhandene ``subprocess.run``-Stellen (R1, Punkt 7). Treue
  Nachbildung von ``subprocess.run`` (CPython 3.12) ueber der uebergebenen
  Fabrik: Pruefungen ``input``/``stdin`` und ``capture_output``/``stdout``,
  ``communicate(input, timeout)``, bei Zeitablauf ``kill`` + Nachlesen (Windows)
  bzw. ``wait``, ``CalledProcessError`` bei ``check``, Rueckgabe
  ``CompletedProcess(args, returncode, stdout, stderr)``; ``text``/``encoding``/
  ``errors``/``cwd``/``env`` gehen unveraendert an die Fabrik. Die Startspanne
  endet bei der Rueckkehr der Fabrik (wie ``starte``); die **Laufzeit** (Rueckkehr
  der Fabrik bis Prozessende inkl. ``communicate``/``wait``) wird GETRENNT
  gebucht. Ausnahmen der Fabrik = Startfehler; alles danach (Zeitablauf,
  Pruef-Exit, Kodierfehler) heisst: der Start gelang -- die Ausnahme geht
  unveraendert an den Aufrufer.

Verschachtelte Wrapper zaehlen dieselbe OS-Operation nur einmal: waehrend eine
Fabrik unter Messung laeuft, bucht ein innerer ``starte``/``run`` desselben
Threads nicht noch einmal (Thread-lokale Tiefe).

Messcode darf NIE durchschlagen: jeder Fehler beim Buchen wird geschluckt und
mit genau einer Log-Zeile je Prozess gemeldet; der Start selbst und seine
Ausnahmen bleiben unveraendert.

Export (Systemgrenze Dateisystem/Exporter): die prozess-eigenen Zaehler werden
als Zuwachs (Delta) ueber ``tor_metrik.schreibe_start_zaehler`` in
``ks_last_<set>.prom`` fortgeschrieben -- hoechstens alle
``FLUSH_MIN_ABSTAND_SEKUNDEN`` beim naechsten Start und einmal beim
Prozessende (``atexit``). Ohne ``KS_TOR_TEXTFILE_DIR`` ist der Export aus;
``zusammenfassung()`` meldet das im Feld ``export`` (die Zaehler bleiben im
Laufbeleg sichtbar). Ein hart beendeter Prozess verliert seinen letzten
ungeschriebenen Zuwachs -- er fehlt dann, er wird nie als 0 gemeldet.

Labels nur ``set``/``art``/``ergebnis`` aus festen Mengen; keine PID,
Befehlszeile, Testnamen oder Run-ID als Label.

Prozessbaum-Messung (SYS-PCLAST-01 GL-18)
-----------------------------------------
Ein angeschlossenes Werkzeug ruft als erste Anweisung ``messe_prozessbaum(art)``:
es legt ein Windows Job Object an (``scripts/job_messung.py``), weist den eigenen
Prozess zu (alle spaeteren Kinder erben, auch kurzlebige) und liest CPU-Sekunden
und aktuellen Job-Speicher im Abtasttakt. Export in dieselbe Datei
``ks_last_<set>.prom``: ``ks_cpu_sekunden_total{set,art}`` (Zaehler),
``ks_ram_bytes{set,art}`` und ``ks_ram_zuletzt_sekunden{set,art}`` (Gauge),
``ks_cpu_messung_fehler_total{set,art}`` (Zaehler). ``art`` ist die
Einstiegsart des AEUSSERSTEN Messers (``CPU_ARTEN``). Ein Messer mit gesetzter
Marke ``KS_CPU_JOB`` misst nicht noch einmal (keine Doppelzaehlung).
``KS_CPU_MESSUNG=aus`` schaltet die Messung ab; ohne Windows oder ohne
``KS_TOR_TEXTFILE_DIR`` ist sie ohne Wirkung (Systemgrenze, kein Fehler). Ein
Messfehler ist eine Log-Zeile plus Fehlerzaehler; das Werkzeug laeuft weiter.
Das Set kommt aus ``setze_kontext``, sonst ``KS_SET_ID``, sonst dem Ticket-Ordner
des Arbeitsordners, sonst ``unbekannt``.

Ressourcen-Lesebefund (M1/M4)
-----------------------------
``ressourcen_lesen()`` stellt GENAU EINE HTTP-Anfrage an Prometheus (eine
zusammengesetzte PromQL) mit ``HTTP_TIMEOUT_SEKUNDEN``. Timeout/Fehler ->
Zustand ``unbekannt`` mit Grund; die Lastsicht selbst sperrt keine Starts.
``host_cpu_lesen()`` liest immer Prometheus UND psutil (0,5-s-Fenster).
Der hoehere gueltige Wert gilt; Gleichstand entscheidet Prometheus.

Startauskunft (M4)
------------------
``startauskunft()`` zeigt nur den Ressourcen-Lesebefund, reserviert und sperrt
selbst nichts. Sichtbare Ersetzung der bisherigen Grenze fuer lokale Tests und
Set-Starts: Seit Hans' Entscheid 2026-11-20 (#1321, issuecomment-7047707061)
wartet die Startkoordination ab 80 % Last nach Einlass, nach Rang und Nummer;
Helfer Rang 2 warten wie alle Stellen (Hans 2026-11-24, #2860).
Beobachtung ist nur der Rueckfall. Die Weg-Wahl der CI (scripts/ci_testweg.py, Workflow
ks-tests-pc) liest host_cpu_prozent als Entscheidungswert, um schwere Testteile
auf GitHub auszulagern (Hans 2026-11-05/06: „Kombi ab 80%“; ab W3-E6 ersetzt:
ab 45 % alle 5 Teile GitHub, darunter lokal; Hans 2026-11-16 Ziel 90 %, Zahl Set,
⚠ BAUCH aus vier Lokal-Laeufen; Kombi bleibt Handweg); auch sie sperrt
nichts, sie waehlt nur den Ort. Bei Doppel-Ausfall waehlt auto/burst ohne Kette
GitHub, ausser Sperre/Sperrstand oder Budget verlangen lokal mit Warnung.
Das scharfe Tor wartet dagegen bei unbekannter Last. Die Auskunft ist keine Einlass-Zusage;
schwere Starts durchlaufen getrennt die Startkoordination.
"""

from __future__ import annotations

import atexit
import json
import math
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

_SKRIPTE_ORDNER = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE_ORDNER not in sys.path:
    sys.path.insert(0, _SKRIPTE_ORDNER)
import runner_namen  # noqa: E402  (GL11-E2: Runner-Namen aus einer Quelle)

SCHEMA = "ks-lastsicht/1"

# Routerentscheid 2026-10-16 (nicht empirisch): je Top-Level-Auftrag schwerer
# lokaler Arbeit genau eine Ressourcenabfrage; Timeout = Ressource unbekannt,
# KEINE Startsperre und keine Aenderung einer Autorisierung.
HTTP_TIMEOUT_SEKUNDEN = 2.0
# 0,5 s | Beleg pclast/gl12_lastquellen_vergleich.md A/H | jedes Lesen
# kostet +0,5 s; das Maximum schuetzt Last, kann aber Spitzen ueberbewerten
# (Tor wartet laenger, CI geht ggf. fuer rund 0,47 $ je Lauf auf GitHub).
CPU_FENSTER_SEKUNDEN = 0.5
# Quelle: tools/monitoring/grafana/datasources/ks_prometheus.yaml (Datenquelle
# ks-prometheus) und prometheus.yml.vorlage (Ziel localhost:9090).
PROMETHEUS_URL = "http://127.0.0.1:9090"
# WERT 15 s = Scrape-/Auswertungsintervall (prometheus.yml.vorlage:4-5).
# QUELLE: kuerzer bringt in Prometheus nichts (zwischen zwei Scrapes sieht es
# nur den letzten Stand). KONSEQUENZ: hoechstens eine Textfile-Schreibung je
# Prozess und 15 s; ein Start zwischen zwei Scrapes bleibt als Zaehler-Zuwachs
# erhalten (Beispiel 8).
FLUSH_MIN_ABSTAND_SEKUNDEN = 15.0

ENV_TEXTFILE = "KS_TOR_TEXTFILE_DIR"
ENV_CPU_MESSUNG = "KS_CPU_MESSUNG"   # "aus" schaltet die Prozessbaum-Messung ab
ENV_CPU_JOB = "KS_CPU_JOB"           # Marke: ein aeusseres Werkzeug misst schon
ENV_SET_ID = "KS_SET_ID"             # Set des aeusseren Werkzeugs, von Kindern geerbt
# Einstiegsarten des aeussersten Messers (Spiegel: tor_metrik.CPU_ARTEN).
CPU_ARTEN = ("graph", "gegencheck", "cli_adapter", "build", "landen", "andere")

# Uhr der Startspannen/Aufrufdauern: monoton UND fein. Startspannen liegen im
# Millisekundenbereich; ``time.monotonic`` hat auf dem KS-Rechner 15.6 ms
# Aufloesung (GetTickCount64), ``time.perf_counter`` ist ebenfalls monoton mit
# 100 ns (``time.get_clock_info``, gelesen 2026-10-16). Folge mit monotonic:
# kurze Starts erschienen als 0 oder 15.6 ms.
_uhr = time.perf_counter

# Feste, begrenzte Label-Mengen (Beispiel 7: keine unbegrenzten Labelreihen).
ARTEN = ("git", "python", "pytest", "modell_cli", "ks_werkzeug", "andere")
ERGEBNISSE = ("erfolg", "fehler", "unbekannt")

_lock = threading.Lock()
# Serialisiert die Export-Sequenz (Delta -> IO -> Fortschreibung), getrennt von
# ``_lock``, damit Buchungen waehrend der Export-IO nicht warten (R3).
_export_lock = threading.Lock()
# Quelle "nicht_gesetzt" = noch nicht aufgeloest; beim ersten Lesen leitet
# ``_set_lesen`` das Set ab (setze_kontext > KS_SET_ID > Ticket-Ordner > unbekannt).
_kontext: dict = {"set": None, "quelle": "nicht_gesetzt"}
_stand: dict = {}
_exportiert: dict = {}
_letzter_flush = 0.0
_atexit_registriert = False
_log_gemeldet: set = set()


def _log(schluessel: str, zeile: str) -> None:
    """Genau eine Log-Zeile je Prozess und Ursache (keine stillen Verluste,
    kein Rauschen je Start)."""
    if schluessel in _log_gemeldet:
        return
    _log_gemeldet.add(schluessel)
    try:
        print(f"[lastsicht] {zeile}", file=sys.stderr)
    except Exception:  # noqa: BLE001 -- stderr selbst kaputt: nichts mehr zu melden
        pass


def kind_umgebung() -> dict:
    """Mess-Variablen, die ein Start mit gefilterter Umgebung (``clean_child_env``)
    an seine Kinder weitergeben muss: Marke, Set, Exportordner, Schalter. Nur
    gesetzte, nicht geheime Namen; sonst verliert ein Kind die Zuordnung und ein
    innerer Messer zaehlte zusaetzlich zum aeusseren."""
    return {n: os.environ[n] for n in (ENV_CPU_JOB, ENV_SET_ID, ENV_TEXTFILE,
                                       ENV_CPU_MESSUNG) if os.environ.get(n)}


def _set_aufloesen():
    """Set aus Umgebung ``KS_SET_ID`` (vom aeusseren Werkzeug geerbt), sonst aus
    dem Ticket-Ordner des Arbeitsordners (``set_schalter.ticket_kennung_aus_cwd``,
    die eine Logik des Bestands). ``(set, quelle)`` oder ``None``."""
    aus_umgebung = os.environ.get(ENV_SET_ID, "").strip()
    if aus_umgebung:
        return aus_umgebung, "KS_SET_ID"
    try:
        _skripte = os.path.dirname(os.path.abspath(__file__))
        if _skripte not in sys.path:
            sys.path.insert(0, _skripte)
        import set_schalter
        kennung = set_schalter.ticket_kennung_aus_cwd(os.getcwd())
    except Exception as exc:  # noqa: BLE001 -- Ableitung ist Beobachtung, nie ein Wurf
        _log("set_ableitung", f"Set nicht ableitbar ({type(exc).__name__}: {exc}) "
                              f"-- Reihe heisst 'unbekannt'.")
        return None
    if kennung:
        return kennung, "ticket_ordner"
    return None


def _set_lesen() -> str:
    """Set dieses Prozesses; beim ersten Lesen abgeleitet und gemerkt."""
    with _lock:
        if _kontext["quelle"] != "nicht_gesetzt":
            return _kontext["set"]
    gefunden = _set_aufloesen()
    with _lock:
        if _kontext["quelle"] == "nicht_gesetzt":
            if gefunden:
                _kontext["set"], _kontext["quelle"] = gefunden
            else:
                _kontext["set"], _kontext["quelle"] = "unbekannt", "nicht_ableitbar"
        return _kontext["set"]


def setze_kontext(set_id: str | None, *, quelle: str) -> None:
    """Set-Zuordnung dieses Prozesses (Uebersteuerung der Ableitung, einmal am
    Einstieg aus Argument/Request). ``None``/leer laesst die Ableitung stehen
    (kein Ueberschreiben auf ``unbekannt``). Misst dieser Prozess den Baum, geht
    das Set auch in ``KS_SET_ID`` fuer die Kinder."""
    if not set_id:
        return
    with _lock:
        _kontext["set"] = str(set_id)
        _kontext["quelle"] = quelle
    if _messer is not None:
        os.environ[ENV_SET_ID] = str(set_id)
        _flush(warten=False)


_MODELL_CLIS = ("claude", "opencode", "codex", "agy", "gemini", "node")


def art_aus_befehl(args) -> str:
    """Startart aus dem tatsaechlichen Befehl (erstes Element + bekannte
    Python-Formen), feste Menge ``ARTEN``. Einordnung, kein Rueckfall: was
    keiner Regel entspricht, heisst ausdruecklich ``andere``."""
    if isinstance(args, (str, bytes, os.PathLike)):
        teile = [os.fsdecode(args).split()[0]] if os.fsdecode(args).split() else []
    else:
        teile = [os.fsdecode(t) if isinstance(t, (bytes, os.PathLike)) else str(t)
                 for t in args]
    if not teile:
        return "andere"
    kopf = os.path.basename(teile[0]).lower()
    if kopf.endswith(".exe") or kopf.endswith(".cmd"):
        kopf = kopf[:-4]
    if kopf == "git":
        return "git"
    if kopf in _MODELL_CLIS:
        return "modell_cli"
    if kopf == "pytest":
        return "pytest"
    if kopf.startswith("python") or kopf == "py":
        rest = teile[1:]
        if any(a == "-m" and b == "pytest" for a, b in zip(rest, rest[1:])):
            return "pytest"
        for teil in rest:
            if teil.endswith(".py") and os.path.basename(os.path.dirname(teil)) == "scripts":
                return "ks_werkzeug"
        return "python"
    return "andere"


def _art(art: str | None, args) -> str:
    if art is None:
        return art_aus_befehl(args)
    if art in ARTEN:
        return art
    _log(f"art:{art}", f"unbekannte Startart {art!r} -- gezaehlt als 'andere'.")
    return "andere"


def _eintrag(art: str) -> dict:
    return _stand.setdefault(art, {
        "versuche": 0, "erfolg": 0, "fehler": 0, "unbekannt": 0,
        "startspanne_summe": 0.0, "startspanne_anzahl": 0, "startspanne_max": 0.0,
        "laufzeit_summe": 0.0, "laufzeit_anzahl": 0})


def _buche(art: str | None, args, ergebnis: str, *, startspanne: float) -> None:
    """Genau ein Startversuch mit gemessener Startspanne (Erfolg/Startfehler)."""
    try:
        art = _art(art, args)
        with _lock:
            eintrag = _eintrag(art)
            eintrag["versuche"] += 1
            eintrag[ergebnis] += 1
            eintrag["startspanne_summe"] += startspanne
            eintrag["startspanne_anzahl"] += 1
            eintrag["startspanne_max"] = max(eintrag["startspanne_max"], startspanne)
        _atexit_anmelden()
        _vielleicht_flushen()
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _log("buchen", f"Startereignis nicht gebucht ({type(exc).__name__}: {exc}) "
                       f"-- Start unberuehrt.")


def _buche_laufzeit(art: str | None, args, laufzeit: float) -> None:
    """Laufzeit (Fabrik-Rueckkehr bis Prozessende) eines bereits gebuchten
    Starts -- kein zweiter Versuch."""
    try:
        art = _art(art, args)
        with _lock:
            eintrag = _eintrag(art)
            eintrag["laufzeit_summe"] += laufzeit
            eintrag["laufzeit_anzahl"] += 1
        _vielleicht_flushen()
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _log("buchen", f"Laufzeit nicht gebucht ({type(exc).__name__}: {exc}) "
                       f"-- Prozess unberuehrt.")


# Thread-lokale Mess-Tiefe: >0, solange in diesem Thread eine Fabrik unter
# Messung laeuft. Ein innerer Wrapper bucht dann nicht noch einmal.
_tiefe = threading.local()


def _gemessen_starten(popen, args, art: str | None, kwargs: dict):
    """Die eine Start-Zaehlstelle. Liefert ``(handle, gebucht)``."""
    if getattr(_tiefe, "wert", 0):
        return popen(args, **kwargs), False
    _tiefe.wert = 1
    # Set VOR der Startspanne und VOR dem Kind aufloesen: die erste Aufloesung kann
    # selbst einen Git-Start (Import von wurzeln) ausloesen; der laeuft so vor dem
    # gemessenen Start und nie als letzter Start nach ihm (Wirt-Popen bleibt der
    # zuletzt gesehene, Test-Doubles/Beobachter sehen das Kind zuletzt).
    try:
        _set_lesen()
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _log("set_vorab", f"Set nicht vorab aufgeloest ({type(exc).__name__}: {exc}).")
    t0 = _uhr()
    try:
        proc = popen(args, **kwargs)
    except BaseException:
        spanne = _uhr() - t0
        _tiefe.wert = 0
        _buche(art, args, "fehler", startspanne=spanne)
        raise
    spanne = _uhr() - t0
    _tiefe.wert = 0
    _buche(art, args, "erfolg", startspanne=spanne)
    return proc, True


def starte(popen, args, *, art: str | None = None, **kwargs):
    """Popen-Stelle messen: genau ein Versuch, Erfolg ODER Startfehler, monotone
    Startspanne bis zur Rueckkehr der Fabrik. ``popen`` ist die zur Aufrufzeit
    aufgeloeste Fabrik des Aufrufers (z. B. ``subprocess.Popen``). ``art``
    fehlt -> aus dem Befehl eingeordnet (``art_aus_befehl``)."""
    proc, _gebucht = _gemessen_starten(popen, args, art, kwargs)
    return proc


_WINDOWS = sys.platform == "win32"


def run(popen, args, *, art: str | None = None, input=None, capture_output: bool = False,
        timeout=None, check: bool = False, **kwargs):
    """``subprocess.run``-Vertrag ueber der ausdruecklich uebergebenen
    Popen-Fabrik (Modulkopf): Startspanne bis Handle, Laufzeit getrennt."""
    if input is not None:
        if kwargs.get("stdin") is not None:
            raise ValueError("stdin and input arguments may not both be used.")
        kwargs["stdin"] = subprocess.PIPE
    if capture_output:
        if kwargs.get("stdout") is not None or kwargs.get("stderr") is not None:
            raise ValueError("stdout and stderr arguments may not be used "
                             "with capture_output.")
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    process, gebucht = _gemessen_starten(popen, args, art, kwargs)
    t_lauf = _uhr()
    try:
        with process:
            try:
                stdout, stderr = process.communicate(input, timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                process.kill()
                if _WINDOWS:
                    exc.stdout, exc.stderr = process.communicate()
                else:
                    process.wait()
                raise
            except:  # noqa: E722 -- wie subprocess.run: auch KeyboardInterrupt
                process.kill()
                raise
            retcode = process.poll()
            if check and retcode:
                raise subprocess.CalledProcessError(retcode, process.args,
                                                    output=stdout, stderr=stderr)
    finally:
        if gebucht:
            _buche_laufzeit(art, args, _uhr() - t_lauf)
    return subprocess.CompletedProcess(process.args, retcode, stdout, stderr)


def zusammenfassung() -> dict:
    """Prozess-eigener Stand fuer den Laufbeleg (nur Zahlen/kurze Texte)."""
    _set_lesen()
    with _lock:
        arten = {art: dict(werte) for art, werte in sorted(_stand.items())}
        kontext = dict(_kontext)
    for werte in arten.values():
        for feld in ("startspanne_summe", "startspanne_max", "laufzeit_summe"):
            werte[feld] = round(werte[feld], 6)
    export = ("an" if os.environ.get(ENV_TEXTFILE, "").strip()
              else f"aus ({ENV_TEXTFILE} nicht gesetzt)")
    return {"schema": SCHEMA, "set": kontext["set"], "set_quelle": kontext["quelle"],
            "pid": os.getpid(), "arten": arten, "export": export,
            "abdeckung": "nur instrumentierte KS-Startstellen dieses Prozesses; "
                         "nicht beobachtete Starts sind nicht erfasst, nie 0",
            "laufzeit": "nur run-Stellen; starte-Stellen warten im Aufrufer"}


def _atexit_anmelden() -> None:
    global _atexit_registriert
    if _atexit_registriert:
        return
    _atexit_registriert = True
    atexit.register(flush)


def _vielleicht_flushen() -> None:
    if time.monotonic() - _letzter_flush >= FLUSH_MIN_ABSTAND_SEKUNDEN:
        # Nicht warten: laeuft gerade ein Export in einem anderen Thread, bleibt
        # dieser Zuwachs in ``_stand`` und geht mit dem naechsten Export (Takt
        # oder atexit) -- die buchende Stelle blockiert nie auf Export-IO.
        _flush(warten=False)


def flush() -> bool:
    """Zuwachs seit dem letzten Export an tor_metrik geben. Wirft nie.

    Wartet auf einen gerade laufenden Export (Prozessende/atexit, Tests)."""
    return _flush(warten=True)


def _flush(*, warten: bool) -> bool:
    """Genau-einmal-Export (R3): Delta bilden, exportieren und ``_exportiert``
    fortschreiben laufen unter ``_export_lock`` nacheinander -- zwei Flushs
    koennen denselben Schnappschuss nie beide exportieren und keiner setzt die
    Fortschreibung zurueck. ``_lock`` (Buchung) wird nur fuer Delta und
    Fortschreibung kurz gehalten, nie waehrend der Export-IO. Fehlgeschlagener
    Export laesst ``_exportiert`` unveraendert: der Zuwachs bleibt fuer den
    naechsten Versuch erhalten; ein erfolgreich exportierter nie doppelt."""
    global _letzter_flush
    try:
        if not os.environ.get(ENV_TEXTFILE, "").strip():
            return False
        if not _export_lock.acquire(blocking=warten):
            return False
        try:
            set_id = _set_lesen()
            with _lock:
                _letzter_flush = time.monotonic()
                delta: dict = {}
                for art, werte in _stand.items():
                    alt = _exportiert.get(art, {})
                    zuwachs = {k: v - alt.get(k, 0) for k, v in werte.items()
                               if k != "startspanne_max" and v - alt.get(k, 0)}
                    if zuwachs:
                        delta[art] = zuwachs
                messer = _messer
                vorbereitet = messer.vorbereiten(set_id) if messer is not None else None
                # Set-Wechsel (setze_kontext nach dem ersten Export): der Platz im
                # alten Set wird entfernt, sonst stuende der Speicher bei zwei Tickets.
                alt_ram_set = (messer.ram_set if messer is not None
                               and messer.ram_set not in (None, set_id) else None)
                # GL-18: nur wenn Start-Delta, CPU, Fehler UND RAM-Zustand leer sind.
                if not delta and vorbereitet is None and alt_ram_set is None:
                    return True
                schnappschuss = {art: dict(werte) for art, werte in _stand.items()}
            _skripte = os.path.dirname(os.path.abspath(__file__))
            if _skripte not in sys.path:
                sys.path.insert(0, _skripte)
            import tor_metrik
            if alt_ram_set is not None:
                # CPU bleibt, wo sie bestaetigt wurde: vor dem Wechsel ist nur die
                # Grundlinie 0.0 exportiert (Zuwachs fruehestens einen Takt danach).
                if tor_metrik.schreibe_start_zaehler(
                        alt_ram_set, {}, ram=(messer.pid, messer.art, None)):
                    with _lock:
                        messer.ram_set = None
            if vorbereitet is None:
                ok = tor_metrik.schreibe_start_zaehler(set_id, delta)
            else:
                ok = tor_metrik.schreibe_start_zaehler(
                    set_id, delta, vorbereitet["cpu_delta"] or None,
                    ram=vorbereitet["ram"], fehler=vorbereitet["fehler"] or None)
            if ok:
                with _lock:
                    for art, werte in schnappschuss.items():
                        _exportiert[art] = werte
                    if vorbereitet is not None:
                        messer.bestaetigen(set_id, vorbereitet)
            return ok
        finally:
            _export_lock.release()
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _log("flush", f"Start-Zaehler nicht exportiert ({type(exc).__name__}: {exc}) "
                      f"-- Zaehler bleiben im Laufbeleg.")
        return False


# --- GL-18: Prozessbaum-Messung (Job Object) -----------------------------------

class _Messer:
    """Zustand der Prozessbaum-Messung dieses Prozesses (hoechstens einer).
    Alle Felder werden unter ``_lock`` gelesen und geschrieben."""

    def __init__(self, art: str, job) -> None:
        self.art = art
        self.job = job                 # None: Zuweisung gescheitert, nur Fehlerzaehler
        self.pid = os.getpid()
        self.cpu_summe = 0.0           # absolute CPU-Sekunden des Jobs (letzte Probe)
        self.cpu_exportiert = 0.0
        self.ram_bytes = 0
        self.ram_aktiv = False         # lebender Platz in der Datei
        self.ram_entfernen = False     # Platz beim naechsten Export loeschen
        self.ram_set = None            # Set-Datei, in der der Platz zuletzt bestaetigt stand
        self.gelesen = False           # mindestens eine Lesung des Jobs gelang
        self.fehler = 0.0
        self.fehler_exportiert = 0.0
        self.grundlinie_set = None     # Set, fuer das die 0.0 geschrieben wurde
        self.grundlinie_zeit = 0.0     # monotone Zeit der bestaetigten 0.0
        self.schluss = False
        self.stopp = threading.Event()

    def vorbereiten(self, set_id: str):
        """Was dieser Export zusaetzlich traegt, oder ``None`` (nichts zu tun)."""
        cpu_delta: dict = {}
        # Ohne gelungene Lesung ist die CPU ungemessen: Luecke, nie eine Nullreihe.
        if self.job is not None and self.gelesen:
            offen = max(0.0, self.cpu_summe - self.cpu_exportiert)
            if self.grundlinie_set != set_id and not self.schluss:
                cpu_delta[self.art] = 0.0   # Grundlinie zuerst, Zuwachs im naechsten Export
            elif self.grundlinie_set != set_id:
                cpu_delta[self.art] = offen  # Lauf endet, Null nie geschrieben
            elif offen > 0 and (self.schluss or time.monotonic() - self.grundlinie_zeit
                                >= FLUSH_MIN_ABSTAND_SEKUNDEN):
                # Zuwachs fruehestens einen Abtasttakt nach der Null: so liegt
                # mindestens ein Scrape dazwischen, der die Null sieht.
                cpu_delta[self.art] = offen
        fehler = ({self.art: self.fehler - self.fehler_exportiert}
                  if self.fehler > self.fehler_exportiert else {})
        ram = None
        if self.ram_entfernen:
            ram = (self.pid, self.art, None)
        elif self.ram_aktiv:
            ram = (self.pid, self.art, self.ram_bytes)
        if not cpu_delta and not fehler and ram is None:
            return None
        return {"cpu_delta": cpu_delta, "fehler": fehler, "ram": ram}

    def bestaetigen(self, set_id: str, vorbereitet: dict) -> None:
        if self.art in vorbereitet["cpu_delta"]:
            self.cpu_exportiert += vorbereitet["cpu_delta"][self.art]
            if self.grundlinie_set != set_id:
                self.grundlinie_zeit = time.monotonic()
            self.grundlinie_set = set_id
        if self.art in vorbereitet["fehler"]:
            self.fehler_exportiert += vorbereitet["fehler"][self.art]
        if vorbereitet["ram"] is not None:
            if vorbereitet["ram"][2] is None:
                self.ram_entfernen = False
                self.ram_set = None
            else:
                self.ram_set = set_id


_messer: "_Messer | None" = None
# Abschluss: ein misslungener Export der Platz-Entfernung wird einmal wiederholt
# (sonst zaehlt die RAM-Gauge einen toten Job bis zum Verfall weiter).
_ABSCHLUSS_EXPORT_VERSUCHE = 2
_abschluss_registriert = False


def _messfehler(messer: "_Messer", schluessel: str, text: str) -> None:
    """Ein Messfehler: eine Log-Zeile je Ursache plus Fehlerzaehler; kein Wurf."""
    _log(schluessel, text)
    with _lock:
        messer.fehler += 1


def _abtasten(messer: "_Messer") -> None:
    """Eine Probe des Jobs (CPU absolut, Speicher aktuell)."""
    if messer.job is None:
        return
    try:
        cpu, speicher, _aktiv, _gesamt = messer.job.lesen()
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _messfehler(messer, "cpu_lesen",
                    f"Job nicht lesbar ({type(exc).__name__}: {exc}) -- Werkzeug laeuft weiter.")
        with _lock:
            # Kein Altwert als frisch weiterreichen: der RAM-Platz faellt heraus.
            if messer.ram_aktiv:
                messer.ram_aktiv = False
                messer.ram_entfernen = True
        return
    with _lock:
        messer.cpu_summe = max(messer.cpu_summe, float(cpu))
        messer.gelesen = True
        if not messer.schluss:   # nach Abschluss darf kein Platz mehr aufgefrischt werden
            messer.ram_bytes = int(speicher)
            messer.ram_aktiv = True
            messer.ram_entfernen = False


def _abtast_schleife(messer: "_Messer") -> None:
    # Eigener Takt statt _vielleicht_flushen: die Wartezeit IST der Abstand.
    while not messer.stopp.wait(FLUSH_MIN_ABSTAND_SEKUNDEN):
        _abtasten(messer)
        _flush(warten=False)


def _abtast_thread_starten(messer: "_Messer") -> None:
    threading.Thread(target=_abtast_schleife, args=(messer,), daemon=True,
                     name="ks-cpu-abtastung").start()


def _atexit_messung_anmelden() -> None:
    global _abschluss_registriert
    if _abschluss_registriert:
        return
    _abschluss_registriert = True
    atexit.register(_messung_abschliessen)


def _messung_abschliessen() -> None:
    """atexit: letzte Probe, RAM-Platz entfernen, Export, Job schliessen."""
    messer = _messer
    if messer is None:
        return
    try:
        messer.stopp.set()
        with _lock:
            messer.schluss = True   # vor der letzten Probe: der Abtast-Thread frischt nichts mehr auf
        _abtasten(messer)
        with _lock:
            # Ein einmal geschriebener Platz (ram_aktiv ODER ram_set) wird immer
            # entfernt -- unabhaengig davon, ob davor ein Lesefehler lag.
            if messer.ram_aktiv or messer.ram_set is not None:
                messer.ram_entfernen = True
            messer.ram_aktiv = False
        for _versuch in range(_ABSCHLUSS_EXPORT_VERSUCHE):
            flush()
            with _lock:
                if not messer.ram_entfernen and messer.ram_set is None:
                    break   # Entfernung bestaetigt (oder nie ein Platz geschrieben)
        if messer.job is not None:
            messer.job.schliessen()
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _log("cpu_abschluss", f"Messung nicht sauber abgeschlossen "
                              f"({type(exc).__name__}: {exc}).")


def messe_prozessbaum(art: str, *, set_offen: bool = False) -> None:
    """Erste Anweisung eines angeschlossenen Werkzeugs: den eigenen Prozess in ein
    Job Object setzen und CPU/Speicher des ganzen Baums messen. Wirft nie.

    Ohne Wirkung bei ``KS_CPU_MESSUNG=aus``, ausserhalb Windows, ohne
    ``KS_TOR_TEXTFILE_DIR`` oder wenn ``KS_CPU_JOB`` (aeusseres Werkzeug misst)
    gesetzt ist. ``set_offen=True``: das Set steht erst spaeter fest (Graph,
    ``setze_kontext``); die Grundlinie ``0.0`` folgt dann mit dem Set."""
    global _messer
    try:
        if os.environ.get(ENV_CPU_MESSUNG, "").strip().lower() == "aus":
            return
        if sys.platform != "win32" or _messer is not None:
            return
        if not os.environ.get(ENV_TEXTFILE, "").strip() or os.environ.get(ENV_CPU_JOB):
            return
        if art not in CPU_ARTEN:
            _log(f"cpu_art:{art}", f"unbekannte Einstiegsart {art!r} -- gemessen als 'andere'.")
            art = "andere"
        _skripte = os.path.dirname(os.path.abspath(__file__))
        if _skripte not in sys.path:
            sys.path.insert(0, _skripte)
        try:
            import job_messung
        except Exception as exc:  # noqa: BLE001 -- Importfehler ist eine Messluecke, zaehlt
            messer = _Messer(art, None)
            messer.fehler = 1.0
            _messer = messer
            _log("cpu_import", f"job_messung nicht ladbar ({type(exc).__name__}: {exc}) "
                               f"-- Werkzeug laeuft ohne Messung weiter.")
            _atexit_messung_anmelden()
            _flush(warten=True)
            return
        job = None
        try:
            job = job_messung.Job.anlegen()
            job.eigenen_prozess_zuweisen()
        except Exception as exc:  # noqa: BLE001 -- Betriebssystem-Grenze, Lauf geht weiter
            if job is not None:
                try:
                    job.schliessen()
                except Exception:  # noqa: BLE001
                    pass
            messer = _Messer(art, None)
            messer.fehler = 1.0
            _messer = messer
            _log("cpu_job", f"Prozessbaum nicht gemessen ({type(exc).__name__}: {exc}) "
                            f"-- Werkzeug laeuft ohne Messung weiter.")
            _atexit_messung_anmelden()
            _flush(warten=True)
            return
        messer = _Messer(art, job)
        _messer = messer
        os.environ[ENV_CPU_JOB] = "1"
        _atexit_messung_anmelden()
        _abtasten(messer)
        if not set_offen:
            aufgeloest = _set_lesen()
            if aufgeloest != "unbekannt":
                os.environ[ENV_SET_ID] = aufgeloest
            _flush(warten=True)
        try:
            _abtast_thread_starten(messer)
        except Exception as exc:  # noqa: BLE001 -- Messluecke sichtbar zaehlen
            _messfehler(messer, "cpu_thread",
                        f"Abtastung nicht gestartet ({type(exc).__name__}: {exc}) "
                        f"-- nur Probe beim Ende.")
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _log("cpu_start", f"Messung nicht gestartet ({type(exc).__name__}: {exc}) "
                          f"-- Werkzeug laeuft weiter.")


# --- M1/M4: Ressourcen-Lesebefund ---------------------------------------------

# Eine zusammengesetzte Anfrage; jede Teilreihe traegt ihr Feld im Label
# ``ks_wert``. Quelle der Reihen: tools/monitoring/README.md und
# ks_gruppen.rules.yml (Bestand, kein neuer Collector).
# Laufwerks-Filter: ``@LAUFWERKE@`` wird in ``ressourcen_abfrage()`` je Aufruf
# aus der EINEN Quelle ``laufwerke.laufwerke_fuer`` gefuellt (lazy, damit
# der Modul-Import hier ohne den Git-Standort-Lauf der Quelle bleibt).
_LAUFWERKS_MARKE = "@LAUFWERKE@"
_RESSOURCEN_TEILE = (
    ("host_cpu_prozent",
     '100 * (1 - avg(rate(windows_cpu_time_total{mode="idle"}[1m])))'),
    ("cpu_kern_max_prozent",
     '100 * (1 - min(rate(windows_cpu_time_total{mode="idle"}[1m])))'),
    ("ram_frei_bytes", "sum(windows_memory_available_bytes)"),
    ("prozessor_warteschlange", "sum(windows_system_processor_queue_length)"),
    ("datentraeger_warteschlange",
     'sum(windows_logical_disk_requests_queued{volume=~"%s:"})' % _LAUFWERKS_MARKE),
    ("tests_python_kerne", 'sum(ks:gruppe_cpu_kerne{gruppe="tests_python"})'),
    ("tests_python_prozesse", 'sum(ks:gruppe_anzahl{gruppe="tests_python"})'),
    ("python_rolle_tests_prozesse", 'sum(ks:python_rolle_anzahl{rolle="tests"})'),
    ("virenschutz_kerne", 'sum(ks:gruppe_cpu_kerne{gruppe="virenschutz"})'),
    ("rest_kerne", 'sum(ks:gruppe_cpu_kerne{gruppe="rest"})'),
    ("exporter_probe_zeit", "max(timestamp(windows_system_processor_queue_length))"),
)

# E1: bis zu sechs Test-Runner je Rechner (runner_namen.NAMEN_TEST), getrennt von der
# Python-Prozesssicht. Rohe Status-
# reihen bleiben je Target/Kanal zusammen, niemals letzter Runner gewinnt.
_TESTBAUM_TEILE = (
    ("tests_baum_kerne", "ks:testbaum_cpu_kerne"),
    ("cpu_seconds", "sum by (job, instance, ursprung, runner) (ks_testbaum_cpu_seconds_total)"),
    ("messzeit", "ks_testbaum_erfasst_zeitpunkt_seconds"),
    ("generation", "ks_testbaum_generation_zeitpunkt_seconds"),
    ("aktiv", "ks_testbaum_aktiv"),
    ("vollstaendig", "ks_testbaum_erfassung_vollstaendig"),
)


def _testbaum_status(kanaele: dict, jetzt: float | None) -> dict:
    status = {"zustand": "unbekannt", "grund": "fehlende/ungueltige Kanaele",
              "kanaele": kanaele}
    if jetzt is None or not kanaele:
        return status
    hosts = {key[0] for key in kanaele}
    runner = {key[1] for key in kanaele}
    # Ein Rechner, ein bis sechs Test-Runner nach Namensmuster; ein einzelner Runner ist gueltig.
    # Grenzwert: 6 | Quelle: Hans 11.12. #4128 (vier weitere Mini-Runner ks-mini-test-3..6;
    # die je Rechner eingetragenen NAMEN_TEST aus config/rechner.json grenzen weiter)
    # | Konsequenz: ohne Anhebung zeigt die Lastsicht am Mini bei >2 aktiven Runnern "unbekannt".
    if len(hosts) != 1 or not 1 <= len(runner) <= 6 or not runner <= set(runner_namen.NAMEN_TEST):
        return status
    for kanal in kanaele.values():
        if not {name for name, _ in _TESTBAUM_TEILE} <= kanal.keys():
            return status
        if kanal["aktiv"] not in (0, 1) or kanal["vollstaendig"] not in (0, 1):
            return status
        if kanal["generation"] > jetzt - 60:
            status["grund"] = "Generationwechsel im Ratefenster"
            return status
        if (kanal["messzeit"] > jetzt or kanal["generation"] > kanal["messzeit"]
                or kanal["tests_baum_kerne"] < 0 or kanal["cpu_seconds"] < 0):
            return status
        if kanal["aktiv"] == 1 and jetzt - kanal["messzeit"] > 30:
            status["grund"] = "aktive Messung veraltet (30 s = 2 x 15 s)"
            return status
    status.update(zustand="unvollständig",
                  grund="letzter veröffentlichter Stand; WMI/Breakaway und Erfassungslücken nicht ausgeschlossen",
                  tests_baum_kerne=sum(k["tests_baum_kerne"] for k in kanaele.values()))
    return status


def _laufwerks_buchstaben() -> str:
    """Laufwerks-Filter aus der EINEN Quelle ``laufwerke.laufwerke_fuer`` (System-Ort
    aus ``wurzeln``; Buchstaben sortiert, ohne Doppelte; leer -> nur C:)."""
    import laufwerke  # noqa: PLC0415  (lazy: Modul-Import bleibt leicht)
    import wurzeln  # noqa: PLC0415  (lazy: Git-Standort-Lauf erst hier)
    env = {k: v for k, v in os.environ.items() if k in wurzeln.ENV_SYSTEM_ORT}
    lws = laufwerke.laufwerke_fuer(wurzeln.systemorte(env=env).system_ort)
    return "".join(sorted({lw.rstrip(":").upper() for lw in lws if lw})) or "C"


def ressourcen_abfrage() -> str:
    buchstaben = _laufwerks_buchstaben()
    teile = [f'label_replace({expr.replace(_LAUFWERKS_MARKE, "[" + buchstaben + "]")}, "ks_wert", "{name}", "", "")'
             for name, expr in _RESSOURCEN_TEILE]
    teile += [f'label_replace({expr}, "ks_wert", "testbaum_{name}", "", "")'
              for name, expr in _TESTBAUM_TEILE]
    return " or ".join(teile)


def _jetzt_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ressourcen_lesen(*, url: str = PROMETHEUS_URL, oeffner=None) -> dict:
    """Genau eine HTTP-Anfrage (Timeout ``HTTP_TIMEOUT_SEKUNDEN``). Wirft nie.

    ``oeffner`` ist die Testnaht fuer ``urllib.request.urlopen``."""
    oeffnen = oeffner if oeffner is not None else urllib.request.urlopen
    befund: dict = {"quelle": f"{url}/api/v1/query", "abfrage_utc": _jetzt_iso(),
                    "timeout_sekunden": HTTP_TIMEOUT_SEKUNDEN, "zustand": "unbekannt",
                    "werte": {},
                    "tests_baum_status": {"zustand": "unbekannt", "grund": "Quelle nicht gelesen", "kanaele": []}}
    adresse = f"{url}/api/v1/query?" + urllib.parse.urlencode({"query": ressourcen_abfrage()})
    t0 = time.monotonic()
    try:
        with oeffnen(adresse, timeout=HTTP_TIMEOUT_SEKUNDEN) as antwort:
            daten = json.loads(antwort.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        befund["grund"] = f"{type(exc).__name__}: {exc}"
        befund["dauer_sekunden"] = round(time.monotonic() - t0, 3)
        return befund
    befund["dauer_sekunden"] = round(time.monotonic() - t0, 3)
    if not isinstance(daten, dict) or daten.get("status") != "success":
        befund["grund"] = "Prometheus-Antwort ohne status=success"
        return befund
    ergebnis = daten.get("data", {}).get("result") if isinstance(daten.get("data"), dict) else None
    if not isinstance(ergebnis, list):
        befund["grund"] = "Prometheus-Antwort ohne Ergebnisliste"
        return befund
    auswertzeit = None
    testbaum_kanaele = {}
    for reihe in ergebnis:
        if not isinstance(reihe, dict):
            continue
        labels = reihe.get("metric")
        wert = reihe.get("value")
        if not isinstance(labels, dict) or not isinstance(wert, list) or len(wert) != 2:
            continue
        name = labels.get("ks_wert")
        if not isinstance(name, str):
            # Systemgrenze zum fremden Dienst: falsch strukturierte Reihe (z. B. Liste
            # als ks_wert, nicht hashbar) ist ein ungueltiger Wert mit Grund, kein Wurf.
            befund.setdefault("ungueltige_reihen", []).append(
                f"ks_wert nicht als Text ({type(name).__name__})")
            continue
        try:
            zahl = float(wert[1])
            auswertzeit = float(wert[0])
        except (TypeError, ValueError):
            continue
        if not math.isfinite(zahl):
            continue
        if name.startswith("testbaum_"):
            if labels.get("ursprung") == "ci" and labels.get("runner") in runner_namen.NAMEN_TEST:
                key = (labels.get("instance"), labels["runner"])
                testbaum_kanaele.setdefault(key, {})[name[len("testbaum_"):]] = zahl
        else:
            befund["werte"][name] = zahl
    befund["zustand"] = "gelesen"
    befund["auswertzeit_unix"] = auswertzeit
    probe = befund["werte"].get("exporter_probe_zeit")
    if probe is not None and auswertzeit is not None:
        befund["exporter_probe_alter_sekunden"] = round(max(0.0, auswertzeit - probe), 3)
    else:
        befund["exporter_probe_alter_sekunden"] = None
    fehlend = [name for name, _expr in _RESSOURCEN_TEILE if name not in befund["werte"]]
    befund["fehlende_werte"] = fehlend
    baum = _testbaum_status(testbaum_kanaele, auswertzeit)
    if "tests_baum_kerne" in baum:
        befund["werte"]["tests_baum_kerne"] = baum["tests_baum_kerne"]
    # JSON braucht String-Keys; Host und Kanal bleiben explizit im Beleg.
    baum["kanaele"] = [dict(instance=host, runner=runner, **werte)
                       for (host, runner), werte in testbaum_kanaele.items()]
    befund["tests_baum_status"] = baum
    return befund


def _cpu_wert(wert) -> tuple[float | None, str]:
    """Systemgrenze: nur endliche Gesamt-CPU von 0 bis 100 gilt als Messwert."""
    if wert is None:
        return None, "Wert fehlt (host_cpu_prozent)"
    try:
        zahl = float(wert)
    except (TypeError, ValueError, OverflowError):
        return None, "Wert nicht lesbar (host_cpu_prozent)"
    if isinstance(wert, bool) or not math.isfinite(zahl) or not 0 <= zahl <= 100:
        return None, "host_cpu_prozent ausserhalb 0–100 oder nicht endlich"
    return zahl, ""


def host_cpu_lesen(*, url=None, oeffner=None, cpu_leser=None) -> dict:
    """Immer beide Quellen lesen; Maximum, bei Gleichstand Prometheus.

    ``cpu_leser`` ist eine argumentlose Testnaht ohne Schlafen. Die echte
    psutil-Lesung misst mit CPU_FENSTER_SEKUNDEN; Importfehler bleiben laut im
    Befund. ``prometheus_befund`` erhaelt insbesondere das Probe-Alter.
    """
    try:
        befund = ressourcen_lesen(url=PROMETHEUS_URL if url is None else url, oeffner=oeffner)
        if befund["zustand"] == "gelesen":
            prom, grund_prom = _cpu_wert(befund["werte"].get("host_cpu_prozent"))
            if prom is None and befund.get("ungueltige_reihen"):
                grund_prom += "; ungueltige Reihen: " + ", ".join(befund["ungueltige_reihen"])
        else:
            prom, grund_prom = None, befund["grund"]
    except Exception as exc:  # noqa: BLE001 - Systemgrenze, Grund bleibt im Befund
        # Grenze zur Prometheus-Stufe: jede Ausnahme (abgebrochene HTTP-Antwort,
        # unerwartete Struktur) wird mit Namen zum Grund, damit die unabhaengige
        # Direktlesung weiterhin stattfindet.
        prom, grund_prom = None, f"{type(exc).__name__}: {exc}"
        befund = {"zustand": "unbekannt", "werte": {}, "grund": grund_prom,
                  "exporter_probe_alter_sekunden": None}

    direkt = None
    grund_psutil = ""
    try:
        import psutil
    except ImportError as exc:
        grund_psutil = f"psutil nicht importierbar: {exc}"
    else:
        try:
            roh = (psutil.cpu_percent(interval=CPU_FENSTER_SEKUNDEN)
                   if cpu_leser is None else cpu_leser())
            direkt, grund_psutil = _cpu_wert(roh)
        except (psutil.Error, OSError, TypeError, ValueError, OverflowError, RuntimeError) as exc:
            # OS-/Bibliotheksgrenze: ein Lesefehler verwirft nicht Prometheus.
            grund_psutil = f"{type(exc).__name__}: {exc}"

    if prom is not None and (direkt is None or prom >= direkt):
        prozent, quelle = prom, "prometheus"
    elif direkt is not None:
        prozent, quelle = direkt, "psutil"
    else:
        prozent, quelle = None, "keine"
    return {"prozent": prozent, "quelle": quelle, "prometheus_prozent": prom,
            "psutil_prozent": direkt, "grund_prometheus": grund_prom,
            "grund_psutil": grund_psutil, "prometheus_befund": befund}


# --- M4: gemeinsame lesende Startauskunft ----------------------------------

def startauskunft(*, ressourcen: dict | None = None) -> dict:
    """Lesender Ressourcen-Befund vor schwerer lokaler Arbeit. Wirft nie (bei
    Prometheus-Ausfall Zustand ``unbekannt``). Die Auskunft reserviert nichts und
    erlaubt nichts."""
    if ressourcen is None:
        ressourcen = ressourcen_lesen()
    return {
        "schema": SCHEMA, "gelesen_utc": _jetzt_iso(), "ressourcen": ressourcen,
        "grenze": "Lastsicht liest nur; Startkoordination wartet ab 80 % Last nach Einlass, "
                  "nach Rang und Nummer; Helfer Rang 2 warten wie alle Stellen "
                  "(Hans 2026-11-20, #1321/7047707061; Rangfolge und Helfer: Hans 2026-11-24, #2860). "
                  "Beobachtung nur als Rueckfall; keine Reservierung durch diese Auskunft",
    }


def startauskunft_zeilen(auskunft: dict) -> list:
    """Kurze Anzeige derselben Auskunft (fuer Vorstart-Meldungen)."""
    zeilen = [f"[lastsicht] Startauskunft {auskunft.get('gelesen_utc')}"]
    res = auskunft.get("ressourcen", {})
    if res.get("zustand") == "gelesen":
        w = res.get("werte", {})
        zeilen.append(
            "[lastsicht] Ressourcen (Prometheus, 1m-Rate, Probe-Alter "
            f"{res.get('exporter_probe_alter_sekunden')}s): Host-CPU "
            f"{w.get('host_cpu_prozent', 'unbekannt')}%, Python-Prozesssicht "
            f"{w.get('tests_python_kerne', 'unbekannt')} Kerne, RAM frei "
            f"{w.get('ram_frei_bytes', 'unbekannt')} B, Prozessor-Warteschlange "
            f"{w.get('prozessor_warteschlange', 'unbekannt')}, Datentraeger-Warteschlange "
            f"{w.get('datentraeger_warteschlange', 'unbekannt')}")
        baum = res.get("tests_baum_status")
        if baum is not None:
            zahl = w.get("tests_baum_kerne", "unbekannt")
            kanaele = baum.get("kanaele") or []
            rechner = sorted({k["instance"] for k in kanaele
                              if isinstance(k, dict) and isinstance(k.get("instance"), str)})
            hat_zahl = isinstance(zahl, (int, float)) and not isinstance(zahl, bool)
            herkunft = (f" (Rechner {rechner[0]})"
                        if hat_zahl and baum.get("zustand") != "unbekannt" and len(rechner) == 1 else "")
            zeilen.append("[lastsicht] instrumentierter Testbaum: "
                          f"{zahl} Kerne{herkunft}; "
                          f"{baum['zustand']} ({baum['grund']}); "
                          "nicht zur Python-Prozesssicht addieren")
    else:
        zeilen.append(f"[lastsicht] Ressourcen unbekannt ({res.get('grund', 'kein Befund')}) "
                       "-- Lastsicht sperrt selbst nichts; Startkoordination entscheidet getrennt")
    zeilen.append(f"[lastsicht] Grenze: {auskunft.get('grenze')}")
    return zeilen


def vorstart_befund(ref_dir: str, *, eigene_set_id: str | None, wofuer: str,
                    ausgabe=None) -> dict:
    """Einmal je Top-Level-Auftrag schwerer lokaler Arbeit: Auskunft lesen und
    zeigen. Wirft nie, blockiert nie. `ref_dir`/`eigene_set_id` sind der Aufruf-
    Vertrag von scripts/build.py; die Auskunft braucht sie seit dem Wegfall der
    Halter-Quelle Z nicht mehr."""
    try:
        auskunft = startauskunft()
    except Exception as exc:  # noqa: BLE001 -- advisory
        auskunft = {"ressourcen": {"zustand": "unbekannt", "grund": f"{type(exc).__name__}: {exc}"},
                    "grenze": "Befund nicht lesbar"}
    strom = ausgabe if ausgabe is not None else sys.stderr
    try:
        print(f"[lastsicht] Vorstart ({wofuer}):", file=strom)
        for zeile in startauskunft_zeilen(auskunft):
            print(zeile, file=strom)
    except Exception:  # noqa: BLE001 -- Anzeige ist advisory
        pass
    return auskunft


def main(argv: list | None = None) -> int:
    """``python scripts/lastsicht.py startauskunft [--json]`` -- dieselbe lesende
    Auskunft fuer jede Sitzung (Set oder direkt)."""
    import argparse
    parser = argparse.ArgumentParser(description="KS Lastsicht: lesende Startauskunft")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("startauskunft")
    p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    auskunft = startauskunft()
    if args.json:
        print(json.dumps(auskunft, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for zeile in startauskunft_zeilen(auskunft):
            print(zeile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
