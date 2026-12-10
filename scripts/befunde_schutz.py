#!/usr/bin/env python3
"""befunde_schutz — Befund-Schutz der schnellen Text-Spur (Job `ks-papier`, Ticket #2304, E1).

Aendert ein PR eine Datei im Befund-Ordner (`BEFUND_PRAEFIX`), laufen dort zusaetzlich `befunde.py check`
(Form und Marker-Zeilen) und die drei Befund-Testdateien (`TESTDATEIEN`); der volle Test
laeuft fuer reine Text-PRs nicht. Aendert der PR nichts im Befund-Ordner, entfaellt der Schutz.

Die Pfadliste bildet das Skript selbst (`geaenderte_pfade`: `git diff --name-only --no-renames
--diff-filter=ACMRT`), nicht die Liste `docs.txt` des Workflows: ohne Umbenennungs-Erkennung
erscheint das Ziel einer Umbenennung/Kopie als hinzugefuegt, eine Umbenennung in den Befund-Ordner
kommt so nicht am Schutz vorbei. Eine geloeschte Datei loest nichts aus (nichts zu pruefen).

Aufruf (genau eine Form):
  python scripts/befunde_schutz.py --basis <sha> --kopf <sha>
  python scripts/befunde_schutz.py --dateien <textdatei>     (UTF-8, ein Pfad je Zeile)
Dazu (GL-5 Landung 3, E8) die Option `--ohne-tests`: nur `befunde.py check`, ohne die Befund-Testdateien
(Vortest-Pruefreihe: kein Test; der Test-Anteil bleibt im Job `ks-papier`). Standard unveraendert.

Ausgabe (letzte Zeile `befunde_schutz=...`) und Exit:
  befunde_schutz=entfaellt          Exit 0  kein Befund-Pfad geaendert
  befunde_schutz=gruen              Exit 0  check und Befund-Tests gruen
  befunde_schutz=rot: <Grund>       Exit 2  check meldet Formfehler/Marker oder Befund-Tests rot
  befunde_schutz=fehler: <Grund>    Exit 1  Werkzeug-/Aufruf-Fehler (git, Start, check Exit 3, Pytest-Fehler)
  befunde_schutz=gruen-ohne-tests   Exit 0  nur mit --ohne-tests: check gruen, Befund-Tests bewusst nicht gestartet
Zwischenzeile `befunde_schutz=noetig` steht vor dem Lauf von check und Tests.
Kein stiller Fallback: jeder Fehlerweg ist laut.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable, Sequence

REPO = Path(__file__).resolve().parent.parent
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import wurzeln  # noqa: E402  (die EINE Quelle der Papier-Namen)

BEFUND_PRAEFIX = wurzeln.REL_BEFUNDE + "/"
# Auswahl und Begruendung: Bauplan SYS-MERGE-RUND-01 W1, Richtungs-Wahl 2.
TESTDATEIEN = (
    "tests/test_t2019_beispiele.py",
    "tests/test_beispiele_sys_landeakte_01.py",
    "tests/test_t2304_beispiele.py",
)
# Zeitgrenze fuer git (Quelle: eigene Wahl, nicht gemessen; ein Hang waere sonst ein stiller Job-Stillstand).
GIT_ZEITGRENZE_S = 120


def _norm(pfad: str) -> str:
    return pfad.replace("\\", "/")


def betrifft_befunde(pfade: Iterable[str]) -> bool:
    """True, wenn mindestens ein Pfad (Schraegstrich-Form) mit BEFUND_PRAEFIX beginnt."""
    return any(_norm(p).startswith(BEFUND_PRAEFIX) for p in pfade)


def geaenderte_pfade(basis: str, kopf: str, *, repo: str = ".") -> list[str]:
    """Pfade, die `kopf` gegenueber `basis` hinzufuegt/kopiert/aendert/umbenennt (Zielpfad)/Typ-aendert."""
    befehl = ["git", "-C", repo, "-c", "core.quotePath=false", "diff", "--name-only",
              "--no-renames", "--diff-filter=ACMRT", basis, kopf]
    try:
        ergebnis = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", stdin=subprocess.DEVNULL,
                                  timeout=GIT_ZEITGRENZE_S, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("git nicht startbar: %s" % exc) from exc
    if ergebnis.returncode != 0:
        raise RuntimeError("git diff %s %s Exit %d: %s"
                           % (basis, kopf, ergebnis.returncode, (ergebnis.stderr or "").strip()))
    return [_norm(z.strip()) for z in ergebnis.stdout.splitlines() if z.strip()]


def _check_standard() -> int:
    import befunde
    return int(befunde.main(["check"]))


def _pytest_standard(dateien: Sequence[str]) -> int:
    kommando = [sys.executable, "-m", "pytest", *dateien, "-q", "-p", "no:cacheprovider"]
    return subprocess.run(kommando, cwd=REPO, stdin=subprocess.DEVNULL, check=False).returncode


def _ausgabe(zeile: str) -> None:
    print(zeile, flush=True)


def lauf(pfade: Iterable[str], *, check_fn: Callable[[], int] | None = None,
         pytest_fn: Callable[[Sequence[str]], int] | None = None, ohne_tests: bool = False) -> int:
    """Entscheidet und fuehrt den Befund-Schutz aus; Rueckgabe = Exit-Code (0, 1 Fehler, 2 rot).
    `ohne_tests`: nach gruenem check keine Testdatei starten (Ausgabe `befunde_schutz=gruen-ohne-tests`)."""
    pfade = list(pfade)
    if not betrifft_befunde(pfade):
        _ausgabe("befunde_schutz=entfaellt")
        return 0
    _ausgabe("befunde_schutz=noetig")
    try:
        check_code = (check_fn or _check_standard)()
    except SystemExit as exc:
        check_code = exc.code if isinstance(exc.code, int) else 3
    except Exception as exc:  # noqa: BLE001 - jeder Absturz von check ist ein lauter Werkzeugfehler
        _ausgabe("befunde_schutz=fehler: check nicht ausfuehrbar: %s: %s" % (type(exc).__name__, exc))
        return 1
    if check_code == 3:
        _ausgabe("befunde_schutz=fehler: check Exit 3 (Werkzeug kann nicht urteilen)")
        return 1
    if check_code != 0:
        _ausgabe("befunde_schutz=rot: check Exit %s" % check_code)
        return 2
    if ohne_tests:
        _ausgabe("befunde_schutz=gruen-ohne-tests")
        return 0
    try:
        pytest_code = (pytest_fn or _pytest_standard)(TESTDATEIEN)
    except Exception as exc:  # noqa: BLE001 - Startfehler laut melden
        _ausgabe("befunde_schutz=fehler: Tests nicht startbar: %s: %s" % (type(exc).__name__, exc))
        return 1
    if pytest_code == 0:
        _ausgabe("befunde_schutz=gruen")
        return 0
    if pytest_code == 1:
        _ausgabe("befunde_schutz=rot: Tests")
        return 2
    _ausgabe("befunde_schutz=fehler: pytest Exit %s (Aufruf-/Sammelfehler)" % pytest_code)
    return 1


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # Aufruffehler laut als `fehler`, Exit 1 (nicht argparse-Standard 2)
        _ausgabe("befunde_schutz=fehler: Aufruf: %s" % message)
        raise SystemExit(1)


def main(argv: list[str] | None = None) -> int:
    p = _Parser(description="Befund-Schutz der schnellen Text-Spur (#2304)")
    p.add_argument("--basis")
    p.add_argument("--kopf")
    p.add_argument("--dateien")
    p.add_argument("--ohne-tests", action="store_true",
                   help="nur befunde.py check, keine Befund-Testdateien (Vortest-Pruefreihe)")
    a = p.parse_args(argv)
    git_form = a.basis is not None or a.kopf is not None
    if a.dateien is not None and git_form:
        _ausgabe("befunde_schutz=fehler: Aufruf: --dateien und --basis/--kopf schliessen sich aus")
        return 1
    if a.dateien is None and not (a.basis and a.kopf):
        _ausgabe("befunde_schutz=fehler: Aufruf: entweder --basis und --kopf oder --dateien angeben")
        return 1
    try:
        if a.dateien is not None:
            text = Path(a.dateien).read_text(encoding="utf-8")
            pfade = [_norm(z.strip()) for z in text.splitlines() if z.strip()]
        else:
            pfade = geaenderte_pfade(a.basis, a.kopf, repo=str(REPO))
    except (RuntimeError, OSError, UnicodeDecodeError) as exc:
        _ausgabe("befunde_schutz=fehler: %s" % exc)
        return 1
    return lauf(pfade, ohne_tests=a.ohne_tests)


if __name__ == "__main__":
    sys.exit(main())
