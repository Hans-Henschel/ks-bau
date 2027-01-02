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
`--repo <Ordner>` waehlt ausdruecklich den Baum fuer Git, check und den Arbeitsordner der Tests.
Programme und Testdateien bleiben absolut aus dem eigenen Programm-Baum; Python -P und ein
PYTHONPATH nur aus dessen scripts/ und Wurzel verhindern Imports aus dem Papier-Baum.
KS_PAPIER_ROOT, REPO_ROOT und KS_BEFUND_PAPIER zeigen fuer die Kinder auf --repo;
eine geerbte KS_BEFUNDE_DIR
wird dabei nicht benutzt. Git-Variablen werden mit wurzeln._git_umgebung() bereinigt;
Kinder erben weder PYTEST_ADDOPTS noch PYTEST_PLUGINS. --repo muss nichtleer und die
aufgeloeste Git-Wurzel sein (Windows: Gross-/Kleinschreibung egal), sonst Exit 1.
Die Ausgabe nennt befunde.py und die tatsaechlich gestarteten Testdateien.

Ausgabe (letzte Zeile `befunde_schutz=...`) und Exit:
  befunde_schutz=entfaellt          Exit 0  kein Befund-Pfad geaendert
  befunde_schutz=gruen              Exit 0  check und Befund-Tests gruen
  befunde_schutz=rot: <Grund>       Exit 2  Formfund (check Exit 2) oder Befund-Tests rot
  befunde_schutz=fehler: <Grund>    Exit 1  Aufruf-/Start-/Sammelfehler der Befund-Tests
  befunde_schutz=ausfall            Exit 3  Form-Pruefung oder Pfad-Ermittlung ausgefallen
Strukturmaengel (auch fehlende Akte/Abschnitt/Tabelle, leerer Katalog/Register,
verwaister Marker, unbekannte Bauart) und nicht UTF-8 kodierte Akten sind
Formfunde (2, Datei und Ausweg: als UTF-8 speichern); nur System-Lesefehler,
Papier-Ort oder Pruefer-Absturz sind Ausfaelle. Die aeussere Sammlung behaelt
bewiesene Funde vor jeder spaeteren Diagnose/Ausgabe; check sammelt je Schritt.
Nach Formfund starten keine Tests, auch neben Pfad-Ausfall (Exit 2 gewinnt).
Nach Pruefer-/Pfad-Ausfall laufen die Tests; ihre Codes 1/2 gehen vor 3.
Das gilt auch mit --repo und dessen bereinigter Umgebung.
  befunde_schutz=gruen-ohne-tests   Exit 0  nur mit --ohne-tests: check gruen, Befund-Tests bewusst nicht gestartet
  befunde_schutz=ausfall-ohne-tests Exit 3  nur mit --ohne-tests: Form-/Pfad-Pruefung ausgefallen
Zwischenzeile `befunde_schutz=noetig` steht vor dem Lauf von check und Tests.
Kein stiller Fallback: jeder Fehlerweg ist laut.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable, Sequence

REPO = Path(__file__).resolve().parent.parent
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import wurzeln  # noqa: E402  (die EINE Quelle der Papier-Namen)
from pruef_sammlung import PruefSammlung  # noqa: E402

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


def pruef_repo(wert: str) -> Path:
    """Ein ausdruecklicher Pruefbaum muss die aufgeloeste Git-Wurzel sein."""
    if not wert:
        raise ValueError("leerer Pruefbaum")
    repo = Path(wert).resolve()
    ergebnis = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=repo,
                              env=wurzeln._git_umgebung(), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                              timeout=GIT_ZEITGRENZE_S, check=False)
    if ergebnis.returncode or not ergebnis.stdout.strip():
        raise ValueError("Pruefbaum ist keine lesbare Git-Wurzel")
    wurzel = Path(ergebnis.stdout.strip()).resolve()
    if os.path.normcase(str(repo)) != os.path.normcase(str(wurzel)):
        raise ValueError("Pruefbaum muss die Git-Wurzel sein")
    return repo


def geaenderte_pfade(basis: str, kopf: str, *, repo: str = ".", env=None) -> list[str]:
    """Pfade, die `kopf` gegenueber `basis` hinzufuegt/kopiert/aendert/umbenennt (Zielpfad)/Typ-aendert."""
    befehl = ["git", "-C", repo, "-c", "core.quotePath=false", "diff", "--name-only",
              "--no-renames", "--diff-filter=ACMRT", basis, kopf]
    try:
        ergebnis = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", stdin=subprocess.DEVNULL,
                                  timeout=GIT_ZEITGRENZE_S, check=False, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("git nicht startbar: %s" % exc) from exc
    if ergebnis.returncode != 0:
        raise RuntimeError("git diff %s %s Exit %d: %s"
                           % (basis, kopf, ergebnis.returncode, (ergebnis.stderr or "").strip()))
    return [_norm(z.strip()) for z in ergebnis.stdout.splitlines() if z.strip()]


