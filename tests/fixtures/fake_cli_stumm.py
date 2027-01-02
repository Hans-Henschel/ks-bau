#!/usr/bin/env python3
"""fake_cli_stumm — der eingefrorene Prozess (Stille-Fall).

Schreibt NIE etwas und beendet von sich aus nicht. Das ist der einzige Fall, den
der Stille-Riegel deckt — im gemessenen Limit-Vorfall redete das Werkzeug
durchgehend, dort haette die Stille-Bremse nie ausgeloest.

`--reissleine`: Betriebs-Sicherung, damit ein vergessener Prozess die Maschine
nicht ewig belegt. Standard 3600 s. ⚠ BAUCH, KEIN Teil der nachgestellten
Eigenschaft "beendet nie" — laut vermerkt statt still eingebaut (P0 "keine
stillen Limits"). Ein Test, der die Stille prueft, arbeitet mit einem
injizierten Zeitgeber und kommt dieser Grenze nie nahe.
"""
import argparse
import sys
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reissleine", type=float, default=3600.0,
                   help="Notausstieg in Sekunden (Standard 3600, ⚠ BAUCH). "
                        "0 = wirklich nie beenden.")
    args = p.parse_args()
    start = time.monotonic()
    while True:
        if args.reissleine and (time.monotonic() - start) >= args.reissleine:
            return 0
        time.sleep(0.1)


if __name__ == "__main__":
    sys.exit(main())
