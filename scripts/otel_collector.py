#!/usr/bin/env python3
"""otel_collector.py — Betriebsmechanik fuer den Uebersetzer-Dienst (W-LANGSTACK-E1A-2).

Startet/stoppt/meldet den OpenTelemetry-Collector, der lokal OTLP-Spuren
annimmt, die Merkmalsnamen umbenennt und an EINEN Ausgang weiterleitet:
Langfuse — eigene Strecke und eigene Warteschlange
(Konfiguration: config/otel_collector.yaml).

Vier Unterbefehle: start / stop / status / ensure. BEWUSST KEIN Waechter, keine
Ausfall-Erkennung, kein Neustart-Automatismus — Hans-Entscheid 2026-08-14
("kuemmert man sich erst darum, wenn es Probleme macht, nicht vorher").
`ensure` (W-LANGSTACK-E1B-2) aendert daran nichts: EIN Griff je Aufruf —
antwortet der Dienst, passiert nichts; antwortet er nicht, genau EIN
Start-Versuch, dann Ergebnis melden. Keine Schleife, kein Dauer-Aufsicht.

W-LANGSTACK-E1B-3: die Ensure-Logik liegt in den importierbaren Funktionen
`starte_dienst` / `ensure_dienst` — sie liefern Ergebnis-Dicts statt zu
drucken und werfen NIE eine Ausnahme nach aussen. Die Unterbefehle `start`
und `ensure` sind duenne Druck-Adapter um dieselben Funktionen (eine Logik,
zwei Zugaenge); `cli_adapter._collector_sicherstellen` ruft dieselbe Funktion
zu Beginn eines Laufs (Hans-Entscheid 2026-08-15: die Sets sorgen selbst).

Der Dienst ERBT die Umgebung des Starters — dort steht LF_BASIC, der Zugang
des Langfuse-Ausgangs (Exporter `otlphttp/langfuse` in
config/otel_collector.yaml). Das ist gewollt und die einzige Stelle, an der
der Schluessel gebraucht wird. Dieses Skript schreibt ihn NIRGENDS in eine
Datei oder Log-Zeile.

W-OTELCOLLECTOR-MAIN-1: EIN Dienst fuer ALLE Sets. Konfiguration, PID-Datei
und Log liegen im Hauptordner (main), nicht im Arbeitsordner des Aufrufers —
sonst startet jedes Set "seinen" Dienst mit "seiner" Konfiguration, und die
veroeffentlichte Fassung ist im Betrieb nicht aktiv (belegt 2026-10-22: erst
lief der Dienst aus einem Set-Ordner, dann aus einem zweiten, beide mit altem Stand;
ein Start aus dem Hauptordner scheiterte, weil der Empfangs-Port belegt war).
`status` und `ensure` melden deshalb, WESSEN Konfiguration laeuft, und
`ensure` fasst einen fremd gestarteten Dienst nicht an.

Betriebsmechanik Stdlib; schritt_aktiv liest YAML mit PyYAML.
Ausgaben ASCII-sicher (Windows cp1252).
"""
import argparse
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parent.parent
"""Ordner, in dem DIESES Skript liegt — der Arbeitsordner des aufrufenden
Sets. Seit W-OTELCOLLECTOR-MAIN-1 nur noch Rueckfall der Hauptordner-Suche
und Ausgangspunkt der git-Abfrage; NICHT mehr der Bezugsort fuer
Konfiguration, PID-Datei und Log."""

GIT_WORKTREE_TIMEOUT = 5.0
"""Zeitgrenze der `git worktree list`-Abfrage (Sekunden).
Wert: 5,0 · Quelle: Messung 2026-10-22 im Set-Worktree — der ganze Aufruf
dauerte ~80 ms; 5 s ist der Rand fuer die Systemgrenze (Netzlaufwerk,
Virenscanner) · Konsequenz: nach Ablauf gilt "Hauptordner nicht ermittelbar"
— das Skript faellt auf REPO_ROOT zurueck und sagt das laut (kein Abbruch)."""

PS_TIMEOUT = 2.0
"""Zeitgrenze der PowerShell-Abfrage nach dem laufenden Dienst (Sekunden).
Wert: 2,0 · Quelle: Messung 2026-10-22, drei Laeufe `Get-CimInstance
Win32_Process` je 0,375 s (warmer Zustand); 2 s deckt einen kalten WMI-Start
mit Rand ab · Konsequenz: nach Ablauf gibt es KEINE Aussage ueber die
laufende Konfiguration ("nicht ermittelbar") — fail-open, der Aufrufer
behandelt das wie "eigene Konfiguration" und bricht nie ab."""

# Wert: 30 s je Abfrage. Quelle: Messung 2026-12-24: Get-NetTCPConnection
# 4,7-5,9 s, gesamtes pruefe_dienst mit 60-s-Grenze 5,5 s und passt.
# Konsequenz: eine haengende Abfrage blockiert bis 30 s, dann Sperre.
DIENST_PRUEF_TIMEOUT_S = 30.0

