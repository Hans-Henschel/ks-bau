# -*- coding: utf-8 -*-
"""Spawn-Benchmark + Job-Object-Diagnose (SYS-PCLAST-01 W5, P1/P2). Nur Messung, nichts in Tests/CI.

    python tests/_startzaehler/spawn_benchmark.py --aus <Befund-Ablage>/w5_messung/spawn_benchmark.json
    ... --job-limit 8        # Probelauf: eigener Job mit ActiveProcessLimit=8
    ... --cpu-deckel 50      # Probelauf: eigener Job mit hartem CPU-Deckel 50 %

Misst `git --version`-Starts je Sekunde mit 1/4/8/12 gleichzeitigen Starter-Faeden (je ein
Faden startet nacheinander Programme), gegen das Notion-Plateau 29-33 Starts/s.

Werte (Wert · Quelle · Folge):
  Stufen 1/4/8/12 · Auftrag W5 (P1) · Skalierung sichtbar; 12 = Obergrenze der Parallelitaet im CI.
  Fenster 10 s je Stufe · eigene Wahl: lang genug fuer >100 Starts je Stufe · kuerzer = mehr Rauschen.
  3 Wiederholungen, Median · eigene Wahl · Ausreisser durch Virenscanner-Zwischenfaelle gemildert.
"""
import argparse
import ctypes
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

PLATEAU = (29, 33)   # Starts/s laut Notion-Messung (Auftrag W5)

#: Zeitgrenze je `git --version`-Start. Wert 60 s · Quelle: eigene Wahl; ein Start dauert
#: gemessen ~0,03-0,2 s (spawn_*.json), 60 s sind hunderte Male mehr · Folge: haengt ein
#: Start, endet die Messung laut mit RuntimeError (Exit != 0), es wird kein Ergebnis gespeichert.
START_ZEITGRENZE_S = 60


def _hilfen():
    import win32api
    import win32job
    return win32api, win32job


def diagnose():
    """Laeuft dieser Prozess (und seine Vorfahren) in einem Job Object, und mit welchen Grenzen?"""
    if os.name != "nt":
        return {"hinweis": "nur Windows"}
    win32api, win32job = _hilfen()
    ergebnis = {}
    in_job = bool(win32job.IsProcessInJob(win32api.GetCurrentProcess(), None))
    ergebnis["dieser_prozess_in_job"] = in_job
    if in_job:
        info = win32job.QueryInformationJobObject(None, win32job.JobObjectExtendedLimitInformation)
        basis = info["BasicLimitInformation"]
        flags = basis["LimitFlags"]
        namen = {0x1: "WORKINGSET", 0x2: "PROCESS_TIME", 0x4: "JOB_TIME", 0x8: "ACTIVE_PROCESS",
                 0x10: "AFFINITY", 0x20: "PRIORITY_CLASS", 0x40: "PRESERVE_JOB_TIME", 0x80: "SCHEDULING_CLASS",
                 0x100: "PROCESS_MEMORY", 0x200: "JOB_MEMORY", 0x400: "DIE_ON_UNHANDLED_EXCEPTION",
                 0x800: "BREAKAWAY_OK", 0x1000: "SILENT_BREAKAWAY_OK", 0x2000: "KILL_ON_JOB_CLOSE"}
        ergebnis["job_limit_flags"] = hex(flags)
        ergebnis["job_limit_namen"] = [n for bit, n in namen.items() if flags & bit]
        ergebnis["active_process_limit"] = basis["ActiveProcessLimit"] if flags & 0x8 else None
        ergebnis["cpu_rate_control"] = _cpu_rate_abfragen()
    try:
        import psutil
        kette, p = [], psutil.Process()
        while p is not None and len(kette) < 12:
            try:
                h = win32api.OpenProcess(0x1000, False, p.pid)   # PROCESS_QUERY_LIMITED_INFORMATION
                drin = bool(win32job.IsProcessInJob(h, None))
                win32api.CloseHandle(h)
            except Exception as exc:   # noqa: BLE001 -- Diagnose nennt den Grund, statt zu raten
                drin = "nicht lesbar: %s" % exc
            kette.append({"pid": p.pid, "name": p.name(), "in_job": drin})
            p = p.parent()
        ergebnis["vorfahren"] = kette
    except ImportError:
        ergebnis["vorfahren"] = "psutil fehlt"
    return ergebnis


class _CpuRate(ctypes.Structure):
    _fields_ = [("ControlFlags", ctypes.c_uint32), ("CpuRate", ctypes.c_uint32)]


_CPU_RATE_KLASSE = 15      # JobObjectCpuRateControlInformation (MSDN)
_CPU_ENABLE, _CPU_HARD_CAP = 0x1, 0x4


