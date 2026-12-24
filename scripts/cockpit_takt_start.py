"""E16 V22/V25: nur den Sammler wartend und ohne Konsolenfenster starten.

Abhängigkeiten: start_hilfe.verborgen_kwargs (unverändert), cockpit_erzeuger.ausgabeort und
cockpit_erzeuger --ausloeser takt; Konsument: spätere Windows-Aufgabe, Test mit Prozessattrappe.
Graph-Import, Ziel-Schalter, Aufgaben-Anlage und neue Zeitgrenzen: leer.
Der Skriptort ist der installierte Repo-Ordner, nicht das CWD der Aufgabe.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import cockpit_erzeuger
from start_hilfe import verborgen_kwargs


def orca_fuer_kind(env):
    r"""Pfad fuer KS_ORCA_BIN des Kindes oder None (Systemgrenze: Aufgabe ohne Orca-PATH).

    Wert: %LOCALAPPDATA%\Programs\orca\resources\bin\orca.exe, als EINFACHER Pfad (keine JSON-Liste;
    herzschlag._bin_naht nimmt beides, _orca_weg liest KS_ORCA_BIN) · Quelle: gemessene Installation
    (2026-12-08): nur von Orca gestartete Shells haben diesen Ordner im PATH, die Windows-Aufgabe
    KS_cockpit_takt nicht (Quelle herzschlag meldete "nicht pruefbar", FileNotFoundError WinError 2) ·
    Konsequenz: nur wenn KS_ORCA_BIN leer ist, `orca` nicht im PATH liegt UND die Datei existiert;
    sonst bleibt der Empfang laut "nicht pruefbar" mit Grund, es gibt keinen weiteren Rateversuch.
    """
    if (env.get("KS_ORCA_BIN") or "").strip() or shutil.which("orca", path=env.get("PATH")):
        return None
    lokal = env.get("LOCALAPPDATA")
    if not lokal:
        return None
    datei = Path(lokal, "Programs", "orca", "resources", "bin", "orca.exe")
    return str(datei) if datei.is_file() else None


def main(argv=()):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tafel', action='store_true',
        help='W9-A: fuer eigene Windows-Aufgabe jede 1 Minute; keine Aufgaben-Anlage')
    args = parser.parse_args(argv)
    # W9-A notwendigkeit: muss. Vorbereiteter Befehl fuer den Router:
    # python scripts/cockpit_takt_start.py --tafel (Aufgabe jede 1 Minute).
    # Quelle: W9-A W1; Gesamtaufgabe bleibt im 15-Minuten-Takt unveraendert.
    return wartend_starten("cockpit_erzeuger.py", ["--ausloeser", "takt", *(['--tafel'] if args.tafel else [])],
                           'tafel_takt_ausgabe' if args.tafel else 'takt_ausgabe',
                           'ausloeser=takt' + (' tafel=True' if args.tafel else ''), orca_pfad=True)


def wartend_starten(skript, argumente, prefix, kennung, *, orca_pfad=False):
    """Gemeinsamer E4/E16-Start: absoluter Ort, Monatslog, wartendes verborgenes Kind."""
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    # V22: kein pythonw-Kind/Notweg; fehlendes python.exe ist ein lauter Fehler.
    if not python.is_file():
        raise FileNotFoundError(python)
    root = Path(__file__).resolve().parents[1]
    # V22: wartend, ohne eigene Stoppuhr; V2 gilt im Sammler je Quelle.
    # Systemgrenze: pythonw.exe unter der Windows-Aufgabe hat keine Konsole, die
    # Std-Handles sind ungueltig und wuerden vererbt: der Sammler warf beim Schreiben
    # nach stderr [Errno 22] (Quellen tickets/modelle), beim Beenden Exit 120
    # (gemessen 2026-12-04, LastTaskResult 120). Wert: stdout und stderr des Kindes
    # in EINE Monatsdatei takt_ausgabe_<JJJJ-MM>.log im Ausgabeort (Wurzel, nicht
    # assets/, das Glance ausliefert), anhaengend, je Lauf Kopfzeile (Start, Ausloeser)
    # und Endzeile (Exit-Code) · Quelle: Muster laeufe_<JJJJ-MM>.jsonl des Sammlers ·
    # Konsequenz: Fehlerlaeufe bleiben lesbar; die Datei waechst ungekappt um die
    # Sammler-Ausgabe je Takt (meist nur Kopf/Endzeile), ein neuer Monat beginnt
    # eine neue Datei. Laesst sich die Datei nicht oeffnen, endet der Starter mit
    # OSError (Exit != 0), kein DEVNULL-Rueckfall.
    # Ausgabeort einmal absolut aufloesen und dem Kind mitgeben: der Starter und das
    # Kind (cwd=root) loesen einen relativen KS_COCKPIT_ORDNER sonst verschieden auf.
    ausgabe = cockpit_erzeuger.ausgabeort().resolve()
    ausgabe.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "KS_COCKPIT_ORDNER": str(ausgabe)}
    if orca_pfad:
        orca = orca_fuer_kind(env)
        if orca:
            env["KS_ORCA_BIN"] = orca
    start = cockpit_erzeuger.jetzt_iso()
    with open(ausgabe / f"{prefix}_{start[:7]}.log", "ab") as log:
        log.write(f"{start} START {kennung}\n".encode("utf-8"))
        log.flush()
        code = subprocess.run([str(python), str(root / "scripts" / skript),
                               *argumente], cwd=root, check=False, env=env,
                              stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                              **verborgen_kwargs()).returncode
        log.write(f"{cockpit_erzeuger.jetzt_iso()} ENDE exit={code}\n".encode("utf-8"))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