FREMD_GRUND = "fremde Konfiguration; nicht anfassen"
"""Der eine Grund-Text, den `ensure` bei fremder Konfiguration zurueckgibt —
`cli_adapter._collector_sicherstellen` reicht ihn in seiner Melde-Zeile durch."""

_haupt_ordner_gemeldet = False
"""Merker fuer die EINMALIGE laute Meldung, wenn ohne Hauptordner gearbeitet
wird (Anforderung: genau einmal je Prozess, nicht bei jedem Aufruf)."""


def _haupt_ordner():
    """Der Hauptordner (main) — EIN Dienst fuer ALLE Sets (W-OTELCOLLECTOR-MAIN-1).

    Reihenfolge:
      (a) `KS_MAIN_ROOT` aus der Umgebung, wenn gesetzt UND dort eine
          `config/otel_collector.yaml` liegt (ausdrueckliche Ansage schlaegt
          jede Ableitung);
      (b) sonst der ERSTE Eintrag von `git worktree list --porcelain` — das
          ist der Haupt-Arbeitsbaum, in dem der Dienst zu Hause ist;
      (c) sonst `REPO_ROOT`, und das wird EINMAL laut auf stderr gemeldet —
          mit dem WAHREN Grund des Rueckfalls (gesetztes, aber unbrauchbares
          `KS_MAIN_ROOT` · git nicht ermittelbar · git-Ausgabe ohne
          worktree-Zeile). Die Meldung nennt weiter den benutzten Ordner.

    Wirft nie: jeder Fehlschlag (kein git im Pfad, Abfrage zu langsam,
    kaputte Ausgabe) ist ein Rueckfall auf (c). Der Rueckfall ist die
    Systemgrenze — mehr ist ohne Information nicht zu holen.
    """
    global _haupt_ordner_gemeldet
    gesetzt = os.environ.get("KS_MAIN_ROOT", "").strip()
    ks_grund = None
    if gesetzt:
        kandidat = Path(gesetzt).expanduser()
        if (kandidat / "config" / "otel_collector.yaml").is_file():
            return kandidat
        # Variable IST gesetzt — nur der Pfad ist unbrauchbar. Das muss die
        # Rueckfall-Meldung sagen, nicht "kein KS_MAIN_ROOT" (Audit 2026-10-22).
        ks_grund = ("KS_MAIN_ROOT gesetzt, aber dort keine "
                    "config/otel_collector.yaml: %s" % kandidat)
    kwargs = {}
    if os.name == "nt":
        # Kein aufblitzendes Konsolenfenster fuer die Nebenabfrage.
        kwargs["creationflags"] = getattr(
            subprocess, "CREATE_NO_WINDOW", 0x08000000)
    git_grund = None
    try:
        res = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=str(REPO_ROOT), stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=GIT_WORKTREE_TIMEOUT, **kwargs)
    except (OSError, subprocess.SubprocessError) as fehler:
        res = None
        git_grund = "%s: %s" % (type(fehler).__name__, fehler)
    if res is not None and res.returncode == 0:
        for zeile in res.stdout.splitlines():
            if zeile.startswith("worktree "):
                pfad = zeile[len("worktree "):].strip()
                if pfad:
                    return Path(pfad)
    if git_grund is None:
        if res is None:
            git_grund = "git-Abfrage ohne Ausgabe"
        elif res.returncode != 0:
            git_grund = ("git worktree list endete mit Rueckgabewert %d"
                         % res.returncode)
        else:
            git_grund = "keine worktree-Zeile in der git-Ausgabe"
    if not _haupt_ordner_gemeldet:
        _haupt_ordner_gemeldet = True
        if ks_grund:
            kopf = "Hauptordner nicht ermittelbar - %s" % ks_grund
            if git_grund:
                kopf += "; git: %s" % git_grund
        else:
            kopf = "Hauptordner nicht ermittelbar (git): %s" % git_grund
        sys.stderr.write(
            "[otel_collector] %s - es wird mit dem eigenen Ordner "
            "gearbeitet: %s\n" % (kopf, REPO_ROOT))
    return REPO_ROOT


HAUPT_ORDNER = _haupt_ordner()
"""Der ermittelte Hauptordner (main) — Bezugsort fuer alles Folgende."""

CONFIG_PATH = HAUPT_ORDNER / "config" / "otel_collector.yaml"
"""Konfigurations-Pfad im HAUPTORDNER — EIN Dienst fuer alle Sets.

Grund (W-OTELCOLLECTOR-MAIN-1): an __file__ verankert hiess "Konfiguration
des Arbeitsordners". Jedes Set startete damit seinen eigenen Dienst mit
seinem eigenen (womoeglich alten) Stand; die auf main veroeffentlichte
Fassung war im Betrieb nicht aktiv (belegt 2026-10-22). Deshalb zeigen
Konfiguration, Zustand und Log auf den Hauptordner, egal wer das Skript
aus welchem Worktree aufruft."""

