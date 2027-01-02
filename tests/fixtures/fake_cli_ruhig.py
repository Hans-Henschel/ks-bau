#!/usr/bin/env python3
"""fake_cli_ruhig — der GESUNDE Langlaeufer (Massstab §6.2).

Schreibt alle `--takt` Sekunden EIN Byte auf stdout und beendet nach `--dauer`
Sekunden sauber mit Exit 0. Er soll von KEINEM Riegel getroffen werden, egal wie
lange er laeuft: es fliessen durchgehend Bytes (Stille-Riegel greift nicht), es
gibt keine Fehler-Signatur (Signal-Riegel greift nicht), und die einzelnen Bytes
tragen KEINEN Zeilenumbruch — sie erzeugen also gar keine Signatur und koennen
den Wiederholungs-Riegel nicht ausloesen.

Genau das ist der Nachweis fuer "Zeit allein ist niemals ein Fehler": ein Lauf
jenseits der alten 600-s-Marke laeuft durch.
"""
import argparse
import sys
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dauer", type=float, default=5.0,
                   help="Gesamtdauer in Sekunden (Standard 5). Fuer den "
                        "Langlauf-Smoke jenseits 600 s hochsetzen.")
    p.add_argument("--takt", type=float, default=0.2,
                   help="Abstand zwischen zwei Bytes in Sekunden (Standard 0,2 "
                        "— aus dem Sieger-Entwurf A10, ⚠ BAUCH).")
    p.add_argument("--zeichen", default=".",
                   help="Das geschriebene Byte (Standard '.', ohne Zeilenumbruch).")
    args = p.parse_args()

    ende = time.monotonic() + args.dauer
    while time.monotonic() < ende:
        sys.stdout.write(args.zeichen)
        sys.stdout.flush()
        time.sleep(args.takt)
    sys.stdout.write("\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