def _cpu_rate_abfragen():
    info = _CpuRate()
    ok = ctypes.windll.kernel32.QueryInformationJobObject(None, _CPU_RATE_KLASSE, ctypes.byref(info),
                                                          ctypes.sizeof(info), None)
    if not ok:
        return "Abfrage fehlgeschlagen (WinError %d)" % ctypes.GetLastError()
    return {"control_flags": hex(info.ControlFlags), "cpu_rate_1_100_prozent": info.CpuRate}


def job_anlegen(aktive_prozesse=None, cpu_prozent=None):
    """Eigener Job fuer DIESEN Prozess (Kinder erben ihn). Nur fuer den Probelauf."""
    win32api, win32job = _hilfen()
    job = win32job.CreateJobObject(None, "")
    if aktive_prozesse is not None:
        info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
        info["BasicLimitInformation"]["ActiveProcessLimit"] = aktive_prozesse
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    if cpu_prozent is not None:
        rate = _CpuRate(_CPU_ENABLE | _CPU_HARD_CAP, int(cpu_prozent * 100))
        if not ctypes.windll.kernel32.SetInformationJobObject(int(job), _CPU_RATE_KLASSE,
                                                              ctypes.byref(rate), ctypes.sizeof(rate)):
            raise OSError("SetInformationJobObject(CPU-Rate) fehlgeschlagen, WinError %d" % ctypes.GetLastError())
    win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
    return job   # offen halten, solange gemessen wird


def stufe(faeden, sekunden):
    ende = time.perf_counter() + sekunden
    zahlen = [0] * faeden
    fehler = [0] * faeden

    abbrueche = []

    def starter(i):
        while time.perf_counter() < ende:
            try:
                # Zeitgrenze START_ZEITGRENZE_S: haengt ein `git --version`, endet die Messung laut.
                subprocess.run(["git", "--version"], capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=START_ZEITGRENZE_S)
                zahlen[i] += 1
            except OSError:
                fehler[i] += 1
                time.sleep(0.01)
            except subprocess.TimeoutExpired as exc:
                abbrueche.append(repr(exc))
                return

    t0 = time.perf_counter()
    ts = [threading.Thread(target=starter, args=(i,)) for i in range(faeden)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    if abbrueche:
        raise RuntimeError("Messung abgebrochen, %d Starter ueber %d s: %s"
                           % (len(abbrueche), START_ZEITGRENZE_S, abbrueche[0]))
    dauer = time.perf_counter() - t0
    return {"starts": sum(zahlen), "fehlgeschlagen": sum(fehler), "sekunden": round(dauer, 2),
            "starts_je_s": round(sum(zahlen) / dauer, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aus")
    ap.add_argument("--stufen", type=int, nargs="+", default=[1, 4, 8, 12])
    ap.add_argument("--sekunden", type=float, default=10.0)
    ap.add_argument("--wiederholungen", type=int, default=3)
    ap.add_argument("--job-limit", type=int, help="Probelauf: ActiveProcessLimit")
    ap.add_argument("--cpu-deckel", type=float, help="Probelauf: harter CPU-Deckel in Prozent")
    ap.add_argument("--nur-diagnose", action="store_true")
    a = ap.parse_args(argv)
    doc = {"stand": time.strftime("%Y-%m-%d %H:%M"), "plateau_starts_je_s": list(PLATEAU),
           "diagnose_vor_probelauf": diagnose()}
    if not a.nur_diagnose:
        job = None
        if a.job_limit is not None or a.cpu_deckel is not None:
            job = job_anlegen(a.job_limit, a.cpu_deckel)
            doc["probelauf"] = {"active_process_limit": a.job_limit, "cpu_deckel_prozent": a.cpu_deckel,
                                "job_offen_gehalten": job is not None}
            doc["diagnose_im_probelauf"] = diagnose()
        stufen = {}
        for n in a.stufen:
            laeufe = [stufe(n, a.sekunden) for _ in range(a.wiederholungen)]
            stufen[str(n)] = {"laeufe": laeufe,
                              "median_starts_je_s": statistics.median(l["starts_je_s"] for l in laeufe),
                              "fehlgeschlagen": sum(l["fehlgeschlagen"] for l in laeufe)}
        doc["stufen"] = stufen
        doc["werte"] = {"sekunden_je_lauf": a.sekunden, "wiederholungen": a.wiederholungen}
    text = json.dumps(doc, indent=1, ensure_ascii=False)
    if a.aus:
        Path(a.aus).parent.mkdir(parents=True, exist_ok=True)
        Path(a.aus).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