import wurzeln as _wurzeln  # noqa: E402 (E5d-3 #1399: Wegwerf-Ort zentral ueber runtime_pfad)
STATE_DIR = _wurzeln.runtime_pfad(HAUPT_ORDNER, "temp_reports")
PID_PATH = STATE_DIR / "otelcol.pid"
LOG_PATH = STATE_DIR / "otelcol.log"
"""_runtime/temp_reports/ am Wurzel-Ordner ist der gitignorierte Wegwerf-Ort
(SYS-REPO-RUNTIME-01) — PID-Datei und Log gehoeren zum EINEN Dienst, also
liegen auch sie im Hauptordner."""


import ks_paths  # noqa: E402 (Nachbar-Modul aus scripts/ wie wurzeln; #3236)
from start_hilfe import verborgen_kwargs  # noqa: E402 (Fenster-Verbot; #5245)

DEFAULT_EXE = ks_paths.user_home_fs() + "/tools/otelcol/otelcol-contrib.exe"
"""Installierter Standort des fremden Programms (v0.158.0, gemessen) — Standard
aus `ks_paths.user_home_fs()` gebildet (#3236): kein fester Benutzerordner mehr,
der Standort folgt dem Benutzerkonto. Ueberschreibbar per Umgebungs-Variable
KS_OTELCOL_EXE (bleibt vorrangig; siehe `_exe`)."""


DEFAULT_EXE_POSIX = "~/tools/otelcol/otelcol-contrib"
"""Pfad-Vorgabe unter POSIX (Linux-Programm, ohne `.exe`). Ueberschreibbar per
KS_OTELCOL_EXE; zusaetzlich gilt ein Treffer von `otelcol-contrib` auf dem PATH. Das
Programm wird hier nicht geladen: fehlt es, meldet `ensure_dienst` "fehlschlag" wie bisher."""


def _exe():
    vorgabe = os.environ.get("KS_OTELCOL_EXE", "").strip()
    if vorgabe:
        return vorgabe
    if os.name == "nt":
        return DEFAULT_EXE
    import shutil
    im_pfad = shutil.which("otelcol-contrib")
    if im_pfad and not im_pfad.startswith("/mnt/"):
        return im_pfad
    return os.path.expanduser(DEFAULT_EXE_POSIX)


