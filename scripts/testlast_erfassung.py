#!/usr/bin/env python3
"""Instrumentierter CI-Testbaum, nicht kausale Hostlast (W3-E1).

Ein Beobachter, ein suspendierter Root, ein nicht vererbter Jobhandle. Keine
PID-Neuoeffnung, keine Lebensdauerbegrenzung, kein Warten auf Nachlaeufer.
15 s / 10000000 Ticks/s: docs/referenz/REFERENZ_SYS-PCLAST-01_Testbaum-Erfassung.md (Werte, Frische-Vertrag).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

# Direkter Skriptaufruf aus dem Checkout, kein zweiter Installationspfad.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import atomic_write_json, atomic_write_text, validate_code_write
_SKRIPTE = str(Path(__file__).resolve().parent)
if _SKRIPTE not in sys.path:
    sys.path.insert(0, _SKRIPTE)
import startkoordination  # noqa: E402  (SYS-PCLAST-01 W7 E3b: Stelle ci, nur im lokalen Runner-Weg)
import runner_namen  # noqa: E402  (GL11-E2: Runner-Namen aus einer Quelle)

SCHEMA = "ks-testbaum/1"
# Je Runner eigene Messreihe | Hans 2026-11-19, GL5-E3 | Namen: scripts/runner_namen.py (GL11-E2).
RUNNER = runner_namen.NAMEN_ERFASSUNG
HELP = {
    "ks_testbaum_cpu_seconds_total": "Accumulated CPU time of assigned test job members in seconds.",
    "ks_testbaum_generation_zeitpunkt_seconds": "Start timestamp of the test accounting generation in seconds.",
    "ks_testbaum_aktiv": "Whether a test root is being observed.",
    "ks_testbaum_erfassung_vollstaendig": "Whether test tree accounting coverage is proven complete.",
    "ks_testbaum_erfasst_zeitpunkt_seconds": "Timestamp of the latest test job accounting query in seconds.",
}
TICKS_PRO_SEKUNDE = 10000000
TAKT_SEKUNDEN = 15
ABDECKUNG = "WMI/Breakaway nicht gegengeprueft; nur zugeordnete Mitglieder"
ACCOUNTING = ("TotalUserTime", "TotalKernelTime", "TotalProcesses",
              "ActiveProcesses", "TotalTerminatedProcesses")
FELDER = ("schema", "host", "runner", "generation", "user_ticks", "kernel_ticks",
          "identitaet", "job_user_ticks", "job_kernel_ticks", "startzeit",
          "messzeit", "root_endzeit", "ActiveProcesses", "TotalProcesses",
          "TotalTerminatedProcesses", "abdeckung", "grund", "gap", "offen", "final")


def validiere(s: dict, host: str, runner: str) -> None:
    for key in FELDER:
        s[key]  # Pflichtdaten, niemals Defaults.
    if s["schema"] != SCHEMA or (s["host"], s["runner"]) != (host, runner):
        raise ValueError("Schema/Host/Kanal stimmt nicht")
    for key in ("user_ticks", "kernel_ticks", "job_user_ticks", "job_kernel_ticks"):
        if type(s[key]) is not int or s[key] < 0:
            raise ValueError(f"ungueltige Ticks: {key}")
    for key in ("generation", "startzeit", "messzeit", "root_endzeit"):
        value = s[key]
        if value is None and key != "generation":
            continue  # Explizit nicht gemessen.
        if type(value) not in (float, int) or not 0 < value < float("inf"):
            raise ValueError(f"ungueltige Zeit: {key}")
    for key in ("gap", "offen", "final"):
        if type(s[key]) is not bool:
            raise ValueError(f"ungueltiger Zustand: {key}")
    for key in ("ActiveProcesses", "TotalProcesses", "TotalTerminatedProcesses"):
        if s[key] is not None and (type(s[key]) is not int or s[key] < 0):
            raise ValueError(f"ungueltiges Accounting: {key}")
    if not isinstance(s["grund"], str) or s["abdeckung"] != ABDECKUNG:
        raise ValueError("ungueltige Abdeckung/Grund")
    if s["identitaet"] is not None:
        for key in ("erfassung", "ci_lauf", "versuch", "teil", "root_pid", "creation_time"):
            if s["identitaet"][key] in (None, ""):
                raise ValueError(f"fehlende Identitaet: {key}")
    if s["final"] and (s["offen"] or s["root_endzeit"] is None or s["ActiveProcesses"] != 0):
        raise ValueError("final ohne Root-Endaccounting")


def render(s: dict) -> str:
    validiere(s, s["host"], s["runner"])
    labels = f'ursprung="ci",runner="{s["runner"]}"'
    lines = [f"# HELP ks_testbaum_cpu_seconds_total {HELP['ks_testbaum_cpu_seconds_total']}",
             "# TYPE ks_testbaum_cpu_seconds_total counter"]
    for mode in ("user", "kernel"):
        # Integer-Division mit Rest behaelt die 100-ns-Aufloesung auch bei grossen Summen.
        whole, rest = divmod(s[f"{mode}_ticks"], TICKS_PRO_SEKUNDE)
        lines.append(f'ks_testbaum_cpu_seconds_total{{{labels},mode="{mode}"}} {whole}.{rest:07d}')
    gauges = {"ks_testbaum_generation_zeitpunkt_seconds": s["generation"],
              "ks_testbaum_aktiv": int(s["offen"]),
              # Bekannte Abdeckungsgrenze, keine unbewiesene Vollstaendigkeit.
              "ks_testbaum_erfassung_vollstaendig": 0}
    if s["messzeit"] is not None:
        gauges["ks_testbaum_erfasst_zeitpunkt_seconds"] = s["messzeit"]
    for name, value in gauges.items():
        lines += [f"# HELP {name} {HELP[name]}", f"# TYPE {name} gauge",
                  f"{name}{{{labels}}} {value}"]
    return "\n".join(lines) + "\n"


class Speicher:
    """Exklusiver Runner-Kanal; JSON ist die einzige Delta-/Summenautoritaet."""

    def __init__(self, directory: Path, runner: str, host: str):
        if runner not in RUNNER or not directory.is_absolute() or not directory.is_dir():
            raise ValueError("unbekannter Runner oder nicht vorhandenes absolutes Textfile-Ziel")
        self.runner, self.host = runner, host
        self.state = directory / f"ks_testbaum_{runner}.state.json"
        self.prom = directory / f"ks_testbaum_{runner}.prom"
        self.staging = directory / f"ks_testbaum_{runner}.publish.txt"

    def lesen(self) -> dict:
        s = json.loads(self.state.read_text(encoding="utf-8"))
        validiere(s, self.host, self.runner)
        return s

    def commit(self, s: dict) -> None:
        validiere(s, self.host, self.runner)
        atomic_write_json(self.state, s, caller_hint="testbaum-snapshot")
        result = validate_code_write(self.state)
        print(f"[testbaum] validate {result}", flush=True)
        if not result["ok"]:
            raise ValueError(f"Snapshot-Validierung: {result}")

    def publizieren(self) -> None:
        # Erneut committed lesen: ein Exportfehler fuehrt nie zu erneutem Delta.
        text = render(self.lesen())
        atomic_write_text(self.staging, text, caller_hint="testbaum-publish")
        result = validate_code_write(self.staging)
        print(f"[testbaum] validate {result}", flush=True)
        if not result["ok"]:
            raise ValueError(f"Textfile-Validierung: {result}")
        os.replace(self.staging, self.prom)  # Kein zusaetzlicher Retry, keine .prev.prom.
        result = validate_code_write(self.prom)
        print(f"[testbaum] validate {result}", flush=True)
        if not result["ok"]:
            raise ValueError(f"Prom-Validierung: {result}")

    def beginnen(self, identitaet: dict, jetzt: float) -> None:
        if self.state.exists():
            s = self.lesen()
            if s["offen"]:
                s["gap"] = True
                s["grund"] = "beobachter_oder_hostausfall"
        else:
            # Fehlend nach Vorbetrieb: Originale/Backups behalten, kein Reset.
            if self.prom.exists() or self.state.with_name(self.state.stem + ".prev.json").exists():
                raise ValueError("Snapshot fehlt nach Vorbetrieb; Wiederherstellung erforderlich")
            s = dict(schema=SCHEMA, host=self.host, runner=self.runner, generation=jetzt,
                     user_ticks=0, kernel_ticks=0, gap=False, grund="neue_messreihe")
        s.update(identitaet=copy.deepcopy(identitaet), job_user_ticks=0, job_kernel_ticks=0,
                 startzeit=jetzt, messzeit=None, root_endzeit=None, ActiveProcesses=None,
                 TotalProcesses=None, TotalTerminatedProcesses=None,
                 abdeckung=ABDECKUNG, offen=True, final=False)
        self.commit(s)
        self.publizieren()

    def abfragen(self, identitaet: dict, accounting: dict, jetzt: float, *, root_ende: bool) -> None:
        # Bekannte Windows-Grenze: verzoegerte Spuelung des Job-Accountings;
        # beobachtet sind Abweichungen zu gehaltenen Prozesszeiten, nicht ein
        # nachgewiesener Flush-Verlauf (Runde-3-Bericht Ticket 1437).
        # Am Root-Ende bedeutet final bei ActiveProcesses == 0 nur den hier
        # abgeschlossenen Stand, keine garantiert vollstaendige CPU-Endsumme.
        # messzeit ist der Abfragezeitpunkt, keine bestaetigte Flush-Zeit.
        # Kein garantierter Spuel-/Konvergenzvertrag: auch gleiche Folgeabfragen
        # oder ein exakter Nullvergleich im Test beweisen keine Vollstaendigkeit.
        # Kein Retry, keine Wartezeit oder Toleranz daraus ableiten; aktive
        # Kinder behalten unveraendert final=False und den Gap-Grund unten.
        s = self.lesen()
        if s["identitaet"] != identitaet or not s["offen"]:
            raise ValueError("Identitaetswechsel oder bereits beendete Beobachtung")
        for key in ACCOUNTING:
            if type(accounting[key]) is not int or accounting[key] < 0:
                raise ValueError(f"ungueltiges Accounting: {key}")
        for mode, key in (("user", "TotalUserTime"), ("kernel", "TotalKernelTime")):
            delta = accounting[key] - s[f"job_{mode}_ticks"]
            if delta < 0:
                raise ValueError("negative Job-Differenz")
            s[f"{mode}_ticks"] += delta
            s[f"job_{mode}_ticks"] = accounting[key]
        s.update({key: accounting[key] for key in ACCOUNTING[2:]})
        s["messzeit"] = jetzt
        if root_ende:
            s.update(root_endzeit=jetzt, offen=False, final=accounting["ActiveProcesses"] == 0)
            if accounting["ActiveProcesses"] > 0:
                s.update(gap=True, grund="aktive_kinder_beim_rootende")
        self.commit(s)
        self.publizieren()

    def fehler(self, grund: str, *, root_ende: bool) -> None:
        s = self.lesen()
        s.update(gap=True, grund=grund, final=False)
        if root_ende:
            s.update(offen=False, root_endzeit=time.time())
        self.commit(s)
        self.publizieren()


def _melden(exc: BaseException) -> None:
    print(f"[testbaum] unbekannt/unvollstaendig: {type(exc).__name__}: {exc}",
          file=sys.stderr, flush=True)


def _kanal(runner: str, directory: str, env: dict) -> Speicher:
    if (env["GITHUB_ACTIONS"] != "true" or env["RUNNER_NAME"] != runner
            or runner not in RUNNER):
        raise ValueError("Aufruf ausserhalb des exklusiven CI-Runner-Vertrags")
    for key in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "TEIL"):
        if not env[key]:
            raise ValueError(f"CI-Identitaet fehlt: {key}")
    return Speicher(Path(directory), runner, socket.gethostname())


_TICKET_ZWEIG = re.compile(r"ticket/(\d+)(?:-|$)")


def set_kennung(env) -> str:
    """Set-Kennung fuer den Einlass: ``ticket/<nr>-...`` (GITHUB_HEAD_REF) -> ``ticket-<nr>``, sonst ``ci``."""
    treffer = _TICKET_ZWEIG.match(env.get("GITHUB_HEAD_REF", "") or "")
    return f"ticket-{treffer.group(1)}" if treffer else "ci"


def ausfuehren(argumente: list[str], runner: str, directory: str) -> int:
    """Einlass (Stelle ci) um den ganzen Testlauf; wartet ab 80 % Gesamt-CPU (GL-2d).

    Beobachtung nur Rueckfall SCHWELLE = None.

    SYS-PCLAST-01 W7 E3b (#1670): dieses Skript laeuft nur im lokalen Weg auf den Runnern aus runner_namen.NAMEN_ERFASSUNG;
    der Weg ``github`` ruft pytest direkt und fragt nie. Die Testsuite lenkt
    ``KS_START_DIR`` per ``tests/conftest.py`` auf einen Wegwerf-Ordner um: der Platz gilt
    fuer den Testlauf als Ganzes, die Tests selbst koordinieren nicht im echten Ordner."""
    with startkoordination.einlass("ci", set_kennung(os.environ)):
        return _ausfuehren(argumente, runner, directory)


def _ausfuehren(argumente: list[str], runner: str, directory: str) -> int:
    """Systemgrenzenfehler: Test trotzdem einmal starten, Exit nicht umdeuten."""
    cmd = [sys.executable, *argumente]
    try:
        speicher = _kanal(runner, directory, os.environ)
        import win32api
        import win32con
        import win32event
        import win32job
        import win32process
        import pywintypes
    except (ImportError, OSError, ValueError, KeyError) as exc:
        _melden(exc)
        return subprocess.call(cmd)

    job = None
    process = thread = None
    identitaet = None
    messbar = False
    gestartet = False
    try:
        try:
            name = "KS-testbaum-" + uuid.uuid4().hex
            job = win32job.CreateJobObject(None, name)  # Nicht vererbbar.
            limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
            limits["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_BREAKAWAY_OK
            win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
        except (pywintypes.error, OSError, ValueError, KeyError, TypeError) as exc:
            _melden(exc)
            return subprocess.call(cmd)
        startup = win32process.STARTUPINFO()
        startup.dwFlags = win32con.STARTF_USESTDHANDLES
        startup.hStdInput = win32api.GetStdHandle(win32api.STD_INPUT_HANDLE)
        startup.hStdOutput = win32api.GetStdHandle(win32api.STD_OUTPUT_HANDLE)
        startup.hStdError = win32api.GetStdHandle(win32api.STD_ERROR_HANDLE)
        try:
            process, thread, pid, _tid = win32process.CreateProcess(
                sys.executable, subprocess.list2cmdline(cmd), None, None, True,
                win32con.CREATE_SUSPENDED, None, os.getcwd(), startup)
        except (pywintypes.error, OSError) as exc:
            _melden(exc)
            return subprocess.call(cmd)  # Noch kein Root erzeugt.
        try:
            win32job.AssignProcessToJobObject(job, process)
            if not win32job.IsProcessInJob(process, job):
                raise ValueError("Root nicht im Job")
            creation = win32process.GetProcessTimes(process)["CreationTime"].isoformat()
            identitaet = dict(erfassung=uuid.uuid4().hex, ci_lauf=os.environ["GITHUB_RUN_ID"],
                              versuch=os.environ["GITHUB_RUN_ATTEMPT"], teil=os.environ["TEIL"],
                              root_pid=pid, creation_time=creation)
            speicher.beginnen(identitaet, time.time())
            messbar = True
        except (pywintypes.error, OSError, ValueError, KeyError, TypeError) as exc:
            _melden(exc)
            # Auch nach fehlgeschlagener Startpublikation bleibt der Commit nutzbar.
            if identitaet is not None and speicher.state.exists():
                try:
                    messbar = speicher.lesen()["identitaet"] == identitaet
                except (OSError, ValueError, KeyError, TypeError) as read_exc:
                    _melden(read_exc)
        finally:
            win32process.ResumeThread(thread)  # Auch Assign-/Persistenzfehler: nie doppelt starten.
            gestartet = True
        while True:
            try:
                ende = win32event.WaitForSingleObject(process, TAKT_SEKUNDEN * 1000) == win32event.WAIT_OBJECT_0
            except KeyboardInterrupt as exc:
                # Console-Signal geht auch an Root; nicht toeten, dessen Exit ablesen.
                _melden(exc)
                continue
            if messbar:
                try:
                    accounting = win32job.QueryInformationJobObject(job, win32job.JobObjectBasicAccountingInformation)
                    speicher.abfragen(identitaet, accounting, time.time(), root_ende=ende)
                except (pywintypes.error, OSError, ValueError, KeyError, TypeError) as exc:
                    _melden(exc)
                    try:
                        speicher.fehler(f"erfassungsfehler: {type(exc).__name__}: {exc}", root_ende=ende)
                    except (OSError, ValueError, KeyError, TypeError) as status_exc:
                        _melden(status_exc)
            if ende:
                return win32process.GetExitCodeProcess(process)
    finally:
        # Kein Kill-on-close, kein Warten auf ActiveProcesses, keine PID-Neuoeffnung.
        if process is not None and not gestartet:
            _melden(RuntimeError("Root konnte nicht fortgesetzt werden"))
        for handle in (thread, process, job):
            if handle is not None:
                handle.Close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--textfile-dir", required=True)
    parser.add_argument("argumente", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if not args.argumente or args.argumente[0] != "--" or len(args.argumente) == 1:
        parser.error("Interpreterargumente nach -- erforderlich")
    return ausfuehren(args.argumente[1:], args.runner, args.textfile_dir)


if __name__ == "__main__":
    raise SystemExit(main())
