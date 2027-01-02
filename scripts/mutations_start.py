"""GL-17D: lokaler poodle-Lauf als ein ci-Halter, maximal DECKEL Worker.

GitHub zuerst; lokal: --konfig poodle.toml --set-id TICKET [--worker N] [-- ...].
Keine Lauf-Frist: der Platz gilt bis poodle endet. poodle wird nicht installiert.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import startkoordination
from scripts.pytest_lastriegel import DECKEL
from scripts.start_hilfe import verborgen_kwargs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--konfig", required=True, type=Path)
    parser.add_argument("--set-id", required=True)
    parser.add_argument("--worker", type=int, default=DECKEL)
    parser.add_argument("--poodle", default="poodle")
    parser.add_argument("argumente", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.worker < 1:
        parser.error("--worker muss mindestens 1 sein")
    worker = min(args.worker, DECKEL)
    if args.worker > DECKEL:
        print(f"[mutation] {args.worker} Worker auf {DECKEL} gedeckelt.", file=sys.stderr)
    konfig = args.konfig.resolve()
    ordner = konfig.parent
    try:
        if not konfig.is_file():
            raise OSError(f"Konfig fehlt: {konfig}")
        if ("pytest_lastriegel" not in (ordner / "conftest.py").read_text(encoding="utf-8-sig")
                or "poodle_pruefen" not in (ordner / "scripts/pytest_lastriegel.py").read_text(encoding="utf-8-sig")):
            raise ValueError("Regel fehlt")
    except (OSError, ValueError) as exc:
        print("[mutation] Ordner ohne Riegel-Regel (alte Teilkopie?): "
              f"Kopie neu aus dem aktuellen Zweig bilden ({exc}).", file=sys.stderr)
        return 2
    poodle = shutil.which(args.poodle)
    if poodle is None:
        print(f"[mutation] poodle nicht gefunden: {args.poodle}; nicht installiert.", file=sys.stderr)
        return 2
    argumente = args.argumente[1:] if args.argumente[:1] == ["--"] else args.argumente
    # Unsere -c/-w stehen zuletzt: weitergereichte Flags koennen Regel/Deckel nicht umgehen.
    befehl = [poodle, *argumente, "-c", str(konfig), "-w", str(worker)]
    with startkoordination.einlass("ci", args.set_id, set_ordner=ordner,
            quelle="mutation_lokal", kind_von=("ci",)) as ticket:
        env = dict(os.environ)
        if ticket.grund == "fehler":
            env["KS_START_KOORDINATION"] = "aus"
            print("[mutation] Tor gestoert; Kind mit KS_START_KOORDINATION=aus "
                  "(ohne Halter) gestartet.", file=sys.stderr)
        try:
            return subprocess.run(befehl, cwd=ordner, env=env,
                stdin=subprocess.DEVNULL, **verborgen_kwargs()).returncode
        except OSError as exc:
            print(f"[mutation] poodle nicht startbar: {exc}", file=sys.stderr)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