def _pid_lesen():
    """PID aus der PID-Datei, oder None (fehlt/unlesbar/kaputt)."""
    try:
        return int(PID_PATH.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def _prozess_lebt(pid):
    """Lebt ein Prozess mit dieser PID? (Zahlen-Check, kein Namen-Check —
    die PID-Datei schreibt nur dieses Skript, Kollision ist nicht der
    Normalfall.)"""
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        # PROCESS_QUERY_LIMITED_INFORMATION
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _laeuft():
    """(pid, laeuft?) — laeuft nur, wenn PID-Datei UND Prozess da sind."""
    pid = _pid_lesen()
    return pid, bool(pid and _prozess_lebt(pid))


def _zerlegen(zeile):
    """Eine Windows-Kommandozeile in Woerter zerlegen (nur Anfuehrungszeichen).

    Bewusst KEIN `shlex`: auf Windows sind Backslashes Pfadtrenner, shlex
    wuerde sie als Escapes fressen. Doppelte und einfache Anfuehrungszeichen
    werden zusammengehalten, alles andere an Leerraum getrennt.
    """
    woerter, aktuell, quote = [], [], None
    for zeichen in zeile:
        if quote is not None:
            if zeichen == quote:
                quote = None
            else:
                aktuell.append(zeichen)
        elif zeichen in ("'", '"'):
            quote = zeichen
        elif zeichen.isspace():
            if aktuell:
                woerter.append("".join(aktuell))
                aktuell = []
        else:
            aktuell.append(zeichen)
    if aktuell:
        woerter.append("".join(aktuell))
    return woerter


def _config_aus_kommandozeile(zeile):
    """Der Pfad hinter `--config` einer Kommandozeile, oder None.

    Nimmt NUR diesen einen Wert — keine weiteren Prozess-Daten.
    """
    woerter = _zerlegen(zeile)
    for stelle, wort in enumerate(woerter):
        if wort == "--config" and stelle + 1 < len(woerter):
            return woerter[stelle + 1]
        if wort.startswith("--config="):
            pfad = wort.split("=", 1)[1]
            return pfad or None
    return None


def _laufende_konfiguration():
    """Welche Konfiguration benutzt der LAUFENDE Dienst? Pfad oder None.

    None heisst "keine Aussage" (andere Plattform, Abfrage gescheitert/zu
    langsam, kein Prozess gefunden) — der Aufrufer behandelt das als "nicht
    ermittelbar" und bricht nie ab. Auf Windows fragt die CIM-Schnittstelle
    nach der Kommandozeile von `otelcol-contrib.exe` und liest daraus
    ausschliesslich den `--config`-Pfad (W-OTELCOLLECTOR-MAIN-1).

    Ohne diese Abfrage prueften `status` und `ensure` nur "antwortet
    jemand" — ein fremd gestarteter Dienst mit alter Konfiguration sah damit
    gesund aus, obwohl die veroeffentlichte Fassung nicht lief.
    """
    if os.name != "nt":
        return None
    befehl = ('Get-CimInstance Win32_Process -Filter '
              '"Name=\'otelcol-contrib.exe\'" '
              '| Select-Object -ExpandProperty CommandLine')
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", befehl],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=PS_TIMEOUT,
            # Kein aufblitzendes Konsolenfenster (nur Windows erreicht das).
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    for zeile in res.stdout.splitlines():
        pfad = _config_aus_kommandozeile(zeile)
        if pfad:
            return pfad
    return None


def _laufende_einstellung():
    """(Konfigurationspfad, Startzeit UTC) genau eines Windows-Dienstes.

    Keine Aussage bei mehreren Prozessen, Abfragefehler oder anderer Plattform.
    DIENST_PRUEF_TIMEOUT_S (30 s) laesst die einmalige Abfrage beim Landen
    auch nach Rechnerlast antworten; erst danach gilt nicht feststellbar.
    Andere CIM-Abfragen behalten PS_TIMEOUT (2 s).
    Es werden weder Umgebung noch weitere Kommandozeilenwerte ausgegeben.
    """
    if os.name != "nt":
        return None
    import json
    from datetime import datetime
    befehl = ('@(Get-CimInstance Win32_Process -Filter '
              '"Name=\'otelcol-contrib.exe\'" | ForEach-Object { '
              '[pscustomobject]@{CommandLine=$_.CommandLine; '
              'Start=$_.CreationDate.ToUniversalTime().ToString("o")} }) '
              '| ConvertTo-Json -Compress')
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", befehl],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=DIENST_PRUEF_TIMEOUT_S,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        if res.returncode != 0:
            return None
        daten = json.loads(res.stdout)
        if isinstance(daten, dict):  # PowerShell entfaltet ein einziges Objekt.
            daten = [daten]
        if not isinstance(daten, list) or len(daten) != 1:
            return None
        if (not isinstance(daten[0], dict) or
                not isinstance(daten[0].get("CommandLine"), str) or
                not isinstance(daten[0].get("Start"), str)):
            return None
        pfad = _config_aus_kommandozeile(daten[0]["CommandLine"])
        zeit = datetime.fromisoformat(daten[0]["Start"].replace("Z", "+00:00"))
        if not pfad or zeit.tzinfo is None:
            return None
        return Path(pfad), zeit.timestamp()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def schritt_aktiv(name):
    """Kennt die laufende Einstellung den aktiven Schritt UND ist sie frisch?

    Nur Lesen, kein Start/Neustart. False heisst auch nicht feststellbar.
    Der Konfigurationspfad allein genuegt nicht: der Dienst liest nur beim
    Start. Deshalb Prozessstart strikt nach Datei-mtime, mit Gegenprobe nach
    dem Lesen. Ein definierter, aber nicht eingebundener Prozessor gilt nicht.
    """
    try:
        import yaml
    except ImportError:
        return False
    stand = _laufende_einstellung()
    if stand is None:
        return False
    pfad, gestartet = stand
    try:
        vorher = pfad.stat().st_mtime_ns
        config = yaml.safe_load(pfad.read_text(encoding="utf-8"))
        nachher = pfad.stat().st_mtime_ns
        return (vorher == nachher and gestartet > nachher / 1e9
                and name in config["processors"]
                and name in config["service"]["pipelines"]["traces/langfuse"]["processors"])
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError):
        return False


def _gleicher_pfad(einer, anderer):
    """Zeigen zwei Pfad-Angaben auf dieselbe Datei? (nur Text-Vergleich)

    Kein `resolve()`: der laufende Dienst kann einen Pfad nennen, den es aus
    dieser Sicht nicht (mehr) gibt — dann zaehlt trotzdem der Text.
    Windows: Gross/Klein und `/` gegen `\\` sind egal.
    """
    try:
        return (os.path.normcase(os.path.abspath(str(einer)))
                == os.path.normcase(os.path.abspath(str(anderer))))
    except (OSError, ValueError):
        return str(einer) == str(anderer)


def _fremde_konfiguration():
    """Laeuft der Dienst mit einer ANDEREN Konfiguration als CONFIG_PATH?

    Rueckgabe: (bool, pfad_oder_None). False, wenn keine Aussage moeglich ist
    — "nicht ermittelbar" ist kein "fremd" (fail-open, keine falsche
    Anschuldigung).
    """
    laufend = _laufende_konfiguration()
    if not laufend:
        return False, None
    return not _gleicher_pfad(laufend, CONFIG_PATH), laufend


EMPFAENGER_HOST = "127.0.0.1"
EMPFAENGER_PORT = 4318
"""Empfangs-Adresse des OTLP/HTTP-Empfaengers aus config/otel_collector.yaml.
Ueberschreibbar per KS_OTEL_COLLECTOR_ENDPOINT — dieselbe Variable, die
cli_adapter.py fuer die Kind-Telemetrie liest: EINE Quelle, zwei Leser."""

