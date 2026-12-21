"""W-GRAPH-3 Test-Fixture: Fake-Ersatz fuer scripts/gegencheck.py.

NUR fuer den Absturz-Test tests/test_w_graph3_crash.py. Stellt gegencheck.py's
CLI-Interface grob nach (--native --prompt-file --pruef-art), ruft KEIN echtes/bezahltes
Modell auf. Schreibt SOFORT beim Start eine Sentinel-Datei, schlaeft danach
ein konfigurierbares Intervall und beendet sich mit Exit 0 (= "GO" laut
gegencheck.py-Mapping).

WICHTIG: graph_prototype_w_graph2.py's pruefen_node() ruft dieses Skript mit
einer FEST verdrahteten Argument-Liste auf (--native --prompt-file --pruef-art) — keine
Moeglichkeit, zusaetzliche CLI-Flags durchzureichen, ohne den Produktivcode
zu aendern (verboten fuer diese Welle). Sentinel-Pfad + Sleep-Dauer werden
deshalb ueber ENV-Variablen uebergeben (subprocess.run() erbt standardmaessig
das Elternprozess-Environment):
  W_GRAPH3_GEGENCHECK_STARTED_MARKER  (Pflicht, Pfad der Sentinel-Datei)
  W_GRAPH3_GEGENCHECK_SLEEP_SECONDS   (optional, Default 2.0)
Zusaetzlich stehen --started-marker/--sleep-seconds als CLI-Flags fuer
eigenstaendige manuelle Aufrufe bereit; CLI-Flag gewinnt, wenn beide gesetzt
sind.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fake gegencheck.py fuer W-GRAPH-3-Absturzprobe.")
    parser.add_argument("--native", required=True)
    parser.add_argument("--prompt-file", required=True)
    parser.add_argument("--pruef-art", required=False, default=None)
    # SYS-PRUEFER-BAUER-01: optional entgegennehmen. Die Attrappe prueft nichts
    # davon — sie darf nur nicht an einem unbekannten Argument sterben, sonst
    # scheitert die Absturzprobe aus einem Grund, den sie gar nicht misst.
    parser.add_argument("--bau-modell", dest="bau_modell", default=None)
    # #3236 E9.3: Graph uebergibt den Audit-Vertrag auch an die Prozessattrappe.
    # Diese prueft Absturz/Persistenz, nicht Audit; unbekannte Optionen bleiben Fehler.
    parser.add_argument("--audit-workspace-root")
    parser.add_argument("--audit-ticket")
    parser.add_argument("--audit-plan-doc", action="append")
    parser.add_argument("--audit-lauf")
    parser.add_argument(
        "--started-marker",
        required=False,
        default=None,
        help="Pfad der Sentinel-Datei. Fallback: ENV W_GRAPH3_GEGENCHECK_STARTED_MARKER.",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=None,
        help="Sleep-Dauer nach Sentinel-Write. Fallback: ENV W_GRAPH3_GEGENCHECK_SLEEP_SECONDS, sonst 2.0.",
    )
    return parser


def main(argv=None) -> int:
    args = _build_arg_parser().parse_args(argv)

    started_marker = args.started_marker or os.environ.get("W_GRAPH3_GEGENCHECK_STARTED_MARKER")
    if not started_marker:
        raise SystemExit(
            "w_graph3_fake_gegencheck: kein Sentinel-Pfad — weder --started-marker "
            "noch ENV W_GRAPH3_GEGENCHECK_STARTED_MARKER gesetzt."
        )

    sleep_seconds = args.sleep_seconds
    if sleep_seconds is None:
        sleep_seconds = float(os.environ.get("W_GRAPH3_GEGENCHECK_SLEEP_SECONDS", "2.0"))

    Path(started_marker).write_text("started", encoding="utf-8")

    time.sleep(sleep_seconds)

    return 0


if __name__ == "__main__":
    sys.exit(main())
