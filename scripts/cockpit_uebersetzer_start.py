"""W15 E4: Uebersetzer wartend und fensterlos mit eigener Monatsausgabe starten.

notwendigkeit: muss (W15 E4). Gemeinsamer Start aus cockpit_takt_start;
Sperre/Cache liegen im Kind, Aufgaben-Anlage und neue Zeitgrenzen: leer.
Takt 15 Minuten laut W15 (BAUCH); ohne neue Eintraege kein Modellaufruf.
"""
import argparse
import sys

from cockpit_takt_start import wartend_starten

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    return wartend_starten("cockpit_uebersetzer.py", ["lauf"],
                           "uebersetzer_ausgabe", "uebersetzer=lauf")


if __name__ == "__main__":
    sys.exit(main())