ERREICHBAR_TIMEOUT = 1.0
"""Wie lange ein Erreichbarkeits-Griff hoechstens wartet (Sekunden).
Wert: 1,0 · Quelle: Vorgabe — localhost antwortet sofort oder gar nicht
(lauscht jemand, ist der Verbindungsaufbau sofort da; verweigert wird er
sofort) · Konsequenz: ein Dienst, der laenger braucht, gilt als NICHT
erreichbar; status/ensure melden das dann ehrlich als 'antwortet nicht'."""

ENSURE_WARTE_S = 3.0
"""Wie lange `ensure` nach dem Start hoechstens auf das Horchen wartet.
Wert: 3,0 · Quelle: ⚠ BAUCH (der Collector liest beim Start nur seine
Konfiguration und oeffnet die Ports — Messung liegt nicht vor) · Konsequenz zu
klein: ein gesunder Start wuerde als Fehlschlag gemeldet; zu gross: ein
kaputter Start wird erst spaeter gemeldet. Kein Waechter — danach ist Schluss,
das Ergebnis wird gemeldet, nichts laeuft weiter.
Die Gesamtfrist (Pruefung + Start + Warten = pruef_timeout + warte_s) gilt ab
dem Eintritt in `ensure_dienst` und SCHLIESST DEN START-AUFRUF EIN — ein
haengender Start (z. B. blockiertes Dateisystem beim Oeffnen der Log-Datei
auf G:) darf den Lauf nicht laenger festhalten als die benannte Grenze."""


def _empfaenger():
    """(host, port) der Empfangs-Adresse — Umgebungs-Vorgabe schlaegt Konstante."""
    basis = os.environ.get("KS_OTEL_COLLECTOR_ENDPOINT", "").strip()
    if basis:
        teile = urlsplit(basis if "//" in basis else "//" + basis)
        return (teile.hostname or EMPFAENGER_HOST,
                teile.port or EMPFAENGER_PORT)
    return EMPFAENGER_HOST, EMPFAENGER_PORT


def erreichbar(host=None, port=None, timeout=ERREICHBAR_TIMEOUT):
    """Antwortet die Empfangs-Adresse WIRKLICH (TCP-Verbindung)? True/False.

    W-LANGSTACK-E1B-2: die PID-Datei allein ist kein Gesundheits-Bild — eine
    verwaiste PID-Datei oder ein haengender Prozess saehen sonst 'gesund' aus,
    waehrend die Mitschrift still leer bleibt (belegt: ueber zwei Stunden null
    opencode.*-Eintraege bei laufenden Laeufen). host/port ueberschreibbar
    (Tests: freier Port auf 127.0.0.1, kein Netz nach aussen). Diese Funktion
    wirft NIE — ein Pruef-Fehler (Adresse unlesbar) meldet 'nicht erreichbar',
    denn beides heisst fuer den Aufrufer dasselbe: dahinter kommt nichts an.
    """
    try:
        if host is None or port is None:
            host, port = _empfaenger()
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def pruefe_dienst():
    """Read-only proof: the listener at the destination owns CONFIG_PATH.

    No PID file, lifecycle action or process-wide name search is evidence.
    DIENST_PRUEF_TIMEOUT_S bounds each of the two queries; failure blocks E7.
    """
    result = {'zustand': 'nicht_ermittelbar', 'adresse': None, 'pid': None,
              'konfiguration': None, 'erwartete_konfiguration': str(CONFIG_PATH)}
    try:
        host, port = _empfaenger()
        result['adresse'] = f'http://[{host}]:{port}' if ':' in host else f'http://{host}:{port}'
        if host.lower() not in ('127.0.0.1', 'localhost', '::1'):
            return result
        if not erreichbar(host, port):
            result['zustand'] = 'nicht_erreichbar'
            return result
        if os.name != 'nt':
            return result
        # Query only the destination port, not the first collector process.
        options = {'stdin': subprocess.DEVNULL, 'capture_output': True, 'text': True,
                   'encoding': 'utf-8', 'errors': 'replace', 'timeout': DIENST_PRUEF_TIMEOUT_S}
        cp = subprocess.run(['powershell', '-NoProfile', '-Command',
                             (f'Get-NetTCPConnection -LocalPort {port} -State Listen '
                              '| Select-Object -ExpandProperty OwningProcess')], check=False, **options,
                            **verborgen_kwargs())
        if cp.returncode:
            return result
        pids = {int(p.strip()) for p in cp.stdout.splitlines() if p.strip()}
        if len(pids) != 1 or next(iter(pids)) <= 0:
            return result
        result['pid'] = pid = next(iter(pids))
        cp = subprocess.run(['powershell', '-NoProfile', '-Command',
                             ('Get-CimInstance Win32_Process -Filter '
                              f'"ProcessId={pid}" | Select-Object -ExpandProperty CommandLine')], check=False, **options,
                            **verborgen_kwargs())
        if cp.returncode:
            return result
        words = _zerlegen(cp.stdout.strip())
        if not words or Path(words[0]).name.lower() not in ('otelcol-contrib.exe', 'otelcol-contrib'):
            return result
        config = _config_aus_kommandozeile(cp.stdout.strip())
        if not config:
            return result
        result['konfiguration'] = config
        result['zustand'] = 'passt' if _gleicher_pfad(config, CONFIG_PATH) else 'fremd'
    except (OSError, ValueError, subprocess.SubprocessError):
        # Unreadable operating-system evidence is not permission to start.
        pass
    return result