def _check_standard() -> int:
    import befunde
    return int(befunde.main(["check"]))


def _pytest_standard(dateien: Sequence[str], *, repo: Path = REPO, env=None, _sammlung=None) -> int:
    kommando = ([sys.executable, "-P", "-m", "pytest", *(str(REPO / d) for d in dateien)]
                if env is not None else [sys.executable, "-m", "pytest", *dateien])
    kommando += ["-q", "-p", "no:cacheprovider"]
    if env is not None:
        for datei in dateien:
            zeile = "Prüf-Programm: %s" % (REPO / datei)
            if _sammlung is None:
                _ausgabe(zeile)
            else:
                _status(_sammlung, zeile)
    return subprocess.run(kommando, cwd=repo, env=env, stdin=subprocess.DEVNULL, check=False).returncode


def _fremder_check(repo: Path, env) -> int:
    code = subprocess.run([sys.executable, "-P", "-X", "utf8", str(REPO / "scripts/befunde.py"), "check"],
                          cwd=repo, env=env, stdin=subprocess.DEVNULL, check=False).returncode
    if code not in (0, 2, 3):
        raise RuntimeError("check Exit %s ausserhalb des Vertrags (0, 2, 3)" % code)
    return code


def _ausgabe(zeile: str) -> None:
    print(zeile, flush=True)


def _status(sammlung, zeile):
    """Ausgabe-Systemgrenze: Statusfehler sammeln, Pruefungen trotzdem starten."""
    try:
        _ausgabe(zeile)
    except Exception as exc:
        ausfall = sammlung.ausfall("Befund-Schutz/Statusausgabe", exc)
        sammlung.notzeilen([zeile, "Pruefer-Ausfall: " + ausfall], fehler=True)


def lauf(pfade: Iterable[str], *, check_fn: Callable[[], int] | None = None,
         pytest_fn: Callable[[Sequence[str]], int] | None = None, ohne_tests: bool = False,
         pfad_ausfall: bool = False, _sammlung=None) -> int:
    """Formfund haelt mit 2 vor den Tests; Ausfall 3 laesst Tests laufen.
    Test-Rot/Start-/Sammelfehler gehen vor Ausfall. Pfad-Ausfall gilt als betroffen.
    `ohne_tests`: nie Testdateien starten. Statusfehler unterbrechen keinen Lauf;
    verlangte, nicht abgeschlossene Tests enden unabhaengig vom Grund mit 1."""
    sammlung = PruefSammlung() if _sammlung is None else _sammlung
    test_fehler = []
    test_stand = {"verlangt": False, "gelaufen": False}
    try:
        _lauf(pfade, check_fn, pytest_fn, ohne_tests, pfad_ausfall, sammlung, test_fehler, test_stand)
    except Exception as exc:
        ausfall = sammlung.ausfall("Befund-Schutz/Ausgabe", exc)
        sammlung.notzeilen([ausfall], fehler=True)
        sammlung.notzeilen(sammlung.funde + test_fehler)
    if test_stand["verlangt"] and not test_stand["gelaufen"]:
        test_fehler.append("befunde_schutz=fehler: verlangte Tests nicht gelaufen")
        sammlung.notzeilen(test_fehler, fehler=True)
    return 1 if test_fehler else sammlung.code()


