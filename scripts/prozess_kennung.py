#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prozess-Kennung — "laeuft dieser Lauf noch?" an EINER Stelle
(SYS-SCHLANK-01 W-ABBAU-3 E2; Bauplan
archivierter Bauplan SYS-SCHLANK-01_W-ABBAU-3).

Lebend-Pruefung, echte Startzeit, Prozess-Identitaet (Windows: ctypes im
eigenen Prozess) und der Drei-Zustands-Klassifikator `_marker_target_status`
wohnten bisher im Sperrtafel-Modul. Sie ziehen hierher, damit der
Graph-Starter sie ohne das Alt-Modul ruft; das Sperrtafel-Modul holte die Namen per
Rueck-Import von hier (Schnitt-Regel 1), Aufrufer dort bleiben unveraendert.

Patch-Hinweis: Die Helfer rufen sich hier gegenseitig ueber DIESES Modul.
Ein Test, der z. B. das Verhalten von `_marker_target_status` ueber
`_pid_alive`/`_pid_start_time_iso` steuern will, patcht `prozess_kennung`,
nicht aus dem Sperrtafel-Modul.

ZIRKEL-FREI: stdlib; optionales psutil erst im Fehler-5-Stoppzweig.
Kein Konsument wird von hier importiert.
"""
from __future__ import annotations

import math
import os
import re
import subprocess
import time
from datetime import UTC, datetime, timedelta, timezone


# ---------------------------------------------------------------------------
# W-GRAPH-1b — Absturz-Merker-Hilfsfunktionen (plattformneutral, best-effort).
# Muster fuer den Prozessbaum-Kill uebernommen aus cli_adapter._kill_tree
# (Windows taskkill /T, POSIX killpg/SIGKILL); hier PID-basiert statt
# Popen-Objekt-basiert, weil cleanup den Prozess nur aus dem Lock-Entry kennt,
# nicht aus einem eigenen Popen-Handle.
# ---------------------------------------------------------------------------

def _pid_alive(pid):
    """Drei-Zustand (W-GRAPH-1b-Nachbesserung Fix 7, Kimi-K3-Fund + Router-
    Nachvollzug, Runde 2): True = Prozess existiert nachweislich noch. False =
    Prozess existiert nachweislich NICHT (mehr) — der Lookup selbst lief sauber
    durch und fand ihn nicht. None = der Lookup-VERSUCH selbst ist gescheitert
    (Windows-Abfrage am Prozess-Griff, seit W8-E4 ohne tasklist, bzw. os.kill lieferte einen Fehler, den wir nicht als 'PID nicht
    gefunden' deuten koennen) -> UNBEKANNT, ausdruecklich NICHT 'tot'. Vorher
    fiel ein gescheiterter Check faelschlich auf False ('tot') zurueck — die
    falsche Fail-Richtung: ein Check-Fehler bedeutet 'wir wissen es nicht',
    nie 'der Prozess ist sicher weg'. Aufrufer (_marker_target_status,
    cmd_cleanup-Kill-Verifikation) behandeln None IMMER wie den unsicheren
    Zweig (nie wie 'dead')."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return _win_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # existiert, aber uns gehoert er nicht -> trotzdem "lebt"
    except OSError:
        return None  # Check selbst gescheitert -> unbekannt, NICHT 'tot'
    return True


def _win_pid_alive(pid):
    """W8-E4: Windows-Zweig von `_pid_alive` OHNE Zweitprozess (kein tasklist). Zustand am
    Prozess-Objekt: `WaitForSingleObject(Griff, 0)` — signalisiert = beendet (False),
    Zeitueberschreitung = laeuft (True); der Exit-Code wird NICHT gelesen (ein Prozess, der mit
    259 = STILL_ACTIVE endet, gilt als beendet). Kein Griff: nur der Fehlercode 87
    (ERROR_INVALID_PARAMETER = Prozess existiert nicht) ergibt False, jeder andere Fehler
    (z. B. 5 Zugriff verweigert) None. Jeder Fehler an der Windows-Grenze -> None, nie False."""
    try:
        api = _win_api()
        handle = _win_handle(pid, _SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION)
        if not handle:
            return False if api["c"].get_last_error() == _FEHLER_PROZESS_UNBEKANNT else None
        try:
            ergebnis = api["k"].WaitForSingleObject(handle, 0)
        finally:
            api["k"].CloseHandle(handle)
    except Exception:                                         # noqa: BLE001
        return None   # Windows-Zugriff gescheitert -> unbekannt, NICHT 'tot'
    if ergebnis == _WAIT_OBJECT_0:
        return False
    if ergebnis == _WAIT_TIMEOUT:
        return True
    return None


def _kill_pid_tree(pid) -> bool:
    """Best-effort Kill des Prozessbaums einer PID. True = Kill-Befehl sauber
    abgesetzt (kein Beleg, dass der Prozess danach tatsaechlich tot ist —
    Aufrufer prueft das ueber _pid_alive erneut, wenn noetig)."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        r = subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)],
                           capture_output=True)
        return r.returncode == 0
    import signal
    try:
        os.killpg(pid, signal.SIGKILL)
        return True
    except Exception:
        try:
            os.kill(pid, signal.SIGKILL)
            return True
        except Exception:
            return False


# ---------------------------------------------------------------------------
# W-GRAPH-RUNNER-ROT-1 (E1/E2) — EINE ctypes-Umsetzung fuer Prozess-Identitaet,
# Startzeit und Kinder einer PID. Kein Zweitprozess (kein tasklist/PowerShell):
# OpenProcess/GetProcessTimes/QueryFullProcessImageNameW und
# CreateToolhelp32Snapshot laufen im eigenen Prozess. Fehler an der
# Windows-API-Grenze liefern None — die Aufrufer melden dann LAUT "nicht
# sicher", nie einen stillen Ersatzwert.
# ---------------------------------------------------------------------------
_TH32CS_SNAPPROCESS = 0x00000002
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
#: W8-E4 (Windows-SDK-Werte): Recht zum Warten am Griff; Rueckgaben von WaitForSingleObject;
#: Fehlercode „Prozess existiert nicht“ von OpenProcess (ERROR_INVALID_PARAMETER).
_SYNCHRONIZE = 0x00100000
_WAIT_OBJECT_0 = 0x00000000
_WAIT_TIMEOUT = 0x00000102
_FEHLER_PROZESS_UNBEKANNT = 87
#: FILETIME zaehlt 100-ns-Schritte seit 1601-01-01 UTC (Windows-Epoche).
_FILETIME_EPOCHE = datetime(1601, 1, 1, tzinfo=timezone.utc)

#: Die gecachte ctypes-Fassade (kernel32 + PROCESSENTRY32W). None = noch nicht
#: geladen; auf POSIX wird sie nie gebraucht.
_WIN_API = None


def _win_api():
    """Die EINE ctypes-Fassade von kernel32 mit festen Prototypen (gecacht)."""
    global _WIN_API
    if _WIN_API is not None:
        return _WIN_API
    import ctypes
    from ctypes import wintypes as w

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", w.DWORD),
            ("cntUsage", w.DWORD),
            ("th32ProcessID", w.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),   # ULONG_PTR
            ("th32ModuleID", w.DWORD),
            ("cntThreads", w.DWORD),
            ("th32ParentProcessID", w.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", w.DWORD),
            ("szExeFile", w.WCHAR * 260),
        ]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, args, result in (
        ("OpenProcess", [w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
        ("CloseHandle", [w.HANDLE], w.BOOL),
        ("WaitForSingleObject", [w.HANDLE, w.DWORD], w.DWORD),
        ("TerminateProcess", [w.HANDLE, w.UINT], w.BOOL),
        ("GetProcessTimes", [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4, w.BOOL),
        ("QueryFullProcessImageNameW", [w.HANDLE, w.DWORD, w.LPWSTR,
                                       ctypes.POINTER(w.DWORD)], w.BOOL),
        ("CreateToolhelp32Snapshot", [w.DWORD, w.DWORD], w.HANDLE),
        ("Process32FirstW", [w.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)], w.BOOL),
        ("Process32NextW", [w.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)], w.BOOL),
    ):
        fn = getattr(k, name)
        fn.argtypes, fn.restype = args, result
    _WIN_API = {"c": ctypes, "w": w, "k": k, "entry": _PROCESSENTRY32W}
    return _WIN_API


def _win_handle(pid, zugriff=_PROCESS_QUERY_LIMITED_INFORMATION):
    """OpenProcess-Handle oder None (Prozess weg / Zugriff verweigert)."""
    if os.name != "nt" or not isinstance(pid, int) or pid <= 0:
        return None
    handle = _win_api()["k"].OpenProcess(zugriff, False, pid)
    return handle or None


def _win_start_filetime(handle):
    """Rohe Start-FILETIME (100-ns-Schritte seit 1601, UTC) eines offenen
    Handles; None, wenn GetProcessTimes scheitert. Der Rohwert bleibt absichtlich
    VOR jeder Umrechnung in ISO — der Paar-Vergleich braucht die 100-ns-Auflösung."""
    api = _win_api()
    w = api["w"]
    zeiten = [w.FILETIME() for _ in range(4)]
    if not api["k"].GetProcessTimes(handle, *(api["c"].byref(t) for t in zeiten)):
        return None
    return (zeiten[0].dwHighDateTime << 32) | zeiten[0].dwLowDateTime


def _win_bild(handle):
    """Vollpfad des Prozess-Bildes (normcase/realpath) eines offenen Handles
    oder None."""
    api = _win_api()
    c, w = api["c"], api["w"]
    # 32768 WCHAR: Windows-Maximalpfad, kein stilles Abschneiden.
    bild = c.create_unicode_buffer(32768)
    laenge = w.DWORD(len(bild))
    if not api["k"].QueryFullProcessImageNameW(handle, 0, bild, c.byref(laenge)):
        return None
    return os.path.normcase(os.path.realpath(bild.value))


def _win_prozess_identitaet(handle):
    """(FILETIME-Rohwert der Startzeit, Bild-Pfad) eines offenen Handles oder
    None. DIE eine Identitaets-Umsetzung fuer Sperrtafel und Graph-Starter."""
    ticks = _win_start_filetime(handle)
    if ticks is None:
        return None
    bild = _win_bild(handle)
    if bild is None:
        return None
    return ticks, bild


def _win_kind_pid(eltern_pid, erlaubte_bilder, nach_filetime):
    """Kind von `eltern_pid` aus der Prozessliste: (PID, FILETIME-Rohwert) oder
    None. Ein Kandidat zaehlt nur, wenn sein Bild in `erlaubte_bilder` liegt UND
    seine Startzeit auf dem FILETIME-Rohwert ECHT nach `nach_filetime` liegt
    (Gleichstand zaehlt NICHT). Kein Fund -> None; der Aufrufer meldet dann laut
    "nicht sicher bestimmbar" und raet keine Nummer."""
    if (os.name != "nt" or not isinstance(eltern_pid, int) or eltern_pid <= 0
            or not isinstance(nach_filetime, int)):
        return None
    api = _win_api()
    c, k = api["c"], api["k"]
    if isinstance(erlaubte_bilder, (set, frozenset, list, tuple)):
        roh = erlaubte_bilder
    else:
        roh = [erlaubte_bilder]
    erlaubt = {os.path.normcase(os.path.realpath(b)) for b in roh}
    schnappschuss = k.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not schnappschuss or schnappschuss == c.c_void_p(-1).value:
        return None
    treffer = []
    try:
        eintrag = api["entry"]()
        eintrag.dwSize = c.sizeof(eintrag)
        ok = k.Process32FirstW(schnappschuss, c.byref(eintrag))
        while ok:
            if eintrag.th32ParentProcessID == eltern_pid:
                kind_pid = int(eintrag.th32ProcessID)
                if kind_pid > 0:
                    handle = _win_handle(kind_pid)
                    if handle:
                        try:
                            ident = _win_prozess_identitaet(handle)
                        finally:
                            k.CloseHandle(handle)
                        if ident is not None:
                            ticks, bild = ident
                            if bild in erlaubt and ticks > nach_filetime:
                                treffer.append((kind_pid, ticks))
            ok = k.Process32NextW(schnappschuss, c.byref(eintrag))
    finally:
        k.CloseHandle(schnappschuss)
    if not treffer:
        return None
    return min(treffer, key=lambda t: t[1])


def _win_eltern_pid(pid):
    """Eltern-Nummer (`th32ParentProcessID`) einer PID aus der Prozessliste oder
    None. Gleiche Quelle wie `_win_kind_pid`; das Eltern-Feld bleibt auch nach
    dem Ende des Eltern-Prozesses stehen und ist darum beim Wieder-Oeffnen eines
    Kindes lesbar (W-GRAPH-RUNNER-ROT-1 A1). None heisst "nicht bestaetigbar" —
    der Aufrufer behandelt das laut, nie als Freigabe."""
    if (os.name != "nt" or not isinstance(pid, int) or pid <= 0):
        return None
    api = _win_api()
    c, k = api["c"], api["k"]
    schnappschuss = k.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not schnappschuss or schnappschuss == c.c_void_p(-1).value:
        return None
    try:
        eintrag = api["entry"]()
        eintrag.dwSize = c.sizeof(eintrag)
        ok = k.Process32FirstW(schnappschuss, c.byref(eintrag))
        while ok:
            if int(eintrag.th32ProcessID) == pid:
                eltern = int(eintrag.th32ParentProcessID)
                return eltern if eltern > 0 else None
            ok = k.Process32NextW(schnappschuss, c.byref(eintrag))
    finally:
        k.CloseHandle(schnappschuss)
    return None


def _win_letzter_ntstatus():
    """Windows-Grundcode des letzten Versuchs oder None (nur Diagnose)."""
    # RtlGetLastNtStatus steht nicht in der Microsoft-Doku, dient nur der
    # Meldung und entscheidet nie.
    try:
        import ctypes
        funktion = ctypes.windll.ntdll.RtlGetLastNtStatus
        funktion.argtypes = []
        funktion.restype = ctypes.c_long
        return funktion() & 0xFFFFFFFF  # NTSTATUS ist ein 32-Bit-Grundcode.
    except Exception:
        return None


def _win_prozess_eintrag(pid):
    """(Eltern-PID, Name, Fadenzahl) aus frischem Toolhelp-Snapshot oder None."""
    try:
        if os.name != "nt" or not isinstance(pid, int) or pid <= 0:
            return None
        api = _win_api()
        c, k = api["c"], api["k"]
        snapshot = k.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == c.c_void_p(-1).value:
            return None
        try:
            eintrag = api["entry"]()
            eintrag.dwSize = c.sizeof(eintrag)
            ok = k.Process32FirstW(snapshot, c.byref(eintrag))
            while ok:
                if int(eintrag.th32ProcessID) == pid:
                    return (int(eintrag.th32ParentProcessID), eintrag.szExeFile,
                            int(eintrag.cntThreads))
                ok = k.Process32NextW(snapshot, c.byref(eintrag))
        finally:
            k.CloseHandle(snapshot)
    except Exception:
        return None
    return None


def _pid_start_time_iso(pid):
    """Best-effort: echte Prozess-Startzeit (ISO-8601, UTC) einer PID — PID-Reuse-
    Schutz (W-GRAPH-1b-Nachbesserung, GPT-5.6-sol + GLM-5.2 unabhaengig gefunden).
    None wenn nicht ermittelbar (Prozess weg / API-Fehler) — Aufrufer behandelt
    None IMMER als 'nicht sicher', NIE als Freigabe zum Kill/Ersetzen.

    Windows (W-GRAPH-RUNNER-ROT-1 E2): OpenProcess + GetProcessTimes ueber
    ctypes im EIGENEN Prozess — kein PowerShell-Zweitprozess und damit auch
    keine Zehn-Sekunden-Frist mehr, die unter Last falsch rot wurde."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    if os.name == "nt":
        handle = _win_handle(pid)
        if not handle:
            return None
        try:
            ticks = _win_start_filetime(handle)
        finally:
            _win_api()["k"].CloseHandle(handle)
        if ticks is None or ticks <= 0:
            return None
        try:
            return (_FILETIME_EPOCHE
                    + timedelta(microseconds=ticks // 10)).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    # POSIX: /proc/<pid>/stat Feld 22 = Startzeit in Klock-Ticks seit Boot;
    # /proc/stat "btime" = Boot-Zeit als Unix-Epoch. Kein psutil-Import
    # (Ein-Werkzeug-Prinzip: keine neue Abhaengigkeit fuer eine Best-effort-Zahl).
    # Nebenfund Runde 3: das comm-Feld ("(...)") kann Leerzeichen/sogar weitere
    # Klammern enthalten (Kernel-Doku) -> ein naives .split() ueber die GANZE
    # Zeile wuerde dann die Feld-Indizes verschieben und still einen falschen
    # Wert liefern. Robust: hinter dem LETZTEN ')' abschneiden (alles danach
    # sind garantiert die numerischen Felder ab "state"), erst DANN splitten.
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            raw = f.read()
        after_comm = raw.rsplit(")", 1)[1]
        fields = after_comm.split()
        # fields[0] = state (Feld 3) ... starttime ist Feld 22 -> Index 22-3=19.
        starttime_ticks = int(fields[19])
        clk_tck = os.sysconf("SC_CLK_TCK")
        btime = None
        with open("/proc/stat", encoding="utf-8") as f:
            for line in f:
                if line.startswith("btime"):
                    btime = int(line.split()[1])
                    break
        if btime is None:
            return None
        epoch = btime + (starttime_ticks / clk_tck)
        return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()
    except (OSError, ValueError, IndexError):
        return None


# W-GRAPH-1b-Nachbesserung (Fix 6, GLM-5.2-Fund, P0 "keine stillen Limits"):
# 30s statt der urspruenglichen 120s. Herleitung: das Toleranzfenster deckt nur
# den Overhead zwischen "started_at wird geschrieben" (cmd_set_run_marker,
# direkt nach dem Popen-Start als eigener Subprozess-Aufruf) und der ECHTEN
# OS-Prozess-Startzeit — auf diesem System live gemessen ~1-2s (E2E-Test unten).
# 30s ist grosszuegiger Sicherheitsfaktor fuer langsamere/gedrosselte Umgebungen,
# bewusst NICHT die alten 120s: eine WEITE Toleranz zieht das Ergebnis Richtung
# "confirmed_same" — genau der Zustand, der die GEFAEHRLICHE Aktion (Kill)
# freigibt. Eng ist hier die fail-safere Richtung (Kimi-K3/GLM-5.2 Runde 2).
_RUN_MARKER_TOLERANCE_SECONDS = 30.0


def _marker_target_status(pid, started_at_iso, tolerance_seconds=_RUN_MARKER_TOLERANCE_SECONDS):
    """Drei-Zustands-Klassifikator (W-GRAPH-1b-Nachbesserung, PID-Reuse-Schutz —
    GPT-5.6-sol + GLM-5.2 unabhaengig gefunden, die einzige Uebereinstimmung
    beider Pruefer). Liefert GENAU EINEN von drei Strings:

      "dead"           PID lebt NACHWEISLICH NICHT (mehr) -> der urspruengliche
                       Lauf ist sicher vorbei. NORMALFALL nach sauberem/
                       abgestuerztem Abschluss -> Aufrufer darf den Merker OHNE
                       Kill-Versuch loeschen/ersetzen, KEIN Problem, KEINE
                       Meldungspflicht.
      "confirmed_same" PID lebt UND ihre echte Startzeit liegt im Toleranzfenster
                       um den gespeicherten started_at -> hoechstwahrscheinlich
                       derselbe Prozess, der den Merker gesetzt hat. EINZIGER
                       Zustand, der einen Kill bzw. eine harte "zweiter Lauf"-
                       Ablehnung rechtfertigt.
      "unsafe"         PID lebt (oder ihr Lebend-Status ist selbst nicht
                       ermittelbar, Fix 7), aber entweder (a) die echte
                       Startzeit weicht KLAR vom Merker ab (das Betriebssystem
                       hat die PID vermutlich fuer einen ANDEREN, fremden
                       Prozess wiederverwendet) oder (b) die echte Startzeit
                       ist gar nicht ermittelbar (Werkzeug fehlt/Timeout) oder
                       (c) schon der Lebend-Check selbst ist gescheitert
                       (_pid_alive lieferte None). In JEDEM dieser Faelle ist
                       NICHT sicher, dass der Prozess tot ODER derselbe
                       urspruengliche Merker-Prozess ist -> Aufrufer darf NIE
                       killen, MUSS aber laut melden (fail-safe, nicht
                       fail-silent) statt den Fall wie "dead" stillschweigend
                       durchzuwinken."""
    alive = _pid_alive(pid)
    if alive is False:
        return "dead"
    if alive is None:
        # Fix 7: der Lebend-Check SELBST ist gescheitert (tasklist/os.kill-
        # Fehler) -> unbekannt ist NIE 'dead'. Immer der unsichere Zweig.
        return "unsafe"
    if not started_at_iso:
        return "unsafe"  # kein Vergleichswert im Merker -> nicht entscheidbar
    real_iso = _pid_start_time_iso(pid)
    if real_iso is None:
        return "unsafe"  # Startzeit nicht ermittelbar -> fail-safe unsicher
    try:
        stored = datetime.fromisoformat(started_at_iso)
        real = datetime.fromisoformat(real_iso)
    except ValueError:
        return "unsafe"
    if stored.tzinfo is None:
        stored = stored.replace(tzinfo=timezone.utc)
    if real.tzinfo is None:
        real = real.replace(tzinfo=timezone.utc)
    diff = abs((real - stored).total_seconds())
    return "confirmed_same" if diff <= tolerance_seconds else "unsafe"


# #4204: Auftraggeber-Pruefung des Praxis-Laufs. Bestehende Funktionen bleiben
# unveraendert; `_marker_target_status` kennt "andere Startzeit" nur als `unsafe`
# (gleiche Klasse wie "nicht ermittelbar") und hat 30 s Toleranz — fuer "darf der
# Lauf enden?" braucht es vier getrennte Zustaende und ein enges Fenster.
# 1 s: Startzeit ist auf dem FILETIME-Rohwert bit-stabil (Probe e, #4204); ein
# neu vergebener PID hat eine spaetere Startzeit. Folge: Wiederverwendung = reused.
_IDENTITAET_TOLERANZ_S = 1.0


def _pid_identitaet(pid, start_iso, toleranz_s=_IDENTITAET_TOLERANZ_S):
    """Vier Zustaende: "dead" (PID nachweislich weg) · "same" (lebt, Startzeit im
    Fenster um `start_iso`) · "reused" (lebt, Startzeit weicht ab = PID neu
    vergeben) · "unknown" (Lebend-Check, Startzeit oder Vergleichswert nicht
    lesbar). Aufrufer, die nur bei Tod handeln, handeln nur bei dead/reused;
    unknown ist nie ein Tod-Beleg."""
    alive = _pid_alive(pid)
    if alive is False:
        return "dead"
    if alive is None or not start_iso:
        return "unknown"
    real_iso = _pid_start_time_iso(pid)
    if real_iso is None:
        return "unknown"
    try:
        stored = datetime.fromisoformat(start_iso)
        real = datetime.fromisoformat(real_iso)
    except ValueError:
        return "unknown"
    if stored.tzinfo is None:
        stored = stored.replace(tzinfo=UTC)
    if real.tzinfo is None:
        real = real.replace(tzinfo=UTC)
    diff = abs((real - stored).total_seconds())
    return "same" if diff <= toleranz_s else "reused"


def _eltern_pid(pid):
    """Eltern-PID oder None (nicht lesbar / keiner). Windows: Prozessliste
    (`_win_eltern_pid`); POSIX: /proc/<pid>/stat Feld 4 (hinter dem letzten ')',
    wie bei `_pid_start_time_iso`)."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    if os.name == "nt":
        return _win_eltern_pid(pid)
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            felder = f.read().rsplit(")", 1)[1].split()
        eltern = int(felder[1])   # felder[0] = state (Feld 3), felder[1] = ppid (Feld 4)
    except (OSError, ValueError, IndexError):
        return None
    return eltern if eltern > 0 else None


def _bildname(pid):
    """Bildname klein und ohne `.exe` (z. B. "claude", "bash") oder None.
    Windows: Handle + `_win_bild`; POSIX: /proc/<pid>/comm."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    if os.name == "nt":
        try:
            handle = _win_handle(pid)
            if not handle:
                return None
            try:
                bild = _win_bild(handle)
            finally:
                _win_api()["k"].CloseHandle(handle)
        except Exception:                                     # noqa: BLE001
            return None   # Windows-Grenze: nicht lesbar = None, nie ein Ersatzname
        if not bild:
            return None
        name = os.path.basename(bild).lower()
    else:
        try:
            with open(f"/proc/{pid}/comm", encoding="utf-8") as f:
                name = f.read().strip().lower()
        except OSError:
            return None
    return name[:-4] if name.endswith(".exe") else (name or None)


# 5000 ms je Prozess: Vorab-Messung 2026-11-13, 75 schlafende Prozesse,
# Max 5,21 ms (plan/_runtime/t1113/messung_tod_wartezeit_ergebnis.txt).
# Übernahme der Handle-Wartezeit aus _StartProzess; Last/Hänger ungemessen.
# Überschreitung: ueberlebt, Exit 3, keine Marke, KEIN zweiter Kill.
_STOPP_TOD_WARTE_MS = 5000
_PROCESS_TERMINATE = 0x0001  # Windows SDK: PROCESS_TERMINATE, wie _StartProzess.
_STOPP_GRENZE = (
    "nur gefundene Prozesse; nicht gefundene Waisen möglich "
    "(Zwischenprozess endete vor oder während der Suche)"
)


def _exakte_stopp_startzeit(started_at):
    """Keine Toleranz: OS-Zeit mit Mikrosekunden UND Offset, sonst verweigern.

    Quelle: _pid_start_time_iso, FILETIME // 10 -> 1 µs. Eine zu enge
    Prüfung verweigert laut; eine zu weite könnte fremde Prozesse treffen.
    Auch ISO ohne Nachkommastelle bei genau 0 µs wird bewusst verweigert.
    """
    if not isinstance(started_at, str) or not re.search(
            r"T\d{2}:\d{2}:\d{2}\.\d{6}(?:Z|[+-]\d{2}:\d{2})$", started_at):
        return None
    try:
        zeit = datetime.fromisoformat(started_at)
    except ValueError:
        return None
    return zeit if zeit.tzinfo is not None else None


def _win_prozessliste():
    """PID -> Eltern-PID; ein gescheiterter Snapshot ist NIE eine leere Liste."""
    api = _win_api()
    c, k = api["c"], api["k"]
    snapshot = k.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == c.c_void_p(-1).value:
        raise OSError("Prozessliste nicht lesbar")
    try:
        entry = api["entry"]()
        entry.dwSize = c.sizeof(entry)
        prozesse = {}
        ok = k.Process32FirstW(snapshot, c.byref(entry))
        while ok:
            prozesse[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            ok = k.Process32NextW(snapshot, c.byref(entry))
        # ERROR_NO_MORE_FILES (18), Windows SDK: nur dies ist das Listenende.
        # Andere Fehler dürfen keinen unvollständigen Baum als Erfolg ausgeben.
        if c.get_last_error() != 18:
            raise OSError("Prozessliste unvollständig")
        return prozesse
    finally:
        k.CloseHandle(snapshot)


# W10, Bauplan SYS-WACKLER-01 Fassung 14: > 1 s trennt Alter von
# Auflösung/Rundung; <= 1 ms bindet dieselbe Elternzeit, nicht Uhrgenauigkeit.
_STOPP_ALTERSABSTAND_S = 1.0
_STOPP_ELTERNBINDUNG_S = 0.001
# Windows FILETIME / psutil _to_unix_time: 100 ns seit 1601 -> Unix-Sekunden.
_FILETIME_UNIX_OFFSET = 116444736000000000
_FILETIME_TICKS_PRO_S = 10000000


def _win_prozesszeiten(pid, eltern):
    """Optionale Fremdauskunft: stabile Kandidatenklammer, eine Elternlesung.

    Keine Tod-Aussage aus psutil-Fehlern. Jedes Process-Objekt ist frisch,
    damit dessen create_time-Cache eine PID-Neuvergabe nicht verdeckt.
    """
    werte = {"t1": None, "ppid": None, "t2": None, "eltern": None}
    fehler = []
    try:
        import psutil
    except Exception as exc:
        return werte, [f"psutil nicht verfügbar: import psutil für PID {pid}: "
                       f"{type(exc).__name__}: {exc}"]
    for feld, nummer, methode in (("t1", pid, "create_time"),
                                  ("ppid", pid, "ppid"),
                                  ("t2", pid, "create_time"),
                                  ("eltern", eltern, "create_time")):
        try:
            werte[feld] = getattr(psutil.Process(nummer), methode)()
        except Exception as exc:
            fehler.append(f"psutil.Process({nummer}).{methode}() [{feld}]: "
                          f"{type(exc).__name__}: {exc}")
    return werte, fehler


def _win_altersbeweis(pid, eltern, eltern_ticks):
    """Reiner Alters-/Bindungsnachweis; Rohidentität bleibt davon getrennt."""
    werte, fehler = _win_prozesszeiten(pid, eltern)
    t1, ppid, t2, zeit = (werte[key] for key in ("t1", "ppid", "t2", "eltern"))

    def positiv(wert):
        return (isinstance(wert, (int, float)) and not isinstance(wert, bool)
                and math.isfinite(wert) and wert > 0)

    gehalten = (eltern_ticks - _FILETIME_UNIX_OFFSET) / _FILETIME_TICKS_PRO_S
    vollstaendig = (all(positiv(w) for w in (t1, t2, zeit))
                    and isinstance(ppid, int) and not isinstance(ppid, bool) and ppid > 0)
    stabil = positiv(t1) and positiv(t2) and t1 == t2
    bindung = "nicht prüfbar"
    abstand = None
    if not vollstaendig:
        fehler.append("Auskunft unvollständig/ungültig: Zeiten oder Eltern-PID fehlen, "
                      "sind nicht positiv oder nicht endlich")
    if positiv(t1) and positiv(t2) and not stabil:
        fehler.append(f"PID {pid}: PID-Wechsel/instabile Identität (t1 != t2)")
    if vollstaendig and stabil and not fehler:
        bindung = ("bestätigt" if ppid == eltern
                   and abs(zeit - gehalten) <= _STOPP_ELTERNBINDUNG_S else "abweichend")
        abstand = zeit - t1

    def ausgabe(wert):
        return "nicht lesbar (Quelle: keine)" if wert is None else repr(wert)

    diagnose = (f"PID {pid}: psutil Wanduhr/Unix-Sekunden; Reihenfolge t1/ppid/t2: "
                f"t1={ausgabe(t1)}, ppid={ausgabe(ppid)}, t2={ausgabe(t2)}; "
                f"Klammer {'stabil' if stabil else 'nicht stabil/nicht lesbar'}; "
                f"Eltern PID {eltern}: psutil create_time={ausgabe(zeit)} s; "
                f"gehaltene Elternzeit={gehalten!r} Unix-s "
                f"(Quelle: GetProcessTimes/FILETIME, gehaltenes Lesehandle: {eltern_ticks} ticks); "
                f"Abstand Eltern minus Kandidat={ausgabe(abstand)} s; "
                f"Grenzen: > 1 s Alter, <= 1 ms Elternbindung; Bindung {bindung}; "
                f"Sitzung nicht erhoben")
    if fehler:
        diagnose += "; " + "; ".join(fehler)
    # W11, Bauplan Fassung 2: strukturierte stabile Kandidatenidentität;
    # Elternausfall entwertet nicht die frisch gelesene Kandidatenklammer.
    identitaet = (t1 if stabil and isinstance(ppid, int)
                  and not isinstance(ppid, bool) and ppid > 0 else None)
    return (bindung == "bestätigt" and abstand > _STOPP_ALTERSABSTAND_S), diagnose, identitaet


def _stoppe_baum(pid, started_at):
    """Ein Kill je gefundenem Mitglied, nie per nackter PID unter Windows.

    Runden ohne feste Kappe: neuer Fund ist Lebenszeichen; eine Runde ohne
    neue Mitglieder beendet die Suche. Alle Mitglieds-Handles bleiben offen.
    """
    ergebnis = {"mitglieder": [], "beendet": [], "ueberlebt": [],
                "verworfen": [], "schon_beendet": [], "ergebnis": "unsicher", "grund": "",
                "grenze": _STOPP_GRENZE, "runden": 0, "tod_ms": {}}
    start = _exakte_stopp_startzeit(started_at)
    if start is None:
        ergebnis["grund"] = "Quittung trägt keine exakte Startzeit"
        return ergebnis
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        ergebnis["grund"] = "Quittung nennt keine Prozess-Nummer"
        return ergebnis
    if os.name != "nt":
        # POSIX-Stopp ist nicht gebaut (Park #2023); `graph_starter stopp`
        # verweigert vorher laut. Kein Kill-Code hier, auch nicht als Rückfall.
        ergebnis["grund"] = "Stopp unter POSIX nicht unterstützt (Park #2023)"
        return ergebnis
    return _stoppe_baum_windows(pid, start, ergebnis)


def _stoppe_baum_windows(pid, start, ergebnis):
    """Windows-Kern separat, damit API-Rennen auf jedem System prüfbar sind."""
    k = _win_api()["k"]
    rechte = _PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE
    mitglieder = {}  # pid -> (offenes Handle, rohe Startzeit)
    versucht = set()
    abgewiesen = set()
    kandidaten = {}  # pid -> (erster Kandidaten-Eintrag, damals rohe Startzeit)
    # W11 Fassung 2: genau ein Stopp, PID + exakte positive psutil-Startzeit;
    # jede Folgerunde muss die Identität frisch bestätigen, keine Toleranz.
    fremdurteile = {}

    def k_fehler():
        return _win_api()["c"].get_last_error()

    def verwerfen(nummer, grund):
        abgewiesen.add(nummer)
        eintrag = {"pid": nummer, "grund": grund}
        if eintrag not in ergebnis["verworfen"]:
            ergebnis["verworfen"].append(eintrag)

    def beenden():
        # dict-Reihenfolge: Wurzel zuerst, danach die entdeckten Nachkommen.
        for nummer, (handle, ticks) in mitglieder.items():
            if nummer in versucht:
                continue
            versucht.add(nummer)  # keine Kill-Wiederholung, auch nicht bei Fehlern
            vorher = time.perf_counter()
            grund = None
            if _win_start_filetime(handle) != ticks:
                grund = "Identität vor dem Beenden nicht bestätigbar"
            else:
                zustand = k.WaitForSingleObject(handle, 0)
                if zustand != _WAIT_OBJECT_0:
                    if zustand != _WAIT_TIMEOUT:
                        grund = "Prozesszustand am Handle nicht lesbar"
                    else:
                        ok = k.TerminateProcess(handle, 1)
                        tod = k.WaitForSingleObject(handle, _STOPP_TOD_WARTE_MS)
                        if tod != _WAIT_OBJECT_0:
                            grund = ("Tod nicht nachweisbar" if ok else
                                     "Beenden verweigert; Tod nicht nachweisbar")
            ergebnis["tod_ms"][nummer] = (time.perf_counter() - vorher) * 1000
            if grund:
                ergebnis["ueberlebt"].append({"pid": nummer, "grund": grund})
            else:
                ergebnis["beendet"].append(nummer)

    try:
        wurzel = _win_handle(pid, rechte)
        if not wurzel:
            ergebnis["grund"] = "Wurzel-Handle nicht zu öffnen"
            return ergebnis
        ticks = _win_start_filetime(wurzel)
        mitglieder[pid] = (wurzel, ticks)
        if ticks is None:
            ergebnis["grund"] = "Startzeit am Handle nicht lesbar"
            return ergebnis
        # Dieselbe Formel wie beim Schreiben der Quittung; keine Float-Sekunden.
        if _FILETIME_EPOCHE + timedelta(microseconds=ticks // 10) != start:
            ergebnis["grund"] = "Startzeit weicht ab"
            return ergebnis
        ergebnis["mitglieder"].append(pid)
        while True:
            ergebnis["runden"] += 1
            # Verworfene Handles sind zu: ihre PID darf später ein echtes neues
            # Kind tragen. Darum nur innerhalb derselben Runde überspringen.
            abgewiesen.clear()
            liste = _win_prozessliste()
            neu = False
            # Mehrere Ebenen eines Snapshots aufnehmen, ehe die Wurzel endet.
            # Spätere Snapshots suchen auch von bereits toten Mitgliedern aus.
            while True:
                gefunden = False
                for nummer, eltern in liste.items():
                    if (nummer in mitglieder or nummer in abgewiesen
                            or eltern not in mitglieder):
                        continue
                    handle = _win_handle(nummer, rechte)
                    if not handle:
                        fehlercode = k_fehler()
                        ntstatus = None
                        if fehlercode != _FEHLER_PROZESS_UNBEKANNT:
                            # Vor jedem weiteren API-Aufruf sichern; Diagnose-Ausfall
                            # darf den bisherigen Todesnachweis nicht beeinflussen.
                            try:
                                ntstatus = _win_letzter_ntstatus()
                            except Exception:
                                pass
                        abgewiesen.add(nummer)
                        # Fehler 87 (ERROR_INVALID_PARAMETER) heißt bei OpenProcess:
                        # die PID existiert nicht mehr (siehe _win_pid_alive). Der
                        # Kandidat endete von selbst: kein Kill, kein Überlebender.
                        # W2-Plan: bei anderen Fehlern genau eine frische Liste,
                        # kein Warten/Wiederholen. Fehlende PID oder neue Eltern
                        # belegen das Ende unseres Kindes; Listenfehler bleiben laut.
                        if (fehlercode == _FEHLER_PROZESS_UNBEKANNT
                                or _win_prozessliste().get(nummer) != eltern):
                            if nummer not in ergebnis["schon_beendet"]:
                                ergebnis["schon_beendet"].append(nummer)
                        else:
                            try:
                                prozess = _win_prozess_eintrag(nummer)
                            except Exception:
                                prozess = None
                            eltern_pid, name, faeden = (prozess if prozess is not None
                                                       else (None, None, None))
                            status_text = "nicht lesbar"
                            if ntstatus is not None:
                                status_text = f"0x{ntstatus & 0xFFFFFFFF:08X}"
                                klartext = {0xC000010A: "Prozess endet gerade",
                                            0xC0000022: "Zugriff verweigert"}.get(
                                                ntstatus & 0xFFFFFFFF)
                                if klartext:
                                    status_text += f" ({klartext})"
                            eintrag = {"pid": nummer,
                                       "grund": ("Kind-Handle nicht zu öffnen "
                                                  f"(Win32-Fehler {fehlercode}); "
                                                  f"Grundcode: {status_text}; "
                                                  f"Eltern: {eltern_pid if eltern_pid is not None else 'nicht lesbar'}; "
                                                  f"Name: {name or 'nicht lesbar'}; "
                                                  f"Fäden: {faeden if faeden is not None else 'nicht lesbar'}")}
                            rohe_startzeit = None
                            if fehlercode == 5:
                                lese_text = "Lesegriff: Startzeit nicht lesbar (Quelle: keine)"
                                lese = _win_handle(nummer, _PROCESS_QUERY_LIMITED_INFORMATION)
                                if not lese:
                                    lese_fehler = k_fehler()
                                    lese_text = f"Lese-Öffnen PID {nummer}: Win32-Fehler {lese_fehler}"
                                else:
                                    try:
                                        rohe_startzeit = _win_start_filetime(lese)
                                        if (isinstance(rohe_startzeit, int)
                                                and not isinstance(rohe_startzeit, bool)
                                                and rohe_startzeit > 0):
                                            lese_text = (f"Lesegriff PID {nummer}: rohe Startzeit "
                                                         f"{rohe_startzeit} FILETIME-ticks "
                                                         "(Quelle: gehaltenes Lesehandle)")
                                        else:
                                            rohe_startzeit = None
                                    except Exception as exc:
                                        lese_text += f"; {type(exc).__name__}: {exc}"
                                    finally:
                                        k.CloseHandle(lese)
                                fremd, diagnose, identitaet = _win_altersbeweis(
                                    nummer, eltern, mitglieder[eltern][1])
                                if nummer in fremdurteile:
                                    if identitaet is not None and identitaet == fremdurteile[nummer]:
                                        fremd = True
                                        diagnose += (f"; früheres Fremd-Urteil übernommen: PID {nummer}, "
                                                     f"frische stabile psutil-Startidentität {identitaet!r} s")
                                    else:
                                        del fremdurteile[nummer]
                                        diagnose += ("; früheres Fremd-Urteil ungültig: "
                                                     "Kandidatenidentität geändert oder "
                                                     "nicht lesbar/instabil (t1/ppid/t2)")
                                if fremd:
                                    fremdurteile[nummer] = identitaet
                                ergebnis.setdefault("hinweis", "")
                                ergebnis["hinweis"] += ("\n" + eintrag["grund"] + "\n"
                                                        + lese_text + "\n" + diagnose)
                                if fremd:
                                    verwerfen(nummer, "Startzeit liegt mehr als 1 s vor dem Elternprozess")
                                    frueher = kandidaten.get(nummer)
                                    if (frueher is not None and frueher[1] is not None
                                            and frueher[1] == rohe_startzeit):
                                        ergebnis["ueberlebt"][:] = [
                                            e for e in ergebnis["ueberlebt"] if e is not frueher[0]]
                                    continue
                            if not any(e["pid"] == nummer for e in ergebnis["ueberlebt"]):
                                ergebnis["ueberlebt"].append(eintrag)
                                if fehlercode == 5:
                                    kandidaten[nummer] = (eintrag, rohe_startzeit)
                        continue
                    behalten = False
                    try:
                        kind_ticks = _win_start_filetime(handle)
                        # Zweite Prüfung NACH OpenProcess, frischer Snapshot.
                        if _win_eltern_pid(nummer) != eltern:
                            verwerfen(nummer, "Eltern-Nummer passt nicht")
                        elif kind_ticks is None:
                            verwerfen(nummer, "Startzeit am Handle nicht lesbar")
                        elif kind_ticks <= mitglieder[eltern][1]:
                            verwerfen(nummer, "Startzeit liegt nicht nach dem Elternprozess")
                        else:
                            mitglieder[nummer] = (handle, kind_ticks)
                            ergebnis["mitglieder"].append(nummer)
                            behalten = neu = gefunden = True
                    finally:
                        if not behalten:
                            k.CloseHandle(handle)
                if not gefunden:
                    break
            beenden()
            # Erste Runde muss auch ohne Kind einen Nach-Snapshot bekommen.
            if not neu and ergebnis["runden"] > 1:
                break
        ergebnis["ergebnis"] = ("tod_nicht_nachweisbar" if ergebnis["ueberlebt"]
                                 else "gestoppt")
        if ergebnis["ueberlebt"]:
            ergebnis["grund"] = "Tod nicht nachweisbar"
        return ergebnis
    except OSError as exc:
        ergebnis["grund"] = str(exc)
        if versucht:
            ergebnis["ergebnis"] = "tod_nicht_nachweisbar"
        return ergebnis
    finally:
        for handle, _ticks in mitglieder.values():
            k.CloseHandle(handle)