def starte_dienst():
    """E1B-3: EIN Start-Versuch als Rueckgabewert — die EINE Start-Logik.

    Rueckgabe (Dict, NIE eine Ausnahme — jeder Fehlschlag ist ein Wert):
      {"zustand": "gestartet",  "pid": int,  "grund": None}
      {"zustand": "laeuft", "pid": int oder None, "grund": None} (lief schon)
      {"zustand": "laeuft_fremd", "pid": int oder None, "grund": str,
       "konfiguration": <pfad des laufenden Dienstes>}
      {"zustand": "fehlschlag", "pid": None, "grund": str}

    Der Start bleibt wie er ist: abgeloest vom Elternprozess, Ausgabe in die
    Log-Datei, PID-Datei. Der Dienst ueberlebt den Starter — das ist gewollt,
    er ist ein Dauerdienst, kein Kind des aufrufenden Laufs.
    """
    try:
        exe = _exe()
        if not Path(exe).is_file():
            return {"zustand": "fehlschlag", "pid": None,
                    "grund": "Programm nicht gefunden: %s (Vorgabe oder "
                             "KS_OTELCOL_EXE auf den Installationsort zeigen "
                             "lassen)" % exe}
        if not CONFIG_PATH.is_file():
            return {"zustand": "fehlschlag", "pid": None,
                    "grund": "Konfiguration fehlt: %s" % CONFIG_PATH}
        pid, laeuft = _laeuft()
        if erreichbar():
            fremd, laufend = _fremde_konfiguration()
            if fremd:
                return {"zustand": "laeuft_fremd",
                        "pid": pid if laeuft else None,
                        "grund": "%s (%s)" % (FREMD_GRUND, laufend),
                        "konfiguration": laufend}
            return {"zustand": "laeuft", "pid": pid if laeuft else None,
                    "grund": None}
        if laeuft:
            return {"zustand": "laeuft", "pid": pid, "grund": None}
        if PID_PATH.exists():
            # Verwaiste PID-Datei (Prozess weg) — aufraeumen, sonst blockt sie.
            PID_PATH.unlink()
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        log = open(LOG_PATH, "ab")  # Kind erbt den Handle; Eltern schliesst
        try:
            # env absichtlich NICHT gesetzt: das Kind ERBT die Umgebung des
            # Starters (dort steht LF_BASIC) — gewollt, einzige Stelle.
            # cwd fest auf STATE_DIR: der Sammler ist ein Dauerprozess und darf
            # nicht den Ticket-Ordner des Aufrufers halten (Windows sperrt das
            # Loeschen eines Arbeitsordners, #5245). Programm und Konfiguration
            # darum absolut, weil relative Pfade mit cwd anders aufgeloest wuerden.
            # Abgeloest vom Eltern-Konsolenfenster, kein eigenes Fenster
            # (Windows: CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW ueber die
            # gemeinsame Start-Hilfe; sonst eigene Sitzung).
            proc = subprocess.Popen(
                [os.path.abspath(exe), "--config",
                 os.path.abspath(str(CONFIG_PATH))],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                cwd=str(STATE_DIR.resolve()),
                start_new_session=os.name != "nt",
                **verborgen_kwargs(
                    getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)))
        finally:
            log.close()
        PID_PATH.write_text("%d\n" % proc.pid, encoding="ascii")
        return {"zustand": "gestartet", "pid": proc.pid, "grund": None}
    except Exception as exc:                                  # noqa: BLE001
        return {"zustand": "fehlschlag", "pid": None, "grund": str(exc)}


def cmd_start(_args):
    """Duenner Druck-Adapter um `starte_dienst` (eine Logik, zwei Zugaenge)."""
    erg = starte_dienst()
    if erg["zustand"] == "laeuft_fremd":
        print("otelcol laeuft mit fremder Konfiguration (%s) — kein zweiter "
              "Start; erst den laufenden Dienst beenden."
              % erg["konfiguration"])
        return 1
    if erg["zustand"] == "laeuft":
        print("otelcol laeuft bereits (PID %s) — nichts zu tun." % erg["pid"])
        return 0
    if erg["zustand"] == "gestartet":
        print("otelcol gestartet (PID %d). Log: %s" % (erg["pid"], LOG_PATH))
        return 0
    sys.stderr.write("FEHLER: Start fehlgeschlagen: %s\n" % erg["grund"])
    return 1