def _lauf(pfade, check_fn, pytest_fn, ohne_tests, pfad_ausfall, sammlung, test_fehler, test_stand):
    def ausgabe(zeile):
        _status(sammlung, zeile)
    pfade = list(pfade)
    if pfad_ausfall:
        sammlung.ausfaelle.append("Pfad-Ermittlung ausgefallen")
    if not pfad_ausfall and not betrifft_befunde(pfade):
        ausgabe("befunde_schutz=entfaellt")
        return
    test_stand["verlangt"] = not ohne_tests
    ausgabe("befunde_schutz=noetig")
    try:
        check_code = (check_fn or _check_standard)()
    except SystemExit as exc:
        check_code = exc.code if isinstance(exc.code, int) else 3
    except Exception as exc:  # noqa: BLE001 - jeder Absturz von check ist ein lauter Werkzeugfehler
        ausgabe("befunde_schutz=ausfall: check nicht ausfuehrbar: %s: %s" % (type(exc).__name__, exc))
        check_code = 3
    if check_code == 2:
        sammlung.fund("befunde_schutz=rot: check Exit 2")
        test_stand["verlangt"] = False
        ausgabe("befunde_schutz=rot: check Exit 2")
        return
    form_code = 3 if pfad_ausfall or check_code != 0 else 0
    if check_code != 0:
        sammlung.ausfaelle.append("check Exit %s" % check_code)
        ausgabe("befunde_schutz=ausfall: check Exit %s; haelt nicht an" % check_code)
    if ohne_tests:
        ausgabe("befunde_schutz=%s-ohne-tests" % {0: "gruen", 3: "ausfall"}[form_code])
        return
    try:
        pytest_code = (pytest_fn or _pytest_standard)(TESTDATEIEN)
        test_stand["gelaufen"] = True
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - Startfehler laut melden
        test_fehler.append("befunde_schutz=fehler: Tests nicht startbar")
        sammlung.ausfall("Befund-Tests", exc)
        ausgabe("befunde_schutz=fehler: Tests nicht startbar: %s: %s" % (type(exc).__name__, exc))
        return
    if pytest_code == 0:
        ausgabe("befunde_schutz=%s" % {0: "gruen", 3: "ausfall"}[form_code])
        return
    if pytest_code == 1:
        sammlung.fund("befunde_schutz=rot: Tests")
        ausgabe("befunde_schutz=rot: Tests")
        return
    test_fehler.append("befunde_schutz=fehler: pytest Exit %s (Aufruf-/Sammelfehler)" % pytest_code)
    ausgabe(test_fehler[-1])
    return


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # Aufruffehler laut als `fehler`, Exit 1 (nicht argparse-Standard 2)
        _ausgabe("befunde_schutz=fehler: Aufruf: %s" % message)
        raise SystemExit(1)


def main(argv: list[str] | None = None) -> int:
    p = _Parser(description="Befund-Schutz der schnellen Text-Spur (#2304)")
    p.add_argument("--repo", help="Papier-Arbeitsbaum fuer Git, check und Befund-Tests")
    p.add_argument("--basis")
    p.add_argument("--kopf")
    p.add_argument("--dateien")
    p.add_argument("--ohne-tests", action="store_true",
                   help="nur befunde.py check, keine Befund-Testdateien (Vortest-Pruefreihe)")
    a = p.parse_args(argv)
    sammlung = PruefSammlung()
    try:
        repo = pruef_repo(a.repo) if a.repo is not None else REPO
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        _ausgabe("befunde_schutz=fehler: Aufruf: %s" % exc)
        return 1
    env = (dict(wurzeln._git_umgebung(), KS_PAPIER_ROOT=str(repo), REPO_ROOT=str(repo),
                KS_BEFUND_PAPIER=str(repo),
                PYTHONPATH=os.pathsep.join((str(REPO / "scripts"), str(REPO))))
           if a.repo is not None else None)
    if a.repo is not None:
        _status(sammlung, "Prüf-Programm: %s" % (REPO / "scripts/befunde.py"))
        # Ein fremder Baum ist ausdruecklich gewaehlt: keine geerbte Akten-Sandbox.
        for name in ("KS_BEFUNDE_DIR", "PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
            env.pop(name, None)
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
            pfade = geaenderte_pfade(a.basis, a.kopf, repo=str(repo), **({"env": env} if env is not None else {}))
    except (RuntimeError, OSError, UnicodeDecodeError) as exc:
        folge = "ohne Befund-Tests (--ohne-tests)" if a.ohne_tests else "Befund-Tests laufen"
        _status(sammlung, "befunde_schutz=ausfall: %s; Pfade unbestimmt, %s" % (exc, folge))
        pfade, pfad_ausfall = [], True
    else:
        pfad_ausfall = False
    if a.repo is not None:
        return lauf(pfade, ohne_tests=a.ohne_tests, pfad_ausfall=pfad_ausfall, _sammlung=sammlung,
                    check_fn=lambda: _fremder_check(repo, env),
                    pytest_fn=lambda dateien: _pytest_standard(dateien, repo=repo, env=env,
                                                              _sammlung=sammlung))
    return lauf(pfade, ohne_tests=a.ohne_tests, pfad_ausfall=pfad_ausfall, _sammlung=sammlung)


if __name__ == "__main__":
    sys.exit(main())
