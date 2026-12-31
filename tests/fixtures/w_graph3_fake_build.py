"""W-GRAPH-3 Test-Fixture: Fake-Ersatz fuer scripts/build.py.

NUR fuer den Absturz-Test tests/test_w_graph3_crash.py. Stellt build.py's
CLI-Interface grob nach (--cli --model --task-file --out-dir, optional
--welle-id --set-id), ruft KEIN echtes/bezahltes Modell auf. Schreibt SOFORT
beim Start eine Sentinel-Datei, damit ein Test-Harness von aussen zuverlaessig
erkennen kann "der Fake-Build laeuft jetzt", ohne raten zu muessen. Schlaeft
danach ein konfigurierbares Intervall und beendet sich mit Exit 0.

WICHTIG: graph_prototype_w_graph2.py's build_node() ruft dieses Skript mit
einer FEST verdrahteten Argument-Liste auf (--cli --model --task-file
--out-dir --welle-id --set-id) — es gibt dort keine Moeglichkeit, zusaetzliche
CLI-Flags durchzureichen, ohne den Produktivcode zu aendern (verboten fuer
diese Welle). Sentinel-Pfad + Sleep-Dauer werden deshalb ueber ENV-Variablen
uebergeben (subprocess.run() erbt standardmaessig das Elternprozess-Environment):
  W_GRAPH3_BUILD_STARTED_MARKER  (Pflicht, Pfad der Sentinel-Datei)
  W_GRAPH3_BUILD_SLEEP_SECONDS   (optional, Default 2.0)
Zusaetzlich stehen --started-marker/--sleep-seconds als CLI-Flags fuer
eigenstaendige manuelle Aufrufe bereit; ENV gewinnt nicht, CLI-Flag gewinnt,
wenn beide gesetzt sind.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fake build.py fuer W-GRAPH-3-Absturzprobe.")
    parser.add_argument("--cli", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--task-file", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--welle-id", required=False, default=None)
    parser.add_argument("--set-id", required=False, default=None)
    parser.add_argument(
        "--started-marker",
        required=False,
        default=None,
        help="Pfad der Sentinel-Datei. Fallback: ENV W_GRAPH3_BUILD_STARTED_MARKER.",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=None,
        help="Sleep-Dauer nach Sentinel-Write. Fallback: ENV W_GRAPH3_BUILD_SLEEP_SECONDS, sonst 2.0.",
    )
    return parser


def main(argv=None) -> int:
    args = _build_arg_parser().parse_args(argv)

    started_marker = args.started_marker or os.environ.get("W_GRAPH3_BUILD_STARTED_MARKER")
    if not started_marker:
        raise SystemExit(
            "w_graph3_fake_build: kein Sentinel-Pfad — weder --started-marker "
            "noch ENV W_GRAPH3_BUILD_STARTED_MARKER gesetzt."
        )

    sleep_seconds = args.sleep_seconds
    if sleep_seconds is None:
        sleep_seconds = float(os.environ.get("W_GRAPH3_BUILD_SLEEP_SECONDS", "2.0"))

    Path(started_marker).write_text("started", encoding="utf-8")

    time.sleep(sleep_seconds)

    # Anzeige-Vertrag aus build.py::_zeige_bericht; auch der Fake liefert
    # vor der Pruefung einen Bau-Bericht statt fremde Runtime-Dateien zu nutzen.
    sys.stderr.write(
        "\n--- Modell-Bericht (w_graph3_fake_build) ---\n"
        "  | Fake-Bau fuer die Absturzprobe abgeschlossen.\n"
        "--- Ende Modell-Bericht ---\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