def cmd_stop(_args):
    pid, laeuft = _laeuft()
    if not laeuft:
        if PID_PATH.exists():
            PID_PATH.unlink()
        print("otelcol laeuft nicht — nichts zu tun.")
        return 0
    try:
        # Unter Windows ist SIGTERM ein TerminateProcess (hartes Ende). Der
        # Collector ist zustandslos fuer uns (Empfaenger/Weiterleiter) — ein
        # verlorener Rest-Batch ist der bewusst akzeptierte Preis der kleinen
        # Bauart (kein Waechter, Hans-Entscheid).
        os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        sys.stderr.write("FEHLER: Beenden fehlgeschlagen (PID %d): %s\n" % (pid, exc))
        return 1
    for _ in range(50):  # bis 5 s auf das Ende warten
        if not _prozess_lebt(pid):
            break
        time.sleep(0.1)
    if PID_PATH.exists():
        PID_PATH.unlink()
    print("otelcol beendet (PID %d)." % pid)
    return 0


def cmd_status(_args):
    pid, laeuft = _laeuft()
    if laeuft:
        print("otelcol laeuft (PID %d)." % pid)
    else:
        print("otelcol laeuft nicht.")
    host, port = _empfaenger()
    # Beide Seiten zeigen (E1B-2): Prozess UND Erreichbarkeit. Ein lebender
    # Prozess ohne antwortenden Empfaenger ist genau der stille Ausfall, gegen
    # den die Pruefung gebaut wurde.
    print("Empfaenger:    %s:%d — %s" % (
        host, port,
        "antwortet" if erreichbar(host, port) else "antwortet NICHT"))
    print("Konfiguration: %s" % CONFIG_PATH)
    # W-OTELCOLLECTOR-MAIN-1: "antwortet jemand" genuegt nicht — es muss der
    # Dienst mit UNSERER Konfiguration sein. Ein fremd gestarteter Dienst
    # (anderes Set, alter Stand) sieht sonst gesund aus, waehrend die
    # veroeffentlichte Fassung nicht laeuft.
    fremd, laufend = _fremde_konfiguration()
    if laufend is None:
        print("Laufende Konfiguration: nicht ermittelbar")
    elif fremd:
        print("Laufende Konfiguration: fremd: %s (weicht ab — dieser Dienst "
              "wird nicht neu gestartet)" % laufend)
    else:
        print("Laufende Konfiguration: %s" % laufend)
    print("Programm:      %s" % _exe())
    return 0


def ensure_dienst(pruef_timeout=ERREICHBAR_TIMEOUT, warte_s=ENSURE_WARTE_S):
    """W-LANGSTACK-E1B-3: die Ensure-Logik als importierbare Funktion.

    Antwortet der Empfaenger, passiert nichts; antwortet er nicht, genau EIN
    Start-Versuch ueber `starte_dienst`, dann begrenzt aufs Horchen warten.
    Kein Waechter, kein zweiter Versuch, keine Schleife ueber diesen einen
    Anlauf hinaus (Hans-Entscheid 2026-08-14 gilt unveraendert).

    Rueckgabe (Dict, NIE eine Ausnahme — jeder Fehlschlag ist ein Wert):
      {"zustand": "antwortet",   "gestartet": False, "grund": None}
      {"zustand": "gestartet",   "gestartet": True,  "grund": None}
      {"zustand": "fehlschlag",  "gestartet": bool,  "grund": str}
      {"zustand": "laeuft_fremd", "gestartet": False, "grund": FREMD_GRUND,
       "konfiguration": <pfad des laufenden Dienstes>}

    W-OTELCOLLECTOR-MAIN-1: antwortet der Dienst mit einer ANDEREN
    Konfiguration (anderes Set, alter Stand), ist das `laeuft_fremd` — und es
    wird NICHTS gestartet (ein zweiter Dienst wuerde nur um denselben Port
    streiten). Ist die laufende Konfiguration nicht ermittelbar, gilt wie
    bisher "antwortet" (fail-open, keine falsche Anschuldigung).

    Der Unterbefehl `ensure` und `cli_adapter._collector_sicherstellen` rufen
    BEIDE diese Funktion — eine Logik, zwei Zugaenge (Projekt-Regel).
    `pruef_timeout`/`warte_s` lassen den Aufrufer das Zeitbudget steuern;
    der Adapter reicht sein Lauf-Budget (COLLECTOR_ENSURE_BUDGET_S) herein.
    Die Frist (pruef_timeout + warte_s) gilt fuer den GESAMTEN Vorgang ab
    Eintritt — Pruefung plus Start plus Warten. Der Start-Aufruf selbst
    laeuft deshalb in einem Hintergrund-Faden, auf den nur bis zum Ablauf
    der Restfrist gewartet wird (siehe ENSURE_WARTE_S).
    """
    frist = time.monotonic() + pruef_timeout + warte_s
    try:
        host, port = _empfaenger()
        if erreichbar(host, port, timeout=pruef_timeout):
            # Wer antwortet da? Nur bei antwortendem Dienst wird gefragt — so
            # kostet die Abfrage (gemessen 0,375 s) keinen Start-Fenster-Anteil
            # im Fehlerfall und der Normalfall bleibt eine Frage.
            fremd, laufend = _fremde_konfiguration()
            if fremd:
                return {"zustand": "laeuft_fremd", "gestartet": False,
                        "grund": FREMD_GRUND, "konfiguration": laufend}
            return {"zustand": "antwortet", "gestartet": False, "grund": None}
        # Der Start kann haengen (die Log-Datei liegt auf G: — ein blockiertes
        # Dateisystem haelt schon das Oeffnen fest, bevor der Prozess startet).
        # Deshalb laeuft er in einem Daemon-Faden und es wird nur bis zum
        # Frist-Ablauf auf ihn gewartet. Daemon: der ueberzaehlige Faden darf
        # den Aufrufer und das Programm-Ende nicht aufhalten.
        kasten = {}

        def _start_im_hintergrund():
            try:
                kasten["wert"] = starte_dienst()
            except Exception as exc:                          # noqa: BLE001
                kasten["fehler"] = exc

        faden = threading.Thread(target=_start_im_hintergrund, daemon=True)
        faden.start()
        faden.join(timeout=max(0.0, frist - time.monotonic()))
        if faden.is_alive():
            return {"zustand": "fehlschlag", "gestartet": False,
                    "grund": "Start ueberschritt die Frist (%.1f s) — der "
                             "Start-Aufruf kehrte nicht zurueck (z. B. "
                             "blockiertes Dateisystem beim Oeffnen der "
                             "Log-Datei: %s)" % (pruef_timeout + warte_s,
                                                 LOG_PATH)}
        if "fehler" in kasten:
            raise kasten["fehler"]
        start = kasten["wert"]
        if start["zustand"] == "laeuft_fremd":
            return {"zustand": "laeuft_fremd", "gestartet": False,
                    "grund": FREMD_GRUND,
                    "konfiguration": start["konfiguration"]}
        if start["zustand"] == "fehlschlag":
            return {"zustand": "fehlschlag", "gestartet": False,
                    "grund": start["grund"]}
        # Der Dienst braucht einen Moment, bis er horcht — begrenzt warten,
        # dann messen und das Ergebnis melden (kein Dauer-Aufsicht dahinter).
        # "laeuft" (Prozess da, Empfaenger stumm) bekommt denselben begrenzten
        # Griff wie ein frischer Start; danach wird ehrlich gemeldet. Die
        # Warte-Logik bleibt wie sie ist — nur die Restfrist zaehlt ab
        # Eintritt, nicht ab Start-Ende.
        while time.monotonic() < frist:
            if erreichbar(host, port, timeout=0.2):
                return {"zustand": "gestartet",
                        "gestartet": start["zustand"] == "gestartet",
                        "grund": None}
            time.sleep(0.1)
        return {"zustand": "fehlschlag",
                "gestartet": start["zustand"] == "gestartet",
                "grund": "Empfaenger %s:%d antwortet nach dem Start nicht — "
                         "Log pruefen: %s" % (host, port, LOG_PATH)}
    except Exception as exc:                                  # noqa: BLE001
        return {"zustand": "fehlschlag", "gestartet": False, "grund": str(exc)}


