#!/usr/bin/env python3
"""fake_pi — Attrappe fuer `KS_FAKE_CLI` (Beispiel-Tests PI-A6..PI-A8, W-PI-1b).

Startet KEIN Pi und fragt KEIN Modell. Sie tut genau drei Dinge, gesteuert ueber
Umgebungsvariablen (die Test-Naht reicht die Umgebung an das Kind durch):

  FAKE_PI_ZEUGE    Pfad einer JSON-Datei; die Attrappe schreibt dorthin ihr
                   Arbeitsverzeichnis (`cwd`) und den gelesenen stdin-Auftrag.
                   Die Datei liegt AUSSERHALB des Arbeitsraums der Probe.
  FAKE_PI_SCHREIBE Pfad einer JSON-Datei mit [[relativer_pfad, inhalt], ...];
                   diese Dateien legt die Attrappe im cwd an (Helfer-Fall).
  FAKE_PI_STROM    Pfad einer JSONL-Datei; ihr Inhalt geht byte-getreu auf
                   stdout (Pi-1.2.0-Ereignisfolge nach E0-M4, Exit 0).

Wie das echte Pi (E0 M4): Auftrag nur ueber stdin, Exit 0 auch bei S1-Fehler.
"""
import json
import os
import sys


def main():
    auftrag = sys.stdin.read()
    cwd = os.getcwd()
    zeuge = os.environ.get("FAKE_PI_ZEUGE")
    if zeuge:
        with open(zeuge, "w", encoding="utf-8") as fh:
            json.dump({"cwd": cwd.replace("\\", "/"), "stdin": auftrag}, fh)
    schreibe = os.environ.get("FAKE_PI_SCHREIBE")
    if schreibe:
        with open(schreibe, encoding="utf-8") as fh:
            for rel, inhalt in json.load(fh):
                ziel = os.path.join(cwd, rel)
                os.makedirs(os.path.dirname(ziel) or cwd, exist_ok=True)
                with open(ziel, "w", encoding="utf-8") as out:
                    out.write(inhalt)
    strom = os.environ.get("FAKE_PI_STROM")
    if not strom:
        sys.stderr.write("fake_pi: FAKE_PI_STROM fehlt\n")
        return 3
    sys.stdout.reconfigure(encoding="utf-8")
    with open(strom, encoding="utf-8") as fh:
        sys.stdout.write(fh.read())
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