def cmd_ensure(_args):
    """W-LANGSTACK-E1B-2/3: duenner Druck-Adapter um `ensure_dienst`.

    Rueckgabe 0, wenn der Dienst danach mit UNSERER Konfiguration antwortet
    (ob er schon lief oder neu gestartet wurde); 1 bei echtem Fehlschlag und
    bei fremder laufender Konfiguration (W-OTELCOLLECTOR-MAIN-1: dann wird
    nichts angefasst). Genau EIN Griff je Aufruf."""
    host, port = _empfaenger()
    erg = ensure_dienst()
    if erg["zustand"] == "antwortet":
        print("otelcol antwortet auf %s:%d — nichts zu tun." % (host, port))
        return 0
    if erg["zustand"] == "gestartet":
        print("otelcol gestartet und erreichbar (%s:%d)." % (host, port))
        return 0
    if erg["zustand"] == "laeuft_fremd":
        sys.stderr.write(
            "LAEUFT MIT FREMDER KONFIGURATION: %s — nicht angefasst (%s). "
            "Erwartet: %s\n" % (erg.get("konfiguration"), erg["grund"],
                                CONFIG_PATH))
        return 1
    sys.stderr.write("FEHLER: otelcol-ensure fehlgeschlagen: %s\n" % erg["grund"])
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Betriebsmechanik fuer den OTel-Collector-Uebersetzer "
                    "(start/stop/status — kein Waechter, kein Auto-Neustart).")
    sub = parser.add_subparsers(dest="befehl", required=True)
    sub.add_parser("start", help="Dienst im Hintergrund starten (idempotent)")
    sub.add_parser("stop", help="Dienst beenden und PID-Datei entfernen")
    sub.add_parser("status", help="Prozess UND Erreichbarkeit + Konfig-Pfad "
                                  "+ laufende Konfiguration")
    sub.add_parser("ensure", help="antwortet der Dienst: nichts tun; sonst: "
                                  "EIN Start-Versuch, Ergebnis melden")
    args = parser.parse_args(argv)
    return {"start": cmd_start, "stop": cmd_stop, "status": cmd_status,
            "ensure": cmd_ensure}[args.befehl](args)


if __name__ == "__main__":
    sys.exit(main())
